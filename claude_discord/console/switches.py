"""``/console/api/switches``: the signed-in person's side of Console switches (ADR-0038).

Scripts register switch groups over ``/api/switches`` (see ``ext/switches_api.py``). Here a
person lists them and flips one. Who changed it is the Console sign-in, never a name the
browser sends, so the record tells a person's tap from an automated change.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from aiohttp import web

from ..database.switches_repo import SwitchError, SwitchNotFoundError, SwitchRepository

#: ``changed_by`` when the sign-in has no name (token mode).
CHANGED_BY_PERSON = "person"


class SwitchRoutes:
    """Reads the repository from the API server per call: setup attaches it after construction."""

    def __init__(self, api: Any, identity: Callable[[web.Request], str]) -> None:
        self.api = api
        self.identity = identity

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        router.add_get(f"{prefix}/switches", self.groups)
        router.add_patch(f"{prefix}/switches/{{slug}}/{{switch_id}}", self.change)

    async def _run(
        self, action: Callable[[SwitchRepository], Awaitable[dict[str, Any]]]
    ) -> web.Response:
        repo = getattr(self.api, "switch_repo", None)
        if not isinstance(repo, SwitchRepository):
            return web.json_response({"error": "switches are not available"}, status=404)
        try:
            return web.json_response(await action(repo))
        except json.JSONDecodeError:
            return web.json_response({"error": "invalid JSON"}, status=400)
        except SwitchError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        except SwitchNotFoundError as exc:
            return web.json_response({"error": str(exc)}, status=404)

    async def groups(self, request: web.Request) -> web.Response:
        async def action(repo: SwitchRepository) -> dict[str, Any]:
            return {"groups": [g.as_dict() for g in await repo.list_groups()]}

        return await self._run(action)

    async def change(self, request: web.Request) -> web.Response:
        async def action(repo: SwitchRepository) -> dict[str, Any]:
            body = await request.json()
            value = body.get("value") if isinstance(body, dict) else None
            who = self.identity(request) or CHANGED_BY_PERSON
            switch = await repo.set_value(
                request.match_info["slug"],
                request.match_info["switch_id"],
                {"value": value},
                changed_by=who,
            )
            return {"switch": switch.as_dict()}

        return await self._run(action)
