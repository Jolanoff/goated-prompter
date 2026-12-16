"""User prompt library: one untracked text file per target, searched locally.

Each target has a plain-text file under data/prompt_library/ (or the
GOATED_PROMPTER_LIBRARY_DIR override). Prompts are separated by a line that is
exactly ``---``; lines starting with ``#`` are comments. Files are created on
first app launch, re-read only when they change, and searched with BM25, so even
very large libraries cost milliseconds per request and no model call.
"""

from collections import Counter
import hashlib
import math
import os
from pathlib import Path
import random
import re
import tempfile
import threading

from .config import PROJECT_ROOT
from .options.targets import TARGET_ALIASES, TARGET_MODEL_NAMES, canonical_target
from .output_repetition import anima_tags
from .workspace_store import text

LIBRARY_DIR_ENV = "GOATED_PROMPTER_LIBRARY_DIR"
SEPARATOR = "---"
HEADER = """# Goated Prompter prompt library for {target}
#
# Paste prompts you like for this target model. Separate prompts with a line
# that contains only three dashes:
#
# ---
#
# Lines starting with # are ignored. Blank lines inside a prompt are kept, so
# Anima "tags, blank line, prose" prompts work as they are.
# The first prompt here is the structure every final prompt follows (Template 1),
# so keep your best one first. When your idea or scene matches another prompt,
# the app adds it as a second reference. This file is yours and is never tracked. Use the Prompt
# Library tab to add, edit or delete prompts, or edit this file directly.
"""
_STOPWORDS = frozenset("a an the and or of in on at to with for from by is are was were be her his their its "
                       "she he they it this that as into over under while".split())
_K1, _B = 1.5, 0.75
_lock = threading.Lock()
_cache = {}


def library_directory():
    configured = os.environ.get(LIBRARY_DIR_ENV, "").strip()
    return Path(configured).expanduser() if configured else PROJECT_ROOT / "data" / "prompt_library"


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "-", str(name).casefold()).strip("-") + ".txt"


def library_file_name(target):
    return _slug(canonical_target(target))


def library_path(target, directory=None):
    return Path(directory or library_directory()) / library_file_name(target)


def ensure_library_files(directory=None):
    """Create a commented, empty library file for every target that has none."""
    directory = Path(directory or library_directory())
    directory.mkdir(parents=True, exist_ok=True)
    for target in TARGET_MODEL_NAMES:
        path = directory / library_file_name(target)
        if not path.exists():
            path.write_text(HEADER.format(target=target) + _merged_legacy_prompts(directory, target), encoding="utf-8")


def _merged_legacy_prompts(directory, target):
    """Prompts saved for targets that were merged into this one (Z-Image Base and Turbo into Z-Image), so a new
    library file starts with them; the old files are left untouched."""
    prompts = []
    for legacy in sorted(name for name, current in TARGET_ALIASES.items() if current == target):
        try:
            prompts.extend(parse_library((directory / _slug(legacy)).read_text(encoding="utf-8-sig")))
        except (OSError, UnicodeError):
            continue
    unique = list(dict.fromkeys(prompts))
    return "".join(f"\n{prompt}\n" + (f"\n{SEPARATOR}\n" if index < len(unique) else "")
                   for index, prompt in enumerate(unique, 1))


def parse_library(text):
    """Split library text into prompts, dropping comments and empty blocks."""
    prompts, block = [], []
    for line in str(text or "").splitlines():
        if line.strip() == SEPARATOR:
            prompts.append("\n".join(block).strip())
            block = []
        elif not line.lstrip().startswith("#"):
            block.append(line.rstrip())
    prompts.append("\n".join(block).strip())
    return tuple(prompt for prompt in prompts if prompt)


class LibraryConflict(ValueError):
    """The text file changed since the editor loaded it."""


def _library_bytes(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return b""


def _library_snapshot(target, path, data):
    return {"target": target, "file": path.name, "path": str(path),
            "revision": hashlib.sha256(data).hexdigest(),
            "prompts": parse_library(data.decode("utf-8-sig"))}


def _editable_target(target):
    target = canonical_target(target)
    if target not in TARGET_MODEL_NAMES:
        raise ValueError("Choose a supported target model.")
    return target


def library_snapshot(target, directory=None):
    """Read the editable prompts and a revision of the complete text file."""
    target = _editable_target(target)
    path = library_path(target, directory)
    with _lock:
        try:
            return _library_snapshot(target, path, _library_bytes(path))
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"Cannot read {path.name}. Check its permissions and UTF-8 encoding, then reload.") from exc


