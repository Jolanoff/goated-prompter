"""Each workflow operation has one runner; Builder runs through the same table."""

import types
import unittest

from goated_prompter.contracts import GenerationResult, GoatedPrompterRequest
from goated_prompter.local_jobs import Job
from goated_prompter.workflow_runners import WORKFLOW_RUNNERS, execute_workflow


class FakeService:
    calls = []

    def __init__(self, config, checkpoint):
        self.config = config

    def _result(self, request, text_only):
        FakeService.calls.append(text_only)
        return GenerationResult(prompt="a red bicycle", backend_name="mock", instruction=None,
                                director_preset=request.director_preset)

    def generate(self, request):
        return self._result(request, False)

    def generate_text_only(self, request):
        return self._result(request, True)


def state():
    return types.SimpleNamespace(service_factory=FakeService)


class WorkflowRunnerTests(unittest.TestCase):
    def setUp(self):
        FakeService.calls = []

    def test_every_admitted_operation_has_a_runner(self):
        self.assertEqual(set(WORKFLOW_RUNNERS), {"builder", "minimax", "variations", "comfyui"})

    def test_unknown_operation_is_rejected(self):
        for operation in ("review", "refine"):
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, "Unknown workflow operation"):
                execute_workflow(state(), Job(), GoatedPrompterRequest(idea="x"), {}, {"operation": operation})

    def test_builder_runner_returns_the_prompt_and_respects_text_only(self):
        for text_only in (False, True):
            with self.subTest(text_only=text_only):
                job = Job()
                execute_workflow(state(), job, GoatedPrompterRequest(idea="bicycle"), {},
                                 {"operation": "builder", "text_only": text_only})
                snapshot = job.snapshot()
                self.assertEqual(snapshot["status"], "succeeded")
                self.assertEqual(snapshot["result"]["prompt"], "a red bicycle")
                self.assertEqual(snapshot["result"]["planning_status"], "direct")
                self.assertNotIn("version_id", snapshot["result"])
                self.assertEqual(FakeService.calls[-1], text_only)


if __name__ == "__main__":
    unittest.main()
