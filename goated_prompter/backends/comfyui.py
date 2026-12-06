"""The ComfyUI link: hands finished prompts to the owner's own ComfyUI as one job.

Goated Prompter never starts or stops ComfyUI; it uses its HTTP API and writes only into its output/goated-prompter
folder. The prompt engine and an image model do not
fit on the GPU together, so one handoff runs in this order: free the prompt engine's memory, queue the owner's
API-format workflow once with every prompt in its prompt-list input (the text encoder and the diffusion model each load
once), follow that job through /queue and /history, then ask ComfyUI to free its memory so the prompt engine can load
again next time. Every image of the job ends up in ComfyUI's output/goated-prompter folder with its prompt beside it
(see comfyui_renders).
"""

from copy import deepcopy
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from ..options.dataset import aspect_value, image_size
from .base import GoatedPrompterError
from .comfyui_graph import with_aspect, with_fresh_seeds, with_size
from .comfyui_renders import (OUTPUT_SUBFOLDER, image_details, keep_images, new_record, new_run_id, save_prefix,
                              write_record)
from .llama_cpp_process import get_process_manager

DEFAULT_COMFYUI_URL = "http://127.0.0.1:8188"
# The owner's dataset workflows read the prompts one per line from this node's text.
PROMPT_LIST_NODE = "CR Prompt List"
PROMPT_LIST_INPUT = "multiline_text"
MAX_PROMPTS = 1000
MAX_PROMPT_CHARS = 20000
MAX_WORKFLOW_NODES = 5000
POLL_SECONDS = 1.0
# How long ComfyUI may stop answering during a run before the run fails.
UNREACHABLE_SECONDS = 30.0
_SETTINGS_KEYS = frozenset({"url", "workflow", "workflow_name", "prompt_node", "prompt_input", "output_dir"})
# ComfyUI is usually on loopback; never route its calls through a system proxy.
_OPENER = build_opener(ProxyHandler({}))


class ComfyUIError(GoatedPrompterError):
    """ComfyUI could not take or finish the job; the message is shown to the user."""


class ComfyUIUnavailable(ComfyUIError):
    """Nothing answered at the ComfyUI address."""


def _valid_port(parts):
    try:
        return parts.port is None or parts.port > 0
    except ValueError:
        return False


def comfyui_url(value):
    text = str(value if value is not None else "").strip().rstrip("/")
    parts = urlsplit(text)
    if (parts.scheme not in {"http", "https"} or not parts.hostname or not _valid_port(parts) or parts.username
            or parts.password or parts.query or parts.fragment):
        raise ValueError(f"The ComfyUI address must look like {DEFAULT_COMFYUI_URL}.")
    return text


def api_workflow(value):
    """The owner's workflow in ComfyUI's API format: {node id: {"class_type": ..., "inputs": {...}}}."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError as exc:
            raise ValueError("The ComfyUI workflow is not valid JSON.") from exc
    if isinstance(value, dict) and "nodes" in value and "links" in value:
        raise ValueError("This workflow is in ComfyUI's editor format. In ComfyUI, open it and use "
                         "Workflow > Export (API), then load that file.")
    if not isinstance(value, dict) or not value or len(value) > MAX_WORKFLOW_NODES:
        raise ValueError("The ComfyUI workflow must be an API-format workflow with at least one node.")
    for node_id, node in value.items():
        if (not isinstance(node, dict) or not isinstance(node.get("class_type"), str)
                or not isinstance(node.get("inputs"), dict)):
            raise ValueError(f"Node {node_id} of the ComfyUI workflow has no class_type and inputs; "
                             "export the workflow with Workflow > Export (API).")
    return value


def default_prompt_input(workflow):
    """The first prompt-list node's text input, or (None, None)."""
    for node_id, node in workflow.items():
        if node["class_type"] == PROMPT_LIST_NODE and isinstance(node["inputs"].get(PROMPT_LIST_INPUT), str):
            return node_id, PROMPT_LIST_INPUT
    return None, None


