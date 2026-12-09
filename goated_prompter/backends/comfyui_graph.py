"""What the ComfyUI link changes in its copy of the owner's workflow for one job, besides the prompts and the save name:
a fresh seed for every image and the image shape or exact size the tab chose. The owner's saved workflow is never
changed.

Both read ComfyUI's own description of each node (GET /object_info/<node>), passed in as info(class_type), which
returns that description or None when ComfyUI does not know the node.
"""

from copy import deepcopy
import math
import re
import secrets

SEED_INPUTS = ("seed", "noise_seed")
SEED_LIMIT = 2 ** 32  # within every sampler's own limit
# ComfyUI's own Convert Number node: turns each seed line of a list into a whole number.
NUMBER_CONVERT = "ComfyNumberConvert"
SEED_LIST_ID = "goated-prompter-seeds"
SEED_NUMBER_ID = "goated-prompter-seed-numbers"
SIZE_MULTIPLE = 16  # image sides the link computes itself are multiples of this
_RATIO = re.compile(r"\s*(\d+)\s*:\s*(\d+)")


def ratio_of(value):
    """(width, height) in lowest terms for text that starts with a ratio ("9:16 (Portrait Widescreen)"), else None."""
    match = _RATIO.match(value) if isinstance(value, str) else None
    if match is None or not int(match[1]) or not int(match[2]):
        return None
    divisor = math.gcd(int(match[1]), int(match[2]))
    return int(match[1]) // divisor, int(match[2]) // divisor


def choices(spec):
    """The options of a choice input as ComfyUI describes it, in its older or newer form; [] for other inputs."""
    if isinstance(spec, (list, tuple)) and spec:
        if isinstance(spec[0], list):
            return spec[0]
        if spec[0] == "COMBO" and len(spec) > 1 and isinstance(spec[1], dict):
            return list(spec[1].get("options") or [])
    return []


def _inputs(description):
    inputs = (description or {}).get("input") or {}
    return {**(inputs.get("required") or {}), **(inputs.get("optional") or {})}


def _number(value):
    return value if type(value) in (int, float) and value > 0 else None


def _size(pixels, ratio, multiple):
    """Width and height of about this many pixels in this ratio, each a multiple of multiple."""
    scale = math.sqrt(pixels / (ratio[0] * ratio[1]))
    return tuple(max(multiple, round(side * scale / multiple) * multiple) for side in ratio)


def _links_to(workflow, node_id, output):
    return [(target, name) for target, node in workflow.items() for name, value in node["inputs"].items()
            if isinstance(value, list) and len(value) == 2 and str(value[0]) == node_id and value[1] == output]


def _feed_size(workflow, node_id, description, width, height):
    """Every input fed by the node's width and height outputs gets this fixed size. False when it has no such outputs
    or they feed nothing."""
    names = list((description or {}).get("output_name") or [])
    if "width" not in names or "height" not in names:
        return False
    targets = [(target, name, width) for target, name in _links_to(workflow, node_id, names.index("width"))]
    targets += [(target, name, height) for target, name in _links_to(workflow, node_id, names.index("height"))]
    for target, name, value in targets:
        workflow[target]["inputs"][name] = value
    return bool(targets)


def _size_from_ratio_node(workflow, node_id, ratio, description):
    """A ratio choice without this ratio: every input fed by the node's width and height gets a fixed size, as many
    pixels as the node makes (its megapixels) and a multiple of its own multiple. False when it has no such outputs."""
    inputs = workflow[node_id]["inputs"]
    megapixels = _number(inputs.get("megapixels"))
    multiple = inputs.get("multiple") if type(inputs.get("multiple")) is int and inputs["multiple"] > 0 else SIZE_MULTIPLE
    width, height = _size((megapixels or 1.0) * 1024 * 1024, ratio, multiple)
    return _feed_size(workflow, node_id, description, width, height)


def _latent_nodes(workflow, info):
    """The empty-image nodes (those that make a LATENT) whose width and height are numbers, not links."""
    return [node for node in workflow.values() if type(node["inputs"].get("width")) is int
            and type(node["inputs"].get("height")) is int
            and "LATENT" in ((info(node["class_type"]) or {}).get("output") or [])]


