"""``/api/switches``: how scripts register on/off settings and read what a person chose."""

from __future__ import annotations

from aiohttp import web

from ..database.switches_repo import SwitchError, SwitchNotFoundError, SwitchRepository
from .repository_handler import RepositoryHandler

_guarded = RepositoryHandler(
    "Switches are not available", invalid=SwitchError, missing=SwitchNotFoundError
)


def _slug(request: web.Request) -> str:
    return request.match_info["slug"]


@_guarded
async def handle_list_groups(request: web.Request, repo: SwitchRepository) -> web.Response:
    groups = await repo.list_groups()
    return web.json_response({"groups": [g.as_dict() for g in groups]})


@_guarded
async def handle_get_group(request: web.Request, repo: SwitchRepository) -> web.Response:
    return web.json_response((await repo.get_group(_slug(request))).as_dict())


@_guarded
async def handle_put_group(request: web.Request, repo: SwitchRepository) -> web.Response:
    group = await repo.put_group(_slug(request), await request.json())
    return web.json_response(group.as_dict())


@_guarded
async def handle_set_value(request: web.Request, repo: SwitchRepository) -> web.Response:
    switch = await repo.set_value(
        _slug(request), request.match_info["switch_id"], await request.json()
    )
    return web.json_response(switch.as_dict())


@_guarded
async def handle_delete_group(request: web.Request, repo: SwitchRepository) -> web.Response:
    await repo.delete_group(_slug(request))
    return web.json_response({"status": "deleted"})
