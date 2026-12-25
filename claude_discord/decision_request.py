"""Decision requests: what an agent asks the person, in a form they can answer cold.

The first secretary mode built its cards from a cheap model's one-line summary of each
thread's last message. The person could not answer them: the last message of a thread is
usually a usage footer or a CI notice, and a summary of text with no explanation has no
explanation either (ADR-0024). What worked in the trial was the opposite: the agent that
asked the question writes it out, for someone who has forgotten the whole matter.

So an agent that hands the person a decision sends it in two layers:

* the **card** — always shown, at most six lines, enough to answer on its own: what to
  decide, what it is about, up to three choices (each one line, one of them recommended),
  and the deadline;
* the **detail** — folded: the seven parts of a full decision request, including the
  material to decide with (the draft text, the diff, the numbers).

Everything here is a deterministic check. No model judges a request: a request that misses
a part, runs long or offers nothing to choose is refused with every problem listed, so the
agent rewrites it in the same turn.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

#: The markers that hand the next move to the person; a request carries one of them.
KINDS = ("waiting", "review", "action")

#: The folded full text, in the order the Console shows it.
DETAIL_FIELDS = (
    "about",  # what this is about, from zero
    "now",  # what is happening and why it is asked now
    "ask",  # what to decide
    "choices",  # the choices and what each one leads to
    "recommendation",  # the recommendation and why
    "materials",  # what to decide with: the draft, the diff, the numbers
    "deadline",  # the deadline and what happens without a decision
)
#: The detail parts the card itself states, which the relay copies from it when left out.
#: The rest (``now``, ``materials``, and ``choices``/``recommendation`` of a card without
#: them) only the agent knows; since #1946 a request without them is still a card.
REQUIRED_DETAIL = ("about", "ask", "deadline")
CARD_FIELDS = ("title", "context", "options", "deadline")
#: How the person answers (docs/decision-cards.md): one tap among buttons, several boxes then
#: send, or a short value typed into one field (with suggestion chips).
CARD_TYPES = ("choice", "multi", "input")
#: What a value field takes. ``text`` is one line unless the input says ``multiline``.
INPUT_KINDS = ("text", "date", "time", "datetime", "number")
MAX_SUGGESTIONS = 6
MAX_SUGGESTION = 40
MAX_PLACEHOLDER = 60
#: A multi-select card may list this many boxes.
MAX_MULTI_OPTIONS = 8
_FIELDS = frozenset(
    {*CARD_FIELDS, "detail", "key", "if_no_answer", "due_at", "unblocks", "type", "input"}
)
_INPUT_FIELDS = frozenset({"kind", "placeholder", "suggestions", "multiline"})
_IF_NO_ANSWER_FIELDS = frozenset({"after", "scope"})
_UNBLOCKS_FIELDS = frozenset({"kind", "ai_minutes"})
#: ``auth``: a sign-in, MFA, device code, OAuth consent or token renewal — seconds for the
#: person, after which an agent resumes at once (ADR-0041). ``other``: anything else.
UNBLOCKS_KINDS = ("auth", "other")
#: A week: an estimate beyond this is not an estimate.
MAX_AI_MINUTES = 7 * 24 * 60
_OPTION_FIELDS = frozenset({"label", "effect", "recommended", "input"})

# Card limits, in characters. Six lines: the title, the context, up to three choices and the
# deadline. A Japanese card the person approved was about 180 characters.
MAX_TITLE = 80
MIN_TITLE = 6
MAX_CONTEXT = 140
MIN_CONTEXT = 10
MAX_LABEL = 24
MAX_EFFECT = 100
MIN_EFFECT = 2
MAX_DEADLINE = 60
MIN_DEADLINE = 2
MAX_OPTIONS = 3
MAX_CARD_CHARS = 300
MAX_DETAIL_PART = 4000
MAX_DETAIL_CHARS = 16000
_KEY = re.compile(r"^[A-Za-z0-9_.:-]{1,40}$")

#: Returned with every refusal, so the agent can rewrite without looking anything up.
FORMAT = (
    "Send the request as JSON: "
    '{"title": what to decide (one sentence), '
    '"context": what this is about, understandable from zero (1-2 sentences; say if it can be '
    "undone), "
    '"options": [{"label": button text, "effect": one line: what happens, can it be undone, '
    'cost, "recommended": true on exactly one}], '
    '"deadline": one line: by when, and what happens without a decision, '
    '"detail": {"about", "now", "ask", "choices", "recommendation", "materials", "deadline"} '
    "— the full text of each part, with the draft, diff or numbers in materials}. "
    "The bar: someone who has forgotten this whole matter can answer from the card alone."
)


# -- is the thing to look at on the card? -------------------------------------------
#: A review whose materials are shorter than this, with no link and no attached file, only
#: points at the thing ("see the attached file") instead of showing it.
MIN_INLINE_MATERIAL = 160
_URL = re.compile(r"https?://\S+")
_STRUCTURE = re.compile(r"```|^[+-] |^\|.*\|", re.MULTILINE)

MATERIAL_INLINE = "inline"  # the draft, the diff or the numbers are in the request itself
MATERIAL_FILES = "files"  # the thread delivered files the card can show
MATERIAL_LINK = "link"  # a link to the thing itself (a video, a page, a PR)
MATERIAL_NONE = "none"  # nothing to look at: the card must send the person to the thread


def material_state(materials: str | None, files: list[Any] | tuple[Any, ...] = ()) -> str:
    """What the person can look at from the card alone. Deterministic, no model.

    A request that asks the person to review something must carry that something: its text,
    its diff, a link to it, or a file the thread delivered. "See the attached file" is none
    of those.
    """
    text = (materials or "").strip()
    if files:
        return MATERIAL_FILES
    if len(text) >= MIN_INLINE_MATERIAL or _STRUCTURE.search(text):
        return MATERIAL_INLINE
    if _URL.search(text):
        return MATERIAL_LINK
    return MATERIAL_NONE


class DecisionRequestError(ValueError):
    """A request the Console cannot show as a card. ``problems`` lists every reason."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass(frozen=True)
