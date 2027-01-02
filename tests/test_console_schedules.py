"""The Console's schedules API: AI tasks, routines and external jobs in one list (#2751)."""

from __future__ import annotations

import asyncio
import json
import time
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from claude_discord import anonymize_policy, automation_routes
from claude_discord.cogs.scheduler import SchedulerCog
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.host import ConsoleSessionHost
from claude_discord.console.schedules import _with_conversation
from claude_discord.console.server import ConsoleServer
from claude_discord.database.task_repo import TaskRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.teams_integration import FrontendRouter
from tests.console_http import console_api, console_http
from tests.console_sessions import (
    AUTH,
    TOKEN,
    WRITE,
    FakeSessions,
    backend_settings,
    console_storage,
)

URL = "/console/api/schedules"
DAILY = {"type": "daily", "time": "09:00"}


@pytest.fixture
async def env(tmp_path, monkeypatch):
    """A Console-only relay: the real scheduler, host and routes; only the agent is a fake."""
    monkeypatch.delenv(automation_routes.JOBS_URL_ENV, raising=False)
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", "")
    monkeypatch.setenv("HOME", str(tmp_path))  # no plugin of the person running the tests
    db, work, conversations, frontend = await console_storage(tmp_path)
    tasks = TaskRepository(db)
    await tasks.init_db()
    router = FrontendRouter(frontend)
    host = ConsoleSessionHost(
        frontend=frontend,
        session_repo=FakeSessions(),
        backend_factory=MagicMock(codex_command="codex"),
        backend_settings=backend_settings(),
        run_session=AsyncMock(),
        work_repo=work,
    )
    router.attach_host("console", host)
    runner = MagicMock()
    runner.clone.return_value = runner
    api = console_api()
    api.bot.headless = True
    api.components.backend_settings = SimpleNamespace(
        repo=AsyncMock(get=AsyncMock(return_value=None))
    )
    api.bot.frontend_router = router
    cog = SchedulerCog(api.bot, runner, repo=tasks, frontend=router)
    api.bot.cogs = {"SchedulerCog": cog}
    api.task_repo = tasks
    api._task_name_lock = asyncio.Lock()
    api.register_task = partial(ApiServer.register_task, api)
    console = ConsoleServer(
        api,
        work,
        ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)),
        port=0,
        conversations=conversations,
        host_session=host,
    )
    agent = SimpleNamespace(error=None, prompts=[])

    async def answer(config):
        agent.prompts.append(config.prompt)
        await config.surface.send_text("Here is the digest")
        config.report.completed = True
        config.report.error = agent.error
        config.report.text = "Here is the digest"

    with patch("claude_discord.cogs.scheduler.run_claude_with_config", answer):
        async with console_http(console) as client:
            yield SimpleNamespace(
                client=client,
                tasks=tasks,
                cog=cog,
                api=api,
                console=console,
                agent=agent,
                conversations=conversations,
                frontend=frontend,
            )


async def listed(env) -> dict:
    response = await env.client.get(URL, headers=AUTH)
    assert response.status == 200
    return await response.json()


async def one(env, key: str) -> dict:
    return next(row for row in (await listed(env))["schedules"] if row["key"] == key)


async def runs(env, query: str = "") -> list[dict]:
    response = await env.client.get(f"{URL}/runs{query}", headers=AUTH)
    assert response.status == 200, await response.text()
    return (await response.json())["runs"]


async def create(env, status: int = 201, **body) -> dict:
    sent = {"name": "Morning news", "prompt": "Sum up the news", "rule": DAILY, **body}
    response = await env.client.post(URL, headers=WRITE, json=sent)
    assert response.status == status, await response.text()
    return await response.json()


async def patch_task(env, ident: int, status: int = 200, **body) -> None:
    response = await env.client.patch(f"{URL}/{ident}", headers=WRITE, json=body)
    assert response.status == status, await response.text()


async def finish_runs(env) -> None:
    while env.cog._run_tasks:
        await asyncio.gather(*env.cog._run_tasks)


async def run_now(env, ident: int) -> None:
    response = await env.client.post(f"{URL}/{ident}/run", headers=WRITE, json={})
    assert response.status == 202
    await finish_runs(env)


