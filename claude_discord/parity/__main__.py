"""Render ``docs/parity.md`` from the matrix.

python -m claude_discord.parity           # print the page
python -m claude_discord.parity --write   # update docs/parity.md
python -m claude_discord.parity --check   # exit 1 when docs/parity.md is stale
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import load_matrix, render_markdown

DOC_PATH = Path(__file__).resolve().parents[2] / "docs" / "parity.md"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m claude_discord.parity")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help=f"write {DOC_PATH}")
    mode.add_argument("--check", action="store_true", help="fail when the page is stale")
    args = parser.parse_args(argv)

    page = render_markdown(load_matrix())
    if args.write:
        DOC_PATH.write_text(page, encoding="utf-8")
        return 0
    if args.check:
        current = DOC_PATH.read_text(encoding="utf-8") if DOC_PATH.exists() else ""
        if current != page:
            print(f"{DOC_PATH} is out of date; run python -m claude_discord.parity --write")
            return 1
        return 0
    sys.stdout.write(page)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
