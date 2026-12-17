"""Seed fictional presentation patients and only persist genuine RSF outputs.

Run explicitly with PINTIG_ENABLE_RESEARCH_DEMO_SEED=1. Local use is restricted
to `pintig_dev`; hosting requires a second explicit opt-in and exact DB-name allowlist.
"""
from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import make_url

from .database import make_engine, make_session_factory
from .model_service import FEATURE_SCHEMA, MODEL_VERSION, OUTCOME, EVENT_MAPPING, ModelUnavailable, artifact_status, predict_cif
from .models import AuditLog, EligibilityScreening, ModelMetadata, Patient, QuestionnaireIntake, ResearchPrediction, User
from .risk_bands import RISK_BAND_VERSION, RISK_BANDS, classify_risk
from .schemas import PredictorInput
from .settings import DATABASE_URL

ROOT = Path(__file__).resolve().parents[2]
SEED_MARKER = "PINTIG-RSF-DEMO-SEED-2026-12-17-v1"
RANDOM_SEED = 20261217
ROSTER_SIZE = 25
PER_BAND_TARGET = 5
MAX_CANDIDATE_ATTEMPTS = 150
RECORD_START = 950001
WORKER_EMAIL = "worker@pintig.demo"
SCREENING_VERSION = "PINTIG-AGGREGATE-PHILPEN2022-2"
SCREENING_ANSWERS = {"warningSigns": "No", "cardiovascularHistory": "No"}
NODE_SNAPSHOT_BUILDER = ROOT / "scripts" / "build-demo-intake-snapshots.ts"

FIRST_NAMES_MALE = (
    "Fictional Amihan", "Demo Bayani", "Synthetic Dalisay", "Fictional Hiraya", "Demo Isagani",
    "Synthetic Luntian", "Fictional Makisig", "Demo Silayan", "Synthetic Tala", "Fictional Ulap",
    "Demo Alon", "Synthetic Bituin", "Fictional Diwa", "Demo Habagat", "Synthetic Kidlat",
)
FIRST_NAMES_FEMALE = (
    "Fictional Alon", "Demo Amihan", "Synthetic Bituin", "Fictional Diwa", "Demo Hiraya",
    "Synthetic Liwayway", "Fictional Tala", "Demo Sinag", "Synthetic Ulap", "Fictional Sinta",
    "Demo Mayumi", "Synthetic Mutya", "Fictional Luningning", "Demo Lakambini", "Synthetic Saya",
)
LAST_NAMES = (
    "Sample", "Demonstration", "Fiction", "Synthetic", "Illustrative", "Placeholder", "Research",
    "Practice", "Training", "Presentation", "Example", "Mock", "Prototype", "Scenario", "Model",
    "Dalisay", "Sampaguita", "Liwanag", "Mapagbigay", "Maliwanag", "Payapa", "Masinop",
    "Matatag", "Masaya", "Mabini",
)
LOCALITIES = (
    "Fictional Demo District A", "Fictional Demo District B", "Fictional Demo District C",
    "Synthetic Demo Zone 1", "Synthetic Demo Zone 2",
)


@dataclass
class Candidate:
    attempt: int
    target_band: str
    predictors: PredictorInput
    inference: dict
    actual_band: str


def _candidate(target: str, rng: random.Random) -> PredictorInput:
    """Generate plausible supported inputs; category always comes from inference."""
    if target == "Very Low":
        age, sex_male = rng.randint(35, 46), rng.choices((0, 1), (9, 1))[0]
        sbp, bmi, smoker, medication = rng.randint(88, 116), round(rng.uniform(18.5, 25.0), 1), 0, 0
    elif target == "Low":
        age, sex_male = rng.randint(42, 58), rng.choices((0, 1), (8, 2))[0]
        sbp, bmi, smoker, medication = rng.randint(118, 146), round(rng.uniform(19, 30), 1), 0, 0
    elif target == "Moderate":
        age, sex_male = rng.randint(45, 64), rng.randint(0, 1)
        sbp, bmi, smoker, medication = rng.randint(125, 166), round(rng.uniform(21, 34), 1), rng.choices((0, 1), (6, 4))[0], rng.choices((0, 1), (7, 3))[0]
    elif target == "High":
        age, sex_male = rng.randint(55, 70), rng.randint(0, 1)
        sbp, bmi, smoker, medication = rng.randint(145, 190), round(rng.uniform(23, 39), 1), rng.choices((0, 1), (3, 7))[0], rng.choices((0, 1), (4, 6))[0]
    else:
        age, sex_male = rng.randint(63, 70), rng.choices((0, 1), (4, 6))[0]
        sbp, bmi, smoker, medication = rng.randint(178, 240), round(rng.uniform(28, 46), 1), 1, 1
    dbp = min(rng.randint(55, 135), sbp - rng.randint(15, 45))
    dbp = max(45, dbp)
    return PredictorInput(
        age_years=age, sex_male=sex_male, sbp_mmhg=sbp, dbp_mmhg=dbp,
        bmi_kg_m2=bmi, current_smoker=smoker, bp_medication=medication,
    )