class Option:
    label: str
    effect: str
    recommended: bool = False
    #: The kind of value this choice asks for before it is sent (``date`` for "another day").
    input: str | None = None

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "label": self.label,
            "effect": self.effect,
            "recommended": self.recommended,
        }
        if self.input is not None:
            out["input"] = self.input
        return out


@dataclass(frozen=True)
class InputSpec:
    """The value field of an ``input`` card: what it takes and what to offer."""

    kind: str = "text"
    placeholder: str = ""
    suggestions: tuple[str, ...] = ()
    multiline: bool = False

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind}
        if self.placeholder:
            out["placeholder"] = self.placeholder
        if self.suggestions:
            out["suggestions"] = list(self.suggestions)
        if self.multiline:
            out["multiline"] = True
        return out


@dataclass(frozen=True)
class IfNoAnswer:
    """Proceed with the recommended option after *after*, within the approved *scope* (#1478)."""

    after: datetime
    scope: str

    def as_dict(self) -> dict[str, str]:
        return {"after": self.after.isoformat(), "scope": self.scope}


@dataclass(frozen=True)
class Unblocks:
    """What an answer sets free: a sign-in wait or not, and the agent time it unblocks."""

    kind: str = "other"
    ai_minutes: int | None = None

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind}
        if self.ai_minutes is not None:
            out["ai_minutes"] = self.ai_minutes
        return out


@dataclass(frozen=True)
class DecisionRequestSpec:
    """A validated request, not yet stored."""

    kind: str
    key: str
    title: str
    context: str
    options: tuple[Option, ...]
    deadline: str
    detail: dict[str, str]
    if_no_answer: IfNoAnswer | None = None
    #: When the matter is due, machine-readable; ``deadline`` stays the human line (ADR-0041).
    due_at: datetime | None = None
    unblocks: Unblocks | None = None
    #: How the person answers: :data:`CARD_TYPES`.
    type: str = "choice"
    input: InputSpec | None = None
    #: What the relay repaired before accepting it (#1909), returned to the agent as
    #: ``warnings``; never stored.
    repairs: tuple[str, ...] = ()

    def card(self) -> dict[str, Any]:
        card: dict[str, Any] = {
            "title": self.title,
            "context": self.context,
            "options": [o.as_dict() for o in self.options],
            "deadline": self.deadline,
        }
        if self.type != "choice":
            card["type"] = self.type
        if self.input is not None:
            card["input"] = self.input.as_dict()
        if self.if_no_answer is not None:
            card["if_no_answer"] = self.if_no_answer.as_dict()
        if self.due_at is not None:
            card["due_at"] = self.due_at.isoformat()
        if self.unblocks is not None:
            card["unblocks"] = self.unblocks.as_dict()
        return card


