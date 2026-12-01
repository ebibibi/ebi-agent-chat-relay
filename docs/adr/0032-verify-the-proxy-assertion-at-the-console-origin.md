---
type: adr
id: ADR-0032
title: Verify the proxy's assertion at the Console origin, as a gate separate from sign-in
decision: Add an opt-in front door (CCDB_FRONT_DOOR) that verifies a proxy-signed JWT assertion (signature, audience, issuer, expiry) on every Console request before any other middleware, with Cloudflare Access and Google Cloud IAP as built-in profiles, a generic JWKS profile, and a FrontDoor protocol for proxies that need code; the Console's own sign-in stays in place.
status: accepted
date: 2026-12-01
deciders: [Masahiko Ebi, Claude]
scope: repository
supersedes:
superseded_by:
---

# ADR-0032: Verify the proxy's assertion at the Console origin, as a gate separate from sign-in

## Context

A Console deployed on a cloud origin is published through an identity-aware proxy, and the origin
admits only the proxy's IP ranges. Those ranges are shared by every customer of the proxy: anyone
with an account on the same proxy can route their own traffic to the origin from an allowed
address. The network rule alone therefore admits other tenants' requests, and the only thing left
between them and the Console is the Console's sign-in.

The proxy signs a per-request assertion for one application. Checking it at the origin turns
"came from the proxy's network" into "came through our proxy application".

ADR-0010 already lets a Cloudflare Access JWT *identify* a Console user, but as one way in among
passkeys, OIDC and a token: a request without it is still served and can sign in another way.
That is the right behaviour for an identity method and the wrong one for an origin gate.

## Options considered

### 1. Make the existing Access identity method mandatory

Rejected. It would tie the gate to Cloudflare and to the email allowlist (an identity decision),
and turning it on would change how people sign in. The gate and sign-in answer different
questions: *did this come through our proxy?* and *who is this?*

### 2. Rely on the network rule (proxy IP ranges, or a private tunnel)

A private tunnel (no public origin at all) is better where available and needs no code. Where the
origin must be public, shared ranges are the problem this ADR exists for. Not sufficient alone.

### 3. A separate gate in front of every Console request (chosen)

- One aiohttp middleware inserted **first**, before the Console's own middleware, so a refused
  request never reaches static files, sign-in routes or the rate limiter.
- A proxy is an `AssertionProfile` (header, key set URL, issuer, algorithms, audience).
  `cloudflare-access` and `gcp-iap` are built in; `jwt` takes the same fields from the
  environment. A proxy whose assertion is not a JWKS-signed JWT implements the `FrontDoor`
  protocol (`verify(headers) -> subject`), and everything around it stays.
- Verification: signature against the published keys (cached), audience **required**, issuer,
  `exp`/`iat` required, 30 s leeway, asymmetric algorithms only (no `none`, no HMAC, so a public
  key cannot be used as a shared secret).

## Decision

1. `CCDB_FRONT_DOOR` (`cloudflare-access`, `gcp-iap`, `jwt`) is off by default; an unset value
   leaves the Console exactly as it was.
2. A configuration that cannot be verified (unknown kind, missing audience, team domain or key set
   URL, http key set URL, symmetric algorithm) stops the Console from starting, like an unsafe
   sign-in configuration does. It never runs ungated.
3. Every refusal is `403` with one generic message; the reason is logged.
4. The Console's sign-in (passkeys, OIDC, token, Access-as-identity) is unchanged and still
   required.
5. Exact-path exemptions exist only for platform health probes that cannot come through the proxy.

## Consequences

- An origin behind a shared-range proxy is closed to other tenants of that proxy without changing
  how anyone signs in.
- The gate covers the Console listener. The loopback REST API is not published; the external ingest
  listener keeps its own token and Entra checks for callers that do not come through the browser
  proxy.
- One key-set fetch per hour per process; verification is a signature check per request.
- AWS ALB and similar proxies need a small `FrontDoor` implementation; the seam is documented.

## Related

- ADR-0010 (Console authentication), ADR-0012 (passkeys)
- `docs/front-door.md`, `claude_discord/console/front_door.py`
