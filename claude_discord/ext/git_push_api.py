"""``POST /api/git/push`` — push an agent's branch with the relay's own git credential.

Body: ``{"path": "/work/repo", "branch": "feat/x", "remote": "https://..."}``
(``remote`` optional: the repository's ``origin``, read as the agent, then
checked against ``CCDB_GIT_PUSH_REMOTES`` like any other value).

- 200 ``{"pushed": true, "commit", "branch", "remote"}``
- 400 malformed body; 403 refused by policy (branch name, protected branch,
  remote not allowed); 409 not available (needs ``CCDB_AGENT_USER``);
  404 not enabled (``CCDB_GIT_PUSH_REMOTES`` unset); 502 git failed.

See :mod:`claude_code_core.git_push` for why the relay never runs git in the
agent's repository, and ``docs/secret-isolation.md``.
"""

from __future__ import annotations

import json
import logging
import os

from aiohttp import web

from claude_code_core.execution import ExecutionConfig
from claude_code_core.execution.agent_user import (
    AgentUserSettings,
    relay_can_switch,
    wrap_argv,
)
from claude_code_core.execution.base import resolve_binary
from claude_code_core.git_push import GitPushConfig, GitPusher, PushFailedError, PushRefusedError

logger = logging.getLogger(__name__)

__all__ = ["handle_git_push"]

# One pusher per (config, agent) so its per-mirror locks are shared by requests.
_pushers: dict[tuple[GitPushConfig, AgentUserSettings], GitPusher] = {}


def _pusher(config: GitPushConfig, agent: AgentUserSettings) -> GitPusher | None:
    key = (config, agent)
    if key not in _pushers:
        setpriv = resolve_binary(agent.setpriv, os.environ)
        if setpriv is None:
            return None
        _pushers[key] = GitPusher(
            config,
            agent_prefix=wrap_argv(agent, setpriv, ()),
            # Only what git needs: the agent's repository config runs with this.
            agent_env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "HOME": agent.home,
                "LC_ALL": "C",
                "GIT_TERMINAL_PROMPT": "0",
            },
        )
    return _pushers[key]


def _error(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status)


async def handle_git_push(request: web.Request) -> web.Response:
    config = GitPushConfig.from_env()
    if config is None:
        return _error(404, "Relay-side push is not enabled (CCDB_GIT_PUSH_REMOTES is unset).")
    execution = ExecutionConfig.from_env()
    if execution.error:
        return _error(409, execution.error)
    agent = execution.agent_user
    if agent is None:
        return _error(
            409,
            "Relay-side push is only available with secret isolation (CCDB_AGENT_USER); "
            "without it the agent already holds the relay's git credentials.",
        )
    if not relay_can_switch():
        return _error(409, "The relay cannot run commands as the agent user.")

    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error(400, "Invalid JSON")
    if not isinstance(body, dict):
        return _error(400, "body must be a JSON object")
    path, branch, remote = body.get("path"), body.get("branch"), body.get("remote")
    if not isinstance(path, str) or not isinstance(branch, str):
        return _error(400, "path and branch are required strings")
    if remote is not None and not isinstance(remote, str):
        return _error(400, "remote must be a string")

    pusher = _pusher(config, agent)
    if pusher is None:
        return _error(409, f"{agent.setpriv!r} was not found; it runs commands as the agent.")
    try:
        result = await pusher.push(path, branch, remote)
    except PushRefusedError as exc:
        return _error(403, str(exc))
    except PushFailedError as exc:
        logger.warning("Relay-side push failed: %s", exc)
        return _error(502, str(exc))
    return web.json_response(
        {
            "pushed": True,
            "commit": result.commit,
            "branch": result.branch,
            "remote": result.remote,
        }
    )
