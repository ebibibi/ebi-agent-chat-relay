"""Private job files: what is accepted, what is refused, and what then stays in force (#2847)."""

from __future__ import annotations

import os
from datetime import date

import pytest

from claude_discord import file_trust
from claude_discord.jobs import definitions
from claude_discord.jobs.definitions import DefinitionError, load, parse
from claude_discord.jobs.timing import LAST_DAY

posix = pytest.mark.skipif(os.name != "posix", reason="needs POSIX permissions")

FULL = """
[jobs.nightly_report]
name = "Nightly report"
command = ["bash", "-c", "./report.sh"]
working_dir = "/srv/example"
timeout_seconds = 600
retries = 1
notify_on = "all"
concurrency_group = "reports"
group = "Reports"
enabled = false
pass_env = ["REPORT_WEBHOOK"]
uses_ai = true

[[jobs.nightly_report.schedules]]
id = "nightly"
time = "21:30"
days = ["mon", "wed", "1st", "last"]
every_days = 3
from = 2027-01-01
until = 2027-12-31
jitter_minutes = 10
max_delay_minutes = 60
on_startup = false

[[jobs.nightly_report.schedules]]
every_minutes = 10
"""


def job(job_id: str, extra: str = "", command: str = '["true"]') -> str:
    return f"[jobs.{job_id}]\ncommand = {command}\n{extra}\n"


@pytest.fixture
def folder(tmp_path):
    made = tmp_path / "jobs.d"
    made.mkdir(mode=0o700)
    return made


def put(folder, name, text, mode=0o600):
    path = folder / name
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


@posix  # "/srv/example" is no absolute path on Windows
def test_every_setting():
    spec = parse(FULL, "a.toml")["nightly_report"]
    assert spec.command == ("bash", "-c", "./report.sh")
    assert (spec.name, spec.group, spec.concurrency_group) == (
        "Nightly report",
        "Reports",
        "reports",
    )
    assert (spec.timeout_seconds, spec.retries, spec.notify_on) == (600, 1, "all")
    nightly, often = spec.schedules
    assert (nightly.time, nightly.weekdays, nightly.month_days) == (
        (21, 30),
        (0, 2),
        (LAST_DAY, 1),
    )
    assert (nightly.first, nightly.last) == (date(2027, 1, 1), date(2027, 12, 31))
    assert (nightly.every_days, nightly.jitter_minutes) == (3, 10)
    assert (often.id, often.every_minutes) == ("schedule-2", 10)
    assert (nightly.max_delay_minutes, often.max_delay_minutes) == (60, None)
    assert (spec.enabled, spec.pass_env) == (False, ("REPORT_WEBHOOK",))
    assert spec.uses_ai
    assert "report.sh" not in repr(spec)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("jobs = 1", "[jobs.<id>]"),
        ("[jobs", "not valid TOML"),
        ("[other]", "unknown setting other"),
        ("[jobs.Upper]\ncommand=['x']", "an id has"),
        ("[jobs.x]", "command must be a list"),
        ("[jobs.x]\ncommand='echo hello'", "command must be a list"),
        ("[jobs.x]\ncommand=[]", "command must be a list"),
        ("[jobs.x]\ncommand=['']", "command must be a list"),
        ("[jobs.x]\ncommand=['a', 1]", "command must be a list"),
        (job("x", "env = {A='1'}"), "unknown setting env"),
        (job("x", "working_dir = 'relative'"), "absolute path"),
        (job("x", "timeout_seconds = 0"), "timeout_seconds"),
        (job("x", "timeout_seconds = true"), "timeout_seconds"),
        (job("x", "retries = 6"), "retries"),
        (job("x", "notify_on = 'never'"), "notify_on"),
        (job("x", "enabled = 1"), "enabled"),
        (job("x", "pass_env = 'NAME'"), "pass_env"),
        (job("x", "uses_ai = 'claude'"), "uses_ai"),
        (job("x", "pass_env = ['NAME=echo hello']"), "without values"),
        (job("x", "[[jobs.x.schedules]]\ntime='09:00'\nmax_delay_minutes=0"), "max_delay"),
        (job("x", "name = ''"), "name must be text"),
        (job("x", "schedules = 'daily'"), "[[jobs.<id>.schedules]]"),
        (job("x", "[[jobs.x.schedule]]\ntime='09:00'"), "unknown setting schedule"),
        (job("x", "[[jobs.x.schedules]]"), "needs time"),
        (job("x", "[[jobs.x.schedules]]\ntime = 09:00:00"), "in quotes"),
        (job("x", "[[jobs.x.schedules]]\ntime = '25:00'"), "HH:MM"),
        (job("x", "[[jobs.x.schedules]]\ntime = '09:00'\nevery_minutes = 5"), "not both"),
        (job("x", "[[jobs.x.schedules]]\nevery_minutes = 1441"), "every_minutes"),
        (job("x", "[[jobs.x.schedules]]\ntime = '09:00'\ndays = []"), "days must be a list"),
        (job("x", "[[jobs.x.schedules]]\ntime = '09:00'\ndays = ['2st']"), "'2st'"),
        (job("x", "[[jobs.x.schedules]]\ntime = '09:00'\ndays = ['32nd']"), "'32nd'"),
        (
            job("x", "[[jobs.x.schedules]]\ntime='09:00'\nfrom=2027-02-01\nuntil=2027-01-01"),
            "until is before from",
        ),
        (
            job(
                "x",
                "[[jobs.x.schedules]]\nid='a'\ntime='09:00'\n"
                "[[jobs.x.schedules]]\nid='a'\ntime='10:00'",
            ),
            "same id",
        ),
    ],
)
def test_a_mistake_is_named(text, message):
    with pytest.raises(DefinitionError) as caught:
        parse(text, "a.toml")
    assert message in str(caught.value)
    assert "echo hello" not in str(caught.value)


