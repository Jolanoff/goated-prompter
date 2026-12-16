"""Section 3 — Prompts: each composed scene becomes one final prompt through the Builder.

The scene is fixed: the Builder writes it in the target model's format, style and length and may not move anyone,
change the action, add subjects, objects or a conflicting camera. Builder's own target formatting and clean-up apply
unchanged; one set of library templates is picked for the whole run, so every prompt has the same structure. An
entry's position name reaches the Builder only when the scene's actions say it (position_name). The Builder is asked
for a decided scene (decided_scene): it leaves out its free-form layers (analysis, priority, frame default, mode,
creativity, preservation, Director), which would design the scene again. The run's Director shapes the scenes instead
(scenes.request.director_emphasis), so its emphasis is decided once.

The user's triggers (v2/triggers.py) are applied by code, never left to the model. Exact-text triggers are placed by
place_triggers in the user's exact spelling, pinned ones first, the rest where their kind belongs in the target's
format (an Anima tag line, prose, an Ideogram caption), and the model is told not to write them and not to describe
what they carry; a style trigger also turns the Style setting off. Meaning triggers are notes the model writes in its
own words: code rejects a prompt that copies a note of COPY_WORDS or more words, or that drops or changes a number
the note gives (meaning_problem). A known character (brief version 12) is named, never described. Code also checks
that no numbered character label ("man 1", "woman2") is left in the prompt. After the one retry a label or copied
wording is kept; a lost number fails the image, and so does anyone under 18 in adult content (minor_problem).

A direct set (scenes/direct.py) does not go through the Builder: write_direct_prompts sends one request per image with
what the image was dealt, under the same trigger rules and checks.
"""

from dataclasses import replace
import json
import random
import re

from ...builder.service import GoatedPrompterService, PromptValidationError
from ....backends.factory import create_backend
from ....backends.recovery import GenerationRecovery, RunawayRecoveryError
from ....contracts import effective_model_family
from ....director_profiles import resolve_director_config
from ....options.targets import canonical_target
from ....output_repetition import anima_tag_key
from ....prompt_library import pick_references
from ....workflow_output import WorkflowFormatError, ideogram_json, normalize_workflow_output
from ...vocabulary.retrieval import content_words, word_stem
from .aspect import brief_aspect, shape_rule
from .safety import adult_text, child_place, explicit_text, minor_reference
from .scenes.direct import asked_letters, direct_answer, direct_instruction, ids, named_triggers, notes_on_people, written_texts
from .triggers import brief_triggers, owner, placed, run_style, trigger_text
from .understanding import GENDER_PRONOUNS, is_human, stated_gender

SHAPE_RULE = ("IMAGE SHAPE: the image is {ratio}, a {shape} frame. Describe the framing for it: the people and the action "
              "spread over {along}. Keep the scene's arrangement and camera, and never write the ratio itself.")
SCENE_ORDER = ("subjects", "position", "actions", "space", "camera", "frame", "extras")
# Each image's final prompt samples with its own seed, worked out from the run's seed: the same run seed repeats every
# prompt, and no two images of a run share one. The stride keeps them apart from the next run's (Increment adds one
# to the run's seed) and from a recovery's retries (which add their attempt number).
IMAGE_SEED_STRIDE = 1_000_003
# What the scene writer puts in a person's eyes and expression when the camera cannot see their face (scenes/texts.py
# SUBJECTS). The final writer never sees those fields: image models draw a face the prompt describes, and Krea 2 rear
# views with a described face can come back with a face and a back mixed on one body.
NOT_VISIBLE = "not visible"
FRAME_TAGS = {"full body": "full body", "head to knees": "cowboy shot", "head to hips": "upper body",
              "head and shoulders": "portrait"}

SCENE_RULES = """
The idea is one scene of an IMAGE, already decided. Write it as one prompt for the
target model by polishing and ordering the scene's own words, not by rewriting them: where they already say what the
camera sees, keep them. Keep every person, their appearance, every placement, orientation, support, contact, where each one
looks and the action exactly as given; do not move anyone, change the action or add a touch or gaze the positions
cannot reach. What the scene
leaves open is chosen to suit it. The actions line is the whole action of the image: write
exactly that, in its own words, with no other act. When the idea gives a position name, use that name word for word together with
the action, as plain words and never in quotes (quotes mark text drawn in the image): the target model knows it, so
name it instead of only describing the pose.
Do not add subjects or actions. Keep the camera's viewpoint (side and height); its distance gives way only when it
would show a person of the scene as nothing more than a body part: then show enough of that person to join the part to
them. Each person's frame is decided: show at least that much of them, and
their face when it is visible; on a tag-based target write the frame's tag for the image (the widest frame of the
scene), never a tighter shot tag. Show the framing by describing what the camera sees: where each
person is relative to the others, which parts of each body are visible and where their faces, torsos, hands and feet
are when it matters, how much space each takes, and what lies in the foreground, middle ground and background. A
shot name or a phrase such as "fully visible" never stands in for that description: it may only go with it. Every person of the scene gets a
real presence in the prompt, not only the body parts of the action, and every body part shown is joined to its
owner, who is described in the frame. The scene's extras give the clothing and the light: write them as given, a
person they call bare stays bare with no garment added, and choose only what they leave open, as visible things that suit the scene and the request. A body
part the action uses is bare, so no garment covers it even when the extras give one (no underwear, shorts or
trousers over hips the action uses, no top over a chest it uses). Describe a body part only when the scene's positions and camera let the camera see it; a
body part turned away, hidden behind or under another body, or inside someone is never described as visible.
Never mention anything the image does not show: no hidden or covered body part, nothing outside the frame and no
object the scene does not have, not even to say it is hidden or missing. A still image shows no sound, smell,
breathing, motion over time, feeling named as a word, intention or backstory: write what the camera sees instead (a
face, a pose, a garment, the light). Keep the scene's everyday words for bodies and the act, never clinical terms.
A person's label or number only tells the people apart: never write it, and never call a person by their order;
describe each person by their own appearance instead. Never give anyone an age the idea does not give."""

KNOWN_RULE = """
KNOWN CHARACTERS: {names} {verb} {noun} the target model already knows. Refer to them by name (with
the character and series tag on tag-based targets) and never describe or change their face, hair, eyes, skin or body;
write only their expression, clothing, pose and action."""

ADULT_RULE = """
This is an adult dataset: word the act and the bodies exactly as the scene does, in its everyday words, in every
prompt. Never soften them into euphemisms, implications or vague wording, and never turn them into clinical terms.
Everyone who takes part in the act is bare unless the scene's extras dress them: never add a garment. Whenever the positions and camera let
the camera see a person's genitals, they get their own short description in that person's description: only their
size and state (relaxed or aroused), never a colour; a known character's get only their state and where
they are. Naming them only in the action is not enough. Every intimate body part gets only what the scene gives it:
never a colour, wetness or other detail the scene does not say. Genitals the camera cannot see are not described. Tags name only the act the scene's actions name and body parts this
cast has: no tag for an act the image does not show."""


