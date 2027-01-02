# Arquitectura y contexto del proyecto

← Volver al [README](../README.md) · [Qué puedes hacer](features.md) · [Referencia de funciones](reference.md) · [Primeros pasos](getting-started.md) · [Automatización, programador y API REST](automation.md) · **Arquitectura y contexto del proyecto**

## Arquitectura

```
claude_code_core/          # Shared core library (backend-agnostic)
  backend.py               # SessionBackend protocol + create_backend() factory
  codex_runner.py          # OpenAI Codex CLI backend
  runner.py                # Claude CLI subprocess manager
  bundled_skills.py        # Skills that ship with the package; the files are in agent_plugin/
  parser.py                # stream-json event parser
  types.py                 # Type definitions for SDK messages
  models.py                # SQLite schema
  session_repo.py          # Session CRUD
  thread_search.py         # /search orchestration — summary + body merge, dedupe by thread
  transcript_search.py     # grep/scan of ~/.claude/projects transcripts + snippet extraction;
                           # find_transcript() locates one session's file without knowing its cwd
  transcript_scan.py       # The scan itself, run as a process of its own (ADR-0054)
  lounge_repo.py           # AI Lounge message CRUD
  rewind.py                # Session rewind helpers
  privacy/                 # Anonymization: message gateway for /ask, and the relay + name detector
                           # for whole Claude Code and Codex conversations (ADR-0055, ADR-0058)
claude_discord/
  main.py                  # Standalone entry point (setup_bridge + custom cog loader)
  cli.py                   # CLI entry point (ccdb setup/start/anonymize/jobs commands)
  listening.py             # Opens a listening port; names the port and the setting when it is taken
  setup.py                 # setup_bridge() — one-call Cog wiring
  cog_loader.py            # Dynamic custom Cog loader (CUSTOM_COGS_DIR)
  bot.py                   # Discord Bot class
  protocols.py             # Shared protocols (DrainAware)
  frontend.py              # DiscordFrontend — resolve/create a conversation by key
  stores.py                # build_session_stores() — every repo, no frontend
  anonymize_policy.py      # Whether a conversation is anonymized, and why (ADR-0056)
  anonymize_link.py        # The one place that calls the anonymizing relay in claude_code_core/privacy
  concurrency.py           # Worktree instructions + active session registry
  collision.py             # File-write tracking + collision rules (pure, clock-injected)
  lounge.py                # AI Lounge prompt builder
  session_turns.py         # Console and Teams turn preparation, resume, and dispatch
  opening_material.py      # with_opening() — adds a deferred conversation's first post as background
  session_view.py          # Cross-session views for GET /api/sessions (pure merge logic)
  session_slots.py         # Steerable session slot queue (prioritize / defer / pause + auto-resume)
  pause_offer.py           # Asks whether to pause a recurring task that keeps failing
  relay.py                 # RelayGuard + relay prompt wrapper (hop/duplicate/burst limits)
  jobs/                    # Private command jobs: files, timing, process, engine, `ccdb jobs` (ADR-0061)
  session_sync.py          # CLI session discovery and import
  worktree.py              # WorktreeManager — safe git worktree lifecycle
  cogs/
    claude_chat.py         # Interactive chat (thread creation, message handling)
    skill_command.py       # /skill slash command with autocomplete
    _session_command.py    # Shared Discord thread and session checks for slash commands
    session_manage.py      # /sessions, /search, /sync-sessions, /resume, /resume-info, /sync-settings
    session_queue.py       # /queue — see and steer the session slot queue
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
    task_run_repo.py       # Result of each scheduled task run
    ask_repo.py            # Pending AskUserQuestion CRUD
    notification_repo.py   # Scheduled notification CRUD
    lounge_repo.py         # AI Lounge message CRUD
    claims_repo.py         # Advisory resource claim CRUD (TTL-bound)
    resume_repo.py         # Startup resume CRUD (pending resumes across bot restarts)
    settings_repo.py       # Per-guild settings
    frontend_thread_repo.py  # ThreadKey → where the conversation lives
    pending_opening_repo.py  # First post of a deferred Teams conversation, kept until its session is saved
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
    slot_views.py          # Queue buttons/menus (⏫ / ⏬ / ⏸) for the waiting message and /queue
    file_sender.py         # File delivery via .ccdb-attachments
    inbox_classifier.py    # classify() — lightweight claude -p call to label sessions
    thread_renamer.py      # suggest_title() — background claude -p call for auto thread naming
  ext/
    api_server.py          # REST API (optional, requires aiohttp)
    ingest_manifest.py     # Reconciles attachments_manifest against delivered files
    teams_sync.py          # have/want negotiation behind /api/teams/sync (plan + push)
    teams_store.py         # TeamsVaultStore — one file per message, chain.jsonl, _history/
  utils/
    logger.py              # Logging setup
examples/
  ebibot/                  # Real-world example: personal bot with custom Cogs
    cogs/
      reminder.py          # /remind slash command + scheduled notifications
      auto_upgrade.py      # Self-update via GitHub webhook
      docs_sync.py         # Auto-translate docs on push
```

### Filosofía de diseño

