import { useState } from "react";
import { Trash2 } from "lucide-react";
import { ui } from "../../ui.js";
import { profileSettings } from "./options.js";

/** Saved Variations profiles: pick one to load its settings, save over it, save a new one or delete it. */
export default function ProfileBar({ library, draft, onLoad, disabled }) {
  const [selected, setSelected] = useState("");
  const profile = library.records.find((item) => item.id === selected);
  const locked = disabled || library.busy || !library.loaded;
  const settings = () => Object.fromEntries(profileSettings.map((key) => [key, draft[key]]));

  async function save(asNew) {
    const name = asNew || !profile ? window.prompt("Name for this profile", profile?.name || "")?.trim() : profile.name;
    if (!name) return;
    const saved = await library.save({ ...(asNew || !profile ? {} : { id: profile.id }), name, settings: settings() });
    const match = saved?.find((item) => item.name.toLowerCase() === name.toLowerCase());
    if (match) setSelected(match.id);
  }

  async function remove() {
    if (profile && window.confirm(`Delete the profile "${profile.name}"? This cannot be undone.`)) {
      if (await library.remove(profile.id)) setSelected("");
    }
  }

  return <div className="flex max-w-full flex-col items-end gap-1.5">
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-[var(--surface)] py-2 pr-2 pl-4">
      <label htmlFor="variation-profile" className="text-[13px] text-muted">Profile</label>
      <select id="variation-profile" className={`${ui.select} h-10 w-auto min-w-44`} value={selected} disabled={locked}
        onChange={(event) => {
          setSelected(event.target.value);
          const picked = library.records.find((item) => item.id === event.target.value);
          if (picked) onLoad(picked.settings);
        }}>
        <option value="">{library.records.length ? "Choose a profile" : "No saved profiles"}</option>
        {library.records.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
      <button className={ui.button} disabled={locked} onClick={() => save(false)}>Save</button>
      <button className={ui.button} disabled={locked} onClick={() => save(true)}>Save as new</button>
      <button className={ui.iconButton} disabled={locked || !profile} aria-label="Delete profile" title="Delete profile"
        onClick={remove}><Trash2 size={16} /></button>
    </div>
    {library.error && <span className="text-xs text-[var(--danger)]" role="alert">{library.error}</span>}
  </div>;
}
