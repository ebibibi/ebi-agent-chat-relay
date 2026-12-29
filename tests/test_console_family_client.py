"""Exercise the dependency-free client family model when Node is available."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "script",
    [
        "console_family.test.cjs",
        "console_live.test.cjs",
        "console_capture.test.cjs",
        "console_query.test.cjs",
        "console_net.test.cjs",
        "console_sync_errors.test.cjs",
        "console_candidates.test.cjs",
        "console_confirm.test.cjs",
        "html_overlay.test.cjs",
    ],
)
def test_console_client_models(script: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed")
    result = subprocess.run(
        [node, "--test", f"tests/{script}"],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
