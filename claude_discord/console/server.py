"""The console listener: a narrow, authenticated API plus the web client.

This is deliberately *not* the control plane. ``ApiServer`` on
``127.0.0.1:API_PORT`` can schedule tasks, spawn arbitrary prompts with
attachments and post as the bot, and it trusts anything that reaches it. The
console exposes a handful of operations a human triaging work needs —
read the board, read a thread, change an item, reply, mark done, start a
captured item — and authenticates every request (see ``auth.py``).

The JSON API under ``/console/api`` is the contract. The bundled web client is
one consumer of it; a terminal or desktop client can be another.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import discord
from aiohttp import web

from claude_code_core.account_pool import HOME_ENV_VAR
from claude_code_core.async_tasks import cancel_and_wait
from claude_code_core.attention_repo import AttentionRecorder

from .. import anonymize_policy
from ..account_turns import session_home
from ..auto_close import AutoClosePolicy
from ..automation_routes import ConsoleRoutes as AutomationConsoleRoutes
from ..commands import CONSOLE, CommandContext, CommandRegistry, default_registry
from ..database.pages_repo import PageRepository
from ..database.review_repo import ReviewDeckRepository
from ..decision_answer import COMPLETE_ANSWER_NOTE, Choice, compose_answer, read_choice
from ..decision_default import DefaultPolicy, resolve_policy
from ..decision_request import card_closed_note
from ..human_activity import note_human_activity
from ..jobs.host import ConsoleJobs
from ..listening import PortInUseError, start_listener
from ..message_actions import message_actions
from ..notice_kinds import NOTICE_ORIGIN
from ..pause_offer import PAUSE_DONE_NOTE, PAUSE_ORIGIN, PauseOffers
from ..resumption import Resume, own_resumes, reporting_links
from ..routines import Engine as RoutineEngine
from ..server_shutdown import STOP_GRACE_SECONDS
from ..teams_exporter import source_tags
from ..thread_marker import OUTCOME_DONE, thread_outcome
from ..thread_status import request_thread_outcome, schedule_thread_outcome
from ..turn_ai import TurnAI, TurnAIError, parse_turn_ai
from ..version import running_version
from . import board_slots, goal_session_start, handoff, placement, pull_boards
from .anonymize_routes import AnonymizeRoutes, choice_from
from .attention import console_activity
from .auth import ConsoleAuthConfig, ConsoleAuthenticator, ConsoleAuthError
from .auth_routes import AUTH_PREFIX, AuthRoutes
from .board import DONE_KEEP_DAYS, BuiltItems, SessionInfo, ThreadSnapshot, build_board, trim_done
from .board_delta import BoardVersions, Digests, ItemDigests, digest_signature
from .board_preview import BOARDS, COMPACT_PHONE, FLUENT, KANBAN, PreviewRoutes
from .cli_login import CliLogin, login_commands
from .cli_login_routes import CliLoginRoutes
from .codex_compact import CompactError, compact_codex_session
from .commands import (
    CONTROL_COMMANDS,
    HANDLED_BUILTINS,
    CommandError,
    SkillLoader,
    catalog,
    default_skill_loader,
    run_command,
    skill_prompt,
)
from .completion_followup import CompletionFollowup, FollowupContext
from .completion_followup_routes import CompletionFollowupRoutes
from .console_state import ConsoleStateRepository
from .conversations import Conversation, ConversationRepository
from .db_version import DbVersion
from .decision_cleanup import DecisionReviewer
from .decision_defaults import DecisionDefaulter
from .decision_defaults_routes import DecisionDefaultsRoutes
from .deliverables import DeliverableCollector
from .drawio import DRAWIO, Diagrams, editor_origin
from .files import resolve_file
from .finder import Agent, FinderRoutes, finder_agent
from .front_door import FrontDoorConfig, install_front_door
from .goal_tree_api import GoalTreeRoutes
from .goals_api import GoalRoutes
from .guide import build_guide
from .html_brief import html_brief_template
from .http_helpers import error_response as _error
from .http_helpers import json_object
from .job_events import JobFailureEvents
from .job_routes import JobRoutes
from .logsafe import q as _q
from .memo import Memo
from .messages import KIND_ACTIVITY, serialize_message, with_kind
from .night import NightSettings
from .night_desk import NightDesk
from .night_routes import NightRoutes
from .night_shift import NightShift
from .note_ask import NoteAskRoutes
from .note_delivery import NoteDelivery
from .note_filing import NoteFiling
from .oidc import OidcClient, OidcConfig, provider_name
from .page_loads import PageLoadLog, TimingRoutes
from .pages import PageRoutes, register_actions
from .parent_mode_routes import ParentModeRoutes
from .passkey_store import PasskeyStore
from .passkeys import PasskeyService
from .places import PlaceError, PlaceRepository
from .places import clean_name as clean_place
from .push import PushNotifier, PushSubscriptions, load_vapid
from .push_routes import PushRoutes
from .quick_ask import QUICK_ASK, QuickAsk
from .ratelimit import RateLimiter
from .recent_rows import RecentRowCaches, read_recent
from .request_files import DISCORD_CACHE_SECONDS, DISCORD_SCAN, attachment_files, files_for
from .restart_routes import RestartRoutes, restart_state
from .reviews import ReviewRoutes
from .schedules import ScheduleRoutes
from .search import SearchRoutes
from .secretary import SecretaryEventRepository, SecretaryRoutes, apply_deferrals, build_secretary
from .shared_runs import SharedRuns
from .social_settings import SocialSettingsRoutes
from .starter import OPENING_MESSAGES, started_by
from .surface import apply_outcome
from .switches import SwitchRoutes
from .thread_notes import session_note_writes
from .tidy import ThreadTidy
from .tidy_routes import TidyRoutes
from .timing import RequestTimer
from .triage import INTERVAL_SECONDS as TRIAGE_INTERVAL_SECONDS
from .triage import (
    VIDEO_TAG,
    TriagedItems,
    Triager,
    TriageRepository,
    apply_triage,
)
from .triage_models import CLAUDE_TIDY_MODEL, CLAUDE_TRIAGE_MODEL, BackendAsk, installed
from .ui_defaults import ui_defaults
from .unchanged import signature, signed_response, without_slots
from .uploads import (
    MAX_ATTACHMENTS_PER_REPLY,
    UploadError,
    resolve_upload,
    save_upload,
    size_limit,
    with_attachments,
)
from .usage import UsageReader
from .vault import NoteIndex, Vault
from .views import SavedViewRepository, ViewRoutes
from .work_repo import (
    STATE_DONE,
    STATE_OPEN,
    WorkItem,
    WorkItemError,
    WorkItemRepository,
    thread_item_id,
)
from .workspace import Workspace, WorkspaceError
from .workspace_api import WorkspaceRoutes
from .workspace_plan import WorkspacePlan, discover_plugin
from .workspace_records import RecordWatcher

#: The Workspace entries, and per path the tasks and stamps the guide compares.
WorkspaceState = tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]

if TYPE_CHECKING:
    from claude_code_core.account_router import AccountRouter

    from ..crash_recovery import InflightTracker
    from ..database.decision_repo import DecisionRequest, DecisionRequestRepository
    from ..ext.api_server import ApiServer
    from .host import ConsoleSessionHost

logger = logging.getLogger(__name__)

#: Standing conversations the board leaves out: feeds written for agents, not people (#1930).
_HIDDEN_STANDING = frozenset({"lounge"})

STATIC_DIR = Path(__file__).parent / "static"
API_PREFIX = "/console/api"
#: Mutations must carry this header. A cross-site form or fetch cannot set a
#: custom header without a CORS preflight, which this listener never answers.
CSRF_HEADER = "X-Console-Request"

MAX_REPLY_CHARS = 4000
#: How often session transcripts are checked for Workspace record writes.
RECORD_INTERVAL_SECONDS = 60.0
#: Sessions idle longer than this are not read for record writes.
RECORD_HORIZON_DAYS = 14
#: How long the Workspace entry list offered to the triage model is reused.
WORKSPACE_INDEX_SECONDS = 300.0
MAX_HISTORY = 100
DEFAULT_HISTORY = 50
#: How many raw Discord messages a chat thread's history may read to fill the
#: window. The window counts conversation (human and agent) messages; activity
#: such as tool-call logs is hidden by default and can outnumber them several
#: times over, so reading only ``limit`` raw messages lost files delivered a
#: few turns earlier. Each 100 is one Discord REST page.
MAX_HISTORY_SCAN = 500
#: Messages older than the newest page are reused this long. The client polls
#: a running thread every few seconds; without this, a long thread would cost
#: up to five REST pages per poll instead of one.
HISTORY_OLDER_TTL_SECONDS = 60.0
MAX_TRIAGE_MESSAGES = 20
MAX_TRIAGE_EMBED_CHARS = 2000


def _triage_embed_text(embeds: Any) -> str:
    """Keep only bounded, human-readable embed text for the triage prompt."""
    if not isinstance(embeds, (list, tuple)):
        return ""
    parts: list[str] = []
    remaining = MAX_TRIAGE_EMBED_CHARS
    for embed in embeds:
        if not isinstance(embed, dict):
            continue
        title = str(embed.get("title") or "").strip()
        description = str(embed.get("description") or "").strip()
        text = " — ".join(part for part in (title, description) if part)
        if not text:
            continue
        part = f"[Embed] {text}"
        if parts:
            part = "\n" + part
        if len(part) > remaining:
            part = part[:remaining]
        if part:
            parts.append(part)
            remaining -= len(part)
        if remaining <= 0:
            break
    return "".join(parts)


#: How long the archived-thread listing is reused. Listing archives is a REST
#: call per channel; the board is polled every few seconds.
ARCHIVE_CACHE_SECONDS = 120.0
ARCHIVE_LIMIT_PER_CHANNEL = 50
#: Mutations per identity per minute.
MUTATION_RATE_PER_MINUTE = 60
#: Setup-code checks per minute, across every caller (see ``auth_routes``).
#: High enough that flooding it is a flood, low enough that guessing a ~50-bit
#: code within its 15 minutes is hopeless.
AUTH_RATE_PER_MINUTE = 120
MAX_BODY_BYTES = 64 * 1024
#: How long the board waits for pages that compute themselves after a change (see ``_menu``).
MENU_PATIENCE_SECONDS = 0.5
IDENTITY = web.RequestKey("console_identity", str)

_STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".webmanifest": "application/manifest+json",
}
_SECURITY_HEADERS = {
    "Content-Security-Policy": (
        # Markdown documents may embed HTTPS images; scripts and API connections stay restricted.
        "default-src 'self'; img-src 'self' data: https:; "
        # A page's stored video plays from a blob the Console fetched with its credentials.
        "media-src 'self' blob:; "
        "style-src 'self'; script-src 'self'; "
        # Discord's CDN is also readable (CORS "*") so a chat attachment can be previewed.
        "connect-src 'self' https://cdn.discordapp.com https://media.discordapp.net; "
        # Only the Console's own pages are framed (ADR-0039 removed embedded dashboards).
        "frame-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}

#: The HTML preview frame (static/html-frame.html). A delivered page's own CSS must apply, so
#: this one document gets its own policy instead of the console's: inline styles and embedded
#: images/fonts only, no network, no script but the frame's own inline one (allowed by its hash:
#: a script fetched from this opaque-origin frame would carry no SameSite cookie, so a proxy such
#: as Cloudflare Access in front of the Console would refuse it), framed only by the console.
#: Popups are allowed so a clicked link opens in a new tab (the page itself runs no script).
HTML_FRAME = "html-frame.html"
_HTML_FRAME_HEADERS = {
    "Content-Security-Policy": (
        "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox; "
        "default-src 'none'; script-src 'sha256-6GjGBtxatODhK4WEk1xDW/6Y+16DsBJj+VFTMKbCt18='; "
        "style-src 'unsafe-inline'; img-src data:; font-src data:; "
        "frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
    ),
    "X-Frame-Options": "SAMEORIGIN",
}


#: The thread a "Resume" button continues: a short instruction, not a new task.
RESUME_PROMPT = (
    "▶ Resumed from the console after a pause. Carry on from where you stopped; "
    "if you were waiting on something, say what."
)
#: Where a limit changed from the console is kept (the settings table).
SLOTS_SETTING = "console.max_sessions"
#: Page load times, beside the session database (see page_loads.py for why not inside it).
PAGE_LOADS_FILE = "console_page_loads.jsonl"


def _no_skills(backend: str) -> list[dict[str, str]]:
    """The defaults picker lists no skills: they belong to a conversation."""
    return []


def _listed(value: object) -> list[object]:
    """A JSON list field as a list; anything else that is set becomes one bad entry."""
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


class _StaticFiles:
    """The shell's files, read once per change and named by a version of their content."""

    _REFERENCE = re.compile(r"""(["'])/static/([A-Za-z0-9_.-]+)\1""")

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._files: dict[Path, tuple[tuple[int, int], bytes, str]] = {}
        self._listing: tuple[float, dict[str, Path]] = (0.0, {})

    def listing(self) -> dict[str, Path]:
        """Name -> path of every file, listed again at most once a second."""
        now = time.monotonic()
        if not self._listing[1] or now - self._listing[0] > 1.0:
            self._listing = (now, {p.name: p for p in self.directory.iterdir() if p.is_file()})
        return self._listing[1]

    def read(self, path: Path) -> tuple[bytes, str]:
        """(content, version); read again whenever the file changed on disk."""
        stat = path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        cached = self._files.get(path)
        if cached is None or cached[0] != key:
            body = path.read_bytes()
            cached = (key, body, hashlib.sha256(body).hexdigest()[:16])
            self._files[path] = cached
        return cached[1], cached[2]

    def versioned_page(self, page: bytes, allowed: dict[str, Path]) -> bytes:
        """*page* with every ``/static/<name>`` it names carrying ``?v=<version>``."""

        def versioned(match: re.Match[str]) -> str:
            quote, name = match[1], match[2]
            path = allowed.get(name)
            if path is None:
                return match[0]
            return f"{quote}/static/{name}?v={self.read(path)[1]}{quote}"

        return self._REFERENCE.sub(versioned, page.decode("utf-8")).encode("utf-8")


_COMPRESSIBLE = frozenset(
    {"application/json", "text/html", "text/css", "text/javascript", "application/javascript"}
)
# Below this a gzip header and the CPU cost outweigh what is saved.
_COMPRESS_MIN_BYTES = 1024


def _compress(request: web.Request, response: web.StreamResponse) -> None:
    """Gzip a text response the browser can take compressed.

    The board is polled every few seconds and runs to hundreds of kilobytes of
    JSON; compressed it is roughly a ninth of that, which is what a phone on a
    slow link actually feels.
    """
    if not isinstance(response, web.Response) or response.prepared:
        return
    if response.content_type not in _COMPRESSIBLE:
        return
    body = response.body
    if not isinstance(body, bytes | bytearray) or len(body) < _COMPRESS_MIN_BYTES:
        return
    if "gzip" not in request.headers.get("Accept-Encoding", "").lower():
        return
    response.enable_compression(web.ContentCoding.gzip)


def _iso(value: Any) -> str | None:
    if value is None or not hasattr(value, "astimezone"):
        return None
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _thread_of(item_id: str) -> int | None:
    """The thread behind ``t<id>``; a written-down item (``c<hex>``) has none."""
    if not item_id.startswith("t"):
        return None
    try:
        return int(item_id[1:])
    except ValueError:
        return None


#: Messages a follow-up that cannot fork reads from the end of the finished conversation.
FOLLOWUP_TAIL = 8


class KeptBoard:
    """What one scope's last board was made of, item by item."""

    def __init__(self) -> None:
        self.built = BuiltItems()
        self.triaged = TriagedItems()
        self.digests = ItemDigests()


