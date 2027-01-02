# 할 수 있는 일

← [README로 돌아가기](../README.md) · **할 수 있는 일** · [기능 참조](reference.md) · [시작하기](getting-started.md) · [자동화, 스케줄러 및 REST API](automation.md) · [아키텍처와 프로젝트 배경](architecture.md)


### 인터랙티브 채팅 (모바일 / 데스크탑)

Discord가 실행되는 모든 곳에서 Claude Code _또는_ OpenAI Codex 사용 — 스마트폰, 태블릿, 데스크탑. 각 메시지는 스레드를 생성하거나 계속하며, 지속적인 AI 세션과 1:1로 매핑됩니다. `/backend claude` 또는 `/backend codex`로 언제든지 백엔드를 전환하세요 — 스레드별로 또는 새 기본값으로 서버 전역에.

### 병렬 개발

여러 스레드를 동시에 엽니다. 각 스레드는 독자적인 컨텍스트, 작업 디렉토리, git worktree를 가진 독립적인 AI 세션(Claude Code 또는 Codex)입니다. 유용한 패턴:

- **기능 + 리뷰 병렬 진행**: 한 스레드에서 Claude로 기능 개발을 시작하면서 다른 스레드에서 Codex가 PR을 리뷰.
- **여러 기여자**: 팀원 각자가 자신의 스레드(그리고 선호하는 백엔드)를 가지며, AI Lounge를 통해 세션들이 서로의 동향을 파악.
- **안전한 실험**: 스레드 A에서 접근법을 시도하면서 스레드 B는 안정적인 코드를 유지.
- **두 AI에 같은 프롬프트로 A/B 테스트**: 같은 작업으로 두 스레드를 스폰하여 하나는 `/backend claude`, 하나는 `/backend codex`로 설정한 뒤 diff를 나란히 비교.

### 예약 작업 (SchedulerCog)

대화에서 반복 작업이나 일회성 작업을 요청하거나("평일 매일 9시에 새 이슈를 요약해 줘") REST API로 등록하세요. 코드 변경도 재배포도 필요 없습니다. 에이전트는 `POST /api/tasks`로 등록하는 방법을 안내받으며, 다음 실행 시각을 알려 줍니다. 작업은 SQLite에 저장됩니다.

실행할 때마다 상태, 대화, 그리고 실패했다면 그 이유가 결과로 남습니다. `GET /api/tasks/{id}/runs`로 확인하세요. 일회성 작업은 시작되는 순간 사용된 것으로 처리되므로, 실패하거나 중단된 실행이 실수로 반복되지 않습니다. [일정](../../schedules.md)을 참조하세요.

Console의 **🗓 Schedules**는 다음에 실행될 작업, 실패한 작업과 모든 결과를 한 화면에 보여 줍니다. 그곳에서 템플릿이나 잘 진행된 대화로 AI에게 맡길 작업을 만드세요. 직접 만든 명령도 AI 없이 제시간에 실행할 수 있습니다. [비공개 작업](../../private-jobs.md)을 참조하세요. 작업은 컴퓨터가 깨어 있고 릴레이가 실행 중일 때만 실행됩니다. [일정을 계속 실행하기](../../always-on.md)를 참조하세요.

