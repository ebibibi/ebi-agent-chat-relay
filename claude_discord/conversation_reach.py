"""Reach an existing conversation on whichever frontend owns it (ADR-0040, #1846).

The wait watcher, ``/api/notify``, the relay and the thread markers used to ask
"is this a Console conversation?" and otherwise treat the key as a Discord
thread. A Teams conversation is neither, so it was looked up on Discord, found
missing, and the resume, the notice or the mark was dropped.

Here the question is asked once, of the :class:`FrontendRouter`: every
frontend that keeps its own ledger of conversations (the Console, Teams) has a
:class:`TurnHost` attached, and the host whose frontend resolves the key is the
one that runs the turn, shows the mark or opens a child. Discord stays the
fallback for a key nobody claims, because a Discord thread is the one kind of
conversation that can only be found by asking Discord itself.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from claude_code_core.frontend import ConversationSurface

logger = logging.getLogger(__name__)

__all__ = [
    "DELIVERY_INTERRUPTED",
    "DELIVERY_QUEUED",
    "Located",
    "MarkResult",
    "TurnHost",
    "frontend_router",
    "locate_conversation",
]

#: What :meth:`TurnHost.inject` reports, matching the relay API's wording.
DELIVERY_QUEUED = "queued"
DELIVERY_INTERRUPTED = "interrupted"


@dataclass(frozen=True)
class MarkResult:
    """The conversation's label after a mark, and whether the mark changed it."""

    name: str
    changed: bool


@runtime_checkable
class TurnHost(Protocol):
    """What a frontend's session host does for a turn that did not come from a person."""

    async def inject(self, thread_key: int, prompt: str, *, author: str, interrupt: bool) -> str:
        """Run *prompt* as a turn in the conversation (a wait result, a relayed message).

        Returns :data:`DELIVERY_QUEUED` or :data:`DELIVERY_INTERRUPTED`.
        Raises LookupError when the conversation is not this host's.
        """
        ...

    async def set_outcome(self, thread_key: int, outcome: str | None) -> MarkResult:
        """Show *outcome* (❓ 👀 📋 🏁 ✅; ``None`` clears it) where people see it."""
        ...


@dataclass(frozen=True)
class Located:
    """A conversation, the frontend it lives on and the host that runs its turns."""

    frontend: str
    #: None only for a Console found through ``bot.console_sessions`` alone.
    surface: ConversationSurface | None
    host: TurnHost | None


def frontend_router(bot: object) -> Any:
    """The process's router (``bot.frontend_router``), or None when it has none."""
    from .teams_integration import FrontendRouter

    router = getattr(bot, "frontend_router", None)
    return router if isinstance(router, FrontendRouter) else None


async def locate_conversation(bot: object, thread_key: object) -> Located | None:
    """Find the non-Discord conversation *thread_key* names, or None.

    None means "not a conversation any ledger-keeping frontend owns": the
    caller then treats the key as a Discord thread, exactly as before.

    A deployment whose router has no host for the Console yet (an embedding
    that wires ``bot.console_sessions`` by hand) is still found through
    ``console_sessions``, so moving the Console onto the router cannot lose it.
    """
    try:
        key = int(thread_key)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return None
    router = frontend_router(bot)
    if router is not None:
        found = await router.locate(key)
        if found is not None:
            return found
    from .console.host import ConsoleSessionHost

    console = getattr(bot, "console_sessions", None)
    if not isinstance(console, ConsoleSessionHost) or not await console.owns(key):
        return None
    return Located(frontend="console", surface=None, host=console)
