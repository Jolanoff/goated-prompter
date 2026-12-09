---
name: krea-reference-loop
description: Use when the owner gives new Krea 2 reference prompts (pasted in chat or in quality-artifacts/tasks/krea-reference/prompts.md) or asks to improve Dataset's Krea 2 prompts from references. Screens the references, updates the analysis, measures the gap, runs the owner's ideas and improves the Krea 2 target folder goated_prompter/targets/krea2/ round by round until the prompts match or the owner says stop.
---

# Krea reference loop

Dataset writes Krea 2 prompts through the Krea 2 target folder, `goated_prompter/targets/krea2/`: code deals each
image's choices (`choices.py`: kind of photo and its finish, camera, position, light, expression, framing of partners,
background, each person's age, build, skin detail and clothing; `dataset.py` deals them) and one call per image writes
the prompt under `rules.py`'s `KREA_RULES`. Two to four people of an adult set are placed from the whole-body
placements shared by every target (`goated_prompter/targets/shared/`). This loop improves that folder from the owner's
reference prompts. Read `AGENTS.md` and the project workflow skill first; their boundaries hold.

## Files

| File | Tracked | What |
| --- | --- | --- |
| `quality-artifacts/tasks/krea-reference/prompts.md` | no | The owner's references, one block per prompt (`Idea:` optional, `Prompt:`). A block that starts with `SKIP <reason>` is screened out. |
| `quality-artifacts/tasks/krea-reference/ledger.md` | no | What arrived when, how many, which were screened out and why. |
| `quality-artifacts/tasks/krea-reference/analysis-solo.md`, `analysis-group.md` | no | What the good references do: shape, order, framing, contacts. |
| `quality-artifacts/tasks/krea-reference/analysis-official.md` | no | What Krea's official docs and the owner's guide say: no negation, close-up bias, grounded poses. Read it first. |
| `quality-artifacts/tasks/krea-reference/lessons.md` | no | Every change tried: the run folder, the verdict, what reading the prompts found. Read it before changing anything. |
| `goated_prompter/targets/krea2/` | yes | The Krea 2 target (owner's rule: one folder per model): `choices.py`, `rules.py`, `dataset.py`. |
| `goated_prompter/targets/shared/` | yes | Placements, their pick call and dealing, shared by every target. |
| `tests/unit/targets/test_krea2.py`, `test_placements.py` | yes | Their scripted tests. |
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
   NSFW setting. GPU runs have no count and need no question unless the GPU is busy (`AGENTS.md`); `python -m tests.quality --no-open`
   with `QUALITY_NO_PAUSE=1`.
5. **Read every prompt** of both sides against the references, then give the owner a short status: what is better,
   what is worse, the next fix.
6. **Change only `targets/krea2/`** (and `targets/shared/` for placements, with their tests): general behaviour, never
   a fix for one idea or one word. Scan the diff with the app's own filter (`safety.adult_text`,
   `safety.explicit_text`) for wording in code; run `python -m unittest discover -s tests/unit/targets -t .` and
   `python -m unittest discover -s tests/unit/dataset -t .`.
7. **Repeat** until the verdict is Better and reading agrees on at least two different ideas on the same code, or the
   owner says stop. Never call a change better without a Better verdict (`AGENTS.md`).
   **No regressions (owner's rule):** a fix is done only when the earlier ideas it can reach still read right, not
   just the idea that showed the problem. Keep a regression set of the owner's ideas (a solo idea, a two-person idea,
   a woman-led three-person idea, a seated or bound idea, a group of four) and run the ones the change touches. Prefer
   fixing dealt words or adding a code check over adding a rule sentence: rule text reaches every image.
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
- Each kind of photo has its own finish (grain, flash exposure, depth of field, what is sharp), dealt with it; a light
  is dealt as what it does and the place gives its source; a capture that fixes the height or the light sets it in code.
- A first-person image names its viewer in code (first_person): that person keeps only what the frame shows of them.
- What the idea says that a placement would override is carried by code: the idea's things as an image field, a
  bound person marked and their resting hands dropped from their placement.
- Partners are short: no eye colour, an age only when the framing shows their face, no face direction when it hides it.
- Owner's rules (2026-12-09): never blood or injuries, never the other gender's anatomy, never clothes in an adult set,
  each unless the request asks for it (dealt NOTHING; `prompts.injury_problem`/`anatomy_problem`, then the sentence is
  dropped). Stated ages and the user's Rules win over dealt choices; a rule's options are dealt one per image.
- Groups are shot close and never fitted whole into the frame or placed on a side of it: Krea 2 draws distance shots
  poorly and frame positions made stiff, posed bodies.
