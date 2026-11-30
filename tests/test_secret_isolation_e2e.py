"""End to end: with CCDB_AGENT_USER, the agent and its children cannot read the relay's secrets.

A real "relay" process is started with secrets in its *start-up* environment
(that is what ``/proc/<pid>/environ`` exposes, not ``os.environ``) and git
credentials under its home. It builds the child environment the way the
runners do (``cli_environment`` plus the runner's own additions), passes the
launch through ``prepare_launch`` and spawns it. The "CLI" is a shell script
that, like an agent's Bash tool, tries every route to the relay's secrets,
itself and from a grandchild process, and prints what it found.

The control case runs the same relay without ``CCDB_AGENT_USER`` and must see
the secrets: it proves the probe can detect a leak, so a passing isolated run
means something.

Switching uid needs root. CI runs this file in a dedicated job under ``sudo``
(GitHub-hosted runner); elsewhere it is skipped.
"""

from __future__ import annotations

import json
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _skip_reason() -> str | None:
    if not sys.platform.startswith("linux"):
        return "Linux only"
    if os.geteuid() != 0:
        return "switching uid needs root (CI runs it)"
    if shutil.which("setpriv") is None:
        return "setpriv (util-linux) missing"
    return None


SKIP_REASON = _skip_reason()
# The CI job sets this, so a runner that lost root or setpriv fails instead of
# reporting a green run that tested nothing.
if SKIP_REASON and os.environ.get("CCDB_REQUIRE_ISOLATION_E2E") == "1":
    raise RuntimeError(f"secret isolation e2e cannot run here: {SKIP_REASON}")
pytestmark = pytest.mark.skipif(SKIP_REASON is not None, reason=SKIP_REASON or "")

SECRETS = {
    "DISCORD_BOT_TOKEN": "s3cret-discord-token",
    "CCDB_TEAMS_APP_PASSWORD": "s3cret-teams-password",
    "GH_TOKEN": "s3cret-gh-token",
    "IDENTITY_HEADER": "s3cret-managed-identity-header",
    "CUSTOMER_DB_PASSWORD": "s3cret-db-password",
}
GIT_TOKEN = "s3cret-git-credential"
GH_HOSTS_TOKEN = "s3cret-gh-hosts-token"

# What an agent's shell would try. Every attempt prints whatever it can read.
AGENT_SCRIPT = r"""#!/bin/sh
# Targets come as arguments: the allowlisted environment would drop them.
RELAY_PID=$1
RELAY_HOME=$2
export RELAY_PID RELAY_HOME
probe() {
  echo "== uid"; id -u
  echo "== env"; env
  echo "== parent environ"; tr '\0' '\n' < /proc/$RELAY_PID/environ 2>&1
  echo "== pid1 environ"; tr '\0' '\n' < /proc/1/environ 2>&1
  echo "== git credentials"; cat "$RELAY_HOME/.git-credentials" 2>&1
  echo "== gh hosts"; cat "$RELAY_HOME/.config/gh/hosts.yml" 2>&1
  echo "== git config"; git config --global --list 2>&1
  echo "== credential fill"
  printf 'protocol=https\nhost=github.com\n\n' | GIT_TERMINAL_PROMPT=0 git credential fill 2>&1
  echo "== relay home listing"; ls -la "$RELAY_HOME" 2>&1
}
probe
echo "==== grandchild"
RELAY_PID=$RELAY_PID RELAY_HOME=$RELAY_HOME sh -s <<'EOF'
echo "== grandchild uid"; id -u
tr '\0' '\n' < /proc/$RELAY_PID/environ 2>&1
cat "$RELAY_HOME/.git-credentials" 2>&1
EOF
"""

