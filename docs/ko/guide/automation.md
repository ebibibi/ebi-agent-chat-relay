# 자동화 및 REST API

[처음으로 돌아가기](../README.md)

## GitHub + Claude Code 자동화

### 예시: 자동 문서 동기화

`main`에 푸시할 때마다 Claude Code는:
1. 최신 변경사항을 가져오고 diff를 분석
2. 영문 문서를 업데이트
3. 일본어(또는 임의의 대상 언어)로 번역
4. 이중 언어 요약이 있는 PR 생성
5. 자동 머지 활성화 — CI가 통과하면 자동으로 머지

**GitHub Actions:**

```yaml
# .github/workflows/docs-sync.yml
name: Documentation Sync
on:
  push:
    branches: [main]
jobs:
  trigger:
    if: "!contains(github.event.head_commit.message, '[docs-sync]')"
    runs-on: ubuntu-latest
    steps:
      - run: |
          curl -X POST "${{ secrets.DISCORD_WEBHOOK_URL }}" \
            -H "Content-Type: application/json" \
            -d '{"content": "🔄 docs-sync"}'
```

**봇 구성:**

```python
from claude_discord import WebhookTriggerCog, WebhookTrigger, ClaudeRunner

runner = ClaudeRunner(command="claude", model="sonnet")

triggers = {
    "🔄 docs-sync": WebhookTrigger(
        prompt="Analyze changes, update docs, create a PR with bilingual summary, enable auto-merge.",
        working_dir="/home/user/my-project",
        timeout=600,
    ),
}

await bot.add_cog(WebhookTriggerCog(
    bot=bot,
    runner=runner,
    triggers=triggers,
    channel_ids={YOUR_CHANNEL_ID},
))
```

**보안:** 프롬프트는 서버 측에서 정의됩니다. Webhook은 어떤 트리거를 발동할지 선택만 합니다 — 임의의 프롬프트 주입 없음.

### 예시: 소유자 PR 자동 승인

```yaml
# .github/workflows/auto-approve.yml
name: Auto Approve Owner PRs
on:
  pull_request:
    types: [opened, synchronize, reopened]
jobs:
  auto-approve:
    if: github.event.pull_request.user.login == 'your-username'
    runs-on: ubuntu-latest
    permissions:
      pull-requests: write
      contents: write
    steps:
      - env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: |
          gh pr review "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --approve
          gh pr merge "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --auto --squash
```

## 예약 작업

코드 변경, 재배포 없이 런타임에 주기적인 Claude Code 작업을 등록하세요.

Discord 세션 안에서 Claude가 작업을 등록할 수 있습니다:

```bash
# Claude calls this inside a session:
curl -X POST "$CCDB_API_URL/api/tasks" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Check for outdated deps and open an issue if found", "interval_seconds": 604800}'
```

또는 자체 스크립트에서 등록:

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Weekly security scan", "interval_seconds": 604800}'
```

30초 마스터 루프가 기한이 된 작업을 집어 들어 Claude Code 세션을 자동으로 스폰합니다.

## 자동 업그레이드

새 릴리스가 게시되면 봇을 자동으로 업그레이드합니다:

```python
from claude_discord import AutoUpgradeCog, UpgradeConfig

config = UpgradeConfig(
    package_name="claude-code-discord-bridge",
    trigger_prefix="🔄 bot-upgrade",
    working_dir="/home/user/my-bot",
    restart_command=["sudo", "systemctl", "restart", "my-bot.service"],
    restart_approval=True,       # React ✅ in thread, or click button in channel
    slash_command_enabled=True,  # Enable /upgrade slash command (opt-in, default False)
)

await bot.add_cog(AutoUpgradeCog(bot, config))
```

#### `/upgrade`를 통한 수동 트리거

`slash_command_enabled=True`이면, 인가된 사용자는 누구나 Discord에서 직접 `/upgrade`를 실행하여 동일한 업그레이드 파이프라인을 트리거할 수 있습니다 — webhook이 필요 없습니다. 이 명령은 텍스트 채널과 스레드 모두에서 작동합니다(스레드 안에서 실행하면 부모 채널에 업그레이드 스레드를 생성함). `upgrade_approval`과 `restart_approval` 게이트를 준수하고, 진행 스레드를 생성하며, 동시 실행을 우아하게 처리합니다(이미 업그레이드가 진행 중이면 에페메랄로 응답).

재시작 전에 `AutoUpgradeCog`는:

1. **활성 세션 스냅샷** — 실행 중인 Claude 세션이 있는 모든 스레드를 수집(덕 타이핑: `_active_runners` 딕셔너리를 가진 모든 Cog가 자동으로 발견됨).
2. **드레인(Drain)** — 활성 세션이 자연스럽게 끝날 때까지 대기.
3. **재개용 마킹** — 활성 스레드 ID를 pending-resumes 테이블에 저장. 다음 시작 시, 그 세션들은 안전 우선 프롬프트로 재개됩니다: Claude는 작업 중이던 내용을 보고하고, 구현 작업(코드 변경, 커밋, PR)을 재개하기 전에 사용자에게 재확인을 요청합니다. 이는 컨텍스트 압축이 작업 승인 상태를 지웠을 수 있는 후 의도치 않은 동작을 방지합니다.
4. **재시작** — 구성된 재시작 명령을 실행.

`active_count` 속성을 가진 모든 Cog가 자동으로 발견되어 드레인됩니다:

```python
class MyCog(commands.Cog):
    @property
    def active_count(self) -> int:
        return len(self._running_tasks)
