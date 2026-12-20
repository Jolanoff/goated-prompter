"""Prompt Variations: many prompts from one reference prompt and the user's instructions.

One generation session per batch keeps the model loaded. An optional brainstorm call suggests one idea per
variation. Writers work from the original reference or a shared writing outline. The application
distributes pack entries, spots duplicates and publishes each result as soon as it is written.
"""

from dataclasses import replace
import random

from ...backends.base import BackendGenerationError, GoatedPrompterError
from ...backends.factory import create_backend
from ...contracts import PromptInstruction, effective_model_family
from ...director_profiles import resolve_director_config
from ...local_jobs import JobCancelled
from ...options.variations import (
    CHANGE_REQUESTED, INHERIT_LENGTH, INHERIT_STRUCTURE, MATCH_REFERENCE,
)
from ...planning.semantic_validation import (
    SemanticValidationError, invariant_contract, repair_contract, review_candidate,
)
from ...prompting.output import OUTPUT_CONTRACT, output_contract
from ...prompting.target_models import get_model_adapter, get_target_capabilities, resolve_target_length
from .prompting import (
    build_brainstorm_messages, build_structure_messages, build_variation_messages, edit_requirements,
    variation_format_note, variation_item_text, variation_variety_note, writing_outline,
)
from .contract import MAX_ERROR_CHARS
from .service import generate_validated_prompt, source_mode
from .variety import (
    distribute, earlier_prompts, find_duplicate, parse_ideas, used_summary, variation_seed,
)

# A batch stops after this many variations fail in a row: the engine is not answering usefully.
MAX_FAILURES_IN_A_ROW = 2
# An edit gets one targeted correction, followed by the same checks as the first draft.
MAX_EDIT_CORRECTIONS = 1
# Earlier cards are numbered. Keep the sample distinct from those numbers when checking for copies.
REFERENCE_KEY = "reference"


def resolve_target(workflow):
    """Return the target whose output rules apply and whether the batch converts the reference to it."""
    reference = workflow["reference_target"] or "Generic"
    chosen = workflow["target"]
    if chosen in (MATCH_REFERENCE, reference):
        return reference, False
    return chosen, True


