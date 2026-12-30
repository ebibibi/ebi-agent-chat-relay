# 기능 참조

← [README로 돌아가기](../README.md) · [할 수 있는 일](features.md) · **기능 참조** · [시작하기](getting-started.md) · [자동화, 스케줄러 및 REST API](automation.md) · [아키텍처와 프로젝트 배경](architecture.md)

## 기능 목록

### 인터랙티브 채팅

#### 🔗 세션 기본
- **채팅 전용 모드** — `CHAT_ONLY_CHANNEL_IDS`에 채널이 포함되면, Claude의 텍스트 응답만 표시되고 도구 embed, 사고 블록, 세션 시작/완료 embed, 할 일 목록은 숨겨집니다. 권한 요청과 `AskUserQuestion`은 항상 표시됩니다. 비기술 사용자가 지켜보는 공개 채널에 이상적입니다.
- **스레드 = 세션** — Discord 스레드와 Claude Code 세션 간 1:1 매핑
- **한 주 동안 스레드 표시** — ccdb가 만드는 모든 스레드에 Discord의 최대 자동 보관 기간(7일)을 요청해 마지막 답장 한 시간 뒤 사이드바에서 사라지지 않고 작업 중인 대화가 채널 스레드 목록에 남습니다.
- **목표 추적** — `/goal <condition>`이 완료 조건을 설정하면, Claude는 조건이 충족될 때까지 계속 작업합니다. 조건을 생략하면 상태를 확인하고, `clear`를 전달하면 취소합니다
- **세션 지속성** — `--resume`을 통해 메시지 간 대화 재개
- **백엔드 간 대화 인계** — 진행 중인 스레드를 Claude와 Codex 사이에서 전환하면 이전 백엔드의 로컬 JSONL에서 제한된 분량의 텍스트만 읽어 새 기본 세션을 초기화합니다. 수동 요약이나 복사·붙여넣기가 필요 없습니다.
- **자동 Codex 재개 복구** — 재개된 Codex 세션이 출력을 내기 전에 WebSocket을 반복적으로 잃으면, ccdb는 이전 대화의 제한된 텍스트 전용 전사본으로 대체 세션을 시작합니다. 이미지와 도구 페이로드는 제외됩니다
- **동시 세션** — 설정 가능한 제한으로 여러 병렬 세션
- **조정 가능한 세션 대기열** — `MAX_CONCURRENT_SESSIONS` 슬롯이 모두 사용 중이면 대기 메시지에 **⏫ Run this next** / **⏬ Let others go first** 버튼이 표시됩니다. `/queue`는 모든 채널의 실행 및 대기 스레드를 나열하며 실행 스레드를 **⏸ 일시 정지**해 슬롯을 반환하고 양보한 스레드들이 끝나면 자동 재개합니다(`--resume`로 같은 세션 사용). 대기 작업이 없으면 일시 정지는 거부됩니다. `GET /api/slots`와 `POST /api/slots/{thread_id}/{prioritize|defer|pause}`도 같은 제어를 제공합니다. [docs/session-queue.md](../../session-queue.md) 참조
- **지우지 않고 중지** — `/stop`이 세션을 재개용으로 보존하면서 중지합니다
- **세션 중단** — 활성 스레드에 새 메시지를 보내면 실행 중인 세션에 SIGINT를 보내고 새 지침으로 새로 시작합니다. 수동 `/stop`이 필요 없습니다
- **스레드 자동 이름 변경** — `THREAD_AUTO_RENAME=true`이면 첫 메시지에서 Claude가 생성한 제목으로 새 스레드 이름을 자동 변경합니다(백그라운드 작업으로 세션 시작 지연 없음). 이후 작업 주제가 명확히 바뀌면 제목도 갱신합니다(ccdb가 연 스레드만, 15분당 최대 한 번).

#### 📡 실시간 피드백
- **실시간 상태** — 이모지 반응: 🧠 사고 중, 🛠️ 파일 읽기, 💻 편집 중, 🌐 웹 검색
- **스트리밍 텍스트** — Claude가 작업하는 동안 중간 어시스턴트 텍스트가 나타남
- **도구 결과 embed** — 라이브 도구 호출 결과가 경과 시간과 함께 즉시 표시(0초)되고 5초마다 증가; 단일 라인 출력은 인라인으로, 여러 라인 출력은 펼치기 버튼 뒤에 접혀 표시
- **확장 사고** — 추론을 스포일러 태그 embed로 표시 (클릭하여 펼치기)
- **스레드 대시보드** — 어떤 스레드가 활성/대기 중인지 표시하는 라이브 고정 embed; 입력이 필요할 때 소유자를 @멘션

