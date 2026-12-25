"""Goals that need the person now: the rules, the cards and the loop (ADR-0051)."""

import json
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiohttp import web

from claude_discord.console import goal_attention as ga
from claude_discord.console.workspace import Workspace
from tests.panel_clients import page_repo
from tests.test_console_boards import API, AUTH, WRITE, preview
from tests.test_console_boards import console as board_console
from tests.test_console_goals_api import notes as vault_notes
from tests.test_console_goals_api import setup

console = board_console
repo = page_repo
notes = vault_notes
URL = API + "/pages/goals-preview"
TODAY = date(2027, 3, 10)
STATUS = """---
status: active
---

## マイルストーン

| Milestone | Due | Status |
|---|---|---|
| Go live | 2020-02-01 | planned |

## 次のアクション

- [ ] Order the photos
"""


def kinds(signals):
    return [s["kind"] for s in signals]


def goal(**fields):
    base = dict(
        state="active",
        done_when="Ten people use it",
        due="2027-12-31",
        metrics=[],
        projects=[],
        tasks={"open": 1, "list": [{"text": "Draft", "due": None, "overdue": False}]},
        stalled=False,
    )
    return {**base, **fields}


def item(n, *, tags=(), status="running", days=0, **fields):
    at = datetime(2027, 3, 10, 12, tzinfo=UTC) - timedelta(days=days)
    return dict(
        id=f"t{n}",
        thread_id=str(n),
        title=f"Conversation {n}",
        tags=list(tags),
        status=status,
        bucket="done" if status == "done" else "me",
        last_activity_at=at.isoformat(),
        **fields,
    )


def test_a_goal_on_track_says_nothing():
    assert ga.note_goal(goal(), TODAY) == []
    paused = goal(state="paused", due="2020-01-01", done_when=None)
    assert ga.note_goal(paused, TODAY) == []


def test_what_passed_a_date_comes_first():
    late = {"text": "Call the printer", "due": "2027-03-01", "overdue": True}
    found = ga.note_goal(
        goal(
            due="2027-03-09",
            done_when=None,
            stalled=True,
            projects=[
                {"name": "Shop", "milestones": {"next": {"name": "Open", "date": "2027-03-05"}}}
            ],
            tasks={"open": 1, "list": [late]},
        ),
        TODAY,
    )
    assert kinds(found) == [
        "goal_overdue",
        "milestone_overdue",
        "task_overdue",
        "idle",
        "no_done_when",
    ]
    assert found[1]["name"] == "Shop · Open" and found[1]["days"] == 5


def test_missing_parts_are_named():
    found = ga.note_goal(
        goal(due=None, metrics=[{"text": "Orders ? / 10"}], tasks={"open": 0, "list": []}), TODAY
    )
    assert kinds(found) == ["no_next", "metric_unknown", "no_date"]
    measured = ga.note_goal(goal(metrics=[{"text": "Orders ? / 10"}]), TODAY, measured=True)
    assert measured == []


def test_a_goal_someone_works_on_has_not_stopped():
    stopped = goal(stalled=True, focus="The shop")
    assert kinds(ga.note_goal(stopped, TODAY)) == ["focus_idle"]
    assert ga.note_goal(stopped, TODAY, items=[item(1)]) == []
    ended = item(1, status="done")
    assert ga.note_goal(stopped, TODAY, items=[ended]) == []
    long_ago = item(1, status="done", days=ga.QUIET_DAYS)
    assert kinds(ga.note_goal(stopped, TODAY, items=[long_ago])) == ["focus_idle"]


def test_a_console_goal_follows_its_conversations():
    row = {"title": "Move house", "done_when": "Keys handed over"}
    tag = ["target:a"]
    assert kinds(ga.console_goal("a", row, [], TODAY)) == ["not_started"]
    assert ga.console_goal("a", row, [item(1, tags=tag)], TODAY) == []
    done = item(1, tags=tag, status="done")
    assert kinds(ga.console_goal("a", row, [done], TODAY)) == ["all_finished"]
    quiet = item(2, tags=tag, status="idle", days=20)
    assert ga.console_goal("a", row, [done, quiet], TODAY) == []  # one ended today
    done = item(1, tags=tag, status="done", days=30)
    found = ga.console_goal("a", row, [done, quiet], TODAY)
    assert kinds(found) == ["idle"] and found[0]["thread"] == "t2"
    child = item(3, parent_id="t2")
    assert ga.console_goal("a", row, [quiet, child], TODAY) == []
    late = ga.console_goal("a", {**row, "due": "2027-03-01"}, [item(1, tags=tag)], TODAY)
    assert kinds(late) == ["goal_overdue"]
    assert ga.console_goal("a", {**row, "complete": True}, [done], TODAY) == []