def update_library(target, revision, action, *, prompt=None, index=None, directory=None):
    """Change one prompt atomically, retaining comments and all untouched blocks."""
    target = _editable_target(target)
    if action not in {"add", "edit", "delete"}:
        raise ValueError("Unknown library action.")
    if action != "delete":
        prompt = text(prompt, "Prompt").strip().replace("\r\n", "\n").replace("\r", "\n")
        if any(line.strip() == SEPARATOR or line.lstrip().startswith("#") for line in prompt.splitlines()):
            raise ValueError("Lines starting with # and lines containing only --- are reserved by the text library.")
    path = library_path(target, directory)
    temporary = None
    with _lock:
        try:
            original = _library_bytes(path)
            current = _library_snapshot(target, path, original)
            if revision != current["revision"]:
                raise LibraryConflict("Library changed elsewhere. Reload the library before saving; your draft is kept.")
            raw = original.decode("utf-8-sig")
            newline = "\r\n" if "\r\n" in raw else "\n"
            if action == "add":
                if not raw:
                    raw = HEADER.format(target=target)
                raw += (newline if not raw.endswith(("\n", "\r")) else "")
                if current["prompts"]:
                    raw += newline + SEPARATOR + newline
                raw += prompt.replace("\n", newline) + newline
            else:
                if type(index) is not int or not 0 <= index < len(current["prompts"]):
                    raise ValueError("Choose an existing library prompt.")
                lines, blocks, content = raw.splitlines(keepends=True), [], []
                for position, line in enumerate(lines):
                    if line.strip() == SEPARATOR:
                        if content:
                            blocks.append(content)
                        content = []
                    elif line.strip() and not line.lstrip().startswith("#"):
                        content.append(position)
                if content:
                    blocks.append(content)
                first, last = blocks[index][0], blocks[index][-1]
                replacement = prompt.replace("\n", newline) + newline if action == "edit" else ""
                drop = None
                if action == "delete":  # remove one neighbouring separator so no orphan "---" lines pile up
                    drop = next((i for i in range(last + 1, len(lines)) if lines[i].strip() == SEPARATOR), None)
                    if drop is None:
                        drop = next((i for i in range(first - 1, -1, -1) if lines[i].strip() == SEPARATOR), None)
                raw = "".join(
                    "" if position == drop else
                    (replacement if position == first else "")
                    if first <= position <= last and not line.lstrip().startswith("#") else line
                    for position, line in enumerate(lines)
                )
            updated = (b"\xef\xbb\xbf" if original.startswith(b"\xef\xbb\xbf") else b"") + raw.encode("utf-8")
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as file:
                temporary = Path(file.name)
                file.write(updated)
                file.flush()
                os.fsync(file.fileno())
            if _library_bytes(path) != original:
                raise LibraryConflict("Library changed elsewhere. Reload the library before saving; your draft is kept.")
            os.replace(temporary, path)
            _cache.pop(path, None)
            return _library_snapshot(target, path, updated)
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"Cannot update {path.name}. Check its permissions and UTF-8 encoding, then retry.") from exc
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def tokenize(text):
    """Words for search (letters of any script): count tags split ("1girl" -> "girl"), simple plurals folded, stopwords dropped."""
    value = str(text or "").casefold().replace("\\", "").replace("_", " ")
    tokens = []
    for token in re.findall(r"[^\W\d_]+", value):  # letters of any script; digits and underscores split words
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        if token not in _STOPWORDS:
            tokens.append(token)
    return tokens


