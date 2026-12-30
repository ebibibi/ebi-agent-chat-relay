"""The one place that touches the anonymizing relay (``claude_code_core/privacy``, #2592).

The policy decides *whether*; the privacy package does the work. Three questions cross the line:
can it work here (:func:`availability`), start this agent anonymized (:func:`apply`), and run one
of the relay's own model calls anonymized (:func:`launching`).

Every answer fails closed. While the privacy package does not offer an entry point, the mode
reports that it is unavailable and nothing is sent.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from claude_code_core import privacy

from . import anonymize_policy
from .anonymize_policy import Decision

logger = logging.getLogger(__name__)

NOT_INSTALLED = "not_installed"
CHECK_FAILED = "check_failed"
UNDECIDED = "undecided"


class AnonymizeUnavailableError(RuntimeError):
    """Anonymization is on and cannot be guaranteed, so nothing may be sent."""


def with_code(text: str, code: str) -> str:
    """*text* as it is posted in a conversation, with the code the Console words it by.

    The post is stored once and read in any language, so ``posted`` in anonymize.js puts the
    page's own words in its place; elsewhere the code is what to search the guide for.
    """
    return f"{text} (code: {code})" if code else text


@dataclass(frozen=True)
class Availability:
    """Whether the mode can run for a backend; *code* and *fix* say what is missing."""

    ok: bool
    code: str = ""
    reason: str = ""
    fix: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "code": self.code, "reason": self.reason, "fix": self.fix}

    def message(self) -> str:
        parts = ["Not started: anonymization is on for this conversation, but it cannot run."]
        return with_code(" ".join([*parts, *(p for p in (self.reason, self.fix) if p)]), self.code)


@dataclass(frozen=True)
class Launch:
    """What ``create_subprocess_exec`` receives."""

    argv: Sequence[str]
    env: Mapping[str, str] | None
    cwd: str | None


_MISSING = Availability(
    False,
    NOT_INSTALLED,
    "This version has no anonymizing relay yet.",
    "Update the relay, or turn anonymization off for this conversation.",
)


async def availability(
    backend: str, execution_mode: str | None = None, *, folder: str | None = None
) -> Availability:
    """Whether a conversation on *backend* can run anonymized right now.

    *folder* is where it runs: settings kept in a project can stand in the way too.
    """
    check = getattr(privacy, "anonymization_availability", None)
    if check is None:
        return _MISSING
    try:
        found = await check(backend=backend, execution_mode=execution_mode, cwd=folder)
    except Exception as exc:
        logger.exception("anonymize: the availability check failed")
        return Availability(False, CHECK_FAILED, f"The check failed ({type(exc).__name__}).")
    return Availability(bool(found.available), found.code, found.reason or "", found.fix or "")


def apply(runner: Any, decision: Decision) -> None:
    """Tell *runner* whether this launch is anonymized; raises when On cannot be passed on."""
    if not hasattr(runner, "anonymize"):
        if decision.on:
            raise AnonymizeUnavailableError(_MISSING.message())
        return
    runner.anonymize = decision.on
    runner.anonymize_namespace = decision.namespace if decision.on else None


@asynccontextmanager
async def launching(
    backend: str,
    argv: Sequence[str],
    *,
    env: Mapping[str, str] | None = None,
    cwd: str | None = None,
) -> AsyncIterator[Launch]:
    """The command to start for one of the relay's own model calls, anonymized when it must be.

    The process has to run inside the block. Raises :class:`AnonymizeUnavailableError` when the
    call must be anonymized and cannot be.
    """
    call = await anonymize_policy.own_call()
    if not call.on:
        yield Launch(argv, env, cwd)
        return
    if backend == "codex":
        raise AnonymizeUnavailableError("Anonymous Codex is limited to interactive turns.")
    launch = getattr(privacy, "anonymized_launch", None)
    refused = getattr(privacy, "AnonymizationRefusedError", None)
    if launch is None or refused is None:
        raise AnonymizeUnavailableError(_MISSING.reason)
    try:
        async with launch(
            backend=backend,
            argv=list(argv),
            env=dict(os.environ if env is None else env),
            cwd=cwd or os.getcwd(),
            namespace=call.namespace,
            conversation=call.conversation,
        ) as ready:
            yield Launch(ready.argv, ready.env, ready.cwd)
    except refused as exc:
        raise AnonymizeUnavailableError(str(exc)) from exc
