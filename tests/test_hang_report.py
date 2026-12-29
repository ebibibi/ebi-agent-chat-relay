"""A stuck test must end by itself and name the line it is stuck at."""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
WORKFLOWS = sorted((ROOT / ".github/workflows").glob("*.yml"))

STUCK = """
import asyncio

async def spin():
    while True:
        pass  # busy here

async def wait_forever():
    await asyncio.Event().wait()  # waiting here

async def test_stuck():
    await {helper}()
"""


@pytest.mark.parametrize(
    ("helper", "marker"), [("spin", "# busy here"), ("wait_forever", "# waiting here")]
)
def test_a_stuck_test_ends_and_names_the_line(tmp_path: Path, helper: str, marker: str) -> None:
    source = STUCK.format(helper=helper)
    path = tmp_path / "test_stuck.py"
    path.write_text(source, encoding="utf-8")
    line = next(n for n, text in enumerate(source.splitlines(), 1) if marker in text)

    # The limit itself comes from pyproject.toml; only its length is shortened here.
    command = [sys.executable, "-m", "pytest", "-v", "-c", str(ROOT / "pyproject.toml")]
    command += ["-p", "tests.conftest", "-p", "no:cacheprovider", "-o", "faulthandler_timeout=3"]
    result = subprocess.run(
        [*command, str(path)], cwd=ROOT, capture_output=True, text=True, timeout=30, check=False
    )

    assert result.returncode != 0
    assert "::test_stuck" in result.stdout
    # The busy loop alternates between its two lines.
    lines = f"{line - 1}|{line}" if helper == "spin" else str(line)
    assert re.search(rf'test_stuck\.py", line ({lines}) in {helper}\b', result.stderr)


def test_the_limit_is_on_by_default() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    options = config["tool"]["pytest"]["ini_options"]

    assert options["faulthandler_timeout"] > 0
    assert options["faulthandler_exit_on_timeout"] is True


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_every_job_has_a_time_limit(path: Path) -> None:
    """Without one a stuck job holds its runner for GitHub's default of six hours."""
    jobs = path.read_text(encoding="utf-8").split("\njobs:\n", 1)[1]
    blocks = re.split(r"^  (?=[\w-]+:\s*$)", jobs, flags=re.MULTILINE)[1:]

    assert blocks
    missing = [
        b.split(":", 1)[0] for b in blocks if not re.search(r"^    timeout-minutes: ", b, re.M)
    ]
    assert missing == []


def test_a_stuck_suite_fails_its_step_before_the_job_is_cancelled() -> None:
    """A cancelled job does not count as failure(), so nobody would be notified."""
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    job = ci[ci.index("\n  test:\n") : ci.index("\n  secret-isolation:\n")]
    whole = re.search(r"^    timeout-minutes: (\d+)", job, re.M)
    step = re.search(r"^        timeout-minutes: (\d+)", job[job.index("- name: Test\n") :], re.M)

    assert whole and step
    assert int(step[1]) < int(whole[1])
