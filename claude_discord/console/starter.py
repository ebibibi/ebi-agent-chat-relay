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

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from ..anonymize_policy import REFUSAL_TITLE
from .messages import is_machine_author

if TYPE_CHECKING:
    from .conversations import ConsoleMessage

STARTED_BY_HUMAN = "human"
STARTED_BY_AUTO = "auto"

#: How many opening messages are read per thread: enough to step over the preamble.
OPENING_MESSAGES = 4

#: How many messages are read to find what was posted before the agent first ran.
UNSTARTED_MESSAGES = 200

#: What the Console posts when a turn could not run at all.
TURN_FAILED_TEXT = "⚠️ The turn could not run. See the bot log."

#: The author a spawned conversation's first prompt is stored under (``console/host.py``).
SPAWN_AUTHOR = "agent session"

#: The author the Workspace instructions sent with a person's message are stored under.
BRIEF_AUTHOR = "Ebi Workspace"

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


def _never_ran(message: ConsoleMessage) -> bool:
    """Whether the relay posted this because a turn could not start."""
    refused = message.is_bot and message.content.startswith(f"**{REFUSAL_TITLE}**\n")
    return refused or message.content == TURN_FAILED_TEXT


def posts_before_first_turn(messages: Sequence[ConsoleMessage]) -> str | None:
    """What was posted before anybody replied, or None when an agent already ran here.

    *messages* is the start of the transcript. A session record alone cannot tell: ``/clear``
    deletes it, and a cleared conversation must start fresh. So an agent's answer, before or
    after the first reply, means the agent has run. A turn that failed to start or was refused
    is no answer: the next reply still needs the posts. Who answered is not compared with a name: a
    conversation carried over from Discord has the bot's name there.
    """
    posts: list[str] = []
    replied = False
    for message in messages:
        if _never_ran(message) or (message.is_bot and message.author == BRIEF_AUTHOR):
            continue
        if not message.is_bot and message.author != SPAWN_AUTHOR:
            replied = True
        elif message.is_bot and (replied or message.model):
            return None
        elif not replied:
            posts.append(message.content)
    return "\n\n".join(posts) or None
