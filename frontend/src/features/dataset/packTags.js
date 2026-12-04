// Vocabulary packs tagged in the Dataset request: "[Pack name]" uses the whole pack for the run, and each image is dealt
// its own entry from it. The server reads tags the same way (goated_prompter/features/dataset/v2/pack_tags.py).

const tagPattern = /\[([^[\]\n]{1,120})\]/g;

/** A name as tags compare it, like the server's slot_key: case, spaces, hyphens and other marks ignored, "&" read as
 * "and", so a pack's file name ("Everyday-Places") works as well as its name ("Everyday Places"). */
export function tagKey(name) {
  return String(name).toLowerCase().replaceAll("&", "and").replace(/[^a-z0-9]/g, "");
}

const fileName = (pack) => pack.id.split("/").pop();
const names = (pack) => [tagKey(pack.name), tagKey(fileName(pack))];

/** Every [tag] in the text, once each and in order, with the packs it names: [{ tag, packs }]; no packs when the tag
 * names none. */
export function requestTags(catalog, text) {
  const tags = [...new Set([...String(text ?? "").matchAll(tagPattern)].map((match) => match[0]))];
  return tags.map((tag) => ({ tag, packs: (catalog?.packs || []).filter((pack) => names(pack).includes(tagKey(tag))) }));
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

/** The packs a typed query suggests, best first: name starts with it, then file name, then name or category contains
 * it; at most limit. An empty query lists every pack by category and name. */
export function tagSuggestions(catalog, query, limit = 12) {
  const key = tagKey(query);
  const rank = (pack) => {
    const [name, file] = names(pack);
    if (!key) return 0;
    return name.startsWith(key) ? 0 : file.startsWith(key) ? 1 : name.includes(key) ? 2 : file.includes(key) ? 3
      : tagKey(pack.category).includes(key) ? 4 : -1;
  };
  return (catalog?.packs || []).map((pack) => [rank(pack), pack]).filter(([score]) => score >= 0)
    .sort(([a, first], [b, second]) => a - b || first.category.localeCompare(second.category)
      || first.name.localeCompare(second.name))
    .slice(0, limit).map(([, pack]) => pack);
}

/** The text with the tag being typed (from its "[" at start to the caret, and a "]" right after the caret) replaced by
 * "[name]" and a space, and where the caret goes: after it. */
export function insertTag(text, start, caret, name) {
  const value = String(text ?? "");
  const rest = value.slice(caret).replace(/^\]/, "");
  const tag = `[${name}]${rest.startsWith(" ") ? "" : " "}`;
  return { text: value.slice(0, start) + tag + rest, caret: start + tag.length };
}

/** What a pack gives each image, in its category's words ("a place"), or "" when the category has none. */
export function tagWords(catalog, pack) {
  return (catalog?.categories || []).find((category) => category.id === pack.category)?.tag_words || "";
}
