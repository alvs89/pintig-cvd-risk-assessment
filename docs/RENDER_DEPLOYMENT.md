# Render Free + Supabase staging deployment

Status: repository preparation only. No Supabase project, Render service,
credentials, artifact upload, deployment, or billing setting was changed. The
existing `https://pintig.onrender.com/` remains untouched. This guide targets a
separate staging deployment; do not point it at `pintig_dev` or production.

## What this architecture can and cannot provide

- Render builds the Docker image from the repository's root `Dockerfile`.
- React/Vite, FastAPI, Python, R 4.6.1, `randomForestSRC` 3.9.0, and the
  existing inference worker are in the image. The 77,982,201-byte model file is
  excluded from Git and the image.
- For the temporary Free profile, `PINTIG_INFERENCE_MODE=disabled` makes the
  entrypoint skip model provisioning and file access, then apply Alembic
  migrations, bootstrap missing demo accounts, and serve FastAPI. Saved RSF
  results are read from PostgreSQL; no new predictions are generated.
- The Docker image retains the pinned R runtime and existing full-inference
  implementation for future use. The trained model stays outside Git and the
  image. Supabase Storage credentials are not needed in this disabled mode.
- `PINTIG_DATABASE_URL` points to Supabase PostgreSQL using the shared
  **session** pooler (port 5432) and Psycopg 3. Do not use transaction pooling
  (6543) for this SQLAlchemy app.
- Render Free filesystem is ephemeral and the service spins down when idle.
  Every cold start therefore downloads about 74.4 MiB again and cold starts
  take longer. Supabase Free quota, egress, and inactivity pausing also apply.
  This is a zero-budget thesis demo, not a production reliability guarantee.

## Repository preparation already present

The Dockerfile is at the repository root. The model-provisioning module and
splitter are `backend/app/model_provisioning.py` and
`scripts/split_rsf_model.py`. The splitter checks the pinned source size and
SHA-256 and writes only private local chunks; it does not upload them. The
runtime provisions chunks at startup and refuses a mismatch. The pinned model
is `FRAMINGHAM-7P-RSF-RESEARCH-20261015`; the 27-predictor compatibility gate
stays closed, the clinical gateway stays disabled, and all Framingham output
remains research-only.

This repository preparation is intended for `deployment-staging`. Render cannot
build it until its owner-approved push. Use the existing `pintig-staging` Render
service; leave the existing live service untouched.

## Supabase resources for the preserved full-inference mode

The owner reports that the Supabase Free project `pintig-staging`, its private
`pintig-models` bucket, Session pooler details, dedicated Supabase Auth runtime
user, publishable key, and read-only Storage policy were configured for the
full-inference design. These model-storage resources are unused by the temporary
disabled-inference profile. The two
verified model chunks (`questionnaire_rsf_500.rds.part000` and
`questionnaire_rsf_500.rds.part001`) are uploaded. No credential values are
stored in this repository. Before configuring Render, independently verify in
the Supabase dashboard that the bucket remains private and its `SELECT` policy
matches only those two object names and the dedicated runtime user's email.
Do not use the service-role/secret key or create a public model URL.

Keep the session pooler credentials private. Render's
`PINTIG_DATABASE_URL` must use the Supabase Session pooler host and port `5432`,
database `postgres`, Psycopg driver, and TLS, for example the shape
`postgresql+psycopg://<pooler-user>:<URL-encoded-password>@<session-pooler-host>:5432/postgres?sslmode=require`.
Use the exact username and host displayed by Supabase; encode reserved password
characters as URL escapes.

## Stage C — Render Free staging service (after repository push approval)

Use the existing `pintig-staging` Web Service, Docker, root as the Docker build
context, and `deployment-staging`. Do not add a disk, Render database, or paid
instance, or change the existing live service. Configure `/readyz` as the
health-check path. Use the following
environment keys in Render's dashboard only; secret values stay in Render and
must never be committed, logged, or sent in chat:

- `PINTIG_ENVIRONMENT=production`
- `PINTIG_DATABASE_URL=postgresql+psycopg://...` (Supabase shared session
  pooler, port 5432, database `postgres`, TLS required)
- `PINTIG_TOKEN_SECRET` (random, at least 32 bytes)
- `PINTIG_DEMO_ADMIN_PASSWORD`, `PINTIG_DEMO_WORKER_PASSWORD`,
  `PINTIG_DEMO_JOEL_PASSWORD` (unique strong values; no local defaults)
- `PINTIG_INFERENCE_MODE=disabled` (temporary Free demonstration mode)
- `PINTIG_ENABLE_FICTIONAL_BOOTSTRAP=1` (creates missing demo accounts only)
- `PINTIG_FRONTEND_ORIGINS=https://pintig-staging.onrender.com`

