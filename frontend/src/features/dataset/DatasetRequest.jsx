import { useRef, useState } from "react";
import { Tag, TriangleAlert } from "lucide-react";
import { ui } from "../../ui.js";
import { insertTag, openTag, requestTags, tagSuggestions, tagWords } from "./packTags.js";

/** The Dataset request. Typing "[" suggests vocabulary packs; a tagged pack is used whole for the run and every image
 * is dealt its own entry from it. The tags found are listed under the field, with any that name no pack. */
export default function DatasetRequest({ value, onChange, catalog, guided }) {
  const area = useRef(null);
  const [caret, setCaret] = useState(null);
  const [active, setActive] = useState(0);
  const [dismissed, setDismissed] = useState(false);
  const typing = caret === null || dismissed ? null : openTag(value, caret);
  const suggestions = typing && catalog ? tagSuggestions(catalog, typing.query) : [];
  const tags = catalog ? requestTags(catalog, value) : [];
  const shown = Math.min(active, Math.max(0, suggestions.length - 1));

  function place(next) {
    onChange(next.text);
    setCaret(next.caret);
    setActive(0);
    requestAnimationFrame(() => {
      area.current?.focus();
      area.current?.setSelectionRange(next.caret, next.caret);
    });
  }

  function pick(pack) {
    place(insertTag(value, typing.start, caret, pack.name));
  }

  function startTag() {
    const at = area.current?.selectionStart ?? value.length;
    const gap = at && !/\s$/.test(value.slice(0, at)) ? " " : "";
    setDismissed(false);
    place({ text: `${value.slice(0, at)}${gap}[${value.slice(at)}`, caret: at + gap.length + 1 });
  }

  function keys(event) {
    if (!suggestions.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive((shown + step + suggestions.length) % suggestions.length);
    } else if (event.key === "Enter" || event.key === "Tab") {
      event.preventDefault();
      pick(suggestions[shown]);
    } else if (event.key === "Escape") {
      event.preventDefault();
      setDismissed(true);
    }
  }

  const track = (event) => setCaret(event.target.selectionStart);
  return <div className={ui.field}>
    <span className="flex items-center justify-between gap-2"><label htmlFor="dataset-request">Request</label>
      <button type="button" className={ui.textButton} disabled={!catalog} onClick={startTag}>
        <Tag size={13} aria-hidden="true" />Tag a vocabulary pack</button></span>
    <div className="relative">
      <textarea ref={area} id="dataset-request" className={ui.ideaInput} aria-label="Request" maxLength={10000}
        role="combobox" aria-autocomplete="list" aria-expanded={suggestions.length > 0} aria-controls="dataset-pack-tags"
        aria-activedescendant={suggestions.length ? `dataset-pack-tag-${shown}` : undefined}
        value={value} onKeyDown={keys} onKeyUp={track} onClick={track} onBlur={() => setCaret(null)}
        onChange={(event) => {
          onChange(event.target.value);
          setCaret(event.target.selectionStart);
          setDismissed(false);
          setActive(0);
        }}
        placeholder="A woman doing funny stuff · a dog going on small adventures · a knight doing office work in [Workspaces]" />
      {suggestions.length > 0 && <ul id="dataset-pack-tags" role="listbox" aria-label="Vocabulary packs"
        className="absolute left-0 right-0 top-full z-20 mt-1 max-h-72 overflow-auto rounded-lg border border-line bg-[var(--color-surface)] p-1 shadow-lg">
        {suggestions.map((pack, index) => {
          const words = tagWords(catalog, pack);
          return <li key={pack.id} id={`dataset-pack-tag-${index}`} role="option" aria-selected={index === shown}
            className={`cursor-pointer rounded-md px-2.5 py-1.5 text-xs ${index === shown ? "bg-[var(--color-selected)]" : ""}`}
            onMouseEnter={() => setActive(index)} onMouseDown={(event) => { event.preventDefault(); pick(pack); }}>
            <strong>{pack.name}</strong>
            <span className="text-muted"> · {pack.category} · {pack.entries.length} {pack.entries.length === 1 ? "entry" : "entries"}</span>
            {words && <small className="block text-muted">Each image gets {words} from it</small>}
          </li>;
        })}
      </ul>}
    </div>
    {tags.length > 0 && <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Packs tagged in the request">
      {tags.map(({ tag, packs }) => packs.length
        ? <li key={tag} className="rounded-full border border-line px-2.5 py-1 text-[11px]">
          <strong>{packs[0].name}</strong><span className="text-muted"> · {packs[0].category}
            {tagWords(catalog, packs[0]) && ` · each image gets ${tagWords(catalog, packs[0])}`}</span></li>
        : <li key={tag} className="inline-flex items-center gap-1 rounded-full border border-[var(--color-warning)] px-2.5 py-1 text-[11px]">
          <TriangleAlert size={12} aria-hidden="true" />{tag} names no pack</li>)}
    </ul>}
    <small className="text-xs leading-relaxed text-muted">{guided
      ? "Your own scene ideas use no vocabulary, so tagged packs are read as words only."
      : "Type [ to tag a vocabulary pack: the run uses the whole pack and deals each image its own entry from it."}</small>
  </div>;
}
