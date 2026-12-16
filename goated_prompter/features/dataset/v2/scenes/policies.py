"""Vocabulary policies: what each vocabulary category does in a Dataset run (POLICIES), and the one engine that plans
the vocabulary of every image before the scene writer runs (plan_vocabulary).

A policy says when its category takes part in a run at all (applies_when), whether its built-in always-on packs are
used for this request (always_available, auto_when), whether the scene needs that part even without vocabulary
(required_when), which Understanding parts it follows (understanding_fields), whether the user's selected packs of it
are dealt by the category itself or suggested (selected_packs), how its entries are assigned and what the scene gets
when nothing is dealt (fallback): "writer" (the writer writes that part from the request, as before vocabulary) or
"none" (the part is left out).

The engine owns the common steps, so no category repeats them: eligibility, the request's locked parts, the selected
packs before the built-in ones, retrieval (retrieval.groups_of), the selected packs no category deals itself (dealt to
every image as suggestions, entries.deal_hands, with the things the request names "needed" in every image) and the
fallback. A category's own functions only do what is its own: its compatibility filters (find) and its dealing (deal).

Order: retrieval runs for every policy in registry order, then dealing: the actions first, the suggestions and the
known characters' frames, then every other policy in registry order. Every random call happens where it always has,
so a seed gives the same images. No model call.
"""

from collections import Counter
from dataclasses import dataclass
from typing import Callable

from ....vocabulary.catalog import always_on
from ....vocabulary.retrieval import fit_scores, groups_of, telling_words
from ..rules import per_image
from ....vocabulary.selection import deal_shares, deal_spread, pair
from ..consistency import kept_words, levels, locked_categories
from .actions import (act_plans, action_plan, deal_actions, deal_assignments, entry_names, pack_cover, position_act, rule_pools, scene_poses,
                      suited_to_place,
                      with_roles)
from .camera import CAMERA, camera_frames, deal_cameras
from .direct import direct_applies
from ..understanding import is_human
from .clothing import CLOTHING, dressed, for_sex
from .entries import (_entry_key, _only, deal_by_pools, deal_frames, deal_hands, deal_named, deal_per_person,
                       entry_cap, kept_things, named_things, offered, requested_words, required_frame, ruled_pools,
                       said_of, without_never)
from .looks import SUBJECTS, deal_looks, look_words, requested_details
from .places import SPACES, arrangement, deal_by_act, place_plan, safe_places
from .props import OBJECTS
from .request import deals_frames
from .settings import ACTIONS_CATEGORY, EFFECTS, EXPRESSIONS, LIGHTING, MOOD


@dataclass(frozen=True)
class VocabularyPolicy:
    category: str
    always_available: bool = False  # its built-in always-on packs take part without being selected
    applies_when: Callable[[dict], bool] = lambda run: True  # the category takes part in this run at all
    auto_when: Callable[[dict], bool] = lambda run: True  # its built-in packs are used for this request
    required_when: Callable[[dict], bool] = lambda run: False  # the scene needs this part, vocabulary or not
    understanding_fields: tuple[str, ...] = ()  # the Understanding parts (kept words, consistency) it follows
    selected_packs: str = "suggested"  # the user's packs of it: "dealt" by the category itself, or "suggested"
    assignment: str = "per_image"  # "per_image", "per_subject" or "per_interaction"
    fallback: str = "none"  # what the scene gets when nothing is dealt: "writer" or "none"
    needed_words: Callable[[dict], frozenset] | None = None  # the request's words that name entries needed everywhere
    find: Callable[[dict, list], list] | None = None  # its compatibility filters: (run, retrieved groups) -> found
    deal: Callable[[dict, list], bool] | None = None  # its seeded dealing into run["plan"]: (run, found) -> dealt any


def locked(category, run):
    """Whether the request locks a part the category's policy follows (one version of it in every image)."""
    return any(run["levels"].get(part) == "locked" for part in POLICY[category].understanding_fields)


def _entries_text(assigned):
    """{slot: the entries of an image's acts as one text} for what reads the dealt pose as words (pairing a place,
    suiting an object); images without any entry are left out."""
    return {number: text for number, items in assigned.items()
            if (text := "; ".join(item["entry"] for item in items if item["entry"]))}


