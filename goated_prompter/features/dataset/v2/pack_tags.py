"""The vocabulary packs a Dataset run uses: the ones picked in the library, the ones its request tags and the ones its
words find. Both functions read a checked draft and return it as a run reads it, before Understanding.

Tagged (with_pack_tags): "[Pack name]" (or the pack's file name, in any case, with spaces, hyphens or "and" for "&")
uses that pack for the run, and "[Pack name: group name]" one group of it. What is tagged is all its category offers:
packs picked in the library and the request's other words choose nothing there. The images are divided evenly over the
category's tags and each is offered entries of its own tag alone (offers.py). The models read the request with every tag
replaced by what it gives each image, in its category's words ("a place"; vocabulary/core/category_definitions.json
tag_words), tags side by side or joined by "or" once per category.

Tagged acts are another one in every image, so the request says nothing of them: it keeps its people and everything else
it says and the act comes from each image's own entries. A request of tags alone is told in the packs' own words
(_described), which say who is in it and what it is about; so are the people of a request that names nobody beside its
tags (ACT_TAGGED, read by understanding.understand).

Found (with_scored_packs): each pack gets points for the words of the request its tags say (retrieval.best_packs) and the
best of each category is used, so a request needs no pack picked by hand. The rules box's MUST lines count with the
request, and an option of a RANDOM line may bring an Actions & Poses pack of its own, for its own images.
"""

from collections import Counter
import re

from ...vocabulary.catalog import MAX_PEOPLE, catalog_for, load_catalog, part_id, slot_key, with_parts
from ...vocabulary.retrieval import MIN_PACK_SCORE, best_packs, content_words
from .rules import box_lines, rule_words

ACTIONS_CATEGORY = "Actions & Poses"
TAG = re.compile(r"\[([^\[\]\n]{1,120})\]")
FALLBACK_WORDS = "one of its entries"
OWN_WORDS = "_own_words"  # a draft with tags keeps the user's own words, without them, for what else finds packs
ACT_TAGGED = "_act_tagged"  # what the tagged packs of acts are about, in words; the whole request when it is tags alone
OPTION_PACKS = "_option_packs"  # {option of a RANDOM line: the packs only its images use}


def _keys(pack):
    return {slot_key(pack["name"]), slot_key(pack["id"].rsplit("/", 1)[-1])}


def _named(name, catalog):
    """The ids a tag's name selects: the one group "pack: group" names in each such pack, else the packs it names."""
    halves = [(name[:mark.start()], name[mark.end():]) for mark in re.finditer(":", name)]  # either name may have one
    return [part_id(pack, group) for pack_name, group_name in halves for pack in catalog["packs"]
            if slot_key(pack_name) in _keys(pack) for group in pack.get("groups") or ()
            if slot_key(group["name"]) == slot_key(group_name)] or [
                part_id(pack) for pack in catalog["packs"] if slot_key(name) in _keys(pack)]


def tagged_packs(text, catalog):
    """[(tag as written, [ids])] for every [tag] in text, in order: the ids of the packs it names, or of the groups
    (catalog.part_id); a tag that names neither has no ids."""
    return [(match.group(0), _named(match.group(1), catalog)) for match in TAG.finditer(text)]


def pack_sizes(packs, catalog=None):
    """The numbers of people the chosen Actions & Poses packs' entries are made for, sorted: the casts those packs can
    place. Only entries for humans count: a group with kinds also places other characters. Of packs tagged in the
    request, which are all to be used, only the numbers the most of them have entries for, the one with the most entries
    first. () when no such pack is chosen, or when one of their entries gives no count (it fits any cast, so the packs
    set no size). Understanding sizes a group whose number the request leaves open with them (understanding.fit_group).
    catalog: default read from disk now, only when packs are chosen."""
    if not packs:
        return ()
    catalog = catalog if catalog is not None else catalog_for(packs)
    chosen = [pack for pack in catalog["packs"] if pack["category"] == ACTIONS_CATEGORY and pack["id"] in packs]
    tagged = any(pack.get("part") for pack in chosen)
    sizes, shared = Counter(), Counter()
    for pack in chosen:
        others = {entry for group in pack.get("groups") or () if group.get("kinds") for entry in group["entries"]}
        people = pack.get("people") or {}
        humans = [entry for entry in pack["entries"] if entry not in others]
        own = Counter(people[entry] for entry in humans if entry in people)
        anyone = any(entry not in people for entry in humans)
        if anyone and not tagged:
            return ()
        sizes.update(own)
        shared.update(range(1, MAX_PEOPLE + 1) if anyone else own.keys())
    if not tagged:
        return tuple(sorted(sizes))
    most = max((shared[size] for size in sizes), default=0)
    return tuple(sorted((size for size in sizes if shared[size] == most), key=lambda size: (-sizes[size], size)))


