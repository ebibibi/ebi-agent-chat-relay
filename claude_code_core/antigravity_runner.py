"""Google Antigravity CLI (``agy``) runner.

Spawns ``agy --print`` with NDJSON in and out as an async subprocess and yields
StreamEvent objects, providing the same interface as ClaudeRunner and PiRunner.

Measured against agy 1.3.5 rather than read off documentation:

* The prompt goes over **stdin** as one ``--input-format stream-json`` message
  (``{"event": "user", "message": {"content": ...}}``). Plain piped text is
  not read, and putting the prompt in argv would expose it to flag parsing and
  to the per-argument size limit.
* ``--conversation <id>`` resumes a conversation stored in the selected HOME.
  An unknown id fails with a non-zero exit status.
* ``result.usage`` is the **conversation's** running total. A resumed turn
  reports every earlier turn again, so per-turn usage is rebuilt from the
  ``agent_response`` steps of this run.
* In headless mode a tool that needs approval is **auto-denied**, and the turn
  still ends ``status: "SUCCESS"`` with ``denied_actions`` and, typically, an
  empty ``response``. Rendered naively that is a successful empty answer.

Permissions: ``dangerously_skip_permissions`` (or ``bypassPermissions``) maps
to ``--dangerously-skip-permissions``; ``acceptEdits``/``plan``/``auto`` map to
``--mode``. Without the skip flag agy fails closed (auto-deny), so unlike pi
no separate opt-in is needed to spawn it. agy has no tool allowlist flag, so a
configured ``allowed_tools`` cannot be enforced whenever agy may approve tools
on its own (skipped permissions, ``acceptEdits``, ``auto``); the runner refuses
that combination instead of silently exceeding the list. Only agy's default
(auto-deny) and ``plan`` run with an allowlist.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from collections.abc import AsyncGenerator
from typing import Any

from .cli_process import _UNSET, SinglePromptProcess, TurnUsage
from .execution import ExecutionRefusedError, carry_execution_mode, prepare_launch, refusal_event
from .privacy import anonymization_refusal
from .types import TOOL_CATEGORIES, ImageData, MessageType, StreamEvent, ToolCategory, ToolUseEvent

logger = logging.getLogger(__name__)


BACKEND_NAME = "antigravity"

# ``agy --effort`` (agy 1.3.5).
VALID_AGY_EFFORTS: frozenset[str] = frozenset({"low", "medium", "high", "xhigh", "max"})

# ccdb permission_mode -> ``agy --mode``. Anything else leaves agy's default
# (request-review, which auto-denies in headless mode).
_MODE_MAP: dict[str, str] = {"acceptEdits": "accept-edits", "plan": "plan", "auto": "auto"}

# Modes in which agy approves nothing on its own, so a ccdb tool allowlist cannot
# be exceeded: agy's default (headless auto-deny) and plan. Every other mapping
# (skip-permissions, accept-edits, auto) lets agy approve tools by itself.
_ALLOWLIST_SAFE_MODES: frozenset[str] = frozenset({"default", "plan"})

ALLOWLIST_REFUSAL = (
    "The antigravity backend cannot enforce CCDB_ALLOWED_TOOLS: agy has no tool allowlist, "
    "and with permissions skipped or permission mode acceptEdits/auto it approves tools on "
    "its own. Unset CCDB_ALLOWED_TOOLS, use permission mode default or plan without "
    "CCDB_DANGEROUSLY_SKIP_PERMISSIONS, or use another backend."
)

# agy tool names -> the names ccdb renders and categorises. Only ``run_command``
# was recorded; the rest follow agy's tool list and only affect the embed label.
_TOOL_NAME_MAP: dict[str, str] = {
    "run_command": "Bash",
    "view_file": "Read",
    "write_to_file": "Write",
    "replace_file_content": "Edit",
    "multi_replace_file_content": "Edit",
    "grep_search": "Grep",
    "find_by_name": "Glob",
    "list_dir": "LS",
    "search_web": "WebSearch",
    "read_url_content": "WebFetch",
    "ask_question": "AskUserQuestion",
}
# agy's PascalCase parameters -> the keys ToolUseEvent.display_name reads.
_TOOL_ARG_ALIASES: dict[str, str] = {
    "CommandLine": "command",
    "AbsolutePath": "file_path",
    "TargetFile": "file_path",
    "Query": "query",
    "Url": "url",
}

_SESSION_ID_RE = re.compile(r"^[0-9a-fA-F-]+$")
# Model ids are things like ``claude-opus-4-6-thinking``; never flag-shaped.
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")

POST_COMPLETION_DRAIN_SECONDS = 10.0
PROCESS_EXIT_TIMEOUT_SECONDS = 10.0
# The result is held back this long at most: a child of agy may keep stderr open.
STDERR_WARNING_SECONDS = 2.0
MAX_WARNING_CHARS = 1000


def _denial_text(denied: list[Any], warnings: str = "") -> str:
    names = ", ".join(
        str(d.get("display_name") or d.get("action") or "?") for d in denied if isinstance(d, dict)
    )
    # agy explains a silent fallback (e.g. "--mode auto is not available") only on stderr.
    prefix = f"{warnings}\n" if warnings else ""
    return (
        f"{prefix}agy denied {names or 'a tool'}: headless mode cannot ask for approval. "
        "Set CCDB_DANGEROUSLY_SKIP_PERMISSIONS=true for this deployment, or add an allow "
        "rule under permissions.allow in agy's settings.json."
    )


def _reports_denial(line: str) -> bool:
    """True for a ``result`` line that lists ``denied_actions``."""
    try:
        data = json.loads(line)
    except json.JSONDecodeError:
        return False
    result = (
        data.get("result") if isinstance(data, dict) and data.get("event") == "result" else None
    )
    return isinstance(result, dict) and bool(result.get("denied_actions"))


class AntigravityStreamParser:
    """Turns ``agy --output-format stream-json`` lines into StreamEvents.

    Stateful: agent text arrives as deltas per step, and per-turn usage has to
    be summed from the steps because the final ``result`` reports the whole
    conversation.
    """

    def __init__(self) -> None:
        self._text: dict[int, str] = {}
        self._tools_started: set[int] = set()
        self._session_id: str | None = None
        self._usage = TurnUsage()
        self.saw_result = False
        # ``warning:`` lines from agy's stderr, attached to a denial notice.
        self.stderr_warnings = ""

    def feed(self, line: str) -> list[StreamEvent]:
        line = line.strip()
        if not line:
            return []
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return []
        if not isinstance(data, dict):
            return []
        kind = data.get("event")
        if kind == "init":
            self._session_id = data.get("conversation_id") or None
            return [
                StreamEvent(raw=data, message_type=MessageType.SYSTEM, session_id=self._session_id)
            ]
        if kind == "step_update":
            return self._step(data, data.get("step_update") or {})
        if kind == "result":
            return self._result(data, data.get("result") or {})
        return []

    def _step(self, raw: dict, step: dict) -> list[StreamEvent]:
        index = step.get("step_index", -1)
        step_type = step.get("step_type")
        done = step.get("state") == "DONE"
        if step_type == "agent_response":
            text = self._text.get(index, "") + (step.get("text_delta") or "")
            self._text[index] = text
            if not done:
                if not text.strip():
                    return []
                return [
                    StreamEvent(
                        raw=raw, message_type=MessageType.ASSISTANT, text=text, is_partial=True
                    )
                ]
            usage = step.get("usage") or {}
            event = StreamEvent(
                raw=raw,
                message_type=MessageType.ASSISTANT,
                text=text.rstrip() or None,
                input_tokens=usage.get("input_tokens"),
                output_tokens=usage.get("output_tokens"),
                cache_read_tokens=usage.get("cache_read_tokens"),
            )
            self._usage.add(event)
            return [event]
        if step_type == "tool":
            info = step.get("tool_info") or {}
            tool_id = f"{step.get('conversation_id', '')}:{index}"
            events: list[StreamEvent] = []
            if index not in self._tools_started:
                self._tools_started.add(index)
                raw_name = info.get("name") or step.get("tool_name") or ""
                name = _TOOL_NAME_MAP.get(raw_name, raw_name)
                params = info.get("parameters") or {}
                events.append(
                    StreamEvent(
                        raw=raw,
                        message_type=MessageType.ASSISTANT,
                        tool_use=ToolUseEvent(
                            tool_id=tool_id,
                            tool_name=name,
                            tool_input={
                                _TOOL_ARG_ALIASES.get(str(k), str(k)): v for k, v in params.items()
                            },
                            category=TOOL_CATEGORIES.get(name, ToolCategory.OTHER),
                        ),
                    )
                )
            if done:
                output = info.get("output")
                # USER: EventProcessor stops the tool embed's timer on USER events.
                events.append(
                    StreamEvent(
                        raw=raw,
                        message_type=MessageType.USER,
                        tool_result_id=tool_id,
                        tool_result_content=output if isinstance(output, str) else "",
                    )
                )
            return events
        return []

    def _result(self, raw: dict, result: dict) -> list[StreamEvent]:
        self.saw_result = True
        # The result's own usage includes previous turns on resume.
        terminal = StreamEvent(
            raw=raw,
            message_type=MessageType.RESULT,
            is_complete=True,
            session_id=result.get("conversation_id") or self._session_id,
        )
        events: list[StreamEvent] = []
        if result.get("status") != "SUCCESS":
            error = result.get("error") or f"agy ended with status {result.get('status')!r}"
            terminal.error = str(error)
        else:
            terminal.text = (result.get("response") or "").rstrip() or None
            denied = result.get("denied_actions") or []
            if denied:
                warning = _denial_text(denied, self.stderr_warnings)
                if terminal.text:
                    # SYSTEM text without a session_id renders as a warning notice.
                    events.append(
                        StreamEvent(raw={}, message_type=MessageType.SYSTEM, text=warning)
                    )
                else:
                    terminal.error = warning
        events.append(self._usage.with_totals(terminal))
        return events


class AntigravityRunner(SinglePromptProcess):
    """Manages one ``agy --print`` subprocess per turn."""

    _log = logger
    _drain_warning = "agy kept stdout open after its result; terminating"
    _exit_warning = "agy did not exit after stdout closed; terminating"

    def __init__(
        self,
        command: str = "agy",
        model: str | None = None,
        permission_mode: str = "default",
        working_dir: str | None = None,
        timeout_seconds: int = 300,
        dangerously_skip_permissions: bool = False,
        allowed_tools: list[str] | None = None,
        api_port: int | None = None,
        api_secret: str | None = None,
        thread_id: int | None = None,
        images: list[ImageData] | None = None,
        effort: str | None = None,
        **_kwargs: object,
    ) -> None:
        super().__init__()
        self.command = command
        # ``None`` omits --model so agy uses its own configured default.
        self.model = model
        self.effort = effort
        self.permission_mode = permission_mode
        self.working_dir = working_dir
        self.timeout_seconds = timeout_seconds
        self.dangerously_skip_permissions = dangerously_skip_permissions
        self.allowed_tools = allowed_tools
        self.api_port = api_port
        self.api_secret = api_secret
        self.thread_id = thread_id
        self.images = images
        self.account = None

    def _skips_permissions(self) -> bool:
        return self.dangerously_skip_permissions or self.permission_mode == "bypassPermissions"

    def _self_approves(self) -> bool:
        """True when agy may approve a tool without asking (the allowlist would not hold).

        Unknown modes count as self-approving: refusing is the safe direction.
        """
        return self._skips_permissions() or self.permission_mode not in _ALLOWLIST_SAFE_MODES

    async def run(
        self, prompt: str, session_id: str | None = None
    ) -> AsyncGenerator[StreamEvent, None]:
        """Run agy for one turn and yield stream events."""
        if refused := anonymization_refusal(self, BACKEND_NAME):
            yield refused
            return
        if self.allowed_tools and self._self_approves():
            yield StreamEvent(
                raw={}, message_type=MessageType.RESULT, is_complete=True, error=ALLOWLIST_REFUSAL
            )
            return

        self._interrupt_requested = False
        args = self._build_args(session_id)
        env = self._build_env()
        cwd = self.working_dir or os.getcwd()
        logger.info("Starting agy CLI: %s (cwd=%s)", " ".join(args[:8]) + " ...", cwd)

        try:
            launch = await prepare_launch(
                backend=BACKEND_NAME,
                requested_mode=self.execution_mode,
                argv=args,
                env=env,
                cwd=cwd,
            )
        except ExecutionRefusedError as exc:
            yield refusal_event(exc)
            return
        message = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
        await self._start(launch, message)

        try:
            async for event in self._read_stream():
                yield event
        except TimeoutError:
            logger.warning("agy CLI timed out after %ds", self.timeout_seconds)
            yield self._timeout_event()
        finally:
            await self._cleanup()

    def clone(
        self,
        model: str | None = None,
        working_dir: str | None | object = _UNSET,
        thread_id: int | None = None,
        effort: str | None | object = _UNSET,
        **_kwargs: object,
    ) -> AntigravityRunner:
        """Create a fresh runner with the same configuration but no process."""
        cloned = AntigravityRunner(
            **self._clone_options(model, working_dir, thread_id, effort),
        )
        cloned.account = self.account
        return carry_execution_mode(self, cloned)

    async def inject_tool_result(self, request_id: str, data: dict) -> None:
        """agy's print mode has no channel for answering a tool; no-op."""
        logger.debug("inject_tool_result called on AntigravityRunner (no-op): %s", request_id)

    def _build_args(self, session_id: str | None) -> list[str]:
        """Build argv. ``--print ""`` selects print mode; the prompt comes over stdin."""
        args = [
            self.command,
            "--print",
            "",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
        ]
        if session_id:
            if not _SESSION_ID_RE.match(session_id):
                raise ValueError(f"Invalid session_id format: {session_id!r}")
            args.extend(["--conversation", session_id])
        if self.model:
            if not _MODEL_RE.match(self.model):
                raise ValueError(f"Invalid agy model id: {self.model!r}")
            args.extend(["--model", self.model])
        if self.effort:
            if self.effort not in VALID_AGY_EFFORTS:
                raise ValueError(
                    f"Invalid agy effort {self.effort!r}; "
                    f"choose one of {', '.join(sorted(VALID_AGY_EFFORTS))}"
                )
            args.extend(["--effort", self.effort])
        if self._skips_permissions():
            args.append("--dangerously-skip-permissions")
        elif self.permission_mode in _MODE_MAP:
            args.extend(["--mode", _MODE_MAP[self.permission_mode]])
        return args

    def _build_env(self) -> dict[str, str]:
        """Build environment variables for the subprocess."""
        return self._turn_env(self.account)

    def describe_api(self) -> str:
        """Return a short label for the endpoint this runner targets."""
        return "Antigravity (agy)"

    async def _stderr_warnings(self) -> str:
        """Collect agy's ``warning:`` lines; agy exits right after the result line."""
        stderr = self._process.stderr if self._process else None
        if stderr is None:
            return ""
        found: list[str] = []

        async def collect() -> None:
            while raw := await stderr.readline():
                line = raw.decode("utf-8", "replace").strip()
                if line.startswith("warning:"):
                    found.append(line)

        try:
            await asyncio.wait_for(collect(), timeout=STDERR_WARNING_SECONDS)
        except TimeoutError:
            logger.debug("agy kept stderr open after its result")
        warnings = "\n".join(found)[:MAX_WARNING_CHARS]
        if warnings:
            logger.warning("agy: %s", warnings)
        return warnings

    async def _read_stream(self) -> AsyncGenerator[StreamEvent, None]:
        """Read and parse stdout until the ``result`` event and process exit."""
        parser = AntigravityStreamParser()

        while True:
            line = await self._read_line(
                parser.saw_result,
                drain_seconds=POST_COMPLETION_DRAIN_SECONDS,
                exit_seconds=PROCESS_EXIT_TIMEOUT_SECONDS,
            )
            if line is None:
                return
            if not line:
                break
            if _reports_denial(line):
                parser.stderr_warnings = await self._stderr_warnings()
            for event in parser.feed(line):
                yield event

        if parser.saw_result or self._interrupt_requested:
            return

        yield await self._exit_error(
            "agy ended without a result (code=%s): %s",
            "agy exited with code {code} before completing the turn",
        )
