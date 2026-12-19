"""English changes must stay visible until each translation is checked in."""

import json
from pathlib import Path

import pytest

from scripts import docs_translation as sync


@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sync, "SOURCES", ("README.md",))
    monkeypatch.setattr(sync, "LANGUAGES", ("ja", "fr"))
    Path("README.md").write_text("# Start\n\n```bash\nccdb start\n```\n")
    for lang in sync.LANGUAGES:
        dest = sync.target(lang, "README.md")
        dest.parent.mkdir(parents=True)
        dest.write_text("# Démarrer\n\n```bash\nccdb start\n```\n")
    return Path("README.md")


def test_stamp_is_explicit_and_bound_to_both_files(tree):
    assert len(sync.pending()) == 2
    sync.record("ja", "README.md")
    assert sync.pending() == [("fr", "README.md")]
    sync.record("fr", "README.md")
    assert not sync.pending()
    dest = sync.target("ja", "README.md")
    dest.write_text(dest.read_text() + "change")
    assert sync.pending() == [("ja", "README.md")]
    tree.write_text(tree.read_text() + "new")
    assert len(sync.pending()) == 2
    with pytest.raises(ValueError, match="unchanged"):
        sync.record("fr", "README.md")
    assert json.loads(sync.MANIFEST.read_text())


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "# A\n",
        "# A\n```bash\nccdb stop\n```",
        "# A\n\n[go](missing.md)\n```bash\nccdb start\n```",
    ],
)
def test_reject_incomplete_or_broken_translation(tree, bad):
    sync.target("ja", "README.md").write_text(bad)
    with pytest.raises(ValueError):
        sync.record("ja", "README.md")
    assert len(sync.pending()) == 2


def test_guides_keep_subdirectory():
    assert str(sync.target("ko", "docs/guide/features.md")) == "docs/ko/guide/features.md"


def test_translation_is_separate_from_english():
    from examples.ebibot.cogs.docs_sync import DOCS_SYNC_PROMPT, DOCS_TRANSLATE_PROMPT

    assert "English only" in DOCS_SYNC_PROMPT
    assert "docs_translation.py" in DOCS_TRANSLATE_PROMPT
    assert "HEAD~1" not in DOCS_TRANSLATE_PROMPT
    assert "gh pr merge" not in DOCS_TRANSLATE_PROMPT


def test_anchor_in_translated_guide(tree):
    path = sync.target("fr", "README.md")
    content = path.read_text()
    path.write_text(content + "[go](#d%C3%A9marrer)")
    sync.record("fr", "README.md")
    path.write_text(content + "[go](#missing)")
    with pytest.raises(ValueError, match="anchor"):
        sync.record("fr", "README.md")


def test_unchanged_review_and_missing_output(tree):
    sync.record("fr", "README.md")
    tree.write_text(tree.read_text() + " ")
    sync.record("fr", "README.md", reviewed_unchanged=True)
    assert sync.pending() == [("ja", "README.md")]
    sync.target("fr", "README.md").unlink()
    assert len(sync.pending()) == 2


def test_workflow_retries_without_a_release():
    workflow = (Path(__file__).parents[1] / ".github/workflows/docs-translate.yml").read_text()
    daily = (Path(__file__).parents[1] / ".github/workflows/ci.yml").read_text()
    assert "schedule:" in daily and "docs_translation.py check" in daily
    assert "push:" in workflow
    assert "curl --fail" in workflow
    assert "docs_translation.py check" in workflow
    for source in sync.SOURCES:
        assert source in workflow or source.startswith("docs/guide/")


async def test_translation_fires_even_when_english_sync_commit_is_skipped(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    from claude_discord.core_events import KIND_UPSTREAM_ADVANCED, CoreEvent
    from examples.ebibot.cogs import docs_sync

    cog = docs_sync.DocsSyncCog(
        MagicMock(), MagicMock(), docs_sync.DOCS_SYNC_TRIGGERS, upstream_trigger="🔄 docs-sync"
    )
    handler = AsyncMock()
    monkeypatch.setattr(cog, "handle_trigger_event", handler)
    monkeypatch.setattr(docs_sync, "_needs_translation", AsyncMock(return_value=True))
    event = CoreEvent(
        kind=KIND_UPSTREAM_ADVANCED,
        name="origin/main",
        data={"subjects": ["[docs-sync] English"]},
        source="upstream-check",
    )
    await cog.handle_upstream_advanced(event)
    assert handler.await_count == 1
    assert handler.await_args.args[0].name == "🔄 docs-sync-translate"
    monkeypatch.setattr(docs_sync, "_needs_translation", AsyncMock(return_value=False))
    await cog.handle_upstream_advanced(event)
    assert handler.await_count == 1


@pytest.mark.parametrize("term", ["CCDB_API_URL", "/api/waits", "![Focus](focus.png)"])
def test_missing_technical_content_is_rejected(tree, term):
    tree.write_text(tree.read_text() + term)
    with pytest.raises(ValueError, match="missing content"):
        sync.record("fr", "README.md")


async def test_checkout_checker_recognizes_real_drift(tmp_path, monkeypatch):
    import shutil

    from examples.ebibot.cogs import docs_sync

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(docs_sync, "BRIDGE_DIR", str(tmp_path))
    Path("scripts").mkdir()
    shutil.copy(sync.__file__, "scripts/docs_translation.py")
    for source in sync.SOURCES:
        src = Path(source)
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text("# Start\n")
        for lang in sync.LANGUAGES:
            dest = sync.target(lang, source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("# Example translation\n")
            sync.record(lang, source)
    assert not await docs_sync._needs_translation()
    Path("README.md").write_text("# Start here\n")
    assert await docs_sync._needs_translation()
    assert sync.pending() == [(lang, "README.md") for lang in sync.LANGUAGES]
