"""One reader for a project's milestones section, shared by Goals and the schedule.

Columns are recognized by their header, whatever their order. Without a known header the
date column is the one whose cells hold nothing but dates, and the name is the first other
column. A checklist in the section is read as well. Pure functions over text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_HEADING = re.compile(r"^(?P<marks>#{2,6})\s+(?P<text>.+?)\s*#*\s*$")
#: The section's own heading: an emoji in front and a bracketed or colon note may follow.
#: "Notes on the milestones" and "Former milestones" are other sections.
_TITLE = re.compile(r"^[^\w]*(?:マイルストーン|milestones?)\s*(?:[（(【\[:：].*)?$", re.IGNORECASE)
_SEPARATOR = re.compile(r"^\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?$")
_CHECK = re.compile(r"^[-*+]\s+\[(?P<mark>[ xX])\]\s+(?P<text>.+)$")
_DAY = r"\d{4}\s*(?:[-/.]|年)\s*\d{1,2}(?:\s*(?:[-/.]|月)\s*\d{1,2}\s*日?|\s*月)?"
_DATE = re.compile(_DAY)
#: A cell that is a date and nothing else (a marker, a weekday or "end of" aside).
_ONLY_DATE = re.compile(
    rf"^[\W_]*{_DAY}(?:\s*[（(][^）)]{{1,6}}[）)])?\s*(?:頃|末|中|まで|予定)?[\W_]*$"
)
_NO_VALUE = re.compile(r"^(?:[-—–?？ー\s]*|未定|未設定|TBD|n/?a)$", re.IGNORECASE)
_STATE_MARK = re.compile(r"^[^\w]*(?:[⬜🟡✅☑]|完了|未着手|進行中|done|open|todo)", re.IGNORECASE)
_EMPTY_ROW = ("（未設定", "(未設定", "—")

_NAMES = {"マイルストーン", "milestone", "milestones", "節目", "名前", "名称", "内容", "項目"}
_NAMES |= {"成果物", "name", "title", "item", "what", "deliverable"}
_DATES = {"目標日", "期日", "期限", "予定日", "日付", "時期", "予定", "完了予定", "いつ", "日程"}
_DATES |= {"date", "due", "due date", "target", "target date", "when", "deadline"}
_STATES = {"状態", "状況", "ステータス", "進捗", "status", "state", "progress", "done"}


@dataclass(frozen=True, slots=True)
class Row:
    """One milestone: its 1-based line, name, date text and everything else on the row."""

    line: int
    name: str
    date: str
    state: str
    raw: str


@dataclass(frozen=True, slots=True)
class _Columns:
    name: int
    date: int | None


_PARTS = re.compile(
    r"(\d{4})\s*(?:[-/.]|年)\s*(\d{1,2})(?!\d)(?:\s*(?:[-/.]|月)\s*(\d{1,2})(?!\d))?"
)


def dashed(text: str) -> str:
    """A date cell with ``2026/12/06`` and ``2026年12月6日`` written as ``2026-12-06``."""
    return _PARTS.sub(lambda m: "-".join(p.zfill(2) for p in m.groups() if p), text)


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _label(cell: str) -> str:
    text = re.sub(r"[（(].*?[）)]", "", cell)
    return re.sub(r"[*_`]", "", text).strip().lower()


def _by_header(header: list[str]) -> _Columns | None:
    labels = [_label(c) for c in header]

    def first(words: set[str]) -> int | None:
        return next((n for n, label in enumerate(labels) if label in words), None)

    when, state = first(_DATES), first(_STATES)
    name = first(_NAMES)
    if name is None and when is not None:
        # The one column left once the date, the state and a row number are taken.
        numbers = {"", "#", "no", "no.", "id", "番号"}
        taken = {when, state}
        name = next((n for n, v in enumerate(labels) if n not in taken and v not in numbers), None)
    if name is None:
        return None
    return _Columns(name=name, date=when)


def _by_content(rows: list[list[str]]) -> _Columns:
    width = max((len(r) for r in rows), default=0)

    def column(index: int) -> list[str]:
        values = [r[index] for r in rows if index < len(r)]
        return [v for v in values if not _NO_VALUE.match(v)]

    def holds(index: int, pattern: re.Pattern[str]) -> bool:
        values = column(index)
        return bool(values) and sum(bool(pattern.match(v)) for v in values) * 2 > len(values)

    when = next((n for n in range(width) if holds(n, _ONLY_DATE)), None)
    number = re.compile(r"^#?\d+[.)]?$")
    name = next(
        (
            n
            for n in range(width)
            if n != when and column(n) and not holds(n, _STATE_MARK) and not holds(n, number)
        ),
        0 if when != 0 else 1,
    )
    if when is None and name == 0 and width > 1:
        when = 1  # The documented order: name, date, state.
    return _Columns(name=name, date=when)


def _table(block: list[tuple[int, str]]) -> list[Row]:
    parsed = [(number, cells(line), line.strip()) for number, line in block]
    header: list[str] | None = None
    if len(block) > 1 and _SEPARATOR.match(block[1][1].strip()):
        header, parsed = parsed[0][1], parsed[2:]
    parsed = [p for p in parsed if not _SEPARATOR.match(p[2])]
    columns = _by_header(header) if header else None
    if columns is None and header is None and parsed:
        columns = _by_header(parsed[0][1])
        if columns is not None:
            parsed = parsed[1:]
    if columns is None:
        columns = _by_content([p[1] for p in parsed])
    elif columns.date is None:
        # A table without a date column often writes the date into the state.
        others = [n for n in range(len(header or [])) if n != columns.name]
        columns = _Columns(columns.name, others[0] if len(others) == 1 else None)
    out = []
    for number, values, raw in parsed:
        name = values[columns.name] if columns.name < len(values) else ""
        if not name or name.startswith(_EMPTY_ROW):
            continue
        when = columns.date
        rest = [v for n, v in enumerate(values) if n not in (columns.name, when)]
        out.append(
            Row(
                line=number,
                name=name,
                date=dashed(values[when]) if when is not None and when < len(values) else "",
                state=" ".join(rest),
                raw=raw,
            )
        )
    return out


def _check(number: int, line: str) -> Row | None:
    match = _CHECK.match(line.strip())
    if match is None:
        return None
    text = match["text"]
    found = _DATE.search(text)
    name = text
    if found:
        name = (text[: found.start()] + text[found.end() :]).replace("📅", "")
        name = re.sub(r"[（(]\s*[）)]", "", name)
    name = re.sub(r"\s{2,}", " ", name).strip(" \t:：-—–、,·")
    done = "✅ " if match["mark"] != " " else ""
    return Row(number, name or text, dashed(found[0]) if found else "", done, done + line.strip())


def rows(text: str) -> list[Row]:
    """Every milestone of the section in file order: finished, open and undated ones."""
    out: list[Row] = []
    block: list[tuple[int, str]] = []
    depth = 0
    fence = False
    for number, line in enumerate([*text.splitlines(), ""], 1):
        inside = depth and not fence
        if block and not (inside and line.strip().startswith("|")):
            out += _table(block)
            block = []
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        heading = _HEADING.match(line)
        if heading:
            level = len(heading["marks"])
            if _TITLE.match(heading["text"]):
                depth = level
            elif depth and level <= depth:
                depth = 0
            continue
        if not depth:
            continue
        if line.strip().startswith("|"):
            block.append((number, line))
        elif (row := _check(number, line)) is not None:
            out.append(row)
    return out
