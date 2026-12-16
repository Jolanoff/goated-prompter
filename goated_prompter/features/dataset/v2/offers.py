"""Which images have Actions & Poses entries of their own, decided by code before anything is dealt
(scenes/policies.py, which deals each such image from its own pool's fitting entries).

Most images are dealt from all the run's fitting entries. An image has a pool of its own in two cases. With packs or
groups of acts tagged in the request (catalog.with_parts), the images are divided evenly over the tags, the ones left
over going to random tags, and each is dealt entries of its own tag alone. And an image whose RANDOM rule's option names
a pack's tags or groups is dealt entries of those: of the packs the option brings for its own images
(pack_tags.OPTION_PACKS) or of the run's other packs. Packs an option brings are dealt to no other image.
"""

import random

from ...vocabulary.retrieval import best_packs, said_pack_groups
from .pack_tags import ACTIONS_CATEGORY
from .rules import brief_options


def _named(pack, text):
    """The entries of the pack's groups a text names, [] when it names none."""
    return [entry for group in said_pack_groups(pack, text, True) for entry in group["entries"]]


def _pool_for(packs, text):
    """The entries an image's own rules ask for: of the packs whose own tags they say, the groups they name or else the
    whole pack; when they say no pack's tags, the groups they name in any pack; [] when they name nothing."""
    said = [pack for pack in packs if best_packs([pack], text, named=True)]
    pools = [_named(pack, text) or (pack["entries"] if said else []) for pack in said or packs]
    return list(dict.fromkeys(entry for pool in pools for entry in pool))


def own_pools(catalog, selection, brief, rng=None):
    """({slot: [entries]} for the images with an Actions & Poses pool of their own, {entries only those images may be
    dealt}: the entries of packs a RANDOM option brings and no other pack of the run holds). Both empty when nothing is
    tagged and no option asks for entries of its own. rng decides which tags take the images left over."""
    rng = rng or random.Random()
    chosen = set(selection["packs"])
    packs = [pack for pack in catalog["packs"] if pack["category"] == ACTIONS_CATEGORY and pack["id"] in chosen]
    options = selection.get("options") or {}
    brought = {ident for ids in options.values() for ident in ids}
    tagged = [pack for pack in packs if pack.get("part")]
    rng.shuffle(tagged)
    ruled, pools = brief_options(brief), {}
    for number in range(1, brief["input"]["amount"] + 1):
        asked = ruled.get(number, [])
        own = {ident for option in asked for ident in options.get(option, ())}
        reach = [pack for pack in packs if pack["id"] not in brought or pack["id"] in own]
        pool = _pool_for(reach, " ".join(asked)) if asked else []
        if not pool and tagged:
            pool = list(dict.fromkeys(tagged[(number - 1) % len(tagged)]["entries"]))
        if pool:
            pools[number] = pool
    shared = {entry for pack in packs if pack["id"] not in brought for entry in pack["entries"]}
    only = {entry for pack in packs if pack["id"] in brought for entry in pack["entries"]} - shared
    return pools, only
