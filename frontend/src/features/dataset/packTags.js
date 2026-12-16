// Vocabulary tagged in the Dataset request: "[Pack name]" uses the whole pack for the run, "[Pack name: group name]" one
// group of it, and each image is dealt an entry of one of the tags. The server reads tags the same way
// (goated_prompter/features/dataset/v2/pack_tags.py).

import { categoryLabel } from "../vocabulary/catalog.js";
import { searchCatalog } from "../vocabulary/packSearch.js";

const tagPattern = /\[([^[\]\n]{1,120})\]/g;

/** A name as tags compare it, like the server's slot_key: case, spaces, hyphens and other marks ignored, "&" read as
 * "and", so a pack's file name ("Everyday-Places") works as well as its name ("Everyday Places"). */
export function tagKey(name) {
  return String(name).toLowerCase().replaceAll("&", "and").replace(/[^a-z0-9]/g, "");
}

const fileName = (pack) => pack.id.split("/").pop();
const names = (pack) => [tagKey(pack.name), tagKey(fileName(pack))];

/** One group of a pack as a pack of its own, named as its tag names it; of: the pack, group: the group's own name. */
const groupPack = (pack, group) => ({ ...pack, id: `${pack.id}#${group.name}`, name: `${pack.name}: ${group.name}`,
  entries: group.entries, groups: undefined, kinds: group.kinds, of: pack, group: group.name });

/** Where a text has colons: a pack's or a group's own name may hold one too. */
const colons = (text) => [...text.matchAll(/:/g)].map((match) => match.index);

/** The group "pack: group" names in each such pack (groupPack), else the packs a tag's text names. */
function named(catalog, text) {
  const packs = catalog?.packs || [], whole = (key) => packs.filter((pack) => names(pack).includes(tagKey(key)));
  const groups = colons(text).flatMap((colon) => whole(text.slice(0, colon)).flatMap((pack) => (pack.groups || [])
    .filter((group) => tagKey(group.name) === tagKey(text.slice(colon + 1))).map((group) => groupPack(pack, group))));
  return groups.length ? groups : whole(text);
}

/** Every [tag] in the text, once each and in order, with the packs or groups it names: [{ tag, packs }]; no packs when
 * the tag names none. */
export function requestTags(catalog, text) {
  const tags = [...new Set([...String(text ?? "").matchAll(tagPattern)].map((match) => match[0]))];
  return tags.map((tag) => ({ tag, packs: named(catalog, tag.slice(1, -1)) }));
}

/** The tag being typed at the caret: { start, query } when the caret follows "[" and text without "]" or a line
 * break; else null. */
export function openTag(text, caret) {
  const before = String(text ?? "").slice(0, caret);
  const start = before.lastIndexOf("[");
  if (start < 0) return null;
  const query = before.slice(start + 1);
  return /[\]\n[]/.test(query) || query.length > 120 ? null : { start, query };
}

/** Whether a name says a typed key from the start of one of its words on: "Garden Days" says "da", "Sad and Worried"
 * does not. */
function saysWord(name, key) {
  const words = String(name).split(/[^\p{L}\p{N}&]+/u);
  return words.some((_, index) => tagKey(words.slice(index).join("")).startsWith(key));
}

/** What a typed query suggests, best first: packs and groups by their names (packs whose name starts with it, then file
 * names and groups that do, then names with a word that does, then categories), then what the search finds by tags and entries
 * (searchCatalog); at most limit. After "pack:", that pack's groups. An empty query lists every pack by category and
 * name. */
