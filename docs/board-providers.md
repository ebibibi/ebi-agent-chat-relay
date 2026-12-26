# Write a pull board for the Console

A pull board computes the [same widgets as a pushed board](console-pages.md#board-pages-development-preview)
when a signed-in person opens the page. The Console draws the widgets and owns the controls.
Python runs with the relay's full privileges. Only install reviewed code in an absolute directory
controlled by the operator, outside the vault, checkout, upload area and agent-writable directories.
The development switch hides optional boards and stops ticks. **It does not prevent imports or setup.**

## Try the bundled Goals page

Open **Goals** or `/#goals`. The built-in board is available with Board pages off.
No environment variable or page registration is required. The reserved slug
`goals-preview` keeps earlier links and saved browser preferences working.
The Board pages switch still gates optional providers, push boards and daily follow-up.
With a connected goals note, the tree layout provides placement, checks, updates
and scoped questions. A flat dashboard remains available. Without a note,
use [Console goals](goals.md#start-with-console-alone).

The built-in board shares the [Focus capture box](goals.md#delegate-and-track-work).
When the `goal-request` action offers a `target` choice, its `goal_ids` array pairs each
label in `options` with an ID in the same order. Each ID is `g` followed by eight lowercase
hexadecimal digits. If the choice omits `goal_ids`, the Console keeps the board’s own
request form so older providers can resolve labels.

The **Manage** button loads controls for one node. An active pillar with completion criteria can
opt into daily follow-up when the tree and Board pages are enabled. It uses normal agent permissions and quota. Its prompt limits work to
research, drafts and scoped notes. This is a prompt instruction, not process isolation. The
Workspace pass reserves one due goal, defers busy or overlapping work and stops on a detected
scope change. Stop the schedule from Manage before disabling the preview if it should stay off.
The existing Goals service supplies thread briefs once. The board adds a placement picker.
Use `/#page/goals-preview/unlinked` for unplaced work.

The screenshots use temporary test notes. To reproduce both, install Playwright for Node with
Chromium and run `GOAL_SHOTS=/absolute/output/directory uv run pytest tests/test_pull_goals.py`
with Playwright on the Node module path. The browser only talks to the local test server.

[Desktop](images/goals-preview/desktop.png) · [Phone](images/goals-preview/phone.png)

## Install a provider

Set `CCDB_BOARD_PROVIDERS_DIR` to the trusted directory. Each top-level Python file can supply
one page. Files starting with an underscore and symlinks are skipped. Restart to load changes.
Choose a unique slug of up to 40 lowercase ASCII letters, digits and internal hyphens. An
installed page takes precedence over a pushed page of the same slug while enabled. It does
not replace the stored snapshot. Keep setup synchronous, short and free of side effects.

```python
class Inbox:
    slug = "inbox-size"
    title = "Inbox"

    async def board(self, ctx):
        size = len(await ctx.items())
        return {
            "schema": 1,
            "count": size,
            "actions": [{"id": "inspect", "label": ctx.tr("確認", "Inspect"), "token": str(size)}],
            "sections": [{"id": "main", "widgets": [
                {"type": "stat", "label": ctx.tr("件数", "Items"), "value": size},
                {"type": "buttons", "actions": ["inspect"]},
            ]}],
        }

    async def act(self, ctx, action):
        return [{"type": "toast", "text": action["token"] + " items"}]


def setup():
    return Inbox()
```

## Hooks and concurrency

- All hooks after setup are async. Keep reads side-effect free. Offload blocking work.
  A page has a ten-second refresh interval driven by Console polling and supports `since`.
  A failed board read yields the error state for that page.
- `ctx.language` is `ja` or `en`. `ctx.actor` comes from Console authentication for board actions.
  `await ctx.items()` and `await ctx.workspace()` return the current work items and snapshot.
  `await ctx.get(key)` and `await ctx.set(key, text)` access per-page settings.
- Use `await ctx.note(path)` and `await ctx.save(path, text, revision)` with a vault-relative
  Markdown path selected on the server. Use that note's revision as the action token.
  The server recomputes the declaration and checks fields before invoking `act(ctx, action)`.
  A stale token or conflicting save gives HTTP 409. Recheck at the point of mutation.
  Board forms show submission errors inline and keep the entered values. On a 409,
  the Console refreshes the board and asks the user to copy the draft and reopen the form.
  Use field `initial` for an edit form. Treat `action["values"]` as untrusted input.
- `await ctx.start(title=..., note=..., tags=[...], workspace_path=...)` uses Console capture
  and guarded start. Start only on an explicit request or a separately authorized schedule.
- An action named `detail/<node>` opens a panel using `detail(ctx, node)`, which returns a
  complete board. Its buttons are validated in that scope. Reserve `follow` for the runtime.
  Return a list of standard effects from `act`. For a confirmation's `action` or a toast's
  `undo`, use `ctx.follow(label, async_callback)`. The callback takes a new context and returns
  effects. It is single-use, bound to the person and page, expires after two minutes and
  disappears on restart. Capture only the arguments needed to repeat a guarded operation.
- Optional `placements(ctx)` returns `BoardSlots` from `claude_discord.console.board_slots`.
  Supply a map of node IDs to titles and work item IDs to `Placement(node, reason, token, brief)`.
  Use `ctx.tr(ja, en)` for labels and reasons. An optional provider attribute
  `titles = {"ja": "受信箱"}` overrides the default title for that language.
  If a choice has no row, pass `jump="unlinked"` (or another existing node ID)
  to Placement. The chip opens that row and the picker still writes the choice.
  The optional async writer receives item, node, token and actor. Recheck the token there.
  A poll gets the last finished placements at once and starts the next run, which a later poll
  brings. After a change made in the Console, or before the first run has finished, the board
  waits for that run, at most half a second.
  Keep private briefs out of the public menu. Placements and ticks have no browser identity.
- Optional `tick(ctx)` runs on the Workspace record pass with Board pages enabled. Check consent
  and scope each time. Persist reservations before starting work and avoid overlapping runs.

## Generate fixtures for the browser parity suite

From the project root, run the following against the temporary test vault. No running relay,
external account, browser or real Workspace is required for the JSON export.

```sh
GOAL_SAMPLE_DIR="$PWD/.scratch/sample" uv run pytest -q tests/test_pull_goals.py::test_tree
```

The test creates a synthetic goal note, one project, a capture, a running thread and a waiting
thread. It exports the authenticated HTTP responses from the real Goals provider in Japanese.

- Use `board.json` for the GET response, or its `board` property for the renderer.
- Use `pillar.json` and `folder.json` for the corresponding lazy `detail/<scope>` POST responses.
  Each contains `scope` and `panel`. Action IDs are local to a scope.
- Thread IDs `1` and `2` refer to mock live rows. Supply live thread and ranked decision data
  separately, as in `tests/pull_goals.cjs`. Revisions and timestamps come from temporary files.
  For tests that write, run inside the fixture with the live test client and fresh tokens.

### Inline actions and send controls

A tree node's optional `compose` is a declared form action ID. Its label opens one inline
form at a time and focuses its input. Use `submit` for the send button label and
`require_any` for an error message when every field is empty (including attachments).
Ctrl+Enter or Cmd+Enter submits outside IME composition. A toast can carry a decimal
`thread` string for a link that leaves the current board in place.

Goals uses `quick/p:<goal>` to start a tagged conversation. The separate `task`
action in the detail panel appends to a selected Workspace file. The top-level `ask`
targets the goals note. The same action in a node's scope targets that folder or pillar.
