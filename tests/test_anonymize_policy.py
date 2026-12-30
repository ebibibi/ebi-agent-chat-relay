"""Which conversations are anonymized, and why (ADR-0056)."""

from __future__ import annotations

import asyncio
import random
from pathlib import Path

import pytest

from claude_discord.anonymize_policy import (
    SOURCE_PARENT,
    SOURCE_TASK,
    AnonymizeError,
    AnonymizePolicy,
    OwnCall,
    Placement,
    _State,
    deciding,
    deciding_for,
    deciding_for_thread,
    hidden_from,
    own_call,
    undecided,
    workspace_guess,
)
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.console.workspace import Workspace
from claude_discord.database.anonymize_repo import ItemValue
from claude_discord.database.lineage_repo import ThreadLineageRepository
from tests.anonymize_helpers import add_session
from tests.anonymize_helpers import policy as policy


def facts(decision) -> tuple[bool, str, str | None]:
    return decision.on, decision.source, decision.path


# -- contexts and projects -------------------------------------------------


async def test_everything_is_off_until_a_person_turns_something_on(policy) -> None:
    assert facts(await policy.for_path("Acme/Site")) == (False, "default", None)
    assert facts(await policy.for_thread(1)) == (False, "default", None)
    assert not await policy.in_use()
    assert not (await own_call()).on


async def test_a_project_inherits_and_can_override(policy) -> None:
    await policy.set_scope("Acme", True, "me")
    assert facts(await policy.for_path("Acme/Site")) == (True, "scope", "Acme")
    await policy.set_scope("Acme/Site", False, "me")
    assert facts(await policy.for_path("Acme/Site")) == (False, "scope", "Acme/Site")
    assert facts(await policy.for_path("Acme/Other")) == (True, "scope", "Acme")
    await policy.set_scope("Acme/Site", None, "me")
    assert facts(await policy.for_path("Acme/Site")) == (True, "scope", "Acme")
    # A name that only starts the same is another context.
    assert facts(await policy.for_path("Acme2")) == (False, "default", None)


async def test_choices_survive_a_restart(policy, tmp_path) -> None:
    await policy.set_default(True)
    await policy.set_scope("Home", False, "me")
    await policy.choose("t5", False, "me")
    again = AnonymizePolicy(str(tmp_path / "s.db"))
    assert (await again.for_path("Acme")).on
    assert not (await again.for_path("Home")).on
    assert facts(await again.for_thread(5)) == (False, "person", None)


@pytest.mark.parametrize("path", ["", "../x", None, "a/../b", "x" * 1001])
async def test_a_bad_path_is_refused(policy, path) -> None:
    with pytest.raises(AnonymizeError):
        await policy.set_scope(path, True, "me")


# -- unknown, guessed and changed placement ------------------------------------


async def test_an_unknown_place_counts_as_on_while_a_context_is_on(policy) -> None:
    await policy.set_scope("Acme", True, "me")
    assert facts(await policy.for_thread(1)) == (True, "unplaced", None)
    await policy.set_unplaced("default")
    assert facts(await policy.for_thread(1)) == (False, "default", None)
    with pytest.raises(AnonymizeError):
        await policy.set_unplaced("maybe")


async def test_a_guess_turns_on_but_never_off(policy) -> None:
    await policy.set_scope("Acme", True, "me")
    await policy.set_scope("Home", False, "me")
    assert facts(await policy.for_thread(1, working_dir="/w/acme")) == (True, "guess", "Acme")
    assert (await policy.for_thread(1, working_dir="/w/home")).on
    guessed = await policy.for_thread(1, placement=Placement("Home", "inferred"))
    assert guessed.on
    pinned = await policy.for_thread(1, placement=Placement("Home", "pinned"))
    assert facts(pinned) == (False, "scope", "Home")


async def test_conversations_under_way_are_left_alone(policy, tmp_path) -> None:
    await add_session(str(tmp_path / "s.db"), 1, "old")
    await policy.set_scope("Acme", True, "me")
    assert not (await policy.for_thread(1)).on


async def test_moving_to_another_context_never_turns_it_off(policy, tmp_path) -> None:
    db = str(tmp_path / "s.db")
    work = WorkItemRepository(db)
    await policy.set_scope("Acme", True, "me")
    pin = {"workspace_path": "Acme", "workspace_source": "pinned"}
    await work.update("t1", pin)
    assert facts(await policy.start_turn(1)) == (True, "scope", "Acme")
    await work.update("t1", {**pin, "workspace_path": "Home"})
    assert facts(await policy.start_turn(1)) == (True, "scope", "Acme")
    await policy.set_scope("Acme", None, "me")
    assert (await policy.start_turn(1)).on


