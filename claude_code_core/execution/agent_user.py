"""Run agent CLIs as a separate OS user, so the relay's secrets are out of reach.

Stripping variables from the child environment (``child_env.py``) is an
environment boundary, not an operating-system one. As long as the agent runs as
the relay's own user, its shell can still read the relay's start-up environment
from ``/proc/<relay pid>/environ`` (``/proc/1/environ`` in a container whose PID
1 is the relay), the relay user's git credentials (``~/.git-credentials``,
``~/.config/gh``) and any token file the relay can read. In a cloud container
that includes the managed-identity header, which is the relay's cloud identity.

Setting ``CCDB_AGENT_USER`` closes that gap for every CLI backend at once:

- The launch is wrapped in ``setpriv``: the CLI runs as the agent's uid and gid
  with no supplementary groups, no inheritable capabilities and
  ``no_new_privs``. ``/proc/<pid>/environ`` of another uid is unreadable
  (mode 0400 plus the kernel's ptrace access check), and files the relay keeps
  under a ``0700`` home are not reachable.
- The environment is an **allowlist**, not a deny list: only the names in
  :data:`BASE_ENV_ALLOW`, the ``LC_*`` locale variables and the operator's
  ``CCDB_AGENT_ENV_ALLOW`` reach the CLI. A token the operator exported to the
  relay does not leak because someone forgot to list it.
- ``HOME``, ``USER`` and ``LOGNAME`` are the agent's, so the CLI reads its own
  sign-in and configuration, never the relay user's.

Off unless ``CCDB_AGENT_USER`` is set; nothing about a launch changes then. A
malformed value, a missing privilege or a layout the agent could see through
refuses the turn instead of running as the relay's user, which is the opposite
of what the operator asked for. See ``docs/secret-isolation.md`` and ADR-0031.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .base import Launch, agent_state_paths, resolve_binary, run_probe

if TYPE_CHECKING:
    import pwd  # Not on Windows, where the relay has to start as well (#2872).

AGENT_USER_ENV = "CCDB_AGENT_USER"
AGENT_GROUP_ENV = "CCDB_AGENT_GROUP"
AGENT_HOME_ENV = "CCDB_AGENT_HOME"
AGENT_ENV_ALLOW_ENV = "CCDB_AGENT_ENV_ALLOW"
AGENT_SETPRIV_BIN_ENV = "CCDB_AGENT_SETPRIV_BIN"

# What every CLI needs to start, plus what the runners set on purpose: the
# thread id, the relay's control-plane URL and its per-deployment API secret
# (the agent is meant to call the REST API), and the state directory an
# account pool or the local backend chose. Nothing here is a relay credential.
BASE_ENV_ALLOW = frozenset(
    {
        "PATH",
        "LANG",
        "LANGUAGE",
        "TZ",
        "TERM",
        "COLORTERM",
        "NO_COLOR",
        "TMPDIR",
        "DISCORD_THREAD_ID",
        "CCDB_API_URL",
        "CCDB_BOARD_KEY",
        "CCDB_API_SECRET",
        "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
        "CLAUDE_CONFIG_DIR",
        "CODEX_HOME",
        "PI_CODING_AGENT_DIR",
    }
)
BASE_ENV_PREFIXES = ("LC_",)

# Linux capability bit numbers (include/uapi/linux/capability.h).
_CAP_KILL = 5
_CAP_SETGID = 6
_CAP_SETUID = 7
_REQUIRED_CAPS = (_CAP_KILL, _CAP_SETGID, _CAP_SETUID)

PROBE_TIMEOUT_SECONDS = 10.0

# One probe, run as the agent, answers every layout question with its own exit
# code. "$1" working dir, "$2" agent home, "$3" executable, "$4" relay home,
# the rest agent state paths (a missing file is checked through its parent).
_PROBE_SCRIPT = (
    'test -d "$1" && test -w "$1" || exit 10; '
    'test -d "$2" && test -w "$2" || exit 11; '
    'test -z "$3" || test -x "$3" || exit 12; '
    'test -z "$4" || ! test -x "$4" || exit 13; '
    "shift 4; "
    'for p in "$@"; do '
    'if test -e "$p"; then test -w "$p" || exit 14; '
    'else test -w "$(dirname "$p")" || exit 14; fi; '
    "done; exit 0"
)


@dataclass(frozen=True)
class AgentUserSettings:
    """The OS identity every CLI runs as when secret isolation is on."""

    uid: int
    gid: int
    name: str
    home: str
    env_allow: frozenset[str] = frozenset()
    env_allow_prefixes: tuple[str, ...] = ()
    setpriv: str = "setpriv"


def _lookup_user(raw: str) -> pwd.struct_passwd | None:
    try:
        import pwd
    except ImportError:
        return None  # Windows has no such users; the setting is then refused as unknown.
    try:
        return pwd.getpwuid(int(raw)) if raw.isdigit() else pwd.getpwnam(raw)
    except KeyError:
        return None


def _parse_gid(raw: str | None, default: int | None, errors: list[str]) -> int | None:
    if raw is None:
        return default
    if raw.isdigit():
        return int(raw)
    import grp

    try:
        return grp.getgrnam(raw).gr_gid
    except KeyError:
        errors.append(f"{AGENT_GROUP_ENV}={raw!r} is not a known group.")
        return None


def _parse_allow(raw: str | None, errors: list[str]) -> tuple[frozenset[str], tuple[str, ...]]:
    names: set[str] = set()
    prefixes: list[str] = []
    for part in (raw or "").split(","):
        entry = part.strip()
        if not entry:
            continue
        stem = entry[:-1] if entry.endswith("*") else entry
        if not stem or not stem.replace("_", "").isalnum() or stem[0].isdigit():
            errors.append(f"{AGENT_ENV_ALLOW_ENV} entry {entry!r} is not a variable name.")
            continue
        if entry.endswith("*"):
            prefixes.append(stem)
        else:
            names.add(entry)
    return frozenset(names), tuple(prefixes)


def parse_agent_user(env: Mapping[str, str], errors: list[str]) -> AgentUserSettings | None:
    """Read ``CCDB_AGENT_*``. ``None`` when isolation is off; problems go to ``errors``."""

    def get(name: str) -> str | None:
        value = (env.get(name) or "").strip()
        return value or None

    raw_user = get(AGENT_USER_ENV)
    if raw_user is None:
        return None
    entry = _lookup_user(raw_user)
    if entry is None and not raw_user.isdigit():
        errors.append(f"{AGENT_USER_ENV}={raw_user!r} is not a known user.")
        return None
    uid = entry.pw_uid if entry else int(raw_user)
    gid = _parse_gid(get(AGENT_GROUP_ENV), entry.pw_gid if entry else None, errors)
    if gid is None:
        if not errors:
            errors.append(
                f"{AGENT_USER_ENV}={raw_user!r} has no passwd entry; set {AGENT_GROUP_ENV}."
            )
        return None
    home = get(AGENT_HOME_ENV) or (entry.pw_dir if entry else None)
    if not home or not os.path.isabs(home):
        errors.append(f"{AGENT_HOME_ENV} must be an absolute path (the agent user's home).")
        return None
    if uid == 0:
        errors.append(f"{AGENT_USER_ENV} must not be root: the agent would hold every secret.")
        return None
    names, prefixes = _parse_allow(get(AGENT_ENV_ALLOW_ENV), errors)
    return AgentUserSettings(
        uid=uid,
        gid=gid,
        name=entry.pw_name if entry else str(uid),
        home=os.path.normpath(home),
        env_allow=names,
        env_allow_prefixes=prefixes,
        setpriv=get(AGENT_SETPRIV_BIN_ENV) or "setpriv",
    )


def _allowed(settings: AgentUserSettings, name: str) -> bool:
    if name in BASE_ENV_ALLOW or name in settings.env_allow:
        return True
    return name.startswith(BASE_ENV_PREFIXES) or name.startswith(settings.env_allow_prefixes)


def agent_environment(settings: AgentUserSettings, env: Mapping[str, str]) -> dict[str, str]:
    """The child environment: allowlisted names only, with the agent's identity."""
    filtered = {key: value for key, value in env.items() if _allowed(settings, key)}
    filtered["HOME"] = settings.home
    filtered["USER"] = settings.name
    filtered["LOGNAME"] = settings.name
    return filtered


