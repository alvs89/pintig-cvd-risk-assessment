import { test, expect } from "@playwright/test";
import { completePreAssessment } from "./preAssessmentHelpers";

async function signIn(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.locator("#email").fill("worker@pintig.demo");
  await page.locator("#password").fill("Worker123!");
  const apiReady = page.waitForResponse((response) => response.url().includes("/api/assessments") && response.status() === 200);
  await page.getByRole("button", { name: "Sign in →", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Healthcare Dashboard" })).toBeVisible();
  await apiReady;
  await expect(page.locator(".database-mode")).toContainText("PostgreSQL");
}

test("login fails closed instead of using frontend-only storage when API is unavailable", async ({ page }) => {
  await page.route("**/api/auth/login", route => route.abort());
  await page.goto("/");
  await page.locator("#email").fill("worker@pintig.demo");
  await page.locator("#password").fill("Worker123!");
  await page.getByRole("button", { name: "Sign in →", exact: true }).click();
  await expect(page.getByText(/Sign-in unavailable:/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Healthcare Dashboard" })).toHaveCount(0);
});

test("patient registration survives login and UI eligibility screening is persisted", async ({ page }) => {
  await signIn(page);
  await page.locator('.sidebar [data-act="nav:Patient Management"]').click();
  await page.getByRole("button", { name: "+ Register Patient", exact: true }).click();
  await page.locator("#first").fill("Fictional");
  await page.locator("#last").fill("Persistent");
  await page.locator("#dob").fill("1980-01-01");
  await page.locator("#sex").selectOption("Female");
  await page.locator("#locality").fill("Fictional locality");
  const createdResponse = page.waitForResponse(response => response.url().endsWith("/api/patients") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Register patient", exact: true }).click();
  const created = await createdResponse;
  expect(created.status(), await created.text()).toBe(201);
  const createdPatient = await created.json();
  const recordNumber: string = createdPatient.record_number;
  await expect(page.getByRole("heading", { name: `Patient ${recordNumber}`, exact: true })).toBeVisible({ timeout: 15000 });
  await page.getByRole("button", { name: "Sign out", exact: true }).click();

  await signIn(page);
  await page.locator('.sidebar [data-act="nav:Patient Management"]').click();
  await page.locator("#patientQuery").fill(recordNumber);
  await expect(page.locator("#patientLiveResults tbody tr")).toHaveCount(1);
  await page.locator('.sidebar [data-act="nav:New Risk Assessment"]').click();
  await page.locator("#pid").selectOption("1");
  await completePreAssessment(page);
  const screeningHistory = await page.evaluate(async () => {
    const login = await fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: "worker@pintig.demo", password: "Worker123!" }) });
    const { access_token } = await login.json();
    const response = await fetch("/api/screenings?patient_id=1", { headers: { Authorization: `Bearer ${access_token}` } });
    return response.json();
  });
  expect(screeningHistory.length).toBeGreaterThan(0);
  expect(screeningHistory[0].eligible).toBe(true);
});
