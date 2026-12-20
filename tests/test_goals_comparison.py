"""Exercise Goals routes against one synthetic Console, including signed writes."""

import asyncio
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import web

from tests.panel_clients import page_repo
from tests.test_console_boards import API, AUTH, WRITE, preview
from tests.test_console_boards import console as board_console
from tests.test_console_goals_api import notes as vault_notes
from tests.test_console_goals_api import setup

console = board_console
repo = page_repo
notes = vault_notes
URL = API + "/pages/goals-preview"


class Comparison:
    def __init__(self, client):
        self.client = client
        self.routes = client.console_server.providers.routes

    async def read(self, path=URL + "/board"):
        response = await self.client.get(path, headers=AUTH)
        assert response.status == 200, await response.text()
        return await response.json()

    async def board(self):
        board = (await self.read())["board"]
        assert board["state"] == "ready", board
        return board

    async def send(self, source, key, status=200, **values):
        actions = source.get("panel", source)["actions"]
        action = next(a for a in actions if a["id"] == key)
        body = dict(id=key, token=action["token"], scope=source.get("scope", ""), values=values)
        response = await self.client.post(URL + "/actions", headers=WRITE, json=body)
        assert response.status == status, await response.text()
        return await response.json()

    async def detail(self, node):
        return await self.send(await self.board(), "detail/" + node)


@pytest.fixture
async def pair(console, notes, tmp_path, monkeypatch):
    server = console.console_server
    server.api.decision_repo = server.api.wait_repo = server.api.situation_repo = None
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
    note = notes / "02_Contexts/Work/focus.md"
    note.write_text(
        note.read_text()
        .replace(
            "- see [[02_Contexts/Work/Client/Website/status|website]]",
            "- **Projects**: [[02_Contexts/Work/Client/Website/status|website]]",
        )
        .replace(
            "### 1️⃣ Launch the website",
            "### 1️⃣ Launch the website\n- **指標**: Pages 6 / 10 (prev 4)\n- **Dashboard**: [Launch](https://example.org/demo)",
        )
    )
    response = await console.post(
        API + "/items",
        headers=WRITE,
        json=dict(title="Design draft", workspace_path="Work/Client/Website"),
    )
    assert response.status == 201
    await preview(console, False)
    return Comparison(console)


async def test_tasks(pair, monkeypatch):
    legacy = (await pair.read(API + "/goals"))["goals"][0]
    key = "p:" + legacy["id"]
    panel = await pair.detail(key)
    task = legacy["tasks"]["list"][0]
    assert task["text"] in str(panel["panel"])
    calls = []

    async def run(request):
        calls.append(await request.json())
        return web.json_response(dict(item={"thread_id": "123"}))

    monkeypatch.setattr(pair.routes.workspace, "run", run)
    result = await pair.send(panel, "run0")
    assert result["effects"][-1]["target"] == "123"
    assert calls == [
        dict(path=task["path"], line=task["line"], revision=task["revision"], goal=legacy["id"])
    ]
    await pair.send(panel, "task", path=task["path"], text="Review mockup")
    await pair.send(panel, "done0", status=409)
    updated = (await pair.read(API + "/goals"))["goals"][0]["tasks"]["list"]
    assert {task["text"], "Review mockup"} <= {t["text"] for t in updated}
    index = next(i for i, row in enumerate(updated) if row["text"] == task["text"])
    await pair.send(await pair.detail(key), f"done{index}")
    remaining = (await pair.read(API + "/goals"))["goals"][0]["tasks"]["list"]
    assert task["text"] not in [t["text"] for t in remaining]


async def test_scopes(pair, monkeypatch):
    board = await pair.board()
    node = "f:Work/Client"
    panel = await pair.detail(node)
    calls = []

    async def start(request):
        calls.append(await request.json())
        return web.json_response(dict(item={"thread_id": "123"}))

    for route in (pair.routes.tree.check, pair.routes.tree.refresh):
        monkeypatch.setattr(route, "start", start)
    for source, scope in ((panel, node), (board, None)):
        assert (await pair.send(source, "warnings"))["effects"][0]["type"] == "panel"
        confirm = (await pair.send(source, "check"))["effects"][0]
        assert confirm["type"] == "confirm"
        before = len(calls)
        follow = {"actions": [confirm["action"]]}
        await pair.send(follow, "follow")
        await pair.send(follow, "follow", status=409)
        refresh = next(a for a in source.get("panel", source)["actions"] if a["id"] == "refresh")
        if scope is None:
            assert "confirm" not in refresh
            assert "Reconcile all goals" in refresh["label"]
            sections = {s["id"]: s for s in board["sections"]}
            assert not sections["report"].get("fold")
            assert any(w.get("actions") == ["refresh"] for w in sections["report"]["widgets"])
            assert "refresh" not in str(sections["summary"]["widgets"])
        else:
            assert refresh["confirm"]
        await pair.send(source, "refresh")
        assert [c["node"] for c in calls[before:]] == [scope, scope]
        assert "🔍" in calls[-2]["title"] and "🔄" in calls[-1]["title"]


