"""Shared transport for the local models that guard the `/ask` hop.

Two callers, one endpoint: the leak inspector asks "does this still name a real
organisation", the answerability judge asks "can this still be answered". The
part worth sharing is not the prompt — it is the pile of gotchas around it:

- ``think: False``, or a thinking model returns an empty ``content`` and every
  caller silently concludes "nothing found";
- ``format: json`` plus a parser that still tolerates fences, because models
  wrap JSON in ``` anyway;
- ``temperature: 0``, because a guard that changes its mind between identical
  runs cannot be reasoned about.

A second hand-rolled copy of this is where those come back one at a time.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import urllib.error
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)

__all__ = ["OLLAMA", "OPENAI", "chat_json", "extract_json_object", "TRANSPORT_ERRORS"]

OLLAMA = "ollama"
OPENAI = "openai"

# The errors a caller is expected to translate into "unavailable" rather than
# let propagate. Named once so the inspector and the judge agree on the set.
TRANSPORT_ERRORS = (urllib.error.URLError, OSError, TimeoutError)

# Room for a 12,000-character text at one token per character (Japanese is close
# to that), the instructions and the reply. The runtime's own default is smaller.
CONTEXT_TOKENS = 16384

# The OpenAI API has no way to ask for the window. Instructions and text of this
# length fit in 4096 tokens, the smallest default in use.
UNKNOWN_WINDOW_CHARS = 4000
# Fewer tokens than this means part of the prompt is missing (usual: 3 to 4.5).
_MAX_BYTES_PER_TOKEN = 8


async def chat_json(
    *,
    base_url: str,
    model: str,
    system: str,
    user: str,
    timeout_seconds: float,
    max_chars: int = 12000,
    api: str = OLLAMA,
    api_key: str | None = None,
) -> str:
    """Ask a model the operator runs one question; return raw content.

    ``api`` is ``"ollama"`` (the default) or ``"openai"`` for any server with the
    OpenAI chat completions endpoint, whose ``base_url`` includes ``/v1``.

    Raises on transport failure — the caller decides what an unreachable model
    means, and the two callers here deliberately decide differently.
    """
    if api == OPENAI:
        return await asyncio.to_thread(
            _request_openai,
            base_url=base_url.rstrip("/"),
            model=model,
            system=system,
            user=user[:max_chars],
            timeout_seconds=timeout_seconds,
            api_key=api_key,
        )
    return await asyncio.to_thread(
        _request,
        base_url=base_url.rstrip("/"),
        model=model,
        system=system,
        user=user[:max_chars],
        timeout_seconds=timeout_seconds,
    )


def _post(
    url: str, payload: dict[str, Any], timeout_seconds: float, api_key: str | None = None
) -> dict[str, Any]:
    request = urllib.request.Request(  # noqa: S310 - operator-configured local URL
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            **({"Authorization": f"Bearer {api_key}"} if api_key else {}),
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:  # noqa: S310
        parsed = json.loads(response.read().decode("utf-8", errors="replace"))
    return parsed if isinstance(parsed, dict) else {}


@functools.lru_cache(maxsize=16)
def _model_window(base_url: str, model: str) -> int:
    """The model's own context length, which caps whatever a request asks for."""
    info = _post(f"{base_url}/api/show", {"model": model}, 10.0).get("model_info") or {}
    lengths = [
        value
        for key, value in info.items()
        if key.endswith(".context_length") and isinstance(value, int) and value > 0
    ]
    return min([CONTEXT_TOKENS, *lengths])


def _request(*, base_url: str, model: str, system: str, user: str, timeout_seconds: float) -> str:
    window = _model_window(base_url, model)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "format": "json",
        # Thinking models return an empty `content` unless this is off.
        "think": False,
        "options": {"temperature": 0, "num_ctx": CONTEXT_TOKENS},
    }
    parsed = _post(f"{base_url}/api/chat", payload, timeout_seconds)
    # The runtime drops the start of a prompt that does not fit, and says nothing.
    # Without a count, only a prompt far below the window is known to have fitted.
    read = parsed.get("prompt_eval_count")
    fitted = read < window if isinstance(read, int) else len(system) + len(user) < window // 2
    if not fitted:
        raise ValueError(f"the text may not have fitted in {model}'s context window")
    return str(parsed.get("message", {}).get("content", ""))


def _request_openai(
    *,
    base_url: str,
    model: str,
    system: str,
    user: str,
    timeout_seconds: float,
    api_key: str | None,
) -> str:
    size = len((system + user).encode())
    if len(system) + len(user) > UNKNOWN_WINDOW_CHARS:
        raise ValueError("the text is too long for a server that does not tell its context window")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    parsed = _post(f"{base_url}/chat/completions", payload, timeout_seconds, api_key)
    choice = (parsed.get("choices") or [{}])[0]
    # Some servers drop what does not fit instead of answering with an error.
    read = (parsed.get("usage") or {}).get("prompt_tokens")
    if not isinstance(read, int) or read * _MAX_BYTES_PER_TOKEN < size:
        raise ValueError(f"{model} may not have read the whole text")
    if choice.get("finish_reason") != "stop":
        raise ValueError(f"the reply of {model} is not complete")
    return str(choice.get("message", {}).get("content") or "")


def extract_json_object(raw: str) -> dict[str, Any] | None:
    """Pull the first JSON object out of a model reply, or ``None``.

    Tolerates code fences and surrounding prose. Returns ``None`` rather than
    raising: a guard that crashes on a malformed reply is worse than one that
    reports it could not read it.
    """
    text = raw.strip()
    if not text:
        return None
    if text.startswith("```"):
        text = text.strip("`")
        _, _, text = text.partition("\n")
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        logger.debug("Local model reply was not JSON: %.120s", raw)
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        logger.debug("Local model reply was not valid JSON: %.120s", raw)
        return None
    return data if isinstance(data, dict) else None
