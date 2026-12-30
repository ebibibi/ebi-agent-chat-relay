"""The goals home is computed fast and only when its inputs change (#2533)."""

from __future__ import annotations

import asyncio
import copy
import json
import random
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from claude_code_core import sqlite_pool
from claude_discord.console import goal_tasks
from claude_discord.console import goal_tree as gt
from claude_discord.console import goal_tree_check as gc
from claude_discord.console import goals as gl
from claude_discord.console.goal_focus import checkpoint
from claude_discord.console.goal_inputs import FolderWatch, Kept, next_change
from claude_discord.console.goal_tree_api import GoalTreeRoutes
from claude_discord.console.goals_api import GoalRoutes
from claude_discord.console.pull_boards import Context, Runtime
from claude_discord.database.settings_repo import SettingsRepository
from claude_discord.goal_session import TAG
from tests import goal_reference as old
from tests.console_sessions import AUTH
from tests.console_sessions import env as env
from tests.test_console_goals_api import setup
from tests.test_console_workspace import notes as workspace_notes

notes = workspace_notes

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
STATUSES = ("running", "waiting", "review", "action", "idle", "error", "done", "someday")
WORDS = ("Ship", "the", "docs", "draft", "review", "  plan ", "\u3000再開", "確認する", "x" * 90)


def _text(rng: random.Random) -> str:
    return " ".join(rng.choices(WORDS, k=rng.randint(1, 5)))


def _stamp(rng: random.Random) -> str | None:
    if rng.random() < 0.05:
        return rng.choice((None, "", "not a date"))
    at = NOW - timedelta(hours=rng.uniform(-24, 24 * 45))
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def world(seed: int, size: int = 300) -> dict[str, Any]:
    """Generated folders, goals, notes' tasks and board items, with every odd case mixed in."""
    rng = random.Random(seed)
    contexts = [f"C{n}" for n in range(4)]
    projects = [f"{rng.choice(contexts)}/P{n}" for n in range(12)] + ["C0/P0/Inner", "C9"]
    folders = [
        {"path": p, "kind": "context", "name": p, "setting": rng.choice((None, None, "top"))}
        for p in contexts
    ] + [
        {
            "path": p,
            "kind": "project",
            "name": p.rsplit("/", 1)[-1],
            "setting": rng.choice((None, None, None, "none", "g1", "missing")),
        }
        for p in dict.fromkeys(projects)
    ]
    paths = [f["path"] for f in folders]
    tasks = {
        p: [
            {"line": n, "text": f"{_text(rng)} {n}", "done": rng.random() < 0.4}
            for n in range(1, rng.randint(9, 14))
        ]
        for p in paths
    }
    pool = [t["text"] for listed in tasks.values() for t in listed]
    items = []
    for n in range(size):
        status = rng.choice(STATUSES)
        title = rng.choice(pool)[:200] if rng.random() < 0.6 else _text(rng)
        tags = rng.choice(([], [], [], ["goal:g0"], ["goal:none"], ["goal:gone", "x"], None, [TAG]))
        items.append(
            {
                "id": f"t{n}",
                "thread_id": str(n) if rng.random() < 0.95 else None,
                "title": rng.choice((title, title, "", None, f"  {title}\n")),
                "note": rng.choice((None, "", rng.choice(pool), _text(rng))),
                "status": status,
                "running": status == "running" and rng.random() < 0.8,
                "bucket": "done" if status in ("done", "someday") else rng.choice(("me", "ai")),
                "archived": rng.random() < 0.05,
                "tags": tags,
                # A parent may come later in the list, be missing, or form a loop.
                "parent_id": f"t{rng.randrange(size + 5)}" if rng.random() < 0.3 else None,
                "workspace_path": rng.choice((*paths, *paths, None, "Gone/Folder", "C0/P0/Deep")),
                "workspace_source": rng.choice(("pinned", "heuristic", None)),
                "last_activity_at": _stamp(rng),
                "created_at": _stamp(rng),
            }
        )
    goals = [
        {
            "id": f"g{n}",
            "title": f"Goal {n}",
            "number": "",
            "state": rng.choice(("active", "paused", "done")),
            "line": n + 1,
            "projects": rng.sample(paths[4:], 2),
            "contexts": rng.sample(contexts, rng.randint(0, 2)),
            **dict.fromkeys(("done_when", "due", "due_source", "due_note", "why")),
        }
        for n in range(4)
    ]
    human = {str(n): s for n in range(0, size, 3) if (s := _stamp(rng))}
    meta = {
        p: {"status": "done", "state": "completed", "state_note": None, "updated": "2026-11-20"}
        for p in paths[4:]
        if rng.random() < 0.5
    }
    return {
        "folders": folders,
        "entries": [{"path": p, "tasks": tasks[p]} for p in paths],
        "items": items,
        "goals": goals,
        "human_at": human,
        "kinds": {f["path"]: f["kind"] for f in folders},
        "meta": meta,
    }