async def test_edit_and_order(pair):
    async def goals():
        return (await pair.read(API + "/goals"))["goals"]

    first, second = await goals()
    key = "p:" + first["id"]
    await pair.send(await pair.detail(key), "move1")
    assert [g["title"] for g in await goals()] == [second["title"], first["title"]]
    await pair.send(await pair.detail(key), "paused")
    assert (await goals())[1]["state"] == "paused"
    await pair.send(await pair.detail(key), "active")
    assert (await goals())[1]["state"] == "active"
    path = first["projects"][0]["path"]
    await pair.send(await pair.detail(key), "unlink", project=path)
    assert not (await goals())[1]["projects"]
    await pair.send(await pair.detail(key), "link", project=path)
    assert (await goals())[1]["projects"][0]["path"] == path


@pytest.mark.skipif(
    not os.getenv("GOALS_COMPARE"), reason="Set GOALS_COMPARE to a screenshot directory"
)
@pytest.mark.parametrize(
    "mode",
    [
        "tree",
        "dashboard",
        "setup",
        "empty",
        "limit",
        "archive",
        "threads",
        "branches",
        "header",
        "structure",
        "tasks",
    ],
)
@pytest.mark.parametrize("device,width,height", [("desktop", 1440, 1000), ("phone", 390, 844)])
async def test_browser(pair, notes, mode, monkeypatch, device, width, height):
    from claude_discord.backend_settings import BackendSettings
    from claude_discord.console import commands, goals

    monkeypatch.setenv(
        "CCDB_CONSOLE_GOAL_TREE", "1" if mode in ("tree", "archive", "structure") else "0"
    )
    path = "02_Contexts/Work/focus.md"
    server = pair.client.console_server
    # A browser also loads the command defaults. Keep model discovery local to the fixture.
    components = server.api.components
    components.backend_settings = BackendSettings(
        components.backend_settings.repo,
        env_backend="claude",
        env_model_for_claude="",
        env_model_for_codex="",
    )
    monkeypatch.setattr(commands, "claude_model_choices", AsyncMock(return_value=[]))
    captured = []

    async def intercept(item_id, *args):
        captured.append(await server.work_repo.get(item_id))
        return web.json_response({"item": {}}, status=201)

    start = AsyncMock(side_effect=intercept)
    monkeypatch.setattr(server, "_start_guarded", start)
    if mode == "structure":
        focus = notes / path
        focus.write_text(
            focus.read_text().replace(
                "[[02_Contexts/Work/Client/Website/status|website]]", "Work/Client"
            )
        )
    if mode == "tasks":
        file = notes / "02_Contexts/Work/Client/Website/status.md"
        many = "\n".join("- [ ] " + "長いタスク" * 16 + str(i) for i in range(6))
        file.write_text(file.read_text().replace("- [x] Old task", many + "\n- [x] Old task"))
    if mode == "branches":
        project = notes / "02_Contexts/Work/Client/Support"
        project.mkdir()
        (project / "status.md").write_text("# Support\n")
        read = server._board_items

        async def branches():
            rows = await read()
            return [
                {
                    **rows[0],
                    "id": f"t{i}",
                    "thread_id": str(i),
                    "title": title,
                    "workspace_path": target,
                    "bucket": "idle",
                    "running": False,
                    "status": "idle",
                }
                for i, (target, title) in enumerate(
                    [
                        ("Work/Client/Website", "Prepare release"),
                        ("Work/Client/Support", "Customer feedback"),
                        (None, "Random question"),
                    ],
                    1,
                )
            ]

        monkeypatch.setattr(server, "_board_items", branches)
    if mode == "threads":
        read = server._board_items

        async def family():
            rows = await read()
            return [
                {
                    **rows[0],
                    "id": f"t{i}",
                    "thread_id": str(i),
                    "title": title,
                    "parent_id": "t1" if i == 2 else None,
                    "status": "done" if i == 3 else "idle",
                    "bucket": "done" if i == 3 else "idle",
                    "running": False,
                }
                for i, title in enumerate(["Prepare release", "Review copy", "Old draft"], 1)
            ]

        monkeypatch.setattr(server, "_board_items", family)
    if mode == "archive":
        directory = notes / "02_Contexts/Work/Client/_archive/Survey"
        directory.mkdir(parents=True)
        (directory / "status.md").write_text("# Survey\n")
        read = server._board_items

        async def archived_items():
            rows = await read()
            return rows + [
                {
                    **rows[0],
                    "id": f"t{i}",
                    "thread_id": str(i),
                    "title": f"Survey {i}",
                    "workspace_path": "Work/Client/Survey",
                    "workspace_source": "recorded",
                    "status": "idle",
                    "bucket": "idle",
                    "running": False,
                }
                for i in (5, 6)
            ]

        monkeypatch.setattr(server, "_board_items", archived_items)
    if mode == "setup":
        monkeypatch.setenv("XDG_CONFIG_HOME", str(notes / "empty-config"))
    if mode == "empty":
        (notes / path).write_text("# Focus\n\n## Goals\n")
    if mode == "limit":
        goals.save_config(path, 2)
    monkeypatch.setattr(pair.client.console_server, "_files_dir", lambda: notes.parent / "uploads")

    asks = []

    async def ask(request):
        body = await request.json()
        assert len(body["files"]) == 1 and body["files"][0].endswith(".png")
        assert body["goal_tree"] and body["path"] == path
        assert body["revision"]
        asks.append(body)
        return web.json_response({"item": {}})

    monkeypatch.setattr(pair.routes.ask, "ask", ask)
    if mode in ("dashboard", "tree"):
        original_id = (await pair.read(API + "/goals"))["goals"][0]["id"]
    proc = await asyncio.create_subprocess_exec(
        "node",
        str(Path(__file__).with_name("goals_comparison.cjs")),
        str(pair.client.make_url("/")),
        mode,
        device,
        str(width),
        str(height),
    )
    assert await proc.wait() == 0
    if mode == "tree":
        assert [a.get("pillar") for a in asks] == [original_id, None]
    if mode in ("dashboard", "tree"):
        start.assert_awaited_once()
        item = captured[0]
        assert (item.title, item.note) == ("Record a demo", "Portrait")
        assert item.workspace_path == "Work/Client/Website"
        assert list(item.tags) == ["goal:" + original_id]
        final = (await pair.read(API + "/goals"))["goals"][0]
        assert final["title"] == "Concurrent winner"
        assert list((await server.work_repo.get(item.id)).tags) == ["goal:" + final["id"]]
    else:
        start.assert_not_awaited()


