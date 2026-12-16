// Dataset types, seed modes, Directors Dataset does not offer and identity-policy labels.
// Keep triggerTypes, seedModes, maxSeed, excludedDirectors, triggerKinds, triggerExpansions, maxTriggers and ruleKinds in sync with goated_prompter/options/dataset.py
// (checked by tests/unit/shared/test_option_parity.py).

export const triggerTypes = ["Character", "Multiple characters", "Animal", "Object / product", "Visual style",
  "Location / environment", "Brand / logo", "Typography / text", "Concept", "Custom"];

export const seedModes = [["randomize", "Randomize"], ["fixed", "Fixed"], ["increment", "Increment"]];

// What a trigger stands for, and how it is used: exact text placed by the app, its meaning written by the model, or both.
export const triggerKinds = [["character", "Character"], ["style", "Style"], ["outfit", "Outfit"], ["object", "Object / concept"],
  ["other", "Other"]];

export const triggerExpansions = [["off", "Exact text"], ["on", "Meaning only"], ["both", "Exact text + meaning"]];

export const maxTriggers = 20;

// The kinds a line of the rules box may start with; each has a button.
export const ruleKinds = ["MUST", "RANDOM", "NEVER"];
/** The rules box with a new line of that kind at its end, ready to type into. */
export const withRuleLine = (text, kind) => `${text.replace(/\s+$/, "")}${text.trim() ? "\n" : ""}${kind}: `;

export const maxSeed = 4294967295;

// Directors that need reference images, edit a source image or write video; Dataset writes text-to-image prompts.
export const excludedDirectors = ["reverse_engineer", "surgical_edit", "image_edit_director", "face_identity_analyst",
  "subject_appearance_analyst", "reference_composer", "krea_2_pose_lock", "krea_2_identity_edit", "style_transfer_director",
  "video_director", "minimax_director", "minimax_h3_director"];

export const identityLabels = {
  fixed: "Fixed; preserve the specified identities",
  random_per_prompt: "Randomized per independent prompt; consistent within its idea and scene",
  not_applicable: "No character identity applies",
  mixed: "Mixed identity policies; follow the requirements for each subject and guided input",
};
