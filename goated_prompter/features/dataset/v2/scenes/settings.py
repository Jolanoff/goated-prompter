"""Limits and field lists of the scene writer."""

from ..pack_tags import ACTIONS_CATEGORY  # noqa: F401  (the scenes' name for it, defined once)


BATCH = 10  # one answer holds up to ten images: a model spreads a set out best within one answer; in batches of
# five, a live second batch copied the first one image for image from its already_used list


ROUNDS = 3


# Only what decides the picture: the visible clothing and light source go in extras, never as fields of their own.
# The signs (extras) are written right after the people and their pose, before the place and camera: written last, a
# model fills them with leftover atmosphere.
SECTIONS = ("subjects", "actions", "position", "extras", "space", "camera")
# A cast with known characters (exact-text character triggers) also has "frame": how much of each person the camera
# shows ("shows", widest first) and whether their face is visible ("face"), data the writer fills for every person so a
# known character never drops out of the image while the action stays (checks.framing_problems). Each image is dealt
# the frame its known characters get, its dealt camera's shot (camera.camera_frames) or else entries.deal_frames, so
# the set spreads over full body, head to knees and head to hips instead of the tight crops a writer picks on its own,
# unless the request keeps the camera in its own words (request.deals_frames).
SHOWS = ("full body", "head to knees", "head to hips", "head and shoulders")
FACES = ("visible", "hidden")
AT_LEAST_HIPS = SHOWS[:3]


SUBJECT_FIELDS = ("skin", "build", "hair", "eyes", "expression")
# A character that is not a human (understanding.is_human: an animal, a creature, a robot, an object that acts as a
# character) is described by what its own anatomy has, never by human fields: what covers it or what it is made of,
# its size and shape, the distinctive parts it actually has, and what its face or posture shows. Live animals came
# back with "skin: n/a" and their fur filed as hair.
NONHUMAN_SUBJECT_FIELDS = ("covering", "build", "features", "expression")


# Adult datasets also describe each person's genitals, so the final prompt has them as data for every person whose
# genitals the camera sees (a rule alone left most of them undescribed) and never draws one without its owner.
ADULT_SUBJECT_FIELDS = ("genitals",)
KNOWN_SUBJECT_FIELDS = ("expression",)  # a known character's look comes from its name, never the writer


VOCABULARY_SAMPLE = 40  # entries per category in one batch's prompt: enough choice without drowning the request



FIELDS = SECTIONS


MAX_FIELD = 2000
# A Qwen model can loop on a phrase inside a field until the field's cap ends it, then loop again in the next one: a live
# 8B set wrote 2000 characters per field, spent the whole answer's limit in image 2 and lost every image. A phrase that
# changes field by field never reaches the repetition detector's share of the answer. So Qwen scenes get a repeat
# penalty from the first attempt and caps that keep one image inside its share of the answer; a person's short details
# take QWEN_DETAIL_CAP. An entry is copied word for word, so it keeps MAX_FIELD.
QWEN_REPEAT_PENALTY = 1.1
QWEN_DETAIL_CAP = 120
# Extras carry every person's outfit from top to bottom with its colours (a garment left unnamed is not drawn), then
# the light and the props: two people's full outfits alone can fill most of 400 characters.
QWEN_FIELD_CAPS = {"expression": 250, "genitals": 150, "actions": 400, "position": 300, "extras": 600, "space": 400,
                   "camera": 600, "entry": MAX_FIELD}


EARLIER = 25  # every earlier image of a run (25 is the largest amount)


EXPRESSIONS, LIGHTING, MOOD, EFFECTS = "Expressions", "Lighting", "Mood & Tone", "Effects & Atmosphere"


ENTRY_CAP = 2


HAND = 1  # suggested entries per category for each image (every category but Actions & Poses): one each, so a pack
# never piles several of its entries into one image
