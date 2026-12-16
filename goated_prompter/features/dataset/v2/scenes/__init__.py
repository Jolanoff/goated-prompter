"""Section 2 — Scenes: the scene writer turns the confirmed brief into one scene per image, in batches of BATCH. A set
of a target in direct.DIRECT_TARGETS has no scene writer: code turns what each image was dealt into its scene (direct.py)
and no staging is planned.

Its prompt holds the user request, the approved requirements (rules, Understanding, style) and, when the user picked
vocabulary packs for the run, a SELECTED VOCABULARY section: only the categories that have a selected pack, each with
its Core instruction and the entries of those packs (vocabulary/catalog.py), shuffled for every batch with a random
generator seeded by the run's seed, so each seed leads the writer to different entries first. Vocabulary is used only
when the scenes are invented (source "random"); with the user's own scene ideas (source "guided") no vocabulary is
sent. With no pack selected the prompt has no vocabulary section. The run's Director decides what each scene
emphasizes (request.director_emphasis); the final prompt writes the decided scene without it.

Actions & Poses (actions.py): when that category has a selected pack, the shared vocabulary engine keeps only the
entries made for the cast that show the action the request keeps, or every entry made for the cast when it keeps none
(action_plan, no model call). Only those reach the writer: every image is dealt one, spread over the packs' groups
(deal_actions), and every scene names the entry it is built on ("entry", copied word for word); the writer keeps the
dealt entry unless it cannot fit the cast. Code checks that the entry is one of
the fitting entries and asks again otherwise (the last round keeps the image). The writer is told how many images may
share an entry (ENTRY_CAP: two, or more when fewer entries fit than images are requested) and how many already do; an
entry used more often is kept, never asked again. When no entry fits, the writer gets no Actions & Poses vocabulary
and builds a logical pose for the request.

Places (places.py): unless the request keeps the place without words for it, every image is dealt one place from the
selected Spaces packs or, after them, the always-on built-in places; the scene is built there (PLACE_RULE) and a scene
built elsewhere is asked again. Each image's place is paired with its dealt pose. A request that places its subjects
relative to anchors (in front of a castle, under a table, on a bench in a park) is dealt surroundings that keep every
relation, never the inside of an anchor they are outside of, and every image carries the whole arrangement in the
request's words for the writer to keep (ARRANGEMENT_RULE).

Objects & Props (props.py): the things the request keeps (Understanding's kept objects, never any other word of the
request) are needed in every image, in the vocabulary's words ("needed"); otherwise a selected pack is the user's
instruction to use it: every image needs one object of all the selected packs, dealt across the set, placed or used
without changing the act (PLACED_RULE). Without a selected Objects & Props pack, the built-in packs only give the
things the request names (its kept objects and its acts) as needed in every image. Clothing (clothing.py): with a
selected Clothing pack, every person who can be dressed wears the garments the request gives them, else one entry of
the selected packs per image, outside adult sets; the writer completes the rest of the clothing. A selected
Expressions pack gives every human their own expression per image the same way, and a selected Lighting pack gives
every image one lighting setup, unless the request says its own; selected Mood & Tone and Effects & Atmosphere packs
give every image one tone (unless the request gives its own) and one visible effect.

Cameras (camera.py): every image is dealt one whole camera (shot, angle and view) that suits its dealt pose, the image
shape and what the request asks to show, keeping the request's own camera words; a known character's frame is the
dealt shot's. The user's own Camera & Composition packs stay suggestions instead.

Staging (staging.py): with two or more people and no Actions & Poses entry, one short model call plans VARIANTS
moments of the request's act, each with its bodies (each person's support, side and depth in the frame, facing and
hands); code keeps the complete ones with a moment of their own in which nobody shares a place and deals one per image,
mirrored when one comes round again (STAGING_RULE: the actions say the act at that moment). It is planned after the cameras, so the writer fits each staging to its image's camera.

Every category's vocabulary is planned by one engine (policies.py plan_vocabulary): a VocabularyPolicy per category
says when it takes part, when its built-in packs are used, what the scene needs without vocabulary and what its own
functions filter and deal; the engine runs them in a fixed order, so every seed deals as before.

Optional pack features: entries that need more people than the cast (a pack's "people") are removed before anything
else (fit_cast), and so are entries with a slot ("holding [Kitchen-and-Dining]") that names a pack or category the run
did not select (only_fillable). A slot that is kept stays as written: the writer sees the pack it names among the
selected vocabulary and takes a fitting entry from it (a live run merged them correctly; filling slots in code gave
more retries). Packs without them are used exactly as before.

A scene has subjects (per character: skin, build, hair, detail, expression; a known character, which the
image model draws from its name or trigger, has only expression), position (per character, with their place in the
frame and every body part named with its owner), actions, space, camera and extras. Every fact is written once: the
actions own the act, each position places one person around it (pose, facing, weight, hands) without repeating it,
the camera owns what is visible, and extras hold only visible details, the clothing and the light source among them.
An Actions & Poses entry is the image's act and arrangement, used as written: the writer maps its people to the
character labels (and their gender) and adapts only what conflicts with the request, the cast or the kept place.

Code checks the shape of each answer (every section filled, exactly the character labels, no phrase from the avoid
list), that the actions name every person (unnamed_people), so no entry is copied with its placeholder people, and
that a known character is framed at least head to hips with the face visible (framing_problems). Only a scene that
would ruin the image is asked again: a repeated place, camera, look, entry or dealt frame never is (a live run asked
seven of ten images again for the place and camera the request kept), since variety is the prompt's and the
vocabulary's job. The scene says each fact once (the act in the actions only), so code no longer reads or edits body
parts in it. The last round keeps what it gets rather than lose the image; images still missing are asked again, up to
ROUNDS times per batch.
Later batches see what earlier images used as lists (already_used), not as scenes to imitate.

Slot identity: image N is slot N from start to finish; a failed slot never shifts its siblings. result["slots"] has
one record per requested image: {"slot", "status": "written" | "failed", "input", "concept" (None: there is no
separate planning step), "stage": None or "scene", "reasons", "tries"}. on_slot("description", slot, scene) is called
as each scene is finished.
"""

