"""Accept every decision request: repair, coerce, and as a last resort build one (#1946).

Refusing a request (400) was meant to make the agent rewrite it in the same turn. Measured,
it did the opposite: an agent refused once or twice writes its question in prose, where the
person never sees a card. So the relay no longer refuses a request for what it says. It
takes what the agent sent and makes the best card it can:

1. **normalize** shapes agents send by habit: an array where text belongs (``detail.choices``,
   #1920), options as plain strings, a non-boolean ``recommended``, unknown fields;
2. **repair** what :mod:`.decision_repair` repairs (line breaks, slightly long lines, detail
   copied from the card);
3. validate strictly (:func:`.decision_request.parse_request`): a request that passes is
   stored as it is;
4. otherwise **coerce**: fill what is missing from what is there (a title from the context,
   detail from the card), cut what is long, drop what is invalid and optional;
5. and if even that fails — a bug, never an input — build a minimal free-answer card.

Every change is reported back to the agent as a warning, so it learns the format without
losing the card. Nothing here raises.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .decision_repair import repair_request, trim
from .decision_request import (
    _FIELDS,
    _INPUT_FIELDS,
    _KEY,
    _OPTION_FIELDS,
    CARD_TYPES,
    DETAIL_FIELDS,
    INPUT_KINDS,
    MAX_CONTEXT,
    MAX_DEADLINE,
    MAX_DETAIL_CHARS,
    MAX_DETAIL_PART,
    MAX_EFFECT,
    MAX_LABEL,
    MAX_MULTI_OPTIONS,
    MAX_OPTIONS,
    MAX_PLACEHOLDER,
    MAX_SUGGESTION,
    MAX_SUGGESTIONS,
    MAX_TITLE,
    MIN_CONTEXT,
    MIN_DEADLINE,
    MIN_EFFECT,
    MIN_TITLE,
    DecisionRequestError,
    DecisionRequestSpec,
    InputSpec,
    Option,
    card_limit,
    card_parts,
    parse_request,
    reason_codes,
)

logger = logging.getLogger(__name__)

#: Labels that say "yes" without saying to what. A tap on one used to reach the agent as
#: "OK", and the agent asked what exactly to do (#1946); the label becomes its effect.
VAGUE_LABELS = frozenset(
    {
        "はい",
        "いいえ",
        "ok",
        "okです",
        "了解",
        "承認",
        "了承",
        "そうする",
        "そうして",
        "それで",
        "それでいい",
        "これで",
        "これでいい",
        "進める",
        "進めて",
        "お願い",
        "お願いします",
        "やる",
        "やって",
        "yes",
        "no",
        "sure",
        "go",
        "do it",
        "proceed",
        "approve",
    }
)

_JA = re.compile(r"[぀-ヿ㐀-鿿]")


@dataclass(frozen=True)
class Fallback:
    """What the relay knows about the thread, for a card the agent did not write."""

    thread_name: str = ""
    last_message: str = ""


@dataclass(frozen=True)
class Accepted:
    """The card to store, what was changed on the way, and the codes for the log."""

    spec: DecisionRequestSpec
    warnings: list[str]
    #: Reason codes of what the strict check found (empty when it passed): the log keeps
    #: counting them, so the formats agents get wrong stay visible though nothing is refused.
    coerced: list[str]
    #: ``True`` when the relay built the card itself (no usable request).
    built: bool = False


def is_japanese(*texts: Any) -> bool:
    return any(isinstance(t, str) and _JA.search(t) for t in texts)


def _words(ja: bool) -> dict[str, str]:
    if ja:
        return {
            "title": "AIが返事を待っています",
            "context": "AIが判断を求めています。詳しくはスレッドを開いてください。",
            "deadline": "期限なし（返事があるまで待ちます）",
            "unwritten": "（AIは書いていません）",
            "done": "やった",
            "done_effect": "AIが続きを進める",
            "ok": "このままでよい",
            "ok_effect": "この内容で進める",
            "fix": "直してほしい",
            "fix_effect": "直す所を書いて送る。AIが直してもう一度見せる",
            "thread": "スレッド「{}」",
        }
    return {
        "title": "The agent is waiting for your answer",
        "context": "The agent asks for a decision. Open the thread for the details.",
        "deadline": "No deadline (the agent waits for your answer)",
        "unwritten": "(not written by the agent)",
        "done": "Done",
        "done_effect": "The agent carries on",
        "ok": "Looks good",
        "ok_effect": "Proceed with it as it is",
        "fix": "Needs changes",
        "fix_effect": "Write what to change; the agent fixes it and shows it again",
        "thread": "thread “{}”",
    }


# -- 0. what arrived ----------------------------------------------------------------------
def salvage_json(raw: str) -> Any:
    """Parse *raw* as leniently as it can be parsed, or ``None``.

    Agents write JSON by hand: raw line breaks inside strings, a trailing comma. Failing
    those, the card's own one-line fields are picked out of the text.
    """
    for attempt in (raw, re.sub(r",\s*([}\]])", r"\1", raw)):
        try:
            return json.loads(attempt, strict=False)
        except (json.JSONDecodeError, ValueError):
            continue
    found: dict[str, str] = {}
    for name in ("title", "context", "deadline", "key"):
        match = re.search(rf'"{name}"\s*:\s*"((?:[^"\\]|\\.)*)"', raw)
        if match:
            try:
                found[name] = json.loads(f'"{match.group(1)}"', strict=False)
            except (json.JSONDecodeError, ValueError):
                found[name] = match.group(1)
    return found or None


def _flatten(value: Any) -> str:
    """Any JSON value as text: arrays become lines, ``{label, effect}`` a choice line."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        label, effect = value.get("label"), value.get("effect")
        if isinstance(label, str) and isinstance(effect, str):
            return f"{label}: {effect}"
        return "\n".join(f"{k}: {_flatten(v)}" for k, v in value.items())
    if isinstance(value, list | tuple):
        return "\n".join(f"- {_flatten(v)}" for v in value)
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


