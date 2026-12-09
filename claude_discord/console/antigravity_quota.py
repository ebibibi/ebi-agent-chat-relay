"""Read Antigravity's subscription usage through its own CLI."""

from __future__ import annotations

import asyncio
import json
import math
import os
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from claude_code_core.child_env import STRIPPED_ENV_KEYS
from claude_code_core.types import RateLimitInfo

#: Probes run before a pooled turn is planned, so a hung CLI must not hold it long.
REQUEST_TIMEOUT_SECONDS = 10.0


def antigravity_windows(data: dict | None) -> list[RateLimitInfo]:
    """Convert the buckets returned by ``agy usage --json`` to usage windows."""
    if not isinstance(data, dict) or data.get("status") != "SUCCESS":
        return []
    command = data.get("command")
    payload = command.get("data") if isinstance(command, dict) else None
    groups = payload.get("groups") if isinstance(payload, dict) else None
    if not isinstance(groups, list):
        return []
    windows = []
    for group in groups:
        buckets = group.get("buckets") if isinstance(group, dict) else None
        if not isinstance(buckets, list):
            continue
        for bucket in buckets:
            if not isinstance(bucket, dict):
                continue
            name = bucket.get("id")
            remaining = bucket.get("remaining_fraction")
            reset = bucket.get("reset_time")
            if (
                not isinstance(name, str)
                or not name
                or isinstance(remaining, bool)
                or not isinstance(remaining, int | float)
                or not math.isfinite(remaining)
                or not 0 <= remaining <= 1
                or not isinstance(reset, str)
            ):
                continue
            try:
                resets_at = int(datetime.fromisoformat(reset.replace("Z", "+00:00")).timestamp())
            except (ValueError, OverflowError, OSError):
                continue
            used = 1.0 - remaining
            windows.append(
                RateLimitInfo(name, "rejected" if used >= 1 else "allowed", used, resets_at)
            )
    return windows


def _probe_env(home: Path | None) -> dict[str, str]:
    """The relay's environment without its own secrets, in the selected HOME."""
    env = {k: v for k, v in os.environ.items() if k not in STRIPPED_ENV_KEYS}
    if home is not None:
        env["HOME"] = str(home)
    return env


async def fetch_antigravity_quota(command: str, *, home: Path | None = None) -> dict | None:
    """Read usage in the selected HOME; return None on an unsuccessful probe."""
    proc = await asyncio.create_subprocess_exec(
        command,
        "usage",
        "--json",
        env=_probe_env(home),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(), REQUEST_TIMEOUT_SECONDS)
    except (TimeoutError, asyncio.CancelledError):
        # The child can exit before cleanup gets to signal it.
        with suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()
        raise
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(stdout)
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) and data.get("status") == "SUCCESS" else None