@pytest.mark.parametrize("archived", [False, True])
async def test_lost_thread(pair, notes, monkeypatch, archived):
    source = "Work/Client/Survey" if archived else "Old/Website"
    if archived:
        directory = notes / "02_Contexts/Work/Client/_archive/Survey"
        directory.mkdir(parents=True)
        (directory / "status.md").write_text("# Survey\n")
    server = pair.client.console_server
    read = server._board_items
    item = (await read())[0]
    await server.work_repo.update(
        item["id"], dict(workspace_path=source, workspace_source="recorded")
    )

    async def threaded():
        return [{**row, "thread_id": "123"} for row in await read()]

    monkeypatch.setattr(server, "_board_items", threaded)
    panel = await pair.detail("lost0")
    actions = {a["id"]: a for a in panel["panel"]["actions"]}
    assert source in str(panel)
    if archived:
        assert "rebind" not in actions
        assert actions["finish-one0"]["ids"] == ["123"]
        assert actions["open0"]["target"] == "123"
        assert actions["finish0"]["kind"] == "finish"
        assert actions["finish0"]["ids"] == ["123"]
    else:
        assert "finish0" not in actions
        target = "Work/Client/Website"
        assert actions["rebind"]["form"][0]["initial"] == target
        changed = await pair.send(panel, "rebind", to=target)
        assert (await read())[0]["workspace_path"] == target
        undo = {"actions": [changed["effects"][1]["undo"]]}
        await pair.send(undo, "follow")
        assert (await read())[0]["workspace_path"] == source
        await pair.send(undo, "follow", status=409)


