# PINTIG local integration checklist

Progress check target: 17 December 2026. This checklist tracks the local
research demonstration. Framingham output is isolated from primary assessment
results and is not approved for clinical decisions.

- [x] Audit the React/Vite checkout, model gates, and adjacent research artifacts
  without changing protected datasets or model artifacts.
- [x] Verify the frozen seven-observed-predictor Framingham competing-risk RSF
  with direct R inference and validate its supported ten-year CIF endpoint.
- [x] Add authenticated FastAPI routes, SQLAlchemy persistence, and five
  Alembic migrations for demo users, fictional patients, screening, ordinary
  illustrative assessments, questionnaire snapshots, audit records,
  immutable research predictions, and locked-down Supabase Data API access.
- [x] Connect patient registration/edit, screening, assessment history,
  questionnaire save/history, and isolated research CIF workflows to the API.
  Refuse sign-in if API, database health, or workspace loading fails; there is
  no frontend-only persistence fallback. The UI reports the active database.
- [x] Apply all migrations to PostgreSQL 18 and verify nine tables, constraints,
  indexes, and head revision `20261216_0004`.
- [x] Exercise authenticated fictional patient creation, eligibility screening,
  questionnaire storage, ordinary assessment history, actual R inference,
  dynamic CIF generation, and research prediction storage on PostgreSQL.
- [x] Stop/restart the FastAPI process and retrieve PostgreSQL patient,
  assessment, questionnaire, and CIF records afterward.
- [x] Verify isolated `pintig_test` URL, database owner, host, role, and schema
  privileges before running its destructive setup; integration test passed 1/1.
  It reset only `pintig_test`, never `pintig_dev`.
- [x] Run SQLite fallback API tests and the focused PostgreSQL-backed browser
  workflow tests; run TypeScript and Vite production build.
- [x] Add versioned five-band classification on unrounded probabilities and
  nullable provenance columns; do not backfill records with unknown rules.
- [x] Add explicitly enabled `pintig_dev`-only demo seeding using the existing
  questionnaire validator and genuine R inference without retraining.
- [x] Add a separate saved research distribution and patient-level research
  CIF history; ordinary illustrative assessments remain separate.
- [x] Return the persisted predictor snapshot with each saved CIF, add a
  prediction-ID route that verifies patient ownership, and hide the repeated
  generic curves on assessment results pages while preserving both model gates.
- [x] Add five-year and ten-year cumulative probabilities plus annual CIF
  increments and tied extrema, using only supported saved step-function values.
- [x] Execute the seeder against `pintig_dev`, verify idempotence, and record
  actual category counts below.
- [x] Complete post-change backend, frontend, PostgreSQL, and browser tests.

Verification results (17 December 2026): PostgreSQL integration passed 1/1 on
preflight-verified `pintig_test`; it applied all five migrations and tested
authentication, patient, screening, questionnaire, ordinary assessment, genuine
R inference, saved CIF, and retrieval from a new client. SQLite fallback,
API/risk-band, and model-provisioning tests passed 14/14. The earlier read-only
browser presentation test passed 1/1 for the PostgreSQL-backed dashboard
distribution, patient profile, saved questionnaire, and CIF chart. TypeScript
passed; frontend tests passed 109/109; Vite production build passed (100 modules
transformed). Migration `20261217_0005` enables RLS on all eight application
tables. The local test PostgreSQL does not contain Supabase API roles, so their
actual hosted grants still need verification. `pintig_dev` remains at
`20261216_0004`.

The idempotent seed created 25 fictional patients, screenings, completed
questionnaire snapshots, and actual RSF predictions. A rerun returned
`already_seeded` without writes. Persisted category totals are Very Low 5, Low
5, Moderate 5, High 5, Very High 5. Every saved CIF ended at 3,652.5 days,
was nondecreasing, matched its saved ten-year probability and versioned
classification, and was research-only. The development database's five
ordinary assessment records remain separate. The legacy checksum and CSS
baseline tests pass; protected legacy source and its expected checksum remain
unchanged.