export function tagSuggestions(catalog, query, limit = 40) {
  const packs = catalog?.packs || [], key = tagKey(query);
  const colon = colons(query).findLast((at) => packs.some((pack) => names(pack).includes(tagKey(query.slice(0, at))))) ?? -1;
  const groupsOf = (pack) => (pack.groups || []).map((group) => groupPack(pack, group));
  const owners = colon < 0 ? [] : packs.filter((pack) => names(pack).includes(tagKey(query.slice(0, colon))));
  if (owners.length) {
    const rest = query.slice(colon + 1), wanted = tagKey(rest);
    const found = searchCatalog({ packs: owners }, rest).flatMap(({ pack, groups }) => groups.map(({ group }) => groupPack(pack, group)));
    const starts = owners.flatMap((pack) => groupsOf(pack).filter((item) => tagKey(item.name.slice(pack.name.length)).startsWith(wanted)));
    return unique([...starts, ...found]).slice(0, limit);
  }
  const rank = (pack) => {
    const [name, file] = names(pack);
    if (!key) return 0;
    return name.startsWith(key) ? 0 : file.startsWith(key) ? 1 : saysWord(pack.name, key) ? 2 : saysWord(fileName(pack), key) ? 3
      : saysWord(pack.category, key) ? 4 : -1;
  };
  const groupRank = (group) => (!key ? -1 : tagKey(group.name).startsWith(key) ? 1 : saysWord(group.name, key) ? 3 : -1);
  const byName = [...packs.map((pack) => [rank(pack), pack]),
    ...packs.flatMap((pack) => (pack.groups || []).map((group) => [groupRank(group), groupPack(pack, group)]))]
    .filter(([score]) => score >= 0)
    .sort(([a, first], [b, second]) => a - b || first.category.localeCompare(second.category)
      || first.name.localeCompare(second.name)).map(([, item]) => item);
  const found = searchCatalog(catalog, query).flatMap(({ pack, own, groups }) => {
    const inside = groups.map(({ group }) => groupPack(pack, group));
    return own ? [pack, ...inside] : [...inside, pack];
  });
  return unique([...byName, ...found]).slice(0, limit);
}

const unique = (items) => [...new Map(items.map((item) => [item.id, item])).values()];

/** The packs the tag list shows for a typed query, best first: [{ pack, hits: names of its groups that answer, first }],
 * first being the group that answers better than the pack itself, or "". Every pack in the catalog's order without one. */
export function tagRows(catalog, query) {
  if (!tagKey(query)) return (catalog?.packs || []).map((pack) => ({ pack, hits: [], first: "" }));
  const rows = new Map();
  for (const item of tagSuggestions(catalog, query, Infinity)) {
    const pack = item.of || item;
    if (!rows.has(pack.id)) rows.set(pack.id, { pack, hits: [], first: item.group || "" });
    if (item.group) rows.get(pack.id).hits.push(item.group);
  }
  return [...rows.values()];
}

const SHOWN = 12; // matches listed per section; more than that calls for another word, not for scrolling

/** The sections of the tag list: [{ title, rows, more }]. Browsing (no query) shows one source's packs by category;
 * a query shows the best matches of both sources, the user's own first, more counting the ones left out. */
export function tagSections(catalog, rows, query, source) {
  if (tagKey(query)) {
    return [["Your packs", "imported"], ["Built-in", "built-in"]].map(([title, wanted]) => {
      const own = rows.filter(({ pack }) => (pack.source === "imported") === (wanted === "imported"));
      return { title, rows: own.slice(0, SHOWN), more: Math.max(0, own.length - SHOWN) };
    }).filter((section) => section.rows.length);
  }
  const shown = rows.filter(({ pack }) => (pack.source === "imported") === (source === "imported"));
  return [...new Set([...(catalog?.categories || []).map(({ id }) => id), ...shown.map(({ pack }) => pack.category)])]
    .map((category) => ({ title: categoryLabel(category), rows: shown.filter(({ pack }) => pack.category === category), more: 0 }))
    .filter((section) => section.rows.length);
}

/** What can be tagged of a pack, in the order the list shows it: the whole pack, then its groups, the ones that answer
 * the query first: [{ item, name, entries, hit }]; item is what insertTag names. */
export function tagChoices({ pack, hits }) {
  const groups = (pack.groups || []).map((group) => ({ item: groupPack(pack, group), name: group.name, entries: group.entries.length,
    hit: hits.includes(group.name) && hits.length < pack.groups.length }));
  return [{ item: pack, name: "", entries: pack.entries.length, hit: false },
    ...groups.sort((a, b) => (a.hit && b.hit ? hits.indexOf(a.name) - hits.indexOf(b.name) : b.hit - a.hit))];
}

