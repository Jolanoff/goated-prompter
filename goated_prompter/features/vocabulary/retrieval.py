"""Vocabulary retrieval: which packs, and which groups of a pack, a text names by their words (their tags).

A pack's words are its name and its own "words", a group's its name and its "words" (catalog.py). A word counts in any of
its regular forms (word_family: "carries" says "carrying"). A word of several content words is said in any order, other
words between them allowed ("brushing her friend's hair" says "brushing hair"). A number never counts (COUNT_WORDS).

best_packs scores packs by how many of the text's words they say: PACK_WORD_SCORE for each said by the pack's own words
and GROUP_WORD_SCORE for each said by its groups'. said_groups finds the groups of one pack that a text names,
names_group whether it names one group, and without_said leaves out the entries that say what it rules out.
"""

import re

# Words that say nothing about what an entry is ("a", "with", "his"); everything else is a content word.
FUNCTION_WORDS = frozenset("""a an the and or but nor of in on at to for from by with without into onto over under
above below behind beside between near across along around through about against among off up down out his her
their its my your our him them it he she they we you i me is are was were be been being has have had do does did this
that these those there here one two some any each every all both other another while who whom which what where when
how as so than then just very too also only not no together""".split())
# Small words that make a verb another one ("handing over", "giving up").
PARTICLES = frozenset("over up off out away down".split())


def base_word(word):
    """A word without a regular plural ending, so "rooms" and "room" read alike."""
    return word[:-1] if word.endswith("s") and not word.endswith("ss") and len(word) > 3 else word


def word_sequence(text):
    """Every word of a text in order, plural endings and a possessive "'s" aside."""
    return tuple(base_word(word) for word in re.findall(r"[a-z0-9]+", re.sub(r"['’]s\b", "", str(text or "").casefold())))


def word_stem(word):
    """A word without its regular ending, so the forms of a word read alike ("freckles", "freckled": "freckl";
    "tanned", "tan": "tan"; "eyed", "eyes": "ey"); a stem shorter than two letters keeps the word ("red"). Looser than
    word_family, for words that only count together."""
    word = base_word(word)
    stem = re.sub(r"(ing|ed|e|y)$", "", word)
    stem = stem[:-1] if len(stem) > 3 and stem[-1] == stem[-2] and stem[-1] not in "aeiouls" else stem
    return stem if len(stem) >= 2 else word


def _beats(stem):
    return len(re.findall(r"[aeiouy]+[^aeiouy]+", stem))


def word_family(word):
    """What every regular form of a word shares, for a tag any of them says ("carry", "carries", "carried", "carrying";
    "decorate", "decorating", "decoration"; "hug", "hugging"). Stricter than word_stem, as one word alone chooses a
    pack or a group here: a short word keeps its silent e ("staring" is not "star"), "-ion" goes only from a longer word
    ("station" stays whole), and words of other kinds stay apart ("dancer", "rainy"). Irregular forms ("rode") are
    words of their own."""
    word = re.sub(r"ied?$", "y", base_word(word))
    stem = re.sub(r"(?:ing|(?<!e)ed|e)$", "", word)
    if len(stem) < 2 or not re.search(r"[aeiouy]", stem):
        stem = word  # "ring", "red"
    elif stem != word and not word.endswith("e"):
        stem = re.sub(r"e$", "", stem)  # "seeing" as "see"
    if stem != word and re.fullmatch(r"[^aeiouy]*[aeiouy][^aeiouwxy]", stem):
        stem += "e"
    single = re.sub(r"([^aeiouy])\1$", r"\1", stem)
    stem = stem if single in FUNCTION_WORDS else single  # "inn" is not "in"
    if re.search(r"[st]ion$", stem) and _beats(stem[:-3]) > 1:
        stem = stem[:-3]
    if stem != word and stem.endswith("at") and _beats(stem[:-2]) > 1:
        stem = stem[:-2]  # "explore", "exploration"
    return word if stem in FUNCTION_WORDS else stem  # "outing" is not "out"


def content_words(text):
    """The words of a text that say what it is about (FUNCTION_WORDS left out), plural endings aside."""
    return [word for word in word_sequence(text) if word not in FUNCTION_WORDS]


def _spans(said, phrase):
    return [(start, start + len(phrase)) for start in range(len(said) - len(phrase) + 1)
            if phrase and said[start:start + len(phrase)] == phrase]


def pack_words(pack):
    """The words a request uses for a whole pack: its name, then its own "words" (catalog.py), compared without case,
    as a group's words include its name."""
    return list(dict.fromkeys([pack["name"].casefold(), *(pack.get("words") or ())]))


def group_words(group):
    return list(dict.fromkeys([group["name"].casefold(), *(group.get("words") or ())]))


def _says_form(sequence, phrase):
    """Whether a text (word_sequence) says a word of one content word in any form (word_family), with the small
    words that belong to it in order: "hands over" says "handing over", "hands" does not. A verb with its particle is
    another word than the things a plural names: "handing over" is not "hands"."""
    words = word_sequence(phrase)
    things = len(words) == 1 and words[0] != str(phrase).strip().casefold()
    return any(not (things and set(sequence[end:end + 1]) & PARTICLES)
               for _, end in _spans(tuple(map(word_family, sequence)), tuple(map(word_family, words))))


