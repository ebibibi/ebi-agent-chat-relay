"""What each scheduled AI task run did, and which results a person has checked (#2751).

One row per run, written when the run starts and completed when it ends, so a run cut
off by a restart is still on record. The task's name is copied into the row: the result
stays readable after the task is renamed or deleted.

An acknowledgement belongs to a schedule, not to a run. It names the run it covers, so a
newer failure needs attention again. The same table serves the Console's routines and an
external scheduler's jobs, whose runs are not stored here.
"""

from __future__ import annotations

import time
from typing import Any

from claude_code_core import sqlite_pool

STATUS_RUNNING = "running"
STATUS_SUCCESS = "success"
STATUS_WAITING = "waiting"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"
STATUS_INTERRUPTED = "interrupted"
#: How a run may end.
FINAL_STATUSES = (
    STATUS_SUCCESS,
    STATUS_WAITING,
    STATUS_FAILED,
    STATUS_CANCELLED,
    STATUS_INTERRUPTED,
)
#: The ones a person should look at.
FAILURE_STATUSES = (STATUS_FAILED, STATUS_INTERRUPTED)

TRIGGER_SCHEDULE = "schedule"
TRIGGER_MANUAL = "manual"

KEEP_PER_TASK = 50
KEEP_TOTAL = 2_000
MAX_ERROR_CHARS = 500
MAX_SUMMARY_CHARS = 300

RUN_SCHEMA = """
CREATE TABLE IF NOT EXISTS scheduled_task_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id     INTEGER NOT NULL,
    task_name   TEXT    NOT NULL,
    trigger     TEXT    NOT NULL,
    status      TEXT    NOT NULL,
    started_at  REAL    NOT NULL,
    finished_at REAL,
    thread_id   INTEGER,
    error       TEXT,
    summary     TEXT
);
CREATE INDEX IF NOT EXISTS idx_task_runs_task ON scheduled_task_runs(task_id, id);
CREATE TABLE IF NOT EXISTS schedule_acks (
    schedule_key    TEXT PRIMARY KEY,
    run_ref         TEXT NOT NULL,
    acknowledged_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS schedule_pause_offers (
    task_id     INTEGER PRIMARY KEY,
    after_run   INTEGER NOT NULL,
    quiet_until REAL    NOT NULL
);
"""


def _clip(text: str | None, limit: int) -> str | None:
    clean = " ".join((text or "").split())
    if not clean:
        return None
    return clean if len(clean) <= limit else clean[: limit - 1] + "…"


class TaskRunRepository:
    """Runs of ``scheduled_tasks`` rows, in the same database."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def start(self, task: dict[str, Any], trigger: str) -> int:
        """Record that *task* started and return the run's id."""
        async with sqlite_pool.write(self.db_path) as db:
            cursor = await db.execute(
                "INSERT INTO scheduled_task_runs (task_id, task_name, trigger, status, started_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (task["id"], task["name"], trigger, STATUS_RUNNING, time.time()),
            )
            run_id = cursor.lastrowid
            await db.execute(
                "DELETE FROM scheduled_task_runs WHERE task_id = ? AND id NOT IN"
                " (SELECT id FROM scheduled_task_runs WHERE task_id = ? ORDER BY id DESC LIMIT ?)",
                (task["id"], task["id"], KEEP_PER_TASK),
            )
            await db.execute(
                "DELETE FROM scheduled_task_runs WHERE id <= ?", ((run_id or 0) - KEEP_TOTAL,)
            )
        assert run_id is not None
        return run_id

    async def set_thread(self, run_id: int, thread_id: int) -> None:
        """Link the run to its conversation as soon as that exists."""
        await sqlite_pool.execute_write(
            self.db_path,
            "UPDATE scheduled_task_runs SET thread_id = ? WHERE id = ?",
            (thread_id, run_id),
        )

    async def finish(
        self, run_id: int, status: str, *, error: str | None = None, summary: str | None = None
    ) -> None:
        if status not in FINAL_STATUSES:
            raise ValueError(f"unknown run status {status!r}")
        await sqlite_pool.execute_write(
            self.db_path,
            "UPDATE scheduled_task_runs SET status = ?, finished_at = ?, error = ?, summary = ?"
            " WHERE id = ?",
            (
                status,
                time.time(),
                _clip(error, MAX_ERROR_CHARS),
                _clip(summary, MAX_SUMMARY_CHARS),
                run_id,
            ),
        )

    async def interrupt_running(self) -> int:
        """At startup: runs still marked running belong to a process that is gone."""
        return await sqlite_pool.execute_write(
            self.db_path,
            "UPDATE scheduled_task_runs SET status = ?, finished_at = ? WHERE status = ?",
            (STATUS_INTERRUPTED, time.time(), STATUS_RUNNING),
        )

    async def recent(
        self,
        *,
        limit: int,
        task_id: int | None = None,
        statuses: tuple[str, ...] = (),
        before: float | None = None,
    ) -> list[dict[str, Any]]:
        """Runs newest first, optionally of one task, in some statuses, before a time."""
        where: list[str] = []
        params: list[Any] = []
        if task_id is not None:
            where.append("task_id = ?")
            params.append(task_id)
        if statuses:
            where.append(f"status IN ({','.join('?' * len(statuses))})")
            params.extend(statuses)
        if before is not None:
            where.append("started_at < ?")
            params.append(before)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        sql = (
            f"SELECT * FROM scheduled_task_runs {clause}"  # noqa: S608
            " ORDER BY started_at DESC, id DESC LIMIT ?"
        )
        async with sqlite_pool.connect_rows(self.db_path) as db:
            rows = await (await db.execute(sql, (*params, limit))).fetchall()
        return [dict(row) for row in rows]

    async def latest(self) -> dict[int, dict[str, Any]]:
        """Each task's newest run, by task id."""
        async with sqlite_pool.connect_rows(self.db_path) as db:
            cursor = await db.execute(
                "SELECT * FROM scheduled_task_runs WHERE id IN"
                " (SELECT MAX(id) FROM scheduled_task_runs GROUP BY task_id)"
            )
            rows = await cursor.fetchall()
        return {row["task_id"]: dict(row) for row in rows}

    async def acknowledge(self, schedule_key: str, run_ref: str) -> None:
        """A person has seen run *run_ref* of *schedule_key*."""
        await sqlite_pool.execute_write(
            self.db_path,
            "INSERT OR REPLACE INTO schedule_acks VALUES (?, ?, ?)",
            (schedule_key, run_ref, time.time()),
        )

    async def acknowledged(self) -> dict[str, str]:
        """Schedule key → the run a person last checked."""
        async with sqlite_pool.connect_rows(self.db_path) as db:
            rows = await (
                await db.execute("SELECT schedule_key, run_ref FROM schedule_acks")
            ).fetchall()
        return {row["schedule_key"]: row["run_ref"] for row in rows}

    async def pause_offer(self, task_id: int) -> tuple[int, float]:
        """(run, time): only runs after that run count, and nothing is asked before that time."""
        async with sqlite_pool.connect_rows(self.db_path) as db:
            row = await (
                await db.execute(
                    "SELECT after_run, quiet_until FROM schedule_pause_offers WHERE task_id = ?",
                    (task_id,),
                )
            ).fetchone()
        return (row["after_run"], row["quiet_until"]) if row is not None else (0, 0.0)

    async def set_pause_offer(self, task_id: int, *, after_run: int, quiet_until: float) -> None:
        await sqlite_pool.execute_write(
            self.db_path,
            "INSERT OR REPLACE INTO schedule_pause_offers VALUES (?, ?, ?)",
            (task_id, after_run, quiet_until),
        )
