"""Checks for role-aware Workspace runs and secretary deadline groups."""

from datetime import date

import pytest

from claude_discord.console import goal_tasks as gt
from tests.test_console_conversations import AUTH, WRITE
from tests.test_console_conversations import env as conversation_env
from tests.test_console_goals_api import setup
from tests.test_console_workspace import notes as workspace_notes

env = conversation_env
notes = workspace_notes


@pytest.mark.parametrize(("marker", "role"), [("🤖⏳🧑", "owner"), ("🤖⏳", "waiting")])
async def test_run_uses_stored_role_and_preserves_checkbox(
    env, notes, tmp_path, monkeypatch, marker, role
):
    setup(env, notes, tmp_path, monkeypatch)
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    status.write_text(status.read_text().replace("🤖", marker))

    async def task_row():
        data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
        return data["goals"][0]["tasks"]["list"][0]

    task = await task_row()
    payload = {k: task[k] for k in ("path", "revision", "line")}
    response = await env.client.post(
        "/console/api/workspace/run", json={**payload, "role": "ai"}, headers=WRITE
    )
    assert response.status == 201
    item = (await response.json())["item"]
    assert task["text"] not in (item["title"], item["note"])
    assert "Do not execute, change, send or mark done" in item["note"]
    assert ("follow-up" in item["note"]) == (role == "waiting")
    assert (await task_row())["thread"] == item["id"]
    assert task["role"] == role
    await env.console.work_repo.update(item["id"], {"state": "done"})
    board = await env.client.get("/console/api/board", headers=AUTH)
    assert board.status == 200
    assert not env.console.workspace.entry(task["path"])["tasks"][0]["done"]


def test_secretary_gets_every_window_even_after_five_overdue():
    dates = ["2026-01-01"] * 5 + ["2026-01-10", "2026-01-11", "2026-01-17", "2026-01-18", None]
    tasks = [
        {"line": i, "text": f"Task {i}" + (f" 📅{day}" if day else "")}
        for i, day in enumerate(dates)
    ]
    goal = {"projects": [{"path": "P"}]}
    gt.attach([goal], [{"path": "P", "tasks": tasks}], [], date(2026, 1, 10))
    assert [t["window"] for t in goal["tasks"]["list"]] == ["overdue"] * 5 + [
        "today",
        "week",
        "week",
        "later",
        "later",
    ]


def test_secretary_uses_the_goal_checkpoint_order():
    goal = {
        "projects": [
            {"path": "A"},
            {"path": "B", "name": "B", "milestones": {"next": {"date": "2026-01-12"}}},
        ]
    }
    entries = [
        {
            "path": "A",
            "tasks": [{"line": 1, "text": "Other"}, {"line": 2, "text": "Due 📅2026-01-11"}],
        },
        {"path": "B", "tasks": [{"line": 1, "text": "🤖 Run"}, {"line": 2, "text": "🧑 Prepare"}]},
    ]
    gt.attach([goal], entries, [], date(2026, 1, 10))
    assert [row["text"] for row in goal["tasks"]["list"]] == [
        "Due 📅2026-01-11",
        "🧑 Prepare",
        "🤖 Run",
        "Other",
    ]
