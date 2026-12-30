# Secret isolation: run agents as a separate OS user

By default the relay and every agent CLI it starts run as the **same OS user**. The relay removes
its own credentials from the child environment (`claude_code_core/child_env.py`), but that is an
environment boundary, not an operating-system one. A shell running as the relay's user can still:

- read the relay's **start-up environment** from `/proc/<relay pid>/environ`, which is not changed
  by removing variables from `os.environ`. In a container where the relay is PID 1, that is
  `/proc/1/environ`, and it holds whatever the platform injected: bot tokens, database passwords,
  and in a cloud container the managed-identity header that turns into the relay's cloud
  permissions;
- read the relay user's **git and CLI credentials**: `~/.git-credentials`, `~/.config/gh`,
  `~/.aws`, `~/.azure`, a `.env` next to the relay;
- inherit any token the operator exported to the relay and did not think to strip.

`CCDB_AGENT_USER` closes these routes for every CLI backend (Claude Code, Codex, `local`, pi, agy)
at once, in every execution environment. It is **off by default**; nothing about a launch changes
until it is set.

## What it does

When `CCDB_AGENT_USER` is set, every launch goes through three steps inside `prepare_launch()`:

1. **The environment becomes an allowlist.** Only the names below, the `LC_*` locale variables
   and the names in `CCDB_AGENT_ENV_ALLOW` reach the CLI. Everything else is dropped, whether or
   not anyone remembered to list it. `HOME`, `USER` and `LOGNAME` are set to the agent user's.
2. **The execution environment runs as usual** (`host`, `native`, `bwrap`, `container`, `ssh`, see
   [execution-environments.md](execution-environments.md)), on the filtered environment.
3. **The launch is wrapped in `setpriv`** (util-linux): the CLI, or the `bwrap` sandbox around it,
   runs as the agent's uid and gid with no supplementary groups, no inheritable capabilities and
   `no_new_privs` (so `sudo` and setuid binaries cannot raise it back). `setpriv` execs, so the
   pid the relay holds is the CLI's own, and Stop works as before.

The kernel then does the rest: `/proc/<pid>/environ` of a process owned by another uid is not
readable (mode `0400` plus the ptrace access check), and files under a private (`0700`) relay home
are out of reach, for the CLI and for every process it starts.

| Allowed by default | Why |
|---|---|
| `PATH`, `LANG`, `LANGUAGE`, `LC_*`, `TZ`, `TERM`, `COLORTERM`, `NO_COLOR`, `TMPDIR` | Needed to start any CLI |
| `DISCORD_THREAD_ID`, `CCDB_API_URL`, `CCDB_API_SECRET` | The thread's own control plane: the agent is meant to call the relay's REST API |
| `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` | Set by the Claude runner |
| `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `PI_CODING_AGENT_DIR` | The state directory an account pool chose (a path, not a secret) |

Model-provider settings are **not** allowed by default. A deployment that configures its model
through variables lists them, for example
`CCDB_AGENT_ENV_ALLOW=ANTHROPIC_MODEL,CLAUDE_CODE_USE_VERTEX,ANTHROPIC_VERTEX_*` (a trailing `*`
allows a prefix). Listing a credential here (`ANTHROPIC_API_KEY`) hands it to the agent; see
[what is not covered](#what-is-not-covered).

## Configuration

Read from the relay's environment on every spawn. Nothing in Discord, Teams or the Console can
change these values.

| Variable | Default | Meaning |
|---|---|---|
| `CCDB_AGENT_USER` | unset (off) | User name or numeric uid every CLI runs as. Must not be root or the relay's own user |
| `CCDB_AGENT_GROUP` | the user's primary group | Group name or numeric gid. Required for a numeric uid with no passwd entry |
| `CCDB_AGENT_HOME` | the user's home from passwd | `HOME` for the agent. Must exist and be writable by the agent |
| `CCDB_AGENT_ENV_ALLOW` | unset | Comma-separated extra variable names; `NAME_*` allows a prefix |
| `CCDB_AGENT_SETPRIV_BIN` | `setpriv` | Path to util-linux `setpriv` |

## Requirements, checked before every turn

A malformed value refuses **every** turn with one sentence that names it. A layout the agent could
see through refuses the turn. Neither ever falls back to running the CLI as the relay's user,
because that is exactly what the operator ruled out.

- **Linux**, with `setpriv` available to the relay.
- **The relay can switch users**: it runs as root, or holds `CAP_SETUID`, `CAP_SETGID` and
  `CAP_KILL` (the last one so Stop can still end a process owned by another uid).
- One probe, run **as the agent**, before each spawn checks:
  - the working directory exists and the agent can write it;
  - the agent's home exists and the agent can write it;
  - the command `setpriv` will exec (the CLI, or `bwrap`) is executable by the agent. A CLI
    installed under the relay user's home is not; install it system-wide (`/usr/local/bin`) or
    under the agent's home;
  - **the relay user's home is not enterable by the agent.** If it were, any credential file in it
    with ordinary permissions would be readable. Make it private (`chmod 700`);
  - the agent's state directory (`~/.claude`, `CODEX_HOME`, ...) is writable by the agent. For the
    `local` backend, point `CCDB_LOCAL_CODEX_HOME` at a directory the agent owns; the relay still
    rewrites and re-verifies its `config.toml` before every spawn.

[Anonymized conversations](anonymize-contexts.md) are not supported together with
`CCDB_AGENT_USER`: their turns are refused before anything is sent.

## A container deployment

This is the layout the feature was designed for: one container, the relay as root, the agent as
an unprivileged user.

```dockerfile
RUN useradd --create-home --uid 1001 agent \
 && install -d -o agent -g agent -m 0700 /work \
 && chmod 0700 /root
