"""Tests for ApiServer REST API extension."""

from __future__ import annotations

import base64
import io
import os
import zipfile
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.thread_marker import family_code
from claude_discord.thread_policy import THREAD_AUTO_ARCHIVE_MINUTES


@pytest.fixture
async def repo(tmp_path):
    repo = NotificationRepository(str(tmp_path / "notifications.db"))
    await repo.init_db()
    return repo


@pytest.fixture
def bot() -> MagicMock:
    b = MagicMock()
    channel = MagicMock()
    channel.send = AsyncMock()
    b.get_channel.return_value = channel
    return b


@pytest.fixture
async def client(repo: NotificationRepository, bot: MagicMock) -> TestClient:
    api = ApiServer(
        repo=repo,
        bot=bot,
        default_channel_id=12345,
        host="127.0.0.1",
        port=0,
    )
    async with TestClient(TestServer(api.app)) as client:
        yield client


@pytest.fixture
async def auth_client(repo: NotificationRepository, bot: MagicMock) -> TestClient:
    api = ApiServer(
        repo=repo,
        bot=bot,
        default_channel_id=12345,
        api_secret="test-secret-123",
    )
    async with TestClient(TestServer(api.app)) as client:
        yield client


class TestHealth:
    async def test_health_returns_ok(self, client: TestClient) -> None:
        resp = await client.get("/api/health")
        assert resp.status == 200
        data = await resp.json()
        assert data["status"] == "ok"
        assert "timestamp" in data

    async def test_health_reports_no_overdue_when_clean(self, client: TestClient) -> None:
        resp = await client.get("/api/health")
        assert (await resp.json())["overdue_notifications"] == 0

    async def test_health_counts_overdue_notifications(
        self, client: TestClient, repo: NotificationRepository
    ) -> None:
        """A notification long past its time is the symptom of a dead dispatcher.

        The previous outage was invisible precisely because every endpoint kept
        answering normally while nothing was delivered, so the health check now
        reports the backlog instead of a bare "ok".
        """
        await repo.create(message="取り残された", scheduled_at="2020-01-01T09:00:00")
        await repo.create(message="まだ先", scheduled_at="2099-01-01T09:00:00")

        data = await (await client.get("/api/health")).json()

        assert data["overdue_notifications"] == 1
        assert data["status"] == "degraded"


