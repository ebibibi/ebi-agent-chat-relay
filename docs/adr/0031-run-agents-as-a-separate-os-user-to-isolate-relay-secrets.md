---
type: adr
id: ADR-0031
title: Run agents as a separate OS user to keep the relay's secrets out of reach
decision: Add an opt-in agent identity (CCDB_AGENT_USER) that every launch passes through inside prepare_launch, orthogonal to the execution environment - an allowlisted environment, the agent's own HOME, and a setpriv privilege drop - and keep git credentials and model credentials on the relay side through separate, later components.
status: accepted
date: 2026-11-30
deciders: [Masahiko Ebi, Claude]
scope: repository
supersedes:
superseded_by:
---

# ADR-0031: Run agents as a separate OS user to keep the relay's secrets out of reach

## Context

The relay and the agent CLI run as the same OS user. `child_env.py` removes the relay's known
credentials from the child environment, and ADR-0008 lets the operator put the agent in a sandbox
(`bwrap`, `container`, `ssh`). Neither stops the following when the relay runs in a container that
the platform fills with secrets, which is how a relay is deployed on a cloud container service:

- **`/proc/<relay>/environ` is the start-up environment.** Removing a variable from `os.environ`
  does not change it, and any process with the same uid can read it. In a container the relay is
  often PID 1, so `cat /proc/1/environ` prints every injected secret, including the
  managed-identity header that lets the holder act as the relay in the cloud.
- **The relay user's files are the agent's files.** git credentials, `gh` tokens, cloud CLI caches
  and the relay's `.env` are readable by the agent under `host`, and `bwrap` hides them only by
  building an allowlisted `$HOME`, which does not help with `/proc` or with a container that has
  no `bwrap`.
- **A deny list misses names.** `STRIPPED_ENV_KEYS` lists the relay's own variables. A token the
  operator exported for some other purpose (`GH_TOKEN`, a database password) reaches the agent.

A relay shipped to another organisation must be able to say that the agent cannot read the relay's
secrets, and prove it.

## Options considered

### 1. Extend the deny list

Rejected. It cannot cover `/proc/<pid>/environ` or files at all, and it fails open on every name
nobody listed.

### 2. A sixth execution mode (`separate-user`)

Rejected. Isolation from the relay's secrets is needed *in addition* to a sandbox, not instead of
one: an operator who chose `bwrap` for filesystem confinement still needs `/proc/1/environ` closed.
As a mode it could not combine with `bwrap` or `container`, and a thread could select it away with
`/sandbox`.

### 3. An agent identity applied to every launch, orthogonal to the mode (chosen)

`prepare_launch()` already sees every CLI spawn from every runner (ADR-0008), so the identity is
applied there and no runner changes. Order matters and is fixed:

1. filter the environment to an allowlist and set the agent's `HOME` - *before* the mode, so
   `bwrap` binds the agent's home and a container is handed only allowlisted names;
2. let the mode preflight and transform as before;
3. probe the layout as the agent, then wrap the result in `setpriv` - *after* the mode, so the
   sandbox itself already runs as the agent. A container runtime is not wrapped (it needs the
   runtime's socket); the container is told to run as the agent's uid instead. `ssh` is not
   wrapped; the remote login user is the boundary.

### How the privilege drop is done

- **Python's `user=`/`group=` on `create_subprocess_exec`.** Rejected: five runners would each
  have to pass new keyword arguments, and a future runner that forgets is silently unisolated.
  Rewriting argv keeps the "an environment rewrites the launch" contract from ADR-0008.
- **`sudo -u`.** Rejected: needs a sudoers rule, resets or keeps the environment by its own
  policy, and starts a PAM session per turn.
- **`setpriv` from util-linux (chosen).** Present wherever util-linux is, execs (the pid is the
  CLI's, so Stop and stream handling are unchanged), and sets `--clear-groups`,
  `--inh-caps=-all` and `--no-new-privs` in one step.

## Decision

1. `CCDB_AGENT_USER` (with `CCDB_AGENT_GROUP`, `CCDB_AGENT_HOME`, `CCDB_AGENT_ENV_ALLOW`,
   `CCDB_AGENT_SETPRIV_BIN`) is read from the deployment environment only. Unset means off, and
   every launch is exactly what it was.
2. The child environment is an allowlist: what any CLI needs to start, what the runners set on
   purpose (thread id, control-plane URL and secret, state directory paths), `LC_*`, and the
   operator's list. `HOME`/`USER`/`LOGNAME` are the agent's.
3. Fail closed. A malformed value refuses every turn. Before each spawn the relay checks that it
   can switch (root, or `CAP_SETUID`+`CAP_SETGID`+`CAP_KILL`), and one probe run as the agent
   checks the working directory, the agent's home, the executable, the agent's state directory and
   that **the relay's home is not enterable by the agent**. Any failure refuses the turn in one
   sentence; nothing ever runs as the relay's user instead.
4. Proof is an automated test that needs root and runs in CI on a GitHub-hosted runner: a real
   relay process with secrets in its start-up environment and credentials in its home, a real
   child as another uid, and a grandchild, all trying every route. A control run without the
   setting must see the secrets, so the test can tell a leak from a broken probe.

### What goes in the engine, and what does not

The three parts of "keep the relay's secrets from the agent" are separable, and only the first is
in this change:

| Part | Where | Why |
|---|---|---|
| Separate uid, allowlisted environment | Engine, this ADR | Useful to every deployment, independent of cloud and git host |
| git credentials only on the relay side | Engine, `POST /api/git/push` (#1614) | Generic, but it must not run git as the relay inside an agent-controlled repository (its `.git/config` and hooks would execute with the relay's privileges): the relay has to read commits out as the agent and push from a repository it owns, to an operator-allowed remote. That is a component of its own |
| Model calls through a local credential proxy | Engine, issue #1615, when needed | The mechanism is generic, but the default deployment signs in with a CLI subscription whose OAuth refresh tokens rotate; proxying it would mean the relay taking over the CLI's refresh. It pays off for API-key and managed-identity deployments, so it is built with the first one |
| Which identity each cloud gives the runner, Key Vault wiring, image layout | Platform (not this repository) | Cloud-specific |

## Consequences

- An operator running a relay in a container can enable isolation with a user in the image and one
  variable. The model credential the agent signs in with remains readable by the agent; it is the
  agent's own identity, and a dedicated account per deployment keeps the blast radius there.
- The relay has to run as root (or with three capabilities) for the feature. Only the relay's own
  Python does; the agent never does.
- Working directories must be writable by the agent. A relay that creates worktrees as root has to
  create them owned by the agent (the platform's image does this for `/work`).
- One extra short probe process per turn when enabled. None when disabled.
- `container` and `bwrap` create placeholder config files in the state directory as the relay's
  user; the agent's state directory should be created as the agent before the first run
  (documented in `docs/secret-isolation.md`).
- Not covered and documented: the network (loopback services and a VM's IMDS), world-readable
  files outside the relay's home, and relay-internal helper calls that run a CLI without tools.

## Related

- ADR-0008 (execution environments), whose `prepare_launch()` this extends
- `docs/secret-isolation.md`, `docs/execution-environments.md`, `docs/SECURITY.md`
- Issues #1613 (this change), #1614 (relay-side git push), #1615 (model credential proxy)
