"""A question left in prose becomes one nudge toward a decision card (Issue #1926)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from claude_discord import question_nudge, waits
from claude_discord.cogs import _run_helper
from claude_discord.discord_ui.thread_dashboard import (
    LEGACY_PING,
    ThreadState,
    ThreadStatusDashboard,
)

# --- the detector -------------------------------------------------------------

# Closing lines the analysis found left in text (12/11-12) and their usual shapes.
ASKS = [
    "リポジトリをこれに合わせておこうか？",
    "再起動したければ『再起動して』と言って",
    "どのテナントで試すか教えてもらえれば進めます",
    "YouTube Studio で公開をお願いします 🙏",
    "このままマージしますか",
    "どちらにするか決めてね！",
    "PRはこちら。問題なければ **マージしてOK** と返事してね",
    "ドラフトを確認してください。",
    "Shall I also update the README?",
    "Let me know which tenant to use.",
    "Want me to open the PR now? 🎉",
    "1. 公開する／2. 下書きのまま、どっちがいい？",
]

# Endings that are a report, a sign-off, or a pointer at a card: never nudged.
NOT_ASKS = [
    "PR #12 をマージし、CI は全段成功しました。",
    "このスレッドは完了候補にしました 🏁",
    "問題があれば修正します。",
    "何かあれば言ってね！",
    "他に気になる点があれば教えてください。",
    "子スレッドのカードがパネルに出ているので、そこで答えてね。",
    "Answer the card in the panel when you have a moment.",
    "If you have any questions, let me know.",
    "## まとめ",
    "引き続き CI の完了を待ちます。",
    "ご注意ください。",
    "",
]


@pytest.mark.parametrize("line", ASKS)
def test_detects_asks_at_the_end(line: str) -> None:
    assert question_nudge.wants_human(f"作業しました。\n\n{line}")


@pytest.mark.parametrize("line", NOT_ASKS)
def test_ignores_reports_signoffs_and_card_pointers(line: str) -> None:
    assert not question_nudge.wants_human(f"作業しました。\n\n{line}")


def test_only_the_closing_line_counts() -> None:
    text = "どれにしますか？と迷いましたが、A にしました。\n\nPR を作りました。"
    assert not question_nudge.wants_human(text)


def test_code_blocks_and_relay_chrome_are_skipped() -> None:
    text = "設定を変えてよいですか？\n\n```bash\necho done.\n```\n-# footer\n---"
    assert question_nudge.closing_line(text) == "設定を変えてよいですか？"
    assert question_nudge.wants_human(text)


def test_a_question_inside_a_trailing_code_block_is_not_an_ask() -> None:
    assert not question_nudge.wants_human("完了しました。\n```\nwhy?\n```")


def test_long_closing_paragraph_is_prose() -> None:
    assert not question_nudge.wants_human("あ" * 500 + "？")


def test_none_and_empty_text() -> None:
    assert not question_nudge.wants_human(None)
    assert question_nudge.closing_line(None) == ""


def test_prompt_is_framed_as_relay_and_quotes_the_ask() -> None:
    prompt = question_nudge.build_nudge_prompt("報告。\n\nマージしますか？")
    assert prompt.startswith(question_nudge.NUDGE_HEADER)
    assert "NOT from your human" in prompt
    assert "マージしますか？" in prompt
    assert "send nothing" in prompt


def test_the_header_reads_as_an_automatic_prompt_in_the_console() -> None:
    from claude_discord.console.messages import _AUTOMATIC_PROMPT

    assert _AUTOMATIC_PROMPT.match(question_nudge.NUDGE_HEADER)


def test_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(question_nudge.ENV_VAR, raising=False)
    assert question_nudge.enabled()
    for off in ("0", "off", "False", "no"):
        monkeypatch.setenv(question_nudge.ENV_VAR, off)
        assert not question_nudge.enabled()


def test_marks_are_compared_with_the_turn_start() -> None:
    question_nudge.note_marked(9001, now=100.0)
    assert question_nudge.marked_since(9001, 100.0)
    assert not question_nudge.marked_since(9001, 100.5)
    assert not question_nudge.marked_since(9002, 0.0)


# --- the end-of-turn gate -----------------------------------------------------


def _config(**overrides: object) -> SimpleNamespace:
    base: dict[str, object] = {
        "question_nudge_rerun": False,
        "turn_started_at": 50.0,
        "surface": SimpleNamespace(thread_key=4242, send_notice=AsyncMock()),
        "runner": SimpleNamespace(api_port=8099),
    }
    base.update(overrides)
    return SimpleNamespace(**base)


async def _gate(config: SimpleNamespace, text: str = "マージしますか？", **kw: object):
    args: dict[str, object] = {"session_id": "s", "final_text": text, "final_error": None}
    args.update(kw)
    return await _run_helper._get_question_nudge_prompt(config, **args)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(question_nudge.ENV_VAR, raising=False)
    question_nudge._marked_at.clear()
    question_nudge._withheld_at.clear()
    waits.register_watcher(None)
    yield
    question_nudge._marked_at.clear()
    question_nudge._withheld_at.clear()
    question_nudge.set_open_card_probe(None)
    waits.register_watcher(None)


@pytest.mark.asyncio
async def test_gate_nudges_once_with_a_visible_note() -> None:
    config = _config()
    prompt = await _gate(config)
    assert prompt is not None and "マージしますか？" in prompt
    config.surface.send_notice.assert_awaited_once()


@pytest.mark.asyncio
async def test_gate_never_nudges_the_nudged_turn() -> None:
    assert await _gate(_config(question_nudge_rerun=True)) is None


@pytest.mark.asyncio
async def test_gate_skips_a_turn_that_sent_a_card_or_candidate() -> None:
    question_nudge.note_marked(4242, now=60.0)
    assert await _gate(_config(turn_started_at=50.0)) is None
    # A mark from an earlier turn does not count for this one.
    assert await _gate(_config(turn_started_at=70.0)) is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("overrides", "kw"),
    [
        ({}, {"final_error": "boom"}),
        ({}, {"session_id": None}),
        ({}, {"text": "PR をマージしました。"}),
        ({"runner": SimpleNamespace(api_port=None)}, {}),
    ],
)
async def test_gate_skips_when_a_card_is_impossible_or_unneeded(
    overrides: dict[str, object], kw: dict[str, object]
) -> None:
    assert await _gate(_config(**overrides), **kw) is None


@pytest.mark.asyncio
async def test_gate_can_be_switched_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(question_nudge.ENV_VAR, "0")
    assert await _gate(_config()) is None


@pytest.mark.asyncio
async def test_gate_stays_quiet_while_the_thread_waits() -> None:
    repo = SimpleNamespace(active_thread_ids=AsyncMock(return_value={4242}))
    waits.register_watcher(repo)  # type: ignore[arg-type]
    assert await _gate(_config()) is None


@pytest.mark.asyncio
async def test_a_withheld_question_mark_lets_the_nudge_through_a_wait() -> None:
    # #2427: the relay skipped a bare ❓ because of the wait; a real question must survive.
    repo = SimpleNamespace(active_thread_ids=AsyncMock(return_value={4242}))
    waits.register_watcher(repo)  # type: ignore[arg-type]
    question_nudge.note_withheld(4242, now=60.0)
    assert await _gate(_config(turn_started_at=50.0)) is not None
    assert await _gate(_config(turn_started_at=50.0), "CI を待ちます。") is None
    assert await _gate(_config(turn_started_at=70.0)) is None


# --- the end-of-turn ping -----------------------------------------------------


def _dashboard() -> ThreadStatusDashboard:
    channel = MagicMock()
    channel.send = AsyncMock(return_value=MagicMock(edit=AsyncMock()))
    return ThreadStatusDashboard(channel=channel, owner_id=42)


def _thread(thread_id: int) -> MagicMock:
    thread = MagicMock()
    thread.id = thread_id
    thread.name = "work"
    thread.send = AsyncMock()
    return thread


async def _finish_turn(dashboard: ThreadStatusDashboard, thread: MagicMock) -> None:
    await dashboard.set_state(thread.id, ThreadState.PROCESSING, "w", thread=thread)
    await dashboard.set_state(thread.id, ThreadState.WAITING_INPUT, "w", thread=thread)


@pytest.mark.asyncio
async def test_no_ping_when_the_thread_has_no_open_card() -> None:
    question_nudge.set_open_card_probe(AsyncMock(return_value=[]))
    thread = _thread(10)
    await _finish_turn(_dashboard(), thread)
    thread.send.assert_not_called()


@pytest.mark.asyncio
async def test_ping_names_the_open_card() -> None:
    question_nudge.set_open_card_probe(AsyncMock(return_value=["Old", "公開してよいですか？"]))
    thread = _thread(11)
    await _finish_turn(_dashboard(), thread)
    text = thread.send.call_args.args[0]
    assert text.startswith("🟡 <@42> ")
    assert "公開してよいですか？" in text and "(+1 more)" in text
    assert LEGACY_PING not in text


@pytest.mark.asyncio
async def test_without_a_card_store_the_old_ping_stays() -> None:
    question_nudge.set_open_card_probe(None)
    thread = _thread(12)
    await _finish_turn(_dashboard(), thread)
    assert thread.send.call_args.args[0] == f"🟡 <@42> {LEGACY_PING}"


@pytest.mark.asyncio
async def test_a_failing_card_lookup_falls_back_to_the_old_ping() -> None:
    question_nudge.set_open_card_probe(AsyncMock(side_effect=RuntimeError("db")))
    thread = _thread(13)
    await _finish_turn(_dashboard(), thread)
    assert LEGACY_PING in thread.send.call_args.args[0]


def test_the_new_ping_is_still_activity_in_the_console() -> None:
    from claude_discord.console.messages import _PING

    assert _PING.match("🟡 <@42> A decision card is waiting for you: x")


def test_clear_probe_only_removes_its_own() -> None:
    mine, theirs = AsyncMock(), AsyncMock()
    question_nudge.set_open_card_probe(theirs)
    question_nudge.clear_open_card_probe(mine)
    assert question_nudge._probe is theirs
    question_nudge.clear_open_card_probe(theirs)
    assert question_nudge._probe is None


# --- a whole turn ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_turn_ending_with_an_ask_is_resumed_exactly_once() -> None:
    """Both runs end with a question; only the first is nudged, so no loop."""
    import discord

    from claude_discord.claude.types import MessageType, StreamEvent
    from claude_discord.cogs.run_config import RunConfig

    thread = MagicMock(spec=discord.Thread)
    message = MagicMock(spec=discord.Message)
    message.edit = AsyncMock()
    thread.send = AsyncMock(return_value=message)
    thread.id = 4243

    prompts: list[str] = []

    async def run(prompt, **_kw):  # noqa: ANN001
        prompts.append(prompt)
        yield StreamEvent(message_type=MessageType.SYSTEM, session_id="sess-q")
        yield StreamEvent(
            message_type=MessageType.RESULT,
            is_complete=True,
            session_id="sess-q",
            text="終わりました。マージしますか？",
            cost_usd=0.0,
            duration_ms=1,
        )

    runner = MagicMock()
    runner.working_dir = None
    runner.images = None
    runner.api_port = 8099
    runner.run = run
    runner.clone = MagicMock(return_value=runner)

    await _run_helper.run_claude_with_config(
        RunConfig(thread=thread, runner=runner, prompt="go", session_id="sess-q")
    )

    assert len(prompts) == 2
    assert question_nudge.NUDGE_HEADER in prompts[1]
    assert question_nudge.NUDGE_HEADER not in prompts[0]


@pytest.mark.asyncio
async def test_a_turn_that_marked_itself_is_not_resumed() -> None:
    import discord

    from claude_discord.claude.types import MessageType, StreamEvent
    from claude_discord.cogs.run_config import RunConfig

    thread = MagicMock(spec=discord.Thread)
    message = MagicMock(spec=discord.Message)
    message.edit = AsyncMock()
    thread.send = AsyncMock(return_value=message)
    thread.id = 4244

    runs = 0

    async def run(prompt, **_kw):  # noqa: ANN001
        nonlocal runs
        runs += 1
        question_nudge.note_marked(4244)  # the agent POSTed /waiting with a card
        yield StreamEvent(
            message_type=MessageType.RESULT,
            is_complete=True,
            session_id="sess-m",
            text="カードを出しました。マージしますか？",
            cost_usd=0.0,
            duration_ms=1,
        )

    runner = MagicMock()
    runner.working_dir = None
    runner.images = None
    runner.api_port = 8099
    runner.run = run
    runner.clone = MagicMock(return_value=runner)

    await _run_helper.run_claude_with_config(
        RunConfig(thread=thread, runner=runner, prompt="go", session_id="sess-m")
    )
    assert runs == 1
