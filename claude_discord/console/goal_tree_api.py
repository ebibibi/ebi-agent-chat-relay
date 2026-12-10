"""Authenticated goal tree routes (``/console/api/goals/tree``, ADR-0042 preview).

Both answer 404 unless the operator turned the preview on (``CCDB_CONSOLE_GOAL_TREE``), so a
deployment without it sees no new surface. The server owns auth and CSRF.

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
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import web

from . import goal_tree as gt
from . import goals as gl
from .unchanged import signed_response
from .vault import VaultConflictError, VaultError
from .workspace import WorkspaceError

if TYPE_CHECKING:
    from .server import ConsoleServer

logger = logging.getLogger(__name__)

#: Bytes read from a folder's file to find its key (frontmatter sits at the top).
MAX_FILE_BYTES = 2_000_000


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


def key_file(kind: str) -> str:
    """The file that makes a folder an entry, and holds its ``goal:`` key."""
    return "status.md" if kind == "project" else "AGENTS.md"


class GoalTreeRoutes:
    def __init__(self, server: ConsoleServer) -> None:
        self.server = server

    # -- reading ----------------------------------------------------------------------------
    def _folder(self, entry: dict[str, Any]) -> dict[str, Any]:
        root = self.server.workspace.root
        assert root is not None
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
            overview = _read_bytes(directory / "overview.md")
            folder["done_when"] = (
                gl.done_criteria(overview.decode("utf-8", errors="replace")) if overview else None
            )
            folder["milestones"] = gl.milestones(text) if text else None
            folder["next"] = next(
                (str(t["text"])[:200] for t in entry.get("tasks") or () if not t.get("done")),
                None,
            )
        return folder

    def _pillars(self) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        config = gl.load_config()
        if not config["note"]:
            return [], None
        try:
            note = self.server.vault.note(config["note"])
        except VaultError:
            return [], None
        return gt.parse_pillars(note["text"]), note

    def _compose(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        workspace = self.server.workspace
        entries = workspace.snapshot()["entries"]
        bound = workspace.bind_items(items, entries)
        folders = [self._folder(e) for e in entries]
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
        tree = gt.build(pillars, folders, bound, now=datetime.now(UTC))
        tree["note"] = (
            {k: note[k] for k in ("path", "revision", "modified")} if note is not None else None
        )
        return {"available": True, **tree}

    async def read(self, request: web.Request) -> web.Response:
        if not gt.enabled():
            raise web.HTTPNotFound()
        if self.server.workspace.root is None:
            return web.json_response({"available": False, "reason": "workspace"})
        items = await self.server._board_items()
        try:
            data = await asyncio.to_thread(self._compose, items)
        except (WorkspaceError, OSError, UnicodeError):
            logger.exception("console: goal tree unreadable")
            return _error("Could not read the goal tree", 500)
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
        if not gt.enabled():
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
