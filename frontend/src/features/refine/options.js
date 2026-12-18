// Prompt Variations choices, mirroring goated_prompter/options/variations.py, and Advanced instruction section labels.

export const referenceUsages = [
  ["Recreate it", "Every detail stays. Only the look and what you ask change."],
  ["New shots", "Same people, action and theme. Poses, place and camera change."],
  ["New scenes", "Only the writing pattern. Fresh scenes from your request."],
];
export const [[changeRequested], [inheritConcept], [inheritStructure]] = referenceUsages;
export const instructionLabels = { writer: "Writer", same_concept: inheritConcept, change_only: changeRequested,
  recreate_image: "Recreate from an image", drawn_source: "Drawn sources", panels: "Reading panels",
  format_only: inheritStructure, brainstorm: "Brainstorm" };
// The details a batch keeps from the image or the prompt; their names show on hover.
export const keepDetails = ["identity", "outfit", "pose", "scene", "camera", "lighting", "colors"];
export const keepDetailNames = { identity: "People and faces", outfit: "Outfit", pose: "Pose", scene: "Setting",
  camera: "Camera angle", lighting: "Lighting", colors: "Colors" };
export const conceptDefaultLocks = ["identity", "outfit", "colors"];
export const panelModes = ["Whole image", "Each panel, right to left", "Each panel, left to right"];
export const [panelsWhole] = panelModes;
export const colorModes = ["Natural", "As drawn"];
// What a saved profile restores; mirrors PROFILE_SETTINGS in goated_prompter/features/refine/contract.py.
export const profileSettings = ["instructions", "usage", "style", "capture", "colors", "panels", "locks", "image_locks",
  "count", "brainstorm", "target", "length", "packs", "list_text", "list_distribution", "seed", "seed_mode"];
export const packDistributions = ["Ordered", "Shuffle", "Random"];
export const brainstormModes = ["Auto", "On", "Off"];
export const seedModes = ["Randomize", "Fixed", "Increment"];
export const maxSeed = 4294967295;
export const matchReference = "Match reference";
export const inheritLength = "Inherit";
export const maxVariations = 50;
export const maxListsPerBatch = 8;
