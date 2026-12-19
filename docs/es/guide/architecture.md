# Arquitectura y pruebas

[Volver al inicio](../README.md)

## Arquitectura

```
claude_code_core/          # Shared core library (backend-agnostic)
  backend.py               # SessionBackend protocol + create_backend() factory
  codex_runner.py          # OpenAI Codex CLI backend
  runner.py                # Claude CLI subprocess manager
  parser.py                # stream-json event parser
  types.py                 # Type definitions for SDK messages
  models.py                # SQLite schema
  session_repo.py          # Session CRUD
  lounge_repo.py           # AI Lounge message CRUD
  rewind.py                # Session rewind helpers
claude_discord/
  main.py                  # Standalone entry point (setup_bridge + custom cog loader)
  cli.py                   # CLI entry point (ccdb setup/start commands)
  setup.py                 # setup_bridge() — one-call Cog wiring
  cog_loader.py            # Dynamic custom Cog loader (CUSTOM_COGS_DIR)
  bot.py                   # Discord Bot class
  protocols.py             # Shared protocols (DrainAware)
  frontend.py              # DiscordFrontend — resolve/create a conversation by key
  stores.py                # build_session_stores() — every repo, no frontend
  concurrency.py           # Worktree instructions + active session registry
  collision.py             # File-write tracking + collision rules (pure, clock-injected)
  lounge.py                # AI Lounge prompt builder
  session_view.py          # Cross-session views for GET /api/sessions (pure merge logic)
  relay.py                 # RelayGuard + relay prompt wrapper (hop/cooldown/rate limits)
  session_sync.py          # CLI session discovery and import
  worktree.py              # WorktreeManager — safe git worktree lifecycle
  cogs/
    claude_chat.py         # Interactive chat (thread creation, message handling)
    skill_command.py       # /skill slash command with autocomplete
    session_manage.py      # /sessions, /sync-sessions, /resume, /resume-info, /sync-settings
    session_sync.py        # Thread-creation and message-posting logic for sync-sessions
    prompt_builder.py      # build_prompt_and_images() — pure function, no Cog/Bot state
    scheduler.py           # Periodic Claude Code task executor
    webhook_trigger.py     # Webhook → Claude Code task execution (CI/CD)
    auto_upgrade.py        # Webhook → package upgrade + drain-aware restart
    collision_watch.py     # Announces sessions writing the same files (60s loop)
    event_processor.py     # EventProcessor — state machine for stream-json events
    run_config.py          # RunConfig dataclass — bundles all CLI execution params
    _run_helper.py         # Thin orchestration layer (run_claude_with_config + shim)
  claude/
    runner.py              # Re-exports ClaudeRunner from claude_code_core
    parser.py              # Re-exports parse_line from claude_code_core
    types.py               # Re-exports type definitions from claude_code_core
  database/
    models.py              # SQLite schema
    repository.py          # Session CRUD
    task_repo.py           # Scheduled task CRUD
    ask_repo.py            # Pending AskUserQuestion CRUD
    notification_repo.py   # Scheduled notification CRUD
    lounge_repo.py         # AI Lounge message CRUD
    claims_repo.py         # Advisory resource claim CRUD (TTL-bound)
    resume_repo.py         # Startup resume CRUD (pending resumes across bot restarts)
    settings_repo.py       # Per-guild settings
    frontend_thread_repo.py  # ThreadKey → where the conversation lives
    inbox_repo.py          # Thread inbox CRUD (THREAD_INBOX_ENABLED)
  discord_ui/
    status.py              # Emoji reaction manager (debounced)
    chunker.py             # Fence- and table-aware message splitting
    embeds.py              # Discord embed builders
    views.py               # Stop button and shared UI components
    prompt_views.py        # ChoiceView / FormModal — renders the protocol's prompts
    mentions.py            # user_mention_kwargs() — notify requester when Claude pauses for input
    ask_bus.py             # Event bus for AskUserQuestion communication
    ask_view.py            # Buttons/Select Menus for AskUserQuestion
    ask_handler.py         # collect_ask_answers() — AskUserQuestion UI + DB lifecycle
    streaming_manager.py   # StreamingMessageManager — debounced in-place message edits
    tool_timer.py          # LiveToolTimer — elapsed time counter for long-running tools
    thread_dashboard.py    # Live pinned embed showing session states
    file_sender.py         # File delivery via .ccdb-attachments
    inbox_classifier.py    # classify() — lightweight claude -p call to label sessions
    thread_renamer.py      # suggest_title() — background claude -p call for auto thread naming
  ext/
    api_server.py          # REST API (optional, requires aiohttp)
    ingest_manifest.py     # Concilia attachments_manifest con los archivos entregados
  utils/
    logger.py              # Logging setup
examples/
  ebibot/                  # Real-world example: personal bot with custom Cogs
    cogs/
      reminder.py          # /remind slash command + scheduled notifications
      auto_upgrade.py      # Self-update via GitHub webhook
      docs_sync.py         # Auto-translate docs on push
```

