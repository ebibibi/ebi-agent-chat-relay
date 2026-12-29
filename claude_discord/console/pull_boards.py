"""Operator-installed board providers. Only checked data crosses the browser boundary."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import re
import secrets
import time
from collections.abc import Hashable
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from aiohttp import web

from ..database.board_actions import ConflictError, effects_for, values_for
from ..database.board_schema import BoardError, CheckedBoard, check_board, declaration
from ..database.pages_repo import PageRepository
from .board_preview import BOARDS
from .board_slots import BoardSlots
from .goal_inputs import Kept
from .http_helpers import error_response as _error
from .unchanged import signature, signed_response
from .vault import VaultConflictError

log = logging.getLogger(__name__)


class Context:
    def __init__(self, runtime: Runtime, slug: str, actor: str, language: str):
        self.runtime = runtime
        self.slug = slug
        self.actor = actor
        self.language = language
        self.server = runtime.server
        self.scope = ""
        self.data: dict[str, Any] = {}

    def tr(self, ja: str, en: str) -> str:
        return ja if self.language == "ja" else en

    async def items(self):
        return await self.server._board_items()

    async def workspace(self):
        return await asyncio.to_thread(self.server.workspace.snapshot)

    async def entries(self) -> dict[str, dict[str, Any]]:
        """The Workspace entries by path, as the goals screen just read them. They are shared
        with other requests: read them only."""
        inputs = self.runtime.routes.goals.inputs
        _, entries = await asyncio.to_thread(inputs.seen)
        return {e["path"]: e for e in entries if e.get("path")}

    async def open_tasks(self, goals: list[dict[str, Any]], today: date) -> list[dict[str, Any]]:
        """The open tasks of each of *goals*, those of its next milestone first. Read them only."""
        inputs = self.runtime.routes.goals.inputs
        return await asyncio.to_thread(inputs.open_tasks, goals, today)

    async def note(self, path: str):
        return await asyncio.to_thread(self.server.vault.note, path)

    async def save(self, path: str, text: str, revision: str):
        return await asyncio.to_thread(self.server.vault.save, path, text, revision)

    async def get(self, key: str):
        return await self.server._settings_repo().get(f"pull.{self.slug}.{key}")

    async def set(self, key: str, value: str):
        await self.server._settings_repo().set(f"pull.{self.slug}.{key}", value)

    async def start(self, **fields: Any):
        return await self.call(self.server.create_item, {**fields, "start": True})

    async def call(self, handler: Any, body: Any = None, *, method="POST", query=None, item=""):
        """Adapt typed, server-selected operations to the existing Console handlers."""
        from .server import IDENTITY

        class Operation(dict):
            method: str
            rel_url: SimpleNamespace
            match_info: dict[str, str]

            async def json(self):
                return dict(body or {})

        req = Operation()
        req[IDENTITY] = self.actor
        req.method = method
        req.rel_url = SimpleNamespace(query=query or {})
        req.match_info = {"item_id": item}
        response = await handler(req)
        result = json.loads(response.text)
        if response.status == 409:
            raise ConflictError
        if response.status >= 400:
            raise BoardError(result.get("error", "Operation failed"))
        return result

    def follow(self, label: str, handler: Any):
        """Short-lived one-shot action, pinned to this identity and page."""
        key = secrets.token_hex(20)
        cache = self.runtime.pending
        if len(cache) >= 256:
            cache.pop(next(iter(cache)))
        cache[key] = (time.monotonic() + 120, self.slug, self.actor, handler)
        return {"id": "follow", "label": label, "token": key}


class Runtime:
    def __init__(self, server: Any, tree: Any, workspace: Any, ask: Any):
        self.server = server
        self.routes = SimpleNamespace(
            tree=tree, workspace=workspace, ask=ask, goals=server.goal_routes
        )
        self.providers: dict[str, Any] = {}
        self.pending: dict[str, Any] = {}
        self.counts: dict[str, int] = {}
        #: The last board of each GET, checked and signed: most polls build the same one.
        self.checked: dict[Hashable, Kept[tuple[CheckedBoard, str]]] = {}
        self.shown: dict[str, Kept[dict[str, Any]]] = {}
        self.menu_slots: dict[str, dict[str, tuple[int, dict[str, Any]]]] = {}
        from .goals_board import Goals

        self.builtin = Goals.slug
        self.providers[self.builtin] = Goals(tree)
        directory = os.getenv("CCDB_BOARD_PROVIDERS_DIR")
        if directory and Path(directory).is_absolute() and Path(directory).is_dir():
            for file in sorted(Path(directory).glob("*.py")):
                if file.is_symlink() or file.name.startswith("_"):
                    continue
                try:
                    spec = importlib.util.spec_from_file_location("ccdb_board_" + file.stem, file)
                    if not spec or not spec.loader:
                        continue
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    p = module.setup()
                    if (
                        not re.fullmatch("[a-z0-9][a-z0-9-]{0,39}", p.slug)
                        or p.slug in self.providers
                        or not callable(p.board)
                        or not isinstance(p.title, str)
                    ):
                        raise ValueError
                    self.providers[p.slug] = p
                except Exception:
                    log.error("Board provider %r failed to load", file.name)

    async def optional_boards(self) -> bool:
        repo = getattr(self.server.api, "page_repo", None)
        return isinstance(repo, PageRepository) and await BOARDS.active(
            self.server._settings_repo()
        )

    async def available(self, slug: str) -> bool:
        return slug == self.builtin or await self.optional_boards()

    def goal_event(self, thread_id, kind):
        if thread_id is not None and self.server.goal_ask:
            self.providers[self.builtin].advice.signal(thread_id, kind)

    async def tick(self):
        try:
            await self.providers[self.builtin].review_tick(
                Context(self, self.builtin, "scheduler", "en")
            )
        except Exception:
            log.exception("Goal review tick failed")
        for slug, p in self.providers.items():
            try:
                if hasattr(p, "tick") and await BOARDS.active(self.server._settings_repo()):
                    await p.tick(Context(self, slug, "scheduler", "en"))
            except Exception:
                log.error("Board %s tick failed", slug)

    async def slots(self, slug: str, language: str = "en"):
        p = self.providers.get(slug)
        if p is None or not hasattr(p, "placements") or not await self.available(slug):
            return None
        try:
            return await p.placements(Context(self, slug, "", language))
        except Exception:
            log.error("Board %s placements failed", slug)
            return None

    def public(self, slug: str, language: str, slots: BoardSlots | None) -> dict[str, Any]:
        """What the menu shows of *slots*. The built-in board answers the same dicts while
        nothing moved, so they are turned into JSON's shape once."""
        if slots is None:
            return {}
        if slug != self.builtin:
            return slots.public()
        kept = self.shown.setdefault(language, Kept())
        return kept.get((slots.nodes, slots.placements), slots.public)

    async def menu(self, pages, language: str = "en", *, slots: bool = True):
        """The menu entries; without *slots* only what is known without reading a goal."""
        preview = len(self.providers) > 1 and await self.optional_boards()
        # An installed slug owns its namespace even if a push snapshot exists.
        pages = [p for p in pages if p["slug"] not in self.providers]
        for slug, p in self.providers.items():
            if slug != self.builtin and not preview:
                continue
            page = dict(
                slug=slug,
                title=getattr(p, "titles", {}).get(language, p.title),
                kind="board",
                open_count=self.counts.get(slug, 0),
                board_version=str(int(time.monotonic() // 10)),
                pull=True,
            )
            try:
                # Cache only public menu data. Placement writes always read a fresh token.
                version = int(time.monotonic() // 10)
                cache = self.menu_slots.setdefault(slug, {})
                if slots and (language not in cache or cache[language][0] != version):
                    found = await self.slots(slug, language)
                    cache[language] = (version, self.public(slug, language, found))
                if language in cache:
                    page.update(cache[language][1])
                page["open_count"] = self.counts.get(slug, 0)
            except Exception:
                log.error("Invalid slots for %s", slug)
            pages.append(page)
        return pages

    async def read(self, request):
        from .server import IDENTITY

        slug = request.match_info["slug"]
        if slug not in self.providers:
            return await self.server._page_routes.board(request)
        return await self.handle(request, request[IDENTITY])

    def check(self, slug: str, key: Hashable, raw: Any) -> tuple[CheckedBoard, str | None]:
        """*raw* as a checked board and its signature, kept while it is the same board."""
        if slug != self.builtin:
            # An installed provider may hand out one dict and change it in place.
            return check_board(raw), None

        def compute() -> tuple[CheckedBoard, str]:
            board = check_board(raw)
            return board, signature({"board": board.body})

        return self.checked.setdefault(key, Kept()).get(raw, compute)

    async def attention(self, request):
        """The goals that need the person now, for the Secretary home (ADR-0051). Its actions
        are the Goals board's own and run through that board's action route."""
        ctx = Context(self, self.builtin, "", "ja" if request.query.get("lang") == "ja" else "en")
        try:
            raw = await self.providers[self.builtin].attention(ctx)
            board, sig = self.check(self.builtin, ("attention", ctx.language), raw)
        except Exception:
            log.exception("Goal attention unreadable")
            return _error("Could not read the goals", 500)
        return signed_response({"board": board.body}, since=request.query.get("since"), sig=sig)

    async def handle(self, request, actor):
        slug = request.match_info["slug"]
        if not await self.available(slug):
            raise web.HTTPNotFound()
        provider = self.providers[slug]
        ctx = Context(self, slug, actor, "ja" if request.query.get("lang") == "ja" else "en")
        try:
            if request.method == "GET":
                board, sig = self.check(slug, ctx.language, await provider.board(ctx))
                self.counts[slug] = board.count
                return signed_response(
                    {"board": board.body}, since=request.query.get("since"), sig=sig
                )
            ctx.data["validating"] = True
            body = await request.json()
            if not isinstance(body, dict) or set(body) - {"id", "token", "values", "scope"}:
                raise BoardError("invalid action")
            log.info("Console board %s action %r by %r", slug, str(body.get("id"))[:100], actor)
            if body.get("id") == "follow":
                token = str(body.get("token"))
                entry = self.pending.get(token)
                if not entry or entry[1:3] != (slug, actor) or entry[0] < time.monotonic():
                    raise ConflictError
                self.pending.pop(token)
                result = await entry[3](ctx)
            else:
                ctx.scope = body.get("scope", "")
                if not isinstance(ctx.scope, str) or len(ctx.scope) > 200:
                    raise BoardError("invalid scope")
                if ctx.scope:
                    parent = check_board(await provider.board(ctx)).body
                    if not any(x["id"] == "detail/" + ctx.scope for x in parent.get("actions", [])):
                        raise ConflictError
                raw = (
                    await provider.detail(ctx, ctx.scope)
                    if ctx.scope
                    else await provider.board(ctx)
                )
                actions = check_board(raw).body.get("actions", [])
                a = next((a for a in actions if a["id"] == body.get("id")), None)
                if not a or a["token"] != body.get("token"):
                    raise ConflictError
                values = values_for(
                    a,
                    body.get("values", {}),
                    lambda files: self.server._reply_files(files)[1] is None,
                )
                if a["kind"] != "queue":
                    return web.json_response({"operation": a})
                if a["id"].startswith("detail/"):
                    scope = a["id"][7:]
                    panel = check_board(await provider.detail(ctx, scope)).body
                    return web.json_response({"panel": panel, "scope": scope})
                result = await provider.act(ctx, {**a, "values": values})
            self.menu_slots.pop(slug, None)
            return web.json_response({"effects": checked_effects(result)})
        except (ConflictError, VaultConflictError, web.HTTPConflict):
            return _error("stale action", 409)
        except (BoardError, json.JSONDecodeError) as exc:
            log.warning("Invalid board or action for %s", slug)
            if request.method == "POST":
                return _error(str(exc), 400)
        except Exception:
            log.error("Board %s failed", slug)
        if request.method == "POST":
            return _error("Provider failed", 500)
        return signed_response(
            {"board": {"schema": 1, "state": "error", "sections": []}}, since=None
        )


def checked_effects(result):
    refs = {}
    for effect in result:
        for name in ("undo", "action"):
            if name in effect:
                action = declaration(effect[name])
                key = str(len(refs))
                refs[key] = action
                effect[name] = key
    return effects_for({"effects": result}, refs)
