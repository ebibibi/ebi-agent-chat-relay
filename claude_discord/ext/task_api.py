"""``/api/tasks`` — register, list, change and remove scheduled tasks.

:class:`~claude_discord.ext.api_server.ApiServer` owns the routes and answers 503 when
no task repository is configured; the handlers here do the rest.
"""

from __future__ import annotations

import contextlib
import logging
from typing import TYPE_CHECKING, TypedDict

from aiohttp import web

from ..backend_settings import ALL_BACKENDS
from .request_data import read_json, sanitize_log

if TYPE_CHECKING:
    from ..database.task_repo import TaskRepository

__all__ = ["handle_create_task", "handle_delete_task", "handle_list_tasks", "handle_patch_task"]

logger = logging.getLogger(__name__)

# A scheduled task may pin a model only together with a backend. Model ids are
# backend-specific — "gpt-6-astra" means nothing to the Claude CLI — so a model
# pinned on its own would be handed to whichever backend happened to be active
# when the task fired, and fail there instead of here.
_MODEL_WITHOUT_BACKEND_ERROR = (
    "model requires backend: a model id belongs to one backend, so pin both or neither."
)


def _unknown_backend_error(name: str) -> str:
    """Error text naming the backend that was rejected and the ones accepted."""
    return f"Unknown backend {name!r}. Choose: {', '.join(ALL_BACKENDS)}."


class _TaskPatch(TypedDict, total=False):
    """Only submitted fields change. For backend and model, null clears a pin."""

    prompt: str
    interval_seconds: int
    working_dir: str
    anchor_hour: int | None
    anchor_minute: int | None
    backend: str | None
    model: str | None


def _parse_anchor_time(raw: str | None) -> tuple[int | None, int | None]:
    """Parse ``"HH:MM"`` into (hour, minute).  Returns (None, None) if absent."""
    if not raw:
        return None, None
    parts = raw.split(":")
    if len(parts) != 2:  # noqa: PLR2004
        raise ValueError(f"anchor_time must be HH:MM, got {raw!r}")
    return int(parts[0]), int(parts[1])


async def handle_create_task(
    request: web.Request, repo: TaskRepository, bot: object
) -> web.Response:
    """POST /api/tasks — register a scheduled Claude Code task.

    Body (JSON):
        name: Unique task identifier.
        prompt: Claude Code prompt to run on schedule.
        interval_seconds: How often to run (seconds).
        channel_id: Discord channel ID for thread creation.
        working_dir: (optional) Working directory for Claude.
        run_immediately: (optional, default true) Fire on next loop tick.
        anchor_time: (optional) Wall-clock time ``"HH:MM"`` to snap to,
            preventing time drift. When set, next_run_at is calculated as
            the next future occurrence of that time.
        thread_id: (optional) Discord thread ID for follow-up mode.
            When set, the scheduler posts into this existing thread
            instead of creating a new one.
        one_shot: (optional, default false) If true, auto-disable after
            a single execution.
        backend: (optional) Pin the task to one backend — one of
            ``claude``, ``codex``, ``local``, ``agui``, ``pi``. Omit it and
            the task keeps following whatever backend is active for its
            thread/global setting when it fires.
        model: (optional) Pin the model too. Only accepted together with
            ``backend``, because a model id belongs to one backend —
            ``gpt-6-astra`` means nothing to the Claude CLI. Omit it and
            the pinned backend uses its configured ``/model``.
    """
    data, json_error = await read_json(request)
    if json_error is not None:
        return json_error

    for field in ("name", "prompt", "interval_seconds", "channel_id"):
        if not data.get(field):
            return web.json_response({"error": f"{field} is required"}, status=400)

    try:
        anchor_hour, anchor_minute = _parse_anchor_time(data.get("anchor_time"))
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)

    # Parse optional follow-up parameters
    raw_thread_id = data.get("thread_id")
    thread_id: int | None = None
    if raw_thread_id is not None:
        with contextlib.suppress(ValueError, TypeError):
            thread_id = int(raw_thread_id)

    one_shot = bool(data.get("one_shot", False))

    raw_backend = data.get("backend")
    backend = None if raw_backend is None else str(raw_backend)
    if backend is not None and backend not in ALL_BACKENDS:
        return web.json_response({"error": _unknown_backend_error(backend)}, status=400)
    raw_model = data.get("model")
    model = None if raw_model is None else str(raw_model)
    if model is not None and backend is None:
        return web.json_response({"error": _MODEL_WITHOUT_BACKEND_ERROR}, status=400)

    # Checked outside the insert's try: a bad parent is the caller's 400, not a
    # "name already exists" 409. A Teams channel id stays a string (#1846).
    channel_id = _task_parent(bot, data["channel_id"])
    if channel_id is None:
        return web.json_response(
            {"error": "channel_id must be a channel id (a number, or a Teams channel id)"},
            status=400,
        )
    try:
        interval_seconds = int(data["interval_seconds"])
    except (TypeError, ValueError):
        return web.json_response({"error": "interval_seconds must be an integer"}, status=400)

    try:
        task_id = await repo.create(
            name=str(data["name"]),
            prompt=str(data["prompt"]),
            interval_seconds=interval_seconds,
            channel_id=channel_id,
            working_dir=data.get("working_dir"),
            run_immediately=bool(data.get("run_immediately", True)),
            anchor_hour=anchor_hour,
            anchor_minute=anchor_minute,
            thread_id=thread_id,
            one_shot=one_shot,
            backend=backend,
            model=model,
        )
    except Exception as exc:
        # Most likely a UNIQUE constraint violation on name
        logger.warning("Failed to create task: %s", exc)
        return web.json_response({"error": "Task name already exists"}, status=409)

    logger.info("Task registered via API: id=%d, name=%s", task_id, sanitize_log(data["name"]))
    return web.json_response({"status": "created", "id": task_id}, status=201)


