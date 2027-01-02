"""State and results of private jobs, in a SQLite file of their own beside the relay's.

Two processes use it at once: the engine, wherever it runs, and the Console that shows and controls
it. The engine alone writes plans and results. The Console writes only what a person may change:
whether a job is paused, and a request to start or stop one *by its ID*. No table takes a command
from outside, and :meth:`JobStore.views` never returns one.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator, Iterable, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import aiosqlite

RUNNING, SUCCESS, FAILED = "running", "success", "failed"
TIMEOUT, CANCELLED, INTERRUPTED = "timeout", "cancelled", "interrupted"
#: Never started: its time had passed by more than its schedule allows.
SKIPPED = "skipped"
FAILURES = (FAILED, TIMEOUT, INTERRUPTED)

REQUEST_RUN, REQUEST_STOP = "run", "stop"
#: Results kept per job. Their logs go earlier, see ``logs``.
KEEP_RUNS = 500
NOTICE_NONE, NOTICE_PENDING, NOTICE_SENT = 0, 1, 2

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS files(name TEXT PRIMARY KEY, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(
    id TEXT PRIMARY KEY,
    in_force INTEGER NOT NULL DEFAULT 1,
    view TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    plan TEXT NOT NULL DEFAULT '{}',
    retry_at REAL,
    attempt INTEGER NOT NULL DEFAULT 1,
    deadline REAL,
    last_success REAL,
    alerted INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS runs(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    job_name TEXT NOT NULL,
    cause TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    status TEXT NOT NULL,
    started_at REAL NOT NULL,
    finished_at REAL,
    exit_code INTEGER,
    error TEXT,
    notice INTEGER NOT NULL DEFAULT 0,
    event INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS runs_by_job ON runs(job_id, id);
CREATE INDEX IF NOT EXISTS runs_by_start ON runs(started_at);
CREATE TABLE IF NOT EXISTS requests(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    action TEXT NOT NULL,
    UNIQUE(job_id, action)
);
"""


