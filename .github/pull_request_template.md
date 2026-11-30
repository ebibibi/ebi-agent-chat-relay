<!-- Thanks for contributing! External pull requests are welcome. No DCO or CLA is needed. -->

Closes #<!-- issue number: required, every PR to main must close an issue -->

## What does this PR do?

<!-- Brief description of the change -->

## Why?

<!-- What problem does this solve? -->

## How to test

<!-- Steps to verify the change works, and what you ran -->

## Checklist

- [ ] The description closes an issue (`Closes #123`)
- [ ] Lint and format: `uv run ruff check claude_discord/ claude_teams/` and `uv run ruff format --check claude_discord/ claude_teams/`
- [ ] Types: `uv run pyright claude_discord/ claude_teams/`
- [ ] Tests: `uv run pytest tests/` (new behaviour has tests; coverage stays at or above 75%)
- [ ] Docs updated if behaviour or configuration changed (`README.md`, `docs/`)
- [ ] No secrets, personal names or deployment-specific values in code, docs or this description

<!-- CI on a pull request from a fork starts after a maintainer approves the run. -->