#### 🤝 사람의 참여
- **인터랙티브 질문** — `AskUserQuestion`이 Discord 버튼 또는 선택 메뉴로 렌더링됨; 세션이 답변으로 재개; 봇 재시작 후에도 버튼 유지; 입력이 필요할 때 요청자를 @멘션
- **계획 모드** — Claude가 `ExitPlanMode`를 호출하면 Discord embed에 전체 계획과 승인/취소 버튼이 표시됨; Claude는 승인 후에만 진행; 프롬프트 시 요청자를 @멘션; 5분 타임아웃 시 자동 취소
- **도구 권한 요청** — Claude가 도구 실행 권한이 필요하면 Discord에 도구 이름과 입력이 있는 허용/거부 버튼이 표시됨; 요청자를 @멘션; 2분 후 자동 거부
- **MCP Elicitation** — MCP 서버가 Discord를 통해 사용자 입력을 요청할 수 있음(form 모드: JSON 스키마로부터 최대 5개의 Modal 필드; url 모드: URL 버튼 + Done 확인); 요청자를 @멘션; 5분 타임아웃
- **TodoWrite 실시간 진행** — Claude가 `TodoWrite`를 호출하면 단일 Discord embed가 게시되고 각 업데이트마다 인플레이스로 편집됨; ✅ 완료, 🔄 진행 중(`activeForm` 레이블 포함), ⬜ 대기 항목 표시

#### 📊 관찰 가능성
- **토큰 사용량** — 세션 완료 embed에 캐시 히트율과 토큰 수 표시
- **컨텍스트 사용량** — 컨텍스트 창 백분율(입력 + 캐시 토큰, 출력 제외)과 자동 압축까지 남은 용량을 세션 완료 embed에 표시; 83.5% 초과 시 ⚠️ 경고
- **압축 감지** — 컨텍스트 압축이 발생하면 스레드 내에서 알림(트리거 유형 + 압축 전 토큰 수)
- **하드 스톨 알림** — 활동이 없을 때(확장 사고 또는 컨텍스트 압축) 스레드 메시지; Claude가 재개하면 자동으로 리셋. 임계값은 모델 인식형입니다: 표준 모델은 30초, Opus는 120초(더 긴 사고 멈춤이 있음)
- **타임아웃 알림** — 타임아웃 시 경과 시간과 재개 안내가 포함된 embed
- **StatusLine 표시** — Claude가 `/statusline-setup`로 `statusLine`을 구성하면 세션마다 종료 후 Discord에 현재 상태를 간결하고 항상 보이는 표시기로 보여 줍니다.
- **API 제공자 표시** — 각 세션 후, `🔗 API: <provider>` 라인이 CLI가 실제로 사용 중인 엔드포인트(`Anthropic API (direct)`, `AWS Bedrock`, `Google Vertex AI`, `Azure AI Foundry`, 또는 커스텀 base URL)를 표시. 실제 서브프로세스 환경에서 파생되므로 CLI env 오버레이가 반영됨. `statusLine` 구성 여부와 무관하게 항상 표시됨
- **스레드 받은편지함** — `THREAD_INBOX_ENABLED=true`이면 대시보드에 영구 📬 받은편지함이 나타납니다. 각 세션 종료 후 Claude가 가벼운 `claude -p` 호출로 마지막 메시지를 분류합니다(`waiting` / `done` / `ambiguous`). 답변 대기 스레드는 봇 재시작 후에도 응답할 때까지 계속 표시됩니다.

