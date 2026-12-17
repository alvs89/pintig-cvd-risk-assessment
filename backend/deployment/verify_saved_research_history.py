"""Read-only authenticated API verification of the real fictional RSF cohort."""
from __future__ import annotations

import argparse
import os
from datetime import date
from pathlib import Path
from math import isclose
from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
_parser = argparse.ArgumentParser(description=__doc__)
_parser.add_argument("--source", action="store_true", help="verify the local .env source database instead of staging")
_args = _parser.parse_args()
load_dotenv(ROOT / (".env" if _args.source else ".env.render.staging"), override=True)
if _args.source:
    os.environ["PINTIG_INFERENCE_MODE"] = "disabled"

from backend.app.database import make_engine
from backend.app.main import app
from backend.app.model_service import EXPECTED_MODEL_SHA256, MODEL_VERSION, validate_cif
from backend.app.models import EligibilityScreening, Patient, QuestionnaireIntake, ResearchPrediction, User
from backend.app.schemas import PredictorInput
from backend.app.security import issue_token
from backend.app.risk_bands import RISK_BAND_VERSION, classify_risk


def main() -> None:
    engine = make_engine()
    try:
        with Session(engine) as db:
            patients = list(db.scalars(select(Patient).where(
                Patient.record_number.between("PNT-950001", "PNT-950025"),
                Patient.fictional_demo.is_(True),
            ).order_by(Patient.record_number)))
            if len(patients) != 25:
                raise RuntimeError("Expected 25 fictional imported patients.")
            user = db.scalar(select(User).where(User.email == "worker@pintig.demo", User.active.is_(True)))
            if not user:
                raise RuntimeError("The staged demo worker account is missing or inactive.")
            admin = db.scalar(select(User).where(User.email == "admin@pintig.demo", User.active.is_(True)))
            if not admin:
                raise RuntimeError("The staged administrator account is missing or inactive.")
            patient_ids = [patient.id for patient in patients]
            expected = list(db.scalars(select(ResearchPrediction).where(
                ResearchPrediction.patient_id.in_(patient_ids)
            )))
            if len(expected) < 25 or any(
                row.research_only is not True or row.clinical_deployment_authorized is not False
                or row.model_version != MODEL_VERSION or row.model_sha256 != EXPECTED_MODEL_SHA256
                or set(row.predictors or {}) != set(PredictorInput.model_fields)
                for row in expected
            ):
                raise RuntimeError("Persisted records do not match the pinned research-only prediction provenance.")
            expected_cohort_ids = {row.id for row in expected}
            tokens = {user.role: issue_token(user), admin.role: issue_token(admin)}
            prediction_by_patient = {row.patient_id: row for row in expected}
            intakes = list(db.scalars(select(QuestionnaireIntake).where(
                QuestionnaireIntake.patient_id.in_(patient_ids)
            )))
            screenings = list(db.scalars(select(EligibilityScreening).where(
                EligibilityScreening.patient_id.in_(patient_ids)
            )))
            if len(intakes) != 25 or len(screenings) < 25:
                raise RuntimeError("Expected persisted questionnaires and linked eligibility screenings for all 25 patients.")
            screening_by_id = {row.id: row for row in screenings}
            patient_by_id = {row.id: row for row in patients}
            for intake in intakes:
                patient = patient_by_id[intake.patient_id]
                screening = screening_by_id.get(intake.screening_id)
                prediction = prediction_by_patient.get(intake.patient_id)
                snapshot = intake.snapshot or {}
                raw = snapshot.get("rawResponses", {})
                consistency = snapshot.get("rsfPredictorConsistency", {})
                if not screening or not screening.eligible or not prediction or not raw:
                    raise RuntimeError("A saved questionnaire is missing its eligible screening or research prediction.")
                if set(consistency) != {
                    "sbp_mmhg", "dbp_mmhg", "bmi_kg_m2", "current_smoker", "bp_medication"
                } or screening.answers != (snapshot.get("eligibility") or {}).get("answers"):
                    raise RuntimeError("Questionnaire screening link or predictor mapping metadata is invalid.")
                measured = {
                    "sbp_mmhg": (float(raw["sbp1"]) + float(raw["sbp2"])) / 2,
                    "dbp_mmhg": (float(raw["dbp1"]) + float(raw["dbp2"])) / 2,
                    "bmi_kg_m2": float(raw["illustrativeWeight"]) / (float(raw["illustrativeHeight"]) / 100) ** 2,
                    "current_smoker": int(raw["smokeCurrent"] == "1 = Yes"),
                    "bp_medication": int(raw["bpMed"] == "1 = yes, now"),
                }
                if any(
                    not isclose(float(measured[key]), float(consistency[key]), abs_tol=0.05)
                    or float(prediction.predictors[key]) != float(consistency[key])
                    for key in measured
                ):
                    raise RuntimeError("Saved questionnaire answers do not reproduce the RSF predictor snapshot.")
                if int(prediction.predictors["age_years"]) != (date.today().year - patient.date_of_birth.year - ((date.today().month, date.today().day) < (patient.date_of_birth.month, patient.date_of_birth.day))) or int(prediction.predictors["sex_male"]) != int(patient.sex == "Male"):
                    raise RuntimeError("Saved patient demographics do not match the RSF predictor snapshot.")
    finally:
        engine.dispose()

    headers = {role: {"Authorization": f"Bearer {token}"} for role, token in tokens.items()}
    with TestClient(app) as client:
        health = client.get("/health")
        if health.status_code != 200 or health.json().get("database_connected") is not True:
            raise RuntimeError("API or database health check failed.")
        if health.json().get("live_inference_enabled") is not False:
            raise RuntimeError("Hosted staging must have live inference explicitly disabled.")
        if health.json().get("saved_research_results_available") is not True:
            raise RuntimeError("Health does not detect the imported saved research cohort.")
        response = client.get("/api/research/predictions", headers=headers["worker"])
        if response.status_code != 200:
            raise RuntimeError("Authenticated saved-history endpoint failed.")
        saved_rows = response.json()
        if len(saved_rows) != len(patient_ids) or {row.get("patient_id") for row in saved_rows} != set(patient_ids) or any(
                row.get("research_only") is not True
                or row.get("clinical_deployment_authorized") is not False
                or row.get("modelVersion") != MODEL_VERSION
                or row.get("risk_band_version") != RISK_BAND_VERSION
                or row.get("risk_band") != classify_risk(row.get("risk10", -1))
                or len(row.get("predictors", {})) != 7
                or not isinstance(row.get("cif", {}).get("times"), list)
                or not isinstance(row.get("cif", {}).get("probabilities"), list)
                for row in saved_rows
            ):
            raise RuntimeError("Saved history is missing or fails patient/provenance/CIF validation.")
        for row in saved_rows:
            validate_cif({
                "schemaVersion": row["schemaVersion"], "modelVersion": row["modelVersion"],
                "source": row["source"], "numberOfTrees": row["numberOfTrees"],
                "endpoint": row["endpoint"], "competing": row["competing"],
                "risk10": row["risk10"], "cif": row["cif"],
            })
        total = len(saved_rows)
        distribution = client.get("/api/research/distribution", headers=headers["worker"])
        screening_response = client.get("/api/screenings", headers=headers["worker"])
        intake_response = client.get("/api/intakes", headers=headers["worker"])
        for role_headers in headers.values():
            for path in ("/api/patients", "/api/research/distribution"):
                if client.get(path, headers=role_headers).status_code != 200:
                    raise RuntimeError("Administrator and healthcare-worker access checks failed for persisted workspace data.")
        if (distribution.status_code != 200 or distribution.json().get("total", -1) < total
                or sum(item.get("count", 0) for item in distribution.json().get("categories", [])) != distribution.json().get("total")
                or not expected_cohort_ids.issubset({item.get("prediction_id") for item in distribution.json().get("predictions", [])})
                or any(item.get("count") != 5 for item in distribution.json().get("categories", []))
                or screening_response.status_code != 200 or len(screening_response.json()) < 27
                or intake_response.status_code != 200 or len(intake_response.json()) != 25):
            category_summary = [(item.get("category"), item.get("count")) for item in distribution.json().get("categories", [])] if distribution.status_code == 200 else []
            raise RuntimeError(f"Persisted cohort verification failed (predictions={total}, categories={category_summary}, screenings_http={screening_response.status_code}, intakes_http={intake_response.status_code}, screening_count={len(screening_response.json()) if screening_response.status_code == 200 else 'unavailable'}, intake_count={len(intake_response.json()) if intake_response.status_code == 200 else 'unavailable'}).")
    print(f"PASS: read-only authenticated API returned {total} persisted RSF predictions for 25 fictional patients, {len(screening_response.json())} saved eligibility screenings, and {len(intake_response.json())} questionnaire snapshots; all five categories contain five records; questionnaire inputs reproduce saved model predictors; CIF and provenance validated; Administrator and Healthcare Worker access passed. Live inference is disabled.")


if __name__ == "__main__":
    main()
