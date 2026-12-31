"""No finished turn leaves a conversation without a next step (#2789, ADR-0059).

Real turn code, real control plane, real Console storage; only the agent is scripted.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord import live_runs, question_nudge, resumption, turn_settlement
from claude_discord.cogs._run_helper import run_claude_with_config
from claude_discord.cogs.run_config import RunReport
from claude_discord.console.board import build_board
from claude_discord.console.conversations import ConversationRepository
from claude_discord.console.host import ConsoleSessionHost
from claude_discord.console.surface import ConsoleFrontend, apply_outcome
from claude_discord.console.work_repo import WorkItemRepository, thread_item_id
from claude_discord.database.decision_repo import DecisionRequestRepository
from claude_discord.database.frontend_thread_repo import FrontendThreadRepository
from claude_discord.database.lineage_repo import ThreadLineageRepository
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.database.repository import SessionRepository
from claude_discord.database.task_repo import TaskRepository
from claude_discord.database.wait_repo import WaitRepository
from claude_discord.decision_accept import Fallback
from claude_discord.decision_request import parse_request
from claude_discord.ext.api_server import ApiServer
from claude_discord.server_shutdown import note_stopping
from claude_discord.thread_marker import (
    OUTCOME_ACTION,
    OUTCOME_CANDIDATE,
    OUTCOME_ERROR,
    OUTCOME_REVIEW,
    OUTCOME_WAITING,
    thread_outcome,
)
from claude_discord.waits import WaitSpec
from tests.console_sessions import backend_settings
from tests.scripted_agent import ScriptedAgent


class Relay:
    """A Console deployment with its control plane."""

    def __init__(self, db: str, files) -> None:
        self.db = db
        self.conversations = ConversationRepository(db)
        self.frontend = ConsoleFrontend(
            self.conversations, FrontendThreadRepository(db), files_dir=files
        )
        self.agent = ScriptedAgent()
        self.host = ConsoleSessionHost(
            frontend=self.frontend,
            session_repo=SessionRepository(db),
            backend_factory=MagicMock(),
            backend_settings=backend_settings(),
            run_session=lambda config: run_claude_with_config(replace(config, runner=self.agent)),
        )
        self.bot = SimpleNamespace(
            headless=True,
            cogs={},
            console_sessions=self.host,
            get_channel=lambda _: None,
            fetch_channel=AsyncMock(side_effect=LookupError("no Discord here")),
        )
        self.work = WorkItemRepository(db)
        self.tasks = TaskRepository(db)
        self.waits = WaitRepository(db)
        self.lineage = ThreadLineageRepository(db)
        self.decisions = DecisionRequestRepository(db)
        self.standing: dict[int, str] = {}

    async def start(self) -> None:
        for repo in (self.conversations, self.work, self.tasks):
            await repo.init_db()
        notifications = NotificationRepository(self.db)
        await notifications.init_db()
        self.api = ApiServer(
            repo=notifications,
            bot=self.bot,
            port=0,
            task_repo=self.tasks,
            lineage_repo=self.lineage,
            decision_repo=self.decisions,
        )
        self.api.wait_repo = self.waits
        self.api.console_conversations = self.conversations
        self.api._console = SimpleNamespace(
            work_repo=self.work, _standing_keys=AsyncMock(return_value=self.standing)
        )

    async def open(self, name: str = "Plan the release") -> int:
        surface = await self.frontend.open(external_id=f"t:{time.monotonic_ns()}", title=name)
        return surface.thread_key

    async def turn(self, key: int, agent: ScriptedAgent, **config) -> None:
        surface = await self.frontend.resolve_surface(key)
        await agent.turn(surface, **config)

    async def outcome(self, key: int) -> str | None:
        conversation = await self.conversations.get(key)
        assert conversation is not None
        return thread_outcome(conversation.name)

    async def cards(self, key: int):
        return [r for r in await self.decisions.list_open() if r.thread_id == key]

    def marks(self, key: int, outcome: str):
        """The agent marks its own conversation, as its curl does."""

        async def step() -> None:
            await self.api._apply_thread_outcome(key, outcome)
            question_nudge.note_marked(key)

        return step

    async def schedule(self, key: int, *, enabled: bool = True) -> float:
        at = time.time() + 86400
        task = await self.tasks.create(
            f"task-{key}", "look again", 86400, "console", thread_id=key, next_run_at=at
        )
        if not enabled:
            await self.tasks.set_enabled(task, enabled=False)
        return at

    async def wait(self, key: int) -> None:
        await self.waits.create(
            WaitSpec(
                thread_id=key,
                argv=("gh", "pr", "checks", "1"),
                pending_exit_codes=(8,),
                done_values=(),
                interval_seconds=30,
                timeout_seconds=600,
                label="checks",
                note=None,
                cwd=None,
            ),
            now=time.time(),
        )

    async def child(self, parent: int, *, reports: bool = True) -> int:
        key = await self.open("child")
        await self.lineage.record(key, parent, "F")
        await self.lineage.set_notify_parent(key, reports)
        return key

    async def drain(self) -> None:
        while self.host._tasks:
            await asyncio.gather(*self.host._tasks)
            await asyncio.sleep(0)


@pytest.fixture
async def relay(api_db_path: str, tmp_path) -> AsyncIterator[Relay]:
    made = Relay(api_db_path, tmp_path / "files")
    await made.start()
    question_nudge._marked_at.clear()
    yield made
    question_nudge._marked_at.clear()


def follow_ups(agent: ScriptedAgent) -> int:
    return sum(turn_settlement.NEXT_STEP_HEADER in prompt for prompt in agent.prompts)


# --- the one follow-up, then the card ---------------------------------------------------


async def test_an_undecided_turn_is_asked_once_and_then_becomes_a_card(relay: Relay) -> None:
    key = await relay.open()
    agent = ScriptedAgent()
    await relay.turn(key, agent)

    assert len(agent.prompts) == 2, "one follow-up, never a loop"
    assert follow_ups(agent) == 1
    assert await relay.outcome(key) == OUTCOME_WAITING, "never completed by the relay"
    [card] = await relay.cards(key)
    assert "Plan the release" in card.title
    assert len(card.options) == 2


async def test_a_follow_up_that_decides_sends_no_card(relay: Relay) -> None:
    key = await relay.open()
    agent = ScriptedAgent(None, relay.marks(key, OUTCOME_CANDIDATE))
    await relay.turn(key, agent)

    assert len(agent.prompts) == 2
    assert await relay.outcome(key) == OUTCOME_CANDIDATE
    assert await relay.cards(key) == []


@pytest.mark.parametrize(
    "outcome", [OUTCOME_CANDIDATE, OUTCOME_WAITING, OUTCOME_REVIEW, OUTCOME_ACTION]
)
async def test_a_turn_that_said_what_is_next_costs_nothing_more(relay: Relay, outcome) -> None:
    key = await relay.open()
    agent = ScriptedAgent(relay.marks(key, outcome))
    await relay.turn(key, agent)
    assert len(agent.prompts) == 1
    assert await relay.outcome(key) == outcome


async def test_a_question_and_a_missing_next_step_share_one_follow_up(relay: Relay) -> None:
    key = await relay.open()
    agent = ScriptedAgent(text="Shall I merge it?")
    await relay.turn(key, agent)
    assert len(agent.prompts) == 2
    assert question_nudge.NUDGE_HEADER in agent.prompts[1]
    assert "/candidate" in agent.prompts[1], "the single follow-up also offers the other states"
    assert await relay.outcome(key) == OUTCOME_WAITING
    assert len(await relay.cards(key)) == 1


async def test_without_a_way_to_reach_the_relay_the_person_is_asked_directly(relay: Relay) -> None:
    key = await relay.open()
    agent = ScriptedAgent()
    agent.api_port = None
    await relay.turn(key, agent)
    assert len(agent.prompts) == 1
    assert len(await relay.cards(key)) == 1


async def test_it_can_be_switched_off(relay: Relay, monkeypatch) -> None:
    monkeypatch.setenv(turn_settlement.ENV_VAR, "0")
    key = await relay.open()
    agent = ScriptedAgent()
    await relay.turn(key, agent)
    assert len(agent.prompts) == 1
    assert await relay.outcome(key) is None


async def test_a_broken_settler_never_breaks_the_turn(relay: Relay, monkeypatch) -> None:
    monkeypatch.setattr(relay.api.thread_settler, "settled", AsyncMock(side_effect=RuntimeError))
    key = await relay.open()
    agent = ScriptedAgent()
    await relay.turn(key, agent)
    assert len(agent.prompts) == 1


async def test_installing_it_touches_no_conversation_that_already_stopped(relay: Relay) -> None:
    old = await relay.open("Stopped last week")
    await relay.turn(await relay.open(), ScriptedAgent())
    assert await relay.outcome(old) is None
    assert await relay.cards(old) == []


async def test_a_caller_waiting_for_the_reply_gets_that_reply_once(relay: Relay) -> None:
    key = await relay.open()
    sink, report = AsyncMock(), RunReport()
    agent = ScriptedAgent(text="The answer.")
    await relay.turn(key, agent, result_sink=sink, report=report)
    sink.assert_awaited_once_with("The answer.", None)
    assert (report.completed, report.error, report.text) == (True, None, "The answer.")
    assert len(agent.prompts) == 2


# --- decided without asking -------------------------------------------------------------


async def test_a_wait_settles_it(relay: Relay) -> None:
    key = await relay.open()
    agent = ScriptedAgent(lambda: relay.wait(key))
    await relay.turn(key, agent)
    assert len(agent.prompts) == 1
    assert await relay.outcome(key) is None


async def test_an_enabled_task_settles_it_and_a_paused_one_does_not(relay: Relay) -> None:
    key, paused = await relay.open(), await relay.open()
    await relay.schedule(key)
    await relay.schedule(paused, enabled=False)
    on, off = ScriptedAgent(), ScriptedAgent()
    await relay.turn(key, on)
    await relay.turn(paused, off)
    assert len(on.prompts) == 1
    assert len(off.prompts) == 2


async def test_a_child_that_will_report_settles_its_parent(relay: Relay) -> None:
    parent = await relay.open()
    child = await relay.child(parent)
    await relay.api._apply_thread_outcome(child, OUTCOME_WAITING)
    agent = ScriptedAgent()
    await relay.turn(parent, agent)
    assert len(agent.prompts) == 1


@pytest.mark.parametrize("case", ["finished", "idle", "silent"])
async def test_a_child_nobody_will_hear_from_does_not(relay: Relay, case: str) -> None:
    parent = await relay.open()
    child = await relay.child(parent, reports=case != "silent")
    outcome = {"finished": OUTCOME_CANDIDATE, "silent": OUTCOME_WAITING}.get(case)
    if outcome:
        await relay.api._apply_thread_outcome(child, outcome)
    agent = ScriptedAgent()
    await relay.turn(parent, agent)
    assert len(agent.prompts) == 2


async def test_a_message_already_queued_is_the_next_step(relay: Relay) -> None:
    key = await relay.open()
    with live_runs.queued(key):
        agent = ScriptedAgent()
        await relay.turn(key, agent)
    assert len(agent.prompts) == 1
    assert await relay.cards(key) == []


@pytest.mark.parametrize("field", ["snoozed_until", "pinned_at", "paused_at"])
async def test_what_a_person_parked_or_keeps_is_left_alone(relay: Relay, field: str) -> None:
    key = await relay.open()
    item = SimpleNamespace(snoozed_until=None, pinned_at=None, paused_at=None)
    setattr(item, field, "2099-01-01T00:00:00Z")
    relay.api._console.work_repo = SimpleNamespace(
        get=AsyncMock(side_effect=lambda i: item if i == thread_item_id(key) else None)
    )
    agent = ScriptedAgent()
    await relay.turn(key, agent)
    assert len(agent.prompts) == 1
    assert await relay.outcome(key) is None


async def test_a_snooze_that_is_over_no_longer_parks_it(relay: Relay) -> None:
    key = await relay.open()
    await relay.work.update(thread_item_id(key), {"snoozed_until": "2020-01-01T00:00:00Z"})
    agent = ScriptedAgent()
    await relay.turn(key, agent)
    assert len(agent.prompts) == 2


async def test_standing_threads_and_goal_sessions_are_left_alone(relay: Relay, monkeypatch) -> None:
    feed, goal = await relay.open("Notifications"), await relay.open("Goals")
    relay.standing[feed] = "notifications"
    monkeypatch.setattr(relay.api, "_is_goal_session", AsyncMock(side_effect=lambda k: k == goal))
    for key in (feed, goal):
        agent = ScriptedAgent()
        await relay.turn(key, agent)
        assert len(agent.prompts) == 1
        assert await relay.outcome(key) is None


# --- stopped, broken off, never started -------------------------------------------------


async def test_a_stopped_turn_becomes_a_card_without_waking_the_agent(relay: Relay) -> None:
    key = await relay.open()
    agent = ScriptedAgent()
    agent.steps = [agent.interrupt]
    report = RunReport()
    await relay.turn(key, agent, report=report)
    assert len(agent.prompts) == 1, "asking would restart what a person just stopped"
    assert await relay.outcome(key) == OUTCOME_WAITING
    [card] = await relay.cards(key)
    assert "stopped" in card.context
    assert report.interrupted and report.error is None


async def test_a_turn_that_broke_off_is_an_error(relay: Relay) -> None:
    key = await relay.open()
    sink, report = AsyncMock(), RunReport()
    await relay.turn(key, ScriptedAgent(result=False), result_sink=sink, report=report)
    assert await relay.outcome(key) == OUTCOME_ERROR
    assert report.error == turn_settlement.BROKE_OFF
    assert report.completed is False
    sink.assert_awaited_once_with("", turn_settlement.BROKE_OFF)
    history = [m.content for m in await relay.conversations.history(key, 20)]
    assert any("broke off" in text for text in history)


async def test_a_turn_ended_by_the_relays_own_shutdown_is_not(relay: Relay) -> None:
    key = await relay.open()
    note_stopping()
    await relay.turn(key, ScriptedAgent(result=False))
    assert await relay.outcome(key) is None, "it resumes after the restart"


async def test_the_next_good_turn_clears_the_error(relay: Relay) -> None:
    key = await relay.open()
    await relay.turn(key, ScriptedAgent(result=False))
    await relay.schedule(key)
    await relay.turn(key, ScriptedAgent())
    assert await relay.outcome(key) is None


async def test_a_conversation_opened_without_its_agent_asks_whether_to_start(relay: Relay) -> None:
    response = await relay.api.spawn_from_data(
        {"prompt": "Tidy the backlog", "thread_name": "Backlog", "auto_start": False}
    )
    assert response.status == 201
    [conversation] = await relay.conversations.list_all()
    assert thread_outcome(conversation.name) == OUTCOME_WAITING
    [card] = await relay.cards(conversation.thread_key)
    assert card.options[0]["label"] == "Start"


async def test_a_restart_called_off_leaves_no_thread_behind(relay: Relay) -> None:
    key, settled = await relay.open(), await relay.open()
    await relay.wait(settled)
    await turn_settlement.settle_left([key, settled])
    assert await relay.outcome(key) == OUTCOME_WAITING
    assert await relay.outcome(settled) is None


# --- markers through turns no person started --------------------------------------------


@pytest.mark.parametrize("author", ["wait", "thread 12", "restart"])
@pytest.mark.parametrize("outcome", [OUTCOME_CANDIDATE, OUTCOME_WAITING, OUTCOME_ACTION])
async def test_an_automatic_turn_keeps_the_marker(relay: Relay, author, outcome) -> None:
    key = await relay.open()
    await apply_outcome(relay.conversations, key, outcome)
    await relay.host.inject(key, "the result", author=author, interrupt=False)
    await relay.drain()
    assert len(relay.agent.prompts) == 1
    assert await relay.outcome(key) == outcome


async def test_a_persons_reply_still_clears_it(relay: Relay) -> None:
    key = await relay.open()
    await apply_outcome(relay.conversations, key, OUTCOME_CANDIDATE)
    seen: list[str | None] = []

    async def look() -> None:
        seen.append(await relay.outcome(key))

    relay.agent.steps = [look]
    await relay.host.reply(key, "one more thing", "owner")
    await relay.drain()
    assert seen == [None]


async def test_an_automatic_turn_can_replace_the_marker(relay: Relay) -> None:
    key = await relay.open()
    await apply_outcome(relay.conversations, key, OUTCOME_CANDIDATE)
    relay.agent = ScriptedAgent(result=False)
    await relay.host.inject(key, "the result", author="wait", interrupt=False)
    await relay.drain()
    assert await relay.outcome(key) == OUTCOME_ERROR


async def test_new_work_takes_the_candidate_off(relay: Relay) -> None:
    done, asking = await relay.open(), await relay.open()
    await apply_outcome(relay.conversations, done, OUTCOME_CANDIDATE)
    await apply_outcome(relay.conversations, asking, OUTCOME_WAITING)
    for key in (done, asking):
        await relay.api.thread_settler.work_continues(key)
    assert await relay.outcome(done) is None
    assert await relay.outcome(asking) == OUTCOME_WAITING, "a question stays asked"


async def test_registering_a_wait_takes_the_candidate_off(relay: Relay) -> None:
    key = await relay.open()
    await apply_outcome(relay.conversations, key, OUTCOME_CANDIDATE)
    body = {"thread_id": key, "argv": ["gh", "pr", "checks", "1"], "pending_exit_codes": [8]}
    async with TestClient(TestServer(relay.api.app)) as client:
        assert (await client.post("/api/waits", json=body)).status == 201
        assert await relay.outcome(key) is None
        # The same wait again is no new work.
        await apply_outcome(relay.conversations, key, OUTCOME_CANDIDATE)
        assert (await client.post("/api/waits", json=body)).status == 200
    assert await relay.outcome(key) == OUTCOME_CANDIDATE


async def test_an_automatic_turn_cancels_a_completion_scheduled_before_it(relay: Relay) -> None:
    key = await relay.open()
    await apply_outcome(relay.conversations, key, OUTCOME_CANDIDATE)
    pending = asyncio.create_task(asyncio.sleep(60))
    relay.api.auto_completer._pending[key] = pending
    await relay.host.inject(key, "more work", author="thread 12", interrupt=False)
    await relay.drain()
    assert pending.cancelled()
    assert await relay.outcome(key) == OUTCOME_CANDIDATE


async def test_a_message_that_interrupts_is_the_next_step_of_the_stopped_turn(relay: Relay) -> None:
    key = await relay.open()
    started = asyncio.Event()
    agent = relay.agent = ScriptedAgent()

    async def work() -> None:
        started.set()
        while not agent.interrupt_requested:
            await asyncio.sleep(0)

    agent.steps = [work, relay.marks(key, OUTCOME_CANDIDATE)]
    await relay.host.inject(key, "first", author="wait", interrupt=False)
    await started.wait()

    async def stop(_: int) -> bool:
        await agent.interrupt()
        await asyncio.sleep(0.05)  # the stopped turn ends before the message is queued
        agent.interrupt_requested = False
        return True

    relay.frontend.live.stop = stop
    await relay.host.inject(key, "second", author="thread 12", interrupt=True)
    await relay.drain()
    assert await relay.cards(key) == [], "no card about work the message goes on with"


# --- the board --------------------------------------------------------------------------


async def _board(relay: Relay, running: set[int] | None = None) -> dict[int, dict]:
    from claude_discord.console.server import ConsoleServer

    items = build_board(
        threads=ConsoleServer._conversation_threads(await relay.conversations.list_all(), {}),
        overlays=await relay.work.list_all(),
        lineage={},
        running=running or set(),
        waiting=await resumption.own_resumes(wait_repo=relay.waits, task_repo=relay.tasks),
        reports=await resumption.reporting_links(relay.lineage),
    )
    return {int(i["thread_id"]): i for i in items}


async def test_the_board_says_why_and_when_a_thread_resumes(relay: Relay) -> None:
    waiting, scheduled, held, parent, stopped = [await relay.open() for _ in range(5)]
    await relay.wait(waiting)
    at = await relay.schedule(scheduled)
    resumption.hold_until_restart(held)
    middle = await relay.child(parent)
    leaf = await relay.child(middle)

    board = await _board(relay, running={leaf})
    assert board[waiting]["resume"] == {"by": "wait", "at": None}
    assert board[scheduled]["resume"]["by"] == "schedule"
    from datetime import datetime

    shown = datetime.fromisoformat(board[scheduled]["resume"]["at"]).timestamp()
    assert abs(shown - at) < 2
    assert board[held]["resume"] == {"by": "restart", "at": None}
    assert board[parent]["resume"] == board[middle]["resume"] == {"by": "child", "at": None}
    for key in (waiting, scheduled, held, parent, middle):
        assert board[key]["awaiting_job"] is True
        assert board[key]["bucket"] == "ai"
    assert (board[stopped]["bucket"], board[stopped]["resume"]) == ("idle", None)


async def test_a_snooze_goes_before_a_schedule(relay: Relay) -> None:
    key = await relay.open()
    await relay.schedule(key)
    await relay.work.update(thread_item_id(key), {"snoozed_until": "2099-01-01T00:00:00Z"})
    assert (await _board(relay))[key]["bucket"] == "snoozed"


# --- the relay's own card ---------------------------------------------------------------


@pytest.mark.parametrize("name", ["", "x", "計画を立てる", "A plan " * 40])
@pytest.mark.parametrize(
    "reason",
    [
        turn_settlement.REASON_UNDECIDED,
        turn_settlement.REASON_STOPPED,
        turn_settlement.REASON_NOT_STARTED,
    ],
)
def test_the_card_passes_the_check_agents_cards_pass(name: str, reason: str) -> None:
    card = turn_settlement.next_step_card(reason, Fallback(name, "last words " * 500))
    parse_request(
        {
            "title": card.title,
            "context": card.context,
            "options": [{"label": o.label, "effect": o.effect} for o in card.options],
            "deadline": card.deadline,
            "detail": card.detail,
        },
        kind="waiting",
    )


def test_the_follow_up_reads_as_automatic_in_the_console() -> None:
    from claude_discord.console.messages import _AUTOMATIC_PROMPT

    prompt = turn_settlement.build_next_step_prompt(waits_available=True)
    assert _AUTOMATIC_PROMPT.match(prompt)
    assert "/api/waits" in prompt
    assert "/api/waits" not in turn_settlement.build_next_step_prompt(waits_available=False)
