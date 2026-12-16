"""Dataset types, consistency, idea sources, rule kinds and seed modes."""

import re

# What the dataset trains: each type decides by default which parts of the image stay the same (TYPE_CONSISTENCY).
DATASET_TYPES = (
    "Character", "Multiple characters", "Animal", "Act variety", "Pose / action", "Outfit / clothing", "Expression",
    "Object / product", "Brand / logo", "Typography / text", "Location / environment", "Lighting",
    "Camera / composition", "Visual style", "Concept", "Custom",
)
# The parts of an image a dataset can hold the same. Each gets one level: locked (identical in every image), themed
# (every image follows the request's words for it, the rest of that part varies) or free (chosen anew for each image).
CONSISTENCY_PARTS = ("subject", "clothing", "action", "expression", "place", "objects", "camera", "light", "mood")
CONSISTENCY_LEVELS = ("locked", "themed", "free")
# Each type's default levels; a part not listed is free. The request and the draft's own choices override them.
# subject themed: the people the request names, triggers or knows keep their look and everyone else varies.
TYPE_CONSISTENCY = {
    "Character": {"subject": "themed"},
    "Multiple characters": {"subject": "themed"},
    "Animal": {"subject": "themed"},
    "Act variety": {"action": "themed"},
    "Pose / action": {"action": "locked"},
    "Outfit / clothing": {"clothing": "locked"},
    "Expression": {"expression": "locked"},
    "Object / product": {"objects": "locked"},
    "Brand / logo": {"objects": "locked"},
    "Typography / text": {"objects": "locked"},
    "Location / environment": {"place": "themed"},
    "Lighting": {"light": "locked"},
    "Camera / composition": {"camera": "locked"},
    "Visual style": {},
    "Concept": {},
    "Custom": {},
}
DATASET_SOURCES = ("random", "guided")
# The world a request belongs to (Understanding names it); a vocabulary group may list the worlds its entries fit
# ("worlds"), and a run deals only from groups that fit the request's world.
WORLDS = ("everyday", "historical", "fantasy", "sci-fi")
# The shapes an aspect ratio makes (dataset/v2/aspect.py); a vocabulary group may list the shapes its entries fit
# ("shapes"), and a run with a set aspect ratio deals only from groups that fit its shape.
SHAPES = ("tall", "square", "wide")
# How far a camera frames the subjects, widest first: with the surroundings and arrangement around them, every subject
# whole, each subject's main part, or a face or one detail. Understanding names the range every image's camera stays
# in (the tightest that keeps everything the request needs in view, the widest at which what matters most still
# reads clearly) and which way the subjects face (FACINGS); dataset/v2/scenes/camera.py deals cameras inside it.
FRAMINGS = ("surroundings", "whole", "partial", "close")
# What a character is, apart from its sex (Understanding names it); a vocabulary group of looks may list the kinds it
# fits ("kinds"), and a character is dealt looks only from groups of its own kind (dataset/v2/scenes/looks.py).
KINDS = ("human", "animal", "creature", "robot", "object")
# Which way the subjects face: toward the viewer (posing, presenting, on display), toward each other or an act between
# them, all one way across the scene, or as the image likes.
FACINGS = ("viewer", "each other", "one way", "free")
# The kinds a line of the rules box may start with (features/dataset/v2/rules.py): holds in every image, gives each image
# one of its options, or holds in none. The box has a button for each.
RULE_KINDS = ("MUST", "RANDOM", "NEVER")
# The shape every image of a dataset is made in (ComfyUI sets it; Auto leaves the scenes free to choose).
ASPECT_RATIO_NAMES = ("Auto", "1:1", "4:5", "3:4", "2:3", "9:16", "5:4", "4:3", "3:2", "16:9")
# Or an exact size, "WIDTHxHEIGHT": each side from MIN_SIDE to MAX_SIDE pixels in steps of SIDE_STEP, which every image
# model ComfyUI runs accepts.
MIN_SIDE, MAX_SIDE, SIDE_STEP = 256, 4096, 16
_SIZE = re.compile(r"\s*(\d{1,5})\s*[x\u00d7]\s*(\d{1,5})\s*", re.IGNORECASE)


def image_size(value):
    """(width, height) of an exact size such as "1024x1024" (any case, "×" or spaces allowed); None for a ratio name or
    anything else. The sides are not checked: aspect_value does that."""
    match = _SIZE.fullmatch(value) if isinstance(value, str) else None
    return (int(match[1]), int(match[2])) if match else None


def aspect_value(value):
    """An Aspect ratio setting as kept: one of ASPECT_RATIO_NAMES, or an exact size written "1024x1024". Raises
    ValueError."""
    if value in ASPECT_RATIO_NAMES:
        return value
    size = image_size(value)
    if size is None:
        raise ValueError(f"Choose one of the aspect ratios the app offers ({', '.join(ASPECT_RATIO_NAMES)}) or an exact "
                         "size such as 1024x1024.")
    if not all(MIN_SIDE <= side <= MAX_SIDE and side % SIDE_STEP == 0 for side in size):
        raise ValueError(f"Image width and height must be {MIN_SIDE} to {MAX_SIDE} pixels, in steps of {SIDE_STEP}.")
    return f"{size[0]}x{size[1]}"
# Like ComfyUI's control: a new seed each run, the same seed, or the last seed plus one.
SEED_MODES = ("randomize", "fixed", "increment")
# Dataset triggers: what each one stands for, and whether its exact text is placed by code ("off"), its meaning is
# written by the model in every prompt ("on"), or both.
TRIGGER_KINDS = ("character", "style", "outfit", "object", "other")
TRIGGER_EXPANSIONS = ("off", "on", "both")
MAX_TRIGGERS = 20
MAX_SEED = 2**32 - 1
# Directors that need reference images, edit a source image or write video do not fit Dataset, which writes
# text-to-image prompts from scenes. Every other Director, built-in or the user's own, is offered.
DATASET_EXCLUDED_DIRECTORS = (
    "reverse_engineer", "surgical_edit", "image_edit_director", "face_identity_analyst", "subject_appearance_analyst",
    "reference_composer", "krea_2_pose_lock", "krea_2_identity_edit", "style_transfer_director", "video_director",
    "minimax_director", "minimax_h3_director",
)


def dataset_director_allowed(director_id):
    return director_id not in DATASET_EXCLUDED_DIRECTORS