class LibraryIndex:
    """BM25 index and style profile for one target's prompts."""

    def __init__(self, prompts):
        self.prompts = tuple(prompts)
        self.profile = style_profile(self.prompts)
        self.terms = [Counter(tokenize(prompt)) for prompt in self.prompts]
        self.lengths = [sum(terms.values()) for terms in self.terms]
        self.average = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0
        frequency = Counter(term for terms in self.terms for term in terms)
        total = len(self.prompts)
        self.idf = {term: math.log(1 + (total - count + .5) / (count + .5)) for term, count in frequency.items()}

    def search(self, query, limit=10):
        """Return (score, prompt) pairs with a positive score, best first."""
        wanted = set(tokenize(query))
        if not wanted or not self.prompts:
            return []
        scored = []
        for index, terms in enumerate(self.terms):
            score = 0.0
            for term in wanted & terms.keys():
                count = terms[term]
                norm = _K1 * (1 - _B + _B * self.lengths[index] / (self.average or 1))
                score += self.idf[term] * count * (_K1 + 1) / (count + norm)
            if score > 0:
                scored.append((score, index))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [(score, self.prompts[index]) for score, index in scored[:limit]]


_SECTION_LINE = re.compile(r"^\s*([A-Z][A-Za-z &/-]{2,40}):\s*(?:\S.*)?$")
# Each length picks a point in the library's own spread of prompt lengths, so Maximum Detail
# writes like the user's longest prompts and Short like their shortest, not a scaled median.
LENGTH_QUANTILE = {"Short": .25, "Medium": .5, "Detailed": .75, "Maximum Detail": .9, "Maximum": .9}


def _leading_tags(prompt):
    first = prompt.strip().splitlines()[0] if prompt.strip() else ""
    parts = [part.strip() for part in first.split(",") if part.strip()]
    return len(parts) >= 5 and sum(len(part.split()) for part in parts) / len(parts) <= 3


