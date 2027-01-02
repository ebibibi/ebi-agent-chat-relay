"""The optional Workspace view reads and updates the original Markdown tasks."""

from __future__ import annotations

import itertools
import re
from datetime import date, datetime
from pathlib import Path

import pytest

from claude_discord.console.workspace import (
    Workspace,
    WorkspaceConflictError,
    WorkspaceError,
    due_on,
    with_due,
)


@pytest.fixture
def notes(tmp_path: Path) -> Path:
    root = tmp_path / "notes"
    ctx = root / "02_Contexts" / "Work" / "Client"
    ctx.mkdir(parents=True)
    (ctx / "AGENTS.md").write_text("# Client\n", encoding="utf-8")
    (ctx / "single-actions.md").write_text("# Tasks\n- [ ] Call back\n", encoding="utf-8")
    project = ctx / "Website"
    project.mkdir()
    (project / "status.md").write_text(
        "---\nupdated: 2026-01-01\n---\n# Website\n最終更新: 2026-01-01\n"
        "## 現在地\nReady\n## 次のアクション\n- [ ] 🤖 Ship it #auto\n"
        "- [x] Old task\n```md\n- [ ] Example only\n```\n"
        "## 連絡待ち\n- Client / Feedback\n",
        encoding="utf-8",
    )
    (project / "overview.md").write_text("# Website overview\n", encoding="utf-8")
    return root


def test_no_explicit_configuration_does_not_guess_a_vault(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
    (tmp_path / "claude-notes" / "02_Contexts").mkdir(parents=True)
    assert Workspace.discover().snapshot() == {"available": False, "entries": []}


def test_shared_configuration_and_environment_override(notes, tmp_path, monkeypatch):
    config = tmp_path / ".config" / "ebi-workspace"
    config.mkdir(parents=True)
    (config / "notes-folder").write_text(str(notes), encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config.parent))
    assert Workspace.discover().root == notes
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path / "missing"))
    assert not Workspace.discover().snapshot()["available"]


def test_nested_context_and_project_tasks_exclude_examples_archives_and_symlinks(notes):
    archived = notes / "02_Contexts" / "_archive" / "Old"
    archived.mkdir(parents=True)
    (archived / "status.md").write_text("## 次のアクション\n- [ ] Old\n")
    (notes / "02_Contexts" / "Alias").symlink_to(
        notes / "02_Contexts" / "Work", target_is_directory=True
    )
    data = Workspace(notes).snapshot()
    entries = {e["path"]: e for e in data["entries"]}
    assert set(entries) == {"Work/Client", "Work/Client/Website"}
    project = entries["Work/Client/Website"]
    assert project["context"] == "Work/Client"
    assert project["kind"] == "project"
    assert [t["text"] for t in project["tasks"]] == ["🤖 Ship it #auto", "Old task"]
    assert project["tasks"][1]["done"] is True
    assert entries["Work/Client"]["tasks"][0]["text"] == "Call back"


def test_task_completion_edits_only_original_task_and_records_change(notes):
    ws = Workspace(notes)
    entry = next(e for e in ws.snapshot()["entries"] if e["kind"] == "project")
    task = entry["tasks"][0]
    ws.update_task(entry["path"], task["line"], entry["revision"], done=True)
    content = (notes / "02_Contexts" / entry["path"] / "status.md").read_text()
    assert "- [x] 🤖 Ship it #auto" in content
    assert "## 連絡待ち\n- Client / Feedback" in content
    assert "- [ ] Example only" in content
    assert (notes / "02_Contexts" / entry["path"] / "log.md").exists()
    assert list((notes / "01_Daily").glob("*.md"))
    with pytest.raises(WorkspaceConflictError):
        ws.update_task(entry["path"], task["line"], entry["revision"], text="Stale edit")
    assert "Stale edit" not in (notes / "02_Contexts" / entry["path"] / "status.md").read_text()


def test_add_and_rename_task_in_context(notes):
    ws = Workspace(notes)
    entry = ws.entry("Work/Client")
    ws.add_task(entry["path"], "Read feedback", entry["revision"])
    entry = ws.entry("Work/Client")
    task = entry["tasks"][-1]
    ws.update_task(entry["path"], task["line"], entry["revision"], text="Review feedback")
    assert ws.entry("Work/Client")["tasks"][-1]["text"] == "Review feedback"