async def test_placement_conflict(pair, notes):
    node = "f:Work/Client"
    file = notes / "02_Contexts/Work/Client/AGENTS.md"
    source = file.read_text()
    panel = await pair.detail(node)
    changed = await pair.send(panel, "place", value="Top")
    assert "goal: top" in file.read_text()
    await pair.send(panel, "place", value="Exclude", status=409)
    assert "goal: top" in file.read_text()
    await pair.send({"actions": [changed["effects"][1]["undo"]]}, "follow")
    assert file.read_text().strip() == source.strip()
    panel = await pair.detail(node)
    file.write_text(source + "Concurrent change\n")
    failed = await pair.send(panel, "place", value="Exclude", status=409)
    assert "effects" not in failed
    assert file.read_text() == source + "Concurrent change\n"


async def test_metrics(pair):
    board = await pair.board()
    sections = {s["id"]: s["widgets"] for s in board["sections"]}
    rates = [w for w in sections["summary"] if w["type"] == "stat"]
    assert len(rates) == 2
    tree = await pair.read(API + "/goals/tree")
    for rate in rates:
        days = next(d for d in ("7", "30") if d in rate["label"])
        raw = tree["focus_rate"][days]
        assert rate["hint"] == f"{raw['linked']} / {raw['total']}"
    launch = sections["tree"][0]["nodes"][0]
    cells = launch["cells"]
    assert any(
        c.get("label") == "Pages" and c["value"] == "6" and c["target"] == "10" for c in cells
    )
    assert any(c.get("done") == 1 and c["total"] == 2 for c in cells)
    assert any(c.get("type") == "tally" for c in cells)
    assert any("30d" in str(c) and "7d" in str(c) for c in cells)
    assert "the client signs off" in str(await pair.detail(launch["id"]))
    assert any("All 7d" in str(c) for c in cells)


async def test_placement_languages(pair):
    item = (await pair.client.console_server._board_items())[0]["id"]
    for lang, title, auto, none, reason in [
        ("ja", "🧭 目標", "自動", "目標なし", "プロジェクトから"),
        ("en", "🧭 Goals", "Automatic", "No goal", "from the project"),
        ("ja", "🧭 目標", "自動", "目標なし", "プロジェクトから"),
    ]:
        data = await pair.read(API + "/board?lang=" + lang)
        page = next(p for p in data["pages"] if p["slug"] == "goals-preview")
        assert page["title"] == title
        assert page["targets"]["unlinked"] == auto
        assert page["targets"]["none"] == none
        assert page["placements"][item]["reason"] == reason


async def test_placement_tags(pair):
    server = pair.client.console_server
    item = (await server._board_items())[0]["id"]
    page = next(p for p in await server._page_list() if p["slug"] == "goals-preview")
    placement = page["placements"][item]
    first, second = (await pair.read(API + "/goals"))["goals"]
    assert placement["node"] == "p:" + first["id"]
    body = dict(item=item, node="p:" + second["id"], token=placement["token"])
    for status in (200, 409):
        response = await pair.client.post(URL + "/place", headers=WRITE, json=body)
        assert response.status == status, await response.text()
    assert (await server._board_items())[0]["tags"] == ["goal:" + second["id"]]

    # Explicitly opting out must override automatic project assignment.
    for target, expected in [("none", ["goal:none"]), ("unlinked", [])]:
        page = next(p for p in await server._page_list() if p["slug"] == "goals-preview")
        body.update(node=target, token=page["placements"][item]["token"])
        assert (await pair.client.post(URL + "/place", headers=WRITE, json=body)).status == 200
        assert (await server._board_items())[0]["tags"] == expected
        page = next(p for p in await server._page_list() if p["slug"] == "goals-preview")
        assert page["placements"][item]["node"] == ("none" if expected else "p:" + first["id"])
        assert page["placements"][item].get("jump") == ("unlinked" if expected else None)