class ConsoleServer:
    """Owns the console listener. Reads ccdb state through ``api_server``."""

    def __init__(
        self,
        api_server: ApiServer,
        work_repo: WorkItemRepository,
        authenticator: ConsoleAuthenticator,
        *,
        host: str = "127.0.0.1",
        port: int,
        usage: UsageReader | None = None,
        conversations: ConversationRepository | None = None,
        host_session: ConsoleSessionHost | None = None,
        passkeys: PasskeyService | None = None,
        oidc: OidcClient | None = None,
        store: PasskeyStore | None = None,
        skills: SkillLoader | None = None,
        codex_compactor: Callable[..., Awaitable[None]] | None = None,
        triage: TriageRepository | None = None,
        places: PlaceRepository | None = None,
        account_router: AccountRouter | None = None,
        cli_login: CliLogin | None = None,
        views: SavedViewRepository | None = None,
        secretary_events: SecretaryEventRepository | None = None,
        state_repo: ConsoleStateRepository | None = None,
    ) -> None:
        self.api = api_server
        #: Secretary mode's trial metrics; None turns recording off.
        self.secretary_events = secretary_events
        #: Named rules over the board; None leaves the list empty.
        self.views = views
        #: Signs the agent CLIs in from the browser; None hides the screen.
        self.cli_login = cli_login
        #: Account pools: where a pooled session's transcript lives. None: ambient only.
        self.account_router = account_router
        #: Lists skills per backend for slash-command autocomplete; None reads the disk.
        self._skills = skills
        self._registry: CommandRegistry | None = None
        #: Runs ``/compact`` on a Codex session; injected so tests spawn nothing.
        self._codex_compact = codex_compactor or compact_codex_session
        #: Threads being compacted; a reply waits instead of racing the rewrite.
        self._compacting: set[int] = set()
        self.work_repo = work_repo
        #: Overlapping polls share one board computation instead of slowing each other down.
        self._shared = SharedRuns()
        #: The board is rebuilt only when what it is made of changed (#2006).
        self._memo = Memo()
        #: What the last board of each scope was made of, so the next one computes only the
        #: items that changed (#2531).
        self._kept = {"items": KeptBoard(), "recent": KeptBoard()}
        self._recent_rows = RecentRowCaches()
        #: Per language, the menu being computed and the last one that finished.
        self._menu_runs: dict[str, asyncio.Task[list[dict[str, Any]]]] = {}
        self._menus: dict[str, list[dict[str, Any]]] = {}
        self._warm_task: asyncio.Task[None] | None = None
        self._versions = BoardVersions()
        self._db_version = DbVersion(work_repo.db_path)
        self.workspace = Workspace.discover()
        self.workspace_plan = WorkspacePlan.discover(self.workspace)
        #: Reads session transcripts for the Workspace records each thread wrote.
        self.workspace_records = RecordWatcher()
        self._records_seen: dict[int, str] = {}
        #: Item id → the activity whose drifted records the board already wrote back.
        self._written_back: dict[str, str] = {}
        self._records_task: asyncio.Task[None] | None = None
        self._defaulter: DecisionDefaulter | None = None
        #: Post-completion note updates (ADR-0044); built on first use.
        self._followup: CompletionFollowup | None = None
        self._vault: Vault | None = None
        self._note_index: NoteIndex | None = None
        #: Note updates still on their way into the notes folder.
        self.note_delivery = NoteDelivery()
        self._workspace_index_cache: tuple[float, list[tuple[str, str]]] | None = None
        #: The model's priority and deadline guesses; None turns automatic triage off.
        self.triage = triage
        #: The managed list of places work can be bound to.
        self.places = places
        self._triager: Triager | None = None
        self._placement: placement.PlacementBackfill | None = None
        #: The model call background work uses; kept for a Workspace connected later.
        self._triage_ask: tuple[Callable[[str], Awaitable[str | None]], str] | None = None
        #: The console's own conversations. Work started here lives in them,
        #: not in a chat thread; chat threads are still shown alongside.
        self.conversations = conversations
        #: thread id -> (expiry, raw messages newest first); see _older_history.
        self._older_cache: dict[int, tuple[float, list[Any]]] = {}
        self.sessions = host_session
        self.usage = usage
        self.auth = authenticator
        self.host = host
        self.port = port
        self._limiter = RateLimiter(MUTATION_RATE_PER_MINUTE)
        self._static = _StaticFiles(STATIC_DIR)
        auth_limiter = RateLimiter(AUTH_RATE_PER_MINUTE)
        store = store or (passkeys.store if passkeys is not None else None)
        self.auth_routes = (
            AuthRoutes(authenticator, store, passkeys, auth_limiter.allow, oidc=oidc)
            if store is not None and (passkeys is not None or oidc is not None)
            else None
        )
        self._archive_cache: tuple[float, list[Any]] | None = None
        #: thread id -> "human" / "auto": who started it. Fixed once known (see starter.py).
        self._starters: dict[int, str] = {}
        self._archive_lock = asyncio.Lock()
        self._search_threads: dict[int, Any] = {}
        #: The read-only agent of the AI thread finder (#1972); None = plain search.
        self.finder_agent: Agent | None = None
        self._runner: web.AppRunner | None = None
        self._start_locks: dict[str, asyncio.Lock] = {}
        # Strong references: the loop keeps only weak ones to running tasks.
        self._tasks: set[asyncio.Task[Any]] = set()
        #: Request id -> (expiry, files): a chat thread's attachments, read once (#1374).
        self._request_files_cache: dict[int, tuple[float, list[dict[str, str]]]] = {}
        #: What each family produced, for the situation panel (#1537).
        self.deliverables = DeliverableCollector(
            lineage=self._lineage,
            conversations=lambda: self.conversations,
            chat_thread=self._chat_thread,
            bot_id=self._bot_id,
            records=self._family_records,
        )
        #: Night settings and the morning brief (#1476); None without a state table.
        self.night_desk = self._build_night_desk(state_repo)
        #: The 🌙 night shift (#1511): hands the agents' own next moves over for the night.
        self.night_shift = self._build_night_shift(state_repo)
        if self.night_desk is not None:
            self.night_desk.night_shift = self.night_shift
        #: Web Push to subscribed devices (#1812); None without a VAPID key or a state table.
        self.push = self._build_push(state_repo)
        self.tidy = self._build_tidy(state_repo)
        self.board_slots: dict[str, board_slots.BoardSlots] = {}
        self.app = self._build_app()

    def _background(self, coro: Any) -> None:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._task_finished)

    def _task_finished(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.error("console: background delivery failed", exc_info=task.exception())

    # -- app ---------------------------------------------------------------
    def _build_app(self) -> web.Application:
        app = web.Application(client_max_size=MAX_BODY_BYTES, middlewares=[self._middleware])
        timer = RequestTimer(API_PREFIX)
        timer.install(app)
        r = app.router
        page_loads = PageLoadLog(Path(self.work_repo.db_path).with_name(PAGE_LOADS_FILE))
        TimingRoutes(timer, page_loads).register(r, API_PREFIX)
        r.add_get("/", self.index)
        r.add_get("/static/{name}", self.static)
        # The service worker lives at the root so its scope covers the whole Console (#1812).
        r.add_get("/sw.js", self.service_worker)
        r.add_get(f"{API_PREFIX}/me", self.me)
        r.add_get(f"{API_PREFIX}/board", self.board)
        r.add_post(f"{API_PREFIX}/board/share/{{thread}}", self.share_board)
        search_routes = SearchRoutes(self)
        r.add_get(f"{API_PREFIX}/search", search_routes.search)
        r.add_get(f"{API_PREFIX}/archive/{{thread_id}}", search_routes.archived)
        finder = FinderRoutes(
            self, search_routes.hits, search_routes.resolve, lambda request: request[IDENTITY]
        )
        r.add_post(f"{API_PREFIX}/find", finder.find)
        r.add_post(f"{API_PREFIX}/find/cancel", finder.cancel)
        workspace_routes = WorkspaceRoutes(self)
        r.add_get(f"{API_PREFIX}/workspace", workspace_routes.read)
        r.add_post(f"{API_PREFIX}/workspace/connect", workspace_routes.connect)
        r.add_get(f"{API_PREFIX}/workspace/document", workspace_routes.document)
        r.add_get(f"{API_PREFIX}/workspace/plan", workspace_routes.plan)
        r.add_get(f"{API_PREFIX}/workspace/context", workspace_routes.context)
        r.add_get(f"{API_PREFIX}/workspace/note", workspace_routes.note)
        r.add_put(f"{API_PREFIX}/workspace/note", workspace_routes.save_note)
        note_ask = NoteAskRoutes(self)
        quick_ask = QuickAsk(lambda: self.account_router, self._settings_repo)
        r.add_post(f"{API_PREFIX}/quick-ask", quick_ask.ask)
        r.add_get(f"{API_PREFIX}/quick-ask/ai", quick_ask.catalog)
        quick_preview = PreviewRoutes(QUICK_ASK, self._settings_repo, lambda req: req[IDENTITY])
        r.add_get(f"{API_PREFIX}/preview/quick-ask", quick_preview.read)
        r.add_post(f"{API_PREFIX}/preview/quick-ask", quick_preview.change)
        r.add_post(f"{API_PREFIX}/workspace/note/ask", note_ask.ask)
        r.add_get(f"{API_PREFIX}/workspace/note/threads", note_ask.threads)
        r.add_get(f"{API_PREFIX}/workspace/file", workspace_routes.file)
        r.add_get(f"{API_PREFIX}/workspace/backlinks", workspace_routes.backlinks)
        r.add_get(f"{API_PREFIX}/workspace/notes", workspace_routes.notes)
        r.add_get(f"{API_PREFIX}/workspace/search", workspace_routes.search)
        r.add_get(f"{API_PREFIX}/workspace/resolve", workspace_routes.resolve)
        r.add_get(f"{API_PREFIX}/workspace/exclude", workspace_routes.excludes)
        r.add_put(f"{API_PREFIX}/workspace/exclude", workspace_routes.excludes)
        r.add_post(f"{API_PREFIX}/workspace/tasks", workspace_routes.change)
        r.add_patch(f"{API_PREFIX}/workspace/tasks", workspace_routes.change)
        r.add_post(f"{API_PREFIX}/workspace/handoff", self.workspace_handoff)
        r.add_post(f"{API_PREFIX}/workspace/run", workspace_routes.run)
        goal_routes = self.goal_routes = GoalRoutes(self)
        r.add_get(f"{API_PREFIX}/goals", goal_routes.read)
        r.add_post(f"{API_PREFIX}/goals", goal_routes.change)
        r.add_put(f"{API_PREFIX}/goals/config", goal_routes.config)
        # The goal tree is the default layout (ADR-0049). Its /goals/tree routes answer 404 while
        # the flat list is chosen. /preview/goal-tree keeps its old address for existing clients.
        tree_routes = self.goal_tree_routes = GoalTreeRoutes(self)
        r.add_get(f"{API_PREFIX}/preview/goal-tree", tree_routes.preview_read)
        r.add_post(f"{API_PREFIX}/preview/goal-tree", tree_routes.preview_change)
        r.add_get(f"{API_PREFIX}/goals/tree", tree_routes.read)
        r.add_post(f"{API_PREFIX}/goals/tree", tree_routes.place)
        r.add_post(f"{API_PREFIX}/goals/tree/rebind", tree_routes.rebind)
        r.add_get(f"{API_PREFIX}/goals/tree/check", tree_routes.check.read)
        r.add_post(f"{API_PREFIX}/goals/tree/check", tree_routes.check.start)
        r.add_post(f"{API_PREFIX}/goals/tree/refresh", tree_routes.refresh.start)
        r.add_get(f"{API_PREFIX}/usage", self.usage_read)
        CliLoginRoutes(self.cli_login, lambda request: request[IDENTITY]).register(r, API_PREFIX)
        r.add_get(f"{API_PREFIX}/defaults", self.defaults_read)
        r.add_post(f"{API_PREFIX}/defaults", self.defaults_change)
        for path in ("/defaults/children", "/items/{item_id}/children"):
            r.add_get(API_PREFIX + path, self.child_preferences)
            r.add_post(API_PREFIX + path, self.child_preferences)
        r.add_get(f"{API_PREFIX}/places", self.places_read)
        r.add_post(f"{API_PREFIX}/places", self.place_add)
        r.add_patch(f"{API_PREFIX}/places", self.place_rename)
        r.add_delete(f"{API_PREFIX}/places", self.place_delete)

        async def routine_alert(key: str, status: str) -> None:
            if self.push is not None:
                await self.push.routine_failure(key, status)

        async def job_notice(key: str | None, name: str, status: str) -> None:
            if self.push is not None:
                await self.push.job_notice(key, name, status)

        self.jobs = ConsoleJobs(self.work_repo.db_path, job_notice, JobFailureEvents(self.api.bot))
        self.routines = RoutineEngine(self.work_repo.db_path, routine_alert)
        self.routines.add(
            "goal-check",
            tree_routes.check.review,
            name="Goal consistency check",
            interval_seconds=86400,
        )
        self.note_filing = NoteFiling(self.workspace, self.routines, self._settings_repo)
        self.note_filing.register()
        self.routines.register(app, API_PREFIX)
        ScheduleRoutes(self, lambda req: req[IDENTITY]).register(r, API_PREFIX)
        JobRoutes(self.jobs, lambda req: req[IDENTITY]).register(r, API_PREFIX)
        AutomationConsoleRoutes(
            self._backend_settings, lambda req: req[IDENTITY], self.jobs
        ).register(r, API_PREFIX)
        CompletionFollowupRoutes(self._backend_settings, lambda req: req[IDENTITY]).register(
            r, API_PREFIX
        )
        DecisionDefaultsRoutes(self._backend_settings, lambda req: req[IDENTITY]).register(
            r, API_PREFIX
        )
        SocialSettingsRoutes(self._settings_repo, lambda req: req[IDENTITY]).register(r, API_PREFIX)
        ParentModeRoutes(
            self._backend_settings,
            lambda item_id: self._command_key(item_id),
            lambda thread_id: self._parent_of(thread_id),
            lambda req: req[IDENTITY],
        ).register(r, API_PREFIX)
        view_routes = ViewRoutes(self, self.views)
        r.add_get(f"{API_PREFIX}/views", view_routes.read)
        r.add_post(f"{API_PREFIX}/views", view_routes.add)
        r.add_patch(f"{API_PREFIX}/views/{{view_id}}", view_routes.patch)
        r.add_delete(f"{API_PREFIX}/views/{{view_id}}", view_routes.delete)
        page_routes = self._page_routes = PageRoutes(self.api, self._settings_repo)
        register_actions(r, self, API_PREFIX, lambda req: req[IDENTITY])
        self.goal_ask: Any = None
        self.providers = pull_boards.Runtime(self, tree_routes, workspace_routes, note_ask)
        board_slots.register(r, self, API_PREFIX, lambda req: req[IDENTITY])
        self.drawio_origin = editor_origin()
        if self.drawio_origin:
            preview = PreviewRoutes(DRAWIO, self._settings_repo, lambda req: req[IDENTITY])
            r.add_get(f"{API_PREFIX}/preview/drawio", preview.read)
            r.add_post(f"{API_PREFIX}/preview/drawio", preview.change)
            diagrams = Diagrams(self, self.drawio_origin)
            r.add_get(f"{API_PREFIX}/drawio", diagrams.handle)
            r.add_post(f"{API_PREFIX}/drawio", diagrams.handle)
        board_preview = PreviewRoutes(BOARDS, self._settings_repo, lambda req: req[IDENTITY])
        r.add_get(f"{API_PREFIX}/preview/boards", board_preview.read)
        r.add_post(f"{API_PREFIX}/preview/boards", board_preview.change)
        kanban = PreviewRoutes(KANBAN, self._settings_repo, lambda req: req[IDENTITY])
        r.add_get(f"{API_PREFIX}/preview/kanban", kanban.read)
        r.add_post(f"{API_PREFIX}/preview/kanban", kanban.change)
        fluent = PreviewRoutes(FLUENT, self._settings_repo, lambda req: req[IDENTITY])
        r.add_get(f"{API_PREFIX}/preview/fluent", fluent.read)
        r.add_post(f"{API_PREFIX}/preview/fluent", fluent.change)
        compact = PreviewRoutes(COMPACT_PHONE, self._settings_repo, lambda req: req[IDENTITY])
        r.add_get(f"{API_PREFIX}/preview/compact-phone", compact.read)
        r.add_post(f"{API_PREFIX}/preview/compact-phone", compact.change)
        r.add_get(f"{API_PREFIX}/pages/{{slug}}/board", self.providers.read)
        r.add_get(f"{API_PREFIX}/goals/attention", self.providers.attention)
        SwitchRoutes(self.api, lambda req: req[IDENTITY]).register(r, API_PREFIX)
        self.anonymize = AnonymizeRoutes(self, lambda req: req[IDENTITY])
        self.anonymize.register(r, API_PREFIX)
        self.review_routes = ReviewRoutes(self, IDENTITY)
        self.review_routes.register(r, API_PREFIX)
        secretary_routes = SecretaryRoutes(self, self.secretary_events)
        r.add_post(f"{API_PREFIX}/secretary/events", secretary_routes.record)
        r.add_delete(
            f"{API_PREFIX}/items/{{item_id}}/decisions/{{request_id}}", self.dismiss_request
        )
        r.add_post(
            f"{API_PREFIX}/items/{{item_id}}/decisions/{{request_id}}/defer", self.defer_request
        )
        r.add_post(
            f"{API_PREFIX}/items/{{item_id}}/decisions/{{request_id}}/later", self.later_request
        )
        NightRoutes(self, IDENTITY).register(r, API_PREFIX)
        PushRoutes(self, IDENTITY).register(r, API_PREFIX)
        TidyRoutes(self).register(r, API_PREFIX)
        r.add_get(f"{API_PREFIX}/html-brief", self.html_brief)
        r.add_get(f"{API_PREFIX}/secretary/stats", secretary_routes.stats)
        r.add_post(f"{API_PREFIX}/pages/{{slug}}", page_routes.define)
        r.add_get(f"{API_PREFIX}/pages/{{slug}}/items", page_routes.items)
        r.add_get(f"{API_PREFIX}/pages/{{slug}}/cards", page_routes.cards)
        r.add_post(f"{API_PREFIX}/pages/{{slug}}/items", page_routes.add)
        r.add_patch(f"{API_PREFIX}/pages/{{slug}}/items/{{key}}", page_routes.change)
        r.add_get(f"{API_PREFIX}/pages/{{slug}}/files/{{token}}/{{name}}", page_routes.file)
        r.add_post(f"{API_PREFIX}/items", self.create_item)
        r.add_patch(f"{API_PREFIX}/items/{{item_id}}", self.patch_item)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/pin-order", self.move_pin)
        r.add_get(f"{API_PREFIX}/items/{{item_id}}/messages", self.messages)
        r.add_get(f"{API_PREFIX}/items/{{item_id}}/notes", workspace_routes.thread_notes)
        r.add_get(f"{API_PREFIX}/items/{{item_id}}/situation", self.situation)
        r.add_get(f"{API_PREFIX}/items/{{item_id}}/deliverables", self.family_deliverables)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/reply", self.reply)
        r.add_post(
            f"{API_PREFIX}/items/{{item_id}}/messages/{{message_id}}/actions/{{action_id}}",
            self.press_action,
        )
        r.add_post(f"{API_PREFIX}/uploads", self.upload)
        r.add_get(f"{API_PREFIX}/items/{{item_id}}/commands", self.commands)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/command", self.run_command)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/done", self.done)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/reopen", self.reopen)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/start", self.start_item)
        r.add_get(f"{API_PREFIX}/items/{{item_id}}/live", self.live)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/stop", self.stop_item)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/pause", self.pause_item)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/resume", self.resume_item)
        r.add_post(f"{API_PREFIX}/items/{{item_id}}/queue", self.queue_item)
        r.add_post(f"{API_PREFIX}/slots", self.set_slots)
        RestartRoutes(lambda request: request[IDENTITY]).register(r, API_PREFIX)
        r.add_get(f"{API_PREFIX}/files/{{key}}/{{token}}/{{name}}", self.file)
        if self.auth_routes is not None:
            self.auth_routes.register(r, API_PREFIX)
        return app

    @web.middleware
    async def _middleware(
        self,
        request: web.Request,
        handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
    ) -> web.StreamResponse:
        response = await self._guarded(request, handler)
        if request.method != "GET":
            # A menu begun before this change may lack it; the next board computes its own.
            self._menu_runs.clear()
        for name, value in _SECURITY_HEADERS.items():
            if name == "Content-Security-Policy" and self.drawio_origin:
                value = value.replace(
                    "frame-src 'self';", f"frame-src 'self' {self.drawio_origin};"
                )
            response.headers.setdefault(name, value)
        _compress(request, response)
        return response

    async def _guarded(
        self,
        request: web.Request,
        handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
    ) -> web.StreamResponse:
        # The shell (HTML/JS/CSS) carries no data; every byte of data is
        # behind the API, which authenticates. Behind Access the shell is
        # protected anyway.
        if not request.path.startswith(API_PREFIX):
            return await handler(request)
        if self.auth_routes is not None and request.path.startswith(AUTH_PREFIX):
            return await self.auth_routes.guard(request, handler)
        try:
            who = await self.auth.identify(request.headers, request.cookies)
        except ConsoleAuthError as exc:
            return _error(str(exc), 401)
        if request.method not in ("GET", "HEAD"):
            if request.headers.get(CSRF_HEADER) != "1":
                return _error(f"{CSRF_HEADER}: 1 is required", 403)
            if not self._limiter.allow(who):
                return _error("too many changes, slow down", 429)
            # A change made by a person: a reserved restart waits for them to go quiet.
            # Answering the restart banner itself is not "using" the bot, and neither is the
            # page reporting how long it took to open.
            if not request.path.startswith((f"{API_PREFIX}/restart", f"{API_PREFIX}/timing")):
                note_human_activity("console")
        request[IDENTITY] = who
        return await handler(request)

    async def start(self) -> None:
        self._runner = web.AppRunner(self.app, shutdown_timeout=STOP_GRACE_SECONDS)
        try:
            await self._runner.setup()
            await start_listener(
                self._runner,
                self.host,
                self.port,
                name="Ebi AI Console",
                setting="CCDB_CONSOLE_PORT",
            )
            logger.info("Ebi AI Console started: http://%s:%d", self.host, self.port)
            self._start_records()
            self._start_decision_defaults()
            if self.night_shift is not None:
                self.night_shift.start()
            if self.push is not None:
                self.push.start()
            self.routines.start_timer()
            self.jobs.start()
            self._warm_task = asyncio.create_task(self._warm())
        except BaseException:
            # AppRunner.setup may already hold the routine database lock.
            await self.stop()
            self._runner = None
            raise

    def _start_records(self) -> None:
        if self.workspace.root is not None and self._records_task is None:
            self._records_task = asyncio.ensure_future(self._records_loop())

    async def connect_workspace(self) -> bool:
        """Pick up a Workspace set up after the Console started; whether one is connected."""
        if self.workspace.root is not None:
            return True
        if not await asyncio.to_thread(self.workspace.reconnect):
            return False
        self.workspace_plan.plugin = await asyncio.to_thread(discover_plugin)
        self.workspace_plan.invalidate()
        self._workspace_index_cache = None
        if self._runner is not None:
            self._start_records()
        if self._triage_ask is not None:
            self._start_placement(*self._triage_ask)
        logger.info("Ebi AI Console: Workspace connected")
        return True

    async def _decision_policy(self) -> DefaultPolicy | None:
        """The owner's approved scopes: the scope file and the Console switches (#1759)."""
        settings = self._backend_settings()
        return await resolve_policy(getattr(settings, "repo", None))

    def _start_decision_defaults(self) -> None:
        """Proceed with due cards inside the owner's approved scopes (#1478).

        Always running and cheap: with no scope approved each pass returns at once, and the
        file and the Console switches are re-read every pass, so a change applies at once.
        """
        repo = getattr(self.api, "decision_repo", None)
        if repo is None or self._defaulter is not None:
            return

        async def deliver(item_id: str, text: str) -> bool:
            response = await self._deliver(item_id, text, "automatic default", metered=False)
            return response.status < 300

        self._defaulter = DecisionDefaulter(repo, policy=self._decision_policy, deliver=deliver)
        self._defaulter.start(self._board_items)

    def start_triage(self, ask: Callable[[str], Awaitable[str | None]], *, model: str) -> None:
        """Triage open items in the background with *ask* (one model call per item)."""
        if self.triage is None or self._triager is not None:
            return
        places = self.places
        decisions = getattr(self.api, "decision_repo", None)
        reviewer = (
            DecisionReviewer(decisions, ask=ask, read_messages=self.decision_messages)
            if decisions is not None
            else None
        )
        if os.getenv("CCDB_CONSOLE_GOAL_ADVICE", "1").lower() not in ("0", "false", "off", "no"):
            self.goal_ask = ask
        self._triager = Triager(
            self.triage,
            ask=ask,
            read_messages=self.triage_messages,
            model=model,
            registered_places=places.names if places is not None else None,
            workspace_index=self.workspace_index,
            on_workspace=self._bind_inferred,
            review_requests=reviewer.run_once if reviewer is not None else None,
        )
        self._triager.start(self._board_items, TRIAGE_INTERVAL_SECONDS)
        logger.info("Ebi AI Console: automatic triage on (%s)", model)
        self._triage_ask = (ask, model)
        self._start_placement(ask, model)

    def _start_placement(self, ask: Callable[[str], Awaitable[str | None]], model: str) -> None:
        """Ask where older unplaced threads belong, a few at a time (ADR-0034)."""
        if self.triage is None or self._placement is not None or not placement.enabled():
            return
        if self.workspace.root is None:
            return
        self._placement = placement.PlacementBackfill(
            placement.BackfillRepository(self.triage.db_path),
            ask=ask,
            read_messages=self.triage_messages,
            workspace_index=self.workspace_index,
            workspace_kinds=self._workspace_kinds,
            bind=self._bind_inferred,
            model=model,
        )
        self._placement.start(self._placement_board)

    async def _workspace_kinds(self) -> dict[str, str]:
        if self.workspace.root is None:
            return {}
        snapshot = await asyncio.to_thread(self.workspace.snapshot)
        return {e["path"]: e["kind"] for e in snapshot["entries"]}

    async def _placement_board(self) -> list[dict[str, Any]]:
        """Board items with the working-directory guesses applied, as the Goals view sees them."""
        items = await self._board_items()
        return await asyncio.to_thread(self.workspace.bind_items, items)

    def _build_night_desk(self, repo: ConsoleStateRepository | None) -> NightDesk | None:
        if repo is None:
            return None
        return NightDesk(
            repo,
            board=self._board_items,
            requests=self._open_requests,
            situation=self._situation_dict,
        )

    def _build_night_shift(self, repo: ConsoleStateRepository | None) -> NightShift | None:
        if repo is None or self.night_desk is None:
            return None
        desk = self.night_desk

        async def deliver(item_id: str, text: str) -> bool:
            response = await self._deliver(item_id, text, "night shift", metered=False)
            return response.status < 300

        async def waiting() -> set[int]:
            waits = getattr(self.api, "wait_repo", None)
            return set(await waits.active_thread_ids()) if waits is not None else set()

        async def scopes() -> list[str]:
            policy = await self._decision_policy()
            return list(policy.scopes.values()) if policy is not None else []

        async def limit() -> int:
            return (await desk.night_settings()).shift_limit

        return NightShift(
            repo,
            board=self._board_items,
            requests=self._open_requests,
            deliver=deliver,
            waiting=waiting,
            scopes=scopes,
            limit=limit,
        )

    def _build_tidy(self, repo: ConsoleStateRepository | None) -> ThreadTidy:
        # Here, not at the top: ext.auto_close_api belongs to the API server that owns us.
        from ..ext.auto_close_api import AutoCloser

        return ThreadTidy(
            repo,
            board=self._board_items,
            read_messages=self.triage_messages,
            closer=AutoCloser(self.api, policy=AutoClosePolicy.for_tidy),
        )

    def _build_push(self, repo: ConsoleStateRepository | None) -> PushNotifier | None:
        config = load_vapid()
        if repo is None or config is None:
            return None
        desk = self.night_desk

        async def requests() -> list[dict[str, Any]]:
            decisions = getattr(self.api, "decision_repo", None)
            if decisions is None:
                return []
            return [r.as_dict() for r in await decisions.list_open()]

        async def quiet() -> NightSettings | None:
            return await desk.night_settings() if desk is not None else None

        logger.info("Ebi AI Console: Web Push on")
        return PushNotifier(
            PushSubscriptions(repo),
            config,
            board=self._board_items,
            requests=requests,
            quiet=quiet,
        )

    async def _situation_dict(self, thread_id: int) -> dict[str, Any] | None:
        repo = self.api.situation_repo
        if repo is None:
            return None
        written = await repo.get(thread_id)
        return written.as_dict() if written else None

    async def stop(self) -> None:
        await self.jobs.stop()
        await self.tidy.stop()
        if self.push is not None:
            await self.push.stop()
        if self.night_shift is not None:
            await self.night_shift.stop()
        if self._defaulter is not None:
            await self._defaulter.stop()
            self._defaulter = None
        if self._records_task is not None:
            await cancel_and_wait(self._records_task)
            self._records_task = None
        if self._warm_task is not None:
            await cancel_and_wait(self._warm_task)
            self._warm_task = None
        if self._triager is not None:
            await self._triager.stop()
        if self._placement is not None:
            await self._placement.stop()
        if self.cli_login is not None:
            await self.cli_login.close()
        if self._runner:
            await self._runner.cleanup()
        await self._db_version.close()

    async def workspace_index(self) -> list[tuple[str, str]]:
        """Workspace entries with one line about each, for the triage model (cached)."""
        cached = self._workspace_index_cache
        if cached is not None and time.monotonic() - cached[0] < WORKSPACE_INDEX_SECONDS:
            return cached[1]
        index = await asyncio.to_thread(self.workspace.index)
        self._workspace_index_cache = (time.monotonic(), index)
        return index

    async def _bind_inferred(self, item: dict[str, Any], path: str) -> None:
        try:
            await self.work_repo.bind_workspace(item["id"], path, "inferred", "inferred")
        except WorkItemError as exc:
            logger.info("console: inferred Workspace not stored for %s: %s", _q(item["id"]), exc)

    @property
    def vault(self) -> Vault:
        """Whole-vault reads for the note viewer; follows the configured Workspace root."""
        current = self._vault
        if current is None or current.root != self.workspace.root:
            current = self._vault = Vault(self.workspace.root)
            self._note_index = NoteIndex(current)
        return current

    @property
    def note_index(self) -> NoteIndex:
        """File names and links of the vault the note viewer reads."""
        vault = self.vault
        if self._note_index is None or self._note_index.vault is not vault:
            self._note_index = NoteIndex(vault)
        return self._note_index

    async def _records_loop(self) -> None:
        released = False
        while True:
            try:
                if not released:
                    # Goal reviews filed under a project before they were kept apart.
                    await self.goal_tree_routes.check.release_bindings()
                    released = True
                await self.bind_recorded()
            except Exception:
                logger.exception("console: Workspace record pass failed")
            await self.providers.tick()
            await asyncio.sleep(RECORD_INTERVAL_SECONDS)

    async def session_home(self, thread_key: int, backend: str | None) -> Path | None:
        """The pool profile directory a thread's session lives in; None for the ambient one."""
        return await session_home(self.account_router, thread_key, backend or "claude")

    async def bind_recorded(self) -> int:
        """Bind threads whose sessions wrote Workspace records since the last pass.

        Only sessions used since the last pass are read, and only the transcript bytes
        appended since then. Returns how many threads are bound to what they recorded.
        """
        repo = self.api.session_repo
        if self.workspace.root is None or repo is None:
            return 0
        records = await repo.list_all(limit=500)
        horizon = (datetime.now(UTC) - timedelta(days=RECORD_HORIZON_DAYS)).isoformat()
        fresh = [
            r
            for r in records
            if self._records_seen.get(r.thread_id) != r.last_used_at
            and (r.last_used_at or "") >= horizon[:10]
        ]
        if not fresh:
            return 0
        entries = (await asyncio.to_thread(self.workspace.snapshot))["entries"]
        lineage = await self._lineage()
        bound_count = 0
        for record in fresh:
            hit = await asyncio.to_thread(
                self.workspace_records.latest,
                record.session_id,
                record.backend,
                entries,
                await self.session_home(record.thread_id, record.backend),
            )
            self._records_seen[record.thread_id] = record.last_used_at
            if hit is None:
                continue
            path, file = hit
            item_id = thread_item_id(record.thread_id)
            try:
                if path is None:
                    # Work across many projects: what it was bound to by its writes is wrong.
                    current = await self.work_repo.get(item_id)
                    if current is not None and current.workspace_source == "recorded":
                        await self.work_repo.unbind_workspace(item_id, inherited_by=lineage)
                    continue
                bound = await self.work_repo.bind_workspace(
                    item_id, path, "recorded", f"record:{file}"
                )
            except WorkItemError:
                continue
            bound_count += bound is not None
        return bound_count

    # -- shell -------------------------------------------------------------
    async def index(self, request: web.Request) -> web.StreamResponse:
        return self._file(request, "index.html")

    async def static(self, request: web.Request) -> web.StreamResponse:
        return self._file(request, request.match_info["name"])

    async def service_worker(self, request: web.Request) -> web.StreamResponse:
        response = self._file(request, "sw.js")
        # A browser checks its worker for updates; it must never keep a stale one.
        response.headers["Cache-Control"] = "no-cache"
        return response

    def _file(self, request: web.Request, name: str) -> web.StreamResponse:
        """A shell file. The page names each asset with its content version, so a browser
        keeps assets across visits and a deploy still reaches it at once.

        Without this every visit downloaded every script and stylesheet again (about
        seventy files, over a megabyte), which is most of what opening the Console costs.
        """
        # A fixed directory listing, not a path join: no traversal to reason about.
        allowed = self._static.listing()
        path = allowed.get(name)
        if path is None or path.suffix not in _STATIC_TYPES:
            raise web.HTTPNotFound()
        headers = {"Content-Type": _STATIC_TYPES[path.suffix]}
        if name == HTML_FRAME:
            headers.update(_HTML_FRAME_HEADERS)
        body, version = self._static.read(path)
        if name == "index.html":
            # The page itself always comes fresh (no-store): it carries the versions.
            body = self._static.versioned_page(body, allowed)
            return web.Response(body=body, content_type=None, headers=headers)
        etag = f'"{version}"'
        headers["ETag"] = etag
        immutable = request.query.get("v") == version
        headers["Cache-Control"] = (
            "private, max-age=31536000, immutable" if immutable else "private, no-cache"
        )
        sent = [t.strip() for t in request.headers.get("If-None-Match", "").split(",")]
        if etag in sent:
            kept = {k: v for k, v in headers.items() if k != "Content-Type"}
            return web.Response(status=304, headers=kept)
        return web.Response(body=body, content_type=None, headers=headers)

    # -- reads -------------------------------------------------------------
    async def me(self, request: web.Request) -> web.Response:
        return web.json_response(
            {"identity": request[IDENTITY], "ui": ui_defaults(), "version": running_version()}
        )

    async def html_brief(self, request: web.Request) -> web.Response:
        """The 📄 button's text (see :mod:`.html_brief`)."""
        lang = "en" if request.rel_url.query.get("lang") == "en" else "ja"
        return web.json_response({"template": html_brief_template(lang)})

    async def situation(self, request: web.Request) -> web.Response:
        """The panel beside a family: what its parent wrote, and which waits are active.

        Waits are not per item: the client knows the family, the server has one list.
        """
        thread_id = _thread_of(request.match_info["item_id"])
        repo = self.api.situation_repo
        written = await repo.get(thread_id) if repo is not None and thread_id else None
        waits = []
        if self.api.wait_repo is not None:
            waits = [
                {"thread_id": str(wait.thread_id), "label": wait.label}
                for wait in await self.api.wait_repo.list_active()
            ]
        return web.json_response(
            {"situation": written.as_dict() if written else None, "waits": waits}
        )

    async def family_deliverables(self, request: web.Request) -> web.Response:
        """What the family of an item produced: attached files and declared deliverables."""
        thread_id = _thread_of(request.match_info["item_id"])
        if thread_id is None:
            return web.json_response({"deliverables": [], "threads": [], "unread": []})
        return web.json_response(await self.deliverables.for_thread(thread_id))

    async def _chat_thread(self, thread_id: int) -> Any:
        """A chat thread under a watched channel, or None: the gate every reply passes too."""
        thread, err = await self._thread_for(f"t{int(thread_id)}")
        return None if err is not None else thread

    def _bot_id(self) -> int | None:
        me = getattr(getattr(self.api.bot, "user", None), "id", None)
        return me if isinstance(me, int) else None

    async def _family_records(self, thread_ids: list[int]) -> list[Any]:
        repo = self.api.situation_repo
        return await repo.get_many(thread_ids) if repo is not None else []

    async def _parent_of(self, thread_id: int) -> int | None:
        """The thread that spawned *thread_id*, or None (also when lineage is unavailable)."""
        if self.api.lineage_repo is None:
            return None
        return await self.api.lineage_repo.parent_of(thread_id)

    async def _lineage(self) -> dict[int, int]:
        if self.api.lineage_repo is None:
            return {}
        try:
            return {
                row.thread_id: row.parent_thread_id
                for row in await self.api.lineage_repo.list_all(limit=2000)
            }
        except Exception:
            # Who spawned whom is garnish; the board still answers without it.
            logger.exception("console: could not read lineage")
            return {}

    async def share_board(self, request: web.Request) -> web.Response:
        thread = request.match_info["thread"]
        if request[IDENTITY] == "token" or not thread.isascii() or not thread.isdecimal():
            raise web.HTTPForbidden()
        payload, _ = await self._board_payload(
            all_done=request.query.get("done") == "all", lang="en"
        )
        self.api.board_shares.grant(thread, payload["items"])
        return web.json_response({"shared": True})

    async def board(self, request: web.Request) -> web.Response:
        all_done = request.query.get("done") == "all"
        lang = "ja" if request.query.get("lang") == "ja" else "en"
        payload, sig = await self._shared.run(
            ("board", all_done, lang), lambda: self._board_payload(all_done=all_done, lang=lang)
        )
        if request.query.get("pages") == payload["pages_sig"]:
            payload = {**payload, "pages": without_slots(payload["pages"])}
        since = request.query.get("since")
        if since and since != sig and request.query.get("delta") == "1":
            changes = self._versions.delta(payload, all_done=all_done, since=since, sig=sig)
            payload = changes or payload
        return signed_response(
            payload,
            since=since,
            sig=sig,
            always={"pages": payload["pages"], "pages_sig": payload["pages_sig"]},
        )

    async def _board_payload(self, *, all_done: bool, lang: str) -> tuple[dict[str, Any], str]:
        """Everything the board answers with, and its signature. Shared: do not change it."""
        inputs = await self._item_inputs()
        workspace = None
        if self.workspace.root is not None:
            workspace = await asyncio.to_thread(self.workspace.state)
        made_of = None if inputs is None else (inputs, workspace)

        core, core_sig, digests = await self._memo.get(
            ("board", all_done),
            made_of,
            lambda: self._board_core(all_done=all_done, workspace=workspace),
        )
        live = {"slots": self._slots(), "restart": restart_state()}
        pages = await self._page_list(lang)
        # A pull page's version is a clock that says "read me again"; it is no new content,
        # so it must not make every poll carry the whole board.
        pages_sig = signature(
            {
                "pages": [
                    {k: v for k, v in p.items() if k != "board_version"} if p.get("pull") else p
                    for p in pages
                ]
            }
        )
        sig = signature({"core": core_sig, **live, "pages": pages_sig})
        self._versions.remember(all_done, sig, digests)
        return {**core, **live, "pages": pages, "pages_sig": pages_sig}, sig

    async def _board_core(
        self, *, all_done: bool, workspace: WorkspaceState | None
    ) -> tuple[dict[str, Any], str, Digests]:
        """What the board derives from the database and the Workspace, its signature and digests."""
        items = await (self._board_items() if all_done else self._recent_items())
        kept = self._kept["items" if all_done else "recent"]
        records = None
        if workspace is not None:
            entries, records = workspace
            bound = await asyncio.to_thread(self.workspace.bind_items, items, entries)
            if await self._write_back_drift(bound, records):
                entries, records = await asyncio.to_thread(self.workspace.state)
                bound = await asyncio.to_thread(self.workspace.bind_items, items, entries)
            items = bound
        if self.triage is not None:
            try:
                items = apply_triage(items, await self.triage.all(), reuse=kept.triaged)
            except Exception:
                # Guesses are garnish; the board still answers without them.
                logger.exception("console: could not read triage")
        # The guide and the rest look at every item read; only the list sent is trimmed.
        core = {
            "items": items if all_done else trim_done(items, now=datetime.now(UTC)),
            "done_scope": "all" if all_done else "recent",
            "guide": build_guide(items, records=records),
            "secretary": build_secretary(items, await self._open_requests()),
            "places": await self._place_list(items),
            "views": await self._view_list(),
            "reviews": await self.review_routes.open_decks(),
        }
        digests = kept.digests.of(core["items"])
        return core, signature({**core, "items": digest_signature(digests)}), digests

    async def _open_requests(self) -> list[dict[str, Any]]:
        """The decision requests agents sent and nobody has answered (ADR-0024)."""
        repo = getattr(self.api, "decision_repo", None)
        if repo is None:
            return []
        try:
            requests = [r.as_dict() for r in await repo.list_open()]
        except Exception:
            # The board still answers; the secretary home then lists the items as unexplained.
            logger.exception("console: could not read decision requests")
            return []
        for request in requests:
            # A card that asks the person to look at something shows the files it delivered.
            try:
                request["files"] = await self._request_files(request)
            except Exception:
                logger.exception("console: files of request %s unreadable", request.get("id"))
                request["files"] = []
        return requests

    async def _request_files(self, request: dict[str, Any]) -> list[dict[str, str]]:
        """Files the asking thread delivered: console files, or a chat thread's attachments.

        A chat thread is read through the Discord API once per request and cached, so the
        board's poll does not call Discord every few seconds.
        """
        thread_key = int(request["thread_id"])
        files = await files_for(self.conversations, thread_key)
        if files or (self.conversations and await self.conversations.get(thread_key)):
            return files
        cached = self._request_files_cache.get(int(request["id"]))
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]
        thread, err = await self._thread_for(f"t{thread_key}")
        files = []
        if err is None and thread is not None:
            history = [m async for m in thread.history(limit=DISCORD_SCAN)]
            me = getattr(getattr(self.api.bot, "user", None), "id", None)
            files = attachment_files(history, bot_id=me if isinstance(me, int) else None)
        self._request_files_cache[int(request["id"])] = (
            time.monotonic() + DISCORD_CACHE_SECONDS,
            files,
        )
        return files

    async def _decision_target(
        self, request: web.Request
    ) -> tuple[DecisionRequestRepository, int, int] | web.Response:
        """Resolve a card action against the visible board before changing the card."""
        item_id = request.match_info["item_id"]
        thread = _thread_of(item_id)
        try:
            rid = int(request.match_info["request_id"])
        except ValueError:
            return _error("Invalid request_id", 400)
        if not 0 < rid <= 2**63 - 1:
            return _error("Invalid request_id", 400)
        if thread is None or not any(i["id"] == item_id for i in await self._board_items()):
            return _error("Item not found", 404)
        repo = getattr(self.api, "decision_repo", None)
        if repo is None:
            return _error("Decision requests unavailable", 503)
        return repo, thread, rid

    async def defer_request(self, request: web.Request) -> web.Response:
        """Persist a per-card Hold/Restore action without sending a reply."""
        body, err = await self._json(request)
        if err:
            return err
        if type(body.get("deferred")) is not bool:
            return _error("deferred must be a boolean", 400)
        target = await self._decision_target(request)
        if isinstance(target, web.Response):
            return target
        repo, thread, rid = target
        changed = await repo.defer(thread, rid, deferred=body["deferred"])
        return web.json_response({"changed": changed})

    async def later_request(self, request: web.Request) -> web.Response:
        """Move this card to the end of its list; nothing is answered or hidden."""
        target = await self._decision_target(request)
        if isinstance(target, web.Response):
            return target
        repo, thread, rid = target
        return web.json_response({"changed": await repo.postpone(thread, rid)})

    async def dismiss_request(self, request: web.Request) -> web.Response:
        """Dismiss this exact card without replying or changing the thread's state."""
        target = await self._decision_target(request)
        if isinstance(target, web.Response):
            return target
        repo, thread, rid = target
        closed = await repo.close(thread, reason="dismissed", request_id=rid)
        return web.json_response({"closed": closed})

    async def _close_finished_cards(self, item_id: str) -> None:
        """Done closes the item's open cards, as the 🏁/✅ markers do (#1478), and review decks.

        Without this, a card outlived the thread the person finished and came back the moment
        anything touched that thread again; an open deck stayed in the menu for good.
        """
        thread_id = _thread_of(item_id)
        if thread_id is None:
            return
        repo = getattr(self.api, "decision_repo", None)
        if repo is not None:
            try:
                await repo.close(thread_id, reason="finished")
            except Exception:
                # The item is done; a card left open is hidden while it stays done.
                logger.exception("console: could not close the cards of %s", item_id)
        reviews = getattr(self.api, "review_repo", None)
        if isinstance(reviews, ReviewDeckRepository):
            try:
                await reviews.withdraw_all(thread_id)
            except Exception:
                logger.exception("console: could not close the review decks of %s", item_id)

    def _reply_target(
        self, item_id: str, request_id: Any
    ) -> tuple[DecisionRequestRepository, int] | None:
        """Plain replies have no card. JSON booleans must never select a numeric ID."""
        repo = getattr(self.api, "decision_repo", None)
        thread_id = _thread_of(item_id)
        if repo is None or thread_id is None:
            return None
        if not isinstance(request_id, int) or isinstance(request_id, bool):
            return None
        return repo, thread_id

    async def _close_requests(self, item_id: str, request_id: Any) -> None:
        """A person answered a card: that one request is settled.

        A reply typed in the thread closes nothing (#1438): a thread may hold several cards,
        and a word about something else must not take them all away. The agent closes a card
        its chat settled (``DELETE /api/threads/{id}/decisions/{key}``).
        """
        target = self._reply_target(item_id, request_id)
        if target is None:
            return
        repo, thread_id = target
        try:
            if await repo.close(thread_id, reason="answered", request_id=request_id):
                self.providers.goal_event(thread_id, "answer")
        except Exception:
            # The reply has gone through; the card disappears anyway once the thread runs.
            logger.exception("console: could not close the requests of %s", item_id)

    async def _view_list(self) -> list[dict[str, Any]]:
        """The saved views, sent with every board so all devices show the same list."""
        if self.views is None:
            return []
        try:
            return [v.as_dict() for v in await self.views.list()]
        except Exception:
            logger.exception("console: could not read saved views")
            return []

    async def _page_list(self, language: str = "en") -> list[dict[str, Any]]:
        """Pages added over ``/api/pages``, sent with every board so the menu stays current."""
        repo = getattr(self.api, "page_repo", None)
        try:
            pages = await self._page_routes.listed(repo) if isinstance(repo, PageRepository) else []
            for page in pages:
                if page["kind"] == "board" and (slots := self.board_slots.get(page["slug"])):
                    page.update(slots.public())
            return await self._menu(pages, language)
        except Exception:
            logger.exception("console: could not read pages")
            return []

    async def _menu(self, pages: list[dict[str, Any]], language: str) -> list[dict[str, Any]]:
        """*pages* plus the ones that compute themselves, which must not hold up the board.

        Placing every item under a goal reads the whole notes folder, so a poll gets the
        placements of the last run at once and starts the next run for the poll after it.
        Only when somebody just changed something, or nothing is known yet, does the board
        wait, and then no longer than :data:`MENU_PATIENCE_SECONDS`.
        """
        run = self._menu_runs.get(language)
        changed = run is None  # every request that writes drops the runs begun before it
        if run is None or run.done():
            run = asyncio.create_task(self.providers.menu(pages, language))
            self._menu_runs[language] = run
            run.add_done_callback(partial(self._keep_menu, language))
        if changed or language not in self._menus:
            await asyncio.wait({run}, timeout=MENU_PATIENCE_SECONDS)
        if run.done():
            menu = run.result()
        else:
            menu = self._menus.get(language)
            if menu is None:
                menu = await self.providers.menu(pages, language, slots=False)
        # An installed slug owns its namespace, also over a pushed page of that name.
        own = [p for p in pages if p["slug"] not in self.providers.providers]
        return own + [p for p in menu if p.get("pull")]

    def _keep_menu(self, language: str, run: asyncio.Task[list[dict[str, Any]]]) -> None:
        """Remember what *run* found, unless a change since then made it out of date."""
        if run.cancelled():
            return
        if (error := run.exception()) is not None:
            logger.error("console: could not compute the pages", exc_info=error)
        elif self._menu_runs.get(language) is run:
            self._menus[language] = run.result()

    async def _warm(self) -> None:
        """Compute the first board after a start before anybody asks for it."""
        try:
            await self._board_payload(all_done=False, lang="ja")
        except Exception:
            logger.exception("console: could not prepare the board")

    async def _write_back_drift(
        self, items: list[dict[str, Any]], records: dict[str, dict[str, Any]]
    ) -> bool:
        """Write back the records of done threads that ended without them, once per activity.

        It is the same writeback the ✅ button does, for threads marked done elsewhere
        (chat, the agent) or whose first writeback failed. Telling a person to ask the
        agent for it would be busywork; only what fails here stays in the guide.
        """
        by_id = {i["id"]: i for i in items}
        changed = False
        for entry in build_guide(items, records=records)["drift"] or []:
            item = by_id[entry["id"]]
            stamp = item.get("last_activity_at") or ""
            if self._written_back.get(item["id"]) == stamp:
                continue
            self._written_back[item["id"]] = stamp
            title = item.get("title") or item.get("thread_name")
            result = await self._finish_records(
                item["id"],
                entry["workspace_path"],
                [item.get("note"), title],
                title or item.get("note") or item["id"],
                done=True,
            )
            changed = changed or bool(result.get("changed"))
        return changed

    # -- places ------------------------------------------------------------
    async def _place_list(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Every place: the managed list plus labels in use, with how many open items carry each."""
        registered = await self.places.names() if self.places is not None else []
        counts: dict[str, int] = {}
        for item in items:
            if item.get("place") and item.get("bucket") != "done":
                counts[item["place"]] = counts.get(item["place"], 0) + 1
        names = sorted(set(registered) | set(counts))
        return [
            {"name": n, "count": counts.get(n, 0), "registered": n in registered} for n in names
        ]

    async def places_read(self, request: web.Request) -> web.Response:
        return web.json_response({"places": await self._place_list(await self._items())})

    async def _items(self) -> list[dict[str, Any]]:
        items = await self._board_items()
        if self.triage is not None:
            items = apply_triage(items, await self.triage.all())
        return items

    async def _place_change(
        self, request: web.Request, change: Callable[[dict[str, Any]], Awaitable[Any]]
    ) -> web.Response:
        if self.places is None:
            return _error("places are not available", 404)
        body, err = await self._json(request)
        if err:
            return err
        try:
            await change(body)
        except PlaceError as exc:
            return _error(str(exc), 400)
        return await self.places_read(request)

    async def place_add(self, request: web.Request) -> web.Response:
        async def add(body: dict[str, Any]) -> None:
            assert self.places is not None
            await self.places.add(body.get("name"))

        return await self._place_change(request, add)

    async def place_rename(self, request: web.Request) -> web.Response:
        async def rename(body: dict[str, Any]) -> None:
            assert self.places is not None
            await self.places.rename(clean_place(body.get("from")), body.get("name"))

        return await self._place_change(request, rename)

    async def place_delete(self, request: web.Request) -> web.Response:
        async def delete(body: dict[str, Any]) -> None:
            assert self.places is not None
            await self.places.delete(clean_place(body.get("name")))

        return await self._place_change(request, delete)

    async def _board_items(self) -> list[dict[str, Any]]:
        """Every board item; callers that overlap share one read and get their own rows."""
        return await self._shared_items("items", self._compute_board_items)

    async def _recent_items(self) -> list[dict[str, Any]]:
        """The board items without the finished ones the polled board leaves out anyway."""
        if self.conversations is None or self.conversations.db_path != self.work_repo.db_path:
            return await self._board_items()
        return await self._shared_items("recent", self._compute_recent_items)

    async def _shared_items(
        self, key: str, compute: Callable[[], Awaitable[list[dict[str, Any]]]]
    ) -> list[dict[str, Any]]:
        async def current() -> list[dict[str, Any]]:
            return await self._memo.get(key, await self._item_inputs(), compute)

        return [dict(item) for item in await self._shared.run(key, current)]

    async def _item_inputs(self) -> tuple[Any, ...] | None:
        """What the items are made of; None when the database cannot say whether it changed."""
        version = await self._db_version.read()
        if version is None:
            return None
        return (
            version,
            frozenset(self.api._running_thread_ids()),
            frozenset(self._queued_thread_ids()),
            await self._thread_snapshots(),
        )

    async def _compute_board_items(self) -> list[dict[str, Any]]:
        threads = await self._thread_snapshots() + await self._conversation_snapshots()
        return await self._build_items(
            threads, await self.work_repo.list_all(), await self._lineage(), "items"
        )

    async def _compute_recent_items(self) -> list[dict[str, Any]]:
        listed = await self._thread_snapshots()
        lineage = await self._lineage()
        standing = await self._standing_keys()
        keep = {t.thread_id for t in listed} | set(self.api._running_thread_ids()) | set(standing)
        rows = await read_recent(
            self.work_repo.db_path,
            cutoff=datetime.now(UTC) - timedelta(days=DONE_KEEP_DAYS),
            keep=keep,
            lineage=lineage,
            caches=self._recent_rows,
        )
        threads = listed + self._conversation_threads(rows.conversations, standing)
        return await self._build_items(threads, rows.overlays, lineage, "recent")

    async def _build_items(
        self,
        threads: list[ThreadSnapshot],
        overlays: list[WorkItem],
        lineage: dict[int, int],
        scope: str,
    ) -> list[dict[str, Any]]:
        sessions = await self._sessions()
        running = self.api._running_thread_ids()
        items = build_board(
            threads=threads,
            overlays=overlays,
            lineage=lineage,
            running=running,
            sessions=sessions,
            waiting=await self._resumes(),
            reports=await reporting_links(getattr(self.api, "lineage_repo", None)),
            built=self._kept[scope].built,
        )
        queued = self._queued_thread_ids()
        starters = await self._started_by(items)
        for item in items:
            item["queued"] = item["thread_id"] in queued
            item["started_by"] = starters.get(int(item["thread_id"])) if item["thread_id"] else None
        repo = getattr(self.api, "decision_repo", None)
        if repo is not None:
            try:
                items = apply_deferrals(items, [r.as_dict() for r in await repo.list_open()])
            except Exception:
                logger.exception("console: could not read deferred requests")
        return items

    async def _started_by(self, items: list[dict[str, Any]]) -> dict[int, str]:
        """Who started each thread on the board; threads not known yet are absent."""
        wanted = {int(i["thread_id"]) for i in items if i.get("thread_id")}
        missing = wanted - self._starters.keys()
        if missing and self.conversations is not None:
            try:
                openings = await self.conversations.openings(missing, OPENING_MESSAGES)
            except Exception:
                logger.exception("console: could not read how threads started")
                openings = {}
            for key, opening in openings.items():
                found = started_by(opening)
                if found is not None:
                    self._starters[key] = found
        return {k: self._starters[k] for k in wanted if k in self._starters}

    async def _resumes(self) -> dict[int, Resume]:
        """Threads that continue without anyone; a source that cannot be read counts as none."""
        return await own_resumes(
            wait_repo=getattr(self.api, "wait_repo", None),
            task_repo=getattr(self.api, "task_repo", None),
        )

    async def triage_messages(self, item: dict[str, Any]) -> list[tuple[str, str]]:
        """What the triage model reads for *item*: its human and agent messages."""
        if not item.get("thread_id"):
            return [("note", item.get("note") or "")]
        messages = []
        for message in await self.decision_messages(item):
            if message["kind"] == "activity":
                continue
            role = "person" if message["kind"] == "human" else "agent"
            content = str(message.get("content") or "")
            embed_text = _triage_embed_text(message.get("embeds"))
            if embed_text:
                content = f"{content}\n{embed_text}" if content else embed_text
            messages.append((role, content))
        return messages

    async def decision_messages(self, item: dict[str, Any]) -> list[dict[str, Any]]:
        """Timestamped conversation for card cleanup; machine activity is not a human answer."""
        limit = MAX_TRIAGE_MESSAGES
        key = await self._conversation_key(item["id"])
        if key is not None and self.conversations is not None:
            return [with_kind(m.as_dict()) for m in await self.conversations.history(key, limit)]
        thread, err = await self._thread_for(item["id"])
        if err:
            return []
        history = [m async for m in thread.history(limit=limit)]
        return [serialize_message(m) for m in reversed(history)]

    async def usage_read(self, request: web.Request) -> web.Response:
        if self.usage is None:
            return web.json_response({"now": int(time.time()), "backends": []})
        return web.json_response(await self.usage.read())

    async def messages(self, request: web.Request) -> web.Response:
        try:
            limit = max(
                1, min(MAX_HISTORY, int(request.rel_url.query.get("limit", DEFAULT_HISTORY)))
            )
        except ValueError:
            return _error("limit must be an integer", 400)
        key = await self._conversation_key(request.match_info["item_id"])
        if key is not None and self.conversations is not None:
            history = await self.conversations.history(key, limit)
            payload = {"messages": [with_kind(m.as_dict()) for m in history]}
            return signed_response(payload, since=request.rel_url.query.get("since"))
        thread, err = await self._thread_for(request.match_info["item_id"])
        if err:
            return err
        try:
            messages = await self._history_window(thread, limit)
        except Exception as exc:
            logger.warning("console: history of %s failed: %s", thread.id, exc)
            return _error("could not read the thread", 502)
        return signed_response({"messages": messages}, since=request.rel_url.query.get("since"))

    async def _history_window(self, thread: Any, limit: int) -> list[dict[str, object]]:
        """The latest *limit* conversation messages, oldest first, with the activity between them.

        The newest page is always read fresh. When it holds fewer than *limit*
        conversation messages, older history is read (and briefly cached) up
        to :data:`MAX_HISTORY_SCAN` raw messages in all.
        """
        page = MAX_HISTORY
        newest = [m async for m in thread.history(limit=page)]
        raw = newest
        if len(newest) == page and self._count_conversation(newest, thread.id) < limit:
            raw = newest + await self._older_history(thread, newest, page)
        newest_first: list[dict[str, object]] = []
        conversation = 0
        for m in raw:
            item = serialize_message(m, actions=message_actions.for_message(thread.id, m.id))
            newest_first.append(item)
            if item["kind"] != KIND_ACTIVITY:
                conversation += 1
                if conversation >= limit:
                    break
        newest_first.reverse()
        return newest_first

    @staticmethod
    def _count_conversation(messages: list[Any], thread_id: int) -> int:
        return sum(
            serialize_message(m, actions=message_actions.for_message(thread_id, m.id))["kind"]
            != KIND_ACTIVITY
            for m in messages
        )

    async def _older_history(self, thread: Any, newest: list[Any], page: int) -> list[Any]:
        """Raw messages older than the *newest* page, newest first; cached per thread.

        The cache holds the whole span last read (that page included), so when
        new messages push the page forward, the ones that slid out of it are
        still covered.
        """
        before_id = newest[-1].id
        now = time.monotonic()
        cached = self._older_cache.get(thread.id)
        if cached is not None and cached[0] > now:
            kept = [m for m in cached[1] if m.id < before_id]
            if kept:
                return kept
        older = [
            m
            async for m in thread.history(
                limit=MAX_HISTORY_SCAN - page, before=discord.Object(id=before_id)
            )
        ]
        self._older_cache[thread.id] = (now + HISTORY_OLDER_TTL_SECONDS, newest + older)
        return older

    async def live(self, request: web.Request) -> web.Response:
        """What a console conversation's running turn is doing right now."""
        key = await self._conversation_key(request.match_info["item_id"])
        if key is None or self.sessions is None:
            return _error("this item has no console conversation", 404)
        state = self.sessions.frontend.live.get(key)
        running = key in self.api._running_thread_ids()
        body = state.as_dict() if state is not None else None
        return web.json_response({"running": running, "live": body})

    async def file(self, request: web.Request) -> web.StreamResponse:
        """A file an agent delivered in a console conversation."""
        files_dir = self.sessions.frontend.files_dir if self.sessions is not None else None
        path = resolve_file(
            files_dir,
            request.match_info["key"],
            request.match_info["token"],
            request.match_info["name"],
        )
        if path is None:
            return _error("unknown file", 404)
        return web.FileResponse(
            path,
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(path.name)}",
                "Content-Type": "application/octet-stream",
            },
        )

    # -- writes ------------------------------------------------------------
    async def stop_item(self, request: web.Request) -> web.Response:
        """Stop the item's running turn, like the chat Stop button."""
        err, transcript_persisted = await self._halt(
            request.match_info["item_id"], request[IDENTITY]
        )
        if err is not None:
            return err
        logger.info(
            "console: %s stopped %s", _q(request[IDENTITY]), _q(request.match_info["item_id"])
        )
        result = {"status": "stopping"}
        if not transcript_persisted:
            result["warning"] = "stop_transcript_not_saved"
        return web.json_response(result, status=202)

    async def halt_item(self, item_id: str, who: str) -> web.Response | None:
        """Stop the item's running turn for a caller outside the Console (see ``_halt``)."""
        err, _transcript_persisted = await self._halt(item_id, who)
        return err

    async def _halt(self, item_id: str, who: str) -> tuple[web.Response | None, bool]:
        """Interrupt the item's running turn and return any transcript persistence warning.

        A console conversation stops through its live view (which notes it in
        the transcript); a chat thread through the slot its run holds.
        """
        key = await self._conversation_key(item_id)
        if key is not None and self.sessions is not None:
            result = await self.sessions.stop(key, who)
            if not result.stopped:
                return _error("nothing is running", 409), False
            return None, result.transcript_persisted
        from ..session_slots import SlotActionError, get_session_slots

        thread_key, err = await self._slot_key(item_id)
        if err is not None:
            return err, False
        slots = get_session_slots()
        if slots is None:
            return _error("nothing is running", 409), False
        try:
            await slots.stop(thread_key)
        except SlotActionError as exc:
            return _error(str(exc), 409), False
        return None, True

    async def pause_item(self, request: web.Request) -> web.Response:
        """Stop the running turn and mark the item paused, to resume later."""
        item_id = request.match_info["item_id"]
        err, transcript_persisted = await self._halt(item_id, request[IDENTITY])
        if err is not None:
            return err
        try:
            await self.work_repo.update(item_id, {"paused": True})
        except WorkItemError as exc:
            return _error(str(exc), 400)
        logger.info("console: %s paused %s", _q(request[IDENTITY]), _q(item_id))
        result = {"status": "paused"}
        if not transcript_persisted:
            result["warning"] = "stop_transcript_not_saved"
        return web.json_response(result, status=202)

    async def resume_item(self, request: web.Request) -> web.Response:
        """Clear the pause mark and ask the agent to carry on where it stopped."""
        item_id = request.match_info["item_id"]
        # A canned prompt the button sends: the person pressed it, but typed nothing.
        delivered = await self._deliver(item_id, RESUME_PROMPT, request[IDENTITY], metered=False)
        if delivered.status >= 400:
            return delivered
        try:
            await self.work_repo.update(item_id, {"paused": False})
        except WorkItemError as exc:
            return _error(str(exc), 400)
        logger.info("console: %s resumed %s", _q(request[IDENTITY]), _q(item_id))
        return delivered

    async def queue_item(self, request: web.Request) -> web.Response:
        """Move a thread waiting for a slot: ``first`` (ahead) or ``later`` (behind)."""
        from ..session_slots import SlotActionError, get_session_slots

        body, err = await self._json(request)
        if err:
            return err
        action = body.get("action")
        if action not in ("first", "later"):
            return _error("action must be first or later", 400)
        thread_key, err = await self._slot_key(request.match_info["item_id"])
        if err is not None:
            return err
        slots = get_session_slots()
        if slots is None:
            return _error("this item is not waiting for a slot", 409)
        try:
            if action == "first":
                slots.prioritize(thread_key)
            else:
                slots.defer(thread_key)
        except SlotActionError as exc:
            return _error(str(exc), 409)
        return web.json_response({"status": "ok", "position": slots.position(thread_key)})

    async def set_slots(self, request: web.Request) -> web.Response:
        """Change the concurrent-session limit now; it is kept across restarts."""
        from ..session_slots import get_session_slots

        body, err = await self._json(request)
        if err:
            return err
        slots = get_session_slots()
        if slots is None:
            return _error("no session limit is configured", 503)
        value = body.get("max")
        if isinstance(value, bool) or not isinstance(value, int):
            return _error("max must be an integer", 400)
        try:
            slots.set_max_slots(value)
        except ValueError as exc:
            return _error(str(exc), 400)
        settings = self._backend_settings()
        repo = getattr(settings, "repo", None)
        if repo is not None:
            try:
                await repo.set(SLOTS_SETTING, str(slots.max_slots))
            except Exception:
                logger.warning("console: could not keep the slot limit", exc_info=True)
        logger.info(
            "console: %s set the session limit to %d", _q(request[IDENTITY]), slots.max_slots
        )
        return web.json_response({"slots": self._slots()})

    async def press_action(self, request: web.Request) -> web.Response:
        """Press a button on a thread message, as clicking it in Discord would."""
        thread, err = await self._thread_for(request.match_info["item_id"])
        if err:
            return err
        message_id = request.match_info["message_id"]
        if not message_id.isdigit():
            return _error("message_id must be a number", 400)
        who = request[IDENTITY]
        try:
            pressed = await message_actions.invoke(
                thread.id, int(message_id), request.match_info["action_id"], who
            )
        except Exception:
            logger.exception("console: action on message %s failed", message_id)
            return _error("the action failed", 500)
        if not pressed:
            return _error("this button is no longer waiting for an answer", 404)
        return web.json_response({"status": "pressed"})

    async def create_item(self, request: web.Request) -> web.Response:
        body, err = await self._json(request)
        if err:
            return err
        try:
            await self._workspace_changes(body)
        except WorkspaceError as exc:
            return _error(str(exc), 400)
        if not self._titles_enabled():
            body.pop("auto_title", None)
        start = body.pop("start", False)
        if not isinstance(start, bool):
            return _error("start must be a boolean", 400)
        try:
            ai = parse_turn_ai(body.pop("ai", None))
            anonymize = choice_from(body)
        except (TurnAIError, anonymize_policy.AnonymizeError) as exc:
            return _error(str(exc), 400)
        # Files attached while writing it down travel in the note, as a reply's would.
        files, err = self._reply_files(_listed(body.pop("files", None)))
        if err:
            return err
        note = body.get("note")
        if isinstance(note, str) and len(note.strip()) > MAX_REPLY_CHARS:
            body["note"], err = await self._attach_long_text(note.strip())
            if err:
                return err
        if files:
            body["note"] = with_attachments(str(body.get("note") or "").strip(), files)
        try:
            item = await self.work_repo.create_capture(body)
        except WorkItemError as exc:
            return _error(str(exc), 400)
        policy = anonymize_policy.current()
        if policy is not None and anonymize is not None:
            await policy.choose(item.id, anonymize, request[IDENTITY])
        if not start:
            return web.json_response({"item": item.as_dict()}, status=201)
        # Hand it to an agent in the same request. A failed start keeps the
        # capture: the words are never lost, and the "Hand to AI" button can
        # retry once the cause is fixed.
        started = await self._start_guarded(
            item.id,
            {"backend": ai.backend} if ai else {},
            request[IDENTITY],
            prepare=self._pin_ai(ai) if ai else None,
        )
        if started.status == 201:
            return started
        failure = json.loads(started.text or "{}")
        reason = failure.get("error", "could not start the conversation")
        answer = {"item": item.as_dict(), "start_error": reason}
        if "anonymize" in failure:
            answer["anonymize"] = failure["anonymize"]
        return web.json_response(answer, status=201)

    async def patch_item(self, request: web.Request) -> web.Response:
        body, err = await self._json(request)
        if err:
            return err
        before = await self.work_repo.get(request.match_info["item_id"]) if "tags" in body else None
        try:
            await self._workspace_changes(body)
            implicit = {
                thread_item_id(child): thread_item_id(parent)
                for child, parent in (await self._lineage()).items()
            }
            item = await self.work_repo.update(
                request.match_info["item_id"], body, implicit_parents=implicit
            )
        except (WorkItemError, WorkspaceError) as exc:
            return _error(str(exc), 400)
        if self.places is not None and item.place:
            # A place typed on an item joins the managed list.
            await self.places.add(item.place)
        if self.triage is not None and {"priority", "due_at", "place"} & set(body):
            # What a human chose is no longer the model's to guess.
            await self.triage.pin(
                item.id, priority="priority" in body, due="due_at" in body, place="place" in body
            )
        if self.triage is not None and "tags" in body and VIDEO_TAG not in item.tags:
            # Removing the video tag, whoever set it, keeps the model from putting it back.
            row = await self.triage.get(item.id)
            if (before is not None and VIDEO_TAG in before.tags) or (row and row.video_idea):
                await self.triage.pin(item.id, video=True)
        return web.json_response({"item": item.as_dict()})

    async def move_pin(self, request: web.Request) -> web.Response:
        body, err = await self._json(request)
        if err:
            return err
        target_id = body.get("target_id")
        placement = body.get("placement")
        if not isinstance(target_id, str) or not isinstance(placement, str):
            return _error("target_id and placement are required strings", 400)
        try:
            await self.work_repo.move_pin(request.match_info["item_id"], target_id, placement)
        except WorkItemError as exc:
            return _error(str(exc), 400)
        return web.json_response({"ok": True})

    async def workspace_handoff(self, request: web.Request) -> web.Response:
        """Preview the exact batch the person is considering closing."""
        body, err = await self._json(request)
        if err is not None:
            return err
        ids = body.get("ids")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            return _error("Expected item ids", 400)
        wanted = set(ids)
        items = [item for item in await self._recent_items() if item["id"] in wanted]

        def read() -> dict[str, Any]:
            return handoff.summarize(self.workspace.snapshot()["entries"], items)

        return web.json_response(await asyncio.to_thread(read))

    async def done(self, request: web.Request) -> web.Response:
        try:
            item, workspace = await self.complete_item(request.match_info["item_id"])
        except WorkItemError as exc:
            return _error(str(exc), 400)
        return web.json_response({"item": item.as_dict(), "workspace": workspace})

    async def complete_item(
        self, item_id: str, *, mirror_workspace: bool = True
    ) -> tuple[WorkItem, dict[str, Any] | None]:
        """Mark *item_id* done the way the human's Done button does.

        Shared by the Console's own action and the control-plane
        ``/api/threads/{id}/complete`` an agent calls on the user's explicit
        request. Raises :class:`WorkItemError` for an item that cannot move.
        An automatic close passes ``mirror_workspace=False``: it ends the
        thread, not the Workspace task the thread served.
        """
        item = await self.work_repo.update(item_id, {"state": STATE_DONE, "snoozed_until": None})
        await self._close_finished_cards(item_id)
        key = await self._conversation_key(item_id)
        if key is not None and self.conversations is not None:
            await apply_outcome(self.conversations, key, OUTCOME_DONE)
        elif item.thread_id is not None:
            thread, _ = await self._thread_for(item_id)
            if thread is not None:
                # Same marker the agent would set, so the chat sidebar agrees.
                request_thread_outcome(thread, OUTCOME_DONE)
        workspace = None
        if mirror_workspace:
            followup = await self._start_followup(item)
            # A follow-up updates the records with judgement; the string-matching mirror
            # would race it on the same files. It still runs when no follow-up started.
            if followup is not None and followup.get("status") == "started":
                workspace = {"followup": followup}
            else:
                workspace = await self._workspace_finish(item, done=True)
                if followup is not None and workspace is not None:
                    workspace = {**workspace, "followup": followup}
        self.providers.goal_event(item.thread_id, "done")
        return item, workspace

    async def _start_followup(self, item: WorkItem) -> dict[str, Any] | None:
        """Start the post-completion note update (ADR-0044); never fails the Done."""
        thread_id = _thread_of(item.id)
        if thread_id is None or self.workspace.root is None:
            return None
        followup = self.completion_followup
        if followup is None:
            return None
        try:
            return await followup.start(thread_id, lambda: self._followup_context(item, thread_id))
        except Exception:
            logger.exception("console: completion follow-up for %s did not start", _q(item.id))
            return None

    @property
    def completion_followup(self) -> CompletionFollowup | None:
        settings = self._backend_settings()
        if settings is None or self.sessions is None or self.api.session_repo is None:
            return None
        if self._followup is None:

            async def close(key: int) -> None:
                # mirror_workspace=False: closing a follow-up is not a person finishing work.
                await self.complete_item(thread_item_id(key), mirror_workspace=False)

            self._followup = CompletionFollowup(
                settings=settings,
                session_repo=self.api.session_repo,
                host=self.sessions,
                lineage_repo=self.api.lineage_repo,
                complete=close,
                session_home=self.session_home,
            )
        return self._followup

    async def _followup_context(self, item: WorkItem, thread_id: int) -> FollowupContext:
        """What a follow-up that cannot fork is told; cheap parts only (no git diffs)."""
        board = next((i for i in await self._board_items() if i["id"] == item.id), {})
        title = item.title or board.get("title") or board.get("thread_name") or item.note or ""
        record = await self.api.session_repo.get(thread_id) if self.api.session_repo else None
        notes: list[str] = []
        if record is not None:
            home = await self.session_home(thread_id, record.backend)
            notes = await asyncio.to_thread(
                session_note_writes, record.session_id, record.backend, home
            )
        tail: list[tuple[str, str]] = []
        if self.conversations is not None and await self.conversations.get(thread_id):
            history = await self.conversations.history(thread_id, FOLLOWUP_TAIL)
            tail = [(m.author, m.content) for m in history if m.content]
        return FollowupContext(
            thread_id=thread_id,
            title=str(title),
            workspace_path=await self._workspace_path(item.id),
            brief=await self._workspace_brief(item.id),
            summary=record.summary if record is not None else None,
            notes=tuple(notes),
            tail=tuple(tail),
        )

    async def reopen(self, request: web.Request) -> web.Response:
        item_id = request.match_info["item_id"]
        try:
            item = await self.work_repo.update(item_id, {"state": STATE_OPEN})
        except WorkItemError as exc:
            return _error(str(exc), 400)
        key = await self._conversation_key(item_id)
        if key is not None and self.conversations is not None:
            conversation = await self.conversations.get(key)
            if conversation is not None and thread_outcome(conversation.name) == OUTCOME_DONE:
                await apply_outcome(self.conversations, key, None)
        elif item.thread_id is not None:
            thread, _ = await self._thread_for(item_id)
            # The ✅ that done() put on the title would keep the item in Done.
            if thread is not None and thread_outcome(thread.name or "") == OUTCOME_DONE:
                schedule_thread_outcome(thread, None)
        workspace = await self._workspace_finish(item, done=False)
        return web.json_response({"item": item.as_dict(), "workspace": workspace})

    async def reply(self, request: web.Request) -> web.Response:
        """Hand the human's answer to the thread's session, as if typed there.

        The text is posted into the thread first (the conversation stays
        whole for anyone reading it in chat), the outcome marker is cleared
        the way a human reply clears it. A turn already running takes the
        reply as input when its agent can (Claude Code); otherwise the reply
        queues behind it. A reply never interrupts work in flight.
        """
        body, err = await self._json(request)
        if err:
            return err
        text = str(body.get("text") or "").strip()
        item_id = request.match_info["item_id"]
        request_id = body.get("request_id")
        # A tap on a card sends what was chosen; the relay writes the answer from the
        # stored card, so it is complete and the agent need not ask again (#1946).
        answered = await self._card_answer(item_id, request_id, body.get("choice"))
        if answered is not None:
            text = answered
        retitle_text = text
        # "images" is the field older clients send; "files" carries any attachment.
        files, err = self._reply_files([*_listed(body.get("images")), *_listed(body.get("files"))])
        if err:
            return err
        if not text and not files:
            return _error("text is required", 400)
        text, err = await self._attach_long_text(text)
        if err:
            return err
        text = with_attachments(text, files)
        try:
            ai = parse_turn_ai(body.get("ai"))
        except TurnAIError as exc:
            return _error(str(exc), 400)
        if await self._close_notice_card(item_id, request_id):
            return web.json_response({"status": "closed", "closed": 1})
        note = await self._card_closed_note(item_id, request_id)
        if note is not None and answered is not None:
            note += COMPLETE_ANSWER_NOTE
        choice = await self._carry_out_pause(item_id, request_id, body.get("choice"))
        if choice is not None:
            if not choice.comment:
                return web.json_response({"status": "closed", "closed": 1})
            note = PAUSE_DONE_NOTE  # the tap is done; what the person added is for the agent
        response = await self._deliver(
            item_id,
            text,
            request[IDENTITY],
            metered=True,
            ai=ai,
            retitle_text=retitle_text,
            note=note,
        )
        if response.status < 300:
            await self._close_requests(item_id, request_id)
            await self._answer_covered(item_id, request_id, text)
        return response

    async def _close_notice_card(self, item_id: str, request_id: Any) -> bool:
        """Answering a card an ``action`` notice made closes it, and nothing else.

        Such a card lives in the standing Notifications conversation, which is a feed:
        delivering "Done" there would start a turn nobody asked for.
        """
        target = self._reply_target(item_id, request_id)
        if target is None:
            return False
        repo, thread_id = target
        try:
            card = await repo.find(request_id)
            if card is None or card.thread_id != thread_id or card.origin != NOTICE_ORIGIN:
                return False
            if await repo.close(thread_id, reason="answered", request_id=request_id):
                self.providers.goal_event(thread_id, "answer")
        except Exception:
            logger.exception("console: notice card %s not closed", request_id)
            return False
        return True

    async def _carry_out_pause(
        self, item_id: str, request_id: Any, raw_choice: Any
    ) -> Choice | None:
        """Carry out a tap on "pause this failing task?" (#2861); None for anything else.

        No agent is needed to turn a task off, and the card sits in a conversation whose agent
        has just failed. A typed answer is not a tap: it goes to the conversation as usual.
        """
        card = await self._reply_card(item_id, request_id, "pausing its task")
        if card is None or card.origin != PAUSE_ORIGIN:
            return None
        choice = read_choice(raw_choice, card.as_dict()["card"])
        tasks, decisions = self.api.task_repo, self.api.decision_repo
        if choice is None or not choice.options or tasks is None or decisions is None:
            return None
        still_open = await decisions.get_open(card.thread_id, card.key)
        if still_open is not None and still_open.id == card.id:  # else: answered elsewhere
            await PauseOffers(tasks, decisions).answer(card, choice.options[0])
            await decisions.close(card.thread_id, reason="answered", request_id=card.id)
        return choice

    async def _reply_card(
        self, item_id: str, request_id: Any, purpose: str
    ) -> DecisionRequest | None:
        target = self._reply_target(item_id, request_id)
        if target is None:
            return None
        repo, thread_id = target
        try:
            card = await repo.find(request_id)
        except Exception:
            logger.exception("console: card %s unreadable for %s", request_id, purpose)
            return None
        return card if card is not None and card.thread_id == thread_id else None

    async def _card_answer(self, item_id: str, request_id: Any, raw_choice: Any) -> str | None:
        """The answer text for a choice made on card *request_id*, or None to keep the text."""
        if raw_choice is None:
            return None
        stored = await self._reply_card(item_id, request_id, "its answer")
        if stored is None:
            return None
        card = stored.as_dict()["card"]
        choice = read_choice(raw_choice, card)
        return compose_answer(card, choice) if choice is not None else None

    async def _card_closed_note(self, item_id: str, request_id: Any) -> str | None:
        """Tell the agent that the card this reply answers is now closed (#1871).

        The answer reaches the agent as ordinary text, so without this an agent whose
        card was only partly answered says the card "still stands" while it is gone.
        """
        card = await self._reply_card(item_id, request_id, "the closed note")
        return card_closed_note(card.title, card.key) if card is not None else None

    async def _answer_covered(self, item_id: str, request_id: Any, text: str) -> None:
        """Give the answer to a combined card to every child question it covers (#1493).

        Best-effort per child: the person's answer reached the card's own thread, and a
        delivery that fails here is logged rather than turned into an error for the reply.
        """
        target = self._reply_target(item_id, request_id)
        if target is None:
            return
        repo, parent = target
        try:
            covered = await repo.covered_by(request_id)
        except Exception:
            logger.exception("console: questions covered by card %s unreadable", request_id)
            return
        for question in covered:
            relayed = (
                "🗂 The person answered your question on a combined card in your manager "
                f'thread {parent} (your card: "{question.title}"). Their answer:\n\n{text}'
            )
            try:
                result = await self._deliver(
                    f"t{question.thread_id}", relayed, "combined card", metered=False
                )
            except Exception:
                logger.exception("console: answer not relayed to %s", question.thread_id)
                continue
            if result.status >= 300:
                logger.warning(
                    "console: answer not relayed to %s (HTTP %s)", question.thread_id, result.status
                )

    async def _deliver(
        self,
        item_id: str,
        text: str,
        who: str,
        *,
        metered: bool,
        ai: TurnAI | None = None,
        retitle_text: str | None = None,
        note: str | None = None,
    ) -> web.Response:
        """Queue *text* as the human's next message in the item's conversation.

        *metered*: a person typed *text*, so it counts toward their attention
        (docs/attention.md). Canned prompts a button sends pass ``False``.
        *note*: told to the agent beside *text*, never posted in the thread.
        """
        refusal = await self.anonymize.refusal(item_id, ai.backend if ai else None)
        if refusal is not None:
            return refusal
        try:
            brief = await self._workspace_brief(item_id)
        except WorkspaceError as exc:
            return _error(str(exc), 400)
        brief = "\n\n".join(p for p in (note, brief) if p) or None
        busy = _error("the conversation is being compacted; send again in a moment", 409)
        key = await self._conversation_key(item_id)
        if key is not None:
            return (
                busy
                if key in self._compacting
                else await self._reply_in_console(
                    item_id, key, text, who, brief, metered, ai, retitle_text
                )
            )
        thread, err = await self._thread_for(item_id)
        if err:
            return err
        if int(thread.id) in self._compacting:
            return busy
        cog = self._chat_cog()
        if cog is None:
            return _error("the chat cog is not loaded", 503)
        try:
            await self.work_repo.update(item_id, {"state": STATE_OPEN, "snoozed_until": None})
        except WorkItemError as exc:
            return _error(str(exc), 400)
        schedule_thread_outcome(thread, None)
        if metered and retitle_text:
            # Retitle from human text, not long-text or attachment wrappers.
            cog._schedule_retitle(thread, retitle_text)
        prompt = f"{text}\n\n-# 🖥️ via Ebi AI Console ({who})"
        if metered:
            # Posted by the bot, so the chat frontend's own metering skips it.
            await self._meter_chat_reply(thread, text, who)
        self._background(
            cog.deliver_relayed_message(
                thread, prompt, interrupt=False, into_running_turn=True, brief=brief, ai=ai
            )
        )
        logger.info("console: %s replied in thread %s", _q(who), thread.id)
        return web.json_response({"status": "delivered"}, status=202)

    # -- slash commands ----------------------------------------------------
    def _pin_ai(self, ai: TurnAI) -> Callable[[int], Awaitable[None]]:
        """Store *ai* as a new conversation's own settings before its first turn."""

        async def pin(thread_key: int) -> None:
            await self._backend_settings().pin_thread(
                thread_key, ai.backend, ai.model, ai.effort, ai.connection
            )

        return pin

    def _backend_settings(self) -> Any:
        return getattr(getattr(self.api, "components", None), "backend_settings", None)

    def _settings_repo(self) -> Any:
        return getattr(self._backend_settings(), "repo", None)

    async def _command_key(self, item_id: str) -> tuple[int | None, web.Response | None]:
        """The thread key commands apply to: a console conversation or a watched chat thread."""
        key = await self._conversation_key(item_id)
        if key is not None:
            return key, None
        thread, err = await self._thread_for(item_id)
        if err:
            return None, err
        return int(thread.id), None

    def _skill_loader(self) -> SkillLoader:
        cogs = getattr(self.api.bot, "cogs", None)
        skill_cog = cogs.get("SkillCommandCog") if isinstance(cogs, dict) else None
        return self._skills or default_skill_loader(skill_cog)

    async def commands(self, request: web.Request) -> web.Response:
        """What the reply box autocompletes for this item: commands, models, efforts, skills."""
        settings = self._backend_settings()
        if settings is None:
            return _error("this deployment has no backend settings", 503)
        key, err = await self._command_key(request.match_info["item_id"])
        if err:
            return err
        assert key is not None
        return web.json_response(await self._catalog(settings, key, request[IDENTITY]))

    def _command_registry(self) -> CommandRegistry:
        registry = getattr(getattr(self.api, "components", None), "command_registry", None)
        if isinstance(registry, CommandRegistry):
            return registry
        if self._registry is None:
            self._registry = default_registry()
        return self._registry

    def _command_context(self, key: int | None, who: str) -> CommandContext:
        """The Console's identity is authenticated by the front door: it is the operator."""
        recorder = getattr(getattr(self.api, "components", None), "attention_recorder", None)
        author = getattr(getattr(recorder, "config", None), "console_author", None)
        return CommandContext(
            frontend=CONSOLE,
            thread_key=key,
            authorized=True,
            services=getattr(self.api, "components", None),
            actor_id=author if isinstance(author, str) and author else who,
            extras={
                "skill_loader": self._skill_loader(),
                "worktree_manager": getattr(self.api.bot, "worktree_manager", None),
                "session_registry": getattr(self.api.bot, "session_registry", None),
                # Opens conversations that resume a session (/fork, /resume, #1870).
                "session_host": self.sessions,
                "post": self._poster(key),
            },
        )

    def _poster(self, key: int | None) -> Any:
        """Post a late answer (a finished download) into the conversation *key*."""
        if key is None:
            return None

        async def post(text: str) -> None:
            router = getattr(getattr(self.api, "components", None), "frontend", None)
            surface = await router.resolve_surface(key) if router is not None else None
            if surface is None and self.sessions is not None:
                surface = await self.sessions.frontend.resolve_surface(key)
            if surface is None:
                logger.warning("console: no conversation %s to post a command result to", key)
                return
            await surface.send_text(text)

        return post

    async def _catalog(self, settings: Any, key: int, who: str) -> dict[str, Any]:
        ctx = self._command_context(key, who)
        listed = [
            {"name": spec.name, "description": spec.description, "usage": spec.usage}
            for spec in self._command_registry().for_frontend(CONSOLE, ctx)
        ]
        return await catalog(settings, key, self._skill_loader(), commands=listed)

    async def child_preferences(self, request: web.Request) -> web.Response:
        """Select the AI for future children, globally or for one manager."""
        settings = self._backend_settings()
        if settings is None:
            return _error("this deployment has no backend settings", 503)
        settings = settings.for_children()
        key = None
        if "item_id" in request.match_info:
            key, err = await self._command_key(request.match_info["item_id"])
            if err:
                return err
        message = ""
        if request.method == "POST":
            body, err = await self._json(request)
            if err:
                return err
            name = str(body.get("name") or "").strip().lstrip("/")
            arg = str(body.get("arg") or "")
            if name not in {n for n, _ in CONTROL_COMMANDS} or len(arg) > 200:
                return _error("invalid child AI setting", 400)
            try:
                result = await run_command(settings, key, name, arg)
            except CommandError as exc:
                return _error(str(exc), 400)
            message = result.message
        choices = await catalog(settings, key, _no_skills)
        return web.json_response(
            {"message": message, "catalog": choices} if request.method == "POST" else choices
        )

    async def defaults_read(self, request: web.Request) -> web.Response:
        """The backend, model and effort new conversations start with, and the choices."""
        settings = self._backend_settings()
        if settings is None:
            return _error("this deployment has no backend settings", 503)
        return web.json_response(await catalog(settings, None, _no_skills))

    async def defaults_change(self, request: web.Request) -> web.Response:
        """Change the default backend, model or effort (``/backend`` etc. without a thread)."""
        body, err = await self._json(request)
        if err:
            return err
        settings = self._backend_settings()
        if settings is None:
            return _error("this deployment has no backend settings", 503)
        name = str(body.get("name") or "").strip().lstrip("/")
        arg = str(body.get("arg") or "")
        if name not in {n for n, _ in CONTROL_COMMANDS}:
            return _error("name must be backend, model or effort", 400)
        if len(arg) > 200:
            return _error("the value is too long", 400)
        try:
            result = await run_command(settings, None, name, arg)
        except CommandError as exc:
            return _error(str(exc), 400)
        logger.info(
            "console: %s set the default %s to %s", _q(request[IDENTITY]), _q(name), _q(arg.strip())
        )
        return web.json_response(
            {"message": result.message, "catalog": await catalog(settings, None, _no_skills)}
        )

    async def run_command(self, request: web.Request) -> web.Response:
        """Run a slash command typed into the reply box.

        A name in the shared command registry (``/backend``, ``/clear``,
        ``/rewind`` …) is answered by it; a command that becomes a turn
        (``/goal``) is delivered as the next message. Any other name is a skill
        of the current backend and is sent to the agent as the next message.
        """
        body, err = await self._json(request)
        if err:
            return err
        settings = self._backend_settings()
        if settings is None:
            return _error("this deployment has no backend settings", 503)
        item_id = request.match_info["item_id"]
        key, err = await self._command_key(item_id)
        if err:
            return err
        assert key is not None
        name = str(body.get("name") or "").strip().lstrip("/")
        arg = str(body.get("arg") or "")
        if len(arg) > MAX_REPLY_CHARS:
            return _error(f"arguments must be at most {MAX_REPLY_CHARS} characters", 400)
        who = request[IDENTITY]
        registry = self._command_registry()
        spec = registry.get(name)
        if spec is not None and spec.offered_on(CONSOLE):
            reply = await registry.run(spec, self._command_context(key, who), arg.strip())
            logger.info(
                "console: %s ran /%s %s on %s", _q(who), _q(name), _q(arg.strip()[:60]), _q(item_id)
            )
            if not reply.ok:
                return _error(reply.text, 400)
            if reply.prompt is not None:
                sent = await self._deliver(item_id, reply.prompt, who, metered=True)
                if sent.status >= 400:
                    return sent
            return web.json_response(
                {
                    "message": reply.text,
                    "sent": reply.prompt is not None,
                    "catalog": await self._catalog(settings, key, who),
                }
            )
        backend = await settings.current_backend(key)
        if name in HANDLED_BUILTINS.get(backend, frozenset()):
            return await self._compact_codex(key, item_id, who)
        if name not in {s["name"] for s in self._skill_loader()(backend)}:
            return _error(f"Unknown command `/{name}` for `{backend}`.", 400)
        logger.info("console: %s ran skill /%s on %s", _q(who), _q(name), _q(item_id))
        # The person picked the skill and typed its argument.
        return await self._deliver(item_id, skill_prompt(backend, name, arg), who, metered=True)

    async def _compact_codex(self, key: int, item_id: str, who: str) -> web.Response:
        """``/compact`` on a Codex conversation, through ``codex app-server``."""
        if key in self.api._running_thread_ids() or key in self._compacting:
            return _error("wait until the current turn finishes, then compact", 409)
        repo = self.api.session_repo
        record = await repo.get(key) if repo is not None else None
        if repo is None or record is None or record.backend != "codex":
            return _error("this conversation has no Codex session to compact yet", 409)
        if await anonymize_policy.item_on(item_id):
            # ``codex app-server`` is started here directly, past the anonymizing relay.
            return _error("an anonymized Codex conversation cannot be compacted", 409)
        factory = vars(getattr(self.api, "components", None) or object()).get("backend_factory")
        command = getattr(factory, "codex_command", None) or "codex"
        # A pooled session's rollout is in its profile's CODEX_HOME. Read the pin
        # only: compaction must not choose (or move to) another account.
        home = await self.session_home(key, "codex")
        env = {**os.environ, HOME_ENV_VAR["codex"]: str(home)} if home is not None else None
        self._compacting.add(key)
        try:
            await self._codex_compact(record.session_id, codex_command=command, env=env)
        except CompactError as exc:
            logger.warning("console: /compact failed on %s: %s", _q(item_id), _q(exc))
            return _error(str(exc), 502)
        finally:
            self._compacting.discard(key)
        # The previous turn's measurement describes the history before compaction.
        # Do not invent a new occupancy: the next Codex turn will measure it.
        await repo.update_context_stats(key, context_window=None, context_used=None)
        logger.info("console: %s compacted Codex session of %s", _q(who), _q(item_id))
        return web.json_response(
            {"message": "Conversation compacted. Context usage will be measured on the next reply."}
        )

    def _files_dir(self) -> Path | None:
        return self.sessions.frontend.files_dir if self.sessions is not None else None

    async def _attach_long_text(
        self, text: str, limit: int = MAX_REPLY_CHARS
    ) -> tuple[str, web.Response | None]:
        """Keep a user message longer than *limit* intact in a downloadable UTF-8 file."""
        if len(text) <= limit:
            return text, None
        files_dir = self._files_dir()
        if files_dir is None:
            return text, _error("this deployment cannot keep files", 503)
        url = await save_upload(files_dir, text.encode("utf-8"), "text/plain", "message.txt")
        path = resolve_upload(files_dir, url)
        if path is None:
            return text, _error("could not store the message attachment", 500)
        return with_attachments(
            "Read message.txt for the full user message and respond to it.", [(url, path)]
        ), None

    def _reply_files(self, raw: list[object]) -> tuple[list[tuple[str, Path]], web.Response | None]:
        """Attachment URLs from a reply body, resolved to stored files."""
        if not raw:
            return [], None
        if len(raw) > MAX_ATTACHMENTS_PER_REPLY:
            return [], _error(f"at most {MAX_ATTACHMENTS_PER_REPLY} attachments per reply", 400)
        out: list[tuple[str, Path]] = []
        for url in raw:
            if not isinstance(url, str):
                return [], _error("unknown attachment", 400)
            path = resolve_upload(self._files_dir(), url)
            if path is None:
                return [], _error("unknown attachment", 400)
            out.append((url, path))
        return out, None

    async def upload(self, request: web.Request) -> web.Response:
        """Store a file attached to a reply; answer with the URL the reply names it by.

        The body is the raw file and ``X-Filename`` its percent-encoded name. It is
        read here with its own limit because the listener's JSON limit is far
        smaller than a screenshot. Images are capped lower than other files.
        """
        files_dir = self._files_dir()
        if files_dir is None:
            return _error("this deployment cannot keep files", 503)
        content_type = request.headers.get("Content-Type", "")
        limit = size_limit(content_type)
        too_big = UploadError(f"the file is larger than {limit // (1024 * 1024)} MB", 413)
        try:
            if (request.content_length or 0) > limit:
                raise too_big
            data = bytearray()
            async for chunk in request.content.iter_chunked(64 * 1024):
                data.extend(chunk)
                if len(data) > limit:
                    raise too_big
            url = await save_upload(
                files_dir, bytes(data), content_type, request.headers.get("X-Filename")
            )
        except UploadError as exc:
            return _error(str(exc), exc.status)
        logger.info("console: %s uploaded %s", _q(request[IDENTITY]), _q(url))
        return web.json_response({"url": url}, status=201)

    async def start_item(self, request: web.Request) -> web.Response:
        """Hand a captured item to an agent: open a console conversation and start a turn.

        No chat thread is created. The conversation lives in the console and
        runs through the same session runner the chat frontends use.
        """
        body, err = await self._json(request)
        if err:
            return err
        return await self._start_guarded(request.match_info["item_id"], body, request[IDENTITY])

    async def _start_guarded(
        self,
        item_id: str,
        body: dict[str, Any],
        who: str,
        *,
        note: str | None = None,
        automatic: bool = False,
        prepare: Callable[[int], Awaitable[None]] | None = None,
    ) -> web.Response:
        """Start a captured item's conversation. *note*: told to the agent beside the
        Workspace brief, never posted as the human's words (e.g. the note it is about).
        *prepare*: run with the new thread key before its first turn (see the host)."""
        # A double click must not open two conversations for one item.
        lock = self._start_locks.setdefault(item_id, asyncio.Lock())
        if lock.locked():
            return _error("this item is already being started", 409)
        async with lock:
            try:
                return await self._start_locked(
                    item_id,
                    body,
                    who,
                    note=note,
                    prepare=prepare,
                    **({"automatic": True} if automatic else {}),
                )
            finally:
                self._start_locks.pop(item_id, None)

    async def _start_locked(
        self,
        item_id: str,
        body: dict[str, Any],
        who: str,
        *,
        note: str | None = None,
        automatic: bool = False,
        prepare: Callable[[int], Awaitable[None]] | None = None,
    ) -> web.Response:
        item = await self.work_repo.get(item_id)
        if item is None or item.thread_id is not None:
            return _error("only a captured item without a thread can be started", 400)
        extra = str(body.get("prompt") or "").strip()
        prompt = "\n\n".join(p for p in (item.title, item.note, extra) if p)
        if self.sessions is None:
            return _error("the console cannot run agents in this deployment", 503)
        try:
            brief = await self._workspace_brief(item_id)
        except WorkspaceError as exc:
            return _error(str(exc), 400)
        brief = "\n\n".join(p for p in (note, brief) if p) or None
        refusal = await self.anonymize.refusal(item_id, str(body.get("backend") or "") or None)
        if refusal is not None:
            return refusal
        prepare = _in_order(await self.anonymize.adopter(item_id), prepare)
        prompt, err = await self._attach_long_text(prompt)
        if err:
            return err
        parent_thread_id = None
        if item.parent_id and item.parent_id.startswith("t") and item.parent_id[1:].isdigit():
            parent_thread_id = int(item.parent_id[1:])
        # Only asked for when needed, so session hosts without the hook keep working.
        extra_args: dict[str, Any] = {"prepare": prepare} if prepare is not None else {}
        try:
            thread_key = await self.sessions.start(
                external_id=item_id,
                title=item.title or prompt[:100],
                prompt=prompt,
                author=who,
                brief=brief,
                metered=not automatic,
                **extra_args,
            )
        except Exception:
            logger.exception("console: start of %s failed", _q(item_id))
            return _error("could not start the conversation", 502)
        if parent_thread_id is not None and self.api.lineage_repo is not None:
            from ..thread_marker import family_code

            try:
                await self.api.lineage_repo.record(
                    thread_key, parent_thread_id, family_code(parent_thread_id)
                )
            except Exception:
                logger.exception("console: lineage for %s not recorded", thread_key)
        try:
            overlay = await self.work_repo.attach_thread(item_id, thread_key)
        except WorkItemError:
            logger.exception(
                "console: conversation %s started but %s could not follow", thread_key, _q(item_id)
            )
            return _error("the conversation started, but the item could not be linked to it", 500)
        if not automatic and overlay.title is None:
            # The note can already be a generated upload instruction with a local path.
            self._auto_title(thread_key, item.title or "", first=True)
        return web.json_response({"item": overlay.as_dict()}, status=201)

    async def _meter_chat_reply(self, thread: Any, text: str, who: str) -> None:
        """Record a Console reply into a chat thread under that thread's own key."""
        recorder = _attention_recorder(self.api)
        if recorder is None or not recorder.enabled:
            return
        try:
            activity = console_activity(
                thread_key=int(thread.id),
                message_id=f"console-{uuid.uuid4().hex}",
                author_id=recorder.config.console_author or who,
                content=text,
                occurred_at=datetime.now(UTC),
                title=getattr(thread, "name", None),
                frontend="discord",
            )
        except Exception:
            logger.exception("console: could not describe a reply for metering")
            return
        await recorder.record(activity)

    async def _reply_in_console(
        self,
        item_id: str,
        thread_key: int,
        text: str,
        who: str,
        brief: str | None,
        metered: bool,
        ai: TurnAI | None = None,
        retitle_text: str | None = None,
    ) -> web.Response:
        if self.sessions is None:
            return _error("the console cannot run agents in this deployment", 503)
        try:
            await self.work_repo.update(item_id, {"state": STATE_OPEN, "snoozed_until": None})
        except WorkItemError as exc:
            return _error(str(exc), 400)
        try:
            injected = await self.sessions.reply(
                thread_key, text, who, into_running_turn=True, brief=brief, metered=metered, ai=ai
            )
        except LookupError:
            return _error("unknown conversation", 404)
        if metered and retitle_text:
            self._auto_title(thread_key, retitle_text, first=False)
        logger.info("console: %s replied in conversation %s", _q(who), thread_key)
        # "injected": the running turn took it; "queued": it runs as the next turn.
        delivery = "injected" if injected is True else "queued"
        return web.json_response({"status": "delivered", "delivery": delivery}, status=202)

    async def _workspace_changes(self, body: dict[str, Any]) -> None:
        """Turn a client's Workspace choice into a binding with its source.

        A path a person picks is pinned. ``workspace_path: null`` hands the item back to
        automatic binding, unless it comes with ``workspace_source: "pinned"``, which
        means "no Workspace" and stops guesses. A client never sets any other source.
        """
        source = body.pop("workspace_source", None)
        body.pop("workspace_reason", None)
        if "workspace_path" in body:
            path = body["workspace_path"]
            if path is not None:
                await asyncio.to_thread(self.workspace.entry, path)
            body["workspace_source"] = "pinned" if path is not None or source == "pinned" else None
            body["workspace_reason"] = None
            return
        if self.workspace.root is None:
            return
        if body.get("parent_id") or body.get("project"):
            items = await self._board_items()
            candidate = {**body, "id": "__new_workspace_item__"}
            bound = await asyncio.to_thread(self.workspace.bind_items, [*items, candidate])
            if bound[-1].get("workspace_path"):
                body["workspace_path"] = bound[-1]["workspace_path"]
                body["workspace_source"] = "heuristic"
                body["workspace_reason"] = bound[-1].get("workspace_reason")

    async def _workspace_brief(self, item_id: str) -> str | None:
        """What the item's agent is told beside the human's text: the Workspace
        instructions and, while the thread serves a goal, the goal (``[GOAL CONTEXT]``).
        A goal session gets its own reminder instead of both."""
        session = await goal_session_start.brief(self, item_id)
        if session is not None:
            return session
        extra = await board_slots.brief(self, item_id)
        if self.workspace.root is None:
            return extra or None
        path = await self._workspace_path(item_id)
        brief = None
        if path:
            try:
                brief = await asyncio.to_thread(self.workspace.brief, path)
            except WorkspaceError as exc:
                # A saved binding can outlive its entry (e.g. after archiving).
                # Optional context must not block a turn or its completion follow-up.
                logger.warning("console: Workspace brief unavailable for %s: %s", _q(item_id), exc)
        if brief:
            brief += "\n" + handoff.instruction(item_id)
        parts = [brief, extra]
        routes = getattr(self, "goal_routes", None)
        if routes is not None:
            parts.append(await routes.brief(item_id))
        return "\n".join(p for p in parts if p) or None

    async def _workspace_finish(self, item: WorkItem, *, done: bool) -> dict[str, Any] | None:
        """Mirror a human's done/reopen into the bound Workspace entry, never failing it.

        The button is the human saying the work is over; with a Workspace, the
        Markdown records follow without asking the agent to do it.
        """
        if self.workspace.root is None:
            return None
        path = await self._workspace_path(item.id)
        if not path:
            return None
        title = item.title
        if not title and item.thread_id is not None:
            # A thread nobody retitled carries its name only on the board.
            board = next((i for i in await self._board_items() if i["id"] == item.id), {})
            title = board.get("title") or board.get("thread_name")
        return await self._finish_records(
            item.id, path, [item.note, title], title or item.note or item.id, done=done
        )

    async def _finish_records(
        self, item_id: str, path: str, texts: list[str | None], label: str, *, done: bool
    ) -> dict[str, Any]:
        try:
            result = await asyncio.to_thread(
                self.workspace.finish, path, [t for t in texts if t], label[:200], done=done
            )
            self.workspace_plan.invalidate()
            return result
        except (WorkspaceError, OSError, UnicodeError) as exc:
            logger.warning("console: Workspace not updated for %s: %s", _q(item_id), exc)
            # A file-system error's text can name paths; only our own messages travel.
            error = str(exc) if isinstance(exc, WorkspaceError) else "Could not update Workspace"
            return {"path": path, "error": error}

    async def _workspace_path(self, item_id: str) -> str | None:
        """The item's Workspace entry; a guess is stored so later turns keep the same one."""
        item = await self.work_repo.get(item_id)
        if item is not None and item.workspace_source == "pinned":
            return item.workspace_path
        path = item.workspace_path if item else None
        if not path:
            items = await self._board_items()
            bound = await asyncio.to_thread(self.workspace.bind_items, items)
            found = next((i for i in bound if i["id"] == item_id), {})
            path = found.get("workspace_path")
            if path:
                await self.work_repo.bind_workspace(
                    item_id, path, "heuristic", found.get("workspace_reason")
                )
        return path

    # -- helpers -----------------------------------------------------------
    _json = staticmethod(json_object)

    def _titles_enabled(self) -> bool:
        enabled = getattr(self.api.bot, "auto_rename_threads", None)
        if not isinstance(enabled, bool):
            enabled = os.getenv("THREAD_AUTO_RENAME", "").lower() in ("1", "true", "yes")
        return enabled

    def _auto_title(self, key: int, text: str, *, first: bool) -> None:
        from . import auto_titles

        if self._titles_enabled() and text.strip():
            self._background(
                auto_titles.suggest(self.api, self.work_repo.db_path, key, text, first=first)
            )

    def _chat_cog(self) -> Any:
        cogs = getattr(self.api.bot, "cogs", None)
        return cogs.get("ClaudeChatCog") if cogs else None

    async def _thread_for(self, item_id: str) -> tuple[Any, web.Response | None]:
        import discord

        if not item_id.startswith("t") or not item_id[1:].isdigit():
            return None, _error("this item has no thread", 400)
        thread_id = int(item_id[1:])
        thread = self.api.bot.get_channel(thread_id)
        if thread is None:
            try:
                thread = await self.api.bot.fetch_channel(thread_id)
            except Exception:
                return None, _error("unknown thread", 404)
        # Only threads under a watched channel: a console user must not be able
        # to aim the bot at an arbitrary channel id.
        if not isinstance(thread, discord.Thread) or thread.parent_id not in (
            self._watched_channel_ids()
        ):
            return None, _error("unknown thread", 404)
        return thread, None

    async def _slot_key(self, item_id: str) -> tuple[int, web.Response | None]:
        """The thread key a slot action may act on, behind the same gate as reply and press.

        A console conversation is the console's own; any other thread must be a
        chat thread under a watched channel — never an arbitrary id a client sends.
        """
        key = await self._conversation_key(item_id)
        if key is not None:
            return key, None
        thread, err = await self._thread_for(item_id)
        if err is not None:
            return 0, err
        return int(thread.id), None

    async def _conversation_key(self, item_id: str) -> int | None:
        """The key of the console conversation behind *item_id*, if it is one."""
        if self.conversations is None or not item_id.startswith("t") or not item_id[1:].isdigit():
            return None
        key = int(item_id[1:])
        return key if await self.conversations.get(key) is not None else None

    async def _conversation_snapshots(self) -> list[ThreadSnapshot]:
        if self.conversations is None:
            return []
        try:
            conversations = await self.conversations.list_all()
        except Exception:
            logger.exception("console: could not read conversations")
            return []
        return self._conversation_threads(conversations, await self._standing_keys())

    @staticmethod
    def _conversation_threads(
        conversations: list[Conversation], standing: dict[int, str]
    ) -> list[ThreadSnapshot]:
        # The AI Lounge is where agent sessions coordinate; people do not read it,
        # so the Console does not list it at all (#1930). The echo still lands.
        return [
            ThreadSnapshot(
                thread_id=c.thread_key,
                name=c.name,
                created_at=c.created_at,
                last_activity_at=c.last_activity_at,
                standing=standing.get(c.thread_key),
            )
            for c in conversations
            if standing.get(c.thread_key) not in _HIDDEN_STANDING
        ]

    async def _standing_keys(self) -> dict[int, str]:
        """Which conversations are standing ones (the AI Lounge, Notifications), by key."""
        lookup = getattr(getattr(self.sessions, "frontend", None), "standing_keys", None)
        if lookup is None:
            return {}
        try:
            return await lookup()
        except Exception:
            logger.exception("console: could not read the standing conversations")
            return {}

    def _watched_channel_ids(self) -> set[int]:
        ids: set[int] = set()
        if self.api.default_channel_id:
            ids.add(int(self.api.default_channel_id))
        cog = self._chat_cog()
        extra = getattr(cog, "_channel_ids", None)
        if isinstance(extra, set):
            ids.update(int(i) for i in extra)
        return ids

    async def _thread_snapshots(self) -> list[ThreadSnapshot]:
        import discord

        threads: dict[int, Any] = {
            key: thread
            for key, thread in self._search_threads.items()
            if thread.parent_id in self._watched_channel_ids()
        }
        channels = []
        for channel_id in self._watched_channel_ids():
            channel = self.api.bot.get_channel(channel_id)
            if isinstance(channel, discord.TextChannel):
                channels.append(channel)
                for thread in channel.threads:
                    threads[thread.id] = thread
        for thread in await self._archived_threads(channels):
            threads.setdefault(thread.id, thread)
        return [self._snapshot(t) for t in threads.values()]

    async def _archived_threads(self, channels: list[Any]) -> list[Any]:
        async with self._archive_lock:
            now = time.monotonic()
            if self._archive_cache and now - self._archive_cache[0] < ARCHIVE_CACHE_SECONDS:
                return self._archive_cache[1]
            found: list[Any] = []
            for channel in channels:
                try:
                    found.extend(
                        [t async for t in channel.archived_threads(limit=ARCHIVE_LIMIT_PER_CHANNEL)]
                    )
                except Exception as exc:
                    logger.warning("console: archived threads of %s: %s", channel.id, exc)
            self._archive_cache = (now, found)
            return found

    @staticmethod
    def _snapshot(thread: Any) -> ThreadSnapshot:
        import discord

        last_id = getattr(thread, "last_message_id", None)
        last = discord.utils.snowflake_time(last_id) if last_id else None
        meta = getattr(thread, "archive_timestamp", None)
        return ThreadSnapshot(
            thread_id=thread.id,
            name=thread.name or "",
            archived=bool(getattr(thread, "archived", False)),
            created_at=_iso(getattr(thread, "created_at", None)),
            last_activity_at=_iso(last) or _iso(meta),
            url=getattr(thread, "jump_url", None),
        )

    async def _sessions(self) -> dict[int, SessionInfo]:
        repo = self.api.session_repo
        if repo is None:
            return {}
        try:
            records = await repo.list_all(limit=500)
        except Exception:
            logger.exception("console: could not read sessions")
            return {}
        return {
            r.thread_id: SessionInfo(
                working_dir=r.working_dir,
                backend=r.backend,
                model=r.model,
                last_used_at=r.last_used_at,
                context_window=r.context_window,
                context_used=r.context_used,
                origin=r.origin,
                tags=source_tags(r.summary),
            )
            for r in records
        }

    @staticmethod
    def _slots() -> dict[str, Any]:
        from ..session_slots import get_session_slots

        slots = get_session_slots()
        if slots is None:
            return {"max": None, "running": 0, "waiting": 0}
        snapshot = slots.snapshot()
        return {
            "max": slots.max_slots,
            "running": sum(1 for s in snapshot if s.running),
            "waiting": sum(1 for s in snapshot if not s.running),
        }

    @staticmethod
    def _queued_thread_ids() -> set[str]:
        from ..session_slots import get_session_slots

        slots = get_session_slots()
        if slots is None:
            return set()
        return {str(s.thread_key) for s in slots.snapshot() if not s.running}


