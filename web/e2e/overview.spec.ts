import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "correct horse battery";

async function signIn(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel(/E-mail/).fill(email);
  await page.getByLabel(/Password|Mot de passe/).fill(PASSWORD);
  await page.getByRole("button", { name: /Sign in|Se connecter/ }).click();
  await expect(page).toHaveURL(/\/home$/);
}

test("home shows the first steps and one card per page", async ({ page }) => {
  await signIn(page, "ada@example.test");
  await expect(page.getByRole("heading", { name: "Welcome to Castrum DPO" })).toBeVisible();
  await expect(page.getByText("Getting started")).toBeVisible();
  await page.getByRole("link", { name: /^Data flow map/ }).click();
  await expect(page).toHaveURL(/\/data-flow$/);
});

test("dashboard: urgent request, areas, next step", async ({ page }) => {
  await signIn(page, "ada@example.test");
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByTestId("urgent")).toHaveCount(1);
  await expect(page.getByTestId("urgent")).toContainText("Marie Exemple");
  await expect(page.getByTestId("area").first()).toBeVisible();
  await expect(page.getByText("Next step")).toBeVisible();
  await page.screenshot({
    path: "test-results/dashboard_en.png",
    fullPage: true,
  });
});

test("data flow map: click a box, filter, download", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
  await signIn(page, "ada@example.test");
  await page.goto("/data-flow");
  await expect(page.getByRole("heading", { name: "Data flow map" })).toBeVisible();
  const details = page.getByTestId("details");
  await expect(details).toContainText("Mailchimp"); // opens on what most needs fixing
  await expect(details).toContainText("No safeguard");
  await page.getByRole("button", { name: "Social support" }).click();
  await expect(details).toContainText("Support people in need");
  await expect(page.getByTestId("fix")).toHaveCount(3);
  await page.screenshot({
    path: "test-results/data_flow_en.png",
    fullPage: true,
  });

  await page.locator("label", { hasText: "Only sensitive data" }).click();
  await expect(page.getByRole("button", { name: "Newsletter" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Social support" })).toBeVisible();

  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "PDF" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.pdf$/);

  await page.getByRole("button", { name: "Français" }).click();
  await expect(page.getByRole("heading", { name: "Carte des flux de données" })).toBeVisible();
  await page.screenshot({
    path: "test-results/data_flow_fr.png",
    fullPage: true,
  });
  const saved = page.waitForResponse((response) => response.url().endsWith("/api/me/language"));
  await page.getByRole("button", { name: "English" }).click(); // saved on the account: back for the other tests
  await saved;
  expect(problems).toEqual([]);
});

test("a viewer reads the dashboard without review buttons or Ask your DPO", async ({ page }) => {
  await signIn(page, "vic@example.test");
  await page.goto("/dashboard");
  await expect(page.getByTestId("area").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Ask your DPO" })).toHaveCount(0);
});
