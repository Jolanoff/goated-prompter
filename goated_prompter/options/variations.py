"""Prompt Variations choices and limits (Refine tab)."""

INHERIT_STRUCTURE = "Inherit prompt structure"
INHERIT_CONCEPT = "Inherit concept"
CHANGE_REQUESTED = "Change what's requested"
REFERENCE_USAGES = (INHERIT_STRUCTURE, INHERIT_CONCEPT, CHANGE_REQUESTED)
# Drafts, saved batches and older clients used the original display names.
REFERENCE_USAGE_ALIASES = {
    "Format only": INHERIT_STRUCTURE,
    "Same concept": INHERIT_CONCEPT,
    "Change only": CHANGE_REQUESTED,
}
PACK_DISTRIBUTIONS = ("Ordered", "Shuffle", "Random")
BRAINSTORM_MODES = ("Auto", "On", "Off")
# Target choice that keeps the reference's own target.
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
