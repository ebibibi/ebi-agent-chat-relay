# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for a security problem. Report it privately through
GitHub's [private vulnerability reporting](https://github.com/ebibibi/ebi-agent-chat-relay/security/advisories/new)
(the "Report a vulnerability" button on the Security tab).

Include what an attacker can do, the configuration it needs (frontend, backend, execution
environment) and steps to reproduce. The discussion happens in the private advisory; the fix ships
as a normal release, and the advisory is published once a fixed version is available. Reporters
are credited in the advisory unless they ask otherwise.

## Supported versions

Only the latest release receives security fixes. Every merge to `main` is released, so upgrading
to the latest version is the fix.

## Security model

What the relay protects against, and what it does not, is described in
[docs/SECURITY.md](../docs/SECURITY.md).
