"""A ComfyUI stand-in on a loopback port and a stand-in prompt engine; both write to one shared call log."""

from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from types import SimpleNamespace
from urllib.parse import parse_qs, unquote

WORKFLOW = {
    "3": {"class_type": "KSampler", "inputs": {"seed": 1, "positive": ["6", 0], "sampler_name": "euler",
                                               "latent_image": ["7", 0]},
          "_meta": {"title": "KSampler"}},
    "6": {"class_type": "CLIPTextEncode", "inputs": {"text": ["12", 0], "clip": ["4", 1]}},
    "12": {"class_type": "CR Prompt List", "inputs": {"prepend_text": "", "multiline_text": "old line",
                                                     "append_text": "", "start_index": 4, "max_rows": 1},
           "_meta": {"title": "Prompts"}},
    "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "set", "images": ["8", 0]}},
    "10": {"class_type": "PreviewImage", "inputs": {"images": ["8", 0]}},
    "5": {"class_type": "ResolutionSelector", "inputs": {"aspect_ratio": "9:16 (Portrait Widescreen)", "megapixels": 1.0,
                                                         "multiple": 16}},
    "7": {"class_type": "EmptyLatentImage", "inputs": {"width": ["5", 0], "height": ["5", 1], "batch_size": 1}},
}

# How ComfyUI 0.46 describes the node types the link looks up (GET /object_info/<node>).
OBJECT_INFO = {
    "ResolutionSelector": {
        "input": {"required": {"aspect_ratio": ["COMBO", {"options": [
            "1:1 (Square)", "2:3 (Portrait Photo)", "3:2 (Photo)", "3:4 (Portrait Standard)", "4:3 (Standard)",
            "9:16 (Portrait Widescreen)", "16:9 (Widescreen)", "21:9 (Ultrawide)"]}],
            "megapixels": ["FLOAT", {}], "multiple": ["INT", {}]}},
        "output": ["INT", "INT"], "output_name": ["width", "height"]},
    "EmptyLatentImage": {"input": {"required": {"width": ["INT", {}], "height": ["INT", {}], "batch_size": ["INT", {}]}},
                         "output": ["LATENT"], "output_name": ["LATENT"]},
    "ComfyNumberConvert": {"input": {"required": {"value": ["COMFY_MULTITYPED_V3", {}]}},
                           "output": ["FLOAT", "INT"], "output_name": ["FLOAT", "INT"]},
}

FINISHED = {
    "status": {"status_str": "success", "completed": True, "messages": []},
    "outputs": {"9": {"images": [{"filename": "set_00001_.png", "subfolder": "", "type": "output"},
                                 {"filename": "set_00002_.png", "subfolder": "", "type": "output"}]},
                "10": {"images": [{"filename": "preview.png", "subfolder": "", "type": "temp"}]}},
}


def workflow():
    return deepcopy(WORKFLOW)


def image_bytes(name):
    return b"\x89PNG\r\n\x1a\n" + name.encode()


class FakeEngine:
    """The prompt engine's process manager: records the unload in the shared log."""

    def __init__(self, log, status="unloaded"):
        self.log, self.status = log, status

    def request_unload(self):
        self.log.append("unload")
        return self.status


def renders_state(folder):
    """The part of the app's state a handoff uses: where it keeps its job records."""
    return SimpleNamespace(renders_path=Path(folder) / "comfyui_renders")