SEEDS = range(12)


def _tree(w: dict[str, Any], human: dict[str, str] | None) -> dict[str, Any]:
    pillars = [{**g, "linked": g["projects"]} for g in w["goals"]]
    return gt.build(pillars, w["folders"], w["items"], now=NOW, human_at=human)


# -- the answers stay the ones of the slow versions -------------------------------------------
@pytest.mark.parametrize("seed", SEEDS)
def test_the_check_finds_what_comparing_every_pair_found(seed, monkeypatch):
    w = world(seed)
    tree = _tree(w, None)
    tree["stale_paths"] = gt.stale_paths(w["items"], set(w["kinds"]))

    def run():
        return gc.find(tree, w["entries"], w["meta"], w["items"], exclude={"t3", "t4"})

    new = run()
    monkeypatch.setattr(gc, "_task_findings", old.task_findings)
    assert new == run()


def test_the_generated_data_has_the_mismatches_to_compare():
    found = [
        gc.find(_tree(w, None) | {"stale_paths": []}, w["entries"], w["meta"], w["items"])
        for w in map(world, SEEDS)
    ]
    assert sum(r["counts"]["task_open_thread_done"] for r in found) > 5
    assert sum(r["counts"]["task_done_thread_open"] for r in found) > 5


@pytest.mark.parametrize("seed", SEEDS)
def test_every_thread_is_placed_as_before(seed, monkeypatch):
    w = world(seed)
    assert gl.assign(w["items"], w["goals"], w["kinds"]) == old.assign(
        w["items"], w["goals"], w["kinds"]
    )
    projects = {p: {"kind": k, "name": p} for p, k in w["kinds"].items()}

    def run(human):
        return gl.build(w["goals"], w["items"], projects, now=NOW, human_at=human)

    new = [run(None), run(w["human_at"])]
    trees = [_tree(w, None), _tree(w, w["human_at"])]
    for name in ("assign", "_progress", "focus_rate", "activity"):
        monkeypatch.setattr(gl, name, getattr(old, name))
    assert new == [run(None), run(w["human_at"])]
    assert trees == [_tree(w, None), _tree(w, w["human_at"])]
    assert any(g["progress"]["touched_30"] for g in new[1]["goals"])


def test_a_task_is_normalised_once_however_many_threads_there_are(monkeypatch):
    """The cost grows with tasks plus threads, not with their product."""
    calls = 0
    norm = gc._norm

    def counted(text):
        nonlocal calls
        calls += 1
        return norm(text)

    monkeypatch.setattr(gc, "_norm", counted)
    node = {"id": "f:P", "path": "P"}
    tasks = [{"line": n, "text": f"Task {n}", "done": False} for n in range(100)]
    members = [{"id": f"t{n}", "title": f"Task {n}", "status": "done"} for n in range(500)]
    assert len(gc._task_findings(node, tasks, members)) == 100
    assert calls <= len(tasks) + 2 * len(members)


@pytest.mark.parametrize("seed", range(6))
def test_what_is_counted_holds_until_the_clock_says_so(seed):
    """Kept numbers are the ones a fresh count gives, right up to the moment they expire."""
    w = world(seed, size=40)
    known = sorted(gl.moments(w["items"], w["human_at"]))

    def count(at: datetime) -> tuple[Any, Any]:
        projects = {p: {"kind": k} for p, k in w["kinds"].items()}
        return (
            gl.build(w["goals"], w["items"], projects, now=at, human_at=w["human_at"]),
            gt.build([], w["folders"], w["items"], now=at, human_at=w["human_at"]),
        )

    now, seen = NOW, count(NOW)
    changes = 0
    for _ in range(25):
        until = next_change(now, known, gl.WINDOWS)
        assert until is not None and until > now.timestamp()
        end = datetime.fromtimestamp(until, UTC)
        assert count(end - timedelta(milliseconds=1)) == seen
        now = end + timedelta(milliseconds=1)
        changes += count(now) != seen
        seen = count(now)
    assert changes


