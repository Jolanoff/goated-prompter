"""Prompt version history, Refine and Variations admission, and variation packs."""

import asyncio
import uuid
from aiohttp import web

from ...options.lengths import PROMPT_LENGTH_NAMES
from ...options.targets import TARGET_MODEL_NAMES, canonical_target
from ...json_store import atomic_json, read_store
from ...workspace_store import WorkspaceConflict, locks, text
from ...api.common import STATE, active_job_conflict, engine_request, json_object
from .contract import validate_pack, validate_packs, validate_variation_request
from .variations import resolve_target


async def workspace_endpoint(request):
    state = request.app[STATE]
    store = state.workspace
    if request.method == "GET":
        return web.json_response(await asyncio.to_thread(store.snapshot))
    payload = await json_object(request)
    async with state.admission:
        if (conflict := active_job_conflict(state, "Wait for the active generation before changing the workspace.")) is not None:
            return conflict
        try:
            current = await asyncio.to_thread(store.check, payload.get("revision"))
            action = payload.get("action")
            if request.path == "/api/workspace":
                if action == "add":
                    target = canonical_target(payload.get("target", "Generic"))
                    if target not in TARGET_MODEL_NAMES:
                        raise ValueError("Invalid target model.")
                    parent = current["current_id"] if payload.get("edit") is True else None
                    original = next((item for item in current["versions"] if item["id"] == parent), None)
                    result = await asyncio.to_thread(store.add_version, text(payload.get("prompt"), "Prompt"), target,
                                                     "Manual edit" if parent else "Starting prompt", parent_id=parent,
                                                     detail_locks=original["locks"] if original else locks(payload.get("locks", ["identity"])),
                                                     revision=current["revision"])
                else:
                    result = await asyncio.to_thread(store.navigate, action, current["revision"], payload.get("id"))
                return web.json_response(result)
            operation = request.match_info["operation"]
            settings = payload.get("settings", {})
            if not isinstance(settings, dict):
                raise ValueError("settings must be an object.")
            # The target is always the current version's; only the length comes from the request settings.
            length = settings.get("prompt_length", "Medium")
            if length not in PROMPT_LENGTH_NAMES:
                raise ValueError("Invalid prompt length.")
            workflow = {"operation": "refine", "locks": locks(payload.get("locks", []))}
            saved_workflow = await asyncio.to_thread(state.workflow_settings.snapshot, operation)
            workflow["instructions"] = saved_workflow["instructions"]
            version = next((item for item in current["versions"] if item["id"] == current["current_id"]), None)
            if version is None:
                raise ValueError("Add a starting prompt before refining.")
            workflow.update(base=version["prompt"], parent_id=version["id"], changes=text(payload.get("changes"), "Requested changes", 10000))
            target = version["target"]
            if len(current["versions"]) >= 1000:
                raise ValueError("Version history is full. Back it up and clear history before refining again.")
            config = state.config()
            director_request = engine_request(state, config, settings,
                                              idea=workflow["base"], target_model=target, prompt_length=length)
            return web.json_response(state.start_job("refine", director_request, config, True,
                workflow), status=202)
        except WorkspaceConflict as exc:
            return web.json_response({"error": str(exc)}, status=409)


async def variations_endpoint(request):
    state = request.app[STATE]
    payload = await json_object(request)
    settings = payload.pop("settings", {})
    if not isinstance(settings, dict):
        raise ValueError("settings must be an object.")
    workflow = validate_variation_request(payload)
    async with state.admission:
        if (conflict := active_job_conflict(state, "Wait for the active generation before writing variations.")) is not None:
            return conflict
        saved = await asyncio.to_thread(state.workflow_settings.snapshot, "variations")
        workflow["behavior"] = saved["instructions"]
        target, _converts = resolve_target(workflow)
        config = state.config()
        director_request = engine_request(
            state, config, settings, idea=workflow["reference"], target_model=target,
            prompt_length=workflow["length"] if workflow["length"] in PROMPT_LENGTH_NAMES else "Medium")
        return web.json_response(state.start_job("variations", director_request, config, True, workflow), status=202)


async def packs_endpoint(request):
    state = request.app[STATE]
    incoming = None
    if request.method == "POST":
        incoming = validate_pack({"id": uuid.uuid4().hex, **await json_object(request)})
    async with state.storage_lock:
        current = await asyncio.to_thread(read_store, state.packs_path, {"packs": []}, validate_packs)
        packs = {pack["id"]: pack for pack in current["packs"]}
        if incoming is not None:
            packs[incoming["id"]] = incoming
        elif request.method == "DELETE":
            packs.pop(request.match_info["id"], None)
        snapshot = validate_packs({"packs": list(packs.values())})
        if snapshot != current:
            await asyncio.to_thread(atomic_json, state.packs_path, snapshot)
    return web.json_response(snapshot)


def register(app):
    app.add_routes([web.get("/api/workspace", workspace_endpoint), web.post("/api/workspace", workspace_endpoint),
                    web.post("/api/workspace/{operation:refine}", workspace_endpoint),
                    web.post("/api/workspace/variations", variations_endpoint),
                    web.get("/api/refine/packs", packs_endpoint), web.post("/api/refine/packs", packs_endpoint),
                    web.delete("/api/refine/packs/{id}", packs_endpoint)])
