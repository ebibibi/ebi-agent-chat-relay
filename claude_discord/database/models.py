"""SQLite database schema and initialization."""

from __future__ import annotations

import contextlib
import logging

import aiosqlite

from claude_code_core.account_pool_repo import ensure_account_schema

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    thread_id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL,
    working_dir TEXT,
    model TEXT,
    origin TEXT NOT NULL DEFAULT 'discord',
    summary TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    last_used_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_sessions_last_used ON sessions(last_used_at);
CREATE INDEX IF NOT EXISTS idx_sessions_session_id ON sessions(session_id);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pending_asks (
    thread_id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL,
    questions_json TEXT NOT NULL,
    question_idx INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS lounge_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL DEFAULT 'AI',
    message TEXT NOT NULL,
    thread_id INTEGER,
    posted_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_lounge_posted_at ON lounge_messages(posted_at);

-- Sessions that should be resumed after a bot restart.
-- Rows expire automatically via TTL checks in PendingResumeRepository.
-- A Claude session that is about to restart the bot writes a row here first;
-- on_ready reads and deletes it to resume the session.
CREATE TABLE IF NOT EXISTS pending_resumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id INTEGER NOT NULL UNIQUE,
    session_id TEXT,           -- optional: used for "claude --resume" continuity
    reason TEXT NOT NULL DEFAULT 'self_restart',
    resume_prompt TEXT,        -- message to post + send to Claude on resume
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Turns that are running right now, one row per thread. Written when a turn
-- starts and deleted when it ends, so a row left by an earlier process means
-- that process died mid-turn (SIGKILL, OOM, power loss) without the clean
-- shutdown that writes pending_resumes. See InflightTurnRepository.
CREATE TABLE IF NOT EXISTS inflight_turns (
    thread_id INTEGER PRIMARY KEY,
    boot_id TEXT NOT NULL,
    session_id TEXT,
    prompt TEXT,
    crash_count INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    heartbeat_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Thread inbox: persistent status tracking across bot restarts.
-- Populated when a Claude session ends; cleared when the user replies.
-- status: 'waiting' (user's reply needed) | 'ambiguous' (unclear)
-- confidence: 'high' | 'low' (from claude -p classification)
CREATE TABLE IF NOT EXISTS thread_inbox (
    thread_id INTEGER PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'waiting',
    confidence TEXT NOT NULL DEFAULT 'high',
    last_message_url TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Rate limit events emitted by the Claude Code CLI (rate_limit_event stream-json type).
-- One row per rate_limit_type; upserted on every event so this holds the latest state.
CREATE TABLE IF NOT EXISTS usage_stats (
    rate_limit_type TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    utilization REAL NOT NULL,
    resets_at INTEGER NOT NULL,
    is_using_overage INTEGER NOT NULL DEFAULT 0,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Advisory resource claims: a session announces "I am working on X" so a
-- second session asking for the same X is told to step aside *before* it
-- starts. Advisory only — nothing enforces them. Every claim has a TTL so a
-- session that dies cannot pin a resource forever.
CREATE TABLE IF NOT EXISTS resource_claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    resource TEXT NOT NULL UNIQUE,
    thread_id INTEGER NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    expires_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_resource_claims_thread ON resource_claims(thread_id);

-- Where a ThreadKey actually lives. Every other table stores a conversation as
-- a bare integer; for Discord that integer is the thread's snowflake and needs
-- no translation, but a frontend whose ids are strings mints a surrogate here.
-- A surrogate is a hash, and a hash does not run backwards — without this row
-- a session could be looked up and still be unreplyable.
CREATE TABLE IF NOT EXISTS frontend_threads (
    thread_key INTEGER PRIMARY KEY,
    frontend TEXT NOT NULL,
    external_id TEXT NOT NULL,
    parent_external_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE(frontend, external_id)
);

CREATE INDEX IF NOT EXISTS idx_frontend_threads_frontend ON frontend_threads(frontend);

-- The name ccdb shows for a conversation whose platform has no title of its own
-- (a Teams reply chain), so outcome markers have somewhere to live (#1846).
CREATE TABLE IF NOT EXISTS conversation_labels (
    thread_key INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- A deferred Teams spawn has no transcript to read back on the first reply.
CREATE TABLE IF NOT EXISTS pending_openings (
    thread_key INTEGER PRIMARY KEY,
    post TEXT NOT NULL
);

-- Consume the post in the same transaction that records the first session.
-- A failed launch can retry, and even a restart followed by /clear cannot replay it.
CREATE TRIGGER IF NOT EXISTS consume_pending_opening AFTER INSERT ON sessions
BEGIN
    DELETE FROM pending_openings WHERE thread_key = NEW.thread_id;
END;

-- Which thread spawned which. Written at spawn time (before any session row
-- exists, so an auto_start=false thread is not an orphan) and read back to
-- answer "what did I start?" without parsing thread titles.
CREATE TABLE IF NOT EXISTS thread_lineage (
    thread_id INTEGER PRIMARY KEY,
    parent_thread_id INTEGER NOT NULL,
    family_code TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    -- Opt-in child→parent reports (ext/parent_notify.py).
    notify_parent INTEGER NOT NULL DEFAULT 0,
    notified_outcome TEXT,
    notified_at REAL,
    notified_count INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_thread_lineage_parent ON thread_lineage(parent_thread_id);

-- What a parent thread says about where its work stands (situation_repo.py).
CREATE TABLE IF NOT EXISTS thread_situation (
    thread_id INTEGER PRIMARY KEY,
    asks TEXT NOT NULL DEFAULT '[]',
    doing TEXT NOT NULL DEFAULT '[]',
    decided TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL,
    deliverables TEXT NOT NULL DEFAULT '[]'
);

-- Decision requests an agent sent the person (decision_repo.py, ADR-0024).
-- closed_at NULL: still open. One open request per (thread_id, req_key).
CREATE TABLE IF NOT EXISTS decision_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id INTEGER NOT NULL,
    req_key TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    origin TEXT NOT NULL,
    source_thread_id INTEGER NOT NULL,
    card TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL,
    closed_at TEXT,
    close_reason TEXT,
    deferred_at TEXT,
    later_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_decision_requests_open ON decision_requests(closed_at, thread_id);

-- Waits (claude_discord/waits.py): a probe ccdb re-runs until it says done,
-- then resumes the thread. Lets a session end its turn while CI runs instead
-- of holding a concurrency slot. Times are Unix seconds.
CREATE TABLE IF NOT EXISTS pending_waits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id INTEGER NOT NULL,
    label TEXT NOT NULL,
    argv TEXT NOT NULL,
    pending_exit_codes TEXT NOT NULL,
    done_values TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL,
    timeout_seconds INTEGER NOT NULL,
    note TEXT,
    cwd TEXT,
    status TEXT NOT NULL,
    outcome TEXT,
    created_at REAL NOT NULL,
    deadline REAL NOT NULL,
    next_check_at REAL NOT NULL,
    consecutive_errors INTEGER NOT NULL DEFAULT 0,
    delivery_failures INTEGER NOT NULL DEFAULT 0,
    last_exit_code INTEGER,
    last_output TEXT,
    last_error TEXT,
    finished_at REAL,
    delivery_error TEXT
);

CREATE INDEX IF NOT EXISTS idx_pending_waits_status ON pending_waits(status, next_check_at);
"""

# Migrations for existing databases that lack new columns.
_MIGRATIONS = [
    "ALTER TABLE sessions ADD COLUMN origin TEXT NOT NULL DEFAULT 'discord'",
    "ALTER TABLE sessions ADD COLUMN summary TEXT",
    # Which CLI produced this session ID (claude / codex) — see claude_code_core.models.
    "ALTER TABLE sessions ADD COLUMN backend TEXT",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_session_id ON sessions(session_id)",
    # Lounge table added in v1.x — safe to run on existing DBs
    (
        "CREATE TABLE IF NOT EXISTS lounge_messages ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "label TEXT NOT NULL DEFAULT 'AI', "
        "message TEXT NOT NULL, "
        "posted_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))"
    ),
    "CREATE INDEX IF NOT EXISTS idx_lounge_posted_at ON lounge_messages(posted_at)",
    # pending_resumes added in v1.3 — safe to run on existing DBs
    (
        "CREATE TABLE IF NOT EXISTS pending_resumes ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "thread_id INTEGER NOT NULL UNIQUE, "
        "session_id TEXT, "
        "reason TEXT NOT NULL DEFAULT 'self_restart', "
        "resume_prompt TEXT, "
        "created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))"
    ),
    # thread_inbox added in v1.9 — safe to run on existing DBs
    (
        "CREATE TABLE IF NOT EXISTS thread_inbox ("
        "thread_id INTEGER PRIMARY KEY, "
        "status TEXT NOT NULL DEFAULT 'waiting', "
        "confidence TEXT NOT NULL DEFAULT 'high', "
        "last_message_url TEXT, "
        "updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))"
    ),
    # Drop UNIQUE constraint on session_id to allow /fork (multiple threads, same source session)
    # SQLite cannot ALTER INDEX, so we drop and recreate as a non-unique index.
    "DROP INDEX IF EXISTS idx_sessions_session_id",
    "CREATE INDEX IF NOT EXISTS idx_sessions_session_id ON sessions(session_id)",
    # context stats columns added in v2.0
    "ALTER TABLE sessions ADD COLUMN context_window INTEGER",
    "ALTER TABLE sessions ADD COLUMN context_used INTEGER",
    # usage_stats table added in v2.0
    (
        "CREATE TABLE IF NOT EXISTS usage_stats ("
        "rate_limit_type TEXT PRIMARY KEY, "
        "status TEXT NOT NULL, "
        "utilization REAL NOT NULL, "
        "resets_at INTEGER NOT NULL, "
        "is_using_overage INTEGER NOT NULL DEFAULT 0, "
        "recorded_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))"
    ),
    # thread_id column on lounge_messages — tracks which Discord thread posted the message
    "ALTER TABLE lounge_messages ADD COLUMN thread_id INTEGER",
    # resource_claims added in v3.2 — advisory cross-session locks
    (
        "CREATE TABLE IF NOT EXISTS resource_claims ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "resource TEXT NOT NULL UNIQUE, "
        "thread_id INTEGER NOT NULL, "
        "note TEXT, "
        "created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')), "
        "expires_at TEXT NOT NULL)"
    ),
    "CREATE INDEX IF NOT EXISTS idx_resource_claims_thread ON resource_claims(thread_id)",
    # thread_lineage added in v4.1 — spawn parent/child links
    (
        "CREATE TABLE IF NOT EXISTS thread_lineage ("
        "thread_id INTEGER PRIMARY KEY, "
        "parent_thread_id INTEGER NOT NULL, "
        "family_code TEXT NOT NULL, "
        "created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))"
    ),
    "CREATE INDEX IF NOT EXISTS idx_thread_lineage_parent ON thread_lineage(parent_thread_id)",
    # thread_situation added for the Console's family panel
    (
        "CREATE TABLE IF NOT EXISTS thread_situation ("
        "thread_id INTEGER PRIMARY KEY, "
        "asks TEXT NOT NULL DEFAULT '[]', "
        "doing TEXT NOT NULL DEFAULT '[]', "
        "decided TEXT NOT NULL DEFAULT '[]', "
        "updated_at TEXT NOT NULL)"
    ),
    # deliverables: what a thread produced that is not a file it attached (#1537)
    "ALTER TABLE thread_situation ADD COLUMN deliverables TEXT NOT NULL DEFAULT '[]'",
    # decision_requests added for secretary mode v2 (ADR-0024)
    (
        "CREATE TABLE IF NOT EXISTS decision_requests ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "thread_id INTEGER NOT NULL, "
        "req_key TEXT NOT NULL DEFAULT '', "
        "kind TEXT NOT NULL, "
        "origin TEXT NOT NULL, "
        "source_thread_id INTEGER NOT NULL, "
        "card TEXT NOT NULL, "
        "detail TEXT NOT NULL, "
        "created_at TEXT NOT NULL, "
        "closed_at TEXT, "
        "close_reason TEXT)"
    ),
    "CREATE INDEX IF NOT EXISTS idx_decision_requests_open"
    " ON decision_requests(closed_at, thread_id)",
    "ALTER TABLE decision_requests ADD COLUMN deferred_at TEXT",
    # child→parent reports on spawned threads (Issue #820)
    "ALTER TABLE thread_lineage ADD COLUMN notify_parent INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE thread_lineage ADD COLUMN notified_outcome TEXT",
    "ALTER TABLE thread_lineage ADD COLUMN notified_at REAL",
    "ALTER TABLE thread_lineage ADD COLUMN notified_count INTEGER NOT NULL DEFAULT 0",
    # why a finished wait could not wake its conversation (#2308)
    "ALTER TABLE pending_waits ADD COLUMN delivery_error TEXT",
    # "Later" moves a decision card to the end of its list (#2407)
    "ALTER TABLE decision_requests ADD COLUMN later_at TEXT",
]


async def init_db(db_path: str) -> None:
    """Initialize the database with the schema.

    For fresh databases the full SCHEMA is applied. For existing databases
    the migration statements add any missing columns idempotently.
    """
    async with aiosqlite.connect(db_path) as db:
        # WAL lets readers continue using the last committed snapshot while a
        # different connection holds a write transaction.
        await db.execute("PRAGMA journal_mode=WAL")
        await db.executescript(SCHEMA)
        for stmt in _MIGRATIONS:
            with contextlib.suppress(Exception):
                await db.execute(stmt)
        await db.commit()
        # Account-pool tables. Additive only: usage_stats keeps its original shape
        # (and the implicit login's rows), so an older release can still run here.
        await ensure_account_schema(db)
        await db.commit()
    logger.info("Database initialized at %s", db_path)
