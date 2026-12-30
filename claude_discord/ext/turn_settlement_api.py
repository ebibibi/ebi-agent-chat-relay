"""Who has the next move in a conversation, measured at the end of its turn (#2789).

:mod:`claude_discord.turn_settlement` holds the rule and the wording. This side reads
the facts (markers, waits, schedules, restarts, children, what a person parked) and
sends the relay's own card when the agent did not say what comes next.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from .. import live_runs, question_nudge, resumption
from ..conversation_reach import locate_conversation
from ..thread_marker import (
    OUTCOME_ACTION,
    OUTCOME_CANDIDATE,
    OUTCOME_DONE,
    OUTCOME_ERROR,
    OUTCOME_REVIEW,
    OUTCOME_WAITING,
    thread_outcome,
)
from ..timestamps import parse_timestamp
from ..turn_settlement import REASON_UNDECIDED, enabled, next_step_card

__all__ = ["ThreadSettler"]

logger = logging.getLogger(__name__)

#: A child in one of these moves again once the person answers, and then reports.
_ON_THE_PERSON = frozenset({OUTCOME_WAITING, OUTCOME_REVIEW, OUTCOME_ACTION, OUTCOME_ERROR})
_FINISHED = frozenset({OUTCOME_CANDIDATE, OUTCOME_DONE})


class ThreadSettler:
    """:class:`~claude_discord.turn_settlement.TurnSettler` over the API server's stores.

    Every attribute is read at call time: the server's repositories are attached after
    construction.
    """

    def __init__(self, api: Any) -> None:
        self._api = api

    async def settled(self, thread_id: int, *, since: float | None) -> bool:
        """Whether *thread_id* needs no next step from its agent.

        A turn that ended well also ends an earlier failure, so an error marker from
        before it is taken off here rather than counted.
        """
        if since is not None and question_nudge.marked_since(thread_id, since):
            return True
        outcome = await self.outcome(thread_id)
        if outcome == OUTCOME_ERROR:
            await self._api._apply_thread_outcome(thread_id, None)
        elif outcome is not None:
            return True
        return await self._parked(thread_id) or await self._resumes(thread_id)

    async def settle_with_card(self, thread_id: int, reason: str = REASON_UNDECIDED) -> bool:
        spec = next_step_card(reason, await self._api._card_fallback(thread_id))
        response = await self._api.mark_with_card(thread_id, OUTCOME_WAITING, spec)
        if response.status not in (200, 202):
            logger.warning(
                "thread %d has no next step and could not be marked (HTTP %d)",
                thread_id,
                response.status,
            )
            return False
        logger.info("thread %d had no next step (%s): sent the person a card", thread_id, reason)
        return True

    async def show_outcome(self, thread_id: int, outcome: str) -> bool:
        response = await self._api._apply_thread_outcome(thread_id, outcome)
        return response.status in (200, 202)

    async def work_continues(self, thread_id: int) -> None:
        if enabled() and await self.outcome(thread_id) in _FINISHED:
            await self._api._apply_thread_outcome(thread_id, None)

    async def outcome(self, thread_id: int) -> str | None:
        """The outcome *thread_id* shows now, whichever frontend it lives on."""
        conversations = self._api.console_conversations
        if conversations is not None:
            conversation = await conversations.get(thread_id)
            if conversation is not None:
                return thread_outcome(conversation.name)
        located = await locate_conversation(self._api.bot, thread_id)
        shown = getattr(located.host, "current_outcome", None) if located is not None else None
        if shown is not None:
            return await shown(thread_id)
        return self._discord_outcome(thread_id)

    def _discord_outcome(self, thread_id: int) -> str | None:
        import discord

        from ..thread_status import current_outcome

        # Cached while its turn runs, so no request is needed (and none is made).
        thread = self._api.bot.get_channel(thread_id)
        return current_outcome(thread) if isinstance(thread, discord.Thread) else None

    async def _parked(self, thread_id: int) -> bool:
        """A feed, a goal session, or something a person set aside or keeps at hand."""
        if await self._api._is_goal_session(thread_id):
            return True
        console = self._api._console
        if console is None:
            return False
        from ..console.work_repo import thread_item_id

        if thread_id in await console._standing_keys():
            return True
        item = await console.work_repo.get(thread_item_id(thread_id))
        if item is None:
            return False
        snoozed_until = parse_timestamp(item.snoozed_until)
        snoozed = snoozed_until is not None and snoozed_until > datetime.now(UTC)
        return snoozed or bool(item.pinned_at or item.paused_at)

    async def _resumes(self, thread_id: int) -> bool:
        if live_runs.has_queued(thread_id):
            return True
        own = await resumption.own_resumes(
            wait_repo=self._api.wait_repo, task_repo=self._api.task_repo
        )
        if thread_id in own:
            return True
        links = await resumption.reporting_links(self._api.lineage_repo)
        children: dict[int, list[int]] = {}
        for child, parent in links.items():
            children.setdefault(parent, []).append(child)
        running = self._api._running_thread_ids()

        async def moves(child: int, seen: frozenset[int]) -> bool:
            if child in running or child in own or live_runs.has_queued(child):
                return True
            outcome = await self.outcome(child)
            if outcome in _ON_THE_PERSON:
                return True
            if outcome in _FINISHED or child in seen:
                return False
            return await any_moves(child, seen | {child})

        async def any_moves(parent: int, seen: frozenset[int]) -> bool:
            for child in children.get(parent, ()):
                if await moves(child, seen):
                    return True
            return False

        return await any_moves(thread_id, frozenset({thread_id}))
