# 아키텍처와 프로젝트 배경

← [README로 돌아가기](../README.md) · [할 수 있는 일](features.md) · [기능 참조](reference.md) · [시작하기](getting-started.md) · [자동화, 스케줄러 및 REST API](automation.md) · **아키텍처와 프로젝트 배경**

## 아키텍처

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

### 설계 철학

- **CLI 스폰, API 아님** — `claude -p --output-format stream-json`을 호출하여, 재구현 없이 완전한 Claude Code 기능(CLAUDE.md, 스킬, 도구, 메모리)을 제공. Claude Pro/Max 구독으로 실행 — API 키 없음, 토큰당 요금 없음
- **동시성 우선** — 여러 동시 세션이 엣지 케이스가 아니라 예상 사례; 모든 세션이 worktree 지침을 받고, 레지스트리와 AI Lounge가 나머지를 처리
- **Discord를 접착제로** — Discord가 UI, 스레딩, 반응, webhook, 지속적인 알림을 제공; 커스텀 프론트엔드 불필요
- **프레임워크, 애플리케이션 아님** — 패키지로 설치, 기존 봇에 Cog 추가, 코드로 구성
- **코드 없는 확장성** — 소스를 건드리지 않고 예약 작업 및 webhook 트리거 추가
- **단순함으로 보안** — 약 8000줄의 감사 가능한 Python; subprocess exec만, 쉘 확장 없음

## 테스트

```bash
uv run pytest tests/ -v --cov=claude_discord
```

파서, 청커, 저장소, 러너, 스트리밍, webhook 트리거, 자동 업그레이드(`/upgrade` 슬래시 명령, 스레드 호출, 승인 버튼 포함), REST API, AskUserQuestion UI, 스레드 대시보드, 예약 작업, 세션 동기화, AI Lounge, 세션 간 관찰 가능성, 리소스 클레임, 세션 간 릴레이, 시작 재개, 모델 전환, 압축 감지, TodoWrite 진행 embed, 커스텀 Cog 로더, 권한/elicitation/계획 모드 이벤트 파싱, 스레드 수신함 분류, 스레드별 락 동작, SessionBackend 프로토콜, CodexRunner, 백엔드 팩토리, 백엔드 간 세션 소유권을 커버하는 1690+ 테스트.

## 이 프로젝트의 구축 방법

**이 코드베이스는 Anthropic의 AI 코딩 에이전트인 [Claude Code](https://docs.anthropic.com/en/docs/claude-code)가** [@ebibibi](https://github.com/ebibibi)의 지도 하에 개발합니다. 인간 저자는 요구사항을 정의하고, 풀 리퀘스트를 리뷰하고, 모든 변경사항을 승인합니다 — Claude Code가 구현을 담당합니다.

이것이 의미하는 바는:

- **구현이 AI 생성됨** — 아키텍처, 코드, 테스트, 문서
- **인간 리뷰가 PR 수준에서 적용됨** — 모든 변경은 머지 전에 GitHub 풀 리퀘스트와 CI를 거침
- **버그 보고와 PR 환영** — Claude Code가 이를 처리하는 데 사용됨
- **이것은 인간이 지시하고 AI가 구현하는 오픈소스 소프트웨어의 실제 예시**

프로젝트는 2026-02-18에 시작되었으며, Claude Code와의 반복적인 대화를 통해 계속 발전하고 있습니다.

## 실제 사례

**[`examples/ebibot/`](../../../examples/ebibot)** — 이 프레임워크로 만든 개인 Discord 봇으로 이 저장소에 포함됩니다. 다음 예를 통해 사용자 지정 Cog 로더를 보여 줍니다.

- **ReminderCog** — `/remind HH:MM "message"` 슬래시 명령 + 30초 전송 루프
- **AutoUpgradeCog** — GitHub webhook + systemctl restart를 통한 자가 업데이트
- **DocsSyncCog** — 푸시 시 webhook을 통한 자동 문서 번역
- **AlertResponderCog** — 범용 알림 모니터링 Cog; 구성 가능한 소스를 감시하고 심각도가 주석된 알림을 Discord에 게시
- **JobFailureTriageCog** — 스케줄러 작업 실패 임베드를 감지해 원인 분류 세션을 시작합니다.
- **ThreadCompletionCog** — 스레드를 삭제하면 작업이 끝난 것으로 봅니다. 이미 스레드 메시지가 사라졌으므로 여러 삭제 건을 모아 세션 기록을 바탕으로 문서를 작성해 보관합니다. 기록 내용과 대상은 Cog 외부의 프롬프트 파일(`THREAD_COMPLETION_PROMPT_FILE`)로 정합니다. `/thread-completion on`를 실행하기 전까지 기록은 꺼져 있으며 환경 변수는 스위치 제공 여부만 결정합니다.

실행: `ccdb start --cogs-dir examples/ebibot/cogs/`

> EbiBot 커스텀 Cog는 이전에 [별도 저장소](https://github.com/ebibibi/discord-bot)에서 관리되었습니다. 이제 Claude Code가 프레임워크와 커스터마이징 양쪽의 전체 컨텍스트를 항상 가지도록 여기에 함께 배치되어 있습니다 — 실수로 인한 기능 중복을 방지합니다.

## 영감을 받은 프로젝트

- [OpenClaw](https://github.com/openclaw/openclaw) — 이모지 상태 반응, 메시지 디바운싱, fence 인식 청킹
- [claude-code-discord-bot](https://github.com/timoconnellaus/claude-code-discord-bot) — CLI 스폰 + stream-json 접근 방식
- [claude-code-discord](https://github.com/zebbern/claude-code-discord) — 권한 제어 패턴
- [claude-sandbox-bot](https://github.com/RhysSullivan/claude-sandbox-bot) — 스레드별 대화 모델

---

[할 수 있는 일](features.md) · [기능 참조](reference.md) · [시작하기](getting-started.md) · [자동화, 스케줄러 및 REST API](automation.md) · **아키텍처와 프로젝트 배경**