def test_no_folder_and_an_empty_one_mean_no_jobs(tmp_path, folder):
    for place in (tmp_path / "missing", folder):
        assert load(place, {}) == load(folder, {})
        assert not load(place, {}).problems


def test_a_broken_file_keeps_its_last_valid_jobs_and_touches_no_other(folder):
    put(folder, "a.toml", job("one"))
    put(folder, "b.toml", job("two"))
    first = load(folder, {})
    put(folder, "a.toml", job("one", "retries = 'many'"))
    put(folder, "b.toml", job("two") + job("three"))
    second = load(folder, first.texts)
    assert set(second.jobs) == {"one", "two", "three"}
    assert [(p.file, p.kept) for p in second.problems] == [("a.toml", True)]
    # Also at the next look, and after a restart that only has the stored text.
    assert load(folder, second.texts) == second
    put(folder, "a.toml", job("one", "retries = 2"))
    third = load(folder, second.texts)
    assert third.jobs["one"].retries == 2 and not third.problems


def test_a_file_that_was_never_valid_has_no_jobs(folder):
    put(folder, "a.toml", "[jobs.one")
    loaded = load(folder, {})
    assert not loaded.jobs and not loaded.problems[0].kept


def test_removing_a_file_removes_its_jobs(folder):
    path = put(folder, "a.toml", job("one"))
    put(folder, "b.toml", job("two"))
    before = load(folder, {})
    path.unlink()
    after = load(folder, before.texts)
    assert set(after.jobs) == {"two"} and not after.problems


def test_a_folder_that_disappears_is_reported(folder):
    path = put(folder, "a.toml", job("one"))
    before = load(folder, {})
    path.unlink()
    folder.rmdir()
    after = load(folder, before.texts)
    assert not after.jobs and "missing" in after.problems[0].message
    assert after.texts == before.texts


def test_a_job_defined_twice_stays_with_the_file_that_has_it(folder):
    put(folder, "m.toml", job("one") + job("other"))
    before = load(folder, {})
    put(folder, "a.toml", job("one", "retries = 5"))
    both = load(folder, before.texts)
    assert set(both.jobs) == {"one", "other"} and both.jobs["one"].retries == 0
    assert [(p.file, p.kept) for p in both.problems] == [("a.toml", False)]
    assert "already defined in m.toml" in both.problems[0].message
    # Moving a job: the copy counts as soon as the original is gone.
    put(folder, "m.toml", job("other"))
    moved = load(folder, both.texts)
    assert moved.jobs["one"].retries == 5 and not moved.problems


