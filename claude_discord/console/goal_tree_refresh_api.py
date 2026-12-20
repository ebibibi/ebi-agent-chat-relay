"""Goal tree refresh route (``POST /console/api/goals/tree/refresh``, ADR-0047).

Behind the same preview switch as the tree (404 when it is off). The server owns auth and CSRF.

``POST {"node": <id> | null, "title": <thread title>}`` starts a refresh: a normal board
thread whose agent reads the notes, threads and repositories of that scope and brings its
notes up to date (:mod:`goal_tree_refresh` words the brief). A scope with several folders
starts as a manager: parent mode is switched on for its thread before the first turn.
While a refresh of the same scope is still open, the answer is that thread instead
(``"existing": true``). Which thread refreshes which scope is kept in the consistency
check's ``goal_checks`` table under a ``refresh:`` scope, so a refresh and a check of the
same branch never block each other.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING, Any

from aiohttp import web

from ..parent_mode import ParentModeSettings
from . import goal_tree_check as gc
from . import goal_tree_refresh as gr
from .goal_tasks import goal_tag
from .goal_tree_check_api import REFRESH, WHOLE
from .work_repo import WorkItemError
from .workspace import WorkspaceError

if TYPE_CHECKING:
    from .goal_tree_api import GoalTreeRoutes
    from .goal_tree_check_api import GoalTreeCheckRoutes
    from .server import ConsoleServer

logger = logging.getLogger(__name__)

#: Workspace binding reason of a refresh thread.
REASON = "goal-refresh"
#: Longest thread title a client may send.
MAX_TITLE = 100
#: Most bytes of scope JSON handed to the agent (the prompt travels on a command line).
MAX_BRIEF_JSON = 30_000


def fit(report: dict[str, Any], limit: int = MAX_BRIEF_JSON) -> str:
    """Prefer complete folder coverage over a partial list of detailed records."""
    data = {k: report[k] for k in ("node", "title", "kind", "pillars", "folders", "truncated")}
    if report.get("paths") and (
        data["truncated"] or len(json.dumps(data, ensure_ascii=False, indent=1).encode()) > limit
    ):
        compact = dict(data, folders=[], paths=report["paths"], truncated=True)
        text = json.dumps(compact, ensure_ascii=False)
        if len(text.encode()) <= limit:
            return text
    while True:
        text = json.dumps(data, ensure_ascii=False, indent=1)
        if len(text.encode()) <= limit or not data["folders"]:
            return text
        keep = max(len(data["folders"]) * 3 // 4, 0)
        data = {**data, "folders": data["folders"][:keep], "truncated": True}


class GoalTreeRefreshRoutes:
    def __init__(
        self, server: ConsoleServer, tree: GoalTreeRoutes, check: GoalTreeCheckRoutes
    ) -> None:
        self.server = server
        self.tree = tree
        self.check = check
        self._locks: dict[str, asyncio.Lock] = {}

    def _report(
        self, items: list[dict[str, Any]], node: str | None, exclude: set[str]
    ) -> tuple[dict[str, Any], str | None]:
        tree, _entries, meta, bound = self.tree.compose_for_check(items)
        report = gr.scope(tree, meta, bound, node=node, exclude=exclude)
        note = tree.get("note") or {}
        return report, note.get("path")

    async def start(self, request: web.Request) -> web.Response:
        if not await self.tree.active():
            raise web.HTTPNotFound()
        from .server import IDENTITY  # the server imports this module

        body, err = await self.server._json(request)
        if err is not None:
            return err
        if self.server.workspace.root is None:
            return web.json_response({"error": "Ebi Workspace is not configured"}, status=400)
        try:
            node = self.check._node(body.get("node"))
        except gc.CheckError as exc:
            return web.json_response({"error": str(exc)}, status=404)
        scope = node or WHOLE
        if self.check.cycle_lock.locked():
            raise web.HTTPConflict()
        lock = self._locks.setdefault(scope, asyncio.Lock())
        if lock.locked():
            return web.json_response({"error": "this refresh is already being started"}, status=409)
        async with lock:
            try:
                return await self._start_locked(scope, node, body, request[IDENTITY])
            finally:
                self._locks.pop(scope, None)

    async def _start_locked(
        self, scope: str, node: str | None, body: dict[str, Any], who: str
    ) -> web.Response:
        board = await self.server._board_items()
        running = await self.check.refreshing(board)
        if scope in running:
            return web.json_response({"item": running[scope], "existing": True})
        try:
            exclude = {item_id for _, item_id in await self.check.checks.all()}
        except Exception:
            exclude = set()
        try:
            report, goals_note = await asyncio.to_thread(self._report, board, node, exclude)
        except gc.CheckError as exc:
            return web.json_response({"error": str(exc)}, status=404)
        except (WorkspaceError, OSError, UnicodeError):
            logger.exception("console: goal tree unreadable for a refresh")
            return web.json_response({"error": "Could not read the goal tree"}, status=500)
        title = " ".join(str(body.get("title") or "").split())[:MAX_TITLE]
        if not title:
            title = f"🔄 Bring up to date: {report['title'] or 'whole goal tree'}"[:MAX_TITLE]
        fields: dict[str, Any] = {"title": title, "note": _note(report)}
        if report.get("path"):
            # The refresh belongs where it writes: the person chose that folder.
            fields |= {
                "workspace_path": report["path"],
                "workspace_source": "pinned",
                "workspace_reason": REASON,
            }
        elif report.get("pillar"):
            fields["tags"] = goal_tag(report["pillar"])
        try:
            item = await self.server.work_repo.create_capture(fields)
        except WorkItemError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        brief = gr.brief(report, str(self.server.vault.root), goals_note, fit(report))
        prepare = self._as_manager if gr.managed(report) else None
        response = await self.server._start_guarded(item.id, {}, who, note=brief, prepare=prepare)
        if response.status == 201:
            started = _payload(response).get("item") or {}
            if started.get("id"):
                await self.check.checks.link(REFRESH + scope, started["id"])
        return response

    async def _as_manager(self, thread_key: int) -> None:
        """Switch parent mode on for a managed refresh before its first turn, so its system
        prompt carries the manager section and its spawns report back (ADR-0047 amendment).
        Without a settings store the brief alone tells it to delegate."""
        owner = self.server._backend_settings()
        if owner is None:
            logger.info(
                "console: no settings store, goal refresh %s runs without parent mode", thread_key
            )
            return
        await ParentModeSettings(owner.repo).set_thread(thread_key, True)


def _note(report: dict[str, Any]) -> str:
    """The first message's own words: what is brought up to date."""
    where = report["title"] or "the whole goal tree"
    how = (
        "one child thread per project, then a review against the goal"
        if gr.managed(report)
        else "and check it fits the goal"
    )
    return (
        f"Bring the notes of {where} up to date from their logs, threads and repositories "
        f"({report['folder_count']} folder(s)): {how}."
    )


def _payload(response: web.Response) -> dict[str, Any]:
    try:
        data = json.loads(response.text or "{}")
    except ValueError:
        logger.warning("console: a started goal refresh answered without JSON")
        return {}
    return data if isinstance(data, dict) else {}


__all__ = ["GoalTreeRefreshRoutes", "fit"]
