"""Antigravity profile isolation, quota selection, and session continuity."""

import time
from unittest.mock import AsyncMock

import pytest

from claude_code_core.account_pool import AccountBinding, PoolConfig, ProfileSpec
from claude_code_core.account_pool_config import AccountPoolConfigError, parse_pools
from claude_code_core.account_pool_repo import AccountPoolRepository
from claude_code_core.account_router import AccountRouter
from claude_code_core.account_transcripts import copy_transcript
from claude_code_core.antigravity_runner import AntigravityRunner
from claude_code_core.session_repo import UsageStatsRepository
from claude_code_core.types import RateLimitInfo
from claude_discord.account_turns import plan_account_turn, plan_notice
from tests.sqlite_helpers import transaction

SID = "ec8eb879-174f-443c-83fd-51f63b962aae"


def test_profile_validation_and_runner_home(tmp_path):
    data = {"pools": {"antigravity": {"profiles": [{"name": "a", "home": str(tmp_path)}]}}}
    pool = parse_pools(data)["antigravity"]
    assert pool.windows == ("gemini-weekly",)
    runner = AntigravityRunner()
    runner.account = AccountBinding("antigravity", "a", {"HOME": str(tmp_path)})
    assert runner._build_env()["HOME"] == str(tmp_path)
    assert runner.clone()._build_env()["HOME"] == str(tmp_path)
    data["pools"]["antigravity"]["profiles"][0]["codex_home"] = str(tmp_path)
    with pytest.raises(AccountPoolConfigError, match="unknown keys"):
        parse_pools(data)


def test_copy_sqlite_and_brain_roundtrip(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    db = a / ".gemini/antigravity-cli/conversations" / f"{SID}.db"
    db.parent.mkdir(parents=True)
    with transaction(db) as con:
        con.execute("create table messages (text)")
        con.execute("insert into messages values ('a')")
    brain = a / ".gemini/antigravity-cli/brain" / SID / "note"
    brain.parent.mkdir(parents=True)
    brain.write_text("scratch")
    assert copy_transcript("antigravity", SID, a, b)
    copied = b / db.relative_to(a)
    with transaction(copied) as con:
        con.execute("insert into messages values ('b')")
    assert copy_transcript("antigravity", SID, b, a)
    with transaction(db) as con:
        assert con.execute("select text from messages").fetchall() == [("a",), ("b",)]
    assert (b / brain.relative_to(a)).read_text() == "scratch"


async def test_probe_drives_selection_and_failed_copy_preserves_pin(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    pool = PoolConfig(
        "antigravity",
        (ProfileSpec("a", str(a)), ProfileSpec("b", str(b))),
        windows=("gemini-weekly",),
    )
    db = str(tmp_path / "relay.db")
    router = AccountRouter(
        {"antigravity": pool}, AccountPoolRepository(db), UsageStatsRepository(db)
    )
    reset = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3600))

    async def fetch(command, *, home):
        return {
            "status": "SUCCESS",
            "command": {
                "name": "usage",
                "data": {
                    "groups": [
                        {
                            "name": "Gemini Models",
                            "buckets": [
                                {
                                    "id": "gemini-weekly",
                                    "window": "weekly",
                                    "remaining_fraction": 0.01 if home == a else 0.9,
                                    "reset_time": reset,
                                }
                            ],
                        }
                    ]
                },
            },
        }

    probe = AsyncMock(side_effect=fetch)
    monkeypatch.setattr("claude_discord.console.antigravity_quota.fetch_antigravity_quota", probe)
    plan, _, _ = await plan_account_turn(
        router, backend="antigravity", thread_id=1, session_id=None, prompt="hi"
    )
    assert plan.profile == "b"
    assert probe.await_count == 2
    # The conversation exists on "a" but cannot be copied: stay on "a".
    conversation = a / ".gemini/antigravity-cli/conversations" / f"{SID}.db"
    conversation.parent.mkdir(parents=True)
    conversation.touch()
    monkeypatch.setattr("claude_code_core.account_router.copy_transcript", lambda *args: False)
    await router._repo.set_pin(2, "antigravity", "a", str(a))
    plan, sid, prompt = await plan_account_turn(
        router, backend="antigravity", thread_id=2, session_id=SID, prompt="hi"
    )
    assert (plan.profile, sid, prompt) == ("a", SID, "hi")
    assert plan.binding.env["HOME"] == str(a)
    assert await router._repo.get_pin(2) == ("antigravity", "a")
    assert probe.await_count == 2


async def test_missing_conversation_starts_fresh_on_new_profile(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    pool = PoolConfig(
        "antigravity",
        (ProfileSpec("a", str(a)), ProfileSpec("b", str(b))),
        windows=("gemini-weekly",),
    )
    db = str(tmp_path / "relay.db")
    router = AccountRouter(
        {"antigravity": pool}, AccountPoolRepository(db), UsageStatsRepository(db)
    )
    await router._repo.set_pin(3, "antigravity", "a", str(a))
    await router.record_usage(
        "a",
        [RateLimitInfo("gemini-weekly", "rejected", 1.0, int(time.time()) + 3600)],
        backend="antigravity",
    )
    # No conversation database under "a": nothing to copy, and agy would fail
    # on the unknown id, so the thread moves and starts a new conversation.
    plan = await router.plan_turn(backend="antigravity", thread_id=3, session_id=SID)
    assert plan.profile == "b"
    assert plan.session_id is None
    assert not plan.needs_handoff
    assert await router._repo.get_pin(3) == ("antigravity", "b")
    assert "starting a new one" in plan_notice(plan)


async def test_refresh_usage_runs_once_per_interval(tmp_path):
    pool = PoolConfig(
        "antigravity",
        (ProfileSpec("a", str(tmp_path / "a")), ProfileSpec("b", str(tmp_path / "b"))),
        windows=("gemini-weekly",),
    )
    db = str(tmp_path / "relay.db")
    router = AccountRouter(
        {"antigravity": pool}, AccountPoolRepository(db), UsageStatsRepository(db)
    )
    probe = AsyncMock()
    await router.refresh_usage("antigravity", probe, interval=60)
    await router.refresh_usage("antigravity", probe, interval=60)
    assert sorted(c.args[0] for c in probe.await_args_list) == ["a", "b"]
    await router.refresh_usage("antigravity", probe, interval=0)
    assert probe.await_count == 4
    await router.refresh_usage("codex", probe)
    assert probe.await_count == 4
