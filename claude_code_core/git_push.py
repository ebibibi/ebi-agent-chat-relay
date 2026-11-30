"""Push an agent's branch with a git credential only the relay holds.

With secret isolation (``CCDB_AGENT_USER``, ADR-0031) the agent has no git
credential and cannot read the relay's. It can commit; pushing is done here, on
its behalf. The obvious implementation is the dangerous one: running
``git push`` *as the relay* inside the agent's repository would read the
agent-controlled ``.git/config`` and hooks (``core.fsmonitor``,
``core.sshCommand``, ``credential.helper``, ``pre-push``, ``url.*.insteadOf``)
and execute whatever the agent wrote there with the relay's privileges and
environment. So the relay never runs git in the agent's repository:

1. **As the agent** (the same ``setpriv`` drop as the CLI), ``git bundle create``
   writes the branch to stdout. Whatever the repository's config does, it does
   as the agent. The relay receives bytes.
2. **As the relay**, in a bare mirror it owns and nobody else writes, the bundle
   is fetched with object checking on. A bundle is data, the same as a fetch
   from an untrusted remote.
3. **As the relay**, the commit is pushed from the mirror to the remote, never
   with ``+`` (no force), to ``refs/heads/<branch>`` only, and only to a remote
   URL that starts with an operator-allowed prefix. The relay's own git
   credential configuration authenticates; it is never passed to the agent.

Off unless ``CCDB_GIT_PUSH_REMOTES`` is set, and only available with secret
isolation on: without it the agent already runs as the relay's user, holds the
relay's credentials, and a push endpoint would add nothing but surface.
See ``docs/secret-isolation.md``.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import os
import re
import signal
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

REMOTES_ENV = "CCDB_GIT_PUSH_REMOTES"
MIRROR_DIR_ENV = "CCDB_GIT_PUSH_MIRROR_DIR"
PROTECTED_ENV = "CCDB_GIT_PUSH_PROTECTED"
MAX_BUNDLE_ENV = "CCDB_GIT_PUSH_MAX_BUNDLE_MB"

DEFAULT_PROTECTED = ("main", "master")
DEFAULT_MAX_BUNDLE_MB = 512
GIT_TIMEOUT_SECONDS = 300.0

# Conservative subset of git-check-ref-format: what branch names actually look like.
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")


class PushRefusedError(Exception):
    """The request is not allowed (bad input, policy). Maps to a 4xx answer."""


class PushFailedError(Exception):
    """git itself failed (network, rejection, unreadable repository). Maps to 502."""


@dataclass(frozen=True)
class GitPushConfig:
    remote_prefixes: tuple[str, ...]
    mirror_dir: str
    protected: frozenset[str]
    max_bundle_bytes: int

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> GitPushConfig | None:
        """``None`` when the operator did not enable relay-side pushes."""
        source = os.environ if env is None else env
        prefixes = tuple(
            part.strip() for part in (source.get(REMOTES_ENV) or "").split(",") if part.strip()
        )
        if not prefixes:
            return None
        state = source.get("XDG_STATE_HOME") or os.path.join(
            source.get("HOME") or str(Path.home()), ".local", "state"
        )
        mirror = (source.get(MIRROR_DIR_ENV) or "").strip() or os.path.join(
            state, "ccdb", "git-push"
        )
        raw_protected = source.get(PROTECTED_ENV)
        protected = (
            DEFAULT_PROTECTED
            if raw_protected is None
            else tuple(p.strip() for p in raw_protected.split(",") if p.strip())
        )
        try:
            max_mb = int(source.get(MAX_BUNDLE_ENV) or DEFAULT_MAX_BUNDLE_MB)
        except ValueError:
            max_mb = DEFAULT_MAX_BUNDLE_MB
        return cls(
            remote_prefixes=prefixes,
            mirror_dir=os.path.abspath(mirror),
            protected=frozenset(protected),
            max_bundle_bytes=max(1, max_mb) * 1024 * 1024,
        )


@dataclass(frozen=True)
class PushResult:
    remote: str
    branch: str
    commit: str
    output: str


def validate_branch(branch: str, protected: frozenset[str]) -> str:
    if not _BRANCH_RE.match(branch) or ".." in branch or "//" in branch or "@{" in branch:
        raise PushRefusedError(f"{branch!r} is not an acceptable branch name.")
    if branch.endswith((".lock", "/", ".")) or "/." in branch:
        raise PushRefusedError(f"{branch!r} is not an acceptable branch name.")
    if branch in protected:
        raise PushRefusedError(f"Pushing to the protected branch {branch!r} is not allowed.")
    return branch


_ENCODED_SEPARATOR_RE = re.compile(r"%(2e|2f|5c)", re.IGNORECASE)
_SCHEMES = frozenset({"https", "http", "ssh", "git", "file"})


def _remote_path(url: str) -> str:
    """The path part of a URL or of scp-like ``user@host:path`` syntax."""
    if "://" in url:
        parts = urlsplit(url)
        if parts.scheme.lower() not in _SCHEMES:
            raise PushRefusedError(f"The remote scheme {parts.scheme!r} is not allowed.")
        if parts.query or parts.fragment:
            raise PushRefusedError("The remote URL must not have a query or fragment.")
        if parts.scheme.lower() in ("http", "https") and "@" in parts.netloc:
            raise PushRefusedError("The remote URL must not carry a user name or credential.")
        return parts.path
    if ":" not in url:
        raise PushRefusedError("The remote must be a URL or user@host:path.")
    return url.split(":", 1)[1]


def _matches_prefix(url: str, prefix: str) -> bool:
    """Whole-segment prefix match: ``.../owner`` must not admit ``.../owner-evil``."""
    if url == prefix:
        return True
    if not url.startswith(prefix):
        return False
    return prefix.endswith(("/", ":")) or url[len(prefix)] == "/"


def validate_remote(url: str, prefixes: Sequence[str]) -> str:
    """Refuse anything but a plain remote under an allowed prefix.

    A string prefix check alone is bypassable (``https://host/owner/../other``),
    so the path is checked segment by segment first: no ``.`` or ``..``, no
    empty segment, no backslash and no percent-encoded dot, slash or backslash.
    With those gone, a whole-segment prefix match is a real path prefix.
    """
    url = url.strip()
    if not url or any(ch.isspace() or ord(ch) < 32 for ch in url) or url.startswith("-"):
        raise PushRefusedError("The remote URL is empty or contains forbidden characters.")
    if "::" in url or "\\" in url or _ENCODED_SEPARATOR_RE.search(url):
        raise PushRefusedError("The remote URL contains a remote helper or an encoded separator.")
    segments = _remote_path(url).strip("/").split("/")
    if any(segment in ("", ".", "..") for segment in segments):
        raise PushRefusedError("The remote path must not contain empty, '.' or '..' segments.")
    if not any(_matches_prefix(url, prefix) for prefix in prefixes):
        raise PushRefusedError(f"The remote {url!r} is not in {REMOTES_ENV}.")
    return url


def _relay_git_env() -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    return env


def _decode(data: bytes | None) -> str:
    return (data or b"").decode("utf-8", errors="replace").strip()


async def _run(
    argv: Sequence[str],
    *,
    env: Mapping[str, str],
    cwd: str | None = None,
    timeout: float = GIT_TIMEOUT_SECONDS,
) -> tuple[int, str, str]:
    """Run ``argv`` and return (exit code, stdout, stderr); 124 on timeout."""
    process = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=dict(env),
        cwd=cwd,
    )
    try:
        out, err = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except TimeoutError:
        process.kill()
        await process.wait()
        return 124, "", f"timed out after {timeout:.0f}s"
    return process.returncode or 0, _decode(out), _decode(err)


EXCEEDED = -1
_STDERR_LIMIT = 64 * 1024


def _kill_group(process: asyncio.subprocess.Process) -> None:
    """Kill the process and everything it started in its session."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(process.pid, signal.SIGKILL)
    with contextlib.suppress(ProcessLookupError):
        process.kill()


async def _run_to_file(
    argv: Sequence[str],
    *,
    env: Mapping[str, str],
    cwd: str,
    path: str,
    limit: int,
    timeout: float = GIT_TIMEOUT_SECONDS,
) -> tuple[int, str]:
    """Stream stdout into ``path``, killing the process group once it passes ``limit`` bytes.

    Returns (exit code, stderr); :data:`EXCEEDED` when the limit stopped it.
    The cap is enforced while the bytes arrive, so an agent cannot make the
    relay write more than ``limit`` to disk. The process gets its own session,
    so killing it also kills the children (git's pack-objects) that would
    otherwise keep the pipes open, and at most ``_STDERR_LIMIT`` bytes of
    stderr are kept.
    """
    process = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=dict(env),
        cwd=cwd,
        start_new_session=True,
    )
    stdout, stderr = process.stdout, process.stderr
    if stdout is None or stderr is None:  # pragma: no cover - PIPE always sets both
        raise PushFailedError("Could not read the agent's output.")
    exceeded = False

    async def copy() -> None:
        nonlocal exceeded
        written = 0
        with open(path, "wb") as handle:
            while chunk := await stdout.read(64 * 1024):
                written += len(chunk)
                if written > limit:
                    exceeded = True
                    _kill_group(process)
                    return
                handle.write(chunk)

    async def read_stderr() -> bytes:
        kept = await stderr.read(_STDERR_LIMIT)
        while await stderr.read(64 * 1024):  # drain the rest without keeping it
            pass
        return kept

    try:
        _, err = await asyncio.wait_for(asyncio.gather(copy(), read_stderr()), timeout=timeout)
        await asyncio.wait_for(process.wait(), timeout=10)
    except TimeoutError:
        _kill_group(process)
        await process.wait()
        return 124, f"timed out after {timeout:.0f}s"
    if exceeded:
        return EXCEEDED, ""
    return process.returncode or 0, _decode(err)


