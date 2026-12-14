"""The goal tree (ADR-0042): frontmatter key, pillars by heading depth, tree assembly."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from claude_discord.console import goal_tree as gt
from claude_discord.console import goal_tree_check as gc
from claude_discord.console import goals as gl

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


# -- the switch -------------------------------------------------------------------------------
@pytest.mark.parametrize(("value", "on"), [("", False), ("0", False), ("1", True), ("on", True)])
def test_switch_is_off_unless_turned_on(monkeypatch, value, on):
    monkeypatch.setenv(gt.SWITCH_ENV, value)
    assert gt.enabled() is on


def test_switch_is_off_without_the_variable(monkeypatch):
    monkeypatch.delenv(gt.SWITCH_ENV, raising=False)
    assert gt.enabled() is False


# -- frontmatter ------------------------------------------------------------------------------
def test_goal_value_reads_the_key_only_inside_frontmatter():
    assert gt.goal_value("---\ntitle: x\ngoal: contracts\n---\nbody\n") == "contracts"
    assert gt.goal_value("---\ngoal: TOP\n---\n") == "top"
    assert gt.goal_value("---\ngoal: 'none'\n---\n") == "none"
    assert gt.goal_value("goal: top\n") is None
    assert gt.goal_value("---\ngoal:\n---\n") is None
    assert gt.goal_value("# no frontmatter\n---\ngoal: top\n---\n") is None


def test_setting_the_key_adds_a_block_when_there_is_none():
    assert gt.with_goal_value("# Title\nbody\n", "top") == "---\ngoal: top\n---\n# Title\nbody\n"


def test_setting_the_key_keeps_every_other_line():
    text = "---\ntags: [a]\nupdated: 2026-01-01\n---\n# T\n\n最終更新: 2026-01-01\n"
    out = gt.with_goal_value(text, "contracts")
    wanted = "updated: 2026-01-01\ngoal: contracts\n---"
    assert out == text.replace("updated: 2026-01-01\n---", wanted)
    assert gt.with_goal_value(out, "none") == out.replace("goal: contracts", "goal: none")


def test_removing_the_key_removes_a_block_left_empty():
    text = "---\ngoal: top\n---\n# T\n"
    assert gt.with_goal_value(text, None) == "# T\n"
    kept = "---\na: 1\ngoal: top\n---\n# T\n"
    assert gt.with_goal_value(kept, None) == "---\na: 1\n---\n# T\n"
    assert gt.with_goal_value("# T\n", None) == "# T\n"


def test_crlf_files_stay_crlf():
    text = "---\r\na: 1\r\n---\r\nbody\r\n"
    out = gt.with_goal_value(text, "top")
    assert out == "---\r\na: 1\r\ngoal: top\r\n---\r\nbody\r\n"
    assert gt.goal_value(out) == "top"


@pytest.mark.parametrize("bad", ["", "a b", "x" * 41, "-x", "../x", 3, None])
def test_clean_value_refuses_what_is_not_an_id(bad):
    with pytest.raises(gt.TreeError):
        gt.clean_value(bad)


def test_clean_value_accepts_top_none_and_ids():
    assert gt.clean_value(" Top ") == "top"
    assert gt.clean_value("contracts-2") == "contracts-2"


# -- pillars ----------------------------------------------------------------------------------
NOTE = """# Goals

## 目標

### 1️⃣ Work
- **ID**: work
- **達成の定義**: contracts renewed

#### Clients
- ID: `clients`

##### Big client

#### Products

### 2️⃣ Health

