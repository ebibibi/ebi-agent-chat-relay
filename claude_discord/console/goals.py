"""Goals: what the person is working toward, read from and written back to one Markdown note.

A goal is a ``###`` heading in the goals section of an operator-chosen note in the Ebi
Workspace vault. The lines under it are free prose; only a few labelled bullets are read::

    ## Goals
    ### 1️⃣ Ship the product
    - **Done when**: two customers run it from a config file alone
    - **Due**: 2026-12-31
    - **Projects**: [[02_Contexts/dev/relay/status|relay]]

Labels are matched with aliases (Japanese and English), the way next actions are. A ⏸️ or
✅ in front of the title pauses or completes a goal. The note stays the only copy: this module
parses it, computes which threads work toward which goal, and rewrites only the lines an edit
touches. Nothing here talks to the network or the database.
"""

from __future__ import annotations

import calendar
import hashlib
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from ..goal_session import is_session_item
from ..timestamps import parse_timestamp
from . import goal_outcome as outcome
from . import milestone_table

#: Section headings (``## …``) that hold the goals. Without one, every ``###`` counts.
SECTIONS = ("いま集中するもの", "目標", "Goals", "Current goals", "Focus")
#: Label aliases of the fields a goal may carry; the part before a bracket is compared.
LABELS = {
    "done_when": ("達成の定義", "判定", "完了の定義", "Done when", "Definition of done"),
    "due": ("期限", "Due", "Deadline"),
    "why": ("なぜ", "Why"),
    "projects": ("プロジェクト", "Projects", "Project"),
    # ADR-0039: related pages, shown as plain links (``ダッシュボード`` is the old name).
    "pages": ("参考リンク", "リンク", "Links", "ダッシュボード", "Dashboard", "Dashboards"),
    "metric": ("指標", "Metric", "Metrics", "KPI"),
    "focus": ("いまの注力", "Focus now", "Current focus"),
}
#: What a new field line is written as, per field.
WRITE_LABEL = {"done_when": "達成の定義", "due": "期限", "projects": "プロジェクト"}

STATE_ACTIVE = "active"
STATE_PAUSED = "paused"
STATE_DONE = "done"
STATES = (STATE_ACTIVE, STATE_PAUSED, STATE_DONE)
_STATE_MARK = {STATE_PAUSED: "⏸️", STATE_DONE: "✅"}

#: A person's choice of goal for a thread is a tag on its work item.
TAG_PREFIX = "goal:"
#: The tag that says "this thread works toward no goal".
TAG_NONE = "goal:none"

#: Finished threads stay under their goal this long, so progress is visible.
RECENT_DONE = timedelta(days=7)
#: A goal whose threads have all been quiet this long is flagged.
QUIET_DAYS = 14

MAX_TITLE_CHARS = 200
MAX_FIELD_CHARS = 1000
CONFIG_ENV = "CCDB_CONSOLE_GOALS_NOTE"
LIMIT_ENV = "CCDB_CONSOLE_GOALS_LIMIT"
# ADR-0033: a project's own definition of done, read from its overview.md.
DONE_CRITERIA_HEADINGS = (
    "ゴール・完了条件",
    "完了条件",
    "ゴール",
    "目的・ゴール",
    "達成条件",
    "goal",
    "goals",
    "done when",
    "definition of done",
)
DONE_CRITERIA_CHARS = 200
# The work no goal holds: threads started in the last ACTIVITY_DAYS, against the days before.
ACTIVITY_DAYS = 7
UNPLACED_WARN_ENV = "CCDB_CONSOLE_GOALS_UNPLACED_WARN"
UNPLACED_WARN_PERCENT = 30
UNPLACED_GROWTH_MIN = 3
# ADR-0036 / ADR-0039: the related pages a goal lists (never framed any more).
MAX_PAGES = 4
MAX_URL_CHARS = 2000
_URL_IN_TEXT = re.compile(r"\[([^\]]*)\]\((\S+?)\)|(\S+)")
# How much a goal is worked on: threads with activity in the last 7 / 30 days.
PROGRESS_WINDOWS = (7, 30)
#: Every "within the last …" the screen and the tree count by, and "not in the future".
WINDOWS = tuple(
    timedelta(days=d)
    for d in sorted(
        {0, RECENT_DONE.days, QUIET_DAYS, ACTIVITY_DAYS, 2 * ACTIVITY_DAYS, *PROGRESS_WINDOWS}
    )
)
GOOD_TOUCHED_7 = 3

_KEYCAPS = [f"{n}️⃣" for n in range(10)] + ["🔟"]
_NUMBER = re.compile(r"^(?:[0-9]️?⃣|🔟)\s*")
_MARK = re.compile(r"^(⏸️|⏸|✅)\s*")
_FIELD_BOLD = re.compile(r"^[-*+]\s+\*\*(?P<label>[^*]{1,40}?)\*\*\s*[:：]\s*(?P<value>.*)$")
_FIELD_PLAIN = re.compile(r"^[-*+]\s+(?P<label>[^:：*\[\]]{1,30}?)\s*[:：]\s*(?P<value>.*)$")
_BRACKET = re.compile(r"[（(]([^）)]*)[）)]")
_WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
_MDLINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_YMD = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
_YM = re.compile(r"(\d{4})-(\d{1,2})(?!\d|-\d)")
_STATUS_SUFFIX = re.compile(r"\s*[（(][^）)]*(?:🟢|🟡|🔴|⏸|着手|\d{4}-\d{2}-\d{2})[^）)]*[）)]\s*$")


