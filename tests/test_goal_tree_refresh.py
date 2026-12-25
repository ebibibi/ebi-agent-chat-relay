"""What a goal tree refresh covers and tells its agent (ADR-0047): pure, no files."""

from __future__ import annotations

import json

import pytest

from claude_discord.console import goal_tree as gt
from claude_discord.console import goal_tree_check as gc
from claude_discord.console import goal_tree_refresh as gr
from claude_discord.console.goal_tree_refresh_api import fit
from tests.test_goal_tree_check import NOW, folder, item

MS_OLD = {"done": 1, "total": 3, "next": {"name": "Plan", "date": "2026-03-15"}}


def tree_of(folders, items=(), pillars=()):
    return gt.build(list(pillars), folders, list(items), now=NOW)


def test_the_scope_lists_folders_oldest_record_first_with_their_threads():
    folders = [
        folder("Work"),
        {**folder("Work/Old"), "milestones": MS_OLD, "next": "Write the plan"},
        folder("Work/New"),
    ]
    folders[0]["kind"] = "context"
    items = [
        item("a", "Work/Old", at="2026-12-01T00:00:00Z", thread_id="111"),
        item("b", "Work/Old/sub", at="2026-12-05T00:00:00Z"),
        item("c", "Work/Old", archived=True),
        item("self", "Work/Old"),
    ]
    meta = {"Work/Old": {"updated": "2026-03-01"}, "Work/New": {"updated": "2026-12-09"}}
    report = gr.scope(tree_of(folders, items), meta, items, node="f:Work", exclude={"self"})
    assert report["kind"] == "context" and report["path"] == "Work"
    # Undated first, then the oldest record.
    assert [f["path"] for f in report["folders"]] == ["Work", "Work/Old", "Work/New"]
    old = report["folders"][1]
    assert old["next_milestone"] == {"name": "Plan", "date": "2026-03-15"}
    assert old["next_action"] == "Write the plan"
    # Newest thread first; archived threads and the refresh itself left out.
    assert [t["id"] for t in old["threads"]] == ["b", "a"]
    assert old["threads"][1]["thread_id"] == "111"
    assert report["folder_count"] == 3 and not report["truncated"]


def test_a_pillar_scope_carries_its_rolled_up_milestone_and_an_unknown_node_fails():
    pillars = [{"id": "launch", "title": "Launch", "linked": ["Work/Old"]}]
    folders = [{**folder("Work/Old", setting="launch"), "milestones": MS_OLD}]
    tree = tree_of(folders, pillars=pillars)
    report = gr.scope(tree, {}, [], node="p:launch")
    assert report["pillar"] == "launch" and report["path"] is None
    assert report["pillars"][0]["next_milestone"]["name"] == "Plan"
    assert [f["path"] for f in report["folders"]] == ["Work/Old"]
    whole = gr.scope(tree, {}, [])
    assert whole["node"] is None and whole["title"] is None
    with pytest.raises(gc.CheckError):
        gr.scope(tree, {}, [], node="f:nope")


def test_the_brief_names_the_sources_the_limits_and_fits_the_command_line():
    folders = [folder(f"Work/P{n:03}") for n in range(200)]
    meta = {f["path"]: {"updated": "2026-01-01"} for f in folders}
    report = gr.scope(tree_of(folders), meta, [])
    assert report["folder_count"] == 200 and len(report["folders"]) == gr.MAX_FOLDERS
    data = fit(report, limit=4000)
    assert len(data.encode()) <= 4000 and json.loads(data)["truncated"] is True
    assert len(json.loads(fit(report))["paths"]) == 200
    text = gr.brief(report, "/vault", "02_Contexts/goals.md", data)
    assert "single-actions.md" in text and "active Workspace" in text
    assert text.startswith("[GOAL TREE REFRESH]")
    assert "the whole goal tree" in text and "02_Contexts/goals.md" in text
    for must in ("## マイルストーン", "✅", "最終更新", "/api/threads/", "ONE decision"):
        assert must in text
    assert "No commits or pushes" in text and "list truncated" in text


