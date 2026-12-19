// Prompt details that Refine and other workflows can lock.
// Keep in sync with goated_prompter/options/detail_locks.py (checked by tests/unit/shared/test_option_parity.py).

// Visual style choices for the Builder: families, then "Family / Sub-style" values.
// Keep in sync with goated_prompter/options/styles.py STYLE_NAMES (checked by tests/unit/shared/test_option_parity.py).
export const styles = [
  "Auto", "Anime", "Realistic", "Cinematic", "Semi-realistic", "Illustration",
  "Concept art", "Comic", "Manga", "Pixel art", "Sketch", "3D render",
  "Product", "Painting", "Anime / Modern TV anime", "Anime / 90s cel anime", "Anime / Anime film", "Anime / Watercolor anime",
  "Anime / Chibi", "Cinematic / Blockbuster", "Cinematic / Indie drama", "Cinematic / Neo-noir", "Cinematic / Vintage film", "Semi-realistic / Painterly",
  "Semi-realistic / Game splash art", "Semi-realistic / Soft fantasy", "Illustration / Children's book", "Illustration / Flat vector", "Illustration / Ink and wash", "Illustration / Fashion illustration",
  "Illustration / Retro poster", "Illustration / Cut-paper mosaic", "Illustration / Spot colour ink", "Illustration / Woodblock print",
  "Illustration / Neon light art", "Concept art / Environment", "Concept art / Character", "Concept art / Keyframe", "Comic / Superhero", "Comic / Noir",
  "Comic / Ligne claire", "Comic / Webtoon", "Manga / Shonen", "Manga / Shojo", "Manga / Seinen", "Pixel art / 8-bit",
  "Pixel art / 16-bit", "Pixel art / Isometric", "Sketch / Pencil", "Sketch / Charcoal", "Sketch / Ink pen", "3D render / Stylized cartoon",
  "3D render / Realistic CGI", "3D render / Low poly", "3D render / Clay", "3D render / Miniature diorama", "Product / Studio white", "Product / Lifestyle", "Product / Dark and moody",
  "Painting / Oil", "Painting / Watercolor", "Painting / Gouache", "Painting / Impressionist", "Painting / Ink wash",
];
const subStyleSeparator = " / ";
// Styles a target cannot render (Anima draws anime, never photographs). Keep in sync with UNSUPPORTED_STYLES.
export const unsupportedStyles = { Anima: ["Realistic", "Cinematic"] };

/** The family of a style value ("Anime" for "Anime / Chibi"). */
export function styleFamily(value) {
  return (value || "Auto").split(subStyleSeparator)[0];
}

/** The style families offered for a target, as select choices; the current family stays listed so the select never
 * blanks. */
export function styleChoices(all, target, current) {
  const family = styleFamily(current);
  return all.filter((value) => !value.includes(subStyleSeparator))
    .filter((value) => value === family || !(unsupportedStyles[target] || []).includes(value))
    .map((value) => ({ value, label: value }));
}

/** Whether a capture choice applies: only a Realistic style that the target can render has one. */
export function captureApplies(style, target) {
  return styleFamily(style) === "Realistic" && !(unsupportedStyles[target] || []).includes("Realistic");
}

/** The sub-styles of the current family as select choices ("Any" keeps the family alone); [] when it has none. */
export function subStyleChoices(all, current) {
  const family = styleFamily(current);
  const subs = all.filter((value) => value.startsWith(family + subStyleSeparator));
  return subs.length ? [{ value: family, label: "Any" },
    ...subs.map((value) => ({ value, label: value.slice(family.length + subStyleSeparator.length) }))] : [];
}

export const lockOptions = [
  ["identity", "Identity / subject"], ["outfit", "Outfit"], ["pose", "Pose"],
  ["scene", "Setting"], ["composition", "Composition"], ["camera", "Camera"],
  ["lighting", "Lighting"], ["colors", "Colors"], ["materials", "Materials"], ["style", "Style"],
];
