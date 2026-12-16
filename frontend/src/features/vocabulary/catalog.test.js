import test from "node:test";
import assert from "node:assert/strict";
import { cleanSelection, filterPacks, linkedPacks, missingLinks, packSections, packWithEntry, recordedNames,
  selectedNames, togglePack } from "./catalog.js";

const catalog = {
  categories: [{ id: "Spaces", name: "Spaces" }, { id: "Lighting", name: "Lighting" }, { id: "Objects", name: "Objects" }],
  packs: [
    { id: "Spaces/Fantasy", name: "Fantasy", category: "Spaces", entries: ["enchanted forest", "floating castle"] },
    { id: "Spaces/Horror", name: "Horror", category: "Spaces", entries: ["foggy graveyard"] },
    { id: "Lighting/Cinematic", name: "Cinematic", category: "Lighting", description: "film-set light", entries: ["rim lighting"] },
  ],
  problems: [],
};

test("the user's own packs are listed before the built-in ones, each in the catalog's order, without empty sections", () => {
  const pack = (id, source) => ({ id, name: id, category: "Spaces", source, entries: ["a hall"] });
  const packs = [pack("Spaces/A", "built-in"), pack("Spaces/B", "built-in"), pack("data/Spaces/A", "imported"),
    pack("data/Spaces/B", "imported")];
  assert.deepEqual(packSections(packs).map((section) => [section.title, section.packs.map(({ id }) => id)]),
    [["Your packs", ["data/Spaces/A", "data/Spaces/B"]], ["Built-in", ["Spaces/A", "Spaces/B"]]]);
  assert.deepEqual(packSections(packs.slice(0, 1)).map((section) => section.title), ["Built-in"]);
  assert.deepEqual(packSections([]), []);
});

test("an entry is found in the pack that holds it, the user's own pack first, case and spacing ignored", () => {
  assert.equal(packWithEntry(catalog, "  Floating   CASTLE ")?.id, "Spaces/Fantasy");
  assert.equal(packWithEntry(catalog, "floating"), undefined, "part of an entry is not the entry");
  assert.equal(packWithEntry(null, "rim lighting"), undefined);
  const own = { id: "data/Spaces/Mine", name: "Mine", category: "Spaces", source: "imported", entries: ["foggy graveyard"] };
  assert.equal(packWithEntry({ packs: [...catalog.packs, own] }, "foggy graveyard")?.id, own.id);
});

test("search finds a pack by its own tags and by its groups' tags", () => {
  const tagged = { packs: [{ id: "a", name: "A", category: "Spaces", words: ["market"], entries: ["a hall"] },
    { id: "b", name: "B", category: "Spaces", entries: ["a den"], groups: [{ name: "den", words: ["hideout"], entries: ["a den"] }] }] };
  assert.deepEqual(filterPacks(tagged, "market").map(({ id }) => id), ["a"]);
  assert.deepEqual(filterPacks(tagged, "Hideout").map(({ id }) => id), ["b"]);
});

test("search finds a tag by any form of it, and not by a word that only shares letters", () => {
  const found = (tag, query) => filterPacks({ packs: [{ id: "a", name: "A", category: "C", words: [tag], entries: ["x"] }] }, query).length;
  for (const query of ["celebration", "celebrating", "celebrate", "celebrated", "celebrat"]) assert.equal(found("celebration", query), 1, query);
  for (const query of ["carry", "carries", "carried", "carrying"]) assert.equal(found("carrying", query), 1, query);
  for (const query of ["hug", "hugging", "hugs"]) assert.equal(found("hug", query), 1, query);
  assert.equal(found("slow dance", "dancing slowly"), 0);
  assert.equal(found("slow dance", "slow dancing"), 1);
  for (const [tag, query] of [["street", "string"], ["walking", "talking"], ["kitchen", "king"]]) assert.equal(found(tag, query), 0, query);
});

