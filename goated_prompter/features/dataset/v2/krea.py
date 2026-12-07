"""Krea 2 sets: each image's shot dealt by code, its final prompt written straight from the idea. One file for the
Krea 2 path (the owner's rule: one module per target model).

The scene writer wrote every image as a structured scene and a second writer turned that into the prompt: two long
model answers per set, and the final writer could only polish what the scene said. Good Krea 2 prompts (studied from
real ones, quality-artifacts/tasks/krea-reference) are one paragraph about one photographed moment: the capture and
camera first, then the people (adult age, skin, hair, face, body), one physically complete position with each hand's job
and where the eyes look, the clothing and what is bare, the act as the camera sees it, two to four things around them,
the light on the skin and a short realism tail. With two or more people the strong ones describe one main person in
full and frame the partners around them (cut by the frame's edge, a first-person view, faces out of frame), every
contact said with its owner.

Here code deals every image the choices that make a set varied (krea_scenes): the kind of photo, the camera's distance,
height and side, the main person's position, the light and an expression, how the partners are framed when there are
any, and each person's adult age, build and clothing, beside the place and look the vocabulary plan already dealt
(policies.plan_vocabulary). Each final prompt is written in one call per image from the idea, what Understanding kept
and those choices (write_krea_prompts, KREA_RULES); the idea always wins over a dealt choice. The user's triggers are
placed by code as for every Dataset prompt (prompts.place_triggers).

It applies to Krea 2 sets of one to four humans, none of them a known character, with invented scenes and no Actions &
Poses entry (krea_applies). Things Understanding lists as characters are part of the act.
"""

import json

from ...vocabulary.retrieval import entry_parts, word_stem
from ....backends.factory import create_backend
from ....backends.recovery import GenerationRecovery, RunawayRecoveryError
from ....contracts import PromptInstruction, effective_model_family
from ....director_profiles import resolve_director_config
from ....options.targets import canonical_target
from ....prompting.creativity import creativity_temperature
from ....workflow_output import WorkflowFormatError, normalize_workflow_output
from .aspect import brief_aspect
from .prompts import image_seed, label_problem, place_triggers, scene_slot, trigger_problem, trigger_rule
from .triggers import run_style
from .understanding import is_human

KREA_TARGET = "Krea 2"
MOST_PEOPLE = 4
LOOK_FIELDS = {word_stem(field): field for field in ("hair", "eyes", "skin")}  # a dealt look's parts by their last word

# ---------------------------------------------------------------- what code deals to each image

# The kind of photo, said in the prompt's opening words (Krea weighs the opening most).
CAPTURES = ("a casual smartphone photo", "a candid iPhone snapshot", "an amateur phone photo taken with direct flash",
            "a photorealistic glamour photograph", "a candid 35mm film photograph", "a soft natural-light portrait photograph",
            "a raw unedited smartphone snapshot", "a candid fine art photograph", "a mirror selfie taken with a smartphone",
            "a first-person phone photo looking down at the person")
ONE_PERSON_CAPTURES = ("a mirror selfie taken with a smartphone", "a first-person phone photo looking down at the person")
# The camera's distance, height and side, dealt separately so a set mixes them ("a close shot from a low angle,
# three-quarter from behind").
DISTANCES = ("a close shot", "a medium shot from the thighs up", "a full-body shot", "a close three-quarter body shot")
HEIGHTS = ("a low angle", "eye level", "slightly above", "an extreme low angle near the floor", "a high angle")
SIDES = ("from the front", "three-quarter from the front", "from the side", "three-quarter from behind", "from behind")
# One physically complete position per image (the main person's with two or more): what holds the weight and how the
# body is set; the idea's act happens in it.
POSES = ("standing upright, weight on one leg", "standing, the upper body turned at the waist",
         "bending forward at the waist with straight legs", "kneeling upright", "kneeling and leaning forward on the elbows",
         "on all fours", "squatting with the knees apart", "sitting with the knees drawn up",
         "sitting with the legs stretched out, leaning back on the hands", "lying on the back", "lying on one side",
         "lying face down, propped on the forearms", "lying face down with the hips raised")
# How the other people of an image are framed around the main person (the strongest multi-person references).
FRAMINGS = ("every person fully in the frame, each face visible",
            "the main person in full, the others only partly in the frame, cut by its edge",
            "a first-person view: the camera is one partner's eyes, only that partner's hands and body below the eyes "
            "in view",
            "the main person in full, the others' faces out of the frame and their bodies in it")
