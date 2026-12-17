import { test, expect } from "@playwright/test";

for (const [role, email, password, heading] of [
  ["admin", "admin@pintig.demo", "Admin123!", "Administrator Dashboard"],
  ["worker", "worker@pintig.demo", "Worker123!", "Healthcare Dashboard"],
]) {
  test(`${role} access is selected by account credentials`, async ({ page }) => {
    await page.goto("/");
    await expect(page.locator('[data-act="adminDemo"]')).toHaveCount(0);
    await expect(page.locator('[data-act="workerDemo"]')).toHaveCount(0);
    await page.locator("#email").fill(email);
    await page.locator("#password").fill(password);
    await page.getByRole("button", { name: "Sign in →", exact: true }).click();
    await expect(page.getByRole("heading", { name: heading })).toBeVisible();
  });
}

test("hosted credentials are authenticated by the backend instead of local demo passwords", async ({ page }) => {
  await page.route("**/api/auth/login", async (route) => {
    const request = route.request().postDataJSON();
    expect(request.password).toBe("RenderGenerated-Password-Not-In-Frontend");
    await route.fulfill({
      json: {
        access_token: "backend-issued-token",
        user: { id: 1, email: "admin@pintig.demo", display_name: "System Administrator", role: "admin" },
      },
    });
  });
  await page.route("**/api/health", (route) => route.fulfill({
    json: { database_connected: true, database_mode: "PostgreSQL" },
  }));
  await page.route("**/api/patients", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/assessments", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/intakes", (route) => route.fulfill({ json: [] }));

  await page.goto("/");
  await page.locator("#email").fill("admin@pintig.demo");
  await page.locator("#password").fill("RenderGenerated-Password-Not-In-Frontend");
  await page.getByRole("button", { name: "Sign in →", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Administrator Dashboard" })).toBeVisible();
});

test("forgot-password guidance explains the safe recovery route", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await expect(
    page.getByRole("heading", { name: "Having trouble signing in?" }),
  ).toBeVisible();
  await expect(page.locator(".password-help")).toContainText(
    "contact your system administrator to reset your account password",
  );
  await expect(page.locator(".password-help")).toContainText(
    "Never send your password by email or message.",
  );
  await page.getByRole("button", { name: "Back to sign in" }).click();
  await expect(page.locator("#loginForm")).toBeVisible();
});
