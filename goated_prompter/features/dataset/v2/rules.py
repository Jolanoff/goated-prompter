"""The Dataset rules box (the draft's "constraints"): one rule per line, each one holding in the images of the set.

A line may start with its kind, in any case, with or without a colon (the box has a button for each):
  MUST:   what every image shows; a line without a kind is one too
  NEVER:  what no image shows
  RANDOM: options of which each image shows one ("RANDOM: a beach | a forest", also split by commas, "/" or "or", and
          by "and" when nothing else splits them: "random between a hat and a scarf"). Code shares the options out
          evenly over the set in a seeded order, so every image gets exactly one. With "sometimes" in front ("RANDOM:
          sometimes a hat | a scarf") showing none of them is one more option.

MUST, NEVER and plain lines hold for the whole set, so every step reads them as written (set_lines). A RANDOM line is
never read as written: no step that reads the set as one sees it, and each image is given its own option as something
it must show (image_options), by the scene writer and again by its final prompt. A scene that says what a NEVER line
rules out is written again, like one that says something Understanding lists under avoid (never_texts).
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


def _options(text):
    found = [part.strip(_EDGES) for part in _SPLIT.split(text) if part.strip(_EDGES)]
    return found if len(found) > 1 else [part.strip(_EDGES) for part in _AND.split(text) if part.strip(_EDGES)]


def parse(lines):
    """[{"kind": "must" | "never" | "random", "text", "options"?}] of the box's lines, in order; options only for a
    random line (one option alone is a must), with NOTHING among them when it says "sometimes"."""
    rules = []
    for line in lines or ():
        found = _KIND.match(str(line))
        kind = found.group(1).casefold() if found else "must"
        text = str(line)[found.end():].strip(_EDGES) if found else str(line).strip(_EDGES)
        sometimes = 0
        if kind == "random":
            text, sometimes = _SOMETIMES.subn("", text)
        if not text:
            continue
        if kind != "random":
            rules.append({"kind": kind, "text": text})
            continue
        unique = {}
        for option in _options(text):  # each option once, so a repeated one never gets more images
            unique.setdefault(option.casefold(), option)
        options = [*unique.values(), *([NOTHING] if sometimes else [])]
        rules.append({"kind": "random", "text": text, "options": options} if len(options) > 1
                     else {"kind": "must", "text": text})
    return rules


def set_lines(lines):
    """The box's lines that hold for the whole set, as written: every line but the random ones. A random line with one
    option alone holds for the set too: as that option after a colon ("RANDOM: a hat"), as written without one ("random
    outfits")."""
    kept = []
    for line in lines or ():
        found = _KIND.match(str(line))
        if not found or found.group(1).casefold() != "random":
            kept.append(line)
        elif (rule := next(iter(parse([line])), None)) and rule["kind"] == "must":
            kept.append(rule["text"] if ":" in found.group(0) else line)
    return kept


def image_options(lines, total, seed=0):
    """{slot: [the option each random line gives this image]} for slots 1 to total: the options of a line dealt evenly
    (each as often as the others, give or take one) in a seeded order; [] for an image a "sometimes" line leaves out."""
    rng = random.Random(f"rules:{seed}")
    dealt = {number: [] for number in range(1, total + 1)}
    for rule in parse(lines):
        if rule["kind"] != "random":
            continue
        cards = []
        while len(cards) < total:
            block = list(rule["options"])
            rng.shuffle(block)
            cards += block
        for number, option in zip(dealt, cards):
            dealt[number] += [option] if option != NOTHING else []
    return dealt


def brief_options(brief):
    """image_options of a confirmed brief, the same deal for every step that asks; {} without a random line."""
    given = brief["input"]
    if not rule_words(given.get("rules"))[1]:
        return {}
    return image_options(given["rules"], given["amount"], given.get("seed") or 0)


def never_texts(lines):
    """What the never lines rule out, one phrase each ("rain or snow" is two)."""
    return [part.strip(_EDGES) for rule in parse(lines) if rule["kind"] == "never"
            for part in _SPLIT.split(rule["text"]) if part.strip(_EDGES)]


def rule_words(lines):
    """(the must lines as one text, [every random option]): what the box says for choosing packs, the musts with the
    request and each option on its own, so an option can bring a pack the request's words do not."""
    rules = parse(lines)
    return (" ".join(rule["text"] for rule in rules if rule["kind"] == "must"),
            [option for rule in rules if rule["kind"] == "random" for option in rule["options"] if option != NOTHING])
