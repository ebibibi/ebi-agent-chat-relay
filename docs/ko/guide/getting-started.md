# 시작하기

← [README로 돌아가기](../README.md) · [할 수 있는 일](features.md) · [기능 참조](reference.md) · **시작하기** · [자동화, 스케줄러 및 REST API](automation.md) · [아키텍처와 프로젝트 배경](architecture.md)

## 빠른 시작 — 5분 안에 Discord에서 Claude 또는 Codex 실행

**전제 조건:**

- Python 3.12+
- 다음 중 최소 하나:
  - [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) — 설치 및 인증됨(`claude login`). Anthropic Pro/Max 구독자에게 권장.
  - [OpenAI Codex CLI](https://github.com/openai/codex) — `npm install -g @openai/codex` 후 `codex login`. 기존 ChatGPT Plus/Pro/Business 구독을 사용.
- 둘 다 설치해 실행 중 `/backend`로 전환할 수 있습니다([백엔드 전환](features.md#백엔드-전환--필요할-때-claude--codex--로컬--ag-ui--pi-사용) 참조).

**플랫폼 지원:** 개발, 테스트와 운영은 **Linux**에서 하며 전체 테스트 모음도 Linux에서 실행합니다. **macOS**와 **Windows**에서는 CI가 AI CLI 대신 대역 프로그램을 사용해 Console을 설치하고 일정을 실행하며 자동으로 시작합니다. 두 플랫폼은 실제 사용이 적으므로 버그 신고를 환영합니다.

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
3. 작업 디렉터리와 선호 모델 질문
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
ccdb start --mode console        # web console only: no Discord, no .env needed
```

설정된 채널에 메시지를 보내세요 — Claude가 새 스레드에서 응답합니다.

`--mode console`에는 [`console` extra](../../console.md#enable-it)가 필요합니다. [Discord 없이 실행하기](../../console.md#run-without-discord)를 참조하세요.

`ccdb start`가 바로 중지되면 메시지에 해결 방법이 나옵니다.

- **`No .env file found`** — `ccdb setup`을 실행해 파일을 만들거나 콘솔만 시작하세요. `--env`를 전달했다면 경로를 확인하세요. `--mode console`을 사용하더라도 지정한 파일은 반드시 있어야 합니다.
- **`Port … is already in use`** — ccdb가 이미 실행 중일 수 있습니다. 다른 프로세스를 중지하거나 메시지에 나온 변수(예: `API_PORT`)를 비어 있는 포트로 설정하세요.

### systemd 서비스로 실행 (프로덕션)

프로덕션 배포의 경우, 부팅 시 시작되고 실패 시 자동 재시작되도록 봇을 systemd 아래에서 실행하세요.
Console만 실행하거나 macOS 또는 Windows를 사용한다면 [일정을 계속 실행하기](../../always-on.md#start-by-itself)를 참조하세요.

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

스크립트가 `$0`에 `readlink -f`를 적용해 저장소 루트를 동적으로 감지하므로 사용자나 클론 위치에 관계없이 스크립트 경로 수정 없이 작동합니다. `PATH`에서 `uv` 바이너리도 자동 검색합니다. 필요하면 `CCDB_UV_BIN` 환경 변수로 재정의하세요.

실패 알림에는 `.env`의 `DISCORD_WEBHOOK_URL` 변수가 필요합니다(선택 사항이며 없어도 스크립트는 작동).

#### 툴체인 PATH — `.env`에서 설정

systemd는 최소한의 기본 `PATH`(일반적으로 `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`)로 유닛을 시작하며, `~/.bashrc`나 `~/.profile`을 절대 소싱하지 않습니다. 봇은 그 `PATH`를 상속하고, 봇이 스폰하는 모든 Claude/Codex 세션도 마찬가지입니다 — 세션은 봇의 환경에서 제거된 시크릿을 뺀 상태로 실행됩니다.

그 결과는 혼란스럽습니다: 터미널에서 작동하는 빌드가 Discord 세션 안에서는 실패하거나, `~/.local/bin`이나 `~/.npm-global/bin` 아래에 설치된 도구가 서비스에 보이지 않기 때문에 조용히 더 오래된 시스템 전역 바이너리에 대해 실행됩니다.

서비스는 `EnvironmentFile=`로 `.env`를 로드하므로 여기에 `PATH`를 설정하면 봇과 모든 세션에 한꺼번에 적용됩니다.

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

리마인더, 자동 업그레이드와 문서 동기화를 포함한 전체 실제 사례는 [`examples/ebibot/`](../../../examples/ebibot)를 참조하세요.

**`examples/ebibot/cogs/`의 내장 예시:**

| Cog | 목적 |
|-----|---------|
| `ReminderCog` | Discord 기반 리마인더 예약 |
| `AutoUpgradeCog` | Webhook 트리거 패키지 업그레이드 |
| `DocsSyncCog` | 푸시 시 자동 문서 동기화 |
| `AlertResponderCog` | 범용 알림 모니터링 — 모니터링 시스템의 알림을 Discord로 전달하고 Claude Code 조사 세션을 트리거 |
| `JobFailureTriageCog` | 웹훅 임베드로 게시된 스케줄러 작업 실패를 자동 조사 |
| `ThreadCompletionCog` | “사용자가 스레드를 삭제함”을 “작업 완료”로 해석해 삭제 건을 모아 남은 대화록으로 작업 기록을 보관합니다. `/thread-completion on` 전에는 꺼져 있습니다. |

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

여러 Discord 채널에 배포하려면 `claude_channel_id`과 함께(또는 대신) `claude_channel_ids`를 전달하세요.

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

#### 봇이 응답하는 곳 — 멘션 불필요 채널과 @멘션

`claude_channel_ids`는 **@멘션이 필요 없는** 채널 목록입니다. 해당 채널과 그 아래 모든 스레드의 게시물은 Claude로 바로 갑니다. 길드의 다른 곳에서는 **누군가 봇을 @멘션할 때만** 답합니다.

따라서 이 설정은 ccdb가 *자유롭게* 말하는 위치를 지정합니다. 따로 고려하지 않은 채널은 기본적으로 조용하며 설정 변경 없이 어디서든 이름으로 봇을 부를 수 있습니다.

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111},          # #111: no mention needed, every message runs Claude
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
# Anywhere else in the guild: "@YourBot what do you think?" starts a session; silence otherwise.
```

다음 중 하나에 해당하면 Claude가 참여합니다.

- 메시지가 **멘션 불필요 채널** 또는 하위 스레드에 있습니다. 일반 세션 흐름으로 채널 메시지가 스레드를 열고 그 안의 답장이 세션을 이어 갑니다.
- 해당 **메시지에서 봇을 @멘션**합니다. 그 외 모든 곳에서 ccdb가 직접 연 스레드를 포함해 *메시지마다* 필요합니다. 스레드를 만들었다고 지속적인 동의가 있는 것은 아닙니다. 사람들끼리도 대화하므로 요청하지 않은 실행은 방해가 됩니다.

**멘션에는 그 자리에서 답합니다.** 새 스레드를 만들지 않고 채널 멘션은 해당 채널에, 스레드 멘션은 해당 스레드에 답합니다. 새 스레드를 만들면 질문이 나온 논의에서 답이 멀어지고 아무도 읽지 않는 곳에 세션이 남습니다. 해당 채널이나 스레드에 기존 세션이 있으면 재개해 후속 멘션이 같은 작업을 이어 갑니다.

멘션 경로는 다이렉트 메시지를 처리하지 않으며 모든 곳에서 사용자별 제한(`allowed_user_ids`)이 먼저 적용됩니다.

설정한 채널에서만 봇이 작동하고 다른 곳에서는 멘션해도 반응하지 않는 기존의 엄격한 동작을 복원하려면 멘션 경로를 끄세요.

```
CCDB_MENTION_ANYWHERE=false
```

##### 답변 전 대화 맥락 읽기

멘션은 대개 Claude가 보지 못한 대화 도중에 발생합니다. 실제 논의에 맞게 답하도록 ccdb는 답변 전 **바로 그 채널이나 스레드의 최근 7일** 기록을 앞에 붙입니다. 몇 달 된 스레드 전체를 읽으면 무관한 내용에 토큰을 많이 쓰므로 기간, 메시지 수(200개), 전체 크기(12,000자, 답할 턴이 남도록 가장 오래된 것부터 자름) 세 가지로 제한합니다.

```
CCDB_THREAD_CONTEXT_DAYS=7   # 0 disables the transcript entirely
```

멘션 불필요 채널에서는 ccdb가 만들지 않은 스레드에만 기록을 사용합니다. 자체 세션 스레드는 이미 모든 턴을 봤으므로 다시 보내면 토큰만 소모됩니다.

##### 멘션 전용 채널(기존 방식)

`mention_only_channel_ids`는 멘션 불필요 집합에서 특정 채널을 다시 제외합니다. 멘션 경로가 켜져 있으면 채널을 *목록에 넣지 않는 것*과 같으므로 상위가 등록되어 있고 특정 하위만 제외할 때 유용합니다.

```
MENTION_ONLY_CHANNEL_IDS=222,333
```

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

인라인 답장 모드에서는 새 스레드를 만들지 않고 채널에 직접 Claude 답변을 보냅니다. 채널 자체가 하나의 연속 대화입니다. 내부적으로 세션을 추적해 `/clear`로 초기화할 때까지 후속 메시지가 같은 Claude 세션을 재개합니다.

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

## 구성

유휴 기한, 첨부 재시도, 자격 증명과 시작 시 롤백은 [런타임 복구와 제어 영역 경계](../../runtime-reliability.md)를 참조하세요.

| 변수 | 설명 | 기본값 |
|----------|-------------|---------|
| `DISCORD_BOT_TOKEN` | Discord 봇 토큰 | (필수) |
| `DISCORD_CHANNEL_ID` | Claude 채팅 채널 ID | (필수) |
| `CCDB_BACKEND` | 사용할 백엔드: `claude`, `codex`, `local`, `agui`, `pi` 또는 `antigravity` | `claude` |
| `CCDB_COMMAND` | CLI 바이너리의 경로 또는 이름(`CLAUDE_COMMAND` 재정의). `CCDB_BACKEND`에서 선택된 초기 러너가 사용; 런타임에 `/backend`가 전환하면 아래 두 백엔드별 변수로 대체됨. | _(자동: `claude` 또는 `codex`)_ |
| `CCDB_CLAUDE_COMMAND` | Claude CLI 바이너리의 명시적 경로. 최초 `CCDB_BACKEND`와 관계없이 `/backend claude`가 활성 상태면 `BackendFactory`이 사용합니다. 없으면 `CLAUDE_COMMAND`, 그다음 `claude`(PATH)를 사용합니다. | (선택 사항) |
| `CCDB_CODEX_COMMAND` | OpenAI Codex CLI 바이너리에 대한 명시적 경로. 봇을 systemd 아래에서 실행할 때 필요(기본 서비스 PATH에는 `~/.npm-global/bin`이 포함되지 않음). `codex`(PATH)로 폴백. | (선택) |
| `CCDB_CODEX_SANDBOX_OVERRIDE` | 배포 전체에서 선택적으로 Codex `--sandbox`을 `read-only`, `workspace-write` 또는 `danger-full-access`로 재정의합니다. 미설정 시 Codex CLI 기본값을 따릅니다. 호스트 외부 격리를 신뢰하고 OS 네임스페이스 제한으로 Codex 자체 샌드박스를 시작할 수 없을 때만 `danger-full-access`를 쓰세요. 의도적으로 스레드별로 노출하지 않습니다. | (선택 사항) |
| `CCDB_AGUI_URL` | `/backend agui`의 정확한 HTTP(S) 실행 엔드포인트. 리디렉션 거부 | (`agui`에 필수) |
| `CCDB_AGUI_TOKEN` | 선택적 AG-UI 엔드포인트 Bearer 토큰. Claude/Codex 하위 프로세스 환경에서 제거 | (선택 사항) |
| `CCDB_AGY_COMMAND` | `/backend antigravity`가 사용하는 Google Antigravity CLI(`agy`)의 명시적 경로. agy는 보통 systemd 유닛 PATH에 없는 `~/.local/bin`에 설치됩니다. 없으면 `agy`(PATH) 사용. [Antigravity](../../backends.md#google-antigravity-agy) 참조 | (선택 사항) |
| `CCDB_PI_COMMAND` | [pi](https://github.com/earendil-works/pi) CLI 바이너리의 명시적 경로. 없으면 `pi`(PATH) 사용 | (선택 사항) |
| `CCDB_PI_ALLOW_UNSANDBOXED` | `/backend pi`가 실행되려면 `1`로 설정해야 합니다. pi는 비대화 모드에 샌드박스와 승인 루프가 없어 ccdb는 기본적으로 격리 없이 실행하는 대신 턴을 거부합니다. [pi 백엔드](../../pi-backend.md) 참조 | `0` (백엔드 거부) |
| `CCDB_PI_MODEL` | 전체 이름으로 지정하는 기본 pi 모델(`anthropic/claude-opus-5`, `ollama/gpt-oss:120b`). 미설정 시 pi가 자체 기본값을 고르며 계정 자격 증명으로 호출 가능한 모델이라는 보장은 없습니다. `/model set`으로 스레드별 또는 전역 재정의. [pi 백엔드](../../pi-backend.md) 참조 | (선택 사항) |
| `CCDB_PI_HOME` | `~/.pi`과 다를 때 쓰는 pi 구성 디렉터리. `/model` 자동 완성이 읽는 모델 카탈로그 검색에만 사용 | `~/.pi` |
| `CONTEXT_LINKS_CONFIG` | `ContextLinksCog`이 읽는 컨텍스트 링크 JSON 파일 경로. 파일이 없거나 잘못되면 알림 없이 기능을 끕니다. | `context_links.json` |
| `CCDB_PUBLIC_API_URL` | `/open/obsidian?vault=…&file=…`을 대응하는 `obsidian://` URI로 리디렉션하는 HTTPS 엔드포인트 기본 URL. 지정하면 Obsidian 컨텍스트 링크가 임베드 텍스트 대신 클릭 가능한 Discord 버튼으로 표시됩니다. ccdb가 직접 리디렉션을 제공하지 않습니다. | (선택 사항) |
| `CCDB_PI_APPROVE_PROJECT` | `1`로 설정하면 pi가 프로젝트 로컬 `.pi/` 설정, 스킬과 확장을 로드합니다. 체크아웃한 저장소가 내부 실행 에이전트를 재구성하지 못하도록 기본은 꺼짐입니다. | `0` |
| `CCDB_PI_CLAUDE_PLUGIN_SKILLS` | 활성화된 모든 사용자 범위 Claude Code 플러그인의 스킬을 pi에 `--skill`로 전달해 pi 스레드도 Claude 스레드의 플러그인 스킬을 유지합니다. `0`로 끕니다. | `1` |
| `PATH` | 봇 **및 봇이 생성한 모든 CLI 세션**의 바이너리 검색 경로. 세션은 봇 환경을 상속합니다. systemd는 최소 PATH로 유닛을 시작하고 `~/.bashrc` / `~/.profile`을 읽지 않으므로 `.env`에 설정하세요. [툴체인 PATH](#툴체인-path--env에서-설정) 참조 | (상위 프로세스에서 상속) |
| `CCDB_MODEL` | 사용할 모델(`CLAUDE_MODEL` 재정의) | `sonnet` |
| `CCDB_MODEL_DISCOVERY` | `0`로 설정하면 `/model` 자동 완성이 Anthropic 모델 엔드포인트에 자격 증명으로 볼 수 있는 모델을 묻지 않고 Codex 및 pi CLI의 로컬 카탈로그도 읽지 않으며 항상 정적 제안 목록을 사용합니다. 검색은 읽기 전용이며 Claude Code CLI 인증을 재사용하고 오프라인, 미인증 또는 Bedrock/Vertex/Foundry에서 자동으로 정적 목록으로 전환합니다. | `1` |
| `CCDB_PERMISSION_MODE` | CLI 권한 모드(`CLAUDE_PERMISSION_MODE` 재정의) | `acceptEdits` |
| `CCDB_STATUS_LANG` | Codex 상태 줄 레이블(`週次` / `クレジット` / `上限到達`) 언어. `en`는 다른 UI의 영어와 맞춰 `7d` / `credits` / `limit reached`로 표시합니다. 알 수 없는 값은 `ja`로 대체합니다. 레이블만 바뀌며 일본어 프롬프트와 구문 일치에는 영향이 없습니다. | `ja` |
| `CCDB_PERMISSION_TIMEOUT_SECONDS` | 권한 질문이 답변을 기다리는 시간. 지나면 거부로 처리합니다. [권한 모드](#권한-모드---p-모드에서-작동하는-것) 참조 | `120` |
| `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` | 모든 권한 검사 건너뛰기 — `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` 재정의 | `false` |
| `CCDB_WORKING_DIR` | CLI 작업 디렉토리(`CLAUDE_WORKING_DIR` 재정의) | 현재 디렉토리 |
| `CCDB_ALLOWED_TOOLS` | 허용 도구의 쉼표 구분 목록(`CLAUDE_ALLOWED_TOOLS` 재정의) | (선택) |
| `CCDB_CHANNEL_IDS` | 추가 채널 ID, 쉼표 구분(`CLAUDE_CHANNEL_IDS` 재정의) | (선택) |
| `CLAUDE_COMMAND` | Claude CLI 바이너리의 경로 또는 이름(구버전 이름 — `CCDB_COMMAND` 권장). 특정 버전을 고정하는 데 사용(예: `CLAUDE_COMMAND=/usr/local/lib/node_modules/@anthropic-ai/claude-code@2.1.77/cli.js`) — 새 CLI 릴리스의 회귀를 피하는 데 유용. | `claude` |
| `CLAUDE_MODEL` | 사용할 모델(구버전 — `CCDB_MODEL` 권장) | `sonnet` |
| `CLAUDE_PERMISSION_MODE` | CLI 권한 모드(구버전 — `CCDB_PERMISSION_MODE` 권장) | `acceptEdits` |
| `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | 모든 권한 검사 건너뛰기(구버전 — `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` 권장) | `false` |
| `CLAUDE_WORKING_DIR` | Claude 작업 디렉토리(구버전 — `CCDB_WORKING_DIR` 권장) | 현재 디렉토리 |
| `MAX_CONCURRENT_SESSIONS` | 모든 경로(채팅, 스킬, 스케줄러, 웹훅)의 최대 병렬 Claude CLI 세션 수. [Ebi AI Console](../../console.md#running-work)에서 변경한 한도(1~32)는 저장되며 재시작 시 이 값보다 우선합니다. | `3` |
| `SESSION_TIMEOUT_SECONDS` | 세션 **유휴** 제한 시간(초). 출력이 올 때마다 초기화되므로 활성 스트림은 더 길 수 있습니다. `0`로 명시적으로 기한을 끕니다. | `300` |
| `CCDB_PR_COMPLETION_OWNER` | 초안이 아닌 `session/<thread_id>` PR이 자동 완료 후속 실행을 한 번 유발하는 GitHub 소유자. 인증된 `gh` 필요, 빈 값이면 비활성화 | (선택 사항) |
| `DISCORD_OWNER_ID` | Claude가 입력이 필요할 때 @멘션할 사용자 ID | (선택) |
| `COORDINATION_CHANNEL_ID` | AI Lounge 채널의 기본 폴백으로 사용되는 채널 ID | (선택) |
| `CCDB_MENTION_ANYWHERE` | 참이면 모든 길드 채널이나 스레드에서 @멘션으로 Claude를 호출합니다. 설정된 채널만 수신하려면 `false` 지정 | `true` |
| `CCDB_THREAD_CONTEXT_DAYS` | 멘션으로 Claude가 호출될 때 프롬프트 앞에 붙이는 해당 채널이나 스레드 기록 일수(`0`로 끔) | `7` |
| `MENTION_ONLY_CHANNEL_IDS` | 봇이 @멘션될 때만 응답하는 채널 ID(쉼표 구분, 그 아래 스레드가 정책 상속) | (선택) |
| `INLINE_REPLY_CHANNEL_IDS` | 봇이 인라인으로 응답하는 채널 ID(쉼표 구분, 스레드 미생성) | (선택) |
| `CHAT_ONLY_CHANNEL_IDS` | 채팅 전용 모드 채널 ID(쉼표 구분) — Claude의 텍스트 응답만 표시되고 모든 기술 embed(도구, 사고, 세션 정보, 할 일)는 숨겨짐 | (선택) |
| `WORKTREE_BASE_DIR` | 세션 워크트리를 검색할 저장소의 상위 디렉터리. 강력 권장합니다. 세션은 항상 `wt-{thread_id}` 생성을 지시받으며 미설정 시 이를 지울 주체가 없습니다. | (선택 사항) |
| `CLI_SESSIONS_PATH` | CLI 세션 검색(`/sync-sessions` 활성화)과 대화록 본문 검색(`/search body:True`, `GET /api/search?body=1`)에 사용할 `~/.claude/projects` 경로. 기본은 표준 `~/.claude/projects`라 Claude Code가 실행된 곳은 별도 설정 없이 본문 검색 가능 | (선택 사항) |
| `CUSTOM_COGS_DIR` | 시작 시 로드할 사용자 지정 Cog 파일 디렉터리([사용자 지정 Cog](#커스텀-cog-포크-없이-확장) 참조) | (선택 사항) |
| `CLAUDE_ALLOWED_TOOLS` | Claude CLI를 위한 허용 도구의 쉼표 구분 목록(구버전 — `CCDB_ALLOWED_TOOLS` 권장) | (선택) |
| `CLAUDE_CHANNEL_IDS` | 멀티 채널 설정을 위한 추가 채널 ID(쉼표 구분)(구버전 — `CCDB_CHANNEL_IDS` 권장) | (선택) |
| `CCDB_SPAWN_THREAD_MARKER` | 채널 목록에서 에이전트가 시작한 스레드를 구분하도록 `POST /api/spawn`이 연 스레드 제목 앞에 붙이는 표시. 빈 문자열로 끔 | `🤖` |
| `CCDB_SPAWN_PARENT_MARKER` | 하위 스레드를 생성한 스레드의 자체 이름 앞에 붙이는 표시. 빈 문자열로 끔 | `🌳` |
| `CCDB_DONE_THREAD_MARKER` | 에이전트가 완료 보고한 스레드 앞에 붙이는 표시(사람의 다음 답변 시 제거). 빈 문자열로 끔 | `✅` |
| `CCDB_WAITING_THREAD_MARKER` | 사람의 응답 대기로 턴이 끝날 때(열린 AskUserQuestion 또는 `POST /api/threads/{id}/waiting`) 붙이는 접두사. 사람이 다시 답하면 제거. 빈 문자열로 끔 | `❓` |
| `CCDB_REVIEW_THREAD_MARKER` | 사람이 검토할 결과물(`POST /api/threads/{id}/review`)로 턴이 끝날 때 붙이는 접두사. 사람이 다시 답하면 제거. 빈 문자열로 끔 | `👀` |
| `CCDB_ACTION_THREAD_MARKER` | 사람이 채팅 밖에서 직접 해야 할 일(`POST /api/threads/{id}/action`)로 턴이 끝날 때 붙이는 접두사. 사람이 다시 답하면 제거. 빈 문자열로 끔 | `📋` |
| `CCDB_ERROR_THREAD_MARKER` | 오류로 턴이 끝날 때 붙이는 접두사. 사람이 다시 답하면 제거. 빈 문자열로 끔 | `⚠️` |
| `CCDB_SETTLE_TURNS` | 카드, 완료 후보 또는 대화를 재개할 요소 없이 턴이 끝나면 에이전트에게 다음 단계를 한 번 묻고, 그래도 정해지지 않으면 사람에게 카드를 보냄. `0`으로 끔. [턴이 끝나는 방식](../../turn-endings.md) 참조 | `1` |
| `CCDB_SCHEDULED_THREAD_MARKER` | 예약 작업이 스레드에 게시하기를 기다리는 동안 붙이는 접두사(실행, 비활성화 또는 삭제 시 제거). 빈 문자열로 끔 | `⏰` |
| `CCDB_JOBS_DIR` | [비공개 작업](../../private-jobs.md)을 정의하는 `*.toml` 파일이 있는 폴더 | 릴레이 데이터베이스 옆의 `jobs.d` |
| `CCDB_JOBS_HOST` | 비공개 작업을 실행하는 주체: `console`, 또는 `ccdb jobs serve`가 실행하면 `process`. [긴 작업](../../private-jobs.md#long-jobs-run-them-outside-the-console) 참조 | `ccdb jobs serve`가 한 번 실행하기 전까지는 Console |
| `CCDB_AUTOMATION_JOBS_URL` | Schedules 화면에 표시할 외부 스케줄러 작업의 JSON 목록 주소. [형식](../../schedules.md#show-the-jobs-of-your-own-scheduler) 참조 | (선택 사항) |
| `CCDB_WAIT_CWD_ROOTS` | 대기 검사의 `cwd`가 속해야 할 디렉터리(`os.pathsep`로 구분, `realpath` 후 확인) | 릴레이 사용자 홈 |
| `THREAD_INBOX_ENABLED` | 영구 스레드 받은편지함 활성화(`claude -p`로 세션을 `waiting`/`done`/`ambiguous`으로 분류, 스레드 대시보드에 표시) | `false` |
| `THREAD_AUTO_RENAME` | 새 Discord 스레드와 Console 빠른 등록으로 만든 대화에 짧은 제목을 제안합니다(Console 전용 모드 포함). 사람의 답장이 세 개 이상이고 15분이 지나면 백그라운드 Claude CLI 호출로 제목을 다시 검토할 수 있습니다. 명시적으로 지정한 제목과 기존 라벨은 계속 보호됩니다. [대화 제목 자동 지정](reference.md#대화-제목-자동-지정)을 참조하세요. | `false` |
| `CCDB_ACCOUNT_POOLS_FILE` | 백엔드별로 미리 로그인한 Claude Code / Codex 프로필 디렉터리와 세션 또는 턴마다 선택할 전략을 나열한 TOML 파일 경로. 시작 시 검증하며 미설정 시 백엔드마다 암묵적 로그인 하나 유지. [계정 풀](../../account-pools.md) 참조 | (선택 사항) |
| `CCDB_CLI_ENV_FILE` | 매 호출마다 변수를 CLI 서브프로세스 환경에 병합하는 `KEY=VALUE` 파일 경로. 봇을 재시작하지 않고 즉시 적용됨. 임시 API 라우팅(예: Azure Foundry)에 유용 | (선택) |
| `CCDB_LOG_FILE` | 로그 파일 경로. 설정 시 기본 stdout 핸들러에 더해 순환 파일 핸들러(10 MB × 5 백업)가 추가됨. 모니터링 및 알림에 유용. | (선택) |
| `API_HOST` | REST API 바인드 주소 | `127.0.0.1` |
| `API_PORT` | REST API 포트(설정 시 REST API 활성화) | (선택) |
| `CCDB_API_SECRET` | 세션 러너에도 제공되는 선택적 제어 영역 Bearer 비밀값. 루프백 외 주소에 바인딩할 때 필수 | (선택 사항) |
| `CCDB_CONTROL_PLANE_HOST_GUARD` | 제어 영역에서 비로컬 Host/Origin 및 전달 헤더 거부. 의도적으로 인증된 프록시에는 `0`로 해제 | `1` |
| `CCDB_INGEST_TOKEN` | `POST /api/ingest`용 Bearer 토큰(`api_secret`과 독립); 미설정 시 이 엔드포인트는 `503`을 반환 | (선택) |
| `CCDB_INGEST_ENTRA_TENANT_ID` / `CCDB_INGEST_ENTRA_CLIENT_ID` / `CCDB_INGEST_ENTRA_ALLOWED_OIDS` | 인제스트와 Teams 동기화 경로에서 Entra ID v2 액세스 토큰도 Bearer로 받습니다. 세 값 모두 필수이며(허용 목록은 쉼표로 구분한 사용자 개체 ID) 일부만 설정하면 로그를 남기고 끕니다. 이 구성 또는 `CCDB_INGEST_TOKEN`으로 외부 리스너 활성화 | (선택 사항) |
| `CCDB_INGEST_ENTRA_SCOPE` | 토큰의 `scp`에 필요한 위임 범위 | `access_as_user` |
| `CCDB_INGEST_REQUIRE_COMPLETE` | `1`로 설정하면 `attachments_manifest`에서 첨부 누락이 확인될 때 불완전한 근거로 세션을 시작하지 않고 `409`로 인제스트를 거부합니다. | `0` |
| `CCDB_TEAMS_VAULT_ROOT` | `POST /api/teams/sync`이 원본 스레드를 미러링하는 디렉터리(메시지당 파일 하나). `CCDB_INGEST_TOKEN`로 접근 제한 | `{working_dir}/teams` |
| `CCDB_CONSOLE_PORT` | [Ebi AI Console](../../console.md) 리스너 포트(`console` 추가 패키지 필요). 미설정 시 꺼지며 항상 인증이 필요합니다(기본 패스키 로그인). | (선택 사항) |
| `CCDB_CONSOLE_HOST` | Ebi AI Console 바인딩 주소. 터널 뒤 루프백에 유지하세요. | `127.0.0.1` |
| `CCDB_CONSOLE_ACCESS_TEAM_DOMAIN` | 콘솔이 JWT를 검증하는 Cloudflare Access 팀 도메인(`myteam.cloudflareaccess.com`) | (선택 사항) |
| `CCDB_CONSOLE_ACCESS_AUD` | 콘솔 앞의 Cloudflare Access 애플리케이션 AUD 태그 | (선택 사항) |
| `CCDB_CONSOLE_ALLOWED_EMAILS` | Access로 허용할 이메일을 쉼표로 구분. Access 사용 시 필수이므로 정책을 잘못 수정해도 콘솔은 닫힌 상태를 유지합니다. | (선택 사항) |
| `CCDB_CONSOLE_TOKEN` | 로컬 클라이언트용 Bearer 토큰(32자 이상). 단독 사용은 사설망(tailnet, SSH 터널, 루프백)에서만 허용 | (선택 사항) |
| `CCDB_CONSOLE_PASSKEYS` | `0`로 패스키 로그인 끄기(이때 Access 또는 토큰 필요) | `1` |
| `CCDB_CONSOLE_ORIGIN` | 콘솔 사용을 허용할 출처를 쉼표로 구분(예: `https://console.example.com`). 프록시가 `Host`를 다시 쓸 때 설정 | (요청에서 결정) |
| `CONSOLE_DRAWIO_ORIGIN` | [Console에서 draw.io 다이어그램을 편집](../../drawio.md)할 때 사용할, 직접 호스팅하는 신뢰할 수 있는 draw.io 편집기의 출처(개발 미리보기). `https://`를 사용하며, `http://`는 `localhost` / `127.0.0.1`에서만 허용 | (선택 사항) |
| `CCDB_CONSOLE_SESSION_DAYS` | 콘솔 로그인 유지 기간(일) | `30` |
| `CCDB_CONSOLE_ENROLL` | `1`로 설정하면 패스키가 있어도 시작 시 새 일회용 패스키 설정 코드를 기록합니다(모든 패스키 분실 시 복구). | (선택 사항) |
| `CCDB_CONSOLE_OIDC_ADDS_PASSKEYS` | `1`로 설정하면 Google / Entra ID 세션이 **🔑 Passkeys → Add a device**에서 새 패스키 기기를 초대할 수 있습니다(제거는 패스키 세션 전용). Intune 미등록 등 ID 공급자가 받아들이지 않는 기기용 | (선택 사항) |
| `CCDB_CONSOLE_TRIAGE` | `0`로 콘솔의 [자동 분류](../../console.md#automatic-triage) 끄기(빠른 모델이 우선순위, 기한, 다음 단계와 장소 추정) | `1` |
| `CCDB_CONSOLE_TRIAGE_MODEL` | Claude 백엔드 분류 모델(`claude --model`) | `haiku` |
| `CCDB_CONSOLE_TIDY_MODEL` | Claude 백엔드에서 [**Let the AI check and complete**](../../console.md#letting-the-ai-check-and-complete)를 위해 스레드를 읽는 모델 | `sonnet` |
| `CCDB_CONSOLE_TRIAGE_CODEX_MODEL` | Codex 백엔드 분류 모델(`codex exec -m`) | (Codex 카탈로그 최저가) |
| `EBI_WORKSPACE_NOTES_FOLDER` | 선택적 [콘솔 Workspace 연동](../../console.md#optional-ebi-workspace)에 사용할 노트 폴더 절대 경로. `02_Contexts`를 포함해야 합니다. `CLAUDE_WORKSPACE_NOTES_FOLDER`도 허용합니다. 미설정 시 `${XDG_CONFIG_HOME:-~/.config}/ebi-workspace/notes-folder`를 확인하고 이어서 `~/.claude/settings.local.json`의 `env` 아래 같은 변수를 확인합니다. 기본 볼트를 추측하지 않습니다. | (선택 사항) |

### 권한 모드 — `-p` 모드에서 작동하는 것

Claude Code CLI는 ccdb를 통해 사용될 때 **`-p`(비대화형) 모드**로 실행됩니다. CLI에는 물어볼 터미널이 없으므로 ccdb가 권한 질문을 Console, Discord 또는 Teams로 전달하고, 사용자는 그곳에서 허용하거나 거부합니다. 2분(`CCDB_PERMISSION_TIMEOUT_SECONDS`) 안에 아무도 답하지 않은 질문은 거부로 처리되며 Claude는 그 단계를 건너뛰고 계속합니다. 자리를 비운 동안 실행되는 작업에는 묻지 않는 모드를 선택하세요. [일정](../../schedules.md#permissions-when-nobody-is-there)을 참조하세요.

| 모드 | `-p` 모드에서의 동작 | 권장 사항 |
|------|----------------------|----------------|
| `default` | ⚠️ 편집과 대부분의 명령 전에 질문 | 각 단계를 직접 결정하고 싶고 답변할 수 있을 때 |
| `acceptEdits` | ⚠️ Edit/Write 자동 승인, 대부분의 Bash 명령 전에 질문 | 기본값. 답변할 수 있는 동안에는 충분함 |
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

**Discord에서 실행 중 변경:** `/tools-set`로 봇을 재시작하지 않고 허용 도구를 변경하세요. 설정이 저장되어 새 세션에 즉시 적용됩니다. `/tools-show`로 현재 구성을 보거나 `/tools-reset`로 `.env` 기본값으로 돌아갑니다.

> **Discord의 권한 버튼:** `default`나 `acceptEdits`처럼 질문하는 모드에서는 Claude가 `permission_request` 이벤트를 내고 ccdb가 스레드에 Allow/Deny 버튼을 표시합니다. 봇이 Claude에 응답을 보낼 수 있게 stdin은 항상 열어 둡니다(stream-json 입력 모드). `auto` 또는 `plan` 모드에서는 Claude가 대부분의 권한을 스스로 결정합니다. `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`(yolo 모드)이면 ccdb는 모든 `permission_request` 이벤트를 즉시 **자동 승인**하며 Allow/Deny 버튼을 표시하지 않습니다. 이는 `--dangerously-skip-permissions`가 파일 수준 민감 경로 검사를 우회하지 못하는 CLI 회귀(v2.1.78 이상, 업스트림 [#35895](https://github.com/anthropics/claude-code/issues/35895))의 해결책입니다.

## Discord 봇 설정

1. [Discord Developer Portal](https://discord.com/developers/applications)에서 새 애플리케이션 생성
2. 봇을 생성하고 토큰 복사
3. Privileged Gateway Intents에서 **Message Content Intent** 활성화
4. 다음 권한으로 봇을 초대합니다.
   - Send Messages
   - Create Public Threads
   - Send Messages in Threads
   - Add Reactions
   - Manage Messages (반응 정리용)
   - Read Message History

## Microsoft Teams

Teams는 운영용 **동급** 프런트엔드입니다. `claude_discord`와 `claude_teams`은 각자 `claude_code_core.frontend`의 용어를 구현하며 서로 임포트하지 않습니다. 양쪽에 같은 적합성 계약을 실행하므로 몇 달 뒤 사용자가 Teams 쪽 누락을 발견하는 일을 방지합니다.

```bash
uv sync --extra teams
python -m claude_teams manifest --out dist/teams-app.zip
```

일반 실행기는 `CCDB_FRONTENDS=discord,teams`로 Discord와 Teams를 동시에 실행합니다. 공개 수신기가 Bot Framework 토큰을 검증해 활동을 대기열에 넣습니다. 비공개 `ActivityPuller`은 아웃바운드 연결로 가져와 각 프롬프트를 Discord와 같은 세션 러너로 처리하고 결과를 Teams에 게시합니다. 세션 호스트에는 Teams 인바운드 리스너가 필요 없습니다.

Teams 경험은 Discord와 다르게 설계했습니다. Discord가 15개 메시지로 쪼개는 답변이 **하나**로 오고 도구 호출마다 쌓이는 임베드는 **계속 갱신되는 카드 하나**가 됩니다. Teams는 대화별 시간당 1,800회 작업을 허용하므로 Discord 방식이면 긴 세션의 한도를 전부 이전 기록 표시에 쓰게 됩니다.

프롬프트에 응답할 수 있습니다. 카드를 누르면 invoke가 도착해 게시된 대화와 대조 후 기다리던 세션에 답을 전달합니다. 답하지 않은 권한 요청과 카드 게시에 실패한 요청은 모두 거부합니다. 볼 수 없던 요청도 무응답 요청과 동일하게 안전하게 처리해야 합니다.

Teams는 개인 채팅에서 일회용 업로드 URL로 파일 동의를 지원하며 한 바이트라도 보내기 전에 호스트를 Microsoft 자체 도메인과 대조합니다. 채널 파일 전달은 지원하지 않으며 비공개 큐 릴레이도 아직 파일 동의 invoke를 중계하지 않습니다. 이 채널 기능 차이 때문에 적합성 계약을 두 번 실행합니다. 개인 채팅은 18개 모두 통과하고 채널은 정확히 하나만 실패하며 테스트가 어느 것인지 검증합니다.

Discord와 달리 Teams에는 **공개 HTTPS 엔드포인트**, Entra 애플리케이션, Azure Bot, 설치 가능한 Teams 앱 패키지와 공개 및 비공개 영역 사이의 대기열이 필요합니다. 값은 테넌트마다 달라 저장소에 넣은 범용 매니페스트 하나로 안전성과 정확성을 보장할 수 없습니다.

등록부터 첫 Teams → 에이전트 → Teams 왕복까지 [Teams 전체 설정 가이드](../../teams-setup.md)를 따르세요. 기능은 [Teams 인터페이스 동작](../../teams.md)을, 신뢰 경계와 실측 동작은 [릴레이 보안 모델](../../teams-relay.md)을 참조하세요.

---

[할 수 있는 일](features.md) · [기능 참조](reference.md) · **시작하기** · [자동화, 스케줄러 및 REST API](automation.md) · [아키텍처와 프로젝트 배경](architecture.md)
