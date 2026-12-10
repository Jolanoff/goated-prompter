"""Krea 2 sets: each image's shot dealt by code, its final prompt written straight from the idea. The Dataset path of
the Krea 2 target (targets/krea2/).

The scene writer wrote every image as a structured scene and a second writer turned that into the prompt: two long
model answers per set, and the final writer could only polish what the scene said. Good Krea 2 prompts (studied from
real ones, quality-artifacts/tasks/krea-reference) are one paragraph about one photographed moment: the capture and
camera first, then the people (adult age, skin, hair, face, body), one physically complete position with each hand's job
and where the eyes look, the clothing and what is bare, the act as the camera sees it, two to four things around them,
the light on the skin and the finish of that kind of photo. With two or more people the strong ones describe one main
person in full and the partners only as far as the camera sees them (their bodies without the head, a first-person
view), every contact said with its owner.

Here code deals every image the choices that make a set varied (krea_scenes): the kind of photo, the camera's distance,
height and side, the main person's position, the light and an expression, how the partners are framed when there are
any, and each person's adult age, build and clothing, beside the place and look the vocabulary plan already dealt
(policies.plan_vocabulary). In an adult set of two or more, one short call first picks, from PLACEMENTS, the whole-body
placements in which these people can do the idea's act and says who is who in each; code deals
them over the images, mirrored on every second one, in place of the main person's pose (pick_placements,
deal_placements, in targets/shared/). Each final prompt is written in one call per image from the idea, what
Understanding kept and those choices (features/dataset/prompts.write_target_prompts with krea_instruction and
rules.KREA_RULES); the idea always wins over a dealt choice. The user's triggers are placed by code as for every
Dataset prompt (prompts.place_triggers).

It applies to Krea 2 sets of one to four humans, none of them a known character, with invented scenes and no Actions &
Poses entry (krea_applies). Things Understanding lists as characters are part of the act.
"""

import json
import re

from ...features.dataset.aspect import brief_aspect
from ...features.dataset.prompts import name_people, trigger_rule
from ...features.dataset.safety import AGE_AFTER, asks_other_genitals, names_genitals
from ...features.dataset.triggers import brief_triggers, owner, run_style
from ...features.dataset.understanding import GENDER_NOUNS, is_human, stated_gender
from ...features.vocabulary.retrieval import content_words, entry_parts, word_stem
from ...contracts import PromptInstruction
from ...options.targets import canonical_target
from ...prompting.creativity import creativity_temperature
from ..shared.deal import HELD, bound_people, deal_placements
from ..shared.pick import entered, enterers, humans, implied_genders, pick_placements, placed_set, turned
from ..shared.placements import MOST_PEOPLE, MOUTH_DEPTHS, OWN_HEIGHT, VIEWS, could_fit, fits
from .choices import (ADULT_CLOTHING, ADULT_EXPRESSIONS, AGES, BACK_RESTING, BACKGROUNDS, BARE_BELOW, BUILDS,
                      BUSY_MOUTH_EXPRESSIONS, CAMERA_PERSON, CAMERA_SEEN, CAPTURE_FIXES, CAPTURES, COLOURS, DISTANCES, EXPRESSIONS,
                      FACES_OUT, FACES_SEEN, FIRST_PERSON, FOR_MEN, FRAMINGS, FRONT_OF, GENITAL_DETAILS,
                      GROUP_DISTANCES, HAIR_COLOURS, LYING_HEIGHTS, PLACED_HEIGHTS,
                      HEIGHTS, LIGHTS, NOTHING, ONE_PERSON_CAPTURES, POSES, SAFE_CLOTHING, SEEN, SIDES, SKIN_DETAILS)
from .rules import (GROUP_FIRST_PERSON, GROUP_FREE, GROUP_PLACED, GROUP_POSE, GROUP_THIRD_PERSON, KREA_ADULT,
                    KREA_MAN_ENTERED, KREA_ROLES,
                    KREA_GROUP, KREA_GROUP_WORDS, KREA_ONE, KREA_RULES, KREA_SAFE, KREA_TOKENS, KREA_WORDS, NO_DETAIL,
                    ONE_DETAIL)

KREA_TARGET = "Krea 2"
LOOK_FIELDS = {word_stem(field): field for field in ("hair", "eyes", "skin")}  # a dealt look's parts by their last word
# Clauses of a placement text: a bound person's hands rest nowhere (deal.bound_people), and a partner whose face is out
# of the frame or who is the camera turns it nowhere.
_HANDS = re.compile(r"(?:both |one )?(?:hands?|arms?)\b")
_FACE = re.compile(r"(?:face|head|eyes)\b")
# Parts of a dealt look ("<hair> with <eyes> and <skin>"): facial hair, and a partner's eyes.
_FACIAL_HAIR = re.compile(r" and an? [\w -]*?(?:beard|goatee|moustache|mustache)\b")
_EYES = re.compile(r" with [\w -]+? eyes(?= and )")


def krea_group_sizes(data):
    """The casts a group the idea gives no number for may be sized to (understanding.fit_group) in a Krea 2 set with
    invented scenes: two to MOST_PEOPLE, the casts PLACEMENTS place. Understanding's own guess for "a man and a crowd"
    made casts of six or more, which no placement holds and which leave this path; a number the idea gives is kept.
    () for any other set."""
    guided = data.get("source_mode") == "guided"
    if guided or canonical_target(data.get("target") or "") != KREA_TARGET:
        return ()
    return tuple(range(2, MOST_PEOPLE + 1))


