import test from "node:test";
import assert from "node:assert/strict";
import { castText, insertTag, openTag, removeTag, requestTags, tagChoices, tagKey, tagRows, tagSections, tagShares, tagSuggestions,
  tagWords } from "./packTags.js";

const catalog = {
  categories: [{ id: "Spaces", tag_words: "a place" }, { id: "Objects & Props", tag_words: "an object" }],
  packs: [
    { id: "Spaces/Everyday-Places", name: "Everyday Places", category: "Spaces", entries: ["a library"] },
    { id: "Spaces/Workspaces", name: "Workspaces", category: "Spaces", entries: ["an office"] },
    { id: "Objects/Kitchen-and-Dining", name: "Kitchen & Dining", category: "Objects & Props", entries: ["a cup"] },
  ],
};

test("a tag names a pack by its name or file name, ignoring case, spaces, hyphens and & written as and", () => {
  assert.equal(tagKey("Kitchen & Dining"), tagKey("kitchen-and-dining"));
  const tags = requestTags(catalog, "a reader in [everyday places] with [Kitchen-and-Dining] and [Nothing] [Everyday Places]");
  assert.deepEqual(tags.map(({ tag, packs }) => [tag, packs.map((pack) => pack.id)]), [
    ["[everyday places]", ["Spaces/Everyday-Places"]],
    ["[Kitchen-and-Dining]", ["Objects/Kitchen-and-Dining"]],
    ["[Nothing]", []],
    ["[Everyday Places]", ["Spaces/Everyday-Places"]],
  ]);
  assert.deepEqual(requestTags(catalog, "no tags here"), []);
});

test("suggestions open only while a tag is being typed at the caret", () => {
  assert.deepEqual(openTag("a reader in [ever", 17), { start: 12, query: "ever" });
  assert.deepEqual(openTag("a reader in [", 13), { start: 12, query: "" });
  assert.equal(openTag("a reader in [Workspaces] then", 29), null);
  assert.equal(openTag("a reader in [ever\nmore", 22), null);
  assert.equal(openTag("no bracket", 5), null);
});

test("suggestions put names that start with the typed words first", () => {
  assert.deepEqual(tagSuggestions(catalog, "work").map((pack) => pack.name), ["Workspaces"]);
  assert.deepEqual(tagSuggestions(catalog, "places").map((pack) => pack.name), ["Everyday Places"]);
  assert.deepEqual(tagSuggestions(catalog, "objects").map((pack) => pack.name), ["Kitchen & Dining"]);
  assert.deepEqual(tagSuggestions(catalog, "").map((pack) => pack.name), ["Kitchen & Dining", "Everyday Places", "Workspaces"]);
  assert.equal(tagSuggestions(catalog, "", 2).length, 2);
  const moods = { packs: ["Sad and Worried", "Garden Days"].map((name) => ({ id: `Mood/${name}`, name, category: "Mood", entries: ["x"] })) };
  assert.deepEqual(tagSuggestions(moods, "da").map((pack) => pack.name), ["Garden Days"], "a name answers from the start of a word");
  assert.deepEqual(tagSuggestions(catalog, "& dining").map((pack) => pack.name), ["Kitchen & Dining"]);
});

const grouped = {
  categories: [{ id: "Actions & Poses", tag_words: "an action" }],
  packs: [
    { id: "A/Dances", name: "Partner Dances", category: "Actions & Poses", entries: ["A turning B", "A and B stepping"], groups: [
      { name: "waltz", words: ["ballroom"], entries: ["A turning B"] }, { name: "salsa & co", words: ["latin"], entries: ["A and B stepping"] }] },
    { id: "A/Kitchen", name: "Kitchen Work", category: "Actions & Poses", entries: ["A stirring"], groups: [
      { name: "stove", words: ["cooking"], entries: ["A stirring"] }] },
  ],
};

test("a tag names one group of a pack after a colon, with only that group's entries", () => {
  const [tag, missing] = requestTags(grouped, "friends in [partner dances: Salsa and Co] or [Partner Dances: tango]");
  assert.deepEqual(tag.packs.map(({ id, name, entries }) => [id, name, entries]),
    [["A/Dances#salsa & co", "Partner Dances: salsa & co", ["A and B stepping"]]]);
  assert.deepEqual(missing.packs, []);
});

