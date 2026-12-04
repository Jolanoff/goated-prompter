"""Sending finished prompts to the owner's ComfyUI; any tab can call it with its prompts."""

from aiohttp import web

from ..backends.comfyui import comfyui_aspect, prompt_details, prompt_lines, runnable_comfyui_settings
from .common import STATE, active_job_conflict, json_object


async def run(request):
    state = request.app[STATE]
    payload = await json_object(request)
    if "prompts" not in payload or set(payload) - {"prompts", "aspect", "details"}:
        raise ValueError("Expected the prompts to send to ComfyUI and, optionally, their aspect ratio or exact size and "
                         "details.")
    prompt_lines(payload["prompts"])
    aspect = comfyui_aspect(payload.get("aspect"))
    details = prompt_details(payload.get("details"), payload["prompts"])
    async with state.admission:
        # The handoff unloads the prompt engine, so it waits for any generation to end.
        if (conflict := active_job_conflict(state, "Wait for the active job before sending prompts to ComfyUI.")) is not None:
            return conflict
        settings = runnable_comfyui_settings(state.saved_settings.get("comfyui"))
        # No engine request: this job uses ComfyUI, not the prompt engine.
        return web.json_response(state.start_job("comfyui", None, {}, True,
                                                 {"operation": "comfyui", "prompts": payload["prompts"],
                                                  "settings": settings, "aspect": aspect, "details": details}),
                         status=202)


def register(app):
    app.add_routes([web.post("/api/comfyui/run", run)])
