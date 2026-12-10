import test from "node:test";
import assert from "node:assert/strict";
import { finishedRender, galleryCount, keptAndRejected, keptPosition, reasonCounts, rejectedEntries, runLabel, stepPosition,
  viewerImages, visibleRuns } from "./gallery.js";

const run = (count, created_at = "2026-11-30T15:30:12+00:00") => ({ id: "20261130-153012-a1b2", created_at,
  images: Array.from({ length: count }, (_, index) => ({ index, prompt: `A reader in a chair ${index}.` })) });

test("the gallery counts every job's images", () => {
  assert.equal(galleryCount({ runs: [run(2), run(3)] }), 5);
  assert.equal(galleryCount({ runs: [] }), 0);
  assert.equal(galleryCount(null), 0);
});

test("a job's heading names when it was saved and how many images it has", () => {
  const options = { locale: "en-GB", timeZone: "UTC" };
  assert.equal(runLabel(run(12), options), "30 Nov 2026, 15:30 · 12 images");
  assert.equal(runLabel(run(1), options), "30 Nov 2026, 15:30 · 1 image");
  assert.equal(runLabel(run(2, "not a date"), options), "20261130-153012-a1b2 · 2 images");
});

test("only a finished ComfyUI job asks the gallery to reload", () => {
  assert.equal(finishedRender({ id: "j1", kind: "comfyui", status: "succeeded" }), "j1");
  assert.equal(finishedRender({ id: "j2", kind: "comfyui", status: "running" }), "");
  assert.equal(finishedRender({ id: "j3", kind: "dataset_generation", status: "succeeded" }), "");
  assert.equal(finishedRender(null), "");
});

const reviewed = {
  reasons: ["Anatomy", "Placement", "Other"],
  runs: [
    { id: "r2", created_at: "", images: [
      { index: 0, rejected: ["Anatomy"], details: { entries: { "Actions & Poses": "two people lean on a rail", Place: "a pier" } } },
      { index: 1, rejected: null, details: { entries: { "Actions & Poses": "two people lean on a rail", Place: "a porch" } } },
    ] },
    { id: "r1", created_at: "", images: [
      { index: 0, rejected: ["Anatomy", "Placement"], details: { entries: { Place: "a pier" } } },
      { index: 1, rejected: [], details: null },
      { index: 2, rejected: null },
    ] },
  ],
};

test("kept and rejected images are counted apart", () => {
  assert.deepEqual(keptAndRejected(reviewed), { kept: 2, rejected: 3 });
  assert.deepEqual(keptAndRejected(null), { kept: 0, rejected: 0 });
});

test("each view shows its own images; one rejected while the kept view is open stays there", () => {
  const ids = (runs) => runs.map((run) => [run.id, run.images.map((image) => image.index)]);
  assert.deepEqual(ids(visibleRuns(reviewed, "kept")), [["r2", [1]], ["r1", [2]]]);
  assert.deepEqual(ids(visibleRuns(reviewed, "kept", new Set(["r1/1"]))), [["r2", [1]], ["r1", [1, 2]]]);
  assert.deepEqual(ids(visibleRuns(reviewed, "rejected")), [["r2", [0]], ["r1", [0, 1]]]);
});

test("the entries behind rejected images are ranked by how many of their images were rejected", () => {
  assert.deepEqual(rejectedEntries(reviewed), [
    { category: "Place", entry: "a pier", rejected: 2, total: 2 },
    { category: "Actions & Poses", entry: "two people lean on a rail", rejected: 1, total: 2 },
  ]);
  assert.deepEqual(rejectedEntries(reviewed, 1).length, 1);
  assert.deepEqual(rejectedEntries({ runs: [] }), []);
});

test("reasons are counted in the gallery's own order", () => {
  assert.deepEqual(reasonCounts(reviewed), [["Anatomy", 2], ["Placement", 1]]);
});

test("the viewer lists the shown images in order across runs", () => {
  const first = { id: "20261130-153012-a1b2", images: [{ index: 0 }, { index: 2 }] };
  const second = { id: "20261201-090000-c3d4", images: [{ index: 1 }] };
  assert.deepEqual(viewerImages([first, second]).map((item) => item.key),
    ["20261130-153012-a1b2/0", "20261130-153012-a1b2/2", "20261201-090000-c3d4/1"]);
  assert.deepEqual(viewerImages([]), []);
});

test("the viewer's arrows wrap around at both ends", () => {
  assert.equal(stepPosition(0, 1, 3), 1);
  assert.equal(stepPosition(2, 1, 3), 0);
  assert.equal(stepPosition(0, -1, 3), 2);
  assert.equal(stepPosition(0, 1, 0), null);
});

test("after a delete the viewer stays in place, or moves to the last image, or closes", () => {
  assert.equal(keptPosition(1, 4), 1);
  assert.equal(keptPosition(3, 3), 2);
  assert.equal(keptPosition(0, 0), null);
  assert.equal(keptPosition(null, 3), null);
});
