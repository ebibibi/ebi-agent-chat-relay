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
    text = gr.brief(report, "/vault", "02_Contexts/goals.md", data)
    assert text.startswith("[GOAL TREE REFRESH]")
    assert "the whole goal tree" in text and "02_Contexts/goals.md" in text
    for must in ("## マイルストーン", "✅", "最終更新", "/api/threads/", "ONE decision"):
        assert must in text
    assert "No commits or pushes" in text and "list truncated" in text