async def maybe_start_console(api_server: ApiServer) -> ConsoleServer | None:
    """Start the console when ``CCDB_CONSOLE_PORT`` is set. Zero-config otherwise.

    A configuration that would serve the console unauthenticated is refused
    loudly, never started in a weaker mode.
    """
    raw_port = (os.getenv("CCDB_CONSOLE_PORT") or "").strip()
    if not raw_port:
        return None
    # The console is optional; whatever goes wrong with it must not take the
    # control plane and the bot down with it.
    try:
        return await _start_console(api_server, raw_port)
    except PortInUseError as exc:
        logger.error("Ebi AI Console NOT started: %s", exc.strerror)
        return None
    except Exception:
        logger.exception("Ebi AI Console NOT started")
        return None


def _agy_usage_command() -> str | None:
    """The ``agy`` command when its quota can be shown, else ``None``.

    Shown only where the CLI has signed in (its token file exists), so a host
    without Antigravity gets no empty row. ``CCDB_CONSOLE_AGY_USAGE=0`` hides it.
    """
    if (os.getenv("CCDB_CONSOLE_AGY_USAGE") or "").strip().lower() in {"0", "false", "no", "off"}:
        return None
    if not (Path.home() / ".gemini/antigravity-cli/antigravity-oauth-token").is_file():
        return None
    return (os.getenv("CCDB_AGY_COMMAND") or "").strip() or "agy"