def _birth_date(age: int, slot: int, today: date) -> date:
    month = (slot * 5 - 1) % 12 + 1
    day = 15
    year = today.year - age
    birthday = date(year, month, day)
    if birthday > today:
        birthday = date(year - 1, month, day)
    return birthday


def _collect_candidates() -> tuple[list[Candidate], int]:
    rng = random.Random(RANDOM_SEED)
    chosen: dict[str, list[Candidate]] = {band: [] for band in RISK_BANDS}
    pool: list[Candidate] = []
    attempts_by_target: Counter[str] = Counter()
    attempts = 0
    status = artifact_status()
    if not status["available"]:
        raise ModelUnavailable(status["reason"])
    for attempts in range(1, MAX_CANDIDATE_ATTEMPTS + 1):
        deficient = [band for band in RISK_BANDS if len(chosen[band]) < PER_BAND_TARGET]
        if not deficient:
            break
        target = min(deficient, key=lambda band: (attempts_by_target[band], RISK_BANDS.index(band)))
        attempts_by_target[target] += 1
        predictors = _candidate(target, rng)
        inference = predict_cif(predictors)
        actual_band = classify_risk(float(inference["risk10"]))
        candidate = Candidate(attempts, target, predictors, inference, actual_band)
        pool.append(candidate)
        if len(chosen[actual_band]) < PER_BAND_TARGET:
            chosen[actual_band].append(candidate)
        if attempts % 20 == 0:
            print(f"Inference candidates: {attempts}/{MAX_CANDIDATE_ATTEMPTS}; accepted bands: "
                  + ", ".join(f"{band}={len(chosen[band])}" for band in RISK_BANDS), flush=True)

    selected: list[Candidate] = [candidate for band in RISK_BANDS for candidate in chosen[band]]
    selected_attempts = {candidate.attempt for candidate in selected}
    # If any band is unreachable within the bounded search, fill remaining roster
    # slots using already inferred candidates, favoring the least represented band.
    while len(selected) < ROSTER_SIZE:
        remaining = [candidate for candidate in pool if candidate.attempt not in selected_attempts]
        if not remaining:
            break
        current = Counter(candidate.actual_band for candidate in selected)
        candidate = min(remaining, key=lambda item: (current[item.actual_band], item.attempt))
        selected.append(candidate)
        selected_attempts.add(candidate.attempt)
    if len(selected) < ROSTER_SIZE:
        raise RuntimeError(f"Only {len(selected)} actual model profiles were available after {attempts} attempts.")
    return selected[:ROSTER_SIZE], attempts


