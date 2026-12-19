import { useState } from "react";
import { Plus, Trash2, X } from "lucide-react";
import { ui } from "../../ui.js";
import Modal from "./Modal.jsx";
import { maxListsPerBatch, packDistributions } from "./options.js";
import { parseList } from "./variations.js";

function DistributionSelect({ value, onChange, label, disabled }) {
  return <select className={`${ui.select} h-9 w-auto`} aria-label={label} value={value} disabled={disabled}
    onChange={(event) => onChange(event.target.value)}>
    {packDistributions.map((option) => <option key={option}>{option}</option>)}
  </select>;
}

/** The Packs panel: packs chosen for this batch, each with its distribution, plus an unsaved pasted list. */
export default function PackPicker({ library, selected, onSelected, listText, listDistribution, onList, disabled }) {
  const [managing, setManaging] = useState(false);
  const chosen = selected.map((choice) => ({ ...choice, pack: library.packs.find((pack) => pack.id === choice.id) }));
  const pasted = parseList(listText);
  const room = maxListsPerBatch - (pasted.length ? 1 : 0);
  // Pack saves rewrite the selection and the pasted list; nothing else may change them meanwhile.
  const locked = disabled || library.busy;

  async function saveList() {
    const name = window.prompt("Name for this pack")?.trim();
    if (!name) return;
    const packs = await library.save({ name, description: "", entries: pasted });
    const created = packs?.find((pack) => pack.name.toLowerCase() === name.toLowerCase());
    if (created) {
      onSelected([...selected, { id: created.id, distribution: listDistribution }]);
      onList({ list_text: "" });
    }
  }

  return <section className={`${ui.panel} flex flex-col gap-3.5`}>
    <div className="flex items-center justify-between gap-3">
      <div>
        <h2 className="font-display text-base font-bold">Packs <span className="font-medium text-muted">(optional)</span></h2>
        <p className="mt-1 text-xs leading-relaxed text-muted">One entry from each pack goes to each variation.</p>
      </div>
      <button className={ui.button} disabled={locked || !library.loaded} onClick={() => setManaging(true)}><Plus size={15} />Add packs</button>
    </div>
    {library.error && <div className={ui.message} role="alert"><span>{library.error}</span>
      {!library.loaded && <button className={ui.retryButton} disabled={library.busy} onClick={library.reload}>Retry loading packs</button>}
    </div>}
    {chosen.map((choice) => <div key={choice.id}
      className="flex flex-wrap items-center gap-2.5 rounded-xl border border-line bg-[var(--control)] px-3 py-2.5">
      <b className="text-[13px]">{choice.pack ? choice.pack.name : library.loaded ? "Missing pack" : "Loading pack…"}</b>
      {choice.pack && <span className="text-xs text-muted">{choice.pack.entries.length} entries</span>}
      <span className="ml-auto" />
      {choice.pack && <DistributionSelect value={choice.distribution} disabled={locked} label={`${choice.pack.name} distribution`}
        onChange={(distribution) => onSelected(selected.map((item) => item.id === choice.id ? { ...item, distribution } : item))} />}
      <button className={ui.iconButton} disabled={locked} aria-label={`Remove ${choice.pack?.name || "missing pack"}`}
        onClick={() => onSelected(selected.filter((item) => item.id !== choice.id))}><X size={16} /></button>
    </div>)}
    <details open={!!listText || undefined}>
      <summary className="cursor-pointer text-[13px] font-semibold text-accent">Paste a list without saving</summary>
      <div className="mt-3 flex flex-col gap-2.5">
        <label className={ui.field}><span>One entry per line</span>
          <textarea className={`${ui.notesInput} min-h-24`} value={listText} disabled={locked} maxLength={100000}
            onChange={(event) => onList({ list_text: event.target.value })} />
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <DistributionSelect value={listDistribution} disabled={locked} label="Pasted list distribution"
            onChange={(distribution) => onList({ list_distribution: distribution })} />
          <button className={ui.button} disabled={locked || !pasted.length || selected.length >= maxListsPerBatch}
            onClick={saveList}>Save as pack</button>
          {pasted.length > 0 && <span className="text-xs text-muted">{pasted.length} entries</span>}
        </div>
      </div>
    </details>
    <PacksDialog open={managing} onClose={() => setManaging(false)} library={library} selected={selected}
      onSelected={onSelected} room={room} />
  </section>;
}

