"""Bringing the notes of a goal tree scope up to date from the records around them (ADR-0047).

The goal tree (ADR-0042) shows what the Workspace notes say: a pillar's next milestone, a
project's next action, its done-when. When nobody keeps the notes current, the tree shows a
milestone finished months ago while the logs, the threads and the repositories already record
what happened since. The consistency check (ADR-0043) starts from mismatches a rule can find;
a refresh starts from the scope itself: every folder in it is read again against its records
and rewritten to the present, oldest record first.

A scope with one folder is refreshed by one agent. A broader scope (a pillar, a context with
several projects, the whole tree) is refreshed by a manager: its thread runs in parent mode and
hands each project (or a small group of related ones) to a child thread that checks it one by
one against its repositories, then reviews the pillar as a whole against its done-when.

This module is pure: it lists the folders of a scope with what the tree read from them and the
threads bound to them, and words the brief. The caller reads the files and the board.
"""

from __future__ import annotations

import json
from typing import Any

from . import goal_tree as gt
from . import goal_tree_check as gc

#: Most threads listed per folder, newest first.
MAX_THREADS = 8
#: Most child threads a managed refresh spawns in total; more projects are grouped.
MAX_CHILDREN = 8
#: Where a child writes its complete report: the relay cuts what it passes on (~2000 chars).
REPORT_FILE = "~/tmp/goal-refresh-<manager thread id>/report-<child thread id>.md"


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
        "folders": folders,
    }


def managed(report: dict[str, Any]) -> bool:
    """Whether a refresh of *report* runs as a manager with one child per project.

    Every scope with more than one folder does: one agent reading many projects at once
    reads each of them shallowly.
    """
    return int(report.get("folder_count") or 0) > 1


#: Where the goal tree reads what it shows: the exact sources a refresh corrects.
_SOURCES = [
    "Where the tree reads what it shows (fix exactly these sources):",
    "- A project's milestones: the table under '## マイルストーン' (or '## Milestones') in its",
    "  status.md, with a header naming the columns (マイルストーン | 目標日 | 状態, or Milestone |",
    "  Date | Status). A row counts as done only when the row contains ✅; of the rows without",
    "  ✅, the one with the earliest date is the project's next milestone, and the earliest of",
    "  those across a pillar's projects is the pillar's 'next milestone'.",
    "- A project's next action: the first unchecked task (- [ ]) in its status.md.",
    "- Its last update: the frontmatter 'updated:' or the '最終更新:' line of status.md.",
    "- A pillar's state, due date, focus and done-when: its section in the goals note.",
]

#: How one project is checked: notes, then repositories, then threads and daily notes.
_ONE_PROJECT = [
    "1. Read its AGENTS.md (if any), status.md, overview.md, single-actions.md and log.md.",
    "   Inspect every open task, including context tasks. Follow older log entries as needed.",
    "2. Go and look at every repository its notes name (GitHub: gh; Azure DevOps: az repos /",
    "   az boards / az pipelines; Forgejo: the forgejo skill; authenticate as the existing",
    "   skills say): recent commits, open and recently closed pull requests, open issues or",
    "   work items, the latest pipeline runs. Compare them with what the notes say. Read only.",
    "3. The conversations of the threads bound to it: GET",
    "   $CCDB_API_URL/api/threads/<thread_id>/messages?limit=30, and recent conversations",
    "   about it: GET $CCDB_API_URL/api/search?q=<project name>&body=1 (read only).",
    "4. The daily notes of the last three weeks (01_Daily/YYYY-MM-DD.md) that mention it.",
    "Do not stop at the update date: a note updated today, even by an earlier refresh, can",
    "still be wrong. Always compare it with the repositories and the conversations.",
]

