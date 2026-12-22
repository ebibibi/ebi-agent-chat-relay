"""Tests for AskUserQuestion Discord integration.

Covers:
- types: AskOption, AskQuestion, ToolCategory.ASK
- parser: AskUserQuestion tool_use → ask_questions
- embeds: ask_embed
- ask_handler: collect_ask_answers (answer formatting, notifications and timeout)
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from claude_discord.claude.parser import _parse_ask_questions, parse_line
from claude_discord.claude.types import AskOption, AskQuestion, ToolCategory
from claude_discord.discord_ui.ask_bus import AskAnswerBus, ask_bus
from claude_discord.discord_ui.ask_handler import collect_ask_answers
from claude_discord.discord_ui.ask_view import _RESTART_MSG, AskModal, AskView
from claude_discord.discord_ui.embeds import ask_embed

# ---------------------------------------------------------------------------
# types
# ---------------------------------------------------------------------------


class TestAskTypes:
    def test_ask_option_defaults(self) -> None:
        opt = AskOption(label="JWT tokens")
        assert opt.label == "JWT tokens"
        assert opt.description == ""

    def test_ask_question_defaults(self) -> None:
        q = AskQuestion(question="Which auth?")
        assert q.question == "Which auth?"
        assert q.header == ""
        assert q.multi_select is False
        assert q.options == []

    def test_tool_category_ask_exists(self) -> None:
        assert ToolCategory.ASK.value == "ask"

    def test_ask_in_tool_categories(self) -> None:
        from claude_discord.claude.types import TOOL_CATEGORIES

        assert "AskUserQuestion" in TOOL_CATEGORIES
        assert TOOL_CATEGORIES["AskUserQuestion"] == ToolCategory.ASK


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------


def _tool_line(tool_id: str, name: str, tool_input: dict) -> str:
    tool = {"type": "tool_use", "id": tool_id, "name": name, "input": tool_input}
    return json.dumps({"type": "assistant", "message": {"content": [tool]}})


_ASK_LINE = _tool_line(
    "toolu_ask1",
    "AskUserQuestion",
    {
        "questions": [
            {
                "question": "Which auth approach?",
                "header": "Auth method",
                "multiSelect": False,
                "options": [
                    {"label": "JWT tokens", "description": "Stateless, good for APIs"},
                    {"label": "Session cookies", "description": "Simple, stateful"},
                    {"label": "OAuth2", "description": "Federated identity"},
                ],
            }
        ]
    },
)


class TestParserAskUserQuestion:
    def test_ask_tool_use_detected(self) -> None:
        event = parse_line(_ASK_LINE)
        assert event is not None
        assert event.tool_use is not None
        assert event.tool_use.tool_name == "AskUserQuestion"
        assert event.tool_use.category == ToolCategory.ASK

    def test_ask_questions_populated(self) -> None:
        event = parse_line(_ASK_LINE)
        assert event is not None
        assert event.ask_questions is not None
        assert len(event.ask_questions) == 1

    def test_question_fields(self) -> None:
        event = parse_line(_ASK_LINE)
        assert event is not None
        q = event.ask_questions[0]
        assert q.question == "Which auth approach?"
        assert q.header == "Auth method"
        assert q.multi_select is False

    def test_options_parsed(self) -> None:
        event = parse_line(_ASK_LINE)
        assert event is not None
        opts = event.ask_questions[0].options
        assert len(opts) == 3
        assert opts[0].label == "JWT tokens"
        assert opts[0].description == "Stateless, good for APIs"
        assert opts[2].label == "OAuth2"

    def test_normal_tool_has_no_ask_questions(self) -> None:
        line = _tool_line("toolu_bash", "Bash", {"command": "ls"})
        event = parse_line(line)
        assert event is not None
        assert event.ask_questions is None

    def test_multi_select_question(self) -> None:
        line = _tool_line(
            "toolu_ask2",
            "AskUserQuestion",
            {
                "questions": [
                    {
                        "question": "Which features?",
                        "header": "Features",
                        "multiSelect": True,
                        "options": [{"label": "Auth"}, {"label": "Logging"}],
                    }
                ]
            },
        )
        event = parse_line(line)
        assert event is not None
        assert event.ask_questions[0].multi_select is True

    def test_empty_options_list(self) -> None:
        tool_input = {"questions": [{"question": "Free form?", "options": []}]}
        questions = _parse_ask_questions(tool_input)
        assert len(questions) == 1
        assert questions[0].options == []

    def test_options_without_label_are_skipped(self) -> None:
        tool_input = {
            "questions": [
                {
                    "question": "Choose?",
                    "options": [
                        {"label": "Valid"},
                        {"description": "No label here"},
                        {"label": ""},
                    ],
                }
            ]
        }
        questions = _parse_ask_questions(tool_input)
        assert len(questions[0].options) == 1
        assert questions[0].options[0].label == "Valid"

    def test_multiple_questions_in_one_call(self) -> None:
        tool_input = {
            "questions": [
                {"question": "Q1?", "options": [{"label": "A"}, {"label": "B"}]},
                {"question": "Q2?", "options": [{"label": "X"}, {"label": "Y"}]},
            ]
        }
        questions = _parse_ask_questions(tool_input)
        assert len(questions) == 2
        assert questions[0].question == "Q1?"
        assert questions[1].question == "Q2?"

    def test_questions_as_json_string_is_decoded(self) -> None:
        tool_input = {
            "questions": json.dumps(
                [{"question": "Q?", "header": "H", "options": [{"label": "A"}]}]
            )
        }
        questions = _parse_ask_questions(tool_input)
        assert len(questions) == 1
        assert questions[0].question == "Q?"
        assert questions[0].header == "H"
        assert questions[0].options[0].label == "A"

    def test_question_element_as_json_string_is_decoded(self) -> None:
        tool_input = {"questions": [json.dumps({"question": "Q?", "options": [{"label": "A"}]})]}
        questions = _parse_ask_questions(tool_input)
        assert len(questions) == 1
        assert questions[0].question == "Q?"
        assert questions[0].options[0].label == "A"

    def test_options_as_json_string_is_decoded(self) -> None:
        options = json.dumps([{"label": "A"}, {"label": "B"}])
        questions = _parse_ask_questions({"questions": [{"question": "Q?", "options": options}]})
        assert len(questions[0].options) == 2

    def test_non_dict_questions_are_skipped(self) -> None:
        tool_input = {"questions": ["just a string", 42, None, {"question": "Real?"}]}
        questions = _parse_ask_questions(tool_input)
        assert len(questions) == 1
        assert questions[0].question == "Real?"

    def test_non_json_string_questions_returns_empty(self) -> None:
        assert _parse_ask_questions({"questions": "totally not json"}) == []

    def test_parse_line_with_string_questions_does_not_raise(self) -> None:
        line = _tool_line(
            "tool-ask",
            "AskUserQuestion",
            {"questions": json.dumps([{"question": "Pick?", "options": [{"label": "Red"}]}])},
        )
        event = parse_line(line)
        assert event is not None
        assert event.ask_questions[0].question == "Pick?"
        assert event.ask_questions[0].options[0].label == "Red"


# ---------------------------------------------------------------------------
# embeds
# ---------------------------------------------------------------------------


class TestAskEmbed:
    def test_default_title(self) -> None:
        embed = ask_embed("Which approach?")
        assert embed.title == "❓ The agent needs your input"

    def test_custom_header_used_in_title(self) -> None:
        embed = ask_embed("Which approach?", header="Auth method")
        assert embed.title == "❓ Auth method"

    def test_question_in_description(self) -> None:
        embed = ask_embed("Pick one?", header="Step")
        assert embed.description == "Pick one?"

    def test_long_question_truncated_to_4096(self) -> None:
        long_q = "x" * 5000
        embed = ask_embed(long_q)
        assert embed.description is not None
        assert len(embed.description) <= 4096

    def test_color_is_blue(self) -> None:
        embed = ask_embed("Q?")
        assert embed.color is not None
        assert embed.color.value == 0x3498DB


# ---------------------------------------------------------------------------
# Answer collection and Discord feedback
# ---------------------------------------------------------------------------


def _question(text: str = "Which option?") -> AskQuestion:
    return AskQuestion(question=text, options=[AskOption(label="A"), AskOption(label="B")])


def _answer_on_send(thread: MagicMock, *answers: list[str]) -> None:
    """Post each answer as soon as the corresponding controls appear."""
    pending = iter(answers)

    def answer(**kwargs):
        assert ask_bus.post_answer(thread.id, next(pending))
        return thread.send.return_value

    thread.send.side_effect = answer


class TestCollectAskAnswers:
    @pytest.mark.parametrize(
        ("question", "selected", "expected"),
        [
            (
                AskQuestion(question="Which auth?", options=[AskOption(label="JWT")]),
                ["JWT"],
                "**Which auth?**\nAnswer: JWT",
            ),
            (
                AskQuestion(
                    question="Which features?",
                    multi_select=True,
                    options=[AskOption(label="Auth"), AskOption(label="Logging")],
                ),
                ["Auth", "Logging"],
                "**Which features?**\nAnswer: Auth, Logging",
            ),
            (AskQuestion(question="Q?"), ["A"], "**Q?**\nAnswer: A"),
        ],
        ids=["single", "multiple", "free-text"],
    )
    async def test_resume_prompt(self, thread, question, selected, expected) -> None:
        _answer_on_send(thread, selected)
        result = await collect_ask_answers(thread, [question], session_id="abc123")
        assert result == (
            f"[Response to AskUserQuestion]\n\n{expected}\n\n"
            "Please continue based on these answers."
        )
        assert not ask_bus.post_answer(thread.id, selected)

    async def test_mentions_requester(self, thread) -> None:
        _answer_on_send(thread, ["A"])
        await collect_ask_answers(thread, [_question()], session_id="abc123", notify_user_id=42)
        thread.send.assert_awaited_once()
        assert thread.send.await_args.kwargs["content"] == "<@42>"

    async def test_multiple_questions_skip_empty_answers(self, thread) -> None:
        _answer_on_send(thread, ["A"], [], ["B"])
        questions = [_question(text) for text in ("First?", "Skipped?", "Last?")]
        result = await collect_ask_answers(
            thread, questions, session_id="abc123", notify_user_id=42
        )
        assert result == (
            "[Response to AskUserQuestion]\n\n**First?**\nAnswer: A\n\n"
            "**Last?**\nAnswer: B\n\nPlease continue based on these answers."
        )
        assert [call.kwargs["content"] for call in thread.send.await_args_list] == ["<@42>"] * 3

    async def test_timeout_removes_controls(self, thread) -> None:
        with patch("claude_discord.discord_ui.ask_handler.ASK_ANSWER_TIMEOUT", 0):
            result = await collect_ask_answers(thread, [_question()], session_id="abc123")

        assert result is None
        thread.send.return_value.edit.assert_awaited_once()
        assert thread.send.return_value.edit.await_args.kwargs["view"] is None
        assert not ask_bus.post_answer(thread.id, ["A"])


@pytest.mark.parametrize(
    ("thread_id", "active", "answer", "expected"),
    [
        (42, True, "My custom answer", "-# ✅ **Selected:** My custom answer"),
        (99, False, "Some answer", _RESTART_MSG),
    ],
    ids=["active", "session-gone"],
)
async def test_other_callback_edits_original_message(thread_id, active, answer, expected) -> None:
    bus = AskAnswerBus()
    if active:
        bus.register(thread_id)

    view = AskView(_question("Which style?"), thread_id=thread_id, q_idx=0, bus=bus)
    interaction = MagicMock()
    interaction.message.edit = AsyncMock()
    interaction.response.send_modal = AsyncMock()
    modal = MagicMock(spec=AskModal)
    modal.wait = AsyncMock(return_value=False)
    modal.answer = answer

    with patch("claude_discord.discord_ui.ask_view.AskModal", return_value=modal):
        await view._other_callback(interaction)

    interaction.response.send_modal.assert_awaited_once_with(modal)
    interaction.message.edit.assert_awaited_once_with(content=expected, embed=None, view=None)
