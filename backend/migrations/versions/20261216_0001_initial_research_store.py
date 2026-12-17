"""Initial local research API schema (frozen baseline)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

revision = "20261216_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("users",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("email", sa.String(254), nullable=False),
        sa.Column("display_name", sa.String(160), nullable=False), sa.Column("role", sa.String(20), nullable=False),
        sa.Column("password_hash", sa.String(256), nullable=False), sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('admin','worker')", name="ck_users_role"))
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table("patients",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("record_number", sa.String(24), nullable=False),
        sa.Column("first_name", sa.String(80), nullable=False), sa.Column("middle_name", sa.String(80), nullable=False),
        sa.Column("last_name", sa.String(80), nullable=False), sa.Column("date_of_birth", sa.Date(), nullable=False),
        sa.Column("sex", sa.String(16), nullable=False), sa.Column("locality", sa.String(120), nullable=False),
        sa.Column("facility", sa.String(120), nullable=False), sa.Column("fictional_demo", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("sex IN ('Male','Female','Other')", name="ck_patients_sex"))
    op.create_index("ix_patients_record_number", "patients", ["record_number"], unique=True)
    op.create_index("ix_patients_fictional_demo", "patients", ["fictional_demo"])
    op.create_table("eligibility_screenings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("protocol_version", sa.String(64), nullable=False), sa.Column("age_years", sa.Integer(), nullable=False),
        sa.Column("answers", json_type, nullable=False), sa.Column("eligible", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_eligibility_screenings_patient_id", "eligibility_screenings", ["patient_id"])
    op.create_index("ix_eligibility_screenings_user_id", "eligibility_screenings", ["user_id"])
    op.create_index("ix_eligibility_screenings_created_at", "eligibility_screenings", ["created_at"])
    op.create_table("research_predictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("screening_id", sa.Integer(), sa.ForeignKey("eligibility_screenings.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("model_version", sa.String(100), nullable=False), sa.Column("model_sha256", sa.String(64), nullable=False),
        sa.Column("dataset_source", sa.String(200), nullable=False), sa.Column("feature_schema_version", sa.String(100), nullable=False),
        sa.Column("outcome_definition", sa.Text(), nullable=False), sa.Column("event_mapping", json_type, nullable=False),
        sa.Column("supported_horizon_days", sa.Float(), nullable=False), sa.Column("probability_unit", sa.String(24), nullable=False),
        sa.Column("time_unit", sa.String(24), nullable=False), sa.Column("predictors", json_type, nullable=False),
        sa.Column("cif", json_type, nullable=False), sa.Column("risk10", sa.Float(), nullable=False),
        sa.Column("research_only", sa.Boolean(), nullable=False), sa.Column("clinical_deployment_authorized", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("risk10 >= 0 AND risk10 <= 1", name="ck_research_risk_bounds"),
        sa.CheckConstraint("research_only = true", name="ck_research_only"),
        sa.CheckConstraint("clinical_deployment_authorized = false", name="ck_research_not_clinical"))
    for name, col in [("ix_research_predictions_patient_id", "patient_id"), ("ix_research_predictions_user_id", "user_id"),
                       ("ix_research_predictions_screening_id", "screening_id"), ("ix_research_predictions_created_at", "created_at")]:
        op.create_index(name, "research_predictions", [col])
    op.create_index("ix_research_patient_created", "research_predictions", ["patient_id", "created_at"])
    op.create_table("audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(100), nullable=False), sa.Column("entity_type", sa.String(60), nullable=False),
        sa.Column("entity_id", sa.String(80), nullable=False), sa.Column("detail", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    for col in ["user_id", "created_at"]:
        op.create_index(f"ix_audit_logs_{col}", "audit_logs", [col])
    op.create_table("model_metadata",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("model_version", sa.String(100), nullable=False, unique=True),
        sa.Column("artifact_sha256", sa.String(64), nullable=False), sa.Column("dataset_source", sa.String(200), nullable=False),
        sa.Column("outcome_definition", sa.Text(), nullable=False), sa.Column("metadata_json", json_type, nullable=False),
        sa.Column("research_only", sa.Boolean(), nullable=False), sa.Column("clinical_deployment_authorized", sa.Boolean(), nullable=False))


def downgrade():
    op.drop_table("model_metadata")
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_user_id", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_research_patient_created", table_name="research_predictions")
    for name in ["ix_research_predictions_created_at", "ix_research_predictions_screening_id", "ix_research_predictions_user_id", "ix_research_predictions_patient_id"]:
        op.drop_index(name, table_name="research_predictions")
    op.drop_table("research_predictions")
    for name, table in [("ix_eligibility_screenings_created_at", "eligibility_screenings"), ("ix_eligibility_screenings_user_id", "eligibility_screenings"), ("ix_eligibility_screenings_patient_id", "eligibility_screenings")]:
        op.drop_index(name, table_name=table)
    op.drop_table("eligibility_screenings")
    op.drop_index("ix_patients_fictional_demo", table_name="patients")
    op.drop_index("ix_patients_record_number", table_name="patients")
    op.drop_table("patients")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
