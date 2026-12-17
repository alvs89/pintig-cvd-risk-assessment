import { test, expect } from "@playwright/test";

test("browser reaches authenticated FastAPI through Vite and receives a persisted RSF CIF", async ({ page }) => {
  await page.goto("/");
  const result = await page.evaluate(async () => {
    const login = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: "worker@pintig.demo", password: "Worker123!" }),
    });
    if (!login.ok) throw new Error(`API login failed: ${login.status}`);
    const { access_token } = await login.json();
    const headers = { Authorization: `Bearer ${access_token}`, "Content-Type": "application/json" };
    const screeningResponse = await fetch("/api/screenings", {
      method: "POST", headers,
      body: JSON.stringify({ patient_id: 1, age_years: 58, protocol_version: "PINTIG-AGGREGATE-PHILPEN2022-2", answers: { warningSigns: "No", cardiovascularHistory: "No" } }),
    });
    if (!screeningResponse.ok) throw new Error(`Eligibility screening failed: ${screeningResponse.status} ${await screeningResponse.text()}`);
    const screening = await screeningResponse.json();
    const assessmentResponse = await fetch("/api/assessments", {
      method: "POST", headers,
      body: JSON.stringify({ patient_id: 1, screening_id: screening.id, assessment_date: "2026-12-16", risk: 0.16, risk_band: "Moderate", model_version: "ILLUSTRATIVE-0.2", inputs: { sbp: "132", dbp: "82", bmi: "27.4" }, explanation: "Illustrative only", guidance: "General education", guidance_rules: [], preassessment_version: "PINTIG-AGGREGATE-PHILPEN2022-2" }),
    });
    if (!assessmentResponse.ok) throw new Error(`Assessment save failed: ${assessmentResponse.status} ${await assessmentResponse.text()}`);
    const assessment = await assessmentResponse.json();
    const assessmentHistory = await fetch("/api/assessments?patient_id=1", { headers });
    if (!assessmentHistory.ok) throw new Error(`Assessment history failed: ${assessmentHistory.status}`);
    const assessmentRows = await assessmentHistory.json();
    if (!assessmentRows.some((item: { id: number }) => item.id === assessment.id)) throw new Error("Saved ordinary assessment was absent from history.");
    const prediction = await fetch("/api/research/predictions", {
      method: "POST",
      headers,
      body: JSON.stringify({
        patient_id: 1,
        predictors: { age_years: 58, sex_male: 1, sbp_mmhg: 132, dbp_mmhg: 82, bmi_kg_m2: 27.4, current_smoker: 0, bp_medication: 0 },
        screening: { version: "PINTIG-AGGREGATE-PHILPEN2022-2", ageYears: 58, answers: { warningSigns: "No", cardiovascularHistory: "No" } },
      }),
    });
    if (!prediction.ok) throw new Error(`RSF inference failed: ${prediction.status} ${await prediction.text()}`);
    const output = await prediction.json();
    const history = await fetch("/api/research/predictions?patient_id=1", { headers });
    if (!history.ok) throw new Error(`History fetch failed: ${history.status}`);
    const detail = await fetch(`/api/research/predictions/${output.prediction_id}?patient_id=1`, { headers });
    if (!detail.ok) throw new Error(`Prediction detail retrieval failed: ${detail.status}`);
    const wrongPatient = await fetch(`/api/research/predictions/${output.prediction_id}?patient_id=2`, { headers });
    return { output, history: await history.json(), detail: await detail.json(), wrongPatientStatus: wrongPatient.status, assessment, assessmentRows };
  });
  expect(result.output.research_only).toBe(true);
  expect(result.output.clinical_deployment_authorized).toBe(false);
  expect(result.output.cif.times.length).toBeGreaterThan(100);
  expect(result.output.cif.times.at(-1)).toBe(3652.5);
  expect(result.history[0].prediction_id).toBe(result.output.prediction_id);
  expect(result.history[0].cif).toEqual(result.output.cif);
  expect(result.detail.patient_id).toBe(1);
  expect(result.detail.prediction_id).toBe(result.output.prediction_id);
  expect(result.detail.predictors).toEqual(result.output.predictors);
  expect(result.wrongPatientStatus).toBe(404);
  expect(result.assessment.research_only).toBe(false);
  expect(result.assessment.clinical_deployment_authorized).toBe(false);
  expect(result.assessmentRows.some((item: { id: number }) => item.id === result.assessment.id)).toBe(true);
});