def position_name(scene):
    """The name of the Actions & Poses entry a scene is built on (the words before its colon), or "". The name counts
    only when the scene's actions say it: a writer that had to adapt or swap the entry wrote other actions, and the
    entry's name would then describe a different act."""
    entry = scene.get("entry") or ""
    name, colon, _ = entry.partition(":")
    name = " ".join(name.split())
    actions = " ".join(str(scene.get("actions") or "").split())
    return name if colon and name and name.casefold() in actions.casefold() else ""


ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
            "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth", "eighteenth",
            "nineteenth", "twentieth")


def unlabel(text, brief):
    """Numbered labels ("man 1") read as "the first man", so the writer has nothing to copy."""
    for person in brief["characters"]:
        found = re.fullmatch(r"(.+?)\s+(\d+)", person["label"].strip())
        if found and 0 < int(found[2]) <= len(ORDINALS):
            # An article already in front ("the man 1") is part of the replacement, never doubled.
            text = re.sub(r"\b(?:the\s+)?" + re.escape(found[0]) + r"\b", f"the {ORDINALS[int(found[2]) - 1]} {found[1]}",
                          text, flags=re.IGNORECASE)
    return text


# At Creative and Dice a person's role ("the slave", "the queen") is shown, not told: the final writer sees them by
# their own look, and the scene's signs carry the role.
SHOWN_ROLES = ("Creative", "Dice")
_NOUN = {"male": "man", "female": "woman"}


def anchors(scene, brief):
    """{label: how the writer sees that person}: a person whose looks change from image to image is named by their
    own look in this scene ("the man with tan skin") instead of an order ("man 1") or, at Creative and
    Dice, a role ("slave"), so the prompt has an anchor to repeat. Known, triggered and named people keep their label
    (a trigger is placed at its person's mention)."""
    from .scenes import varied_labels
    varied, people = varied_labels(brief), {}
    shown = (brief.get("settings") or {}).get("creativity") in SHOWN_ROLES
    # Labels that share a word ("man", "another man") tell nobody apart: a live prompt called both "the man". Anima's
    # prose and tags keep the labels: named by a look, a live Anima writer took the look as said and dropped the rest.
    said = [set(content_words(person["label"])) for person in brief["characters"]]
    tagged = canonical_target((brief.get("settings") or {}).get("target") or "Generic") == "Anima"
    alike = set() if tagged else {person["label"] for person, words in zip(brief["characters"], said)
                                  if sum(bool(words & other) for other in said) > 1}
    # Written as words, never in brackets or with commas: brackets weigh tags in tag-based targets and commas split a
    # tag line, so an anchor reads the same in prose and in a tag line.
    plain = lambda value: re.sub(r"\s*[,;()\[\]]+\s*", " ", str(value or "")).strip()
    for person in brief["characters"]:
        found = re.fullmatch(r"(.+?)\s+(\d+)", person["label"].strip())
        look = (scene.get("subjects") or {}).get(person["label"]) or {}
        if person["label"] not in varied or not (found or shown or person["label"] in alike):
            continue
        noun = _NOUN.get(stated_gender(person)) if (shown or person["label"] in alike) and is_human(person) else None
        noun = noun or (found[1] if found else person["label"])
        hair = plain(look.get("hair"))
        hair = hair if not hair or re.search(r"\bhair\b", hair) else f"{hair} hair"
        # The name takes the skin's tone (its first part); the full skin description still reaches the prompt.
        tone = plain(str(look.get("skin") or "").split(",")[0])
        eyes = "" if hidden(look.get("eyes")) else plain(look.get("eyes"))
        eyes = eyes if not eyes or re.search(r"\beyes\b", eyes) else f"{eyes} eyes"
        skin = tone if not tone or re.search(r"\bskin\b", tone) else f"{tone} skin"  # "fair skin" is not "fair skin skin"
        details = [part for part in (skin, hair, eyes) if part]
        # A character that is not a human is named by its own covering and parts ("the wolf with grey fur").
        details = details or [part for part in (plain(str(look.get("covering") or "").split(",")[0]),
                                                plain(str(look.get("features") or "").split(",")[0])) if part]
        if details:
            people[person["label"]] = (noun, details)
    # Everyone gets the same amount of look: the least that tells them all apart, so no anchor is part of another.
    for size in range(1, 4):
        result = {label: f"the {noun} with {' and '.join(details[:size])}" for label, (noun, details) in people.items()}
        if len(set(result.values())) == len(result):
            return result
    return {label: anchor for label, anchor in result.items() if list(result.values()).count(anchor) == 1}


def name_people(text, brief, scene):
    """The text with every anchored label replaced by its person's look anchor in this scene (anchors), and any
    numbered label without one by its ordinal (unlabel). Quoted words (text written on something) stay as they are."""
    found = {label.casefold(): anchor for label, anchor in anchors(scene, brief).items()}
    parts = re.split(r'("[^"]*"|“[^”]*”)', text)
    if found:
        # One pass, longest label first: "another man" is one person, and a written anchor is never read as a label.
        labels = "|".join(map(re.escape, sorted(found, key=len, reverse=True)))
        pattern = re.compile(r"\b(?:(?:the|a|an|his|her|their|its)\s+)?(" + labels + r")\b", re.IGNORECASE)
        for index in range(0, len(parts), 2):
            parts[index] = pattern.sub(lambda match: found[match[1].casefold()], parts[index])
    return unlabel("".join(parts), brief)


def plain_names(prompt, brief, scene):
    """The prompt without square brackets a model put around a person's look anchor ("[the man with tan skin] lies"):
    on a tag-based target brackets change how strongly a phrase counts, and the anchor is the app's own name for them.
    An anchor that starts a sentence starts with a capital."""
    found = anchors(scene, brief) if (scene or {}).get("subjects") else {}
    for anchor in sorted(set(found.values()), key=len, reverse=True):
        def plain(match):
            start = not match.string[:match.start()].rstrip() or match.string[:match.start()].rstrip()[-1] in ".!?"
            return match[1][:1].upper() + match[1][1:] if start else match[1]
        prompt = re.sub(r"\[\s*(" + re.escape(anchor) + r")\s*\]", plain, prompt, flags=re.IGNORECASE)
    return prompt


def _requirements(brief, scene):
    """The confirmed requirements for one scene's final prompt, with every person named as in that scene's idea."""
    name = lambda text: name_people(text, brief, scene)
    return ("CONFIRMED DATASET REQUIREMENTS (the scene was written from these: where the scene contradicts them, "
            "they win)\n") + json.dumps({
        "rules": [name(rule) for rule in brief["input"]["rules"]],
        "characters": [{**person, "label": name(person["label"])} for person in brief["characters"]],
        "people": brief["people"], "must": [name(item) for item in brief["must"]],
        "avoid": [name(item) for item in brief["avoid"]]}, ensure_ascii=False)


def hidden(text):
    """Whether a subject field says the camera cannot see it (NOT_VISIBLE), however it is capitalized or punctuated."""
    return " ".join(re.sub(r"[^\w\s]", " ", str(text or "")).split()).casefold() == NOT_VISIBLE