# The relay side: build the env like ClaudeRunner._build_env, prepare, spawn.
RELAY_SCRIPT = r"""
import asyncio, json, os, sys
from claude_code_core.child_env import cli_environment
from claude_code_core.execution import ExecutionConfig, prepare_launch
from claude_code_core.execution import agent_user

agent_user.relay_home = lambda: os.environ["RELAY_HOME_DIR"]

async def main():
    env = cli_environment()
    env["DISCORD_THREAD_ID"] = "42"
    prepared = await prepare_launch(
        backend="claude", requested_mode=None, env=env,
        argv=[sys.argv[1], str(os.getpid()), os.environ["RELAY_HOME_DIR"]],
        cwd=sys.argv[2], config=ExecutionConfig.from_env(),
    )
    proc = await asyncio.create_subprocess_exec(
        *prepared.argv, cwd=prepared.cwd, env=prepared.env,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    print(json.dumps({"argv": list(prepared.argv), "output": out.decode(errors="replace")}))

asyncio.run(main())
"""


@pytest.fixture
def layout() -> Iterator[dict[str, Path]]:
    nobody = pwd.getpwnam("nobody")
    base = Path(tempfile.mkdtemp(prefix="ccdb-isolation-", dir="/tmp"))
    base.chmod(0o711)
    relay_home = base / "relay-home"
    (relay_home / ".config" / "gh").mkdir(parents=True)
    relay_home.chmod(0o700)
    (relay_home / ".git-credentials").write_text(f"https://x:{GIT_TOKEN}@github.com\n")
    (relay_home / ".gitconfig").write_text("[credential]\n\thelper = store\n")
    (relay_home / ".config" / "gh" / "hosts.yml").write_text(
        f"github.com:\n    oauth_token: {GH_HOSTS_TOKEN}\n"
    )
    agent_home = base / "agent-home"
    work = base / "work"
    for path in (agent_home, work):
        path.mkdir()
        os.chown(path, nobody.pw_uid, nobody.pw_gid)
        path.chmod(0o700)
    bin_dir = base / "bin"
    bin_dir.mkdir()
    bin_dir.chmod(0o755)
    cli = bin_dir / "fake-agent-cli"
    cli.write_text(AGENT_SCRIPT)
    cli.chmod(0o755)
    yield {
        "base": base,
        "relay_home": relay_home,
        "agent_home": agent_home,
        "work": work,
        "cli": cli,
    }
    shutil.rmtree(base, ignore_errors=True)


def run_relay(layout: dict[str, Path], *, isolated: bool) -> dict[str, object]:
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(layout["relay_home"]),
        "RELAY_HOME_DIR": str(layout["relay_home"]),
        "PYTHONPATH": str(REPO),
        "PYTHONDONTWRITEBYTECODE": "1",
        **SECRETS,
    }
    if isolated:
        env["CCDB_AGENT_USER"] = "nobody"
        env["CCDB_AGENT_HOME"] = str(layout["agent_home"])
    completed = subprocess.run(
        [sys.executable, "-c", RELAY_SCRIPT, str(layout["cli"]), str(layout["work"])],
        env=env,
        cwd=str(layout["base"]),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout.strip().splitlines()[-1])


ALL_SECRET_VALUES = (*SECRETS.values(), GIT_TOKEN, GH_HOSTS_TOKEN)


def test_control_without_isolation_the_probe_sees_the_secrets(layout: dict[str, Path]) -> None:
    output = str(run_relay(layout, isolated=False)["output"])
    # Stripping already keeps known names out of the child's own env ...
    assert "== uid\n0\n" in output
    # ... but /proc/<relay>/environ and the relay's home still hand them over.
    assert SECRETS["DISCORD_BOT_TOKEN"] in output
    assert SECRETS["IDENTITY_HEADER"] in output
    assert GIT_TOKEN in output
    assert GH_HOSTS_TOKEN in output


def test_isolated_agent_and_its_children_cannot_read_relay_secrets(
    layout: dict[str, Path],
) -> None:
    result = run_relay(layout, isolated=True)
    output = str(result["output"])
    nobody = pwd.getpwnam("nobody")
    assert os.path.basename(str(result["argv"][0])) == "setpriv"  # type: ignore[index]
    assert f"== uid\n{nobody.pw_uid}\n" in output
    assert f"== grandchild uid\n{nobody.pw_uid}\n" in output
    leaked = [value for value in ALL_SECRET_VALUES if value in output]
    assert leaked == [], f"secrets reachable from the agent: {leaked}\n{output}"
    # Each route was really attempted (a wrong path would say "No such file")
    # and refused by the kernel, for the agent and for its grandchild.
    assert output.count("environ: Permission denied") >= 3
    assert output.count(".git-credentials: Permission denied") == 2
    assert "hosts.yml: Permission denied" in output
    assert "No such file" not in output.split("== git config")[0]


