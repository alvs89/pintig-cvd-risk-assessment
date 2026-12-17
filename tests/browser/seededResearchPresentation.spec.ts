import { test, expect } from "@playwright/test";

test("saved fictional RSF records populate a separate dashboard and patient profile", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator("#email").fill("worker@pintig.demo");
  await page.locator("#password").fill("Worker123!");
  await page.getByRole("button", { name: "Sign in →", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Healthcare Dashboard" }),
  ).toBeVisible();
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
  await expect(distribution).toContainText(
    "not intended for clinical decision-making",
  );
  const firstPatient = distribution
    .locator("tbody button[data-act^='openPatient:']")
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
});
