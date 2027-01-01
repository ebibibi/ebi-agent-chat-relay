"""``/console/api/schedules``: everything that runs by itself, in one list (#2751).

Four things run on a timer: AI tasks (``scheduled_tasks``), the Console's built-in routines, the
operator's private commands (ADR-0061) and, where there is one, an external scheduler's jobs. A
person should not need to know the difference to answer "what runs next?" and "did last night's
run work?", so they are read into one shape here. Only AI tasks are created and edited
through these routes. Routines and private commands keep their own endpoints, and external jobs are
read-only.

Every route sits behind the Console's sign-in, and every write behind its CSRF header.
Nothing here accepts a command to execute: a schedule holds a prompt for an agent.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import PurePath
from typing import TYPE_CHECKING, Any

import aiohttp
from aiohttp import web

from .. import anonymize_policy, automation_routes, schedule_rules
from ..automation_ai import AutomationAIPolicy, valid_job_id
from ..database.task_run_repo import FAILURE_STATUSES
from ..schedule_rules import RuleError
from ..turn_ai import TurnAIError, parse_turn_ai
from .conversations import CONSOLE_FRONTEND
from .http_helpers import error_response, json_object
from .job_routes import command_runs, command_state, problem_lines

if TYPE_CHECKING:
    from ..cogs.scheduler import SchedulerCog
    from ..database.task_repo import TaskRepository
    from .server import ConsoleServer

logger = logging.getLogger(__name__)

SOURCE_TASK, SOURCE_ROUTINE, SOURCE_JOB = "task", "routine", "job"
#: A private command. ``job`` was taken by the external scheduler, whose rows are read-only.
SOURCE_COMMAND = "command"
SOURCES = (SOURCE_TASK, SOURCE_ROUTINE, SOURCE_JOB, SOURCE_COMMAND)
MAX_NAME = 120
MAX_PROMPT = 50_000
MAX_PATH = 1_000
RUNS_DEFAULT, RUNS_MAX = 50, 200
#: One-time work that is over stays in the results; the list keeps only the latest ones.
FINISHED_SHOWN = 20
PREVIEW_RUNS = 3
#: The menu's badge asks every minute per open tab; the external scheduler is not asked as often.
JOBS_CACHE_SECONDS = 60
#: A run with one of these needs a person, until it is checked or a later run succeeds.
ATTENTION = frozenset({*FAILURE_STATUSES, "timeout"})

STATE_ACTIVE, STATE_PAUSED, STATE_FINISHED = "active", "paused", "finished"
_NO_SCHEDULER = "The scheduler is turned off on this relay."


def _epoch(value: Any) -> float | None:
    """A stored or reported time as an epoch time; text without an offset is local time."""
    if isinstance(value, int | float):
        return float(value)
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _run(key: str, source: str, name: str, ref: str, raw: dict[str, Any]) -> dict[str, Any]:
    """One result in the shape every source shares."""
    started, finished = _epoch(raw.get("started_at")), _epoch(raw.get("finished_at"))
    thread = raw.get("thread_id")
    return {
        "ref": ref,
        "schedule": key,
        "source": source,
        "name": name,
        "status": raw.get("status") or "unknown",
        "trigger": raw.get("trigger"),
        "started_at": schedule_rules.iso(started),
        "finished_at": schedule_rules.iso(finished),
        "duration_seconds": round(finished - started, 1)
        if started is not None and finished is not None and finished >= started
        else None,
        "item_id": f"t{thread}" if thread else None,
        "error": raw.get("error"),
        "summary": raw.get("summary"),
        "attempt": raw.get("attempt"),
        "at": started or 0.0,
    }


def _command_run(run: dict[str, Any]) -> dict[str, Any]:
    key = f"{SOURCE_COMMAND}:{run['job_id']}"
    shown = _run(key, SOURCE_COMMAND, run["job_name"], str(run["id"]), run)
    return {
        **shown,
        "trigger": run["cause"],
        "exit_code": run["exit_code"],
        "has_log": run.get("has_log", False),
    }


class ScheduleRoutes:
    def __init__(self, server: ConsoleServer, who: Callable[[web.Request], str]) -> None:
        self._server = server
        self._who = who
        self._jobs_cache: tuple[float, list[dict[str, Any]], str | None] | None = None

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        url = f"{prefix}/schedules"
        router.add_get(url, self.read)
        router.add_get(f"{url}/summary", self.summary)
        router.add_get(f"{url}/runs", self.runs)
        router.add_get(f"{url}/preview", self.preview)
        router.add_post(url, self.create)
        router.add_post(f"{url}/ack", self.acknowledge)
        router.add_put(f"{url}/note-filing", self.note_filing)
        router.add_patch(f"{url}/{{task_id:\\d+}}", self.change)
        router.add_delete(f"{url}/{{task_id:\\d+}}", self.delete)
        router.add_post(f"{url}/{{task_id:\\d+}}/run", self.run_now)

    # -- where the three sources come from -----------------------------------------------------
    def _repo(self) -> TaskRepository | None:
        from ..database.task_repo import TaskRepository

        repo = getattr(self._server.api, "task_repo", None)
        return repo if isinstance(repo, TaskRepository) else None

    def _cog(self) -> SchedulerCog | None:
        from ..cogs.scheduler import SchedulerCog

        cog = self._server.api.bot.cogs.get("SchedulerCog")
        return cog if isinstance(cog, SchedulerCog) else None

    async def _tasks(self) -> list[dict[str, Any]]:
        repo = self._repo()
        if repo is None:
            return []
        cog = self._cog()
        running = cog.running_ids if cog is not None else frozenset()
        latest = await repo.runs.latest()
        rows, finished = [], []
        for task in await repo.get_all():
            row = self._task_row(task, latest.get(task["id"]), task["id"] in running)
            (finished if row["state"] == STATE_FINISHED else rows).append(row)
        finished.sort(key=lambda row: row["last_at"], reverse=True)
        return [*rows, *finished]

    def _task_row(
        self, task: dict[str, Any], latest: dict[str, Any] | None, running: bool
    ) -> dict[str, Any]:
        key = f"{SOURCE_TASK}:{task['id']}"
        name = task["name"]
        last = _run(key, SOURCE_TASK, name, str(latest["id"]), latest) if latest else None
        once = task["one_shot"]
        if task["enabled"]:
            state = STATE_ACTIVE
        else:
            state = STATE_FINISHED if once and task["last_run_at"] is not None else STATE_PAUSED
        return {
            "key": key,
            "source": SOURCE_TASK,
            "id": task["id"],
            "name": name,
            "once": once,
            "rule": schedule_rules.describe(task),
            "state": state,
            "running": running,
            "next_run_at": schedule_rules.iso(task["next_run_at"]) if task["enabled"] else None,
            "last_run": last,
            # Tasks that ran before the history existed: the time is known, the outcome is not.
            "last_run_at": schedule_rules.iso(task["last_run_at"]),
            "last_at": (last["at"] if last else None) or task["last_run_at"] or 0.0,
            "prompt": task["prompt"],
            "item_id": f"t{task['thread_id']}" if task["thread_id"] else None,
            "working_dir": task["working_dir"],
            "backend": task["backend"],
            "model": task["model"],
        }

    async def _routines(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
        engine = self._server.routines
        if engine.unavailable:
            return [], [], "Another Console process runs the built-in routines."
        try:
            jobs = await engine.rows()
        except Exception:
            logger.exception("console: the routines could not be read")
            return [], [], "The built-in routines could not be read."
        rows, runs = [], []
        for job in jobs:
            key = f"{SOURCE_ROUTINE}:{job['id']}"
            history = [
                _run(key, SOURCE_ROUTINE, job["name"], entry["started_at"], entry)
                for entry in job["history"]
            ]
            runs.extend(history)
            rows.append(
                {
                    "key": key,
                    "source": SOURCE_ROUTINE,
                    "id": job["id"],
                    "name": job["name"],
                    # Comes with the Console, unlike what an administrator registered.
                    "standard": job["id"] in engine.builtins,
                    "once": False,
                    "rule": schedule_rules.describe({"interval_seconds": job["interval_seconds"]}),
                    "state": STATE_ACTIVE if job["enabled"] else STATE_PAUSED,
                    "running": job["running"],
                    "next_run_at": job["next_run_at"],
                    "last_run": history[0] if history else None,
                    "last_run_at": history[0]["started_at"] if history else None,
                }
            )
        return rows, runs, None

    async def _commands(self) -> tuple[list[dict[str, Any]], dict[str, Any] | None, list[str]]:
        """The operator's private jobs, the state of their engine and what is wrong with either."""
        try:
            views, engine = await command_state(self._server.jobs)
        except Exception:
            logger.exception("console: the private jobs could not be read")
            return [], None, ["The private jobs could not be read."]
        rows = []
        for view in views:
            last = _command_run(view["last"]) if view["last"] else None
            rows.append(
                {
                    "key": f"{SOURCE_COMMAND}:{view['id']}",
                    "source": SOURCE_COMMAND,
                    "id": view["id"],
                    "name": view["name"],
                    "group": view["group"],
                    "file": view["file"],
                    "once": False,
                    "rule": view["rule"],
                    "schedules": view["schedules"],
                    "state": STATE_ACTIVE if view["enabled"] else STATE_PAUSED,
                    "running": view["running"],
                    # Due, but its concurrency group is busy or the engine has not got to it yet.
                    "waiting": view["waiting"],
                    "next_run_at": schedule_rules.iso(view["due"]) if view["enabled"] else None,
                    "last_run": last,
                    "last_run_at": last["started_at"] if last else None,
                    "skipped_at": schedule_rules.iso(view["skipped_at"]),
                    "timeout_seconds": view["timeout_seconds"],
                    "retries": view["retries"],
                }
            )
        return rows, engine, problem_lines(engine)

    async def _command_runs(self, job_id: str | None, **query: Any) -> list[dict[str, Any]]:
        try:
            runs = await command_runs(self._server.jobs, job_id=job_id, **query)
        except Exception:
            logger.exception("console: the results of the private jobs could not be read")
            return []
        return [_command_run(run) for run in runs]

    async def _listed_jobs(self) -> tuple[list[dict[str, Any]], str | None]:
        """The external scheduler's jobs, asked for at most once a minute."""
        now = time.monotonic()
        if self._jobs_cache is not None and now - self._jobs_cache[0] < JOBS_CACHE_SECONDS:
            return self._jobs_cache[1], self._jobs_cache[2]
        error = None
        try:
            jobs = await automation_routes.fetch_scheduler_jobs()
        except (TimeoutError, aiohttp.ClientError, ValueError) as exc:
            logger.warning("console: could not read the external job list: %s", exc)
            jobs, error = [], "The external scheduler's job list could not be read."
        self._jobs_cache = (now, jobs, error)
        return jobs, error

    async def _jobs(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
        listed, error = await self._listed_jobs()
        settings = self._server._backend_settings()
        store = AutomationAIPolicy(settings) if settings is not None and listed else None
        rows, runs = [], []
        for job in listed:
            key = f"{SOURCE_JOB}:{job['id']}"
            spawned = await store.last_run(job["id"]) if store is not None else None
            history = [
                _run(key, SOURCE_JOB, job["name"], entry["started_at"], entry)
                for entry in _with_conversation(job["scheduler_runs"], spawned)
            ]
            runs.extend(history)
            rows.append(
                {
                    "key": key,
                    "source": SOURCE_JOB,
                    "id": job["id"],
                    "name": job["name"],
                    "group": job["group"],
                    "once": False,
                    "rule": {"type": "external", "text": job["schedules"]},
                    "state": STATE_ACTIVE if job["enabled"] else STATE_PAUSED,
                    "running": bool(history) and history[0]["status"] == "running",
                    "next_run_at": schedule_rules.iso(_epoch(job["scheduler_next_run_at"])),
                    "last_run": history[0] if history else None,
                    "last_run_at": history[0]["started_at"] if history else None,
                }
            )
        return rows, runs, error

    async def _flag(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Mark the schedules whose latest run failed and nobody has checked yet."""
        repo = self._repo()
        checked = await repo.runs.acknowledged() if repo is not None else {}
        flagged = []
        for row in rows:
            last = row["last_run"]
            attention = (
                last is not None
                and last["status"] in ATTENTION
                and checked.get(row["key"]) != last["ref"]
            )
            flagged.append({**row, "attention": attention})
        return flagged

    # -- reading -------------------------------------------------------------------------------
    async def _all(self) -> tuple[list[dict[str, Any]], list[str], dict[str, Any] | None]:
        tasks = await self._tasks()
        routines, _, routine_error = await self._routines()
        jobs, _, job_error = await self._jobs()
        commands, engine, command_errors = await self._commands()
        rows = await self._flag([*tasks, *routines, *commands, *jobs])
        errors = [error for error in (routine_error, *command_errors, job_error) if error]
        return rows, errors, engine

    async def _with_provider(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Say what the note filing job needs, and list it even where it cannot run (#2848)."""
        if self._server.routines.unavailable:
            return rows
        filing = self._server.note_filing
        key = f"{SOURCE_ROUTINE}:{filing.job_id}"
        provider = (await filing.status()).as_dict()
        if any(row["key"] == key for row in rows):
            return [{**row, "provider": provider} if row["key"] == key else row for row in rows]
        absent = {
            "key": key,
            "source": SOURCE_ROUTINE,
            "id": filing.job_id,
            "name": "File notes",
            "standard": True,
            "once": False,
            "rule": None,
            "state": STATE_PAUSED,
            "running": False,
            "next_run_at": None,
            "last_run": None,
            "last_run_at": None,
            "attention": False,
            "provider": provider,
        }
        return [*rows, absent]

    async def read(self, request: web.Request) -> web.Response:
        """Every schedule. Results have their own endpoint, so a long history loads in parts."""
        rows, problems, engine = await self._all()
        rows = await self._with_provider(rows)
        finished = [row for row in rows if row["state"] == STATE_FINISHED]
        dropped = {row["key"] for row in finished[FINISHED_SHOWN:] if not row["attention"]}
        return web.json_response(
            {
                "available": self._repo() is not None and self._cog() is not None,
                "schedules": [
                    {k: v for k, v in row.items() if k != "last_at"}
                    for row in rows
                    if row["key"] not in dropped
                ],
                "finished_total": len(finished),
                "attention": sum(row["attention"] for row in rows),
                "problems": problems,
                "command_engine": engine,
                "zone": schedule_rules.local_zone(),
                "now": schedule_rules.iso(time.time()),
                "backends": self._backends(),
                "can_anonymize": anonymize_policy.current() is not None,
            }
        )

    @staticmethod
    def _backends() -> list[str]:
        from ..backend_settings import ALL_BACKENDS

        return list(ALL_BACKENDS)

    async def summary(self, request: web.Request) -> web.Response:
        """How many schedules need a look, for the menu."""
        rows, _, _ = await self._all()
        return web.json_response({"attention": sum(row["attention"] for row in rows)})

    async def runs(self, request: web.Request) -> web.Response:
        """Results, newest first: ``?status=failed&source=task&schedule=<key>&before=``."""
        query = request.query
        try:
            limit = min(max(int(query.get("limit", RUNS_DEFAULT)), 1), RUNS_MAX)
        except ValueError:
            return error_response("limit must be a number", 400)
        try:
            before = schedule_rules.parse_epoch(query["before"]) if query.get("before") else None
        except RuleError:
            return error_response("before must be the next value of an earlier answer", 400)
        status, key = query.get("status"), query.get("schedule")
        if status not in (None, "", "failed"):
            return error_response("status must be failed", 400)
        source = query.get("source") or ""
        if source and source not in SOURCES:
            return error_response(f"source must be one of {', '.join(SOURCES)}", 400)
        found = await self._runs(source, key, bool(status), before, limit + 1)
        found.sort(key=lambda run: run["at"], reverse=True)
        return web.json_response(
            {
                "runs": [{k: v for k, v in run.items() if k != "at"} for run in found[:limit]],
                # Pass as ``before`` for the rest. Not the shown time: that has no fractions.
                "next": found[limit - 1]["at"] if len(found) > limit else None,
            }
        )

    async def _runs(
        self, only: str, key: str | None, failed: bool, before: float | None, limit: int
    ) -> list[dict[str, Any]]:
        source, _, ident = (key or only).partition(":")
        if only and source != only:
            return []
        found: list[dict[str, Any]] = []
        repo = self._repo()
        if repo is not None and source in ("", SOURCE_TASK):
            task_id = int(ident) if ident.isdecimal() else None
            if not key or task_id is not None:
                stored = await repo.runs.recent(
                    limit=limit,
                    task_id=task_id,
                    statuses=FAILURE_STATUSES if failed else (),
                    before=before,
                )
                found.extend(
                    _run(
                        f"{SOURCE_TASK}:{run['task_id']}",
                        SOURCE_TASK,
                        run["task_name"],
                        str(run["id"]),
                        run,
                    )
                    for run in stored
                )
        others: list[dict[str, Any]] = []
        if source in ("", SOURCE_ROUTINE):
            history = (await self._routines())[1]
            others.extend(history if key else _changes(history))
        if source in ("", SOURCE_JOB):
            others.extend((await self._jobs())[1])
        if source in ("", SOURCE_COMMAND):
            found.extend(
                await self._command_runs(ident or None, failed=failed, before=before, limit=limit)
            )
        found.extend(
            run
            for run in others
            if (not key or run["schedule"] == key)
            and (not failed or run["status"] in ATTENTION)
            and (before is None or run["at"] < before)
        )
        return found

    async def preview(self, request: web.Request) -> web.Response:
        """The next runs of ``?rule=<JSON>``, computed by the relay's own clock and zone."""
        try:
            rule = json.loads(request.query.get("rule", ""))
            now = time.time()
            times = []
            for _ in range(PREVIEW_RUNS):
                timing = schedule_rules.parse_rule(rule, now=now)
                times.append(schedule_rules.iso(timing.next_run_at))
                now = timing.next_run_at
                if timing.one_shot:
                    break
        except RuleError as exc:
            return error_response(str(exc), 400)
        except (ValueError, RecursionError):
            return error_response("rule must be JSON", 400)
        return web.json_response({"next_runs": times})

    async def note_filing(self, request: web.Request) -> web.Response:
        """``{contexts}``: whether the note filing job brings in new contexts without a review."""
        body, err = await json_object(request)
        if err:
            return err
        if set(body) != {"contexts"} or not isinstance(body["contexts"], bool):
            return error_response("contexts must be true or false", 400)
        if not await self._server.note_filing.choose_contexts(body["contexts"]):
            return error_response("The installed version has no such choice.", 409)
        logger.info("console: %s set new contexts to %s", self._who(request), body["contexts"])
        return web.json_response({"ok": True})

    # -- changing AI tasks ---------------------------------------------------------------------
    async def _fields(self, body: dict[str, Any]) -> dict[str, Any]:
        """The submitted text and AI fields, checked; raises ValueError with what is wrong."""
        fields: dict[str, Any] = {}
        for field, limit in (("name", MAX_NAME), ("prompt", MAX_PROMPT)):
            if field in body:
                value = body[field]
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{field} is required")
                if len(value.strip()) > limit:
                    raise ValueError(f"{field} must be at most {limit} characters")
                fields[field] = value.strip()
        if "working_dir" in body:
            folder = body["working_dir"] or ""
            if not isinstance(folder, str) or len(folder) > MAX_PATH:
                raise ValueError("the folder must be a path")
            folder = folder.strip()
            if folder and not PurePath(folder).is_absolute():
                raise ValueError("the folder must be an absolute path")
            fields["working_dir"] = folder
        if "ai" in body:
            ai = parse_turn_ai(body["ai"])
            if ai is not None and (ai.effort or ai.connection):
                raise ValueError("a schedule keeps a backend and a model only")
            fields["backend"] = ai.backend if ai is not None else None
            fields["model"] = ai.model if ai is not None else None
        return fields

    async def _conversation(self, raw: Any) -> int:
        """The thread behind an item id, through the same gate as a reply to it."""
        if not isinstance(raw, str):
            raise ValueError("item_id must be text")
        thread, err = await self._server._slot_key(raw)
        if err is not None:
            raise ValueError("this conversation cannot be used for a schedule")
        return thread

    def _parent(self) -> int | str | None:
        """Where a new schedule opens its conversations: here, when the Console can run agents."""
        if self._server.sessions is not None:
            return CONSOLE_FRONTEND
        return self._server.api.default_channel_id

    async def create(self, request: web.Request) -> web.Response:
        """``{name, prompt, rule}`` and optionally how it runs.

        ``working_dir``, ``ai``, ``anonymize``, ``run_now``, ``paused`` (made, but switched off).

        ``item_id`` is the conversation the schedule was made from. With ``continue`` every run
        goes on in it; without, each run opens its own, and stays anonymized when it was.
        """
        repo = self._repo()
        if repo is None or self._cog() is None:
            return error_response(_NO_SCHEDULER, 503)
        body, err = await json_object(request)
        if err:
            return err
        parent = self._parent()
        if not parent:
            return error_response("This relay has nowhere to open conversations.", 503)
        try:
            fields = await self._fields({"name": None, "prompt": None, **body})
            timing = schedule_rules.parse_rule(body.get("rule"))
            source = await self._conversation(body["item_id"]) if body.get("item_id") else None
            protect = _boolean(body, "anonymize")
            continues = _boolean(body, "continue")
            run_now = _boolean(body, "run_now")
            paused = _boolean(body, "paused")
        except (ValueError, TurnAIError) as exc:
            return error_response(str(exc), 400)
        if continues and source is None:
            return error_response("choose the conversation to continue", 400)
        if source is not None and not protect:
            protect = await anonymize_policy.item_on(anonymize_policy.item_key(source))
        name = fields.pop("name")
        task_id = await self._server.api.register_task(
            name,
            protect=protect,
            channel_id=parent,
            thread_id=source if continues else None,
            interval_seconds=timing.interval_seconds,
            next_run_at=timing.next_run_at,
            anchor_hour=timing.anchor_hour,
            anchor_minute=timing.anchor_minute,
            weekdays=timing.weekdays,
            one_shot=timing.one_shot,
            **{**fields, "working_dir": fields.get("working_dir") or None},
        )
        if task_id is None:
            return error_response("A schedule with this name already exists.", 409)
        logger.info("console: %s created scheduled task %d", self._who(request), task_id)
        if paused:
            await repo.set_enabled(task_id, enabled=False)
        if run_now:
            await self._start(task_id)
        return web.json_response({"id": task_id, "key": f"{SOURCE_TASK}:{task_id}"}, status=201)

    async def _found(
        self, request: web.Request
    ) -> tuple[TaskRepository, dict[str, Any]] | web.Response:
        repo = self._repo()
        if repo is None:
            return error_response(_NO_SCHEDULER, 503)
        task = await repo.get(int(request.match_info["task_id"]))
        if task is None:
            return error_response("This schedule no longer exists.", 404)
        return repo, task

    async def change(self, request: web.Request) -> web.Response:
        """Any of ``{name, prompt, rule, enabled, working_dir, ai}``; the rest stays as it is."""
        found = await self._found(request)
        if isinstance(found, web.Response):
            return found
        repo, task = found
        body, err = await json_object(request)
        if err:
            return err
        try:
            fields = await self._fields(body)
            timing = schedule_rules.parse_rule(body["rule"]) if "rule" in body else None
            enabled = _boolean(body, "enabled") if "enabled" in body else None
        except (ValueError, TurnAIError) as exc:
            return error_response(str(exc), 400)
        if enabled and timing is None and task["one_shot"] and task["next_run_at"] <= time.time():
            return error_response("Choose a new date and time first.", 400)
        renamed = "name" in fields and fields["name"] != task["name"]
        if fields and not await self._save(repo, task, fields, renamed):
            return error_response("A schedule with this name already exists.", 409)
        if timing is not None:
            await repo.set_timing(task["id"], timing)
            if task["one_shot"] and task["last_run_at"] is not None and enabled is None:
                enabled = True  # a new date for one-time work that is over means: do it again
        if enabled is True:
            await repo.resume(task["id"])
        elif enabled is False:
            await repo.set_enabled(task["id"], enabled=False)
        logger.info("console: %s changed scheduled task %d", self._who(request), task["id"])
        return web.json_response({"ok": True})

    async def _save(
        self, repo: TaskRepository, task: dict[str, Any], fields: dict[str, Any], renamed: bool
    ) -> bool:
        """Store the fields; False when the new name is taken.

        Anonymization is stored by task name, so the new name has it before the task does. The
        old name keeps it: a run that already started still goes by that name, and creating a
        task under it sets it anew.
        """
        async with self._server.api._task_name_lock:
            if renamed and any(t["name"] == fields["name"] for t in await repo.get_all()):
                return False
            policy = anonymize_policy.current() if renamed else None
            if policy is not None:
                await policy.set_task(fields["name"], await policy.task_on(task["name"]))
            try:
                await repo.update(task["id"], **fields)
            except sqlite3.IntegrityError:
                return False
        return True

    async def delete(self, request: web.Request) -> web.Response:
        """Remove a schedule. Its results and conversations stay."""
        found = await self._found(request)
        if isinstance(found, web.Response):
            return found
        repo, task = found
        await repo.delete(task["id"])
        logger.info("console: %s deleted scheduled task %d", self._who(request), task["id"])
        return web.json_response({"ok": True})

    async def _start(self, task_id: int) -> bool:
        cog = self._cog()
        return cog is not None and await cog.run_now(task_id)

    async def run_now(self, request: web.Request) -> web.Response:
        """Run once, paused or not; the regular times do not move."""
        found = await self._found(request)
        if isinstance(found, web.Response):
            return found
        if self._cog() is None:
            return error_response(_NO_SCHEDULER, 503)
        if not await self._start(found[1]["id"]):
            return error_response("It is already running.", 409)
        return web.json_response({"ok": True}, status=202)

    async def acknowledge(self, request: web.Request) -> web.Response:
        """``{schedule, ref}``: this failure has been looked at. A newer one counts again."""
        repo = self._repo()
        if repo is None:
            return error_response(_NO_SCHEDULER, 503)
        body, err = await json_object(request)
        if err:
            return err
        key, ref = body.get("schedule"), body.get("ref")
        source, _, ident = key.partition(":") if isinstance(key, str) else ("", "", "")
        known = source in SOURCES and valid_job_id(ident)
        if not known or not isinstance(ref, str) or not 0 < len(ref) <= 60:
            return error_response("schedule and ref are required", 400)
        await repo.runs.acknowledge(str(key), ref)
        return web.json_response({"ok": True})


def _boolean(body: dict[str, Any], field: str) -> bool:
    value = body.get(field, False)
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be true or false")
    return value


def _changes(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each routine's latest run, and the earlier ones that ended differently from the next.

    A routine that runs every minute would otherwise bury every other result. Its own results
    (``?schedule=``) are complete.
    """
    kept, newer = [], {}
    for run in history:  # newest first within a schedule
        if newer.get(run["schedule"]) != run["status"]:
            kept.append(run)
        newer[run["schedule"]] = run["status"]
    return kept


def _with_conversation(
    runs: list[dict[str, Any]], spawned: dict[str, Any] | None
) -> list[dict[str, Any]]:
    """The reported runs, with the conversation the relay knows the latest one opened.

    The relay records each spawn with its ``job_id``. A spawn after the latest reported start
    belongs to that run. A job that reports no run at all still shows the spawn, with an
    unknown outcome.
    """
    at = _epoch(spawned.get("at")) if spawned else None
    if spawned is None or at is None:
        return runs
    thread = spawned.get("thread_id")
    if not runs:
        return [{"started_at": spawned["at"], "status": "unknown", "thread_id": thread}]
    first = runs[0]
    started = _epoch(first["started_at"])
    if first["thread_id"] or started is None or at < started:
        return runs
    return [{**first, "thread_id": thread}, *runs[1:]]
