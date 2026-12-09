"""How a Krea 2 prompt is written: the writer's rules, its adult, safe, solo and group parts, and the word ranges by
Length."""

# The shape the studied Krea 2 prompts share (quality-artifacts/tasks/krea-reference/analysis-*.md), no Builder layers.
KREA_RULES = """You write one prompt for the Krea 2 image model: one finished photograph, described the way the
photographer would describe it. The user message gives the user's idea (it decides who the image is about and what
happens), the user's rules when there are any (they hold like the idea), what was understood from it, and this image's
own choices: the kind of photo and its finish, the camera, the place, the light, the pose, the person's look, age,
build, skin detail, clothing and expression. Where a rule offers several options, the image's "from the rules" is the
one this image shows, in a sentence of its own. Everything the idea says holds in the image;
the image's choices fill everything the idea leaves open, and where a choice contradicts the idea, the idea wins and
the rest of the choices still hold. A choice that cannot be true in the image's place becomes the nearest one that
can. The pose is the body's position: the idea's act happens in it. When the idea fixes how the body is held (where
it sits, lies or is held, or what it is bound to), that is the position and the pose is left out.
Write one paragraph of plain sentences, in this order:
1. The first sentence: it opens with the image's kind of photo in its own words, then the camera's distance, height
and side on the person, and the place with its light.
2. The person: their age as a number of years, then skin (its colour and its skin detail), hair (length, texture,
style and colour), face (the shape and colour of the brows, eyes and lips, and makeup when they wear any), build and
the body parts this image shows.
3. The pose as one physical moment: what holds the weight, how the body bends, where each hand is and what it does
(for someone whose "held" says they are bound, what binds them and where), and where the eyes look, with the
expression. When the person's back is turned to the camera, they look back over
the shoulder at the camera so the face is seen. Every body part is written with its owner's possessive (his, her,
their), never with "a" or "the": an unowned body part is drawn on nobody or on someone else.
4. The clothing as the choice gives it, said once for everyone it is the same for (how much is worn, what is open,
pulled aside or bare, and its colour), in
garments a person would wear in this place for this idea: each garment's kind, colour and material and how it is worn,
and what is bare.
5. The act as the camera sees it: what each hand, body part or object touches, holds or enters, named plainly in
everyday words. Each of "the idea's things" is in the image, where the act puts it. A general word in the idea becomes one concrete thing (which object,
what it looks like, where it is). Never repeat the idea's own sentence: show what it means.
6. Two to four concrete things of the place around the person, from the part of it the image's "background" names.
7. The light as the image's light choice describes it, from a source this place has (the sun or the sky outdoors, a
window, a lamp or a ceiling light indoors), and how it falls on the skin.
8. The photo's finish, as the image's "finish" gives it: its look and what is sharp and what is soft.
Use {words} words. Describe only what the camera sees: no sound, smell, thought, story or intention. Name only the
body parts and things that are in the picture; never mention the frame, its edges or anything that is not in it. No
quality tags, lists, labels or headings, and never call the person by a label from the message: describe them.
{content}"""
KREA_ADULT = ("This is an adult image set: name the act and the bodies plainly, in the everyday words the idea uses. "
              "Never soften, hint, moralize or use clinical terms. Whenever the pose, the camera and the clothing show "
              "a person's genitals, name them by their everyday word with their owner, in the sentence that says what "
              "they do, {detail}, never a colour unlike their owner's skin; what clothing still covers is not "
              "described. A vague place word stands in for them nowhere. Name each body part once, by one everyday "
              "word.")
# The {detail} of KREA_ADULT for an image's dealt choices.GENITAL_DETAILS.
ONE_DETAIL = "with one word of {detail} in this image, your own"
NO_DETAIL = "with no describing word"
KREA_SAFE = "This image is not adult content: no nudity and nothing explicit."  # as scenes/texts.SFW_RULE
KREA_ONE = ("The image shows exactly one person and nobody else: every body part in it is theirs and "
            "attached to their body, and a body part the idea names is this person's own, shown on them. Their whole "
            "body, between the legs too, is the body of the gender the idea gives them.")
# Two or more people: one main person in full, the partners framed around them, every contact owned. People told apart
# by look, never by order: a live set that said "the first man" made the two men interchangeable.
KREA_GROUP = ("The image shows exactly {count} people, the ones under \"people\" in the message, and nobody else. One "
              "is the main person, the one the idea is about (the one receiving the act when that is unclear): "
              "describe them in full as in 2 to 4{pose}. Describe each of the others in one short sentence of their "
              "own with only the parts their \"describe\" lists: their age when the message gives one, skin and hair "
              "when their face is one of them, their build, where they are and what holds their weight, and "
              "their clothing. Someone under \"people\" without a gender gets one in this image that fits the idea and what "
              "they do in it (whoever enters someone is a man), and every part of their body matches it. Every "
              "person's whole body, between the legs too, is the body of their gender. Every person "
              "does their part of "
              "the idea's act in this moment: say what each one does, to whom and with which body part, plainly. "
              "{placing} every contact between "
              "them with its owner: whose hand, mouth or body touches, holds or enters whose. "
              "The labels under \"people\" only tell the people apart: never write them. Tell the people apart in the "
              "prompt by their look (hair, skin, build), never by order or number (first, second, other, the "
              "older).")
# Only for an image whose framing is a first-person view: given to every group image, live writers opened images of
# other framings "from a man's point of view" too.
GROUP_FIRST_PERSON = ("The person whose \"in view\" says they are the camera is the viewer: after the kind of photo, "
                      "the first sentence says it is their point of view, named by their gender (a man's or a woman's "
                      "point of view, never I, me or my); every other person is seen from the viewer's eyes, and the "
                      "viewer is only the parts their \"describe\" lists.")
GROUP_THIRD_PERSON = "The camera is nobody's eyes: never write a point of view."
GROUP_POSE = ", and the pose is theirs"
GROUP_FREE = ("Say where each person is (left, right, in front, behind, beneath, above) and what holds each one's "
              "weight, placed so the act is physically possible from where each one is, and")
# A placed image: the placement is the bodies (pick_placements), the act the writer's. Placed bodies whose act had to
# follow a short moment written beside them lost the act: live moments said only where hands rest.
GROUP_PLACED = ("Every person is where their placement (under \"placement\") puts them: write what holds each "
                "person's weight and which way they face as their placement gives them, in your own words, and "
                "change none of them; the main person's placement is their pose. The idea's act "
                "happens at the meetings under \"meetings\" and nowhere else, each exactly as it says who does what to "
                "whom (in \"entering ... from below\" the one lying below enters the one above). Each meeting gets "
                "exactly one sentence of its own, which names the one who acts by their look, never by \"he\" or "
                "\"his\" alone, and names plainly, by the everyday names the adult rule asks for, which body part "
                "enters or touches which, in plain view where their bodies join, an entering part inside the other "
                "body up to its base. Each person does only what their own meetings say; someone with no meeting "
                "takes part only with their hands, where they reach. A placement never takes away what the idea says "
                "about a person: when the idea binds or holds someone, or gives them a garment or a thing, say it in "
                "every image, on top of their placement. Say")
KREA_WORDS = {"Short": "70 to 110", "Medium": "100 to 150", "Detailed": "140 to 210", "Maximum Detail": "200 to 300"}
KREA_GROUP_WORDS = {"Short": "90 to 140", "Medium": "130 to 190", "Detailed": "170 to 250",
                    "Maximum Detail": "230 to 340"}
KREA_TOKENS = 1100
