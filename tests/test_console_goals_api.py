"""The goals routes: read the note with the board's threads, write edits back safely."""

from __future__ import annotations

from claude_discord.console import goals as gl
from claude_discord.console.workspace import Workspace
from tests.test_console_conversations import AUTH, WRITE
from tests.test_console_conversations import env as conversation_env
from tests.test_console_workspace import notes as workspace_notes

env = conversation_env
notes = workspace_notes

FOCUS = """# Focus

## Goals

### 1️⃣ Launch the website
- **Done when**: the client signs off
- **Due**: 2026-12-20
- see [[02_Contexts/Work/Client/Website/status|website]]

### 2️⃣ Hire someone
"""


def setup(env, notes, tmp_path, monkeypatch, *, configured: bool = True) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.delenv(gl.CONFIG_ENV, raising=False)
    monkeypatch.delenv(gl.LIMIT_ENV, raising=False)
    (notes / "02_Contexts" / "Work" / "focus.md").write_text(FOCUS, encoding="utf-8")
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    status.write_text(
        status.read_text(encoding="utf-8")
        + "## マイルストーン\n| マイルストーン | 目標日 | 状態 |\n|---|---|---|\n"
        "| Design | 2026-11-01 | ✅ |\n| Launch | 2026-12-20 | ⬜ |\n",
        encoding="utf-8",
    )
    (notes / "02_Contexts/Work/Client/Website/overview.md").write_text(
        "# Website\n\n## ゴール・完了条件\n\n- The site is live and the client signed off\n",
        encoding="utf-8",
    )
    env.console.workspace = Workspace(notes)
    if configured:
        gl.save_config("02_Contexts/Work/focus.md", 5)


async def test_goals_need_a_workspace_and_a_configured_note(env, notes, tmp_path, monkeypatch):
    env.console.workspace = Workspace(None)
    assert (await env.client.get("/console/api/goals")).status == 401
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert data == {"available": False, "reason": "workspace"}
    setup(env, notes, tmp_path, monkeypatch, configured=False)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert data == {"available": False, "reason": "config"}
    bad = await env.client.put(
        "/console/api/goals/config", headers=WRITE, json={"note": "02_Contexts/none.md"}
    )
    assert bad.status == 400
    ok = await env.client.put(
        "/console/api/goals/config",
        headers=WRITE,
        json={"note": "02_Contexts/Work/focus.md", "limit": 5},
    )
    assert ok.status == 200
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert data["available"] is True and data["limit"] == 5


async def test_goal_shows_projects_milestones_and_threads(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    created = await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={"title": "Build the page", "workspace_path": "Work/Client/Website"},
    )
    item = (await created.json())["item"]
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    launch, hire = data["goals"]
    assert launch["title"] == "Launch the website" and launch["due"] == "2026-12-20"
    assert launch["done_when"] == "the client signs off"
    assert launch["projects"] == [
        {
            "path": "Work/Client/Website",
            "name": "Website",
            "milestones": {"done": 1, "total": 2, "next": {"name": "Launch", "date": "2026-12-20"}},
            "done_when": "The site is live and the client signed off",
            "defined": True,
        }
    ]
    assert data["activity"]["started"] == 1 and data["activity"]["unplaced"] == 0
    assert launch["items"] == [item["id"]]
    assert hire["items"] == [] and data["active"] == 2

    # A person moves the thread to another goal with a tag.
    patched = await env.client.patch(
        f"/console/api/items/{item['id']}",
        headers=WRITE,
        json={"tags": [f"goal:{hire['id']}"]},
    )
    assert patched.status == 200
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert data["goals"][1]["items"] == [item["id"]]
    assert data["goals"][1]["why_placed"] == {item["id"]: "chosen"}


