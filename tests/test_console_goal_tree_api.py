"""The goal tree routes (ADR-0042 preview): hidden unless switched on, key-only writes."""

from __future__ import annotations

from claude_discord.console import goal_tree as gt
from tests.test_console_conversations import AUTH, WRITE
from tests.test_console_conversations import env as conversation_env
from tests.test_console_goals_api import setup
from tests.test_console_workspace import notes as workspace_notes

env = conversation_env
notes = workspace_notes

TREE = "/console/api/goals/tree"


def preview(monkeypatch, on: bool = True) -> None:
    if on:
        monkeypatch.setenv(gt.SWITCH_ENV, "1")
    else:
        monkeypatch.delenv(gt.SWITCH_ENV, raising=False)


async def test_off_the_tree_is_not_there_and_goals_answer_as_before(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch, on=False)
    assert (await env.client.get(TREE, headers=AUTH)).status == 404
    assert (await env.client.post(TREE, headers=WRITE, json={})).status == 404
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert "tree_preview" not in data
    preview(monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert data["tree_preview"] is True


async def test_the_tree_needs_a_sign_in(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    assert (await env.client.get(TREE)).status == 401
    assert (await env.client.post(TREE, headers=AUTH, json={})).status == 403


async def test_the_tree_reads_folders_pillars_and_threads(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    created = await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={"title": "Build the page", "workspace_path": "Work/Client/Website"},
    )
    item = (await created.json())["item"]
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    nodes = data["nodes"]
    pillar = next(n for n in nodes.values() if n["title"] == "Launch the website")
    website = nodes["f:Work/Client/Website"]
    # The note's link puts the project under the pillar; the context waits for a parent.
    assert website["parent"] == pillar["id"]
    assert website["why"] == gt.BY_NOTE
    assert website["items"] == [item["id"]]
    assert website["milestones"] == {
        "done": 1,
        "total": 2,
        "next": {"name": "Launch", "date": "2026-12-20"},
    }
    assert website["done_when"] == "The site is live and the client signed off"
    assert website["next"] == "🤖 Ship it #auto"
    assert pillar["counts"]["open"] == 1
    assert data["loose"] == ["f:Work/Client"]
    assert data["note"]["path"] == "02_Contexts/Work/focus.md"


async def test_placing_writes_only_the_key_and_undo_restores_it(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    agents = notes / "02_Contexts/Work/Client/AGENTS.md"
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    before_status = status.read_text(encoding="utf-8")
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    client = data["nodes"]["f:Work/Client"]
    put = await env.client.post(
        TREE,
        headers=WRITE,
        json={"path": "Work/Client", "value": "top", "revision": client["revision"]},
    )
    assert put.status == 200
    answer = await put.json()
    assert answer["previous"] is None and answer["value"] == "top"
    assert agents.read_text(encoding="utf-8") == "---\ngoal: top\n---\n# Client\n"
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert "f:Work/Client" in data["roots"]

    # The same revision again is stale: someone (here: us) changed the file.
    stale = await env.client.post(
        TREE,
        headers=WRITE,
        json={"path": "Work/Client", "value": "none", "revision": client["revision"]},
    )
    assert stale.status == 409
    assert (await stale.json())["revision"] == answer["revision"]

    undo = await env.client.post(
        TREE,
        headers=WRITE,
        json={"path": "Work/Client", "value": answer["previous"], "revision": answer["revision"]},
    )
    assert undo.status == 200
    assert agents.read_text(encoding="utf-8") == "# Client\n"

    # A project's key goes in status.md; its dates and other lines stay as they were.
    website = data["nodes"]["f:Work/Client/Website"]
    pillar = data["nodes"][website["parent"]]
    moved = await env.client.post(
        TREE,
        headers=WRITE,
        json={"path": "Work/Client/Website", "value": "none", "revision": website["revision"]},
    )
    assert moved.status == 200
    after = status.read_text(encoding="utf-8")
    assert after == before_status.replace(
        "updated: 2026-01-01\n", "updated: 2026-01-01\ngoal: none\n", 1
    )
    assert pillar["kind"] == "pillar"


async def test_placing_refuses_bad_input(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    revision = data["nodes"]["f:Work/Client"]["revision"]
    cases = [
        {"path": "Work/Client", "value": "not-a-goal", "revision": revision},
        {"path": "Work/Client", "value": "../x", "revision": revision},
        {"path": "../etc", "value": "top", "revision": revision},
        {"path": "Work/Nope", "value": "top", "revision": revision},
        {"path": "Work/Client", "value": "top"},
        {"value": "top", "revision": revision},
    ]
    for body in cases:
        response = await env.client.post(TREE, headers=WRITE, json=body)
        assert response.status == 400, body
    assert (notes / "02_Contexts/Work/Client/AGENTS.md").read_text(encoding="utf-8") == "# Client\n"


async def test_threads_bound_to_a_gone_folder_are_listed_and_rebound(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    ids = []
    for title in ("One", "Two"):
        created = await env.client.post("/console/api/items", headers=WRITE, json={"title": title})
        item_id = (await created.json())["item"]["id"]
        # The folder was moved in Obsidian after the thread was bound to it.
        await env.console.work_repo.update(
            item_id, {"workspace_path": "Old/Website", "workspace_source": "recorded"}
        )
        ids.append(item_id)
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert data["stale_paths"] == [
        {"path": "Old/Website", "count": 2, "guess": "Work/Client/Website"}
    ]
    assert data["stale"] == 2

    refused = await env.client.post(
        f"{TREE}/rebind", headers=WRITE, json={"from": "Work/Client", "to": "Work/Client/Website"}
    )
    assert refused.status == 400  # the source still exists
    moved = await env.client.post(
        f"{TREE}/rebind", headers=WRITE, json={"from": "Old/Website", "to": "Work/Client/Website"}
    )
    assert moved.status == 200
    answer = await moved.json()
    assert answer["count"] == 2
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert data["stale_paths"] == []
    assert sorted(data["nodes"]["f:Work/Client/Website"]["items"]) == sorted(ids)

    undo = await env.client.post(
        f"{TREE}/rebind", headers=WRITE, json={"restore": answer["restore"]}
    )
    assert undo.status == 200
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert data["stale"] == 2
    bad = await env.client.post(
        f"{TREE}/rebind", headers=WRITE, json={"restore": [{"id": "nope", "path": "x"}]}
    )
    assert bad.status == 400
    preview(monkeypatch, on=False)
    assert (await env.client.post(f"{TREE}/rebind", headers=WRITE, json={})).status == 404


async def test_a_gone_folder_under_a_living_context_is_still_stale(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    created = await env.client.post("/console/api/items", headers=WRITE, json={"title": "Old"})
    item_id = (await created.json())["item"]["id"]
    await env.console.work_repo.update(item_id, {"workspace_path": "Work/Client/Old site"})
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert data["stale_paths"] == [{"path": "Work/Client/Old site", "count": 1, "guess": None}]
    moved = await env.client.post(
        f"{TREE}/rebind",
        headers=WRITE,
        json={"from": "Work/Client/Old site", "to": "Work/Client/Website"},
    )
    assert moved.status == 200 and (await moved.json())["count"] == 1
