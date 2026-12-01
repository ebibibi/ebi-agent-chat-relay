# Front door: accept Console requests only through your proxy

When the Console runs on a cloud origin behind an identity-aware proxy (Cloudflare Access,
Google Cloud IAP, ...), the usual network rule is "admit only the proxy's IP ranges". Those ranges
are **shared with every other customer of that proxy**. Anyone with their own account on the same
proxy can point it at your origin, and their requests arrive from an allowed address. The address
proves that a request came from *a* proxy, not that it came through *your* proxy application.

The proxy can prove that itself. For every request it lets through, it signs an assertion (a JWT)
for one application (its *audience*). With `CCDB_FRONT_DOOR` set, the Console verifies that
assertion on **every** request before anything else runs (the page, its scripts, the sign-in
routes, the API) and answers `403` when it is missing, expired, signed by another key, or issued
for another application.

**This is in addition to the Console's own sign-in, not instead of it.** Passkeys, OIDC and the
token still decide *who* the caller is. The front door only decides whether the request came
through the proxy. Off by default.

## Cloudflare Access

```bash
CCDB_FRONT_DOOR=cloudflare-access
CCDB_FRONT_DOOR_TEAM_DOMAIN=<team>.cloudflareaccess.com
CCDB_FRONT_DOOR_AUD=<the Access application's Application Audience (AUD) tag>
```

The Console checks `Cf-Access-Jwt-Assertion`: an RS256 signature against
`https://<team>.cloudflareaccess.com/cdn-cgi/access/certs` (cached, refreshed when Cloudflare
rotates keys), issuer `https://<team>.cloudflareaccess.com`, the audience, and expiry. The AUD tag
is on the Access application's overview page.

This is not the same as the Console's existing Access sign-in (`CCDB_CONSOLE_ACCESS_*`, see
[console.md](console.md#optional-cloudflare-access-google-github-entra-id-one-time-pin-)). That
one accepts an Access JWT as *one way to sign in*; a request without it can still sign in with a
passkey. The front door *requires* the assertion on every request. You can use either, or both.

## Google Cloud IAP

```bash
CCDB_FRONT_DOOR=gcp-iap
CCDB_FRONT_DOOR_AUD=/projects/<number>/global/backendServices/<id>   # or /projects/<number>/apps/<id>
```

Checks `x-goog-iap-jwt-assertion` (ES256, Google's published IAP keys, issuer
`https://cloud.google.com/iap`).

## Any proxy that signs a JWT with a published key set

```bash
CCDB_FRONT_DOOR=jwt
CCDB_FRONT_DOOR_HEADER=X-Your-Proxy-Assertion
CCDB_FRONT_DOOR_JWKS_URL=https://proxy.example/.well-known/jwks.json
CCDB_FRONT_DOOR_ISSUER=https://proxy.example
CCDB_FRONT_DOOR_AUD=<audience>
CCDB_FRONT_DOOR_ALGORITHMS=RS256        # asymmetric only: RS*, ES*, PS256, EdDSA
```

A proxy whose assertion is not a JWKS-signed JWT (for example AWS ALB's `x-amzn-oidc-data`, whose
keys are served one PEM per key id) is added in code by implementing the `FrontDoor` protocol in
`claude_discord/console/front_door.py`: one `verify(headers) -> subject` method that raises
`FrontDoorError`. The middleware, the startup check and the ordering stay as they are.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `CCDB_FRONT_DOOR` | unset (off) | `cloudflare-access`, `gcp-iap` or `jwt` |
| `CCDB_FRONT_DOOR_AUD` | required | The audience the assertion must be issued for: your proxy application, not any application on the proxy |
| `CCDB_FRONT_DOOR_TEAM_DOMAIN` | required for `cloudflare-access` | `<team>.cloudflareaccess.com` |
| `CCDB_FRONT_DOOR_HEADER`, `_JWKS_URL`, `_ISSUER`, `_ALGORITHMS` | required for `jwt` | See above. The key set URL must be https |
| `CCDB_FRONT_DOOR_EXEMPT_PATHS` | unset | Comma-separated exact paths that skip the check, for a platform health probe that does not come through the proxy. Exact match only; nothing under the API should be listed |

## Failure behaviour

- **Misconfigured means not started.** An unknown kind, a missing audience, team domain or key set
  URL, a non-https key set URL or a symmetric algorithm stop the Console from starting, with the
  reason in the log. It never runs without the gate the operator asked for.
- **Every failure is `403`**, with one generic message. The reason (missing header, bad signature,
  wrong audience, expired) goes to the log, not to the caller.
- The gate runs first, before the Console's own middleware, so a refused request never reaches the
  sign-in routes, the rate limiter or the static files.
- Clock skew of up to 30 seconds is tolerated on `exp` and `iat`.

## What it does not cover

- The **REST API control plane** listens on loopback and is not published; the gate is not applied
  there. The external **ingest** listener has its own token and Entra checks and is meant for
  callers that do not come through the browser proxy.
- It proves the request passed the proxy. It does not replace the proxy's own policy or the
  Console's sign-in; keep both.

## Design

See [ADR-0032](adr/0032-verify-the-proxy-assertion-at-the-console-origin.md).
