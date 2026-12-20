"""Prompt Variations batches through the local API with a scripted engine."""

import asyncio
from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

import local_app as local
from tests.helpers import enter_context
from goated_prompter.backends.base import GoatedPrompterBackend
from goated_prompter.options.variations import CHANGE_REQUESTED, INHERIT_CONCEPT, INHERIT_STRUCTURE

REFERENCE = "A reader sits in a wooden chair beside a tall window. Soft window light from the left. 35mm film."
SETTINGS = ["in a station hall under a clock", "on a garden bench among roses", "on a ferry deck at dawn",
            "in an attic under a slanted roof", "in a library aisle between tall shelves"]


class ScriptedBackend(GoatedPrompterBackend):
    """Answers the brainstorm with ideas and each write from ``answers`` (a list consumed in order)."""

    name = "scripted"
    supports_vision = True

    def __init__(self, answers=None, ideas="Idea one\nIdea two\nIdea three"):
        self.answers = list(answers or [])
        self.ideas = ideas
        self.outline = "Open with the subject and action, then a short sentence on light and one on technique."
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
        if instruction.diagnostic_stage == "variations:structure":
            return self.outline
        if self.gate is not None and len(self.writes()) == self.gate_at:
            self.gate.wait(5)
        if self.fail_at is not None and len(self.writes()) == self.fail_at:
            raise RuntimeError("engine crashed")
        return self.answers.pop(0)

    def writes(self):
        return [call for call in self.calls if call.diagnostic_stage.startswith("variations:write")]


def variation(index):
    return REFERENCE.replace("in a wooden chair beside a tall window", SETTINGS[index])