Do not configure `PINTIG_TEST_DATABASE_URL`, `VITE_*` secrets, public model
URLs, or a Supabase service-role/secret key. Model Storage credentials and
RSF path variables are not needed in the Free profile. Alembic migrations run
before Uvicorn; startup skips model provisioning and model loading. `/readyz`
reports database and authentication readiness while explicitly reporting that
live inference is disabled.

In Supabase **Integrations → Data API**, turn off automatic exposure of newly
created tables. Migration `20261217_0005` also enables RLS without client
policies and revokes table/sequence privileges from `PUBLIC`, `anon`,
`authenticated`, and `service_role` for all eight PINTIG tables. The FastAPI
database-owner connection remains the only intended route to patient data.
After migrations, verify `relrowsecurity=true` for all eight PINTIG tables and
that `has_table_privilege` returns false for the API roles. Migration
`20261217_0005` protects the tables through direct PostgreSQL grants as well as
RLS. Turn off Supabase **Integrations -> Data API -> Automatically expose new
tables** so future tables are not exposed by default. A request to the
Supabase REST endpoint for `/patients` with only the publishable key must not
return patient rows. Keep the service-role key out of Render and the frontend.

## Stage D: transfer and verify the hosted demonstration

Render Free has no attached disk or service shell. Startup migrates the staging
database and creates only missing demonstration accounts. It does not seed
patient rows or predictions. The additive transfer script checks that its
source is local, its destination is the configured Supabase host, all 25 source
patients are fictional, and every saved prediction has the pinned model
checksum, a valid CIF, seven predictors, classification provenance, and
research-only labels. It defaults to dry-run and refuses any destination
cohort conflict.

After the first healthy deployment, from the repository root in PowerShell run:

```powershell
.\.venv-backend\Scripts\python.exe -m pip install -r backend\requirements.lock
.\.venv-backend\Scripts\python.exe -m backend.deployment.transfer_fictional_demo
.\.venv-backend\Scripts\python.exe -m backend.deployment.transfer_fictional_demo --apply
.\.venv-backend\Scripts\python.exe -m backend.deployment.verify_saved_research_history
```

The first transfer command is a dry-run; inspect its counts. `--apply` is the
only command that writes, and it is additive. It copies patients, screenings,
questionnaire snapshots, ordinary assessment history, saved RSF predictions,
and model metadata while remapping foreign keys to the staging demo accounts.
It never copies password hashes or deletes/updates destination rows. Both
scripts read the ignored local `.env` and `.env.render.staging` files and do not
display credentials or patient data.

Verify staging with fictional records only:

1. `/readyz` reports PostgreSQL connected, auth configured, and
   `live_inference_enabled=false`.
2. Sign in with the bootstrapped Healthcare Worker account.
3. Open the saved patients and research predictions. Confirm the UI identifies
   each as a previously persisted RSF result and shows its CIF, temporal
   analysis, and research-only provenance.
4. Confirm the five-category distribution matches saved fictional records.
   New RSF predictions must be shown as temporarily unavailable in this hosted
   demonstration; the 27-predictor questionnaire does not create RSF output.
5. Register another fictional patient, complete screening and questionnaire,
   save an ordinary assessment, and confirm it appears in assessment history.
   Do not describe this ordinary illustrative assessment as RSF output.

## Local fallback and references

For pinned R dependencies, native-library cleanup checks, the dependency failure
analysis and manual Linux verification commands, see
[R runtime provisioning](R_RUNTIME_PROVISIONING.md). A successful frontend build
does not verify Linux package compilation, model inference or the 512 MiB limit.

### Frontend build-context regression check

The `**/data/**` Docker exclusion also matches `src/data/ipaq27.json`, a
committed public questionnaire definition imported by `assessment27.ts`. Keep
the narrow exception for that exact file in `.dockerignore`; other files under
`src/data` remain excluded. The file was present at `1df3e08` with the correct
filename case; neither Git nor TypeScript configuration caused its absence
inside the Docker build.

`npm run check` includes `tests/dockerBuildContext.test.mjs`, which checks
tracked Docker inputs, exact-case relative frontend imports, and continued
exclusion of secrets, private data and model artifacts. This repository-rule
audit and a local build do not replace a real Linux Docker image build.

SQLite remains the backend test fallback. Existing SQLite/PostgreSQL tests can
be run without Docker. A local container build cannot be verified in the
current Windows environment because Docker Desktop/WSL and Linux R are not
available; this deployment uses Render's remote Docker builder instead.

- [Render Free services](https://render.com/docs/free)
- [Render Docker services](https://render.com/docs/docker)
- [Render health checks](https://render.com/docs/health-checks)
- [Supabase Postgres connection options](https://supabase.com/docs/guides/database/connecting-to-postgres)
- [Supabase Storage file-size limits](https://supabase.com/docs/guides/storage/uploads/file-limits)
- [Supabase Storage access control](https://supabase.com/docs/guides/storage/security/access-control)
- [Supabase Free project pausing](https://supabase.com/docs/guides/platform/free-project-pausing)
