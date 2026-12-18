"""Prompt Variations input contracts: the job request, the saved draft and saved packs."""

from ...options.lengths import PROMPT_LENGTH_NAMES
from ...options.styles import CAPTURE_NAMES, STYLE_NAMES, UNSUPPORTED_STYLES, style_family
from ...options.targets import TARGET_MODEL_NAMES, canonical_target
from ...options.variations import (
    BRAINSTORM_MODES, CHANGE_REQUESTED, COLOR_MODES, INHERIT_LENGTH, INHERIT_STRUCTURE, KEEP_DETAILS,
    MATCH_REFERENCE, MAX_ENTRY_CHARS, MAX_LISTS_PER_BATCH, MAX_PACK_DESCRIPTION_CHARS, MAX_PACK_ENTRIES,
    MAX_PACK_NAME_CHARS, MAX_PACKS, MAX_PROFILES, MAX_SEED, MAX_VARIATIONS, PACK_DISTRIBUTIONS, PANEL_MODES,
    PANELS_WHOLE, REFERENCE_USAGE_ALIASES, REFERENCE_USAGES, SEED_MODES,
)
from ...workspace_store import locks, text
from .variety import MAX_IDEA_CHARS

MAX_PROMPT_CHARS = 100000
MAX_INSTRUCTION_CHARS = 10000
MAX_ERROR_CHARS = 2000
RESULT_STATUSES = ("done", "failed", "stopped")


def _choice(value, options, name):
    if value not in options:
        raise ValueError(f"Choose a valid {name}.")
    return value


def _usage(value):
    if isinstance(value, str):
        value = REFERENCE_USAGE_ALIASES.get(value, value)
    return _choice(value, REFERENCE_USAGES, "reference usage")


def _count(value, name, low=1, high=MAX_VARIATIONS):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be a whole number from {low} to {high}.")
    return value


def _seed(value, *, optional=False):
    if optional and value is None:
        return None
    return _count(value, "Seed", low=0, high=MAX_SEED)


def _target(value, *, allow_match):
    if allow_match and value == MATCH_REFERENCE:
        return value
    value = canonical_target(value)
    if value not in TARGET_MODEL_NAMES:
        raise ValueError("Invalid target model.")
    return value


def _instructions(value, style, has_image=False):
    # A chosen style is itself a request, and an image can be recreated as it is, so the instructions may stay empty.
    return text(value, "Instructions", MAX_INSTRUCTION_CHARS, optional=style != "Auto" or has_image).strip()


def _look(style, capture, target, reference_target):
    """Check a chosen style against the target it is written for; capture only counts for Realistic."""
    style = _choice(style, STYLE_NAMES, "style")
    written_for = reference_target if target == MATCH_REFERENCE else target
    if style_family(style) in UNSUPPORTED_STYLES.get(written_for, ()):
        raise ValueError(f"{written_for} cannot render the {style} style. Choose another style or target.")
    capture = _choice(capture, CAPTURE_NAMES, "capture")
    return style, capture if style_family(style) == "Realistic" else "Auto"


def _optional_target(value):
    return None if value is None else _target(value, allow_match=False)


def _entries(value, name):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_PACK_ENTRIES:
        raise ValueError(f"{name} needs 1 to {MAX_PACK_ENTRIES} entries.")
    entries = [text(entry, f"{name} entry", MAX_ENTRY_CHARS).strip() for entry in value]
    return entries


def _list(value):
    if not isinstance(value, dict) or set(value) - {"name", "description", "entries", "distribution"}:
        raise ValueError("Each list needs a name, entries and a distribution.")
    name = text(value.get("name"), "List name", MAX_PACK_NAME_CHARS).strip()
    return {"name": name,
            "description": text(value.get("description", ""), "List description", MAX_PACK_DESCRIPTION_CHARS,
                                optional=True).strip(),
            "entries": _entries(value.get("entries"), name),
            "distribution": _choice(value.get("distribution"), PACK_DISTRIBUTIONS, "distribution")}


def _assigned(value):
    if not isinstance(value, list) or len(value) > MAX_LISTS_PER_BATCH:
        raise ValueError("Invalid list entries for this variation.")
    result = []
    for item in value:
        if not isinstance(item, dict) or set(item) - {"name", "description", "entry"}:
            raise ValueError("Invalid list entry for this variation.")
        result.append({"name": text(item.get("name"), "List name", MAX_PACK_NAME_CHARS),
                       "description": text(item.get("description", ""), "List description", MAX_PACK_DESCRIPTION_CHARS,
                                           optional=True),
                       "entry": text(item.get("entry"), "List entry", MAX_ENTRY_CHARS)})
    return result


def _idea(value):
    return None if value in (None, "") else text(value, "Idea", MAX_IDEA_CHARS)