class GoalError(ValueError):
    """A goal edit the note cannot take."""


# -- configuration -------------------------------------------------------------------------
def config_file() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "ebi-workspace" / "console-goals.txt"


def load_config(path: Path | None = None) -> dict[str, Any]:
    """The goals note (vault-relative) and the optional limit of active goals.

    ``CCDB_CONSOLE_GOALS_NOTE`` / ``CCDB_CONSOLE_GOALS_LIMIT`` win over the file, whose first
    non-comment line is the note and an optional ``limit: N`` line the limit.
    """
    note: str | None = os.environ.get(CONFIG_ENV) or None
    limit_text: str | None = os.environ.get(LIMIT_ENV) or None
    source = path or config_file()
    try:
        lines = source.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        lines = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("limit:"):
            limit_text = limit_text or line.split(":", 1)[1].strip()
        elif line.lower().startswith("frame:"):
            # ADR-0039 removed embedded dashboards; an old ``frame:`` line is ignored.
            continue
        elif note is None:
            note = line
    limit = None
    if limit_text and limit_text.isdigit() and int(limit_text) > 0:
        limit = int(limit_text)
    return {"note": clean_note_path(note) if note else None, "limit": limit}


def clean_note_path(value: Any) -> str:
    """A vault-relative Markdown path, or GoalError."""
    if not isinstance(value, str) or not value.strip() or len(value) > 1000:
        raise GoalError("The goals note must be a vault-relative path")
    text = value.strip()
    pure = PurePosixPath(text)
    if (
        "\\" in text
        or "\0" in text
        or pure.is_absolute()
        or any(p in ("", ".", "..") for p in pure.parts)
        or pure.suffix.lower() != ".md"
    ):
        raise GoalError("The goals note must be a vault-relative .md path")
    return pure.as_posix()


def save_config(note: str, limit: int | None, path: Path | None = None) -> None:
    target = path or config_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise GoalError("The goals configuration must not be a symbolic link")
    body = clean_note_path(note) + "\n" + (f"limit: {int(limit)}\n" if limit else "")
    temporary = target.with_name(f".{target.name}.tmp")
    temporary.write_text(body, encoding="utf-8")
    os.replace(temporary, target)


# -- parsing --------------------------------------------------------------------------------
@dataclass
class Block:
    """One goal's lines: ``start`` is its heading, ``end`` the first line after it."""

    start: int
    end: int


@dataclass
class Parsed:
    lines: list[str]
    section: tuple[int, int]
    blocks: list[Block] = field(default_factory=list)


def goal_id(title: str) -> str:
    """A short stable id for a goal title (the tag a person's choice is stored as)."""
    norm = re.sub(r"\s+", " ", plain(title)).strip().lower()
    return "g" + hashlib.sha1(norm.encode("utf-8")).hexdigest()[:8]


def plain(text: str) -> str:
    """Markdown inline markup reduced to what a person reads."""
    text = _WIKILINK.sub(lambda m: m[2] or PurePosixPath(m[1]).name, text)
    text = _MDLINK.sub(r"\1", text)
    return re.sub(r"\*\*|__|`", "", text).strip()


def done_criteria(overview: str) -> str | None:
    """The first lines of an overview's goal / done-when section, or None when not written."""
    lines: list[str] = []
    inside = False
    for raw in overview.splitlines():
        if raw.startswith("## "):
            if inside:
                break
            inside = raw[3:].strip().lower() in DONE_CRITERIA_HEADINGS
            continue
        if not inside or raw.startswith("#"):
            continue
        text = plain(re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[.\]\s+)?", "", raw))
        if not text or text.startswith("<!--") or text.startswith("{{"):
            continue
        lines.append(text)
    if not lines:
        return None
    joined = " / ".join(lines)
    return joined if len(joined) <= DONE_CRITERIA_CHARS else joined[: DONE_CRITERIA_CHARS - 1] + "…"


def page_url(url: str) -> str | None:
    """*url* when it is a plain https URL (no credentials), else None."""
    url = url.strip().rstrip("、,;")
    if len(url) > MAX_URL_CHARS or any(c.isspace() for c in url):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https" or not parts.hostname or "@" in parts.netloc:
        return None
    return url


def pages(values: list[str]) -> list[dict[str, str]]:
    """The https pages written on a goal's link lines: ``[title](url)`` or a bare URL."""
    out: list[dict[str, str]] = []
    for value in values:
        for match in _URL_IN_TEXT.finditer(value):
            title, link, bare = match.groups()
            url = page_url(link or bare or "")
            if url is None or any(d["url"] == url for d in out):
                continue
            host = urlsplit(url).hostname or url
            out.append({"url": url, "title": plain(title or "") or host})
    return out[:MAX_PAGES]


def unplaced_warn_percent() -> int:
    """The share of unplaced new threads that turns the activity line into a warning."""
    try:
        value = int(os.environ.get(UNPLACED_WARN_ENV, ""))
    except ValueError:
        return UNPLACED_WARN_PERCENT
    return value if 1 <= value <= 100 else UNPLACED_WARN_PERCENT


