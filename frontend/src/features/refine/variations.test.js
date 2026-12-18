import test from "node:test";
import assert from "node:assert/strict";
import {
  changeRequested, conceptDefaultLocks, inheritConcept, inheritStructure, instructionLabels, keepDetails,
} from "./options.js";
import {
  applyRegenerate, batchCards, batchLists, batchRequest, batchSnapshot, defaultKeep, mergeBatch, moveKept, outputTarget,
  parseList, nextBatchSeed, regenerateRequest, toggleKeep, variationsText,
} from "./variations.js";

const draft = (patch = {}) => ({
  reference: "A reader in a chair.", reference_target: "Krea 2", instructions: "Different rooms.", usage: inheritConcept,
  style: "Auto", capture: "Auto",
  count: 3, brainstorm: "Auto", target: "Match reference", length: "Inherit", locks: ["lighting"], image_locks: [],
  panels: "Each panel, right to left", colors: "Natural",
  packs: [], list_text: "", list_distribution: "Ordered", job_id: null, merged: 0, results: [], ...patch,
});
const picture = { data: "data:image/png;base64,AAAA", name: "page.png" };

test("an image goes with the batch and its kept details; without it the image settings fall away", () => {
  const withImage = batchRequest(draft({ locks: [], image_locks: ["identity"] }), [], 1, picture);
  assert.deepEqual([withImage.image, withImage.image_locks, withImage.panels], [picture.data, ["identity"], "Each panel, right to left"]);
  assert.equal("has_image" in withImage, false);
  const plain = batchRequest(draft({ image_locks: ["identity"] }), [], 1);
  assert.deepEqual([plain.image, plain.image_locks, plain.panels], [undefined, [], "Whole image"]);
});

test("a batch written from an image regenerates only with the image", () => {
  const later = draft({ batch: batchSnapshot(draft(), true), results: [item(1, "done")] });
  assert.equal(regenerateRequest(later, 1), null);
  assert.equal(regenerateRequest(later, 1, picture).image, picture.data);
});

test("each mode keeps its default details from the image when there is one", () => {
  assert.deepEqual(defaultKeep(changeRequested, true), { locks: [], image_locks: keepDetails });
  assert.deepEqual(defaultKeep(inheritConcept, false), { locks: conceptDefaultLocks, image_locks: [] });
  assert.deepEqual(defaultKeep(inheritStructure, true), { locks: [], image_locks: [] });
});

test("a detail is kept from one source, and kept details follow the image in and out", () => {
  const current = draft({ locks: ["pose"], image_locks: ["identity"] });
  assert.deepEqual(toggleKeep(current, "pose", "image"), { image_locks: ["identity", "pose"], locks: [] });
  assert.deepEqual(toggleKeep(current, "identity", "image"), { image_locks: [], locks: ["pose"] });
  assert.deepEqual(moveKept(current, false), { locks: ["pose", "identity"], image_locks: [] });
  assert.deepEqual(moveKept(current, true), { locks: [], image_locks: ["pose", "identity"] });
});
const item = (number, status, prompt = `prompt ${number}`) => ({ number, status, prompt, idea: null, entries: [],
  similar_to: null, error: null });
const job = (items, extra = {}) => ({ id: "job1", kind: "variations", result: { items, regenerate: false, ...extra } });

test("pasted lists keep only non-empty trimmed lines", () => {
  assert.deepEqual(parseList(" attic \n\n porch\r\n"), ["attic", "porch"]);
});

test("a batch uses the selected packs in order, then the pasted list", () => {
  const packs = [{ id: "a", name: "Rooms", description: "Where", entries: ["attic"] }];
  const lists = batchLists(packs, [{ id: "a", distribution: "Random" }, { id: "gone", distribution: "Ordered" }], "x\ny", "Shuffle");
  assert.deepEqual(lists, [
    { name: "Rooms", description: "Where", entries: ["attic"], distribution: "Random" },
    { name: "Pasted list", description: "", entries: ["x", "y"], distribution: "Shuffle" },
  ]);
});

test("the chosen style and capture are sent and kept with the batch for regenerate", () => {
  const styled = draft({ style: "Realistic", capture: "Analog film", instructions: "" });
  assert.deepEqual([batchRequest(styled, []).style, batchRequest(styled, []).capture], ["Realistic", "Analog film"]);
  const later = { ...styled, batch: batchSnapshot(styled), style: "Anime", capture: "Auto", results: [item(1, "done")] };
  const request = regenerateRequest(later, 1);
  assert.deepEqual([request.style, request.capture], ["Realistic", "Analog film"]);
});

test("the next batch seed is kept, increased by one or redrawn, and sent with the batch only", () => {
  assert.equal(nextBatchSeed({ seed: 41, seed_mode: "Fixed" }), 41);
  assert.equal(nextBatchSeed({ seed: 41, seed_mode: "Increment" }), 42);
  assert.equal(nextBatchSeed({ seed: 4294967295, seed_mode: "Increment" }), 0);
  assert.equal(nextBatchSeed({ seed: 41, seed_mode: "Randomize" }, () => 0.5), 2147483648);
  assert.equal(batchRequest(draft(), [], 7).seed, 7);
  const later = draft({ batch: batchSnapshot(draft()), results: [item(1, "done")] });
  assert.equal(regenerateRequest(later, 1).seed, undefined);
});

test("a capture that does not apply is sent as Auto", () => {
  assert.equal(batchRequest(draft({ style: "Anime", capture: "Analog film" }), []).capture, "Auto");
  assert.equal(batchRequest(draft({ style: "Realistic", capture: "Analog film", target: "Anima" }), []).capture, "Auto");
});

