"""Tests for thread-to-thread relay (one session talking to another).

Covers:
- RelayGuard hop/duplicate/pair/sender burst rules
- build_relay_prompt framing
- ApiServer POST /api/threads/{thread_id}/message
- ClaudeChatCog.deliver_relayed_message queue vs interrupt behaviour
"""

from __future__ import annotations

import asyncio
import os
import tempfile
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.database.models import init_db
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.relay import (
    DUPLICATE_WINDOW_SECONDS,
    MAX_HOP,
    MAX_MESSAGES_PER_WINDOW,
    MAX_PAIR_MESSAGES_PER_WINDOW,
    PAIR_WINDOW_SECONDS,
    SENDER_WINDOW_SECONDS,
    RelayGuard,
    build_relay_prompt,
)

A, B = 111, 222

# ---------------------------------------------------------------------------
# RelayGuard
# ---------------------------------------------------------------------------


def test_first_message_between_two_threads_is_allowed() -> None:
    assert RelayGuard().check(from_thread=A, to_thread=B, hop=0, now=0.0) is None


def test_a_thread_cannot_talk_to_itself() -> None:
    reason = RelayGuard().check(from_thread=A, to_thread=A, hop=0, now=0.0)
    assert reason is not None and "itself" in reason


def test_hop_limit_stops_an_endless_chain() -> None:
    guard = RelayGuard()
    assert guard.check(from_thread=A, to_thread=B, hop=MAX_HOP, now=0.0) is None
    reason = guard.check(from_thread=A, to_thread=B, hop=MAX_HOP + 1, now=0.0)
    assert reason is not None and "Hop limit" in reason


def test_negative_hop_is_rejected() -> None:
    assert RelayGuard().check(from_thread=A, to_thread=B, hop=-1, now=0.0) is not None


def test_distinct_followups_and_coordinator_fanout_are_allowed() -> None:
    guard = RelayGuard()
    for i in range(40):
        target = B if i < 10 else 1000 + i
        text = f"New evidence {i}"
        assert guard.check(from_thread=A, to_thread=target, text=text, hop=0, now=0) is None
        guard.record(from_thread=A, to_thread=target, text=text, now=0)


def test_duplicate_is_scoped_to_direction_recipient_and_content() -> None:
    guard = RelayGuard()
    guard.record(from_thread=A, to_thread=B, text="Build succeeded", now=0)
    assert "Duplicate" in guard.check(
        from_thread=A, to_thread=B, text=" Build  succeeded\n", hop=0, now=1
    )
    assert guard.check(from_thread=B, to_thread=A, text="Build succeeded", hop=1, now=1) is None
    assert guard.check(from_thread=A, to_thread=999, text="Build succeeded", hop=0, now=1) is None
    assert (
        guard.check(
            from_thread=A,
            to_thread=B,
            text="Build succeeded",
            hop=0,
            now=DUPLICATE_WINDOW_SECONDS,
        )
        is None
    )


def test_pair_loop_limit_survives_hop_resets_and_does_not_block_other_peers() -> None:
    guard = RelayGuard()
    for i in range(MAX_PAIR_MESSAGES_PER_WINDOW):
        sender, target = (A, B) if i % 2 == 0 else (B, A)
        assert guard.check(from_thread=sender, to_thread=target, text=str(i), hop=0, now=0) is None
        guard.record(from_thread=sender, to_thread=target, text=str(i), now=0)
    assert "Pair" in guard.check(from_thread=A, to_thread=B, text="new", hop=0, now=1)
    assert guard.check(from_thread=A, to_thread=999, text="new", hop=0, now=1) is None
    assert (
        guard.check(from_thread=A, to_thread=B, text="new", hop=0, now=PAIR_WINDOW_SECONDS) is None
    )


def test_sender_burst_limit_and_exact_window_expiry() -> None:
    guard = RelayGuard()
    for i in range(MAX_MESSAGES_PER_WINDOW):
        guard.record(from_thread=A, to_thread=1000 + i, text=str(i), now=0)
    assert "Rate limit" in guard.check(from_thread=A, to_thread=2000, hop=0, now=1)
    assert guard.check(from_thread=A, to_thread=2000, hop=0, now=SENDER_WINDOW_SECONDS) is None


