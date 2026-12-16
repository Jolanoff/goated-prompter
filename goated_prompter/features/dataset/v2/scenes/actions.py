"""Actions & Poses: the act and arrangement each image is built on, from the user's selected Actions & Poses packs,
found by the shared vocabulary engine (vocabulary/retrieval.py) and dealt by its selection (vocabulary/selection.py).
No model call chooses them.

An entry is a whole interaction with its people as letters (A, B, C), kept as written: the act and the physical
arrangement go together. action_plan keeps the entries made for the cast's number of people (retrieval.for_cast: a
pair gets entries for two, a group entries for a group; an entry for fewer people only when the packs have none for
the cast), without those that say what the request rules out (retrieval.without_said). When the request keeps an
action ("dancing close", "one riding the other"), only the entries that show it stay (retrieval.match: a group's
trigger words, then the entries that say the action's own words; closeness in meaning alone never finds one); when
none does, none is dealt and the writer builds the scene from the request, which is never replaced by an unrelated
entry. When the request leaves the action open, every fitting entry may be dealt. The action's words are read without
the cast's labels (_without_people), which say who does it and never which act.

The request's act comes before the vocabulary. Understanding gives each separate act with who does it and who it is
done to or for (the brief's acts). An entry is one interaction of its people. A request with one act is planned as a
whole (action_plan). A request with several separate acts whose people do not overlap (one reads while another
paints) is planned act by act (act_plans): each act on its own people and words, by every rule below, so each image
is dealt one assignment per act (deal_assignments: the act, who does it, to whom, and its entry or none), every act
kept in order whether or not an entry fits it. Each assignment binds its entry's letters to its own people, the ones
who do the act first and then those it is done to, the same in every image (roles). A person in several acts gets no
entry for any of them, since one person's body cannot be placed by two entries: the writer builds those acts from the
request, never losing one. One exception (position_act): acts of the very same people where one names a group of the
packs and the others are the packs' own words ("having sex" and "riding") are one act and how it is done, dealt from
that group. Entries that suit opposite places (a beach and an office) cannot share one image: the one
its image's place suits less is dropped there, never its act (suited_to_place); the writer builds an act without an
entry from the request.
Who an entry can place: a group made for people (one without "kinds") holds only humans, so its entries are made for
the cast's number of humans and an act with any other character in it (a person and an animal) gets none of them; a
group with kinds also holds characters of those kinds (understanding.is_human, the brief's kinds). When an act is done
to or for another character (one guides, feeds or holds another), only the entries that give someone their own part
stay (distinct_roles): an entry in which everyone does the group's own act together (both stretching a cloth, both
walking side by side) is a shared act, whatever detail one of them adds ("A turning their head toward B").
What the act is done with: the things the request names inside its own action words (kept objects that the action
also says, "with rackets") are part of the act. An entry stays only when it, or its group's words, says each of them
in any form; an entry with other gear or none would change the act.

deal_actions divides the set over the chosen packs and spreads it over their groups (selection.deal_shares), so the images get different kinds of
interaction; a locked action is one entry for every image. Places and props are paired with the dealt entries
afterwards (places.py, props.py), so each image is one coherent scene.

A live run judged the fit with a separate model call; the request's own action words and the cast now decide it.
Words alone left whole packs unused: a request that says its act in words no entry says was dealt none of them. So where
the images are written straight from what they are dealt (direct.py), a pack's own words choose it (pack_tags.py
with_pack_words) and its whole pack may be dealt, unless the act's other words name some of its groups (pack_cover,
action_plan). A model that named the fitting groups instead named none in a live run with a fitting pack.
One scene of several acts (one_scene): acts that share a person are one arrangement of the whole cast ("handing a plate
to one while the other lifts him"), which no entry of a single act can place. Only entries that show all of them at once
are dealt (scene_poses), so the act is the same in every image and the pose varies; they come from every pack that may
join (with_scene_packs), which share the images. Planned act by act, such a request was dealt nothing at all, and chosen
by score, one pack kept the others out although several held the very scene.
The cast's size is settled before this: a group the request gives no number for is sized to the selected packs
(pack_sizes, used by understanding.fit_group), so a guessed count never makes the cast larger than the entries place.
"""