def prompt_inputs(workflow):
    """Every input holding text, which can receive the prompt list; the default one first."""
    rows = []
    for node_id, node in workflow.items():
        title = str((node.get("_meta") or {}).get("title") or node["class_type"])
        rows += [{"node": node_id, "input": name, "label": f"{title} #{node_id} · {name}"}
                 for name, value in node["inputs"].items() if isinstance(value, str)]
    preferred = default_prompt_input(workflow)
    return sorted(rows, key=lambda row: (row["node"], row["input"]) != preferred)


def _check_prompt_input(workflow, node_id, name):
    node = workflow.get(node_id)
    if node is None or name not in node["inputs"]:
        raise ValueError(f"The ComfyUI workflow has no input {name} on node {node_id}. "
                         "Choose the input that receives the prompts in Settings.")
    if not isinstance(node["inputs"][name], str):
        raise ValueError(f"Input {name} of node {node_id} is connected to another node or is not text. "
                         "Choose an input that holds text.")


def validate_comfyui_settings(value):
    """Saved ComfyUI settings, or a partial update of them; each given field is checked."""
    if not isinstance(value, dict) or value.keys() - _SETTINGS_KEYS:
        raise ValueError("Unknown ComfyUI settings.")
    result = dict(value)
    if "url" in result:
        result["url"] = comfyui_url(result["url"])
    if result.get("workflow") is not None:
        result["workflow"] = api_workflow(result["workflow"])
    for key in ("workflow_name", "prompt_node", "prompt_input"):
        if result.get(key) is not None and (not isinstance(result[key], str) or len(result[key]) > 255):
            raise ValueError(f"ComfyUI {key} must be text of at most 255 characters.")
    if result.get("output_dir") is not None:
        # Empty: the folder ComfyUI reports is used.
        if not isinstance(result["output_dir"], str) or len(result["output_dir"]) > 1024:
            raise ValueError("ComfyUI's output folder must be a folder path of at most 1024 characters.")
        result["output_dir"] = result["output_dir"].strip() or None
        if result["output_dir"] is not None and not Path(result["output_dir"]).is_absolute():
            raise ValueError("ComfyUI's output folder must be a full folder path, starting with its drive.")
    if (result.get("prompt_node") is None) != (result.get("prompt_input") is None):
        raise ValueError("Choose both the node and the input that receive the prompts.")
    if "workflow" in result and result.get("prompt_node") is not None:
        if result["workflow"] is None:
            raise ValueError("Load a ComfyUI workflow before choosing its prompt input.")
        _check_prompt_input(result["workflow"], result["prompt_node"], result["prompt_input"])
    return result


def merge_comfyui_settings(saved, update):
    """Apply a partial update; a newly loaded workflow gets its prompt-list input chosen automatically."""
    update = validate_comfyui_settings(update)
    merged = {**(saved or {}), **update}
    if "workflow" in update and "prompt_node" not in update:
        found = default_prompt_input(update["workflow"]) if update["workflow"] is not None else (None, None)
        merged["prompt_node"], merged["prompt_input"] = found
    if merged.get("prompt_node") is not None and merged.get("workflow") is None:
        raise ValueError("Load a ComfyUI workflow before choosing its prompt input.")
    return validate_comfyui_settings(merged)


def public_comfyui_settings(saved):
    """What the Settings page shows: everything but the workflow itself."""
    saved = saved or {}
    workflow = saved.get("workflow")
    return {"url": saved.get("url", DEFAULT_COMFYUI_URL),
            "workflow_name": (saved.get("workflow_name") or "API workflow") if workflow else "",
            "prompt_node": saved.get("prompt_node"), "prompt_input": saved.get("prompt_input"),
            "prompt_inputs": prompt_inputs(workflow) if workflow else [], "output_dir": saved.get("output_dir") or ""}