#### 🔌 입력 및 스킬
- **첨부 파일 지원** — 텍스트 파일이 프롬프트에 자동 추가됨(최대 5개 파일, 각 200 KB / 총 500 KB; 초과 파일은 건너뛰지 않고 알림과 함께 잘림); 이미지는 `--input-format stream-json`을 통해 Discord CDN URL로 전송(최대 4 × 5 MB); Discord가 (`content_type` 없이) 파일 첨부로 자동 변환하는 길게 붙여넣은 메시지는 확장자 기반 감지로 처리됨
- **주문형 파일 전달** — Claude에게 파일을 "보내줘" 또는 "첨부해줘"라고 요청하면 경로를 `.ccdb-attachments`에 기록함; 봇이 이를 읽어 세션 완료 시 파일을 Discord 첨부 파일로 전달함. 로컬 지침은 상당한 분량의 서면 산출물을 Markdown으로 저장하고 첨부하도록 요구할 수도 있음
- **스킬 실행** — 자동완성이 있는 `/skill` 명령, 선택적 인수, 스레드 내 재개; 설치된 플러그인의 스킬도 자동 검색됨
- **핫 리로드** — `~/.claude/skills/`에 추가된 새 스킬이 자동으로 감지됨(60초 갱신, 재시작 없음)

### 동시성 및 조율
- **Worktree 지침 자동 주입** — 모든 세션에 파일을 건드리기 전에 `git worktree`를 사용하도록 촉구
- **워크트리 자동 정리** — `WORKTREE_BASE_DIR`이 필요합니다. 미설정 시에도 워크트리 생성 지침이 전달되어 디렉터리가 모르는 사이 가득 찹니다. 설정하면 세션 종료 시 워크트리를 지우고 봇 시작 시 남은 워크트리를 정리합니다. 디렉터리 이름 대신 `session/{thread_id}` 브랜치로 식별하므로 추가 레이블이 붙은 워크트리(`wt-{thread_id}-obsidian`, `wt-obsidian-{thread_id}`)도 수거합니다. 변경 사항이 남은 워크트리는 절대 자동으로 제거하지 않습니다.
  - 설정된 Git Workspace에서는 워크트리의 최신 커밋이 기본 체크아웃의 이력에 없거나 Git이 이를 확인할 수 없으면 변경 사항이 없는 워크트리도 정리할 때 유지합니다. 푸시만으로는 [Vault 검사](../../vault-guard.md)를 통과할 수 없습니다.
- **활성 세션 레지스트리** — 인메모리 레지스트리; 각 세션이 다른 세션의 동향을 파악함
- **AI Lounge** — 공유 "휴게실" 채널; 컨텍스트가 백엔드별 시스템/개발자 지침으로 주입됨(에페메랄, 기록에 절대 누적 안 됨)므로 장기 세션이 "Prompt is too long"에 절대 걸리지 않음; 세션이 의도를 게시하고, 서로의 상태를 읽고, 파괴적인 작업 전에 확인함; 사람은 이를 라이브 활동 피드로 봄
- **세션 간 관찰 가능성** — `GET /api/sessions`가 모든 세션(라이브 및 저장됨)을 상태, 작업 디렉토리, 최신 라운지 메모와 함께 나열함; `GET /api/threads/{thread_id}/messages`가 다른 스레드의 대화를 읽음. 읽기 전용이므로 세션이 편집하기 전에 살펴볼 수 있음 — 라운지에 전혀 게시하지 않은 세션도 포함
- **리소스 클레임** — `POST /api/claims`가 작업 시작 전에 저장소, 이슈 또는 파일을 예약함; 같은 리소스를 요청하는 두 번째 세션은 보유자의 스레드, 메모, 라이브 상태와 함께 409를 받음. 권고적이며 TTL 제한(기본 2시간, 최대 24시간)이므로 죽은 세션이 리소스를 영원히 붙잡을 수 없음
- **세션 간 릴레이** — 이미 충돌한 경우 `POST /api/threads/{thread_id}/message`로 다른 세션에 말할 수 있습니다. `queue`는 수신자 턴 종료를 기다리고 `interrupt`는 SIGINT를 보냅니다. 모든 전달은 항상 스레드에 공개 게시하고 사람 발언과 구분하도록 표시로 감싸며 홉, 중복, 폭주 제한으로 두 세션의 루프를 막습니다. Discord 채널 없는 Ebi AI Console 대화도 자체 대화록에서 같은 대기/중단 방식으로 받습니다. 콘솔 전달 실패 시 202 대신 4xx/5xx가 반환됩니다.
- **자동 충돌 감지** — `CollisionWatchCog`가 라이브 세션이 실제로 쓴 파일(`Write`/`Edit`/`MultiEdit`/`NotebookEdit`에서 기록됨)을 1분에 한 번 비교함; 15분 이내에 같은 파일에 쓰는 두 세션은 AI Lounge와 두 스레드 모두에 알려짐. 아무도 알리지 않은 겹침을 잡아냄; 쌍당 30분에 한 번 경고하며, 실행 중인 턴을 절대 방해하지 않음
- **조율 채널** — `COORDINATION_CHANNEL_ID` env 변수가 AI Lounge 채널의 기본 폴백으로 사용됨(별도의 봇 측 라이프사이클 이벤트 없음)

