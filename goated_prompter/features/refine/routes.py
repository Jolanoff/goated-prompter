"""Variations admission, variation packs and saved profiles."""

import asyncio
from dataclasses import replace
import uuid
from aiohttp import web

from ...options.lengths import PROMPT_LENGTH_NAMES
from ...json_store import atomic_json, read_store
from ...api.common import STATE, active_job_conflict, engine_request, json_object
from ...uploaded_images import decode_image
from .contract import validate_pack, validate_packs, validate_profile, validate_profiles, validate_variation_request
from .variations import resolve_target


async def variations_endpoint(request):
    state = request.app[STATE]
    payload = await json_object(request)
    settings = payload.pop("settings", {})
    image = payload.pop("image", None)
    if not isinstance(settings, dict):
        raise ValueError("settings must be an object.")
    workflow = validate_variation_request(payload, has_image=image is not None)
    config = state.config()
    vision = config.get("vision", {})
    dimension = vision.get("max_image_dimension", 1344) if isinstance(vision, dict) else 1344
    encoded = await asyncio.to_thread(decode_image, image, dimension)
    async with state.admission:
        if (conflict := active_job_conflict(state, "Wait for the active generation before writing variations.")) is not None:
            return conflict
        saved = await asyncio.to_thread(state.workflow_settings.snapshot, "variations")
        workflow["behavior"] = saved["instructions"]
        target, _converts = resolve_target(workflow)
        director_request = engine_request(
            state, config, settings, idea=workflow["reference"], target_model=target,
            prompt_length=workflow["length"] if workflow["length"] in PROMPT_LENGTH_NAMES else "Medium")
        director_request = replace(director_request, image=encoded)
        return web.json_response(state.start_job("variations", director_request, config, True, workflow), status=202)


async def _library(request, path, key, validate_record, validate_all):
    """A saved library of records (packs, profiles): GET lists it, POST adds or replaces one (a record without an id
    is new), DELETE removes one by id."""
    state = request.app[STATE]
    incoming = None
    if request.method == "POST":
        record = await json_object(request)
        incoming = validate_record({"id": uuid.uuid4().hex, **record} if "id" not in record else record)
    async with state.storage_lock:
        current = await asyncio.to_thread(read_store, path, {key: []}, validate_all)
        records = {item["id"]: item for item in current[key]}
        if incoming is not None:
            records[incoming["id"]] = incoming
        elif request.method == "DELETE":
            records.pop(request.match_info["id"], None)
        snapshot = validate_all({key: list(records.values())})
        if snapshot != current:
            await asyncio.to_thread(atomic_json, path, snapshot)
    return web.json_response(snapshot)


async def packs_endpoint(request):
    return await _library(request, request.app[STATE].packs_path, "packs", validate_pack, validate_packs)


async def profiles_endpoint(request):
    return await _library(request, request.app[STATE].profiles_path, "profiles", validate_profile, validate_profiles)


def register(app):
    app.add_routes([web.post("/api/workspace/variations", variations_endpoint),
                    web.get("/api/refine/packs", packs_endpoint), web.post("/api/refine/packs", packs_endpoint),
                    web.delete("/api/refine/packs/{id}", packs_endpoint),
                    web.get("/api/refine/profiles", profiles_endpoint),
                    web.post("/api/refine/profiles", profiles_endpoint),
                    web.delete("/api/refine/profiles/{id}", profiles_endpoint)])
