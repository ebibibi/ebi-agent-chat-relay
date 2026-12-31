"""Tests for thread_renamer — auto-title suggestion via claude -p."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from claude_discord.discord_ui.thread_renamer import suggest_title
from tests.subprocess_helpers import mock_subprocess

# ---------------------------------------------------------------------------
# Normal cases
# ---------------------------------------------------------------------------


class TestSuggestTitleNormal:
    @pytest.mark.asyncio
    async def test_returns_title_from_claude(self):
        with mock_subprocess(b"Fix authentication bug\n"):
            result = await suggest_title("Help me fix the login system")
        assert result == "Fix authentication bug"

    @pytest.mark.asyncio
    async def test_strips_surrounding_whitespace(self):
        with mock_subprocess(b"  Refactor database layer  \n"):
            result = await suggest_title("Please refactor the DB code")
        assert result == "Refactor database layer"

    @pytest.mark.asyncio
    async def test_strips_surrounding_quotes(self):
        # Some models wrap the title in quotes
        with mock_subprocess(b'"Add dark mode support"\n'):
            result = await suggest_title("Add dark mode")
        assert result == "Add dark mode support"

    @pytest.mark.asyncio
    async def test_truncates_to_90_chars(self):
        long_title = "A" * 100
        with mock_subprocess(long_title.encode()):
            result = await suggest_title("some request")
        assert result is not None
        assert len(result) <= 90

    @pytest.mark.asyncio
    async def test_uses_custom_claude_command(self):
        with mock_subprocess(b"Custom command title\n") as mock_exec:
            await suggest_title("request", claude_command="/usr/local/bin/claude")
        call_args = mock_exec.call_args[0]
        assert call_args[0] == "/usr/local/bin/claude"

    @pytest.mark.asyncio
    async def test_passes_model_haiku_by_default(self):
        with mock_subprocess(b"Some Title\n") as mock_exec:
            await suggest_title("some request")
        args = mock_exec.call_args[0]
        assert "--model" in args
        model_idx = args.index("--model")
        assert args[model_idx + 1] == "haiku"

    @pytest.mark.asyncio
    async def test_prompt_contains_user_message(self):
        with mock_subprocess(b"Some Title\n") as mock_exec:
            await suggest_title("please help me with authentication")
        argv = mock_exec.call_args[0]
        prompt_arg = argv[-1]
        assert "please help me with authentication" in prompt_arg
        # The prompt is the argument after `--`, so a template that ever starts
        # with a dash cannot be read as a flag.
        assert argv[argv.index("--tools") + 1] == ""
        assert "--no-session-persistence" in argv
        assert argv[-2] == "--"


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


class TestSuggestTitleOutputCleaning:
    """Tests for robustness against messy model output."""

    @pytest.mark.asyncio
    async def test_multiline_output_uses_first_line(self):
        """If Claude outputs multiple lines, only the first non-empty line is used."""
        with mock_subprocess(b"Fix authentication bug\nHere is the title I suggest.\n"):
            result = await suggest_title("Help me fix the login system")
        assert result == "Fix authentication bug"

    @pytest.mark.asyncio
    async def test_strips_title_prefix(self):
        """Strip 'Title: ' prefix that some models add."""
        with mock_subprocess(b"Title: Fix authentication bug\n"):
            result = await suggest_title("Help me fix the login system")
        assert result == "Fix authentication bug"

    @pytest.mark.asyncio
    async def test_strips_japanese_title_prefix(self):
        """Strip 'タイトル: ' prefix."""
        with mock_subprocess("タイトル: 認証バグの修正\n".encode()):
            result = await suggest_title("ログインシステムを直してください")
        assert result == "認証バグの修正"

    @pytest.mark.asyncio
    async def test_strips_markdown_bold(self):
        """Strip markdown **bold** formatting."""
        with mock_subprocess(b"**Fix authentication bug**\n"):
            result = await suggest_title("Help me fix the login system")
        assert result == "Fix authentication bug"

    @pytest.mark.asyncio
    async def test_strips_heres_a_title_prefix(self):
        """Strip verbose preamble like 'Here's a title: ...'."""
        with mock_subprocess(b"Here's a title: Fix authentication bug\n"):
            result = await suggest_title("Help me fix the login system")
        assert result == "Fix authentication bug"

    @pytest.mark.asyncio
    async def test_skips_blank_leading_lines(self):
        """Skip blank leading lines and take the first non-empty line."""
        with mock_subprocess(b"\n\nFix authentication bug\n"):
            result = await suggest_title("Help me fix the login system")
        assert result == "Fix authentication bug"

    @pytest.mark.asyncio
    async def test_skips_insight_block_plain(self):
        """Skip explanatory output mode Insight blocks (plain format without backticks)."""
        header = "\u2605 Insight \u2500\u2500\u2500\u2500\u2500\n"
        sep = "\u2500\u2500\u2500\u2500\u2500\n"
        output = header + "- some educational point\n" + sep + "\nFix authentication bug\n"
        with mock_subprocess(output.encode()):
            result = await suggest_title("Help me fix the login system")
        assert result == "Fix authentication bug"

    @pytest.mark.asyncio
    async def test_skips_insight_block_backtick(self):
        """Skip explanatory output mode Insight blocks (backtick-wrapped format)."""
        header = "`\u2605 Insight \u2500\u2500\u2500\u2500\u2500`\n"
        sep = "`\u2500\u2500\u2500\u2500\u2500`\n"
        output = header + "- some educational point\n" + sep + "\nFix authentication bug\n"
        with mock_subprocess(output.encode()):
            result = await suggest_title("Help me fix the login system")
        assert result == "Fix authentication bug"

    @pytest.mark.asyncio
    async def test_only_insight_block_returns_none(self):
        """If the output is only an Insight block with no title after, return None."""
        header = "`\u2605 Insight \u2500\u2500\u2500\u2500\u2500`\n"
        sep = "`\u2500\u2500\u2500\u2500\u2500`\n"
        output = header + "- some educational point\n" + sep
        with mock_subprocess(output.encode()):
            result = await suggest_title("Help me fix the login system")
        assert result is None


