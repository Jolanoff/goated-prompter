"""Prompt Variations batches through the local API with a scripted engine."""

import asyncio
from contextlib import contextmanager
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

import local_app as local
from tests.helpers import enter_context
from goated_prompter.backends.base import GoatedPrompterBackend

REFERENCE = "A reader sits in a wooden chair beside a tall window. Soft window light from the left. 35mm film."
SETTINGS = ["in a station hall under a clock", "on a garden bench among roses", "on a ferry deck at dawn",
            "in an attic under a slanted roof", "in a library aisle between tall shelves"]


class ScriptedBackend(GoatedPrompterBackend):
    """Answers the brainstorm with ideas and each write from ``answers`` (a list consumed in order)."""

    name = "scripted"

    def __init__(self, answers=None, ideas="Idea one\nIdea two\nIdea three"):
        self.answers = list(answers or [])
        self.ideas = ideas
        self.calls = []
        self.sessions = 0
        self.gate = None
        self.gate_at = 2
        self.fail_at = None

    @contextmanager
    def generation_session(self):
        self.sessions += 1
        yield self

    def generate(self, instruction):
        self.calls.append(instruction)
        if instruction.diagnostic_stage.startswith("variations:brainstorm"):
            return self.ideas
        if self.gate is not None and len(self.writes()) == self.gate_at:
            self.gate.wait(5)
        if self.fail_at is not None and len(self.writes()) == self.fail_at:
            raise RuntimeError("engine crashed")
        return self.answers.pop(0)

    def writes(self):
        return [call for call in self.calls if call.diagnostic_stage.startswith("variations:write")]


def variation(index):
    return REFERENCE.replace("in a wooden chair beside a tall window", SETTINGS[index])


class VariationEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.backend = ScriptedBackend([variation(index) for index in range(5)])
        enter_context(self, patch("goated_prompter.features.refine.variations.create_backend",
                                  side_effect=lambda _config: self.backend))
        self.app = local.create_app(config_loader=lambda: {"backend": "mock"},
                                    settings_path=Path(self.temp.name) / "settings.json")
        self.client = TestClient(TestServer(self.app), headers={"Host": "127.0.0.1:8190"})
        await self.client.start_server()

    async def asyncTearDown(self):
        if self.backend.gate is not None:
            self.backend.gate.set()
        await self.client.close()

    async def start(self, **overrides):
        payload = {"reference": REFERENCE, "instructions": "Different places each time.", "usage": "Same concept",
                   "count": 3}
        payload.update(overrides)
        response = await self.client.post("/api/workspace/variations", json=payload)
        self.assertEqual(response.status, 202, await response.text())
        return await response.json()

    async def snapshot(self, job):
        return await (await self.client.get(f"/api/jobs/{job['id']}")).json()

    async def terminal(self, job):
        for _ in range(500):
            snapshot = await self.snapshot(job)
            if snapshot["status"] in local.TERMINAL:
                return snapshot
            await asyncio.sleep(.01)
        self.fail("Job did not finish")

    async def until(self, job, check):
        for _ in range(500):
            snapshot = await self.snapshot(job)
            if snapshot["result"] and check(snapshot["result"]):
                return snapshot
            await asyncio.sleep(.01)
        self.fail("The expected partial result never appeared")

    def statuses(self, snapshot):
        return [item["status"] for item in snapshot["result"]["items"]]

    async def test_batch_brainstorms_once_and_writes_each_variation_in_one_session(self):
        result = await self.terminal(await self.start())
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["status_reason"], "Wrote 3 variations.")
        self.assertEqual(self.backend.sessions, 1)
        self.assertEqual([call.diagnostic_stage for call in self.backend.calls],
                         ["variations:brainstorm"] + ["variations:write"] * 3)
        items = result["result"]["items"]
        self.assertEqual([item["prompt"] for item in items], [variation(index) for index in range(3)])
        self.assertEqual([item["idea"] for item in items], ["Idea one", "Idea two", "Idea three"])
        writes = self.backend.writes()
        self.assertEqual(len({call.system_message for call in writes}), 1)
        start = writes[0].user_message.split("THIS PROMPT")[0]
        self.assertTrue(all(call.user_message.startswith(start) for call in writes))
        self.assertIn("station hall", writes[2].user_message.split("THIS PROMPT")[1])

    async def test_lists_covering_every_variation_skip_the_brainstorm(self):
        lists = [{"name": "Rooms", "description": "Where it happens", "entries": ["attic", "porch"],
                  "distribution": "Ordered"}]
        result = await self.terminal(await self.start(lists=lists))
        self.assertEqual(result["result"]["brainstorm"], "skipped")
        self.assertEqual(len(self.backend.calls), 3)
        self.assertEqual([item["entries"][0]["entry"] for item in result["result"]["items"]], ["attic", "porch", "attic"])
        self.assertIn("- Rooms (Where it happens): porch", self.backend.calls[1].user_message)

    async def test_an_unreadable_brainstorm_does_not_stop_the_batch(self):
        self.backend.ideas = "One long paragraph with every idea in it."
        result = await self.terminal(await self.start())
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["result"]["brainstorm"], "failed")
        self.assertTrue(all(item["idea"] is None for item in result["result"]["items"]))

    async def test_results_appear_while_the_batch_runs_and_survive_cancellation(self):
        self.backend.gate = threading.Event()
        job = await self.start(brainstorm="Off")
        running = await self.until(job, lambda result: [item["status"] for item in result["items"]][:2] == ["done", "writing"])
        self.assertEqual(running["result"]["items"][0]["prompt"], variation(0))
        await self.client.post(f"/api/jobs/{job['id']}/cancel")
        self.backend.gate.set()
        result = await self.terminal(job)
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(self.statuses(result), ["done", "stopped", "stopped"])
        self.assertEqual(result["result"]["items"][0]["prompt"], variation(0))

    async def test_cancelling_a_duplicate_retry_keeps_the_first_answer(self):
        self.backend.answers = [variation(0), variation(0), variation(1), variation(2)]
        self.backend.gate, self.backend.gate_at = threading.Event(), 3
        job = await self.start(brainstorm="Off")
        await self.until(job, lambda result: len(self.backend.writes()) == 3)
        await self.client.post(f"/api/jobs/{job['id']}/cancel")
        self.backend.gate.set()
        result = await self.terminal(job)
        self.assertEqual(result["status"], "cancelled")
        second = result["result"]["items"][1]
        self.assertEqual((second["status"], second["prompt"], second["similar_to"]), ("done", variation(0), 1))
        self.assertEqual(self.statuses(result), ["done", "done", "stopped"])

    async def test_an_unexpected_crash_marks_unfinished_cards_not_written(self):
        self.backend.fail_at = 2
        result = await self.terminal(await self.start(brainstorm="Off"))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.statuses(result), ["done", "stopped", "stopped"])

    async def test_a_failed_variation_keeps_the_others(self):
        broken = '{"scene": "a", "light": "b"}'
        self.backend.answers = [variation(0), broken, broken, variation(2)]
        result = await self.terminal(await self.start(brainstorm="Off"))
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["status_reason"], "Wrote 2 of 3 variations.")
        self.assertEqual(self.statuses(result), ["done", "failed", "done"])
        self.assertIn("invalid format twice", result["result"]["items"][1]["error"])
        repair = self.backend.writes()[2]
        self.assertTrue(repair.diagnostic_stage.endswith(":format_retry"))
        self.assertIn("FORMAT CORRECTION", repair.user_message.split("THIS PROMPT")[1])

    async def test_two_failures_in_a_row_stop_the_batch(self):
        broken = '{"scene": "a", "light": "b"}'
        self.backend.answers = [broken] * 4
        result = await self.terminal(await self.start(brainstorm="Off"))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.statuses(result), ["failed", "failed", "stopped"])
        self.assertEqual(len(self.backend.writes()), 4)

    async def test_a_duplicate_is_written_again_once(self):
        self.backend.answers = [variation(0), variation(0), variation(1), variation(2)]
        result = await self.terminal(await self.start(brainstorm="Off"))
        items = result["result"]["items"]
        self.assertEqual([item["prompt"] for item in items], [variation(0), variation(1), variation(2)])
        self.assertIsNone(items[1]["similar_to"])
        retry = self.backend.writes()[2]
        self.assertIn("repeated another prompt of this batch", retry.user_message.split("THIS PROMPT")[1])

    async def test_a_duplicate_after_its_retry_is_kept_and_marked(self):
        self.backend.answers = [variation(0), variation(0), variation(0), variation(2)]
        result = await self.terminal(await self.start(brainstorm="Off"))
        items = result["result"]["items"]
        self.assertEqual(items[1]["status"], "done")
        self.assertEqual(items[1]["similar_to"], 1)
        self.assertIsNone(items[2]["similar_to"])

    async def test_regenerate_rewrites_one_card_against_the_others(self):
        others = [{"number": 1, "prompt": variation(0)}, {"number": 3, "prompt": variation(2)}]
        self.backend.answers = [variation(1)]
        result = await self.terminal(await self.start(
            brainstorm="On", regenerate={"number": 2, "idea": "A garden", "entries": [], "others": others, "total": 5}))
        self.assertEqual(result["status_reason"], "Variation rewritten.")
        self.assertEqual(len(self.backend.calls), 1)
        item = result["result"]["items"][0]
        self.assertEqual((item["number"], item["idea"]), (2, "A garden"))
        message = self.backend.calls[0].user_message
        self.assertIn("This is prompt 2 of 5.", message)
        self.assertIn("station hall", message)

    async def test_saved_variation_instructions_reach_the_engine(self):
        settings = await (await self.client.get("/api/workspace/settings/variations")).json()
        self.assertEqual(set(settings["instructions"]),
                         {"writer", "same_concept", "change_only", "format_only", "brainstorm"})
        response = await self.client.post("/api/workspace/settings/variations/instructions", json={
            "revision": settings["revision"], "action": "save",
            "instructions": {**settings["instructions"], "writer": "Custom writer rules."}})
        self.assertEqual(response.status, 200, await response.text())
        await self.terminal(await self.start(count=1))
        self.assertIn("Custom writer rules.", self.backend.calls[0].system_message)

    async def test_a_chosen_style_reaches_the_writer_and_the_brainstorm(self):
        await self.terminal(await self.start(instructions="", style="Anime / 90s cel anime", count=2))
        brainstorm, write = self.backend.calls[0], self.backend.writes()[0]
        self.assertIn("visual style: Anime / 90s cel anime", brainstorm.user_message)
        self.assertIn("VISUAL STYLE — Anime / 90s cel anime", write.system_message)
        self.assertIn("None beyond the chosen visual style.", write.user_message)

    async def test_same_as_reference_adds_no_style_even_for_an_anime_target(self):
        await self.terminal(await self.start(reference_target="Anima", brainstorm="Off", count=1))
        self.assertNotIn("VISUAL STYLE", self.backend.calls[0].system_message)

    async def test_instructions_are_required_without_a_style(self):
        response = await self.client.post("/api/workspace/variations", json={
            "reference": REFERENCE, "instructions": "", "count": 2})
        self.assertEqual(response.status, 400)

    async def test_variations_do_not_touch_refine_history(self):
        await self.terminal(await self.start(brainstorm="Off"))
        self.assertEqual((await (await self.client.get("/api/workspace")).json())["versions"], [])

    async def test_invalid_requests_are_rejected_before_a_job_starts(self):
        response = await self.client.post("/api/workspace/variations", json={"reference": REFERENCE, "count": 2})
        self.assertEqual(response.status, 400)
        self.assertEqual(self.backend.calls, [])


class PackEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = local.create_app(config_loader=lambda: {"backend": "mock"},
                                    settings_path=Path(self.temp.name) / "settings.json")
        self.client = TestClient(TestServer(self.app), headers={"Host": "127.0.0.1:8190"})
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def test_packs_are_created_edited_and_deleted(self):
        created = await (await self.client.post("/api/refine/packs", json={
            "name": "Rooms", "description": "Where it happens", "entries": ["attic", "porch"]})).json()
        pack = created["packs"][0]
        self.assertEqual(pack["entries"], ["attic", "porch"])
        edited = await (await self.client.post("/api/refine/packs", json={**pack, "entries": ["cellar"]})).json()
        self.assertEqual(edited["packs"], [{**pack, "entries": ["cellar"]}])
        self.assertTrue((Path(self.temp.name) / "variation_packs.json").exists())
        listed = await (await self.client.get("/api/refine/packs")).json()
        self.assertEqual(listed, edited)
        deleted = await (await self.client.delete(f"/api/refine/packs/{pack['id']}")).json()
        self.assertEqual(deleted["packs"], [])

    async def test_a_second_pack_with_the_same_name_is_refused(self):
        await self.client.post("/api/refine/packs", json={"name": "Rooms", "entries": ["attic"]})
        response = await self.client.post("/api/refine/packs", json={"name": "rooms", "entries": ["porch"]})
        self.assertEqual(response.status, 400)


if __name__ == "__main__":
    unittest.main()
