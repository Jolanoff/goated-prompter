"""Prompt Variations: many prompts from one reference prompt and the user's instructions.

One generation session per batch keeps the model loaded. An optional brainstorm call suggests one idea per
variation; every variation is then written on its own, always from the original reference. The application
distributes pack entries, spots duplicates and publishes each result as soon as it is written.
"""

from dataclasses import replace
import random

from ...backends.base import BackendGenerationError, GoatedPrompterError
from ...backends.factory import create_backend
from ...contracts import PromptInstruction, effective_model_family
from ...director_profiles import resolve_director_config
from ...local_jobs import JobCancelled
from ...options.variations import INHERIT_LENGTH, MATCH_REFERENCE
from ...prompting.output import OUTPUT_CONTRACT, output_contract
from ...prompting.styles import style_guidance
from ...prompting.target_models import get_model_adapter, get_target_capabilities, resolve_target_length
from .prompting import (
    build_brainstorm_messages, build_variation_messages, variation_format_note, variation_item_text,
    variation_variety_note,
)
from .contract import MAX_ERROR_CHARS
from .service import generate_validated_prompt, source_mode
from .variety import already_used, distribute, find_duplicate, parse_ideas, used_summary

# A batch stops after this many variations fail in a row: the engine is not answering usefully.
MAX_FAILURES_IN_A_ROW = 2


def resolve_target(workflow):
    """Return the target whose output rules apply and whether the batch converts the reference to it."""
    reference = workflow["reference_target"] or "Generic"
    chosen = workflow["target"]
    if chosen in (MATCH_REFERENCE, reference):
        return reference, False
    return chosen, True


def should_brainstorm(workflow, assignments):
    """Auto runs the idea call only for open requests: more than one variation, not Change only, and not when the
    user's lists already give every variation its own entries."""
    if workflow["regenerate"] is not None or workflow["brainstorm"] == "Off":
        return False
    if workflow["brainstorm"] == "On":
        return True
    return (workflow["count"] > 1 and workflow["usage"] != "Change only"
            and not (workflow["lists"] and all(assignments)))