from collections import Counter
import re

from ....vocabulary.catalog import MAX_PEOPLE, catalog_for, has_slot
from ....vocabulary.retrieval import (content_words, covering_search, fit_scores, for_cast, groups_of, match, pack_words,
                                     said_packs, without_said, word_family, word_stem, zscores)
from ....vocabulary.selection import deal_shares
from ..consistency import kept_words
from ..understanding import is_human
from ..rules import parse
from .entries import without_never
from .settings import ACTIONS_CATEGORY
from .slots import fillable, slot_sources


LEFT_OUT = "Not used: {names}. A set has one cast, and no entry there is made for {people}; the other tags share the images."
_NAME = re.compile(r"^[^,.:]*:\s*")  # an entry's own name before its colon ("Slow dance: ")
# Who it opens with: everyone ("A and B", "A, B and C", "A group") or one person ("A").
_ROSTER = re.compile(r"^\s*(?:A group\b|[A-Z](?:(?:\s*,\s*|\s+and\s+)[A-Z])*\b)")
# A person named alone after that, or the rest of the group doing something of their own ("the other's hand" and "the
# others' paths" say whose, not who acts).
_OWN_PART = re.compile(r"\b[A-Z]\b|\bthe others\b(?!['’])")


def _stems(texts):
    return {word_stem(word) for text in texts for word in content_words(text)}


def distinct_roles(entry, group_words=()):
    """Whether an entry gives someone their own part: it opens with one person acting ("A smoothing B's collar", "B
    handing over a cup while A ..."), or, opening with everyone, it names one of them alone or the others ("A and B
    facing each other, B gripping A's wrist", "A group ..., A pointing while the others ..."). Everyone doing the
    group's own act together ("A and B walking side by side", for a group whose words say walking) is a shared act,
    whatever detail one of them adds after it."""
    body = _NAME.sub("", str(entry))
    roster = _ROSTER.match(body)
    if not roster:
        return bool(_OWN_PART.search(body))
    rest = body[roster.end():]
    if not re.search(r",|\band\b|group", roster.group()):
        return True
    first = content_words(rest)[:1]
    if first and word_stem(first[0]) in _stems(group_words):
        return False
    return bool(_OWN_PART.search(rest))


def pack_sizes(packs, catalog=None):
    """The numbers of people the selected Actions & Poses packs' entries are made for, sorted: the casts those packs
    can place. Of packs tagged in the request, which are all to be used, only the numbers the most of them have entries
    for, the one with the most entries first, without the entries that hold a slot nothing selected fills. () when no such pack is selected, or when one of their entries gives no count (it fits any cast, so the
    packs set no size). Only entries for humans count: a group with kinds also places other characters.
    Understanding sizes a group whose number the request leaves open with them (understanding.fit_group).
    catalog: default read from disk now, only when packs are selected."""
    if not packs:
        return ()
    catalog = catalog if catalog is not None else catalog_for(packs)
    sources = None  # what can fill a slot, read when an entry holds one
    sizes, shared, tagged = Counter(), Counter(), False
    for pack in catalog["packs"]:
        if pack["category"] != ACTIONS_CATEGORY or pack["id"] not in packs:
            continue
        tagged = tagged or bool(pack.get("part"))
        own, anyone = Counter(), False  # anyone: it has an entry for any number of people
        others = {entry for group in pack.get("groups") or () if group.get("kinds") for entry in group["entries"]}
        people = pack.get("people") or {}
        for entry in pack["entries"]:
            if entry in others:
                continue
            if pack.get("part") and has_slot(entry):
                sources = sources if sources is not None else slot_sources(
                    [{"category": other["category"], "packs": [other]} for other in catalog["packs"] if other["id"] in packs])
                if not fillable(entry, sources):
                    continue
            if entry not in people:
                anyone = True
                continue
            own[people[entry]] += 1
        if anyone and not tagged:
            return ()
        sizes.update(own)
        shared.update(range(1, MAX_PEOPLE + 1) if anyone else own.keys())
    if tagged and sizes:
        return tuple(sorted((size for size in sizes if shared[size] == max(shared.values())), key=lambda size: (-sizes[size], size)))
    return tuple(sorted(sizes))


