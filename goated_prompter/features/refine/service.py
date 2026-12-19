"""Validated prompt generation for Prompt Variations."""

import re

from ...backends.base import BackendGenerationError
from ...workflow_output import WorkflowFormatError, normalize_workflow_output, sanitize_prompt_text


_H3_FIELD = re.compile(r"^\s*(?:integrated_multimodal_description|detailed_description)\b", re.MULTILINE)


def source_mode(base):
    """The task the source prompt was written for, as far as its output needs it: a MiniMax source written as H3 video
    fields stays a video; any other source keeps its own form (None leaves other targets unchanged)."""
    return "Video" if _H3_FIELD.search(str(base or "")) else "Enhance" if str(base or "").strip() else None


def generate_validated_prompt(session, instruction, target, checkpoint, progress, repair, *, label,
                              expected_visible_text=(), mode=None):
    """Validate the engine's prompt before it is kept; allow one format-repair inference.

    ``repair(instruction, error)`` returns the instruction for that one retry.
    """
    for attempt in range(2):
        checkpoint()
        session.validate_instruction(instruction)
        raw = session.generate(instruction)
        checkpoint()
        try:
            prompt = normalize_workflow_output(raw, target,
                expected_visible_text=expected_visible_text, mode=mode)
            if target not in {"Ideogram4", "MiniMax H3"}:
                prompt = sanitize_prompt_text(prompt)
                if not prompt:
                    raise WorkflowFormatError("The prompt engine returned only removable metadata.")
            return prompt
        except WorkflowFormatError as exc:
            if attempt:
                raise BackendGenerationError(
                    f"The prompt engine returned an invalid format twice. {exc}"
                ) from exc
            progress(f"{label} failed output validation: {exc}")
            progress("Correcting output format (one retry)")
            instruction = repair(instruction, exc)
