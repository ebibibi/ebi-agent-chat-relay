"""Choose the environment for a spawn, run its preflight, transform the launch."""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Mapping, Sequence

from .agent_user import (
    AgentUserSettings,
    agent_environment,
    preflight_agent_user,
    wrap_argv,
)
from .base import (
    ExecutionEnvironment,
    ExecutionRefusedError,
    Launch,
    PreparedLaunch,
    resolve_binary,
)
from .bwrap import BwrapEnvironment
from .config import BWRAP, CONTAINER, HOST, NATIVE, SSH, ExecutionConfig
from .container import ContainerEnvironment
from .host import HostEnvironment
from .native import NativeEnvironment
from .ssh import SshEnvironment

logger = logging.getLogger(__name__)


# Modes whose argv[0] the relay execs on this host as the agent. A container
# runtime must run as the relay (it needs the runtime's socket) and is told to
# run the container as the agent instead; ssh logs in as the remote user.
_WRAPPED_MODES = frozenset({HOST, NATIVE, BWRAP})


def _windows_argv(argv: Sequence[str], env: Mapping[str, str]) -> tuple[str, ...]:
    """``argv`` with npm's ``.cmd`` wrapper replaced by what it starts, for every backend."""
    from ..runner import resolve_cli_argv

    start = resolve_cli_argv(argv[0], env.get("PATH") or env.get("Path"))
    if start is None:
        raise ExecutionRefusedError(
            f"{argv[0]!r} is a Windows command file that the relay cannot start safely. "
            "Install the CLI with its own installer or with npm."
        )
    return (*start, *argv[1:])


def environment_for(mode: str, config: ExecutionConfig) -> ExecutionEnvironment:
    if mode == HOST:
        return HostEnvironment()
    if mode == NATIVE:
        return NativeEnvironment(config.native)
    if mode == BWRAP:
        return BwrapEnvironment(config.bwrap)
    if mode == CONTAINER:
        agent = config.agent_user
        run_as = (agent.uid, agent.gid) if agent is not None else None
        return ContainerEnvironment(config.container, run_as=run_as)
    if mode == SSH:
        return SshEnvironment(config.ssh)
    raise ExecutionRefusedError(f"Unknown execution environment {mode!r}.")


def resolve_mode(requested: str | None, config: ExecutionConfig) -> str:
    """The mode a spawn uses: the requested one if allowed, else refuse.

    ``None`` means "the deployment default". A requested mode outside the
    allowlist is refused here as well as at selection time, so a custom Cog that
    sets ``runner.execution_mode`` directly cannot step around the operator.
    """
    if config.error:
        raise ExecutionRefusedError(config.error)
    mode = requested or config.default_mode
    if not config.is_allowed(mode):
        raise ExecutionRefusedError(
            f"The {mode!r} execution environment is not allowed on this deployment "
            f"(allowed: {', '.join(config.allowed_modes)})."
        )
    problem = config.problem_for(mode)
    if problem:
        raise ExecutionRefusedError(problem)
    return mode


async def prepare_launch(
    *,
    backend: str,
    requested_mode: str | None,
    argv: Sequence[str],
    env: Mapping[str, str],
    cwd: str,
    config: ExecutionConfig | None = None,
) -> PreparedLaunch:
    """Return the launch to make for ``backend``, or raise :class:`ExecutionRefusedError`.

    ``host`` returns the inputs unchanged without any check, so a deployment
    that never configures an execution environment spawns exactly as before.
    Only on Windows the command is looked up, because npm's wrappers cannot be spawned.
    """
    resolved = config or ExecutionConfig.from_env()
    mode = resolve_mode(requested_mode, resolved)
    if resolved.agent_user is not None:
        return await _prepare_as_agent(
            resolved.agent_user, resolved, backend=backend, mode=mode, argv=argv, env=env, cwd=cwd
        )
    launch = Launch(argv=tuple(argv), env=dict(env), cwd=cwd)
    if mode == HOST:
        argv = _windows_argv(argv, env) if sys.platform == "win32" else launch.argv
        return PreparedLaunch(argv=argv, env=dict(env), cwd=cwd, mode=HOST)

    environment = environment_for(mode, resolved)
    problem = await environment.preflight(backend, launch)
    if problem:
        logger.warning("Execution environment %s refused %s: %s", mode, backend, problem)
        raise ExecutionRefusedError(problem)
    transformed = environment.transform(backend, launch)
    logger.info("Execution environment %s wraps %s: %s", mode, backend, transformed.argv[0])
    return PreparedLaunch(
        argv=transformed.argv, env=dict(transformed.env), cwd=transformed.cwd, mode=mode
    )


async def _prepare_as_agent(
    agent: AgentUserSettings,
    config: ExecutionConfig,
    *,
    backend: str,
    mode: str,
    argv: Sequence[str],
    env: Mapping[str, str],
    cwd: str,
) -> PreparedLaunch:
    """The launch for a deployment with ``CCDB_AGENT_USER`` (secret isolation).

    The environment is filtered *before* the mode sees it, so ``bwrap`` binds
    the agent's home, a container is given only allowlisted names and ssh sends
    only allowlisted values. The privilege drop is applied *after*, around
    whatever the mode produced, so the sandbox itself already runs as the agent.
    """
    launch = Launch(argv=tuple(argv), env=agent_environment(agent, env), cwd=cwd)
    if mode != HOST:
        environment = environment_for(mode, config)
        problem = await environment.preflight(backend, launch)
        if problem:
            logger.warning("Execution environment %s refused %s: %s", mode, backend, problem)
            raise ExecutionRefusedError(problem)
        transformed = environment.transform(backend, launch)
    else:
        transformed = launch

    if mode in _WRAPPED_MODES or mode == CONTAINER:
        executable = transformed.argv[0] if mode in _WRAPPED_MODES else None
        problem = await preflight_agent_user(agent, backend, launch, executable=executable)
        if problem:
            logger.warning("Secret isolation refused %s: %s", backend, problem)
            raise ExecutionRefusedError(problem)

    final_argv = transformed.argv
    if mode in _WRAPPED_MODES:
        setpriv = resolve_binary(agent.setpriv, os.environ) or agent.setpriv
        exe = resolve_binary(transformed.argv[0], transformed.env) or transformed.argv[0]
        final_argv = wrap_argv(agent, setpriv, (exe, *transformed.argv[1:]))
    logger.info("Secret isolation: %s runs as uid %d in %s", backend, agent.uid, mode)
    return PreparedLaunch(
        argv=final_argv, env=dict(transformed.env), cwd=transformed.cwd, mode=mode
    )
