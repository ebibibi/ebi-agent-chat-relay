"""Step 3 uses the same temporary vault and authenticated HTTP client as Goals."""

import asyncio
import json
import os
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from claude_discord.console import goals as gl
from tests.panel_clients import page_repo
from tests.test_console_boards import (
    API,
    AUTH,
    WRITE,
    preview,
)
from tests.test_console_boards import console as board_console
from tests.test_console_goals_api import notes as vault_notes
from tests.test_console_goals_api import setup

console = board_console
repo = page_repo
notes = vault_notes
URL = API + "/pages/goals-preview"


async def test_goal_board(console, notes, tmp_path, monkeypatch):
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    await preview(console, False)
    monkeypatch.setattr(server.api, "page_repo", None)
    assert [p["slug"] for p in await server._page_list()] == ["goals-preview"]
    assert (await console.get(URL + "/board")).status == 401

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


async def test_flat_list(console, notes, tmp_path, monkeypatch):
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "0")
    await preview(console, True)

    for limit, ja, en in [
        (5, "進行中 2 / 上限 5", "2 of 5 active"),
        (None, "進行中 2", "2 active"),
    ]:
        gl.save_config("02_Contexts/Work/focus.md", limit)
        for lang, title, due in [("ja", "目標 · " + ja, "期限"), ("en", "Goals · " + en, "Due")]:
            data = await (await console.get(URL + "/board?lang=" + lang, headers=AUTH)).json()
            section = next(s for s in data["board"]["sections"] if s["id"] == "tree")
            assert section["title"] == title
            launch, hire = section["widgets"][0]["nodes"]
            assert launch["cells"][0]["text"] == due + " 2026-12-20"
            assert all(due not in cell.get("text", "") for cell in hire["cells"])
        if limit and os.getenv("GOAL_SHOTS"):
            proc = await asyncio.create_subprocess_exec(
                "node",
                str(Path(__file__).with_name("pull_goals.cjs")),
                str(console.make_url("/")),
                "flat",
            )
            assert await proc.wait() == 0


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
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    tasks = ["Design 📅2001-12-01", "Review 1", "Draft", "Edit", "Proofread", "Publish"]
    status.write_text(
        status.read_text().replace(
            "- [ ] 🤖", "".join(f"- [ ] {title}\n" for title in tasks) + "- [ ] 🤖"
        )
    )
    captured = await console.post(
        API + "/items",
        headers=WRITE,
        json=dict(title="Design", workspace_path="Work/Client/Website"),
    )
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
    await preview(console, True)

    captured_id = (await captured.json())["item"]["id"]
    assert (await server._workspace_brief(captured_id)).count("[GOAL CONTEXT]") == 1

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
    result = await send(action(panel, "place"), node, value="Top")
    undo = result["effects"][1]["undo"]
    agents.write_text(agents.read_text() + "# Concurrent edit\n")
    assert (
        await console.post(
            URL + "/actions", headers=WRITE, json={"id": "follow", "token": undo["token"]}
        )
    ).status == 409
    assert "Concurrent edit" in agents.read_text()
    agents.write_text("# Client\n")
    pillar = next(a for a in board["actions"] if a["id"].startswith("detail/p:"))
    panel = (await send(pillar))["panel"]
    assert "unlink" not in {a["id"] for a in panel["actions"]}
    scope = pillar["id"][7:]
    await preview(console, False)
    disabled = (await send(pillar))["panel"]
    assert "daily" not in {a["id"] for a in disabled["actions"]}
    await preview(console, True)
    await send(action(panel, "daily"), scope)
    from unittest.mock import AsyncMock

    from aiohttp import web

    launch = AsyncMock(return_value=web.json_response({}, status=201))
    monkeypatch.setattr(server.providers.routes.tree.check, "launch", launch)
    await preview(console, False)
    await server.providers.tick()
    launch.assert_not_awaited()
    await preview(console, True)
    await server.providers.tick()
    await server.providers.tick()
    launch.assert_awaited_once()
    assert launch.await_args is not None
    assert launch.await_args.kwargs["automatic"]
    assert "[GOAL CYCLE]" in launch.await_args.args[4]
    panel = (await send(pillar))["panel"]
    await send(action(panel, "daily"), scope)
    assert not await server.providers.providers["goals-preview"].cycle._read()
    # Use real provider output for a busy branch and two mock thread references.
    read_items = server._board_items
    base = await read_items()

    archive = notes / "02_Contexts/Work/Client/_archive/Old"
    archive.mkdir(parents=True)
    (archive / "status.md").write_text("# Old")

    async def sample_items():
        items = base
        return [
            *items,
            *[
                {
                    **items[0],
                    "thread_id": str(i),
                    "id": "t" + str(i),
                    "status": "running" if i == 1 else "waiting",
                    "running": i == 1,
                    "bucket": "ai" if i == 1 else "me",
                    "title": f"Review {i}",
                    "parent_id": "t1" if i == 2 else None,
                }
                for i in (1, 2)
            ],
            *[
                dict(
                    items[0],
                    thread_id=str(i),
                    id=f"t{i}",
                    title=f"Archived {i}",
                    workspace_path="Work/Client/Old",
                    workspace_source="recorded",
                    bucket="me",
                )
                for i in (5, 6)
            ],
        ]

    monkeypatch.setattr(server, "_board_items", sample_items)
    sample = await (await console.get(URL + "/board?lang=ja", headers=AUTH)).json()
    sections = {s["id"]: s for s in sample["board"]["sections"]}
    assert list(sections)[:5] == [
        "goal-session",
        "request",
        "attention",
        "report",
        "overview",
    ]
    assert "the client signs off" in str(sections["overview"])
    assert sections["week"]["fold"]
    assert sections["tree"]["fold"] and sections["summary"]["fold"]
    assert "順調" not in str(sections)
    assert "Pages 6 / 10" in str(sections["overview"])
    lost = action(sample["board"], "detail/lost0")
    archived = (await send(lost))["panel"]
    assert "rebind" not in {a["id"] for a in archived["actions"]}
    assert action(archived, "finish0")["ids"] == ["5", "6"]
    assert action(archived, "finish-one0")["ids"] == ["5"]
    tree = next(s for s in sample["board"]["sections"] if s["id"] == "tree")["widgets"][0]
    assert tree["nodes"][0]["children"][0]["keep"]
    jp = await console.post(
        URL + "/actions?lang=ja", headers=WRITE, json={"id": pillar["id"], "token": "read"}
    )
    detail = (await jp.json())["panel"]
    info = next(s for s in detail["sections"] if s["id"] == "info")
    assert "次のマイルストーン · 2026-12-20 · Website · Launch" in str(info)
    task_section = next(s for s in detail["sections"] if s["id"] == "tasks")
    assert task_section["title"] == "次のアクション（7件）"
    rows = next(w for w in task_section["widgets"] if w["type"] == "tree")["nodes"]
    assert [row["title"] for row in rows] == tasks[:3]
    assert "12-01 期限切れ" in str(rows[0]) and "ほか 4 件" in str(detail["sections"])
    assert action(detail, "run0")["kind"] == "queue"
    assert action(detail, "run1")["target"] == "1"
    start = AsyncMock(return_value=web.json_response({"item": {"thread_id": "42"}}, status=201))
    monkeypatch.setattr(server, "_start_guarded", start)
    quick = [a for a in sample["board"]["actions"] if a["id"].startswith("quick/")]
    assert len(quick) == 2
    await send(quick[1], text="Practice twice\nPlan the week")
    assert start.await_args is not None
    saved = await server.work_repo.get(start.await_args.args[0])
    assert saved.title == "Practice twice" and saved.note == "Plan the week"
    assert list(saved.tags) == ["goal:" + quick[1]["id"].split("p:")[1]]
    request_action = action(sample["board"], "goal-request")
    await send(request_action, text="Check my notes", target="")
    unbound = await server.work_repo.get(start.await_args.args[0])
    assert not any(tag.startswith("goal:") for tag in unbound.tags)
    assert request_action["form"][1]["goal_ids"][0] == gl.goal_id("Launch the website")
    target = request_action["form"][1]["options"][0]
    await send(request_action, text="Review progress\nFind gaps", target=target)
    sent = await server.work_repo.get(start.await_args.args[0])
    assert sent.title == "Review progress" and sent.note == "Find gaps"
    assert list(sent.tags) == ["goal:" + gl.goal_id("Launch the website")]
    review = action(sample["board"], "review-week")
    before = note.read_text()
    await send(review)
    request = await server.work_repo.get(start.await_args.args[0])
    assert "02_Contexts/Work/focus.md" in request.note
    assert "approval" in request.note or "承認" in request.note
    assert note.read_text() == before
    assert "🧭 GOAL-REPORT" in request.note
    from claude_discord.console.conversations import ConversationRepository

    repo = ConversationRepository(str(tmp_path / "sessions.db"))
    await repo.init_db()
    await repo.create(42, "Review")
    monkeypatch.setattr(server, "conversations", repo)

    async def report():
        data = await (await console.get(URL + "/board?lang=ja", headers=AUTH)).json()
        return str(next(s for s in data["board"]["sections"] if s["id"] == "report"))

    await repo.append(
        42, author="person", is_bot=False, content="🧭 GOAL-REPORThiddenEND-GOAL-REPORT"
    )
    assert "hidden" not in await report()
    await repo.append(
        42, author="agent", is_bot=True, content="🧭 GOAL-REPORTEvidence 1END-GOAL-REPORT"
    )
    assert "Evidence 1" in await report()
    await repo.append(42, author="agent", is_bot=True, content="Private follow-up")
    assert "Private follow-up" not in await report()
    await repo.append(
        42, author="agent", is_bot=True, content="🧭 GOAL-REPORTEvidence 2END-GOAL-REPORT"
    )
    assert "Evidence 2" in await report()
    from claude_discord.console.goal_report import daily

    cycle = dict(title="Website", reports=["43", "42"], status="started")
    widgets = await daily(repo, {"p:launch": cycle}, lambda ja, en: en)
    assert widgets[0]["text"] == "Evidence 2"
    # When it was written, as a clock on the wall shows it: no raw UTC stamp.
    written = (await repo.history(42, 1))[0].as_dict()["created_at"]
    local = datetime.fromisoformat(written).astimezone().strftime("%H:%M")
    assert widgets[0]["title"].endswith(f"Website · {local}")
    assert widgets[1]["ids"] == ["42"]
    cycle["status"] = "changed"
    assert not await daily(repo, {"p:launch": cycle}, lambda ja, en: en)
    note.write_text(before + "\nChanged goal\n")
    assert "Evidence 2" not in await report()
    note.write_text(before)
    ask = action(sample["board"], "ask")
    assert (
        await console.post(
            URL + "/actions",
            headers=WRITE,
            json=dict(id="ask", token=ask["token"], values={"text": " "}),
        )
    ).status == 400
    result = await send(ask, text="Add a goal")
    assert result["effects"][1]["thread"] == "42"
    assert start.await_args is not None
    brief = start.await_args.kwargs["note"]
    assert "the goals note itself" in brief and "Pillar:" not in brief
    if dest := os.getenv("GOAL_SAMPLE_DIR"):
        folder = Path(dest)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "board.json").write_text(json.dumps(sample, ensure_ascii=False, indent=2))
        for name, key in [("pillar", scope), ("folder", node)]:
            response = await console.post(
                URL + "/actions?lang=ja",
                headers=WRITE,
                json={"id": "detail/" + key, "token": "read"},
            )
            assert response.status == 200
            (folder / (name + ".json")).write_text(
                json.dumps(await response.json(), ensure_ascii=False, indent=2)
            )
    if os.getenv("GOAL_SHOTS"):
        await repo.append(
            42,
            author="agent",
            is_bot=True,
            content="🧭 GOAL-REPORT\n12/18　6ページの制作を確認。顧客の承認記録は未確認です。"
            "\n次は、公開前の確認を誰に依頼するか決めましょう。\nEND-GOAL-REPORT",
        )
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
    server.providers.providers.update(
        Runtime(server, server.providers.routes.tree, None, None).providers
    )
    assert (await console.get(API + "/pages/demo/board", headers=AUTH)).status == 404
    await preview(console, True)
    data = await (await console.get(API + "/pages/demo/board?lang=ja", headers=AUTH)).json()
    assert data["board"]["message"] == "ja"
    monkeypatch.setattr(server.api, "page_repo", None)
    assert [p["slug"] for p in await server._page_list()] == ["goals-preview"]
    assert (await console.post(API + "/pages/demo/actions", headers=WRITE, json={})).status == 404


