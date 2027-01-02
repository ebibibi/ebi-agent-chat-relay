# Optional Workspace delivery

Console works without Workspace. Workspace can also run independently with
its own documented local delivery or an external consumer. This integration
only schedules a trusted installed plugin's queue consumer on POSIX. It
uses Bash, Python 3 and Git. No AI session or separate scheduling service
is involved. The installation and the notes repository (including Git
configuration and hooks) must be trusted by the service account.

## Switch it on from the screen

In **🗓 Schedules → Standard jobs → File notes**, press **Switch on**. The Console offers this when

- `CCDB_WORKSPACE_CONSUMER` is not set,
- Claude Code (user scope) or Codex has the plugin installed and enabled, outside the notes folder,
  and only the Console's user and root can change its files,
- the plugin answers that it supports this and that the notes folder is ready, and
- no other consumer finished a run in the last 15 minutes.

The Console asks by running the plugin's `scripts/deliver.sh readiness`, which only reads. An
installation that does not know the question, or lacks the `consume` feature, counts as an older
version. Each run then calls `deliver.sh consume`, with the same results as `drain` below. With a plugin that lists the
`contexts` feature, the owner can choose `consume --contexts`, which also brings in new contexts and their
`AGENTS.md`; otherwise those wait for review. Only known codes from the answer reach the
browser, never its text or a path, and the browser never sends one. The installation is looked up for
every run, so a plugin update needs no restart.

The job files what conversations submit. Whether they submit is decided by the plugin, which can tell
that a consumer is running; see its SAVE.md. The Console passes them no setting.

The rest of this page is for administrators who name the installation themselves.

## Choose one owner

1. Set `CCDB_WORKSPACE_CONSUMER=external` when something else files the notes.
   The Console then offers no switch and no manual run. When the variable is not
   set, nothing runs until the owner switches the job on.
2. For a handover, stop new submissions, finish existing deliveries with
   their original owner, then stop that writer and check that it is idle.
   Use one Console instance per repository. Console refuses to drain while
   legacy requests under `refs/vault-ready/` exist. An empty queue cannot
   prove another process is stopped. The plugin's lock only coordinates
   compatible plugin calls. Never run concurrent checkout writers.
3. Follow the installed plugin's SAVE.md preflight. Use a dedicated primary
   Git checkout with a configured commit identity. Set these **service
   startup** variables, using real absolute paths (no tilde expansion).

   | Variable | Value |
   | --- | --- |
   | `CCDB_WORKSPACE_CONSUMER` | `console` only after exclusive handover |
   | `CCDB_WORKSPACE_PLUGIN_ROOT` | Trusted installation containing `scripts/deliver.sh`, outside the notes repository |
   | `EBI_WORKSPACE_NOTES_FOLDER` | Canonical primary checkout directory |
   | `EBI_WORKSPACE_BRANCH` | Expected primary branch when the plugin cannot use the remote default |

   Keep the installation, its parent directories and the service PATH
   under administrator control. Use a dedicated, versioned installation.
   A CLI update can remove its previous cache directory while the service
   still depends on it. Keep the service installation outside that cache.
   Missing or invalid script or checkout paths at startup prevent registration.
   Correct them and restart Console. Console never searches client caches or
   accepts a command from a job.
4. Start Console and verify **Workspace delivery** is enabled and a fresh
   run succeeds. The default interval is 60 seconds with a 300-second
   timeout and zero immediate retries. The adapter cancels a stalled run
   after 290 seconds and reports it as unavailable. Check for a persisted pause.
   Only then configure submitting sessions for `EBI_WORKSPACE_DELIVERY=queue`
   per SAVE.md. Console passes `consumer` only to its subprocess.
   Never set consumer mode globally.

## Upgrade without losing the consumer

1. Stage the new provider in a separate directory and verify it against the
   release you trust. Test a queued submission in a disposable repository.
   Check that both the client and the consumer support the same queue format.
2. Pause new submissions. Let the current consumer finish outstanding work,
   then pause it and verify that no run is active. Keep the previous installation.
3. Point the service at the verified directory and restart Console. Run once
   and check the result and the provider’s activity record if supported.
   Verify a submission in the primary checkout before resuming normal use.
4. If verification fails, preserve queued requests and inspect partial results.
   Restore the previous provider only if it understands all outstanding requests.
   Keep a single consumer throughout the change.

## Interpret a run

The adapter invokes `bash "$CCDB_WORKSPACE_PLUGIN_ROOT/scripts/deliver.sh" drain`.
Only exit zero with JSON status `drained` produces success. This covers
the current batch. Earlier review requests may still exist. A hold, conflict or ownership
stop produces `pending` without a failure notification. An unavailable
consumer, abnormal exit, malformed response or adapter deadline produces
`failed` and uses the routine engine's failure notification policy.
Service logs record changes of state only, omitting paths and plugin output.

| Log state | Operator response |
| --- | --- |
| pending | Check for local edits, active operations or lock contention. Preserve edits. The next scheduled run can retry. |
| conflict | A new review request appeared during a pending batch, or the plugin reported a conflict or review condition. Preserve both versions and inspect individual submissions. |
| unavailable | Check paths, dependencies, branch, permissions, plugin compatibility and SAVE.md preflight. Treat malformed output and unknown outcomes as unverified. |
| stopped | The plugin declined execution or legacy reservations exist. Check ownership before resuming. |
| drained | Check each submitted tip and the actual note contents. |

Pausing in Console stops automatic runs. Manual runs remain possible.
Set `CCDB_WORKSPACE_CONSUMER=external` and restart Console before handing off to
another writer. Removing the setting also stops the job: the switch on the screen is
separate and starts off. After cancellation, timeout or interruption inspect repository
state and the plugin lock before resuming. Never clear a lock automatically.

## Bound each wait

This adapter creates no waits and never completes threads. Only wait after
a confirmed `queued` response with an active consumer. Retain the original
submitted commit ID. In the submitting environment run
`bash "$CCDB_WORKSPACE_PLUGIN_ROOT/scripts/deliver.sh" status "$tip"`
using the trusted installation available there. Retry only exit 8
(`waiting`) with a finite deadline, for example ten minutes. Stop on
consumer pause, unavailability, deadline or any other nonzero result.
Exit 1 includes review and missing submissions. On exit 0 with
`integrated_check_content`, verify the intended text in the primary
checkout for every tip. Preserve unverified work and report it separately.
Existing completion checks for both reservation namespaces remain in force.

## Compatibility test

Needs Ebi Workspace 2.5 or later. Tested with the release candidate 2.5.0-dev.11; 2.4.0 is reported as
too old. To include real plugin cases in the
test suite set `TEST_WORKSPACE_PLUGIN_ROOT` to a trusted absolute installation
path and run `uv run pytest tests/test_workspace_adapter.py tests/test_console_note_filing.py tests/test_console_builtin_routines.py tests/test_vault_guard.py`.
These cases use disposable local repositories and a temporary HOME.