#: What may be written, from evidence only.
_WRITE = [
    "Then update the notes with facts you have evidence for, and nothing else:",
    "- 現在地 / current position: what is true today. Correct stale summaries and links in",
    "  overview.md and project hubs. Preserve history and flag protected instructions for review.",
    "- Reconcile single-actions.md and status.md. An elapsed date or a draft is not proof of",
    "  completion. Preserve task markers and keep uncertain work open with its next check.",
    "- Milestones: add ✅ and the date and evidence (PR, build, log date) to each one that",
    "  was reached; make the next one right (add it with a date when the records name one).",
    "  A milestone that was dropped or superseded is not done: do not mark it ✅; it is a",
    "  question for the person.",
    "- Next actions: check off ([x]) what was done, add the new next step the records show,",
    "  tidy duplicates and outdated lines.",
    "- '最終更新:' to today with a few words of what changed, and one log.md entry per",
    "  folder you changed: which records you read and what you corrected.",
    "Read each file again right before you write it and change only the lines concerned:",
    "other sessions write the same notes.",
    "Write only the Markdown notes. No commits or pushes to linked project repositories,",
    "pull requests, issues, work items,",
    "posts or messages to people. Use the Workspace's authorized note delivery workflow.",
    "Verify the saved notes in the active Workspace. Report pending changes separately.",
]

#: The fit assessment each project gets (reported, not written into the notes).
_FIT = [
    "Assess each project against the goal (in the report, not in the notes):",
    "- How it moves its pillar towards the done-when in the goals note.",
    "- Whether its next actions point at that, the step that is missing, what can stop,",
    "  and whether it is a candidate for archiving.",
]


def _where(report: dict[str, Any]) -> str:
    if report["node"]:
        return f"the {report['kind']} '{report['title']}' (node {report['node']})"
    return "the whole goal tree"


#: What each level of detail of the folder list leaves out (:func:`goal_tree_refresh_api.fit`).
DETAIL = {
    "full": "",
    "threads": " Thread titles are left out: read a thread by its thread_id.",
    "folders": " Threads are left out: find them with GET $CCDB_API_URL/api/search?q=<name>.",
    "paths": " Only the paths are listed: read each folder's own notes for the rest.",
}


def _scope_lines(report: dict[str, Any], data_json: str) -> list[str]:
    data = json.loads(data_json)
    head = f"Scope ({report['folder_count']} folder(s), oldest record first)."
    head += DETAIL.get(str(data.get("detail")), "")
    if missing := data.get("missing"):
        head += (
            f" THE LIST IS CUT: {missing} more folder(s) are in scope but not named below. List"
            " the folders under 02_Contexts that hold a status.md or an AGENTS.md, and cover"
            " them too"
        )
        head += "."
    head += " Check coverage against the folder count. Report any omission explicitly."
    return [head, data_json]


def brief(report: dict[str, Any], vault_root: str, goals_note: str | None, data_json: str) -> str:
    """The instructions a refresh thread gets beside its title."""
    goals = f"; the goals note with the pillars is {goals_note}" if goals_note else ""
    lines = [
        "[GOAL TREE REFRESH]",
        f"You were started from the Console's goal tree to bring {_where(report)} up to date.",
        "The tree shows what the Workspace notes say, and they fall behind: it can show a",
        "milestone finished long ago while the logs, threads and repositories already record",
        "what happened since. Bring the notes of this scope to the present, from evidence, and",
        "check that the work still fits the goal.",
        f"Vault root: {vault_root} (folder paths below are relative to 02_Contexts/{goals}).",
        "",
        *_SOURCES,
        "",
    ]
    lines += _managed_body() if managed(report) else _single_body()
    lines += ["", *_scope_lines(report, data_json)]
    return "\n".join(lines)


def _single_body() -> list[str]:
    return [
        "For each folder below (oldest record first):",
        *_ONE_PROJECT,
        "",
        *_WRITE,
        "Do not finish or message other threads.",
        "",
        *_FIT,
        "",
        "Anything that needs the person's judgement (changing a goal or a done-when, archiving",
        "a project, dropping a milestone, a fact you could not confirm) is a question for them:",
        *gc.ASKING,
        "End with a short report in the person's language: the notes you changed and what",
        "(before → after), the records that justified it, what differs between the",
        "repositories and the notes that you could not fix, the fit assessment, and what you",
        "left and why.",
    ]


