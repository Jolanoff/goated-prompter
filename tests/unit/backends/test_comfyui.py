"""The ComfyUI link: settings checks, and one handoff (unload the prompt engine, send one job, follow it, free ComfyUI,
keep its images with their prompts) against a fake ComfyUI and a fake engine that write to one call log."""

import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from goated_prompter.backends import comfyui
from goated_prompter.backends.comfyui_graph import SEED_LIST_ID, SEED_NUMBER_ID
from goated_prompter.backends.comfyui_renders import read_records
from goated_prompter.local_jobs import Job, JobCancelled
from tests.support.comfyui import FakeComfyUI, FakeEngine, image_bytes, renders_state, workflow

PROMPTS = ["A reader sits in a chair\nby the window.", "  An empty room at noon. "]
LINES = ["A reader sits in a chair by the window.", "An empty room at noon."]


def settings(url, **changes):
    return {"url": url, "workflow": workflow(), "prompt_node": "12", "prompt_input": "multiline_text", "output_dir": "",
            **changes}


def closed_port_url():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return f"http://127.0.0.1:{port}"


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.log = []
        self.engine = FakeEngine(self.log)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.root = self.temp / "ComfyUI"
        self.state = renders_state(self.temp)
        for name, value in (("POLL_SECONDS", 0.01), ("UNREACHABLE_SECONDS", 0.2)):
            patcher = patch.object(comfyui, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(comfyui, "get_process_manager", return_value=self.engine)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake(self, **options):
        fake = FakeComfyUI(self.log, **{"root": self.root, **options})
        self.addCleanup(fake.close)
        return fake

    def run_handoff(self, job, url, aspect=None, **changes):
        comfyui.run_comfyui(self.state, job, None, {}, {"operation": "comfyui", "prompts": PROMPTS,
                                                        "settings": settings(url, **changes), "aspect": aspect})

    def assert_order(self, *calls):
        positions = [self.log.index(call) for call in calls]
        self.assertEqual(positions, sorted(positions), self.log)

    def kept(self, job):
        """The finished job's run id and each kept image: name, prompt, file bytes and prompt file text."""
        result = job.snapshot()["result"]
        folder = self.root / "output" / "goated-prompter"
        return result["run"], [(image["filename"], image["prompt"], (folder / image["filename"]).read_bytes(),
                                (folder / image["filename"]).with_suffix(".txt").read_text(encoding="utf-8"))
                               for image in result["images"]]

    def test_handoff_unloads_then_sends_one_job_follows_it_frees_and_keeps_each_image_with_its_prompt(self):
        fake, job = self.fake(), Job()
        self.run_handoff(job, fake.url)
        self.assert_order("GET /system_stats", "GET /internal/folder_paths", "unload", "POST /prompt",
                          "GET /history/p1", "POST /free")
        self.assertEqual(self.log.count("POST /prompt"), 1)
        self.assertEqual(fake.posts, [("/free", {"unload_models": True, "free_memory": True})])
        sent = fake.prompts[0]
        self.assertEqual(sent["12"]["inputs"]["multiline_text"], "\n".join(LINES))
        self.assertEqual((sent["12"]["inputs"]["start_index"], sent["12"]["inputs"]["max_rows"]), (0, 2))
        snapshot = job.snapshot()
        run = snapshot["result"]["run"]
        self.assertEqual(sent["9"]["inputs"]["filename_prefix"], f"goated-prompter/{run}")
        # Each image its own seed: a seed list beside the prompt list, read by the sampler in the same order.
        self.assertEqual(sent["3"]["inputs"]["seed"], [SEED_NUMBER_ID, 1])
        seeds = sent[SEED_LIST_ID]["inputs"]["multiline_text"].split("\n")
        self.assertEqual(len(seeds), 2)
        self.assertTrue(all(seed.isdigit() and int(seed) < 2 ** 32 for seed in seeds), seeds)
        self.assertEqual({key: value for key, value in sent.items() if key not in ("3", "9", "12", SEED_LIST_ID,
                                                                                   SEED_NUMBER_ID)},
                         {key: value for key, value in workflow().items() if key not in ("3", "9", "12")},
                         "without an aspect ratio the workflow keeps its own shape")
        self.assertEqual(snapshot["status"], "succeeded")
        self.assertEqual(snapshot["status_reason"], "ComfyUI finished: 2 images saved in output/goated-prompter.")
        self.assertEqual(self.kept(job)[1], [
            (f"{run}_00001_.png", LINES[0], image_bytes(f"{run}_00001_.png"), LINES[0]),
            (f"{run}_00002_.png", LINES[1], image_bytes(f"{run}_00002_.png"), LINES[1])])
        self.assertNotIn("GET /view", self.log, "saved images are not copied again")
        records, unreadable = read_records(self.state.renders_path)
        self.assertEqual((len(records), unreadable), (1, 0))
        self.assertEqual({key: records[0][key] for key in ("id", "prompt_id", "output_dir")},
                         {"id": run, "prompt_id": "p1", "output_dir": str((self.root / "output").resolve())})
        stages = [event["message"] for event in snapshot["events"] if event["type"] == "stage"]
        self.assertIn("Waiting in ComfyUI's queue (1 ahead)…", stages)
        self.assertIn("Rendering 2 prompts in ComfyUI…", stages)
        self.assertIn("Each image gets its own seed.", [event["message"] for event in snapshot["events"]])

    def test_the_asked_aspect_ratio_is_rendered_and_a_workflow_without_one_says_so(self):
        fake = self.fake()
        self.run_handoff(Job(), fake.url, aspect="2:3")
        self.assertEqual(fake.prompts[0]["5"]["inputs"]["aspect_ratio"], "2:3 (Portrait Photo)")
        fake = self.fake()
        self.run_handoff(Job(), fake.url, aspect="4:5")
        self.assertEqual((fake.prompts[0]["7"]["inputs"]["width"], fake.prompts[0]["7"]["inputs"]["height"]),
                         (912, 1152))
        shapeless = {key: node for key, node in workflow().items() if key not in ("5", "7")}
        fake, job = self.fake(), Job()
        self.run_handoff(job, fake.url, aspect="4:5", workflow=shapeless)
        self.assertRegex(job.snapshot()["status_reason"], "no aspect ratio or image size input, so it kept its own "
                                                         "shape instead of 4:5")
        with self.assertRaisesRegex(ValueError, "aspect ratios the app offers"):
            self.run_handoff(Job(), fake.url, aspect="7:5")

    def test_an_exact_size_is_rendered_at_and_a_size_off_the_steps_is_refused(self):
        fake, job = self.fake(), Job()
        self.run_handoff(job, fake.url, aspect="1024x1024")
        self.assertEqual((fake.prompts[0]["7"]["inputs"]["width"], fake.prompts[0]["7"]["inputs"]["height"]),
                         (1024, 1024))
        self.assertIn("Images render at 1024 × 1024.", [event["message"] for event in job.snapshot()["events"]])
        with self.assertRaisesRegex(ValueError, "in steps of 16"):
            self.run_handoff(Job(), self.fake().url, aspect="1000x1000")

    def test_an_older_comfyui_without_convert_number_gives_the_job_one_fresh_seed(self):
        fake, job = self.fake(object_info={}), Job()
        self.run_handoff(job, fake.url)
        seed = fake.prompts[0]["3"]["inputs"]["seed"]
        self.assertIs(type(seed), int)
        self.assertNotIn(SEED_LIST_ID, fake.prompts[0])
        self.assertIn("The job gets a fresh seed.", [event["message"] for event in job.snapshot()["events"]])

    def test_a_workflow_that_only_previews_has_its_previews_copied_in_with_their_prompts(self):
        fake, job = self.fake(saves=False), Job()
        self.run_handoff(job, fake.url)
        run, kept = self.kept(job)
        self.assertEqual(kept, [(f"{run}_00001_.png", LINES[0], image_bytes("preview_10_1.png"), LINES[0]),
                                (f"{run}_00002_.png", LINES[1], image_bytes("preview_10_2.png"), LINES[1])])
        self.assertEqual(self.log.count("GET /view"), 2)
        self.assertTrue((self.root / "temp" / "preview_10_1.png").is_file(), "ComfyUI's own files stay")

    def test_the_output_folder_set_in_settings_is_used_and_must_hold_the_saved_images(self):
        elsewhere = self.temp / "elsewhere"
        elsewhere.mkdir()
        fake = self.fake()
        with self.assertRaisesRegex(comfyui.ComfyUIError, r"_00001_\.png, but it is not in .*elsewhere.*Settings"):
            self.run_handoff(Job(), fake.url, output_dir=str(elsewhere))
        self.assertNotIn("GET /internal/folder_paths", self.log)
        self.assertEqual(self.log[-1], "POST /free")
        self.assertEqual(read_records(self.state.renders_path), ([], 0))

    def test_comfyuis_own_output_directory_argument_wins_over_its_folder_layout(self):
        moved = self.temp / "moved-output"
        fake = self.fake(argv=["main.py", f"--output-directory={moved}"])
        self.assertEqual(comfyui.ComfyUIClient(fake.url).output_folder(), str(moved))
        fake.argv = ["main.py", "--output-directory", "relative/output"]
        self.assertIsNone(comfyui.ComfyUIClient(fake.url).output_folder())
        fake.argv = ["main.py"]
        self.assertEqual(comfyui.ComfyUIClient(fake.url).output_folder(), str(self.root / "output"))

    def test_an_unknown_or_missing_output_folder_fails_before_the_engine_unloads(self):
        fake = self.fake(root=None)
        with self.assertRaisesRegex(comfyui.ComfyUIError, "did not say where its output folder is.*Settings"):
            self.run_handoff(Job(), fake.url)
        with self.assertRaisesRegex(comfyui.ComfyUIError, "was not found on this computer"):
            self.run_handoff(Job(), fake.url, output_dir=str(self.temp / "missing"))
        self.assertNotIn("unload", self.log)

    def test_a_closed_comfyui_fails_before_the_engine_unloads(self):
        with self.assertRaisesRegex(comfyui.ComfyUIUnavailable, "ComfyUI is not answering at .*Start ComfyUI"):
            self.run_handoff(Job(), closed_port_url())
        self.assertNotIn("unload", self.log)

    def test_another_server_at_the_address_is_not_taken_for_comfyui(self):
        fake = self.fake(comfyui=False)
        with self.assertRaisesRegex(comfyui.ComfyUIError, "is not ComfyUI"):
            self.run_handoff(Job(), fake.url)
        self.assertNotIn("unload", self.log)

    def test_a_workflow_without_the_chosen_input_fails_before_anything_runs(self):
        fake = self.fake()
        for changes, message in (({"prompt_node": "40"}, "has no input multiline_text on node 40"),
                                 ({"prompt_node": "6", "prompt_input": "text"}, "connected to another node")):
            with self.subTest(changes=changes), self.assertRaisesRegex(comfyui.ComfyUIError, message):
                self.run_handoff(Job(), fake.url, **changes)
        self.assertEqual(self.log, [])

    def test_a_refused_workflow_names_the_node_and_frees_nothing(self):
        refusal = {"error": {"message": "Prompt outputs failed validation"},
                   "node_errors": {"4": {"class_type": "CheckpointLoaderSimple",
                                         "errors": [{"message": "Value not in list", "details": "ckpt_name: missing"}]}}}
        fake = self.fake(refusal=refusal)
        with self.assertRaisesRegex(comfyui.ComfyUIError, "refused the workflow: Prompt outputs failed validation; "
                                    r"CheckpointLoaderSimple #4: Value not in list \(ckpt_name: missing\)"):
            self.run_handoff(Job(), fake.url)
        self.assert_order("unload", "POST /prompt")
        self.assertEqual(fake.posts, [])

    def test_a_failed_render_reports_comfyui_error_and_still_frees(self):
        entry = {"status": {"status_str": "error", "completed": False, "messages": [
            ["execution_start", {}], ["execution_error", {"node_id": "8", "node_type": "VAEDecode",
                                                          "exception_message": "out of memory"}]]}, "outputs": {}}
        fake = self.fake(entry=entry)
        with self.assertRaisesRegex(comfyui.ComfyUIError, "ComfyUI failed in VAEDecode #8: out of memory"):
            self.run_handoff(Job(), fake.url)
        self.assertEqual(self.log[-1], "POST /free")

    def test_a_job_removed_in_comfyui_fails_and_frees(self):
        fake = self.fake(pending=0, renders=0)
        fake.lost = True
        with self.assertRaisesRegex(comfyui.ComfyUIError, "left ComfyUI's queue without a result"):
            self.run_handoff(Job(), fake.url)
        self.assertEqual(self.log[-1], "POST /free")

    def test_comfyui_going_silent_during_the_run_fails_after_a_grace_period(self):
        fake = self.fake(renders=10 ** 6)
        fake.silent = True
        with self.assertRaisesRegex(comfyui.ComfyUIError, "stopped answering during the run"):
            self.run_handoff(Job(), fake.url)
        self.assertEqual(fake.posts, [("/free", {"unload_models": True, "free_memory": True})])

    def run_in_background(self, job, fake):
        errors = []

        def target():
            try:
                self.run_handoff(job, fake.url)
            except BaseException as exc:  # handed to the test thread
                errors.append(exc)

        worker = threading.Thread(target=target, daemon=True)
        worker.start()
        self.assertTrue(fake.queued.wait(5), self.log)
        return worker, errors

    def test_cancel_removes_the_comfyui_job_and_still_frees(self):
        fake, job = self.fake(renders=10 ** 6), Job()
        worker, errors = self.run_in_background(job, fake)
        job.cancel()
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], JobCancelled)
        self.assertEqual(fake.posts, [("/queue", {"delete": ["p1"]}), ("/interrupt", {"prompt_id": "p1"}),
                                      ("/free", {"unload_models": True, "free_memory": True})])

    def test_closing_the_app_leaves_the_render_running_but_frees_after_it(self):
        fake, job = self.fake(renders=10 ** 6), Job()
        worker, errors = self.run_in_background(job, fake)
        with job.lock:
            job.stopping = True
        job.interrupt_requests()
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertRegex(str(errors[0]), "shutting down")
        self.assertEqual(fake.posts, [("/free", {"unload_models": True, "free_memory": True})])

    def test_an_engine_still_generating_blocks_the_send(self):
        fake = self.fake()
        self.engine.status = "pending"
        with self.assertRaisesRegex(comfyui.ComfyUIError, "still generating"):
            self.run_handoff(Job(), fake.url)
        self.assertNotIn("POST /prompt", self.log)


