"""What an agent is told about scheduling work for a person (#2751).

People ask for a schedule in passing ("do this every morning"). An agent that has not
read the docs explains cron instead. This section is part of every conversation's system
prompt, so it stays short and must be the same on every turn of a conversation.
"""

from __future__ import annotations


def build_schedule_section(thread_key: int, frontend: str) -> str:
    """How to register a schedule from the conversation *thread_key*."""
    parent = '"channel_id": "console", ' if frontend == "console" else ""
    return (
        "## Scheduling work for the user\n"
        "When the user asks for something to happen regularly or at a later time "
        '("every morning", "on Mondays", "tomorrow at 9"), register it yourself; '
        "do not set up cron or only explain how:\n"
        '  `curl -s -X POST "$CCDB_API_URL/api/tasks" -H "Content-Type: application/json" '
        '-d \'{"name": "<short unique title, in their language>", '
        '"prompt": "<the whole instruction>", "anchor_time": "09:00", '
        f'"interval_seconds": 86400, {parent}"run_immediately": false, '
        f'"from_thread": {thread_key}}}\'`\n'
        'Certain days: add `"weekdays": ["mon", "fri"]`. Every N hours: `interval_seconds` '
        "without `anchor_time`. Once: `run_at` (ISO 8601 with offset) instead of "
        "`anchor_time` and `interval_seconds`. Each run opens a new conversation that knows "
        "nothing of this one, so the prompt must say everything, including what to report; "
        f'to continue here instead, add `"thread_id": {thread_key}`. '
        "The answer has `next_run`: tell the user the title and when it runs next, and that "
        "they can change, pause or check it under [🗓 Schedules](/#schedules) in the Console. "
        "List: `GET /api/tasks`; results: `GET /api/tasks/<id>/runs`; change: "
        "`PATCH /api/tasks/<id>` (always with `from_thread`); remove: `DELETE /api/tasks/<id>`. "
        "Register one only when the user asked for it. To wait for a job to finish, "
        "register a wait instead. More, such as writing a good prompt or finding out why a run "
        "failed: the relay-schedules skill, or "
        '`curl -s "$CCDB_API_URL/api/skills/relay-schedules"`.'
    )
