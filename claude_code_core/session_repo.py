"""Session repository for thread/channel-to-session mapping.

Frontend-agnostic: works with any integer key (Discord thread ID,
Teams conversation ID, etc.).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import aiosqlite

from .account_pool import DEFAULT_PROFILE
from .sqlite_pool import connect as pooled_connect
from .types import RateLimitInfo as _RateLimitInfo

if TYPE_CHECKING:
    from .types import RateLimitInfo

logger = logging.getLogger(__name__)


@dataclass
class SessionRecord:
    """A stored session mapping."""

    thread_id: int
    session_id: str
    working_dir: str | None
    model: str | None
    origin: str
    summary: str | None
    created_at: str
    last_used_at: str
    context_window: int | None = None
    context_used: int | None = None
    backend: str | None = None


class SessionRepository:
    """CRUD operations for session records."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def get(self, thread_id: int) -> SessionRecord | None:
        """Get session by thread/channel ID."""
        async with pooled_connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM sessions WHERE thread_id = ?",
                (thread_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            return SessionRecord(**dict(row))

    async def save(
        self,
        thread_id: int,
        session_id: str,
        working_dir: str | None = None,
        model: str | None = None,
        origin: str = "discord",
        summary: str | None = None,
        backend: str | None = None,
    ) -> SessionRecord:
        """Create or update a session mapping.

        ``backend`` records which CLI minted ``session_id``. Session stores are
        not interoperable across backends, so callers must know who owns an ID
        before passing it to ``--resume`` / ``codex exec resume``.
        """
        async with pooled_connect(self.db_path) as db:
            await db.execute(
                """INSERT INTO sessions
                     (thread_id, session_id, working_dir, model, origin, summary, backend)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(thread_id) DO UPDATE SET
                     session_id = excluded.session_id,
                     working_dir = COALESCE(excluded.working_dir, sessions.working_dir),
                     model = COALESCE(excluded.model, sessions.model),
                     origin = COALESCE(excluded.origin, sessions.origin),
                     summary = COALESCE(excluded.summary, sessions.summary),
                     backend = COALESCE(excluded.backend, sessions.backend),
                     last_used_at = datetime('now', 'localtime')""",
                (thread_id, session_id, working_dir, model, origin, summary, backend),
            )
            await db.commit()

        record = await self.get(thread_id)
        if record is None:
            raise RuntimeError(f"Failed to retrieve session after save for thread {thread_id}")
        return record

    async def get_by_session_id(self, session_id: str) -> SessionRecord | None:
        """Reverse lookup: get session by Claude Code session ID."""
        async with pooled_connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (session_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            return SessionRecord(**dict(row))

    async def list_all(self, limit: int = 50, origin: str | None = None) -> list[SessionRecord]:
        """List all sessions ordered by most recently used.

        Args:
            limit: Maximum number of records to return.
            origin: Optional filter by origin ('discord', 'cli'). None returns all.
        """
        async with pooled_connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            if origin:
                cursor = await db.execute(
                    "SELECT * FROM sessions WHERE origin = ? ORDER BY last_used_at DESC LIMIT ?",
                    (origin, limit),
                )
            else:
                cursor = await db.execute(
                    "SELECT * FROM sessions ORDER BY last_used_at DESC LIMIT ?",
                    (limit,),
                )
            rows = await cursor.fetchall()
            return [SessionRecord(**dict(row)) for row in rows]

    async def search(
        self,
        query: str | None = None,
        *,
        origin: str | None = None,
        limit: int = 50,
        thread_ids: list[int] | None = None,
        exclude_thread_ids: list[int] | None = None,
    ) -> list[SessionRecord]:
        """Search sessions by keyword with optional filters.

        Args:
            query: Search term matched against summary and working_dir (LIKE).
                   Empty string or None returns all sessions.
            origin: Filter by origin ('discord', 'cli'). None returns all.
            limit: Maximum number of records to return.
            thread_ids: If set, only return sessions with these thread IDs.
            exclude_thread_ids: If set, exclude sessions with these thread IDs.
        """
        conditions: list[str] = []
        params: list[object] = []

        if query:
            conditions.append("(summary LIKE ? OR working_dir LIKE ?)")
            like = f"%{query}%"
            params.extend([like, like])

        if origin:
            conditions.append("origin = ?")
            params.append(origin)

        if thread_ids is not None:
            placeholders = ",".join("?" for _ in thread_ids)
            conditions.append(f"thread_id IN ({placeholders})")
            params.extend(thread_ids)

        if exclude_thread_ids:
            placeholders = ",".join("?" for _ in exclude_thread_ids)
            conditions.append(f"thread_id NOT IN ({placeholders})")
            params.extend(exclude_thread_ids)

        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        sql = f"SELECT * FROM sessions{where} ORDER BY last_used_at DESC LIMIT ?"  # noqa: S608
        params.append(limit)

        async with pooled_connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(sql, params)
            rows = await cursor.fetchall()
            return [SessionRecord(**dict(row)) for row in rows]

    async def delete(self, thread_id: int) -> bool:
        """Delete a session mapping. Returns True if a row was deleted."""
        async with pooled_connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM sessions WHERE thread_id = ?",
                (thread_id,),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def cleanup_old(self, days: int = 30) -> int:
        """Delete sessions older than N days. Returns count deleted."""
        async with pooled_connect(self.db_path) as db:
            query = (
                "DELETE FROM sessions"
                " WHERE julianday('now', 'localtime') - julianday(last_used_at) >= ?"
            )
            cursor = await db.execute(query, (days,))
            await db.commit()
            return cursor.rowcount

    async def update_context_stats(
        self,
        thread_id: int,
        context_window: int | None,
        context_used: int | None,
    ) -> None:
        """Persist context stats, or clear both values when no current measurement exists."""
        async with pooled_connect(self.db_path) as db:
            await db.execute(
                "UPDATE sessions SET context_window = ?, context_used = ? WHERE thread_id = ?",
                (context_window, context_used, thread_id),
            )
            await db.commit()


class UsageStatsRepository:
    """CRUD for rate limit usage stats, scoped to backend and profile.

    The implicit login (:data:`~claude_code_core.account_pool.DEFAULT_PROFILE`)
    is stored in ``usage_stats`` exactly as before, so callers that never pass a
    profile — and older releases sharing the database — see no change. Named
    Claude account-pool profiles are stored in ``account_usage_stats``. Other
    backends use ``backend_usage_stats`` so their ``default`` login cannot
    inherit Claude's legacy rows.
    """

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._ready = False

    async def _connect(self) -> aiosqlite.Connection:
        db = await aiosqlite.connect(self.db_path)
        if not self._ready:
            # Databases opened without init_db (embedders, tests) still get the
            # tables before the first write.
            from .account_pool_repo import ensure_account_schema

            await db.execute(_LEGACY_USAGE_STATS)
            await ensure_account_schema(db)
            await db.commit()
            self._ready = True
        return db

    async def upsert(
        self, info: RateLimitInfo, profile: str = DEFAULT_PROFILE, *, backend: str = "claude"
    ) -> None:
        """Insert or replace the latest rate limit info for (backend, profile, type)."""
        values = (
            info.rate_limit_type,
            info.status,
            info.utilization,
            info.resets_at,
            int(info.is_using_overage),
        )
        db = await self._connect()
        try:
            if backend == "claude" and profile == DEFAULT_PROFILE:
                await db.execute(
                    """INSERT INTO usage_stats
                         (rate_limit_type, status, utilization, resets_at, is_using_overage)
                       VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT(rate_limit_type) DO UPDATE SET
                         status = excluded.status,
                         utilization = excluded.utilization,
                         resets_at = excluded.resets_at,
                         is_using_overage = excluded.is_using_overage,
                         recorded_at = datetime('now', 'localtime')""",
                    values,
                )
            elif backend == "claude":
                await db.execute(
                    """INSERT INTO account_usage_stats
                         (profile, rate_limit_type, status, utilization, resets_at,
                          is_using_overage)
                       VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT(profile, rate_limit_type) DO UPDATE SET
                         status = excluded.status,
                         utilization = excluded.utilization,
                         resets_at = excluded.resets_at,
                         is_using_overage = excluded.is_using_overage,
                         recorded_at = datetime('now', 'localtime')""",
                    (profile, *values),
                )
            else:
                await db.execute(
                    """INSERT INTO backend_usage_stats
                         (backend, profile, rate_limit_type, status, utilization, resets_at,
                          is_using_overage)
                       VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(backend, profile, rate_limit_type) DO UPDATE SET
                         status = excluded.status,
                         utilization = excluded.utilization,
                         resets_at = excluded.resets_at,
                         is_using_overage = excluded.is_using_overage,
                         recorded_at = datetime('now', 'localtime')""",
                    (backend, profile, *values),
                )
            await db.commit()
        finally:
            await db.close()

    async def get_latest(
        self, profile: str = DEFAULT_PROFILE, *, backend: str = "claude"
    ) -> list[RateLimitInfo]:
        """Return the stored rate limit entries for one profile (one per type)."""
        return (await self.get_by_profile(backend=backend)).get(profile, [])

    async def get_by_profile(self, *, backend: str = "claude") -> dict[str, list[RateLimitInfo]]:
        """Return one backend's stored entries, grouped by profile."""
        db = await self._connect()
        try:
            db.row_factory = aiosqlite.Row
            if backend == "claude":
                cursor = await db.execute(
                    f"SELECT '{DEFAULT_PROFILE}' AS profile, * FROM usage_stats "  # noqa: S608
                    "ORDER BY rate_limit_type"
                )
                rows = list(await cursor.fetchall())
                cursor = await db.execute(
                    "SELECT * FROM account_usage_stats ORDER BY profile, rate_limit_type"
                )
                rows.extend(await cursor.fetchall())
            else:
                cursor = await db.execute(
                    "SELECT * FROM backend_usage_stats WHERE backend = ? "
                    "ORDER BY profile, rate_limit_type",
                    (backend,),
                )
                rows = list(await cursor.fetchall())
        finally:
            await db.close()
        grouped: dict[str, list[RateLimitInfo]] = {}
        for row in rows:
            grouped.setdefault(row["profile"], []).append(
                _RateLimitInfo(
                    rate_limit_type=row["rate_limit_type"],
                    status=row["status"],
                    utilization=row["utilization"],
                    resets_at=row["resets_at"],
                    is_using_overage=bool(row["is_using_overage"]),
                )
            )
        return grouped


# The original usage_stats shape. Created only if missing (a database that never
# ran init_db); never altered.
_LEGACY_USAGE_STATS = (
    "CREATE TABLE IF NOT EXISTS usage_stats ("
    "rate_limit_type TEXT PRIMARY KEY, "
    "status TEXT NOT NULL, "
    "utilization REAL NOT NULL, "
    "resets_at INTEGER NOT NULL, "
    "is_using_overage INTEGER NOT NULL DEFAULT 0, "
    "recorded_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))"
)
