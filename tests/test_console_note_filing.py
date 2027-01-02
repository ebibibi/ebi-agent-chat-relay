"""The note filing job: what the screen offers depends on the installation found (#2848)."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from claude_discord.console import note_filing
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.schedules import _changes
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.models import init_db
from claude_discord.database.settings_repo import SettingsRepository
from tests.console_http import console_api, console_http

TOKEN = "G" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}
ROUTINES = "/console/api/automation/routines"
JOB = f"{ROUTINES}/note-filing"
CHOICE = "/console/api/schedules/note-filing"
posix = pytest.mark.skipif(os.name != "posix", reason="the job runs on POSIX only")


@pytest.fixture
async def home(tmp_path, monkeypatch):
    """A person's computer with nothing installed, and the Console started on it."""
    for name in (
        "CCDB_WORKSPACE_CONSUMER",
        "CCDB_WORKSPACE_PLUGIN_ROOT",
        "EBI_WORKSPACE_PLUGIN_DIR",
        "CLAUDE_CONFIG_DIR",
        "CODEX_HOME",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(note_filing, "CACHE_SECONDS", 0)
    vault = tmp_path / "notes"
    (vault / "02_Contexts").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(vault)], check=True)
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(vault))
    db = WorkItemRepository(str(tmp_path / "console.db"))
    await db.init_db()

    await init_db(str(tmp_path / "settings.db"))
    settings = SettingsRepository(str(tmp_path / "settings.db"))

    def console():
        api = console_api()
        api.components.backend_settings = SimpleNamespace(repo=settings)
        auth = ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN))
        return console_http(ConsoleServer(api, db, auth, port=0))

    return SimpleNamespace(path=tmp_path, vault=vault, console=console)


def install(home, *, version="2.5.0", answer=None, scope="user", name="ebi-workspace", where=None):
    """A stand-in for the product: the documented files, none of its code."""
    plugin = where or home.path / "installed" / version
    (plugin / "scripts").mkdir(parents=True, exist_ok=True)
    (plugin / "skills").mkdir(exist_ok=True)
    (plugin / ".claude-plugin").mkdir(exist_ok=True)
    manifest = {"name": name, "version": version}
    (plugin / ".claude-plugin/plugin.json").write_text(json.dumps(manifest))
    script(plugin, answer or {"status": "disabled"})
    if version < "2.5":
        (plugin / "scripts/deliver.sh").unlink()
    registry = home.path / ".claude/plugins/installed_plugins.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    entry = {"scope": scope, "installPath": str(plugin), "version": version}
    registry.write_text(json.dumps({"plugins": {"ebi-workspace@example": [entry]}}))
    return plugin


def script(plugin, said, before=""):
    ready = isinstance(said, dict) and said.get("status") == "ready"
    (plugin / "scripts/deliver.sh").write_text(
        f"""{before}
if test "$1" = readiness; then
  test -z "${{EBI_WORKSPACE_DELIVERY-}}" || exit 9
  echo '{json.dumps(said)}'; exit {0 if ready else 1}
fi
echo "$*" >> "{plugin}/asked"
test "$1" = consume && test "$EBI_WORKSPACE_DELIVERY" = consumer || exit 9
echo '{{"status":"drained"}}'
"""
    )


def answer(*reasons, **more):
    status = "unavailable" if reasons else "ready"
    said = {"status": status, "schema": 1, "features": ["consume", "exclusive"]}
    return {**said, "reasons": list(reasons), "notices": [], "last_pass": None, **more}


async def row(client):
    response = await client.get("/console/api/schedules", headers=AUTH)
    data = await response.json()
    found = [r for r in data["schedules"] if r.get("provider")]
    assert len(found) == 1, "listed once, whatever is installed"
    assert found[0]["standard"]
    assert not found[0]["attention"]
    assert data["attention"] == 0
    return found[0]


async def provider(client):
    found = (await row(client))["provider"]
    return found["state"], found["reason"]


async def switch(client, on=True):
    return (await client.put(JOB, headers=WRITE, json={"enabled": on})).status


async def listed(client):
    data = await (await client.get(ROUTINES, headers=AUTH)).json()
    return {job["id"] for job in data["routines"]}


async def test_without_the_product_the_job_is_listed_and_cannot_be_switched_on(home):
    async with home.console() as client:
        state, _ = await provider(client)
        assert state == "missing"
        assert await switch(client) == 409
        assert (await client.post(f"{JOB}/run", headers=WRITE, json={})).status == 409
        assert "note-filing" not in await listed(client), "no dead switch on the details screen"
        assert (await row(client))["state"] == "paused"


