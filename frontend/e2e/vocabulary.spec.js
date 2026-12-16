import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test.beforeEach(async ({ request }) => {
  const path = "/api/workspace/settings/dataset";
  const current = await (await request.get(path)).json();
  expect((await request.put(path, { data: { revision: current.revision, draft: {} } })).ok()).toBe(true);
});

// Every vocabulary request is answered here, so this test never reads or writes a pack file.
test("the Vocabulary tab edits one of the user's own packs and only shows a built-in one", async ({ page }) => {
  const file = { name: "Market day", category: "Spaces", words: ["market"], groups: [
    { group: "stalls", words: ["stall"], entries: ["fruit stall", { text: "long table", people: 3 }] },
    { group: "corners", words: ["corner"], entries: ["quiet corner"] }] };
  const own = { id: "data/Spaces/market", name: file.name, category: "Spaces", source: "imported", words: file.words,
    description: "", entries: ["fruit stall", "long table", "quiet corner"] };
  const builtIn = { id: "Spaces/Halls", name: "Halls", category: "Spaces", source: "built-in", description: "Large rooms.",
    entries: ["stone hall"] };
  const sent = [];
  await page.route("**/api/vocabulary/catalog", (route) => route.fulfill({ json: { ok: true, problems: [],
    categories: [{ id: "Spaces", name: "Spaces" }], packs: [builtIn, own] } }));
  await page.route("**/api/vocabulary/pack?*", (route) => route.fulfill({ json: { ok: true, pack: file } }));
  await page.route("**/api/vocabulary/save", (route) => {
    sent.push(route.request().postDataJSON());
    return route.fulfill({ json: { ok: true, pack: own } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Vocabulary", exact: true }).click();
  const list = page.getByRole("region", { name: "Packs", exact: true });
  const pack = page.getByRole("region", { name: "Pack", exact: true });
  await expect(list.getByRole("button").first()).toContainText("Market day");
  await expect(pack.getByRole("heading", { name: "Market day" })).toBeVisible();

  await pack.getByLabel("New entries").fill("quiet corner");
  await pack.getByLabel("New entries").press("Enter");
  await expect(pack.getByText("Already in corners.")).toBeVisible();
  await expect(pack.getByRole("button", { name: "Save pack" })).toBeDisabled();
  await pack.getByRole("button", { name: "Undo" }).click();
  await expect(pack.getByRole("status")).toHaveText("No unsaved changes");

  await pack.getByLabel("Add to: Tags for the whole pack").fill("Bazaar");
  await pack.getByLabel("Add to: Tags for the whole pack").press("Enter");
  await pack.getByLabel("Entry", { exact: true }).nth(1).fill("long wooden table");
  await expect(pack.getByRole("status")).toHaveText("2 unsaved changes");
  await list.getByRole("button", { name: /Halls/ }).click();
  await expect(pack).toContainText("you can read it but not change it");
  await expect(pack.getByRole("button", { name: "Save pack" })).toHaveCount(0);
  await expect(list.getByRole("button", { name: /Market day/ })).toContainText("Unsaved");
  await list.getByRole("button", { name: /Market day/ }).click();
  await pack.getByRole("button", { name: "Save pack" }).click();
  await expect(pack.getByRole("status")).toHaveText("Saved");
  expect(sent).toEqual([{ id: own.id, pack: { ...file, words: ["market", "bazaar"], groups: [
    { ...file.groups[0], entries: ["fruit stall", { text: "long wooden table", people: 3 }] }, file.groups[1]] } }]);
  const accessibility = await new AxeBuilder({ page }).include(".vocabulary-view").withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  expect(accessibility.violations).toEqual([]);
});

// One of the user's own packs, answered for every vocabulary request.
async function ownPack(page) {
  const file = { name: "Market day", category: "Spaces", words: ["market"], groups: [
    { group: "stalls", words: ["stall"], entries: ["fruit stall", { text: "long table", people: 3 }] },
    { group: "corners", words: ["corner"], entries: ["quiet corner"] }] };
  const own = { id: "data/Spaces/market", name: file.name, category: "Spaces", source: "imported", words: file.words,
    description: "", entries: ["fruit stall", "long table", "quiet corner"] };
  await page.route("**/api/vocabulary/catalog", (route) => route.fulfill({ json: { ok: true, problems: [],
    categories: [{ id: "Spaces", name: "Spaces" }], packs: [own] } }));
  await page.route("**/api/vocabulary/pack?*", (route) => route.fulfill({ json: { ok: true, pack: file } }));
}

test("an entry a search found stays in view while the searched word is edited out of it", async ({ page }) => {
  await ownPack(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Vocabulary", exact: true }).click();
  const pack = page.getByRole("region", { name: "Pack", exact: true });
  await pack.getByLabel("Find in this pack").fill("stall");
  const entries = pack.getByLabel("Entry", { exact: true });
  await expect(entries).toHaveCount(1);
  await entries.first().fill("fruit cart");
  await expect(entries).toHaveCount(1);
  await expect(entries.first()).toHaveValue("fruit cart");
  await pack.getByLabel("Find in this pack").fill("stalls");
  await expect(pack.getByText("Nothing in this pack has that word.")).toBeVisible();
});

test("a scene's edit button opens its vocabulary entry in the pack that holds it", async ({ page }) => {
  await ownPack(page);
  const scene = { slot: 1, position: {}, actions: "Two people set out the goods.", entry: "Long  Table", subjects: {},
    space: "a market square", camera: "wide shot", frame: {}, extras: "" };
  const jobs = {
    understand: { id: "understand-1", status: "succeeded", result: { brief: { input: { request: "a market" }, settings: {} },
      confirmation_token: "synthetic" } },
    run: { id: "run-1", status: "succeeded", result: { kind: "dataset_v2_scenes", requested: 1, written: 1, complete: true,
      scenes: [scene], prompts: [] } },
  };
  await page.route("**/api/workspace/dataset/understand", (route) => route.fulfill({ json: jobs.understand }));
  await page.route("**/api/workspace/dataset/v2/confirm", (route) => route.fulfill({ json: jobs.run }));
  await page.route("**/api/jobs/*", (route) => route.fulfill({
    json: route.request().url().endsWith(jobs.run.id) ? jobs.run : jobs.understand }));
  await page.goto("/");
  await page.getByRole("button", { name: "Dataset", exact: true }).click();
  await page.getByLabel("Request", { exact: true }).fill("a market");
  await page.getByRole("button", { name: /^Generate \d+ \w+$/ }).click();
  const scenes = page.getByRole("region", { name: "Scenes", exact: true });
  await scenes.getByRole("button", { name: "Edit this entry in Vocabulary" }).click();

  const pack = page.getByRole("region", { name: "Pack", exact: true });
  await expect(pack.getByRole("heading", { name: "Market day" })).toBeVisible();
  const entry = pack.getByLabel("Entry", { exact: true }).nth(1);
  await expect(entry).toHaveValue("long table");
  await expect(entry).toBeFocused();
  await expect(pack.locator(".pack-entry[data-located]")).toHaveCount(1);
});

test("the Vocabulary Library searches, previews, and applies or discards a selection", async ({ page, request }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dataset", exact: true }).click();
  await page.getByRole("button", { name: "Vocabulary Library" }).click();
  const library = page.getByRole("dialog", { name: "Vocabulary Library" });
  await expect(library).toBeVisible();
  await library.getByLabel("Search vocabulary").fill("floating castle");
  await expect(library.getByRole("checkbox").first()).toHaveAccessibleName("Select Fantasy (Spaces)");
  await library.getByRole("button", { name: "Preview Fantasy (Spaces)" }).click();
  await expect(library.getByRole("region", { name: "Pack Preview" })).toContainText("floating castle");
  await expect(library.getByRole("checkbox", { name: "Select Fantasy (Spaces)" })).not.toBeChecked();
  await library.getByRole("checkbox", { name: "Select Fantasy (Spaces)" }).check();
  await library.getByLabel("Search vocabulary").fill("");
  await library.getByRole("button", { name: "Lighting", exact: true }).click();
  await library.getByRole("checkbox", { name: "Select Cinematic (Lighting)" }).check();
  await library.getByRole("button", { name: "All", exact: true }).click();
  await expect(library.getByRole("checkbox", { name: "Select Fantasy (Spaces)" })).toBeChecked();
  await expect(library.getByRole("heading", { name: "Selected Packs (2)" })).toBeVisible();
  await expect(library.getByRole("button", { name: "Remove Fantasy (Spaces)" })).toBeVisible();
  await library.getByRole("button", { name: "Apply (2)", exact: true }).click();
  await expect(library).not.toBeVisible();
  const selection = page.getByRole("region", { name: "Vocabulary", exact: true }).locator(".pack-picker-help")
    .filter({ hasText: "Picked in the library" });
  await expect(selection).toHaveText("Picked in the library: Fantasy, Cinematic");

  await page.getByRole("button", { name: "Vocabulary Library" }).click();
  await library.getByRole("checkbox", { name: "Select Fantasy (Spaces)" }).uncheck();
  await library.getByRole("button", { name: "Cancel" }).click();
  await expect(library).not.toBeVisible();
  await expect(selection).toHaveText("Picked in the library: Fantasy, Cinematic");
  await expect.poll(async () => {
    const record = await (await request.get("/api/workspace/settings/dataset")).json();
    return record.draft.vocabulary_packs;
  }).toEqual(["Spaces/Fantasy", "Lighting/Cinematic"]);
});

test("the library sorts, expands entries, browses linked packs and clears staged selections", async ({ page, request }) => {
  const { packs } = await (await request.get("/api/vocabulary/catalog")).json();
  const names = (shown) => shown.map((pack) => pack.name).sort((a, b) => a.localeCompare(b));
  await page.route("**/api/vocabulary/catalog", async (route) => {
    const response = await route.fetch();
    const catalog = await response.json();
    catalog.packs.find((pack) => pack.id === "Spaces/Fantasy").links = [
      { slot: "Historical", packs: ["Spaces/Historical"] },
      { slot: "Cinematic", packs: ["Lighting/Cinematic"] },
    ];
    await route.fulfill({ response, json: catalog });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Dataset", exact: true }).click();
  await page.getByRole("button", { name: "Vocabulary Library" }).click();
  const library = page.getByRole("dialog", { name: "Vocabulary Library" });
  await library.getByRole("button", { name: "Spaces", exact: true }).click();
  await library.getByLabel("Sort vocabulary packs").selectOption("name");
  const rows = library.getByRole("region", { name: "Available Packs" }).getByRole("listitem");
  await expect(rows.locator(".vocabulary-library-pack-name")).toHaveText(names(packs.filter((pack) => pack.category === "Spaces")));
  await library.getByRole("button", { name: "Preview Fantasy (Spaces)" }).click();
  const preview = library.getByRole("region", { name: "Pack Preview" });
  await expect(preview.getByText("Showing 12 of 20", { exact: true })).toBeVisible();
  await preview.getByRole("button", { name: "Show all entries" }).click();
  await expect(preview.getByText("Showing 20 of 20", { exact: true })).toBeVisible();
  await preview.getByRole("button", { name: "Show fewer entries" }).click();
  await expect(preview.getByText("Showing 12 of 20", { exact: true })).toBeVisible();
  await expect(preview.getByRole("heading", { name: "Linked Packs" })).toBeVisible();
  await expect(preview.getByRole("heading", { name: "Related Packs" })).toHaveCount(0);
  await preview.getByRole("button", { name: "Select linked Historical (Spaces)" }).click();
  await expect(library.getByRole("checkbox", { name: "Select Historical (Spaces)" })).toBeChecked();
  await library.getByLabel("Search vocabulary").fill("floating castle");
  await preview.getByRole("button", { name: "Preview linked Cinematic (Lighting)" }).click();
  await expect(preview.getByRole("heading", { name: "Cinematic", exact: true })).toBeVisible();
  await expect(library.getByLabel("Search vocabulary")).toHaveValue("");
  await expect(library.getByRole("button", { name: "All", exact: true })).toHaveAttribute("aria-pressed", "true");
  await library.getByRole("button", { name: "Remove Historical (Spaces)" }).click();
  await expect(library.getByRole("checkbox", { name: "Select Historical (Spaces)" })).not.toBeChecked();
  await library.getByRole("checkbox", { name: "Select Fantasy (Spaces)" }).check();
  await library.getByRole("button", { name: "Clear all" }).click();
  await expect(library.getByRole("heading", { name: "Selected Packs (0)" })).toBeVisible();
  await library.getByLabel("Search vocabulary").fill("zzqxvv");
  await expect(library.getByText("No packs match your search.")).toBeVisible();
  await expect(preview).toContainText("Choose another search or category to find a pack.");
  await library.getByRole("button", { name: "Reset filters" }).click();
  await expect(library.getByRole("checkbox")).toHaveCount(packs.length);
  await library.getByRole("checkbox", { name: "Select Humans (Subjects)" }).check();
  await library.getByLabel("Sort vocabulary packs").selectOption("entries");
  await expect(rows.first()).toContainText(`${Math.max(...packs.map((pack) => pack.entries.length))} entries`);
  await page.keyboard.press("Escape");
  await expect(library).not.toBeVisible();
  await expect(page.getByRole("button", { name: "Vocabulary Library" })).toBeFocused();
  await page.getByRole("button", { name: "Vocabulary Library" }).click();
  await expect(library.getByRole("heading", { name: "Selected Packs (0)" })).toBeVisible();
  await expect(library.getByLabel("Search vocabulary")).toHaveValue("");
  await library.getByRole("button", { name: "Apply (0)", exact: true }).click();
  await expect(page.getByRole("region", { name: "Vocabulary", exact: true }).locator(".pack-picker-help"))
    .toHaveText("Add a pack or one of its groups by typing [ in the Request (it suggests them as you type), or pick packs in the Vocabulary Library. A tag replaces the library's packs of its category.");
});

for (const [width, theme] of [[1448, "dark"], [1448, "light"], [390, "dark"]]) {
  test(`the tag list is readable and accessible at ${width}px in the ${theme} theme`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await page.evaluate((value) => { document.documentElement.dataset.theme = value; }, theme);
    await page.getByRole("button", { name: "Dataset", exact: true }).click();
    const field = page.getByRole("combobox", { name: "Request" });
    await field.click();
    for (const typed of ["[", "kitchen"]) {
      await field.pressSequentially(typed);
      const list = page.locator(".tag-picker");
      await expect(list).toBeVisible();
      const box = await list.boundingBox();
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(width);
      const card = await page.locator(".dataset-configuration").boundingBox();
      expect(box.y + box.height).toBeLessThanOrEqual(card.y + card.height); // the card would cut it off
      expect(await list.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
      const accessibility = await new AxeBuilder({ page }).include(".tag-picker").withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
      expect(accessibility.violations).toEqual([]);
    }
  });
}

test("the request tags a pack or one group of it, and a tag replaces the library's packs of its category", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dataset", exact: true }).click();
  await page.getByRole("button", { name: "Vocabulary Library" }).click();
  const library = page.getByRole("dialog", { name: "Vocabulary Library" });
  await library.getByLabel("Search vocabulary").fill("boxng"); // a typing mistake still finds it
  await library.getByRole("checkbox", { name: "Select Combat (Actions & Poses)" }).check();
  await library.getByRole("button", { name: "Apply (1)", exact: true }).click();
  const used = page.getByRole("region", { name: "Vocabulary", exact: true });
  await expect(used).toContainText("Picked in the library: Combat");

  const field = page.getByRole("combobox", { name: "Request" });
  const packs = page.getByRole("listbox", { name: "Packs", exact: true });
  const tags = page.getByRole("list", { name: "How the 12 images share your tags" });
  await field.click();
  await field.pressSequentially("[");
  await expect(page.getByRole("button", { name: /^Built-in/ })).toHaveAttribute("aria-pressed", "true"); // no own packs here
  await field.press("ArrowLeft");
  await expect(page.locator(".tag-picker")).toContainText("No packs here yet");
  await field.press("ArrowLeft");
  await expect(page.getByRole("button", { name: /^Built-in/ })).toHaveAttribute("aria-pressed", "true");
  await field.pressSequentially("da");
  await expect(packs.getByRole("option", { name: /^Romance/ })).toContainText("dancing");
  await packs.getByRole("option", { name: /^Romance/ }).hover(); // resting on a pack opens it, its keys stay in the request
  await expect(page.getByRole("listbox", { name: "Use of Romance" })).toBeVisible();
  await expect(field).toBeFocused();
  await field.press("Control+A");
  await field.pressSequentially("[Romance: da");
  await expect(page.getByRole("listbox", { name: "Use of Romance" }).getByRole("option", { selected: true })).toContainText("dancing");
  await field.press("Enter");
  await expect(field).toHaveValue("[Romance: dancing] ");
  await expect(packs).toHaveCount(0);
  for (const key of ["ArrowLeft", "ArrowLeft", "Enter"]) await field.press(key); // into the finished tag, and the same again
  await expect(field).toHaveValue("[Romance: dancing] ");
  await expect(packs).toHaveCount(0);
  await field.press("End");

  await field.pressSequentially("[solo activities");
  await field.press("ArrowRight");
  await field.press("ArrowDown");
  const chosen = page.getByRole("listbox", { name: "Use of Solo Activities" }).getByRole("option", { selected: true });
  const second = await chosen.locator("span").textContent();
  await field.press("ArrowLeft");
  await field.press("ArrowRight");
  await field.press("ArrowDown");
  await field.press("Tab");
  await expect(field).toHaveValue(`[Romance: dancing] [Solo Activities: ${second}] `);
  await expect(tags.getByRole("listitem")).toHaveCount(2);
  await expect(tags).toContainText("may be left out");
  await page.getByRole("button", { name: `Remove Solo Activities: ${second}` }).click();
  await expect(field).toHaveValue("[Romance: dancing] ");
  await expect(tags).toContainText("Romance: dancing 12 images");

  await field.click();
  await field.press("End");
  await field.pressSequentially("[everyday places");
  await page.getByRole("option", { name: /^Use the whole pack/ }).click();
  await expect(field).toHaveValue("[Romance: dancing] [Everyday Places] ");
  await expect(field).toBeFocused();
  await field.pressSequentially("[");
  await field.press("Escape");
  await expect(packs).toHaveCount(0);
  await field.pressSequentially("hairstyling mistake] ");
  await expect(tags).toContainText("[hairstyling mistake] names no pack or category");
  await expect(used).toContainText("Tagged in your request: Romance: dancing, Everyday Places");
  await expect(used).not.toContainText("Picked in the library");
});

for (const width of [1448, 1024, 768, 390, 320]) {
  test(`the library stays usable at ${width}px in both themes`, async ({ page }) => {
    const height = width === 320 ? 640 : width === 390 ? 844 : 1086;
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await page.getByRole("button", { name: "Dataset", exact: true }).click();
    await page.getByRole("button", { name: "Vocabulary Library" }).click();
    const library = page.getByRole("dialog", { name: "Vocabulary Library" });
    await library.getByRole("button", { name: "Subjects", exact: true }).click();
    await library.getByRole("checkbox", { name: "Select Humans (Subjects)" }).check();
    await library.getByRole("checkbox", { name: "Select Men (Subjects)" }).check();
    await library.getByRole("checkbox", { name: "Select Women (Subjects)" }).check();
    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => { document.documentElement.dataset.theme = value; }, theme);
      const bounds = await library.boundingBox();
      expect(bounds.x).toBeGreaterThanOrEqual(8);
      expect(bounds.x + bounds.width).toBeLessThanOrEqual(width - 8);
      expect(bounds.y).toBeGreaterThanOrEqual(8);
      expect(bounds.y + bounds.height).toBeLessThanOrEqual(height - 8);
      expect(await library.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
      expect(await library.locator(".vocabulary-library-categories").evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
      await expect(library.getByRole("button", { name: "Apply (3)", exact: true })).toBeInViewport();
      await expect(library).toHaveCSS("background-color", theme === "dark" ? "rgb(26, 26, 24)" : "rgb(255, 255, 255)");
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({ path: test.info().outputPath(`library-${width}-${theme}.png`), animations: "disabled" });
      const accessibility = await new AxeBuilder({ page }).include(".vocabulary-library")
        .withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
      expect(accessibility.violations).toEqual([]);
    }
  });
}

test("the reference layout previews entries and keeps keyboard selection inside the dialog", async ({ page }) => {
  await page.setViewportSize({ width: 1448, height: 1086 });
  await page.goto("/");
  await page.getByRole("button", { name: "Dataset", exact: true }).click();
  await page.getByRole("button", { name: "Vocabulary Library" }).click();
  const library = page.getByRole("dialog", { name: "Vocabulary Library" });
  await expect(library.getByLabel("Search vocabulary")).toBeFocused();
  await library.getByRole("button", { name: "Expressions", exact: true }).click();
  await library.getByRole("button", { name: "Preview Happy Expressions (Expressions)" }).click();
  const checkbox = library.getByRole("checkbox", { name: "Select Happy Expressions (Expressions)" });
  await checkbox.focus();
  await page.keyboard.press("Space");
  await expect(checkbox).toBeChecked();
  await page.keyboard.press("Space");
  await expect(checkbox).not.toBeChecked();
  await checkbox.check();
  await library.getByRole("checkbox", { name: "Select Angry Expressions (Expressions)" }).check();
  await library.getByRole("button", { name: "All", exact: true }).click();
  await library.getByRole("button", { name: "Apply (2)", exact: true }).focus();
  for (const [key, name] of [["Tab", "Close Vocabulary Library"], ["Shift+Tab", "Apply (2)"]]) {
    await page.keyboard.press(key);
    // A native dialog may visit browser chrome before wrapping to its first or last control.
    if (await page.evaluate(() => document.activeElement === document.body)) await page.keyboard.press(key);
    await expect(library.getByRole("button", { name, exact: true })).toBeFocused();
  }
  await page.evaluate(() => document.fonts.ready);
  await library.getByRole("region", { name: "Pack Preview" }).evaluate((node) => { node.scrollTop = 0; });
  await page.mouse.move(0, 0);
  await page.screenshot({ path: test.info().outputPath("vocabulary-library-desktop.png"), animations: "disabled" });
});

for (const [width, height] of [[1448, 1086], [1366, 768], [1280, 720], [1920, 1080]]) {
  test(`the compact desktop library fits every section at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await page.getByRole("button", { name: "Dataset", exact: true }).click();
    await page.getByRole("button", { name: "Vocabulary Library" }).click();
    const library = page.getByRole("dialog", { name: "Vocabulary Library" });
    const bounds = await library.boundingBox();
    expect(bounds.width).toBeLessThanOrEqual(1180);
    expect(bounds.height).toBeLessThanOrEqual(820);
    const categories = library.getByRole("group", { name: "Vocabulary category" });
    expect(await categories.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
    const alignment = await categories.evaluate((node) => {
      const buttons = [...node.querySelectorAll("button")];
      return {
        rows: new Set(buttons.map((button) => Math.round(button.getBoundingClientRect().top))).size,
        growing: buttons.some((button) => getComputedStyle(button).flexGrow !== "0"),
        rightGap: node.getBoundingClientRect().right - parseFloat(getComputedStyle(node).paddingRight)
          - buttons.at(-1).getBoundingClientRect().right,
      };
    });
    expect(alignment.rows).toBe(1);
    expect(alignment.growing).toBe(false);
    expect(Math.abs(alignment.rightGap)).toBeLessThanOrEqual(1);
    for (const button of await categories.getByRole("button").all()) await expect(button).toBeInViewport();
    await library.getByRole("button", { name: "Preview Happy Expressions (Expressions)" }).click();
    const preview = library.getByRole("region", { name: "Pack Preview" });
    expect(await preview.evaluate((node) => node.scrollHeight <= node.clientHeight)).toBe(true);
    await expect(preview.locator(".vocabulary-library-entry-list > li")).toHaveCount(12);
    await expect(preview.locator(".vocabulary-library-related-list > li")).toHaveCount(0);
    await expect(preview.getByText("No linked packs.", { exact: true })).toBeVisible();
    const box = await preview.boundingBox();
    for (const item of await preview.locator(".vocabulary-library-entry-list > li, .vocabulary-library-related-list > li").all()) {
      const rect = await item.boundingBox();
      expect(rect.height).toBeGreaterThanOrEqual(24);
      expect(rect.y + rect.height).toBeLessThanOrEqual(box.y + box.height);
    }
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: test.info().outputPath(`compact-${width}-${height}.png`), animations: "disabled" });
  });
}
