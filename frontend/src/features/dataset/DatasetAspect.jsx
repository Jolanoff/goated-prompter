import { useEffect, useState } from "react";
import { Frame } from "lucide-react";
import { ui } from "../../ui.js";
import { aspectRatios } from "../../shared/workflow/options.js";
import { imageSizeLimits } from "./options.js";
import { parseSize, sizeForRatio, snapSide } from "./imageSize.js";

const custom = "Custom size";

/** The shape the set is made in: a ratio, or an exact width × height (Custom size) that ComfyUI renders at. Typed
 * sides are kept when the field is left or Enter is pressed, snapped to the size steps. */
export default function DatasetAspect({ value, onChange }) {
  const size = parseSize(value);
  const [typed, setTyped] = useState({ width: "", height: "" });
  useEffect(() => {
    if (size) setTyped({ width: String(size.width), height: String(size.height) });
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps -- the fields follow the saved value only

  function keep() {
    const width = snapSide(typed.width) ?? size.width;
    const height = snapSide(typed.height) ?? size.height;
    setTyped({ width: String(width), height: String(height) });
    if (width !== size.width || height !== size.height) onChange(`${width}x${height}`);
  }

  const side = (name, label) => <input className={ui.input} type="number" aria-label={label}
    min={imageSizeLimits.min} max={imageSizeLimits.max} step={imageSizeLimits.step} value={typed[name]}
    onChange={(event) => setTyped((current) => ({ ...current, [name]: event.target.value }))} onBlur={keep}
    onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); keep(); } }} />;

  return <div className={ui.field}>
    <span><Frame size={14} aria-hidden="true" />Aspect ratio</span>
    <select className={ui.select} aria-label="Dataset aspect ratio" value={size ? custom : value || "Auto"}
      onChange={(event) => onChange(event.target.value === custom ? sizeForRatio(value) : event.target.value)}>
      {aspectRatios.map((item) => <option key={item}>{item}</option>)}
      <option>{custom}</option>
    </select>
    {size && <div className="mt-2 flex items-center gap-2">
      {side("width", "Image width")}<span className="text-muted" aria-hidden="true">×</span>{side("height", "Image height")}
    </div>}
    <small className="text-xs leading-relaxed text-muted">{size
      ? `ComfyUI renders exactly this size (${imageSizeLimits.min}–${imageSizeLimits.max} px, in steps of ${imageSizeLimits.step}); poses and framing are written for its shape.`
      : "The shape you generate in. The poses and framing are written to fit it; Auto lets each scene choose."}</small>
  </div>;
}
