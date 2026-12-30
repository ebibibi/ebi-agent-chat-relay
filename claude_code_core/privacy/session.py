"""Whole-session anonymization: is it available, and launch a CLI with it on.

The two entry points other code uses are :func:`anonymization_availability` and
:func:`anonymized_launch`. Neither ever falls back to a direct connection: a
launch that cannot be anonymized raises :class:`AnonymizationRefusedError`.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import functools
import hashlib
import importlib.util
import json
import logging
import os
import shutil
import tempfile
import weakref
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from ..execution.config import HOST, ExecutionConfig
from ..types import MessageType, StreamEvent
from . import codex_responses
from .audit import AuditLog
from .cli_settings import CLOSED_PATHS, OTHER_PROVIDERS, effective_environment, routing_conflict
from .config import PrivacyConfig
from .conversation import Conversation, Digester, InspectionMemory
from .detector import Detector, ReviewingDetector, WorkerCommand, WorkerDetector
from .inspector import LocalLlmInspector
from .mapping import write_private
from .names import NameTable
from .relay import AnonymizingRelay, RelayStats
from .rules import AnonymizationRules, RulesError
from .session_config import GENERAL_MODEL, JAPANESE_MODEL, SessionConfig

logger = logging.getLogger(__name__)

__all__ = [
    "AnonymizationAvailability",
    "AnonymizationRefusedError",
    "AnonymizedLaunch",
    "anonymization_availability",
    "anonymization_refusal",
    "anonymized_launch",
]

DEFAULT_UPSTREAM = "https://api.anthropic.com"
#: A second stage may have to load its model first.
_REVIEW_SECONDS = 120.0
SUPPORTED_BACKENDS = ("claude", "codex")

#: Tools that reach the network from the provider's side or around the relay.
BLOCKED_TOOLS = (
    "WebSearch",
    "WebFetch",
    "Artifact",
    "RemoteTrigger",
    "SendFeedback",
    "mcp__*",
)


class AnonymizationRefusedError(Exception):
    """The launch cannot be anonymized, so it must not happen."""


@dataclass(frozen=True)
class AnonymizationAvailability:
    """Whether a conversation can run anonymized, and if not, why and what to do."""

    available: bool
    code: str = "ok"
    reason: str | None = None
    fix: str | None = None

    @property
    def message(self) -> str:
        return " ".join(part for part in (self.reason, self.fix) if part)


def _unavailable(code: str, reason: str, fix: str) -> AnonymizationAvailability:
    return AnonymizationAvailability(False, code, reason, fix)


async def anonymization_availability(
    backend: str = "claude",
    execution_mode: str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    cwd: str | None = None,
) -> AnonymizationAvailability:
    """Check without starting anything.

    ``env`` is the environment the CLI will get. With ``cwd``, the settings of
    the project there are checked too.
    """
    seen = effective_environment(os.environ if env is None else env)
    return await asyncio.to_thread(_check, backend, execution_mode, seen, cwd)


def _check(
    backend: str, execution_mode: str | None, env: Mapping[str, str], cwd: str | None
) -> AnonymizationAvailability:
    if backend not in SUPPORTED_BACKENDS:
        return _unavailable(
            "unsupported_backend",
            f"The {backend} backend cannot be anonymized.",
            "Use Claude Code for this conversation.",
        )
    execution = ExecutionConfig.from_env()
    mode = execution_mode or execution.default_mode
    if mode != HOST or execution.agent_user is not None:
        where = f"The {mode} execution environment" if mode != HOST else "A separate agent user"
        return _unavailable(
            "unsupported_execution_mode",
            f"{where} is not supported together with anonymization.",
            "Run this conversation in the host execution environment.",
        )
    if backend == "codex" and not os.environ.get(codex_responses.KEY, "").strip():
        return _unavailable(
            "codex_key_missing",
            "Codex needs an API key for anonymous conversations.",
            "Set CCDB_ANONYMIZE_CODEX_API_KEY on the relay.",
        )
    if backend == "claude" and (problem := _provider_problem(env)):
        return _unavailable("unsupported_provider", problem, "Use the Claude subscription or API.")
    if backend == "claude" and (problem := routing_conflict(env, cwd)):
        return _unavailable("settings_conflict", problem, "Remove it there to use anonymization.")
    if importlib.util.find_spec("aiohttp") is None:
        return _unavailable(
            "dependency_missing",
            "The local relay needs the aiohttp package.",
            "Install the package with its [api] or [console] extra.",
        )
    config = SessionConfig.from_env()
    if not config.detector_python.is_file():
        return _unavailable(
            "detector_not_installed",
            "The detector that finds names is not installed.",
            "Run: ccdb anonymize install",
        )
    if not config.detector_packages_present():
        return _unavailable(
            "detector_not_installed",
            "The detector installation is incomplete.",
            "Run: ccdb anonymize install",
        )
    for folder in (config.general_model, config.japanese_model):
        if not (folder / "model.safetensors").is_file():
            return _unavailable(
                "models_missing",
                "The detector's model files are missing.",
                "Run: ccdb anonymize install",
            )
    if problem := config.reviewer_problem:
        return _unavailable("reviewer_invalid", problem, "Check CCDB_ANONYMIZE_REVIEWER_*.")
    try:
        _load_rules(config, None)
    except RulesError as exc:
        return _unavailable("rules_invalid", f"The rules file is not usable: {exc}.", "Fix it.")
    return AnonymizationAvailability(True)


def _is_on(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def _provider_problem(env: Mapping[str, str]) -> str | None:
    if any(_is_on(env.get(name)) for name in OTHER_PROVIDERS):
        return "This provider is reached without the endpoint the relay replaces."
    upstream = urlparse(env.get("ANTHROPIC_BASE_URL") or DEFAULT_UPSTREAM)
    local = upstream.hostname in ("127.0.0.1", "localhost", "::1")
    if upstream.scheme != "https" and not (local and upstream.scheme == "http"):
        return "The configured model endpoint is not reached over HTTPS."
    return None


def _load_rules(config: SessionConfig, namespace: Path | None) -> AnonymizationRules:
    """The shared rules, then the namespace's own dictionary. Both are optional."""
    rules = AnonymizationRules.from_dict({"builtins": []})
    if config.rules_path.exists():
        rules = AnonymizationRules.load(config.rules_path)
    own = namespace / "rules.json" if namespace is not None else None
    if own is not None and own.exists():
        extra = AnonymizationRules.load(own)
        rules = AnonymizationRules(matchers=(*extra.matchers, *rules.matchers))
    return rules


