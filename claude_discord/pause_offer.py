"""Ask once whether to pause a recurring task that keeps failing (#2861).

When the last few runs of an enabled recurring task all failed, the person gets one card in the
conversation of the latest failed run. Only their tap changes the task: the relay never pauses
one by itself. The relay carries the answer out, so no agent turn starts for it.

Runs that say nothing about the task are left out of the count: one a restart cut off, one
somebody stopped. After asking, the relay stays quiet about that task for a while, and a task
that recovers takes its open card with it.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any

from .database.task_run_repo import STATUS_FAILED, STATUS_SUCCESS, STATUS_WAITING
from .decision_request import DecisionRequestSpec, Option
from .notice_kinds import NoticeConfig

if TYPE_CHECKING:
    from .database.decision_repo import DecisionRequest, DecisionRequestRepository
    from .database.task_repo import TaskRepository

logger = logging.getLogger(__name__)

#: ``origin`` of these cards: the relay itself carries out the answer.
PAUSE_ORIGIN = "schedule-pause"
#: Failed runs in a row before the relay asks.
FAILURES = 3
#: How long the relay does not ask about the same task again.
QUIET_SECONDS = 14 * 86_400
#: Outcomes that tell whether the task works.
_TELLING = (STATUS_SUCCESS, STATUS_WAITING, STATUS_FAILED)
#: The card's buttons, by position.
PAUSE, KEEP = 0, 1

#: Told to the agent when the person added a note to their tap.
PAUSE_DONE_NOTE = (
    "[CARD ANSWERED] The relay asked the person whether to pause this scheduled task, and has"
    " already carried out the choice below. Do not change the schedule again for it. The person"
    " added a note: act on that note only."
)

_NAME_MAX, _PROMPT_MAX, _PROMPT_DETAIL_MAX = 40, 80, 1_000

_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "title": 'Pause "{name}"? It keeps failing',
        "context": "This scheduled task failed {n} times in a row. What it does: {prompt}",
        "pause": "Pause",
        "pause_effect": "Turns the task off. You can turn it on again in Schedules",
        "keep": "Keep running",
        "keep_effect": "Changes nothing. You are not asked about it again for {days} days",
        "deadline": "None. Without an answer it keeps running",
        "about": "A task that runs by itself has failed every time lately:\n\n{prompt}",
        "now": "Each run uses a run slot and fails again.",
        "run": "- {when}: {error} ([open]({link}))",
        "run_plain": "- {when}: {error}",
        "no_reason": "no reason recorded",
    },
    "ja": {
        "title": "失敗が続く定期実行「{name}」を止めるか",
        "context": "{n}回続けて失敗しています。内容: {prompt}",
        "pause": "止める",
        "pause_effect": "この定期実行をオフにする。スケジュール画面でいつでも戻せる",
        "keep": "続ける",
        "keep_effect": "何も変えない。この件は{days}日間聞かない",
        "deadline": "なし。答えなければ動き続ける",
        "about": "自動で動く作業が、最近は毎回失敗しています。\n\n{prompt}",
        "now": "動くたびに実行枠を1つ使い、失敗しています。",
        "run": "- {when}: {error}（[開く]({link})）",
        "run_plain": "- {when}: {error}",
        "no_reason": "理由の記録なし",
    },
}


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def card_key(task_id: int) -> str:
    return f"pause-task:{task_id}"


def task_of(key: str) -> int | None:
    """The task a card's key names."""
    head, _, ident = key.partition(":")
    return int(ident) if head == "pause-task" and ident.isdecimal() else None


def failing_runs(runs: list[dict[str, Any]], after_run: int = 0) -> list[dict[str, Any]]:
    """The latest :data:`FAILURES` telling runs, newest first, if every one of them failed."""
    telling = [r for r in runs if r["status"] in _TELLING and r["id"] > after_run][:FAILURES]
    if len(telling) < FAILURES or any(r["status"] != STATUS_FAILED for r in telling):
        return []
    return telling


