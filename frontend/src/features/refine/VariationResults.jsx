import { Bookmark, Copy, Download, RefreshCw, Trash2, WandSparkles } from "lucide-react";
import { ui } from "../../ui.js";
import { batchCounts } from "./variations.js";

function Chips({ card }) {
  return <>
    {card.similar_to && <span className="variation-chip" data-tone="warning">Similar to #{card.similar_to} after one retry</span>}
    {card.idea && <span className="variation-chip">Idea: {card.idea}</span>}
    {card.entries.map((entry) => <span key={entry.name} className="variation-chip">{entry.name}: {entry.entry}</span>)}
  </>;
}

function Card({ card, busy, locked, onChange, onCopy, onSave, canSave, onUseAsReference, onRegenerate, onDelete }) {
  const number = <b className="font-display text-[15px]">#{card.number}</b>;
  const remove = <button className={`${ui.iconButton} ml-auto`} disabled={busy} aria-label={`Delete variation ${card.number}`}
    onClick={() => onDelete(card.number)}><Trash2 size={16} /></button>;
  const regenerate = <button className={ui.button} disabled={busy} onClick={() => onRegenerate(card.number)}>
    <RefreshCw size={15} />Regenerate</button>;
  if (card.status === "waiting") {
    return <div className="variation-card" data-status="waiting">{number}<span>Waiting{card.idea ? ` · ${card.idea}` : ""}</span></div>;
  }
  if (card.status === "writing") {
    return <article className="variation-card" data-status="writing" aria-busy="true">
      <div className="flex flex-wrap items-center gap-2">{number}<span className="variation-chip" data-tone="accent">Writing…</span><Chips card={card} /></div>
      <div className="skeleton-line w-[92%]" /><div className="skeleton-line w-[78%]" />
    </article>;
  }
  if (card.status === "stopped") {
    return <div className="variation-card" data-status="stopped">{number}<span>Not written</span>
      {!card.pending && <>{regenerate}{remove}</>}</div>;
  }
  if (card.status === "failed") {
    return <article className="variation-card" data-status="failed">
      <div className="flex flex-wrap items-center gap-2.5">{number}
        <span className="min-w-0 flex-1 basis-56 text-[13px] leading-normal">Failed: {card.error || "the engine gave no usable prompt."}</span>
        {regenerate}{remove}
      </div>
    </article>;
  }
  return <article className="variation-card" data-status="done">
    <div className="flex flex-wrap items-center gap-2">{number}<Chips card={card} /></div>
    <textarea className="control textarea min-h-24 max-h-[360px] [field-sizing:content]" aria-label={`Variation ${card.number}`}
      value={card.prompt} maxLength={100000} readOnly={locked === card.number}
      onChange={(event) => onChange(card.number, event.target.value)} />
    <div className="flex flex-wrap items-center gap-2">
      <button className={ui.button} onClick={() => onCopy(card.prompt)}><Copy size={15} />Copy</button>
      <button className={ui.saveButton} disabled={!canSave || !card.prompt.trim()} onClick={() => onSave(card)}><Bookmark size={15} />Save</button>
      <button className={ui.button} disabled={busy || !card.prompt.trim()} onClick={() => onUseAsReference(card)}><WandSparkles size={15} />Use as reference</button>
      {regenerate}{remove}
    </div>
  </article>;
}

/** The results column: progress, batch actions and one card per variation. */
export default function VariationResults({ cards, total, running, busy, onCopyAll, onDownload, ...actions }) {
  const counts = batchCounts(cards);
  const finished = counts.done + counts.failed + counts.stopped;
  const summary = [["done", counts.done], ["failed", counts.failed], ["not written", counts.stopped],
    ["writing", counts.writing], ["waiting", counts.waiting]].filter(([, count]) => count).map(([label, count]) => `${count} ${label}`);
  return <section className={`${ui.panel} flex flex-col gap-4`}>
    <div className="flex flex-wrap items-center justify-between gap-2.5">
      <div>
        <h2 className="font-display text-base font-bold">Variations</h2>
        <p className="mt-1 text-xs text-muted" aria-live="polite">{summary.join(" · ") || "Variations appear here as they are written."}</p>
      </div>
      <div className="flex gap-2">
        <button className={ui.button} disabled={!counts.done} onClick={onCopyAll}><Copy size={15} />Copy all</button>
        <button className={ui.button} disabled={!counts.done} onClick={onDownload}><Download size={15} />Download TXT</button>
      </div>
    </div>
    {running && <div className="progress-track" role="progressbar" aria-label="Batch progress"
      aria-valuemin={0} aria-valuemax={total} aria-valuenow={finished}>
      <div className="progress-fill" style={{ width: `${total ? (finished / total) * 100 : 0}%` }} />
    </div>}
    {cards.map((card) => <Card key={card.id} card={card} busy={busy} {...actions} />)}
  </section>;
}