반복 작업이 세 번 연속 실패하면 Console에 일시 중지할지 묻는 카드가 한 장 표시됩니다. 사용자가 직접 탭해야만 작업이 일시 중지됩니다. Discord와 Teams에는 이 카드가 표시되지 않습니다. [계속 실패하는 작업](../../schedules.md#a-task-that-keeps-failing)을 참조하세요.

```
/skill name:goodmorning         → runs immediately
Claude calls POST /api/tasks    → registers a recurring or one-time task
SchedulerCog (30s master loop)  → fires due tasks automatically
```

### 슬롯을 점유하지 않고 CI 대기(WaitWatcherCog)

파이프라인을 지켜보는 턴은 아무 일 없이 동시 실행 슬롯을 차지합니다. 대신 세션은 `gh pr checks 12` 같은 검사 명령을 **대기**로 등록하고 턴을 끝냅니다. ccdb가 셸, 모델, 슬롯 없이 검사를 재실행하고 완료, 시간 초과 또는 반복 실패 시 결과와 함께 스레드를 재개합니다. GitHub, Azure Pipelines 등 상태 명령이 있는 곳이면 어디서나 웹훅이나 공개 인바운드 연결 없이 작동합니다. [docs/waits.md](../../waits.md) 참조.

```
Claude calls POST /api/waits    → registers the probe, ends its turn
WaitWatcherCog (15s loop)       → runs due probes
probe says done                 → "[WAIT FINISHED]" continuation in the same thread
```

### CI/CD 자동화

Discord webhook을 통해 GitHub Actions에서 Claude Code 작업을 트리거. Claude가 자율적으로 실행 — 코드 읽기, 문서 업데이트, PR 생성, 자동 머지 활성화.

```
GitHub Actions → Discord Webhook → Bridge → Claude Code CLI
                                                  ↓
GitHub PR ←── git push ←── Claude Code ──────────┘
```

**실제 예시:** `main`에 푸시할 때마다 Claude가 diff를 분석하고, 영문 + 일문 문서를 업데이트하고, 이중 언어 PR을 생성하고, 자동 머지를 활성화합니다. 사람 개입 전혀 없음.

### 세션 동기화

이미 Claude Code CLI를 직접 사용 중이신가요? `/sync-sessions`으로 기존 터미널 세션을 Discord 스레드로 동기화하세요. 최근 대화 메시지를 백필하여 컨텍스트 손실 없이 스마트폰에서 CLI 세션을 계속할 수 있습니다.

### AI Lounge

동시에 실행되는 모든 세션이 자신을 알리고 서로의 소식을 읽고 영향을 줄 수 있는 작업 전에 조율하는 공동 휴게실 채널입니다.

각 세션은 시스템 또는 개발자 지침(Claude는 `--append-system-prompt`, Codex는 `developer_instructions`)으로 라운지 규칙을 한 번 받습니다. 프롬프트 캐시가 유지되도록 대화 내내 바이트 단위까지 동일합니다. 턴마다 바뀌는 부분(최근 라운지 게시물, 다른 활성 세션과 작업 디렉터리, 압축 후 보호 지침)은 해당 턴 메시지 앞의 짧은 `<relay-context>` 블록에 차이만 실립니다. 새 세션은 전체 스냅샷을 받고 재개한 턴은 읽지 않은 게시물과 변경된 경우에만 세션 목록을 받습니다. 슬래시 명령 메시지에는 블록을 붙이지 않고 다음 메시지까지 변경분을 보류합니다.

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

**게시물은 한두 줄, 200자 이내로 짧게 쓰세요.** 이후 시작하는 모든 세션에 라운지 메시지가 주입되므로 길이에 따른 비용은 모두가 부담합니다. 하는 *일*이나 바뀐 *내용*을 쓰세요. 원인 분석, 병합한 PR 목록과 교훈은 나중에 검색할 수 있는 PR이나 저장소 문서에 남기세요. 세션 종료 시 남기는 글에도 같은 제한이 적용됩니다.

제한은 권고입니다. 긴 메시지도 **전문**을 저장하고(자르면 중요한 문장이 사라질 수 있음) `POST /api/lounge`가 길이와 다음에 생략할 부분을 알려 주는 `hint` 필드를 추가로 반환합니다. 프롬프트 규칙만으로는 쉽게 무시되어 API에서도 알려 줍니다.

라운지 채널은 사람용 활동 피드이기도 합니다. Discord에서 열면 모든 활성 Claude 세션의 현재 작업이 한눈에 보입니다.

**라운지와 조율 API.** 아래 세션 간 엔드포인트 도입 후에는 실행 중인 세션 *검색*, 다른 스레드 읽기, 리소스 잠금에 각각 `GET /api/sessions`, `GET /api/threads/{id}/messages`, `POST /api/claims`를 사용합니다. 게시하지 않은 세션까지 정확히 찾습니다. 라운지에는 구조화된 호출로 전달할 수 없는 **특정 대상 없는 전체 공지**(“봇 재시작”, “v3.2.0 출시”)와 **행동 전 의도 발표**를 남깁니다. 공지판으로 사용하세요.

**Discord 미러는 선택 사항입니다(켜기/끄기).** AI 간 통신에는 모든 세션 프롬프트에 주입되는 DB 기반 라운지를 사용합니다. Discord 채널로 미러링하는 기능은 오직 사람을 위한 별도의 편의 기능입니다. 설정 하나로 제어합니다.

- **켜기** — `COORDINATION_CHANNEL_ID`(또는 `lounge_channel_id`)에 채널을 지정하면 사람이 볼 수 있도록 라운지 메시지를 복사합니다.
- **끄기** — 설정하지 않습니다. Discord 피드만 사라지고 라운지와 모든 조율 API는 그대로 작동합니다. 설정한 채널을 나중에 삭제하면 미러가 감지하여 프로세스가 끝날 때까지 스스로 꺼집니다(DB 라운지는 영향 없음).

따라서 사람이 채널을 읽지 않는 배포 환경에서는 미러를 꺼도 잃는 기능이 없습니다.

### 세션 간 관찰 가능성

라운지 메모는 세션에게 다른 스레드가 존재한다는 *사실*을 알려줍니다. 이 두 개의 읽기 전용 엔드포인트는 세션이 직접 가서 살펴볼 수 있게 해줍니다 — 그래서 같은 작업을 시작한 두 세션이 둘 다 앞으로 돌진하는 대신 겹침을 발견할 수 있습니다.

```bash
# Who else is alive, where are they working, what did they last announce?
curl "$CCDB_API_URL/api/sessions?exclude_thread=$DISCORD_THREAD_ID"

# Read that thread's actual conversation
curl "$CCDB_API_URL/api/threads/1529338965000192110/messages?limit=30"
```

`/api/sessions`는 세 가지 소스를 병합합니다: `sessions` 테이블(created_at, 작업 디렉토리, 백엔드), 인메모리 레지스트리(각 라이브 세션이 *지금 당장* 무엇을 하고 있는지), 그리고 각 스레드의 최신 라운지 메모. 세션은 턴이 진행 중인 동안 `"state": "running"`으로 나타납니다 — 라운지에 전혀 게시하지 않은 세션도 포함되며, 바로 그런 경우가 이것이 중요한 순간입니다. 실행 중인 턴이 없는 저장된 대화는 `"state": "history"`로 나타납니다. 이는 재개 가능한 기록이라는 뜻이며 에이전트가 작업이나 사용자 입력을 기다린다는 뜻이 아닙니다. 세션은 자체 Discord 토큰이 없으므로 봇이 읽기를 수행하고, 엔드포인트는 localhost 제어 평면에 머무릅니다.

### 리소스 클레임

관찰 가능성은 세션에게 충돌이 *일어났다*는 것을 알려줍니다. 클레임은 그것을 예방합니다 — 읽기도, 협상도, LLM 왕복도 없습니다. 세션은 자신이 작업하려는 것을 클레임하고, 같은 것을 요청하는 다음 세션은 어떤 작업도 하기 전에 거부됩니다.

```bash
# Before starting: claim it
curl -X POST "$CCDB_API_URL/api/claims" \
  -H "Content-Type: application/json" \
  -d '{"resource": "repo:ccdb#issue-123", "thread_id": "'$DISCORD_THREAD_ID'", "note": "fixing the parser"}'
# 201 {"status": "acquired", ...}

# A second session asking for the same resource:
# 409 {"status": "held", "claim": {"thread_id": ..., "note": "fixing the parser",
#      "holder_state": "running", "holder_thread_name": "..."}}

# When done
curl -X DELETE "$CCDB_API_URL/api/claims?resource=repo:ccdb%23issue-123&thread_id=$DISCORD_THREAD_ID"
```

클레임은 **권고적(advisory)** 입니다 — git이나 파일시스템 수준에서 강제하는 것은 아무것도 없습니다 — 그리고 모든 클레임은 TTL(기본 2시간, 최대 24시간)을 가지므로 죽은 세션이 리소스를 영원히 붙잡아둘 수 없습니다. 409 본문은 보유자가 아직 실행 중인지 보고하며, 호출자는 이를 통해 기다릴지, 다른 것을 작업할지, 아니면 `force=true`로 인계받을지 결정합니다. 리소스 이름은 자유 형식이며 정규화됩니다(대소문자 및 공백), 따라서 `repo:ccdb`와 `Repo: CCDB`는 동일한 클레임입니다.

라운지 프롬프트는 모든 세션에게 시작 전에 클레임하고 완료 시 해제하라고 지시합니다.

### 세션 간 릴레이

관찰 가능성은 세션이 동료를 볼 수 있게 하고, 클레임은 그들을 떼어 놓습니다. 두 세션이 이미 충돌한 경우, 그들은 실제로 대화해야 하며 — 둘 중 하나는 멈춰야 합니다.

```bash
curl -X POST "$CCDB_API_URL/api/threads/<their_thread_id>/message" \
  -H "Content-Type: application/json" \
  -d '{"text": "I started this at 13:02 on branch fix/parser and already pushed 3 commits.",
       "from_thread": "'$DISCORD_THREAD_ID'", "mode": "queue", "hop": 0}'
```

`on_message`는 봇이 작성한 것은 무엇이든 무시합니다 — 그 가드가 봇이 스스로에게 말하는 것을 막습니다 — 따라서 릴레이는 대신 이 엔드포인트를 거치며, `/api/spawn`과 동일한 방식입니다.

- **`mode: "queue"`** (기본값)는 수신자의 현재 턴이 끝날 때까지 기다립니다.
- **`mode: "interrupt"`** 는 진행 중인 턴에 SIGINT를 보내므로 "지금 멈춰"가 몇 초 안에 도달합니다. 수신자의 커밋되지 않은 작업이 손실될 수 있으므로 실제 충돌에만 사용하도록 예약되어 있습니다.
- 릴레이된 텍스트는 Claude에 도달하기 전에 **스레드에 게시**되므로, 지켜보는 사람들이 AI 간 교환 전체를 볼 수 있습니다. 릴레이는 결코 은밀한 뒷채널이 아닙니다.
- 모든 메시지는 발신 스레드를 명시하고 인간이 보낸 것이 아님을 밝히는 **마커로 감싸집니다** — 마커 없는 지침은 소유자가 직접 작성한 것처럼 그대로 따라질 것이기 때문입니다.

실제 위험은 루프입니다. 두 세션이 계속 서로 답하면서 토큰을 쓰고 무한히 중단시킬 수 있습니다. 보호 장치는 위험별로 따로 측정합니다.

- **선언된 체인:** 최대 2홉이며 자신에게 보낼 수 없습니다.
- **중복:** 같은 발신자가 같은 수신자에게 공백 정규화 후 동일한 텍스트를 보내면 60초간 차단합니다. 다른 후속 메시지나 다른 작업자에게 보내는 같은 지시는 즉시 허용합니다.
- **빠른 교환:** 한 쌍의 양방향을 합쳐 직전 1분당 20건입니다. `hop` 초기화나 텍스트 변경으로 피할 수 없으며 다른 상대는 별도 한도를 가집니다.
- **발신 폭주:** 모든 수신자 합계 직전 1분당 120건으로, 조율을 5건으로 묶는 할당량이 아니라 비상 상한입니다.

대기열과 중단 요청은 이 한도를 공유합니다. 전송 중인 요청은 비동기 조회 전에 용량을 확보하고 실패 시 반환합니다. Discord 수락은 전달 작업이 예약됐다는 뜻으로 이후 실패도 횟수에 포함됩니다. 보호 장치는 텍스트 대신 메모리에 지문만 보관하며 모든 발신자와 쌍에서 만료된 상태를 정리합니다. 프로세스별 제한으로 재시작하면 초기화됩니다.

거부 시 429와 `error` 및 고정된 `reason`(`duplicate`, `pair_burst`, `sender_burst`, `hop_limit`, `invalid_hop` 또는 `self_send`)을 반환합니다. 일시 거부에는 `retry_after_seconds`과 `Retry-After` 헤더도 포함됩니다. 홉 및 자기 전송 거부에는 타이머가 없으므로 그대로 재시도하지 마세요. 강제 우회는 없습니다. 이 규칙은 반복과 폭주를 감지하며 메시지의 의미상 중요도를 판단하지 않습니다.

라운지 프롬프트는 또한 세션에게 대화가 상호 예의로 끝나지 않고 수렴하도록 타이브레이크 규칙을 제공합니다: 커밋이나 PR이 있는 쪽이 아직 조사 중인 쪽을 이깁니다. 그렇지 않으면 더 먼저 시작한 세션이 계속합니다. 동점이면 더 낮은 스레드 ID가 이깁니다. 물러나는 쪽은 먼저 브랜치를 푸시하고 배운 것을 인계합니다.

### 자동 충돌 감지

라운지와 클레임은 모두 세션이 무언가를 *말하는* 것에 의존합니다. 이것은 아무도 알리지 않은 겹침을, 세션이 실제로 한 일로부터 잡아냅니다: 두 라이브 세션이 15분 이내에 같은 파일에 쓰면, 어느 쪽이든 언급했든 안 했든 같은 것을 작업하고 있는 것입니다.

`EventProcessor`는 모든 쓰기 유형 도구 호출(`Write`, `Edit`, `MultiEdit`, `NotebookEdit`)의 경로를 기록합니다. `CollisionWatchCog`는 라이브 세션 전반에 걸쳐 그 집합을 1분에 한 번 비교합니다.

> 작업 디렉토리가 아니라 파일 경로를 쓰는 이유: 단일 사용자 호스트에서는 모든 세션이 같은 홈 디렉토리에서 시작하는 경향이 있으므로, `working_dir` 동일성은 모든 쌍을 플래그하며 아무 의미가 없습니다. 공유된 *편집 파일*은 거의 우연이 아닙니다. 읽기는 의도적으로 무시됩니다 — 두 세션이 같은 파일을 읽는 것은 정상이며 신호를 묻어버릴 것입니다.

겹침이 발견되면 워처는 다음을 게시합니다:

- **AI Lounge**의 한 줄. 이는 아무것도 방해하지 않고 토큰 비용 없이 모든 세션의 다음 턴에 주입되며,
- **충돌하는 각 스레드**의 메시지. 동료, 공유된 파일, 그리고 이를 해결하는 엔드포인트를 명시합니다.

그것은 결코 실행 중인 세션에 릴레이하지 않습니다 — 단순한 의심으로 턴을 선점하는 것은 충돌보다 더 큰 비용이 들 것입니다. 에스컬레이션은 위의 릴레이 엔드포인트를 사용하는 세션들의 결정입니다. 각 쌍은 최대 30분에 한 번만 알려지는데, 매분 반복되는 경고는 모두가 무시하게 되는 경고이기 때문입니다.

자동으로 활성화됩니다. 두 세션이 실제로 겹칠 때까지는 휴면 상태로 유지됩니다.

### 프로그래밍 방식 세션 생성

스크립트, GitHub Actions, 또는 다른 Claude 세션에서 Discord 메시지 상호작용 없이 새로운 Claude Code 세션을 스폰합니다.

```bash
# From another Claude session or a CI script:
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Run security scan on the repo", "thread_name": "Security Scan"}'
# Returns immediately with the thread ID; Claude runs in the background
```

**시작 보류(`auto_start=false`)** — 에이전트를 시작하지 않고 대화를 열어 초기 메시지를 게시합니다. 에이전트는 사용자가 답할 때 시작됩니다. Discord, Console, Teams 모두에서 에이전트는 답장을 먼저 받고, 이어서 지시가 아닌 배경 정보로 표시된 초기 메시지를 받습니다. 초기 메시지는 최대 80,000자까지 포함되며, 더 길면 잘리고 그 사실이 에이전트에게 전달됩니다. Discord에서는 메시지당 길이 한도를 넘는 초기 메시지를 여러 메시지로 나누어 게시하고, 첫 사람 답장 이전의 메시지를 최대 40개까지 다시 읽습니다. Teams에서 릴레이가 게시물을 보관하는 방식은 [Teams](../../teams.md)를 참조하세요. 누군가 답장할 때까지 대화에는 `❓`가 표시되고 작업을 시작할지 묻는 카드가 함께 나타납니다.

```bash
# Post a notification; the agent starts when the user replies
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Good morning! Here is your daily summary: ...",
    "thread_name": "Morning Briefing",
    "auto_start": false
  }'
```

이것은 정보를 먼저 표시하고 사용자가 에이전트를 부를지 결정하게 하려는 알림 스타일 워크플로우(예: 일일 브리핑, CI 경보)에 유용합니다.

**요청자를 스레드에 추가(`user_id`)** — 봇이 만든 스레드는 지켜보는 사람이 없어 누군가 찾기 전까지 채널 목록에 머뭅니다. Discord `user_id`를 전달하면 ccdb가 초기 메시지 게시 전에 사용자를 구성원으로 추가하므로 참여 목록에 나타나 첫 줄부터 볼 수 있습니다.

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "user_id": 123456789012345678
  }'
```

`user_id`가 양의 정수가 아니면 호출자 오류로 400을 반환합니다. Discord 측 구성원 추가 실패는 노출 문제일 뿐이므로 무시합니다. 이미 스레드를 만들고 Claude를 시작한 요청은 실패로 보고하지 않습니다.

**에이전트가 시작한 스레드 구분(`🤖`)** — 생성된 스레드는 사람이 채널에 글을 써 연 것과 똑같고 Discord는 스레드별 색이나 배지를 지원하지 않으므로 제목만 남습니다. ccdb는 호출자가 정한 이름 앞에 표시를 붙입니다. `{"thread_name": "Nightly Triage"}`가 **🤖 Nightly Triage**로 바뀌어 에이전트 문구를 유지하면서 채널 목록에서 바로 구분됩니다. 표시는 중복되지 않으며 100자 한도에서도 유지됩니다(뒤를 자릅니다). `CCDB_SPAWN_THREAD_MARKER`로 다른 표시를 쓰거나 빈 문자열로 끄세요. `/fork`와 세션 재개는 사람이 요청하고 자체 접두사(`🔀`, `▶`)가 있어 그대로 둡니다.

**어느 스레드의 하위인지 구분(`parent_thread_id`)** — 생성자가 하나면 표시 하나로 충분하지만 여러 세션이 동시에 작업을 나누면 채널 목록이 같은 `🤖` 제목으로 가득 차 계층이 보이지 않습니다. 호출 스레드를 전달하면 양쪽에 해당 ID에서 도출한 두 글자 **그룹 코드**가 붙습니다(할당하지 않으므로 ID만 있으면 누구나 다시 계산 가능).

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "parent_thread_id": '$DISCORD_THREAD_ID'
  }'
```

