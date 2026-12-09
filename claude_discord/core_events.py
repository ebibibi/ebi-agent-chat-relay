"""Core events: work that starts from something happening, not from a chat message.

ADR-0040 ("triggers are core events"): a merge upstream, a request to apply an
upgrade, a named external trigger such as docs-sync, an alert or a failed job is
received by the core and handled there. Where the event came from — a Discord
webhook message, ``POST /api/events`` on the control plane, or the core's own
check of the upstream branch — is only its ``source``. A deployment without
Discord therefore loses none of the automation that used to start from a Discord
message.

A handler subscribes to one *kind* and receives every :class:`CoreEvent` of that
kind. ``publish`` starts each handler as its own task and answers at once with
how many handlers took the event, so a sender can tell "nobody listens" (an
error it must hear about) from "accepted".

When a handler needs to show its work to a person, :func:`open_event_surface`
opens a conversation on the deployment's primary frontend (Discord, the Ebi AI
Console, ...) through the ``FrontendRouter`` — never through a Discord channel.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from claude_code_core.frontend import ConversationSurface

logger = logging.getLogger(__name__)

__all__ = [
    "KIND_ALERT",
    "KIND_CONVERSATION_STARTED",
    "KIND_JOB_FAILED",
    "KIND_TRIGGER",
    "KIND_UPGRADE_REQUESTED",
    "KIND_UPSTREAM_ADVANCED",
    "CoreEvent",
    "CoreEventBus",
    "EventFilter",
    "EventHandler",
    "event_bus",
    "open_event_surface",
    "valid_kind",
]

#: Apply what the upstream branch has now (post-merge webhook, ``/upgrade``, the API).
KIND_UPGRADE_REQUESTED = "upgrade.requested"
#: The core's own check saw new commits on the upstream branch. ``data`` carries
#: ``old_sha``, ``new_sha`` and ``subjects`` (newest first).
KIND_UPSTREAM_ADVANCED = "upstream.advanced"
#: A named external trigger; ``name`` selects it (e.g. ``"🔄 docs-sync"``).
KIND_TRIGGER = "trigger"
#: Something to investigate; ``text`` is the alert as received.
KIND_ALERT = "alert"
#: A scheduled job failed; ``data`` carries what is known about it.
KIND_JOB_FAILED = "job.failed"
#: A conversation was opened on a frontend other than Discord (Discord has its
#: own thread-create event). ``name`` is its title; ``data`` has ``thread_key``
#: and ``frontend``.
KIND_CONVERSATION_STARTED = "conversation.started"

_KIND_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")
_MAX_KIND = 64


def valid_kind(kind: object) -> bool:
    """A dotted lower-case identifier such as ``upgrade.requested``."""
    return isinstance(kind, str) and len(kind) <= _MAX_KIND and bool(_KIND_PATTERN.match(kind))


@dataclass(frozen=True)
class CoreEvent:
    """Something happened that the core should act on.

    Attributes:
        kind: What happened (one of the ``KIND_*`` constants, or a consumer's own).
        name: Selects one handler's configuration within a kind (a trigger's prefix).
        text: Human-readable body (an alert's text, a failure's detail).
        data: Structured details. Never trusted as code: handlers read values,
            they do not execute them.
        source: Where it came from: ``"discord"``, ``"api"``, ``"upstream-check"``...
        origin: The platform object that raised it, when there is one (a Discord
            webhook message). Lets the Discord path keep answering in place.
    """

    kind: str
    name: str = ""
    text: str = ""
    data: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    source: str = "core"
    origin: Any = field(default=None, compare=False, repr=False)


EventHandler = Callable[[CoreEvent], Awaitable[None]]
#: Says whether a handler takes a given event (e.g. a trigger it has configured).
EventFilter = Callable[[CoreEvent], bool]


@dataclass(frozen=True)
class _Subscription:
    owner: str
    handler: EventHandler
    accepts: EventFilter | None

    def takes(self, event: CoreEvent) -> bool:
        if self.accepts is None:
            return True
        try:
            return self.accepts(event)
        except Exception:
            logger.exception("%s could not decide on core event %s", self.owner, event.kind)
            return False


class CoreEventBus:
    """Delivers each event to the handlers subscribed to its kind."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[_Subscription]] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    def subscribe(
        self,
        kind: str,
        handler: EventHandler,
        *,
        owner: str,
        accepts: EventFilter | None = None,
    ) -> Callable[[], None]:
        """Call *handler* for every event of *kind* that *accepts* (if given) takes.

        *owner* names the subscriber in logs and in ``GET /api/events``.
        Returns the unsubscribe function.
        """
        if not valid_kind(kind):
            raise ValueError(f"invalid event kind {kind!r}")
        entry = _Subscription(owner, handler, accepts)
        self._handlers.setdefault(kind, []).append(entry)

        def unsubscribe() -> None:
            handlers = self._handlers.get(kind, [])
            if entry in handlers:
                handlers.remove(entry)

        return unsubscribe

    def subscribers(self, kind: str) -> tuple[str, ...]:
        return tuple(sub.owner for sub in self._handlers.get(kind, ()))

    def kinds(self) -> dict[str, tuple[str, ...]]:
        """Every kind somebody handles, with who handles it."""
        return {
            kind: owners for kind in sorted(self._handlers) if (owners := self.subscribers(kind))
        }

    def publish(self, event: CoreEvent) -> int:
        """Start every handler that takes *event*; return how many there were.

        Handlers run as background tasks: an agent run can take minutes and the
        sender (an HTTP request, a poll loop) must not wait for it. A handler
        that raises is logged and does not affect the others.
        """
        handlers = [sub for sub in self._handlers.get(event.kind, ()) if sub.takes(event)]
        if not handlers:
            logger.warning(
                "Core event %s (%r from %s) has no handler", event.kind, event.name, event.source
            )
            return 0
        logger.info(
            "Core event %s (%r from %s) → %s",
            event.kind,
            event.name,
            event.source,
            ", ".join(sub.owner for sub in handlers),
        )
        for sub in handlers:
            task = asyncio.create_task(self._run(sub.owner, sub.handler, event))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        return len(handlers)

    async def drain(self) -> None:
        """Wait for every handler started so far (tests, orderly shutdown)."""
        while self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    @staticmethod
    async def _run(owner: str, handler: EventHandler, event: CoreEvent) -> None:
        try:
            await handler(event)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("%s failed while handling core event %s", owner, event.kind)


