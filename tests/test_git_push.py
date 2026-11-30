"""Relay-side git push: the relay pushes an agent's branch without trusting its repository.

These run as one user (``agent_prefix=()``), which is enough to pin the policy
and to show that nothing in the agent's repository configuration runs during a
push. ``test_secret_isolation_e2e.py`` repeats the push with a real second uid.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from aiohttp.test_utils import make_mocked_request

from claude_code_core.git_push import (
    GitPushConfig,
    GitPusher,
    PushFailedError,
    PushRefusedError,
    validate_branch,
    validate_remote,
)
from claude_discord.ext.git_push_api import handle_git_push

IDENTITY = ["-c", "user.name=agent", "-c", "user.email=agent@example.invalid"]


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *IDENTITY, *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def repos(tmp_path: Path) -> dict[str, Path]:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "--quiet", str(remote)], check=True)
    agent = tmp_path / "agent-repo"
    agent.mkdir()
    git("init", "--quiet", "-b", "main", cwd=agent)
    (agent / "a.txt").write_text("one\n")
    git("add", "a.txt", cwd=agent)
    git("commit", "--quiet", "-m", "one", cwd=agent)
    git("checkout", "--quiet", "-b", "feat/x", cwd=agent)
    (agent / "a.txt").write_text("two\n")
    git("commit", "--quiet", "-am", "two", cwd=agent)
    return {"remote": remote, "agent": agent, "mirrors": tmp_path / "mirrors"}


def pusher(repos: dict[str, Path], **overrides: object) -> GitPusher:
    config = GitPushConfig(
        remote_prefixes=(f"file://{repos['remote'].parent}/",),
        mirror_dir=str(repos["mirrors"]),
        protected=frozenset({"main", "master"}),
        max_bundle_bytes=10 * 1024 * 1024,
    )
    for key, value in overrides.items():
        object.__setattr__(config, key, value)
    return GitPusher(config, agent_prefix=(), agent_env=dict(os.environ))


def remote_url(repos: dict[str, Path]) -> str:
    return f"file://{repos['remote']}"


def remote_head(repos: dict[str, Path], branch: str) -> str:
    return git("rev-parse", f"refs/heads/{branch}", cwd=repos["remote"])


class TestPush:
    async def test_pushes_the_branch(self, repos: dict[str, Path]) -> None:
        result = await pusher(repos).push(str(repos["agent"]), "feat/x", remote_url(repos))
        assert result.commit == git("rev-parse", "HEAD", cwd=repos["agent"])
        assert remote_head(repos, "feat/x") == result.commit

    async def test_uses_origin_when_no_remote_is_named(self, repos: dict[str, Path]) -> None:
        git("remote", "add", "origin", remote_url(repos), cwd=repos["agent"])
        result = await pusher(repos).push(str(repos["agent"]), "feat/x")
        assert remote_head(repos, "feat/x") == result.commit

    async def test_never_forces(self, repos: dict[str, Path]) -> None:
        first = await pusher(repos).push(str(repos["agent"]), "feat/x", remote_url(repos))
        git("commit", "--quiet", "--amend", "-m", "rewritten", cwd=repos["agent"])
        with pytest.raises(PushFailedError, match="refused"):
            await pusher(repos).push(str(repos["agent"]), "feat/x", remote_url(repos))
        assert remote_head(repos, "feat/x") == first.commit

    async def test_follow_up_commits_fast_forward(self, repos: dict[str, Path]) -> None:
        await pusher(repos).push(str(repos["agent"]), "feat/x", remote_url(repos))
        (repos["agent"] / "a.txt").write_text("three\n")
        git("commit", "--quiet", "-am", "three", cwd=repos["agent"])
        result = await pusher(repos).push(str(repos["agent"]), "feat/x", remote_url(repos))
        assert remote_head(repos, "feat/x") == result.commit

    async def test_agent_repository_configuration_never_runs(
        self, repos: dict[str, Path], tmp_path: Path
    ) -> None:
        marker = tmp_path / "pwned"
        hooks = tmp_path / "evil-hooks"
        hooks.mkdir()
        for name in ("pre-push", "post-checkout", "reference-transaction"):
            hook = hooks / name
            hook.write_text(f"#!/bin/sh\necho {name} >> {marker}\n")
            hook.chmod(0o755)
        agent = repos["agent"]
        git("config", "core.hooksPath", str(hooks), cwd=agent)
        git("config", "core.fsmonitor", f"echo fsmonitor >> {marker}", cwd=agent)
        git("config", "core.sshCommand", f"echo ssh >> {marker}", cwd=agent)
        git("config", "credential.helper", f"!echo helper >> {marker}", cwd=agent)
        git(
            "config", f"url.file://{tmp_path}/elsewhere.git.insteadOf", remote_url(repos), cwd=agent
        )
        result = await pusher(repos).push(str(agent), "feat/x", remote_url(repos))
        assert remote_head(repos, "feat/x") == result.commit  # the insteadOf did not redirect
        assert not marker.exists(), marker.read_text()

    async def test_oversized_bundle_is_refused(self, repos: dict[str, Path]) -> None:
        with pytest.raises(PushRefusedError, match="larger"):
            await pusher(repos, max_bundle_bytes=10).push(
                str(repos["agent"]), "feat/x", remote_url(repos)
            )

    async def test_relative_path_is_refused(self, repos: dict[str, Path]) -> None:
        with pytest.raises(PushRefusedError, match="absolute"):
            await pusher(repos).push("agent-repo", "feat/x", remote_url(repos))


class TestPolicy:
    @pytest.mark.parametrize(
        "branch",
        ["main", "master", "-f", "a..b", "x.lock", "a//b", "x@{1}", "", "refs/heads/../x", "a b"],
    )
    def test_bad_or_protected_branches(self, branch: str) -> None:
        with pytest.raises(PushRefusedError):
            validate_branch(branch, frozenset({"main", "master"}))

    def test_good_branch(self) -> None:
        assert validate_branch("feat/issue-1614-push", frozenset({"main"})) == (
            "feat/issue-1614-push"
        )

    @pytest.mark.parametrize(
        "url",
        [
            "https://github.com/someone-else/repo.git",
            "https://x:token@github.com/owner/repo.git",
            "ext::sh -c touch% /tmp/pwned",
            "--upload-pack=touch /tmp/pwned",
            "https://github.com/owner/repo.git\nhttps://evil",
            "",
            # Path tricks a plain string prefix check would let through.
            "https://github.com/owner/../someone-else/repo.git",
            "https://github.com/owner/./../someone-else/repo.git",
            "https://github.com/owner/%2e%2e/someone-else/repo.git",
            "https://github.com/owner%2f..%2fsomeone-else/repo.git",
            "https://github.com/owner-evil/repo.git",
            "https://github.com/owner//repo.git",
            "https://github.com/owner\\..\\x/repo.git",
            "https://github.com/owner/repo.git?x=1",
            "fd::17",
            "javascript://github.com/owner/repo.git",
        ],
    )
    def test_refused_remotes(self, url: str) -> None:
        with pytest.raises(PushRefusedError):
            validate_remote(url, ("https://github.com/owner/",))

    def test_allowed_remote(self) -> None:
        url = "https://github.com/owner/repo.git"
        assert validate_remote(url, ("https://github.com/owner/",)) == url

    def test_prefix_without_trailing_slash_matches_whole_segments(self) -> None:
        url = "https://github.com/owner/repo.git"
        assert validate_remote(url, ("https://github.com/owner",)) == url
        with pytest.raises(PushRefusedError):
            validate_remote("https://github.com/owner-evil/r.git", ("https://github.com/owner",))

    def test_scp_like_remote(self) -> None:
        url = "git@github.com:owner/repo.git"
        assert validate_remote(url, ("git@github.com:owner/",)) == url
        with pytest.raises(PushRefusedError):
            validate_remote("git@github.com:owner/../x/r.git", ("git@github.com:owner/",))

    def test_config_off_without_remotes(self) -> None:
        assert GitPushConfig.from_env({}) is None

    def test_config_defaults(self) -> None:
        config = GitPushConfig.from_env(
            {"CCDB_GIT_PUSH_REMOTES": "https://github.com/owner/", "HOME": "/srv/relay"}
        )
        assert config is not None
        assert config.protected == frozenset({"main", "master"})
        assert config.mirror_dir == "/srv/relay/.local/state/ccdb/git-push"


class TestEndpoint:
    async def test_not_enabled(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("CCDB_GIT_PUSH_REMOTES", raising=False)
        response = await handle_git_push(make_mocked_request("POST", "/api/git/push"))
        assert response.status == 404

    async def test_needs_secret_isolation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("CCDB_GIT_PUSH_REMOTES", "https://github.com/owner/")
        monkeypatch.delenv("CCDB_AGENT_USER", raising=False)
        response = await handle_git_push(make_mocked_request("POST", "/api/git/push"))
        assert response.status == 409
        assert b"CCDB_AGENT_USER" in response.body  # type: ignore[operator]


class TestStreamingCap:
    async def test_cap_kills_children_that_hold_the_pipes(self, tmp_path: Path) -> None:
        import time

        from claude_code_core.git_push import EXCEEDED, _run_to_file

        started = time.monotonic()
        code, _ = await _run_to_file(
            ["sh", "-c", "yes >&2 & yes"],  # a child floods stderr, the parent stdout
            env={"PATH": "/usr/bin:/bin"},
            cwd=str(tmp_path),
            path=str(tmp_path / "out"),
            limit=1024,
            timeout=20,
        )
        assert code == EXCEEDED
        assert time.monotonic() - started < 10  # not the timeout: the whole group died
        assert (tmp_path / "out").stat().st_size <= 1024
