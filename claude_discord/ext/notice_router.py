"""Deliver a notice by its ``kind`` (see :mod:`claude_discord.notice_kinds`).

Only notices that would otherwise land in the standing Notifications conversation are
routed: that is the feed that mixed everything. A notice addressed to a reachable
conversation, or sent on a deployment with a Discord channel, is delivered as before.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time as _time
from datetime import datetime
from typing import TYPE_CHECKING, Any, Protocol

from aiohttp import web

from ..incident_ledger import incident_ledger
from ..notice_kinds import (
    ACTION,
    FYI,
    INCIDENT,
    NOTICE_ORIGIN,
    DigestEntry,
    Notice,
    NoticeConfig,
    action_spec,
    digest_due,
    digest_text,
    incident_followup,
    incident_prompt,
    incident_thread_name,
    labels,
)
from ..thread_marker import OUTCOME_CANDIDATE, OUTCOME_DONE, thread_outcome

if TYPE_CHECKING:
    from claude_code_core.frontend import ConversationSurface

    from ..database.decision_repo import DecisionRequestRepository
    from ..database.notice_repo import NoticeRepository

logger = logging.getLogger(__name__)

#: How often the digest loop looks at the clock.
DIGEST_POLL_SECONDS = 60

_FINISHED = frozenset({OUTCOME_CANDIDATE, OUTCOME_DONE})


class NoticeHost(Protocol):
    """What the router needs from the API server; :class:`ApiServer` provides it."""

    bot: Any
    decision_repo: DecisionRequestRepository | None
    notice_repo: NoticeRepository | None

    async def notifications_surface(self) -> ConversationSurface | None: ...
    async def spawn_from_data(self, data: dict[str, Any]) -> web.Response: ...
    async def relay_notice(self, thread_id: int, *, from_thread: int, prompt: str) -> int: ...
    async def thread_finished(self, thread_id: int) -> bool: ...


class NoticeRouter:
    """Routes one ``kind`` notice, and posts the daily ``fyi`` digest."""

    def __init__(self, host: NoticeHost, config: NoticeConfig | None = None) -> None:
        self.host = host
        self.config = config or NoticeConfig.from_env()
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

    async def route(self, notice: Notice) -> web.Response:
        surface = await self.host.notifications_surface()
        if surface is None:
            return web.json_response({"error": "Conversation not found"}, status=404)
        if notice.kind == ACTION:
            return await self._action(notice, surface)
        if notice.kind == INCIDENT:
            # One at a time: two notices with the same key must not both open a thread.
            async with self._lock:
                return await self._incident(notice, surface)
        return await self._fyi(notice, surface)

    # -- action ----------------------------------------------------------------------

    async def _action(self, notice: Notice, surface: ConversationSurface) -> web.Response:
        repo = self.host.decision_repo
        thread_key = int(surface.thread_key)
        if repo is None:
            return await self._post(surface, notice, kind=ACTION, reason="no decision store")
        spec = action_spec(notice, self.config.lang)
        stored = await repo.put(thread_key, spec, origin=NOTICE_ORIGIN, source_thread_id=thread_key)
        logger.info("notify: action %r is card %d", notice.key, stored.id)
        return web.json_response(
            {
                "status": "carded",
                "kind": ACTION,
                "frontend": surface.frontend,
                "thread_id": str(thread_key),
                "request_id": stored.id,
                "key": spec.key,
            }
        )

    # -- incident --------------------------------------------------------------------

    async def _incident(self, notice: Notice, surface: ConversationSurface) -> web.Response:
        repo = self.host.notice_repo
        if repo is None:
            return await self._post(surface, notice, kind=INCIDENT, reason="no notice store")
        now = _time.time()
        ledger = incident_ledger(self.host.bot)
        ledger.note_incident(notice.message)
        record = await repo.incident(notice.key)
        cooling = record is not None and now - record.last_sent_at < self.config.cooldown_seconds
        if record is not None and not await self.host.thread_finished(record.thread_id):
            if cooling:
                await repo.incident_held(notice.key)
                return self._incident_response("held", record.thread_id)
            status = await self.host.relay_notice(
                record.thread_id,
                from_thread=int(surface.thread_key),
                prompt=incident_followup(notice, record.held),
            )
            if status < 300:
                await repo.incident_sent(notice.key, now)
                return self._incident_response("forwarded", record.thread_id)
            logger.warning(
                "notify: incident %r not added to thread %d (HTTP %d); opening a new one",
                notice.key,
                record.thread_id,
                status,
            )
        elif record is not None and cooling:
            # The thread finished moments ago and the failure is back: do not respawn
            # in a loop. The next notice after the cooldown opens a new investigation.
            await repo.incident_held(notice.key)
            return self._incident_response("held", record.thread_id)
        alert_thread = ledger.alert_thread(notice.message)
        if alert_thread is not None and not await self.host.thread_finished(alert_thread):
            # The same failure, raised as an alert, is already investigated there.
            await repo.open_incident(notice.key, alert_thread, now)
            return self._incident_response("merged", alert_thread)
        if await self._open_incidents() >= self.config.max_open_incidents:
            return await self._post(surface, notice, kind=INCIDENT, deferred=True)
        return await self._open_incident(notice, surface, record.held if record else 0, now)

    async def _open_incident(
        self, notice: Notice, surface: ConversationSurface, held: int, now: float
    ) -> web.Response:
        repo = self.host.notice_repo
        assert repo is not None
        prompt = incident_prompt(notice)
        if held:
            prompt += "\n\n" + labels("en")["held"].format(n=held)
        response = await self.host.spawn_from_data(
            {
                "prompt": prompt,
                "thread_name": incident_thread_name(notice, self.config.lang),
                "parent_thread_id": int(surface.thread_key),
                # The Notifications conversation is a feed: a report there would start
                # a turn nobody asked for. The person sees the thread's own markers.
                "notify_parent": False,
            }
        )
        if response.status != 201:
            logger.warning(
                "notify: incident %r spawn refused (HTTP %d)", notice.key, response.status
            )
            return await self._post(surface, notice, kind=INCIDENT, deferred=True)
        body = json.loads(response.text or "{}")
        thread_id = int(body["thread_id"])
        await repo.open_incident(notice.key, thread_id, now)
        logger.info("notify: incident %r opened thread %d", notice.key, thread_id)
        return self._incident_response("spawned", thread_id, status=201)

    async def _open_incidents(self) -> int:
        repo = self.host.notice_repo
        if repo is None:
            return 0
        count = 0
        for thread_id in await repo.incident_threads():
            if not await self.host.thread_finished(thread_id):
                count += 1
        return count

    @staticmethod
    def _incident_response(state: str, thread_id: int, *, status: int = 200) -> web.Response:
        return web.json_response(
            {"status": state, "kind": INCIDENT, "thread_id": str(thread_id)}, status=status
        )

    # -- fyi -------------------------------------------------------------------------

    async def _fyi(self, notice: Notice, surface: ConversationSurface) -> web.Response:
        repo = self.host.notice_repo
        if repo is None:
            return await self._post(surface, notice, kind=FYI, reason="no notice store")
        await repo.add_fyi(key=notice.key, title=notice.title, message=notice.message)
        return web.json_response({"status": "queued", "kind": FYI})

    async def post_digest(self, now_local: datetime | None = None) -> bool:
        """Post today's digest if it is due. Returns whether a message was posted."""
        repo = self.host.notice_repo
        if repo is None:
            return False
        now_local = now_local or datetime.now().astimezone()
        if not digest_due(now_local, self.config.digest_at, await repo.last_digest_day()):
            return False
        pending = await repo.pending_fyi()
        posted = False
        if pending:
            surface = await self.host.notifications_surface()
            if surface is None:
                return False  # tried again on the next tick
            entries = [DigestEntry(p.title, p.message, p.created_at) for p in pending]
            await surface.send_text(digest_text(entries, self.config.lang))
            await repo.mark_digested([p.id for p in pending])
            posted = True
        # A day with nothing to tell posts nothing, and is still done.
        await repo.set_last_digest_day(now_local.date().isoformat())
        return posted

    def start(self) -> None:
        # Started even before the store is wired: each tick reads it afresh.
        if self._task is None:
            self._task = asyncio.create_task(self._digest_loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _digest_loop(self) -> None:
        while True:
            try:
                await self.post_digest()
            except Exception:
                logger.exception("notify: the daily digest failed; trying again later")
            await asyncio.sleep(DIGEST_POLL_SECONDS)

    # -- fallback --------------------------------------------------------------------

    async def _post(
        self,
        surface: ConversationSurface,
        notice: Notice,
        *,
        kind: str,
        reason: str = "",
        deferred: bool = False,
    ) -> web.Response:
        """Post the notice as plain text, as a notice without ``kind`` would be."""
        text = f"**{notice.title}**\n\n{notice.message}" if notice.title else notice.message
        if deferred:
            text += "\n\n" + labels(self.config.lang)["deferred"]
        await surface.send_text(text)
        if reason:
            logger.warning("notify: %s notice posted as text (%s)", kind, reason)
        body: dict[str, Any] = {
            "status": "sent",
            "kind": kind,
            "frontend": surface.frontend,
            "thread_id": str(surface.thread_key),
            "rerouted": True,
        }
        if deferred:
            body["deferred"] = True
        return web.json_response(body)


def thread_is_finished(title: str | None, human_done: bool) -> bool:
    """Finished: the title carries 🏁/✅, a person marked it done, or it is gone."""
    if title is None or thread_outcome(title) in _FINISHED:
        return True
    return human_done
