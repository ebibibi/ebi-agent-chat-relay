"""Secret isolation (CCDB_AGENT_USER): config, environment allowlist, argv, composition.

The end-to-end proof that a real child cannot read the relay's secrets lives in
``test_secret_isolation_e2e.py`` (it needs root). These tests pin the pieces.
"""

from __future__ import annotations

import os
import pwd
from unittest.mock import AsyncMock, patch

import pytest

from claude_code_core.execution import ExecutionConfig, ExecutionRefusedError, prepare_launch
from claude_code_core.execution.agent_user import (
    AgentUserSettings,
    agent_environment,
    parse_agent_user,
    preflight_agent_user,
    relay_can_switch,
    wrap_argv,
)
from claude_code_core.execution.base import Launch

NOBODY = pwd.getpwnam("nobody")
AGENT = AgentUserSettings(uid=NOBODY.pw_uid, gid=NOBODY.pw_gid, name="nobody", home="/srv/agent")
RELAY_ENV = {
    "PATH": "/usr/bin:/bin",
    "HOME": "/root",
    "LANG": "C.UTF-8",
    "LC_ALL": "C.UTF-8",
    "DISCORD_THREAD_ID": "42",
    "CCDB_API_URL": "http://127.0.0.1:8099",
    "GH_TOKEN": "ghp_relay",
    "GITHUB_TOKEN": "ghs_relay",
    "IDENTITY_HEADER": "mi-header",
    "IDENTITY_ENDPOINT": "http://localhost:42356/msi/token",
    "AWS_SECRET_ACCESS_KEY": "aws",
    "GIT_ASKPASS": "/root/askpass",
    "CUSTOMER_DB_PASSWORD": "db",
}


def agent_env(**extra: str) -> dict[str, str]:
    return {"CCDB_AGENT_USER": "nobody", **extra}


# ---------------------------------------------------------------- config


class TestConfig:
    def test_off_by_default(self) -> None:
        config = ExecutionConfig.from_env({})
        assert config.agent_user is None
        assert config.error is None

    def test_user_by_name(self) -> None:
        settings = parse_agent_user(agent_env(), [])
        assert settings is not None
        assert (settings.uid, settings.gid, settings.home) == (
            NOBODY.pw_uid,
            NOBODY.pw_gid,
            os.path.normpath(NOBODY.pw_dir),
        )

    def test_user_by_uid_and_overrides(self) -> None:
        errors: list[str] = []
        settings = parse_agent_user(
            {
                "CCDB_AGENT_USER": str(NOBODY.pw_uid),
                "CCDB_AGENT_HOME": "/srv/agent",
                "CCDB_AGENT_ENV_ALLOW": "ANTHROPIC_MODEL, CLAUDE_CODE_*",
            },
            errors,
        )
        assert errors == []
        assert settings is not None
        assert settings.home == "/srv/agent"
        assert settings.env_allow == frozenset({"ANTHROPIC_MODEL"})
        assert settings.env_allow_prefixes == ("CLAUDE_CODE_",)

    @pytest.mark.parametrize(
        ("env", "fragment"),
        [
            ({"CCDB_AGENT_USER": "no-such-user-ccdb"}, "not a known user"),
            ({"CCDB_AGENT_USER": "root"}, "must not be root"),
            ({"CCDB_AGENT_USER": "nobody", "CCDB_AGENT_HOME": "relative"}, "absolute"),
            ({"CCDB_AGENT_USER": "nobody", "CCDB_AGENT_ENV_ALLOW": "BAD-NAME"}, "not a variable"),
            ({"CCDB_AGENT_USER": "nobody", "CCDB_AGENT_GROUP": "no-such-group-ccdb"}, "group"),
            ({"CCDB_AGENT_USER": "4242424"}, "CCDB_AGENT_GROUP"),
        ],
    )
    def test_malformed_refuses_every_turn(self, env: dict[str, str], fragment: str) -> None:
        config = ExecutionConfig.from_env(env)
        assert config.error is not None
        assert fragment in config.error

    async def test_malformed_never_falls_back_to_the_relay_user(self) -> None:
        config = ExecutionConfig.from_env({"CCDB_AGENT_USER": "no-such-user-ccdb"})
        with pytest.raises(ExecutionRefusedError, match="not a known user"):
            await prepare_launch(
                backend="claude",
                requested_mode=None,
                argv=["claude"],
                env=RELAY_ENV,
                cwd="/work",
                config=config,
            )


