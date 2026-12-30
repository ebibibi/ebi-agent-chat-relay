"""An upgrade notice waits for its restart and is finished after it (#2789)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from claude_discord import resumption
from claude_discord.cogs import auto_upgrade
from claude_discord.cogs.auto_upgrade import AutoUpgradeCog, UpgradeConfig, _SurfaceProgress
from claude_discord.database.settings_repo import SettingsRepository
from claude_discord.resumption import BY_RESTART
from claude_discord.thread_marker import OUTCOME_DONE

RESERVED = "🕒 Restart reserved: it happens later."


class Surface:
    def __init__(self, key: int) -> None:
        self.thread_key = key
        self.texts: list[str] = []
        self.outcomes: list[str | None] = []

    async def send_text(self, text: str) -> None:
        self.texts.append(text)

    async def set_outcome(self, outcome: str | None) -> None:
        self.outcomes.append(outcome)


def _cog(settings: SettingsRepository | None, *surfaces: Surface) -> AutoUpgradeCog:
    by_key = {s.thread_key: s for s in surfaces}
    bot = MagicMock()
    bot.headless = True
    bot.settings_repo = settings
    bot.frontend_router.resolve_surface = AsyncMock(side_effect=by_key.get)
    config = UpgradeConfig(package_name="pkg", trigger_prefix="upgrade", git_checkout=True)
    return AutoUpgradeCog(bot=bot, config=config)


async def _apply(cog: AutoUpgradeCog, surface: Surface, outcome: str) -> None:
    cog._update_checkout = AsyncMock(return_value=outcome)  # type: ignore[method-assign]
    await cog._run_pipeline(_SurfaceProgress(surface), status_target=None)


async def test_notices_resume_by_the_restart_and_are_done_after_it(api_db_path: str) -> None:
    settings = SettingsRepository(api_db_path)
    first, second = Surface(11), Surface(12)
    before = _cog(settings, first, second)
    await _apply(before, first, RESERVED)
    await _apply(before, second, RESERVED)

    assert first.outcomes == second.outcomes == []
    held = await resumption.own_resumes(wait_repo=None, task_repo=None)
    assert {key: resume.by for key, resume in held.items()} == {11: BY_RESTART, 12: BY_RESTART}

    resumption._until_restart.clear()  # the next process
    await _cog(settings, first, second).announce_restart()
    for surface in (first, second):
        assert surface.outcomes == [OUTCOME_DONE]
        assert surface.texts[-1].startswith("✅ Restarted")

    await _cog(settings, first, second).announce_restart()
    assert len(first.outcomes) == 1, "a reconnect does not repeat it"


async def test_one_unreachable_notice_does_not_keep_the_others_open(api_db_path: str) -> None:
    settings = SettingsRepository(api_db_path)
    gone, there = Surface(11), Surface(12)
    before = _cog(settings, gone, there)
    await _apply(before, gone, RESERVED)
    await _apply(before, there, RESERVED)
    await _cog(settings, there).announce_restart()
    assert there.outcomes == [OUTCOME_DONE]


async def test_a_restart_free_upgrade_is_done_at_once_on_any_frontend(api_db_path: str) -> None:
    surface = Surface(11)
    await _apply(_cog(SettingsRepository(api_db_path), surface), surface, "✅ Applied 1 file(s)")
    assert surface.outcomes == [OUTCOME_DONE]


async def test_without_a_settings_store_the_notice_is_finished_right_away() -> None:
    surface = Surface(11)
    await _apply(_cog(None, surface), surface, RESERVED)
    assert surface.outcomes == [OUTCOME_DONE]


async def test_a_closed_notice_is_not_reopened_by_the_wait(
    api_db_path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        auto_upgrade, "close_system_thread", AsyncMock(return_value=MagicMock(close=True))
    )
    surface = Surface(11)
    await _apply(_cog(SettingsRepository(api_db_path), surface), surface, RESERVED)
    assert surface.outcomes == [OUTCOME_DONE]
    assert await resumption.own_resumes(wait_repo=None, task_repo=None) == {}