async def test_moving_into_a_protected_context_turns_it_on_late(policy, tmp_path) -> None:
    db = str(tmp_path / "s.db")
    await policy.set_scope("Acme", True, "me")
    await add_session(db, 1, "old")
    pin = {"workspace_path": "Acme", "workspace_source": "pinned"}
    await WorkItemRepository(db).update("t1", pin)
    decision = await policy.start_turn(1)
    assert decision.on and decision.late


# -- a person's choice -----------------------------------------------------------


async def test_only_a_person_turns_a_conversation_off(policy, tmp_path) -> None:
    await policy.set_default(True)
    await policy.start_turn(1)
    await policy.set_default(False)
    assert (await policy.for_thread(1)).on
    await policy.choose("t1", False, "me")
    assert facts(await policy.start_turn(1)) == (False, "person", None)


async def test_turning_on_later_says_what_already_left(policy, tmp_path) -> None:
    assert not (await policy.choose("t1", True, "me")).late
    await add_session(str(tmp_path / "s.db"), 2, "s2")
    assert (await policy.choose("t2", True, "me")).late
    assert (await policy.choose("t2", True, "me")).late
    # What ran anonymized before it was turned off left without names; what follows did not.
    await policy.choose("t2", False, "me")
    assert (await policy.choose("t2", True, "me")).late


async def test_a_capture_hands_its_value_to_the_conversation(policy) -> None:
    await policy.choose("c1", True, "me")
    await policy.adopt_capture("c1", 7, await policy.for_item("c1"))
    assert facts(await policy.for_thread(7)) == (True, "person", None)
    await policy.set_scope("Acme", True, "me")
    await policy.choose("c2", False, "me")
    await policy.adopt_capture("c2", 8, await policy.for_item("c2"))
    assert facts(await policy.for_thread(8)) == (False, "person", None)
    await policy.adopt_capture("c3", 9, await policy.for_item("c3"))
    assert facts(await policy.for_thread(9)) == (True, "unplaced", None)


# -- children, relays, forks and tasks ---------------------------------------------


async def test_a_child_follows_its_parent(policy, tmp_path) -> None:
    lineage = ThreadLineageRepository(str(tmp_path / "s.db"))
    await lineage.record(2, 1, "AB")
    await lineage.record(3, 2, "AB")
    await policy.choose("t1", True, "me")
    assert facts(await policy.for_thread(2)) == (True, SOURCE_PARENT, None)
    assert facts(await policy.for_thread(3)) == (True, SOURCE_PARENT, None)
    await policy.set_scope("Acme", True, "me")
    await policy.choose("t1", False, "me")
    assert facts(await policy.for_thread(3)) == (False, SOURCE_PARENT, None)
    # The child's own place still turns it on.
    assert (await policy.for_thread(3, working_dir="/w/acme")).on


async def test_parents_in_a_circle_end(policy, tmp_path) -> None:
    lineage = ThreadLineageRepository(str(tmp_path / "s.db"))
    await lineage.record(2, 1, "AB")
    await lineage.record(1, 2, "AB")
    assert not (await policy.for_thread(1)).on


async def test_text_from_a_protected_conversation_turns_the_receiver_on(policy) -> None:
    await policy.choose("t1", True, "me")
    await policy.choose("t2", False, "me")
    await policy.carry(3, 2)
    assert not (await policy.for_thread(2)).on
    await policy.carry(1, 2)
    assert facts(await policy.for_thread(2)) == (True, "relay", None)


async def test_a_resumed_or_forked_session_stays_on(policy, tmp_path) -> None:
    db = str(tmp_path / "s.db")
    await policy.choose("t1", True, "me")
    await policy.start_turn(1, session_id="s1")
    assert facts(await policy.for_thread(9, session_id="s1")) == (True, "session", None)
    # Turned on, and forked before another turn ran.
    await add_session(db, 4, "s4")
    await policy.choose("t4", True, "me")
    await add_session(db, 5, "s4")
    assert facts(await policy.for_thread(5)) == (True, "session", None)


async def test_a_large_family_is_looked_at_once(policy, tmp_path, monkeypatch) -> None:
    """Each fork led to all the others again: eight of them took thousands of decisions."""
    db = str(tmp_path / "s.db")
    for thread in range(1, 10):
        await add_session(db, thread, "shared")
    read: list[int | None] = []
    session = policy._session

    async def counted(thread_id):
        read.append(thread_id)
        return await session(thread_id)

    monkeypatch.setattr(policy, "_session", counted)
    assert not (await policy.for_thread(1)).on
    assert sorted(read) == list(range(1, 10))
    # The far end of the family is still seen.
    await ThreadLineageRepository(db).record(9, 20, "AB")
    await policy.choose("t20", True, "me")
    assert (await policy.for_thread(1)).on


