"""Discord conversations carried over to the Console when Discord is switched off."""

from __future__ import annotations

from pathlib import Path

import pytest

from claude_discord.console import discord_adoption as adoption
from claude_discord.console.conversations import ConversationRepository
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.models import init_db
from tests.sqlite_helpers import transaction

DISCORD = 1580218870642507937
CHILD = 1580218870642500001
CONSOLE = 5926051783105399064
SMALL = 42


@pytest.fixture
async def db(tmp_path: Path) -> str:
    path = str(tmp_path / "sessions.db")
    await init_db(path)
    await ConversationRepository(path).init_db()
    await WorkItemRepository(path).init_db()
    with transaction(path) as con:
        con.executemany(
            "INSERT INTO sessions (thread_id, session_id, origin) VALUES (?, ?, ?)",
            [
                (DISCORD, "s-discord", "discord"),
                (CONSOLE, "s-console", "console"),
                (SMALL, "x", "d"),
            ],
        )
        con.execute(
            "INSERT INTO frontend_threads (thread_key, frontend, external_id)"
            " VALUES (?, 'console', 'c1')",
            (CONSOLE,),
        )
        con.execute(
            "INSERT INTO frontend_threads (thread_key, frontend, external_id)"
            " VALUES (?, 'discord', ?)",
            (DISCORD, str(DISCORD)),
        )
        con.execute(
            "INSERT INTO console_conversations VALUES (?, 'native', '2026-01-01T00:00:00Z', "
            "'2026-01-01T00:00:00Z')",
            (CONSOLE,),
        )
        con.execute(
            "INSERT INTO thread_lineage (thread_id, parent_thread_id, family_code)"
            " VALUES (?, ?, 'AB')",
            (CHILD, DISCORD),
        )
        con.execute(
            "INSERT INTO work_items (id, thread_id, title, state, created_at, updated_at)"
            " VALUES (?, ?, 'Known title', 'open', '2026-12-01', '2026-12-09T00:00:00Z')",
            (f"t{DISCORD}", DISCORD),
        )
    return path


def _rows(path: str, sql: str, *args: object) -> list[tuple[object, ...]]:
    with transaction(path) as con:
        return con.execute(sql, args).fetchall()


class FakeReader:
    def __init__(self, names: dict[int, str], messages: dict[int, list[adoption.CopiedMessage]]):
        self.names = names
        self.msgs = messages
        self.calls = 0
        self.reject = False

    async def thread(self, key: int) -> adoption.ThreadInfo | None:
        self.calls += 1
        if self.reject:
            raise PermissionError("bad token")
        name = self.names.get(key)
        return adoption.ThreadInfo(name=name, parent_id="999") if name else None

    async def messages(self, key: int, limit: int) -> list[adoption.CopiedMessage]:
        return self.msgs.get(key, [])[-limit:]


async def _nosleep(_: float) -> None:
    return None


async def test_adopt_makes_discord_threads_console_conversations(db: str) -> None:
    conversations = ConversationRepository(db)
    report = await adoption.adopt(db, conversations)

    assert sorted(report.adopted) == sorted([DISCORD, CHILD])
    assert _rows(
        db, "SELECT frontend, external_id FROM frontend_threads WHERE thread_key = ?", DISCORD
    ) == [("console", f"discord:{DISCORD}")]
    child = await conversations.get(CHILD)
    assert child is not None and child.name == f"Discord thread {CHILD}"
    parent = await conversations.get(DISCORD)
    assert parent is not None and parent.name == "Known title"
    assert parent.created_at == adoption.snowflake_time(DISCORD)
    # Console-native and non-Discord keys are untouched.
    assert (await conversations.get(CONSOLE)).name == "native"  # type: ignore[union-attr]
    assert await conversations.get(SMALL) is None
    # The session the turn resumes is still keyed the same.
    assert _rows(db, "SELECT session_id FROM sessions WHERE thread_id = ?", DISCORD) == [
        ("s-discord",)
    ]


async def test_adopt_is_idempotent(db: str) -> None:
    conversations = ConversationRepository(db)
    await adoption.adopt(db, conversations)
    again = await adoption.adopt(db, conversations)
    assert again.adopted == []


async def test_console_frontend_owns_an_adopted_thread(db: str) -> None:
    from claude_discord.console.surface import ConsoleFrontend
    from claude_discord.database.frontend_thread_repo import FrontendThreadRepository

    conversations = ConversationRepository(db)
    frontend = ConsoleFrontend(conversations, FrontendThreadRepository(db))
    assert await frontend.resolve_surface(DISCORD) is None
    await adoption.adopt(db, conversations)
    assert await frontend.resolve_surface(DISCORD) is not None