async def _start_console(api_server: ApiServer, raw_port: str) -> ConsoleServer | None:
    config = ConsoleAuthConfig.from_env().effective()
    front_door = FrontDoorConfig.from_env()
    problems = [*config.problems(), *front_door.problems]
    if problems:
        logger.error("Ebi AI Console NOT started: %s", "; ".join(problems))
        return None
    if api_server.session_repo is None:
        logger.error("Ebi AI Console NOT started: the session repository is not wired")
        return None
    host = (os.getenv("CCDB_CONSOLE_HOST") or "127.0.0.1").strip()
    work_repo = WorkItemRepository(api_server.session_repo.db_path)
    await work_repo.init_db()
    bot = api_server.bot
    usage = UsageReader(
        usage_repo=getattr(bot, "usage_repo", None),
        account_router=getattr(bot, "account_router", None),
        codex_command=(os.getenv("CCDB_CODEX_COMMAND") or "").strip() or None,
        agy_command=_agy_usage_command(),
    )
    conversations = ConversationRepository(api_server.session_repo.db_path)
    await conversations.init_db()
    store = PasskeyStore(api_server.session_repo.db_path)
    await store.init_db()
    passkeys = PasskeyService(store) if config.passkeys else None
    oidc = _oidc_client(config)
    triage_ask = _triage_ask(api_server)
    triage = TriageRepository(api_server.session_repo.db_path) if triage_ask else None
    places = PlaceRepository(api_server.session_repo.db_path)
    await places.init_db()
    views = SavedViewRepository(api_server.session_repo.db_path)
    await views.init_db()
    secretary_events = SecretaryEventRepository(api_server.session_repo.db_path)
    await secretary_events.init_db()
    state_repo = ConsoleStateRepository(api_server.session_repo.db_path)
    await state_repo.init_db()
    if triage is not None:
        await triage.init_db()
    console = ConsoleServer(
        api_server,
        work_repo,
        ConsoleAuthenticator(config, sessions=store),
        account_router=getattr(bot, "account_router", None),
        host=host,
        port=int(raw_port),
        usage=usage,
        conversations=conversations,
        host_session=await _build_session_host(api_server, conversations, work_repo),
        passkeys=passkeys,
        oidc=oidc,
        store=store,
        triage=triage,
        places=places,
        views=views,
        secretary_events=secretary_events,
        state_repo=state_repo,
        cli_login=CliLogin(login_commands()),
    )
    # Before start(): the gate goes ahead of every other middleware, and aiohttp
    # freezes the list once the app is set up.
    install_front_door(console.app, front_door)
    await console.start()
    await _restore_slot_limit(api_server)
    if triage_ask is not None:
        console.start_triage(triage_ask, model=triage_ask.model)
    console.tidy.ask = _tidy_ask(api_server)
    console.finder_agent = finder_agent(api_server)
    if passkeys is not None:
        await passkeys.open_enrollment(force=os.getenv("CCDB_CONSOLE_ENROLL") == "1")
    return console


