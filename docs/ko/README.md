# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**모든 코딩 에이전트를 한곳에서 지휘하세요.** Claude Code, OpenAI Codex, 로컬 모델, pi와 AG-UI 에이전트를 나란히 실행하고 데스크톱이나 휴대폰의 전용 웹 콘솔(Entra ID 로그인 지원), Discord, Microsoft Teams 어디에서나 대화하세요. 강력한 모델에 관리를, 저렴한 모델에 실무를 맡기고 직접 판단해야 할 때만 개입하세요.

**[English](../../README.md)** | **[日本語](../ja/README.md)** | **[简体中文](../zh-CN/README.md)** | **[Español](../es/README.md)** | **[Português](../pt-BR/README.md)** | **[Français](../fr/README.md)**

![Ebi AI Console에서 Claude Opus 관리 에이전트가 Codex와 로컬 모델의 하위 에이전트를 조율하는 모습](../images/readme/console-family.png)

<sub>이 README의 모든 스크린샷은 가상 예시 데이터를 사용합니다. [`scripts/readme_screenshots.cjs`](../../scripts/readme_screenshots.cjs)로 다시 생성할 수 있습니다.</sub>

## [6.3](../releases/v6.3.0.md)의 새로운 기능

**매일 아침 AI에게 같은 일을 부탁하고 있나요? 이제 부탁하지 않아도 시작되게 하세요.** **🗓 Schedules**는 다음에 실행될 작업, 실패한 작업과 모든 결과를 한 화면에 보여 줍니다. 결과에서 한 번만 누르면 해당 대화가 열립니다.

![Schedules 화면: 확인할 실패, 다음에 실행될 작업, 일정과 그 결과](../images/schedules/schedules.png)

