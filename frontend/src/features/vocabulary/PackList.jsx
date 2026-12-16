import { useMemo } from "react";
import { ui } from "../../ui.js";
import { packSections } from "./catalog.js";
import { isUnsaved } from "./packDrafts.js";
import { entryCount } from "./packEditing.js";
import { searchPacks } from "./packSearch.js";

/** The packs to choose from, the user's own first, with a search over names, tags and entries (best match first). */
export default function PackList({ catalog, drafts, selected, onSelect, query, onQuery }) {
  const found = useMemo(() => searchPacks(catalog, query), [catalog, query]);
  const sections = packSections(found);
  return <section className="pack-list" aria-label="Packs">
    <input className={ui.input} type="search" aria-label="Search packs, tags and entries" placeholder="Search packs, tags and entries"
      value={query} onChange={(event) => onQuery(event.target.value)} />
    {sections.map(({ title, note, packs }) => <div key={title}>
      <div className="pack-list-heading"><h3>{title}</h3><span>{note}</span></div>
      <ul>{packs.map((pack) => <li key={pack.id}>
        <button className="pack-row" type="button" aria-current={pack.id === selected ? "true" : undefined}
          onClick={() => onSelect(pack.id)}>
          <span className="pack-row-name"><strong>{pack.name}</strong><small>{pack.category}</small></span>
          {isUnsaved(drafts[pack.id]) && <span className="pack-row-unsaved">Unsaved</span>}
          <span className="pack-count">{drafts[pack.id] ? entryCount(drafts[pack.id].form) : pack.entries.length}</span>
        </button></li>)}</ul>
    </div>)}
    {!sections.length && <p className="pack-note">No pack, tag or entry has that word.</p>}
  </section>;
}