## Log
### not a goal
"""


def test_pillars_nest_by_heading_depth():
    pillars = gt.parse_pillars(NOTE)
    by_title = {p["title"]: p for p in pillars}
    assert [p["title"] for p in pillars] == ["Work", "Clients", "Big client", "Products", "Health"]
    assert by_title["Work"]["id"] == "work"
    assert by_title["Work"]["parent"] is None
    assert by_title["Clients"]["parent"] == "work"
    assert by_title["Big client"]["parent"] == "clients"
    assert by_title["Products"]["parent"] == "work"
    assert by_title["Health"]["parent"] is None
    assert by_title["Work"]["done_when"] == "contracts renewed"


def test_a_pillar_without_id_keeps_the_title_hash_and_an_id_keeps_it_as_alias():
    pillars = {p["title"]: p for p in gt.parse_pillars(NOTE)}
    assert pillars["Health"]["id"] == gl.goal_id("Health")
    assert pillars["Work"]["aliases"] == [gl.goal_id("Work")]


# -- the tree ---------------------------------------------------------------------------------
def folder(path, kind="context", setting=None):
    return {
        "path": path,
        "kind": kind,
        "name": path.rsplit("/", 1)[-1],
        "setting": setting,
        "file": f"02_Contexts/{path}/AGENTS.md",
        "revision": "r",
    }


def item(iid, path=None, **extra):
    return {"id": iid, "bucket": "later", "workspace_path": path, "tags": [], **extra}


def test_without_pillars_the_folder_tree_is_the_goal_tree():
    tree = gt.build([], [folder("A"), folder("A/p", "project"), folder("B")], [], now=NOW)
    assert tree["roots"] == ["f:A", "f:B"]
    assert tree["nodes"]["f:A"]["children"] == ["f:A/p"]
    assert tree["loose"] == []


def test_with_pillars_unplaced_top_folders_wait_for_a_parent():
    pillars = gt.parse_pillars(NOTE)
    tree = gt.build(pillars, [folder("A"), folder("A/p", "project")], [], now=NOW)
    assert tree["roots"] == ["p:work", f"p:{gl.goal_id('Health')}"]
    assert tree["loose"] == ["f:A"]
    assert tree["nodes"]["f:A/p"]["where"] == gt.LOOSE


def test_keys_move_a_folder_and_its_followers():
    pillars = gt.parse_pillars(NOTE)
    folders = [
        folder("A", setting="clients"),
        folder("A/x", "project"),
        folder("B", setting="top"),
        folder("C", setting="none"),
        folder("C/y", "project"),
        folder("C/z", "project", setting="work"),
    ]
    tree = gt.build(pillars, folders, [], now=NOW)
    nodes = tree["nodes"]
    assert nodes["f:A"]["parent"] == "p:clients"
    assert nodes["f:A"]["why"] == gt.BY_KEY
    assert nodes["f:A/x"]["parent"] == "f:A"
    assert nodes["f:A/x"]["where"] == gt.IN_TREE
    assert "f:B" in tree["roots"]
    assert nodes["f:C"]["where"] == gt.OUT
    assert nodes["f:C/y"]["where"] == gt.OUT
    assert nodes["f:C/z"]["parent"] == "p:work"  # its own key brings it back
    assert nodes["f:C"]["follow"] == 1
    assert tree["out"] == 2


def test_the_old_projects_line_places_folders_and_the_key_wins():
    pillars = gt.parse_pillars(NOTE)
    pillars[0]["linked"] = ["A", "B"]
    folders = [folder("A"), folder("B", setting="clients")]
    tree = gt.build(pillars, folders, [], now=NOW)
    assert tree["nodes"]["f:A"]["parent"] == "p:work"
    assert tree["nodes"]["f:A"]["why"] == gt.BY_NOTE
    assert tree["nodes"]["f:B"]["parent"] == "p:clients"
    assert tree["nodes"]["f:B"]["default"] == "p:work"


def test_an_unknown_id_leaves_the_folder_waiting_and_says_so():
    tree = gt.build(gt.parse_pillars(NOTE), [folder("A", setting="gone")], [], now=NOW)
    assert tree["loose"] == ["f:A"]
    assert tree["nodes"]["f:A"]["unknown"] is True


def test_a_hash_tag_still_finds_a_pillar_that_now_has_an_id():
    pillars = gt.parse_pillars(NOTE)
    tagged = item("t1", tags=[f"goal:{gl.goal_id('Work')}"])
    tree = gt.build(pillars, [], [tagged], now=NOW)
    assert tree["nodes"]["p:work"]["items"] == ["t1"]


def test_threads_hang_on_their_nearest_entry_and_counts_roll_up():
    folders = [folder("A"), folder("A/p", "project")]
    items = [
        item("t1", "A/p/sub", status="running", running=True),
        item("t2", "A", bucket="me"),
        item("t3", parent_id="t1"),
        item("t4", tags=["goal:none"], workspace_path="A"),
        item("t5"),
        item("t6", "Gone/away"),
    ]
    tree = gt.build([], folders, items, now=NOW)
    nodes = tree["nodes"]
    assert nodes["f:A/p"]["items"] == ["t1", "t3"]
    assert nodes["f:A"]["items"] == ["t2"]
    assert nodes["f:A"]["counts"]["running"] == 1
    assert nodes["f:A"]["counts"]["yours"] == 1
    assert nodes["f:A"]["counts"]["open"] == 3
    assert sorted(tree["unbound"]) == ["t5", "t6"]
    assert tree["stale"] == 1


def test_old_finished_threads_are_left_out():
    old = item("t1", "A", bucket="done", last_activity_at="2026-11-01T00:00:00+00:00")
    tree = gt.build([], [folder("A")], [old], now=NOW)
    assert tree["nodes"]["f:A"]["items"] == []


def test_busy_children_come_first_and_pillars_keep_note_order():
    folders = [folder("A"), folder("A/a", "project"), folder("A/b", "project")]
    items = [item("t1", "A/b", bucket="me")]
    tree = gt.build([], folders, items, now=NOW)
    assert tree["nodes"]["f:A"]["children"] == ["f:A/b", "f:A/a"]


# -- stale bindings ---------------------------------------------------------------------------
def test_stale_paths_are_counted_with_a_guess():
    known = {"Co", "Co/Products", "Co/Products/Study", "Hobby", "Hobby/Music", "A", "B/Study2"}
    items = [
        item("t1", "Old/Study", title="First"),
        item("t2", "Old/Study"),
        item("t3", "Hobby/Music"),
        item("t4", "Hobby/Gone"),  # its context still exists, but the folder itself is gone
        item("t5", "Nowhere/x"),
        item("t6", None),
    ]
    known.add("Co/Products/Study")
    known.discard("Co/Products/Study")
    known.add("New/Study")
    out = gt.stale_paths(items, known)
    assert [(s["path"], s["count"], s["guess"], s["archive"]) for s in out] == [
        ("Old/Study", 2, "New/Study", None),
        ("Hobby/Gone", 1, None, None),
        ("Nowhere/x", 1, None, None),
    ]
    assert out[0]["threads"] == [
        {"id": "t1", "title": "First", "status": None},
        {"id": "t2", "title": "t2", "status": None},
    ]


def test_finished_threads_on_a_gone_folder_are_history_not_work():
    items = [
        item("t1", "Old/P", bucket="done"),
        item("t2", "Old/P", archived=True),
        item("t3", "Gone/Q", bucket="done"),
        item("t4", "Old/P", status="waiting"),
    ]
    out = gt.stale_paths(items, {"W"})
    assert [(s["path"], s["count"]) for s in out] == [("Old/P", 1)]
    assert [t["id"] for t in out[0]["threads"]] == ["t4"]


def test_an_archived_project_is_told_apart_from_a_moved_one():
    known = {"Office", "Work", "Work/Survey"}
    archived = {"Office/_archive/Survey"}
    items = [item("t1", "Office/Survey"), item("t2", "Office/Survey"), item("t3", "Old/Site")]
    out = gt.stale_paths(items, known, archived=lambda p: gt.archive_of(p, archived.__contains__))
    assert [(s["path"], s["guess"], s["archive"]) for s in out] == [
        # Same name elsewhere, but the folder was archived: nothing to rebind, only to finish.
        ("Office/Survey", None, "Office/_archive/Survey"),
        ("Old/Site", None, None),
    ]


def test_archive_candidates_go_from_the_parent_up_to_the_root():
    assert gt.archive_candidates("A/B/C") == [
        "A/B/_archive/C",
        "A/_archive/B/C",
        "A/_archive/C",
        "_archive/A/B/C",
        "_archive/C",
    ]
    assert gt.archive_candidates("P") == ["_archive/P"]
    assert gt.archive_of("A/B", {"A/_archive/B"}.__contains__) == "A/_archive/B"
    assert gt.archive_of("A/B", {"A/B"}.__contains__) is None


@pytest.mark.parametrize("bad", ["", "/abs", "a/../b", "a//b", "../x", 3, None])
def test_archive_of_never_looks_outside_the_folder_tree(bad):
    seen = []
    assert gt.archive_of(bad, lambda p: seen.append(p) or True) is None
    assert seen == []


def test_a_rebound_sub_path_keeps_its_place_when_it_exists():
    known = {"New", "New/sub"}
    assert gt.moved("Old/sub", "Old", "New", known) == "New/sub"
    assert gt.moved("Old/gone", "Old", "New", known) == "New"
    assert gt.moved("Old", "Old", "New", known) == "New"


@pytest.mark.parametrize("bad", ["", "/abs", "a/../b", "a//b", "a/./b", "a\\b", 3])
def test_safe_path_refuses_what_is_not_a_folder_path(bad):
    with pytest.raises(gt.TreeError):
        gt.safe_path(bad)


def test_a_note_link_agreeing_with_the_folders_keeps_the_folder_parent():
    pillars = gt.parse_pillars(NOTE)
    pillars[0]["linked"] = ["Co", "Co/inside", "Other/elsewhere"]
    pillars[3]["linked"] = ["Co/products"]  # Products: another pillar
    folders = [
        folder("Co"),
        folder("Co/inside", "project"),
        folder("Co/products"),
        folder("Other"),
        folder("Other/elsewhere", "project"),
    ]
    nodes = gt.build(pillars, folders, [], now=NOW)["nodes"]
    assert nodes["f:Co"]["parent"] == "p:work"
    assert nodes["f:Co/inside"]["parent"] == "f:Co"
    assert nodes["f:Co/products"]["parent"] == f"p:{gl.goal_id('Products')}"
    assert nodes["f:Other/elsewhere"]["parent"] == "p:work"


# -- how far each goal has come ---------------------------------------------------------------
def _ms(done, total, name=None, date=None):
    return {"done": done, "total": total, "next": {"name": name, "date": date} if name else None}


def test_a_pillar_adds_up_the_milestones_of_every_project_below_it():
    pillars = gt.parse_pillars(NOTE)
    folders = [
        {**folder("A", setting="work")},
        {**folder("A/p", "project"), "milestones": _ms(2, 3, "late", "2027-03-01")},
        {**folder("B", setting="clients")},
        {**folder("B/q", "project"), "milestones": _ms(1, 4, "soon", "2027-01-05")},
        {**folder("B/r", "project"), "milestones": _ms(0, 0)},
        {**folder("C", setting="top")},
        {**folder("C/s", "project"), "milestones": _ms(5, 5)},
    ]
    nodes = gt.build(pillars, folders, [], now=NOW)["nodes"]
    work = nodes["p:work"]["rollup"]
    # The sub-pillar's project counts for the pillar above it too; a table of 0 does not.
    assert work == {
        "done": 3,
        "total": 7,
        "projects": 2,
        "next": {"name": "soon", "date": "2027-01-05", "project": "q"},
    }
    assert nodes["p:clients"]["rollup"]["total"] == 4
    assert nodes[f"p:{gl.goal_id('Health')}"]["rollup"] is None
    assert "rollup" not in nodes["f:C"]


def test_an_undated_next_milestone_comes_after_a_dated_one():
    folders = [
        folder("A", setting="work"),
        {**folder("A/p", "project"), "milestones": _ms(0, 1, "someday")},
        {**folder("A/q", "project"), "milestones": _ms(0, 1, "dated", "2027-06-01")},
    ]
    nodes = gt.build(gt.parse_pillars(NOTE), folders, [], now=NOW)["nodes"]
    assert nodes["p:work"]["rollup"]["next"]["name"] == "dated"


def test_a_pillar_gets_the_dashboard_engagement_from_the_person_s_threads():
    pillars = gt.parse_pillars(NOTE)
    folders = [folder("A", setting="clients")]
    recent = "2026-12-09T00:00:00+00:00"
    items = [
        item("t1", "A", thread_id=1, last_activity_at=recent),
        item("t2", "A", thread_id=2, last_activity_at=recent),
        item("t3", "A", thread_id=3, last_activity_at=recent),
        # Finished long ago: off the tree, still counted like the dashboard (30-day window).
        item("t4", "A", thread_id=4, bucket="done", last_activity_at="2026-11-20T00:00:00+00:00"),
        item("t5", "A", thread_id=5, archived=True, last_activity_at=recent),
    ]
    human = {"1": recent, "2": recent, "3": recent, "4": "2026-11-20T00:00:00+00:00"}
    nodes = gt.build(pillars, folders, items, now=NOW, human_at=human)["nodes"]
    clients = nodes["p:clients"]["progress"]
    assert clients["level"] == "good"
    assert clients["touched_7"] == 3
    assert clients["touched_30"] == 4
    # The parent pillar sees its sub-pillar's work; a pillar with none is red.
    assert nodes["p:work"]["progress"]["level"] == "good"
    assert nodes[f"p:{gl.goal_id('Health')}"]["progress"]["level"] == "none"
    assert "progress" not in nodes["f:A"]


def test_the_ai_working_alone_does_not_count_as_the_person_s_time():
    pillars = gt.parse_pillars(NOTE)
    recent = "2026-12-09T00:00:00+00:00"
    items = [item("t1", "A", thread_id=1, last_activity_at=recent)]
    nodes = gt.build(pillars, [folder("A", setting="work")], items, now=NOW, human_at={})["nodes"]
    progress = nodes["p:work"]["progress"]
    assert progress["level"] == "none"
    assert progress["ai_only_7"] == 1


def test_focus_rate_counts_threads_under_any_goal():
    pillars = gt.parse_pillars(NOTE)
    folders = [folder("A", setting="clients"), folder("B", setting="top")]
    recent = "2026-12-09T00:00:00+00:00"
    items = [
        item("t1", "A", thread_id=1, last_activity_at=recent),
        item("t2", "B", thread_id=2, last_activity_at=recent),
        item("t3", None, thread_id=3, last_activity_at=recent),
        item("t4", tags=["goal:work"], thread_id=4, last_activity_at=recent),
        item("t5", "A", thread_id=5, last_activity_at="2026-11-25T00:00:00+00:00"),
    ]
    tree = gt.build(pillars, folders, items, now=NOW)
    assert tree["basis"] == "all"
    week, month = tree["focus_rate"]["7"], tree["focus_rate"]["30"]
    assert (week["linked"], week["total"], week["percent"]) == (2, 4, 50)
    assert (month["linked"], month["total"]) == (3, 5)
    assert gt.build(pillars, folders, items, now=NOW, human_at={})["basis"] == "human"


# -- the state of each project --------------------------------------------------------------
def _project(path, status=None, setting=None):
    text = f"---\nstatus: {status}\n---\n" if status else "# P\n"
    return {**folder(path, "project", setting), "record": gc.record_meta(text)}


def test_each_project_carries_its_state_and_a_goal_counts_them():
    pillars = gt.parse_pillars(NOTE)
    folders = [
        folder("A", setting="work"),
        _project("A/p", "active"),
        _project("A/q", "maintenance"),
        _project("A/r", "someday"),
        _project("A/s", "wip"),
        folder("B", setting="clients"),
        _project("B/t", "waiting"),
        _project("B/u"),
    ]
    nodes = gt.build(pillars, folders, [], now=NOW)["nodes"]
    assert nodes["f:A/p"]["status"] == "active" and nodes["f:A/p"]["status_note"] is None
    assert nodes["f:A/q"]["status"] == "maintenance"
    # Older words read as their state; unknown or missing reads as active, with a note.
    assert (nodes["f:A/r"]["status"], nodes["f:A/r"]["status_note"]) == ("paused", "legacy")
    assert (nodes["f:A/s"]["status"], nodes["f:A/s"]["status_raw"]) == ("active", "wip")
    assert nodes["f:A/s"]["status_note"] == "unknown"
    assert nodes["f:B/u"]["status_note"] == "unset"
    # A goal counts every project below it, sub-goals' too, in the vocabulary's order.
    assert nodes["p:work"]["statuses"] == {"active": 3, "waiting": 1, "maintenance": 1, "paused": 1}
    assert list(nodes["p:work"]["statuses"]) == ["active", "waiting", "maintenance", "paused"]
    assert nodes["p:clients"]["statuses"] == {"active": 1, "waiting": 1}
    assert nodes["f:A"]["statuses"] == {"active": 2, "maintenance": 1, "paused": 1}
    assert nodes["f:A/p"]["statuses"] == {}
    assert "status" not in nodes["f:A"] and "status" not in nodes["p:work"]
