"""How close a Dataset run's Krea 2 prompts are to the owner's reference prompts in shape (no model, no GPU).

Usage: python -m tests.eval.krea_references REFERENCES.md RUN_DIR [RUN_DIR ...]

REFERENCES.md is the owner's git-ignored reference file (quality-artifacts/tasks/krea-reference/prompts.md): blocks
separated by "---" or "## " headings, each with an optional "Idea:" line and the prompt after "Prompt:" (a block with
no "Prompt:" line is the prompt itself). A block whose first line starts with "SKIP" is left out (a screened reference).
RUN_DIR is a quality run folder (quality-artifacts/quality/<run>); both of its sides are measured.

It measures shape only, never content: length, whether the opening sentence names the kind of photo and the camera,
whether an age is stated as a number, whether body parts carry an owner's possessive, whether the light and a realism
tail are said, and quality-tag piles. The numbers point at what to read; the prompts themselves decide.
"""

import json
from pathlib import Path
import re
import statistics
import sys

from goated_prompter.features.dataset.v2.understanding import BODY_PART_WORDS

CAPTURE = re.compile(r"\b(?:photo|photograph|snapshot|selfie|film|video|still|shot|captured|camera|pov|picture)\b", re.I)
CAMERA = re.compile(r"\b(?:angle|behind|three-quarter|profile|side|front|overhead|above|below|low|high|eye[- ]level|"
                    r"first-person|pov|close|medium|full[- ]body|wide)\b", re.I)
AGE = re.compile(r"\b\d{2}(?:[- ]year|yo\b| years)", re.I)
LIGHT = re.compile(r"\b(?:light|lit|lighting|sunlight|daylight|flash|lamp|glow|neon|shadow)", re.I)
TAIL = re.compile(r"\b(?:skin texture|pores|grain|phone photo quality|snapshot quality|realism|realistic)\b", re.I)
TAGS = re.compile(r"\b(?:8k|4k|masterpiece|best quality|ultra detailed|highly detailed)\b", re.I)
PARTS = "|".join(sorted({*BODY_PART_WORDS, *(word + "s" for word in BODY_PART_WORDS)}, key=len, reverse=True))
OWNED = re.compile(r"\b(?:his|her|their|my|your)\s+(?:\w+\s+){0,2}?(?:" + PARTS + r")\b", re.I)
UNOWNED = re.compile(r"\b(?:a|an|the)\s+(?:\w+\s+){0,2}?(?:" + PARTS + r")\b", re.I)


def references(path):
    """The reference prompts of the owner's file, screened ones left out."""
    text = Path(path).read_text(encoding="utf-8")
    found = []
    for block in re.split(r"(?m)^\s*(?:---+|##\s.*)\s*$", text):
        block = block.strip()
        if not block or block.upper().startswith("SKIP") or block.startswith("#"):
            continue
        prompt = block.split("Prompt:", 1)[1] if "Prompt:" in block else block
        prompt = re.sub(r"(?m)^\s*Idea:.*$", "", prompt).strip(" *\n")
        if len(prompt.split()) >= 15:
            found.append(" ".join(prompt.split()))
    return found


def run_prompts(run, side):
    data = json.loads((Path(run) / f"live-{side}.json").read_text(encoding="utf-8"))
    return [item["prompt"] for case in data["cases"] for item in (case.get("output") or {}).get("prompts") or ()
            if item.get("prompt")]


def shape(prompts):
    """The shape numbers of a list of prompts."""
    if not prompts:
        return {}
    first = [re.split(r"(?<=[.!?])\s", prompt, maxsplit=1)[0] for prompt in prompts]
    owned = sum(len(OWNED.findall(prompt)) for prompt in prompts)
    unowned = sum(len(UNOWNED.findall(prompt)) for prompt in prompts)
    share = lambda test: round(sum(1 for item in test) / len(prompts), 2)
    return {"prompts": len(prompts), "median words": statistics.median(len(p.split()) for p in prompts),
            "opening names the photo": share(p for p in first if CAPTURE.search(p)),
            "opening names the camera": share(p for p in first if CAMERA.search(p)),
            "age as a number": share(p for p in prompts if AGE.search(p)),
            "light said": share(p for p in prompts if LIGHT.search(p)),
            "realism tail": share(p for p in prompts if TAIL.search(p)),
            "quality tags": share(p for p in prompts if TAGS.search(p)),
            "owned body parts": round(owned / max(1, owned + unowned), 2)}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    columns = {"references": shape(references(argv[0]))}
    for run in argv[1:]:
        for side in ("baseline", "candidate"):
            columns[f"{Path(run).name} {side}"] = shape(run_prompts(run, side))
    keys = next((list(values) for values in columns.values() if values), [])
    width = max(len(key) for key in keys) if keys else 10
    print(" " * width + " | " + " | ".join(columns))
    for key in keys:
        print(key.ljust(width) + " | " + " | ".join(str(values.get(key, "-")).ljust(len(name))
                                                    for name, values in columns.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