# Each person's own variety: an adult age, a build, how they are dressed and a colour for it. The idea's words win.
AGES = tuple(range(20, 31))
BUILDS = ("slim", "lean", "athletic", "toned", "slender", "stocky", "muscular", "soft", "petite",
          "broad-shouldered", "heavyset", "average")
SAFE_CLOTHING = ("a casual outfit", "sportswear", "loungewear", "swimwear", "a smart outfit", "summer clothes",
                 "a layered outfit", "streetwear")
ADULT_CLOTHING = ("wearing nothing at all", "nothing but socks or stockings", "only a top, bare below the waist",
                  "underwear pulled down around the thighs", "an open shirt or jacket over a bare body",
                  "underwear pulled to one side", "a top pushed up to the chest, underwear on",
                  "a full outfit pushed open or aside")
COLOURS = ("black", "white", "red", "navy", "pastel pink", "grey", "olive green", "burgundy", "sky blue", "beige",
           "yellow", "lavender")
LIGHTS = ("bright even daylight from a window", "harsh direct on-camera phone flash", "warm lamp light in a dim room",
          "golden hour sunlight", "soft overcast daylight", "dappled sunlight through leaves",
          "bright overhead indoor lights", "colourful neon light", "soft window light from one side",
          "candle-warm low light")
EXPRESSIONS = ("a proud smile", "a shy look with flushed cheeks", "a playful grin", "a smug raised eyebrow",
               "a calm neutral gaze", "a soft inviting smile", "an open-mouthed laugh", "a sulky pout",
               "a focused look", "a teasing smirk", "parted lips and half-closed eyes", "a surprised look")


def krea_people(brief):
    """The humans of the set, in brief order: a thing Understanding listed as a character is part of the act."""
    return [person for person in brief["characters"] if is_human(person)]


def krea_applies(brief, plan, guided):
    """Whether this set is written straight from the idea: Krea 2, one to four humans none of whom is a known
    character, invented scenes and no Actions & Poses entry dealt (an entry is the image's act and keeps its own path)."""
    people = krea_people(brief)
    things = [person for person in brief["characters"] if not is_human(person)]
    # A thing Understanding listed as a character ("object") is part of the act, never another subject: a live request
    # about one man and feet came back as a man and two feet, each placed and posed like a person.
    return (canonical_target((brief.get("settings") or {}).get("target") or "") == KREA_TARGET and not guided
            and 1 <= len(people) <= MOST_PEOPLE and not any(person.get("known") for person in people)
            and all(thing.get("kind") == "object" for thing in things)
            and not plan.get("dealt") and not plan.get("composed"))


def krea_written(scenes):
    """Whether a run's scenes were dealt here, so their final prompts are written by write_krea_prompts."""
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


def krea_scenes(brief, plan, total, rng):
    """{slot: scene} for every image: its dealt choices under "krea" and, for the run's results, the same choices in
    the usual scene fields. No model call. One person's choices sit in the image itself; with two or more, each
    person's sit under "people" and the image also gets a framing."""
    labels = [person["label"] for person in krea_people(brief)]
    clothing = ADULT_CLOTHING if brief["path"] == "nsfw_character" else SAFE_CLOTHING
    # With partners, the framing decides a first-person view; a mirror selfie or a first-person capture beside it
    # contradicted it in a live set.
    captures = CAPTURES if len(labels) == 1 else tuple(capture for capture in CAPTURES if capture not in ONE_PERSON_CAPTURES)
    picks = {name: _cycle(options, total, rng) for name, options in (
        ("capture", captures), ("height", HEIGHTS), ("side", SIDES), ("distance", DISTANCES), ("pose", POSES),
        ("light", LIGHTS), ("expression", EXPRESSIONS), ("framing", FRAMINGS))}
    # Each person's own: one cycle for all the people of a set, so the people of one image differ.
    own = {name: _cycle(options, total * len(labels), rng) for name, options in (
        ("age", AGES), ("build", BUILDS), ("clothing", clothing), ("colour", COLOURS))}
    scenes = {}
    for number in range(1, total + 1):
        pick = {name: values[number - 1] for name, values in picks.items()}
        camera = f"{pick['distance']} from {pick['height']}, {pick['side']}"
        place = (plan.get("places") or {}).get(number, "")
        people, subjects = {}, {}
        for index, label in enumerate(labels):
            mine = {name: values[(number - 1) * len(labels) + index] for name, values in own.items()}
            look = ((plan.get("looks") or {}).get(number) or {}).get(label, "")
            people[label] = {"look": look, "age": f"{mine['age']} years old", "build": mine["build"],
                             "clothing": f"{mine['clothing']}, mostly {mine['colour']}"}
            subjects[label] = {**_look(look), "build": mine["build"], "detail": people[label]["age"]}
        shot = {"capture": pick["capture"], "camera": camera, "pose": pick["pose"], "light": pick["light"],
                "expression": pick["expression"], "place": place}
        if len(labels) == 1:  # no colour for the act's objects: live writers invented props to carry it
            shot.update(people[labels[0]])
        else:
            shot.update(framing=pick["framing"], people=people)
        scenes[number] = {"slot": number, "subjects": subjects, "position": {labels[0]: pick["pose"]},
                          "actions": _acts(brief), "space": place, "camera": camera,
                          "extras": "; ".join([pick["capture"], pick["light"], pick["expression"],
                                               *(f"{label}: {person['clothing']}" for label, person in people.items())]),
                          "krea": shot}
    return scenes


