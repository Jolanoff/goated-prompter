// Refine quick actions and Advanced instruction section labels.

export const quickActions = [
  ["More natural", "Make the language more natural and the scene more believable. Preserve all unrelated details."],
  ["More cinematic", "Make the unlocked lighting and framing more cinematic. Keep all other details unchanged."],
  ["Shorten", "Shorten the prompt, keeping all essential visual details and locked facts."],
  ["Remove filler", "Remove redundant wording and generic quality buzzwords. Preserve the concrete visual details."],
  ["Wider shot", "Pull the camera back for a wider shot. Preserve every unrelated detail."],
  ["Simplify background", "Simplify the background while preserving the subject and all unrelated details."],
];

export const instructionLabels = { system: "System prompt", faithful: "Faithful direction", creative: "Creative direction", experimental: "Experimental direction",
  writer: "Writer", same_concept: "Same concept", change_only: "Change only", format_only: "Format only", brainstorm: "Brainstorm" };

// Prompt Variations choices; mirrors goated_prompter/options/variations.py.
export const referenceUsages = [
  ["Same concept", "Keep the central idea, write genuinely different scenes."],
  ["Change only", "Change exactly what you ask, keep every other detail."],
  ["Format only", "Copy only how it is written. Content comes from your instructions."],
];
export const packDistributions = ["Ordered", "Shuffle", "Random"];
export const brainstormModes = ["Auto", "On", "Off"];
export const matchReference = "Match reference";
export const inheritLength = "Inherit";
export const maxVariations = 50;
export const maxListsPerBatch = 8;