def _in_order(
    *steps: Callable[[int], Awaitable[None]] | None,
) -> Callable[[int], Awaitable[None]] | None:
    """One ``prepare`` hook that runs the given ones in order; None when there are none."""
    found = [step for step in steps if step is not None]
    if not found:
        return None

    async def run(thread_key: int) -> None:
        for step in found:
            await step(thread_key)

    return run


def _attention_recorder(api_server: Any) -> AttentionRecorder | None:
    """The deployment's attention recorder, when metering is wired in."""
    recorder = getattr(getattr(api_server, "components", None), "attention_recorder", None)
    return recorder if isinstance(recorder, AttentionRecorder) else None


async def _build_session_host(
    api_server: ApiServer,
    conversations: ConversationRepository,
    work_repo: WorkItemRepository | None = None,
) -> ConsoleSessionHost | None:
    """Wire the console to the session runner, if this deployment can run agents.

    The console then owns the conversations it starts: no chat thread is
    created. Without the session wiring (an embedded setup with no backend
    factory) the console still triages and replies to chat threads, but
    refuses to start new work.
    """
    from .host import ConsoleSessionHost
    from .surface import ConsoleFrontend

    components = api_server.components
    factory = getattr(components, "backend_factory", None)
    settings = getattr(components, "backend_settings", None)
    ledger = getattr(components, "frontend_threads", None)
    if factory is None or settings is None or ledger is None:
        logger.warning("Ebi AI Console: no session wiring; starting work from the console is off")
        return None
    bot = api_server.bot
    frontend = ConsoleFrontend(
        conversations,
        ledger,
        working_dir=getattr(factory, "working_dir", None),
        files_dir=Path(conversations.db_path).parent / "console_files",
    )
    router = getattr(components, "frontend", None)
    await _carry_discord_conversations(bot, conversations)
    if getattr(bot, "headless", False) is True and hasattr(router, "replace_primary"):
        # No Discord login: the console is where new conversations open,
        # scheduled tasks included.
        router.replace_primary(frontend)  # type: ignore[union-attr]
    elif router is not None and hasattr(router, "add"):
        # Scheduled tasks, waits and the REST API resolve a console
        # conversation the same way they resolve a Discord or Teams one.
        router.add(frontend)
    api_server.console_conversations = conversations
    host = ConsoleSessionHost(
        frontend=frontend,
        session_repo=api_server.session_repo,
        backend_factory=factory,
        backend_settings=settings,
        lounge_repo=getattr(components, "lounge_repo", None),
        ask_repo=getattr(components, "ask_repo", None),
        usage_repo=getattr(components, "usage_repo", None),
        registry=getattr(bot, "session_registry", None),
        worktree_manager=getattr(bot, "worktree_manager", None),
        account_router=getattr(bot, "account_router", None),
        attention_recorder=_attention_recorder(api_server),
        events=_event_bus(bot),
        inflight=_inflight_tracker(bot),
        work_repo=work_repo,
    )
    # The wait watcher resumes a conversation after CI; it finds this one here.
    bot.console_sessions = host  # type: ignore[attr-defined]
    if router is not None and hasattr(router, "attach_host"):
        # Waits, relays and markers reach console conversations through the router (#1846).
        router.attach_host(frontend.name, host)
    return host


