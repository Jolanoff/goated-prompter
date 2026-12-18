// Prompt Variations page logic without React: building requests and taking job results into the saved draft.

import { captureApplies } from "../../shared/workflow/options.js";
import {
  conceptDefaultLocks, inheritConcept, inheritStructure, keepDetails, matchReference, maxSeed, panelsWhole,
} from "./options.js";

const FINAL = new Set(["done", "failed", "stopped"]);

/** Non-empty trimmed lines of a pasted list. */
export function parseList(text) {
  return String(text || "").split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
}

/** The lists a batch uses: the selected saved packs, then the pasted list when it has entries. */
export function batchLists(packs, selected, listText, listDistribution) {
  const lists = selected.flatMap(({ id, distribution }) => {
    const pack = packs.find((item) => item.id === id);
    return pack ? [{ name: pack.name, description: pack.description, entries: pack.entries, distribution }] : [];
  });
  const pasted = parseList(listText);
  return pasted.length ? [...lists, { name: "Pasted list", description: "", entries: pasted, distribution: listDistribution }] : lists;
}

/** The capture actually used: only a Realistic style the target can render has one. */
function effectiveCapture(draft) {
  return captureApplies(draft.style, outputTarget(draft, matchReference)) ? draft.capture : "Auto";
}

/**
 * The settings a batch is written with, kept with its results for regenerate and save. ``hasImage`` says a source
 * image goes with the batch; the image itself stays in the page, not in the saved settings.
 */
export function batchSnapshot(draft, hasImage = false) {
  const structure = draft.usage === inheritStructure;
  return { reference: draft.reference, reference_target: draft.reference_target, instructions: draft.instructions,
    usage: draft.usage, style: draft.style, capture: effectiveCapture(draft), target: draft.target, length: draft.length,
    locks: structure ? [] : draft.locks, image_locks: structure || !hasImage ? [] : draft.image_locks,
    has_image: hasImage, panels: hasImage ? draft.panels : panelsWhole, colors: draft.colors, total: draft.count };
}

/** The details a mode keeps by default, all from the image when there is one, else from the prompt. */
export function defaultKeep(usage, hasImage) {
  const kept = usage === inheritStructure ? [] : usage === inheritConcept ? conceptDefaultLocks : keepDetails;
  return hasImage ? { locks: [], image_locks: [...kept] } : { locks: [...kept], image_locks: [] };
}

/** Keep or free one detail from one source ("image" or "prompt"); a detail is kept from one source at most. */
export function toggleKeep(draft, detail, source) {
  const field = source === "image" ? "image_locks" : "locks";
  const other = source === "image" ? "locks" : "image_locks";
  const kept = draft[field].includes(detail);
  return { [field]: kept ? draft[field].filter((item) => item !== detail) : [...draft[field], detail],
    [other]: draft[other].filter((item) => item !== detail) };
}

/** Adding or removing the source image moves the kept details to the source that remains. */
export function moveKept(draft, hasImage) {
  const all = [...new Set([...draft.locks, ...draft.image_locks])];
  return hasImage ? { locks: [], image_locks: all } : { locks: all, image_locks: [] };
}

/** The target a batch's prompts are written for. */
export function outputTarget(settings, matchReference) {
  return settings.target === matchReference ? settings.reference_target || "Generic" : settings.target;
}

/** The seed for the next batch, like ComfyUI's control: a new one, the same one, or the last one plus one. */
export function nextBatchSeed(draft, random = Math.random) {
  const seed = Number.isInteger(draft.seed) ? draft.seed : 0;
  if (draft.seed_mode === "Fixed") return seed;
  if (draft.seed_mode === "Increment") return seed >= maxSeed ? 0 : seed + 1;
  return Math.floor(random() * (maxSeed + 1));
}

