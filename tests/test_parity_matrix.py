"""The parity matrix stays complete and honest (ADR-0040, #1841).

"Complete" is checked against what exists: every Discord slash command, Console
control command, Teams text command and Cog must be named by a row, so adding
one without saying where it works fails here. "Honest" for the rows with a
scenario is checked in ``test_parity_scenarios.py``; here, an ``n/a`` must name a
capability the frontend really declares it lacks.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from pathlib import Path

import pytest
from discord import app_commands
from discord.ext import commands

import claude_discord.cogs as cogs_package
from claude_code_core.frontend import SurfaceCapabilities
from claude_discord.commands import CONSOLE, DISCORD, TEAMS, default_registry
from claude_discord.console.surface import CONSOLE_CAPABILITIES
from claude_discord.discord_ui.chunker import DISCORD_CAPABILITIES
from claude_discord.parity import (
    FRONTENDS,
    MatrixError,
    load_matrix,
    parse_matrix,
    render_markdown,
)
from claude_discord.parity.__main__ import DOC_PATH
from claude_discord.parity.__main__ import main as parity_main
from claude_teams.capabilities import TEAMS_CAPABILITIES
from claude_teams.commands import DEFAULT_COMMANDS

ROWS = load_matrix()
REGISTRY = default_registry()

SHIPPED_CAPABILITIES: dict[str, SurfaceCapabilities] = {
    "discord": DISCORD_CAPABILITIES,
    "console": CONSOLE_CAPABILITIES,
    "teams": TEAMS_CAPABILITIES,
}


def _cog_classes() -> dict[str, type[commands.Cog]]:
    found: dict[str, type[commands.Cog]] = {}
    for info in pkgutil.iter_modules(cogs_package.__path__):
        module = importlib.import_module(f"{cogs_package.__name__}.{info.name}")
        for name, cls in inspect.getmembers(module, inspect.isclass):
            if issubclass(cls, commands.Cog) and cls.__module__ == module.__name__:
                found[name] = cls
    return found


def _slash_commands() -> set[str]:
    names: set[str] = set()
    for cls in _cog_classes().values():
        for command in cls.__cog_app_commands__:
            if isinstance(command, app_commands.Group):
                names.update(c.qualified_name for c in command.walk_commands())
            else:
                names.add(command.name)
    # RegistryCommandCog generates these from the shared registry at load time.
    names.update(spec.name for spec in REGISTRY.for_frontend(DISCORD))
    return names


def _named(attribute: str) -> set[str]:
    return {name for row in ROWS for name in getattr(row, attribute)}


class TestCompleteness:
    def test_every_discord_slash_command_has_a_row(self) -> None:
        existing = _slash_commands()
        assert len(existing) > 30, "command discovery found too few; the scan is broken"
        missing = existing - _named("discord_commands")
        assert not missing, f"slash commands without a parity row: {sorted(missing)}"

    def test_no_row_names_a_slash_command_that_does_not_exist(self) -> None:
        stale = _named("discord_commands") - _slash_commands()
        assert not stale, f"rows name slash commands that no longer exist: {sorted(stale)}"

    def test_every_console_command_has_a_row(self) -> None:
        existing = {spec.name for spec in REGISTRY.for_frontend(CONSOLE)}
        assert existing == _named("console_commands")

    def test_every_teams_text_command_has_a_row(self) -> None:
        existing = {spec.name for spec in REGISTRY.for_frontend(TEAMS)}
        assert existing == _named("teams_commands")

    def test_the_teams_menu_advertises_only_answered_commands(self) -> None:
        advertised = {name for name, _ in DEFAULT_COMMANDS}
        assert advertised <= {spec.name for spec in REGISTRY.for_frontend(TEAMS)}


class TestRegistry:
    """The registry and the matrix agree (#1845): a command offered is a ``yes``."""

    ROW_IDS = {row.id: row for row in ROWS}

    @pytest.mark.parametrize("spec", list(REGISTRY), ids=lambda s: s.name)
    def test_each_command_names_its_row(self, spec: object) -> None:
        assert spec.capability in self.ROW_IDS, spec  # type: ignore[attr-defined]

    @pytest.mark.parametrize(
        ("name", "frontend"),
        [(s.name, f) for s in REGISTRY for f in (DISCORD, CONSOLE, TEAMS) if s.offered_on(f)],
    )
    def test_an_offered_command_is_yes_on_that_frontend(self, name: str, frontend: str) -> None:
        spec = REGISTRY.get(name)
        assert spec is not None
        cell = self.ROW_IDS[spec.capability].cell(frontend)
        assert cell.status == "yes", f"/{name} is offered on {frontend} but the row says {cell}"

    def test_every_cog_has_a_row(self) -> None:
        existing = set(_cog_classes())
        missing = existing - _named("cogs")
        assert not missing, f"Cogs without a parity row: {sorted(missing)}"
        stale = _named("cogs") - existing
        assert not stale, f"rows name Cogs that no longer exist: {sorted(stale)}"

    def test_every_row_covers_every_frontend(self) -> None:
        for row in ROWS:
            assert set(row.cells) == set(FRONTENDS), row.id


class TestCells:
    @pytest.mark.parametrize(
        ("row_id", "frontend"),
        [(r.id, f) for r in ROWS for f in FRONTENDS if r.cell(f).status == "n/a"],
    )
    def test_not_applicable_is_what_the_frontend_declares(self, row_id: str, frontend: str) -> None:
        cell = next(r for r in ROWS if r.id == row_id).cell(frontend)
        assert cell.capability_field is not None
        declared = getattr(SHIPPED_CAPABILITIES[frontend], cell.capability_field)
        assert declared is False, (
            f"{row_id} is n/a on {frontend} because of {cell.capability_field}, "
            f"but {frontend} declares it {declared!r}"
        )


class TestParsing:
    @staticmethod
    def _row(**cells: object) -> dict[str, object]:
        base: dict[str, object] = {
            "id": "x",
            "title": "X",
            "area": "conversation",
            "discord": {"status": "yes"},
            "console": {"status": "yes"},
            "teams": {"status": "yes"},
        }
        base.update(cells)
        return base

    def test_a_missing_cell_is_rejected(self) -> None:
        row = self._row()
        del row["teams"]
        with pytest.raises(MatrixError, match="x.teams: missing"):
            parse_matrix({"capability": [row]})

    def test_a_gap_needs_an_issue_and_a_reason(self) -> None:
        row = self._row(teams={"status": "gap"})
        with pytest.raises(MatrixError) as raised:
            parse_matrix({"capability": [row]})
        assert "issue" in str(raised.value)
        assert "reason" in str(raised.value)

    def test_not_applicable_must_name_a_real_capability(self) -> None:
        row = self._row(teams={"status": "n/a", "capability_field": "nope", "reason": "r"})
        with pytest.raises(MatrixError, match="SurfaceCapabilities"):
            parse_matrix({"capability": [row]})

    def test_an_unknown_status_is_rejected(self) -> None:
        row = self._row(teams={"status": "maybe"})
        with pytest.raises(MatrixError, match="status"):
            parse_matrix({"capability": [row]})

    def test_duplicate_ids_are_rejected(self) -> None:
        with pytest.raises(MatrixError, match="duplicate"):
            parse_matrix({"capability": [self._row(), self._row()]})

    def test_unknown_keys_are_rejected(self) -> None:
        with pytest.raises(MatrixError, match="unknown keys"):
            parse_matrix({"capability": [self._row(owner="me")]})


class TestRenderedPage:
    def test_docs_parity_md_is_up_to_date(self) -> None:
        assert DOC_PATH.read_text(encoding="utf-8") == render_markdown(ROWS), (
            "docs/parity.md is stale; run: uv run python -m claude_discord.parity --write"
        )

    def test_check_mode_reports_a_stale_page(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import claude_discord.parity.__main__ as cli

        stale = tmp_path / "parity.md"
        stale.write_text("old\n", encoding="utf-8")
        monkeypatch.setattr(cli, "DOC_PATH", stale)
        assert parity_main(["--check"]) == 1
        assert parity_main(["--write"]) == 0
        assert parity_main(["--check"]) == 0

    def test_every_gap_links_its_issue(self) -> None:
        page = render_markdown(ROWS)
        for row in ROWS:
            for frontend in FRONTENDS:
                cell = row.cell(frontend)
                if cell.status == "gap":
                    assert f"issues/{cell.issue}" in page
                    assert cell.reason is not None and cell.reason in page
