"""Installing the detector: only what was tested is accepted."""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from claude_code_core.child_env import cli_environment
from claude_code_core.privacy import detector_setup
from claude_code_core.privacy.session_config import (
    GENERAL_MODEL,
    JAPANESE_MODEL,
    DetectorModel,
    SessionConfig,
)

CONTENT = {"config.json": b"{}", "model.safetensors": b"weights"}
MODEL = DetectorModel(
    "someone/model", "0" * 40, tuple((n, hashlib.sha256(c).hexdigest()) for n, c in CONTENT.items())
)


@pytest.fixture
def server(monkeypatch):
    """Stands in for the model host; ``files`` may be changed by a test."""
    files = dict(CONTENT)
    asked: list[str] = []

    def download(url: str, target: Path) -> None:
        asked.append(url)
        target.write_bytes(files[url.rpartition("/")[2]])

    monkeypatch.setattr(detector_setup, "_download", download)
    return files, asked


def test_a_model_is_fetched_once_from_its_pinned_revision(tmp_path, server):
    _, asked = server
    for _ in range(2):
        detector_setup._fetch_model(MODEL, tmp_path, lambda _: None)
    assert len(asked) == 2 and all("0" * 40 in url for url in asked)
    assert (tmp_path / "model.safetensors").read_bytes() == b"weights"


def test_a_file_that_is_not_the_tested_one_is_not_kept(tmp_path, server):
    server[0]["model.safetensors"] = b"something else"
    with pytest.raises(detector_setup.SetupError):
        detector_setup._fetch_model(MODEL, tmp_path, lambda _: None)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["config.json"]


def test_every_package_is_pinned_by_digest():
    for name in ("detector-wheels.txt", "detector-source.txt"):
        text = (detector_setup._REQUIREMENTS / name).read_text()
        lines = [x for x in text.splitlines() if x and not x.startswith("#")]
        entries = [x for x in lines if not x.startswith(" ")]
        assert entries and all(re.match(r"[a-z0-9-]+==\S+", x) for x in entries)
        assert all("--hash=sha256:" in x for x in lines if x.startswith(" "))


def test_the_weights_come_last_so_a_half_download_is_not_a_model():
    for model in (GENERAL_MODEL, JAPANESE_MODEL):
        assert model.files[-1][0] == "model.safetensors"
        assert re.fullmatch(r"[0-9a-f]{40}", model.revision)


@pytest.mark.parametrize("partial", [False, True])
def test_missing_ensurepip_stops_before_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, partial: bool
) -> None:
    monkeypatch.setenv("CCDB_ANONYMIZE_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("CCDB_ANONYMIZE_MODELS_DIR", raising=False)
    monkeypatch.delenv("CCDB_ANONYMIZE_DETECTOR_PYTHON", raising=False)
    monkeypatch.setattr(detector_setup.shutil, "disk_usage", lambda _: Mock(free=10**10))
    python = SessionConfig.from_env().detector_python
    if partial:
        # A failed venv can leave the interpreter behind without pip.
        python.parent.mkdir(parents=True)
        python.touch()

    def fail_venv(argv: list[str], what: str) -> None:
        assert argv == [sys.executable, "-I", "-m", "venv", str(python.parent.parent)]
        raise detector_setup.SetupError(f"Could not {what}: ensurepip is not available")

    monkeypatch.setattr(detector_setup, "_run", fail_venv)
    monkeypatch.setattr(detector_setup, "_download", lambda *_: pytest.fail("download started"))
    with pytest.raises(detector_setup.SetupError, match="ensurepip"):
        detector_setup.install(lambda _: None)


def test_an_interpreter_chosen_by_the_operator_is_left_alone(monkeypatch):
    monkeypatch.setenv("CCDB_ANONYMIZE_DETECTOR_PYTHON", sys.executable)
    monkeypatch.setattr(detector_setup, "_run", lambda *_: pytest.fail("ran something"))
    detector_setup._install_packages(SessionConfig.from_env(), lambda _: None)


def test_the_second_stages_key_stays_out_of_sight(monkeypatch):
    monkeypatch.setenv("CCDB_ANONYMIZE_REVIEWER_KEY", "fictional-key")
    assert "CCDB_ANONYMIZE_REVIEWER_KEY" not in cli_environment()
    assert "fictional-key" not in repr(SessionConfig.from_env())


def test_status_says_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setenv("CCDB_ANONYMIZE_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("CCDB_ANONYMIZE_DETECTOR_PYTHON", raising=False)
    said: list[str] = []
    assert detector_setup.status(said.append) is False
    assert "ccdb anonymize install" in said[0]


@pytest.mark.parametrize("layout", ["lib/python3.12/site-packages", "Lib/site-packages"])
def test_status_requires_managed_detector_packages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, layout: str
) -> None:
    monkeypatch.setenv("CCDB_ANONYMIZE_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("CCDB_ANONYMIZE_MODELS_DIR", raising=False)
    monkeypatch.delenv("CCDB_ANONYMIZE_DETECTOR_PYTHON", raising=False)
    config = SessionConfig.from_env()
    config.detector_python.parent.mkdir(parents=True)
    config.detector_python.touch()
    for folder in (config.general_model, config.japanese_model):
        folder.mkdir(parents=True)
        (folder / "model.safetensors").touch()

    # A failed venv can leave Python alongside previously downloaded models.
    said: list[str] = []
    assert not detector_setup.status(said.append)
    assert "incomplete" in said[0]
    assert "ccdb anonymize install" in said[0]

    packages = config.detector_python.parent.parent / layout
    for name in ("torch", "transformers", "gliner2", "fugashi"):
        (packages / name).mkdir(parents=True)
        (packages / name / "__init__.py").touch()
    # The dictionary is installed separately, after the wheels.
    assert not detector_setup.status(said.append)
    dictionary = packages / "unidic_lite" / "dicdir" / "sys.dic"
    dictionary.parent.mkdir(parents=True)
    dictionary.touch()
    assert detector_setup.status(said.append)
