"""A major or minor release is tagged only after the clean-machine test passed."""

import json
import os
import subprocess
from pathlib import Path
from textwrap import dedent

import pytest

from tests.clean_install.quickstart import START, install_commands

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/auto-version-bump.yml").read_text()
GATE = WORKFLOW.split("id: clean\n", 1)[1]


@pytest.mark.parametrize(
    ("conclusion", "merge", "passes"),
    [
        ("success", "merged", True),
        ("failure", "merged", False),
        (None, "merged", False),  # still running, or never ran
        ("success", "another", False),  # no pull request produced this commit
    ],
)
def test_gate(conclusion: str | None, merge: str, passes: bool) -> None:
    script = dedent(GATE.split("run: |\n", 1)[1].split("      - name:", 1)[0])
    stub = """
gh() {
    case "$2" in
        repos/org/repo/commits/merged/pulls) echo "$PULLS" ;;
        "repos/org/repo/commits/head/check-runs?check_name=clean-install&filter=latest")
            echo "$RUNS" ;;
        *) return 1 ;;
    esac
}
"""
    runs = [] if conclusion is None else [{"conclusion": conclusion}]
    process = subprocess.run(
        ["bash", "-c", stub + script],
        env=dict(
            os.environ,
            GITHUB_REPOSITORY="org/repo",
            MERGE_SHA="merged",
            RELEASE_TAG="v7.0.0",
            PULLS=json.dumps([{"merge_commit_sha": merge, "head": {"sha": "head"}}]),
            RUNS=json.dumps({"check_runs": runs}),
        ),
        capture_output=True,
        text=True,
    )
    assert (process.returncode == 0) is passes, process.stdout + process.stderr
    assert ("::error::v7.0.0 not released" in process.stdout) is not passes


def test_the_gate_comes_before_the_tag() -> None:
    assert WORKFLOW.index("id: clean\n") < WORKFLOW.index("- name: Create tag and GitHub Release")
    assert "endsWith(steps.read.outputs.release_version, '.0')" in GATE.split("run: |", 1)[0]
    assert "\n  clean-install:\n" in (ROOT / ".github/workflows/ci.yml").read_text()


def test_the_readme_quick_start_is_what_runs() -> None:
    commands = install_commands((ROOT / "README.md").read_text(encoding="utf-8"))
    assert commands.startswith("git clone https://github.com/ebibibi/ebi-agent-chat-relay.git")
    assert START not in commands
    with pytest.raises(SystemExit):
        install_commands("# Nothing here")
