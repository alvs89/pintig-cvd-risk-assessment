"""Create the local fictional demo accounts/patients after Alembic upgrade."""
from __future__ import annotations

import os
from datetime import date

from sqlalchemy import select

from .database import make_engine, make_session_factory
from .model_service import EVENT_MAPPING, FEATURE_SCHEMA, MODEL_VERSION, OUTCOME, artifact_status
from .models import ModelMetadata, Patient, User
from .security import password_hash
from .settings import INFERENCE_MODE

DEMO_USERS = [
    (1, "admin@pintig.demo", "System Administrator", "admin", "PINTIG_DEMO_ADMIN_PASSWORD", "Admin123!"),
    (2, "worker@pintig.demo", "Maria Santos, RN", "worker", "PINTIG_DEMO_WORKER_PASSWORD", "Worker123!"),
    (3, "joel@pintig.demo", "Joel Reyes, RN", "worker", "PINTIG_DEMO_JOEL_PASSWORD", "Worker123!"),
]
DEMO_PATIENTS = [
    (1, "Roberto", "M.", "Dela Cruz", "1968-04-17", "Male", "Quezon City"),
    (2, "Elena", "", "Reyes", "1975-07-08", "Female", "San Mateo, Rizal"),
    (3, "Antonio", "", "Santos", "1982-01-13", "Male", "Marikina City"),
    (4, "Liza", "", "Mendoza", "1971-03-12", "Female", "Pasig City"),
    (5, "Paolo", "", "Villanueva", "1988-06-21", "Male", "Antipolo City"),
    (6, "Marites", "", "Navarro", "1980-02-09", "Female", "Cainta, Rizal"),
    (7, "Corazon", "", "Bautista", "1966-05-18", "Female", "Quezon City"),
    (8, "Dennis", "", "Aquino", "1982-08-03", "Male", "Mandaluyong City"),
    (9, "Rosalinda", "", "Mercado", "1969-04-25", "Female", "Marikina City"),
    (10, "Ernesto", "", "Soriano", "1961-01-22", "Male", "San Mateo, Rizal"),
    (11, "Teresita", "", "Ramos", "1956-07-14", "Female", "Pasig City"),
]


def bootstrap() -> None:
    if os.getenv("PINTIG_ENABLE_FICTIONAL_BOOTSTRAP") != "1":
        raise SystemExit("Set PINTIG_ENABLE_FICTIONAL_BOOTSTRAP=1 to explicitly create local demo users and fictional profiles.")
    engine = make_engine()
    session = make_session_factory(engine)()
    try:
        passwords = [os.getenv(env_name, "") for _uid, _email, _name, _role, env_name, _fallback in DEMO_USERS]
        if os.getenv("PINTIG_ENVIRONMENT") == "production":
            if any(len(password) < 20 for password in passwords):
                raise RuntimeError("Set all three demo password variables to unique values of at least 20 characters.")
            if len(set(passwords)) != len(passwords):
                raise RuntimeError("Each demo account must use a different password.")
        for _uid, email, name, role, env_name, fallback in DEMO_USERS:
            password = os.getenv(env_name)
            if os.getenv("PINTIG_ENVIRONMENT") == "production" and not password:
                raise RuntimeError(f"Set {env_name} to a unique strong secret before production bootstrap.")
            password = password or fallback
            existing = session.scalar(select(User).where(User.email == email))
            if existing is None:
                session.add(User(email=email, display_name=name, role=role, active=True, password_hash=password_hash(password)))
        # The hosted Free demonstration imports its existing 25-record cohort
        # separately. Avoid creating a second, unrelated cohort on startup.
        if INFERENCE_MODE == "live":
            for pid, first, middle, last, dob, sex, locality in DEMO_PATIENTS:
                record_number = f"PNT-{pid:06d}"
                existing = session.scalar(select(Patient).where(Patient.record_number == record_number))
                if existing is None:
                    session.add(Patient(record_number=record_number, first_name=first, middle_name=middle, last_name=last, date_of_birth=date.fromisoformat(dob), sex=sex, locality=locality, facility="Community Health Center", fictional_demo=True))
        state = artifact_status()
        if state["available"] and session.scalar(select(ModelMetadata).where(ModelMetadata.model_version == MODEL_VERSION)) is None:
            session.add(ModelMetadata(model_version=MODEL_VERSION, artifact_sha256=state["model_sha256"], dataset_source="Modified Framingham teaching dataset, baseline records", outcome_definition=OUTCOME, metadata_json={"feature_schema_version": FEATURE_SCHEMA, "event_mapping": EVENT_MAPPING, "horizon_days": 3652.5, "probability_unit": "fraction", "time_unit": "days", "research_only": True, "clinical_deployment_authorized": False}, research_only=True, clinical_deployment_authorized=False))
        session.commit()
        print("Seeded local fictional demo accounts and patient profiles. Passwords were not displayed.")
    finally:
        session.close()
        engine.dispose()


if __name__ == "__main__":
    bootstrap()
