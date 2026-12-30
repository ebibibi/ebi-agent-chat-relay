"""How Codex is started so that everything it sends passes the relay.

Codex keeps its own sign-in: the relay passes the CLI's ChatGPT credentials on
and never reads, stores or copies them. The CLI therefore runs with the person's
usual ``CODEX_HOME``. A copy of the sign-in would go stale, because the CLI
replaces the file whenever it renews it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

__all__ = [
    "KEY_HEADER",
    "KEY_VARIABLE",
    "UPSTREAM",
    "codex_argv",
    "codex_env",
    "codex_home",
    "login_problem",
    "settings_problem",
]

UPSTREAM = "https://chatgpt.com/backend-api/codex"
#: Shows the relay that a request comes from the CLI it was started for.
KEY_HEADER = "X-Ccdb-Relay-Key"
KEY_VARIABLE = "CCDB_ANONYMIZE_RELAY_KEY"

#: Settings of the computer. ``--ignore-user-config`` does not skip them.
SYSTEM_SETTINGS = (
    Path("/etc/codex/config.toml"),
    Path("/etc/codex/managed_config.toml"),
)
#: Features that reach a model or the network beside the relay, hand text to
#: another conversation, or put content into a request that cannot be checked.
_OFF = (
    "apps",
    "browser_use",
    "computer_use",
    "goals",
    "hooks",
    "image_generation",
    "memories",
    "multi_agent",
    "multi_agent_v2",
    "plugins",
    "remote_plugin",
    "tool_suggest",
    "view_image",
)
_OVERRIDES = (
    'model_provider="masked"',
    'web_search="disabled"',
    "agents.enabled=false",
    "analytics.enabled=false",
    "check_for_update_on_startup=false",
    # The history in CODEX_HOME holds the real names. A later conversation without
    # anonymization would otherwise summarise it and send the summary.
    "memories.generate_memories=false",
    "memories.use_memories=false",
    *(f"features.{name}=false" for name in _OFF),
)
_INSTRUCTIONS = "developer_instructions="


def codex_home(env: Mapping[str, str]) -> Path:
    configured = env.get("CODEX_HOME", "").strip()
    return Path(configured) if configured else Path(env.get("HOME") or Path.home()) / ".codex"


def login_problem(env: Mapping[str, str]) -> str | None:
    """Why Codex cannot use a ChatGPT sign-in, or None. Reads which one, not its value."""
    try:
        saved = json.loads((codex_home(env) / "auth.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "Codex is not signed in."
    tokens = saved.get("tokens") if isinstance(saved, dict) else None
    if not isinstance(tokens, dict) or not tokens.get("access_token"):
        return "Codex is not signed in with ChatGPT."
    mode = saved.get("auth_mode") or ("apikey" if saved.get("OPENAI_API_KEY") else "chatgpt")
    return None if mode == "chatgpt" else "Codex is signed in, but not with ChatGPT."


def settings_problem(env: Mapping[str, str], cwd: str | None) -> str | None:
    """Settings that apply although the person's own are ignored, or None."""
    if any(path.exists() for path in SYSTEM_SETTINGS):
        return "Codex has settings for this whole computer in /etc/codex."
    if cwd is None:
        return None
    own = codex_home(env).resolve()
    folder = Path(cwd).resolve()
    for parent in (folder, *folder.parents):
        settings = parent / ".codex"
        if settings.resolve() != own and (settings / "config.toml").exists():
            return "The project has its own Codex settings in .codex/config.toml."
    return None


def codex_argv(argv: Sequence[str], base_url: str, note: str) -> tuple[str, ...]:
    """``codex exec`` with its endpoint replaced and the ways around it closed.

    Other users of the computer can read these arguments, so they hold no secret.
    """
    provider = (
        'model_providers.masked={name="Masked",wire_api="responses",requires_openai_auth=true,'
        # The first inspection of a long text can outlast the default five minutes.
        f'stream_idle_timeout_ms=3600000,base_url="{base_url}",'
        f'env_http_headers={{"{KEY_HEADER}"="{KEY_VARIABLE}"}}}}'
    )
    notes: list[str] = []
    rest: list[str] = []
    words = iter(argv[2:])
    for word in words:
        value = next(words, "") if word == "-c" else ""
        if word == "-c" and value.startswith(_INSTRUCTIONS):
            notes.append(json.loads(value.removeprefix(_INSTRUCTIONS)))  # only the last one counts
        else:
            rest += [word, value] if word == "-c" else [word]
    instructions = json.dumps("\n\n".join([*notes, note]), ensure_ascii=False)
    settings = (*_OVERRIDES, provider, _INSTRUCTIONS + instructions)
    flags = [part for setting in settings for part in ("-c", setting)]
    return (argv[0], "exec", "--ignore-user-config", *flags, *rest)


def codex_env(env: Mapping[str, str], key: str) -> dict[str, str]:
    """Without the variables that name another endpoint, sign-in or exporter."""
    kept = {
        k: v
        for k, v in env.items()
        if not k.startswith(("OPENAI_", "CODEX_", "OTEL_"))
        or k in ("CODEX_HOME", "CODEX_CA_CERTIFICATE")
    }
    # What the CLI sends to the relay still holds real names and must not pass a proxy.
    direct = {
        name: ",".join(part for part in (env.get(name, ""), "127.0.0.1") if part)
        for name in ("NO_PROXY", "no_proxy")
    }
    return kept | direct | {KEY_VARIABLE: key}
