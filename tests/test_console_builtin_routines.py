"""Built-in routines stay bound to one Console and never start agents."""

import asyncio
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from tests.console_http import console_api, console_http

TOKEN = "G" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}
URL = "/console/api/automation/routines"


async def jobs(client):
    response = await client.get(URL, headers=AUTH)
    assert response.status == 200
    return {j["id"]: j for j in (await response.json())["routines"]}


async def run(client, key):
    response = await client.post(f"{URL}/{key}/run", headers=WRITE, json={})
    assert response.status == 200
    async with asyncio.timeout(5):
        while (job := (await jobs(client))[key])["running"]:
            await asyncio.sleep(0.01)
    return job["history"][0]["status"]


@pytest.fixture
async def standalone(tmp_path, monkeypatch):
    monkeypatch.delenv("CCDB_WORKSPACE_CONSUMER", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))  # no plugin of the person running the tests
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path))
    db = WorkItemRepository(str(tmp_path / "console.db"))
    await db.init_db()

    def build():
        api = console_api()
        api.components.backend_settings = SimpleNamespace(repo=AsyncMock())
        return ConsoleServer(api, db, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)

    return build


async def test_local_review_needs_no_vault_or_model(standalone):
    server = standalone()
    server.workspace.root = None
    store = server._settings_repo()
    store.get.return_value = json.dumps({"demo": {"complete": True}})
    server._board_items = AsyncMock(return_value=[{"tags": ["target:demo"], "status": "running"}])
    async with console_http(server) as client:
        rows = await jobs(client)
        assert "workspace-delivery" not in rows
        assert not rows["goal-check"]["enabled"]
        assert await run(client, "goal-check") == "pending"
        server._board_items.return_value[0]["status"] = "done"
        assert await run(client, "goal-check") == "success"
        store.set.assert_not_awaited()
    async with console_http(standalone()) as client:
        row = (await jobs(client))["goal-check"]
        assert not row["enabled"]
        assert [r["status"] for r in row["history"]] == ["success", "pending"]


async def test_workspace_registration_is_per_instance(standalone, monkeypatch):
    from claude_discord import workspace_adapter

    handler = AsyncMock(return_value="pending")

    def provide(register):
        register("workspace-delivery", handler, name="Delivery", interval_seconds=60)

    with monkeypatch.context() as patch:
        patch.setenv("CCDB_WORKSPACE_CONSUMER", "console")
        patch.setattr(workspace_adapter, "register_workspace_delivery", provide)
        async with console_http(standalone()) as client:
            assert await run(client, "workspace-delivery") == "pending"
            handler.assert_awaited_once()
    async with console_http(standalone()) as client:
        assert "workspace-delivery" not in await jobs(client)


async def test_second_console_keeps_http_without_owning_the_timer(standalone):
    async with console_http(standalone()) as first, console_http(standalone()) as second:
        assert "goal-check" in await jobs(first)
        assert (await second.get(URL, headers=AUTH)).status == 503
        assert (await second.post(f"{URL}/goal-check/run", headers=WRITE, json={})).status == 503
        assert (await second.get(URL)).status != 503  # still authenticated
        assert not (await jobs(first))["goal-check"]["history"]
    async with console_http(standalone()) as third:
        assert "goal-check" in await jobs(third)


@pytest.mark.parametrize("conflict", [False, True])
async def test_installed_plugin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    conflict: bool,
    standalone,
) -> None:
    """Opt-in compatibility check against an operator-supplied installation."""
    plugin = os.getenv("TEST_WORKSPACE_PLUGIN_ROOT")
    if not plugin:
        pytest.skip("requires an explicitly trusted Workspace installation")
    vault, source = tmp_path / "notes", tmp_path / "session"
    path = Path("02_Contexts/demo/status.md")
    (vault / path.parent).mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CCDB_WORKSPACE_CONSUMER", "console")
    monkeypatch.setenv("CCDB_WORKSPACE_PLUGIN_ROOT", plugin)
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(vault))
    monkeypatch.setenv("EBI_WORKSPACE_BRANCH", "main")
    env = {
        k: os.environ[k]
        for k in ("PATH", "HOME", "EBI_WORKSPACE_NOTES_FOLDER", "EBI_WORKSPACE_BRANCH")
    }
    env["EBI_WORKSPACE_DELIVERY"] = "queue"

    def git(cwd: Path, *args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=cwd, env=env, text=True).strip()

    git(vault, "init", "-b", "main")
    git(vault, "config", "user.name", "Test")
    git(vault, "config", "user.email", "test@example.invalid")
    (vault / path).write_text("base\n")
    git(vault, "add", ".")
    git(vault, "commit", "-m", "base")
    async with console_http(standalone()) as client:
        job = "workspace-delivery"
        assert (await jobs(client))[job]["enabled"]
        assert await run(client, job) == "success"
        git(vault, "worktree", "add", "-b", "session/demo", str(source))
        (source / path).write_text("change\n")
        git(source, "commit", "-am", "change")
        tip = git(source, "rev-parse", "HEAD")
        command = ["bash", str(Path(plugin) / "scripts/deliver.sh")]
        subprocess.run([*command, tip], cwd=source, env=env, check=True)

        def status() -> int:
            return subprocess.run([*command, "status", tip], cwd=source, env=env).returncode

        git(vault, "update-ref", "refs/vault-ready/example", "HEAD")
        assert await run(client, job) == "pending"
        assert "stopped" in caplog.messages[-1]
        assert status() == 8
        git(vault, "update-ref", "-d", "refs/vault-ready/example")
        git(vault, "update-ref", "refs/ebi-workspace/review/old", "HEAD")
        (vault / path).write_text("other\n")
        assert await run(client, job) == "pending"
        assert status() == 8
        assert "pending" in caplog.messages[-1]
        assert (vault / path).read_text() == "other\n"
        if conflict:
            git(vault, "commit", "-am", "other")
            assert await run(client, job) == "pending"
            assert "conflict" in caplog.messages[-1]
            assert status() == 1
            assert (vault / path).read_text() == "other\n"
        else:
            (vault / path).write_text("base\n")
            assert await run(client, job) == "success"
            assert status() == 0
            assert (vault / path).read_text() == "change\n"
