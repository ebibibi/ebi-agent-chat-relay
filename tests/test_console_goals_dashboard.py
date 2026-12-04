"""The goals dashboard (ADR-0034): embedded dashboards, how much each goal is worked on,
and how much of the work serves a goal at all."""

from __future__ import annotations

from datetime import UTC, datetime

from claude_discord.console import goals as gl

NOW = datetime(2026, 12, 4, tzinfo=UTC)

NOTE = """## 目標

### 1️⃣ Grow the channel

- **達成の定義**: one inquiry a month
- **なぜ**: the best way in
- **ダッシュボード**: [YouTube](https://dash.example.com/youtube), https://stats.example.org/sns?x=1
- **Dashboard**: http://insecure.example.com/, javascript:alert(1), https://user:pw@evil.example.com/
- **プロジェクト**: [[02_Contexts/media/status|media]]

### 2️⃣ Stay healthy

- **達成の定義**: no new re-checks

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


def test_dashboards_are_https_links_from_the_goal() -> None:
    grow = gl.parse_goals(NOTE)[0]
    assert grow["dashboards"] == [
        {"url": "https://dash.example.com/youtube", "title": "YouTube"},
        {"url": "https://stats.example.org/sns?x=1", "title": "stats.example.org"},
    ]
    assert gl.parse_goals(NOTE)[1]["dashboards"] == []


def test_frame_origins_come_from_the_config_file_and_the_environment(tmp_path, monkeypatch):
    monkeypatch.delenv(gl.FRAME_ENV, raising=False)
    config = tmp_path / "goals.txt"
    config.write_text(
        "02_Contexts/goals.md\nlimit: 5\nframe: https://dash.example.com\n"
        "frame: http://insecure.example.com\nframe: https://stats.example.org/path\n"
        "frame: https://ok.example.net:8443/\nframe: *\n",
        encoding="utf-8",
    )
    assert gl.frame_origins(config) == ["https://dash.example.com", "https://ok.example.net:8443"]
    monkeypatch.setenv(gl.FRAME_ENV, "https://env.example.com https://dash.example.com bad")
    assert gl.frame_origins(config) == [
        "https://env.example.com",
        "https://dash.example.com",
        "https://ok.example.net:8443",
    ]
    assert gl.load_config(config)["note"] == "02_Contexts/goals.md"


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
        "level": "good",
    }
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


def test_dashboards_say_whether_the_console_may_frame_them() -> None:
    goals = gl.parse_goals(NOTE)
    for g in goals:
        g["projects"] = []
    out = gl.build(goals, [], {}, now=NOW, frame_origins=["https://dash.example.com"])
    dashboards = out["goals"][0]["dashboards"]
    assert [(d["url"], d["allowed"]) for d in dashboards] == [
        ("https://dash.example.com/youtube", True),
        ("https://stats.example.org/sns?x=1", False),
    ]