def left_out(catalog, packs, dealt, people):
    """The note for tagged Actions & Poses packs with no entry for the set's number of people, when the images were dealt
    entries of others; "" when there is none."""
    tagged = [pack for pack in catalog["packs"] if pack.get("part") and pack["id"] in packs and pack["category"] == ACTIONS_CATEGORY]
    missing = [pack["name"] for pack in tagged
               if all((pack.get("people") or {}).get(entry, people) != people for entry in pack["entries"])]
    return LEFT_OUT.format(names=", ".join(missing), people=f"{people} people" if people != 1 else "one person") \
        if dealt and 0 < len(missing) < len(tagged) else ""


def pack_cover(catalog, packs, text):
    """The words of text (retrieval.word_family) that the words of the run's Actions & Poses packs (retrieval.pack_words) cover, the most
    any of them covers (retrieval.covering_search, as pack_tags.with_pack_words chose them); None when it says no
    pack's words."""
    rows = [{"words": pack_words(pack)} for pack in catalog["packs"]
            if pack["category"] == ACTIONS_CATEGORY and pack["id"] in packs]
    found, covers = covering_search(rows, text, acts=True)
    return frozenset().union(*covers) if found else None


def _holds(group, person):
    """Whether a group's entries can place a character: a human always, another kind when the group lists it."""
    return is_human(person) or person.get("kind") in (group.get("kinds") or ())


def _act_cast(brief, groups):
    """The pool with each group's entries made for the characters it can place (retrieval.for_cast: groups that place
    the same number of characters are counted together, so an entry for fewer is kept only when none of them has one
    for that many); without the groups that cannot place someone the request's act involves."""
    people = brief["characters"]
    involved = {label for act in brief.get("acts") or () for label in (*act["who"], *act["to"])}
    sized = {}
    kinds_of = lambda group: tuple(group.get("kinds") or ())
    for kinds in dict.fromkeys(map(kinds_of, groups)):
        alike = [group for group in groups if kinds_of(group) == kinds]
        if all(_holds(alike[0], person) for person in people if person["label"] in involved):
            size = sum(person.get("count") if type(person.get("count")) is int else 1
                       for person in people if _holds(alike[0], person))
            if size:
                sized.setdefault(size, []).extend(alike)
    return [group for size, alike in sized.items() for group in for_cast(alike, size)]


def _with_things(groups, brief):
    """The groups with only the entries that keep what the act is done with: each kept object the action also says
    must be said by the entry or its group's words, in any form (its last content word, the thing itself)."""
    words = kept_words(brief)
    action, objects = words.get("action", ""), words.get("objects", "")
    said = _stems([action])
    things = [stems[-1] for part in re.split(r"[,;]|\band\b", objects if isinstance(objects, str) else "")
              if (stems := [word_stem(word) for word in content_words(part)]) and stems[-1] in said]
    if not things:
        return groups
    kept = [{**group, "entries": [entry for entry in group["entries"]
                                  if set(things) <= _stems([entry, group["name"], *group["words"]])]} for group in groups]
    return [group for group in kept if group["entries"]]


def _without_people(text, brief):
    """The kept action without the words of the cast's labels: they say who, never which act. Read as a detail the
    groups do not explain, a live "man" of "man dominated by another man" narrowed 69 entries to 6 by meaning."""
    people = {word_stem(word) for person in brief["characters"] for word in content_words(person["label"])}
    kept = [word for word in str(text or "").split()
            if not (stems := {word_stem(part) for part in content_words(word)}) or not stems <= people]
    return " ".join(kept) if content_words(" ".join(kept)) else ""


