"""Decision requests on the control plane (ADR-0024): read with a mark, kept or closed after it.

An agent that marks its thread ❓/👀/📋 may send the request in the body. A bare mark
leaves the thread's open requests alone: a thread may hold several cards (#1438). With no open
card the relay builds one (#1946), except for a bare ❓ while a wait is active: that call is
skipped, since the wait resumes the thread and the person has nothing to answer (#2427).
A finished thread (🏁/✅) closes every request aimed at it; an agent closes one card whose
matter its chat settled with ``DELETE /api/threads/{id}/decisions/{key}``.
"""

from __future__ import annotations

import dataclasses
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import web

from ..decision_accept import Fallback, accept_request, salvage_json
from ..decision_default import resolve_policy
from ..decision_request import KINDS, DecisionRequestSpec, has_request
from ..thread_marker import OUTCOME_ACTION, OUTCOME_REVIEW, OUTCOME_WAITING

if TYPE_CHECKING:
    from ..database.decision_repo import DecisionRequest, DecisionRequestRepository
    from ..database.settings_repo import SettingsRepository

logger = logging.getLogger(__name__)

#: The marker each request kind rides on.
OUTCOME_KINDS = {OUTCOME_WAITING: "waiting", OUTCOME_REVIEW: "review", OUTCOME_ACTION: "action"}
assert set(OUTCOME_KINDS.values()) == set(KINDS)


@dataclass(frozen=True)
class MarkRequest:
    """What a mark's body asked for: the card to keep (if any) and what was changed."""

    spec: DecisionRequestSpec | None = None
    warnings: tuple[str, ...] = ()
    #: The body carried no request at all: a bare mark.
    bare: bool = False


async def read_mark_request(
    request: web.Request,
    outcome: str,
    settings: SettingsRepository | None = None,
    *,
    thread_id: int | None = None,
    files: Sequence[str] = (),
    fallback: Fallback | None = None,
) -> MarkRequest:
    """The card a mark carries. Never refuses (#1946).

    A request is accepted whatever it says (:mod:`..decision_accept`): what was repaired,
    coerced or built is returned as warnings. Broken JSON is salvaged; what cannot be read
    becomes a card the relay builds from *fallback*. A bare mark (no body, or a body with
    no request fields) is returned as ``bare`` for the caller to decide. *files* are the
    thread's queued or delivered files, which a review may point at. Coercions are logged
    with their reason codes, never with the request's text (#1909).
    """
    # body_exists, not can_read_body: /candidate reads the body first for its
    # evidence, and aiohttp then reports it as unreadable though text() is cached.
    if not request.body_exists:
        return MarkRequest(bare=True)
    try:
        raw = await request.text()
    except Exception:
        logger.exception("mark body of thread %s could not be read", thread_id)
        raw = ""
    if not raw.strip():
        return MarkRequest(bare=True)
    body: Any
    salvaged = False
    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        body = salvage_json(raw)
        salvaged = True
    if not salvaged and not has_request(body):
        return MarkRequest(bare=True)
    kind = OUTCOME_KINDS.get(outcome)
    if kind is None:
        _log_coerced(thread_id, outcome, ["marker:not_a_question"])
        return MarkRequest(
            warnings=(
                "A decision request goes with /waiting, /review or /action; on this marker "
                "it was ignored and no card was created",
            )
        )
    # Read per request, so the owner's scope list applies without a restart (#1478),
    # including what the owner switched in the Console (#1759).
    try:
        policy = await resolve_policy(settings)
    except Exception:
        logger.exception("decision defaults could not be read; if_no_answer is off")
        policy = None
    scopes = policy.scopes if policy is not None else None
    accepted = accept_request(body, kind=kind, scopes=scopes, files=tuple(files), fallback=fallback)
    warnings = list(accepted.warnings)
    codes = list(accepted.coerced)
    if salvaged:
        codes.insert(0, "json:invalid")
        warnings.insert(
            0,
            "The body was not valid JSON; the relay read what it could. Use ccdb-ask, or "
            "write the JSON to a file and send it with --data-binary @file",
        )
    if codes:
        _log_coerced(thread_id, outcome, codes)
    elif warnings:
        logger.info(
            "decision request repaired: thread=%s outcome=%s repairs=%d",
            thread_id,
            outcome,
            len(warnings),
        )
    spec = dataclasses.replace(accepted.spec, repairs=tuple(warnings))
    return MarkRequest(spec=spec, warnings=tuple(warnings))