def has_request(body: Any) -> bool:
    """Whether a mark's body carries a request, as opposed to the bare mark agents used before."""
    return isinstance(body, Mapping) and any(name in body for name in (*CARD_FIELDS, "detail"))


#: Returned with a bare mark on a thread that had no open card: the relay built one (#1946).
NO_CARD_WARNING = (
    "No decision request in the body, so the relay built a plain card from this thread's"
    " name and your last message, answered in a text field. Send a real card next time:"
    " ccdb-ask (see the decision requests section) builds it from arguments."
)
#: Returned with a bare mark on a thread whose cards are already open: they still stand.
BARE_MARK_NOTE = (
    "No decision request in the body: the thread is marked and its open cards still stand."
    " No new card was created."
)

#: Returned when a bare ❓ is not applied: the thread waits for a machine, not a person (#2427).
WAITING_ON_PROBE_NOTE = (
    "Nothing was marked: this thread has an active wait, which resumes it by itself, and the"
    " body carried no decision request. A registered wait needs no marker. If the person really"
    " has to answer something, send the same call with a decision request (ccdb-ask)."
)


def card_closed_note(title: str, key: str) -> str:
    """What the agent is told when the person answers a card: that card is now closed (#1871).

    An answer can settle only part of what the card asked; the agent must then send a new
    card, since the answered one is gone from the person's panel.
    """
    named = f"「{title}」" + (f" (key `{key}`)" if key else "")
    return (
        f"[CARD CLOSED] The person's message below answers your card {named}."
        " Answering closed that card: it is no longer shown to the person."
        " If anything the card asked is still open after this answer, send a new card"
        " for what remains (same key is fine). Never say the card is still open."
    )


def refusal(error: DecisionRequestError) -> dict[str, Any]:
    """The 400 body: what is wrong, and the whole format to rewrite against."""
    return {
        "error": "The decision request was refused; rewrite it and send it again",
        "hint": "Fix each problem listed and send the same call again: everything not "
        "listed is fine as it is",
        "problems": error.problems,
        "reasons": reason_codes(error.problems),
        "format": FORMAT,
    }


#: The field a problem message starts with, e.g. ``options[1].effect is ...``.
_PROBLEM_FIELD = re.compile(
    r"^(detail\.\w+|options\[\d+\]\.\w+|unblocks\.\w+|if_no_answer\.\w+|input\.\w+"
    r"|options|title|context|deadline|detail|key|due_at|unblocks|if_no_answer|input|type)\b"
)


def reason_codes(problems: list[str]) -> list[str]:
    """A short code for each problem, for the relay's log: never the agent's own text.

    Built from the relay's own messages, so a code names a field and what went wrong
    (``context:too_long``), nothing the request said.
    """
    return [_reason_code(problem) for problem in problems]


def _reason_code(problem: str) -> str:
    if problem.startswith("The card is"):
        return "card:too_long"
    if problem.startswith("A review must carry"):
        return "review:no_material"
    if problem.startswith("Unknown field"):
        return "unknown_field"
    if problem.startswith(("Mark exactly one", "At most one")):
        return "options:recommended"
    match = _PROBLEM_FIELD.match(problem)
    if match is None:
        return "other"
    field = re.sub(r"\[\d+\]", "", match.group(1))
    if "required" in problem:
        return f"{field}:missing"
    if "characters" in problem or " is over " in problem:
        return f"{field}:too_long"
    if "one line" in problem:
        return f"{field}:multiline"
    return f"{field}:invalid"