# ---------------------------------------------------------------- environment


class TestEnvironment:
    def test_allowlist_drops_every_unlisted_secret(self) -> None:
        env = agent_environment(AGENT, RELAY_ENV)
        for secret in (
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "IDENTITY_HEADER",
            "IDENTITY_ENDPOINT",
            "AWS_SECRET_ACCESS_KEY",
            "GIT_ASKPASS",
            "CUSTOMER_DB_PASSWORD",
        ):
            assert secret not in env
        assert env["PATH"] == "/usr/bin:/bin"
        assert env["LC_ALL"] == "C.UTF-8"
        assert env["DISCORD_THREAD_ID"] == "42"
        assert env["CCDB_API_URL"] == "http://127.0.0.1:8099"

    def test_identity_is_the_agents(self) -> None:
        env = agent_environment(AGENT, RELAY_ENV)
        assert env["HOME"] == "/srv/agent"
        assert env["USER"] == env["LOGNAME"] == "nobody"

    def test_operator_allow_by_name_and_prefix(self) -> None:
        settings = AgentUserSettings(
            uid=AGENT.uid,
            gid=AGENT.gid,
            name="nobody",
            home="/srv/agent",
            env_allow=frozenset({"ANTHROPIC_MODEL"}),
            env_allow_prefixes=("CLAUDE_CODE_",),
        )
        env = agent_environment(
            settings,
            {**RELAY_ENV, "ANTHROPIC_MODEL": "m", "CLAUDE_CODE_USE_VERTEX": "1", "OTHER": "x"},
        )
        assert env["ANTHROPIC_MODEL"] == "m"
        assert env["CLAUDE_CODE_USE_VERTEX"] == "1"
        assert "OTHER" not in env

    def test_does_not_mutate_the_input(self) -> None:
        source = dict(RELAY_ENV)
        agent_environment(AGENT, source)
        assert source == RELAY_ENV


# ---------------------------------------------------------------- argv / privilege


class TestArgv:
    def test_wrap(self) -> None:
        argv = wrap_argv(AGENT, "/usr/bin/setpriv", ("/usr/local/bin/claude", "-p"))
        assert argv[0] == "/usr/bin/setpriv"
        assert f"--reuid={AGENT.uid}" in argv
        assert f"--regid={AGENT.gid}" in argv
        assert "--clear-groups" in argv
        assert "--no-new-privs" in argv
        assert "--inh-caps=-all" in argv
        assert argv[argv.index("--") + 1 :] == ("/usr/local/bin/claude", "-p")

    def test_root_can_switch(self) -> None:
        assert relay_can_switch(geteuid=lambda: 0, caps=lambda: 0)

    def test_needs_setuid_setgid_and_kill(self) -> None:
        all_three = (1 << 5) | (1 << 6) | (1 << 7)
        assert relay_can_switch(geteuid=lambda: 1000, caps=lambda: all_three)
        assert not relay_can_switch(geteuid=lambda: 1000, caps=lambda: (1 << 6) | (1 << 7))
        assert not relay_can_switch(geteuid=lambda: 1000, caps=lambda: 0)


class TestPreflight:
    async def test_without_privilege_refuses(self) -> None:
        launch = Launch(argv=("claude",), env=agent_environment(AGENT, RELAY_ENV), cwd="/work")
        problem = await preflight_agent_user(
            AGENT, "claude", launch, executable="claude", can_switch=lambda: False
        )
        assert problem is not None
        assert "CAP_SETUID" in problem

    async def test_same_user_as_relay_refuses(self) -> None:
        me = AgentUserSettings(uid=os.geteuid(), gid=os.getegid(), name="me", home="/tmp")
        launch = Launch(argv=("claude",), env=agent_environment(me, RELAY_ENV), cwd="/work")
        problem = await preflight_agent_user(me, "claude", launch, executable="claude")
        assert problem is not None
        assert "nothing would be separated" in problem


# ---------------------------------------------------------------- composition