### Filosofía de Diseño

- **Spawn de CLI, no API** — Invoca `claude -p --output-format stream-json`, obteniendo todas las características de Claude Code (CLAUDE.md, habilidades, herramientas, memoria) sin reimplementarlas. Se ejecuta sobre tu suscripción Claude Pro/Max — sin API key, sin facturación por token
- **Concurrencia primero** — Múltiples sesiones simultáneas son el caso esperado, no un caso límite; cada sesión recibe instrucciones de worktree, el registro y el AI Lounge se encargan del resto
- **Discord como pegamento** — Discord proporciona UI, hilos, reacciones, webhooks y notificaciones persistentes; no se necesita un frontend personalizado
- **Framework, no aplicación** — Instala como paquete, añade Cogs a tu bot existente, configura mediante código
- **Extensibilidad sin código** — Añade tareas programadas y disparadores de webhook sin tocar el código fuente
- **Seguridad por simplicidad** — ~8000 líneas de Python auditable; solo subprocess exec, sin expansión de shell

## Pruebas

```bash
uv run pytest tests/ -v --cov=claude_discord
```

Más de 1690 pruebas que cubren el analizador, chunker, repositorio, runner, streaming, disparadores de webhook, auto-actualización (incluidos el comando slash `/upgrade`, la invocación desde hilo y el botón de aprobación), REST API, AskUserQuestion UI, panel de hilos, tareas programadas, sincronización de sesiones, AI Lounge, observabilidad entre sesiones, reclamaciones de recursos, retransmisión de sesión a sesión, reanudación al inicio, cambio de modelo, detección de compact, embeds de progreso TodoWrite, cargador de Cogs personalizados, análisis de eventos de permisos/elicitation/modo-plan, clasificación de la bandeja de entrada de hilos, comportamiento de bloqueo por hilo, protocolo SessionBackend, CodexRunner, fábrica de backends y propiedad de sesión entre backends.

## Cómo se Construyó este Proyecto

**Este codebase es desarrollado por [Claude Code](https://docs.anthropic.com/en/docs/claude-code)**, el agente de codificación con IA de Anthropic, bajo la dirección de [@ebibibi](https://github.com/ebibibi). El autor humano define los requisitos, revisa los pull requests y aprueba todos los cambios — Claude Code hace la implementación.

Esto significa:

- **La implementación es generada por IA** — arquitectura, código, pruebas, documentación
- **La revisión humana se aplica a nivel de PR** — cada cambio pasa por pull requests de GitHub y CI antes de hacer merge
- **Los reportes de errores y PRs son bienvenidos** — Claude Code se usará para atenderlos
- **Este es un ejemplo del mundo real de software de código abierto dirigido por humanos e implementado por IA**

El proyecto comenzó el 2026-02-18 y continúa evolucionando a través de conversaciones iterativas con Claude Code.

## Ejemplo del Mundo Real

**[`examples/ebibot/`](../../../examples/ebibot)** — Un bot personal de Discord construido sobre este framework, incluido directamente en este repositorio. Demuestra el cargador de Cogs personalizado con:

- **ReminderCog** — Comando slash `/remind HH:MM "message"` + ciclo de envío de 30 segundos
- **AutoUpgradeCog** — Auto-actualización mediante webhook de GitHub + systemctl restart
- **DocsSyncCog** — Auto-traducción de documentación en cada push mediante webhook
- **AlertResponderCog** — Cog genérico de monitoreo de alertas; observa una fuente configurable y publica notificaciones anotadas por severidad en Discord

Ejecútalo con: `ccdb start --cogs-dir examples/ebibot/cogs/`

> Los Cogs personalizados de EbiBot se mantenían anteriormente en un [repositorio separado](https://github.com/ebibibi/discord-bot). Ahora están ubicados aquí para que Claude Code siempre tenga el contexto completo tanto del framework como de las personalizaciones — evitando la duplicación accidental de características.

## Inspirado Por

- [OpenClaw](https://github.com/openclaw/openclaw) — Reacciones emoji de estado, debouncing de mensajes, chunking consciente de fences
- [claude-code-discord-bot](https://github.com/timoconnellaus/claude-code-discord-bot) — Enfoque de spawn de CLI + stream-json
- [claude-code-discord](https://github.com/zebbern/claude-code-discord) — Patrones de control de permisos
- [claude-sandbox-bot](https://github.com/RhysSullivan/claude-sandbox-bot) — Modelo de conversación por hilo