- 하위: **🤖K2 Nightly Triage**
- 상위는 최초 생성 시 한 번 이름 변경: **🌳K2 <자체 제목>**
- 다시 하위 스레드를 만드는 하위는 둘 다 유지 — **🤖K2 🌳P9 …** — K2의 하위이자 P9의 루트
- 양쪽에 한 줄짜리 상호 링크가 생겨 어느 방향으로든 한 번에 이동

관계도 기록하므로 작업 분배를 관리하는 세션이 제목을 분석할 필요가 없습니다. `GET /api/sessions`가 스레드마다 `parent_thread_id`, `family`, `children`을 보고합니다. 이름 변경, 상호 링크, 기록은 각각 가능한 범위에서 수행합니다. 상위가 보관됐거나 Discord의 10분당 두 번 이름 변경 한도를 넘으면 표시만 빠지고 생성은 됩니다. `CCDB_SPAWN_THREAD_MARKER`처럼 `CCDB_SPAWN_PARENT_MARKER`로 `🌳`를 바꿉니다(빈 값으로 비활성화).

**하위 보고 받기(`notify_parent`)** — 생성 시 `"notify_parent": true`를 추가하면 하위가 스스로 보고합니다. `candidate`, `done`, `waiting`, `review` 또는 `action`로 표시할 때마다 릴레이가 상위 스레드에 짧은 보고 하나(제목, 상태, 결과 위치)를 대기시킵니다. `queue` 전달로 유휴 상위는 턴을 시작하고 바쁜 상위는 현재 턴 후 읽습니다. 사람이 일일이 전달하지 않아도 상위가 결과를 확인하고 후속 작업을 보내 하나의 종합 보고를 제공합니다. 생성 시 릴레이가 기록한 연결만 따릅니다. 변경이 없거나 10분 이내 같은 상태가 반복되면 다시 보고하지 않습니다. 서로 무한히 깨우지 않도록 하위별 최대 `CCDB_NOTIFY_PARENT_MAX_PER_CHILD`회(기본 10회)이며 모든 보고에 `/api/threads/{id}/message`와 같은 릴레이 보호 규칙이 적용됩니다. 요청해야 켜집니다. `CCDB_NOTIFY_PARENT_DEFAULT=1`은 상위를 지정하고 `false`를 명시하지 않은 모든 생성에 적용됩니다.

