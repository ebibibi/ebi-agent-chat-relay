# Arquitetura e contexto do projeto

← Voltar ao [README](../README.md) · [O que você pode fazer](features.md) · [Referência de recursos](reference.md) · [Primeiros passos](getting-started.md) · [Automação, agendador e API REST](automation.md) · **Arquitetura e contexto do projeto**

## Arquitetura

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

### Filosofia de design

- **CLI spawn, não API** — Invoca `claude -p --output-format stream-json`, oferecendo todos os recursos do Claude Code (CLAUDE.md, habilidades, ferramentas, memória) sem reimplementá-los. Roda na sua assinatura Claude Pro/Max — sem API key, sem cobrança por token
- **Concorrência em primeiro lugar** — Múltiplas sessões simultâneas são o caso esperado, não um caso excepcional; cada sessão recebe instruções de worktree, e o registro e o AI Lounge cuidam do resto
- **Discord como cola** — O Discord fornece UI, threading, reações, webhooks e notificações persistentes; nenhum frontend personalizado necessário
- **Framework, não aplicação** — Instale como pacote, adicione Cogs ao seu bot existente, configure via código
- **Extensibilidade sem código** — Adicione tarefas agendadas e gatilhos de webhook sem tocar no código-fonte
- **Segurança por simplicidade** — ~8000 linhas de Python auditável; apenas subprocess exec, sem expansão de shell

## Testes

```bash
uv run pytest tests/ -v --cov=claude_discord
```

Mais de 1690 testes cobrindo analisador (parser), chunker, repositório, runner, streaming, gatilhos de webhook, auto-upgrade (incluindo o comando slash `/upgrade`, invocação em thread e botão de aprovação), REST API, UI do AskUserQuestion, dashboard de thread, tarefas agendadas, sincronização de sessão, AI Lounge, observabilidade entre sessões, reservas de recursos, relay entre sessões, retomada na inicialização, troca de modelo, detecção de compactação, embeds de progresso do TodoWrite, carregador de Cogs personalizados, análise de eventos de permissão/elicitation/modo-plan, classificação de caixa de entrada de thread, comportamento de lock por thread, protocolo SessionBackend, CodexRunner, fábrica de backends e propriedade de sessão entre backends.

## Como este projeto foi construído

**Esta base de código é desenvolvida por [Claude Code](https://docs.anthropic.com/en/docs/claude-code)**, agente de programação com IA da Anthropic, sob a direção de [@ebibibi](https://github.com/ebibibi). O autor humano define requisitos, revisa pull requests e aprova todas as mudanças — Claude Code faz a implementação.

Isso significa:

- **A implementação é gerada por IA** — arquitetura, código, testes, documentação
- **A revisão humana é aplicada no nível do PR** — cada mudança passa por pull requests do GitHub e CI antes do merge
- **Relatos de bugs e PRs são bem-vindos** — o Claude Code será usado para tratá-los
- **Este é um exemplo do mundo real de software de código aberto dirigido por humanos e implementado por IA**

O projeto começou em 2026-02-18 e continua a evoluir através de conversas iterativas com o Claude Code.

## Exemplo do mundo real

**[`examples/ebibot/`](../../../examples/ebibot)** — Um bot pessoal do Discord desenvolvido com este framework e incluído no próprio repositório. Demonstra o carregador de Cogs personalizados com:

- **ReminderCog** — Comando slash `/remind HH:MM "message"` + loop de envio de 30 segundos
- **AutoUpgradeCog** — Auto-atualização via webhook do GitHub + systemctl restart
- **DocsSyncCog** — Traduz automaticamente a documentação no push via webhook
- **AlertResponderCog** — Cog genérico de monitoramento de alertas; observa uma fonte configurável e publica notificações anotadas por severidade no Discord
- **JobFailureTriageCog** — Detecta embeds de falhas nas tarefas do agendador e inicia uma sessão de triagem
- **ThreadCompletionCog** — Excluir uma thread sinaliza a conclusão do trabalho. As exclusões são processadas em lote e arquivadas por escrito com base na transcrição da sessão, pois as mensagens da thread já não estão disponíveis. O que esse registro diz e para onde ele vai vem de um arquivo prompt externo (`THREAD_COMPLETION_PROMPT_FILE`), não do Cog. A gravação está desligada até que você execute `/thread-completion on` — as variáveis de ambiente só determinam se o controle está disponível

Execute com: `ccdb start --cogs-dir examples/ebibot/cogs/`

> Os Cogs personalizados EbiBot foram mantidos anteriormente em um [repositório separado](https://github.com/ebibibi/discord-bot). Agora ficam aqui para que Claude Code sempre tenha o contexto completo do framework e das personalizações — evitando duplicar recursos por acidente.

## Inspirado por

- [OpenClaw](https://github.com/openclaw/openclaw) — Reações de status com emojis, agrupamento de mensagens rápidas e divisão de texto que respeita blocos de código
- [claude-code-discord-bot](https://github.com/timoconnellaus/claude-code-discord-bot) — Execução da CLI com stream-json
- [claude-code-discord](https://github.com/zebbern/claude-code-discord) — Padrões de controle de permissões
- [claude-sandbox-bot](https://github.com/RhysSullivan/claude-sandbox-bot) — Modelo de uma thread por conversa

---

[O que você pode fazer](features.md) · [Referência de recursos](reference.md) · [Primeiros passos](getting-started.md) · [Automação, agendador e API REST](automation.md) · **Arquitetura e contexto do projeto**