# -- 1. normalize -------------------------------------------------------------------------
def _normalize(body: Mapping[str, Any], warnings: list[str]) -> dict[str, Any]:
    fixed: dict[str, Any] = {}
    for name, value in body.items():
        if name not in _FIELDS:
            warnings.append(f"Unknown field {name!r} was dropped")
            continue
        fixed[name] = value
    for name in ("title", "context", "deadline"):
        value = fixed.get(name)
        if value is not None and not isinstance(value, str):
            fixed[name] = " ".join(_flatten(value).split())
            warnings.append(f"{name} was not text; the relay turned it into text")
    if "options" in fixed:
        fixed["options"] = _normal_options(fixed["options"], warnings)
    if "detail" in fixed:
        fixed["detail"] = _normal_detail(fixed["detail"], warnings)
    if "type" in fixed and fixed["type"] not in CARD_TYPES:
        if fixed["type"] is not None:
            warnings.append(f"type {fixed['type']!r} is unknown; the card is a choice card")
        fixed.pop("type")
    if "input" in fixed:
        fixed["input"] = _normal_input(fixed["input"], warnings)
        if fixed["input"] is None:
            fixed.pop("input")
        elif fixed.get("type") is None and not fixed.get("options"):
            fixed["type"] = "input"
    return fixed


def _normal_options(value: Any, warnings: list[str]) -> Any:
    if isinstance(value, Mapping):
        value = [{"label": str(k), "effect": _flatten(v)} for k, v in value.items()]
        warnings.append("options was an object; the relay made one choice per entry")
    if isinstance(value, str):
        value = [line for line in re.split(r"\s*[\n/|]\s*", value) if line.strip()]
        warnings.append("options was text; the relay made one choice per line")
    if not isinstance(value, list):
        return value
    out: list[Any] = []
    for index, entry in enumerate(value):
        where = f"options[{index}]"
        if isinstance(entry, str):
            label, _, effect = entry.partition(":")
            entry = {"label": label.strip(), "effect": (effect or label).strip()}
            warnings.append(f"{where} was text; the relay split it into label and effect")
        if not isinstance(entry, Mapping):
            warnings.append(f"{where} was dropped: a choice is {{label, effect}}")
            continue
        option = {k: v for k, v in entry.items() if k in _OPTION_FIELDS}
        if len(option) != len(entry):
            warnings.append(f"{where} had unknown fields; they were dropped")
        for key in ("label", "effect"):
            if option.get(key) is not None and not isinstance(option[key], str):
                option[key] = _flatten(option[key])
        if "recommended" in option and not isinstance(option["recommended"], bool):
            option["recommended"] = option["recommended"] in (1, "true", "yes", "1")
        if option.get("input") is not None and option["input"] not in INPUT_KINDS:
            option["input"] = "text"
            warnings.append(f"{where}.input is unknown; it asks for text")
        out.append(option)
    _concrete_labels(out, warnings)
    return out