- **Ejecución de la CLI sin API** — Invoca `claude -p --output-format stream-json` para aprovechar todas las funciones de Claude Code (CLAUDE.md, habilidades, herramientas y memoria) sin reimplementarlas. Usa tu suscripción Claude Pro/Max sin clave de API ni cargos por token
- **Concurrencia desde el diseño** — Varias sesiones simultáneas son el caso habitual. Cada sesión recibe instrucciones sobre árboles de trabajo y el registro y AI Lounge se encargan del resto
- **Discord como nexo** — Discord aporta interfaz, hilos, reacciones, webhooks y notificaciones persistentes sin necesidad de una interfaz propia
- **Marco de desarrollo** — Instálalo como paquete, añade Cogs a tu bot actual y configúralo mediante código
- **Extensibilidad sin código** — Añade tareas programadas y disparadores webhook sin tocar el código fuente
- **Seguridad mediante simplicidad** — Unas 8000 líneas de Python auditables. Solo ejecución directa de subprocesos, sin expansión del intérprete de comandos

## Pruebas

```bash
uv run pytest tests/ -v --cov=claude_discord
```

Más de 1690 pruebas cubren el analizador, el divisor de mensajes, el repositorio, el ejecutor, la transmisión en directo, los disparadores webhook, la actualización automática (incluidos el comando de barra `/upgrade`, la invocación desde un hilo y el botón de aprobación), la API REST, la interfaz de AskUserQuestion, el panel de hilos, las tareas programadas, la sincronización de sesiones, AI Lounge, la observabilidad entre sesiones, las reservas de recursos, la comunicación entre sesiones, la reanudación al arrancar, el cambio de modelo, la detección de compactación, las tarjetas de progreso de TodoWrite, el cargador de Cogs personalizados, el análisis de eventos de permisos, solicitud de datos y modo de planificación, la clasificación de la bandeja de hilos, el bloqueo por hilo, el protocolo SessionBackend, CodexRunner, la fábrica de backends y la titularidad de sesiones entre backends.

## Cómo se creó este proyecto

**[Claude Code](https://docs.anthropic.com/en/docs/claude-code) desarrolla este código**. Es el agente de programación de IA de Anthropic y trabaja bajo la dirección de [@ebibibi](https://github.com/ebibibi). El autor humano define los requisitos, revisa las PR y aprueba todos los cambios. Claude Code se encarga de la implementación.

Esto implica lo siguiente.

- **La IA genera la implementación** — Arquitectura, código, pruebas y documentación
- **Las personas revisan cada PR** — Todo cambio pasa por una solicitud de incorporación en GitHub y por CI antes de fusionarse
- **Se agradecen informes de errores y PR** — Se atenderán con Claude Code
- **Este es un ejemplo real de software de código abierto dirigido por una persona e implementado por IA**

El proyecto nació el 2026-02-18 y sigue evolucionando mediante conversaciones sucesivas con Claude Code.

## Ejemplo real

**[`examples/ebibot/`](../../../examples/ebibot)** — Bot personal de Discord creado con este marco e incluido en el repositorio. Demuestra el uso del cargador de Cogs personalizados con los siguientes componentes.

- **ReminderCog** — Comando de barra `/remind HH:MM "message"` y bucle de envío cada 30 segundos
- **AutoUpgradeCog** — Actualización autónoma mediante webhook de GitHub y systemctl restart
- **DocsSyncCog** — Traducción automática de documentación mediante webhook al enviar cambios
- **AlertResponderCog** — Cog genérico que vigila una fuente configurable y publica notificaciones con nivel de gravedad en Discord
- **JobFailureTriageCog** — Detecta tarjetas de error de trabajos del programador e inicia una sesión de diagnóstico
- **ThreadCompletionCog** — Borrar un hilo significa que el trabajo ha terminado. Las eliminaciones se agrupan y se archivan en un registro escrito a partir de la transcripción de la sesión, pues los mensajes ya han desaparecido. Un archivo externo de instrucciones (`THREAD_COMPLETION_PROMPT_FILE`) determina el contenido y destino del registro independientemente del Cog. El registro permanece desactivado hasta ejecutar `/thread-completion on`. Las variables de entorno solo determinan si existe el interruptor

Ejecútalo con `ccdb start --cogs-dir examples/ebibot/cogs/`

> Los Cogs personalizados de EbiBot se mantenían antes en un [repositorio aparte](https://github.com/ebibibi/discord-bot). Ahora se alojan aquí para que Claude Code siempre disponga de todo el contexto del marco y sus personalizaciones y evite duplicar funciones por accidente.

## Fuentes de inspiración

- [OpenClaw](https://github.com/openclaw/openclaw) — Reacciones de estado con emojis, agrupación de mensajes sucesivos y división que respeta los bloques de código
- [claude-code-discord-bot](https://github.com/timoconnellaus/claude-code-discord-bot) — Ejecución de CLI y uso de stream-json
- [claude-code-discord](https://github.com/zebbern/claude-code-discord) — Patrones de control de permisos
- [claude-sandbox-bot](https://github.com/RhysSullivan/claude-sandbox-bot) — Modelo de un hilo por conversación

---

[Qué puedes hacer](features.md) · [Referencia de funciones](reference.md) · [Primeros pasos](getting-started.md) · [Automatización, programador y API REST](automation.md) · **Arquitectura y contexto del proyecto**
