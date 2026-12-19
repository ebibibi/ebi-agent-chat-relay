> Version de référence: [English](../../README.md)

# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Un seul tableau de bord pour vos agents de programmation.**

**[English](../../README.md)** | **[日本語](../ja/README.md)** | **[简体中文](../zh-CN/README.md)** | **[한국어](../ko/README.md)** | **[Español](../es/README.md)** | **[Português](../pt-BR/README.md)**

![Ebi AI Console](../images/readme/console-family.png)

## Pourquoi l’utiliser

Sur ordinateur ou sur mobile, repérez les tâches qui attendent votre réponse, consultez les fichiers et relancez le travail sans chercher le bon terminal.

## Ebi AI Console

[Focus](../console.md) · [Workspace](../console-pages.md) · [API](guide/automation.md)

## Interfaces

Utilisez la console web, Discord et Microsoft Teams avec le même service. La console suffit pour commencer. [Teams](../teams-setup.md)

## Moteurs

Choisissez Claude Code, Codex, pi, un modèle local ou un agent AG-UI. Chaque session conserve son propre contexte. [Claude Code / Codex / pi / AG-UI](../backends.md)

## Coût et délégation

Confiez la planification à un modèle et déléguez des tâches précises à d’autres. La console affiche leur progression.

## Sessions en parallèle

Les arbres de travail Git et la réservation des ressources limitent les conflits entre les sessions qui modifient les mêmes fichiers.

## Démarrage rapide

Dans un nouveau dossier, avec Python 3.12+, uv et une CLI d’agent déjà authentifiée, lancez les commandes suivantes.

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

Ouvrez <http://localhost:8100>, saisissez le code des journaux et enregistrez une clé d’accès. Pour ajouter Discord, lancez `uv run ccdb setup`.

## Documentation

- [Premiers pas et configuration](guide/getting-started.md)
- [Fonctionnalités et coordination](guide/features.md)
- [Référence des fonctionnalités](guide/reference.md)
- [Automatisation et API REST](guide/automation.md)
- [Architecture et tests](guide/architecture.md)

## Contribuer

Les contributions humaines et celles des agents sont les bienvenues. Consultez le guide et indiquez le ticket correspondant. [CONTRIBUTING.md](../../CONTRIBUTING.md)

## Auteur

[Masahiko Ebisuda](https://github.com/ebibibi)

## Évolution des étoiles

[![Star History Chart](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

## Licence

MIT