async def test_create_run_and_open_the_conversation(env):
    created = await create(env)
    row = await one(env, created["key"])
    assert (row["state"], row["rule"], row["last_run"]) == ("active", DAILY, None)
    assert row["next_run_at"]

    await run_now(env, created["id"])
    [run] = await runs(env)
    assert (run["status"], run["trigger"], run["name"]) == ("success", "manual", "Morning news")
    assert run["summary"] == "Here is the digest"
    assert run["duration_seconds"] is not None
    messages = await env.conversations.history(int(run["item_id"][1:]), 9)
    assert [m.content for m in messages] == ["Sum up the news", "Here is the digest"]


async def test_a_failure_needs_attention_until_checked_or_followed_by_a_success(env):
    ident = (await create(env))["id"]
    env.agent.error = "The model is not available"

    async def attention() -> int:
        response = await env.client.get(f"{URL}/summary", headers=AUTH)
        return (await response.json())["attention"]

    assert await attention() == 0
    await run_now(env, ident)
    assert await attention() == 1
    [failed] = await runs(env, "?status=failed")
    assert failed["error"] == "The model is not available"
    checked = {"schedule": failed["schedule"], "ref": failed["ref"]}
    assert (await env.client.post(f"{URL}/ack", headers=WRITE, json=checked)).status == 200
    assert await attention() == 0
    await run_now(env, ident)
    assert await attention() == 1, "a newer failure counts again"
    env.agent.error = None
    await run_now(env, ident)
    assert await attention() == 0
    assert len(await runs(env, "?status=failed")) == 2
    assert len(await runs(env)) == 3


async def test_edit_pause_resume_and_delete(env):
    ident = (await create(env, ai={"backend": "codex", "model": "gpt-5.5"}))["id"]
    weekly = {"type": "weekly", "time": "18:00", "weekdays": ["fri"]}
    await patch_task(env, ident, name="Friday news", prompt="Only this week", rule=weekly, ai=None)
    row = await one(env, f"task:{ident}")
    assert (row["name"], row["prompt"], row["rule"]) == ("Friday news", "Only this week", weekly)
    assert (row["backend"], row["model"]) == (None, None)

    await patch_task(env, ident, enabled=False)
    row = await one(env, f"task:{ident}")
    assert (row["state"], row["next_run_at"]) == ("paused", None)
    await env.tasks._db_execute("UPDATE scheduled_tasks SET next_run_at = 1")
    await patch_task(env, ident, enabled=True)
    assert (await env.tasks.get(ident))["next_run_at"] > time.time()

    await run_now(env, ident)
    assert (await env.client.delete(f"{URL}/{ident}", headers=WRITE)).status == 200
    assert not [r for r in (await listed(env))["schedules"] if r["source"] == "task"]
    assert len(await runs(env)) == 1, "the results stay"
    await patch_task(env, ident, 404, enabled=True)


async def test_one_time_work_is_kept_apart_and_needs_a_new_date(env):
    once = {"type": "once", "at": "2999-01-01T09:00"}
    ident = (await create(env, rule=once))["id"]
    assert (await one(env, f"task:{ident}"))["once"]
    await run_now(env, ident)
    data = await listed(env)
    assert data["finished_total"] == 1
    assert (await one(env, f"task:{ident}"))["state"] == "finished"
    await env.tasks._db_execute("UPDATE scheduled_tasks SET next_run_at = 1")
    await patch_task(env, ident, 400, enabled=True)
    await patch_task(env, ident, rule=once)
    assert (await one(env, f"task:{ident}"))["state"] == "active"


async def test_only_the_latest_finished_one_time_work_is_listed(env):
    for number in range(23):
        task = await env.tasks.create(
            name=f"wakeup-{number}", prompt="go", interval_seconds=60, channel_id=1, one_shot=True
        )
        await env.tasks.claim_one_shot(task)
    data = await listed(env)
    assert data["finished_total"] == 23
    assert len([r for r in data["schedules"] if r["state"] == "finished"]) == 20


async def test_a_conversation_can_be_continued_or_copied(env):
    surface = await env.frontend.create_surface(parent_id="console", title="Plan")
    item = f"t{surface.thread_key}"
    ident = (await create(env, item_id=item, **{"continue": True}))["id"]
    await run_now(env, ident)
    assert (await runs(env))[0]["item_id"] == item
    other = (await create(env, name="Own", item_id=item))["id"]
    await run_now(env, other)
    assert (await runs(env))[0]["item_id"] != item
    await create(env, 400, name="Lost", item_id="c1")
    await create(env, 400, name="Elsewhere", item_id="t123456789", **{"continue": True})
    await create(env, 400, name="Nothing", **{"continue": True})