def krea_applies(brief, plan, guided):
    """Whether this set is written straight from the idea: Krea 2, one to four humans none of whom is a known
    character, invented scenes and no Actions & Poses entry dealt (an entry is the image's act and keeps its own path)."""
    people = humans(brief)
    things = [person for person in brief["characters"] if not is_human(person)]
    # A thing Understanding listed as a character ("object") is part of the act, never another subject: a live request
    # about one man and feet came back as a man and two feet, each placed and posed like a person.
    return (canonical_target((brief.get("settings") or {}).get("target") or "") == KREA_TARGET and not guided
            and 1 <= len(people) <= MOST_PEOPLE and not any(person.get("known") for person in people)
            and all(thing.get("kind") == "object" for thing in things)
            and not plan.get("dealt") and not plan.get("composed"))


def krea_written(scenes):
    """Whether a run's scenes were dealt here, so their final prompts are written by this target."""
    return bool(scenes) and all(scene.get("krea") for scene in scenes)


def _cycle(options, total, rng):
    """total picks from options in a seeded order, each used once before any repeats."""
    order = list(options)
    rng.shuffle(order)
    return [order[index % len(order)] for index in range(total)]


def _acts(brief):
    acts = ["{}: {}".format(" and ".join(act["who"]), act["act"]) for act in brief.get("acts") or ()]
    return "; ".join(acts) or " ".join(str(brief.get("summary") or "").split())


def _look(text):
    """A dealt look as subject fields: "long black hair with green eyes and fair skin" gives hair, eyes and skin."""
    fields = {}
    for facet, part in entry_parts(text):
        key = LOOK_FIELDS.get(facet)
        if key and key not in fields:  # "golden brown eyes" is the eyes field "golden brown"
            fields[key] = part.rsplit(" ", 1)[0] if " " in part else part
    return fields


def _says(text, label):
    """Whether a text names this person ("man" is not read in "man 2")."""
    return bool(re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w| \d)", text))


# Where a placement puts someone in the frame: a live viewer kept "stands on the left of the frame" and was drawn there.
_IN_FRAME = re.compile(r",? (?:on|along) the (?:left|right|bottom|top) (?:of|edge of) the frame|,? in the centre of "
                       r"the frame|,? (?:nearer to|nearer|farther from) the camera")
# Every side of the frame a placement gives: Krea 2 sets whose people were each put on a side of the frame came out
# stiffly posed, everyone fitted in (the owner's testing). Where bodies are against each other stays.
_FRAME_SIDE = re.compile(r",? (?:on|along|at|in) the (?:left|right|bottom|top|centre|center|middle)(?: edge)? of the "
                         r"frame|,? and the (?:left|right) of the frame|,? (?:head )?toward the (?:left|right) edge|"
                         r",? on the (?:left|right)(?=\s*(?:[,;]|$))")

# An age a text gives in years ("22 yo", "a 33-year-old", "22 yrs", "22y", "aged 25", "age: 25"), written as every
# reader of ages reads it (safety.AGE_AFTER).
_AGE = re.compile(rf"\b(\d{{2}})(?:{AGE_AFTER}|\s*-?\s*yrs?|y)\b|\baged?\s*:?\s*(\d{{2}})\b", re.IGNORECASE)


def _ages(text):
    """The adult ages text gives in years, each with its match."""
    return [(age, match) for match in _AGE.finditer(str(text or "")) if 18 <= (age := int(match[1] or match[2])) <= 99]


def stated_age(text):
    """The first adult age text gives in years, or None."""
    return next((age for age, _ in _ages(text)), None)


def _gender_named(words):
    """The one gender words name by a noun ("man", "woman": understanding.GENDER_NOUNS), or ""."""
    words = set(re.findall(r"[a-z]+", " ".join(words).casefold()))
    named = [sex for sex, nouns in GENDER_NOUNS.items() if words & nouns]
    return named[0] if len(named) == 1 else ""


def _age_gender(text, match):
    """The gender of the person an age is said of, by the nearest noun within its clause: after an age said after its
    number ("22 yo blond man"), before one said with "aged" ("a man aged 22"), else on the other side."""
    after = re.match(r"[^,;.]*", text[match.end():])[0].split()[:4]
    before = list(reversed(re.split(r"[,;.]", text[:match.start()])[-1].split()[-3:]))
    words = [*before, *after] if match[2] else [*after, *before]
    return next((sex for word in words if (sex := _gender_named([word]))), "")


def stated_ages(brief, labels, genders=None):
    """{label: age} for the people whose age the request gives: in their own words (Understanding's appearance), in a
    trigger (its person's; a trigger linked to nobody, the one person of the gender its words name, else the first
    person Understanding lists), or in the idea or its rules (for one person anywhere, for several the one person of the
    gender the age is said of). genders: {label: gender} of the set. The dealt age replaced them in the owner's sets: a
    "22 yo" man was written 27 years old, and a man's trigger age went to the woman he was with."""
    genders = genders or {}
    people = {person["label"]: person for person in humans(brief)}
    ages = {label: age for label in labels if (age := stated_age(people[label].get("appearance")))}
    first = next((label for label in people if label in labels), labels[0])
    def one_of(sex):
        same = [label for label in labels if sex and genders.get(label) == sex]
        return same[0] if len(same) == 1 else None
    for number, trigger in enumerate(brief_triggers(brief), 1):
        if (age := stated_age(trigger["text"])):
            whose = owner(brief, number)
            if whose not in labels:
                whose = one_of(_gender_named([trigger["text"]])) or first
            ages.setdefault(whose, age)
    said = " ".join([brief["input"]["request"], *(brief["input"].get("rules") or ())])
    if len(labels) == 1:
        if labels[0] not in ages and (age := stated_age(said)):
            ages[labels[0]] = age
        return ages
    for age, match in _ages(said):
        if (whose := one_of(_age_gender(said, match))):
            ages.setdefault(whose, age)
    return ages


