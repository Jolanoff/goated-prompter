"""Vocabulary packs the Dataset request brings in.

Tagged: "[Pack name]" (or the pack's file name, in any case, with spaces, hyphens or "and" for "&") uses that whole
pack for the run, as if it were selected in the Vocabulary Library. Each image is dealt its own entry from it, so the
models read the request with every tag replaced by what the pack gives each image, in its category's words ("a place",
"an action"; vocabulary/core/category_definitions.json tag_words).

Said: a set written straight from what it is dealt (scenes/direct.py) also takes its Actions & Poses packs by their
words (with_pack_words), so a request needs no pack selected by hand. A model asked which of the selected packs'
groups showed the act named none in a live run with a fitting pack; the pack's own words decide it instead.
"""

import re

from ...vocabulary.catalog import load_catalog, slot_key
from ...vocabulary.retrieval import covering_search, pack_words
from .rules import box_lines, rule_words
from .scenes.direct import direct_draft
from .scenes.settings import ACTIONS_CATEGORY

TAG = re.compile(r"\[([^\[\]\n]{1,120})\]")
FALLBACK_WORDS = "one of its entries"


def _keys(pack):
    return {slot_key(pack["name"]), slot_key(pack["id"].rsplit("/", 1)[-1])}


def tagged_packs(text, catalog):
    """[(tag as written, [pack ids])] for every [tag] in text, in order; a tag that names no pack has no ids."""
    return [(match.group(0), [pack["id"] for pack in catalog["packs"] if slot_key(match.group(1)) in _keys(pack)])
            for match in TAG.finditer(text)]


def with_pack_tags(data, catalog=None):
    """The draft as a run reads it: its request ("subject") with each pack tag replaced by its category's words and its
    vocabulary_packs with the tagged packs added after the ones picked in the library. A request without tags is
    returned unchanged. Raises ValueError for a tag that names no pack."""
    if not TAG.search(data["subject"]):
        return data
    catalog = catalog if catalog is not None else load_catalog()
    tags = dict(tagged_packs(data["subject"], catalog))
    unknown = [tag for tag, ids in tags.items() if not ids]
    if unknown:
        raise ValueError(f"No vocabulary pack is named {', '.join(unknown)}. Type [ in the request to pick one.")
    words = {category["id"]: category.get("tag_words") or FALLBACK_WORDS for category in catalog["categories"]}
    category = {pack["id"]: pack["category"] for pack in catalog["packs"]}
    request = TAG.sub(lambda match: words.get(category[tags[match.group(0)][0]], FALLBACK_WORDS), data["subject"])
    packs = list(dict.fromkeys([*data["vocabulary_packs"], *(ident for ids in tags.values() for ident in ids)]))
    return {**data, "subject": request, "vocabulary_packs": packs}


def with_pack_words(data, catalog=None):
    """The draft with the Actions & Poses packs whose words (retrieval.pack_words) its request says in any form and
    order, of the selected ones, or of every such pack when none is selected: those that cover the most of the
    request's words with the rules box's must lines (retrieval.covering_search), several when they cover as much, and
    those each random option of the box says on its own (rules.py). The selected Actions & Poses packs
    they outrank are left out; packs of other categories stay. Each image is then dealt from the whole pack unless the
    request's other words name some of its groups (scenes/actions.py action_plan). Unchanged when no pack's words are
    said, when a selected pack is not installed (the run reports it), and for a set the scene writer writes, which
    keeps its selection as it is."""
    if not direct_draft(data.get("target"), data.get("source_mode") == "guided"):
        return data
    catalog = catalog if catalog is not None else load_catalog()
    if set(data["vocabulary_packs"]) - {pack["id"] for pack in catalog["packs"]}:
        return data
    actions = [pack for pack in catalog["packs"] if pack["category"] == ACTIONS_CATEGORY]
    chosen = [pack for pack in actions if pack["id"] in data["vocabulary_packs"]] or actions
    rows = [{"id": pack["id"], "words": pack_words(pack)} for pack in chosen]
    musts, options = rule_words(box_lines(data))  # the rules box's: each random option may bring a pack of its own
    found = []
    for text in (f"{data['subject']} {musts}", *options):
        found += [row for row in covering_search(rows, text, acts=True)[0] if row not in found]
    if not found:
        return data
    others = {pack["id"] for pack in actions}
    return {**data, "vocabulary_packs": [*(ident for ident in data["vocabulary_packs"] if ident not in others),
                                         *(row["id"] for row in found)]}