def runnable_comfyui_settings(saved):
    """The saved settings a run needs, or a ValueError saying what to set up first."""
    saved = saved or {}
    if not saved.get("workflow"):
        raise ValueError("Load your ComfyUI workflow (API format) in Settings first.")
    if saved.get("prompt_node") is None:
        raise ValueError("The ComfyUI workflow has no prompt-list input. Choose the input that receives the "
                         "prompts in Settings.")
    return {"url": saved.get("url", DEFAULT_COMFYUI_URL), "workflow": saved["workflow"],
            "prompt_node": saved["prompt_node"], "prompt_input": saved["prompt_input"],
            "output_dir": saved.get("output_dir") or ""}


def prompt_lines(prompts):
    """One line per prompt: a prompt-list node splits its text at line breaks."""
    if not isinstance(prompts, list) or not prompts:
        raise ValueError("Send at least one prompt to ComfyUI.")
    if len(prompts) > MAX_PROMPTS:
        raise ValueError(f"Send at most {MAX_PROMPTS} prompts to ComfyUI at once.")
    lines = []
    for number, prompt in enumerate(prompts, 1):
        if not isinstance(prompt, str) or len(prompt) > MAX_PROMPT_CHARS:
            raise ValueError(f"Prompt {number} must be text of at most {MAX_PROMPT_CHARS} characters.")
        line = " ".join(prompt.split())
        if not line:
            raise ValueError(f"Prompt {number} is empty.")
        lines.append(line)
    return lines


def comfyui_aspect(value):
    """The image shape a tab asks the job to render in, a ratio ("2:3") or an exact size ("1024x1024"); None keeps the
    workflow's own ("Auto"). Raises ValueError."""
    if value is None or value == "Auto":
        return None
    return aspect_value(value)


def prompt_details(details, prompts):
    """What each prompt was made from (one entry per prompt, None for none), or None when the tab sends nothing."""
    if details is None:
        return None
    if not isinstance(details, list) or not isinstance(prompts, list) or len(details) != len(prompts):
        raise ValueError("Send one details entry per prompt.")
    return [image_details(item) for item in details]


def with_prompts(settings, prompts, run_id):
    """A copy of the workflow whose prompt-list input holds every prompt, one per line, and whose saving nodes save
    into output/goated-prompter under the run's name."""
    lines = prompt_lines(prompts)
    workflow = deepcopy(settings["workflow"])
    try:
        _check_prompt_input(workflow, settings["prompt_node"], settings["prompt_input"])
    except ValueError as exc:
        raise ComfyUIError(str(exc)) from None
    inputs = workflow[settings["prompt_node"]]["inputs"]
    inputs[settings["prompt_input"]] = "\n".join(lines)
    # A list node that renders a window of its lines (start_index, max_rows) renders all of them, from the first.
    if type(inputs.get("start_index")) is int:
        inputs["start_index"] = 0
    if type(inputs.get("max_rows")) is int:
        inputs["max_rows"] = len(lines)
    for node in workflow.values():
        if isinstance(node["inputs"].get("filename_prefix"), str):
            node["inputs"]["filename_prefix"] = save_prefix(run_id)
    return workflow


def _json(raw):
    try:
        return json.loads(raw.decode("utf-8")) if raw else None
    except (UnicodeDecodeError, ValueError):
        return None


def _refusal(body):
    """ComfyUI's validation answer to /prompt as one readable sentence."""
    body = body if isinstance(body, dict) else {}
    error = body.get("error")
    reasons = [str(error.get("message") or "invalid workflow") if isinstance(error, dict) else str(error or "invalid workflow")]
    for node_id, info in (body.get("node_errors") or {}).items():
        info = info if isinstance(info, dict) else {}
        for item in info.get("errors") or []:
            item = item if isinstance(item, dict) else {}
            detail = f" ({item['details']})" if item.get("details") else ""
            reasons.append(f"{info.get('class_type', 'node')} #{node_id}: {item.get('message', 'error')}{detail}")
    return "ComfyUI refused the workflow: " + "; ".join(reasons[:6])