async def _carry_discord_conversations(bot: Any, conversations: ConversationRepository) -> None:
    """Adopt Discord conversations without Discord; hand them back when it returns.

    Without a Discord login nothing else can resolve a thread that started on
    Discord, so the Console takes it over under the same key (and, while the bot
    token is still configured, copies its name and latest messages in the
    background). With Discord enabled again the adopted ones return to Discord.
    Best-effort: a failure is logged and never stops the Console.
    """
    from . import discord_adoption

    db_path = conversations.db_path
    try:
        if getattr(bot, "headless", False) is not True:
            await discord_adoption.release(db_path)
            return
        await discord_adoption.adopt(db_path, conversations)
    except Exception:
        logger.exception("Ebi AI Console: Discord conversations could not be carried over")
        return
    token = (os.getenv("DISCORD_BOT_TOKEN") or "").strip()
    limit = discord_adoption.history_limit()
    if not token:
        logger.info("Ebi AI Console: no DISCORD_BOT_TOKEN; adopted threads keep placeholder names")
        return
    task = asyncio.create_task(discord_adoption.run_copy(db_path, token, limit))
    _BACKGROUND.add(task)
    task.add_done_callback(_copy_finished)


#: Strong references to background tasks: the loop keeps only weak ones.
_BACKGROUND: set[asyncio.Task[Any]] = set()


