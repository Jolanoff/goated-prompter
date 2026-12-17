"""Layer 3a: objective checks on one side's live outputs, computed the same way for the old and the new code.

Guard checks must never get worse (a lost prompt, a broken format). Aim checks show whether the output got more
varied. Hint checks read word patterns and point at prompts to read; they never decide the verdict. Info checks report
time, model calls and length. Each check is a number per case and a total; nothing here judges taste or follows the
request's meaning: that needs a review.
"""

import itertools
import json
import re
import statistics

# (name, what it measures, "guard": must not get worse / "aim": should improve / "hint": a word-pattern pointer /
# "info": reported only, True when higher is better)
CHECKS = (
    ("written", "share of runs that got a prompt", "guard", True),
    ("format_ok", "share of prompts already in the target's final form (its format check accepts them unchanged)",
     "guard", True),
    ("prompt_similarity", "how alike a Builder case's prompts are across its seeds, 0 to 1", "aim", False),
    ("words", "average prompt length in words", "info", True),
    ("seconds", "average time per run in seconds (more retries cost time)", "info", False),
    ("calls_per_image", "model calls per prompt, every stage and retry counted", "info", False),
    ("tokens_per_image", "tokens read and written per prompt, as the model server counts them", "info", False),
    ("failed_calls", "model calls per run that ended in an error", "info", False),
    ("request_words_echoed", "share of the request's own words repeated in the prompts (told, not shown; a hint)", "info", False),
    ("shot_named", "share of prompts that name a shot size instead of showing the framing (a hint)", "info", False),
    ("extent_shown", "share of prompts that say how far bodies reach in the frame and what is around them (a hint)", "info", True),
)

# Framing hints: a named shot size ("medium shot") versus framing shown through what is visible (feet on the floor,
# knees on a mattress, something in the foreground or background).
SHOT_NAME = re.compile(r"\b(?:(?:extreme |medium |full[- ]body |wide |long |cowboy )?close[- ]?up|(?:medium|wide|long|"
                       r"full[- ]body|cowboy|establishing|two|three)[- ]shot|mid[- ]shot)\b", re.IGNORECASE)
EXTENT = re.compile(r"\b(?:feet|foot|toes|ankles?|knees?|shins?|soles?|floor|ground|mattress|from (?:the )?head|"
                    r"foreground|background)\b", re.IGNORECASE)


def _framing(prompts):
    if not prompts:
        return {"shot_named": None, "extent_shown": None}
    return {"shot_named": round(sum(bool(SHOT_NAME.search(prompt)) for prompt in prompts) / len(prompts), 3),
            "extent_shown": round(sum(len(set(match.casefold() for match in EXTENT.findall(prompt))) >= 2
                                      for prompt in prompts) / len(prompts), 3)}


def _words(text):
    return set(re.findall(r"[a-z0-9]+", str(text or "").casefold())) - {"a", "an", "the", "and", "of", "in", "on",
                                                                          "with", "his", "her", "their", "to", "is"}


def _jaccard(a, b):
    a, b = _words(a), _words(b)
    return len(a & b) / max(1, len(a | b)) if a and b else 0.0


def _format_ok(prompt, target, normalize):
    """Whether the prompt is already in the target's final form: the target's normalizer accepts it and returns it
    unchanged (a container it had to unwrap, or a caption it had to repair, is not final), spacing and JSON layout
    aside."""
    if normalize is None:
        return None
    if not prompt.strip():
        return False
    try:
        result = normalize(prompt, target, mode="Enhance")
    except (ValueError, TypeError, KeyError):
        return False
    return isinstance(result, str) and _same_text(result, prompt)


def _same_text(first, second):
    """Whether two prompts are the same text, ignoring spacing, or the same JSON value."""
    try:
        return json.loads(first) == json.loads(second)
    except ValueError:
        return " ".join(first.split()) == " ".join(second.split())


def _echoed(request, prompts):
    """Share of the request's longer words that the prompts repeat word for word, averaged over the prompts."""
    words = {word for word in _words(request) if len(word) > 3}
    if not words or not prompts:
        return None
    return round(sum(len(words & _words(prompt)) / len(words) for prompt in prompts) / len(prompts), 3)


def case_checks(row, normalize=None):
    """{check: value} for one case run (None when a check does not apply)."""
    calls = row.get("calls")  # recorded from the backend's activity events; older runs have none
    tokens = [sum(value or 0 for value in call["tokens"].values()) for call in calls or () if call.get("tokens")]
    return {**_case_checks(row, normalize), "seconds": row.get("seconds"),
            "calls_per_image": len(calls) if calls else None,
            "tokens_per_image": sum(tokens) if tokens else None,
            "failed_calls": sum(call.get("outcome") != "ok" for call in calls) if calls else None}


def stage_calls(side):
    """{stage: {"calls", "failed", "tokens"}} over every run of one side, from the recorded model calls; a stage that
    fails or calls the model more often shows where the time goes."""
    stages = {}
    for row in side["cases"]:
        for call in row.get("calls") or ():
            stage = re.sub(r":(?:format_retry|retry)$", "", call.get("stage") or "final")
            entry = stages.setdefault(stage, {"calls": 0, "failed": 0, "tokens": 0})
            entry["calls"] += 1
            entry["failed"] += call.get("outcome") != "ok"
            entry["tokens"] += sum(value or 0 for value in (call.get("tokens") or {}).values())
    return dict(sorted(stages.items()))