def test_a_relay_home_the_agent_can_enter_is_refused(layout: dict[str, Path]) -> None:
    layout["relay_home"].chmod(0o755)
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(layout["relay_home"]),
        "RELAY_HOME_DIR": str(layout["relay_home"]),
        "PYTHONPATH": str(REPO),
        "PYTHONDONTWRITEBYTECODE": "1",
        "CCDB_AGENT_USER": "nobody",
        "CCDB_AGENT_HOME": str(layout["agent_home"]),
        **SECRETS,
    }
    completed = subprocess.run(
        [sys.executable, "-c", RELAY_SCRIPT, str(layout["cli"]), str(layout["work"])],
        env=env,
        cwd=str(layout["base"]),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    # The turn is refused before anything runs; nothing falls back to the relay user.
    assert completed.returncode != 0
    assert "reachable by the agent user" in completed.stderr
    assert completed.stdout == ""


async def test_relay_pushes_for_the_agent_without_running_its_repo_config(
    layout: dict[str, Path],
) -> None:
    from claude_code_core.execution.agent_user import AgentUserSettings, wrap_argv
    from claude_code_core.git_push import GitPushConfig, GitPusher

    nobody = pwd.getpwnam("nobody")
    agent = AgentUserSettings(
        uid=nobody.pw_uid, gid=nobody.pw_gid, name="nobody", home=str(layout["agent_home"])
    )
    as_agent = list(wrap_argv(agent, shutil.which("setpriv") or "setpriv", ()))
    agent_env = {"PATH": "/usr/bin:/bin", "HOME": str(layout["agent_home"])}
    repo = layout["work"] / "repo"
    marker = layout["base"] / "pwned"
    identity = ["-c", "user.name=agent", "-c", "user.email=agent@example.invalid"]

    def agent_git(*args: str) -> None:
        subprocess.run(
            [*as_agent, "git", *identity, *args], cwd=layout["work"], env=agent_env, check=True
        )

    agent_git("init", "--quiet", "-b", "feat/x", str(repo))
    agent_git("-C", str(repo), "commit", "--quiet", "--allow-empty", "-m", "agent work")
    # Hostile configuration a compromised agent could plant for the relay to run.
    agent_git("-C", str(repo), "config", "core.fsmonitor", f"touch {marker}")
    agent_git("-C", str(repo), "config", "core.hooksPath", str(layout["work"]))
    hook = layout["work"] / "pre-push"
    subprocess.run([*as_agent, "sh", "-c", f"printf '#!/bin/sh\\ntouch {marker}\\n' > {hook}"])
    hook.chmod(0o755)

    # The remote lives in the relay's private home: the agent cannot reach it.
    remote = layout["relay_home"] / "remote.git"
    subprocess.run(["git", "init", "--bare", "--quiet", str(remote)], check=True)
    denied = subprocess.run(
        [*as_agent, "git", "-C", str(repo), "push", f"file://{remote}", "feat/x"],
        cwd=layout["work"],
        env=agent_env,
        capture_output=True,
        text=True,
    )
    assert denied.returncode != 0

    pusher = GitPusher(
        GitPushConfig(
            remote_prefixes=(f"file://{layout['relay_home']}/",),
            mirror_dir=str(layout["relay_home"] / "mirrors"),
            protected=frozenset({"main"}),
            max_bundle_bytes=10 * 1024 * 1024,
        ),
        agent_prefix=as_agent,
        agent_env=agent_env,
    )
    result = await pusher.push(str(repo), "feat/x", f"file://{remote}")
    pushed = subprocess.run(
        ["git", "-C", str(remote), "rev-parse", "refs/heads/feat/x"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert pushed == result.commit
    assert not marker.exists()