const emptyPack = { id: null, name: "", description: "", entries: "" };

function PacksDialog({ open, onClose, library, selected, onSelected, room }) {
  const [editing, setEditing] = useState(emptyPack);
  const chosen = new Set(selected.map((choice) => choice.id));
  const entries = parseList(editing.entries);

  function edit(pack) {
    setEditing({ id: pack.id, name: pack.name, description: pack.description, entries: pack.entries.join("\n") });
  }
  function toggle(id) {
    if (chosen.has(id)) onSelected(selected.filter((choice) => choice.id !== id));
    else if (selected.length < room) onSelected([...selected, { id, distribution: "Shuffle" }]);
  }
  async function save() {
    const packs = await library.save({ ...(editing.id ? { id: editing.id } : {}), name: editing.name.trim(),
      description: editing.description.trim(), entries });
    const saved = packs?.find((pack) => pack.name.toLowerCase() === editing.name.trim().toLowerCase());
    if (saved) edit(saved);
  }
  async function remove() {
    const saved = library.packs.find((pack) => pack.id === editing.id);
    if (!saved || !window.confirm(`Delete the pack ${saved.name}? This cannot be undone.`)) return;
    if (await library.remove(editing.id)) {
      onSelected(selected.filter((choice) => choice.id !== editing.id));
      setEditing(emptyPack);
    }
  }

  return <Modal open={open} title="Packs" onClose={onClose} className="w-[680px]">
    <p className="text-xs leading-relaxed text-muted">Tick the packs this batch should use. Each pack is your own list; nothing is built in.</p>
    {library.error && <p className={ui.message} role="alert">{library.error}</p>}
    {/* Saves and deletes rewrite the list, the selection and the editor: nothing else may change meanwhile. */}
    <fieldset disabled={library.busy} className="flex flex-wrap gap-5">
      <div className="flex min-w-52 flex-1 basis-52 flex-col gap-1">
        {library.packs.length === 0 && <p className="text-xs text-muted">No packs yet. Write one on the right.</p>}
        {library.packs.map((pack) => <div key={pack.id} data-active={editing.id === pack.id}
          className="list-choice flex-row items-center gap-2.5">
          <input type="checkbox" aria-label={`Use ${pack.name} in this batch`} checked={chosen.has(pack.id)}
            disabled={!chosen.has(pack.id) && selected.length >= room} onChange={() => toggle(pack.id)} />
          <button type="button" className="flex-1 text-left" onClick={() => edit(pack)}>{pack.name}</button>
          <span className="text-xs text-muted">{pack.entries.length}</span>
        </div>)}
        <button type="button" className={`${ui.button} mt-2 border-dashed text-accent`} onClick={() => setEditing(emptyPack)}>
          <Plus size={15} />New pack</button>
      </div>
      <div className="flex min-w-64 flex-[2] basis-64 flex-col gap-3 border-line sm:border-l sm:pl-5">
        <label className={ui.field}><span>Name</span>
          <input className={ui.input} value={editing.name} maxLength={80}
            onChange={(event) => setEditing({ ...editing, name: event.target.value })} />
        </label>
        <label className={ui.field}><span>Description <span className="font-normal text-muted">What an entry means for the prompt</span></span>
          <input className={ui.input} value={editing.description} maxLength={300}
            onChange={(event) => setEditing({ ...editing, description: event.target.value })} />
        </label>
        <label className={ui.field}><span>Entries, one per line</span>
          <textarea className={`${ui.notesInput} min-h-40`} value={editing.entries}
            onChange={(event) => setEditing({ ...editing, entries: event.target.value })} />
        </label>
        <div className="flex flex-wrap gap-2">
          <button className={ui.saveButton} disabled={library.busy || !editing.name.trim() || !entries.length} onClick={save}>Save pack</button>
          {editing.id && <button className={`${ui.button} ml-auto text-danger`} disabled={library.busy} onClick={remove}>
            <Trash2 size={15} />Delete pack</button>}
        </div>
      </div>
    </fieldset>
  </Modal>;
}
