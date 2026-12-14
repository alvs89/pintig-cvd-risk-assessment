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
