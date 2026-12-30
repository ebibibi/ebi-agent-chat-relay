"""Credentials owned by the relay must not become ambient agent authority.

Provider credentials remain available to the selected CLI. The local control
plane credential is injected explicitly by the runner after this filter.
This is an environment boundary, not an operating-system sandbox.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from pathlib import Path

from .board_key import board_key

logger = logging.getLogger(__name__)

STRIPPED_ENV_KEYS = frozenset(
    {
        "CCDB_ANONYMIZE_CODEX_API_KEY",
        "CLAUDECODE",
        "DISCORD_BOT_TOKEN",
        "DISCORD_TOKEN",
        "DISCORD_WEBHOOK_URL",
        "API_SECRET_KEY",
        "CCDB_AGUI_URL",
        "CCDB_AGUI_TOKEN",
        "CCDB_INGEST_TOKEN",
        "CCDB_TEAMS_APP_PASSWORD",
        "CCDB_TEAMS_QUEUE_URL",
        # Write access to the same queue, kept beside it by deployments that
        # provision the queue; the relay itself never reads it.
        "CCDB_TEAMS_QUEUE_URL_ADD",
        # The console's sign-in secrets: they authenticate people to the relay.
        # The bearer token has full Console privileges, and an agent holding the
        # OIDC secret could mint console sessions.
        "CCDB_CONSOLE_TOKEN",
        "CCDB_CONSOLE_OIDC_CLIENT_SECRET",
        "CCDB_ANONYMIZE_REVIEWER_KEY",
        "CCDB_API_URL",
        "CCDB_BOARD_KEY",
        "CCDB_API_SECRET",
    }
)


def strip_transport_credentials(env: Mapping[str, str]) -> dict[str, str]:
    """Filter inherited and overlay environments with the same policy."""
    return {key: value for key, value in env.items() if key not in STRIPPED_ENV_KEYS}


def cli_environment(source: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment an agent CLI is started with, before per-turn additions.

    Relay credentials stripped and the ``CCDB_CLI_ENV_FILE`` overlay applied, as
    ``ClaudeRunner._build_env`` does — so anything that must see what the CLI
    sees (its sign-in, its provider) reads the same home and variables.
    """
    env = dict(os.environ if source is None else source)
    overlay = env.get("CCDB_CLI_ENV_FILE")
    if overlay:
        try:
            for line in Path(overlay).read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    env[key] = value
        except OSError:
            logger.debug("CLI env overlay not found: %s", overlay)
    return strip_transport_credentials(env)


def add_turn_context(
    env: dict[str, str], *, api_port: int | None, api_secret: str | None, thread_id: int | None
) -> None:
    """Inject relay credentials only after applying the child environment policy."""
    if api_port is not None:
        env["CCDB_API_URL"] = f"http://127.0.0.1:{api_port}"
    if api_secret is not None:
        env["CCDB_API_SECRET"] = api_secret
    if thread_id is not None:
        env["DISCORD_THREAD_ID"] = str(thread_id)
        env["CCDB_BOARD_KEY"] = board_key(str(thread_id))
