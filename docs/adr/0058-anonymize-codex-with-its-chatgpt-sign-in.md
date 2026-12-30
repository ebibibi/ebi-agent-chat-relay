---
type: adr
id: ADR-0058
title: Anonymize Codex conversations with the ChatGPT sign-in
decision: Put the relay in front of the ChatGPT endpoint of Codex, pass the CLI's own sign-in on, and build every request from known fields only.
status: accepted
date: 2026-12-30
decided_by: human
scope: repository
extends: [ADR-0055]
---

# ADR-0058: Anonymize Codex conversations with the ChatGPT sign-in

- Issue: #2597

## Context

Most people use Codex through their ChatGPT plan and have no API key. A version that needed a key,
with its own bill, would be of no use to them. Codex can keep its ChatGPT sign-in while a provider
of its configuration points elsewhere (`requires_openai_auth`), which OpenAI documents for gateways.
Whether the service accepts a rewritten body is not documented. It did, with codex-cli 0.180.0 and
fictional text: commands, a resumed conversation and returned encrypted reasoning.

## Decision

1. **The CLI's sign-in, passed on.** The relay forwards `Authorization` and `ChatGPT-Account-ID` and
   reads neither. Codex runs with the usual `CODEX_HOME`: it replaces `auth.json` when it renews the
   sign-in, so a copy or a link would go stale. A 401 goes back to the CLI, which renews and retries.
2. **Known fields only.** Unlike the Messages format, where unknown means text, an unknown field or
   item here stops the request. The format is not a public contract and changes with the CLI.
3. **Metadata stays, random identifiers go.** Turn metadata holds folders and repositories. Without
   `session-id` and `thread-id`, 9 of 12 requests missed the prompt cache; with them none of 5 did.
   They pass only in the form of a UUID. A turn token passes only if the endpoint handed it out.
4. **Programs are text.** Current models call one tool, `exec`, with JavaScript. A restored name is
   escaped as inside a string literal. The program goes back to the model as it wrote it.
5. **Memories are off for these conversations.** Their history lies in the shared `CODEX_HOME` with
   real names. Codex would otherwise summarise it later through a direct connection.

## Alternatives

- **An API key** set on the relay. Billed separately, and unavailable to people with a plan only.
- **A separate `CODEX_HOME`.** Needs a second sign-in or a copy that goes stale.

## Consequences

- A Codex update can stop anonymized turns. `tests/test_anonymize_codex.py` runs the installed CLI
  against a scripted model; like its Claude counterpart it is skipped where no CLI is installed.
- One-shot background calls and compaction stay unavailable for Codex in this mode.
