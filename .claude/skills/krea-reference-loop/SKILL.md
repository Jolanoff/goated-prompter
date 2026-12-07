---
name: krea-reference-loop
description: Use when the owner gives new Krea 2 reference prompts (pasted in chat or in quality-artifacts/tasks/krea-reference/prompts.md) or asks to improve Dataset's Krea 2 prompts from references. Screens the references, updates the analysis, measures the gap, runs the owner's ideas and improves goated_prompter/features/dataset/v2/krea.py round by round until the prompts match or the owner says stop.
---

# Krea reference loop

Dataset writes Krea 2 prompts through one module, `goated_prompter/features/dataset/v2/krea.py`: code deals each
image's choices (kind of photo, camera, position, light, expression, framing of partners, each person's age, build and
clothing) and one call per image writes the prompt under `KREA_RULES`. This loop improves that module from the owner's
reference prompts. Read `AGENTS.md` and the project workflow skill first; their boundaries hold.

## Files

| File | Tracked | What |
| --- | --- | --- |
| `quality-artifacts/tasks/krea-reference/prompts.md` | no | The owner's references, one block per prompt (`Idea:` optional, `Prompt:`). A block that starts with `SKIP <reason>` is screened out. |
| `quality-artifacts/tasks/krea-reference/ledger.md` | no | What arrived when, how many, which were screened out and why. |
| `quality-artifacts/tasks/krea-reference/analysis-solo.md`, `analysis-group.md` | no | What the good references do: shape, order, framing, contacts. |
| `quality-artifacts/tasks/krea-reference/lessons.md` | no | Every change tried: the run folder, the verdict, what reading the prompts found. Read it before changing anything. |
| `goated_prompter/features/dataset/v2/krea.py` | yes | The one Krea 2 module (owner's rule: one module per model). |
| `tests/unit/dataset/test_dataset_krea.py` | yes | Its scripted tests. |
| `tests/eval/krea_references.py` | yes | Shape comparison of references and runs (no model). |

## A round

1. **Screen every new reference, read in full.** Leave out and mark `SKIP`: anything that makes a person look or read
   underage (school settings or uniforms, youth emphasised as the point, child-coded characters or cosplay), non-consent
   framing, a sleeping or unaware participant, real named people. Bondage and domination count only as consensual play
   between adults. Log the round in the ledger. Never use a screened reference as a target.
2. **Update the analysis** with patterns that are new. Rules stay general and in neutral words; never copy a
   reference's wording into code, tests or rule text.
3. **Measure:** `python -m tests.eval.krea_references quality-artifacts/tasks/krea-reference/prompts.md <run folders>`.
   It shows shape only (length, opening, age, light, realism tail, owned body parts); the prompts decide.
4. **Run one owner idea** (their words, in the git-ignored `quality.json`): one seed, 10 images, Krea 2, the owner's
   NSFW setting. GPU runs need the owner's approval for this task (`AGENTS.md`); `python -m tests.quality --no-open`
   with `QUALITY_NO_PAUSE=1`.
5. **Read every prompt** of both sides against the references, then give the owner a short status: what is better,
   what is worse, the next fix.
6. **Change only `krea.py`** (and its tests): general behaviour, never a fix for one idea or one word. Scan the diff
   with the app's own filter (`safety.adult_text`, `safety.explicit_text`) for wording in code; run
   `python -m unittest discover -s tests/unit/dataset -t .`.
7. **Repeat** until the verdict is Better and reading agrees on at least two different ideas on the same code, or the
   owner says stop. Never call a change better without a Better verdict (`AGENTS.md`).
8. **Record the round** in `lessons.md`: the change, the run folder, the verdict, what reading found.

## Lessons so far (keep them; details in lessons.md)

- One model answer per image beats a scene writer plus a rewriter: faster and no drift.
- A dealt hint is always used: an object colour made the writer invent props; a dealt pose that implies a side
  clashes with the dealt camera side.
- A general word in the idea must become one concrete thing; never echo the idea's sentence.
- Every body part with its owner's possessive; in a solo set every body part is that person's.
- Understanding's labels ("person", "couple 1") and its object characters (body parts) mislead the writer: pass the
  idea's words for one person, labels only to tell several apart, and drop body-part characters.
- Two or more people: one main person in full, partners framed around them (cut by the frame, first-person view,
  faces out of frame), every contact said with its owner.
