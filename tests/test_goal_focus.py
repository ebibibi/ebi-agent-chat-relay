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
