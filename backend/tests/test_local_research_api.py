from __future__ import annotations

import os
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("PINTIG_TOKEN_SECRET", "unit-test-secret-not-for-deployment-0123456789")
os.environ.setdefault("PINTIG_DATABASE_URL", "sqlite:///.tmp/pintig-api-test.db")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_session
from backend.app.main import app
from backend.app.models import AssessmentRecord, AuditLog, EligibilityScreening, Patient, QuestionnaireIntake, ResearchPrediction, User
from backend.app.security import password_hash


class ResearchApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(cls.engine)
        cls.client = TestClient(app)
        app.dependency_overrides[get_session] = cls.session_override

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        Base.metadata.drop_all(cls.engine)
        cls.engine.dispose()

    @classmethod
    def session_override(cls):
        with Session(cls.engine, expire_on_commit=False) as db:
            yield db

    def setUp(self):
        with Session(self.engine) as db:
            db.query(ResearchPrediction).delete()
            db.query(AssessmentRecord).delete()
            db.query(QuestionnaireIntake).delete()
            db.query(EligibilityScreening).delete()
            db.query(AuditLog).delete()
            db.query(Patient).delete()
            db.query(User).delete()
            db.add(User(id=1, email="worker@pintig.demo", display_name="Demo Worker", role="worker", password_hash=password_hash("Worker123!"), active=True))
            db.add(Patient(id=1, record_number="PNT-000001", first_name="Roberto", middle_name="M.", last_name="Dela Cruz", date_of_birth=date(1968, 4, 17), sex="Male", locality="Quezon City", facility="Community Health Center", fictional_demo=True))
            db.commit()

    def token(self):
        response = self.client.post("/api/auth/login", json={"email": "worker@pintig.demo", "password": "Worker123!"})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["access_token"]

    def payload(self, **overrides):
        return {
            "patient_id": 1,
            "predictors": {"age_years": 58, "sex_male": 1, "sbp_mmhg": 132, "dbp_mmhg": 82, "bmi_kg_m2": 27.4, "current_smoker": 0, "bp_medication": 0},
            "screening": {"version": "PINTIG-AGGREGATE-PHILPEN2022-2", "ageYears": 58, "answers": {"warningSigns": "No", "cardiovascularHistory": "No"}},
            **overrides,
        }

    @unittest.skipIf(os.getenv("PINTIG_INFERENCE_MODE") == "disabled", "live RSF inference is disabled in the Free demonstration build")
    def test_authenticated_actual_rsf_inference_persists_and_reloads_cif(self):
        headers = {"Authorization": f"Bearer {self.token()}"}
        response = self.client.post("/api/research/predictions", headers=headers, json=self.payload())
        self.assertEqual(response.status_code, 201, response.text)
        first = response.json()
        self.assertTrue(first["research_only"])
        self.assertFalse(first["clinical_deployment_authorized"])
        self.assertIn(first["risk_band"], {"Very Low", "Low", "Moderate", "High", "Very High"})
        self.assertEqual(first["risk_band_version"], "WHO-2019-CVD-CATEGORIES-1.0")
        self.assertEqual(first["modelVersion"], "FRAMINGHAM-7P-RSF-RESEARCH-20261015")
        self.assertGreater(len(first["cif"]["times"]), 100)
        self.assertEqual(first["cif"]["times"][-1], 3652.5)
        probs = first["cif"]["probabilities"]
        self.assertTrue(all(0 <= value <= 1 for value in probs))
        self.assertTrue(all(left <= right for left, right in zip(probs, probs[1:])))
        self.assertEqual(probs[-1], first["risk10"])
        history = self.client.get("/api/research/predictions?patient_id=1", headers=headers)
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual(history.json()[0]["prediction_id"], first["prediction_id"])
        self.assertEqual(history.json()[0]["cif"], first["cif"])
        self.assertEqual(history.json()[0]["predictors"], first["predictors"])
        detail = self.client.get(f"/api/research/predictions/{first['prediction_id']}?patient_id=1", headers=headers)
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["predictors"], first["predictors"])
        wrong_patient = self.client.get(f"/api/research/predictions/{first['prediction_id']}?patient_id=2", headers=headers)
        self.assertEqual(wrong_patient.status_code, 404)
        distribution = self.client.get("/api/research/distribution", headers=headers)
        self.assertEqual(distribution.status_code, 200, distribution.text)
        self.assertEqual(distribution.json()["total"], 1)
        self.assertEqual(sum(row["count"] for row in distribution.json()["categories"]), 1)

    def test_access_and_eligibility_fail_closed(self):
        self.assertEqual(self.client.post("/api/research/predictions", json=self.payload()).status_code, 401)
        headers = {"Authorization": f"Bearer {self.token()}"}
        bad = self.payload()
        bad["screening"]["answers"]["warningSigns"] = "Yes"
        self.assertEqual(self.client.post("/api/research/predictions", headers=headers, json=bad).status_code, 422)

    def test_unseeded_patient_cannot_use_research_model(self):
        headers = {"Authorization": f"Bearer {self.token()}"}
        body = {"record_number": "PNT-000099", "first_name": "Sample", "last_name": "Patient", "date_of_birth": "1970-01-01", "sex": "Male", "locality": "Demo"}
        created = self.client.post("/api/patients", headers=headers, json=body)
        self.assertEqual(created.status_code, 201, created.text)
        payload = self.payload(patient_id=created.json()["id"])
        payload["predictors"]["age_years"] = 56
        payload["screening"]["ageYears"] = 56
        self.assertEqual(self.client.post("/api/research/predictions", headers=headers, json=payload).status_code, 403)

    @unittest.skipUnless(os.getenv("PINTIG_INFERENCE_MODE") == "disabled", "requires explicit disabled-inference mode")
    def test_hosted_demo_disables_new_predictions_without_writing_a_record(self):
        headers = {"Authorization": f"Bearer {self.token()}"}
        status = self.client.get("/api/model-info", headers=headers)
        self.assertEqual(status.status_code, 200, status.text)
        self.assertFalse(status.json()["available"])
        self.assertFalse(status.json()["live_inference_enabled"])
        self.assertTrue(status.json()["saved_research_results_available"])
        response = self.client.post("/api/research/predictions", headers=headers, json=self.payload())
        self.assertEqual(response.status_code, 503)
        self.assertIn("temporarily disabled", response.json()["detail"])
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(ResearchPrediction)), 0)

    def test_persistent_patient_screening_and_ordinary_assessment_are_separate_from_research(self):
        headers = {"Authorization": f"Bearer {self.token()}"}
        screening = self.client.post("/api/screenings", headers=headers, json={
            "patient_id": 1, "age_years": 58, "protocol_version": "PINTIG-AGGREGATE-PHILPEN2022-2",
            "answers": {"warningSigns": "No", "cardiovascularHistory": "No"},
        })
        self.assertEqual(screening.status_code, 201, screening.text)
        self.assertTrue(screening.json()["eligible"])
        assessment = self.client.post("/api/assessments", headers=headers, json={
            "patient_id": 1, "screening_id": screening.json()["id"], "assessment_date": "2026-12-16",
            "risk": 0.16, "risk_band": "Moderate", "model_version": "ILLUSTRATIVE-0.2",
            "inputs": {"sbp": "132", "dbp": "82", "bmi": "27.4"},
            "explanation": "Illustrative calculation", "guidance": "General education",
            "guidance_rules": [], "preassessment_version": "PINTIG-AGGREGATE-PHILPEN2022-2",
        })
        self.assertEqual(assessment.status_code, 201, assessment.text)
        saved = assessment.json()
        self.assertFalse(saved["research_only"])
        self.assertFalse(saved["clinical_deployment_authorized"])
        self.assertEqual(saved["riskBandVersion"], "WHO-2019-CVD-CATEGORIES-1.0")
        self.assertEqual(self.client.get("/api/assessments", headers=headers).json()[0]["id"], saved["id"])
        self.assertEqual(self.client.get("/api/screenings?patient_id=1", headers=headers).json()[0]["id"], screening.json()["id"])
        self.assertEqual(self.client.get("/api/research/predictions?patient_id=1", headers=headers).json(), [])
        self.assertEqual(self.client.get("/api/audit", headers=headers).status_code, 403)
        with Session(self.engine) as db:
            db.add(User(email="admin@pintig.demo", display_name="Demo Administrator", role="admin", password_hash=password_hash("Admin123!"), active=True))
            db.commit()
        admin_login = self.client.post("/api/auth/login", json={"email": "admin@pintig.demo", "password": "Admin123!"})
        self.assertEqual(admin_login.status_code, 200, admin_login.text)
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
        audit = self.client.get("/api/audit", headers=admin_headers)
        self.assertEqual(audit.status_code, 200, audit.text)
        assessment_event = next(row for row in audit.json() if row["action"] == "illustrative_assessment_saved")
        self.assertEqual(assessment_event["user"], "Demo Worker (worker@pintig.demo)")
        self.assertEqual(assessment_event["entity_id"], str(saved["id"]))

    def test_patient_registration_and_update_persist_profile(self):
        headers = {"Authorization": f"Bearer {self.token()}"}
        body = {"record_number": "PNT-000099", "first_name": "Fictional", "last_name": "Sample", "date_of_birth": "1970-01-01", "sex": "Female", "locality": "Demo", "phone": "+639123456789", "philhealth_pin": "123456789012"}
        created = self.client.post("/api/patients", headers=headers, json=body)
        self.assertEqual(created.status_code, 201, created.text)
        updated = {**body, "locality": "Updated demo locality"}
        response = self.client.put(f"/api/patients/{created.json()['id']}", headers=headers, json=updated)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["locality"], "Updated demo locality")

    def test_questionnaire_response_snapshot_persists_without_risk_or_cif(self):
        headers = {"Authorization": f"Bearer {self.token()}"}
        screening = self.client.post("/api/screenings", headers=headers, json={
            "patient_id": 1, "age_years": 58, "protocol_version": "PINTIG-AGGREGATE-PHILPEN2022-2",
            "answers": {"warningSigns": "No", "cardiovascularHistory": "No"},
        }).json()
        snapshot = {"schema": "PINTIG-INTAKE-27-20261103", "patientId": 1, "userId": 1,
                    "recordedAt": "2026-12-16T00:00:00Z", "rawResponses": {"sbp1": "132"},
                    "applicability": {"sbp1": True}, "incomplete": [], "features": {"age_years": 58}, "featureProvenance": {}}
        created = self.client.post("/api/intakes", headers=headers, json={"patient_id": 1, "screening_id": screening["id"], "snapshot": snapshot})
        self.assertEqual(created.status_code, 201, created.text)
        saved = self.client.get("/api/intakes?patient_id=1", headers=headers)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()[0]["snapshot"]["rawResponses"]["sbp1"], "132")
        self.assertNotIn("risk", saved.json()[0]["snapshot"])
        self.assertNotIn("cif", saved.json()[0]["snapshot"])

    def test_inference_failure_returns_unavailable_without_fallback_or_record(self):
        headers = {"Authorization": f"Bearer {self.token()}"}
        with patch("backend.app.main.predict_cif", side_effect=Exception("private error detail")):
            response = self.client.post("/api/research/predictions", headers=headers, json=self.payload())
        self.assertEqual(response.status_code, 503)
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(ResearchPrediction)), 0)


if __name__ == "__main__":
    unittest.main()
