"""Persist 27-item questionnaire snapshots without predictions."""
from alembic import op
from backend.app.models import QuestionnaireIntake

revision = "20261216_0003"
down_revision = "20261216_0002"
branch_labels = None
depends_on = None


def upgrade():
    QuestionnaireIntake.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    QuestionnaireIntake.__table__.drop(op.get_bind(), checkfirst=True)