# ------------------------------------------------------------------- detector

_detectors: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[SessionConfig, Detector]] = (
    weakref.WeakKeyDictionary()
)


@functools.cache
def _refinement_revision() -> str:
    """Changes with the code and word lists that turn reports into terms.

    A chunk remembered as clean was clean by those rules, not by later ones.
    """
    here = Path(__file__).parent
    sources = [here / "terms.py", here / "public_terms.py", here / "japanese.py"]
    sources.append(here / "detector_worker.py")
    sources += sorted((here / "vocabulary").glob("*.txt"))
    return hashlib.sha256(b"\0".join(p.read_bytes() for p in sources)).hexdigest()[:12]


def detector_for(config: SessionConfig) -> Detector:
    """One detector process for all conversations of this event loop."""
    shared = _detectors.setdefault(asyncio.get_running_loop(), {})
    if config not in shared:
        worker = WorkerDetector(
            WorkerCommand(
                python=config.detector_python,
                general_model=config.general_model,
                japanese_model=config.japanese_model,
                threads=config.threads,
                fingerprint=(
                    f"{GENERAL_MODEL.revision[:12]}+{JAPANESE_MODEL.revision[:12]}"
                    f"/{_refinement_revision()}"
                ),
            ),
            idle_seconds=config.idle_seconds,
        )
        detector: Detector = worker
        if config.reviewer_url and config.reviewer_model:
            detector = ReviewingDetector(
                worker,
                LocalLlmInspector(
                    base_url=config.reviewer_url,
                    model=config.reviewer_model,
                    timeout_seconds=_REVIEW_SECONDS,
                    api=config.reviewer_api,
                    api_key=config.reviewer_key,
                ),
            )
        shared[config] = detector
    return shared[config]