# Hair colours no photographed adult is born with (dyed ones) and, for anyone younger than OLD, grey or white: the
# built-in looks hold both, and the owner's photo sets showed neon and pastel hair on people in their twenties.
# "Blue-black" too: Krea 2 drew it blue.
_DYED = re.compile(r"\b(?:(?:neon|pastel|electric|rose|mint|icy|hot|baby|bright|light|dark|deep)[\s-]+)?(?:pink|"
                   r"blue(?:-black)?|green|purple|violet|lilac|lavender|teal|turquoise|cyan|magenta|gold|rainbow)\b"
                   r"(?:-dyed)?", re.IGNORECASE)
_GREY = re.compile(r"\bsalt-and-pepper\b|\b(?:(?:silver|steel|snow|light|dark)[\s-]+)?(?:grey|gray|white|silver)\b",
                   re.IGNORECASE)
OLD = 45


def natural_hair(look, colour, said, age=None):
    """A dealt look ("<style> <colour> hair with <eyes> and <skin>") whose hair colour is dyed, or grey or white on
    someone younger than OLD, with colour in its place; unchanged when said (the user's words) asks for that colour
    of hair."""
    end = look.find(" hair")
    found = [match for pattern in (_DYED, *(() if (age or 0) >= OLD else (_GREY,)))
             if (match := pattern.search(look[:max(end, 0)]))]
    if not found:
        return look
    match = found[0]
    if any(re.search(r"\b" + re.escape(word) + r"\b[\w\s,-]{0,20}\bhair\b", said)
           for word in re.findall(r"[a-z]+", match[0].casefold())):
        return look
    return look[:match.start()] + colour + look[match.end():]


# A rule of the user's that offers options, one for each image: "random between A, B, C", "either A or B", "one of:
# A, B". The owner's rule "random between" three acts was never sent to the writer, and no image showed any of them.
_OPTIONS = re.compile(r"\b(?:random(?:ly)?|randomi[sz]e[sd]?|at random|alternat(?:e|es|ing|ely)|vary(?:ing)?|varies|"
                      r"switch(?:ing)?|pick(?:ing)?|choos(?:e|ing)|mix(?:ing)?|rotat(?:e|ing))\b(?:\s+[\w-]+){0,3}?"
                      r"\s+(?:between|from|among|across)\b\s*:?\s*|\brandom(?:ly)?\s*:\s*|\b(?:one of|either)\b\s*:?\s*",
                      re.IGNORECASE)
_EACH_IMAGE = re.compile(r"\s+(?:for|in|on|per)\s+(?:each|every|all)\s+(?:images?|photos?|pictures?|prompts?|ones?)\b"
                         r".*$", re.IGNORECASE)


def rule_options(rules):
    """[(rule, [its options])] for every rule that offers two or more options to deal one per image."""
    found = []
    for rule in rules or ():
        if not (match := _OPTIONS.search(rule)):
            continue
        rest = _EACH_IMAGE.sub("", rule[match.end():]).strip(" .;:")
        parts = [part for part in re.split(r"\s*(?:,|/|;|\bor\b)\s*", rest) if part.strip()]
        if parts and " and " in parts[-1]:  # "A, B and C", "A and B"
            parts = [*parts[:-1], *parts[-1].split(" and ")]
        options = [" ".join(re.sub(r"^(?:and|or)\s+", "", part).split()).strip(" .") for part in parts]
        if len([option for option in options if option]) > 1:
            found.append((rule, [option for option in options if option]))
    return found


def _flat(text):
    return " ".join(str(text).casefold().split())


def _of_option(act, options):
    """The option an act of Understanding's is (its words in the option's or the option's in its), or None."""
    act = _flat(act)
    return next((option for option in options if act and (act in _flat(option) or _flat(option) in act)), None)


def act_options(brief):
    """The options each image's placement shows: those of the first rule whose options are acts of the idea
    (Understanding read one of them as an act), else the first rule's that offers any (the owner's rule of three acts
    was read as what varies, not as acts, and its placements showed none of them). [] when no rule offers options."""
    acts = [act.get("act") for act in brief.get("acts") or ()]
    offered = [options for _, options in rule_options(brief["input"].get("rules"))]
    return next((options for options in offered if any(_of_option(act, options) for act in acts)),
                offered[0] if offered else [])


def first_person(labels, people, shot, placing=None, seer=None, view=None):
    """Make one image a first-person view: the eyes of seer, else of a partner who meets the main person (labels[0]),
    else of the first partner, are the camera. That person keeps only what is seen of them (build, skin colour,
    clothing; CAMERA_SEEN), their placement loses where their face turns, and the camera is their view (view: which
    way it looks, from a proven setup). Returns the camera."""
    main, partners = labels[0], labels[1:]
    meetings = (placing or {}).get("meetings") or ()
    seer = seer or next((partner for meeting in meetings if _says(meeting, main) for partner in partners
                         if _says(meeting, partner)), partners[0])
    skin = _look(people[seer].get("look") or "").get("skin")
    people[seer] = {**{key: value for key, value in people[seer].items()
                       if key not in ("look", "age", "skin detail")},
                    **({"skin": f"{skin} skin"} if skin else {}), "in view": CAMERA_PERSON, "describe": CAMERA_SEEN}
    if placing and seer in shot.get("placement", {}):  # where their face turns and where they are are the camera's now
        kept = [clause for clause in shot["placement"][seer].split("; ") if not _FACE.match(clause)]
        shot["placement"] = {**shot["placement"], seer: _IN_FRAME.sub("", "; ".join(kept))}
    # Live writers copied any longer camera text word for word; a proven setup's view is meant to be copied.
    shot["camera"] = f"a first-person point of view, {view}" if view else "a first-person point of view"
    return shot["camera"]



