import { useEffect, useState } from "react";
import { Layers } from "lucide-react";
import { ui } from "../../ui.js";
import { activeJobStatuses } from "../../useJobPolling.js";
import { readImageFile } from "../../shared/images.js";
import { usePastedImage } from "../../shared/usePastedImage.js";
import WorkflowSettingsStatus from "../../shared/workflow/WorkflowSettingsStatus.jsx";
import { captureApplies, styleChoices, styleFamily, subStyleChoices, unsupportedStyles } from "../../shared/workflow/options.js";
import AdvancedInstructions from "./AdvancedInstructions.jsx";
import PackPicker from "./PackPicker.jsx";
import ProfileBar from "./ProfileBar.jsx";
import SavedPromptPicker from "./SavedPromptPicker.jsx";
import { KeepToggles, SourceImage } from "./Sources.jsx";
import VariationResults from "./VariationResults.jsx";
import { usePacks, useProfiles } from "./useLibrary.js";
import {
  brainstormModes, changeRequested, colorModes, inheritConcept, inheritLength, inheritStructure, matchReference,
  maxListsPerBatch, maxSeed, maxVariations, panelsWhole, referenceUsages, seedModes,
} from "./options.js";
import {
  applyRegenerate, batchCards, batchLists, batchRequest, batchSnapshot, defaultKeep, mergeBatch, moveKept,
  nextBatchSeed, outputTarget, regenerateRequest, toggleKeep, variationsText,
} from "./variations.js";

function downloadText(text, name) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

const keepNotes = {
  [changeRequested]: "Ticked details stay exactly as drawn or written; unticked ones may change. Each detail comes from the image or the prompt.",
  [inheritConcept]: "Who is there and what they do always stay. Ticked details stay too; the rest of the staging changes.",
};