@posix
async def test_an_older_version_is_not_a_missing_one(home):
    async with home.console() as client:
        install(home, version="2.4.0")
        found = (await row(client))["provider"]
        assert found == {
            "state": "outdated",
            "reason": None,
            "version": "2.4.0",
            "contexts": None,
        }
        assert await switch(client) == 409


@posix
async def test_switch_on_without_a_restart_and_keep_the_choice(home):
    async with home.console() as client:
        assert (await provider(client))[0] == "missing"
        install(home, answer=answer())
        assert await provider(client) == ("ready", None)
        assert await switch(client) == 200
        assert (await client.post(f"{JOB}/run", headers=WRITE, json={})).status == 200
        async with asyncio.timeout(10):
            while (await row(client))["running"]:
                await asyncio.sleep(0.02)
        assert (await row(client))["last_run"]["status"] == "success"
    async with home.console() as client:
        assert (await row(client))["state"] == "active"
        assert await switch(client, on=False) == 200
    async with home.console() as client:
        assert (await row(client))["state"] == "paused"


@posix
async def test_a_removed_product_raises_no_alarm_and_can_be_switched_off(home):
    install(home, answer=answer())
    async with home.console() as client:
        assert await switch(client) == 200
        (home.path / ".claude/plugins/installed_plugins.json").unlink()
        found = await row(client)
        assert (found["state"], found["provider"]["state"]) == ("active", "missing")
        assert "note-filing" in await listed(client)
        assert await switch(client, on=False) == 200
        assert "note-filing" not in await listed(client)


@posix
@pytest.mark.parametrize(
    ("said", "expected"),
    [
        (answer("not_git"), ("blocked", "not_git")),
        (answer("wrong_branch"), ("blocked", "branch")),
        (answer("python_unavailable", features=[]), ("blocked", "tools")),
        (answer("/home/someone/notes"), ("blocked", "unknown")),
        (answer(["odd"]), ("blocked", "unknown")),
        (answer(schema=2), ("blocked", "newer")),
        (answer(features=[]), ("outdated", None)),
        ({"status": "disabled"}, ("outdated", None)),
        (["surprise"], ("blocked", "no_answer")),
    ],
)
async def test_only_known_answers_get_through(home, said, expected):
    install(home, answer=said)
    async with home.console() as client:
        assert await provider(client) == expected
        assert await switch(client) == 409


@posix
async def test_a_plugin_that_fails_or_hangs_is_not_offered(home, monkeypatch):
    plugin = install(home, answer=answer())
    monkeypatch.setattr(note_filing, "SUPPORT_SECONDS", 0.5)
    async with home.console() as client:
        for text in ("exit 3", "exec sleep 30"):
            (plugin / "scripts/deliver.sh").write_text(text)
            assert await provider(client) == ("blocked", "no_answer")


@posix
async def test_what_others_can_change_is_never_run(home):
    plugin = install(home, answer=answer())
    ran = home.path / "ran"
    script(plugin, answer(), before=f"touch '{ran}'")
    async with home.console() as client:
        (plugin / "scripts/deliver.sh").chmod(0o666)
        assert await provider(client) == ("blocked", "untrusted")
        (plugin / "scripts/deliver.sh").chmod(0o644)
        (plugin / "scripts").chmod(0o777)
        assert await provider(client) == ("blocked", "untrusted")
        (plugin / "scripts").chmod(0o755)
        install(home, answer=answer(), where=home.vault / "plugin")
        assert await provider(client) == ("blocked", "untrusted")
        assert not ran.exists()


@posix
async def test_a_repositorys_plugin_or_another_one_is_not_the_product(home):
    async with home.console() as client:
        install(home, answer=answer(), scope="project")
        assert (await provider(client))[0] == "missing"
        install(home, answer=answer(), name="something-else")
        assert (await provider(client))[0] == "missing"


@posix
async def test_an_installation_of_codex_counts(home):
    where = home.path / ".codex/plugins/cache/example/ebi-workspace/2.5.0"
    install(home, answer=answer(), where=where)
    (home.path / ".claude/plugins/installed_plugins.json").unlink()
    config = home.path / ".codex/config.toml"
    async with home.console() as client:
        config.write_text('[plugins."ebi-workspace@example"]\nenabled = false\n')
        assert (await provider(client))[0] == "missing"
        config.write_text('[plugins."ebi-workspace@example"]\nenabled = true\n')
        assert (await provider(client))[0] == "ready"