def _managed_body() -> list[str]:
    return [
        "This scope has several projects. One agent reading them all at once reads each of",
        "them shallowly, so you are the MANAGER of this refresh (this thread runs in parent",
        "mode): you hand the projects to child threads, one project at a time, and then",
        "review the whole against the goal.",
        "",
        "Step 1 - plan. Read the goals note's section for each pillar in scope (state, due",
        "date, done-when) and list the folders below. Group them into work packages: one",
        "project each, or two or three closely related projects (the same repository, a",
        f"parent and its sub-projects). At most {MAX_CHILDREN} children in total; group more",
        "when there are more projects. A context folder with no work of its own goes with",
        "its projects.",
        "",
        "Step 2 - delegate. Spawn one child per package: POST $CCDB_API_URL/api/spawn with",
        'your thread ID as parent_thread_id and "notify_parent": true. Do not start them all',
        "at once: start as many as the relay allows (it refuses beyond its cap), and start",
        "the next as earlier ones report. Each child's brief must be self-contained and say:",
        "- the pillar it serves, with the done-when and due date from the goals note;",
        "- its folders (vault-relative paths) and the vault root;",
        "- check them ONE AT A TIME, each like this:",
        *[f"  {line}" for line in _ONE_PROJECT],
        *[f"  {line}" for line in _SOURCES],
        *[f"  {line}" for line in _WRITE],
        *[f"  {line}" for line in _FIT],
        "  - no decision cards from the child: it lists what needs the person's judgement in",
        "    its report, with the choices, and you combine them;",
        "  - do not record ahead work another thread is doing right now;",
        "  - final report in the person's language: notes changed (before → after) with",
        "    evidence, repository/note differences left, the fit assessment per project, the",
        "    judgement calls; then mark itself a candidate with evidence.",
        "  - the report the relay passes on is cut to about 2000 characters, so the child also",
        f"    writes the COMPLETE report to {REPORT_FILE} (fill in",
        "    your thread ID and its own) and names that path in its final reply.",
        "",
        "Step 3 - follow up. Each report the relay queues here is your cue: read the child's",
        "full report file (the relayed text is cut short), check the",
        "evidence (open the notes it changed), send the child back when a project was only",
        "skimmed (no repository looked at, or 'no change' without comparing), and start the",
        "next package. Keep the situation panel current. Do the small things yourself",
        "instead of spawning a child for them.",
        "",
        "Step 4 - review the pillar. When every package has reported, review each pillar in",
        "scope against its done-when: does each project's next action serve it; is a project",
        "missing that the done-when needs; is a project no longer needed (archive or move to",
        "another pillar); is the due date still realistic. Write nothing about the goal",
        "itself: changing a goal, a done-when, a due date or a project's existence is the",
        "person's decision.",
        "",
        "Verify that every in-scope folder was checked and that edits reached the active",
        "Workspace. Report pending sync separately. Never count a proposed edit as delivered.",
        "Step 5 - one decision card. Sort every judgement call (from the children and from",
        "your review) by how much work it holds up.",
        *gc.ASKING,
        "If a child sent a card anyway, cover it with yours (GET .../decisions?family=1, then",
        ".../covers).",
        "Then give one combined report in the person's language: per project what changed",
        "(before → after) and on what evidence, the differences left, the fit assessment,",
        "and the pillar review (missing / unnecessary projects, realism of the due date).",
        "",
        "Step 6 - carry out the answer. When the person answers the card, apply what they",
        "chose: changes that are only note edits (a milestone dropped, a project archived or",
        "moved, a next action added) you make yourself, the same way as above; anything larger",
        "goes to a child thread with its own brief. Then report the outcome ONCE: what was",
        "applied where, and what is still moving.",
        "",
        "You too write only Markdown notes through the authorized Workspace workflow.",
        "No changes to project repositories, pull requests, issues, posts or",
        "messages to people, and do not finish or message threads outside this family.",
    ]
