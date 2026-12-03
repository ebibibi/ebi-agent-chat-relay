"""What the Ebi Workspace says to do now, ranked by the plugin's own goodmorning scoring.

The scoring lives in the Ebi Workspace plugin (``scripts/workspace_scanner.py``), which is
licensed separately and is the single source of truth for priorities, due dates, recurrence,
stale projects and follow-ups. The Console never copies it: it runs the installed plugin's
scanner in a separate, isolated Python process and reads JSON back. Without the plugin the
plan is simply unavailable and the rest of the Workspace integration keeps working.

Stale projects (untouched for the plugin's stale period) stay in the ranking instead of
dropping out, and one of them always takes a shown slot: a list that hides what has stalled
lets it stall further. They and projects without a next action are also listed on their own.

Every ranked task is mapped back to its Markdown line through ``Workspace.entry`` so the
Focus view can complete, re-date or hand it to an agent with the same revision checks as the
Workspace panel.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .workspace import Workspace, WorkspaceError, due_on

logger = logging.getLogger(__name__)

PLUGIN_ENV = "EBI_WORKSPACE_PLUGIN_DIR"
SCANNER = Path("scripts") / "workspace_scanner.py"
CACHE_SECONDS = 60.0
SCAN_TIMEOUT = 20.0
MAX_ITEMS = 8
MAX_STALLED = 30
_PRIORITY_ORDER = {"P1": 0, "P2": 1, "P3": 2}
MAX_PLAN_CHARS = 8000

# Runs inside the isolated child: ``python -I -c`` ignores PYTHONPATH, the user site and the
# current directory, so only the plugin's scripts directory is importable besides stdlib.
_RUNNER = r"""
import json, sys
from dataclasses import asdict, is_dataclass
from datetime import date
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import workspace_scanner as ws
result = ws.scan_workspace(Path(sys.argv[2]))
def plain(value):
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return value
out = {
    "scan_date": result.scan_date.isoformat(),
    "lapsed_days": getattr(ws, "LAPSED_DAYS", 14),
    "projects": [plain(asdict(p)) for p in result.projects],
    "single_actions": [plain(asdict(s)) for s in result.single_actions],
}
# The stable plugin (2.3.x) predates follow-ups, waiting-for, lapsed deadlines and rel_path:
# fill those in as "none" so its ranking still reaches Focus. 2.4's scanner supplies them.
contexts = Path(sys.argv[2]) / "02_Contexts"
follow_up_score = getattr(ws, "follow_up_score", None)
for p, raw in zip(out["projects"], result.projects):
    if not p.get("rel_path"):
        try:
            p["rel_path"] = Path(p["path"]).relative_to(contexts).as_posix()
        except ValueError:
            p["rel_path"] = f'{p["context"]}/{p["name"]}' if p["context"] else p["name"]
    for key in ("waiting", "due_follow_ups", "lapsed_milestones"):
        p.setdefault(key, [])
    due = getattr(raw, "due_follow_ups", [])
    p["follow_up_scores"] = [
        follow_up_score(raw.priority, (w.follow_up - result.scan_date).days) for w in due
    ] if follow_up_score else []
for s in out["single_actions"]:
    s.setdefault("lapsed", False)
json.dump(out, sys.stdout, ensure_ascii=False)
"""


def discover_plugin() -> Path | None:
    """The installed Ebi Workspace plugin: an explicit setting, else Claude Code's registry."""
    value = os.environ.get(PLUGIN_ENV)
    candidates: list[Path] = [Path(value).expanduser()] if value else []
    if not value:
        registry = Path.home() / ".claude" / "plugins" / "installed_plugins.json"
        try:
            plugins = json.loads(registry.read_text(encoding="utf-8")).get("plugins", {})
        except (OSError, ValueError, AttributeError):
            plugins = {}
        for name, installs in plugins.items() if isinstance(plugins, dict) else []:
            if name.split("@", 1)[0] != "ebi-workspace" or not isinstance(installs, list):
                continue
            candidates += [
                Path(i["installPath"])
                for i in installs
                if isinstance(i, dict) and isinstance(i.get("installPath"), str)
            ]
    for candidate in candidates:
        if candidate.is_absolute() and (candidate / SCANNER).is_file():
            return candidate
    return None


def _strip(text: str) -> str:
    """Task text as the plugin displays it: no priority tag, nothing from 📅 on."""
    text = re.sub(r"^\[P[123]\]\s*", "", text.strip())
    cut = re.search(r"📅\d{4}-\d{2}-\d{2}", text)
    return (text[: cut.start()] if cut else text).strip()


def _first_line(text: str | None, limit: int = 200) -> str | None:
    line = next((x.strip() for x in (text or "").splitlines() if x.strip()), "")
    return line[:limit] or None