### 예약 작업
- **SchedulerCog** — 30초 마스터 루프를 가진 SQLite 기반 작업 실행기
- **자기 등록** — 대화에서 일정을 요청하면 에이전트가 `POST /api/tasks`로 등록
- **요일과 날짜** — 일정 간격으로, 선택한 `weekdays`에, 또는 `run_at`에 한 번 실행. 일회성 작업은 시작되는 순간 사용된 것으로 처리되며 실패해도 반복되지 않습니다
- **실행별 결과** — `GET /api/tasks/{id}/runs`가 최근 실행이 어떻게 끝났는지를 해당 대화와 함께 나열([일정](../../schedules.md) 참조)
- **코드 변경 불필요** — 런타임에 작업 추가, 제거, 수정
- **활성화/비활성화** — 삭제 없이 작업 일시 중지 (`PATCH /api/tasks/{id}`)
- **작업별 백엔드와 모델** — `backend` / `model`로 작업을 백엔드 하나와 선택적으로 모델 하나에 고정합니다. 고정하지 않은 작업은 활성 `/backend`와 `/model`을 따릅니다.
- **대기** — `POST /api/waits`로 CI 실행 중 세션 턴을 종료할 수 있습니다. ccdb가 검사 명령을 주기적으로 실행해 완료되면 스레드를 재개합니다(재시작 후에도 유지, `docs/waits.md` 참조).

### CI/CD 자동화
- **Webhook 트리거** — GitHub Actions 또는 모든 CI/CD 시스템에서 Claude Code 작업 트리거
- **자동 업그레이드** — 업스트림 패키지 릴리스 시 봇 자동 업데이트
- **DrainAware 재시작** — 재시작 전 활성 세션 완료 대기
- **재시작 예약** — `POST /api/restart`로 세션 대기열을 보류하고 실행 중인 턴이 모두 끝나면 재시작합니다(`CCDB_RESTART_COMMAND` 사용 또는 봇을 닫아 감독 프로세스가 재시작). 이후 대기한 모든 항목을 순서대로 다시 실행합니다. `GET`로 상태 확인, `DELETE`로 취소합니다. [docs/session-queue.md](../../session-queue.md) 참조
- **자동 재개 마킹** — 모든 종료 시 활성 세션이 재개용으로 자동 마킹됨(`AutoUpgradeCog`를 통한 업그레이드 재시작, 또는 `ClaudeChatCog.save_running_turns()`를 통한 그 외 모든 정상 종료); 재시작 시 Claude는 이전 상태를 보고하고 구현 작업을 재개하기 전에 사용자와 재확인함
- **재시작 승인** — 업그레이드 확인을 위한 선택 단계입니다. 업그레이드 스레드의 ✅ 반응이나 상위 채널에 게시된 버튼으로 승인합니다. 새 메시지가 오면 계속 보이도록 버튼을 맨 아래에 다시 게시합니다. 요청 대기 중 봇이 종료되면 버튼을 제거하고 스레드에 요청이 더 이상 대기 중이 아님을 알립니다(릴리스 적용은 `/upgrade` 재실행).
- **수동 업그레이드 트리거** — `/upgrade` 슬래시 명령으로 인가된 사용자가 Discord에서 직접 업그레이드 파이프라인을 트리거할 수 있음(`slash_command_enabled=True`로 옵트인)

