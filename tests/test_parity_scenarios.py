"""Run every parity scenario on every frontend and hold the matrix to the result.

A ``yes`` cell whose scenario fails is a regression on that frontend. A ``gap``
cell whose scenario passes means the gap closed and the matrix must say so,
otherwise the page would keep sending people away from something that works.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from claude_code_core.conformance import check_frontend
from claude_code_core.frontend import SessionFrontend
from claude_discord.parity import load_matrix
from tests.parity_rigs import RIGS, ConsoleRig, ParityRig, TeamsRig, build_rig
from tests.parity_scenarios import SCENARIOS

ROWS = load_matrix()
CASES = [
    pytest.param(row.id, frontend, id=f"{row.id}-{frontend}")
    for row in ROWS
    if row.scenario
    for frontend in RIGS
]


@pytest.fixture(params=RIGS)
async def parity_rig(request: pytest.FixtureRequest, tmp_path: Path) -> ParityRig:
    """A ``SessionFrontend`` test double per frontend, wired as a deployment."""
    return await build_rig(request.param, tmp_path)


def test_every_scenario_in_the_matrix_exists_and_every_scenario_is_used() -> None:
    named = {row.scenario for row in ROWS if row.scenario}
    assert named == set(SCENARIOS)


def test_the_first_scenarios_are_in_place() -> None:
    """#1841 asks for these four as a minimum."""
    assert {"reply_resume", "wait_resume", "scheduled_task", "api_notify"} <= set(SCENARIOS)


async def test_each_rig_frontend_passes_the_shared_contract(
    parity_rig: ParityRig, tmp_path: Path
) -> None:
    """The doubles are real adapters: they pass the same conformance suite as production."""
    counter = 0

    async def make() -> SessionFrontend:
        nonlocal counter
        counter += 1
        rig = await build_rig(parity_rig.name, tmp_path / f"contract-{counter}")
        return rig.frontend

    report = await check_frontend(make, parent_id=parity_rig.parent_id)
    assert report.ok, report.summary()


@pytest.mark.parametrize(("row_id", "frontend"), CASES)
async def test_scenario_matches_the_matrix(
    row_id: str, frontend: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = next(r for r in ROWS if r.id == row_id)
    cell = row.cell(frontend)
    if cell.status == "n/a":
        pytest.skip(f"{row_id} is not applicable on {frontend}: {cell.reason}")
    assert row.scenario is not None
    rig = await build_rig(frontend, tmp_path)

    failure: AssertionError | None = None
    try:
        await SCENARIOS[row.scenario](rig, monkeypatch)
    except AssertionError as exc:
        failure = exc

    if cell.status == "yes":
        assert failure is None, (
            f"{row.title!r} regressed on {frontend} (the matrix says it works): {failure}"
        )
    else:
        assert failure is not None, (
            f"{row.title!r} now works on {frontend}: change its cell in "
            "claude_discord/parity/matrix.toml to yes and regenerate docs/parity.md "
            f"(it was recorded as a gap: {cell.reason})"
        )


@pytest.mark.parametrize("frontend", ["console", "teams"])
async def test_drain_runs_pending_done_callbacks_and_nested_turns(
    frontend: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = await build_rig(frontend, tmp_path)
    assert isinstance(rig, (ConsoleRig, TeamsRig))
    tasks = rig.host._tasks
    nested_finished = asyncio.Event()

    async def nested() -> None:
        await asyncio.sleep(0)
        nested_finished.set()

    def start_nested(done: asyncio.Task[None]) -> None:
        tasks.discard(done)
        child = asyncio.create_task(nested())
        tasks.add(child)
        child.add_done_callback(tasks.discard)

    first = asyncio.create_task(asyncio.sleep(0))
    await first
    tasks.add(first)
    first.add_done_callback(start_nested)

    # Model gather's synchronous fast path on every Python version. A timeout
    # cannot interrupt a spin that never gives the event loop control.
    gather = asyncio.gather
    fast_paths = 0

    async def guarded_gather(*batch: asyncio.Task[None], return_exceptions: bool):
        nonlocal fast_paths
        if all(task.done() for task in batch):
            fast_paths += 1
            assert fast_paths <= 2, "drain starved the done callbacks"
            return [task.result() for task in batch]
        return await gather(*batch, return_exceptions=return_exceptions)

    monkeypatch.setattr(asyncio, "gather", guarded_gather)
    await rig.drain()
    assert nested_finished.is_set()
    assert not tasks
