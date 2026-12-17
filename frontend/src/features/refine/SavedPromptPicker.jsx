import { useEffect, useState } from "react";
import { ui } from "../../ui.js";
import Modal from "./Modal.jsx";

/** Pick one saved prompt to use as the reference. */
export default function SavedPromptPicker({ open, records, onClose, onPick }) {
  const [query, setQuery] = useState("");
  const [chosen, setChosen] = useState(null);
  useEffect(() => { if (open) { setQuery(""); setChosen(null); } }, [open]);
  const needle = query.trim().toLowerCase();
  const shown = records.filter((record) => !needle || `${record.title} ${record.prompt}`.toLowerCase().includes(needle));
  const picked = shown.find((record) => record.id === chosen);
  return <Modal open={open} title="Import a saved prompt" onClose={onClose} className="w-[440px]">
    <label className={ui.field}><span className="sr-only">Search saved prompts</span>
      <input className={ui.input} placeholder="Search saved prompts" value={query} onChange={(event) => setQuery(event.target.value)} />
    </label>
    <div className="flex max-h-[50vh] flex-col gap-1 overflow-y-auto">
      {shown.length === 0 && <p className="text-xs text-muted">{records.length ? "No saved prompt matches." : "No saved prompts yet."}</p>}
      {shown.map((record) => <button key={record.id} type="button" className={ui.versionChoice}
        data-active={record.id === chosen} onClick={() => setChosen(record.id)}
        onDoubleClick={() => onPick(record)}>
        {record.title}
        <span>{record.target ? `${record.target} · ` : ""}{record.prompt.slice(0, 90)}{record.prompt.length > 90 ? "…" : ""}</span>
      </button>)}
    </div>
    <div className="flex justify-end gap-2">
      <button className={ui.button} onClick={onClose}>Cancel</button>
      <button className={`${ui.primaryButton} mt-0`} disabled={!picked} onClick={() => onPick(picked)}>Use as reference</button>
    </div>
  </Modal>;
}