def _case_checks(row, normalize=None):
    case, output = row["case"], row.get("output") or {}
    target = case.get("target", "Generic")
    prompt = output.get("prompt", "") if row.get("ok") else ""
    return {"written": 1.0 if prompt.strip() else 0.0, "format_ok": _format_ok(prompt, target, normalize) if prompt else 0.0,
            "prompt_similarity": None, "words": len(prompt.split()) if prompt else None,
            "request_words_echoed": _echoed(case.get("idea", ""), [prompt] if prompt else []),
            **_framing([prompt] if prompt else [])}


AIM_STEP = 0.05  # an aim or hint check must move at least this much to count
INFO_STEP = 0.1  # an info check must move at least this share of its old value to count


def _run_keys(rows):
    """One key per run, "<case> / seed <seed>", with " (run 2)" and on when a case and seed come back more than once,
    so no run overwrites another."""
    keys, seen = [], {}
    for row in rows:
        key = f"{row['id']} / seed {row['seed']}"
        seen[key] = seen.get(key, 0) + 1
        keys.append(key if seen[key] == 1 else f"{key} (run {seen[key]})")
    return keys


def side_checks(side, normalize=None):
    """{"cases", "totals", "noise"} for one side. noise: the standard error of each total, from how much a check
    moves between seeds of the same request (compare prefers the paired differences between the two sides)."""
    keys = _run_keys(side["cases"])
    cases = {key: case_checks(row, normalize) for key, row in zip(keys, side["cases"])}
    # A Builder case writes one prompt per seed: its variety is how alike those prompts are across the seeds.
    builder = {}
    for row in side["cases"]:
        if row.get("ok") and (row.get("output") or {}).get("prompt", "").strip():
            builder.setdefault(row["id"], []).append(row["output"]["prompt"])
    for key, row in zip(keys, side["cases"]):
        found = builder.get(row["id"], [])
        if len(found) > 1:
            pairs = list(itertools.combinations(found, 2))
            cases[key]["prompt_similarity"] = round(sum(_jaccard(a, b) for a, b in pairs) / len(pairs), 3)
    by_case = {}
    for key, row in zip(keys, side["cases"]):
        by_case.setdefault(row["id"], []).append(cases[key])
    totals, noise = {}, {}
    for name, *_ in CHECKS:
        values = [value[name] for value in cases.values() if value.get(name) is not None]
        totals[name] = round(sum(values) / len(values), 3) if values else None
        # Standard error of the total: the spread between seeds of the same request, over the number of runs.
        deviations = [(run - sum(found) / len(found)) ** 2 for runs in by_case.values()
                      if len(found := [item[name] for item in runs if item.get(name) is not None]) > 1 for run in found]
        degrees = sum(len(found) - 1 for runs in by_case.values()
                      if len(found := [item[name] for item in runs if item.get(name) is not None]) > 1)
        noise[name] = round((sum(deviations) / degrees) ** .5 / len(values) ** .5, 3) if degrees and values else 0.0
    return {"cases": cases, "totals": totals, "noise": noise}


def _paired_noise(baseline, candidate, name):
    """Twice the standard error of the per-run differences (new minus old) of runs both sides have, or None with fewer
    than two such runs. The two sides run the same requests and seeds, so the differences are paired. A rough guide
    for few runs, not a confidence level."""
    old, new = baseline.get("cases") or {}, candidate.get("cases") or {}
    differences = [new[key][name] - old[key][name] for key in old.keys() & new.keys()
                   if old[key].get(name) is not None and new[key].get(name) is not None]
    return round(2 * statistics.stdev(differences) / len(differences) ** .5, 3) if len(differences) > 1 else None


def compare(baseline, candidate):
    """[{check, about, kind, baseline, candidate, noise, change}] on the totals. change is "better", "worse",
    "same" (no real move: within noise, an aim or hint check moving less than AIM_STEP, an info check moving less
    than INFO_STEP of its old value) or "n/a". Info changes are shown, and the verdict only notes them."""
    rows = []
    for name, about, kind, higher in CHECKS:
        old, new = baseline["totals"].get(name), candidate["totals"].get(name)
        noise = _paired_noise(baseline, candidate, name)
        if noise is None:  # too few paired runs: the spread between seeds of the same request, from both sides
            noise = round(2 * (((baseline.get("noise") or {}).get(name, 0.0)) ** 2
                               + ((candidate.get("noise") or {}).get(name, 0.0)) ** 2) ** .5, 3)
        step = {"aim": AIM_STEP, "hint": AIM_STEP, "info": INFO_STEP * abs(old or 0)}.get(kind, 1e-9)
        if old is None or new is None:
            change = "n/a"
        elif abs(new - old) <= (step if kind == "guard" else max(noise, step)):  # a guard change is never noise
            change = "same"
        else:
            change = "better" if (new > old) == higher else "worse"
        rows.append({"check": name, "about": about, "kind": kind, "baseline": old, "candidate": new, "noise": noise,
                     "change": change})
    return rows


def per_request(baseline, candidate):
    """{request id: {"baseline": {check: seed average}, "candidate": {...}}}."""
    def averages(side):
        grouped = {}
        for key, values in side["cases"].items():
            grouped.setdefault(key.rsplit(" / seed ", 1)[0], []).append(values)
        return {case: {name: (round(sum(found) / len(found), 3) if (found := [run[name] for run in runs
                                                                              if run.get(name) is not None]) else None)
                       for name, *_ in CHECKS} for case, runs in grouped.items()}
    old, new = averages(baseline), averages(candidate)
    return {case: {"baseline": old.get(case, {}), "candidate": new.get(case, {})} for case in new}