- Owner's rules: a prompt over the word target is fine when it is good; a place the idea names is that place in every
  image (its obvious features repeating is right); acts of four or more people wait for the owner's references of them.

## MISTAKES MADE - DO NOT REPEAT

- Judged rendered sets by pose and called them good while no image showed the act itself (owner, 2026-12-09: not one
  of ~200 renders showed it). Same-seed A/B renders showed why: the act said mid-prompt in soft words and riders seen
  from the side never show it; said in the opening sentence with the
  entering part deep inside and clearly visible, and seen from the side that faces the joining (a rider from behind
  and low, a rider facing away or on a lap facing the camera from the front and low, a pair from behind from the side
  or three-quarter behind at hip height), it showed in nearly every image. Check: read every image for the joining
  itself, not the pose; every placed opening names the act (dataset.opening_problem retries); a placement's views
  face its joining (placements.VIEWS, OWN_HEIGHT); test a new placement with a same-seed render before dealing it.
- Judged images from the contact sheet: the owner found the entering part lying outside the body or entering at the
  wrong place, a man drawn with a woman's anatomy, an extra leg and a third man in a pair, all of which I had passed.
  Also the entered man's own genitals missing or hanging from the front of a thigh (owner's crops, 2026-12-10). Check: crop
  every image around where the bodies join and read it at full size; a man entered must show his own genitals in the
  right place (name them in the prompt), the entering part must be attached to its owner's body and inside the right
  opening, and the image must have exactly the dealt number of people and limbs.
- Kept study renders only under quality-artifacts and let the app keep none: the owner never saw them, and the owner's
  workflow ends in a preview node that lists its frames under its own key, which the app did not read. Check: every
  render goes through comfyui_renders.keep_images into ComfyUI's output/goated-prompter with its prompt beside it.
- Tried "a nostalgic expired-film snapshot" after instant film drew a print border: it drew a rounded border three
  times. Check: no capture that names film stock aging, prints or vignettes; render a new capture before dealing it.

- Judged sets by prompts alone for a whole day: rendering them (ComfyUI, the owner's Krea2Main workflow, script in the
  session scratchpad pattern: with_prompts + with_aspect, keep the workflow's own seeds, free ComfyUI after) showed
  embraces where prompts read as sex. Check: render every set that changes poses, read each image against its prompt,
  log it under renders/ in lessons.md. What the images taught: lying placements need a camera from above; one face
  to the camera (partners look at the main person); bodies only pressed together, a lap with arms around the neck
  and faces together render as hugs; the position's everyday name (from the pick, added by code after the opening
  sentence: krea_finish) and "inside up to its base" make the act show; the one entered is the main person; a woman
  never enters (pick.turned); places with toys never in adult sets. Man-and-woman renders far better than two men.

- Judged poses by reading prompts only: the owner's images showed bodies knotted from near the floor, a pair from behind
  standing side by side from a high angle, and first-person views of riders and of someone held against a wall drawn
  wrong. Check: placed images use PLACED_HEIGHTS, first-person only for meetings from behind or by mouth, and ask the
  owner for the images (ComfyUI output) when a set is judged on poses.

- Took "the request mentions clothing" as "dress them": Understanding filed the owner's rule "naked" under clothing and
  every image got a garment. Check: words saying nobody is dressed never ask for clothing (asks_clothing), and a fix is
  tested with the owner's exact app settings (rules, triggers, length, capture), not only the bare idea.

