# PINTIG local research API

This is the PINTIG demonstration backend. It provides authenticated fictional-patient endpoints and an isolated endpoint that calls the existing seven-predictor competing-risk RSF in R. It stores each returned CIF, exact predictor snapshot, and provenance as an immutable research prediction. Framingham output is preliminary and must not be used for clinical decisions. Docker-based Render staging preparation and its current blockers are documented in [`docs/RENDER_DEPLOYMENT.md`](../docs/RENDER_DEPLOYMENT.md).

## Requirements

- Python 3.11 or later
- PostgreSQL 15+ (SQLite is supported for local API smoke tests only)
- R with `randomForestSRC` and the private local seven-predictor model bundle at `PINTIG_RSF_LOCAL_RESEARCH_HARNESS/questionnaire_model`
- Node 22.12+ for the existing Vite frontend

The RDS artifact and training data are deliberately not copied into this repository or served as frontend assets. Set `PINTIG_RSF_MODEL_DIR` in `.env` to the actual local `questionnaire_model` folder and `PINTIG_RSCRIPT` to the installed `Rscript.exe`; the checked-in `.env.example` contains a placeholder Windows user path. The backend verifies the RDS SHA-256 before inference.

## Start on Windows PowerShell

PostgreSQL is expected at `127.0.0.1:5432`; the inspected PG18 host rules require SCRAM authentication. Use a dedicated least-privilege login role named `pintig_app` that owns a database named `pintig_dev`. The role needs ordinary login and database ownership so Alembic can create its schema; it does not need superuser or cluster-admin privileges. With an authenticated `psql` session connected to `postgres`, create it without putting a password in shell history:

```text
CREATE ROLE pintig_app LOGIN;
\password pintig_app
CREATE DATABASE pintig_dev OWNER pintig_app;
```

Enter the role password only at the hidden `\password` prompts. If using pgAdmin, create the role in Login/Group Roles, enter the password in its Definition tab, enable Can login, then create `pintig_dev` with owner `pintig_app`. Choose a long random alphanumeric password (or URL-encode reserved characters in the URL).

Copy `.env.example` to the ignored `.env` and set `PINTIG_DATABASE_URL=postgresql+psycopg://pintig_app:<password>@127.0.0.1:5432/pintig_dev`, a random `PINTIG_TOKEN_SECRET` of at least 32 characters, and the correct paths for `PINTIG_RSF_MODEL_DIR` and `PINTIG_RSCRIPT`. Use a URL-encoded password if it contains reserved URL characters. Never paste the connection URL or secrets into chat, commit them, or put them in `VITE_*` variables. Then:

```powershell
py -3 -m venv .venv-backend
.\.venv-backend\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv-backend\Scripts\alembic.exe -c alembic.ini upgrade head
$env:PINTIG_ENABLE_FICTIONAL_BOOTSTRAP = '1'
.\.venv-backend\Scripts\python.exe -m backend.app.bootstrap
Remove-Item Env:PINTIG_ENABLE_FICTIONAL_BOOTSTRAP
.\.venv-backend\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
npm ci
npm run dev
```

Vite proxies `/api` to `127.0.0.1:8000`. Backend health is `http://127.0.0.1:8000/health`; interactive API documentation is at `/docs`.

Local fictional demo accounts (override their passwords with the `PINTIG_DEMO_*_PASSWORD` variables before bootstrap):

- `admin@pintig.demo` / `Admin123!`
- `worker@pintig.demo` / `Worker123!`

Login requires both the backend and its configured database to be reachable; there is no frontend-only persistence fallback after sign-in. The workspace footer names the connected database mode (`PostgreSQL` for the progress-check demonstration; `SQLite` only when deliberately configured for development). Backend routes require bearer authentication. Use only fictional records.

## API surface

- `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/model-info`
- `GET|POST|PUT /api/patients`
- `POST /api/screenings`, `GET /api/screenings?patient_id=...`
- `POST /api/assessments`, `GET /api/assessments?patient_id=...`
- `POST /api/intakes`, `GET /api/intakes?patient_id=...` — immutable 27-questionnaire snapshots without risk outputs
- `POST /api/research/predictions` — fictional patients only; requires all negative eligibility attestations and compatible seven-predictor inputs; invokes R; persists the actual CIF.
- `GET /api/research/predictions` — saved research-only inference history
- `GET /api/research/predictions/{prediction_id}?patient_id=...` — one persisted output, with a patient-ownership check and its saved seven-predictor snapshot
- `GET /api/research/distribution` — five-tier distribution from persisted, versioned fictional-patient research predictions; unknown provenance is excluded
- `GET /api/audit` — administrator only

Each selected research prediction is shown with its own persisted CIF, ten-year
probability, risk-band version, model version, and predictor snapshot. The active
model uses age, sex, systolic and diastolic pressure, BMI, current smoking, and
blood-pressure medication. In the questionnaire mapping, BMI is calculated
from measured height/weight and smoking is mapped from the current smoking
response. Other questionnaire fields remain collected/persisted but are not
passed to this model. Results do not show the prior generic preview curve when
no matching saved inference exists. The independent 27-predictor compatibility
gate remains closed.

