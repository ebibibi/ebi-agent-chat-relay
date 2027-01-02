# 자동화, 스케줄러 및 REST API

← [README로 돌아가기](../README.md) · [할 수 있는 일](features.md) · [기능 참조](reference.md) · [시작하기](getting-started.md) · **자동화, 스케줄러 및 REST API** · [아키텍처와 프로젝트 배경](architecture.md)

## Console의 기본 제공 일정

**🗓 Schedules → ⚙️ AI of your jobs, and check details**를 엽니다. 기본 제공 일정은 맨 위에 있습니다. 관리자가 시작 시 신뢰할 수 있는 작업을 등록합니다. Workspace는 필요하지 않습니다. 여기에서는 명령이나 경로를 입력할 수 없습니다. 목록 아래의 AI 설정은 [비공개 작업](../../private-jobs.md#jobs-that-use-an-ai)에 적용됩니다.

모든 Console에는 **Goal consistency check**가 들어 있습니다. AI를 사용하지 않고 아무것도 편집하지 않으면서 달성한 목표에 남은 작업과 서로 맞지 않는 기록을 찾습니다. 처음에는 일시 정지 상태입니다. **Run once**로 시험해 본 뒤 **Enable**을 선택하면 24시간마다 실행됩니다.

![Automation: 한 번 실행한 뒤의 Goal consistency check와 Enable, Run once, 실행 기록](../../images/guide/en/automation.png)

<sub>가상 예시 데이터입니다. [`scripts/docs_screenshots/run.sh`](../../../scripts/docs_screenshots/run.sh)로 다시 생성할 수 있습니다.</sub>

- **Enable**은 일정을 시작합니다. **Pause**는 이후 실행을 멈춥니다. **Cancel and pause**는 실행 중인 작업의 취소도 요청합니다. 이미 수행한 작업은 되돌릴 수 없습니다.
- **Run once**는 일시 정지 중에도 작동합니다. **Refresh**는 다음 실행과 최신 결과를 기기의 현지 시간으로 보여 줍니다. **Run history**를 펼치면 시작 및 종료 시각, 시도 횟수, 시간 제한 설정이 표시됩니다.
- **Pending review**는 작업 출력을 확인해야 한다는 뜻입니다. 정규 일정은 계속되며 그 결과에 대해서는 자동으로 다시 시도하지 않습니다. 실패, 시간 초과 또는 중단 후에는 부작용이 반복되지 않도록 **Retry once** 전에 로그와 부분 결과를 확인하세요. 이미 실행 중인 작업이 있으면 다시 제출하지 말고 새로 고치세요.

## GitHub + Claude Code 자동화

### 예시: 문서 자동 동기화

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
    steps:
      - name: Approve with the workflow token
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr review "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --approve
      - name: Enable auto-merge as the repository owner
        env:
          GH_TOKEN: ${{ secrets.ADMIN_PAT }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr merge "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --auto --squash
```

`ADMIN_PAT`에는 범위를 좁힌 소유자 토큰을 쓰고 저장소의 Actions 비밀로 보관하며 다른 릴리스 자격 증명처럼 워크플로를 보호하세요. 자동 병합을 활성화한 주체가 최종 병합 주체가 되므로 토큰이 중요합니다. `GITHUB_TOKEN` 명의로 병합하면 `push` 이벤트가 발생하지 않고 `Closes #123`로 지정한 이슈도 닫히지 않습니다. 소유자 명의로 병합하면 둘 다 처리됩니다. 이 작업을 폴링 루프로 계속 열어 두지 말고 `main`에 대한 `push`로 시작되는 별도 워크플로에서 병합 후 작업을 처리하세요. 측정 결과와 장단점은 [docs/merge-events.md](../merge-events.md)를 참조하세요.

## 예약 작업

코드 변경, 재배포 없이 런타임에 주기적인 Claude Code 작업을 등록하세요. 요일 지정, 일회성 작업, 실행 결과, [계속 실패하는 작업에 대한 질문](../../schedules.md#a-task-that-keeps-failing)은 [일정](../../schedules.md)을 참조하세요. 직접 만든 명령을 AI 없이 제시간에 실행하려면 [비공개 작업](../../private-jobs.md)을 사용하세요.

Discord 세션 안에서 Claude가 작업을 등록할 수 있습니다:

```bash
# Claude calls this inside a session:
curl -X POST "$CCDB_API_URL/api/tasks" \
  -H "Content-Type: application/json" \
  -d '{"name": "outdated-deps", "prompt": "Check for outdated deps and open an issue if found", "interval_seconds": 604800}'
```

또는 자체 스크립트에서 등록:

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"name": "security-scan", "prompt": "Weekly security scan", "interval_seconds": 604800}'
```

30초 마스터 루프가 기한이 된 작업을 집어 들어 Claude Code 세션을 자동으로 스폰합니다.

### 작업의 백엔드와 모델 고정

작업은 실행 시점에 `/backend`가 결정한 백엔드에서 실행됩니다. 배포를 Codex로 바꾸면 야간 작업도 같이 옮겨 가므로 대개 원하는 동작입니다. 다만 사람이 무엇을 쓰든 저비용 요약은 작은 모델에서 돌려야 하고 특정 에이전트의 도구 명칭에 맞춰 작성한 작업이 모르는 사이 다른 에이전트로 넘어가면 안 됩니다.

`backend`로 백엔드를 고정하고 `model`로 해당 백엔드 내 모델을 고정합니다.

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{"name": "nightly-digest", "prompt": "Summarise today'"'"'s commits",
       "interval_seconds": 86400, "channel_id": 123,
       "backend": "codex", "model": "gpt-5.6-sol"}'
```

- `backend`는 `claude`, `codex`, `local`, `agui`, `pi`, `antigravity` 중 하나여야 합니다.
- `model`은 자유 텍스트로 `/model set`과 같은 ID를 허용하지만 모델 ID는 특정 백엔드에 속하므로 **백엔드와 함께** 지정해야 유효합니다. 모델만 보내면 우연히 활성 상태인 백엔드에서 매일 밤 실패할 작업을 만드는 대신 `400`를 반환합니다.
- 둘 다 생략하면 기존 모든 작업처럼 스레드 또는 전역 설정을 따릅니다.
- `PATCH /api/tasks/{id}`로 고정을 설정하거나 변경하고 `null`로 해제합니다. 같은 이유로 모델이 고정된 상태에서는 백엔드 해제가 거부됩니다.
- `/effort`는 고정되지 **않습니다**. 최종 실행 백엔드의 설정을 따르므로 고정된 작업에도 추론 강도 변경이 적용됩니다.

### 작업 익명화

작업을 등록할 때 `"anonymize": true`를 보내면 해당 대화가 [익명화](../../anonymize-contexts.md)됩니다. 값은 불리언이어야 하며 그 밖의 값은 `400`입니다. 생략해도 컨텍스트나 기본값이 켜 둔 익명화가 꺼지지는 않습니다. `PATCH`는 `anonymize`를 무시하므로, 변경하려면 작업을 삭제하고 다시 등록하세요. `claude`와 `codex` 백엔드만 익명화해 실행할 수 있으며 다른 백엔드에서는 실행이 거부됩니다. Codex에는 [ChatGPT 로그인](../../anonymization.md#codex)이 필요합니다.

등록할 때 `from_thread` 또는 `thread_id`가 익명화된 대화를 가리키면 `"anonymize": false`를 보내더라도 작업이 익명화됩니다. `PATCH`로 작업을 변경할 때도 `from_thread`는 똑같이 작동합니다.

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

업그레이드 스레드 제목에도 에이전트 스레드와 같은 결과 표시가 붙습니다. 승인 대기 중에는 📋, 재시작이 시작되거나 재시작 없이 업그레이드가 완료되면 ✅, 단계 실패 시 ⚠️가 붙습니다. 재시작만 예약한 업그레이드는 열린 상태로 남아 있다가 해당 재시작 후 ✅가 됩니다. 콘솔의 업그레이드 대화에도 같은 표시가 붙습니다. 승인 전에 봇이 재시작되어 남은 요청은 ✅로 닫히고 다음 릴리스 때 새 스레드가 열립니다. 따라서 콘솔에는 실제로 응답을 기다리는 업그레이드만 나열됩니다.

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

> **커버리지:** `AutoUpgradeCog`는 업그레이드로 트리거된 재시작을 커버합니다. *그 외 모든* 종료(`systemctl stop`, `bot.close()`, SIGTERM)의 경우, `ClaudeChatCog.save_running_turns()`가 Discord 스레드와 Console 대화 모두에 두 번째 자동 안전망을 제공합니다. 크래시로 끊긴 턴은 별도로 복구됩니다. [런타임 안정성](../../runtime-reliability.md#turns-cut-off-by-a-crash)을 참고하세요.

## REST API

알림 및 작업 관리를 위한 선택적 REST API. aiohttp가 필요합니다:

```bash
uv sync --extra api
```

### 엔드포인트

| 메서드 | 경로 | 설명 |
|--------|------|-------------|
| GET | `/api/health` | 헬스 체크 |
| POST | `/api/notify` | 즉시 알림 전송(`channel_id`에 [Ebi AI Console](../../console.md) 대화 ID를 지정하면 Discord 멘션을 제거하고 해당 대화에 게시). 선택 사항인 `kind`(`action` / `incident` / `fyi`)와 `key`으로 도달 가능한 대상이 없는 알림을 카드, 조사 스레드 또는 일일 요약으로 전달합니다. [알림 종류](../../notice-kinds.md) 참조 |
| POST | `/api/schedule` | 알림 예약 |
| GET | `/api/scheduled` | 대기 중인 알림 목록 |
| DELETE | `/api/scheduled/{id}` | 알림 취소 |
| POST | `/api/tasks` | 예약된 Claude Code 작업 등록. 반복 실행, 특정 `weekdays` 실행 또는 `run_at`으로 한 번 실행할 수 있습니다([필드](../../schedules.md#register-through-the-api)). `anonymize: true`는 [해당 대화를 익명화](#작업-익명화)합니다 |
| GET | `/api/tasks` | 등록된 작업 목록 |
| GET | `/api/tasks/{id}/runs` | 작업의 최근 실행 20건을 최신순으로 나열. [상태](../../schedules.md#results), 대화, 오류 포함 |
| DELETE | `/api/tasks/{id}` | 작업 삭제 |
| PATCH | `/api/tasks/{id}` | 작업 업데이트(활성화/비활성화, 일정 변경, 백엔드/모델 고정) |
| GET | `/api/skills/{name}` | 릴레이에 포함된 스킬을 Markdown으로 반환 |
| POST | `/api/spawn` | 새 Discord 스레드를 만들고 Claude Code 세션을 비차단 방식으로 시작합니다. `auto_start: false`로 첫 사용자 답장까지 에이전트를 보류하고(답장은 [첫 게시물을 배경 정보로 덧붙여](features.md#프로그래밍-방식-세션-생성) 전달됨, 시작 여부를 묻는 카드가 표시됨) `user_id`로 요청자를 스레드에 추가하거나 `ai`(`{backend, model, effort, connection}`)으로 모든 턴의 AI를 고정합니다([백엔드](../../backends.md#choosing-the-ai-per-spawn) 참조). `parent_thread_id`가 다른 작업을 시작하지 않는 [목표 세션](../goals.md#목표와-차분히-마주하기)이면 409를 반환합니다. |
| POST | `/api/ingest` | base64 첨부 파일이 있는 인증된 외부 스폰(브라우저 확장 / webhook); 결과 조회가 구성된 경우 `result_id` 반환 |
| GET | `/api/ingest/{result_id}` | 스폰된 세션의 최종 답변 폴링(`status`/`result`/`error`/`thread_id`) |
| GET | `/api/ingest/summary` | 긴 인제스트 스레드의 누적 요약과 `marker`을 `key`로 조회해 클라이언트가 차이만 내보내도록 합니다(인제스트 토큰 필요). |
| POST | `/api/ingest/summary` | 세션에서 갱신한 누적 요약(`result_id` + `summary`)을 저장합니다. localhost 제어 영역이며 ccdb가 인제스트 행에서 `marker`를 갱신합니다. |
| DELETE | `/api/ingest/summary` | `key`의 저장된 요약을 지워 다음 인제스트에서 전체를 다시 요약합니다. |
| POST | `/api/teams/sync/plan` | 원본 스레드 미러의 누락분을 질의합니다. ID와 해시를 보내 `want_messages`/`want_attachments`/`newest_have_mid`을 받습니다(인제스트 토큰 필요). |
| POST | `/api/teams/sync/push` | 요청된 메시지를 각각 별도 파일로 첨부 파일 및 추가 전용 `chain.jsonl`과 함께 볼트 아래에 저장합니다. |
| POST | `/api/teams/sync/ignore` | 스레드의 첨부 누락 추적을 중지(`ignore: true`)하거나 재개(`ignore: false`)합니다. 무시한 파일은 `pending`/`unavailable`에서 빠지고 더 이상 요청되지 않으며 `ignored`와 README에는 계속 표시됩니다. |
| POST | `/api/teams/reply/status` | 읽기 전용이며 인제스트 토큰이 필요합니다. 화면의 메시지 기준으로 스레드 최신 답장 상태(`none`, `generating`, `ready`, `unverified`, `stale`, `posted` 또는 `failed`)와 본문, 변경 내용을 반환합니다. |
| POST | `/api/teams/reply/done` | 인제스트 토큰 필요. 사람이 답했으므로 해당 Teams 스레드에 대해 생성된 모든 답장 스레드를 콘솔의 Done처럼 닫습니다. 실행 중인 것이 있으면 409(아무것도 닫지 않음), 존재하지 않으면 404입니다. |
| POST | `/api/teams/reply/stop` | 인제스트 토큰 필요. 콘솔의 Stop처럼 해당 Teams 스레드용으로 생성한 모든 답장 스레드의 실행 중인 턴을 중지합니다. 실행 중인 것이 없으면 `stopped: []`, 존재하지 않으면 404입니다. |
| POST | `/api/mark-resume` | 다음 봇 시작 시 자동 재개를 위해 스레드 마킹 |
| GET | `/api/lounge` | 최근 AI Lounge 메시지 읽기 |
| POST | `/api/lounge` | AI Lounge에 메시지를 게시합니다(`label` 선택 사항). 200자를 초과하면 `hint` 필드를 반환합니다. |
| GET | `/api/sessions` | 모든 세션(라이브 및 저장됨)을 상태, 작업 디렉토리, 최신 라운지 메모와 함께 나열(`state=running`, `exclude_thread`, `limit`) |
| GET | `/api/slots` | 세션 슬롯 대기열. `max_slots`, 슬롯 점유 스레드(`running`), 시작 순서대로 정렬한 대기열(`waiting`) |
| GET | `/api/restart` | 재시작 예약 상태. `reserved`, `phase`(`idle` / `draining` / `restarting`), 실행 및 대기 수, `last_error` |
| POST | `/api/restart` | 재시작을 예약합니다. 대기열을 보류하고 실행 작업이 없어지면 재시작한 뒤 대기 중인 모든 작업을 다시 실행합니다(202, 이미 예약된 경우 200). |
| DELETE | `/api/restart` | 예약을 취소하고 대기열을 재개합니다. 재시작 후 이어질 예정이던 대화는 달리 진행시킬 요소가 없으면 카드를 받습니다(예약 없음 404, 이미 재시작 중 409). |
| POST | `/api/slots/{thread_id}/{action}` | 대기열 제어. 대기 스레드에 `prioritize` / `defer`, 실행 중인 스레드에 `pause` 적용(잘못된 상태 404, `nothing_waiting` 등 충돌 409, 한도 미설정 503) |
| GET | `/api/search` | 키워드로 과거 스레드 검색. 요약과 작업 디렉터리에 `LIKE` 적용, `body=1` 추가 시 로컬 Claude 기록도 grep 검색(각 결과에 `snippet`과 `source` 포함). 결과마다 Discord `deep_link` 반환(`q` 필수, `origin` 선택, `limit` 최대 50) |
| GET | `/api/threads/{thread_id}/messages` | 다른 스레드의 대화를 오래된 것부터 읽기(`limit`) |
| POST | `/api/claims` | 작업 전에 리소스 클레임 — 획득 시 201, 이미 점유된 경우 보유자와 함께 409 |
| GET | `/api/claims` | 라이브 클레임 목록(선택적 `resource` 필터) |
| DELETE | `/api/claims` | 클레임 해제(`resource`, `thread_id`, 선택적 `force=true`) |
| POST | `/api/threads/{thread}/board-snapshot` | [이 스레드에 공유된 Console 목록](../../console.md#test-menu-navigation-with-local-data)을 루프백을 통해 한 번만 가져옵니다. 필요한 API 인증 정보와 함께 스레드의 `CCDB_BOARD_KEY`를 `X-Board-Key` 헤더에 담아 보냅니다. 로컬이 아닌 요청이거나 키가 유효하지 않으면 403을, 스냅샷이 없거나 만료되었거나 이미 사용된 경우 404를 반환합니다. |
| POST | `/api/waits` | CI 실행 중 턴 종료. 검사 명령(`thread_id`, `argv`, `pending_exit_codes` 및/또는 `done_values`, 선택 사항 `interval_seconds`, `timeout_seconds`, `label`, `note`, `cwd`)을 등록하고 완료 판정, 시간 초과 또는 5회 연속 실패 시 스레드를 재개합니다. 생성 201, 같은 검사 대기 중 200, 한도 초과 429, 대기 꺼짐 503. [docs/waits.md](../../waits.md) 참조 |
| GET | `/api/waits` | 활성 대기와 마지막 검사 결과(`thread_id` 선택 사항). `status=undeliverable`는 대신 끝났지만 결과가 어떤 대화에도 전달되지 못한 대기를 `delivery_error`의 사유와 함께 표시합니다. `active` 이외의 다른 `status`는 400. [전달되지 못한 대기](../../waits.md#undeliverable-waits) 참조 |
| DELETE | `/api/waits/{id}` | 대기 취소(`thread_id` 지정 시 해당 스레드 소유인 경우만 가능) |
| POST | `/api/threads/{thread_id}/message` | 한 세션에서 다른 세션으로 메시지 릴레이(`text`, `from_thread`, `mode`, `hop`) |
| POST | `/api/threads/{thread_id}/candidate` | 스레드 종료를 제안해 완료 후보로 표시합니다(제목 앞에 `🏁` 추가, 멱등). 사람만 완료로 표시합니다. |
| POST | `/api/threads/{thread_id}/done` | `/candidate`과 동일하며 기존 프롬프트를 위해 유지합니다. |
| POST | `/api/threads/{thread_id}/complete` | **사용자의 명시적 요청이 있을 때만** 콘솔 Done과 동일하게 스레드를 닫습니다. 본문 `{"from_thread": <caller>, "user_request": "<the user's words>"}`. 호출 스레드 자신 또는 생성한 스레드(깊이 무관)를 닫을 수 있습니다. `user_request` 누락 400, 호출자의 계통 밖이면 403, 대상이 아직 실행 중이면 409 |
| POST | `/api/threads/{thread_id}/waiting` | 사람의 답변 대기로 표시합니다(제목 앞에 `❓`을 붙여 `✅`/`⚠️` 대체, 다음 사람 답변 시 제거, 멱등). |
| POST | `/api/threads/{thread_id}/review` | 사람이 검토할 결과물이 있다고 표시합니다(제목 앞에 `👀`을 붙여 다른 결과 표시 대체, 다음 사람 답변 시 제거, 멱등). |
| POST | `/api/threads/{thread_id}/action` | 사람이 채팅 밖에서 직접 수행할 작업을 기다린다고 표시합니다(제목 앞에 `📋`을 붙여 다른 결과 표시 대체, 다음 사람 답변 시 제거, 멱등). |

네 표시 엔드포인트는 `200`와 `marked` 또는 `unchanged`를 반환합니다. Discord 속도 제한으로 이름 변경을 기다릴 때는 `202`과 `queued`를 반환합니다(백그라운드에서 적용되므로 재시도하지 마세요).

```bash
# Send notification (embed format, default)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Build succeeded!", "title": "CI/CD"}'

# A notice the person must act on: a card on the Console's secretary home
curl -X POST http://localhost:8080/api/notify \
  -H "Content-Type: application/json" \
  -d '{"message": "Meeting starts in 21 minutes", "kind": "action", "key": "meeting:weekly"}'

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
  -d '{"name": "daily-standup", "prompt": "Daily standup summary", "interval_seconds": 86400}'
```

---

[할 수 있는 일](features.md) · [기능 참조](reference.md) · [시작하기](getting-started.md) · **자동화, 스케줄러 및 REST API** · [아키텍처와 프로젝트 배경](architecture.md)