/** The job request for a whole batch from the saved draft, written with ``seed`` and the source ``image`` if any. */
export function batchRequest(draft, packs, seed, image = null) {
  const { total, has_image: _hasImage, ...settings } = batchSnapshot(draft, !!image);
  return {
    ...settings, count: total, brainstorm: draft.brainstorm, seed, ...(image ? { image: image.data } : {}),
    lists: batchLists(packs, draft.packs, draft.list_text, draft.list_distribution),
  };
}

/**
 * The job request that rewrites one card with the settings its batch was written with, keeping the card's idea and
 * list entries and avoiding the other cards. A batch written from an image needs that image again: null without it.
 */
export function regenerateRequest(draft, number, image = null) {
  const card = draft.results.find((result) => result.number === number);
  const batch = draft.batch || batchSnapshot(draft, !!image);
  const { total, has_image: hasImage, ...settings } = batch;
  if (hasImage && !image) return null;
  return {
    ...settings, brainstorm: "Off", lists: [], ...(hasImage ? { image: image.data } : {}),
    regenerate: {
      number, idea: card?.idea || null, entries: card?.entries || [], total: Math.max(total, number),
      others: draft.results.filter((result) => result.number !== number && result.status === "done" && result.prompt.trim())
        .map((result) => ({ number: result.number, prompt: result.prompt })),
    },
  };
}

function toResult(jobID, item) {
  return { id: `${jobID}-${item.number}`, number: item.number, status: item.status, prompt: item.prompt || "",
    idea: item.idea || null, entries: item.entries || [], similar_to: item.similar_to ?? null, error: item.error ?? null };
}

/**
 * Take the draft's own batch job's finished variations into the draft, in order and once each. Returns a draft patch,
 * or null when nothing is new. Snapshots of any other job are ignored. Cards already taken in keep the user's edits;
 * a card the user deleted does not come back.
 */
export function mergeBatch(draft, job) {
  const result = job?.kind === "variations" ? job.result : null;
  if (!result || result.regenerate || draft.job_id !== job.id) return null;
  const fresh = [];
  for (const item of result.items) {
    if (!FINAL.has(item.status)) break;
    if (item.number > draft.merged) fresh.push(toResult(job.id, item));
  }
  return fresh.length ? { merged: draft.merged + fresh.length, results: [...draft.results, ...fresh] } : null;
}

/**
 * Put a finished regenerate job's variation on the card it was started for (``cardID``). Returns the new results, or
 * null when it did not succeed or that card is gone.
 */
export function applyRegenerate(results, job, cardID) {
  const item = job?.kind === "variations" && job.result?.regenerate ? job.result.items[0] : null;
  if (!item || item.status !== "done" || !results.some((result) => result.id === cardID)) return null;
  return results.map((result) => (result.id === cardID ? toResult(job.id, item) : result));
}

/** The live state of each card while a batch runs: finished cards from the draft, the rest from the job. */
export function batchCards(draft, job, active) {
  const own = active && job?.kind === "variations" && job.id === draft.job_id && job.result && !job.result.regenerate;
  const live = own ? job.result.items : [];
  const taken = new Set(draft.results.map((result) => result.number));
  const pending = live.filter((item) => !FINAL.has(item.status) && !taken.has(item.number))
    .map((item) => ({ ...toResult(job.id, item), pending: true }));
  return [...draft.results, ...pending].sort((a, b) => a.number - b.number);
}

/** Copy all and Download TXT: one written variation per line, as prompt-list nodes read them. */
export function variationsText(results) {
  return results.filter((result) => result.status === "done" && result.prompt.trim())
    .map((result) => result.prompt.replace(/\s*[\r\n]+\s*/g, " ").trim()).join("\n");
}

/** Short progress counts for the results header. */
export function batchCounts(cards) {
  const count = (status) => cards.filter((card) => card.status === status).length;
  return { done: count("done"), failed: count("failed"), stopped: count("stopped"), writing: count("writing"),
    waiting: count("waiting") };
}
