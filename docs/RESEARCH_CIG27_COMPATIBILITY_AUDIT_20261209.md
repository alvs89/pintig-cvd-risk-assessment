# Research CIG 27-predictor compatibility audit — 2026-12-09

## Decision

**Option C: retain the compatibility block. Do not enable the graph for current
questionnaire assessments and do not retrain a replacement model from the
available data.**

The current model is a research-only Framingham recorded-CVD proxy forest, not
a model validated for Philippine participants or the intended adjudicated
first-major-CVD/non-CVD-death outcome. Its 4,191-row training set combines
selected observed Framingham baseline fields with synthetic questionnaire
responses and derived predictors. The training generator explicitly says the
synthetic values are not participant observations; the saved model
[protocol](../analysis/results/rsf27_questionnaire_aligned_proxy_20261103_v3/protocol.json)
sets `deployment_approved` to `false`.

The available material does not support a scientifically defensible mapping
from current questionnaire responses to all trained predictors. In particular,
the SES reference is synthetic, the diet and smoking training transformations
differ from the live protocol, and the passive-smoking training feature is a
different construct. Retraining from the same proxy outcomes and synthetic
responses would create another internally executable simulation, not evidence
that questionnaire inputs estimate participants' risks. The intended outcome
and competing-death cause are also not established by the available proxy
labels.

No source code, questionnaire, dataset, model, or training artifact was
changed. This file records the requested audit matrix. The existing
compatibility guard remains necessary.

## Evidence and model status

- The saved forest exists at
  [model_RESEARCH_ONLY.rds](../analysis/results/rsf27_questionnaire_aligned_proxy_20261103_v3/model_RESEARCH_ONLY.rds).
  Its SHA-256 is
  `f1c95bc1f4e43890475f8b38cb092995e79c29ccb0deb439f160962606091d34`.
  R 4.6.1 and the configured `Rscript.exe` are present locally.
- The frozen dataset
  [metadata](../analysis/reports/questionnaire_27_questionnaire_aligned_20261103_v1/metadata.json)
  identifies 4,191 Framingham baseline records.
  Age, sex, SBP, DBP, heart rate, hypertension, BP medication, diabetes, and
  current smoking intensity are observed baseline fields; the remaining
  questionnaire-derived predictors are synthetic or derived from synthetic
  responses.
- The outcome is a **recorded-CVD proxy**; death before recorded CVD has
  unverified cause. The frozen data contain 369 recorded-CVD proxy events, 218
  competing-death proxy events, and 3,604 censored records.
- [train.R](../analysis/scripts/rsf27_questionnaire_aligned_v1/train.R) uses
  frozen participant folds and training-only preprocessing. It
  fits SES PCA/ECDF within each training split and imputes selected fields
  during training. Inference does not perform those missing-value imputations.
- The model has successfully returned and passed CIF checks for a manually
  constructed fictional contract fixture. That verifies the model adapter, not
  compatibility with current questionnaire answers.
- The browser test completed the current fictional questionnaire flow at
  desktop, tablet, and mobile widths. All three blocker messages appeared,
  `Refresh research CIG` remained disabled, and the endpoint received no
  request.

## Predictor compatibility matrix

“Nominal match” means the field's label, units, or encoding resemble the
questionnaire field. It does **not** establish that the trained distribution is
observed, representative, or suitable for participant-level inference.

