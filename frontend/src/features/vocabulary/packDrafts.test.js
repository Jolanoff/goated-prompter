import test from "node:test";
import assert from "node:assert/strict";
import { isUnsaved, packDrafts } from "./packDrafts.js";

const FILE = { name: "Rooms", category: "Spaces", entries: ["a hall"] };
const describe = (text, step) => ({ type: "changed", id: "rooms", step, edit: (form) => ({ ...form, description: text }) });
const run = (...actions) => actions.reduce(packDrafts, {});
const opened = { type: "opened", id: "rooms", file: FILE };

test("typing in one field is one change; every change can be undone or all discarded", () => {
  const state = run(opened, describe("a", "description"), describe("ab", "description"), describe("x"), describe("y"));
  assert.equal(state.rooms.past.length, 3);
  const undone = packDrafts(packDrafts(state, { type: "undone", id: "rooms" }), { type: "undone", id: "rooms" });
  assert.equal(undone.rooms.form.description, "ab");
  const clean = packDrafts(undone, { type: "undone", id: "rooms" });
  assert.deepEqual([clean.rooms.form.description, isUnsaved(clean.rooms)], ["", false]);
  assert.equal(packDrafts(clean, { type: "undone", id: "rooms" }), clean);
  assert.equal(packDrafts(state, { type: "discarded", id: "rooms" }).rooms.form.description, "");
});

test("a pack with unsaved changes is neither reopened nor closed, except when its file was replaced", () => {
  const state = run(opened, { type: "opened", id: "props", file: FILE }, describe("mine"));
  assert.equal(packDrafts(state, opened), state);
  assert.deepEqual(Object.keys(packDrafts(state, { type: "closed" })), ["rooms"]);
  assert.deepEqual(packDrafts(state, { type: "closed", ids: ["rooms"] }), {});
});

test("saving clears the changes that were sent and keeps the ones made meanwhile", () => {
  const state = run(opened, describe("sent")), sent = state.rooms.form;
  const saved = { type: "saved", id: "rooms", file: { ...FILE, description: "sent" }, form: sent };
  assert.equal(isUnsaved(packDrafts(state, saved).rooms), false);
  const later = packDrafts(packDrafts(state, describe("later")), saved);
  assert.deepEqual([later.rooms.past.length, later.rooms.form.description], [1, "later"]);
  assert.equal(packDrafts(later, { type: "undone", id: "rooms" }).rooms.form.description, "sent");
});
