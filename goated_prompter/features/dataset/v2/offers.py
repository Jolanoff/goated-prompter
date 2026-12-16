"""What a run's vocabulary packs offer each image, decided by code before the scene writer reads anything.

An entry is offered only when it suits the request (fitting): a pose made for exactly the cast's number of people, or
for any number; nothing the request or a NEVER rule rules out. Of a pack picked by hand or found by the request's words
whose groups those words name ("dancing"), only those groups' entries are offered, else the whole pack.

Most images share one pool: those entries go through the scene step's shortlist and are dealt over the whole set. An
image has a pool of its own (own_pools), used as it is, in two cases. With packs or groups tagged in the request, the
images are divided evenly over the tags of a category, the ones left over going to random tags, and each is offered
entries of its own tag alone. And an image whose RANDOM rule's option names a pack or a group is offered entries of that.
"""

import random

from ...vocabulary.retrieval import best_packs, names_group, said_groups, without_said
from .pack_tags import ACTIONS_CATEGORY
from .rules import brief_options, never_texts, rule_words

NOT_MADE_FOR = "Not used: {names}. No pose there is made for {people}."


def _fits_cast(pack, entry, category, size):
    need = (pack.get("people") or {}).get(entry)
    return need is None or (need == size if category == ACTIONS_CATEGORY else need <= size)


def _suiting(pack, category, size, nevers, avoid):
    """The pack with only the entries that suit the request, in its list and in its groups alike."""
    acts = category == ACTIONS_CATEGORY
    out = {entry for group in pack.get("groups") or () if any(names_group(group, phrase, acts) for phrase in nevers)
           for entry in group["entries"]}
    kept = [entry for entry in without_said(pack["entries"], [*nevers, *avoid])
            if entry not in out and _fits_cast(pack, entry, category, size)]
    return _limited(pack, kept)


def _limited(pack, entries):
    keep = set(entries)
    groups = [{**group, "entries": own} for group in pack.get("groups") or ()
              if (own := [entry for entry in group["entries"] if entry in keep])]
    return {**pack, "entries": [entry for entry in pack["entries"] if entry in keep],
            **({"groups": groups} if pack.get("groups") else {})}


def _named(pack, text, acts):
    """The entries of the pack's groups a text names, [] when it names none."""
    return [entry for group in said_groups(pack, text, acts) for entry in group["entries"]]


def fitting(groups, brief):
    """The selected vocabulary (catalog.selected_vocabulary) with only the entries that suit the request: (groups, notes),
    a note naming the packs of poses left out because none is made for the cast. Packs and categories left without an
    entry are left out."""
    size, nevers = len(brief["characters"]), never_texts(brief["input"].get("rules"))
    kept, unfit = [], []
    for group in groups:
        packs = [_suiting(pack, group["category"], size, nevers, brief["avoid"]) for pack in group["packs"]]
        if group["category"] == ACTIONS_CATEGORY:
            unfit = [pack["name"] for pack in group["packs"]
                     if not any(_fits_cast(pack, entry, ACTIONS_CATEGORY, size) for entry in pack["entries"])]
        if packs := [pack for pack in packs if pack["entries"]]:
            kept.append({**group, "packs": packs})
    people = "an image without people" if not size else "one person" if size == 1 else f"{size} people"
    return kept, [NOT_MADE_FOR.format(names=", ".join(unfit), people=people)] if unfit else []


def shared_pool(groups, brief, options=None):
    """The part of the fitting vocabulary that every image may be offered: the packs that are not tagged and not brought
    by a RANDOM option (options: {option: [pack ids]}) alone, each with the entries of the groups the request names."""
    brought = {ident for ids in (options or {}).values() for ident in ids}
    words = f"{brief['input']['request']} {rule_words(brief['input'].get('rules'))[0]}"
    shared = []
    for group in groups:
        acts = group["category"] == ACTIONS_CATEGORY
        packs = [_limited(pack, _named(pack, words, acts) or pack["entries"]) for pack in group["packs"]
                 if not pack.get("part") and pack.get("id") not in brought]
        if packs:
            shared.append({**group, "packs": packs})
    return shared


def _pool_for(packs, text, acts):
    """The entries an image's own rules ask for: of the packs whose own tags they say, the groups they name or else the
    whole pack; when they say no pack's tags, the groups they name in any pack; [] when they name nothing."""
    said = [pack for pack in packs if best_packs([pack], text, named=True)]
    pools = [_named(pack, text, acts) or (pack["entries"] if said else []) for pack in said or packs]
    return list(dict.fromkeys(entry for pool in pools for entry in pool))


def own_pools(groups, brief, options=None, rng=None):
    """{slot: {category: [entries]}} for the images with a pool of their own (see the module docstring); the rest share
    shared_pool. rng decides which tags take the images left over."""
    total, rng, ruled = brief["input"]["amount"], rng or random.Random(), brief_options(brief)
    options, pools = options or {}, {}
    brought = {ident for ids in options.values() for ident in ids}
    for group in groups:
        category, acts = group["category"], group["category"] == ACTIONS_CATEGORY
        tagged = [pack for pack in group["packs"] if pack.get("part")]
        rng.shuffle(tagged)
        for number in range(1, total + 1):
            asked = ruled.get(number, [])
            own = {ident for option in asked for ident in options.get(option, ())}
            reach = [pack for pack in group["packs"] if pack.get("id") not in brought or pack["id"] in own]
            pool = _pool_for(reach, " ".join(asked), acts) if asked else []
            if not pool and tagged:
                pool = list(dict.fromkeys(tagged[(number - 1) % len(tagged)]["entries"]))
            if pool:
                pools.setdefault(number, {})[category] = pool
    return pools


def same_pools(pools, category):
    """[(entries, [slots])] of one category: the images whose own pools are the same share one deal."""
    shared = {}
    for number, own in pools.items():
        if category in own:
            shared.setdefault(tuple(own[category]), []).append(number)
    return list(shared.items())