Saved CIF temporal summaries evaluate the actual right-continuous step curve at
five and ten years and at integer annual horizons. Annual increases are the
difference between adjacent cumulative evaluations, with year 0 set to 0;
ties are reported as all matching intervals, zero increases are valid, and no
interpolation or extrapolation is performed.

Frontend sign-in requires the API, authenticated account, database health, and successful workspace load. If any is unavailable, sign-in is refused; there is no frontend-only persistence fallback. Patient create/edit, eligibility screening, questionnaire save/history, immutable illustrative assessment save/history, and the separate Framingham research prediction/history use database routes. Assessment rows are explicitly `ILLUSTRATIVE-0.2`, never research RSF output, and never authorized for clinical decisions. Saving the 27-item questionnaire does not calculate or imply a risk estimate; the 27-predictor RSF compatibility gate remains closed.

## Verification

## Fictional presentation data

The opt-in seeder creates 25 fictional patient profiles, eligible screenings, completed 27-item questionnaire snapshots validated by the existing frontend protocol, and individualized CIF predictions from actual inference through the existing seven-predictor R artifact. It makes at most 150 candidate inferences while seeking five saved examples per current risk category; the actual persisted probabilities determine classifications, and the command reports any category target it cannot reach. It neither retrains nor modifies the artifact, does not feed questionnaire snapshots into the seven-predictor model, and keeps those snapshots separate from research predictions. Stable `PNT-95xxxx` identifiers make a completed seed idempotent. Partial/conflicting rosters are rejected without cleanup.

Run from the repository root in PowerShell after migrations and fictional bootstrap:

```powershell
$env:PINTIG_ENABLE_RESEARCH_DEMO_SEED = '1'
.\.venv-backend\Scripts\python.exe -m backend.app.demo_seed
Remove-Item Env:PINTIG_ENABLE_RESEARCH_DEMO_SEED
```

The command only accepts PostgreSQL database `pintig_dev` and requires the explicit opt-in, verified model artifact, demo worker, and research-only model metadata. All selected predictions and questionnaire snapshots are validated before the transaction commits. A complete repeat prints existing totals and does not duplicate records. Verify the saved results using authenticated `GET /api/research/distribution` and `GET /api/research/predictions`; the dashboard and patient profile present them separately from ordinary illustrative assessment records. The 27-predictor compatibility gate remains closed. Framingham represents a recorded-CVD proxy, is not validated for Filipino participants, and is not intended for clinical decisions.

Presentation sequence: start PostgreSQL, run `alembic upgrade head`, run the fictional bootstrap once if demo accounts/model metadata have not been initialized, run the opt-in seed command above once, then start FastAPI and Vite using the commands in **Start on Windows PowerShell**. Sign in as the fictional Healthcare Worker. On the dashboard, present the **Research Demonstration Distribution** (separate from the ordinary assessment distribution) and open a `PNT-95xxxx` patient from its table. The profile shows the explicit fictional-record notice, the saved 27-item questionnaire, and the persisted research CIF with model/outcome provenance. The saved research history is also visible in **Assessment History**. Explain that the five categories are based on actual model probabilities grouped using current display thresholds, while the endpoint itself remains a preliminary recorded-CVD proxy and is not for clinical decisions.

```powershell
.\.venv-backend\Scripts\python.exe -m unittest backend.tests.test_local_research_api -v
.\.venv-backend\Scripts\python.exe -m compileall backend\app backend\tests
```

The standard API tests use temporary SQLite and call the real local R inference artifact. Focused Playwright tests verify authenticated frontend-to-API patient/screening persistence, the visible PostgreSQL mode, rejection of sign-in if the API is unavailable, ordinary assessment history, and actual research CIF history.

After PostgreSQL credentials are configured, run the API tests and browser checks against PostgreSQL by leaving `PINTIG_DATABASE_URL` pointed at `pintig_dev`. Verify the applied revision and tables:

```powershell
.\.venv-backend\Scripts\alembic.exe -c alembic.ini current
.\.venv-backend\Scripts\python.exe -c "from backend.app.database import make_engine; from sqlalchemy import inspect; e=make_engine(); i=inspect(e); print(', '.join(sorted(i.get_table_names()))); e.dispose()"
```

The migrations are `20261216_0001` (frozen initial schema), `20261216_0002` (patient contact fields and ordinary assessment history), `20261216_0003` (questionnaire snapshots), and `20261216_0004` (risk-classification provenance; legacy rows are deliberately not backfilled), plus `20261217_0005` (RLS and revoked Supabase Data API grants). Keep PostgreSQL network access local for this demonstration; the service currently binds broadly even though its inspected `pg_hba.conf` permits SCRAM-authenticated loopback connections only.

### Isolated PostgreSQL integration test

