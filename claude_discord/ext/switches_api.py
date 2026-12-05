"""``/api/switches``: how scripts register on/off settings and read what a person chose."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

from aiohttp import web

from ..database.switches_repo import SwitchError, SwitchNotFoundError, SwitchRepository


async def _guarded(
    repo: SwitchRepository | None,
    action: Callable[[SwitchRepository], Awaitable[web.Response]],
) -> web.Response:
    if repo is None:
        return web.json_response({"error": "Switches are not available"}, status=503)
    try:
        return await action(repo)
    except json.JSONDecodeError:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    except SwitchError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    except SwitchNotFoundError as exc:
        return web.json_response({"error": str(exc)}, status=404)


def _slug(request: web.Request) -> str:
    return request.match_info["slug"]


async def handle_list_groups(request: web.Request, repo: SwitchRepository | None) -> web.Response:
    async def action(switches: SwitchRepository) -> web.Response:
        groups = await switches.list_groups()
        return web.json_response({"groups": [g.as_dict() for g in groups]})

    return await _guarded(repo, action)


async def handle_get_group(request: web.Request, repo: SwitchRepository | None) -> web.Response:
    async def action(switches: SwitchRepository) -> web.Response:
        return web.json_response((await switches.get_group(_slug(request))).as_dict())

    return await _guarded(repo, action)


async def handle_put_group(request: web.Request, repo: SwitchRepository | None) -> web.Response:
    async def action(switches: SwitchRepository) -> web.Response:
        group = await switches.put_group(_slug(request), await request.json())
        return web.json_response(group.as_dict())

    return await _guarded(repo, action)


async def handle_set_value(request: web.Request, repo: SwitchRepository | None) -> web.Response:
    async def action(switches: SwitchRepository) -> web.Response:
        switch = await switches.set_value(
            _slug(request), request.match_info["switch_id"], await request.json()
        )
        return web.json_response(switch.as_dict())

    return await _guarded(repo, action)


async def handle_delete_group(request: web.Request, repo: SwitchRepository | None) -> web.Response:
    async def action(switches: SwitchRepository) -> web.Response:
        await switches.delete_group(_slug(request))
        return web.json_response({"status": "deleted"})

    return await _guarded(repo, action)