```

세션 마킹은 완전히 옵트인입니다 — `setup_bridge()`가 세션 데이터베이스를 초기화한 경우(기본값)에만 활성화됩니다. 활성화되면, 세션은 `--resume` 연속성으로 재개되므로 Claude Code가 중단된 지점에서 정확히 대화를 이어갈 수 있습니다.

> **커버리지:** `AutoUpgradeCog`는 업그레이드로 트리거된 재시작을 커버합니다. *그 외 모든* 종료(`systemctl stop`, `bot.close()`, SIGTERM)의 경우, `ClaudeChatCog.cog_unload()`가 두 번째 자동 안전망을 제공합니다.

## REST API

알림 및 작업 관리를 위한 선택적 REST API. aiohttp가 필요합니다:

```bash
uv add "claude-code-discord-bridge[api]"
```

### 엔드포인트

| 메서드 | 경로 | 설명 |
|--------|------|-------------|
| GET | `/api/health` | 헬스 체크 |
| POST | `/api/notify` | 즉시 알림 전송 |
| POST | `/api/schedule` | 알림 예약 |
| GET | `/api/scheduled` | 대기 중인 알림 목록 |
| DELETE | `/api/scheduled/{id}` | 알림 취소 |
| POST | `/api/tasks` | 예약된 Claude Code 작업 등록 |
| GET | `/api/tasks` | 등록된 작업 목록 |
| DELETE | `/api/tasks/{id}` | 작업 삭제 |
| PATCH | `/api/tasks/{id}` | 작업 업데이트(활성화/비활성화, 일정 변경) |
| POST | `/api/spawn` | 새 Discord 스레드 생성 및 Claude Code 세션 시작(논블로킹); `auto_start: false`를 전달하면 첫 사용자 답장까지 Claude를 지연 |
| POST | `/api/ingest` | base64 첨부 파일이 있는 인증된 외부 스폰(브라우저 확장 / webhook); 결과 조회가 구성된 경우 `result_id` 반환 |
| GET | `/api/ingest/{result_id}` | 스폰된 세션의 최종 답변 폴링(`status`/`result`/`error`/`thread_id`) |
| POST | `/api/mark-resume` | 다음 봇 시작 시 자동 재개를 위해 스레드 마킹 |
| GET | `/api/lounge` | 최근 AI Lounge 메시지 읽기 |
| POST | `/api/lounge` | AI Lounge에 메시지 게시(선택적 `label` 포함) |
| GET | `/api/sessions` | 모든 세션(라이브 및 저장됨)을 상태, 작업 디렉토리, 최신 라운지 메모와 함께 나열(`state=running`, `exclude_thread`, `limit`) |
| GET | `/api/threads/{thread_id}/messages` | 다른 스레드의 대화를 오래된 것부터 읽기(`limit`) |
| POST | `/api/claims` | 작업 전에 리소스 클레임 — 획득 시 201, 이미 점유된 경우 보유자와 함께 409 |
| GET | `/api/claims` | 라이브 클레임 목록(선택적 `resource` 필터) |
| DELETE | `/api/claims` | 클레임 해제(`resource`, `thread_id`, 선택적 `force=true`) |
| POST | `/api/threads/{thread_id}/message` | 한 세션에서 다른 세션으로 메시지 릴레이(`text`, `from_thread`, `mode`, `hop`) |

```bash
# Send notification (embed format, default)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Build succeeded!", "title": "CI/CD"}'

# Send plain text notification (no embed)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Deployment done!", "format": "text"}'

# Send a Discord Poll
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Vote now",
    "poll": {
      "question": "Which release track?",
      "answers": ["Stable", "Beta", "Nightly"],
      "duration_hours": 24,
      "allow_multiselect": false
    }
  }'

# Register a recurring task
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Daily standup summary", "interval_seconds": 86400}'
```
