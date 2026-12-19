"""Aspect ratios and exact image sizes ComfyUI renders at."""

import re

# The shape ComfyUI renders in (Auto leaves the workflow's own size).
ASPECT_RATIO_NAMES = ("Auto", "1:1", "4:5", "3:4", "2:3", "9:16", "5:4", "4:3", "3:2", "16:9")
# Or an exact size, "WIDTHxHEIGHT": each side from MIN_SIDE to MAX_SIDE pixels in steps of SIDE_STEP, which every image
# model ComfyUI runs accepts.
MIN_SIDE, MAX_SIDE, SIDE_STEP = 256, 4096, 16
_SIZE = re.compile(r"\s*(\d{1,5})\s*[x×]\s*(\d{1,5})\s*", re.IGNORECASE)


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