def _settle_acts(run):
    """The composed acts are final: the writer is offered only the entries its images were dealt (one dropped for the
    place would otherwise still be listed and used)."""
    run["plan"]["composed"] = run["assigned"]
    run["groups"] = _only(run["groups"], ACTIONS_CATEGORY, [item["entry"] for items in run["assigned"].values()
                                                           for item in items if item["entry"]])


# Actions & Poses (actions.py): the selected packs' entries made for the cast that show the act, one plan per act for
# separate acts (act_plans), each act kept with its own people and roles; with none, the writer builds the act. A set
# written directly whose request says its packs' words may be dealt from the whole packs (pack_cover), and its act's own
# words count when Understanding kept none for the action.
def _nevers(run):
    """What the rules box's never lines rule out, the same for every image (rules.per_image)."""
    return sorted({text for own in run["plan"].get("rules", {}).values() for text in own["never"]})


def _find_actions(run, rows):
    found = offered(rows, ACTIONS_CATEGORY, run["groups"])
    if run["direct"]:  # what the rules box rules out is never dealt; its rules search all that is left (rules.py)
        run["eligible"] = found = without_never(found, _nevers(run), acts=True)
    direct = run["direct"]
    covered = pack_cover(run["catalog"], run["selection"]["packs"], run["brief"]["input"]["request"]) if direct else None
    position = position_act(run["brief"], found, covered)  # one act split in two: what they do and how
    scene = scene_poses(run["brief"], found) if direct and not position else []  # several acts at once, in one pose
    # Tagged in the request: one entry for the whole cast, whose own words say the act (direct.py).
    picked = any(group.get("picked") for group in found)
    scene = [] if picked else scene
    run["plan"]["own_act"] = picked or bool(scene)
    run["plan"]["scene"] = bool(scene)
    run["tags"] = {group["pack"] for group in found if group.get("picked")}
    if scene:  # a random option of the rules box picks among these poses: it adds to the scene, never replaces it
        run["eligible"] = scene
    run["plans"] = None if position or picked or scene else act_plans(run["brief"], found, run["embeddings"])
    brief = {**run["brief"], "acts": [position]} if position else run["brief"]
    poses = scene or action_plan(brief, found, run["embeddings"], covered, said_act=direct) if run["plans"] is None else [
        group for _, plan in run["plans"] for group in plan]
    run["groups"] = _only(run["groups"], ACTIONS_CATEGORY, [entry for group in poses for entry in group["entries"]])
    return poses


def _deal_actions(run, poses):
    entries, total = [entry for group in poses for entry in group["entries"]], run["total"]
    held = locked(ACTIONS_CATEGORY, run)
    run["assigned"] = (with_roles(deal_assignments(run["plans"], total, run["rng"], held))
                       if run["plans"] and poses else None)
    ruled = run["direct"] and any(own["must"] for own in run["plan"]["rules"].values())
    run["dealt"] = (_entries_text(run["assigned"]) if run["assigned"] is not None
                    else deal_by_pools(rule_pools(poses, run["catalog"], run["selection"]["packs"], run["brief"],
                                                  run["plan"]["rules"], run["eligible"]), deal_actions, run["rng"], held)
                    if poses and ruled else deal_actions(poses, total, run["rng"], held) if poses else {})
    run["plan"].update({"entries": {_entry_key(entry): entry for entry in entries} or None,
                        # A small pack's even share may deal an entry more often than the whole pool would.
                        "cap": total if held else max([entry_cap(entries, total) or 0, *Counter(run["dealt"].values()).values()]),
                        "used": {},
                        "dealt": {} if run["assigned"] is not None else run["dealt"]})
    if run["assigned"] is not None:
        _settle_acts(run)
    return bool(run["dealt"])


# Spaces (places.py): every image's place, from the places the request names, else the compatible ones; each paired
# with its image's dealt pose. Spaces dealt as places are never offered as suggestions or a list to pick from.
def _find_places(run, rows):
    places, run["setting"] = place_plan(run["brief"], rows, run["embeddings"]) if rows else ([], "")
    run["spaces"] = rows
    if places:
        run["groups"] = [group for group in run["groups"] if group["category"] != SPACES]
    return places