from contextlib import closing, nullcontext
import random

from .....backends.factory import create_backend
from .....contracts import effective_model_family
from .....director_profiles import resolve_director_config
from ....vocabulary.catalog import catalog_for, selected_vocabulary, record as selection_record, validate_selection, vocabulary_prompt
from ....vocabulary.embeddings import embeddings_for
from ..understanding import validate_brief

from .checks import _summary, avoid_patterns, retire_fields, scene_errors
from .actions import left_out, with_scene_packs
from .direct import act_lines, direct_applies, direct_scenes, unused_packs
from .entries import _shuffled, cast_size, fit_cast, requested_entries
from .policies import plan_vocabulary
from .request import _system, compose_instruction, compose_message, known_labels, slot_inputs, subject_fields, trigger_notes, varied_labels
from .settings import (ACTIONS_CATEGORY, BATCH, EARLIER, KNOWN_SUBJECT_FIELDS, ROUNDS, SECTIONS, SUBJECT_FIELDS,
                       VOCABULARY_SAMPLE)
from .slots import only_fillable
from .staging import staging_applies, staging_plan
from .texts import COMPOSE_SYSTEM, ENTRY_RULE, GUIDED_RULE, NO_PEOPLE_RULE, NSFW_RULE, SFW_RULE, VOCABULARY_RULES
from .writer import _compose


