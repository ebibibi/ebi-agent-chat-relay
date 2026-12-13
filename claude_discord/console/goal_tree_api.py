"""Authenticated goal tree routes (``/console/api/goals/tree``, ADR-0042 preview).

Both answer 404 unless the preview is on (``CCDB_CONSOLE_GOAL_TREE`` or the Console's
development preview setting, :mod:`goal_tree_preview`), so a deployment without it sees no new
surface. The server owns auth and CSRF.

``GET /console/api/preview/goal-tree`` answers ``{"enabled", "forced", "chosen", "store"}``;
``POST`` with ``{"enabled": bool}`` stores a person's choice (no restart needed).

``GET`` reads the Workspace folders, each folder's ``goal:`` key, the goals note's pillars and
the board, and answers the tree (``goal_tree.build``). ``POST`` sets one folder's key:
``{"path", "value": "top" | "none" | <pillar id> | null, "revision"}``. Only that line of the
folder's ``AGENTS.md`` / ``status.md`` changes, through the vault's revision-checked save
(409 when the file changed since it was read); the answer carries the value it replaced, which
the screen sends back to undo.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import web

from . import goal_tree as gt
from . import goal_tree_check as gc
from . import goal_tree_gtd as gtd
from . import goal_tree_preview as preview
from . import goals as gl
from .unchanged import signed_response
from .vault import VaultConflictError, VaultError
from .work_repo import WorkItemError
from .workspace import ENTRY_CACHE_SECONDS, WorkspaceError

if TYPE_CHECKING:
    from .server import ConsoleServer

logger = logging.getLogger(__name__)

#: Bytes read from a folder's file to find its key (frontmatter sits at the top).
MAX_FILE_BYTES = 2_000_000
#: Most bindings one rebind (or its undo) may touch.
MAX_REBIND = 5000


def _error(message: str, status: int, **extra: Any) -> web.Response:
    return web.json_response({"error": message, **extra}, status=status)


def _read_bytes(path: Path) -> bytes | None:
    """A file's bytes, or None when missing, unreadable, too large or a symlink."""
    try:
        if path.is_symlink() or not path.is_file():
            return None
        with path.open("rb") as source:
            data = source.read(MAX_FILE_BYTES + 1)
    except OSError:
        return None
    return data if len(data) <= MAX_FILE_BYTES else None


def _read_tail(path: Path, limit: int) -> bytes | None:
    """The first and last *limit* bytes of a file (all of it when shorter), or None when
    missing, unreadable or a symlink."""
    try:
        if path.is_symlink() or not path.is_file():
            return None
        with path.open("rb") as source:
            head = source.read(limit)
            size = source.seek(0, 2)
            if size <= limit:
                return head
            source.seek(max(size - limit, limit))
            return head + b"\n" + source.read(limit)
    except OSError:
        return None


def key_file(kind: str) -> str:
    """The file that makes a folder an entry, and holds its ``goal:`` key."""
    return "status.md" if kind == "project" else "AGENTS.md"


def read_folder(root: Path, entry: dict[str, Any]) -> dict[str, Any]:
    """One Workspace entry as the tree shows it: its ``goal:`` key, the key file's revision
    and, for a project, its done-when, milestones, status record and next open task."""
    kind = str(entry.get("kind"))
    directory = root / "02_Contexts" / entry["path"]
    name = key_file(kind)
    data = _read_bytes(directory / name)
    text = data.decode("utf-8", errors="replace") if data is not None else ""
    folder: dict[str, Any] = {
        "path": entry["path"],
        "kind": kind,
        "name": entry.get("name") or entry["path"].rsplit("/", 1)[-1],
        "setting": gt.goal_value(text),
        "file": f"02_Contexts/{entry['path']}/{name}",
        "revision": hashlib.sha256(data).hexdigest() if data is not None else None,
    }
    if kind == "project":
        raw = _read_bytes(directory / "overview.md")
        overview = raw.decode("utf-8", errors="replace") if raw is not None else None
        folder["done_when"] = gtd.criteria(overview)
        folder["milestones"] = gl.milestones(text) if text else None
        folder["record"] = gc.record_meta(text)
        folder["gtd"] = gtd.gtd_meta(text, entry, overview)
        folder["next"] = next(
            (str(t["text"])[:200] for t in entry.get("tasks") or () if not t.get("done")),
            None,
        )
    return folder


