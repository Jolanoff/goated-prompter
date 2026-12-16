import { useState } from "react";
import { X } from "lucide-react";
import { ui } from "../../ui.js";
import { newTags } from "./packEditing.js";

/** Tags as chips with a field to add more: Enter, a comma or leaving the field adds what was typed. */
export default function TagField({ label, tags, onChange, quiet = false, placeholder = "Add a tag, press Enter" }) {
  const [text, setText] = useState("");
  function add() {
    const next = newTags(tags, text);
    if (next.length > tags.length) onChange(next);
    setText("");
  }
  return <div className="tag-field" role="group" aria-label={label}>
    <span className="pack-label">{label}</span>
    <div className="tag-field-row">
      {!!tags.length && <ul className="tag-list" data-quiet={quiet}>{tags.map((tag) => <li key={tag}><span>{tag}</span>
        <button type="button" aria-label={`Remove tag ${tag}`} onClick={() => onChange(tags.filter((item) => item !== tag))}>
          <X size={13} aria-hidden="true" /></button></li>)}</ul>}
      <input className={ui.input} aria-label={`Add to: ${label}`} placeholder={placeholder} value={text} onBlur={add}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => { if (event.key === "Enter" || event.key === ",") { event.preventDefault(); add(); } }} />
    </div>
  </div>;
}