def test_relay_prompt_marks_the_sender_and_the_reply_path() -> None:
    prompt = build_relay_prompt(text="please stand down", from_thread=A, hop=1)

    assert "please stand down" in prompt
    assert str(A) in prompt
    assert "NOT from your human" in prompt
    assert "hop=2" in prompt  # tells the receiver what to send back


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


@pytest.fixture
async def db_path() -> str:
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    await init_db(path)
    yield path
    os.unlink(path)


@pytest.fixture
def cog() -> MagicMock:
    c = MagicMock()
    c.deliver_relayed_message = AsyncMock()
    return c


@pytest.fixture
def thread() -> MagicMock:
    t = MagicMock(spec=discord.Thread)
    t.id = B
    return t


@pytest.fixture
def bot(cog: MagicMock, thread: MagicMock) -> MagicMock:
    b = MagicMock()
    b.cogs = {"ClaudeChatCog": cog}
    b.get_channel.return_value = thread
    b.fetch_channel = AsyncMock(side_effect=RuntimeError("Unknown Channel"))
    return b


@pytest.fixture
async def api_client(db_path: str, bot: MagicMock) -> TestClient:
    notif_repo = NotificationRepository(db_path)
    await notif_repo.init_db()
    api = ApiServer(repo=notif_repo, bot=bot, host="127.0.0.1", port=0)
    client = TestClient(TestServer(api.app))
    await client.start_server()
    yield client
    await client.close()


async def test_relay_delivers_wrapped_message_in_queue_mode_by_default(
    api_client: TestClient, cog: MagicMock, thread: MagicMock
) -> None:
    resp = await api_client.post(
        f"/api/threads/{B}/message", json={"text": "I started first", "from_thread": A}
    )

    assert resp.status == 202
    assert (await resp.json())["mode"] == "queue"

    await asyncio.sleep(0)  # let the background delivery task run
    cog.deliver_relayed_message.assert_awaited_once()
    args, kwargs = cog.deliver_relayed_message.call_args
    assert args[0] is thread
    assert "I started first" in args[1]
    assert str(A) in args[1]
    assert kwargs["interrupt"] is False


async def test_interrupt_mode_is_passed_through(api_client: TestClient, cog: MagicMock) -> None:
    resp = await api_client.post(
        f"/api/threads/{B}/message",
        json={"text": "stop now, I have this", "from_thread": A, "mode": "interrupt"},
    )

    assert resp.status == 202
    await asyncio.sleep(0)
    assert cog.deliver_relayed_message.call_args.kwargs["interrupt"] is True


async def test_distinct_followup_to_same_thread_is_delivered(
    api_client: TestClient, cog: MagicMock
) -> None:
    first = await api_client.post(
        f"/api/threads/{B}/message", json={"text": "hello", "from_thread": A}
    )
    second = await api_client.post(
        f"/api/threads/{B}/message", json={"text": "hello again", "from_thread": A}
    )

    assert first.status == 202
    assert second.status == 202
    await asyncio.sleep(0)
    assert cog.deliver_relayed_message.await_count == 2


async def test_relay_beyond_hop_limit_is_refused(api_client: TestClient, cog: MagicMock) -> None:
    resp = await api_client.post(
        f"/api/threads/{B}/message",
        json={"text": "still talking", "from_thread": A, "hop": MAX_HOP + 1},
    )

    assert resp.status == 429
    await asyncio.sleep(0)
    cog.deliver_relayed_message.assert_not_awaited()


async def test_relay_to_self_is_refused(api_client: TestClient) -> None:
    resp = await api_client.post(
        f"/api/threads/{B}/message", json={"text": "hi me", "from_thread": B}
    )
    assert resp.status == 429


@pytest.mark.parametrize(
    "payload",
    [
        {"from_thread": A},
        {"text": "  ", "from_thread": A},
        {"text": "hi"},
        {"text": "hi", "from_thread": "abc"},
        {"text": "hi", "from_thread": A, "mode": "shout"},
        {"text": "hi", "from_thread": A, "hop": "far"},
        {"text": "x" * 4001, "from_thread": A},
    ],
)
async def test_relay_rejects_bad_input(api_client: TestClient, payload: dict) -> None:
    resp = await api_client.post(f"/api/threads/{B}/message", json=payload)
    assert resp.status == 400


async def test_relay_to_unknown_thread_returns_404(api_client: TestClient, bot: MagicMock) -> None:
    bot.get_channel.return_value = None
    resp = await api_client.post(f"/api/threads/{B}/message", json={"text": "hi", "from_thread": A})
    assert resp.status == 404


