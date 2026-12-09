"""What the ComfyUI link keeps from each job: its images in ComfyUI's output/goated-prompter folder, each image's prompt
in a .txt of the same name beside it, and one record per job naming those images, which the Gallery reads.

ComfyUI saves into goated-prompter itself when the workflow saves (its filename_prefix is set before the job is queued).
A workflow that only previews, or saves under a name of its own, has its images copied into goated-prompter here.
An image the owner rejects in the Gallery moves, with its .txt, into goated-prompter/rejected, so goated-prompter itself
stays the set to train on; an image the owner deletes is removed with its .txt.
"""

from datetime import datetime, timezone
import json
from pathlib import Path, PurePath
import re
import secrets

from ..json_store import MAX_STORE_BYTES, atomic_json
from ..options.gallery import REJECT_REASONS

OUTPUT_SUBFOLDER = "goated-prompter"
REJECTED_SUBFOLDER = f"{OUTPUT_SUBFOLDER}/rejected"
_RUN_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{4,16}")
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
MAX_DETAIL_FIELDS = 40
MAX_DETAIL_CHARS = 4000


def new_run_id(now=None):
    """A sortable, unique name for one job's images: 20261130-153012-a1b2."""
    return f"{(now or datetime.now()).strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"


def valid_run_id(value):
    return isinstance(value, str) and _RUN_ID.fullmatch(value) is not None


def save_prefix(run_id):
    """The filename_prefix every saving node of the job gets: ComfyUI writes output/goated-prompter/<run>_00001_.png."""
    return f"{OUTPUT_SUBFOLDER}/{run_id}"


def _is_image(item):
    return (isinstance(item, dict) and isinstance(item.get("filename"), str)
            and PurePath(item["filename"]).suffix.lower() in IMAGE_SUFFIXES and item.get("type") in ("output", "temp"))


def _images_by_node(entry):
    """The job's images per node, in the order ComfyUI made them. A node may list them under a name of its own
    instead of "images" (a preview node that keeps its frames apart from ComfyUI's own), so every list it reports
    counts."""
    nodes = {}
    for node_id, output in (entry.get("outputs") or {}).items():
        lists = [value for value in (output or {}).values() if isinstance(value, list)] if isinstance(output, dict) else []
        images = [item for value in lists for item in value if _is_image(item)]
        if images:
            nodes[str(node_id)] = images
    return nodes


def _in_folder(image, run_id):
    return (image["type"] == "output" and str(image.get("subfolder") or "") == OUTPUT_SUBFOLDER
            and image["filename"].startswith(run_id + "_"))


def chosen_images(entry, run_id):
    """The images a job keeps, per node: those saved in goated-prompter under the run's prefix; when there are none,
    the images it saved elsewhere; when it saved nothing, its previews. Returns (images by node, already in folder)."""
    nodes = _images_by_node(entry)
    for test, in_folder in ((lambda image: _in_folder(image, run_id), True),
                            (lambda image: image["type"] == "output", False),
                            (lambda image: image["type"] == "temp", False)):
        chosen = {node: kept for node, images in nodes.items() if (kept := [image for image in images if test(image)])}
        if chosen:
            return chosen, in_folder
    return {}, True


def _detail_texts(value, label):
    if not isinstance(value, dict) or len(value) > MAX_DETAIL_FIELDS or any(
            not isinstance(key, str) or not isinstance(item, str) or len(key) > 200 or len(item) > MAX_DETAIL_CHARS
            for key, item in value.items()):
        raise ValueError(f"Image details {label} must be at most {MAX_DETAIL_FIELDS} named texts.")
    return dict(value)


