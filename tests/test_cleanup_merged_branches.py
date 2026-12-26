"""Tests for scripts/cleanup_merged_branches.py.

The script runs as the workflow runs it. ``gh`` is a fake that answers from files; ``git`` is
real and talks to a throwaway bare repository, so deletions are really carried out there.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "cleanup_merged_branches.py"
REPO = "octo/relay"

# Applies the script's own --jq filter, so the filters are tested as well.
FAKE_GH = """#!/bin/bash
path="$5"; filter="$7"
case "$path" in
  "repos/octo/relay") name=repo ;;
  "repos/octo/relay/branches?per_page=100") name=branches ;;
  "repos/octo/relay/pulls?state=closed&per_page=100") name=closed ;;
  "repos/octo/relay/pulls?state=open&per_page=100") name=open ;;
  *) echo "unexpected call: $*" >&2; exit 9 ;;
esac
if [ ! -f "$FAKE_GH_DIR/$name.json" ]; then echo "HTTP 502" >&2; exit 1; fi
if [ "$name" = open ] && [ -f "$FAKE_GH_DIR/race.sh" ]; then
  bash "$FAKE_GH_DIR/race.sh" >&2 || exit 8
fi
jq -c -r "$filter" "$FAKE_GH_DIR/$name.json"
"""


def _git(cwd: Path, *args: str) -> str:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    result = subprocess.run(
        ["git", *identity, *args], cwd=cwd, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


@dataclass
class Sandbox:
    base: Path

    @property
    def remote(self) -> Path:
        return self.base / "remote.git"

    @property
    def checkout(self) -> Path:
        return self.base / "checkout"

    @property
    def api(self) -> Path:
        return self.base / "api"

    def commit(self, message: str) -> str:
        _git(self.checkout, "commit", "-q", "--allow-empty", "-m", message)
        return _git(self.checkout, "rev-parse", "HEAD")

    def push(self, *names: str, sha: str = "HEAD") -> None:
        refs = [f"{sha}:refs/heads/{name}" for name in names]
        _git(self.checkout, "push", "-q", "--force", "origin", *refs)

    def heads(self) -> dict[str, str]:
        lines = _git(self.remote, "for-each-ref", "--format=%(refname:lstrip=2) %(objectname)")
        return dict(line.split(" ") for line in lines.splitlines())

    def answer(self, name: str, value: object) -> None:
        (self.api / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")

    def run(
        self, *args: str, protected: tuple[str, ...] = ()
    ) -> tuple[subprocess.CompletedProcess[str], str]:
        """Run the script against the current remote. Returns the process and its step output."""
        self.answer(
            "branches",
            [
                {"name": name, "commit": {"sha": sha}, "protected": name in protected}
                for name, sha in self.heads().items()
            ],
        )
        output = self.base / "output"
        output.write_text("", encoding="utf-8")
        env = {
            **os.environ,  # CI's Python does not start without LD_LIBRARY_PATH
            "PATH": f"{self.base / 'bin'}{os.pathsep}{os.environ['PATH']}",
            "HOME": str(self.base),
            "FAKE_GH_DIR": str(self.api),
            "GITHUB_OUTPUT": str(output),
        }
        process = subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", REPO, *args],
            cwd=self.checkout,
            env=env,
            capture_output=True,
            text=True,
        )
        return process, output.read_text(encoding="utf-8")


def _pr(
    head: str,
    sha: str,
    *,
    merged: bool = True,
    repo: str | None = REPO,
    base: str = "main",
) -> dict[str, object]:
    return {
        "head": {"ref": head, "sha": sha, "repo": {"full_name": repo} if repo else None},
        "base": {"ref": base},
        "merged_at": "2026-01-01T00:00:00Z" if merged else None,
    }


@pytest.fixture
def sandbox(tmp_path: Path) -> Sandbox:
    box = Sandbox(tmp_path)
    box.api.mkdir()
    (tmp_path / "bin").mkdir()
    gh = tmp_path / "bin" / "gh"
    gh.write_text(FAKE_GH, encoding="utf-8")
    gh.chmod(0o755)
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(box.remote))
    _git(tmp_path, "init", "-q", "-b", "main", str(box.checkout))
    _git(box.checkout, "remote", "add", "origin", str(box.remote))
    box.commit("init")
    box.push("main")
    box.answer("repo", {"default_branch": "main"})
    box.answer("open", [])
    return box


def test_deletes_a_merged_branch(sandbox: Sandbox) -> None:
    sha = sandbox.commit("work")
    sandbox.push("fix/done")
    sandbox.answer("closed", [_pr("fix/done", sha)])

    process, output = sandbox.run()

    assert process.returncode == 0, process.stderr
    assert set(sandbox.heads()) == {"main"}
    assert output == "deleted=1\n"
    assert sha in process.stdout  # enough to restore the branch


def test_a_longer_branch_name_is_not_mistaken_for_a_deleted_one(sandbox: Sandbox) -> None:
    """The failure of the old workflow: v5.2.1 was gone, but v5.2.14 made it look present."""
    old = sandbox.commit("old")
    new = sandbox.commit("new")
    sandbox.push("auto/bump-v5.2.14", "fix/done")
    sandbox.answer("closed", [_pr("auto/bump-v5.2.1", old), _pr("fix/done", new)])

    process, _ = sandbox.run()

    assert process.returncode == 0, process.stderr
    assert set(sandbox.heads()) == {"main", "auto/bump-v5.2.14"}


def test_keeps_everything_that_may_still_be_needed(sandbox: Sandbox) -> None:
    merged = sandbox.commit("merged")
    later = sandbox.commit("pushed after the merge")
    kept = [
        "closed-unmerged",
        "from-a-fork",
        "from-a-deleted-fork",
        "merged-elsewhere",
        "open-head",
        "open-base",
        "no-pull-request",
        "guarded",
        "release/1.0",
        "develop",
    ]
    sandbox.push(*kept, sha=merged)
    sandbox.push("reused", sha=later)
    sandbox.answer(
        "closed",
        [
            _pr("closed-unmerged", merged, merged=False),
            _pr("from-a-fork", merged, repo="someone/relay"),
            _pr("from-a-deleted-fork", merged, repo=None),
            _pr("merged-elsewhere", merged, base="open-base"),
            *[_pr(name, merged) for name in ("open-head", "open-base", "guarded", "reused")],
            *[_pr(name, merged) for name in ("main", "release/1.0", "develop")],
        ],
    )
    sandbox.answer("open", [_pr("open-head", merged, merged=False, base="open-base")])

    process, output = sandbox.run(protected=("guarded",))

    assert process.returncode == 0, process.stderr
    assert set(sandbox.heads()) == {"main", "reused", *kept}
    assert output == "deleted=0\n"


def test_changes_made_during_the_run_are_respected(sandbox: Sandbox) -> None:
    sha = sandbox.commit("work")
    sandbox.push("a-gone", "b-moved", "c-done")
    newer = sandbox.commit("newer work")
    sandbox.push("spare")
    sandbox.answer("closed", [_pr(name, sha) for name in ("a-gone", "b-moved", "c-done")])
    (sandbox.api / "race.sh").write_text(
        f"git --git-dir='{sandbox.remote}' update-ref -d refs/heads/a-gone\n"
        f"git --git-dir='{sandbox.remote}' update-ref refs/heads/b-moved {newer}\n",
        encoding="utf-8",
    )

    process, output = sandbox.run()

    assert process.returncode == 0, process.stderr
    assert "gone: a-gone" in process.stdout
    assert "moved: b-moved" in process.stdout
    assert sandbox.heads()["b-moved"] == newer
    assert "c-done" not in sandbox.heads()
    assert output == "deleted=1\n"


def test_a_refused_deletion_does_not_stop_the_rest_but_fails_the_run(sandbox: Sandbox) -> None:
    sha = sandbox.commit("work")
    sandbox.push("a-refused", "b-done")
    sandbox.answer("closed", [_pr("a-refused", sha), _pr("b-done", sha)])
    hook = sandbox.remote / "hooks" / "update"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(
        '#!/bin/sh\nif [ "$1" = refs/heads/a-refused ]; then echo "not allowed" >&2; exit 1; fi\n',
        encoding="utf-8",
    )
    hook.chmod(0o755)

    process, output = sandbox.run()

    assert process.returncode == 1
    assert "failed: a-refused" in process.stdout
    assert "not allowed" in process.stderr
    assert set(sandbox.heads()) == {"main", "a-refused"}
    assert output == "deleted=1\n"


@pytest.mark.parametrize("unreadable", ["repo", "closed", "open"])
def test_deletes_nothing_when_a_list_cannot_be_read(sandbox: Sandbox, unreadable: str) -> None:
    sha = sandbox.commit("work")
    sandbox.push("fix/done")
    sandbox.answer("closed", [_pr("fix/done", sha)])
    (sandbox.api / f"{unreadable}.json").unlink()

    process, _ = sandbox.run()

    assert process.returncode != 0
    assert "HTTP 502" in process.stderr
    assert "fix/done" in sandbox.heads()


def test_dry_run_only_lists(sandbox: Sandbox) -> None:
    sha = sandbox.commit("work")
    sandbox.push("fix/done")
    sandbox.answer("closed", [_pr("fix/done", sha)])

    process, output = sandbox.run("--dry-run")

    assert process.returncode == 0, process.stderr
    assert "would delete: fix/done" in process.stdout
    assert "fix/done" in sandbox.heads()
    assert output == ""
