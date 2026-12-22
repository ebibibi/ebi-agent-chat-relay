"""AskUserQuestion options can be answered from the Ebi AI Console."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from unittest.mock import patch

from claude_discord.claude.types import AskOption, AskQuestion
from claude_discord.discord_ui.ask_bus import ask_bus
from claude_discord.discord_ui.ask_handler import collect_ask_answers
from claude_discord.message_actions import message_actions


@asynccontextmanager
async def _pending_question(thread, question, message_id):
    """Wait for the real registry to process the options, even an empty list."""
    thread.id = 8080
    thread.send.return_value.id = message_id
    registered = asyncio.Event()
    register = message_actions.register

    def offer(channel_id, msg_id, actions):
        register(channel_id, msg_id, actions)
        registered.set()

    with patch.object(message_actions, "register", offer):
        async with asyncio.timeout(5), asyncio.TaskGroup() as group:
            task = group.create_task(collect_ask_answers(thread, [question], "sid"))
            await registered.wait()
            try:
                yield task
            finally:
                task.cancel()


async def test_single_choice_question_is_answered_from_the_console(thread) -> None:
    q = AskQuestion(question="Which?", options=[AskOption(label="A"), AskOption(label="B")])
    async with _pending_question(thread, q, 9090) as task:
        offered = message_actions.for_message(8080, 9090)
        assert [a["label"] for a in offered] == ["A", "B"]
        assert await message_actions.invoke(8080, 9090, "1", "ebi")
        result = await task

    assert result is not None and "Answer: B" in result
    thread.send.return_value.edit.assert_awaited()
    assert message_actions.for_message(8080, 9090) == []


async def test_multi_select_question_is_not_offered(thread) -> None:
    q = AskQuestion(question="Which?", multi_select=True, options=[AskOption(label="A")])
    async with _pending_question(thread, q, 9091):
        assert message_actions.for_message(8080, 9091) == []
    assert not ask_bus.post_answer(thread.id, ["A"])
