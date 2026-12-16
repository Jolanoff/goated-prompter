"""Vocabulary routes: the catalog (Core categories and every pack, read fresh from disk on each request), pack
import into data/vocabulary/<category folder>/, and the pack editor's read and save of the user's own packs."""

import asyncio

from aiohttp import web

from .catalog import import_pack, load_catalog, pack_file, save_pack


async def catalog_endpoint(request):
    try:
        catalog = await asyncio.to_thread(load_catalog)
    except (OSError, ValueError) as error:  # only Core itself can fail the whole catalog
        return web.json_response({"ok": False, "error": f"Vocabulary Core could not be read: {error}"}, status=500)
    return web.json_response({"ok": True, **catalog})


async def import_endpoint(request):
    """Body {"filename", "content"}: one pack file's name and text. Saves it in its category's data folder."""
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict) or not isinstance(body.get("content"), str):
        return web.json_response({"ok": False, "error": 'Send {"filename", "content"} with the pack file\'s text.'},
                                 status=400)
    try:
        pack = await asyncio.to_thread(import_pack, body.get("filename") or "", body["content"])
    except (OSError, ValueError) as error:
        return web.json_response({"ok": False, "error": f"Could not import {body.get('filename') or 'the pack'}: {error}"},
                                 status=400)
    return web.json_response({"ok": True, "pack": pack})


async def pack_endpoint(request):
    """?id=<pack id>: one of the user's own packs as its file holds it, for the pack editor."""
    try:
        pack = await asyncio.to_thread(pack_file, request.query.get("id", ""))
    except (OSError, ValueError) as error:
        return web.json_response({"ok": False, "error": f"Could not open the pack: {error}"}, status=400)
    return web.json_response({"ok": True, "pack": pack})


async def save_endpoint(request):
    """Body {"id", "pack"}: one of the user's own packs as edited, checked like an import and saved in place."""
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict) or not isinstance(body.get("id"), str) or not isinstance(body.get("pack"), dict):
        return web.json_response({"ok": False, "error": 'Send {"id", "pack"} with the edited pack.'}, status=400)
    try:
        pack = await asyncio.to_thread(save_pack, body["id"], body["pack"])
    except (OSError, ValueError) as error:
        return web.json_response({"ok": False, "error": f"Could not save the pack: {error}"}, status=400)
    return web.json_response({"ok": True, "pack": pack})


def register(app):
    app.add_routes([web.get("/api/vocabulary/catalog", catalog_endpoint),
                    web.post("/api/vocabulary/import", import_endpoint),
                    web.get("/api/vocabulary/pack", pack_endpoint),
                    web.post("/api/vocabulary/save", save_endpoint)])
