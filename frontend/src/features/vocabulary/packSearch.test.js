import test from "node:test";
import assert from "node:assert/strict";
import { searchCatalog, searchPacks } from "./packSearch.js";

const pack = (name, { words, groups, entries = [], category = "Spaces", description } = {}) => ({ id: `${category}/${name}`, name,
  category, description, words, groups, entries: groups ? groups.flatMap((group) => group.entries) : entries });
const names = (packs, query, category) => searchPacks({ packs }, query, category).map(({ name }) => name);

test("without a query every pack of the category is listed in the catalog's order", () => {
  const packs = [pack("Zoo"), pack("Attic"), pack("Lamps", { category: "Lighting" })];
  assert.deepEqual(names(packs, "  "), ["Zoo", "Attic", "Lamps"]);
  assert.deepEqual(names(packs, "", "Spaces"), ["Zoo", "Attic"]);
  assert.deepEqual(searchPacks(null, "attic"), []);
});

test("a pack's own tag counts more than a group's, and a group's more than an entry", () => {
  const packs = [pack("Said", { entries: ["a market at dawn"] }),
    pack("Grouped", { groups: [{ name: "stalls", words: ["market"], entries: ["a row of tents"] }] }),
    pack("Tagged", { words: ["market"], entries: ["a wide square"] })];
  assert.deepEqual(names(packs, "market"), ["Tagged", "Grouped", "Said"]);
});

test("the points add up: the pack that says more of the query comes first, and one that says little is left out", () => {
  const packs = [pack("Street", { words: ["night"], entries: ["a street"] }),
    pack("Fair", { words: ["night", "market"], entries: ["a night market with lanterns"] }),
    pack("Harbour", { entries: ["a quay at night"] })];
  assert.deepEqual(names(packs, "night market"), ["Fair"]);
  assert.deepEqual(names(packs, "night"), ["Fair", "Street", "Harbour"], "of two tagged alike, the one whose entries say it too");
});

test("a pack that answers every word comes before one that answers fewer by its name", () => {
  const packs = [pack("Red Blue"), pack("Palette", { entries: ["a red blue green flag"] }), pack("Green")];
  assert.deepEqual(names(packs, "red blue green")[0], "Palette");
});

test("of packs that score alike, the one with more entries that say it comes first", () => {
  const packs = [pack("One", { entries: ["a red door", "a gate", "a fence"] }), pack("Two", { entries: ["a red door", "a red gate", "a fence"] })];
  assert.deepEqual(names(packs, "red"), ["Two", "One"]);
});

test("a word is found in any form, while it is typed and inside a longer word, and not by shared letters", () => {
  const found = (tag, query) => names([pack("A", { words: [tag] })], query).length;
  for (const query of ["celebration", "celebrating", "celebrate", "celebrated", "celebrat", "cel"]) assert.equal(found("celebration", query), 1, query);
  for (const query of ["carry", "carries", "carried", "carrying"]) assert.equal(found("carrying", query), 1, query);
  for (const query of ["hug", "hugging", "hugs"]) assert.equal(found("hug", query), 1, query);
  assert.equal(found("dancer", "dancing"), 1);
  assert.equal(found("the film-set", "film-set"), 1);
  for (const [tag, query] of [["kitchen", "king"], ["car", "carrying"], ["walking", "king"]]) assert.equal(found(tag, query), 0, query);
});

test("words written apart or as one are the same words", () => {
  assert.deepEqual(names([pack("A", { words: ["slow dance"] }), pack("B", { words: ["parade"] })], "slowdance"), ["A"]);
  assert.deepEqual(names([pack("A", { words: ["armchair"] }), pack("B", { words: ["parade"] })], "arm chair"), ["A"]);
});

test("a typing mistake finds the nearest word, and only when nothing says the word as typed", () => {
  const packs = [pack("Kitchens", { words: ["kitchen"] }), pack("Places", { words: ["library", "street"] })];
  for (const query of ["kitchne", "kitchn", "kichen"]) assert.deepEqual(names(packs, query), ["Kitchens"], query);
  assert.deepEqual(names(packs, "libary"), ["Places"]);
  assert.deepEqual(names(packs, "strap"), [], "two mistakes in a short word are another word");
  assert.deepEqual(names([...packs, pack("Hens", { words: ["kitchens"] })], "kitchens")[0], "Hens");
});

test("small words never decide, unless the query has no others", () => {
  const packs = [pack("Hall", { entries: ["a hall with a view of the sea"] }), pack("Roof", { words: ["roof"] })];
  assert.deepEqual(names(packs, "the roof with a"), ["Roof"]);
  assert.deepEqual(names(packs, "with"), ["Hall"]);
});

test("the groups that answer come with their pack, the best first and without those far behind", () => {
  const dances = pack("Dances", { groups: [{ name: "salsa", words: ["latin"], entries: ["A leading a slow turn"] },
    { name: "waltz", words: ["slow"], entries: ["A turning B"] }, { name: "tango", words: ["sharp"], entries: ["A stepping"] }] });
  const [row] = searchCatalog({ packs: [dances] }, "slow");
  assert.equal(row.pack, dances);
  assert.deepEqual(row.groups.map(({ group }) => group.name), ["waltz"], "salsa only says it in an entry");
  assert.deepEqual(searchCatalog({ packs: [dances] }, "slow turn")[0].groups.map(({ group }) => group.name), ["salsa"]);
});