# Words that say nobody is dressed. Understanding files them under clothing: the owner's rule "naked" was read as a
# request for clothing and every image of the set was dealt a garment.
_UNDRESSED = re.compile(r"\b(?:naked|nude|nudity|unclothed|undressed|stripped|bare|nothing on|no clothes|no clothing|"
                        r"without (?:any )?(?:clothes|clothing))\b", re.IGNORECASE)


def asks_clothing(words):
    """Whether the request's own words for clothing (Understanding's kept clothing, ";"-separated) ask for something
    to be worn: a piece that says nobody is dressed asks for nothing. Read for adult sets only (krea_scenes)."""
    return any(piece.strip() and not _UNDRESSED.search(piece) for piece in str(words or "").split(";"))


_FACING = re.compile(r" from (?:the front|below)$")  # a meeting entered face to face or from below
# Someone lying in a placement, and a partner's face turned to the camera: with both faces to the camera, a rendered pair
# lying one on the other came out as two men side by side; a partner looks at the main person instead.
_LYING = re.compile(r"(?:^|; )lies\b")
_AT_CAMERA = re.compile(r"\btoward the camera\b")


def _a(words):
    """words with the article they take ("a cowgirl", "an against the wall")."""
    return f"{'an' if re.match(r'[aeiou]', words, re.IGNORECASE) else 'a'} {words}"


def _placed_by_act(found, dealt_acts, total, rng, genders):
    """The chosen placements dealt over the set (deal_placements, genders: {label: gender}); with an act dealt to every
    image from the user's rules (dealt_acts), each image gets one of the placements the pick chose for its act, else
    any of them."""
    if not dealt_acts:
        return deal_placements(found, total, rng, genders)
    placed = {}
    for act in dict.fromkeys(dealt_acts):
        slots = [slot for slot, dealt in enumerate(dealt_acts, 1) if dealt == act]
        fitting = [item for item in found if item[0].get("choice") == act] or found
        for index, placing in deal_placements(fitting, len(slots), rng, genders).items():
            placed[slots[index - 1]] = placing
    return placed


BEHIND_VIEWS = frozenset({"behind", "behind-low"})
# A from-behind camera on the main person: "face toward the camera" turned a rider seen from behind round, rendered
# from the front in four of four images.
LOOK_BACK = "head turned back over the shoulder toward the camera"


def proven_camera(shot, people, camera, placing, labels):
    """A placed image seen through one of its placement's proven cameras (deal_placements: those proven for whoever
    receives the act): the camera's words, the placement texts it changes, and for a first-person one the eyes of that
    person (first_person). The writer names every body part and the act (rules.KREA_ROLES). Returns the camera."""
    shot["placement"] = {**shot["placement"], **camera["people"]}
    if camera.get("pov"):
        shot["framing"] = FIRST_PERSON
        return first_person(labels, people, shot, placing, seer=camera["pov"], view=camera["camera"])
    shot["camera"] = camera["camera"]
    return shot["camera"]