def wrap_argv(settings: AgentUserSettings, setpriv: str, argv: tuple[str, ...]) -> tuple[str, ...]:
    """Prefix ``argv`` with the privilege drop. ``setpriv`` execs, so the pid is the CLI's."""
    return (
        setpriv,
        f"--reuid={settings.uid}",
        f"--regid={settings.gid}",
        "--clear-groups",
        "--inh-caps=-all",
        "--no-new-privs",
        "--",
        *argv,
    )


def _effective_caps(status_path: str = "/proc/self/status") -> int:
    try:
        with open(status_path, encoding="ascii") as handle:
            for line in handle:
                if line.startswith("CapEff:"):
                    return int(line.split()[1], 16)
    except (OSError, ValueError, IndexError):
        return 0
    return 0


def relay_can_switch(
    geteuid: Callable[[], int] | None = None, caps: Callable[[], int] = _effective_caps
) -> bool:
    """Root, or the three capabilities a switch and a later Stop need."""
    if (geteuid or os.geteuid)() == 0:
        return True
    effective = caps()
    return all(effective & (1 << bit) for bit in _REQUIRED_CAPS)


def relay_home() -> str:
    """The relay user's home: where its own credentials (git, gh, cloud CLIs) live."""
    import pwd

    try:
        home = pwd.getpwuid(os.geteuid()).pw_dir
    except KeyError:
        home = os.environ.get("HOME", "")
    resolved = os.path.realpath(home) if home else ""
    return "" if resolved == "/" else resolved


