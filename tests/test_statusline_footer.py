"""The active Claude footer combines the API label and optional statusLine in that order."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from claude_discord.cogs.event_processor import _post_engine_status_footer

_STATUSLINE_MOD = "claude_discord.discord_ui.statusline"


@pytest.mark.parametrize(
    ("label", "statusline", "expected"),
    [
        ("Anthropic API (direct)", None, "🔗 API: Anthropic API (direct)"),
        (None, None, None),
        (None, "Ctx 45%", "Ctx 45%"),
        ("Foundry", "Ctx 45% | quota OK", "🔗 API: Foundry\nCtx 45% | quota OK"),
    ],
)
async def test_claude_footer(
    label: str | None, statusline: str | None, expected: str | None
) -> None:
    thread = AsyncMock()
    with (
        patch(
            f"{_STATUSLINE_MOD}.read_statusline_command", return_value="cmd" if statusline else None
        ),
        patch(f"{_STATUSLINE_MOD}.render_statusline", new=AsyncMock(return_value=statusline)),
    ):
        await _post_engine_status_footer(
            thread=thread,
            backend="claude",
            backend_settings=None,
            thread_id=1,
            codex_command="codex",
            working_dir=None,
            model="opus",
            context_window=200000,
            input_tokens=1000,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            api_label=label,
        )
    if expected is None:
        thread.send.assert_not_awaited()
    else:
        thread.send.assert_awaited_once_with(f"```\n{expected}\n```")
