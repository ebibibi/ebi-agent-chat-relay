"""A wait that cannot wake its conversation says why (#2308)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, MagicMock

import aiosqlite
import discord
import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.bot import ClaudeDiscordBot
from claude_discord.cogs.wait_watcher import WaitWatcherCog
from claude_discord.database.models import init_db
from claude_discord.database.wait_repo import Wait, WaitRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.teams_integration import FrontendRouter
from claude_discord.waits import MAX_DELIVERY_FAILURES, ProbeResult, parse_wait_spec


class FakeClock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class LedgerFrontend:
    """A frontend that keeps its own list of conversations, like the Console."""

    name = "console"

    def __init__(self, *owned: int) -> None:
        self.owned = set(owned)

    async def resolve_surface(self, thread_key: int) -> object | None:
        return object() if thread_key in self.owned else None


@pytest.fixture
async def repo(tmp_path) -> WaitRepository:
    db = str(tmp_path / "sessions.db")
    await init_db(db)
    return WaitRepository(db)


@pytest.fixture
async def wait(repo: WaitRepository) -> Wait:
    spec = parse_wait_spec(
        {
            "thread_id": 42,
            "argv": ["gh", "pr", "checks", "5"],
            "pending_exit_codes": [8],
            "label": "a label nobody should find in the log",
        }
    )
    stored, _ = await repo.create(spec, now=1000.0)
    return stored


def _cog(repo: WaitRepository, bot: object, clock: FakeClock, **kwargs: object) -> WaitWatcherCog:
    async def probe(argv: tuple[str, ...], *, cwd: str | None) -> ProbeResult:
        return ProbeResult(0, "probe output nobody should find in the log")

    return WaitWatcherCog(bot, repo, probe=probe, clock=clock, **kwargs)  # type: ignore[arg-type]


async def _attempt(cog: WaitWatcherCog, repo: WaitRepository, wait: Wait, clock: FakeClock) -> Wait:
    clock.now += 100
    await cog.tick()
    await cog.drain()
    loaded = await repo.get(wait.id)
    assert loaded is not None
    return loaded


def _headless_bot(*, router: FrontendRouter | None) -> ClaudeDiscordBot:
    bot = ClaudeDiscordBot(channel_id=0, headless=True)
    bot.fetch_channel = AsyncMock(side_effect=AssertionError("Discord is disabled"))
    if router is not None:
        bot.frontend_router = router  # type: ignore[attr-defined]
    return bot


def _http_error(status: int) -> discord.HTTPException:
    response = MagicMock(status=status, reason="secret body")
    return discord.HTTPException(response, "secret body")


async def test_a_removed_conversation_exhausts_its_retries_with_a_reason(
    repo: WaitRepository, wait: Wait, caplog: pytest.LogCaptureFixture
) -> None:
    router = FrontendRouter(LedgerFrontend())  # type: ignore[arg-type]
    router.attach_host("console", MagicMock(inject=AsyncMock()))
    clock = FakeClock(1000.0)
    cog = _cog(repo, _headless_bot(router=router), clock)

    with caplog.at_level(logging.INFO):
        for _ in range(MAX_DELIVERY_FAILURES):
            loaded = await _attempt(cog, repo, wait, clock)

    assert (loaded.status, loaded.outcome) == ("undeliverable", "done")
    assert loaded.delivery_error == "conversation_not_found"
    messages = [r.getMessage() for r in caplog.records if "could not resume" in r.getMessage()]
    assert len(messages) == MAX_DELIVERY_FAILURES
    assert all("conversation_not_found" in m for m in messages)
    assert "/api/waits?status=undeliverable" in messages[-1]
    assert "nobody should find" not in caplog.text


async def test_a_conversation_adopted_during_startup_is_reached_on_a_retry(
    repo: WaitRepository, wait: Wait
) -> None:
    frontend = LedgerFrontend()
    host = MagicMock(inject=AsyncMock())
    router = FrontendRouter(frontend)  # type: ignore[arg-type]
    clock = FakeClock(1000.0)
    cog = _cog(repo, _headless_bot(router=router), clock)

    # The session host is not attached yet: says nothing about the conversation.
    loaded = await _attempt(cog, repo, wait, clock)
    assert (loaded.status, loaded.delivery_error) == ("active", "no_session_host")

    # The host is up, but the conversation has not been adopted.
    router.attach_host("console", host)
    loaded = await _attempt(cog, repo, wait, clock)
    assert (loaded.status, loaded.delivery_error) == ("active", "conversation_not_found")

    frontend.owned.add(wait.thread_id)
    loaded = await _attempt(cog, repo, wait, clock)
    assert (loaded.status, loaded.delivery_failures) == ("done", 2)
    host.inject.assert_awaited_once()


async def test_discord_failures_are_told_apart(
    repo: WaitRepository, wait: Wait, caplog: pytest.LogCaptureFixture
) -> None:
    bot = MagicMock(
        headless=False,
        cogs={},
        frontend_router=None,
        console_sessions=None,
        get_channel=MagicMock(return_value=None),
        fetch_channel=AsyncMock(side_effect=_http_error(503)),
    )
    clock = FakeClock(1000.0)
    cog = _cog(repo, bot, clock)

    loaded = await _attempt(cog, repo, wait, clock)
    assert loaded.delivery_error == "chat_unavailable"

    bot.cogs = {"ClaudeChatCog": MagicMock()}
    loaded = await _attempt(cog, repo, wait, clock)
    assert loaded.delivery_error == "discord_http_503"
    assert "secret body" not in caplog.text


async def test_a_raising_delivery_records_the_exception_type_only(
    repo: WaitRepository, wait: Wait
) -> None:
    async def boom(thread_id: int, prompt: str) -> bool:
        raise RuntimeError("private detail")

    clock = FakeClock(1000.0)
    loaded = await _attempt(_cog(repo, MagicMock(), clock, deliver=boom), repo, wait, clock)
    assert loaded.delivery_error == "RuntimeError"


async def test_a_deliverer_that_only_says_no_still_leaves_a_reason(
    repo: WaitRepository, wait: Wait
) -> None:
    clock = FakeClock(1000.0)
    cog = _cog(repo, MagicMock(), clock, deliver=AsyncMock(return_value=False))
    loaded = await _attempt(cog, repo, wait, clock)
    assert loaded.delivery_error == "unreachable"


async def test_an_existing_database_gains_the_column(tmp_path) -> None:
    db = str(tmp_path / "old.db")
    await init_db(db)
    async with aiosqlite.connect(db) as conn:
        await conn.execute("ALTER TABLE pending_waits DROP COLUMN delivery_error")
        await conn.commit()
    await init_db(db)
    repo = WaitRepository(db)
    assert await repo.list_undeliverable() == []
    async with aiosqlite.connect(db) as conn:
        rows = await conn.execute_fetchall("PRAGMA table_info(pending_waits)")
    assert "delivery_error" in {row[1] for row in rows}


@pytest.fixture
async def client(repo: WaitRepository) -> AsyncIterator[TestClient]:
    api = ApiServer(repo=MagicMock(), bot=MagicMock(cogs={}), host="127.0.0.1", port=0)
    api.wait_repo = repo
    async with TestClient(TestServer(api.app)) as c:
        yield c


async def test_the_api_lists_undeliverable_waits(
    client: TestClient, repo: WaitRepository, wait: Wait
) -> None:
    await repo.claim(wait.id, "done")
    await repo.give_up(wait.id, now=1100.0, reason="conversation_not_found")

    assert (await (await client.get("/api/waits")).json())["waits"] == []
    listed = await (await client.get("/api/waits?status=undeliverable")).json()
    assert [(w["id"], w["outcome"], w["delivery_error"]) for w in listed["waits"]] == [
        (wait.id, "done", "conversation_not_found")
    ]
    other = await (await client.get("/api/waits?status=undeliverable&thread_id=7")).json()
    assert other["waits"] == []


async def test_the_api_rejects_an_unknown_status(client: TestClient) -> None:
    response = await client.get("/api/waits?status=nope")
    assert response.status == 400