| Predictor name | Current questionnaire field | Original training dataset field | Original model transformation | Current questionnaire transformation | Compatibility status | Evidence/source file | Required action |
|---|---|---|---|---|---|---|---|
| `age_years` | Profile date of birth; age eligibility 35–70 | `age_years` from Framingham `AGE` | Baseline age in years; no feature scaling documented | Calculate age at assessment from DOB | Nominally aligned; observed training field | [Q], [G], [T], [A] | Preserve age-at-assessment and eligibility checks; use only with an outcome-appropriate validated dataset. |
| `sex_male` | Recorded patient sex | `sex_male` from `SEX` | `SEX == 1` encoded 1, otherwise 0 | Male → 1; female → 0; other/unavailable → null | Nominally aligned; observed training field | [Q], [G], [T], [A] | Preserve explicit coding and block unsupported/missing values; validate in the target population. |
| `ses_index_0_100` | `gen3Education`, `familyIncomePH`, `incomeSupportedPeople` | `ses_index_0_100`; raw responses also in synthetic sidecar | Synthetic income-band representatives in PHP; square-root equivalization; log1p; one-hot education; fold-fitted PCA and training-fold ECDF | Retain income as an interval and education as categorical; `householdSes()` deliberately returns no score absent an approved reference | **Incompatible; blocked** | [Q], [F], [S], [G], [T], [A] | Obtain an approved reference/scoring protocol or redesign predictors and train/evaluate on suitable data. Do not use the synthetic representatives as participant incomes. |
| `urban_rural_residence` | `residenceClass` plus `residenceReference` provenance | `urban_rural_residence` | Synthetic binary generated from a latent SES value plus random noise | Official PSA barangay class with source provenance; missing provenance → null | **Construct/provenance mismatch** | [Q], [F], [G], [A] | Train against verified classifications with matching provenance; do not treat the synthetic latent class as an observed PSA classification. |
| `waist_cm` | `waist1`, `waist2` | `waist_cm` | Synthetic equation from age, sex, SBP, and noise; rounded paired measurements | Mean of two measured values in cm | Same nominal quantity; training values synthetic | [Q], [G], [A] | Require an appropriate dataset with measured waist values or keep any simulation explicitly synthetic. |
| `hip_circumference_cm` | `hip1`, `hip2` | `hip_circumference_cm` | Synthetic equation from age, sex, waist, and noise; rounded paired measurements | Mean of two measured values in cm | Same nominal quantity; training values synthetic | [Q], [G], [A] | Require an appropriate dataset with measured hip values or keep any simulation explicitly synthetic. |
| `sbp_mmhg` | `sbp1`, `sbp2` | `sbp_mmhg` from `SYSBP` | Observed baseline systolic pressure in mmHg | Mean of two recorded systolic readings | Nominally aligned; training uses observed baseline value | [Q], [G], [T], [A] | Preserve units and validation; confirm measurement protocol against any future training cohort. |
| `dbp_mmhg` | `dbp1`, `dbp2` | `dbp_mmhg` from `DIABP` | Observed baseline diastolic pressure in mmHg | Mean of two recorded diastolic readings | Nominally aligned; training uses observed baseline value | [Q], [G], [T], [A] | Preserve units and validation; confirm measurement protocol against any future training cohort. |
| `heart_rate_bpm` | `pulse1`, `pulse2` | `heart_rate_bpm` from `HEARTRTE` | Observed baseline bpm; missing values imputed from training-fold median | Mean of two measured readings; missing/incomplete values remain unavailable | Partial; missingness behavior differs | [Q], [G], [T], [A] | Do not copy the fold median into live inputs; require complete measurements or define and validate a new protocol. |
| `hypertension_history` | `hypertension` diagnosis response | `hypertension_history` from `HYPERTEN` | Observed baseline binary status | Yes/No response encoded 1/0; unknown remains null | Nominal binary match; training uses an observed baseline variable | [Q], [G], [T], [A] | Confirm the clinical definition and ascertainment match in any target dataset. |
| `bp_medication` | `bpMed` medication response, distinguishing current from past use | `bp_medication` from `BPMEDS` | Observed baseline medication field; training-fold mode imputation | Current use → 1; no/past use → 0; unknown → null | Partial; current/past semantics and missingness need validation | [Q], [G], [T], [A] | Preserve current-use semantics; do not apply training-fold imputation to live requests. |
| `diabetes` | `diabetes` diagnosis response | `diabetes` from `DIABETES` | Observed baseline binary status | Yes/No response encoded 1/0; unknown remains null | Nominal binary match; training uses an observed baseline variable | [Q], [G], [T], [A] | Confirm diagnostic definition and target-population ascertainment. |
| `diabetes_medication` | `diabetesMed` current medication response | `diabetes_medication` | Synthetic indicator conditional on diabetes and a random draw | Current use → 1; no/past use → 0; unknown → null | Same coding, but training value is synthetic | [Q], [G], [T], [A] | Require observed medication data or explicitly retain a simulation-only interpretation. |
| `lipid_lowering_medication` | `lipidMed` current medication response | `lipid_lowering_medication` | Synthetic indicator generated from age, SBP, and random draws | Current use → 1; no/past use → 0; unknown → null | Same coding, but training value is synthetic | [Q], [G], [T], [A] | Require observed medication data or explicitly retain a simulation-only interpretation. |
| `family_history_cvd` | Applicable `family_*` CHD/stroke responses | `family_history_cvd` | Synthetic binary generated from age, sex, and a random draw | Any reported positive relative → 1; all applicable No → 0; unresolved answers → null | **Training construct is synthetic, not the questionnaire composite** | [Q], [G], [A] | Train from source-equivalent family-history responses; document relative, disease, and missingness rules. |
| `alcohol_ethanol_g_week` | `alcoholHistory`, selected `alc_*`, frequency, and quantity | `alcohol_ethanol_g_week` | Synthetic single beverage, quantity, reference volume, ABV, and ethanol density | Sum beverage frequency × quantity × reference volume × assumed ABV × density | Formula is related; beverage mix and training distribution are synthetic | [Q], [G], [A] | Approve the alcohol construct and assumptions; use matching source-level responses in training and inference. |
| `heavy_episodic_alcohol` | `heavyAlcohol` monthly >5 drinks/day response | `heavy_episodic_alcohol` | Synthetic flag partly generated from synthetic quantity and random draws | Direct response encoded 1/0; unresolved/former-use responses block | Same binary shape, but synthetic training definition | [Q], [G], [A] | Use observed, definition-matched responses in training; do not infer a positive answer from synthetic quantity. |
| `smoking_status` | `smokeEver`, `smokeCurrent` | `smoking_status`; current status uses `CURSMOKE` | Observed current smoking; former status generated synthetically among non-current smokers | Ever/current responses map to Never, Former, or Current | Partial; current status observed, former/never training labels partly synthetic | [Q], [G], [T], [A] | Establish matching status definitions and source data for all categories. |
| `smoking_pack_years` | `smokeAverage`, `smokeStart`, `smokeStop`, `smokeBreak`, `smokeBreakYears` | `smoking_pack_years` plus synthetic smoking-response sidecar | Average cigarettes/day ÷ 20 × synthetic duration; clipped to 0–100 and rounded to 4 decimals; sidecar average rounded afterward | Average cigarettes/day ÷ 20 × smoking years net of reported breaks; no cap or rounding | **Incompatible; blocked** | [Q], [G], [T], [A] | Define one reproducible source-based formula and regenerate training features from unrounded source responses; do not patch only the live cap/rounding. |
| `current_smoking_intensity_cigs_day` | `smokeNow` current cigarettes/day | `current_smoking_intensity_cigs_day` from current `CIGPDAY` | Observed for current smokers; current-only training-fold median imputation for missing values; non-current set to zero | Current daily count; confirmed non-current → 0; unknown/missing remains null | Nominally aligned when observed; missingness behavior differs | [Q], [G], [T], [A] | Require a valid current count or retain null/block; never reuse training-fold median as a live value. |
| `passive_smoking_childhood` | `passiveChild` childhood household exposure | `passive_smoking_childhood` | Synthetic binary from a random draw | Direct Yes/No response; unknown remains null | Same binary shape, but training value is synthetic | [Q], [G], [A] | Require observed, definition-matched exposure data or explicitly limit to simulation. |
| `passive_smoking_adult_years` | `passiveHome`, `passiveOutside`, domain indicators and domain years | `passive_smoking_adult_years` | One synthetic duration, generated independently as zero or an integer duration bounded by age | Maximum domain duration, the conservative lower bound on union exposure because overlap dates are unknown | **Incompatible; blocked** | [Q], [G], [A] | Choose and document a construct; collect dated intervals for union duration or train on the exact maximum-domain definition using suitable source responses. |
| `activity_min_week` | Full IPAQ long-form activity domains | `activity_min_week` | Synthetic work-walking days × synthetic daily duration | IPAQ domain minutes with applicability, duration, cleaning, and caps | **Domain mismatch**; training simulates only work walking | [Q], [F], [G], [A] | Train from matching IPAQ domains and cleaning rules, or use a predictor defined by the exact training domain. |
| `sitting_minutes_day` | `ipaq26` weekday and `ipaq27` weekend sitting time | `sitting_minutes_day` | Synthetic weekday/weekend values combined as `(5 × weekday + 2 × weekend) / 7` | Same weekday/weekend weighted mean | Arithmetic aligns; training values synthetic | [Q], [G], [A] | Preserve formula; require appropriate observed data before participant-level inference. |
| `diet_score_0_100` | `ffq_*` frequency responses for PINTIG Food6 items | `diet_score_0_100` | Synthetic food-frequency indices and component scoring; all grain items unweighted | Daily frequency conversion; Food6 components; oats and brown rice grain portions each use factor 2 | **Incompatible; blocked** | [Q], [F], [G], [A] | Preserve the documented Food6 method; regenerate/retrain with the same mapped items and factors. |
| `psychosocial_stress` | `stressHome`, applicable `stressWork` | `psychosocial_stress` | Synthetic binary generated from SBP, diet score, and random draws | Stress categories collapsed to binary using the documented threshold; unknown remains null | Same binary shape, but training value is synthetic and generated differently | [Q], [G], [A] | Train from source-equivalent stress responses; do not treat the synthetic outcome-correlated generator as observed stress. |
| `sleep_duration_hours` | `sleep` typical-day reported hours | `sleep_duration_hours` | Synthetic value generated from stress and age with noise, clipping, and rounding | Direct typical-day reported hours; invalid/missing remains unavailable | Same unit and broad label; training value is synthetic | [Q], [G], [A] | Require source-equivalent observed sleep data or keep any generated-data model explicitly simulation-only. |

