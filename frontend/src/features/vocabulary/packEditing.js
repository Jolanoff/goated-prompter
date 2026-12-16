/** One pack as the editor shows it (its form), and the pack file again from an edited form. Everything the file holds
 * that the editor does not show (a group's worlds, shapes or kinds) stays as it was. The server checks a saved pack
 * like an import; packFaults only names what would stop it, next to where it is.
 *
 * A form is { description, words, people, groups: [{ key, name, words, source, entries: [{ key, text, people }] }] }.
 * A pack of plain entries is one group without a name. Edits return a new form and share every part they leave alone. */

const tidy = (text) => String(text ?? "").trim().replace(/\s+/g, " ");
/** An entry's text as two entries are compared: case and spacing ignored. */
export const sameText = (text) => tidy(text).toLowerCase();
const count = (people) => (people == null ? "" : String(people));
const counted = (people) => (String(people).trim() ? { people: Number(people) } : {});

let made = 0;
const newKey = () => `new-${++made}`;

export function packForm(file) {
  return {
    description: file.description || "", words: file.words || [], people: count(file.people),
    groups: (file.groups || [{ entries: file.entries || [] }]).map((group, at) => ({
      key: `group-${at}`, name: group.group || "", words: group.words || [], source: file.groups ? group : null,
      entries: group.entries.map((entry, index) => ({ key: `group-${at}-${index}`,
        ...(typeof entry === "string" ? { text: entry, people: "" } : { text: entry.text, people: count(entry.people) }) })),
    })),
  };
}

/** The form of a pack as the catalog lists it, to read a built-in pack, whose file the editor never opens. */
export function catalogForm(pack) {
  const needs = (text) => (pack.people?.[text] == null ? text : { text, people: pack.people[text] });
  return packForm({ description: pack.description, words: pack.words, entries: pack.entries.map(needs),
    ...(pack.groups ? { groups: pack.groups.map((group) => ({
      group: group.name, words: group.words, entries: group.entries.map(needs) })) } : {}) });
}

/** Whether the form is saved as named groups; one unnamed group is a pack of plain entries. */
export const isGrouped = (form) => form.groups.length > 1
  || form.groups.some((group) => group.source || group.name.trim() || group.words.length);

export const entryCount = (form) => form.groups.reduce((total, group) => total + group.entries.length, 0);

/** The keys of the entries whose text holds the search text, case ignored. */
export function entriesWith(form, text) {
  const wanted = text.trim().toLowerCase();
  return new Set(form.groups.flatMap((group) => group.entries
    .filter((entry) => entry.text.toLowerCase().includes(wanted)).map((entry) => entry.key)));
}

/** The groups a search shows, each with its entries that hold the search text now or did when it was typed (found:
 * entriesWith at that time), so an entry stays in view while it is reworded. Without a search every entry shows. */
export function searchedGroups(form, text, found) {
  if (!text.trim()) return form.groups.map((group) => ({ group, entries: group.entries }));
  const now = entriesWith(form, text);
  return form.groups.map((group) => ({ group,
    entries: group.entries.filter((entry) => found.has(entry.key) || now.has(entry.key)) }))
    .filter(({ entries }) => entries.length);
}

/** Where the entry with this text is in a form: { group, entry } keys, or null when no entry has it. */
export function entryPlace(form, text) {
  const wanted = sameText(text);
  for (const group of form.groups) {
    const entry = group.entries.find((item) => sameText(item.text) === wanted);
    if (entry) return { group: group.key, entry: entry.key };
  }
  return null;
}

export function packFile(form, file) {
  const { description: _description, words: _words, people: _people, entries: _entries, groups: _groups, ...kept } = file;
  const entries = (group) => group.entries.map(({ text, people }) => (
    String(people).trim() ? { text: tidy(text), ...counted(people) } : tidy(text)));
  return {
    ...kept,
    ...(tidy(form.description) ? { description: tidy(form.description) } : {}),
    ...counted(form.people),
    ...(form.words.length ? { words: form.words } : {}),
    ...(isGrouped(form)
      ? { groups: form.groups.map((group) => ({
          ...group.source, group: tidy(group.name), words: group.words, entries: entries(group) })) }
      : { entries: entries(form.groups[0]) }),
  };
}

/** What stops the pack from being saved, by entry key and by group key: { entries, groups, total }. */
export function packFaults(form) {
  const entries = {}, groups = {}, places = new Map(), names = new Map();
  for (const group of form.groups) {
    names.set(sameText(group.name), (names.get(sameText(group.name)) || 0) + 1);
    for (const entry of group.entries) {
      const text = sameText(entry.text);
      places.set(text, [...(places.get(text) || []), group]);
    }
  }
  for (const group of form.groups) {
    if (isGrouped(form) && !tidy(group.name)) groups[group.key] = "Give the group a name.";
    else if (isGrouped(form) && names.get(sameText(group.name)) > 1) groups[group.key] = "Another group has this name.";
    else if (isGrouped(form) && !group.words.length) groups[group.key] = "Add at least one tag.";
    else if (!group.entries.length) groups[group.key] = "Add at least one entry.";
    for (const entry of group.entries) {
      const at = places.get(sameText(entry.text)), other = at.find((place) => place !== group);
      if (!tidy(entry.text)) entries[entry.key] = "Write something here or remove it.";
      else if (other) entries[entry.key] = `Already in ${tidy(other.name) || "another group"}.`;
      else if (at.length > 1) entries[entry.key] = "Listed twice in this group.";
    }
  }
  return { entries, groups, total: Object.keys(entries).length + Object.keys(groups).length };
}

export const newGroup = () => ({ key: newKey(), name: "", words: [], source: null, entries: [] });

/** New entries from typed or pasted text, one per line. */
export const newEntries = (text) => String(text).split("\n").map(tidy).filter(Boolean)
  .map((line) => ({ key: newKey(), text: line, people: "" }));

/** Tags from typed or pasted text (commas or lines), as the server keeps them: lower case, each once. */
export const newTags = (tags, text) => [...new Set([...tags, ...String(text).split(/[,\n]/).map(sameText).filter(Boolean)])];

export const editGroup = (form, key, patch) => ({ ...form,
  groups: form.groups.map((group) => (group.key === key ? { ...group, ...patch(group) } : group)) });

export const editEntry = (form, groupKey, key, patch) => editGroup(form, groupKey, (group) => ({
  entries: group.entries.map((entry) => (entry.key === key ? { ...entry, ...patch } : entry)) }));