async def test_inherited_projects_and_scoped_controls(console, notes, tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    from aiohttp import web

    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    focus = notes / "02_Contexts/Work/focus.md"
    focus.write_text(
        focus.read_text().replace(
            "- see [[02_Contexts/Work/Client/Website/status|website]]",
            "- **Projects**: Work/Client",
        )
    )
    await console.post(
        API + "/items",
        headers=WRITE,
        json={"title": "Design", "workspace_path": "Work/Client/Website"},
    )
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
    await preview(console, True)
    tree = server.providers.routes.tree
    board = (await (await console.get(URL + "/board", headers=AUTH)).json())["board"]
    node = next(a["id"][7:] for a in board["actions"] if a["id"].startswith("detail/p:"))
    monkeypatch.setattr(tree.check, "running", AsyncMock(return_value={"": {"thread_id": "12"}}))
    monkeypatch.setattr(
        tree.check, "refreshing", AsyncMock(return_value={node: {"thread_id": "23"}})
    )
    gather = AsyncMock(wraps=tree.check._gather)
    monkeypatch.setattr(tree.check, "_gather", gather)

    async def send(key, token, scope="", **values):
        return await console.post(
            URL + "/actions",
            headers=WRITE,
            json=dict(id=key, token=token, scope=scope, values=values),
        )

    page = (await (await console.get(URL + "/board", headers=AUTH)).json())["board"]
    whole = {a["id"]: a for a in page["actions"]}
    assert whole["check"]["target"] == "12" and whole["refresh"]["kind"] == "queue"
    panel = (await (await send("detail/" + node, "read")).json())["panel"]
    assert "Via context" in str(panel)
    actions = {a["id"]: a for a in panel["actions"]}
    paths = {a["target"] for a in actions.values() if a["kind"] == "note"}
    assert "02_Contexts/Work/Client/Website/status.md" in paths
    assert "02_Contexts/Work/Client/AGENTS.md" in paths
    assert "02_Contexts/Work/focus.md" in paths
    assert "unlink" not in actions
    assert (
        await send("unlink", actions["edit"]["token"], node, project="Work/Client/Website")
    ).status == 409
    assert actions["refresh"]["target"] == "23" and actions["check"]["kind"] == "queue"
    gather.assert_not_awaited()
    assert (await send("warnings", actions["warnings"]["token"], node)).status == 200
    gather.assert_awaited_once_with(node)
    start = AsyncMock(return_value=web.json_response({"item": {"thread_id": "42"}}, status=201))
    monkeypatch.setattr(server, "_start_guarded", start)
    assert (await send("ask", actions["ask"]["token"], node, text="What next?")).status == 200
    assert start.await_args is not None
    assert "Pillar: Launch the website" in start.await_args.kwargs["note"]


async def test_unlink_only_editable_projects_in_mixed_goal(console, notes, tmp_path, monkeypatch):
    """A prose reference and a context member remain visible after a real unlink."""
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    work = notes / "02_Contexts/Work"
    for name in ("Launch", "Support"):
        folder = work / "Client" / name
        folder.mkdir()
        (folder / "status.md").write_text(f"# {name}\n## Next actions\n")
    focus = work / "focus.md"
    explicit = "[[02_Contexts/Work/Client/Launch/status|Launch]]"
    context = "[[02_Contexts/Work/Client/AGENTS|Client]]"
    before = focus.read_text().replace("- see ", f"- **Projects**: {explicit}、{context}\n- see ")
    focus.write_text(before)
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
    await preview(console, True)
    await console.post(
        API + "/items",
        headers=WRITE,
        json={"title": "Follow up", "workspace_path": "Work/Client/Support"},
    )
    board = (await (await console.get(URL + "/board", headers=AUTH)).json())["board"]
    detail = next(a for a in board["actions"] if a["id"].startswith("detail/p:"))
    node = detail["id"][7:]

    async def read_panel():
        response = await console.post(
            URL + "/actions", headers=WRITE, json={"id": detail["id"], "token": detail["token"]}
        )
        assert response.status == 200
        panel = (await response.json())["panel"]
        assert "Work/Client/Website" in str(panel["sections"])
        assert "Via context" in str(panel["sections"])
        assert "Work/Client/Support" in str(panel["sections"])
        return {a["id"]: a for a in panel["actions"]}

    unlink = (await read_panel())["unlink"]
    assert unlink["form"][0]["options"] == ["Work/Client/Launch"]

    async def remove(project):
        return await console.post(
            URL + "/actions",
            headers=WRITE,
            json={
                "id": "unlink",
                "token": unlink["token"],
                "scope": node,
                "values": {"project": project},
            },
        )

    for path in ("Work/Client/Website", "Work/Client/Support"):
        assert (await remove(path)).status == 400
    assert focus.read_text() == before
    assert (await remove("Work/Client/Launch")).status == 200
    assert focus.read_text() == before.replace(explicit + "、", "")
    assert "unlink" not in await read_panel()
    assert (await remove("Work/Client/Launch")).status == 409


async def test_stalled_moves(console, notes, tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    from aiohttp import web

    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
    await preview(console, True)
    board = (await (await console.get(URL + "/board?lang=ja", headers=AUTH)).json())["board"]
    pillars = [a for a in board["actions"] if a["id"].startswith("detail/p:")]

    async def read(a):
        response = await console.post(
            URL + "/actions?lang=ja", headers=WRITE, json={"id": a["id"], "token": a["token"]}
        )
        return (await response.json())["panel"]

    empty = await read(pillars[1])
    assert "30日" in str(empty) and "まだ書かれていません" in str(empty)
    assert any(a["id"] == "write" for a in empty["actions"])
    panel = await read(pillars[0])
    tasks = next(s for s in panel["sections"] if s["id"] == "tasks")["widgets"]
    assert "30日" in tasks[0]["text"] and tasks[2]["nodes"][0]["title"] in tasks[0]["text"]
    assert tasks[1]["actions"] == ["run0", "suggest"]
    suggest = next(a for a in panel["actions"] if a["id"] == "suggest")
    start = AsyncMock(return_value=web.json_response({"item": {"thread_id": "42"}}, status=201))
    monkeypatch.setattr(server, "_start_guarded", start)
    result = await console.post(
        URL + "/actions?lang=ja",
        headers=WRITE,
        json={"id": "suggest", "scope": pillars[0]["id"][7:], "token": suggest["token"]},
    )
    assert result.status == 200
    assert start.await_args is not None
    saved = await server.work_repo.get(start.await_args.args[0])
    assert saved.workspace_path == "Work/Client/Website"
    assert saved.title == "次の一手: Launch the website"
    for word in (
        "30日",
        "the client signs off",
        "Work/Client/Website",
        "status.md",
        "overview.md",
        "log.md",
        "3つまで",
        "single-actions.md",
        "その行だけ",
        "理由",
    ):
        assert word in saved.note

    from datetime import UTC, datetime, timedelta

    old = (datetime.now(UTC) - timedelta(days=18)).isoformat()
    items = await server._board_items()
    assert items
    quiet = dict(items[0], thread_id="42", last_activity_at=old, bucket="me")
    monkeypatch.setattr(server, "_board_items", AsyncMock(return_value=[quiet]))
    monkeypatch.setattr(
        server.providers.routes.goals, "_human_at", AsyncMock(return_value={"42": old})
    )
    assert "14日動いていません" in str(await read(pillars[0]))


async def test_exclude_confirm_conflict_and_restore(console, notes, tmp_path, monkeypatch):
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    focus = notes / "02_Contexts/Work/focus.md"
    focus.write_text(
        focus.read_text().replace(
            "- see [[02_Contexts/Work/Client/Website/status|website]]",
            "- **Projects**: Work/Client",
        )
    )
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
    await preview(console, True)
    key = "f:Work/Client"
    agents = notes / "02_Contexts/Work/Client/AGENTS.md"

    async def send(action, scope="", status=200, **values):
        response = await console.post(
            URL + "/actions?lang=ja",
            headers=WRITE,
            json=dict(id=action["id"], token=action["token"], scope=scope, values=values),
        )
        assert response.status == status, await response.text()
        return await response.json()

    async def board():
        return (await (await console.get(URL + "/board?lang=ja", headers=AUTH)).json())["board"]

    async def place(value):
        link = next(a for a in (await board())["actions"] if a["id"] == "detail/" + key)
        panel = (await send(link))["panel"]
        action = next(a for a in panel["actions"] if a["id"] == "place")
        return (await send(action, key, value=value))["effects"][0]

    original = agents.read_text()
    prompt = await place("対象外")
    assert prompt["type"] == "confirm" and "配下の1件" in prompt["text"]
    assert agents.read_text() == original
    agents.write_text(original + "Concurrent edit\n")
    await send(prompt["action"], status=409)
    assert agents.read_text() == original + "Concurrent edit\n"
    prompt = await place("対象外")
    await send(prompt["action"])
    assert "goal: none" in agents.read_text()
    sections = {s["id"]: s for s in (await board())["sections"]}
    assert key not in str(sections["tree"])
    assert sections["excluded"]["fold"] and key + "/Website" in str(sections["excluded"])
    await place("親に従う")
    restored = await board()
    assert key + "/Website" in str(next(s for s in restored["sections"] if s["id"] == "tree"))
    assert "goal: none" not in agents.read_text()


async def test_explicit_goal_ids(console, notes, tmp_path, monkeypatch):
    setup(SimpleNamespace(console=console.console_server), notes, tmp_path, monkeypatch)
    note = notes / "02_Contexts/Work/focus.md"
    note.write_text(
        note.read_text().replace(
            "### 1️⃣ Launch the website",
            "### 1️⃣ Launch the website\n- **ID**: launch\n- いまの注力: Public trial",
        )
    )
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
    await preview(console, True)
    board = (await (await console.get(URL + "/board", headers=AUTH)).json())["board"]
    sections = {s["id"]: s for s in board["sections"]}
    for key in ("week", "overview"):
        assert "detail/p:launch" in str(sections[key])
    response = await console.post(
        URL + "/actions", headers=WRITE, json={"id": "detail/p:launch", "token": "read"}
    )
    panel = (await response.json())["panel"]
    assert any(a["id"] == "edit" for a in panel["actions"])
    assert "edit/p:launch" in str(sections["overview"])

    def action(board, key):
        return next(a for a in board["actions"] if a["id"] == key)

    assert action(panel, "refine")["confirm"]
    assert action(board, "edit/p:launch")["form"] == action(panel, "edit")["form"]


async def test_due_annotation_survives_board_and_edit(console, notes, tmp_path, monkeypatch):
    setup(SimpleNamespace(console=console.console_server), notes, tmp_path, monkeypatch)
    note = notes / "02_Contexts/Work/focus.md"
    await preview(console, True)
    original = note.read_text()
    for tree, date, annotation, iso in [
        ("1", "2027-04", "（公開済みの教材は対象外）", "2027-04-30"),
        ("0", "2027-04-15", " (after review)", "2027-04-15"),
    ]:
        monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", tree)
        note.write_text(original.replace("2026-12-20", date + annotation))
        board = (await (await console.get(URL + "/board", headers=AUTH)).json())["board"]
        sections = {s["id"]: s for s in board["sections"]}
        for key in ("overview", "tree"):
            node = next(w for w in sections[key]["widgets"] if w["type"] == "tree")["nodes"][0]
            assert annotation.strip() in node["sub"]
        assert iso in str(sections["overview"])
        detail = next(a for a in board["actions"] if a["id"].startswith("detail/p:"))
        response = await console.post(
            URL + "/actions", headers=WRITE, json={"id": detail["id"], "token": "read"}
        )
        panel = (await response.json())["panel"]
        assert annotation.strip() in str(panel["sections"])
        edit = next(a for a in panel["actions"] if a["id"] == "edit")
        values = {f["id"]: f["initial"] for f in edit["form"]}
        assert values["due"] == date + annotation
        values["done_when"] = "Approved"
        saved = await console.post(
            URL + "/actions",
            headers=WRITE,
            json=dict(id="edit", token=edit["token"], scope=detail["id"][7:], values=values),
        )
        assert saved.status == 200
        assert date + annotation in note.read_text()


async def test_axis_and_project_request(console, notes, tmp_path, monkeypatch):
    setup(SimpleNamespace(console=console.console_server), notes, tmp_path, monkeypatch)
    note = notes / "02_Contexts/Work/focus.md"
    note.write_text("> **大切にする2つの軸**　仕事（1）、趣味（2）。\n" + note.read_text())
    await preview(console, True)

    async def read():
        return (await (await console.get(URL + "/board", headers=AUTH)).json())["board"]

    async def click(board, key):
        a = next(a for a in board["actions"] if a["id"] == key)
        response = await console.post(
            URL + "/actions", headers=WRITE, json=dict(id=key, token=a["token"])
        )
        assert response.status == 200
        return await response.json()

    await click(await read(), "axis-1")
    board = await read()
    assert "Hire someone" not in str(board["sections"])
    assert "goal-activity-" in str(board["sections"])
    detail = next(a for a in board["actions"] if a["id"].startswith("detail/p:"))
    panel = (await click(board, detail["id"]))["panel"]
    assert "project-0" in str(panel["sections"])
    await click(board, "axis-0")
    assert "Hire someone" in str((await read())["sections"])


@pytest.mark.parametrize("tree", [True, False])
async def test_monthly_detail(console, notes, tmp_path, monkeypatch, tree):
    from datetime import date

    from claude_discord.console import goal_monthly as gm

    setup(SimpleNamespace(console=console.console_server), notes, tmp_path, monkeypatch)
    monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "0")
    await preview(console, True)
    monkeypatch.setenv(gm.ENV, str(tmp_path / "monthly.db"))
    key = gl.goal_id("Launch the website")
    if tree:
        monkeypatch.setenv("CCDB_CONSOLE_GOAL_TREE", "1")
        note = notes / "02_Contexts/Work/focus.md"
        key = "launch"
        note.write_text(
            note.read_text().replace("Launch the website", "Launch the website\n- **ID**: launch")
        )
    today = date.today().isoformat()
    gm.register(
        dict(goal=key, metric="Visitors", sources=["A"], unit="people"),
        [dict(through=today, observed=today, source="A", value=1234)],
    )
    board = await (await console.get(URL + "/board?lang=en", headers=AUTH)).json()
    overview = next(s for s in board["board"]["sections"] if s["id"] == "overview")
    assert "1,234 people" in str(overview)
    response = await console.post(
        URL + "/actions?lang=en", headers=WRITE, json={"id": "detail/p:" + key, "token": "read"}
    )
    assert response.status == 200, await response.text()
    panel = (await response.json())["panel"]
    assert panel["sections"][0]["id"] == "related-notes" and panel["sections"][0]["fold"]
    stat = next(s for s in panel["sections"] if s["id"] == "monthly")["widgets"][0]
    assert stat["history"][-1]["parts"] == [1234]


async def test_discuss_preserves_edited_message_across_review(
    console, notes, tmp_path, monkeypatch
):
    from unittest.mock import AsyncMock

    from aiohttp import web

    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    await preview(console, False)
    await server._settings_repo().set("pull.goals-preview.advice.schedule", '{"mode":"open"}')
    engine = server.providers.providers["goals-preview"].advice
    server.goal_ask = AsyncMock(return_value=json.dumps([dict(index=0, why="old", next="check")]))
    start = AsyncMock(return_value=web.json_response({"item": {"thread_id": "42"}}, status=201))
    monkeypatch.setattr(server, "_start_guarded", start)

    async def read():
        response = await console.get(URL + "/board?lang=ja", headers=AUTH)
        return (await response.json())["board"]["actions"]

    await read()
    await engine.job
    action = next(a for a in await read() if a["id"].startswith("discuss/"))
    goal = action["id"].split("/", 1)[1]
    if os.getenv("GOAL_SHOTS"):
        proc = await asyncio.create_subprocess_exec(
            "node",
            str(Path(__file__).with_name("pull_goals.cjs")),
            str(console.make_url("/")),
            "discuss",
        )
        assert await proc.wait() == 0
    engine.result[goal] = ("new", "updated")
    body = dict(id=action["id"], token=action["token"], values={"text": "Question\nMy edits"})
    response = await console.post(URL + "/actions?lang=ja", headers=WRITE, json=body)
    assert response.status == 200, await response.text()
    start.assert_awaited_once()
    saved = await server.work_repo.get(start.await_args.args[0])
    assert saved.note == "My edits"
    engine.result.pop(goal)
    assert (await console.post(URL + "/actions?lang=ja", headers=WRITE, json=body)).status == 409
    start.assert_awaited_once()


async def test_talk_about_a_goal(console, notes, tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    from aiohttp import web

    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    await preview(console, False)
    start = AsyncMock(return_value=web.json_response({"item": {"thread_id": "42"}}, status=201))
    monkeypatch.setattr(server, "_start_guarded", start)

    async def read():
        return (await (await console.get(URL + "/board?lang=ja", headers=AUTH)).json())["board"]

    board = await read()
    overview = next(s for s in board["sections"] if s["id"] == "overview")
    cards = next(w for w in overview["widgets"] if w["type"] == "tree")["nodes"]
    talks = [next(a for a in card["actions"] if a.startswith("talk/")) for card in cards]
    assert len(set(talks)) == len(cards) > 1  # every goal, whether or not AI reviewed it
    action = next(a for a in board["actions"] if a["id"] == talks[0])
    assert not action["form"][0].get("initial")  # the person's own words, not a template
    # Another goal changes while the message is being written: the draft still goes through.
    add = next(a for a in board["actions"] if a["id"] == "add")
    body = dict(id="add", token=add["token"], values={"title": "Visit Saturn"})
    assert (await console.post(URL + "/actions", headers=WRITE, json=body)).status == 200
    body = dict(id=action["id"], token=action["token"], values={"text": "What next?\nBe brief"})
    response = await console.post(URL + "/actions?lang=ja", headers=WRITE, json=body)
    assert response.status == 200, await response.text()
    assert "open" in [e["type"] for e in (await response.json())["effects"]]
    saved = await server.work_repo.get(start.await_args.args[0])
    assert (saved.title, saved.note) == ("What next?", "Be brief")
    assert list(saved.tags) == ["goal:" + talks[0].split("/", 1)[1]]


async def test_review_controls(console, notes, tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    await preview(console, False)
    await server._settings_repo().set("pull.goals-preview.advice.schedule", '{"mode":"open"}')
    engine = server.providers.providers["goals-preview"].advice
    ask = AsyncMock(
        return_value=json.dumps([dict(index=i, why="ok", next="check") for i in range(2)])
    )
    server.goal_ask = ask

    async def read():
        response = await console.get(URL + "/board", headers=AUTH)
        assert response.status == 200, await response.text()
        return {a["id"]: a for a in (await response.json())["board"]["actions"]}

    async def submit(a, values, status=200):
        response = await console.post(
            URL + "/actions", headers=WRITE, json=dict(id=a["id"], token=a["token"], values=values)
        )
        assert response.status == status, await response.text()

    await server.providers.tick()
    ask.assert_not_called()
    actions = await read()
    await engine.job
    assert engine.last and ask.await_count == 1
    cfg = actions["analysis-settings"]
    vals = {f["id"]: f["initial"] for f in cfg["form"]}
    await submit(cfg, dict(vals, morning="25:61"), 400)
    await submit(cfg, dict(vals, mode="Off · manual only"))
    await submit(cfg, vals, 409)
    engine.last = engine.started = 0
    await server.providers.tick()
    actions = await read()
    assert ask.await_count == 1
    await submit(actions["analyze-now"], {})
    await engine.job
    assert ask.await_count == 2
    info = next(a for k, a in actions.items() if k.startswith("inform/"))
    await submit(info, dict(text="x" * 501), 400)
    await submit(info, dict(text="Owner note"))
    await engine.job
    assert ask.call_args.args[0].count("Owner note") == 1
    await submit(info, dict(text="Stale"), 409)
    actions = await read()
    assert actions[info["id"]]["form"][0]["initial"] == "Owner note"
    await submit(actions[info["id"]], dict(text=""))
    await engine.job
    assert "Owner note" not in ask.call_args.args[0]
    await submit(actions["analysis-settings"], dict(vals, mode="On · background", minutes="30 min"))
    engine.started = engine.last = 0
    await server.providers.tick()
    await engine.job
    assert ask.await_count == 5
    assert engine.due(dict(mode="auto", wake=False, minutes=30)) == engine.last + 1800
    goal = next(iter(engine.linked))
    engine.linked[goal].add("321")
    server.providers.goal_event(321, "answer")
    server.providers.goal_event(321, "done")
    await read()  # polling can remove a completed thread during the debounce window
    await server.providers.tick()
    assert ask.await_count == 5
    engine.event_at = 1
    await server.providers.tick()
    await engine.job
    assert "answer, done" in ask.call_args.args[0] and ask.await_count == 6
    server.providers.goal_event(555, "answer")
    engine.event_at = 1
    await server.providers.tick()
    assert ask.await_count == 6
    server.goal_ask = None
    assert "analysis-settings" not in await read()


async def test_console_goals(console, monkeypatch):
    from unittest.mock import AsyncMock

    from aiohttp import web

    from claude_discord.console.server import ConsoleServer
    from claude_discord.console.workspace import Workspace
    from claude_discord.database.settings_repo import SettingsRepository
    from tests.console_http import console_http

    server = console.console_server
    server.workspace = Workspace(None)
    server.goal_ask = AsyncMock()
    start = AsyncMock(return_value=web.json_response({"item": {"thread_id": "42"}}, status=201))
    monkeypatch.setattr(server, "_start_guarded", start)
    await preview(console, False)

    async def read():
        response = await console.get(URL + "/board?lang=en", headers=AUTH)
        assert response.status == 200, await response.text()
        return {a["id"]: a for a in (await response.json())["board"]["actions"]}

    async def send(a, values, status=200):
        body = dict(id=a["id"], token=a["token"], values=values)
        res = await console.post(URL + "/actions?lang=en", headers=WRITE, json=body)
        assert res.status == status, await res.text()

    add = (await read())["local-add"]
    values = dict(title="Launch", done_when="Customer signs off")
    await send(add, dict(values, done_when="  "), 400)
    await send(add, values)
    await send(add, values, 409)
    settings = server.api.components.backend_settings
    settings.repo = SettingsRepository(settings.repo.db_path)
    restarted = ConsoleServer(server.api, server.work_repo, server.auth, port=0)
    restarted.workspace = Workspace(None)
    async with console_http(restarted) as client:
        response = await client.get(URL + "/board?lang=en", headers=AUTH)
        assert response.status == 200
        actions = {a["id"]: a for a in (await response.json())["board"]["actions"]}
    edit = next(a for k, a in actions.items() if k.startswith("local-edit/"))
    assert {f["id"]: f["initial"] for f in edit["form"]} == {**values, "due": ""}
    ai = next(a for k, a in actions.items() if k.startswith("local-ai/"))
    assert ai["confirm"]
    server.goal_ask.assert_not_called()
    start.assert_not_called()
    await send(edit, dict(values, done_when="Published"))
    await send(ai, {}, 409)
    await send((await read())[ai["id"]], {})
    start.assert_awaited_once()
    saved = await server.work_repo.get(start.await_args.args[0])
    assert "Published" in saved.note
    # Free-form: the goal reaches the agent with the message, every time it is used.
    for text in ("Where do I start?", "And then?"):
        talk = next(a for k, a in (await read()).items() if k.startswith("local-talk/"))
        await send(talk, {"text": text})
        asked = await server.work_repo.get(start.await_args.args[0])
        assert asked.title == text and asked.tags == saved.tags
        assert asked.note == "Goal: Launch\nDone when: Published"

    async def linked_items():
        return [dict(id="t42", thread_id="42", title="Plan", tags=saved.tags)]

    monkeypatch.setattr(server, "_board_items", linked_items)
    assert any(a.get("target") == "42" for a in (await read()).values())
    actions = await read()
    status = next(a for k, a in actions.items() if k.startswith("local-status/"))
    await send(status, {})
    done = await read()
    assert ai["id"] not in done and not any(k.startswith("local-talk/") for k in done)
    await send((await read())[status["id"]], {})
    assert ai["id"] in await read()


@pytest.mark.skipif(not os.getenv("LOCAL_GOALS_BROWSER"), reason="requires Playwright")
async def test_console_goals_browser(console, monkeypatch):
    from unittest.mock import AsyncMock

    from claude_discord.backend_settings import BackendSettings
    from claude_discord.console import commands
    from claude_discord.console.workspace import Workspace

    server = console.console_server
    server.api.components.backend_settings = BackendSettings(
        server._settings_repo(),
        env_backend="claude",
        env_model_for_claude="",
        env_model_for_codex="",
    )
    monkeypatch.setattr(commands, "model_suggestions", AsyncMock(return_value=[]))
    server.workspace = Workspace(None)
    server.goal_ask = AsyncMock()
    await preview(console, False)
    proc = await asyncio.create_subprocess_exec(
        "node", str(Path(__file__).with_name("local_goals.cjs")), str(console.make_url("/"))
    )
    assert await proc.wait() == 0
    server.goal_ask.assert_not_called()
    assert not await server._board_items()


async def test_stable_layout_toggle_preserves_notes(console, notes, tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    monkeypatch.delenv("CCDB_CONSOLE_GOAL_TREE", raising=False)
    server.goal_ask = AsyncMock()
    await preview(console, False)

    def contents():
        return {p: p.read_bytes() for p in notes.rglob("*.md")}

    before = contents()
    for tree in (True, False, True):
        board = (await (await console.get(URL + "/board", headers=AUTH)).json())["board"]
        actions = {a["id"]: a for a in board["actions"]}
        assert ("refresh" in actions) is tree
        switch = actions["layout"]
        assert switch["confirm"]
        response = await console.post(
            URL + "/actions", headers=WRITE, json=dict(id="layout", token=switch["token"])
        )
        assert response.status == 200
        assert contents() == before
        server.goal_ask.assert_not_called()
