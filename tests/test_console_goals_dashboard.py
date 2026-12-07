"""The goals dashboard (ADR-0036, ADR-0039): what each goal aims at in numbers, how much of
the person's time it gets, what comes next, and how much of the work serves a goal at all."""

from __future__ import annotations

from datetime import UTC, datetime

from claude_discord.console import goals as gl

NOW = datetime(2026, 12, 4, tzinfo=UTC)

NOTE = """## 目標

### 1️⃣ Grow the channel

- **達成の定義**: one inquiry a month
- **なぜ**: the best way in
- **指標**: 指名相談 1 / 月1件（前回 0）
- **ダッシュボード**: [YouTube](https://dash.example.com/youtube), https://stats.example.org/sns?x=1
- **Dashboard**: http://insecure.example.com/, javascript:alert(1), https://user:pw@evil.example.com/
- **プロジェクト**: [[02_Contexts/media/status|media]]
- いまの注力: 2️⃣ one **video** a month

### 2️⃣ Stay healthy

- **達成の定義**: no new re-checks
- **参考リンク**: [体重の記録](https://health.example.com/weight)

### 3️⃣ Learn the drums
"""


def item(item_id: str, **kw) -> dict:
    base = {
        "id": item_id,
        "thread_id": item_id[1:],
        "bucket": "ai",
        "status": "idle",
        "running": False,
        "tags": [],
    }
    return {**base, **kw}


def day(n: int) -> str:
    return f"2026-12-{n:02d}T09:00:00Z" if n > 0 else f"2026-11-{30 + n:02d}T09:00:00Z"


def board() -> dict:
    goals = gl.parse_goals(NOTE)
    for g in goals:
        g["projects"] = ["media"] if g["title"].startswith("Grow") else []
    projects = {"media": {"kind": "project", "name": "media"}}
    drums = gl.goal_id("Learn the drums")
    items = [
        # Grow the channel: worked on this week.
        item(
            "a1",
            workspace_path="media",
            created_at=day(3),
            last_activity_at=day(3),
            running=True,
            status="running",
        ),
        item(
            "a2",
            workspace_path="media",
            created_at=day(2),
            last_activity_at=day(3),
            bucket="me",
            status="waiting",
        ),
        item(
            "a3",
            workspace_path="media",
            created_at=day(1),
            last_activity_at=day(2),
            bucket="done",
            status="done",
        ),
        item(
            "a4",
            workspace_path="media",
            created_at=day(-20),
            last_activity_at=day(-20),
            bucket="done",
            status="done",
        ),
        # Learn the drums: touched only three weeks ago.
        item("d1", tags=[f"goal:{drums}"], created_at=day(-15), last_activity_at=day(-15)),
        # No goal: two this week, one this month.
        item("n1", created_at=day(3), last_activity_at=day(3)),
        item("n2", created_at=day(2), last_activity_at=day(2)),
        item("n3", created_at=day(-10), last_activity_at=day(-10)),
        # Archived work counts nowhere; old work is outside both windows.
        item("x1", archived=True, created_at=day(3), last_activity_at=day(3)),
        item("x2", created_at="2026-09-01T00:00:00Z", last_activity_at="2026-09-01T00:00:00Z"),
    ]
    return gl.build(goals, items, projects, now=NOW)


def test_related_pages_are_https_links_from_the_goal() -> None:
    grow, healthy, drums = gl.parse_goals(NOTE)
    # The old dashboard lines and the new 参考リンク lines are both plain links now.
    assert grow["pages"] == [
        {"url": "https://dash.example.com/youtube", "title": "YouTube"},
        {"url": "https://stats.example.org/sns?x=1", "title": "stats.example.org"},
    ]
    assert healthy["pages"] == [{"url": "https://health.example.com/weight", "title": "体重の記録"}]
    assert drums["pages"] == []


def test_metric_and_focus_lines_are_read_from_the_goal() -> None:
    grow, healthy, _ = gl.parse_goals(NOTE)
    assert grow["metrics"] == [
        {
            "name": "指名相談",
            "current": "1",
            "target": "月1件",
            "previous": "0",
            "delta": 1,
            "text": "指名相談 1 / 月1件",
        }
    ]
    assert grow["focus"] == "2️⃣ one video a month"
    assert healthy["metrics"] == [] and healthy["focus"] is None


