import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "correct horse battery";

async function signIn(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel(/E-mail/).fill(email);
  await page.getByLabel(/Password|Mot de passe/).fill(PASSWORD);
  await page.getByRole("button", { name: /Sign in|Se connecter/ }).click();
  await expect(page).toHaveURL(/\/home$/);
}

test("processors: rules, a name from the RoPA, an entry saved", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
  await signIn(page, "ada@example.test");
  await page.goto("/processors");
  await expect(page.getByTestId("processor-row")).toHaveCount(1);
  await expect(page.getByTestId("processor-row")).toContainText("Action needed");
  await expect(page.getByTestId("ropa-suggestion")).toContainText("Bexio");
  await page.screenshot({ path: "test-results/processors_list_en.png", fullPage: true });

  await page.getByTestId("ropa-suggestion").getByRole("button", { name: "Add" }).click();
  const editor = page.getByTestId("processor-editor");
  await expect(editor.getByRole("status")).toHaveText("Bexio added. Complete its entry below.");
  await editor.getByLabel("Country where the data is stored").fill("Switzerland");
  await editor.getByLabel("Data processing agreement").click();
  await page.getByRole("option", { name: "Signed" }).click();
  await editor.getByRole("button", { name: "Save data processor" }).click();
  await expect(editor.getByRole("status")).toHaveText(/DP-002 saved\./);
  await expect(editor.getByTestId("findings")).not.toContainText("No data processing agreement yet");
  await page.screenshot({ path: "test-results/processors_entry_en.png", fullPage: true });

  await page.getByRole("tab", { name: "Disclosures abroad" }).click();
  await expect(page.getByTestId("disclosure").filter({ hasText: "India" })).toContainText("Action needed");
  await page.getByRole("tab", { name: "Questions and answers" }).click();
  await page.getByRole("button", { name: /Who is a data processor\?/ }).click();
  await expect(page.getByText(/handles personal data/).first()).toBeVisible();
  expect(problems).toEqual([]);
});

test("processors: a link from the data flow map opens the entry; a viewer cannot delete", async ({ page }) => {
  await signIn(page, "vic@example.test");
  await page.goto("/data-flow");
  await page.getByRole("link", { name: "Open in Processors and transfers" }).first().click();
  await expect(page.getByTestId("processor-editor")).toContainText("Mailchimp");
  await expect(page.getByRole("button", { name: "Delete" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Save data processor" })).toHaveCount(0);
});
