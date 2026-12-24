"""Connecting a Workspace that was set up after the Console started."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from claude_discord.console.workspace import Workspace
from tests.console_sessions import AUTH, WRITE
from tests.console_sessions import env as env
from tests.test_console_workspace import notes as workspace_notes

notes = workspace_notes
CONNECT = "/console/api/workspace/connect"


@pytest.fixture
def config(tmp_path, monkeypatch) -> Path:
    """An empty home; returns the file Workspace setup writes the notes folder to."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    for name in ("EBI_WORKSPACE_NOTES_FOLDER", "CLAUDE_WORKSPACE_NOTES_FOLDER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("CCDB_EBI_WORKSPACE_PLUGIN", raising=False)
    file = home / ".config" / "ebi-workspace" / "notes-folder"
    file.parent.mkdir(parents=True)
    return file


def _install_plugin(home: Path) -> Path:
    plugin = home / "plugin"
    from claude_discord.console.workspace_plan import SCANNER

    (plugin / SCANNER).parent.mkdir(parents=True)
    (plugin / SCANNER).write_text("", encoding="utf-8")
    registry = home / ".claude" / "plugins" / "installed_plugins.json"
    registry.parent.mkdir(parents=True)
    installs = {"ebi-workspace@tools": [{"installPath": str(plugin)}]}
    registry.write_text(json.dumps({"plugins": installs}), encoding="utf-8")
    return plugin


async def test_a_workspace_set_up_later_connects_without_a_restart(env, notes, config):
    env.console.workspace = Workspace.discover()
    env.console.workspace_plan.workspace = env.console.workspace
    first = await env.client.post(CONNECT, headers=WRITE)
    assert (await first.json())["reason"] == "not_configured"

    config.write_text(f"{notes}\n", encoding="utf-8")
    plugin = _install_plugin(config.parents[2])
    response = await env.client.post(CONNECT, headers=WRITE)

    assert response.status == 200
    assert await response.json() == {"connected": True}
    listed = await (await env.client.get("/console/api/workspace", headers=AUTH)).json()
    assert listed["available"] and listed["entries"]
    # Everything that holds the Workspace sees it, not only the panel.
    assert env.console.workspace_plan.workspace.root == notes
    assert env.console.workspace_plan.plugin == plugin
    assert await env.console.workspace_index()


async def test_background_work_starts_once_when_connected(env, notes, config, monkeypatch):
    env.console.workspace = Workspace.discover()
    started: list[str] = []

    async def loop() -> None:
        started.append("records")

    monkeypatch.setattr(env.console, "_records_loop", loop)
    monkeypatch.setattr(env.console, "_runner", object())
    monkeypatch.setattr(
        env.console, "_start_placement", lambda ask, model: started.append(f"placement {model}")
    )

    async def ask(prompt: str) -> str | None:
        return None

    env.console._triage_ask = (ask, "small")
    config.write_text(str(notes), encoding="utf-8")
    try:
        await env.client.post(CONNECT, headers=WRITE)
        await env.client.post(CONNECT, headers=WRITE)
        assert env.console._records_task is not None
        await env.console._records_task
    finally:
        monkeypatch.setattr(env.console, "_runner", None)
    assert sorted(started) == ["placement small", "records"]


async def test_a_connected_workspace_is_left_alone(env, notes, config, tmp_path):
    env.console.workspace = connected = Workspace(notes)
    other = tmp_path / "other"
    (other / "02_Contexts").mkdir(parents=True)
    config.write_text(str(other), encoding="utf-8")
    response = await env.client.post(CONNECT, headers=WRITE)
    assert await response.json() == {"connected": True}
    assert env.console.workspace is connected
    assert connected.root == notes


async def test_connecting_needs_a_signed_in_person(env, config):
    assert (await env.client.post(CONNECT)).status == 401
    assert (await env.client.post(CONNECT, headers=AUTH)).status == 403


def test_the_reason_names_what_to_fix(config, tmp_path, monkeypatch):
    assert Workspace.discover().problem == {"reason": "not_configured"}

    missing = tmp_path / "nowhere"
    config.write_text(str(missing), encoding="utf-8")
    assert Workspace.discover().problem == {
        "reason": "missing_folder",
        "source": str(config),
        "folder": str(missing),
    }
    config.write_text("notes", encoding="utf-8")
    assert (Workspace.discover().problem or {})["reason"] == "not_absolute"

    empty = tmp_path / "empty"
    empty.mkdir()
    config.write_text(str(empty), encoding="utf-8")
    assert (Workspace.discover().problem or {})["reason"] == "not_a_workspace"

    config.write_bytes(b"\xff\xfe\xff")
    assert Workspace.discover().problem == {"reason": "unreadable", "source": str(config)}

    # The environment wins over the file, so the reason must point at it.
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(missing))
    assert (Workspace.discover().problem or {})["source"] == "EBI_WORKSPACE_NOTES_FOLDER"


def test_a_connected_workspace_has_no_problem(config, notes):
    config.write_text(str(notes), encoding="utf-8")
    found = Workspace.discover()
    assert found.root == notes
    assert found.problem is None