_PROBE_MESSAGES = {
    10: "the working directory {cwd} is not writable by the agent user {user}",
    11: "the agent user's home {home} is missing or not writable by {user}",
    12: "the command {exe} is not executable by the agent user {user}; install it outside "
    "the relay user's home",
    13: "the relay user's home {relay_home} is reachable by the agent user {user}, so the "
    "relay's own credentials would be readable; make it private (chmod 700)",
    14: "the agent's state directory is not writable by {user}; create it as that user "
    "(it holds the CLI's own sign-in)",
}


async def preflight_agent_user(
    settings: AgentUserSettings,
    backend: str,
    launch: Launch,
    *,
    executable: str | None,
    home_of_relay: str | None = None,
    can_switch: Callable[[], bool] = relay_can_switch,
) -> str | None:
    """One sentence saying why the launch cannot run as the agent, or ``None``.

    ``launch`` is the filtered launch the CLI will see; ``executable`` is what
    ``setpriv`` will exec (the CLI, or ``bwrap``), or ``None`` when the relay
    itself runs argv[0] (a container runtime).
    """
    if not sys.platform.startswith("linux"):
        return "Running agents as a separate user (CCDB_AGENT_USER) is supported on Linux only."
    if settings.uid == os.geteuid():
        return (
            f"CCDB_AGENT_USER is the relay's own user (uid {settings.uid}); nothing would be "
            "separated. Use a dedicated user for agents."
        )
    if not can_switch():
        return (
            "The relay cannot start agents as another user: it needs to run as root, or hold "
            "CAP_SETUID, CAP_SETGID and CAP_KILL."
        )
    setpriv = resolve_binary(settings.setpriv, os.environ)
    if setpriv is None:
        return f"{settings.setpriv!r} (util-linux) was not found; it starts agents as another user."
    resolved_exe = resolve_binary(executable, launch.env) if executable else None
    if executable and resolved_exe is None:
        return f"The command {executable!r} was not found on the agent's PATH."
    relay_dir = relay_home() if home_of_relay is None else home_of_relay
    state = agent_state_paths(backend, launch.env)
    argv = [
        *wrap_argv(settings, setpriv, ()),
        "/bin/sh",
        "-c",
        _PROBE_SCRIPT,
        "ccdb-agent-probe",
        launch.cwd,
        settings.home,
        resolved_exe or "",
        relay_dir,
        *state,
    ]
    code, stderr = await run_probe(argv, {"PATH": "/usr/bin:/bin"}, PROBE_TIMEOUT_SECONDS)
    if code == 0:
        return None
    template = _PROBE_MESSAGES.get(code)
    if template is None:
        detail = stderr.splitlines()[0] if stderr else f"exit code {code}"
        return f"Could not start a check as the agent user {settings.name} ({detail})."
    reason = template.format(
        cwd=launch.cwd,
        user=settings.name,
        home=settings.home,
        exe=resolved_exe,
        relay_home=relay_dir,
    )
    return f"Secret isolation refused this turn: {reason}."
