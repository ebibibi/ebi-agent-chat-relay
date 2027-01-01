"""``ccdb jobs serve | health | check``: private jobs without the Console."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import signal
import sys
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

from ..deployment import DataLayout
from ..schedule_rules import iso
from . import timing
from .definitions import JobSpec, Loaded, load
from .host import (
    HOST_CONSOLE,
    HOST_ENV,
    HOST_PROCESS,
    STATE_RUNNING,
    HostError,
    JobPaths,
    hosting,
    status,
    wanted_host,
)
from .store import JobStore

RUNS_DEFAULT, RUNS_MAX = 3, 100


def add_parser(commands: Any) -> None:
    parser = commands.add_parser("jobs", help="Run or check the private jobs of this machine")
    parser.add_argument(
        "action",
        choices=("serve", "health", "check"),
        help="serve: run them in this process. health: exit 0 only while they are being run. "
        "check: validate the files and print the next runs, without running anything",
    )
    parser.add_argument(
        "--env", default=".env", metavar="PATH", help="Read the relay's settings from this .env"
    )
    parser.add_argument(
        "--dir", default=None, metavar="DIR", help="check: look at this folder instead"
    )
    parser.add_argument(
        "--runs", type=int, default=RUNS_DEFAULT, metavar="N", help="check: next runs per job"
    )
    parser.add_argument("--json", action="store_true", help="check: print JSON")


def main(args: argparse.Namespace) -> int:
    env = Path(args.env)
    if env.exists():
        from dotenv import load_dotenv

        load_dotenv(env)
    paths = JobPaths.beside(DataLayout.from_env().sessions_db)
    if args.action == "serve":
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        return asyncio.run(_serve(paths))
    if args.action == "health":
        return asyncio.run(_health(paths))
    folder = Path(args.dir).expanduser().absolute() if args.dir else paths.folder
    return asyncio.run(_check(paths, folder, min(max(args.runs, 1), RUNS_MAX), args.json))


def _error(text: str) -> None:
    print(text, file=sys.stderr)


async def _serve(paths: JobPaths) -> int:
    try:
        if wanted_host() == HOST_CONSOLE:
            raise HostError(
                f"{HOST_ENV}={HOST_CONSOLE} is set: the Console runs the private jobs. "
                f"Set it to {HOST_PROCESS} for both to run them here."
            )
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for number in (signal.SIGTERM, signal.SIGINT):
            with suppress(NotImplementedError):  # Windows: Ctrl+C ends asyncio.run instead.
                loop.add_signal_handler(number, stop.set)
        async with hosting(paths, HOST_PROCESS) as engine:
            print(f"Running the private jobs of {paths.folder}", flush=True)
            await engine.serve(stop)
    except HostError as exc:
        _error(f"Not started. {exc}")
        return 1
    return 0


async def _health(paths: JobPaths) -> int:
    if not paths.database.exists():
        _error(f"No engine has run the private jobs yet ({paths.database} does not exist).")
        return 1
    async with JobStore(paths.database).open() as store:
        found = await status(store)
    for problem in found["problems"]:
        _error(f"{problem['file'] or 'folder'}: {problem['message']}")
    host = "the Console" if found["host"] == HOST_CONSOLE else "ccdb jobs serve"
    if found["state"] != STATE_RUNNING:
        _error(f"Stopped. The last sign of life of {host}: {iso(found['beat']) or 'a clean stop'}.")
        return 1
    print(f"Running in {host} since {iso(found['since'])}.")
    return 0


def next_runs(
    spec: JobSpec, now: float, count: int, last_success: float | None = None
) -> list[tuple[float, str]]:
    """The next *count* planned times of a job, without random delays, as if each run succeeded."""
    times: list[tuple[float, str]] = []
    after = now
    while len(times) < count:
        found = [
            (moment, schedule.id)
            for schedule in spec.schedules
            if (moment := timing.next_run(schedule, after, last_success)) is not None
        ]
        if not found:
            break
        times.append(min(found))
        after = last_success = times[-1][0]
    return times


async def _check(paths: JobPaths, folder: Path, count: int, as_json: bool) -> int:
    states: dict[str, dict[str, Any]] = {}
    if folder == paths.folder and os.path.exists(paths.database):
        async with JobStore(paths.database).open() as store:
            states = await store.states()
    elif not folder.is_dir():
        _error(f"{folder} does not exist.")
        return 1
    # Nothing earlier is passed: this is about the files as they are, not the versions in force.
    loaded = load(folder, {})
    now = time.time()
    jobs = []
    for job_id, spec in sorted(loaded.jobs.items()):
        state = states.get(job_id, {})
        runs = next_runs(spec, now, count, state.get("last_success"))
        jobs.append(
            {
                "id": job_id,
                "name": spec.name,
                "file": spec.file,
                "paused": not state.get("enabled", 1),
                "schedules": [timing.describe(schedule) for schedule in spec.schedules],
                "next_runs": [{"at": iso(at), "schedule": ident} for at, ident in runs],
            }
        )
    _print_check(folder, jobs, loaded, as_json)
    return 1 if loaded.problems else 0


def _print_check(folder: Path, jobs: list[dict[str, Any]], loaded: Loaded, as_json: bool) -> None:
    if as_json:
        problems = [{"file": p.file, "message": p.message} for p in loaded.problems]
        print(json.dumps({"jobs": jobs, "problems": problems}, ensure_ascii=False, indent=2))
        return
    print(f"{folder}: {len(jobs)} jobs")
    for job in jobs:
        print(f"\n{job['id']} ({job['file']}){' - paused' if job['paused'] else ''}")
        for text in job["schedules"] or ["runs only by hand"]:
            print(f"  when: {text}")
        for run in job["next_runs"]:
            print(f"  next: {run['at']}  {run['schedule']}")
    for problem in loaded.problems:
        _error(f"\nProblem in {problem.file or 'the folder'}: {problem.message}")