async def test_anonymization_follows_the_conversation_and_the_name(env, monkeypatch):
    protected: dict[str, bool] = {}

    async def set_task(name, on):
        protected[name] = on

    async def task_on(name):
        return protected.get(name, False)

    stored: list[int] = []

    async def protect(thread_key, _source):
        stored.append(len(await env.conversations.history(thread_key, 9)))

    policy = SimpleNamespace(
        set_task=set_task, task_on=task_on, protect=AsyncMock(side_effect=protect)
    )
    monkeypatch.setattr(anonymize_policy, "current", lambda: policy)
    monkeypatch.setattr(anonymize_policy, "item_on", AsyncMock(return_value=True))
    surface = await env.frontend.create_surface(parent_id="console", title="Private")
    ident = (await create(env, item_id=f"t{surface.thread_key}"))["id"]
    assert protected["Morning news"]
    await patch_task(env, ident, name="Renamed")
    assert protected == {"Morning news": True, "Renamed": True}
    await run_now(env, ident)
    assert stored == [0], "protected once, before the prompt was stored"
    # A new, unprotected task may take the old name.
    monkeypatch.setattr(anonymize_policy, "item_on", AsyncMock(return_value=False))
    await create(env)
    assert protected == {"Morning news": False, "Renamed": True}


async def test_one_unreadable_stored_time_does_not_hide_the_list(env):
    await create(env)
    await env.tasks._db_execute("UPDATE scheduled_tasks SET next_run_at = 1e300")
    [task] = [r for r in (await listed(env))["schedules"] if r["source"] == "task"]
    assert task["next_run_at"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"name": " "},
        {"name": "x" * 200},
        {"prompt": ""},
        {"prompt": None},
        {"rule": {"type": "daily"}},
        {"rule": None},
        {"working_dir": "relative/folder"},
        {"working_dir": 3},
        {"ai": {"backend": "nobody"}},
        {"anonymize": "yes"},
        {"run_now": "yes"},
    ],
)
async def test_a_schedule_that_makes_no_sense_is_refused(env, body):
    await create(env, 400, **body)
    assert await env.tasks.get_all() == []


async def test_a_schedule_can_be_made_paused(env):
    created = await create(env, paused=True)
    assert (await one(env, created["key"]))["state"] == "paused"


async def test_a_taken_name_is_refused_when_creating_and_renaming(env):
    await create(env)
    await create(env, 409)
    other = (await create(env, name="Other"))["id"]
    await patch_task(env, other, 409, name="Morning news")
    assert (await one(env, f"task:{other}"))["name"] == "Other"


async def test_every_route_needs_sign_in_and_every_write_the_header(env):
    ident = (await create(env))["id"]
    for path in (URL, f"{URL}/runs", f"{URL}/summary", f"{URL}/preview"):
        assert (await env.client.get(path)).status == 401
    writes = [
        ("POST", URL),
        ("POST", f"{URL}/ack"),
        ("POST", f"{URL}/{ident}/run"),
        ("PATCH", f"{URL}/{ident}"),
        ("DELETE", f"{URL}/{ident}"),
    ]
    for method, path in writes:
        assert (await env.client.request(method, path, json={})).status == 401
        assert (await env.client.request(method, path, json={}, headers=AUTH)).status == 403
    assert await env.tasks.get(ident)


async def test_preview_shows_the_next_runs(env):
    async def preview(rule, status=200):
        query = {"rule": rule if isinstance(rule, str) else json.dumps(rule)}
        response = await env.client.get(f"{URL}/preview", params=query, headers=AUTH)
        assert response.status == status
        return (await response.json()).get("next_runs")

    times = await preview({"type": "weekly", "time": "09:00", "weekdays": ["mon"]})
    assert len(times) == 3
    assert times == sorted(set(times))
    assert len(await preview({"type": "once", "at": "2999-01-01T09:00"})) == 1
    await preview({"type": "daily"}, 400)
    await preview("[", 400)