# ---------------------------------------------------------------- the final prompt, one call per image

# The shape the studied Krea 2 prompts share (quality-artifacts/tasks/krea-reference/analysis-*.md), no Builder layers.
KREA_RULES = """You write one prompt for the Krea 2 image model: one finished photograph, described the way the
photographer would describe it. The user message gives the user's idea (it decides who the image is about and what
happens), what was understood from it, and this image's own choices: the kind of photo, the camera, the place, the
light, the pose, the person's look, age, build, clothing and expression. Everything the idea says holds in the image;
the image's choices fill everything the idea leaves open, and where a choice contradicts the idea, the idea wins and
the rest of the choices still hold. The pose is the body's position: the idea's act happens in it.
Write one paragraph of plain sentences, in this order:
1. The first sentence: the kind of photo, the camera's distance, height and side on the person, and the place with
its light.
2. The person: their age as a number of years, then skin, hair (length, texture, style and colour), face and eyes,
build and the body parts this image shows, and marks such as piercings, tattoos, nails or jewellery when they have
any.
3. The pose as one physical moment: what holds the weight, how the body bends, where each hand is and what it does,
and where the eyes look, with the expression. When the person's back is turned to the camera, they look back over
the shoulder at the camera so the face is seen. Every body part is written with its owner's possessive (his, her,
their), never with "a" or "the": an unowned body part is drawn on nobody or on someone else.
4. The clothing as the choice gives it: each garment's kind, colour and material and how it is worn, and what is
bare.
5. The act as the camera sees it: what each hand, body part or object touches, holds or enters, and where it is in
the frame, named plainly in everyday words. A general word in the idea becomes one concrete thing (which object,
what it looks like, where it is). Never repeat the idea's own sentence: show what it means.
6. Two to four concrete things around the person: furniture, objects, the parts of the place behind them.
7. The light: where it comes from and how it falls on the skin.
8. A few words for the look of the photo (for a phone photo: real phone photo quality, natural skin texture).
Use {words} words. Describe only what the camera sees: no sound, smell, thought, story, intention or anything outside
the frame, and say what is there instead of what is not. No quality tags, lists, labels or headings, and never call
the person by a label from the message: describe them.
{content}"""
KREA_ADULT = ("This is an adult image set: name the act and the bodies plainly, in the everyday words the idea uses. "
              "Never soften, hint, moralize or use clinical terms. Whenever the pose and camera show a person's "
              "genitals, they get their own short description by their everyday name: their size and state, and where "
              "they are in the frame. A vague place word stands in for them nowhere. Name each body part once, by one "
              "everyday word.")
KREA_SAFE = "This image is not adult content: no nudity and nothing explicit."  # as scenes/texts.SFW_RULE
KREA_ONE = ("The image shows exactly one person and nobody else is in the frame: every body part in it is theirs and "
            "attached to their body, and a body part the idea names is this person's own, shown on them.")
