"""Goal tree consistency check routes (``/console/api/goals/tree/check``, ADR-0043).

Behind the same preview switch as the tree (404 when it is off). The server owns auth and CSRF.

``GET ?node=<id>`` answers the mismatches :mod:`goal_tree_check` finds for the whole tree (no
``node``) or one subtree, with the check thread already running for that scope, if any. No
model is involved: a person can look at the list without starting anything.

``POST {"node": <id> | null, "title": <thread title>}`` starts a check: a normal board thread
whose agent gets the findings and the instructions as a brief beside its title. While a check
for the same scope is still open (anything but done), the answer is that thread instead
(``"existing": true``), so a second tap never starts a second check.

Which thread checks which scope is kept in ``goal_checks`` in the work-item database, created
on first use, so a deployment gets it without any wiring.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any, Literal

from aiohttp import web

from claude_code_core import sqlite_pool

from . import goal_tree_check as gc
from .goal_inputs import Kept
from .goal_tasks import goal_tag
from .http_helpers import error_response as _error
from .thread_start import capture_fields, started_item_id
from .work_repo import WorkItemError
from .workspace import WorkspaceError

if TYPE_CHECKING:
    from .goal_tree_api import GoalTreeRoutes
    from .server import ConsoleServer

logger = logging.getLogger(__name__)

#: Scope key of the whole tree.
WHOLE = ""
#: Workspace binding reason of a check thread.
REASON = "goal-check"
#: Scope prefix of a refresh thread (ADR-0047) in the same table: its own scope per node.
REFRESH = "refresh:"
#: Longest thread title a client may send.
MAX_TITLE = 100
#: Most bytes of findings JSON handed to the agent (the prompt travels on a command line).
MAX_BRIEF_JSON = 30_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS goal_checks (
    scope TEXT NOT NULL,
    item_id TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (scope, item_id)
);
CREATE INDEX IF NOT EXISTS idx_goal_checks_scope ON goal_checks(scope, created_at);
"""