### Evidence key

- [Q] — [assessment27.ts](../src/services/assessment27.ts)
- [F] — [featureProtocolV1.ts](../src/services/featureProtocolV1.ts)
- [S] — [sesProtocol.ts](../src/services/sesProtocol.ts)
- [G] — [build_dataset.py](../analysis/scripts/rsf27_questionnaire_aligned_v1/build_dataset.py)
- [T] — [train.R](../analysis/scripts/rsf27_questionnaire_aligned_v1/train.R)
- [R] — [researchCig27.ts](../src/services/researchCig27.ts) and [research27Contract.mjs](../src/services/research27Contract.mjs)
- [A] — [COMPATIBILITY_AUDIT.md](./research_cig27_20261105_v1/COMPATIBILITY_AUDIT.md) and [QUESTIONNAIRE_TRAINING_COMPATIBILITY_AUDIT.md](./research_cig27_20261105_v1/QUESTIONNAIRE_TRAINING_COMPATIBILITY_AUDIT.md)

## Verification

- `npm run check`: passed; TypeScript check and all 103 unit tests passed.
- `npm run build`: passed.
- `npx playwright test tests/browser/researchCig27.spec.ts`: passed at 1440,
  820, and 390 CSS-pixel widths. The completed fictional questionnaire showed
  the blockers, kept refresh disabled, and sent zero model requests.