@pytest.mark.parametrize(
    "path", ["../outside", "/tmp", "Work/../Client", "Work\\Client", "Work/Client/overview.md"]
)
def test_paths_cannot_escape_or_target_arbitrary_files(notes, path):
    with pytest.raises(WorkspaceError):
        Workspace(notes).entry(path)


def test_symlinked_task_file_is_not_read_or_written(notes, tmp_path):
    source = notes / "02_Contexts" / "Work/Client/single-actions.md"
    source.unlink()
    secret = tmp_path / "outside.md"
    secret.write_text("- [ ] Outside")
    source.symlink_to(secret)
    with pytest.raises(WorkspaceError):
        Workspace(notes).entry("Work/Client")
    assert secret.read_text() == "- [ ] Outside"


def test_stale_and_non_task_line_updates_are_rejected(notes):
    ws = Workspace(notes)
    entry = ws.entry("Work/Client")
    with pytest.raises(WorkspaceError):
        ws.update_task(entry["path"], 1, entry["revision"], done=True)
    with pytest.raises(WorkspaceError):
        ws.update_task(entry["path"], 2, entry["revision"], text="Text\n- [ ] Injected")
    with pytest.raises(WorkspaceError):
        ws.update_task(entry["path"], 2, entry["revision"], done="yes")


def test_binding_follows_working_directory_or_parent_and_disambiguates_names(notes):
    ws = Workspace(notes)
    items = [
        {"id": "a", "working_dir": str(notes / "02_Contexts/Work/Client/Website")},
        {"id": "b", "parent_id": "a"},
        {"id": "c", "project": "Website"},
        {"id": "d", "title": "Unrelated"},
    ]
    bound = ws.bind_items(items)
    assert [i.get("workspace_path") for i in bound] == [
        "Work/Client/Website",
        "Work/Client/Website",
        "Work/Client/Website",
        None,
    ]
    assert "workspace_path" not in items[0]
    prompt = ws.prompt("Work/Client/Website", "Continue the task")
    assert "Continue the task" in prompt
    assert str(notes / "02_Contexts/Work/Client/Website/status.md") in prompt
    assert "AGENTS.md" in prompt and "log.md" in prompt
    assert prompt == f"Continue the task\n\n{ws.brief('Work/Client/Website')}"


def test_daily_symlink_is_rejected_before_task_write(notes, tmp_path):
    from datetime import datetime

    ws = Workspace(notes)
    entry = ws.entry("Work/Client")
    daily = notes / "01_Daily"
    daily.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("Do not touch")
    (daily / f"{datetime.now().astimezone():%Y-%m-%d}.md").symlink_to(outside)
    with pytest.raises(WorkspaceError):
        ws.update_task(entry["path"], entry["tasks"][0]["line"], entry["revision"], done=True)
    assert ws.entry(entry["path"])["revision"] == entry["revision"]
    assert outside.read_text() == "Do not touch"


