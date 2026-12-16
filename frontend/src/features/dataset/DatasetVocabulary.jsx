import { useState } from "react";
import { BookOpen } from "lucide-react";
import { ui } from "../../ui.js";
import { selectedNames } from "../vocabulary/catalog.js";
import { requestTags } from "./packTags.js";
import VocabularyLibrary from "./VocabularyLibrary.jsx";

/** The packs the run uses: those tagged in the request, then those picked in the Vocabulary Library of the categories
 * no tag takes over (goated_prompter/features/dataset/v2/pack_tags.py). */
export default function DatasetVocabulary({ catalog, selected, request = "", onChange, disabled, error, guided = false }) {
  const [open, setOpen] = useState(false);
  const tags = requestTags(catalog, request).flatMap(({ packs }) => packs);
  const tagged = [...new Set(tags.map((pack) => pack.name))];
  const replaced = new Set(tags.map((pack) => pack.category));
  const category = new Map((catalog?.packs || []).map((pack) => [pack.id, pack.category]));
  const picked = selectedNames(catalog, selected.filter((id) => !replaced.has(category.get(id))));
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
          The scene writer is offered entries from these packs. Tags of one category share the images evenly.</p>}
        {tagged.length > 0 && <p className="pack-picker-help"><strong>Tagged in your request:</strong> {tagged.join(", ")}</p>}
        {picked.length > 0 && <p className="pack-picker-help"><strong>Picked in the library:</strong> {picked.join(", ")}</p>}
        <p className="pack-picker-help">Add a pack or one of its groups by typing [ in the Request, or pick packs in the
          Vocabulary Library. A tag replaces the library&apos;s packs of its category. With nothing picked, a pack whose tags
          your request says is used by itself, and the review shows it before anything is written.</p>
      </>}
    {catalog && <VocabularyLibrary open={open} catalog={catalog} selected={selected}
      onApply={(ids) => { onChange(ids); setOpen(false); }} onCancel={() => setOpen(false)} />}
  </section>;
}
