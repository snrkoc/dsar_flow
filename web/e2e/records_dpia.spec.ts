import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "correct horse battery";

async function signIn(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel(/E-mail/).fill(email);
  await page.getByLabel(/Password|Mot de passe/).fill(PASSWORD);
  await page.getByRole("button", { name: /Sign in|Se connecter/ }).click();
  await expect(page).toHaveURL(/\/home$/);
}

test("dpia: check an activity, start the DPIA, rate a risk", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
  await signIn(page, "ada@example.test");
  await page.goto("/dpia");
  const line = page.getByTestId("dpia-line").filter({ hasText: "Social support" });
  await expect(line).toContainText("Not checked yet");
  await page.screenshot({ path: "test-results/dpia_overview_en.png", fullPage: true });

  await line.getByRole("button", { name: "Check now" }).click();
  await expect(page).toHaveURL(/tab=check&activities=/);
  const sensitive = page.getByTestId("question-sens_large");
  await expect(sensitive).toContainText("Suggested from");
  await sensitive.getByRole("radio", { name: "Yes", exact: true }).check();
  await expect(page.getByTestId("dpia-result")).toContainText("Required");
  await page.screenshot({ path: "test-results/dpia_check_en.png", fullPage: true });
  await page.getByRole("button", { name: /Confirm as/ }).click();

  const assessment = page.getByTestId("dpia-assessment");
  await expect(assessment.getByRole("status")).toHaveText(/The DPIA is started/);
  await expect(assessment).toContainText("DPIA-001");
  await expect(page.getByTestId("dpia-advice")).toContainText("Not assessed yet");
  const risk = page.getByTestId("dpia-risk").first();
  await risk.getByRole("button", { name: "Rate" }).click();
  const editor = page.getByTestId("risk-editor");
  await editor.getByLabel("Likelihood", { exact: true }).click();
  await page.getByRole("option", { name: "Likely", exact: true }).click();
  await editor.getByLabel("Severity for the people concerned").click();
  await page.getByRole("option", { name: "Serious", exact: true }).click();
  await editor.getByRole("button", { name: "Save" }).click();
  await expect(assessment.getByRole("status")).toHaveText("Risk saved.");
  await expect(page.getByTestId("dpia-risk").first()).toContainText("High");
  await expect(page.getByTestId("heatmap-before").locator("circle")).toHaveCount(1);
  await page.screenshot({ path: "test-results/dpia_assessment_en.png", fullPage: true });

  await page.getByRole("button", { name: "Back to the list" }).click();
  await expect(page.getByTestId("dpia-row")).toContainText("Draft");
  await page.getByRole("tab", { name: "Overview" }).click();
  await expect(page.getByTestId("dpia-line").filter({ hasText: "Social support" })).toContainText(
    "DPIA in progress",
  );
  expect(problems).toEqual([]);
});

test("dpia: a viewer reads but cannot check or change", async ({ page }) => {
  await signIn(page, "vic@example.test");
  await page.goto("/dpia?tab=assess");
  await page.getByTestId("dpia-row").first().click();
  await expect(page.getByTestId("dpia-assessment")).toContainText("DPIA-001");
  await expect(page.getByRole("button", { name: "Rate" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Approve as/ })).toHaveCount(0);
  await page.goto("/dpia?tab=check");
  await expect(page.getByRole("button", { name: "Add as draft RoPA activity" })).toHaveCount(0);
});
