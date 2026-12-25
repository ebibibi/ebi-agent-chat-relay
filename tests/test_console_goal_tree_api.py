"""The goal tree routes (ADR-0042 preview): hidden unless switched on, key-only writes."""

from __future__ import annotations

import asyncio

import pytest
from aiohttp import web

from claude_discord.console import goal_tree as gt
from claude_discord.console import goal_tree_preview as gtp
from tests.console_sessions import AUTH, WRITE, settle
from tests.console_sessions import env as env
from tests.test_console_goals_api import setup
from tests.test_console_workspace import notes as workspace_notes

notes = workspace_notes

TREE = "/console/api/goals/tree"


def preview(monkeypatch, on: bool = True) -> None:
    if on:
        monkeypatch.setenv(gt.SWITCH_ENV, "1")
    else:
        monkeypatch.setenv(gt.SWITCH_ENV, "0")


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
    # No ``status:`` in its status.md: read as active, with a note the check turns into a warning.
    assert (website["status"], website["status_note"]) == ("active", "unset")
    assert pillar["statuses"] == {"active": 1}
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
    assert [(s["path"], s["count"], s["guess"], s["archive"]) for s in data["stale_paths"]] == [
        ("Old/Website", 2, "Work/Client/Website", None)
    ]
    assert sorted(t["id"] for t in data["stale_paths"][0]["threads"]) == sorted(ids)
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
    assert [(s["path"], s["count"], s["guess"]) for s in data["stale_paths"]] == [
        ("Work/Client/Old site", 1, None)
    ]
    moved = await env.client.post(
        f"{TREE}/rebind",
        headers=WRITE,
        json={"from": "Work/Client/Old site", "to": "Work/Client/Website"},
    )
    assert moved.status == 200 and (await moved.json())["count"] == 1


# -- the layout setting (#1895, released in 6.0) --------------------------------------------

PREVIEW = "/console/api/preview/goal-tree"


async def _settings(env, tmp_path):
    from types import SimpleNamespace

    from claude_discord.database.settings_repo import SettingsRepository

    repo = SettingsRepository(str(tmp_path / "sessions.db"))
    env.console.api.components.backend_settings = SimpleNamespace(repo=repo)
    return repo


