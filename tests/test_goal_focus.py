from datetime import date

from claude_discord.console.goal_focus import priorities


def test_start_before_due_and_leave_room_for_focus():
    goal = dict(state="active", focus="", due=None)
    milestone = dict(name="Trial 7日連続", date="2026-12-31", project="Test")
    trial = dict(goal, rollup={"next": milestone})
    other = dict(goal, focus="Record", due="2027-04-30")
    rows = [dict(goal, state="paused", due="2025-01-01"), other, trial, goal]
    picks = priorities(rows, date(2026, 12, 24))
    assert [item[0] for item in picks] == [trial, other]
    assert picks[0][1] == date(2026, 12, 25)
    assert priorities([goal], date.today()) == []


def test_flat_goals_use_earliest_project_and_ignore_unparseable_dates():
    goal = dict(
        state="active",
        due="later",
        focus="",
        projects=[
            {"name": "Future", "milestones": {"next": {"date": "2027-04-30", "name": "Launch"}}},
            {
                "name": "Check",
                "milestones": {"next": {"date": "2026-12-31", "name": "7 consecutive days"}},
            },
        ],
    )
    assert priorities([goal], date(2026, 12, 18)) == [(goal, date(2026, 12, 25))]
    assert not priorities([goal], date(2026, 12, 17))
    assert not priorities([dict(goal, state="done")], date(2026, 12, 31))


def test_milestones_do_not_turn_history_into_deadlines():
    from claude_discord.console.goals import milestones

    data = milestones("""## マイルストーン
| Decision | 先方次第 | ⏳ 2026-10-21〜 検討中 |
| Old launch | 2026-10末 | 先方が取りやめを報告 |
| Trial | 2026-12-31 | ⬜ |
""")
    assert data["next"] == {"name": "Trial", "date": "2026-12-31"}


def test_prefer_milestone_work_over_distant_maintenance():
    from claude_discord.console.goal_tasks import goal_tasks

    paths = ["Ops", "Course"]
    entries = {
        p: dict(name=p, tasks=[dict(line=1, text=text)])
        for p, text in zip(paths, ["Renew 📅2028-01-01", "Review lesson"], strict=True)
    }
    goal = dict(projects=[dict(path=p) for p in paths])
    tasks = goal_tasks(goal, entries, {}, date(2026, 12, 18), project="Course")
    assert tasks["list"][0]["text"] == "Review lesson"


async def test_ai_brief_scoped_and_cached():
    from unittest.mock import AsyncMock

    from claude_discord.console.goal_advice import Advice

    ask = AsyncMock(
        return_value='[{"index":0,"why":"Due soon","next":"Check results"},'
        '{"index":8,"why":"x","next":"y"}]'
    )
    advice = Advice()
    rows = [{"id": "one", "title": "Course"}]
    assert not advice.read(ask, rows, "en", force=True)
    assert advice.job
    await advice.job
    assert advice.read(ask, rows, "en") == {"one": ("Due soon", "Check results")}
    assert not advice.read(ask, [dict(rows[0], title="Updated")], "en")
    assert ask.await_count == 1


def test_advice_keeps_evidence_on_one_project():
    from claude_discord.console.goal_advice import parse, prompt

    row = dict(
        id="course",
        title="Course",
        focus="Priority",
        rollup={"next": dict(name="Demo", project="Training")},
        tasks={
            "list": [
                dict(name="Support", text="Unrelated"),
                dict(name="Training", text="Test recording"),
            ]
        },
    )
    text = prompt([row], "en")
    assert "Test recording" in text and "Unrelated" not in text
    for bad in ("not json", "{}", '[{"index":0,"next":"https://example.com","why":"a"}]'):
        assert parse(bad, [row]) == {}


async def test_all_active_goals_keep_priority_and_only_reuse_matching_evidence():
    import json
    from unittest.mock import AsyncMock

    from claude_discord.console.goal_advice import Advice

    rows = [dict(id=str(i), title=f"Goal {i}", measure="incomplete") for i in range(8)]
    answer = [dict(index=i, why=f"Record {i}", next="Verify") for i in reversed(range(8))]
    ask = AsyncMock(return_value=json.dumps(answer))
    advice = Advice()
    assert not advice.read(ask, rows, "en", force=True)
    assert advice.job
    await advice.job
    assert list(advice.read(ask, rows, "en")) == [str(i) for i in reversed(range(8))]
    rows[2]["measure"] = "complete"
    assert set(advice.read(ask, rows[1:4], "en")) == {"1", "3"}
    assert not advice.read(ask, rows, "ja")
    assert ask.await_count == 1


def test_goal_review_manual_by_default_and_daily_when_opted_in():
    from claude_discord.console.goal_schedule import DEFAULT, next_time

    last = 1000
    assert next_time(DEFAULT, last, last, 0) is None
    assert next_time(dict(DEFAULT, mode="open"), last, last, 0) == last + 24 * 3600


def test_morning_review_is_independent_of_interval():
    from datetime import datetime

    from claude_discord.console.goal_schedule import DEFAULT, next_time

    auto = dict(DEFAULT, mode="auto", minutes=60)
    last = datetime(2026, 12, 19, 5, 51).timestamp()
    six = datetime(2026, 12, 19, 6).timestamp()
    assert next_time(auto, last, last, 0) == six
    assert next_time(auto, six, six, 0) == six + 3600
    assert next_time(auto, six, last, 0) == six + 900
    assert next_time(auto, six, six, six + 60) == six + 60
    assert next_time(dict(auto, wake=False), last, last, 0) == last + 3600
    assert next_time(dict(auto, mode="off"), last, last, last + 1) is None