def _failure(entry):
    """Why a finished ComfyUI job has no result."""
    for kind, data in (entry.get("status") or {}).get("messages") or []:
        data = data if isinstance(data, dict) else {}
        if kind == "execution_interrupted":
            return "The job was stopped in ComfyUI."
        if kind == "execution_error":
            return (f"ComfyUI failed in {data.get('node_type', 'a node')} #{data.get('node_id', '?')}: "
                    f"{data.get('exception_message', 'unknown error')}".strip())
    return "ComfyUI reported an error for this job."


class ComfyUIClient:
    """The few ComfyUI HTTP endpoints one handoff uses."""

    def __init__(self, url, timeout=15.0):
        self.url = comfyui_url(url)
        self.timeout = timeout

    def _call(self, method, path, body=None, *, refusal=None, timeout=None, raw=False):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = Request(self.url + path, data=data, method=method,
                          headers={"Content-Type": "application/json"} if data is not None else {})
        try:
            with _OPENER.open(request, timeout=timeout or self.timeout) as response:
                answer = response.read()
                return answer if raw else _json(answer)
        except HTTPError as exc:
            answer = _json(exc.read())
            raise ComfyUIError(refusal(answer) if refusal else f"ComfyUI answered {exc.code} to {method} {path}.") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise ComfyUIUnavailable(f"ComfyUI is not answering at {self.url}. Start ComfyUI, then try again.") from exc

    def check(self):
        """ComfyUI's version; fails clearly when nothing, or something else, answers at the address."""
        try:
            stats = self._call("GET", "/system_stats")
        except ComfyUIUnavailable:
            raise
        except ComfyUIError:
            stats = None
        system = stats.get("system") if isinstance(stats, dict) else None
        if not isinstance(system, dict):
            raise ComfyUIError(f"The server at {self.url} is not ComfyUI. Check the ComfyUI address in Settings.")
        return str(system.get("comfyui_version") or "")

    def output_folder(self):
        """Where ComfyUI saves images, as it reports it: its --output-directory, else the output folder beside its
        custom_nodes folder (ComfyUI's own layout). None when it does not say."""
        try:
            stats = self._call("GET", "/system_stats")
            system = stats.get("system") if isinstance(stats, dict) else None
            argv = [str(arg) for arg in (system.get("argv") or [])] if isinstance(system, dict) else []
            for position, arg in enumerate(argv):
                if arg == "--output-directory" or arg.startswith("--output-directory="):
                    folder = arg.partition("=")[2] or (argv[position + 1] if position + 1 < len(argv) else "")
                    return folder if Path(folder).is_absolute() else None
            paths = self._call("GET", "/internal/folder_paths")
        except ComfyUIUnavailable:
            raise
        except ComfyUIError:
            return None
        custom = paths.get("custom_nodes") if isinstance(paths, dict) else None
        if isinstance(custom, list) and custom and isinstance(custom[0], str) and custom[0]:
            return str(Path(custom[0]).parent / "output")
        return None

    def describe(self, class_type):
        """ComfyUI's description of one node type (its inputs and outputs), or None when it has none."""
        try:
            answer = self._call("GET", f"/object_info/{quote(class_type, safe='')}")
        except ComfyUIUnavailable:
            raise
        except ComfyUIError:
            return None
        description = answer.get(class_type) if isinstance(answer, dict) else None
        return description if isinstance(description, dict) else None

    def image(self, image):
        """The bytes of one image the job made."""
        query = urlencode({"filename": image["filename"], "subfolder": image.get("subfolder") or "",
                           "type": image["type"]})
        return self._call("GET", f"/view?{query}", raw=True, timeout=60)

    def queue_prompt(self, workflow):
        answer = self._call("POST", "/prompt", {"prompt": workflow}, refusal=_refusal)
        if not isinstance(answer, dict) or not isinstance(answer.get("prompt_id"), str):
            raise ComfyUIError("ComfyUI accepted the workflow but returned no job id.")
        return answer["prompt_id"]

    def history(self, prompt_id):
        answer = self._call("GET", f"/history/{quote(prompt_id, safe='')}")
        entry = answer.get(prompt_id) if isinstance(answer, dict) else None
        return entry if isinstance(entry, dict) else None

    def queue_place(self, prompt_id):
        """("running", 0), ("pending", jobs ahead) or (None, 0) when the job is in neither."""
        answer = self._call("GET", "/queue")
        answer = answer if isinstance(answer, dict) else {}
        if any(item[1] == prompt_id for item in answer.get("queue_running") or []):
            return "running", 0
        pending = sorted(answer.get("queue_pending") or [], key=lambda item: item[0])
        ids = [item[1] for item in pending]
        if prompt_id in ids:
            return "pending", ids.index(prompt_id) + len(answer.get("queue_running") or [])
        return None, 0

    def cancel(self, prompt_id):
        """Remove the job from ComfyUI's queue, or stop it while it runs."""
        self._call("POST", "/queue", {"delete": [prompt_id]}, timeout=3)
        self._call("POST", "/interrupt", {"prompt_id": prompt_id}, timeout=3)

    def free(self):
        """Unload ComfyUI's models and free its memory once nothing runs."""
        self._call("POST", "/free", {"unload_models": True, "free_memory": True})