def rule_pools(groups, catalog, packs, brief, images, wider=None):
    """{slot: groups}: each image's Actions & Poses groups chosen by its own rules (rules.per_image), searched among
    every group the set may be dealt (wider, made fit for the cast and the act like action_plan's; else groups): the
    groups whose words its rules say, of the run's packs whose words they say (pack_words) when they say some, else that
    whole pack, else the set's own groups. A random option such as one position or one pack's act so decides that
    image's entry, also one the request's own words would have left out."""
    eligible = groups if wider is None else _eligible(brief, wider)
    rows = [{"id": pack["id"], "words": pack_words(pack)} for pack in catalog["packs"]
            if pack["category"] == ACTIONS_CATEGORY and pack["id"] in packs]
    pools = {}
    for number, own in images.items():
        text = " ".join(own["must"])
        chosen = {row["id"] for row in covering_search(rows, text, acts=True)[0]}
        searched = [group for group in eligible if group.get("pack") in chosen] if chosen else eligible
        pools[number] = covering_search(searched, text, acts=True)[0] or (searched if chosen else []) or groups
    return pools


def _act_words(brief):
    """The request's words for its one act when Understanding kept none for the action: the act it gave (the brief's
    acts), else the request without the words it uses for the other parts of the image (a place, things, light), so a
    request that leaves the act open says none."""
    acts = brief.get("acts") or ()
    if acts:
        return acts[0]["act"]
    other = _stems(words for part, words in kept_words(brief).items() if part not in ("subject", "action"))
    return " ".join(word for word in str(brief["input"]["request"]).split()
                    if not {word_stem(part) for part in content_words(word)} & other)


def _act_text(brief, said_act=False):
    """The words an act is found by: the action Understanding kept, with the words its one act adds (act_facts keeps only
    acts the request says, so both are the user's own: a kept "dancing" never hides the act's "waltz turn"), else, with
    said_act, the request's own words for it (_act_words)."""
    kept, acts = kept_words(brief).get("action") or "", brief.get("acts") or ()
    if not kept:
        return _act_words(brief) if said_act else ""
    seen = {word_family(word) for word in content_words(kept)}
    adds = [word for word in _requested(acts[0]["act"] if len(acts) == 1 else "", brief) if word_family(word) not in seen]
    return f"{kept}, {' '.join(adds)}" if adds else kept


def _requested(text, brief):
    """The content words of text the request itself says, in any form: a word Understanding added never finds a group."""
    said = {word_family(word) for word in content_words((brief.get("input") or {}).get("request") or "")}
    return [word for word in content_words(text) if word_family(word) in said]


def _eligible(brief, groups):
    """The groups with only the entries the cast and the act allow: made for its people (_act_cast), without what the
    request rules out, and, for an act done to someone, only those that give each their own part (distinct_roles)."""
    pool = without_said(_act_cast(brief, groups), brief.get("avoid") or ())
    if any(act["to"] for act in brief.get("acts") or ()):
        pool = [kept for group in pool if (kept := {**group, "entries": [
            entry for entry in group["entries"] if distinct_roles(entry, [group["name"], *group["words"]])]})["entries"]]
    return pool


def _naming(groups, words):
    """The groups whose own words say most of the act's words in any form (covering_search), the user's selected packs'
    groups first, each with all its entries; [] when none says any of them."""
    if not words:
        return []
    selected = [group for group in groups if group.get("selected")]
    return covering_search(selected, words, acts=True)[0] or covering_search(groups, words, acts=True)[0]


def action_plan(brief, groups, embeddings=None, covered=None, said_act=False):
    """The Actions & Poses groups the images may be dealt, each with only its fitting entries; [] when none fits (see
    the module docstring). covered: the request's words (retrieval.word_family) that chose the run's packs by their words (pack_cover);
    then every group fits unless the act's other words name some by their words, or the act's words name some
    (_naming), and None leaves it to the words.
    said_act: when Understanding kept no words for the action, the request's own words for its act speak for them
    (_act_words), so a set written directly is never dealt a whole pack of unrelated acts (a live guide showing a map,
    its act kept only inside the subject's words, got crates and a tablecloth)."""
    if any(group.get("picked") for group in groups):  # tagged in the request: none of its words or acts leaves one out
        return without_said(_act_cast(brief, groups), brief.get("avoid") or ())
    if len(brief.get("acts") or []) > 1:
        return []
    pool = _eligible(brief, groups)
    words = _without_people(_act_text(brief, said_act), brief)
    if covered is not None:  # the groups whose words say most of the act beyond the packs' words, else those whose
        # words say the act at all (_naming), else all of them. A pack whose own words list several acts was dealt whole
        # for any one of them: a request for one act got the positions of another in every image.
        beyond = [frozenset().union(*covering_search([group], words, acts=True)[1]) - covered for group in pool]
        most = max(map(len, beyond), default=0)
        found = [group for group, more in zip(pool, beyond) if most and len(more) == most] or _naming(pool, words) or pool
        return _with_things(found, brief) or found  # entries with what the act is done with come first
    return _with_things(match(pool, words, embeddings, entry_words=True), brief) if words else pool


