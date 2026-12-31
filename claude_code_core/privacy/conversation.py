"""What one conversation has sent, and what has already been inspected.

Nothing here stores text a person wrote. A text is remembered by a keyed digest
(HMAC with a key that stays in a private file), next to the number of table
entries it was rendered with. That pair is enough to send the same bytes again:
a changed past would discard the provider's prompt cache and invalidate signed
thinking.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import itertools
import json
import logging
import os
import secrets
import threading
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from .chunks import chunks
from .detector import Detector
from .mapping import write_private
from .names import NameTable
from .terms import Term, refine_all

logger = logging.getLogger(__name__)

__all__ = ["Conversation", "Digester", "InspectionMemory", "canonical"]

_REMEMBERED_INSPECTIONS = 200_000
_REMEMBER_EVERY = 8


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class Digester:
    """Keyed digests, so the stored files cannot be tested against guessed text."""

    def __init__(self, key: bytes) -> None:
        self._key = key

    @classmethod
    def from_file(cls, path: Path) -> Digester:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(f".{os.getpid()}.tmp")
            write_private(temporary, secrets.token_hex(32))
            try:
                os.link(temporary, path)  # the first process to get here wins
            except FileExistsError:
                pass
            except OSError:  # no hard links on this file system
                os.replace(temporary, path)
            temporary.unlink(missing_ok=True)
        return cls(bytes.fromhex(path.read_text(encoding="ascii").strip()))

    def __call__(self, kind: str, text: str) -> str:
        message = f"{kind}\x00{text}".encode("utf-8", "surrogatepass")
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()[:32]


class InspectionMemory:
    """Digests of chunks a detector has read. An append-only file of hex lines."""

    def __init__(self, path: Path | None) -> None:
        self._path = path
        self._lock = threading.Lock()
        # Concurrent launches share this memory and a single detector worker.
        # Let the next batch see the previous batch's completed inspection.
        self.batch_lock = asyncio.Lock()
        self._seen: dict[str, None] = {}
        if path is not None and path.exists():
            lines = path.read_text(encoding="ascii", errors="ignore").split()
            self._seen = dict.fromkeys(lines[-_REMEMBERED_INSPECTIONS:])
            if len(lines) > _REMEMBERED_INSPECTIONS:
                write_private(path, "\n".join(self._seen) + "\n")

    def __contains__(self, digest: str) -> bool:
        return digest in self._seen

    def add(self, digests: Iterable[str]) -> None:
        with self._lock:
            new = [d for d in dict.fromkeys(digests) if d not in self._seen]
            self._seen.update(dict.fromkeys(new))
            if new and self._path is not None:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                descriptor = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                with os.fdopen(descriptor, "a", encoding="ascii") as handle:
                    handle.write("\n".join(new) + "\n")


class Conversation:
    """Renders and restores the texts of one conversation, always the same way."""

    def __init__(
        self,
        *,
        names: NameTable,
        detector: Detector,
        digest: Digester,
        clean: InspectionMemory,
        inspected: InspectionMemory,
        path: Path | None = None,
    ) -> None:
        self.names = names
        self.detector = detector
        self._digest = digest
        # Chunks without a name are clean for everyone. A chunk with names is
        # done only where those names were learned, which is this namespace.
        self._clean = clean
        self._inspected = inspected
        self._path = path
        self._lock = asyncio.Lock()
        self._versions: dict[str, int] = {}
        self._generated: dict[str, Any] = {}
        self._signatures: set[str] = set()
        self._changed = False
        if path is not None and path.exists():
            state = json.loads(path.read_text(encoding="utf-8"))
            self._versions = {str(k): int(v) for k, v in state["versions"].items()}
            self._generated = dict(state["generated"])
            self._signatures = set(state["signatures"])

    # ------------------------------------------------------------ outbound

    async def inspect(self, texts: Sequence[str]) -> int:
        """Learn the names in every text not sent before. Returns the chunks read.

        Raises :class:`~.detector.DetectorError`; the caller must then not send.
        """
        fresh = [t for t in dict.fromkeys(texts) if t.strip() and not self._is_sent(t)]
        async with self._lock:
            # The dictionary and fixed shapes first: they know what kind a name is.
            self.names.learn_fixed(fresh)
            read = await self._detect(fresh)
            self.names.scan(fresh)
        return read

    async def _detect(self, texts: list[str]) -> int:
        pending: dict[str, str] = {}
        for text in texts:
            for chunk in chunks(text):
                digest = self._digest(self.detector.fingerprint, chunk.text)
                if digest not in self._clean and digest not in self._inspected:
                    pending[digest] = chunk.text
        read = 0
        for batch in itertools.batched(pending.items(), _REMEMBER_EVERY):
            async with self._clean.batch_lock:
                # Names are only reusable within the same namespace. Clean
                # chunks can be shared across namespaces as before.
                still = [
                    (d, c) for d, c in batch if d not in self._clean and d not in self._inspected
                ]
                if still:
                    await self._detect_batch(still)
                    read += len(still)
        return read

    async def _detect_batch(self, batch: list[tuple[str, str]]) -> None:
        """Inspect a few chunks and remember them, so an interruption loses little."""
        found = await self.detector.detect([chunk for _, chunk in batch])
        clean: list[str] = []
        named: list[str] = []
        for (digest, chunk), findings in zip(batch, found, strict=True):
            terms = refine_all(((f.value, f.category) for f in findings), chunk, known=self.names)
            await self._read_names(terms)
            self.names.learn(terms)
            (named if terms else clean).append(digest)
        self._clean.add(clean)
        self._inspected.add(named)

    async def _read_names(self, terms: Sequence[Term]) -> None:
        """Find out how new names are read, so a login of the same name is recognised."""
        unread = self.names.unread(terms)
        if unread:
            readings = await self.detector.readings(unread)
            self.names.learn_readings(dict(zip(unread, readings, strict=True)))

    def render(self, text: str) -> str:
        """``text`` as it is sent: as last time, or with every name known now."""
        key = self._digest("text", text)
        version = self._versions.get(key)
        if version is None:
            version = self._versions[key] = self.names.version
            self._changed = True
        return self.names.render(text, version)

    def leftovers(self, text: str) -> int:
        """Names in ``text`` that were learned only after it was first sent."""
        version = self._versions.get(self._digest("text", text), self.names.version)
        return 0 if version == self.names.version else self.names.leftovers(text, version)

    def _is_sent(self, text: str) -> bool:
        return self._digest("text", text) in self._versions

    # ------------------------------------------------------------- inbound

    def remember_generated(self, restored: str, raw: str) -> None:
        """Note a text the model wrote, so it goes back exactly as it was written.

        It came from the provider, so there is nothing in it to inspect.
        """
        key = self._digest("text", restored)
        if key in self._versions:
            if self.names.render(restored, self._versions[key]) == raw:
                return
        elif self.names.render(restored) == raw:
            self._versions[key] = self.names.version
            self._changed = True
            return
        self.remember_generated_value(restored, raw)

    def remember_generated_value(self, restored: str, raw: Any) -> None:
        self._generated[self._digest("generated", restored)] = raw
        self._changed = True

    def generated(self, restored: str) -> Any | None:
        """What the model wrote for ``restored``, when rendering would differ."""
        return self._generated.get(self._digest("generated", restored))

    def remember_signature(self, signature: str) -> None:
        self._signatures.add(self._digest("signature", signature))
        self._changed = True

    def has_signature(self, signature: str) -> bool:
        """Whether signed thinking was produced from anonymized text."""
        return self._digest("signature", signature) in self._signatures

    # --------------------------------------------------------- persistence

    def save(self) -> None:
        if self._path is None or not self._changed:
            return
        state = {
            "versions": self._versions,
            "generated": self._generated,
            "signatures": sorted(self._signatures),
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        write_private(temporary, json.dumps(state, ensure_ascii=False))
        os.replace(temporary, self._path)
        self._changed = False
