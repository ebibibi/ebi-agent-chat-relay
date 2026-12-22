"""Translate expected repository failures at the automation API boundary."""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import wraps

from aiohttp import web

from ..database.page_files import PageFileError

type Handler[T] = Callable[[web.Request, T], Awaitable[web.Response]]


@dataclass(frozen=True)
class RepositoryHandler:
    """Require the current repository before reading a request. Unexpected errors propagate."""

    unavailable: str
    invalid: type[Exception] | tuple[type[Exception], ...]
    missing: type[Exception]

    def __call__[T](self, handler: Handler[T]) -> Handler[T | None]:
        @wraps(handler)
        async def guarded(request: web.Request, repo: T | None) -> web.Response:
            if repo is None:
                return web.json_response({"error": self.unavailable}, status=503)
            try:
                return await handler(request, repo)
            except json.JSONDecodeError:
                return web.json_response({"error": "Invalid JSON"}, status=400)
            except self.invalid as exc:
                status = exc.status if isinstance(exc, PageFileError) else 400
                return web.json_response({"error": str(exc)}, status=status)
            except self.missing as exc:
                return web.json_response({"error": str(exc)}, status=404)

        return guarded