The seven-predictor model remains a preliminary Framingham research model, not
validated for Filipino participants and not for clinical decisions. The
27-predictor compatibility gate remains closed; the expanded questionnaire is
not used as input to the seven-predictor inference. Research predictions remain
stored separately from ordinary illustrative assessment records.

The ignored root `.env` is configured and verified without displaying secret
values. PostgreSQL app connectivity is confirmed as `pintig_app` on `pintig_dev`;
all four local development migrations are at head. The isolated test database `pintig_test` is owned by `pintig_app` and
configured in ignored `.env`. After tests, `pintig_dev` remains unchanged and
contains only the existing fictional demonstration records. Health reports
PostgreSQL mode, a verified Framingham artifact, and clinical deployment
authorization disabled.

## CIF and deployment follow-up (17 December 2026)

- Results pages now use the patient's saved PostgreSQL research prediction
  history for the seven-predictor curve. The response includes the exact saved
  input snapshot; the API detail route verifies both prediction ID and patient
  ID. Risk band/version, model version, 10-year endpoint, and research-only
  flags are validated before a curve is drawn. No saved compatible prediction
  produces an unavailable/no-saved-prediction state.
- The old identical illustrative preview and duplicate ordinary-result curve
  are suppressed on Results. The independent 27-predictor compatibility panel
  remains visible without displaying its generic placeholder curve there.
- Temporal summaries are implemented from the actual CIF grid: step-function
  evaluations at five and ten years, annual increments from year 0 through
  year 10, all tied largest/smallest intervals, and valid flat zero-risk
  intervals. Unsupported year counts and real decreases are rejected. No
  smoothing or out-of-horizon estimation is used.
- Existing PostgreSQL contains 25 fictional presentation patients and 25
  saved research predictions, currently 5 per versioned risk category. All
  stored predictions are research-only and not authorized for clinical use.
- Render Free + Supabase staging preparation: the root Dockerfile builds React
  and provides Python/FastAPI, R 4.6.1, randomForestSRC 3.9.0, and the portable
  seven-predictor inference worker. The private 77,982,201-byte model remains
  outside Git and the image; the runtime can reconstruct it from two private
  Supabase Storage chunks and verify the pinned SHA-256 on cold start. It uses
  Supabase PostgreSQL session pooling. The entrypoint now verifies/replaces a
  corrupt local copy when provisioning is configured, and private downloads
  reject cross-origin redirects. Production demo bootstrap and hosted seeding
  retain explicit passwords, double opt-in, and exact database-name allowlist.
- Deployment preparation: the owner created Supabase Free project
  `pintig-staging`, private `pintig-models` bucket, dedicated read-only model
  Storage user/policy, and uploaded the two checksum-verified model chunks. The
  repository now includes a root Dockerfile, secure model reconstruction,
  Alembic RLS/grant protections, and deployment instructions. Changes are not
  pushed. The existing `pintig.onrender.com` service remains untouched. Render's
  Linux image build, hosted R inference and memory, Supabase ACL verification,
  hosted CIF persistence, and restart behavior remain unverified until staging
  is created and exercised.
- Provisioning verification: focused private-model provisioning tests passed
  **4/4** (streamed reconstruction/checksum, corruption rejection, credential
  validation, cross-origin redirect refusal). Python compile checks and
  `git diff --check` passed. Docker and Linux inference were not run locally.
- Current verification (17 December 2026): `npm run check` passed
  (**109/109**) with normal Windows process permissions, `npm run build` passed
  (100 Vite modules), SQLite/FastAPI/risk/provisioning tests passed **14/14**,
  and isolated PostgreSQL/R integration passed **1/1** on `pintig_test`. The
  restricted sandbox blocks Node child-process spawning and denies writes inside
  Python-created temporary directories; these checks passed with normal local
  permissions, without changing OS security. Docker image build and Linux R
  inference remain unverified because Docker/WSL is not installed.
- Browser coverage limitation: the dashboard/profile presentation was verified
  in Chromium, and the Results panel is covered by TypeScript/unit and API
  provenance checks. A new end-to-end attempt to open Results through the legacy
  assessment form did not locate the expected form selector, so a browser-level
  Results-page screenshot/flow is still pending. The failed exploratory test
  was removed; no production code was changed to accommodate its selector.
