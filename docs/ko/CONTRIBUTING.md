# Ebi Agent Chat Relay에 기여하기

기여에 관심을 가져 주셔서 감사합니다! Claude Code로 만든 이 프로젝트는 사람과 AI 에이전트의 기여를 모두 환영합니다.

## 외부 풀 리퀘스트를 환영합니다

협업자로 등록할 필요가 없고 버그 수정, 테스트, 문서 수정이나 번역에는 사전 문의도 필요 없습니다. 저장소를 포크하고 풀 리퀘스트를 여세요.

- **DCO나 CLA가 없습니다.** 서명하거나 `Signed-off-by` 줄을 추가할 필요가 없습니다. 프로젝트는 MIT 라이선스이며 풀 리퀘스트를 열면 기여에도 같은 MIT 라이선스를 적용하는 데 동의합니다(유입 = 배포).
- 자신의 Claude Code, Codex 등 **AI가 작성한 풀 리퀘스트도 좋습니다**. 사람과 같은 기준으로 작동하고 테스트를 거쳤으며 설명할 수 있어야 합니다.
- **큰 변경**(새 백엔드나 프런트엔드, 보안 모델이나 공개 구성 인터페이스 변경)은 시간을 들이기 전에 설계에 합의할 수 있도록 이슈나 [토론](https://github.com/ebibibi/ebi-agent-chat-relay/discussions)을 먼저 여세요.
- **보안 문제는 이슈로 올리지 마세요.** 비공개로 신고하세요. [`.github/SECURITY.md`](../../.github/SECURITY.md) 참조.

## 포크부터 출시까지

| 단계 | 진행 내용 | 담당 |
|---|---|---|
| 1. 이슈 | `main` 대상 풀 리퀘스트는 모두 이슈 하나를 닫아야 합니다(`require-linked-issue` 검사). 기존 이슈를 사용하거나 문제와 완료 기준을 담아 새로 여세요. | 기여자 |
| 2. 브랜치 | 포크 후 `main`에서 분기합니다(이름은 아래 참조). | 기여자 |
| 3. 풀 리퀘스트 | `main` 대상으로 열고 설명에 `Closes #<issue>`을 넣습니다. 템플릿에 검사 목록이 있습니다. | 기여자 |
| 4. CI 승인 | 포크에서 시작한 워크플로는 관리자 승인을 기다립니다(모든 외부 기여자에게 필요). 변경에 대한 판단이 아닌 안전 절차입니다. 며칠 이상 기다렸다면 풀 리퀘스트에 댓글을 남기세요. | 관리자 |
| 5. CI | `test (3.12)` 및 `test (3.13)`에서 `ruff check`, `ruff format --check`, `pyright`, `pytest`(분기 커버리지 75% 이상)를 실행합니다. CodeQL(`Analyze`), `require-linked-issue`, `console-browser`도 실행합니다. `console-browser`는 모든 [Console 브라우저 테스트](#console-브라우저-테스트)와 [Console 접근성 검사](#console-접근성-검사)가 통과해야만 통과합니다. 모든 검사를 통과해야 합니다. | 자동 |
| 6. 검토 | 관리자가 모든 외부 풀 리퀘스트를 검토합니다. 소유자 PR만 자동 승인되도록 설계했습니다. 질문이나 변경 요청이 있을 수 있습니다. | 관리자 |
| 7. 병합 | `main`에 스쿼시 병합합니다. | 관리자 |
| 8. 출시 | 버전 변경 PR이 열려 있으면 대상 병합을 한 번의 자동 패치 출시에 포함합니다([버전 관리](#버전-관리) 참조). 직접 버전을 올리지 않습니다. | 자동 |

변경과 무관한 이유로 CI가 실패하면 풀 리퀘스트에 알려 주세요. 통과시키려고 검사를 끄거나 커버리지 기준을 낮추지 마세요.

## 브랜치 작업 흐름

간단한 PR 기반 **GitHub Flow**를 사용합니다.

```
main (always releasable)
  ├── feature/add-xxx   → PR → CI passes → review → merge
  ├── fix/issue-123     → PR → CI passes → review → merge
  └── (direct push to main is not allowed)
```

### 단계

1. **이슈를 열거나 선택**합니다(필수, 풀 리퀘스트가 하나를 닫아야 함).
2. 저장소를 **포크**합니다(쓰기 권한이 있으면 브랜치 생성 가능).
3. `main`에서 **브랜치를 만듭니다**.
   ```bash
   git checkout -b feature/your-feature-name
   ```
4. **변경을 적용**합니다. 코드를 작성하고 테스트를 추가합니다.
5. 브랜치를 **푸시**하고 설명에 `Closes #<issue>`을 넣어 `main` 대상 **PR을 엽니다**.
6. 관리자가 실행을 승인하면 **CI가 실행**됩니다. Python 3.12/3.13 테스트, 린트, 타입 검사와 Console 브라우저 테스트, CodeQL 보안 분석을 수행합니다.
7. CI 통과와 PR 검토 후 **main에 스쿼시 병합**됩니다.

### 브랜치 이름 규칙

- `feature/description` — 새 기능
- `fix/description` 또는 `fix/issue-123` — 버그 수정
- `docs/description` — 문서만 변경
- `refactor/description` — 동작 변경 없는 코드 구조 개선

## 개발 환경 설정

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv sync --dev
make setup   # register git hooks (one-time per clone)
```

> 새로 클론할 때마다 **`make setup`가 필수입니다**. git이
> `.githooks/`의 커밋 전 훅을 사용하도록 설정하며 스테이징한 Python 파일을 자동 포맷하고 린트합니다.
> 설정하지 않으면 훅이 실행되지 않아 잘못된 코드가 로컬 검사를 통과할 수 있습니다.
> CI에서는 잡히겠지만 예상치 못한 빌드 실패를 보게 됩니다.
>
> 언제든 `make check-setup`로 환경 준비 상태를 확인하세요.

체크아웃을 Claude Code에서 열면 `.claude/settings.json`의 프로젝트 훅도 프롬프트를 보낼 때
`core.hooksPath`를 `.githooks`로 설정하고, Claude가 체크아웃의 Python 파일을 편집할 때마다 해당 파일을 포맷합니다.
포매터에는 `PATH`에 있는 `python3`와 해당 체크아웃에서 `uv sync --dev`가 만드는 환경이 필요하며,
없으면 아무 작업도 하지 않습니다. 새 워크트리마다 `uv sync --dev`도 실행하세요.

## 테스트 실행

```bash
uv run pytest tests/ -v --cov=claude_discord
```

PR 제출 전에 모든 테스트가 통과해야 합니다.

테스트 하나가 5분 넘게 실행되면 멈춘 것으로 간주합니다. pytest는 테스트가 멈춘 줄과 무엇을 기다리는지 출력한 뒤 전체 실행을 종료합니다. CI 로그에서 `Timeout (0:05:00)!`을 찾으세요. 그 위에 마지막으로 이름이 나온 테스트가 해당 테스트입니다.

### Console 브라우저 테스트

CI는 모든 `tests/*.browser.cjs` 파일을 실행하며, 하나라도 실패하면 병합이 차단됩니다(`console-browser`). 다음 절의 패키지를 설치한 뒤 파일 하나 또는 전체를 실행하세요.

```bash
node --test tests/console_phone_squeeze.browser.cjs
tests/run_browser_tests.sh
```

실패한 파일은 단독으로 한 번 더 실행됩니다. 두 번 실패하면 검사가 실패하고, 한 번만 실패하면 풀 리퀘스트에 경고가 표시됩니다.

`console_phone_squeeze`는 화면에 다 들어가지 않을 만큼 많은 내용을 넣고 작은 휴대폰 화면에서 모든 뷰를 엽니다. 목록 위에 행을 추가할 때는 `flex-shrink: 0`을 지정하세요. 가로로 스크롤되는 행에는 최소 높이가 없어서 긴 목록에 눌려 보이지 않게 됩니다.

### Console 접근성 검사

Console의 마크업, 스타일, 키보드 처리 또는 목록 업데이트를 변경했다면 CI가 `console-accessibility`로 실행하는 브라우저 검사를 실행하세요. CI는 Node 22를 사용합니다.

```bash
npm install --no-save --ignore-scripts playwright@1.63.0 axe-core@4.14.1
./node_modules/.bin/playwright install --with-deps chromium
node --test tests/console_accessibility.browser.cjs
```

이 검사는 README 스크린샷 화면(Focus, 스레드 트리, 휴대폰 레이아웃)을 샘플 데이터로 영어와 일본어에서 엽니다. 텍스트 대비가 낮거나, `tests/console_a11y/`에 나열된 axe-core 구조 및 레이블 규칙을 위반하거나, 컨트롤이 24px(너비 700px 이하 화면에서는 44px)보다 작으면 실패합니다. 키보드 포커스, 휴대폰 컨트롤, [목록 업데이트 일시 중지](../console.md#pause-list-updates)는 별도 테스트로 확인합니다. 컨트롤 테두리나 포커스 링의 대비는 측정하지 않으므로 눈으로 확인하세요. 검사를 추가하려면 `tests/console_a11y/`에 `.cjs` 파일을 넣으세요. 자동으로 인식됩니다. `node_modules/`는 `.gitignore`에 없으므로 커밋에 포함하지 마세요.

## 실제 봇으로 테스트하기(개발 워크트리 모드)

단위 테스트만으로는 Discord 인터페이스 동작을 전부 다루지 못합니다. 이 저장소에서 봇을 실행한다면 워크트리를 가리키게 해 재설치나 편집 가능 설치 조정 없이 기본 트리 대신 자신의 브랜치를 로드할 수 있습니다.

```bash
git worktree add ../wt-my-feature -b feature/my-feature
cd ../wt-my-feature
make dev-on    # write ~/.ccdb-dev-worktree and restart the bot
# ... exercise the change on Discord ...
make dev-off   # remove the marker and restart back onto the main tree
make drift     # is the bot running the newest code on origin/main?
```

`make dev-on`는 워크트리 경로를 `~/.ccdb-dev-worktree`에 기록합니다. `scripts/pre-start.sh`가 설치한 임포트 훅이 표시 파일을 읽어 `claude_discord` / `claude_code_core` 임포트를 워크트리로 돌립니다. `dev-on` / `dev-off`는 `discord-bot`이라는 systemd 유닛을 재시작합니다. 배포 환경이 다르면 Makefile을 조정하세요.

**개발 모드는 자동 만료되지 않습니다.** `make dev-on`를 잊으면 별도 브랜치가 운영 환경에 무기한 남아 병합된 PR이 모두 배포된 *것처럼 보이기만* 합니다. `make drift`(`scripts/check-deploy-drift.sh`)로 확인하세요. 워크트리와 브랜치 이름, 해당 커밋이 `origin/main`의 조상인지, 그 결과 실행되지 않는 병합 커밋 수와 개발 모드 지속 시간을 알려 줍니다. 로컬 `main`도 오래됐을 수 있어 원격 참조와 비교합니다. `pre-start.sh`는 부팅마다 같은 보고서를 출력합니다.

**기본 트리 모드도 오래될 수 있습니다.** 개발 워크트리만 확인하고 그 외에 전부 `OK`을 반환하면 처음 의도한 경우만 보고하고 나머지는 놓칩니다. 체크아웃을 갱신하는 것은 `pre-start.sh`뿐이라 재시작하지 않은 봇은 부팅 전 병합분만 계속 제공합니다. 트리는 `main`로 표시되고 모든 `git pull`가 계속 성공하므로 이 역시 알아차리기 어렵습니다. 따라서 `make drift`는 *실행 중인 프로세스*도 `origin/main`와 비교합니다. 재시작 없이 pull만 해도 달라지지 않으므로 체크아웃 지연 대신 서비스의 `ActiveEnterTimestamp`를 기준으로 봇 시작 후 들어온 커밋을 확인합니다. 그중 **가장 오래된** 커밋이 기다린 시간을 보고해야 최신 커밋 나이가 아닌 실제 대기 시간을 알 수 있습니다. 재시작하면 진행 중인 세션이 사라져 일부러 모아서 처리하므로 첫날부터 보고하되 `CCDB_STALE_DAYS`(기본 `3`)을 넘어야 실패합니다. systemd가 없거나 유닛을 읽을 수 없으면 그대로 알립니다. `CCDB_SERVICE`로 유닛 이름(기본 `discord-bot`)을 재정의합니다.

**재시작으로 실제 차이가 생기는 커밋만 셉니다.** 재시작하면 모든 진행 중인 세션이 종료되므로 그럴 가치가 있을 때만 알려야 합니다. 그렇지 않으면 운영자가 거절해 며칠씩 검사가 실패한 채 남고 결국 아무도 읽지 않습니다. `docs/`, `tests/`, `examples/`, `.github/`, `LICENSE` 또는 최상위 `*.md`만 변경한 커밋은 봇 동작을 바꿀 수 없습니다. `uv.lock`만 변경하고 갱신한 의존성 모두에 `dependency-type: direct:development`을 표시한 Dependabot 업데이트도 마찬가지입니다. 둘 다 건너뛰고 실제로 재시작이 필요한 가장 오래된 커밋에서 경과 시간을 계산합니다. 파일 목록을 읽지 못하는 커밋을 포함해 나머지는 모두 셉니다. 분류할 수 없으면 무해하다고 가정하지 않고 포함합니다.

종료 코드: `0`은 최신 코드 실행 또는 병합된 코드로 개발 모드 실행, `1`은 불일치(미병합 코드로 개발 모드 실행 또는 기준을 넘겨 병합분 미배포), `2`는 개발 모드 설정은 있으나 사용할 수 없음입니다. 마지막 경우 표시 파일이 잘못된 위치를 가리켜 훅이 조용히 기본 트리로 돌아갑니다.

돌아가기 전에 `.env`를 확인하세요. 자신의 브랜치만 이해하는 값은 기본 트리에서 기본값으로 대체되어 오류 없이 동작이 바뀝니다.

## 코드 스타일

- **포매터**: `ruff format`
- **린터**: `ruff check`
- **타입 힌트**: 모든 함수 시그니처에 필수
- **Python**: 3.12 이상(최신 문법은 `from __future__ import annotations` 사용)

```bash
uv run ruff check claude_discord/
uv run ruff format claude_discord/
```

## Discord 스레드 생성

모든 `create_thread()` 호출에 공통 자동 보관 기간을 전달해야 합니다.

```python
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

thread = await channel.create_thread(
    name=name,
    auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
)
```

Discord는 스레드 생성 시 기간을 확정하며 기본값이 짧습니다. 보관되면 채널 스레드 목록에서 빠져 사용자가 아직 열려 있다고 보는 대화가 삭제된 듯 보입니다. `tests/test_thread_policy.py`는 `claude_discord/`과 `examples/ebibot/cogs/`의 예제 Cog를 모두 검사해 키워드를 생략하거나 상수 대신 숫자를 직접 쓰면 실패합니다. 호출 패키지와 무관한 Discord 동작 규칙이므로 사용자 지정 Cog에도 적용합니다.

## 배포 소스에 개인 정보 넣지 않기

이 저장소는 공개되어 있고 `examples/ebibot/`는 실제 인스턴스 구성이므로 개인 정보가 들어오기 쉽습니다. Cog가 *왜* 있는지 설명하는 독스트링을 쓰는 것은 자연스럽고 그 과정에서 누구의 작업 흐름을 위한 것인지 이름을 적기 쉽습니다.

`tests/test_no_personal_identifiers.py`는 `claude_discord/`, `claude_code_core/`, `claude_teams/`과 `examples/`를 검사해 배포 소스에 실명이 나오면 실패합니다. 의도적으로 주제를 제외하고 이름만 검사합니다. “일본어 금지” 같은 포괄 규칙이나 누군가 쓸 법한 도구 목록은 오탐을 낳아 무시되기 쉽고 무시되는 검사는 보호 기능을 잃습니다.

특정 개인의 관례가 꼭 필요하면 저장소에 넣지 말고 외부에서 참조하세요. `ThreadCompletionCog`가 참고 패턴입니다. Cog는 범용 부분(일괄 처리, 세션과 대화록 찾기, 매니페스트)을 맡고 `THREAD_COMPLETION_PROMPT_FILE`이 지정한 파일에서 인스턴스별 지침을 읽습니다. 경로를 읽지 못하면 작업을 버리지 않고 범용 프롬프트를 사용합니다.

## 프로젝트 구조

- `claude_code_core/` — 백엔드 독립 코어 라이브러리: `SessionBackend` 프로토콜, `ClaudeRunner`, `CodexRunner`, `create_backend()` 팩토리, 파서, 타입, SQLite 모델
- `claude_discord/claude/` — 하위 호환성을 위해 `claude_code_core`에서 다시 내보냄
- `claude_discord/cogs/` — Discord.py Cog(채팅, 스킬 명령, 웹훅 트리거, 자동 업그레이드)
- `claude_discord/database/` — SQLite 세션 및 알림 영구 저장
- `claude_discord/discord_ui/` — Discord UI 구성 요소(상태, 분할기, 임베드)
- `claude_discord/console/` — 인증된 콘솔 API, 대화 저장, 메시지 검색 및 선택적 Workspace 연동. `static/`에 웹 클라이언트 포함. [콘솔 가이드](../console.md) 참조
- `claude_discord/jobs/` — 비공개 명령 작업과 `ccdb jobs` 명령. [비공개 작업](../private-jobs.md) 참조
- `claude_discord/ext/` — 선택적 확장(REST API 서버, aiohttp 필요)
- `tests/` — pytest 테스트 모음

## 변경 제출

1. 저장소를 포크하고 기능 브랜치를 만듭니다.
2. 새 기능의 테스트를 작성합니다.
3. 푸시 전 로컬에서 실행합니다(CI와 같은 명령).
   ```bash
   uv run ruff check claude_discord/ claude_teams/
   uv run ruff format --check claude_discord/ claude_teams/
   uv run pyright claude_discord/ claude_teams/
   uv run pytest tests/ --cov=claude_discord --cov-branch --cov-fail-under=75
   ```
4. 무엇을 왜 바꿨는지 명확히 설명하고 이슈를 닫는 PR(`Closes #123`)을 제출합니다.
5. 관리자 승인 후 CI가 실행되며 모든 검사를 통과해야 합니다.

## 버전 관리

자동 버전 관리를 사용하므로 일반 기여에서는 **직접 버전을 올릴 필요가 없습니다**.

- **자동 패치 출시**: `main`에 병합할 때마다 조건을 충족하면 패치 버전이 자동 증가합니다(예: `1.3.0` → `1.3.1`). 버전 변경을 병합하면 자동 생성 노트와 함께 태그가 붙은 GitHub Release(`v1.3.1`)로 게시됩니다. 출시 공지는 마이너 및 메이저 버전을 출시할 때만 게시합니다. 문서는 영어로 수정하세요. [번역 동기화](../translation-sync.md)는 출시 일정과 관계없이 영어 원문의 변경 사항을 추적합니다. 버전 변경은 `main`에 직접 들어가지 않습니다. `issue-driven-main` 규칙 세트의 우회 목록이 비어 있어 워크플로가 `auto/bump-v<version>` PR을 열고(모든 PR이 이슈를 닫아야 하므로 별도 이슈 포함) 다른 PR과 똑같이 병합합니다. 이후 병합도 열린 버전 변경 PR에 포함됩니다. 출시가 지연되면 [워크플로가 열린 버전 변경 PR을 확인하는 방법](merge-events.md#워크플로가-열린-버전-변경-pr을-확인하는-방법)을 참고하세요.
- **수동 마이너/메이저 출시**: 마이너나 메이저 버전(예: `1.4.0`)을 출시하려면 `pyproject.toml`과 `CHANGELOG.md`를 직접 갱신하고 `uv lock`를 실행해 `uv.lock`의 편집 가능 항목 버전을 맞춘 뒤 PR 제목에 `[release]`를 포함하세요. 패치 증가 없이 현재 버전에 태그를 달아 GitHub Release로 게시합니다.
- **깨끗한 컴퓨터 테스트**: 마이너나 메이저 출시에는 [`clean-install`](../clean-install-test.md) 검사를 통과해야 합니다. 이 검사는 새 컴퓨터에서 README를 따라 설치하고 Console을 사용한 뒤 재시작하고 이전 릴리스에서 업그레이드한 다음 롤백합니다. 릴리스 워크플로는 이 검사 없이 `x.y.0`에 태그를 달지 않습니다.

## 새 Cog 추가

1. `claude_discord/cogs/your_cog.py` 생성
2. Claude CLI 실행에는 `_run_helper.run_claude_with_config(RunConfig(...))` 사용(기존 `run_claude_in_thread()` 호환 계층도 사용 가능하지만 `run_claude_with_config` 권장)
3. `claude_discord/cogs/__init__.py`에서 내보내기
4. `claude_discord/__init__.py` 공개 API에 추가
5. `tests/test_your_cog.py`에 테스트 작성

## AI 생성 코드에 관하여

이 프로젝트는 Claude Code가 작성했습니다. 기여할 때 Claude Code나 다른 AI 도구를 사용해도 좋습니다. 코드가 작동하고 테스트됐으며 타당한지만 확인해 주세요.