async def test_running_task_opens_thread(pair, monkeypatch):
    server = pair.client.console_server
    read = server._board_items
    first = (await pair.read(API + "/goals"))["goals"][0]
    task = first["tasks"]["list"][0]

    async def running():
        return [
            {
                **row,
                "title": task["text"],
                "thread_id": "123",
                "running": True,
                "status": "running",
                "bucket": "ai",
            }
            for row in await read()
        ]

    monkeypatch.setattr(server, "_board_items", running)
    panel = await pair.detail("p:" + first["id"])
    run = next(a for a in panel["panel"]["actions"] if a["id"] == "run0")
    assert run["kind"] == "thread" and run["target"] == "123"
    tree = next(s for s in (await pair.board())["sections"] if s["id"] == "tree")
    node = tree["widgets"][0]["nodes"][0]
    assert node["keep"] and node["children"][0]["keep"]
    assert node["detail"][0]["widgets"][-1]["ids"] == ["123"]


async def test_start_and_suggest(pair, monkeypatch):
    first, second = (await pair.read(API + "/goals"))["goals"]
    calls = []

    async def create(request):
        calls.append(await request.json())
        return web.json_response(dict(item={"thread_id": "123"}))

    monkeypatch.setattr(pair.client.console_server, "create_item", create)
    await pair.send(await pair.board(), "quick/p:" + first["id"], text="Record demo\nPortrait")
    assert calls == [
        dict(
            start=True,
            title="Record demo",
            note="Portrait",
            tags=["goal:" + first["id"]],
            workspace_path="Work/Client/Website",
        )
    ]
    assert second["stalled"]
    await pair.send(await pair.detail("p:" + second["id"]), "suggest")
    assert len(calls) == 2 and calls[-1]["tags"] == ["goal:" + second["id"]]
    assert calls[-1]["start"] and second["title"] in calls[-1]["title"]
    assert "next step" in calls[-1]["note"].lower()


async def test_ask_project(pair, monkeypatch):
    tree = await pair.read(API + "/goals/tree")
    key = "f:Work/Client/Website"
    node = tree["nodes"][key]
    calls = []

    async def ask(request):
        calls.append(await request.json())
        return web.json_response({"item": {"thread_id": "42"}})

    monkeypatch.setattr(pair.routes.ask, "ask", ask)
    await pair.send(await pair.detail(key), "ask", text="What next?")
    assert calls == [
        dict(
            path="02_Contexts/Work/Client/Website/status.md",
            revision=node["revision"],
            goal_tree=True,
            text="What next?",
        )
    ]


async def test_unavailable_workspace(pair):
    from claude_discord.console.workspace import Workspace

    pair.client.console_server.workspace = Workspace(None)
    assert (await pair.read(API + "/goals"))["reason"] == "workspace"
    board = (await pair.read())["board"]
    assert board["state"] == "error" and "Workspace" in board["message"]
    assert not board.get("actions")


async def test_findings_and_running_scopes(pair, monkeypatch):
    server = pair.client.console_server
    path = "Work/Client/Website"
    key = "f:" + path
    task = "🤖 Ship it #auto"
    created = await pair.client.post(
        API + "/items", headers=WRITE, json=dict(title=task, note=task, workspace_path=path)
    )
    await server.work_repo.update((await created.json())["item"]["id"], {"state": "done"})
    panel = await pair.detail(key)
    warning = (await pair.send(panel, "warnings"))["effects"][0]["widgets"][0]
    report = await pair.read(API + "/goals/tree/check?node=" + key)
    assert warning["title"] == f"{report['total']} mismatches"
    assert any(
        task in n["sub"] and path in n["sub"] and "finished" in n["title"] for n in warning["nodes"]
    )
    check = pair.routes.tree.check
    launch = AsyncMock()
    monkeypatch.setattr(check, "launch", launch)
    monkeypatch.setattr(
        check,
        "running",
        AsyncMock(return_value={key: {"thread_id": "51"}, "": {"thread_id": "52"}}),
    )
    monkeypatch.setattr(
        check,
        "refreshing",
        AsyncMock(return_value={key: {"thread_id": "61"}, "": {"thread_id": "62"}}),
    )
    for source, ids in [(await pair.detail(key), ("51", "61")), (await pair.board(), ("52", "62"))]:
        for name, target in zip(("check", "refresh"), ids, strict=True):
            for _ in range(2):
                action = (await pair.send(source, name))["operation"]
                assert action["kind"] == "thread" and action["target"] == target
    launch.assert_not_awaited()


