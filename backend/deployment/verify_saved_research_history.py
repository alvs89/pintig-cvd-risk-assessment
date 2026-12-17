"""Read-only authenticated API verification of the real fictional RSF cohort."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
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
from backend.app.models import Patient, ResearchPrediction, User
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
            token = issue_token(user)
    finally:
        engine.dispose()

    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        health = client.get("/health")
        if health.status_code != 200 or health.json().get("database_connected") is not True:
            raise RuntimeError("API or database health check failed.")
        if health.json().get("live_inference_enabled") is not False:
            raise RuntimeError("Hosted staging must have live inference explicitly disabled.")
        if health.json().get("saved_research_results_available") is not True:
            raise RuntimeError("Health does not detect the imported saved research cohort.")
        total = 0
        for patient_id in patient_ids:
            response = client.get(f"/api/research/predictions?patient_id={patient_id}", headers=headers)
            if response.status_code != 200:
                raise RuntimeError("Authenticated saved-history endpoint failed.")
            rows = response.json()
            if not rows or any(
                row.get("patient_id") != patient_id or row.get("research_only") is not True
                or row.get("clinical_deployment_authorized") is not False
                or row.get("modelVersion") != MODEL_VERSION
                or row.get("risk_band_version") != RISK_BAND_VERSION
                or row.get("risk_band") != classify_risk(row.get("risk10", -1))
                or len(row.get("predictors", {})) != 7
                or not isinstance(row.get("cif", {}).get("times"), list)
                or not isinstance(row.get("cif", {}).get("probabilities"), list)
                for row in rows
            ):
                raise RuntimeError("Saved history is missing or fails patient/provenance/CIF validation.")
            for row in rows:
                validate_cif({
                    "schemaVersion": row["schemaVersion"], "modelVersion": row["modelVersion"],
                    "source": row["source"], "numberOfTrees": row["numberOfTrees"],
                    "endpoint": row["endpoint"], "competing": row["competing"],
                    "risk10": row["risk10"], "cif": row["cif"],
                })
            total += len(rows)
        distribution = client.get("/api/research/distribution", headers=headers)
        if (distribution.status_code != 200 or distribution.json().get("total", -1) < total
                or sum(item.get("count", 0) for item in distribution.json().get("categories", [])) != distribution.json().get("total")
                or not expected_cohort_ids.issubset({item.get("prediction_id") for item in distribution.json().get("predictions", [])})):
            raise RuntimeError("Saved risk-category distribution does not match persisted records.")
    print(f"PASS: read-only authenticated API returned {total} persisted RSF predictions for 25 fictional patients; CIF and category distribution match stored records. Live inference is disabled.")


if __name__ == "__main__":
    main()
