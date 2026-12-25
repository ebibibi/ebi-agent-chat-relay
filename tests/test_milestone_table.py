"""The milestones section is read by what its columns say, not by their position."""

from __future__ import annotations

import pytest

from claude_discord.console import goals as gl
from claude_discord.console import milestone_table as mt
from claude_discord.console.workspace import Workspace
from tests.test_console_workspace import notes as workspace_notes

notes = workspace_notes
LAUNCH = {"name": "Launch", "date": "2026-12-06"}


def section(*lines: str, heading: str = "## マイルストーン") -> str:
    return "\n".join(["# Garden shop", heading, "", *lines, "", "## 次のアクション", "| a | b |"])


@pytest.mark.parametrize(
    "table",
    [
        ["| マイルストーン | 目標日 | 状態 |", "|---|---|---|", "| Launch | 2026-12-06 | ⬜ |"],
        ["| 目標日 | マイルストーン | 状態 |", "|---|---|---|", "| 2026-12-06 | Launch | ⬜ |"],
        ["| Status | Due date | Milestone |", "|:-:|---|---|", "| ⬜ | 2026-12-06 | Launch |"],
        ["| 期日（予定） | 内容 | 状態 |", "|---|---|---|", "| 2026年12月6日 | Launch | ⬜ |"],
        ["| # | Date | Work |", "|---|---|---|", "| 1 | 2026-12-06 | Launch |"],
        # No known header: the column holding nothing but dates is the date.
        ["| X | Y | Z |", "|---|---|---|", "| 2026/12/06（日） | Launch | ⬜ |"],
        ["| 2026-12-06 | Launch | ⬜ |"],
        ["| Launch | 2026-12-06 | ⬜ |"],
        ["- [ ] Launch 📅2026-12-06"],
        ["- [ ] 2026-12-06: Launch"],
    ],
)
def test_the_name_and_the_date_are_found_whatever_the_order(table):
    assert gl.milestones(section(*table)) == {"done": 0, "total": 1, "next": LAUNCH}


@pytest.mark.parametrize(
    ("heading", "read"),
    [
        ("## Milestones", True),
        ("## 🏁 マイルストーン", True),
        ("## マイルストーン（2027年春まで）", True),
        ("### マイルストーン", True),
        ("## マイルストーンの注記", False),
        ("## 当初のマイルストーン", False),
        ("## Milestones we dropped", False),
    ],
)
def test_the_section_heading(heading, read):
    text = section("| Launch | 2026-12-06 | ⬜ |", heading=heading)
    assert gl.milestones(text)["total"] == int(read)


def test_a_date_in_a_name_or_a_state_is_not_the_milestone_date():
    text = section(
        "| Milestone | Date | Status |",
        "|---|---|---|",
        "| Move the 2026-01 stock | 2026-12-06 | ⬜ since 2026-09-01 |",
        "| Undated | TBD | ⬜ asked 2026-08-01 |",
    )
    assert gl.milestones(text)["next"] == {"name": "Move the 2026-01 stock", "date": "2026-12-06"}
    assert [r.date for r in mt.rows(text)] == ["2026-12-06", "TBD"]


def test_a_table_without_a_date_column_reads_the_date_in_its_state():
    text = section(
        "| マイルストーン | 状態 |", "|---|---|", "| Launch | ⬜ 2026-12-06 |", "| Plan | ✅ |"
    )
    assert gl.milestones(text) == {"done": 1, "total": 2, "next": LAUNCH}


def test_code_blocks_and_later_tables_are_kept_apart():
    text = section(
        "```",
        "| Sample | 2020-01-01 | ⬜ |",
        "```",
        "| Date | Milestone |",
        "|---|---|",
        "| 2026-12-06 | Launch |",
        "",
        "| Milestone | Date |",
        "|---|---|",
        "| Second shop | 2027-03-01 |",
        "- [x] Plan 2026-10-01",
    )
    assert gl.milestones(text) == {"done": 1, "total": 3, "next": LAUNCH}


def test_the_schedule_names_the_same_milestone(notes):
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    status.write_text(
        section("| Date | Milestone | Status |", "|---|---|---|", "| 2026-12-06 | Launch | ⬜ |"),
        encoding="utf-8",
    )
    workspace = Workspace(notes)
    [found] = workspace.entry("Work/Client/Website")["milestones"]
    assert found == {"line": 6, "name": "Launch", "date": "2026-12-06"}
    revision = workspace.entry("Work/Client/Website")["revision"]
    workspace.set_due("Work/Client/Website", revision, "2026-12-20", milestone_line=6)
    assert "| 2026-12-20 | Launch | ⬜ |" in status.read_text(encoding="utf-8")
    revision = workspace.entry("Work/Client/Website")["revision"]
    workspace.finish_milestone("Work/Client/Website", revision, 6)
    assert gl.milestones(status.read_text(encoding="utf-8"))["done"] == 1
