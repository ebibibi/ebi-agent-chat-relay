"""Front-door assertion: only requests signed by the configured proxy reach the Console."""

from __future__ import annotations

import time
from types import SimpleNamespace

import jwt
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from claude_discord.console.front_door import (
    REQUEST_KEY,
    AssertionProfile,
    FrontDoorConfig,
    FrontDoorError,
    JwtFrontDoor,
    front_door_middleware,
    install_front_door,
)

TEAM = "team.example-access.com"
AUD = "app-audience-tag"
CF_HEADER = "Cf-Access-Jwt-Assertion"


@pytest.fixture(scope="module")
def rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def ec_key():
    return ec.generate_private_key(ec.SECP256R1())


class FakeJwks:
    def __init__(self, public_key) -> None:
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token: str):
        return SimpleNamespace(key=self.public_key)


def token(key, alg: str = "RS256", **overrides) -> str:
    now = int(time.time())
    claims = {
        "aud": [AUD],
        "iss": f"https://{TEAM}",
        "iat": now,
        "exp": now + 300,
        "email": "someone@example.com",
        **overrides,
    }
    return jwt.encode(claims, key, algorithm=alg)


def cf_profile() -> AssertionProfile:
    config = FrontDoorConfig.from_env(
        {
            "CCDB_FRONT_DOOR": "cloudflare-access",
            "CCDB_FRONT_DOOR_TEAM_DOMAIN": TEAM,
            "CCDB_FRONT_DOOR_AUD": AUD,
        }
    )
    assert config.profile is not None
    return config.profile


def cf_door(rsa_key) -> JwtFrontDoor:
    return JwtFrontDoor(cf_profile(), jwk_client=FakeJwks(rsa_key.public_key()))


# ---------------------------------------------------------------- config


class TestConfig:
    def test_off_by_default(self) -> None:
        config = FrontDoorConfig.from_env({})
        assert config.profile is None
        assert config.problems == ()

    def test_cloudflare_access(self) -> None:
        profile = cf_profile()
        assert profile.header == CF_HEADER
        assert profile.jwks_url == f"https://{TEAM}/cdn-cgi/access/certs"
        assert profile.issuer == f"https://{TEAM}"
        assert profile.algorithms == ("RS256",)

    def test_gcp_iap(self) -> None:
        config = FrontDoorConfig.from_env(
            {"CCDB_FRONT_DOOR": "gcp-iap", "CCDB_FRONT_DOOR_AUD": "/projects/1/global/x"}
        )
        assert config.profile is not None
        assert config.profile.header == "x-goog-iap-jwt-assertion"
        assert config.profile.algorithms == ("ES256",)

    def test_generic_jwt(self) -> None:
        config = FrontDoorConfig.from_env(
            {
                "CCDB_FRONT_DOOR": "jwt",
                "CCDB_FRONT_DOOR_AUD": AUD,
                "CCDB_FRONT_DOOR_HEADER": "X-Proxy-Assertion",
                "CCDB_FRONT_DOOR_JWKS_URL": "https://proxy.example/jwks",
                "CCDB_FRONT_DOOR_ISSUER": "https://proxy.example",
                "CCDB_FRONT_DOOR_ALGORITHMS": "ES256,RS256",
            }
        )
        assert config.problems == ()
        assert config.profile is not None
        assert config.profile.algorithms == ("ES256", "RS256")

    @pytest.mark.parametrize(
        ("env", "fragment"),
        [
            ({"CCDB_FRONT_DOOR": "cloudflare-acess"}, "not one of"),
            (
                {"CCDB_FRONT_DOOR": "cloudflare-access", "CCDB_FRONT_DOOR_TEAM_DOMAIN": TEAM},
                "CCDB_FRONT_DOOR_AUD is required",
            ),
            ({"CCDB_FRONT_DOOR": "cloudflare-access", "CCDB_FRONT_DOOR_AUD": AUD}, "TEAM_DOMAIN"),
            ({"CCDB_FRONT_DOOR": "jwt", "CCDB_FRONT_DOOR_AUD": AUD}, "HEADER is required"),
            (
                {
                    "CCDB_FRONT_DOOR": "jwt",
                    "CCDB_FRONT_DOOR_AUD": AUD,
                    "CCDB_FRONT_DOOR_HEADER": "X",
                    "CCDB_FRONT_DOOR_JWKS_URL": "https://p/j",
                    "CCDB_FRONT_DOOR_ISSUER": "https://p",
                    "CCDB_FRONT_DOOR_ALGORITHMS": "HS256",
                },
                "asymmetric",
            ),
            (
                {
                    "CCDB_FRONT_DOOR": "jwt",
                    "CCDB_FRONT_DOOR_AUD": AUD,
                    "CCDB_FRONT_DOOR_HEADER": "X",
                    "CCDB_FRONT_DOOR_JWKS_URL": "http://p/j",
                    "CCDB_FRONT_DOOR_ISSUER": "https://p",
                    "CCDB_FRONT_DOOR_ALGORITHMS": "RS256",
                },
                "https",
            ),
            (
                {
                    "CCDB_FRONT_DOOR": "gcp-iap",
                    "CCDB_FRONT_DOOR_AUD": AUD,
                    "CCDB_FRONT_DOOR_EXEMPT_PATHS": "healthz",
                },
                "must start with /",
            ),
        ],
    )
    def test_misconfiguration_is_a_problem_not_an_open_door(
        self, env: dict[str, str], fragment: str
    ) -> None:
        config = FrontDoorConfig.from_env(env)
        assert config.profile is None
        assert any(fragment in problem for problem in config.problems), config.problems


# ---------------------------------------------------------------- verification


