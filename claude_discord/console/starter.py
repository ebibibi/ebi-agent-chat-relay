"""Who started a conversation: a person, or the relay on its own.

The board shows threads a person asked for and threads the relay opened by itself
(a scheduled job, a spawned child, an alert investigation, a completion follow-up)
in one list. They need different attention, so each item says which it is.

Nothing records this when a thread is created, and the creation paths are many, so
it is read back from the transcript: the first message that is not the relay's own
preamble decides. A person's message means a person started it; a message the bot
posted, or a prompt stored under a machine author ("agent session" for a spawn,
"wait", "restart", "thread <id>" for a relay from another session), means the relay
did. The answer never changes once a thread has a first message, so callers may
cache it.
"""

from __future__ import annotations

from collections.abc import Iterable

from .messages import is_machine_author

STARTED_BY_HUMAN = "human"
STARTED_BY_AUTO = "auto"

#: How many opening messages are read per thread: enough to step over the preamble.
OPENING_MESSAGES = 4

#: The author a spawned conversation's first prompt is stored under (``console/host.py``).
SPAWN_AUTHOR = "agent session"

# Bot posts that come before the prompt without being it: the context links the relay
# attaches to a new thread, a restart notice, Discord subtext status lines.
_PREAMBLE_PREFIXES = ("📎 **Context Links**", "🔄 Bot restarted", "-# ", "[EBI WORKSPACE CONTEXT]")


def started_by(opening: Iterable[tuple[str, bool, str]]) -> str | None:
    """``human``, ``auto`` or None (no message yet) from a thread's opening messages.

    *opening* is ``(author, is_bot, content)`` in the order they were written.
    """
    for author, is_bot, content in opening:
        text = (content or "").strip()
        if not text or text.startswith(_PREAMBLE_PREFIXES):
            continue
        if is_bot:
            return STARTED_BY_AUTO
        author = (author or "").strip()
        # The author decides, not the text: a person may well start with "[URGENT]".
        if author == SPAWN_AUTHOR or is_machine_author(author):
            return STARTED_BY_AUTO
        return STARTED_BY_HUMAN
    return None