class JobStore:
    """Open with ``async with JobStore(path).open()``; every write is one transaction.

    Only the engine, which holds the lock, opens with ``create``. Everybody else finds a complete
    database or none: SQLite answers "locked" at once to whoever meets it while it is being set up.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._db: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    async def _prepare(self) -> None:
        """Create or upgrade the tables; a new file appears under its name only when complete."""
        fresh = not self.path.exists()
        path = self.path.with_name(self.path.name + ".new") if fresh else self.path
        if fresh:
            path.unlink(missing_ok=True)
            # Created here, not by SQLite, so that it is private from its first moment.
            os.close(os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600))
        async with aiosqlite.connect(path, timeout=10, isolation_level=None) as db:
            await db.execute("PRAGMA journal_mode=WAL")
            await db.executescript(_SCHEMA)
        if fresh:
            path.replace(self.path)

    @asynccontextmanager
    async def open(self, *, create: bool = False) -> AsyncIterator[JobStore]:
        if create:
            await self._prepare()
        async with aiosqlite.connect(self.path, timeout=10, isolation_level=None) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("PRAGMA synchronous=NORMAL")
            self._db = db
            try:
                yield self
            finally:
                self._db = None

    @property
    def db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("the job store is not open")
        return self._db

    @asynccontextmanager
    async def _write(self) -> AsyncIterator[aiosqlite.Connection]:
        # One connection serves several tasks: without the lock their transactions would mix.
        async with self._lock:
            await self.db.execute("BEGIN IMMEDIATE")
            try:
                yield self.db
            except BaseException:
                await self.db.execute("ROLLBACK")
                raise
            await self.db.execute("COMMIT")

    async def _rows(self, sql: str, args: Iterable[Any] = ()) -> list[dict[str, Any]]:
        async with self._lock:
            return [dict(row) for row in await self.db.execute_fetchall(sql, tuple(args))]

    # -- the engine's own record ---------------------------------------------------------------
    async def meta(self, key: str) -> Any:
        rows = await self._rows("SELECT value FROM meta WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else None

    async def set_meta(self, key: str, value: Any) -> None:
        async with self._write() as db:
            await db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, json.dumps(value)))

    async def texts(self) -> dict[str, str]:
        rows = await self._rows("SELECT name, content FROM files")
        return {row["name"]: row["content"] for row in rows}

    async def set_definitions(
        self,
        views: Mapping[str, dict[str, Any]],
        texts: Mapping[str, str],
        problems: list[Any],
        *,
        paused: Iterable[str] = (),
    ) -> None:
        """What is in force now. A job that is gone keeps its state and its results.

        *paused* only matters for a job seen for the first time. Later a person decides.
        """
        off = set(paused)
        async with self._write() as db:
            await db.execute("DELETE FROM files")
            await db.executemany("INSERT INTO files VALUES (?,?)", list(texts.items()))
            await db.execute("UPDATE jobs SET in_force=0")
            await db.executemany(
                "INSERT INTO jobs(id, view, enabled) VALUES (?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET in_force=1, view=excluded.view",
                [(key, json.dumps(view), int(key not in off)) for key, view in views.items()],
            )
            await db.execute(
                "INSERT OR REPLACE INTO meta VALUES ('problems',?)", (json.dumps(problems),)
            )

    async def states(self) -> dict[str, dict[str, Any]]:
        rows = await self._rows(
            "SELECT id, enabled, plan, retry_at, attempt, deadline, last_success "
            "FROM jobs WHERE in_force=1"
        )
        return {row["id"]: {**row, "plan": json.loads(row["plan"])} for row in rows}

    async def set_plan(
        self,
        job_id: str,
        plan: Mapping[str, Any],
        *,
        name: str = "",
        skipped: Iterable[str] = (),
        now: float = 0.0,
    ) -> None:
        """Ignored for a job that was paused in the meantime: its plan stays empty.

        *skipped* has a reason for every time that passed too long ago to run now.
        """
        async with self._write() as db:
            changed = await db.execute(
                "UPDATE jobs SET plan=? WHERE id=? AND enabled=1", (json.dumps(plan), job_id)
            )
            if changed.rowcount == 1:
                for reason in skipped:
                    await self._skip(db, job_id, name, reason, now)

    @staticmethod
    async def _skip(
        db: aiosqlite.Connection,
        job_id: str,
        name: str,
        reason: str,
        now: float,
        *,
        cause: str = "schedule",
        attempt: int = 1,
        notice: int = NOTICE_NONE,
    ) -> None:
        await db.execute(
            "INSERT INTO runs(job_id, job_name, cause, attempt, status, started_at, finished_at, "
            "error, notice) VALUES (?,?,?,?,?,?,?,?,?)",
            (job_id, name, cause, attempt, SKIPPED, now, now, reason, notice),
        )

    async def skip_retry(self, job_id: str, name: str, reason: str, now: float) -> None:
        """Give up a retry that comes too late, and report the failure it was meant to mend."""
        async with self._write() as db:
            found = list(
                await db.execute_fetchall(
                    "SELECT attempt, alerted FROM jobs WHERE id=? AND retry_at IS NOT NULL",
                    (job_id,),
                )
            )
            if not found:
                return
            attempt, alerted = found[0]
            await db.execute(
                "UPDATE jobs SET retry_at=NULL, attempt=1, alerted=1 WHERE id=?", (job_id,)
            )
            notice = NOTICE_NONE if alerted else NOTICE_PENDING
            marks = ",".join("?" * len(FAILURES))
            await db.execute(
                "UPDATE runs SET event=? WHERE id=(SELECT MAX(id) FROM runs "
                f"WHERE job_id=? AND status IN ({marks}))",
                (notice, job_id, *FAILURES),
            )
            await self._skip(
                db, job_id, name, reason, now, cause="retry", attempt=attempt, notice=notice
            )

    async def begin(
        self,
        job_id: str,
        name: str,
        cause: str,
        *,
        attempt: int,
        now: float,
        plan: Mapping[str, Any] | None,
        by_hand: bool,
    ) -> int | None:
        """Record a run before it starts; ``None`` when the job was paused in the meantime."""
        async with self._write() as db:
            if by_hand:
                await db.execute(
                    "DELETE FROM requests WHERE job_id=? AND action=?", (job_id, REQUEST_RUN)
                )
                await db.execute("UPDATE jobs SET retry_at=NULL, attempt=1 WHERE id=?", (job_id,))
            else:
                changed = await db.execute(
                    "UPDATE jobs SET plan=?, retry_at=NULL, attempt=1 WHERE id=? AND enabled=1",
                    (json.dumps(plan or {}), job_id),
                )
                if changed.rowcount != 1:
                    return None
            cursor = await db.execute(
                "INSERT INTO runs(job_id, job_name, cause, attempt, status, started_at) "
                "VALUES (?,?,?,?,?,?)",
                (job_id, name, cause, attempt, RUNNING, now),
            )
            return cursor.lastrowid

    async def finish(
        self,
        run_id: int,
        status: str,
        *,
        now: float,
        exit_code: int | None = None,
        error: str | None = None,
        retry_at: float | None = None,
        deadline: float | None = None,
        notify_all: bool = False,
    ) -> None:
        """Store how a run ended, and whether somebody has to hear about it.

        A failing job is reported once until it succeeds again, however often it fails.
        """
        async with self._write() as db:
            found = list(
                await db.execute_fetchall(
                    "SELECT r.job_id, r.attempt, r.started_at, j.alerted FROM runs r "
                    "LEFT JOIN jobs j ON j.id=r.job_id WHERE r.id=? AND r.status=?",
                    (run_id, RUNNING),
                )
            )
            if not found:
                return
            job_id, attempt, started, alerted = found[0]
            failed = status in FAILURES and retry_at is None
            tell = (failed and (notify_all or not alerted)) or (notify_all and status == SUCCESS)
            await db.execute(
                "UPDATE runs SET status=?, finished_at=?, exit_code=?, error=?, notice=?, event=? "
                "WHERE id=?",
                (
                    status,
                    max(now, started),
                    exit_code,
                    error,
                    NOTICE_PENDING if tell else NOTICE_NONE,
                    NOTICE_PENDING if failed and not alerted else NOTICE_NONE,
                    run_id,
                ),
            )
            if status == SUCCESS:
                await db.execute(
                    "UPDATE jobs SET last_success=?, alerted=0 WHERE id=?", (started, job_id)
                )
            elif failed:
                await db.execute("UPDATE jobs SET alerted=1 WHERE id=?", (job_id,))
            if retry_at is not None:
                await db.execute(
                    "UPDATE jobs SET retry_at=?, attempt=?, deadline=? WHERE id=? AND enabled=1",
                    (retry_at, attempt + 1, deadline, job_id),
                )

    async def unfinished(self) -> list[dict[str, Any]]:
        return await self._rows("SELECT * FROM runs WHERE status=? ORDER BY id", (RUNNING,))

    async def prune(self) -> None:
        async with self._write() as db:
            await db.execute(
                "DELETE FROM runs WHERE id IN (SELECT id FROM (SELECT id, ROW_NUMBER() OVER "
                "(PARTITION BY job_id ORDER BY id DESC) AS place FROM runs WHERE status<>?) "
                "WHERE place>?) "
                # The Console may be off for long; what it has to report waits for it.
                "AND id NOT IN (SELECT MAX(id) FROM runs WHERE event=? GROUP BY job_id)",
                (RUNNING, KEEP_RUNS, NOTICE_PENDING),
            )

    # -- what a person asks for ----------------------------------------------------------------
    async def exists(self, job_id: str) -> bool:
        return bool(await self._rows("SELECT 1 FROM jobs WHERE id=? AND in_force=1", (job_id,)))

    async def enable(self, job_id: str, enabled: bool) -> None:
        """Pause or resume. Resuming continues with the next regular time; nothing catches up."""
        async with self._write() as db:
            await db.execute(
                "UPDATE jobs SET enabled=?, plan='{}', retry_at=NULL, attempt=1 "
                "WHERE id=? AND enabled<>?",
                (int(enabled), job_id, int(enabled)),
            )

    async def request(self, job_id: str, action: str) -> bool:
        """Ask the engine to start or stop a job; False when that makes no sense now.

        Stopping a job whose run still waits, for its group or its engine, takes the wait back.
        """
        async with self._write() as db:
            running = await db.execute_fetchall(
                "SELECT 1 FROM runs WHERE job_id=? AND status=?", (job_id, RUNNING)
            )
            is_running = bool(list(running))
            if action == REQUEST_STOP and not is_running:
                taken = await db.execute(
                    "DELETE FROM requests WHERE job_id=? AND action=?", (job_id, REQUEST_RUN)
                )
                return taken.rowcount == 1
            if action == REQUEST_RUN and is_running:
                return False
            added = await db.execute(
                "INSERT OR IGNORE INTO requests(job_id, action) VALUES (?,?)", (job_id, action)
            )
            return added.rowcount == 1 or action == REQUEST_STOP

    async def requests(self) -> list[dict[str, Any]]:
        return await self._rows("SELECT id, job_id, action FROM requests ORDER BY id")

    async def drop_request(self, request_id: int) -> None:
        async with self._write() as db:
            await db.execute("DELETE FROM requests WHERE id=?", (request_id,))

    async def drop_requests(self) -> None:
        async with self._write() as db:
            await db.execute("DELETE FROM requests")

    # -- what the Console shows ----------------------------------------------------------------
    async def views(self) -> list[dict[str, Any]]:
        """Every job in force, with its state, its next run and its latest result."""
        rows = await self._rows(
            "SELECT j.id, j.view, j.enabled, j.plan, j.retry_at, "
            "EXISTS(SELECT 1 FROM requests q WHERE q.job_id=j.id AND q.action='run') AS asked, "
            # A skipped time is no result: it must not hide that the last real run failed.
            f"(SELECT MAX(r.id) FROM runs r WHERE r.job_id=j.id AND r.status<>'{SKIPPED}') "
            "AS last_id, (SELECT MAX(r.started_at) FROM runs r WHERE r.job_id=j.id "
            f"AND r.status='{SKIPPED}') AS skipped_at "
            "FROM jobs j WHERE j.in_force=1 ORDER BY j.id"
        )
        ids = [row["last_id"] for row in rows if row["last_id"] is not None]
        marks = ",".join("?" * len(ids))
        latest = {
            run["job_id"]: run
            for run in await self._rows(f"SELECT * FROM runs WHERE id IN ({marks})", ids)
        }
        views = []
        for row in rows:
            dues = [entry["due"] for entry in json.loads(row["plan"]).values() if entry["due"]]
            if row["retry_at"] is not None:
                dues.append(row["retry_at"])
            views.append(
                {
                    **json.loads(row["view"]),
                    "id": row["id"],
                    "enabled": bool(row["enabled"]),
                    "due": min(dues, default=None),
                    "asked": bool(row["asked"]),
                    "skipped_at": row["skipped_at"],
                    "last": latest.get(row["id"]),
                }
            )
        return views

    async def recent(
        self,
        *,
        limit: int,
        job_id: str | None = None,
        failed: bool = False,
        before: float | None = None,
    ) -> list[dict[str, Any]]:
        """Results, newest first, also of jobs that are gone."""
        where, args = ["1=1"], []
        if job_id is not None:
            where.append("job_id=?")
            args.append(job_id)
        if failed:
            where.append(f"status IN ({','.join('?' * len(FAILURES))})")
            args.extend(FAILURES)
        if before is not None:
            where.append("started_at<?")
            args.append(before)
        return await self._rows(
            f"SELECT * FROM runs WHERE {' AND '.join(where)} "
            "ORDER BY started_at DESC, id DESC LIMIT ?",
            [*args, limit],
        )

    async def run(self, run_id: int) -> dict[str, Any] | None:
        rows = await self._rows("SELECT * FROM runs WHERE id=?", (run_id,))
        return rows[0] if rows else None

    async def notices(self) -> list[dict[str, Any]]:
        """Runs somebody should hear about and has not."""
        return await self._rows(
            "SELECT id, job_id, job_name, status, finished_at FROM runs WHERE notice=? ORDER BY id",
            (NOTICE_PENDING,),
        )

    async def noticed(self, run_id: int) -> None:
        async with self._write() as db:
            await db.execute("UPDATE runs SET notice=? WHERE id=?", (NOTICE_SENT, run_id))

    async def failures(self) -> list[dict[str, Any]]:
        """Per job the latest failure that is still to be raised as an event.

        One for each time a job begins to fail, whatever ``notify_on`` says.
        """
        rows = await self._rows(
            "SELECT r.id, r.job_id, r.job_name, r.cause, r.status, r.exit_code, r.error, j.view "
            "FROM runs r LEFT JOIN jobs j ON j.id=r.job_id WHERE r.id IN "
            "(SELECT MAX(id) FROM runs WHERE event=? GROUP BY job_id) ORDER BY r.id",
            (NOTICE_PENDING,),
        )
        for row in rows:
            row["schedules"] = json.loads(row.pop("view") or "{}").get("schedules", [])
        return rows

    async def raised(self, job_id: str, run_id: int) -> None:
        """Also settles earlier failures: the job had recovered from them."""
        async with self._write() as db:
            await db.execute(
                "UPDATE runs SET event=? WHERE job_id=? AND id<=? AND event=?",
                (NOTICE_SENT, job_id, run_id, NOTICE_PENDING),
            )
