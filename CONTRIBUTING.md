# Contributing to Ebi Agent Chat Relay

Thanks for your interest in contributing! This project was built by Claude Code and welcomes
contributions from both humans and AI agents.

## External pull requests are welcome

You do not need to be a collaborator, and you do not need to ask first for a bug fix, a test, a
doc fix or a translation. Fork the repository and open a pull request.

- **No DCO, no CLA.** You do not sign anything or add `Signed-off-by` lines. The project is MIT
  licensed, and by opening a pull request you agree that your contribution is licensed under the
  same MIT license (inbound = outbound).
- **AI-written pull requests are fine**, from your own Claude Code, Codex or anything else. The bar
  is the same as for a human: it works, it is tested, and you can explain it.
- **Bigger changes** (a new backend, a new frontend, a change to the security model or a public
  configuration surface): open an issue or a [discussion](https://github.com/ebibibi/ebi-agent-chat-relay/discussions)
  first, so the design is agreed before you spend the time.
- **Security problems are not issues.** Report them privately; see
  [`.github/SECURITY.md`](.github/SECURITY.md).

## From fork to release

| Step | What happens | Who |
|---|---|---|
| 1. Issue | Every pull request to `main` must close an issue (the `require-linked-issue` check). Use an existing issue or open one with the problem and what "done" means | You |
| 2. Branch | Fork, then branch from `main` (names below) | You |
| 3. Pull request | Open it against `main` with `Closes #<issue>` in the description. The template lists the checks | You |
| 4. CI approval | Workflow runs from forks wait until a maintainer approves them (the repository requires approval for every external contributor). This is a safety step, not a judgement on your change; if it has waited more than a few days, comment on the pull request | Maintainer |
| 5. CI | `test (3.12)` and `test (3.13)`: `ruff check`, `ruff format --check`, `pyright`, and `pytest` with branch coverage of at least 75%. Also CodeQL (`Analyze`), `require-linked-issue` and `console-browser`, which passes only when every [Console browser test](#console-browser-tests) and the [Console accessibility check](#console-accessibility-check) pass. All must pass | Automatic |
| 6. Review | A maintainer reviews every external pull request. Owner pull requests are auto-approved; yours are not, and that is intended. Expect questions or requested changes | Maintainer |
| 7. Merge | Squash merge into `main` | Maintainer |
| 8. Release | Eligible merges share an automatic patch release when a bump PR is open (see [Versioning](#versioning)). You never bump the version | Automatic |

If CI fails on something unrelated to your change, say so in the pull request; do not disable a
check or lower the coverage threshold to get green.

## Branch Workflow

We use **GitHub Flow** — a simple, PR-based workflow:

```
main (always releasable)
  ├── feature/add-xxx   → PR → CI passes → review → merge
  ├── fix/issue-123     → PR → CI passes → review → merge
  └── (direct push to main is not allowed)
```

### Steps

1. **Open or pick an issue** (required: the pull request must close one)
2. **Fork** the repo (or create a branch if you have write access)
3. **Create a branch** from `main`:
   ```bash
   git checkout -b feature/your-feature-name
   ```
4. **Make your changes** — write code, add tests
5. **Push** your branch and **open a PR** against `main`, with `Closes #<issue>` in the description
6. **CI runs** once a maintainer approves the run — tests + lint + types on Python 3.12/3.13, the
   Console browser tests, and CodeQL security scanning
7. Once CI passes and the PR is reviewed, it gets **squash-merged to main**

### Branch Naming

- `feature/description` — New functionality
- `fix/description` or `fix/issue-123` — Bug fixes
- `docs/description` — Documentation only
- `refactor/description` — Code restructuring without behavior change

## Development Setup

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv sync --dev
make setup   # register git hooks (one-time per clone)
```

> **`make setup` is required** after every fresh clone. It configures git to use the
> pre-commit hook in `.githooks/`, which auto-formats and lints staged Python files.
> Without it, the hook never runs and bad code can slip through locally (CI will still
> catch it, but you'll get a surprise red build).
>
> Run `make check-setup` at any time to verify your environment is ready.

If you open the checkout in Claude Code, the project hooks in `.claude/settings.json` also set
`core.hooksPath` to `.githooks` when you send a prompt, and format each Python file in the checkout
after Claude edits it. The formatter needs `python3` on your `PATH` and the environment that
`uv sync --dev` creates in that checkout; without them, it does nothing. Run `uv sync --dev` in each
new worktree too.

## Running Tests

```bash
uv run pytest tests/ -v --cov=claude_discord
```

All tests must pass before submitting a PR.

A single test that runs longer than 5 minutes is treated as stuck. pytest prints the line it is
at, and what it is waiting for, then ends the run. Look for `Timeout (0:05:00)!` in the CI log;
the test is the last one named above it.

### Console browser tests

CI runs every `tests/*.browser.cjs` file, and a failure blocks the merge (`console-browser`). With
the packages from the next section installed, run one file or all of them:

```bash
node --test tests/console_phone_squeeze.browser.cjs
tests/run_browser_tests.sh
```

A file that fails is run once more on its own. Failing twice fails the check; failing once shows a
warning on the pull request.

`console_phone_squeeze` opens every view on a small phone with more content than fits. When you add
a row above a list, give it `flex-shrink: 0`: a row that scrolls sideways has no minimum height, and
a long list squeezes it away.

### Console accessibility check

If you change the Console's markup, styles, keyboard handling or list updates, run the
browser check that CI runs as `console-accessibility`. CI uses Node 22:

```bash
npm install --no-save --ignore-scripts playwright@1.63.0 axe-core@4.14.1
./node_modules/.bin/playwright install --with-deps chromium
node --test tests/console_accessibility.browser.cjs
```

It opens the README screenshot screens (Focus, the thread tree and the phone layout) with sample
data in English and Japanese, and fails on low text contrast, on the axe-core structure and label
rules listed in `tests/console_a11y/`, and on controls smaller than 24px (44px on screens 700px
wide or narrower). Separate tests cover keyboard focus, phone controls and
[pausing list updates](docs/console.md#pause-list-updates). It does not measure the contrast of
control borders or focus rings, so check those by eye. To add a check, put a `.cjs` file in
`tests/console_a11y/`; it is picked up automatically. `node_modules/` is not in
`.gitignore`; leave it out of your commit.

## Testing Against a Live Bot (dev worktree mode)

Unit tests do not cover everything a Discord surface does. If you run a bot from this
repository, you can point it at a worktree so it loads your branch instead of the main
tree — no reinstall, no editable-install juggling:

```bash
git worktree add ../wt-my-feature -b feature/my-feature
cd ../wt-my-feature
make dev-on    # write ~/.ccdb-dev-worktree and restart the bot
# ... exercise the change on Discord ...
make dev-off   # remove the marker and restart back onto the main tree
make drift     # is the bot running the newest code on origin/main?
```

`make dev-on` writes the worktree path to `~/.ccdb-dev-worktree`; the import hook that
`scripts/pre-start.sh` installs reads that marker and redirects `claude_discord` /
`claude_code_core` imports to the worktree. `dev-on` / `dev-off` restart a systemd unit
named `discord-bot` — adjust the Makefile if your deployment differs.

**Nothing expires dev mode.** A forgotten `make dev-on` keeps a side branch in production
indefinitely, while every merged PR *appears* to deploy and does not. `make drift`
(`scripts/check-deploy-drift.sh`) answers that: it names the worktree and branch, says
whether that commit is an ancestor of `origin/main`, counts how many merged commits are
therefore not running, and reports how long dev mode has been on. It compares against the
remote ref rather than a local `main`, which may itself be stale. `pre-start.sh` prints
the same report on every boot.

**Main-tree mode goes stale too.** Answering only the dev-worktree question and returning
`OK` for everything else would be a guard that reports on the case it was written for and
waves the rest through. The checkout is only pulled by `pre-start.sh`, so a bot that has
not restarted keeps serving whatever was merged before it booted — and that is silent in
exactly the same way: the tree says `main` and every `git pull` keeps succeeding. So
`make drift` also compares the *running process* against `origin/main`. The honest measure
is not "is the checkout behind" (a pull without a restart changes nothing) but "which
commits landed after the bot started", taken from the service's `ActiveEnterTimestamp`;
it then reports how long the **oldest** of those has been waiting, which is the length of
the actual wait rather than the age of the newest commit. Because restarts are batched
deliberately — an in-flight session does not survive one — it reports from day one but
only fails past `CCDB_STALE_DAYS` (default `3`). A machine without systemd, or a unit it
cannot read, says so rather than silently passing. `CCDB_SERVICE` overrides the unit name
(default `discord-bot`).

**Only commits a restart would actually change are counted.** A restart kills every
in-flight session, so an alert that asks for one had better be worth it — and when it is
not, the operator declines and the check stays red for days until nobody reads it. A
commit that touches only `docs/`, `tests/`, `examples/`, `.github/`, `LICENSE` or a
top-level `*.md` cannot change one bit of what the bot does, and neither can a Dependabot
bump that changes only `uv.lock` and labels every updated dependency
`dependency-type: direct:development`. Both are skipped, and the reported age comes from
the oldest commit that *does* need a restart. Everything else counts, including a commit
whose file list cannot be read: unclassifiable has to mean "counts", never "assume it is
harmless".

Exit codes: `0` running the newest code, or dev mode on already-merged code; `1` drift —
dev mode on unmerged code, or merged commits undeployed past the threshold; `2` dev mode
configured but unusable, the marker points nowhere (the hook silently falls back to the
main tree).

Before switching back, check `.env`: a value only your branch understands falls back to a
default on the main tree, which changes behaviour without erroring.

## Code Style

- **Formatter**: `ruff format`
- **Linter**: `ruff check`
- **Type hints**: Required on all function signatures
- **Python**: 3.12+ (use `from __future__ import annotations` for modern syntax)

```bash
uv run ruff check claude_discord/
uv run ruff format claude_discord/
```

## Creating Discord Threads

Every `create_thread()` call must pass the shared auto-archive window:

```python
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

thread = await channel.create_thread(
    name=name,
    auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
)
```

Discord fixes the window when the thread is created and defaults to a short one. An archived
thread leaves the channel's thread list, so a conversation the user still considers open looks
deleted. `tests/test_thread_policy.py` scans both `claude_discord/` and the example Cogs in
`examples/ebibot/cogs/`, and fails when a call site omits the keyword or hardcodes a number
instead of using the constant. The rule is about Discord's behaviour, not about which package the
call lives in, so a custom Cog is held to it too.

## Personal Detail Stays Out of Shipped Source

This repository is public, and `examples/ebibot/` is a real instance's configuration — which makes
it the place where personal detail leaks in. A docstring explaining *why* a Cog exists is the most
natural thing in the world to write, and the natural way to write it is to name the person whose
workflow it serves.

`tests/test_no_personal_identifiers.py` scans `claude_discord/`, `claude_code_core/`,
`claude_teams/` and `examples/`, and fails when shipped source names a real person. The check is
deliberately narrow — names, not topics. A broad "no Japanese" rule, or a list of tools someone
might use, produces false positives that get suppressed, and a suppressed guard is not a guard.

When a feature genuinely needs one person's conventions, point at them from outside the repository
rather than embedding them. `ThreadCompletionCog` is the reference pattern: the Cog keeps the
generic half (batching, session and transcript resolution, the manifest) and reads the
instance-specific instructions from the file named by `THREAD_COMPLETION_PROMPT_FILE`. An
unreadable path falls back to a generic prompt rather than dropping the work.

## Project Structure

- `claude_code_core/` — Backend-agnostic core library: `SessionBackend` protocol, `ClaudeRunner`, `CodexRunner`, `create_backend()` factory, parser, types, SQLite models
- `claude_discord/claude/` — Re-exports from `claude_code_core` for backward compatibility
- `claude_discord/cogs/` — Discord.py Cogs (chat, skill command, webhook trigger, auto-upgrade)
- `claude_discord/database/` — SQLite session and notification persistence
- `claude_discord/discord_ui/` — Discord UI components (status, chunker, embeds)
- `claude_discord/console/` — Authenticated Console API, conversation storage, message search and optional Workspace integration; `static/` contains the web client. See the [console guide](docs/console.md)
- `claude_discord/jobs/` — Private command jobs and the `ccdb jobs` command. See [private jobs](docs/private-jobs.md)
- `claude_discord/ext/` — Optional extensions (REST API server — requires aiohttp)
- `tests/` — pytest test suite

## Submitting Changes

1. Fork the repo and create a feature branch
2. Write tests for new functionality
3. Run locally before pushing (the same commands CI runs):
   ```bash
   uv run ruff check claude_discord/ claude_teams/
   uv run ruff format --check claude_discord/ claude_teams/
   uv run pyright claude_discord/ claude_teams/
   uv run pytest tests/ --cov=claude_discord --cov-branch --cov-fail-under=75
   ```
4. Submit a PR that closes an issue (`Closes #123`) with a clear description of what and why
5. CI runs after a maintainer approves the run — all checks must pass

## Versioning

This project uses automatic versioning — **you never need to manually bump the version** for regular contributions.

- **Automatic patch release**: Each eligible merge to `main` triggers an automatic patch version increment (e.g., `1.3.0` → `1.3.1`), and merging that bump publishes it as a tagged GitHub Release (`v1.3.1`) with generated notes. Release announcements run for minor and major releases. Edit documentation in English. [Translation sync](docs/translation-sync.md) tracks English changes independently of releases. The bump does not land on `main` directly — the `issue-driven-main` ruleset has an empty bypass list, so the workflow opens an `auto/bump-v<version>` PR (with an issue of its own, because the ruleset requires every PR to close one) and that PR is merged like any other. Later merges share the open bump PR. If the release stalls, see [How the workflow checks an open bump PR](docs/merge-events.md#how-the-workflow-checks-an-open-bump-pr).
- **Manual minor/major release**: To cut a minor or major release (e.g., `1.4.0`), update `pyproject.toml` and `CHANGELOG.md` manually, run `uv lock` so the editable entry in `uv.lock` carries the same version, then include `[release]` in your PR title. This tags and publishes the current version as a GitHub Release without bumping the patch.
- **Clean-machine test**: A minor or major release needs a passing [`clean-install`](docs/clean-install-test.md) check. It follows the README on a new machine, uses the Console, restarts it, upgrades from the previous release and rolls back. The release workflow does not tag `x.y.0` without it.

## Adding a New Cog

1. Create `claude_discord/cogs/your_cog.py`
2. Use `_run_helper.run_claude_with_config(RunConfig(...))` for Claude CLI execution
   (The legacy `run_claude_in_thread()` shim is still available but prefer `run_claude_with_config`)
3. Export from `claude_discord/cogs/__init__.py`
4. Add to `claude_discord/__init__.py` public API
5. Write tests in `tests/test_your_cog.py`

## A Note on AI-Generated Code

This project was written by Claude Code. If you use Claude Code or other AI tools to contribute, that's perfectly fine — just make sure the code works, is tested, and makes sense.
