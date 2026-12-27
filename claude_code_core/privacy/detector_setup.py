"""Install the optional detector: its own interpreter, packages and models.

Nothing here runs unless a person asks for it (``ccdb anonymize install``). Every
package and model file is pinned to a digest, so what is installed is what was
tested, whatever the servers hand out later.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
from collections.abc import Callable
from pathlib import Path

from .detector import DetectorError
from .session import anonymization_availability, detector_for
from .session_config import GENERAL_MODEL, JAPANESE_MODEL, DetectorModel, SessionConfig

__all__ = ["SetupError", "install", "status"]

Say = Callable[[str], None]

_REQUIREMENTS = Path(__file__).with_name("requirements")
_TORCH_INDEX = "https://download.pytorch.org/whl/cpu"
_MODEL_HOST = "https://huggingface.co"
_NEEDED_BYTES = 5 * 1024**3
_BLOCK = 1024 * 1024

NOTICE = f"""\
The detector is downloaded from PyPI, pytorch.org and huggingface.co and runs on
this computer only. About 3 GB of disk space, and 3 GB of memory while in use.
  {GENERAL_MODEL.repository} (Apache-2.0)
  {JAPANESE_MODEL.repository} (Apache-2.0)
Licences of the packages: see docs/anonymization.md."""


class SetupError(Exception):
    """The detector is not installed. The message says what went wrong."""


def install(say: Say = print) -> None:
    """Install whatever is missing. Safe to repeat."""
    config = SessionConfig.from_env()
    say(NOTICE)
    config.models_dir.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(config.models_dir).free < _NEEDED_BYTES:
        raise SetupError(f"Less than 5 GB are free at {config.models_dir}.")
    _install_packages(config, say)
    for model in (GENERAL_MODEL, JAPANESE_MODEL):
        _fetch_model(model, config.models_dir / model.folder, say)
    say("Checking that the detector finds a name…")
    asyncio.run(_try_out(config))
    say("Ready. Anonymization can now be turned on for a conversation.")


def _install_packages(config: SessionConfig, say: Say) -> None:
    if os.environ.get("CCDB_ANONYMIZE_DETECTOR_PYTHON"):
        say(f"Using the interpreter {config.detector_python}; its packages are left alone.")
        return
    folder = config.detector_python.parent.parent
    # A failed ensurepip step leaves Python in place. Retry venv in that case.
    pip_script = config.detector_python.with_name("pip.exe" if os.name == "nt" else "pip")
    if not config.detector_python.exists() or not pip_script.is_file():
        say(f"Creating {folder}")
        _run([sys.executable, "-I", "-m", "venv", str(folder)], "create a virtual environment")
    say("Installing the detector's packages…")
    pip = [str(config.detector_python), "-I", "-m", "pip", "--isolated", "install"]
    pip += ["--quiet", "--disable-pip-version-check", "--no-deps", "--require-hashes"]
    wheels = ["--only-binary", ":all:", "--extra-index-url", _TORCH_INDEX]
    _run([*pip, *wheels, "-r", str(_REQUIREMENTS / "detector-wheels.txt")], "install packages")
    # Without isolation: isolation would fetch an unpinned build tool.
    source = ["--no-build-isolation", "-r", str(_REQUIREMENTS / "detector-source.txt")]
    _run([*pip, *source], "install the Japanese dictionary")


def _run(argv: list[str], what: str) -> None:
    # Not from the caller's directory: a file there must not become an import.
    done = subprocess.run(argv, capture_output=True, text=True, check=False, cwd=_REQUIREMENTS)
    if done.returncode:
        detail = (done.stderr or done.stdout).strip()[-2000:]
        raise SetupError(f"Could not {what}:\n{detail}")


def _fetch_model(model: DetectorModel, folder: Path, say: Say) -> None:
    for name, digest in model.files:
        target = folder / name
        if target.is_file() and _digest_of(target) == digest:
            continue
        say(f"Downloading {model.repository}/{name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        try:
            _download(f"{_MODEL_HOST}/{model.repository}/resolve/{model.revision}/{name}", partial)
            if _digest_of(partial) != digest:
                raise SetupError(f"{model.repository}/{name} is not the file that was tested.")
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)


def _download(url: str, target: Path) -> None:
    try:
        with urllib.request.urlopen(url, timeout=60) as answer, target.open("wb") as handle:
            shutil.copyfileobj(answer, handle, _BLOCK)
    except OSError as exc:
        raise SetupError(f"Could not download {url}: {exc}") from exc


def _digest_of(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


async def _try_out(config: SessionConfig) -> None:
    detector = detector_for(config)
    try:
        found = await detector.detect(["Haruto Nishikigi works for Bluefinch Logistics."])
    except DetectorError as exc:
        raise SetupError(f"The detector is installed but does not work: {exc}.") from exc
    finally:
        await detector.close()
    if not found[0]:
        raise SetupError("The detector is installed but found no name in the test sentence.")


def status(say: Say = print) -> bool:
    """Say whether anonymization can be used here. Starts and downloads nothing."""
    config = SessionConfig.from_env()
    answer = asyncio.run(anonymization_availability())
    say("Anonymization is available." if answer.available else answer.message)
    say(f"Interpreter: {config.detector_python}")
    say(f"Models:      {config.models_dir}")
    say(f"Names:       {config.state_dir / 'namespaces'}")
    return answer.available