def test_binding_uses_explicit_repository_location_in_project_overview(notes, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    overview = notes / "02_Contexts/Work/Client/Website/overview.md"
    overview.write_text(f"# Website\n- リポジトリ: `{repo}`\n")
    items = [
        {"id": "code", "working_dir": str(repo / "src")},
        {"id": "other", "working_dir": str(tmp_path)},
    ]
    bound = Workspace(notes).bind_items(items)
    assert bound[0]["workspace_path"] == "Work/Client/Website"
    assert bound[1]["workspace_path"] is None


def test_update_rechecks_revision_after_reading_task_content(notes, monkeypatch):
    import claude_discord.console.workspace as module

    ws = Workspace(notes)
    entry = ws.entry("Work/Client")
    read = module._read
    reads = 0

    def changed_after_entry(file):
        nonlocal reads
        if file.name == "single-actions.md":
            reads += 1
            if reads == 2:
                file.write_text("# Replaced externally\n")
        return read(file)

    monkeypatch.setattr(module, "_read", changed_after_entry)
    with pytest.raises(WorkspaceConflictError):
        ws.update_task(entry["path"], entry["tasks"][0]["line"], entry["revision"], done=True)


def test_binding_resolves_each_working_directory_once(notes, monkeypatch):
    """The board binds every item on each poll; resolving per item per entry made it slow."""
    (notes / "02_Contexts/Work/Client/Website/src").mkdir()
    cwd = str(notes / "02_Contexts/Work/Client/Website/src")
    items = [{"id": str(n), "working_dir": cwd} for n in range(20)]
    real_resolve = Path.resolve
    calls = []

    def counting_resolve(self, *args, **kwargs):
        if str(self) == cwd:
            calls.append(self)
        return real_resolve(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", counting_resolve)
    bound = Workspace(notes).bind_items(items)
    assert {i["workspace_path"] for i in bound} == {"Work/Client/Website"}
    assert len(calls) == 1


def test_a_guessed_binding_is_marked_and_an_explicit_one_is_not(notes):
    items = [
        {"id": "a", "working_dir": str(notes / "02_Contexts/Work/Client/Website")},
        {"id": "b", "workspace_path": "Work/Client"},
        {"id": "c", "title": "Unrelated"},
    ]
    bound = Workspace(notes).bind_items(items)
    assert [i.get("workspace_by") for i in bound] == ["auto", None, None]


def test_records_give_tasks_and_when_the_records_last_changed(notes):
    import os

    ws = Workspace(notes)
    entries = ws.snapshot()["entries"]
    project = notes / "02_Contexts/Work/Client/Website"
    os.utime(project / "status.md", (1_700_000_000, 1_700_000_000))
    (project / "log.md").write_text("# log\n", encoding="utf-8")
    os.utime(project / "log.md", (1_800_000_000, 1_800_000_000))
    records = ws.records(entries)
    website = records["Work/Client/Website"]
    assert [t["text"] for t in website["tasks"]] == ["🤖 Ship it #auto", "Old task"]
    # The newer of the task file and the log: either one means the work was recorded.
    assert website["updated_at"] == "2027-01-15T08:00:00Z"
    assert records["Work/Client"]["updated_at"] is not None
    assert ws.bind_items([{"id": "x"}], entries)[0]["workspace_path"] is None


def test_finish_checks_one_exact_open_task_and_records_it(notes):
    workspace = Workspace(notes)
    result = workspace.finish("Work/Client", ["Call back"], "Call back", done=True)
    assert result == {"path": "Work/Client", "task": "Call back", "changed": True}
    assert workspace.entry("Work/Client")["tasks"][0]["done"] is True
    assert "タスク完了: Call back" in (notes / "02_Contexts/Work/Client/log.md").read_text("utf-8")
    again = workspace.finish("Work/Client", ["Call back"], "Call back", done=True)
    assert again == {"path": "Work/Client", "task": "Call back", "changed": False}


def test_finish_without_a_task_leaves_the_task_file_alone(notes):
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    status.write_text(
        "---\nstatus: active\nupdated: 2020-01-01\n---\n"
        "# Website\n最終更新: 2020-01-01（reason）\n- [ ] Ship it\n",
        encoding="utf-8",
    )
    before = status.read_bytes()
    workspace = Workspace(notes)
    result = workspace.finish("Work/Client/Website", ["Chat"], "Chat", done=True)
    assert result == {"path": "Work/Client/Website", "task": None, "changed": True}
    assert status.read_bytes() == before
    log = (notes / "02_Contexts/Work/Client/Website/log.md").read_text("utf-8")
    assert "会話完了: Chat" in log
    daily = list((notes / "01_Daily").glob("*.md"))
    assert any("Work/Client/Website/log.md" in note.read_text("utf-8") for note in daily)


def test_checking_off_a_task_keeps_the_dates_of_older_last_updated_lines(notes):
    status = notes / "02_Contexts/Work/Client/Website/status.md"
    status.write_text(
        "---\nupdated: 2020-02-02\n---\n# Website\n"
        "最終更新: 2020-02-02（second）\n最終更新: 2020-01-01（first）\n"
        "## 次のアクション\n- [ ] Ship it\n",
        encoding="utf-8",
    )
    workspace = Workspace(notes)
    workspace.finish("Work/Client/Website", ["Ship it"], "Ship it", done=True)
    today = datetime.now().astimezone().date().isoformat()
    text = status.read_text("utf-8")
    assert "- [x] Ship it" in text and f"updated: {today}\n" in text
    assert f"最終更新: {today}（second）\n最終更新: 2020-01-01（first）\n" in text


def test_finish_ignores_ambiguous_tasks(notes):
    actions = notes / "02_Contexts/Work/Client/single-actions.md"
    actions.write_text("# Tasks\n- [ ] Call back\n- [ ] Call back\n", encoding="utf-8")
    workspace = Workspace(notes)
    result = workspace.finish("Work/Client", ["Call back"], "Call back", done=True)
    assert result["task"] is None
    assert [t["done"] for t in workspace.entry("Work/Client")["tasks"]] == [False, False]


def test_plain_next_action_bullets_are_tasks_and_get_checked_off(notes):
    status = notes / "02_Contexts" / "Work" / "Client" / "Website" / "status.md"
    status.write_text(
        "# Website\n## 次のアクション\n- Plain step\n1. Numbered step\n- [ ] Boxed\n"
        "## 連絡待ち\n- Client / Feedback\n",
        encoding="utf-8",
    )
    actions = notes / "02_Contexts" / "Work" / "Client" / "single-actions.md"
    actions.write_text("- Not a task here\n- [ ] Call back\n", encoding="utf-8")
    workspace = Workspace(notes)
    entry = workspace.entry("Work/Client/Website")
    assert [(t["text"], t.get("checkbox", True)) for t in entry["tasks"]] == [
        ("Plain step", False),
        ("Numbered step", False),
        ("Boxed", True),
    ]
    assert [t["text"] for t in workspace.entry("Work/Client")["tasks"]] == ["Call back"]
    workspace.update_task("Work/Client/Website", 4, entry["revision"], done=True)
    entry = workspace.entry("Work/Client/Website")
    workspace.update_task("Work/Client/Website", 5, entry["revision"], text="Renamed")
    lines = status.read_text(encoding="utf-8").splitlines()
    assert lines[2:5] == ["- Plain step", "1. [x] Numbered step", "- [ ] Renamed"]


def test_finish_checks_off_a_plain_next_action(notes):
    status = notes / "02_Contexts" / "Work" / "Client" / "Website" / "status.md"
    status.write_text("# Website\n## 次のアクション\n- Ship it\n", encoding="utf-8")
    Workspace(notes).finish("Work/Client/Website", ["Ship it"], "Ship it", done=True)
    assert "- [x] Ship it" in status.read_text(encoding="utf-8")


def test_guesses_carry_a_reason_and_a_person_saying_none_stops_them(notes):
    workspace = Workspace(notes)
    project_dir = str(notes / "02_Contexts" / "Work" / "Client" / "Website")
    bound = workspace.bind_items(
        [
            {"id": "a", "working_dir": project_dir},
            {"id": "b", "project": "Website"},
            {"id": "c", "parent_id": "a"},
            {"id": "d", "working_dir": project_dir, "workspace_source": "pinned"},
            {
                "id": "e",
                "workspace_path": "Work/Client",
                "workspace_source": "recorded",
                "workspace_reason": "record:log.md",
            },
        ]
    )
    got = {
        i["id"]: (i.get("workspace_path"), i.get("workspace_source"), i.get("workspace_reason"))
        for i in bound
    }
    assert got == {
        "a": ("Work/Client/Website", "heuristic", "cwd"),
        "b": ("Work/Client/Website", "heuristic", "project"),
        "c": ("Work/Client/Website", "heuristic", "parent"),
        "d": (None, "pinned", None),
        "e": ("Work/Client", "recorded", "record:log.md"),
    }


def test_context_reads_current_state_waiting_and_the_latest_log(notes):
    project = notes / "02_Contexts" / "Work" / "Client" / "Website"
    (project / "log.md").write_text(
        "# Log\n" + "".join(f"## 2026-10-{d:02d}\n- " + "x" * 400 + "\n" for d in range(1, 9)),
        encoding="utf-8",
    )
    context = Workspace(notes).context("Work/Client/Website")
    assert context["current"] == "Ready"
    assert context["waiting"] == ["Client / Feedback"]
    assert context["tasks"][0]["text"] == "🤖 Ship it #auto"
    assert context["log"].startswith("## 2026-10-") and context["log"].endswith("x")
    assert "2026-10-08" in context["log"] and "2026-10-01" not in context["log"]
    client = Workspace(notes).context("Work/Client")
    assert (client["kind"], client["current"], client["waiting"]) == ("context", "", [])


# --- Deadlines are written where goodmorning reads them --------------------------------

_MILESTONE_STATUS = (
    "# Website\n最終更新: 2026-01-01\n## 次のアクション\n- [ ] 🧑 Review the video\n"
    "## マイルストーン\n\n| マイルストーン | 目標日 | 状態 |\n|---|---|---|\n"
    "| Done one | 2026-10-01 | ✅ |\n| Receive the check | 2026-11-16 | 🟡 waiting |\n"
    "| Next 1on1 | 2026-11-17 | ⬜ |\n## 連絡待ち\nなし\n"
)


def test_project_entries_list_their_open_dated_milestones(notes):
    status = notes / "02_Contexts" / "Work" / "Client" / "Website" / "status.md"
    status.write_text(_MILESTONE_STATUS, encoding="utf-8")
    milestones = Workspace(notes).entry("Work/Client/Website")["milestones"]
    assert milestones == [
        {"line": 10, "name": "Receive the check", "date": "2026-11-16"},
        {"line": 11, "name": "Next 1on1", "date": "2026-11-17"},
    ]
    assert Workspace(notes).entry("Work/Client")["milestones"] == []


def test_set_due_moves_the_milestone_date_and_leaves_the_task_alone(notes):
    status = notes / "02_Contexts" / "Work" / "Client" / "Website" / "status.md"
    status.write_text(_MILESTONE_STATUS, encoding="utf-8")
    workspace = Workspace(notes)
    entry = workspace.entry("Work/Client/Website")
    workspace.set_due("Work/Client/Website", entry["revision"], "2026-11-30", milestone_line=10)
    text = status.read_text(encoding="utf-8")
    assert "| Receive the check | 2026-11-30 | 🟡 waiting |" in text
    assert "- [ ] 🧑 Review the video\n" in text
    assert "📅" not in text
    log = (status.parent / "log.md").read_text(encoding="utf-8")
    assert "期限変更: Receive the check 2026-11-16 → 2026-11-30" in log


@pytest.mark.parametrize("line", [9, 4, 999, True, "10"])
def test_set_due_rejects_a_line_that_is_not_an_open_milestone(notes, line):
    status = notes / "02_Contexts" / "Work" / "Client" / "Website" / "status.md"
    status.write_text(_MILESTONE_STATUS, encoding="utf-8")
    workspace = Workspace(notes)
    revision = workspace.entry("Work/Client/Website")["revision"]
    with pytest.raises(WorkspaceError):
        workspace.set_due("Work/Client/Website", revision, "2026-11-30", milestone_line=line)
    assert status.read_text(encoding="utf-8") == _MILESTONE_STATUS


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Call back", "Call back 📅2026-11-30"),
        ("[P2] Call back 📅2026-10-17", "[P2] Call back 📅2026-11-30"),
        ("Call back 📅 2026-10-17 🔁毎週", "Call back 📅2026-11-30 🔁毎週"),
        ("Call back 🔁毎週", "Call back 📅2026-11-30 🔁毎週"),
        ("Call back 期限: 2026-10-17", "Call back 📅2026-11-30"),
        ("Call back（期限: **4/10**）", "Call back（📅2026-11-30）"),
        ("Call back 期限：10/17 📅2026-10-20", "Call back 📅2026-11-30"),
        ("Call back 📅2026-10-17 then 期限: 10/18 too", "Call back 📅2026-11-30 then too"),
    ],
)
def test_with_due_leaves_exactly_one_deadline_in_any_notation(before, after):
    assert with_due(before, "2026-11-30") == after
    assert len(re.findall(r"📅|期限", with_due(before, "2026-11-30"))) == 1


