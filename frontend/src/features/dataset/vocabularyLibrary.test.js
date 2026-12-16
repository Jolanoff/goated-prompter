import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { transformWithEsbuild } from "vite";
import { sortPacks } from "./vocabularyLibrary.js";

const packs = [
  { id: "Spaces/Z", name: "Zulu", category: "Spaces", entries: ["one"] },
  { id: "Lighting/A", name: "Gamma", category: "Lighting", entries: ["one", "two", "three"] },
  { id: "Spaces/B", name: "Beta", category: "Spaces", entries: ["one", "two"] },
  { id: "Spaces/A", name: "Alpha", category: "Spaces", entries: ["one"] },
];
const ids = (rows) => rows.map((row) => row.id);

async function renderLibrary(packs) {
  const sourceUrl = new URL("./VocabularyLibrary.jsx", import.meta.url);
  const source = (await readFile(sourceUrl, "utf8")).replace('import "./vocabulary-library.css";', "");
  const { code } = await transformWithEsbuild(source, sourceUrl.pathname,
    { loader: "jsx", jsx: "automatic", sourcemap: false });
  const linked = code.replace(/from (["'])([^"']+)\1/g, (_match, _quote, specifier) =>
    `from ${JSON.stringify(specifier.startsWith(".") ? new URL(specifier, sourceUrl).href : import.meta.resolve(specifier))}`);
  const Library = (await import(`data:text/javascript;base64,${Buffer.from(linked).toString("base64")}`)).default;
  return renderToStaticMarkup(createElement(Library, { open: true, catalog: { packs, categories: [] }, selected: [],
    onApply() {}, onCancel() {} }));
}

test("the best match keeps the search's order, and without a search it is by name", () => {
  assert.deepEqual(ids(sortPacks(packs, "match", true)), ids(packs));
  assert.deepEqual(ids(sortPacks(packs, "match", false)), ids(sortPacks(packs, "name")));
});

test("the library sorts by name, category or entry count without changing the catalog", () => {
  assert.deepEqual(ids(sortPacks(packs, "name")), ["Spaces/A", "Spaces/B", "Lighting/A", "Spaces/Z"]);
  assert.deepEqual(ids(sortPacks(packs, "category")), ["Lighting/A", "Spaces/A", "Spaces/B", "Spaces/Z"]);
  assert.deepEqual(ids(sortPacks(packs, "entries")), ["Lighting/A", "Spaces/B", "Spaces/A", "Spaces/Z"]);
  assert.deepEqual(ids(packs), ["Spaces/Z", "Lighting/A", "Spaces/B", "Spaces/A"]);
  assert.deepEqual(sortPacks([], "entries"), []);
});

test("the library lists every pack with its category and how many entries it has", async () => {
  const html = await renderLibrary(packs);
  for (const name of ["Zulu", "Gamma", "Beta", "Alpha"]) assert.match(html, new RegExp(`aria-label="Preview ${name} `));
  assert.match(html, /Vocabulary Packs \(4\)/);
  assert.match(html, /3 entries/);
});
