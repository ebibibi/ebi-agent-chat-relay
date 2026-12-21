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
A tip also counts as integrated when every one of its commits was applied under another
commit ID, or when each line it added or removed is reflected at the checkout's HEAD.
Merge conflicts, binary differences and very large changes are not guessed at.

Each result below blocks evidence-based completion and automatic closure, even when
worktree cleanup is disabled. Manual completion remains available. Cleanup uses a
stricter test: it keeps a checkout with uncommitted changes or a tip missing from the
primary checkout's history.

| Result | What the Relay found | At turn end |
|---|---|---|
| `vault_dirty` | A session checkout has uncommitted changes. | New leftovers go to the agent once |
| `vault_queued` | Every pending session tip has a delivery request. | Log only |
| `vault_partial` | Only some pending tips have requests. | New leftovers go to the agent once |
| `vault_unmerged` | No pending tip has a request. | New leftovers go to the agent once |
| `vault_unverified` | Git could not verify the notes. | Log only |

The conversation shows no warning about any of these. When a turn ends normally and
leaves new notes behind, the same agent gets one automatic continuation that names the
branches and asks it to save, deliver and verify them. The agent is told to leave
intentional work in progress alone and to ask the person only about a real decision.

- Notes that were already outstanding when the Relay first ran the conversation after a
  restart start no continuation. Find them in the service log (`Vault check for thread`).
- The same leftover is handed over once. A stopped or failed turn is not continued.
  The next normal turn covers its notes.
- API callers that wait for the final reply get that reply without a continuation.

To verify, use a disposable configured Workspace and a test thread. Create a labelled
session checkout, add a note and end a turn. Expect one automatic continuation and no
warning. If the note stays there, the next turn starts no second continuation. After
integration a clean checkout should no longer block completion.

For recovery, inspect `git worktree list`, `git status` in the linked checkout,
and `git log HEAD..session/<thread-id>` in the primary checkout (include the
label where applicable). Preserve edits before integrating and verify the notes
in the primary checkout. A push alone does not clear the guard. A squash or cherry-pick
clears it only while its text is still there. Later edits to the same lines can keep the
result, so review these cases manually. The guard neither fetches nor merges. Remote-only
branches and edits on unrelated branches are outside its scope.

A local delivery service can advertise a submitted commit by setting
`refs/vault-ready/<full-commit-id>` to that exact commit. Workspace uses the same convention under
`refs/ebi-workspace/ready/`. A request moved to `refs/ebi-workspace/review/`
requires review and no longer counts as queued. The Relay reads
these refs only. A request proves neither service health nor integration.
Check the consumer before registering a wait. For local-only repositories
with Workspace managed delivery enabled, follow the installed SAVE.md
instructions to deliver eligible commits directly and verify their contents.
