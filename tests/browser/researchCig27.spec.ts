import { test, expect } from "@playwright/test";
import { existsSync, readFileSync } from "node:fs";

function stagingPassword() {
  const configured = process.env.PINTIG_DEMO_WORKER_PASSWORD;
  if (configured) return configured;
  if (!existsSync(".env.render.staging")) return undefined;
  const entry = readFileSync(".env.render.staging", "utf8").split(/\r?\n/).find((line) => line.startsWith("PINTIG_DEMO_WORKER_PASSWORD="));
  return entry?.slice("PINTIG_DEMO_WORKER_PASSWORD=".length).trim().replace(/^(['"])(.*)\1$/, "$2");
}

for (const width of [1440, 820, 390])
  test(`saved CIF remains available with the 27-predictor gate closed at ${width}px`, async ({ page }) => {
    const password = stagingPassword();
    test.skip(!password, "Provide the ignored staging environment file or worker password variable for this authenticated test.");
    await page.setViewportSize({ width, height: 1000 });
    let researchRequests = 0;
    await page.route("**/research-cig-27", (route) => { researchRequests++; return route.abort(); });
    await page.goto("/");
    await page.locator("#email").fill("worker@pintig.demo");
    await page.locator("#password").fill(password!);
    await page.locator("#loginForm button[type='submit']").click();
    await expect(page.getByRole("heading", { name: "Healthcare Dashboard" })).toBeVisible({ timeout: 60_000 });
    await page.locator('[data-act="nav:New Risk Assessment"]').first().click();
    await page.locator("#pid").selectOption("1");
    await page.getByTestId("load-saved-responses").click();
    await expect(page.getByText(/saved questionnaire and eligibility responses loaded/i)).toBeVisible();
    await page.getByLabel("Go to section", { exact: true }).selectOption({ label: "Review and save" });
    await page.getByRole("button", { name: "Calculate Risk", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Assessment Result", exact: true })).toBeVisible();

    const result = page.getByTestId("preliminary-rsf-panel");
    await expect(result).toBeVisible();
    const compatibilitySection = result.locator(".research-cig-compatibility-section");
    await compatibilitySection.locator("summary").filter({ hasText: "Questionnaire compatibility" }).click();
    await expect(result.getByTestId("research-cig-compatibility")).toContainText("27-predictor research workflow");
    const details = result.getByTestId("research-cig-compatibility").locator("details");
    await details.locator("summary").click();
    await expect(details.locator("ul li").first()).toBeVisible();
    await expect(result.locator(".research-cig-placeholder")).toHaveCount(0);
    await expect(result.getByTestId("preliminary-rsf-cif-curve")).toBeVisible();
    await expect(result.getByTestId("research-cif-risk-10-year")).toBeVisible();
    await expect(result.locator(".research-cig-risk-primary")).toContainText("Previously saved result");
    await expect(page.locator(".research-cig")).toHaveCount(1);
    await expect(result).toContainText("New predictions are unavailable in this hosted environment");
    expect(researchRequests).toBe(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  });
