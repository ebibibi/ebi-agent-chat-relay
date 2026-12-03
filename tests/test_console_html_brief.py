"""The 📄 button's text: built in per language, or the deployment's own file."""

from __future__ import annotations

import re
from pathlib import Path

from claude_discord.console.html_brief import TEMPLATE_ENV, TEMPLATES, html_brief_template


def test_built_in_text_per_language() -> None:
    assert html_brief_template("ja", env={}) == TEMPLATES["ja"]
    assert html_brief_template("en", env={}) == TEMPLATES["en"]
    assert html_brief_template("fr", env={}) == TEMPLATES["en"]
    for text in TEMPLATES.values():
        assert "{{project}}" in text


def test_a_deployment_file_replaces_it_and_a_bad_one_falls_back(tmp_path: Path) -> None:
    own = tmp_path / "brief.md"
    own.write_text("my own brief {{project}}\n\n", encoding="utf-8")
    assert html_brief_template("en", env={TEMPLATE_ENV: str(own)}) == "my own brief {{project}}\n"
    (tmp_path / "empty.md").write_text("  \n", encoding="utf-8")
    for bad in ("absent.md", "empty.md"):
        assert html_brief_template("ja", env={TEMPLATE_ENV: str(tmp_path / bad)}) == TEMPLATES["ja"]


# The browser (static/html_brief.js) turns each blank with two or more options into buttons:
# ［A／B］ in Japanese, [A / B] (a spaced slash) in English, labelled by its line's lead-in.
_CHOICE = re.compile(r"^(.+?)[:：]\s*(?:［([^［］\n]+)］|\[([^\[\]\n]+)\])$", re.MULTILINE)


def _choices(text: str) -> list[tuple[str, list[str]]]:
    found = []
    for m in _CHOICE.finditer(text):
        wide = m.group(2) is not None
        inner = m.group(2) if wide else m.group(3)
        options = [o.strip() for o in re.split(r"\s*／\s*" if wide else r"\s+/\s+", inner)]
        if len(options) >= 2 and all(options):
            found.append((m.group(1).strip(), options))
    return found


def test_built_in_choices_are_offered_as_buttons() -> None:
    assert [label for label, _ in _choices(TEMPLATES["ja"])] == ["範囲", "読み手", "保存先"]
    assert [label for label, _ in _choices(TEMPLATES["en"])] == ["Scope", "Reader", "Save to"]
    for text in TEMPLATES.values():
        for _, options in _choices(text):
            assert len(options) == 2