def _kept(prompt_locks, image_locks):
    """Details kept from the reference prompt and from the reference image; a detail has one source at most."""
    prompt_locks, image_locks = locks(prompt_locks), locks(image_locks)
    if set(prompt_locks) & set(image_locks):
        raise ValueError("Keep each detail from the image or from the prompt, not both.")
    return prompt_locks, image_locks


def validate_variation_request(payload, *, has_image=False):
    """The admitted Variations workflow. A request with ``regenerate`` rewrites one card and keeps its idea and
    list entries; the cards it must differ from come in ``regenerate.others``. With a reference image the reference
    prompt and the instructions are optional."""
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")
    usage = _usage(payload.get("usage", CHANGE_REQUESTED))
    lists = payload.get("lists", [])
    if not isinstance(lists, list) or len(lists) > MAX_LISTS_PER_BATCH:
        raise ValueError(f"Use at most {MAX_LISTS_PER_BATCH} packs or lists in one batch.")
    reference_target = _optional_target(payload.get("reference_target"))
    target = _target(payload.get("target", MATCH_REFERENCE), allow_match=True)
    style, capture = _look(payload.get("style", "Auto"), payload.get("capture", "Auto"), target, reference_target)
    structure = usage == INHERIT_STRUCTURE
    kept, from_image = _kept([] if structure else payload.get("locks", []),
                             [] if structure or not has_image else payload.get("image_locks", []))
    workflow = {
        "operation": "variations",
        "reference": text(payload.get("reference", ""), "Reference prompt", MAX_PROMPT_CHARS, optional=has_image),
        "reference_target": reference_target,
        "instructions": _instructions(payload.get("instructions", ""), style, has_image),
        "usage": usage,
        "style": style,
        "capture": capture,
        "brainstorm": _choice(payload.get("brainstorm", BRAINSTORM_MODES[0]), BRAINSTORM_MODES, "brainstorm setting"),
        "target": target,
        "length": _choice(payload.get("length", INHERIT_LENGTH), (INHERIT_LENGTH, *PROMPT_LENGTH_NAMES), "length"),
        "locks": kept,
        "image_locks": from_image,
        "has_image": has_image,
        "panels": _choice(payload.get("panels", PANELS_WHOLE), PANEL_MODES, "panel setting") if has_image else PANELS_WHOLE,
        "colors": _choice(payload.get("colors", COLOR_MODES[0]), COLOR_MODES, "colour setting"),
        "lists": [_list(item) for item in lists],
        # The batch seed deals the packs and seeds each variation's sampling; None lets the engine choose.
        "seed": _seed(payload.get("seed"), optional=True),
        "regenerate": None,
    }
    if structure and not workflow["reference"].strip():
        raise ValueError("New scenes borrows a reference prompt's writing. Add a reference prompt.")
    regenerate = payload.get("regenerate")
    if regenerate is None:
        workflow["count"] = _count(payload.get("count"), "Number of variations")
        return workflow
    if not isinstance(regenerate, dict) or set(regenerate) - {"number", "idea", "entries", "others", "total"}:
        raise ValueError("Regenerate needs the variation number, its idea, its list entries and the other variations.")
    others = regenerate.get("others", [])
    if not isinstance(others, list) or len(others) >= MAX_VARIATIONS or any(
            not isinstance(other, dict) or set(other) != {"number", "prompt"} for other in others):
        raise ValueError("Other variations need their number and prompt.")
    number = _count(regenerate.get("number"), "Variation number")
    others = [{"number": _count(other["number"], "Variation number"),
               "prompt": text(other["prompt"], "Other variation", MAX_PROMPT_CHARS)} for other in others]
    numbers = [other["number"] for other in others]
    if number in numbers or len(set(numbers)) != len(numbers):
        raise ValueError("Every variation number must appear once.")
    total = regenerate.get("total")
    highest = max([number, *numbers])
    workflow["count"] = 1
    workflow["regenerate"] = {"number": number, "idea": _idea(regenerate.get("idea")),
                              "entries": _assigned(regenerate.get("entries", [])), "others": others,
                              # The batch's own size, so "prompt n of total" stays true after cards were removed.
                              "total": None if total is None else _count(total, "Batch size", low=highest)}
    return workflow


def default_variations_draft():
    # "active" was the old Refine/Variations mode switch; saved drafts may still carry it.
    return {"active": False, "reference": "", "reference_target": None, "instructions": "",
            "usage": CHANGE_REQUESTED, "count": 5, "brainstorm": BRAINSTORM_MODES[0], "target": MATCH_REFERENCE,
            "length": INHERIT_LENGTH, "locks": list(KEEP_DETAILS), "image_locks": [], "packs": [], "list_text": "",
            "list_distribution": PACK_DISTRIBUTIONS[0], "style": "Auto", "capture": "Auto",
            "panels": PANEL_MODES[1], "colors": COLOR_MODES[0],
            "seed": 0, "seed_mode": SEED_MODES[0], "job_id": None,
            "merged": 0, "batch": None, "regenerating": None, "results": []}


