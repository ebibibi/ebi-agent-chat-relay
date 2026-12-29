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
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from aiohttp import web

from ..parent_mode import ParentModeSettings
from . import goal_tree_check as gc
from . import goal_tree_refresh as gr
from .goal_tree_check_api import MAX_BRIEF_JSON, MAX_TITLE, REFRESH, goal_fields
from .http_helpers import error_response as _error
from .thread_start import started_item_id
from .work_repo import WorkItemError
from .workspace import WorkspaceError

if TYPE_CHECKING:
    from .goal_tree_api import GoalTreeRoutes
    from .goal_tree_check_api import GoalTreeCheckRoutes
    from .server import ConsoleServer

logger = logging.getLogger(__name__)

#: Workspace binding reason of a refresh thread.
REASON = "goal-refresh"


def _levels(folders: list[dict[str, Any]]) -> Iterator[tuple[str, list[Any]]]:
    """The folder list with less and less detail; every folder is named at every level."""
    yield "full", folders
    short = ("thread_id", "status", "last_activity_at")
    yield (
        "threads",
        [{**f, "threads": [{k: t[k] for k in short} for t in f["threads"]]} for f in folders],
    )
    yield "folders", [{k: v for k, v in f.items() if k != "threads"} for f in folders]
    yield "paths", [f["path"] for f in folders]


def fit(report: dict[str, Any], limit: int = MAX_BRIEF_JSON) -> str:
    """The scope as JSON within *limit* bytes: detail goes first, a folder's name last.

    When even the paths do not fit, the end of the list is cut and ``missing`` counts it.
    """
    head = {k: report[k] for k in ("node", "title", "kind", "pillars")}
    text = ""
    for detail, folders in _levels(report["folders"]):
        indent = 1 if detail in ("full", "threads") else None
        data = {**head, "detail": detail, "folders": folders}
        text = json.dumps(data, ensure_ascii=False, indent=indent)
        if len(text.encode()) <= limit:
            return text
    paths = [f["path"] for f in report["folders"]]
    keep = len(paths)
    while keep and len(text.encode()) > limit:
        keep = keep * 9 // 10
        data = {**head, "detail": "paths", "missing": len(paths) - keep, "folders": paths[:keep]}
        text = json.dumps(data, ensure_ascii=False)
    return text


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
        return await self.check.start_scoped(request, "refresh", self._locks, self._start_locked)

    async def _start_locked(
        self, scope: str, node: str | None, body: dict[str, Any], who: str
    ) -> web.Response:
        board = await self.server._board_items()
        running = await self.check.refreshing(board)
        if scope in running:
            return web.json_response({"item": running[scope], "existing": True})
        exclude = await self.check.excluded_items()
        try:
            report, goals_note = await asyncio.to_thread(self._report, board, node, exclude)
        except gc.CheckError as exc:
            return _error(str(exc), 404)
        except (WorkspaceError, OSError, UnicodeError):
            logger.exception("console: goal tree unreadable for a refresh")
            return _error("Could not read the goal tree", 500)
        title = " ".join(str(body.get("title") or "").split())[:MAX_TITLE]
        if not title:
            title = f"🔄 Bring up to date: {report['title'] or 'whole goal tree'}"[:MAX_TITLE]
        fields = goal_fields(report, title, _note(report), REASON)
        try:
            item = await self.server.work_repo.create_capture(fields)
        except WorkItemError as exc:
            return _error(str(exc), 400)
        brief = gr.brief(report, str(self.server.vault.root), goals_note, fit(report))
        prepare = self._as_manager if gr.managed(report) else None
        response = await self.server._start_guarded(item.id, {}, who, note=brief, prepare=prepare)
        started = started_item_id(response, logger, "goal refresh")
        if started:
            await self.check.checks.link(REFRESH + scope, started)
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


__all__ = ["GoalTreeRefreshRoutes", "fit"]
