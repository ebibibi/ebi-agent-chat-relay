"""Every repository a deployment needs, built without touching a frontend.

``setup_bridge`` used to open the database and construct ten repositories in
the middle of wiring Discord cogs. The two jobs are unrelated: nothing here
knows what a thread looks like, and a Teams deployment needs exactly the same
stores with none of the Discord wiring around them.

Separating them also makes the deployment-isolation story checkable in one
place. Every repository below shares a single SQLite file, so that path is
where two deployments would silently start sharing sessions, claims and
lounge history — the thing ``DataLayout`` exists to prevent.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from claude_code_core.attention_repo import HumanActivityRepository
from claude_code_core.human_activity import note_human_activity

from .database.ask_repo import PendingAskRepository
from .database.claims_repo import ClaimRepository
from .database.decision_repo import DecisionRequestRepository
from .database.frontend_thread_repo import FrontendThreadRepository
from .database.html_comment_repo import HtmlCommentRepository
from .database.ingest_repo import IngestResultRepository
from .database.lineage_repo import ThreadLineageRepository
from .database.lounge_repo import LoungeRepository
from .database.models import init_db
from .database.notice_repo import NoticeRepository
from .database.pages_repo import PageRepository
from .database.repository import SessionRepository, UsageStatsRepository
from .database.resume_repo import PendingResumeRepository
from .database.review_repo import ReviewDeckRepository
from .database.settings_repo import SettingsRepository
from .database.situation_repo import ThreadSituationRepository
from .database.summary_repo import ThreadSummaryRepository
from .database.switches_repo import SwitchRepository
from .database.wait_repo import WaitRepository

logger = logging.getLogger(__name__)

__all__ = ["SessionStores", "build_session_stores"]


@dataclass(frozen=True)
class SessionStores:
    """The repositories that back a running deployment, frontend-agnostic."""

    db_path: str
    sessions: SessionRepository
    settings: SettingsRepository
    asks: PendingAskRepository
    lounge: LoungeRepository
    claims: ClaimRepository
    resumes: PendingResumeRepository
    usage: UsageStatsRepository
    ingest: IngestResultRepository
    summaries: ThreadSummaryRepository
    frontend_threads: FrontendThreadRepository
    lineage: ThreadLineageRepository
    #: What a parent thread says about where its work stands (the Console's family panel).
    situations: ThreadSituationRepository
    decisions: DecisionRequestRepository
    #: Human messages that reached a session — the input of the attention estimate.
    attention: HumanActivityRepository
    #: Waits a session registered before ending its turn (``/api/waits``).
    waits: WaitRepository
    #: Screens automation adds to the Console by registering data (``/api/pages``).
    pages: PageRepository
    #: Review decks: visual checks a person swipes through in the Console (ADR-0030).
    reviews: ReviewDeckRepository | None = None
    #: On/off settings scripts register and a person flips in the Console (ADR-0038).
    switches: SwitchRepository | None = None
    #: Notices with a kind: the fyi digest queue and incident threads (``/api/notify``).
    notices: NoticeRepository | None = None
    html_comments: HtmlCommentRepository | None = None


async def build_session_stores(session_db_path: str) -> SessionStores:
    """Open (creating if needed) the session database and build every repository.

    Args:
        session_db_path: The one file all of these share.

    Returns:
        The stores, ready to use. Repositories that need their own schema have
        already initialised it, so a caller never has to remember which ones do.
    """
    os.makedirs(os.path.dirname(session_db_path) or ".", exist_ok=True)
    await init_db(session_db_path)

    ingest = IngestResultRepository(session_db_path)
    await ingest.init_db()
    summaries = ThreadSummaryRepository(session_db_path)
    await summaries.init_db()
    attention = HumanActivityRepository(session_db_path)
    await attention.init_db()
    await _seed_human_activity(attention)
    pages = PageRepository(session_db_path)
    await pages.init_db()
    # One copy per content of files attached before uploads were deduplicated (#1601).
    pages.start_merging_duplicate_files()
    reviews = ReviewDeckRepository(session_db_path)
    await reviews.init_db()
    html_comments = HtmlCommentRepository(session_db_path)
    await html_comments.init_db()
    switches = SwitchRepository(session_db_path)
    await switches.init_db()
    notices = NoticeRepository(session_db_path)
    await notices.init_db()

    # Adopt every thread this deployment already has, so the ledger answers for
    # all of its conversations rather than only the ones opened from now on.
    # Idempotent: a no-op on every run after the first.
    frontend_threads = FrontendThreadRepository(session_db_path)
    await frontend_threads.backfill_discord()

    logger.info("Session DB initialized: %s", session_db_path)
    return SessionStores(
        db_path=session_db_path,
        sessions=SessionRepository(session_db_path),
        settings=SettingsRepository(session_db_path),
        asks=PendingAskRepository(session_db_path),
        lounge=LoungeRepository(session_db_path),
        claims=ClaimRepository(session_db_path),
        resumes=PendingResumeRepository(session_db_path),
        usage=UsageStatsRepository(session_db_path),
        ingest=ingest,
        summaries=summaries,
        frontend_threads=frontend_threads,
        lineage=ThreadLineageRepository(session_db_path),
        situations=ThreadSituationRepository(session_db_path),
        decisions=DecisionRequestRepository(session_db_path),
        attention=attention,
        waits=WaitRepository(session_db_path),
        pages=pages,
        reviews=reviews,
        html_comments=html_comments,
        switches=switches,
        notices=notices,
    )


async def _seed_human_activity(attention: HumanActivityRepository) -> None:
    """Start the restart quiet rule's clock from the latest recorded human message."""
    try:
        latest = await attention.latest_live_at()
    except Exception:
        logger.warning("Could not read the latest human activity", exc_info=True)
        return
    if latest is not None:
        note_human_activity("history", at=latest.timestamp())
