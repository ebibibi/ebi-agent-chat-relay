"""Asking the AI about the note open in the viewer (POST /workspace/note/ask)."""

from __future__ import annotations

from pathlib import Path

from claude_discord.console.note_ask import entry_for, note_brief
from claude_discord.console.workspace import Workspace
from tests.test_console_conversations import AUTH, WRITE, _settle
from tests.test_console_conversations import env as conversation_env
from tests.test_console_workspace import notes as workspace_notes

env = conversation_env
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
    await _settle(env.host)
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
    await _settle(env.host)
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
    await _settle(env.host)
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
    await _settle(env.host)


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
