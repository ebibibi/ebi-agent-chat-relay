"""OpenAI Codex CLI runner.

Spawns the codex CLI as an async subprocess and yields StreamEvent
objects, providing the same interface as ClaudeRunner.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import signal
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from .account_pool import AccountBinding
from .board_key import board_key
from .child_env import STRIPPED_ENV_KEYS
from .codex_transcript import codex_message_from_line
from .connections import Connection, codex_args
from .execution import ExecutionRefusedError, carry_execution_mode, prepare_launch, refusal_event
from .types import (
    ImageData,
    InjectedMessage,
    MessageType,
    StreamEvent,
    ToolCategory,
    ToolUseEvent,
)

if TYPE_CHECKING:
    from .codex_app_server import AppServerSession

logger = logging.getLogger(__name__)

_UNSET = object()

# Reasoning-effort levels accepted by the Codex CLI. Used to validate the value
# before it is injected into a `-c model_reasoning_effort=` config override
# (defence-in-depth against config injection), so this is the union across
# models, not the set one model accepts: `minimal` is only offered by older
# GPT-5.x models, `max`/`ultra` only by GPT-5.6 and GPT-6. The CLI rejects a
# level its selected model does not support, and that error reaches the thread.
VALID_CODEX_EFFORTS: frozenset[str] = frozenset(
    {"minimal", "low", "medium", "high", "xhigh", "max", "ultra"}
)

# `codex exec`'s own sandbox policy values (see `codex exec --help`). Codex
# picks one of these itself by default (config.toml-driven); ccdb never
# overrides that choice unless an operator explicitly opts in — see
# _resolve_codex_sandbox_override().
VALID_CODEX_SANDBOX_MODES: frozenset[str] = frozenset(
    {"read-only", "workspace-write", "danger-full-access"}
)

_CODEX_SANDBOX_OVERRIDE_ENV = "CCDB_CODEX_SANDBOX_OVERRIDE"


def _resolve_codex_sandbox_override() -> str | None:
    """Return the operator-configured `--sandbox` override, if any.

    Deployment-scoped and env-only by design: this must never become a
    per-thread/`/backend`-settable value, or any Discord user could disable
    Codex's own OS-level sandbox for their own session. Codex's built-in
    sandbox is host-portable and stays the default for every deployment; the
    override exists only for hosts whose OS-level namespace restrictions
    (e.g. AppArmor's ``apparmor_restrict_unprivileged_userns``) make Codex's
    bundled bwrap-style sandbox helper fail before it can execute anything —
    surfacing as ``bwrap: loopback: Failed RTM_NEWADDR: Operation not
    permitted`` for every command, regardless of --sandbox mode (read-only
    and workspace-write hit the same namespace setup as danger-full-access
    skips). An operator on such a host sets this to ``danger-full-access`` to
    defer entirely to ccdb's own outer boundary (systemd unit + per-session
    worktree) instead — the same boundary Claude Code relies on, since it has
    no OS-level sandbox of its own.
    """
    raw = os.environ.get(_CODEX_SANDBOX_OVERRIDE_ENV)
    if not raw:
        return None
    value = raw.strip()
    if value not in VALID_CODEX_SANDBOX_MODES:
        logger.warning(
            "%s=%r is not a valid Codex sandbox mode (%s); ignoring, Codex uses its own default.",
            _CODEX_SANDBOX_OVERRIDE_ENV,
            raw,
            ", ".join(sorted(VALID_CODEX_SANDBOX_MODES)),
        )
        return None
    return value


def parse_codex_line(line: str) -> StreamEvent | None:
    """Parse a single Codex JSONL line into a StreamEvent."""
    line = line.strip()
    if not line:
        return None

    try:
        data = json.loads(line)
    except json.JSONDecodeError:
        return None

    event_type = data.get("type", "")

    if event_type == "thread.started":
        return StreamEvent(
            raw=data,
            message_type=MessageType.SYSTEM,
            session_id=data.get("thread_id"),
        )

    if event_type == "turn.started":
        return StreamEvent(raw=data, message_type=MessageType.SYSTEM)

    if event_type == "turn.completed":
        usage = data.get("usage", {})
        return StreamEvent(
            raw=data,
            message_type=MessageType.SYSTEM,
            is_complete=True,
            input_tokens=usage.get("input_tokens"),
            output_tokens=usage.get("output_tokens"),
            cache_read_tokens=usage.get("cached_input_tokens"),
        )

    if event_type == "error":
        return StreamEvent(
            raw=data,
            message_type=MessageType.RESULT,
            is_complete=True,
            error=data.get("message", "Unknown error"),
        )

    item = data.get("item", {})
    item_type = item.get("type", "")

    if event_type == "item.started" and item_type == "command_execution":
        return StreamEvent(
            raw=data,
            message_type=MessageType.ASSISTANT,
            tool_use=ToolUseEvent(
                tool_id=item.get("id", ""),
                tool_name="Bash",
                tool_input={"command": item.get("command", "")},
                category=ToolCategory.COMMAND,
            ),
        )

    if event_type == "item.completed":
        if item_type == "agent_message":
            return StreamEvent(
                raw=data,
                message_type=MessageType.ASSISTANT,
                text=item.get("text", ""),
            )

        if item_type == "command_execution":
            # USER (not ASSISTANT): EventProcessor only cancels the live elapsed
            # timer and finalizes the tool embed on USER events (_on_tool_result).
            # Tagging this ASSISTANT leaves the timer running forever.
            return StreamEvent(
                raw=data,
                message_type=MessageType.USER,
                tool_result_id=item.get("id", ""),
                tool_result_content=item.get("output", ""),
            )

        if item_type == "file_changes":
            return StreamEvent(
                raw=data,
                message_type=MessageType.ASSISTANT,
                tool_use=ToolUseEvent(
                    tool_id=item.get("id", ""),
                    tool_name="Edit",
                    tool_input={"description": item.get("text", "")},
                    category=ToolCategory.EDIT,
                ),
            )

    return None


# Codex item types that arrive as a single ``item.completed`` with no preceding
# ``item.started`` (atomic tools). The EventProcessor opens a tool embed and a
# live elapsed timer for every tool_use, and only stops it when a matching tool
# result arrives. For atomic tools no result would ever come, so the timer would
# accumulate forever — we synthesize a completion to close it immediately.
_ATOMIC_ITEM_TYPES: frozenset[str] = frozenset({"file_changes"})
_MISSING_ROLLOUT_PATTERN = re.compile(r"no rollout found for thread id", re.IGNORECASE)
_RESUME_STREAM_DISCONNECT_PATTERN = re.compile(
    r"stream disconnected before completion:.*"
    r"websocket closed by server before response\.completed",
    re.IGNORECASE,
)
# Once Codex has emitted a terminal event, the turn's output is complete and the
# remaining stdout is just the CLI winding down. Draining it lets Codex release
# its thread-store writer before a queued resume starts, but a CLI that never
# closes stdout must not hold the per-thread run slot for the whole turn
# timeout, so the post-completion read is bounded separately and falls back to
# terminating the process.
POST_COMPLETION_DRAIN_SECONDS = 10.0
# Bound on the natural exit once stdout has reached EOF, for the same reason.
PROCESS_EXIT_TIMEOUT_SECONDS = 10.0
_RECOVERY_MESSAGE_LIMIT = 12
_RECOVERY_MESSAGE_CHARS = 4_000
_RECOVERY_TRANSCRIPT_CHARS = 24_000


def _atomic_tool_completion(event: StreamEvent) -> StreamEvent | None:
    """Return a synthetic tool-result event for an atomic Codex tool_use.

    Returns None for events that are not atomic tool_use events (e.g. a
    ``command_execution`` start, which has its own completion event).
    """
    if event.tool_use is None:
        return None
    item_type = event.raw.get("item", {}).get("type", "")
    if item_type not in _ATOMIC_ITEM_TYPES:
        return None
    return StreamEvent(
        raw=event.raw,
        message_type=MessageType.USER,
        tool_result_id=event.tool_use.tool_id,
        tool_result_content="",
    )


def _is_missing_rollout_error(error: str | None) -> bool:
    """Return True when Codex cannot resume because local rollout history is gone."""
    return bool(error and _MISSING_ROLLOUT_PATTERN.search(error))


def _is_resume_stream_disconnect(error: str | None) -> bool:
    """Return True for the persistent Codex Responses WebSocket failure."""
    return bool(error and _RESUME_STREAM_DISCONNECT_PATTERN.search(error))


def _find_rollout(session_id: str, env: dict[str, str]) -> Path | None:
    """Find Codex's local rollout for a validated session ID."""
    codex_home = Path(env.get("CODEX_HOME") or Path.home() / ".codex")
    sessions_dir = codex_home / "sessions"
    if not sessions_dir.is_dir():
        return None
    return next(sessions_dir.rglob(f"*-{session_id}.jsonl"), None)


