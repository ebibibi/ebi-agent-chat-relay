"""Local-LLM leftover inspector.

The model here has exactly one job: look at *already anonymized* text and point
at proper nouns the rules did not cover. It never rewrites anything — if it
did, the substitution would stop being deterministic and the answer could no
longer be restored.

Transport is plain ``urllib`` against an Ollama-compatible endpoint, run in a
worker thread (see ``local_llm.py``). No new dependency, and no network call
that isn't the local one the operator configured.

Contrast with ``answerability.py``, which shares the transport and reverses the
failure direction: an unreachable inspector must block, because the harm it
guards against is a real name leaving the machine.
"""

from __future__ import annotations

import dataclasses
import logging
import unicodedata
from dataclasses import dataclass

from .local_llm import OLLAMA, TRANSPORT_ERRORS, chat_json, extract_json_object

logger = logging.getLogger(__name__)

__all__ = ["LocalLlmInspector", "InspectionResult", "Suspect"]

# Longer than any name worth finding, so one that straddles a cut is whole in a piece.
PIECE_OVERLAP = 200

# Stand-alone voicing marks, which NFKC turns into a space plus a mark.
_VOICING = {"\uff9e": "\u3099", "\uff9f": "\u309a", "\u309b": "\u3099", "\u309c": "\u309a"}

_SYSTEM_PROMPT = (
    "You are a privacy leak detector. You are given text that has ALREADY been "
    "anonymized by a rule-based system. Your only job is to list identifiers "
    "that still look like they belong to a REAL organization: company names, "
    "person names, internal hostnames, domain names, project code names, "
    "account names, license keys.\n"
    "Placeholder tokens such as org-001, person-002, host-003, "
    "example-001.invalid, 203.0.113.x are the anonymizer's own output — never "
    "report those.\n"
    "Generic technology names (Windows, Azure, Python, Kubernetes, GitHub) are "
    "NOT identifiers — never report those.\n"
    'Reply with JSON only: {"suspects": [{"value": "...", "kind": "...", '
    '"reason": "..."}]}. Empty list if the text is clean.'
)


@dataclass(frozen=True)
class Suspect:
    """A term the local model thinks still identifies someone."""

    value: str
    kind: str = ""
    reason: str = ""


@dataclass(frozen=True)
class InspectionResult:
    """Outcome of one inspection pass."""

    suspects: tuple[Suspect, ...] = ()
    available: bool = True
    error: str | None = None
    model: str = ""

    @property
    def clean(self) -> bool:
        """True only when the inspector ran *and* found nothing."""
        return self.available and not self.suspects

    def summary(self) -> str:
        if not self.available:
            return f"inspector unavailable: {self.error}"
        if not self.suspects:
            return "clean"
        return ", ".join(f"{s.value} ({s.kind})" for s in self.suspects)