def _first_lines(text: str, limit: int = 3) -> str:
    return " / ".join(line for line in text.splitlines()[:limit] if line.strip())[:500]


class GitPusher:
    """Reads a branch as the agent, pushes it as the relay. One instance per process."""

    def __init__(
        self,
        config: GitPushConfig,
        *,
        agent_prefix: Sequence[str],
        agent_env: Mapping[str, str],
        git: str = "git",
    ) -> None:
        # ``agent_prefix`` is the privilege drop (setpriv ... --) that makes a
        # command run as the agent; ``agent_env`` is the agent's environment.
        self._config = config
        self._agent_prefix = tuple(agent_prefix)
        self._agent_env = dict(agent_env)
        self._git = git
        self._locks: dict[str, asyncio.Lock] = {}

    async def _as_agent(self, repo: str, args: Sequence[str]) -> tuple[int, str, str]:
        argv = [*self._agent_prefix, self._git, "-C", repo, *args]
        return await _run(argv, env=self._agent_env, cwd=repo)

    async def origin_url(self, repo: str) -> str:
        code, out, _ = await self._as_agent(repo, ["config", "--get", "remote.origin.url"])
        if code != 0 or not out:
            raise PushRefusedError("The repository has no origin remote; name the remote URL.")
        return out.splitlines()[0]

    def _mirror_for(self, remote: str) -> str:
        digest = hashlib.sha256(remote.encode()).hexdigest()[:24]
        return os.path.join(self._config.mirror_dir, f"{digest}.git")

    async def _ensure_mirror(self, mirror: str, env: Mapping[str, str]) -> None:
        if os.path.isdir(os.path.join(mirror, "objects")):
            return
        os.makedirs(self._config.mirror_dir, mode=0o700, exist_ok=True)
        code, _, err = await _run([self._git, "init", "--bare", "--quiet", mirror], env=env)
        if code != 0:
            raise PushFailedError(f"Could not create the relay's mirror ({_first_lines(err)}).")

    async def push(self, repo: str, branch: str, remote: str | None = None) -> PushResult:
        if not os.path.isabs(repo):
            raise PushRefusedError("The repository path must be absolute.")
        branch = validate_branch(branch, self._config.protected)
        url = validate_remote(remote or await self.origin_url(repo), self._config.remote_prefixes)
        mirror = self._mirror_for(url)
        lock = self._locks.setdefault(mirror, asyncio.Lock())
        async with lock:
            return await self._push_locked(repo, branch, url, mirror)

    async def _push_locked(self, repo: str, branch: str, url: str, mirror: str) -> PushResult:
        relay_env = _relay_git_env()
        await self._ensure_mirror(mirror, relay_env)
        with tempfile.TemporaryDirectory(prefix="ccdb-push-", dir=self._config.mirror_dir) as tmp:
            bundle = os.path.join(tmp, "branch.bundle")
            # 1. As the agent: the branch as a bundle on stdout, capped as it streams.
            code, err = await _run_to_file(
                [
                    *self._agent_prefix,
                    self._git,
                    "-C",
                    repo,
                    "bundle",
                    "create",
                    "-",
                    f"refs/heads/{branch}",
                ],
                env=self._agent_env,
                cwd=repo,
                path=bundle,
                limit=self._config.max_bundle_bytes,
            )
            if code == EXCEEDED:
                raise PushRefusedError("The branch is larger than CCDB_GIT_PUSH_MAX_BUNDLE_MB.")
            if code != 0:
                raise PushFailedError(
                    f"Could not read {branch!r} from the repository "
                    f"({_first_lines(err) or f'exit code {code}'})."
                )
            # 2. As the relay, in its own mirror: fetch the data, objects checked.
            incoming = f"refs/ccdb-incoming/{branch}"
            code, _, err = await _run(
                [
                    self._git,
                    "-C",
                    mirror,
                    "-c",
                    "fetch.fsckObjects=true",
                    "-c",
                    "transfer.fsckObjects=true",
                    "fetch",
                    "--no-tags",
                    "--quiet",
                    bundle,
                    f"+refs/heads/{branch}:{incoming}",
                ],
                env=relay_env,
            )
            if code != 0:
                raise PushFailedError(f"The bundle was rejected ({_first_lines(err)}).")
        code, sha, err = await _run([self._git, "-C", mirror, "rev-parse", incoming], env=relay_env)
        if code != 0 or not _SHA_RE.match(sha):
            raise PushFailedError("The pushed branch could not be resolved in the mirror.")
        # 3. As the relay: no force, one ref, the validated URL, the relay's credentials.
        code, out, err = await _run(
            [
                self._git,
                "-C",
                mirror,
                "push",
                "--porcelain",
                "--no-verify",
                "--",
                url,
                f"{sha}:refs/heads/{branch}",
            ],
            env=relay_env,
        )
        if code != 0:
            raise PushFailedError(f"git push was refused ({_first_lines(err or out)}).")
        logger.info("Relay-side push: %s -> %s %s", sha[:12], url, branch)
        return PushResult(remote=url, branch=branch, commit=sha, output=_first_lines(out, 5))