The PostgreSQL integration suite is separate from the SQLite tests and refuses
to run unless `PINTIG_TEST_DATABASE_URL` points to a PostgreSQL database whose
name ends in `_test` and differs from `PINTIG_DATABASE_URL`. It drops and
recreates the `public` schema **only in that verified test database**, applies
the Alembic migrations, and exercises the authenticated workflow including
actual R inference and persisted CIF retrieval. Before the test, verify the URL
database name, role, and owner; never point it at `pintig_dev`. The configured
`pintig_test` database was verified as owned by `pintig_app` on the same local
PostgreSQL server, and its integration test passed (1/1). The test URL and
password must never go in Git or chat.

```powershell
.\.venv-backend\Scripts\python.exe -m unittest backend.tests.test_postgres_integration -v
```

It never uses or drops objects from `pintig_dev`.

If PostgreSQL credentials are not available for a classroom-only smoke demo, use this exact temporary SQLite startup from the repository root. The terminal environment overrides the PostgreSQL URL in `.env`:

```powershell
py -3 -m venv .venv-backend
.\.venv-backend\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
$env:PINTIG_DATABASE_URL = 'sqlite:///./pintig-demo.db'
$env:PINTIG_TOKEN_SECRET = 'local-demo-only-secret-change-before-use-123456789'
.\.venv-backend\Scripts\alembic.exe -c alembic.ini upgrade head
$env:PINTIG_ENABLE_FICTIONAL_BOOTSTRAP = '1'
.\.venv-backend\Scripts\python.exe -m backend.app.bootstrap
Remove-Item Env:PINTIG_ENABLE_FICTIONAL_BOOTSTRAP
.\.venv-backend\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000
```

Keep the API terminal running. In another repository-root terminal, run `npm ci` once and then `npm run dev`. Open `http://127.0.0.1:5173`, sign in with the fictional worker account, and confirm the footer says **Persistent database: PostgreSQL**. Register a fictional patient, complete eligibility screening, save questionnaire responses (without calculating a risk), and review ordinary assessment history. Then open the separate preliminary research demonstration for a compatible fictional seeded profile. It runs actual R inference and saves the resulting CIF. The 27-predictor questionnaire is not compatible with this seven-predictor model. The seven-predictor Framingham output is for technical demonstration only, is not validated for Filipino participants, and is not authorized for clinical decisions. If API/database health fails, sign-in is refused rather than falling back to frontend-only storage.

## Final verification (17 December 2026)

- `pintig_dev` is at Alembic head `20261216_0004`; all nine application tables
  exist. Existing ordinary assessment rows remain distinct from research rows.
- The explicitly enabled seed command created 25 fictional patients, 25
  screenings, 25 complete validated questionnaire snapshots and 25 real R
  predictions. It evaluated 38 candidate inputs, then a repeat safely reported
  `already_seeded` without duplicate writes.
- Actual saved predictions by versioned five-tier classification: Very Low 5,
  Low 5, Moderate 5, High 5, Very High 5. Every prediction has a validated
  nondecreasing CIF through 3,652.5 days, final probability equal to the CIF
  endpoint, correct unrounded category, the verified model version and
  research-only / not-clinically-authorized flags.
- Isolated PostgreSQL integration test: **1/1 passed** against preflight-checked
  `pintig_test`, owner `pintig_app`, distinct from `pintig_dev`. It reset only
  `pintig_test` and tested authentication, persistence, actual R inference and
  retrieval after a new client/session.
- SQLite fallback, risk-band, and model-provisioning tests: **14/14 passed**;
  frontend TypeScript and tests: **109/109 passed**; production Vite build: **passed**
  (100 modules transformed).
- PostgreSQL-backed Chromium presentation test: **1/1 passed**, covering the
  dashboard's separate research distribution, clicking through to a fictional
  patient, its saved questionnaire, and the persisted CIF curve.
- API health reports PostgreSQL, validates the frozen model artifact checksum,
  and `clinical_deployment_authorized=false`. The 27-predictor compatibility
  gate remains closed. Five existing ordinary illustrative assessments are not
  reclassified or mixed with research predictions.

Run `npm run check` and `npm run build` from a normal PowerShell session. In
restricted Windows process sandboxes, Node's parallel test runner and Vite may
fail with `spawn EPERM`; use the normal local terminal rather than changing OS
security settings or test concurrency. No security policy changes are needed.

## Free cloud staging

For the current zero-budget plan, follow [`docs/RENDER_DEPLOYMENT.md`](../docs/RENDER_DEPLOYMENT.md).
It uses a separate Render Free Docker service, Supabase PostgreSQL session
pooling, and a private Supabase Storage bucket for the checksum-pinned model
chunks. The model stays out of Git and the image and is reconstructed on each
cold start. No hosted Linux inference, resource usage, or persistence result
has yet been verified; do not describe the staging system as deployed until
the documented checks pass. The existing public Render service remains
separate and unchanged.
