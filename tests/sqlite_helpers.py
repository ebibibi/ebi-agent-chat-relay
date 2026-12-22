"""Short-lived, synchronous SQLite transactions in test databases."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def transaction(path: str | Path) -> Iterator[sqlite3.Connection]:
    # The sqlite3 context manager commits or rolls back but leaves the handle open.
    with closing(sqlite3.connect(path)) as db, db:
        yield db
