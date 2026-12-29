"""Whether a conversation is anonymized, and why (ADR-0056, issue #2593).

The anonymizing itself lives in ``claude_code_core/privacy``; this module only decides the
value that is passed to it. Every frontend and every model call the relay makes asks here.

What decides, strongest first:

1. **The conversation's own settled value.** A person's choice, or On from any source. On is
   kept once a turn has run with it: text already in the conversation does not become public
   because the conversation moved to another context.
2. **Where the text comes from.** A child of an anonymized conversation, and a conversation
   that resumes or forks an anonymized session, carry that text, so they are On.
3. **The Workspace entry**, when a person or the session's own records decided it: the nearest
   project or context with a choice, else the global default.
4. **A guess, or nothing.** A guessed entry can only turn the mode on. While any context is On
   and the entry is not known, a new conversation counts as On (``unplaced``), because the cost
   of a wrong On is a restricted turn and the cost of a wrong Off is a real name that has left.
   A conversation that was already under way is left as it was.

A model call made by the relay itself runs inside :func:`deciding`. A call nobody decided for
is treated as On while the mode is in use anywhere (:func:`own_call`), so a new call site
that forgets to say what it is about fails closed.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Iterator
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    asynccontextmanager,
    contextmanager,
)
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import aiosqlite

from claude_code_core import sqlite_pool

from .database.anonymize_repo import AnonymizeRepository, ItemValue
from .database.settings_repo import SettingsRepository

logger = logging.getLogger(__name__)

#: The title a refused turn is posted under. Nothing ran, so it is no answer of the agent.
REFUSAL_TITLE = "Anonymization"

SOURCE_PERSON = "person"
SOURCE_SCOPE = "scope"
SOURCE_GUESS = "guess"
SOURCE_DEFAULT = "default"
SOURCE_UNPLACED = "unplaced"
SOURCE_PARENT = "parent"
SOURCE_RELAY = "relay"
SOURCE_SESSION = "session"
SOURCE_TASK = "task"

DEFAULT_KEY = "anonymize.default"
UNPLACED_KEY = "anonymize.unplaced"
TASK_PREFIX = "anonymize.task."

#: What an entry nobody knows yet counts as: On while any context is On, or the default.
UNPLACED_PROTECT = "protect"
UNPLACED_DEFAULT = "default"
UNPLACED_MODES = (UNPLACED_PROTECT, UNPLACED_DEFAULT)

#: Workspace bindings that were decided rather than guessed (``work_repo.WORKSPACE_SOURCES``).
_DECIDED = ("pinned", "recorded")
#: How far a decision follows parents and shared sessions; only stops a runaway recursion.
_MAX_DEPTH = 200


class AnonymizeError(ValueError):
    """A change this policy refuses."""


@dataclass(frozen=True)
class Decision:
    """The effective value for one conversation and where it comes from."""

    on: bool
    source: str
    path: str | None = None
    #: On, but text was sent before it was turned on; that cannot be undone.
    late: bool = False
    #: Decided by a person or by records, not guessed; only such an Off reaches a child.
    firm: bool = False
    #: Which alias table to use when it is on (``anonymize_namespace``).
    namespace: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"on": self.on, "source": self.source, "path": self.path, "late": self.late}


@dataclass(frozen=True)
class Placement:
    """The Workspace entry of a conversation, as far as it is known."""

    path: str | None = None
    source: str | None = None

    @property
    def decided(self) -> bool:
        return self.source in _DECIDED


@dataclass(frozen=True)
class _State:
    default: bool
    unplaced: str
    scopes: dict[str, bool]
    items: dict[str, ItemValue]


@dataclass
class _Search:
    """What one decision has found out so far about the conversations its text can come from.

    Many paths can lead to the same conversation (each one holding a session leads to all the
    others), so its answer is kept and not worked out again for every path.

    An "Off" found while a conversation further up was still open may be incomplete, and is
    kept all the same: an On that reaches one of the open conversations ends the whole search
    with On, so nothing reads the incomplete answer afterwards.
    """

    #: None while the conversation is still being decided; that is where a circle ends.
    answers: dict[str, Decision | None] = field(default_factory=dict)
    guesses: dict[str, str | None] = field(default_factory=dict)

    @property
    def depth(self) -> int:
        return sum(answer is None for answer in self.answers.values())


#: Guess the entry of a working directory; None when it says nothing.
GuessDirectory = Callable[[str], Awaitable[str | None]]


def item_key(thread_id: int) -> str:
    """The Console item id of a conversation (``work_repo.thread_item_id``)."""
    return f"t{int(thread_id)}"


def clean_path(path: object) -> str:
    text = path.strip().strip("/") if isinstance(path, str) else ""
    if not text or len(text) > 1000 or ".." in text.split("/"):
        raise AnonymizeError("path must name a context or project")
    return text


class AnonymizePolicy:
    """Reads and writes the choices, and decides the value of a conversation."""

    def __init__(self, db_path: str, *, guess_directory: GuessDirectory | None = None) -> None:
        self.repo = AnonymizeRepository(db_path)
        self.settings = SettingsRepository(db_path)
        self._db_path = db_path
        self._guess = guess_directory
        self._state: _State | None = None
        self._loading = asyncio.Lock()

    async def init_db(self) -> None:
        await self.repo.init_db()

    # -- stored choices ----------------------------------------------------
    async def state(self) -> _State:
        """The stored choices. This process is their only writer, so they are read once."""
        if self._state is None:
            async with self._loading:
                if self._state is None:
                    unplaced = await self.settings.get(UNPLACED_KEY)
                    self._state = _State(
                        default=await self.settings.get(DEFAULT_KEY) == "on",
                        unplaced=unplaced if unplaced in UNPLACED_MODES else UNPLACED_PROTECT,
                        scopes=await self.repo.scopes(),
                        items=await self.repo.items(),
                    )
        return self._state

    async def _change(self, write: Awaitable[Any]) -> None:
        """Make *write* and forget what was read, with no read in between: a read that started
        before the write would otherwise keep the old choices in memory."""
        async with self._loading:
            try:
                await write
            finally:
                self._state = None

    async def set_default(self, on: bool) -> None:
        await self._change(self.settings.set(DEFAULT_KEY, "on" if on else "off"))

    async def set_unplaced(self, mode: str) -> None:
        if mode not in UNPLACED_MODES:
            raise AnonymizeError(f"unplaced must be one of {', '.join(UNPLACED_MODES)}")
        await self._change(self.settings.set(UNPLACED_KEY, mode))

    async def set_scope(self, path: object, value: bool | None, who: str) -> None:
        await self._change(self.repo.set_scope(clean_path(path), value, who))

    async def choose(self, item_id: str, on: bool, who: str) -> Decision:
        """A person's choice for one conversation; the only way a protected one turns off."""
        thread_id = thread_of(item_id)
        before = (await self.state()).items.get(item_id)
        late = False
        if on:
            was_on = before is not None and before.on
            late = before.late if was_on and before else await self._has_session(thread_id)
        await self._store(item_id, ItemValue(on, SOURCE_PERSON, None, late), who)
        logger.info("anonymize: a person turned %s %s", item_id, "on" if on else "off")
        return Decision(on, SOURCE_PERSON, None, late)

    async def _store(self, item_id: str, value: ItemValue, who: str = "") -> None:
        await self._change(self.repo.set_item(item_id, value, who))

    async def set_task(self, name: str, on: bool) -> None:
        """Remember that a scheduled task's conversations are anonymized."""
        if on:
            await self.settings.set(f"{TASK_PREFIX}{name}", "on")
        else:
            await self.settings.delete(f"{TASK_PREFIX}{name}")

    async def task_on(self, name: str) -> bool:
        return await self.settings.get(f"{TASK_PREFIX}{name}") == "on"

    # -- deciding ----------------------------------------------------------
    @staticmethod
    def _nearest(state: _State, path: str) -> tuple[bool, str] | None:
        """The choice of the nearest entry at or above *path*."""
        parts = path.split("/")
        for end in range(len(parts), 0, -1):
            candidate = "/".join(parts[:end])
            if candidate in state.scopes:
                return state.scopes[candidate], candidate
        return None

    async def for_path(self, path: str | None, source: str | None = "pinned") -> Decision:
        """What a new conversation filed under *path* would be."""
        return self._placed(await self.state(), Placement(path, source))

    def _placed(self, state: _State, placement: Placement) -> Decision:
        chosen = self._nearest(state, placement.path) if placement.path else None
        if placement.decided:
            if chosen is not None:
                return Decision(chosen[0], SOURCE_SCOPE, chosen[1], firm=True)
            return Decision(state.default, SOURCE_DEFAULT, firm=True)
        if chosen is not None and chosen[0]:
            return Decision(True, SOURCE_GUESS, chosen[1])
        if state.unplaced == UNPLACED_PROTECT and any(state.scopes.values()):
            return Decision(True, SOURCE_UNPLACED)
        return Decision(state.default, SOURCE_DEFAULT)

    async def for_item(
        self,
        item_id: str,
        *,
        placement: Placement | None = None,
        working_dir: str | None = None,
        session_id: str | None = None,
    ) -> Decision:
        """The effective value of a conversation or capture; nothing is stored."""
        return await self._decide(
            item_id,
            _Search(),
            placement=placement,
            working_dir=working_dir,
            session_id=session_id,
        )

    async def for_thread(self, thread_id: int, **known: Any) -> Decision:
        return await self.for_item(item_key(thread_id), **known)

    async def _related(self, item_id: str, search: _Search) -> Decision | None:
        """The value of a conversation this one's text can come from; None inside a circle."""
        if item_id in search.answers:
            return search.answers[item_id]
        if search.depth >= _MAX_DEPTH:
            logger.warning("anonymize: stopped looking for related conversations at %s", item_id)
            return None
        return await self._decide(item_id, search)

    async def _decide(
        self,
        item_id: str,
        search: _Search,
        *,
        placement: Placement | None = None,
        working_dir: str | None = None,
        session_id: str | None = None,
    ) -> Decision:
        search.answers[item_id] = None
        answer = await self._work_out(item_id, search, placement, working_dir, session_id)
        search.answers[item_id] = answer
        return answer

    async def _work_out(
        self,
        item_id: str,
        search: _Search,
        placement: Placement | None,
        working_dir: str | None,
        session_id: str | None,
    ) -> Decision:
        state = await self.state()
        settled = state.items.get(item_id)
        if settled is not None:
            namespace = settled.namespace
            # Nobody asks for the table of a related conversation that is off, and looking for it
            # would leave answers in *search* without an On ending it (see _Search).
            if not namespace and (settled.on or len(search.answers) == 1):
                namespace = await self._first_namespace(item_id, working_dir, session_id, search)
            return Decision(
                settled.on,
                settled.source,
                settled.path,
                settled.late,
                firm=True,
                namespace=namespace,
            )
        thread_id = thread_of(item_id)
        stored_session, stored_dir = await self._session(thread_id)
        late = stored_session is not None
        for candidate in sorted({s for s in (session_id, stored_session) if s}):
            ran = await self.repo.session(candidate)
            if ran is not None:
                return Decision(True, SOURCE_SESSION, namespace=ran[0] or item_id)
            for owner in await self._session_owners(candidate):
                held = await self._related(owner, search)
                if held is not None and held.on:
                    return Decision(True, SOURCE_SESSION, namespace=held.namespace)
        row_placement, parents = await self._row(item_id, thread_id)
        parent_off: Decision | None = None
        for parent in parents:
            above = await self._related(parent, search)
            if above is None:
                continue
            if above.on and (above.firm or above.source != SOURCE_UNPLACED):
                return Decision(True, SOURCE_PARENT, above.path, late, namespace=above.namespace)
            if above.firm and not above.on:
                parent_off = above
        placement = placement or row_placement
        if state.default or any(state.scopes.values()):
            # A guess can only turn the mode on, so it is not needed while nothing is on.
            placement = await self._guessed(placement, working_dir or stored_dir, search)
        found = self._placed(state, placement)
        if parent_off is not None and found.source == SOURCE_UNPLACED:
            # Its text comes from a conversation known not to be protected.
            return Decision(False, SOURCE_PARENT, parent_off.path, firm=True)
        if late and found.source == SOURCE_UNPLACED:
            # It started before anybody asked, and nothing says it belongs to a protected
            # context: turning on one context must not stop every conversation under way.
            found = Decision(state.default, SOURCE_DEFAULT)
        if not found.on:
            return found
        return replace(found, late=late, namespace=placement.path or item_id)

    async def _guessed(
        self, placement: Placement, folder: str | None, search: _Search
    ) -> Placement:
        """*placement*, or a guess from the working directory when nothing is known."""
        if placement.path or placement.decided or not folder or self._guess is None:
            return placement
        if folder not in search.guesses:
            search.guesses[folder] = await self._guess(folder)
        guess = search.guesses[folder]
        return Placement(guess, "heuristic" if guess else None)

    async def _first_namespace(
        self,
        item_id: str,
        working_dir: str | None,
        session_id: str | None,
        search: _Search,
    ) -> str:
        """The alias table of a conversation that has none yet.

        The one its text already uses (the session it resumes, its parent), else its entry's,
        else its own.

        The entry itself and not the context that decided: one context can hold the projects
        of several customers, whose names must not share a table.
        """
        thread_id = thread_of(item_id)
        stored_session, stored_dir = await self._session(thread_id)
        for candidate in sorted({s for s in (session_id, stored_session) if s}):
            ran = await self.repo.session(candidate)
            if ran is not None and ran[0]:
                return ran[0]
        placement, parents = await self._row(item_id, thread_id)
        for parent in parents:
            above = await self._related(parent, search)
            if above is not None and above.on and above.namespace:
                return above.namespace
        placement = await self._guessed(placement, working_dir or stored_dir, search)
        return placement.path or item_id

    async def start_turn(
        self, thread_id: int, *, working_dir: str | None = None, session_id: str | None = None
    ) -> Decision:
        """Decide for a turn that is about to run, and keep On for the rest of the conversation."""
        item_id = item_key(thread_id)
        decision = await self.for_item(item_id, working_dir=working_dir, session_id=session_id)
        if decision.on:
            if item_id not in (await self.state()).items:
                await self._store(
                    item_id, ItemValue(True, decision.source, decision.path, decision.late)
                )
            if decision.namespace and (await self.state()).items[item_id].namespace is None:
                # Fixed from here on: another table could not restore the aliases already used.
                await self._change(self.repo.set_namespace(item_id, decision.namespace))
            if session_id:
                await self.repo.note_session(session_id, decision.namespace)
        return decision

    async def note_session(self, session_id: str | None, namespace: str | None) -> None:
        """Remember a session that ran anonymized, so its forks are recognised."""
        if session_id:
            await self.repo.note_session(session_id, namespace)

    async def protect(self, thread_id: int, source: str, namespace: str | None = None) -> None:
        """Turn a conversation on because of the text it is about to receive.

        *namespace* is the alias table to use when it has none yet (a child uses its parent's).
        """
        item_id = item_key(thread_id)
        settled = (await self.state()).items.get(item_id)
        if settled is not None and settled.on:
            return
        late = await self._has_session(thread_id)
        await self._store(item_id, ItemValue(True, source, None, late))
        if namespace:
            await self._change(self.repo.set_namespace(item_id, namespace))
        logger.info("anonymize: %s turned on (%s)", item_id, source)

    async def carry(self, from_thread: int, to_thread: int, source: str = SOURCE_RELAY) -> None:
        """Text moves from one conversation into another: the value moves with it."""
        sender = await self.for_thread(from_thread)
        if sender.on:
            shared = sender.namespace if source == SOURCE_PARENT else None
            await self.protect(to_thread, source, shared)

    async def adopt_capture(self, capture_id: str, thread_id: int, decision: Decision) -> None:
        """Move the value of a capture to the conversation it started."""
        chosen = (await self.state()).items.get(capture_id)
        if chosen is None and not decision.on:
            return
        value = chosen or ItemValue(True, decision.source, decision.path)
        await self._store(item_key(thread_id), value)

    async def protected_threads(self) -> frozenset[int]:
        """Conversations settled as On."""
        ids = (thread_of(k) for k, v in (await self.state()).items.items() if v.on)
        return frozenset(i for i in ids if i is not None)

    async def in_use(self) -> bool:
        """Whether anything at all is anonymized in this deployment."""
        state = await self.state()
        return (
            state.default
            or any(state.scopes.values())
            or any(value.on for value in state.items.values())
        )

    async def mentions_protected(self, paths: Iterable[str]) -> bool:
        """Whether a list of Workspace entries names one that is On."""
        state = await self.state()
        return any((self._nearest(state, path) or (state.default, ""))[0] for path in paths)

    # -- what the relay already knows about a conversation -------------------
    async def _session(self, thread_id: int | None) -> tuple[str | None, str | None]:
        if thread_id is None:
            return None, None
        row = await self._optional(
            "SELECT session_id, working_dir FROM sessions WHERE thread_id = ?", (thread_id,)
        )
        return (row[0], row[1]) if row else (None, None)

    async def folder(self, thread_id: int | None) -> str | None:
        """Where a conversation runs; None before its first turn is stored."""
        return (await self._session(thread_id))[1]

    async def _session_owners(self, session_id: str) -> list[str]:
        """The conversations that hold *session_id* (a fork or resume starts from one)."""
        try:
            rows = await sqlite_pool.fetch_tuples(
                self._db_path, "SELECT thread_id FROM sessions WHERE session_id = ?", (session_id,)
            )
        except aiosqlite.OperationalError as exc:
            if "no such table" in str(exc):
                return []
            raise
        return [item_key(row[0]) for row in rows]

    async def _has_session(self, thread_id: int | None) -> bool:
        return (await self._session(thread_id))[0] is not None

    async def _row(self, item_id: str, thread_id: int | None) -> tuple[Placement, list[str]]:
        """The stored Workspace entry and the parents (Console item, spawn lineage)."""
        row = await self._optional(
            "SELECT workspace_path, workspace_source, parent_id FROM work_items"
            " WHERE id = ? OR thread_id = ? ORDER BY id = ? DESC LIMIT 1",
            (item_id, thread_id if thread_id is not None else -1, item_id),
        )
        parents = [row[2]] if row and row[2] else []
        if thread_id is not None:
            link = await self._optional(
                "SELECT parent_thread_id FROM thread_lineage WHERE thread_id = ?", (thread_id,)
            )
            if link:
                parents.append(item_key(link[0]))
        return Placement(row[0], row[1]) if row else Placement(), parents

    async def _optional(self, sql: str, params: tuple[Any, ...]) -> tuple[Any, ...] | None:
        """One row, or None; a table this deployment never created holds nothing."""
        try:
            return await sqlite_pool.fetch_tuple(self._db_path, sql, params)
        except aiosqlite.OperationalError as exc:
            if "no such table" in str(exc) or "no such column" in str(exc):
                return None
            raise


