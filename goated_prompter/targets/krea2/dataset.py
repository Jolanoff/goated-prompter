"""Krea 2 sets: each image's shot dealt by code, its final prompt written straight from the idea. The Dataset path of
the Krea 2 target (targets/krea2/).

The scene writer wrote every image as a structured scene and a second writer turned that into the prompt: two long
model answers per set, and the final writer could only polish what the scene said. Good Krea 2 prompts (studied from
real ones, quality-artifacts/tasks/krea-reference) are one paragraph about one photographed moment: the capture and
camera first, then the people (adult age, skin, hair, face, body), one physically complete position with each hand's job
and where the eyes look, the clothing and what is bare, the act as the camera sees it, two to four things around them,
the light on the skin and the finish of that kind of photo. With two or more people the strong ones describe one main
person in full and frame the partners around them (cut by the frame's edge, a first-person view, faces out of frame),
every contact said with its owner.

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
from ...features.dataset.triggers import run_style
from ...features.dataset.understanding import is_human, stated_gender
from ...features.vocabulary.retrieval import entry_parts, word_stem
from ...contracts import PromptInstruction
from ...options.targets import canonical_target
from ...prompting.creativity import creativity_temperature
from ..shared.deal import HELD, bound_people, deal_placements
from ..shared.pick import enterers, humans, implied_genders, pick_placements, placed_set
from ..shared.placements import MOST_PEOPLE, VIEWS
from .choices import (ADULT_CLOTHING, ADULT_EXPRESSIONS, AGES, BACK_RESTING, BACKGROUNDS, BARE_BELOW, BUILDS,
                      BUSY_MOUTH_EXPRESSIONS, CAMERA_PERSON, CAPTURE_FIXES, CAPTURES, COLOURS, DISTANCES, EXPRESSIONS,
                      FACES_OUT, FACES_SEEN, FIRST_PERSON, FOR_MEN, FRAMINGS, FRONT_OF, HEIGHTS, LIGHTS, NOTHING,
                      ONE_PERSON_CAPTURES, POSES, SAFE_CLOTHING, SIDES, SKIN_DETAILS)
from .rules import (GROUP_FIRST_PERSON, GROUP_FREE, GROUP_PLACED, GROUP_POSE, GROUP_THIRD_PERSON, KREA_ADULT,
                    KREA_GROUP, KREA_GROUP_WORDS, KREA_ONE, KREA_RULES, KREA_SAFE, KREA_TOKENS, KREA_WORDS)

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


def first_person(labels, people, shot, placing=None):
    """Make one image a first-person view: the eyes of a partner who meets the main person (labels[0]), else the first
    partner, are the camera. That person keeps only what the frame can show of them (build, skin colour, clothing),
    their placement loses where their face turns, and the camera is their view. Returns the camera."""
    main, partners = labels[0], labels[1:]
    meetings = (placing or {}).get("meetings") or ()
    seer = next((partner for meeting in meetings if _says(meeting, main) for partner in partners
                 if _says(meeting, partner)), partners[0])
    skin = _look(people[seer].get("look") or "").get("skin")
    people[seer] = {**{key: value for key, value in people[seer].items()
                       if key not in ("look", "age", "skin detail")},
                    **({"skin": f"{skin} skin"} if skin else {}), "in view": CAMERA_PERSON}
    if placing:  # where their face turns and where they are in the frame are the camera's now
        kept = [clause for clause in shot["placement"][seer].split("; ") if not _FACE.match(clause)]
        shot["placement"] = {**shot["placement"], seer: _IN_FRAME.sub("", "; ".join(kept))}
    shot["camera"] = "a first-person point of view"  # live writers copied any longer camera text word for word
    return shot["camera"]



def krea_scenes(session, brief, plan, total, rng, *, checkpoint=lambda: None, progress=print):
    """{slot: scene} for every image: its dealt choices under "krea" and, for the run's results, the same choices in
    the usual scene fields. One person's choices sit in the image itself; with two or more, each person's sit under
    "people" and the image also gets a framing. An adult set of two or more also gets every person's placement there
    and, for anyone the idea leaves unstated, the gender it implies (one model call, pick_placements); everything else
    is dealt without a model call."""
    labels = [person["label"] for person in humans(brief)]
    implied = implied_genders(brief, labels) if len(labels) > 1 else {}
    found, picked = pick_placements(session, brief, labels, total, implied, checkpoint=checkpoint,
                                    progress=progress) if placed_set(brief, labels) else ([], {})
    picked = {**implied, **picked, **{label: "male" for label in enterers(found) if label in picked}}
    genders = {**{person["label"]: stated_gender(person) for person in humans(brief)}, **picked}
    men = {label for label, gender in genders.items() if gender == "male"}
    placed = deal_placements(found, total, rng, men) if found else {}
    bound = bound_people(brief, labels)
    adult = brief["path"] == "nsfw_character"
    clothing = ADULT_CLOTHING if adult else SAFE_CLOTHING
    # With partners, the framing decides a first-person view; a mirror selfie or a first-person capture beside it
    # contradicted it in a live set.
    captures = CAPTURES if len(labels) == 1 else tuple(capture for capture in CAPTURES if capture not in ONE_PERSON_CAPTURES)
    picks = {name: _cycle(options, total, rng) for name, options in (
        ("capture", captures), ("height", HEIGHTS), ("side", SIDES), ("distance", DISTANCES), ("pose", POSES),
        ("light", LIGHTS), ("expression", ADULT_EXPRESSIONS if adult else EXPRESSIONS),
        ("busy mouth", BUSY_MOUTH_EXPRESSIONS), ("framing", FRAMINGS), ("background", BACKGROUNDS))}
    # Each person's own: one cycle for all the people of a set, so the people of one image differ.
    own = {name: _cycle(options, total * len(labels), rng) for name, options in (
        ("age", AGES), ("build", BUILDS), ("clothing", clothing), ("bare clothing", BARE_BELOW), ("colour", COLOURS),
        ("skin detail", SKIN_DETAILS))}
    scenes = {}
    for number in range(1, total + 1):
        pick = {name: values[number - 1] for name, values in picks.items()}
        if pick["pose"] in BACK_RESTING:
            pick["side"] = FRONT_OF.get(pick["side"], pick["side"])
        pick.update(CAPTURE_FIXES.get(pick["capture"], {}))
        placing = placed.get(number)
        if placing and labels[0] in placing["mouths"]:  # the main person's mouth is in the act: their eyes show it
            pick["expression"] = pick["busy mouth"]
        camera = f"{pick['distance']} from {pick['height']}, {pick['side']}"
        place = (plan.get("places") or {}).get(number, "")
        people, subjects = {}, {}
        for index, label in enumerate(labels):
            mine = {name: values[(number - 1) * len(labels) + index] for name, values in own.items()}
            look = ((plan.get("looks") or {}).get(number) or {}).get(label, "")
            if genders.get(label) == "female":  # looks are dealt before a gender is picked: a live "woman" had a beard
                look = _FACIAL_HAIR.sub("", look)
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
                if pick["framing"] != FACES_SEEN:  # an age only for a partner whose face the framing shows
                    del people[label]["age"]
            if label in bound:
                people[label]["held"] = HELD
            subjects[label] = {**_look(look), "build": mine["build"], "detail": f"{mine['age']} years old"}
        shot = {"capture": pick["capture"], "finish": CAPTURES[pick["capture"]], "camera": camera,
                "pose": pick["pose"], "light": pick["light"], "expression": pick["expression"], "place": place,
                "background": pick["background"]}
        position, actions = {labels[0]: pick["pose"]}, _acts(brief)
        if len(labels) == 1:  # no colour for the act's objects: live writers invented props to carry it
            shot.update(people[labels[0]])
        else:
            shot.update(framing=pick["framing"], people=people)
        if placing:
            # The camera from a side that shows the placement's contacts: from behind, the faces turned to the camera
            # in most placements cannot be.
            view = placing["view"]
            camera = (f"{pick['distance']} from directly above" if view == "above"
                      else f"{pick['distance']} from {pick['height']}, {VIEWS[view]}")
            del shot["pose"]
            # A bound person's hands rest nowhere; a partner whose face is out of the frame turns it nowhere.
            dropped = lambda label: ((_HANDS,) if label in bound else ()) + (
                (_FACE,) if label != labels[0] and pick["framing"] == FACES_OUT else ())
            shot.update(camera=camera, meetings=placing["meetings"], placement={
                label: "; ".join(clause for clause in text.split("; ")
                                 if not any(pattern.match(clause) for pattern in dropped(label)))
                for label, text in placing["people"].items()})
            position = placing["people"]
            # The record names what everyone does: the meetings, and hands for anyone without one.
            idle = [f"{label} with their hands" for label in labels
                    if not any(meeting.startswith(label) or f" {label}" in meeting for meeting in placing["meetings"])]
            actions = "; ".join([actions, *placing["meetings"], *idle])
        if len(labels) > 1 and pick["framing"] == FIRST_PERSON:
            camera = first_person(labels, people, shot, placing)
        scenes[number] = {"slot": number, "subjects": subjects, "position": position,
                          "actions": actions, "space": place, "camera": camera,
                          "extras": "; ".join([pick["capture"], pick["light"], pick["expression"],
                                               *(f"{label}: {person['clothing']}" for label, person in people.items())]),
                          "krea": shot}
    return scenes


def krea_instruction(brief, scene, family, problem=None, seed=None):
    """One image's writing request: the idea, what Understanding kept and the image's dealt choices."""
    settings = brief.get("settings") or {}
    style, capture = run_style(brief)
    image = dict(scene["krea"])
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
        image["placement"] = {label: name_people(text, named, scene) for label, text in image["placement"].items()}
        image["meetings"] = [name_people(text, named, scene) for text in image.get("meetings") or ()]
    people = humans(brief)
    group = len(people) > 1
    # One person: the idea's own words describe them; a label ("person") or an unstated gender from Understanding made
    # live prompts call a man "a person" against the idea's words. Several: the labels tell the people apart.
    understood = {"kept": brief.get("kept_words") or {}}
    if group:
        understood["people"] = [{key: person[key] for key in ("label", "gender", "appearance") if person.get(key)}
                                for person in people]
        understood["acts"] = brief.get("acts") or []
    elif any(found := [{key: person[key] for key in ("gender", "appearance") if person.get(key)} for person in people]):
        understood["people"] = found
    message = {"idea": brief["input"]["request"], "understood": understood, "image": image}
    if style != "Auto":
        message["style"] = style
    if (ratio := brief_aspect(brief)):
        message["image shape"] = ratio
    words = (KREA_GROUP_WORDS if group else KREA_WORDS)
    system = KREA_RULES.format(words=words.get(settings.get("length"), words["Detailed"]),
                               content=KREA_ADULT if brief["path"] == "nsfw_character" else KREA_SAFE)
    # A live solo set showed a second, bodiless pair of feet.
    placed = "placement" in image
    system += "\n" + (KREA_GROUP.format(count=len(people), pose="" if placed else GROUP_POSE,
                                        placing=GROUP_PLACED if placed else GROUP_FREE) if group else KREA_ONE)
    if group:
        system += " " + (GROUP_FIRST_PERSON if image.get("framing") == FIRST_PERSON else GROUP_THIRD_PERSON)
    if (triggers := trigger_rule(brief)):
        system += "\n" + triggers
    if problem:
        system += f"\nYour previous answer broke a rule. Answer again correctly: {problem}"
    return PromptInstruction(system_message=system, user_message=json.dumps(message, ensure_ascii=False, indent=1),
                             model_family=family, diagnostic_stage="dataset_v2:krea", max_tokens=KREA_TOKENS,
                             hard_max_tokens=KREA_TOKENS, stream_character_limit=KREA_TOKENS * 6,
                             temperature=creativity_temperature(settings.get("creativity") or "Balanced"),
                             top_p=.95, seed=seed)
