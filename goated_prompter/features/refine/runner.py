"""Variations job execution: write a batch of variations."""

from .variations import VariationService


def run_variations(state, job, request, config, workflow):
    """Results are published as they are written; the page keeps them."""
    result, reason = VariationService(config, job.checkpoint).run(request, workflow, job.set_progress, job.publish)
    job.commit(lambda: result, finish=True, reason=reason)