def thread_of(item_id: str) -> int | None:
    return int(item_id[1:]) if item_id[:1] == "t" and item_id[1:].isdigit() else None


def workspace_guess() -> GuessDirectory:
    """Which entry a working directory belongs to, from the optional Ebi Workspace."""
    from .console.workspace import Workspace

    # A Workspace keeps what it has read of the notes. A new one per call parsed all of them
    # each time, and calls that overlap must not do that side by side: Python runs one at a time.
    kept = Workspace(None)
    one_at_a_time = threading.Lock()

    def look(directory: str) -> str | None:
        nonlocal kept
        found = Workspace.discover()
        with one_at_a_time:
            if found.root != kept.root:
                kept = found
            if kept.root is None:
                return None
            item = {"id": "?", "working_dir": str(Path(directory))}
            return kept.bind_items([item])[0].get("workspace_path")

    async def guess(directory: str) -> str | None:
        return await asyncio.to_thread(look, directory)

    return guess


# -- the process-wide policy ---------------------------------------------------

_policy: AnonymizePolicy | None = None


def configure(policy: AnonymizePolicy | None) -> None:
    """Set the policy every turn and model call asks. Called once from ``setup_bridge()``."""
    global _policy  # noqa: PLW0603
    _policy = policy


def current() -> AnonymizePolicy | None:
    return _policy


