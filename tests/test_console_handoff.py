from claude_discord.console.handoff import instruction, summarize
from claude_discord.console.workspace import Workspace
from tests.test_console_conversations import AUTH, WRITE
from tests.test_console_conversations import env as conversation_env
from tests.test_console_workspace import notes as workspace_notes


def entry(*labels):
    return dict(
        path="Sample",
        file="status.md",
        tasks=[dict(text=t, line=i, done=t.startswith("Done")) for i, t in enumerate(labels, 1)],
    )


def test_only_explicit_links_and_open_deadlines():
    entries = [
        entry(
            "Unrelated",
            "Other <!-- ccdb:t123 -->",
            "Done <!-- ccdb:t12 -->",
            "🤖 Draft 📅2030-02-02 <!-- ccdb:t12 -->",
            "🧑 Read 📅2030-01-01 <!-- ccdb:t12 -->",
        )
    ]
    report = summarize(entries, [dict(id="t12"), dict(id="t1"), dict(id="t123")])
    assert report["t1"]["open"] is None
    assert report["t12"]["open"] == 2
    assert report["t12"]["earliest"] == "2030-01-01"
    assert [r["line"] for r in report["t12"]["tasks"]] == [3, 4, 5]
    assert report["t12"]["tasks"][1]["text"] == "🤖 Draft 📅2030-02-02"
    assert summarize([entry("Done <!-- ccdb:t12 -->")], [dict(id="t12")])["t12"]["open"] == 0
    assert "<!-- ccdb:t12 -->" in instruction("t12")


def test_started_task_requires_unique_full_text_and_provenance():
    item = dict(id="c123", workspace_path="Sample", workspace_reason="task", note="Read")
    assert summarize([entry("Read")], [item])["c123"]["open"] == 1
    assert summarize([entry("Read", "Read")], [item])["c123"]["open"] is None
    assert (
        summarize([entry("Read")], [dict(item, workspace_reason="parent")])["c123"]["open"] is None
    )


env = conversation_env
notes = workspace_notes


async def test_read_only_handoff_after_launch(env, notes):
    env.console.workspace = Workspace(notes)
    entry = env.console.workspace.entry("Work/Client/Website")
    payload = {
        "path": entry["path"],
        "revision": entry["revision"],
        "line": entry["tasks"][0]["line"],
    }
    response = await env.client.post("/console/api/workspace/run", json=payload, headers=WRITE)
    key = (await response.json())["item"]["id"]
    assert instruction(key) in await env.console._workspace_brief(key)
    url = "/console/api/workspace/handoff"
    assert (await env.client.post(url, json={"ids": [key]}, headers=AUTH)).status == 403
    response = await env.client.post(url, json={"ids": [key]}, headers=WRITE)
    assert (await response.json())[key]["open"] == 1
    assert env.console.workspace.entry(entry["path"]) == entry
