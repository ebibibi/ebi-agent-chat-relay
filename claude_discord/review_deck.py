"""Review decks: many small visual checks a person swipes through, answered as one result.

A decision request (ADR-0024) asks one question of someone who has forgotten the matter. A
review deck is the opposite shape: an agent that finished work asks a person to *look* at
many small things — a screenshot, a rendered page, a sentence — and say "fine" or "not
fine, because…" to each. The person goes through the cards one at a time on a phone; the
answers go back to the thread as one message carrying a JSON result (ADR-0030).

Everything here is a deterministic check, like the decision request's: a deck that misses a
part or runs long is refused with every problem listed, so the agent rewrites it in the same
turn. The same functions build the result the agent receives, so its shape lives in one
place.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

#: The reasons a card offers when it names none. Codes, so the result is stable whatever the
#: Console's language; the Console shows each in the person's language.
DEFAULT_REASONS = ("layout", "wording", "spec", "data", "other")

VERDICT_APPROVE = "approve"
VERDICT_REJECT = "reject"
#: Neither approve nor reject: the person wrote an instruction about this card instead.
VERDICT_INSTRUCT = "instruct"
VERDICTS = (VERDICT_APPROVE, VERDICT_REJECT, VERDICT_INSTRUCT)

#: Where the Console serves files uploaded for decks (``/api/reviews/files``).
FILES_PREFIX = "/console/api/reviews/files/"

MAX_CARDS = 50
MAX_TITLE = 120
MAX_CHECK = 500
MAX_MARKDOWN = 20_000
MAX_HTML = 100_000
MAX_URL = 2_000
MAX_REASONS = 8
MAX_REASON = 40
MAX_INTRO = 1_000
MAX_COMMENT = 500
MAX_INSTRUCTIONS = 4_000
MAX_KEY = 40

_ID = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_KEY = re.compile(r"[A-Za-z0-9_.:-]{1,40}")
_FILE_URL = re.compile(r"/console/api/reviews/files/[0-9a-f]{32}/[^/?#]+")
_DECK_FIELDS = frozenset({"title", "intro", "key", "reasons", "cards"})
_CARD_FIELDS = frozenset({"id", "title", "check", "image", "markdown", "html", "url", "reasons"})
_ANSWER_FIELDS = frozenset({"card_id", "verdict", "reasons", "comment"})

FORMAT = (
    'POST /api/threads/{thread_id}/reviews {"title": "...", "intro": "optional", '
    '"key": "optional, replaces your open deck with the same key", '
    '"reasons": ["optional default reasons"], "cards": [{"id": "stable-id", "title": "...", '
    '"check": "what to look at", "image": "https URL or an uploaded file URL", '
    '"markdown": "..." or "html": "...", "url": "https link to open", '
    '"reasons": ["optional, this card only"]}]}'
)


class ReviewDeckError(ValueError):
    """A deck or a submission the Console cannot take. ``problems`` lists every reason."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass(frozen=True)
class ReviewCard:
    id: str
    title: str
    check: str
    reasons: tuple[str, ...]
    image: str = ""
    markdown: str = ""
    html: str = ""
    url: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "check": self.check,
            "reasons": list(self.reasons),
            "image": self.image,
            "markdown": self.markdown,
            "html": self.html,
            "url": self.url,
        }


@dataclass(frozen=True)
class ReviewDeckSpec:
    title: str
    cards: tuple[ReviewCard, ...]
    intro: str = ""
    key: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "intro": self.intro,
            "key": self.key,
            "cards": [c.as_dict() for c in self.cards],
        }


@dataclass(frozen=True)
class ReviewAnswer:
    card_id: str
    verdict: str
    reasons: tuple[str, ...] = ()
    comment: str = ""


@dataclass(frozen=True)
class ReviewSubmission:
    answers: tuple[ReviewAnswer, ...]
    instructions: str = ""
    unreviewed: tuple[str, ...] = field(default=())


def refusal(error: ReviewDeckError) -> dict[str, Any]:
    """The 400 body: what is wrong, and the format to rewrite against."""
    return {
        "error": "The review deck was refused; rewrite it and send it again",
        "problems": error.problems,
        "format": FORMAT,
    }


def _text(raw: Any, name: str, limit: int, problems: list[str], *, required: bool = False) -> str:
    if raw is None or raw == "":
        if required:
            problems.append(f"{name} is required")
        return ""
    if not isinstance(raw, str):
        problems.append(f"{name} must be a string")
        return ""
    text = raw.strip()
    if required and not text:
        problems.append(f"{name} is required")
    if len(text) > limit:
        problems.append(f"{name} is over {limit} characters")
    return text


def _reasons(raw: Any, name: str, problems: list[str]) -> tuple[str, ...] | None:
    """The listed reasons, or None when none were given."""
    if raw is None:
        return None
    if not isinstance(raw, list) or not raw:
        problems.append(f"{name} must be a non-empty list of strings")
        return None
    if len(raw) > MAX_REASONS:
        problems.append(f"{name} has more than {MAX_REASONS} entries")
    seen: list[str] = []
    for i, reason in enumerate(raw):
        text = _text(reason, f"{name}[{i}]", MAX_REASON, problems, required=True)
        if text and text not in seen:
            seen.append(text)
    return tuple(seen)