def _follow(client, prompt_id, job, count):
    """Wait for the job's history entry; report its place in the queue meanwhile."""
    noun = "prompt" if count == 1 else "prompts"
    shown, silent_since = None, None
    while True:
        job.checkpoint()
        try:
            entry = client.history(prompt_id)
            if entry is None:
                place, ahead = client.queue_place(prompt_id)
                if place is None:
                    # It may have finished between the two calls.
                    entry = client.history(prompt_id)
                    if entry is None:
                        raise ComfyUIError("The job left ComfyUI's queue without a result. It was removed in "
                                           "ComfyUI, or ComfyUI restarted.")
        except ComfyUIUnavailable:
            silent_since = silent_since or time.monotonic()
            if time.monotonic() - silent_since > UNREACHABLE_SECONDS:
                raise ComfyUIError("ComfyUI stopped answering during the run. Check ComfyUI's window.") from None
            time.sleep(POLL_SECONDS)
            continue
        silent_since = None
        if entry is not None:
            status = entry.get("status") or {}
            if status.get("status_str") == "error" or not status.get("completed", True):
                raise ComfyUIError(_failure(entry))
            return entry
        message = (f"Rendering {count} {noun} in ComfyUI…" if place == "running"
                   else f"Waiting in ComfyUI's queue ({ahead} ahead)…")
        if message != shown:
            job.set_progress(message)
            shown = message
        time.sleep(POLL_SECONDS)


def _output_folder(client, chosen):
    """ComfyUI's output folder on this computer: the one set in Settings, else the one ComfyUI reports."""
    folder = chosen or client.output_folder()
    if not folder:
        raise ComfyUIError("ComfyUI did not say where its output folder is. Set ComfyUI's output folder in Settings.")
    if not Path(folder).is_dir():
        raise ComfyUIError(f"ComfyUI's output folder {folder} was not found on this computer. "
                           "Set ComfyUI's output folder in Settings.")
    return str(Path(folder).resolve())


def _keep(state, client, entry, lines, output_dir, run_id, prompt_id, details):
    """Put the job's images and prompt files in output/goated-prompter and record them for the Gallery."""
    try:
        images = keep_images(entry, lines, output_dir, run_id, client.image, details)
        if images:
            write_record(state.renders_path, new_record(run_id, prompt_id, output_dir, images))
    except ValueError as exc:
        raise ComfyUIError(str(exc)) from None
    except OSError as exc:
        raise ComfyUIError(f"Could not save the images in {Path(output_dir) / OUTPUT_SUBFOLDER}: "
                           f"{exc.strerror or exc}") from None
    return images


def _describer(client):
    """client.describe, asked once per node type."""
    known = {}

    def describe(class_type):
        if class_type not in known:
            known[class_type] = client.describe(class_type)
        return known[class_type]
    return describe


