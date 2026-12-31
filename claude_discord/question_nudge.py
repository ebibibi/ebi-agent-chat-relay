"""Turn a question left in prose into a decision card (Issue #1926).

The Console lists decision requests (``waiting`` / ``review`` / ``action`` cards);
a question an agent writes only as text at the end of its reply is easy to miss.
When a turn ends that way — the closing line asks or requests something, and the
turn sent neither a card nor a completion candidate — the relay resumes the same
session **once** with :func:`build_nudge_prompt`: send it as a card, or, if
nothing is needed from the human, end quietly.

The detector is deliberately conservative. A missed question costs what it cost
before this module existed; a false positive costs a whole extra turn on every
matching reply, so only the closing line is read and generic sign-offs ("let me
know if anything else comes up") and pointers at existing cards are ignored.

Marks are tracked in memory per thread (:func:`note_marked`, called by the
control-plane API whenever a thread is marked). A restart mid-turn forgets them,
which can only make the relay skip a nudge's precondition check in the safe
direction: the nudged agent is told to do nothing when a card already exists.

``CCDB_QUESTION_NUDGE=0`` (or ``off``/``false``/``no``) turns it off.
"""

from __future__ import annotations

import logging
import os
import re
import time
import unicodedata
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

__all__ = [
    "ENV_VAR",
    "NUDGE_HEADER",
    "build_nudge_prompt",
    "closing_line",
    "enabled",
    "marked_since",
    "note_marked",
    "note_withheld",
    "open_card_titles",
    "set_open_card_probe",
    "clear_open_card_probe",
    "wants_human",
    "withheld_since",
]

ENV_VAR = "CCDB_QUESTION_NUDGE"
NUDGE_HEADER = "[QUESTION LEFT IN TEXT — automatic follow-up]"
#: The longest closing line considered: a question is short; a long line is prose.
MAX_LINE_CHARS = 400
QUOTE_CHARS = 200

_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
# Characters stripped from the end before matching: emoji, closing punctuation, markup.
_TRAILING = set(" \t!！。．.…~〜～)）]】」』*_`'\"”’ｗ")
_LIST_PREFIX = re.compile(r"^(?:[-*+・]\s+|\d+[.)]\s+|>\s*)")

_QUESTION_MARK = re.compile(r"[?？]$")
_JA_QUESTION = re.compile(r"(?:ます|ましょう|でしょう|ません|しよう|おこう|やろう|です)か$")
_JA_ASK_END = re.compile(
    r"(?:"
    r"お願い(?:します|しますね|ね|したい|できますか|できれば)?"
    r"|ください(?:ね|な)?"
    r"|(?:教えて|言って|知らせて|指示して|決めて|選んで|返事して|返信して)(?:ね|ほしい|欲しい|もらえる|くれる)?"
    r")$"
)
_JA_ASK_CONDITIONAL = re.compile(
    r"(?:もらえれば|くれれば|いただければ|もらえたら|くれたら|いただけたら|したければ)"
    r".{0,30}"
    r"(?:進めます|やります|対応します|続けます|動きます|着手します|実行します|します|できます)$"
)
_EN_ASK = re.compile(
    r"\b(?:let me know|would you like|do you want|shall i|should i|tell me|"
    r"please (?:confirm|reply|decide|approve|choose|publish|send|sign in|review|check))\b",
    re.I,
)
# Closing lines that are not an ask: a generic sign-off, or a pointer at a card
# that already exists (a parent telling its human to answer a child's card).
_NOT_AN_ASK = re.compile(
    r"何かあれば|なにかあれば|ほかに|他に(?:何|なに)?か|気になる(?:点|こと)|質問があれば|"
    r"ご注意|ご参考|カード|パネル|\bcards?\b|\bpanel\b|decision request|"
    r"\bif (?:you )?(?:have|need) any|\banything else\b|\bany (?:other )?questions\b",
    re.I,
)
_HEADING = re.compile(r"^#{1,6}\s")
# A subtext note ("-# ...") or a horizontal rule is relay chrome, not the reply's end.
_CHROME = re.compile(r"^(?:-#\s|-{3,}$|_{3,}$|\*{3,}$)")


def enabled() -> bool:
    """On unless the deployment turned it off."""
    raw = os.environ.get(ENV_VAR, "").strip().lower()
    return raw not in {"0", "off", "false", "no"}


def _strip_trailing(line: str) -> str:
    out = line.rstrip()
    while out:
        ch = out[-1]
        if ch in _TRAILING or unicodedata.category(ch) in {"So", "Sk", "Cf", "Mn", "Zs"}:
            out = out[:-1]
            continue
        break
    return out