def _image(raw: Any, name: str, problems: list[str]) -> str:
    url = _text(raw, name, MAX_URL, problems)
    if not url:
        return ""
    if _FILE_URL.fullmatch(url):
        return url
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        problems.append(f"{name} must be an https URL or a file uploaded to /api/reviews/files")
        return ""
    return url


def _link(raw: Any, name: str, problems: list[str]) -> str:
    url = _text(raw, name, MAX_URL, problems)
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        problems.append(f"{name} must be an http or https URL")
        return ""
    return url


def _card(
    raw: Any, index: int, defaults: tuple[str, ...], problems: list[str]
) -> ReviewCard | None:
    name = f"cards[{index}]"
    if not isinstance(raw, dict):
        problems.append(f"{name} must be an object")
        return None
    unknown = sorted(set(raw) - _CARD_FIELDS)
    if unknown:
        problems.append(f"{name} has unknown fields: {', '.join(unknown)}")
    card_id = raw.get("id")
    if not isinstance(card_id, str) or not _ID.fullmatch(card_id):
        problems.append(f"{name}.id must be 1-64 letters, digits, '_', '.', ':' or '-'")
        card_id = ""
    title = _text(raw.get("title"), f"{name}.title", MAX_TITLE, problems, required=True)
    check = _text(raw.get("check"), f"{name}.check", MAX_CHECK, problems, required=True)
    image = _image(raw.get("image"), f"{name}.image", problems)
    markdown = _text(raw.get("markdown"), f"{name}.markdown", MAX_MARKDOWN, problems)
    html = _text(raw.get("html"), f"{name}.html", MAX_HTML, problems)
    if markdown and html:
        problems.append(f"{name} has both markdown and html; send one")
    url = _link(raw.get("url"), f"{name}.url", problems)
    reasons = _reasons(raw.get("reasons"), f"{name}.reasons", problems)
    return ReviewCard(
        id=card_id,
        title=title,
        check=check,
        reasons=reasons or defaults,
        image=image,
        markdown=markdown,
        html=html,
        url=url,
    )


def parse_deck(body: Any) -> ReviewDeckSpec:
    """The deck *body* describes, or :class:`ReviewDeckError` with every problem."""
    if not isinstance(body, dict):
        raise ReviewDeckError(["the body must be a JSON object"])
    problems: list[str] = []
    unknown = sorted(set(body) - _DECK_FIELDS)
    if unknown:
        problems.append(f"unknown fields: {', '.join(unknown)}")
    title = _text(body.get("title"), "title", MAX_TITLE, problems, required=True)
    intro = _text(body.get("intro"), "intro", MAX_INTRO, problems)
    key = body.get("key") or ""
    if key and (not isinstance(key, str) or not _KEY.fullmatch(key)):
        problems.append(f"key must be 1-{MAX_KEY} letters, digits, '_', '.', ':' or '-'")
        key = ""
    defaults = _reasons(body.get("reasons"), "reasons", problems) or DEFAULT_REASONS
    raw_cards = body.get("cards")
    cards: list[ReviewCard] = []
    if not isinstance(raw_cards, list) or not raw_cards:
        problems.append("cards must be a non-empty list")
    else:
        if len(raw_cards) > MAX_CARDS:
            problems.append(f"cards has more than {MAX_CARDS} entries; split the deck")
        for i, raw in enumerate(raw_cards[:MAX_CARDS]):
            card = _card(raw, i, defaults, problems)
            if card is not None:
                cards.append(card)
        ids = [c.id for c in cards if c.id]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            problems.append(f"card ids must be unique: {', '.join(dupes)}")
    if problems:
        raise ReviewDeckError(problems)
    return ReviewDeckSpec(title=title, cards=tuple(cards), intro=intro, key=str(key))


def _answer(raw: Any, index: int, cards: dict[str, ReviewCard], problems: list[str]) -> Any:
    name = f"answers[{index}]"
    if not isinstance(raw, dict):
        problems.append(f"{name} must be an object")
        return None
    unknown = sorted(set(raw) - _ANSWER_FIELDS)
    if unknown:
        problems.append(f"{name} has unknown fields: {', '.join(unknown)}")
    card = cards.get(str(raw.get("card_id") or ""))
    if card is None:
        problems.append(f"{name}.card_id is not a card of this deck")
        return None
    verdict = raw.get("verdict")
    if verdict not in VERDICTS:
        problems.append(f"{name}.verdict must be one of {', '.join(VERDICTS)}")
        return None
    comment = _text(raw.get("comment"), f"{name}.comment", MAX_COMMENT, problems)
    reasons: tuple[str, ...] = ()
    raw_reasons = raw.get("reasons") or []
    if not isinstance(raw_reasons, list):
        problems.append(f"{name}.reasons must be a list")
    elif verdict == VERDICT_REJECT:
        unknown_reasons = [r for r in raw_reasons if r not in card.reasons]
        if unknown_reasons:
            problems.append(f"{name}.reasons are not offered by the card")
        reasons = tuple(dict.fromkeys(r for r in raw_reasons if r in card.reasons))
        if not reasons and not comment:
            problems.append(f"{name}: sending back needs a reason or a comment")
    elif raw_reasons:
        problems.append(f"{name}.reasons go with a reject only")
    if verdict == VERDICT_INSTRUCT and not comment:
        problems.append(f"{name}: an instruction needs its text in comment")
    return ReviewAnswer(card_id=card.id, verdict=verdict, reasons=reasons, comment=comment)


