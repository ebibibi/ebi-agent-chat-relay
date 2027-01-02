"""Trusted routines through the real Console guard and SQLite lifecycle."""

import asyncio
import socket
from unittest.mock import AsyncMock

import pytest

from claude_discord import routines
from claude_discord.console import note_filing
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from tests.console_http import console_api, console_http

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}
URL = "/console/api/automation/routines"


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(routines, "_registry", {})
    # Not the Ebi Workspace of the person who runs the tests.
    monkeypatch.setattr(note_filing, "installs", list)


def add(handler, **kw):
    routines.register_routine("sample", handler, name="Sample", interval_seconds=10, **kw)


async def test_guard_stop_busy_restart(tmp_path):
    started = asyncio.Event()

    async def work():
        started.set()
        await asyncio.Event().wait()

    add(work)
    with pytest.raises(ValueError):
        add(work)
    db = WorkItemRepository(str(tmp_path / "console.db"))
    await db.init_db()

    def server():
        return ConsoleServer(
            console_api(), db, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0
        )

    url = URL + "/sample"
    async with console_http(server()) as c:
        assert (await c.get(URL)).status == 401
        assert (await c.post(url + "/run", headers=AUTH, json={})).status == 403
        assert (await c.post(url + "/run", headers=WRITE, json={"cmd": "x"})).status == 400
        assert (await c.put(url, headers=WRITE, json={"enabled": 1})).status == 400
        assert (await c.put(url, headers=WRITE, json={"enabled": True})).status == 200
        assert (await c.post(url + "/run", headers=WRITE, json={})).status == 200
        await asyncio.wait_for(started.wait(), 2)
        assert (await c.post(url + "/run", headers=WRITE, json={})).status == 409
        assert (await c.put(url, headers=WRITE, json={"enabled": False})).status == 200
    async with console_http(server()) as c:
        row = (await (await c.get(URL, headers=AUTH)).json())["routines"][0]
        assert not row["enabled"] and not row["running"]
        assert row["history"][0]["status"] == "cancelled"


async def test_retry_and_pending(tmp_path, caplog):
    notify = AsyncMock()
    handler = AsyncMock(side_effect=[RuntimeError("private-value"), "failed", "pending", None])
    add(handler, retries=1, enabled=True)
    engine = routines.Engine(str(tmp_path / "db"), notify)
    async with engine.open():
        with pytest.raises(Exception, match="locked"):
            async with routines.Engine(str(tmp_path / "db"), notify).open():
                pytest.fail("second owner")
        for _ in range(4):
            await engine.tick(float("inf"))
            await asyncio.gather(*engine.tasks.values())
        row = (await engine.rows())[0]
        assert [(x["status"], x["attempt"]) for x in row["history"]] == [
            ("success", 1),
            ("pending", 1),
            ("failed", 2),
            ("failed", 1),
        ]
        notify.assert_awaited_once_with("sample", "failed")
        assert "private-value" not in str(row) + caplog.text


async def test_timeout(tmp_path):
    async def work():
        await asyncio.Event().wait()

    add(work, timeout_seconds=1)
    notify = AsyncMock()
    engine = routines.Engine(str(tmp_path / "db"), notify)
    async with engine.open():
        await engine.tick(float("inf"))
        assert not engine.tasks
        await engine.run("sample")
        await asyncio.gather(*engine.tasks.values())
        notify.assert_awaited_once_with("sample", "timeout")


async def test_no_configuration(tmp_path):
    engine = routines.Engine(str(tmp_path / "db"), AsyncMock())
    async with engine.open():
        assert await engine.rows() == []
        assert not list(tmp_path.iterdir())


async def test_crash_recovery_and_shutdown(tmp_path):
    handler = AsyncMock()
    add(handler, enabled=True)
    notify = AsyncMock()
    path = str(tmp_path / "db")
    engine = routines.Engine(path, notify)
    async with engine.open():
        await engine._save(
            "sample",
            dict(
                enabled=True,
                due=None,
                attempt=1,
                history=[
                    dict(
                        status="running",
                        started_at="2026-01-01T00:00:00+00:00",
                        finished_at=None,
                        attempt=1,
                    )
                ],
            ),
        )
    recovered = routines.Engine(path, notify)
    async with recovered.open():
        await recovered.tick(routines.time.time())
        handler.assert_not_called()
        row = (await recovered.rows())[0]
        assert row["history"][0]["status"] == "interrupted"
        assert row["next_run_at"]
        notify.assert_awaited_once_with("sample", "interrupted")
        await recovered.run("sample")
    assert not recovered.active


@pytest.mark.parametrize("kw", [{"retries": 6}, {"timeout_seconds": 0}, {"enabled": 1}])
def test_bad_config(kw):
    with pytest.raises(ValueError):
        add(AsyncMock(), **kw)


async def test_overdue_retry_survives_restart_and_history_is_bounded(tmp_path):
    handler = AsyncMock(side_effect=["failed", *[None] * 21])
    add(handler, enabled=True, retries=1)
    path = str(tmp_path / "db")
    engine = routines.Engine(path, AsyncMock())
    async with engine.open():
        due = engine.state["sample"]["due"]
        await engine.tick(due - 1)
        handler.assert_not_called()
        await engine.tick(due)
        await asyncio.gather(*engine.tasks.values())
        retry = engine.state["sample"]["due"]
    recovered = routines.Engine(path, AsyncMock())
    async with recovered.open():
        await recovered.tick(retry - 1)
        handler.assert_awaited_once()
        await asyncio.gather(recovered.tick(retry), recovered.tick(retry))
        await asyncio.gather(*recovered.tasks.values())
        assert handler.await_count == 2
        assert (await recovered.rows())[0]["history"][0]["attempt"] == 2
        for _ in range(20):
            await recovered.run("sample")
            await asyncio.gather(*recovered.tasks.values())
        history = (await recovered.rows())[0]["history"]
        assert len(history) == 20
        assert all(entry["attempt"] == 1 for entry in history)


async def test_failed_listener_preserves_overdue_job_for_next_start(tmp_path):
    ran = asyncio.Event()
    handler = AsyncMock(side_effect=ran.set)
    add(handler, enabled=True)
    db = WorkItemRepository(str(tmp_path / "console.db"))
    await db.init_db()
    engine = routines.Engine(db.db_path, AsyncMock())
    async with engine.open():
        await engine._save("sample", dict(engine.state["sample"], due=1))

    def server(port):
        return ConsoleServer(
            console_api(), db, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=port
        )

    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        failed = server(occupied.getsockname()[1])
        with pytest.raises(OSError):
            await failed.start()
        handler.assert_not_called()
        # A failed bind must release the lock without consuming the due run.
        recovered = routines.Engine(db.db_path, AsyncMock())
        async with recovered.open():
            assert recovered.state["sample"]["history"] == []
            assert recovered.state["sample"]["due"] == 1

    working = server(0)
    try:
        await working.start()
        await asyncio.wait_for(ran.wait(), 2)
    finally:
        await working.stop()
    handler.assert_awaited_once()


async def test_one_alert_until_success_even_across_restart(tmp_path):
    notify = AsyncMock()
    handler = AsyncMock(side_effect=["failed", "failed", "pending", "failed", None, "failed"])
    add(handler)
    for expected in [1, 1, 1, 1, 1, 2]:
        engine = routines.Engine(str(tmp_path / "db"), notify)
        async with engine.open():
            await engine.run("sample")
            await asyncio.gather(*engine.tasks.values())
            assert notify.await_count == expected
    assert len(engine.state["sample"]["history"]) == 6