def image_details(value):
    """What a tab says one image was made from, kept with it for the Gallery: {"request": text, "entries": {category:
    the vocabulary entry it was dealt}, "scene": {part: the scene's words}}; None when the tab says nothing."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - {"request", "entries", "scene"}:
        raise ValueError("Image details hold only request, entries and scene.")
    request = value.get("request", "")
    if not isinstance(request, str) or len(request) > 10000:
        raise ValueError("Image details request must be text of at most 10000 characters.")
    return {"request": request, "entries": _detail_texts(value.get("entries", {}), "entries"),
            "scene": _detail_texts(value.get("scene", {}), "scene")}


def keep_images(entry, lines, output_dir, run_id, fetch, details=None):
    """Every kept image of a finished job in output/goated-prompter, each with its prompt in a .txt of the same name.

    lines are the prompts in the order the job rendered them, details (optional) what each was made from. A node that
    made a whole number of images per prompt pairs them in order; an image whose prompt cannot be paired gets no .txt,
    an empty prompt and no details. fetch(image) returns the bytes of an image ComfyUI kept outside the folder. Raises
    ValueError when output_dir is not ComfyUI's output folder, OSError when a file cannot be written."""
    folder = Path(output_dir) / OUTPUT_SUBFOLDER
    chosen, in_folder = chosen_images(entry, run_id)
    kept, copied = [], 0
    for images in chosen.values():
        per = len(images) // len(lines) if lines and len(images) % len(lines) == 0 else 0
        for index, image in enumerate(images):
            if in_folder:
                path = folder / image["filename"]
                if not path.is_file():
                    raise ValueError(f"ComfyUI saved {image['filename']}, but it is not in {folder}. "
                                     "Set ComfyUI's output folder in Settings.")
            else:
                copied += 1
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"{run_id}_{copied:05}_{PurePath(image['filename']).suffix or '.png'}"
                with path.open("xb") as file:
                    file.write(fetch(image))
            prompt = lines[index // per] if per else ""
            if prompt:
                path.with_suffix(".txt").write_text(prompt, encoding="utf-8")
            made_from = details[index // per] if per and details else None
            kept.append({"filename": path.name, "subfolder": OUTPUT_SUBFOLDER, "prompt": prompt,
                         **({"details": made_from} if made_from else {})})
    return kept


def rejection(value):
    """A rejected image's reasons, each one of REJECT_REASONS, once; [] when none was picked."""
    if not isinstance(value, list) or any(reason not in REJECT_REASONS for reason in value):
        raise ValueError(f"Reasons are any of: {', '.join(REJECT_REASONS)}.")
    return [reason for reason in REJECT_REASONS if reason in value]


def write_record(renders_dir, record):
    """One job's record: {id, prompt_id, created_at, output_dir, images: [{filename, subfolder, prompt, details?,
    rejected?}]}; a rejected image is in REJECTED_SUBFOLDER and has {"reasons": [...]}."""
    record = validate_record(record)
    atomic_json(Path(renders_dir) / f"{record['id']}.json", record)
    return record


def new_record(run_id, prompt_id, output_dir, images):
    return {"id": run_id, "prompt_id": prompt_id, "output_dir": str(Path(output_dir)),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "images": images}


def validate_record(value):
    if not isinstance(value, dict) or set(value) != {"id", "prompt_id", "created_at", "output_dir", "images"}:
        raise ValueError("Invalid ComfyUI render record.")
    if not valid_run_id(value["id"]) or not all(isinstance(value[key], str) and value[key]
                                                for key in ("prompt_id", "created_at", "output_dir")):
        raise ValueError("Invalid ComfyUI render record.")
    images = value["images"]
    if not isinstance(images, list):
        raise ValueError("Invalid ComfyUI render record images.")
    for image in images:
        if (not isinstance(image, dict) or not {"filename", "subfolder", "prompt"} <= set(image)
                or set(image) - {"filename", "subfolder", "prompt", "details", "rejected"}
                or not all(isinstance(image[key], str) for key in ("filename", "subfolder", "prompt"))
                or image["subfolder"] not in (OUTPUT_SUBFOLDER, REJECTED_SUBFOLDER)
                or (image["subfolder"] == REJECTED_SUBFOLDER) != isinstance(image.get("rejected"), dict)):
            raise ValueError("Invalid ComfyUI render record images.")
        if "details" in image:
            image_details(image["details"])
        if "rejected" in image and (set(image["rejected"]) != {"reasons"} or
                                    rejection(image["rejected"]["reasons"]) != image["rejected"]["reasons"]):
            raise ValueError("Invalid ComfyUI render record images.")
    return value


def _load(path):
    if path.stat().st_size > MAX_STORE_BYTES:
        raise ValueError("The record is too large.")
    record = validate_record(json.loads(path.read_text(encoding="utf-8")))
    if record["id"] != path.stem:
        raise ValueError("The record's id does not match its file name.")
    return record


def read_records(renders_dir):
    """Every readable record, newest first, and how many record files could not be read."""
    records, unreadable = [], 0
    for path in sorted(Path(renders_dir).glob("*.json"), reverse=True):
        try:
            records.append(_load(path))
        except (OSError, ValueError):
            unreadable += 1
    return records, unreadable


def read_record(renders_dir, run_id):
    """One job's record, or None when it is missing or cannot be read."""
    if not valid_run_id(run_id):
        return None
    try:
        return _load(Path(renders_dir) / f"{run_id}.json")
    except (OSError, ValueError):
        return None


def image_file(record, index):
    """The file of a record's image, only when it is still in output/goated-prompter (or its rejected folder, when the
    image was rejected); otherwise None."""
    if not isinstance(index, int) or not 0 <= index < len(record["images"]):
        return None
    image = record["images"][index]
    folder = (Path(record["output_dir"]) / image["subfolder"]).resolve()
    path = (folder / image["filename"]).resolve()
    allowed = Path(record["output_dir"]).resolve() / (REJECTED_SUBFOLDER if image.get("rejected") else OUTPUT_SUBFOLDER)
    return path if path.parent == allowed and folder == allowed and path.is_file() else None


def remove_image(record, index):
    """Delete one image and its .txt for good, from output/goated-prompter or its rejected folder. Returns the record
    without that image (also when its file was already gone); raises ValueError when the index names no image,
    OSError when a file cannot be deleted."""
    if not isinstance(index, int) or not 0 <= index < len(record["images"]):
        raise ValueError("This image is no longer in the Gallery.")
    path = image_file(record, index)
    if path is not None:
        prompt_file = path.with_suffix(".txt")
        path.unlink()
        if prompt_file.is_file():
            prompt_file.unlink()
    return {**record, "images": [image for position, image in enumerate(record["images"]) if position != index]}


def move_image(record, index, reasons):
    """Reject (reasons: a list, maybe empty) or restore (None) one image: it moves with its .txt between
    output/goated-prompter and its rejected folder. Returns the updated record; raises ValueError when the image is
    missing or already there, OSError when a file cannot be moved."""
    reasons = rejection(reasons) if reasons is not None else None  # checked before any file moves
    path = image_file(record, index)
    if path is None:
        raise ValueError("This image is no longer in ComfyUI's output/goated-prompter folder.")
    image = record["images"][index]
    if (reasons is None) == (image.get("rejected") is None):
        raise ValueError("This image is already rejected." if reasons is not None else "This image is not rejected.")
    subfolder = REJECTED_SUBFOLDER if reasons is not None else OUTPUT_SUBFOLDER
    target = Path(record["output_dir"]) / subfolder / image["filename"]
    if target.exists():
        raise ValueError(f"{target} already exists; move or rename it first.")
    target.parent.mkdir(parents=True, exist_ok=True)
    path.rename(target)
    prompt_file = path.with_suffix(".txt")
    if prompt_file.is_file() and not target.with_suffix(".txt").exists():
        prompt_file.rename(target.with_suffix(".txt"))
    moved = {key: value for key, value in image.items() if key != "rejected"}
    moved["subfolder"] = subfolder
    if reasons is not None:
        moved["rejected"] = {"reasons": reasons}
    return {**record, "images": [moved if position == index else item for position, item in enumerate(record["images"])]}
