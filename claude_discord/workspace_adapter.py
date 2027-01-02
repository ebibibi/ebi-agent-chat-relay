"""Optional Workspace consumer: runs one trusted plugin's delivery. No shell input.

Here the administrator names the plugin at startup. ``console/note_filing.py`` finds an installed
one and lets the owner switch it on; both run it through :func:`consumer`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

logger = logging.getLogger(__name__)
#: The routine an administrator's startup setting registers.
CONFIGURED_ID = "workspace-delivery"
TIMING: dict[str, Any] = {"interval_seconds": 60, "timeout_seconds": 300, "retries": 0}
Handler = Callable[[], Awaitable[Literal["success", "pending", "failed"]]]
DRAIN_SECONDS = 290  # Leave cancellation cleanup time before the routine deadline.


async def run(env: dict[str, str], cwd: Path, *argv: str) -> tuple[int, bytes]:
    proc = await asyncio.create_subprocess_exec(
        *argv,
        env=env,
        cwd=cwd,
        start_new_session=True,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        output, _ = await proc.communicate()
    except asyncio.CancelledError:
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        await proc.wait()
        raise
    return await proc.wait(), output


async def _requests(env: dict[str, str], vault: Path) -> set[bytes]:
    rc, raw = await run(
        env,
        vault,
        "git",
        "for-each-ref",
        "--format=%(refname)",
        "refs/vault-ready/",
        "refs/ebi-workspace/review/",
    )
    if rc:
        raise OSError("Cannot inspect delivery requests")
    return set(raw.splitlines())


def _entrypoint(plugin: Path, vault: Path) -> Path:
    if os.name != "posix" or not plugin.is_absolute() or not vault.is_absolute():
        raise ValueError("Invalid delivery configuration")
    script = (plugin / "scripts/deliver.sh").resolve(strict=True)
    if not script.is_relative_to(plugin.resolve()) or script.is_relative_to(vault.resolve()):
        raise ValueError("Invalid delivery configuration")
    if not (vault / ".git").is_dir() or not script.is_file():
        raise ValueError("Invalid delivery configuration")
    return script


async def legacy_requests(env: dict[str, str], vault: Path) -> bool:
    """Whether notes queued the earlier way wait for the service that owns them."""
    return any(ref.startswith(b"refs/vault-ready/") for ref in await _requests(env, vault))


async def _drain(plugin: Path, vault: Path, *command: str) -> str:
    env = {**environment(vault), "EBI_WORKSPACE_DELIVERY": "consumer"}
    script = _entrypoint(plugin, vault)
    before = await _requests(env, vault)
    if any(ref.startswith(b"refs/vault-ready/") for ref in before):
        return "stopped"
    code, raw = await run(env, plugin, "bash", str(script), *command)
    data = json.loads(raw)
    status = data.get("status") if isinstance(data, dict) else None
    if code == 0 and status == "drained":
        return "drained"
    if code != 1:
        return "unavailable"
    if status == "disabled":
        return "stopped"
    if status in ("conflict", "conflict_marker", "duplicate", "review_required"):
        return "conflict"
    if status == "pending":
        # The plugin aggregates retryable and review-only requests in one result.
        added = await _requests(env, vault) - before
        if any(ref.startswith(b"refs/ebi-workspace/review/") for ref in added):
            return "conflict"
        return "pending"
    if status in ("busy", "retry", "dirty_target", "staged_changes", "operation_pending"):
        return "pending"
    return "unavailable"


def environment(vault: Path) -> dict[str, str]:
    """What the plugin sees: no relay secret and no conversation."""
    env = {k: os.environ[k] for k in ("HOME", "PATH", "EBI_WORKSPACE_BRANCH") if k in os.environ}
    return {
        **env,
        "EBI_WORKSPACE_NOTES_FOLDER": str(vault),
        "PYTHONNOUSERSITE": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }


@dataclass(frozen=True)
class Pass:
    """One filing pass: whose plugin, which notes folder, and what the plugin is told to do."""

    plugin: Path
    vault: Path
    command: tuple[str, ...] = ("drain",)


def consumer(locate: Callable[[], Awaitable[Pass | None]]) -> Handler:
    """The routine's handler. *locate* gives each run its pass, or None when there is no usable
    plugin at the moment, which is not a failure."""
    previous = None

    async def deliver() -> Literal["success", "pending", "failed"]:
        nonlocal previous
        try:
            async with asyncio.timeout(DRAIN_SECONDS):
                found = await locate()
                state = (
                    await _drain(found.plugin, found.vault, *found.command) if found else "stopped"
                )
        except (OSError, ValueError, RuntimeError):
            state = "unavailable"
        if state != previous:
            log = logger.info if state == "drained" else logger.warning
            log("Workspace delivery: %s", state)
            previous = state
        if state == "unavailable":
            return "failed"
        return "success" if state == "drained" else "pending"

    return deliver


def register_workspace_delivery(register: Callable[..., None]) -> None:
    """Capture trusted startup configuration. External owners get no Run button."""
    if os.getenv("CCDB_WORKSPACE_CONSUMER") != "console":
        return
    plugin = Path(os.getenv("CCDB_WORKSPACE_PLUGIN_ROOT", ""))
    vault = Path(os.getenv("EBI_WORKSPACE_NOTES_FOLDER", ""))
    try:
        _entrypoint(plugin, vault)
    except (OSError, RuntimeError, ValueError):
        logger.warning("Workspace delivery: unavailable at startup, skipping registration")
        return

    async def configured() -> Pass:
        return Pass(plugin, vault)

    register(CONFIGURED_ID, consumer(configured), name="Workspace delivery", enabled=True, **TIMING)
