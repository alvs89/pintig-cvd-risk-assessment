"""Additively transfer the verified fictional RSF demo cohort to staging.

Default is a read-only dry run. Use --apply only after Render has run the
database migrations and explicitly bootstrapped the three demo accounts.
Credentials and row contents are never printed.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys

from dotenv import dotenv_values
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.app.database import make_engine
from backend.app.model_service import EXPECTED_MODEL_SHA256, MODEL_VERSION, validate_cif
from backend.app.models import (
    AssessmentRecord, EligibilityScreening, ModelMetadata, Patient,
    QuestionnaireIntake, ResearchPrediction, User,
)
from backend.app.risk_bands import classify_risk
from backend.app.schemas import PredictorInput

ROOT = Path(__file__).resolve().parents[2]
DEMO_NUMBERS = [f"PNT-{number:06d}" for number in range(950001, 950026)]
DEMO_EMAILS = {"admin@pintig.demo", "worker@pintig.demo", "joel@pintig.demo"}


def load_urls() -> tuple[str, str]:
    source = dotenv_values(ROOT / ".env").get("PINTIG_DATABASE_URL") or ""
    target = dotenv_values(ROOT / ".env.render.staging").get("PINTIG_DATABASE_URL") or ""
    if not source or not target:
        raise RuntimeError("Both ignored local .env and .env.render.staging database URLs are required.")
    source_url, target_url = make_url(source), make_url(target)
    if source_url.host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Source database must be local; refusing non-local source.")
    if (not target_url.host or not target_url.host.lower().endswith(".pooler.supabase.com")
            or target_url.port != 5432 or target_url.database != "postgres"
            or target_url.query.get("sslmode") != "require"):
        raise RuntimeError("Destination must be the configured TLS Session pooler for the staging Supabase project.")
    if source_url == target_url:
        raise RuntimeError("Source and destination must be different databases.")
    return source, target


def clone_values(row, *, omit: set[str] = frozenset()) -> dict:
    return {column.name: deepcopy(getattr(row, column.name))
            for column in row.__table__.columns if column.name not in omit}


def require_verified_cohort(source: Session):
    patients = list(source.scalars(select(Patient).where(
        Patient.record_number.in_(DEMO_NUMBERS), Patient.fictional_demo.is_(True)
    ).order_by(Patient.record_number)))
    if [patient.record_number for patient in patients] != DEMO_NUMBERS:
        raise RuntimeError("Expected exactly the 25 fictional PNT-950001–PNT-950025 source patients.")
    if any(patient.phone or patient.philhealth_pin for patient in patients):
        raise RuntimeError("Source cohort contains phone or PhilHealth identifiers; refusing transfer.")
    patient_ids = {patient.id for patient in patients}
    predictions = list(source.scalars(select(ResearchPrediction).where(
        ResearchPrediction.patient_id.in_(patient_ids)
    ).order_by(ResearchPrediction.patient_id, ResearchPrediction.created_at, ResearchPrediction.id)))
    per_patient = {patient_id: 0 for patient_id in patient_ids}
    for item in predictions:
        per_patient[item.patient_id] += 1
        if item.research_only is not True or item.clinical_deployment_authorized is not False:
            raise RuntimeError("Source contains a prediction without the required research-only provenance.")
        if item.model_version != MODEL_VERSION or item.model_sha256 != EXPECTED_MODEL_SHA256:
            raise RuntimeError("Source prediction does not match the pinned trained model provenance.")
        if item.risk_band != classify_risk(item.risk10) or not item.risk_band_version:
            raise RuntimeError("Source prediction classification provenance is incomplete or inconsistent.")
        predictor_names = set(PredictorInput.model_fields)
        if not isinstance(item.predictors, dict) or set(item.predictors) != predictor_names:
            raise RuntimeError("Source predictor snapshot does not match the pinned seven-predictor schema.")
        validate_cif({
            "schemaVersion": "research-7p-cif-v1", "modelVersion": item.model_version,
            "source": "local-readonly-randomForestSRC", "numberOfTrees": 500,
            "endpoint": "Framingham-recorded CVD; not final PURE major-CVD composite",
            "competing": "Death before recorded CVD; cause of death not verified",
            "risk10": item.risk10, "cif": item.cif,
        })
    if len(predictions) < len(patients) or any(count == 0 for count in per_patient.values()):
        raise RuntimeError("Every fictional source patient must have a genuine saved RSF prediction.")
    screenings = list(source.scalars(select(EligibilityScreening).where(
        EligibilityScreening.patient_id.in_(patient_ids)
    ).order_by(EligibilityScreening.id)))
    screening_by_id = {item.id: item for item in screenings}
    for item in predictions:
        if item.screening_id not in screening_by_id or screening_by_id[item.screening_id].patient_id != item.patient_id:
            raise RuntimeError("A saved prediction references a screening for a different or missing patient.")
    intakes = list(source.scalars(select(QuestionnaireIntake).where(
        QuestionnaireIntake.patient_id.in_(patient_ids)
    ).order_by(QuestionnaireIntake.id)))
    if any(item.screening_id not in screening_by_id or screening_by_id[item.screening_id].patient_id != item.patient_id for item in intakes):
        raise RuntimeError("A questionnaire snapshot references a screening for a different or missing patient.")
    assessments = list(source.scalars(select(AssessmentRecord).where(
        AssessmentRecord.patient_id.in_(patient_ids)
    ).order_by(AssessmentRecord.id)))
    referenced_user_ids = {item.user_id for item in predictions + screenings + intakes + assessments}
    users = {item.id: item for item in source.scalars(select(User).where(User.id.in_(referenced_user_ids)))}
    if set(users) != referenced_user_ids:
        raise RuntimeError("A source record references a missing user.")
    if any(user.email not in DEMO_EMAILS for user in users.values()):
        raise RuntimeError("Cohort records reference a non-demo user; refusing to transfer account data.")
    return patients, screenings, intakes, assessments, predictions, users


def transfer(*, apply: bool) -> None:
    source_url, target_url = load_urls()
    source_engine, target_engine = make_engine(source_url), make_engine(target_url)
    try:
        with Session(source_engine) as source, Session(target_engine) as target:
            patients, screenings, intakes, assessments, predictions, source_users = require_verified_cohort(source)
            existing = set(target.scalars(select(Patient.record_number).where(
                Patient.record_number.in_(DEMO_NUMBERS)
            )))
            if existing:
                raise RuntimeError("Destination already contains part of this cohort; no rows were changed. Resolve conflicts manually.")
            emails = {user.email for user in source_users.values()}
            target_users = {user.email: user for user in target.scalars(select(User).where(User.email.in_(emails)))}
            if set(target_users) != emails or any(not user.active for user in target_users.values()):
                raise RuntimeError("Destination demo accounts are missing or inactive; bootstrap accounts before transfer.")

            if not apply:
                print(f"DRY RUN PASS: {len(patients)} fictional patients, {len(screenings)} screenings, "
                      f"{len(intakes)} questionnaire snapshots, {len(assessments)} ordinary assessment records, "
                      f"and {len(predictions)} saved RSF predictions validated. No rows written.")
                return

            user_map = {source_id: target_users[user.email].id for source_id, user in source_users.items()}
            patient_map: dict[int, int] = {}
            screening_map: dict[int, int] = {}
            for row in patients:
                copied = Patient(**clone_values(row, omit={"id"}))
                target.add(copied)
                target.flush()
                patient_map[row.id] = copied.id
            for row in screenings:
                copied = EligibilityScreening(**{
                    **clone_values(row, omit={"id", "patient_id", "user_id"}),
                    "patient_id": patient_map[row.patient_id], "user_id": user_map[row.user_id],
                })
                target.add(copied)
                target.flush()
                screening_map[row.id] = copied.id
            for row in intakes:
                if row.screening_id not in screening_map:
                    raise RuntimeError("A questionnaire snapshot references a screening outside the transfer cohort.")
                target.add(QuestionnaireIntake(**{
                    **clone_values(row, omit={"id", "patient_id", "user_id", "screening_id"}),
                    "patient_id": patient_map[row.patient_id], "user_id": user_map[row.user_id],
                    "screening_id": screening_map[row.screening_id],
                }))
            for row in assessments:
                target.add(AssessmentRecord(**{
                    **clone_values(row, omit={"id", "patient_id", "user_id"}),
                    "patient_id": patient_map[row.patient_id], "user_id": user_map[row.user_id],
                }))
            model_versions = {item.model_version for item in predictions}
            known_models = set(target.scalars(select(ModelMetadata.model_version).where(ModelMetadata.model_version.in_(model_versions))))
            for row in source.scalars(select(ModelMetadata).where(ModelMetadata.model_version.in_(model_versions))):
                if row.model_version not in known_models:
                    target.add(ModelMetadata(**clone_values(row, omit={"id"})))
            for row in predictions:
                if row.screening_id not in screening_map:
                    raise RuntimeError("A saved prediction references a screening outside the transfer cohort.")
                target.add(ResearchPrediction(**{
                    **clone_values(row, omit={"id", "patient_id", "user_id", "screening_id"}),
                    "patient_id": patient_map[row.patient_id], "user_id": user_map[row.user_id],
                    "screening_id": screening_map[row.screening_id],
                }))
            target.commit()
            print(f"TRANSFER PASS: added {len(patients)} fictional patients, {len(screenings)} screenings, "
                  f"{len(intakes)} questionnaire snapshots, {len(assessments)} assessment records, "
                  f"and {len(predictions)} saved RSF predictions. Existing destination rows were not changed.")
    except Exception as exc:
        if "target" in locals():
            target.rollback()
        # Exception class only; SQLAlchemy messages can include connection URLs.
        print(f"TRANSFER FAILED ({type(exc).__name__}); no credentials or row contents were emitted.", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        source_engine.dispose()
        target_engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write the validated cohort additively")
    transfer(apply=parser.parse_args().apply)
