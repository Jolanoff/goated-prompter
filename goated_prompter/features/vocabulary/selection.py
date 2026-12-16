"""Vocabulary selection: from the groups retrieval found (retrieval.py), the entries a set of images gets. Shared by
every category; the category's owner says which groups and how its entries go with another category's (pair).

diverse_order puts the groups in an order where each next one is unlike those before it, deal_spread deals the set
across them without repeating an entry before all have been dealt, deal_composed deals entries made of parts with
the parts a request fixes (retrieval.requested_parts) put in and every other part left free, and pair moves the dealt
entries between the images so each one goes with the other category's entry dealt to the same image.
"""

import math

from .embeddings import dot
from .retrieval import entry_parts, zscores


def diverse_order(groups, scores, vectors=None, balance=.5):
    """The groups ordered so each next one is relevant and unlike those before it (maximal marginal relevance):
    score minus how close it is to the closest group already chosen, weighed by balance. Without vectors, by score."""
    if not vectors:
        return [group for _, group in sorted(zip(scores, groups), key=lambda pair: -pair[0])]
    low, high = min(scores), max(scores)
    scaled = [(score - low) / (high - low) if high > low else 1.0 for score in scores]
    chosen, left = [], list(range(len(groups)))
    while left:
        best = max(left, key=lambda index: (1 - balance) * scaled[index] - balance * max(
            (dot(vectors[index], vectors[other]) for other in chosen), default=0.0))
        chosen.append(best)
        left.remove(best)
    return [groups[index] for index in chosen]


def deal_spread(groups, total, rng, locked=False):
    """{slot: entry}: each image from the next group in order, so a set spreads over as many groups as it has images;
    a group whose entries have all been dealt is passed over while another still has one, so no entry is dealt twice
    until every entry has been (a group of one never repeats while others have more). With locked, the first one for
    every image ({} without groups)."""
    groups = [group for group in groups if group["entries"]]
    if not groups:
        return {}
    decks, dealt, turn = [None] * len(groups), {}, 0  # None: not dealt from yet this round; []: all dealt
    for number in range(1, total + 1):
        if all(deck == [] for deck in decks):
            decks = [None] * len(groups)  # every entry has been dealt: start again
        index = next((turn + step) % len(groups) for step in range(len(groups))
                     if decks[(turn + step) % len(groups)] != [])
        if decks[index] is None:
            decks[index] = list(groups[index]["entries"])
            rng.shuffle(decks[index])
        dealt[number], turn = decks[index].pop(), index + 1
    return {number: dealt[1] for number in dealt} if locked else dealt


def deal_shares(groups, total, rng, locked=False):
    """{slot: entry}: the set divided evenly over the packs the user chose (tagged, or selected in the library), however
    many groups each has: 10 images of 3 packs are 3 of each and one more of a random one. Each pack spreads its share
    over its own groups in a random order (deal_spread), so an entry comes twice only when its pack has no other left.
    Groups of one pack, or not all chosen by the user, are dealt as deal_spread deals them."""
    packs = list(dict.fromkeys(group.get("pack") for group in groups if group["entries"]))
    if len(packs) < 2 or not all(group.get("selected") for group in groups):
        return deal_spread(groups, total, rng, locked)
    rng.shuffle(packs)
    dealt = {}
    for turn, pack in enumerate(packs):
        own, numbers = [group for group in groups if group.get("pack") == pack], range(turn + 1, total + 1, len(packs))
        rng.shuffle(own)
        dealt.update(zip(numbers, deal_spread(own, len(numbers), rng).values()))
    return {number: dealt[1] if locked else dealt[number] for number in sorted(dealt)}


def deal_composed(groups, fixed, total, rng):
    """{slot: entry} like deal_spread, for entries made of parts (retrieval.entry_parts): each dealt entry has every
    facet in fixed, and its part of that facet is replaced by one of fixed's parts for it, dealt on its own, so what is
    fixed holds in every image while every other part varies with the dealt entry ({} without such an entry)."""
    shaped = [{**group, "entries": [entry for entry in group["entries"]
                                    if set(fixed) <= {facet for facet, _ in entry_parts(entry)}]} for group in groups]
    dealt = deal_spread(shaped, total, rng)
    for facet, parts in fixed.items():
        chosen = deal_spread([{"name": facet, "entries": list(parts)}], total, rng)
        for number, entry in dealt.items():
            own = next(part for name, part in entry_parts(entry) if name == facet)
            dealt[number] = entry.replace(own, chosen[number], 1)
    return dealt


def pair(dealt, partners, fit):
    """{slot: entry}: the dealt entries moved between the images so each image's partner (another category's entry
    dealt to it) gets the dealt entry that goes with it best overall; the same entries, only swapped. fit(partner,
    entries) scores how well each entry goes with the partner (the category's own compatibility check); each partner's
    scores are compared over the dealt entries, so a partner that goes with every entry the same never moves one."""
    slots = [slot for slot in sorted(dealt) if slot in partners]
    if len(slots) < 2:
        return dict(dealt)
    pool = list(dict.fromkeys(dealt[slot] for slot in slots))
    scores = {partner: dict(zip(pool, zscores(fit(partner, pool)))) for partner in dict.fromkeys(partners[slot]
                                                                                                 for slot in slots)}
    matched = dict(dealt)
    gain = lambda a, b: (scores[partners[a]][matched[b]] + scores[partners[b]][matched[a]]
                         - scores[partners[a]][matched[a]] - scores[partners[b]][matched[b]])
    for _ in range(len(slots)):  # swap pairs while a swap improves the whole set
        best = max(((gain(a, b), a, b) for index, a in enumerate(slots) for b in slots[index + 1:]), default=(0, 0, 0))
        if best[0] <= 1e-9 or math.isnan(best[0]):
            break
        _, a, b = best
        matched[a], matched[b] = matched[b], matched[a]
    return matched
