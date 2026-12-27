"""Where the Claude CLI would send a request, according to its settings files.

An ``env`` block in a settings file beats the process environment. The relay must
forward to the endpoint the person chose there, and must know when a file that
beats ours would lead the CLI around it.
"""

from __future__ import annotations

import json
import logging
import os
import plistlib
import sys
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

logger = logging.getLogger(__name__)

__all__ = ["CLOSED_PATHS", "OTHER_PROVIDERS", "effective_environment", "routing_conflict"]

OTHER_PROVIDERS = (
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    "CLAUDE_CODE_USE_MANTLE",
    "CLAUDE_CODE_USE_ANTHROPIC_AWS",
)
#: Switches that keep the CLI from talking to anything but the relay.
CLOSED_PATHS = {
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "DISABLE_TELEMETRY": "1",
    "DISABLE_ERROR_REPORTING": "1",
    "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
    "CLAUDE_CODE_DISABLE_ARTIFACT": "1",
    "CLAUDE_CODE_DISABLE_ADVISOR_TOOL": "1",
    # Our refusals are final; do not probe them by resending the request.
    "CLAUDE_CODE_DISABLE_REPLAYED_THINKING_PROBE": "1",
    "CLAUDE_CODE_ENABLE_TELEMETRY": "0",
}
_ROUTING = frozenset({"ANTHROPIC_BASE_URL", *OTHER_PROVIDERS})
#: Managed settings also beat the variables that keep the CLI's own traffic away
#: from proxies and telemetry collectors.
_PROTECTED = _ROUTING | {
    "HTTP_PROXY",
    "http_proxy",
    "ALL_PROXY",
    "all_proxy",
    "NO_PROXY",
    "no_proxy",
}
_MAC_PREFERENCES = "com.anthropic.claudecode.plist"
_WINDOWS_POLICY = r"SOFTWARE\Policies\ClaudeCode"


def managed_folder() -> Path:
    if sys.platform == "darwin":
        return Path("/Library/Application Support/ClaudeCode")
    if os.name == "nt":
        return Path(r"C:\Program Files\ClaudeCode")
    return Path("/etc/claude-code")


def _environment_of(path: Path) -> dict[str, str]:
    """The ``env`` block of a settings file. Raises when the file cannot be read."""
    if path.suffix == ".plist":
        return _environment_in(plistlib.loads(path.read_bytes()))
    return _environment_in(json.loads(path.read_text(encoding="utf-8-sig")))


def _environment_in(settings: object) -> dict[str, str]:
    if not isinstance(settings, dict):
        raise ValueError("not a settings object")
    found: dict[str, str] = {}
    # Server-managed settings may arrive in an envelope. Both places are read.
    for holder in (settings.get("settings"), settings):
        block = holder.get("env") if isinstance(holder, dict) else None
        if isinstance(block, dict):
            found.update({str(k): str(v) for k, v in block.items()})
    return found


def _config_folder(env: Mapping[str, str]) -> Path:
    home = Path(env.get("HOME") or env.get("USERPROFILE") or Path.home())
    return Path(env.get("CLAUDE_CONFIG_DIR") or home / ".claude")


def _uses_user_settings(argv: Sequence[str]) -> bool:
    options = list(argv[: argv.index("--")] if "--" in argv else argv)
    if "--setting-sources" not in options:
        return True
    return "user" in options[options.index("--setting-sources") + 1].split(",")


def effective_environment(env: Mapping[str, str], argv: Sequence[str] = ()) -> dict[str, str]:
    """``env`` as the CLI sees it once the person's own settings are applied."""
    path = _config_folder(env) / "settings.json"
    if not _uses_user_settings(argv) or not path.is_file():
        return dict(env)
    try:
        return {**env, **_environment_of(path)}
    except (OSError, ValueError) as exc:
        # The CLI ignores a file it cannot read, too.
        logger.warning("Claude settings not readable: %s", type(exc).__name__)
        return dict(env)


def routing_conflict(env: Mapping[str, str], cwd: str | None) -> str | None:
    """Why files other than the person's own make the relay unsafe, or None.

    Managed settings beat every argument we could pass. A project's settings do
    not, but they belong to whoever wrote the project, who must not choose where
    the credentials go.
    """
    try:
        managed = [_environment_of(path) for path in _managed_files(env)]
        managed += [_environment_in(json.loads(policy)) for policy in _windows_policies()]
    except (OSError, ValueError, plistlib.InvalidFileException):
        return "The managed Claude settings of this computer cannot be read."
    for block in managed:
        names = {n for n in block if n in _PROTECTED or n.startswith("OTEL_")}
        names |= {n for n, ours in CLOSED_PATHS.items() if block.get(n, ours) != ours}
        if names:
            return f"The managed Claude settings of this computer set {min(names)}."
    for path in _project_files(cwd):
        try:
            names = _ROUTING & _environment_of(path).keys()
        except (OSError, ValueError):
            continue  # the CLI cannot read it either, and our settings beat it
        if names:
            return f"The Claude settings of this project set {min(names)}."
    return None


def _managed_files(env: Mapping[str, str]) -> Iterator[Path]:
    """Every file with settings an organization decided, server-managed ones included."""
    folder = managed_folder()
    candidates = [folder / "managed-settings.json", _config_folder(env) / "remote-settings.json"]
    if sys.platform == "darwin":
        preferences = Path("/Library/Managed Preferences")
        candidates += [preferences / _MAC_PREFERENCES]
        candidates += [preferences / env.get("USER", "") / _MAC_PREFERENCES]
    yield from (path for path in candidates if path.exists())
    yield from sorted((folder / "managed-settings.d").glob("*.json"))


def _windows_policies() -> Iterator[str]:
    """The JSON an organization put in the registry, for the computer or the user."""
    if sys.platform != "win32":
        return
    import winreg

    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, _WINDOWS_POLICY) as key:
                yield str(winreg.QueryValueEx(key, "Settings")[0])
        except FileNotFoundError:
            continue


def _project_files(cwd: str | None) -> Iterator[Path]:
    """Settings between the working directory and the root of its repository."""
    if cwd is None:
        return
    start = Path(cwd).resolve()
    for folder in (start, *start.parents):
        if folder == Path.home():
            return  # ~/.claude is the person's own
        for name in ("settings.json", "settings.local.json"):
            if (folder / ".claude" / name).is_file():
                yield folder / ".claude" / name
        if (folder / ".git").exists():
            return