def _copy_finished(task: asyncio.Task[Any]) -> None:
    _BACKGROUND.discard(task)
    if not task.cancelled() and task.exception() is not None:
        logger.error("Ebi AI Console: copying Discord history failed", exc_info=task.exception())


def _inflight_tracker(bot: Any) -> InflightTracker | None:
    """The chat cog's record of running turns, which Console turns share."""
    from ..crash_recovery import InflightTracker

    get_cog = getattr(bot, "get_cog", None)
    cog: Any = get_cog("ClaudeChatCog") if callable(get_cog) else None
    tracker = getattr(cog, "inflight", None)
    return tracker if isinstance(tracker, InflightTracker) else None


def _event_bus(bot: Any) -> Any:
    from ..core_events import event_bus

    return event_bus(bot)


async def _restore_slot_limit(api_server: ApiServer) -> None:
    """Apply a session limit changed from the console before the last restart."""
    from ..session_slots import get_session_slots

    slots = get_session_slots()
    settings = getattr(api_server.components, "backend_settings", None)
    repo = getattr(settings, "repo", None)
    if slots is None or repo is None:
        return
    try:
        raw = await repo.get(SLOTS_SETTING)
        if raw:
            slots.set_max_slots(int(raw))
            logger.info("Ebi AI Console: session limit %d (set from the console)", slots.max_slots)
    except Exception:
        logger.warning("Ebi AI Console: ignoring the saved session limit", exc_info=True)


