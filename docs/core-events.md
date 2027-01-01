# Core events

Work that starts from something happening (a merge, a request to apply an upgrade, a
named trigger such as docs-sync) is a **core event**, not a Discord message
([ADR-0040](adr/0040-make-every-feature-work-the-same-on-every-frontend.md), #1844).
A Discord webhook message is one way to raise an event. The control plane and the
relay's own checks are others, so a deployment without Discord keeps its automation.

When a handler needs to show its work, it opens a conversation on the deployment's
primary frontend through the `FrontendRouter`: a Discord thread when Discord is
enabled, a Console conversation when it is not.

## Events the relay handles

| Kind | Name | Handled by | Raised by |
|---|---|---|---|
| `upgrade.requested` | (any) | `AutoUpgradeCog` | post-merge webhook message, `/upgrade`, `POST /api/events` |
| `upstream.advanced` | `origin/main` | `WebhookTriggerCog` with `upstream_trigger` | the auto-upgrade's own check of the upstream branch |
| `trigger` | the trigger's prefix, e.g. `🔄 docs-sync` | `WebhookTriggerCog` | webhook message, `POST /api/events`, `upstream.advanced` |
| `alert` | (any) | `EventInvestigationCog` | a channel watcher, `POST /api/events` |
| `job.failed` | the job's name | `EventInvestigationCog` | a channel watcher, `POST /api/events`, the Console for a [private job](private-jobs.md#when-a-job-fails) |
| `conversation.started` | the conversation's title | `ContextLinksCog` | the Ebi AI Console when a conversation opens (Discord uses its own thread-create event) |

`GET /api/events` lists the kinds this deployment handles and who handles them.

## Raising an event

```sh
curl -s -X POST "$CCDB_API_URL/api/events" -H "Content-Type: application/json" \
  -d '{"kind": "trigger", "name": "🔄 docs-sync", "text": "v5.5.0 was released"}'
```

- `kind` (required): a dotted lower-case name.
- `name`: selects one configured handler within the kind (a trigger's prefix).
- `text`: what happened. A trigger appends it to its server-side prompt as context; it
  never replaces the prompt.
- `data`: a JSON object with details.

The answer is `202 {"status": "accepted", "handlers": n}` once handlers have started,
or `404` when nothing in this deployment takes the event: a sender never mistakes a
dropped event for an accepted one. The route is on the loopback control plane only
and uses its authentication (`api_secret`), like every other control-plane route.

## Upgrades without Discord

An auto-upgrade configured with `git_checkout=True` checks `origin/main` itself when the
relay runs without Discord (`CCDB_FRONTENDS` has no `discord`):

- every `CCDB_UPGRADE_POLL_SECONDS` seconds (default `300`, minimum `30`, `0` turns it
  off); `UpgradeConfig.poll_seconds` overrides it, and a positive value turns the check
  on in a Discord deployment too;
- the first check after startup only records the baseline, so a restart never replays
  merges that were already handled;
- each later range opens a conversation titled with the trigger prefix, runs the
  same checkout pipeline as the webhook (fast-forward when no Python changed,
  otherwise reserve a quiet restart) and posts the outcome there; the restart notice
  after the restart is posted into the same conversation, which is then marked done;
- the range is then published as `upstream.advanced`, with the commit subjects.

A failed upgrade is reported in its conversation and not retried on every check; the
next merge or an `upgrade.requested` event tries again. A package upgrade that needs
approval (`upgrade_approval` / `restart_approval`) still needs Discord to approve it
(commands on every frontend come with #1845); without Discord it says so and stops.

In a Discord deployment nothing changes: the webhook runs the upgrade, no check runs,
and no `upstream.advanced` event is published, so a docs-sync trigger fed by the
webhook does not fire twice.

## Triggers on every merge

`WebhookTriggerCog(..., upstream_trigger="🔄 docs-sync")` fires that trigger for each
`upstream.advanced` event, with the merged range appended to its prompt. Ranges made only
of commits whose subject starts with one of `upstream_skip_prefixes` (default:
`[docs-sync]` and `chore: bump version`) do not fire it, so a trigger does not re-run on
its own merge. Unlike the post-merge workflow, it does not look for an already open
docs-sync pull request.

## Alerts and failed jobs

`EventInvestigationCog` starts an agent run for each configured kind. An
`Investigation` (kind, title, prompt, opening notice) is server-side; the event only fills
in `{text}`, `{name}` and the keys of `data`, and missing values read `unknown`. Values are
inserted once and never read as a template. `prompts` can give events of one source (`api`,
`discord`, `private-jobs`, ...) a prompt of their own. The same event is not investigated twice at
the same time. A consumer adds kinds with `register_investigation(bot, runner, components,
Investigation(...))`; the ebibot examples register `alert` and `job.failed` and keep
their Discord channel watchers as one more way to raise them:

```sh
curl -s -X POST "$CCDB_API_URL/api/events" -H "Content-Type: application/json" \
  -d '{"kind": "job.failed", "name": "nightly_backup",
       "data": {"job_id": "nightly_backup", "error": "exit 1", "schedule": "0 3 * * *"}}'
```

For a [private job](private-jobs.md) the Console raises the event itself, with `job_id`, `job_name`,
`error`, `schedule`, `status`, `trigger`, `run` and, when the command ended by itself, `exit_code`.

A run raised from a Discord message opens its thread under that message, as the
watchers always did. A run raised any other way opens a conversation under
`CCDB_EVENT_PARENT_ID` when the deployment sets one (a Teams channel id opens it in Teams),
otherwise on the primary frontend. Trigger runs (`WebhookTriggerCog`) follow the same rule.

## Scheduled notifications

`POST /api/schedule` delivers to the conversation its `channel_id` names, on any
frontend: a Console or Teams conversation gets a message, while a Discord channel or
thread gets the embed it always did. Without Discord, a notification with no target
(or one whose old Discord channel no longer resolves) opens its own conversation on the
primary frontend instead of failing. In a Discord deployment a notification without a
target still fails, as before.

`POST /api/notify` posts into the conversation its `channel_id` names (Console, Teams or
Discord). It answers `404` when a conversation the relay knew is gone, `403` when Discord
refuses access, and `500` for anything else. A sender that keeps one dedicated conversation
recreates it on 404/403 only, so relay trouble never opens a duplicate.

Without Discord (`CCDB_FRONTENDS=console,teams`) nothing a sender addresses to Discord is
dropped (#1868):

| Request | Where it lands |
|---|---|
| no `channel_id`, or an id that was never a conversation (a Discord channel from a job's settings) | the standing **🔔 Notifications** conversation on the Console, reused for every such notice; the answer carries `"rerouted": true` |
| `thread_name` | a new conversation with that title, as a thread on Discord |
| a conversation the relay knew (in `frontend_threads`) that is gone | `404`, so the sender recreates it |

The AI Lounge echo (`CCDB_LOUNGE_CHANNEL`, and collision-watch's line) goes to a standing
**💬 AI Lounge** conversation on the Console instead of a Discord channel. A deployment with
Discord keeps its channels exactly as before.

## Context links

When the Console opens a conversation (a new one, or a child from `/api/spawn`), it
publishes `conversation.started`. `ContextLinksCog` matches the title against its
configuration and posts the links as Markdown. Discord keeps using its thread-create event.

## Still Discord-only

Tracked in the [parity matrix](parity.md). `/fork`, `/resume` and `/sync-*` open Discord
threads only (#1870). A Teams conversation has no title, so no `conversation.started` is
raised for it.
Senders that today post to a Discord webhook (a scheduler reporting failed jobs, a monitor
posting alerts) must call `POST /api/events` to reach a deployment without Discord.