def deal_actions(groups, total, rng, locked=False):
    """{slot: entry}: the set divided over the chosen packs and spread over their groups (deal_shares) in a seeded order;
    one entry for every image when locked."""
    order = list(groups)
    rng.shuffle(order)
    return deal_shares(order, total, rng, locked)


def several_acts(brief):
    """The brief's acts when there are several and each has someone in it (who or to); None otherwise."""
    acts = brief.get("acts") or []
    return acts if len(acts) >= 2 and all(act["who"] or act["to"] for act in acts) else None


def _people(act):
    return [*act["who"], *(label for label in act["to"] if label not in act["who"])]


def position_act(brief, groups, covered=None):
    """The one act a set is dealt for when Understanding split one act of the same people into what they do and how:
    every act has the same people, exactly one of them names a group by the request's own words (_naming: "riding") and
    every other one is the act the run's packs were chosen for: its last content word, the act itself after any verb
    before it, is said by the packs' words (covered, pack_cover: "having sex" of a pack whose words say "sex"). None
    otherwise, so separate activities of the same people ("reading dance notes" and "waltzing") keep act_plans, where one
    person in two acts gets no entry. Only the deal reads it; the brief keeps every act for the writer."""
    acts = several_acts(brief)
    if acts is None or not covered or len({(frozenset(act["who"]), frozenset(act["to"])) for act in acts}) > 1:
        return None
    pool = _eligible(brief, groups)
    words = {id(act): _requested(_without_people(act["act"], brief), brief) for act in acts}
    naming = [act for act in acts if _naming(pool, " ".join(words[id(act)]))]
    packs_own = lambda act: bool(words[id(act)]) and word_family(words[id(act)][-1]) in covered
    if len(naming) != 1 or not all(packs_own(act) for act in acts if act is not naming[0]):
        return None
    return naming[0]


# An act that fewer poses show than this share of the act most of them show is how the scene is done, not what is seen of
# it (of 1394 poses none said "dominated", while 258 and 409 said the two other acts of that request). The writer says it.
POSED_SHARE = .1
_AUXILIARY = frozenset({word_family("getting")})  # "getting lifted" is lifted


def one_scene(brief):
    """The brief's acts when they are one arrangement: several, each sharing a person with another one, that together
    involve everyone human. None otherwise."""
    acts = several_acts(brief)
    if acts is None:
        return None
    joined, left = set(_people(acts[0])), [set(_people(act)) for act in acts[1:]]
    while near := [people for people in left if people & joined]:
        left = [people for people in left if not people & joined]
        joined = joined.union(*near)
    humans = {person["label"] for person in brief["characters"] if is_human(person)}
    return acts if not left and humans <= joined else None


def _act_word(act, brief):
    """The word that says an act: its first one the request says (retrieval._said_act reads an act so too)."""
    words = (word_family(word) for word in _requested(_without_people(act["act"], brief), brief))
    return next((word for word in words if word not in _AUXILIARY), None)


def _families(text):
    return {word_family(word) for word in content_words(text)}


