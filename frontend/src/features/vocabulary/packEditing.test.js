import test from "node:test";
import assert from "node:assert/strict";
import { catalogForm, editEntry, editGroup, entryCount, newEntries, newGroup, newTags, packFaults, packFile,
  packForm } from "./packEditing.js";

const FILE = {
  name: "Rooms", category: "Spaces", people: 2, words: ["indoors"], always: false,
  groups: [{ group: "attic", words: ["attic", "loft"], shapes: ["wide"],
    entries: ["attic bedroom", { text: "attic hall", people: 3 }] },
  { group: "cellar", words: ["cellar"], entries: ["stone cellar"] }],
};
const PLAIN = { name: "Props", category: "Objects & Props", description: "Things", entries: ["a lamp", "a chair"] };

test("a pack file turns into a form and back unchanged, grouped or plain", () => {
  assert.deepEqual(packFile(packForm(FILE), FILE), FILE);
  assert.deepEqual(packFile(packForm(PLAIN), PLAIN), PLAIN);
  assert.equal(entryCount(packForm(FILE)), 3);
});

test("a reworded entry keeps its own people count, and a group keeps what the editor does not show", () => {
  const form = packForm(FILE), [attic] = form.groups;
  const edited = editGroup(editEntry(form, attic.key, attic.entries[1].key, { text: "  long   attic hall " }), attic.key,
    (group) => ({ name: "loft", entries: [...group.entries, ...newEntries("attic stairs\n\n attic landing ")] }));
  assert.deepEqual(packFile(edited, FILE).groups[0], { group: "loft", words: ["attic", "loft"], shapes: ["wide"],
    entries: ["attic bedroom", { text: "long attic hall", people: 3 }, "attic stairs", "attic landing"] });
  assert.equal(edited.groups[1], form.groups[1], "parts an edit leaves alone are shared");
  assert.deepEqual(packFile(form, FILE), FILE, "the form before the edit is untouched");
});

test("a plain pack becomes grouped with its second group, and cleared fields leave the file", () => {
  const form = { ...packForm(PLAIN), description: " " };
  assert.deepEqual(packFile(form, PLAIN), { name: "Props", category: "Objects & Props", entries: ["a lamp", "a chair"] });
  const second = { ...newGroup(), name: "seats", words: ["seat"], entries: newEntries("a bench") };
  const grouped = editGroup({ ...form, groups: [...form.groups, second] }, form.groups[0].key,
    () => ({ name: "light", words: ["lamp"] }));
  assert.deepEqual(packFile(grouped, PLAIN).groups, [{ group: "light", words: ["lamp"], entries: ["a lamp", "a chair"] },
    { group: "seats", words: ["seat"], entries: ["a bench"] }]);
  assert.equal(packFile(grouped, PLAIN).entries, undefined);
});

test("faults name what the server would refuse, where it is", () => {
  assert.equal(packFaults(packForm(FILE)).total, 0);
  assert.equal(packFaults(packForm(PLAIN)).total, 0, "a plain pack needs no group name or tags");
  const form = packForm({ ...FILE, groups: [
    { group: "attic", words: ["attic"], entries: ["Stone  Cellar", "attic", "attic", " "] },
    { group: "cellar", words: ["cellar"], entries: ["stone cellar"] },
    { group: "Attic", words: ["loft"], entries: ["loft"] }, { group: "hall", words: [], entries: ["hall"] },
    { group: "", words: ["yard"], entries: ["yard"] }, { group: "porch", words: ["porch"], entries: [] }] });
  const faults = packFaults(form);
  assert.deepEqual(Object.values(faults.entries), ["Already in cellar.", "Listed twice in this group.",
    "Listed twice in this group.", "Write something here or remove it.", "Already in attic."]);
  assert.deepEqual(Object.values(faults.groups), ["Another group has this name.", "Another group has this name.",
    "Add at least one tag.", "Give the group a name.", "Add at least one entry."]);
  assert.equal(faults.total, 10);
});

test("tags are added lower case and once, from commas or lines", () => {
  assert.deepEqual(newTags(["indoors"], "Indoors, a  Quiet room,\nhall,, "), ["indoors", "a quiet room", "hall"]);
});

test("a built-in pack reads from the catalog with its groups and people counts", () => {
  const form = catalogForm({ name: "Rooms", description: "Rooms", words: ["indoors"], entries: ["a hall", "a den"],
    people: { "a den": 2 }, groups: [{ name: "big", words: ["hall"], entries: ["a hall"] },
      { name: "small", words: ["den"], entries: ["a den"] }] });
  assert.deepEqual(form.groups.map(({ name, entries }) => [name, entries[0].text, entries[0].people]),
    [["big", "a hall", ""], ["small", "a den", "2"]]);
  assert.equal(catalogForm({ entries: ["a hall"] }).groups[0].name, "");
});
