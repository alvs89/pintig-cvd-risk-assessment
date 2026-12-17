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
- At each cold start, the entrypoint downloads two private Supabase Storage
  objects (40 MiB and the remainder), verifies the pinned model size and
  SHA-256, reconstructs the model atomically in the ephemeral filesystem, then
  applies Alembic migrations and serves FastAPI. It verifies/replaces a bad
  existing copy when storage is configured.
- Supabase Auth credentials for a dedicated machine user authorize read-only
  access to exactly the two model objects through Storage RLS. Do not use a
  service-role/secret key or a public bucket. The frontend never receives
  these credentials.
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

This repository preparation is intended for the separate `deployment-staging`
branch. Render cannot build it until its owner-approved push. Use a new staging
service only; do not reconnect or redeploy the existing live service.

## Staging resources already prepared

The owner reports that the Supabase Free project `pintig-staging`, its private
`pintig-models` bucket, Session pooler details, dedicated Supabase Auth runtime
user, publishable key, and read-only Storage policy are configured. The two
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

Create a **new** Render Web Service from GitHub, select Docker, root as the
Docker build context, and the approved staging branch. Do not choose a disk,
Render database, paid instance, or change the existing `pintig.onrender.com`
service. Configure `/readyz` as the health-check path. Use the following
environment keys in Render's dashboard only; secret values stay in Render and
must never be committed, logged, or sent in chat:

- `PINTIG_ENVIRONMENT=production`
- `PINTIG_DATABASE_URL=postgresql+psycopg://...` (Supabase shared session
  pooler, port 5432, database `postgres`, TLS required)
- `PINTIG_TOKEN_SECRET` (random, at least 32 bytes)
- `PINTIG_DEMO_ADMIN_PASSWORD`, `PINTIG_DEMO_WORKER_PASSWORD`,
  `PINTIG_DEMO_JOEL_PASSWORD` (unique strong values; no local defaults)
- `PINTIG_RSCRIPT=/usr/local/bin/Rscript`
- `PINTIG_RSF_MODEL_DIR=/var/data`
- `PINTIG_RSF_MODEL_FILE=/var/data/questionnaire_rsf_500.rds`
- `PINTIG_RSF_MODEL_MANIFEST=/app/backend/deployment/research_model_manifest.json`
- `PINTIG_RSF_INFERENCE_SCRIPT=/app/backend/deployment/infer_7p_rsf.R`
- `PINTIG_FRONTEND_ORIGINS=https://<new-staging-service>.onrender.com`
- `PINTIG_MODEL_STORAGE_URL=https://<project-ref>.supabase.co`
- `PINTIG_MODEL_STORAGE_ANON_KEY` (the project's publishable/anon key; not a
  service-role/secret key)
- `PINTIG_MODEL_STORAGE_EMAIL` and `PINTIG_MODEL_STORAGE_PASSWORD` (dedicated
  machine Auth user)
- `PINTIG_MODEL_STORAGE_BUCKET=pintig-models`

Do not configure `PINTIG_TEST_DATABASE_URL`, `VITE_*` secrets, public model
URLs, or a Supabase service-role/secret key. Alembic migrations run in the
container entrypoint before Uvicorn. `/readyz` should stay unhealthy until the
database and the checksum-verified model are ready.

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

## Stage D — seed and verify the hosted demonstration

Render Free has no attached disk and does not provide the paid-service shell
workflow documented for the earlier design. Do not add a public seed endpoint
or enable seeding automatically at startup. After the staging app is healthy,
we will run the existing explicitly gated bootstrap and seeder from an
authorized local PowerShell environment configured to point only at the new
Supabase database. The hosted seeder itself refuses a database unless the
exact database name is allowlisted and the explicit opt-ins are set. Confirm
the active target is the staging Supabase project before running it; never
target `pintig_dev`, `pintig_test`, or production.

Verify in staging, using fictional records only:

1. `/readyz` reports PostgreSQL connected and the expected model version/checksum.
2. Sign in with an account bootstrapped with unique staging credentials.
3. Load the saved fictional patient and stored research prediction.
4. Submit one new compatible fictional seven-predictor research profile and
   verify an actual individualized CIF is returned and persisted. Confirm
   `research_only=true` and `clinical_deployment_authorized=false`.
5. Refresh and restart the service; retrieve that same prediction and CIF from
   Supabase again. The filesystem copy may disappear on restart, so verify the
   next startup re-downloads and validates the model.
6. During readiness, model load, and inference, watch the new Render service's
   memory/CPU charts. Record the peak visible memory and inference latency.
   Stop the Free deployment if it repeatedly restarts, fails readiness, or
   approaches its 512 MB limit; do not infer safe operation from image build
   success alone. No actual Linux inference or hosted memory result is claimed
   until this staging exercise completes.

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
