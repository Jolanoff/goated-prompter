"""The Dataset rules box (the draft's "constraints"): one rule per line, each one holding in the images of the set.

A line may start with its kind, in any case, with or without a colon (the box has a button for each):
  MUST:   what every image shows; a line without a kind is one too
  NEVER:  what no image shows
  RANDOM: options of which each image shows one ("RANDOM: a beach | a forest", also split by commas, "/" or "or", and
          by "and" when nothing else splits them: "random between a hat and a scarf"). Code shares the options out
          evenly over the set in a seeded order, so every image gets exactly one and nobody reads "random". With
          "sometimes" in front ("RANDOM: sometimes a hat | a scarf") showing none of them is one more option.
A set written directly (scenes/direct.py) gives each image only its own rules, as plain requirements: a live writer
given the whole box copied its lines into the prompts. Their words also choose the image's Actions & Poses packs and
groups (pack_tags.with_pack_words, scenes/actions.py rule_pools).
"""

import random
import re

from ....options.dataset import RULE_KINDS

_KIND = re.compile(rf"^\s*({'|'.join(map(re.escape, RULE_KINDS))})\b\s*:?\s*(?:between\b\s*)?", re.IGNORECASE)
_SPLIT = re.compile(r"\s*(?:[|,;/]|\bor\b)\s*", re.IGNORECASE)
_AND = re.compile(r"\s+and\s+", re.IGNORECASE)
_SOMETIMES = re.compile(r"^sometimes\b[\s:,]*(?:between\b\s*)?", re.IGNORECASE)
_EDGES = "()[] "
NOTHING = ""  # the option of a "sometimes" line whose images show none of the others


def box_lines(data):
    """The rules box's lines of a draft, blank lines left out."""
    return [line.strip() for line in str(data.get("constraints") or "").splitlines() if line.strip()]


def parse(lines):
    """[{"kind": "must" | "never" | "random", "text", "options"?}] of the box's lines, in order; options only for a
    random line (one option alone is a must), with NOTHING among them when it says "sometimes"."""
    rules = []
    for line in lines or ():
        found = _KIND.match(str(line))
        kind = found.group(1).casefold() if found else "must"
        text = str(line)[found.end():].strip(_EDGES) if found else str(line).strip(_EDGES)
        if not text:
            continue
        if kind == "random":
            text, sometimes = _SOMETIMES.subn("", text)
            if not text:
                continue
            options = [part.strip(_EDGES) for part in _SPLIT.split(text) if part.strip(_EDGES)]
            options = options if len(options) > 1 else [part.strip(_EDGES) for part in _AND.split(text) if part.strip(_EDGES)]
            unique = {}
            for option in options:  # each option once, so a repeated one never gets more images
                unique.setdefault(option.casefold(), option)
            options = [*unique.values(), *([NOTHING] if sometimes else [])]
            rules.append({"kind": "random", "text": text, "options": options} if len(options) > 1
                         else {"kind": "must", "text": text})
        else:
            rules.append({"kind": kind, "text": text})
    return rules


def without_random(lines):
    """The box's lines but its random ones: what holds in the whole set, for a step that reads the set as one."""
    return [line for line in lines or () if (found := parse([line])) and found[0]["kind"] != "random"]


def per_image(lines, total, seed=0):
    """{slot: {"must": [...], "never": [...]}} for slots 1 to total: every must and never line, and one option of each
    random line, the options dealt evenly (each as often as the others, give or take one) in a seeded order."""
    rng = random.Random(f"rules:{seed}")
    dealt = {number: {"must": [], "never": []} for number in range(1, total + 1)}
    for rule in parse(lines):
        if rule["kind"] == "random":
            cards = []
            while len(cards) < total:
                block = list(rule["options"])
                rng.shuffle(block)
                cards += block
            for number, option in zip(dealt, cards):
                dealt[number]["must"] += [option] if option != NOTHING else []
        else:
            for number in dealt:
                dealt[number][rule["kind"]].append(rule["text"])
    return dealt


def rule_words(lines):
    """(the must lines as one text, [every random option]): what the box says for choosing packs, the musts with the
    request and each option on its own, so an option can bring a pack the request's words do not."""
    rules = parse(lines)
    return (" ".join(rule["text"] for rule in rules if rule["kind"] == "must"),
            [option for rule in rules if rule["kind"] == "random" for option in rule["options"] if option != NOTHING])
