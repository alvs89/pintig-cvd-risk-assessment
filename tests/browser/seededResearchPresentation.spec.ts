import { test, expect } from "@playwright/test";
import { existsSync, readFileSync } from "node:fs";

function privateEnvValue(name: string) {
  const configured = process.env[name];
  if (configured) return configured;
  const path = ".env.render.staging";
  if (!existsSync(path)) return undefined;
  const entry = readFileSync(path, "utf8").split(/\r?\n/).find((line) => line.startsWith(`${name}=`));
  const value = entry?.slice(name.length + 1).trim();
  return value?.replace(/^(['"])(.*)\1$/, "$2");
}

test("saved fictional RSF records populate a separate dashboard and patient profile", async ({
  page,
}) => {
  const email = "admin@pintig.demo";
  const password = privateEnvValue("PINTIG_DEMO_ADMIN_PASSWORD");
  test.skip(!password, "Provide the ignored staging env file or private administrator password variable to run this authenticated database test.");
  test.setTimeout(180_000);
  await page.goto("/");
  await page.locator("#email").fill(email!);
  await page.locator("#password").fill(password!);
  await page.getByRole("button", { name: /Sign in/ }).click();
  await expect(
    page.getByRole("heading", { name: "Administrator Dashboard" }),
  ).toBeVisible({ timeout: 60_000 });
  await expect(page.locator(".database-mode")).toContainText("PostgreSQL");

  const distribution = page.getByTestId("research-risk-distribution");
  await expect(distribution).toContainText("5 predictions", { timeout: 15000 });
  for (const category of ["Very Low", "Low", "Moderate", "High", "Very High"]) {
    await expect(
      distribution
        .locator(".distribution-label")
        .getByText(category, { exact: true }),
    ).toBeVisible();
  }
  await expect(distribution).toContainText(/not validated for the Filipino population or intended for clinical decisions/i);
  const firstPatient = distribution
    .locator(".distribution-record-list button[data-act^='openPatient:']")
    .first();
  const recordNumber = (await firstPatient.textContent())?.trim();
  await firstPatient.click();
  await expect(
    page.getByRole("heading", { name: `Patient ${recordNumber}` }),
  ).toBeVisible();
  await expect(page.getByText("Fictional demonstration record.")).toBeVisible();
  const history = page.getByTestId("research-prediction-history");
  await expect(
    history
      .getByText(/10-year recorded-CVD proxy probability|% at 10 years/)
      .first(),
  ).toBeVisible();
  await expect(history.locator(".research-cif-curve")).toBeVisible();
  await expect(page.locator("details.intake27-section")).toHaveCount(1);
  await expect(page.locator("details.intake27-section").first()).toContainText(
    "Fictional demonstration responses",
  );
  await page.getByRole("button", { name: "New risk assessment", exact: true }).click();
  const loadResponses = page.getByTestId("load-saved-responses");
  await expect(loadResponses).toBeEnabled();
  const loadRow = page.locator(".saved-response-actions");
  const eligibilityHeading = page.getByRole("heading", { name: "Eligibility and Safety Check" });
  const [loadButtonBox, eligibilityHeadingBox] = await Promise.all([
    loadResponses.boundingBox(),
    eligibilityHeading.boundingBox(),
  ]);
  expect(loadButtonBox).not.toBeNull();
  expect(eligibilityHeadingBox).not.toBeNull();
  expect(eligibilityHeadingBox!.y).toBeGreaterThanOrEqual(loadButtonBox!.y + loadButtonBox!.height + 18);
  await loadResponses.click();
  await page.locator("#assessment-section-shortcut").selectOption({ label: "Measurements" });
  const systolic = page.getByRole("textbox", { name: /Systolic #1 \(mmHg\)/ });
  await expect(systolic).toHaveValue(/\d+/);
  await expect(page.getByText(/saved questionnaire and eligibility responses loaded/i)).toBeVisible();
  await systolic.fill("125");
  await expect(page.getByTestId("load-saved-responses")).toBeVisible();
  await expect(page.getByTestId("preliminary-rsf-panel")).toHaveCount(0);

  await page.locator("#assessment-section-shortcut").selectOption({ label: "Review and save" });
  let newInferenceRequests = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/api/research/predictions") && request.method() === "POST") newInferenceRequests++;
  });
  const savedPredictionsResponse = page.waitForResponse((response) =>
    response.request().method() === "GET" && /\/api\/research\/predictions\?patient_id=/.test(response.url()),
  );
  await page.getByRole("button", { name: "Calculate Risk", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Assessment Result", exact: true })).toBeVisible();
  const savedPredictions = await savedPredictionsResponse;
  expect(savedPredictions.status()).toBe(200);
  const rows = await savedPredictions.json() as Array<Record<string, any>>;
  const researchPanel = page.getByTestId("preliminary-rsf-panel");
  await expect(researchPanel.getByTestId("preliminary-rsf-cif-curve")).toBeVisible();
  const selectedPredictionId = Number(await researchPanel.locator("#research-cif-history").inputValue());
  const selectedPrediction = rows.find((row) => row.prediction_id === selectedPredictionId);
  expect(selectedPrediction).toBeDefined();
  const riskAtYear = (year: number) => {
    let risk = 0;
    selectedPrediction!.cif.times.forEach((time: number, index: number) => {
      if (time / 365.25 <= year + 1e-10) risk = selectedPrediction!.cif.probabilities[index];
    });
    return `${(risk * 100).toFixed(2)}%`;
  };
  await expect(researchPanel.getByTestId("research-cif-risk-5-year")).toHaveText(riskAtYear(5));
  await expect(researchPanel.getByTestId("research-cif-risk-10-year")).toHaveText(riskAtYear(10));
  await expect(researchPanel.locator(".risk-category")).toHaveText(selectedPrediction!.risk_band);
  await expect(researchPanel.locator(".research-cig-risk-primary")).toContainText(`Previously saved result #${selectedPredictionId}`);
  const axisMax = Math.min(1, Math.max(0.05, Math.ceil((selectedPrediction!.risk10 / 0.05) * 1.15) * 0.05));
  const chartX = (year: number) => 34 + (year / 10) * 572;
  const chartY = (risk: number) => 190 - Math.max(0, Math.min(1, risk / axisMax)) * 164;
  let expectedCurve = `M ${chartX(0)} ${chartY(0)}`;
  selectedPrediction!.cif.times.forEach((time: number, index: number) => {
    expectedCurve += ` H ${chartX(time / 365.25)} V ${chartY(selectedPrediction!.cif.probabilities[index])}`;
  });
  await expect(researchPanel.getByTestId("preliminary-rsf-cif-curve")).toHaveAttribute("d", expectedCurve);
  const yearSlider = researchPanel.getByRole("slider", { name: "Select a year on the cumulative incidence curve" });
  await yearSlider.press("Home");
  await expect(researchPanel.locator("#saved-cif-inspection")).toContainText(riskAtYear(0));
  await yearSlider.press("End");
  await expect(researchPanel.locator("#saved-cif-inspection")).toContainText(riskAtYear(10));
  const predictors = researchPanel.locator(".research-cig-predictors");
  await predictors.locator("summary").click();
  const predictorGrid = predictors.getByTestId("research-cif-predictor-grid");
  await expect(predictorGrid.locator("div")).toHaveCount(7);
  await expect(predictorGrid).toContainText(selectedPrediction!.predictors.age_years + " years");
  await expect(predictorGrid).toContainText(selectedPrediction!.predictors.sbp_mmhg + " mmHg");
  await expect(predictorGrid).toContainText(selectedPrediction!.predictors.dbp_mmhg + " mmHg");
  await expect(predictorGrid).toContainText(selectedPrediction!.predictors.bmi_kg_m2 + " kg/m²");
  await expect(predictorGrid).toContainText(selectedPrediction!.predictors.sex_male === 1 ? "Male" : "Female");
  await expect(predictorGrid).toContainText(selectedPrediction!.predictors.current_smoker === 1 ? "Yes" : "No");
  await expect(predictorGrid).toContainText(selectedPrediction!.predictors.bp_medication === 1 ? "Yes" : "No");
  await researchPanel.locator(".research-cig-secondary").filter({ hasText: "Annual cumulative incidence" }).locator("summary").click();
  await expect(researchPanel.locator(".research-cig-secondary table tbody tr")).toHaveCount(10);
  await researchPanel.locator(".research-cig-secondary").filter({ hasText: "Model information and methodology" }).locator("summary").click();
  await expect(researchPanel.locator(".research-cig-provenance")).toContainText(selectedPrediction!.modelVersion);
  expect(newInferenceRequests).toBe(0);
  await page.getByRole("button", { name: /Reports/ }).click();
  await page.locator("#reportType").selectOption({ label: "Saved RSF Predictions" });
  const report = page.getByTestId("research-prediction-history");
  await expect(report.locator(".research-prediction-history-row")).toHaveCount(25, { timeout: 30_000 });
  await expect(report.locator(".research-cif-curve")).toHaveCount(25);
});
