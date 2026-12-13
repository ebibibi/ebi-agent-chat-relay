"""The GTD weekly-review checks of the goal tree's projects: pure, no files, no model."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from claude_discord.console import goal_tree as gt
from claude_discord.console import goal_tree_check as gc
from claude_discord.console import goal_tree_gtd as gtd
from claude_discord.console.workspace import _milestones, _tasks, _waiting

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


def status(
    *,
    state: str = "active",
    updated: str = "2026-12-08",
    nxt: str = "- [ ] Write the draft\n",
    waiting: str = "- なし\n",
    milestones: str = "",
) -> str:
    return (
        f"---\nstatus: {state}\nupdated: {updated}\n---\n# P\n## 現在地\nok\n"
        f"## 次のアクション\n{nxt}## 連絡待ち\n{waiting}{milestones}"
    )


def entry_of(path: str, text: str) -> dict:
    """The Workspace entry the board would read from *text*."""
    return {
        "path": path,
        "tasks": _tasks(text, True),
        "waiting": _waiting(text),
        "milestones": _milestones(text),
    }


def judged(
    text: str,
    *,
    overview: str | None = "## ゴール\n- shipped\n",
    items=(),
    logged: str | None = None,
    pillars=(),
    setting: str | None = None,
):
    """``(kinds, report)`` of one project ``W/P`` described by its status.md *text*."""
    path = "W/P"
    entry = entry_of(path, text)
    from claude_discord.console import goals as gl

    folder = {
        "path": path,
        "kind": "project",
        "name": "P",
        "setting": setting,
        "done_when": gl.done_criteria(overview) if overview else None,
        "milestones": gl.milestones(text),
    }
    meta = {path: {**gc.record_meta(text), "gtd": gtd.gtd_meta(text, entry, overview)}}
    meta[path]["logged"] = logged
    tree = gt.build(list(pillars), [folder], list(items), now=NOW)
    tree["stale_paths"] = []
    report = gc.find(tree, [entry], meta, list(items), now=NOW)
    found = sorted(f["kind"] for f in report["findings"] if f["kind"] in gtd.KINDS)
    return found, report


def thread(item_id: str, *, status: str = "idle", at: str = "2026-12-09T10:00:00Z", **extra):
    return {
        "id": item_id,
        "title": item_id,
        "status": status,
        "bucket": "done" if status == "done" else "idle",
        "workspace_path": "W/P",
        "workspace_source": extra.pop("source", "pinned"),
        "last_activity_at": at,
        **extra,
    }


# -- reading ------------------------------------------------------------------------------------
def test_meta_counts_doable_waiting_and_table_actions():
    text = status(
        nxt="- [ ] Draft\n- [ ] ⏳ Review (waiting for the client)\n- [x] Old\n"
        "| 優先度 | タスク |\n|---|---|\n| 🔴 | Call the bank |\n| ✅ 完了 | Paid |\n",
        waiting="- Client / Feedback 📅2026-12-20\n- なし\n",
    )
    meta = gtd.gtd_meta(text, entry_of("W/P", text), "## 目的\nwhy\n")
    assert meta == {
        "open": 3,  # two open tasks and one open table row
        "doable": 2,
        "waiting": 1,  # "なし" is a placeholder, not someone to wait on
        "external": False,
        "scheduled": "2026-12-20",
        "outcome": False,
        "purpose": True,
    }


def test_an_outside_tracker_is_recognised_only_in_the_next_actions_prose():
    text = status(nxt="Work is tracked in GitHub Issues: https://github.com/o/r/issues\n")
    assert gtd.gtd_meta(text, entry_of("W/P", text))["external"] is True
    # A checked task that mentions an issue does not make the project externally managed.
    text = status(nxt="- [x] Fix https://github.com/o/r/issues/3\n")
    assert gtd.gtd_meta(text, entry_of("W/P", text))["external"] is False


def test_outcome_headings_the_goals_parser_does_not_read_count_as_an_outcome():
    assert gtd.outcome_meta("## 最終ゴール\n- x\n") == {"outcome": True, "purpose": False}
    assert gtd.outcome_meta("## Definition of done\n") == {"outcome": False, "purpose": False}
    assert gtd.outcome_meta("## 背景\n") == {"outcome": False, "purpose": False}
    assert gtd.outcome_meta(None) == {"outcome": False, "purpose": False}


def test_log_date_is_the_latest_dated_heading_wherever_it_is():
    assert gtd.log_date(b"# Log\n## 2026-03-01 a\n## 2026-11-02 b\n") == "2026-11-02"
    assert gtd.log_date(b"# Log\n## 2026-12-01 new\n\n## 2026-01-01 old\n") == "2026-12-01"
    assert gtd.log_date(b"# Log\nno dates 2026-12-31 in prose\n") is None
    assert gtd.log_date(None) is None


# -- deciding -----------------------------------------------------------------------------------
def test_a_healthy_project_has_no_finding():
    found, report = judged(status())
    assert found == []
    assert report["suppressed"] == {}


def test_missing_next_action_carries_its_evidence():
    found, report = judged(status(nxt="- [x] Done already\n"))
    assert found == ["missing_next"]
    [finding] = [f for f in report["findings"] if f["kind"] == "missing_next"]
    assert finding["path"] == "W/P"
    assert finding["evidence"] | {"done_when": None} == {
        "status": "active",
        "open_tasks": 0,
        "doable_tasks": 0,
        "waiting": 0,
        "milestones": {"done": 0, "total": 0},
        "done_when": None,
        "purpose": False,
        "last_trace": "2026-12-08",
        "last_source": "status",
        "idle_days": 2,
        "moving_threads": 0,
        "next_date": None,
    }
    assert report["counts"]["missing_next"] == 1


@pytest.mark.parametrize(
    ("text", "items", "why"),
    [
        # Waiting on someone named in 連絡待ち.
        (status(nxt="", waiting="- Client / Feedback\n"), (), gtd.WHY_WAITING),
        # Every open action waits.
        (status(nxt="- [ ] ⏳ Signed contract (待ち)\n"), (), gtd.WHY_WAITING),
        # The project's own status says it waits.
        (status(state="waiting", nxt=""), (), gtd.WHY_WAITING),
        # A follow-up date still to come.
        (status(nxt="", waiting="- 📅2027-01-15 ask again\n"), (), gtd.WHY_WAITING),
        # A milestone dated in the future: waiting for that date.
        (
            status(
                nxt="",
                milestones="## マイルストーン\n| マイルストーン | 目標日 | 状態 |\n|---|---|---|\n"
                "| Launch | 2027-04-01 | ⬜ |\n",
            ),
            (),
            gtd.WHY_SCHEDULED,
        ),
        # Kept in an outside tracker.
        (status(nxt="Next steps live in the Forgejo issues.\n"), (), gtd.WHY_EXTERNAL),
        # A thread is moving right now.
        (status(nxt=""), (thread("a", status="running", running=True),), gtd.WHY_ACTIVE),
    ],
)
def test_no_next_action_is_explained_by_the_files_or_the_board(text, items, why):
    found, report = judged(text, items=items)
    assert "missing_next" not in found
    assert report["suppressed"].get(why) == 1


@pytest.mark.parametrize(
    ("state", "why"),
    [("completed", gtd.WHY_CLOSED), ("paused", gtd.WHY_PAUSED), ("someday", gtd.WHY_PAUSED)],
)
def test_finished_and_paused_projects_are_left_alone(state, why):
    found, report = judged(status(state=state, nxt="", updated="2025-01-01"), overview=None)
    assert found == []
    assert report["suppressed"] == {why: 1}


def test_a_project_under_a_paused_pillar_is_left_alone():
    pillars = [{"id": "g1", "title": "Goal", "depth": 0, "state": "paused"}]
    found, report = judged(status(nxt=""), pillars=pillars, setting="g1")
    assert found == []
    assert report["suppressed"] == {gtd.WHY_PILLAR: 1}


def test_planning_and_unknown_statuses_still_count_as_moving():
    assert judged(status(state="planning", nxt=""))[0] == ["missing_next"]
    text = status(nxt="").replace("status: active\n", "")
    assert judged(text)[0] == ["missing_next"]


def test_missing_outcome_unless_an_overview_names_one():
    found, report = judged(status(), overview="## 目的\nto learn\n")
    assert found == ["missing_outcome"]
    [finding] = report["findings"]
    assert finding["evidence"]["purpose"] is True
    assert judged(status(), overview=None)[0] == ["missing_outcome"]
    assert judged(status(), overview="## 最終ゴール\n- live\n")[0] == []


def test_every_milestone_done_asks_for_an_outcome_review_instead():
    table = (
        "## マイルストーン\n| マイルストーン | 目標日 | 状態 |\n|---|---|---|\n"
        "| A | 2026-10-01 | ✅ |\n| B | 2026-11-01 | ✅ |\n"
    )
    found, report = judged(status(nxt="", milestones=table), overview=None)
    # The review may close the project: no missing next action or outcome on top of it.
    assert found == ["review_outcome"]
    [finding] = report["findings"]
    assert finding["evidence"]["milestones"] == {"done": 2, "total": 2}
    # A finished project is not asked again.
    assert judged(status(state="completed", nxt="", milestones=table))[0] == []


def test_stalled_needs_every_dated_trace_to_be_old():
    old = status(updated="2026-10-01")
    found, report = judged(old)
    assert found == ["stalled"]
    [finding] = report["findings"]
    assert finding["evidence"]["idle_days"] == 70
    assert finding["evidence"]["last_source"] == "status"
    # A recent log entry or a recently finished thread is a trace.
    assert judged(old, logged="2026-12-01")[0] == []
    done = thread("a", status="done", at="2026-12-05T09:00:00Z")
    assert judged(old, items=[done])[0] == []
    # A guessed binding is too loose to count either way.
    guessed = thread("b", status="done", at="2026-12-05T09:00:00Z", source="heuristic")
    assert judged(old, items=[guessed])[0] == ["stalled"]


def test_stalled_is_never_claimed_without_a_date_or_against_a_wait():
    undated = status().replace("updated: 2026-12-08\n", "")
    found, report = judged(undated)
    assert found == []
    assert report["suppressed"] == {gtd.WHY_NO_DATE: 1}
    waiting = status(updated="2026-10-01", waiting="- Bank / approval\n")
    found, report = judged(waiting)
    assert found == []
    assert report["suppressed"] == {gtd.WHY_WAITING: 1}


def test_contexts_and_projects_without_a_record_get_no_gtd_finding():
    folders = [
        {"path": "W", "kind": "context", "name": "W", "setting": None},
        {"path": "W/P", "kind": "project", "name": "P", "setting": None},
    ]
    tree = gt.build([], folders, [], now=NOW)
    tree["stale_paths"] = []
    report = gc.find(tree, [], {}, [], now=NOW)
    assert not [f for f in report["findings"] if f["kind"] in gtd.KINDS]
    assert report["suppressed"] == {gtd.WHY_NO_RECORD: 1}


def test_overdue_milestone_is_not_hidden_by_a_later_target():
    table = (
        "## マイルストーン\n| マイルストーン | 目標日 | 状態 |\n|---|---|---|\n"
        "| Draft | 2026-01-01 | ⬜ |\n| Launch | 2027-01-01 | ⬜ |\n"
    )
    assert "missing_next" in judged(status(nxt="", milestones=table))[0]


def test_tracker_pointer_without_local_action_section():
    text = "# Project\nTasks are managed in GitHub Issues.\n"
    assert gtd.gtd_meta(text, entry_of("W/P", text))["external"]
    assert gtd.criteria("## 最終ゴール\n- live\n") == "live"
    assert gtd.criteria("## Definition of done\n<!-- pending -->\n") is None


@pytest.mark.parametrize(
    ("line", "placeholder"),
    [
        ("なし", True),
        ("なし（報告ベースで進める）", True),
        ("（なし）", True),
        ("None", True),
        ("-", True),
        ("Nakamura / contract", False),
        ("Nonaka-san / reply", False),
        ("なしえ / reply", False),
    ],
)
def test_only_real_placeholders_are_dropped_from_waiting(line, placeholder):
    text = status(waiting=f"- {line}\n")
    assert gtd.gtd_meta(text, entry_of("W/P", text))["waiting"] == (0 if placeholder else 1)
