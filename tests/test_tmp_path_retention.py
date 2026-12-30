"""Passed tests must not leave their files behind (#2814)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"

SAMPLE = """
def test_passes(tmp_path):
    (tmp_path / "passed.json").write_text("{}")


def test_fails(tmp_path):
    (tmp_path / "failed.json").write_text("{}")
    raise AssertionError
"""


def test_only_failed_tests_keep_their_files_with_basetemp(tmp_path: Path) -> None:
    sample = tmp_path / "test_sample.py"
    sample.write_text(SAMPLE, encoding="utf-8")
    basetemp = tmp_path / "basetemp"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-c",
            str(PYPROJECT),
            "-p",
            "no:cacheprovider",
            f"--basetemp={basetemp}",
            str(sample),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert "1 failed, 1 passed" in result.stdout, result.stdout + result.stderr
    kept = {path.name for path in basetemp.rglob("*.json")}
    assert kept == {"failed.json"}
