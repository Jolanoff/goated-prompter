"""Prompt Variations choices and limits (Refine tab)."""

REFERENCE_USAGES = ("Same concept", "Change only", "Format only")
PACK_DISTRIBUTIONS = ("Ordered", "Shuffle", "Random")
BRAINSTORM_MODES = ("Auto", "On", "Off")
# Target choice that keeps the reference's own target (only its required output format applies).
MATCH_REFERENCE = "Match reference"
# Length choice that keeps the reference's own density.
INHERIT_LENGTH = "Inherit"
MAX_VARIATIONS = 50
MAX_PACKS = 200
MAX_LISTS_PER_BATCH = 8
MAX_PACK_ENTRIES = 1000
MAX_ENTRY_CHARS = 500
MAX_PACK_NAME_CHARS = 80
MAX_PACK_DESCRIPTION_CHARS = 300
