"""The optional goal cycle uses the real Console routes and a fake session host."""

import pytest

from claude_code_core import sqlite_pool
from tests.test_console_conversations import AUTH, WRITE, _settle
from tests.test_console_conversations import env as console_env
from tests.test_console_goal_tree_api import TREE, preview
from tests.test_console_goals_api import setup
from tests.test_console_workspace import notes as vault_notes

env = console_env
notes = vault_notes
URL = TREE + "/cycle"


@pytest.fixture(autouse=True)
async def cleanup():
    yield
    await sqlite_pool.close_all()


async def test_cycle_inactive_by_default_and_requires_consent(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch, False)
    assert (await env.client.post(URL, headers=WRITE, json={})).status == 404
    preview(monkeypatch)
    assert (await env.client.post(URL, headers=AUTH, json={})).status == 403
    await env.console.goal_cycle.tick()
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert not data["cycles"]
    for node in ["f:Work", data["roots"][1], "p:missing"]:
        response = await env.client.post(URL, headers=WRITE, json={"node": node, "on": True})
        assert response.status in (400, 409)
    assert not env.runs


async def test_cycle_runs_once_then_respects_pause_changes_and_stop(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    cycle = env.console.goal_cycle
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    node = next(n for n in data["nodes"].values() if n["title"] == "Launch the website")
    body = {"node": node["id"], "on": True, "revision": node["cycle_revision"]}

    async def change(**kwargs):
        return await env.client.post(URL, headers=WRITE, json=body | kwargs)

    assert (await change(revision="stale")).status == 409
    assert (await change()).status == 200
    preview(monkeypatch, False)
    await cycle.tick()
    assert not env.runs
    preview(monkeypatch)
    await cycle.tick()
    await _settle(env.host)
    [run] = env.runs
    assert "[GOAL CYCLE]" in run.prompt
    assert "the client signs off" in run.prompt
    assert "Work/Client/Website" in run.prompt
    assert "decision" in run.prompt
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    item = data["checks"][node["id"]]
    assert data["cycles"][node["id"]]["status"] == "started"
    await cycle.tick()
    await env.console.work_repo.update(item["id"], {"state": "done"})
    await cycle.tick()
    assert len(env.runs) == 1
    path = notes / "02_Contexts/Work/focus.md"
    path.write_text(path.read_text().replace("the client signs off", "something else"))
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert data["cycles"][node["id"]]["status"] == "changed"
    assert (await change(on=False)).status == 200
    assert not (await (await env.client.get(TREE, headers=AUTH)).json())["cycles"]


@pytest.mark.parametrize("route", ["check", "refresh"])
@pytest.mark.parametrize("scope", [None, "f:Work/Client/Website"])
async def test_manual_review_blocks_the_scheduled_run(
    env, notes, tmp_path, monkeypatch, scope, route
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    goal = next(n for n in data["nodes"].values() if n.get("cycle_revision"))
    consent = {"node": goal["id"], "on": True, "revision": goal["cycle_revision"]}
    assert (await env.client.post(URL, headers=WRITE, json=consent)).status == 200
    response = await env.client.post(TREE + "/" + route, headers=WRITE, json={"node": scope})
    assert response.status == 201
    await _settle(env.host)
    await env.console.goal_cycle.tick()
    assert len(env.runs) == 1
    if route == "refresh":
        return
    assert "ONE decision at a time" in env.runs[0].prompt
    assert "Never equate 100%" in env.runs[0].prompt


async def test_scope_change_before_first_run_requires_new_consent(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    goal = next(n for n in data["nodes"].values() if n.get("cycle_revision"))
    consent = {"node": goal["id"], "on": True, "revision": goal["cycle_revision"]}
    assert (await env.client.post(URL, headers=WRITE, json=consent)).status == 200
    path = notes / "02_Contexts/Work/focus.md"
    before = path.read_text()
    path.write_text(before.replace("the client signs off", "new criterion"))
    await env.console.goal_cycle.tick()
    path.write_text(before)
    after = await (await env.client.get(TREE, headers=AUTH)).json()
    assert after["cycles"][goal["id"]]["status"] == "changed"
    assert not env.runs


async def test_a_goal_card_delivers_record_and_resume_instructions(
    env, notes, tmp_path, monkeypatch
):
    from tests.test_console_secretary import DecisionRequestRepository, _good, _start, parse_request

    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    decisions = DecisionRequestRepository(str(tmp_path / "sessions.db"))
    env.console.api.decision_repo = decisions
    item = await _start(env)
    thread = int(item[1:])
    spec = parse_request(_good(key="go"), kind="waiting")
    stored = await decisions.put(thread, spec, origin="mark", source_thread_id=thread)
    response = await env.client.post(
        f"/console/api/items/{item}/reply",
        headers=WRITE,
        json={"text": "A", "request_id": stored.id, "goal_reply": True},
    )
    assert response.status < 300
    await _settle(env.host)
    assert "[GOAL DECISION]" in env.runs[-1].prompt
    assert "[CARD CLOSED]" in env.runs[-1].prompt