def with_size(workflow, size, info):
    """Make the workflow render at exactly size (width, height), in place. A node with a ratio choice (a Resolution
    Selector) has the size written into every input its width and height feed, and every empty-image node gets it.
    Returns False when nothing in the workflow decides the size."""
    width, height = size
    sized = False
    for node_id, node in list(workflow.items()):
        description = info(node["class_type"]) if any(ratio_of(value) for value in node["inputs"].values()) else None
        if description and any(ratio_of(value) and choices(_inputs(description).get(name))
                               for name, value in node["inputs"].items()):
            sized = _feed_size(workflow, node_id, description, width, height) or sized
    for node in _latent_nodes(workflow, info):
        node["inputs"]["width"], node["inputs"]["height"] = width, height
        sized = True
    return sized


def with_aspect(workflow, aspect, info):
    """Make the workflow render in aspect ("2:3"), in place. A choice input that names a ratio (a Resolution Selector)
    gets the node's own choice for it; a node without that choice has its width and height written into the nodes it
    feeds. A workflow without one has the width and height of its empty-image nodes (those that make a LATENT) set to
    the same number of pixels in the new shape. Returns False when nothing in the workflow decides the shape."""
    ratio = ratio_of(aspect)
    shaped = False
    for node_id, node in list(workflow.items()):
        if not any(ratio_of(value) for value in node["inputs"].values()):
            continue
        description = info(node["class_type"])
        for name, value in list(node["inputs"].items()):
            options = choices(_inputs(description).get(name)) if ratio_of(value) else []
            if not options:
                continue
            match = next((option for option in options if ratio_of(option) == ratio), None)
            if match is not None:
                node["inputs"][name] = match
                shaped = True
            else:
                shaped = _size_from_ratio_node(workflow, node_id, ratio, description) or shaped
    if shaped:
        return True
    for node in _latent_nodes(workflow, info):
        width, height = node["inputs"]["width"], node["inputs"]["height"]
        node["inputs"]["width"], node["inputs"]["height"] = _size(width * height, ratio, SIZE_MULTIPLE)
        shaped = True
    return shaped


def _seed_list(workflow, prompt_node, prompt_input, seeds, info):
    """A link to one whole-number seed per prompt, in prompt order: a copy of the prompt-list node holding the seeds as
    its lines, through ComfyUI's Convert Number node. None when the workflow cannot take one."""
    # The outputs the workflow uses from its prompt list; with the copy's other text cleared, each lists the seeds.
    feeds = sorted({value[1] for node in workflow.values() for value in node["inputs"].values()
                    if isinstance(value, list) and len(value) == 2 and str(value[0]) == prompt_node})
    outputs = list((info(NUMBER_CONVERT) or {}).get("output") or [])
    if not feeds or "INT" not in outputs or SEED_LIST_ID in workflow or SEED_NUMBER_ID in workflow:
        return None
    seed_list = deepcopy(workflow[prompt_node])
    for name, value in seed_list["inputs"].items():
        if isinstance(value, str):  # text added before or after every line would break the numbers
            seed_list["inputs"][name] = ""
    seed_list["inputs"][prompt_input] = "\n".join(str(seed) for seed in seeds)
    seed_list["_meta"] = {"title": "Goated Prompter seeds"}
    workflow[SEED_LIST_ID] = seed_list
    workflow[SEED_NUMBER_ID] = {"class_type": NUMBER_CONVERT, "inputs": {"value": [SEED_LIST_ID, feeds[0]]},
                                "_meta": {"title": "Goated Prompter seed numbers"}}
    return [SEED_NUMBER_ID, outputs.index("INT")]


def with_fresh_seeds(workflow, prompt_node, prompt_input, count, info, *, per_image, randbelow=secrets.randbelow):
    """Give every whole-number seed input (seed, noise_seed) a new seed, in place: each image its own when per_image
    (a prompt-list workflow, where ComfyUI runs the sampler once per prompt), else one for the whole job.
    Returns how many different seeds the job uses (0 when it has no seed input)."""
    # Only an input the node's class takes: a saved workflow can keep a value its node does not declare (a Pixaroma
    # seed node stores one), which ComfyUI ignores as a number but passes on once it is wired to the seed list, and the
    # node then fails. A node ComfyUI does not describe keeps every seed input.
    declared = lambda node, name: (description := info(node["class_type"])) is None or name in _inputs(description)
    targets = [(node_id, name) for node_id, node in workflow.items() for name in SEED_INPUTS
               if type(node["inputs"].get(name)) is int and declared(node, name)]
    if not targets:
        return 0
    seeds = [randbelow(SEED_LIMIT) for _ in range(count if per_image else 1)]
    source = _seed_list(workflow, prompt_node, prompt_input, seeds, info) if per_image and count > 1 else None
    for node_id, name in targets:
        workflow[node_id]["inputs"][name] = source if source is not None else seeds[0]
    return len(seeds) if source is not None else 1