class TestNotify:
    async def test_notify_sends_message(self, client: TestClient, bot: MagicMock) -> None:
        resp = await client.post("/api/notify", json={"message": "Hello!"})
        assert resp.status == 200
        data = await resp.json()
        assert data["status"] == "sent"
        bot.get_channel.assert_called_with(12345)

    async def test_notify_missing_message(self, client: TestClient) -> None:
        resp = await client.post("/api/notify", json={})
        assert resp.status == 400

    async def test_notify_invalid_json(self, client: TestClient) -> None:
        resp = await client.post(
            "/api/notify",
            data=b"not json",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status == 400

    async def test_notify_text_format(self, client: TestClient, bot: MagicMock) -> None:
        channel = bot.get_channel.return_value
        resp = await client.post("/api/notify", json={"message": "Hello text!", "format": "text"})
        assert resp.status == 200
        channel.send.assert_called_once_with("Hello text!")

    async def test_notify_no_channel(self, repo: NotificationRepository) -> None:
        bot = MagicMock()
        api = ApiServer(repo=repo, bot=bot, default_channel_id=None)
        async with TestClient(TestServer(api.app)) as client:
            resp = await client.post("/api/notify", json={"message": "test"})
            assert resp.status == 400


class TestNotifyPoll:
    """Tests for poll parameter in /api/notify."""

    async def test_notify_with_poll(self, client: TestClient, bot: MagicMock) -> None:
        """Poll object is constructed and passed to channel.send()."""
        channel = bot.get_channel.return_value
        resp = await client.post(
            "/api/notify",
            json={
                "message": "投票してね",
                "poll": {
                    "question": "好きな言語は？",
                    "answers": ["Python", "Go", "Rust"],
                    "duration_hours": 24,
                },
            },
        )
        assert resp.status == 200
        data = await resp.json()
        assert data["status"] == "sent"
        call_kwargs = channel.send.call_args.kwargs
        assert "poll" in call_kwargs
        poll = call_kwargs["poll"]
        # discord.py may store question as str or PollMedia depending on version
        q = poll.question
        assert (q.text if hasattr(q, "text") else q) == "好きな言語は？"
        assert len(poll.answers) == 3
        assert poll.duration.total_seconds() == 24 * 3600

    async def test_notify_poll_with_multiselect(self, client: TestClient, bot: MagicMock) -> None:
        """allow_multiselect flag is passed through."""
        channel = bot.get_channel.return_value
        resp = await client.post(
            "/api/notify",
            json={
                "message": "複数選択OK",
                "poll": {
                    "question": "好きな食べ物は？",
                    "answers": ["寿司", "ラーメン", "カレー"],
                    "duration_hours": 48,
                    "allow_multiselect": True,
                },
            },
        )
        assert resp.status == 200
        poll = channel.send.call_args.kwargs["poll"]
        assert poll.multiple is True

    async def test_notify_poll_default_duration(self, client: TestClient, bot: MagicMock) -> None:
        """Default duration is 24 hours when not specified."""
        channel = bot.get_channel.return_value
        resp = await client.post(
            "/api/notify",
            json={
                "message": "デフォルト期間テスト",
                "poll": {
                    "question": "テスト？",
                    "answers": ["はい", "いいえ"],
                },
            },
        )
        assert resp.status == 200
        poll = channel.send.call_args.kwargs["poll"]
        assert poll.duration.total_seconds() == 24 * 3600

    async def test_notify_poll_missing_question(self, client: TestClient) -> None:
        """Poll without question returns 400."""
        resp = await client.post(
            "/api/notify",
            json={
                "message": "テスト",
                "poll": {"answers": ["A", "B"]},
            },
        )
        assert resp.status == 400

    async def test_notify_poll_missing_answers(self, client: TestClient) -> None:
        """Poll without answers returns 400."""
        resp = await client.post(
            "/api/notify",
            json={
                "message": "テスト",
                "poll": {"question": "テスト？"},
            },
        )
        assert resp.status == 400

    async def test_notify_poll_too_few_answers(self, client: TestClient) -> None:
        """Poll with fewer than 2 answers returns 400."""
        resp = await client.post(
            "/api/notify",
            json={
                "message": "テスト",
                "poll": {"question": "テスト？", "answers": ["ひとつだけ"]},
            },
        )
        assert resp.status == 400

    async def test_notify_poll_with_emoji_answers(self, client: TestClient, bot: MagicMock) -> None:
        """Answers with emoji objects are supported."""
        channel = bot.get_channel.return_value
        resp = await client.post(
            "/api/notify",
            json={
                "message": "絵文字付き",
                "poll": {
                    "question": "どれがいい？",
                    "answers": [
                        {"text": "Python", "emoji": "🐍"},
                        {"text": "Go", "emoji": "🐹"},
                    ],
                    "duration_hours": 24,
                },
            },
        )
        assert resp.status == 200
        poll = channel.send.call_args.kwargs["poll"]
        assert len(poll.answers) == 2


class TestNotifyThread:
    """Tests for thread_name parameter in /api/notify."""

    @pytest.fixture
    def bot_with_thread(self) -> MagicMock:
        """Bot mock whose channel supports create_thread().

        Simulates ThreadWithMessage (NamedTuple with .thread attribute)
        returned by TextChannel.create_thread() in discord.py v2.
        """
        b = MagicMock()
        channel = MagicMock()
        channel.send = AsyncMock()
        thread = MagicMock(spec=["id", "name", "send"])
        thread.id = 111222333
        thread.name = "PR Review"
        thread.send = AsyncMock()
        # Wrap in ThreadWithMessage-like object
        thread_with_msg = MagicMock(spec=["thread", "message"])
        thread_with_msg.thread = thread
        channel.create_thread = AsyncMock(return_value=thread_with_msg)
        b.get_channel.return_value = channel
        return b

    @pytest.fixture
    async def thread_client(
        self, repo: NotificationRepository, bot_with_thread: MagicMock
    ) -> TestClient:
        api = ApiServer(
            repo=repo,
            bot=bot_with_thread,
            default_channel_id=12345,
        )
        async with TestClient(TestServer(api.app)) as client:
            yield client

    async def test_notify_thread_creates_thread_and_sends_text(
        self, thread_client: TestClient, bot_with_thread: MagicMock
    ) -> None:
        """When thread_name is given, creates a thread and sends message as text."""
        channel = bot_with_thread.get_channel.return_value
        thread = channel.create_thread.return_value.thread
        resp = await thread_client.post(
            "/api/notify",
            json={
                "message": "PR #42 needs review",
                "thread_name": "PR Review",
                "format": "text",
            },
        )
        assert resp.status == 200
        data = await resp.json()
        assert data["status"] == "sent"
        assert data["thread_id"] == "111222333"
        channel.create_thread.assert_called_once_with(
            name="PR Review", auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES
        )
        thread.send.assert_called_once_with("PR #42 needs review")
        # Channel.send should NOT be called — message goes to thread
        channel.send.assert_not_called()

    async def test_notify_thread_with_embed(
        self, thread_client: TestClient, bot_with_thread: MagicMock
    ) -> None:
        """When thread_name + embed format, embed goes to thread."""
        channel = bot_with_thread.get_channel.return_value
        thread = channel.create_thread.return_value.thread
        resp = await thread_client.post(
            "/api/notify",
            json={
                "message": "Summary here",
                "thread_name": "Summary Thread",
                "format": "embed",
            },
        )
        assert resp.status == 200
        channel.create_thread.assert_called_once_with(
            name="Summary Thread", auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES
        )
        call_kwargs = thread.send.call_args.kwargs
        assert "embed" in call_kwargs
        channel.send.assert_not_called()

    async def test_notify_thread_default_format_is_text(
        self, thread_client: TestClient, bot_with_thread: MagicMock
    ) -> None:
        """When thread_name is given without format, default to text (not embed)."""
        channel = bot_with_thread.get_channel.return_value
        thread = channel.create_thread.return_value.thread
        resp = await thread_client.post(
            "/api/notify",
            json={
                "message": "Auto text",
                "thread_name": "Auto Thread",
            },
        )
        assert resp.status == 200
        thread.send.assert_called_once_with("Auto text")

    async def test_notify_without_thread_name_sends_to_channel(
        self, thread_client: TestClient, bot_with_thread: MagicMock
    ) -> None:
        """Without thread_name, behaves as before — sends to channel."""
        channel = bot_with_thread.get_channel.return_value
        resp = await thread_client.post(
            "/api/notify",
            json={"message": "Channel message", "format": "text"},
        )
        assert resp.status == 200
        channel.send.assert_called_once_with("Channel message")
        channel.create_thread.assert_not_called()

    async def test_notify_thread_returns_thread_id(
        self, thread_client: TestClient, bot_with_thread: MagicMock
    ) -> None:
        """Response includes thread_id when a thread is created."""
        resp = await thread_client.post(
            "/api/notify",
            json={"message": "test", "thread_name": "Test"},
        )
        data = await resp.json()
        assert data["thread_id"] == "111222333"
        assert data["thread_name"] == "PR Review"

    async def test_notify_blank_thread_name_sends_to_channel(
        self, thread_client: TestClient, bot_with_thread: MagicMock
    ) -> None:
        """Whitespace-only thread_name is treated as absent, avoiding Discord 400s."""
        channel = bot_with_thread.get_channel.return_value
        resp = await thread_client.post(
            "/api/notify",
            json={"message": "No thread please", "thread_name": "   "},
        )
        assert resp.status == 200
        channel.create_thread.assert_not_called()
        channel.send.assert_called_once()

    async def test_notify_thread_name_is_trimmed_and_limited_to_discord_max(
        self, thread_client: TestClient, bot_with_thread: MagicMock
    ) -> None:
        """Thread names are normalized before passing them to Discord."""
        channel = bot_with_thread.get_channel.return_value
        raw_name = f"  {'a' * 120}  "
        resp = await thread_client.post(
            "/api/notify",
            json={"message": "Long title", "thread_name": raw_name},
        )
        assert resp.status == 200
        channel.create_thread.assert_called_once_with(
            name="a" * 100, auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES
        )


class TestSchedule:
    async def test_schedule_creates_notification(self, client: TestClient) -> None:
        resp = await client.post(
            "/api/schedule",
            json={
                "message": "Reminder",
                "scheduled_at": "2026-01-01T09:00:00",
            },
        )
        assert resp.status == 200
        data = await resp.json()
        assert data["status"] == "scheduled"
        assert "id" in data

    async def test_schedule_missing_message(self, client: TestClient) -> None:
        resp = await client.post("/api/schedule", json={"scheduled_at": "2026-01-01T09:00:00"})
        assert resp.status == 400

    async def test_schedule_missing_time(self, client: TestClient) -> None:
        resp = await client.post("/api/schedule", json={"message": "test"})
        assert resp.status == 400

    async def test_schedule_invalid_time(self, client: TestClient) -> None:
        resp = await client.post(
            "/api/schedule",
            json={
                "message": "test",
                "scheduled_at": "not-a-date",
            },
        )
        assert resp.status == 400


class TestListScheduled:
    async def test_list_empty(self, client: TestClient) -> None:
        resp = await client.get("/api/scheduled")
        assert resp.status == 200
        data = await resp.json()
        assert data["notifications"] == []

    async def test_list_after_schedule(self, client: TestClient) -> None:
        await client.post(
            "/api/schedule",
            json={
                "message": "test",
                "scheduled_at": "2026-01-01T09:00:00",
            },
        )
        resp = await client.get("/api/scheduled")
        data = await resp.json()
        assert len(data["notifications"]) == 1


class TestCancelScheduled:
    async def test_cancel_existing(self, client: TestClient) -> None:
        resp = await client.post(
            "/api/schedule",
            json={
                "message": "test",
                "scheduled_at": "2026-01-01T09:00:00",
            },
        )
        nid = (await resp.json())["id"]
        resp = await client.delete(f"/api/scheduled/{nid}")
        assert resp.status == 200

    async def test_cancel_nonexistent(self, client: TestClient) -> None:
        resp = await client.delete("/api/scheduled/99999")
        assert resp.status == 404

    async def test_cancel_invalid_id(self, client: TestClient) -> None:
        resp = await client.delete("/api/scheduled/abc")
        assert resp.status == 400


class TestAuthentication:
    async def test_health_bypasses_auth(self, auth_client: TestClient) -> None:
        resp = await auth_client.get("/api/health")
        assert resp.status == 200

    async def test_missing_auth_header(self, auth_client: TestClient) -> None:
        resp = await auth_client.post("/api/notify", json={"message": "test"})
        assert resp.status == 401

    async def test_invalid_token(self, auth_client: TestClient) -> None:
        resp = await auth_client.post(
            "/api/notify",
            json={"message": "test"},
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert resp.status == 401

    async def test_valid_token(self, auth_client: TestClient, bot: MagicMock) -> None:
        resp = await auth_client.post(
            "/api/notify",
            json={"message": "test"},
            headers={"Authorization": "Bearer test-secret-123"},
        )
        assert resp.status == 200

    async def test_token_prefix_is_rejected(self, auth_client: TestClient) -> None:
        """正しいトークンの前方一致（短い部分文字列）でも 401 になること。

        素朴な `==` 比較ではなく `hmac.compare_digest` を使う前提のテスト。
        長さの異なる文字列でも安全に拒否されることを確認する。
        """
        resp = await auth_client.post(
            "/api/notify",
            json={"message": "test"},
            headers={"Authorization": "Bearer test-secret-12"},
        )
        assert resp.status == 401

    async def test_token_longer_is_rejected(self, auth_client: TestClient) -> None:
        resp = await auth_client.post(
            "/api/notify",
            json={"message": "test"},
            headers={"Authorization": "Bearer test-secret-123-extra"},
        )
        assert resp.status == 401


def _attachment(filename: str, data: bytes) -> dict[str, str]:
    return {"filename": filename, "data": base64.b64encode(data).decode()}


def _zip_attachment(
    filename: str, *members: tuple[str, bytes], compression: int = zipfile.ZIP_STORED
) -> dict[str, str]:
    # Use ordered pairs so a bundle can contain the same filename twice.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as archive:
        for name, blob in members:
            archive.writestr(name, blob)
    return _attachment(filename, buf.getvalue())


def _spawn_cog(thread_id: int, name: str) -> MagicMock:
    thread = MagicMock()
    thread.id = thread_id
    thread.name = name
    cog = MagicMock()
    cog.spawn_session = AsyncMock(return_value=thread)
    return cog


@pytest.fixture
def bot_with_text_channel(mock_cog: MagicMock) -> MagicMock:
    bot = MagicMock()
    channel = MagicMock(spec=discord.TextChannel)
    channel.send = AsyncMock()
    bot.get_channel.return_value = channel
    bot.cogs = {"ClaudeChatCog": mock_cog}
    return bot


class TestSpawn:
    """Tests for POST /api/spawn — programmatic Claude session creation."""

    @pytest.fixture
    def mock_cog(self) -> MagicMock:
        return _spawn_cog(999888777, "Test thread")

    @pytest.fixture
    async def spawn_client(
        self,
        repo: NotificationRepository,
        bot_with_text_channel: MagicMock,
    ) -> TestClient:
        """ApiServer client with ClaudeChatCog pre-loaded in bot.cogs."""
        api = ApiServer(repo=repo, bot=bot_with_text_channel, default_channel_id=12345)
        async with TestClient(TestServer(api.app)) as client:
            yield client

    async def test_spawn_forwards_user_id_as_invite(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        """A caller-supplied user_id must reach spawn_session, not be dropped."""
        resp = await spawn_client.post(
            "/api/spawn",
            json={"prompt": "Check the backlog", "user_id": 418192003549888523},
        )
        assert resp.status == 201
        assert mock_cog.spawn_session.await_args.kwargs["invite_user_id"] == 418192003549888523

    async def test_spawn_marks_the_thread_as_agent_spawned(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        """Every /api/spawn thread is agent-started; the title has to say so."""
        await spawn_client.post("/api/spawn", json={"prompt": "Check the backlog"})
        assert mock_cog.spawn_session.await_args.kwargs["agent_spawned"] is True

    async def test_spawn_forwards_parent_thread_id(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        """The caller's thread is what makes the two titles match; dropping it is silent."""
        resp = await spawn_client.post(
            "/api/spawn",
            json={"prompt": "Check the backlog", "parent_thread_id": 1550121254361768021},
        )
        assert resp.status == 201
        assert mock_cog.spawn_session.await_args.kwargs["parent_thread_id"] == 1550121254361768021
        body = await resp.json()
        assert body["parent_thread_id"] == "1550121254361768021"
        assert body["family"] == family_code(1550121254361768021)

    async def test_spawn_records_lineage(
        self, repo: NotificationRepository, bot_with_text_channel: MagicMock
    ) -> None:
        """The titles are the visible half; /api/sessions needs the stored half."""
        lineage_repo = MagicMock()
        lineage_repo.record = AsyncMock()
        api = ApiServer(
            repo=repo,
            bot=bot_with_text_channel,
            default_channel_id=12345,
            lineage_repo=lineage_repo,
        )
        async with TestClient(TestServer(api.app)) as client:
            await client.post(
                "/api/spawn",
                json={"prompt": "Check the backlog", "parent_thread_id": 1550121254361768021},
            )
        lineage_repo.record.assert_awaited_once_with(
            999888777, 1550121254361768021, family_code(1550121254361768021)
        )

    async def test_spawn_rejects_non_numeric_parent_thread_id(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        resp = await spawn_client.post(
            "/api/spawn", json={"prompt": "Hello", "parent_thread_id": "the other one"}
        )
        assert resp.status == 400
        mock_cog.spawn_session.assert_not_awaited()

    async def test_spawn_without_user_id_invites_nobody(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        await spawn_client.post("/api/spawn", json={"prompt": "Check the backlog"})
        assert mock_cog.spawn_session.await_args.kwargs["invite_user_id"] is None

    async def test_spawn_rejects_non_numeric_user_id(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        resp = await spawn_client.post("/api/spawn", json={"prompt": "Hello", "user_id": "@ebi"})
        assert resp.status == 400
        mock_cog.spawn_session.assert_not_awaited()

    async def test_spawn_rejects_non_positive_user_id(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        resp = await spawn_client.post("/api/spawn", json={"prompt": "Hello", "user_id": 0})
        assert resp.status == 400
        mock_cog.spawn_session.assert_not_awaited()

    async def test_spawn_returns_201_with_thread_info(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        resp = await spawn_client.post("/api/spawn", json={"prompt": "Do something useful"})
        assert resp.status == 201
        data = await resp.json()
        assert data["status"] == "spawned"
        assert data["thread_id"] == "999888777"
        assert data["thread_name"] == "Test thread"

    async def test_spawn_passes_prompt_to_cog(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        await spawn_client.post("/api/spawn", json={"prompt": "Organise Todoist inbox"})
        mock_cog.spawn_session.assert_called_once()
        _channel, prompt = mock_cog.spawn_session.call_args.args
        assert prompt == "Organise Todoist inbox"

    async def test_spawn_passes_thread_name_when_given(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        await spawn_client.post(
            "/api/spawn",
            json={"prompt": "Long prompt", "thread_name": "Custom title"},
        )
        kwargs = mock_cog.spawn_session.call_args.kwargs
        assert kwargs.get("thread_name") == "Custom title"

    async def test_spawn_thread_name_defaults_to_none(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        await spawn_client.post("/api/spawn", json={"prompt": "Some prompt"})
        kwargs = mock_cog.spawn_session.call_args.kwargs
        assert kwargs.get("thread_name") is None

    async def test_spawn_missing_prompt_returns_400(self, spawn_client: TestClient) -> None:
        resp = await spawn_client.post("/api/spawn", json={})
        assert resp.status == 400
        data = await resp.json()
        assert "prompt" in data["error"]

    async def test_spawn_empty_prompt_returns_400(self, spawn_client: TestClient) -> None:
        resp = await spawn_client.post("/api/spawn", json={"prompt": "   "})
        assert resp.status == 400

    async def test_spawn_without_cog_returns_503(
        self, repo: NotificationRepository, bot: MagicMock
    ) -> None:
        bot.cogs = {}  # No ClaudeChatCog loaded
        api = ApiServer(repo=repo, bot=bot, default_channel_id=12345)
        async with TestClient(TestServer(api.app)) as client:
            resp = await client.post("/api/spawn", json={"prompt": "Hello"})
            assert resp.status == 503

    async def test_spawn_no_channel_returns_400(
        self, repo: NotificationRepository, mock_cog: MagicMock
    ) -> None:
        bot = MagicMock()
        bot.cogs = {"ClaudeChatCog": mock_cog}
        # No default_channel_id, no channel_id in body
        api = ApiServer(repo=repo, bot=bot, default_channel_id=None)
        async with TestClient(TestServer(api.app)) as client:
            resp = await client.post("/api/spawn", json={"prompt": "Hello"})
            assert resp.status == 400

    async def test_spawn_auto_start_defaults_to_true(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        await spawn_client.post("/api/spawn", json={"prompt": "Hello"})
        kwargs = mock_cog.spawn_session.call_args.kwargs
        assert kwargs.get("auto_start") is True

    async def test_spawn_accepts_payload_over_1mb(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        """A >1MB attachment body must not be 413'd (aiohttp's default body limit
        is 1MB; ApiServer raises client_max_size for base64 payloads)."""

        blob = b"\x00" * (2 * 1024 * 1024)  # 2 MB → ~2.7 MB base64
        resp = await spawn_client.post(
            "/api/spawn",
            json={
                "prompt": "big attachment",
                "attachments": [_attachment("big.bin", blob)],
            },
        )
        assert resp.status == 201
        kwargs = mock_cog.spawn_session.call_args.kwargs
        assert kwargs["attachments"][0][1] == blob

    async def test_spawn_decodes_attachments_and_passes_to_cog(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:

        blob = b"%PDF-1.4 hello"
        resp = await spawn_client.post(
            "/api/spawn",
            json={
                "prompt": "Issue with attachment",
                "attachments": [_attachment("spec.pdf", blob)],
            },
        )
        assert resp.status == 201
        kwargs = mock_cog.spawn_session.call_args.kwargs
        assert kwargs.get("attachments") == [("spec.pdf", blob)]

    async def test_spawn_without_attachments_passes_none(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        await spawn_client.post("/api/spawn", json={"prompt": "No files"})
        kwargs = mock_cog.spawn_session.call_args.kwargs
        assert kwargs.get("attachments") is None

    async def test_spawn_invalid_base64_attachment_returns_400(
        self, spawn_client: TestClient
    ) -> None:
        resp = await spawn_client.post(
            "/api/spawn",
            json={
                "prompt": "Bad file",
                "attachments": [{"filename": "x.bin", "data": "not!!base64!!"}],
            },
        )
        assert resp.status == 400

    async def test_spawn_attachments_must_be_a_list(self, spawn_client: TestClient) -> None:
        resp = await spawn_client.post(
            "/api/spawn",
            json={"prompt": "x", "attachments": {"filename": "a"}},
        )
        assert resp.status == 400

    async def test_spawn_sanitizes_attachment_filename(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:

        await spawn_client.post(
            "/api/spawn",
            json={
                "prompt": "traversal",
                "attachments": [_attachment("../../etc/passwd", b"x")],
            },
        )
        kwargs = mock_cog.spawn_session.call_args.kwargs
        name = kwargs["attachments"][0][0]
        assert "/" not in name and ".." not in name

    async def test_spawn_auto_start_false_passed_to_cog(
        self, spawn_client: TestClient, mock_cog: MagicMock
    ) -> None:
        await spawn_client.post(
            "/api/spawn",
            json={"prompt": "Notify only", "auto_start": False},
        )
        kwargs = mock_cog.spawn_session.call_args.kwargs
        assert kwargs.get("auto_start") is False

    async def test_spawn_invalid_json_returns_400(self, spawn_client: TestClient) -> None:
        resp = await spawn_client.post(
            "/api/spawn",
            data=b"not-json",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status == 400


class TestMarkResume:
    """Tests for POST /api/mark-resume endpoint."""

    @pytest.fixture
    async def resume_client(self, repo: NotificationRepository, bot: MagicMock, tmp_path):
        from claude_discord.database.models import init_db as _init
        from claude_discord.database.resume_repo import PendingResumeRepository

        path = str(tmp_path / "resume.db")
        await _init(path)
        resume_repo = PendingResumeRepository(path)

        api = ApiServer(repo=repo, bot=bot, default_channel_id=12345, resume_repo=resume_repo)
        async with TestClient(TestServer(api.app)) as client:
            yield client

    async def test_mark_resume_returns_201(self, resume_client: TestClient) -> None:
        resp = await resume_client.post("/api/mark-resume", json={"thread_id": 123456789})
        assert resp.status == 201
        data = await resp.json()
        assert data["status"] == "marked"
        assert "id" in data

    async def test_mark_resume_with_all_fields(self, resume_client: TestClient) -> None:
        resp = await resume_client.post(
            "/api/mark-resume",
            json={
                "thread_id": 987654321,
                "session_id": "abc-123",
                "reason": "self_restart",
                "resume_prompt": "Please continue the previous task.",
            },
        )
        assert resp.status == 201

    async def test_mark_resume_missing_thread_id_returns_400(
        self, resume_client: TestClient
    ) -> None:
        resp = await resume_client.post("/api/mark-resume", json={})
        assert resp.status == 400
        data = await resp.json()
        assert "thread_id" in data["error"]

    async def test_mark_resume_invalid_thread_id_returns_400(
        self, resume_client: TestClient
    ) -> None:
        resp = await resume_client.post("/api/mark-resume", json={"thread_id": "not-a-number"})
        assert resp.status == 400

    async def test_mark_resume_without_repo_returns_503(
        self, repo: NotificationRepository, bot: MagicMock
    ) -> None:
        api = ApiServer(repo=repo, bot=bot, default_channel_id=12345)  # no resume_repo
        async with TestClient(TestServer(api.app)) as client:
            resp = await client.post("/api/mark-resume", json={"thread_id": 111})
            assert resp.status == 503

    async def test_mark_resume_invalid_json_returns_400(self, resume_client: TestClient) -> None:
        resp = await resume_client.post(
            "/api/mark-resume",
            data=b"bad",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status == 400


class _IngestFixtures:
    INGEST_TOKEN = "ingest-secret-xyz"
    AUTH = {"Authorization": f"Bearer {INGEST_TOKEN}"}

    @pytest.fixture
    def mock_cog(self) -> MagicMock:
        return _spawn_cog(111222333, "Ingested thread")

    def _ingest_api(self, repo, bot, tmp_path, **options) -> ApiServer:
        return ApiServer(
            repo=repo,
            bot=bot,
            default_channel_id=12345,
            ingest_token=self.INGEST_TOKEN,
            working_dir=str(tmp_path),
            **options,
        )

    @pytest.fixture
    def ingest_api(self, repo, bot_with_text_channel, tmp_path) -> ApiServer:
        return self._ingest_api(repo, bot_with_text_channel, tmp_path)

    @pytest.fixture
    async def ingest_client(self, ingest_api: ApiServer):
        async with TestClient(TestServer(ingest_api.app)) as client:
            yield client


class TestIngest(_IngestFixtures):
    """Tests for POST /api/ingest — authenticated external spawn with attachments."""

    @pytest.mark.parametrize("endpoint", ["spawn", "ingest"])
    @pytest.mark.parametrize(
        ("channel", "error", "status"),
        [
            ("bad", "channel_id must be an integer", 400),
            ("1", "Channel must be a text channel that supports threads", 400),
            ("2", "unreachable", 500),
        ],
    )
    async def test_channel_rejection_precedes_session_creation(
        self, endpoint, channel, error, status, ingest_client, bot_with_text_channel, mock_cog
    ):
        bot_with_text_channel.get_channel.return_value = None
        bot_with_text_channel.fetch_channel = AsyncMock(
            side_effect=LookupError("unreachable") if channel == "2" else None
        )
        response = await ingest_client.post(
            f"/api/{endpoint}", json={"prompt": "hi", "channel_id": channel}, headers=self.AUTH
        )
        assert response.status == status
        assert await response.json() == {"error": error}
        mock_cog.spawn_session.assert_not_called()

    @pytest.mark.parametrize("endpoint", ["spawn", "ingest"])
    async def test_cumulative_attachment_limit(
        self, endpoint, ingest_client, mock_cog, tmp_path, monkeypatch
    ):
        from claude_discord.ext import api_server

        monkeypatch.setattr(api_server, f"_MAX_{endpoint.upper()}_TOTAL_BYTES", 3)
        files = [{"filename": name, "data": "YWJj"} for name in ("first", "second")]
        response = await ingest_client.post(
            f"/api/{endpoint}", json={"prompt": "hi", "attachments": files}, headers=self.AUTH
        )
        assert response.status == 413
        assert await response.json() == {"error": "Attachments exceed total size limit"}
        mock_cog.spawn_session.assert_not_called()
        # Ingest persists each valid file as it arrives. Spawn only passes bytes to the cog.
        saved = sorted(p.name for p in tmp_path.glob("ingest/*/*"))
        assert saved == (["first"] if endpoint == "ingest" else [])

    async def test_ingest_disabled_without_token(
        self, repo: NotificationRepository, bot_with_text_channel: MagicMock
    ) -> None:
        api = ApiServer(repo=repo, bot=bot_with_text_channel, default_channel_id=12345)
        async with TestClient(TestServer(api.app)) as client:
            resp = await client.post("/api/ingest", json={"content": "hi"}, headers=self.AUTH)
            assert resp.status == 503

    async def test_ingest_missing_auth_returns_401(self, ingest_client: TestClient) -> None:
        resp = await ingest_client.post("/api/ingest", json={"content": "hi"})
        assert resp.status == 401

    async def test_ingest_wrong_token_returns_401(self, ingest_client: TestClient) -> None:
        resp = await ingest_client.post(
            "/api/ingest",
            json={"content": "hi"},
            headers={"Authorization": "Bearer nope"},
        )
        assert resp.status == 401

    async def test_ingest_returns_201_with_thread_info(self, ingest_client: TestClient) -> None:
        resp = await ingest_client.post(
            "/api/ingest", json={"content": "Teams thread body"}, headers=self.AUTH
        )
        assert resp.status == 201
        data = await resp.json()
        assert data["status"] == "spawned"
        assert data["thread_id"] == "111222333"
        assert data["attachments_saved"] == 0

    @pytest.fixture
    async def work_repo(self, tmp_path, ingest_api: ApiServer):
        from claude_discord.console.work_repo import WorkItemRepository

        r = WorkItemRepository(str(tmp_path / "work.db"))
        await r.init_db()
        ingest_api._console = MagicMock(work_repo=r)
        return r

    async def test_teams_reply_draft_lands_on_the_board_at_p0(
        self, ingest_client: TestClient, work_repo
    ) -> None:
        """Someone in Teams waits for a reply draft: it starts at P0, not the default."""
        body = (
            "Microsoft Teams のスレッドが、サーバー上に1発言1ファイルで同期されています。\n\n"
            "このスレッドへの返信ドラフトを作成してください。"
        )
        resp = await ingest_client.post("/api/ingest", json={"content": body}, headers=self.AUTH)
        assert resp.status == 201
        item = await work_repo.get("t111222333")
        assert item is not None
        assert item.priority == 0
        assert item.tags == ("teams-exporter",)

    async def test_ingest_tags_label_the_thread(self, ingest_client: TestClient, work_repo) -> None:
        """An integration names its threads so a saved view can select them."""
        resp = await ingest_client.post(
            "/api/ingest",
            json={"content": "Monthly sweep", "tags": ["Monthly-Report", "monthly-report"]},
            headers=self.AUTH,
        )
        assert resp.status == 201
        item = await work_repo.get("t111222333")
        assert item is not None
        assert item.tags == ("monthly-report",)
        assert item.priority == 2

    async def test_bad_ingest_tags_are_400_before_spawning(
        self, ingest_client: TestClient, mock_cog: MagicMock
    ) -> None:
        resp = await ingest_client.post(
            "/api/ingest", json={"content": "x", "tags": ["two words"]}, headers=self.AUTH
        )
        assert resp.status == 400
        mock_cog.spawn_session.assert_not_called()

    async def test_other_ingest_keeps_the_default_priority(
        self, ingest_client: TestClient, work_repo
    ) -> None:
        """A monthly report sweep is not a reply someone is waiting on."""
        body = "Microsoft Teams の全チャット・全チャネルを、1発言1ファイルで同期しました。"
        resp = await ingest_client.post("/api/ingest", json={"content": body}, headers=self.AUTH)
        assert resp.status == 201
        assert await work_repo.get("t111222333") is None

    async def test_reply_draft_without_console_still_spawns(
        self, ingest_client: TestClient
    ) -> None:
        resp = await ingest_client.post(
            "/api/ingest",
            json={"content": "[Teams Channel Exporter] reply please"},
            headers=self.AUTH,
        )
        assert resp.status == 201

    async def test_ingest_missing_content_returns_400(self, ingest_client: TestClient) -> None:
        resp = await ingest_client.post("/api/ingest", json={}, headers=self.AUTH)
        assert resp.status == 400

    async def test_ingest_accepts_prompt_alias(
        self, ingest_client: TestClient, mock_cog: MagicMock
    ) -> None:
        resp = await ingest_client.post(
            "/api/ingest", json={"prompt": "Via alias"}, headers=self.AUTH
        )
        assert resp.status == 201
        _channel, prompt = mock_cog.spawn_session.call_args.args
        assert prompt == "Via alias"

    async def test_ingest_saves_attachment_and_references_path(
        self, ingest_client: TestClient, mock_cog: MagicMock, tmp_path
    ) -> None:

        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "See attached",
                "attachments": [_attachment("report.txt", b"hello file")],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        data = await resp.json()
        assert data["attachments_saved"] == 1

        # File written under {working_dir}/ingest/**/report.txt with correct bytes
        matches = list(tmp_path.glob("ingest/*/report.txt"))
        assert len(matches) == 1
        assert matches[0].read_bytes() == b"hello file"

        # Saved path is referenced in the prompt passed to spawn_session
        _channel, prompt = mock_cog.spawn_session.call_args.args
        assert "report.txt" in prompt
        assert str(matches[0]) in prompt

    async def test_ingest_rejects_path_traversal_filename(
        self, ingest_client: TestClient, tmp_path
    ) -> None:

        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "evil",
                "attachments": [_attachment("../../etc/passwd", b"x")],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        # Nothing written outside the ingest dir; basename sanitised to "passwd"
        assert list(tmp_path.glob("ingest/*/passwd"))
        assert not list(tmp_path.glob("**/etc/passwd"))

    async def test_ingest_invalid_base64_returns_400(self, ingest_client: TestClient) -> None:
        resp = await ingest_client.post(
            "/api/ingest",
            json={"content": "x", "attachments": [{"filename": "a.bin", "data": "!!!notb64"}]},
            headers=self.AUTH,
        )
        assert resp.status == 400

    async def test_ingest_extracts_zip_bundle_and_lists_extracted_files(
        self, ingest_client: TestClient, mock_cog: MagicMock, tmp_path
    ) -> None:
        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "See bundle",
                "attachments": [
                    _zip_attachment(
                        "bundle.zip",
                        ("a.txt", b"alpha"),
                        ("docs/b.md", b"# beta"),
                        compression=zipfile.ZIP_DEFLATED,
                    )
                ],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201

        # Zip is expanded on disk; its members exist with correct bytes.
        a = list(tmp_path.glob("ingest/*/**/a.txt"))
        b = list(tmp_path.glob("ingest/*/**/b.md"))
        assert len(a) == 1 and a[0].read_bytes() == b"alpha"
        assert len(b) == 1 and b[0].read_bytes() == b"# beta"

        # The zip archive itself is removed after extraction.
        assert not list(tmp_path.glob("ingest/*/bundle.zip"))

        # Prompt references the extracted files (paths only), not the zip name.
        _channel, prompt = mock_cog.spawn_session.call_args.args
        assert "a.txt" in prompt
        assert "b.md" in prompt
        assert "bundle.zip" not in prompt

    async def test_ingest_zip_extraction_blocks_zip_slip(
        self, ingest_client: TestClient, tmp_path
    ) -> None:
        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "evil zip",
                "attachments": [
                    _zip_attachment(
                        "bundle.zip",
                        ("../../evil.txt", b"pwned"),
                        ("ok.txt", b"safe"),
                        compression=zipfile.ZIP_DEFLATED,
                    )
                ],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        # Nothing escapes the ingest dir.
        assert not list(tmp_path.glob("**/evil.txt"))

    async def test_two_attachments_with_the_same_name_both_survive(
        self, ingest_client: TestClient, tmp_path
    ) -> None:
        # Teams names every pasted screenshot "image.png". Writing both to the
        # same path left one file where two were sent, and the saved count still
        # said 2 — a loss indistinguishable from success.

        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "two shots",
                "attachments": [
                    _attachment("image.png", b"first"),
                    _attachment("image.png", b"second"),
                ],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        files = sorted(p.read_bytes() for p in tmp_path.glob("ingest/*/image*.png"))
        assert files == [b"first", b"second"]

    async def test_zip_members_with_the_same_name_both_survive(
        self, ingest_client: TestClient, tmp_path
    ) -> None:
        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "dup members",
                "attachments": [
                    _zip_attachment("b.zip", ("image.png", b"first"), ("image.png", b"second"))
                ],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        files = sorted(p.read_bytes() for p in tmp_path.glob("ingest/*/**/image*.png"))
        assert files == [b"first", b"second"]

    @pytest.fixture
    def api(self, repo, bot_with_text_channel, tmp_path) -> ApiServer:
        return ApiServer(repo=repo, bot=bot_with_text_channel, working_dir=str(tmp_path))

    def test_unique_path_refuses_a_path_outside_the_ingest_root(self, api, tmp_path) -> None:
        # Containment is re-established at the filesystem call itself, not only
        # by the basename sanitiser far upstream.
        from pathlib import Path

        assert api._unique_path(Path("/etc/passwd")) is None
        assert api._unique_path(tmp_path / "ingest" / ".." / ".." / "escape.txt") is None
        inside = api._unique_path(tmp_path / "ingest" / "req" / "ok.txt")
        assert inside is not None and str(inside).startswith(str((tmp_path / "ingest").resolve()))

    def test_unique_path_walks_past_existing_collisions(self, api, tmp_path) -> None:
        # The disambiguation loop is what stops a same-named attachment from
        # overwriting an earlier one, so it has to keep stepping past every name
        # already taken — not just the first.
        dest = tmp_path / "ingest" / "req"
        dest.mkdir(parents=True)
        (dest / "image.png").write_bytes(b"a")
        (dest / "image_2.png").write_bytes(b"b")
        got = api._unique_path(dest / "image.png")
        assert got is not None and got.name == "image_3.png"

    def test_unique_path_refuses_rather_than_inventing_a_name_when_exhausted(
        self, api, tmp_path, monkeypatch
    ) -> None:
        # Every candidate taken → refuse (the caller turns this into a 400)
        # rather than fall back to a random name nothing else can predict.
        (tmp_path / "ingest").mkdir()
        monkeypatch.setattr(os.path, "exists", lambda _p: True)
        assert api._unique_path(tmp_path / "ingest" / "image.png") is None

    def test_contained_path_rejects_a_sibling_with_the_root_as_a_name_prefix(
        self, api, tmp_path
    ) -> None:
        # "/…/ingest-evil" starts with "/…/ingest" as a *string* but is not
        # inside it. The guard compares against root + os.sep for this reason.
        (tmp_path / "ingest").mkdir()
        sibling = tmp_path / "ingest-evil"
        sibling.mkdir()
        assert api._contained_path(sibling / "loot.txt") is None
        assert api._contained_path(tmp_path / "ingest" / "ok.txt") is not None

    async def test_manifest_shortfall_warns_the_session_and_the_caller(
        self, ingest_client: TestClient, mock_cog: MagicMock, tmp_path
    ) -> None:

        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "See attached",
                "attachments": [_attachment("shot.png", b"png")],
                "attachments_manifest": [
                    {"name": "shot.png", "message": "返信 1"},
                    {
                        "name": "ACMEdebug.log",
                        "status": "linked",
                        "message": "返信 2",
                        "reason": "SharePoint download failed",
                    },
                ],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        data = await resp.json()

        # The caller — the only party that can re-send — is told what is missing.
        assert data["attachments"]["verified"] is True
        assert data["attachments"]["complete"] is False
        assert data["attachments"]["not_delivered"][0]["name"] == "ACMEdebug.log"

        # The session is told before it is asked to do anything.
        _channel, prompt = mock_cog.spawn_session.call_args.args
        assert "ACMEdebug.log" in prompt
        assert "返信 2" in prompt
        assert prompt.index("⚠️") < prompt.index("See attached")

        # And the ledger is written next to the files.
        report = list(tmp_path.glob("ingest/*/ATTACHMENTS-REPORT.md"))
        assert len(report) == 1
        assert "ACMEdebug.log" in report[0].read_text(encoding="utf-8")

    async def test_complete_manifest_adds_no_warning(
        self, ingest_client: TestClient, mock_cog: MagicMock
    ) -> None:

        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "See attached",
                "attachments": [_attachment("shot.png", b"png")],
                "attachments_manifest": [{"name": "shot.png", "message": "返信 1"}],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        assert (await resp.json())["attachments"]["complete"] is True
        _channel, prompt = mock_cog.spawn_session.call_args.args
        assert "⚠️" not in prompt

    async def test_ingest_without_a_manifest_still_works_unverified(
        self, ingest_client: TestClient
    ) -> None:
        # Zero-Config: an older client that knows nothing about manifests must
        # keep working, and must not be reported as verified-complete.
        resp = await ingest_client.post(
            "/api/ingest", json={"content": "no manifest"}, headers=self.AUTH
        )
        assert resp.status == 201
        attachments = (await resp.json())["attachments"]
        assert attachments["verified"] is False
        assert attachments["complete"] is None

    async def test_malformed_manifest_returns_400(self, ingest_client: TestClient) -> None:
        resp = await ingest_client.post(
            "/api/ingest",
            json={"content": "x", "attachments_manifest": "not-a-list"},
            headers=self.AUTH,
        )
        assert resp.status == 400

    async def test_strict_mode_refuses_a_lossy_ingest(
        self,
        repo: NotificationRepository,
        bot_with_text_channel: MagicMock,
        mock_cog: MagicMock,
        tmp_path,
    ) -> None:
        api = self._ingest_api(repo, bot_with_text_channel, tmp_path, ingest_require_complete=True)
        async with TestClient(TestServer(api.app)) as client:
            resp = await client.post(
                "/api/ingest",
                json={
                    "content": "x",
                    "attachments_manifest": [{"name": "gone.log", "status": "failed"}],
                },
                headers=self.AUTH,
            )
            assert resp.status == 409
            assert (await resp.json())["attachments"]["not_delivered"][0]["name"] == "gone.log"
            # No session was started on partial evidence.
            mock_cog.spawn_session.assert_not_called()


class TestIngestResult(_IngestFixtures):
    """Tests for /api/ingest result capture + GET /api/ingest/{result_id}."""

    @pytest.fixture
    async def ingest_repo(self, tmp_path):
        from claude_discord.database.ingest_repo import IngestResultRepository

        results = IngestResultRepository(str(tmp_path / "results.db"))
        await results.init_db()
        return results

    @pytest.fixture
    async def result_client(
        self,
        repo: NotificationRepository,
        bot_with_text_channel: MagicMock,
        ingest_repo,
        tmp_path,
    ) -> TestClient:
        api = self._ingest_api(repo, bot_with_text_channel, tmp_path, ingest_repo=ingest_repo)
        async with TestClient(TestServer(api.app)) as client:
            yield client

    async def test_post_returns_result_id_when_repo_configured(
        self, result_client: TestClient
    ) -> None:
        resp = await result_client.post("/api/ingest", json={"content": "hello"}, headers=self.AUTH)
        assert resp.status == 201
        data = await resp.json()
        assert "result_id" in data
        assert len(data["result_id"]) > 0

    async def test_get_result_running_then_done(
        self, result_client: TestClient, ingest_repo
    ) -> None:
        resp = await result_client.post("/api/ingest", json={"content": "hello"}, headers=self.AUTH)
        result_id = (await resp.json())["result_id"]

        # Immediately after spawn, the result is still being produced.
        poll = await result_client.get(f"/api/ingest/{result_id}", headers=self.AUTH)
        assert poll.status == 200
        running = await poll.json()
        assert running["status"] == "running"
        assert running["thread_id"] == "111222333"

        # Simulate the session finishing and firing the result sink.
        await ingest_repo.set_result(result_id, "the generated answer")

        poll2 = await result_client.get(f"/api/ingest/{result_id}", headers=self.AUTH)
        done = await poll2.json()
        assert done["status"] == "done"
        assert done["result"] == "the generated answer"

    async def test_sink_passed_to_spawn_writes_result(
        self, result_client: TestClient, mock_cog: MagicMock, ingest_repo
    ) -> None:
        resp = await result_client.post("/api/ingest", json={"content": "hello"}, headers=self.AUTH)
        result_id = (await resp.json())["result_id"]

        # The handler must pass a result_sink to spawn_session.
        sink = mock_cog.spawn_session.call_args.kwargs["result_sink"]
        assert sink is not None

        # Invoking the sink (as the real session would) persists the answer.
        await sink("answer via sink", None)
        rec = await ingest_repo.get(result_id)
        assert rec["status"] == "done"
        assert rec["result"] == "answer via sink"

        # Error path routes to set_error.
        await sink(None, "kaboom")
        rec2 = await ingest_repo.get(result_id)
        assert rec2["status"] == "error"
        assert rec2["error"] == "kaboom"

    async def test_sink_attaches_plain_text_answer_with_line_breaks(
        self, result_client: TestClient, mock_cog: MagicMock, ingest_repo
    ) -> None:
        resp = await result_client.post("/api/ingest", json={"content": "hello"}, headers=self.AUTH)
        result_id = (await resp.json())["result_id"]
        sink = mock_cog.spawn_session.call_args.kwargs["result_sink"]

        with patch(
            "claude_discord.ext.api_server.send_file_blobs",
            new_callable=AsyncMock,
        ) as send_file_blobs:
            await sink("first line\n第二行\nthird line", None)

        rec = await ingest_repo.get(result_id)
        assert rec["result"] == "first line\n第二行\nthird line"
        poll = await result_client.get(f"/api/ingest/{result_id}", headers=self.AUTH)
        assert poll.status == 200
        assert await poll.json() == {
            "result_id": result_id,
            "status": "done",
            "result": "first line\n第二行\nthird line",
            "error": None,
            "thread_id": "111222333",
            "thread_name": "Ingested thread",
        }
        assert send_file_blobs.await_count == 1
        thread, attachment_blobs = send_file_blobs.await_args.args[:2]
        assert thread.id == 111222333
        assert attachment_blobs == [
            ("ccdb-answer.md", "first line\n第二行\nthird line".encode()),
            ("ccdb-answer.txt", "first line\n第二行\nthird line".encode()),
        ]
        assert send_file_blobs.await_args.kwargs["content"] == "-# 📎 Answer attached"

    async def test_sink_does_not_attach_on_error(
        self, result_client: TestClient, mock_cog: MagicMock
    ) -> None:
        resp = await result_client.post("/api/ingest", json={"content": "hello"}, headers=self.AUTH)
        assert resp.status == 201
        sink = mock_cog.spawn_session.call_args.kwargs["result_sink"]

        with patch(
            "claude_discord.ext.api_server.send_file_blobs",
            new_callable=AsyncMock,
        ) as send_file_blobs:
            await sink(None, "kaboom")

        send_file_blobs.assert_not_awaited()

    async def test_get_unknown_result_404(self, result_client: TestClient) -> None:
        resp = await result_client.get("/api/ingest/does-not-exist", headers=self.AUTH)
        assert resp.status == 404

    async def test_get_result_requires_auth(self, result_client: TestClient) -> None:
        resp = await result_client.get("/api/ingest/anything")
        assert resp.status == 401

    async def test_get_result_wrong_token_401(self, result_client: TestClient) -> None:
        resp = await result_client.get(
            "/api/ingest/anything", headers={"Authorization": "Bearer nope"}
        )
        assert resp.status == 401

    async def test_no_result_id_without_repo(self, ingest_client: TestClient) -> None:
        # No ingest_repo wired → endpoint still works, just no result retrieval.
        resp = await ingest_client.post("/api/ingest", json={"content": "hello"}, headers=self.AUTH)
        data = await resp.json()
        assert "result_id" not in data
        # GET returns 503 when retrieval isn't configured.
        poll = await ingest_client.get("/api/ingest/whatever", headers=self.AUTH)
        assert poll.status == 503

    async def test_ingest_pings_and_joins_owner(
        self, repo: NotificationRepository, ingest_repo, tmp_path, bot_with_text_channel, mock_cog
    ) -> None:
        """An ingest session auto-joins + @mentions the bot owner on start, and
        pings them again on completion so a long-running result is delivered
        asynchronously over Discord (no foreground poller needed)."""
        cog = mock_cog
        thread = cog.spawn_session.return_value
        thread.name = "ACME thread"
        thread.send = AsyncMock()
        thread.add_user = AsyncMock()
        bot_with_text_channel.owner_id = 999
        api = self._ingest_api(repo, bot_with_text_channel, tmp_path, ingest_repo=ingest_repo)
        async with TestClient(TestServer(api.app)) as client:
            resp = await client.post("/api/ingest", json={"content": "hi"}, headers=self.AUTH)
            assert resp.status == 201

            # Owner auto-joined the thread.
            thread.add_user.assert_awaited()

            # Start ping mentions the owner.
            contents = [c.kwargs.get("content", "") for c in thread.send.call_args_list]
            assert any("<@999>" in s and "開始" in s for s in contents)

            # Completion: invoking the captured sink pings the owner again.
            sink = cog.spawn_session.call_args.kwargs["result_sink"]
            await sink("the answer", None)
            contents = [c.kwargs.get("content", "") for c in thread.send.call_args_list]
            assert any("<@999>" in s and "回答ができました" in s for s in contents)


class TestBinaryAttachmentMisdetectedAsZip(_IngestFixtures):
    """A binary attachment must survive being mistaken for a zip archive.

    ``zipfile.is_zipfile()`` looks for the end-of-central-directory signature
    (``PK\\x05\\x06``) near the end of the file — it does not require the file to
    *start* like a zip. Any binary can contain those four bytes by chance, and
    Windows event logs (.evtx), memory dumps and packet captures are exactly the
    kind of large opaque blobs where that happens.

    When it did, the expander treated the file as an archive, "extracted" its
    zero members, and then deleted the original — destroying the attachment and
    reporting ``attachments_saved: 0``. Reproduced against the live endpoint
    with a real 1.1 MB Admin.evtx before this was fixed.
    """

    @staticmethod
    def _evtx_containing_eocd() -> bytes:
        """A .evtx-shaped blob ending in a well-formed, empty EOCD record.

        Built deterministically rather than by scribbling the signature into
        random bytes: ``is_zipfile`` also validates the trailing comment-length
        field, so a random blob only trips it some of the time and the test
        would be flaky. This is the worst realistic case — a binary that any
        zip reader agrees is an archive containing nothing.
        """
        import struct

        eocd = b"PK\x05\x06" + struct.pack("<HHHHIIH", 0, 0, 0, 0, 0, 0, 0)
        return b"ElfFile\x00" + bytes(200_000) + eocd

    async def test_binary_that_looks_like_a_zip_is_not_deleted(
        self, ingest_client: TestClient, tmp_path
    ) -> None:
        import hashlib

        raw = self._evtx_containing_eocd()
        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "see log",
                "attachments": [_attachment("Admin.evtx", raw)],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        assert (await resp.json())["attachments_saved"] == 1

        found = list(tmp_path.glob("ingest/*/Admin.evtx"))
        assert len(found) == 1, "the attachment must still exist on disk"
        assert hashlib.sha256(found[0].read_bytes()).hexdigest() == (
            hashlib.sha256(raw).hexdigest()
        ), "and must be byte-for-byte intact"

    async def test_a_genuinely_empty_zip_is_kept_rather_than_deleted(
        self, ingest_client: TestClient, tmp_path
    ) -> None:
        # Nothing to replace it with, so removing it would leave the session
        # with strictly less than it was sent.
        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "empty bundle",
                "attachments": [_zip_attachment("b.zip")],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        assert list(tmp_path.glob("ingest/*/b.zip"))

    async def test_a_real_bundle_is_still_expanded_and_the_zip_removed(
        self, ingest_client: TestClient, tmp_path
    ) -> None:
        # The behaviour that must not regress.
        resp = await ingest_client.post(
            "/api/ingest",
            json={
                "content": "bundle",
                "attachments": [
                    _zip_attachment("teams-attachments.zip", ("Admin.evtx", b"ElfFile\x00payload"))
                ],
            },
            headers=self.AUTH,
        )
        assert resp.status == 201
        member = list(tmp_path.glob("ingest/*/**/Admin.evtx"))
        assert len(member) == 1
        assert member[0].read_bytes() == b"ElfFile\x00payload"
        assert not list(tmp_path.glob("ingest/*/teams-attachments.zip"))
