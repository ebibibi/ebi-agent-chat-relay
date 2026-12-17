"""Step 3 uses the same temporary vault and authenticated HTTP client as Goals."""

import asyncio
import os
from pathlib import Path
from types import SimpleNamespace

from tests.test_console_boards import (
    API,
    AUTH,
    WRITE,
    preview,
)
from tests.test_console_boards import _close_pooled_connections as pooled
from tests.test_console_boards import console as board_console
from tests.test_console_boards import repo as pages
from tests.test_console_goals_api import notes as vault_notes
from tests.test_console_goals_api import setup

close_connections = pooled
console = board_console
repo = pages
notes = vault_notes
URL = API + "/pages/goals-preview"


async def test_goal_board(console, notes, tmp_path, monkeypatch):
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    server.providers.enable_goals()
    assert (await console.get(URL + "/board", headers=AUTH)).status == 404
    await preview(console, True)

    async def read():
        return (await (await console.get(URL + "/board", headers=AUTH)).json())["board"]

    board = await read()
    assert board["state"] == "ready"
    add = next(a for a in board["actions"] if a["id"] == "add")
    body = dict(id="add", token=add["token"], values={"title": "Visit Saturn"})
    assert (await console.post(URL + "/actions", headers=AUTH, json=body)).status == 403
    assert (await console.post(URL + "/actions", headers=WRITE, json=body)).status == 200
    assert "Visit Saturn" in str(await read())
    assert (await console.post(URL + "/actions", headers=WRITE, json=body)).status == 409


async def test_tree(console, notes, tmp_path, monkeypatch):
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    note = notes / "02_Contexts/Work/focus.md"
    note.write_text(
        note.read_text().replace(
            "### 1️⃣ Launch the website",
            "### 1️⃣ Launch the website\n- **指標**: Pages 6 / 10 (prev 4)",
        )
    )
    await console.post(
        API + "/items",
        headers=WRITE,
        json=dict(title="Design", workspace_path="Work/Client/Website"),
    )
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
    server.providers.enable_goals()
    await preview(console, True)

    async def send(a, scope="", **values):
        response = await console.post(
            URL + "/actions",
            headers=WRITE,
            json=dict(id=a["id"], token=a["token"], scope=scope, values=values),
        )
        assert response.status == 200, await response.text()
        return await response.json()

    def action(board, key):
        return next(a for a in board["actions"] if a["id"] == key)

    payload = await (await console.get(URL + "/board", headers=AUTH)).json()
    board = payload["board"]
    assert board["state"] == "ready"
    assert (await (await console.get(URL + "/board?since=" + payload["sig"], headers=AUTH)).json())[
        "unchanged"
    ]
    assert "confirm" in str(await send(action(board, "check")))
    assert "panel" in str(await send(action(board, "warnings")))
    node = "f:Work/Client"
    panel = (await send(action(board, "detail/" + node)))["panel"]
    result = await send(action(panel, "place"), node, value="Top")
    agents = notes / "02_Contexts/Work/Client/AGENTS.md"
    assert "goal: top" in agents.read_text()
    undo = result["effects"][1]["undo"]
    await send(undo)
    assert "goal:" not in agents.read_text()
    assert (
        await console.post(
            URL + "/actions", headers=WRITE, json={"id": "follow", "token": undo["token"]}
        )
    ).status == 409
    pillar = next(a for a in board["actions"] if a["id"].startswith("detail/p:"))
    panel = (await send(pillar))["panel"]
    scope = pillar["id"][7:]
    await send(action(panel, "daily"), scope)
    from unittest.mock import AsyncMock

    from aiohttp import web

    launch = AsyncMock(return_value=web.json_response({}, status=201))
    monkeypatch.setattr(server.providers.routes.tree.check, "launch", launch)
    await server.providers.tick()
    await server.providers.tick()
    launch.assert_awaited_once()
    assert launch.await_args.kwargs["automatic"]
    assert "[GOAL CYCLE]" in launch.await_args.args[4]
    panel = (await send(pillar))["panel"]
    await send(action(panel, "daily"), scope)
    assert not await server.providers.providers["goals-preview"].cycle._read()
    if os.getenv("GOAL_SHOTS"):
        proc = await asyncio.create_subprocess_exec(
            "node", str(Path(__file__).with_name("pull_goals.cjs")), str(console.make_url("/"))
        )
        assert await proc.wait() == 0


async def test_load(console, tmp_path, monkeypatch):
    from claude_discord.console.pull_boards import Runtime

    monkeypatch.setenv("CCDB_BOARD_PROVIDERS_DIR", str(tmp_path))
    (tmp_path / "bad.py").write_text("raise RuntimeError()")
    (tmp_path / "demo.py").write_text("""class Demo:
    title = slug = 'demo'
    async def board(self,ctx):
        return dict(schema=1,sections=[],message=ctx.language)
def setup():
    return Demo()
""")
    server = console.console_server
    server.providers.providers.update(Runtime(server, None, None, None).providers)
    await preview(console, True)
    data = await (await console.get(API + "/pages/demo/board?lang=ja", headers=AUTH)).json()
    assert data["board"]["message"] == "ja"
