"""Finding where the notes and the threads disagree (ADR-0043): pure, no files, no model."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from claude_discord.console import goal_tree as gt
from claude_discord.console import goal_tree_check as gc
from claude_discord.console.goal_tree_check_api import fit, open_checks

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


def folder(path: str, kind: str = "project", setting: str | None = None) -> dict:
    return {"path": path, "kind": kind, "name": path.rsplit("/", 1)[-1], "setting": setting}


def item(item_id: str, path: str | None, *, title: str = "", status: str = "idle", **extra) -> dict:
    return {
        "id": item_id,
        "title": title or item_id,
        "note": extra.pop("note", None),
        "status": status,
        "bucket": "done" if status in ("done", "someday") else extra.pop("bucket", "idle"),
        "workspace_path": path,
        "workspace_source": extra.pop("source", "pinned"),
        "last_activity_at": extra.pop("at", "2026-12-09T10:00:00Z"),
        **extra,
    }


def entry(path: str, *tasks: tuple[str, bool]) -> dict:
    return {
        "path": path,
        "tasks": [{"line": n, "text": t, "done": d} for n, (t, d) in enumerate(tasks, 1)],
    }


def check(folders, items, entries=(), meta=None, pillars=(), node=None, stale=(), exclude=()):
    tree = gt.build(list(pillars), folders, items, now=NOW)
    tree["stale_paths"] = list(stale)
    return gc.find(tree, list(entries), meta or {}, items, node=node, exclude=set(exclude))


def kinds(report: dict) -> list[tuple[str, str | None]]:
    return [(f["kind"], f.get("path") or f.get("node")) for f in report["findings"]]


# -- reading status.md ------------------------------------------------------------------------
def test_record_meta_reads_the_status_and_the_latest_stated_date():
    text = "---\nstatus: Done\nupdated: 2026-11-01\ngoal: x\n---\n# P\n最終更新: 2026-11-20\n"
    assert gc.record_meta(text) == {
        "status": "done",
        "state": "completed",
        "state_note": "legacy",
        "updated": "2026-11-20",
    }
    unset = {"status": None, "state": "active", "state_note": "unset"}
    assert gc.record_meta("# P\n**最終更新**: 2026-10-02\n") == {**unset, "updated": "2026-10-02"}
    # A block that never closes is not frontmatter; a bad date is no date.
    assert gc.record_meta("---\nstatus: done\n# P\n") == {**unset, "updated": None}
    assert gc.record_meta("---\nupdated: 2026-13-45\n---\n") == {**unset, "updated": None}
    assert gc.record_meta("---\nstatus: maintenance\n---\n")["state"] == "maintenance"


# -- tasks and threads ------------------------------------------------------------------------
def test_an_open_task_whose_threads_all_finished_is_reported():
    folders = [folder("W/P")]
    items = [
        item("a", "W/P", title="Ship it", status="done"),
        item("b", "W/P", note="Write the docs", title="Write the…", status="done"),
        item("c", "W/P", title="Write the docs", status="running", bucket="ai"),
    ]
    entries = [entry("W/P", ("Ship it", False), ("Write the docs", False), ("Untouched", False))]
    report = check(folders, items, entries)
    # "Write the docs" still has an open thread; "Untouched" has none: neither disagrees.
    [found] = report["findings"]
    assert found["kind"] == "task_open_thread_done"
    assert (found["task"], found["line"], found["path"]) == ("Ship it", 1, "W/P")
    assert [t["id"] for t in found["threads"]] == ["a"]
    assert report["counts"]["task_open_thread_done"] == 1


def test_a_checked_task_whose_thread_is_still_open_is_reported():
    folders = [folder("W/P")]
    items = [item("a", "W/P", title="Ship it", status="waiting", bucket="me")]
    report = check(folders, items, [entry("W/P", ("Ship it", True))])
    assert kinds(report) == [("task_done_thread_open", "W/P")]


def test_threads_match_tasks_only_in_their_own_folder():
    folders = [folder("W/P"), folder("W/Q")]
    items = [item("a", "W/Q", title="Ship it", status="done")]
    report = check(folders, items, [entry("W/P", ("Ship it", False))])
    assert report["findings"] == []


def test_task_findings_agree_with_a_pairwise_scan() -> None:
    """Include overlapping titles and notes, including both keys on one thread."""
    prefix = "あ" * 200
    texts = ["", " \t", "review   plan", prefix, prefix + " one", prefix + " two"]
    texts.extend(f"task {i}" for i in range(20))
    tasks = [(text, done) for text in texts for done in (True, False)]
    members = [
        item(
            str(i),
            "W/P",
            title=text[:200] if i % 2 else text,
            note=text.replace(" ", "\n") if i % 3 else texts[(i + 1) % len(texts)],
            status=("running", "running", "done", "someday")[i % 4],
        )
        for i, text in enumerate(texts * 4)
    ]
    tasks.append(("finished", False))
    members.append(item("last", "W/P", title="finished", status="done"))
    expected = []
    for line, (task, done) in enumerate(tasks, 1):
        text = " ".join(task.split())
        matched = []
        for member in members:
            keys = {" ".join((member[k] or "").split()) for k in ("note", "title")}
            if text and (text in keys or text[:200] in keys):
                matched.append(member)
        if done:
            matched = [m for m in matched if m["bucket"] != "done"]
        elif any(m["status"] != "done" for m in matched):
            continue
        if matched:
            kind = "task_done_thread_open" if done else "task_open_thread_done"
            expected.append(
                {
                    "kind": kind,
                    "node": "f:W/P",
                    "path": "W/P",
                    "task": task,
                    "line": line,
                    "threads": matched,
                }
            )

    # Run both sets of matches through the same sorting, counting and truncation.
    entries = [entry("W/P", *tasks)]
    with patch.object(gc, "_task_findings", return_value=expected):
        reference = check([folder("W/P")], members, entries)
    assert check([folder("W/P")], members, entries) == reference


def test_task_check_normalizes_each_input_at_most_once() -> None:
    tasks = [(f"Task {i}", True) for i in range(30)]
    members = [item(str(i), "W/P", title=f"Task {i}") for i in range(100)]
    with patch.object(gc, "_norm", wraps=gc._norm) as normalize:
        report = check([folder("W/P")], members, [entry("W/P", *tasks)])
    assert report["total"] == len(tasks)
    assert normalize.call_count <= 2 * len(members) + len(tasks)


def test_many_tasks_with_the_same_title_count_each_thread_once() -> None:
    prefix = "x" * 200
    tasks = [(f"{prefix} {i}", True) for i in range(30)]
    members = [item(str(i), "W/P", title=prefix, note=tasks[i % len(tasks)][0]) for i in range(100)]
    with patch.object(gc, "_is_open", wraps=gc._is_open) as is_open:
        report = check([folder("W/P")], members, [entry("W/P", *tasks)])
    assert report["total"] == len(tasks)
    assert all(f["thread_count"] == len(members) for f in report["findings"])
    assert is_open.call_count <= 2 * len(members)  # One pass for tasks, one for the project.


# -- the status of a project and of a pillar ----------------------------------------------------
def test_a_closed_project_with_open_threads_is_reported():
    folders = [folder("W/P"), folder("W/Q")]
    items = [item("a", "W/P", status="running", bucket="ai"), item("b", "W/Q", status="done")]
    meta = {"W/P": {"status": "completed"}, "W/Q": {"status": "archived"}}
    report = check(folders, items, meta=meta)
    assert kinds(report) == [("status_closed_threads_open", "W/P")]
    assert report["findings"][0]["status"] == "completed"


def test_a_maintained_or_paused_project_with_open_threads_is_not_closed():
    folders = [folder("W/P"), folder("W/Q"), folder("W/R")]
    items = [item(i, p, status="running", bucket="ai") for i, p in (("a", "W/P"), ("b", "W/Q"))]
    meta = {
        "W/P": gc.record_meta("---\nstatus: maintenance\n---\n"),
        "W/Q": gc.record_meta("---\nstatus: someday\n---\n"),
        "W/R": gc.record_meta("---\nstatus: completed\n---\n"),
    }
    assert check(folders, items, meta=meta)["findings"] == []


def test_a_missing_or_unknown_status_is_reported_and_read_as_active():
    folders = [folder("W/P"), folder("W/Q"), folder("W/R")]
    meta = {
        "W/P": gc.record_meta("# P\n"),
        "W/Q": gc.record_meta("---\nstatus: wip\n---\n"),
        "W/R": gc.record_meta("---\nstatus: waiting\n---\n"),
    }
    report = check(folders, [], meta=meta)
    assert kinds(report) == [("status_unknown", "W/P"), ("status_unknown", "W/Q")]
    assert [f["status"] for f in report["findings"]] == [None, "wip"]


def test_a_pillar_marked_done_with_work_moving_under_it_is_reported():
    pillars = [
        {"id": "ship", "title": "Ship", "state": "done", "parent": None},
        {"id": "grow", "title": "Grow", "state": "active", "parent": None},
    ]
    folders = [folder("W/P", setting="ship"), folder("W/Q", setting="grow")]
    items = [
        item("a", "W/P", status="waiting", bucket="me"),
        item("b", "W/Q", status="running", bucket="ai"),
    ]
    report = check(folders, items, pillars=pillars)
    assert kinds(report) == [("pillar_closed_threads_open", "p:ship")]
    assert report["findings"][0]["state"] == "done"


# -- records older than the threads -------------------------------------------------------------
def test_a_record_older_than_the_threads_bound_there_is_stale():
    folders = [folder("W/P"), folder("W/Q"), folder("W/R")]
    items = [
        item("a", "W/P", at="2026-12-09T10:00:00Z"),
        item("b", "W/Q", at="2026-12-09T10:00:00Z"),
        # A guessed binding does not accuse the record.
        item("c", "W/R", at="2026-12-09T10:00:00Z", source="heuristic"),
    ]
    meta = {
        "W/P": {"updated": "2026-12-01"},
        "W/Q": {"updated": "2026-12-08"},  # one day: within the lag
        "W/R": {"updated": "2026-11-01"},
    }
    report = check(folders, items, meta=meta)
    assert kinds(report) == [("record_stale", "W/P")]
    assert report["findings"][0]["updated"] == "2026-12-01"


# -- places -----------------------------------------------------------------------------------
def test_loose_folders_unknown_goals_and_gone_folders_are_reported():
    pillars = [{"id": "ship", "title": "Ship", "state": "active", "parent": None}]
    folders = [folder("W", kind="context"), folder("W/P", setting="nope"), folder("X/Y")]
    stale = [{"path": "Old/P", "count": 2, "guess": "W/P"}]
    report = check(folders, [], pillars=pillars, stale=stale)
    assert sorted(kinds(report)) == sorted(
        [
            ("stale_binding", "Old/P"),
            ("loose_node", "W"),
            ("loose_node", "W/P"),
            ("loose_node", "X/Y"),
            ("unknown_goal", "W/P"),
        ]
    )


def test_an_archived_project_asks_whether_its_threads_can_be_finished():
    folders = [folder("W", kind="context")]
    stale = [
        {
            "path": "W/Survey",
            "count": 1,
            "guess": None,
            "archive": "W/_archive/Survey",
            "threads": [{"id": "t1", "title": "Survey", "status": "waiting"}],
        }
    ]
    report = check(folders, [], node="f:W", stale=stale)
    assert kinds(report) == [("archived_binding", "W/Survey")]
    found = report["findings"][0]
    assert found["archive"] == "W/_archive/Survey"
    assert found["thread_count"] == 1 and found["threads"][0]["id"] == "t1"
    assert report["counts"]["archived_binding"] == 1
    assert report["counts"]["stale_binding"] == 0


def test_a_subtree_sees_only_its_own_folders_and_their_gone_bindings():
    pillars = [{"id": "ship", "title": "Ship", "state": "active", "parent": None}]
    folders = [folder("W", kind="context", setting="ship"), folder("W/P"), folder("X", "context")]
    items = [
        item("a", "W/P", title="Ship it", status="done"),
        item("b", "X", title="Call", status="done"),
    ]
    entries = [entry("W/P", ("Ship it", False)), entry("X", ("Call", False))]
    stale = [
        {"path": "W/Old", "count": 1, "guess": None},
        {"path": "Gone/P", "count": 3, "guess": "W/P"},
        {"path": "Elsewhere", "count": 1, "guess": None},
    ]
    report = check(folders, items, entries, pillars=pillars, node="f:W", stale=stale)
    assert report["folders"] == ["W", "W/P"]
    assert report["title"] == "W"
    assert sorted(kinds(report)) == [
        ("stale_binding", "Gone/P"),
        ("stale_binding", "W/Old"),
        ("task_open_thread_done", "W/P"),
    ]
    whole = check(folders, items, entries, pillars=pillars, stale=stale)
    assert whole["counts"]["task_open_thread_done"] == 2
    assert whole["counts"]["stale_binding"] == 3
    with pytest.raises(gc.CheckError):
        check(folders, items, node="f:nowhere")


def test_the_checks_themselves_and_folders_taken_out_are_left_alone():
    folders = [folder("W/P"), folder("W/Q", setting="none")]
    items = [
        item("check", "W/P", title="Ship it", status="done"),
        item("a", "W/Q", title="Call", status="done"),
    ]
    entries = [entry("W/P", ("Ship it", False)), entry("W/Q", ("Call", False))]
    report = check(folders, items, entries, exclude={"check"})
    assert report["findings"] == []


def test_findings_are_capped_but_counted_and_threads_trimmed(monkeypatch):
    monkeypatch.setattr(gc, "MAX_FINDINGS", 2)
    folders = [folder(f"W/P{n}") for n in range(4)]
    # With a pillar (or a folder at the top) a folder without a parent is loose.
    report = check(folders, [], pillars=[{"id": "g", "title": "G", "parent": None}])
    assert report["total"] == 4 and len(report["findings"]) == 2 and report["truncated"]
    many = [item(f"i{n}", "W/P0", title="Ship it", status="done") for n in range(8)]
    report = check([folder("W/P0", setting="top")], many, [entry("W/P0", ("Ship it", False))])
    [found] = report["findings"]
    assert found["thread_count"] == 8 and len(found["threads"]) == gc.MAX_THREADS


# -- the API's helpers ------------------------------------------------------------------------
def test_one_open_check_per_scope_newest_first():
    board = [
        {"id": "new", "bucket": "done", "title": "N"},
        {"id": "old", "bucket": "ai", "status": "running", "title": "O"},
        {"id": "w", "bucket": "me", "status": "waiting", "title": "W"},
        {"id": "gone", "bucket": "ai", "archived": True},
    ]
    links = [("", "new"), ("", "old"), ("f:W", "w"), ("f:X", "gone"), ("f:Y", "missing")]
    running = open_checks(links, board)
    assert {k: v["id"] for k, v in running.items()} == {"": "old", "f:W": "w"}


def test_the_agents_json_is_cut_to_fit():
    report = {
        "node": None,
        "title": None,
        "counts": {},
        "total": 100,
        "findings": [{"kind": "loose_node", "path": "x" * 100} for _ in range(100)],
        "truncated": False,
    }
    text = fit(report, limit=3000)
    assert len(text.encode()) <= 3000 and '"truncated": true' in text
    assert '"truncated": false' in fit({**report, "findings": []}, limit=3000)