def test_taking_over_an_id_does_not_push_out_its_owner(folder):
    put(folder, "a.toml", job("first"))
    put(folder, "b.toml", job("second"))
    before = load(folder, {})
    put(folder, "a.toml", job("first") + job("second"))
    after = load(folder, before.texts)
    assert set(after.jobs) == {"first", "second"}
    assert after.jobs["second"].file == "b.toml"
    assert [(p.file, p.kept) for p in after.problems] == [("a.toml", True)]


def test_a_file_still_being_written_waits(folder):
    path = put(folder, "a.toml", job("one"))
    written = path.stat().st_mtime
    assert not load(folder, {}, now=written + 0.5, settle=2).jobs
    assert load(folder, {}, now=written + 3, settle=2).jobs


def test_hidden_and_other_files_are_not_read(folder):
    put(folder, ".#a.toml", "broken")
    put(folder, "a.toml.bak", "broken")
    assert not load(folder, {}).problems


@posix
@pytest.mark.parametrize("mode", [0o620, 0o602, 0o666])
def test_a_file_others_can_write_is_refused(folder, mode, monkeypatch):
    monkeypatch.setattr(definitions, "private_group", lambda _gid: False)
    put(folder, "a.toml", job("one"))
    before = load(folder, {})
    put(folder, "a.toml", job("one", "retries = 5"), mode)
    after = load(folder, before.texts)
    assert after.jobs["one"].retries == 0
    assert "chmod go-w" in after.problems[0].message


@posix
def test_a_folder_others_can_write_is_refused_as_a_whole(folder):
    put(folder, "a.toml", job("one"))
    before = load(folder, {})
    put(folder, "b.toml", job("two"))
    folder.chmod(0o777)
    after = load(folder, before.texts)
    assert set(after.jobs) == {"one"} and after.problems[0].kept
    assert not load(folder, {}).jobs


@posix
def test_a_parent_folder_others_can_write_is_refused(folder, tmp_path):
    put(folder, "a.toml", job("one"))
    tmp_path.chmod(0o777)
    try:
        assert not load(folder, {}).jobs
    finally:
        tmp_path.chmod(0o700)


@posix
def test_a_link_is_judged_by_where_it_leads(folder, tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    target = put(shared, "real.toml", job("one"))
    (folder / "a.toml").symlink_to(target)
    assert set(load(folder, {}).jobs) == {"one"}
    shared.chmod(0o777)
    assert not load(folder, {}).jobs


@posix
def test_a_pipe_does_not_hold_up_the_engine(folder):
    os.mkfifo(folder / "a.toml", 0o600)
    assert "regular file" in load(folder, {}).problems[0].message


@posix
def test_the_users_own_group_may_write(folder, monkeypatch):
    monkeypatch.setattr(definitions, "private_group", lambda _gid: True)
    put(folder, "a.toml", job("one"), 0o664)
    folder.chmod(0o775)
    assert set(load(folder, {}).jobs) == {"one"}
    folder.chmod(0o777)
    assert not load(folder, {}).jobs


@posix
def test_a_group_is_private_only_when_nobody_else_is_in_it(monkeypatch):
    import grp
    import pwd
    from types import SimpleNamespace as Entry

    me = Entry(pw_name="alice", pw_uid=os.geteuid(), pw_gid=4242)
    accounts, members, name = [me], [], "alice"
    monkeypatch.setattr(pwd, "getpwuid", lambda _uid: me)
    monkeypatch.setattr(pwd, "getpwall", lambda: accounts)
    monkeypatch.setattr(grp, "getgrgid", lambda _gid: Entry(gr_name=name, gr_mem=members))
    assert file_trust.private_group(4242)
    assert not file_trust.private_group(100)
    members.append("bob")
    assert not file_trust.private_group(4242)
    members.clear()
    accounts.append(Entry(pw_name="bob", pw_uid=1, pw_gid=4242))
    assert not file_trust.private_group(4242)
    accounts.pop()
    name = "users"
    assert not file_trust.private_group(4242)
