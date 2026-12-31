"""An agent whose turns are written down in the test, run through the real turn code."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from claude_code_core.types import MessageType, StreamEvent
from claude_discord.cogs._run_helper import run_claude_with_config
from claude_discord.cogs.run_config import RunConfig

#: What one turn does besides answering: mark the thread, register a wait, press Stop...
Step = Callable[[], Awaitable[Any]]


class ScriptedAgent:
    """A backend that plays *steps*, one per turn; later turns only answer.

    *result* False: the process goes away without saying how the turn ended.
    """

    api_port: int | None = 8099
    working_dir = None
    images = None
    command = "claude"
    model = None

    def __init__(self, *steps: Step | None, result: bool = True, text: str = "Done.") -> None:
        self.steps = list(steps)
        self.result = result
        self.text = text
        self.prompts: list[str] = []
        self.interrupt_requested = False

    def clone(self, **_: Any) -> ScriptedAgent:
        return self

    def describe_api(self) -> str:
        return "Scripted"

    async def interrupt(self) -> None:
        self.interrupt_requested = True

    async def run(self, prompt: str, session_id: str | None = None) -> AsyncIterator[StreamEvent]:
        self.prompts.append(prompt)
        yield StreamEvent(message_type=MessageType.SYSTEM, session_id="scripted-session")
        step = self.steps.pop(0) if self.steps else None
        if step is not None:
            await step()
        if self.interrupt_requested or not self.result:
            return
        yield StreamEvent(
            message_type=MessageType.RESULT,
            is_complete=True,
            session_id="scripted-session",
            text=self.text,
        )

    async def turn(self, surface: Any, prompt: str = "go", **config: Any) -> None:
        """One turn in the conversation *surface* belongs to."""
        await run_claude_with_config(
            RunConfig(surface=surface, runner=self, prompt=prompt, session_id="s", **config)  # type: ignore[arg-type]
        )