- Sent framing texts that named what is outside the picture ("the others' heads out of it", "reaching in from its
  bottom edge"): the writer copied them, and the owner had said many times a prompt names only what is in the picture.
  Krea 2 Turbo has no negative prompt (CFG 1): naming a thing, even to say it is absent, puts it in. Check: nothing the
  writer gets mentions the frame or an absent thing; partners get a positive "seen" list (choices.SEEN). Study
  analysis-official.md (Krea's own expansion prompt) before changing the writer.

- Asked the writer for "a plain adjective for size, their state, a colour": every prompt said "large, thick, tan".
  Asked for "one detail", every prompt said "thick". Check: a word the writer must vary is dealt per image
  (GENITAL_DETAILS), with "no describing word" dealt often.
- Read a rule's options only through Understanding's acts: it filed them under what varies, and the pick never saw
  them (a mouth option on placements from behind). Check: the first rule with options goes to the pick when no act
  names them (act_options).
- Trusted the label's first character to tell a name: "22 yo man" starts with a digit and got no looks. Check: only a
  capital marks a name (request.varied_labels).

- Dealt a solo position to the main person of a group and let the writer place the partners: the owner's test got
  impossible bodies (a partner pressed against the back of someone lying on it). Check: every person of a group image
  is placed by one whole placement from `PLACEMENTS` picked for the act; a new group shape gets a new checked placement,
  never a rule asking the writer to make it possible.
- Judged a group set only by its verdict: Better still had an impossible placement. Check: read every group prompt
  for where each body is and whether each contact can happen from there.
- Gave the writer a short "moment" from the pick call and placements in body geometry only: the act vanished (soft
  moments, geometry copied word for word). Check: each placement names where bodies meet, and the writer writes the
  act only there; a person with no meeting uses hands.
- Wrote "astride" without saying who receives: the writer had the one on top do the entering. Check: the meeting is
  said by the one beneath ("A entering B from below").
- Put labels into placement texts: the writer copied the numbered labels and every copy cost a retry. Check: other people in a
  placement text are named by their look anchor (prompts.name_people).
- Pushed act naming with rules alone ("never write the meeting's own words"): the writer still copied the neutral
  placement words. This model copies what it is given, so give it words whose copy is the act. Check: meetings are
  dealt as a list of directed acts ("B entering A from behind", "A entering B from below" said by the one beneath);
  a meeting that already reads as a whole sentence is copied as it is.
- Left a person's gender open and let the writer choose per image: it mixed bodies that cannot go together. Check: the
  group rule gives an unstated person the gender their meetings need, kept for every part of their body.
- Put example words in rule text ("for a phone photo: real phone photo quality ...", "their size and state",
  "looking at the others"): the writer copied them into every prompt, even where they were wrong ("which is his size").
  Check: rule text never holds a phrase that reads as finished prompt words; words that belong in a prompt are dealt
  per image, where they are true.
- Dealt a choice with a condition inside it ("a selfie in a mirror where the place has one"): the writer took the
  mirror on an open field. Check: a dealt text is true wherever it is dealt; code decides conditions or leaves them out.
- Asked the pick model three times to read genders from the idea's words: it ignored the rule each time. Check: what
  code can read (several of a part only one sex has; who enters someone in the chosen placements) is decided in code.
  The owner's rule: genders the idea leaves open are low priority; the idea can state them.
- Explained a meeting's wording in rule text ("someone holding another in one hand has that hand wrapped around ..."):
  the writer mixed that hand up with other hands and gave a woman male genitals. Check: fix a meeting by its own
  dealt words (deal._meeting), never by a sentence about it in the rules; an anatomy slip the rules cannot stop gets a
  code check with one retry (prompts.anatomy_problem), which lets through what the request itself asks for.
- Dealt clothing and expressions without the act: "underwear on" on someone being entered, a calm gaze mid-act, a grin
  on a busy mouth. Check: deal_placements says whose body below the waist and whose mouth the act uses; clothing and
  expression are dealt from it.
- Dealt neutral stand-ins for a man's parts ("entering his backside", "his own genitals", "entering his mouth"): the
  writer copied them, and Krea drew kisses, a woman's anatomy on a man and no act (m/m 3/10, by mouth ~1/10). For a
  woman "entering" reads as her genitals; a man's body has no default, and every m/m reference names the part entered
  by its anatomical word. Check: prove the exact act wording per act and position with hand renders on 3 seeds first
  (analysis-male.md has the references' wording), then guide the writer to it with neutral rules (rules.KREA_ROLES,
  KREA_MAN_ENTERED) and neutral dealt data (roles, cameras); read a written set before rendering it.
- Changed wording the owner had approved because of a hedged remark ("maybe problem is image not goated prompter"):
  both new versions looked worse to the owner. Check: approved wording changes only on a clear request; when a remark
  is hedged, show the options side by side and let the owner pick before testing replacements.
- Put proven explicit act wording into code twice (acts.py, then the placements) after the owner had allowed it once:
  the owner's rule is "never hard code explicit language; only guide the LLM". Check: code, rules, comments and tests
  hold neutral words only (a test scans every target file with safety.names_genitals); dealt data is neutral (roles,
  cameras); the writer writes every explicit word, guided by neutral rules such as KREA_ROLES.
- Built a separate path for two men (a "men" block per placement with its own roles, pose lines and cameras, a men-only
  rule, men-only code) instead of one placement set; owner: "hardcoding af ... make it scalable". Check: a new body or
  gender case is data on the shared placement: gender slots ({noun}, {his}, {A:his}) filled by placements.worded, an
  "entered" list per placement and per camera for who it is proven for (placements.fits), one meeting form and one
  rule with at most one added line per body. Never a parallel block, rule or code path per gender.
- Named people by role without checking where character triggers go: the trigger went on the other man in 10/10
  (prompts._named took the first "the ... man", with roles the partner; now DatasetTarget.names gives the roles).
  Check: whenever how people are named changes, read where every trigger landed in a written set first.