@dataclass(frozen=True)
class OwnCall:
    """One of the relay's own model calls: whether it is anonymized, and with which table."""

    on: bool
    namespace: str | None = None
    conversation: str | None = None


#: The table of calls that mix several conversations; no conversation's own table is touched.
SHARED_NAMESPACE = "relay"

#: What was decided for the relay's own model call in progress; None: nobody decided.
_deciding: ContextVar[OwnCall | None] = ContextVar("ccdb_anonymize", default=None)


@contextmanager
def deciding(call: OwnCall | None) -> Iterator[None]:
    """Model calls made inside this block follow *call*."""
    token = _deciding.set(call)
    try:
        yield
    finally:
        _deciding.reset(token)


def undecided() -> AbstractContextManager[None]:
    """Model calls inside this block mix several conversations: On while the mode is in use."""
    return deciding(None)


@asynccontextmanager
async def deciding_for(item: dict[str, Any], *, entries: Iterable[str] = ()) -> AsyncIterator[None]:
    """Model calls inside this block are about board *item*, and may list Workspace *entries*.

    Naming a protected context in a list of choices sends its name just as its text would.
    """
    if _policy is None:
        yield
        return
    item_id = str(item["id"])
    found = await _policy.for_item(item_id, working_dir=item.get("working_dir"))
    on = found.on or await _policy.mentions_protected(entries)
    with deciding(OwnCall(on, found.namespace or item_id, item_id)):
        yield