class TestVerify:
    async def test_valid_assertion(self, rsa_key) -> None:
        subject = await cf_door(rsa_key).verify({CF_HEADER: token(rsa_key)})
        assert subject == "someone@example.com"

    async def test_missing_header(self, rsa_key) -> None:
        with pytest.raises(FrontDoorError, match="missing"):
            await cf_door(rsa_key).verify({})

    @pytest.mark.parametrize(
        "overrides",
        [
            {"aud": ["another-application"]},  # another customer's Access application
            {"iss": "https://other-team.example-access.com"},
            {"exp": int(time.time()) - 3600, "iat": int(time.time()) - 7200},
        ],
    )
    async def test_wrong_claims(self, rsa_key, overrides) -> None:
        with pytest.raises(FrontDoorError):
            await cf_door(rsa_key).verify({CF_HEADER: token(rsa_key, **overrides)})

    async def test_signed_by_someone_else(self, rsa_key) -> None:
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        with pytest.raises(FrontDoorError):
            await cf_door(rsa_key).verify({CF_HEADER: token(other)})

    async def test_unsigned_token(self, rsa_key) -> None:
        forged = jwt.encode(
            {"aud": [AUD], "iss": f"https://{TEAM}", "iat": 1, "exp": 2**40},
            None,
            algorithm="none",
        )
        with pytest.raises(FrontDoorError):
            await cf_door(rsa_key).verify({CF_HEADER: forged})

    async def test_algorithm_confusion_with_the_public_key(self, rsa_key) -> None:
        public_pem = rsa_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        now = int(time.time())
        claims = {"aud": [AUD], "iss": f"https://{TEAM}", "iat": now, "exp": now + 300}
        # Built by hand: PyJWT refuses to HMAC-sign with a PEM key, an attacker does not.
        import base64
        import hashlib
        import hmac
        import json

        def b64(data: bytes) -> str:
            return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

        signing_input = (
            b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
            + "."
            + b64(json.dumps(claims).encode())
        )
        signature = hmac.new(public_pem, signing_input.encode(), hashlib.sha256).digest()
        forged = f"{signing_input}.{b64(signature)}"
        with pytest.raises(FrontDoorError):
            await cf_door(rsa_key).verify({CF_HEADER: forged})

    async def test_iap_es256(self, ec_key) -> None:
        profile = AssertionProfile(
            "gcp-iap",
            "x-goog-iap-jwt-assertion",
            "https://x/jwk",
            "https://cloud.google.com/iap",
            AUD,
            ("ES256",),
        )
        door = JwtFrontDoor(profile, jwk_client=FakeJwks(ec_key.public_key()))
        signed = token(ec_key, alg="ES256", iss="https://cloud.google.com/iap", sub="accounts:1")
        assert await door.verify({"x-goog-iap-jwt-assertion": signed}) == "someone@example.com"


# ---------------------------------------------------------------- middleware


def app_with_gate(door, exempt: tuple[str, ...] = ()) -> web.Application:
    calls: list[str] = []

    @web.middleware
    async def console_middleware(request, handler):
        calls.append("console")
        return await handler(request)

    async def ok(request: web.Request) -> web.Response:
        return web.json_response({"subject": request.get(REQUEST_KEY)})

    app = web.Application(middlewares=[console_middleware])
    for path in (
        "/",
        "/static/app.js",
        "/console/api/board",
        "/console/api/auth/login",
        "/healthz",
    ):
        app.router.add_get(path, ok)
    app.router.add_post("/console/api/auth/login", ok)
    app["calls"] = calls
    app.middlewares.insert(0, front_door_middleware(door, exempt))
    return app


class TestMiddleware:
    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/"),
            ("GET", "/static/app.js"),
            ("GET", "/console/api/board"),
            ("GET", "/console/api/auth/login"),
            ("POST", "/console/api/auth/login"),
        ],
    )
    async def test_everything_is_refused_without_the_assertion(
        self, rsa_key, method: str, path: str
    ) -> None:
        app = app_with_gate(cf_door(rsa_key))
        async with TestClient(TestServer(app)) as client:
            response = await client.request(method, path)
            assert response.status == 403
        assert app["calls"] == []  # the Console's own middleware never ran

    async def test_valid_assertion_reaches_the_console_and_its_own_sign_in(self, rsa_key) -> None:
        app = app_with_gate(cf_door(rsa_key))
        async with TestClient(TestServer(app)) as client:
            response = await client.get("/console/api/board", headers={CF_HEADER: token(rsa_key)})
            assert response.status == 200
            assert (await response.json())["subject"] == "someone@example.com"
        assert app["calls"] == ["console"]

    async def test_another_applications_assertion_is_refused(self, rsa_key) -> None:
        app = app_with_gate(cf_door(rsa_key))
        async with TestClient(TestServer(app)) as client:
            response = await client.get("/", headers={CF_HEADER: token(rsa_key, aud=["other"])})
            assert response.status == 403

    async def test_exempt_path_is_exact(self, rsa_key) -> None:
        app = app_with_gate(cf_door(rsa_key), exempt=("/healthz",))
        async with TestClient(TestServer(app)) as client:
            assert (await client.get("/healthz")).status == 200
            assert (await client.get("/console/api/board")).status == 403


class TestInstall:
    def test_off_installs_nothing(self) -> None:
        app = web.Application()
        assert install_front_door(app, FrontDoorConfig()) is None
        assert len(app.middlewares) == 0

    def test_gate_goes_first(self) -> None:
        @web.middleware
        async def existing(request, handler):
            return await handler(request)

        app = web.Application(middlewares=[existing])
        door = install_front_door(app, FrontDoorConfig(profile=cf_profile()))
        assert door is not None
        assert app.middlewares[1] is existing
        assert app.middlewares[0] is not existing
