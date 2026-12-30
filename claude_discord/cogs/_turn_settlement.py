"""The last step of a turn: leave the conversation with a next step (#2789).

The rule and its wording are in :mod:`claude_discord.turn_settlement`; what is known
about the conversation is in :mod:`claude_discord.ext.turn_settlement_api`. This module
connects them to a finished run. Nothing here may break the turn it follows, so every
failure is logged and treated as "nothing to do".
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

import discord

from claude_code_core.frontend import Notice, NoticeLevel

from .. import turn_settlement
from ..server_shutdown import is_stopping

if TYPE_CHECKING:
    from .event_processor import EventProcessor
    from .run_config import RunConfig

logger = logging.getLogger(__name__)

__all__ = [
    "broke_off",
    "follow_up_prompt",
    "show_elsewhere",
    "unsettled",
    "was_stopped",
    "work_continues",
]

#: When the service manager stops the relay, it stops the agents with it, and an agent's
#: end can be seen first. Long enough for the relay's own signal to arrive.
SHUTDOWN_GRACE_SECONDS = 0.5


def was_stopped(processor: EventProcessor, runner: object) -> bool:
    """Whether somebody stopped the run (Stop, ``/stop``, a message that interrupts)."""
    return processor.interrupted or getattr(runner, "interrupt_requested", False) is True


async def broke_off(processor: EventProcessor, runner: object) -> bool:
    """Whether the agent's process went away without a result and nobody asked it to."""
    if processor.completed or processor.final_error or was_stopped(processor, runner):
        return False
    await asyncio.sleep(SHUTDOWN_GRACE_SECONDS)
    return not is_stopping()


async def unsettled(config: RunConfig) -> bool:
    """Whether the turn left the conversation with nobody's move."""
    settler = turn_settlement.settler()
    if settler is None or is_stopping():
        return False
    if config.thread is not None and not isinstance(config.thread, discord.Thread):
        return False  # A channel has no title to mark and is not a piece of work.
    try:
        return not await settler.settled(config.surface.thread_key, since=config.turn_started_at)
    except Exception:
        logger.exception("The next step of %d could not be read", config.surface.thread_key)
        return False


async def follow_up_prompt(
    config: RunConfig, *, session_id: str | None, stopped: bool, waits_available: bool
) -> str | None:
    """Settle an ended turn: the prompt of the one follow-up, or None when it is over.

    Asking comes first and only once per turn. Where asking makes no sense (a person
    stopped the agent) or did not help, the person gets a card.
    """
    if not await unsettled(config):
        return None
    key = config.surface.thread_key
    asked = config.settlement_rerun or config.question_nudge_rerun
    can_ask = session_id is not None and getattr(config.runner, "api_port", None) is not None
    if not stopped and not asked and can_ask:
        logger.info("thread %d ended without a next step: asking its agent once", key)
        with contextlib.suppress(Exception):
            await config.surface.send_notice(
                Notice(
                    level=NoticeLevel.SUBTLE,
                    body="No next step was set — asking the agent once to choose one",
                )
            )
        return turn_settlement.build_next_step_prompt(waits_available=waits_available)

    settler = turn_settlement.settler()
    if settler is not None:
        reason = turn_settlement.REASON_STOPPED if stopped else turn_settlement.REASON_UNDECIDED
        try:
            await settler.settle_with_card(key, reason)
        except Exception:
            logger.exception("No card could be sent for thread %d", key)
    return None


async def show_elsewhere(thread_key: int, outcome: str) -> None:
    """Mark a conversation whose surface keeps no title of its own (Teams)."""
    settler = turn_settlement.settler()
    if settler is None:
        return
    try:
        await settler.show_outcome(thread_key, outcome)
    except Exception:
        logger.exception("Could not show outcome %r on %d", outcome, thread_key)


async def work_continues(thread_key: int) -> None:
    """Work was put off, not finished: an earlier 🏁 no longer holds."""
    settler = turn_settlement.settler()
    if settler is None:
        return
    try:
        await settler.work_continues(thread_key)
    except Exception:
        logger.exception("The marker of %d could not be updated", thread_key)
