"""How the chosen placements are dealt over a set: a seeded order, mirrored on every second image, each meeting said
as a directed act by its owner, with whose body below the waist and whose mouth the act uses; and who the idea
binds."""

import re

from .pick import entered
from .placements import MEETING, receivers, worded

_LETTER = re.compile(r"\b([A-D])\b")
_SIDE = re.compile(r"\b(left|right)\b")
_LEGS = re.compile(r"^(mouth|one hand) between ([A-D])'s legs$")
MIRROR = {"left": "right", "right": "left"}


def _mirrored(text):
    return _SIDE.sub(lambda match: MIRROR[match[1]], text)


def _meeting(letter, clause, men):
    """One meeting said from its owner, the same for every gender: "B entering A from behind", "A's mouth between B's
    legs", "C's hand between A's legs"; the target's rules have the writer name each body part by the body it belongs
    to. A man's genitals are held, not reached between his legs (men: the letters of the men): "A's hand between B's
    legs" came back as a hand resting on him. Said as a whole act ("B entering A's mouth", "entering A's backside"),
    meetings were copied word for word: a kiss and no act in the renders."""
    other = _LEGS.search(clause)
    if other and other[1] == "one hand" and other[2] in men:
        return f"{letter}'s hand wrapped around {other[2]}'s genitals"
    if other:
        return f"{letter}'s {clause.removeprefix('one ')}"
    return f"{letter} {clause}"


def _bodies(letter, clause):
    """(the letters whose body below the waist one meeting uses, the letters whose mouth it uses): the one entering and
    the one entered, both of a front-to-front meeting, and the one whose legs a mouth or a hand is between."""
    other = _LEGS.search(clause)
    if other:
        return {other[2]}, ({letter} if other[1] == "mouth" else set())
    return {letter, *_LETTER.findall(clause)}, set()


def deal_placements(found, total, rng, genders=None):
    """{slot: {"id", "view", "people": {label: their placement}, "meetings": [where two bodies meet], "bare": [labels],
    "mouths": [labels], "entered": [labels], "own": {label: where a man entered has his own genitals}, "roles":
    {label: role}, "cameras": [proven cameras]}}: the chosen
    placements in a seeded order, each once before any repeats, every second image mirrored and a placement that comes
    round again mirrored the other way, so people change sides across the set. The meetings are taken out of the
    people's texts: written inside a position, live writers copied them word for word instead of naming the act. bare:
    the people whose body below the waist the meetings use, so it is uncovered; mouths: the people whose mouth they
    use, so their face shows feeling with the eyes alone. genders ({label: gender}) fill every placement's slots
    (placements.worded), the same words for everyone otherwise, and keep the cameras proven for whoever receives the
    act ({"camera", "pov": label, "people": {label: placement}})."""
    genders = genders or {}
    order = list(found)
    rng.shuffle(order)
    dealt = {}
    for slot in range(1, total + 1):
        lap, index = divmod(slot - 1, len(order))
        entry, cast = order[index]
        mirror = bool((index + lap) % 2)
        name = lambda match: cast.get(match[1], match[1])
        sexes = {letter: genders.get(label) for letter, label in cast.items()}
        roles = entry.get("roles") or {}
        said = lambda letter, words: " ".join(_LETTER.sub(name, MEETING.sub("", worded(words, letter, sexes,
                                                                                         roles))).split())
        men = {letter for letter, sex in sexes.items() if sex == "male"}
        meetings = [_LETTER.sub(name, _meeting(letter, match[1], men)) for letter in cast
                    for match in MEETING.finditer(entry[letter])]
        people = {cast[letter]: said(letter, entry[letter]) for letter in cast}
        uses = [_bodies(letter, match[1]) for letter in cast for match in MEETING.finditer(entry[letter])]
        receiving = {sexes.get(letter) for letter in receivers(entry)}
        cameras = [{"camera": worded(camera["camera"], "A", sexes, roles),
                    **({"pov": cast[camera["pov"]]} if camera.get("pov") else {}),
                    "people": {cast[letter]: said(letter, words) for letter, words in camera.get("people", {}).items()}}
                   for camera in entry.get("cameras") or () if receiving <= set(camera["entered"])]
        dealt[slot] = {"id": entry["id"], "cast": dict(cast), "view": entry["views"][(slot - 1) % len(entry["views"])],
                       "people": {label: _mirrored(text) if mirror else text for label, text in people.items()},
                       "meetings": meetings,
                       "bare": sorted({cast[letter] for bare, _ in uses for letter in bare}),
                       "mouths": sorted({cast[letter] for _, mouths in uses for letter in mouths}),
                       "entered": sorted(entered(entry, cast)),
                       "own": {cast[letter]: worded(where, letter, sexes) for letter, where in entry.get("own", {}).items()
                               if sexes.get(letter) == "male"},
                       "roles": {cast[letter]: worded(role, letter, sexes) for letter, role in roles.items()},
                       "cameras": cameras,
                       **({"position": entry["position"]} if entry.get("position") else {})}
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