class SettingsTests(unittest.TestCase):
    def test_a_loaded_workflow_gets_its_prompt_list_input_and_shows_only_text_inputs(self):
        saved = comfyui.merge_comfyui_settings(None, {"workflow": workflow(), "workflow_name": "set_api.json"})
        self.assertEqual((saved["prompt_node"], saved["prompt_input"]), ("12", "multiline_text"))
        public = comfyui.public_comfyui_settings(saved)
        self.assertNotIn("workflow", public)
        self.assertEqual(public["url"], comfyui.DEFAULT_COMFYUI_URL)
        self.assertEqual(public["workflow_name"], "set_api.json")
        self.assertEqual([(row["node"], row["input"]) for row in public["prompt_inputs"]],
                         [("12", "multiline_text"), ("3", "sampler_name"), ("12", "prepend_text"),
                          ("12", "append_text"), ("9", "filename_prefix"), ("5", "aspect_ratio")])
        self.assertEqual(public["prompt_inputs"][0]["label"], "Prompts #12 · multiline_text")

    def test_the_workflow_text_from_a_file_is_parsed(self):
        saved = comfyui.merge_comfyui_settings(None, {"workflow": json.dumps(workflow())})
        self.assertEqual(saved["workflow"], workflow())

    def test_editor_format_and_other_shapes_are_refused_clearly(self):
        for value, message in (({"nodes": [], "links": []}, r"editor format.*Export \(API\)"),
                               ("{not json", "not valid JSON"), ({}, "at least one node"),
                               ({"1": {"inputs": {}}}, "Node 1 .* no class_type")):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, message):
                comfyui.merge_comfyui_settings(None, {"workflow": value})

    def test_a_workflow_without_a_prompt_list_needs_a_choice_before_it_runs(self):
        graph = {key: node for key, node in workflow().items() if key != "12"}
        saved = comfyui.merge_comfyui_settings({"url": "http://127.0.0.1:8188"}, {"workflow": graph})
        self.assertIsNone(saved["prompt_node"])
        with self.assertRaisesRegex(ValueError, "no prompt-list input"):
            comfyui.runnable_comfyui_settings(saved)
        chosen = comfyui.merge_comfyui_settings(saved, {"prompt_node": "3", "prompt_input": "sampler_name"})
        self.assertEqual(comfyui.runnable_comfyui_settings(chosen)["prompt_node"], "3")

    def test_the_prompt_input_must_hold_text_in_the_saved_workflow(self):
        saved = comfyui.merge_comfyui_settings(None, {"workflow": workflow()})
        for update, message in (({"prompt_node": "6", "prompt_input": "text"}, "connected to another node"),
                                ({"prompt_node": "3", "prompt_input": "seed"}, "connected to another node or is not text"),
                                ({"prompt_node": "40", "prompt_input": "text"}, "no input text on node 40"),
                                ({"prompt_node": "12"}, "both the node and the input")):
            with self.subTest(update=update), self.assertRaisesRegex(ValueError, message):
                comfyui.merge_comfyui_settings(saved, update)
        with self.assertRaisesRegex(ValueError, "Load a ComfyUI workflow"):
            comfyui.merge_comfyui_settings({}, {"prompt_node": "12", "prompt_input": "multiline_text"})

    def test_nothing_runs_before_a_workflow_is_loaded(self):
        with self.assertRaisesRegex(ValueError, r"Load your ComfyUI workflow \(API format\)"):
            comfyui.runnable_comfyui_settings({"url": "http://127.0.0.1:8188"})

    def test_the_address_must_be_a_plain_http_address(self):
        self.assertEqual(comfyui.merge_comfyui_settings(None, {"url": " http://127.0.0.1:8188/ "})["url"],
                         "http://127.0.0.1:8188")
        for url in ("127.0.0.1:8188", "ftp://127.0.0.1:8188", "http://", "http://127.0.0.1:99999",
                    "http://name:word@127.0.0.1:8188", "http://127.0.0.1:8188/?a=1"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "must look like"):
                comfyui.merge_comfyui_settings(None, {"url": url})

    def test_the_output_folder_is_optional_and_must_be_a_full_path(self):
        self.assertEqual(comfyui.public_comfyui_settings(None)["output_dir"], "")
        saved = comfyui.merge_comfyui_settings(None, {"output_dir": f"  {Path.cwd()}  "})
        self.assertEqual(saved["output_dir"], str(Path.cwd()))
        self.assertEqual(comfyui.public_comfyui_settings(saved)["output_dir"], str(Path.cwd()))
        self.assertIsNone(comfyui.merge_comfyui_settings(saved, {"output_dir": " "})["output_dir"])
        for value in ("relative/output", 3, "x" * 1025):
            with self.subTest(value=str(value)[:20]), self.assertRaisesRegex(ValueError, "output folder must be"):
                comfyui.merge_comfyui_settings(None, {"output_dir": value})

    def test_unknown_settings_are_refused(self):
        with self.assertRaisesRegex(ValueError, "Unknown ComfyUI settings"):
            comfyui.validate_comfyui_settings({"port": 8188})

    def test_prompts_are_checked_before_sending(self):
        for prompts, message in (([], "at least one prompt"), (["a", " \n "], "Prompt 2 is empty"),
                                 (["a"] * (comfyui.MAX_PROMPTS + 1), "at most"), ([3], "Prompt 1 must be text")):
            with self.subTest(prompts=prompts[:3]), self.assertRaisesRegex(ValueError, message):
                comfyui.prompt_lines(prompts)


if __name__ == "__main__":
    unittest.main()
