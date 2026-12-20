"""Shared aiohttp fixtures for the two Teams receivers."""

from typing import Any

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from claude_teams.auth import TokenError
from claude_teams.endpoint import TeamsEndpoint
from claude_teams.relay.receiver import RelayReceiver

APP_ID = "11111111-2222-3333-4444-555555555555"


def client_for(endpoint: TeamsEndpoint | RelayReceiver) -> TestClient:
    """Use as an async context manager so aiohttp starts and closes the server."""
    app = web.Application()
    endpoint.add_routes(app)
    return TestClient(TestServer(app))


class AcceptingVerifier:
    async def verify(self, authorization: str | None, *, service_url: str | None) -> dict[str, Any]:
        return {"aud": APP_ID}


class RejectingVerifier:
    async def verify(self, authorization: str | None, *, service_url: str | None) -> dict[str, Any]:
        raise TokenError("nope")