/** Variations: an image, a reference prompt or both in, many prompts out. */
export default function VariationsTab({ preferences, job, disabled, canGenerate, targets, lengths, inputs, onGenerate,
  onCopy, onSavePrompt, canSavePrompt, builderPrompt, savedPrompts, imagesEnabled, noEngine, engineLabel, active,
  onCancel, view }) {
  const draft = preferences.draft;
  const update = preferences.update;
  const library = usePacks();
  const profiles = useProfiles();
  const [importing, setImporting] = useState(false);
  // The source image stays on this page only; it is never written to the saved settings.
  const [image, setImage] = useState(null);
  const [notice, setNotice] = useState("");
  const hasImage = !!image && imagesEnabled;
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
  const byPanel = hasImage && draft.panels !== panelsWhole;
  // A chosen style is a request of its own, and an image can be recreated as it is, so instructions may stay empty.
  const asked = draft.instructions.trim() || draft.style !== "Auto" || hasImage;
  const sourced = structureOnly ? draft.reference.trim() : draft.reference.trim() || hasImage;
  const ready = canGenerate && sourced && asked && !disabled && packsReady && listCount <= maxListsPerBatch;
  const setResults = (results) => update({ results });

  // Details kept from an image that is gone (a reload, a text-only engine) are kept from the prompt instead.
  useEffect(() => {
    if (!hasImage && draft.image_locks.length) update(moveKept(draft, false));
  }, [hasImage, draft, update]);

  // A style the target cannot render goes back to Auto.
  useEffect(() => {
    if ((unsupportedStyles[lookTarget] || []).includes(styleFamily(draft.style))) update({ style: "Auto" });
  }, [lookTarget, draft.style, update]);

  async function chooseImage(file) {
    try {
      const read = await readImageFile(file);
      if (!image) update(moveKept(draft, true));
      setImage(read);
      setNotice("");
    } catch (err) { setNotice(err.message); }
  }

  // A pasted screenshot becomes the source image while this page is open.
  usePastedImage(view === "refine" && imagesEnabled && !disabled, chooseImage);

  function removeImage() {
    setImage(null);
    update(moveKept(draft, false));
  }

  async function generate() {
    const done = draft.results.filter((result) => result.status === "done").length;
    if (done && !window.confirm(`Start a new batch? The ${done} current variations are replaced. Save any you want to keep first.`)) return;
    const seed = nextBatchSeed(draft);
    const started = await onGenerate("variations", batchRequest(draft, library.packs, seed, hasImage ? image : null));
    if (started?.id) update({ job_id: started.id, merged: 0, results: [], batch: batchSnapshot(draft, hasImage), seed });
  }

  async function regenerate(number) {
    const card = draft.results.find((result) => result.number === number);
    const request = card && regenerateRequest(draft, number, hasImage ? image : null);
    if (!request) {
      if (card) setNotice("This batch was written from an image. Add the image again to regenerate a card.");
      return;
    }
    // Lock the card before the request, so no edit made while it starts can be overwritten.
    update({ regenerating: { job_id: null, card_id: card.id, number } });
    const started = await onGenerate("variations", request);
    update({ regenerating: started?.id ? { job_id: started.id, card_id: card.id, number } : null });
  }

  const keepRows = [
    ...(hasImage ? [{ source: "image", label: "Keep from image", kept: draft.image_locks }] : []),
    { source: "prompt", label: "Keep from prompt", kept: draft.locks },
  ];

  return <>
    <div className={`${ui.pageHeading} flex-wrap`}>
      <div className="min-w-0 flex-[1_1_360px]"><h2>Prompt variations</h2><p>Start from an image, a prompt or both. Say what stays and what changes.</p></div>
      <ProfileBar library={profiles} draft={draft} disabled={disabled}
        onLoad={(settings) => update({ ...settings, ...moveKept(settings, hasImage) })} />
    </div>
    <WorkflowSettingsStatus settings={preferences} label="Variations" />
    <div className={ui.workflowStatus}>
      <span>{noEngine ? "Choose a prompt engine in Builder or Settings to generate." : `Engine: ${engineLabel}`}</span>
      <span role="status">{active ? job.status === "cancelling" ? "Ending generation…" : job.progress || "Generating prompt…" : "Ready"}</span>
      {active && <button className={ui.button} onClick={onCancel} disabled={job.status === "cancelling"}>Stop generation</button>}
    </div>
    {notice && <p className={ui.warningNote} role="alert">{notice}</p>}
    <div className={ui.workspaceGrid}>
      <div className={ui.column}>
        <section className={`${ui.panel} flex flex-col gap-4`} aria-labelledby="variation-sources">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="variation-sources" className="font-display text-base font-bold">Start from</h2>
            <span className="text-xs text-muted">Image, prompt, or both.</span>
          </div>
          <div className="flex flex-wrap gap-4">
            <SourceImage image={hasImage ? image : null} panels={draft.panels} enabled={imagesEnabled} disabled={disabled}
              onImage={chooseImage} onRemove={removeImage} onPanels={(panels) => update({ panels })} />
            <div className="flex min-w-0 flex-[999_1_320px] flex-col gap-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2"><span className="source-tag">Prompt</span>
                  <label htmlFor="variation-reference" className="text-[13px] text-muted">
                    Reference prompt{hasImage && !structureOnly ? " (optional with an image)" : ""}</label></div>
                <div className="flex flex-wrap gap-2">
                  <button className={ui.textButton} disabled={disabled || !builderPrompt?.prompt?.trim()}
                    onClick={() => update({ reference: builderPrompt.prompt, reference_target: builderPrompt.target || null })}>Import from Builder</button>
                  <button className={ui.textButton} disabled={disabled} onClick={() => setImporting(true)}>Import saved prompt</button>
                </div>
              </div>
              <textarea id="variation-reference" className={`${ui.notesInput} min-h-56 flex-1`} value={draft.reference}
                disabled={disabled} maxLength={100000}
                placeholder={hasImage ? "Leave empty to work from the image alone, or add a prompt to borrow its people, outfits or wording."
                  : "Paste one genuinely good prompt: from Civitai, Builder, Saved Prompts or your own."}
                onChange={(event) => update({ reference: event.target.value })} />
              <label className="flex items-center gap-2 text-xs text-muted">Written for
                <select className={`${ui.select} h-9 w-auto`} aria-label="Reference target" value={draft.reference_target || ""}
                  disabled={disabled} onChange={(event) => update({ reference_target: event.target.value || null })}>
                  <option value="">Not set</option>
                  {targets.map((target) => <option key={target}>{target}</option>)}
                </select>
              </label>
            </div>
          </div>
        </section>

        <section className={`${ui.panel} flex flex-col gap-4`} aria-labelledby="variation-change">
          <h2 id="variation-change" className="font-display text-base font-bold">What should change?</h2>
          <label className={ui.field}><span className="sr-only">Instructions</span>
            <textarea className={ui.notesInput} value={draft.instructions} disabled={disabled} maxLength={10000}
              placeholder={hasImage ? "Optional. For example: make it night, or give her a red scarf."
                : "Different people and places each time, keep the film look. Or: change only the season, one per prompt: spring, summer, autumn."}
              onChange={(event) => update({ instructions: event.target.value })} />
          </label>
          <div className="flex flex-wrap items-end gap-3">
            <label className={`${ui.field} flex-1 basis-36`}><span>Style</span>
              <select className={ui.select} value={styleFamily(draft.style)} disabled={disabled}
                onChange={(event) => update({ style: event.target.value })}>
                {styleChoices(inputs.style[0], lookTarget, draft.style).map(({ value, label }) =>
                  <option key={value} value={value}>{value === "Auto" ? (structureOnly ? "From request" : "Same as source") : label}</option>)}
              </select>
            </label>
            {subStyles.length > 0 && <label className={`${ui.field} flex-1 basis-36`}><span>Sub-style</span>
              <select className={ui.select} value={draft.style} disabled={disabled} onChange={(event) => update({ style: event.target.value })}>
                {subStyles.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>}
            <label className={`${ui.field} flex-1 basis-36 ${realistic ? "" : "opacity-45"}`}>
              <span>Capture {!realistic && <span className="font-normal text-muted">(Realistic only)</span>}</span>
              <select className={ui.select} value={draft.capture} disabled={disabled || !realistic}
                onChange={(event) => update({ capture: event.target.value })}>
                {inputs.capture[0].map((value) => <option key={value}>{value}</option>)}
              </select>
            </label>
            <label className={`${ui.field} flex-1 basis-32`}><span>Colors</span>
              <select className={ui.select} value={draft.colors} disabled={disabled} onChange={(event) => update({ colors: event.target.value })}>
                {colorModes.map((mode) => <option key={mode}>{mode}</option>)}
              </select>
            </label>
          </div>
          <p className="-mt-1 text-xs leading-relaxed text-muted">Speech bubbles, sound effects and drawing marks are left out or turned into what they show. Ask above to keep any of them.</p>
        </section>

        <section className={`${ui.panel} flex flex-col gap-4`} aria-labelledby="variation-usage">
          <h2 id="variation-usage" className="font-display text-base font-bold">How the sources are used</h2>
          <fieldset className="grid grid-cols-[repeat(auto-fit,minmax(180px,1fr))] gap-2.5" disabled={disabled}>
            <legend className="sr-only">Reference usage</legend>
            {referenceUsages.map(([value, hint]) => <label key={value} className={ui.choiceCard}>
              <input type="radio" name="variation-usage" checked={draft.usage === value}
                onChange={() => update({ usage: value, ...defaultKeep(value, hasImage) })} />
              <span><b>{value}</b><small>{hint}</small></span>
            </label>)}
          </fieldset>
          {!structureOnly && <>
            <KeepToggles rows={keepRows} disabled={disabled}
              onToggle={(detail, source) => update(toggleKeep(draft, detail, source))} />
            <p className="text-xs leading-relaxed text-muted">{keepNotes[draft.usage]} Hover an icon for its name.</p>
          </>}
          <label className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-4 text-[13px] font-semibold">
            {byPanel ? "Prompts per panel" : "Number of prompts"}
            <input className={`${ui.input} w-24`} type="number" min={1} max={maxVariations} value={draft.count}
              disabled={disabled} onChange={(event) => {
                const count = Math.round(Number(event.target.value));
                if (count >= 1 && count <= maxVariations) update({ count });
              }} />
            {byPanel && <span className="text-xs font-normal text-muted">Each panel of the image is written this many times.</span>}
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
              <p className="mt-2 text-xs leading-relaxed text-muted">Auto skips brainstorming for a single variation, when packs cover every variation, for one prompt per panel, or with “{changeRequested}”.</p>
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
            <div className="flex flex-wrap gap-4">
              <label className={`${ui.field} flex-1 basis-40`}><span>Seed</span>
                <input className={ui.input} aria-label="Seed" type="number" min={0} max={maxSeed} step={1} value={draft.seed}
                  disabled={disabled} onChange={(event) => {
                    const seed = Math.trunc(Number(event.target.value));
                    if (Number.isFinite(seed)) update({ seed: Math.min(maxSeed, Math.max(0, seed)) });
                  }} />
              </label>
              <label className={`${ui.field} flex-1 basis-40`}><span>Seed control</span>
                <select className={ui.select} aria-label="Seed control" value={draft.seed_mode} disabled={disabled}
                  onChange={(event) => update({ seed_mode: event.target.value })}>
                  {seedModes.map((mode) => <option key={mode}>{mode}</option>)}
                </select>
              </label>
              <small className="basis-full text-xs text-muted">Shows the seed of the last batch. The same seed and settings deal the same pack entries and usually write the same prompts. Each new batch keeps it (Fixed), adds one (Increment) or picks a new one (Randomize).</small>
            </div>
            <div className="border-t border-line pt-4">
              <AdvancedInstructions settings={preferences} label="Variation" disabled={disabled} embedded />
            </div>
          </div>
        </details>

        <button className={`${ui.primaryButton} w-full`} disabled={!ready} onClick={generate}>
          <Layers size={16} />{byPanel ? `Write ${draft.count} prompt${draft.count === 1 ? "" : "s"} per panel`
            : `Generate ${draft.count} variation${draft.count === 1 ? "" : "s"}`}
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
          onUseAsReference={(card) => update({ reference: card.prompt, reference_target: written })}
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
    </div>
  </>;
}
