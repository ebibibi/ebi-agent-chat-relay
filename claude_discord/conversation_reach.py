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
    "ResumeSession",
    "SessionOpener",
    "TurnHost",
    "frontend_router",
    "has_session_host",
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
class ResumeSession:
    """An existing agent session a new conversation continues (#1870).

    ``/fork`` sets *fork* so the first turn branches the session
    (``--fork-session``) and the original conversation is left as it was;
    ``/resume`` and ``/sync-sessions`` continue the session itself.
    """

    session_id: str
    #: The frontend or source the session is recorded under (``console``, ``cli`` ...).
    origin: str
    fork: bool = False
    working_dir: str | None = None
    #: The CLI that minted *session_id*; None when it is not known.
    backend: str | None = None
    summary: str | None = None


@runtime_checkable
class SessionOpener(Protocol):
    """A session host that opens a conversation resuming an existing session (#1870).

    The Console and Teams hosts implement it; Discord keeps
    ``ClaudeChatCog.spawn_session``, which does the same in a new thread.
    """

    async def open_session(
        self,
        *,
        near: int | None,
        title: str,
        prompt: str,
        resume: ResumeSession,
        ai: Any = None,
        auto_start: bool = True,
    ) -> tuple[int, str]:
        """Open a conversation that resumes *resume* and return its key and name.

        *near* is the conversation the request came from: a frontend whose new
        conversations need a place (a Teams channel) opens it beside that one.
        With *auto_start* the first turn runs *prompt*; without it *prompt* is
        only shown and the session continues when someone replies.
        *ai* (a :class:`~claude_discord.turn_ai.TurnAI`) is stored as the new
        conversation's own settings before its first turn.
        Raises LookupError when the conversation cannot be opened here.
        """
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


def has_session_host(bot: object) -> bool:
    """Whether any ledger-keeping frontend can run turns yet.

    Tells "nobody has this conversation" apart from "nobody could be asked":
    during startup :func:`locate_conversation` returns None for both.
    """
    router = frontend_router(bot)
    if router is not None and router.has_hosts:
        return True
    from .console.host import ConsoleSessionHost

    return isinstance(getattr(bot, "console_sessions", None), ConsoleSessionHost)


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