def _concrete_labels(options: list[dict[str, Any]], warnings: list[str]) -> None:
    """Missing effects get the label; a vague label ("OK") gets the start of its effect."""
    for index, option in enumerate(options):
        label = option.get("label")
        effect = option.get("effect")
        label = label.strip() if isinstance(label, str) else ""
        effect = effect.strip() if isinstance(effect, str) else ""
        if not label and effect:
            option["label"] = label = trim(effect, MAX_LABEL)
            warnings.append(f"options[{index}].label was missing; the effect's start is used")
        if len(effect) < MIN_EFFECT and label:
            option["effect"] = effect = label
            warnings.append(
                f"options[{index}].effect was missing; write what the agent does on this "
                "choice next time"
            )
        if label.lower().rstrip("!！。.") in VAGUE_LABELS and effect and effect != label:
            option["label"] = trim(f"{label}：{effect}", MAX_LABEL)
            warnings.append(
                f"options[{index}].label {label!r} said nothing on its own; the relay added "
                "the effect. Write labels that say what happens"
            )


def _normal_detail(value: Any, warnings: list[str]) -> Any:
    if isinstance(value, str):
        warnings.append("detail was text; the relay put it under detail.now")
        return {"now": value}
    if not isinstance(value, Mapping):
        return {}
    out: dict[str, Any] = {}
    for name, part in value.items():
        if name not in DETAIL_FIELDS:
            warnings.append(f"detail.{name} is not a part of detail; it was dropped")
            continue
        if part is not None and not isinstance(part, str):
            part = _flatten(part)
            warnings.append(f"detail.{name} was not text; the relay turned it into text")
        out[name] = part
    return out


def _normal_input(value: Any, warnings: list[str]) -> dict[str, Any] | None:
    if isinstance(value, str) and value in INPUT_KINDS:
        return {"kind": value}
    if not isinstance(value, Mapping):
        warnings.append("input was dropped: it is {kind, placeholder, suggestions}")
        return None
    out = {k: v for k, v in value.items() if k in _INPUT_FIELDS}
    if out.get("kind") not in INPUT_KINDS:
        out["kind"] = "text"
    if not isinstance(out.get("placeholder", ""), str):
        out.pop("placeholder")
    raw = out.pop("suggestions", None)
    if raw is not None:
        items = raw if isinstance(raw, list) else [raw]
        texts = [_flatten(x).strip() for x in items]
        out["suggestions"] = [trim(x, MAX_SUGGESTION) for x in texts if x][:MAX_SUGGESTIONS]
    if "multiline" in out and not isinstance(out["multiline"], bool):
        out["multiline"] = bool(out["multiline"])
    out["placeholder"] = trim(str(out.get("placeholder", "")).strip(), MAX_PLACEHOLDER)
    return out


# -- 4. coerce ----------------------------------------------------------------------------
def _coerce(
    body: dict[str, Any],
    kind: str,
    scopes: Mapping[str, str] | None,
    fallback: Fallback,
    warnings: list[str],
) -> dict[str, Any]:
    raw_detail = body.get("detail")
    detail: dict[str, Any] = raw_detail if isinstance(raw_detail, dict) else {}
    ja = is_japanese(
        body.get("title"), body.get("context"), *detail.values(), fallback.last_message
    )
    words = _words(ja)
    out = dict(body)
    out["title"] = _fill_line(
        out.get("title"),
        [detail.get("ask"), out.get("context"), fallback.thread_name, words["title"]],
        MIN_TITLE,
        MAX_TITLE,
        "title",
        warnings,
    )
    out["context"] = _fill_line(
        out.get("context"),
        [detail.get("about"), detail.get("now"), fallback.last_message, words["context"]],
        MIN_CONTEXT,
        MAX_CONTEXT,
        "context",
        warnings,
    )
    out["deadline"] = _fill_line(
        out.get("deadline"),
        [detail.get("deadline"), words["deadline"]],
        MIN_DEADLINE,
        MAX_DEADLINE,
        "deadline",
        warnings,
    )
    card_type = out.get("type", "choice")
    out["options"] = _coerce_options(out.get("options"), kind, card_type, words, warnings)
    if card_type == "multi" and len(out["options"]) < 2:
        out["type"] = card_type = "choice"
        warnings.append("A multi-select card needs two boxes or more; it became a choice card")
    if card_type == "choice" and not out["options"]:
        out["type"] = "input"
        warnings.append("The card had no usable choices; the person answers in a text field")
    if out.get("type") != "input":
        out.pop("input", None)
    _fit_card(out, warnings)
    out["detail"] = _coerce_detail(detail, out, words, warnings)
    for name in ("due_at", "unblocks", "if_no_answer"):
        if name in out and _invalid_optional(name, out, kind, scopes):
            out.pop(name)
            warnings.append(f"{name} was invalid and was dropped")
    key = out.get("key", "")
    if not isinstance(key, str) or (key and not _KEY.match(key)):
        cleaned = re.sub(r"[^A-Za-z0-9_.:-]", "-", _flatten(key))[:40].strip("-")
        out["key"] = cleaned
        warnings.append(f"key was not 1-40 letters, digits or _.:-; it became {cleaned!r}")
    return out