const ACTS = "Actions & Poses";
const SHARED = [ACTS, "Spaces"]; // the categories whose packs divide the images evenly (selection.py deal_shares)

/** {number of people: how many entries need it} of a pack of acts, with any for the entries that fit every number.
 * Entries for other characters than humans set no number, as on the server. */
function castsOf(pack) {
  const casts = new Map(), others = new Set((pack.groups || [pack]).filter(({ kinds }) => kinds).flatMap(({ entries }) => entries));
  for (const entry of pack.entries.filter((item) => !others.has(item))) {
    const size = pack.people?.[entry] ?? "any";
    casts.set(size, (casts.get(size) || 0) + 1);
  }
  return casts;
}

/** How many people a pack's acts are made for ("2 people", "1 to 4 people"), "" for other packs and open entries. */
export function castText(pack) {
  const sizes = pack.category === ACTS ? [...castsOf(pack).keys()] : [];
  if (!sizes.length || sizes.includes("any")) return "";
  const [low, high] = [Math.min(...sizes), Math.max(...sizes)];
  return low === high ? `${low} ${low === 1 ? "person" : "people"}` : `${low} to ${high} people`;
}

/** The tagged packs of acts that fit one cast: the number of people most of them have entries for, then most entries
 * (scenes/actions.py pack_sizes). The request may still name another number. */
function fitting(packs) {
  const casts = packs.map(castsOf), fits = (cast, size) => cast.has(size) || cast.has("any") || !cast.size;
  const sizes = [...new Set(casts.flatMap((cast) => [...cast.keys()]))].filter((size) => size !== "any");
  const score = (size) => [casts.filter((cast) => fits(cast, size)).length, casts.reduce((sum, cast) => sum + (cast.get(size) || 0), 0)];
  const [best] = sizes.sort((a, b) => score(b)[0] - score(a)[0] || score(b)[1] - score(a)[1] || a - b);
  return best === undefined ? packs : packs.filter((_, index) => fits(casts[index], best));
}

/** What each tag of a request gets: [{ tag, name, text, problem }]; problem marks a tag that names nothing or may have
 * to sit out. Packs of acts and places divide the images evenly, the ones left over going to random tags. */
export function tagShares(catalog, text, amount) {
  const tags = requestTags(catalog, text);
  const found = tags.flatMap(({ packs }) => packs);
  const images = (count) => `${count} ${count === 1 ? "image" : "images"}`;
  return tags.map(({ tag, packs: [pack] }) => {
    if (!pack) return { tag, name: tag, text: "names no pack or category", problem: true };
    const kin = [...new Map(found.filter(({ category }) => category === pack.category).map((item) => [item.id, item])).values()];
    const row = (said, problem = false) => ({ tag, name: pack.name, text: said, problem });
    if (!SHARED.includes(pack.category)) return row(kin.length === 1 ? "every image" : "some images, at random");
    const sharing = pack.category === ACTS ? fitting(kin) : kin;
    if (!sharing.some(({ id }) => id === pack.id)) return row(`may be left out: made for ${castText(pack)}`, true);
    const least = Math.floor(amount / sharing.length);
    return row(amount % sharing.length ? `${least} or ${images(least + 1)}` : images(least));
  });
}

/** The text without a tag, wherever it stands. */
export function removeTag(text, tag) {
  return String(text ?? "").replaceAll(`${tag} `, "").replaceAll(tag, "").replace(/ {2,}/g, " ").trimStart();
}

/** The text with the tag being typed (from its "[" at start to the caret, and on to its "]" when the caret stands inside
 * a finished one) replaced by "[name]" and a space, and where the caret goes: after it. */
export function insertTag(text, start, caret, name) {
  const value = String(text ?? "");
  const rest = value.slice(caret).replace(/^[^[\]\n]*\]/, "");
  const tag = `[${name}]${rest.startsWith(" ") ? "" : " "}`;
  return { text: value.slice(0, start) + tag + rest, caret: start + tag.length };
}

/** What a pack gives each image, in its category's words ("a place"), or "" when the category has none. */
export function tagWords(catalog, pack) {
  return (catalog?.categories || []).find((category) => category.id === pack.category)?.tag_words || "";
}