def _deal_places(run, places):
    plan, held = run["plan"], locked(SPACES, run)
    # An image whose own rules name a place is dealt one of it, searched among every place the set may be dealt, and a
    # never line's place is none of them (rules.py); such a set keeps each place where it is.
    if run["direct"]:
        places = without_never(places, _nevers(run))
    ruled = (ruled_pools(places, plan.get("rules"), without_never(safe_places(run["brief"], run["spaces"]), _nevers(run)))
             if run["direct"] and not held else None)
    if not places and not ruled:
        return False
    chosen = any(group.get("picked") for group in places)  # the request tags its places too: every one of them is used
    # An entry may not name its act ("crouching beneath a low opening"): where the prompt says the entry's own, its group does.
    names = entry_names(run["catalog"]) if plan.get("own_act") else {}
    said = lambda pose: f"{names[pose]}: {pose}" if pose in names else pose
    if len(run.get("tags") or ()) > 1 and run["dealt"] and not (held or ruled or chosen):
        plan["places"] = deal_by_act(places, {number: said(entry) for number, entry in run["dealt"].items()},
                                     run["rng"], run["embeddings"])
    else:
        plan["places"] = (deal_by_pools(ruled, deal_shares, run["rng"]) if ruled
                          else deal_shares(places, run["total"], run["rng"], locked=held))
        if run["dealt"] and not held and not ruled:  # each dealt pose gets the dealt place that suits it best
            plan["places"] = pair(plan["places"], run["dealt"],
                                  lambda pose, entries: fit_scores(said(pose), entries, run["embeddings"]))
    if run["assigned"] is not None:  # an entry its image's place does not suit is dropped there, never its act
        run["assigned"] = suited_to_place(run["assigned"], plan["places"],
                                          [entry for group in places for entry in group["entries"]], run["embeddings"])
        run["dealt"] = _entries_text(run["assigned"])
        _settle_acts(run)
    plan["setting"], plan["place_words"] = run["setting"], telling_words(run["spaces"])
    return True


# Objects & Props (props.py): the things the request keeps are needed in every image (the suggestions step); otherwise,
# a selected pack being the user's instruction to use it, one object from all the selected packs' entries in every
# image, needed, in a seeded spread without repeats until all have been dealt. Without a selected pack, the built-in
# packs give only the things the request names (its kept objects and its acts), needed in every image.
def _find_objects(run, rows):
    if locked(OBJECTS, run):
        return []
    found = rows if POLICY[OBJECTS].auto_when(run) else offered(rows, OBJECTS, run["groups"])
    # The things the request names, in its kept objects or its acts ("playing chess on a chess board"), come first.
    brief, words = run["brief"], kept_words(run["brief"])
    acts = [act["act"] for act in brief.get("acts") or ()] or [words.get("action", "")]
    place = " ".join(filter(None, (words.get("place", ""), (brief.get("places") or {}).get("setting", ""))))
    run["named"] = named_things(found, words.get("objects", ""), acts, place)
    return [] if POLICY[OBJECTS].auto_when(run) else found  # the built-in packs give only what is named


def _deal_objects(run, objects):
    plan = run["plan"]
    if run["named"] and not plan["needed"]:
        plan["needed"] = {number: {OBJECTS: entries} for number, entries in deal_named(run["named"], run["total"]).items()}
    if not objects or plan["needed"]:
        return bool(plan["needed"])
    dealt = deal_spread([{"name": OBJECTS, "entries": [entry for group in objects for entry in group["entries"]]}],
                        run["total"], run["rng"])
    for number, entry in dealt.items():
        plan["needed"].setdefault(number, {})[OBJECTS] = [entry]
    plan["placed"] = True  # the writer places or uses an object the request does not name (PLACED_RULE)
    run["groups"] = [group for group in run["groups"] if group["category"] != OBJECTS]  # dealt, not a list to pick from
    return bool(dealt)


# Subjects (looks.py): a look for every human whose looks vary, from the built-in looks; what the request says each
# person looks like holds in every image, looks or not.
def _deal_looks(run, looks):
    plan = run["plan"]
    if looks and (dealt := deal_looks(run["brief"], looks, run["total"], run["rng"], run["embeddings"])):
        plan["looks"], plan["look_words"] = dealt, look_words(looks, run["brief"], dealt)
    plan["details"] = requested_details(run["brief"], looks, run["embeddings"])
    return "looks" in plan


