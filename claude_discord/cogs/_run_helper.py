"""Shared helper for running Claude Code CLI and streaming results to a Discord thread.

Both ClaudeChatCog and SkillCommandCog need to run Claude and post results.
This module is the thin orchestration layer that:
1. Builds ephemeral system context (lounge + concurrency notice) via --append-system-prompt
2. Delegates event processing to EventProcessor
3. Handles AskUserQuestion flow (recursive resume)

Primary API:
    run_claude_with_config(config: RunConfig) -> str | None

Legacy shim:
    run_claude_in_thread(thread, runner, repo, prompt, session_id, ...) -> str | None
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import replace
from typing import TYPE_CHECKING

import discord

from claude_code_core.frontend import Notice, NoticeLevel

from .. import anonymize_link, anonymize_policy, live_runs, turn_settlement, vault_followup
from ..discord_ui.ask_handler import collect_ask_answers
from ..discord_ui.slot_views import SlotWaitView, waiting_embed
from ..ext.parent_notify import forget_turn, note_turn_start, report_turn_end
from ..lounge import build_lounge_invite
from ..pr_completion_gate import GitHubPrCompletionGate, build_completion_prompt
from ..session_slots import (
    SessionSlotScheduler,
    SlotEntry,
    SlotPriority,
    configure_session_slots,
    get_session_slots,
)
from ..thread_marker import OUTCOME_ERROR, OUTCOME_WAITING
from ..thread_status import schedule_thread_outcome
from ..turn_context import (
    POST_COMPACT_GUARDRAIL,
    attach_turn_context,
    build_turn_context,
    is_slash_command,
)
from . import _turn_settlement

# Keep the historical imports available without maintaining two truncation policies.
from .event_processor import TOOL_RESULT_MAX_CHARS as TOOL_RESULT_MAX_CHARS
from .event_processor import EventProcessor, _backend_name_from_runner
from .event_processor import _truncate_result as _truncate_result
from .run_config import SLOT_QUEUE_STAGE, RunConfig

if TYPE_CHECKING:
    from collections.abc import Callable

    from claude_code_core.backend import SessionBackend
    from claude_code_core.types import AskQuestion, InjectedMessage

    from ..database.wait_repo import WaitRepository
    from ..vault_guard import VaultState

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Global session slot limiter
# ---------------------------------------------------------------------------
_pr_completion_gate: GitHubPrCompletionGate | None = None

# Prompt for the automatic continuation of a session paused to free its slot.
# The interrupted turn is already in the transcript, so --resume plus this
# prompt picks the work up where it stopped.
PAUSE_RESUME_PROMPT = (
    "[Resumed automatically] This session was paused mid-turn so another "
    "session could use its slot. Continue the interrupted work from where it "
    "stopped. Do not redo steps that already completed."
)


def configure_session_limit(
    max_concurrent: int, *, allowed_user_ids: set[int] | None = None
) -> None:
    """Set the process-wide concurrent session limit.

    Called once from ``setup_bridge()`` during startup.  All subsequent calls to
    ``run_claude_with_config()`` — regardless of which Cog invokes them — will
    honour the limit, through one reorderable queue (``session_slots.py``).
    """
    configure_session_slots(max_concurrent, allowed_user_ids=allowed_user_ids)


def configure_pr_completion_gate(owner: str | None) -> None:
    """Enable the owner-PR completion gate, or disable it with an empty owner."""
    global _pr_completion_gate  # noqa: PLW0603
    _pr_completion_gate = GitHubPrCompletionGate(owner) if owner else None


# ---------------------------------------------------------------------------
# ScheduleWakeup → one-shot scheduled task bridge
# ---------------------------------------------------------------------------
# Harness-driven models (e.g. /loop dynamic pacing) call a ScheduleWakeup tool
# expecting to be re-invoked after a delay.  In claude -p mode no harness
# exists, so ccdb honours the request by registering a one-shot task in the
# SQLite scheduler that resumes the session in the same thread.
_wakeup_task_repo = None

# Bounds mirror the harness runtime clamp for ScheduleWakeup.delaySeconds.
_WAKEUP_MIN_DELAY_SECONDS = 60
_WAKEUP_MAX_DELAY_SECONDS = 3600

# Sentinel emitted for autonomous loops; meaningless outside the harness.
_AUTONOMOUS_LOOP_SENTINEL = "<<autonomous-loop-dynamic>>"
_AUTONOMOUS_LOOP_PROMPT = (
    "Continue your autonomous /loop iteration based on the previous context. "
    "If the loop's goal is complete, summarize and stop scheduling wakeups."
)


def configure_wakeup_scheduler(task_repo) -> None:
    """Set the process-wide TaskRepository used to honour ScheduleWakeup calls.

    Called once from ``setup_bridge()`` when the scheduler is enabled.  When
    unset, ScheduleWakeup tool calls are logged and ignored.
    """
    global _wakeup_task_repo  # noqa: PLW0603
    _wakeup_task_repo = task_repo


# Kept for importers; the guardrail now rides on the rerun turn's user message.
_POST_COMPACT_GUARDRAIL = POST_COMPACT_GUARDRAIL


def _auto_complete_hint() -> str:
    """How to send evidence with /candidate, only while the operator has it enabled (#1477)."""
    from ..auto_complete import MODE_OFF, AutoCompletePolicy

    policy = AutoCompletePolicy.from_env()
    if policy.mode == MODE_OFF:
        return ""
    verification = (
        "required" if policy.require_verification else "optional, but list it when you have it"
    )
    return (
        "Evidence: this deployment completes a candidate without the user when the evidence "
        "shows the work is finished. Send it as the body of the same call:\n"
        '  `-H "Content-Type: application/json" -d \'{"evidence": {"deliverables": '
        '["<PR/commit/file URL>"], "verification": ["<check and its result>"], '
        '"within_scope": true, "external_effects": []}}\'`\n'
        f"Deliverables are required; verification is {verification}. Set within_scope "
        "true only if you did nothing beyond what you were asked. List in external_effects "
        "anything you sent, published, paid or deleted in production: those always need the "
        "user, and listing one keeps the thread a candidate. ccdb itself checks waits, open "
        "decision requests and child threads, and completes only after your turn ends; the "
        "response's `auto_complete` says whether it will. Never invent evidence.\n"
    )


def _build_done_marker_section(config: RunConfig) -> str | None:
    """Tell the agent how to propose that this thread can be closed.

    The agent proposes; only a human closes. Only offered where it can work: a
    surface that renames threads, a backend that exposes the control-plane API,
    and a candidate marker the operator has not disabled.
    """
    from ..thread_marker import candidate_marker

    marker = candidate_marker()
    if not marker or not config.surface.capabilities.supports_thread_rename:
        return None
    if getattr(config.runner, "api_port", None) is None:
        return None
    return (
        "## Finishing a Thread\n"
        "When the user's request in this thread is fully finished — changes committed "
        "and pushed/merged, pipelines green, deliverables sent, nothing waiting on you "
        "or on the user — end your final reply by telling the user, in their language, "
        "that this thread looks ready to close, and mark it as a completion candidate:\n"
        '  `curl -s -X POST "$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/candidate"`\n'
        f"This prefixes the thread title with {marker}. It is only a proposal: the thread "
        "stays listed until the user confirms it done (the user decides; see the exception "
        "below). Do NOT mark it when you are asking "
        "a question, waiting for a pipeline or a decision, or leaving work pending. "
        "Before marking, reread your final reply: if it still asks the user to do "
        "something (publish, send, delete, sign in, approve) or offers more work, send "
        "that as a card on the matching marker below instead of 🏁. "
        "If the user replies later, the marker is removed automatically.\n"
        f"{_auto_complete_hint()}"
        'Exception — the user explicitly asks you to close a thread ("mark the finished '
        'child threads done"): then close it for them, this thread or one it spawned:\n'
        '  `curl -s -X POST "$CCDB_API_URL/api/threads/<thread_id>/complete" '
        '-H "Content-Type: application/json" -d \'{"from_thread": \'$DISCORD_THREAD_ID\', '
        '"user_request": "<quote the request>"}\'`\n'
        "Check each child first (its messages, open PRs, pending waits) and close only the "
        "ones whose work is actually finished; report which you closed and which you left "
        "open and why. Never use it on your own judgment — without an explicit request, "
        "propose with /candidate.\n"
        "Customer replies: Preparing a draft is NOT sending it to the customer. "
        "Producing an answer, an attachment, or posting it in this AI conversation does not "
        "prove external delivery. Keep the thread in review while the user checks the draft, "
        "or action while they still need to send it. Do not infer completion from polished "
        "customer-facing wording or the end of your turn. Require explicit evidence of "
        "customer delivery and no remaining work before considering completion.\n"
        "Teams Channel Exporter: imported/synced Teams reply-draft threads require human "
        "completion. Never autonomously mark these threads done, even after generating "
        "the final reply body or observing delivery; leave completion to the user's "
        "explicit completion action. This also applies on later turns in the same thread. "
        "Use review/action for pending human work. Keep status commentary outside the "
        "customer-facing reply body. If the request named a reply body file, overwrite it "
        "whenever you revise the reply, on later turns too: the exporter copies that file, "
        "not your message." + _waiting_marker_hint()
    )


def _build_wait_section(config: RunConfig) -> str | None:
    """Tell the agent to end its turn while CI runs — only where a watcher will resume it."""
    from .. import waits

    if not _waits_available(config):
        return None
    return waits.build_wait_section()


def _waits_available(config: RunConfig) -> bool:
    """A watcher runs and this turn's agent can reach the control plane to register."""
    from .. import waits

    return waits.watcher_active() and getattr(config.runner, "api_port", None) is not None


def _waiting_marker_hint() -> str:
    """The counterpart of done: the turn ends because the human has to move next.

    Split three ways so the channel list says *what* is expected, not just that
    something is: a reply, a look at a deliverable, or a task outside the chat.
    """
    from ..thread_marker import action_marker, review_marker, waiting_marker

    kinds = [
        ("waiting", waiting_marker(), "a reply is enough — a question, a choice, a go/no-go"),
        ("review", review_marker(), "a deliverable (draft, slides, attachment) to look over"),
        (
            "action",
            action_marker(),
            "a task they must do themselves outside this chat — a manual step in a UI, "
            "sign-in/MFA, an approval in a portal, a payment, anything physical",
        ),
    ]
    lines = [
        f"  {marker} {desc}:\n"
        f'    `curl -s -X POST "$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/{path}"`'
        for path, marker, desc in kinds
        if marker
    ]
    if not lines:
        return ""
    return (
        "\nWhen instead your turn ends because only the user can move the work forward, "
        "say plainly what you need from them and mark the thread with the ONE that fits, "
        'sending your decision request as the call\'s JSON body (see "Asking the user"; a '
        "bare call makes the relay build an empty-looking card from your last message, so "
        "never send one):\n"
        + "\n".join(lines)
        + "\nThe marker is removed when the user replies. Do not use any of these while "
        "you are the one who still has work to do, or while a registered wait will resume "
        "this thread."
    )


async def _build_parent_mode_section(config: RunConfig) -> str | None:
    """Parent mode instructions for this thread, or for a child of a parent-mode thread.

    Needs the control-plane API (the agent spawns through it) and the settings
    store. A settings failure leaves the section out: the thread then behaves as
    it did before parent mode existed, which is the safe direction.
    """
    settings_owner = config.backend_settings
    if settings_owner is None or getattr(config.runner, "api_port", None) is None:
        return None
    from ..database.lineage_repo import ThreadLineageRepository
    from ..parent_mode import ParentModeSettings, build_child_section, build_parent_section

    thread_id = config.surface.thread_key
    try:
        repo = settings_owner.repo
        settings = ParentModeSettings(repo)
        lineage = ThreadLineageRepository(repo.db_path)
        parent_id = await lineage.parent_of(thread_id)
        if (await settings.resolve(thread_id, is_child=parent_id is not None)).enabled:
            return build_parent_section(thread_id, await settings.max_children())
        if parent_id is None:
            return None
        grandparent_id = await lineage.parent_of(parent_id)
        if (await settings.resolve(parent_id, is_child=grandparent_id is not None)).enabled:
            return build_child_section(parent_id)
    except Exception:
        logger.warning("Parent mode lookup failed for thread %d", thread_id, exc_info=True)
    return None


async def _is_goal_session(config: RunConfig) -> bool:
    """Whether this thread is a goal session (#2517): it talks about goals and starts no work."""
    settings_owner = getattr(config, "backend_settings", None)
    if settings_owner is None:
        return False
    from ..goal_session import is_session

    try:
        return await is_session(settings_owner.repo, config.surface.thread_key)
    except Exception:
        logger.warning(
            "Goal session lookup failed for thread %d", config.surface.thread_key, exc_info=True
        )
        return False


async def _build_system_context(config: RunConfig) -> str | None:
    """Build the relay's standing instructions for this thread's system prompt.

    Returns a string to inject as backend-specific developer/system instructions, or
    None if no context is available. It must be byte-identical on every turn of a
    conversation: Claude Code records the system prompt on the first request and
    replays it on resume, and backends that re-send it lose the prompt cache for the
    whole history when it changes (#1778). Anything that changes between turns —
    lounge posts, other active sessions, the post-compact guardrail — belongs in
    ``turn_context.build_turn_context`` instead, which rides on the user message.
    """
    parts: list[str] = []
    goal_session = await _is_goal_session(config)

    # Layer 3: AI Lounge — what it is and how to use it. Posts arrive per turn.
    if config.lounge_repo is not None:
        parts.append(build_lounge_invite())

    # Layer 1: the concurrency rules. The live session list (Layer 2) arrives per turn.
    if config.registry is not None:
        parts.append(config.registry.build_base_notice(config.surface.thread_key))

    # File delivery marker: always injected so Claude knows the per-thread
    # marker name, even when it discovers the mechanism from session history
    # or CLAUDE.md rather than from an explicit "send me the file" request.
    from .event_processor import _attachment_marker_name

    wd = config.runner.working_dir or "your current working directory"
    marker = _attachment_marker_name(config.surface.thread_key)
    where = _platform_label(config.surface.frontend)
    parts.append(
        "## File Delivery\n"
        f"{where} cannot open local filesystem paths. Never describe a local path as a "
        "clickable link, and never use a local path or file:// URI as a user-facing Markdown "
        "link. For every file the user asks to view, open, download, or receive, deliver it as "
        f"a real {where} attachment using the marker below and refer to it as an attached file "
        f"in the final response. This {where}-specific rule overrides general instructions to "
        "prefer clickable local-file links.\n"
        f"When you need to send files to {where}, use your Bash tool to append "
        "each file's ABSOLUTE path (one path per line, UTF-8) to:\n"
        f"  {wd}/{marker}\n"
        f"Example: `echo /absolute/path/to/file >> {wd}/{marker}`\n"
        "The bot will attach those files when this session ends.\n"
        "When local instructions require Discord attachment for a substantial "
        "written deliverable, save the final text as a Markdown file and append "
        "that file path here. Otherwise, only include files the user explicitly "
        "asked to receive."
    )

    parts.append(
        "## Ebi AI Console thread links\n"
        "When the user asks where an earlier conversation is, find it before linking. "
        "The relay's GET $CCDB_API_URL/api/search?q=<URL-encoded keywords>&body=1 "
        "can search saved session summaries and local Claude transcripts. "
        "For Console navigation, return [thread title](/#focus/t<thread_id>) using the "
        "actual thread_id from the search result (replace the placeholder). "
        "If you have a Console work-item ID, use /#focus/<item_id> unchanged instead. "
        "To link a note in the Obsidian vault, use [note title](/#note/<vault-relative path>), "
        "e.g. /#note/02_Contexts/<context>/status.md; URL-encode each path segment that "
        "contains spaces or parentheses. It opens in the Console note viewer. "
        "These relative links open inside Ebi AI Console; on Discord use the returned "
        "deep_link as well when available. Never invent thread IDs or Console hostnames, "
        "and never include authentication tokens in links. If nothing matches, say so."
    )

    parts.append(
        "## Delegated child thread AI\n"
        "When creating an authorized child thread via POST $CCDB_API_URL/api/spawn, "
        f"include parent_thread_id: {config.surface.thread_key}. "
        "The relay applies the user's saved child AI preferences (backend, model, effort) "
        "before the first turn. Do not switch the child to your own backend or model. "
        "These settings govern relay child threads, not a backend's native subagents. "
        "Add notify_parent: true when this thread should see the child's result: the "
        "relay then queues a short report here each time the child marks itself "
        "finished or waiting on the user, so you can follow up with the child and give "
        "the user one combined report instead of one per child. "
        "Creating a child thread still requires authorization to delegate."
    )

    # A goal session neither delegates nor asks through cards; its own section comes last.
    parent_mode_section = None if goal_session else await _build_parent_mode_section(config)
    if parent_mode_section:
        parts.append(parent_mode_section)

    if getattr(config.runner, "api_port", None) is not None and not goal_session:
        from ..decision_default import resolve_policy
        from ..decision_request import agent_guide

        settings_owner = config.backend_settings
        policy = await resolve_policy(settings_owner.repo if settings_owner is not None else None)
        parts.append(agent_guide(policy.scopes if policy is not None else None))
        # Review decks (ADR-0030) sit beside decision requests: many looks, not one choice.
        from ..review_deck import agent_guide as review_guide

        parts.append(review_guide())

    parts.append(
        "## Situation panel for thread families\n"
        "Beside the conversation the Console shows a panel of where things stand: for any "
        "thread with an open decision request (only the cards), and for a thread with child "
        "threads (the whole family) so the user can see it while messages keep arriving. "
        "It measures "
        "by itself which threads are running or waiting; only you can say the rest. Keep it "
        "current, and always update it before ending a turn that changed it, including a turn "
        "started by a child's report:\n"
        f'  `curl -s -X PUT "$CCDB_API_URL/api/threads/{config.surface.thread_key}/situation" '
        '-H "Content-Type: application/json" '
        '-d \'{"doing": [...], "decided": [...]}\'`\n'
        "A field you send replaces that field, one you leave out stays, and GET on the same "
        "URL returns the record. "
        'Do not write questions into `asks`: the panel\'s "needed from you" lists the open '
        "decision requests of the whole family by itself (yours and your children's, see "
        '"Asking the user"), and a question written here as text would be a second copy that '
        "outlives its answer. Send `asks` only as `[]` to clear what an older turn wrote. "
        "`doing`: what is moving now, in a few words. "
        "`decided`: decisions made and outcomes finished; keep them across updates. "
        "No secrets, and no chat narrative. A thread without children need not use it "
        "for these.\n"
        "Deliverables: the panel lists every file this family's threads attached (the "
        "attachment marker file) by itself, newest first. Whenever you produce something "
        "that is not an attached file (a PR, a release, a published or external URL, a "
        "note in the vault), list it in `deliverables`, in this thread and in a child "
        "thread alike; the panel merges the whole family. Each entry: "
        '`{"title": "...", "url": "https://... or /#note/...", "kind": "pr|release|note|'
        'doc|video|image|link|file", "note": "optional, one line"}`. To title an attached '
        'file or mark an old version replaced, name it instead of a url: `{"title": '
        '"Prototype v1", "file": "short_v1.mp4", "superseded": true}`. The field is '
        "replaced as a whole: GET it, keep the earlier entries, and send the full list (the "
        "server keeps when each was first listed and the panel sorts and groups by itself). "
        "Set `kind` so the entry lands in the right group; PRs and links are folded."
    )

    done_section = _build_done_marker_section(config)
    if done_section:
        parts.append(done_section)

    wait_section = _build_wait_section(config)
    if wait_section:
        parts.append(wait_section)

    # Only where the scheduler runs; a goal session starts no other work.
    if (
        _wakeup_task_repo is not None
        and getattr(config.runner, "api_port", None) is not None
        and not goal_session
    ):
        from ..schedule_guide import build_schedule_section

        parts.append(build_schedule_section(config.surface.thread_key, config.surface.frontend))

    if goal_session:
        from ..goal_session import build_section

        parts.append(build_section())

    # The guardrail normally rides on the rerun turn's message, but a slash
    # command cannot carry a block. Compaction re-records the system prompt
    # anyway, so here it costs no cache — and it must never be dropped.
    if config.post_compact_rerun and is_slash_command(config.prompt):
        parts.append(POST_COMPACT_GUARDRAIL)
        logger.info(
            "Post-compact guardrail put in the system prompt for slash prompt in thread %d",
            config.surface.thread_key,
        )

    return "\n\n".join(parts) if parts else None


def _get_vault_followup_prompt(
    config: RunConfig,
    state: VaultState | None,
    *,
    session_id: str | None,
    final_text: str | None,
    final_error: str | None,
    interrupted: bool,
    unread: list[InjectedMessage],
) -> str | None:
    """One automatic continuation for Workspace notes this turn left behind.

    A stopped or failed turn is never continued. A caller waiting for the final reply
    (``result_sink``) must get that reply, not a note about notes.
    """
    if (
        config.result_sink is not None
        or session_id is None
        or final_error is not None
        or interrupted
        or not final_text  # Backends that just end when stopped.
        or unread
    ):
        return None
    items = vault_followup.take_new(config.surface.thread_key, state)
    if not items or config.vault_followup_rerun:
        return None
    logger.info(
        "Workspace notes left behind in thread %d — continuing once", config.surface.thread_key
    )
    return vault_followup.build_prompt(items)


async def _cleanup_session_worktree(config: RunConfig) -> None:
    """Remove the session worktree for this thread if it is clean.

    Runs git operations in a thread pool to avoid blocking the event loop.
    Logs the outcome but never raises — cleanup failures are non-fatal.
    """
    import asyncio

    assert config.worktree_manager is not None  # caller ensures this

    try:
        result = await asyncio.to_thread(
            config.worktree_manager.cleanup_for_thread,
            config.surface.thread_key,
        )
        if result.removed:
            logger.info(
                "Cleaned up session worktree for thread %d: %s",
                config.surface.thread_key,
                result.path,
            )
        elif result.reason == "worktree directory does not exist":
            # Normal case — Claude didn't create a worktree
            pass
        else:
            logger.warning(
                "Could not clean up worktree for thread %d (%s): %s",
                config.surface.thread_key,
                result.path,
                result.reason,
            )
            # Notify the Discord thread if there are uncommitted changes
            if "uncommitted changes" in result.reason:
                with contextlib.suppress(Exception):
                    await config.surface.send_notice(
                        Notice(
                            level=NoticeLevel.WARNING,
                            title="Worktree not cleaned up",
                            body=(
                                f"`{result.path}` has uncommitted changes. Please commit or "
                                f"stash them, then run:\n```\ngit worktree remove "
                                f"{result.path}\n```"
                            ),
                        )
                    )
    except Exception:
        logger.exception(
            "Unexpected error during worktree cleanup for thread %d", config.surface.thread_key
        )


async def _schedule_wakeup(config: RunConfig, wakeup: dict) -> None:
    """Register a one-shot scheduled task for a ScheduleWakeup request.

    The task resumes the session in the same thread after the requested delay
    (clamped to the harness range).  Failures are logged and reported to the
    thread but never break the just-finished session.
    """
    repo = _wakeup_task_repo
    if repo is None:
        logger.warning(
            "ScheduleWakeup requested in thread %d but scheduler is disabled — ignoring",
            config.surface.thread_key,
        )
        return

    try:
        delay = int(wakeup.get("delaySeconds", 0))
    except (TypeError, ValueError):
        delay = 0
    delay = max(_WAKEUP_MIN_DELAY_SECONDS, min(_WAKEUP_MAX_DELAY_SECONDS, delay))

    prompt = str(wakeup.get("prompt") or "").strip()
    if not prompt or prompt == _AUTONOMOUS_LOOP_SENTINEL:
        prompt = _AUTONOMOUS_LOOP_PROMPT
    reason = str(wakeup.get("reason") or "").strip()

    name = f"wakeup-thread-{config.surface.thread_key}"
    channel_id = getattr(config.thread, "parent_id", None) or config.surface.thread_key

    try:
        # Replace any previous wakeup for this thread — last call wins.
        await repo.delete_by_name(name)
        await repo.create(
            name=name,
            prompt=prompt,
            interval_seconds=delay,
            channel_id=channel_id,
            working_dir=getattr(config.runner, "working_dir", None),
            run_immediately=False,
            thread_id=config.surface.thread_key,
            one_shot=True,
        )
    except Exception:
        logger.exception("Failed to schedule wakeup task for thread %d", config.surface.thread_key)
        with contextlib.suppress(Exception):
            await config.surface.send_notice(
                Notice(level=NoticeLevel.WARNING, body="Wakeup could not be scheduled")
            )
        return
    await _turn_settlement.work_continues(config.surface.thread_key)

    label = f"⏰ Wakeup scheduled in {delay}s"
    if reason:
        label += f" — {reason}"
    logger.info("Wakeup scheduled for thread %d in %ds", config.surface.thread_key, delay)
    with contextlib.suppress(discord.HTTPException):
        await config.surface.send_notice(Notice(level=NoticeLevel.SUBTLE, body=label))


async def _get_pr_completion_prompt(
    config: RunConfig,
    *,
    session_id: str | None,
    final_error: str | None,
) -> str | None:
    """Return one automatic continuation prompt for owner PRs left open.

    GitHub availability must not turn a successful model response into a failed
    Discord turn, so lookup failures are visible but fail open. The rerun flag
    provides a hard one-continuation limit when a PR is genuinely blocked.
    """
    gate = _pr_completion_gate
    if (
        gate is None
        or config.pr_completion_gate_rerun
        or session_id is None
        or final_error is not None
    ):
        return None

    # A thread that registered a wait has done exactly what the gate asks for;
    # continuing it now would only register the same wait again.
    wait_repo = _waits_repo_if_available(config)
    if wait_repo is not None:
        try:
            if config.surface.thread_key in await wait_repo.active_thread_ids():
                return None
        except Exception:
            logger.warning("Could not read waits for the PR completion gate", exc_info=True)

    try:
        prs = await gate.find_for_thread(config.surface.thread_key)
    except Exception:
        logger.warning(
            "PR completion gate unavailable for thread %d",
            config.surface.thread_key,
            exc_info=True,
        )
        with contextlib.suppress(Exception):
            await config.surface.send_notice(
                Notice(
                    level=NoticeLevel.WARNING,
                    title="PR completion gate unavailable",
                    body=(
                        "GitHub could not be checked; this turn is being returned "
                        "without enforcement."
                    ),
                )
            )
        return None

    if not prs:
        return None

    with contextlib.suppress(Exception):
        await config.surface.send_notice(
            Notice(
                level=NoticeLevel.WARNING,
                title="Open owner PR detected — continuing",
                body=(
                    f"{len(prs)} non-draft PR(s) from session/{config.surface.thread_key} "
                    "are still open. The same agent will finish or report a concrete blocker."
                ),
            )
        )
    return build_completion_prompt(prs, waits_available=_waits_available(config))


async def _get_question_nudge_prompt(
    config: RunConfig,
    *,
    session_id: str | None,
    final_text: str | None,
    final_error: str | None,
) -> str | None:
    """One automatic follow-up when the reply ends with an ask but no card was sent.

    Conservative on purpose (see :mod:`claude_discord.question_nudge`): every
    precondition that makes a card impossible or unnecessary skips the nudge.
    """
    from .. import question_nudge

    thread_key = config.surface.thread_key
    if (
        not question_nudge.enabled()
        or config.question_nudge_rerun
        or session_id is None
        or final_error is not None
        or getattr(config.runner, "api_port", None) is None
        or not question_nudge.wants_human(final_text)
        # There, a question in the text is the conversation itself.
        or await _is_goal_session(config)
    ):
        return None
    since = config.turn_started_at
    if since is not None and question_nudge.marked_since(thread_key, since):
        return None

    # Ending the turn to wait for CI is the right move; the wait resumes it. Unless the agent
    # also tried to mark ❓ without a card: then the question in the text is meant (#2427).
    withheld = since is not None and question_nudge.withheld_since(thread_key, since)
    wait_repo = None if withheld else _waits_repo_if_available(config)
    if wait_repo is not None:
        try:
            if thread_key in await wait_repo.active_thread_ids():
                return None
        except Exception:
            logger.warning("Could not read waits for the question nudge", exc_info=True)
            return None

    logger.info("Question left in text in thread %d — nudging once", thread_key)
    with contextlib.suppress(Exception):
        await config.surface.send_notice(
            Notice(
                level=NoticeLevel.SUBTLE,
                body="Question left in the text — asking the agent once to send it as a card",
            )
        )
    next_step = None
    if await _turn_settlement.unsettled(config):
        next_step = turn_settlement.next_step_choices(waits_available=_waits_available(config))
    return question_nudge.build_nudge_prompt(final_text or "", next_step=next_step)


def _waits_repo_if_available(config: RunConfig) -> WaitRepository | None:
    from .. import waits

    return waits.watcher_repo() if _waits_available(config) else None


class _WrapUp:
    """The end-of-turn window a reserved restart waits for (``begin_finishing``)."""

    def __init__(self) -> None:
        self._end: Callable[[], None] | None = None

    def begin(self, slots: SessionSlotScheduler, thread_key: int) -> None:
        self.end()
        self._end = slots.begin_finishing(thread_key)

    def end(self) -> None:
        """Stop counting this turn as finishing. Safe to call more than once."""
        if self._end is not None:
            self._end()
            self._end = None


async def _anonymize_turn(config: RunConfig) -> anonymize_policy.Decision | None:
    """Whether this turn runs anonymized; None when it must not run (already reported).

    A failure to decide refuses the turn while the deployment has a policy: running it as if
    nothing were chosen is the one outcome a person who turned the mode on cannot accept.
    """
    policy = anonymize_policy.current()
    if policy is None:
        return anonymize_policy.Decision(False, anonymize_policy.SOURCE_DEFAULT)
    folder = getattr(config.runner, "working_dir", None)
    try:
        decision = await policy.start_turn(
            config.surface.thread_key,
            working_dir=folder,
            session_id=config.session_id,
        )
    except Exception as exc:
        logger.exception("Anonymization could not be decided for %d", config.surface.thread_key)
        await _refuse_turn(
            config,
            anonymize_link.with_code(
                "Not started: the relay could not read whether this conversation is anonymized "
                f"({type(exc).__name__}). Check the relay's database and send the message again.",
                anonymize_link.UNDECIDED,
            ),
        )
        return None
    if decision.on:
        mode = getattr(config.runner, "execution_mode", None)
        found = await anonymize_link.availability(
            _backend_name_from_runner(config.runner) or "",
            mode if isinstance(mode, str) else None,
            folder=folder,
        )
        if not found.ok:
            await _refuse_turn(config, found.message())
            return None
    return decision


async def _anonymize_runner(
    config: RunConfig, runner: SessionBackend, decision: anonymize_policy.Decision
) -> bool:
    """Put *decision* on the runner that will be launched; False when refused (reported)."""
    try:
        anonymize_link.apply(runner, decision)
    except anonymize_link.AnonymizeUnavailableError as exc:
        await _refuse_turn(config, str(exc))
        return False
    return True


async def _after_waiting(
    config: RunConfig, runner: SessionBackend, decision: anonymize_policy.Decision
) -> tuple[anonymize_policy.Decision, str] | None:
    """The decision and the prompt to launch with, made once the slot is ours; None if refused.

    Waiting can take long, and somebody may have turned the mode on meanwhile, here or in a
    conversation the relay context would name. A turn that was on stays on.
    """
    if not decision.on:
        again = await _anonymize_turn(config)
        if again is None or (again.on and not await _anonymize_runner(config, runner, again)):
            return None
        decision = again
    return decision, attach_turn_context(config.prompt, await build_turn_context(config))


def _forget_unstarted(config: RunConfig) -> None:
    """Take back what was noted for a turn that never launched."""
    forget_turn(config.surface.thread_key)
    if config.registry is not None:
        config.registry.unregister(config.surface.thread_key)


async def _refuse_turn(config: RunConfig, reason: str) -> None:
    """End a turn before anything was sent, and say why where the person is looking."""
    logger.warning("Turn refused in %d: %s", config.surface.thread_key, reason)
    with contextlib.suppress(Exception):
        await config.surface.send_notice(
            Notice(level=NoticeLevel.ERROR, title=anonymize_policy.REFUSAL_TITLE, body=reason)
        )
    if config.status:
        with contextlib.suppress(Exception):
            await config.status.set_error()
    await _show_outcome(config, OUTCOME_ERROR)
    if config.report is not None:
        config.report.error = reason
    await _emit_result_sink(config, None, reason)


async def _note_anonymized_session(session_id: str | None, namespace: str | None) -> None:
    """Remember the session, so a fork or resume of it elsewhere is anonymized too."""
    policy = anonymize_policy.current()
    if policy is None:
        return
    try:
        await policy.note_session(session_id, namespace)
    except Exception:
        logger.exception("An anonymized session could not be recorded")


async def run_claude_with_config(config: RunConfig) -> str | None:
    """Execute Claude Code CLI and stream results to a Discord thread.

    This is the primary entry point. All Cogs should create a RunConfig and
    pass it here, rather than using the legacy run_claude_in_thread() shim.

    Returns:
        The final session_id, or None if the run failed.
    """
    if config.turn_started_at is None:
        config = replace(config, turn_started_at=time.monotonic())
    wrap_up = _WrapUp()
    try:
        return await _run_turn(config, wrap_up)
    finally:
        wrap_up.end()


async def _run_turn(config: RunConfig, wrap_up: _WrapUp) -> str | None:
    """One turn of :func:`run_claude_with_config`; *wrap_up* covers its end-of-turn work.

    The wrap-up is ended before anything that waits for a new slot or for a
    person (reruns, AskUserQuestion): a held queue or an unanswered question
    must not keep a reserved restart waiting forever.
    """
    if config.startup:
        config.startup("Checking anonymization policy")
    anonymized = await _anonymize_turn(config)
    if anonymized is None:
        return config.session_id
    note_turn_start(config.surface.thread_key, config.prompt, fresh=config.session_id is None)
    try:
        await vault_followup.note_turn_start(config.surface.thread_key)
        if config.startup:
            config.startup("Preparing relay context")
        system_context = await _build_system_context(config)
    except asyncio.CancelledError:
        forget_turn(config.surface.thread_key)
        raise
    if config.registry is not None:  # other sessions see this one while it is still queued
        config.registry.register(
            config.surface.thread_key, config.prompt[:100], config.runner.working_dir
        )
    runner = (
        config.runner.clone(append_system_prompt=system_context)
        if system_context
        else config.runner
    )
    # On the runner that will be launched: a clone need not carry the value over.
    if not await _anonymize_runner(config, runner, anonymized):
        _forget_unstarted(config)
        return config.session_id
    # Inject per-invocation images (not inherited by runner.clone()).
    if config.images:
        runner.images = config.images

    # Keep stop_view in sync with the runner that will own the live subprocess.
    # When system_context is present a fresh clone is created above, making the
    # original config.runner a "dead" runner with no process.  Without this
    # update the Stop button would send SIGINT to that dead runner and have no
    # effect.  See: https://github.com/ebibibi/ebi-agent-chat-relay/issues/174
    if runner is not config.runner:
        if config.stop_view is not None:
            config.stop_view.update_runner(runner)

        # Update config.runner to point to the clone so that EventProcessor
        # calls interrupt() on the runner that actually owns the subprocess.
        # Without this, compact_boundary and AskUserQuestion interrupt the
        # original (process-less) runner — a no-op that leaves Claude running
        # invisibly.  See: https://github.com/ebibibi/ebi-agent-chat-relay/issues/306
        config = replace(config, runner=runner)

    processor = EventProcessor(config)

    # --- Session slot limiter (reorderable queue) ---
    slots = get_session_slots()
    slot = None
    ready: tuple[anonymize_policy.Decision, str] | None = None
    try:
        if slots is not None:
            if config.startup:
                config.startup(SLOT_QUEUE_STAGE)
            slot = await _acquire_slot(config, slots)
        if config.startup:
            config.startup("Preparing turn context and checking launch settings")
        ready = await _after_waiting(config, runner, anonymized)
    finally:
        if ready is None:  # refused, failed or cancelled: the next in the queue may go
            if slots is not None and slot is not None:
                slots.release(slot)
            _forget_unstarted(config)
    if ready is None:
        return config.session_id
    anonymized, run_prompt = ready
    if slot is not None:
        slot.on_pause = runner.interrupt
    if config.resumed_from_pause:
        # Deferred only while queueing; later compact/ask reruns queue normally.
        config = replace(config, resumed_from_pause=False)

    live = live_runs.LiveRun(
        runner=runner,
        slot=slot,
        processor=processor,
        backend=_backend_name_from_runner(runner),
        anonymized=anonymized.on,
    )
    live_runs.register(config.surface.thread_key, live)
    try:
        startup = config.startup
        if startup:
            startup("Waiting for the agent to start")
        async for event in runner.run(run_prompt, session_id=config.session_id):
            if startup:
                startup(None)
                await processor.bump_stop()
                startup = None
            if processor.should_drain and not event.is_complete:
                continue
            await processor.process(event)
    except asyncio.CancelledError:
        # Shutdown or eviction: whatever the human sent into this turn and the
        # agent never read must not vanish without a word.
        unread_on_cancel = _unread_messages(runner)
        if unread_on_cancel:
            logger.warning(
                "Run in %d cancelled with %d unread message(s)",
                config.surface.thread_key,
                len(unread_on_cancel),
            )
            with contextlib.suppress(BaseException):
                await asyncio.shield(_report_undelivered(config, unread_on_cancel))
        forget_turn(config.surface.thread_key)
        raise
    except Exception as exc:
        logger.exception("Error running Claude CLI for thread %d", config.surface.thread_key)
        with contextlib.suppress(Exception):
            detail = f"{type(exc).__name__}: {exc}"
            await config.surface.send_notice(
                Notice(
                    level=NoticeLevel.ERROR,
                    title="Error",
                    body=f"An unexpected error occurred.\n```\n{detail}\n```",
                )
            )
        if config.status:
            with contextlib.suppress(Exception):
                await config.status.set_error()
        await _show_outcome(config, OUTCOME_ERROR)
        if config.report is not None:
            config.report.error = f"{type(exc).__name__}: {exc}"
        await _emit_result_sink(config, None, f"{type(exc).__name__}: {exc}")
        await _report_undelivered(config, _unread_messages(runner))
        await report_turn_end(config.surface.thread_key)
        return processor.session_id
    finally:
        live_runs.unregister(config.surface.thread_key, live)
        if slots is not None and slot is not None:
            # Finishing before the slot is free: no instant where a reserved
            # restart sees this turn as neither running nor wrapping up.
            wrap_up.begin(slots, config.surface.thread_key)
            slots.release(slot)
        await processor.finalize()
        if anonymized.on:
            await _note_anonymized_session(processor.session_id, anonymized.namespace)
        if config.registry is not None:
            config.registry.unregister(config.surface.thread_key)
        vault_state = await vault_followup.left_behind(config.surface.thread_key)
        if config.worktree_manager is not None:
            await _cleanup_session_worktree(config)

    # Messages the human sent into this turn that the agent never read (the
    # turn was stopped, paused or interrupted first). A continuation of this
    # run carries them; a run that simply ends shows them as undelivered rather
    # than starting work the human may have just stopped.
    unread = _unread_messages(runner)

    # Paused to free the slot: queue the continuation as deferred so it
    # resumes on its own once the sessions it yielded to are through.
    if slot is not None and slot.pause_requested:
        wrap_up.end()
        return await _requeue_paused(config, processor, unread)

    # After compact_boundary, rerun with a guardrail to prevent Claude from
    # auto-executing "pending tasks" from the compacted context summary.
    if processor.compact_occurred:
        session_id = processor.session_id or config.session_id
        logger.info(
            "Compact detected for session %s — rerunning with post-compact guardrail", session_id
        )
        guardrail_config = _carry_unread(
            replace(config, session_id=session_id, post_compact_rerun=True), unread
        )
        wrap_up.end()
        return await run_claude_with_config(guardrail_config)

    # Honour a ScheduleWakeup tool call by registering a one-shot scheduled
    # task that resumes this session after the requested delay.  Done before
    # the AskUserQuestion flow — a wakeup and a pending ask are mutually
    # exclusive in practice (the ask interrupts the turn).
    if processor.pending_wakeup is not None:
        await _schedule_wakeup(config, processor.pending_wakeup)

    # After the stream ends, handle pending AskUserQuestion by showing Discord
    # UI and resuming the session with the user's answer.
    if processor.pending_ask and processor.session_id:
        await _show_outcome(config, OUTCOME_WAITING)
        if config.report is not None:
            config.report.asked = True
        if config.thread is None:
            # No Discord UI to collect the answer on. The questions go into the
            # conversation, and the human's next message resumes the session.
            await _post_questions(config, processor.pending_ask)
            await _report_undelivered(config, unread)
            await _emit_result_sink(config, processor.final_assistant_text, processor.final_error)
            await report_turn_end(config.surface.thread_key)
            return processor.session_id
        wrap_up.end()  # waiting for a person, not wrapping up
        answer_prompt = await collect_ask_answers(
            config.thread,
            processor.pending_ask,
            processor.session_id,
            ask_repo=config.ask_repo,
            notify_user_id=config.notify_user_id,
        )
        if answer_prompt:
            if config.report is not None:
                config.report.asked = False
            await _show_outcome(config, None)
            logger.info(
                "Resuming session %s after AskUserQuestion answer",
                processor.session_id,
            )
            return await run_claude_with_config(
                _carry_unread(config.with_prompt(answer_prompt), unread)
            )

    # A PR created by this Discord thread is an intermediate artifact, not a
    # terminal outcome. Resume the same agent once so green owner PRs are
    # merged and verified instead of being delegated back to the user.
    session_id = processor.session_id or config.session_id
    completion_prompt = await _get_pr_completion_prompt(
        config,
        session_id=session_id,
        final_error=processor.final_error,
    )
    if completion_prompt is not None:
        completion_config = replace(
            _carry_unread(config.with_prompt(completion_prompt), unread),
            session_id=session_id,
            pr_completion_gate_rerun=True,
        )
        wrap_up.end()
        return await run_claude_with_config(completion_config)

    # A question or request left only in the reply's text: resume once so the
    # agent sends it as a decision card (or ends quietly if nothing is needed).
    nudge_prompt = await _get_question_nudge_prompt(
        config,
        session_id=session_id,
        final_text=processor.final_assistant_text,
        final_error=processor.final_error,
    )
    if nudge_prompt is not None:
        nudge_config = replace(
            _carry_unread(config.with_prompt(nudge_prompt), unread),
            session_id=session_id,
            question_nudge_rerun=True,
        )
        wrap_up.end()
        return await run_claude_with_config(nudge_config)

    # Notes only the agent can save: hand them back once instead of telling the person.
    vault_prompt = _get_vault_followup_prompt(
        config,
        vault_state,
        session_id=session_id,
        final_text=processor.final_assistant_text,
        final_error=processor.final_error,
        interrupted=processor.interrupted,
        unread=unread,
    )
    if vault_prompt is not None:
        vault_config = replace(
            config.with_prompt(vault_prompt),
            session_id=session_id,
            images=None,
            vault_followup_rerun=True,
        )
        wrap_up.end()
        return await run_claude_with_config(vault_config)

    # Terminal path. The compact/ask reruns above delegate to a nested
    # run_claude_with_config call, which reaches its own terminal return — so the
    # sink fires exactly once, from the outermost completed run. An in-stream
    # RESULT error (e.g. API 400/429) is reported as an error, not an empty
    # "done", so the caller can tell a failure from an empty answer.
    await _report_undelivered(config, unread)
    stopped = _turn_settlement.was_stopped(processor, runner)
    error = processor.final_error
    if await _turn_settlement.broke_off(processor, runner):
        error = turn_settlement.BROKE_OFF
        logger.warning("Run in %d ended without a result", config.surface.thread_key)
        with contextlib.suppress(Exception):
            await config.surface.send_notice(
                Notice(level=NoticeLevel.ERROR, title="Error", body=error)
            )
    if config.report is not None:
        config.report.completed = processor.completed
        config.report.interrupted = stopped
        config.report.error = error
        config.report.text = processor.final_assistant_text
    if error:
        await _show_outcome(config, OUTCOME_ERROR)
    # Before the follow-up below: a caller waiting for this reply gets this reply.
    await _emit_result_sink(config, processor.final_assistant_text, error)
    if not error:
        next_step = await _turn_settlement.follow_up_prompt(
            config,
            session_id=session_id,
            stopped=stopped,
            waits_available=_waits_available(config),
        )
        if next_step is not None:
            wrap_up.end()
            return await run_claude_with_config(
                replace(
                    config.with_prompt(next_step),
                    session_id=session_id,
                    images=None,
                    result_sink=None,
                    report=None,
                    settlement_rerun=True,
                    # A caller that waited for the reply also kept the notes follow-up off.
                    vault_followup_rerun=(
                        config.vault_followup_rerun or config.result_sink is not None
                    ),
                )
            )
    await report_turn_end(config.surface.thread_key)
    return processor.session_id


def _unread_messages(runner: object) -> list[InjectedMessage]:
    """Messages delivered into the run that its agent never read."""
    unconsumed = getattr(runner, "unconsumed_messages", None)
    if unconsumed is None:
        return []
    return list(unconsumed())


def _message_text(message: InjectedMessage) -> str:
    if message.text:
        return message.text
    return f"({len(message.images)} image(s), no text)"


def _carry_unread(config: RunConfig, unread: list[InjectedMessage]) -> RunConfig:
    """*config* with the human's unread messages — text and images — added to its prompt."""
    if not unread:
        return config
    messages = "\n\n---\n\n".join(_message_text(m) for m in unread)
    prompt = (
        f"{config.prompt}\n\n"
        "The human also sent the following while you were working; you have not "
        f"read it yet:\n\n{messages}"
    )
    images = [image for message in unread for image in message.images]
    return replace(
        config,
        prompt=prompt,
        images=[*(config.images or []), *images] if images else config.images,
    )


async def _report_undelivered(config: RunConfig, unread: list[InjectedMessage]) -> None:
    """Say which messages the agent never read, so the human can send them again."""
    if not unread:
        return
    quoted = "\n\n".join("> " + _message_text(message).replace("\n", "\n> ") for message in unread)
    with contextlib.suppress(Exception):
        await config.surface.send_notice(
            Notice(
                level=NoticeLevel.WARNING,
                title="Not read by the agent",
                body=(
                    "The turn ended before the agent read these messages. "
                    f"Send them again if they still apply.\n\n{quoted}"
                ),
            )
        )


_PLATFORM_LABELS = {"discord": "Discord", "teams": "Teams", "console": "Ebi AI Console"}


def _platform_label(frontend: str) -> str:
    """How the agent should name where the human reads its answer."""
    return _PLATFORM_LABELS.get(frontend, "Discord")


async def _show_outcome(config: RunConfig, outcome: str | None) -> None:
    """Show how the turn ended on whatever the conversation lives in.

    A Discord thread gets the marker in its title. A surface that keeps its
    own title (the Ebi AI Console) exposes ``set_outcome``; any other surface
    has nowhere to show it.
    """
    if config.thread is not None:
        schedule_thread_outcome(config.thread, outcome)
        return
    set_outcome = getattr(config.surface, "set_outcome", None)
    if set_outcome is None:
        if outcome is not None:
            await _turn_settlement.show_elsewhere(config.surface.thread_key, outcome)
        return
    try:
        await set_outcome(outcome)
    except Exception:
        logger.warning(
            "Could not show outcome %r on %d", outcome, config.surface.thread_key, exc_info=True
        )


async def _post_questions(config: RunConfig, questions: list[AskQuestion]) -> None:
    """Write AskUserQuestion's questions into a conversation that has no buttons."""
    blocks = []
    for q in questions:
        lines = [f"**{q.header}**"] if q.header else []
        lines.append(q.question)
        lines.extend(
            f"- {o.label}" + (f" — {o.description}" if o.description else "") for o in q.options
        )
        blocks.append("\n".join(lines))
    with contextlib.suppress(Exception):
        await config.surface.send_text("\n\n".join(blocks) + "\n\n_Reply with your answer._")


def _slot_label(config: RunConfig) -> str:
    name = getattr(config.thread, "name", None)
    return name if isinstance(name, str) and name else str(config.surface.thread_key)


async def _acquire_slot(config: RunConfig, slots: SessionSlotScheduler) -> SlotEntry:
    """Take a session slot, showing queue controls while the run waits."""
    thread_key = config.surface.thread_key
    priority = SlotPriority.DEFERRED if config.resumed_from_pause else SlotPriority.NORMAL
    acquire_coro = slots.acquire(
        thread_key,
        label=_slot_label(config),
        priority=priority,
        resumed_from_pause=config.resumed_from_pause,
        resume_prompt=config.prompt,
    )
    if not slots.would_wait(priority, thread_key=thread_key):
        return await acquire_coro

    acquire = asyncio.ensure_future(acquire_coro)
    view: SlotWaitView | None = None
    message: discord.Message | None = None
    try:
        # Let the entry join the queue first so the message shows its position.
        await asyncio.sleep(0)

        if isinstance(config.thread, discord.abc.Messageable):
            view = SlotWaitView(slots, thread_key)
            with contextlib.suppress(Exception):
                message = await config.thread.send(
                    embed=waiting_embed(slots, thread_key, resumed=config.resumed_from_pause),
                    view=view,
                )
        else:
            with contextlib.suppress(Exception):
                await config.surface.send_notice(
                    Notice(
                        level=NoticeLevel.SUBTLE,
                        body=(
                            "\U0001f504 A bot restart is reserved \u2014 this run starts "
                            "right after the restart."
                            if slots.held
                            else f"\u23f3 Waiting for a free session slot\u2026 "
                            f"({slots.max_slots} max sessions running)"
                        ),
                    )
                )
        return await acquire
    except asyncio.CancelledError:
        # Stop can arrive while posting the notice, even after the slot was granted.
        acquire.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            slots.release(await acquire)
        raise
    finally:
        if view is not None:
            await view.close(message, resumed=config.resumed_from_pause)


async def _requeue_paused(
    config: RunConfig, processor: EventProcessor, unread: list[InjectedMessage] | None = None
) -> str | None:
    """Continue a paused session once a slot is free again."""
    session_id = processor.session_id or config.session_id
    logger.info("Thread %d paused to free its slot; re-queued", config.surface.thread_key)
    resume_config = replace(
        config,
        # Without a session there is nothing to resume, so the original
        # request runs again from the start.
        prompt=PAUSE_RESUME_PROMPT if session_id else config.prompt,
        session_id=session_id,
        resumed_from_pause=True,
    )
    return await run_claude_with_config(_carry_unread(resume_config, unread or []))


async def _emit_result_sink(config: RunConfig, text: str | None, error: str | None) -> None:
    """Invoke config.result_sink once with the run's terminal outcome.

    A sink failure must never break the Claude run, so all exceptions are
    suppressed and logged.
    """
    if config.result_sink is None:
        return
    try:
        await config.result_sink(text, error)
    except Exception:
        logger.exception("result_sink callback failed for thread %d", config.surface.thread_key)


async def run_claude_in_thread(
    thread: discord.Thread | discord.TextChannel,
    runner,
    repo,
    prompt: str,
    session_id: str | None,
    status=None,
    registry=None,
    ask_repo=None,
    lounge_repo=None,
) -> str | None:
    """Backward-compatible shim. Prefer run_claude_with_config() for new code."""
    config = RunConfig(
        thread=thread,
        runner=runner,
        prompt=prompt,
        session_id=session_id,
        repo=repo,
        status=status,
        registry=registry,
        ask_repo=ask_repo,
        lounge_repo=lounge_repo,
    )
    return await run_claude_with_config(config)