# -- keeping results --------------------------------------------------------------------------
def test_overlapping_callers_with_equal_inputs_share_one_run():
    kept: Kept[list[int]] = Kept()
    runs = []

    def compute() -> list[int]:
        runs.append(1)
        time.sleep(0.05)
        return [len(runs)]

    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(lambda _: kept.get({"a": [1]}, compute), range(4)))
    assert len(runs) == 1 and all(g is got[0] for g in got)
    assert kept.get({"a": [2]}, compute) == [2]
    assert kept.get({"a": [2]}, compute, until=lambda: None) == [2] and len(runs) == 2


def test_a_failed_run_keeps_nothing_and_an_expired_one_runs_again():
    kept: Kept[int] = Kept()
    with pytest.raises(OSError):
        kept.get(1, lambda: (_ for _ in ()).throw(OSError()))
    assert kept.get(1, lambda: 5, until=lambda: time.time() - 1) == 5
    assert kept.get(1, lambda: 6) == 6


def test_the_watch_sees_every_record_change_and_nothing_else(tmp_path):
    base = tmp_path / "02_Contexts"
    project = base / "Work/Site"
    project.mkdir(parents=True)
    record = project / "status.md"
    record.write_text("one")
    watch = FolderWatch(base)
    assert watch.moved() and not watch.moved()
    (project / "log.md").write_text("an entry")  # Not a record: the goals do not read it.
    (project / "_archive").mkdir()
    assert not watch.moved()

    def changed() -> bool:
        return watch.moved() and not watch.moved()

    record.write_text("two!")
    assert changed()
    new = project / "x.tmp"
    new.write_text("two!")
    new.replace(record)  # Saved as editors do, with the same length.
    assert changed()
    (project / "overview.md").write_text("later")
    assert changed()
    (base / "Work/New/Deep").mkdir(parents=True)
    (base / "Work/New/Deep/AGENTS.md").write_text("x")
    assert changed()
    (base / "Work/New").rename(base / "Work/Renamed")
    assert changed()
    assert str(base / "Work/Renamed/Deep/AGENTS.md") in watch.files
    assert not any("Work/New" in f for f in watch.files)
    shutil.rmtree(base / "Work/Renamed")
    assert changed()
    record.unlink()
    assert changed() and str(project / "overview.md") in watch.files
    shutil.rmtree(base)
    assert watch.moved() and not watch.files


# -- the routes -------------------------------------------------------------------------------
def fresh(server: Any) -> tuple[GoalRoutes, GoalTreeRoutes]:
    """The same routes with nothing kept."""
    goals = GoalRoutes(server)
    tree = GoalTreeRoutes(server)
    tree._inputs = goals.inputs
    return goals, tree


async def answers(server: Any, goals: GoalRoutes, tree: GoalTreeRoutes) -> list[Any]:
    items = await server._board_items()
    screen, nodes = await goals.screen(items), await tree.answer(items)
    assert screen is not None and nodes is not None
    # Read as JSON before, by the board too: nothing in them may depend on that.
    assert json.loads(json.dumps(screen[0])) == screen[0]
    assert json.loads(json.dumps(nodes[0])) == nodes[0]
    rows, today = screen[0]["goals"], date.today()
    tasks = goals.inputs.open_tasks(rows, today)
    entries = {e["path"]: e for e in server.workspace.snapshot()["entries"]}
    assert tasks == [
        goal_tasks.goal_tasks(g, entries, {}, today, project=checkpoint(g).get("project"))
        for g in rows
    ]
    return [screen, nodes, await tree.check.whole(items), tasks]


