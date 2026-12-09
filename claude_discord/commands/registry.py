"""One command registry for every frontend (ADR-0040, #1845).

A command is defined once: its name, what it takes, who may run it, where it is
offered, and one handler that knows nothing about the platform. Each frontend
only translates:

* **Console** — the reply box's ``/`` completion lists the registry's commands,
  and ``POST /items/{id}/command`` dispatches to it.
* **Teams** — a message that starts with a registered name is answered here
  instead of going to the agent (Teams has no slash commands for bots, so the
  text is the whole command surface).
* **Discord** — keeps its hand-written application commands, which already give
  it autocomplete and pickers; a command with no Discord counterpart is
  *generated* from the spec (``discord_generated``), so a command added here
  reaches Discord without writing a Cog.

Authorization is decided by the frontend that knows the person and handed to the
handler as one boolean. A command marked ``privileged`` refuses when it is false;
the registry never loosens what a frontend decided.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "DISCORD",
    "CONSOLE",
    "TEAMS",
    "FRONTENDS",
    "CommandContext",
    "CommandReply",
    "CommandRegistry",
    "CommandSpec",
    "parse",
]

DISCORD = "discord"
CONSOLE = "console"
TEAMS = "teams"
FRONTENDS: frozenset[str] = frozenset({DISCORD, CONSOLE, TEAMS})

#: A leading slash, a name and the rest. No dots or slashes in the name, so a
#: path such as ``/tmp/build.log`` is never mistaken for a command.
_COMMAND = re.compile(r"^/([A-Za-z][A-Za-z0-9_-]*)(?:\s+(.*))?$", re.DOTALL)

REFUSED = "You don't have permission to use this command."
NEEDS_CONVERSATION = "Run this command inside a conversation."


@dataclass(frozen=True)
class CommandReply:
    """What a command answers.

    *text* is shown to the person. *prompt*, when set, is sent to the agent as
    the next turn of the same conversation (``/goal``, ``/skill``): the frontend
    runs it exactly as if the person had typed it.
    """

    text: str = ""
    prompt: str | None = None
    ok: bool = True


@dataclass
class CommandContext:
    """Who runs a command, where, and what it can reach.

    *services* is the deployment's ``BridgeComponents`` (or anything with the
    same attributes); a handler reads only what it needs and answers plainly
    when this deployment does not have it.
    """

    frontend: str
    thread_key: int | None
    authorized: bool
    services: Any = None
    actor_id: str = ""
    extras: dict[str, Any] = field(default_factory=dict)

    def service(self, name: str) -> Any:
        value = self.extras.get(name)
        if value is not None:
            return value
        return getattr(self.services, name, None)


Handler = Callable[[CommandContext, str], Awaitable[CommandReply]]
Availability = Callable[[CommandContext], bool]


@dataclass(frozen=True)
class CommandSpec:
    """One command, defined once for every frontend."""

    name: str
    description: str
    handler: Handler
    #: The parity-matrix row this command closes (``claude_discord/parity``).
    capability: str
    #: Shown after the name in help and completion, e.g. ``<model id>``.
    usage: str = ""
    #: Frontends where the registry answers it.
    frontends: frozenset[str] = frozenset({CONSOLE, TEAMS})
    #: Hand-written Discord application commands that cover the same thing.
    discord_commands: tuple[str, ...] = ()
    #: Generate a Discord application command from this spec.
    discord_generated: bool = False
    #: Needs the frontend's allowlist (``allowed_user_ids`` on Discord).
    privileged: bool = False
    #: Only makes sense inside a conversation.
    needs_conversation: bool = False
    #: Whether this deployment can offer it at all (e.g. ``/ask`` needs rules).
    available: Availability | None = None

    def offered_on(self, frontend: str) -> bool:
        if frontend == DISCORD:
            return self.discord_generated
        return frontend in self.frontends


def parse(text: str) -> tuple[str, str] | None:
    """``("name", "args")`` when *text* is shaped like a command, else None."""
    if not text:
        return None
    match = _COMMAND.match(text.strip())
    if match is None:
        return None
    return match.group(1).lower(), (match.group(2) or "").strip()


class CommandRegistry:
    """The commands every frontend offers, and the one dispatcher they share."""

    def __init__(self, specs: Iterable[CommandSpec] = ()) -> None:
        self._specs: dict[str, CommandSpec] = {}
        for spec in specs:
            self.register(spec)

    def register(self, spec: CommandSpec) -> None:
        if spec.name in self._specs:
            raise ValueError(f"command {spec.name!r} is already registered")
        unknown = spec.frontends - FRONTENDS
        if unknown:
            raise ValueError(f"{spec.name}: unknown frontends {sorted(unknown)}")
        self._specs[spec.name] = spec

    def __iter__(self) -> Any:
        return iter(sorted(self._specs.values(), key=lambda s: s.name))

    def get(self, name: str) -> CommandSpec | None:
        return self._specs.get(name)

    def for_frontend(self, frontend: str, ctx: CommandContext | None = None) -> list[CommandSpec]:
        """The commands *frontend* offers, minus any this deployment cannot run."""
        return [
            spec
            for spec in self
            if spec.offered_on(frontend) and (ctx is None or _is_available(spec, ctx))
        ]

    def match(self, text: str, frontend: str) -> tuple[CommandSpec, str] | None:
        """The command *text* invokes on *frontend*, or None (send it to the agent)."""
        parsed = parse(text)
        if parsed is None:
            return None
        spec = self._specs.get(parsed[0])
        if spec is None or not spec.offered_on(frontend):
            return None
        return spec, parsed[1]

    async def run(self, spec: CommandSpec, ctx: CommandContext, args: str) -> CommandReply:
        """Check the rules every frontend shares, then run the handler."""
        if spec.privileged and not ctx.authorized:
            return CommandReply(REFUSED, ok=False)
        if spec.needs_conversation and ctx.thread_key is None:
            return CommandReply(NEEDS_CONVERSATION, ok=False)
        if not _is_available(spec, ctx):
            return CommandReply(f"`/{spec.name}` is not available in this deployment.", ok=False)
        try:
            return await spec.handler(ctx, args)
        except Exception:
            logger.exception("command /%s failed on %s", spec.name, ctx.frontend)
            return CommandReply(f"⚠️ `/{spec.name}` failed. See the relay log.", ok=False)

    async def dispatch(self, text: str, ctx: CommandContext) -> CommandReply | None:
        """Run the command in *text*; None means it was not a command here."""
        found = self.match(text, ctx.frontend)
        if found is None:
            return None
        return await self.run(found[0], ctx, found[1])


def _is_available(spec: CommandSpec, ctx: CommandContext) -> bool:
    if spec.available is None:
        return True
    try:
        return bool(spec.available(ctx))
    except Exception:
        logger.warning("command /%s: availability check failed", spec.name, exc_info=True)
        return False
