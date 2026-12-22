"""Print the README's quick start commands, untouched, up to the final start command."""

import re
import sys
from pathlib import Path

START = "uv run ccdb start"


def install_commands(readme: str) -> str:
    match = re.search(r"^## [^\n]*Quick start.*?^```bash\n(.*?)^```", readme, re.S | re.M)
    if match is None:
        raise SystemExit("README has no quick start block")
    lines = match.group(1).splitlines()
    if lines[-1] != START:
        raise SystemExit(f"the quick start must end with `{START}`, not `{lines[-1]}`")
    return "\n".join(lines[:-1])


if __name__ == "__main__":
    print(install_commands(Path(sys.argv[1]).read_text(encoding="utf-8")))