- The saved [v2 model verification](../analysis/results/research_cig27_verification_20261105_v2/verification.json)
  reports a pass for its **manually constructed fictional contract fixture**:
  152 CIF points, 10 annual evaluations, 10-year value `0.052947633087040515`,
  unchanged model hash, and `currentQuestionnaireCompatible: false`. Its
  [service verification](../analysis/results/research_cig27_verification_20261105_v2/service_verification.json)
  reports agreement with direct R output within `2.1e-17`. This is not a
  current-questionnaire inference test.

## Root cause and next requirements

The immediate UI blocker is not a missing endpoint: the frontend
[research27Compatibility](../src/services/researchCig27.ts#L11) returns
`request: null` for known mismatches, so the panel disables refresh and does not
send an inference request. The service and model successfully execute only for
a separately constructed contract fixture.

To reconsider Option C, obtain and approve:

1. A versioned source dataset with the intended predictor definitions and
   defensible outcome, event time, censoring, and competing-event causes.
2. An SES method/reference suitable for the intended population, or a formally
   specified predictor redesign that uses recorded questionnaire categories
   rather than invented representative values.
3. Training responses and feature generation that match the live Food6,
   smoking, passive-exposure, activity, medication, and other questionnaire
   definitions, including missingness rules.
4. A new, independently versioned training protocol and model artifact with
   nested validation, provenance, fixed hyperparameters/seed, checksum, and CIF
   verification.

Until then, do not remove the compatibility gate, enable the button, impute
from synthetic values, or describe the proxy outcome as the intended PURE
Philippines endpoint. The illustrative assessment remains separate and
unchanged.
