import test from "node:test";
import assert from "node:assert/strict";
import { cleanSelection, packSections, packWithEntry, recordedNames,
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