def _fill_line(
    value: Any, sources: Sequence[Any], low: int, high: int, name: str, warnings: list[str]
) -> str:
    text = " ".join(value.split()) if isinstance(value, str) else ""
    if len(text) < low:
        for source in sources:
            candidate = " ".join(source.split()) if isinstance(source, str) else ""
            if len(candidate) >= low:
                text = candidate
                warnings.append(f"{name} was missing or too short; the relay filled it in")
                break
    if len(text) > high:
        warnings.append(f"{name} was {len(text)} characters; it was cut to {high}")
        text = trim(text, high)
    return text


def _coerce_options(
    value: Any, kind: str, card_type: str, words: dict[str, str], warnings: list[str]
) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = (
        [o for o in value if isinstance(o, dict)] if isinstance(value, list) else []
    )
    most = MAX_MULTI_OPTIONS if card_type == "multi" else MAX_OPTIONS
    if len(options) > most:
        warnings.append(f"Only the first {most} choices fit the card; the rest were dropped")
        options = options[:most]
    if not options and card_type == "choice" and kind in ("action", "review"):
        options = (
            [{"label": words["done"], "effect": words["done_effect"]}]
            if kind == "action"
            else [
                {"label": words["ok"], "effect": words["ok_effect"], "recommended": True},
                {"label": words["fix"], "effect": words["fix_effect"], "input": "text"},
            ]
        )
        warnings.append("The card had no choices; the relay added the usual ones for its kind")
    seen: set[str] = set()
    marked = False
    for index, option in enumerate(options):
        label = " ".join(str(option.get("label") or "").split()) or f"{index + 1}"
        effect = " ".join(str(option.get("effect") or "").split()) or label
        label, effect = trim(label, MAX_LABEL), trim(effect, MAX_EFFECT)
        if len(effect) < MIN_EFFECT:
            effect = f"{label}{'。' if is_japanese(label) else '.'}"[:MAX_EFFECT]
        base, number = label, 2
        while label in seen:  # ends: each pass tries a new number, cut to fit
            suffix = f" ({number})"
            label = base[: MAX_LABEL - len(suffix)] + suffix
            number += 1
        seen.add(label)
        option["label"], option["effect"] = label, effect
        if option.get("recommended") is True:
            if marked and card_type != "multi":
                option["recommended"] = False
                warnings.append(f"options[{index}] was a second recommendation; it was unmarked")
            marked = True
    return options


def _shrink(out: dict[str, Any], name: str, floor: int, over: int) -> int:
    text = out[name]
    cut = min(over, len(text) - floor)
    if cut > 0:
        out[name] = trim(text, len(text) - cut)
    return max(0, cut)