def test_old_frame_lines_in_the_config_file_are_ignored(tmp_path) -> None:
    config = tmp_path / "goals.txt"
    config.write_text("02_Contexts/goals.md\nframe: https://dash.example.com\n", encoding="utf-8")
    assert gl.load_config(config) == {"note": "02_Contexts/goals.md", "limit": None}
    assert not hasattr(gl, "frame_origins")


def test_each_goal_says_how_much_it_is_worked_on() -> None:
    out = board()
    by = {g["title"]: g for g in out["goals"]}
    grow = by["Grow the channel"]["progress"]
    assert grow == {
        "started_7": 3,
        "started_30": 4,
        "done_30": 2,
        "running": 1,
        "yours": 1,
        "touched_7": 3,
        "touched_30": 4,
        "ai_only_7": None,
        "ai_only_30": None,
        "level": "good",
    }
    assert out["basis"] == "all"
    assert by["Learn the drums"]["progress"]["level"] == "low"
    assert by["Learn the drums"]["progress"]["touched_30"] == 1
    assert by["Stay healthy"]["progress"]["level"] == "none"


def test_focus_rate_is_the_share_of_recent_work_under_a_goal() -> None:
    rate = board()["focus_rate"]
    # 7 days: a1 a2 a3 under a goal, n1 n2 not.  30 days: + a4 d1 under, n3 not.
    assert rate == {
        "7": {"days": 7, "linked": 3, "total": 5, "unlinked": 2, "percent": 60},
        "30": {"days": 30, "linked": 5, "total": 8, "unlinked": 3, "percent": 62},
    }
    assert gl.build([], [], {}, now=NOW)["focus_rate"]["7"]["percent"] is None


def human_board() -> dict:
    """The same threads, with a record of when the person last wrote in each."""
    goals = gl.parse_goals(NOTE)
    for g in goals:
        g["projects"] = ["media"] if g["title"].startswith("Grow") else []
    projects = {"media": {"kind": "project", "name": "media"}}
    items = [
        item("a1", workspace_path="media", created_at=day(3), last_activity_at=day(3)),
        item("a2", workspace_path="media", created_at=day(2), last_activity_at=day(3)),
        item(
            "a3",
            workspace_path="media",
            created_at=day(1),
            last_activity_at=day(2),
            bucket="done",
            status="done",
        ),
        item("a4", workspace_path="media", created_at=day(-20), last_activity_at=day(-20)),
        item("n1", created_at=day(3), last_activity_at=day(3)),
        item("n2", created_at=day(2), last_activity_at=day(2)),
    ]
    # The person wrote in a1 this week and in a4 three weeks ago; a2 and a3 are the AI's own
    # (a scheduled run, a child thread), and so is n2. n1 is the person's, under no goal.
    # item() drops the id's first letter for thread_id, so a1 and n1 would share one.
    for it in items:
        it["thread_id"] = it["id"]
    human_at = {"a1": day(3), "a4": day(-20), "n1": day(3)}
    return gl.build(goals, items, projects, now=NOW, human_at=human_at)


def test_only_the_persons_threads_count_and_the_ai_only_ones_are_counted_apart() -> None:
    out = human_board()
    assert out["basis"] == "human"
    grow = {g["title"]: g for g in out["goals"]}["Grow the channel"]["progress"]
    # Without the record this goal would read "good" (three threads moved this week).
    assert grow["touched_7"] == 1 and grow["touched_30"] == 2
    assert grow["level"] == "low"
    assert grow["started_7"] == 1 and grow["started_30"] == 2
    assert grow["done_30"] == 0
    assert grow["ai_only_7"] == 2 and grow["ai_only_30"] == 2
    # The share of work serving a goal counts the person's threads only: a1 and n1 this week.
    assert out["focus_rate"]["7"] == {
        "days": 7,
        "linked": 1,
        "total": 2,
        "unlinked": 1,
        "percent": 50,
    }
    assert out["focus_rate"]["30"]["total"] == 3


def test_goal_carries_its_metrics_focus_and_pages_to_the_screen() -> None:
    goals = gl.parse_goals(NOTE)
    for g in goals:
        g["projects"] = []
    grow = gl.build(goals, [], {}, now=NOW)["goals"][0]
    assert grow["metrics"][0]["current"] == "1"
    assert grow["focus"] == "2️⃣ one video a month"
    assert [p["url"] for p in grow["pages"]] == [
        "https://dash.example.com/youtube",
        "https://stats.example.org/sns?x=1",
    ]
    assert "dashboards" not in grow