def should_brainstorm(workflow, assignments):
    """Auto plans ideas for open batches without a full set of list assignments."""
    if workflow["regenerate"] is not None or workflow["brainstorm"] == "Off":
        return False
    if workflow["brainstorm"] == "On":
        return True
    return (workflow["count"] > 1 and workflow["usage"] != CHANGE_REQUESTED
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
        seed = workflow.get("seed")
        rng = self.rng if seed is None else random.Random(seed)

        def make_items(numbers, assignments, ideas):
            return [{"number": number, "status": "waiting", "prompt": "", "entries": entries, "similar_to": None,
                     "error": None, "idea": idea} for number, entries, idea in zip(numbers, assignments, ideas)]

        if regenerate is None:
            assignments = distribute(workflow["lists"], workflow["count"], rng)
            items = make_items(range(1, workflow["count"] + 1), assignments, [None] * workflow["count"])
            others, total = {}, workflow["count"]
        else:
            assignments = [regenerate["entries"]]
            items = make_items([regenerate["number"]], assignments, [regenerate["idea"]])
            others = {other["number"]: other["prompt"] for other in regenerate["others"]}
            total = regenerate["total"] or max([regenerate["number"], *others])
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
            workflow["locks"], workflow["style"], workflow["capture"])
        instruction = PromptInstruction(system_message=system, user_message=user, model_family=family,
                                        diagnostic_stage="variations:brainstorm",
                                        seed=variation_seed(workflow.get("seed"), 0))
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

    def _outline(self, session, reference, family, progress):
        progress("Reading the reference's writing structure")
        system, user = build_structure_messages(reference)
        instruction = PromptInstruction(system_message=system, user_message=user, model_family=family,
                                        diagnostic_stage="variations:structure")
        self.checkpoint()
        session.validate_instruction(instruction)
        outline = session.generate(instruction).strip()
        self.checkpoint()
        if not outline or find_duplicate(outline, {REFERENCE_KEY: reference}, "") is not None:
            raise BackendGenerationError("The engine did not produce a separate writing outline. Try again.")
        return writing_outline(reference, outline)

    def _write_all(self, session, workflow, family, target, convert, items, others, total, progress, share):
        reference = workflow["reference"]
        structure_only = workflow["usage"] == INHERIT_STRUCTURE
        precise = workflow["usage"] == CHANGE_REQUESTED
        source = self._outline(session, reference, family, progress) if structure_only else reference
        # An unspecified target lets the sample decide between prose, tags and other forms.
        target_known = workflow["reference_target"] is not None or workflow["target"] != MATCH_REFERENCE
        guided = convert or (structure_only and target_known)
        contract = output_contract(target) if guided or get_target_capabilities(target).output_format != "text" \
            else OUTPUT_CONTRACT
        length = "" if workflow["length"] == INHERIT_LENGTH else resolve_target_length(target, workflow["length"])
        if structure_only and workflow["length"] == INHERIT_LENGTH:
            length = (f"Aim for about {len(reference.split())} words in total, matching the sample's density. "
                      "Select only the target guidance that fits this space and the outline.")
        adapter = get_model_adapter(target) if guided else ""
        # Only the modes that inherit content may discount shared reference wording.
        shared = "" if structure_only else reference
        mode = source_mode(reference)

        def instruction(item, earlier, note=""):
            # Only the last user part differs between variations, so the engine can reuse the processed start.
            # Precise edits and planned scenes stand alone. Other cards can introduce unrelated subjects.
            shown = [] if precise or (structure_only and item["idea"]) else earlier_prompts(earlier)
            item_text = variation_item_text(item["number"], total, idea=item["idea"], entries=item["entries"],
                                            earlier=shown, note=note)
            system, user = build_variation_messages(
                source, workflow["instructions"], workflow["usage"], item_text, workflow["behavior"],
                locks=workflow["locks"], style=workflow["style"],
                capture=workflow["capture"], target=adapter, length=length, contract=contract)
            return PromptInstruction(system_message=system, user_message=user, model_family=family,
                                     diagnostic_stage="variations:write", max_tokens=None, unlimited_tokens=True,
                                     seed=variation_seed(workflow.get("seed"), item["number"]))

        def repair(current, error):
            return replace(current, user_message=current.user_message + "\n\n" + variation_format_note(error, contract),
                           diagnostic_stage=current.diagnostic_stage + ":format_retry")

        def write(item, message):
            return generate_validated_prompt(session, message, target, self.checkpoint,
                                             progress, repair, label=f"Variation {item['number']}", mode=mode)

        def check_edit(item, message, prompt):
            # Review the actual assignment, including its scope. Another card is never evidence for this edit.
            requirements = invariant_contract(edit_requirements(workflow, item, total), target=target)
            progress(f"Checking variation {item['number']} against the requested changes and subjects.")
            for attempt in range(MAX_EDIT_CORRECTIONS + 1):
                try:
                    review_candidate(session, requirements, prompt, stage="variations:edit", family=family,
                                     checkpoint=self.checkpoint, checks=("action_fidelity", "scene_fidelity"))
                    return prompt
                except SemanticValidationError as exc:
                    # A failed audit without evidence is not a reason to invent a different edit.
                    if not all(issue.get("source_quote") for issue in exc.issues):
                        raise BackendGenerationError("The engine could not verify the requested edit. "
                                                     "Try regenerating this variation.") from exc
                    defect = " ".join(issue["message"] for issue in exc.issues)
                    if attempt == MAX_EDIT_CORRECTIONS:
                        raise BackendGenerationError(f"The corrected edit still missed a requested detail. {defect}") from exc
                    progress(f"Correcting the requested details in variation {item['number']}.")
                    correction = repair_contract(requirements, prompt, exc, exc.accepted_facts)
                    revised = write(item, replace(message, user_message=correction,
                                                  diagnostic_stage="variations:write:edit_retry"))
                    if revised == prompt:
                        raise BackendGenerationError(f"The engine repeated the rejected edit. {defect}") from exc
                    prompt = revised

        def write_variation(item, earlier):
            message = instruction(item, earlier)
            prompt = write(item, message)
            compared = {REFERENCE_KEY: reference, **earlier}
            if precise:
                # Common edits can legitimately make most new wording identical. Check the requested facts,
                # even on a retry, instead of asking the writer to vary locked details.
                if (item["entries"] or "identity" in workflow["locks"]
                        or find_duplicate(prompt, compared, shared) is not None):
                    prompt = check_edit(item, message, prompt)
                return prompt, None
            duplicate = find_duplicate(prompt, compared, shared)
            if duplicate is None:
                return prompt, None
            copied = duplicate == REFERENCE_KEY
            against = "the reference" if copied else f"variation {duplicate}"
            progress(f"Variation {item['number']} was too close to {against}. Writing it again.")
            keep_first = not structure_only and not copied
            if keep_first:
                # Preserve a valid edit if the retry fails or the user cancels it.
                item.update(prompt=prompt, similar_to=duplicate)
            note = variation_variety_note(None if copied else used_summary(earlier[duplicate], shared))
            try:
                retry = write(item, instruction(item, earlier, note))
            except Exception as exc:
                if not keep_first:
                    raise
                item["status"] = "done"
                if not isinstance(exc, GoatedPrompterError):
                    raise
                self.checkpoint()
                return prompt, duplicate
            duplicate = find_duplicate(retry, compared, shared)
            if duplicate == REFERENCE_KEY or (structure_only and duplicate is not None):
                if keep_first:
                    return prompt, item["similar_to"]
                raise BackendGenerationError("The variation still repeated the reference or another prompt after a retry.")
            return retry, duplicate

        failures = 0
        for position, item in enumerate(items, start=1):
            self.checkpoint()
            earlier = {**others, **{other["number"]: other["prompt"] for other in items if other["status"] == "done"}}
            item["status"] = "writing"
            share()
            progress(f"Writing variation {position} of {len(items)}" if len(items) > 1 else
                     f"Writing variation {item['number']}")
            try:
                prompt, duplicate = write_variation(item, earlier)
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
            item.update(status="done", prompt=prompt, similar_to=duplicate)
            share()
