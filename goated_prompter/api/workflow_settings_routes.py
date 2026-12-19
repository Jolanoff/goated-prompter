"""Saved workflow drafts and Advanced instructions."""

import asyncio
from aiohttp import web

from ..workspace_store import WorkspaceConflict
from .common import STATE, active_job_conflict, json_object


async def workflow_settings_endpoint(request):
    state = request.app[STATE]
    operation = request.match_info["operation"]

    def response(record):
        return web.json_response(record)

    if request.method == "GET":
        return response(await asyncio.to_thread(state.workflow_settings.snapshot, operation))
    payload = await json_object(request)
    try:
        if request.method == "PUT":
            if set(payload) != {"revision", "draft"} or not isinstance(payload["draft"], dict):
                raise ValueError("Expected revision and workflow draft.")
            result = await asyncio.to_thread(state.workflow_settings.update, operation, payload["revision"], draft=payload["draft"])
        else:
            async with state.admission:
                if (conflict := active_job_conflict(state, "End generation before changing saved instructions.")) is not None:
                    return conflict
                action = payload.get("action")
                if action not in ("save", "reset") or (action == "save" and not isinstance(payload.get("instructions"), dict)):
                    raise ValueError("Choose save with instructions, or reset.")
                result = await asyncio.to_thread(state.workflow_settings.update, operation, payload.get("revision"),
                                                 instructions=payload.get("instructions"), reset=action == "reset")
        return response(result)
    except WorkspaceConflict as exc:
        return web.json_response({"error": str(exc)}, status=409)


def register(app):
    app.add_routes([web.get("/api/workspace/settings/{operation:refine|minimax|variations}", workflow_settings_endpoint),
                    web.put("/api/workspace/settings/{operation:refine|minimax|variations}", workflow_settings_endpoint),
                    web.post("/api/workspace/settings/{operation:refine|variations}/instructions", workflow_settings_endpoint)])