# --------------------------------------------------------------------- launch

_conversations: weakref.WeakValueDictionary[Path, Conversation] = weakref.WeakValueDictionary()
_memories: weakref.WeakValueDictionary[Path, InspectionMemory] = weakref.WeakValueDictionary()
_tables: weakref.WeakValueDictionary[Path, NameTable] = weakref.WeakValueDictionary()


def _memory(path: Path) -> InspectionMemory:
    """One per file, so conversations running side by side see each other's progress."""
    memory = _memories.get(path)
    if memory is None:
        memory = _memories[path] = InspectionMemory(path)
    return memory


def _open_conversation(
    config: SessionConfig, namespace: str | None, conversation: str | None
) -> Conversation:
    """The state shared by every launch of one conversation.

    Without a namespace a conversation keeps to itself. Without either, nothing
    is written: the names live as long as the launch.
    """
    digest = Digester.from_file(config.digest_key_path)
    clean = _memory(config.clean_path)
    detector = detector_for(config)
    if namespace is None and conversation is not None:
        namespace = f"conversation:{conversation}"
    if namespace is None:
        names = NameTable(_load_rules(config, None))
        return Conversation(
            names=names,
            detector=detector,
            digest=digest,
            clean=clean,
            inspected=InspectionMemory(None),
        )
    folder = config.namespace_dir(namespace)
    names = _tables.get(folder)
    if names is None:
        names = NameTable(_load_rules(config, folder), folder / "names.json")
        _tables[folder] = names
    else:
        names.use_rules(_load_rules(config, folder))
        names.refresh()
    path = (
        folder / "conversations" / f"{digest('conversation', conversation)}.json"
        if (conversation is not None)
        else None
    )
    known = _conversations.get(path) if path is not None else None
    if known is not None and known.names is names and known.detector is detector:
        return known
    opened = Conversation(
        names=names,
        detector=detector,
        digest=digest,
        clean=clean,
        inspected=_memory(folder / "inspected-chunks.txt"),
        path=path,
    )
    if path is not None:
        _conversations[path] = opened
    return opened


@dataclass
class AnonymizedLaunch:
    """What to spawn, and how the relay is doing."""

    argv: tuple[str, ...]
    env: dict[str, str]
    cwd: str
    relay: AnonymizingRelay = field(repr=False)

    def restore(self, text: str) -> str:
        """For what the CLI shows but the relay may not touch: signed thinking."""
        return self.relay.conversation.names.restore(text)

    @property
    def stats(self) -> RelayStats:
        return self.relay.stats

    #: Set when the CLI showed model output although no request had passed.
    bypassed: bool = False

    @property
    def problem(self) -> str | None:
        """Why this launch must not go on, or None."""
        if self.bypassed:
            return (
                "The agent reached its model without passing the anonymizing relay, so it was "
                "stopped. Text of this turn may have been sent with real names. "
                "Check managed settings."
            )
        if self.relay.failure:
            return self.relay.failure
        if not self.relay.running:
            return "The anonymizing relay stopped, so the agent was stopped too."
        return None