def test_due_on_reads_the_notations_goodmorning_reads():
    today = date(2026, 11, 23)
    assert due_on("x 📅2026-12-01", today) == date(2026, 12, 1)
    assert due_on("x 期限: **2026-12-02**", today) == date(2026, 12, 2)
    assert due_on("x 期限: 12/3", today) == date(2026, 12, 3)
    assert due_on("x 期限: 1/5", today) == date(2027, 1, 5)  # far past means next year
    assert due_on("x 期限: 13/40", today) is None
    assert due_on("no date", today) is None


@pytest.mark.parametrize(
    ("today", "text", "expected"),
    [
        (date(2027, 1, 1), "12/30", date(2026, 12, 30)),  # two days late, not a year ahead
        (date(2027, 1, 1), "1/5", date(2027, 1, 5)),
        (date(2027, 1, 1), "8/1", date(2027, 8, 1)),  # a long deadline stays ahead
        (date(2027, 2, 28), "12/30", date(2026, 12, 30)),
        (date(2027, 3, 1), "12/30", date(2027, 12, 30)),
        (date(2026, 12, 30), "12/30", date(2026, 12, 30)),
        (date(2028, 2, 29), "2/29", date(2028, 2, 29)),
        (date(2028, 12, 1), "2/29", None),  # no such day next year
    ],
)
def test_a_short_deadline_across_new_year(today, text, expected):
    assert due_on(f"x 期限: {text}", today) == expected


