"""``/console/api/tidy``: have the AI read many threads and close the ones that are over (#2515).

Every action acts with the signed-in person's authority, like the rest of the Console.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from aiohttp import web

from .http_helpers import error_response as _error
from .tidy import TidyBusyError, TidyError

if TYPE_CHECKING:
    from .server import ConsoleServer


class TidyRoutes:
    def __init__(self, server: ConsoleServer) -> None:
        self.server = server

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        router.add_get(f"{prefix}/tidy", self.read)
        router.add_post(f"{prefix}/tidy", self.start)
        router.add_delete(f"{prefix}/tidy", self.stop)

    async def _state(self, status: int = 200) -> web.Response:
        tidy = self.server.tidy
        return web.json_response(
            {"available": tidy.ask is not None, "run": await tidy.current()}, status=status
        )

    async def read(self, request: web.Request) -> web.Response:
        """Whether a model can read threads here, and the run in progress or the last one."""
        return await self._state()

    async def start(self, request: web.Request) -> web.Response:
        """Read the threads ``ids`` in the background. 409 while another run is going."""
        body, err = await self.server._json(request)
        if err:
            return err
        try:
            await self.server.tidy.start(
                body.get("ids"), lang="ja" if body.get("lang") == "ja" else "en"
            )
        except TidyBusyError as exc:
            return _error(str(exc), 409)
        except TidyError as exc:
            return _error(str(exc), 400)
        return await self._state(202)

    async def stop(self, request: web.Request) -> web.Response:
        """Read no further thread; what is already being closed finishes."""
        self.server.tidy.request_stop()
        return await self._state()