class VariationService:
    def __init__(self, config, checkpoint, rng=None):
        self.config, self.checkpoint = config, checkpoint
        self.rng = rng or random.Random()

    def run(self, request, workflow, progress, publish):
        """Write the batch. ``publish(result)`` receives the whole result after every change. Returns the final
        result and the completion message."""
        target, convert = resolve_target(workflow)
        regenerate = workflow["regenerate"]
        if regenerate is None:
            numbers = list(range(1, workflow["count"] + 1))
            assignments = distribute(workflow["lists"], workflow["count"], self.rng)
            others, total = {}, workflow["count"]
        else:
            numbers, assignments = [regenerate["number"]], [regenerate["entries"]]
            others = {other["number"]: other["prompt"] for other in regenerate["others"]}
            total = regenerate["total"] or max([regenerate["number"], *others])
        items = [{"number": number, "status": "waiting", "prompt": "", "entries": entries, "similar_to": None,
                  "error": None, "idea": regenerate["idea"] if regenerate else None}
                 for number, entries in zip(numbers, assignments)]
        result = {"ok": True, "kind": "variations", "total": len(items), "items": items, "brainstorm": "skipped",
                  "target": target, "regenerate": regenerate is not None, "backend": None}

        def share():
            publish({**result, "items": [dict(item) for item in items]})

        share()
        progress("Starting the prompt engine for variations…")
        try:
            effective, profile = resolve_director_config(self.config, request)
            backend = create_backend(effective)
            family = effective_model_family(request, profile, effective)
            result["backend"] = backend.name
            with backend.generation_session() as session:
                if should_brainstorm(workflow, assignments):
                    ideas = self._brainstorm(session, workflow, family, progress)
                    result["brainstorm"] = "used" if ideas else "failed"
                    for item, idea in zip(items, ideas):
                        item["idea"] = idea
                    share()
                self._write_all(session, workflow, family, target, convert, items, others, total, progress, share)
        except Exception:
            # Engine setup failed, cancelled, stopped or crashed: every unfinished card becomes "not written",
            # finished ones stay.
            for item in items:
                if item["status"] in {"waiting", "writing"}:
                    item["status"] = "stopped"
            share()
            raise
        done = sum(item["status"] == "done" for item in items)
        if not done:
            raise BackendGenerationError(next((item["error"] for item in items if item["error"]),
                                              "No variation was written."))
        if done < len(items):
            reason = f"Wrote {done} of {len(items)} variations."
        else:
            reason = "Variation rewritten." if regenerate else f"Wrote {done} variations."
        return {**result, "items": [dict(item) for item in items]}, reason

    def _brainstorm(self, session, workflow, family, progress):
        progress("Brainstorming ideas")
        system, user = build_brainstorm_messages(
            workflow["reference"], workflow["instructions"], workflow["usage"], workflow["count"], workflow["behavior"],
            [item["name"] + (f" ({item['description']})" if item["description"] else "") for item in workflow["lists"]],
            workflow["locks"], "" if workflow["style"] == "Auto" else workflow["style"]
            + (f" (capture: {workflow['capture']})" if workflow["capture"] != "Auto" else ""))
        instruction = PromptInstruction(system_message=system, user_message=user, model_family=family,
                                        diagnostic_stage="variations:brainstorm")
        try:
            self.checkpoint()
            raw = session.generate(instruction)
        except GoatedPrompterError as exc:
            self.checkpoint()
            progress(f"Brainstorm failed; writing without ideas. {exc}")
            return []
        ideas = parse_ideas(raw, workflow["count"])
        if not ideas:
            progress("The brainstorm answer could not be read; writing without ideas.")
        return ideas

    def _write_all(self, session, workflow, family, target, convert, items, others, total, progress, share):
        reference = workflow["reference"]
        # Mandatory output rules: the target's own format when it has one or when converting, else plain prompt text.
        contract = output_contract(target) if convert or get_target_capabilities(target).output_format != "text" \
            else OUTPUT_CONTRACT
        length = "" if workflow["length"] == INHERIT_LENGTH else resolve_target_length(target, workflow["length"])
        adapter = get_model_adapter(target) if convert else ""
        # "Auto" keeps the reference's own look; Builder's style text is added only for a chosen style.
        style = style_guidance(workflow["style"], workflow["capture"])
        mode = source_mode(reference)

        def instruction(item, earlier, note=""):
            # Only the last user part differs between variations, so the engine can reuse the processed start.
            item_text = variation_item_text(item["number"], total, idea=item["idea"], entries=item["entries"],
                                            used=already_used(earlier.values(), reference), note=note)
            system, user = build_variation_messages(reference, workflow["instructions"], workflow["usage"], item_text,
                                                    workflow["behavior"], locks=workflow["locks"], style=style,
                                                    target=adapter, length=length, contract=contract)
            return PromptInstruction(system_message=system, user_message=user, model_family=family,
                                     diagnostic_stage="variations:write", max_tokens=None, unlimited_tokens=True)

        def repair(current, error):
            return replace(current, user_message=current.user_message + "\n\n" + variation_format_note(error, contract),
                           diagnostic_stage=current.diagnostic_stage + ":format_retry")

        def write(item, earlier, note=""):
            return generate_validated_prompt(session, instruction(item, earlier, note), target, self.checkpoint,
                                             progress, repair, label=f"Variation {item['number']}", mode=mode)

        failures = 0
        for position, item in enumerate(items, start=1):
            self.checkpoint()
            earlier = {**others, **{other["number"]: other["prompt"] for other in items if other["status"] == "done"}}
            item["status"] = "writing"
            share()
            progress(f"Writing variation {position} of {len(items)}" if len(items) > 1 else
                     f"Writing variation {item['number']}")
            try:
                prompt = write(item, earlier)
            except GoatedPrompterError as exc:
                self.checkpoint()
                item.update(status="failed", error=str(exc)[:MAX_ERROR_CHARS])
                failures += 1
                share()
                if failures >= MAX_FAILURES_IN_A_ROW:
                    progress("Stopping: the engine failed twice in a row. Finished variations are kept.")
                    for rest in items:
                        if rest["status"] == "waiting":
                            rest["status"] = "stopped"
                    share()
                    return
                continue
            failures = 0
            duplicate = find_duplicate(prompt, earlier, reference)
            if duplicate is not None:
                progress(f"Variation {item['number']} was too close to variation {duplicate}; writing it again")
                # The valid first answer is kept, marked as similar, unless the retry succeeds.
                item.update(prompt=prompt, similar_to=duplicate)
                try:
                    retry = write(item, earlier, variation_variety_note(used_summary(earlier[duplicate], reference)))
                except Exception as exc:
                    item["status"] = "done"
                    if not isinstance(exc, GoatedPrompterError):
                        raise
                    self.checkpoint()
                else:
                    prompt, duplicate = retry, find_duplicate(retry, earlier, reference)
            item.update(status="done", prompt=prompt, similar_to=duplicate)
            share()