async def test_a_folder_is_guessed_only_when_it_can_matter(policy, tmp_path, monkeypatch) -> None:
    db = str(tmp_path / "s.db")
    lineage = ThreadLineageRepository(db)
    for thread in (2, 3, 4):
        await lineage.record(thread, thread - 1, "AB")
        await add_session(db, thread, f"s{thread}", "/w/home")
    asked: list[str] = []

    async def guess(folder: str) -> str | None:
        asked.append(folder)
        return "Home"

    monkeypatch.setattr(policy, "_guess", guess)
    assert not (await policy.for_thread(4)).on
    assert asked == []
    await policy.set_scope("Acme", True, "me")
    assert not (await policy.for_thread(4)).on
    assert asked == ["/w/home"]


@pytest.mark.parametrize("seed", range(4))
async def test_no_protected_relative_is_missed(policy, monkeypatch, seed) -> None:
    """Random families with circles: whoever can reach a protected conversation is On.

    Only a person's Off stands in between, because it was decided for that conversation.
    """
    rng = random.Random(seed)
    for _ in range(150):
        threads = range(1, rng.randint(3, 8))
        sessions = {t: rng.choice(["a", "b", None]) for t in threads}
        parents = {t: rng.sample(list(threads), rng.randint(0, 2)) for t in threads}
        chosen = {t: rng.random() < 0.5 for t in threads if rng.random() < 0.3}
        items = {f"t{t}": ItemValue(on, "person") for t, on in chosen.items()}

        async def session(thread_id, sessions=sessions):
            return sessions[thread_id], None

        async def owners(session_id, sessions=sessions):
            return [f"t{t}" for t, held in sessions.items() if held == session_id]

        async def row(_item_id, thread_id, parents=parents):
            return Placement(), [f"t{p}" for p in parents[thread_id]]

        monkeypatch.setattr(policy, "_state", _State(False, "protect", {}, items))
        monkeypatch.setattr(policy, "_session", session)
        monkeypatch.setattr(policy, "_session_owners", owners)
        monkeypatch.setattr(policy, "_row", row)
        for start in threads:
            waiting, met = [start], {start}
            while waiting:
                at = waiting.pop()
                if at in chosen:
                    continue
                forks = [t for t in threads if sessions[at] and sessions[t] == sessions[at]]
                near = set(forks + parents[at]) - met
                met |= near
                waiting.extend(near)
            expected = any(chosen.get(t, False) for t in met)
            assert (await policy.for_thread(start)).on == expected


# -- the alias table ------------------------------------------------------------------


async def test_the_table_is_fixed_at_the_first_anonymized_turn(policy, tmp_path) -> None:
    work = WorkItemRepository(str(tmp_path / "s.db"))
    await policy.set_scope("Acme", True, "me")
    pin = {"workspace_path": "Acme/Site", "workspace_source": "pinned"}
    await work.update("t1", pin)
    assert (await policy.start_turn(1)).namespace == "Acme/Site"
    await work.update("t1", {**pin, "workspace_path": "Home"})
    assert (await policy.start_turn(1)).namespace == "Acme/Site"
    # Off and on again still restores the aliases used before.
    await policy.choose("t1", False, "me")
    await policy.start_turn(1)
    await policy.choose("t1", True, "me")
    assert (await policy.start_turn(1)).namespace == "Acme/Site"


async def test_customers_do_not_share_a_table_through_a_common_context(policy) -> None:
    await policy.set_scope("Clients", True, "me")
    names = {
        (await policy.for_thread(1, placement=Placement(p, "pinned"))).namespace
        for p in ("Clients/Acme", "Clients/Globex")
    }
    assert names == {"Clients/Acme", "Clients/Globex"}


async def test_a_conversation_without_an_entry_has_its_own_table(policy) -> None:
    await policy.choose("t1", True, "me")
    await policy.choose("t2", True, "me")
    assert (await policy.start_turn(1)).namespace == "t1"
    assert (await policy.start_turn(2)).namespace == "t2"


async def test_children_and_forks_use_the_table_their_text_uses(policy, tmp_path) -> None:
    db = str(tmp_path / "s.db")
    await policy.choose("t1", True, "me")
    await policy.start_turn(1, session_id="s1")
    await policy.carry(1, 2, SOURCE_PARENT)
    assert (await policy.start_turn(2, working_dir="/w/acme")).namespace == "t1"
    await ThreadLineageRepository(db).record(3, 1, "AB")
    assert (await policy.start_turn(3)).namespace == "t1"
    assert (await policy.start_turn(4, session_id="s1")).namespace == "t1"
    # A person's own choice for the child does not change the table either.
    await ThreadLineageRepository(db).record(5, 1, "AB")
    await policy.choose("t5", True, "me")
    assert (await policy.start_turn(5)).namespace == "t1"
    # A message from elsewhere arrives with real names: the receiver keeps its own table.
    await policy.carry(1, 6)
    assert (await policy.start_turn(6)).namespace == "t6"