async def test_kept_answers_are_the_fresh_ones_after_every_change(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    monkeypatch.setenv(gt.SWITCH_ENV, "1")
    server = env.console
    work = notes / "02_Contexts/Work"
    status = work / "Client/Website/status.md"
    focus = work / "focus.md"
    ids = []
    for title in ("Ship it", "🤖 Ship it #auto", "Other"):
        created = await server.work_repo.create_capture(
            {"title": title, "workspace_path": "Work/Client/Website"}
        )
        ids.append(created.id)

    async def item(n: int, **fields: Any) -> None:
        await server.work_repo.update(ids[n], fields)

    def write(path: Any, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    async def nothing() -> None:
        pass

    steps = [
        nothing,
        lambda: item(1, state="done"),
        lambda: item(0, tags=["goal:none"]),
        lambda: write(status, status.read_text() + "\n- [ ] One more\n"),
        lambda: write(status, status.read_text().replace("Ship it", "Ship th")),
        lambda: write(status.with_name("overview.md"), "## 完了条件\n- Everyone is happy\n"),
        lambda: write(focus, focus.read_text().replace("Launch the website", "Open the website")),
        lambda: write(work / "Second/status.md", "# Second\n## Next actions\n- [ ] Begin\n"),
        lambda: item(2, workspace_path="Work/Second"),
        lambda: shutil.rmtree(work / "Second"),
        lambda: write(work / "Client/AGENTS.md", "---\ngoal: top\n---\n# Client\n"),
        lambda: item(0, tags=[]),
        nothing,
    ]
    seen = []
    for number, step in enumerate(steps):
        result = step()
        if asyncio.iscoroutine(result):
            await result
        got = await answers(server, server.goal_routes, server.goal_tree_routes)
        # The menu beside every board, against placements that nothing was kept for.
        server.providers.menu_slots.clear()
        page = (await server.providers.menu([], "ja"))[0]
        goals, tree = fresh(server)
        new = Runtime(
            SimpleNamespace(goal_routes=goals, _board_items=server._board_items), tree, None, None
        )
        slots = await new.providers[new.builtin].placements(Context(new, new.builtin, "", "ja"))
        assert {k: page[k] for k in ("targets", "placements")} == slots.public()
        assert page["placements"].keys() == {i["id"] for i in await server._board_items()}
        assert got == await answers(server, *fresh(server)), f"step {number}"
        seen.append(json.dumps(got, sort_keys=True))
    assert len(set(seen)) >= len(steps) - 3  # The steps do change the answers.


async def test_unrelated_writes_recompute_nothing_and_the_board_changes_nothing_shared(
    env, notes, tmp_path, monkeypatch
):
    setup(env, notes, tmp_path, monkeypatch)
    monkeypatch.setenv(gt.SWITCH_ENV, "1")
    server = env.console
    settings = SettingsRepository(server.work_repo._db_path)
    async with sqlite_pool.write(settings.db_path) as db:
        await db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    server.api.components.backend_settings.repo = settings
    await server.work_repo.create_capture(
        {"title": "🤖 Ship it #auto", "workspace_path": "Work/Client/Website"}
    )
    routes, tree = server.goal_routes, server.goal_tree_routes
    before = copy.deepcopy(await answers(server, routes, tree))
    runs = {"goals": 0, "tree": 0}

    def counted(name: str, build: Any) -> Any:
        def run(*args: Any, **kwargs: Any) -> Any:
            runs[name] += 1
            return build(*args, **kwargs)

        return run

    monkeypatch.setattr(gl, "build", counted("goals", gl.build))
    monkeypatch.setattr(gt, "build", counted("tree", gt.build))
    urls = ("/pages/goals-preview/board", "/goals/attention", "/goals", "/goals/tree")
    for n in range(3):
        async with sqlite_pool.write(server.work_repo._db_path) as db:
            await db.execute("CREATE TABLE IF NOT EXISTS unrelated (n)")
            await db.execute("INSERT INTO unrelated VALUES (?)", (n,))
        (notes / "02_Contexts/Work/Client/Website/log.md").write_text(f"entry {n}")
        got = await asyncio.gather(
            *(env.client.get("/console/api" + url, headers=AUTH) for url in urls)
        )
        assert [r.status for r in got] == [200] * len(urls)
        assert (await got[0].json())["board"].get("state") != "error"
    assert runs == {"goals": 0, "tree": 0}
    assert await answers(server, routes, tree) == before