test("a batch saved before Style existed regenerates with the reference's own look", () => {
  const { style: _style, capture: _capture, ...legacy } = batchSnapshot(draft());
  const request = regenerateRequest(draft({ batch: legacy, results: [item(1, "done")] }), 1);
  assert.equal(request.style, undefined);
});

test("the selected reference usage and its allowed locks survive regeneration", () => {
  for (const [usage, locks] of [[inheritStructure, []], [inheritConcept, ["lighting"]], [changeRequested, ["lighting"]]]) {
    const form = draft({ usage });
    const later = draft({ batch: batchSnapshot(form), results: [item(1, "done")] });
    for (const request of [batchRequest(form, []), regenerateRequest(later, 1)]) {
      assert.equal(request.usage, usage);
      assert.deepEqual(request.locks, locks);
    }
  }
});

test("advanced instructions use the same names as the mode selector", () => {
  assert.equal(instructionLabels.format_only, "New scenes");
  assert.equal(instructionLabels.same_concept, "New shots");
  assert.equal(instructionLabels.change_only, "Recreate it");
});

test("finished variations are taken in once, in order, keeping edits and deletions", () => {
  const first = mergeBatch(draft({ job_id: "job1" }), job([item(1, "done"), item(2, "writing"), item(3, "waiting")]));
  assert.equal(first.merged, 1);
  assert.deepEqual(first.results.map((result) => result.number), [1]);
  const edited = draft({ job_id: "job1", ...first, results: [{ ...first.results[0], prompt: "my edit" }] });
  assert.equal(mergeBatch(edited, job([item(1, "done"), item(2, "writing"), item(3, "waiting")])), null);
  const later = mergeBatch(edited, job([item(1, "done"), item(2, "failed"), item(3, "done")]));
  assert.deepEqual(later.results.map((result) => [result.number, result.status, result.prompt]),
    [[1, "done", "my edit"], [2, "failed", "prompt 2"], [3, "done", "prompt 3"]]);
  const deleted = draft({ ...later, results: later.results.filter((result) => result.number !== 2) });
  assert.equal(mergeBatch(deleted, job([item(1, "done"), item(2, "failed"), item(3, "done")])), null);
});

test("only the draft's own batch is taken in; other jobs never replace its results", () => {
  const current = draft({ job_id: "new", merged: 1, results: [{ ...item(1, "done"), id: "new-1" }] });
  assert.equal(mergeBatch(current, job([item(1, "done"), item(2, "done")])), null);
  assert.equal(mergeBatch(draft(), job([item(1, "done")])), null);
});

test("cancelled batches keep finished cards and mark the rest as not written", () => {
  const merged = mergeBatch(draft({ job_id: "job1" }), job([item(1, "done"), item(2, "stopped", ""), item(3, "stopped", "")]));
  assert.deepEqual(merged.results.map((result) => result.status), ["done", "stopped", "stopped"]);
});

test("a regenerate job replaces only the card it was started for, and only when it succeeded", () => {
  const results = [{ ...item(1, "done"), id: "a" }, { ...item(2, "failed", ""), id: "b" }];
  const done = applyRegenerate(results, job([item(2, "done", "new text")], { regenerate: true }), "b");
  assert.deepEqual(done.map((result) => result.prompt), ["prompt 1", "new text"]);
  assert.equal(applyRegenerate(results, job([item(2, "failed", "")], { regenerate: true }), "b"), null);
  assert.equal(applyRegenerate(results, job([item(2, "done")], { regenerate: true }), "gone"), null);
  assert.equal(mergeBatch(draft({ job_id: "job1" }), job([item(2, "done")], { regenerate: true })), null);
});

test("regenerate uses the batch's own settings, keeps the card's idea and entries and sends the other cards", () => {
  const entries = [{ name: "Rooms", description: "", entry: "attic" }];
  const batch = batchSnapshot(draft({ count: 5 }));
  const edited = draft({ reference: "A different reference.", target: "Z-Image", batch, results: [
    { ...item(1, "done"), idea: "A library", entries }, item(2, "done"), item(3, "failed", ""),
  ] });
  const request = regenerateRequest(edited, 1);
  assert.equal(request.reference, "A reader in a chair.");
  assert.equal(request.target, "Match reference");
  assert.deepEqual(request.regenerate, { number: 1, idea: "A library", entries, total: 5,
    others: [{ number: 2, prompt: "prompt 2" }] });
  assert.deepEqual(request.lists, []);
  assert.equal(outputTarget(edited.batch, "Match reference"), "Krea 2");
});

test("cards show live progress for variations not yet taken in", () => {
  const saved = draft({ job_id: "job1", merged: 1, results: [{ ...item(1, "done"), id: "job1-1" }] });
  const cards = batchCards(saved, job([item(1, "done"), item(2, "writing"), item(3, "waiting")]), true);
  assert.deepEqual(cards.map((card) => [card.number, card.status, !!card.pending]), [[1, "done", false], [2, "writing", true], [3, "waiting", true]]);
  assert.deepEqual(batchCards(saved, job([item(2, "writing")]), false).map((card) => card.number), [1]);
});

test("copy all puts one written variation on each line", () => {
  assert.equal(variationsText([item(1, "done", " a "), item(2, "failed", ""), item(3, "done", "b")]), "a\nb");
  assert.equal(variationsText([item(1, "done", "first line\n\nsecond line"), item(2, "done", "c")]),
    "first line second line\nc");
});
