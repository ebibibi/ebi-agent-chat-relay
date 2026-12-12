"""What a thread asked from the goal tree is told beside the person's words (ADR-0042 preview).

The goal tree's "🤖 Ask AI" reuses ``POST /workspace/note/ask`` (:mod:`note_ask`): the note is
the goals note (the whole tree, or one pillar of it) or a folder's key file (its ``status.md``
or ``AGENTS.md``), so the thread is pinned to that folder the same way as from the note viewer.
With ``"goal_tree": true`` the route adds this block, read here from the files on the server:
the client only names the note (and a pillar id), it never supplies the context text.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import goal_tree as gt
from . import goals as gl
from .goal_tree_api import key_file, read_folder
from .note_ask import entry_for
from .workspace import Workspace, WorkspaceError

#: Longest value of one field quoted into the brief.
MAX_FIELD = 300


def _clip(value: Any) -> str:
    return " ".join(str(value).split())[:MAX_FIELD]


def _milestones(m: dict[str, Any] | None) -> str | None:
    if not m or not m.get("total"):
        return None
    line = f"{m['done']}/{m['total']} done"
    upcoming = m.get("next")
    if upcoming:
        when = f" ({upcoming['date']})" if upcoming.get("date") else ""
        line += f", next: {_clip(upcoming['name'])}{when}"
    return line


def folder_brief(folder: dict[str, Any]) -> str:
    """The block for a folder's key file: where it sits in the tree and what moves it next."""
    lines = [
        "[GOAL TREE CONTEXT]",
        "Asked from the Console's goal tree, about one folder of it. Help with this folder's",
        "goal, milestones and next step: what to do next, what to change, whether it is on",
        "track. Update its notes when the request asks for it.",
        f"Folder: {folder['path']} ({folder['kind']})",
        f"Goal key (goal:): {_clip(folder.get('setting') or '(not set, follows its parent)')}",
    ]
    for label, value in (
        ("Done when", folder.get("done_when")),
        ("Milestones", _milestones(folder.get("milestones"))),
        ("Next step", folder.get("next")),
    ):
        if value:
            lines.append(f"{label}: {_clip(value)}")
    return "\n".join(lines)


def goals_brief(pillar: dict[str, Any] | None) -> str:
    """The block for the goals note: the whole tree, or one pillar of it."""
    lines = [
        "[GOAL TREE CONTEXT]",
        "Asked from the Console's goal tree. The note is the goals note the tree is built from:",
        "its headings are the pillars (goals), and folders hang under them. The person may want",
        "to add a goal, review or reword one, or talk about priorities. Change the goals note",
        "when the request asks for it, keeping each pillar's ID line as it is.",
    ]
    if pillar is None:
        lines.append("Scope: the goals note itself (the whole tree).")
    else:
        lines.append(f"Pillar: {_clip(pillar['title'])} (ID {pillar['id']})")
        for label, key in (("Done when", "done_when"), ("Due", "due"), ("Focus", "focus")):
            if pillar.get(key):
                lines.append(f"{label}: {_clip(pillar[key])}")
    return "\n".join(lines)


def context(workspace: Workspace, note: dict[str, Any], pillar_id: Any) -> tuple[str, str] | None:
    """``(brief, title prefix)`` for *note* asked from the goal tree, or None when the note is
    neither the goals note nor a Workspace folder's key file."""
    path = note["path"]
    if path == gl.load_config()["note"]:
        pillars = gt.parse_pillars(note["text"])
        chosen = next((p for p in pillars if p["id"] == pillar_id), None)
        return goals_brief(chosen), _clip(chosen["title"])[:40] if chosen else "Goals"
    root = workspace.root
    if root is None:
        return None
    entry_path = entry_for(workspace, path)
    if entry_path is None:
        return None
    try:
        entry = workspace.entry(entry_path)
    except (WorkspaceError, OSError, UnicodeError):
        return None
    if path != f"02_Contexts/{entry_path}/{key_file(str(entry.get('kind')))}":
        return None
    folder = read_folder(Path(root), entry)
    return folder_brief(folder), _clip(folder["name"])[:40]
