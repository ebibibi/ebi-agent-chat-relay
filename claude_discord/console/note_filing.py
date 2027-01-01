"""The standard job that files notes, run by an optional Ebi Workspace installation (ADR-0061).

The schedules screen always lists this job. What it offers depends on what the Console finds:

- ``missing``: no installation. The screen says what the job does and where to read more.
- ``outdated``: an installation that cannot be asked whether it supports this.
- ``blocked``: something is in the way; ``reason`` is one of :data:`REASONS`.
- ``ready``: the owner can switch it on, without a setting or a restart.
- ``external``: the administrator gave the work to something else, so there is no switch.

The browser never names an installation or a folder. The Console takes the person's own installs
from Claude Code and Codex, refuses one that others can change, and asks it with ``deliver.sh
readiness``, which only reads. An installation is looked up again for every run: an update removes
the folder of the version before it.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import stat
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claude_code_core.claude_plugins import plugin_skill_dirs

from .. import workspace_adapter
from .workspace import Workspace
from .workspace_plan import PLUGIN_ENV

if TYPE_CHECKING:
    from ..routines import Engine

logger = logging.getLogger(__name__)

PLUGIN = "ebi-workspace"
#: Not the ID of the administrator's setting: whoever removes that setting to hand the work to
#: something else must not find it still switched on here.
JOB_ID = "note-filing"
SCHEMA = 1
MANIFEST = Path(".claude-plugin") / "plugin.json"
DELIVER = Path("scripts") / "deliver.sh"
#: One filing pass, and the feature a version needs to be offered.
COMMAND = "consume"
#: Also bring in new contexts without a person's review. They hold AGENTS.md, which instructs
#: agents, so the owner decides. Off until then.
CONTEXTS, CONTEXTS_OPTION = "contexts", "--contexts"
CONTEXTS_SETTING = "note_filing_contexts"
SUPPORT_SECONDS = 15
MAX_ANSWER = 64 * 1024
CACHE_SECONDS = 60
#: A run of another consumer this recent means that it is still in charge.
OTHER_CONSUMER_SECONDS = 15 * 60
#: Clocks of a run and of its record differ by the time it takes to end.
OWN_RUN_SLACK = 5

MISSING, OUTDATED, BLOCKED = "missing", "outdated", "blocked"
READY, EXTERNAL = "ready", "external"
#: The plugin's codes, and which of the Console's :data:`REASONS` explains each.
PLUGIN_REASONS = {
    "python_unavailable": "tools",
    "git_missing": "tools",
    "git_too_old": "tools",
    "not_git": "not_git",
    "no_commits": "not_git",
    "not_repository_root": "folder",
    "linked_worktree": "folder",
    "linked_folder": "folder",
    "branch_required": "branch",
    "wrong_branch": "branch",
    "detached": "branch",
    "identity_missing": "identity",
    "conflict": "busy",
    "operation_pending": "busy",
    "stale_lock": "stale_lock",
    "inspection_timeout": "no_answer",
    "inspection_failed": "no_answer",
    "git_error": "no_answer",
}
#: All the screen can be told, besides those what the Console itself finds.
REASONS = frozenset(PLUGIN_REASONS.values()) | {
    "platform",
    "untrusted",
    "notes_folder",
    "legacy",
    "newer",
    "other_consumer",
    "setting",
    "unknown",
}
_VERSION = re.compile(r"[0-9A-Za-z.+-]{1,40}")


@dataclass(frozen=True)
class Found:
    """What the Console knows about the job's provider."""

    state: str
    reason: str | None = None
    version: str | None = None
    plugin: Path | None = None
    vault: Path | None = None
    consumed_at: float | None = None
    #: Whether new contexts may come in too; None when this version has no such choice.
    contexts: bool | None = None

    def as_dict(self) -> dict[str, str | bool | None]:
        """For the browser: no path."""
        return {
            "state": self.state,
            "reason": self.reason,
            "version": self.version,
            "contexts": self.contexts,
        }


def _codex_installs() -> list[Path]:
    """The plugin folders of Codex, for the plugins its settings have switched on."""
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        plugins = tomllib.loads((home / "config.toml").read_text(encoding="utf-8"))["plugins"]
    except (OSError, ValueError, KeyError):
        return []
    found: list[Path] = []
    for key, settings in plugins.items() if isinstance(plugins, dict) else ():
        name, _, market = key.partition("@")
        if name != PLUGIN or not re.fullmatch(r"[\w-]+", market):
            continue
        if isinstance(settings, dict) and settings.get("enabled") is False:
            continue
        versions = [p for p in (home / "plugins" / "cache" / market / name).glob("*") if p.is_dir()]
        found += sorted(versions, key=lambda p: p.stat().st_mtime, reverse=True)
    return found