async def test_edits_write_back_with_revision_checks(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    revision = data["note"]["revision"]
    hire = data["goals"][1]
    body = {"op": "add", "title": "Write a book", "revision": revision}
    assert (await env.client.post("/console/api/goals", headers=AUTH, json=body)).status == 403
    saved = await env.client.post("/console/api/goals", headers=WRITE, json=body)
    assert saved.status == 200
    new_revision = (await saved.json())["note"]["revision"]
    text = (notes / "02_Contexts/Work/focus.md").read_text(encoding="utf-8")
    assert "### 3️⃣ Write a book" in text
    # The stale revision is refused with the note as it is now.
    stale = await env.client.post("/console/api/goals", headers=WRITE, json=body)
    assert stale.status == 409
    assert "Write a book" in (await stale.json())["current"]["text"]
    bad = await env.client.post(
        "/console/api/goals", headers=WRITE, json={"op": "zap", "revision": new_revision}
    )
    assert bad.status == 400

    # A thread put under a goal follows the goal when it is renamed.
    created = await env.client.post("/console/api/items", headers=WRITE, json={"title": "Draft"})
    item = (await created.json())["item"]
    await env.client.patch(
        f"/console/api/items/{item['id']}", headers=WRITE, json={"tags": [f"goal:{hire['id']}"]}
    )
    renamed = await env.client.post(
        "/console/api/goals",
        headers=WRITE,
        json={"op": "update", "id": hire["id"], "title": "Hire two", "revision": new_revision},
    )
    assert renamed.status == 200
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    hire2 = next(g for g in data["goals"] if g["title"] == "Hire two")
    assert hire2["items"] == [item["id"]]

    linked = await env.client.post(
        "/console/api/goals",
        headers=WRITE,
        json={
            "op": "link",
            "id": hire2["id"],
            "project": "Work/Client/Website",
            "revision": data["note"]["revision"],
        },
    )
    assert linked.status == 200
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    hire3 = next(g for g in data["goals"] if g["title"] == "Hire two")
    assert [p["path"] for p in hire3["projects"]] == ["Work/Client/Website"]


async def test_link_refuses_an_unknown_project(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    response = await env.client.post(
        "/console/api/goals",
        headers=WRITE,
        json={
            "op": "link",
            "id": data["goals"][0]["id"],
            "project": "../../etc",
            "revision": data["note"]["revision"],
        },
    )
    assert response.status == 400


async def test_work_started_from_a_goal_lands_under_it(env, notes, tmp_path, monkeypatch):
    from tests.test_console_conversations import _settle

    setup(env, notes, tmp_path, monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    hire = data["goals"][1]
    created = await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={
            "title": "Write the job ad",
            "start": True,
            "tags": [f"goal:{hire['id']}"],
            "workspace_path": "Work/Client/Website",
        },
    )
    assert created.status == 201
    item = (await created.json())["item"]
    await _settle(env.host)
    assert item["thread_id"]
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    placed = next(g for g in data["goals"] if g["id"] == hire["id"])
    assert placed["items"] == [item["id"]]
    assert placed["why_placed"] == {item["id"]: "chosen"}


async def test_goal_context_reaches_the_first_turn_and_every_reply(
    env, notes, tmp_path, monkeypatch
):
    from tests.test_console_conversations import _settle

    setup(env, notes, tmp_path, monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    hire = data["goals"][1]
    created = await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={"title": "Write the job ad", "start": True, "tags": [f"goal:{hire['id']}"]},
    )
    item = (await created.json())["item"]
    await _settle(env.host)
    first = env.runs[-1].prompt
    assert first.startswith("Write the job ad")
    assert "[GOAL CONTEXT]" in first
    assert 'work toward the goal "Hire someone"' in first
    assert str(notes / "02_Contexts/Work/focus.md") in first

    reply = await env.client.post(
        f"/console/api/items/{item['id']}/reply", headers=WRITE, json={"text": "Shorter please"}
    )
    assert reply.status == 202
    await _settle(env.host)
    assert env.runs[-1].prompt.startswith("Shorter please")
    assert '"Hire someone"' in env.runs[-1].prompt


async def test_goal_context_follows_the_project_and_the_parent(env, notes, tmp_path, monkeypatch):
    from tests.test_console_conversations import _settle

    setup(env, notes, tmp_path, monkeypatch)
    created = await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={"title": "Fix the footer", "start": True, "workspace_path": "Work/Client/Website"},
    )
    item = (await created.json())["item"]
    await _settle(env.host)
    prompt = env.runs[-1].prompt
    assert 'goal "Launch the website" (active, due 2026-12-20)' in prompt
    assert "Done when: the client signs off" in prompt
    assert "Linked project Work/Client/Website" in prompt
    assert "milestones 1/2, next: Launch 2026-12-20" in prompt

    child = await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={"title": "Check the links", "parent_id": item["id"], "start": True},
    )
    assert child.status == 201
    await _settle(env.host)
    assert '"Launch the website"' in env.runs[-1].prompt

    # A person's "no goal" removes the block.
    await env.client.patch(
        f"/console/api/items/{item['id']}", headers=WRITE, json={"tags": ["goal:none"]}
    )
    await env.client.post(
        f"/console/api/items/{item['id']}/reply", headers=WRITE, json={"text": "Next"}
    )
    await _settle(env.host)
    assert "[GOAL CONTEXT]" not in env.runs[-1].prompt


