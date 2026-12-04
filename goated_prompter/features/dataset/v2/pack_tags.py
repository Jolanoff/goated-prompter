"""Vocabulary packs tagged in the Dataset request: "[Pack name]" (or the pack's file name, in any case, with spaces,
hyphens or "and" for "&") uses that whole pack for the run, as if it were selected in the Vocabulary Library. Each image
is dealt its own entry from it, so the models read the request with every tag replaced by what the pack gives each
image, in its category's words ("a place", "an action"; vocabulary/core/category_definitions.json tag_words).
"""

import re

from ...vocabulary.catalog import load_catalog, slot_key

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