# Camera & Composition (camera.py): one whole camera per image for its pose, the image shape and what must show; a
# known character's frame is the dealt shot's.
def _deal_cameras(run, cameras):
    posed = ({number: [item["entry"] or item["act"] for item in items] for number, items in run["assigned"].items()}
             if run["assigned"] is not None else run["dealt"])  # every act of a composed image: one camera for all
    if not cameras or not (dealt := deal_cameras(run["brief"], cameras, run["total"], run["rng"], posed)):
        return False
    run["plan"]["cameras"] = dealt
    if run["brief"]["_known"] and (frames := camera_frames(dealt)):
        run["plan"]["frames"] = frames  # the known characters' frame is the dealt shot's
    return True


# Selected packs are the user's instruction to use them: a category dealt per person (Clothing, Expressions) or per
# image (Lighting, Mood & Tone, Effects & Atmosphere) needs its entries in every image. The selected packs are first dealt as suggestions as they always
# were (so every random call stays where it was) and then dropped from them (dealt_here).
def _per_person(category, eligible, packs_for=None, adults=True):
    """(find, deal) for a category dealt to each person: the request's own words for its part go to the person they
    belong to (entries.said_of), as the selected entries that name them whole, else the words, and that person is
    dealt nothing else; everyone else eligible gets one entry of the selected packs per image (packs_for(packs, person)
    narrows them), never the same as another person of that image, one throughout when the part is locked.
    adults=False: in an adult set the packs stay suggestions and nothing is dealt."""
    def find(run, rows):
        if not rows or run["guided"] or (not adults and run["brief"]["path"] == "nsfw_character"):
            return []
        run["dealt_here"].add(category)
        found, brief = offered(rows, category, run["groups"]), run["brief"]
        asked = said_of(brief, POLICY[category].understanding_fields[0])
        run["asked"][category] = {label: things for label, phrases in asked.items()
                                  if (things := named_things(found, "; ".join(phrases)))}
        # Each person's pool: the selected packs for them, entries the run offers only, each entry once.
        offered_entries = {entry for group in found for entry in group["entries"]}
        packs = [pack for pack in run["catalog"]["packs"]
                 if pack["category"] == category and pack["id"] in run["selection"]["packs"]]
        choose = packs_for or (lambda packs, person: packs)
        run["pools"][category] = {
            person["label"]: list(dict.fromkeys(entry for pack in choose(packs, person) for entry in pack["entries"]
                                                if entry in offered_entries))
            for person in brief["characters"] if person["label"] not in asked and eligible(person)}
        return []

    def deal(run, _):
        if category not in run["dealt_here"]:
            return False
        given = {number: {} for number in range(1, run["total"] + 1)}
        for label, things in run["asked"][category].items():
            for number, entries in deal_named(things, run["total"]).items():
                given[number][label] = entries
        dealt = deal_per_person(run["pools"][category], run["total"], run["rng"], locked(category, run))
        for number, entries in dealt.items():
            for label, entry in entries.items():
                given[number][label] = [entry]
        order = [person["label"] for person in run["brief"]["characters"]]
        for number, by_person in given.items():
            if by_person:
                run["plan"]["needed"].setdefault(number, {})[category] = [
                    f"{label}: {entry}" for label in order for entry in by_person.get(label, ())]
        return any(given.values())

    return find, deal


def _per_image(category, own_words=True):
    """(find, deal) for a category dealt one entry of its selected packs to every image, from one seeded pool of all
    their entries without repeats until all have been dealt, one throughout when its part is locked. With own_words, the request's own words
    for the part come first: nothing is dealt over them."""
    def find(run, rows):
        if not rows or run["guided"]:
            return []
        run["dealt_here"].add(category)
        part = POLICY[category].understanding_fields[0]
        said = own_words and str(kept_words(run["brief"]).get(part, "") or "").strip()
        # All the selected packs' entries are one pool (a pack without groups retrieves one group per entry, and a
        # spread over those would deal them in catalog order).
        run["scene"][category] = [] if said else list(dict.fromkeys(
            entry for group in offered(rows, category, run["groups"]) for entry in group["entries"]))
        return []

    def deal(run, _):
        if not (pool := run["scene"].get(category)):
            return False
        dealt = deal_spread([{"name": category, "entries": pool}], run["total"], run["rng"], locked(category, run))
        for number, entry in dealt.items():
            run["plan"]["needed"].setdefault(number, {})[category] = [entry]
        return bool(dealt)

    return find, deal


