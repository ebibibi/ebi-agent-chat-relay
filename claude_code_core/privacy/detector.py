"""Detectors: they point at names, and never decide what replaces them (ADR-0003).

:class:`WorkerDetector` runs the CPU models in a process of their own, with their
own interpreter and packages. The relay's process stays small, a crash in a
native library cannot take it down, and the optional packages cannot conflict
with the relay's.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .inspector import LocalLlmInspector
from .rules import normalize_category

logger = logging.getLogger(__name__)

__all__ = ["Detector", "DetectorError", "Finding", "ReviewingDetector", "WorkerDetector"]

LOAD_TIMEOUT_SECONDS = 180.0
#: Texts per request to the worker. Small, so conversations take turns.
BATCH_SIZE = 4
BATCH_TIMEOUT_SECONDS = 120.0
_WORKER = Path(__file__).with_name("detector_worker.py")
_KEPT_VARIABLES = ("PATH", "HOME", "LANG", "LC_ALL", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")


class DetectorError(Exception):
    """Detection could not run, so nothing may be sent."""


@dataclass(frozen=True)
class Finding:
    value: str
    category: str


class Detector(Protocol):
    """Anything that can report the names in a text."""

    #: Changes whenever the answers may change; remembered inspections are tied to it.
    fingerprint: str

    async def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Names found in each text. Raises :class:`DetectorError` when it cannot tell."""
        ...

    async def readings(self, names: Sequence[str]) -> list[str]:
        """How each Japanese name is read, in katakana; ``""`` where unknown."""
        ...

    async def close(self) -> None:
        """Give back what it holds."""
        ...


@dataclass(frozen=True)
class WorkerCommand:
    """How to start the worker."""

    python: Path
    general_model: Path
    japanese_model: Path
    threads: int
    fingerprint: str

    @property
    def argv(self) -> list[str]:
        # -I: neither the working directory nor PYTHON* variables can add code.
        return [
            str(self.python),
            "-I",
            str(_WORKER),
            str(self.general_model),
            str(self.japanese_model),
            str(self.threads),
        ]


def worker_environment(source: Mapping[str, str]) -> dict[str, str]:
    """No credentials, and no reason to go online: the models are on disk."""
    env = {key: source[key] for key in _KEPT_VARIABLES if key in source}
    return env | {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "DO_NOT_TRACK": "1",
        "TOKENIZERS_PARALLELISM": "false",
        "CUDA_VISIBLE_DEVICES": "",
    }


