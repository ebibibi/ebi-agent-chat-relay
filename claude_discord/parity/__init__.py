"""The feature x frontend parity matrix (ADR-0040).

``matrix.toml`` beside this module says, for every capability a person has,
whether it works on Discord, the Ebi AI Console and Teams. This module loads it,
checks that it is well formed, and renders ``docs/parity.md`` from it.

What the matrix *claims* is checked elsewhere: ``tests/test_parity_matrix.py``
holds it against the commands and Cogs that exist, and
``tests/test_parity_scenarios.py`` runs the capabilities that have a scenario on
every frontend and requires the result to match the cell.
"""

from __future__ import annotations

import dataclasses
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from claude_code_core.frontend import SurfaceCapabilities

__all__ = [
    "AREAS",
    "FRONTENDS",
    "MATRIX_PATH",
    "Capability",
    "Cell",
    "MatrixError",
    "load_matrix",
    "parse_matrix",
    "render_markdown",
]

#: Columns, in the order they are shown.
FRONTENDS: tuple[str, ...] = ("discord", "console", "teams")
#: Sections of the rendered page, in order, with their headings.
AREAS: Mapping[str, str] = {
    "conversation": "Conversation",
    "automation": "Waits, schedules, notifications and triggers",
    "command": "Commands",
}
MATRIX_PATH = Path(__file__).with_name("matrix.toml")

Status = Literal["yes", "gap", "n/a"]
_STATUSES: frozenset[str] = frozenset({"yes", "gap", "n/a"})
_CAPABILITY_FIELDS: frozenset[str] = frozenset(
    f.name for f in dataclasses.fields(SurfaceCapabilities)
)
_ISSUE_URL = "https://github.com/ebibibi/ebi-agent-chat-relay/issues/{}"


class MatrixError(ValueError):
    """The matrix file is malformed. The message lists every problem found."""


@dataclass(frozen=True)
class Cell:
    """One capability on one frontend."""

    status: Status
    via: str | None = None
    issue: int | None = None
    reason: str | None = None
    capability_field: str | None = None


@dataclass(frozen=True)
class Capability:
    """One row: a thing a person can do, and where it works."""

    id: str
    title: str
    area: str
    cells: Mapping[str, Cell]
    scenario: str | None = None
    cogs: tuple[str, ...] = ()
    discord_commands: tuple[str, ...] = ()
    console_commands: tuple[str, ...] = ()
    teams_commands: tuple[str, ...] = ()

    def cell(self, frontend: str) -> Cell:
        return self.cells[frontend]


def load_matrix(path: Path = MATRIX_PATH) -> tuple[Capability, ...]:
    """Read and validate the matrix file."""
    with path.open("rb") as handle:
        return parse_matrix(tomllib.load(handle))


def parse_matrix(data: Mapping[str, Any]) -> tuple[Capability, ...]:
    """Build the rows from parsed TOML, raising one error that lists every problem."""
    problems: list[str] = []
    rows: list[Capability] = []
    seen: set[str] = set()
    raw_rows = data.get("capability")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise MatrixError("the matrix has no [[capability]] rows")
    for index, raw in enumerate(raw_rows):
        where = f"row {index + 1}"
        if not isinstance(raw, dict):
            problems.append(f"{where}: not a table")
            continue
        row_id = raw.get("id")
        if isinstance(row_id, str) and row_id:
            where = row_id
            if row_id in seen:
                problems.append(f"{where}: duplicate id")
            seen.add(row_id)
        else:
            problems.append(f"{where}: missing id")
        row = _parse_row(raw, where, problems)
        if row is not None:
            rows.append(row)
    if problems:
        raise MatrixError("invalid parity matrix:\n  " + "\n  ".join(problems))
    return tuple(rows)


def _parse_row(raw: Mapping[str, Any], where: str, problems: list[str]) -> Capability | None:
    before = len(problems)
    title = raw.get("title")
    if not isinstance(title, str) or not title:
        problems.append(f"{where}: missing title")
    area = raw.get("area")
    if area not in AREAS:
        problems.append(f"{where}: area must be one of {sorted(AREAS)}")
    scenario = raw.get("scenario")
    if scenario is not None and (not isinstance(scenario, str) or not scenario):
        problems.append(f"{where}: scenario must be a non-empty string")
    lists = {
        key: _string_list(raw.get(key, []), f"{where}: {key}", problems)
        for key in ("cogs", "discord_commands", "console_commands", "teams_commands")
    }
    cells: dict[str, Cell] = {}
    for frontend in FRONTENDS:
        cell = _parse_cell(raw.get(frontend), f"{where}.{frontend}", problems)
        if cell is not None:
            cells[frontend] = cell
    unknown = set(raw) - {"id", "title", "area", "scenario", *lists, *FRONTENDS}
    if unknown:
        problems.append(f"{where}: unknown keys {sorted(unknown)}")
    if len(problems) > before:
        return None
    return Capability(
        id=str(raw["id"]),
        title=str(title),
        area=str(area),
        cells=cells,
        scenario=scenario,
        cogs=lists["cogs"],
        discord_commands=lists["discord_commands"],
        console_commands=lists["console_commands"],
        teams_commands=lists["teams_commands"],
    )