def test_later_holds_until_the_facts_change():
    def rows(due):
        return [dict(key="p:a", title="Shop", signals=ga.note_goal(goal(due=due), TODAY))]

    first = ga.choose(rows("2027-03-01"), {}, TODAY)
    later = ga.with_later({}, "p:a", first[0]["facts"], TODAY)
    assert ga.choose(rows("2027-03-01"), later, TODAY) == []
    assert ga.choose(rows("2027-03-02"), later, TODAY)
    # A day passing alone is no news; the end of the wait is.
    next_day = TODAY + timedelta(days=1)
    same = [dict(key="p:a", signals=ga.note_goal(goal(due="2027-03-01"), next_day))]
    assert ga.choose(same, later, next_day) == []
    after = TODAY + timedelta(days=ga.LATER_DAYS)
    assert ga.choose(rows("2027-03-01"), later, after)
    assert "p:a" not in ga.with_later(later, "p:b", "[]", after)


def test_focus_breaks_ties_and_order_is_kept():
    def row(key, **fields):
        return dict(key=key, signals=[ga.signal("idle")], **fields)

    picked = ga.choose([row("a"), row("b"), row("c", focus="x")], {}, TODAY)
    assert [r["key"] for r in picked] == ["c", "a", "b"]


def reader(console):
    async def read(path=URL + "/board"):
        response = await console.get(path + "?lang=en", headers=AUTH)
        assert response.status == 200, await response.text()
        board = (await response.json())["board"]
        section = next((s for s in board["sections"] if s["id"] == "attention"), None)
        actions = {a["id"]: a for a in board.get("actions", [])}
        nodes = section["widgets"][1]["nodes"] if section and len(section["widgets"]) > 1 else []
        return SimpleNamespace(section=section, actions=actions, nodes=nodes)

    async def send(action, values=None, status=200):
        body = dict(id=action["id"], token=action["token"], values=values or {})
        response = await console.post(URL + "/actions?lang=en", headers=WRITE, json=body)
        assert response.status == status, await response.text()
        return await response.json()

    return read, send


async def test_the_loop_without_a_workspace(console, monkeypatch):
    server = console.console_server
    server.workspace = Workspace(None)
    server.goal_ask = AsyncMock()
    start = AsyncMock(return_value=web.json_response({"item": {"thread_id": "42"}}, status=201))
    monkeypatch.setattr(server, "_start_guarded", start)
    await preview(console, False)
    board: list[dict] = []
    monkeypatch.setattr(server, "_board_items", AsyncMock(side_effect=lambda: board))
    read, send = reader(console)
    home = API + "/goals/attention"
    assert (await console.get(home)).status == 401
    assert (await read(home)).section is None

    # 1. Set a goal. It asks for a first step by itself, on both screens.
    await send((await read()).actions["local-add"], dict(title="Move", done_when="Keys returned"))
    node = (await read()).nodes[0]
    assert node["title"] == "Move" and "Nothing has been started" in node["sub"]
    assert (await read(home)).nodes == [node]

    # 2. Start from the card of the home: the conversation belongs to the goal.
    shown = await read(home)
    assert set(shown.actions) == set(node["actions"])
    await send(shown.actions[node["actions"][0]])
    saved = await server.work_repo.get(start.await_args.args[0])
    today = datetime.now(UTC).isoformat()
    thread = dict(
        id="t42", thread_id="42", title="Find a van", tags=saved.tags, last_activity_at=today
    )
    board[:] = [dict(thread, status="running", running=True, bucket="ai")]
    working = await read()
    assert working.nodes == [] and "Nothing needs you" in working.section["widgets"][0]["text"]

    # 3-4. It ends: the goal says so, never that the goal is reached.
    board[:] = [dict(thread, status="done", bucket="done")]
    ended = await read()
    assert "finished" in ended.nodes[0]["sub"]
    go, achieved, later = ended.nodes[0]["actions"]
    assert ended.actions[go]["label"] == "Plan the next step with AI"

    # 6. The next conversation knows what the first was about.
    await send(ended.actions[go])
    assert "- Find a van" in start.await_args.kwargs.get("note", "") or (
        "- Find a van" in (await server.work_repo.get(start.await_args.args[0])).note
    )

    # Later: gone from both screens, back when something changes.
    await send(ended.actions[later])
    assert (await read()).nodes == [] and (await read(home)).nodes == []
    board.append(dict(thread, id="t43", thread_id="43", status="done", bucket="done"))
    assert (await read()).nodes

    # Only the person marks it achieved.
    await send((await read()).actions[achieved])
    assert (await read()).section is None
    server.goal_ask.assert_not_called()


