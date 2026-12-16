import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Plus } from "lucide-react";
import { api } from "../../api.js";
import { ui } from "../../ui.js";
import { isUnsaved } from "./packDrafts.js";
import { catalogForm, entriesWith, entryCount, entryPlace, isGrouped, newGroup, packFaults, packFile,
  searchedGroups } from "./packEditing.js";
import PackGroup from "./PackGroup.jsx";
import TagField from "./TagField.jsx";

const NO_FAULTS = { entries: {}, groups: {}, total: 0 };
const many = (amount, one, more) => `${amount} ${amount === 1 ? one : more}`;

function statusText(faults, changes, saved) {
  if (faults.total) return `Fix ${many(faults.total, "thing", "things")} before saving`;
  if (changes) return many(changes, "unsaved change", "unsaved changes");
  return saved ? "Saved" : "No unsaved changes";
}

/** The chosen pack: the user's own one to edit (draft, once its file is read), a built-in one to read.
 * target: { text, at } of an entry another tab asked to edit; once the form is here its group opens and the entry is
 * shown (each target once, so later edits and clicks are left alone). */
export default function PackDetail({ pack, draft, problem, dispatch, onSaved, target }) {
  const own = pack.source === "imported";
  const form = useMemo(() => (own ? draft?.form : catalogForm(pack)), [own, draft?.form, pack]);
  const faults = useMemo(() => (own && form ? packFaults(form) : NO_FAULTS), [own, form]);
  const [find, setFind] = useState("");
  const [found, setFound] = useState(() => new Set()); // what the search found as it was typed (searchedGroups)
  const [openKey, setOpenKey] = useState(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const change = useCallback((edit, step) => dispatch({ type: "changed", id: pack.id, edit, step }), [dispatch, pack.id]);
  const [located, setLocated] = useState(null);
  const shown = useRef(null);
  useEffect(() => {
    if (!target || !form || shown.current === target) return;
    shown.current = target;
    const place = entryPlace(form, target.text);
    if (!place) return;
    setFind("");
    setOpenKey(place.group);
    setLocated({ entry: place.entry, at: target.at });
  }, [target, form]);

  async function save() {
    const sent = { type: "saved", id: pack.id, form, file: packFile(form, draft.file) };
    setSaving(true);
    setError("");
    try {
      await api("/vocabulary/save", { id: pack.id, pack: sent.file });
      dispatch(sent);
      setSaved(true);
      onSaved();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setSaving(false);
    }
  }
  function discard() {
    if (window.confirm(`Discard your unsaved changes to ${pack.name}?`)) dispatch({ type: "discarded", id: pack.id });
  }
  function addGroup() {
    const group = newGroup();
    change((current) => ({ ...current, groups: [...current.groups, group] }));
    setOpenKey(group.key);
  }

  const wanted = find.trim().toLowerCase();
  const grouped = !!form && isGrouped(form);
  const groups = form ? searchedGroups(form, find, found) : [];
  const opened = openKey ?? form?.groups[0].key;
  const changes = draft?.past.length || 0;
  return <section className="pack-detail" aria-label="Pack">
    <div className="pack-detail-top">
      <div className="pack-detail-title"><h3>{pack.name}</h3>
        {form && <span>{pack.category} · {many(entryCount(form), "entry", "entries")}
          {form.groups.length > 1 && ` in ${form.groups.length} groups`}</span>}</div>
      {own && problem && <div className={ui.message} role="alert"><span>{problem}</span></div>}
      {own && !form && !problem && <p className="pack-note" role="status">Opening the pack…</p>}
      {own && form && <>
        <div className="pack-detail-about">
          <label className={ui.field}><span>What this pack is for</span>
            <input className={ui.input} value={form.description} onChange={(event) => {
              const { value } = event.target;
              change((current) => ({ ...current, description: value }), "description");
            }} /></label>
          <label className={ui.field}><span>People per entry</span>
            <input className={ui.input} type="number" min={1} placeholder="Any" value={form.people} onChange={(event) => {
              const { value } = event.target;
              change((current) => ({ ...current, people: value }), "people");
            }} /></label>
        </div>
        <div>
          <TagField label="Tags for the whole pack" tags={form.words}
            onChange={(words) => change((current) => ({ ...current, words }))} />
          <p className="pack-hint">A request finds packs by points: 2 for each of its words said by these tags or the pack&apos;s
            name, 1 for each said by a group&apos;s tags. The best pack of a category is used, from 3 points when you picked none.</p>
        </div>
      </>}
      {!own && <p className="pack-note">{pack.description} This pack came with the app, so you can read it but not change it.</p>}
      {form && <input className={ui.input} type="search" aria-label="Find in this pack" placeholder="Find in this pack"
        value={find} onChange={(event) => {
          const { value } = event.target;
          setFind(value);
          setFound(entriesWith(form, value));
        }} />}
    </div>
    {form && <div className="pack-groups">
      {groups.map(({ group, entries }) => <PackGroup key={group.key} group={group} entries={entries} grouped={grouped}
        open={!grouped || !!wanted || opened === group.key} onToggle={() => setOpenKey(opened === group.key ? "" : group.key)}
        faults={faults} everyone={String(group.source?.people ?? form.people)} change={own ? change : undefined} located={located}
        onRemove={form.groups.length > 1 ? () => change((current) => ({ ...current,
          groups: current.groups.filter((item) => item.key !== group.key) })) : undefined} />)}
      {wanted && !groups.length && <p className="pack-note">Nothing in this pack has that word.</p>}
      {own && !wanted && <button className={`${ui.button} pack-add-group`} type="button" onClick={addGroup}>
        <Plus size={15} aria-hidden="true" />Add group</button>}
    </div>}
    {own && form && <footer className="pack-save">
      {error && <div className={ui.message} role="alert"><span>{error}</span></div>}
      <span className="pack-status" role="status" data-state={faults.total ? "fault" : changes ? "changed" : "clean"}>
        {statusText(faults, changes, saved)}</span>
      <button className={ui.button} type="button" disabled={!isUnsaved(draft) || saving}
        onClick={() => dispatch({ type: "undone", id: pack.id })}>Undo</button>
      <button className={ui.button} type="button" disabled={!isUnsaved(draft) || saving} onClick={discard}>Discard</button>
      <button className={ui.primaryButton} type="button" disabled={!isUnsaved(draft) || !!faults.total || saving} onClick={save}>
        {saving ? "Saving…" : "Save pack"}</button>
    </footer>}
  </section>;
}
