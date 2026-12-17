from __future__ import annotations

from datetime import date, datetime, timezone
import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from .database import DatabaseNotConfigured, get_session
from .model_service import EVENT_MAPPING, FEATURE_SCHEMA, MODEL_VERSION, OUTCOME, ModelUnavailable, artifact_status, predict_cif
from .models import AssessmentRecord, AuditLog, EligibilityScreening, ModelMetadata, Patient, QuestionnaireIntake, ResearchPrediction, User
from .schemas import AssessmentCreate, AssessmentView, IntakeCreate, IntakeView, LoginRequest, LoginResponse, PatientCreate, PatientView, ResearchPredictionRequest, ResearchPredictionResponse, ScreeningCreate, ScreeningView, UserView
from .security import TOKEN_TTL_SECONDS, current_user, issue_token, require_staff, verify_password
from .settings import FRONTEND_ORIGINS, DATABASE_URL, INFERENCE_MODE, TOKEN_SECRET
from .database import make_engine
from .risk_bands import RISK_BAND_VERSION, RISK_BANDS, classify_risk

app = FastAPI(
    title="PINTIG Local Research API", version="0.1.0",
    description="Authenticated local demonstration API. Framingham predictions are research-only and not for clinical decisions.",
)
app.add_middleware(CORSMiddleware, allow_origins=FRONTEND_ORIGINS, allow_credentials=False, allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])
FRONTEND_DIST = Path(os.getenv("PINTIG_FRONTEND_DIST", str(Path(__file__).resolve().parents[2] / "frontend"))).resolve()
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="frontend-assets")


def _age(dob: date, today: date | None = None) -> int:
    today = today or date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _audit(db: Session, user: User | None, action: str, entity: str, entity_id: str, detail: dict | None = None) -> None:
    db.add(AuditLog(user_id=user.id if user else None, action=action, entity_type=entity, entity_id=entity_id, detail=detail or {}))


def _screening_status(answers: dict[str, str], age_years: int) -> str:
    if answers.get("warningSigns") == "Yes":
        return "warning"
    if answers.get("cardiovascularHistory") == "Yes":
        return "history"
    if not 35 <= age_years <= 70:
        return "age"
    if "Unknown" in answers.values():
        return "uncertain"
    if set(answers) != {"warningSigns", "cardiovascularHistory"} or any(value != "No" for value in answers.values()):
        return "incomplete"
    return "eligible"


def _assessment_view(record: AssessmentRecord) -> dict:
    return {
        "id": record.id, "pid": record.patient_id, "uid": record.user_id,
        "date": record.assessment_date, "risk": record.risk, "band": record.risk_band,
        "riskBandVersion": record.risk_band_version,
        "model": record.model_version, "inputs": record.inputs,
        "explanation": record.explanation, "guidance": record.guidance,
        "guidanceRules": record.guidance_rules,
        "preAssessmentVersion": record.preassessment_version,
        "research_only": False, "clinical_deployment_authorized": False,
    }


@app.get("/")
def root():
    if (FRONTEND_DIST / "index.html").is_file():
        return FileResponse(FRONTEND_DIST / "index.html")
    return {"name": "PINTIG Local Research API", "status": "running", "research_only": True}


@app.get("/health")
@app.get("/api/health")
def health():
    database_mode = "PostgreSQL" if DATABASE_URL.startswith("postgresql") else "SQLite" if DATABASE_URL.startswith("sqlite") else "unconfigured"
    authentication_ok = len(TOKEN_SECRET.encode()) >= 32
    if not DATABASE_URL:
        return {"status": "degraded", "database_connected": False, "database_mode": database_mode, "authentication_configured": authentication_ok, "research_model": artifact_status(), "inference_mode": INFERENCE_MODE, "live_inference_enabled": INFERENCE_MODE == "live", "saved_research_results_available": False, "clinical_deployment_authorized": False}
    engine = None
    saved_results_available = False
    try:
        engine = make_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            saved_results_available = bool(connection.execute(text(
                "SELECT EXISTS (SELECT 1 FROM research_predictions rp "
                "JOIN patients p ON p.id = rp.patient_id "
                "WHERE p.fictional_demo IS TRUE AND rp.research_only IS TRUE "
                "AND rp.clinical_deployment_authorized IS FALSE)"
            )).scalar_one())
        database_ok = True
    except (SQLAlchemyError, DatabaseNotConfigured):
        database_ok = False
    finally:
        if engine:
            engine.dispose()
    model = artifact_status()
    model_ok = model["available"] or INFERENCE_MODE == "disabled"
    status = "ok" if database_ok and authentication_ok and model_ok else "degraded"
    return {"status": status, "database_connected": database_ok, "database_mode": database_mode, "authentication_configured": authentication_ok, "research_model": model, "inference_mode": INFERENCE_MODE, "live_inference_enabled": INFERENCE_MODE == "live", "saved_research_results_available": saved_results_available, "clinical_deployment_authorized": False}