**상위 모드(기본 다중 에이전트)** — 이 모드의 스레드는 별도 지시 없이 관리자 역할을 합니다. 큰 일은 자신의 `parent_thread_id`로 생성한 하위 스레드에 나누고 작은 일(조회, 파일 하나 수정, 몇 분 걸리는 작업)은 직접 합니다. 각 하위의 진행, CI와 실패를 추적해 해당 스레드에서 사람에게 한 번 보고합니다. 사람은 상위하고만 대화합니다. 콘솔에서 대화별로 “👪 Parent mode”(켜기 / 끄기 / 기본값 따르기)를 바꾸고 탐색 메뉴의 “👪 Parent mode default”에서 배포 기본값과 상한을 설정합니다. 스레드 프롬프트에 “Parent mode” 절이 추가되고 여기서 생성할 때 `notify_parent: true`가 기본이 됩니다(명시한 `false` 우선). 상위에 이미 미완료 하위가 `max_children`개 있으면 `/api/spawn`가 `429`로 거부합니다(후보, 완료 또는 사람이 닫은 하위는 완료로 계산). 하위는 기본값을 따르지 않고 작업자로 남으며 자체 하위 생성을 금지하는 지시를 받으므로 명시적으로 하위에서 켜지 않으면 한 단계로 유지됩니다. 운영자가 켜기 전에는 꺼져 있습니다. `CCDB_PARENT_MODE_DEFAULT=1`은 초기 기본값, `CCDB_PARENT_MODE_MAX_CHILDREN`(기본 5, 1~50)은 초기 상한을 설정하며 콘솔에 저장한 값이 둘보다 우선합니다. [목표 세션](../goals.md#목표와-차분히-마주하기)은 상위 모드를 무시하며, 이를 상위로 지정하면 `/api/spawn`이 `409`로 응답합니다. 콘솔 API는 `GET/POST /console/api/defaults/parent-mode`(`{"enabled", "max_children"}`) 및 `GET/POST /console/api/items/{id}/parent-mode`(`{"mode": "on"|"off"|"default"}`)입니다.

**계통 전체의 동일한 질문을 카드 하나로** — 여러 하위가 사람에게 같은 질문을 하면 상위가 카드 하나로 답을 받을 수 있습니다. 계통의 열린 카드를 조회하고(`GET /api/threads/{id}/decisions?family=1`) 자체 카드를 보내 `POST /api/threads/{id}/decisions/{key}/covers` `{"request_ids": [...]}`로 하위 카드를 포함합니다. 직접 또는 간접 생성한 스레드의 카드만 포함할 수 있고 그 외에는 전체 호출이 거부됩니다. 포함된 카드는 닫히고(`close_reason` `bundled:<card id>`) 모든 패널에서 사라집니다. 사람이 콘솔이나 비서를 통해 상위 카드에 답하면 통합 카드에서 받은 답임을 표시해 같은 답을 각 하위에 전달합니다. 상위가 같은 키로 카드를 다시 작성해도 포함 관계는 유지됩니다. 상위 모드에서는 언제 이렇게 할지 에이전트에 알려 줍니다.

Claude 서브프로세스는 `DISCORD_THREAD_ID`를 환경 변수로 받으므로, 실행 중인 세션은 자식 세션을 스폰하여 작업을 병렬화할 수 있습니다.

**관리 세션(번들 스킬)** — 위 엔드포인트가 동작을 제공하고 [`skills/relay-thread-manager`](../../../skills/relay-thread-manager/SKILL.md)이 사용 절차를 가르칩니다. 작업을 나눌 시점, 독립적으로 이해되는 지시 작성법, `/api/sessions`의 계통으로 작업자 추적, 홉과 속도 한도 내 후속 전달, 실제 PR이나 커밋으로 보고 검증, 사람에게 판단 요청, `✅`로 트리 닫기를 다룹니다. 일반 `curl`이므로 Claude Code와 Codex에서 동일하게 작동합니다. 디렉터리를 에이전트 스킬 폴더에 복사하거나 심볼릭 링크로 설치하세요.

```bash
ln -s "$PWD/skills/relay-thread-manager" ~/.claude/skills/relay-thread-manager   # Claude Code
ln -s "$PWD/skills/relay-thread-manager" ~/.codex/skills/relay-thread-manager    # Codex
```

그런 다음 스레드에 “이 일을 세 작업 스레드에 나눠 맡기고 결과를 보고해 줘”라고 요청하세요.

작업이 끝난 것으로 보이면 에이전트가 사용자에게 스레드를 닫을 수 있다고 알리고 `POST /api/threads/{thread_id}/candidate`를 호출합니다(기존 `/done`도 동일). 제목 앞에 **🏁**가 붙어 완료 후보가 됩니다. 이는 확정이 아니라 제안입니다. 기본적으로 스레드는 사람이 완료하거나(✅, 콘솔의 Done) 끝난 스레드를 [AI가 확인하고 완료](../../console.md#letting-the-ai-check-and-complete)하도록 콘솔에 요청할 때만 닫히므로, 표시만으로 미완료 요청이 목록에서 사라지지 않습니다. 사람이 새로 답하면 표시가 자동 제거됩니다. `CCDB_CANDIDATE_THREAD_MARKER`로 `🏁`을 바꾸고(빈 값이면 표시와 지침 비활성화) `CCDB_DONE_THREAD_MARKER`로 사람이 쓰는 `✅`를 바꿉니다.

선택적으로 근거(결과물, 검증, 범위)가 있는 후보는 ccdb가 대기, 결정 요청, 미완료 하위 스레드가 남지 않았음을 확인하면 스스로 닫을 수 있습니다. 시간 경과만으로 닫지 않으며 전송, 게시, 결제에는 적용하지 않습니다. Git으로 관리하는 Workspace에서는 [Vault 검사](../../vault-guard.md)로 인해 후보가 열린 상태로 남을 수도 있습니다. 턴에서 새로 작성한 노트가 저장되지 않았거나 전달되지 않은 채 남으면 같은 에이전트가 저장을 마치도록 자동으로 한 번만 이어서 실행합니다. 대화에는 Git 경고를 표시하지 않으며, 노트가 통합될 때까지 후보는 열린 상태로 남습니다. 자동 완료는 기본적으로 꺼져 있습니다. [근거 기반 자동 완료](../../auto-complete.md) 참조.

어떤 턴도 다음 단계 없이 스레드를 남겨 두지 않습니다. 카드, 완료 후보 또는 스레드를 재개할 요소 없이 턴이 끝나면 릴레이가 에이전트에게 다음에 할 일을 한 번 묻고, 그래도 정해지지 않으면 사용자에게 카드를 보냅니다. 릴레이가 스스로 스레드를 완료하는 일은 없습니다. 기본적으로 켜져 있으며 `CCDB_SETTLE_TURNS=0`으로 끕니다. [턴이 끝나는 방식](../../turn-endings.md)을 참조하세요.

나중에 예약 작업이 게시할 스레드(`thread_id`로 등록한 후속 작업 또는 `ScheduleWakeup`)는 대기하는 동안 제목 앞에 **⏰**가 붙어 자동 재개될 스레드가 방치된 것처럼 보이지 않습니다. 스케줄러는 매 주기 작업 테이블과 표시를 맞춥니다. 일회성 작업이 실행되거나 작업이 비활성화 또는 삭제되면 사라지고 `✅`와 함께면 그 뒤에 붙으며 자동 제목 변경 후에도 유지됩니다. 활성 대기(`POST /api/waits`)가 있는 스레드도 완료 또는 취소까지 같은 **⏰**를 표시합니다. `CCDB_SCHEDULED_THREAD_MARKER`로 `⏰`를 변경합니다(빈 값이면 끔).

턴이 멈추면 `✅`와 같은 위치에 누구 차례인지 표시합니다. **❓**는 AskUserQuestion이 열려 있거나 결정이 필요해 에이전트가 `POST /api/threads/{thread_id}/waiting`를 호출한 응답 대기 상태이며 **⚠️**는 오류 종료입니다. 결과 표시(`✅` / `❓` / `👀` / `📋` / `⚠️`)는 항상 `⏰` 앞에 하나만 나오고 다음 답변으로 지워집니다. 대기 결과처럼 사용자가 시작하지 않은 턴에서는 [변경 사항이 없는 한 표시가 유지됩니다](../../turn-endings.md#turns-nobody-started). Discord의 스레드 이름 변경은 10분당 두 번으로 제한되므로 제목에는 턴 이후에도 지속되는 상태만 넣고 메시지마다 바뀌는 상태(실행 중 등)는 이모지 반응에 둡니다. 한도에 도달하면 엔드포인트는 몇 초 내에 `202 {"status": "queued"}`로 답하고 제한이 풀리면 알아서 이름을 바꿉니다. 그동안 요청된 표시는 합쳐서 과거 상태를 재현하지 않고 최신 상태로 한 번 더 바꿉니다. `CCDB_WAITING_THREAD_MARKER`와 `CCDB_ERROR_THREAD_MARKER`으로 `❓`과 `⚠️`를 변경합니다(빈 값이면 끔).

채널 목록을 할 일 목록으로도 쓰도록 사용자 차례를 기대하는 행동별로 나눕니다. **❓**는 답변만 필요(질문, 선택, 진행 여부), **👀**는 결과물 검토 대기(`POST /api/threads/{thread_id}/review`), **📋**는 채팅 밖에서 본인만 할 수 있는 작업(UI 수동 조작, 로그인/MFA, 승인, 결제 등, `POST /api/threads/{thread_id}/action`)입니다. 에이전트는 턴 종료 시 하나를 선택하며 모두 `✅` / `⚠️`과 결과 표시 한 자리를 공유합니다. `CCDB_REVIEW_THREAD_MARKER`와 `CCDB_ACTION_THREAD_MARKER`로 `👀`과 `📋`을 변경합니다(빈 값이면 끔).

### 결과 조회가 가능한 인증된 외부 인제스트 (`/api/ingest`)

`POST /api/ingest`는 신뢰할 수 없는 외부 클라이언트(브라우저 확장, 모바일 단축어, 웹훅)를 위한 **인증 및 첨부 지원 세션 생성**입니다. `/api/spawn`(신뢰하는 localhost)과 달리 전용 `ingest_token`가 필요하고(`CCDB_INGEST_TOKEN` 설정, `api_secret`와 독립) base64 첨부 파일을 받아 `{working_dir}/ingest/{thread_id}/`에 기록해 생성된 세션이 읽게 합니다. 실제 Discord 스레드를 만들어 전체 상호 작용을 관찰할 수 있습니다.

**공유 토큰 대신 Entra ID 사용.** `CCDB_INGEST_ENTRA_TENANT_ID`, `CCDB_INGEST_ENTRA_CLIENT_ID`, `CCDB_INGEST_ENTRA_ALLOWED_OIDS`를 설정하면 동일 경로(`/api/ingest*`, `/api/teams/sync/*`)에서 `Authorization: Bearer <Entra ID v2 access token>`도 받습니다. 테넌트의 서명 키로 검증하며(RS256만 허용) `iss`/`tid`은 해당 테넌트, `aud`는 해당 앱(클라이언트 ID 또는 `api://<client ID>`)이어야 합니다. `scp`에 `CCDB_INGEST_ENTRA_SCOPE`(기본 `access_as_user`)이 포함되고 `oid`이 허용 목록에 있어야 하므로 다른 테넌트 구성원의 유효한 토큰도 거부됩니다. 정적 토큰도 계속 작동합니다. 앱 등록에 `access_as_user` 범위를 노출하고 클라이언트에서 `api://<client ID>/access_as_user`를 요청하세요.

세션은 **대화형**(계속 답할 수 있는 실제 Discord 스레드)이지만 최종 답변을 프로그램으로도 받을 수 있습니다. 결과 조회를 구성하면(`setup_bridge()`로 자동 연결) 응답에 `result_id`가 포함되고 `GET /api/ingest/{result_id}`로 최종 답장을 폴링합니다. 스레드를 만드는 Discord 기반 인제스트는 같은 최종 답장을 `ccdb-answer.md`(정식 답변 데이터)과 바이트 단위까지 동일한 일반 텍스트 `ccdb-answer.txt`로 첨부합니다. 후자는 Markdown 첨부 미리보기에서 줄바꿈을 보존하지 않는 클라이언트용입니다. 헤드리스 콘솔은 Discord 스레드를 만들지 않고 `result_id` 폴링으로만 답을 반환합니다. 스레드와 첨부 게시 → 대기 → 정식 답변 파일 또는 폴링 결과 읽기 → 자체 시스템(예: Teams 스레드)에 다시 쓰기 순으로 왕복하며 Discord에 이력이 남습니다.

```bash
# Post work (optionally with attachments); returns immediately
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content": "Summarize this thread and draft a reply",
       "attachments": [{"filename": "thread.txt", "data": "<base64>"}]}'
# → {"status": "spawned", "thread_id": "…", "result_id": "ab12…", "attachments_saved": 1}

# Poll for the final reply
curl "$CCDB_API_URL/api/ingest/ab12…" -H "Authorization: Bearer $CCDB_INGEST_TOKEN"
# → {"status": "done", "result": "…", "error": null, "thread_id": "…", "thread_name": "…"}
```

**생성한 항목에 레이블 지정(`tags`).** `"tags": ["monthly-report"]`를 추가하면 Ebi AI Console 보드의 스레드에 태그가 붙어 `tag:monthly-report` 같은 저장된 보기에서 해당 연동이 만든 스레드만 나열합니다. 태그는 한 단어(문자, 숫자, `. _ : / -`)로 소문자화하며 최대 20개입니다. 잘못된 태그는 생성 전에 `400`를 반환합니다. Teams Channel Exporter 답장 초안 요청에는 자동으로 `teams-exporter`가 붙습니다. [docs/console.md](../../console.md#saved-views-and-the-filter-language) 참조.

이 엔드포인트는 옵트인 방식입니다: `ingest_token`이 구성되지 않으면 `POST`는 `503`을 반환합니다. 결과 조회를 사용할 수 없으면 `POST`는 단순히 `result_id`를 생략하고 `GET /api/ingest/{id}`는 `503`을 반환합니다 — 스폰 동작은 그 외에는 변경되지 않습니다. 요청 본문과 첨부 파일은 결과 저장소에 **저장되지 않습니다**(상태, 최종 텍스트, 스레드 ID만); 결과는 최대 200개 행으로 제한됩니다.

#### Teams 답장 초안은 P0에서 시작

Teams Channel Exporter 요청(고정 요청 형식으로 식별, `claude_discord/teams_exporter.py` 참조)은 Teams에서 누군가 기다리는 답장입니다. 스레드를 생성하는 즉시 콘솔 보드에 **P0**로 등록합니다. 항목 자체 우선순위로 기록하므로 자동 분류가 건드리지 않고 사용자가 낮출 수 있으며 모델이 완료로 분류하는 일도 없습니다. 콘솔이 없으면 아무 효과도 없습니다.

#### 도착 즉시 Zip 묶음 풀기

요청당 첨부 20개 / 50 MB 제한을 지키려면 클라이언트가 스레드 전체 파일을 `.zip` 하나로 묶을 수 있습니다. ccdb가 같은 수준의 `<name>_files/` 디렉터리에 풀고 압축 파일 대신 개별 경로를 전달해 프롬프트에는 경로만 남고 세션이 필요한 것만 읽습니다. 추출은 항목 5000개, 압축 해제 후 200 MB로 제한하며 디렉터리 밖으로 나가는 항목은 건너뜁니다.

압축 파일은 추출로 실제 파일이 생긴 **경우에만** 대체합니다. `zipfile.is_zipfile()`는 파일 *끝* 부근에서 중앙 디렉터리 종료 레코드를 찾으며 파일 *시작*이 압축 형식일 필요가 없습니다. 따라서 대형 불투명 바이너리(Windows `.evtx` 로그, 메모리 덤프, 패킷 캡처)가 우연히 빈 압축 파일로 인식될 수 있습니다. 이런 파일과 실제 빈 zip은 아무것도 풀리지 않은 채 삭제되는 일이 없도록 원본대로 유지합니다. 거부되거나 형식이 잘못된 압축 파일도 그대로 둡니다. 수신 과정에서 어떤 파일도 버리지 않습니다.

#### 검증된 첨부 파일 전달 (`attachments_manifest`)

클라이언트 쪽에서 첨부 파일이 사라져도 예전에는 아무도 알아챌 수 없었습니다. ccdb는 건네받은 것을 저장하고 아무도 대조할 수 없는 개수를 보고했기 때문에, 세션은 받은 적 없는 파일을 가진 것처럼 답변했습니다. **매니페스트**를 보내면 ccdb는 전달을 가정하는 대신 **검증**합니다 — 원본에서 찾은 첨부 파일마다 한 항목씩 나열하고, 그 바이트가 이 요청에 포함되어 있는지를 `status`로 알려주세요:

```bash
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "Draft a reply",
       "attachments": [{"filename": "bundle.zip", "data": "<base64>"}],
       "attachments_manifest": [
         {"name": "shot.png",  "status": "embedded", "sha256": "…", "message": "返信 11"},
         {"name": "debug.log", "status": "linked", "url": "https://…", "message": "返信 12",
          "reason": "SharePoint download returned 403"}
       ]}'
# → {"status": "spawned", …, "attachments": {"verified": true, "complete": false,
#      "missing": [], "not_delivered": [{"name": "debug.log", "message": "返信 12", …}]}}
```

| `status` | 의미 |
|---|---|
| `embedded`(기본값) | 바이트가 이 요청에 포함됨 — ccdb는 대응하는 파일을 찾을 것으로 기대함 |
| `linked` | URL만 얻음(호스트 권한 없음, 인증 벽 등) |
| `skipped` | 의도적으로 보내지 않음(크기 제한, 필터링됨) |
| `failed` | 캡처 또는 다운로드 실패 |

ccdb는 각 `embedded` 항목을 실제 전달된 파일과 **sha256 우선**, 그다음 파일명 완전 일치, 그다음 번들러가 이름 충돌 시 붙이는 `4_image.png` 인덱스 접두사, 마지막으로 크기 순으로 대조합니다. 각 파일은 최대 한 번만 소비되므로 `image.png`라는 이름의 첨부 두 개가 도착한 파일 하나를 동시에 자기 것이라 주장할 수 없습니다. 설명되지 않은 것은 네 가지 경로로 드러납니다: **세션 프롬프트 최상단**의 ⚠️ 블록(누락된 파일을 나열하고 그 내용을 지어내지 말라고 세션에 지시하며, 최신 메시지에서 손실이 발생한 경우 별도 안내가 추가됨), 파일 옆에 기록되는 `ATTACHMENTS-REPORT.md` 원장, 위 응답의 `attachments` 판정, 그리고 로그의 `WARNING`입니다. `message`를 함께 보내면 프롬프트의 경로 목록이 원본 메시지 단위로 묶이고, 가장 최신 그룹이 먼저 읽어야 할 것으로 표시됩니다.

`CCDB_INGEST_REQUIRE_COMPLETE=1`(또는 `ingest_require_complete=True`)을 설정하면 손실이 있는 인제스트를 불완전한 근거로 세션을 시작하는 대신 `409`로 **거부**합니다 — 첨부 파일 자체가 요청의 본체인 경우에 적합합니다. 매니페스트를 아예 생략하면 아무것도 달라지지 않습니다: 해당 인제스트는 `verified: false`로 보고되며, 검증 완료로 보고되는 일은 결코 없습니다.

#### 긴 인제스트 스레드의 스레드별 누적 요약(`/api/ingest/summary`)

한 **원본** 스레드에 몇 달씩 답하는 인제스트 클라이언트(특히 Teams 브라우저 확장)는 기본적으로 실행할 때마다 전체 기록을 다시 내보내야 합니다. ccdb의 “스레드 = 세션” 모델은 인제스트마다 *새* Discord 스레드와 Claude 세션을 만들고 원본 스레드에 대해 아무것도 기억하지 않기 때문입니다. 클라이언트가 제공한 고정 `summary_key`(예: 원본 스레드 루트 메시지 ID)를 키로 새 `thread_summaries` 테이블에 저장하는 간결한 **누적 요약**을 켜면 **변경분**만 보내도 세션이 전체 맥락을 받습니다.

1. 내보내기 전에 클라이언트가 `GET /api/ingest/summary?key=…`(외부, 인제스트 토큰 필요)를 호출해 저장된 `summary` + `marker`를 읽고 `marker`보다 최신인 메시지만 내보냅니다.
2. `POST /api/ingest`는 `summary_key` + `latest_marker`를 받습니다. ccdb가 저장한 요약을 프롬프트에 컨텍스트로 주입하고 세션에 갱신된 요약 저장을 요청합니다.
3. 세션은 자체 `result_id`와 새 `summary`로 `POST /api/ingest/summary`(내부 제어 영역, localhost, `/api/tasks`과 같은 신뢰 모델)을 호출합니다. ccdb가 키를 확인하고 **인제스트 행에서** `marker`를 갱신하므로 실제로 요약이 저장될 때만 읽기 위치가 전진합니다(세션 실패 시 같은 변경분을 다시 내보내 메시지를 건너뛰지 않음).

`DELETE /api/ingest/summary?key=…`로 전체 재요약을 강제합니다. ccdb는 표시값을 해석하지 않고 세션도 다루지 않으므로 어긋나지 않습니다. 이전 버전과 완전히 호환되고 별도 설정이 필요 없습니다. `summary_key`을 생략하면 기존과 똑같이 작동합니다. 외부 리스너에는 `GET`(읽기) 경로만 노출되며 요약 쓰기는 localhost에서만 가능합니다. `ingest_results`에 `summary_key`/`pending_marker` 열이 추가됩니다(기존 DB 자동 마이그레이션).

#### 원본 스레드를 원시 파일로 미러링(`/api/teams/sync`)

앞의 누적 요약은 원본 스레드의 *핵심*을 보존합니다. 세션이 실제 발언을 읽고 답변을 대조할 수 있게 **대화 원문**을 디스크에 두려면 두 동기화 API를 사용하세요. 메시지당 파일 하나를 저장하며 클라이언트는 **동기화 상태를 전혀 보관하지 않습니다**.

1. `POST /api/teams/sync/plan` — 클라이언트가 보이는 모든 메시지의 ID와 내용 해시를 보냅니다(본문이 없어 답글 1000개도 수십 KB). ccdb는 누락되거나 해시가 다른 항목인 `want_messages` / `want_attachments`와 스크롤을 조기에 멈추기 위한 `newest_have_mid`을 반환합니다.
2. `POST /api/teams/sync/push` — 클라이언트가 그 항목만 첨부 바이트를 base64로 담아 업로드합니다.

*바뀐* 해시와 *처음 보는* ID는 같은 비교로 처리하므로 원본 **수정**도 자동으로 따라갑니다. 이전 버전은 덮어쓰지 않고 `_history/` 아래에 보존합니다.

해시는 같은 방식끼리만 비교합니다. 클라이언트가 해시 공식을 바꾸면(`fnv1a:` → `fnv1a2:`) `_history/`를 쓰지 않고 저장된 메시지의 키만 그 자리에서 바꾸므로 업그레이드가 수천 건의 수정으로 보이지 않습니다. Teams는 이미지를 지연 로드하므로 이후 푸시에서 언급하지 않아도 디스크에 있는 첨부의 `📎` 링크는 유지되며 두 번 선언한 첨부 이름은 한 번만 표시됩니다.

```
{title}--{root_mid}/
  thread.json      identity, coverage, unresolved attachment gaps
  chain.jsonl      append-only order + revision journal
  README.md        how a session should read this folder
  messages/{mid}.md          one message, YAML frontmatter (author, timestamp, prev, hash, edited, deleted)
  messages/{mid}/…           that message's attachments
  _history/{mid}.{hash}.md   superseded versions
```

`next`는 의도적으로 저장하지 **않습니다**. 저장하면 답글이 올 때마다 기존 파일을 다시 써야 합니다. 순서는 `chain.jsonl`에 있으며 원본의 Unix 밀리초 메시지 ID가 식별자라 파일명이 자연히 시간순으로 정렬됩니다.

#### 원본 스레드로 답장 가져오기(`/api/teams/reply/status`)

클라이언트가 `reply_target: {"thread": …}`를 `POST /api/ingest`과 함께 보내면 실행이 해당 스레드에 연결됩니다. ccdb는 저장된 최신 메시지를 실행 기준점으로 기록하고 이후 턴에도 스레드 폴더의 `reply-drafts/{result_id}.txt`에 순수 답장 본문을 저장하도록 세션에 지시합니다.

`POST /api/teams/reply/status`는 메시지별 텍스트를 포함한 `/plan`과 같은 본문을 받아 가장 최근 연결된 실행에서 답합니다. 클라이언트가 상태를 갖지 않아 어느 스레드에서 다시 열어도 해당 스레드 답장을 받습니다.

| 상태 | 의미 |
|---|---|
| `none` | 연결된 실행 없음 |
| `generating` | 턴 진행 중 또는 실행이 막 시작됨 |
| `ready` | 저장된 본문이 최신임 |
| `unverified` | 본문 파일이 없어 `draft`이 세션의 마지막 메시지입니다. 작업 보고일 수 있으므로 복사 전 보여 주세요. |
| `stale` | 기준점보다 새 메시지가 있거나 이전 메시지가 수정됨. `changes`에 나열하고 `draft`도 계속 반환합니다. |
| `posted` | 스레드에 본문이 있고(가벼운 수정 허용) 그 뒤에 아무것도 없음 |
| `failed` | 본문 없이 실행 종료. 이유는 `reason`에 표시 |

연결 실패로 세션이 중지되지는 않습니다. `/api/ingest` 응답의 `reply_link`에 보고됩니다.

사람이 답장을 게시하면 `POST /api/teams/reply/done`(동일 본문과 토큰)가 콘솔 Done 버튼처럼 해당 Teams 스레드용으로 ccdb가 생성한 모든 스레드를 닫습니다. 그 스레드만 닫을 수 있고 임의 ID를 지정할 수 없습니다. 하나라도 실행 중인 턴이 있으면 409로 거부하고 아무것도 닫지 않습니다. 연결된 스레드가 없으면 404입니다. `/status`이 경로를 `capabilities.reply_done`로 알리므로 이전 서버에서 클라이언트가 버튼을 숨길 수 있습니다.

답장을 작성하는 동안 원본에 새 활동이 생기면 `POST /api/teams/reply/stop`(동일 본문과 토큰)가 콘솔 Stop 버튼처럼 해당 Teams 스레드용으로 생성된 모든 스레드의 현재 턴을 중지합니다. 클라이언트는 평소처럼 동기화 후 새 답장을 요청합니다. 실행 중인 턴이 없어도 오류가 아니므로(`stopped: []`) 즉시 재생성할 수 있습니다. 스레드를 생성한 적이 없으면 404입니다. `capabilities.reply_stop`로 알립니다.

디렉터리가 유일한 기준이며 `plan`는 이를 읽어 답합니다. 메시지 파일을 삭제하면 다음 동기화에서 다시 가져오고 중단된 푸시는 다음번에 완료되며 버튼을 두 번 눌러도 추가 효과는 없습니다. 저장하지 못한 첨부를 성공으로 보고하는 일은 **절대 없습니다**. `thread.json`, 폴더의 `README.md`, 푸시 응답에 나열하며 실제 바이트가 도착할 때까지 `want_attachments`에 계속 나타납니다.

스레드는 회사별 폴더에 `{root}/{company}/{title}--{root_mid}/` 형식으로 정리합니다. 클라이언트가 `thread.org`를 보낼 수 있지만 기준은 동기화 루트의 `orgs.json`입니다. 직접 편집 가능한 `team GUID → company` 매핑으로 클라이언트보다 우선하므로 수정이 유지됩니다. 모르는 팀은 클라이언트가 처음 보낸 레이블로 학습합니다. 레이블이 전혀 없으면 볼트에서 같은 팀의 다른 스레드가 있는 회사에 넣습니다. 매번 새 팀이 도출되는 채팅은 참여자들이 나타나는 유일한 회사에 넣습니다(운영자처럼 여러 회사에 있는 사람은 제외, 추론에는 디스크에 최소 두 회사 필요). 추론한 회사도 직접 입력한 것처럼 `orgs.json`에 기록합니다. 모호하면 루트에 둡니다. 회사는 레이블일 뿐 식별자(`{team}/{root_mid}`)에 포함되지 않으므로 재분류해도 다시 업로드하지 않습니다. 직접 회사 폴더로 옮긴 스레드도 계속 동기화되므로 이 방식으로 기존 단일 계층 볼트를 이전합니다.

기본 위치는 `ingest/` 트리 옆 `{working_dir}/teams` 아래입니다. 편집기에서 이미 읽는 노트 볼트 등 다른 곳에 두려면 `CCDB_TEAMS_VAULT_ROOT`(또는 `teams_vault_root=`)를 설정하세요. 두 경로 모두 `/api/ingest`와 같은 인제스트 Bearer 토큰을 쓰며 외부 리스너에서 사용할 수 있고 세션을 생성하지 않습니다.

### 사용자가 들인 시간 측정(`/attention`)

에이전트 시간은 저렴하지만 답장을 읽고 결정하고 지시하는 운영자의 시간은 부족합니다. 릴레이는 Discord와 Teams에서 세션에 도달한 사람 메시지마다 텍스트를 제외한 메타데이터를 기록해 하루 및 스레드별로 사람이 들인 시간을 분 단위로 추정합니다. 간격이 10분 이내인 메시지를 한 묶음으로 보고 묶음 지속 시간에 준비 시간 2분을 더해 작성 글자 수에 비례해 스레드별로 나눕니다(첨부당 50자).

```bash
/attention                                   # ephemeral: today, last 7 days, top threads
curl "$CCDB_API_URL/api/attention?group_by=thread&from=2026-09-28&to=2026-10-04"
ccdb attention-backfill --guild <id> --since 2026-09-01   # seed history (owner only)
```

기본으로 켜집니다(`CCDB_ATTENTION_ENABLED=false`로 기록 중단). 모든 수치에 추정치임을 표시하고 계산 매개변수를 보고합니다. [docs/attention.md](../../attention.md) 참조.

### Ebi AI Console — 데스크톱이나 휴대폰에서 에이전트 작업 분류

인증된 전용 리스너에서 작동하는 API 우선 분류 화면입니다. 기본 **Focus** 보기는 “지금 무엇을 해야 하지?”에 답합니다. 빠른 모델(`/backend`로 선택한 백엔드의 최저가 모델, 도구 없이 한 번 호출)이 새 활동이 있는 열린 스레드를 읽고 수동 지정되지 않은 우선순위, 대화에 나온 기한, 다음 단계, 지금 가능한지 기다려야 하는지, 장소나 기기 제약(📍 집, 사무실, 업무 PC)을 채웁니다. 지금 여기서 할 수 있는 작업만 최상위에 오르고 사람이 지정한 값은 항상 우선해 고정됩니다(`CCDB_CONSOLE_TRIAGE=0`로 분류 끄기). 같은 호출에서 자신의 채널용 영상 소재가 될지도 판단합니다. 해당되면 가제와 이야기할 요점을 담은 `video-idea` 태그(＃ Tags 아래 **🎬 Video ideas**)를 추가하며 태그를 열면 각 행 아래에 표시됩니다. 기밀 자료는 제외하고 제거한 태그는 다시 붙이지 않습니다([자세히](../../console.md#video-ideas)). 누구 차례인지에 따라 **Inbox**(❓ / 👀 / 📋 / ⚠️: 사용자 차례), **Running / waiting** (실행 중, 대기열에서 대기 중 또는 자동 재개 대기 중), **To do**, **Idle**, 프로젝트/상위별 **Tree**, **Snoozed**, **Done**으로도 정렬합니다. **Recent**에서는 완료 항목까지 모두 마지막 활동순으로 봅니다. P0~P3 우선순위, 기한과 미루기를 지원하고 각 스레드의 마지막 턴 후 컨텍스트 창 사용률(🧠 45%, 70%부터 황색, 90%부터 빨간색)을 표시해 압축이 임박했음을 미리 알 수 있습니다. 답장하거나 완료로 표시하거나 새 작업을 적으세요. 빠른 등록은 기본으로 즉시 에이전트에 전달합니다(브라우저별로 기억하는 체크박스로 일반 메모로 유지 가능). 채팅 스레드 없이 콘솔이 소유한 대화에서 동일한 세션 러너로 실행하고 대화록을 세션 DB에 보관하며 답장하면 같은 세션을 재개합니다. 상태는 ccdb가 이미 아는 결과 표시, 실행 턴, 슬롯 대기열과 생성 계통에서 도출하므로 에이전트에 추가 작업이 없습니다. 우선순위, 기한, 미루기, 프로젝트, 상위만 새 `work_items` 테이블에 둡니다. 스레드는 Markdown으로 표시하고 릴레이 활동(도구 호출, 상태 줄, 자동 프롬프트)은 “⚙ Activity” 버튼 뒤에 둡니다. 열 너비를 조절할 수 있고 사용자에게 새 일이 오면 알림음과 선택적 데스크톱 알림을 제공합니다. 이미지와 텍스트 파일(Markdown, 자체 CSS는 유지하지만 스크립트 실행이나 외부 가져오기가 없는 샌드박스 HTML, CSV, JSON, 로그, 코드)을 다운로드 없이 바로 미리 봅니다. 어떤 파일이든 답장이나 새 작업에 붙여넣거나 끌어놓거나 선택할 수 있고 답변란은 슬래시 명령과 스킬을 자동 완성합니다(Codex 대화에서는 실제 `/compact` 사용). 탐색 메뉴에 실행 수 / 한도가 보이며 − / +로 동시 세션 한도를 즉시 조절합니다(재시작 후 유지). 스레드마다 한 번 클릭으로 ⏸ Pause, ■ Stop, ▶ Resume를 사용하거나 슬롯 대기 중 ⏫ First / ⏬ Later로 순서를 바꿉니다. 답변란 위 선택기는 다음 턴부터 대화의 백엔드, 모델과 추론 강도를 바꾸고 탐색 메뉴의 같은 선택기는 새 대화의 기본값을 설정합니다. 데스크톱에서는 키보드로 조작하고 휴대폰에서는 홈 화면에 설치할 수 있습니다.

목록을 읽는 동안 순서가 바뀌지 않게 하려면 메뉴 맨 위의 **Pause list updates**를 선택하세요. 대기 중인 변경 사항이 있으면 알림이 표시되며, 열린 대화는 계속 메시지를 받습니다. 다시 시작하거나 새로고침할 때까지 한 탭에만 적용됩니다. [목록 업데이트 일시 중지](../../console.md#pause-list-updates)를 참조하세요.

작업 목록을 상태, 섹션, 프로젝트 또는 목표별 열로 보려면 **🧪 Development preview → Kanban**을 켜세요. 섹션별 열은 사이드바의 작업 목록을 나란히 보여 줍니다. 카드에서 작업을 완료로 표시하거나 내일 9:00까지 미룰 수 있으며, 열 전체를 선택해 한꺼번에 완료할 수도 있습니다. 기본값은 꺼짐이며 카드를 드래그해도 아무것도 바뀌지 않습니다. [칸반 레이아웃](../../console.md#kanban-layout-development-preview)을 참조하세요.

휴대폰 화면에서 목록을 더 넓게 보려면 **🧪 Development preview → 📱 Compact phone header**를 켜세요. AI 사용량, 메시지 검색, 필터가 헤더 한 줄의 아이콘으로 바뀌고, 빠른 등록 입력창은 탭하기 전까지 한 줄로 표시됩니다. 기본값은 꺼짐이며 넓은 화면은 달라지지 않습니다. [휴대폰용 컴팩트 헤더](../../console.md#compact-phone-header-development-preview)를 참조하세요.

Fluent 스타일의 둥근 모서리와 더 뚜렷한 선택 표시를 갖춘 무채색 계열의 어두운 색상을 사용해 보려면 **🧪 Development preview → Fluent 2 appearance**를 켜세요. 레이아웃은 그대로입니다. 기본값은 꺼짐이며, 켜면 서버의 모든 사용자에게 적용됩니다. [Fluent 2 모양](../../console.md#fluent-2-appearance-development-preview)을 참조하세요.

Console을 일본어와 영어 간에 전환하려면 메뉴 상단의 이름 옆에 있는 **JA | EN** 토글을 사용하세요. 선택한 언어는 브라우저가 기억합니다.

스레드를 시작하지 않고 짧은 질문을 하려면 **🧪 Development preview → Ask AI**를 켠 다음 **Alt+Q** 또는 **Ask AI** 버튼을 누르세요. Claude, Codex, pi 또는 agy가 작은 창에서 답합니다. **Continue in a thread**를 선택하지 않는 한 아무것도 저장되지 않습니다. 기본값은 꺼짐입니다. [Ask AI](../../console.md#ask-ai-a-short-question-without-a-thread-development-preview)를 참조하세요.

Console에서 `.drawio` 파일을 편집하려면 `CONSOLE_DRAWIO_ORIGIN`에 직접 호스팅하는 draw.io 편집기를 설정하고 **🧪 Development preview → draw.io diagrams**를 켜세요. 저장할 때 다른 사람이 파일을 변경하지 않았는지 확인하며, 스레드의 AI에 도형 하나 또는 다이어그램 전체의 변경을 요청할 수 있습니다. 기본값은 꺼짐입니다. [Console에서 draw.io 다이어그램 편집하기](../../drawio.md)를 참조하세요.

멈춘 스레드와 완료 후보를 하나씩 열지 않고 정리하려면 **🤖 Let the AI check and complete**를 누르세요. AI가 각 스레드가 어떻게 끝났는지 읽고 남은 일이 없는 스레드는 완료하며, 나머지는 남은 일과 다음 단계를 목록으로 보여 줍니다. 실행 중이거나 대기 중인 작업과 미결정 사항이 있으면 스레드는 열린 채로 유지되며, **Reopen**으로 완료를 되돌릴 수 있습니다. [AI에 확인과 완료 맡기기](../../console.md#letting-the-ai-check-and-complete)를 참조하세요.

#### 목표: 매일의 작업이 중요한 일에 도움이 되는지 확인

**🧭 Goals**에서는 매일의 작업이 몇 달이나 몇 년에 걸쳐 이루고 싶은 것에 도움이 되는지 확인할 수 있습니다. Console만으로도 목표를 저장하고 AI와 계획하며 대화를 연결합니다. 선택 사항인 목표 노트를 연결하면 목표 트리와 AI 검토가 추가됩니다. 목표 자체를 다시 생각하려면 **🧭 Take time with your goals**를 선택하세요. 다른 작업을 시작하지 말라는 지시를 받은 AI와 나누는 [조용한 대화](../goals.md#목표와-차분히-마주하기)입니다. [목표](../goals.md)를 참조하세요.

![Talk to AI와 Plan with AI가 있는 Console 목표](../../images/guide/en/goals-console.png)

**🗓 Schedules → Standard jobs**에서 **Goal consistency check**를 한 번 또는 매일 실행하고 운영자가 [등록](../../routines.md)한 작업을 실행, 일시 정지, 재시도할 수 있습니다. [기본 제공 일정](automation.md#console의-기본-제공-일정)을 참조하세요.

#### 빠른 등록에서 소셜 네트워크에 게시

빠른 등록에서도 [소셜 네트워크에 글을 게시](../../console.md#post-to-social-networks)할 수 있습니다.
Console 서버는 게시 대상과 대상별 언어(하나, 또는 원하는 순서로 한 게시물에 두 개), 직접 작성한 지시를 기억합니다. 모든 기기는 마지막으로 저장한 선택에서 시작하며, 이 Console에 로그인하는 모든 사람이 이 선택을 공유합니다. 요청을 제출할 때마다 해당 게시물을 별도로 승인합니다.
메뉴의 **⚙️ Social destinations** 또는 **Post to social networks** 옆의 톱니바퀴를 여세요. ✏️로 네트워크 하나에 지시를 추가합니다.

![Social destinations: LinkedIn에 영어 다음 일본어로 게시하고 고유한 지시를 둔 모습](../../images/guide/en/social-destinations.png)

#### 이 Console 정보

메뉴의 **ℹ️ About this Console**은 실행 중인 버전과 저장소, 릴리스 노트, 가이드, 이슈 양식 링크를 보여 줍니다. 선택 사항인 Ebi Workspace 플러그인과 저자도 소개합니다.

![About this Console: 버전 6.0.0과 링크](../../images/guide/en/about.png)

Console이 느리게 느껴지면 그곳에서 **⏱ Load times**를 선택하세요. 최근 7일 동안 Console을 여는 데 걸린 시간과 서버에서 가장 느린 API 경로를 보여 줍니다. 측정값은 릴레이에만 남으며, 숫자와 경로 패턴처럼 고정된 목록에 있는 이름만 담고 제목, ID, 내용은 절대 담지 않습니다. [Console을 여는 데 걸리는 시간](../../console.md#how-long-the-console-takes)을 참조하세요.

#### Console을 떠나지 않고 노트 읽기

Workspace를 설정하면 `#note/<vault path>` 또는 **📝 Find a note**로 보관함의 노트를 링크까지 렌더링해 열 수 있습니다. **Ask AI**는 노트 옆에 대화를 엽니다. AI가 노트를 업데이트하면 바뀐 부분을 표시해 노트를 다시 그리며, 언제든지 직접 편집할 수도 있습니다. Secretary 홈의 목표 작업도 이 방식으로 노트를 엽니다. Ebi Workspace 플러그인을 쓰면 Focus의 **🗂️ From Ebi Workspace** 아래 각 작업에 **📝 Note** 버튼이 생겨 작업이 있는 줄을 표시한 상태로 원본 노트를 엽니다. **🤖 Tell the AI**에는 그 작업을 어떻게 처리할지 한 줄로 적을 수 있고(“내 일이 아니니 내 목록에서 빼 줘”), 필요하면 파일도 첨부할 수 있습니다. AI는 노트를 업데이트하거나 되물으며, 그 답변은 목록 위에 표시됩니다.

![목표 노트를 표시한 노트 뷰어](../../images/guide/en/note-viewer.png)

답변란 옆 📄는 스레드를 HTML 한 페이지로 요약해 첨부하라는 요청을 채웁니다. 🌃처럼 전송하지는 않습니다. 너비 700px 이하의 화면에서는 📎, 🌃, **Send**와 함께 답변란 오른쪽에 2×2로 배치됩니다. 가로로 돌린 작은 휴대폰처럼 화면 높이도 500px 이하일 때만 숨깁니다. `CCDB_HTML_BRIEF_TEMPLATE_FILE`로 기본 문구를 교체하며 그 안의 `{{project}}`은 해당 스레드의 Ebi Workspace 프로젝트로 대체됩니다.

상위 대화에는 하위 및 그 아래 스레드 상태, 최신 에이전트 보고, 실행 중·확인 필요·완료 작업 수가 접이식 **Delegated work** 패널에 표시됩니다. 하위를 열어 살펴보고 **Back to parent**로 바로 위 상위에, **Main conversation**으로 루트에 이동하세요. 일반 요청과 결정은 상위로 보냅니다. **Reply directly to this child**를 선택하기 전까지 하위 답변란은 숨겨집니다. [콘솔 가이드](../../console.md#parent-conversations-and-delegated-work) 참조.

표준 알림 색을 쓰는 예약 리마인더와 API 알림은 업데이트 전 전달된 카드까지 일반 대화 보기에 나타납니다. “⚙ Activity”를 켤 필요가 없습니다. 알림을 예약하면 에이전트 턴을 시작하지 않고 리마인더를 게시하며 답장하면 에이전트가 시작됩니다. [콘솔 가이드](../../console.md#reading-a-thread) 참조.

```bash
uv add "claude-code-discord-bridge[console] @ git+https://github.com/ebibibi/ebi-agent-chat-relay.git"
CCDB_CONSOLE_PORT=8100                                     # off unless set; passkey sign-in by default
# Optional extras on top of (or instead of) passkeys:
# CCDB_CONSOLE_ACCESS_TEAM_DOMAIN=myteam.cloudflareaccess.com  # Cloudflare Access JWT…
# CCDB_CONSOLE_ACCESS_AUD=<aud tag>
# CCDB_CONSOLE_ALLOWED_EMAILS=me@example.com               # …plus a required allowlist
# CCDB_CONSOLE_TOKEN=...                                   # a 32+ char bearer token for scripts
```

**인증 없이 실행되는 일은 없습니다.** 기본 로그인은 **패스키**(WebAuthn, 사용자 확인 필수)로 타사 계정 없이 피싱에 강한 다중 요소 인증을 제공합니다. 첫 패스키는 ccdb가 로그에 쓰는 일회용 설정 코드로 등록하고 추가 기기는 로그인한 기기에서 추가합니다. 세션은 서버 측에서 관리하고 `HttpOnly`, `SameSite=Strict` 쿠키를 사용합니다(해시만 저장). 패스키에는 안전한 출처(IP 주소가 아닌 `https://…` 또는 `http://localhost`)가 필요합니다. `/console/api` 아래의 JSON API가 인터페이스 규약이고 번들 웹 클라이언트는 이를 사용하는 한 예입니다. [docs/console.md](../../console.md), [ADR-0010](../../adr/0010-add-an-api-first-console-on-its-own-listener.md), [ADR-0011](../../adr/0011-let-the-console-own-its-conversations.md) 및 [ADR-0012](../../adr/0012-sign-in-to-the-console-with-passkeys-by-default.md) 참조.

### 시작 재개

봇이 세션 도중 재시작되면, Discord 스레드와 Console 대화에서 중단된 세션이 봇이 다시 온라인이 될 때 자동으로 재개됩니다. 세션은 네 가지 방법으로 재개 대상으로 표시됩니다:

- **자동(업그레이드 재시작)** — `AutoUpgradeCog`가 패키지 업그레이드 재시작 직전에 모든 활성 세션을 스냅샷하고 자동으로 표시합니다.
- **자동(정상 종료)** — `ClaudeChatCog.save_running_turns()`가 봇이 정상적으로 종료될 때마다(`systemctl stop`, `bot.close()`, SIGTERM 등) 실행 중인 모든 세션을 표시합니다.
- **자동(크래시)** — 실행 중인 각 턴은 실행되는 동안에도 기록되므로, SIGKILL이나 메모리 부족으로 끊긴 턴은 다음 시작 시 재개됩니다. 자동 재개가 두 번 연속으로 다시 크래시되거나 중단 시간이 5분을 넘으면, 재개하는 대신 대화에 중단되었음을 알리고 `⚠️`를 표시하며, 답장하면 이어서 진행됩니다. [런타임 안정성](../../runtime-reliability.md#turns-cut-off-by-a-crash)을 참고하세요.
- **수동** — 모든 세션이 `POST /api/mark-resume`를 직접 호출할 수 있습니다.

재개된 턴은 게시물 작성이나 다른 서비스 호출처럼 중단된 턴이 이미 수행한 일을 반복할 수 있습니다. 재개 프롬프트는 에이전트에게 먼저 현재 상황을 보고하도록 요청합니다.

### 백엔드 전환 — 필요할 때 Claude / Codex / 로컬 / AG-UI / pi 사용

ccdb는 봇 재시작 없이 다음 세션을 담당할 AI를 바꾸는 슬래시 명령 네 개를 제공합니다.

- `/backend [name] [scope]` — 백엔드를 표시하거나 전환합니다. `name`은 `claude`, `codex`, `local`, `agui`, `pi` 또는 `antigravity`입니다. `scope`는 `thread`(이 스레드만) 또는 `global`(서버 전체 기본값)입니다. `scope` 생략 시 스레드 안에서는 해당 스레드, 그 외에는 전역 기본값으로 자동 결정합니다.
- `/model [name] [scope]` — **현재** 백엔드의 모델을 표시하거나 전환합니다. 각 백엔드가 선호 모델을 따로 기억하므로 오가도 그대로 유지됩니다. 모델을 설정하지 않으면 해당 CLI 기본값을 따릅니다(예: Codex는 `~/.codex/config.toml`의 `model`을 사용하므로 ccdb는 버전을 고정하지 않고 콘솔 기본값을 따름). `name` 자동 완성은 **실시간 검색**합니다. ccdb가 Claude Code CLI의 기존 자격 증명으로 Anthropic 모델 엔드포인트에 계정에서 볼 수 있는 모델을 질의하므로 오늘 아침 출시 모델도 업그레이드 없이 목록에 나옵니다. 별칭(`opus`, `sonnet` 등)에는 현재 대응하는 모델을 표시합니다. 오프라인, 미인증 또는 Bedrock/Vertex/Foundry에서는 알림 없이 짧은 정적 목록으로 전환합니다. 항상 그 목록을 쓰려면 `CCDB_MODEL_DISCOVERY=0`을 설정하세요. Codex 제안도 검색하지만 로컬 방식입니다. Codex CLI에 모델 목록 조회 기능이 없어 OpenAI를 호출하지 않고 CLI가 이미 받은 카탈로그(`$CODEX_HOME/models_cache.json`)를 읽습니다. 따라서 `gpt-6-astra` 같은 새 세대도 CLI가 확인한 즉시 나타납니다. 이 호스트에서 Codex CLI를 실행한 적이 없으면 짧은 정적 목록을 씁니다. 같은 이유로 pi도 동일하게 검색합니다. ccdb는 `~/.pi/agent`(`CCDB_PI_HOME`으로 디렉터리 변경)의 두 카탈로그, 즉 pi가 알려진 공급자용으로 내려받은 `models-store.json`과 직접 공급자(로컬 Ollama 엔드포인트, 게이트웨이)를 선언하는 `models.json`를 읽습니다. 수동 선언 공급자만 쓸 수 있는 스레드에서 유일한 실행 가능 모델이 목록에서 빠지지 않도록 둘을 병합합니다. pi의 단독 `--model`는 유사 일치 *패턴*이므로 제안에는 전체 이름(`anthropic/claude-opus-5`, `ollama/gpt-oss:120b`)을 씁니다. `opus`은 pi가 첫 번째로 꼽은 opus로 해석되며 ccdb가 대신 결정할 일이 아닙니다. 직접 입력한 ID도 여전히 작동합니다.
- `/effort [level] [scope]` — 현재 백엔드의 **추론 강도**를 표시하거나 전환합니다. Claude는 `low/medium/high/xhigh/max`을, Codex는 `minimal/low/medium/high/xhigh/max/ultra`(CLI의 `model_reasoning_effort`에 대응)를 허용합니다. Codex 목록은 모델 전체의 *합집합*입니다. `minimal`는 구형 GPT-5.x에서만, `max`/`ultra`은 GPT-5.6과 GPT-6에서만 제공합니다. 선택 모델이 지원하지 않는 단계는 Codex CLI가 거부하고 오류는 스레드로 전달됩니다. 설정하지 않으면 CLI 기본값을 따릅니다.
- `/ollama status|list|ps|show|pull|rm|use` — `local` 백엔드의 런타임을 관리합니다. `/backend`와 `/model`은 모델을 고르지만 설치된 모델, 장비에 맞는 모델, 메모리에 올라온 모델은 알려 주지 못합니다. 클라우드 백엔드를 사용할 수 없을 때는 이 정보만 중요합니다. `/ollama`가 이를 위한 Ollama 자체 API를 반영하며 모델 인수를 자동 완성합니다. `tools` 기능을 명시하지 않은 모델을 표시하고(Codex는 도구 호출로만 행동하므로 이런 모델은 편집을 실행하지 않고 *설명*함) 선택한 모델 삭제를 거부합니다. [docs/local-backend.md](../../local-backend.md#managing-the-runtime-ollama) 참조.

**로컬 모델에는 환경 변수가 없습니다.** `CCDB_LOCAL_MODEL`는 Discord 표시와 달라질 수 있는 보이지 않는 또 하나의 기준이라 제거됐습니다. `/ollama use`(또는 `/model`)로 선택한 것이 실행되며 `/ollama list`에서 `▶`로 표시합니다.

네 명령 모두 `SettingsRepository`를 통해 SQLite에 기록하므로 봇 재시작 후에도 선택이 유지됩니다. 인수 없이 호출하면 현재 전역 기본값과 스레드별 재정의를 출력합니다.

**이미 세션이 있는 스레드는 어떻게 되나요?** CLI 사이에 세션 ID는 호환되지 않습니다. Codex 롤아웃 ID를 `claude --resume`에 넘기거나 Claude UUID를 `codex exec resume`에 넘기면 CLI에서 실패합니다. 따라서 ccdb는 스레드별 전환과 전역 전환 모두 **파일 기반 대화 인계**를 수행합니다.

1. 해당 백엔드의 로컬 JSONL(`~/.claude/projects` 또는 `~/.codex/sessions`)을 찾을 때까지 기존 세션 ID를 유지합니다.
2. 길이를 제한한 사용자 및 어시스턴트 텍스트 기록을 추출합니다. 시스템/개발자 지침, 숨겨진 추론, 도구 호출과 결과, 이미지 데이터는 제외합니다.
3. 새 백엔드에서 기본 세션을 시작하고 첫 새 사용자 메시지 앞에 기록을 붙입니다. 이후 새 세션 ID가 정상적으로 기존 매핑을 대체합니다.

기존 스레드에 게시하는 예약 후속 작업(`thread_id`, `ScheduleWakeup`로 등록)도 같은 확인을 거칩니다. 스레드 세션을 만든 백엔드가 실행 백엔드와 다르면 스케줄러는 CLI가 찾을 수 없는 ID를 재개하지 않고 기록을 인계한 새 세션을 시작합니다. CLI가 거부한 재개 정보는 스레드에 다시 저장하지 않아 한 번의 실패로 이후 모든 턴의 세션 표시가 잘못되지 않습니다.

로컬 JSONL이 없거나 읽을 수 없으면 안전하게 새 세션으로 전환하고 인계 누락을 기록합니다. 백엔드 소유권 추적 전에 작성한 기록은 원본 백엔드를 확실히 알 수 없으므로 기존 재개 동작을 유지합니다.

지금 누구와 대화하는지 절대 잊지 않도록 하는 시각적 신호:

- **Claude 세션**은 "🤖 Claude Code session started"라는 제목의 블러플(blurple) embed로 시작합니다.
- **Codex 세션**은 "🌀 OpenAI Codex session started"라는 제목의 OpenAI 청록색 embed로 시작합니다.
- 완료 embed는 평소의 소요 시간 / 비용 / 토큰 / 컨텍스트 지표와 함께 `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` 칩을 앞에 붙입니다. (백엔드의 모델이 CLI 기본값으로 남아 있으면 칩은 백엔드 이름만 표시합니다.)

구체적인 예시:

```text
/backend codex                        # global → codex (next new sessions use codex)
/model gpt-6-astra                    # global → codex uses GPT-6
/effort xhigh                          # global → codex reasons at xhigh effort
                                       # …open a thread, send a message…
/backend claude scope:thread          # this thread only → switch back to claude
/backend agui scope:thread            # this thread only → configured remote AG-UI agent
/model opus scope:thread              # this thread only → claude/opus
/effort max scope:thread              # this thread only → claude reasons at max
                                       # other threads keep the global codex defaults
```

내부 동작은 다음과 같습니다.

- `BackendFactory` — 부팅 시 정적 구성(백엔드별 명령 경로 또는 AG-UI 엔드포인트, 권한 모드, 작업 디렉터리, 허용 도구, 시간 제한, append-system-prompt, effort, api_port, api_secret)을 확보하고 요청 시 새 `ClaudeRunner`, `CodexRunner` 또는 `AgUiBackend`을 만듭니다. REST API 서버 시작 후 `setup_bridge`가 `api_port`를 자동 연결하므로 팩토리가 만든 CLI 러너의 하위 프로세스 환경에는 항상 `CCDB_API_URL`이 주입됩니다.
- `BackendSettings` — `SettingsRepository`에 대한 얇은 래퍼로, **thread > global > env** 우선순위로 활성 백엔드를 해석하고 슬래시 명령의 쓰기를 저장합니다.
- `SessionBackend` 프로토콜 — 두 러너가 모두 만족하는 추상 인터페이스. 내부 배선(cog, embed, view, 스케줄러, webhook 트리거)은 하나의 구체적인 러너 클래스가 아니라 `SessionBackend`를 받습니다.

**각 백엔드는 어디에서 인증하나요?** Claude Code는 `claude` CLI의 `claude login`을 통해 기존 Claude Pro/Max 구독을 사용합니다. Codex는 `codex` CLI의 `codex login`을 통해 기존 ChatGPT Plus/Pro/Business 구독을 사용합니다. ccdb는 원시 API 키를 절대 보지 않습니다 — 선택된 CLI가 무엇이든 그것으로 셸 아웃할 뿐입니다.

### 계정 풀 — 백엔드별 여러 로그인

일반적으로 로그인 하나가 사용 한도에 도달하면 해당 백엔드의 모든 스레드가 한도 초기화까지 멈춥니다. 로그인이 여러 개라면 TOML 파일에 나열하고 `CCDB_ACCOUNT_POOLS_FILE`가 가리키게 하세요. 릴레이가 세션 또는 턴마다 프로필(이미 로그인한 `CLAUDE_CONFIG_DIR` 또는 `CODEX_HOME`)을 고릅니다.

```toml
[pools.claude]
strategy = "priority"        # priority | sticky | round_robin | most_headroom
[[pools.claude.profiles]]
name = "personal"            # the relay's own login
[[pools.claude.profiles]]
name = "work"
config_dir = "/home/me/.claude-work"
```

- **전략**: `priority`는 순서대로 소진하고 앞 프로필이 초기화되면 돌아갑니다. `sticky`는 소진 시 전환한 뒤 유지하고 `round_robin`는 새 세션마다 순환하며 `most_headroom`는 사용률이 가장 낮은 것을 고릅니다.
- **연속성**: 다른 프로필로 이동할 때 세션 기록을 그쪽에 복사해 동일 세션을 재개합니다(Claude Code 2.1.289 및 codex-cli 0.160.0에서 측정). 불가능하면 대화 텍스트로 새 세션을 초기화합니다.
- **장애 조치**: 할당량으로 거부되면 초기화까지 프로필을 소진으로 표시하고 다음 프로필을 스레드에 알립니다. `retry_on_exhaustion = true`는 대신 그곳에서 턴을 다시 실행합니다.
- **가시성**: `/usage`는 모든 프로필을 나열하며 완료 알림에 턴을 처리한 프로필이 표시됩니다.

**서비스 약관.** 풀에 넣은 모든 로그인에 대해 공급자별 약관을 준수할 책임은 사용자에게 있습니다. 이 기능은 이미 가진 로그인 중 하나를 선택할 뿐입니다. 하위 프로세스에 환경 변수 하나를 설정하며 토큰을 읽거나 복사하거나 저장하지 않습니다.

릴레이 환경의 공급자 자격 증명(`ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY` 등)은 각 프로필 로그인보다 우선해 풀 사용을 무력화하므로 해제하세요. 시작 시 릴레이가 경고합니다.

파일이 없으면 기존 동작이 유지됩니다. 전체 참조: [docs/account-pools.md](../../account-pools.md) · 예시: [examples/account-pools.example.toml](../../../examples/account-pools.example.toml).

### 실행 환경 — 에이전트 실행 위치

기본적으로 모든 CLI 백엔드는 호스트에서 릴레이와 같은 사용자로 실행됩니다(`host`, 이전 버전과 동일). 운영자는 OS 경계를 둘 수도 있습니다. `bwrap`, `container`, `ssh`은 **미리 보기**이고 `host`가 기본값으로 유지됩니다. 샌드박스 배포에는 전용 `CLAUDE_CONFIG_DIR` / `CODEX_HOME`을 권장합니다(자신의 `~/.claude`은 절대 사용하지 마세요).

| 모드 | 동작 |
|---|---|
| `host` | 현재 동작. 기본값 |
| `native` | 에이전트 자체 샌드박스. Claude Code는 `--settings`를 통한 `sandbox` 설정, Codex는 `--sandbox workspace-write` 사용. pi는 자체 샌드박스가 없어 거부 |
| `bwrap`(미리 보기) | bubblewrap: 읽기 전용 시스템, **빈 `$HOME`**에 작업 디렉터리, 에이전트 상태(훅/구성 파일은 읽기 전용), CLI 설치 경로만 다시 바인드. `sudo` 없음. 릴레이의 `.env`, 사용자 런타임 디렉터리 / D-Bus와 Docker 소켓 숨김. 네트워크 공유 유지 |
| `container`(미리 보기) | 자체 이미지로 `docker run --rm -i` 실행, `bwrap`와 같은 구성/git 보호([예시 Dockerfile](../../../deploy/agent-container/Dockerfile)) |
| `ssh`(미리 보기) | 다른 컴퓨터에서 CLI를 실행해 stdin/stdout 스트리밍 |

운영자가 환경(`CCDB_EXECUTION_MODE`, `CCDB_EXECUTION_ALLOWED_MODES`)에 기본값과 허용 목록을 설정합니다. `/sandbox`로 사용자는 **그 목록에서만** 스레드 하나의 모드를 고릅니다. 사전 검사 실패(`bwrap` 없음, 이미지 누락, 호스트 연결 불가) 시 한 문장으로 턴 실패를 알리고 프로세스를 시작하지 않습니다. 완료 알림에는 턴을 처리한 환경이 표시됩니다. [docs/execution-environments.md](../../execution-environments.md) 및 ADR-0008 참조.

### 익명화된 대화 — 이름을 내 컴퓨터에만 두기

Claude Code나 Codex로 고객 문서를 다루는 동안 내 컴퓨터의 릴레이가 모델로 가는 모든 내용에서 찾은 이름을 바꿉니다. 에이전트가 읽는 파일, 명령 출력, 도구 인수도 포함됩니다. 답변에서는 실제 이름으로 되돌립니다. 기본적으로 꺼져 있습니다.

```bash
ccdb anonymize install   # once: the detector, about 3 GB, runs on the CPU
ccdb anonymize status    # can it run here, and if not, why
```

그런 다음 Console에서 컨텍스트나 프로젝트를 **On**으로 설정하거나 대화 하나에서 `/anonymize on`을 입력하세요(Discord, Teams 또는 Console). `/anonymize`만 입력하면 상태와 이유를 보여 줍니다. 실행할 수 없으면 아무것도 보내지 않습니다.

탐지가 이름을 놓칠 수 있으므로 알고 있는 이름은 [사전](../../anonymization.md#give-it-a-dictionary)에 추가하세요. Console을 실행하는 컴퓨터에서 직접 연 Console에서는 이름을 추가하고 [가장 최근에 전송된 텍스트를 확인](../../anonymize-contexts.md#check-the-outgoing-text-and-add-a-name)할 수 있습니다. 이런 대화에는 `claude` 백엔드 또는 [ChatGPT 로그인](../../anonymization.md#codex)을 사용하는 `codex` 백엔드와 `host` 실행 환경이 필요하며 이미지, PDF 파일, 웹 검색, MCP 서버를 사용할 수 없습니다. 가이드: [docs/anonymize-contexts.md](../../anonymize-contexts.md) · 한계: [docs/anonymization.md](../../anonymization.md#what-it-does-not-protect-1).

---

**할 수 있는 일** · [기능 참조](reference.md) · [시작하기](getting-started.md) · [자동화, 스케줄러 및 REST API](automation.md) · [아키텍처와 프로젝트 배경](architecture.md)