async def test_a_task_keeps_its_value(policy) -> None:
    await policy.set_task("nightly", True)
    assert await policy.task_on("nightly")
    await policy.protect(1, SOURCE_TASK)
    assert facts(await policy.for_thread(1)) == (True, "task", None)
    await policy.set_task("nightly", False)
    assert not await policy.task_on("nightly")


# -- the relay's own model calls ------------------------------------------------------


async def test_a_call_nobody_decided_for_is_on_while_the_mode_is_in_use(policy) -> None:
    await policy.set_scope("Acme", True, "me")
    assert (await own_call()).on
    with deciding(OwnCall(False)):
        assert not (await own_call()).on
        with undecided():
            assert (await own_call()).on
        assert not (await own_call()).on


async def test_a_list_that_names_a_protected_context_is_protected(policy) -> None:
    await policy.set_scope("Acme", True, "me")
    await policy.choose("t1", False, "me")
    async with deciding_for({"id": "t1"}):
        assert not (await own_call()).on
    async with deciding_for({"id": "t1"}, entries=["Home", "Acme/Site"]):
        assert (await own_call()).on


async def test_protected_conversations_are_hidden_from_the_others(policy) -> None:
    await policy.choose("t1", True, "me")
    await policy.choose("t2", True, "me")
    assert await hidden_from(3) == {1, 2}
    assert await hidden_from(1) == frozenset()


async def test_a_choice_made_while_the_choices_are_read_is_not_lost(policy, monkeypatch) -> None:
    read, reading, go = policy.repo.scopes, asyncio.Event(), asyncio.Event()

    async def slow():
        found = await read()
        reading.set()
        await go.wait()
        return found

    monkeypatch.setattr(policy.repo, "scopes", slow)
    first = asyncio.create_task(policy.state())
    await reading.wait()
    change = asyncio.create_task(policy.set_scope("Acme", True, "me"))
    await asyncio.sleep(0.05)
    go.set()
    await asyncio.gather(first, change)
    assert (await policy.for_path("Acme")).on


async def test_a_title_asked_for_before_the_first_turn_knows_the_folder(policy) -> None:
    await policy.set_scope("Acme", True, "me")
    await policy.set_unplaced("default")
    async with deciding_for_thread(1, "/w/acme"):
        assert (await own_call()).on
    async with deciding_for_thread(1, "/w/home"):
        assert not (await own_call()).on


def _note(root: Path, project: str, folder: Path) -> Path:
    entry = root / "02_Contexts" / "work" / project
    entry.mkdir(parents=True, exist_ok=True)
    (entry / "status.md").write_text("# Status\n")
    overview = entry / "overview.md"
    overview.write_text(f"# Overview\n\n- repository: `{folder}`\n")
    return overview


async def test_guessing_an_entry_reads_the_notes_once(tmp_path, monkeypatch) -> None:
    """Reading every note on every turn and Console poll used up a whole CPU core (#2634)."""
    notes, code, other = tmp_path / "notes", tmp_path / "code", tmp_path / "other"
    code.mkdir()
    other.mkdir()
    _note(notes, "one", code)
    overview = _note(notes, "two", tmp_path / "missing")
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(notes))
    parsed: list[str] = []
    real = Workspace.entry
    monkeypatch.setattr(
        Workspace, "entry", lambda self, path: parsed.append(path) or real(self, path)
    )
    guess = workspace_guess()

    assert await asyncio.gather(*(guess(str(code)) for _ in range(8))) == ["work/one"] * 8
    first = len(parsed)
    assert await guess(str(code)) == "work/one"
    assert len(parsed) == first
    # One pass over the notes, not one per call: each entry and its overview.
    assert first == 4

    # An edited note counts at once.
    assert await guess(str(other)) is None
    overview.write_text(f"# Overview\n\n- repository: `{other}`\n")
    assert await guess(str(other)) == "work/two"


async def test_a_workspace_set_up_or_moved_later_is_used(tmp_path, monkeypatch) -> None:
    code = tmp_path / "code"
    code.mkdir()
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path / "a"))
    guess = workspace_guess()
    assert await guess(str(code)) is None
    _note(tmp_path / "a", "first", code)
    assert await guess(str(code)) == "work/first"
    _note(tmp_path / "b", "second", code)
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path / "b"))
    assert await guess(str(code)) == "work/second"