@app.get("/readyz")
def readiness():
    report = health()
    return JSONResponse(report, status_code=200 if report["status"] == "ok" else 503)


@app.post("/api/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_session)):
    user = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if not user or not user.active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email/password, or account is inactive.")
    token = issue_token(user)
    _audit(db, user, "login", "user", str(user.id))
    db.commit()
    return {"access_token": token, "expires_in": TOKEN_TTL_SECONDS, "user": UserView.model_validate(user)}


@app.get("/api/auth/me", response_model=UserView)
def me(user: User = Depends(current_user)):
    return user


@app.get("/api/model-info")
def model_info(user: User = Depends(require_staff)):
    state = artifact_status()
    if INFERENCE_MODE == "disabled":
        return {**state, "model_version": MODEL_VERSION, "feature_schema_version": FEATURE_SCHEMA,
                "research_only": True, "clinical_deployment_authorized": False}
    if not state["available"]:
        raise HTTPException(status_code=503, detail=state["reason"])
    return {
        "model_version": MODEL_VERSION, "dataset_source": "Modified Framingham teaching dataset, baseline records",
        "feature_schema_version": FEATURE_SCHEMA, "outcome_definition": OUTCOME,
        "event_mapping": EVENT_MAPPING, "supported_horizon_days": 3652.5,
        "probability_unit": "fraction", "time_unit": "days", "research_only": True,
        "clinical_deployment_authorized": False, "artifact_sha256": state.get("model_sha256", "verified locally"),
    }


@app.get("/api/patients", response_model=list[PatientView])
def patients(db: Session = Depends(get_session), user: User = Depends(require_staff)):
    return list(db.scalars(select(Patient).order_by(Patient.id)))


@app.post("/api/patients", response_model=PatientView, status_code=201)
def create_patient(payload: PatientCreate, db: Session = Depends(get_session), user: User = Depends(require_staff)):
    patient = Patient(**payload.model_dump(), fictional_demo=False)
    db.add(patient)
    try:
        db.flush()
        _audit(db, user, "patient_created", "patient", str(patient.id))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Patient record number already exists.") from exc
    db.refresh(patient)
    return patient


@app.put("/api/patients/{patient_id}", response_model=PatientView)
def update_patient(patient_id: int, payload: PatientCreate, db: Session = Depends(get_session), user: User = Depends(require_staff)):
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    for field, value in payload.model_dump().items():
        setattr(patient, field, value)
    try:
        _audit(db, user, "patient_updated", "patient", str(patient.id))
        db.commit()
        db.refresh(patient)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Patient record number already exists.") from exc
    return patient


@app.post("/api/screenings", response_model=ScreeningView, status_code=201)
def create_screening(payload: ScreeningCreate, db: Session = Depends(get_session), user: User = Depends(require_staff)):
    patient = db.get(Patient, payload.patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    actual_age = _age(patient.date_of_birth)
    if payload.age_years != actual_age or set(payload.answers) != {"warningSigns", "cardiovascularHistory"}:
        raise HTTPException(status_code=422, detail="Screening must contain current age and both aggregate answers.")
    if any(value not in {"", "No", "Yes", "Unknown"} for value in payload.answers.values()):
        raise HTTPException(status_code=422, detail="Screening answer is invalid.")
    status = _screening_status(payload.answers, actual_age)
    record = EligibilityScreening(patient_id=patient.id, user_id=user.id, protocol_version=payload.protocol_version, age_years=actual_age, answers=payload.answers, eligible=status == "eligible")
    db.add(record)
    db.flush()
    _audit(db, user, "eligibility_screening_recorded", "eligibility_screening", str(record.id), {"status": status})
    db.commit()
    db.refresh(record)
    return {"id": record.id, "patient_id": record.patient_id, "age_years": record.age_years, "protocol_version": record.protocol_version, "answers": record.answers, "eligible": record.eligible, "status": status, "created_at": record.created_at}


@app.get("/api/screenings", response_model=list[ScreeningView])
def screening_history(patient_id: int | None = Query(default=None, ge=1), db: Session = Depends(get_session), user: User = Depends(require_staff)):
    query = select(EligibilityScreening)
    if patient_id is not None:
        if not db.get(Patient, patient_id):
            raise HTTPException(status_code=404, detail="Patient not found.")
        query = query.where(EligibilityScreening.patient_id == patient_id)
    rows = db.scalars(query.order_by(EligibilityScreening.created_at.desc(), EligibilityScreening.id.desc()))
    return [{"id": row.id, "patient_id": row.patient_id, "age_years": row.age_years, "protocol_version": row.protocol_version, "answers": row.answers, "eligible": row.eligible, "status": _screening_status(row.answers, row.age_years), "created_at": row.created_at} for row in rows]


@app.post("/api/assessments", response_model=AssessmentView, status_code=201)
def create_assessment(payload: AssessmentCreate, db: Session = Depends(get_session), user: User = Depends(require_staff)):
    patient = db.get(Patient, payload.patient_id)
    screening = db.get(EligibilityScreening, payload.screening_id)
    if not patient or not screening or screening.patient_id != patient.id or screening.user_id != user.id or not screening.eligible or _age(patient.date_of_birth) != screening.age_years:
        raise HTTPException(status_code=422, detail="A current eligible screening for this patient and assessor is required.")
    if payload.model_version != "ILLUSTRATIVE-0.2":
        raise HTTPException(status_code=422, detail="Only the ordinary illustrative assessment can be stored here.")
    if payload.risk_band_version != RISK_BAND_VERSION or classify_risk(payload.risk) != payload.risk_band:
        raise HTTPException(status_code=422, detail="Risk category must match the unrounded probability and declared classification version.")
    record = AssessmentRecord(patient_id=patient.id, user_id=user.id, assessment_date=payload.assessment_date, risk=payload.risk, risk_band=payload.risk_band, risk_band_version=payload.risk_band_version, model_version=payload.model_version, inputs=payload.inputs, explanation=payload.explanation, guidance=payload.guidance, guidance_rules=payload.guidance_rules, preassessment_version=payload.preassessment_version, research_only=False, clinical_deployment_authorized=False)
    db.add(record)
    db.flush()
    _audit(db, user, "illustrative_assessment_saved", "assessment", str(record.id), {"model_version": record.model_version})
    db.commit()
    db.refresh(record)
    return _assessment_view(record)


@app.get("/api/assessments", response_model=list[AssessmentView])
def assessment_history(patient_id: int | None = Query(default=None, ge=1), db: Session = Depends(get_session), user: User = Depends(require_staff)):
    query = select(AssessmentRecord)
    if patient_id is not None:
        query = query.where(AssessmentRecord.patient_id == patient_id)
    rows = db.scalars(query.order_by(AssessmentRecord.assessment_date.desc(), AssessmentRecord.id.desc()))
    return [_assessment_view(row) for row in rows]


@app.post("/api/intakes", response_model=IntakeView, status_code=201)
def create_intake(payload: IntakeCreate, db: Session = Depends(get_session), user: User = Depends(require_staff)):
    patient = db.get(Patient, payload.patient_id)
    screening = db.get(EligibilityScreening, payload.screening_id)
    snapshot = payload.snapshot
    if (not patient or not screening or screening.patient_id != patient.id or screening.user_id != user.id
            or not screening.eligible or _age(patient.date_of_birth) != screening.age_years):
        raise HTTPException(status_code=422, detail="A current eligible screening for this patient and assessor is required.")
    if snapshot.get("patientId") != patient.id or snapshot.get("userId") != user.id or snapshot.get("schema") != "PINTIG-INTAKE-27-20261103" or "risk" in snapshot or "cif" in snapshot:
        raise HTTPException(status_code=422, detail="Questionnaire snapshot is incompatible or contains prediction output.")
    record = QuestionnaireIntake(patient_id=patient.id, user_id=user.id, screening_id=screening.id, snapshot=snapshot)
    db.add(record)
    db.flush()
    _audit(db, user, "questionnaire_responses_saved", "questionnaire_intake", str(record.id))
    db.commit()
    db.refresh(record)
    return {"id": record.id, "patient_id": record.patient_id, "user_id": record.user_id, "screening_id": record.screening_id, "snapshot": record.snapshot, "created_at": record.created_at}


@app.get("/api/intakes", response_model=list[IntakeView])
def intake_history(patient_id: int | None = Query(default=None, ge=1), db: Session = Depends(get_session), user: User = Depends(require_staff)):
    query = select(QuestionnaireIntake)
    if patient_id is not None:
        query = query.where(QuestionnaireIntake.patient_id == patient_id)
    return [{"id": row.id, "patient_id": row.patient_id, "user_id": row.user_id, "screening_id": row.screening_id, "snapshot": row.snapshot, "created_at": row.created_at} for row in db.scalars(query.order_by(QuestionnaireIntake.created_at.desc(), QuestionnaireIntake.id.desc()))]


@app.post("/api/research/predictions", response_model=ResearchPredictionResponse, status_code=201)
def research_prediction(payload: ResearchPredictionRequest, db: Session = Depends(get_session), user: User = Depends(require_staff)):
    patient = db.get(Patient, payload.patient_id)
    if not patient or not patient.fictional_demo:
        raise HTTPException(status_code=403, detail="Framingham research inference is limited to seeded fictional demo patients.")
    years = _age(patient.date_of_birth)
    screening = payload.screening
    if screening.ageYears != years or payload.predictors.age_years != years or set(screening.answers) != {"warningSigns", "cardiovascularHistory"} or any(v != "No" for v in screening.answers.values()):
        raise HTTPException(status_code=422, detail="A current, eligible aggregate screening attestation is required.")
    if patient.sex not in {"Male", "Female"} or payload.predictors.sbp_mmhg <= payload.predictors.dbp_mmhg or payload.predictors.sex_male != (1 if patient.sex == "Male" else 0):
        raise HTTPException(status_code=422, detail="Predictors do not match the patient's age/sex or valid measurement ranges.")
    try:
        inference = predict_cif(payload.predictors)
    except ModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Research inference is unavailable; no prediction was recorded.") from exc
    screening_record = EligibilityScreening(
        patient_id=patient.id, user_id=user.id, protocol_version=screening.version,
        age_years=years, answers=screening.answers, eligible=True,
    )
    db.add(screening_record)
    db.flush()
    state = artifact_status()
    prediction = ResearchPrediction(
        patient_id=patient.id, user_id=user.id, screening_id=screening_record.id,
        model_version=MODEL_VERSION, model_sha256=state["model_sha256"],
        dataset_source="Modified Framingham teaching dataset, baseline records",
        feature_schema_version=FEATURE_SCHEMA, outcome_definition=OUTCOME,
        event_mapping=EVENT_MAPPING, supported_horizon_days=3652.5,
        probability_unit="fraction", time_unit="days", predictors=payload.predictors.model_dump(),
        cif=inference["cif"], risk10=float(inference["risk10"]),
        risk_band=classify_risk(float(inference["risk10"])), risk_band_version=RISK_BAND_VERSION,
        research_only=True,
        clinical_deployment_authorized=False,
    )
    db.add(prediction)
    try:
        db.flush()
        _audit(db, user, "research_prediction_created", "research_prediction", str(prediction.id), {"model_version": MODEL_VERSION})
        db.commit()
        db.refresh(prediction)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Research output could not be persisted.")
    return {
        **inference, "prediction_id": prediction.id, "dataset_source": prediction.dataset_source,
        "feature_schema_version": FEATURE_SCHEMA, "event_mapping": EVENT_MAPPING,
        "risk_band": prediction.risk_band, "risk_band_version": prediction.risk_band_version,
        "patient_id": patient.id, "patient_record_number": patient.record_number,
        "predictors": prediction.predictors,
        "supported_horizon_days": 3652.5, "research_only": True,
        "clinical_deployment_authorized": False, "created_at": prediction.created_at,
    }


@app.get("/api/research/predictions", response_model=list[ResearchPredictionResponse])
def research_history(patient_id: int | None = Query(default=None, ge=1), db: Session = Depends(get_session), user: User = Depends(require_staff)):
    query = select(ResearchPrediction, Patient).join(Patient, Patient.id == ResearchPrediction.patient_id).where(Patient.fictional_demo.is_(True))
    if patient_id is not None:
        patient = db.get(Patient, patient_id)
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found.")
        if not patient.fictional_demo:
            raise HTTPException(status_code=403, detail="Research history is restricted to fictional demo patients.")
        query = query.where(ResearchPrediction.patient_id == patient_id)
    rows = db.execute(query.order_by(ResearchPrediction.created_at.desc(), ResearchPrediction.id.desc())).all()
    return [_research_prediction_view(item, patient) for item, patient in rows]


def _research_prediction_view(item: ResearchPrediction, patient: Patient) -> dict:
    return {
        "prediction_id": item.id, "schemaVersion": "research-7p-cif-v1", "modelVersion": item.model_version,
        "source": "local-readonly-randomForestSRC", "endpoint": "Framingham-recorded CVD; not final PURE major-CVD composite",
        "competing": "Death before recorded CVD; cause of death not verified", "risk10": item.risk10,
        "risk_band": item.risk_band, "risk_band_version": item.risk_band_version,
        "patient_id": patient.id, "patient_record_number": patient.record_number,
        "predictors": item.predictors,
        "cif": item.cif, "numberOfTrees": 500, "dataset_source": item.dataset_source,
        "feature_schema_version": item.feature_schema_version, "event_mapping": item.event_mapping,
        "supported_horizon_days": item.supported_horizon_days, "research_only": True,
        "clinical_deployment_authorized": False, "created_at": item.created_at,
    }


@app.get("/api/research/predictions/{prediction_id}", response_model=ResearchPredictionResponse)
def research_prediction_detail(prediction_id: int, patient_id: int = Query(ge=1), db: Session = Depends(get_session), user: User = Depends(require_staff)):
    row = db.execute(
        select(ResearchPrediction, Patient)
        .join(Patient, Patient.id == ResearchPrediction.patient_id)
        .where(ResearchPrediction.id == prediction_id)
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Research prediction not found.")
    item, patient = row
    if not patient.fictional_demo:
        raise HTTPException(status_code=403, detail="Research history is restricted to fictional demo patients.")
    if patient.id != patient_id:
        raise HTTPException(status_code=404, detail="Research prediction does not belong to this patient.")
    return _research_prediction_view(item, patient)


@app.get("/api/research/distribution")
def research_distribution(db: Session = Depends(get_session), user: User = Depends(require_staff)):
    rows = db.execute(
        select(ResearchPrediction, Patient)
        .join(Patient, Patient.id == ResearchPrediction.patient_id)
        .where(Patient.fictional_demo.is_(True))
        .order_by(ResearchPrediction.created_at.desc(), ResearchPrediction.id.desc())
    ).all()
    counts = {risk_band: 0 for risk_band in RISK_BANDS}
    included: list[dict] = []
    excluded = 0
    for item, patient in rows:
        # Do not assign or reinterpret categories for pre-versioned records.
        if (item.risk_band_version != RISK_BAND_VERSION or item.risk_band not in counts
                or classify_risk(item.risk10) != item.risk_band or not item.research_only
                or item.clinical_deployment_authorized):
            excluded += 1
            continue
        counts[item.risk_band] += 1
        included.append({
            "prediction_id": item.id, "patient_id": patient.id,
            "patient_record_number": patient.record_number, "risk10": item.risk10,
            "risk_band": item.risk_band, "risk_band_version": item.risk_band_version,
            "created_at": item.created_at,
        })
    total = len(included)
    return {
        "scope": "research_only_fictional_demo_predictions",
        "classification_version": RISK_BAND_VERSION,
        "total": total, "excluded": excluded,
        "categories": [
            {"category": risk_band, "count": counts[risk_band], "percentage": counts[risk_band] / total * 100 if total else 0.0}
            for risk_band in RISK_BANDS
        ],
        "predictions": included,
        "research_only": True, "clinical_deployment_authorized": False,
    }


@app.get("/api/audit")
def audit_log(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_session), user: User = Depends(current_user)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator authorization required.")
    rows = db.execute(
        select(AuditLog, User.display_name, User.email)
        .outerjoin(User, AuditLog.user_id == User.id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
    )
    return [{"id": row.id, "user_id": row.user_id, "user": f"{display_name} ({email})" if display_name and email else (f"Former user (ID {row.user_id})" if row.user_id else "System"), "action": row.action, "entity_type": row.entity_type, "entity_id": row.entity_id, "created_at": row.created_at} for row, display_name, email in rows]


@app.get("/{frontend_path:path}")
def frontend_route(frontend_path: str):
    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    requested = (FRONTEND_DIST / frontend_path).resolve()
    if requested != FRONTEND_DIST and FRONTEND_DIST not in requested.parents:
        raise HTTPException(status_code=404, detail="Not found")
    if requested.is_file():
        return FileResponse(requested)
    return FileResponse(index)
