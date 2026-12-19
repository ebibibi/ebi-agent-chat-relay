# Arquitetura e testes

[Voltar ao início](../README.md)

## Arquitetura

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
    ingest_manifest.py     # Concilia attachments_manifest com os arquivos entregues
  utils/
    logger.py              # Logging setup
examples/
  ebibot/                  # Real-world example: personal bot with custom Cogs
    cogs/
      reminder.py          # /remind slash command + scheduled notifications
      auto_upgrade.py      # Self-update via GitHub webhook
      docs_sync.py         # Auto-translate docs on push
```

### Filosofia de Design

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

Mais de 1690 testes cobrindo analisador (parser), chunker, repositório, runner, streaming, gatilhos de webhook, auto-upgrade (incluindo o comando slash `/upgrade`, invocação em thread e botão de aprovação), REST API, UI do AskUserQuestion, dashboard de thread, tarefas agendadas, sincronização de sessão, AI Lounge, observabilidade entre sessões, reivindicações de recursos, relay entre sessões, retomada na inicialização, troca de modelo, detecção de compactação, embeds de progresso do TodoWrite, carregador de Cogs personalizados, análise de eventos de permissão/elicitation/modo-plan, classificação de caixa de entrada de thread, comportamento de lock por thread, protocolo SessionBackend, CodexRunner, fábrica de backends e propriedade de sessão entre backends.

## Como Este Projeto Foi Construído

**Este codebase é desenvolvido pelo [Claude Code](https://docs.anthropic.com/en/docs/claude-code)**, o agente de codificação de IA da Anthropic, sob a direção de [@ebibibi](https://github.com/ebibibi). O autor humano define os requisitos, revisa os pull requests e aprova todas as mudanças — o Claude Code faz a implementação.

Isso significa:

- **A implementação é gerada por IA** — arquitetura, código, testes, documentação
- **A revisão humana é aplicada no nível do PR** — cada mudança passa por pull requests do GitHub e CI antes do merge
- **Relatos de bugs e PRs são bem-vindos** — o Claude Code será usado para tratá-los
- **Este é um exemplo do mundo real de software de código aberto dirigido por humanos e implementado por IA**

O projeto começou em 2026-02-18 e continua a evoluir através de conversas iterativas com o Claude Code.

## Exemplo do Mundo Real

**[`examples/ebibot/`](../../../examples/ebibot)** — Um bot pessoal do Discord construído sobre este framework, incluído diretamente neste repositório. Demonstra o carregador de Cogs personalizados com:

- **ReminderCog** — Comando slash `/remind HH:MM "message"` + loop de envio de 30 segundos
- **AutoUpgradeCog** — Auto-atualização via webhook do GitHub + systemctl restart
- **DocsSyncCog** — Traduz automaticamente a documentação no push via webhook
- **AlertResponderCog** — Cog genérico de monitoramento de alertas; observa uma fonte configurável e publica notificações anotadas por severidade no Discord

Execute com: `ccdb start --cogs-dir examples/ebibot/cogs/`

> Os Cogs personalizados do EbiBot eram mantidos anteriormente em um [repositório separado](https://github.com/ebibibi/discord-bot). Agora estão co-localizados aqui para que o Claude Code sempre tenha contexto completo tanto do framework quanto das customizações — evitando duplicação acidental de funcionalidades.

## Inspirado Por

- [OpenClaw](https://github.com/openclaw/openclaw) — Reações de status emoji, debouncing de mensagens, chunking ciente de fence
- [claude-code-discord-bot](https://github.com/timoconnellaus/claude-code-discord-bot) — Abordagem CLI spawn + stream-json
- [claude-code-discord](https://github.com/zebbern/claude-code-discord) — Padrões de controle de permissão
- [claude-sandbox-bot](https://github.com/RhysSullivan/claude-sandbox-bot) — Modelo de conversa por thread
