> 기준 문서: [English](../../README.md)

# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**여러 코딩 에이전트를 한 화면에서 관리하세요.**

**[English](../../README.md)** | **[日本語](../ja/README.md)** | **[简体中文](../zh-CN/README.md)** | **[Español](../es/README.md)** | **[Português](../pt-BR/README.md)** | **[Français](../fr/README.md)**

![Ebi AI Console](../images/readme/console-family.png)

## 사용하는 이유

PC나 휴대폰에서 응답을 기다리는 작업을 찾고 파일을 검토한 뒤 바로 작업을 재개할 수 있습니다.

## Ebi AI Console

[Focus](../console.md) · [Workspace](../console-pages.md) · [API](guide/automation.md)

## 접속 방법

하나의 서비스에서 웹 콘솔, Discord, Microsoft Teams를 함께 사용할 수 있습니다. 처음에는 콘솔만으로도 충분합니다. [Teams](../teams-setup.md)

## 실행 환경

Claude Code, Codex, pi, 로컬 모델 또는 AG-UI 에이전트를 선택하세요. 세션마다 작업 맥락을 따로 유지합니다. [Claude Code / Codex / pi / AG-UI](../backends.md)

## 비용과 작업 위임

한 모델에 계획을 맡기고 세부 작업은 다른 모델에 위임할 수 있습니다. 각 작업의 진행 상황은 콘솔에서 확인하세요.

## 병렬 세션

Git 작업 트리와 리소스 예약을 이용해 여러 세션이 같은 파일을 동시에 수정하는 일을 줄입니다.

## 빠른 시작

Python 3.12 이상과 uv를 설치하고 에이전트 CLI 하나에 로그인한 뒤 새 폴더에서 다음 명령을 실행하세요.

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

<http://localhost:8100>을 열고 로그에 표시된 설정 코드를 입력한 뒤 패스키를 등록하세요. Discord도 사용하려면 `uv run ccdb setup`을 실행하세요.

## 문서

- [시작하기 및 설정](guide/getting-started.md)
- [기능 및 세션 조정](guide/features.md)
- [기능 참조](guide/reference.md)
- [자동화 및 REST API](guide/automation.md)
- [아키텍처와 테스트](guide/architecture.md)

## 기여 방법

사람과 에이전트 모두 기여할 수 있습니다. 기여 가이드를 읽고 관련 이슈를 연결하세요. [CONTRIBUTING.md](../../CONTRIBUTING.md)

## 작성자

[Masahiko Ebisuda](https://github.com/ebibibi)

## 스타 기록

[![Star History Chart](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

## 라이선스

MIT