class WorkerDetector:
    """The CPU models behind one long-lived subprocess, shared by all conversations.

    The process starts with the first text, is restarted after a failure by the
    next one, and is stopped after ``idle_seconds`` to give its memory back.
    """

    def __init__(self, command: WorkerCommand, *, idle_seconds: float = 900.0) -> None:
        self.fingerprint = command.fingerprint
        self._command = command
        self._idle_seconds = idle_seconds
        self._process: asyncio.subprocess.Process | None = None
        # FIFO: a conversation with a long text waits its turn after every batch.
        self._turn = asyncio.Lock()
        self._next_id = 0
        self._idle: asyncio.TimerHandle | None = None

    async def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        found: list[list[Finding]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = list(texts[start : start + BATCH_SIZE])
            reply = await self._take_turn("texts", batch)
            found += [[Finding(str(value), str(kind)) for value, kind in names] for names in reply]
        return found

    async def readings(self, names: Sequence[str]) -> list[str]:
        if not names:
            return []
        return [str(reading) for reading in await self._take_turn("names", list(names))]

    async def _take_turn(self, question: str, batch: list[str]) -> list:
        async with self._turn:
            self._cancel_idle_stop()
            try:
                reply = await self._ask(question, batch)
            except BaseException:
                # Also on cancellation: the reply still in the pipe would
                # otherwise answer the next conversation's question.
                await self._stop()
                raise
            self._schedule_idle_stop()
            return reply

    async def _ask(self, question: str, batch: list[str]) -> list:
        process = await self._ensure_started()
        assert process.stdin is not None
        self._next_id += 1
        request = json.dumps({"id": self._next_id, question: batch}) + "\n"
        try:
            process.stdin.write(request.encode())
            await process.stdin.drain()
        except OSError as exc:
            raise DetectorError("the detector stopped") from exc
        reply = await self._read(process, BATCH_TIMEOUT_SECONDS)
        found = reply.get("found")
        if reply.get("id") != self._next_id or not isinstance(found, list):
            raise DetectorError(f"the detector failed ({reply.get('error', 'unexpected reply')})")
        if len(found) != len(batch):
            raise DetectorError("the detector skipped a text")
        return found

    async def _ensure_started(self) -> asyncio.subprocess.Process:
        if self._process is not None and self._process.returncode is None:
            return self._process
        try:
            self._process = await asyncio.create_subprocess_exec(
                *self._command.argv,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                env=worker_environment(os.environ),
                cwd=str(self._command.general_model),
                limit=16 * 1024 * 1024,
            )
        except OSError as exc:
            raise DetectorError(f"the detector could not start ({type(exc).__name__})") from exc
        reply = await self._read(self._process, LOAD_TIMEOUT_SECONDS)
        if not reply.get("ready"):
            raise DetectorError(f"the detector could not start ({reply.get('error')})")
        logger.info("Anonymization detector ready: pid=%s", self._process.pid)
        return self._process

    async def _read(self, process: asyncio.subprocess.Process, timeout: float) -> dict:
        assert process.stdout is not None
        try:
            line = await asyncio.wait_for(process.stdout.readline(), timeout)
        except (TimeoutError, ValueError) as exc:
            raise DetectorError("the detector did not answer in time") from exc
        if not line:
            raise DetectorError("the detector stopped")
        try:
            reply = json.loads(line)
        except json.JSONDecodeError as exc:
            raise DetectorError("the detector sent an unreadable reply") from exc
        return reply if isinstance(reply, dict) else {}

    # ------------------------------------------------------------- lifetime

    def _cancel_idle_stop(self) -> None:
        if self._idle is not None:
            self._idle.cancel()
            self._idle = None

    def _schedule_idle_stop(self) -> None:
        self._cancel_idle_stop()
        if self._idle_seconds > 0:
            loop = asyncio.get_running_loop()
            self._idle = loop.call_later(self._idle_seconds, self._stop_if_idle)

    def _stop_if_idle(self) -> None:
        # Closing stdin ends the worker's loop; the next text starts a new one.
        if not self._turn.locked() and self._process is not None and self._process.stdin:
            logger.info("Anonymization detector idle; stopping it")
            self._process.stdin.close()
            self._process = None

    async def _stop(self) -> None:
        process, self._process = self._process, None
        if process is None or process.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await process.wait()

    async def close(self) -> None:
        self._cancel_idle_stop()
        async with self._turn:
            await self._stop()


class ReviewingDetector:
    """A second opinion on every text, from a model the operator points at.

    Both reports are used. If either cannot run, nothing is known to be complete,
    so the whole detection fails.
    """

    def __init__(self, first: Detector, reviewer: LocalLlmInspector) -> None:
        self._first = first
        self._reviewer = reviewer
        self.fingerprint = f"{first.fingerprint}+{reviewer.model}@{reviewer.base_url}"

    async def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        found = await self._first.detect(texts)
        for names, text in zip(found, texts, strict=True):
            review = await self._reviewer.inspect(text)
            if not review.available:
                raise DetectorError("the second-stage model could not inspect the text")
            names.extend(Finding(s.value, normalize_category(s.kind)) for s in review.suspects)
        return found

    async def readings(self, names: Sequence[str]) -> list[str]:
        return await self._first.readings(names)

    async def close(self) -> None:
        await self._first.close()