def _make_snapshots(jobs: list[dict]) -> list[dict]:
    node = shutil.which("node")
    tsx = shutil.which("tsx")
    local_tsx = ROOT / "node_modules" / "tsx" / "dist" / "cli.mjs"
    if not node or not NODE_SNAPSHOT_BUILDER.is_file() or (not tsx and not local_tsx.is_file()):
        raise RuntimeError("Node.js, tsx, and the checked-in questionnaire snapshot builder are required to create complete valid 27-item snapshots.")
    try:
        result = subprocess.run(
            [tsx, str(NODE_SNAPSHOT_BUILDER)] if tsx else [node, str(local_tsx), str(NODE_SNAPSHOT_BUILDER)],
            input=json.dumps(jobs), text=True, capture_output=True, cwd=ROOT,
            timeout=120, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("The 27-item questionnaire snapshot builder could not complete.") from exc
    if result.returncode != 0:
        raise RuntimeError("Synthetic questionnaire validation failed in the existing 27-item feature protocol.")
    try:
        snapshots = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Questionnaire snapshot builder returned invalid JSON.") from exc
    if not isinstance(snapshots, list) or len(snapshots) != len(jobs):
        raise RuntimeError("Questionnaire snapshot builder returned an unexpected record count.")
    for snapshot in snapshots:
        if snapshot.get("schema") != "PINTIG-INTAKE-27-20261103" or snapshot.get("incomplete") or snapshot.get("issues") or snapshot.get("modelStatus") != "blocked":
            raise RuntimeError("A questionnaire was incomplete, invalid, or incorrectly represented as an RSF result.")
        if "risk" in snapshot or "cif" in snapshot:
            raise RuntimeError("Questionnaire snapshot unexpectedly contains prediction output.")
    return snapshots


def _existing_seed_state(factory) -> tuple[str, dict[str, int] | None]:
    record_numbers = [f"PNT-{RECORD_START + n:06d}" for n in range(ROSTER_SIZE)]
    with factory() as db:
        found = list(db.scalars(select(Patient).where(Patient.record_number.in_(record_numbers))))
        if not found:
            return "new", None
        if len(found) != ROSTER_SIZE or any(not patient.fictional_demo for patient in found):
            raise RuntimeError("A partial or unrelated PNT-95xxxx record exists; refusing to overwrite or clean any patient data.")
        patient_ids = [patient.id for patient in found]
        intakes = list(db.scalars(select(QuestionnaireIntake).where(QuestionnaireIntake.patient_id.in_(patient_ids))))
        predictions = list(db.scalars(select(ResearchPrediction).where(ResearchPrediction.patient_id.in_(patient_ids))))
        screenings = list(db.scalars(select(EligibilityScreening).where(EligibilityScreening.patient_id.in_(patient_ids))))
        intake_counts = Counter(intake.patient_id for intake in intakes if intake.snapshot.get("demoSeed") == SEED_MARKER)
        prediction_counts = Counter(prediction.patient_id for prediction in predictions)
        screening_counts = Counter(screening.patient_id for screening in screenings if screening.eligible)
        if (intake_counts != Counter({patient_id: 1 for patient_id in patient_ids})
                or prediction_counts != Counter({patient_id: 1 for patient_id in patient_ids})
                or screening_counts != Counter({patient_id: 1 for patient_id in patient_ids})
                or any(prediction.risk_band_version != RISK_BAND_VERSION
                       or prediction.risk_band != classify_risk(prediction.risk10)
                       or not prediction.research_only or prediction.clinical_deployment_authorized
                       for prediction in predictions)):
            raise RuntimeError("The seeded roster is incomplete; refusing automatic modification or cleanup.")
        return "complete", dict(Counter(item.risk_band for item in predictions if item.risk_band_version == RISK_BAND_VERSION and item.risk_band))


def seed_research_demo() -> dict:
    if os.getenv("PINTIG_ENABLE_RESEARCH_DEMO_SEED") != "1":
        raise SystemExit("Explicitly enable fictional seeding with PINTIG_ENABLE_RESEARCH_DEMO_SEED=1.")
    if not DATABASE_URL or make_url(DATABASE_URL).get_backend_name() != "postgresql":
        raise RuntimeError("Fictional research seeding requires PostgreSQL.")
    database_name = make_url(DATABASE_URL).database or ""
    hosted_opt_in = os.getenv("PINTIG_ENABLE_HOSTED_RESEARCH_DEMO_SEED") == "1"
    hosted_allowlist = os.getenv("PINTIG_HOSTED_DEMO_DATABASE_NAME", "")
    if database_name != "pintig_dev" and not (hosted_opt_in and hosted_allowlist == database_name and not database_name.lower().endswith("test")):
        raise RuntimeError("Use pintig_dev locally. Hosted seeding additionally requires PINTIG_ENABLE_HOSTED_RESEARCH_DEMO_SEED=1 and an exact PINTIG_HOSTED_DEMO_DATABASE_NAME allowlist matching the configured database.")
    if not shutil.which("node"):
        raise RuntimeError("Node.js is required for the existing validated questionnaire snapshot builder.")
    engine = make_engine()
    factory = make_session_factory(engine)
    try:
        state, existing_counts = _existing_seed_state(factory)
        if state == "complete":
            summary = {
                "status": "already_seeded", "patients": ROSTER_SIZE,
                "research_predictions": ROSTER_SIZE, "risk_band_version": RISK_BAND_VERSION,
                "categories": {band: (existing_counts or {}).get(band, 0) for band in RISK_BANDS},
                "research_only": True, "clinical_deployment_authorized": False,
            }
            print(json.dumps(summary, sort_keys=True))
            return summary

        with factory() as db:
            worker = db.scalar(select(User).where(User.email == WORKER_EMAIL, User.active.is_(True)))
            if not worker:
                raise RuntimeError("Run the explicitly enabled fictional bootstrap first to create the demo worker account.")
            worker_id = worker.id
            model_metadata = db.scalar(select(ModelMetadata).where(ModelMetadata.model_version == MODEL_VERSION))
            if not model_metadata or not model_metadata.research_only or model_metadata.clinical_deployment_authorized:
                raise RuntimeError("The research-only model metadata is missing or has an unsafe deployment status.")

        selected, attempts = _collect_candidates()
        today = date.today()
        jobs: list[dict] = []
        with factory.begin() as db:
            # Recheck under the write transaction in case another seed process ran.
            existing = db.scalar(select(Patient.id).where(Patient.record_number == f"PNT-{RECORD_START:06d}"))
            if existing is not None:
                raise RuntimeError("A concurrent seed inserted the stable presentation identifier; rerun to verify idempotency.")
            patients: list[Patient] = []
            for slot, candidate in enumerate(selected, start=1):
                predictors = candidate.predictors
                female = predictors.sex_male == 0
                given = FIRST_NAMES_FEMALE if female else FIRST_NAMES_MALE
                patient = Patient(
                    record_number=f"PNT-{RECORD_START + slot - 1:06d}",
                    first_name=given[(slot - 1) % len(given)],
                    middle_name="Fictional", last_name=LAST_NAMES[(slot - 1) % len(LAST_NAMES)],
                    date_of_birth=_birth_date(predictors.age_years, slot, today),
                    sex="Female" if female else "Male",
                    locality=LOCALITIES[(slot - 1) % len(LOCALITIES)],
                    facility="PINTIG Fictional Demonstration Clinic",
                    phone="", philhealth_pin="", fictional_demo=True,
                )
                patients.append(patient)
                db.add(patient)
            db.flush()

            screenings: list[EligibilityScreening] = []
            for patient, candidate in zip(patients, selected, strict=True):
                # Database-level and API-level age/sex/safety invariants must agree.
                age = today.year - patient.date_of_birth.year - ((today.month, today.day) < (patient.date_of_birth.month, patient.date_of_birth.day))
                if age != candidate.predictors.age_years or patient.sex != ("Male" if candidate.predictors.sex_male else "Female"):
                    raise RuntimeError("Synthetic demographics disagree with the actual RSF predictor profile.")
                screening = EligibilityScreening(
                    patient_id=patient.id, user_id=worker_id, protocol_version=SCREENING_VERSION,
                    age_years=age, answers=dict(SCREENING_ANSWERS), eligible=True,
                )
                screenings.append(screening)
                db.add(screening)
            db.flush()

            for slot, (patient, candidate) in enumerate(zip(patients, selected, strict=True), start=1):
                jobs.append({
                    "patient": {
                        "id": patient.id, "record": patient.record_number,
                        "first": patient.first_name, "middle": patient.middle_name,
                        "last": patient.last_name, "dob": patient.date_of_birth.isoformat(),
                        "sex": patient.sex, "locality": patient.locality,
                        "facility": patient.facility, "phone": "", "pin": "",
                    },
                    "workerId": worker_id, "templateId": (candidate.attempt - 1) % 11 + 1,
                    "predictors": candidate.predictors.model_dump(), "seedMarker": SEED_MARKER,
                })
            snapshots = _make_snapshots(jobs)
            for patient, screening, candidate, snapshot in zip(patients, screenings, selected, snapshots, strict=True):
                db.add(QuestionnaireIntake(patient_id=patient.id, user_id=worker_id, screening_id=screening.id, snapshot=snapshot))
                result = candidate.inference
                if not result.get("cif", {}).get("probabilities") or classify_risk(float(result["risk10"])) != candidate.actual_band:
                    raise RuntimeError("Actual inference result failed CIF/category consistency checks.")
                db.add(ResearchPrediction(
                    patient_id=patient.id, user_id=worker_id, screening_id=screening.id,
                    model_version=MODEL_VERSION, model_sha256=artifact_status()["model_sha256"],
                    dataset_source="Modified Framingham teaching dataset, baseline records",
                    feature_schema_version=FEATURE_SCHEMA, outcome_definition=OUTCOME,
                    event_mapping=EVENT_MAPPING, supported_horizon_days=3652.5,
                    probability_unit="fraction", time_unit="days",
                    predictors=candidate.predictors.model_dump(), cif=result["cif"],
                    risk10=float(result["risk10"]), risk_band=candidate.actual_band,
                    risk_band_version=RISK_BAND_VERSION, research_only=True,
                    clinical_deployment_authorized=False,
                ))
                db.add(AuditLog(
                    user_id=worker_id, action="fictional_research_demo_seeded",
                    entity_type="research_prediction", entity_id=patient.record_number,
                    detail={"seed_version": SEED_MARKER, "model_version": MODEL_VERSION,
                            "risk_band": candidate.actual_band, "research_only": True},
                ))
        counts = Counter(candidate.actual_band for candidate in selected)
        summary = {
            "status": "seeded", "seed": RANDOM_SEED, "patients": len(selected),
            "eligibility_screenings": len(selected), "completed_questionnaires": len(selected),
            "actual_rsf_predictions": len(selected), "candidate_inferences": attempts,
            "risk_band_version": RISK_BAND_VERSION,
            "categories": {band: counts.get(band, 0) for band in RISK_BANDS},
            "unpopulated_target_categories": [band for band in RISK_BANDS if counts.get(band, 0) < PER_BAND_TARGET],
            "research_only": True, "clinical_deployment_authorized": False,
        }
        print(json.dumps(summary, sort_keys=True))
        return summary
    finally:
        engine.dispose()


if __name__ == "__main__":
    seed_research_demo()
