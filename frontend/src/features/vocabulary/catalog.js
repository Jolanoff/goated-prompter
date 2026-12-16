// The Vocabulary catalog (GET /vocabulary/catalog) and the Dataset's selection of it, as plain data.
// A selection is a list of pack ids (the Dataset draft's vocabulary_packs); the server checks it again on Confirm.
import { sameText } from "./packEditing.js";

/** The selected ids the catalog still has, in the order chosen, without repeats. */
export function cleanSelection(catalog, ids) {
  const known = new Set((catalog?.packs || []).map((pack) => pack.id));
  return [...new Set((ids || []).filter((id) => known.has(id)))];
}

const categoryLabels = {
  "Actions & Poses": "Poses", "Camera & Composition": "Camera", "Effects & Atmosphere": "Effects",
};

/** A category's short name, for lists and buttons. */
export const categoryLabel = (category) => categoryLabels[category] || category;

export function togglePack(ids, id) {
  return ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id];
}

/** [{ title, note, packs }] of the packs shown: the user's own ones, then the built-in ones, without empty sections. */
export function packSections(packs) {
  return [
    { title: "Your packs", note: "", packs: packs.filter((pack) => pack.source === "imported") },
    { title: "Built-in", note: "Read-only", packs: packs.filter((pack) => pack.source !== "imported") },
  ].filter((section) => section.packs.length);
}

/** The pack that holds an entry with this text (sameText), the user's own packs before the built-in ones; undefined when
 * none does. */
export function packWithEntry(catalog, text) {
  const wanted = sameText(text);
  return packSections(catalog?.packs || []).flatMap((section) => section.packs)
    .find((pack) => pack.entries.some((entry) => sameText(entry) === wanted));
}

/** The names of the selected packs, for "Selected: Fantasy, Cinematic". */
export function selectedNames(catalog, ids) {
  const packs = new Map((catalog?.packs || []).map((pack) => [pack.id, pack]));
  return (ids || []).map((id) => packs.get(id)?.name || id);
}

/** A run's recorded selection ({ packs: [{ id, name, category, entries }] }) as "Name (Category)" labels. */
export function recordedNames(recorded) {
  return (recorded?.packs || []).map((pack) => `${pack.name} (${pack.category})`);
}
