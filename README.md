# PINTIG — Frontend Prototype

Project repository: [alvs89/pintig-cvd-risk-assessment](https://github.com/alvs89/pintig-cvd-risk-assessment).

A **React + TypeScript + Vite + CSS** frontend preserving the PINTIG v27 design,
branding, questionnaire, navigation and workflows, integrated with a local
FastAPI/PostgreSQL backend and an isolated seven-predictor Framingham RSF
research demonstration. Authenticated patient, screening, questionnaire,
ordinary-assessment, and research-history workflows persist through the API.
The original application is preserved unchanged in
`legacy/PINTIG_Web_Application_v27.html`.

## Run locally

Use Node.js 22.12+ (or 20.19+) and npm:

```powershell
npm ci
npm run dev
```

Open **http://127.0.0.1:5173/**. Dependencies and the lockfile are included in the
project configuration. Reloading restores the starting fictional records.

For the production frontend:

```powershell
npm run start:local
```

`start:local` builds and serves the frontend on **http://127.0.0.1:5174/**.
`npm run preview` also serves the built Vite application. The original standalone
HTML can still be opened directly without installing dependencies.

## Local research API (preliminary)

The local API uses Python/FastAPI, SQLAlchemy, Psycopg, and Alembic. Its model
artifact remains in the private local research harness, outside this repository.
Use fictional records only. Framingham output is not validated for the Filipino
population and is not for clinical decision-making. The 27-predictor model gate
remains closed. See [the backend setup](backend/README.md),
[the preliminary model audit](docs/PRELIMINARY_RSF_AUDIT.md), and the
[P0 implementation checklist](docs/P0_IMPLEMENTATION_CHECKLIST.md).

PostgreSQL 18 migrations, authenticated persistence, restart retrieval, actual R
inference, and the isolated PostgreSQL integration test have been verified
locally. See the checklist for detailed results.

## Configuration

No environment file is required by the current frontend. Application code does not
read `import.meta.env`, and the Node scripts do not load `.env` files. Set optional
tooling variables in the shell before running the relevant command:

| Variable | Used by | Default / purpose |
| --- | --- | --- |
| `PORT` | `scripts/serve.mjs` | `5174`; changes the production static-server port |
| `PINTIG_PREVIEW_URL` | `scripts/verify-production.mjs` | `http://127.0.0.1:5174`; selects the production server to verify |
| `PLAYWRIGHT_CHROMIUM_EXECUTABLE` | Browser tests and production verification | Optional path to an existing Chromium executable; otherwise Playwright uses its installed browser |
| `CI` | `playwright.config.ts` | When set to a nonempty value, prevents tests from reusing an existing development server |

For example, to verify the production server on another port, use two terminals:

```powershell
# Terminal 1
$env:PORT = '5175'
npm run start:local
```

```powershell
# Terminal 2
$env:PINTIG_PREVIEW_URL = 'http://127.0.0.1:5175'
npm run verify:production
```

The browser-test server remains on port `5173`; `PORT` does not change it.
Never put secrets or patient information in `VITE_*` variables: Vite can expose
them to browser code. Future backend settings belong in server-only configuration.

## Fictional demo accounts

| Role | Email | Password |
| --- | --- | --- |
| Administrator | `admin@pintig.demo` | `Admin123!` |
| Healthcare Worker | `worker@pintig.demo` | `Worker123!` |

The local backend now provides authenticated demo accounts and role checks for
fictional records. This remains a progress-check prototype, not a production
clinical service. Use fictional data only.

## Project structure

```text
src/
  main.tsx / App.tsx         React entry and page composition
  components/               Shared forms, tables, identity controls and dialog
  layouts/                  Workspace, branding and role-specific navigation
  pages/                    All patient, assessment and administrative screens
  state/                    Typed fictional records, subscriptions and actions
  services/                 Prediction, guidance, explanation, snapshots, reports
  types/                    Domain and future prediction-service contracts
  utils/                    Age/date, phone and unrounded risk-band functions
  styles.css                Preserved v27 CSS
legacy/                     Original HTML and extracted baseline JavaScript
tests/                      Source-integrity, service and browser regressions
docs/                       Inventory, migration plan, verification and boundaries
scripts/serve.mjs            Local production static server
```

## Demonstrable workflows

- Administrator and Healthcare Worker login, role menus, account switching and sign-out.
- Patient registration, editing, generated record numbers, details and name visibility.
- Full non-laboratory questionnaire, eligibility checks, core/extended inputs and live derivations.
- Illustrative continuous 10-year estimates, risk bands, calculation factors and educational guidance.
- Save-once assessment snapshots, history, filtering and printing with identities concealed.
- Administrator reports/CSV, user management and activation, audit filters and JSON exports.
- Help, FAQs, About, My Account, confirmation dialogs and responsive layouts.

The prediction, risk bands, explanation and educational rules are separate and
versioned. The illustrative prediction formula and guidance rules match v27.
New snapshots copy their inputs and guidance so later form changes do not alter them.

## Checks

```powershell
npm run check
npm run build
npx playwright install chromium
npm run test:e2e
```

With the production server running on port 5174, `npm run verify:production`
checks its assets, React login and dashboard geometry against the original v27.

`check` runs strict TypeScript validation and Node regression tests. Browser tests
start Vite automatically and cover both roles, intake, saved records, exports,
responsive rendering and field-by-field parity with the original questionnaire.
An existing Chromium executable can be selected with the
`PLAYWRIGHT_CHROMIUM_EXECUTABLE` environment variable.

See [verification](docs/VERIFICATION.md) and the
[frontend architecture, migration history and integration roadmap](docs/FRONTEND_MIGRATION.md).
All subsequent frontend work follows the permanent [UI/UX standards](docs/UI_UX_STANDARDS.md).

## Scope and limitations

The frontend uses **illustrative calculations**, not a trained competing-risk RSF
or clinically validated prediction. Its intended research scope remains first major
cardiovascular event within 10 years, ages 35–70 at baseline, with non-CVD death as
the intended competing event. Display categories use the unrounded probability:
WHO 2019 display bands: Very Low <5%, Low 5–<10%, Moderate 10–<20%, High 20–<30%, Very High ≥30%, following the [WHO 2019 cardiovascular risk chart ranges](https://www.who.int/docs/default-source/ncds/19tlgh0153-appendix2.pdf). These bands label the illustrative PINTIG estimate only; PINTIG does not calculate the WHO risk model.

The local FastAPI/PostgreSQL integration is a progress-check prototype, not a
production clinical service. A separate preliminary Framingham model is invoked
only by the authenticated, fictional-patient research workflow. Local research
datasets and model artifacts are excluded from Git and are not frontend assets.
See [research analysis status](docs/RESEARCH_ANALYSIS_STATUS.md) for endpoint,
synthetic-data, and evaluation limitations, and
[known limitations](docs/KNOWN_LIMITATIONS.md) for application scope.

## Current questionnaire intake (27 proposed predictors)

New Risk Assessment collects source-referenced questionnaire responses and saves them for the session without risk calculation. Historical illustrative results remain available. The proposed schema is blocked from both existing calculators. See [assessment documentation](docs/assessment27/IMPLEMENTATION.md) for the 13-source review, 27-feature mapping, storage contract and unresolved scoring definitions. See [Feature Engineering Protocol v1.0](docs/feature_engineering/v1.0/PROTOCOL.md) and its generated [data dictionary](docs/feature_engineering/v1.0/data_dictionary.csv) for the equations, provenance, source review and dataset comparison. Earlier descriptions of live illustrative assessment calculation refer to the retained historical workflow.

Current SES status: [Reference protocol 1.3](docs/feature_engineering/v1.3/SES_PROTOCOL.md). The old 50/50 formula is retired. Source responses and square-root-adjusted income bounds are retained; SES remains unavailable until suitable reference data and validated scoring parameters exist. Prediction remains disabled.

## Local backend startup

For the PostgreSQL-backed prototype, configure the ignored root `.env` using
`.env.example`, then follow the database role creation, migrations, demo-account
bootstrap, and two-terminal startup steps in [backend/README.md](backend/README.md).
The frontend persists patients, screening, questionnaire snapshots, ordinary
illustrative records, and separate research CIF history when backend login
succeeds. Until a PostgreSQL run is completed, SQLite remains available for
development tests. Use fictional records only; the preliminary research output
is not clinically validated or authorized.