def scene_poses(brief, groups):
    """The groups with only the entries that show every act of the brief's one scene (one_scene) that poses show
    (POSED_SHARE). An entry shows an act by its own words, or by a word of its group that names those acts and nothing
    else ("lifting", not "lifting weights") and that not all groups of the pack have, which says what the pack is about.
    When none shows them all, the same acts for every image: the most that some entries show, those most entries do. []
    when none shows two at once."""
    words = {_act_word(act, brief) for act in one_scene(brief) or ()} - {None}
    pool = _eligible(brief, groups) if len(words) > 1 else []
    of_pack = {}
    for group in groups:
        of_pack.setdefault(group["pack"], []).append(set(group["words"]))
    about = {pack: set.intersection(*tags) if len(tags) > 1 else set() for pack, tags in of_pack.items()}
    named = {id(group): set().union(*(said for word in (group["name"], *group["words"])
                                      if word not in about[group["pack"]] and (said := _families(word)) <= words)) for group in pool}
    shown = {(id(group), entry): words & _families(entry) | named[id(group)] for group in pool for entry in group["entries"]}
    counts = Counter(word for said in shown.values() for word in said)
    posed = {word for word, count in counts.items() if count >= POSED_SHARE * max(counts.values())}
    sets = Counter(frozenset(said & posed) for said in shown.values())
    acts = max(sets, key=lambda said: (len(said), sets[said], sorted(said)), default=frozenset())
    if len(acts) < 2:
        return []
    return [{**group, "entries": entries} for group in pool
            if (entries := [entry for entry in group["entries"] if acts <= shown[id(group), entry]])]


def unsaid_acts(brief, entry):
    """The acts of the brief's one scene an entry's own words do not say: how it is done, or what only its group says."""
    return [dict(act) for act in one_scene(brief) or () if _act_word(act, brief) not in _families(entry)]


def joining_packs(packs, text, adult):
    """The ids of the packs of acts that may join a request's packs for one scene: those whose own words it says and, in
    an adult set, those made for one number of people, whose name says how many they are and not what they are about.
    Clean requests never bring in the latter: their poses would come from packs nobody asked for."""
    said = {pack["id"] for pack in said_packs(packs, text)}
    made_for = lambda pack: {(pack.get("people") or {}).get(entry) for entry in pack["entries"]}
    return [pack["id"] for pack in packs if pack["id"] in said or adult and len(made_for(pack)) == 1 and None not in made_for(pack)]


def with_scene_packs(brief, catalog, selection):
    """The run's selection with the packs of acts that hold poses of the request's one scene (scene_poses) in the place
    of the ones chosen by score; unchanged when it has no such scene, or none of the joining packs shows it."""
    joining = selection.get("joining")
    if not joining or one_scene(brief) is None:
        return selection
    nevers = [rule["text"] for rule in parse(brief["input"].get("rules")) if rule["kind"] == "never"]
    rows = [group for group in groups_of(catalog, ACTIONS_CATEGORY, {"packs": joining}) if group["selected"]]
    held = {group["pack"] for group in scene_poses(brief, without_never(rows, nevers, acts=True))}
    acts = {pack["id"] for pack in catalog["packs"] if pack["category"] == ACTIONS_CATEGORY}
    return selection if not held else {"packs": [*(ident for ident in selection["packs"] if ident not in acts),
                                                 *(ident for ident in joining if ident in held)]}


def act_plans(brief, groups, embeddings=None):
    """[(act, groups)] for several acts (several_acts): each act planned on its own (action_plan) with only its own
    people and its own words as the kept action, so every rule holds per act; groups is [] when no entry fits it, and
    for an act whose person also takes part in another act (the writer builds it from the request). None for one act
    or none."""
    acts = several_acts(brief)
    if acts is None:
        return None
    shared = {label for index, act in enumerate(acts) for other in acts[index + 1:]
              for label in set(_people(act)) & set(_people(other))}
    plans = []
    for act in acts:
        people = set(_people(act))
        own = {**brief, "characters": [person for person in brief["characters"] if person["label"] in people],
               "kept_words": {**kept_words(brief), "action": act["act"]}, "acts": [act]}
        plans.append((act, [] if people & shared else action_plan(own, groups, embeddings)))
    return plans


_LETTER = re.compile(r"(?<![\w-])([A-H])(?![\w-])(?! group\b)")