class TestSuggestTitleEdgeCases:
    @pytest.mark.asyncio
    async def test_empty_message_returns_none(self):
        result = await suggest_title("")
        assert result is None

    @pytest.mark.asyncio
    async def test_whitespace_only_message_returns_none(self):
        result = await suggest_title("   \n  ")
        assert result is None

    @pytest.mark.asyncio
    async def test_empty_claude_output_returns_none(self):
        with mock_subprocess(b""):
            result = await suggest_title("some request")
        assert result is None

    @pytest.mark.asyncio
    async def test_long_input_message_is_truncated_before_sending(self):
        """Very long messages should be truncated in the prompt."""
        with mock_subprocess(b"Title\n") as mock_exec:
            await suggest_title("X" * 5000)
        prompt_arg = mock_exec.call_args[0][2]
        # The embedded message portion should not exceed 2000 chars
        assert len(prompt_arg) < 3000


# ---------------------------------------------------------------------------
# Error / timeout handling
# ---------------------------------------------------------------------------


class TestSuggestTitleErrors:
    @pytest.mark.asyncio
    async def test_returns_none_on_timeout(self):
        """Return no title when the first communicate call times out."""

        with mock_subprocess() as spawn:
            proc = spawn.return_value
            proc.communicate.side_effect = [TimeoutError, (b"", b"")]
            result = await suggest_title("some request")
        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_on_subprocess_exception(self):
        with patch(
            "asyncio.create_subprocess_exec",
            side_effect=OSError("claude not found"),
        ):
            result = await suggest_title("some request")
        assert result is None

    @pytest.mark.asyncio
    async def test_passes_env_to_subprocess(self):
        """When env dict is provided, it is forwarded to create_subprocess_exec."""
        custom_env = {"CLAUDE_CODE_USE_FOUNDRY": "1", "PATH": "/usr/bin"}
        with mock_subprocess(b"Title from custom env\n") as mock_exec:
            result = await suggest_title("some request", env=custom_env)
        assert result == "Title from custom env"
        assert mock_exec.call_args[1].get("env") is custom_env

    @pytest.mark.asyncio
    async def test_no_env_passes_none_to_subprocess(self):
        """When env is not provided, subprocess inherits parent environment (env=None)."""
        with mock_subprocess(b"Default env title\n") as mock_exec:
            await suggest_title("some request")
        # env keyword should not be set, or should be None
        assert mock_exec.call_args[1].get("env") is None

    @pytest.mark.asyncio
    async def test_returns_none_on_nonzero_exit_code(self):
        """CLI errors (e.g. bad model) should not become thread titles."""
        with mock_subprocess(
            b"There's an issue with the selected model (claude-haiku-4-5).",
            returncode=1,
        ):
            result = await suggest_title("some request")
        assert result is None

    @pytest.mark.asyncio
    async def test_kills_process_on_timeout(self):
        """After builtin TimeoutError, proc.kill() and cleanup communicate() are called."""
        with mock_subprocess() as spawn:
            proc = spawn.return_value
            proc.communicate.side_effect = [TimeoutError, (b"", b"")]
            await suggest_title("some request")
        proc.kill.assert_called_once()
        assert proc.communicate.await_count == 2

    @pytest.mark.asyncio
    async def test_kills_process_on_asyncio_timeout(self):
        """Reap the process when communicate raises asyncio.TimeoutError."""

        with mock_subprocess() as spawn:
            proc = spawn.return_value
            proc.communicate.side_effect = [asyncio.TimeoutError, (b"", b"")]
            result = await suggest_title("some request")
        assert result is None
        proc.kill.assert_called_once()
        assert proc.communicate.await_count == 2