def _tidy_ask(api_server: ApiServer) -> BackendAsk | None:
    """The model that reads threads before they are closed, or None when no CLI is installed.

    It runs only when a person presses the button, and a wrong "finished" hides work, so on
    Claude it is a stronger model than the triage that reads every thread all day.
    """
    model = (os.getenv("CCDB_CONSOLE_TIDY_MODEL") or "").strip() or CLAUDE_TIDY_MODEL
    return _backend_ask(api_server, claude_model=model)


def _triage_ask(api_server: ApiServer) -> BackendAsk | None:
    """The model call for automatic triage, or None when it is off or no CLI is installed.

    On by default (``CCDB_CONSOLE_TRIAGE=0`` turns it off). It follows the
    backend chosen with ``/backend``: Haiku on Claude, Codex's cheapest model
    on Codex, falling back to whichever CLI is installed.
    """
    if (os.getenv("CCDB_CONSOLE_TRIAGE") or "1").strip().lower() in ("0", "false", "off", "no"):
        return None
    model = (os.getenv("CCDB_CONSOLE_TRIAGE_MODEL") or "").strip() or CLAUDE_TRIAGE_MODEL
    return _backend_ask(api_server, claude_model=model)


def _backend_ask(api_server: ApiServer, *, claude_model: str) -> BackendAsk | None:
    """One-shot questions to the backend chosen with ``/backend``, or to the CLI there is."""
    claude = installed((os.getenv("CCDB_CONSOLE_TRIAGE_COMMAND") or "claude").strip())
    codex = installed((os.getenv("CCDB_CODEX_COMMAND") or "codex").strip())
    if claude is None and codex is None:
        return None
    settings = getattr(api_server.components, "backend_settings", None)

    async def current_backend() -> str:
        return str(await settings.current_backend()) if settings is not None else "claude"

    return BackendAsk(
        current_backend,
        claude_command=claude,
        codex_command=codex,
        claude_model=claude_model,
        codex_model=(os.getenv("CCDB_CONSOLE_TRIAGE_CODEX_MODEL") or "").strip() or None,
    )


def _oidc_client(config: ConsoleAuthConfig) -> OidcClient | None:
    if not config.oidc_enabled:
        return None
    issuer = str(config.oidc_issuer)
    return OidcClient(
        OidcConfig(
            issuer=issuer,
            client_id=str(config.oidc_client_id),
            client_secret=config.oidc_client_secret,
            redirect_uri=config.oidc_redirect_uri,
            allowed_emails=config.allowed_emails,
            name=config.oidc_name or provider_name(issuer),
            trust_unverified_email=config.oidc_trust_unverified_email,
        )
    )


__all__ = ["ConsoleServer", "maybe_start_console", "thread_item_id"]