class GoalTreeRoutes:
    def __init__(self, server: ConsoleServer) -> None:
        from .goal_tree_check_api import GoalTreeCheckRoutes
        from .goal_tree_refresh_api import GoalTreeRefreshRoutes

        self.server = server
        self.check = GoalTreeCheckRoutes(server, self)
        self.refresh = GoalTreeRefreshRoutes(server, self, self.check)
        # Gone path -> (expires, archived copy): as long-lived as the snapshot's entries.
        self._archives: dict[str, tuple[float, str | None]] = {}

    def _settings_repo(self) -> Any:
        return getattr(self.server._backend_settings(), "repo", None)

    async def active(self) -> bool:
        """Whether the preview is on: the operator's variable or a person's Console choice."""
        return await preview.active(self._settings_repo())

    # -- the development preview setting ----------------------------------------------------
    async def preview_read(self, request: web.Request) -> web.Response:
        return web.json_response(await preview.status(self._settings_repo()))

    async def preview_change(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            return _error("body must be JSON", 400)
        if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool):
            return _error("enabled must be true or false", 400)
        repo = self._settings_repo()
        try:
            await preview.choose(repo, body["enabled"])
        except RuntimeError as exc:
            return _error(str(exc), 503)
        from .server import IDENTITY  # the server imports this module

        logger.info(
            "console: %r turned the goal tree preview %s",
            request.get(IDENTITY, "?"),
            "on" if body["enabled"] else "off",
        )
        return web.json_response(await preview.status(repo))

    # -- reading ----------------------------------------------------------------------------
    def _folder(self, entry: dict[str, Any]) -> dict[str, Any]:
        root = self.server.workspace.root
        assert root is not None
        return read_folder(root, entry)

    def _archived(self, path: str) -> str | None:
        """Where the gone folder *path* was archived (``<parent>/_archive/<name>`` or higher
        up), or None. Looks only at real directories inside ``02_Contexts``: a symlink, or
        anything that resolves outside it, is not an archive."""
        now = time.monotonic()
        cached = self._archives.get(path)
        if cached is not None and cached[0] > now:
            return cached[1]
        root = self.server.workspace.root
        found = None
        if root is not None:
            base = (root / "02_Contexts").resolve()

            def exists(rel: str) -> bool:
                target = base / rel
                try:
                    real = target.resolve()
                    return real == target and real.is_relative_to(base) and real.is_dir()
                except (OSError, RuntimeError):
                    return False

            found = gt.archive_of(path, exists)
        if len(self._archives) > MAX_REBIND:
            self._archives.clear()
        self._archives[path] = (now + ENTRY_CACHE_SECONDS, found)
        return found

    def _pillars(self) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        config = gl.load_config()
        if not config["note"]:
            return [], None
        try:
            note = self.server.vault.note(config["note"])
        except VaultError:
            return [], None
        return gt.parse_pillars(note["text"]), note

    def _compose(
        self, items: list[dict[str, Any]], human_at: dict[str, str] | None = None
    ) -> dict[str, Any]:
        return self.compose_for_check(items, human_at)[0]

    async def _human_at(self) -> dict[str, str] | None:
        """The person's last message per thread, from the goals routes' cached reader."""
        routes = getattr(self.server, "goal_routes", None)
        reader = getattr(routes, "_human_at", None)
        return await reader() if reader is not None else None

    def compose_for_check(
        self,
        items: list[dict[str, Any]],
        human_at: dict[str, str] | None = None,
        *,
        deep: bool = False,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
        """The tree (as GET answers it), the Workspace entries, each project's ``status:``,
        stated date and what the GTD rules read (with its log's latest date when *deep*), and
        the board items with their bindings (done ones included)."""
        workspace = self.server.workspace
        entries = workspace.snapshot()["entries"]
        bound = workspace.bind_items(items, entries)
        folders = [self._folder(e) for e in entries]
        meta = {f["path"]: {**f["record"], "gtd": f.get("gtd")} for f in folders if f.get("record")}
        if deep:
            # Only the check reads the logs: the tree itself is polled and does not need them.
            root = workspace.root
            assert root is not None
            for path, record in meta.items():
                data = _read_tail(root / "02_Contexts" / path / "log.md", gtd.LOG_TAIL_BYTES)
                record["logged"] = gtd.log_date(data)
        pillars, note = self._pillars()
        if note is not None:
            kinds = {e["path"]: str(e.get("kind")) for e in entries}
            projects = {p for p, k in kinds.items() if k == "project"}
            index = self.server.note_index

            def resolve(target: str, source: str) -> str | None:
                return index.resolve(target, source)["path"]

            for pillar in pillars:
                pillar["linked"] = gl.resolve_projects(
                    pillar, resolve, note["path"], projects
                ) + gl.resolve_contexts(pillar, resolve, note["path"], kinds)
        tree = gt.build(pillars, folders, bound, now=datetime.now(UTC), human_at=human_at)
        # Bindings to folders that are gone, read before bind_items re-guesses them.
        known = {f["path"] for f in folders}
        tree["stale_paths"] = gt.stale_paths(items, known, archived=self._archived)
        tree["stale"] = sum(s["count"] for s in tree["stale_paths"])
        tree["note"] = (
            {k: note[k] for k in ("path", "revision", "modified")} if note is not None else None
        )
        return {"available": True, **tree}, entries, meta, bound

    async def read(self, request: web.Request) -> web.Response:
        if not await self.active():
            raise web.HTTPNotFound()
        if self.server.workspace.root is None:
            return web.json_response({"available": False, "reason": "workspace"})
        items = await self.server._board_items()
        human_at = await self._human_at()
        try:
            data = await asyncio.to_thread(self._compose, items, human_at)
        except (WorkspaceError, OSError, UnicodeError):
            logger.exception("console: goal tree unreadable")
            return _error("Could not read the goal tree", 500)
        # The checks still open per scope ("" = the whole tree): the button becomes a link.
        await self.server.goal_cycle.describe(data)
        data["checks"] = await self.check.running(items)
        data["refreshes"] = await self.check.refreshing(items)
        return signed_response(data, since=request.rel_url.query.get("since"))

    # -- writing ----------------------------------------------------------------------------
    def _write(self, path: str, value: str | None, revision: str) -> dict[str, Any]:
        workspace = self.server.workspace
        entry = workspace.entry(path)
        rel = f"02_Contexts/{path}/{key_file(str(entry['kind']))}"
        vault = self.server.vault
        note = vault.note(rel)
        if note["revision"] != revision:
            raise VaultConflictError(note)
        if "�" in note["text"]:
            # Not valid UTF-8 (or already holding a replacement character): writing it back
            # would change bytes other than the key.
            raise gt.TreeError("The folder's file is not plain UTF-8 text")
        previous = gt.goal_value(note["text"])
        if value is not None and value not in (gt.TOP, gt.NONE):
            pillars, _ = self._pillars()
            known = {p["id"] for p in pillars}
            if value not in known:
                raise gt.TreeError("Unknown goal")
        text = gt.with_goal_value(note["text"], value)
        saved = vault.save(rel, text, revision, touch_dates=False)
        return {"path": path, "value": value, "previous": previous, "revision": saved["revision"]}

    async def place(self, request: web.Request) -> web.Response:
        if not await self.active():
            raise web.HTTPNotFound()
        body, err = await self.server._json(request)
        if err is not None:
            return err
        if self.server.workspace.root is None:
            return _error("Ebi Workspace is not configured", 400)
        path = body.get("path")
        revision = body.get("revision")
        if not isinstance(path, str) or not path or not isinstance(revision, str):
            return _error("path and revision are required", 400)
        raw = body.get("value")
        try:
            value = None if raw is None else gt.clean_value(raw)
            result = await asyncio.to_thread(self._write, path, value, revision)
        except VaultConflictError as exc:
            current = exc.current or {}
            return _error(
                "The folder's file changed since it was read",
                409,
                revision=current.get("revision"),
            )
        except gt.TreeError as exc:
            return _error(str(exc), 400)
        except (WorkspaceError, VaultError):
            return _error("Unknown Workspace folder", 400)
        except (OSError, UnicodeError):
            logger.exception("console: goal key of %s not saved", path)
            return _error("Could not save the folder's file", 500)
        # Deliberately no log.md line: the change is the key alone (ADR-0042).
        return web.json_response(result)

    # -- bindings to folders that are gone ---------------------------------------------------
    async def rebind(self, request: web.Request) -> web.Response:
        """Move every thread bound to a folder that no longer exists to one that does.

        ``{"from": <gone path>, "to": <entry>}`` answers ``{"count", "restore"}``;
        ``{"restore": [{"id", "path"}, …]}`` (that list, sent back) undoes it exactly.
        The binding's source is kept: the folder moved, nobody decided anew.
        """
        if not await self.active():
            raise web.HTTPNotFound()
        body, err = await self.server._json(request)
        if err is not None:
            return err
        if self.server.workspace.root is None:
            return _error("Ebi Workspace is not configured", 400)
        snapshot = await asyncio.to_thread(self.server.workspace.snapshot)
        known = {e["path"] for e in snapshot["entries"]}
        overlays = {item.id: item for item in await self.server.work_repo.list_all()}
        try:
            plan = self._rebind_plan(body, known, overlays)
        except gt.TreeError as exc:
            return _error(str(exc), 400)
        restore = []
        for item_id, path in plan:
            before = overlays[item_id].workspace_path
            try:
                await self.server.work_repo.update(item_id, {"workspace_path": path})
            except WorkItemError as exc:
                logger.warning("console: binding of %s not moved: %s", item_id, exc)
                continue
            restore.append({"id": item_id, "path": before})
        return web.json_response({"count": len(restore), "restore": restore})

    @staticmethod
    def _rebind_plan(
        body: dict[str, Any], known: set[str], overlays: dict[str, Any]
    ) -> list[tuple[str, str]]:
        """``(item id, new path)`` for each binding the request moves; raises TreeError."""
        if "restore" in body:
            entries = body["restore"]
            if not isinstance(entries, list) or len(entries) > MAX_REBIND:
                raise gt.TreeError("restore must be a list")
            plan = []
            for entry in entries:
                if not isinstance(entry, dict) or entry.get("id") not in overlays:
                    raise gt.TreeError("restore names an unknown thread")
                plan.append((str(entry["id"]), gt.safe_path(entry.get("path"))))
            return plan
        old = gt.safe_path(body.get("from"))
        new = gt.safe_path(body.get("to"))
        if old in known:
            raise gt.TreeError("from is still a Workspace folder")
        if new not in known:
            raise gt.TreeError("to must be a Workspace folder")
        plan = [
            (item.id, gt.moved(item.workspace_path, old, new, known))
            for item in overlays.values()
            if item.workspace_path and gt.under(item.workspace_path, old)
        ]
        if len(plan) > MAX_REBIND:
            raise gt.TreeError("Too many threads to move at once")
        return plan
