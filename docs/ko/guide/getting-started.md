# 시작하기 및 설정

[처음으로 돌아가기](../README.md)

## 빠른 시작 — 5분 안에 Discord에서 Claude 또는 Codex 실행

**전제 조건:**

- Python 3.12+
- 다음 중 최소 하나:
  - [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) — 설치 및 인증됨(`claude login`). Anthropic Pro/Max 구독자에게 권장.
  - [OpenAI Codex CLI](https://github.com/openai/codex) — `npm install -g @openai/codex` 후 `codex login`. 기존 ChatGPT Plus/Pro/Business 구독을 사용.
- 둘 다 설치할 수 있습니다. `/backend`로 런타임에 둘 사이를 전환하세요([백엔드 전환](features.md#백엔드-전환--온디맨드-claude--codex) 참조).

**플랫폼 지원:** 주로 **Linux**에서 개발 및 테스트됩니다. macOS와 Windows는 지원되고 CI를 통과하지만, 실제 테스트는 적습니다 — 버그 보고 환영.

### 1단계 — Discord 봇 생성 (일회성, 약 2분)

1. [discord.com/developers/applications](https://discord.com/developers/applications) → **New Application**으로 이동
2. **Bot**으로 이동 → Privileged Gateway Intents에서 **Message Content Intent** 활성화
3. 봇 **Token** 복사
4. **OAuth2 → URL Generator**로 이동: 범위 `bot` + `applications.commands`, 권한: Send Messages, Create Public Threads, Send Messages in Threads, Add Reactions, Manage Messages, Read Message History
5. 생성된 URL 열기 → 봇을 서버에 초대

### 2단계 — 설정 마법사 실행

클론이나 `.env` 편집 불필요 — 마법사가 모두 처리합니다:

```bash
# With uvx (no install needed):
uvx --from "git+https://github.com/ebibibi/ebi-agent-chat-relay.git" ccdb setup

# Or after cloning:
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv run ccdb setup
```

마법사는 다음을 수행합니다:
1. Discord API로 봇 토큰을 검증
2. **사용 가능한 채널을 자동으로 나열** — 번호만 고르면 됨(ID 복사 불필요)
3. 작업 디렉토리와 모델 선호를 질문
4. `.env`를 작성하고 봇을 즉시 시작할지 제안

```
╔══════════════════════════════════════════════════════╗
║          ccdb setup — interactive wizard             ║
╚══════════════════════════════════════════════════════╝

Step 1 — Claude Code CLI
  ✅  claude found

Step 2 — Discord Bot Token
  Bot Token: [paste here]
  Validating token… ✅  Logged in as MyBot#1234

Step 3 — Discord Channel ID
  Fetching channels via Discord API… ✅  Found 5 text channel(s)

   1. #general        (My Server)
   2. #claude-code    (My Server)
   3. #dev            (My Server)
   ...

  Select channel [1-5]: 2
  ✅  #claude-code (123456789012345678)

  ...

  ✅  Written: .env
  Start the bot now? [Y/n]: y
```

### 시작 / 중지

```bash
ccdb start    # start the bot (reads .env in current dir)
ccdb start --env /path/to/.env   # custom .env location
```

설정된 채널에 메시지를 보내세요 — Claude가 새 스레드에서 응답합니다.

### systemd 서비스로 실행 (프로덕션)

프로덕션 배포의 경우, 부팅 시 시작되고 실패 시 자동 재시작되도록 봇을 systemd 아래에서 실행하세요.

저장소는 바로 적용 가능한 템플릿(`discord-bot.service`)과 사전 시작 스크립트(`scripts/pre-start.sh`)를 제공합니다. 이를 복사하여 커스터마이즈하세요:

```bash
# 1. Edit the service file — replace /home/ebi and User=ebi with your paths/user
sudo cp discord-bot.service /etc/systemd/system/mybot.service
sudo nano /etc/systemd/system/mybot.service

# 2. Enable and start
sudo systemctl daemon-reload
sudo systemctl enable mybot.service
sudo systemctl start mybot.service

# 3. Check status
sudo systemctl status mybot.service
journalctl -u mybot.service -f
```

**`scripts/pre-start.sh`가 하는 일**(봇 프로세스 전에 `ExecStartPre`로 실행됨):

1. **`git pull --ff-only`** — `origin main`에서 최신 코드를 가져옴
2. **`uv sync`** — 의존성을 `uv.lock`과 동기화 상태로 유지
3. **Import 검증** — `claude_discord.main`이 깔끔하게 import되는지 확인
4. **자동 롤백** — import가 실패하면 이전 커밋으로 되돌리고 재시도; 실패 또는 성공 시 Discord webhook 알림을 게시
5. **Worktree 정리** — 충돌한 세션이 남긴 오래된 git worktree를 제거

스크립트는 저장소 루트를 동적으로 감지하므로(`$0`에 대한 `readlink -f`를 통해), 사용자가 저장소를 어디에 클론했든 상관없이 모든 사용자에게 작동합니다 — 스크립트 자체에 경로 편집이 필요 없습니다. 또한 `PATH`에서 `uv` 바이너리를 자동으로 발견합니다; 필요하면 `CCDB_UV_BIN` env 변수로 재정의하세요.

스크립트는 실패 알림을 위해 `.env`에 `DISCORD_WEBHOOK_URL` 변수를 요구합니다(선택 사항 — 없어도 스크립트는 작동함).

#### 툴체인 PATH — `.env`에서 설정

systemd는 최소한의 기본 `PATH`(일반적으로 `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`)로 유닛을 시작하며, `~/.bashrc`나 `~/.profile`을 절대 소싱하지 않습니다. 봇은 그 `PATH`를 상속하고, 봇이 스폰하는 모든 Claude/Codex 세션도 마찬가지입니다 — 세션은 봇의 환경에서 제거된 시크릿을 뺀 상태로 실행됩니다.

그 결과는 혼란스럽습니다: 터미널에서 작동하는 빌드가 Discord 세션 안에서는 실패하거나, `~/.local/bin`이나 `~/.npm-global/bin` 아래에 설치된 도구가 서비스에 보이지 않기 때문에 조용히 더 오래된 시스템 전역 바이너리에 대해 실행됩니다.

서비스는 `EnvironmentFile=`을 통해 `.env`를 로드하므로, 거기에 `PATH`를 설정하면 봇과 모든 세션이 한 번에 고쳐집니다:

```bash
# .env — match your interactive shell's PATH
PATH=/home/you/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin
```

서비스를 재시작(`sudo systemctl restart mybot.service`)한 다음, Discord 세션에서 Claude에게 `which node && node --version`을 실행하도록 요청하여 확인하세요.

### 커스텀 Cog (포크 없이 확장)

Python 파일을 디렉토리에 넣기만 하면 자신만의 기능을 추가할 수 있습니다 — 포크, 서브클래스, 패키지 불필요:

```bash
ccdb start --cogs-dir ./my-cogs/
# Or: CUSTOM_COGS_DIR=./my-cogs ccdb start
```

디렉토리의 각 `.py` 파일은 `async def setup(bot, runner, components)`를 노출해야 합니다:

```python
from discord.ext import commands

class GreeterCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member):
        channel = self.bot.get_channel(self.bot.channel_id)
        await channel.send(f"Welcome {member.mention}!")

async def setup(bot, runner, components):
    await bot.add_cog(GreeterCog(bot))
```

`_`로 시작하는 파일은 건너뜁니다. 한 Cog가 로드에 실패해도 다른 Cog는 정상적으로 로드됩니다.

리마인더, Todoist 워치독, 자동 업그레이드, 문서 동기화가 포함된 완전한 실제 예시는 [`examples/ebibot/`](../../../examples/ebibot)를 참조하세요.

**`examples/ebibot/cogs/`의 내장 예시:**

| Cog | 목적 |
|-----|---------|
| `ReminderCog` | Discord 기반 리마인더 예약 |
| `AutoUpgradeCog` | Webhook 트리거 패키지 업그레이드 |
| `DocsSyncCog` | 푸시 시 자동 문서 동기화 |
| `AlertResponderCog` | 범용 알림 모니터링 — 모니터링 시스템의 알림을 Discord로 전달하고 Claude Code 조사 세션을 트리거 |

---

### 최소 봇 (패키지로 설치)

이미 discord.py 봇이 있다면, 대신 ccdb를 패키지로 추가하세요:

```bash
uv add git+https://github.com/ebibibi/ebi-agent-chat-relay.git
```

`bot.py` 생성:

```python
import asyncio
import os
from dotenv import load_dotenv
import discord
from discord.ext import commands
from claude_discord import ClaudeRunner, setup_bridge

load_dotenv()

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
runner = ClaudeRunner(
    command="claude",
    model="sonnet",
    working_dir="/path/to/your/project",
)

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    await setup_bridge(
        bot,
        runner,
        claude_channel_id=int(os.environ["DISCORD_CHANNEL_ID"]),
        allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
    )

asyncio.run(bot.start(os.environ["DISCORD_BOT_TOKEN"]))
```

`setup_bridge()`가 모든 Cog를 자동으로 연결합니다. 최신 버전으로 업데이트:

```bash
uv lock --upgrade-package claude-code-discord-bridge && uv sync
```

#### 멀티 채널 설정

봇을 여러 Discord 채널에 배포하려면, `claude_channel_id`에 더해(또는 대신) `claude_channel_ids`를 전달하세요:

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_id=int(os.environ["DISCORD_CHANNEL_ID"]),   # primary (fallback for thread creation)
    claude_channel_ids={
        int(os.environ["DISCORD_CHANNEL_ID"]),
        int(os.environ["DISCORD_CHANNEL_ID_2"]),
    },
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

각 채널은 완전히 독립적입니다 — 설정된 채널 중 어느 곳에서든 메시지를 보내면 새 Claude 세션 스레드가 스폰되며, `/skill` 명령은 모든 채널에서 작동합니다. `claude_channel_id`는 이전 버전과의 호환성을 위해 유지되며, `/skill` 명령이 설정된 채널 밖에서 호출될 때 폴백 스레드 생성 대상으로 사용됩니다.

#### 멘션 전용 채널

특정 채널에서 봇이 **@멘션될 때만** 응답하도록 만들려면(봇이 모든 메시지에 반응하는 것을 원치 않는 공유 채널에 유용):

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 222},
    mention_only_channel_ids={222},  # bot ignores messages in #222 unless @mentioned
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

또는 환경 변수를 통해(쉼표로 구분된 채널 ID):

```
MENTION_ONLY_CHANNEL_IDS=222,333
```

스레드는 **부모 채널의 정책을 상속합니다**. 사람이 멘션 전용 채널에 만든 스레드는 Claude 세션을 시작하지 않습니다 — 그렇지 않으면 누구나 스레드를 여는 것만으로 설정을 우회할 수 있기 때문입니다. Claude는 다음의 경우에만 그런 스레드에 참여합니다:

- 봇이 메시지에서 명시적으로 **@멘션**되거나,
- ccdb가 **이미 그 스레드를 소유**하는 경우 — 봇이 생성한 세션 스레드, 또는 `/api/spawn`을 통해 생성된 스레드. 세션이 존재하면 멘션 없이도 모든 답장이 정상적으로 처리됩니다.

`mention_only_channel_ids`에 나열되지 *않은* 채널 아래의 스레드는 영향을 받지 않으며 항상 처리됩니다.

#### 인라인 응답 채널

특정 채널에서 봇이 (스레드를 생성하지 않고) **채널에 직접** 응답하도록 만들려면(스레드가 불필요한 잡동사니를 더하는 개인 명령 채널에 유용):

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 333},
    inline_reply_channel_ids={333},  # bot replies inline in #333, no thread created
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

또는 환경 변수를 통해(쉼표로 구분된 채널 ID):

```
INLINE_REPLY_CHANNEL_IDS=333,444
```

인라인 응답 모드에서는 Claude의 응답이 새 스레드를 스폰하는 대신 채널에 메시지로 직접 전송됩니다. 세션은 여전히 내부적으로 추적되므로, 채널의 후속 메시지는 동일한 Claude 세션을 계속합니다.

#### 채팅 전용 채널

특정 채널에서 기술적 UI(도구 embed, 사고 블록, 세션 시작/완료 알림, 할 일 목록)를 숨기고 **Claude의 텍스트 응답만** 표시하려면 — 비기술 사용자가 지켜보는 공개용 채널에 유용:

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 444},
    chat_only_channel_ids={444},  # only text shown in #444; tool details hidden
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

또는 환경 변수를 통해(쉼표로 구분된 채널 ID):

```
CHAT_ONLY_CHANNEL_IDS=444,555
```

채팅 전용 모드에서는 권한 요청과 `AskUserQuestion` 프롬프트가 설정과 무관하게 **항상 표시됩니다** — 이들은 사람의 입력이 필요하며 반드시 보여야 합니다.

## 설정

| 변수 | 설명 | 기본값 |
|----------|-------------|---------|
| `DISCORD_BOT_TOKEN` | Discord 봇 토큰 | (필수) |
| `DISCORD_CHANNEL_ID` | Claude 채팅 채널 ID | (필수) |
| `CCDB_BACKEND` | 사용할 CLI 백엔드: `claude`(Claude Code CLI) 또는 `codex`(OpenAI Codex CLI) | `claude` |
| `CCDB_COMMAND` | CLI 바이너리의 경로 또는 이름(`CLAUDE_COMMAND` 재정의). `CCDB_BACKEND`에서 선택된 초기 러너가 사용; 런타임에 `/backend`가 전환하면 아래 두 백엔드별 변수로 대체됨. | _(자동: `claude` 또는 `codex`)_ |
| `CCDB_CLAUDE_COMMAND` | Claude CLI 바이너리에 대한 명시적 경로. 초기 `CCDB_BACKEND`와 무관하게 `/backend claude`가 활성일 때마다 `BackendFactory`가 사용. `CLAUDE_COMMAND`, 그다음 `claude`(PATH)로 폴백. | (선택) |
| `CCDB_CODEX_COMMAND` | OpenAI Codex CLI 바이너리에 대한 명시적 경로. 봇을 systemd 아래에서 실행할 때 필요(기본 서비스 PATH에는 `~/.npm-global/bin`이 포함되지 않음). `codex`(PATH)로 폴백. | (선택) |
| `PATH` | 봇 **및 봇이 스폰하는 모든 CLI 세션**을 위한 바이너리 검색 경로 — 세션은 봇의 환경을 상속함. 최소 PATH로 유닛을 시작하고 `~/.bashrc` / `~/.profile`을 절대 읽지 않는 systemd 아래에서 실행할 때 `.env`에 설정. [툴체인 PATH](getting-started.md#툴체인-path--env에서-설정) 참조. | (부모 프로세스에서 상속됨) |
| `CCDB_MODEL` | 사용할 모델(`CLAUDE_MODEL` 재정의) | `sonnet` |
| `CCDB_PERMISSION_MODE` | CLI 권한 모드(`CLAUDE_PERMISSION_MODE` 재정의) | `acceptEdits` |
| `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` | 모든 권한 검사 건너뛰기 — `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` 재정의 | `false` |
| `CCDB_WORKING_DIR` | CLI 작업 디렉토리(`CLAUDE_WORKING_DIR` 재정의) | 현재 디렉토리 |
| `CCDB_ALLOWED_TOOLS` | 허용 도구의 쉼표 구분 목록(`CLAUDE_ALLOWED_TOOLS` 재정의) | (선택) |
| `CCDB_CHANNEL_IDS` | 추가 채널 ID, 쉼표 구분(`CLAUDE_CHANNEL_IDS` 재정의) | (선택) |
| `CLAUDE_COMMAND` | Claude CLI 바이너리의 경로 또는 이름(구버전 이름 — `CCDB_COMMAND` 권장). 특정 버전을 고정하는 데 사용(예: `CLAUDE_COMMAND=/usr/local/lib/node_modules/@anthropic-ai/claude-code@2.1.77/cli.js`) — 새 CLI 릴리스의 회귀를 피하는 데 유용. | `claude` |
| `CLAUDE_MODEL` | 사용할 모델(구버전 — `CCDB_MODEL` 권장) | `sonnet` |
| `CLAUDE_PERMISSION_MODE` | CLI 권한 모드(구버전 — `CCDB_PERMISSION_MODE` 권장) | `acceptEdits` |
| `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | 모든 권한 검사 건너뛰기(구버전 — `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` 권장) | `false` |
| `CLAUDE_WORKING_DIR` | Claude 작업 디렉토리(구버전 — `CCDB_WORKING_DIR` 권장) | 현재 디렉토리 |
| `MAX_CONCURRENT_SESSIONS` | 모든 코드 경로(채팅, 스킬, 스케줄러, webhook)에 걸친 최대 병렬 Claude CLI 세션 수 | `3` |
| `SESSION_TIMEOUT_SECONDS` | 세션 비활성 타임아웃 | `300` |
| `DISCORD_OWNER_ID` | Claude가 입력이 필요할 때 @멘션할 사용자 ID | (선택) |
| `COORDINATION_CHANNEL_ID` | AI Lounge 채널의 기본 폴백으로 사용되는 채널 ID | (선택) |
| `MENTION_ONLY_CHANNEL_IDS` | 봇이 @멘션될 때만 응답하는 채널 ID(쉼표 구분, 그 아래 스레드가 정책 상속) | (선택) |
| `INLINE_REPLY_CHANNEL_IDS` | 봇이 인라인으로 응답하는 채널 ID(쉼표 구분, 스레드 미생성) | (선택) |
| `CHAT_ONLY_CHANNEL_IDS` | 채팅 전용 모드 채널 ID(쉼표 구분) — Claude의 텍스트 응답만 표시되고 모든 기술 embed(도구, 사고, 세션 정보, 할 일)는 숨겨짐 | (선택) |
| `WORKTREE_BASE_DIR` | 세션 worktree를 스캔할 기본 디렉토리(자동 정리 활성화) | (선택) |
| `CLI_SESSIONS_PATH` | CLI 세션 검색을 위한 `~/.claude/projects` 경로(`/sync-sessions` 활성화) | (선택) |
| `CUSTOM_COGS_DIR` | 시작 시 로드할 커스텀 Cog 파일이 포함된 디렉토리([커스텀 Cog](getting-started.md#커스텀-cog-포크-없이-확장) 참조) | (선택) |
| `CLAUDE_ALLOWED_TOOLS` | Claude CLI를 위한 허용 도구의 쉼표 구분 목록(구버전 — `CCDB_ALLOWED_TOOLS` 권장) | (선택) |
| `CLAUDE_CHANNEL_IDS` | 멀티 채널 설정을 위한 추가 채널 ID(쉼표 구분)(구버전 — `CCDB_CHANNEL_IDS` 권장) | (선택) |
| `THREAD_INBOX_ENABLED` | 지속적인 스레드 수신함 활성화(`claude -p`를 통해 세션을 `waiting`/`done`/`ambiguous`로 분류; 스레드 대시보드에 표시) | `false` |
| `THREAD_AUTO_RENAME` | Claude AI로 새 스레드 제목 자동 이름 변경 — 백그라운드 `claude -p` 호출을 통해 첫 사용자 메시지에서 짧고 설명적인 제목을 생성(세션 시작을 절대 지연시키지 않음) | `false` |
| `CCDB_CLI_ENV_FILE` | 매 호출마다 변수를 CLI 서브프로세스 환경에 병합하는 `KEY=VALUE` 파일 경로. 봇을 재시작하지 않고 즉시 적용됨. 임시 API 라우팅(예: Azure Foundry)에 유용 | (선택) |
| `CCDB_LOG_FILE` | 로그 파일 경로. 설정 시 기본 stdout 핸들러에 더해 순환 파일 핸들러(10 MB × 5 백업)가 추가됨. 모니터링 및 알림에 유용. | (선택) |
| `API_HOST` | REST API 바인드 주소 | `127.0.0.1` |
| `API_PORT` | REST API 포트(설정 시 REST API 활성화) | (선택) |
| `CCDB_INGEST_TOKEN` | `POST /api/ingest`용 Bearer 토큰(`api_secret`과 독립); 미설정 시 이 엔드포인트는 `503`을 반환 | (선택) |
| `CCDB_INGEST_REQUIRE_COMPLETE` | `1`로 설정하면 `attachments_manifest`가 첨부 파일 누락을 입증할 때, 불완전한 근거로 세션을 시작하는 대신 `409`로 인제스트를 거부 | `0` |

### 권한 모드 — `-p` 모드에서 작동하는 것

Claude Code CLI는 ccdb를 통해 사용될 때 **`-p`(비대화형) 모드**로 실행됩니다. 이 모드에서 CLI는 **권한을 요청할 수 없습니다** — 승인이 필요한 도구는 즉시 거부됩니다. 이는 ccdb의 제한이 아니라 [CLI 설계 제약](https://code.claude.com/docs/en/headless)입니다.

| 모드 | `-p` 모드에서의 동작 | 권장 사항 |
|------|----------------------|----------------|
| `default` | ❌ **모든 도구 거부됨** — 사용 불가 | 사용하지 마세요 |
| `acceptEdits` | ⚠️ Edit/Write 자동 승인, Bash 거부됨(Claude가 파일 작업에 Write로 폴백) | 최소한의 실행 가능 옵션 |
| `bypassPermissions` | ✅ 모든 도구 승인됨 | 작동하지만 아래 플래그를 권장 |
| **`auto`** | ✅ **AI 분류 안전성** — 안전한 작업은 자동 승인, 위험한 작업은 차단 | **권장** — 안전성과 사용성의 최적 균형 |
| `plan` | ✅ AI 분류(읽기 전용 편향) — auto와 유사하지만 더 보수적 | 읽기 중심 워크플로우용 |
| **`CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`** | ✅ **모든 도구 승인됨, 안전성 검사 없음** | 레거시 "yolo" 모드 — auto 모드가 너무 제한적일 때 사용 |

**우리의 권장 사항:** `CLAUDE_PERMISSION_MODE=auto`를 설정하세요. Auto 모드는 AI 분류기를 사용하여 안전한 작업(파일 편집, 로컬 테스트, 작업 브랜치로 git push)은 자동으로 승인하면서 위험한 작업(강제 푸시, 프로덕션 배포, 자격 증명 유출)은 차단합니다. 이는 yolo 모드의 "무엇이든 허용" 위험 없이 정상적인 개발 작업에 대해 Claude에게 완전한 자율성을 부여합니다.

**yolo 모드로 폴백:** auto 모드가 필요한 작업을 차단하면, 대신 `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`를 설정하세요. ccdb가 `allowed_user_ids`를 통해 누가 Claude와 상호작용할 수 있는지 제어하므로, CLI 수준의 권한 검사는 의미 있는 보안 이점 없이 마찰만 더합니다. 이름의 "dangerously"는 CLI의 범용 경고를 반영합니다; 접근이 이미 게이트된 ccdb 컨텍스트에서는 실용적인 선택입니다.

> **참고:** `CLAUDE_PERMISSION_MODE`가 `auto` 또는 `plan`으로 설정되면, `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS`는 자동으로 무시됩니다 — 이 모드들은 yolo 플래그로 재정의될 자체 안전성 분류기를 가지고 있습니다.

**세밀한 제어를 위해서는**, `CLAUDE_ALLOWED_TOOLS`를 사용하여 권한을 완전히 우회하지 않고 특정 도구를 허용하세요:

```env
# Example: allow file operations and code execution, but not web access
CLAUDE_ALLOWED_TOOLS=Bash,Read,Write,Edit,Glob,Grep

# Example: read-only mode — Claude can explore but not modify
CLAUDE_ALLOWED_TOOLS=Read,Glob,Grep
```

일반적인 도구 이름: `Bash`, `Read`, `Write`, `Edit`, `Glob`, `Grep`, `WebFetch`, `WebSearch`, `NotebookEdit`. 이것을 사용할 때는 `CLAUDE_PERMISSION_MODE=default`를 설정하세요(다른 모드가 재정의할 수 있음).

**Discord를 통한 런타임 변경:** `/tools-set`을 사용하여 봇을 재시작하지 않고 런타임에 허용 도구를 변경하세요. 설정은 저장되며 모든 새 세션에 즉시 적용됩니다. 현재 구성을 보려면 `/tools-show`를, `.env` 기본값으로 되돌리려면 `/tools-reset`을 사용하세요.

> **Discord의 권한 버튼:** `CLAUDE_PERMISSION_MODE=default`이면 Claude가 `permission_request` 이벤트를 발생시키고 ccdb가 스레드에 허용/거부 버튼을 표시합니다. stdin은 항상 열려 있으므로(stream-json 입력 모드) 봇이 Claude에 응답을 되보낼 수 있습니다. `auto` 또는 `plan` 모드를 사용 중이라면, Claude가 사용자 상호작용 없이 권한을 자동으로 처리합니다. `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`(yolo 모드)이면 ccdb가 모든 `permission_request` 이벤트를 즉시 **자동 승인**합니다 — 허용/거부 버튼이 표시되지 않습니다. 이는 `--dangerously-skip-permissions`가 파일 수준 민감 경로 검사를 우회하지 못하는 CLI 회귀(v2.1.78+, 업스트림 [#35895](https://github.com/anthropics/claude-code/issues/35895))에 대한 우회책입니다.

## Discord 봇 설정

1. [Discord Developer Portal](https://discord.com/developers/applications)에서 새 애플리케이션 생성
2. 봇을 생성하고 토큰 복사
3. Privileged Gateway Intents에서 **Message Content Intent** 활성화
4. 다음 권한으로 봇 초대:
   - Send Messages
   - Create Public Threads
   - Send Messages in Threads
   - Add Reactions
   - Manage Messages (반응 정리용)
   - Read Message History