def _version(plugin: Path) -> str | None:
    """The version of an Ebi Workspace folder; raises ValueError when it is something else."""
    manifest = json.loads((plugin / MANIFEST).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("name") != PLUGIN:
        raise ValueError("not the plugin")
    version = manifest.get("version")
    return version if isinstance(version, str) and _VERSION.fullmatch(version) else None


def installs() -> list[tuple[Path, str | None]]:
    """Installed copies and their versions: the administrator's choice, else the person's own.

    A plugin that a repository brings along (project scope) is not one of them.
    """
    chosen = os.environ.get(PLUGIN_ENV)
    if chosen:
        candidates = [Path(chosen).expanduser()]
    else:
        skills = plugin_skill_dirs(user_scope_only=True, enabled_only=True)
        candidates = [path.parent for path in skills] + _codex_installs()
    found = []
    for path in candidates:
        try:
            found.append((path.resolve(strict=True), _version(path)))
        except (OSError, RuntimeError, ValueError):
            continue
    return found


def _private_group(gid: int) -> bool:
    """Whether *gid* is the group only this user is in, as many Linux systems set up."""
    import grp
    import pwd

    try:
        group, user = grp.getgrgid(gid), pwd.getpwuid(os.geteuid()).pw_name
    except KeyError:
        return False
    return group.gr_name == user and set(group.gr_mem) <= {user}


def trusted(plugin: Path, vault: Path | None) -> bool:
    """Whether nobody but this user and root can change what would run."""
    if vault is not None and plugin.is_relative_to(vault):
        return False
    if os.name != "posix":
        return True
    try:
        paths = [plugin, *plugin.parents, plugin / "scripts", *(plugin / "scripts").iterdir()]
        for path in paths:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or info.st_uid not in (0, os.geteuid()):
                return False
            # Like /tmp: others may add entries, but not replace this one.
            sticky = path in plugin.parents and info.st_mode & stat.S_ISVTX
            by_group = info.st_mode & stat.S_IWGRP and not _private_group(info.st_gid)
            if (by_group or info.st_mode & stat.S_IWOTH) and not sticky:
                return False
    except OSError:
        return False
    return True


def _epoch(value: Any) -> float | None:
    """The end of a routine's run, which the engine keeps as ISO 8601."""
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError):
        return None


def read_answer(raw: bytes, version: str | None, plugin: Path, vault: Path) -> Found:
    """The plugin's answer. Only known codes get through, never its text."""
    try:
        answer = json.loads(raw) if len(raw) <= MAX_ANSWER else None
    except (ValueError, RecursionError):
        answer = None
    if not isinstance(answer, dict):
        return Found(BLOCKED, "no_answer", version)
    schema, features = answer.get("schema"), answer.get("features")
    if type(schema) is int and schema > SCHEMA:
        return Found(BLOCKED, "newer", version)
    reasons = answer.get("reasons")
    code = reasons[0] if isinstance(reasons, list) and reasons else None
    reason = PLUGIN_REASONS.get(code, "unknown") if isinstance(code, str) else "unknown"
    if schema == SCHEMA and reason == "tools":
        return Found(BLOCKED, reason, version)
    # An older version answers any question it does not know with a status and no schema.
    if schema != SCHEMA or not isinstance(features, list) or COMMAND not in features:
        return Found(OUTDATED, None, version)
    choice = False if CONTEXTS in features else None
    if answer.get("status") == "ready":
        last = answer.get("last_pass")
        at = last if type(last) is int else None
        return Found(READY, None, version, plugin, vault, at, choice)
    # It can run here: a passing obstacle is the consumer's to report, not a reason to stop it.
    return Found(BLOCKED, reason, version, plugin, vault, contexts=choice)


