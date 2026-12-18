"""Frontend option lists that mirror backend catalogs stay identical."""

import json
import re
import unittest

from goated_prompter.features.refine.contract import PROFILE_SETTINGS
from goated_prompter.options import detail_locks, minimax, styles, variations
from tests.support.paths import ROOT

FRONTEND = ROOT / "frontend" / "src"


def exported(path, name):
    """Read one JSON-compatible exported literal from a frontend options module."""
    text = (FRONTEND / path).read_text(encoding="utf-8")
    match = re.search(rf"^export const {name} = (.*?);$", text, re.M | re.S)
    if match is None:
        raise AssertionError(f"{path} does not export {name}")
    literal = re.sub(r"([{,]\s*)([A-Za-z_]\w*)\s*:", r'\1"\2":', match.group(1))
    literal = re.sub(r",\s*([\]}])", r"\1", literal)
    return json.loads(literal)


class OptionParityTests(unittest.TestCase):
    def test_minimax_options_match_backend(self):
        self.assertEqual(tuple(exported("features/minimax/options.js", "models")), minimax.MODELS)
        self.assertEqual(tuple(value for value, _label in exported("features/minimax/options.js", "modes")), minimax.MODES)
        self.assertEqual(tuple(exported("features/minimax/options.js", "ratios")), minimax.RATIOS)
        self.assertEqual(exported("features/minimax/options.js", "referenceLimits"), minimax.LIMITS)

    def test_styles_match_backend(self):
        self.assertEqual(tuple(exported("shared/workflow/options.js", "styles")), styles.STYLE_NAMES)
        self.assertEqual({key: tuple(value) for key, value in exported("shared/workflow/options.js", "unsupportedStyles").items()},
                         styles.UNSUPPORTED_STYLES)

    def test_detail_locks_match_backend(self):
        self.assertEqual(tuple(value for value, _label in exported("shared/workflow/options.js", "lockOptions")),
                         detail_locks.LOCKS)


    def test_variation_options_match_backend(self):
        path = "features/refine/options.js"
        self.assertEqual(tuple(value for value, _hint in exported(path, "referenceUsages")), variations.REFERENCE_USAGES)
        self.assertEqual(tuple(exported(path, "packDistributions")), variations.PACK_DISTRIBUTIONS)
        self.assertEqual(tuple(exported(path, "conceptDefaultLocks")), variations.CONCEPT_DEFAULT_LOCKS)
        self.assertEqual(tuple(exported(path, "keepDetails")), variations.KEEP_DETAILS)
        self.assertEqual(tuple(exported(path, "panelModes")), variations.PANEL_MODES)
        self.assertEqual(tuple(exported(path, "colorModes")), variations.COLOR_MODES)
        self.assertEqual(tuple(exported(path, "profileSettings")), PROFILE_SETTINGS)
        self.assertEqual(tuple(exported(path, "brainstormModes")), variations.BRAINSTORM_MODES)
        self.assertEqual(tuple(exported(path, "seedModes")), variations.SEED_MODES)
        self.assertEqual(exported(path, "maxSeed"), variations.MAX_SEED)
        self.assertEqual(exported(path, "matchReference"), variations.MATCH_REFERENCE)
        self.assertEqual(exported(path, "inheritLength"), variations.INHERIT_LENGTH)
        self.assertEqual(exported(path, "maxVariations"), variations.MAX_VARIATIONS)
        self.assertEqual(exported(path, "maxListsPerBatch"), variations.MAX_LISTS_PER_BATCH)


if __name__ == "__main__":
    unittest.main()
