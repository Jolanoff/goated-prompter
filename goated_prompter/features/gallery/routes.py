"""Gallery routes: the list of this app's ComfyUI images, each image file, and rejecting, restoring or deleting an
image."""

import asyncio

from aiohttp import web

from ...api.common import STATE, json_object
from .service import delete, gallery, gallery_image, reject, restore, set_reasons


async def list_endpoint(request):
    return web.json_response(await asyncio.to_thread(gallery, request.app[STATE].renders_path))


async def image_endpoint(request):
    path = await asyncio.to_thread(gallery_image, request.app[STATE].renders_path, request.match_info["run"],
                                   int(request.match_info["index"]))
    if path is None:
        raise web.HTTPNotFound(reason="This image is no longer in ComfyUI's output/goated-prompter folder.")
    return web.FileResponse(path)


async def _reasons(request):
    payload = await json_object(request)
    if set(payload) - {"reasons"}:
        raise ValueError("Expected only the reasons.")
    return payload.get("reasons", [])


async def change_endpoint(request):
    """reject (optional reasons), restore, delete (for good), or reasons (a rejected image's new reasons); answers with
    the Gallery."""
    state, action = request.app[STATE], request.match_info["action"]
    run_id, index = request.match_info["run"], int(request.match_info["index"])
    if action in ("restore", "delete"):
        await asyncio.to_thread(restore if action == "restore" else delete, state.renders_path, run_id, index)
    else:
        change = reject if action == "reject" else set_reasons
        await asyncio.to_thread(change, state.renders_path, run_id, index, await _reasons(request))
    return web.json_response(await asyncio.to_thread(gallery, state.renders_path))


def register(app):
    app.add_routes([web.get("/api/gallery", list_endpoint),
                    web.get(r"/api/gallery/images/{run}/{index:\d{1,6}}", image_endpoint),
                    web.post(r"/api/gallery/images/{run}/{index:\d{1,6}}/{action:reject|restore|delete|reasons}",
                             change_endpoint)])