_FIRST_SENTENCE = re.compile(r"^.+?[.!?](?=\s|$)", re.DOTALL)
# The letters an entry gives its people, where a description only adds them to the people it names ("two adults, A and
# B", "one person (A)"): read as names, they became the people's own in a live set.
_LETTERS = r"[A-H](?:(?:,\s*(?:and\s+)?|\s+and\s+)[A-H])*"
_ADDED_LETTERS = re.compile(rf"\s*\({_LETTERS}\)|,\s*{_LETTERS}(?=\s*(?:[.,;:)]|$))")


def _about(pack):
    """What a pack is about, in brackets: the first sentence of its description, without its entries' letters (the rest
    are notes on those, which the scene writer reads with the entries); "" without one."""
    described = _FIRST_SENTENCE.match(pack.get("description") or "")
    text = _ADDED_LETTERS.sub("", described[0] if described else pack.get("description") or "").strip().rstrip(".!?")
    return f" ({text})" if text else ""


def _described(packs, catalog):
    """A request of tags alone in words: each tagged pack or group by its name and what it is about (_about), then how
    many people most of its acts are made for (pack_sizes). Tags of one category are alternatives: each image shows one.
    The number comes last: in front, a live set's people were only "person 1" and "person 2", whoever the packs are
    about."""
    sizes = pack_sizes([pack["id"] for pack in packs], catalog)
    told = {}
    for pack in packs:
        told.setdefault(pack["category"], []).append(pack["name"] + _about(pack))
    people = (f', each with {f"{sizes[0]} " if sizes else ""}{"person" if sizes[:1] == (1,) else "people"} in it'
              if ACTIONS_CATEGORY in told else "")
    shown = [f"one of these: {'; '.join(texts)}" if len(texts) > 1 else texts[0] for texts in told.values()]
    return f'Images of {", and of ".join(shown)}{people}.'


# Tags next to each other or joined by a comma, a slash, "or" or "and" stand for one thing of each category.
_TAGS = re.compile(rf"{TAG.pattern}(?:\s*[,;/|&]?\s*(?:\b(?i:or|and)\b)?\s*{TAG.pattern})*")


def _worded(text, words):
    """The request with its tags in words: words is {tag: its category's words, "" for one the request says nothing of},
    which then goes with the marks before it."""
    def said(run):
        return " ".join(dict.fromkeys(word for tag in TAG.finditer(run[0]) if (word := words[tag[0]])))
    text = re.sub(rf"[\s,;:]*{_TAGS.pattern}", lambda run: "" if not said(run) else
                  run[0][:re.search(r"\[", run[0]).start()] + said(run), text)
    return text.strip(" ,;:")


def with_pack_tags(data, catalog=None):
    """The draft as a run reads it: its request ("subject") with its tags in their category's words (_worded), or told in
    the packs' own words when it is tags alone (_described), and its vocabulary_packs with the tagged packs and groups in
    the place of the library's packs of their categories. A request without tags is returned unchanged. Raises ValueError
    for a tag that names no pack or group."""
    if not TAG.search(data["subject"]):
        return data
    catalog = catalog if catalog is not None else load_catalog()
    tags = dict(tagged_packs(data["subject"], catalog))
    unknown = [tag for tag, ids in tags.items() if not ids]
    if unknown:
        raise ValueError(f"No vocabulary pack or group is named {', '.join(unknown)}. Type [ in the request to pick one.")
    words = {category["id"]: category.get("tag_words") or FALLBACK_WORDS for category in catalog["categories"]}
    tagged = list(dict.fromkeys(ident for ids in tags.values() for ident in ids))
    catalog = with_parts(catalog, tagged)
    packs = {pack["id"]: pack for pack in catalog["packs"]}
    own = TAG.sub(" ", data["subject"])
    in_words = {tag: words[packs[ids[0]]["category"]] for tag, ids in tags.items()}
    if data.get("source_mode") == "guided":  # the user's own scene ideas use no vocabulary: a tag is only its words
        return {**data, "subject": _worded(data["subject"], in_words)}
    told = _described([packs[ident] for ident in tagged], catalog)
    request = _worded(data["subject"], {tag: "" if packs[ids[0]]["category"] == ACTIONS_CATEGORY else in_words[tag]
                                        for tag, ids in tags.items()}) if content_words(own) else told
    categories = {packs[ident]["category"] for ident in tagged}
    kept = [ident for ident in data["vocabulary_packs"] if packs.get(ident, {}).get("category") not in categories]
    return {**data, "subject": request, "vocabulary_packs": [*kept, *tagged], OWN_WORDS: own,
            **({ACT_TAGGED: told} if ACTIONS_CATEGORY in categories else {})}


