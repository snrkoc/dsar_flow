import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "correct horse battery";

async function signIn(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel(/E-mail/).fill(email);
  await page.getByLabel(/Password|Mot de passe/).fill(PASSWORD);
  await page.getByRole("button", { name: /Sign in|Se connecter/ }).click();
}

test("sign in, open a section, switch to French, sign out", async ({ page }) => {
  const problems: string[] = []; // script errors and blocked content (CSP) show up here
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
  page.on("pageerror", (error) => problems.push(error.message));
  const foreign: string[] = []; // nothing may load from another host (data stays in CH)
  page.on("request", (request) => !request.url().startsWith("http://127.0.0.1") && foreign.push(request.url()));
  await signIn(page, "ada@example.test");
  await expect(page).toHaveURL(/\/dashboard$/);
  const nav = page.getByRole("navigation", { name: "Main menu" });
  for (const section of ["Overview", "Records", "Documents", "Requests and incidents", "Security"]) {
    await expect(nav.getByText(section, { exact: true })).toBeVisible();
  }
  await nav.getByText("Records", { exact: true }).click();
  await page.getByRole("menuitem", { name: "Processors and transfers" }).click();
  await expect(page).toHaveURL(/\/processors$/);
  await expect(page.getByRole("heading", { name: "Processors and transfers" })).toBeVisible();
  await expect(page.getByText("This page is moving to the new app")).toBeVisible();

  await page.reload(); // the session survives a reload (cookie)
  await expect(page.getByRole("heading", { name: "Processors and transfers" })).toBeVisible();

  await page.getByRole("button", { name: "Français" }).click();
  await expect(page.getByRole("navigation", { name: "Menu principal" }).getByText("Vue d'ensemble")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Sous-traitants et communication à l'étranger" })).toBeVisible();

  await page.getByTestId("user-menu").click();
  await page.getByRole("menuitem", { name: "Se déconnecter" }).click();
  await expect(page.getByRole("heading", { name: "Se connecter à Castrum DPO" })).toBeVisible();
  expect(problems).toEqual([]);
  expect(foreign).toEqual([]);
});

test("wrong password: one message, in the chosen language", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Français" }).click();
  await page.getByLabel(/E-mail/).fill("ada@example.test");
  await page.getByLabel(/Mot de passe/).fill("not the password");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByRole("alert")).toHaveText("E-mail ou mot de passe incorrect");
});

test("a viewer sees only the pages of the viewer role", async ({ page }) => {
  await signIn(page, "vic@example.test");
  await expect(page).toHaveURL(/\/dashboard$/);
  await page.getByRole("navigation", { name: "Main menu" }).getByText("Overview", { exact: true }).click();
  await expect(page.getByRole("menuitem", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "Setup wizard" })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.goto("/wizard");
  await expect(page.getByRole("heading", { name: "Page not available" })).toBeVisible();
});

test("the organisation switcher lists the user's organisations", async ({ page }) => {
  await signIn(page, "ada@example.test");
  await page.getByTestId("org-switcher").click();
  await page.getByRole("menuitem", { name: "Second Club" }).click();
  await expect(page.getByTestId("org-switcher")).toContainText("Second Club");
});

test("the platform admin must enter the 2FA code", async ({ page }) => {
  await signIn(page, "root@castrum.test");
  await expect(page.getByRole("heading", { name: "Two-step verification" })).toBeVisible();
});
