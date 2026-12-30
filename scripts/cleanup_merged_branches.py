#!/usr/bin/env python3
"""Delete remote branches whose pull request was merged into the default branch.

Usage: python3 scripts/cleanup_merged_branches.py --repo OWNER/NAME [--dry-run]

Run from a checkout whose ``origin`` is that repository. Only standard library, ``git`` and
``gh`` are needed. A branch is deleted only while all of these hold:

- a pull request from this repository (not a fork) was merged from it into the default branch
- it still points at the commit that was merged, so nothing was pushed to it afterwards
- no open pull request uses it, as its head or as its base
- it is not protected

A branch that cannot be deleted does not stop the others, but makes the exit code 1.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass

PROTECTED = re.compile(r"(main|master|develop|release/.*)")


@dataclass(frozen=True)
class Branch:
    name: str
    sha: str
    protected: bool


@dataclass(frozen=True)
class PullRequest:
    head: str
    head_sha: str
    head_repo: str | None  # None when the fork was deleted
    base: str
    merged: bool


def deletable_branches(
    repo: str,
    default_branch: str,
    branches: Iterable[Branch],
    closed: Iterable[PullRequest],
    open_: Iterable[PullRequest],
) -> list[Branch]:
    """Return the branches that hold nothing beyond what was merged."""
    merged = {
        (pr.head, pr.head_sha)
        for pr in closed
        if pr.merged and pr.head_repo == repo and pr.base == default_branch
    }
    in_use = {default_branch}
    for pr in open_:
        in_use.add(pr.base)
        if pr.head_repo == repo:
            in_use.add(pr.head)
    return [
        branch
        for branch in branches
        if (branch.name, branch.sha) in merged
        and branch.name not in in_use
        and not branch.protected
        and not PROTECTED.fullmatch(branch.name)
    ]


def _gh_lines(path: str, jq: str) -> list[str]:
    """Return one line per result. Raises when any page cannot be read."""
    result = subprocess.run(
        ["gh", "api", "--method", "GET", "--paginate", path, "--jq", jq],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    return result.stdout.splitlines()


def _pull_requests(repo: str, state: str) -> list[PullRequest]:
    jq = (
        ".[] | {head: .head.ref, head_sha: .head.sha, head_repo: .head.repo.full_name,"
        " base: .base.ref, merged: (.merged_at != null)}"
    )
    lines = _gh_lines(f"repos/{repo}/pulls?state={state}&per_page=100", jq)
    return [PullRequest(**json.loads(line)) for line in lines]


def find_deletable(repo: str) -> list[Branch]:
    default_branch = _gh_lines(f"repos/{repo}", ".default_branch")[0]
    closed = _pull_requests(repo, "closed")
    jq = ".[] | {name, sha: .commit.sha, protected}"
    lines = _gh_lines(f"repos/{repo}/branches?per_page=100", jq)
    branches = [Branch(**json.loads(line)) for line in lines]
    # Read last, so that a pull request opened during the slower reads above still counts.
    open_ = _pull_requests(repo, "open")
    return deletable_branches(repo, default_branch, branches, closed, open_)


def delete_branch(branch: Branch) -> str:
    """Delete the branch if it has not moved. Returns deleted, gone, moved or failed."""
    ref = f"refs/heads/{branch.name}"
    # The lease makes "still at this commit" and "delete" one step on the server.
    push = subprocess.run(
        ["git", "push", "--quiet", f"--force-with-lease={ref}:{branch.sha}", "origin", f":{ref}"],
        capture_output=True,
        text=True,
    )
    if push.returncode == 0:
        return "deleted"
    # ls-remote also matches the end of longer names, so compare the full name.
    remote = subprocess.run(["git", "ls-remote", "origin", ref], capture_output=True, text=True)
    if remote.returncode == 0:
        refs = {
            name: sha for sha, name in (line.split("\t") for line in remote.stdout.splitlines())
        }
        if ref not in refs:
            return "gone"
        if refs[ref] != branch.sha:
            return "moved"
    print(push.stderr.strip(), file=sys.stderr)
    return "failed"


def main() -> int:
    parser = argparse.ArgumentParser(description="Delete branches of merged pull requests.")
    parser.add_argument("--repo", required=True, help="OWNER/NAME")
    parser.add_argument("--dry-run", action="store_true", help="only list the branches")
    args = parser.parse_args()

    branches = find_deletable(args.repo)
    if args.dry_run:
        for branch in branches:
            print(f"would delete: {branch.name} ({branch.sha})")
        print(f"{len(branches)} branch(es) would be deleted.")
        return 0

    results = []
    for branch in branches:
        result = delete_branch(branch)
        results.append(result)
        # The commit is logged so that a branch can be restored.
        print(f"{result}: {branch.name} ({branch.sha})", flush=True)

    deleted, failed = results.count("deleted"), results.count("failed")
    print(f"Deleted {deleted} branch(es), {failed} failed.")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as file:
            file.write(f"deleted={deleted}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
