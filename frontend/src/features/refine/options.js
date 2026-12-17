// Refine quick actions and Advanced instruction section labels.

export const quickActions = [
  ["More natural", "Make the language more natural and the scene more believable. Preserve all unrelated details."],
  ["More cinematic", "Make the unlocked lighting and framing more cinematic. Keep all other details unchanged."],
  ["Shorten", "Shorten the prompt, keeping all essential visual details and locked facts."],
  ["Remove filler", "Remove redundant wording and generic quality buzzwords. Preserve the concrete visual details."],
  ["Wider shot", "Pull the camera back for a wider shot. Preserve every unrelated detail."],
  ["Simplify background", "Simplify the background while preserving the subject and all unrelated details."],
];

// Prompt Variations choices; mirrors goated_prompter/options/variations.py.
export const referenceUsages = [
  ["Inherit prompt structure", "Borrow the writing pattern and level of detail. Create distinct scenes from your request for the chosen model."],
  ["Inherit concept", "Keep the theme, palette and signature details. Explore different ways to stage your request."],
  ["Change what's requested", "Edit only what you ask for. Keep everything else as close to the original as possible."],
];
export const [[inheritStructure], [inheritConcept], [changeRequested]] = referenceUsages;
export const instructionLabels = { system: "System prompt", faithful: "Faithful direction", creative: "Creative direction", experimental: "Experimental direction",
  writer: "Writer", same_concept: inheritConcept, change_only: changeRequested, format_only: inheritStructure, brainstorm: "Brainstorm" };
export const packDistributions = ["Ordered", "Shuffle", "Random"];
export const brainstormModes = ["Auto", "On", "Off"];
export const matchReference = "Match reference";
export const inheritLength = "Inherit";
export const maxVariations = 50;
export const maxListsPerBatch = 8;
