"""``/console/api/schedules/commands``: control an operator's private jobs by ID (ADR-0061).

A person can pause, resume, start and stop a job here and read its log. What it runs, where and
when is decided only by the files on the machine: no route takes a command, a path, an environment
value or a schedule, and a body with anything beyond the documented field is refused. Otherwise a
stolen Console session could become a program that runs every night.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from aiohttp import web

from ..jobs import logs
from ..jobs.definitions import JOB_ID
from ..jobs.host import STATE_RUNNING, STATE_UNUSED, ConsoleJobs, status
from ..jobs.store import REQUEST_RUN, REQUEST_STOP, RUNNING, JobStore
from ..schedule_rules import iso
from .http_helpers import error_response, json_object

logger = logging.getLogger(__name__)

_UNKNOWN = "This job no longer exists."
_STOPPED = "Nothing runs the private jobs at the moment, so this cannot start."


def _engine_view(jobs: ConsoleJobs, found: dict[str, Any] | None) -> dict[str, Any]:
    if found is None:
        problems, state = [], STATE_UNUSED
        found = {"host": None, "since": None, "beat": None, "stopping": False}
    else:
        problems, state = found["problems"], found["state"]
    return {
        "state": state,
        "host": found["host"],
        "stopping": found["stopping"],
        "since": iso(found["since"]),
        "last_seen_at": iso(found["beat"]),
        "reason": None if state == STATE_RUNNING else jobs.reason,
        "problems": problems,
    }


async def command_state(jobs: ConsoleJobs) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Every private job with its latest result, and the state of the engine that runs them."""
    async with jobs.store() as store:
        if store is None:
            return [], _engine_view(jobs, None)
        views = await store.views()
        engine = _engine_view(jobs, await status(store))
    alive, now = engine["state"] == STATE_RUNNING, time.time()
    for view in views:
        view["last"] = _seen(view["last"], alive)
        view["running"] = view["last"] is not None and view["last"]["status"] == RUNNING
        late = view["enabled"] and view["due"] is not None and view["due"] <= now
        view["waiting"] = alive and not view["running"] and (view["asked"] or late)
    return views, engine


async def command_runs(jobs: ConsoleJobs, **query: Any) -> list[dict[str, Any]]:
    """Results, newest first, each with whether its log is still there."""
    async with jobs.store() as store:
        if store is None or jobs.paths is None:
            return []
        runs = await store.recent(**query)
        alive = (await status(store))["state"] == STATE_RUNNING
    folder = jobs.paths.logs
    kept = await asyncio.to_thread(
        lambda: [logs.log_path(folder, run["id"]).exists() for run in runs]
    )
    return [
        {**(_seen(run, alive) or run), "has_log": has} for run, has in zip(runs, kept, strict=True)
    ]


def _seen(run: dict[str, Any] | None, alive: bool) -> dict[str, Any] | None:
    """Without an engine nobody knows whether a run still goes on; do not claim that it does."""
    if run is None or alive or run["status"] != RUNNING:
        return run
    return {**run, "status": "unknown"}


def problem_lines(engine: dict[str, Any]) -> list[str]:
    """The same news as sentences, for the list's own ``problems``."""
    lines = [engine["reason"]] if engine["reason"] else []
    for problem in engine["problems"]:
        text = f"{problem['file']}: {problem['message']}" if problem["file"] else problem["message"]
        lines.append(
            f"{text} (The last valid version stays in force.)" if problem["kept"] else text
        )
    return lines


class JobRoutes:
    def __init__(self, jobs: ConsoleJobs, who: Callable[[web.Request], str]) -> None:
        self._jobs = jobs
        self._who = who

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        url = f"{prefix}/schedules/commands"
        router.add_patch(f"{url}/{{job_id}}", self.change)
        router.add_post(f"{url}/{{job_id}}/run", self.run)
        router.add_post(f"{url}/{{job_id}}/stop", self.stop)
        router.add_get(f"{url}/runs/{{run_id:\\d{{1,18}}}}/log", self.log)

    @staticmethod
    async def _known(store: JobStore | None, job_id: str) -> bool:
        return store is not None and bool(JOB_ID.fullmatch(job_id)) and await store.exists(job_id)

    async def change(self, request: web.Request) -> web.Response:
        """``{"enabled": true|false}`` and nothing else. A run in progress goes on."""
        body, err = await json_object(request)
        if err:
            return err
        if set(body) != {"enabled"} or type(body["enabled"]) is not bool:
            return error_response("only enabled can be changed, to true or false", 400)
        job_id = request.match_info["job_id"]
        async with self._jobs.store() as store:
            if store is None or not await self._known(store, job_id):
                return error_response(_UNKNOWN, 404)
            await store.enable(job_id, body["enabled"])
        verb = "resumed" if body["enabled"] else "paused"
        logger.info("console: %s %s private job %s", self._who(request), verb, job_id)
        return web.json_response({"ok": True})

    async def run(self, request: web.Request) -> web.Response:
        """Run once, paused or not; the regular times do not move."""
        return await self._ask(request, REQUEST_RUN, "It is already running or waiting to run.")

    async def stop(self, request: web.Request) -> web.Response:
        """End the current run and everything it started."""
        return await self._ask(request, REQUEST_STOP, "It is not running.")

    async def _ask(self, request: web.Request, action: str, refused: str) -> web.Response:
        body, err = await json_object(request)
        if err:
            return err
        if body:
            return error_response("this takes no settings: the body must be {}", 400)
        job_id = request.match_info["job_id"]
        async with self._jobs.store() as store:
            if store is None or not await self._known(store, job_id):
                return error_response(_UNKNOWN, 404)
            engine = await status(store)
            # A stopping engine still ends a run, but starts none.
            if engine["state"] != STATE_RUNNING or (engine["stopping"] and action == REQUEST_RUN):
                return error_response(_STOPPED, 503)
            if not await store.request(job_id, action):
                return error_response(refused, 409)
        logger.info("console: %s asked to %s private job %s", self._who(request), action, job_id)
        return web.json_response({"ok": True}, status=202)

    async def log(self, request: web.Request) -> web.Response:
        """The end of one run's output, also while it runs."""
        run_id = int(request.match_info["run_id"])
        async with self._jobs.store() as store:
            run = await store.run(run_id) if store is not None else None
        if run is None or self._jobs.paths is None:
            return error_response("This result no longer exists.", 404)
        found = await asyncio.to_thread(logs.read_tail, self._jobs.paths.logs, run_id)
        if found is None:
            return error_response("The log of this run is gone.", 404)
        text, truncated = found
        return web.json_response(
            {"id": run["job_id"], "ref": str(run_id), "text": text, "truncated": truncated},
            headers={"Cache-Control": "no-store"},
        )
