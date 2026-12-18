"""Prompt Variations choices and limits (Variations tab)."""

CHANGE_REQUESTED = "Recreate it"
INHERIT_CONCEPT = "New shots"
INHERIT_STRUCTURE = "New scenes"
REFERENCE_USAGES = (CHANGE_REQUESTED, INHERIT_CONCEPT, INHERIT_STRUCTURE)
# Drafts, saved batches, profiles and older clients used earlier display names.
REFERENCE_USAGE_ALIASES = {
    "Format only": INHERIT_STRUCTURE,
    "Same concept": INHERIT_CONCEPT,
    "Change only": CHANGE_REQUESTED,
    "Inherit prompt structure": INHERIT_STRUCTURE,
    "Inherit concept": INHERIT_CONCEPT,
    "Change what's requested": CHANGE_REQUESTED,
}
# The details a batch can keep from the reference image or the reference prompt; the rest are free to change.
KEEP_DETAILS = ("identity", "outfit", "pose", "scene", "camera", "lighting", "colors")
# Details kept when New shots is chosen with nothing kept: the people, their clothes and the palette stay.
CONCEPT_DEFAULT_LOCKS = ("identity", "outfit", "colors")
# How a reference image is read: as one picture, or one prompt per panel in a reading order.
PANELS_WHOLE = "Whole image"
PANEL_MODES = (PANELS_WHOLE, "Each panel, right to left", "Each panel, left to right")
# Colours of a drawn or toned source: believable natural colours, or the source's own.
COLOR_MODES = ("Natural", "As drawn")
PACK_DISTRIBUTIONS = ("Ordered", "Shuffle", "Random")
BRAINSTORM_MODES = ("Auto", "On", "Off")
# Seed control between batches, as in ComfyUI: a new seed, the same seed, or the last seed plus one.
SEED_MODES = ("Randomize", "Fixed", "Increment")
MAX_SEED = 2**32 - 1
# Target choice that keeps the reference's own target.
MATCH_REFERENCE = "Match reference"
# Length choice that keeps the reference's own density.
INHERIT_LENGTH = "Inherit"
MAX_VARIATIONS = 50
MAX_PACKS = 200
MAX_PROFILES = 100
MAX_LISTS_PER_BATCH = 8
MAX_PACK_ENTRIES = 1000
MAX_ENTRY_CHARS = 500
MAX_PACK_NAME_CHARS = 80
MAX_PACK_DESCRIPTION_CHARS = 300