def _batch(value):
    """The settings a batch was written with; regenerate, save and Refine use them, not the edited form."""
    if value is None:
        return None
    fields = {"reference", "reference_target", "instructions", "usage", "target", "length", "locks", "total"}
    # Style, capture and the image settings came later; batches saved before them used none.
    later = {"style", "capture", "image_locks", "panels", "colors", "has_image"}
    if not isinstance(value, dict) or not fields <= set(value) <= fields | later:
        raise ValueError("Invalid batch settings.")
    has_image = value.get("has_image", False)
    if not isinstance(has_image, bool):
        raise ValueError("Invalid batch settings.")
    reference_target = _optional_target(value["reference_target"])
    style, capture = _look(value.get("style", "Auto"), value.get("capture", "Auto"), value["target"], reference_target)
    kept, from_image = _kept(value["locks"], value.get("image_locks", []))
    return {"reference": text(value["reference"], "Reference prompt", MAX_PROMPT_CHARS, optional=has_image),
            "reference_target": reference_target,
            "instructions": _instructions(value["instructions"], style, has_image),
            "style": style, "capture": capture,
            "usage": _usage(value["usage"]),
            "target": _target(value["target"], allow_match=True),
            "length": _choice(value["length"], (INHERIT_LENGTH, *PROMPT_LENGTH_NAMES), "length"),
            "locks": kept, "image_locks": from_image, "has_image": has_image,
            "panels": _choice(value.get("panels", PANELS_WHOLE), PANEL_MODES, "panel setting"),
            "colors": _choice(value.get("colors", COLOR_MODES[0]), COLOR_MODES, "colour setting"),
            "total": _count(value["total"], "Batch size")}