def krea_scenes(session, brief, plan, total, rng, *, checkpoint=lambda: None, progress=print):
    """{slot: scene} for every image: its dealt choices under "krea" and, for the run's results, the same choices in
    the usual scene fields. One person's choices sit in the image itself; with two or more, each person's sit under
    "people" and the image also gets a framing. An adult set of two or more also gets every person's placement there
    and, for anyone the idea leaves unstated, the gender it implies (one model call, pick_placements); everything else
    is dealt without a model call."""
    labels = [person["label"] for person in humans(brief)]
    implied = implied_genders(brief, labels) if len(labels) > 1 else {}
    # An adult pair the idea gives no gender at all is a woman and a man: a live pick made "a hot couple" two men.
    if placed_set(brief, labels) and len(labels) == 2 and not implied and not any(
            stated_gender(person) for person in humans(brief)):
        implied = {labels[0]: "female", labels[1]: "male"}
    acts = act_options(brief)
    # Only the placements proven for the bodies of these people (placements.fits): two men are offered only those
    # proven with a man receiving the act.
    known = {**{person["label"]: stated_gender(person) for person in humans(brief)}, **implied}
    found, picked = pick_placements(session, brief, labels, total, implied, choices=acts,
                                    usable=lambda entry: could_fit(entry, labels, known), checkpoint=checkpoint,
                                    progress=progress) if placed_set(brief, labels) else ([], {})
    picked = {**implied, **picked, **{label: "male" for label in enterers(found) if label in picked}}
    genders = {**{person["label"]: stated_gender(person) for person in humans(brief)}, **picked}
    men = {label for label, gender in genders.items() if gender == "male"}
    bound = bound_people(brief, labels)  # by the idea's own order, before the main person can change
    if not asks_other_genitals(brief["input"]["request"]):  # a woman entering someone is turned round (pick.turned)
        found = turned(found, {label for label, gender in genders.items() if gender == "female"})
    # As cast, with every gender known: a placement whose act is received by a body it was not proven for rendered
    # wrong (a woman's anatomy on a man, two bodies side by side).
    found = [(entry, cast) for entry, cast in found if fits(entry, cast, genders)]
    # Bodies only pressed together (no meeting enters or uses a mouth or hand) render as an embrace: with enough
    # placements that enter, they are left out (live images of "standing face to face" were hugs).
    entering = [(entry, cast) for entry, cast in found if entered(entry, cast)]
    if len(entering) >= 3:
        found = [(entry, cast) for entry, cast in found
                 if entered(entry, cast) or any("between" in entry[letter] for letter in cast)]
    # The one every placement enters is the main person, described in full: in "a man and a woman" Understanding listed
    # the man first, and the woman being entered was the partner, written short and seen without her face.
    taken = {entered(entry, cast) for entry, cast in found if entered(entry, cast)}
    if len(taken) == 1 and len(main := next(iter(taken))) == 1 and next(iter(main)) != labels[0]:
        labels = [next(iter(main)), *(label for label in labels if label not in main)]
    # Each rule's options, one per image; the acts among them each shown by placements chosen for that act.
    offered = rule_options(brief["input"].get("rules"))
    ruled = [_cycle(choices, total, rng) for _, choices in offered]
    dealt_acts = next((values for values, (_, choices) in zip(ruled, offered) if choices == acts), []) if acts else []
    placed = _placed_by_act(found, dealt_acts, total, rng, genders) if found else {}
    adult = brief["path"] == "nsfw_character"
    # The owner's rule, NSFW only: an adult set is unclothed unless the request asks for clothing (the idea's own
    # garments still win over the dealt state). A safe set is always dressed.
    if adult:
        dressed = asks_clothing((brief.get("kept_words") or {}).get("clothing")) or any(
            trigger["kind"] == "outfit" for trigger in brief_triggers(brief))
        clothing = ADULT_CLOTHING if dressed else (NOTHING,)
    else:
        clothing = SAFE_CLOTHING
    ages = stated_ages(brief, labels, genders)
    said = " ".join([brief["input"]["request"], *(brief["input"].get("rules") or ()),
                     *(person.get("appearance") or "" for person in humans(brief))]).casefold()
    # With partners, the framing decides a first-person view; a mirror selfie or a first-person capture beside it
    # contradicted it in a live set.
    captures = CAPTURES if len(labels) == 1 else tuple(capture for capture in CAPTURES if capture not in ONE_PERSON_CAPTURES)
    picks = {name: _cycle(options, total, rng) for name, options in (
        ("capture", captures), ("height", HEIGHTS), ("side", SIDES),
        ("distance", DISTANCES if len(labels) == 1 else GROUP_DISTANCES), ("pose", POSES),
        ("light", LIGHTS), ("expression", ADULT_EXPRESSIONS if adult else EXPRESSIONS),
        ("busy mouth", BUSY_MOUTH_EXPRESSIONS), ("framing", FRAMINGS), ("background", BACKGROUNDS))}
    # Each person's own: one cycle for all the people of a set, so the people of one image differ.
    own = {name: _cycle(options, total * len(labels), rng) for name, options in (
        ("age", AGES), ("build", BUILDS), ("clothing", clothing), ("bare clothing", BARE_BELOW), ("colour", COLOURS),
        ("skin detail", SKIN_DETAILS), ("hair colour", HAIR_COLOURS))}
    details = _cycle(GENITAL_DETAILS, total, rng) if adult else []
    steady, above = _cycle(PLACED_HEIGHTS, total, rng), _cycle(LYING_HEIGHTS, total, rng)
    # How deep a mouth goes, one per image of a pair with roles; each placement's proven cameras in turn, from a
    # seeded start.
    depths = _cycle(MOUTH_DEPTHS, total, rng) if adult and len(labels) == 2 else []
    starts, turns = {}, {}
    scenes = {}
    for number in range(1, total + 1):
        pick = {name: values[number - 1] for name, values in picks.items()}
        if pick["pose"] in BACK_RESTING:
            pick["side"] = FRONT_OF.get(pick["side"], pick["side"])
        pick.update(CAPTURE_FIXES.get(pick["capture"], {}))
        placing = placed.get(number)
        proven = bool(placing and placing["cameras"])
        if proven:  # the placement's proven cameras decide the view; the framing never rewrites a person
            pick["framing"] = FACES_SEEN
        if placing and labels[0] in placing["mouths"]:  # the main person's mouth is in the act: their eyes show it
            pick["expression"] = pick["busy mouth"]
        if placing:
            lying = any(_LYING.search(text) for text in placing["people"].values())
            pick["height"] = (above if lying else steady)[number - 1]
            # Seen through the eyes of someone entering from the front or from below, the owner's images showed a
            # rider on the camera's lap and a body part rising in front of the wrong person.
            # Nor through the eyes of the one entered: a live view "from a woman's point of view" looked out of the
            # eyes of a woman on all fours.
            if pick["framing"] == FIRST_PERSON and (any(_FACING.search(meeting) for meeting in placing["meetings"])
                                                    or any(meeting.startswith(f"{labels[0]} entering")
                                                           for meeting in placing["meetings"])):
                pick["framing"] = FACES_SEEN
        camera = f"{pick['distance']} from {pick['height']}, {pick['side']}"
        place = (plan.get("places") or {}).get(number, "")
        people, subjects = {}, {}
        for index, label in enumerate(labels):
            mine = {name: values[(number - 1) * len(labels) + index] for name, values in own.items()}
            mine["age"] = ages.get(label, mine["age"])
            if label not in ages and mine["age"] in ages.values():  # two "22 year old men" read as one person twice
                mine["age"] = next(age for age in AGES[AGES.index(mine["age"]) + 1:] + AGES if age not in ages.values())
            look = ((plan.get("looks") or {}).get(number) or {}).get(label, "")
            if genders.get(label) == "female":  # looks are dealt before a gender is picked: a live "woman" had a beard
                look = _FACIAL_HAIR.sub("", look)
            look = natural_hair(look, mine["hair colour"], said, ages.get(label))
            if label in men:
                mine["build"] = FOR_MEN.get(mine["build"], mine["build"])
            if placing and label in placing["bare"] and mine["clothing"] not in BARE_BELOW:
                mine["clothing"] = mine["bare clothing"]  # their body below the waist takes part in the act
            worn = FOR_MEN.get(mine["clothing"], mine["clothing"]) if label in men else mine["clothing"]
            people[label] = {"look": look, "age": f"{mine['age']} years old", "build": mine["build"],
                             "skin detail": mine["skin detail"],
                             "clothing": worn if worn == NOTHING else f"{worn}, mostly {mine['colour']}"}
            if label in picked:  # the gender the idea implies, kept over the whole set
                people[label]["gender"] = picked[label]
            if index:  # partners are framed around the main person: a detail of theirs read as one more person, and
                # four fully described people ran past 300 words in a live set
                del people[label]["skin detail"]
                people[label]["look"] = _EYES.sub("", look)
                if pick["framing"] != FACES_SEEN and label not in ages:  # a dealt age only for a face the framing shows
                    del people[label]["age"]
                if pick["framing"] == FACES_OUT:  # a body without its head: its skin, never its hair
                    skin = _look(look).get("skin")
                    del people[label]["look"]
                    people[label].update({"skin": f"{skin} skin"} if skin else {})
                people[label]["describe"] = SEEN[pick["framing"]]  # what the prompt names of them, and nothing else
            if label in bound:
                people[label]["held"] = HELD
            subjects[label] = {**_look(look), "build": mine["build"], "detail": f"{mine['age']} years old"}
        shot = {"capture": pick["capture"], "finish": CAPTURES[pick["capture"]], "camera": camera,
                "pose": pick["pose"], "light": pick["light"], "expression": pick["expression"], "place": place,
                "background": pick["background"]}
        if details:  # what the writer says of the genitals this image shows (rules.KREA_ADULT), never sent as a choice
            shot["detail"] = details[number - 1]
        if ruled:  # this image's option of each rule that offers several
            shot["from the rules"] = "; ".join(values[number - 1] for values in ruled)
        position, actions = {labels[0]: pick["pose"]}, _acts(brief)
        if len(labels) == 1:  # no colour for the act's objects: live writers invented props to carry it
            shot.update(people[labels[0]])
        else:
            if all(person["clothing"] == NOTHING for person in people.values()):
                # Said once for the image: given to each person, every one of them got a sentence of their own.
                for person in people.values():
                    del person["clothing"]
                shot["clothing"] = f"everyone {NOTHING}"
            shot.update(framing=pick["framing"], people=people)
        if placing:
            # The camera from a side that shows the placement's contacts: from behind, the faces turned to the camera
            # in most placements cannot be.
            view = placing["view"]
            # The position's everyday name (from the pick; code holds no such words) in the camera words the
            # opening copies, as the references open ("a medium shot of ... in the ... position"): given apart or on
            # a meeting, the writer left it out of nine prompts in ten.
            camera = (f"{pick['distance']} {VIEWS[view]}" if view in OWN_HEIGHT
                      else f"{pick['distance']} from {pick['height']}, {VIEWS[view]}")
            # Its everyday name, from the pick (code holds no such words), for krea_finish.
            placed_text = " ".join([*placing["people"].values(), *placing["meetings"]])
            if (name := position_name(placing.get("position"), brief["input"]["request"], placed_text)):
                shot["position"] = name
            del shot["pose"]
            # A bound person's hands rest nowhere; a partner whose face is out of the frame turns it nowhere.
            dropped = lambda label: ((_HANDS,) if label in bound else ()) + (
                (_FACE,) if label != labels[0] and pick["framing"] == FACES_OUT else ())
            def worded(label, clause):
                if label != labels[0]:
                    return _AT_CAMERA.sub(f"toward {labels[0]}", clause)
                return LOOK_BACK if view in BEHIND_VIEWS and _FACE.match(clause) else clause
            shot.update(camera=camera, meetings=placing["meetings"], placement={
                label: "; ".join(worded(label, clause) for clause in _FRAME_SIDE.sub("", text).split("; ")
                                 if not any(pattern.match(clause) for pattern in dropped(label)))
                for label, text in placing["people"].items()})
            position = placing["people"]
            # Each person by their role (rules.KREA_ROLES), how deep a mouth goes, and whether a man is entered (his
            # own line of the rule): the same for every pair, gender only fills the words.
            for label, role in placing["roles"].items():
                people[label]["role"] = role
            if placing["roles"] and placing["mouths"] and depths:
                shot["depth"] = depths[number - 1]
            if any(genders.get(label) == "male" for label in placing["entered"]):
                shot["man entered"] = True
            for label, where in placing["own"].items():  # a man entered: where his own genitals are, in his position
                people[label]["own"] = where
            # The record names what everyone does: the meetings, and hands for anyone without one.
            idle = [f"{label} with their hands" for label in labels
                    if not any(meeting.startswith(label) or f" {label}" in meeting for meeting in placing["meetings"])]
            actions = "; ".join([actions, *placing["meetings"], *idle])
        if proven:
            cameras = placing["cameras"]
            start = starts.setdefault(placing["id"], rng.randrange(len(cameras)))
            turn = turns[placing["id"]] = turns.get(placing["id"], -1) + 1
            camera = proven_camera(shot, people, cameras[(start + turn) % len(cameras)], placing, labels)
        elif len(labels) > 1 and pick["framing"] == FIRST_PERSON:
            camera = first_person(labels, people, shot, placing)
        scenes[number] = {"slot": number, "subjects": subjects, "position": position,
                          "actions": actions, "space": place, "camera": camera,
                          "extras": "; ".join([pick["capture"], pick["light"], pick["expression"],
                                               *(f"{label}: {person.get('clothing') or NOTHING}" for label, person in people.items())]),
                          "krea": shot}
    return scenes


