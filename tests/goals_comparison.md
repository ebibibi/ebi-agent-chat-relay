# Goals comparison (ADR-0048, step 4)

Use the project's test environment and Playwright with Chromium. Set NODE_PATH
if Playwright is installed outside the checkout.

```sh
mkdir -p .pytest_cache/{legacy,preview,compare}
GOALS_SHOT_DIR="$PWD/.pytest_cache/legacy" node --test tests/console_goal*.browser.cjs
GOAL_SHOTS="$PWD/.pytest_cache/preview" GOALS_COMPARE="$PWD/.pytest_cache/compare" \
  uv run pytest -qs tests/test_pull_goals.py tests/test_goals_comparison.py
```

Each comparison opens two fresh browser contexts against one temporary server
before any edits. The provider runs on the server. No saved board JSON or
production data is used. Compare the legacy and provider PNGs by mode and
viewport (1440×1000 or 390×844). Detail PNGs show the new action panel.
The HTTP cases run without a browser by default. Agent launches are intercepted.
A passing run does not authorize removing the legacy tests.

## Coverage by original file and test order

Browser modes refer to test_browser. Other names omit the test_ prefix.
Preview refers to test_pull_goals.py and its Playwright companion.
The last column lists behavior still needing a direct check or implementation.

| Original case | Provider checks | Remaining comparison |
| --- | --- | --- |
| goal_tasks 1 | tasks, running_task_opens_thread, preview seven-task list | Task controls in the collapsed summary |
| 2 | dashboard draft and save, start_and_suggest | Stalled reason, elapsed days, suggestion workspace and prompt |
| 3 | tree quick composer, start_and_suggest multiline payload | Single composer for saving and starting |
| 4 | phone detail bounds | Multiple long task rows |
| goal_tree 1 | metrics, placement_conflict, lost_thread, running_task_opens_thread | Deep expansion order, exclude and restore from UI |
| 2 | placement_conflict, browser stale edit and reload | Stale placement through the picker |
| 3 | dashboard with tree disabled | — |
| 4 | tree phone, first screen measurements | — |
| 5 | scopes check and follow once, preview independent running states | Mismatch copy, repeated clicks while running |
| 6 | scopes refresh at two levels, preview scope isolation | Confirmation and cancellation before launch |
| 7 | lost_thread archived finish targets | No rebind, individual completion and bulk undo |
| 8 | preview whole and pillar requests, tree scoped ask | Folder note target |
| 9 | tree real image upload and image-only submission | Whole-note image request |
| 10 | phone tree ask and detail | Archived phone controls |
| 11 | metrics, tree engagement and progress | Unset values and milestone hover detail |
| 12 | tree filter persistence, metrics tally, running_task_opens_thread | Per-branch overrides and hidden counts |
| goals 1 | edit_and_order, placement_tags, empty, dashboard | Expand outside and unlinked branches |
| 2 | phone dashboard and placement_tags | Mobile header navigation |
| 3 | setup config saved and reloaded | — |
| 4 | start_and_suggest, edit_and_order, placement_tags | Header picker and back navigation |
| 5 | tree and dashboard redraw, selection, quick drafts | Picker search draft |
| 6 | running_task_opens_thread, placement_tags | Parent/child indentation, completed toggles, unlinked warning |
| 7 | preview inherited project and refused unlink | Context branch ordering |
| goals_dashboard 1 | dashboard, metrics, related link safety | Default after cutover and expansion persistence |
| 2 | dashboard phone and focus deep link | Counting basis |
| 3 | setup | Workspace unavailable copy |
| goals_dashboard_add 1 | empty add payload, focus, redraw and title | — |
| 2 | limit decline with zero requests, then accept once | — |
| 3 | dashboard switching drafts and ARIA state, preview quick redraw and dispatch | — |
| 4 | phone quick bounds, empty and limit submission | — |