- **템플릿으로 시작하거나 그냥 부탁하세요.** 대화에서 "평일 9시마다 새 이슈를 요약해 줘"라고 말하거나 잘 진행된 대화를 일정으로 만드세요. 필요한 스킬이 포함되어 있어 에이전트가 방법을 알고 있습니다.
- **매일, 선택한 요일, 몇 시간마다 또는 한 번만.** 같은 화면에서 편집, 일시 정지, 지금 한 번 실행, 삭제를 할 수 있습니다.
- **실패가 묻히지 않습니다.** 아직 아무도 확인하지 않은 실패 수가 메뉴에 표시됩니다.
- **직접 만든 명령도 실행합니다.** 시간 제한, 재시도와 로그를 갖춰 스크립트를 제시간에 AI 없이 실행하세요. [비공개 작업](../private-jobs.md).
- **표준 작업.** 목표 확인을 켜거나, 선택 사항인 [Ebi Workspace](../console.md#optional-ebi-workspace) 2.5가 있다면 **File notes**를 켜세요.
- **서버 없이 시작할 수 있습니다.** 일정은 컴퓨터가 깨어 있는 동안 실행되고 놓친 작업은 나중에 한 번 실행됩니다. 매일 제시간에 실행하려면 [컴퓨터를 켜 두세요](../always-on.md). [가이드](../schedules.md).

## [6.2](../releases/v6.2.0.md)의 새로운 기능

**이제 익명화된 대화를 Codex에서도 쓸 수 있습니다. 이미 사용 중인 ChatGPT 로그인 그대로 작동합니다.** API 키도 별도 청구도 없습니다. 파일, 명령 출력, Codex가 작성하는 프로그램에 있는 이름을 내 컴퓨터에서 바꾸고 답변에서는 원래 이름으로 되돌립니다. [작동 방식과 한계](../anonymization.md#codex).

## [6.1](../releases/v6.1.0.md)의 새로운 기능

**고객 문서에 가장 좋은 모델을 쓰고 싶지만 고객 이름이 내 컴퓨터 밖으로 나가서는 안 됩니다.** 컨텍스트의 🛡️ 익명화를 한 번만 켜세요. 그곳의 모든 Claude Code 대화에서 모델로 무엇이든 보내기 전에 내 컴퓨터에서 이름을 바꾸고, 답변에서는 원래 이름으로 되돌립니다.

![익명화가 켜진 대화: 헤더에 상태와 이유가 표시되고 Console에는 실제 이름이 보임](../images/guide/en/anonymize-conversation.png)

- **입력한 메시지만이 아닙니다.** 에이전트가 읽는 파일, 명령 출력, 도구 인수도 대상입니다. 내 파일과 명령, Console에는 실제 이름이 그대로 유지됩니다.
- **내 CPU에서 실행됩니다.** GPU도 다른 서비스도 필요 없습니다. `ccdb anonymize install`로 탐지기를 한 번만 설치하세요(약 3GB).
- **컨텍스트마다 On, Off 또는 Inherit.** 보내기 전에 상태와 이유를 볼 수 있습니다. 실행할 수 없으면 아무것도 보내지 않습니다. [가이드](../anonymize-contexts.md).
- **한계를 알고 쓰세요.** 탐지가 이름을 놓칠 수 있으므로 알고 있는 이름은 사전에 추가하세요. 이런 대화에서는 이미지, PDF 파일, 웹 검색, MCP 서버와 다른 백엔드를 사용할 수 없습니다. Codex는 ChatGPT 로그인 그대로 사용할 수 있습니다. [보호하지 못하는 것](../anonymization.md#what-it-does-not-protect-1).

## [6.0](../releases/v6.0.0.md)의 새로운 기능

**오늘 스레드를 스무 개 끝냈습니다. 그중 몇 개가 중요한 일에 다가가게 했나요?** 에이전트를 쓰면 많은 일을 쉽게 끝낼 수 있지만 그중에는 원하는 곳으로 이어지지 않는 일도 있습니다. 6개월 후, 몇 년 후 또는 인생에서 이루고 싶은 것은 [목표](goals.md)에 적고 매일의 작업이 그쪽으로 나아가는지 확인하세요. 작업 하나에는 목표가 필요 없습니다.

![목표: 지난 7일과 30일 동안 목표에 도움이 된 대화의 비율과 목표별 프로젝트, 마일스톤, 다음 행동](../images/guide/en/goals-activity.png)

- **🧭 플러그인 없이 쓰는 목표.** 목표와 달성 기준을 저장하고 **Plan with AI** 또는 **💬 Talk to AI**를 선택하세요. 목표에서 시작한 대화는 그 목표에 계속 연결됩니다. 플러그인이나 외부 스케줄러는 필요하지 않습니다. [Console만으로 시작하기](goals.md#console만으로-시작하기).
- **지금 챙겨야 할 목표 확인.** 목표 화면과 Secretary 홈에 멈췄거나 날짜가 지났거나 빠진 항목이 있는 목표를 최대 세 개까지 이유와 다음 단계 하나와 함께 보여 줍니다. AI 없이 정해진 규칙으로 찾습니다. [작동 방식](goals.md#지금-내가-챙겨야-할-목표-확인하기).
- **🧭 목표와 차분히 마주하기.** 조용한 화면에서 목표 자체를 AI와 다시 생각해 보세요. AI는 한 번에 하나씩 질문하며 다른 작업을 시작하지 말라는 지시를 받습니다. [작동 방식](goals.md#목표와-차분히-마주하기).
- **관심이 어디로 향했는지 확인.** 선택 사항인 [Ebi Workspace](../console.md#optional-ebi-workspace)의 노트 같은 목표 노트를 연결하면 대화를 목표별로 분류하고 7일·30일 비율을 보며 관심을 전혀 받지 못한 목표를 찾을 수 있습니다. **Review goals with AI**는 이번 주에 집중할 일과 그만둘 일을 제안합니다. 결정은 직접 내립니다.
- **⚙️ 표준 작업.** **Schedules**에서 [목표 정합성 확인](../routines.md)을 한 번 또는 매일 실행하세요. 모델 호출은 사용하지 않습니다. 운영자는 신뢰할 수 있는 작업을 등록할 수 있고 사용자는 이를 실행, 일시 정지, 재시도할 수 있습니다. [가이드](guide/automation.md#console의-기본-제공-일정).
- **📣 네트워크별 소셜 게시 대상.** 네트워크마다 언어 하나 또는 한 게시물에 두 언어를 고르고 직접 작성한 지시를 추가하세요. [가이드](guide/features.md#빠른-등록에서-소셜-네트워크에-게시).
- **ℹ️ About this Console**은 실행 중인 버전, 릴리스 노트, 가이드와 이슈 양식을 보여 줍니다.
  그 안의 **⏱ Load times**는 콘솔을 여는 데 걸리는 시간과 느린 API 경로를 보여 줍니다. [가이드](../console.md#how-long-the-console-takes).

5.x에서 업그레이드하나요? [업그레이드 및 롤백 절차](../releases/v6.0.0.md#upgrade-from-5x)를 읽어 보세요.

## 사람들이 사용하는 이유

| | |
|---|---|
| 🖥️ **에이전트 감독용 GUI** | Ebi AI Console은 모든 에이전트 스레드를 *누구 차례인지*에 따라 정렬해 한 화면에 보여 줍니다. 다음 할 일을 알려 주고 터미널을 열지 않고도 답장, 파일 첨부, 모델 전환, 일시 정지와 중지가 가능합니다. |
| 📱 **여러 프런트엔드** | Discord, Microsoft Teams, 전용 웹 콘솔 중 하나를 쓰거나 한 프로세스에서 동시에 모두 쓰세요. 팀의 Teams 테넌트에 릴레이를 연결하고 Entra ID, Google, 원하는 OIDC 공급자 또는 패스키로 콘솔에 로그인하세요. |
| 🔀 **여러 실행 도구** | Claude Code, OpenAI Codex, 로컬 모델, pi CLI, 임의의 AG-UI 에이전트 중 대화별로 하나를 고르고 스레드 도중에 바꿔도 대화가 그대로 인계됩니다. |
| 💸 **비용을 고려한 다중 에이전트** | 최상의 모델에서 실행되는 관리 에이전트가 저렴하거나 정액제인 모델의 하위 에이전트에 위임합니다. 분류에는 가장 저렴한 모델을 쓰고 이미 결제 중인 구독을 활용합니다. |
| 🛡️ **충돌 없는 병렬 작업** | 각 세션은 자체 git 워크트리에서 작업하고 다른 세션의 작업을 확인하며 작업 대상을 선점합니다. 에이전트 열 개가 한 저장소에서 일해도 서로 덮어쓰지 않습니다. |

---

<a id="whats-new-in-v5"></a>

## 🖥️ Ebi AI Console — 터미널을 지켜보는 대신 에이전트를 감독하세요

![집중 보기에서 콘솔이 다음 할 일을 고르고 에이전트의 답장 초안을 표시합니다](../images/readme/console-focus.png)

에이전트 여러 개를 실행하기는 쉽지만 하나하나 파악하기는 어렵습니다. 콘솔은 **“지금 뭘 해야 하지?”**라는 질문에 먼저 답합니다.

- **Workspace 목표** — Focus와 공통으로 쓰는 입력란에 요청을 입력하세요. 목표를 선택하면 작업이 연결됩니다. **AI starts right away**를 선택하면 제출 즉시 작업이 시작되고 선택하지 않으면 할 일로 저장됩니다. 사이드바의 **⚙️ Settings** 아래에서 **Social destinations**를 선택하거나 **Post to social networks** 옆의 톱니바퀴를 누르세요. 네트워크마다 언어 하나 또는 한 게시물에 두 언어(예: **English → Japanese**)를 고르고 ✏️로 직접 지시를 추가하세요. 콘솔이 설정을 기억하므로 모든 기기에서 그대로 사용할 수 있습니다. 이번 요청에만 게시 옵션을 선택하고 원문, 첨부 파일 수, 게시 대상, 언어와 지시를 확인하세요. 에이전트는 작업을 시작할 때 기존 연동을 통해 게시합니다. 결과는 스레드에서 확인하세요. **Goals and outcomes**에서는 목표별 성공 기준 바로 아래에서 결정 카드에 답합니다. 축 필터에서 **All**을 선택하면 목표가 없는 작업의 **Unlinked decisions**가 표시됩니다. **Goal tree**에서 **AI review and next steps**의 **Reconcile all goals**를 선택하세요. 확인하면 필터로 숨겨진 목표까지 모든 목표의 진행 상황과 작업이 업데이트됩니다. **Review goals with AI**를 선택하고 확인하면 평소 AI 할당량을 사용하는 대화가 시작됩니다. 에이전트는 최근 작업을 검토해 우선할 일과 미룰 일을 제안하고 목표 노트를 수정하기 전에 승인을 요청합니다. 보드에는 날짜가 있는 보고서와 대화 링크가 표시됩니다. 목표 노트를 변경하면 이전 프로젝트 종합 보고서는 숨겨집니다. 일일 검토를 켜면 최근 일일 보고서도 최대 세 건까지 보입니다. **Dates and focus**를 펼치면 AI 호출 없이 날짜와 기록된 집중 항목에 따라 선정한 활성 목표가 최대 두 개 표시됩니다. 목표를 열면 완료 기준, 기한, 마일스톤과 연결된 Workspace 작업이 보입니다. 작업 스레드를 열거나 작업을 위임하고 완료 표시하거나 다른 작업을 추가할 수 있습니다. 노트에 적힌 대시보드는 링크로 표시됩니다. 7일 및 30일 통계는 목표에 연결된 스레드 비율을 나타내며 소요 시간이나 완료 진척도를 뜻하지 않습니다.
- **집중 보기** — 도구가 없는 저렴한 모델이 새 활동이 있는 각 스레드를 읽고 우선순위, 기한, 다음 단계와 특정 장소(📍 사무실, 집)가 필요한지 기록합니다. 다음 할 일은 맨 위에 고정됩니다. 사람이 직접 지정한 값이 항상 우선합니다.
- **집중 모드** — 🎯 스레드 하나를 전체 화면으로 보거나 🔁 직접 처리해야 할 일을 스레드별로 진행하세요. 답변을 보내면 다음 항목이 열립니다. 항목별 예상 소요 시간(⚡ 즉시 / ⏱ 짧게 / 🧘 깊이)을 보고 5분 남았을 때 빠른 일만 끝낼 수 있습니다.
- **별도 창** — 🪟 한 스레드를 두 번째 모니터 등 별도 창에 두고 기본 콘솔에서 다음 작업으로 넘어가세요. 기본 창처럼 스트리밍과 전송이 됩니다.
- **누구 차례인지에 따라 정렬** — ❓ 답변 대기, 👀 검토 필요, 📋 직접 할 일, ⚠️ 실패, 실행 중, 유휴, 완료로 나뉩니다. 에이전트가 릴레이를 통해 결과를 보고해 추가 지시 없이도 보드가 정확하게 유지됩니다. 다음 단계 없이 끝난 턴에는 후속 질문을 한 번 보내고, 그래도 정해지지 않으면 사용자에게 카드를 보냅니다. [턴이 끝나는 방식](../turn-endings.md)을 참조하세요.
- **한 번 눌러 답변** — 에이전트가 도움이 필요할 때 결정 카드를 보냅니다. 실행 결과가 명시된 선택지, 입력할 값(날짜, 숫자 등), 복수 선택 또는 자유 답변에 한 줄 메모를 더할 수 있습니다. 한 번 누르면 답변이 완성되어 에이전트가 다시 묻지 않고 진행합니다. 대화 끝이나 상황 패널에서 답하세요. 입력하는 동안 양쪽에 메모가 표시됩니다. 릴레이는 모든 카드를 받아 형식 오류를 고칩니다. 에이전트는 `ccdb-ask`로 전송합니다. [docs/decision-cards.md](../decision-cards.md)를 참조하세요.
- **그 자리에서 처리** — 파일을 첨부해 답장하고 이미지, Markdown, HTML, CSV와 로그를 바로 미리 보세요. 슬래시 명령과 스킬 자동 완성, 실행 중인 작업의 ⏸ 일시 정지, ■ 중지, ▶ 재개를 지원합니다.
- **비용을 미리 확인** — 헤더에 Claude와 Codex의 5시간 및 주간 할당량 계기가 있고 각 스레드에 컨텍스트 창 사용률(🧠 41%)이 표시됩니다.
- **바로 작업 등록** — 할 일을 적으면 콘솔이 관리하는 대화에서 즉시 에이전트가 착수합니다(채팅 앱 불필요).
- **검색, 공유, 일괄 완료** — 대화 내용을 검색하고 스레드 링크를 복사하며 여러 스레드를 한꺼번에 완료하세요(상위 스레드를 완료하면 하위 스레드도 완료됩니다). 에이전트가 끝났다고 판단한 작업은 전체 화면에서 키나 스와이프로 [하나씩 확인](../console.md#confirming-completion-candidates-one-by-one)할 수도 있습니다. 또는 멈춘 스레드와 완료 후보를 [AI가 확인하게](../console.md#letting-the-ai-check-and-complete) 하세요. 남은 일이 없는 스레드는 완료하고 나머지는 무엇이 남았는지 알려 줍니다.
- **[보드 페이지](../console-pages.md#board-pages-development-preview)** — **🧪 Development preview → 🧩 Board pages**를 켜면 에이전트나 스크립트가 `PUT /api/pages/{slug}/board`로 JSON 형식으로 게시한 수치, 트리, 텍스트와 링크를 볼 수 있습니다.
- **[칸반 레이아웃](../console.md#kanban-layout-development-preview)** — **🧪 Development preview → Kanban**을 켜면 작업 목록을 상태, 섹션, 프로젝트 또는 목표별 열로 보고, 카드에서 바로 작업을 완료하거나 나중으로 미룰 수 있습니다.
- **[휴대폰용 컴팩트 헤더](../console.md#compact-phone-header-development-preview)** — **🧪 Development preview → 📱 Compact phone header**를 켜면 휴대폰 화면에서 목록이 더 넓은 공간을 차지합니다.
- **[Fluent 2 모양](../console.md#fluent-2-appearance-development-preview)** — **🧪 Development preview → Fluent 2 appearance**를 켜면 선택 항목이 더 뚜렷하게 보이는 무채색 계열의 어두운 색상을 사용해 볼 수 있습니다.
- **[Ask AI](../console.md#ask-ai-a-short-question-without-a-thread-development-preview)** — **🧪 Development preview → Ask AI**를 켠 다음 **Alt+Q**를 누르면 스레드를 시작하지 않고 짧은 질문을 할 수 있습니다.
- **[draw.io 다이어그램](../drawio.md)** — 직접 호스팅하는 draw.io 편집기를 연결하면 콘솔에서 `.drawio` 파일을 편집하고 스레드의 AI에 변경을 요청할 수 있습니다(개발 미리보기).

<img src="../images/readme/console-mobile.png" alt="휴대폰의 콘솔" width="260" align="right">

**휴대폰에서도 사용하세요.** 홈 화면에 콘솔을 설치하세요. 모바일 레이아웃에서는 입력창이 손에 닿는 곳에 있습니다. 기차 안에서 에이전트를 확인하고 진행을 막는 질문 하나에 답해 작업을 이어 가게 하세요.

**기본 보안 적용.** 콘솔은 항상 인증을 요구합니다. 패스키(WebAuthn)를 기본 제공하며 Microsoft Entra ID, Google 또는 다른 OIDC 공급자 로그인과 Cloudflare Access, 이메일 허용 목록도 선택할 수 있습니다. `/console/api` 아래 JSON API가 인터페이스 규약이며 번들 웹 클라이언트는 이를 사용하는 하나의 예입니다.

콘솔은 선택 사항입니다. `CCDB_CONSOLE_PORT`를 설정해야만 수신을 시작합니다. 유일한 프런트엔드로 쓸 수도 있어 Discord 계정이 필요 없습니다([빠른 시작](#-빠른-시작--2분-만에-콘솔-실행) 참조). 전체 가이드는 [docs/console.md](../console.md)에 있습니다.

<br clear="right">

---

<a id="whats-new-in-v4"></a>

## 📱 여러 프런트엔드 — 평소 쓰는 곳에서 에이전트와 대화하세요

대화 장소와 일할 에이전트는 독립적으로 선택합니다. 모든 프런트엔드에서 모든 에이전트를 사용할 수 있고 릴레이 프로세스 하나가 동일한 세션, 스케줄러와 API를 공유하며 여러 프런트엔드를 동시에 지원합니다(`CCDB_FRONTENDS=discord,teams,console`).

| 프런트엔드 × 백엔드 | Claude Code | OpenAI Codex | 로컬(Ollama 등) | pi | AG-UI | Antigravity |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Ebi AI Console** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Discord** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Microsoft Teams** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Ebi AI Console** — 위에서 본 데스크톱 및 휴대폰 전용 GUI입니다. 단독으로 쓸 수 있어 채팅 계정이 필요 없습니다.
- **Discord** — 세션당 스레드 하나, 이모지 상태 반응과 슬래시 명령을 제공합니다. 개인 서버에서 가장 빨리 시작하는 방법입니다.
- **Microsoft Teams** — 조직의 Microsoft 365 테넌트에 에이전트를 연결하세요. 작은 공개 수신기가 Bot Framework 활동을 받아 비공개 세션 호스트가 아웃바운드 연결만으로 가져오므로 에이전트 실행 컴퓨터에는 인바운드 포트를 열지 않습니다. [설정 가이드](../teams-setup.md) · [보안 모델](../teams-relay.md).
- **Entra ID 로그인** — 콘솔은 패스키 외에 Microsoft Entra ID(또는 Google, 다른 OpenID Connect 공급자, Cloudflare Access)로 로그인을 지원하며 허용 목록에 있는 주소로 제한합니다. [콘솔 인증](../console.md#optional-sign-in-with-google-entra-id-or-any-openid-connect-provider).

---

## 🔀 다양한 실행 도구 — 한 화면에서 모든 에이전트 CLI 사용

릴레이는 **공식 CLI**를 하위 프로세스로 실행하므로 각 에이전트는 자체 도구, 스킬, 메모리와 프로젝트 지침을 유지합니다. 기존 로그인 정보를 사용하고 릴레이는 API 키를 보지 않습니다.

- **대화별 전환** — `/backend`, `/model`, `/effort`(또는 답변란 위 선택기)로 다음 턴부터 에이전트를 변경합니다. 모델 목록은 실시간으로 검색하므로 오늘 아침 출시된 모델도 릴레이 업그레이드 없이 선택할 수 있습니다.
- **대화 인계** — CLI 간 세션 ID는 호환되지 않으므로 전환하면 릴레이가 새 에이전트에 대화 기록을 넘겨 이어 갑니다.
- **필요할 때 로컬 실행** — `local` 백엔드는 자체 하드웨어의 모델로 Codex를 실행하며 CLI가 여전히 외부로 연락할 경우 시작을 거부합니다. 모델은 `/ollama`로 관리합니다.
- **안전하게 외부에 질문** — `/ask`는 익명화하고 격리한 질문 하나를 외부 모델에 전송합니다.

자세한 내용은 [백엔드 가이드](../backends.md) · [로컬 백엔드](../local-backend.md) · [pi](../pi-backend.md) · [AG-UI](../agui-backend.md) · [에스컬레이션](../escalation.md)을 참조하세요.

---

## 💸 비용을 고려한 다중 에이전트

모든 작업에 가장 비싼 모델이 필요하지는 않습니다. 릴레이에서는 **어떤 모델이 생각하고 어떤 모델이 입력할지** 결정할 수 있습니다.

- **관리자와 하위 에이전트를 따로 설정합니다.** 예를 들어 Claude Opus에서 실행하는 상위 대화가 작업을 나눠 Codex, 더 작은 Claude 모델 또는 로컬 모델의 하위 스레드에 위임합니다. 콘솔에서 바로 전체 또는 상위 대화별로 하위 기본값을 지정하세요.
- **위임한 작업도 계속 보입니다.** 상위 대화의 *Delegated work* 패널에 하위 스레드별 상태와 최신 보고가 표시됩니다. 관리 에이전트와 대화하면 관리자가 하위 에이전트를 조율합니다.
- **구독 간에 부하를 분산하세요.** Claude와 Codex에는 각각 별도 할당량이 있습니다. 한쪽에서 관리자를, 다른 쪽에서 작업자를 실행하면 한쪽을 소진하지 않고 두 정액제를 병행할 수 있습니다. [계정 풀](../account-pools.md)에서 로그인을 순환할 수 있지만 인스턴스 소유자 본인 계정만 넣습니다. 절대로 타인의 이용권으로 다른 사람의 턴을 처리하지 마세요([ADR-0013](../adr/0013-keep-the-relay-an-interface-layer.md)).
- **가장 저렴한 모델로 정리합니다.** 콘솔 분류는 백엔드에서 가장 저렴한 모델(Claude의 Haiku, Codex 카탈로그의 최저가 모델)로 도구 없이 한 번만 실행합니다.
- **예약 작업의 모델을 지정하세요.** 야간 감사와 요약은 작은 모델에서, 대화형 작업은 큰 모델에서 실행할 수 있습니다.
- **실시간으로 조정 가능한 동시 실행 한도**로 실행 에이전트 수와 비용을 원하는 수준으로 유지합니다.

```text
Ship storefront v2.0              Claude Opus 5.5     manager: plans, reviews, asks you
 ├─ Implement checkout flow       Codex gpt-6.1-sol   running
 ├─ Write E2E tests               Codex gpt-6.1-sol   running
 ├─ Security review of PR #128    Codex gpt-6.1-sol   done
 └─ Update API reference          Local gpt-oss:120b  waiting for your review
```

---

## 🛡️ 안심하고 실행하는 병렬 세션

각 대화는 격리된 영구 에이전트 세션입니다. 릴레이는 백엔드와 관계없이 모든 세션에 다음 조율 지침을 주입합니다.

1. **워크트리 격리** — 모든 세션에 git 워크트리를 만들고 기본 작업 디렉터리를 절대 건드리지 않도록 지시합니다. Git으로 관리하는 Workspace에서는 릴레이가 턴이 끝날 때 [세션 노트를 확인](../vault-guard.md)합니다. 턴에서 새로 작성한 노트가 저장되지 않았거나 전달되지 않은 채 남으면 같은 에이전트가 저장을 마치도록 자동으로 한 번만 이어서 실행합니다. 대화에는 Git 경고를 표시하지 않습니다.
2. **활성 세션 레지스트리** — 다른 세션이 어디에서 실행 중인지 확인합니다.
3. **AI Lounge** — 작업 전 의도를 알리고 재시작이나 강제 푸시 등 다른 작업에 영향을 주는 조작 전에 확인하는 공동 휴게실입니다.
4. **리소스 선점** — 세션이 작업할 저장소, 이슈 또는 파일을 선점해 두 번째 세션의 중복 작업을 막습니다.

```
Thread A (feature)    ──→  Claude Code  (worktree-A)  ─┐
Thread B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Thread C (docs)       ──→  local model  (worktree-C)  ─┘    "A: auth refactor in progress"
                                                             "B: PR #42 review done (codex)"
                                                             "C: updating README"
```

이 밖에도 반복 에이전트 작업용 **스케줄러**, 파이프라인이 끝날 때까지 세션 슬롯을 반환하는 **CI 대기**, 재시작 후 **시작 시 재개**, 스크립트와 CI에서 세션을 생성하고 메시지를 보내는 **REST API**, 에이전트에 OS 수준 경계를 설정하는 **실행 환경**(bubblewrap, 컨테이너, SSH)이 있습니다. [할 수 있는 일](guide/features.md)을 참조하세요.

---

## ⚡ 빠른 시작 — 2분 만에 콘솔 실행

Discord, Teams, 봇 토큰 없이 웹 콘솔만 사용합니다. Python 3.12 이상, [uv](https://docs.astral.sh/uv/)와 이미 로그인한 에이전트 CLI(`claude`, `codex` 등)가 하나 이상 필요합니다.

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

에이전트는 기본적으로 이 체크아웃에서 시작하므로 이 프로젝트의 개발자 지침도 읽습니다. 자신의 폴더에서 작업하게 하려면 폴더를 만들고 `.env`에 `CCDB_WORKING_DIR=/path/to/folder`를 추가하세요.

<http://localhost:8100>을 열고 로그에 출력된 일회용 설정 코드를 입력하고 패스키를 등록한 다음 첫 작업을 적으세요. Discord도 쓰려면 `uv run ccdb setup`를 실행하세요. 마법사가 채널을 나열하고 `.env`를 작성해 줍니다. 전체 절차는 **[시작하기](guide/getting-started.md)**에 있습니다.

---

## 📚 문서

| 가이드 | 내용 |
|---|---|
| **[시작하기](guide/getting-started.md)** | Discord 봇 설정, 설정 마법사, systemd, 사용자 지정 Cog, 구성, 권한 모드, Microsoft Teams |
| **[할 수 있는 일](guide/features.md)** | 병렬 세션, AI Lounge, 선점, 세션 간 릴레이, 인제스트 API, 백엔드 전환, 계정 풀, 샌드박스 |
| **[기능 참조](guide/reference.md)** | 채팅, 조율, 스케줄러, CI/CD, 세션, 보안 등 모든 기능을 한눈에 확인 |
| **[자동화, 스케줄러 및 REST API](guide/automation.md)** | GitHub Actions 활용법, 예약 작업, 자동 업그레이드, REST API |
| **[일정](../schedules.md)** · [계속 실행하기](../always-on.md) · [비공개 작업](../private-jobs.md) | 저절로 시작되는 작업: AI에게 맡기는 일, 직접 만든 명령, 그리고 항상 켜 두는 컴퓨터가 필요한지 여부 |
| **[아키텍처와 배경](guide/architecture.md)** | 구성 요소의 연결 방식, 설계 철학, 테스트, 프로젝트 구축 과정 |
| [Ebi AI Console](../console.md) · [백엔드](../backends.md) · [Teams 설정](../teams-setup.md) | 심층 설명 |
| [보안](../SECURITY.md) · [실행 환경](../execution-environments.md) · [ADR](../adr) | 설계 결정의 이유 |

Discord 기반 인제스트 실행은 `ccdb-answer.md`를 정식 답변 첨부 파일로 유지하며 일반 텍스트 미리보기를 위해 내용이 같은 `ccdb-answer.txt`도 제공합니다. 헤드리스 콘솔 실행은 `result_id` 폴링으로 답변을 반환합니다. 자세한 내용은 [인제스트 API 가이드](guide/features.md)를 참조하세요.

---

## 🤝 기여 — 사람과 에이전트 모두 환영합니다

이 프로젝트는 **AI 에이전트가 작성하고 사람이 지휘합니다**. 전체 코드, 테스트와 문서가 Claude Code에서 나왔으므로([구축 과정](guide/architecture.md#이-프로젝트의-구축-방법)) 자신의 Claude Code나 Codex로 기여해 보기 좋습니다. 사람과 에이전트의 PR을 동등하게 환영합니다.

- 🌱 **첫 PR인가요?** [`good first issue`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/good%20first%20issue) 또는 [`help wanted`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/help%20wanted) 레이블이 붙은 이슈를 고르세요.
- 🌍 README와 가이드 **번역**(중국어, 한국어, 스페인어, 포르투갈어, 프랑스어)은 언제나 감사합니다.
- 🐛 **macOS나 Windows에서 실행하시나요?** 운영 환경은 Linux이므로 여러분의 [버그 신고](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=bug_report.md)가 소중합니다.
- 💡 **아이디어**는 [기능 요청](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=feature_request.md)에 남겨 주세요.

외부 풀 리퀘스트를 환영하며 서명할 **DCO나 CLA는 없습니다**. 기여에는 프로젝트 전체와 같은 MIT 라이선스가 적용됩니다. 각 풀 리퀘스트는 이슈 하나를 닫고 관리자가 실행을 승인하면 CI가 돌며 병합할 때마다 자동 출시됩니다.

설정은 명령 하나(`uv sync --dev`)로 끝납니다. 포크부터 출시까지의 절차는 **[CONTRIBUTING.md](CONTRIBUTING.md)**를 읽어 주세요. 보안 문제는 이슈 대신 [비공개 신고](../../.github/SECURITY.md)를 이용하세요.

---

## 👤 저자 소개

**Masahiko Ebisuda**([@ebibibi](https://github.com/ebibibi))가 만들었습니다. 14년 연속 Azure Hybrid & Windows Server 부문 Microsoft MVP이며 사람을 관리하는 대신 AI 에이전트 팀에 위임해 일합니다. 이 릴레이는 그가 매일 사용하는 도구입니다.

- 📺 YouTube: [胡田昌彦 / Windows, Azure, M365, 生成AI](https://www.youtube.com/@ebibibi)(일본어, 구독자 1.1만 명 이상)
- 🌐 웹사이트: [ebisuda.net](https://ebisuda.net)

---

## ⭐ 스타 기록

릴레이로 시간을 절약했다면 스타를 눌러 다른 사람들도 발견할 수 있게 도와주세요.

[![Star History Chart](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

*이전 이름은 Claude Code Discord Bridge, 이후 Claude & Codex Discord Bridge였습니다. [ADR-0001](../adr/0001-adopt-ebi-agent-chat-relay.md)을 참조하세요. 기존 식별자는 모두 계속 작동합니다. 패키지는 `claude-code-discord-bridge`, 명령은 `ccdb`입니다. 릴리스 노트는 [v6.3.0](../releases/v6.3.0.md) · [v6.2.0](../releases/v6.2.0.md) · [v6.1.0](../releases/v6.1.0.md) · [v6.0.0](../releases/v6.0.0.md) · [v5.1.0](../releases/v5.1.0.md) · [v5.0.0](../releases/v5.0.0.md) · [v4.0.0](../releases/v4.0.0.md) · [CHANGELOG](../../CHANGELOG.md)에 있습니다.*

> **면책 조항:** 이 프로젝트는 Anthropic 또는 OpenAI와 제휴하거나 공식적으로 연결되어 있지 않으며 양사의 보증을 받지 않습니다. “Claude”와 “Claude Code”는 Anthropic, PBC의 상표이며 “OpenAI”, “Codex”, “ChatGPT”는 OpenAI의 상표입니다. 이 도구는 Claude Code CLI와 OpenAI Codex CLI에 연결되는 독립 오픈 소스 도구입니다.

## 라이선스

MIT
