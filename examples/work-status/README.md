# 作業状況 / Work status

Open a title to go directly to the item in Focus. The three numbers show all open work,
items awaiting a decision and running items. Expand a status heading for its recent work.
The board uses the Console language. The menu title is always bilingual.

## Install on a development relay

1. Use a Console with [pull boards](../../docs/board-providers.md) and a page repository.
   Check that the slug `work-status` is free. An installed provider can hide a pushed page.
2. Review and copy only `work_status.py` into an operator-controlled directory outside
   the checkout, vault, uploads and agent-writable locations. Set `CCDB_BOARD_PROVIDERS_DIR`
   to its absolute path. Providers run with full relay privileges at import and setup,
   even with the preview off. Never point this setting at a shared examples directory.
3. Restart the development relay, enable **Development preview → Board pages** and open
   `/#page/work-status`. To uninstall, remove the copied file and restart the development relay.

## What the counts mean

- Each read uses one `await ctx.items()` snapshot. Each Console item ID counts once.
  A running thread with outstanding questions counts as running. The decision count uses
  the waiting status. It cannot tell how many unanswered cards are inside a thread.
- Done, someday and standing conversations are excluded. Completion candidates remain
  open until confirmed. Snoozed work and deferred decisions appear under Deferred.
  Queued and job waits split out of Idle. Unknown statuses appear under Other.
- Counts include all matching items. Each section links to the latest 30 by last activity.
  Use Focus for older work. Links accept current thread and capture IDs only.
  The menu count updates after reading the page.
- Titles can be sensitive. Only enable this where Console viewers may see work titles.
  Labels show up to 80 characters as plain text. The board omits notes, paths, card
  bodies and transcripts. It adds no storage, actions, scripts or network calls.

## Check with synthetic data

From the repository root, run `uv run pytest tests/test_work_status_example.py`.
For the optional browser checks, install Chromium for Playwright, then run
`WORK_STATUS_SHOTS=/absolute/output/directory uv run --with playwright pytest tests/test_work_status_example.py`.
The checks use a temporary Console, restrict browser requests to that server and exercise
Focus navigation at desktop and phone widths.
