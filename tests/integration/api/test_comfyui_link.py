"""The ComfyUI link over HTTP: its saved settings, one run from POST /api/comfyui/run to a finished job, and the Gallery
that shows only what such runs saved."""

import asyncio
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

import local_app as local
from goated_prompter.backends import comfyui
from goated_prompter.local_jobs import Job
from tests.helpers import enter_context
from tests.support.comfyui import FakeComfyUI, FakeEngine, image_bytes, workflow


class ComfyUILinkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        enter_context(self, patch.dict(os.environ, {"GOATED_PROMPTER_USER_DIR": str(Path(self.temp.name) / "directors")}))
        self.settings_path = Path(self.temp.name) / "data" / "settings.json"
        self.app = local.create_app(config_loader=lambda: {"backend": "mock"}, settings_path=self.settings_path)
        self.client = TestClient(TestServer(self.app), headers={"Host": "127.0.0.1:8190"})
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def put(self, comfy):
        return await self.client.put("/api/settings", json={"comfyui": comfy})

    async def test_settings_keep_the_workflow_on_the_server_and_merge_updates(self):
        response = await self.client.get("/api/settings")
        self.assertEqual((await response.json())["comfyui"], {"url": comfyui.DEFAULT_COMFYUI_URL, "workflow_name": "",
                                                             "prompt_node": None, "prompt_input": None,
                                                             "prompt_inputs": [], "output_dir": ""})
        response = await self.put({"workflow": json.dumps(workflow()), "workflow_name": "set_api.json"})
        self.assertEqual(response.status, 200, await response.text())
        public = (await response.json())["comfyui"]
        self.assertEqual((public["workflow_name"], public["prompt_node"], public["prompt_input"]),
                         ("set_api.json", "12", "multiline_text"))
        self.assertNotIn("workflow", public)
        response = await self.put({"url": "http://127.0.0.1:8189"})
        self.assertEqual(response.status, 200)
        saved = json.loads(self.settings_path.read_text(encoding="utf-8"))["comfyui"]
        self.assertEqual(saved["workflow"], workflow())
        self.assertEqual((saved["url"], saved["prompt_node"]), ("http://127.0.0.1:8189", "12"))
        response = await self.put({"workflow": {"nodes": [], "links": []}})
        self.assertEqual(response.status, 400)
        self.assertIn("Export (API)", (await response.json())["error"])
        response = await self.put({"output_dir": "relative/output"})
        self.assertEqual(response.status, 400)
        self.assertIn("full folder path", (await response.json())["error"])
        response = await self.put({"output_dir": self.temp.name})
        self.assertEqual((await response.json())["comfyui"]["output_dir"], self.temp.name)

    async def test_run_needs_a_workflow_and_a_free_engine(self):
        response = await self.client.post("/api/comfyui/run", json={"prompts": ["A quiet room."]})
        self.assertEqual(response.status, 400)
        self.assertIn("Load your ComfyUI workflow", (await response.json())["error"])
        await self.put({"workflow": workflow()})
        response = await self.client.post("/api/comfyui/run", json={"prompts": [" "]})
        self.assertEqual(response.status, 400)
        self.assertIn("Prompt 1 is empty", (await response.json())["error"])
        for payload, message in (({"prompts": ["A quiet room."], "aspect": "7:5"}, "aspect ratios the app offers"),
                                 ({"prompts": ["A quiet room."], "size": "large"}, "optionally, their aspect ratio"),
                                 ({"prompts": ["A quiet room."], "details": []}, "one details entry per prompt")):
            response = await self.client.post("/api/comfyui/run", json=payload)
            self.assertEqual(response.status, 400)
            self.assertIn(message, (await response.json())["error"])
        busy = Job()
        self.app[local.STATE].jobs[busy.id] = busy
        response = await self.client.post("/api/comfyui/run", json={"prompts": ["A quiet room."]})
        self.assertEqual(response.status, 409)
        self.assertEqual((await response.json())["active_job"]["id"], busy.id)

    async def finish(self, job):
        for _ in range(500):
            job = await (await self.client.get(f"/api/jobs/{job['id']}")).json()
            if job["status"] not in ("running", "cancelling"):
                return job
            await asyncio.sleep(.01)
        return job

    async def test_a_run_saves_each_image_with_its_prompt_and_the_gallery_shows_only_those(self):
        log = []
        root = Path(self.temp.name) / "ComfyUI"
        fake = FakeComfyUI(log, root=root)
        self.addCleanup(fake.close)
        enter_context(self, patch.object(comfyui, "POLL_SECONDS", 0.01))
        enter_context(self, patch.object(comfyui, "get_process_manager", return_value=FakeEngine(log)))
        await self.put({"url": fake.url, "workflow": workflow(), "workflow_name": "set_api.json"})
        response = await self.client.get("/api/gallery")
        self.assertEqual((await response.json())["runs"], [])
        prompts = ["A quiet room.", "A lamp on a desk."]
        details = [{"request": "Quiet rooms", "entries": {"Place": "a study"}, "scene": {"Camera": "wide"}}, None]
        response = await self.client.post("/api/comfyui/run", json={"prompts": prompts, "aspect": "2:3",
                                                                     "details": details})
        self.assertEqual(response.status, 202, await response.text())
        job = await response.json()
        self.assertEqual(job["kind"], "comfyui")
        job = await self.finish(job)
        self.assertEqual(job["status"], "succeeded", job)
        self.assertEqual([call for call in log if call in ("unload", "POST /prompt", "POST /free")],
                         ["unload", "POST /prompt", "POST /free"])
        self.assertEqual(fake.prompts[0]["12"]["inputs"]["multiline_text"], "A quiet room.\nA lamp on a desk.")
        self.assertEqual(fake.prompts[0]["5"]["inputs"]["aspect_ratio"], "2:3 (Portrait Photo)")
        run = job["result"]["run"]
        folder = root / "output" / "goated-prompter"
        self.assertEqual([(folder / f"{run}_0000{number}_.txt").read_text(encoding="utf-8") for number in (1, 2)], prompts)
        # Files in the folder that no run of this app recorded are never shown.
        (folder / "made-in-comfyui_00001_.png").write_bytes(b"png")
        listed = await (await self.client.get("/api/gallery")).json()
        self.assertEqual([(item["id"], [(image["filename"], image["prompt"]) for image in item["images"]])
                          for item in listed["runs"]],
                         [(run, [(f"{run}_00001_.png", prompts[0]), (f"{run}_00002_.png", prompts[1])])])
        response = await self.client.get(listed["runs"][0]["images"][1]["url"])
        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "image/png")
        self.assertEqual(await response.read(), image_bytes(f"{run}_00002_.png"))
        for path in (f"/api/gallery/images/{run}/2", "/api/gallery/images/20261130-000000-ffff/0",
                     "/api/gallery/images/made-in-comfyui/0"):
            with self.subTest(path=path):
                self.assertEqual((await self.client.get(path)).status, 404)
        self.assertEqual([image["details"] for image in listed["runs"][0]["images"]], details)
        # Rejecting moves the image and its prompt file out of the training set; restoring moves them back.
        response = await self.client.post(f"/api/gallery/images/{run}/0/reject", json={"reasons": ["Anatomy"]})
        self.assertEqual(response.status, 200, await response.text())
        self.assertEqual((await response.json())["runs"][0]["images"][0]["rejected"], ["Anatomy"])
        self.assertEqual(sorted(path.name for path in (folder / "rejected").iterdir()),
                         [f"{run}_00001_.png", f"{run}_00001_.txt"])
        self.assertEqual((await self.client.get(listed["runs"][0]["images"][0]["url"])).status, 200)
        response = await self.client.post(f"/api/gallery/images/{run}/0/reasons", json={"reasons": ["Other"]})
        self.assertEqual((await response.json())["runs"][0]["images"][0]["rejected"], ["Other"])
        response = await self.client.post(f"/api/gallery/images/{run}/0/reject", json={"reasons": []})
        self.assertEqual(response.status, 400)
        response = await self.client.post(f"/api/gallery/images/{run}/0/restore")
        self.assertIsNone((await response.json())["runs"][0]["images"][0]["rejected"])
        self.assertTrue((folder / f"{run}_00001_.txt").is_file())


if __name__ == "__main__":
    unittest.main()
