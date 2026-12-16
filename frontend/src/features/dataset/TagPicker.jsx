import { useEffect, useRef } from "react";
import { categoryLabel } from "../vocabulary/catalog.js";
import { castText } from "./packTags.js";
import "./tag-picker.css";

const PREVIEW_DELAY = 120; // ms the pointer rests on a pack before it opens, so crossing the list to its groups is safe

const many = (count, one, more) => `${count} ${count === 1 ? one : more}`;

/** The list under the request while a tag is typed: packs on the left, what can be tagged of the open one on the right.
 * The request keeps the focus and the keys (DatasetRequest); this only shows where they are and takes the pointer.
 * sections, row and choices come from packTags.js; zone and index say where the keys stand. */
export default function TagPicker({ id, sections, row, choices, zone, index, query, source, counts, onSource, onPack, onPick }) {
  const root = useRef(null);
  const timer = useRef(0);
  useEffect(() => {
    root.current?.scrollIntoView({ block: "nearest" }); // all of it on screen, not only its first rows
    return () => clearTimeout(timer.current);
  }, []);
  useEffect(() => { // the keys or a click moved on: a pack the pointer still rests on no longer opens
    clearTimeout(timer.current);
    root.current?.querySelector("[data-active=true]")?.scrollIntoView({ block: "nearest" });
  }, [row?.pack.id, zone, index, query, source]);
  const wait = (pack) => {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => onPack(pack), PREVIEW_DELAY);
  };
  const pack = row?.pack;
  const unit = pack?.category === "Actions & Poses" ? ["pose", "poses"] : ["entry", "entries"];
  return <div ref={root} id={id} className="tag-picker" onMouseDown={(event) => event.preventDefault()}>
    <div className="tag-picker-top">
      {!query && <div className="tag-picker-sources" role="group" aria-label="Which packs to show">
        {[["imported", "Your packs"], ["built-in", "Built-in"]].map(([value, name]) => <button key={value} type="button" tabIndex={-1}
          aria-pressed={source === value} onClick={() => onSource(value)}>{name} <span>{counts[value]}</span></button>)}
      </div>}
      <span>{query ? `Matches for “${query}”, best first` : "Keep typing to search names, categories and tags"}</span>
    </div>
    <div className="tag-picker-panes">
      <div id={`${id}-packs`} className="tag-picker-packs" role="listbox" aria-label="Packs">
        {sections.map(({ title, rows, more }) => <div key={title} role="group" aria-label={title}>
          <p className="tag-picker-heading" aria-hidden="true"><span>{title}</span><span>{rows.length + more}</span></p>
          {rows.map(({ pack: item, hits }) => <div key={item.id} id={`${id}-${item.id}`} role="option" aria-selected={item.id === pack?.id}
            data-active={zone === "packs" && item.id === pack?.id} className="tag-picker-pack"
            onMouseEnter={() => wait(item)} onMouseLeave={() => clearTimeout(timer.current)} onClick={() => onPack(item)}>
            <span><strong>{item.name}</strong>{hits.length > 0 && <small>{hits.slice(0, 3).join(", ")}</small>}</span>
            {!!item.groups?.length && <small>{many(item.groups.length, "category", "categories")}</small>}
          </div>)}
          {more > 0 && <p className="tag-picker-note">{more} more. Add a word to narrow them down.</p>}
        </div>)}
        {!pack && <p className="tag-picker-note">{query ? `Nothing matches “${query}”. Try one word of it, or another form.`
          : "No packs here yet. Import one in the Vocabulary tab."}</p>}
      </div>
      {pack && <div className="tag-picker-pack-open">
        <div className="tag-picker-title"><strong>{pack.name}</strong><span>{castText(pack) || categoryLabel(pack.category)}</span></div>
        {pack.description && <p className="tag-picker-about">{pack.description}</p>}
        <div id={`${id}-choices`} className="tag-picker-choices" role="listbox" aria-label={`Use of ${pack.name}`}>
          {choices.map((choice, at) => <div key={choice.item.id} id={`${id}-choice-${at}`} role="option" aria-selected={zone === "groups" && at === index}
            data-active={zone === "groups" && at === index} data-hit={choice.hit || undefined}
            className={at ? "tag-picker-group" : "tag-picker-whole"} onClick={() => onPick(choice.item)}>
            <span>{at ? choice.name : "Use the whole pack"}</span>
            <small>{at ? choice.entries : many(choice.entries, ...unit)}</small>
          </div>)}
        </div>
      </div>}
    </div>
    <p className="tag-picker-keys" aria-hidden="true"><span><b>↑ ↓</b> move</span>{zone === "packs" && <span><b>→</b> its categories</span>}
      {zone === "groups" ? <span><b>←</b> back to packs</span> : !query && <span><b>←</b> {source === "imported" ? "built-in" : "your packs"}</span>}
      <span><b>Enter</b> tag it</span><span><b>Esc</b> close</span></p>
  </div>;
}