def _text_transcript_from_rollout(session_id: str, env: dict[str, str]) -> str:
    """Extract bounded user/assistant text without loading image/tool payloads.

    Failed resume attempts append user messages without a matching assistant
    response. Trim that incomplete tail because the current prompt is included
    separately in the recovery request.
    """
    rollout = _find_rollout(session_id, env)
    if rollout is None:
        return ""

    messages: list[tuple[str, str]] = []
    last_assistant_index: int | None = None
    try:
        with rollout.open(encoding="utf-8") as stream:
            for line in stream:
                # Image/tool records can be several megabytes; the parser
                # rejects them before JSON parsing.
                message = codex_message_from_line(line)
                if message is None:
                    continue
                role, text = message
                messages.append((role, text[:_RECOVERY_MESSAGE_CHARS]))
                if role == "Assistant":
                    last_assistant_index = len(messages) - 1
    except OSError:
        logger.warning("Could not read Codex rollout for recovery", exc_info=True)
        return ""

    if last_assistant_index is not None:
        messages = messages[: last_assistant_index + 1]
    messages = messages[-_RECOVERY_MESSAGE_LIMIT:]
    transcript = "\n\n".join(f"{role}:\n{text}" for role, text in messages)
    return transcript[-_RECOVERY_TRANSCRIPT_CHARS:]


