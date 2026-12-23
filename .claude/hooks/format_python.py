"""PostToolUse hook: format the Python file Claude Code just edited in this checkout.

Claude Code passes the event as JSON on stdin. Formatting is a convenience, so anything
missing (no environment yet, a file elsewhere) means there is nothing to do.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TIMEOUT_SECONDS = 8


def main() -> None:
    event = json.load(sys.stdin)
    edited = (event.get("tool_input") or {}).get("file_path")
    if not isinstance(edited, str) or not edited.endswith(".py"):
        return
    file = Path(edited).resolve()
    scripts = ROOT / ".venv"
    ruff = next(
        (p for p in (scripts / "bin" / "ruff", scripts / "Scripts" / "ruff.exe") if p.is_file()),
        None,
    )
    if ruff is None or not file.is_file() or not file.is_relative_to(ROOT):
        return
    subprocess.run(
        [str(ruff), "format", "--quiet", "--", str(file)],
        cwd=ROOT,
        timeout=TIMEOUT_SECONDS,
        check=False,
    )


if __name__ == "__main__":
    main()
