from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    display_name: str
    role: Literal["admin", "worker"]


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserView


class PatientCreate(BaseModel):
    record_number: str = Field(pattern=r"^PNT-[0-9]{6}$")
    first_name: str = Field(min_length=1, max_length=80)
    middle_name: str = Field(default="", max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    date_of_birth: date
    sex: Literal["Male", "Female", "Other"]
    locality: str = Field(min_length=1, max_length=120)
    facility: str = Field(default="Community Health Center", max_length=120)
    phone: str = Field(default="", max_length=24)
    philhealth_pin: str = Field(default="", max_length=12)


class PatientView(PatientCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    fictional_demo: bool
    created_at: datetime


class ScreeningCreate(BaseModel):
    patient_id: int = Field(ge=1)
    age_years: int = Field(ge=0, le=120)
    protocol_version: Literal["PINTIG-AGGREGATE-PHILPEN2022-2"]
    answers: dict[str, Literal["", "No", "Yes", "Unknown"]]


class ScreeningView(BaseModel):
    id: int
    patient_id: int
    age_years: int
    protocol_version: str
    answers: dict[str, str]
    eligible: bool
    status: str
    created_at: datetime


class AssessmentCreate(BaseModel):
    patient_id: int = Field(ge=1)
    screening_id: int = Field(ge=1)
    assessment_date: date
    risk: float = Field(ge=0, le=1)
    risk_band: Literal["Very Low", "Low", "Moderate", "High", "Very High"]
    risk_band_version: Literal["WHO-2019-CVD-CATEGORIES-1.0"] = "WHO-2019-CVD-CATEGORIES-1.0"
    model_version: Literal["ILLUSTRATIVE-0.2"]
    inputs: dict[str, str]
    explanation: str = Field(max_length=4000)
    guidance: str = Field(max_length=12000)
    guidance_rules: list[dict] = Field(default_factory=list)
    preassessment_version: Literal["PINTIG-AGGREGATE-PHILPEN2022-2"]


class AssessmentView(BaseModel):
    id: int
    pid: int
    uid: int
    date: date
    risk: float
    band: str
    riskBandVersion: str | None = None
    model: str
    inputs: dict[str, str]
    explanation: str
    guidance: str
    guidanceRules: list[dict]
    preAssessmentVersion: str
    research_only: Literal[False]
    clinical_deployment_authorized: Literal[False]


class IntakeCreate(BaseModel):
    patient_id: int = Field(ge=1)
    screening_id: int = Field(ge=1)
    snapshot: dict


class IntakeView(BaseModel):
    id: int
    patient_id: int
    user_id: int
    screening_id: int
    snapshot: dict
    created_at: datetime


class PredictorInput(BaseModel):
    age_years: int = Field(ge=35, le=70)
    sex_male: Literal[0, 1]
    sbp_mmhg: float = Field(ge=70, le=260)
    dbp_mmhg: float = Field(ge=40, le=160)
    bmi_kg_m2: float = Field(ge=12, le=65)
    current_smoker: Literal[0, 1]
    bp_medication: Literal[0, 1]

    @field_validator("sbp_mmhg", "dbp_mmhg", "bmi_kg_m2")
    @classmethod
    def finite_numbers(cls, value: float) -> float:
        if not float("-inf") < value < float("inf"):
            raise ValueError("A finite numeric measurement is required.")
        return value


class ScreeningAttestation(BaseModel):
    version: Literal["PINTIG-AGGREGATE-PHILPEN2022-2"]
    ageYears: int = Field(ge=35, le=70)
    answers: dict[str, Literal["No"]]


class ResearchPredictionRequest(BaseModel):
    patient_id: int = Field(ge=1)
    predictors: PredictorInput
    screening: ScreeningAttestation


class CifPayload(BaseModel):
    times: list[float]
    probabilities: list[float]
    timeUnit: Literal["days"]
    daysPerYear: Literal[365.25]
    supportedUntil: Literal[3652.5]
    probabilityUnit: Literal["fraction"]


class ResearchPredictionResponse(BaseModel):
    prediction_id: int
    schemaVersion: Literal["research-7p-cif-v1"]
    modelVersion: str
    source: Literal["local-readonly-randomForestSRC"]
    endpoint: str
    competing: str
    risk10: float
    risk_band: Literal["Very Low", "Low", "Moderate", "High", "Very High"] | None = None
    risk_band_version: str | None = None
    patient_id: int | None = None
    patient_record_number: str | None = None
    predictors: PredictorInput
    cif: CifPayload
    numberOfTrees: Literal[500]
    dataset_source: str
    feature_schema_version: str
    event_mapping: dict[str, str]
    supported_horizon_days: float
    research_only: Literal[True]
    clinical_deployment_authorized: Literal[False]
    created_at: datetime