async def test_relay_to_non_thread_channel_is_rejected(
    api_client: TestClient, bot: MagicMock
) -> None:
    bot.get_channel.return_value = MagicMock(spec=discord.TextChannel)
    resp = await api_client.post(f"/api/threads/{B}/message", json={"text": "hi", "from_thread": A})
    assert resp.status == 400


# ---------------------------------------------------------------------------
# ClaudeChatCog.deliver_relayed_message
# ---------------------------------------------------------------------------


def _make_cog() -> MagicMock:
    from claude_discord.cogs.claude_chat import ClaudeChatCog

    bot = MagicMock()
    repo = MagicMock()
    repo.get = AsyncMock(return_value=None)
    runner = MagicMock()
    runner.clone = MagicMock(return_value=MagicMock())
    return ClaudeChatCog(bot=bot, repo=repo, runner=runner)


def _make_target_thread(thread_id: int = B) -> MagicMock:
    thread = MagicMock(spec=discord.Thread)
    thread.id = thread_id
    thread.parent_id = 999
    thread.send = AsyncMock()
    return thread


async def test_delivery_posts_the_message_so_humans_can_see_it() -> None:
    cog = _make_cog()
    thread = _make_target_thread()
    cog._run_claude = AsyncMock()

    await cog.deliver_relayed_message(thread, "relayed text", interrupt=False)

    assert "relayed text" in thread.send.call_args_list[0].args[0]
    cog._run_claude.assert_awaited_once()


async def test_interrupt_true_delegates_preemption_to_run_claude() -> None:
    """interrupt=True must ask _run_claude to preempt the in-flight turn.

    Eviction/interrupt now lives in _run_claude (the single per-thread run
    slot); deliver_relayed_message only forwards the intent. The actual SIGINT
    is covered by test_claude_chat's _evict_active_run tests.
    """
    cog = _make_cog()
    thread = _make_target_thread()
    running = MagicMock()
    running.interrupt = AsyncMock()
    cog._active_runners[thread.id] = running
    cog._run_claude = AsyncMock()

    await cog.deliver_relayed_message(thread, "stop now", interrupt=True)

    cog._run_claude.assert_awaited_once()
    _, kwargs = cog._run_claude.call_args
    assert kwargs.get("interrupt_existing") is True


async def test_queue_mode_forwards_no_preemption() -> None:
    """The default must not cost the receiver its in-flight work.

    deliver_relayed_message forwards interrupt_existing=False; _run_claude then
    queues behind the current turn (proven by test_claude_chat's queue-mode
    _evict_active_run test and the real-overlap test).
    """
    cog = _make_cog()
    thread = _make_target_thread()
    running = MagicMock()
    running.interrupt = AsyncMock()
    cog._active_runners[thread.id] = running
    cog._run_claude = AsyncMock()

    await cog.deliver_relayed_message(thread, "when you get a moment", interrupt=False)

    cog._run_claude.assert_awaited_once()
    _, kwargs = cog._run_claude.call_args
    assert kwargs.get("interrupt_existing") is False


async def test_delivery_to_a_deleted_thread_is_swallowed_with_a_warning(caplog) -> None:
    """A relay target that no longer exists must not leak an unhandled task exception.

    api_server.py fires this coroutine via ``asyncio.create_task`` with nothing
    awaiting the result, so an uncaught NotFound here surfaces only as
    "Task exception was never retrieved" with no thread context (production
    incident: 2026-09-19). It must be caught and logged instead of propagating.
    """
    cog = _make_cog()
    thread = _make_target_thread()
    thread.send = AsyncMock(side_effect=discord.NotFound(MagicMock(status=404), "Unknown Channel"))
    cog._run_claude = AsyncMock()

    with caplog.at_level("WARNING"):
        await cog.deliver_relayed_message(thread, "relayed text", interrupt=False)

    cog._run_claude.assert_not_awaited()
    assert any(str(thread.id) in record.message for record in caplog.records)


async def test_brief_is_its_own_message_and_reaches_the_agent_with_the_text() -> None:
    cog = _make_cog()
    thread = _make_target_thread()
    cog._run_claude = AsyncMock()
    brief = "[EBI WORKSPACE CONTEXT]\nThis work belongs to Work/Site."

    await cog.deliver_relayed_message(thread, "Please fix it", interrupt=False, brief=brief)

    assert [c.args[0] for c in thread.send.call_args_list] == ["Please fix it", brief]
    assert cog._run_claude.call_args.args[2] == f"Please fix it\n\n{brief}"


