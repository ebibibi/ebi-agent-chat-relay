> Versión de referencia: [English](../../README.md)

# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Un solo panel para tus agentes de programación.**

**[English](../../README.md)** | **[日本語](../ja/README.md)** | **[简体中文](../zh-CN/README.md)** | **[한국어](../ko/README.md)** | **[Português](../pt-BR/README.md)** | **[Français](../fr/README.md)**

![Ebi AI Console](../images/readme/console-family.png)

## Por qué usarlo

Desde el ordenador o el móvil, identifica qué tarea necesita tu respuesta, revisa archivos y reanuda el trabajo sin buscar la terminal correcta.

## Ebi AI Console

[Focus](../console.md) · [Workspace](../console-pages.md) · [API](guide/automation.md)

## Interfaces

Usa la consola web, Discord y Microsoft Teams con el mismo servicio. Puedes empezar solo con la consola. [Teams](../teams-setup.md)

## Motores

Elige Claude Code, Codex, pi, un modelo local o un agente AG-UI. Cada sesión conserva su propio contexto. [Claude Code / Codex / pi / AG-UI](../backends.md)

## Coste y delegación

Encarga la planificación a un modelo y delega tareas concretas en otros. La consola muestra el progreso de cada tarea.

## Sesiones en paralelo

Los árboles de trabajo de Git y las reservas de recursos ayudan a evitar que dos sesiones modifiquen los mismos archivos.

## Inicio rápido

En una carpeta nueva, con Python 3.12+, uv y una CLI de agente autenticada, ejecuta

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

Abre <http://localhost:8100>, introduce el código de los registros y registra una clave de acceso. Para añadir Discord, ejecuta `uv run ccdb setup`.

## Documentación

- [Primeros pasos y configuración](guide/getting-started.md)
- [Funciones y coordinación](guide/features.md)
- [Referencia de funciones](guide/reference.md)
- [Automatización y API REST](guide/automation.md)
- [Arquitectura y pruebas](guide/architecture.md)

## Cómo contribuir

Se aceptan contribuciones de personas y agentes. Consulta la guía y vincula la incidencia correspondiente. [CONTRIBUTING.md](../../CONTRIBUTING.md)

## Autor

[Masahiko Ebisuda](https://github.com/ebibibi)

## Historial de estrellas

[![Star History Chart](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

## Licencia

MIT
