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

/** The packs that work with a pack through slots: the ones its entries name in [brackets] ("uses") and the ones whose
 * entries name it ("usedBy"). The server lists each pack's slots as links: [{ slot, packs: [ids] }]. */
export function linkedPacks(catalog, id) {
  const packs = catalog?.packs || [];
  const byId = new Map(packs.map((pack) => [pack.id, pack]));
  const uses = [...new Set((byId.get(id)?.links || []).flatMap((link) => link.packs))].map((ident) => byId.get(ident))
    .filter(Boolean);
  const usedBy = packs.filter((pack) => pack.id !== id && (pack.links || []).some((link) => link.packs.includes(id)));
  return { uses, usedBy };
}

/** The slots of the chosen packs that no chosen pack fills: [{ pack, slot, options }]. A run skips the entries that
 * hold them until one of the options is chosen. */
export function missingLinks(catalog, ids) {
  const chosen = new Set(ids || []);
  const byId = new Map((catalog?.packs || []).map((pack) => [pack.id, pack]));
  return (ids || []).flatMap((id) => (byId.get(id)?.links || [])
    .filter((link) => !link.packs.some((ident) => chosen.has(ident)))
    .map((link) => ({ pack: byId.get(id), slot: link.slot,
      options: link.packs.map((ident) => byId.get(ident)).filter(Boolean) })));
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
