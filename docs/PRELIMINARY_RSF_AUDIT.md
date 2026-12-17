# Preliminary RSF audit and limits

## Selected artifact

The local research harness contains `questionnaire_model/questionnaire_rsf_500.rds`, with inference implemented in `infer_7p_rsf.R`. The backend invokes that script directly, checks the artifact SHA-256 (`6989c1cb6b100cfbfdcb7e05ab930541f31b50ed5f9f1bbb645c0cb1539f766d`), and validates output before storage. A genuine inference was run with fictional inputs (age 58, male, SBP 132, DBP 82, BMI 27.4, current smoking 0, BP medication 0): it returned a 152-point event-specific CIF ending at 3652.5 days and 10-year target CIF 0.1666676933. The API regression test repeats this inference and checks persistence/retrieval in temporary SQLite.

The training manifest describes a modified Framingham teaching cohort of 4,121 records, with 3,298 training and 823 held-out records; the documented endpoint counts are 362 recorded-CVD events, 206 recorded deaths as competing events, and 3,553 censored observations. Predictors are age, sex, systolic and diastolic blood pressure, BMI, current smoking, and blood-pressure medication. The output is a recorded-CVD proxy with competing recorded deaths; it is not the thesis's intended major cardiovascular event composite. Available notes do not establish death causes or a formal external/clinical validation. The 10-year model horizon is supported computationally by the artifact, but its calibration and clinical validity are not established.

The 27-predictor experimental artifact remains behind its existing compatibility gate. The current assessment questionnaire is not silently mapped into that model. Research inference is a separate, explicitly triggered workflow with compatible fictional predictor input. No hardcoded CIF fallback is used.

## Philippine data readiness

The accessible LSAHP Wave 1 files include baseline data and a codebook, but Wave 1 alone is not prospective follow-up and must not be treated as incident-outcome or censoring data. Wave 2 remains pending according to the project brief. The local CLHNS materials contain longitudinal-wave files and accompanying documentation, but this implementation pass did not establish participant linkage, adjudicated incident CVD event dates, cause-specific death dates, censoring dates, eligible sample counts, permissions, or a defensible prediction horizon. Therefore no Philippine model is trained or claimed suitable. The next data step is a read-only inventory and codebook mapping under approved data-use terms, followed by participant-level event/follow-up audit before any model training.

## Clinical and operational status

Every response is marked research-only with clinical deployment unauthorized. The application must show: “Preliminary Framingham research model — for technical demonstration only. Not validated for the Filipino population and not intended for clinical decision-making.”

PostgreSQL 18 persistence and actual R inference were verified locally, and the
isolated `pintig_test` workflow passes after all five Alembic migrations,
including the RLS/grant-lock migration. The local test server has no Supabase
`anon`, `authenticated`, or `service_role` roles, so it verifies RLS/table
creation but cannot independently prove grants on the hosted project. The
reported Supabase staging resources still need to be connected, migrated, and
checked before hosted Data API privacy, Linux inference, memory use, and restart
persistence can be claimed as verified.