async def test_a_person_turns_the_preview_on_and_off_without_a_restart(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    monkeypatch.delenv(gt.SWITCH_ENV, raising=False)
    repo = await _settings(env, tmp_path)
    state = await (await env.client.get(PREVIEW, headers=AUTH)).json()
    assert state == {"enabled": True, "forced": False, "chosen": None, "store": True}
    assert (await env.client.get(TREE, headers=AUTH)).status == 200

    on = await env.client.post(PREVIEW, headers=WRITE, json={"enabled": True})
    assert on.status == 200
    assert (await on.json())["enabled"] is True
    assert await repo.get(gtp.SETTING_KEY) == "on"
    assert (await env.client.get(TREE, headers=AUTH)).status == 200
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert data["tree_preview"] is True

    off = await env.client.post(PREVIEW, headers=WRITE, json={"enabled": False})
    assert (await off.json()) == {"enabled": False, "forced": False, "chosen": False, "store": True}
    assert (await env.client.get(TREE, headers=AUTH)).status == 404
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert "tree_preview" not in data


async def test_the_operator_variable_forces_the_preview_on(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    await _settings(env, tmp_path)
    await env.client.post(PREVIEW, headers=WRITE, json={"enabled": False})
    state = await (await env.client.get(PREVIEW, headers=AUTH)).json()
    assert state["enabled"] is True and state["forced"] is True and state["chosen"] is False
    assert (await env.client.get(TREE, headers=AUTH)).status == 200


async def test_the_preview_setting_needs_a_sign_in_and_a_clean_body(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    monkeypatch.delenv(gt.SWITCH_ENV, raising=False)
    repo = await _settings(env, tmp_path)
    assert (await env.client.get(PREVIEW)).status == 401
    assert (await env.client.post(PREVIEW, headers=AUTH, json={"enabled": True})).status == 403
    for body in ({}, {"enabled": "yes"}, {"enabled": 1}, ["enabled"]):
        assert (await env.client.post(PREVIEW, headers=WRITE, json=body)).status == 400
    bad = await env.client.post(PREVIEW, headers=WRITE, data=b"{not json")
    assert bad.status == 400
    assert await repo.get(gtp.SETTING_KEY) is None


async def test_without_a_settings_store_the_preview_stays_off(env, notes, tmp_path, monkeypatch):
    from types import SimpleNamespace

    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch, on=False)
    env.console.api.components.backend_settings = SimpleNamespace(repo=None)
    state = await (await env.client.get(PREVIEW, headers=AUTH)).json()
    assert state == {"enabled": False, "forced": False, "chosen": None, "store": False}
    assert (await env.client.post(PREVIEW, headers=WRITE, json={"enabled": True})).status == 503
    assert (await env.client.get(TREE, headers=AUTH)).status == 404


async def test_an_unreadable_setting_reads_as_off():
    from unittest.mock import AsyncMock, MagicMock

    broken = MagicMock()
    broken.get = AsyncMock(side_effect=RuntimeError("db locked"))
    assert await gtp.active(broken) is False
    weird = MagicMock()
    weird.get = AsyncMock(return_value="maybe")
    assert await gtp.active(weird) is False


# -- the consistency check (ADR-0043) ------------------------------------------------------------
CHECK = f"{TREE}/check"


async def test_the_check_lists_mismatches_and_starts_one_thread_per_scope(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    # A thread started from the open task "🤖 Ship it #auto" finished; the task is unchecked.
    created = await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={
            "title": "🤖 Ship it #auto",
            "note": "🤖 Ship it #auto",
            "workspace_path": "Work/Client/Website",
        },
    )
    done_id = (await created.json())["item"]["id"]
    await env.console.work_repo.update(done_id, {"state": "done"})

    listed = await env.client.get(CHECK, headers=AUTH, params={"node": "f:Work/Client/Website"})
    assert listed.status == 200
    report = await listed.json()
    assert report["running"] is None
    assert report["folders"] == ["Work/Client/Website"]
    [found] = [f for f in report["findings"] if f["kind"] == "task_open_thread_done"]
    assert found["task"] == "🤖 Ship it #auto" and found["threads"][0]["id"] == done_id
    assert (await env.client.get(CHECK, headers=AUTH, params={"node": "f:nope"})).status == 404

    started = await env.client.post(
        CHECK, headers=WRITE, json={"node": "f:Work/Client/Website", "title": "🔍 Website"}
    )
    assert started.status == 201
    item = (await started.json())["item"]
    await settle(env.host)
    [run] = env.runs
    assert run.prompt.startswith("🔍 Website\n\nCheck where the notes and the threads disagree")
    assert "[GOAL TREE CHECK]" in run.prompt and "task_open_thread_done" in run.prompt
    # Like the completion follow-up: notes only, the vault's own sync saves them.
    assert "no commits or pushes" in run.prompt
    assert item["workspace_path"] == "Work/Client/Website"
    assert item["workspace_reason"] == "goal-check"

    # While it is open, a second tap answers the same thread instead of starting another.
    again = await env.client.post(CHECK, headers=WRITE, json={"node": "f:Work/Client/Website"})
    assert again.status == 200
    answer = await again.json()
    assert answer["existing"] is True and answer["item"]["id"] == item["id"]
    assert len(env.runs) == 1
    tree = await (await env.client.get(TREE, headers=AUTH)).json()
    assert tree["checks"]["f:Work/Client/Website"]["id"] == item["id"]
    # The check's own thread is not reported as a mismatch of the folder it runs in.
    report = await (await env.client.get(CHECK, headers=AUTH)).json()
    assert report["running"] is None  # the whole tree has no check yet
    ids = {t["id"] for f in report["findings"] for t in f.get("threads", [])}
    assert item["id"] not in ids

    # Once it is done, the scope can be checked again; the whole tree is its own scope.
    await env.console.work_repo.update(item["id"], {"state": "done"})
    whole = await env.client.post(CHECK, headers=WRITE, json={"node": None, "title": "🔍 All"})
    assert whole.status == 201
    await settle(env.host)
    assert len(env.runs) == 2
    assert (await whole.json())["item"]["workspace_path"] is None


async def test_the_check_is_behind_the_preview_and_a_sign_in(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch, on=False)
    assert (await env.client.get(CHECK, headers=AUTH)).status == 404
    assert (await env.client.post(CHECK, headers=WRITE, json={})).status == 404
    preview(monkeypatch)
    assert (await env.client.get(CHECK)).status == 401
    assert (await env.client.post(CHECK, headers=AUTH, json={})).status == 403
    assert (await env.client.post(CHECK, headers=WRITE, json={"node": 5})).status == 404
    assert env.runs == []


async def _bound(env, title: str, path: str) -> str:
    created = await env.client.post("/console/api/items", headers=WRITE, json={"title": title})
    item_id = (await created.json())["item"]["id"]
    await env.console.work_repo.update(item_id, {"workspace_path": path})
    return item_id


async def test_an_archived_project_is_told_apart_and_finished_threads_drop_out(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    # The archive step moved the finished project under its context's _archive folder.
    archived = notes / "02_Contexts/Work/Client/_archive/Survey"
    archived.mkdir(parents=True)
    (archived / "status.md").write_text("# Survey\n", encoding="utf-8")
    open_id = await _bound(env, "Still open", "Work/Client/Survey")
    done_id = await _bound(env, "Finished", "Work/Client/Survey")
    await env.console.work_repo.update(done_id, {"state": "done"})
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert [(s["path"], s["count"], s["guess"], s["archive"]) for s in data["stale_paths"]] == [
        ("Work/Client/Survey", 1, None, "Work/Client/_archive/Survey")
    ]
    assert [t["id"] for t in data["stale_paths"][0]["threads"]] == [open_id]
    assert data["stale"] == 1
    # Finishing the last one empties the list: an old path on a done thread is history.
    await env.console.work_repo.update(open_id, {"state": "done"})
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert data["stale_paths"] == [] and data["stale"] == 0


async def test_the_archive_lookup_stays_inside_the_folder_tree(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    # An _archive that is a symlink out of the vault is not an archive.
    outside = tmp_path / "outside" / "Survey"
    outside.mkdir(parents=True)
    (notes / "02_Contexts/Work/_archive").symlink_to(tmp_path / "outside")
    await _bound(env, "Open", "Work/Survey")
    data = await (await env.client.get(TREE, headers=AUTH)).json()
    assert [(s["path"], s["archive"]) for s in data["stale_paths"]] == [("Work/Survey", None)]


# -- bringing a scope up to date (ADR-0047) -------------------------------------------------------
REFRESH = f"{TREE}/refresh"


async def test_a_refresh_starts_one_thread_per_scope_apart_from_the_check(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    bound = await _bound(env, "Worked on the launch", "Work/Client/Website")

    started = await env.client.post(
        REFRESH, headers=WRITE, json={"node": "f:Work/Client/Website", "title": "🔄 Website"}
    )
    assert started.status == 201
    item = (await started.json())["item"]
    await settle(env.host)
    [run] = env.runs
    assert run.prompt.startswith("🔄 Website\n\nBring the notes of Website up to date")
    assert "[GOAL TREE REFRESH]" in run.prompt
    # It is told where the tree reads its milestones, and given the folder and its threads.
    assert "## マイルストーン" in run.prompt and "✅" in run.prompt
    assert '"path": "Work/Client/Website"' in run.prompt and bound in run.prompt
    assert '"name": "Launch"' in run.prompt
    assert "No commits or pushes" in run.prompt
    assert item["workspace_path"] == "Work/Client/Website"
    assert item["workspace_reason"] == "goal-refresh"

    # A second tap answers the open thread; the tree lists it apart from the checks.
    again = await env.client.post(REFRESH, headers=WRITE, json={"node": "f:Work/Client/Website"})
    assert again.status == 200
    assert (await again.json())["item"]["id"] == item["id"]
    assert len(env.runs) == 1
    tree = await (await env.client.get(TREE, headers=AUTH)).json()
    assert tree["refreshes"]["f:Work/Client/Website"]["id"] == item["id"]
    assert tree["checks"] == {}
    # A check of the same branch is its own scope, and the refresh is not its mismatch.
    check = await env.client.post(CHECK, headers=WRITE, json={"node": "f:Work/Client/Website"})
    assert check.status == 201
    await settle(env.host)
    assert len(env.runs) == 2
    assert item["id"] not in env.runs[1].prompt

    # A pillar's refresh is tagged with the pillar and covers its projects.
    [pillar] = [
        n for n in tree["nodes"].values() if n["kind"] == "pillar" and "website" in n["title"]
    ]
    whole = await env.client.post(REFRESH, headers=WRITE, json={"node": pillar["id"]})
    assert whole.status == 201
    await settle(env.host)
    data = await whole.json()
    assert data["item"]["workspace_path"] is None
    assert data["item"]["title"].startswith("🔄 Bring up to date: Launch the website")
    assert '"path": "Work/Client/Website"' in env.runs[2].prompt
    assert "02_Contexts/Work/focus.md" in env.runs[2].prompt


async def test_a_refresh_is_behind_the_preview_and_a_sign_in(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch, on=False)
    assert (await env.client.post(REFRESH, headers=WRITE, json={})).status == 404
    preview(monkeypatch)
    assert (await env.client.post(REFRESH)).status == 401
    assert (await env.client.post(REFRESH, headers=AUTH, json={})).status == 403
    assert (await env.client.post(REFRESH, headers=WRITE, json={"node": 5})).status == 404
    assert (await env.client.post(REFRESH, headers=WRITE, json={"node": "f:nope"})).status == 404
    assert env.runs == []


async def test_a_broad_refresh_starts_as_a_manager_in_parent_mode(
    env, notes, tmp_path, monkeypatch
):
    from claude_discord.parent_mode import ParentModeSettings

    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    repo = await _settings(env, tmp_path)
    settings = ParentModeSettings(repo)

    # One project: one agent, no parent mode, but it still checks the repositories.
    one = await env.client.post(REFRESH, headers=WRITE, json={"node": "f:Work/Client/Website"})
    assert one.status == 201
    await settle(env.host)
    one_key = int((await one.json())["item"]["thread_id"])
    assert await settings.thread_override(one_key) is None
    assert "MANAGER" not in env.runs[0].prompt
    assert "Do not stop at the update date" in env.runs[0].prompt

    # The whole tree: the thread is a manager before its first turn.
    whole = await env.client.post(REFRESH, headers=WRITE, json={})
    assert whole.status == 201
    await settle(env.host)
    data = await whole.json()
    key = int(data["item"]["thread_id"])
    assert await settings.thread_override(key) is True
    # It belongs to no project, so what it writes later cannot file it under one.
    started = await env.console.work_repo.get(data["item"]["id"])
    assert (started.workspace_path, started.workspace_source) == (None, "pinned")
    prompt = env.runs[1].prompt
    assert "one child thread per project" in prompt
    assert "MANAGER" in prompt and "/api/spawn" in prompt and '"notify_parent": true' in prompt
    assert "done-when" in prompt and "ONE decision request" in prompt


@pytest.mark.parametrize(("route", "other"), [(CHECK, REFRESH), (REFRESH, CHECK)])
async def test_overlapping_starts_only_block_the_same_action_and_scope(
    env, notes, tmp_path, monkeypatch, route, other
):
    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    entered, release = asyncio.Event(), asyncio.Event()

    async def hold_first(*args, **kwargs):
        if not entered.is_set():
            entered.set()
            await release.wait()
        return web.json_response({"error": "busy"}, status=503)

    monkeypatch.setattr(env.console, "_start_guarded", hold_first)
    body = {"node": "f:Work/Client/Website"}

    async def post(url, data):
        return await env.client.post(url, headers=WRITE, json=data)

    async with asyncio.timeout(10):
        first = asyncio.create_task(post(route, body))
        try:
            await entered.wait()
            duplicate = await post(route, body)
            action = route.rsplit("/", 1)[1]
            assert duplicate.status == 409
            assert await duplicate.json() == {"error": f"this {action} is already being started"}
            assert (await post(other, body)).status == 503
            assert (await post(route, {})).status == 503
        finally:
            release.set()
            await first
        assert first.result().status == 503
        assert (await post(route, body)).status == 503


async def test_cycle_blocks_both_manual_actions_after_validation(env, notes, tmp_path, monkeypatch):
    from claude_discord.console.goal_tree_api import GoalTreeRoutes

    setup(env, notes, tmp_path, monkeypatch)
    preview(monkeypatch)
    tree = GoalTreeRoutes(env.console)

    async def parse(body):
        return body, None

    monkeypatch.setattr(env.console, "_json", parse)
    async with tree.check.cycle_lock:
        for action in (tree.check, tree.refresh):
            assert (await action.start({"node": 42})).status == 404
            with pytest.raises(web.HTTPConflict):
                await action.start({})
            assert not action._locks
