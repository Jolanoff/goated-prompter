import { Camera, ImagePlus, Mountain, Palette, PersonStanding, RefreshCw, Shirt, Sun, User, X } from "lucide-react";
import { ui } from "../../ui.js";
import { imageTypes } from "../../shared/images.js";
import { keepDetailNames, keepDetails, panelModes } from "./options.js";

const icons = { identity: User, outfit: Shirt, pose: PersonStanding, scene: Mountain, camera: Camera, lighting: Sun,
  colors: Palette };

/** The source image: drop or choose one, how its panels are read, replace or remove it. */
export function SourceImage({ image, panels, onImage, onPanels, onRemove, enabled, disabled }) {
  const pick = (file) => file && onImage(file);
  const input = <input type="file" accept={imageTypes.join(",")} className="sr-only" disabled={disabled || !enabled}
    onChange={(event) => { pick(event.target.files?.[0]); event.target.value = ""; }} />;
  return <div className="flex min-w-0 flex-[1_1_220px] flex-col gap-2.5 sm:max-w-[280px]">
    <div className="flex min-h-9 items-center gap-2"><span className="source-tag">Image</span>
      <span className="text-[13px] text-muted">Reference image</span>
      {image && <span className="ml-auto flex gap-1.5">
        <label className={`${ui.iconButton} tip cursor-pointer`} aria-label="Replace image">
          {input}<RefreshCw size={16} aria-hidden="true" /><span className="tip-text" aria-hidden="true">Replace image</span>
        </label>
        <button className={`${ui.iconButton} tip`} aria-label="Remove image" disabled={disabled} onClick={onRemove}>
          <X size={16} aria-hidden="true" /><span className="tip-text" aria-hidden="true">Remove image</span>
        </button>
      </span>}
    </div>
    {image
      ? <img src={image.data} alt={`Reference image: ${image.name}`}
        className="aspect-[4/5] w-full rounded-[10px] border border-line bg-[var(--raised)] object-contain" />
      : <label className={`source-drop ${enabled ? "" : "opacity-60"}`}
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event) => { event.preventDefault(); if (enabled && !disabled) pick(event.dataTransfer.files?.[0]); }}>
        {input}<ImagePlus size={22} aria-hidden="true" />
        <span>{enabled ? "Drop, paste (Ctrl+V) or click to choose" : "The active prompt engine reads text only"}</span>
        <small>{enabled ? "Kept on this page only, not saved." : "Choose an engine with a vision projector in Settings."}</small>
      </label>}
    <label className={`${ui.field} text-xs`}><span className="font-normal text-muted">Panels</span>
      <select className={`${ui.select} h-9 text-[13px]`} value={panels} disabled={disabled}
        onChange={(event) => onPanels(event.target.value)}>
        {panelModes.map((mode) => <option key={mode}>{mode}</option>)}
      </select>
    </label>
  </div>;
}

/** One row of small toggles per source: a ticked detail is kept from that source, an unticked one may change. */
export function KeepToggles({ rows, onToggle, disabled }) {
  const keptFrom = (detail) => rows.find((row) => row.kept.includes(detail))?.source;
  return <div className="flex flex-col gap-2.5">
    {rows.map(({ source, label, kept }) => <div key={source} className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <span className="w-32 text-[13px] text-muted">{label}</span>
      <span role="group" aria-label={label} className="flex flex-wrap gap-1.5">
        {keepDetails.map((detail) => {
          const Icon = icons[detail];
          const on = kept.includes(detail);
          const from = keptFrom(detail);
          const tip = `${keepDetailNames[detail]}: ${from ? `kept from the ${from}` : "changes"}`;
          return <button key={detail} className="keep-toggle tip" aria-pressed={on} aria-label={tip} disabled={disabled}
            onClick={() => onToggle(detail, source)}>
            <Icon size={20} aria-hidden="true" /><span className="tip-text" aria-hidden="true">{tip}</span>
          </button>;
        })}
      </span>
    </div>)}
  </div>;
}