def pause_spec(
    task: Mapping[str, Any], failures: list[dict[str, Any]], lang: str
) -> DecisionRequestSpec:
    """The card: which task, what it does, and why each run failed."""
    t = _TEXT.get(lang, _TEXT["en"])

    def line(run: dict[str, Any]) -> str:
        return t["run" if run["thread_id"] else "run_plain"].format(
            when=datetime.fromtimestamp(run["started_at"]).strftime("%Y-%m-%d %H:%M"),
            error=run["error"] or t["no_reason"],
            link=f"/#focus/t{run['thread_id']}",
        )

    prompt = task["prompt"]
    return DecisionRequestSpec(
        kind="waiting",
        key=card_key(task["id"]),
        title=t["title"].format(name=_clip(task["name"], _NAME_MAX)),
        context=t["context"].format(n=len(failures), prompt=_clip(prompt, _PROMPT_MAX)),
        options=(
            Option(t["pause"], t["pause_effect"], recommended=True),
            Option(t["keep"], t["keep_effect"].format(days=QUIET_SECONDS // 86_400)),
        ),
        deadline=t["deadline"],
        detail={
            "about": t["about"].format(prompt=_clip(prompt, _PROMPT_DETAIL_MAX)),
            "now": t["now"],
            "materials": "\n".join(line(run) for run in failures),
        },
    )


class PauseOffers:
    """Asks after a run, and carries out the answer."""

    def __init__(
        self,
        tasks: TaskRepository,
        decisions: DecisionRequestRepository,
        *,
        lang: str | None = None,
    ) -> None:
        self._tasks = tasks
        self._decisions = decisions
        self._lang = lang or NoticeConfig.from_env().lang

    async def after_run(self, task_id: int, status: str) -> None:
        """A run of *task_id* ended: ask, withdraw the question, or do nothing."""
        if status in (STATUS_SUCCESS, STATUS_WAITING):
            await self._withdraw(task_id, "recovered")
            return
        if status != STATUS_FAILED:
            return
        task = await self._tasks.get(task_id)
        if task is None or not task["enabled"] or task["one_shot"]:
            return
        after_run, quiet_until = await self._tasks.runs.pause_offer(task_id)
        if time.time() < quiet_until:
            return
        runs = await self._tasks.runs.recent(limit=50, task_id=task_id)
        failures = failing_runs(runs, after_run)
        thread_id = next((run["thread_id"] for run in failures if run["thread_id"]), None)
        if thread_id is None:
            # Not failing, or no run got as far as a conversation: there is nowhere to ask.
            # The Schedules list still shows the task as needing attention.
            return
        await self._withdraw(task_id, "replaced")
        await self._decisions.put(
            thread_id,
            pause_spec(task, failures, self._lang),
            origin=PAUSE_ORIGIN,
            source_thread_id=thread_id,
        )
        await self._tasks.runs.set_pause_offer(
            task_id, after_run=failures[0]["id"], quiet_until=time.time() + QUIET_SECONDS
        )
        logger.info("scheduled task %d keeps failing: asked whether to pause it", task_id)

    async def answer(self, card: DecisionRequest, option: int) -> None:
        """Do what the person tapped."""
        task_id = task_of(card.key)
        if task_id is None:
            raise ValueError(f"card {card.id} names no scheduled task")
        now = time.time()
        if option == PAUSE:
            await self._tasks.set_enabled(task_id, enabled=False)
        # A paused task that is turned on again is a new start: old failures do not count, and
        # new ones may be asked about at once.
        runs = await self._tasks.runs.recent(limit=1, task_id=task_id)
        await self._tasks.runs.set_pause_offer(
            task_id,
            after_run=runs[0]["id"] if runs else 0,
            quiet_until=now if option == PAUSE else now + QUIET_SECONDS,
        )
        logger.info(
            "scheduled task %d: the person chose to %s",
            task_id,
            "pause it" if option == PAUSE else "keep it running",
        )

    async def _withdraw(self, task_id: int, reason: str) -> None:
        for card in await self._decisions.list_open():
            if card.origin == PAUSE_ORIGIN and card.key == card_key(task_id):
                await self._decisions.close(card.thread_id, reason=reason, request_id=card.id)
