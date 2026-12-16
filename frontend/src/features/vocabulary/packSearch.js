// Search over the vocabulary, ranked. Every word of the query gives a pack points for each place that says it: the
// pack's own name and tags most, its groups' names and tags next (the weights a run's pack choice uses too,
// goated_prompter/features/vocabulary/retrieval.py best_packs), its description, category and entries least. The
// points add up, a word few packs say counts for more than one many say, and the packs that match most come first.
const PACK_POINTS = 2, GROUP_POINTS = 1, TEXT_POINTS = .5;

// How well a word of the catalog answers a word of the query: the same word, another form of it ("carried" for
// "carrying"), a word still being typed, a word built on it ("dancer" for "dancing", "armchair" for "chair"), and,
// only for a word nothing answers, a likely typing mistake.
const SAME = 1, FORM = .9, START = .75, BUILT = .6, TYPO = .5;
const BUILT_FROM = 4; // letters a word needs before longer words count as built on it
const TYPOS = [[9, 2], [5, 1]]; // a word of at least this many letters may have this many mistakes

// A pack that answers less than this share of what the best one answers is left out: one of two words is too little
// when another pack says both, two of three are not.
const CUT = .6;
const SMALL = new Set("a an and at by for from in of on or the to with".split(" "));

const wordsOf = (text) => String(text ?? "").toLowerCase().match(/[a-z0-9]+/g) || [];

/** What the regular forms of a word share: "carry", "carries", "carried" and "carrying"; "celebrate" and "celebration". */
function wordForm(word) {
  const whole = word.replace(/(?<=[^aeiou])(?:ies|ied)$/, "y").replace(/(?<=[^s])s$/, "");
  const start = whole.replace(/(?:ing|ion|ed|e)$/, "").replace(/([^aeiou])\1$/, "$1");
  return start.length > 2 && /[aeiouy]/.test(start) ? start : word;
}

/** The fewest letters to add, drop, change or swap with the next one to turn a word into the other, or more than most
 * when it takes more. */
function mistakes(word, other, most) {
  if (Math.abs(word.length - other.length) > most) return most + 1;
  let before = [], last = Array.from({ length: other.length + 1 }, (_, index) => index);
  for (let row = 1; row <= word.length; row += 1) {
    const next = [row];
    for (let column = 1; column <= other.length; column += 1) {
      const same = word[row - 1] === other[column - 1];
      next[column] = Math.min(last[column] + 1, next[column - 1] + 1, last[column - 1] + (same ? 0 : 1));
      if (row > 1 && column > 1 && word[row - 1] === other[column - 2] && word[row - 2] === other[column - 1]) {
        next[column] = Math.min(next[column], before[column - 2] + 1);
      }
    }
    [before, last] = [last, next];
  }
  return last[other.length];
}

/** A pack's texts with their points: { points, words, group, entry }. A name or tag of several words is also found
 * written as one ("slow dance", "slowdance"). */
function textsOf(pack) {
  const named = (text) => {
    const words = wordsOf(text);
    return [...words, ...words.slice(1).map((word, index) => words[index] + word)];
  };
  const groups = pack.groups || [];
  const groupOf = new Map(groups.flatMap((group) => group.entries.map((entry) => [entry, group])));
  return [
    ...[pack.name, ...(pack.words || [])].map((text) => ({ points: PACK_POINTS, words: named(text) })),
    ...groups.flatMap((group) => [group.name, ...group.words].map((text) => ({ points: GROUP_POINTS, words: named(text), group }))),
    ...[pack.category, pack.description].map((text) => ({ points: TEXT_POINTS, words: wordsOf(text) })),
    ...pack.entries.map((entry) => ({ points: TEXT_POINTS, words: wordsOf(entry), group: groupOf.get(entry), entry: true })),
  ];
}

const indexes = new WeakMap(); // the catalog is searched on every key pressed, and read once
function indexOf(catalog) {
  if (!indexes.has(catalog)) {
    const rows = catalog.packs.map((pack) => ({ pack, texts: textsOf(pack) }));
    const known = new Map(rows.flatMap(({ texts }) => texts.flatMap(({ words }) => words)).map((word) => [word, wordForm(word)]));
    indexes.set(catalog, { rows, known });
  }
  return indexes.get(catalog);
}

