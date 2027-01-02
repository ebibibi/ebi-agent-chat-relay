"""Skills shipped inside the package (#2778)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_code_core.bundled_skills import PLUGIN_DIR, SKILLS_DIR, read_skill, skill_names
from claude_code_core.pi_runner import PiRunner
from claude_code_core.runner import ClaudeRunner
from claude_discord.cogs.skill_command import _parse_skill_meta
from claude_discord.console.commands import default_skill_loader, skill_prompt
from claude_discord.database.task_repo import TaskRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.schedule_guide import build_schedule_section

NAME = "relay-schedules"


def test_the_plugin_is_complete() -> None:
    assert json.loads((PLUGIN_DIR / ".claude-plugin" / "plugin.json").read_text())["name"]
    assert NAME in skill_names()
    for name in skill_names():
        meta = _parse_skill_meta(SKILLS_DIR / name)
        assert meta is not None and meta["name"] == name
        assert 40 < len(meta["description"]) <= 1024


@pytest.mark.parametrize("name", ["", "..", "../relay-schedules", "/etc/passwd", "unknown"])
def test_only_shipped_names_are_read(name: str) -> None:
    assert read_skill(name) is None


def test_claude_gets_the_skills_when_it_can_reach_the_relay() -> None:
    args = ClaudeRunner(api_port=8099)._build_args("hi", None)
    assert args[args.index("--plugin-dir") + 1] == str(PLUGIN_DIR)
    assert "--plugin-dir" not in ClaudeRunner()._build_args("hi", None)


def test_a_session_without_user_settings_gets_no_skills() -> None:
    runner = ClaudeRunner(api_port=8099)
    runner.setting_sources = ""
    assert "--plugin-dir" not in runner._build_args("hi", None)


def test_pi_gets_the_skills_when_it_can_reach_the_relay() -> None:
    args = PiRunner(command="pi", api_port=8099)._build_args(None)
    assert str(SKILLS_DIR) in args[: args.index("--")]
    assert str(SKILLS_DIR) not in PiRunner(command="pi")._build_args(None)


def test_the_command_lists_offer_it_and_a_users_own_skill_wins(tmp_path: Path) -> None:
    def offered() -> dict[str, str]:
        found = default_skill_loader(home=tmp_path)("claude")
        return {s["name"]: s["description"] for s in found}

    assert NAME in offered()
    own = tmp_path / ".claude" / "skills" / NAME
    own.mkdir(parents=True)
    (own / "SKILL.md").write_text(f"---\nname: {NAME}\ndescription: mine\n---\n")
    assert offered()[NAME] == "mine"


def test_other_backends_are_told_where_to_read_it() -> None:
    assert skill_prompt("claude", NAME, "") == f"/{NAME}"
    assert f"/api/skills/{NAME}" in skill_prompt("codex", NAME, "every morning")
    assert "/api/skills/" not in skill_prompt("codex", "someone-elses", "")
    assert f"/api/skills/{NAME}" in build_schedule_section(1, "console")


async def test_the_relay_serves_the_text_and_the_example_registers(tmp_path: Path) -> None:
    tasks = TaskRepository(str(tmp_path / "t.db"))
    await tasks.init_db()
    api = ApiServer(repo=MagicMock(), bot=MagicMock(), task_repo=tasks, default_channel_id=1)
    async with TestClient(TestServer(api.app)) as client:
        served = await client.get(f"/api/skills/{NAME}")
        assert served.status == 200 and served.content_type == "text/markdown"
        text = await served.text()
        missing = await client.get("/api/skills/unknown")
        assert missing.status == 404 and NAME in (await missing.json())["skills"]

        example = re.search(r"api/tasks\" -H .*? -d '(\{.*?\n\})'", text, re.DOTALL)
        assert example is not None
        body = json.loads(example[1].replace("'\"$DISCORD_THREAD_ID\"'", "42"))
        created = await client.post("/api/tasks", json=body)
        assert created.status == 201 and (await created.json())["next_run"]