def parse_request(
    body: Any,
    *,
    kind: str,
    scopes: Mapping[str, str] | None = None,
    files: list[Any] | tuple[Any, ...] = (),
    require_material: bool = True,
) -> DecisionRequestSpec:
    """Validate *body* as a request of *kind*, or raise with every problem found.

    *scopes* are the kinds of work the owner approved to proceed unanswered
    (:mod:`claude_discord.decision_default`); ``None`` means that feature is off.
    *files* are what the thread delivered or queued for delivery: a review may point at
    them, since the card shows the thread's files (#1909).
    """
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    if not isinstance(body, Mapping):
        raise DecisionRequestError(["The request must be a JSON object"])
    problems: list[str] = []
    unknown = sorted(set(body) - _FIELDS)
    if unknown:
        problems.append(
            f"Unknown field {unknown[0]!r}; the fields are {', '.join(sorted(_FIELDS))}"
        )
    title = _line(body, "title", MIN_TITLE, MAX_TITLE, problems)
    context = _line(body, "context", MIN_CONTEXT, MAX_CONTEXT, problems)
    deadline = _line(body, "deadline", MIN_DEADLINE, MAX_DEADLINE, problems)
    card_type = body.get("type", "choice")
    if card_type not in CARD_TYPES:
        problems.append(f"type must be one of {', '.join(CARD_TYPES)} (or left out)")
        card_type = "choice"
    options = _options(body.get("options"), kind, card_type, problems)
    value_input = _input(body.get("input"), card_type, problems)
    detail = _detail(body.get("detail"), problems)
    if_no_answer = _if_no_answer(body.get("if_no_answer"), kind, options, scopes, problems)
    due_at = _due_at(body.get("due_at"), problems)
    unblocks = _unblocks(body.get("unblocks"), problems)
    key = body.get("key", "")
    if not isinstance(key, str) or (key and not _KEY.match(key)):
        problems.append("key must be 1-40 letters, digits or _.:- (or left out)")
        key = ""
    _check_card_total(title, context, deadline, options, problems)
    if (
        require_material
        and kind == "review"
        and material_state(detail.get("materials"), files) == MATERIAL_NONE
    ):
        problems.append(
            "A review must carry the thing to review: put the draft text, the diff or the "
            f"numbers themselves in detail.materials (at least {MIN_INLINE_MATERIAL} "
            "characters), or a link to it. If it is a file, append its absolute path to "
            "this thread's attachment marker file before this call: the card then shows "
            "it. A pointer such as 'see the attached file' alone leaves the person nothing "
            "to look at"
        )
    if problems:
        raise DecisionRequestError(problems)
    return DecisionRequestSpec(
        kind=kind,
        key=key,
        title=title,
        context=context,
        options=tuple(options),
        deadline=deadline,
        detail=detail,
        if_no_answer=if_no_answer,
        due_at=due_at,
        unblocks=unblocks,
        type=card_type,
        input=value_input,
    )


def card_limit(options: list[Option] | tuple[Option, ...]) -> int:
    """The card's character budget: a multi-select card may list more boxes."""
    return MAX_CARD_CHARS + 60 * max(0, len(options) - MAX_OPTIONS)


def card_parts(
    title: str, context: str, deadline: str, options: list[Option] | tuple[Option, ...]
) -> list[tuple[str, int]]:
    """Each line of the card and its length, in the order the card shows them."""
    parts = [("title", len(title)), ("context", len(context))]
    for index, option in enumerate(options):
        parts.append((f"options[{index}].label", len(option.label)))
        parts.append((f"options[{index}].effect", len(option.effect)))
    parts.append(("deadline", len(deadline)))
    return parts


def _check_card_total(
    title: str, context: str, deadline: str, options: list[Option], problems: list[str]
) -> None:
    parts = card_parts(title, context, deadline, options)
    total = sum(n for _, n in parts)
    limit = card_limit(options)
    if total <= limit:
        return
    by_part = ", ".join(f"{name} {n}" for name, n in parts)
    problems.append(
        f"The card is {total} characters; cut at least {total - limit} to keep it "
        f"within {limit}. By part: {by_part}. Shorten the longest lines and move "
        "the rest into detail"
    )


def _due_at(value: Any, problems: list[str]) -> datetime | None:
    if value is None:
        return None
    moment = _aware(value)
    if moment is None:
        problems.append(
            "due_at must be an ISO 8601 time with an offset, e.g. 2026-12-10T18:00:00+09:00 "
            "(or left out)"
        )
    return moment


