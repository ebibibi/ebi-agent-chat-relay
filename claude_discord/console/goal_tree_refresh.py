"""Bringing the notes of a goal tree scope up to date from the records around them (ADR-0047).

The goal tree (ADR-0042) shows what the Workspace notes say: a pillar's next milestone, a
project's next action, its done-when. When nobody keeps the notes current, the tree shows a
milestone finished months ago while the logs, the threads and the repositories already record
what happened since. The consistency check (ADR-0043) starts from mismatches a rule can find;
a refresh starts from the scope itself: every folder in it is read again against its records
and rewritten to the present, oldest record first.

This module is pure: it lists the folders of a scope with what the tree read from them and the
threads bound to them, and words the brief. The caller reads the files and the board.
"""

from __future__ import annotations

from typing import Any

from . import goal_tree as gt
from . import goal_tree_check as gc

#: Most folders listed for the agent (the oldest records come first, so the cut drops the
#: freshest ones).
MAX_FOLDERS = 80
#: Most threads listed per folder, newest first.
MAX_THREADS = 8


def _threads(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    newest = sorted(items, key=lambda i: str(i.get("last_activity_at") or ""), reverse=True)
    return [
        {
            "id": i["id"],
            "thread_id": i.get("thread_id"),
            "title": i.get("title") or i.get("thread_name") or i["id"],
            "status": i.get("status"),
            "last_activity_at": i.get("last_activity_at"),
        }
        for i in newest[:MAX_THREADS]
    ]


def scope(
    tree: dict[str, Any],
    meta: dict[str, dict[str, Any]],
    items: list[dict[str, Any]],
    *,
    node: str | None = None,
    exclude: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """What a refresh of *node* (the whole tree when None) covers.

    ``folders``: every Workspace folder in scope with its kind, the stated last update, the
    next milestone and next action the tree shows, and the threads bound to it; the folder
    whose record is oldest (or undated) first. ``pillars``: the pillars in scope with the next
    milestone the tree rolls up for them. Raises :class:`goal_tree_check.CheckError` for an
    unknown node.
    """
    ids = gc.subtree(tree, node)
    nodes = tree["nodes"]
    known = {n["path"] for n in nodes.values() if n["kind"] != "pillar"}
    members: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        if item["id"] in exclude or item.get("archived"):
            continue
        path = gt.entry_of(item.get("workspace_path"), known)
        if path is not None:
            members.setdefault(path, []).append(item)
    folders = []
    pillars = []
    for node_id in ids:
        current = nodes[node_id]
        if current["kind"] == "pillar":
            roll = current.get("rollup") or {}
            pillars.append(
                {
                    "pillar": current.get("pillar"),
                    "title": current["title"],
                    "state": current.get("state"),
                    "next_milestone": roll.get("next"),
                }
            )
            continue
        if current.get("where") == gt.OUT:
            continue
        record = meta.get(current["path"], {})
        table = current.get("milestones") or {}
        folders.append(
            {
                "path": current["path"],
                "kind": current["kind"],
                "updated": record.get("updated"),
                "status": record.get("status"),
                "next_milestone": table.get("next"),
                "next_action": current.get("next"),
                "threads": _threads(members.get(current["path"], [])),
            }
        )
    # Undated records first, then the oldest: those are the likeliest to be stale.
    folders.sort(key=lambda f: (f["updated"] or "", f["path"]))
    pillars.sort(key=lambda p: str(p["pillar"]))
    head = nodes[node] if node is not None else {}
    return {
        "node": node,
        "title": head.get("title"),
        "kind": head.get("kind"),
        "path": head.get("path"),
        "pillar": head.get("pillar"),
        "pillars": pillars,
        "folder_count": len(folders),
        "folders": folders[:MAX_FOLDERS],
        "truncated": len(folders) > MAX_FOLDERS,
    }


def brief(report: dict[str, Any], vault_root: str, goals_note: str | None, data_json: str) -> str:
    """The instructions a refresh thread gets beside its title."""
    where = (
        f"the {report['kind']} '{report['title']}' (node {report['node']})"
        if report["node"]
        else "the whole goal tree"
    )
    goals = f"; the goals note with the pillars is {goals_note}" if goals_note else ""
    lines = [
        "[GOAL TREE REFRESH]",
        f"You were started from the Console's goal tree to bring {where} up to date.",
        "The tree shows what the Workspace notes say, and they have fallen behind: it can show",
        "a milestone finished long ago while the logs, threads and repositories already record",
        "what happened since. Rewrite the notes of this scope to the present, from evidence.",
        f"Vault root: {vault_root} (folder paths below are relative to 02_Contexts/{goals}).",
        "",
        "Where the tree reads what it shows (fix exactly these sources):",
        "- A project's milestones: the table under '## マイルストーン' in its status.md. A row",
        "  counts as done only when the row contains ✅; of the rows without ✅, the one with",
        "  the earliest date is the project's next milestone, and the earliest of those across",
        "  a pillar's projects is the pillar's 'next milestone'.",
        "- A project's next action: the first unchecked task (- [ ]) in its status.md.",
        "- Its last update: the frontmatter 'updated:' or the '最終更新:' line of status.md.",
        "- A pillar's state, due date and focus: its section in the goals note.",
        "",
        "For each folder below (oldest record first), read:",
        "1. Its status.md, overview.md and the recent entries of log.md (and the goals note's",
        "   pillar section for a pillar).",
        "2. The conversations of the threads bound to it: GET",
        "   $CCDB_API_URL/api/threads/<thread_id>/messages?limit=30 (read only).",
        "3. Any repository its status.md or overview.md names: git log, gh pr list,",
        "   gh issue list, az repos pr list and the like, read only.",
        "4. The daily notes of the last weeks (01_Daily/YYYY-MM-DD.md) that mention it.",
        "",
        "Then update the notes with facts you have evidence for, and nothing else:",
        "- 現在地 / current position: what is true today.",
        "- Milestones: add ✅ and the date and evidence (PR, build, log date) to each one that",
        "  was reached; make the next one right (add it with a date when the records name one).",
        "  A milestone that was dropped or superseded is not done: do not mark it ✅; put it in",
        "  your question to the person instead.",
        "- Next actions: check off ([x]) what was done, add the new next step the records show.",
        "- '最終更新:' to today with a few words of what changed, and one log.md entry per",
        "  folder you changed: which records you read and what you corrected.",
        "Read each file again right before you write it and change only the lines concerned.",
        "Write only the Markdown notes. No commits or pushes, pull requests, issues, posts or",
        "messages; do not finish or message other threads. The vault is saved by its own sync.",
        "",
        "Anything that needs the person's judgement (changing a goal or a done-when, archiving",
        "a project, dropping a milestone, a fact you could not confirm) goes into ONE decision",
        "request with the choices, not one per question.",
        "End with a short report in the person's language: the notes you changed and what",
        "(before → after), the records that justified it, and what you left and why.",
        "",
        f"Scope ({report['folder_count']} folder(s)"
        + (
            ", list truncated: work through the rest by the same rule"
            if report["truncated"]
            else ""
        )
        + "):",
        data_json,
    ]
    return "\n".join(lines)