def _locate(entry: dict[str, Any], text: str) -> dict[str, Any] | None:
    """The one open task in *entry* whose text the scanner reported, or None if ambiguous."""
    wanted = _strip(text)
    same = [t for t in entry["tasks"] if not t["done"] and _strip(t["text"]) == wanted]
    return same[0] if len(same) == 1 else None


def today_plan(root: Path, today: date) -> str | None:
    """The ``## 今日のプラン`` section of today's daily note, written by goodmorning."""
    daily = root / "01_Daily"
    note = daily / f"{today.isoformat()}.md"
    if daily.is_symlink() or note.is_symlink() or not note.is_file():
        return None
    try:
        content = note.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    match = re.search(r"(?m)^## 今日のプラン\s*$", content)
    if not match:
        return None
    rest = content[match.end() :]
    end = re.search(r"(?m)^## ", rest)
    section = (rest[: end.start()] if end else rest).strip()
    return section[:MAX_PLAN_CHARS] or None


class WorkspacePlan:
    """Runs the plugin scanner at most once a minute and shapes it for the Focus view."""

    def __init__(self, workspace: Workspace, plugin: Path | None = None) -> None:
        self.workspace = workspace
        self.plugin = plugin
        self._lock = threading.Lock()
        self._cached: tuple[float, str, dict[str, Any]] | None = None

    @classmethod
    def discover(cls, workspace: Workspace) -> WorkspacePlan:
        return cls(workspace, discover_plugin() if workspace.root else None)

    def invalidate(self) -> None:
        with self._lock:
            self._cached = None

    def _scan(self) -> dict[str, Any]:
        assert self.plugin is not None and self.workspace.root is not None
        done = subprocess.run(  # noqa: S603 - fixed interpreter and argv, no shell
            [
                sys.executable,
                "-I",
                "-c",
                _RUNNER,
                str(self.plugin / SCANNER.parent),
                str(self.workspace.root),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=SCAN_TIMEOUT,
            check=False,
            cwd=str(self.plugin),
        )
        if done.returncode != 0:
            raise WorkspaceError(f"Workspace scanner failed: {done.stderr.strip()[-500:]}")
        return json.loads(done.stdout)

    def read(self) -> dict[str, Any]:
        if self.workspace.root is None:
            return {"available": False, "reason": "workspace"}
        if self.plugin is None:
            return {"available": False, "reason": "plugin"}
        day = datetime.now().astimezone().date().isoformat()
        with self._lock:
            cached = self._cached
            if cached and cached[1] == day and time.monotonic() - cached[0] < CACHE_SECONDS:
                return cached[2]
            try:
                plan = self.shape(self._scan())
            except (OSError, ValueError, subprocess.SubprocessError, WorkspaceError) as exc:
                logger.warning("Ebi Workspace plan unavailable: %s", exc)
                return {"available": False, "reason": "scanner"}
            self._cached = (time.monotonic(), day, plan)
            return plan

    def shape(self, scan: dict[str, Any]) -> dict[str, Any]:
        """Turn scanner output into Focus rows that point at real Markdown lines."""
        assert self.workspace.root is not None
        today = date.fromisoformat(scan["scan_date"])
        entries: dict[str, dict[str, Any] | None] = {}

        def entry(path: str) -> dict[str, Any] | None:
            if path not in entries:
                try:
                    entries[path] = self.workspace.entry(path)
                except (WorkspaceError, OSError, UnicodeError):
                    entries[path] = None
            return entries[path]

        def row(kind: str, path: str, text: str, score: int, **extra: Any) -> dict[str, Any]:
            found = entry(path)
            task = _locate(found, text) if found and kind != "follow_up" else None
            return {
                "kind": kind,
                "path": path,
                "text": _strip(text),
                "score": score,
                "line": task["line"] if task else None,
                "raw": task["text"] if task else None,
                "revision": found["revision"] if found and task else None,
                **extra,
            }

        def due(value: str | None) -> dict[str, Any]:
            if not value:
                return {"due": None, "days": None}
            return {"due": value, "days": (date.fromisoformat(value) - today).days}

        def milestone(p: dict[str, Any]) -> dict[str, Any]:
            """The milestone that sets the project's deadline, with its own date and line.

            goodmorning ranks a project by its nearest open マイルストーン row. That date is
            the milestone's, not the next action's, so it is shown (and edited) on the 🎯
            line; moving it can bring the next milestone forward, which then shows there.
            """
            if not p["nearest_deadline"]:
                return {
                    "milestone": None,
                    "milestone_due": None,
                    "milestone_days": None,
                    "milestone_line": None,
                }
            found = entry(p["rel_path"])
            rows = [
                m for m in (found or {}).get("milestones", []) if m["date"] == p["nearest_deadline"]
            ]
            named = [m for m in rows if m["name"] == p.get("nearest_milestone")]
            pick = (named or rows or [None])[0]
            at = due(p["nearest_deadline"])
            return {
                "milestone": p.get("nearest_milestone") or (pick["name"] if pick else None),
                "milestone_due": at["due"],
                "milestone_days": at["days"],
                "milestone_line": pick["line"] if pick else None,
                "milestone_revision": found["revision"] if found and pick else None,
            }

        def project_row(p: dict[str, Any]) -> dict[str, Any]:
            stale = p["category"] == "stale"
            project = row(
                "project",
                p["rel_path"],
                p["next_actions"][0],
                p["score"],
                priority=p["priority"] or None,
                more=len(p["next_actions"]) - 1,
                status=_first_line(p["current_status"]),
                stale_days=p["staleness_days"] if stale else None,
                **milestone(p),
            )
            # The row's own date is the next action's own deadline, if it has one.
            own = due_on(project["raw"], today) if project["raw"] else None
            return {
                **project,
                **due(own.isoformat() if own else None),
                "due_source": "task" if project["line"] is not None else None,
                "due_line": None,
            }

        def follow_up_row(p: dict[str, Any], w: dict[str, Any], score: int) -> dict[str, Any]:
            found = entry(p["rel_path"])
            same = [x for x in (found or {}).get("waiting", []) if x["text"] == w["text"].strip()]
            line = same[0]["line"] if len(same) == 1 else None
            return row(
                "follow_up",
                p["rel_path"],
                f"{w['who']} / {w['what']}" if w["who"] else w["text"],
                score,
                priority=p["priority"] or None,
                due_source="follow_up" if line is not None else None,
                due_line=line,
                follow_up_revision=found["revision"] if found and line is not None else None,
                **due(w["follow_up"]),
            )

        lapsed = int(scan.get("lapsed_days", 14))
        rows: list[dict[str, Any]] = []
        stale_rows: list[dict[str, Any]] = []
        stalled: list[dict[str, Any]] = []
        follow_ups: list[dict[str, Any]] = []
        waiting: list[dict[str, Any]] = []
        for p in scan["projects"]:
            path = p["rel_path"]
            if p["category"] in ("active", "stale") and p["next_actions"]:
                project = project_row(p)
                if p["category"] == "stale":
                    stale_rows.append(project)
                    stalled.append(project)
                if p["score"] > 0 or p["category"] == "stale":
                    rows.append(project)
            elif p["category"] in ("stale", "no_next_action"):
                stalled.append(
                    {
                        "kind": "no_next",
                        "path": path,
                        "text": None,
                        "score": p["score"],
                        "line": None,
                        "raw": None,
                        "revision": None,
                        "priority": p["priority"] or None,
                        "status": _first_line(p["current_status"]),
                        "stale_days": p["staleness_days"] if p["category"] == "stale" else None,
                        **due(None),
                        **milestone(p),
                    }
                )
            scores = p.get("follow_up_scores") or []
            for w, score in zip(p["due_follow_ups"], scores, strict=False):
                follow_ups.append(follow_up_row(p, w, score))
            for w in p["waiting"]:
                waiting.append(
                    {
                        "path": path,
                        "who": w["who"] or None,
                        "what": w["what"] or w["text"],
                        "since": w["since"],
                        **due(w["follow_up"]),
                    }
                )
        # goodmorning's order: projects, then follow-ups, then single actions, stably by score.
        rows += follow_ups
        for s in scan["single_actions"]:
            if s["score"] > 0 and not s["lapsed"]:
                rows.append(
                    row(
                        "single",
                        s["context"],
                        s["text"],
                        s["score"],
                        priority=s["priority"] or None,
                        due_source="task",
                        due_line=None,
                        **due(s["deadline"]),
                    )
                )
        rows.sort(key=lambda r: -r["score"])
        shown = rows[:MAX_ITEMS]
        if stale_rows and not any(r.get("stale_days") is not None for r in shown):
            # One stalled project always gets a slot: following the list then un-stalls work.
            pick = max(stale_rows, key=lambda r: (r["score"], r["stale_days"]))
            shown = [*shown[: MAX_ITEMS - 1], pick]
        stalled.sort(
            key=lambda r: (
                _PRIORITY_ORDER.get(r["priority"] or "", 1),
                r["kind"] == "no_next",
                -(r["stale_days"] or 0),
            )
        )
        waiting.sort(key=lambda w: w["due"] or "9999")
        lapsed_count = sum(1 for s in scan["single_actions"] if s["lapsed"]) + sum(
            len(p["lapsed_milestones"]) for p in scan["projects"]
        )
        return {
            "available": True,
            "date": today.isoformat(),
            "items": shown,
            "stalled": stalled[:MAX_STALLED],
            "stalled_total": len(stalled),
            "total": len(rows),
            "waiting": waiting,
            "lapsed": lapsed_count,
            "lapsed_days": lapsed,
            "today_plan": today_plan(self.workspace.root, today),
        }