def parse_submission(body: Any, cards: list[ReviewCard]) -> ReviewSubmission:
    """What the person sent for a deck with *cards*: one answer per card at most."""
    if not isinstance(body, dict):
        raise ReviewDeckError(["the body must be a JSON object"])
    by_id = {c.id: c for c in cards}
    problems: list[str] = []
    raw_answers = body.get("answers")
    if not isinstance(raw_answers, list):
        raise ReviewDeckError(["answers must be a list"])
    answers: list[ReviewAnswer] = []
    for i, raw in enumerate(raw_answers):
        answer = _answer(raw, i, by_id, problems)
        if answer is not None:
            answers.append(answer)
    ids = [a.card_id for a in answers]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        problems.append(f"one answer per card: {', '.join(dupes)}")
    instructions = _text(body.get("instructions"), "instructions", MAX_INSTRUCTIONS, problems)
    if not answers and not instructions:
        problems.append("nothing to send: answer a card or write an instruction")
    if problems:
        raise ReviewDeckError(problems)
    answered = set(ids)
    order = {c.id: i for i, c in enumerate(cards)}
    answers.sort(key=lambda a: order[a.card_id])
    return ReviewSubmission(
        answers=tuple(answers),
        instructions=instructions,
        unreviewed=tuple(c.id for c in cards if c.id not in answered),
    )


def build_result(
    deck_id: str, spec: ReviewDeckSpec, submission: ReviewSubmission
) -> dict[str, Any]:
    """The JSON the agent receives. Its shape is documented in ``docs/review-decks.md``."""
    titles = {c.id: c.title for c in spec.cards}
    counts = {v: 0 for v in VERDICTS}
    for answer in submission.answers:
        counts[answer.verdict] += 1
    return {
        "type": "review_result",
        "deck_id": deck_id,
        "key": spec.key,
        "title": spec.title,
        "complete": not submission.unreviewed,
        "counts": {**counts, "unreviewed": len(submission.unreviewed)},
        "answers": [
            {
                "card_id": a.card_id,
                "title": titles.get(a.card_id, ""),
                "verdict": a.verdict,
                "reasons": list(a.reasons),
                "comment": a.comment,
            }
            for a in submission.answers
        ],
        "unreviewed": list(submission.unreviewed),
        "instructions": submission.instructions,
    }


def result_message(result: dict[str, Any]) -> str:
    """The message the thread receives: one line for a person, then the JSON for the agent."""
    counts = result["counts"]
    total = sum(counts.values())
    head = (
        f'🃏 Review deck "{result["title"]}" answered: {counts[VERDICT_APPROVE]} approved, '
        f"{counts[VERDICT_REJECT]} sent back, {counts[VERDICT_INSTRUCT]} with an instruction"
    )
    if counts["unreviewed"]:
        head += f", {counts['unreviewed']} of {total} not reviewed (sent early)"
    body = json.dumps(result, ensure_ascii=False, indent=2)
    return (
        f"{head}.\nContinue from this result: fix what was sent back, follow the instructions, "
        f"and ask again with a new deck if a change needs another look.\n\n```json\n{body}\n```"
    )


def agent_guide() -> str:
    """The system-prompt section next to the decision request guide."""
    return (
        "## Asking the user to look: review decks\n"
        "When you need a person to eyeball several things (screenshots, rendered pages, "
        "wording), do not list them in a decision card: send a review deck. The Console shows "
        "the cards one at a time on a phone; the person swipes right to approve, left to send "
        "back with a reason, or writes an instruction. "
        '`curl -s -X POST "$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/reviews" '
        '-H "Content-Type: application/json" --data-binary @deck.json` with '
        '`{"title", "cards": [{"id", "title", "check": what to look at, and any of "image" '
        '(https or a file from POST /api/reviews/files), "markdown" or "html" (shown '
        'sandboxed, no scripts), "url"}]}`. Keep one check per card. The answer arrives in '
        'this thread as a message with a ```json``` block of `"type": "review_result"`: '
        "per card `verdict` (approve, reject, instruct), `reasons`, `comment`, plus "
        "`unreviewed` and `instructions`. Give the person the link `/#review/<deck_id>` "
        "from the response. Details: docs/review-decks.md."
    )