def scene_text(scene, known=frozenset()):
    """The scene as plain labelled lines, the Builder's idea. known: labels of known characters. A scene saved with
    retired fields (clothing, light, mood) is read without them: the final prompt chooses those."""
    from .scenes import retire_fields
    scene = retire_fields(scene)
    lines = []
    for key in SCENE_ORDER:
        if key not in scene:  # a scene saved before frames
            continue
        value = scene[key]
        if key == "subjects":
            for label, person in value.items():
                prefix = f"{label} (known character)" if label in known else label
                lines.append(f"{prefix}: " + "; ".join(f"{field} {text}" for field, text in person.items()
                                                       if not hidden(text)))
        elif key == "frame":
            lines.extend(f"frame of {label}: shows {item['shows']} (tag: {FRAME_TAGS[item['shows']]}), face {item['face']}"
                         for label, item in value.items())
        elif isinstance(value, dict):
            lines.extend(f"{key} of {label}: {text}" for label, text in value.items())
        else:
            lines.append(f"{key}: {value}")
        if key == "actions" and position_name(scene):
            lines.append(f"position name: {position_name(scene)}")
    return "\n".join(lines)


def _covers(trigger, person):
    """What an exact-text trigger already carries, so the model never describes it; None when it carries nothing."""
    whose = f"{person}'s" if person else "its person's"
    return {"character": f"{whose} face, hair, eyes, skin and body", "outfit": f"{whose} outfit",
            "style": "the visual style, medium and rendering", "object": "the object or concept it names"}.get(trigger["kind"])


def _meaning(trigger, person):
    who = person or "its person"
    return {"character": f"who {who} is and how they look", "outfit": f"what {who} wears",
            "style": "the visual style of every image", "object": "an object or concept in the image",
            "other": "the whole image"}[trigger["kind"]]


def _trigger_rule(brief, written=(), known=None):
    """What the writer is told about the triggers. written: the numbers of those the writer writes itself as a person's
    name (scenes/direct.named_triggers): never listed as added by the app or as a note to reword. known: {label: id} when
    the writer knows the people by ids (scenes/direct.ids)."""
    triggers = brief_triggers(brief)
    people = [(known or {}).get(label := owner(brief, number), label) for number in range(1, len(triggers) + 1)]
    own = [trigger for number, trigger in enumerate(triggers, 1) if number not in written]
    parts = []
    if exact := placed(own):
        parts.append("TRIGGERS: the app adds these exact texts to the prompt itself; do not write them or a variant of "
                     "them: " + "; ".join(f'"{trigger_text(trigger)}"' for trigger in exact) + ".")
    if covered := [phrase for trigger, person in zip(triggers, people)
                   if trigger["expand"] == "off" and (phrase := _covers(trigger, person))]:
        parts.append("Their texts already carry " + "; ".join(covered) + ". Never describe these.")
    if meanings := [(trigger, person) for number, (trigger, person) in enumerate(zip(triggers, people), 1)
                    if trigger["expand"] != "off" and number not in written]:
        parts.append("MEANINGS: write in every prompt, in your own words, what each of these notes says. They are notes, "
                     "not prompt text: never copy their wording, but keep every number they give.\n" + "\n".join(
                         f"- {_meaning(trigger, person)}: {trigger['text']}" for trigger, person in meanings))
    return "\n".join(parts)


_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
         "eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_NUMBER_WORDS = "|".join([*sorted(_ONES, key=len, reverse=True), *_TENS, "hundred", "thousand"])


def _holds(prompt, text):
    """Whether a prompt holds an exact text as words of its own ("art" is not in "cart")."""
    return bool(re.search(r"(?<!\w)" + re.escape(text) + r"(?!\w)", prompt))


def _keeps_number(prompt, number):
    """Whether a prompt says a note's number, in digits or, below a hundred, in words ("twenty-two-year-old")."""
    if re.search(r"(?<![\d.,])" + re.escape(number) + r"(?![\d]|[.,]\d)", prompt):
        return True
    if not number.isdigit() or int(number) > 99:
        return False
    tens, ones = divmod(int(number), 10)
    words = [_ONES[int(number)]] if int(number) < 20 else [_TENS[tens - 2], *([_ONES[ones]] if ones else [])]
    # Whole number words only: "two" is not said by "twenty-two" or "two hundred".
    said = [tuple(re.split(r"[\s-]+", found.casefold())) for found in re.findall(
        r"\b(?:" + _NUMBER_WORDS + r")(?:[\s-]+(?:" + _NUMBER_WORDS + r"))*\b", prompt, re.IGNORECASE)]
    return tuple(words) in said


# A meaning of one or two words may simply be the natural wording, so only longer ones must be rewritten.
COPY_WORDS = 3