class GoalChecks:
    """Which work items (threads) were started to check which scope of the goal tree."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._ready = False

    async def _ensure(self, db: Any) -> None:
        if not self._ready:
            await db.executescript(_SCHEMA)
            self._ready = True

    async def link(self, scope: str, item_id: str) -> None:
        async with sqlite_pool.write(self._db_path) as db:
            await self._ensure(db)
            await db.execute(
                "INSERT OR REPLACE INTO goal_checks (scope, item_id, created_at) VALUES (?, ?, ?)",
                (scope, item_id, time.time()),
            )

    async def all(self) -> list[tuple[str, str]]:
        """``(scope, item id)`` of every check, newest first."""
        async with sqlite_pool.connect(self._db_path) as db:
            await self._ensure(db)
            rows = await db.execute_fetchall(
                "SELECT scope, item_id FROM goal_checks ORDER BY created_at DESC"
            )
        return [(row[0], row[1]) for row in rows]


def open_checks(
    links: list[tuple[str, str]], board: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """scope → the newest check thread of that scope that is not done yet (any open one
    keeps a second check from starting)."""
    by_id = {i["id"]: i for i in board}
    out: dict[str, dict[str, Any]] = {}
    for scope, item_id in links:  # newest first
        if scope in out:
            continue
        item = by_id.get(item_id)
        if item is not None and item.get("bucket") != "done" and not item.get("archived"):
            out[scope] = {
                "id": item["id"],
                "title": item.get("title") or item["id"],
                "status": item.get("status"),
                "thread_id": item.get("thread_id"),
            }
    return out


def fit(report: dict[str, Any], limit: int = MAX_BRIEF_JSON) -> str:
    """The report as JSON for the agent, findings dropped from the end until it fits."""
    data = {k: report[k] for k in ("node", "title", "counts", "total", "findings", "truncated")}
    return fit_rows(data, "findings", limit)


def fit_rows(data: dict[str, Any], key: str, limit: int) -> str:
    """Trim the tail in quarters, preserving the report's metadata and input lists."""
    while True:
        text = json.dumps(data, ensure_ascii=False, indent=1)
        rows = data[key]
        if len(text.encode()) <= limit or not rows:
            return text
        data = {**data, key: rows[: len(rows) * 3 // 4], "truncated": True}


def goal_fields(report: dict[str, Any], title: str, note: str, reason: str) -> dict[str, Any]:
    """Folder threads are pinned to it. A thread for a pillar (which carries the goal tag)
    or the whole tree is pinned to no folder: it writes the records of many projects, and
    the last one it touched must not become its own."""
    path = report.get("path") or None
    fields = capture_fields(title, note, path, reason)
    if path is None:
        fields |= {"workspace_source": "pinned", "workspace_reason": reason}
    if path is None and report.get("pillar"):
        fields["tags"] = goal_tag(report["pillar"])
    return fields


class GoalTreeCheckRoutes:
    def __init__(self, server: ConsoleServer, tree: GoalTreeRoutes) -> None:
        self.server = server
        self.tree = tree
        self._checks: GoalChecks | None = None
        self.cycle_lock = asyncio.Lock()
        self._locks: dict[str, asyncio.Lock] = {}
        self._found: Kept[dict[str, Any]] = Kept()

    @property
    def checks(self) -> GoalChecks:
        if self._checks is None:
            self._checks = GoalChecks(self.server.work_repo._db_path)
        return self._checks

    async def release_bindings(self) -> int:
        """Free the checks and refreshes of a pillar or the whole tree from a project they
        were filed under by what they wrote. A folder a person chose for them stays."""
        released = 0
        lineage: dict[int, int] | None = None
        for scope, item_id in await self.checks.all():
            if scope.removeprefix(REFRESH).startswith("f:"):
                continue
            item = await self.server.work_repo.get(item_id)
            if item is None or item.workspace_path is None or item.workspace_source == "pinned":
                continue
            if lineage is None:
                lineage = await self.server._lineage()
            await self.server.work_repo.unbind_workspace(item_id, inherited_by=lineage, pinned=True)
            released += 1
        if released:
            logger.info("console: %d goal reviews released from a project", released)
        return released

    async def open_threads(self, board: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """scope → the open check or refresh thread; empty when the table cannot be read."""
        try:
            links = await self.checks.all()
        except Exception:
            logger.exception("console: goal checks unreadable")
            return {}
        return open_checks(links, board)

    async def running(self, board: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """scope → the open check thread (refreshes left out)."""
        found = await self.open_threads(board)
        return {k: v for k, v in found.items() if not k.startswith(REFRESH)}

    async def refreshing(self, board: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """scope → the open refresh thread, keyed like :meth:`running`."""
        found = await self.open_threads(board)
        return {k[len(REFRESH) :]: v for k, v in found.items() if k.startswith(REFRESH)}

    def _report(
        self,
        items: list[dict[str, Any]],
        node: str | None,
        exclude: set[str],
        *,
        cycle: bool = False,
        human_at: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        # *human_at* changes no finding: with it, the tree the screen just drew is used again.
        tree, entries, meta, bound = self.tree.compose_for_check(items, human_at)
        report = dict(
            self._found.get(
                (tree, entries, meta, bound, node, exclude),
                lambda: gc.find(tree, entries, meta, bound, node=node, exclude=exclude),
            )
        )
        if node is not None:
            current = tree["nodes"][node]
            if cycle:
                from .goal_cycle import eligible, revision

                if eligible(tree, node):
                    report["revision"] = revision(tree, node)
                    report["goal"] = {
                        k: current.get(k) for k in ("title", "done_when", "metrics", "due", "focus")
                    }
                    report["goal"]["folders"] = report["folders"]
                    report["goal"]["note"] = (tree.get("note") or {}).get("path")
            report["kind"] = current["kind"]
            report["path"] = current.get("path")
            report["pillar"] = current.get("pillar")
        return report

    async def excluded_items(self) -> set[str]:
        """Exclude previous checks and refreshes from their own reports."""
        try:
            return {item_id for _, item_id in await self.checks.all()}
        except Exception:
            return set()

    async def review(self) -> Literal["success", "pending"]:
        """Inspect existing records without submitting a prompt or editing a goal."""
        repo = self.server._settings_repo()
        raw = await repo.get("pull.goals-preview.local") if repo is not None else None
        goals = json.loads(raw or "{}")
        linked = {"target:" + key for key, row in goals.items() if row.get("complete")}
        tree_enabled = self.server.workspace.root is not None and await self.tree.active()
        if not linked and not tree_enabled:
            return "success"
        board = await self.server._board_items()
        if any(
            linked.intersection(item.get("tags") or ()) and item.get("status") != "done"
            for item in board
        ):
            return "pending"
        if tree_enabled:
            exclude = await self.excluded_items()
            report = await asyncio.to_thread(self._report, board, None, exclude)
            if report["total"]:
                return "pending"
        return "success"

    async def whole(self, board: list[dict[str, Any]]) -> dict[str, Any] | None:
        """The mismatches of the whole tree for the board items; None when it is unreadable."""
        exclude = await self.excluded_items()
        human_at = await self.tree._human_at()
        try:
            return await asyncio.to_thread(self._report, board, None, exclude, human_at=human_at)
        except (WorkspaceError, OSError, UnicodeError):
            logger.exception("console: goal tree check unreadable")
            return None

    async def _gather(self, node: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
        board = await self.server._board_items()
        running = await self.running(board)
        exclude = await self.excluded_items()
        human_at = await self.tree._human_at()
        report = await asyncio.to_thread(self._report, board, node, exclude, human_at=human_at)
        return report, running

    @staticmethod
    def _node(value: Any) -> str | None:
        if value in (None, ""):
            return None
        if not isinstance(value, str) or len(value) > 1100:
            raise gc.CheckError("Unknown node")
        return value

    async def read(self, request: web.Request) -> web.Response:
        if not await self.tree.active():
            raise web.HTTPNotFound()
        if self.server.workspace.root is None:
            return web.json_response({"available": False, "reason": "workspace"})
        try:
            node = self._node(request.rel_url.query.get("node"))
            report, running = await self._gather(node)
        except gc.CheckError as exc:
            return _error(str(exc), 404)
        except (WorkspaceError, OSError, UnicodeError):
            logger.exception("console: goal tree check unreadable")
            return _error("Could not read the goal tree", 500)
        return web.json_response(
            {"available": True, **report, "running": running.get(node or WHOLE)}
        )

    async def start(self, request: web.Request) -> web.Response:
        return await self.start_scoped(request, "check", self._locks, self._start_locked)

    async def start_scoped(
        self,
        request: web.Request,
        action: str,
        locks: dict[str, asyncio.Lock],
        start_locked: Callable[[str, str | None, dict[str, Any], str], Awaitable[web.Response]],
    ) -> web.Response:
        """Checks and refreshes share the cycle guard, but each owns its scope locks."""
        if not await self.tree.active():
            raise web.HTTPNotFound()
        from .server import IDENTITY  # the server imports this module

        body, err = await self.server._json(request)
        if err is not None:
            return err
        if self.server.workspace.root is None:
            return _error("Ebi Workspace is not configured", 400)
        try:
            node = self._node(body.get("node"))
        except gc.CheckError as exc:
            return _error(str(exc), 404)
        scope = node or WHOLE
        if self.cycle_lock.locked():
            raise web.HTTPConflict()
        lock = locks.setdefault(scope, asyncio.Lock())
        if lock.locked():
            return _error(f"this {action} is already being started", 409)
        async with lock:
            try:
                return await start_locked(scope, node, body, request[IDENTITY])
            finally:
                locks.pop(scope, None)

    async def _start_locked(
        self, scope: str, node: str | None, body: dict[str, Any], who: str
    ) -> web.Response:
        try:
            report, running = await self._gather(node)
        except gc.CheckError as exc:
            return _error(str(exc), 404)
        except (WorkspaceError, OSError, UnicodeError):
            logger.exception("console: goal tree check unreadable")
            return _error("Could not read the goal tree", 500)
        if scope in running:
            return web.json_response({"item": running[scope], "existing": True})
        title = " ".join(str(body.get("title") or "").split())[:MAX_TITLE]
        if not title:
            title = f"🔍 Goal tree check: {report['title'] or 'whole tree'}"[:MAX_TITLE]
        brief = gc.brief(report, str(self.server.vault.root), fit(report))
        return await self.launch(scope, report, title, who, brief)

    async def launch(
        self,
        scope: str,
        report: dict[str, Any],
        title: str,
        who: str,
        brief: str,
        *,
        automatic: bool = False,
    ) -> web.Response:
        note = (
            "Automatic follow-up. Follow the bounded goal cycle brief."
            if automatic
            else _note(report)
        )
        fields = goal_fields(report, title, note, REASON)
        try:
            item = await self.server.work_repo.create_capture(fields)
        except WorkItemError as exc:
            return _error(str(exc), 400)
        response = await self.server._start_guarded(
            item.id, {}, who, note=brief, automatic=automatic
        )
        started = started_item_id(response, logger, "goal check")
        if started:
            await self.checks.link(scope, started)
        return response


def _note(report: dict[str, Any]) -> str:
    """The first message's own words: what is checked and how much the rules found."""
    where = report["title"] or "the whole goal tree"
    found = ", ".join(f"{k} {n}" for k, n in report["counts"].items() if n) or "none"
    return f"Check where the notes and the threads disagree in {where}. Rule findings: {found}."


__all__ = ["REFRESH", "GoalChecks", "GoalTreeCheckRoutes", "fit", "open_checks"]