# Two or more people: one main person in full, the partners framed around them, every contact owned. People told apart
# by look, never by order: a live set that said "the first man" made the two men interchangeable.
KREA_GROUP = ("The image shows exactly {count} people, the ones under \"people\" in the message, and nobody else. One "
              "is the main person, the one the idea is about (the one receiving the act when that is unclear): "
              "describe them in full as in 2 to 4, and the pose is theirs. Frame the others as the image's framing "
              "says, each in a sentence of their own: their age, skin and hair when their head is in the frame, their "
              "build, the parts of their body the frame shows and their clothing. Every person does their part of "
              "the idea's act in this moment: say what each one does, to whom and with which body part, plainly. "
              "Say where each person is (left, right, in front, behind, beneath, above) and what holds each one's "
              "weight, placed so the act is physically possible from where each one is, and every contact between "
              "them with its owner: whose hand, mouth or body touches, holds or enters whose, and where in the frame. "
              "The labels under \"people\" only tell the people apart: never write them. Tell the people apart in the "
              "prompt by their look (hair, skin, build), never by order or number (first, second, other, the "
              "older). With a first-person framing "
              "the first sentence says the camera is that partner's eyes, and that partner appears only as hands and "
              "body below the eyes.")
KREA_WORDS = {"Short": "70 to 110", "Medium": "100 to 150", "Detailed": "140 to 210", "Maximum Detail": "200 to 300"}
KREA_GROUP_WORDS = {"Short": "90 to 140", "Medium": "130 to 190", "Detailed": "170 to 250",
                    "Maximum Detail": "230 to 340"}
KREA_TOKENS = 1100


def krea_instruction(brief, scene, family, problem=None, seed=None):
    """One image's writing request: the idea, what Understanding kept and the image's dealt choices."""
    settings = brief.get("settings") or {}
    style, capture = run_style(brief)
    image = dict(scene["krea"])
    if capture != "Auto":
        image["capture"] = f"{capture} ({image['capture']})"
    people = krea_people(brief)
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
    system += "\n" + (KREA_GROUP.format(count=len(people)) if group else KREA_ONE)
    if (triggers := trigger_rule(brief)):
        system += "\n" + triggers
    if problem:
        system += f"\nYour previous answer broke a rule. Answer again correctly: {problem}"
    return PromptInstruction(system_message=system, user_message=json.dumps(message, ensure_ascii=False, indent=1),
                             model_family=family, diagnostic_stage="dataset_v2:krea", max_tokens=KREA_TOKENS,
                             hard_max_tokens=KREA_TOKENS, stream_character_limit=KREA_TOKENS * 6,
                             temperature=creativity_temperature(settings.get("creativity") or "Balanced"),
                             top_p=.95, seed=seed)


def write_krea_prompts(config, request, brief, scenes, *, checkpoint=lambda: None, progress=print,
                       on_prompt=lambda item: None):
    """One Krea 2 prompt per scene dealt by krea_scenes, each written in one call (krea_instruction), with the user's
    triggers placed by code as for every Dataset prompt. Items as prompts.write_prompts returns them."""
    effective, profile = resolve_director_config(config, request)
    family = effective_model_family(request, profile, effective)
    results = []
    with create_backend(effective).generation_session() as session:
        for position, scene in enumerate(scenes, 1):
            number = scene_slot(scene, position)
            progress(f"Writing final prompt {position} of {len(scenes)} (image {number})...")
            recovery = GenerationRecovery("dataset_v2:krea", [number], progress=progress)
            prompt, problem = "", None
            for _ in (1, 2):
                instruction = krea_instruction(brief, scene, family, problem, image_seed(brief["input"].get("seed"), number))
                try:
                    prompt = normalize_workflow_output(recovery.generate(session, instruction, checkpoint), "Krea 2",
                                                       mode="Enhance")
                except RunawayRecoveryError as error:
                    prompt, problem = "", str(error)
                    break
                except WorkflowFormatError as error:
                    prompt, problem = "", str(error)
                    continue
                problem = label_problem(prompt, brief)
                if not problem:
                    break
            prompt = place_triggers(prompt, brief) if prompt else ""
            failure = None if prompt else (problem or "no prompt was written")
            failure = failure or trigger_problem(prompt, brief)
            recovery.finish("failed" if failure else "succeeded")
            results.append({"slot": number, "index": number, "prompt": "" if failure else prompt,
                            "trigger_ok": failure is None})
            if failure:
                results[-1].update(error=failure, stage="dataset_v2:krea", attempts=recovery.attempts)
            on_prompt(results[-1])
    return results