async def test_long_url_relay_is_one_attachment_and_one_unchanged_agent_input() -> None:
    cog = _make_cog()
    thread = _make_target_thread()
    cog._run_claude = AsyncMock()
    text = "http://localhost/?code=" + "synthetic-test-value-" * 130 + "&state=test"
    await cog.deliver_relayed_message(thread, text, interrupt=False)
    thread.send.assert_awaited_once()
    sent = thread.send.call_args.kwargs["file"]
    assert sent.filename == "message.txt"
    assert sent.fp.getvalue().decode("utf-8") == text
    assert cog._run_claude.call_args.args[2] == text


async def test_a_console_reply_goes_into_the_running_turn() -> None:
    """Issue #1129: a human writing from Ebi AI Console reaches the agent mid-turn."""
    from claude_discord import live_runs

    cog = _make_cog()
    thread = _make_target_thread()
    seed = MagicMock()
    seed.add_reaction = AsyncMock()
    thread.send = AsyncMock(return_value=seed)
    cog._run_claude = AsyncMock()
    received: list[str] = []

    class _Live:
        async def inject_user_message(self, text: str, images=None) -> bool:
            received.append(text)
            return True

    run = live_runs.LiveRun(runner=_Live())
    live_runs.register(thread.id, run)
    try:
        await cog.deliver_relayed_message(
            thread, "also check X", interrupt=False, into_running_turn=True
        )
        # Another AI's relay keeps its queue semantics.
        await cog.deliver_relayed_message(thread, "from a peer", interrupt=False)
    finally:
        live_runs.unregister(thread.id, run)

    assert received == ["also check X"]
    assert thread.send.await_count == 2, "both stay visible in the thread"
    cog._run_claude.assert_awaited_once()


# ---------------------------------------------------------------------------
# Relays to an Ebi AI Console conversation (no Discord channel behind it)
# ---------------------------------------------------------------------------


def _console_host(*, owns: bool = True) -> MagicMock:
    from claude_discord.console.host import ConsoleSessionHost

    host = MagicMock(spec=ConsoleSessionHost)
    host.owns = AsyncMock(return_value=owns)
    host.relay = AsyncMock(return_value="queued")

    async def inject(key: int, prompt: str, *, author: str, interrupt: bool) -> str:
        # ConsoleSessionHost.inject is relay() under the TurnHost name (#1846).
        return await host.relay(key, prompt, author, interrupt=interrupt)

    host.inject = AsyncMock(side_effect=inject)
    return host


async def test_relay_to_a_console_conversation_never_looks_for_a_discord_channel(
    api_client: TestClient, bot: MagicMock, cog: MagicMock
) -> None:
    bot.console_sessions = _console_host()
    resp = await api_client.post(
        f"/api/threads/{B}/message", json={"text": "done, PR merged", "from_thread": A}
    )

    assert resp.status == 202
    body = await resp.json()
    assert body["frontend"] == "console"
    assert body["delivery"] == "queued"
    bot.get_channel.assert_not_called()
    bot.fetch_channel.assert_not_called()
    cog.deliver_relayed_message.assert_not_called()
    args, kwargs = bot.console_sessions.relay.call_args
    assert args[0] == B
    assert "done, PR merged" in args[1] and str(A) in args[1]
    assert kwargs["interrupt"] is False


async def test_interrupt_mode_reaches_a_console_conversation(
    api_client: TestClient, bot: MagicMock
) -> None:
    bot.console_sessions = _console_host()
    bot.console_sessions.relay.return_value = "interrupted"
    resp = await api_client.post(
        f"/api/threads/{B}/message",
        json={"text": "stop now", "from_thread": A, "mode": "interrupt"},
    )

    assert resp.status == 202
    assert (await resp.json())["delivery"] == "interrupted"
    assert bot.console_sessions.relay.call_args.kwargs["interrupt"] is True


async def test_a_console_delivery_failure_is_a_5xx_the_sender_sees(
    api_client: TestClient, bot: MagicMock
) -> None:
    bot.console_sessions = _console_host()
    bot.console_sessions.relay.side_effect = RuntimeError("database is locked")
    resp = await api_client.post(f"/api/threads/{B}/message", json={"text": "hi", "from_thread": A})

    assert resp.status == 500
    assert "not delivered" in (await resp.json())["error"]


