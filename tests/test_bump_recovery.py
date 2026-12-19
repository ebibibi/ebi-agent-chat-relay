"""Exercise the bump guard with a simulated GitHub CLI and real jq."""

import os
import subprocess
from pathlib import Path
from textwrap import dedent

import pytest


@pytest.mark.parametrize(
    ("result", "attempt", "fails", "retry"),
    [
        ("null", 1, False, False),
        ('"success"', 1, False, False),
        ('"cancelled"', 1, False, True),
        ('"cancelled"', 2, True, False),
        ('"failure"', 1, True, False),
    ],
)
def test_pending_bump(tmp_path, result, attempt, fails, retry):
    workflow = (Path(__file__).parents[1] / ".github/workflows/auto-version-bump.yml").read_text()
    script = dedent(
        workflow.split("id: existing", 1)[1].split("run: |\n", 1)[1].split("      - name:", 1)[0]
    )
    stub = r"""
gh() {
    case "$*" in
        "pr list "*) echo '[{"number":7,"headRefName":"auto/bump-v1","headRefOid":"abc"}]' ;;
        "api repos/org/repo/actions/workflows/ci.yml/runs"*)
            [[ "$*" == *"head_sha=abc"* && "$*" == *"event=pull_request"* ]] || return 1
            jq -n --argjson attempt "$ATTEMPT" --argjson result "$RESULT" '
              {workflow_runs: [{id:42, run_attempt:$attempt, conclusion:$result,
                html_url:"url", head_repository:{full_name:"org/repo"}}]}' ;;
        "api --method POST repos/org/repo/actions/runs/42/rerun") echo retried ;;
        *) return 1 ;;
    esac
}
"""
    output = tmp_path / "out"
    process = subprocess.run(
        ["bash", "-c", stub + script],
        env=dict(
            os.environ,
            GITHUB_OUTPUT=str(output),
            GITHUB_REPOSITORY="org/repo",
            ATTEMPT=str(attempt),
            RESULT=result,
        ),
        capture_output=True,
        text=True,
        check=False,
    )
    assert (process.returncode != 0) == fails, process.stderr
    assert ("retried" in process.stdout) == retry
    if fails:
        assert "::error::" in process.stdout
    else:
        assert output.read_text() == "skip=true\n"
