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
  await page.getByRole("button", { name: /Reports/ }).click();
  await page.locator("#reportType").selectOption({ label: "Saved RSF Predictions" });
  const report = page.getByTestId("research-prediction-history");
  await expect(report.locator(".research-prediction-history-row")).toHaveCount(25, { timeout: 30_000 });
  await expect(report.locator(".research-cif-curve")).toHaveCount(25);
});
