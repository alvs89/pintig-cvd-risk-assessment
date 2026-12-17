"""Persist classification provenance without relabeling historical rows."""
from alembic import op
import sqlalchemy as sa

revision = "20261216_0004"
down_revision = "20261216_0003"
branch_labels = None
depends_on = None


def upgrade():
    # Existing rows intentionally remain NULL because their rule provenance was
    # not recorded at creation time; consumers must not infer a classification.
    op.add_column("assessment_records", sa.Column("risk_band_version", sa.String(64), nullable=True))
    op.add_column("research_predictions", sa.Column("risk_band", sa.String(16), nullable=True))
    op.add_column("research_predictions", sa.Column("risk_band_version", sa.String(64), nullable=True))
    op.create_check_constraint(
        "ck_research_prediction_band",
        "research_predictions",
        "risk_band IS NULL OR risk_band IN ('Very Low','Low','Moderate','High','Very High')",
    )
    op.create_index("ix_research_predictions_band_version", "research_predictions", ["risk_band_version", "risk_band"])


def downgrade():
    op.drop_index("ix_research_predictions_band_version", table_name="research_predictions")
    op.drop_constraint("ck_research_prediction_band", "research_predictions", type_="check")
    op.drop_column("research_predictions", "risk_band_version")
    op.drop_column("research_predictions", "risk_band")
    op.drop_column("assessment_records", "risk_band_version")
