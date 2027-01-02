"""Windows has none of the modules and functions below, and the relay has to start there (#2872)."""

from __future__ import annotations

import subprocess
import sys

PROGRAM = """
import importlib, os, pkgutil, signal, sys

for name in ("fcntl", "grp", "pty", "pwd", "resource", "syslog", "termios", "tty"):
    sys.modules[name] = None  # Importing it now fails, as on Windows.
import asyncio, socket, subprocess, tempfile  # The standard library looks at the real system.
for name in ("fork", "geteuid", "getgid", "getpgid", "getuid", "killpg", "setsid", "O_DIRECTORY",
             "O_NOFOLLOW", "O_NONBLOCK", "statvfs", "uname"):
    delattr(os, name)
for name in ("SIGHUP", "SIGKILL", "SIGQUIT", "SIGUSR1"):
    delattr(signal, name)

broken = []
for root in ("claude_code_core", "claude_discord", "claude_teams"):
    package = importlib.import_module(root)
    for module in pkgutil.walk_packages(package.__path__, root + "."):
        if not module.name.endswith("__main__"):
            try:
                importlib.import_module(module.name)
            except (AttributeError, ImportError) as error:
                broken.append(f"{module.name}: {error}")
print("\\n".join(broken))
"""


def test_every_module_loads_without_what_windows_lacks() -> None:
    done = subprocess.run(
        [sys.executable, "-c", PROGRAM], capture_output=True, text=True, timeout=120
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == ""
