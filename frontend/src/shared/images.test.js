import test from "node:test";
import assert from "node:assert/strict";
import { pastedImage } from "./images.js";

const clipboard = (files, text = "") => ({ files, getData: (type) => (type === "text/plain" ? text : "") });
const png = (name = "image.png") => new File(["x"], name, { type: "image/png" });

test("a pasted screenshot is an image with a readable name", () => {
  const file = pastedImage(clipboard([png()]), { tagName: "BODY" });
  assert.equal(file.type, "image/png");
  assert.match(file.name, /^Pasted image .+\.png$/);
  assert.equal(pastedImage(clipboard([png("page.png")]), null).name, "page.png");
});

test("text pastes into text fields stay text, and other files are not images", () => {
  assert.equal(pastedImage(clipboard([png()], "words"), { tagName: "TEXTAREA" }), null);
  assert.ok(pastedImage(clipboard([png()]), { tagName: "TEXTAREA" }));
  assert.equal(pastedImage(clipboard([new File(["x"], "notes.txt", { type: "text/plain" })]), null), null);
  assert.equal(pastedImage(clipboard([]), null), null);
});