@contextlib.asynccontextmanager
async def anonymized_launch(
    *,
    backend: str,
    argv: Sequence[str],
    env: Mapping[str, str],
    cwd: str,
    namespace: str | None = None,
    conversation: str | None = None,
    execution_mode: str | None = None,
) -> AsyncIterator[AnonymizedLaunch]:
    """Run a relay for one CLI process and yield the launch that uses it.

    ``namespace`` keeps the names of one customer apart from another's.
    ``conversation`` identifies the conversation across launches, so that a
    resumed one sends the same bytes again.
    """
    seen = dict(env) if backend == "codex" else effective_environment(env, argv)
    availability = await asyncio.to_thread(_check, backend, execution_mode, seen, cwd)
    if not availability.available:
        raise AnonymizationRefusedError(
            f"Anonymization is on and cannot run. {availability.message}"
        )
    config = SessionConfig.from_env()
    try:
        state = _open_conversation(config, namespace, conversation)
    except (OSError, ValueError, KeyError) as exc:
        raise AnonymizationRefusedError(
            f"Anonymization is on and its saved state cannot be read ({type(exc).__name__})."
        ) from exc
    upstream = seen.get("ANTHROPIC_BASE_URL") or DEFAULT_UPSTREAM
    folder = Path(tempfile.mkdtemp(prefix="ccdb-anonymize-"))  # 0700
    try:
        key = os.environ[codex_responses.KEY] if backend == "codex" else None
        if backend == "codex":
            upstream = codex_responses.UPSTREAM
            if not key or len(argv) < 2 or argv[1] != "exec":
                raise AnonymizationRefusedError("Only Codex exec supports anonymization.")
        async with AnonymizingRelay(state, upstream, codex_key=key) as relay:
            if key:
                home = (
                    config.namespace_dir(f"codex:{namespace}:{conversation}") / "cli"
                    if conversation
                    else folder
                )
                home.mkdir(mode=0o700, parents=True, exist_ok=True)
                overrides = {"CODEX_HOME": str(home), "OPENAI_BASE_URL": relay.base_url}
                child = {
                    k: v
                    for k, v in env.items()
                    if not k.startswith(("OPENAI_", "CODEX_")) and k != codex_responses.KEY
                }
                provider = (
                    'model_providers.masked={name="Masked",wire_api="responses",base_url="'
                    + relay.base_url
                    + '"}'
                )
                flags = (
                    "--ignore-user-config",
                    "-c",
                    'model_provider="masked"',
                    "-c",
                    provider,
                    "-c",
                    'web_search="disabled"',
                    "-c",
                    "analytics.enabled=false",
                    "-c",
                    "features.multi_agent=false",
                    "-c",
                    "features.apps=false",
                    "-c",
                    "check_for_update_on_startup=false",
                )
                launch = AnonymizedLaunch(
                    (argv[0], "exec", *flags, *argv[2:]), {**child, **overrides}, cwd, relay
                )
            else:
                settings = folder / "settings.json"
                overrides = _cli_overrides(relay.base_url, seen)
                write_private(settings, json.dumps({"env": overrides, **_CLI_SETTINGS}))
                launch = AnonymizedLaunch(
                    argv=_anonymized_argv(argv, settings),
                    env=_anonymized_env(env, overrides),
                    cwd=cwd,
                    relay=relay,
                )
            try:
                yield launch
            finally:
                _record(relay.stats, conversation, backend)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


#: Tells the model how to read the aliases. Written without a number, because text
#: that looks like an alias is given one itself.
ALIAS_NOTE = (
    "Names in this conversation are replaced by aliases before you see them: person-N, org-N, "
    "host-N, project-N, term-N, example-N.invalid, person-N@example.invalid. Use them exactly as "
    "written. The user sees the real names, so do not write about the aliases. "
    "Two person aliases next to each other are a family name and a given name. "
    "person-N-altM is another spelling of the same family name as person-N, for example in a "
    "login or a mail address (person-N-altM@example.invalid). A reader of the real names would "
    "see that they match, so treat such a login or address as belonging to that person, and say "
    "so in a few words when only the matching name supports it. When several people share the "
    "name, ask which one is meant."
)
_CLI_SETTINGS = {"disableClaudeAiConnectors": True, "enableArtifact": False}


def _cli_overrides(base_url: str, seen: Mapping[str, str]) -> dict[str, str]:
    """Variables the CLI must see whatever its settings files say.

    An ``env`` block in a settings file beats the process environment, so a
    person's own ``ANTHROPIC_BASE_URL`` would lead around the relay. The
    ``--settings`` file beats both, and unlike an argument it is private.
    ``NO_PROXY`` is here for the same reason: what the CLI sends to the relay
    still holds real names and must not pass a proxy.
    """
    direct = {
        name: ",".join(part for part in (seen.get(name, ""), "127.0.0.1") if part)
        for name in ("NO_PROXY", "no_proxy")
    }
    return {
        "ANTHROPIC_BASE_URL": base_url,
        **dict.fromkeys(OTHER_PROVIDERS, "0"),
        **CLOSED_PATHS,
        # The first inspection of a long text can outlast the default ten minutes.
        "API_TIMEOUT_MS": "3600000",
        **direct,
    }


