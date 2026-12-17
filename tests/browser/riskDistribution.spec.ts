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

for (const role of ["admin", "worker"] as const)
  test(`${role} dashboard keeps ordinary assessments separate from saved research and filters patient records`, async ({ page }) => {
    const password = privateEnvValue(role === "admin" ? "PINTIG_DEMO_ADMIN_PASSWORD" : "PINTIG_DEMO_WORKER_PASSWORD");
    test.skip(!password, "Provide the ignored staging environment file or a private role password variable to run this authenticated database test.");
    await page.goto("/");
    await page.locator("#email").fill(role === "admin" ? "admin@pintig.demo" : "worker@pintig.demo");
    await page.locator("#password").fill(password!);
    await page.locator("#loginForm button[type='submit']").click();
    await expect(page.getByRole("heading", { name: role === "admin" ? "Administrator Dashboard" : "Healthcare Dashboard" })).toBeVisible({ timeout: 60_000 });

    const panel = page.getByRole("region", { name: "Cardiovascular Risk Distribution" });
    await expect(panel).toBeVisible();
    await expect(page.locator(".risk-distribution")).toHaveCount(1);
    await expect(panel).toContainText("25 saved research predictions", { timeout: 30_000 });
    await expect(panel.getByRole("button", { name: "Assessment records (0)" })).toBeVisible();
    await panel.getByRole("button", { name: "Assessment records (0)" }).click();
    await expect(panel).toContainText("0 saved assessments");
    await expect(panel).toContainText("No saved assessments with verifiable risk categories are available.");

    await panel.getByRole("button", { name: "Saved research (25)" }).click();
    const research = page.getByTestId("research-risk-distribution");
    await expect(panel).toContainText("25 saved research predictions");
    for (const category of ["Very Low", "Low", "Moderate", "High", "Very High"]) {
      await expect(research.getByRole("button", { name: `${category} 5 predictions 20.0%`, exact: true })).toBeVisible();
    }
    await research.getByRole("button", { name: "High 5 predictions 20.0%", exact: true }).press("Enter");
    await expect(research.locator(".distribution-record-list button[data-act^='openPatient:']")).toHaveCount(5);
    const patient = research.locator(".distribution-record-list button[data-act^='openPatient:']").first();
    const patientCode = (await patient.textContent())?.trim();
    await patient.click();
    await expect(page.getByRole("heading", { name: new RegExp(`Patient ${patientCode}`) })).toBeVisible();
    if (role === "worker")
      for (const name of ["Reports", "User Accounts", "Audit Logs", "Maintenance"])
        await expect(page.locator(`.sidebar [data-act="nav:${name}"]`)).toHaveCount(0);
    for (const width of [1440, 820, 390, 320]) {
      await page.setViewportSize({ width, height: 900 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    }
  });
