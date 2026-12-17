// Prompt Variations page logic without React: building requests and taking job results into the saved draft.

import { captureApplies } from "../../shared/workflow/options.js";
import { matchReference } from "./options.js";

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

/** The settings a batch is written with, kept with its results for regenerate, save and Refine. */
export function batchSnapshot(draft) {
  return { reference: draft.reference, reference_target: draft.reference_target, instructions: draft.instructions,
    usage: draft.usage, style: draft.style, capture: effectiveCapture(draft), target: draft.target, length: draft.length,
    locks: draft.usage === "Format only" ? [] : draft.locks, total: draft.count };
}

/** The target a batch's prompts are written for. */
export function outputTarget(settings, matchReference) {
  return settings.target === matchReference ? settings.reference_target || "Generic" : settings.target;
}

/** The job request for a whole batch from the saved draft. */
export function batchRequest(draft, packs) {
  return {
    reference: draft.reference, reference_target: draft.reference_target, instructions: draft.instructions,
    usage: draft.usage, style: draft.style, capture: effectiveCapture(draft), count: draft.count, brainstorm: draft.brainstorm,
    target: draft.target, length: draft.length,
    locks: draft.usage === "Format only" ? [] : draft.locks,
    lists: batchLists(packs, draft.packs, draft.list_text, draft.list_distribution),
  };
}

/**
 * The job request that rewrites one card with the settings its batch was written with, keeping the card's idea and
 * list entries and avoiding the other cards.
 */
export function regenerateRequest(draft, number) {
  const card = draft.results.find((result) => result.number === number);
  const batch = draft.batch || batchSnapshot(draft);
  const { total, ...settings } = batch;
  return {
    ...settings, brainstorm: "Off", lists: [],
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

/** Every written variation, separated by a blank line, for Copy all and Download TXT. */
export function variationsText(results) {
  return results.filter((result) => result.status === "done" && result.prompt.trim())
    .map((result) => result.prompt.trim()).join("\n\n");
}

/** Short progress counts for the results header. */
export function batchCounts(cards) {
  const count = (status) => cards.filter((card) => card.status === status).length;
  return { done: count("done"), failed: count("failed"), stopped: count("stopped"), writing: count("writing"),
    waiting: count("waiting") };
}