def edit_review(*, source=None, evidence="", issue=""):
    """A scripted response to the same grounded review used by the app."""
    issues = [] if source is None else [
        {"category": "scene_fidelity", "kind": "scene_drift", "index": 0, "source_quote": source,
         "evidence": evidence, "message": issue}]
    return json.dumps({"checks": {"action_fidelity": "pass", "scene_fidelity": "fail" if issues else "pass"},
                       "accepted_facts": [], "issues": issues})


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
        payload = {"reference": REFERENCE, "instructions": "Different places each time.", "usage": INHERIT_CONCEPT,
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

    async def test_structure_isolated_from_reference_and_other_planned_scenes(self):
        self.backend.answers = ["A longboat crosses the river at dawn.", "A potter shapes a bowl in a sunny studio."]
        result = await self.terminal(await self.start(
            usage=INHERIT_STRUCTURE, reference_target="Krea 2", count=2, locks=["lighting"]))
        self.assertEqual(self.statuses(result), ["done", "done"])
        self.assertEqual([call.diagnostic_stage for call in self.backend.calls],
                         ["variations:brainstorm", "variations:structure", "variations:write", "variations:write"])
        brainstorm, outline, first, second = self.backend.calls
        self.assertIn(REFERENCE, outline.user_message)
        for call in (brainstorm, first, second):
            self.assertNotIn(REFERENCE, call.user_message)
            self.assertIn("Different places each time.", call.user_message)
            self.assertNotIn("DETAIL LOCKS", call.system_message)
        for call in (first, second):
            self.assertIn(self.backend.outline, call.user_message)
            self.assertIn("TARGET MODEL\nKrea 2 target", call.system_message)
            self.assertIn(f"{len(REFERENCE.split())} words", call.system_message)
        self.assertNotIn("longboat", second.user_message)
        self.assertIn("Idea two", second.user_message)

    async def test_structure_retries_a_near_copy_even_on_the_first_card(self):
        fresh = "A sailboat cuts through a wide river in bright morning light."
        self.backend.answers = [REFERENCE.replace("wooden", "painted"), fresh]
        result = await self.terminal(await self.start(usage=INHERIT_STRUCTURE, count=1))
        self.assertEqual(result["result"]["items"][0]["prompt"], fresh)
        self.assertIn("copied the reference", self.backend.writes()[1].user_message)
        self.assertNotIn("TARGET MODEL", self.backend.writes()[0].system_message)

    async def test_structure_carries_tag_weights_without_the_terms_and_respects_chosen_length(self):
        source = "greenhouse, (clay flowerpot:1.3), cloudy sky\n\nA gardener holds a flowerpot."
        await self.terminal(await self.start(
            reference=source, reference_target="Anima", usage=INHERIT_STRUCTURE, length="Short", count=1))
        writer = self.backend.writes()[0]
        self.assertIn("Anima target", writer.system_message)
        self.assertIn("LENGTH\n", writer.system_message)
        self.assertNotIn(f"{len(source.split())} words", writer.system_message)
        self.assertIn("tag 2", writer.user_message)
        self.assertIn(":1.3)", writer.user_message)
        self.assertNotIn("flowerpot", writer.user_message)
        self.assertNotIn("greenhouse", writer.user_message)

    async def test_structure_rejects_repeated_copies_without_publishing_them(self):
        self.backend.answers = [REFERENCE, REFERENCE, variation(1)]
        result = await self.terminal(await self.start(usage=INHERIT_STRUCTURE, count=2))
        self.assertEqual(self.statuses(result), ["failed", "done"])
        self.assertEqual(result["result"]["items"][0]["prompt"], "")

    async def test_structure_checks_previous_cards_even_when_an_idea_is_available(self):
        earlier = "A sailboat cuts through a wide river in bright morning light."
        self.backend.answers = [earlier, earlier]
        result = await self.terminal(await self.start(usage=INHERIT_STRUCTURE, regenerate={
            "number": 2, "idea": "A fisherman working.", "others": [{"number": 1, "prompt": earlier}]}))
        self.assertEqual(self.statuses(result), ["failed"])
        self.assertNotIn("sailboat", self.backend.writes()[0].user_message)
        self.assertIn("sailboat", self.backend.writes()[1].user_message)

    async def test_concept_retries_a_verbatim_copy_but_keeps_shared_details(self):
        changed = REFERENCE.replace("sits", "leans back")
        self.backend.answers = [REFERENCE, changed]
        result = await self.terminal(await self.start(instructions="Change the pose.", count=1))
        self.assertEqual(result["result"]["items"][0]["prompt"], changed)
        self.assertEqual(len(self.backend.writes()), 2)
        self.assertIn(REFERENCE, self.backend.writes()[1].user_message)

    async def test_structure_rejects_an_outline_that_just_echoes_the_sample(self):
        self.backend.outline = REFERENCE
        result = await self.terminal(await self.start(usage=INHERIT_STRUCTURE, count=1))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.backend.writes(), [])

    async def test_precise_edit_accepts_a_small_change_without_rewriting(self):
        changed = REFERENCE.replace("wooden", "painted")
        self.backend.answers = [changed]
        result = await self.terminal(await self.start(
            usage=CHANGE_REQUESTED, instructions="Make the chair painted.", count=1))
        self.assertEqual(result["result"]["items"][0]["prompt"], changed)
        self.assertEqual(len(self.backend.calls), 1)
        self.assertIn(REFERENCE, self.backend.writes()[0].user_message)

    async def test_precise_pack_edits_share_requested_wording_without_rewriting_or_sharing_people(self):
        source = "An assistant stands by the door. A reader sits by a window and holds a book."
        shared = "A tall oak bookcase full of old travel journals stands behind the reader. "
        objects = ["map", "globe"]
        prompts = [shared + source.replace("a book", "a " + value) for value in objects]
        self.backend.answers = [prompts[0], edit_review(), prompts[1], edit_review()]
        result = await self.terminal(await self.start(
            reference=source, usage=CHANGE_REQUESTED, count=2, locks=["identity", "pose", "scene"],
            instructions=shared + "Replace the book with the assigned object. Leave the assistant unchanged.",
            lists=[{"name": "Object", "description": "Held by the reader", "entries": objects,
                    "distribution": "Ordered"}]))
        items = result["result"]["items"]
        self.assertEqual([(i["prompt"], i["similar_to"]) for i in items], [(p, None) for p in prompts])
        self.assertEqual(len(self.backend.writes()), 2)
        for call in self.backend.calls[2:]:
            self.assertNotIn("map", call.user_message)
            self.assertIn("globe", call.user_message)
            self.assertIn("Held by the reader", call.user_message)
        self.assertNotIn("ALREADY WRITTEN", self.backend.writes()[1].user_message)

    async def test_precise_pack_copy_is_repaired_and_checked_again(self):
        changed = REFERENCE.replace("wooden", "painted")
        missed = edit_review(source="painted", evidence="wooden", issue="The chair still has the old finish.")
        self.backend.answers = [REFERENCE, missed, changed, edit_review()]
        result = await self.terminal(await self.start(
            usage=CHANGE_REQUESTED, count=1, instructions="Apply the finish to the chair.",
            lists=[{"name": "Finish", "entries": ["painted"], "distribution": "Ordered"}]))
        item = result["result"]["items"][0]
        self.assertEqual((item["status"], item["prompt"]), ("done", changed))
        self.assertEqual(len(self.backend.calls), 4)
        repair = self.backend.writes()[1].user_message
        self.assertIn("old finish", repair)
        self.assertIn("painted", repair)
        self.assertNotIn("repeated another prompt", repair)

    async def test_repeated_rejected_edit_is_not_published(self):
        missed = edit_review(source="painted", evidence="wooden", issue="The finish did not change.")
        self.backend.answers = [REFERENCE, missed, REFERENCE]
        result = await self.terminal(await self.start(
            usage=CHANGE_REQUESTED, count=1, instructions="Change the finish to painted."))
        item = result["result"]["items"][0]
        self.assertEqual((item["status"], item["prompt"]), ("failed", ""))
        self.assertIn("finish did not change", item["error"])
        self.assertEqual(len(self.backend.calls), 3)

    async def test_unverifiable_identity_review_does_not_authorize_a_rewrite(self):
        self.backend.answers = [variation(0), "unreadable", "unreadable"]
        result = await self.terminal(await self.start(
            usage=CHANGE_REQUESTED, count=1, locks=["identity"], instructions="Move the reader to a station."))
        item = result["result"]["items"][0]
        self.assertEqual((item["status"], item["prompt"]), ("failed", ""))
        self.assertIn("could not verify", item["error"])
        self.assertEqual(len(self.backend.writes()), 1)

    async def test_edit_review_keeps_each_assignment_separate_and_accepts_equivalent_wording(self):
        lists = [{"name": "Location", "entries": ["railway terminal"], "distribution": "Ordered"},
                 {"name": "Seat", "description": "Under the reader", "entries": ["bench"], "distribution": "Shuffle"}]
        edited = REFERENCE.replace("in a wooden chair beside a tall window", "on a bench in a train station")
        self.backend.answers = [edited, edit_review()]
        result = await self.terminal(await self.start(
            usage=CHANGE_REQUESTED, instructions="Use the lists.", lists=lists, count=1))
        item = result["result"]["items"][0]
        self.assertEqual(item["prompt"], edited)
        review = json.loads(self.backend.calls[1].user_message)
        fields = review["contract"]["original_requirements"]
        self.assertEqual(fields["reference_before_edits"], REFERENCE)
        self.assertEqual(fields["requested_changes"], "Use the lists.")
        self.assertEqual(fields["THIS PROMPT"], item["entries"])
        self.assertEqual(review["candidate"], edited)

    async def test_regenerate_rechecks_who_owns_each_detail_and_rejects_a_wrong_repair(self):
        source = "A man with a beard and a woman with a braid stand by the door."
        wrong = "A man with a braid and a woman with a beard stand by the door. The man holds a lamp."
        swapped = source + " The woman holds a lamp."
        self.backend.answers = [
            wrong, edit_review(source="man with a beard", evidence="man with a braid",
                               issue="The people's features have been exchanged."),
            swapped, edit_review(source="man's left hand", evidence="woman holds a lamp",
                                 issue="The object went to the wrong person.")]
        result = await self.terminal(await self.start(
            reference=source, usage=CHANGE_REQUESTED, instructions="Add the assigned object.",
            regenerate={"number": 2, "total": 3, "idea": None,
                        "entries": [{"name": "Object", "description": "man's left hand", "entry": "a lamp"}],
                        "others": [{"number": 1, "prompt": "A gardener holds a spade."}]}))
        item = result["result"]["items"][0]
        self.assertEqual((item["status"], item["prompt"]), ("failed", ""))
        self.assertIn("wrong person", item["error"])
        self.assertEqual(len(self.backend.calls), 4)
        for call in self.backend.calls:
            self.assertNotIn("gardener", call.user_message)
            self.assertIn("man's left hand", call.user_message)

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
                         {"writer", "same_concept", "change_only",
                          "format_only", "brainstorm"})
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
        self.assertIn("INSTRUCTIONS\nRequested visual style: Anime / 90s cel anime", write.user_message)

    async def test_style_and_capture_are_requested_alongside_caption_changes(self):
        change = 'Change the caption to "Open today".'
        await self.terminal(await self.start(
            instructions=change, style="Realistic", capture="Analog film", count=2))
        for call in self.backend.calls:
            self.assertIn(change + "\nRequested visual style: Realistic\nRequested capture: Analog film",
                          call.user_message)
        self.assertNotIn("Keep quoted text exact", self.backend.writes()[0].user_message)

    async def test_same_as_reference_adds_no_style_even_for_an_anime_target(self):
        await self.terminal(await self.start(reference_target="Anima", brainstorm="Off", count=1))
        self.assertNotIn("VISUAL STYLE", self.backend.calls[0].system_message)

    async def test_instructions_are_required_without_a_style(self):
        response = await self.client.post("/api/workspace/variations", json={
            "reference": REFERENCE, "instructions": "", "count": 2})
        self.assertEqual(response.status, 400)

    async def test_profiles_are_saved_replaced_and_deleted(self):
        saved = await (await self.client.post("/api/refine/profiles", json={
            "name": "Panels", "settings": {"usage": CHANGE_REQUESTED, "seed": 3}})).json()
        profile = saved["profiles"][0]
        replaced = await (await self.client.post("/api/refine/profiles", json={
            **profile, "settings": {**profile["settings"], "seed": 4}})).json()
        self.assertEqual([item["settings"]["seed"] for item in replaced["profiles"]], [4])
        clash = await self.client.post("/api/refine/profiles", json={"name": "panels", "settings": {}})
        self.assertEqual(clash.status, 400)
        deleted = await (await self.client.delete(f"/api/refine/profiles/{profile['id']}")).json()
        self.assertEqual(deleted, {"profiles": []})

    async def test_the_removed_refine_routes_are_gone(self):
        for method, path in (("GET", "/api/workspace"), ("POST", "/api/workspace"), ("POST", "/api/workspace/refine")):
            with self.subTest(method=method, path=path):
                self.assertIn((await self.client.request(method, path, json={})).status, (404, 405))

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
