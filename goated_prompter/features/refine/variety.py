"""Deterministic variety helpers for Prompt Variations.

Pack distribution, reading a brainstorm answer, duplicate detection and the short summary of what earlier
variations already used. Nothing here calls a model or reads the meaning of a request.
"""

import random
import re

from ...options.variations import PACK_DISTRIBUTIONS

# Two variations are duplicates when at least this share of their new wording matches. New wording is their word
# 3-grams that the reference does not contain, so wording kept from the reference never makes them alike.
DUPLICATE_SIMILARITY = 0.6
# Below this many new 3-grams between two variations, only identical text counts as a duplicate.
MIN_NOVEL_SHINGLES = 4
SHINGLE_SIZE = 3
# The short summary of a repeated variation in a retry note: phrases and words per phrase.
USED_PHRASES = 3
USED_PHRASE_WORDS = 10
# How many of the most recent earlier variations a writer sees in full, so it does not write them again.
EARLIER_PROMPTS = 10
MAX_IDEA_CHARS = 300
# Each variation samples with its own seed, worked out from the batch seed and its number, so neighbouring batch
# seeds (Increment) never give two variations the same sampling seed within a batch.
SEED_STRIDE = 1_000_003

_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
# A list marker is a bullet or a number followed by its separator and a space, so "3:2" or "1.5" stay text.
_LIST_MARKER = re.compile(r"^\s*(?:[-*•·]+|\(?\d{1,3}[.):\]]|#+)(?=\s)\s*")
_NUMBER = re.compile(r"\s*\(?(\d{1,3})")
_PHRASE_BREAK = re.compile(r"[,.;:!?\n()\[\]{}|]+")


def words(text):
    return _WORD.findall(str(text or "").casefold())


def shingles(text, size=SHINGLE_SIZE):
    tokens = words(text)
    if len(tokens) < size:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[index:index + size]) for index in range(len(tokens) - size + 1)}


def variation_seed(seed, number):
    """The sampling seed of one variation (number 0 is the brainstorm), or None when the batch has no seed."""
    return None if seed is None else (seed + number * SEED_STRIDE) % 2**32


def distribute(lists, count, rng=None):
    """Give each of ``count`` variations one entry from every list.

    Ordered walks the list and starts again after the last entry; Shuffle deals every entry once in random order
    before dealing again; Random picks independently for each variation.
    """
    rng = rng or random.Random()
    assigned = [[] for _ in range(count)]
    for source in lists:
        entries, mode = source["entries"], source["distribution"]
        if mode not in PACK_DISTRIBUTIONS:
            raise ValueError(f"Unknown distribution: {mode}")
        deck = []
        for index in range(count):
            if mode == "Ordered":
                entry = entries[index % len(entries)]
            elif mode == "Random":
                entry = rng.choice(entries)
            else:
                if not deck:
                    deck = list(entries)
                    rng.shuffle(deck)
                entry = deck.pop()
            assigned[index].append({"name": source["name"], "description": source.get("description", ""),
                                    "entry": entry})
    return assigned


def _idea_lines(text):
    """One entry per idea. Blank-line-separated blocks are one idea each when their extra lines are not list items
    (an idea written over several lines); otherwise every line is its own entry."""
    blocks = [block.strip() for block in re.split(r"\n\s*\n", str(text or "")) if block.strip()]
    wrapped = [block.splitlines() for block in blocks if len(block.splitlines()) > 1]
    if len(blocks) >= 2 and wrapped and not any(_LIST_MARKER.match(line) for lines in wrapped for line in lines[1:]):
        return [" ".join(line.strip() for line in block.splitlines()) for block in blocks]
    return str(text or "").splitlines()


def parse_ideas(text, count):
    """Read a brainstorm answer as one idea per line.

    List markers and headings are dropped. Ideas keep their positions, so the n-th idea stays with the n-th
    variation. Returns an empty list when the answer does not hold at least two distinct ideas, so the batch
    continues without them.
    """
    ideas, numbers = [], []
    for line in _idea_lines(text):
        line = line.replace("**", "")
        marker = _LIST_MARKER.match(line)
        idea = line[marker.end():] if marker else line
        idea = idea.strip().strip("_").strip()
        if idea and not idea.endswith(":") and words(idea):
            ideas.append(idea[:MAX_IDEA_CHARS].rstrip())
            number = _NUMBER.match(marker.group(0)) if marker else None
            numbers.append(int(number.group(1)) if number else None)
    # A fully numbered answer that skips or reorders numbers cannot be matched to variations safely.
    if numbers and None not in numbers and numbers != list(range(1, len(numbers) + 1)):
        return []
    ideas = ideas[:count]
    distinct = {" ".join(words(idea)) for idea in ideas}
    return ideas if len(distinct) >= min(2, count) else []


def _plain(text):
    return " ".join(words(text))


def find_duplicate(text, earlier, reference):
    """Return the key of the earlier prompt that ``text`` repeats, or None.

    ``earlier`` can include the source alongside the numbered variations.
    """
    reference_shingles = shingles(reference)
    mine, plain = shingles(text) - reference_shingles, _plain(text)
    best, best_score = None, 0.0
    for number, other in earlier.items():
        if _plain(other) == plain:
            return number
        theirs = shingles(other) - reference_shingles
        union = mine | theirs
        if len(union) < MIN_NOVEL_SHINGLES:
            continue
        score = len(mine & theirs) / len(union)
        if score >= DUPLICATE_SIMILARITY and score > best_score:
            best, best_score = number, score
    return best


def used_summary(text, reference):
    """A few short phrases of a variation that the reference does not contain: from the first to the last new word
    of each phrase, so what differs is never cut off."""
    reference_words = set(words(reference))
    phrases = []
    for chunk in _PHRASE_BREAK.split(str(text or "")):
        tokens = chunk.split()
        new = [index for index, token in enumerate(tokens)
               if any(not word.isdigit() and word not in reference_words for word in words(token))]
        counted = sum(1 for token in tokens if any(not word.isdigit() for word in words(token)))
        # A phrase counts when it adds at least two new words, or when most of a short phrase (a tag) is new.
        if new and (len(new) >= 2 or len(new) * 2 >= counted):
            span = tokens[new[0]:new[-1] + 1]
            phrases.append(" ".join(span[:USED_PHRASE_WORDS]))
            if len(phrases) == USED_PHRASES:
                break
    return "; ".join(phrases)


def earlier_prompts(earlier, limit=EARLIER_PROMPTS):
    """The most recent earlier variations in full, oldest first, as (number, prompt) pairs."""
    return [(number, text.strip()) for number, text in sorted(earlier.items())[-limit:] if text.strip()]