test("a pack whose own name holds a colon keeps its groups", () => {
  const catalog = { packs: [{ id: "A/Dance-Latin", name: "Dance: Latin", category: "Actions & Poses", entries: ["A turning B"],
    groups: [{ name: "salsa", words: ["salsa"], entries: ["A turning B"] }] }] };
  const [offered] = tagSuggestions(catalog, "Dance: Latin: sal");
  assert.equal(offered.name, "Dance: Latin: salsa");
  assert.deepEqual(requestTags(catalog, `[${offered.name}]`)[0].packs.map(({ id }) => id), ["A/Dance-Latin#salsa"]);
});

test("suggestions offer groups by name and by tag, and a pack's own groups after its colon", () => {
  const names = (query) => tagSuggestions(grouped, query).map((item) => item.name);
  assert.deepEqual(names(""), ["Kitchen Work", "Partner Dances"], "an empty query lists packs only");
  assert.deepEqual(names("walt"), ["Partner Dances: waltz", "Partner Dances"]);
  assert.deepEqual(names("latin"), ["Partner Dances: salsa & co", "Partner Dances"], "the group whose tag it is, then its pack");
  assert.deepEqual(names("Partner Dances:"), ["Partner Dances: waltz", "Partner Dances: salsa & co"]);
  assert.deepEqual(names("Partner Dances: lat"), ["Partner Dances: salsa & co"]);
});

const act = (name, people, source = "imported", groups) => ({ id: `${source}/${name}`, name, source, category: "Actions & Poses",
  entries: Object.keys(people), people, groups });
const mixed = {
  categories: [{ id: "Actions & Poses" }, { id: "Spaces" }, { id: "Lighting" }],
  packs: [
    { id: "Spaces/Halls", name: "Halls", source: "built-in", category: "Spaces", entries: ["a dance hall"] },
    act("Dances", { "A turning B": 2, "A leading B": 2 }, "imported", [
      { name: "waltz", words: ["ballroom"], entries: ["A turning B"] }, { name: "salsa", words: ["latin"], entries: ["A leading B"] }]),
    act("Crafts", { "A sawing": 1, "A and B sawing": 2, "A, B and C lifting": 3 }),
    act("Teams", { "A passing to B and C": 3, "a huddle of four": 4 }),
    { id: "data/Spaces/Docks", name: "Docks", source: "imported", category: "Spaces", entries: ["a quay"] },
    { id: "Lighting/Soft", name: "Soft", source: "built-in", category: "Lighting", entries: ["window light"] },
  ],
};

test("browsing shows one source by category, and a query both, the user's own first", () => {
  const titles = (query, source) => tagSections(mixed, tagRows(mixed, query), query, source)
    .map(({ title, rows }) => [title, rows.map(({ pack }) => pack.name)]);
  assert.deepEqual(titles("", "imported"), [["Poses", ["Dances", "Crafts", "Teams"]], ["Spaces", ["Docks"]]]);
  assert.deepEqual(titles("", "built-in"), [["Spaces", ["Halls"]], ["Lighting", ["Soft"]]]);
  assert.deepEqual(titles("dance", "imported"), [["Your packs", ["Dances"]], ["Built-in", ["Halls"]]]);
  const many = { packs: Array.from({ length: 30 }, (_, index) => act(`Walk ${index}`, { [`A walking ${index}`]: 1 })) };
  const [section] = tagSections(many, tagRows(many, "walk"), "walk", "imported");
  assert.deepEqual([section.rows.length, section.more], [12, 18], "a long answer is cut and counted, never stacked");
});

test("a query that a category answers better than its pack opens on that category", () => {
  const row = (query) => tagRows(mixed, query).find(({ pack }) => pack.name === "Dances");
  assert.deepEqual([row("latin").first, row("latin").hits], ["salsa", ["salsa"]]);
  assert.equal(row("dances").first, "");
  assert.deepEqual(tagChoices(row("latin")).map(({ name, hit }) => [name, hit]), [["", false], ["salsa", true], ["waltz", false]]);
  assert.deepEqual(tagChoices(row("Dances:")).map(({ name, hit }) => [name, hit]), [["", false], ["waltz", false], ["salsa", false]],
    "when every category answers none stands out");
  assert.equal(tagChoices(row("latin"))[1].item.name, "Dances: salsa");
});