def entry_names(catalog):
    """{entry: what it is called} for the Actions & Poses entries that have a name: the words in front of their own colon
    ("Slow dance: ..."), else their group's name ("piggyback"), which is how the pack's author sorts positions. An entry
    of placements alone, given without it, was written out limb by limb and never named."""
    found = {}
    for pack in (catalog or {}).get("packs", ()):
        if pack["category"] != ACTIONS_CATEGORY:
            continue
        for group in pack.get("groups") or [{"name": "", "entries": pack["entries"]}]:
            for entry in group["entries"]:
                own = _NAME.match(entry)
                if name := own[0].strip().rstrip(":") if own else group["name"]:
                    found.setdefault(entry, name)
    return found


def entry_letters(entry):
    """The letters an entry gives its people, in order ("A", "B")."""
    return sorted(dict.fromkeys(_LETTER.findall(_NAME.sub("", str(entry)))))


def roles(entry, act):
    """{letter: label}: an entry's letters (A, B, C, in order) bound to the act's own people, who does it first, then
    those it is done to; people beyond its letters are "others" (the rest of a group the entry names so)."""
    letters = entry_letters(entry)
    people = _people(act)
    bound = dict(zip(letters, people))
    rest = people[len(letters):]
    return {**bound, **({"others": rest} if rest else {})}


def with_roles(assigned):
    """The assignments with each entry's letters bound to its act's own people (roles); {} for an act without one."""
    return {number: [{**item, "roles": roles(item["entry"], item) if item["entry"] else {}} for item in items]
            for number, items in assigned.items()}


def deal_assignments(plans, total, rng, locked=False):
    """{slot: [assignment]}: every image's acts in order, each {"act", "who", "to", "entry"}: the act with its own
    people and roles and the entry dealt to it from its own deck (deal_actions), or None when none fits it."""
    decks = [deal_actions(groups, total, rng, locked) if groups else {} for _, groups in plans]
    return {number: [{"act": act["act"], "who": list(act["who"]), "to": list(act["to"]), "entry": deck.get(number)}
                     for (act, _), deck in zip(plans, decks)] for number in range(1, total + 1)}


# Two entries cannot share a place when they rank the pool's places this oppositely (an outdoor and an indoor act: -0.6 to
# -1.0 with the built-in places, while acts that share a room or a path stayed above -0.1), judged over at least
# PLACE_POOL places (fewer ranked by chance).
PLACE_AGREE, PLACE_POOL = -0.5, 4


def _agree(left, right):
    """How alike two entries rank the same places: the correlation of their fits over the pool (-1 to 1)."""
    places = list(left)
    a, b = [left[place] for place in places], [right[place] for place in places]
    mean_a, mean_b = sum(a) / len(a), sum(b) / len(b)
    top = sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b))
    low = (sum((x - mean_a) ** 2 for x in a) * sum((y - mean_b) ** 2 for y in b)) ** 0.5
    return top / low if low > 1e-12 else 1.0


def suited_to_place(assigned, places, pool, embeddings=None):
    """The assignments with the entries that cannot share their image's place dropped (their acts kept). Two entries
    of one image cannot share a place when they rank the pool's places in opposite order (_agree below PLACE_AGREE:
    one suits the places the other does not, a beach and an office); of such a pair, the one its image's dealt place suits less
    than its average place is dropped, never both. Entries that rank places alike share any of them, however noisy
    the scores of a pool of alike places. Unchanged without embeddings, places, or a pool of fewer than PLACE_POOL
    places."""
    if embeddings is None or not places or len(pool) < PLACE_POOL:
        return assigned
    fits = {}
    fit = lambda entry: fits.setdefault(entry, dict(zip(pool, zscores(fit_scores(entry, pool, embeddings)))))
    kept = {}
    for number, items in assigned.items():
        place, entries = places.get(number), [item["entry"] for item in items if item["entry"]]
        dropped = set()
        if place in pool:
            for index, left in enumerate(entries):
                for right in entries[index + 1:]:
                    if left in dropped or right in dropped or _agree(fit(left), fit(right)) >= PLACE_AGREE:
                        continue
                    worse = min((left, right), key=lambda entry: fit(entry)[place])
                    if fit(worse)[place] < 0:
                        dropped.add(worse)
        kept[number] = [{**item, "entry": None} if item["entry"] in dropped else item for item in items]
    return kept