# Install the CLIs where the agent can run them (/usr/local), not under /root.
ENV CCDB_AGENT_USER=agent
```

- The platform injects the relay's secrets as environment variables (Key Vault references,
  Secret Manager, ECS secrets). Only the relay, uid 0, can read them back from `/proc/1/environ`.
- The agent signs in to its model as itself: its CLI credential lives in `/home/agent/.claude`
  (or the account-pool profile you point `CLAUDE_CONFIG_DIR` at, owned by `agent`).
- Working directories (`/work/...`) belong to `agent`. When the relay itself runs git in them, it
  must not trust their configuration; see the next section.

## Git credentials stay with the relay

With isolation on, the agent has no git credential: none in its environment, none in its home, and
the relay's own are unreadable. It can commit locally, and asks the relay to push:

```bash
curl -s -X POST "$CCDB_API_URL/api/git/push" -H "Authorization: Bearer $CCDB_API_SECRET" \
  -H "Content-Type: application/json" \
  -d '{"path": "/work/repo", "branch": "feat/issue-12-fix"}'   # "remote" optional: origin
```

The relay authenticates with **its own** git credential configuration (a credential helper, a
token in its private home), which the agent never sees. The obvious implementation, running
`git push` as the relay inside the agent's repository, would execute whatever the agent wrote into
that repository's `.git/config` and hooks (`core.fsmonitor`, `core.sshCommand`,
`credential.helper`, `pre-push`, `url.*.insteadOf`) with the relay's privileges. So the relay never
runs git there:

1. **As the agent**, `git bundle create - refs/heads/<branch>` writes the branch to a file the
   relay opened. Whatever the repository's configuration does, it does as the agent.
2. **As the relay**, in a bare mirror it owns, the bundle is fetched with object checking on. A
   bundle is data, like a fetch from an untrusted remote.
3. **As the relay**, the commit is pushed from the mirror, never forced, to `refs/heads/<branch>`
   only, and only to a remote URL that starts with an allowed prefix.

| Variable | Default | Meaning |
|---|---|---|
| `CCDB_GIT_PUSH_REMOTES` | unset (off) | Comma-separated URL prefixes the relay may push to, for example `https://github.com/your-org/` |
| `CCDB_GIT_PUSH_PROTECTED` | `main,master` | Branches the endpoint refuses to push to. Protect them on the remote as well |
| `CCDB_GIT_PUSH_MIRROR_DIR` | `$XDG_STATE_HOME/ccdb/git-push` | The relay-owned mirrors |
| `CCDB_GIT_PUSH_MAX_BUNDLE_MB` | `512` | Largest branch accepted |

Answers: `200` with the pushed commit; `403` for a refused branch name, protected branch or remote
(including a URL with a user name or credential in it, or a remote helper such as `ext::`); `404`
when `CCDB_GIT_PUSH_REMOTES` is unset; `409` without `CCDB_AGENT_USER` (the agent would already
hold the relay's credentials, so the endpoint would add nothing); `502` when git fails. Opening a
pull request is the git host's API and stays outside the relay: use a token scoped to that, or let
the platform do it.

## What is not covered

- **The agent's own model credential.** A CLI that signs in with a subscription keeps its OAuth
  credential in its state directory and must be able to refresh it, so the agent can read the
  credential of the account it runs as. That is the agent's own identity, not the relay's; give
  each deployment its own account. An API key or managed-identity token for the model can instead
  be held by a local proxy on the relay side (issue #1615).
- **The network.** The agent can reach whatever the host can, including the relay's REST API on
  loopback (on purpose: that is how it calls the relay, with `CCDB_API_SECRET`) and a cloud
  metadata endpoint. Azure Container Apps' identity endpoint requires the `IDENTITY_HEADER` value,
  which the agent no longer has; a VM's IMDS (`169.254.169.254`) requires no secret and needs a
  firewall rule by uid (`nftables` `meta skuid`) to block.
- **Files readable by every user.** Anything world-readable outside the relay's home (a `.env`
  with mode `0644` in `/opt`) stays readable. The probe checks the relay's home only.
- **Relay-internal helper calls** that run a CLI outside the runners (thread title suggestions,
  Console helpers) are not wrapped; they run without tools.
- **`ssh`**: the remote login user is the boundary. The environment is still filtered, but there is
  nothing local to switch.
- **`bwrap` and `container` placeholders.** Their preflight creates missing protected config files
  in the state directory as the relay's user. Create the agent's state directory as the agent
  before the first sandboxed run.

## Verifying a deployment

`tests/test_secret_isolation_e2e.py` is the reference check and runs in CI as root: a real relay
process with secrets in its start-up environment and git credentials in its home starts a CLI as
another user, and the CLI and its grandchild try `/proc/<relay>/environ`, `/proc/1/environ`,
`~/.git-credentials`, `~/.config/gh/hosts.yml`, `git credential fill` and their environment. Every
route is refused. The same run without `CCDB_AGENT_USER` reads all of them, which shows the check
can see a leak.

On a deployment, run one turn and ask the agent to run `id -u`, `env`,
`cat /proc/1/environ` (or `/proc/<relay pid>/environ`) and `ls ~root`. The uid is the agent's, the
environment holds only the allowlist, and the last two fail with `Permission denied`.

## Design

See [ADR-0031](adr/0031-run-agents-as-a-separate-os-user-to-isolate-relay-secrets.md).
