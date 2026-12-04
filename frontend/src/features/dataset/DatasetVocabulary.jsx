import { useState } from "react";
import { BookOpen } from "lucide-react";
import { ui } from "../../ui.js";
import { selectedNames } from "../vocabulary/catalog.js";
import { requestTags } from "./packTags.js";
import VocabularyLibrary from "./VocabularyLibrary.jsx";

/** The packs the run uses: those tagged in the request and those picked in the Vocabulary Library. Every image is
 * dealt its own entry from each of them. */
export default function DatasetVocabulary({ catalog, selected, request = "", onChange, disabled, error, guided = false }) {
  const [open, setOpen] = useState(false);
  const picked = selectedNames(catalog, selected);
  const tagged = [...new Set(requestTags(catalog, request).flatMap(({ packs }) => packs)
    .filter((pack) => !selected.includes(pack.id)).map((pack) => pack.name))];
  return <section className="pack-picker" aria-label="Vocabulary">
    <div className="pack-picker-heading">
      <h4>Vocabulary</h4>
      <button className={ui.button} type="button" disabled={disabled || guided || !catalog} onClick={() => setOpen(true)}>
        <BookOpen size={15} aria-hidden="true" />Vocabulary Library</button>
    </div>
    {guided ? <p className="pack-picker-help">Vocabulary is used only when scenes are invented; your scene ideas are used as written.</p>
      : error ? <p className="pack-picker-problem" role="alert">{error}</p>
      : <>
        {(tagged.length > 0 || picked.length > 0) && <p className="pack-picker-help">
          This run uses every entry of these packs, and each image is dealt its own entry from each one:</p>}
        {tagged.length > 0 && <p className="pack-picker-help"><strong>Tagged in your request:</strong> {tagged.join(", ")}</p>}
        {picked.length > 0 && <p className="pack-picker-help"><strong>Picked in the library:</strong> {picked.join(", ")}</p>}
        <p className="pack-picker-help">Add a pack by typing [ in the Request (it suggests packs as you type), or pick
          packs in the Vocabulary Library.</p>
      </>}
    {catalog && <VocabularyLibrary open={open} catalog={catalog} selected={selected}
      onApply={(ids) => { onChange(ids); setOpen(false); }} onCancel={() => setOpen(false)} />}
  </section>;
}
