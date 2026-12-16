import test from "node:test";
import assert from "node:assert/strict";
import { parseSize, sizeForRatio, snapSide } from "./imageSize.js";

test("an exact size is read from its text; a ratio name is not a size", () => {
  assert.deepEqual(parseSize("1024x1024"), { width: 1024, height: 1024 });
  assert.deepEqual(parseSize(" 832 × 1216 "), { width: 832, height: 1216 });
  assert.deepEqual(parseSize("896X1152"), { width: 896, height: 1152 });
  assert.equal(parseSize("2:3"), null);
  assert.equal(parseSize("Auto"), null);
  assert.equal(parseSize(undefined), null);
});

test("a typed side snaps to the nearest step within the limits", () => {
  assert.equal(snapSide(1000), 1008);
  assert.equal(snapSide("1024"), 1024);
  assert.equal(snapSide(10), 256);
  assert.equal(snapSide(9000), 4096);
  assert.equal(snapSide(""), null);
  assert.equal(snapSide("abc"), null);
});

test("switching a ratio to Custom size starts at about one megapixel in that ratio", () => {
  assert.equal(sizeForRatio("1:1"), "1024x1024");
  assert.equal(sizeForRatio("2:3"), "832x1248");
  assert.equal(sizeForRatio("16:9"), "1360x768");
  assert.equal(sizeForRatio("Auto"), "1024x1024");
});