test("a pack of acts says how many people it is made for", () => {
  assert.deepEqual(mixed.packs.map(castText), ["", "2 people", "1 to 3 people", "3 to 4 people", "", ""]);
  assert.equal(castText(act("One", { "A reading": 1 })), "1 person");
  assert.equal(castText({ ...act("Open", {}), entries: ["anyone waving"] }), "");
});

test("each tag says what it gets: poses and places share the images evenly, one cast for all", () => {
  const said = (text, amount = 10) => tagShares(mixed, text, amount).map(({ name, text: gets, problem }) => [name, gets, problem]);
  assert.deepEqual(said("[Dances]"), [["Dances", "10 images", false]]);
  assert.deepEqual(said("[Dances: waltz] [Crafts] in [Docks]"), [["Dances: waltz", "5 images", false], ["Crafts", "5 images", false],
    ["Docks", "10 images", false]]);
  assert.deepEqual(said("[Dances: waltz] [Dances: salsa] [Crafts]").map(([, gets]) => gets), Array(3).fill("3 or 4 images"));
  assert.deepEqual(said("[Dances] [Crafts] [Teams]"), [["Dances", "5 images", false], ["Crafts", "5 images", false],
    ["Teams", "may be left out: made for 3 to 4 people", true]]);
  assert.deepEqual(said("[Dances]", 1), [["Dances", "1 image", false]]);
  assert.deepEqual(said("[Dances] [Crafts]", 1).map(([, gets]) => gets), ["0 or 1 image", "0 or 1 image"]);
  assert.deepEqual(said("[Soft] [Tango]"), [["Soft", "every image", false], ["[Tango]", "names no pack or category", true]]);
});

test("removing a tag leaves the rest of the request as it was", () => {
  assert.equal(removeTag("two friends [Dances] at night", "[Dances]"), "two friends at night");
  assert.equal(removeTag("[Dances] [Docks] ", "[Dances]"), "[Docks] ");
  assert.equal(removeTag("at night [Dances]", "[Dances]"), "at night ");
});

test("picking a suggestion writes the whole tag and puts the caret after it", () => {
  assert.deepEqual(insertTag("a reader in [ever", 12, 17, "Everyday Places"),
    { text: "a reader in [Everyday Places] ", caret: 30 });
  assert.deepEqual(insertTag("a reader in [ever] at night", 12, 17, "Everyday Places"),
    { text: "a reader in [Everyday Places] at night", caret: 29 });
});

test("picking inside a finished tag replaces all of it", () => {
  assert.deepEqual(insertTag("a reader in [Workspaces] at night", 12, 17, "Everyday Places"),
    { text: "a reader in [Everyday Places] at night", caret: 29 });
  assert.deepEqual(insertTag("in [ever and later [Workspaces]", 3, 8, "Everyday Places").text,
    "in [Everyday Places] and later [Workspaces]", "another tag's bracket is not its own");
});

test("entries for other characters than humans set no number of people", () => {
  const solo = act("Solo", { "A reading": 1, "A chasing a ball": undefined }, "imported", [
    { name: "reading", words: ["reading"], entries: ["A reading"] }, { name: "pets", words: ["pets"], entries: ["A chasing a ball"], kinds: ["animal"] }]);
  const pairs = ["One", "Two"].map((name) => act(name, { [`${name}: A and B talking`]: 2 }));
  assert.equal(castText(solo), "1 person");
  assert.deepEqual(tagShares({ packs: [solo, ...pairs] }, "[Solo] [One] [Two]", 6).map(({ text }) => text),
    ["may be left out: made for 1 person", "3 images", "3 images"]);
});

test("a pack's tag words come from its category", () => {
  assert.equal(tagWords(catalog, catalog.packs[0]), "a place");
  assert.equal(tagWords(catalog, { category: "Unknown" }), "");
});