async def test_no_goals_note_means_no_goal_context(env, notes, tmp_path, monkeypatch):
    from tests.test_console_conversations import _settle

    setup(env, notes, tmp_path, monkeypatch, configured=False)
    await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={"title": "Fix the footer", "start": True, "workspace_path": "Work/Client/Website"},
    )
    await _settle(env.host)
    assert "[EBI WORKSPACE CONTEXT]" in env.runs[-1].prompt
    assert "[GOAL CONTEXT]" not in env.runs[-1].prompt


async def test_a_goal_holds_a_context_written_on_its_projects_line(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    focus = notes / "02_Contexts" / "Work" / "focus.md"
    focus.write_text(
        focus.read_text(encoding="utf-8") + "- **Projects**: Work/Client\n", encoding="utf-8"
    )
    created = await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={"title": "Call the client back", "workspace_path": "Work/Client"},
    )
    item = (await created.json())["item"]
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    launch, hire = data["goals"]
    assert hire["contexts"] == [{"path": "Work/Client", "name": "Client"}]
    assert hire["items"] == [item["id"]]
    assert hire["why_placed"] == {item["id"]: "context"}
    assert launch["contexts"] == []
    assert data["activity"]["unplaced"] == 0


async def test_goals_answer_unchanged_when_the_client_has_them(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    first = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert first["available"] is True and first["sig"]
    same = await (
        await env.client.get(f"/console/api/goals?since={first['sig']}", headers=AUTH)
    ).json()
    assert same["unchanged"] is True and "goals" not in same
    focus = notes / "02_Contexts" / "Work" / "focus.md"
    focus.write_text(focus.read_text(encoding="utf-8") + "\n## New goal\n", encoding="utf-8")
    changed = await (
        await env.client.get(f"/console/api/goals?since={first['sig']}", headers=AUTH)
    ).json()
    assert "unchanged" not in changed and changed["sig"] != first["sig"]


class _Row:
    def __init__(self, conversation_id: str, occurred_at) -> None:
        self.conversation_id = conversation_id
        self.occurred_at = occurred_at


class _Repo:
    def __init__(self, rows, fail: bool = False) -> None:
        self.rows, self.fail, self.calls = rows, fail, 0

    async def list_between(self, start, end):
        self.calls += 1
        if self.fail:
            raise RuntimeError("database is locked")
        return [r for r in self.rows if start <= r.occurred_at < end]


def _routes(repo, enabled: bool = True):
    from types import SimpleNamespace

    from claude_discord.console.goals_api import GoalRoutes

    recorder = SimpleNamespace(repo=repo, enabled=enabled)
    server = SimpleNamespace(
        api=SimpleNamespace(components=SimpleNamespace(attention_recorder=recorder))
    )
    return GoalRoutes(server)  # type: ignore[arg-type]


async def test_the_persons_last_message_per_thread_comes_from_the_attention_record():
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    repo = _Repo(
        [
            _Row("11", now - timedelta(days=3)),
            _Row("11", now - timedelta(hours=1)),
            _Row("22", now - timedelta(days=20)),
            _Row("33", now - timedelta(days=60)),
        ]
    )
    routes = _routes(repo)
    got = await routes._human_at()
    assert got is not None and set(got) == {"11", "22"}
    assert got["11"] == (now - timedelta(hours=1)).isoformat()
    # The dashboard polls: the record is read again only after a short while.
    await routes._human_at()
    assert repo.calls == 1


async def test_without_metering_the_dashboard_counts_every_thread():
    assert await _routes(_Repo([]), enabled=False)._human_at() is None
    assert await _routes(_Repo([], fail=True))._human_at() is None
    from types import SimpleNamespace

    from claude_discord.console.goals_api import GoalRoutes

    bare = GoalRoutes(SimpleNamespace(api=SimpleNamespace()))  # type: ignore[arg-type]
    assert await bare._human_at() is None


async def test_the_screen_says_which_basis_it_counted_on(env, notes, tmp_path, monkeypatch):
    setup(env, notes, tmp_path, monkeypatch)
    data = await (await env.client.get("/console/api/goals", headers=AUTH)).json()
    assert data["basis"] in ("all", "human")
    first = data["goals"][0]
    assert {"metrics", "focus", "pages", "next_step"} <= set(first)
    assert "dashboards" not in first
