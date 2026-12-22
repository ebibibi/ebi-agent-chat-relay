"""The version About shows is the code's own, whatever environment runs it."""

from __future__ import annotations

import tomllib
from importlib.metadata import PackageNotFoundError
from pathlib import Path

import pytest

from claude_discord import version

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _uncached():
    version.running_version.cache_clear()
    yield
    version.running_version.cache_clear()


def test_a_checkout_reports_its_own_version(monkeypatch) -> None:
    monkeypatch.setattr(version, "package_version", lambda name: "0.0.1")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert version.running_version() == project["version"]


@pytest.mark.parametrize("text", [None, "[project]\nname = 'other'\nversion = '9'", "broken ["])
def test_an_installed_package_reports_its_metadata(tmp_path, monkeypatch, text) -> None:
    if text is not None:
        (tmp_path / "pyproject.toml").write_text(text)
    monkeypatch.setattr(version, "package_version", lambda name: "1.2.3")
    assert version.running_version(tmp_path) == "1.2.3"


def test_unknown_is_empty(tmp_path, monkeypatch) -> None:
    def missing(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr(version, "package_version", missing)
    assert version.running_version(tmp_path) == ""