def test_set_due_rewrites_a_single_action_in_place(notes):
    actions = notes / "02_Contexts" / "Work" / "Client" / "single-actions.md"
    actions.write_text("# Tasks\n- [ ] [P2] Call back 期限: 10/17\n", encoding="utf-8")
    workspace = Workspace(notes)
    revision = workspace.entry("Work/Client")["revision"]
    workspace.set_due("Work/Client", revision, "2026-11-30", line=2)
    assert actions.read_text(encoding="utf-8") == "# Tasks\n- [ ] [P2] Call back 📅2026-11-30\n"


@pytest.mark.parametrize("due", ["2026-13-01", "11/30", "", None, 20261130])
def test_set_due_rejects_anything_but_an_iso_date(notes, due):
    workspace = Workspace(notes)
    revision = workspace.entry("Work/Client")["revision"]
    with pytest.raises(WorkspaceError):
        workspace.set_due("Work/Client", revision, due, line=2)


def test_set_due_with_a_stale_revision_is_a_conflict(notes):
    with pytest.raises(WorkspaceConflictError):
        Workspace(notes).set_due("Work/Client", "old", "2026-11-30", line=2)


def test_set_due_moves_a_follow_up_date_on_its_waiting_line(notes):
    status = notes / "02_Contexts" / "Work" / "Client" / "Website" / "status.md"
    status.write_text(
        status.read_text(encoding="utf-8")
        + "- Vendor / Quote / 2026-10-01〜 📅2026-10-08\n- [ ] Legal / Review\n",
        encoding="utf-8",
    )
    workspace = Workspace(notes)
    entry = workspace.entry("Work/Client/Website")
    lines = {w["text"]: w["line"] for w in entry["waiting"]}
    assert set(lines) == {"Client / Feedback", "Vendor / Quote / 2026-10-01〜", "Legal / Review"}
    workspace.set_due(
        "Work/Client/Website",
        entry["revision"],
        "2026-11-30",
        follow_up_line=lines["Legal / Review"],
    )
    entry = workspace.entry("Work/Client/Website")
    workspace.set_due(
        "Work/Client/Website",
        entry["revision"],
        "2026-12-01",
        follow_up_line=lines["Vendor / Quote / 2026-10-01〜"],
    )
    text = status.read_text(encoding="utf-8")
    assert "- Vendor / Quote / 2026-10-01〜 📅2026-12-01\n" in text
    assert "- [ ] Legal / Review 📅2026-11-30\n" in text
    with pytest.raises(WorkspaceError):
        workspace.set_due(
            "Work/Client/Website",
            workspace.entry("Work/Client/Website")["revision"],
            "2026-12-01",
            follow_up_line=1,
        )