# Clothing (clothing.py): needed as "label: entry", from the packs for each person's sex; an adult set keeps its rule.
_find_clothing, _deal_clothing = _per_person(CLOTHING, dressed, for_sex, adults=False)
# Expressions: each person their own face; a known character's too, never a creature's.
_find_expressions, _deal_expressions = _per_person(EXPRESSIONS, is_human)
# Lighting: one lighting setup for the whole image.
_find_lighting, _deal_lighting = _per_image(LIGHTING)
# Mood & Tone: one tone per image, unless the request gives its own.
_find_mood, _deal_mood = _per_image(MOOD)
# Effects & Atmosphere: one visible effect per image; the request's mood words are no effect, so they hold none back.
_find_effects, _deal_effects = _per_image(EFFECTS, own_words=False)


def _without_own(category):
    """The built-in packs are used unless the user's own packs of the category are in the run (they stay suggestions)."""
    return lambda run: not run["guided"] and not any(group["category"] == category for group in run["groups"])


def _no_pack_of(category):
    """The built-in packs are used when the run selects no pack of the category (scene ideas use no vocabulary)."""
    return lambda run: not run["guided"] and not any(pack["category"] == category for pack in run["catalog"]["packs"]
                                                     if pack["id"] in run["selection"]["packs"])


_people = lambda run: bool(run["brief"]["characters"])
_not_guided = lambda run: not run["guided"]

ACTIONS = VocabularyPolicy(ACTIONS_CATEGORY, required_when=_people, understanding_fields=("action",),
                           selected_packs="dealt", assignment="per_interaction", fallback="writer",
                           find=_find_actions, deal=_deal_actions)
POLICIES = (
    ACTIONS,
    VocabularyPolicy(SPACES, always_available=True, applies_when=_not_guided, required_when=lambda run: True,
                     understanding_fields=("place",), selected_packs="dealt", fallback="writer",
                     find=_find_places, deal=_deal_places),
    VocabularyPolicy(OBJECTS, always_available=True, auto_when=_no_pack_of(OBJECTS),
                     required_when=lambda run: bool(kept_things(run["brief"])),
                     understanding_fields=("objects",), selected_packs="dealt", fallback="writer",
                     needed_words=lambda run: kept_things(run["brief"]), find=_find_objects, deal=_deal_objects),
    VocabularyPolicy(SUBJECTS, always_available=True, auto_when=_without_own(SUBJECTS), required_when=_people,
                     understanding_fields=("subject",), assignment="per_subject", fallback="writer", deal=_deal_looks),
    VocabularyPolicy(CAMERA, always_available=True, auto_when=_without_own(CAMERA), required_when=lambda run: True,
                     understanding_fields=("camera",), fallback="writer", deal=_deal_cameras),
    VocabularyPolicy(CLOTHING, required_when=_people, understanding_fields=("clothing",), selected_packs="dealt",
                     assignment="per_subject", fallback="writer", find=_find_clothing, deal=_deal_clothing),
    VocabularyPolicy(EXPRESSIONS, required_when=_people, understanding_fields=("expression",), selected_packs="dealt",
                     assignment="per_subject", fallback="writer", find=_find_expressions, deal=_deal_expressions),
    VocabularyPolicy(LIGHTING, required_when=lambda run: True, understanding_fields=("light",), selected_packs="dealt",
                     fallback="writer", find=_find_lighting, deal=_deal_lighting),
    VocabularyPolicy(MOOD, understanding_fields=("mood",), selected_packs="dealt", find=_find_mood, deal=_deal_mood),
    VocabularyPolicy(EFFECTS, understanding_fields=("mood",), selected_packs="dealt", find=_find_effects,
                     deal=_deal_effects),
)
POLICY = {policy.category: policy for policy in POLICIES}


def retrieve(policy, run):
    """A category's groups (retrieval.groups_of): the user's selected packs first when the category deals them itself
    (with its always-on packs); else, when it uses built-in packs for this request (always_available, auto_when), its
    built-in ones (built_in); none otherwise."""
    rows = groups_of(run["catalog"], policy.category, run["selection"]) if policy.selected_packs == "dealt" else []
    if rows or not (policy.always_available and policy.auto_when(run)):
        return rows
    return built_in(run["catalog"], policy.category)


