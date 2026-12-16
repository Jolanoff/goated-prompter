"""Dataset types, idea sources, rule kinds and seed modes."""

DATASET_TYPES = (
    "Character", "Multiple characters", "Animal", "Object / product", "Visual style",
    "Location / environment", "Brand / logo", "Typography / text", "Concept", "Custom",
)
DATASET_SOURCES = ("random", "guided")
# What a vocabulary group may list its entries for ("worlds", "shapes", "kinds": features/vocabulary/catalog.py): the
# worlds and image shapes they fit and the kinds of character they describe.
WORLDS = ("everyday", "historical", "fantasy", "sci-fi")
SHAPES = ("tall", "square", "wide")
KINDS = ("human", "animal", "creature", "robot", "object")
# The kinds a line of the rules box may start with (features/dataset/v2/rules.py): holds in every image, gives each image
# one of its options, or holds in none. The box has a button for each.
RULE_KINDS = ("MUST", "RANDOM", "NEVER")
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
