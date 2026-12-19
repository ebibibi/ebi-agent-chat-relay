"""Task controls on the first and later pages of a goal."""

from unittest.mock import AsyncMock

from aiohttp import web

from tests import test_goals_comparison as comparison

API = comparison.API
close_connections = comparison.close_connections
console = comparison.console
notes = comparison.notes
pair = comparison.pair
repo = comparison.repo


async def test_goal_task_pages(pair, notes, monkeypatch):
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    titles = ["Plan", "Design", "Review", "⏳🧑 Sign", "⏳ Response", "Draft"]
    titles.extend(f"Work {i} " + "作" * 190 for i in range(6, 510))
    status.write_text(
        status.read_text().replace(
            "- [ ] 🤖", "".join(f"- [ ] {title}\n" for title in titles) + "- [x] 🤖"
        )
    )
    goal = (await pair.read(API + "/goals"))["goals"][0]
    first = await pair.detail("p:" + goal["id"])
    actions = {a["id"]: a for a in first["panel"]["actions"]}
    assert actions["due0"]["form"][0]["type"] == "date"
    other = next(s for s in first["panel"]["sections"] if s["id"] == "other")
    row = other["widgets"][0]["nodes"][0]["children"][0]
    assert row["actions"] == ["run3", "done3", "due3"]
    assert row["title"] in actions["done3"]["confirm"]
    start = AsyncMock(return_value=web.json_response({"item": {"thread_id": "42"}}, status=201))
    monkeypatch.setattr(pair.client.console_server, "create_item", start)
    for name, word in [("Sign", "steps"), ("Response", "reminder")]:
        i = next(i for i in range(6) if name in actions[f"done{i}"]["confirm"])
        await pair.send(first, f"run{i}")
        assert name in (await start.call_args.args[0].json())["title"]
        assert word in (await start.call_args.args[0].json())["note"]
        assert "Do not" in (await start.call_args.args[0].json())["note"]
    reminder = await start.call_args.args[0].json()
    server = pair.client.console_server
    read = server._board_items

    async def running():
        return [
            dict(row, title=reminder["title"], thread_id="123", running=True, bucket="ai")
            for row in await read()
        ]

    with monkeypatch.context() as patch:
        patch.setattr(server, "_board_items", running)
        reopened = await pair.detail("p:" + goal["id"])
        run = next(a for a in reopened["panel"]["actions"] if a["id"] == f"run{i}")
        assert run["target"] == "123"
    page = first
    for _ in range(10):
        links = [a["id"] for a in page["panel"]["actions"] if a["id"].startswith("detail/tasks/")]
        if not links:
            break
        page = await pair.send(page, links[-1])
        if "Work 509 " in str(page["panel"]):
            break
    assert "Work 509 " in str(page["panel"])
    await pair.send(page, "due509", due="2030-02-03")
    assert "📅2030-02-03" in status.read_text()
    await pair.send(page, "done509", status=409)
    await pair.send(first, "due0", due="2030-01-01", status=409)
    await pair.send(first, "run3", status=409)
