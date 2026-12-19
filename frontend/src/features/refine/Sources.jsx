import { Camera, Mountain, Palette, PersonStanding, Shirt, Sun, User } from "lucide-react";
import { keepDetailNames, keepDetails } from "./options.js";

const icons = { identity: User, outfit: Shirt, pose: PersonStanding, scene: Mountain, camera: Camera, lighting: Sun,
  colors: Palette };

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