def _string_list(value: Any, where: str, problems: list[str]) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        problems.append(f"{where} must be a list of non-empty strings")
        return ()
    return tuple(value)


def _parse_cell(raw: Any, where: str, problems: list[str]) -> Cell | None:
    """A cell must say yes, or carry what makes a gap or an n/a checkable."""
    if not isinstance(raw, dict):
        problems.append(f"{where}: missing (unknowns are not allowed; record a gap instead)")
        return None
    status = raw.get("status")
    if status not in _STATUSES:
        problems.append(f"{where}: status must be one of {sorted(_STATUSES)}")
        return None
    unknown = set(raw) - {"status", "via", "issue", "reason", "capability_field"}
    if unknown:
        problems.append(f"{where}: unknown keys {sorted(unknown)}")
    reason = raw.get("reason")
    issue = raw.get("issue")
    field = raw.get("capability_field")
    if status == "gap":
        if not isinstance(issue, int) or issue <= 0:
            problems.append(f"{where}: a gap needs the issue that will close it")
        if not isinstance(reason, str) or not reason.strip():
            problems.append(f"{where}: a gap needs a one-line reason")
    elif status == "n/a":
        if field not in _CAPABILITY_FIELDS:
            problems.append(
                f"{where}: n/a needs capability_field naming a SurfaceCapabilities field"
            )
        if not isinstance(reason, str) or not reason.strip():
            problems.append(f"{where}: n/a needs a reason")
    elif issue is not None or field is not None:
        problems.append(f"{where}: a yes cell takes no issue or capability_field")
    if isinstance(reason, str) and "\n" in reason.strip():
        problems.append(f"{where}: reason must be one line")
    return Cell(
        status=status,
        via=raw.get("via"),
        issue=issue if isinstance(issue, int) else None,
        reason=reason if isinstance(reason, str) else None,
        capability_field=field if isinstance(field, str) else None,
    )


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

_ADR = "adr/0040-make-every-feature-work-the-same-on-every-frontend.md"
_HEADER = f"""\
# Frontend parity

<!-- Generated from claude_discord/parity/matrix.toml by
     `python -m claude_discord.parity --write`. Do not edit by hand:
     tests/test_parity_matrix.py fails when this page is out of date. -->

Which capabilities work on which frontend ([ADR-0040]({_ADR}),
[#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838)).
Parity means a person can do the same things and gets the same results; how it is
operated may follow the frontend (a button, a reaction or a typed `/command`).

- ✅ works · ❌ gap: does not work yet, with the issue that closes it · ➖ not applicable:
  the platform cannot do it (`SurfaceCapabilities` says so) and the row says what is offered instead
- Rows marked 🧪 are run on all three frontends by `tests/test_parity_scenarios.py`;
  a ✅ that stops working, or a ❌ that starts working, fails CI.
"""


def render_markdown(rows: Iterable[Capability]) -> str:
    """The checked-in ``docs/parity.md``."""
    rows = tuple(rows)
    out = [_HEADER, _summary(rows)]
    for area, heading in AREAS.items():
        in_area = [r for r in rows if r.area == area]
        if not in_area:
            continue
        out.append(f"## {heading}\n")
        out.append("| Capability | Discord | Console | Teams |")
        out.append("|---|---|---|---|")
        for row in in_area:
            mark = " 🧪" if row.scenario else ""
            cells = " | ".join(_cell_text(row.cell(f)) for f in FRONTENDS)
            out.append(f"| {row.title}{_commands(row)}{mark} | {cells} |")
        notes = _notes(in_area)
        if notes:
            out.append("")
            out.extend(notes)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _summary(rows: tuple[Capability, ...]) -> str:
    lines = ["## Summary\n", "| | Discord | Console | Teams |", "|---|---|---|---|"]
    for status, label in (("yes", "✅ works"), ("gap", "❌ gap"), ("n/a", "➖ n/a")):
        counts = " | ".join(
            str(sum(1 for r in rows if r.cell(f).status == status)) for f in FRONTENDS
        )
        lines.append(f"| {label} | {counts} |")
    only_discord = [
        r.title
        for r in rows
        if r.cell("discord").status == "yes"
        and all(r.cell(f).status == "gap" for f in FRONTENDS if f != "discord")
    ]
    lines.append("")
    lines.append(f"**Discord only** ({len(only_discord)}): " + ", ".join(only_discord) + ".")
    lines.append("")
    return "\n".join(lines)


def _commands(row: Capability) -> str:
    names = [f"`/{c}`" for c in row.discord_commands]
    return f" ({', '.join(names)})" if names else ""


def _cell_text(cell: Cell) -> str:
    if cell.status == "yes":
        return "✅"
    if cell.status == "gap":
        return f"❌ [#{cell.issue}]({_ISSUE_URL.format(cell.issue)})"
    return "➖"


def _notes(rows: Iterable[Capability]) -> list[str]:
    notes: list[str] = []
    for row in rows:
        for frontend in FRONTENDS:
            cell = row.cell(frontend)
            if cell.status == "yes":
                continue
            label = frontend.capitalize()
            if cell.status == "gap":
                notes.append(f"- **{row.title}** on {label}: {cell.reason}")
            else:
                notes.append(
                    f"- **{row.title}** on {label} (n/a, `{cell.capability_field}`): {cell.reason}"
                )
    return notes