def with_scored_packs(data, catalog=None):
    """The draft with the packs its words score highest for (retrieval.best_packs), several when they score the same. The
    words are the request's own, without its tags, and the rules box's MUST lines.

    A category nothing is picked or tagged in takes the best of all its packs, from MIN_PACK_SCORE points and only one
    whose own tags are said. The picked Actions & Poses packs compete with each other, by their own tags and their
    groups', and those they outrank are left out; picked packs of the other categories stay, and so do all of them when
    no tag is said. Each option of a RANDOM line finds its own Actions & Poses packs, unless the request's packs say it
    too: those are used by that option's images alone (OPTION_PACKS). Tagged categories are left as they are.

    Unchanged for the user's own scene ideas, which use no vocabulary, and when a picked pack is not installed (the run
    reports it)."""
    if data.get("source_mode") == "guided":
        return data
    catalog = with_parts(catalog if catalog is not None else load_catalog(), data["vocabulary_packs"])
    packs = {pack["id"]: pack for pack in catalog["packs"]}
    if set(data["vocabulary_packs"]) - set(packs):
        return data
    musts, options = rule_words(box_lines(data))
    words = f"{data.get(OWN_WORDS, data['subject'])} {musts}"
    chosen, brought = list(data["vocabulary_packs"]), {}
    for category in catalog["categories"]:
        own = [pack for pack in packs.values() if pack["category"] == category["id"] and not pack.get("part")]
        picked = [packs[ident] for ident in data["vocabulary_packs"] if packs[ident]["category"] == category["id"]]
        if any(pack.get("part") for pack in picked):
            continue
        acts = category["id"] == ACTIONS_CATEGORY
        found = (best_packs(picked, words) if acts else []) if picked else best_packs(own, words, named=True,
                                                                                     least=MIN_PACK_SCORE)
        if found:
            chosen = [ident for ident in chosen if packs[ident]["category"] != category["id"]] + [pack["id"] for pack in found]
        for option in options if acts else ():
            competing = best_packs(picked, option) if picked else (
                [] if best_packs(found, option) else best_packs(own, option, named=True))
            new = [pack["id"] for pack in competing if pack["id"] not in chosen]
            if new:
                brought[option] = new
    chosen = list(dict.fromkeys([*chosen, *(ident for ids in brought.values() for ident in ids)]))
    return {**data, "vocabulary_packs": chosen, **({OPTION_PACKS: brought} if brought else {})}


def cast_sizes(data, catalog=None):
    """pack_sizes of a draft's own packs; of the ones a RANDOM option brings only when there are no others."""
    brought = {ident for ids in data.get(OPTION_PACKS, {}).values() for ident in ids}
    packs = [] if data.get("source_mode") == "guided" else data.get("vocabulary_packs") or []
    return pack_sizes([ident for ident in packs if ident not in brought] or packs, catalog)


def request_packs(data, catalog=None):
    """A checked draft as a run reads it: what its request tags (with_pack_tags), then what its words find
    (with_scored_packs)."""
    return with_scored_packs(with_pack_tags(data, catalog), catalog)


def selection_of(data):
    """A run's vocabulary as it selects it (catalog.validate_selection): the draft's packs, and those a RANDOM option
    brings for its own images."""
    return {"packs": data["vocabulary_packs"], **({"options": data[OPTION_PACKS]} if data.get(OPTION_PACKS) else {})}