def deciding_for_thread(
    thread_id: int, working_dir: str | None = None
) -> AbstractAsyncContextManager[None]:
    """:func:`deciding_for` for a conversation known by its thread.

    *working_dir* is where its turns run, for a call made before the first one is stored.
    """
    return deciding_for({"id": item_key(thread_id), "working_dir": working_dir})


async def item_on(item_id: str, placement: Placement | None = None) -> bool:
    """The value for one item; False without a policy (an embedded setup)."""
    return _policy is not None and (await _policy.for_item(item_id, placement=placement)).on


async def carry(from_thread: int | None, to_thread: int, source: str = SOURCE_RELAY) -> None:
    """Text of *from_thread* is about to enter *to_thread*; see ``AnonymizePolicy.carry``."""
    if _policy is not None and from_thread is not None:
        await _policy.carry(from_thread, to_thread, source)


async def hidden_from(thread_id: int) -> frozenset[int]:
    """Conversations whose text must not be broadcast into *thread_id* by the relay."""
    if _policy is None:
        return frozenset()
    protected = await _policy.protected_threads()
    return frozenset() if thread_id in protected else protected


async def own_call() -> OwnCall:
    """How the relay's own model call in progress must be made."""
    if _policy is None:
        return OwnCall(False)
    decided = _deciding.get()
    if decided is not None:
        return decided
    return OwnCall(await _policy.in_use(), SHARED_NAMESPACE)
