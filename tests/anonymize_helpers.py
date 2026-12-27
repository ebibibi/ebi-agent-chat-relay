"""A stand-in for the anonymizing relay, and a policy over a real database (ADR-0056).

Everything here is fictional: "Hanako Sample" of "Acme" is the only protected name.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from claude_code_core import privacy, sqlite_pool
from claude_discord import anonymize_policy
from claude_discord.anonymize_policy import AnonymizePolicy
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.models import init_db

REAL = "Hanako Sample"
ALIAS = "PERSON_1"


ENTRY_POINTS = ("anonymization_availability", "anonymized_launch", "AnonymizationRefusedError")


class RefusedError(RuntimeError):
    """What the privacy package raises when a launch cannot be anonymized."""


class FakeRelay:
    """The entry points of the privacy package; *working* False refuses.

    ``anonymized_launch`` rewrites the arguments and tells the program where to find the alias,
    which is all a test needs to see what would have left.
    """

    def __init__(self) -> None:
        self.working = True
        self.folders: list[str | None] = []
        self.launches: list[tuple[str, str | None, str | None]] = []

    async def anonymization_availability(
        self, *, backend: str, execution_mode: str | None = None, cwd: str | None = None
    ) -> SimpleNamespace:
        self.folders.append(cwd)
        if self.working and backend == "claude":
            return SimpleNamespace(available=True, code="ok", reason=None, fix=None)
        code = "dependency_missing" if backend == "claude" else "unsupported_backend"
        return SimpleNamespace(available=False, code=code, reason="Stopped.", fix="Start it.")

    @asynccontextmanager
    async def anonymized_launch(self, *, backend, argv, env, cwd, namespace, conversation):
        if not self.working or backend != "claude":
            raise RefusedError("stopped")
        self.launches.append((backend, namespace, conversation))
        yield SimpleNamespace(argv=[a.replace(REAL, ALIAS) for a in argv], env=env, cwd=cwd)


@pytest.fixture
def relay(monkeypatch) -> FakeRelay:
    fake = FakeRelay()
    for name in ENTRY_POINTS:
        monkeypatch.setattr(privacy, name, getattr(fake, name, RefusedError), raising=False)
    return fake


@pytest.fixture
def no_relay(monkeypatch) -> None:
    for name in ENTRY_POINTS:
        monkeypatch.delattr(privacy, name, raising=False)


async def make_policy(db: str, guesses: dict[str, str] | None = None) -> AnonymizePolicy:
    await init_db(db)
    await WorkItemRepository(db).init_db()

    async def guess(directory: str) -> str | None:
        return (guesses or {}).get(directory)

    policy = AnonymizePolicy(db, guess_directory=guess)
    await policy.init_db()
    return policy


@pytest.fixture
async def policy(tmp_path) -> AnonymizePolicy:
    made = await make_policy(str(tmp_path / "s.db"), {"/w/acme": "Acme", "/w/home": "Home"})
    anonymize_policy.configure(made)
    return made


async def add_session(db: str, thread_id: int, session_id: str, folder: str | None = None) -> None:
    await sqlite_pool.execute_write(
        db,
        "INSERT INTO sessions (thread_id, session_id, working_dir) VALUES (?, ?, ?)",
        (thread_id, session_id, folder),
    )
