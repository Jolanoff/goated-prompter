"""Vocabulary packs the Dataset request brings in.

Tagged: "[Pack name]" (or the pack's file name, in any case, with spaces, hyphens or "and" for "&") uses that pack for
the run, and "[Pack name: group name]" one group of it. What is tagged is all its category deals: packs picked in the
library, the always-on ones and the request's other words choose nothing there. The images are divided evenly over the
category's tags and each is dealt a random entry of its own (catalog.with_parts, selection.deal_shares). The models
read the request with every tag replaced by what it gives each image, in its category's words ("a place";
vocabulary/core/category_definitions.json tag_words), tags side by side or joined by "or" once per category.

Tagged acts are another one in every image, so the request says nothing of them: it keeps its people and everything else
it says, the brief leaves the act open (understanding.ACT_TAGGED) and each prompt says its own entry's act
(scenes/direct.py). Read as "an action" instead, a live set wrote people "actioning on a game board", and three tagged
groups read as one request put every act in the kitchen of one of them.

Only tags: such a request is told in the packs' own words (_described), which say who is in it and what it is about.

Said: a set written straight from what it is dealt (scenes/direct.py) also takes its Actions & Poses packs by their
words (with_pack_words), each pack scored by how many of the request's words its own words and its groups' words say
(retrieval.best_packs), so a request needs no pack selected by hand. A model asked which of the selected packs'
groups showed the act named none in a live run with a fitting pack; the pack's own words decide it instead.
"""

import re

from ...vocabulary.catalog import load_catalog, part_id, slot_key, with_parts
from ...vocabulary.retrieval import best_packs, content_words
from .rules import box_lines, rule_words
from .scenes.actions import joining_packs, pack_sizes
from .scenes.direct import direct_draft
from .scenes.settings import ACTIONS_CATEGORY
from .understanding import ACT_TAGGED

TAG = re.compile(r"\[([^\[\]\n]{1,120})\]")
FALLBACK_WORDS = "one of its entries"
JOINING = "_joining"  # the packs of acts that may join the chosen ones for one scene (actions.with_scene_packs)
OWN_WORDS = "_own_words"  # a draft with tags keeps the user's own words, without them, for what else chooses packs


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


_FIRST_SENTENCE = re.compile(r"^.+?[.!?](?=\s|$)", re.DOTALL)
# The letters an entry gives its people, where a description only adds them to the people it names ("two adults, A and
# B", "one person (A)"): read as names, they became the people's own in a live set.
_LETTERS = r"[A-H](?:(?:,\s*(?:and\s+)?|\s+and\s+)[A-H])*"
_ADDED_LETTERS = re.compile(rf"\s*\({_LETTERS}\)|,\s*{_LETTERS}(?=\s*(?:[.,;:)]|$))")


def _about(pack):
    """What a pack is about, in brackets: the first sentence of its description, without its entries' letters (the rest
    are notes on those and on the packs that go with it, which the writer reads with the entries); "" without one. Its
    entries are never told here: each belongs to the images it is dealt to, after the set's own checks."""
    described = _FIRST_SENTENCE.match(pack.get("description") or "")
    text = _ADDED_LETTERS.sub("", described[0] if described else pack.get("description") or "").strip().rstrip(".!?")
    return f" ({text})" if text else ""


def _described(packs, catalog):
    """A request of tags alone in words: each tagged pack or group by its name and what it is about (_about), then how
    many people most of its acts are made for (pack_sizes). Tags of one category are alternatives: each image shows one. The
    number comes last: in front, a live set's people were only "person 1" and "person 2", whoever the packs are about."""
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
    the packs' own words when it is tags alone (_described), whether its act is tagged (ACT_TAGGED), and its vocabulary_packs with the tagged packs and
    groups in the place of the library's packs of their categories. A request without tags is returned unchanged.
    Raises ValueError for a tag that names no pack or group."""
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
    own, guided = TAG.sub(" ", data["subject"]), data.get("source_mode") == "guided"
    in_words = {tag: words.get(packs[ids[0]]["category"], FALLBACK_WORDS) for tag, ids in tags.items()}
    if guided:  # the user's own scene ideas use no vocabulary: a tag is only its words
        return {**data, "subject": _worded(data["subject"], in_words)}
    told = _described([packs[ident] for ident in tagged], catalog)
    request = _worded(data["subject"], {tag: "" if packs[ids[0]]["category"] == ACTIONS_CATEGORY else in_words[tag]
                                        for tag, ids in tags.items()}) if content_words(own) else told
    categories = {packs[ident]["category"] for ident in tagged}
    kept = [ident for ident in data["vocabulary_packs"] if packs.get(ident, {}).get("category") not in categories]
    return {**data, "subject": request, "vocabulary_packs": [*kept, *tagged], OWN_WORDS: own,
            **({ACT_TAGGED: told} if ACTIONS_CATEGORY in categories else {})}


def with_pack_words(data, catalog=None):
    """The draft with the Actions & Poses packs its request scores highest for, with the rules box's must lines
    (retrieval.best_packs), several when they score the same, and those each random option of the box scores highest for
    on its own (rules.py), unless the packs found for the request have words for it themselves: an option then adds to
    the request's act and never trades it for another pack's. The selected packs compete with each other, by their own words and their groups'. With none
    selected every such pack competes, but only one whose own words are said can win. The selected Actions & Poses packs
    they outrank are left out; packs of other categories stay. Each image is then dealt from the whole pack unless the
    request's other words name some of its groups (scenes/actions.py action_plan). Unchanged when no pack's words are
    said, when the request tags packs or groups of the category, when a selected pack is not installed (the run reports
    it), and for a set the scene writer writes, which keeps its selection as it is."""
    if not direct_draft(data.get("target"), data.get("source_mode") == "guided"):
        return data
    catalog = with_parts(catalog if catalog is not None else load_catalog(), data["vocabulary_packs"])
    if set(data["vocabulary_packs"]) - {pack["id"] for pack in catalog["packs"]}:
        return data
    actions = [pack for pack in catalog["packs"] if pack["category"] == ACTIONS_CATEGORY]
    selected = [pack for pack in actions if pack["id"] in data["vocabulary_packs"]]
    if any(pack.get("part") for pack in selected):
        return data
    musts, options = rule_words(box_lines(data))  # the rules box's: each random option may bring a pack of its own
    best = lambda text: best_packs(selected or actions, text, named=not selected)
    asked = best(f"{data.get(OWN_WORDS, data['subject'])} {musts}")
    found = list(asked)
    for option in options:
        if selected or not best_packs(asked, option):
            found += [pack for pack in best(option) if pack not in found]
    words = f"{data.get(OWN_WORDS, data['subject'])} {musts}"
    joining = [pack["id"] for pack in selected] or list(dict.fromkeys([
        *joining_packs(actions, words, data.get("nsfw") is True), *(pack["id"] for pack in found)]))
    if not found:
        return {**data, JOINING: joining} if joining and not selected else data
    others = {pack["id"] for pack in actions}
    return {**data, "vocabulary_packs": [*(ident for ident in data["vocabulary_packs"] if ident not in others),
                                         *(pack["id"] for pack in found)], JOINING: joining}


def selection_of(data):
    """A run's vocabulary as it selects it (catalog.validate_selection): the draft's packs, and those that may join."""
    return {"packs": data["vocabulary_packs"], "joining": data.get(JOINING) or []}
