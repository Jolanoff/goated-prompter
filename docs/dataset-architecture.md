# Dataset architecture

Dataset writes prompts, not images. One run turns one request into 1–25 final prompts in three steps, each owned by
one part of `goated_prompter/features/dataset/v2/`:

| Step | What happens | Model calls |
| --- | --- | --- |
| 1. [Understanding](#understanding) (`understanding.py`) | Reads the request into a brief: who appears, what they do, where, what stays the same, how close the camera may be. | 1, asked again once when the answer is invalid |
| 2. [Scenes](#scenes) (`scenes/`) | Code deals every image its place, looks, camera and vocabulary entries from the run's seed, with no model call; for two or more people without an Actions & Poses pack, one short call plans the [staging](#staging) dealt to each image; the scene writer turns them into one scene per image (people, act, positions, extras, space, camera). | staging: 1 (one retry); scenes: 1 per batch of up to 10 images, up to 3 rounds for the images still missing |
| 3. [Prompts](#prompts) (`prompts.py`) | The Builder writes each scene as a final prompt in the target model's format; code places the triggers. | 1 per image, asked again once for a leftover label or a lost number |

A Krea 2 set takes a shorter way ([Direct sets](#direct-sets)): no scene writer and no staging, what each image was dealt
goes straight into the one call that writes its prompt.

**Generate** runs all three without stopping: the tab confirms the understood request on its own, and a single-use
ticket (`tickets.py`) binds the run to exactly the request Understanding read. There is no review step. **Generate
scenes only** stops after step 2. Nothing is saved to disk (see [Runs](#runs)).

The rest of this page goes part by part. In the order a run uses them: [Understanding](#understanding),
[Consistency](#consistency), [Triggers](#triggers), [Vocabulary](#vocabulary) and its [engine](#vocabulary-engine),
[Places](#places), [Spatial relations](#spatial-relations), [Requested details](#requested-details), [Looks](#looks),
[Cameras](#cameras), [Scenes](#scenes), [Direct sets](#direct-sets), [Prompts](#prompts) and [Seeds](#seeds). [Owners](#owners) says which file
owns what.

This is the only Dataset workflow; the
earlier pipeline (ideas with scenes, per-scene actions, Continue, saved scene plans, durable
checkpoints, recent-idea history and the old private vocabulary file) has been retired.
Its files under `data/` are not read, changed or deleted; old fields in a saved Dataset draft
are dropped when the draft loads.

## Runs

Each requested image keeps its slot number through every stage. A run lives only in its job's result: each scene
is published as soon as it is written (stage `writing_scenes`), then each final prompt as it is written. Nothing is
saved to disk; the user copies, downloads or exports what to keep. Reload recovery, scene editing, per-image
regeneration and continuing a scenes-only run are not implemented.

## Vocabulary

Vocabulary (`features/vocabulary/catalog.py`): `vocabulary/core/scene_category_registry.json` is the source of
truth for the categories and their folders; `category_definitions.json` says what each means and
`prompt_instructions.json` what the scene writer is told about it. A pack is one JSON file in a registered folder,
exactly `{"name", "category", "entries": [texts]}`; its id is `<folder>/<file>`. Imported packs live in
`data/vocabulary/<folder>/<file>.json` with id `data/<folder>/<file>` (`POST /api/vocabulary/import` with
`{"filename", "content"}` checks one and saves it in its category's folder, replacing an earlier import of that file).
Each file is read on its own: one that cannot be read is reported with its reason and the others still load.
`GET /api/vocabulary/catalog` returns categories, packs and problems. Adding a category is one entry in each Core file
plus its folder. Packs carry no compatibility data. Instead of `entries` a pack may hold `groups`:
`[{"group", "words": [up to MAX_WORDS], "entries", "worlds"?, "shapes"?, "adult_default"?}]` (worlds from
`options.dataset.WORLDS`, every world when none; shapes from `options.dataset.SHAPES`, every image shape when none), each entry in one group only; the pack's entries are all its groups' entries. A pack may give `"words"`: the words a
request uses for the whole pack (its name counts as one), which choose Actions & Poses packs for a Direct set
([Direct sets](#direct-sets)). A built-in pack may be `"always": true`: it is
loaded for every run, selected or not (`always_on`). The always-on packs are the places of `vocabulary/Spaces/`
(Everyday-Places, Fantasy-Places, Outer-Space, Backdrops, Fun-and-Creative-Places: groups of 20 to 50, each group's
places fitting every one of its words), the looks of `vocabulary/Subjects/` (Female and Male, one group each,
named `female` and `male`) and the cameras of `vocabulary/Camera & Composition/Camera.json` (groups by the body
positions they show clearly).

### Vocabulary engine

Vocabulary engine (`features/vocabulary/`), shared by every category, Spaces first; each part has one job.
Understanding (the brief) says what a request asks for and allows; retrieval finds the entries a text names; selection
chooses the set; a category's owner only says which texts are searched and how its entries go with another
category's.
- `embeddings.py`: a small embedding model (`local_llama_cpp.embedding_model_path`, bge-small-en-v1.5) run by its own
  llama-server on the CPU (`backends/llama_cpp_process.py LlamaCppEmbedder`), apart from the generation model, started
  only when a search needs it and stopped when the scenes are written. Entry and group texts are embedded once and
  cached by their text in `data/cache/vocabulary-embeddings.json` (per model); a run's queries are embedded together.
  Without it, or when it fails, words still work.
- `retrieval.py`: `groups_of` indexes a category's selected packs, then its always-on packs (a plain pack's entries
  are each a group named by the entry). `match` returns the groups a text names, or none: exact words decide when they
  explain every content word of the text ("water" inside "water aquarium" does not count); a match that leaves words
  unexplained stays only when meaning also rates its group at least `MATCH_AGREE` ("sports hall" is not the
  corridor's "hall", "a cozy bedroom" is a bedroom); without exact words, the one group that stands out from all the others
  (`relevance` at least `MATCH_Z` and `MATCH_LEAD` above the next). Found groups keep only the entries the text points to: their name, or details the
  group's words do not explain, by meaning (`narrowed`, `NARROW_Z`: "a rainy street", "a white background"). A weak
  match is never forced. Entries made of parts (`entry_parts`: "copper red hair with blue eyes and fair skin" is hair,
  eyes and skin, each named by its last word) are searched part by part (`requested_parts`): what a text asks of a part
  fixes that part ("ginger": the hair, "green eyes": the eyes) and every other part stays free, word for word within
  one part ("dark skin" is "dark umber skin", not "dark brown eyes"), in any form of a word (`word_stem`: freckles,
  freckled), a word that starts with one a part says read as it ("redhead": red). What no part holds, contradicts a
  detail before it in the same part, or needs a part no entry has beside the fixed ones (a beard beside hair) is
  returned in the text's own words ("tall", "sleeve tattoos"). `fit_scores` says how
  well entries go with another category's entry; `telling_words` gives each entry the words that tell it apart.
- `selection.py`: `diverse_order` puts groups in an order where each next one is unlike those before it, `deal_spread`
  deals a set across them (no entry repeats before all have been dealt, a group whose entries are used up is passed
  over), `deal_composed` deals entries made of parts with the fixed parts dealt into them and every other part varying
  with the dealt entry, and `pair` moves dealt entries between images so each goes with the other category's entry on its image
  through the category's own fit (the same entries, only swapped).

## What code deals to each image

Before the scene writer runs, code decides each image's place, the people's looks and details, and the camera, from
the brief, the built-in always-on packs (or the user's own packs of that category) and the run's seed, with no model
call. The writer is handed them instead of inventing them.

### Places

Places (`v2/scenes/places.py`): when the place is free, or kept by the user's words, every image is dealt one place
the scene must use (`place_plan`, no model call). A named place is authoritative: the request's place words without
its setting ("in his room in space": "in his room", setting "in space") are matched among the groups of the request's
world, or of every world when a setting carries it; a place in no catalog uses its setting's group, then Understanding's ideas,
which for a named place are only that place or its kinds (words that were never a place, a time of day kept as one,
still find places; a place missing from the catalog still finds none); with nothing, nothing is dealt and the writer
follows the words. Place words that point to some of a group's places (a white background) stay that specific; a place named
broadly is widened by its ideas' groups that are close in meaning to the one it names
(`related`: closer than the other groups by `RELATED_Z`; nothing without embeddings). The setting goes to every image
with its place. No place named: the
user's selected Spaces packs when there are any; else the groups Understanding's ideas name (6 to 8 places, obvious and
less expected, over the kinds of place the request fits), each idea matched among the groups of the request's world,
with the `adult_default` groups first for an adult request. Retrieval adds no place on its own: what a request allows
is Understanding's judgement; an idea no group answers adds nothing. A place the request needs is never traded for
variety: when the search for a named place finds places that say its own noun ("a library"), only those are dealt
(`the_place_named`: a reading room, never a cafe the ideas widened to), and every pool keeps only the places that
suit what the request does there (`fitting`): close to one of Understanding's ideas (`IDEA_Z`) and not far from the
kept action (`ACT_Z`), judged only on pools of `FIT_POOL` places or more, so a whole group an idea or a name finds
("old town", "in space") loses only its entries far from the act. An idea can place the act outside a thing, as a
relation does ("near a station", `OUTSIDE`): it never finds that thing's own places, and a group the request's place
words found is left out when an idea puts the act outside it and none inside it (`outside_of_ideas`); with nothing
left, nothing is dealt and the writer follows the words. The groups go in `diverse_order`, the set is
dealt across them (a locked place is one for every image), and the dealt places are paired with the dealt Actions &
Poses entries (`pair` with `fit_scores`). Each image in IMAGES carries its `place` (and `setting`), the writer gets
`PLACE_RULE`, Spaces suggestions are dropped, and a scene whose space has none of its place's telling words is asked
again to build it there and keep its act (`place_problems`). With nothing found, or guided scenes, nothing is dealt
and the writer chooses as before. `python -m tests.eval.places` measures this on labelled cases
(`tests/eval/cases/places.json`, and `places_heldout.json`, never used to tune a setting), with Understanding's ideas
captured once by `python -m tests.eval.capture_ideas`.

### Spatial relations

Spatial relations (`places.py`, brief version 19): Understanding lists every spatial relation the request gives, nested
ones too, each subject, relation and anchor in the request's own words and whether the anchor holds the subject
(`places.relations`; "a woman on a bench in front of a fountain in a park": on the bench and in the park hold her, the
fountain does not). Code keeps a relation only when its words are in the request. With relations, Places keeps the
anchors apart from the environment it deals (`_related_plan`): the groups an anchor the subjects are outside of names
whole (`_anchor_groups`: "a castle" is the castle, "the kitchen table" only a thing of the kitchen) are left out of
every search, and its own words, like every relation's words, are taken out of every text searched (`_without_anchors`).
The place is the anchors that hold the subjects and are held by none themselves ("under an oak tree in a meadow": the
meadow), else the request's own place words left after that, else the setting, the user's selected Spaces packs or
the ideas, which for an anchor they are outside of are places it is seen from. A place that holds them is never
widened by others ("in a park" is no backyard); with nothing compatible, nothing is dealt, so a relation is never given
up for variety. Every image carries the whole arrangement in the request's words (`arrangement`) and the writer gets
`ARRANGEMENT_RULE`: every relation kept together, an anchor the subjects are outside of standing in the image on the
side the relation names, a dealt place never replacing an anchor. Limit: an anchor whose own catalog group is the
places beside it (a river's banks) is left out with that group, so the environment is a neighbouring one with the
anchor added. `python -m tests.eval.place_relations` measures relations kept, relevance, variety and time on
`tests/eval/cases/place_relations.json` and `place_relations_heldout.json` against the same briefs without relations,
with Understanding captured once (`--capture`).

### Requested details

Requested details (`v2/scenes/looks.py`): every character's `appearance` (Understanding: the request's own words about
how that person looks: an age, hair, eyes, skin, a beard, tattoos, a piercing) holds in every image, whatever the
vocabulary, known characters and guided scenes included. What no dealt look holds goes with every image as that
person's `details` (`requested_details`, `DETAILS_RULE`), and code adds a detail a scene leaves out (none of its words on
that person or in its extras) to the extras in the request's own words (`with_details`, after the copied-props check;
a writer asked again three times still left a beard out). A person gets nothing the request and their look do not
give (no scars, wounds or tattoos of the writer's own).

### Looks

Looks (`v2/scenes/looks.py`): every character whose looks vary (`varied_labels`: not known, triggered, named or held
by a locked subject) is dealt a look in every image from the built-in looks (`look_groups`: the always-on Subjects
groups), with no model call (`deal_looks`). A human's come from the groups made for people, `female` in
`Subjects/Female` and `male` in `Subjects/Male`; any other character's from the `Subjects/Non-Human` groups of its kind
(the group key `kinds`) whose words its label and description say ("a black cat": fur), else the one meaning picks
out, else the only one of its kind; none fits, none is dealt (a talking teapot). A non-human look is a covering colour,
its texture or markings, eyes or lights and a build; the request fixes the parts it names ("black") and the others are
dealt anew, and the writer describes it in the non-human fields (`covering`, `build`, `features`, `expression`), never
in human ones. A look is a hair style and colour, eyes and skin tone: a base that keeps the set's people apart. A
person's stated sex finds their group by the group's words (`exact_search`); a person of unstated sex gets looks of
either. Their label and appearance fix only the parts of a look they name (`requested_parts`: "redhead", "brunette",
"freckles", "blue-eyed") and every other part varies (`deal_composed`): a ginger man with green eyes gets ginger hair
and green eyes in every image with different hairstyles, eye shapes and skin, where whole looks gave him one look
throughout. No look is dealt again before all have been, and the people of one image get different looks. Looks are
not searched by meaning: their words are too much alike for it ("a tall woman" ranks a blonde look first). Each image
in IMAGES carries its `looks` (`{label: look}`) and the writer gets `LOOK_RULE`: it keeps the look's colours and
hairstyle and describes the person as before; build follows the request or is chosen anew for every image, and a
character with no look (an animal) still varies. A scene whose person's skin, hair and eyes have none of the look's
telling words or the request's own words is asked again (`look_problems`, `look_words`). With the user's own Subjects
packs selected, or guided scenes, no look is dealt and the writer chooses as before.

### Cameras

Cameras (`v2/scenes/camera.py`): every image is dealt one whole camera from the built-in cameras (`camera_groups`: the
always-on Camera & Composition pack), with no model call of its own (`deal_cameras`). A camera is "<shot> with <angle>
and <view>" ("medium long shot with eye-level angle and three-quarter view"), written so its parts go together; its
group names the body positions it shows clearly and may list the image shapes it fits (`shapes`). Shot sizes are named
for any subject, people, animals, creatures, objects or places (`SHOT_SIZES`: extreme wide and wide shots keep the
surroundings, a full shot every subject whole, medium long and medium shots their main part, a close-up a face or one
detail; for a person they show full body, head to knees, head to hips and head and shoulders). Per image: only groups
that fit the aspect ratio's shape (`in_shape`; a lying body is never seen from the side at full length in a tall
image); only cameras inside the brief's `framing` (Understanding, `framed`): shots no nearer than `tightest`
(everyone and everything the request names, what they do and touch and where they are relative to each other stay in
view) and no farther than `widest` (what matters most, the act, interaction, arrangement or detail, still large enough
to read at this image shape for as many and as big subjects as there are), and views that see the subjects from the
side they face (`facing`, `VIEW_FACINGS`: a row posing for the viewer is never seen along the row); every shot also
shows every body part the request asks to show (`required_frame`; what is worn on a body part, shoes on the feet,
names it too) and, with a known character or things the request keeps (its kept objects), at least head to hips;
an anchor the subjects are outside of (a relation whose `within` is false) keeps every shot no nearer than "whole"
(`camera_limits`: these narrow Understanding's range, never widen it).
When no camera fits, the widest bound opens first, then the facing; then the groups whose words the image's dealt pose (or the request's action) says (`exact_search`), else those
the request's words about the people say ("a team"), else the groups for any pose (not by meaning, like looks: the
groups are too much alike for it). A close-up stays when faces or one detail carry the request; a wide shot is dealt
when its arrangement needs the surroundings and a distant one never shrinks the act; nothing depends on the cast's
size. The request's camera words fix the
parts they name (`requested_parts`: "low angle", "side view", "close-up"), before the framing and facing, and every other part
varies; whole cameras that already hold the fixed parts come first (the suiting groups', else the any-pose ones', else
any group's), and only when none does is a part put into the dealt ones (`deal_composed`). A kept camera whose words
fix no part and name no body part ("from behind") is the request's own: none is dealt. Images that lead to the same
groups share one deal over those groups split by how much of a subject the shot shows (`deal_spread`), so a set
spreads over cameras and from far to close; a locked camera is one camera for every image. Groups that hold fewer
cameras than the images they serve also take the cameras for any pose, which fit every pose (a range of one shot size
leaves two full shots per group). Each image in IMAGES
carries its `camera`, the writer gets `CAMERA_RULE` (keep the shot, height and side; what each shot size shows; keep
everyone and everything the request needs in view; the request's own camera words first) and no check asks a scene
again for it. A known character's dealt frame is the dealt shot's (`camera_frames`). With the user's own Camera &
Composition packs selected, or guided scenes, no camera is dealt and the packs stay suggestions as before.

### Staging

Staging (`v2/scenes/staging.py`): with two or more people, invented scenes, no Actions & Poses entry dealt and an action
the request does not lock, one short model call (`dataset_v2:staging`, after the cameras are dealt) asks for `VARIANTS`
(6) different moments of exactly the request's act by exactly its people (a dip, a turn under the arm, passing a dish),
each with the bodies placed for that moment, so moments differ in supports and limbs and never only in their names (a
live dance set staged without moments kept every pair standing while its scenes wrote dips and spins). Under a strict
schema every arrangement has its `moment` and every person a `pose` (the shape of their body in that moment, in words:
the support list alone cannot say "dipped backwards, one leg out") and a support (`SUPPORTS`: standing, sitting, kneeling upright, lying on the back, on all fours, …), a side (left, centre,
right) and depth (front, level, back) in the frame, a facing (the camera, away, left, right or toward another person by
label) and what their hands do; people stand side by side ("level") unless the moment truly puts one nearer the camera.
Code keeps only complete arrangements with a moment no earlier one has, in which no two people share both side and
depth, deals them across the images in a seeded order with no repeat before every one is used, and mirrors left and
right (places, pose, facing and hands) on every second image, an arrangement that comes round again coming back the
other way (`deal_staging`; a live set put the same person on the left in every image). Depth reaches the writer
against the camera ("nearer the camera"), never against another person. Each image in IMAGES carries its
`staging` (`moment` and `people`) and the writer gets `STAGING_RULE`: the actions say the request's act at that moment,
each position keeps its person's support, place, facing and hands, adapted only where the place, the camera or the act
cannot hold them, and who does what to whom never changes. One retry names
the problem; with nothing usable, nothing is dealt and the writer places the people as before. The staging an image was
built from is kept with the run's dealt entries. This is the grammar measured to keep people apart in Krea 2 and Anima
frames (one place per person, every limb with its owner), planned by the model once per run instead of written into
vocabulary packs; a selected Actions & Poses pack still takes precedence.

## Choosing packs

### Selection

Selection: the Dataset tab's Vocabulary Library selects packs by hand (search, category filter, preview,
Apply/Cancel); the selected ids are the draft's `vocabulary_packs`, saved with the other Dataset settings. They are
not part of the approval ticket's signature, so changing them needs no new Understanding (groups it judged in a pack
that is no longer selected are ignored, and the request's words decide). Confirm checks them against the
catalog. Vocabulary is used only when scenes are invented (source `random`); with the user's own scene ideas
(`guided`) no vocabulary is sent and the selection is ignored.

### Pack tags

Pack tags (`v2/pack_tags.py`): a pack can also be tagged in the request as `[Pack name]` (or its file name, compared
like a slot), and one group of it as `[Pack name: group name]`. While a tag is typed, a list opens under the request
(`TagPicker.jsx`, its content from `packTags.js`): the user's own or the built-in packs by category, or the best matches
of both for what is typed, with the open pack's groups beside them. The request keeps the focus and the keys. Under the
field, every tag says what it gets (`tagShares`): the number of images for poses and places, which packs share evenly, or
that it may be left out because its acts are made for another number of people than the other tags'.

- What is tagged is all its category deals: the library's packs of that category, the always-on ones and the request's
  other words choose nothing there. Tags are kept in `vocabulary_packs` as `<pack id>#` or `<pack id>#<group>`, and
  `catalog.with_parts` gives the run a pack for each.
- The images are divided evenly over the packs the user chose, tagged or selected, the rest going to random ones
  (`selection.deal_shares`); each pack spreads its share over its own groups. Actions & Poses entries still have to fit
  the set's one cast, so packs made for different numbers of people do not all take part.
- Understanding and Confirm read the request with each tag replaced by its category's `tag_words`
  (`vocabulary/core/category_definitions.json`, such as "a place"). Tagged acts differ from image to image, so the
  request says nothing of them (`understanding.ACT_TAGGED`; an act the user writes beside a tag is kept, with who it is
  done to): each prompt says its own entry's act, no act lines are asked for, and each place is paired with the act and its group's name. A request that names
  nobody gets the number of people the acts are made for.
- A request of tags alone is told in the packs' own words instead: the number of people its acts are made for, each name
  and the first sentence of the pack's description (its first entries without one), without the entries' letters. The
  rest of a description is notes for the writer, sent with the entries.
- A tag that names no pack or group stops the run with a message.

### Pack search

The Vocabulary tab, the Vocabulary Library and the request's suggestions share one ranked search
(`frontend/src/features/vocabulary/packSearch.js`). Each word of the query gives a pack 2 points for its own name and tags, 1
for its groups' and half for its description, category and entries; the points add up, and a word few packs say counts for
more. A word is found in any form, while it is typed, inside a longer word, written apart or as one, and, when nothing says
it, with a typing mistake. Packs that answer much less than the best one does are left out.

## Triggers

Triggers (`v2/triggers.py`): the draft holds a list of up to 20 triggers, each `{text, kind, expand, start}`:
its type (character, style, outfit, object, other), whether code places its exact text (`off`), the model writes its
meaning (`on`) or both, and whether it goes first. Only the user knows what a token stands for, so nothing guesses it. A draft or brief from before the list reads its one trigger as an exact "other"
trigger.

## Understanding

Understanding (brief version 20) records everyone who appears (`characters`: each person, animal, creature, robot or
named character, even when the request is mostly about what they do or where they are; none for an object, product,
place or style on its own, and objects on display are no characters), and code derives the path from that list and
the NSFW switch, so the model never judges whether "characters are the point" (it listed no one for a man reading in a
cafe, a chef or a cat; `python -m tests.eval.understanding_cast` runs requests of every kind of cast). Each character
has a `kind` (human, animal, creature, robot, or an object that acts as a character) apart from its `gender` (male,
female or "" for unstated; any kind may have one: a male cat is an animal), and non-humans keep their description in
`custom`. A sex is kept only with evidence that belongs to that character (`stated`): request words that name it or
describe it ("a woman", "her father", "a woman doctor", "a male cat"; never through another character's possessive),
a pronoun when it is the only character, or a gendered possessive right before the one other character's word ("a
knight and his horse"); else, for a known character, the sex its published work gives it (`known_gender`), the
request's own words first ("a female Kirito"); else "". The words that state a sex are defined once
(`GENDER_NOUNS`, `GENDER_PRONOUNS`). A human of unstated sex never keeps a label that states one ("person 1"), and
pronouns follow the sex ("it" kept for a non-human that is called so). `is_human` and `stated_gender` are the one test
every owner reads (Looks, count tags, how people are named); briefs before version 20 read gender "custom" as not
human. `python -m tests.eval.cast_classification` measures this on labelled requests with Understanding run live. It also records the participant count, stated
attributes, the central activity, what stays fixed and what varies, each character's `appearance` (the request's own words about how that
person looks, kept only where the user wrote them), plus `places`: the user's words for what surrounds the place
(`setting`, never an anchor the subjects are only placed next to), the `world` of the surroundings, always 6 to 8
`ideas` of where it can happen with every relation kept (for a named place, only that place or its kinds; for an
anchor the subjects are outside of, places it is seen from) and its spatial `relations` (Spatial relations, above),
and the `framing` every image's camera stays in: `tightest` and `widest` steps
(`options.dataset.FRAMINGS`: surroundings, whole, partial, close; the nearest that keeps everything the request needs
in view, the farthest at which what matters most still reads clearly in the image shape, which Understanding is given)
and `facing` (`FACINGS`: viewer, each other, one way, free); each "" when unknown, which leaves that side open. Each kept part has its own words: a time of day is light, the weather is mood, and every
act stays under action, as the whole interaction (every character's act with who it is done to and what for, never
only a piece of it). The brief's `acts` (version 21) give each separate act with `who` does it, the user's words for
the `act`, and `to` whom it is done or for when they take another part than the doer (the brief's own character
labels; acts whose words the user did not write are dropped, `act_facts`). Its `done_to` (asked only for a Direct set) is
the one character the request's act is done to, "" when everyone takes the same part. Version 22 briefs also hold
`action_groups`, the model's pick of the selected packs' groups, kept as stored and no longer read: in a live run with a
fitting pack it named none, and the packs' own words decide it now (version 23). The model fills the parts in `KEPT_ORDER` (who and what happens first), and code
drops words quoted for clothing or expression that are only the subject's or the action's, and any other part that
repeats them exactly (`_own_words`). It never reads
vocabulary entries of any other category. It links every character and outfit trigger (by
number) to exactly one person, one that fits several people alike to the person the request names first, the character's `triggers` (code checks it before any scene is written; a character
trigger is one person, count 1). Each character carries `known`: its looks come from its name or an
exact-text character trigger, so no step invents them. Version 9 to 15 briefs in saved runs stay readable.

## Consistency

Consistency (`v2/consistency.py`, options in `options/dataset.py`): what a dataset trains decides what stays the same.
Each part of the image (subject, clothing, action, expression, place, objects, camera, light, mood) is locked
(identical in every image), themed (every image follows the user's words for it, the rest of the part varies) or free
(new in every image). The draft's Dataset type gives defaults (`TYPE_CONSISTENCY`: a Pose / action set locks the
action, an Object / product set the objects, a Location set themes the place; Character themes the subject, which
keeps everyone the request names, triggers or knows and varies the rest). Understanding (brief version 15) quotes the
user's words per part and names the parts the request asks to be identical (`locked`) or to differ (`varied`); code
keeps only quoted words that are really in the request, and a lock only when those words ask for sameness
(`consistency.asks_same`: a named character, an object or "feet visible" stays themed). The brief stores the resolved `consistency` and the words
(`kept_words`): a part set by hand on the tab's Consistency row wins, then the request, then the type. Older briefs
read their kept parts as themed. Downstream: a locked action deals one Actions & Poses entry to every image; a locked
part's vocabulary category gets no per-image suggestion; frames are dealt to known characters only when the camera is
free; locked parts are copied from the first image (`same_as_image_1`) and never listed in `already_used`; a locked
subject holds only the people its words name, or everyone when they name nobody (`request.locked_people`), and the
others still vary. The quality tool counts repeats only for parts that are
not locked and reports `locked_drift`.

## Scenes

Scenes (`v2/scenes/`): the scene writer (`dataset_v2:scenes`, one call per batch of up to ten images) receives the
USER REQUEST, the EXISTING APPROVED REQUIREMENTS (rules, Understanding, style, and the capture when the style is Realistic) and, only when packs are selected, a
SELECTED VOCABULARY section: just the categories that have a selected pack, each with its Core instruction and the
entries of those packs (merged per category and shuffled for every batch by a generator seeded with the run's seed),
plus the shared vocabulary usage rules. A pack with a description (its author's note on what it is for and how its
entries are written) is listed under that note so it stays with its own entries. A note guides the choice of entries and never overrides the request or the settings. Each category sends a seeded sample of at most `VOCABULARY_SAMPLE` (40)
entries per batch, so a large pack never drowns the request. The request and the approved requirements always win.

### Actions & Poses

With an Actions & Poses
pack selected, the shared vocabulary engine keeps only the entries that fit the request and the cast, with no model
call (`v2/scenes/actions.py` `action_plan`): the entries made for the number of characters they can place
(`retrieval.for_cast`: a pair gets entries for two, a group entries for a group, an entry for fewer people only when
the packs have none for the cast, judged over every group that places that many characters; a group without `kinds` places only humans, so an animal is never counted as a
person, and an act with a character no group can place gets none of them), without those that say what the request rules out (`retrieval.without_said`), and, when the request keeps
an action, only those that show it (`retrieval.match` with `entry_words`: a group's trigger words, then the
groups whose trigger word is another form of the act's own word, its first (`_said_act`: "carries" finds `carrying`, while
"lifting a box" does not find `boxing`), then the entries that say the action's own words in any form, then a group whose words it says in any form, `said_groups`: "reads"
is reading; closeness in meaning alone never finds one). The request's act comes before the vocabulary. Several acts
are planned act by act (`act_plans`: each on its own people and words, by every rule here), and each image gets one
assignment per act, in order (`deal_assignments`: the act, who does it, to whom, and its entry or none; `with_roles`: the
entry's letters bound to the act's own people, who does it first, the same in every image),
sent to the writer as the image's `acts` under `COMPOSED_RULE` (every act required, in one place and one camera, each
entry an example for its own people, the entries copied into `entry` separated by " | ", words that are no dealt entry
dropped); every act stays, an act no entry fits is built from the request, and two entries that rank the dealt places in
opposite order (`suited_to_place`, `PLACE_AGREE` over at least `PLACE_POOL` places: a beach and an office) lose the
one its image's place suits less, never its act. The camera then suits every act at once (a group all of them say,
else the cameras for any pose). A person in several acts gets no entry for any of them, since one body cannot be
placed by two entries: the writer builds those acts from the request, never losing one. The writer's Actions & Poses
vocabulary lists only the entries some image was dealt. And an act done
to or for another character keeps only the entries that give someone
their own part (`distinct_roles`: it opens with one person acting, or after everyone it names one of them alone or
"the others"), never one in which everyone does the group's own act together, whatever detail one of them adds. The
things the act is done with (kept objects the action words also say) must be said by the entry or its group's words;
an entry with other gear or none is never dealt for it. Only those are offered and dealt, spread over the packs'
groups (`deal_actions`), and with none the writer gets no Actions & Poses vocabulary and builds the act from the
request. An entry is a whole interaction with its people as letters, kept as written.

The cast's size comes from Understanding, which guesses the count of a group the request gives no number for. With
counted Actions & Poses packs selected, that guess follows the packs (`understanding.fit_group`, sizes from
`scenes/actions.pack_sizes`, passed in by the runner): when the guessed cast is not one the selected entries are made
for, the one guessed group of humans is resized to the nearest size they place (the smaller on a tie), so a run with
only 4-person entries and "a speaker applauded by listeners" gets three listeners, not the model's six. A number the
request gives (in digits or words), two guessed groups, packs with an uncounted entry or no size that keeps the group
leave the cast as Understanding gave it.

### Objects & Props

Objects & Props
(`v2/scenes/props.py`): the things the request keeps (Understanding's kept objects, quoted even when the action
names them too; a quote that names no catalog object, such as an activity, needs nothing) are needed in every image: their entries go to each image as `needed`, shown as the request
uses them, and code adds one a scene leaves out to its extras (`with_needed`: only those catalog entries, never the kept words
themselves). No other word of the request names an
object (a game the act names is no game board: `deal_hands` with `own_words`). Without a selected Objects & Props
pack, the built-in Objects packs give only the things the request names by their whole name, in a phrase of the kept
objects or of one of Understanding's acts (an act's thing the place's own words name is the place), as `needed` in every
image (`named_things`, `deal_named`: no random call, never an optional object), and the writer gets `NEEDED_RULES`; a
thing no built-in entry names keeps the request's words. A selected pack is the user's instruction to use it, with no
trigger matching, relevance threshold or world filter: with a selected Objects & Props pack and nothing kept, all the
selected packs' entries are one pool and every image needs one of them, dealt in a seeded spread without repeats
until every entry has been dealt (`deal_spread`), placed or used without changing the act (`PLACED_RULE`); the pack
is then no list for the writer to pick more from.

### Clothing, Expressions, Lighting, Mood and Effects

Clothing and Expressions are dealt per person the same way with a
selected pack, outside scene ideas (`policies._per_person`): the request's words for the part (Understanding's kept
clothing or expression) go to the character they describe (`entries.said_of`: the one named right after them, else the
one named last before them; people of one name by the order they are named, all of them when named in the plural, the
only character when there is one; nobody when the request does not show whose they are), as the selected entries that
name them whole, else the request's words, and that person is dealt nothing else; everyone else eligible gets one entry
of all the selected packs per image, never the same as another person of that image (`entries.deal_per_person`), one
throughout when the part is locked, as `needed` "label: entry" with `WORN_RULE` or `FACE_RULE`. Clothing dresses a
human whose look is not a known character's or a trigger's; an entry is one garment and the writer completes the rest.
A Clothing pack made for one sex (its group named "female" or "male", like the built-in `*-Female` and `*-Male` packs,
whose descriptions say who they are for) dresses only the people of that sex, everyone else the other selected packs
(`for_sex`); a person whose sex is unstated draws from all of them. In an adult set the selected Clothing packs stay
suggestions and nothing is dealt. Expressions go to every human, known characters included. Lighting is dealt per image
(`policies._per_image`): one entry of the selected packs in every image, in a seeded spread without repeats until every
entry has been dealt, one throughout when the light is locked, with `LIGHT_RULE` (one setup, no contradicting second
light); nothing is dealt when the request says its own light. Mood & Tone and Effects & Atmosphere are dealt per image
the same way: a tone shown through the light, the space and posture, never named, after the request's own tone and
the Director's style (`MOOD_RULE`; nothing is dealt when the request says its own tone), and a visible effect that
brings no object, place or person of its own (`EFFECTS_RULE`). These categories are dealt as suggestions first, so every
random call stays where it was, and then dropped from them. Without a selected pack nothing is dealt and the writer
chooses.

### Entry checks and suggestions

Every scene names the entry it is built on (`entry`); code checks the entry is one of the fitting ones and that no
entry is used by more than two images (`ENTRY_CAP`, raised to the images-per-entry when fewer entries fit than images
are requested), and asks again otherwise. Every other selected category deals each image `HAND` (1) suggested
entries from a seeded deck, without repeats until the whole category has been dealt (`deal_hands`), so the
vocabulary spreads over the set. In a category with entries about something the request names (they share a word
with it that is rare in that category, `requested_entries`): when the request names only that thing, every image gets
only the entry it names (`named_entries`); when it also names the category or one of its packs (it asks for the kind in
general), every image gets one of those entries and one other; suggestions are optional: the writer uses the ones that fit the image, or none,
and never adds a subject or object only to use one. Only `always` packs are used without a selection (Places and Looks, above): character looks come from the request,
the approved requirements and the dealt looks, with vocabulary guidance only from manually selected Subjects packs.

### Known characters

A known character has
only an expression in its scene; its look comes from its name, never from the writer or vocabulary. With known
characters each scene also has a frame per person; each image is dealt the frame its known characters get: its
dealt camera's shot (`camera_frames`), else `deal_frames` when the camera is free; a camera the request keeps in its
own words decides how much of everyone the image shows.

### What a scene holds

A scene holds only the people and their arrangement: subjects, actions, position, space, camera and extras. Each
position line places its person in the frame relative to the others and names the owner of every body part by
label, and says which body parts the camera can see; the final prompt describes a body part only when it is visible
(not turned away, hidden by another body or inside someone). When the camera cannot see a person's face, their eyes
and expression are exactly "not visible", and code leaves those fields out of the final writer's input and out of the
person's look anchor (`prompts.NOT_VISIBLE`, `hidden`), so a face turned away is never described. The final writer
polishes and orders the scene's own words rather than rewriting them (Krea's own guidance for an input that is
already detailed). Every person in the cast is a primary subject: the camera gives each a real presence whatever their role in
the action, shows as much of each body as the action needs (head to feet only when the pose needs it), keeps every
visible body part joined to its owner in the frame, and changes the arrangement or viewpoint rather than crop a
person out; background figures may be partly visible. The final prompt shows that framing through what is visible
(where each person is, which parts show, what lies in front and behind), not by a shot name; a plain statement such
as "full bodies visible" may go with that description, and Krea 2 is told to give it for two or more people with
each visible face. No table, desk, counter or bench stands between a person and the camera (a figure behind one is
drawn fused with it). Every act needs the
bodies to reach each other (two acts at once only when a position reaches both partners, never a closed loop through
everyone), and positions and actions agree on who does what to whom. Every fact is written once: the actions own the
act, each position places one person around it without repeating it, the camera owns what is visible, and extras
hold only visible details, each person's whole outfit from top to bottom with its colours (an image model draws only
the garments a prompt names) and the light source among them (a selected Clothing, Lighting or Mood & Tone
entry as visible things). An Actions & Poses entry is used as written and adapted only where it conflicts: the actions
copy its act line (who does what to whom, with the position's name, in everyday words) with only its people replaced,
and the final prompt keeps those words. Saved scenes
with the old clothing, lighting and mood fields still load (`retire_fields` drops them).

### Asking again

Only a scene that would ruin
the image is asked again (wrong shape, an avoided phrase, an entry not in the vocabulary, a person the actions never
name, a known character without a visible face or cropped above the hips); repeating an earlier image, a kept part,
an entry or a dealt frame never is: variety comes from the prompt and the vocabulary's deal. Later batches
see earlier images field by field. Missing images are retried, then reported; the last round keeps an image rather
than lose it.

## Direct sets

Direct sets (`v2/scenes/direct.py`): a set whose target is in `DIRECT_TARGETS` (Krea 2), with invented scenes, someone in
them and no locked part is written without a scene writer. Code turns what each image was dealt into its scene
(`direct_scenes`, no model call), and one call per image (`dataset_v2:direct`, `prompts.write_direct_prompts`) writes the
prompt from the request, what was understood and those choices, under one short set of rules (`DIRECT_RULES`): the act and
its position in the first two sentences, one posture per person, people placed relative to each other and never by side of
the picture, only what can be seen.

What happens in an image comes only from the request and the user's packs. A pack's own `"words"` choose it
(`pack_tags.with_pack_words`, at Understanding and at Confirm): of the selected Actions & Poses packs, or of all of them
when none is selected, the packs the request scores highest for, several on a tie (`retrieval.best_packs`): each of its
words gives 2 points when the pack's own words say it and 1 when its groups' do. With none selected, a pack needs one of
its own words said: groups' words are everyday ones ("posing") that would bring in a pack nobody asked for. Words for
acts count in every regular form (`retrieval.covering_search` with `acts`, `word_family`: a pack's `celebration` is said by
"celebrating" and "celebrate"), in the rules box's lines too; one said as it is written wins over another form. Words for
places and things are said as written, a plural aside (a "park" is not `parking`). Irregular forms ("rode") need their own
word in the pack. A pack
chosen so is dealt whole, though its entries say the act in other words, unless the act's words beyond the pack's name
some of its groups by their words (`actions.pack_cover`, `action_plan`); the cast, what the request rules out and parts
for everyone (`distinct_roles`) are still checked, and the entries are dealt in a seeded spread. When no pack's words are
said, the request's words decide as in every other set, and a selected pack none of whose entries says the act gives a
note that asks for the act's words in the pack.

One scene of several acts (`actions.one_scene`): acts that share a person ("handing a plate to one while the other lifts
him") are one arrangement of the whole cast. Every image gets a pose that shows all of them at once (`scene_poses`), so
the act stays the same and the pose varies. An act almost no pose shows is left to the writer (`ALSO_RULE`). The poses come
from every pack that may join (`joining_packs`): those whose own words the request says, or the ones the user picked, and
in an adult set those made for one number of people; they share the images evenly. Without such a pose the packs are chosen
by score as usual. Tagged packs are used as they are.

What the user fixes for every image, in the request or a rule, is checked in each prompt (`prompts.detail_problem`): one
that leaves it out is asked again once, with the user's own words.

The rules box (`v2/rules.py`) gives each image only its own rules: a line may start with `MUST:` (every image; also a line
without a kind), `NEVER:` (no image) or `RANDOM:` (options split by `|`, commas, `/`, "or", or "and", with "sometimes" in front also none of them, shared out evenly
over the set in a seeded order, so each image gets one). The writer and the per-set act lines read an image's `rules`
and `never`, never the whole box (a live writer copied its lines into prompts), and Understanding reads the box without
its random lines. The rules' words also choose: each random option may bring its own pack (`with_pack_words`), an
image's rules pick its pose among everything the set may be dealt, not only what the request's words left
(`actions.rule_pools`), and its place among every safe place (`entries.ruled_pools`, `places.safe_places`), and a never
line takes out every entry, pose group and place group it names (`entries.without_never`). What the request, the rules or someone's "described as" say a
person wears or has bare holds exactly; nothing else about clothing is dealt or asked for. An entry goes to the writer
with its pack's author note, which says who its letters are. The writer answers with who each letter is, knowing whom the
act is done to (`done_to`), and then the prompt, so nobody's part changes from image to image. An image without an entry
also gets how the set's earlier prompts begin, so it shows another moment.

Code works out what each person is called in the prompt (`calls`: the words of their character trigger, else what they are
with the first part of their dealt look), the writer knows people only by neutral ids (`ids`), and an answer that still
writes an id or an entry's letter is asked again once. In the Realistic style a dealt look loses a hair colour nobody is
born with unless the user names it (`looks.natural_hair`), and a request that leaves the camera open is also dealt shots
nearer than Understanding's range (`nearer`).

An entry goes to the writer with what it is called (`actions.entry_names`: the words before its own colon, else its group's
name), said in the first sentence: in renders a named position is drawn as that position, while the same one given only as
placements came out as people standing side by side.

A person with an exact-text character trigger is called by words that hold it (`named_triggers`). Every other exact text
that is not pinned is worked into the sentence it belongs to by the writer (`written_texts`), and a meaning-only character
note goes to its person as `described as`, its numbers kept in digits or words. A prompt without them is asked again once, as is one with a numbered label, copied trigger wording or a lost number. In every set,
direct or not, a prompt of adult content that makes someone younger than 18 is asked again once and then fails
(`minor_problem`). A direct adult set also gives everyone whose age the user leaves open an adult one (`ADULT_AGES`), and a
prompt whose first two sentences leave the act out is asked again once (`act_problem`). When both answers break a rule,
the first usable one is kept.

When selected Actions & Poses packs give no image an entry, the run says why (`unused_packs`: no entry for that many
people, or none that shows the act) in its progress and in the result's `notes`, which the tab shows.

## Prompts

Prompts (`v2/prompts.py`): the existing Builder writes each final prompt from the decided scene (`decided_scene`):
it keeps the target adapter, length, style, templates and output format and leaves out its free-form layers
(analysis, priority, frame default, mode, creativity, preservation, Director). The run's Director shapes the scenes
instead, so its emphasis is decided once. The scene rules
ask Builder to keep every subject, action, object, place and camera, add none, write the scene's clothing and light
and choose only what it leaves open, and describe people rather than labels; known characters are named, never described. The Builder does not parse the scene as user rules
(`compile_rules=False`): the approved requirements already carry them.

### Triggers in the final prompt

The Builder is told what exact-text triggers
carry (never describe it) and which meanings to write; an exact style trigger turns the Style and Capture settings off. Code places
every exact text itself (`place_triggers`): pinned ones first in list order, the rest by type in the Anima tag line; in
prose a character's at its person's first mention (in its place when the text ends with that word) and any other at the
end unless a sentence already holds it, so only a pinned text ever starts a prompt; or in an Ideogram element's description, `style_description.aesthetics` or
`high_level_description`. The scene writer hears meaning triggers (`trigger_notes`). Final prompts use the run's Creativity setting.

### People in the final prompt

Every prose target carries one rule for two or more people: a place in the frame per person, one short anchor
repeated at each mention, no shared pronouns, the owner, state and count of each body part that shows or touches,
and where the bodies touch and stay apart. Meaning triggers reach
the Builder as notes to rewrite: code asks once more when a prompt copies a note of three or more words or loses a
number it gives, and fails the image when the number is still missing (`meaning_problem`). Code rewrites once a
prompt that still uses a numbered label ("man 1") or its ordinal ("the first man"), and code then replaces any still
left with that person's look anchor (`anchored_names`). The writer never sees those for a
person whose looks change: each is named by the least of their own look in that scene that tells everyone apart, in words without brackets
or commas ("the man with pale skin"; `anchors`, `name_people`); known,
triggered and named people keep their label. A scene whose actions do not name every person (an entry copied with
its placeholder people) is asked again (`unnamed_people`). At Creative and Dice, a role label ("servant", "ruler") is also replaced by the person's look, so the role is shown by
the scene's signs instead of named; quoted words stay.

### Anima tags, structure, shape and style

On Anima, code writes the tag line's people-count tags from
the cast, puts quality tags first and keeps one safety tag before the counts, writes tags with spaces (score tags
keep their underscores) and drops low-quality tags, score tags Anima does not know and invented solo tags
(`anima_tag_line`). Each scene shows the request through its own signs, specific enough to name without being told; the scene
writer writes them (extras) right after the pose, before the place and camera, and is asked to keep them, the place
and the camera new in every image. One set of library templates is picked for the whole run (the library's first
prompt, which is always Template 1, then one that matches the request), so every prompt has the same structure, and
an entry's position name reaches the Builder only when the scene's actions say it
(an entry the writer had to swap or adapt would otherwise name a different act). Understanding drops a must or avoid
phrase that only repeats a trigger's text. Capture is Auto in the brief unless the style is Realistic. The Aspect ratio setting (Auto by default; `aspect.py`; a ratio or an exact size such as `1024x1024`, which ComfyUI then renders at) reaches the scene writer and the Builder as one rule each, only when a ratio or size is chosen: poses, arrangement and framing are written for a tall, wide or square frame. Any style
trigger (any use) turns the Style off for every step (`run_style`), so not even Anima's anime default is added. The
Builder writes each scene with the run's Creativity, which alone decides how much is invented around the scene's
fixed people, placements, contact, action and camera, and is told that the
confirmed requirements win where a scene contradicts them. Those
requirements are the people, rules and must/avoid; the raw request and `fixed` are left out, since the scene already
carries them and the model would paste them in as content. An Actions & Poses entry decides how the requested activity
happens, never what it is: an entry showing a different act does not fit.

## Owners

| Concern | Owner |
| --- | --- |
| API admission: understand, confirm | `goated_prompter/features/dataset/routes.py` |
| Workflow execution (`dataset_understanding`, `dataset_v2_scenes`) | `goated_prompter/features/dataset/runner.py` (dispatched by `goated_prompter/workflow_runners.py`) |
| Editable draft defaults and validation | `goated_prompter/features/dataset/v2/draft.py`, saved by `goated_prompter/workflow_settings.py` |
| Understanding brief | `v2/understanding.py` |
| Adults-only and safety checks on the request | `v2/safety.py` |
| Source-bound, expiring, single-use approval tickets | `v2/tickets.py` |
| Guided input assignment | `v2/assignments.py` |
| Vocabulary categories, pack discovery and the vocabulary prompt section | `features/vocabulary/catalog.py` |
| Optional pack features (people count, slots) | `features/vocabulary/catalog.py`, `v2/scenes/entries.py` `fit_cast`, `features/vocabulary/retrieval.py` `for_cast`, `v2/scenes/slots.py` |
| Scene composition | `v2/scenes/` (`texts.py` instructions, `request.py` what the writer is asked, `policies.py` one `VocabularyPolicy` per vocabulary category and `plan_vocabulary`, the engine that plans every image's vocabulary in a fixed order, `entries.py` vocabulary offered and suggestions dealt, `actions.py` Actions & Poses, `props.py` Objects & Props, `places.py`, `looks.py`, `camera.py`, `checks.py` scene checks, `writer.py` batch and retries, `settings.py` limits; `write_scenes` in `__init__.py`) |
| Direct sets: which take it, their dealt scenes, writing rules and request | `v2/scenes/direct.py` |
| Final prompts through the Builder, and the writing loop of direct sets | `v2/prompts.py` |

## Seeds

The draft's `seed` and `seed_mode` (randomize, fixed, increment) work like ComfyUI's seed
control. The frontend picks each new batch's seed and sends it with the request; the seed is saved once the run
starts, so a cancelled or failed Understanding changes nothing. The seed is not part of the approval ticket's
signature, so changing it invalidates nothing.
The seed decides only the run's random choices: the order and sample of vocabulary entries, which place, look,
camera and Actions & Poses entry each image is dealt, which library templates are used and the model's sampling.
Understanding, staging and the scene writer sample with the run's seed; each image's final prompt samples with its own seed,
worked out from the run's seed and the image's slot (`prompts.image_seed`), so no two images of a run share one. The
same seed with the same settings repeats a run; it never changes what the request asks for.

## One job per setting

The request and rules decide the facts; NSFW whether the run is adult; triggers their exact text, meaning or both;
the Director what is emphasized; the target how the prompt is written; Length how long it is; Style the medium;
Creativity alone how much is invented around the facts (its guide text and the writers' temperature); vocabulary
which verified entries fit the request. The Builder and the scene writer both turn the request's abstract words (a
role, status, relationship, feeling or theme) into visible signs (`SHOW_DONT_TELL`, kinds of sign only, never
examples); Creativity decides how far the signs go, and only Creative and Dice may write the request's own words on
a prop, garment or body. The NSFW switch only allows adult content: the request decides whether an image shows an
act, a role, a display or a mood, and nothing adds nudity, acts or kinks the request does not call for. Later
batches also see earlier images' extras, so props and signs are not repeated. `tests/unit/shared/test_layer_independence.py` checks that no other guide
decides how much is invented.

## Evidence boundary

CPU tests use mocked models and synthetic temporary storage. They check data flow (selection, what reaches the
composer and Builder, failures), not real-model creativity, scene coherence or visual correctness. No browser
end-to-end test covers the Dataset tab. The general evaluation harness (`tests/eval/runner.py`) covers Builder and
MiniMax only.