def position_name(name, idea, own=""):
    """A position's name without the words it shares with the idea ("<idea word> kneeling between" -> "kneeling
    between"); "" when nothing or only a side is left ("from behind"), or when every word left is already in the
    placement's own text (own: "astride", "kneeling", "edge" said nothing a name adds). Live picks named a set's
    positions after the idea's own words or after the placement's."""
    said = {word_stem(word) for word in content_words(idea)}
    words = [word for word in str(name or "").split() if word_stem(word.casefold()) not in said]
    left = " ".join(words).strip(" ,.-")
    if not left or re.match(r"(?:from|on|in|at|with|by)\b", left, re.IGNORECASE):
        return ""
    placed = {word_stem(word) for word in content_words(own)}
    return "" if own and {word_stem(word) for word in content_words(left)} <= placed else left


_GENITAL_MEETING = re.compile(r"\bentering\b|\bmouth\b|\bhand\b")  # a meeting whose act uses someone's genitals


def _opening(prompt):
    return re.split(r"(?<=[.!?])\s+", prompt.strip(), maxsplit=1)[0]


def opening_problem(prompt, scene, brief):
    """An adult image whose first sentence leaves the act out (no genitals named by their own word, safety.names_genitals)
    though its meetings use them (KREA_GROUP's placed rule). Rendered in the owner's workflow, prompts that said the act
    in the middle, in soft words, showed it in none of fifteen images; said first, with the
    entering part deep inside and clearly visible, in nearly all. People named by role where one enters the other: the
    opening also says it is clearly visible (rules.KREA_ROLES), which a live set left out in three of ten. One retry.
    brief is unused."""
    image = scene.get("krea") or {}
    meetings = image.get("meetings") or ()
    if not any(_GENITAL_MEETING.search(meeting) for meeting in meetings):
        return None
    opening = _opening(prompt)
    if names_genitals(opening):
        if (any(person.get("role") for person in (image.get("people") or {}).values()) and any(re.search(r"\bentering\b", meeting) for meeting in meetings)
                and "clearly visible" not in opening.casefold()):
            return ("The first sentence leaves out that the act is clearly visible. Say in the first sentence that the "
                    "entering part is deep inside, clearly visible where their bodies join.")
        return None
    return ("The first sentence leaves out the act. Say the first meeting in the first sentence, right after the camera: "
            "the main person and the one they are with in this position, then the body part that enters or touches, "
            "deep inside or on the body part it meets, each named by its everyday word, clearly visible where their "
            "bodies join.")