def _regenerating(value):
    """The card a regenerate is rewriting, locked from edits until its job ends (job_id is None until admitted)."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"job_id", "card_id", "number"}:
        raise ValueError("Invalid regenerating card.")
    return {"job_id": None if value["job_id"] is None else text(value["job_id"], "Job id", 128),
            "card_id": text(value["card_id"], "Result id", 128), "number": _count(value["number"], "Variation number")}


def _unique(values, name):
    if len(set(values)) != len(values):
        raise ValueError(f"Every {name} must appear once.")


def _result(value):
    allowed = {"id", "number", "status", "prompt", "idea", "entries", "similar_to", "error"}
    if not isinstance(value, dict) or set(value) - allowed:
        raise ValueError("Invalid variation result.")
    similar = value.get("similar_to")
    return {"id": text(value.get("id"), "Result id", 128),
            "number": _count(value.get("number"), "Variation number"),
            "status": _choice(value.get("status"), RESULT_STATUSES, "result status"),
            "prompt": text(value.get("prompt", ""), "Variation", MAX_PROMPT_CHARS, optional=True),
            "idea": _idea(value.get("idea")),
            "entries": _assigned(value.get("entries", [])),
            "similar_to": None if similar is None else _count(similar, "Similar variation"),
            "error": None if value.get("error") is None else text(value["error"], "Error", MAX_ERROR_CHARS)}


def validate_variations_draft(value):
    defaults = default_variations_draft()
    if not isinstance(value, dict) or value.keys() - defaults.keys():
        raise ValueError("Invalid variations settings fields.")
    draft = {**defaults, **value}
    if not isinstance(draft["active"], bool):
        raise ValueError("Invalid variations mode.")
    packs = draft["packs"]
    if not isinstance(packs, list) or len(packs) > MAX_LISTS_PER_BATCH or any(
            not isinstance(pack, dict) or set(pack) != {"id", "distribution"} for pack in packs):
        raise ValueError("Invalid selected packs.")
    packs = [{"id": text(pack["id"], "Pack id", 128),
              "distribution": _choice(pack["distribution"], PACK_DISTRIBUTIONS, "distribution")} for pack in packs]
    results = draft["results"]
    if not isinstance(results, list) or len(results) > MAX_VARIATIONS:
        raise ValueError("Invalid variation results.")
    results = [_result(item) for item in results]
    _unique([item["number"] for item in results], "variation number")
    _unique([item["id"] for item in results], "result id")
    _unique([pack["id"] for pack in packs], "selected pack")
    return {
        **draft,
        "reference": text(draft["reference"], "Reference prompt", MAX_PROMPT_CHARS, optional=True),
        "reference_target": _optional_target(draft["reference_target"]),
        "instructions": text(draft["instructions"], "Instructions", MAX_INSTRUCTION_CHARS, optional=True),
        "style": _choice(draft["style"], STYLE_NAMES, "style"),
        "capture": _choice(draft["capture"], CAPTURE_NAMES, "capture"),
        "usage": _usage(draft["usage"]),
        "count": _count(draft["count"], "Number of variations"),
        "brainstorm": _choice(draft["brainstorm"], BRAINSTORM_MODES, "brainstorm setting"),
        "target": _target(draft["target"], allow_match=True),
        "length": _choice(draft["length"], (INHERIT_LENGTH, *PROMPT_LENGTH_NAMES), "length"),
        **dict(zip(("locks", "image_locks"), _kept(draft["locks"], draft["image_locks"]))),
        "panels": _choice(draft["panels"], PANEL_MODES, "panel setting"),
        "colors": _choice(draft["colors"], COLOR_MODES, "colour setting"),
        "packs": packs,
        "list_text": text(draft["list_text"], "Pasted list", MAX_PROMPT_CHARS, optional=True),
        "list_distribution": _choice(draft["list_distribution"], PACK_DISTRIBUTIONS, "distribution"),
        "seed": _seed(draft["seed"]),
        "seed_mode": _choice(draft["seed_mode"], SEED_MODES, "seed control"),
        "job_id": None if draft["job_id"] is None else text(draft["job_id"], "Job id", 128),
        # How many of the batch's variations the page has taken in, so a deleted card is not added back.
        "merged": _count(draft["merged"], "Merged variations", low=0),
        "batch": _batch(draft["batch"]),
        "regenerating": _regenerating(draft["regenerating"]),
        "results": results,
    }


def validate_packs(payload):
    """The saved pack library: each pack has an id, a name, an optional description and its entries."""
    if not isinstance(payload, dict) or set(payload) != {"packs"} or not isinstance(payload["packs"], list):
        raise ValueError("Expected an object containing only a packs array.")
    if len(payload["packs"]) > MAX_PACKS:
        raise ValueError(f"At most {MAX_PACKS} packs are supported.")
    packs, names = {}, set()
    for record in payload["packs"]:
        pack = validate_pack(record)
        if pack["id"] in packs:
            raise ValueError(f"Duplicate pack id: {pack['id']}")
        if pack["name"].casefold() in names:
            raise ValueError(f"A pack named {pack['name']} already exists.")
        packs[pack["id"]] = pack
        names.add(pack["name"].casefold())
    return {"packs": list(packs.values())}


def _record_id(value, name):
    record_id = text(value, f"{name} id", 128)
    if any(ord(char) < 33 or char in '/\\?#' for char in record_id):
        raise ValueError(f"{name} id must not contain whitespace, controls, or URL path separators.")
    return record_id


def validate_pack(record):
    if not isinstance(record, dict) or set(record) - {"id", "name", "description", "entries"}:
        raise ValueError("A pack has an id, a name, an optional description and entries.")
    pack_id = _record_id(record.get("id"), "Pack")
    name = text(record.get("name"), "Pack name", MAX_PACK_NAME_CHARS).strip()
    return {"id": pack_id, "name": name,
            "description": text(record.get("description", ""), "Pack description", MAX_PACK_DESCRIPTION_CHARS,
                                optional=True).strip(),
            "entries": _entries(record.get("entries"), name)}


# What a saved profile restores: how a batch is written, not its sources (reference, image) or its results.
PROFILE_SETTINGS = ("instructions", "usage", "style", "capture", "colors", "panels", "locks", "image_locks", "count",
                    "brainstorm", "target", "length", "packs", "list_text", "list_distribution", "seed", "seed_mode")


def validate_profile(record):
    if not isinstance(record, dict) or set(record) != {"id", "name", "settings"} or not isinstance(record["settings"], dict):
        raise ValueError("A profile has an id, a name and its settings.")
    if record["settings"].keys() - set(PROFILE_SETTINGS):
        raise ValueError("Invalid profile settings fields.")
    settings = validate_variations_draft(record["settings"])
    return {"id": _record_id(record["id"], "Profile"),
            "name": text(record["name"], "Profile name", MAX_PACK_NAME_CHARS).strip(),
            "settings": {key: settings[key] for key in PROFILE_SETTINGS}}


def validate_profiles(payload):
    """The saved profile library, in the order the profiles were saved."""
    if not isinstance(payload, dict) or set(payload) != {"profiles"} or not isinstance(payload["profiles"], list):
        raise ValueError("Expected an object containing only a profiles array.")
    if len(payload["profiles"]) > MAX_PROFILES:
        raise ValueError(f"At most {MAX_PROFILES} profiles are supported.")
    profiles, names = {}, set()
    for record in payload["profiles"]:
        profile = validate_profile(record)
        if profile["id"] in profiles or profile["name"].casefold() in names:
            raise ValueError(f"A profile named {profile['name']} already exists.")
        profiles[profile["id"]] = profile
        names.add(profile["name"].casefold())
    return {"profiles": list(profiles.values())}