def test_finish_milestone_marks_the_row_done_and_keeps_its_notes(notes):
    status = notes / "02_Contexts" / "Work" / "Client" / "Website" / "status.md"
    status.write_text(_MILESTONE_STATUS, encoding="utf-8")
    workspace = Workspace(notes)
    entry = workspace.entry("Work/Client/Website")
    workspace.finish_milestone("Work/Client/Website", entry["revision"], 10)
    text = status.read_text(encoding="utf-8")
    assert "| Receive the check | 2026-11-16 | ✅ waiting |" in text
    assert "| Next 1on1 | 2026-11-17 | ⬜ |" in text
    assert [m["name"] for m in workspace.entry("Work/Client/Website")["milestones"]] == [
        "Next 1on1"
    ]
    log = (status.parent / "log.md").read_text(encoding="utf-8")
    assert "マイルストーン完了: Receive the check" in log
    revision = workspace.entry("Work/Client/Website")["revision"]
    for bad in (9, 10, True, "11"):
        with pytest.raises(WorkspaceError):
            workspace.finish_milestone("Work/Client/Website", revision, bad)
    with pytest.raises(WorkspaceConflictError):
        workspace.finish_milestone("Work/Client/Website", "stale", 11)


def test_snapshot_reuses_parsed_entries_until_their_file_changes(notes, monkeypatch):
    # Issue #1707: the board polls the snapshot; unchanged Markdown is not parsed again.
    workspace = Workspace(notes)
    first = workspace.snapshot()
    calls = []
    original = workspace.entry
    monkeypatch.setattr(workspace, "entry", lambda path: calls.append(path) or original(path))

    assert workspace.snapshot() == first
    assert calls == []

    status = notes / "02_Contexts" / "Work" / "Client" / "Website" / "status.md"
    text = status.read_text(encoding="utf-8").replace(
        "- [x] Old task\n", "- [x] Old task\n- [ ] New step\n"
    )
    status.write_text(text, encoding="utf-8")
    texts = {e["path"]: [t["text"] for t in e["tasks"]] for e in workspace.snapshot()["entries"]}
    assert calls == ["Work/Client/Website"]
    assert "New step" in texts["Work/Client/Website"]


