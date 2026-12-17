from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

json_document = JSON().with_variant(JSONB, "postgresql")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(256))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    __table_args__ = (CheckConstraint("role IN ('admin','worker')", name="ck_users_role"),)


class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_number: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(80))
    middle_name: Mapped[str] = mapped_column(String(80), default="")
    last_name: Mapped[str] = mapped_column(String(80))
    date_of_birth: Mapped[date] = mapped_column(Date)
    sex: Mapped[str] = mapped_column(String(16))
    locality: Mapped[str] = mapped_column(String(120))
    facility: Mapped[str] = mapped_column(String(120), default="Community Health Center")
    phone: Mapped[str] = mapped_column(String(24), default="")
    philhealth_pin: Mapped[str] = mapped_column(String(12), default="")
    fictional_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    __table_args__ = (CheckConstraint("sex IN ('Male','Female','Other')", name="ck_patients_sex"),)


class EligibilityScreening(Base):
    __tablename__ = "eligibility_screenings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    protocol_version: Mapped[str] = mapped_column(String(64))
    age_years: Mapped[int] = mapped_column(Integer)
    answers: Mapped[dict] = mapped_column(json_document)
    eligible: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


class ResearchPrediction(Base):
    __tablename__ = "research_predictions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    screening_id: Mapped[int] = mapped_column(ForeignKey("eligibility_screenings.id", ondelete="RESTRICT"), index=True)
    model_version: Mapped[str] = mapped_column(String(100))
    model_sha256: Mapped[str] = mapped_column(String(64))
    dataset_source: Mapped[str] = mapped_column(String(200))
    feature_schema_version: Mapped[str] = mapped_column(String(100))
    outcome_definition: Mapped[str] = mapped_column(Text)
    event_mapping: Mapped[dict] = mapped_column(json_document)
    supported_horizon_days: Mapped[float] = mapped_column(Float)
    probability_unit: Mapped[str] = mapped_column(String(24))
    time_unit: Mapped[str] = mapped_column(String(24))
    predictors: Mapped[dict] = mapped_column(json_document)
    cif: Mapped[dict] = mapped_column(json_document)
    risk10: Mapped[float] = mapped_column(Float)
    risk_band: Mapped[str | None] = mapped_column(String(16), nullable=True)
    risk_band_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    research_only: Mapped[bool] = mapped_column(Boolean, default=True)
    clinical_deployment_authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    __table_args__ = (
        CheckConstraint("risk10 >= 0 AND risk10 <= 1", name="ck_research_risk_bounds"),
        CheckConstraint("research_only = true", name="ck_research_only"),
        CheckConstraint("clinical_deployment_authorized = false", name="ck_research_not_clinical"),
        Index("ix_research_patient_created", "patient_id", "created_at"),
    )


class AssessmentRecord(Base):
    """Immutable ordinary illustrative assessment snapshots, separate from RSF output."""
    __tablename__ = "assessment_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    assessment_date: Mapped[date] = mapped_column(Date)
    risk: Mapped[float] = mapped_column(Float)
    risk_band: Mapped[str] = mapped_column(String(16))
    # NULL denotes historical rows without recorded classification provenance.
    risk_band_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_version: Mapped[str] = mapped_column(String(100))
    inputs: Mapped[dict] = mapped_column(json_document)
    explanation: Mapped[str] = mapped_column(Text)
    guidance: Mapped[str] = mapped_column(Text)
    guidance_rules: Mapped[list] = mapped_column(json_document, default=list)
    preassessment_version: Mapped[str] = mapped_column(String(64))
    research_only: Mapped[bool] = mapped_column(Boolean, default=False)
    clinical_deployment_authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    __table_args__ = (
        CheckConstraint("risk >= 0 AND risk <= 1", name="ck_assessment_risk_bounds"),
        CheckConstraint("risk_band IN ('Very Low','Low','Moderate','High','Very High')", name="ck_assessment_band"),
        CheckConstraint("research_only = false", name="ck_assessment_not_research"),
        CheckConstraint("clinical_deployment_authorized = false", name="ck_assessment_not_clinical"),
        Index("ix_assessment_patient_date", "patient_id", "assessment_date"),
    )


class QuestionnaireIntake(Base):
    """Saved 27-item questionnaire snapshot; it contains no model prediction."""
    __tablename__ = "questionnaire_intakes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    screening_id: Mapped[int] = mapped_column(ForeignKey("eligibility_screenings.id", ondelete="RESTRICT"), index=True)
    snapshot: Mapped[dict] = mapped_column(json_document)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    __table_args__ = (Index("ix_intake_patient_created", "patient_id", "created_at"),)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str] = mapped_column(String(80))
    detail: Mapped[dict] = mapped_column(json_document, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


class ModelMetadata(Base):
    __tablename__ = "model_metadata"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_version: Mapped[str] = mapped_column(String(100), unique=True)
    artifact_sha256: Mapped[str] = mapped_column(String(64))
    dataset_source: Mapped[str] = mapped_column(String(200))
    outcome_definition: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(json_document)
    research_only: Mapped[bool] = mapped_column(Boolean, default=True)
    clinical_deployment_authorized: Mapped[bool] = mapped_column(Boolean, default=False)
