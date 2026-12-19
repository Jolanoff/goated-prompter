"""Opt-in real-engine check for Refine › Prompt Variations.

Runs each batch in ``tests/gpu/fixtures/variations.json`` through the production VariationService with built-in
instructions and writes every prompt, idea, list entry and per-call timing to ``--out`` for reading.

    python -m tests.gpu.variations --config <model-config.json> --profile gemmaq4 --out <results.json> [--case id ...]

One generation session wraps the whole run, so the model loads once and is released at the end.
"""

import argparse
import json
import re
from pathlib import Path
import sys
import time

from tests.gpu.common import capture
from tests.support.safety import private_storage_guard

FIXTURE = Path(__file__).parent / "fixtures" / "variations.json"


def run_batch(case, config, profile):
    from goated_prompter.contracts import GoatedPrompterRequest
    from goated_prompter.features.refine.contract import validate_variation_request
    from goated_prompter.features.refine.prompting import builtin_variation_instructions
    from goated_prompter.features.refine.variations import VariationService, resolve_target
    workflow = validate_variation_request(case["request"])
    workflow["behavior"] = builtin_variation_instructions()
    target, _converts = resolve_target(workflow)
    request = GoatedPrompterRequest(idea=workflow["reference"], target_model=target, prompt_model="Custom",
                                    director_profile=profile, director_keep_model_loaded=False)
    calls, log, started = [], [], time.perf_counter()

    def progress(message):
        log.append(f"{time.perf_counter() - started:6.1f}s {message}")
        print(f"    {message}", flush=True)

    row = {"id": case["id"], "covers": case["covers"], "request": case["request"], "log": log,
           "requested": case.get("expected_count", case["request"]["count"]), "done": 0}
    try:
        result, reason = VariationService({**config, "_activity_callback": lambda event: capture(calls, event)},
                                          lambda: None).run(request, workflow, progress, lambda _result: None)
        row.update(ok=True, reason=reason, brainstorm=result["brainstorm"], items=result["items"])
        # Whole words a replaced medium or subject leaves behind (an optional plural "s"), and required text kept.
        for item in row["items"]:
            text = item["prompt"].lower()
            item["leftovers"] = [word for word in case.get("absent", [])
                                 if re.search(r"\b" + re.escape(word.lower()) + r"s?\b", text)]
            item["missing_kept"] = [kept for kept in case.get("keep", []) if kept not in item["prompt"]]
            item["missing_present"] = [word for word in case.get("present", [])
                                       if not re.search(r"\b" + re.escape(word.lower()) + r"s?\b", text)]
        row["done"] = sum(item["status"] == "done" for item in row["items"])
    except Exception as error:  # a failed batch is a result to report, not the end of the run
        row.update(ok=False, error=f"{type(error).__name__}: {error}")
    row["seconds"] = round(time.perf_counter() - started, 1)
    row["calls"] = [{"stage": call.get("stage"), "seconds": round(call.get("latency_seconds") or 0, 1),
                     "finish_reason": call.get("finish_reason"), "usage": call.get("usage"),
                     "brainstorm_answer": call["raw"] if str(call.get("stage")).endswith("brainstorm") else None}
                    for call in calls]
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True, help="Model config JSON (the app's config format).")
    parser.add_argument("--profile", required=True, help="Prompt engine profile id under the models folder.")
    parser.add_argument("--out", required=True)
    parser.add_argument("--case", action="append", help="Run only these case ids.")
    args = parser.parse_args(argv)
    from goated_prompter.backends.factory import create_backend
    from goated_prompter.config import load_config
    from goated_prompter.contracts import GoatedPrompterRequest
    from goated_prompter.director_profiles import resolve_director_config
    config = load_config(Path(args.config))
    every = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
    unknown = set(args.case or ()) - {case["id"] for case in every}
    if unknown:
        parser.error(f"Unknown case ids: {', '.join(sorted(unknown))}")
    cases = [case for case in every if not args.case or case["id"] in args.case]
    effective, _ = resolve_director_config(config, GoatedPrompterRequest(
        idea="x", prompt_model="Custom", director_profile=args.profile))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    results = {"profile": args.profile, "cases": []}
    with create_backend(effective).generation_session():
        for case in cases:
            print(f"[{case['id']}]", flush=True)
            results["cases"].append(run_batch(case, config, args.profile))
            out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    # Running is not judging: a zero exit only says every batch finished; read the prompts for quality.
    return 0 if all(row.get("ok") and row["done"] == row["requested"] for row in results["cases"]) else 1


if __name__ == "__main__":
    sys.addaudithook(private_storage_guard)
    sys.exit(main())