def _fit(graph, settings, count, aspect, client, job):
    """Fresh seeds and the asked image shape in the job's copy of the workflow; the shape note for the finish message."""
    describe = _describer(client)
    per_image = graph[settings["prompt_node"]]["class_type"] == PROMPT_LIST_NODE
    seeds = with_fresh_seeds(graph, settings["prompt_node"], settings["prompt_input"], count, describe,
                             per_image=per_image)
    job.record_event("Each image gets its own seed." if seeds > 1 else "The job gets a fresh seed." if seeds
                     else "The workflow has no seed input to change.")
    if aspect is None:
        return ""
    size = image_size(aspect)
    if with_size(graph, size, describe) if size else with_aspect(graph, aspect, describe):
        job.record_event(f"Images render at {size[0]} × {size[1]}." if size else f"Images render in {aspect}.")
        return ""
    job.record_event(f"The workflow has no aspect ratio or image size input; it keeps its own shape, not {aspect}.")
    return f" Your workflow has no aspect ratio or image size input, so it kept its own shape instead of {aspect}."


def run_comfyui(state, job, request, config, workflow):
    """One handoff: free the prompt engine, queue one ComfyUI job with every prompt, follow it, free ComfyUI, then keep
    its images and prompts in output/goated-prompter."""
    settings, prompts = workflow["settings"], workflow["prompts"]
    aspect = comfyui_aspect(workflow.get("aspect"))
    details = prompt_details(workflow.get("details"), prompts)
    client = ComfyUIClient(settings["url"])
    run_id = new_run_id()
    lines = prompt_lines(prompts)
    graph = with_prompts(settings, prompts, run_id)
    count = len(prompts)
    job.set_progress("Checking ComfyUI…")
    version = client.check()  # before unloading anything, so a closed ComfyUI costs nothing
    output_dir = _output_folder(client, settings.get("output_dir"))
    job.record_event(f"ComfyUI {version or '(unknown version)'} answers at {client.url}.")
    shape_note = _fit(graph, settings, count, aspect, client, job)
    job.checkpoint()
    job.set_progress("Freeing the prompt engine's GPU memory…")
    unloaded = get_process_manager().request_unload()
    if unloaded == "pending":
        raise ComfyUIError("The prompt engine is still generating. Wait for it to finish, then send again.")
    job.record_event("Prompt engine unloaded." if unloaded == "unloaded" else "No prompt engine was loaded.")
    job.checkpoint()
    prompt_id, interrupt = None, None
    try:
        job.set_progress(f"Sending {count} {'prompt' if count == 1 else 'prompts'} to ComfyUI…")
        prompt_id = client.queue_prompt(graph)
        job.record_event(f"ComfyUI job {prompt_id} queued.")

        def interrupt():
            # Only an explicit cancel stops the render; a closing app leaves it to finish.
            if not job.cancel_requested:
                return
            try:
                client.cancel(prompt_id)
            except ComfyUIError as exc:
                job.record_event(f"Could not cancel the job in ComfyUI: {exc}", "error")

        job.register_interrupt(interrupt)
        entry = _follow(client, prompt_id, job, count)
    finally:
        if interrupt is not None:
            job.unregister_interrupt(interrupt)
        if prompt_id is not None:
            try:
                client.free()
                job.record_event("Asked ComfyUI to unload its models and free memory.")
            except ComfyUIError as exc:
                job.record_event(f"Could not ask ComfyUI to free memory: {exc}", "error")
    job.set_progress("Saving the images and their prompts…")
    images = _keep(state, client, entry, lines, output_dir, run_id, prompt_id, details)
    job.deliver({"prompt_id": prompt_id, "run": run_id, "prompts": count, "images": images, "comfyui_url": client.url},
                f"ComfyUI finished: {len(images)} {'image' if len(images) == 1 else 'images'} saved in "
                f"output/{OUTPUT_SUBFOLDER}.{shape_note}")