@posix
async def test_the_plugin_sees_no_secret_and_no_path_reaches_the_browser(home, monkeypatch):
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "sentinel")
    plugin = install(home, answer=answer())
    seen = home.path / "seen"
    script(plugin, answer(), before=f"env > '{seen}'")
    async with home.console() as client:
        shown = await row(client)
    names = dict(line.split("=", 1) for line in seen.read_text().splitlines())
    assert names["EBI_WORKSPACE_NOTES_FOLDER"] == str(home.vault.resolve())
    assert not {"DISCORD_BOT_TOKEN", "EBI_WORKSPACE_DELIVERY"} & set(names)
    assert str(home.path) not in json.dumps(shown)


@posix
async def test_two_consumers_are_not_offered(home):
    def at(**ago):
        return answer(last_pass=int((datetime.now(UTC) - timedelta(**ago)).timestamp()))

    install(home, answer=at(minutes=2))
    async with home.console() as client:
        assert await provider(client) == ("blocked", "other_consumer")
        assert await switch(client) == 409
        install(home, answer=at(hours=2))
        assert await switch(client) == 200
        # Its own run is no reason to hide the switch, on or just switched off.
        assert (await client.post(f"{JOB}/run", headers=WRITE, json={})).status == 200
        async with asyncio.timeout(10):
            while (await row(client))["running"]:
                await asyncio.sleep(0.02)
        ended = (await row(client))["last_run"]["finished_at"]
        ended = int(datetime.fromisoformat(ended).timestamp())
        install(home, answer=answer(last_pass=ended))
        assert await provider(client) == ("ready", None)
        assert await switch(client, on=False) == 200
        assert await provider(client) == ("ready", None)


async def run(client):
    assert (await client.post(f"{JOB}/run", headers=WRITE, json={})).status == 200
    async with asyncio.timeout(20):
        while (found := await row(client))["running"]:
            await asyncio.sleep(0.02)
    return found["last_run"]["status"]


async def contexts(client, on):
    body = {"contexts": on}
    return (await client.put(CHOICE, headers=WRITE, json=body)).status


@posix
async def test_new_contexts_come_in_only_by_the_owners_choice(home):
    plugin = install(home, answer=answer(features=["consume", "contexts"]))
    asked = plugin / "asked"
    async with home.console() as client:
        assert (await row(client))["provider"]["contexts"] is False
        assert await run(client) == "success"
        assert (await client.put(CHOICE, headers=AUTH, json={"contexts": True})).status == 403
        for bad in ({}, {"contexts": "yes"}, {"contexts": True, "path": "/x"}):
            assert (await client.put(CHOICE, headers=WRITE, json=bad)).status == 400
        assert await contexts(client, True) == 200
        assert await run(client) == "success"
    async with home.console() as client:
        assert (await row(client))["provider"]["contexts"] is True, "kept across restarts"
        assert await run(client) == "success"
        # A version without the feature never gets the option, whatever was chosen before.
        script(plugin, answer())
        assert (await row(client))["provider"]["contexts"] is None
        assert await contexts(client, True) == 409
        assert await run(client) == "success"
        script(plugin, answer(features=["consume", "contexts"]))
        assert await contexts(client, False) == 200
        assert await run(client) == "success"
    option = "consume --contexts"
    assert asked.read_text().splitlines() == ["consume", option, option, "consume", "consume"]


@posix
async def test_notes_queued_the_earlier_way_belong_to_their_service(home):
    install(home, answer=answer())
    git = ["git", "-C", str(home.vault)]
    who = ["-c", "user.name=T", "-c", "user.email=t@example.invalid"]
    subprocess.run([*git, *who, "commit", "-q", "--allow-empty", "-m", "base"], check=True)
    subprocess.run([*git, "update-ref", "refs/vault-ready/x", "HEAD"], check=True)
    async with home.console() as client:
        assert await provider(client) == ("blocked", "legacy")


@pytest.mark.parametrize("owner", ["external", "true"])
async def test_another_owner_set_by_the_administrator_leaves_no_switch(home, monkeypatch, owner):
    monkeypatch.setenv("CCDB_WORKSPACE_CONSUMER", owner)
    install(home, answer=answer())
    async with home.console() as client:
        assert await provider(client) == ("external", None)
        assert await switch(client) == 404