class LocalLlmInspector:
    """Asks a model the operator runs to find replacement misses."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "qwen3:4b",
        timeout_seconds: float = 30.0,
        max_chars: int = 12000,
        api: str = OLLAMA,
        api_key: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_chars = max_chars
        self.api = api
        self._api_key = api_key

    async def inspect(self, text: str) -> InspectionResult:
        """Inspect all of ``text``; never raises — failures come back as ``available=False``.

        Text longer than the model's budget goes out in overlapping pieces. One
        piece that could not be read makes the whole result unavailable: a
        partial inspection that says "clean" is the leak this class guards against.
        """
        if not text.strip():
            return InspectionResult(model=self.model)
        found: dict[str, Suspect] = {}
        folded = _folded(text)
        dropped = 0
        for piece in overlapping_pieces(text, self.max_chars):
            try:
                raw = await chat_json(
                    base_url=self.base_url,
                    model=self.model,
                    system=_SYSTEM_PROMPT,
                    user=piece,
                    timeout_seconds=self.timeout_seconds,
                    max_chars=self.max_chars,
                    api=self.api,
                    api_key=self._api_key,
                )
            except TRANSPORT_ERRORS as exc:
                logger.warning("Local inspector unreachable at %s: %s", self.base_url, exc)
                return self._unavailable(str(exc))
            except Exception as exc:  # noqa: BLE001 - inspector must never break a run
                logger.exception("Local inspector failed")
                return self._unavailable(str(exc))
            suspects = _parse_suspects(raw)
            if suspects is None:
                logger.warning("Local inspector %s returned an unusable reply", self.model)
                return self._unavailable("the inspector's reply was not a list of suspects")
            for suspect in suspects:
                # Hallucination guard: a suspect that does not occur in the text
                # is the model inventing work for a human. Drop it. One that is
                # only spelled differently is real, and is reported as written.
                spellings = _find_folded(suspect.value, text, folded)
                for spelling in spellings:
                    found.setdefault(spelling, dataclasses.replace(suspect, value=spelling))
                dropped += not spellings
        if dropped:
            logger.info("Inspector proposed %d suspect(s) absent from the text", dropped)
        return InspectionResult(suspects=tuple(found.values()), model=self.model)

    def _unavailable(self, error: str) -> InspectionResult:
        return InspectionResult(available=False, error=error, model=self.model)


def overlapping_pieces(text: str, size: int) -> list[str]:
    """``text`` in pieces of at most ``size``, each repeating the end of the last.

    The overlap is what keeps a name that straddles a cut whole in one piece.
    """
    if len(text) <= size:
        return [text]
    overlap = min(PIECE_OVERLAP, size // 4)
    return [text[i : i + size] for i in range(0, len(text) - overlap, size - overlap)]


def find_as_written(value: str, text: str) -> tuple[str, ...]:
    """Every spelling of ``value`` in ``text``, ignoring case, width and spacing."""
    return _find_folded(value, text, _folded(text))


def _find_folded(value: str, text: str, folded: list[tuple[str, int]]) -> tuple[str, ...]:
    wanted = "".join(char for char, _ in _folded(value))
    if not wanted:
        return ()
    haystack = "".join(char for char, _ in folded)
    spellings: dict[str, None] = {}
    start = haystack.find(wanted)
    while start != -1:
        first, last = folded[start][1], folded[start + len(wanted) - 1][1]
        end = last + 1
        while end < len(text) and unicodedata.combining(text[end]):
            end += 1
        spellings[text[first:end]] = None
        start = haystack.find(wanted, start + 1)
    return tuple(spellings)


def _folded(text: str) -> list[tuple[str, int]]:
    """Comparable characters of ``text``, each with its position in ``text``.

    Fully decomposed, so a composed letter, a decomposed one and a half-width
    kana with its separate voicing mark all compare equal.
    """
    return [
        (char, index)
        for index, original in enumerate(text)
        for char in unicodedata.normalize(
            "NFKD", unicodedata.normalize("NFKC", _VOICING.get(original, original)).casefold()
        )
        if not char.isspace()
    ]


def _parse_suspects(raw: str) -> tuple[Suspect, ...] | None:
    """Parse the model's JSON reply, tolerating fenced or padded output.

    ``None`` means the reply says nothing about the text, which is not the same
    as an empty list and must not be reported as one.
    """
    data = extract_json_object(raw)
    entries = data.get("suspects") if data is not None else None
    if not isinstance(entries, list):
        return None
    suspects: list[Suspect] = []
    for entry in entries:
        if isinstance(entry, str):
            suspects.append(Suspect(value=entry.strip()))
        elif isinstance(entry, dict) and isinstance(entry.get("value"), str):
            suspects.append(
                Suspect(
                    value=entry["value"].strip(),
                    kind=str(entry.get("kind", "")).strip(),
                    reason=str(entry.get("reason", "")).strip(),
                )
            )
        else:
            return None
    return tuple(s for s in suspects if s.value)