async def test_copy_reads_names_and_history_once(db: str) -> None:
    conversations = ConversationRepository(db)
    await adoption.adopt(db, conversations)
    old = adoption.CopiedMessage("ebi", False, "hello", "2026-12-01T00:00:00Z")
    answer = adoption.CopiedMessage("relay", True, "hi there", "2026-12-01T00:00:05Z")
    reader = FakeReader({DISCORD: "❓ Real name"}, {DISCORD: [old, answer]})
    # A message written in the Console before the copy ran.
    await conversations.append(DISCORD, author="ebi", is_bot=False, content="new from console")

    copied = await adoption.copy_from_discord(db, reader, limit=100, sleep=_nosleep)  # type: ignore[arg-type]

    assert copied == 2
    assert (await conversations.get(DISCORD)).name == "❓ Real name"  # type: ignore[union-attr]
    history = [m.content for m in await conversations.history(DISCORD, 10)]
    assert history == ["hello", "hi there", "new from console"]
    assert _rows(
        db, "SELECT parent_external_id FROM frontend_threads WHERE thread_key = ?", DISCORD
    ) == [("999",)]
    # Marked done: a second run reads nothing again.
    reader.calls = 0
    assert await adoption.copy_from_discord(db, reader, limit=100, sleep=_nosleep) == 0  # type: ignore[arg-type]
    assert reader.calls == 0


async def test_copy_keeps_a_marker_set_in_the_console(db: str) -> None:
    conversations = ConversationRepository(db)
    await adoption.adopt(db, conversations)
    await conversations.set_name(DISCORD, "🏁 Known title")
    reader = FakeReader({DISCORD: "Discord name"}, {})
    await adoption.copy_from_discord(db, reader, limit=100, sleep=_nosleep)  # type: ignore[arg-type]
    assert (await conversations.get(DISCORD)).name == "🏁 Known title"  # type: ignore[union-attr]


async def test_copy_stops_when_discord_rejects_the_token(db: str) -> None:
    await adoption.adopt(db, ConversationRepository(db))
    reader = FakeReader({}, {})
    reader.reject = True
    assert await adoption.copy_from_discord(db, reader, limit=100, sleep=_nosleep) == 0  # type: ignore[arg-type]
    # Nothing marked: the next start tries again.
    assert _rows(db, "SELECT COUNT(*) FROM discord_adoption WHERE history_at IS NULL") == [(2,)]


async def test_release_hands_threads_back_and_readoption_reads_again(db: str) -> None:
    conversations = ConversationRepository(db)
    await adoption.adopt(db, conversations)
    msg = adoption.CopiedMessage("ebi", False, "hello", "2026-12-01T00:00:00Z")
    reader = FakeReader({DISCORD: "Real"}, {DISCORD: [msg]})
    await adoption.copy_from_discord(db, reader, limit=100, sleep=_nosleep)  # type: ignore[arg-type]

    assert await adoption.release(db) == 2
    assert _rows(
        db, "SELECT frontend, external_id FROM frontend_threads WHERE thread_key = ?", DISCORD
    ) == [("discord", str(DISCORD))]
    assert await conversations.get(DISCORD) is None
    assert _rows(db, "SELECT COUNT(*) FROM console_messages WHERE thread_key = ?", DISCORD) == [
        (1,)
    ]
    assert await adoption.release(db) == 0

    later = adoption.CopiedMessage("ebi", False, "said on discord", "2026-12-05T00:00:00Z")
    reader.msgs[DISCORD] = [msg, later]
    assert DISCORD in (await adoption.adopt(db, conversations)).adopted
    await adoption.copy_from_discord(db, reader, limit=100, sleep=_nosleep)  # type: ignore[arg-type]
    assert (await conversations.get(DISCORD)).name == "Real"  # type: ignore[union-attr]
    assert [m.content for m in await conversations.history(DISCORD, 10)] == [
        "hello",
        "said on discord",
    ]


def test_reduce_message_keeps_conversation_and_drops_notices() -> None:
    human = {
        "type": 0,
        "author": {"username": "ebi", "global_name": "Ebi"},
        "content": "hi",
        "timestamp": "2026-12-09T23:08:01.123000+00:00",
        "attachments": [{"filename": "a.png"}],
    }
    reduced = adoption.reduce_message(human)
    assert reduced == adoption.CopiedMessage("Ebi", False, "hi\n\n📎 a.png", "2026-12-09T23:08:01Z")
    assert adoption.reduce_message({**human, "type": 18}) is None  # thread created notice
    status = {
        "type": 0,
        "author": {"username": "bot", "bot": True},
        "content": "",
        "embeds": [{"title": "Session started", "color": 0x00FF00}],
    }
    assert adoption.reduce_message(status) is None
    ask = {
        **status,
        "embeds": [{"title": "Question", "description": "Pick one", "color": 0x00BFFF}],
    }
    reduced_ask = adoption.reduce_message(ask)
    assert reduced_ask is not None and reduced_ask.content == "Question\nPick one"


def test_history_limit_reads_the_environment() -> None:
    assert adoption.history_limit({}) == adoption.DEFAULT_HISTORY
    assert adoption.history_limit({adoption.HISTORY_ENV: "0"}) == 0
    assert adoption.history_limit({adoption.HISTORY_ENV: "500"}) == adoption.MAX_PAGE
    assert adoption.history_limit({adoption.HISTORY_ENV: "x"}) == adoption.DEFAULT_HISTORY