def closing_line(text: str | None) -> str:
    """The last line of prose in *text*, without markup or trailing emoji; ``""`` if none."""
    if not text:
        return ""
    body = _FENCE.sub("\n", text)
    for raw in reversed(body.splitlines()):
        line = raw.strip()
        if not line or _CHROME.match(line):
            continue
        if _HEADING.match(line):
            return ""
        line = _LIST_PREFIX.sub("", line).replace("**", "").strip()
        return line
    return ""


def wants_human(text: str | None) -> bool:
    """Whether *text* ends by asking or requesting something of the human."""
    line = closing_line(text)
    if not line or len(line) > MAX_LINE_CHARS:
        return False
    if _NOT_AN_ASK.search(line):
        return False
    stripped = _strip_trailing(line)
    if not stripped:
        return False
    if _QUESTION_MARK.search(stripped):
        return True
    return bool(
        _JA_QUESTION.search(stripped)
        or _JA_ASK_END.search(stripped)
        or _JA_ASK_CONDITIONAL.search(stripped)
        or _EN_ASK.search(stripped)
    )


def build_nudge_prompt(final_text: str, *, next_step: str | None = None) -> str:
    """The one automatic follow-up. Framed so it is never mistaken for the human.

    *next_step*: the choices of :mod:`claude_discord.turn_settlement` when the turn also
    left the conversation without one, so that both are asked in this single follow-up.
    """
    quoted = closing_line(final_text)[:QUOTE_CHARS]
    otherwise = (
        "send nothing and end the turn with one short line.\n"
        if next_step is None
        else f"say what happens next instead, by setting exactly one of these:\n{next_step}\n"
    )
    return (
        f"{NUDGE_HEADER}\n"
        "This is NOT from your human; the relay sends it once and never again for this turn.\n"
        f'Your reply ended with a question or a request to the human: "{quoted}"\n'
        "but this turn sent no decision request card and no completion candidate. "
        "A question left in the text is easy to miss: the Console lists only cards.\n"
        "- If the human really has to answer, look at something, or do something, send it "
        'now as a decision request on the matching marker (waiting / review / action, see "'
        'Asking the user") and end the turn with one short line.\n'
        "- If nothing is needed from them (the question was rhetorical, you already have the "
        f"answer, or a card for it is already open), {otherwise}"
        "Do not repeat your previous reply and do not start new work."
    )


# --- marks made during a turn -------------------------------------------------

_marked_at: dict[int, float] = {}


def note_marked(thread_id: int, *, now: float | None = None) -> None:
    """A card or an outcome marker was set on *thread_id* (any of the mark endpoints)."""
    _marked_at[int(thread_id)] = time.monotonic() if now is None else now


def marked_since(thread_id: int, since: float) -> bool:
    """Whether *thread_id* was marked at or after monotonic time *since*."""
    at = _marked_at.get(int(thread_id))
    return at is not None and at >= since


_withheld_at: dict[int, float] = {}


def note_withheld(thread_id: int, *, now: float | None = None) -> None:
    """A bare ❓ was not applied because a wait is active (#2427).

    A wait normally keeps the nudge quiet. After a withheld ❓ it must not: if the reply does
    end with a question, the nudge is the only thing left that turns it into a card.
    """
    _withheld_at[int(thread_id)] = time.monotonic() if now is None else now


def withheld_since(thread_id: int, since: float) -> bool:
    """Whether a bare ❓ on *thread_id* was withheld at or after monotonic time *since*."""
    at = _withheld_at.get(int(thread_id))
    return at is not None and at >= since


# --- open cards, for the end-of-turn ping -------------------------------------

OpenCardProbe = Callable[[int], Awaitable[list[str] | None]]
_probe: OpenCardProbe | None = None


def set_open_card_probe(probe: OpenCardProbe | None) -> None:
    """Install the lookup of a thread's open card titles (the API server does)."""
    global _probe  # noqa: PLW0603
    _probe = probe


def clear_open_card_probe(probe: OpenCardProbe) -> None:
    """Uninstall *probe*, unless another server has installed its own since."""
    global _probe  # noqa: PLW0603
    if _probe == probe:
        _probe = None


async def open_card_titles(thread_id: int) -> list[str] | None:
    """Titles of the thread's open cards; ``None`` when no card store is wired."""
    probe = _probe
    if probe is None:
        return None
    try:
        return await probe(thread_id)
    except Exception:
        logger.exception("open cards of thread %d could not be read", thread_id)
        return None