def style_profile(prompts):
    """Measure how the user's prompts are written: length, structure and section labels. Never their words: a shared
    opening token could be an artist or style tag, and the library teaches form, not look."""
    if not prompts:
        return None
    lengths = sorted(len(prompt.split()) for prompt in prompts)
    sections = [[match[1] for line in prompt.splitlines() if (match := _SECTION_LINE.match(line))] for prompt in prompts]
    sectioned = [labels for labels in sections if len(labels) >= 2]
    tagged = sum(_leading_tags(prompt) for prompt in prompts)
    half = len(prompts) / 2
    structure = ("labeled sections" if len(sectioned) >= half else "a leading tag list, then prose" if tagged >= half
                 else "flowing prose paragraphs" if not sectioned and not tagged else "mixed: some sectioned, some prose")
    labels = Counter(label for found in sectioned for label in dict.fromkeys(found))
    order = list(dict.fromkeys(label for found in sectioned for label in found if labels[label] > len(sectioned) / 2))
    return {"count": len(prompts), "median_words": lengths[len(lengths) // 2], "lengths": lengths, "structure": structure,
            "sections": order if len(sectioned) >= half else []}


def _quantile(values, fraction):
    position = (len(values) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (position - low)


def style_profile_text(profile, length, max_words=None, describe_structure=False):
    """The library's prompt length and the word target for the selected length, never above the target model's
    max_words. The structure comes from the templates shown with it (Template 1); only when they are withheld
    (describe_structure) is the library's structure described instead. No word of a saved prompt is passed on, so
    a shared opening token (an artist or style tag) never becomes an instruction."""
    lengths = profile.get("lengths") or [profile["median_words"]]
    words = max(25, round(_quantile(lengths, LENGTH_QUANTILE.get(length, .75)) / 5) * 5)
    capped = max_words is not None and words > max_words
    words = min(words, max_words) if max_words is not None else words
    spread = (f"from about {lengths[0]} to {lengths[-1]} words, typically {profile['median_words']}"
              if lengths[0] != lengths[-1] else f"about {lengths[0]} words")
    parts = [spread]
    if describe_structure:
        parts.append(f"written as {profile['structure']}")
        if profile["sections"]:
            parts.append("with the sections " + ", ".join(f'"{label}:"' for label in profile["sections"]))
    saved = f"{profile['count']} saved prompt" + ("" if profile["count"] == 1 else "s")
    limit = f", the most this target model uses well" if capped else ""
    return (f"YOUR LIBRARY'S PROMPT FORMAT ({saved}): " + "; ".join(parts) + ". "
            f"Build this prompt at about {words} words for the selected {length} length{limit}.")


def load_library(target, directory=None):
    """Return the cached index for a target, re-reading the file only when it changes."""
    path = library_path(target, directory)
    try:
        stat = path.stat()
    except OSError:
        return LibraryIndex(())
    key = (stat.st_mtime_ns, stat.st_size)
    with _lock:
        cached = _cache.get(path)
        if cached is not None and cached[0] == key:
            return cached[1]
    try:
        prompts = parse_library(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError):
        return LibraryIndex(())
    index = LibraryIndex(prompts)
    with _lock:
        _cache[path] = (key, index)
    return index


def pick_references(target, query, count=2, pool=10, rng=None, directory=None):
    """Pick ``count`` library prompts. The library's first prompt always comes first: it is the structure every prompt
    follows (Template 1), so a run's structure never depends on which saved prompt a request's words happen to match.
    The rest are random picks among the best matches, topped up with other saved prompts.

    References teach the user's style, so any saved prompt beats the built-in example;
    matching ones come next because they also fit the subject.
    """
    rng = rng or random
    index = load_library(target, directory)
    if not index.prompts or count < 1:
        return ()
    first, rest = index.prompts[0], count - 1
    matches = [prompt for _score, prompt in index.search(query, pool) if prompt != first]
    picks = rng.sample(matches, rest) if len(matches) > rest else matches
    others = [prompt for prompt in index.prompts if prompt != first and prompt not in matches]
    picks += rng.sample(others, min(rest - len(picks), len(others)))
    return (first, *picks)


def library_profile(target, directory=None):
    """The style profile of a target's library, or None when it is empty."""
    return load_library(target, directory).profile


def library_status(target, directory=None):
    path = library_path(target, directory)
    return {"target": canonical_target(target), "file": path.name, "path": str(path),
            "exists": path.exists(), "count": len(load_library(target, directory).prompts)}


def pick_scenarios(target, query, count, rng=None, directory=None):
    """Choose ``count`` saved prompts to recast (Builder Remix): best matches first, shuffled, then the rest.

    Prompts repeat only when the library holds fewer than ``count`` prompts.
    """
    rng = rng or random.Random()
    index = load_library(target, directory)
    if not index.prompts or count < 1:
        return ()
    matches = index.search(query, max(3 * count, 10))
    best = matches[0][0] if matches else 0
    # Shuffle within strong matches (at least half the best score) so runs vary without
    # trading a clear match for a weak one; weaker matches come next, then the rest.
    strong = [prompt for score, prompt in matches if score >= best / 2]
    weak = [prompt for score, prompt in matches if score < best / 2]
    rng.shuffle(strong)
    rng.shuffle(weak)
    ranked = strong + weak
    taken = set(ranked)
    rest = [prompt for prompt in index.prompts if prompt not in taken]
    rng.shuffle(rest)
    ordered = ranked + rest
    return tuple(ordered[position % len(ordered)] for position in range(count))


def _prose(text):
    """Drop the leading tag inventory so shared tags are not treated as copied prose."""
    value, position = str(text or ""), 0
    for tag in anima_tags(value):
        found = value.find(tag, position)
        if found < 0:
            break
        position = found + len(tag)
    return value[position:]


def copied_reference(text, references, words=10, allowed=()):
    """The first run of ``words`` consecutive words that the prose of ``text`` repeats from a reference's prose, as
    text ("" when none, so it reads as False). A run that also occurs in ``allowed`` (the request's own wording, which
    the prompt is meant to keep) is not a copy."""
    tokens = re.findall(r"[a-z0-9]+", _prose(text).casefold())
    runs = {tuple(tokens[index:index + words]) for index in range(len(tokens) - words + 1)}
    shared = set()
    for own in allowed:
        source = re.findall(r"[a-z0-9]+", str(own or "").casefold())
        shared.update(tuple(source[index:index + words]) for index in range(len(source) - words + 1))
    for reference in references:
        source = re.findall(r"[a-z0-9]+", _prose(reference).casefold())
        for index in range(len(source) - words + 1):
            run = tuple(source[index:index + words])
            if run in runs and run not in shared:
                return " ".join(run)
    return ""
