"""Who started a conversation: a person or the relay (console/starter.py)."""

from __future__ import annotations

import pytest

from claude_discord.console.conversations import ConversationRepository
from claude_discord.console.starter import (
    OPENING_MESSAGES,
    STARTED_BY_AUTO,
    STARTED_BY_HUMAN,
    started_by,
)


@pytest.mark.parametrize(
    ("opening", "expected"),
    [
        # A person typed the first message in the Console (OIDC, passkey, API token).
        ([("oidc:someone@example.com", False, "Fix the build")], STARTED_BY_HUMAN),
        ([("token", False, "調べて")], STARTED_BY_HUMAN),
        # A person's first words may look like a machine prompt; the author decides.
        ([("token", False, "[URGENT] look at this")], STARTED_BY_HUMAN),
        # Spawned child, wait resume, restart, relay from another session.
        ([("agent session", False, "# Task\nDo X")], STARTED_BY_AUTO),
        ([("wait", False, "[WAIT FINISHED — automatic continuation]")], STARTED_BY_AUTO),
        ([("restart", False, "resume")], STARTED_BY_AUTO),
        ([("thread 123", False, "hello")], STARTED_BY_AUTO),
        # The bot posted the prompt itself (scheduled job, alert).
        ([("Relay", True, "🚨 job failed. The AI is investigating...")], STARTED_BY_AUTO),
        # Preamble is stepped over: the prompt after it decides.
        (
            [("agent", True, "📎 **Context Links** - [Status](x)"), ("token", False, "do it")],
            STARTED_BY_HUMAN,
        ),
        (
            [("agent", True, "🔄 Bot restarted. Running…"), ("agent session", False, "go")],
            STARTED_BY_AUTO,
        ),
        ([("agent", True, "-# ⏺ Session running"), ("", True, "")], None),
        ([], None),
    ],
)
def test_started_by(opening: list[tuple[str, bool, str]], expected: str | None) -> None:
    assert started_by(opening) == expected


async def test_openings_reads_first_messages_in_order(tmp_path) -> None:
    repo = ConversationRepository(str(tmp_path / "c.db"))
    await repo.init_db()
    await repo.create(1, "one")
    await repo.create(2, "two")
    for n in range(OPENING_MESSAGES + 2):
        await repo.append(1, author="token", is_bot=False, content=f"m{n}")
    await repo.append(2, author="agent session", is_bot=False, content="x" * 500)

    got = await repo.openings([1, 2, 3], OPENING_MESSAGES)

    assert [m[2] for m in got[1]] == [f"m{n}" for n in range(OPENING_MESSAGES)]
    assert got[2] == [("agent session", False, "x" * 200)]
    assert 3 not in got
    assert started_by(got[1]) == STARTED_BY_HUMAN
    assert started_by(got[2]) == STARTED_BY_AUTO
