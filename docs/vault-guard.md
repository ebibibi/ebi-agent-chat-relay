# Protect session notes at turn end

The Relay uses the Console's Workspace discovery. Set `EBI_WORKSPACE_NOTES_FOLDER`
to the absolute path of the primary Git checkout containing `02_Contexts/`, or use
the existing Workspace notes-folder setting under the service account. Install the
updated Relay and restart it during a maintenance window. No migration is needed.
An unconfigured Workspace, a non-Git folder and unrelated repositories need no changes.

At turn end the Relay checks local `session/<thread-id>` and
`session/<thread-id>-<label>` branches, including those without a checkout.
It compares their history with the configured checkout's HEAD. It also checks
linked checkouts for staged, unstaged and non-ignored untracked files.
The Relay posts a notice even when worktree cleanup is disabled. Each result below
blocks evidence-based completion and automatic closure. Cleanup keeps affected
checkouts. Manual completion remains available.

| Result | What the Relay found | Notice |
|---|---|---|
| `vault_dirty` | A session checkout has uncommitted changes. | Vault review required |
| `vault_queued` | Every pending session tip has a delivery request. | Vault delivery pending |
| `vault_partial` | Only some pending tips have requests. | Vault review required |
| `vault_unmerged` | No pending tip has a request. | Vault review required |
| `vault_unverified` | Git could not verify the notes. | Vault review required |

To verify, use a disposable configured Workspace and a test thread. Create a
labelled session checkout, add a note and end a turn. Expect a warning. Commit
there and expect another warning. If a delivery service submits the only pending
tip, expect an informational **Vault delivery pending** notice instead.
After integration a clean checkout should no longer block completion.

For recovery, inspect `git worktree list`, `git status` in the linked checkout,
and `git log HEAD..session/<thread-id>` in the primary checkout (include the
label where applicable). Preserve edits before integrating and verify the notes
in the primary checkout. A push alone does not clear the guard. Squash or
cherry-pick can leave a warning because commit ancestry differs. Review these
cases manually. The guard neither fetches nor merges. Remote-only branches and
edits on unrelated branches are outside its scope.

A local delivery service can advertise a submitted commit by setting
`refs/vault-ready/<full-commit-id>` to that exact commit. Workspace uses the same convention under
`refs/ebi-workspace/ready/`. A request moved to `refs/ebi-workspace/review/`
requires review and no longer counts as queued. The Relay reads
these refs only. A request proves neither service health nor integration.
Check the consumer before registering a wait. For local-only repositories
with Workspace managed delivery enabled, follow the installed SAVE.md
instructions to deliver eligible commits directly and verify their contents.