### 세션 관리
- **내장 도움말** — `/help`가 사용 가능한 모든 슬래시 명령과 기본 사용법을 표시함(에페메랄, 호출자만 볼 수 있음)
- **세션 동기화** — CLI 세션을 Discord 스레드로 가져오기(`/sync-sessions`); `/sync-settings`로 동기화 환경설정(스레드 스타일, 시간 창, 최소 결과 수) 보기 또는 변경
- **세션 목록** — 출처(Discord / CLI / 전체)와 시간 창으로 필터링하는 `/sessions`
- **스레드 검색** — `/search <query>`는 영구 스레드별 요약(첫 프롬프트)과 작업 디렉터리에서 키워드로 과거 스레드를 찾습니다. 보관되어 사이드바에서 숨겨진 스레드도 다시 여는 Discord 딥 링크와 함께 결과를 보기 쉬운 임베드로 표시합니다. `origin` 필터(Discord / CLI)는 선택 사항입니다. `body:True`를 추가하면 로컬 Claude 대화록 전체(`~/.claude/projects`)도 grep으로 검색해 대화 중간에만 나오는 단어를 찾습니다. 본문 일치 부분은 `💬` 배지와 함께 보여 주고 Discord 스레드가 없는 대화록에는 링크 대신 `claude --resume <id>` 힌트를 제공합니다. 다른 세션과 스킬에도 `GET /api/search`(`body=1` 추가)으로 같은 조회를 제공합니다. ccdb가 이미 보관한 데이터에 대한 `LIKE` 질의와 디스크 대화록에 대한 안전한 `grep`(`shell=True` 사용 안 함)으로 AI 토큰이 들지 않습니다.
- **세션 재개** — `/resume`이 최근 세션(최대 25개)의 선택 메뉴를 표시하고 선택한 세션을 새 스레드에서 재개함; 키워드 검색을 위한 선택적 `query` 매개변수(요약과 작업 디렉토리 매칭); 삭제된 스레드의 세션만 표시하는 선택적 `filter=orphaned`; 모든 채널이나 스레드에서 작동 — 항상 설정된 메인 채널에 새 스레드를 생성
- **재개 정보** — `/resume-info`가 터미널에서 현재 세션을 계속하기 위한 CLI 명령을 표시함(스레드 전용)
- **세션 지우기** — `/clear`가 현재 스레드의 Claude Code 세션을 리셋하여 새 스레드를 생성하지 않고 새로 시작함
- **시작 재개** — 봇 재시작 또는 크래시 후 Discord와 Console의 중단된 세션이 자동으로 재시작됨; `AutoUpgradeCog`(업그레이드 재시작), `ClaudeChatCog.save_running_turns()`(그 외 모든 정상 종료), 크래시 복구(SIGKILL, 메모리 부족)가 자동으로 마킹하거나, `POST /api/mark-resume`를 수동으로 사용
- **프로그래밍 방식 스폰** — `POST /api/spawn`이 모든 스크립트나 Claude 서브프로세스에서 새 Discord 스레드 + Claude 세션을 생성함; 스레드 생성 직후 논블로킹 201을 즉시 반환
- **스레드 ID 주입** — `DISCORD_THREAD_ID` env 변수가 모든 Claude 서브프로세스에 전달되어, 세션이 `$CCDB_API_URL/api/spawn`을 통해 자식 세션을 스폰할 수 있게 함
- **StatusLine 표시** — Claude Code `settings.json`에 `statusLine`이 구성되어 있으면, 각 세션 응답 후 그 출력이 Discord에 표시됨
- **Worktree 관리** — `/worktree-list`가 clean/dirty 상태와 함께 모든 활성 세션 worktree를 표시함; `/worktree-cleanup`이 고아가 된 clean worktree를 제거함(`dry_run` 미리보기 지원)
- **런타임 모델 전환** — `/model-show`가 현재 전역 모델과 스레드별 세션 모델을 표시함; `/model-set`이 재시작 없이 모든 새 세션의 모델을 변경함
- **런타임 도구 권한** — `/tools-show`가 현재 허용된 도구를 표시함; `/tools-set`이 도구를 켜고 끄는 선택 메뉴를 엶; `/tools-reset`이 `.env` 기본값으로 되돌림 — 모두 재시작 없이
- **컨텍스트 사용량** — `/context`가 시각적 진행 막대와 함께 컨텍스트 창 백분율을 표시함; 83.5% 자동 압축 임계값에 가까워지면 ⚠️ 경고; 에페메랄(호출자만 볼 수 있음)
- **속도 제한 사용량** — `/usage`가 5시간 및 7일 창에 대한 백분율 막대와 리셋까지 남은 시간 카운트다운과 함께 Claude API 속도 제한 활용도를 표시함; 활용도 ≥ 80%일 때 ⚠️ 플래그
- **대화 되감기** — `/rewind`는 과거 사용자 턴 선택 메뉴를 표시하고 선택한 지점에서 세션 JSONL을 잘라 해당 메시지와 그 뒤를 모두 제거합니다. 정확히 그 턴 직전 상태로 재개하며 Claude가 만든 작업 파일은 모두 유지합니다. 세션이 방향을 잃었을 때 유용합니다. Claude 세션 전용으로 Codex/로컬/pi/AG-UI에서는 거부하고 대화를 그대로 둡니다.
- **대화 포크** — `/fork`가 `--fork-session`을 통해 동일한 세션 상태에서 계속되는 새 스레드로 현재 스레드를 분기하여, 진정으로 독립적인 세션 사본을 생성함; 원본에 영향을 주지 않고 다른 방향을 탐색할 수 있게 함