def event_bus(host: object) -> CoreEventBus:
    """The bus that belongs to *host* (the bot), created on first use."""
    bus = getattr(host, "core_events", None)
    if isinstance(bus, CoreEventBus):
        return bus
    bus = CoreEventBus()
    setattr(host, "core_events", bus)  # noqa: B010 - the host is a plain attribute bag here
    return bus


async def open_event_surface(host: object, title: str) -> ConversationSurface | None:
    """Open a conversation for an event's work.

    It opens under ``CCDB_EVENT_PARENT_ID`` when the deployment set one (the
    router sends a Teams channel id to Teams), otherwise on the primary frontend.

    The parent is the bot's main channel on Discord; the Console and other
    frontends accept any parent. Returns None (after logging) when there is no
    router or the primary frontend cannot open a conversation, so a handler can
    still do the work and leave the record in the log.
    """
    router = getattr(host, "frontend_router", None)
    if router is None:
        logger.warning("No frontend router; %r runs without a conversation", title)
        return None
    # CCDB_EVENT_PARENT_ID names where automation conversations open (a Teams
    # channel, say); without it, the bot's main channel as before (#1868).
    parent = getattr(host, "event_parent_id", None) or getattr(host, "channel_id", None) or 0
    try:
        return await router.create_surface(parent_id=str(parent), title=title[:100])
    except Exception:
        logger.warning("Could not open a conversation for %r", title, exc_info=True)
        return None
