import { memo, useEffect, useRef, useState } from "react";
import { ChevronRight, Plus, Trash2 } from "lucide-react";
import { ui } from "../../ui.js";
import { editEntry, editGroup, newEntries } from "./packEditing.js";
import TagField from "./TagField.jsx";

const peopleLabel = (people) => (people ? `${people} ${Number(people) === 1 ? "person" : "people"}` : "");

/** One entry. Only the row that changed is drawn again, so a long pack stays quick to type in.
 * located: set (and changed on each new request) when another tab asked to edit this entry; the row is scrolled to,
 * marked and, when it can be edited, given the cursor. */
const EntryRow = memo(function EntryRow({ groupKey, entry, everyone, fault, change, located }) {
  const row = useRef(null);
  useEffect(() => {
    if (!located) return;
    row.current?.scrollIntoView({ block: "center" });
    row.current?.querySelector("input")?.focus({ preventScroll: true });
  }, [located]);
  const edit = (field) => (event) => {
    const { value } = event.target;
    change((form) => editEntry(form, groupKey, entry.key, { [field]: value }), `${field}:${entry.key}`);
  };
  const remove = () => change((form) => editGroup(form, groupKey, (group) => ({
    entries: group.entries.filter((item) => item.key !== entry.key) })));
  return <li className="pack-entry" ref={row} data-located={located ? true : undefined}>
    {change ?<div className="pack-entry-fields">
      <input aria-label="Entry" value={entry.text} aria-invalid={!!fault} onChange={edit("text")} />
      <input type="number" min={1} aria-label={`People in ${entry.text || "this entry"}`} placeholder={everyone || "Any"}
        value={entry.people} onChange={edit("people")} />
      <button className={ui.iconButton} type="button" aria-label={`Remove ${entry.text || "this entry"}`} onClick={remove}>
        <Trash2 size={15} aria-hidden="true" /></button>
    </div> : <div className="pack-entry-text"><span>{entry.text}</span><span>{peopleLabel(entry.people)}</span></div>}
    {fault && <p className="pack-fault">{fault}</p>}
  </li>;
});

/** One group of a pack: its name, tags and entries, open or as one line. Without change it is only read.
 * change(edit, step) edits the pack's form; edits with the same step in a row count as one.
 * located: { entry, at } for the entry another tab asked to edit (EntryRow). */
export default function PackGroup({ group, entries, grouped, open, onToggle, faults, everyone, change, onRemove, located }) {
  const [text, setText] = useState("");
  const inside = group.entries.filter((entry) => faults.entries[entry.key]).length + (faults.groups[group.key] ? 1 : 0);
  function add() {
    const added = newEntries(text);
    if (added.length) change((form) => editGroup(form, group.key, (current) => ({ entries: [...current.entries, ...added] })));
    setText("");
  }
  const heading = <>
    <span className="pack-group-name">{group.name.trim() || (grouped ? "New group" : "Entries")}</span>
    <span className="pack-group-tags">{group.words.join(", ")}</span>
    {inside > 0 && <span className="pack-fault">{inside} to fix</span>}
    <span className="pack-count">{group.entries.length}</span>
  </>;
  return <section className="pack-group" aria-label={group.name.trim() || (grouped ? "New group" : "Entries")}>
    {grouped ? <button className="pack-group-heading" type="button" aria-expanded={open} onClick={onToggle}>
      <ChevronRight size={16} aria-hidden="true" />{heading}</button>
      : <div className="pack-group-heading">{heading}</div>}
    {open && <div className="pack-group-body">
      {change && grouped && <div className="pack-group-fields">
        <label className={ui.field}><span>Group name</span>
          <input className={ui.input} value={group.name} onChange={(event) => {
            const { value } = event.target;
            change((form) => editGroup(form, group.key, () => ({ name: value })), `name:${group.key}`);
          }} /></label>
        <TagField label="Group tags" tags={group.words} quiet placeholder="Add a tag"
          onChange={(words) => change((form) => editGroup(form, group.key, () => ({ words })))} />
      </div>}
      {faults.groups[group.key] && <p className="pack-fault">{faults.groups[group.key]}</p>}
      {!!entries.length && <div>
        <div className="pack-entry-columns" aria-hidden="true"><span>Entry</span><span>People</span></div>
        <ul className="pack-entries">{entries.map((entry) => <EntryRow key={entry.key} groupKey={group.key} entry={entry}
          everyone={everyone} fault={faults.entries[entry.key]} change={change}
          located={located?.entry === entry.key ? located.at : undefined} />)}</ul>
      </div>}
      {change && <div className="pack-group-add">
        <textarea className={ui.input} rows={1} aria-label="New entries" value={text}
          placeholder="New entry, or paste a list with one per line" onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); add(); } }} />
        <button className={ui.button} type="button" onClick={add}><Plus size={15} aria-hidden="true" />Add</button>
        {onRemove && <button className={`${ui.button} pack-group-remove`} type="button" onClick={onRemove}>Remove group</button>}
      </div>}
    </div>}
  </section>;
}