def _unblocks(value: Any, problems: list[str]) -> Unblocks | None:
    if value is None:
        return None
    shape = '{"kind": "auth" or "other", "ai_minutes": whole minutes}'
    if not isinstance(value, Mapping):
        problems.append(f"unblocks must be {shape}")
        return None
    unknown = sorted(set(value) - _UNBLOCKS_FIELDS)
    if unknown:
        problems.append(f"unblocks has unknown field {unknown[0]!r}; it is {shape}")
    kind = value.get("kind", "other")
    if kind not in UNBLOCKS_KINDS:
        problems.append(f"unblocks.kind must be one of {', '.join(UNBLOCKS_KINDS)}")
        kind = "other"
    minutes = value.get("ai_minutes")
    if minutes is not None and (
        isinstance(minutes, bool)
        or not isinstance(minutes, int)
        or not 0 <= minutes <= MAX_AI_MINUTES
    ):
        problems.append(f"unblocks.ai_minutes must be whole minutes from 0 to {MAX_AI_MINUTES}")
        minutes = None
    return Unblocks(kind=kind, ai_minutes=minutes)


def _if_no_answer(
    value: Any,
    kind: str,
    options: list[Option],
    scopes: Mapping[str, str] | None,
    problems: list[str],
) -> IfNoAnswer | None:
    if value is None:
        return None
    if scopes is None:
        problems.append(
            "if_no_answer is not enabled in this deployment: leave it out, and the card waits "
            "for the person"
        )
        return None
    if not isinstance(value, Mapping):
        problems.append('if_no_answer must be {"after": ISO 8601 with offset, "scope": key}')
        return None
    unknown = sorted(set(value) - _IF_NO_ANSWER_FIELDS)
    if unknown:
        problems.append(f"if_no_answer has unknown field {unknown[0]!r}")
    if kind == "action":
        problems.append("An action card cannot carry if_no_answer: only the person can do the task")
    if not any(o.recommended for o in options):
        problems.append("if_no_answer needs one option marked recommended: that is what runs")
    after = _aware(value.get("after"))
    if after is None:
        problems.append(
            "if_no_answer.after must be an ISO 8601 time with an offset, e.g. "
            "2026-11-23T09:00:00+09:00"
        )
    scope = value.get("scope")
    if not isinstance(scope, str) or scope not in scopes:
        allowed = ", ".join(f"{k} ({v})" for k, v in scopes.items())
        problems.append(f"if_no_answer.scope must be one the owner approved: {allowed}")
        return None
    return IfNoAnswer(after=after, scope=scope) if after is not None else None