# Neutral words that stand in for a body part: dealt to live writers, they were copied as they were and the images
# showed no act. The writer names each part by its own word.
_STAND_IN = re.compile(r"\b(?:genitals|backside)\b", re.IGNORECASE)


def stand_in_problem(prompt, scene, brief):
    """A placed image whose prompt still says a body part by a neutral stand-in the request itself never uses."""
    if not (scene.get("krea") or {}).get("meetings") or not _STAND_IN.search(prompt):
        return None
    if _STAND_IN.search(" ".join([brief["input"]["request"], *(brief["input"].get("rules") or ())])):
        return None
    return ("The prompt names a body part by a general word. Name each body part by its own everyday word, the one "
            "the adult rule asks for.")


def krea_problem(prompt, scene, brief):
    """What a written Krea 2 prompt breaks of the target's own rules, for its one retry (DatasetTarget.problem)."""
    return opening_problem(prompt, scene, brief) or stand_in_problem(prompt, scene, brief)


def krea_names(scene):
    """{label: [role]} for the people of an image named by their role (krea_scenes), where their character triggers go
    (DatasetTarget.names): placed on the first man named, a live set's trigger went on the other man in ten of ten."""
    people = (scene.get("krea") or {}).get("people") or {}
    return {label: [person["role"]] for label, person in people.items() if person.get("role")}


def krea_finish(prompt, scene):
    """The written prompt as it is when its opening says the act (opening_problem); else with a sentence after the
    opening one: the position's everyday name, as the references name the position, and that the bodies are joined in
    clear view."""
    image = scene.get("krea") or {}
    position = (image.get("position") or "").strip()
    if (not image.get("meetings") or (position and position.casefold() in prompt.casefold())
            or names_genitals(_opening(prompt))):
        return prompt
    sentences = re.split(r"(?<=[.!?])\s+", prompt.strip(), maxsplit=1)
    # Where they join said to be seen, with or without a name: images often showed the bodies together with the act
    # itself hidden, and most picks gave no name worth keeping.
    said = (f"They are in {_a(position)} position, their bodies joined in clear view." if position
            else "Their bodies are joined in clear view.")
    return " ".join([sentences[0], said, *sentences[1:]])


