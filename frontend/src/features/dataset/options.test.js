import test from "node:test";
import assert from "node:assert/strict";
import { withRuleLine } from "./options.js";

test("a rule kind button starts a new line of that kind at the end of the rules box", () => {
  assert.equal(withRuleLine("", "MUST"), "MUST: ");
  assert.equal(withRuleLine("MUST: same hairstyle\n\n", "RANDOM"), "MUST: same hairstyle\nRANDOM: ");
  assert.equal(withRuleLine("NEVER: rain", "NEVER"), "NEVER: rain\nNEVER: ");
});