def _task_parent(bot: object, raw: object) -> int | str | None:
    """A scheduled task's parent: a numeric channel id, or another frontend's own id."""
    from ..conversation_reach import frontend_router

    router = frontend_router(bot)
    if router is not None and router.frontend_for_parent(raw) is not None:
        return str(raw)
    try:
        return int(raw)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return None


async def handle_list_tasks(request: web.Request, repo: TaskRepository) -> web.Response:
    """GET /api/tasks — list all registered tasks."""
    tasks = await repo.get_all()
    return web.json_response({"tasks": tasks})


async def handle_delete_task(request: web.Request, repo: TaskRepository) -> web.Response:
    """DELETE /api/tasks/{id} — remove a scheduled task."""
    try:
        task_id = int(request.match_info["id"])
    except (ValueError, KeyError):
        return web.json_response({"error": "Invalid ID"}, status=400)

    deleted = await repo.delete(task_id)
    if deleted:
        return web.json_response({"status": "deleted"})
    return web.json_response({"error": "Task not found"}, status=404)


async def handle_patch_task(request: web.Request, repo: TaskRepository) -> web.Response:
    """PATCH /api/tasks/{id} — update a task.

    Body (JSON, all optional):
        enabled: bool
        prompt: str
        interval_seconds: int
        working_dir: str
        anchor_time: ``"HH:MM"`` to set, or ``null`` to clear
        backend: backend name to pin, or ``null`` to clear the pin and
            resume following the thread/global setting
        model: model id to pin, or ``null`` to clear it. A pinned model
            needs a pinned backend — whether it arrives in this request or
            is already stored — so clearing the backend while a model is
            still pinned is rejected rather than silently stranding it.
        next_run_at: float (epoch) — manual schedule reset
    """
    try:
        task_id = int(request.match_info["id"])
    except (ValueError, KeyError):
        return web.json_response({"error": "Invalid ID"}, status=400)

    data, json_error = await read_json(request)
    if json_error is not None:
        return json_error

    updated = False
    if "enabled" in data:
        result = await repo.set_enabled(task_id, enabled=bool(data["enabled"]))
        updated = updated or result

    patch_kwargs: _TaskPatch = {}
    if "prompt" in data:
        patch_kwargs["prompt"] = str(data["prompt"])
    if "interval_seconds" in data:
        patch_kwargs["interval_seconds"] = int(data["interval_seconds"])
    if "working_dir" in data:
        patch_kwargs["working_dir"] = str(data["working_dir"])

    # anchor_time: "HH:MM" to set, null to clear
    if "anchor_time" in data:
        raw_anchor = data["anchor_time"]
        if raw_anchor is None:
            patch_kwargs["anchor_hour"] = -1  # sentinel: clear
        else:
            try:
                h, m = _parse_anchor_time(raw_anchor)
            except ValueError as exc:
                return web.json_response({"error": str(exc)}, status=400)
            patch_kwargs["anchor_hour"] = h
            patch_kwargs["anchor_minute"] = m

    # backend/model: a name to pin, null to clear. Validated as the pair the
    # task ends up with, not as the fields this request happens to carry, so
    # dropping the backend out from under a stored model is caught too.
    if "backend" in data or "model" in data:
        task = await repo.get(task_id)
        if task is None:
            return web.json_response({"error": "Task not found"}, status=404)
        effective_backend = task.get("backend")
        effective_model = task.get("model")
        if "backend" in data:
            raw = data["backend"]
            effective_backend = None if raw is None else str(raw)
            if effective_backend is not None and effective_backend not in ALL_BACKENDS:
                return web.json_response(
                    {"error": _unknown_backend_error(effective_backend)}, status=400
                )
            patch_kwargs["backend"] = effective_backend
        if "model" in data:
            raw = data["model"]
            effective_model = None if raw is None else str(raw)
            patch_kwargs["model"] = effective_model
        if effective_model is not None and effective_backend is None:
            return web.json_response({"error": _MODEL_WITHOUT_BACKEND_ERROR}, status=400)

    if patch_kwargs:
        result = await repo.update(task_id, **patch_kwargs)
        updated = updated or result

    # Manual next_run_at override
    if "next_run_at" in data:
        await repo._db_execute(
            "UPDATE scheduled_tasks SET next_run_at = ? WHERE id = ?",
            (float(data["next_run_at"]), task_id),
        )
        updated = True

    if updated:
        return web.json_response({"status": "updated"})
    return web.json_response({"error": "Task not found"}, status=404)