class NoteFiling:
    def __init__(self, workspace: Workspace, engine: Engine, settings: Callable[[], Any]) -> None:
        self._settings = settings
        self._workspace = workspace
        self._engine = engine
        self._lock = asyncio.Lock()
        self._cached: tuple[float, Found] | None = None
        owner = os.environ.get("CCDB_WORKSPACE_CONSUMER")
        self._external = bool(owner) and owner != "console"
        self._configured = owner == "console"

    @property
    def job_id(self) -> str:
        return workspace_adapter.CONFIGURED_ID if self._configured else JOB_ID

    def register(self) -> None:
        """One owner at a time: the administrator's setting, or the switch on the screen."""
        if self._configured:
            workspace_adapter.register_workspace_delivery(self._engine.add)
        elif not self._external:
            handler = workspace_adapter.consumer(self._locate)
            self._engine.add(JOB_ID, handler, name="File notes", **workspace_adapter.TIMING)
            self._engine.guards[JOB_ID] = self._usable

    async def status(self) -> Found:
        """What the screen shows; an installation is asked at most once a minute."""
        if self._external:
            return Found(EXTERNAL)
        if self._configured:
            ready = self.job_id in self._engine.builtins
            return Found(READY) if ready else Found(BLOCKED, "setting")
        async with self._lock:
            if self._cached is None or time.monotonic() - self._cached[0] >= CACHE_SECONDS:
                self._cached = (time.monotonic(), await self._look())
            found = self._cached[1]
        if found.contexts is not None:
            repo = self._settings()
            chosen = await repo.get(CONTEXTS_SETTING) if repo is not None else None
            found = replace(found, contexts=chosen == "1")
        if self._other(found):
            return Found(BLOCKED, "other_consumer", found.version, contexts=found.contexts)
        return found

    async def choose_contexts(self, on: bool) -> bool:
        """Store the owner's choice; False when there is nothing to choose here."""
        repo = self._settings()
        if repo is None or (await self.status()).contexts is None:
            return False
        await repo.set(CONTEXTS_SETTING, "1" if on else "0")
        return True

    async def _usable(self) -> bool:
        return (await self.status()).state == READY

    async def _locate(self) -> workspace_adapter.Pass | None:
        found = await self.status()
        if found.plugin is None or found.vault is None:
            return None
        command = (COMMAND, CONTEXTS_OPTION) if found.contexts else (COMMAND,)
        return workspace_adapter.Pass(found.plugin, found.vault, command)

    def _other(self, found: Found) -> bool:
        """Whether something else files the notes: a recent run that is not one of ours."""
        at = found.consumed_at
        if at is None or time.time() - at >= OTHER_CONSUMER_SECONDS:
            return False
        state = self._engine.state.get(JOB_ID)
        if state is None:
            return True
        if state["enabled"] or JOB_ID in self._engine.active:
            return False
        ends = [_epoch(run["finished_at"]) for run in state["history"][:1]]
        return not any(end is not None and at <= end + OWN_RUN_SLACK for end in ends)

    async def _look(self) -> Found:
        platform = None if os.name == "posix" else "platform"
        found = await asyncio.to_thread(installs)
        if not found:
            return Found(MISSING, platform)
        vault = self._workspace.root
        if vault is None:
            vault = (await asyncio.to_thread(Workspace.discover)).root
        answers = []
        for plugin, version in found:
            answer = await self._ask(plugin, version, vault, platform)
            if answer.state == READY:
                return answer
            answers.append(answer)
        # The one that got furthest says most about what to do.
        return next((a for a in answers if a.state == BLOCKED), answers[0])

    async def _ask(
        self, plugin: Path, version: str | None, vault: Path | None, platform: str | None
    ) -> Found:
        if not (plugin / DELIVER).is_file():
            return Found(OUTDATED, platform, version)
        if platform:
            return Found(BLOCKED, platform, version)
        if not await asyncio.to_thread(trusted, plugin, vault):
            return Found(BLOCKED, "untrusted", version)
        if vault is None:
            return Found(BLOCKED, "notes_folder", version)
        env = workspace_adapter.environment(vault)
        try:
            async with asyncio.timeout(SUPPORT_SECONDS):
                command = ("bash", str(plugin / DELIVER), "readiness")
                code, raw = await workspace_adapter.run(env, plugin, *command)
                answer = read_answer(raw, version, plugin, vault)
                if answer.state == READY and await workspace_adapter.legacy_requests(env, vault):
                    return replace(answer, state=BLOCKED, reason="legacy")
        except (OSError, TimeoutError) as exc:
            logger.warning("note filing: the installed plugin did not answer: %s", type(exc))
            return Found(BLOCKED, "no_answer", version)
        if code not in (0, 1):  # 1: it answered that something is in the way
            logger.warning("note filing: the installed plugin answered with exit code %d", code)
            return Found(BLOCKED, "no_answer", version)
        return answer
