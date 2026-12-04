"""What the Gallery shows and does: only images named by the ComfyUI link's job records that are still in
output/goated-prompter (or its rejected folder), and rejecting, restoring or deleting one of them."""

import threading

from ...backends.comfyui_renders import (image_file, move_image, read_record, read_records, rejection, remove_image,
                                         write_record)
from ...options.gallery import REJECT_REASONS

_CHANGES = threading.Lock()  # one record change at a time


def gallery(renders_dir):
    """Each job's images that still exist, newest job first, how many records could not be read, and the reasons an
    image can be rejected for."""
    records, unreadable = read_records(renders_dir)
    runs = []
    for record in records:
        images = [{"index": index, "filename": image["filename"], "prompt": image["prompt"],
                   "details": image.get("details"), "rejected": (image.get("rejected") or {}).get("reasons"),
                   "url": f"/api/gallery/images/{record['id']}/{index}"}
                  for index, image in enumerate(record["images"]) if image_file(record, index) is not None]
        if images:
            runs.append({"id": record["id"], "created_at": record["created_at"], "images": images})
    return {"runs": runs, "unreadable": unreadable, "reasons": list(REJECT_REASONS)}


def gallery_image(renders_dir, run_id, index):
    """The file of one Gallery image, or None when the job, the image or its file is not there."""
    record = read_record(renders_dir, run_id)
    return image_file(record, index) if record is not None else None


def _record(renders_dir, run_id):
    record = read_record(renders_dir, run_id)
    if record is None:
        raise ValueError("This run is no longer in the Gallery.")
    return record


def reject(renders_dir, run_id, index, reasons):
    """Move one image and its prompt file into the rejected folder, with the reasons picked (maybe none)."""
    with _CHANGES:
        record = _record(renders_dir, run_id)
        moved = move_image(record, index, rejection(reasons))
        try:
            write_record(renders_dir, moved)
        except (OSError, ValueError):
            move_image(moved, index, None)  # put the files back so the record still matches them
            raise


def restore(renders_dir, run_id, index):
    """Move a rejected image and its prompt file back into output/goated-prompter."""
    with _CHANGES:
        record = _record(renders_dir, run_id)
        moved = move_image(record, index, None)
        try:
            write_record(renders_dir, moved)
        except (OSError, ValueError):
            move_image(moved, index, (record["images"][index].get("rejected") or {}).get("reasons") or [])
            raise


def delete(renders_dir, run_id, index):
    """Delete one image and its prompt file for good; its job's record stops naming it."""
    with _CHANGES:
        write_record(renders_dir, remove_image(_record(renders_dir, run_id), index))


def set_reasons(renders_dir, run_id, index, reasons):
    """Change why a rejected image was rejected."""
    with _CHANGES:
        record = _record(renders_dir, run_id)
        if not 0 <= index < len(record["images"]) or not record["images"][index].get("rejected"):
            raise ValueError("Only a rejected image has reasons.")
        images = [dict(image) for image in record["images"]]
        images[index]["rejected"] = {"reasons": rejection(reasons)}
        write_record(renders_dir, {**record, "images": images})
