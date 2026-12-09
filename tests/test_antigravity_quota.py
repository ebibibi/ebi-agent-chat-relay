"""Antigravity CLI usage is shown in the console and shared by account pools."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from claude_discord.console import antigravity_quota
from claude_discord.console.antigravity_quota import antigravity_windows
from claude_discord.console.usage import UsageReader

NOW = 1_800_000_000.0
RESET = "2028-01-15T08:00:00Z"


def _payload(remaining=0.84):
    return {
        "conversation_id": "",
        "status": "SUCCESS",
        "response": "...",
        "command": {
            "name": "usage",
            "data": {
                "groups": [
                    {
                        "name": "Gemini Models",
                        "buckets": [
                            {
                                "id": "gemini-weekly",
                                "name": "Weekly Limit Remaining",
                                "window": "weekly",
                                "remaining_fraction": remaining,
                                "reset_time": RESET,
                            }
                        ],
                    }
                ]
            },
        },
    }


def test_weekly_usage_and_exhaustion():
    [window] = antigravity_windows(_payload())
    assert window.rate_limit_type == "gemini-weekly"
    assert window.utilization == pytest.approx(0.16)
    assert window.status == "allowed"
    assert antigravity_windows(_payload(0))[0].status == "rejected"


def test_garbage_yields_no_windows():
    assert antigravity_windows(None) == []
    assert antigravity_windows({"status": "ERROR"}) == []
    for remaining in (True, None, float("nan"), -1, 2):
        assert antigravity_windows(_payload(remaining)) == []
    data = _payload()
    data["command"]["data"]["groups"][0]["buckets"][0]["reset_time"] = "bad"
    assert antigravity_windows(data) == []


async def test_reader_shows_weekly_usage_and_caches_it():
    fetch = AsyncMock(return_value=_payload())
    reader = UsageReader(agy_command="agy", fetch_antigravity=fetch, clock=lambda: NOW)
    [row] = (await reader.read())["backends"]
    assert row["backend"] == "antigravity"
    assert row["windows"][0]["type"] == "gemini-weekly"
    assert row["windows"][0]["utilization"] == 0.16
    await reader.read()
    fetch.assert_awaited_once_with("agy")


async def test_failed_probe_is_shown_not_raised():
    reader = UsageReader(
        agy_command="agy", fetch_antigravity=AsyncMock(side_effect=OSError("offline"))
    )
    [row] = (await reader.read())["backends"]
    assert (row["error"], row["windows"]) == ("unavailable", [])


async def test_cli_uses_profile_home_and_rejects_failed_responses(tmp_path):
    executable = tmp_path / "agy"
    executable.write_text(
        "#!/usr/bin/env python3\nimport json, os, sys\n"
        "assert sys.argv[1:] == ['usage', '--json']\n"
        "assert os.environ['HOME'] == " + repr(str(tmp_path)) + "\n"
        "print(" + repr(json.dumps(_payload())) + ")\n"
    )
    executable.chmod(0o700)
    assert (
        await antigravity_quota.fetch_antigravity_quota(str(executable), home=tmp_path)
        == _payload()
    )
    executable.write_text("#!/bin/sh\necho invalid\nexit 1\n")
    assert await antigravity_quota.fetch_antigravity_quota(str(executable), home=tmp_path) is None
    executable.write_text("#!/bin/sh\necho invalid\n")
    assert await antigravity_quota.fetch_antigravity_quota(str(executable), home=tmp_path) is None


async def test_timeout_kills_child():
    proc = MagicMock()
    proc.communicate = AsyncMock(side_effect=TimeoutError)
    proc.wait = AsyncMock()
    with (
        patch.object(
            antigravity_quota.asyncio, "create_subprocess_exec", AsyncMock(return_value=proc)
        ),
        pytest.raises(TimeoutError),
    ):
        await antigravity_quota.fetch_antigravity_quota("agy")
    proc.kill.assert_called_once()
    proc.wait.assert_awaited_once()


@pytest.mark.parametrize("error_type", [TimeoutError, asyncio.CancelledError])
async def test_cleanup_preserves_error_when_child_already_exited(
    error_type: type[BaseException],
) -> None:
    error = error_type("probe interrupted")
    proc = MagicMock()
    proc.communicate = AsyncMock(side_effect=error)
    proc.kill.side_effect = ProcessLookupError
    proc.wait = AsyncMock(return_value=0)
    with (
        patch.object(
            antigravity_quota.asyncio, "create_subprocess_exec", AsyncMock(return_value=proc)
        ),
        pytest.raises(error_type) as raised,
    ):
        await antigravity_quota.fetch_antigravity_quota("agy")
    assert raised.value is error
    proc.wait.assert_awaited_once()


def test_probe_env_drops_relay_secrets(tmp_path, monkeypatch):
    from claude_code_core.child_env import STRIPPED_ENV_KEYS

    secret = sorted(STRIPPED_ENV_KEYS)[0]
    monkeypatch.setenv(secret, "relay-only")
    monkeypatch.setenv("PATH", "/usr/bin")
    env = antigravity_quota._probe_env(tmp_path)
    assert secret not in env
    assert env["HOME"] == str(tmp_path)
    assert env["PATH"] == "/usr/bin"
