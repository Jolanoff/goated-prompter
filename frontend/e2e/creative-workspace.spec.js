import { test, expect } from "@playwright/test";

test.beforeEach(async ({ request }) => {
  const path = "/api/workspace/settings/variations";
  const settings = await (await request.get(path)).json();
  expect((await request.put(path, { data: { revision: settings.revision, draft: {} } })).ok()).toBe(true);
  expect((await request.put("/api/settings", { data: { builder: {} } })).ok()).toBe(true);
});

test("Builder hands its prompt and target to Variations as the reference", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Describe your idea", { exact: true }).fill("A ceramic vase on a sunlit workbench.");
  await page.getByRole("button", { name: /^Generate prompt/ }).click();
  const generated = page.getByLabel("Generated prompt", { exact: true });
  await expect(generated).toHaveValue(/ceramic vase/);
  const prompt = await generated.inputValue();
  const target = await page.getByLabel("Target model", { exact: true }).inputValue();
  await page.getByRole("button", { name: "Make variations", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Prompt variations", exact: true })).toBeVisible();
  await expect(page.getByPlaceholder(/^Paste one genuinely good prompt/)).toHaveValue(prompt);
  await expect(page.getByLabel("Reference target", { exact: true })).toHaveValue(target);
});

test("Recreate keeps every detail by default, New shots keeps people, outfit and colours, and choices survive a reload", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("navigation", { name: "Workspace" }).getByRole("button", { name: "Variations", exact: true }).click();
  const fromPrompt = page.getByRole("group", { name: "Keep from prompt" });
  await expect(page.getByRole("radio", { name: /Recreate it/ })).toBeChecked();
  await expect(fromPrompt.locator("button[aria-pressed=true]")).toHaveCount(7);
  await page.getByRole("radio", { name: /New shots/ }).check();
  await expect(fromPrompt.locator("button[aria-pressed=true]")).toHaveCount(3);
  await fromPrompt.getByRole("button", { name: "Pose: changes" }).click();
  await expect(fromPrompt.getByRole("button", { name: "Pose: kept from the prompt" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Variations settings: Saved", { exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole("navigation", { name: "Workspace" }).getByRole("button", { name: "Variations", exact: true }).click();
  await expect(page.getByRole("radio", { name: /New shots/ })).toBeChecked();
  await expect(page.getByRole("group", { name: "Keep from prompt" }).getByRole("button", { name: "Pose: kept from the prompt" }))
    .toHaveAttribute("aria-pressed", "true");
});