def _config(**extra: str) -> ExecutionConfig:
    return ExecutionConfig.from_env(
        {
            "CCDB_AGENT_USER": "nobody",
            "CCDB_AGENT_HOME": "/srv/agent",
            "CCDB_EXECUTION_ALLOWED_MODES": "host,native,container,ssh,bwrap",
            "CCDB_CONTAINER_IMAGE": "agent:latest",
            "CCDB_SSH_HOST": "agent@box",
            **extra,
        }
    )


PREFLIGHT = "claude_code_core.execution.launch.preflight_agent_user"


class TestComposition:
    async def test_host_is_wrapped_and_filtered(self) -> None:
        with patch(PREFLIGHT, AsyncMock(return_value=None)):
            prepared = await prepare_launch(
                backend="claude",
                requested_mode=None,
                argv=["sh", "-p"],
                env=RELAY_ENV,
                cwd="/work",
                config=_config(),
            )
        assert prepared.mode == "host"
        assert os.path.basename(prepared.argv[0]) == "setpriv"
        after = prepared.argv[prepared.argv.index("--") + 1 :]
        assert os.path.isabs(after[0])  # resolved by the relay, not by the agent's PATH
        assert os.path.basename(after[0]) == "sh"
        assert after[1:] == ("-p",)
        assert "GH_TOKEN" not in prepared.env
        assert prepared.env["HOME"] == "/srv/agent"

    async def test_preflight_refusal_stops_the_spawn(self) -> None:
        with (
            patch(PREFLIGHT, AsyncMock(return_value="Secret isolation refused this turn: x.")),
            pytest.raises(ExecutionRefusedError, match="Secret isolation refused"),
        ):
            await prepare_launch(
                backend="claude",
                requested_mode=None,
                argv=["sh"],
                env=RELAY_ENV,
                cwd="/work",
                config=_config(),
            )

    async def test_container_runs_as_the_agent_and_forwards_only_allowlisted_names(self) -> None:
        with (
            patch(PREFLIGHT, AsyncMock(return_value=None)) as agent_check,
            patch(
                "claude_code_core.execution.container.ContainerEnvironment.preflight",
                AsyncMock(return_value=None),
            ),
        ):
            prepared = await prepare_launch(
                backend="claude",
                requested_mode="container",
                argv=["claude", "-p"],
                env=RELAY_ENV,
                cwd="/work",
                config=_config(),
            )
        argv = prepared.argv
        assert argv[0] == "docker"  # the runtime runs as the relay, unwrapped
        assert argv[argv.index("--user") + 1] == f"{AGENT.uid}:{AGENT.gid}"
        forwarded = {argv[i + 1] for i, word in enumerate(argv) if word == "--env"}
        assert "GH_TOKEN" not in forwarded
        assert "IDENTITY_HEADER" not in forwarded
        assert agent_check.await_args.kwargs["executable"] is None

    async def test_ssh_is_filtered_but_not_wrapped(self) -> None:
        with (
            patch(PREFLIGHT, AsyncMock(return_value=None)) as agent_check,
            patch(
                "claude_code_core.execution.ssh.SshEnvironment.preflight",
                AsyncMock(return_value=None),
            ),
        ):
            prepared = await prepare_launch(
                backend="claude",
                requested_mode="ssh",
                argv=["claude", "-p"],
                env=RELAY_ENV,
                cwd="/work",
                config=_config(),
            )
        assert os.path.basename(prepared.argv[0]) == "ssh"
        assert "GH_TOKEN" not in prepared.env
        agent_check.assert_not_awaited()

    async def test_bwrap_itself_runs_as_the_agent(self) -> None:
        with (
            patch(PREFLIGHT, AsyncMock(return_value=None)),
            patch(
                "claude_code_core.execution.bwrap.BwrapEnvironment.preflight",
                AsyncMock(return_value=None),
            ),
            patch(
                "claude_code_core.execution.bwrap.BwrapEnvironment.transform",
                lambda self, backend, launch: Launch(
                    argv=("bwrap", "--", *launch.argv), env=launch.env, cwd=launch.cwd
                ),
            ),
        ):
            prepared = await prepare_launch(
                backend="claude",
                requested_mode="bwrap",
                argv=["claude"],
                env=RELAY_ENV,
                cwd="/work",
                config=_config(),
            )
        assert os.path.basename(prepared.argv[0]) == "setpriv"
        after = prepared.argv[prepared.argv.index("--") + 1 :]
        assert os.path.basename(after[0]) == "bwrap"