def _fit_card(out: dict[str, Any], warnings: list[str]) -> None:
    """Cut the card into its budget: effects and the context first, never below a floor."""
    options = [Option(o["label"], o["effect"]) for o in out["options"]]
    total = sum(n for _, n in card_parts(out["title"], out["context"], out["deadline"], options))
    over = total - card_limit(options)
    if over <= 0:
        return
    warnings.append(f"The card was {total} characters; the relay cut its longest lines")
    for floor in (40, 20, 12):
        for option in sorted(out["options"], key=lambda o: -len(o["effect"])):
            over -= _shrink(option, "effect", floor, over)
        over -= _shrink(out, "context", max(floor, MIN_CONTEXT), over)
        over -= _shrink(out, "deadline", max(floor // 2, MIN_DEADLINE + 2), over)
        over -= _shrink(out, "title", max(floor, MIN_TITLE + 2), over)
        if over <= 0:
            return


def _coerce_detail(
    detail: Mapping[str, Any], out: Mapping[str, Any], words: dict[str, str], warnings: list[str]
) -> dict[str, str]:
    parts = {k: v.strip() for k, v in detail.items() if isinstance(v, str) and v.strip()}
    card = {
        "ask": out["title"],
        "about": out["context"],
        "deadline": out["deadline"],
        "choices": "\n".join(f"- {o['label']}: {o['effect']}" for o in out["options"])
        or words["unwritten"],
        "recommendation": next(
            (f"{o['label']}: {o['effect']}" for o in out["options"] if o.get("recommended")),
            words["unwritten"],
        ),
    }
    filled = []
    for name in DETAIL_FIELDS:
        if name not in parts and card.get(name) not in (None, words["unwritten"]):
            parts[name] = card[name]
            filled.append(name)
        elif len(parts.get(name, "")) > MAX_DETAIL_PART:
            parts[name] = trim(parts[name], MAX_DETAIL_PART)
            warnings.append(f"detail.{name} was cut to {MAX_DETAIL_PART} characters")
    if filled:
        warnings.append(f"detail parts {', '.join(filled)} were missing; the relay filled them")
    while sum(len(v) for v in parts.values()) > MAX_DETAIL_CHARS:
        longest = max(parts, key=lambda k: len(parts[k]))
        excess = sum(len(v) for v in parts.values()) - MAX_DETAIL_CHARS
        parts[longest] = trim(parts[longest], max(40, len(parts[longest]) - excess))
        warnings.append(f"detail.{longest} was cut to keep detail within {MAX_DETAIL_CHARS}")
    return {name: parts[name] for name in DETAIL_FIELDS if name in parts}


def _invalid_optional(
    name: str, out: Mapping[str, Any], kind: str, scopes: Mapping[str, str] | None
) -> bool:
    probe = {k: v for k, v in out.items() if k in ("title", "context", "deadline", "options")}
    probe.update({name: out[name], "detail": {p: "x" for p in DETAIL_FIELDS}})
    if out.get("type"):
        probe["type"] = out["type"]
    try:
        parse_request(probe, kind=kind, scopes=scopes, require_material=False)
    except DecisionRequestError as exc:
        return any(p.startswith(name) or name in p for p in exc.problems)
    return False


# -- 5. the card nobody wrote -------------------------------------------------------------
def built_card(kind: str, fallback: Fallback) -> DecisionRequestSpec:
    """A free-answer card from what the relay knows of the thread. Always valid."""
    ja = is_japanese(fallback.last_message, fallback.thread_name) or not fallback.last_message
    words = _words(ja)
    name = " ".join(fallback.thread_name.split())
    title = trim(name, MAX_TITLE) if len(name) >= MIN_TITLE else words["title"]
    last = " ".join(fallback.last_message.split())
    context = trim(last, MAX_CONTEXT) if len(last) >= MIN_CONTEXT else words["context"]
    detail = {"ask": title, "about": context, "deadline": words["deadline"]}
    if fallback.last_message.strip():
        detail["now"] = trim(fallback.last_message.strip(), MAX_DETAIL_PART)
    return DecisionRequestSpec(
        kind=kind,
        key="",
        title=title,
        context=context,
        options=(),
        deadline=words["deadline"],
        detail=detail,
        type="input",
        input=InputSpec(kind="text", multiline=True),
    )


# -- the entry point ----------------------------------------------------------------------
def accept_request(
    body: Any,
    *,
    kind: str,
    scopes: Mapping[str, str] | None = None,
    files: Sequence[Any] = (),
    fallback: Fallback | None = None,
) -> Accepted:
    """The card for *body*, whatever *body* is. Never raises."""
    fallback = fallback or Fallback()
    warnings: list[str] = []
    try:
        if isinstance(body, str) and body.strip():
            body = {"context": body}
            warnings.append("The request was plain text; the relay made it the card's context")
        if not isinstance(body, Mapping):
            warnings.append("No usable request; the relay built a card from the thread")
            return Accepted(built_card(kind, fallback), warnings, ["request:unusable"], True)
        normal = _normalize(body, warnings)
        repaired, repairs = repair_request(normal, kind=kind)
        warnings.extend(repairs)
        try:
            spec = parse_request(repaired, kind=kind, scopes=scopes, files=tuple(files))
            return Accepted(spec, warnings, [])
        except DecisionRequestError as exc:
            codes = reason_codes(exc.problems)
        coerced = _coerce(repaired, kind, scopes, fallback, warnings)
        spec = parse_request(
            coerced, kind=kind, scopes=scopes, files=tuple(files), require_material=False
        )
        if "review:no_material" in codes:
            warnings.append(
                "The review carried nothing to look at; the card sends the person to the "
                "thread. Put the draft, diff or a link in detail.materials next time"
            )
        return Accepted(spec, warnings, codes)
    except Exception:  # A bug here must still leave the person a card.
        logger.exception("decision request could not be coerced; built a card instead")
        warnings.append("The request could not be read; the relay built a card from the thread")
        return Accepted(built_card(kind, fallback), warnings, ["request:uncoercible"], True)
