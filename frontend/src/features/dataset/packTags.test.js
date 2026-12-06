import test from "node:test";
import assert from "node:assert/strict";
import { insertTag, openTag, requestTags, tagKey, tagSuggestions, tagWords } from "./packTags.js";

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
});

test("picking a suggestion writes the whole tag and puts the caret after it", () => {
  assert.deepEqual(insertTag("a reader in [ever", 12, 17, "Everyday Places"),
    { text: "a reader in [Everyday Places] ", caret: 30 });
  assert.deepEqual(insertTag("a reader in [ever] at night", 12, 17, "Everyday Places"),
    { text: "a reader in [Everyday Places] at night", caret: 29 });
});

test("a pack's tag words come from its category", () => {
  assert.equal(tagWords(catalog, catalog.packs[0]), "a place");
  assert.equal(tagWords(catalog, { category: "Unknown" }), "");
});