def _flat(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def meaning_problem(prompt, brief):
    """(why the prompt mishandles a meaning-only trigger, whether that loses a fact) or None: it copied the note's
    wording, or it dropped or changed a number the note gives."""
    flat = _flat(prompt)
    for trigger in brief_triggers(brief):
        if trigger["expand"] != "on":
            continue
        for number in re.findall(r"\d+(?:[.,]\d+)?", trigger["text"]):
            if not _keeps_number(prompt, number):
                return (f'The prompt must keep the number {number} from the note "{trigger["text"]}".', True)
        words = _flat(trigger["text"])
        if len(words.split()) >= COPY_WORDS and re.search(r"\b" + re.escape(words) + r"\b", flat):
            return (f'The prompt copies the note "{trigger["text"]}" word for word. Write what it says in your own '
                    "words instead.", False)
    return None


def _known_rule(brief):
    names = [person["label"] for person in brief["characters"] if person.get("known") is True]
    if not names:
        return ""
    one = len(names) == 1
    return KNOWN_RULE.format(names=" and ".join(names), verb="is" if one else "are",
                             noun="an established character" if one else "established characters")


_META_TAG = re.compile(r"(?:score[_ ]\d+(?:[_ ]up)?|masterpiece|(?:best|good|normal|high|amazing|low|worst) quality|absurdres|"
                       r"highres|newest|recent|mid|early|old|year \d{4}|safe|sensitive|nsfw|explicit|questionable|general|"
                       r"\d+\+?(?:boy|girl|other)s?|multiple (?:boys|girls|others)|solo|no humans)", re.IGNORECASE)


def _plain_tag(field):
    return re.sub(r":\d+(?:\.\d+)?\)?$", "", field.strip()).lstrip("(").strip().replace("_", " ")


MAX_TAG_WORDS = 8  # a field with more words is a phrase, not an Anima tag
# A field wholly in square brackets is a model's placeholder for a person ("[man with fair skin]"), never an Anima tag.
_BRACKETED = re.compile(r"\[[^\[\]]*\]")


# A Qwen tag line holds more phrases: a live one with a fifth of them was taken for prose and kept the template's
# "safe, solo" on a two-person image. Prose is still told apart by its sentence ends.
QWEN_TAG_SHARE = 0.6


def _tag_line(text, share=0.9):
    """Whether text is a comma-separated tag line rather than prose. A few fields that are not tags (a phrase a model
    left among them) do not make it prose: a live tag line with one such phrase kept the model's "2men, solo"."""
    fields = [field.strip() for field in text.split(",") if field.strip()]
    tags = sum(1 <= len(field.split()) <= MAX_TAG_WORDS for field in fields)
    return (len(fields) >= 2 and "\n" not in text.strip() and tags >= share * len(fields)
            and not re.search(r"[a-z]{2,}[.!?](?:\s+[A-Z]|\s*$)", text))


# Anima's people-count tags (danbooru): 1boy, 2girls, 1other, solo, and the loose forms models invent ("2people").
# "solo focus" is a tag of its own; any other solo phrase a model invents ("solo man") is a count tag.
_COUNT_TAG = re.compile(r"\d+\+?\s*(?:boy|girl|other|people|person|persons|man|men|woman|women|male|female)s?|"
                        r"solo(?!\s+focus$)(?:[\s-].*)?|multiple (?:boys|girls|others|people)", re.IGNORECASE)
# Quality tags that belong in a negative prompt, never in the positive one.
_LOW_QUALITY_TAG = re.compile(r"(?:worst|low|bad) quality|lowres", re.IGNORECASE)
# Anima's score tags keep their underscores; every other tag is written with spaces.
_SCORE_TAG = re.compile(r"score_\d+(?:_up)?", re.IGNORECASE)
# Anima's quality tags (score, quality and year tags) and its safety tags, which come first and in that order.
_QUALITY_TAG = re.compile(r"score \d+(?: up)?|masterpiece|(?:best|good|normal|high|amazing) quality|absurdres|highres|"
                          r"newest|recent|mid|early|old|year \d{4}", re.IGNORECASE)
_SAFETY_TAG = re.compile(r"(?:rating\s*:?\s*)?(safe|sensitive|nsfw|explicit|questionable|general)", re.IGNORECASE)
# Anima's framing tags, widest first: a scene's widest frame decides the one the image gets (FRAME_TAGS).
SHOT_TAGS = ("full body", "cowboy shot", "upper body", "portrait", "close-up")


def scene_gender(scene, label):
    """The gender a scene gives a person the cast leaves open (a couple of unnamed genders): "male" or "female" when that
    person's own position calls them only he or only she (positions name everyone else by label), else None."""
    said = set(re.findall(r"[a-z]+", str(((scene or {}).get("position") or {}).get(label) or "").casefold()))
    he, she = said & GENDER_PRONOUNS["male"], said & GENDER_PRONOUNS["female"]
    return "male" if he and not she else "female" if she and not he else None


def count_tags(characters):
    """The cast as Anima count tags: men are boys, women are girls, anyone else other (a character that is not a human
    whatever its sex, a person of unstated sex); solo for one character."""
    counts = {}
    for person in characters:
        kind = {"male": "boy", "female": "girl"}.get(stated_gender(person), "other") if is_human(person) else "other"
        counts[kind] = counts.get(kind, 0) + int(person.get("count") or 1)
    tags = [f"{number}{kind}{'s' if number > 1 else ''}" for kind in ("boy", "girl", "other")
            if (number := counts.get(kind))]
    return tags + (["solo"] if sum(counts.values()) == 1 else [])


def scene_shot(scene):
    """The framing tag of a scene's widest frame ("full body", "cowboy shot"...), or None for a scene without frames."""
    shows = [item["shows"] for item in ((scene or {}).get("frame") or {}).values() if isinstance(item, dict)]
    tags = [FRAME_TAGS[value] for value in shows if value in FRAME_TAGS]
    return min(tags, key=SHOT_TAGS.index) if tags else None


def anima_tag_line(prompt, brief, scene=None, family=""):
    """An Anima prompt's tag line in Anima's own format: the cast's count tags (the app knows the cast; a model guesses
    them), quality tags first, then one safety tag, then the count tags; spaces instead of underscores (score tags keep
    theirs); no low-quality, unknown score or invented solo tags. With a scene, its framing tag is the one framing tag
    (scene_shot: a model's tighter shot tag would crop the people the scene keeps in frame), and with several people
    "solo focus" is dropped. Prose is left as written. A Qwen model's tag line may hold more phrases (QWEN_TAG_SHARE) and
    loses an artist tag the brief does not say: live ones filled the template's slot with "@none" or a person's name;
    the user's own triggers are placed after this."""
    # The tag lines are the leading lines that are tag lines (a model sometimes breaks them over several lines or
    # blocks); everything after them is prose, separated by one blank line as Anima expects.
    qwen = family == "qwen"
    said = json.dumps(brief, ensure_ascii=False, default=str).casefold().replace("_", " ") if qwen else ""
    lines = prompt.strip().splitlines()
    count = end = 0
    while count < len(lines) and (not lines[count].strip() or _tag_line(lines[count].strip().rstrip(","),
                                                                        QWEN_TAG_SHARE if qwen else 0.9)):
        count += 1
        end = count if lines[count - 1].strip() else end
    count = end
    if not count:
        return prompt
    head = ", ".join(line.strip().rstrip(",") for line in lines[:count] if line.strip())
    prose = "\n".join(lines[count:]).strip()
    separator, rest = ("\n\n", prose) if prose else ("", "")
    quality, safety, tags = [], [], []
    shot = scene_shot(scene)
    several = sum(int(person.get("count") or 1) for person in brief["characters"]) > 1
    # The app's own names for people in this scene ("the man with pale skin") are prose, never a tag.
    named = {re.sub(r"^the\s+", "", anchor).casefold() for anchor in (anchors(scene, brief) if (scene or {}).get("subjects") else {}).values()}
    for field in (field.strip() for field in head.split(",")):
        if field.count("[") != field.count("]"):  # a bracket opened over several tags ("[pale skin, ..., visible]")
            field = field.replace("[", "").replace("]", "").strip()
        if field.startswith("{") and field.endswith("}"):  # braces are no Anima syntax; a live line wrapped every tag
            field = field[1:-1].strip()
        name, colon, after = field.partition(":")  # a person's tags led by their name ("the man with fair skin: fair skin")
        if colon and re.sub(r"^(?:the|a|an)\s+", "", name.strip(), flags=re.IGNORECASE).casefold() in named:
            field = after.strip()
        plain = _plain_tag(field).strip("[]").strip()
        if not field or _COUNT_TAG.fullmatch(plain) or _LOW_QUALITY_TAG.fullmatch(plain):
            continue
        if qwen and field.startswith("@") and field.casefold().replace("_", " ") not in said:
            continue
        if re.sub(r"^(?:the|a|an)\s+", "", plain, flags=re.IGNORECASE).casefold() in named:
            continue
        if len(field.split()) > MAX_TAG_WORDS or _BRACKETED.fullmatch(field):
            continue  # a phrase or a placeholder for a person, not a tag
        if (shot and plain.casefold() in SHOT_TAGS) or (several and plain.casefold() == "solo focus"):
            continue
        if plain.casefold().startswith("score") and not _QUALITY_TAG.fullmatch(plain):
            continue  # a score tag Anima does not know
        if rating := _SAFETY_TAG.fullmatch(plain):
            safety.append(rating[1].casefold())  # one safety tag, in Anima's spelling
            continue
        if not _SCORE_TAG.search(field):
            field = re.sub(r"(?<!\\)_", " ", field)
        group = quality if _QUALITY_TAG.fullmatch(plain) else tags
        if field.casefold() not in (tag.casefold() for tag in quality + tags):
            group.append(field)
    # A tag beside its opposite ("tired", "untired") describes one person each; a tag line cannot say whose.
    kept = {tag.casefold() for tag in tags}
    tags = [tag for tag in tags if "un" + tag.casefold() not in kept
            and not (tag.casefold().startswith("un") and tag.casefold()[2:] in kept)]
    people = count_tags([{**person, "gender": stated_gender(person)
                          or (scene_gender(scene, person["label"]) if is_human(person) else "")}
                         for person in brief["characters"]]) if brief["characters"] else []
    nsfw = (brief.get("input") or {}).get("nsfw")
    if nsfw is False:
        safety = ["safe"]  # the NSFW switch is off: the content is safe whatever rating the model guessed
    elif nsfw and scene:
        shown = " ".join([*_strings({"actions": scene.get("actions"), "position": scene.get("position")}), *tags, rest])
        if explicit_text(shown):
            # The scene or the prompt shows genitals or a sexual act: live runs still guessed a milder rating, also
            # for a solo image whose genitals only the prompt describes.
            safety = ["explicit"]
        elif safety[:1] in ([], ["safe"]) and adult_text(shown):
            safety = ["nsfw"]  # a live nude image whose prompt named no genitals was still tagged "safe"
    # Every sentence of the prose starts with a capital: a live prose started some in lowercase ("her left hand is").
    rest = re.sub(r"(^|[.!?]\s+)([a-z])", lambda match: match[1] + match[2].upper(), rest)
    return ", ".join([*quality, *safety[:1], *people, *([shot] if shot else []), *tags]) + separator + rest


def _ordered(triggers):
    """(pinned, the rest), each in list order."""
    return [trigger for trigger in triggers if trigger["start"]], [trigger for trigger in triggers if not trigger["start"]]


def _tag_base(tag):
    """A tag's key without its qualifiers in parentheses, nested ones too ("cu chulainn (fate)" -> "cuchulainn",
    "fate (fate (series))" -> "fate")."""
    plain = re.sub(r":\d+(?:\.\d+)?\)?$", "", tag.strip())
    return anima_tag_key(re.split(r"\s*\\?\(", plain, maxsplit=1)[0] or plain)


def _anima_with_triggers(prompt, triggers):
    """The tag line, in Anima's section order: pinned triggers; quality, safety and count tags; character and outfit
    triggers; style and other triggers; the model's other tags; object triggers. Tags the model wrote for a trigger in
    another spelling (underscores, unescaped parentheses, other case) are replaced by the user's exact text."""
    texts = [trigger_text(trigger) for trigger in triggers]
    parts = re.split(r"(\r?\n[ \t]*\r?\n)", prompt, maxsplit=1)
    head, separator, rest = (parts + ["", ""])[:3]
    pinned, others = _ordered(triggers)
    if not _tag_line(head):
        # No leading tag line to edit: the triggers become one.
        return ", ".join(trigger_text(trigger) for trigger in pinned + others) + "\n\n" + prompt.strip()
    keys = {anima_tag_key(tag) for text in texts for tag in text.split(",") if tag.strip()}
    # A trigger is exact text: the model's own forms of its tags go, also the name without its qualifier ("cu chulainn"
    # for "cu chulainn \(fate\)") and the name with another qualifier ("fate \(fate_series\)" for "fate \(series\)").
    bases = {_tag_base(tag) for text in texts for tag in text.split(",") if _tag_base(tag) != anima_tag_key(tag)}
    kept = [field.strip() for field in head.split(",") if field.strip() and anima_tag_key(field) not in keys
            and _tag_base(field) not in bases]
    meta = next((index for index, field in enumerate(kept) if not _META_TAG.fullmatch(_plain_tag(field))), len(kept))
    group = lambda *kinds: [trigger_text(trigger) for trigger in others if trigger["kind"] in kinds]
    fields = [*map(trigger_text, pinned), *kept[:meta], *group("character", "outfit"), *group("style", "other"),
              *kept[meta:], *group("object")]
    return ", ".join(fields) + separator + rest


def _mention(text, names, exact=()):
    """Where one of a person's names is first mentioned as a word in text, or -1; never inside one of the exact texts, which
    stay as they are."""
    taken = [match.span() for item in exact if item for match in re.finditer(re.escape(item), text, re.IGNORECASE)]
    found = [match.start() for name in names or () if name
             for match in re.finditer(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", text, re.IGNORECASE)
             if not any(start <= match.start() < end for start, end in taken)]
    return min(found, default=-1)


def _without(text, trigger):
    """text with the trigger's exact text taken out where it stands as its own list item (it is placed again)."""
    found = text.casefold().find(trigger.casefold())
    if found < 0 or not re.search(r"(?:^|[,;]\s*)$", text[:found]) or not re.match(r"\s*(?:[,;.]|$)", text[found + len(trigger):]):
        return text
    text = text[:found] + text[found + len(trigger):]
    text = re.sub(r"[ \t]{2,}", " ", re.sub(r"\s+([,.;:!?])", r"\1", text)).strip()
    return re.sub(r"^[,;:.]\s*|[,;]\s*(?=[,;.])", "", text)


def _lead(texts, text):
    """texts in front of text, comma separated."""
    texts = [item for item in texts if item]
    if not texts:
        return text
    lead = ", ".join(texts)
    return lead + ("" if not text else " " if lead[-1] in ",.;:" else ", ") + text.lstrip()


def _prose_with_triggers(prompt, triggers, owners):
    """Prose: pinned triggers lead the prompt and nothing else does. A character trigger goes in front of its person's
    first mention ("the clo21 woman kneels"), or in its place when the text already ends with that word ("a tall dark
    man" for "a man"); a text the prompt already says in a sentence stays there, and every other one ends the prompt. A
    trigger already standing as its own list item is moved. Every outfit, style and object text used to lead the prompt,
    pinned or not, in front of its first sentence."""
    for trigger in triggers:
        prompt = _without(prompt, trigger_text(trigger))
    pinned, others = _ordered(triggers)
    trail = []
    for trigger in others:
        text, names = trigger_text(trigger), owners.get(id(trigger)) or ()
        if _holds(prompt, text):
            continue
        position = _mention(prompt, names, map(trigger_text, others)) if trigger["kind"] == "character" else -1
        if position >= 0:
            named = next(name for name in names if prompt[position:position + len(name)].casefold() == name.casefold())
            same = text.casefold().split()[-1] == named.casefold().split()[-1]
            before = prompt[:position]
            if re.match(r"(?:an?|the)\s", text, re.IGNORECASE):  # its own article takes the place of the one there
                before = re.sub(r"\b(?:an?|the)\s+$", "", before, flags=re.IGNORECASE)
            prompt = before + text + ("" if same else " ") + prompt[position + (len(named) if same else 0):]
        else:
            trail.append(text)
    if trail:
        prompt = prompt.rstrip()
        prompt += (" " if not prompt or prompt[-1] in ".!?" else ", ") + ", ".join(trail)
    return _lead(list(map(trigger_text, pinned)), prompt)


def _caption_with_triggers(prompt, triggers, owners):
    """An Ideogram caption: character and outfit triggers lead the description of the element that mentions their
    person, style triggers lead style_description.aesthetics, and the rest (and pinned ones, first) lead
    high_level_description, the caption's first text."""
    try:
        caption = json.loads(prompt)
    except ValueError:
        return prompt  # not a caption: trigger_problem reports it
    elements = caption["compositional_deconstruction"]["elements"]
    style = caption.get("style_description")
    pinned, others = _ordered(triggers)
    lead = []
    for trigger in others:
        text = trigger_text(trigger)
        element = next((item for item in elements if trigger["kind"] in ("character", "outfit")
                        and _mention(item["desc"], owners.get(id(trigger))) >= 0), None)
        if element is not None:
            element["desc"] = _lead([text], _without(element["desc"], text))
        elif trigger["kind"] == "style" and style:
            style["aesthetics"] = _lead([text], _without(style["aesthetics"], text))
        else:
            lead.append(text)
    summary = caption.get("high_level_description", "")
    for text in map(trigger_text, pinned + others):
        summary = _without(summary, text)
    summary = _lead([*map(trigger_text, pinned), *lead], summary)
    return ideogram_json({**({"high_level_description": summary} if summary else {}),
                          **{key: value for key, value in caption.items() if key != "high_level_description"}})


def place_triggers(prompt, brief):
    """The final prompt with the exact text of every exact-text trigger in it, placed for the target's format."""
    every = brief_triggers(brief)
    triggers = placed(every)
    if not triggers or not prompt.strip():
        return prompt
    # A person is found by their label or, for a numbered label, the ordinal the writer saw ("first man").
    owners = {id(trigger): [label, re.sub(r"^the\s+", "", unlabel(label, brief))] if (label := owner(brief, number)) else []
              for number, trigger in enumerate(every, 1)}
    target = canonical_target(brief["settings"]["target"])
    if target == "Ideogram4":
        return _caption_with_triggers(prompt, triggers, owners)
    if target == "Anima":
        return _anima_with_triggers(prompt, triggers)
    return _prose_with_triggers(prompt, triggers, owners)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def trigger_problem(prompt, brief):
    """Why the final prompt does not carry its exact-text triggers as asked, or None."""
    triggers = placed(brief_triggers(brief))
    if not triggers:
        return None
    first = prompt
    texts = [prompt]
    if canonical_target(brief["settings"]["target"]) == "Ideogram4":
        try:
            caption = json.loads(prompt)
        except ValueError:
            return "The prompt is not an Ideogram caption."
        first, texts = caption.get("high_level_description", ""), list(_strings(caption))
    for trigger in triggers:
        if not any(trigger_text(trigger) in text for text in texts):
            return f'The prompt must contain the exact text "{trigger_text(trigger)}".'
    pinned = ", ".join(trigger_text(trigger) for trigger in triggers if trigger["start"])
    if pinned and not first.lstrip().startswith(pinned):
        return f'The prompt must begin with "{pinned}".'
    return None


_UNIT = r"(?!\s*(?:m|cm|mm|km|ft|in|meters?|metres?|feet|foot|inch(?:es)?|yards?|steps?|%)\b)"


def minor_problem(prompt, brief):
    """A prompt of an adult set, or one that shows adult content itself, that makes someone a child or teen
    (safety.minor_reference) or puts the act in a place made for children that the request never named
    (safety.child_place). The request is refused before any writing when it asks for one
    (understanding.validate_content); this reads what the writer wrote. One retry; still there after it, the image
    fails and the prompt is never shown."""
    adult = brief["path"] == "nsfw_character" or adult_text(prompt) or explicit_text(prompt)
    if adult and (word := minor_reference(prompt)):
        return (f'The prompt makes someone younger than 18 ("{word}"). Every person in this image is an adult: use no '
                "age under 18 and no word that makes anyone a child or a teen.")
    asked = " ".join([brief["input"]["request"], *(brief["input"].get("rules") or ())])
    if adult and (place := child_place(prompt)) and not child_place(asked):
        return (f'The prompt is set in or near a place for children ("{place}"). Set it somewhere only adults would be.')
    return None


def label_problem(prompt, brief):
    """A numbered character label ("man 1", "woman_2") or the ordinal the writer saw for it ("the first man") left in
    the prompt, which should describe people by their look instead."""
    for person in brief["characters"]:
        found = re.fullmatch(r"(.+?)\s+(\d+)", person["label"].strip())
        if not found:
            continue  # a name or a single unnumbered label reads naturally in prose
        stem, number = found.groups()
        words = r"\W*".join(map(re.escape, stem.split()))
        if re.search(r"\b" + words + r"[\s_-]*" + number + r"\b" + _UNIT, prompt, re.IGNORECASE):
            return (f'The prompt calls a person "{person["label"]}". Describe each person by appearance and role '
                    "and never use these labels.")
        if 0 < int(number) <= len(ORDINALS) and (match := re.search(
                r"\b" + ORDINALS[int(number) - 1] + r"\s+" + words + r"\b", prompt, re.IGNORECASE)):
            return (f'The prompt calls a person "{match[0]}". Name each person by one short anchor from their own '
                    "look instead, and never by their order.")
    return None


def anchored_names(prompt, brief, scene):
    """The prompt with every numbered label ("person 1") or its ordinal ("the first person") still left in it after the
    retry replaced by that person's look anchor in this scene (anchors), the name the rest of the prompt already uses.
    A person without an anchor keeps what the writer wrote; an anchor that starts a sentence starts with a capital."""
    found = anchors(scene, brief) if (scene or {}).get("subjects") else {}
    for person in brief["characters"]:
        numbered = re.fullmatch(r"(.+?)\s+(\d+)", person["label"].strip())
        if person["label"] not in found or not numbered:
            continue
        stem, number = numbered.groups()
        words = r"\W*".join(map(re.escape, stem.split()))
        ordinal = ORDINALS[int(number) - 1] + r"\s+" + words if 0 < int(number) <= len(ORDINALS) else None
        pattern = r"\b(?:the\s+|a\s+)?(?:" + words + r"[\s_-]*" + number + r"\b" + _UNIT + (
            r"|" + ordinal + r"\b" if ordinal else "") + r")"
        def named(match, anchor=found[person["label"]]):
            before = match.string[:match.start()].rstrip()
            return anchor[:1].upper() + anchor[1:] if not before or before[-1] in ".!?" else anchor
        prompt = re.sub(pattern, named, prompt, flags=re.IGNORECASE)
    return prompt


def scene_slot(scene, position):
    """The image a scene belongs to: its "slot" (write_scenes sets it), else its 1-based position."""
    slot = scene.get("slot")
    return slot if type(slot) is int and slot > 0 else position


def image_seed(seed, slot):
    """The sampling seed of one image's final prompt, from the run's seed and the image's slot; None (the engine
    chooses) when the run has no seed."""
    return (seed + slot * IMAGE_SEED_STRIDE) % 2**32 if type(seed) is int and seed >= 0 else None


def _begins(prompt):
    """How a prompt begins: its first two sentences, which say what happens."""
    return " ".join(re.split(r"(?<=[.!?])\s+", prompt.strip())[:2])


def written_problem(prompt, brief):
    """A direct prompt that leaves out an exact text the writer was given to work into it (scenes/direct.written_texts):
    code would have to put it at the end, outside every sentence."""
    if missing := [text for text, _ in written_texts(brief).values() if not _holds(prompt, text)]:
        return "The prompt must hold these exact words, each in the sentence it belongs to: " + "; ".join(
            f'"{text}"' for text in missing) + "."
    return None


def act_problem(prompt, brief, scene):
    """A direct prompt of an explicit request or entry whose first two sentences say nothing explicit
    (safety.explicit_text): the act was softened or told only after everyone's looks."""
    asked = " ".join([brief["input"]["request"], *brief["input"].get("rules", ()), str(scene.get("entry") or "")])
    if brief["path"] == "nsfw_character" and explicit_text(asked) and not explicit_text(_begins(prompt)):
        # Pointed at the request alone, a retry pasted the request's words in front of the entry's position; the words
        # come from the first that says the act: the image's entry, the request, then the rules.
        sources = (("the image's entry", str(scene.get("entry") or "")), ("the request", brief["input"]["request"]),
                   ("the rules", " ".join(brief["input"].get("rules", ()))))
        # Quoted: an image with a usable act line no longer shows the writer its entry (direct_instruction).
        name, text = next(((name, text) for name, text in sources if explicit_text(text)), sources[1])
        return (f"The first two sentences do not say the act. Say it plainly in the first sentence, once, never in "
                f"softer words: take only the words for the act from {name} (\"{text}\"), write each person's \"call\" "
                "where it has a letter, and leave out where people are placed; where an act line opens the prompt, "
                "correct it.")
    return None


# A fixed detail counts as shown when the prompt says at least this share of its words, in any form: a writer says
# "soaked red scarf" for "red scarf is dripping wet".
DETAIL_SHARE = .5


def fixed_details(brief, scene):
    """What the user fixed for an image, each in their own words: the parts of the brief's musts, of what it keeps fixed
    and of the image's own rules. Words that only name the people are left out, and so is a part the user did not write."""
    wrote = {word_stem(word) for word in content_words(" ".join([brief["input"]["request"], *brief["input"].get("rules", ())]))}
    people = {word_stem(word) for person in brief["characters"] for word in content_words(person["label"])}
    details = {}
    texts = (*brief["must"], brief["fixed"], *(scene.get("direct", {}).get("rules") or ()))
    for text in (part for whole in texts for part in re.split(r"[.;,]|\band\b", whole)):
        words = {word_stem(word) for word in content_words(text)} - people
        if words and words <= wrote:
            details.setdefault(frozenset(words), " ".join(text.split()))
    return details


def detail_problem(prompt, brief, scene):
    """A direct prompt that leaves out something the user fixed for every image (fixed_details): a detail said in one
    prompt and not in the next is the one thing a set must not vary."""
    said = {word_stem(word) for word in content_words(prompt)}
    missing = [text for words, text in fixed_details(brief, scene).items() if len(words & said) < DETAIL_SHARE * len(words)]
    quoted = "; ".join(f'"{text}"' for text in missing)
    return (f"The prompt leaves out what holds in every image: {quoted}. Say it plainly, on the person or thing it belongs "
            "to, and choose the posture and camera so it can be seen.") if missing else None


def letter_problem(prompt, scene):
    """A direct prompt that kept an entry's letter A as the word "a" ("a side view of a lifted off the floor by ..."),
    so the one it stands for is gone from the sentence: the entry's words after the letter, with that "a" before them."""
    for after in re.findall(r"\bA (?!group\b)([a-z]+ [a-z]+)", str(scene.get("entry") or "")):
        if re.search(rf"\b[Aa] {after}\b", prompt):
            return f'"a {after}" names nobody: the entry\'s letter A is a person. Write that person\'s "call" in its place.'
    return None


def order_problem(prompt, brief):
    """A direct prompt that tells people apart by their order ("the second man"), which an image model cannot place."""
    nouns = "|".join(sorted({re.escape(re.sub(r"\s+\d+$", "", person["label"]).split()[-1]) for person in brief["characters"]}
                            | {"man", "woman", "person"}))
    if len(brief["characters"]) > 1 and (found := re.search(
            r"\bthe (?:" + "|".join(ORDINALS[:5]) + r") (?:" + nouns + r")\b", prompt, re.IGNORECASE)):
        return f'The prompt writes "{found[0]}". Write that person\'s "call" every time instead, never their order.'
    return None


def named_problem(prompt, brief):
    """A direct prompt that does not name a person with a character trigger by the words their trigger stands in
    (scenes/direct.named_triggers), nor by their label where code can put the trigger: it would end up away from them."""
    said = prompt.casefold()
    for label, name in named_triggers(brief).values():
        if name.casefold() not in said and not (name.endswith(label) and _mention(prompt, [label]) >= 0):
            return f'The prompt must call {ids(brief)[label]} exactly "{name}".'
    return None


def write_direct_prompts(config, request, brief, scenes, *, checkpoint=lambda: None, progress=print,
                         on_prompt=lambda item: None):
    """One prompt per scene of a direct set (scenes/direct.py), each written in one call, with one retry when it breaks
    a rule; items as write_prompts returns them."""
    effective, profile = resolve_director_config(config, request)
    family = effective_model_family(request, profile, effective)
    target = canonical_target(brief["settings"]["target"])
    noted = {number for number, trigger in enumerate(brief_triggers(brief), 1) if owner(brief, number) in
             notes_on_people(brief) and trigger["kind"] == "character"}
    rules = (_known_rule(brief), _trigger_rule(brief, frozenset([*named_triggers(brief), *written_texts(brief), *noted]),
                                               ids(brief)))
    results, earlier = [], []
    with create_backend(effective).generation_session() as session:
        for position, scene in enumerate(scenes, 1):
            number = scene_slot(scene, position)
            progress(f"Writing final prompt {position} of {len(scenes)} (image {number})...")
            recovery = GenerationRecovery("dataset_v2:direct", [number], progress=progress)
            problem = stopped = kept = None  # kept: (who takes which letter, prompt) of the best answer that can be used
            letters = asked_letters(brief, scene)
            for attempt in (1, 2):
                checkpoint()
                asked = direct_instruction(brief, scene, family, rules, earlier, problem,
                                           image_seed(brief["input"].get("seed"), number))
                try:
                    people, prompt = direct_answer(recovery.generate(session, asked, checkpoint), letters, ids(brief))
                    prompt = normalize_workflow_output(prompt, target, mode="Enhance")
                except RunawayRecoveryError as error:
                    stopped = error
                    break
                except (WorkflowFormatError, ValueError) as error:  # json.JSONDecodeError is a ValueError
                    problem = f"Return the one JSON object asked for ({error})."
                    continue
                # Judged as the finished prompt, with its triggers in place. As in write_prompts, only a wrong fact, a
                # missing trigger or someone under 18 fails an image; a broken rule of writing is asked again once.
                placed = place_triggers(prompt, brief)
                meaning = meaning_problem(placed, brief)
                failed = (minor_problem(placed, brief) or trigger_problem(placed, brief)
                          or (meaning[0] if meaning and meaning[1] else None))
                problem = (failed or label_problem(prompt, brief) or named_problem(prompt, brief)
                           or act_problem(prompt, brief, scene) or letter_problem(prompt, scene)
                           or detail_problem(prompt, brief, scene) or written_problem(prompt, brief)
                           or order_problem(prompt, brief) or (meaning[0] if meaning else None))
                # A usable first answer stays when the second one still breaks a rule: it may have lost what the first had.
                if not problem or (kept is None and not failed):
                    kept = (people, placed)
                if not problem:
                    break
                progress(f"Image {number} is asked again: {problem}" if attempt == 1 else
                         f"Image {number} {'is kept' if kept else 'failed'}: {problem}")
            people, prompt = kept or ({}, "")
            problem = None if kept else str(stopped) if stopped else problem
            recovery.finish("failed" if problem else "succeeded")
            results.append({"slot": number, "index": number, "prompt": "" if problem else prompt,
                            "trigger_ok": problem is None, **({"letters": people} if people else {})})
            if problem:
                results[-1].update(error=problem, stage="dataset_v2:direct", attempts=recovery.attempts,
                                   **({"reason": stopped.reason} if stopped else {}))
            else:
                earlier.append(_begins(prompt))
            on_prompt(results[-1])
    return results


def write_prompts(config, request, brief, scenes, *, checkpoint=lambda: None, progress=print, on_prompt=lambda item: None):
    """One final prompt per scene, in scene order; on_prompt gets each one as it is written.
    Each item is keyed by the scene's slot ("slot", and "index" with the same value), never by its
    position in the list, so a failed earlier image never renumbers a later one."""
    if scenes and all("direct" in scene for scene in scenes):
        return write_direct_prompts(config, request, brief, scenes, checkpoint=checkpoint, progress=progress,
                                    on_prompt=on_prompt)
    service = GoatedPrompterService(config, checkpoint=checkpoint)
    effective, profile = resolve_director_config(config, request)
    family = effective_model_family(request, profile, effective)
    known = frozenset(person["label"] for person in brief["characters"] if person.get("known") is True)
    # The raw request and "fixed" are sentences the scene already carries: shown again, the model pastes them into the
    # prompt as content. The people, rules and must/avoid stay, since a drifted scene could lose them.
    # A style trigger carries the style: the Style setting would only fight it.
    style, capture = run_style(brief)
    describe_style = not any(trigger["kind"] == "style" and trigger["expand"] == "off"
                             for trigger in brief_triggers(brief))
    # One set of library templates for the whole run, so every prompt of the dataset has the same structure.
    templates = pick_references(brief["settings"]["target"], brief["input"]["request"],
                                rng=random.Random(brief["input"].get("seed")))
    results = []
    for position, scene in enumerate(scenes, 1):
        number = scene_slot(scene, position)
        progress(f"Writing final prompt {position} of {len(scenes)} (image {number})...")
        idea = name_people(scene_text(scene, known), brief, scene)
        if capture != "Auto":  # a live run's final writer left "black-and-white" out of 5 of 12 prompts given only as a rule
            idea += f"\ncapture: {capture}"
        named = _requirements(brief, scene)
        problem = None
        recovery = GenerationRecovery("dataset_v2:builder", [number], progress=progress)
        for _ in (1, 2):
            adult = ADULT_RULE if brief["path"] == "nsfw_character" else ""
            rules = "\n\n".join(part for part in (SCENE_RULES, _known_rule(brief), adult, named,
                                                  shape_rule(brief_aspect(brief), SHAPE_RULE), _trigger_rule(brief), f"CORRECTION: {problem}" if problem else "")
                                if part)
            builder_request = replace(request, idea=idea, mode="Enhance", planning_mode="Direct",
                                      target_model=brief["settings"]["target"], prompt_length=brief["settings"]["length"],
                                      creativity=brief["settings"]["creativity"], style=style, capture=capture, describe_style=describe_style,
                                      director_preset=request.director_preset, custom_instructions=rules,
                                      compile_rules=False, library_references=templates, decided_scene=True)
            try:
                prompt = service.generate_text_only(builder_request, seed=image_seed(brief["input"].get("seed"), number),
                                                    recovery=recovery).prompt
            except RunawayRecoveryError as error:
                recovery.finish("failed")
                results.append({"slot": number, "index": number, "prompt": "", "trigger_ok": False, "error": str(error),
                                "stage": error.stage, "attempts": error.attempts, "reason": error.reason})
                on_prompt(results[-1])
                break
            except PromptValidationError as error:
                recovery.finish("failed")
                results.append({"slot": number, "index": number, "prompt": "", "trigger_ok": False, "error": str(error),
                                "stage": "dataset_v2:builder", "attempts": error.attempts})
                on_prompt(results[-1])
                break
            meaning = meaning_problem(prompt, brief)
            problem = (minor_problem(prompt, brief) or label_problem(prompt, brief)
                       or (meaning[0] if meaning else None))
            if not problem:
                break
        if results and results[-1]["slot"] == number:
            continue
        # A label or copied wording left after the retry is not worth failing the image; a lost number is a wrong fact.
        # A numbered label or its ordinal still left becomes the person's own anchor (a live tango prompt kept "behind
        # the first person" after its retry).
        prompt = anchored_names(plain_names(prompt, brief, scene), brief, scene)
        if canonical_target(brief["settings"]["target"]) == "Anima":
            prompt = anima_tag_line(prompt, brief, scene, family)
        prompt = place_triggers(prompt, brief)
        problem = (minor_problem(prompt, brief) or trigger_problem(prompt, brief)
                   or (meaning[0] if meaning and meaning[1] else None))
        recovery.finish("succeeded" if not problem else "failed")
        results.append({"slot": number, "index": number, "prompt": "" if problem else prompt, "trigger_ok": problem is None})
        if problem:
            results[-1].update(error=problem, stage="dataset_v2:builder", attempts=recovery.attempts)
        on_prompt(results[-1])
    return results
