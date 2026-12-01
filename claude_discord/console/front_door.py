"""Front-door assertion: refuse every Console request that did not come through the proxy.

A Console on a cloud origin is often published through an identity-aware proxy
(Cloudflare Access, Google Cloud IAP, ...) and the origin's firewall admits only
the proxy's address ranges. Those ranges are shared with every other customer of
the proxy, so "the request came from a proxy address" does not mean "the request
came through *our* proxy application". The proxy says so itself: it signs an
assertion (a JWT) for every request it lets through, for one application
(audience). Verifying that assertion at the origin closes the gap.

This gate is separate from the Console's own sign-in, and in addition to it:

- sign-in (passkeys, OIDC, Access-as-identity, token: ``auth.py``) decides *who*
  the caller is and runs on API requests;
- the front door decides whether the request came *through the configured
  proxy* at all, and runs first, on every request, including the static shell
  and the sign-in routes.

Off unless ``CCDB_FRONT_DOOR`` is set. A configuration that cannot be verified
stops the Console from starting rather than serving it ungated. A proxy is
added by giving its :class:`AssertionProfile` (header, key set URL, issuer,
algorithms), or by implementing :class:`FrontDoor` for a proxy whose assertion
is not a JWKS-signed JWT. See ``docs/front-door.md`` and ADR-0032.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from aiohttp import web

logger = logging.getLogger(__name__)

FRONT_DOOR_ENV = "CCDB_FRONT_DOOR"
AUDIENCE_ENV = "CCDB_FRONT_DOOR_AUD"
TEAM_DOMAIN_ENV = "CCDB_FRONT_DOOR_TEAM_DOMAIN"
HEADER_ENV = "CCDB_FRONT_DOOR_HEADER"
JWKS_URL_ENV = "CCDB_FRONT_DOOR_JWKS_URL"
ISSUER_ENV = "CCDB_FRONT_DOOR_ISSUER"
ALGORITHMS_ENV = "CCDB_FRONT_DOOR_ALGORITHMS"
EXEMPT_PATHS_ENV = "CCDB_FRONT_DOOR_EXEMPT_PATHS"

CLOUDFLARE_ACCESS = "cloudflare-access"
GCP_IAP = "gcp-iap"
GENERIC_JWT = "jwt"
KINDS = (CLOUDFLARE_ACCESS, GCP_IAP, GENERIC_JWT)

# Algorithms a profile may name. "none" and the HMAC family are never accepted:
# an assertion signed with a shared secret could be minted by anyone who has it.
_ASYMMETRIC = frozenset({"RS256", "RS384", "RS512", "ES256", "ES384", "ES512", "PS256", "EdDSA"})

REQUEST_KEY = "ccdb_front_door_subject"


class FrontDoorError(Exception):
    """The request did not come through the configured proxy."""


class FrontDoor(Protocol):
    """What a proxy integration implements. ``verify`` returns the asserted subject."""

    name: str

    async def verify(self, headers: Mapping[str, str]) -> str: ...


@dataclass(frozen=True)
class AssertionProfile:
    """A proxy that signs a JWT per request with keys published as a JWKS."""

    name: str
    header: str
    jwks_url: str
    issuer: str
    audience: str
    algorithms: tuple[str, ...]


@dataclass(frozen=True)
class FrontDoorConfig:
    profile: AssertionProfile | None = None
    exempt_paths: tuple[str, ...] = ()
    problems: tuple[str, ...] = field(default_factory=tuple)

    @property
    def enabled(self) -> bool:
        return self.profile is not None or bool(self.problems)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> FrontDoorConfig:
        source = os.environ if env is None else env

        def get(name: str) -> str:
            return (source.get(name) or "").strip()

        kind = get(FRONT_DOOR_ENV).lower()
        if not kind or kind in ("0", "off", "none"):
            return cls()
        exempt = tuple(p.strip() for p in get(EXEMPT_PATHS_ENV).split(",") if p.strip())
        problems = [
            f"{EXEMPT_PATHS_ENV} entry {p!r} must start with /"
            for p in exempt
            if not p.startswith("/")
        ]
        audience = get(AUDIENCE_ENV)
        if not audience:
            problems.append(
                f"{AUDIENCE_ENV} is required: an assertion for any audience proves "
                "nothing about this application"
            )
        profile: AssertionProfile | None = None
        if kind == CLOUDFLARE_ACCESS:
            team = get(TEAM_DOMAIN_ENV).removeprefix("https://").rstrip("/")
            if not team or "/" in team:
                problems.append(
                    f"{TEAM_DOMAIN_ENV} must be the Access team domain "
                    "(<team>.cloudflareaccess.com)"
                )
            else:
                profile = AssertionProfile(
                    name=CLOUDFLARE_ACCESS,
                    header="Cf-Access-Jwt-Assertion",
                    jwks_url=f"https://{team}/cdn-cgi/access/certs",
                    issuer=f"https://{team}",
                    audience=audience,
                    algorithms=("RS256",),
                )
        elif kind == GCP_IAP:
            profile = AssertionProfile(
                name=GCP_IAP,
                header="x-goog-iap-jwt-assertion",
                jwks_url="https://www.gstatic.com/iap/verify/public_key-jwk",
                issuer="https://cloud.google.com/iap",
                audience=audience,
                algorithms=("ES256",),
            )
        elif kind == GENERIC_JWT:
            header, jwks, issuer = get(HEADER_ENV), get(JWKS_URL_ENV), get(ISSUER_ENV)
            algorithms = tuple(a.strip() for a in get(ALGORITHMS_ENV).split(",") if a.strip())
            for name, value in ((HEADER_ENV, header), (JWKS_URL_ENV, jwks), (ISSUER_ENV, issuer)):
                if not value:
                    problems.append(f"{name} is required with {FRONT_DOOR_ENV}=jwt")
            if jwks and not jwks.startswith("https://"):
                problems.append(f"{JWKS_URL_ENV} must be https")
            if not algorithms:
                problems.append(f"{ALGORITHMS_ENV} is required with {FRONT_DOOR_ENV}=jwt")
            bad = [a for a in algorithms if a not in _ASYMMETRIC]
            if bad:
                problems.append(
                    f"{ALGORITHMS_ENV}: {', '.join(bad)} not allowed (asymmetric signatures only)"
                )
            if header and jwks and issuer and algorithms and not bad:
                profile = AssertionProfile(GENERIC_JWT, header, jwks, issuer, audience, algorithms)
        else:
            problems.append(f"{FRONT_DOOR_ENV}={kind!r} is not one of {', '.join(KINDS)}")
        if problems:
            return cls(profile=None, exempt_paths=exempt, problems=tuple(problems))
        return cls(profile=profile, exempt_paths=exempt)


class JwtFrontDoor:
    """Verifies a JWKS-signed JWT assertion: signature, audience, issuer, expiry."""

    def __init__(self, profile: AssertionProfile, jwk_client: Any | None = None) -> None:
        self.name = profile.name
        self._profile = profile
        if jwk_client is None:
            import jwt

            jwk_client = jwt.PyJWKClient(profile.jwks_url, cache_keys=True, lifespan=3600)
        self._jwk_client = jwk_client

    async def verify(self, headers: Mapping[str, str]) -> str:
        import jwt

        assertion = headers.get(self._profile.header)
        if not assertion:
            raise FrontDoorError(f"missing {self._profile.header}")
        try:
            # PyJWKClient fetches over blocking urllib; keep it off the loop.
            key = await asyncio.to_thread(self._jwk_client.get_signing_key_from_jwt, assertion)
            claims = jwt.decode(
                assertion,
                key.key,
                algorithms=list(self._profile.algorithms),
                audience=self._profile.audience,
                issuer=self._profile.issuer,
                options={"require": ["exp", "iat", "aud", "iss"]},
                leeway=30,
            )
        except Exception as exc:  # any failure is the same answer
            raise FrontDoorError(f"invalid {self._profile.header}: {type(exc).__name__}") from exc
        return str(claims.get("email") or claims.get("sub") or "")


def build_front_door(config: FrontDoorConfig) -> FrontDoor | None:
    if config.profile is None:
        return None
    return JwtFrontDoor(config.profile)


Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def front_door_middleware(door: FrontDoor, exempt_paths: tuple[str, ...] = ()) -> Any:
    """An aiohttp middleware that answers 403 to anything the proxy did not sign."""

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        if request.path in exempt_paths:
            return await handler(request)
        try:
            subject = await door.verify(request.headers)
        except FrontDoorError as exc:
            logger.info(
                "front door (%s) refused %s %s: %s", door.name, request.method, request.path, exc
            )
            return web.json_response(
                {"error": "this origin only accepts requests through its proxy"}, status=403
            )
        request[REQUEST_KEY] = subject
        return await handler(request)

    return middleware


def install_front_door(app: web.Application, config: FrontDoorConfig) -> FrontDoor | None:
    """Put the gate in front of every other middleware of ``app``. Call before startup."""
    door = build_front_door(config)
    if door is not None:
        app.middlewares.insert(0, front_door_middleware(door, config.exempt_paths))
        logger.info("front door: every Console request must carry a %s assertion", door.name)
    return door