async def test_excluded_subtree(pair):
    key = "f:Work/Client/Website"
    panel = await pair.detail(key)
    await pair.send(panel, "place", value="Exclude")
    tree = await pair.read(API + "/goals/tree")
    assert tree["nodes"][key]["where"] == "out"
    section = next(s for s in (await pair.board())["sections"] if s["id"] == "tree")
    assert key not in str(section["widgets"]), "Explicitly excluded project still rendered"


async def test_unplaced_activity_warning(pair):
    for i in range(3):
        res = await pair.client.post(API + "/items", headers=WRITE, json={"title": f"Loose {i}"})
        assert res.status == 201
    activity = (await pair.read(API + "/goals"))["activity"]
    assert activity["warn"] and activity["started"] == 4 and activity["unplaced"] == 3
    sections = (await pair.board())["sections"]
    assert any(
        "75%" in str(s) and "attention" in str(s) and "unplaced" in str(s).lower() for s in sections
    ), "Recent unplaced activity warning missing"


async def test_focus_order(pair, notes, monkeypatch):
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "0")
    note = notes / "02_Contexts/Work/focus.md"
    note.write_text(note.read_text() + "\n- いまの注力: 2️⃣ Interview candidates\n")
    first, second = (await pair.read(API + "/goals"))["goals"]
    assert second["focus"] and not first["focus"]
    board = await pair.board()
    tree = next(s for s in board["sections"] if s["id"] == "tree")
    nodes = tree["widgets"][0]["nodes"]
    assert [n["title"] for n in nodes] == [second["title"], first["title"]]


async def test_metric_and_milestone_context(pair):
    tree = await pair.read(API + "/goals/tree")
    board = await pair.board()
    launch, hire = next(s for s in board["sections"] if s["id"] == "tree")["widgets"][0]["nodes"][
        :2
    ]
    future = tree["nodes"][launch["id"]]["rollup"]["next"]
    assert future["date"] == "2026-12-20" and future["name"] == "Launch"
    bar = next(c for c in launch["cells"] if c["type"] == "bar")
    assert "Launch" in bar["hint"]
    assert not any(c["type"] == "bar" for c in hire["cells"])
    assert future["date"] in bar["hint"] and "Website" in bar["hint"], bar


async def test_missing_metric_label(pair):
    board = await pair.board()
    hire = next(s for s in board["sections"] if s["id"] == "tree")["widgets"][0]["nodes"][1]
    assert "metric" in str(hire["cells"]).lower()


async def test_goal_progress_detail(pair, monkeypatch):
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "0")
    first = (await pair.read(API + "/goals"))["goals"][0]
    progress = first["progress"]
    assert progress["started_7"] == progress["started_30"] == 1
    assert progress["done_30"] == 0
    panel = (await pair.detail("p:" + first["id"]))["panel"]
    info = next(s for s in panel["sections"] if s["id"] == "info")
    text = str(info).lower()
    assert "started" in text and ("finished" in text or "completed" in text), info


async def test_focus_and_next_step(pair, notes, monkeypatch):
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "0")
    note = notes / "02_Contexts/Work/focus.md"
    note.write_text(
        note.read_text().replace(
            "### 1️⃣ Launch the website", "### 1️⃣ Launch the website\n- いまの注力: Check design"
        )
    )
    goal = (await pair.read(API + "/goals"))["goals"][0]
    assert goal["focus"] and goal["next_step"]
    card = next(s for s in (await pair.board())["sections"] if s["id"] == "tree")["widgets"][0][
        "nodes"
    ][0]
    assert "Check design" in str(card) and "Ship it" in str(card)


async def test_exclude_confirmation(pair, notes):
    note = notes / "02_Contexts/Work/focus.md"
    note.write_text(
        note.read_text().replace(
            "[[02_Contexts/Work/Client/Website/status|website]]", "Work/Client"
        )
    )
    key = "f:Work/Client"
    tree = await pair.read(API + "/goals/tree")
    assert tree["nodes"][key]["follow"] == 1
    panel = await pair.detail(key)
    place = next(a for a in panel["panel"]["actions"] if a["id"] == "place")
    if "confirm" in place:
        assert "1" in place["confirm"]
    else:
        result = await pair.send(panel, "place", value="Exclude")
        assert result["effects"][0]["type"] == "confirm" and "1" in result["effects"][0]["text"]
    assert "goal: none" not in (notes / "02_Contexts/Work/Client/AGENTS.md").read_text()
