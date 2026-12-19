# Architecture et tests

[Retour à l’accueil](../README.md)

## Architecture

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
    ingest_manifest.py     # Rapproche attachments_manifest des fichiers livrés
  utils/
    logger.py              # Logging setup
examples/
  ebibot/                  # Real-world example: personal bot with custom Cogs
    cogs/
      reminder.py          # /remind slash command + scheduled notifications
      auto_upgrade.py      # Self-update via GitHub webhook
      docs_sync.py         # Auto-translate docs on push
```

### Philosophie de Conception

- **Spawn de CLI, pas d'API** — Invoque `claude -p --output-format stream-json`, offrant toutes les fonctionnalités de Claude Code (CLAUDE.md, skills, outils, mémoire) sans les réimplémenter. S'exécute sur votre abonnement Claude Pro/Max — pas de clé API, pas de facturation par token
- **Concurrence d'abord** — Plusieurs sessions simultanées sont le cas attendu, pas un cas limite ; chaque session reçoit les instructions de worktree, le registre et l'AI Lounge gèrent le reste
- **Discord comme colle** — Discord fournit l'UI, le threading, les réactions, les webhooks et les notifications persistantes ; aucun frontend personnalisé nécessaire
- **Framework, pas application** — Installez comme package, ajoutez des Cogs à votre bot existant, configurez par code
- **Extensibilité sans code** — Ajoutez des tâches planifiées et des déclencheurs webhook sans toucher au code source
- **Sécurité par simplicité** — ~8000 lignes de Python auditable ; uniquement subprocess exec, pas d'expansion de shell

## Tests

```bash
uv run pytest tests/ -v --cov=claude_discord
```

Plus de 1690 tests couvrant l'analyseur, le chunker, le référentiel, le runner, le streaming, les déclencheurs webhook, l'auto-mise à jour (y compris la commande slash `/upgrade`, l'invocation depuis un fil et le bouton d'approbation), l'API REST, l'UI AskUserQuestion, le tableau de bord des fils, les tâches planifiées, la synchronisation de session, l'AI Lounge, l'observabilité inter-sessions, les réclamations de ressources, le relais de session à session, la reprise au démarrage, le changement de modèle, la détection de compaction, les embeds de progression TodoWrite, le chargeur de Cogs personnalisés, l'analyse des événements de permission/elicitation/mode-plan, la classification de la boîte de réception des fils, le comportement de verrou par fil, le protocole SessionBackend, CodexRunner, la fabrique de backends et la propriété de session inter-backends.

## Comment ce Projet a été Construit

**Ce codebase est développé par [Claude Code](https://docs.anthropic.com/en/docs/claude-code)**, l'agent de codage IA d'Anthropic, sous la direction de [@ebibibi](https://github.com/ebibibi). L'auteur humain définit les exigences, révise les pull requests et approuve tous les changements — Claude Code fait l'implémentation.

Cela signifie :

- **L'implémentation est générée par IA** — architecture, code, tests, documentation
- **La revue humaine s'applique au niveau des PR** — chaque changement passe par des pull requests GitHub et la CI avant d'être fusionné
- **Les rapports de bugs et PRs sont les bienvenus** — Claude Code sera utilisé pour les traiter
- **C'est un exemple concret de logiciel open source dirigé par l'humain et implémenté par l'IA**

Le projet a commencé le 2026-02-18 et continue d'évoluer grâce à des conversations itératives avec Claude Code.

## Exemple Réel

**[`examples/ebibot/`](../../../examples/ebibot)** — Un bot Discord personnel construit sur ce framework, inclus directement dans ce dépôt. Démontre le chargeur de Cog personnalisé avec :

- **ReminderCog** — Commande slash `/remind HH:MM "message"` + boucle d'envoi de 30 secondes
- **AutoUpgradeCog** — Auto-mise à jour via webhook GitHub + redémarrage systemctl
- **DocsSyncCog** — Traduction automatique de la documentation au push via webhook
- **AlertResponderCog** — Cog de surveillance d'alertes générique ; surveille une source configurable et publie des notifications annotées par sévérité sur Discord

Exécutez-le avec : `ccdb start --cogs-dir examples/ebibot/cogs/`

> Les Cogs personnalisés d'EbiBot étaient auparavant maintenus dans un [dépôt séparé](https://github.com/ebibibi/discord-bot). Ils sont désormais co-localisés ici pour que Claude Code ait toujours le contexte complet du framework et des personnalisations — évitant une duplication accidentelle de fonctionnalités.

## Inspiré Par

- [OpenClaw](https://github.com/openclaw/openclaw) — Réactions emoji de statut, debouncing de messages, chunking conscient des fences
- [claude-code-discord-bot](https://github.com/timoconnellaus/claude-code-discord-bot) — Approche CLI spawn + stream-json
- [claude-code-discord](https://github.com/zebbern/claude-code-discord) — Modèles de contrôle de permissions
- [claude-sandbox-bot](https://github.com/RhysSullivan/claude-sandbox-bot) — Modèle de conversation par fil
