"""Refine job execution: edit the current version and save the result, or write a batch of variations."""

from .service import RefineService
from .variations import VariationService


def run_refine(state, job, request, config, workflow):
    def persist(prompt, operation):
        try:
            return operation()
        except (ValueError, OSError) as exc:
            # Preserve expensive model output even when the disk cannot accept it.
            with job.lock:
                job.result = {"recovery_prompt": prompt, "target": request.target_model}
            raise ValueError(f"The prompt was generated, but saving failed. Copy the recovered result before leaving this page. {exc}") from exc

    result = RefineService(config, job.checkpoint).run(request, workflow, job.set_progress)
    def finish():
        snapshot = persist(result["prompt"], lambda: state.workspace.add_version(
            result["prompt"], request.target_model, "Refinement", parent_id=workflow["parent_id"],
            instruction=workflow["changes"], detail_locks=workflow["locks"]))
        result["version_id"] = snapshot["current_id"]
        return result
    job.commit(finish, finish=True)


def run_variations(state, job, request, config, workflow):
    """Results are published as they are written; the page keeps them, not Refine's version history."""
    result, reason = VariationService(config, job.checkpoint).run(request, workflow, job.set_progress, job.publish)
    job.commit(lambda: result, finish=True, reason=reason)