async def test_a_thread_the_console_does_not_own_still_goes_to_discord(
    api_client: TestClient, bot: MagicMock, cog: MagicMock, thread: MagicMock
) -> None:
    bot.console_sessions = _console_host(owns=False)
    resp = await api_client.post(f"/api/threads/{B}/message", json={"text": "hi", "from_thread": A})

    assert resp.status == 202
    assert (await resp.json())["frontend"] == "discord"
    await asyncio.sleep(0)
    assert cog.deliver_relayed_message.call_args.args[0] is thread
    bot.console_sessions.relay.assert_not_called()


async def test_unknown_thread_error_names_the_thread(
    api_client: TestClient, bot: MagicMock
) -> None:
    bot.get_channel.return_value = None
    resp = await api_client.post(f"/api/threads/{B}/message", json={"text": "hi", "from_thread": A})
    assert resp.status == 404
    assert str(B) in (await resp.json())["error"]


async def test_duplicate_refusal_has_machine_readable_retry(api_client: TestClient) -> None:
    payload = {"text": "Build done", "from_thread": A}
    assert (await api_client.post(f"/api/threads/{B}/message", json=payload)).status == 202
    response = await api_client.post(f"/api/threads/{B}/message", json=payload)
    assert response.status == 429
    body = await response.json()
    assert body["reason"] == "duplicate"
    assert 1 <= body["retry_after_seconds"] <= DUPLICATE_WINDOW_SECONDS
    assert int(response.headers["Retry-After"]) == body["retry_after_seconds"]


async def test_concurrent_console_duplicates_only_deliver_once(
    api_client: TestClient,
    bot: MagicMock,
) -> None:
    bot.console_sessions = _console_host()
    entered, release = asyncio.Event(), asyncio.Event()

    async def slow_relay(*args, **kwargs):
        entered.set()
        await release.wait()
        return "queued"

    bot.console_sessions.relay.side_effect = slow_relay
    payload = {"text": "Only once", "from_thread": A}
    first = asyncio.ensure_future(api_client.post(f"/api/threads/{B}/message", json=payload))
    try:
        await asyncio.wait_for(entered.wait(), timeout=2)
        second = await asyncio.wait_for(
            api_client.post(f"/api/threads/{B}/message", json=payload), timeout=2
        )
        assert second.status == 429
    finally:
        release.set()
        await first
    assert bot.console_sessions.relay.await_count == 1


async def test_failed_console_delivery_can_retry_immediately(
    api_client: TestClient,
    bot: MagicMock,
) -> None:
    bot.console_sessions = _console_host()
    bot.console_sessions.relay.side_effect = [RuntimeError("unavailable"), "queued"]
    payload = {"text": "Please retry", "from_thread": A}
    assert (await api_client.post(f"/api/threads/{B}/message", json=payload)).status == 500
    assert (await api_client.post(f"/api/threads/{B}/message", json=payload)).status == 202


async def test_missing_target_does_not_consume_delivery_budget(
    api_client: TestClient,
    bot: MagicMock,
    thread: MagicMock,
) -> None:
    bot.get_channel.return_value = None
    payload = {"text": "Important update", "from_thread": A}
    assert (await api_client.post(f"/api/threads/{B}/message", json=payload)).status == 404
    bot.get_channel.return_value = thread
    assert (await api_client.post(f"/api/threads/{B}/message", json=payload)).status == 202


@pytest.mark.parametrize("mode", ["queue", "interrupt"])
async def test_pair_budget_counts_both_directions_and_modes(
    api_client: TestClient,
    mode: str,
) -> None:
    for i in range(MAX_PAIR_MESSAGES_PER_WINDOW):
        sender, target = (A, B) if i % 2 == 0 else (B, A)
        response = await api_client.post(
            f"/api/threads/{target}/message",
            json={"text": f"Fresh reply {i}", "from_thread": sender, "hop": 0, "mode": mode},
        )
        assert response.status == 202
    response = await api_client.post(
        f"/api/threads/{B}/message",
        json={"text": "Continue", "from_thread": A, "hop": 0},
    )
    assert response.status == 429
    assert (await response.json())["reason"] == "pair_burst"
    response = await api_client.post(
        "/api/threads/999/message",
        json={"text": "Independent work", "from_thread": A},
    )
    assert response.status == 202