def test_a_scope_of_several_folders_is_managed_and_one_folder_is_not():
    assert gr.managed({"folder_count": 2}) and gr.managed({"folder_count": 17})
    assert not gr.managed({"folder_count": 1}) and not gr.managed({"folder_count": 0})


def test_the_single_brief_checks_the_repositories_and_the_fit_without_delegating():
    report = gr.scope(tree_of([folder("Work/Only")]), {}, [], node="f:Work/Only")
    text = gr.brief(report, "/vault", None, fit(report))
    assert "Go and look at every repository" in text and "az repos" in text
    assert "Do not stop at the update date" in text
    assert "Assess each project against the goal" in text and "done-when" in text
    assert "ONE decision" in text
    assert "MANAGER" not in text and "/api/spawn" not in text


def test_the_managed_brief_delegates_one_project_at_a_time_and_reviews_the_pillar():
    pillars = [{"id": "launch", "title": "Launch", "linked": ["Work/A", "Work/B"]}]
    folders = [folder("Work/A", setting="launch"), folder("Work/B", setting="launch")]
    report = gr.scope(tree_of(folders, pillars=pillars), {}, [], node="p:launch")
    text = gr.brief(report, "/vault", "02_Contexts/goals.md", fit(report))
    assert "MANAGER" in text and "parent" in text
    # Children: spawned with this thread as parent, reporting back, capped in total.
    assert "/api/spawn" in text and "parent_thread_id" in text and '"notify_parent": true' in text
    assert f"At most {gr.MAX_CHILDREN} children in total" in text
    # Each child gets the deep per-project check, the write rules and the fit assessment.
    assert "ONE AT A TIME" in text and "Go and look at every repository" in text
    assert "Do not stop at the update date" in text and "No commits or pushes" in text
    assert "no decision cards from the child" in text
    # The parent reviews the pillar and combines every judgement call into one card.
    assert "review each pillar" in text and "missing" in text and "no longer needed" in text
    assert "ONE decision request" in text and "covers" in text


def test_every_goal_brief_asks_a_few_questions_now_and_schedules_the_rest():
    one = gr.scope(tree_of([folder("Work/Only")]), {}, [], node="f:Work/Only")
    many = gr.scope(tree_of([folder("Work/A"), folder("Work/B")]), {}, [])
    checked = {"node": None, "title": None, "total": 0, "truncated": False}
    briefs = [
        gr.brief(one, "/vault", None, fit(one)),
        gr.brief(many, "/vault", None, fit(many)),
        gr.gc.brief(checked, "/vault", "[]"),
    ]
    assert "MANAGER" in briefs[1] and "MANAGER" not in briefs[0]
    for text in briefs:
        assert f"At most {gr.gc.MAX_QUESTIONS} questions go into ONE decision request" in text
        assert "- [ ] 🧑 <question>" in text and "📅YYYY-MM-DD" in text
        assert "already asks" in text and "how many you scheduled" in text


def test_the_managed_brief_reads_full_child_reports_and_applies_the_answer():
    pillars = [{"id": "launch", "title": "Launch", "linked": ["Work/A", "Work/B"]}]
    folders = [folder("Work/A", setting="launch"), folder("Work/B", setting="launch")]
    report = gr.scope(tree_of(folders, pillars=pillars), {}, [], node="p:launch")
    text = gr.brief(report, "/vault", None, fit(report))
    # Relayed reports are cut short: children write the whole report to a file the
    # manager reads.
    assert gr.REPORT_FILE in text and "COMPLETE report" in text
    assert "read the child's" in text and "full report file" in text
    # After the person answers the card, the manager applies the choices and reports once.
    assert "carry out the answer" in text and "apply what they" in text
    assert "you make yourself" in text and "goes to a child thread" in text
    assert "report the outcome ONCE" in text
    # A one-folder refresh has no children and no report files.
    single = gr.scope(tree_of([folder("Work/Only")]), {}, [], node="f:Work/Only")
    assert gr.REPORT_FILE not in gr.brief(single, "/vault", None, fit(single))