def _log_coerced(thread_id: int | None, outcome: str, reasons: list[str]) -> None:
    # "coerced", not "refused": since #1946 the card is shown anyway. The codes keep
    # measuring which parts of the format agents get wrong.
    logger.info(
        "decision request coerced: thread=%s outcome=%s reasons=%s",
        thread_id,
        outcome,
        ",".join(reasons),
    )


#: Where an agent queues files for the relay to attach at the end of its turn
#: (``cogs/event_processor.py``); ``.pending`` is the outbox a failed delivery left.
ATTACHMENT_MARKER_PREFIX = ".ccdb-attachments"


def queued_files(working_dir: str | None, thread_id: int) -> list[str]:
    """File names this thread queued for delivery, which a review card will show.

    Names only: the paths are the agent's, and nothing here opens the files. Unreadable
    markers count as nothing queued; the review is then judged on its text alone.
    """
    if not working_dir:
        return []
    marker = Path(working_dir) / f"{ATTACHMENT_MARKER_PREFIX}-{thread_id}"
    names: list[str] = []
    for path in (marker, marker.with_name(marker.name + ".pending")):
        try:
            lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
        except (OSError, UnicodeDecodeError):
            logger.warning("attachment marker %s could not be read", path)
            continue
        names.extend(Path(line.strip()).name for line in lines if line.strip())
    return names


#: Returned with every 🏁: the relay cannot read the reply this turn is about to end with.
CANDIDATE_CHECK = (
    "Before ending the turn, reread your final reply. If it still asks the person to do"
    " something (publish, send, delete, sign in, approve, check a draft) or offers to do"
    " more if they say so, the work is not finished: send that as a card on /action,"
    " /review or /waiting (the marker replaces 🏁) instead of leaving it in prose."
)


async def remember_mark(
    repo: DecisionRequestRepository | None,
    thread_id: int,
    outcome: str,
    spec: DecisionRequestSpec | None,
) -> DecisionRequest | None:
    """Keep *spec* as the thread's open request, or close what the new marker supersedes.

    Storing a request may fail loudly: the agent then marks again, which is idempotent.
    Closing is best-effort: the mark has landed, and the board hides a request whose
    thread no longer waits on the person anyway.
    """
    if repo is None:
        return None
    if spec is not None:
        return await repo.put(thread_id, spec, origin="mark", source_thread_id=thread_id)
    if outcome in OUTCOME_KINDS:
        # A bare ❓/👀/📋 is about something else; the thread's cards stay (#1438).
        return None
    try:
        await repo.close(thread_id, reason="finished")
    except Exception:
        logger.exception("decision requests of thread %d were not closed", thread_id)
    return None


async def close_decision(
    repo: DecisionRequestRepository | None, raw_thread: str, key: str, reason: str | None
) -> web.Response:
    """DELETE /api/threads/{thread_id}/decisions/{key}: the agent says a card is settled.

    For a decision the person made in the chat instead of on the card. *reason* is kept
    (``answered`` by default). Closing a card that is not open is not an error.
    """
    if repo is None:
        return web.json_response({"error": "decision requests are not available"}, status=503)
    try:
        thread_id = int(raw_thread)
    except ValueError:
        return web.json_response({"error": "Invalid thread_id"}, status=400)
    if not 0 < len(key) <= 40:
        return web.json_response({"error": "key must be 1-40 characters"}, status=400)
    # A card sent without a key is stored under "": "_" names it in a URL.
    if key == "_":
        key = ""
    why = (reason or "answered").strip()[:40] or "answered"
    closed = await repo.close(thread_id, reason=why, key=key)
    return web.json_response({"status": "closed" if closed else "not open", "closed": closed})
