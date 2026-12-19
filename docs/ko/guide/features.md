# 기능 및 세션 조정

[처음으로 돌아가기](../README.md)

## v5의 새로운 점

버전 5는 릴레이에 **자체 GUI인 Ebi AI Console**을 더합니다. 데스크톱이나 휴대폰에서 쓰는 웹 화면으로,
모든 에이전트 스레드를 한눈에 보고, 지금 할 일을 정하고, 바로 처리할 수 있습니다.

- **Focus 뷰**(기본값)는 "지금 무엇을 해야 하나?"에 답합니다. 사용 중인 백엔드에서 가장 저렴한 모델을
  도구 없이 한 번 호출해 우선순위, 마감일, 다음 단계, 지금 할 수 있는지, 장소에 묶여 있는지를 채웁니다.
  사람이 설정한 값이 항상 우선합니다.
- **화면을 떠나지 않고 처리**: 어떤 파일이든 첨부해 답장하고, 파일을 그 자리에서 미리 보고, 선택기로 백엔드·모델·effort를
  전환하고, 동시 세션 한도를 바꾸고, 실행 중인 작업을 일시 정지·재개·중지할 수 있습니다.
- **위임한 작업을 부모 대화 옆에 두기**: 접을 수 있는 패널에 자식·손자 작업의 상태, 최신 보고, 완료 수가 표시됩니다.
  자식을 살펴본 뒤 부모로 돌아가 결정하며, 자식에게 직접 답장하려면 명시적으로 선택해야 합니다.
- **선택 사항이며 추가만 함**: `CCDB_CONSOLE_PORT`를 설정하지 않으면 아무것도 시작되지 않으며, Discord, Teams,
  백엔드, REST API, 스케줄러는 바뀌지 않습니다. 콘솔을 켜면 자동 분류가 기본으로 켜지며 `CCDB_CONSOLE_TRIAGE=0`으로 끌 수 있습니다.

**버전 5.1은 Workspace 연동과 대화를 관리하는 더 많은 방법을 추가합니다:**

- **Ebi Workspace 작업**: 컨텍스트와 프로젝트를 둘러보고, 개요를 읽고, 작업을 추가·편집·완료하며,
  작업에서 바로 AI 작업을 시작합니다. 프로젝트의 `status.md`와 컨텍스트의 `single-actions.md`가
  계속 원본이며, 리비전 검사로 오래된 편집을 거부합니다.
- **메시지 검색**: 사용 가능한 대화 기록과 로컬 트랜스크립트에서 텍스트를 찾아, 발췌와 해당 스레드로 가는
  링크를 보여 줍니다. AI 호출은 없습니다.
- **스레드 패밀리 관리**: 매니저와 자식의 백엔드·모델·effort를 따로 설정하고, 여러 스레드를 골라 한꺼번에
  완료합니다. 부모를 완료하면 하위 스레드도 함께 완료됩니다.
- **데스크톱·모바일 조작**: 텍스트 파일 내용과 스레드 링크를 복사하고, 초안이나 첨부를 잃지 않고
  일본어/영어를 전환하며, 모바일 입력창을 항상 쓸 수 있게 유지합니다.

자세한 내용은 [v5.1.0 릴리스 노트](../../releases/v5.1.0.md), [콘솔 가이드](../../console.md),
[ADR-0014](../../adr/0014-publish-the-ebi-ai-console-as-v5.md)(영어)를 참고하세요. 다음은 **스케줄러 연동**입니다.

## v4의 새로운 점

버전 4는 서로 독립적인 두 가지 선택을 명시적으로 분리합니다. **사람이 어디서 대화하는가**와
**어떤 에이전트가 일을 하는가**입니다. 지원되는 어떤 프런트엔드도 지원되는 어떤 백엔드와
조합할 수 있습니다.

### 프런트엔드 × 백엔드

