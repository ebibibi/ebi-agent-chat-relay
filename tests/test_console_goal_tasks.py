"""A goal's Workspace tasks on the Goals screen: listed, run under the goal, added to it."""

from __future__ import annotations

from datetime import date

from claude_discord.console import goal_tasks as gt
from tests.console_sessions import AUTH, WRITE
from tests.console_sessions import env as env
from tests.test_console_goals_api import setup
from tests.test_console_workspace import notes as workspace_notes

notes = workspace_notes

TODAY = date(2026, 12, 5)


def _entry(path: str, tasks: list[tuple[int, str, bool]], kind: str = "project") -> dict:
    return {
        "path": path,
        "name": path.rsplit("/", 1)[-1],
        "kind": kind,
        "file": "status.md" if kind == "project" else "single-actions.md",
        "revision": f"rev-{path}",
        "tasks": [{"line": n, "text": t, "done": d} for n, t, d in tasks],
    }


def test_open_tasks_come_deadline_first_then_in_the_goals_order():
    goal = {
        "projects": [{"path": "W/Site"}],
        "contexts": [{"path": "W"}],
        "context_projects": [{"path": "W/Ads"}],
    }
    entries = {
        "W/Site": _entry(
            "W/Site", [(5, "Write copy", False), (6, "Old", True), (7, "Fix 📅2026-12-01", False)]
        ),
        "W": _entry("W", [(2, "Call back 📅2026-12-10", False)], kind="context"),
        "W/Ads": _entry("W/Ads", [(3, "Plan ads", False)]),
    }
    threads = {("W/Site", "Write copy"): "t9"}
    out = gt.goal_tasks(goal, entries, threads, TODAY)
    assert out["open"] == 4
    assert [t["text"] for t in out["list"]] == [
        "Fix 📅2026-12-01",
        "Call back 📅2026-12-10",
        "Write copy",
        "Plan ads",
    ]
    fix, call, copy, _ = out["list"]
    assert fix["overdue"] is True and fix["due"] == "2026-12-01"
    assert call["overdue"] is False and call["revision"] == "rev-W"
    assert call["file"] == "single-actions.md"
    # The conversation already working on a task is one tap away.
    assert copy["thread"] == "t9" and fix["thread"] is None
    # New tasks go to what the goal links itself, not to what a context brought in.
    assert [t["path"] for t in out["targets"]] == ["W/Site", "W"]


def test_the_list_is_capped_but_the_count_is_not():
    goal = {"projects": [{"path": "P"}]}
    entries = {"P": _entry("P", [(n, f"task {n}", False) for n in range(1, 9)])}
    out = gt.goal_tasks(goal, entries, {}, TODAY)
    assert out["open"] == 8 and len(out["list"]) == gt.MAX_TASKS


def test_a_goal_without_workspace_links_has_no_tasks_and_no_targets():
    out = gt.goal_tasks({"projects": [{"path": "Gone"}]}, {}, {}, TODAY)
    assert out == {"open": 0, "list": [], "targets": []}


def test_threads_match_open_work_only():
    items = [
        {"id": "a", "workspace_path": "P", "title": "Do it", "bucket": "ai"},
        {"id": "b", "workspace_path": "P", "title": "Done one", "bucket": "done"},
        {"id": "c", "workspace_path": "P", "title": "Archived", "bucket": "ai", "archived": True},
        {"id": "d", "title": "No path", "bucket": "ai"},
    ]
    assert gt._threads(items) == {("P", "Do it"): "a"}


def test_stalled_means_an_active_goal_nobody_works_on():
    assert gt.stalled({"state": "active", "progress": {"level": "none"}}) is True
    assert gt.stalled({"state": "active", "progress": {"level": "low"}, "quiet": True}) is True
    assert gt.stalled({"state": "active", "progress": {"level": "good"}}) is False
    assert gt.stalled({"state": "paused", "progress": {"level": "none"}}) is False