### 컨텍스트 링크
- **스레드 생성 시 프로젝트 링크** — 새 스레드 이름이 구성한 프로젝트와 일치하면 `ContextLinksCog`가 해당 프로젝트의 링크 모음(노트, 저장소, 대시보드)을 간결하게 게시합니다. 스레드 이름에서 대소문자 구분 없이 부분 문자열을 찾아 **처음** 일치한 프로젝트를 쓰므로 구체적인 것부터 설정하세요.
- **무설정** — Cog는 항상 등록되지만 구성 파일이 생기기 전까지 조용합니다. 작업 디렉터리의 `context_links.json` 또는 `CONTEXT_LINKS_CONFIG`의 경로를 읽습니다. 파일이 없거나 잘못되면 예외를 내지 않고 기능을 끕니다.
- **두 종류 링크** — 일반 URL용 `{"label": ..., "url": ...}`와 구성의 `obsidian_vault`를 기준으로 확장하는 `{"label": ..., "obsidian": "path/to/note.md"}`이 있습니다.
- **버튼과 텍스트가 섞이는 이유** — Discord 링크 버튼은 `http(s)` URL만 받아 `obsidian://` URI는 임베드에 텍스트로 표시합니다. `/open/obsidian?vault=…&file=…`을 `obsidian://` URI로 302 리디렉션하는 기본 URL을 `CCDB_PUBLIC_API_URL`에 지정하면 실제 버튼이 됩니다. **ccdb는 이 리디렉션을 제공하지 않습니다**. 자체 엔드포인트를 지정하세요.

```json
{
  "obsidian_vault": "MyVault",
  "projects": [
    {
      "match": ["ccdb", "discord-bridge"],
      "links": [
        { "label": "Repo", "url": "https://github.com/ebibibi/ebi-agent-chat-relay" },
        { "label": "Notes", "obsidian": "Projects/ccdb.md" }
      ]
    }
  ]
}
```