| | Claude Code | OpenAI Codex | Local | AG-UI | pi |
|---|---:|---:|---:|---:|---:|
| Discord | ✅ | ✅ | ✅ | ✅ | ✅ |
| Microsoft Teams | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Discord**는 여전히 마이그레이션이 필요 없는 기본값입니다. 기존 배포는 이전과 완전히
  동일하게 시작됩니다.
- **Microsoft Teams**는 작은 공개 리시버와, 비공개 세션 호스트에서 아웃바운드로만 연결하는
  `ActivityPuller`를 통해 프로덕션에서 사용할 수 있습니다. `CCDB_FRONTENDS=discord,teams`를
  설정하면 Discord와 Teams를 한 프로세스에서 함께 실행할 수 있습니다.
- **AG-UI**는 Agent–User Interaction Protocol을 구현한 HTTP/SSE 에이전트에 두 채팅 표면
  어느 쪽에서든 연결합니다. Claude Code, Codex, 보호 장치가 붙은 로컬 백엔드도 계속 사용할 수
  있습니다.
- **pi**는 [pi](https://github.com/earendil-works/pi) CLI를 실행합니다. 하나의 에이전트로
  Anthropic, OpenAI, Google, GitHub Copilot 및 OpenAI 호환 로컬 서버에 접근합니다. ccdb가
  사용하는 비대화형 모드에는 샌드박스가 없으므로, 호스트 자체의 격리를 신뢰한다고
  `CCDB_PI_ALLOW_UNSANDBOXED=1`로 밝히기 전까지는 실행을 거부합니다.

먼저 [백엔드 가이드](../../backends.md)를 읽어 보세요. Teams는 완전판
[Microsoft Teams 설정 가이드](../../teams-setup.md)를 따라 구축한 뒤, 더 깊은 내용은
[표면 동작](../../teams.md)과 [릴레이 보안 모델](../../teams-relay.md)을 참고하세요.



> **면책 조항:** 이 프로젝트는 Anthropic 또는 OpenAI와 제휴, 보증 또는 공식 관계가 없습니다. "Claude"와 "Claude Code"는 Anthropic, PBC의 상표이며, "OpenAI", "Codex", "ChatGPT"는 OpenAI의 상표입니다. 이것은 Claude Code CLI 및 OpenAI Codex CLI와 인터페이스하는 독립적인 오픈소스 도구입니다.

> **Claude Code로 완전히 구축.** 전체 코드베이스 — 아키텍처, 구현, 테스트, 문서 — 는 Claude Code 자체가 작성했습니다. 인간 저자는 자연어로 요구사항과 방향을 제공했습니다. [이 프로젝트의 구축 방법](architecture.md#이-프로젝트의-구축-방법)을 참조하세요.

## 핵심 아이디어: 충돌 없는 병렬 세션

Claude Code 또는 OpenAI Codex에 별도의 Discord 스레드로 작업을 보내면, 어떤 백엔드를 선택했든 브리지는 자동으로 네 가지를 수행합니다:

1. **동시성 알림 주입** — 모든 세션의 시스템 프롬프트에 필수 지침이 포함됩니다: git worktree 생성, 그 안에서만 작업, 메인 작업 디렉토리 직접 수정 금지.

2. **활성 세션 레지스트리** — 실행 중인 각 세션은 다른 세션들의 존재를 알고 있습니다. 두 세션이 같은 저장소를 건드리려 할 경우, 충돌 대신 조율할 수 있습니다.

3. **AI Lounge** — 모든 프롬프트에 주입되는 세션 간 "휴게실". 시작 전에 각 세션은 최근 라운지 메시지를 읽어 다른 세션들이 무엇을 하고 있는지 파악하고, 자신이 건드리려는 저장소, 이슈 또는 파일을 클레임합니다([리소스 클레임](features.md#리소스-클레임) 참조). 그러면 두 번째 세션은 작업이 중복되기 전에 되돌려 보내집니다. 파괴적인 작업(강제 푸시, 봇 재시작, DB 삭제) 전에 세션은 라운지를 먼저 확인하여 서로의 작업을 짓밟지 않습니다.

4. **백엔드 무관 표면** — 동일한 Discord UI, 슬래시 명령, 스케줄러, API, Lounge가 스레드가 Claude를 실행하든 Codex를 실행하든 동일하게 작동합니다. 원한다면 스레드마다 백엔드를 섞으세요 — 예를 들어 리팩토링에는 Claude, 코드 리뷰에는 Codex — `/backend`를 스레드별로 사용하면 됩니다.

```
Thread A (feature)    ──→  Claude Code  (worktree-A)  ─┐
Thread B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Thread C (docs)       ──→  Claude Code  (worktree-C)  ─┘    "A: auth refactor in progress"
                                                             "B: PR #42 review done (codex)"
                                                             "C: updating README"
```

경쟁 조건 없음. 작업 손실 없음. 머지 충돌 없음. 백엔드 종속 없음.

## 할 수 있는 것들

### 인터랙티브 채팅 (모바일 / 데스크탑)

Discord가 실행되는 모든 곳에서 Claude Code _또는_ OpenAI Codex 사용 — 스마트폰, 태블릿, 데스크탑. 각 메시지는 스레드를 생성하거나 계속하며, 지속적인 AI 세션과 1:1로 매핑됩니다. `/backend claude` 또는 `/backend codex`로 언제든지 백엔드를 전환하세요 — 스레드별로 또는 새 기본값으로 서버 전역에.

### 병렬 개발

여러 스레드를 동시에 엽니다. 각 스레드는 독자적인 컨텍스트, 작업 디렉토리, git worktree를 가진 독립적인 AI 세션(Claude Code 또는 Codex)입니다. 유용한 패턴:

- **기능 + 리뷰 병렬 진행**: 한 스레드에서 Claude로 기능 개발을 시작하면서 다른 스레드에서 Codex가 PR을 리뷰.
- **여러 기여자**: 팀원 각자가 자신의 스레드(그리고 선호하는 백엔드)를 가지며, AI Lounge를 통해 세션들이 서로의 동향을 파악.
- **안전한 실험**: 스레드 A에서 접근법을 시도하면서 스레드 B는 안정적인 코드를 유지.
- **두 AI에 같은 프롬프트로 A/B 테스트**: 같은 작업으로 두 스레드를 스폰하여 하나는 `/backend claude`, 하나는 `/backend codex`로 설정한 뒤 diff를 나란히 비교.

### 예약 작업 (SchedulerCog)

코드 변경, 재배포 없이 Discord 대화 또는 REST API로 주기적인 Claude Code 작업을 등록. 작업은 SQLite에 저장되고 설정 가능한 일정에 따라 실행됩니다. Claude는 세션 중에 `POST /api/tasks`를 사용하여 스스로 작업을 등록할 수 있습니다.

```
/skill name:goodmorning         → runs immediately
Claude calls POST /api/tasks    → registers a periodic task
SchedulerCog (30s master loop)  → fires due tasks automatically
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

모든 동시 세션이 스스로를 알리고, 서로의 업데이트를 읽고, 파괴적인 작업 전에 조율하는 공유 "휴게실" 채널.

각 세션은 라운지 컨텍스트를 대화 기록의 일부가 아니라 에페메랄 시스템/개발자 지침(Claude의 경우 `--append-system-prompt`, Codex의 경우 `developer_instructions`)으로 자동으로 받습니다. 이렇게 하면 컨텍스트가 턴마다 누적되어 장기 세션에서 "Prompt is too long" 오류를 일으키는 것을 방지합니다. 주입되는 컨텍스트에는 다른 세션의 최근 메시지와, 파괴적인 작업을 하기 전에 먼저 확인하라는 규칙이 포함됩니다.

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

라운지 채널은 사람이 볼 수 있는 활동 피드 역할도 합니다 — Discord에서 열면 모든 활성 Claude 세션이 현재 무엇을 하고 있는지 한눈에 볼 수 있습니다.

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

보호 장치는 **최대 2홉**과 자기 자신에게 보내기 금지를 유지합니다. 같은 발신자가 같은 수신자에게 같은 본문(공백 정규화)을 다시 보내면 60초 동안 제한하지만, 다른 내용의 후속 연락이나 다른 스레드로의 전송은 즉시 허용합니다. 스레드 쌍은 최근 60초 동안 양방향 합계 20건, 발신자 전체의 비상 상한은 최근 60초 동안 120건입니다. queue와 interrupt는 같은 한도를 사용합니다. 거부 시 429와 `reason`을 반환하고, 일시적 제한에는 `retry_after_seconds`와 `Retry-After`를 포함합니다. [명세](../../guide/features.md#session-to-session-relay)를 참고하세요.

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

**지연 시작 (`auto_start=false`)** — 스레드를 생성하고 시드 메시지를 게시하되 Claude를 즉시 시작하지 않습니다. Claude는 사용자가 답장할 때만 시작하며, 시드 메시지를 컨텍스트로 자동으로 받습니다.

```bash
# Post a notification; Claude starts when the user replies
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Good morning! Here is your daily summary: ...",
    "thread_name": "Morning Briefing",
    "auto_start": false
  }'
```

이것은 정보를 먼저 표시하고 사용자가 Claude에 참여할지 결정하게 하려는 알림 스타일 워크플로우(예: 일일 브리핑, CI 경보)에 유용합니다.

Claude 서브프로세스는 `DISCORD_THREAD_ID`를 환경 변수로 받으므로, 실행 중인 세션은 자식 세션을 스폰하여 작업을 병렬화할 수 있습니다.

### 결과 조회가 가능한 인증된 외부 인제스트 (`/api/ingest`)

`POST /api/ingest`는 신뢰할 수 없는 외부 클라이언트(브라우저 확장 프로그램, 모바일 단축키, webhook)를 위한 **인증된, 첨부 파일 지원 스폰**입니다. `/api/spawn`(신뢰됨, localhost)과 달리, 전용 `ingest_token`(`CCDB_INGEST_TOKEN`으로 설정; `api_secret`과 독립)이 필요하며, base64 파일 첨부를 디스크에 기록하여 스폰된 세션이 읽을 수 있습니다. 실제 Discord 스레드를 생성하므로 전체 상호작용을 관찰할 수 있습니다.

세션은 **인터랙티브**합니다(계속 답장할 수 있는 실제 Discord 스레드) — 하지만 최종 답변을 프로그래밍 방식으로 되받을 수도 있습니다. 결과 조회가 구성된 경우(`setup_bridge()`를 통해 자동 연결), 응답에 `result_id`가 포함되며 `GET /api/ingest/{result_id}`로 세션의 최종 답변을 폴링합니다. 동일한 최종 답변은 Discord 스레드에 `ccdb-answer.md`로도 첨부되므로, 통합 시스템은 그 첨부 파일을 정본 답변 페이로드로 취급할 수 있습니다. 이것이 왕복 패턴입니다: 스레드 + 첨부 파일 게시 → 대기 → 답변 파일 읽기 또는 결과 폴링 → 자체 시스템(예: Teams 스레드)에 다시 기록, 그동안 Discord가 기록을 보관합니다.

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

이 엔드포인트는 옵트인 방식입니다: `ingest_token`이 구성되지 않으면 `POST`는 `503`을 반환합니다. 결과 조회를 사용할 수 없으면 `POST`는 단순히 `result_id`를 생략하고 `GET /api/ingest/{id}`는 `503`을 반환합니다 — 스폰 동작은 그 외에는 변경되지 않습니다. 요청 본문과 첨부 파일은 결과 저장소에 **저장되지 않습니다**(상태, 최종 텍스트, 스레드 ID만); 결과는 최대 200개 행으로 제한됩니다.

#### 검증된 첨부 파일 전달 (`attachments_manifest`)

클라이언트 쪽에서 첨부 파일이 사라져도 예전에는 아무도 알아챌 수 없었습니다. ccdb는 건네받은 것을 저장하고 아무도 대조할 수 없는 개수를 보고했기 때문에, 세션은 받은 적 없는 파일을 가진 것처럼 답변했습니다. **매니페스트**를 보내면 ccdb는 전달을 가정하는 대신 **검증**합니다 — 원본에서 찾은 첨부 파일마다 한 항목씩 나열하고, 그 바이트가 이 요청에 포함되어 있는지를 `status`로 알려주세요:

```bash
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "답장 초안을 작성해 줘",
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

### 시작 재개

봇이 세션 도중 재시작되면, 중단된 Claude 세션이 봇이 다시 온라인이 될 때 자동으로 재개됩니다. 세션은 세 가지 방법으로 재개 대상으로 표시됩니다:

- **자동(업그레이드 재시작)** — `AutoUpgradeCog`가 패키지 업그레이드 재시작 직전에 모든 활성 세션을 스냅샷하고 자동으로 표시합니다.
- **자동(모든 종료)** — `ClaudeChatCog.cog_unload()`가 봇이 어떤 방식(`systemctl stop`, `bot.close()`, SIGTERM 등)으로든 종료될 때마다 실행 중인 모든 세션을 표시합니다.
- **수동** — 모든 세션이 `POST /api/mark-resume`를 직접 호출할 수 있습니다.

### 백엔드 전환 — 온디맨드 Claude / Codex

ccdb 3.0은 봇 재시작 없이 다음 세션을 처리할 AI를 변경하는 세 가지 슬래시 명령을 도입합니다:

- `/backend [name] [scope]` — 백엔드 표시 또는 전환. `name`은 `claude`, `codex`, `local`, `agui`, `pi`, `antigravity` 중 하나. `scope`는 `thread`(이 스레드만) 또는 `global`(서버 전역 기본값). `scope`를 생략하면 명령이 자동 해석합니다: 스레드 안에서는 그 스레드로 범위가 지정되고, 그렇지 않으면 전역 기본값을 설정합니다.
- `/model [name] [scope]` — **현재** 백엔드가 사용하는 모델 표시 또는 전환. 각 백엔드는 자신의 모델 선호를 기억하므로, 백엔드를 앞뒤로 전환해도 선호하는 모델이 그대로 유지됩니다. 백엔드의 모델을 설정하지 않은 채로 두면 해당 CLI 자체의 기본값을 따릅니다(예: Codex는 `~/.codex/config.toml`의 `model`을 사용하므로, ccdb는 버전을 고정하는 대신 콘솔 기본값을 추적합니다).
- `/effort [level] [scope]` — 현재 백엔드가 사용하는 **추론 노력(reasoning effort)** 표시 또는 전환. 유효한 레벨은 백엔드별로 다릅니다: Claude는 `low/medium/high/xhigh/max`를 허용하고, Codex는 `low/medium/high/xhigh/max/ultra`를 허용합니다(CLI의 `model_reasoning_effort`에 매핑됨). 설정하지 않은 채로 두면 CLI 기본값을 따릅니다.

세 명령 모두 `SettingsRepository`를 통해 SQLite에 저장되므로, 선택은 봇 재시작에도 유지됩니다. 인수 없이 호출하면 현재 전역 기본값과 스레드 오버라이드(있는 경우)를 출력합니다.

**이미 세션이 있는 스레드는 어떻게 되나요?** 세션 ID는 두 CLI 간에 상호 운용되지 않습니다 — Codex 롤아웃 ID를 `claude --resume`에 넘기거나(또는 Claude UUID를 `codex exec resume`에) 넘기면 CLI 수준에서 실패합니다. ccdb는 각 세션 ID를 어느 백엔드가 만들었는지 기록하므로, 전환이 스레드를 좌초시키는 일이 없습니다:

- **스레드 범위 전환** — 저장된 세션 ID는 삭제되어 다음 메시지가 새 백엔드에서 새로 시작합니다. *단*, 그 레코드가 전환 **대상** 백엔드에 속한다고 알려진 경우는 예외입니다. 따라서 다시 전환하는 것은 스레드의 이전 대화를 되찾는 유효한 방법입니다.
- **전역 전환** — 스레드별 레코드는 의도적으로 건드리지 않습니다. 스레드가 여전히 다른 백엔드의 세션 ID를 보유하고 있으면, 다음 메시지는 새 세션을 시작하고 재개하는 대신 이유를 설명하는 한 줄 알림을 게시합니다.

ccdb가 백엔드 소유권을 추적하기 전에 작성된 레코드에는 저장된 백엔드가 없습니다. 전역 전환은 예전과 똑같이 그것들을 재개합니다. 스레드 범위 전환은 깨진 재개의 위험을 무릅쓰는 대신 그것들을 지웁니다.

지금 누구와 대화하는지 절대 잊지 않도록 하는 시각적 신호:

- **Claude 세션**은 "🤖 Claude Code session started"라는 제목의 블러플(blurple) embed로 시작합니다.
- **Codex 세션**은 "🌀 OpenAI Codex session started"라는 제목의 OpenAI 청록색 embed로 시작합니다.
- 완료 embed는 평소의 소요 시간 / 비용 / 토큰 / 컨텍스트 지표와 함께 `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` 칩을 앞에 붙입니다. (백엔드의 모델이 CLI 기본값으로 남아 있으면 칩은 백엔드 이름만 표시합니다.)

구체적인 예시:

```text
/backend codex                        # global → codex (next new sessions use codex)
/model gpt-5-codex                    # global → codex uses gpt-5-codex
/effort xhigh                          # global → codex reasons at xhigh effort
                                       # …open a thread, send a message…
/backend claude scope:thread          # this thread only → switch back to claude
/model opus scope:thread              # this thread only → claude/opus
/effort max scope:thread              # this thread only → claude reasons at max
                                       # other threads keep the global codex defaults
```

내부 동작:

- `BackendFactory` — 부팅 시 정적 구성(백엔드별 명령 경로, 권한 모드, 작업 디렉토리, 허용 도구, 타임아웃, append-system-prompt, effort, api_port, api_secret)을 캡처하고 필요에 따라 새로운 `ClaudeRunner` 또는 `CodexRunner`를 빌드합니다. `api_port`는 REST API 서버가 시작된 후 `setup_bridge`에 의해 자동으로 연결되므로, 팩토리로 빌드된 러너는 항상 서브프로세스 환경에 `CCDB_API_URL`이 주입되어 있습니다.
- `BackendSettings` — `SettingsRepository`에 대한 얇은 래퍼로, **thread > global > env** 우선순위로 활성 백엔드를 해석하고 슬래시 명령의 쓰기를 저장합니다.
- `SessionBackend` 프로토콜 — 두 러너가 모두 만족하는 추상 인터페이스. 내부 배선(cog, embed, view, 스케줄러, webhook 트리거)은 하나의 구체적인 러너 클래스가 아니라 `SessionBackend`를 받습니다.

**각 백엔드는 어디에서 인증하나요?** Claude Code는 `claude` CLI의 `claude login`을 통해 기존 Claude Pro/Max 구독을 사용합니다. Codex는 `codex` CLI의 `codex login`을 통해 기존 ChatGPT Plus/Pro/Business 구독을 사용합니다. ccdb는 원시 API 키를 절대 보지 않습니다 — 선택된 CLI가 무엇이든 그것으로 셸 아웃할 뿐입니다.
