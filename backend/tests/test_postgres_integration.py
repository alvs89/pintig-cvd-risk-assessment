"""Destructive end-to-end test. Run only against a dedicated *_test database."""
from __future__ import annotations

import json
import os
import unittest
from datetime import date
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = dotenv_values(ROOT / ".env")
TEST_URL = os.getenv("PINTIG_TEST_DATABASE_URL") or ENV_FILE.get("PINTIG_TEST_DATABASE_URL", "")
MAIN_URL = os.getenv("PINTIG_DATABASE_URL") or ENV_FILE.get("PINTIG_DATABASE_URL", "")


@unittest.skipUnless(TEST_URL, "Set PINTIG_TEST_DATABASE_URL to a dedicated PostgreSQL *_test database.")
class PostgreSQLWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_url = make_url(TEST_URL)
        main_url = make_url(MAIN_URL) if MAIN_URL else None
        if test_url.get_backend_name() != "postgresql" or not (test_url.database or "").endswith("_test"):
            raise RuntimeError("Refusing PostgreSQL integration test: test database must be PostgreSQL and end in _test.")
        if main_url and (test_url.host, test_url.port, test_url.database) == (main_url.host, main_url.port, main_url.database):
            raise RuntimeError("Refusing PostgreSQL integration test: test database is the application database.")

        os.environ["PINTIG_DATABASE_URL"] = TEST_URL
        from alembic import command
        from alembic.config import Config
        from fastapi.testclient import TestClient
        from sqlalchemy import create_engine, text
        from sqlalchemy.orm import Session
        from backend.app.database import Base, get_session, make_session_factory
        from backend.app.main import app
        from backend.app.models import AssessmentRecord, AuditLog, EligibilityScreening, Patient, QuestionnaireIntake, ResearchPrediction, User
        from backend.app.security import password_hash

        cls.engine = create_engine(TEST_URL, pool_pre_ping=True)
        with cls.engine.connect() as connection:
            identity = connection.execute(text("SELECT current_database(), current_user")).one()
        if identity[0] != test_url.database or identity[1] != test_url.username:
            raise RuntimeError("Connected PostgreSQL identity does not match the dedicated integration-test URL.")

        # This is deliberately limited to the *_test database verified above.
        with cls.engine.begin() as connection:
            connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
            connection.execute(text("CREATE SCHEMA public AUTHORIZATION CURRENT_USER"))
        config = Config(str(ROOT / "alembic.ini"))
        command.upgrade(config, "head")
        with cls.engine.connect() as connection:
            protected_tables = connection.execute(text("""
                SELECT c.relname, c.relrowsecurity
                FROM pg_class AS c
                JOIN pg_namespace AS n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public'
                  AND c.relname IN (
                    'users', 'patients', 'eligibility_screenings',
                    'research_predictions', 'assessment_records',
                    'questionnaire_intakes', 'audit_logs', 'model_metadata'
                  )
                ORDER BY c.relname
            """)).all()
            if {name for name, enabled in protected_tables if enabled} != {name for name, _enabled in protected_tables}:
                raise RuntimeError("Refusing to test: PINTIG tables do not all have RLS enabled.")
            if len(protected_tables) != 8:
                raise RuntimeError("Refusing to test: expected all eight PINTIG application tables after migration.")
            api_roles = connection.execute(text("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')")).scalars().all()
            for role in api_roles:
                for table in ("users", "patients", "eligibility_screenings", "research_predictions", "assessment_records", "questionnaire_intakes", "audit_logs", "model_metadata"):
                    can_select = connection.execute(text("SELECT has_table_privilege(CAST(:role AS name), CAST(:table AS text), 'SELECT')"), {"role": role, "table": f"public.{table}"}).scalar_one()
                    if can_select:
                        raise RuntimeError(f"Refusing to test: Data API role {role!r} can SELECT PINTIG table {table!r}.")
        cls.factory = make_session_factory(cls.engine)
        with cls.factory() as db:
            user = User(email="worker@pintig.demo", display_name="Test Worker", role="worker", password_hash=password_hash("Worker123!"), active=True)
            fictional = Patient(record_number="PNT-000001", first_name="Fictional", middle_name="", last_name="Demo", date_of_birth=date(1968, 4, 17), sex="Male", locality="Test", facility="Test Facility", fictional_demo=True)
            db.add_all([user, fictional])
            db.flush()
            cls.fictional_patient_id = fictional.id
            cls.worker_id = user.id
            db.commit()

        def session_override():
            with Session(cls.engine, expire_on_commit=False) as db:
                yield db

        cls.app = app
        cls.original_overrides = app.dependency_overrides.copy()
        app.dependency_overrides[get_session] = session_override
        cls.TestClient = TestClient

    @classmethod
    def tearDownClass(cls):
        cls.app.dependency_overrides.clear()
        cls.app.dependency_overrides.update(cls.original_overrides)
        cls.engine.dispose()

    def test_authenticated_postgres_workflows_and_actual_rsf_cif_survive_new_client(self):
        client = self.TestClient(self.app)
        login = client.post("/api/auth/login", json={"email": "worker@pintig.demo", "password": "Worker123!"})
        self.assertEqual(login.status_code, 200, login.text)
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        patient = client.post("/api/patients", headers=headers, json={
            "record_number": "PNT-000002", "first_name": "Fictional", "last_name": "Workflow",
            "date_of_birth": "1980-01-01", "sex": "Female", "locality": "Test locality",
        })
        self.assertEqual(patient.status_code, 201, patient.text)
        patient_id = patient.json()["id"]
        screening = client.post("/api/screenings", headers=headers, json={
            "patient_id": patient_id, "age_years": 46, "protocol_version": "PINTIG-AGGREGATE-PHILPEN2022-2",
            "answers": {"warningSigns": "No", "cardiovascularHistory": "No"},
        })
        self.assertEqual(screening.status_code, 201, screening.text)
        self.assertTrue(screening.json()["eligible"])
        intake = client.post("/api/intakes", headers=headers, json={
            "patient_id": patient_id, "screening_id": screening.json()["id"],
            "snapshot": {"schema": "PINTIG-INTAKE-27-20261103", "patientId": patient_id, "userId": self.worker_id,
                         "recordedAt": "2026-12-16T00:00:00Z", "rawResponses": {"sbp1": "128"},
                         "applicability": {"sbp1": True}, "incomplete": [], "features": {}, "featureProvenance": {}},
        })
        self.assertEqual(intake.status_code, 201, intake.text)
        assessment = client.post("/api/assessments", headers=headers, json={
            "patient_id": patient_id, "screening_id": screening.json()["id"], "assessment_date": "2026-12-16",
            "risk": 0.16, "risk_band": "Moderate", "model_version": "ILLUSTRATIVE-0.2",
            "inputs": {"integration_test": "fictional only"}, "explanation": "Integration test illustrative record",
            "guidance": "General education", "guidance_rules": [], "preassessment_version": "PINTIG-AGGREGATE-PHILPEN2022-2",
        })
        self.assertEqual(assessment.status_code, 201, assessment.text)
        self.assertFalse(assessment.json()["research_only"])

        inference = client.post("/api/research/predictions", headers=headers, json={
            "patient_id": self.fictional_patient_id,
            "predictors": {"age_years": 58, "sex_male": 1, "sbp_mmhg": 132, "dbp_mmhg": 82, "bmi_kg_m2": 27.4, "current_smoker": 0, "bp_medication": 0},
            "screening": {"version": "PINTIG-AGGREGATE-PHILPEN2022-2", "ageYears": 58, "answers": {"warningSigns": "No", "cardiovascularHistory": "No"}},
        })
        self.assertEqual(inference.status_code, 201, inference.text)
        prediction = inference.json()
        self.assertTrue(prediction["research_only"])
        self.assertFalse(prediction["clinical_deployment_authorized"])
        self.assertEqual(prediction["cif"]["times"][-1], 3652.5)
        self.assertEqual(prediction["risk10"], prediction["cif"]["probabilities"][-1])
        self.assertEqual(prediction["predictors"]["age_years"], 58)
        self.assertTrue(all(a <= b for a, b in zip(prediction["cif"]["probabilities"], prediction["cif"]["probabilities"][1:])))
        detail = client.get(f"/api/research/predictions/{prediction['prediction_id']}?patient_id={self.fictional_patient_id}", headers=headers)
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["predictors"], prediction["predictors"])
        wrong_patient = client.get(f"/api/research/predictions/{prediction['prediction_id']}?patient_id=999999", headers=headers)
        self.assertEqual(wrong_patient.status_code, 404)
        client.close()

        # New HTTP client/session factory interaction verifies committed rows
        # remain available independently of the request that wrote them.
        restarted_client = self.TestClient(self.app)
        re_login = restarted_client.post("/api/auth/login", json={"email": "worker@pintig.demo", "password": "Worker123!"})
        re_headers = {"Authorization": f"Bearer {re_login.json()['access_token']}"}
        self.assertTrue(any(row["id"] == patient_id for row in restarted_client.get("/api/patients", headers=re_headers).json()))
        self.assertTrue(any(row["id"] == assessment.json()["id"] for row in restarted_client.get("/api/assessments", headers=re_headers).json()))
        self.assertTrue(any(row["id"] == intake.json()["id"] for row in restarted_client.get("/api/intakes", headers=re_headers).json()))
        history = restarted_client.get(f"/api/research/predictions?patient_id={self.fictional_patient_id}", headers=re_headers)
        self.assertEqual(history.status_code, 200, history.text)
        self.assertTrue(any(row["prediction_id"] == prediction["prediction_id"] for row in history.json()))
        restarted_client.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