async def test_a_passed_date_of_a_console_goal(console, monkeypatch):
    server = console.console_server
    server.workspace = Workspace(None)
    server.goal_ask = None
    await preview(console, False)
    read, send = reader(console)
    values = dict(title="Exam", done_when="Passed", due="soon")
    await send((await read()).actions["local-add"], values, 400)
    await send((await read()).actions["local-add"], values | {"due": "2020-01-31"})
    shown = await read()
    node = shown.nodes[0]
    assert node["tone"] == "attention" and "2020-01-31" in node["sub"]
    edit = shown.actions[node["actions"][0]]
    assert {f["id"]: f["initial"] for f in edit["form"]}["due"] == "2020-01-31"
    await send(edit, values | {"due": "2099-01-31"})
    assert "Nothing has been started" in (await read()).nodes[0]["sub"]


async def test_the_loop_with_notes(console, notes, tmp_path, monkeypatch):
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
    server.goal_ask = AsyncMock()
    await preview(console, False)
    focus = notes / "02_Contexts/Work/focus.md"
    focus.write_text(focus.read_text().replace("2026-12-20", "2099-12-20"))
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    status.write_text(STATUS)
    read, send = reader(console)
    shown = await read()
    node = next(n for n in shown.nodes if n["title"] == "Launch the website")
    assert "Go live" in node["sub"] and "2020-02-01" in node["sub"]
    go, detail, later = node["actions"]
    assert shown.actions[go]["confirm"] and detail.startswith("detail/")
    assert later in (await read(API + "/goals/attention")).actions
    server.goal_ask.assert_not_called()

    # An update to its records that has not arrived is named, so nobody writes it twice.
    path = "02_Contexts/Work/Client/Website/status.md"
    queue = {path: {"state": "waiting", "since": "2027-01-01T00:00:00Z", "commit": "0" * 40}}
    monkeypatch.setattr(server.note_delivery, "pending", lambda root: queue)
    shown = await read()
    assert "1 waiting to be saved" in shown.section["widgets"][0]["text"]
    node = next(n for n in shown.nodes if n["title"] == "Launch the website")
    assert "1 update(s) to its records are not in the notes yet" in node["sub"]
    queue.clear()

    # A conversation started from the task ends: one tap checks it off, without AI.
    status.write_text(status.read_text().replace("2020-02-01", "2099-02-01"))
    now = datetime.now(UTC).isoformat()
    thread = dict(
        id="t42",
        thread_id="42",
        title="Order the photos",
        tags=[],
        status="done",
        bucket="done",
        workspace_path="Work/Client/Website",
        workspace_source="pinned",
        last_activity_at=now,
        created_at=now,
    )
    monkeypatch.setattr(server, "_board_items", AsyncMock(return_value=[thread]))
    server.providers.providers["goals-preview"].mismatches = None
    shown = await read()
    node = next(n for n in shown.nodes if n["title"] == "Launch the website")
    assert "Order the photos" in node["sub"], json.dumps(node)
    await send(shown.actions[node["actions"][0]])
    assert "- [x] Order the photos" in status.read_text()
    node = next((n for n in (await read()).nodes if n["title"] == "Launch the website"), None)
    assert node is None or "Order the photos" not in node["sub"]
