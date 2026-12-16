import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Tag, TriangleAlert, X } from "lucide-react";
import { ui } from "../../ui.js";
import { insertTag, openTag, removeTag, requestTags, tagChoices, tagRows, tagSections, tagShares } from "./packTags.js";
import TagPicker from "./TagPicker.jsx";

const PICKER = "dataset-tag-picker";
const START = { pack: "", zone: "", index: -1 }; // where the keys stand: nowhere yet, so the best match is open

/** The Dataset request. Typing "[" opens the packs and their categories (TagPicker); every image is offered entries of
 * one of the tagged ones. The tags found are listed under the field with the images they are offered to. */
export default function DatasetRequest({ value, onChange, catalog, guided, amount }) {
  const area = useRef(null);
  const [placed, setPlaced] = useState(null); // { at }: where the caret goes once the text just written is in the field
  const [caret, setCaret] = useState(null);
  const [dismissed, setDismissed] = useState(false);
  const [source, setSource] = useState("");
  const [cursor, setCursor] = useState(START);
  const typing = !catalog || caret === null || dismissed ? null : openTag(value, caret);
  const query = typing?.query.trim() ?? "";
  const rows = useMemo(() => (typing ? tagRows(catalog, query) : []), [catalog, query, !!typing]); // eslint-disable-line react-hooks/exhaustive-deps -- typing only says whether the list is open
  const counts = useMemo(() => {
    const own = (catalog?.packs || []).filter((pack) => pack.source === "imported").length;
    return { imported: own, "built-in": (catalog?.packs || []).length - own };
  }, [catalog]);
  const shown = source || (counts.imported ? "imported" : "built-in");
  const sections = typing ? tagSections(catalog, rows, query, shown) : [];
  const list = sections.flatMap((section) => section.rows);
  const row = list.find(({ pack }) => pack.id === cursor.pack) || list[0];
  const choices = row ? tagChoices(row) : [];
  const zone = cursor.zone || (row?.first ? "groups" : "packs");
  const index = cursor.index >= 0 ? Math.min(cursor.index, choices.length - 1) : Math.max(0, choices.findIndex(({ name }) => name && name === row?.first));
  const shares = catalog ? guided ? requestTags(catalog, value).map(({ tag, packs: [pack] }) => ({ tag, name: pack?.name || tag, text: "read as words only" }))
    : tagShares(catalog, value, amount) : [];

  useLayoutEffect(() => { // before the next key arrives, or it would be typed in front of the tag
    if (!placed) return;
    area.current?.focus();
    area.current?.setSelectionRange(placed.at, placed.at);
  }, [placed]);

  function place(next) {
    onChange(next.text);
    setPlaced({ at: next.caret });
    setCaret(next.caret);
    setCursor(START);
  }

  function pick(item) {
    place(insertTag(value, typing.start, caret, item.name));
  }

  function startTag() {
    const at = area.current?.selectionStart ?? value.length;
    const gap = at && !/\s$/.test(value.slice(0, at)) ? " " : "";
    setDismissed(false);
    place({ text: `${value.slice(0, at)}${gap}[${value.slice(at)}`, caret: at + gap.length + 1 });
  }

  const openPack = (pack) => setCursor({ pack: pack.id, zone: "packs", index: -1 });
  function move(step) {
    if (zone === "groups") setCursor({ pack: row.pack.id, zone, index: (index + step + choices.length) % choices.length });
    else openPack(list[(list.indexOf(row) + step + list.length) % list.length].pack);
  }

  function keys(event) {
    if (!typing || event.nativeEvent.isComposing) return;
    const take = {
      ArrowDown: () => row && move(1),
      ArrowUp: () => row && move(-1),
      ArrowRight: () => zone === "packs" && row && setCursor({ pack: row.pack.id, zone: "groups", index: choices.length > 1 ? 1 : 0 }),
      ArrowLeft: () => {
        if (zone === "groups" && row) openPack(row.pack);
        else if (!query) {
          setSource(shown === "imported" ? "built-in" : "imported");
          setCursor(START);
        }
      },
      Enter: () => row && pick(zone === "groups" ? choices[index].item : row.pack),
      Escape: () => setDismissed(true),
    };
    take.Tab = row && !event.shiftKey ? take.Enter : undefined;
    if (!take[event.key] || event.ctrlKey || event.metaKey || event.altKey || (!row && !["Escape", "ArrowLeft"].includes(event.key))) return;
    event.preventDefault();
    take[event.key]();
  }

  const track = (event) => {
    if (event.target.selectionStart !== caret) setCursor(START);
    setCaret(event.target.selectionStart);
  };
  const active = row && (zone === "groups" ? `${PICKER}-choice-${index}` : `${PICKER}-${row.pack.id}`);
  return <div className={ui.field}>
    <span className="flex items-center justify-between gap-2"><label htmlFor="dataset-request">Request</label>
      <button type="button" className={ui.textButton} disabled={!catalog} onClick={startTag}>
        <Tag size={13} aria-hidden="true" />Tag a vocabulary pack</button></span>
    <div>
      <textarea ref={area} id="dataset-request" className={ui.ideaInput} aria-label="Request" maxLength={10000}
        role="combobox" aria-autocomplete="list" aria-haspopup="listbox" aria-expanded={!!typing} aria-controls={typing ? `${PICKER}-packs ${PICKER}-choices` : undefined}
        aria-activedescendant={typing && active ? active : undefined}
        value={value} onKeyDown={keys} onKeyUp={track} onClick={track} onBlur={() => setCaret(null)}
        onChange={(event) => {
          onChange(event.target.value);
          setCaret(event.target.selectionStart);
          setDismissed(false);
          setCursor(START);
        }}
        placeholder="A woman doing funny stuff · a dog going on small adventures · a knight doing office work in [Workspaces]" />
      {typing && <TagPicker id={PICKER} sections={sections} row={row} choices={choices} zone={zone} index={index} query={query}
        source={shown} counts={counts} onPack={openPack} onPick={pick}
        onSource={(next) => { setSource(next); setCursor(START); }} />}
    </div>
    {shares.length > 0 && <div className="tag-shares" data-covered={!!typing || undefined}>
      <span id="dataset-tag-shares">{guided ? "Tags in your request" : `How the ${amount === 1 ? "image uses" : `${amount} images share`} your tags`}</span>
      <ul aria-labelledby="dataset-tag-shares">{shares.map(({ tag, name, text, problem }) => <li key={tag} data-problem={problem || undefined}>
        {problem && <TriangleAlert size={14} aria-hidden="true" />}<span><strong>{name}</strong> {text}</span>
        <button type="button" aria-label={`Remove ${name}`} onClick={() => onChange(removeTag(value, tag))}><X size={14} aria-hidden="true" /></button>
      </li>)}</ul>
    </div>}
    <small className="tag-help" data-covered={!!typing || undefined}>{guided
      ? "Your own scene ideas use no vocabulary, so tagged packs are read as words only."
      : `Type [ to tag a vocabulary pack or one category of it. A request can be tags alone.${shares.length
        ? " A pose is offered only when it is made for the number of people in your request." : ""}`}</small>
  </div>;
}