@posix
async def test_the_startup_setting_keeps_working_and_ends_with_the_setting(home, monkeypatch):
    plugin = install(home)  # a version that cannot be asked: the setting never needed it
    monkeypatch.setenv("CCDB_WORKSPACE_CONSUMER", "console")
    monkeypatch.setenv("CCDB_WORKSPACE_PLUGIN_ROOT", str(plugin))
    async with home.console() as client:
        found = await row(client)
        assert (found["id"], found["state"]) == ("workspace-delivery", "active")
        assert found["provider"]["state"] == "ready"
    monkeypatch.setenv("CCDB_WORKSPACE_PLUGIN_ROOT", str(home.path / "gone"))
    async with home.console() as client:
        assert await provider(client) == ("blocked", "setting")
    monkeypatch.delenv("CCDB_WORKSPACE_CONSUMER")
    async with home.console() as client:
        found = await row(client)
        assert (found["id"], found["state"]) == ("note-filing", "paused"), "handed over, not kept"


@posix
async def test_installed_product(home, monkeypatch):
    """Opt-in: from the switch on the screen to a note in the folder, with the real plugin."""
    product = os.getenv("TEST_WORKSPACE_PLUGIN_ROOT")
    if not product:
        pytest.skip("requires an explicitly trusted Workspace installation")
    shutil.copytree(product, home.path / "installed/real")
    registry = home.path / ".claude/plugins/installed_plugins.json"
    registry.parent.mkdir(parents=True)
    entry = {"scope": "user", "installPath": str(home.path / "installed/real")}
    registry.write_text(json.dumps({"plugins": {"ebi-workspace@example": [entry]}}))
    monkeypatch.setenv("EBI_WORKSPACE_BRANCH", "main")
    note, source = Path("02_Contexts/demo/status.md"), home.path / "session"

    def git(cwd, *args):
        done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
        return done.stdout.strip()

    git(home.vault, "symbolic-ref", "HEAD", "refs/heads/main")
    (home.vault / note).parent.mkdir()
    (home.vault / note).write_text("base\n")
    async with home.console() as client:
        assert await provider(client) == ("blocked", "not_git"), "no commit yet"
        git(home.vault, "config", "user.name", "Test")
        git(home.vault, "config", "user.email", "test@example.invalid")
        git(home.vault, "add", ".")
        git(home.vault, "commit", "-m", "base")
        assert await switch(client) == 200
        assert await run(client) == "success"
        git(home.vault, "worktree", "add", "-b", "session/demo", str(source))
        # No delivery setting: the plugin sees that a consumer runs.
        unset = ("DISCORD_THREAD_ID", "EBI_WORKSPACE_DELIVERY")
        env = {k: v for k, v in os.environ.items() if k not in unset}

        def submit():
            command = ["bash", str(home.path / "installed/real/scripts/deliver.sh")]
            tip = git(source, "rev-parse", "HEAD")
            done = subprocess.run([*command, tip], cwd=source, env=env, capture_output=True)
            assert json.loads(done.stdout)["status"] == "queued"

        (source / note).write_text("change\n")
        git(source, "commit", "-am", "change")
        submit()
        assert await run(client) == "success"
        assert (home.vault / note).read_text() == "change\n"

        def context(name):
            git(source, "checkout", "-q", "-b", f"session/{name}", "main")
            new = source / "02_Contexts" / name
            for file in ("AGENTS.md", "log.md", "single-actions.md"):
                new.mkdir(exist_ok=True)
                (new / file).write_text(f"# {name}\n")
            for folder in ("_archive", "_someday"):
                (new / folder).mkdir()
                (new / folder / ".gitkeep").touch()
            git(source, "add", ".")
            git(source, "commit", "-m", name)
            submit()

        context("reviewed")
        assert await run(client) == "pending"
        assert not (home.vault / "02_Contexts/reviewed").exists()
        assert await contexts(client, True) == 200
        context("accepted")
        assert await run(client) == "success"
        assert (home.vault / "02_Contexts/accepted/AGENTS.md").read_text() == "# accepted\n"


def test_a_job_that_runs_every_minute_does_not_bury_the_other_results():
    history = [
        {"schedule": key, "status": status, "n": n}
        for n, (key, status) in enumerate(
            [("a", "success"), ("a", "success"), ("b", "success"), ("a", "failed"), ("a", "failed")]
        )
    ]
    assert [run["n"] for run in _changes(history)] == [0, 2, 3]