def _aware(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        moment = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _line(body: Mapping[str, Any], name: str, low: int, high: int, problems: list[str]) -> str:
    value = body.get(name)
    if value is None:
        problems.append(f"{name} is required")
        return ""
    return _text(value, name, low, high, problems)


def _text(value: Any, name: str, low: int, high: int, problems: list[str]) -> str:
    if not isinstance(value, str):
        problems.append(f"{name} must be a string")
        return ""
    text = value.strip()
    if "\n" in text:
        problems.append(f"{name} must be one line; put longer text into detail")
    if len(text) < low:
        problems.append(f"{name} is required (at least {low} characters)")
    elif len(text) > high:
        problems.append(
            f"{name} is {len(text)} characters; cut {len(text) - high} (keep it within {high}) "
            "and move the rest into detail"
        )
    return text


def _options(value: Any, kind: str, card_type: str, problems: list[str]) -> list[Option]:
    if value is None:
        if card_type == "input":
            return []
        problems.append("options is required: the choices the person can answer with")
        return []
    if not isinstance(value, list):
        problems.append("options must be an array of {label, effect, recommended}")
        return []
    least = {"choice": 1, "multi": 2, "input": 0}[card_type]
    most = MAX_MULTI_OPTIONS if card_type == "multi" else MAX_OPTIONS
    if len(value) < least:
        problems.append(
            f"options needs at least {least} choice{'s' if least > 1 else ''} for {kind}"
        )
    if len(value) > most:
        problems.append(f"options may hold at most {most} choices for a {card_type} card")
    options: list[Option] = []
    for index, entry in enumerate(value[:most]):
        where = f"options[{index}]"
        if not isinstance(entry, Mapping):
            problems.append(f"{where} must be an object with label and effect")
            continue
        unknown = sorted(set(entry) - _OPTION_FIELDS)
        if unknown:
            problems.append(f"{where} has unknown field {unknown[0]!r}")
        label = _text(entry.get("label", ""), f"{where}.label", 1, MAX_LABEL, problems)
        effect = _text(entry.get("effect", ""), f"{where}.effect", MIN_EFFECT, MAX_EFFECT, problems)
        recommended = entry.get("recommended", False)
        if not isinstance(recommended, bool):
            problems.append(f"{where}.recommended must be true or false")
            recommended = False
        wants = entry.get("input")
        if wants is not None and wants not in INPUT_KINDS:
            problems.append(f"{where}.input must be one of {', '.join(INPUT_KINDS)}")
            wants = None
        options.append(Option(label, effect, recommended, wants))
    labels = [o.label for o in options]
    if len(set(labels)) != len(labels):
        problems.append("options need distinct labels: each one becomes a button")
    marked = sum(o.recommended for o in options)
    if card_type != "multi" and marked > 1:
        problems.append("At most one option may be recommended")
    return options


def _input(value: Any, card_type: str, problems: list[str]) -> InputSpec | None:
    if value is None:
        if card_type == "input":
            return InputSpec()
        return None
    shape = '{"kind": one of ' + ", ".join(INPUT_KINDS) + ', "placeholder", "suggestions": [...]}'
    if not isinstance(value, Mapping):
        problems.append(f"input must be {shape}")
        return None
    unknown = sorted(set(value) - _INPUT_FIELDS)
    if unknown:
        problems.append(f"input has unknown field {unknown[0]!r}; it is {shape}")
    kind = value.get("kind", "text")
    if kind not in INPUT_KINDS:
        problems.append(f"input.kind must be one of {', '.join(INPUT_KINDS)}")
        kind = "text"
    placeholder = value.get("placeholder", "")
    if not isinstance(placeholder, str) or len(placeholder) > MAX_PLACEHOLDER:
        problems.append(f"input.placeholder must be a string of at most {MAX_PLACEHOLDER}")
        placeholder = ""
    raw = value.get("suggestions", [])
    suggestions: list[str] = []
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        problems.append("input.suggestions must be an array of strings")
    else:
        suggestions = [x.strip() for x in raw if x.strip()]
        if len(suggestions) > MAX_SUGGESTIONS or any(len(x) > MAX_SUGGESTION for x in suggestions):
            problems.append(
                f"input.suggestions: at most {MAX_SUGGESTIONS}, each within {MAX_SUGGESTION}"
            )
    multiline = value.get("multiline", False)
    if not isinstance(multiline, bool):
        problems.append("input.multiline must be true or false")
        multiline = False
    if card_type != "input":
        problems.append('input belongs to a card of "type": "input"')
        return None
    return InputSpec(kind, placeholder.strip(), tuple(suggestions), multiline)


def _detail(value: Any, problems: list[str]) -> dict[str, str]:
    if value is None:
        problems.append(f"detail is required, with {', '.join(DETAIL_FIELDS)}")
        return {}
    if not isinstance(value, Mapping):
        problems.append(f"detail must be an object with {', '.join(DETAIL_FIELDS)}")
        return {}
    unknown = sorted(set(value) - set(DETAIL_FIELDS))
    if unknown:
        problems.append(f"detail has unknown part {unknown[0]!r}")
    detail: dict[str, str] = {}
    for name in DETAIL_FIELDS:
        part = value.get(name)
        if part is not None and not isinstance(part, str):
            problems.append(f"detail.{name} must be a string")
            continue
        if not isinstance(part, str) or not part.strip():
            if name in REQUIRED_DETAIL:
                problems.append(f"detail.{name} is required")
            continue
        text = part.strip()
        if len(text) > MAX_DETAIL_PART:
            problems.append(f"detail.{name} is over {MAX_DETAIL_PART} characters")
        detail[name] = text
    total = sum(len(text) for text in detail.values())
    if total > MAX_DETAIL_CHARS:
        problems.append(f"detail is {total} characters; keep it within {MAX_DETAIL_CHARS}")
    return detail


def agent_guide(scopes: Mapping[str, str] | None = None) -> str:
    """The system-prompt section every agent with the control plane gets.

    One place for the format and the bar. Requests ride on the markers only: the secretary home
    and the thread's own situation panel both show them from the same store.
    *scopes* (the owner's approved defaults, #1478) adds the ``if_no_answer`` paragraph.
    """
    return _guide_base() + _guide_defaults(scopes)


def _guide_defaults(scopes: Mapping[str, str] | None) -> str:
    if not scopes:
        return ""
    listed = "; ".join(f"`{key}`: {label}" for key, label in scopes.items())
    return (
        "\nProceeding when nobody answers: the owner approved these kinds of reversible work "
        f"in advance — {listed}. Only when your recommended option lies entirely within one "
        "of them, add `--if-no-answer-after <ISO 8601 time with offset> --scope <key>` "
        '(JSON: `"if_no_answer": {"after": ..., "scope": ...}`) and say in the deadline that '
        "you will proceed with the recommendation then. "
        "If nobody answers by that time, the relay posts an automatic notice in this thread; "
        "then do the recommended option and stay inside that scope. Never use it for "
        "publishing, sending, payment, deletion or production changes, and never on an "
        "action card (a task only the user can do). Without `if_no_answer` the card waits "
        "for the user."
    )


def ask_cli_path() -> str:
    """Where ``ccdb-ask`` lives: stdlib only, so any ``python3`` runs it."""
    return str(Path(__file__).with_name("ask_cli.py"))


def _guide_base() -> str:
    cli = f"python3 {ask_cli_path()}"
    return (
        "## Asking the user: decision cards\n"
        "Whenever you hand the user something to decide, review or do, send a card. The "
        "Console shows it beside this thread, in its parent's panel and on the secretary "
        "home; the user answers with one tap. An offer or a check at the end of your reply "
        '("shall I also …?", "tell me if this is wrong") is a question too: send it as a '
        "card, not prose. Write for someone who has forgotten the whole matter, in the "
        "user's language, without internal IDs or shorthand.\n"
        f"Send it with ccdb-ask (`{cli} --help`):\n"
        f'  `{cli} waiting --title "<what to decide>" --context "<what this is about, '
        'from zero; can it be undone>" --option "<label> :: <what you will do when it is '
        'chosen: scope, reversible, cost>" --option "..." --recommend 1 --deadline "<by when; '
        'what happens without an answer>" [--now "<why you ask now>"] '
        "[--materials-file <draft/diff/numbers>]`\n"
        "Markers: `waiting` (a question), `review` (something to look at: put the thing "
        "itself in --materials/--materials-file, or queue the file in the attachment marker "
        "first), `action` (a task only the user can do: sign in, send, pay).\n"
        "Make every tap a complete instruction: the label says what happens "
        '("Merge and deploy", not "OK"), and the part after `::` is exactly what you will '
        "do, because that text is what reaches you when it is tapped and you then proceed "
        "without asking again. When a choice needs a value, add its kind: "
        '`--option "Another day :: reply with the day you enter :: date"` (text, date, time, '
        "datetime, number). Card types: one tap (default, up to 3 options); `--multi` (the "
        "user checks several, up to 8); `--input date|text|number|time|datetime` "
        "(one value, with `--suggest` chips). Every card also has a one-line note field "
        "sent with the tap, and a free answer.\n"
        "The relay accepts every card: it fills what is missing, cuts what is long and "
        "reports it as `note:` lines; read them and do better next time. `--key <name>` "
        "keeps two open cards apart (the same key replaces a card). An answer closes its "
        "card; so does 🏁/✅. When the user settles a card in the chat instead, close it: "
        '`curl -s -X DELETE "$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/decisions/<key>'
        "?reason=answered\"` (`_` for a card without a key). A parent never copies a child's "
        "card: it already shows in the parent's panel. An open card does not stop you: keep "
        "doing the work its answer does not decide.\n"
        "Ranking: add `--auth` for a sign-in wait (sign-in, MFA, device code, consent), "
        "`--ai-minutes N` when an answer unblocks long agent work, `--due-at <ISO 8601 with "
        "offset>` for a real deadline. Leave them out rather than guess.\n"
        "Without ccdb-ask, POST the same as JSON (`title`, `context`, `options` "
        '[{"label", "effect", "recommended", "input"}], `deadline`, optional `type`, '
        '`input`, `key`, `detail` {"now", "materials", …}) to '
        "`$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/<marker>`."
    )