def activity(
    items: list[dict[str, Any]],
    goals: list[dict[str, Any]],
    project_kind: dict[str, str],
    now: datetime,
    warn_percent: int = UNPLACED_WARN_PERCENT,
    placed: dict[str, tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """How many threads started lately, and how many of them no goal and no project holds.

    Counted by when a thread started (last activity moves with every message, so a week could
    not be compared with the one before). A thread bound to a context only is unplaced: a
    context has no definition of done (ADR-0033). *placed* is :func:`assign` over the items
    that are not archived, when the caller has it.
    """
    window = timedelta(days=ACTIVITY_DAYS)
    kept = [i for i in items if not i.get("archived")]
    live_items = [i for i in kept if not is_session_item(i)]
    # Without the sessions a thread is placed as with them, unless it was started from one.
    sessions = {i["id"] for i in kept if is_session_item(i)}
    if placed is None or any(i.get("parent_id") in sessions for i in live_items if sessions):
        placed = assign(live_items, goals, project_kind)
    counts = {"started": 0, "unplaced": 0, "previous_started": 0, "previous_unplaced": 0}
    for item in live_items:
        start = parse_timestamp(item.get("created_at"))
        if start is None or start > now:
            continue
        age = now - start
        prefix = "" if age <= window else "previous_" if age <= 2 * window else None
        if prefix is None:
            continue
        counts[prefix + "started"] += 1
        if placed[item["id"]][0] == "none":
            counts[prefix + "unplaced"] += 1
    unplaced = counts["unplaced"]
    share = bool(counts["started"]) and unplaced * 100 >= warn_percent * counts["started"]
    growing = unplaced >= UNPLACED_GROWTH_MIN and unplaced > counts["previous_unplaced"]
    return {
        "days": ACTIVITY_DAYS,
        **counts,
        "warn": bool(unplaced) and (share or growing),
        "warn_percent": warn_percent,
    }


def _split_heading(raw: str) -> tuple[str, str, str]:
    """(state, number, title) of a ``###`` heading's text."""
    text = raw.strip()
    state = STATE_ACTIVE
    number = ""
    for _ in range(2):
        mark = _MARK.match(text)
        if mark:
            state = STATE_DONE if mark[1] == "✅" else STATE_PAUSED
            text = text[mark.end() :]
            continue
        num = _NUMBER.match(text)
        if num:
            number = num[0].strip()
            text = text[num.end() :]
    return state, number, text.strip()


def _field(line: str) -> tuple[str, str, str] | None:
    """(field, label as written, value) of a labelled bullet, or None."""
    match = _FIELD_BOLD.match(line) or _FIELD_PLAIN.match(line)
    if not match:
        return None
    label = match["label"].strip()
    base = _BRACKET.sub("", label).strip().lower()
    for name, aliases in LABELS.items():
        if any(base == a.lower() for a in aliases):
            return name, label, match["value"].strip()
    return None


def parse_due(text: str) -> str | None:
    """The first date in *text* as ISO, a bare month meaning its last day."""
    if not text:
        return None
    match = _YMD.search(text)
    if match:
        try:
            return date(int(match[1]), int(match[2]), int(match[3])).isoformat()
        except ValueError:
            return None
    match = _YM.search(text)
    if match:
        year, month = int(match[1]), int(match[2])
        if 1 <= month <= 12:
            return date(year, month, calendar.monthrange(year, month)[1]).isoformat()
    return None


def structure(text: str, sections: tuple[str, ...] = SECTIONS) -> Parsed:
    lines = text.split("\n")
    start, end = 0, len(lines)
    wanted = {s.lower() for s in sections}
    for number, line in enumerate(lines):
        if line.startswith("## ") and _BRACKET.sub("", line[3:]).strip().lower() in wanted:
            start = number + 1
            end = next(
                (n for n in range(start, len(lines)) if re.match(r"^#{1,2} ", lines[n])),
                len(lines),
            )
            break
    parsed = Parsed(lines=lines, section=(start, end))
    fence = False
    for number in range(start, end):
        line = lines[number]
        if line.startswith("```"):
            fence = not fence
        if fence or not line.startswith("### "):
            continue
        if parsed.blocks:
            parsed.blocks[-1].end = number
        parsed.blocks.append(Block(number, end))
    return parsed


def _goal(parsed: Parsed, block: Block) -> dict[str, Any]:
    lines = parsed.lines
    state, number, raw_title = _split_heading(lines[block.start][4:])
    title = _STATUS_SUFFIX.sub("", raw_title).strip() or raw_title
    found: dict[str, tuple[str, str, int]] = {}
    links: list[str] = []
    project_links: list[str] = []
    project_text: list[str] = []
    many: dict[str, list[str]] = {"pages": [], "metric": [], "focus": []}
    for n in range(block.start + 1, block.end):
        line = lines[n]
        parsed_field = _field(line)
        if parsed_field and parsed_field[0] in many:
            many[parsed_field[0]].append(parsed_field[2])
        if parsed_field and parsed_field[0] not in found:
            found[parsed_field[0]] = (parsed_field[1], parsed_field[2], n)
        targets = [m[1].strip() for m in _WIKILINK.finditer(line)]
        links.extend(targets)
        if parsed_field and parsed_field[0] == "projects":
            project_links.extend(targets)
            project_text.append(parsed_field[2])
    done_label, done_value, _ = found.get("done_when", ("", "", -1))
    due_value = found.get("due", ("", "", -1))[1]
    due = parse_due(due_value)
    # Keep the original editable value separate from the date used for sorting.
    prefix = _YMD.match(due_value) or _YM.match(due_value)
    annotation = plain(due_value[prefix.end() :]) if prefix and due else ""
    return {
        "id": goal_id(title),
        "number": number,
        "title": plain(title),
        "heading": raw_title,
        "state": state,
        "done_when": plain(done_value) or None,
        "due": due or parse_due(done_label),
        "due_source": due_value if due else None,
        "due_note": annotation,
        "why": plain(found.get("why", ("", "", -1))[1]) or None,
        "line": block.start + 1,
        "links": links,
        "project_links": project_links,
        "project_text": project_text,
        "pages": pages(many["pages"]),
        "metrics": outcome.metrics([plain(v) for v in many["metric"]]),
        "focus": outcome.focus([plain(v) for v in many["focus"]]),
    }


def parse_goals(text: str, sections: tuple[str, ...] = SECTIONS) -> list[dict[str, Any]]:
    """Every goal in the note's goals section, in the note's order."""
    parsed = structure(text, sections)
    return [_goal(parsed, b) for b in parsed.blocks]


def resolve_projects(
    goal: dict[str, Any],
    resolve: Any,
    source: str,
    projects: set[str],
) -> list[str]:
    """The Workspace projects a goal links, in the order the note names them.

    A link on the goal's projects line counts wherever it points inside a project; any
    other link in the section counts only when it points at a project's ``status.md`` or
    ``overview.md`` — a goal's prose links to plenty of notes that are not its projects.
    *resolve* maps ``(target, source note)`` to a vault path or None.
    """
    found: list[str] = []
    explicit = set(goal["project_links"])
    for target in goal["links"]:
        path = resolve(target, source)
        if not path or not path.startswith("02_Contexts/"):
            continue
        pure = PurePosixPath(path)
        if target not in explicit and pure.name not in ("status.md", "overview.md"):
            continue
        parts = pure.parent.parts[1:]
        for end in range(len(parts), 0, -1):
            candidate = "/".join(parts[:end])
            if candidate in projects:
                if candidate not in found:
                    found.append(candidate)
                break
    return found


def resolve_contexts(
    goal: dict[str, Any],
    resolve: Any,
    source: str,
    kinds: dict[str, str],
) -> list[str]:
    """The Workspace contexts a goal links, in the order the note names them (ADR-0034).

    A context holds no definition of done, so it is never a project goal; linking one puts the
    threads bound to it (and to no project) under this upper goal. It is linked from the
    projects line — a wikilink to any note of the context, or its path written as text
    (``biz/clients``) — or anywhere in the section by a link to its ``single-actions.md`` or
    ``AGENTS.md``. A link that lands inside a project is the project's, not its context's.
    """
    found: list[str] = []

    def add(path: str) -> None:
        if kinds.get(path) == "context" and path not in found:
            found.append(path)

    explicit = set(goal["project_links"])
    for target in goal["links"]:
        path = resolve(target, source)
        if not path or not path.startswith("02_Contexts/"):
            continue
        pure = PurePosixPath(path)
        if target not in explicit and pure.name not in ("single-actions.md", "AGENTS.md"):
            continue
        parts = pure.parent.parts[1:]
        for end in range(len(parts), 0, -1):
            candidate = "/".join(parts[:end])
            if kinds.get(candidate) == "project":
                break
            if kinds.get(candidate) == "context":
                add(candidate)
                break
    for text in goal.get("project_text", ()):
        for token in re.split(r"[、,，;；\s]+", _WIKILINK.sub(" ", text)):
            token = token.strip().strip("`").strip("/")
            if token.startswith("02_Contexts/"):
                token = token[len("02_Contexts/") :]
            add(token)
    return found


# -- milestones -----------------------------------------------------------------------------
def milestones(status_text: str) -> dict[str, Any]:
    """Progress through a project's milestones section: done / total and the next one."""
    done = total = 0
    upcoming: list[tuple[str, str]] = []
    for row in milestone_table.rows(status_text):
        # Status prose often gives a date when waiting began or a plan was withdrawn.
        if "✅" not in row.raw and re.search(
            r"取りやめ|中止済|見送り決定|\b(cancelled|canceled|withdrawn)\b", row.state, re.I
        ):
            continue
        total += 1
        if "✅" in row.raw:
            done += 1
            continue
        if re.search(
            r"先方次第|先方待ち|回答待ち|判断待ち|検討中|waiting on",
            f"{row.date} {row.state}",
            re.I,
        ):
            continue
        upcoming.append((parse_due(row.date) or "9999-12-31", plain(row.name)))
    upcoming.sort()
    nxt = (
        {"name": upcoming[0][1], "date": None if upcoming[0][0] == "9999-12-31" else upcoming[0][0]}
        if upcoming
        else None
    )
    return {"done": done, "total": total, "next": nxt}


# -- threads --------------------------------------------------------------------------------
def moments(items: list[dict[str, Any]], human_at: dict[str, str] | None) -> set[datetime]:
    """Every time the screen and the tree compare with now (over :data:`WINDOWS`)."""
    values = {i.get(name) for i in items for name in ("last_activity_at", "created_at")}
    values.update((human_at or {}).values())
    return {at for v in values if (at := parse_timestamp(v)) is not None}


def _under(path: str | None, project: str) -> bool:
    return bool(path) and (path == project or path.startswith(project + "/"))


def live(item: dict[str, Any], now: datetime) -> bool:
    """Whether a board item belongs on the goals screen: open, or finished in the last week."""
    if item.get("archived"):
        return False
    if item.get("bucket") != "done":
        return True
    when = parse_timestamp(item.get("last_activity_at")) or parse_timestamp(item.get("created_at"))
    return when is not None and now - when <= RECENT_DONE


def chosen_goal(item: dict[str, Any]) -> str | None:
    """The goal a person chose for *item* (``"none"`` for no goal), from its tags."""
    for tag in item.get("tags") or ():
        if isinstance(tag, str) and tag.startswith(TAG_PREFIX):
            return tag[len(TAG_PREFIX) :] or None
    return None


def with_goal_tag(tags: list[str] | tuple[str, ...], goal: str | None) -> list[str]:
    """*tags* with the person's goal choice replaced; None clears it (automatic again)."""
    kept = [t for t in tags if not t.startswith(TAG_PREFIX)]
    return sorted(kept + [TAG_PREFIX + goal]) if goal else sorted(kept)


def assign(
    items: list[dict[str, Any]],
    goals: list[dict[str, Any]],
    project_kind: dict[str, str],
) -> dict[str, tuple[str, str]]:
    """``item id → (where, why)``; where is ``goal:<id>``, ``project:<path>`` or ``none``.

    Strongest first: a person's choice (``chosen``), the thread's Workspace project linked
    to a goal (``project``), the parent's placement (``parent``), the thread's context linked
    to a goal (``context``; the deepest linked context wins). A project no goal links follows
    the deepest linked context it sits in (ADR-0035); a goal that links the project itself
    always wins over that. An item bound to a project neither reaches lands under that
    project; everything else is ``none``.
    """
    by_id = {i["id"]: i for i in items}
    known = {g["id"] for g in goals}
    out: dict[str, tuple[str, str]] = {}

    # Thousands of items share a few dozen folders: decide each folder once.
    @cache
    def by_project(path: str) -> tuple[str, str] | None:
        for goal in goals:
            if any(_under(path, p) for p in goal["projects"]):
                return (f"goal:{goal['id']}", "project")
        return None

    @cache
    def by_context(path: str) -> tuple[str, str] | None:
        best: tuple[int, str] | None = None
        for goal in goals:
            for context in goal.get("contexts") or ():
                if _under(path, context) and (best is None or len(context) > best[0]):
                    best = (len(context), goal["id"])
        return (f"goal:{best[1]}", "context") if best else None

    def own(item: dict[str, Any]) -> tuple[str, str] | None:
        choice = chosen_goal(item)
        if choice == "none":
            return ("none", "chosen")
        if choice in known:
            return (f"goal:{choice}", "chosen")
        path = item.get("workspace_path")
        return by_project(path) if path else None

    def place(item: dict[str, Any], seen: set[str]) -> tuple[str, str]:
        if item["id"] in out:
            return out[item["id"]]
        found = own(item)
        if found is None:
            parent = by_id.get(item.get("parent_id") or "")
            if parent is not None and parent["id"] not in seen:
                where, _ = place(parent, seen | {item["id"]})
                if where != "none":
                    found = (where, "parent")
        path = item.get("workspace_path")
        if found is None and path:
            found = by_context(path)
        if found is None:
            if path and project_kind.get(path) == "project":
                found = (f"project:{path}", "project")
            else:
                found = ("none", "none")
        out[item["id"]] = found
        return found

    for item in items:
        place(item, set())
    return out


def _project_of(path: str, project_kind: dict[str, str]) -> str | None:
    """The Workspace project *path* is (or sits in), or None when it is in no project."""
    parts = PurePosixPath(path).parts
    for n in range(len(parts), 0, -1):
        candidate = "/".join(parts[:n])
        if project_kind.get(candidate) == "project":
            return candidate
    return None


def _context_projects(
    members: list[dict[str, Any]],
    placed: dict[str, tuple[str, str]],
    project_kind: dict[str, str],
) -> list[str]:
    """Projects whose threads came under a goal through its linked context (ADR-0035)."""
    found: set[str] = set()
    for item in members:
        path = item.get("workspace_path")
        if not path or placed[item["id"]][1] != "context":
            continue
        project = _project_of(path, project_kind)
        if project:
            found.add(project)
    return sorted(found)


def _counts(members: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"running": 0, "yours": 0, "done": 0, "open": 0}
    for item in members:
        bucket = item.get("bucket")
        if bucket == "done":
            counts["done"] += 1
            continue
        counts["open"] += 1
        if item.get("running") or item.get("status") == "running":
            counts["running"] += 1
        if bucket == "me" or item.get("status") in ("waiting", "review", "action", "error"):
            counts["yours"] += 1
    return counts


def _age(value: str | None, now: datetime) -> timedelta | None:
    """How long ago *value* was; None without a time, or for one still to come."""
    at = parse_timestamp(value)
    return now - at if at is not None and at <= now else None


def _person_age(human_at: dict[str, str] | None, now: datetime) -> Any:
    """``item → timedelta | None``: how long ago the person last worked in the thread.

    With *human_at* (thread id → the person's last message there, ADR-0039) only a message a
    person wrote counts; without it (attention metering off) any activity does, as before.
    """
    if human_at is None:
        return lambda item: _age(item.get("last_activity_at"), now)
    return lambda item: _age(human_at.get(str(item.get("thread_id") or "")), now)


def _progress(
    members: list[dict[str, Any]], now: datetime, human_at: dict[str, str] | None = None
) -> dict[str, Any]:
    """How much the person works on a goal: started, finished, running, waiting, touched.

    ``level`` is ``good`` with GOOD_TOUCHED_7 or more threads the person worked in during the
    last week, ``low`` with any in the last 30 days, else ``none``. Started and finished count
    the threads the person worked in during the last 30 days; ``ai_only_*`` are the threads
    that moved in the window without the person (None when there is no record of the person).
    """
    short, long = (timedelta(days=d) for d in PROGRESS_WINDOWS)
    counts = _counts(members)
    person_age = _person_age(human_at, now)
    started_7 = started_30 = done_30 = touched_7 = touched_30 = ai_7 = ai_30 = 0
    # One pass: every goal looks at every thread it ever had.
    for item in members:
        spoke = person_age(item)
        moved = _age(item.get("last_activity_at"), now)
        recent = moved is not None and moved <= long
        if spoke is not None and spoke <= short:
            touched_7 += 1
        elif moved is not None and moved <= short:
            ai_7 += 1
        if spoke is None or spoke > long:
            ai_30 += recent
            continue
        touched_30 += 1
        done_30 += recent and item.get("bucket") == "done"
        started = _age(item.get("created_at"), now)
        if started is not None:
            started_7 += started <= short
            started_30 += started <= long
    level = "good" if touched_7 >= GOOD_TOUCHED_7 else "low" if touched_30 else "none"
    return {
        "started_7": started_7,
        "started_30": started_30,
        "done_30": done_30,
        "running": counts["running"],
        "yours": counts["yours"],
        "touched_7": touched_7,
        "touched_30": touched_30,
        "ai_only_7": None if human_at is None else ai_7,
        "ai_only_30": None if human_at is None else ai_30,
        "level": level,
    }


def focus_rate(
    items: list[dict[str, Any]],
    placed: dict[str, tuple[str, str]],
    now: datetime,
    human_at: dict[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Per window, the share of the person's recent threads that serve a goal (not a project
    alone). Without a record of the person, every thread active in the window counts."""
    person_age = _person_age(human_at, now)
    longest = timedelta(days=max(PROGRESS_WINDOWS))
    spoken = [
        (i, age)
        for i in items
        if (age := person_age(i)) is not None and age <= longest and not is_session_item(i)
    ]
    out: dict[str, dict[str, Any]] = {}
    for days in PROGRESS_WINDOWS:
        window = timedelta(days=days)
        recent = [i for i, age in spoken if age <= window]
        linked = sum(1 for i in recent if placed[i["id"]][0].startswith("goal:"))
        total = len(recent)
        out[str(days)] = {
            "days": days,
            "linked": linked,
            "total": total,
            "unlinked": total - linked,
            "percent": linked * 100 // total if total else None,
        }
    return out


def _quiet(members: list[dict[str, Any]], now: datetime) -> bool:
    stamps = [
        parse_timestamp(i.get("last_activity_at")) for i in members if i.get("bucket") != "done"
    ]
    stamps = [s for s in stamps if s is not None]
    return bool(stamps) and now - max(stamps) > timedelta(days=QUIET_DAYS)


def build(
    goals: list[dict[str, Any]],
    items: list[dict[str, Any]],
    projects: dict[str, dict[str, Any]],
    *,
    now: datetime | None = None,
    warn_percent: int = UNPLACED_WARN_PERCENT,
    human_at: dict[str, str] | None = None,
) -> dict[str, Any]:
    """The goals screen: each goal with its projects and threads, then what no goal holds.

    *goals* come from :func:`parse_goals` with ``projects`` (resolved Workspace paths) set;
    *projects* maps every Workspace path to ``{"kind", "name", "milestones", "done_when"}``.
    *human_at* maps a thread id to the person's last message in it (ISO time); with it the
    dashboard's numbers count only the person's time (ADR-0039), without it every thread.
    """
    now = now or datetime.now(UTC)
    shown = [i for i in items if live(i, now)]
    kinds = {p: v.get("kind", "") for p, v in projects.items()}
    placed = assign(shown, goals, kinds)
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in shown:
        groups.setdefault(placed[item["id"]][0], []).append(item)
    # The dashboard's numbers look back further than the tree shows (ADR-0036).
    counted = [i for i in items if not i.get("archived")]
    placed_all = assign(counted, goals, kinds)
    history: dict[str, list[dict[str, Any]]] = {}
    for item in counted:
        history.setdefault(placed_all[item["id"]][0], []).append(item)

    def project_view(path: str) -> dict[str, Any]:
        info = projects.get(path, {})
        return {
            "path": path,
            "name": info.get("name") or PurePosixPath(path).name,
            "milestones": info.get("milestones"),
            "done_when": info.get("done_when"),
            "defined": bool(info.get("done_when")),
        }

    out_goals = []
    for goal in goals:
        members = groups.get(f"goal:{goal['id']}", [])
        out_goals.append(
            {
                **{k: goal[k] for k in ("id", "number", "title", "state", "done_when", "due")},
                **{k: goal[k] for k in ("due_source", "due_note", "why", "line")},
                "projects": [project_view(p) for p in goal["projects"]],
                "contexts": [
                    {"path": c, "name": PurePosixPath(c).name} for c in goal.get("contexts") or ()
                ],
                "context_projects": [
                    project_view(p) for p in _context_projects(members, placed, kinds)
                ],
                "items": [i["id"] for i in members],
                "why_placed": {i["id"]: placed[i["id"]][1] for i in members},
                "counts": _counts(members),
                "quiet": _quiet(members, now),
                "progress": _progress(history.get(f"goal:{goal['id']}", []), now, human_at),
                "pages": list(goal.get("pages") or ()),
                "metrics": list(goal.get("metrics") or ()),
                "focus": goal.get("focus"),
            }
        )
    outside = []
    for key, members in groups.items():
        if not key.startswith("project:"):
            continue
        path = key[len("project:") :]
        if not any(i.get("bucket") != "done" for i in members):
            continue
        outside.append(
            {**project_view(path), "items": [i["id"] for i in members], "counts": _counts(members)}
        )
    outside.sort(key=lambda p: (-p["counts"]["open"], p["path"]))
    unlinked = [i["id"] for i in groups.get("none", []) if i.get("bucket") != "done"]
    return {
        "goals": out_goals,
        "outside": outside,
        "unlinked": unlinked,
        "activity": activity(items, goals, kinds, now, warn_percent, placed_all),
        "focus_rate": focus_rate(counted, placed_all, now, human_at),
        "basis": "all" if human_at is None else "human",
    }


# -- editing --------------------------------------------------------------------------------
def _clean_text(value: Any, name: str, limit: int, *, required: bool = False) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise GoalError(f"{name} must be text")
    text = " ".join(value.split())
    if required and not text:
        raise GoalError(f"{name} must not be empty")
    if len(text) > limit:
        raise GoalError(f"{name} is too long")
    return text


def _clean_due(value: Any) -> str:
    if value in (None, ""):
        return ""
    if not isinstance(value, str) or parse_due(value) is None:
        raise GoalError("due must be a date (YYYY-MM-DD or YYYY-MM)")
    return value.strip()


def _find(parsed: Parsed, gid: str) -> Block:
    for block in parsed.blocks:
        if _goal(parsed, block)["id"] == gid:
            return block
    raise GoalError("Unknown goal")


def _heading(state: str, number: str, title: str) -> str:
    mark = _STATE_MARK.get(state)
    prefix = mark or number
    return f"### {prefix} {title}" if prefix else f"### {title}"


def _set_field(lines: list[str], block: Block, name: str, value: str) -> list[str]:
    """*lines* with the goal's *name* field set to *value* (added after the heading if absent)."""
    for n in range(block.start + 1, block.end):
        found = _field(lines[n])
        if found and found[0] == name:
            if not value:
                return lines[:n] + lines[n + 1 :]
            bold = bool(_FIELD_BOLD.match(lines[n]))
            label = f"**{found[1]}**" if bold else found[1]
            return [*lines[:n], f"- {label}: {value}", *lines[n + 1 :]]
    if not value:
        return lines
    at = block.start + 1
    while at < block.end and not lines[at].strip():
        at += 1
    while at < block.end and _field(lines[at]):
        at += 1
    if at == block.start + 1 or not _field(lines[at - 1]):
        at = block.start + 1
        new = ["", f"- **{WRITE_LABEL[name]}**: {value}"]
        if at < len(lines) and lines[at].strip():
            new.append("")
        return [*lines[:at], *new, *lines[at:]]
    return [*lines[:at], f"- **{WRITE_LABEL[name]}**: {value}", *lines[at:]]


def _renumber(lines: list[str], parsed: Parsed) -> list[str]:
    """Give the active goals that carry a keycap number 1️⃣, 2️⃣, … in note order."""
    out = list(lines)
    count = 0
    for block in parsed.blocks:
        state, number, title = _split_heading(out[block.start][4:])
        if state != STATE_ACTIVE or not number:
            continue
        count += 1
        if count < len(_KEYCAPS):
            out[block.start] = _heading(state, _KEYCAPS[count], title)
    return out


def _uses_numbers(parsed: Parsed) -> bool:
    return any(_split_heading(parsed.lines[b.start][4:])[1] for b in parsed.blocks)


def _block_lines(lines: list[str], block: Block) -> list[str]:
    """A goal's lines without the blank lines and ``---`` rules that close it."""
    end = block.end
    while end > block.start + 1 and lines[end - 1].strip() in ("", "---"):
        end -= 1
    return lines[block.start : end]


def _rebuild(parsed: Parsed, order: list[int]) -> list[str]:
    lines = parsed.lines
    first = parsed.blocks[0].start
    last = parsed.blocks[-1]
    tail_start = last.start + len(_block_lines(lines, last))
    body: list[str] = []
    for index in order:
        body.extend(_block_lines(lines, parsed.blocks[index]))
        body.append("")
    tail = lines[tail_start : last.end]
    while tail and not tail[0].strip():
        tail = tail[1:]
    body.extend(tail)
    return lines[:first] + body + lines[last.end :]


def edit(text: str, action: dict[str, Any], *, sections: tuple[str, ...] = SECTIONS) -> str:
    """The note *text* after one edit; raises GoalError for an edit it cannot take.

    ``action`` is ``{"op": …}``: ``add`` (title, done_when, due), ``update`` (id and any of
    title, done_when, due), ``move`` (id, index among all goals), ``state`` (id, state) and
    ``link`` / ``unlink`` (id, link: a wikilink target such as ``02_Contexts/x/y/status``).
    Only the lines the edit is about change, except ``move``, which re-lays the section.
    """
    op = action.get("op")
    parsed = structure(text, sections)
    lines = parsed.lines
    if op == "add":
        title = _clean_text(action.get("title"), "title", MAX_TITLE_CHARS, required=True)
        done_when = _clean_text(action.get("done_when"), "done_when", MAX_FIELD_CHARS)
        due = _clean_due(action.get("due"))
        if any(_goal(parsed, b)["id"] == goal_id(title) for b in parsed.blocks):
            raise GoalError("A goal with this title already exists")
        active = [b for b in parsed.blocks if _split_heading(lines[b.start][4:])[0] == STATE_ACTIVE]
        numbered = _uses_numbers(parsed)
        number = _KEYCAPS[min(len(active) + 1, len(_KEYCAPS) - 1)] if numbered else ""
        new = [_heading(STATE_ACTIVE, number, title), ""]
        if done_when:
            new.append(f"- **{WRITE_LABEL['done_when']}**: {done_when}")
        if due:
            new.append(f"- **{WRITE_LABEL['due']}**: {due}")
        if active:
            anchor = active[-1]
            at = anchor.start + len(_block_lines(lines, anchor))
            result = [*lines[:at], "", *new, *lines[at:]]
        else:
            at = (
                parsed.section[1]
                if parsed.blocks or parsed.section != (0, len(lines))
                else len(lines)
            )
            while at > parsed.section[0] and not lines[at - 1].strip():
                at -= 1
            result = [*lines[:at], "", *new, "", *lines[at:]]
        return "\n".join(
            _renumber(result, structure("\n".join(result), sections)) if numbered else result
        )
    block = _find(parsed, str(action.get("id") or ""))
    if op == "update":
        # Forms send every field. Preserve raw Markdown for unchanged display values
        # (especially month-only deadlines with explanatory notes).
        current = _goal(parsed, block)
        action = {
            k: v
            for k, v in action.items()
            if k not in ("title", "due", "done_when") or v != (current[k] or "")
        }
        state, number, raw = _split_heading(lines[block.start][4:])
        result = list(lines)
        if "title" in action:
            title = _clean_text(action.get("title"), "title", MAX_TITLE_CHARS, required=True)
            suffix = _STATUS_SUFFIX.search(raw)
            keep = suffix[0] if suffix else ""
            if goal_id(title) != goal_id(_STATUS_SUFFIX.sub("", raw).strip() or raw) and any(
                _goal(parsed, b)["id"] == goal_id(title) for b in parsed.blocks
            ):
                raise GoalError("A goal with this title already exists")
            mark = _MARK.match(lines[block.start][4:].strip())
            result[block.start] = _heading(state, number if not mark else "", title + keep)
        for name in ("done_when", "due"):
            if name not in action:
                continue
            value = (
                _clean_due(action[name])
                if name == "due"
                else _clean_text(action[name], name, MAX_FIELD_CHARS)
            )
            reparsed = structure("\n".join(result), sections)
            here = next(b for b in reparsed.blocks if b.start == block.start)
            result = _set_field(result, here, name, value)
        return "\n".join(result)
    if op == "state":
        wanted = action.get("state")
        if wanted not in STATES:
            raise GoalError(f"state must be one of {', '.join(STATES)}")
        _, number, title = _split_heading(lines[block.start][4:])
        numbered = _uses_numbers(parsed)
        result = list(lines)
        result[block.start] = _heading(wanted, number or ("1️⃣" if numbered else ""), title)
        if numbered:
            result = _renumber(result, structure("\n".join(result), sections))
        return "\n".join(result)
    if op == "move":
        index = action.get("index")
        if isinstance(index, bool) or not isinstance(index, int):
            raise GoalError("index must be an integer")
        order = list(range(len(parsed.blocks)))
        current = parsed.blocks.index(block)
        order.pop(current)
        order.insert(max(0, min(index, len(order))), current)
        result = _rebuild(parsed, order)
        if _uses_numbers(parsed):
            result = _renumber(result, structure("\n".join(result), sections))
        return "\n".join(result)
    if op in ("link", "unlink"):
        target = _clean_text(action.get("link"), "link", 1000, required=True)
        if "]]" in target or "[[" in target or "|" in target:
            raise GoalError("link must be a note path")
        name = PurePosixPath(target).parent.name or target
        found_line = None
        for n in range(block.start + 1, block.end):
            parsed_field = _field(lines[n])
            if parsed_field and parsed_field[0] == "projects":
                found_line = n
                break
        result = list(lines)
        if op == "link":
            link = f"[[{target}|{name}]]"
            if found_line is None:
                return "\n".join(_set_field(result, block, "projects", link))
            if target in [m[1].strip() for m in _WIKILINK.finditer(lines[found_line])]:
                return text
            result[found_line] = lines[found_line].rstrip() + f"、{link}"
            return "\n".join(result)
        if found_line is None:
            raise GoalError("This project is not linked on a projects line")
        kept = [m[0] for m in _WIKILINK.finditer(lines[found_line]) if m[1].strip() != target]
        if len(kept) == len(list(_WIKILINK.finditer(lines[found_line]))):
            raise GoalError("This project is not linked on a projects line")
        if not kept:
            return "\n".join(result[:found_line] + result[found_line + 1 :])
        label = _field(lines[found_line])
        bold = bool(_FIELD_BOLD.match(lines[found_line]))
        head = f"**{label[1]}**" if bold and label else (label[1] if label else "プロジェクト")
        result[found_line] = f"- {head}: " + "、".join(kept)
        return "\n".join(result)
    raise GoalError("Unknown goal edit")
