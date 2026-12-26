"""Whole-vault note reads for the Console, minus the owner's exclusion list."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from claude_discord.console.vault import Vault, VaultError, excluded, parse_patterns
from claude_discord.console.workspace import Workspace
from tests.console_sessions import AUTH, WRITE
from tests.console_sessions import env as env

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    (root / "02_Contexts" / "Work").mkdir(parents=True)
    (root / "02_Contexts" / "Work" / "AGENTS.md").write_text("# Work\n", encoding="utf-8")
    (root / "04_Knowledge").mkdir()
    (root / "04_Knowledge" / "Idea.md").write_text("# Idea\nSee [[Other]]\n", encoding="utf-8")
    (root / "secret").mkdir()
    (root / "secret" / "Diary.md").write_text("private\n", encoding="utf-8")
    (root / "notes.private.md").write_text("private\n", encoding="utf-8")
    (root / ".obsidian").mkdir()
    (root / ".obsidian" / "app.md").write_text("x\n", encoding="utf-8")
    (root / "99_Attachments").mkdir()
    (root / "99_Attachments" / "pic.png").write_bytes(PNG)
    (root / "99_Attachments" / "draw.svg").write_text("<svg/>", encoding="utf-8")
    return root


@pytest.mark.parametrize(
    ("path", "patterns", "hidden"),
    [
        ("a/b/c.md", [], False),
        (".obsidian/x.md", [], True),
        ("a/.git/x.md", [], True),
        ("x/secret/y.md", ["secret/"], True),
        ("secret.md", ["secret/"], False),
        ("02_Contexts/Fam/x.md", ["02_Contexts/Fam/"], True),
        ("01/02_Contexts/Fam/x.md", ["02_Contexts/Fam/"], False),
        ("a/b.private.md", ["*.private.md"], True),
        ("01_Daily/2025-01-01.md", ["01_Daily/2025-*"], True),
        ("01_Daily/2026-01-01.md", ["01_Daily/2025-*"], False),
    ],
)
def test_exclusion_patterns(path, patterns, hidden):
    assert excluded(path, patterns) is hidden


def test_patterns_skip_comments_blank_lines_and_leading_slashes():
    assert parse_patterns("# c\n\n /secret/ \n*.x\n") == ["secret/", "*.x"]


def test_notes_and_attachments_read_unless_excluded_or_unsafe(vault, tmp_path):
    v = Vault(vault, tmp_path / "exclude.txt")
    note = v.note("04_Knowledge/Idea.md")
    assert note["text"].startswith("# Idea") and len(note["revision"]) == 64
    v.save_excludes("secret/\n*.private.md")
    for bad in (
        "secret/Diary.md",
        "notes.private.md",
        ".obsidian/app.md",
        "../outside.md",
        "/etc/passwd.md",
        "04_Knowledge/../secret/Diary.md",
        "04_Knowledge/Missing.md",
        "99_Attachments/pic.png",
        "a\\b.md",
        "",
        None,
    ):
        with pytest.raises(VaultError):
            v.note(bad)
    path, content_type = v.file("99_Attachments/pic.png")
    assert content_type == "image/png" and path.read_bytes() == PNG
    with pytest.raises(VaultError):
        v.file("99_Attachments/draw.svg")


def test_symlinks_never_lead_out(vault, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.md").write_text("secret\n", encoding="utf-8")
    (vault / "link").symlink_to(outside)
    (vault / "04_Knowledge" / "alias.md").symlink_to(vault / "04_Knowledge" / "Idea.md")
    v = Vault(vault, tmp_path / "exclude.txt")
    for bad in ("link/x.md", "04_Knowledge/alias.md"):
        with pytest.raises(VaultError):
            v.note(bad)


def test_exclusion_list_defaults_saves_and_reloads(vault, tmp_path):
    target = tmp_path / "cfg" / "exclude.txt"
    v = Vault(vault, target)
    assert v.patterns() == [] and v.exclude_text().startswith("# Ebi AI Console")
    assert v.save_excludes("secret/") == ["secret/"]
    assert target.read_text(encoding="utf-8") == "secret/\n"
    target.write_text("*.private.md\n", encoding="utf-8")
    import os

    os.utime(target, (1, 1))
    assert v.patterns() == ["*.private.md"]
    with pytest.raises(VaultError):
        v.save_excludes("x" * 30_000)


async def test_routes_are_authenticated_and_hide_excluded_notes(env, vault, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    (vault / "02_Contexts" / "Work" / "status.md").unlink(missing_ok=True)
    env.console.workspace = Workspace(vault)
    url = "/console/api/workspace/note"
    assert (await env.client.get(url, params={"path": "04_Knowledge/Idea.md"})).status == 401
    ok = await env.client.get(url, headers=AUTH, params={"path": "04_Knowledge/Idea.md"})
    assert (await ok.json())["path"] == "04_Knowledge/Idea.md"
    assert (
        await env.client.put("/console/api/workspace/exclude", headers=AUTH, json={"text": "x"})
    ).status == 403
    saved = await env.client.put(
        "/console/api/workspace/exclude", headers=WRITE, json={"text": "04_Knowledge/\n"}
    )
    assert (await saved.json())["patterns"] == ["04_Knowledge/"]
    hidden = await env.client.get(url, headers=AUTH, params={"path": "04_Knowledge/Idea.md"})
    assert hidden.status == 404
    image = await env.client.get(
        "/console/api/workspace/file", headers=AUTH, params={"path": "99_Attachments/pic.png"}
    )
    assert image.status == 200 and image.headers["Content-Type"] == "image/png"
    assert "sandbox" in image.headers["Content-Security-Policy"]


# -- links -------------------------------------------------------------------------------


def _write(root: Path, rel: str, text: str = "x\n") -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text, encoding="utf-8")


def test_wikilinks_ignore_code_aliases_headings_and_duplicates():
    from claude_discord.console.vault import wikilinks

    text = "[[A|alias]] [[B#Heading]] ![[pic.png]] [[A]]\n```\n[[Code]]\n```\n[[C^block]]"
    assert wikilinks(text) == ["A", "B", "pic.png", "C"]


def test_links_resolve_like_obsidian(vault, tmp_path):
    from claude_discord.console.vault import NoteIndex

    _write(vault, "A/Same.md")
    _write(vault, "B/Same.md")
    _write(vault, "B/deeper/Same.md")
    _write(vault, "A/sub/Child.md")
    _write(vault, "secret/Hidden.md")
    v = Vault(vault, tmp_path / "exclude.txt")
    v.save_excludes("secret/\n")
    index = NoteIndex(v)
    assert index.resolve("Idea")["path"] == "04_Knowledge/Idea.md"
    assert index.resolve("04_Knowledge/Idea.md")["path"] == "04_Knowledge/Idea.md"
    assert index.resolve("sub/Child", "A/x.md")["path"] == "A/sub/Child.md"
    assert index.resolve("../A/sub/Child", "B/x.md")["path"] == "A/sub/Child.md"
    assert index.resolve("Same", "B/x.md") == {"path": "B/Same.md", "candidates": []}
    far = index.resolve("Same", "C/x.md")
    assert far["path"] == "A/Same.md" and len(far["candidates"]) == 3
    assert index.resolve("Same", "B/deeper/x.md")["path"] == "B/deeper/Same.md"
    assert index.resolve("pic.png")["path"] == "99_Attachments/pic.png"
    assert index.resolve("Hidden")["path"] is None
    assert index.resolve("Diary")["path"] is None
    assert index.resolve("Nothing")["path"] is None
    assert index.search_names("idea") == ["04_Knowledge/Idea.md"]
    assert "secret/Hidden.md" not in index.search_names("")


def test_backlinks_follow_resolution_and_hide_excluded_sources(vault, tmp_path):
    from claude_discord.console.vault import NoteIndex

    _write(vault, "04_Knowledge/Other.md", "[[Idea]] and [[Idea#Part|again]]\n")
    _write(vault, "secret/Leak.md", "[[Idea]]\n")
    _write(vault, "X/Idea.md", "a different Idea\n")
    _write(vault, "X/Near.md", "[[Idea]]\n")
    v = Vault(vault, tmp_path / "exclude.txt")
    v.save_excludes("secret/\n")
    index = NoteIndex(v)
    assert index.backlinks("04_Knowledge/Idea.md") == ["04_Knowledge/Other.md"]
    assert index.backlinks("X/Idea.md") == ["X/Near.md"]


async def test_note_route_resolves_links_and_backlinks_route(env, vault, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    _write(vault, "04_Knowledge/Other.md", "Back to [[Idea]]\n")
    env.console.workspace = Workspace(vault)
    note = await (
        await env.client.get(
            "/console/api/workspace/note", headers=AUTH, params={"path": "04_Knowledge/Idea.md"}
        )
    ).json()
    assert note["links"] == {"Other": "04_Knowledge/Other.md"}
    back = await env.client.get(
        "/console/api/workspace/backlinks", headers=AUTH, params={"path": "04_Knowledge/Idea.md"}
    )
    assert (await back.json())["backlinks"] == ["04_Knowledge/Other.md"]
    names = await env.client.get("/console/api/workspace/notes", headers=AUTH, params={"q": "oth"})
    assert (await names.json())["notes"] == ["04_Knowledge/Other.md"]
    missing = await env.client.get(
        "/console/api/workspace/backlinks", headers=AUTH, params={"path": "04_Knowledge/No.md"}
    )
    assert missing.status == 404


def test_a_new_exclusion_applies_to_links_at_once(vault, tmp_path):
    from claude_discord.console.vault import NoteIndex

    _write(vault, "04_Knowledge/Other.md", "[[Idea]]\n")
    v = Vault(vault, tmp_path / "exclude.txt")
    index = NoteIndex(v)
    assert index.resolve("Other")["path"] == "04_Knowledge/Other.md"
    assert index.backlinks("04_Knowledge/Idea.md") == ["04_Knowledge/Other.md"]
    v.save_excludes("04_Knowledge/Other.md\n")
    assert index.resolve("Other")["path"] is None
    assert index.backlinks("04_Knowledge/Idea.md") == []
    assert "04_Knowledge/Other.md" not in index.search_names("other")


def test_full_text_search_needs_every_term_and_skips_excluded(vault, tmp_path):
    from claude_discord.console.vault import NoteIndex

    _write(vault, "A/Plan.md", "# Plan\nfirst line\nThe Console viewer ships\n")
    _write(vault, "B/console.md", "nothing here\n")
    _write(vault, "secret/Console.md", "The Console viewer\n")
    v = Vault(vault, tmp_path / "exclude.txt")
    v.save_excludes("secret/\n")
    index = NoteIndex(v)
    hits = index.search_text("console viewer")
    assert [h["path"] for h in hits] == ["A/Plan.md"]
    assert hits[0]["line"] == 3 and hits[0]["snippet"] == "The Console viewer ships"
    assert [h["path"] for h in index.search_text("console")] == ["B/console.md", "A/Plan.md"]
    assert index.search_text("") == [] and index.search_text("x" * 300) == []


async def test_resolve_and_search_routes(env, vault, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    env.console.workspace = Workspace(vault)
    found = await env.client.get(
        "/console/api/workspace/resolve", headers=AUTH, params={"link": "Idea#Part|x"}
    )
    assert (await found.json())["path"] == "04_Knowledge/Idea.md"
    missing = await env.client.get(
        "/console/api/workspace/resolve", headers=AUTH, params={"link": "Nope"}
    )
    assert missing.status == 404
    hits = await env.client.get(
        "/console/api/workspace/search", headers=AUTH, params={"q": "other"}
    )
    assert [h["path"] for h in (await hits.json())["hits"]] == ["04_Knowledge/Idea.md"]
    assert (await env.client.get("/console/api/workspace/search", params={"q": "x"})).status == 401


def test_save_checks_revision_dates_and_paths(vault, tmp_path):
    from datetime import date

    from claude_discord.console.vault import VaultConflictError

    target = vault / "04_Knowledge" / "Dated.md"
    target.write_text(
        "---\nupdated: 2020-01-01\n---\n最終更新: 2020-01-01\nbody\n", encoding="utf-8"
    )
    v = Vault(vault, tmp_path / "exclude.txt")
    note = v.note("04_Knowledge/Dated.md")
    saved = v.save("04_Knowledge/Dated.md", note["text"] + "more\n", note["revision"])
    today = date.today().isoformat()
    assert f"updated: {today}" in saved["text"] and f"最終更新: {today}" in saved["text"]
    assert target.read_text(encoding="utf-8").endswith("body\nmore\n")
    with pytest.raises(VaultConflictError) as stale:
        v.save("04_Knowledge/Dated.md", "lost\n", note["revision"])
    assert stale.value.current["revision"] == saved["revision"]
    v.save_excludes("secret/\n")
    for bad_path, text in (
        ("secret/Diary.md", "x"),
        ("../x.md", "x"),
        ("04_Knowledge/New.md", "x"),
    ):
        with pytest.raises(VaultError):
            v.save(bad_path, text, "r")
    with pytest.raises(VaultError):
        v.save("04_Knowledge/Dated.md", "x" * 2_100_000, saved["revision"])


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # Newest first, the usual order: the history below keeps its dates.
        (
            "最終更新: 2020-03-03（c）\n最終更新: 2020-02-02（b）\n最終更新: 2020-01-01（a）\n",
            "最終更新: {today}（c）\n最終更新: 2020-02-02（b）\n最終更新: 2020-01-01（a）\n",
        ),
        # Oldest first: the current line is the last one.
        (
            "最終更新: 2020-01-01（a）\n最終更新: **2020-02-02**（b）\n",
            "最終更新: 2020-01-01（a）\n最終更新: **{today}**（b）\n",
        ),
        # The same date twice: only the first line is current.
        (
            "最終更新: 2020-01-01（b）\n最終更新: 2020-01-01（a）\n",
            "最終更新: {today}（b）\n最終更新: 2020-01-01（a）\n",
        ),
        ("no date line\n", "no date line\n"),
    ],
    ids=["newest-first", "oldest-first", "same-date", "none"],
)
def test_save_moves_only_the_current_last_updated_line(vault, tmp_path, before, after):
    from datetime import date

    front = "---\nupdated: 2020-01-01\n---\n"
    target = vault / "04_Knowledge" / "History.md"
    target.write_text(front + before, encoding="utf-8")
    v = Vault(vault, tmp_path / "exclude.txt")
    note = v.note("04_Knowledge/History.md")
    saved = v.save("04_Knowledge/History.md", note["text"], note["revision"])
    today = date.today().isoformat()
    assert saved["text"] == f"---\nupdated: {today}\n---\n" + after.format(today=today)


async def test_save_route_conflict_and_log(env, vault, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    project = vault / "02_Contexts" / "Work" / "Site"
    project.mkdir(parents=True)
    (project / "status.md").write_text("# Site\n", encoding="utf-8")
    (project / "notes.md").write_text("draft\n", encoding="utf-8")
    env.console.workspace = Workspace(vault)
    url = "/console/api/workspace/note"
    note = await (
        await env.client.get(url, headers=AUTH, params={"path": "02_Contexts/Work/Site/notes.md"})
    ).json()
    body = {"path": note["path"], "revision": note["revision"], "text": "final\n", "log": True}
    assert (await env.client.put(url, headers=AUTH, json=body)).status == 403
    saved = await env.client.put(url, headers=WRITE, json=body)
    assert saved.status == 200 and (await saved.json())["text"] == "final\n"
    assert "ノート編集: notes.md" in (project / "log.md").read_text(encoding="utf-8")
    stale = await env.client.put(url, headers=WRITE, json=body)
    assert stale.status == 409 and (await stale.json())["current"]["text"] == "final\n"


def test_a_stale_index_is_not_rewalked_while_no_folder_changed(vault, tmp_path, monkeypatch):
    # The goals view resolves wikilinks on every poll; re-walking a vault of 15,000 files
    # every 30 s cost over a second of CPU each time though no file had been added.
    from claude_discord.console import vault as vault_mod
    from claude_discord.console.vault import NoteIndex

    index = NoteIndex(Vault(vault, tmp_path / "exclude.txt"))
    walks = []
    real_walk = index._walk

    # Only full walks count: a partial one lists the changed folders alone.
    def counting_walk(*args):
        if len(args) < 3:
            walks.append(1)
        return real_walk(*args)

    monkeypatch.setattr(index, "_walk", counting_walk)
    assert index.resolve("Idea")["path"] == "04_Knowledge/Idea.md"
    assert len(walks) == 1

    index._built -= vault_mod.INDEX_SECONDS + 1  # stale, but nothing moved
    (vault / "04_Knowledge" / "Idea.md").write_text("# edited\n", encoding="utf-8")
    assert index.resolve("Idea")["path"] == "04_Knowledge/Idea.md"
    assert len(walks) == 1

    _write(vault, "04_Knowledge/deep/New.md")  # a new file moves its folder's mtime
    assert index.resolve("New")["path"] is None  # still fresh: the old answer stands
    index._built -= vault_mod.INDEX_SECONDS + 1
    assert index.resolve("New")["path"] == "04_Knowledge/deep/New.md"
    assert len(walks) == 1  # only the changed folders were listed again


def test_a_changed_exclusion_list_hides_at_once_without_waiting(vault, tmp_path):
    from claude_discord.console.vault import NoteIndex

    v = Vault(vault, tmp_path / "exclude.txt")
    v.save_excludes("")
    index = NoteIndex(v)
    assert index.resolve("Idea")["path"] == "04_Knowledge/Idea.md"
    v.save_excludes("04_Knowledge/\n")
    assert index.resolve("Idea") == {"path": None, "candidates": []}


def test_an_incremental_refresh_matches_a_full_walk(vault, tmp_path, monkeypatch):
    # Only the folders whose mtime moved are listed again; the result must be exactly
    # what a fresh walk finds, excluded and hidden paths included.
    import os
    import shutil

    from claude_discord.console import vault as vault_mod
    from claude_discord.console.vault import NoteIndex

    v = Vault(vault, tmp_path / "exclude.txt")
    v.save_excludes("secret/\n")
    _write(vault, "A/one.md")
    _write(vault, "A/sub/two.md")
    _write(vault, "B/three.md")
    _write(vault, "B/deep/er/four.md")
    index = NoteIndex(v)
    index.refresh()
    full_walks = []
    real_walk = index._walk
    monkeypatch.setattr(index, "_walk", lambda *a: full_walks.append(len(a) < 3) or real_walk(*a))

    _write(vault, "A/new.md")  # a file added
    (vault / "A" / "one.md").unlink()  # a file removed
    _write(vault, "C/fresh/five.md")  # a new folder tree
    shutil.rmtree(vault / "B" / "deep")  # a folder tree removed
    (vault / "A" / "sub").rename(vault / "A" / "moved")  # a folder renamed
    _write(vault, "secret/Leak.md")  # inside an excluded folder
    _write(vault, "A/.hidden/x.md")  # inside a hidden folder
    os.symlink(vault / "B", vault / "A" / "link")  # a link to a folder
    index._built -= vault_mod.INDEX_SECONDS + 1
    index.refresh()
    assert full_walks
    assert not any(full_walks)  # only partial walks

    fresh = NoteIndex(v)
    fresh.refresh()
    assert index._paths == fresh._paths
    assert index._snap.stamps.keys() == fresh._snap.stamps.keys()
    assert index.resolve("five")["path"] == "C/fresh/five.md"
    assert index.resolve("two")["path"] == "A/moved/two.md"
    assert index.resolve("four")["path"] is None
    assert index.resolve("Leak")["path"] is None


def test_a_folder_changed_while_it_was_listed_is_listed_again(vault, tmp_path):
    # The mtime of a folder written in the same tick as the listing does not move when
    # a file lands right after it; such a folder must not count as settled.
    from claude_discord.console import vault as vault_mod
    from claude_discord.console.vault import NoteIndex

    index = NoteIndex(Vault(vault, tmp_path / "exclude.txt"))
    _write(vault, "Fast/a.md")
    index.refresh()
    assert index._snap.stamps[str(vault / "Fast")] == -1
    stamp = (vault / "Fast").stat().st_mtime_ns
    _write(vault, "Fast/b.md")
    os.utime(vault / "Fast", ns=(stamp, stamp))  # the same tick: mtime did not move
    index._built -= vault_mod.INDEX_SECONDS + 1
    assert index.resolve("b")["path"] == "Fast/b.md"


PARTS = (
    "a",
    "ab",
    "x",
    "secret",
    "b.md",
    "c.private.md",
    ".git",
    "d.png",
    "e.txt",
    "メモ.md",
    "S.MD",
)
PATTERNS = (
    "secret/", "a/", "a/b*", "a/ab/", "*.private.md", "x", "?", "[ab]*/", "*/x", "a/*.md",
    "a*/secret/x", "メモ*", "/ab/", "s*", "**", "a/x/",
)  # fmt: skip


@pytest.mark.parametrize("seed", range(40))
def test_the_walk_finds_exactly_what_the_exclusion_list_allows(tmp_path, seed):
    # The walk judges an entry by its own name only, its folders having passed before it. That
    # must never show what the whole path, judged as the Console opens a note, would hide.
    import random

    from claude_discord.console.vault import FILE_TYPES, NOTE_SUFFIXES, NoteIndex, excluded

    rng = random.Random(seed)
    root = tmp_path / "vault"
    root.mkdir()
    for _ in range(80):
        target = root.joinpath(*rng.choices(PARTS, k=rng.randint(1, 4)))
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if rng.random() < 0.1:
                target.symlink_to(root)
            else:
                target.write_text("x")
        except OSError:
            continue  # A file where a folder should be, or the other way round.
    v = Vault(root, tmp_path / "exclude.txt")
    v.save_excludes("\n".join(rng.sample(PATTERNS, rng.randint(0, 3))))
    patterns = v.patterns()

    def visible(path) -> bool:
        rel = path.relative_to(root)
        folders = [p.as_posix() for p in list(rel.parents)[:-1]]
        return (
            path.is_file()
            and not any((root / p).is_symlink() for p in (rel, *folders))
            and path.suffix.lower() in NOTE_SUFFIXES | FILE_TYPES.keys()
            and not excluded(rel.as_posix(), patterns)
            and not any(excluded(f"{f}/x", patterns) for f in folders)
        )

    index = NoteIndex(v)
    index.refresh()
    assert index._paths == sorted(
        p.relative_to(root).as_posix() for p in root.rglob("*") if visible(p)
    )


def test_saving_a_note_as_editors_do_keeps_what_the_links_were_resolved_with(vault, tmp_path):
    from claude_discord.console import vault as vault_mod
    from claude_discord.console.vault import NoteIndex

    index = NoteIndex(Vault(vault, tmp_path / "exclude.txt"))
    before = index.state()

    def later() -> object:
        index._built -= vault_mod.INDEX_SECONDS + 1
        return index.state()

    folder = vault / "04_Knowledge"
    (folder / "Idea.tmp").write_text("# edited\n", encoding="utf-8")
    (folder / "Idea.tmp").replace(folder / "Idea.md")
    assert later() is before
    (folder / "Idea.md").rename(folder / "Renamed.md")
    assert later() != before
    assert index.resolve("Idea")["path"] is None
    assert index.resolve("Renamed")["path"] == "04_Knowledge/Renamed.md"
