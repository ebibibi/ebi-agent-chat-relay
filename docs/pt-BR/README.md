> Versão de referência: [English](../../README.md)

# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Um painel para todos os seus agentes de programação.**

**[English](../../README.md)** | **[日本語](../ja/README.md)** | **[简体中文](../zh-CN/README.md)** | **[한국어](../ko/README.md)** | **[Español](../es/README.md)** | **[Français](../fr/README.md)**

![Ebi AI Console](../images/readme/console-family.png)

## Por que usar

No computador ou no celular, veja quais tarefas aguardam sua resposta, confira arquivos e retome o trabalho sem procurar o terminal certo.

## Ebi AI Console

[Focus](../console.md) · [Workspace](../console-pages.md) · [API](guide/automation.md)

## Interfaces

Use o console web, o Discord e o Microsoft Teams com o mesmo serviço. Para começar, basta o console. [Teams](../teams-setup.md)

## Mecanismos de execução

Escolha Claude Code, Codex, pi, um modelo local ou um agente AG-UI. Cada sessão mantém seu próprio contexto. [Claude Code / Codex / pi / AG-UI](../backends.md)

## Custo e delegação

Peça a um modelo que planeje o trabalho e delegue tarefas específicas a outros. Acompanhe o progresso de cada tarefa no console.

## Sessões em paralelo

Árvores de trabalho do Git e reservas de recursos ajudam a evitar que duas sessões editem os mesmos arquivos.

## Início rápido

Em uma pasta nova, com Python 3.12+, uv e uma CLI de agente já autenticada, execute os comandos a seguir.

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

Abra <http://localhost:8100>, informe o código exibido nos logs e cadastre uma chave de acesso. Para adicionar o Discord, execute `uv run ccdb setup`.

## Documentação

- [Primeiros passos e configuração](guide/getting-started.md)
- [Recursos e coordenação](guide/features.md)
- [Referência de recursos](guide/reference.md)
- [Automação e API REST](guide/automation.md)
- [Arquitetura e testes](guide/architecture.md)

## Como contribuir

Aceitamos contribuições de pessoas e agentes. Consulte o guia e vincule a issue correspondente. [CONTRIBUTING.md](../../CONTRIBUTING.md)

## Autor

[Masahiko Ebisuda](https://github.com/ebibibi)

## Histórico de estrelas

[![Star History Chart](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

## Licença

MIT