test("search matches pack names, categories, descriptions and entry text; the category filter narrows it", () => {
  const ids = (packs) => packs.map((pack) => pack.id);
  assert.deepEqual(ids(filterPacks(catalog)), ["Spaces/Fantasy", "Spaces/Horror", "Lighting/Cinematic"]);
  assert.deepEqual(ids(filterPacks(catalog, "cinem")), ["Lighting/Cinematic"]);
  assert.deepEqual(ids(filterPacks(catalog, "spaces")), ["Spaces/Fantasy", "Spaces/Horror"]);
  assert.deepEqual(ids(filterPacks(catalog, "CASTLE")), ["Spaces/Fantasy"]);
  assert.deepEqual(ids(filterPacks(catalog, "film-set")), ["Lighting/Cinematic"]);
  assert.deepEqual(ids(filterPacks(catalog, "", "Lighting")), ["Lighting/Cinematic"]);
  assert.deepEqual(ids(filterPacks(catalog, "forest", "Lighting")), []);
});

test("toggling never mutates, and the sent selection drops packs that are gone", () => {
  const start = [];
  const on = togglePack(togglePack(start, "Spaces/Fantasy"), "Lighting/Cinematic");
  assert.deepEqual(start, []);
  assert.deepEqual(on, ["Spaces/Fantasy", "Lighting/Cinematic"]);
  assert.deepEqual(togglePack(on, "Spaces/Fantasy"), ["Lighting/Cinematic"]);
  assert.deepEqual(cleanSelection(catalog, ["gone/pack", "Spaces/Horror", "Spaces/Horror"]), ["Spaces/Horror"]);
  assert.deepEqual(cleanSelection(null, ["Spaces/Horror"]), []);
});

test("selected and recorded packs read as names", () => {
  assert.deepEqual(selectedNames(catalog, ["Lighting/Cinematic", "Spaces/Fantasy"]), ["Cinematic", "Fantasy"]);
  assert.deepEqual(recordedNames({ packs: [{ id: "Spaces/Fantasy", name: "Fantasy", category: "Spaces", entries: 2 }] }),
    ["Fantasy (Spaces)"]);
  assert.deepEqual(recordedNames(null), []);
});

const linked = {
  categories: [{ id: "Actions & Poses" }, { id: "Objects & Props" }],
  packs: [
    { id: "Actions & Poses/Dinner", name: "Dinner", category: "Actions & Poses", entries: ["holding [Kitchen & Dining]"],
      links: [{ slot: "Kitchen & Dining", packs: ["Objects/Kitchen"] }, { slot: "Furniture", packs: ["Objects/Furniture"] },
        { slot: "Nowhere", packs: [] }] },
    { id: "Objects/Kitchen", name: "Kitchen & Dining", category: "Objects & Props", entries: ["teapot"] },
    { id: "Objects/Furniture", name: "Furniture", category: "Objects & Props", entries: ["armchair"] },
    { id: "Objects/Plain", name: "Plain", category: "Objects & Props", entries: ["mug"] },
  ],
};

test("linked packs: the ones a pack's slots name and the ones that name it", () => {
  const names = ({ uses, usedBy }) => [uses.map((pack) => pack.name), usedBy.map((pack) => pack.name)];
  assert.deepEqual(names(linkedPacks(linked, "Actions & Poses/Dinner")), [["Kitchen & Dining", "Furniture"], []]);
  assert.deepEqual(names(linkedPacks(linked, "Objects/Kitchen")), [[], ["Dinner"]]);
  assert.deepEqual(names(linkedPacks(linked, "Objects/Plain")), [[], []]);
  assert.deepEqual(names(linkedPacks(null, "x")), [[], []]);
});

test("a chosen pack's slots that no chosen pack fills are reported with their options", () => {
  const rows = (ids) => missingLinks(linked, ids).map(({ pack, slot, options }) => [pack.name, slot, options.map((item) => item.name)]);
  assert.deepEqual(rows(["Actions & Poses/Dinner"]),
    [["Dinner", "Kitchen & Dining", ["Kitchen & Dining"]], ["Dinner", "Furniture", ["Furniture"]], ["Dinner", "Nowhere", []]]);
  assert.deepEqual(rows(["Actions & Poses/Dinner", "Objects/Kitchen"]),
    [["Dinner", "Furniture", ["Furniture"]], ["Dinner", "Nowhere", []]]);
  assert.deepEqual(rows(["Objects/Plain"]), []);
});