def _by_role(text, roles):
    """text with each label of roles ({label: role}) said as that person's role, in one pass, longest label first (a
    role holds words a shorter label may be: "man" in "the man behind")."""
    if not roles:
        return text
    labels = "|".join(re.escape(label) for label in sorted(roles, key=len, reverse=True))
    return re.sub(rf"(?<![\w'])(?:{labels})(?!\w)", lambda found: roles[found[0]], text)


def krea_instruction(brief, scene, family, problem=None, seed=None):
    """One image's writing request: the idea, what Understanding kept and the image's dealt choices."""
    settings = brief.get("settings") or {}
    style, capture = run_style(brief)
    image = dict(scene["krea"])
    detail = image.pop("detail", "")
    image.pop("position", None)  # added by code (krea_finish): given to the writer, it was left out of every prompt
    man_entered = image.pop("man entered", False)  # the rule's own line for a man entered (KREA_MAN_ENTERED)
    framing = image.pop("framing", None)  # told as each partner's "describe": a framing text was copied into prompts
    if capture != "Auto":  # the user's capture decides the photo's look
        image["capture"] = f"{capture} ({image['capture']})"
        image.pop("finish", None)
    # The things the idea names, in every image: placed live sets wrote only the meetings and dropped them.
    if (things := (brief.get("kept_words") or {}).get("objects")):
        image["the idea's things"] = things
    if "placement" in image:  # each other person by their look: a live writer copied the labels from the texts
        # Named with the gender this set gives them: an unstated one was "the person with ..." in a live set of men.
        given = {label: person.get("gender") for label, person in (image.get("people") or {}).items()}
        named = {**brief, "characters": [{**person, "gender": given.get(person["label"]) or person.get("gender")}
                                         for person in brief["characters"]]}
        # Each person by their role where the placement gives roles, as the references name them ("the man behind"):
        # two people of one gender were told apart by look alone otherwise, and the trigger went on the wrong one.
        roles = {label: person["role"] for label, person in (image.get("people") or {}).items() if person.get("role")}
        said = (lambda text: _by_role(text, roles)) if roles else (lambda text: name_people(text, named, scene))
        image["placement"] = {label: said(text) for label, text in image["placement"].items()}
        image["meetings"] = [said(text) for text in image.get("meetings") or ()]
    people = humans(brief)
    group = len(people) > 1
    # The user's rules hold like the idea; one that offers options gives this image its "from the rules" instead, and
    # an act of Understanding's that is another of those options is not this image's.
    offered = rule_options(brief["input"].get("rules"))
    rules = [rule for rule in brief["input"].get("rules") or () if rule not in {rule for rule, _ in offered}]
    chosen = [option for option in str(image.get("from the rules") or "").split("; ") if option]
    others = [option for _, options in offered for option in options if _flat(option) not in map(_flat, chosen)]
    # One person: the idea's own words describe them; a label ("person") or an unstated gender from Understanding made
    # live prompts call a man "a person" against the idea's words. Several: the labels tell the people apart.
    understood = {"kept": brief.get("kept_words") or {}}
    if group:
        understood["people"] = [{key: person[key] for key in ("label", "gender", "appearance") if person.get(key)}
                                for person in people]
        understood["acts"] = [act for act in brief.get("acts") or []
                              if not _of_option(act.get("act"), others) or _of_option(act.get("act"), chosen)]
    elif any(found := [{key: person[key] for key in ("gender", "appearance") if person.get(key)} for person in people]):
        understood["people"] = found
    message = {"idea": brief["input"]["request"], **({"rules": rules} if rules else {}), "understood": understood,
               "image": image}
    if style != "Auto":
        message["style"] = style
    if (ratio := brief_aspect(brief)):
        message["image shape"] = ratio
    words = (KREA_GROUP_WORDS if group else KREA_WORDS)
    system = KREA_RULES.format(words=words.get(settings.get("length"), words["Detailed"]),
                               content=KREA_ADULT.format(detail=ONE_DETAIL.format(detail=detail) if detail else NO_DETAIL)
                               if brief["path"] == "nsfw_character" else KREA_SAFE)
    # A live solo set showed a second, bodiless pair of feet.
    placed = "placement" in image
    system += "\n" + (KREA_GROUP.format(count=len(people), pose="" if placed else GROUP_POSE,
                                        placing=GROUP_PLACED if placed else GROUP_FREE) if group else KREA_ONE)
    if group:
        system += " " + (GROUP_FIRST_PERSON if framing == FIRST_PERSON else GROUP_THIRD_PERSON)
    if any(person.get("role") for person in (image.get("people") or {}).values()):
        system += "\n" + KREA_ROLES + (" " + KREA_MAN_ENTERED if man_entered else "")
    if (triggers := trigger_rule(brief)):
        system += "\n" + triggers
    if problem:
        system += f"\nYour previous answer broke a rule. Answer again correctly: {problem}"
    return PromptInstruction(system_message=system, user_message=json.dumps(message, ensure_ascii=False, indent=1),
                             model_family=family, diagnostic_stage="dataset:krea", max_tokens=KREA_TOKENS,
                             hard_max_tokens=KREA_TOKENS, stream_character_limit=KREA_TOKENS * 6,
                             temperature=creativity_temperature(settings.get("creativity") or "Balanced"),
                             top_p=.95, seed=seed)
