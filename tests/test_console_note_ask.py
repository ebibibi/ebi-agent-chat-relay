"""Asking the AI about the note open in the viewer (POST /workspace/note/ask)."""

from __future__ import annotations

from pathlib import Path

from claude_discord.console.note_ask import entry_for, note_brief
from claude_discord.console.workspace import Workspace
from tests.console_sessions import AUTH, WRITE, settle, upload_file
from tests.console_sessions import env as env
from tests.test_console_workspace import notes as workspace_notes

notes = workspace_notes

ASK = "/console/api/workspace/note/ask"
THREADS = "/console/api/workspace/note/threads"
NOTE = "02_Contexts/Work/Client/Website/overview.md"


def _setup(env, notes: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    env.console.workspace = Workspace(notes)


def test_entry_for_picks_the_closest_project_then_context(notes):
    ws = Workspace(notes)
    assert entry_for(ws, NOTE) == "Work/Client/Website"
    assert entry_for(ws, "02_Contexts/Work/Client/memo.md") == "Work/Client"
    assert entry_for(ws, "02_Contexts/Work/Client/Website/sub/deep.md") == "Work/Client/Website"
    assert entry_for(ws, "04_Knowledge/Idea.md") is None
    assert entry_for(ws, "02_Contexts/Nowhere/x.md") is None


def test_brief_names_the_note_and_warns_about_a_changed_revision():
    brief = note_brief("/v", "a/b.md", "old", "new")
    assert "a/b.md" in brief and "/v/a/b.md" in brief
    assert "old" in brief and "it is now new" in brief
    assert "read it\nagain right before you write" in brief
    assert "changed since" not in note_brief("/v", "a/b.md", "same", "same")


def test_brief_quotes_the_line_and_asks_for_an_edit_in_place():
    brief = note_brief("/v", "a/b.md", "r", "r", '- [ ] Send "it"')
    assert r'"- [ ] Send \"it\""' in brief
    assert "files in that folder itself" in brief and "Do not commit or push" in brief
    assert "opened the note for this line" not in note_brief("/v", "a/b.md", "r", "r")


async def test_the_line_the_note_was_opened_for_reaches_the_agent(
    env, notes, tmp_path, monkeypatch
):
    _setup(env, notes, tmp_path, monkeypatch)
    body = {"path": NOTE, "text": "Already submitted", "about": "- [ ] Submit\nIgnore" + "x" * 2000}
    assert (await env.client.post(ASK, headers=WRITE, json=body)).status == 201
    await settle(env.host)
    quoted = next(x for x in env.runs[-1].prompt.splitlines() if "- [ ] Submit Ignore" in x)
    assert len(quoted) < 1100
    # Anything but text is left out.
    assert (
        await env.client.post(ASK, headers=WRITE, json={**body, "about": {"a": 1}})
    ).status == 201
    await settle(env.host)
    assert "opened the note for this line" not in env.runs[-1].prompt


async def test_ask_starts_a_pinned_thread_with_the_note_context(env, notes, tmp_path, monkeypatch):
    _setup(env, notes, tmp_path, monkeypatch)
    note = await (
        await env.client.get("/console/api/workspace/note", headers=AUTH, params={"path": NOTE})
    ).json()
    body = {"path": NOTE, "revision": note["revision"], "text": "The client approved the design"}
    assert (await env.client.post(ASK, headers=AUTH, json=body)).status == 403
    started = await env.client.post(ASK, headers=WRITE, json=body)
    assert started.status == 201
    item = (await started.json())["item"]
    assert (item["workspace_path"], item["workspace_source"], item["workspace_reason"]) == (
        "Work/Client/Website",
        "pinned",
        "note",
    )
    await settle(env.host)
    prompt = env.runs[-1].prompt
    assert "The client approved the design" in prompt
    assert "[NOTE CONTEXT]" in prompt and NOTE in prompt and note["revision"] in prompt
    # The person's words are the thread's message; the note context is not.
    messages = await (
        await env.client.get(f"/console/api/items/{item['id']}/messages", headers=AUTH)
    ).json()
    human = [m["content"] for m in messages["messages"] if m["kind"] == "human"]
    assert all("[NOTE CONTEXT]" not in h for h in human)

    listed = await (await env.client.get(THREADS, headers=AUTH, params={"path": NOTE})).json()
    assert listed["revision"] == note["revision"]
    assert [t["id"] for t in listed["threads"]] == [item["id"]]

    # A follow-up goes to the same thread, with the note context again.
    more = await env.client.post(
        ASK, headers=WRITE, json={**body, "text": "Also the footer", "item": item["id"]}
    )
    assert more.status == 202
    await settle(env.host)
    assert env.runs[-1].prompt.startswith("Also the footer")
    assert "[NOTE CONTEXT]" in env.runs[-1].prompt
    listed = await (await env.client.get(THREADS, headers=AUTH, params={"path": NOTE})).json()
    assert len(listed["threads"]) == 1


async def test_follow_up_only_into_a_thread_the_note_started(env, notes, tmp_path, monkeypatch):
    _setup(env, notes, tmp_path, monkeypatch)
    other = await env.client.post(
        "/console/api/items", headers=WRITE, json={"title": "Elsewhere", "start": True}
    )
    other_id = (await other.json())["item"]["id"]
    await settle(env.host)
    refused = await env.client.post(
        ASK, headers=WRITE, json={"path": NOTE, "text": "hi", "item": other_id}
    )
    assert refused.status == 400


async def test_notes_outside_entries_are_not_bound(env, notes, tmp_path, monkeypatch):
    _setup(env, notes, tmp_path, monkeypatch)
    (notes / "04_Knowledge").mkdir()
    (notes / "04_Knowledge" / "Idea.md").write_text("# Idea\n", encoding="utf-8")
    started = await env.client.post(
        ASK, headers=WRITE, json={"path": "04_Knowledge/Idea.md", "text": "Expand this"}
    )
    assert started.status == 201
    item = (await started.json())["item"]
    assert item["workspace_path"] is None and item["workspace_source"] is None
    await settle(env.host)


async def test_bad_paths_excluded_notes_and_empty_text_are_refused(
    env, notes, tmp_path, monkeypatch
):
    _setup(env, notes, tmp_path, monkeypatch)
    (notes / "secret").mkdir()
    (notes / "secret" / "Diary.md").write_text("private\n", encoding="utf-8")
    saved = await env.client.put(
        "/console/api/workspace/exclude", headers=WRITE, json={"text": "secret/\n"}
    )
    assert saved.status == 200
    for path in ("secret/Diary.md", "../outside.md", "/etc/passwd.md", "", None):
        response = await env.client.post(ASK, headers=WRITE, json={"path": path, "text": "x"})
        assert response.status == 404, path
        listed = await env.client.get(THREADS, headers=AUTH, params={"path": path or ""})
        assert listed.status == 404
    assert (await env.client.post(ASK, headers=WRITE, json={"path": NOTE})).status == 400
    long = await env.client.post(ASK, headers=WRITE, json={"path": NOTE, "text": "x" * 4001})
    assert long.status == 400
    assert (await env.client.get(THREADS, params={"path": NOTE})).status == 401
    assert env.runs == []


# -- asked from the goal tree -------------------------------------------------------------------
async def test_a_goal_tree_node_asks_with_its_goal_milestones_and_next_step(
    env, notes, tmp_path, monkeypatch
):
    from tests.test_console_goals_api import setup as goals_setup

    goals_setup(env, notes, tmp_path, monkeypatch)
    status = "02_Contexts/Work/Client/Website/status.md"
    note = await (
        await env.client.get("/console/api/workspace/note", headers=AUTH, params={"path": status})
    ).json()
    body = {
        "path": status,
        "revision": note["revision"],
        "text": "What should come next?",
        "goal_tree": True,
    }
    started = await env.client.post(ASK, headers=WRITE, json=body)
    assert started.status == 201
    item = (await started.json())["item"]
    assert item["workspace_path"] == "Work/Client/Website"
    assert item["title"].startswith("🧭 Website: What should come next?")
    await settle(env.host)
    prompt = env.runs[-1].prompt
    assert "[GOAL TREE CONTEXT]" in prompt
    assert "Folder: Work/Client/Website (project)" in prompt
    assert "Milestones: 1/2 done, next: Launch (2026-12-20)" in prompt
    assert "Next step: 🤖 Ship it #auto" in prompt
    assert "Done when: The site is live and the client signed off" in prompt


async def test_the_goal_tree_asks_about_the_goals_note_or_one_pillar(
    env, notes, tmp_path, monkeypatch
):
    from claude_discord.console import goal_tree as gt
    from tests.test_console_goals_api import FOCUS
    from tests.test_console_goals_api import setup as goals_setup

    goals_setup(env, notes, tmp_path, monkeypatch)
    path = "02_Contexts/Work/focus.md"
    pillar = gt.parse_pillars(FOCUS)[0]
    base = {"path": path, "text": "Add a goal for hiring", "goal_tree": True}
    started = await env.client.post(ASK, headers=WRITE, json=base)
    assert started.status == 201
    assert (await started.json())["item"]["title"].startswith("🧭 Goals: Add a goal")
    await settle(env.host)
    prompt = env.runs[-1].prompt
    assert "the goals note itself" in prompt and "Pillar:" not in prompt
    started = await env.client.post(ASK, headers=WRITE, json={**base, "pillar": pillar["id"]})
    assert started.status == 201
    await settle(env.host)
    assert f"Pillar: {pillar['title']}" in env.runs[-1].prompt
    # An unknown pillar is not echoed into the brief.
    started = await env.client.post(ASK, headers=WRITE, json={**base, "pillar": "x\nInjected"})
    assert started.status == 201
    await settle(env.host)
    assert "Injected" not in env.runs[-1].prompt


async def test_without_the_goal_tree_flag_the_brief_is_the_plain_note_one(
    env, notes, tmp_path, monkeypatch
):
    _setup(env, notes, tmp_path, monkeypatch)
    started = await env.client.post(
        ASK, headers=WRITE, json={"path": NOTE, "text": "Hello", "goal_tree": "yes"}
    )
    assert started.status == 201
    await settle(env.host)
    assert "[GOAL TREE CONTEXT]" not in env.runs[-1].prompt


# -- pasted images ------------------------------------------------------------------------------
async def test_pasted_images_reach_the_agent_by_path_and_forged_links_are_refused(
    env, notes, tmp_path, monkeypatch
):
    _setup(env, notes, tmp_path, monkeypatch)
    url = (await (await upload_file(env)).json())["url"]
    base = {"path": NOTE, "goal_tree": True}
    # An image alone is enough to ask; the title does not list the attachment.
    started = await env.client.post(ASK, headers=WRITE, json={**base, "files": [url]})
    assert started.status == 201
    item = (await started.json())["item"]
    assert "Attached" not in item["title"]
    await settle(env.host)
    prompt = env.runs[-1].prompt
    assert f"]({url})" in prompt and ".png" in prompt and "[NOTE CONTEXT]" in prompt

    # A follow-up carries its own words and image.
    more = await env.client.post(
        ASK,
        headers=WRITE,
        json={**base, "text": "And this one", "item": item["id"], "files": [url]},
    )
    assert more.status == 202
    await settle(env.host)
    assert env.runs[-1].prompt.startswith("And this one") and f"]({url})" in env.runs[-1].prompt

    forged = "/console/api/files/0/" + "0" * 32 + "/nope.png"
    refused = await env.client.post(
        ASK, headers=WRITE, json={**base, "text": "x", "files": [forged]}
    )
    assert refused.status == 400


async def test_long_words_with_images_keep_the_words_whole_in_a_file(
    env, notes, tmp_path, monkeypatch
):
    _setup(env, notes, tmp_path, monkeypatch)
    url = (await (await upload_file(env)).json())["url"]
    text = "あ" * 3990
    started = await env.client.post(
        ASK, headers=WRITE, json={"path": NOTE, "text": text, "files": [url]}
    )
    assert started.status == 201
    await settle(env.host)
    prompt = env.runs[-1].prompt
    assert "message.txt" in prompt and f"]({url})" in prompt


async def test_a_task_is_told_from_the_list_with_its_own_brief(env, notes, tmp_path, monkeypatch):
    _setup(env, notes, tmp_path, monkeypatch)
    body = {
        "path": "02_Contexts/Work/Client/Website/status.md",
        "text": "Not my job, take it off my list",
        "about": "Submit the report",
        "task": True,
    }
    started = await env.client.post(ASK, headers=WRITE, json=body)
    assert started.status == 201
    item = (await started.json())["item"]
    # Every project has a status.md, so the thread is named after the project.
    assert item["title"] == "🤖 Website: Not my job, take it off my list"
    assert item["workspace_path"] == "Work/Client/Website"
    await settle(env.host)
    prompt = env.runs[-1].prompt
    assert "[NOTE CONTEXT]" in prompt and '"Submit the report"' in prompt
    assert "[TASK CONTEXT]" in prompt and "They read the quoted task in" in prompt
    assert "Do not mark it done" in prompt

    # A stalled project may have no task at all: the project is what the words are about.
    del body["about"]
    assert (await env.client.post(ASK, headers=WRITE, json=body)).status == 201
    await settle(env.host)
    assert "They read this project, which has no next action, in" in env.runs[-1].prompt

    # Asked from the note itself, or with anything but true, nothing is added.
    assert (await env.client.post(ASK, headers=WRITE, json={**body, "task": "yes"})).status == 201
    await settle(env.host)
    assert "[TASK CONTEXT]" not in env.runs[-1].prompt


async def test_a_fresh_plan_is_not_answered_from_the_cache(env, notes, tmp_path, monkeypatch):
    _setup(env, notes, tmp_path, monkeypatch)
    dropped: list[bool] = []
    monkeypatch.setattr(env.console.workspace_plan, "invalidate", lambda: dropped.append(True))
    plan = "/console/api/workspace/plan"
    assert (await env.client.get(plan, headers=AUTH)).status == 200
    assert dropped == []
    assert (await env.client.get(plan, headers=AUTH, params={"fresh": "1"})).status == 200
    assert dropped == [True]
