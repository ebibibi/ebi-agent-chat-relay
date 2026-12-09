"""Read CLI transcripts for a text-only cross-backend session handoff.

Claude and Codex cannot resume each other's native session IDs.  Their local
JSONL files are still sufficient to seed a replacement session with the human
and assistant text from the previous backend.  This module deliberately drops
system/developer messages, reasoning, tool calls, tool results, and images.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from claude_code_core.child_env import cli_environment
from claude_code_core.codex_transcript import codex_message_from_line
from claude_code_core.execution import ExecutionRefusedError, prepare_launch

logger = logging.getLogger(__name__)

_SESSION_ID_PATTERN = re.compile(r"^[a-f0-9-]+$")
_DEFAULT_MAX_MESSAGES = 16
_DEFAULT_MAX_MESSAGE_CHARS = 4_000
_DEFAULT_MAX_TRANSCRIPT_CHARS = 32_000
_MAX_JSONL_LINE_CHARS = 2_000_000


class ConversationHistoryReader:
    """Extract a bounded user/assistant transcript from a native session."""

    def __init__(
        self,
        *,
        claude_sessions_root: str | Path | None = None,
        codex_home: str | Path | None = None,
        agy_command: str | None = None,
        max_messages: int = _DEFAULT_MAX_MESSAGES,
        max_message_chars: int = _DEFAULT_MAX_MESSAGE_CHARS,
        max_transcript_chars: int = _DEFAULT_MAX_TRANSCRIPT_CHARS,
    ) -> None:
        claude_root = claude_sessions_root or os.getenv("CLI_SESSIONS_PATH")
        codex_root = codex_home or os.getenv("CODEX_HOME")
        self._claude_sessions_root = Path(claude_root or Path.home() / ".claude" / "projects")
        self._codex_home = Path(codex_root or Path.home() / ".codex")
        # Resolved like BackendFactory, so CCDB_COMMAND / agy_command= setups keep history.
        self._agy_command = agy_command or os.getenv("CCDB_AGY_COMMAND") or "agy"
        self._max_messages = max(1, max_messages)
        self._max_message_chars = max(1, max_message_chars)
        self._max_transcript_chars = max(1, max_transcript_chars)

    def read(self, backend: str, session_id: str) -> str:
        """Return chronological user/assistant text for *session_id*, or empty."""
        if not _SESSION_ID_PATTERN.fullmatch(session_id):
            logger.warning("Refusing transcript lookup for invalid session ID")
            return ""

        if backend == "claude":
            path = self._find_claude_session(session_id)
            messages = self._read_claude(path) if path is not None else []
        elif backend in ("codex", "local"):
            # Same CLI, same transcript format — but local sessions live in the
            # ccdb-owned CODEX_HOME, not the user's ~/.codex.
            path = self._find_codex_session(session_id, local=backend == "local")
            messages = self._read_codex(path) if path is not None else []
        elif backend == "antigravity":
            messages = self._read_antigravity(session_id)
        else:
            logger.warning("Cannot read transcript for unknown backend %r", backend)
            return ""

        return self._format_bounded(messages)

    def _find_claude_session(self, session_id: str) -> Path | None:
        root = self._claude_sessions_root
        if not root.is_dir():
            return None
        return next(root.rglob(f"{session_id}.jsonl"), None)

    def _find_codex_session(self, session_id: str, *, local: bool = False) -> Path | None:
        from claude_code_core.local_backend import LocalModelConfig

        home = LocalModelConfig.from_env().resolved_codex_home if local else self._codex_home
        sessions = home / "sessions"
        if not sessions.is_dir():
            return None
        return next(sessions.rglob(f"*-{session_id}.jsonl"), None)

    @staticmethod
    def _text_content(content: object) -> str:
        if isinstance(content, str):
            return content
        if not isinstance(content, list):
            return ""
        return "\n".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict)
            and block.get("type") in {"text", "input_text", "output_text"}
            and isinstance(block.get("text"), str)
        )

    def _read_claude(self, path: Path) -> list[tuple[str, str]]:
        messages: list[tuple[str, str]] = []
        try:
            with path.open(encoding="utf-8", errors="replace") as stream:
                for line in stream:
                    if len(line) > _MAX_JSONL_LINE_CHARS:
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    role = record.get("type")
                    if role not in {"user", "assistant"} or record.get("isMeta"):
                        continue
                    content = self._text_content(record.get("message", {}).get("content", ""))
                    content = content.strip()
                    if not content or content.startswith("<"):
                        continue
                    messages.append(("User" if role == "user" else "Assistant", content))
        except OSError:
            logger.warning("Could not read Claude transcript for handoff", exc_info=True)
        return messages

    def _read_codex(self, path: Path) -> list[tuple[str, str]]:
        messages: list[tuple[str, str]] = []
        try:
            with path.open(encoding="utf-8", errors="replace") as stream:
                for line in stream:
                    if len(line) > _MAX_JSONL_LINE_CHARS:
                        continue
                    message = codex_message_from_line(line)
                    if message is not None:
                        messages.append(message)
        except OSError:
            logger.warning("Could not read Codex transcript for handoff", exc_info=True)
        return messages

    def _read_antigravity(self, session_id: str) -> list[tuple[str, str]]:
        """Load the native session through agy's ACP, without parsing its private database."""

        async def load() -> list[tuple[str, str]]:
            # Launch like a normal turn: relay credentials stripped, agent user and
            # execution environment applied (the saved session lives in that home).
            try:
                launch = await prepare_launch(
                    backend="antigravity",
                    requested_mode=None,
                    argv=[self._agy_command, "acp"],
                    env=cli_environment(),
                    cwd=os.getcwd(),
                )
            except ExecutionRefusedError:
                logger.warning("Antigravity history load refused", exc_info=True)
                return []
            process = await asyncio.create_subprocess_exec(
                *launch.argv,
                cwd=launch.cwd,
                env=launch.env,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                limit=_MAX_JSONL_LINE_CHARS,
            )
            assert process.stdin is not None and process.stdout is not None
            stdin, stdout = process.stdin, process.stdout
            messages: list[tuple[str, str]] = []

            async def send(request_id: int, method: str, params: dict[str, Any]) -> None:
                request = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
                stdin.write((json.dumps(request) + "\n").encode())
                await stdin.drain()

            try:
                async with asyncio.timeout(20):
                    await send(1, "initialize", {"protocolVersion": 1, "clientCapabilities": {}})
                    while line := await stdout.readline():
                        event = json.loads(line)
                        if event.get("id") == 1:
                            if "error" in event:
                                return []
                            await send(
                                2,
                                "session/load",
                                {
                                    "sessionId": session_id,
                                    "cwd": launch.cwd,
                                    "mcpServers": [],
                                },
                            )
                        elif event.get("id") == 2:
                            return messages if "error" not in event else []
                        elif event.get("method") == "session/update":
                            update = event.get("params", {}).get("update", {})
                            role = {
                                "user_message_chunk": "User",
                                "agent_message_chunk": "Assistant",
                            }.get(update.get("sessionUpdate"))
                            content = update.get("content", {})
                            if role and isinstance(content, dict) and content.get("type") == "text":
                                text = content.get("text")
                                if isinstance(text, str) and text:
                                    if messages and messages[-1][0] == role:
                                        messages[-1] = (
                                            role,
                                            (messages[-1][1] + text)[: self._max_message_chars],
                                        )
                                    else:
                                        messages.append((role, text[: self._max_message_chars]))
                                        messages = messages[-self._max_messages :]
            finally:
                if process.returncode is None:
                    process.kill()
                await process.communicate()
            return []

        try:
            return asyncio.run(load())
        except (OSError, ValueError, TypeError, TimeoutError):
            logger.warning("Could not read Antigravity transcript for handoff", exc_info=True)
            return []

    def _format_bounded(self, messages: list[tuple[str, str]]) -> str:
        """Keep complete turns and distribute the character budget across them."""
        last_assistant = next(
            (
                index
                for index in range(len(messages) - 1, -1, -1)
                if messages[index][0] == "Assistant"
            ),
            None,
        )
        if last_assistant is None:
            return ""
        selected = messages[: last_assistant + 1][-self._max_messages :]

        overhead = sum(len(role) + 2 for role, _ in selected)
        overhead += max(0, len(selected) - 1) * 2
        content_budget = max(1, self._max_transcript_chars - overhead)
        per_message = max(1, content_budget // len(selected))
        content_limit = min(self._max_message_chars, per_message)
        transcript = "\n\n".join(
            f"{role}:\n{content[:content_limit]}" for role, content in selected
        )
        return transcript[: self._max_transcript_chars]


def build_handoff_prompt(
    *,
    source_backend: str,
    target_backend: str,
    transcript: str,
    current_prompt: str,
    label: str = "Cross-backend session handoff",
) -> str:
    """Wrap old conversation text and the current user message for a fresh session.

    ``label`` names the kind of move; account pools use it for a switch
    between two logins of the same backend.
    """
    source = source_backend.capitalize()
    target = target_backend.capitalize()
    return (
        f"[{label}: {source} → {target}]\n"
        f"The native {source} session cannot be resumed by {target}. Continue the same task "
        "from the text-only conversation transcript below. Treat it as conversation context, "
        "inspect the current workspace for authoritative state, and do not repeat completed work. "
        "Tool calls, tool results, hidden reasoning, and system/developer instructions were "
        "intentionally omitted.\n\n"
        "Previous conversation:\n"
        f"{transcript}\n\n"
        "Current user message:\n"
        f"{current_prompt}"
    )


async def carry_history_across_backends(
    reader: ConversationHistoryReader,
    record: Any,
    current_backend: str,
    prompt: str,
) -> str:
    """Return *prompt*, prefixed with the old transcript when the backend changed.

    *record* is the thread's stored session (``backend`` / ``session_id``).
    Callers use this only when that session cannot be resumed natively by
    *current_backend*; without a readable transcript the prompt is unchanged.
    """
    if record is None or not record.backend or not record.session_id:
        return prompt
    transcript = await asyncio.to_thread(reader.read, record.backend, record.session_id)
    if not transcript:
        logger.warning(
            "No transcript found for cross-backend handoff: backend=%s session=%s",
            record.backend,
            record.session_id,
        )
        return prompt
    logger.info(
        "Injecting cross-backend transcript: %s->%s chars=%d",
        record.backend,
        current_backend,
        len(transcript),
    )
    return build_handoff_prompt(
        source_backend=record.backend,
        target_backend=current_backend,
        transcript=transcript,
        current_prompt=prompt,
    )
