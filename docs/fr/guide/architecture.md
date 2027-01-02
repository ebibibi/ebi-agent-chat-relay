# Architecture et historique du projet

← Retour au [README](../README.md) · [Possibilités](features.md) · [Référence des fonctionnalités](reference.md) · [Prise en main](getting-started.md) · [Automatisation, planificateur et API REST](automation.md) · **Architecture et historique du projet**

## Architecture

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

### Principes de conception

- **Lancement par CLI sans passer par l’API** — L’appel à `claude -p --output-format stream-json` donne accès à toutes les fonctions de Claude Code (CLAUDE.md, compétences, outils, mémoire) sans les réimplémenter. Votre abonnement Claude Pro/Max suffit, sans clé API ni facturation au jeton.
- **Priorité au parallélisme** — Plusieurs sessions simultanées constituent le cas normal. Chaque session reçoit des instructions sur les arbres de travail. Le registre et AI Lounge assurent le reste.
- **Discord comme point de liaison** — Discord fournit l’interface, les fils, les réactions, les webhooks et les notifications persistantes. Aucune interface sur mesure n’est nécessaire.
- **Un cadre de développement à intégrer** — Installez le paquet, ajoutez les Cogs à votre bot existant et configurez-les dans le code.
- **Extensions sans programmation** — Ajoutez des tâches planifiées et des déclencheurs webhook sans toucher aux sources.
- **Sécurité par la simplicité** — Environ 8 000 lignes de Python vérifiables, exécution directe de sous-processus sans expansion par un shell.

## Tests

```bash
uv run pytest tests/ -v --cov=claude_discord
```

Plus de 1 690 tests couvrent l’analyseur, le découpage, le dépôt de données, l’exécuteur, la diffusion en continu, les déclencheurs webhook, la mise à niveau automatique (dont la commande slash `/upgrade`, l’appel depuis un fil et le bouton d’approbation), l’API REST, l’interface AskUserQuestion, le tableau des fils, les tâches planifiées, la synchronisation des sessions, AI Lounge, l’observation des autres sessions, la réservation de ressources, le relais entre sessions, la reprise au démarrage, le changement de modèle, la détection du compactage, les encarts de progression TodoWrite, le chargement des Cogs personnalisés, l’analyse des événements d’autorisation, de demande de saisie et de mode plan, le classement des fils dans la boîte de réception, les verrous par fil, le protocole SessionBackend, CodexRunner, la fabrique de moteurs et la gestion des sessions entre moteurs.

<a id="how-this-project-was-built"></a>

## Réalisation du projet

**[Claude Code](https://docs.anthropic.com/en/docs/claude-code) développe ce projet** en tant qu’agent de développement IA d’Anthropic sous la direction de [@ebibibi](https://github.com/ebibibi). L’auteur humain définit les besoins, examine les pull requests et approuve chaque modification. Claude Code se charge de la réalisation.

En pratique, cela signifie que

- **l’IA produit l’implémentation** — architecture, code, tests et documentation ;
- **la revue humaine se fait au niveau des PR** — chaque modification passe par une pull request GitHub et la CI avant fusion ;
- **les rapports de bogues et les PR sont les bienvenus** — Claude Code servira à les traiter ;
- **ce projet est un exemple concret de logiciel open source dirigé par un humain et réalisé par une IA**.

Le projet a débuté le 18 février 2026 et continue d’évoluer au fil des échanges avec Claude Code.

## Exemple concret

**[`examples/ebibot/`](../../../examples/ebibot)** — Ce bot Discord personnel construit avec le framework et fourni dans ce dépôt illustre le chargement de Cogs personnalisés.

- **ReminderCog** — Commande slash `/remind HH:MM "message"` et boucle d’envoi toutes les 30 secondes.
- **AutoUpgradeCog** — Mise à jour automatique via webhook GitHub et redémarrage par systemctl.
- **DocsSyncCog** — Traduction automatique de la documentation à chaque push via webhook.
- **AlertResponderCog** — Cog générique de surveillance des alertes. Il surveille une source configurable et publie des notifications avec niveau de gravité sur Discord.
- **JobFailureTriageCog** — Détecte les encarts d’échec des tâches du planificateur et lance une session de diagnostic.
- **ThreadCompletionCog** — Supprimer un fil signifie que le travail est fini. Les suppressions sont regroupées et consignées par écrit à partir des transcriptions des sessions, les messages ayant déjà disparu. Un fichier d’instructions externe (`THREAD_COMPLETION_PROMPT_FILE`) détermine le contenu et la destination du compte rendu à la place du Cog. L’enregistrement reste désactivé jusqu’à l’exécution de `/thread-completion on`. Les variables d’environnement déterminent uniquement la disponibilité de cette commande.

Lancez le bot avec `ccdb start --cogs-dir examples/ebibot/cogs/`.

> Les Cogs personnalisés d’EbiBot étaient auparavant maintenus dans un [dépôt distinct](https://github.com/ebibibi/discord-bot). Ils sont désormais réunis ici afin que Claude Code dispose de tout le contexte du framework et de ses personnalisations et évite de reproduire des fonctions existantes.

## Sources d’inspiration

- [OpenClaw](https://github.com/openclaw/openclaw) — Réactions emoji pour l’état, regroupement des messages rapprochés et découpage respectant les blocs de code.
- [claude-code-discord-bot](https://github.com/timoconnellaus/claude-code-discord-bot) — Lancement de la CLI avec stream-json.
- [claude-code-discord](https://github.com/zebbern/claude-code-discord) — Méthodes de contrôle des autorisations.
- [claude-sandbox-bot](https://github.com/RhysSullivan/claude-sandbox-bot) — Un fil par conversation.

---

[Possibilités](features.md) · [Référence des fonctionnalités](reference.md) · [Prise en main](getting-started.md) · [Automatisation, planificateur et API REST](automation.md) · **Architecture et historique du projet**
