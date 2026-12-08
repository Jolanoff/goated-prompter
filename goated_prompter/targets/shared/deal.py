"""How the chosen placements are dealt over a set: a seeded order, mirrored on every second image, each meeting said
as a directed act by its owner; and who the idea binds."""

import re

from .placements import MEETING

_LETTER = re.compile(r"\b([A-D])\b")
_SIDE = re.compile(r"\b(left|right)\b")
_LEGS = re.compile(r"^(mouth|one hand) between ([A-D])'s legs$")
MIRROR = {"left": "right", "right": "left"}


def _mirrored(text):
    return _SIDE.sub(lambda match: MIRROR[match[1]], text)


def _meeting(letter, clause, men):
    """One meeting said from its owner: "B entering A from behind", "A's mouth between B's legs", "C's hand between A's
    legs". men: the letters of the people stated as men. A man's side of a mouth or a hand is said as what he does
    ("B entering A's mouth", "A holding B in one hand"): live writers copied a meeting that already reads as a whole
    sentence word for word, while a meeting that needs a body part to say it ("entering ...") came back named
    plainly."""
    other = _LEGS.search(clause)
    if other and other[2] in men:
        if other[1] == "mouth":
            return f"{other[2]} entering {letter}'s mouth"
        return f"{letter} holding {other[2]} in one hand"
    if other:
        return f"{letter}'s {clause.removeprefix('one ')}"
    return f"{letter} {clause}"


def deal_placements(found, total, rng, men=frozenset()):
    """{slot: {"id", "view", "people": {label: their placement}, "meetings": [where two bodies meet]}}: the chosen
    placements in a seeded order, each once before any repeats, every second image mirrored and a placement that comes
    round again mirrored the other way, so people change sides across the set. The meetings are taken out of the
    people's texts: written inside a position, live writers copied them word for word instead of naming the act.
    men: the labels of the people stated as men."""
    order = list(found)
    rng.shuffle(order)
    dealt = {}
    for slot in range(1, total + 1):
        lap, index = divmod(slot - 1, len(order))
        entry, cast = order[index]
        mirror = bool((index + lap) % 2)
        name = lambda match: cast.get(match[1], match[1])
        stated = {letter for letter, label in cast.items() if label in men}
        meetings = [_LETTER.sub(name, _meeting(letter, match[1], stated)) for letter in cast
                    for match in MEETING.finditer(entry[letter])]
        people = {cast[letter]: " ".join(_LETTER.sub(name, MEETING.sub("", entry[letter])).split()) for letter in cast}
        dealt[slot] = {"id": entry["id"], "view": entry["views"][(slot - 1) % len(entry["views"])],
                       "people": {label: _mirrored(text) if mirror else text for label, text in people.items()},
                       "meetings": meetings}
    return dealt


# Words that say someone is bound. Their hands are never given a resting place: a live chair set whose idea bound the
# man copied "hands on the armrests" from his placement and left the binding out of every prompt.
_BOUND = re.compile(r"\b(?:tied|tying|bound|cuffed|handcuffed|chained|strapped|restrained|roped|shackled)\b")
HELD = "bound as the idea says: what binds them, where, and how it holds their wrists or body"


def bound_people(brief, labels):
    """The people the idea binds: those an act that binds is done to, else the main person (labels[0])."""
    if not _BOUND.search(str(brief["input"]["request"]).casefold()):
        return set()
    for act in brief.get("acts") or ():
        if _BOUND.search(str(act.get("act") or "").casefold()) and (to := set(act.get("to") or ()) & set(labels)):
            return to
    return {labels[0]}
