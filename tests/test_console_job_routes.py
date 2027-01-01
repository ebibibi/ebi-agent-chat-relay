"""Private jobs through the real Console: seen and controlled by ID, never defined there (#2847)."""

from __future__ import annotations

import asyncio
import json
import os
import time
from unittest.mock import AsyncMock

import pytest

from claude_discord import automation_routes
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.push import PushNotifier
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.jobs import host
from claude_discord.jobs.host import hosting
from tests.console_http import console_api, console_http
from tests.console_sessions import AUTH, TOKEN, WRITE

URL = "/console/api/schedules"
COMMANDS = f"{URL}/commands"
pytestmark = pytest.mark.skipif(os.name != "posix", reason="the example commands use a shell")


@pytest.fixture(autouse=True)
def own_home(tmp_path, monkeypatch):
    """Jobs start in the home folder by default, and a build machine may have none."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))


JOBS = """
[jobs.report]
name = "Example report"
group = "Reports"
command = ["bash", "-c", "echo made the report; exit ${FAIL:-0}", "hidden-argument"]
[[jobs.report.schedules]]
time = "04:00"

[jobs.long]
command = ["bash", "-c", "echo begun; sleep 300"]
"""


@pytest.fixture
async def console(tmp_path, monkeypatch):
    for name in (automation_routes.JOBS_URL_ENV, "CCDB_JOBS_DIR", "CCDB_JOBS_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", "")
    folder = tmp_path / "jobs.d"
    folder.mkdir(mode=0o700)
    write(folder, JOBS)
    work = WorkItemRepository(str(tmp_path / "console.db"))
    await work.init_db()
    server = ConsoleServer(
        console_api(), work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0
    )
    server.folder = folder
    return server


def write(folder, text, name="jobs.toml"):
    path = folder / name
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)
    os.utime(path, (time.time() - 60,) * 2)


async def listed(client) -> dict:
    answer = await client.get(URL, headers=AUTH)
    assert answer.status == 200
    body = await answer.json()
    body["rows"] = {row["id"]: row for row in body["schedules"] if row["source"] == "command"}
    return body


async def eventually(client, check, seconds=15):
    end = time.monotonic() + seconds
    while not check(found := await listed(client)):
        assert time.monotonic() < end, found
        await asyncio.sleep(0.1)
    return found


def started(body) -> bool:
    """The engine has read the files and planned the first run."""
    rows = body["rows"]
    return (
        body["command_engine"]["state"] == "running"
        and len(rows) == 2
        and rows["report"]["next_run_at"] is not None
    )


async def test_see_run_read_the_log_and_stop(console):
    async with console_http(console) as client:
        console.jobs.start()
        body = await eventually(client, started)
        row = body["rows"]["report"]
        assert (row["key"], row["name"], row["group"], row["state"]) == (
            "command:report",
            "Example report",
            "Reports",
            "active",
        )
        assert row["rule"] == {"type": "daily", "time": "04:00"} and row["next_run_at"]
        assert body["command_engine"]["host"] == "console" and body["problems"] == []
        assert "hidden-argument" not in json.dumps(body)

        assert (await client.post(f"{COMMANDS}/report/run", headers=WRITE, json={})).status == 202
        body = await eventually(
            client, lambda b: (b["rows"]["report"]["last_run"] or {}).get("finished_at")
        )
        last = body["rows"]["report"]["last_run"]
        assert (last["status"], last["trigger"], last["exit_code"]) == ("success", "manual", 0)
        runs = await (await client.get(f"{URL}/runs?schedule=command:report", headers=AUTH)).json()
        narrowed = await client.get(f"{URL}/runs?source=command", headers=AUTH)
        assert narrowed.status == 200
        assert {run["source"] for run in (await narrowed.json())["runs"]} == {"command"}
        assert [run["ref"] for run in runs["runs"]] == [last["ref"]] and runs["runs"][0]["has_log"]
        log = await client.get(f"{COMMANDS}/runs/{last['ref']}/log", headers=AUTH)
        assert log.headers["Cache-Control"] == "no-store"
        assert (await log.json())["text"] == "made the report\n"

        assert (await client.post(f"{COMMANDS}/long/run", headers=WRITE, json={})).status == 202
        body = await eventually(client, lambda b: b["rows"]["long"]["running"])
        assert (await client.post(f"{COMMANDS}/long/run", headers=WRITE, json={})).status == 409
        assert (await client.post(f"{COMMANDS}/long/stop", headers=WRITE, json={})).status == 202
        body = await eventually(client, lambda b: not b["rows"]["long"]["running"])
        assert body["rows"]["long"]["last_run"]["status"] == "cancelled"
        assert (await client.post(f"{COMMANDS}/long/stop", headers=WRITE, json={})).status == 409


async def test_a_failure_needs_attention_until_checked(console, monkeypatch):
    monkeypatch.setenv("FAIL", "3")
    async with console_http(console) as client:
        console.jobs.start()
        await eventually(client, started)
        await client.post(f"{COMMANDS}/report/run", headers=WRITE, json={})
        body = await eventually(client, lambda b: b["rows"]["report"]["attention"])
        assert body["attention"] == 1
        last = body["rows"]["report"]["last_run"]
        assert (last["status"], last["error"], last["exit_code"]) == ("failed", "Exit code 3.", 3)
        failed = await (await client.get(f"{URL}/runs?status=failed", headers=AUTH)).json()
        assert [run["schedule"] for run in failed["runs"]] == ["command:report"]


async def test_nothing_from_a_request_defines_a_job(console):
    async with console_http(console) as client:
        console.jobs.start()
        await eventually(client, started)
        before = (await listed(client))["rows"]
        for body in (
            {},
            {"enabled": 1},
            {"command": ["sh"]},
            {"enabled": True, "command": ["sh"]},
            {"enabled": True, "working_dir": "/"},
            {"enabled": True, "schedules": []},
        ):
            answer = await client.patch(f"{COMMANDS}/report", headers=WRITE, json=body)
            assert answer.status == 400, body
        for body in ({"command": ["sh"]}, {"args": ["x"]}, {"env": {"A": "1"}}, []):
            answer = await client.post(f"{COMMANDS}/report/run", headers=WRITE, json=body)
            assert answer.status == 400, body
        assert (await client.post(COMMANDS, headers=WRITE, json={})).status in (404, 405)
        assert (await client.put(f"{COMMANDS}/new", headers=WRITE, json={})).status in (404, 405)
        for job_id in ("unknown", "..%2Fjobs", "A", "report%00"):
            url = f"{COMMANDS}/{job_id}"
            assert (await client.patch(url, headers=WRITE, json={"enabled": True})).status == 404
            assert (await client.post(f"{url}/run", headers=WRITE, json={})).status == 404
        for ref in ("0", "999", "..%2F1", "1.log"):
            assert (await client.get(f"{COMMANDS}/runs/{ref}/log", headers=AUTH)).status == 404
        assert (await listed(client))["rows"] == before


async def test_every_route_needs_the_sign_in_and_writes_the_header(console):
    async with console_http(console) as client:
        for method, path in (
            ("PATCH", "/report"),
            ("POST", "/report/run"),
            ("POST", "/report/stop"),
            ("GET", "/runs/1/log"),
        ):
            assert (await client.request(method, COMMANDS + path, json={})).status == 401
            if method != "GET":
                answer = await client.request(method, COMMANDS + path, json={}, headers=AUTH)
                assert answer.status == 403


async def test_pause_and_resume(console):
    async with console_http(console) as client:
        console.jobs.start()
        await eventually(client, started)
        url = f"{COMMANDS}/report"
        assert (await client.patch(url, headers=WRITE, json={"enabled": False})).status == 200
        row = (await listed(client))["rows"]["report"]
        assert (row["state"], row["next_run_at"]) == ("paused", None)
        assert (await client.patch(url, headers=WRITE, json={"enabled": True})).status == 200
        await eventually(client, lambda b: b["rows"]["report"]["next_run_at"])


async def test_a_broken_file_is_shown_and_its_jobs_stay(console, monkeypatch):
    monkeypatch.setattr("claude_discord.jobs.engine.SCAN_SECONDS", 0.2)
    async with console_http(console) as client:
        console.jobs.start()
        await eventually(client, started)
        write(console.folder, "[jobs.report")
        body = await eventually(client, lambda b: b["problems"])
        assert set(body["rows"]) == {"report", "long"}
        assert "jobs.toml: not valid TOML" in body["problems"][0]
        assert body["command_engine"]["problems"][0]["kept"] is True


async def test_controls_an_engine_in_another_process_and_says_when_it_is_gone(console, monkeypatch):
    monkeypatch.setattr(host, "BEAT_SECONDS", 0.2)
    async with console_http(console) as client:
        stop = asyncio.Event()
        async with hosting(console.jobs.paths, "process") as engine:
            console.jobs.start()
            serving = asyncio.create_task(engine.serve(stop))
            body = await eventually(client, started)
            assert body["command_engine"]["host"] == "process"
            await client.post(f"{COMMANDS}/long/run", headers=WRITE, json={})
            await eventually(client, lambda b: b["rows"]["long"]["running"])
            # An engine that died this moment: its heartbeat gets old, the run has no end.
            stop.set()
            await serving
            await engine.beat(time.time() - host.STALE_SECONDS - 1)
            body = await eventually(client, lambda b: b["problems"])
            assert "not running" in body["problems"][0]
            assert body["command_engine"]["state"] == "stopped"
            row = body["rows"]["long"]
            assert not row["running"] and row["last_run"]["status"] == "unknown"
            answer = await client.post(f"{COMMANDS}/report/run", headers=WRITE, json={})
            assert answer.status == 503


async def test_a_relay_without_private_jobs_stays_as_it_was(console):
    (console.folder / "jobs.toml").unlink()
    async with console_http(console) as client:
        console.jobs.start()
        body = await listed(client)
        assert body["rows"] == {} and body["problems"] == []
        assert body["command_engine"]["state"] == "unused"
        assert not console.jobs.paths.database.exists()


async def test_a_notice_has_the_name_and_the_status_only():
    push = PushNotifier.__new__(PushNotifier)
    push._quiet, push._deliver = AsyncMock(return_value=None), AsyncMock(return_value=1)
    push._clock = lambda: 0
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("claude_discord.console.push.audible", lambda events, *_: events)
        await push.job_notice("report", "Example report", "timeout")
        await push.job_notice(None, "", "stopped")
    job, engine = (call.args[0][0] for call in push._deliver.await_args_list)
    assert (job.title, job.text, job.url) == ("Example report", "timeout", "/#schedules")
    assert engine.title == "Private jobs" and "stopped" in engine.text
