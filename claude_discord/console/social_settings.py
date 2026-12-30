"""Console routes for the social destinations a capture may be posted to (#2414).

``GET /api/defaults/social``
    ``{"networks": [{"name", "on", "language", "note"}] | null}``. ``null`` means nobody has
    saved any yet, so a browser holding older choices of its own may offer them.

``POST /api/defaults/social``
    The same body replaces the list. An empty list is a choice too.

The page owns the catalog of networks and languages (``static/social.js``) and ignores what it
does not know; this module only bounds what is stored. Saving authorizes nothing: every post
still needs its own checkbox and confirmation.

Authentication, the CSRF header and the change rate limit are applied by the Console
middleware before these handlers run.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from typing import Any

from aiohttp import web

from .http_helpers import error_response as _error
from .http_helpers import settings_body

__all__ = ["SETTING_KEY", "SocialSettingsRoutes", "parse_networks"]

logger = logging.getLogger(__name__)

SETTING_KEY = "console.social_destinations"
MAX_NETWORKS = 50
MAX_NAME = 40
MAX_NOTE = 200  # MAX_INSTRUCTION in static/social.js.
_LANGUAGE = re.compile(r"[a-z+]{0,20}")
_NO_STORE = "this deployment has no settings store"


def _network(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("each network must be an object")
    name, on, language, note = (raw.get(key) for key in ("name", "on", "language", "note"))
    if not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME:
        raise ValueError(f"name must be 1 to {MAX_NAME} characters")
    if not isinstance(on, bool):
        raise ValueError("on must be true or false")
    if not isinstance(language, str) or not _LANGUAGE.fullmatch(language):
        raise ValueError("language must be codes joined with +")
    if not isinstance(note, str) or len(note) > MAX_NOTE:
        raise ValueError(f"note must be at most {MAX_NOTE} characters")
    return {"name": name, "on": on, "language": language, "note": note}


def parse_networks(raw: Any) -> list[dict[str, Any]]:
    """The list with only its known fields, or ``ValueError`` saying what is wrong."""
    if not isinstance(raw, list) or len(raw) > MAX_NETWORKS:
        raise ValueError(f"networks must be a list of at most {MAX_NETWORKS}")
    networks = [_network(entry) for entry in raw]
    if len({network["name"] for network in networks}) != len(networks):
        raise ValueError("each network may appear once")
    return networks


def _stored(value: str | None) -> list[dict[str, Any]] | None:
    if value is None:
        return None
    try:
        return parse_networks(json.loads(value))
    except ValueError:
        logger.warning("console: the stored social destinations are unreadable; ignoring them")
        return None


class SocialSettingsRoutes:
    def __init__(
        self,
        settings_repo: Callable[[], Any],
        identity: Callable[[web.Request], str],
    ) -> None:
        self._settings_repo = settings_repo
        self._identity = identity

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        router.add_get(f"{prefix}/defaults/social", self.read)
        router.add_post(f"{prefix}/defaults/social", self.change)

    async def read(self, request: web.Request) -> web.Response:
        repo = self._settings_repo()
        if repo is None:
            return _error(_NO_STORE, 503)
        return web.json_response({"networks": _stored(await repo.get(SETTING_KEY))})

    async def change(self, request: web.Request) -> web.Response:
        repo = self._settings_repo()
        if repo is None:
            return _error(_NO_STORE, 503)
        body, err = await settings_body(request)
        if err is not None:
            return err
        try:
            networks = parse_networks(body.get("networks"))
        except ValueError as exc:
            return _error(str(exc), 400)
        await repo.set(SETTING_KEY, json.dumps(networks, ensure_ascii=False))
        logger.info("console: %r changed the social destinations", self._identity(request))
        return web.json_response({"networks": networks})
