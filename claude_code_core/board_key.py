"""Bind a local runner to its thread, independently of the shared API secret."""

import hmac
import secrets

# A relay restart also drops outstanding snapshots.
_MASTER = secrets.token_bytes(32)


def board_key(thread: str) -> str:
    return hmac.digest(_MASTER, thread.encode(), "sha256").hex()
