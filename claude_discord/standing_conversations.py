"""Long-lived conversations for messages that have no conversation of their own (#1868).

On Discord, a notification without a target goes to the bot's channel and the
AI Lounge is echoed into a lounge channel. A deployment without Discord
(``CCDB_FRONTENDS=console,teams``) has neither, and both used to vanish: the
notice answered 400/404 and the echo was skipped.

So the primary frontend keeps one conversation per purpose — opened on first
use and reused afterwards — and those messages land there. Only a frontend
that can reopen a conversation by its own id has them (the Console); a
deployment with Discord keeps its channels exactly as before.
"""

from __future__ import annotations

import logging

from claude_code_core.frontend import ConversationSurface

logger = logging.getLogger(__name__)

__all__ = [
    "LOUNGE",
    "NOTIFICATIONS",
    "PURPOSES",
    "lounge_line",
    "mirror_lounge",
    "standing_external_id",
    "standing_surface",
]

#: The conversation notifications without a reachable target go to.
NOTIFICATIONS = "notifications"
#: The human-facing echo of the AI Lounge.
LOUNGE = "lounge"

#: Every standing purpose. The Console keeps these off its work lists (#1896)
#: and does not list the lounge at all: people do not read it (#1930).
PURPOSES = (LOUNGE, NOTIFICATIONS)

_TITLES = {
    NOTIFICATIONS: "\U0001f514 Notifications",  # 🔔
    LOUNGE: "\U0001f4ac AI Lounge",  # 💬
}


def standing_external_id(purpose: str) -> str:
    """The frontend's own id for the standing conversation of *purpose*."""
    return f"standing:{purpose}"


async def standing_surface(host: object, purpose: str) -> ConversationSurface | None:
    """The standing conversation for *purpose*, or None where there is none."""
    from .teams_integration import FrontendRouter

    router = getattr(host, "frontend_router", None)
    if not isinstance(router, FrontendRouter):
        return None
    try:
        return await router.standing_surface(standing_external_id(purpose), _TITLES[purpose])
    except Exception:
        logger.warning("Could not open the %s conversation", purpose, exc_info=True)
        return None


async def mirror_lounge(host: object, text: str) -> bool:
    """Echo a lounge line into the standing lounge conversation. Never raises."""
    surface = await standing_surface(host, LOUNGE)
    if surface is None:
        return False
    try:
        await surface.send_text(text)
    except Exception:
        logger.warning("Could not echo a lounge line", exc_info=True)
        return False
    return True


def lounge_line(label: str, message: str, posted_at: str) -> str:
    """The lounge echo's one-line format, shared by every mirror."""
    timestamp = posted_at[11:16] if len(posted_at) >= 16 else posted_at
    return f"**[{label}]** {message} *({timestamp})*"
