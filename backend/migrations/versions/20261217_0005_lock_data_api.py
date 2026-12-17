"""Keep PINTIG patient tables private from Supabase Data API roles.

The application uses FastAPI with a PostgreSQL owner connection. Supabase's
PostgREST roles do not need direct table access. RLS is enabled without client
policies and table grants are revoked; the application owner continues to
work through PostgreSQL's normal table-owner behavior.
"""
from alembic import op
import sqlalchemy as sa


revision = "20261217_0005"
down_revision = "20261216_0004"
branch_labels = None
depends_on = None

APP_TABLES = (
    "users",
    "patients",
    "eligibility_screenings",
    "research_predictions",
    "assessment_records",
    "questionnaire_intakes",
    "audit_logs",
    "model_metadata",
)
DATA_API_ROLES = ("anon", "authenticated", "service_role")


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for table in APP_TABLES:
        bind.execute(sa.text(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY'))
        bind.execute(sa.text(f'REVOKE ALL PRIVILEGES ON TABLE public."{table}" FROM PUBLIC'))

    # Supabase roles are present on hosted Supabase but absent on a plain local
    # PostgreSQL test instance. Dynamic checks keep the same migration usable
    # in both environments without creating global roles in local databases.
    role_array = ", ".join(f"'{role}'" for role in DATA_API_ROLES)
    bind.execute(sa.text(f"""
        DO $$
        DECLARE api_role text;
        BEGIN
            FOREACH api_role IN ARRAY ARRAY[{role_array}] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
                    EXECUTE format(
                        'REVOKE ALL PRIVILEGES ON TABLE public.users, public.patients, '
                        'public.eligibility_screenings, public.research_predictions, '
                        'public.assessment_records, public.questionnaire_intakes, '
                        'public.audit_logs, public.model_metadata FROM %I', api_role
                    );
                    EXECUTE format(
                        'REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM %I', api_role
                    );
                    EXECUTE format(
                        'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM %I', api_role
                    );
                    EXECUTE format(
                        'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM %I', api_role
                    );
                END IF;
            END LOOP;
        END $$;
    """))


def downgrade():
    # Keep access closed on downgrade. Removing RLS or restoring grants would
    # make patient data reachable through the Data API.
    pass