def test_goal_tag_accepts_only_a_goal_id():
    assert gt.goal_tag("g0123abcd") == ["goal:g0123abcd"]
    for bad in (None, 3, "", "goal:g0123abcd", "g0123abc", "G0123ABCD", "g0123abcd\n", "../x"):
        assert gt.goal_tag(bad) == []


async def test_goals_list_their_tasks_and_where_new_ones_go(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    launch, hire = data["goals"]
    assert launch["tasks"]["open"] == 1
    (task,) = launch["tasks"]["list"]
    assert task["path"] == "Work/Client/Website" and "Ship it" in task["text"]
    assert task["thread"] is None
    assert [t["path"] for t in launch["tasks"]["targets"]] == ["Work/Client/Website"]
    assert hire["tasks"] == {"open": 0, "list": [], "targets": []}
    # Nothing has worked on either goal yet: both are offered a next move.
    assert launch["stalled"] is True and hire["stalled"] is True


async def test_a_task_run_from_a_goal_stays_under_it(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    launch, hire = data["goals"]
    (task,) = launch["tasks"]["list"]
    # Run it for the other goal on purpose: the tag, not the project, decides.
    payload = {
        "path": task["path"],
        "line": task["line"],
        "revision": task["revision"],
        "goal": hire["id"],
    }
    started = await env.client.post("/console/api/workspace/run", json=payload, headers=WRITE)
    assert started.status == 201
    item = (await started.json())["item"]
    assert f"goal:{hire['id']}" in item["tags"]
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert item["id"] in data["goals"][1]["items"]
    # The task now jumps to that conversation instead of starting another one.
    assert data["goals"][0]["tasks"]["list"][0]["thread"] == item["id"]


async def test_a_forged_goal_on_run_adds_no_tag(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    (task,) = data["goals"][0]["tasks"]["list"]
    payload = {"path": task["path"], "line": task["line"], "revision": task["revision"]}
    payload["goal"] = "none"
    started = await env.client.post("/console/api/workspace/run", json=payload, headers=WRITE)
    assert started.status == 201
    assert (await started.json())["item"]["tags"] == []


async def test_a_task_added_for_a_goal_lands_in_its_project(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    (target,) = data["goals"][0]["tasks"]["targets"]
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    before = status.read_text(encoding="utf-8")
    added = await env.client.post(
        "/console/api/workspace/tasks",
        headers=WRITE,
        json={"path": target["path"], "revision": target["revision"], "text": "Draft the FAQ"},
    )
    assert added.status == 200
    after = status.read_text(encoding="utf-8")
    # Exactly one line more, under 次のアクション.
    assert len(after.splitlines()) == len(before.splitlines()) + 1
    assert "## 次のアクション\n- [ ] Draft the FAQ\n" in after
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert data["goals"][0]["tasks"]["open"] == 2


def test_next_step_is_the_first_open_line_of_the_first_linked_project_with_one():
    goal = {
        "projects": [{"path": "W/Done"}, {"path": "W/Site"}, {"path": "W/Ads"}],
        "contexts": [{"path": "W"}],
    }
    entries = {
        "W/Done": _entry("W/Done", [(3, "Shipped", True)]),
        "W/Site": _entry(
            "W/Site", [(9, "Fix 📅2026-12-01", False), (5, "Write copy", False), (4, "Old", True)]
        ),
        "W/Ads": _entry("W/Ads", [(2, "Plan ads", False)]),
        "W": _entry("W", [(1, "Call back", False)], kind="context"),
    }
    # File order, not deadline order: status.md's next action is the line written first.
    assert gt.next_step(goal, entries) == {
        "path": "W/Site",
        "name": "Site",
        "text": "Write copy",
        "line": 5,
    }
    # A context's single actions are not a project's next action.
    assert gt.next_step({"projects": [], "contexts": [{"path": "W"}]}, entries) is None
    assert gt.next_step({"projects": [{"path": "W/Done"}]}, entries) is None