def _covers(words, text, acts):
    """(the text's content words a list of words covers, those of them said whole). acts: the words name what people do,
    so one of a single word is said in any form; things and places only as written ("park" is not "parking")."""
    form = word_family if acts else word_stem
    sequence, content = word_sequence(text), content_words(text)
    stems, forms = {word_stem(word) for word in content}, {form(word) for word in content}
    cover, whole = set(), set()
    for phrase in words:
        own = content_words(phrase)
        own_stems, own_forms = {word_stem(word) for word in own}, {form(word) for word in own}
        if not own:
            continue
        said = own_stems <= stems if len(own_stems) > 1 else bool(_spans(sequence, word_sequence(phrase)))
        if said or acts and (own_forms <= forms if len(own_forms) > 1 else _says_form(sequence, phrase)):
            new = {form(word) for word in content if word_stem(word) in own_stems or form(word) in own_forms}
            cover |= new
            whole |= new if said else set()
    return frozenset(cover), frozenset(whole)


# What each word of a request adds to a pack's score: said by the pack's own words (pack_words), and by the words of
# any of its groups. A word both say adds both. A count adds nothing (COUNT_WORDS).
PACK_WORD_SCORE, GROUP_WORD_SCORE = 2, 1
# A request with no pack selected uses one only when its words score at least this: the cast alone ("2 friends", one word
# of the pack's: 2) never brings in a pack; an act the pack and one of its groups say (3), or the cast and the act
# ("2 friends dancing": 4), do.
MIN_PACK_SCORE = 3
# How many of something there are never names a thing.
COUNT_WORDS = frozenset("one two three four five six seven eight nine ten both pair couple several few many".split())


def _counted(words):
    """The words that are not a count, in digits or words (COUNT_WORDS) in any of the forms a search reads them in
    ("couple" is said as "coupl")."""
    counts = {form for word in COUNT_WORDS for form in (word, word_stem(word), word_family(word))}
    return {word for word in words if word not in counts and not word.isdigit()}


def best_packs(packs, text, named=False, least=1):
    """The packs a text's words score highest for, several when they score the same; [] when none is said. Every
    content word of the text counts once for the pack's own words and once for its groups' words, however many of them
    say it, so a pack with many words for one thing gains nothing by it. Words are said in any form; of packs that score
    the same, those that say more words as written win ("carrying a box" is not "boxing").
    named: only packs whose own words are said count; their groups' words then add to it. A group's words alone are
    everyday words ("posing", "feet") that would bring in a pack nobody asked for. least: the lowest score that picks a
    pack (MIN_PACK_SCORE for a request with no pack selected)."""
    rows = []
    for pack in packs:
        own, own_whole = _covers(pack_words(pack), text, True)
        inner, inner_whole = _covers([word for group in pack.get("groups") or () for word in group_words(group)], text, True)
        own, inner = _counted(own), _counted(inner)  # a count says no word of a pack's, and wins no tie
        score = PACK_WORD_SCORE * len(own) + GROUP_WORD_SCORE * len(inner)
        rows.append((pack, (score, len(_counted(own_whole | inner_whole))) if own or not named else (0, 0)))
    top = max((rank for _, rank in rows), default=(0, 0))
    return [pack for pack, rank in rows if rank[0] >= least and rank == top]


def said_groups(pack, text, acts=False):
    """The groups of a pack a text names: those whose words say most of the words that the pack's own do not already
    say (a pack called "dancing" is not narrowed by that word), else most of the text's words at all; of those that say
    as much, the ones said as written. [] when it names none. acts: as in _covers."""
    own = _covers(pack_words(pack), text, acts)[0]
    covers = [tuple(map(_counted, _covers(group_words(group), text, acts))) for group in pack.get("groups") or ()]
    for known in (own, frozenset()):
        ranks = [(len(cover - known), len(whole - known)) for cover, whole in covers]
        top = max(ranks, default=(0, 0))
        if top[0]:
            return [group for group, rank in zip(pack["groups"], ranks) if rank == top]
    return []


# How entries name the people in them ("one person", "two people", "a group"): they never say what an entry shows.
PLACEHOLDERS = frozenset(map(word_stem, ("person", "people", "group")))


def without_said(entries, phrases):
    """The entries that do not say what a phrase rules out: every content word of one of the phrases, in any form
    (word_stem), so "no kneeling" keeps no entry that says kneeling. A phrase about people alone ("no other people")
    rules out no entry."""
    ruled = [stems for phrase in phrases if (stems := {word_stem(word) for word in content_words(phrase)} - PLACEHOLDERS)]
    says = lambda entry: {word_stem(word) for word in content_words(entry)}
    return [entry for entry in entries if not any(stems <= says(entry) for stems in ruled)] if ruled else list(entries)


def names_group(group, phrase, acts=False):
    """Whether a phrase says a group by its name or one of its words (acts: as in _covers)."""
    return bool(_counted(_covers(group_words(group), phrase, acts)[0]))
