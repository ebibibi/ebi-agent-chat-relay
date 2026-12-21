"""The version of the code that is running."""

from __future__ import annotations

import tomllib
from functools import lru_cache
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path

PACKAGE = "claude-code-discord-bridge"
CHECKOUT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def running_version(root: Path = CHECKOUT) -> str:
    """The checkout's own version, else the installed package's; empty when neither is known.

    The checkout comes first: its environment may have been built for another version.
    """
    try:
        project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        if project["name"] == PACKAGE:
            return str(project["version"])
    except (OSError, KeyError, UnicodeError, tomllib.TOMLDecodeError):
        pass  # Installed from a wheel: there is no checkout beside the package.
    try:
        return package_version(PACKAGE)
    except PackageNotFoundError:
        return ""
