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
The baseline runs the HTTP regression cases. GOALS_COMPARE also enables the
browser comparisons and cutover assertions, including unresolved differences.
Run the full command above before evaluating parity. A green baseline alone
does not cover these cases. Agent launches are intercepted at the server boundary. The archive case
intercepts the done and reopen requests for two fictional threads. It checks
cancellation, both request sequences and whether the undo button can be
clicked immediately. The threads case checks the visible child count before
toggling completed rows and moving the parent to another goal.
A passing run does not authorize removing the legacy tests.

## Coverage by original file and test order

Browser modes refer to test_browser. Other names omit the test_ prefix.
Preview refers to test_pull_goals.py and its Playwright companion.
The last column distinguishes presentation changes from behavior still
under test. A named gap is a failing assertion on the comparison build.
The default landing page and navigation order belong to the later cutover.
The original five suites continue to check the existing navigation.

| Original case | Provider checks | Difference or open assertion |
| --- | --- | --- |
| goal_tasks 1 | tasks, running_task_opens_thread, preview seven-task list | Action panel replaces expanded card |
| 2 | dashboard draft and save, start_and_suggest, preview stalled_moves (14/30 days, prompt, workspace) | Separate task and thread forms |
| 3 | tree quick start, captured title, note, workspace, tags and rename | Thread starts from the row |
| 4 | tasks, seven tasks and three long visible rows on phone | — |
| goal_tree 1 | structure move, undo, nested folders, lost_thread rebind, placement_conflict | Gaps in excluded_subtree and exclude_confirmation |
| 2 | structure stale picker and reload, placement_conflict | — |
| 3 | dashboard with tree disabled | — |
| 4 | tree phone and first screen measurements | — |
| 5 | scopes, findings_and_running_scopes, preview independent running states | Mismatches use separate rows |
| 6 | scopes, repeated operations, preview confirmation and cancellation at both levels | — |
| 7 | lost_thread archived controls, archive cancel, preview individual and bulk completion with undo | — |
| 8 | preview whole and pillar requests, tree scoped ask, ask_project path and revision | — |
| 9 | tree real image uploads for pillar and whole note | — |
| 10 | phone tree ask and archive controls | — |
| 11 | metrics, tree engagement, progress and milestone bar | Gaps in missing_metric_label and metric_and_milestone_context |
| 12 | tree filter persistence, hidden count, branch override, metrics tally, running_task_opens_thread | — |
| goals 1 | edit_and_order, placement_tags, empty, branches outside and unlinked | Separate expandable section |
| 2 | branches phone header placement, bounds and navigation | Mobile picker loses focus during redraw |
| 3 | setup config saved and reloaded | — |
| 4 | start_and_suggest, edit_and_order, placement_tags, threads picker, branches header | Native placement select |
| 5 | tree and dashboard redraw, selection, quick drafts, structure search input | Mobile header focus as above |
| 6 | threads hierarchy, completed toggles, placement_tags | Gap in unplaced_activity_warning |
| 7 | structure inherited child order, preview inherited project and refused unlink | — |
| goals_dashboard 1 | dashboard, metrics, link safety, threads expansion, focus_order, focus_and_next_step, goal_progress_detail | Focus order, next action and activity counts missing. Default landing pending cutover |
| 2 | dashboard phone, focus deep link, metrics basis | Compact basis chip |
| 3 | setup, unavailable_workspace | Error message replaces guide |
| goals_dashboard_add 1 | empty payload, focus, redraw and title | Dialog replaces inline form |
| 2 | limit decline with zero requests, then accept once | — |
| 3 | dashboard switching drafts and ARIA state, quick redraw and captured goal-tagged thread start | — |
| 4 | phone quick bounds, empty and limit submission | — |
