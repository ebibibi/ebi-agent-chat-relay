# 架构与项目背景

← 返回 [README](../README.md) · [功能指南](features.md) · [功能参考](reference.md) · [快速开始与配置](getting-started.md) · [自动化、调度器与 REST API](automation.md) · **架构与项目背景**

## 架构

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

### 设计理念

- **CLI 派生而非 API** — 调用 `claude -p --output-format stream-json`，获得完整的 Claude Code 功能（CLAUDE.md、技能、工具、记忆）而无需重新实现它们。运行在你的 Claude Pro/Max 订阅上——无 API 密钥，无按 token 计费
- **并发优先** — 多个同时会话是预期情况，而非边缘情况；每个会话都获得 worktree 指令，其余由注册表和 AI 休息室处理
- **Discord 作为胶水** — Discord 提供 UI、线程、反应、webhook 和持久通知；无需自定义前端
- **框架而非应用** — 作为包安装，向你现有的 Bot 添加 Cog，通过代码配置
- **零代码可扩展性** — 无需触碰源代码即可添加定时任务和 webhook 触发器
- **化繁为简，保障安全** — 约 8000 行可审计的 Python，仅通过子进程直接执行，无 shell 展开

## 测试

```bash
uv run pytest tests/ -v --cov=claude_discord
```

1690+ 个测试覆盖解析器、分块器、仓库、runner、流式传输、webhook 触发器、自动升级（包括 `/upgrade` 斜杠命令、线程内调用和审批按钮）、REST API、AskUserQuestion UI、线程仪表板、定时任务、会话同步、AI 休息室、跨会话可观测性、资源占用、会话间转发、启动恢复、模型切换、压缩检测、TodoWrite 进度 embed、自定义 Cog 加载器、权限/elicitation/计划模式事件解析、线程收件箱分类、每线程锁行为、SessionBackend 协议、CodexRunner、后端工厂，以及跨后端会话归属。

## 本项目的构建方式

**本代码库由 [Claude Code](https://docs.anthropic.com/en/docs/claude-code)**（Anthropic 的 AI 编码代理）在 [@ebibibi](https://github.com/ebibibi) 的指导下开发。人类作者定义需求、审查 pull request 并批准所有更改——由 Claude Code 负责实现。

这意味着：

- **实现由 AI 生成** — 架构、代码、测试、文档
- **人类审查在 PR 层面进行** — 每个更改在合并前都经过 GitHub pull request 和 CI
- **欢迎 bug 报告和 PR** — 将使用 Claude Code 来处理它们
- **这是人类主导、AI 实现的开源软件的真实世界范例**

项目于 2026-02-18 启动，并通过与 Claude Code 的迭代对话不断演进。

## 实际案例

**[`examples/ebibot/`](../../../examples/ebibot)** — 一个基于此框架构建的个人 Discord Bot，就包含在本仓库中。它展示了自定义 Cog 加载器，包含：

- **ReminderCog** — `/remind HH:MM "message"` 斜杠命令 + 30 秒发送循环
- **AutoUpgradeCog** — 通过 GitHub webhook + systemctl restart 自我更新
- **DocsSyncCog** — 通过 webhook 在推送时自动翻译文档
- **AlertResponderCog** — 通用告警监控 Cog；监视一个可配置来源并向 Discord 发布带严重程度注释的通知
- **JobFailureTriageCog** — 接收调度器的任务失败嵌入消息并启动分流会话
- **ThreadCompletionCog** — 删除线程表示工作完成。由于线程消息已消失，系统根据会话记录批量归档删除事件，生成书面记录。内容和去向由外部提示文件（`THREAD_COMPLETION_PROMPT_FILE`）决定，独立于 Cog。运行 `/thread-completion on` 才会开启记录，环境变量仅决定是否提供该开关

运行方式：`ccdb start --cogs-dir examples/ebibot/cogs/`

> EbiBot 的自定义 Cog 此前维护在一个[独立仓库](https://github.com/ebibibi/discord-bot)中。它们现在共置于此处，以便 Claude Code 始终对框架和定制内容都拥有完整上下文——防止意外的功能重复。

## 灵感来源

- [OpenClaw](https://github.com/openclaw/openclaw) — 表情状态反应、消息防抖、fence 感知分块
- [claude-code-discord-bot](https://github.com/timoconnellaus/claude-code-discord-bot) — CLI 派生 + stream-json 方法
- [claude-code-discord](https://github.com/zebbern/claude-code-discord) — 权限控制模式
- [claude-sandbox-bot](https://github.com/RhysSullivan/claude-sandbox-bot) — 每线程对话模型

---

[功能指南](features.md) · [功能参考](reference.md) · [快速开始与配置](getting-started.md) · [自动化、调度器与 REST API](automation.md) · **架构与项目背景**