def built_in(catalog, category):
    """The built-in groups a category uses without a selection: its always-on catalogs (places, looks, cameras), or,
    for a category with none, all its built-in packs, from which only what the request names is taken."""
    if always_on(catalog, category):
        return groups_of(catalog, category, {"packs": []})
    return groups_of(catalog, category, {"packs": [pack["id"] for pack in catalog["packs"]
                                                   if pack["category"] == category and pack.get("source") == "built-in"]})


def _suggest(run, found):
    """The selected packs no category deals itself, one suggestion per category for every image (entries.deal_hands),
    except the categories of locked parts; the entries the request names are needed in every image instead. The
    suggestions and the copy check (props) read the groups retrieval left (offered), as they always have."""
    brief, plan, held, left = run["brief"], run["plan"], locked_categories(run["brief"]), run["offered"]
    owned = {policy.category for policy in POLICIES if policy.selected_packs == "dealt" and found[policy.category]}
    named = {policy.category: policy.needed_words(run) for policy in POLICIES if policy.needed_words}
    plan["hands"] = deal_hands([group for group in left if group["category"] not in held], run["total"],
                               run["rng"], words=requested_words(brief), owned=owned, own_words=named)
    # A category its policy deals itself is dealt as above, so every random call stays where it was, then left out of
    # the suggestions, the copy check and the writer's list.
    for hand in plan["hands"].values():
        for category in run["dealt_here"]:
            hand.pop(category, None)
    plan["hands"] = {number: hand for number, hand in plan["hands"].items() if hand}
    run["groups"] = [group for group in run["groups"] if group["category"] not in run["dealt_here"]]
    plan["props"] = [entry for group in left if group["category"] not in {ACTIONS_CATEGORY, *run["dealt_here"]}
                     for pack in group["packs"] for entry in pack["entries"]]
    plan["needed"] = {number: {category: hand.pop(category) for category in named if category in hand}
                      for number, hand in plan["hands"].items() if set(named) & set(hand)}


def plan_vocabulary(brief, catalog, selection, groups, embeddings, rng, guided):
    """(plan, groups, outcome): every image's dealt vocabulary for the scene writer (plan), the selected vocabulary the
    writer is offered as a list (groups) and what each category gave: "dealt", "suggested", its fallback when the
    scene needs it, else "none"."""
    run = {"brief": brief, "catalog": catalog, "selection": selection, "groups": groups, "embeddings": embeddings,
           "rng": rng, "guided": guided, "total": brief["input"]["amount"], "levels": levels(brief),
           "plans": None, "assigned": None, "dealt": {}, "spaces": [], "setting": "", "named": [], "asked": {},
           "pools": {}, "scene": {}, "dealt_here": set(), "direct": direct_applies(brief, guided),
           # The request's spatial relations go with every image, places dealt or not (scene ideas keep their own).
           "plan": {"arrangement": [] if guided else arrangement(brief)}}
    if run["direct"]:  # each image's own rules from the rules box, read by its deal and its writer (rules.py)
        run["plan"]["rules"] = per_image(brief["input"].get("rules"), run["total"], brief["input"].get("seed") or 0)
    applies = {policy.category: policy.applies_when(run) for policy in POLICIES}
    found = {}
    for policy in POLICIES:  # retrieval and compatibility filters: no random call
        rows = retrieve(policy, run) if applies[policy.category] else []
        found[policy.category] = policy.find(run, rows) if policy.find and applies[policy.category] else rows
    run["offered"] = run["groups"]  # what retrieval leaves for the suggestions, before any act is settled
    dealt = {ACTIONS.category: ACTIONS.deal(run, found[ACTIONS.category])}
    _suggest(run, found)
    if deals_frames(brief):
        run["plan"]["frames"] = deal_frames(run["total"], run["rng"], required_frame(brief))
    for policy in POLICIES[1:]:
        if policy.deal and applies[policy.category]:
            dealt[policy.category] = policy.deal(run, found[policy.category])
    suggested = {category for hand in run["plan"]["hands"].values() for category in hand}
    outcome = {policy.category: "dealt" if dealt.get(policy.category)
               else "suggested" if policy.category in suggested
               else policy.fallback if applies[policy.category] and policy.required_when(run) else "none"
               for policy in POLICIES}
    return run["plan"], run["groups"], outcome
