"""Where whole-session anonymization keeps its files, and what it was told to use."""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import DEFAULT_DIR, PrivacyConfig, _env
from .local_llm import OLLAMA, OPENAI

__all__ = ["DetectorModel", "GENERAL_MODEL", "JAPANESE_MODEL", "SessionConfig"]

DEFAULT_THREADS = 8
DEFAULT_IDLE_SECONDS = 900.0


@dataclass(frozen=True)
class DetectorModel:
    """A model pinned to one revision, with the SHA-256 of every file it needs."""

    repository: str
    revision: str
    #: The weights come last: a folder that has them is complete.
    files: tuple[tuple[str, str], ...]

    @property
    def folder(self) -> str:
        return f"{self.repository.rpartition('/')[2]}-{self.revision[:12]}"


GENERAL_MODEL = DetectorModel(
    "fastino/gliner2-privacy-filter-PII-multi",
    "bb79244e189b0b5ae62b0abe00922b5931800864",
    (
        ("config.json", "164f17362bcf9d114067d3465e7374bfdd79ce6b605acb745de5a49dabb9595c"),
        (
            "encoder_config/config.json",
            "f27dd63cc43a248d2566f0b6ad7a115db353676ce0561dcbca45bac766464c1a",
        ),
        ("tokenizer.json", "f6df10ec83bea993035b2dd7c39345a3d4fcf23421c2adb6cb4ffc1e6d1bc4b5"),
        (
            "tokenizer_config.json",
            "233beed1f1095cccfc7907cde31a8d90a0c6aa4fdfaf6493f8e55fd162e81ae6",
        ),
        ("model.safetensors", "0280f6f39f6012da50b6640bad438d9b7e763a1b0102094115d1b710c4dd79b6"),
    ),
)
JAPANESE_MODEL = DetectorModel(
    "japan-opendata/ja-pii-ner-v1",
    "6c4e36120f9bb45949a2e5f6cc98441ba48f1cd2",
    (
        ("config.json", "b78a244451f9bcb3c860270c1db6b98d3ff4271eaaddab7be9c83bd6165e0268"),
        (
            "tokenizer_config.json",
            "da7ee4691fe1dd67a9d3309938663c5cd0601917f71978f1dfaa99535468701f",
        ),
        ("vocab.txt", "5e9a696b0191b833cfdf8eefada01f41f23ccbd7e7746946864260b1cdd0a784"),
        ("model.safetensors", "2c60964fa310aa5191ffaf1904329b6673f702b9b3a2a83adf82dcf18ebe32bd"),
    ),
)


def _number(name: str, default: float) -> float:
    try:
        return float(_env(name) or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class SessionConfig:
    """Resolved settings. Reading them starts nothing and downloads nothing."""

    state_dir: Path
    rules_path: Path
    detector_python: Path
    models_dir: Path
    threads: int
    idle_seconds: float
    reviewer_url: str | None
    reviewer_model: str | None
    reviewer_api: str
    reviewer_key: str | None = field(repr=False)
    managed_detector: bool = False

    @classmethod
    def from_env(cls) -> SessionConfig:
        state = Path(_env("CCDB_ANONYMIZE_STATE_DIR") or DEFAULT_DIR / "anonymize")
        override = _env("CCDB_ANONYMIZE_DETECTOR_PYTHON")
        venv = state / "detector" / "venv"
        python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        return cls(
            state_dir=state,
            rules_path=PrivacyConfig.from_env().rules_path,
            detector_python=Path(override or python),
            managed_detector=override is None,
            models_dir=Path(_env("CCDB_ANONYMIZE_MODELS_DIR") or state / "detector" / "models"),
            threads=max(1, int(_number("CCDB_ANONYMIZE_THREADS", _default_threads()))),
            idle_seconds=_number("CCDB_ANONYMIZE_DETECTOR_IDLE", DEFAULT_IDLE_SECONDS),
            reviewer_url=_env("CCDB_ANONYMIZE_REVIEWER_URL"),
            reviewer_model=_env("CCDB_ANONYMIZE_REVIEWER_MODEL"),
            reviewer_api=(_env("CCDB_ANONYMIZE_REVIEWER_API") or OLLAMA).lower(),
            reviewer_key=_env("CCDB_ANONYMIZE_REVIEWER_KEY"),
        )

    def detector_packages_present(self) -> bool:
        """Check both installation stages without starting Python or loading models."""
        if not self.managed_detector:
            return True  # The operator controls where this interpreter finds its packages.
        venv = self.detector_python.parent.parent
        sites = [venv / "Lib/site-packages", *venv.glob("lib/python*/site-packages")]
        packages = ("torch", "transformers", "gliner2", "fugashi")
        return any(
            (site / "unidic_lite/dicdir/sys.dic").is_file()
            and all((site / name / "__init__.py").is_file() for name in packages)
            for site in sites
        )

    @property
    def reviewer_problem(self) -> str | None:
        """Why the second stage cannot be used as configured, or None."""
        if bool(self.reviewer_url) != bool(self.reviewer_model):
            return "The second stage needs both a URL and a model."
        if self.reviewer_api not in (OLLAMA, OPENAI):
            return f"The second stage's API must be {OLLAMA} or {OPENAI}."
        return None

    @property
    def general_model(self) -> Path:
        return self.models_dir / GENERAL_MODEL.folder

    @property
    def japanese_model(self) -> Path:
        return self.models_dir / JAPANESE_MODEL.folder

    @property
    def digest_key_path(self) -> Path:
        return self.state_dir / "digest.key"

    @property
    def clean_path(self) -> Path:
        return self.state_dir / "clean-chunks.txt"

    def namespace_dir(self, namespace: str) -> Path:
        """One folder per namespace. The digest keeps ``a/b`` and ``a-b`` apart."""
        readable = re.sub(r"[^A-Za-z0-9]+", "-", namespace).strip("-")[:40] or "namespace"
        digest = hashlib.sha256(namespace.encode()).hexdigest()[:12]
        return self.state_dir / "namespaces" / f"{readable}-{digest}"


def _default_threads() -> int:
    return min(DEFAULT_THREADS, max(1, (os.cpu_count() or 2) // 2))