def test_snapshot_cache_expires_even_without_a_visible_change(notes, monkeypatch):
    import claude_discord.console.workspace as module

    workspace = Workspace(notes)
    workspace.snapshot()
    calls = []
    original = workspace.entry
    monkeypatch.setattr(workspace, "entry", lambda path: calls.append(path) or original(path))
    monkeypatch.setattr(module, "ENTRY_CACHE_SECONDS", 0.0)
    clock = itertools.count(1e9, 1e9)
    monkeypatch.setattr(module.time, "monotonic", lambda: next(clock))
    workspace.snapshot()
    assert sorted(calls) == ["Work/Client", "Work/Client/Website"]


def test_snapshot_entries_are_copies(notes):
    workspace = Workspace(notes)
    workspace.snapshot()["entries"][0]["tasks"].clear()
    assert workspace.snapshot()["entries"][0]["tasks"]


def test_repository_binding_is_reused_until_the_overview_changes(notes, tmp_path, monkeypatch):
    # The board binds every poll; an unchanged overview.md is not read again.
    repo, other = tmp_path / "repo", tmp_path / "other"
    repo.mkdir()
    other.mkdir()
    overview = notes / "02_Contexts/Work/Client/Website/overview.md"
    overview.write_text(f"# Website\n- リポジトリ: `{repo}`\n")
    workspace = Workspace(notes)
    item = [{"id": "code", "working_dir": str(other)}]
    assert workspace.bind_items(item)[0]["workspace_path"] is None

    reads = []
    original = workspace._read_repository
    monkeypatch.setattr(
        workspace, "_read_repository", lambda path: reads.append(path) or original(path)
    )
    workspace.bind_items(item)
    assert reads == []

    overview.write_text(f"# Website\n- リポジトリ: `{other}`\n")
    assert workspace.bind_items(item)[0]["workspace_path"] == "Work/Client/Website"
    assert reads == ["Work/Client/Website"]


def test_state_is_the_snapshot_and_its_records_and_follows_the_folders(tmp_path) -> None:
    contexts = tmp_path / "notes" / "02_Contexts"

    def project(path: str) -> Path:
        folder = contexts / path
        folder.mkdir(parents=True)
        (folder / "status.md").write_text("## Next actions\n- [ ] one\n", "utf-8")
        return folder

    first = project("work/site")
    (contexts / "work" / "AGENTS.md").write_text("# Work\n", "utf-8")
    project("work/_archive/old")
    (contexts / "work" / "linked").symlink_to(first, target_is_directory=True)
    ws = Workspace(tmp_path / "notes")

    def paths() -> list[str]:
        entries, records = ws.state()
        assert entries == ws.snapshot()["entries"] == Workspace(ws.root).snapshot()["entries"]
        assert records == ws.records(entries)
        return [e["path"] for e in entries]

    assert paths() == paths() == ["work", "work/site"]
    second = project("work/app")
    assert paths() == ["work", "work/app", "work/site"]
    (second / "status.md").unlink()
    (first / "log.md").write_text("## today\n", "utf-8")
    assert paths() == ["work", "work/site"]
    first.rename(contexts / "moved")
    assert paths() == ["moved", "work"]
