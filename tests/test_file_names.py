"""Every file of the repository can be checked out on Windows, macOS and Linux (#2872)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOT_ON_WINDOWS = re.compile(
    r'[<>:"\\|?*\x00-\x1f]|[ .](/|$)|(^|/)(con|prn|aux|nul|com\d|lpt\d)(\.[^/]*)?(/|$)',
    re.IGNORECASE,
)


def tracked() -> list[str]:
    command = ["git", "-C", str(ROOT), "ls-files", "-z"]
    output = subprocess.run(command, check=True, capture_output=True).stdout
    return [name for name in output.decode("utf-8").split("\0") if name]


def test_windows_can_create_every_file() -> None:
    assert [name for name in tracked() if NOT_ON_WINDOWS.search(name)] == []


def test_no_two_names_differ_only_in_case() -> None:
    names = [name.casefold() for name in tracked()]
    assert sorted({name for name in names if names.count(name) > 1}) == []
