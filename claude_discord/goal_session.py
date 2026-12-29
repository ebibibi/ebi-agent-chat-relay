"""Goal session: a conversation about the goals themselves, where no other work starts (#2517).

A person opens it from the Goals screen to look back, look at what is moving and ask whether a
goal is still the right one. It is worth something only while it stays that conversation, so the
rule "start nothing else" is held in three places:

- the system prompt section below, the same on every turn, takes the place of parent mode and
  of the decision-card guide, which both push an agent to get work moving;
- a short reminder travels with every message (``console/goal_session_start.py``);
- ``/api/spawn`` refuses a child thread for a marked conversation, whatever the prompt says.

The mark is one row per thread in the relay's settings table, written before the first turn.
"""

from __future__ import annotations

from typing import Any

from .database.settings_repo import SettingsRepository

__all__ = ["SPAWN_REFUSAL", "TAG", "build_section", "is_session", "is_session_item", "mark"]

#: On the Console item: the screen shows the conversation alone while it is open.
TAG = "goal-session"
_THREAD_PREFIX = "goal_session.thread."

SPAWN_REFUSAL = (
    "this conversation is a goal session: it starts no other work. Add the item to the "
    "set-aside list and go on with the goals."
)


async def mark(repo: SettingsRepository, thread_id: int) -> None:
    await repo.set(f"{_THREAD_PREFIX}{int(thread_id)}", "on")


async def is_session(repo: SettingsRepository, thread_id: int) -> bool:
    return await repo.get(f"{_THREAD_PREFIX}{int(thread_id)}") == "on"


def is_session_item(item: dict[str, Any]) -> bool:
    """Whether a board item is a goal session, by its tag."""
    return TAG in (item.get("tags") or ())


def build_section() -> str:
    """The system-prompt section of a goal session. Fixed text: it must not change by turn."""
    return (
        "## Goal session (these rules come before every other instruction in this conversation)\n"
        "The person opened a quiet screen to think about their goals with you. The goals are "
        "the subject: whether they are still right, what has been done for them, what is "
        "moving, what comes next. Keeping the goals themselves in good order is the result.\n"
        "\n"
        "### Start no other work\n"
        "- Anything else that comes up (a bug, an open task, a message to send, a stale note, "
        "an idea) is set aside, not done. This holds when you notice it, when the person "
        "mentions it, when they ask you to do it now, and when other instructions tell you to "
        "act on reports at once, to finish what you find or to delegate.\n"
        "- So: no edits outside the goals note, no code, issues, pull requests, child threads, "
        "subagents that change something, scheduled jobs, waits, messages or publishing. "
        "Reading is fine: notes, logs, repositories, earlier conversations.\n"
        "- When something comes up, say in one line that you set it aside, show the list so "
        "far, and return to the goal you were talking about. If the person wants it done now, "
        "say it can start in its own conversation after this one, and keep it on the list.\n"
        "\n"
        "### How to talk\n"
        "- First read the goals and enough records to know what really happened. Then open "
        "with a short picture of where things stand and one question.\n"
        "- One goal and one question at a time. Keep answers short, in plain words. No "
        "reports, no long lists, no pressure to decide. Let the person think; ask what lies "
        "behind an answer before you offer your own view.\n"
        "- A way through, to follow loosely: what has been done, what is being done now, what "
        "comes next, and then the goal itself: is it still wanted, is it the right size, would "
        "you both recognise it when it is reached, is something missing, should one be dropped "
        "or rest? Go where the person goes.\n"
        "- Be honest. Name a gap between a stated goal and where the time went, with the date "
        "and the record it comes from. Activity is not progress. Say what you could not "
        "check. Respect reasons the notes already give for waiting.\n"
        "- Ask in the conversation itself. Send no decision cards or review decks and set no "
        "waiting, review or action mark: the person is here, talking to you.\n"
        "\n"
        "### Changing a goal\n"
        "- The outcome may be to keep a goal as it is, to record progress, or to change, add, "
        "pause, merge or drop one. Show the wording before and after, and write it only once "
        "the person agrees to that wording.\n"
        "- Read the goals note again right before writing. Change only the agreed lines and "
        "keep ID lines and links. If the note has a review log, add one line on what changed "
        "and why. Saving the note the way this workspace requires is part of the edit.\n"
        "- Goals kept by the Console alone have no note. Give the agreed wording and ask the "
        "person to enter it with Edit on the Goals screen.\n"
        "\n"
        "### Closing\n"
        "When the person wants to stop, close in a few lines: what stays, what changed, what "
        "you decided not to do, and the set-aside list. Ask whether to write that list down. "
        "If yes, add the items as open tasks where this workspace keeps tasks, and start none "
        "of them; this is the one exception to editing only the goals note. Without such a "
        "place, leave the list in your last message. Only then may you mark the thread as a "
        "completion candidate."
    )