def write_scenes(config, request, brief, *, checkpoint=lambda: None, progress=print, on_slot=lambda *_: None,
                 vocabulary=None, catalog=None):
    """One composed scene per image.

    vocabulary: the run's selection {"packs": [pack ids]} (None: no packs).
    catalog: the vocabulary catalog (default: read from disk now, packs only when the run selects any; a pack that
    disappeared since Confirm fails the run before any inference)."""
    brief = validate_brief(brief)
    total = brief["input"]["amount"]
    if type(total) is not int or total < 1:
        raise ValueError("The brief has no image amount.")
    inputs = slot_inputs(brief)
    guided = brief["input"].get("source_mode") == "guided"
    vocabulary = None if guided else vocabulary  # the user's own scene ideas use no vocabulary
    catalog = catalog if catalog is not None else catalog_for(vocabulary)
    selection = validate_selection(catalog, vocabulary)
    selection = with_scene_packs(brief, catalog, selection) if direct_applies(brief, guided) else selection
    groups = only_fillable(fit_cast(selected_vocabulary(catalog, selection), cast_size(brief)))
    seed = brief["input"].get("seed")
    rng = random.Random(seed) if isinstance(seed, int) else random.Random()
    effective, profile = resolve_director_config(config, request)
    brief = {**brief, "_family": effective_model_family(request, profile, effective), "_avoid": avoid_patterns(brief),
             "_known": frozenset(known_labels(brief))}
    scenes, failed = {}, {}
    # Vocabulary search by meaning: a small separate embedding model, started only when a search needs it.
    embeddings = None if guided else embeddings_for(effective, progress)
    with closing(embeddings) if embeddings else nullcontext(), create_backend(effective).generation_session() as session:
        # Every image's vocabulary, category by category (policies.py: no model call).
        offered, direct = groups, direct_applies(brief, guided)
        plan, groups, _ = plan_vocabulary(brief, catalog, selection, groups, embeddings, rng, guided)
        note = unused_packs(any(pack["category"] == ACTIONS_CATEGORY for pack in selection_record(catalog, selection)["packs"]),
                            offered, plan, cast_size(brief)) or left_out(
                                catalog, selection["packs"], plan.get("dealt"), cast_size(brief))
        if note:
            progress(note)
        # A direct set's scenes are what was dealt (direct.py). Otherwise two or more people with no Actions & Poses
        # entry get their arrangements planned in one short call (staging.py).
        if direct:
            scenes = direct_scenes(brief, plan, groups, total, catalog)
            scenes = {scene["slot"]: scene for scene in act_lines(session, brief, list(scenes.values()), brief["_family"],
                                                                  checkpoint=checkpoint, progress=progress)}
            for number, scene in scenes.items():
                on_slot("description", number, scene)
        elif staging_applies(brief, plan, guided):
            plan["staging"] = staging_plan(session, brief, total, rng, checkpoint=checkpoint, progress=progress)
        for start in range(0, 0 if direct else total, BATCH):
            numbers = list(range(start + 1, min(total, start + BATCH) + 1))
            earlier = [_summary(scenes[number]) for number in sorted(scenes)][-EARLIER:]
            plan["vocabulary"] = vocabulary_prompt(_shuffled(groups, rng, VOCABULARY_SAMPLE))
            written, missing = _compose(session, brief, numbers, plan, inputs, earlier, checkpoint, progress, on_slot)
            scenes.update(written)
            failed.update(missing)
    missing = [{"slot": number, "stage": "scene", "input": inputs[number], **failed[number]} for number in sorted(failed)]
    records = [{"slot": number, "status": "failed" if number in failed else "written", "input": inputs[number],
                "concept": None, "stage": "scene" if number in failed else None,
                "reasons": list(failed[number]["reasons"]) if number in failed else [],
                "tries": failed[number]["tries"] if number in failed else 1}
               for number in range(1, total + 1)]
    return {"complete": not failed, "requested": total, "written": len(scenes), "missing": missing,
            "slots": records, "scenes": [scenes[number] for number in sorted(scenes)],
            "vocabulary": {"selection": selection_record(catalog, selection)}, "dealt": dealt_entries(plan, total),
            **({"notes": [note]} if note else {})}


def _entry_text(value):
    if isinstance(value, dict):
        return "; ".join(f"{key}: {_entry_text(item)}" for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return ", ".join(_entry_text(item) for item in value)
    return " ".join(str(value).split())


def dealt_entries(plan, total):
    """{slot: {category: entry}}: the vocabulary each image was dealt, word for word, kept beside the scenes so a
    finished image can be traced to the entries it was built from. Nothing that writes scenes or prompts reads it."""
    dealt = {}
    for number in range(1, total + 1):
        row = {}
        for name, label in (("dealt", ACTIONS_CATEGORY), ("places", "Place"), ("cameras", "Camera")):
            if (value := (plan.get(name) or {}).get(number)):
                row[label] = _entry_text(value)
        for person, look in ((plan.get("looks") or {}).get(number) or {}).items():
            row[f"Look · {person}"] = _entry_text(look)
        if (staging := (plan.get("staging") or {}).get(number)):
            row["Staging · moment"] = _entry_text(staging["moment"])
            for person, text in staging["people"].items():
                row[f"Staging · {person}"] = _entry_text(text)
        for name in ("needed", "hands"):
            for category, entries in ((plan.get(name) or {}).get(number) or {}).items():
                if entries and category not in row:
                    row[category] = _entry_text(entries)
        if row:
            dealt[number] = row
    return dealt