def _anonymized_env(env: Mapping[str, str], overrides: Mapping[str, str]) -> dict[str, str]:
    return {k: v for k, v in env.items() if not k.startswith("OTEL_")} | dict(overrides)


def _anonymized_argv(argv: Sequence[str], settings: Path) -> tuple[str, ...]:
    """Add the switches that close the ways around the relay."""
    end = argv.index("--") if "--" in argv else len(argv)
    for flag in ("--settings", "--mcp-config", "--bare"):
        if any(a == flag or a.startswith(f"{flag}=") for a in argv[:end]):
            raise AnonymizationRefusedError(
                f"Anonymization is on and cannot be combined with {flag}."
            )
    blocked = list(BLOCKED_TOOLS)
    notes: list[str] = []
    rest: list[str] = []
    skip = False
    for i, arg in enumerate(argv[:end]):
        if skip:
            skip = False
        elif arg in ("--disallowedTools", "--disallowed-tools"):
            blocked += argv[i + 1].split(",")
            skip = True
        elif arg == "--append-system-prompt":
            notes.append(argv[i + 1])  # the CLI reads only the last one
            skip = True
        else:
            rest.append(arg)
    first = next((i for i, a in enumerate(rest) if a.startswith("-")), len(rest))
    # Before the existing switches, because the tool list takes every word that follows it.
    added = [
        "--settings",
        str(settings),
        "--disallowedTools",
        ",".join(dict.fromkeys(blocked)),
        "--strict-mcp-config",
        "--append-system-prompt",
        "\n\n".join([*notes, ALIAS_NOTE]),
    ]
    return (*rest[:first], *added, *rest[first:], *argv[end:])


def _record(stats: RelayStats, conversation: str | None, backend: str) -> None:
    """Counts only. The bodies are the conversation, and are not copied to a log."""
    config = PrivacyConfig.from_env()
    path = config.audit_path
    logger.info("Anonymized launch finished: %s", stats)
    AuditLog(path, include_text=False).record(
        "session",
        thread_id=conversation,
        backend=backend,
        **{name: getattr(stats, name) for name in RelayStats.__dataclass_fields__},
    )


# ------------------------------------------------------------------- refusals


def refusal(message: str) -> StreamEvent:
    """The terminal event of a turn that anonymization did not let run."""
    return StreamEvent(raw={}, message_type=MessageType.RESULT, is_complete=True, error=message)


def anonymized_event(event: StreamEvent, launch: AnonymizedLaunch) -> StreamEvent:
    """What to show for an event of an anonymized CLI.

    The relay has restored everything but signed thinking. A final event also
    says why the turn was stopped. Output of a model before any request passed
    the relay means the CLI found another way; the caller must stop it.
    """
    if not (launch.stats.requests or launch.stats.refused) and _is_model_output(event):
        launch.bypassed = True
    if event.thinking:
        event = dataclasses.replace(event, thinking=launch.restore(event.thinking))
    if not event.is_complete or event.turn_continues:
        return event
    problem = launch.problem
    return dataclasses.replace(event, error=problem) if problem else event


def _is_model_output(event: StreamEvent) -> bool:
    if event.is_complete:
        return bool(event.output_tokens)
    message = event.raw.get("message")
    model = message.get("model") if isinstance(message, dict) else None
    # The CLI writes its own notices as assistant messages of a "<synthetic>" model.
    return event.message_type == MessageType.ASSISTANT and model != "<synthetic>"


def anonymization_refusal(runner: object, backend: str) -> StreamEvent | None:
    """The event a backend without support yields instead of starting, or None.

    Every backend asks, so a value set on the wrong runner stops the turn rather
    than being ignored.
    """
    if not getattr(runner, "anonymize", False):
        return None
    return refusal(
        f"Anonymization is on and cannot run. The {backend} backend cannot be anonymized. "
        "Use Claude Code for this conversation."
    )
