"""Persist ordinary patients, eligibility checks, and illustrative assessments."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

revision = "20261216_0002"
down_revision = "20261216_0001"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {item["name"] for item in inspect(bind).get_columns("patients")}
    if "phone" not in columns:
        op.add_column("patients", sa.Column("phone", sa.String(24), nullable=False, server_default=""))
    if "philhealth_pin" not in columns:
        op.add_column("patients", sa.Column("philhealth_pin", sa.String(12), nullable=False, server_default=""))
    # Keep this historical revision frozen. ORM table metadata changes belong
    # in a new migration and must not leak backward into clean-database setup.
    op.create_table(
        "assessment_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("assessment_date", sa.Date(), nullable=False),
        sa.Column("risk", sa.Float(), nullable=False),
        sa.Column("risk_band", sa.String(16), nullable=False),
        sa.Column("model_version", sa.String(100), nullable=False),
        sa.Column("inputs", json_type, nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("guidance", sa.Text(), nullable=False),
        sa.Column("guidance_rules", json_type, nullable=False),
        sa.Column("preassessment_version", sa.String(64), nullable=False),
        sa.Column("research_only", sa.Boolean(), nullable=False),
        sa.Column("clinical_deployment_authorized", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("risk >= 0 AND risk <= 1", name="ck_assessment_risk_bounds"),
        sa.CheckConstraint("risk_band IN ('Very Low','Low','Moderate','High','Very High')", name="ck_assessment_band"),
        sa.CheckConstraint("research_only = false", name="ck_assessment_not_research"),
        sa.CheckConstraint("clinical_deployment_authorized = false", name="ck_assessment_not_clinical"),
    )
    for name, column in [
        ("ix_assessment_records_patient_id", "patient_id"),
        ("ix_assessment_records_user_id", "user_id"),
        ("ix_assessment_records_assessment_date", "assessment_date"),
        ("ix_assessment_records_created_at", "created_at"),
    ]:
        op.create_index(name, "assessment_records", [column])
    op.create_index("ix_assessment_patient_date", "assessment_records", ["patient_id", "assessment_date"])


def downgrade():
    bind = op.get_bind()
    op.drop_table("assessment_records")
    columns = {item["name"] for item in inspect(bind).get_columns("patients")}
    if "philhealth_pin" in columns:
        op.drop_column("patients", "philhealth_pin")
    if "phone" in columns:
        op.drop_column("patients", "phone")
