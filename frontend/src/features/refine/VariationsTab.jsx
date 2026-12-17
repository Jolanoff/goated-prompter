import { useEffect, useState } from "react";
import { Layers } from "lucide-react";
import { ui } from "../../ui.js";
import { activeJobStatuses } from "../../useJobPolling.js";
import { DetailLocks } from "../../shared/workflow/WorkflowControls.jsx";
import { captureApplies, styleChoices, styleFamily, subStyleChoices, unsupportedStyles } from "../../shared/workflow/options.js";
import AdvancedInstructions from "./AdvancedInstructions.jsx";
import PackPicker from "./PackPicker.jsx";
import SavedPromptPicker from "./SavedPromptPicker.jsx";
import VariationResults from "./VariationResults.jsx";
import { usePacks } from "./usePacks.js";
import {
  brainstormModes, changeRequested, inheritLength, inheritStructure, matchReference, maxListsPerBatch, maxVariations, referenceUsages,
} from "./options.js";
import {
  applyRegenerate, batchCards, batchLists, batchRequest, batchSnapshot, mergeBatch, outputTarget, regenerateRequest,
  variationsText,
} from "./variations.js";

function downloadText(text, name) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

/** Refine › Variations: one reference prompt and instructions in, many variations out. */
export default function VariationsTab({ preferences, job, disabled, canGenerate, targets, lengths, inputs, onGenerate,
  onCopy, onSavePrompt, canSavePrompt, onRefine, builderPrompt, savedPrompts }) {
  const draft = preferences.draft;
  const update = preferences.update;
  const library = usePacks();
  const [importing, setImporting] = useState(false);
  const own = job?.kind === "variations" ? job : null;
  const running = !!own && activeJobStatuses.includes(own.status);
  const batchRunning = running && own.id === draft.job_id && !own.result?.regenerate;
  // The card a regenerate rewrites; saved with the draft so a reload keeps it locked until its job ends.
  const regenerating = draft.regenerating;

  useEffect(() => {
    if (own?.result && !own.result.regenerate) {
      const patch = mergeBatch(draft, own);
      if (patch) update(patch);
    }
    if (!regenerating?.job_id) return;
    if (own?.id === regenerating.job_id && !activeJobStatuses.includes(own.status)) {
      const results = applyRegenerate(draft.results, own, regenerating.card_id);
      update({ regenerating: null, ...(results ? { results } : {}) });
    } else if (own?.id !== regenerating.job_id && !running) {
      update({ regenerating: null });  // its job is gone, for example after a reload once it finished
    }
  }, [own, draft, update, regenerating, running]);

  const written = outputTarget(draft.batch || draft, matchReference);
  const cards = batchCards(draft, own, batchRunning);
  const missingPacks = draft.packs.filter((choice) => !library.packs.some((pack) => pack.id === choice.id));
  const listCount = batchLists(library.packs, draft.packs, draft.list_text, draft.list_distribution).length;
  const packsReady = !library.busy && (!draft.packs.length || (library.loaded && !missingPacks.length));
  // The target the look is written for: it decides which styles are offered (Anima draws no photographs).
  const lookTarget = outputTarget(draft, matchReference);
  const subStyles = subStyleChoices(inputs.style[0], draft.style);
  const realistic = captureApplies(draft.style, lookTarget);
  const structureOnly = draft.usage === inheritStructure;
  // A chosen style is a request of its own, so the instructions may stay empty.
  const asked = draft.instructions.trim() || draft.style !== "Auto";
  const ready = canGenerate && draft.reference.trim() && asked && !disabled && packsReady
    && listCount <= maxListsPerBatch;
  const setResults = (results) => update({ results });

  // A style the target cannot render goes back to Auto.
  useEffect(() => {
    if ((unsupportedStyles[lookTarget] || []).includes(styleFamily(draft.style))) update({ style: "Auto" });
  }, [lookTarget, draft.style, update]);

  async function generate() {
    const done = draft.results.filter((result) => result.status === "done").length;
    if (done && !window.confirm(`Start a new batch? The ${done} current variations are replaced. Save any you want to keep first.`)) return;
    const started = await onGenerate("variations", batchRequest(draft, library.packs));
    if (started?.id) update({ job_id: started.id, merged: 0, results: [], batch: batchSnapshot(draft) });
  }

  async function regenerate(number) {
    const card = draft.results.find((result) => result.number === number);
    if (!card) return;
    // Lock the card before the request, so no edit made while it starts can be overwritten.
    update({ regenerating: { job_id: null, card_id: card.id, number } });
    const started = await onGenerate("variations", regenerateRequest(draft, number));
    update({ regenerating: started?.id ? { job_id: started.id, card_id: card.id, number } : null });
  }

  return <div className={ui.workspaceGrid}>
    <div className={ui.column}>
      <section className={`${ui.panel} flex flex-col gap-3.5`}>
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <h2 className="font-display text-base font-bold">Reference prompt</h2>
          <div className="flex flex-wrap gap-2">
            <button className={ui.button} disabled={disabled || !builderPrompt?.prompt?.trim()}
              onClick={() => update({ reference: builderPrompt.prompt, reference_target: builderPrompt.target || null })}>Import from Builder</button>
            <button className={ui.button} disabled={disabled} onClick={() => setImporting(true)}>Import saved prompt</button>
          </div>
        </div>
        <label className={ui.field}><span className="sr-only">Reference prompt</span>
          <textarea className={`${ui.notesInput} min-h-44`} value={draft.reference} disabled={disabled} maxLength={100000}
            placeholder="Paste one genuinely good prompt: from Civitai, Builder, Saved Prompts or your own."
            onChange={(event) => update({ reference: event.target.value })} />
        </label>
        <div className="flex flex-wrap items-center gap-2.5">
          <label className="flex items-center gap-2 text-xs text-muted">Written for
            <select className={`${ui.select} h-9 w-auto`} aria-label="Reference target" value={draft.reference_target || ""}
              disabled={disabled} onChange={(event) => update({ reference_target: event.target.value || null })}>
              <option value="">Not set</option>
              {targets.map((target) => <option key={target}>{target}</option>)}
            </select>
          </label>
          <span className="text-xs text-muted">Locked while generating. Results never replace it.</span>
        </div>
      </section>

      <section className={`${ui.panel} flex flex-col gap-4`}>
        <h2 className="font-display text-base font-bold">What should change?</h2>
        <label className={ui.field}><span>Instructions</span>
          <textarea className={ui.notesInput} value={draft.instructions} disabled={disabled} maxLength={10000}
            placeholder="Different people and places each time, keep the film look. Or: change only the season, one per prompt: spring, summer, autumn."
            onChange={(event) => update({ instructions: event.target.value })} />
        </label>
        <div className="flex flex-wrap items-end gap-3">
          <label className={`${ui.field} flex-1 basis-40`}><span>Style</span>
            <select className={ui.select} value={styleFamily(draft.style)} disabled={disabled}
              onChange={(event) => update({ style: event.target.value })}>
              {styleChoices(inputs.style[0], lookTarget, draft.style).map(({ value, label }) =>
                <option key={value} value={value}>{value === "Auto" ? (structureOnly ? "From request" : "Same as reference") : label}</option>)}
            </select>
          </label>
          {subStyles.length > 0 && <label className={`${ui.field} flex-1 basis-40`}><span>Sub-style</span>
            <select className={ui.select} value={draft.style} disabled={disabled} onChange={(event) => update({ style: event.target.value })}>
              {subStyles.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>}
          <label className={`${ui.field} flex-1 basis-40 ${realistic ? "" : "opacity-45"}`}>
            <span>Capture {!realistic && <span className="font-normal text-muted">(Realistic only)</span>}</span>
            <select className={ui.select} value={draft.capture} disabled={disabled || !realistic}
              onChange={(event) => update({ capture: event.target.value })}>
              {inputs.capture[0].map((value) => <option key={value}>{value}</option>)}
            </select>
          </label>
        </div>
        <p className="-mt-2 text-xs leading-relaxed text-muted">Style and Capture count as part of your request. Choose a style to make instructions optional.</p>
        <fieldset className="flex flex-col gap-2" disabled={disabled}>
          <legend className="mb-2 text-[13px] font-semibold">Reference usage</legend>
          {referenceUsages.map(([value, hint]) => <label key={value} className={ui.choiceCard}>
            <input type="radio" name="variation-usage" checked={draft.usage === value} onChange={() => update({ usage: value })} />
            <span><b>{value}</b><small>{hint}</small></span>
          </label>)}
        </fieldset>
        <label className={`${ui.field} max-w-56`}><span>Number of variations</span>
          <input className={`${ui.input} w-32`} type="number" min={1} max={maxVariations} value={draft.count} disabled={disabled}
            onChange={(event) => {
              const count = Math.round(Number(event.target.value));
              if (count >= 1 && count <= maxVariations) update({ count });
            }} />
        </label>
      </section>

      <PackPicker library={library} selected={draft.packs} onSelected={(packs) => update({ packs })}
        listText={draft.list_text} listDistribution={draft.list_distribution} onList={update} disabled={disabled} />
      {(missingPacks.length > 0 || listCount > maxListsPerBatch) && <p className={ui.warningNote}>
        {missingPacks.length > 0 ? library.loaded ? `${missingPacks.length} selected pack${missingPacks.length === 1 ? " is" : "s are"} missing. Remove ${missingPacks.length === 1 ? "it" : "them"} in Packs to generate.`
          : library.error ? "Packs could not be loaded. Retry in the Packs panel." : "Loading packs…"
          : `Use at most ${maxListsPerBatch} packs and lists in one batch.`}
      </p>}

      <details className={ui.panel}>
        <summary className="cursor-pointer font-display text-base font-bold">Advanced settings</summary>
        <div className="mt-4 flex flex-col gap-5">
          <fieldset disabled={disabled}>
            <legend className="mb-2 text-[13px] font-semibold">Brainstorm ideas first</legend>
            <div className="flex flex-wrap gap-2">
              {brainstormModes.map((mode) => <label key={mode} className={ui.choiceChip}>
                <input type="radio" name="variation-brainstorm" checked={draft.brainstorm === mode}
                  onChange={() => update({ brainstorm: mode })} />{mode}
              </label>)}
            </div>
            <p className="mt-2 text-xs leading-relaxed text-muted">Auto skips brainstorming for a single variation, when packs cover every variation, or when you select “{changeRequested}”.</p>
          </fieldset>
          <div className="flex flex-wrap gap-4">
            <label className={`${ui.field} flex-1 basis-52`}><span>Target model</span>
              <select className={ui.select} value={draft.target} disabled={disabled} onChange={(event) => update({ target: event.target.value })}>
                <option value={matchReference}>{`Match reference (${draft.reference_target || "Generic"})`}</option>
                {targets.map((target) => <option key={target}>{target}</option>)}
              </select>
              <small className="text-xs font-normal text-muted">Another target converts every variation to it.</small>
            </label>
            <label className={`${ui.field} flex-1 basis-52`}><span>Length</span>
              <select className={ui.select} value={draft.length} disabled={disabled} onChange={(event) => update({ length: event.target.value })}>
                <option value={inheritLength}>Inherit from reference</option>
                {lengths.map((length) => <option key={length}>{length}</option>)}
              </select>
              <small className="text-xs font-normal text-muted">Inherit keeps the reference's density.</small>
            </label>
          </div>
          {!structureOnly && <DetailLocks value={draft.locks} onChange={(locks) => update({ locks })}
            disabled={disabled} prefix="Variations" />}
          <div className="border-t border-line pt-4">
            <AdvancedInstructions settings={preferences} label="Variation" disabled={disabled} embedded />
          </div>
        </div>
      </details>

      <button className={`${ui.primaryButton} w-full`} disabled={!ready} onClick={generate}>
        <Layers size={16} />{`Generate ${draft.count} variation${draft.count === 1 ? "" : "s"}`}
      </button>
    </div>

    <div className={ui.column}>
      <VariationResults cards={cards} total={own?.result?.total || draft.count} running={batchRunning} busy={disabled}
        canSave={canSavePrompt} locked={regenerating?.number ?? null}
        onCopyAll={() => onCopy(variationsText(draft.results))}
        onDownload={() => downloadText(variationsText(draft.results) + "\n", "prompt-variations.txt")}
        onChange={(number, prompt) => setResults(draft.results.map((result) => result.number === number ? { ...result, prompt } : result))}
        onCopy={onCopy}
        onSave={(card) => onSavePrompt(card.prompt, written, (card.idea || `Variation ${card.number}`).slice(0, 70))}
        onRefine={(card) => onRefine({ prompt: card.prompt, target: written })}
        onRegenerate={regenerate}
        onDelete={(number) => {
          const card = draft.results.find((result) => result.number === number);
          if (card?.status !== "done" || window.confirm(`Delete variation #${number}? This cannot be undone.`)) {
            setResults(draft.results.filter((result) => result.number !== number));
          }
        }} />
    </div>
    <SavedPromptPicker open={importing} records={savedPrompts} onClose={() => setImporting(false)}
      onPick={(record) => { update({ reference: record.prompt, reference_target: record.target || null }); setImporting(false); }} />
  </div>;
}
