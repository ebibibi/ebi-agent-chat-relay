"""Hand Workspace notes left behind by a turn back to the agent that wrote them.

The person in the conversation cannot act on Git state, so nothing about it is posted there.
When a turn ends normally with new uncommitted or undelivered notes, the same agent gets one
automatic continuation. Leftovers from before the turn, and notes already waiting in a delivery
queue, start nothing. Completion and worktree cleanup keep their own checks (``vault_guard``).

What was already outstanding is kept in memory per conversation. A turn that was stopped or
failed does not update it, so the next normal turn covers those notes as well.
"""

from __future__ import annotations

import asyncio
import logging

from .vault_guard import VaultState, inspect_vault

logger = logging.getLogger(__name__)

HEADER = "[WORKSPACE NOTES — automatic continuation]"

Items = frozenset[tuple[str, str, str, str]]

_known: dict[int, Items] = {}


async def note_turn_start(thread_id: int) -> None:
    """Remember what was outstanding before this process first ran the conversation."""
    if thread_id not in _known:
        state = await asyncio.to_thread(inspect_vault, thread_id)
        _known[thread_id] = state.outstanding if state else frozenset()


async def left_behind(thread_id: int) -> VaultState | None:
    """Log the state at turn end and return it. Never posts to the conversation."""
    state = await asyncio.to_thread(inspect_vault, thread_id)
    if state is not None:
        log = logger.info if state.reason == "vault_queued" else logger.warning
        log("Vault check for thread %s: %s", thread_id, state.reason)
    return state


def take_new(thread_id: int, state: VaultState | None) -> Items:
    """Items that appeared since the last normal turn end; each is returned only once."""
    if state is not None and state.reason == "vault_unverified":
        return frozenset()  # Unknown is not "clean": keep what we knew.
    current = state.outstanding if state else frozenset()
    new = current - _known.get(thread_id, frozenset())
    _known[thread_id] = current
    return new


def build_prompt(items: Items) -> str:
    lines = [
        HEADER,
        "Your last turn left Workspace notes outside the notes checkout the person reads:",
    ]
    for kind, branch, path, detail in sorted(items):
        where = f" in {path}" if path else ""
        what = "uncommitted changes" if kind == "dirty" else f"commit {detail} not delivered"
        lines.append(f"- {branch}{where}: {what}")
    lines += [
        "",
        "Finish saving them now. Read the Workspace save instructions first. Commit complete",
        "notes on their session branch, deliver them the way this Workspace is configured, and",
        "verify the text in the notes checkout. A queued delivery with an active consumer is",
        "enough for this turn. Rebuild a change that was returned for review on the current notes.",
        "Touch only the branches above. Never force, reset, delete or overwrite other edits, and",
        "never enable a delivery service yourself. If the work is unfinished on purpose, or no",
        "delivery is configured, leave it in place.",
        "",
        "The person already has your answer and did not write this message. Do not repeat the",
        "answer or mention branches, commits or this check. Reply with one short sentence in",
        "their language about the notes. If something needs their decision, explain it plainly.",
    ]
    return "\n".join(lines)