class FakeComfyUI:
    """Answers the ComfyUI endpoints a handoff uses. The queued job waits `pending` queue polls, runs for `renders`
    polls, then finishes with `entry`; `lost` drops it from the queue with no result, `silent` stops answering.

    With a `root` folder it lays out ComfyUI's own folders there (custom_nodes, output, temp) and, without an `entry`,
    renders like ComfyUI: one image per prompt line for every saving node (`saves`), saved under the node's
    filename_prefix in output/, and one preview per line in temp/."""

    def __init__(self, log, *, pending=1, renders=2, entry=None, refusal=None, comfyui=True, root=None, saves=True,
                 argv=None, object_info=None):
        self.log, self.pending, self.renders = log, pending, renders
        self.entry = deepcopy(entry) if entry is not None else None if root is not None else deepcopy(FINISHED)
        self.refusal, self.comfyui = refusal, comfyui
        self.root, self.saves, self.argv = (Path(root) if root is not None else None), saves, argv or ["main.py"]
        self.object_info = deepcopy(OBJECT_INFO if object_info is None else object_info)
        self.lost = self.silent = self.done = False
        self.prompts, self.posts = [], []
        self.queued = threading.Event()
        if self.root is not None:
            for name in ("custom_nodes", "output", "temp"):
                (self.root / name).mkdir(parents=True, exist_ok=True)
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _answer(self):
                size = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(size)) if size else None
                answer = fake.respond(self.command, self.path, body)
                if answer is None:  # drop the connection without an answer
                    self.close_connection = True
                    return
                status, payload = answer
                data = payload if isinstance(payload, bytes) else b"" if payload is None else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "image/png" if isinstance(payload, bytes) else "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = _answer

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    @property
    def output(self):
        return self.root / "output"

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def render(self, graph):
        """Like ComfyUI: every prompt line (of the list the text encoder reads) runs once through each saving node and
        the preview."""
        lines = [line for node in graph.values() if node["class_type"] == "CLIPTextEncode"
                 for line in graph[node["inputs"]["text"][0]]["inputs"]["multiline_text"].splitlines()]
        outputs = {}
        for node_id, node in graph.items():
            images = []
            for number, _line in enumerate(lines, 1):
                if node["class_type"] == "SaveImage" and self.saves:
                    folder, _, name = node["inputs"]["filename_prefix"].rpartition("/")
                    image = {"filename": f"{name}_{number:05}_.png", "subfolder": folder, "type": "output"}
                elif node["class_type"] == "PreviewImage":
                    image = {"filename": f"preview_{node_id}_{number}.png", "subfolder": "", "type": "temp"}
                else:
                    continue
                path = self.root / image["type"] / image["subfolder"] / image["filename"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(image_bytes(image["filename"]))
                images.append(image)
            if images:
                outputs[node_id] = {"images": images}
        return {"status": {"status_str": "success", "completed": True, "messages": []}, "outputs": outputs}

    def view(self, query):
        query = {key: values[0] for key, values in parse_qs(query).items()}
        if self.root is None:
            return 404, None
        path = self.root / query["type"] / query.get("subfolder", "") / query["filename"]
        return (200, path.read_bytes()) if path.is_file() else (404, None)

    def respond(self, method, path, body):
        path, _, query = path.partition("?")
        self.log.append(f"{method} {path}")
        if path == "/system_stats":
            return (200, {"system": {"comfyui_version": "0.46.0", "argv": self.argv}}) if self.comfyui else (404, None)
        if path.startswith("/object_info/"):
            name = unquote(path.removeprefix("/object_info/"))
            return 200, {name: self.object_info[name]} if name in self.object_info else {}
        if path == "/internal/folder_paths":
            return (200, {"custom_nodes": [str(self.root / "custom_nodes")]}) if self.root is not None else (404, None)
        if path == "/prompt":
            if self.refusal:
                return 400, self.refusal
            self.prompts.append(body["prompt"])
            if self.entry is None:
                self.entry = self.render(body["prompt"])
            self.queued.set()
            return 200, {"prompt_id": "p1", "number": 1, "node_errors": {}}
        if method == "POST":
            self.posts.append((path, body))
            return 200, None
        if self.silent:
            return None
        if path == "/view":
            return self.view(query)
        if path == "/history/p1":
            return 200, {"p1": self.entry} if self.done else {}
        if path == "/queue":
            if self.pending > 0:
                self.pending -= 1
                return 200, {"queue_running": [[0, "other", {}, {}, []]], "queue_pending": [[2, "p1", {}, {}, []]]}
            if self.renders > 0:
                self.renders -= 1
                return 200, {"queue_running": [[1, "p1", {}, {}, []]], "queue_pending": []}
            # Finished between the history call and this one, unless it was removed.
            self.done = not self.lost
            return 200, {"queue_running": [], "queue_pending": []}
        return 404, None
