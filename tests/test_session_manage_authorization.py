"""Operator commands of SessionManageCog obey ``allowed_user_ids`` (#1866)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from claude_discord.cogs.session_manage import SessionManageCog

OWNER = 1
STRANGER = 2

#: Privileged in the shared command registry (``/tools``, ``/worktrees``), so here too.
OPERATOR_COMMANDS = [
    "tools_show",
    "tools_set",
    "tools_reset",
    "worktree_list",
    "worktree_cleanup",
]


def _interaction(user_id: int) -> MagicMock:
    interaction = MagicMock(spec=discord.Interaction)
    interaction.user = MagicMock(id=user_id)
    interaction.response = MagicMock(send_message=AsyncMock(), defer=AsyncMock())
    interaction.followup = MagicMock(send=AsyncMock())
    return interaction


def _cog(allowed_user_ids: set[int] | None) -> SessionManageCog:
    settings_repo = MagicMock(
        get=AsyncMock(return_value="Bash"), set=AsyncMock(), delete=AsyncMock(return_value=True)
    )
    bot = MagicMock()
    bot.session_registry.list_active.return_value = []
    bot.worktree_manager.find_session_worktrees.return_value = []
    bot.worktree_manager.cleanup_orphaned.return_value = []
    return SessionManageCog(
        bot=bot,
        repo=MagicMock(),
        settings_repo=settings_repo,
        runner=MagicMock(allowed_tools=None),
        allowed_user_ids=allowed_user_ids,
    )


async def _call(cog: SessionManageCog, command: str, interaction: MagicMock) -> None:
    await getattr(cog, command).callback(cog, interaction)


def _was_refused(interaction: MagicMock) -> bool:
    call = interaction.response.send_message.call_args
    return call is not None and "permission" in str(call.args)


@pytest.mark.parametrize("command", OPERATOR_COMMANDS)
@pytest.mark.parametrize("allowed", [{OWNER}, set()])
async def test_a_user_outside_the_allowlist_is_refused(command: str, allowed: set[int]) -> None:
    cog = _cog(allowed)
    interaction = _interaction(STRANGER)

    await _call(cog, command, interaction)

    assert _was_refused(interaction)
    interaction.response.send_message.assert_awaited_once()
    assert interaction.response.send_message.call_args.kwargs == {"ephemeral": True}
    # Refused before anything is read, changed or removed.
    assert cog.settings_repo is not None
    cog.settings_repo.get.assert_not_awaited()
    cog.settings_repo.delete.assert_not_awaited()
    cog.bot.worktree_manager.find_session_worktrees.assert_not_called()
    cog.bot.worktree_manager.cleanup_orphaned.assert_not_called()


@pytest.mark.parametrize("command", OPERATOR_COMMANDS)
@pytest.mark.parametrize("allowed", [{OWNER}, None])
async def test_the_owner_and_an_open_deployment_still_work(
    command: str, allowed: set[int] | None
) -> None:
    interaction = _interaction(OWNER)

    await _call(_cog(allowed), command, interaction)

    assert not _was_refused(interaction)
    assert interaction.response.send_message.await_count + interaction.followup.send.await_count