def _build_resume_recovery_prompt(prompt: str, session_id: str, env: dict[str, str]) -> str:
    """Build a text-only handoff when a Codex resume is permanently stuck."""
    transcript = _text_transcript_from_rollout(session_id, env)
    context = transcript or "(No prior text transcript was available.)"
    return (
        "A previous Codex session could not be resumed after exhausting its transport retries. "
        "Continue the same task in this replacement session. Use the text-only transcript below "
        "for intent, inspect the current workspace for the authoritative work state, and do not "
        "repeat completed work.\n\n"
        f"Previous text transcript:\n{context}\n\n"
        f"Current user message:\n{prompt}"
    )


class CodexRunner:
    """Manages OpenAI Codex CLI subprocess."""

    # Execution environment (claude_code_core.execution). ``None`` = deployment
    # default; ``execution_served`` records which one ran the last spawn.
    execution_mode: str | None = None
    execution_served: str | None = None
    # ``local`` reuses this runner; the environment needs to know which it is.
    _execution_backend = "codex"

    def __init__(
        self,
        command: str = "codex",
        model: str | None = None,
        permission_mode: str = "default",
        working_dir: str | None = None,
        timeout_seconds: int = 300,
        dangerously_skip_permissions: bool = False,
        allowed_tools: list[str] | None = None,
        api_port: int | None = None,
        api_secret: str | None = None,
        thread_id: int | None = None,
        append_system_prompt: str | None = None,
        images: list[ImageData] | None = None,
        effort: str | None = None,
        **_kwargs: object,
    ) -> None:
        self.command = command
        # ``model`` is optional: when falsy we omit ``--model`` so the Codex
        # CLI falls back to its own default (``model`` in ~/.codex/config.toml,
        # currently gpt-5.5). This keeps ccdb in lock-step with the console
        # default instead of pinning a version that goes stale.
        self.model = model
        # ``effort`` maps to Codex's ``model_reasoning_effort`` config value.
        # None means "defer to the CLI default" (config.toml, currently high).
        self.effort = effort
        self.permission_mode = permission_mode
        self.working_dir = working_dir
        self.timeout_seconds = timeout_seconds
        self.dangerously_skip_permissions = dangerously_skip_permissions
        self.allowed_tools = allowed_tools
        self.api_port = api_port
        self.api_secret = api_secret
        self.thread_id = thread_id
        self.append_system_prompt = append_system_prompt
        self.images = images
        # Account-pool profile this runner spawns as (CODEX_HOME). None means
        # the relay's own environment — the behaviour without a pool.
        self.account: AccountBinding | None = None
        #: ChatGPT subscription or a config.toml provider (see :mod:`.connections`).
        self.connection: Connection | None = None
        self._process: asyncio.subprocess.Process | None = None
        self._interrupt_requested = False
        self._app_server: AppServerSession | None = None
        self._unconsumed_app_messages: list[InjectedMessage] = []

    async def run(
        self,
        prompt: str,
        session_id: str | None = None,
    ) -> AsyncGenerator[StreamEvent, None]:
        """Run Codex CLI and yield stream events."""
        self._unconsumed_app_messages = []
        if self._use_app_server():
            from .codex_app_server import AppServerSession

            self._interrupt_requested = False
            self._app_server = AppServerSession(self)
            stream = self._app_server.run(prompt, session_id)
            try:
                async for event in stream:
                    yield event
            finally:
                try:
                    await stream.aclose()
                finally:
                    self._unconsumed_app_messages = list(self._app_server.outstanding.values())
                    self._app_server = None
            return
        attempt_session_id = session_id
        attempt_prompt = prompt
        retried_without_resume = False

        while True:
            self._interrupt_requested = False
            args = self._build_args(attempt_prompt, attempt_session_id)
            env = self._build_env()
            cwd = self.working_dir or os.getcwd()
            should_retry_without_resume = False
            saw_progress = False

            logger.info("Starting Codex CLI: %s (cwd=%s)", " ".join(args[:6]) + " ...", cwd)

            try:
                launch = await prepare_launch(
                    backend=self._execution_backend,
                    requested_mode=self.execution_mode,
                    argv=args,
                    env=env,
                    cwd=cwd,
                )
            except ExecutionRefusedError as exc:
                yield refusal_event(exc)
                return
            self.execution_served = launch.mode

            self._process = await asyncio.create_subprocess_exec(
                *launch.argv,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=launch.cwd,
                env=launch.env,
                limit=10 * 1024 * 1024,
            )

            logger.info("Codex CLI started: pid=%s", self._process.pid)

            if self._process.stdin is not None:
                await self._send_prompt(attempt_prompt)

            try:
                async for event in self._read_stream():
                    if (
                        attempt_session_id
                        and not retried_without_resume
                        and _is_missing_rollout_error(event.error)
                    ):
                        logger.warning(
                            "Codex resume history for session %s is missing; "
                            "starting a new session instead",
                            attempt_session_id,
                        )
                        should_retry_without_resume = True
                        retried_without_resume = True
                        break
                    if (
                        attempt_session_id
                        and not retried_without_resume
                        and not saw_progress
                        and _is_resume_stream_disconnect(event.error)
                    ):
                        logger.warning(
                            "Codex session %s could not resume after WebSocket retries; "
                            "rolling over to a text-only recovery session",
                            attempt_session_id,
                        )
                        attempt_prompt = _build_resume_recovery_prompt(
                            prompt, attempt_session_id, env
                        )
                        should_retry_without_resume = True
                        retried_without_resume = True
                        break
                    if event.text or event.tool_use is not None or event.tool_result_id:
                        saw_progress = True
                    yield event
            except TimeoutError:
                logger.warning("Codex CLI timed out after %ds", self.timeout_seconds)
                yield StreamEvent(
                    raw={},
                    message_type=MessageType.RESULT,
                    is_complete=True,
                    error=f"Timed out after {self.timeout_seconds} seconds",
                )
            finally:
                await self._cleanup()

            if should_retry_without_resume:
                attempt_session_id = None
                continue
            return

    def clone(
        self,
        model: str | None = None,
        working_dir: str | None | object = _UNSET,
        thread_id: int | None = None,
        effort: str | None | object = _UNSET,
        append_system_prompt: str | None = None,
        **_kwargs: object,
    ) -> CodexRunner:
        """Create a fresh runner with the same configuration but no active process."""
        cloned = CodexRunner(
            command=self.command,
            model=model if model is not None else self.model,
            permission_mode=self.permission_mode,
            working_dir=(
                self.working_dir if working_dir is _UNSET else working_dir  # type: ignore[arg-type]
            ),
            timeout_seconds=self.timeout_seconds,
            dangerously_skip_permissions=self.dangerously_skip_permissions,
            allowed_tools=self.allowed_tools,
            api_port=self.api_port,
            api_secret=self.api_secret,
            thread_id=thread_id if thread_id is not None else self.thread_id,
            append_system_prompt=(
                append_system_prompt
                if append_system_prompt is not None
                else self.append_system_prompt
            ),
            images=self.images,
            effort=self.effort if effort is _UNSET else effort,  # type: ignore[arg-type]
        )
        cloned.account = self.account
        cloned.connection = self.connection
        return carry_execution_mode(self, cloned)

    def _use_app_server(self) -> bool:
        # Local transport needs a separate vendor-egress measurement (decision 13).
        return (
            self._execution_backend == "codex"
            and os.environ.get("CCDB_CODEX_TRANSPORT", "exec") == "app-server"
        )

    async def inject_user_message(self, text: str, images: list[ImageData] | None = None) -> bool:
        """Use the shared live-input ownership and acknowledgement contract."""
        if self._app_server is None:
            return False
        return await self._app_server.inject_user_message(text, images)

    def unconsumed_messages(self) -> list[InjectedMessage]:
        if self._app_server is not None:
            return list(self._app_server.outstanding.values())
        return list(self._unconsumed_app_messages)

    async def interrupt(self) -> None:
        """Interrupt the subprocess with SIGINT, or the active app-server turn."""
        if self._app_server is not None:
            self._interrupt_requested = True
            try:
                if await self._app_server.interrupt():
                    return
            except (TimeoutError, ConnectionError, RuntimeError):
                logger.warning("Codex app-server interrupt failed; terminating process")
        if self._process and self._process.returncode is None:
            self._interrupt_requested = True
            if os.name == "nt":
                self._process.terminate()
            else:
                self._process.send_signal(signal.SIGINT)
            try:
                await asyncio.wait_for(self._process.wait(), timeout=10)
            except TimeoutError:
                await self.kill()

    async def kill(self) -> None:
        """Terminate the subprocess."""
        if self._process and self._process.returncode is None:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), timeout=5)
            except TimeoutError:
                self._process.kill()
                await self._process.wait()

    async def inject_tool_result(self, request_id: str, data: dict) -> None:
        """Codex CLI does not support stdin injection; this is a no-op."""
        logger.debug("inject_tool_result called on CodexRunner (no-op): %s", request_id)

    async def _send_prompt(self, prompt: str) -> None:
        """Write the initial prompt to stdin and close it.

        ``codex exec -`` and ``codex exec resume <session_id> -`` read the
        prompt from stdin. Keeping the prompt out of argv avoids OS E2BIG /
        ``Argument list too long`` failures for large Discord attachments.
        """
        assert self._process is not None and self._process.stdin is not None
        try:
            self._process.stdin.write(prompt.encode())
            await self._process.stdin.drain()
            self._process.stdin.close()
            wait_closed = getattr(self._process.stdin, "wait_closed", None)
            if wait_closed is not None:
                await wait_closed()
        except (BrokenPipeError, ConnectionResetError):
            logger.debug("Codex stdin closed before prompt write completed", exc_info=True)
        except Exception:
            logger.warning("_send_prompt: failed to write to stdin", exc_info=True)

    def _build_args(self, prompt: str, session_id: str | None) -> list[str]:
        """Build command-line arguments for codex CLI.

        Codex CLI structure (verified against v0.124):
            codex exec [OPTIONS] [PROMPT]
            codex exec resume [OPTIONS] [SESSION_ID] [PROMPT]

        Both subcommands accept --json and --model. We pass "-" as the prompt
        positional so Codex reads the actual prompt from stdin instead of argv.
        The resume positional args come AFTER any flags, with SESSION_ID before
        the stdin marker.
        """
        # Always under the `exec` subcommand. `resume` is its sub-subcommand.
        args = [self.command, "exec"]

        if not self.dangerously_skip_permissions:
            sandbox_override = _resolve_codex_sandbox_override()
            if sandbox_override:
                # `--sandbox` is a parent `exec` option; `exec resume` rejects
                # it when it appears after `resume` (exit code 2), so it must
                # be inserted before the `resume` subcommand below.
                args.extend(["--sandbox", sandbox_override])

        if session_id:
            if not re.match(r"^[a-f0-9\-]+$", session_id):
                raise ValueError(f"Invalid session_id format: {session_id!r}")
            args.append("resume")

        args.append("--json")
        # ccdb's working directories are frequently plain folders, not git
        # repos (e.g. the default CLAUDE_WORKING_DIR). Codex CLI refuses to
        # run outside a git repo unless told otherwise; Claude Code has no
        # such restriction, so this keeps the two backends interchangeable.
        args.append("--skip-git-repo-check")
        if self.model:
            args.extend(["--model", self.model])
        args.extend(codex_args(self.connection))
        if self.effort:
            if self.effort not in VALID_CODEX_EFFORTS:
                raise ValueError(
                    f"Invalid Codex effort {self.effort!r}; "
                    f"choose one of {', '.join(sorted(VALID_CODEX_EFFORTS))}"
                )
            args.extend(["-c", f"model_reasoning_effort={self.effort}"])
        if self.append_system_prompt:
            encoded_prompt = json.dumps(self.append_system_prompt, ensure_ascii=False)
            args.extend(["-c", f"developer_instructions={encoded_prompt}"])

        if self.dangerously_skip_permissions:
            args.append("--dangerously-bypass-approvals-and-sandbox")
        # `codex exec` has no interactive approval loop (no human present, and
        # ccdb cannot inject responses over stdin for Codex — see
        # inject_tool_result), and current codex-cli (verified with 0.147.0) rejects
        # `--ask-for-approval` on `exec` outright ("unexpected argument").
        # `permission_mode` therefore has no CLI lever for Codex beyond the
        # bypass flag above; Codex's own --sandbox default (or the operator
        # override resolved above) is what actually governs execution.

        # --cd is only accepted by `codex exec`, not by `codex exec resume`.
        if self.working_dir and not session_id:
            args.extend(["--cd", self.working_dir])

        # Positional args come last. For resume: SESSION_ID then stdin marker.
        if session_id:
            args.append(session_id)
        args.append("-")
        return args

    _STRIPPED_ENV_KEYS = STRIPPED_ENV_KEYS

    def _build_env(self) -> dict[str, str]:
        """Build environment variables for the subprocess."""
        env = {k: v for k, v in os.environ.items() if k not in self._STRIPPED_ENV_KEYS}
        if self.account is not None:
            env.update(self.account.env)
        if self.api_port is not None:
            env["CCDB_API_URL"] = f"http://127.0.0.1:{self.api_port}"
        if self.api_secret is not None:
            env["CCDB_API_SECRET"] = self.api_secret
        if self.thread_id is not None:
            env["DISCORD_THREAD_ID"] = str(self.thread_id)
            env["CCDB_BOARD_KEY"] = board_key(str(self.thread_id))
        return env

    def describe_api(self) -> str:
        """Return a short label for the API endpoint this runner targets."""
        env = self._build_env()
        base_url = (env.get("OPENAI_BASE_URL") or "").strip()
        if base_url:
            host = urlparse(base_url).hostname or base_url
            return f"Custom endpoint ({host})"
        return "OpenAI API (direct)"

    async def _read_stream(self) -> AsyncGenerator[StreamEvent, None]:
        """Read and parse stdout line by line."""
        if self._process is None or self._process.stdout is None:
            raise RuntimeError("Process not started")

        saw_terminal_event = False

        while True:
            read_timeout = (
                POST_COMPLETION_DRAIN_SECONDS
                if saw_terminal_event
                else (self.timeout_seconds or None)
            )
            try:
                line = await asyncio.wait_for(self._process.stdout.readline(), timeout=read_timeout)
            except TimeoutError:
                if not saw_terminal_event:
                    raise
                # The turn already reported its result; _cleanup() terminates
                # the stuck CLI rather than leaving the thread waiting.
                logger.warning(
                    "Codex CLI kept stdout open %.0fs after the terminal event; terminating",
                    POST_COMPLETION_DRAIN_SECONDS,
                )
                return
            if not line:
                break
            decoded = line.decode("utf-8", errors="replace")
            event = parse_codex_line(decoded)
            if event:
                yield event
                # ``turn.completed`` can arrive before the CLI process exits.
                # Keep draining stdout so ``wait()`` below observes the natural
                # exit and Codex releases its thread-store writer before a
                # queued resume starts.
                if event.is_complete:
                    saw_terminal_event = True
                # Atomic tools (e.g. file_changes) have no completion event of
                # their own; pair them with a synthetic result so the live
                # elapsed timer is cancelled instead of accumulating forever.
                completion = _atomic_tool_completion(event)
                if completion is not None:
                    yield completion

        if self._process.returncode is None:
            try:
                await asyncio.wait_for(self._process.wait(), timeout=PROCESS_EXIT_TIMEOUT_SECONDS)
            except TimeoutError:
                logger.warning(
                    "Codex CLI did not exit %.0fs after stdout closed; terminating",
                    PROCESS_EXIT_TIMEOUT_SECONDS,
                )
                if saw_terminal_event:
                    # Reporting a turn timeout here would contradict the result
                    # the thread already received.
                    return
                raise

        if self._process.returncode is not None and self._process.returncode > 0:
            if self._interrupt_requested:
                logger.info(
                    "Codex CLI exited with code %d after an intentional interrupt",
                    self._process.returncode,
                )
                return
            stderr_data = b""
            if self._process.stderr:
                stderr_data = await self._process.stderr.read()
            stderr_text = stderr_data.decode("utf-8", errors="replace").strip()
            logger.error(
                "Codex CLI exited with code %d: %s",
                self._process.returncode,
                stderr_text[:200],
            )
            error = f"CLI exited with code {self._process.returncode}"
            if stderr_text:
                error = f"{error}: {stderr_text[:1000]}"
            yield StreamEvent(
                raw={},
                message_type=MessageType.RESULT,
                is_complete=True,
                error=error,
            )

    async def _cleanup(self) -> None:
        """Ensure the subprocess is properly terminated."""
        await self.kill()