/** Map of the catalog's words that answer one word of the query to how well they do. */
function answers(word, known) {
  const form = wordForm(word), found = new Map();
  for (const [other, otherForm] of known) {
    const built = (form.length >= BUILT_FROM && other.startsWith(form))
      || (word.length >= BUILT_FROM && other.endsWith(word) && known.has(other.slice(0, -word.length)));
    const fit = other === word ? SAME : otherForm === form ? FORM : other.startsWith(word) ? START : built ? BUILT : 0;
    if (fit) found.set(other, fit);
  }
  const most = TYPOS.find(([letters]) => word.length >= letters)?.[1];
  if (found.size || !most) return found;
  const near = [...known.keys()].map((other) => [other, mistakes(word, other, most)]).filter(([, count]) => count <= most);
  const fewest = Math.min(...near.map(([, count]) => count));
  return new Map(near.filter(([, count]) => count === fewest).map(([other]) => [other, TYPO]));
}

/** The words of the query to look for; two that the catalog writes as one ("arm chair") also count as that one. */
function asked(query, known) {
  const typed = wordsOf(query), telling = typed.filter((word) => !SMALL.has(word));
  const words = telling.length ? telling : typed;
  return words.map((word, index) => {
    const found = answers(word, known);
    for (const joined of [(words[index - 1] || "") + word, word + (words[index + 1] || "")]) {
      if (joined !== word && known.has(joined)) found.set(joined, SAME);
    }
    return found;
  });
}

const best = (texts, found) => Math.max(0, ...texts.map(({ words }) => Math.max(0, ...words.map((word) => found.get(word) || 0))));

/** The packs that answer a query, those that answer the most of its words first, then by score:
 * [{ pack, score, own, groups: [{ group, score }] }], own telling whether the pack's own name or tags say any, groups being the
 * ones whose own names, tags or entries answer it, best first and without the ones far behind (CUT). Packs that score the same: the one with more entries
 * that answer, then by name. category: only the packs of that one. */
export function searchCatalog(catalog, query, category = "") {
  if (!catalog?.packs || !wordsOf(query).length) return [];
  const { rows, known } = indexOf(catalog);
  const wanted = asked(query, known);
  const answered = rows.map((row) => ({ ...row, hits: row.texts.map((text) => wanted.map((found) => best([text], found))) }));
  const rarity = wanted.map((_, word) => Math.log(1 + rows.length
    / Math.max(1, answered.filter(({ hits }) => hits.some((hit) => hit[word])).length)));
  const top = (hits, word) => Math.max(0, ...hits.map((hit) => hit[word]));
  const points = (texts, hits) => rarity.reduce((sum, rare, word) => sum + rare * [PACK_POINTS, GROUP_POINTS, TEXT_POINTS]
    .reduce((all, level) => all + level * top(hits.filter((_, index) => texts[index].points === level), word), 0), 0);
  const together = (hits) => Math.max(0, ...hits.map((hit) => hit.filter(Boolean).length - 1)); // words one text says at once
  const results = answered.filter(({ pack }) => !category || pack.category === category).map(({ pack, texts, hits }) => {
    const scored = (pack.groups || []).map((group) => {
      const own = texts.map((text, index) => [text, hits[index]]).filter(([text]) => text.group === group);
      const ownHits = own.map(([, hit]) => hit);
      return { group, score: points(own.map(([text]) => text), ownHits) + together(ownHits) };
    }).sort((a, b) => b.score - a.score);
    const groups = scored.filter(({ score }) => score > 0 && score >= scored[0].score * CUT);
    const own = hits.some((hit, index) => texts[index].points === PACK_POINTS && hit.some(Boolean));
    return { pack, groups, own, words: rarity.filter((_, word) => top(hits, word)).length, score: points(texts, hits) + together(hits),
      said: rarity.reduce((sum, rare, word) => sum + rare * top(hits, word), 0),
      entries: hits.filter((hit, index) => texts[index].entry && hit.some(Boolean)).length };
  });
  const most = Math.max(0, ...results.map(({ said }) => said));
  return results.filter(({ said }) => said > 0 && said >= most * CUT)
    .sort((a, b) => b.words - a.words || b.score - a.score || b.entries - a.entries || a.pack.name.localeCompare(b.pack.name))
    .map(({ pack, score, own, groups }) => ({ pack, score, own, groups }));
}

/** The packs a search and category filter show: the best match first (searchCatalog), all in the catalog's order without
 * a query. */
export function searchPacks(catalog, query = "", category = "") {
  return wordsOf(query).length ? searchCatalog(catalog, query, category).map(({ pack }) => pack)
    : (catalog?.packs || []).filter((pack) => !category || pack.category === category);
}