### 보안
- **쉘 주입 없음** — `asyncio.create_subprocess_exec`만 사용, `shell=True` 절대 없음
- **세션 ID 유효성 검사** — `--resume`에 전달하기 전 엄격한 정규식 검사
- **플래그 주입 방지** — 모든 프롬프트 앞에 `--` 구분자
- **시크릿 격리** — 봇 토큰을 서브프로세스 환경에서 제거
- **실행 환경** — 운영자가 고른 OS 경계(`bwrap`, 에이전트 자체 샌드박스, 컨테이너 또는 다른 호스트) 안에서 실행합니다. 사용자는 `/sandbox`로 운영자의 허용 목록에서만 고를 수 있습니다. [docs/execution-environments.md](../../execution-environments.md) 참조
- **사용자 인증** — `allowed_user_ids`로 Claude를 호출할 수 있는 사용자를 제한
- **로그 주입 방지** — 로그에 기록하기 전에 사용자가 제공한 API 값을 정화함(개행 제거)
- **자격 증명 파일 추적 방지** — 운영자가 실제 파일 옆에 날짜별 백업(`.env.bak-…`)을 두고 각각에 유효한 봇 토큰이 있으므로 `.gitignore`는 `.env`뿐 아니라 `.env.*`까지 포함합니다. 템플릿은 추적하도록 `.env.example`를 명시적으로 다시 포함합니다.
- **로컬 모델 백엔드**(선택 사항) — `/backend local`은 자체 하드웨어의 모델로 스레드를 실행합니다. 로컬 실행도 공급자와 통신할 수 있어 ccdb는 업데이트 확인 및 분석을 끈 별도 CLI 홈을 관리하며 설정이 누락되면 시작을 거부합니다. [docs/local-backend.md](../../local-backend.md) 참조. `/ollama`로 Discord에서 런타임을 관리하며 선택한 모델이 실제로 사용됩니다. 몰래 다른 값을 적용할 환경 변수는 없습니다.
- **원격 AG-UI 백엔드**(선택 사항) — `/backend agui`는 ccdb의 세션 원장, 렌더링, 취소와 운영 제어를 유지하며 기존 Discord/Teams 세션 체계를 임의의 HTTP/SSE AG-UI 에이전트에 연결합니다. [docs/agui-backend.md](../../agui-backend.md) 참조
- **pi 백엔드**(선택 사항) — `/backend pi`는 Anthropic, OpenAI, Google, GitHub Copilot과 OpenAI 호환 로컬 서버를 한 에이전트로 통합하는 [pi](https://github.com/earendil-works/pi) CLI를 실행합니다. pi는 비대화 모드에서 샌드박스와 승인 루프가 없으므로 배포 환경에 `CCDB_PI_ALLOW_UNSANDBOXED=1`를 설정할 때까지 턴을 거부합니다(스레드별 설정은 Discord 사용자가 스스로 허용할 수 있어 금지). `CCDB_PI_APPROVE_PROJECT=1`가 아니면 프로젝트 로컬 `.pi/` 설정, 스킬과 확장도 거부합니다. [docs/pi-backend.md](../../pi-backend.md) 참조
- **`/ask` — 명시적 에스컬레이션**(선택 사항) — 익명화한 독립적인 질문 하나를 프로젝트 맥락, 파일, 도구 없이 강력한 외부 모델에 보내고 답변에서 실제 이름을 복원합니다. CLI가 도구를 추가할 때마다 다시 써야 하는 거부 목록 대신 빈 *허용* 목록(`--tools ""`)을 쓰고 실행 전마다 격리를 검증합니다. 먼저 로컬 판정기가 치환으로 질문 주제 자체가 가려졌는지 확인해 그렇다면 전송을 보류합니다(“`org-002`의 장단점”은 완벽히 익명화됐지만 답할 수 없음, `force: true`으로 재정의). [docs/escalation.md](../../escalation.md) 참조
- **익명화 게이트웨이**(선택 사항) — 프롬프트가 Claude나 Codex에 도달하기 전에 조직 식별 용어를 일관된 별칭으로 바꾸고 답에서 복원합니다. 로컬 모델이 치환 누락을 검사해 발견하면 기본으로 전송을 차단합니다. `CCDB_ANONYMIZE_POLICY=adopt`는 대신 보고된 용어의 별칭을 매핑 테이블에 만들어 전송하므로 새 고객 이름 때문에 사람이 규칙 파일을 수정할 때까지 명령이 멈추지 않습니다. 규칙 파일 작성 전까지 꺼져 있습니다. [docs/anonymization.md](../../anonymization.md) 참조
- **익명화된 대화**(선택 사항) — 로컬 릴레이가 파일, 명령 출력, 도구 인수를 포함해 Claude Code 또는 [ChatGPT 로그인](../../anonymization.md#codex)을 사용하는 Codex가 모델로 보내는 모든 내용의 이름을 바꾸고 답변에서 복원합니다. `ccdb anonymize install` 후 CPU에서 이름을 찾으며, 보호할 수 없는 것은 거부합니다. Console에서 컨텍스트나 프로젝트별로 켜거나 `/anonymize on`으로 대화 하나에만 켤 수 있습니다. [docs/anonymize-contexts.md](../../anonymize-contexts.md) 및 [docs/anonymization.md](../../anonymization.md#anonymizing-a-whole-conversation) 참조

---

[할 수 있는 일](features.md) · **기능 참조** · [시작하기](getting-started.md) · [자동화, 스케줄러 및 REST API](automation.md) · [아키텍처와 프로젝트 배경](architecture.md)
