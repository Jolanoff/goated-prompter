// The Dataset's Aspect ratio setting holds a ratio name ("2:3") or an exact size ("1024x1024"), which ComfyUI renders
// at exactly. These turn the size fields into that text and back.
import { imageSizeLimits } from "./options.js";

const pattern = /^\s*(\d{1,5})\s*[x×]\s*(\d{1,5})\s*$/i;

/** { width, height } of an exact size ("1024x1024"), or null for a ratio name or anything else. */
export function parseSize(value) {
  const match = pattern.exec(String(value ?? ""));
  return match ? { width: Number(match[1]), height: Number(match[2]) } : null;
}

/** A typed side as the app keeps it: rounded to the nearest step and kept within the limits; null when not a number. */
export function snapSide(value, { min, max, step } = imageSizeLimits) {
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) return null;
  return Math.min(max, Math.max(min, Math.round(number / step) * step));
}

/** The exact size a ratio starts from when the user switches to Custom size: about one megapixel in that ratio
 * (Auto and anything else start square). */
export function sizeForRatio(ratio) {
  const [width, height] = String(ratio).split(":").map(Number);
  if (!(width > 0 && height > 0)) return "1024x1024";
  const scale = Math.sqrt((1024 * 1024) / (width * height));
  return `${snapSide(width * scale)}x${snapSide(height * scale)}`;
}