async def test_routines_are_listed_with_their_results(env):
    row = await one(env, "routine:goal-check")
    assert row["source"] == "routine"
    assert row["last_run"] is None
    response = await env.client.post(
        "/console/api/automation/routines/goal-check/run", headers=WRITE, json={}
    )
    assert response.status == 200
    async with asyncio.timeout(5):
        while not (found := await runs(env, "?schedule=routine:goal-check")):
            await asyncio.sleep(0.01)
    assert found[0]["name"] == "Goal consistency check"
    assert await runs(env, "?schedule=task:1") == []


async def test_external_jobs_are_read_only_and_never_guessed_fine(env, monkeypatch):
    raw = [
        {"id": "backup", "name": "Backup", "last_run_at": "2026-05-04T03:00:00+00:00"},
        {
            "id": "report",
            "name": "Report",
            "schedules": ["0 9 * * 1"],
            "next_run_at": "2026-05-11T09:00:00+00:00",
            "runs": [
                {
                    "started_at": "2026-05-04T09:00:00+00:00",
                    "finished_at": "2026-05-04T09:01:30+00:00",
                    "status": "failed",
                    "thread_id": "123",
                    "error": "exit 1",
                },
                {"started_at": "2026-04-27T09:00:00+00:00", "status": "excellent"},
                {"status": "success"},
            ],
        },
    ]
    jobs = [automation_routes._clean_job(job) for job in raw]
    fetch = AsyncMock(return_value=jobs)
    monkeypatch.setattr(automation_routes, "fetch_scheduler_jobs", fetch)
    backup, report = await one(env, "job:backup"), await one(env, "job:report")
    assert (backup["last_run"]["status"], backup["next_run_at"]) == ("unknown", None)
    assert not backup["attention"]
    assert report["attention"]
    assert report["last_run"]["duration_seconds"] == 90
    assert report["last_run"]["item_id"] == "t123"
    assert [r["status"] for r in await runs(env, "?schedule=job:report")] == ["failed", "unknown"]
    assert fetch.await_count == 1, "one request a minute, whatever the tabs ask"

    ident = (await create(env))["id"]
    await run_now(env, ident)
    assert {r["source"] for r in await runs(env)} == {"task", "job"}
    assert [r["schedule"] for r in await runs(env, "?source=task")] == [f"task:{ident}"]
    assert {r["source"] for r in await runs(env, "?source=job")} == {"job"}
    assert await runs(env, "?source=task&status=failed") == []
    assert await runs(env, "?source=task&schedule=job:report") == []


async def test_an_external_scheduler_that_is_down_does_not_hide_the_rest(env, monkeypatch):
    monkeypatch.setattr(
        automation_routes, "fetch_scheduler_jobs", AsyncMock(side_effect=aiohttp.ClientError)
    )
    await create(env)
    data = await listed(env)
    assert data["problems"] == ["The external scheduler's job list could not be read."]
    assert any(row["source"] == "task" for row in data["schedules"])


async def test_a_relay_without_the_scheduler_says_so(env):
    env.api.bot.cogs = {}
    assert not (await listed(env))["available"]
    await create(env, 503)


async def test_results_load_in_parts(env):
    ident = (await create(env))["id"]
    for _ in range(3):
        await run_now(env, ident)
    first = await (await env.client.get(f"{URL}/runs?limit=2", headers=AUTH)).json()
    assert len(first["runs"]) == 2
    query = f"?limit=2&before={first['next']}"
    rest = await (await env.client.get(f"{URL}/runs{query}", headers=AUTH)).json()
    assert (len(rest["runs"]), rest["next"]) == (1, None)
    assert rest["runs"][0]["ref"] not in {run["ref"] for run in first["runs"]}
    for query in ("?limit=x", "?before=x", "?status=odd", "?source=odd"):
        assert (await env.client.get(f"{URL}/runs{query}", headers=AUTH)).status == 400


def test_the_relays_own_record_links_an_external_run_to_its_conversation():
    run = {"started_at": "2026-05-04T09:00:00+00:00", "status": "success", "thread_id": None}
    spawned = {"at": "2026-05-04T09:00:20+00:00", "thread_id": 55}
    assert _with_conversation([run], spawned)[0]["thread_id"] == 55
    earlier = {**spawned, "at": "2026-05-03T09:00:20+00:00"}
    assert _with_conversation([run], earlier) == [run], "that conversation is an older run's"
    assert _with_conversation([], spawned)[0]["status"] == "unknown"
    assert _with_conversation([], None) == []
