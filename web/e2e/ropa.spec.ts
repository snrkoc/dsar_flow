import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "correct horse battery";

async function signIn(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel(/E-mail/).fill(email);
  await page.getByLabel(/Password|Mot de passe/).fill(PASSWORD);
  await page.getByRole("button", { name: /Sign in|Se connecter/ }).click();
  await expect(page).toHaveURL(/\/home$/);
}

test("RoPA: open an entry, change it, add a new one", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
  await signIn(page, "ada@example.test");
  await page.goto("/ropa");
  await expect(page.getByRole("heading", { name: "Record of Processing Activities (RoPA)" })).toBeVisible();
  await expect(page.getByTestId("activity-row")).toHaveCount(2);
  await page.screenshot({ path: "test-results/ropa_list_en.png", fullPage: true });

  await page.getByTestId("activity-row").filter({ hasText: "Social support" }).click();
  const editor = page.getByTestId("activity-editor");
  await expect(editor.getByLabel("Main purpose (FADP art. 12 para. 2 let. b)")).toHaveValue("Support people in need");
  await expect(editor.getByText("Bexio", { exact: true })).toBeVisible(); // named, not in the processor list
  await editor.getByRole("button", { name: "+ Add a data category" }).click();
  await editor.getByLabel("Description 2").fill("Health situation");
  await editor.getByLabel("Main purpose (FADP art. 12 para. 2 let. b)").fill("Support people in need in Lausanne");
  await editor.getByRole("button", { name: "Save activity" }).click();
  await expect(editor.getByRole("status")).toHaveText("REF-002 saved.");
  await page.screenshot({ path: "test-results/ropa_entry_en.png", fullPage: true });

  await editor.getByRole("button", { name: "Back to the list" }).click();
  await page.getByRole("button", { name: "New activity" }).click();
  await page.getByLabel("Name of the activity").fill("Volunteer planning");
  await page.getByLabel("Main purpose (FADP art. 12 para. 2 let. b)").fill("Plan the volunteers' shifts");
  await page.getByRole("button", { name: "Save activity" }).click();
  await expect(page.getByRole("status")).toHaveText("Activity saved as REF-003.");
  await expect(page).toHaveURL(/record=\d+/);
  expect(problems).toEqual([]);
});

test("RoPA: the record check suggests, the person confirms", async ({ page }) => {
  await signIn(page, "ada@example.test");
  await page.goto("/ropa?tab=check");
  const result = page.getByTestId("check-result");
  await expect(result).toContainText("To review"); // "not sure" answers by default
  await page.getByLabel("Volunteers").fill("40");
  await page
    .getByRole("radiogroup", { name: /sensitive data on a large scale/ })
    .getByRole("radio", { name: "No", exact: true })
    .check();
  await page
    .getByRole("radiogroup", { name: /high-risk profiling/ })
    .getByRole("radio", { name: "No", exact: true })
    .check();
  await expect(result).toContainText("Exempt");
  await expect(page.getByText(/Total counted: 40 collaborators/)).toBeVisible();
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(result.getByRole("status")).toContainText("Check saved: exempt");
  await page.screenshot({ path: "test-results/ropa_check_en.png", fullPage: true });
  await page.getByRole("tab", { name: "Journal" }).click();
  await expect(page.getByText(/register check \d{4}: suggested exempt/)).toBeVisible();
});

test("RoPA: a viewer reads but cannot save", async ({ page }) => {
  await signIn(page, "vic@example.test");
  await page.goto("/ropa");
  await page.getByTestId("activity-row").first().click();
  await expect(page.getByTestId("activity-editor")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save activity" })).toHaveCount(0);
  await expect(page.getByLabel("Name of the activity")).toBeDisabled();
  await page.goto("/ropa?tab=organisation");
  await expect(page.getByText("Only an Org Admin can change these details.")).toBeVisible();
});
