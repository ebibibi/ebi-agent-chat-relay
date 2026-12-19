# Automatisation et API REST

[Retour à l’accueil](../README.md)

## Automatisation GitHub + Claude Code

### Exemple : Synchronisation Automatisée de la Documentation

À chaque push sur `main`, Claude Code :
1. Récupère les derniers changements et analyse le diff
2. Met à jour la documentation anglaise
3. Traduit en japonais (ou toute langue cible)
4. Crée un PR avec un résumé bilingue
5. Active l'auto-merge — fusionne automatiquement quand la CI passe

**GitHub Actions :**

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

**Configuration du bot :**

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

**Sécurité :** Les prompts sont définis côté serveur. Les webhooks ne font que sélectionner quel déclencheur activer — pas d'injection de prompt arbitraire.

### Exemple : Auto-Approuver les PRs du Propriétaire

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
      contents: write
    steps:
      - env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: |
          gh pr review "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --approve
          gh pr merge "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --auto --squash
```

## Tâches Planifiées

Enregistrez des tâches Claude Code périodiques à l'exécution — sans changements de code, sans redéploiements.

Depuis une session Discord, Claude peut enregistrer une tâche :

```bash
# Claude calls this inside a session:
curl -X POST "$CCDB_API_URL/api/tasks" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Check for outdated deps and open an issue if found", "interval_seconds": 604800}'
```

Ou enregistrez depuis vos propres scripts :

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Weekly security scan", "interval_seconds": 604800}'
```

La boucle maître de 30 secondes récupère les tâches dues et crée automatiquement des sessions Claude Code.

## Auto-Mise à Jour

Mettez automatiquement à jour le bot lorsqu'une nouvelle version est publiée :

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

#### Déclenchement Manuel via `/upgrade`

Lorsque `slash_command_enabled=True`, tout utilisateur autorisé peut exécuter `/upgrade` directement dans Discord pour déclencher le même pipeline de mise à jour — sans webhook. La commande fonctionne à la fois depuis les canaux texte et les fils (l'exécuter dans un fil crée le fil de mise à jour dans le canal parent). Elle respecte les barrières `upgrade_approval` et `restart_approval`, crée un fil de progression et gère élégamment les exécutions concurrentes (répond de façon éphémère si une mise à jour est déjà en cours).

Avant de redémarrer, `AutoUpgradeCog` :

1. **Capture les sessions actives** — Collecte tous les fils avec des sessions Claude en cours (duck-typing : tout Cog avec un dict `_active_runners` est découvert automatiquement).
2. **Draine** — Attend que les sessions actives se terminent naturellement.
3. **Marque pour reprise** — Enregistre les IDs des fils actifs dans la table des reprises en attente. Au prochain démarrage, ces sessions sont reprises avec un prompt priorisant la sécurité : Claude rapporte ce sur quoi il travaillait et demande à l'utilisateur de reconfirmer avant de reprendre tout travail d'implémentation (changements de code, commits, PRs). Cela empêche des actions non intentionnelles après qu'une compression de contexte a pu effacer l'état d'approbation de la tâche.
4. **Redémarre** — Exécute la commande de redémarrage configurée.

Tout Cog avec une propriété `active_count` est découvert automatiquement et drainé :

```python
class MyCog(commands.Cog):
    @property
    def active_count(self) -> int:
        return len(self._running_tasks)
```

Le marquage des sessions est entièrement opt-in — il ne s'active que lorsque `setup_bridge()` a initialisé la base de données des sessions (le défaut). Une fois activé, les sessions reprennent avec la continuité `--resume` pour que Claude Code puisse reprendre exactement la conversation là où elle s'est arrêtée.

> **Couverture :** `AutoUpgradeCog` couvre les redémarrages déclenchés par mise à jour. Pour *tous les autres* arrêts (`systemctl stop`, `bot.close()`, SIGTERM), `ClaudeChatCog.cog_unload()` fournit un second filet de sécurité automatique.

## API REST

API REST optionnelle pour les notifications et la gestion des tâches. Nécessite aiohttp :

```bash
uv add "claude-code-discord-bridge[api]"
```

### Endpoints

| Méthode | Chemin | Description |
|--------|------|-------------|
| GET | `/api/health` | Vérification de santé |
| POST | `/api/notify` | Envoyer une notification immédiate |
| POST | `/api/schedule` | Planifier une notification |
| GET | `/api/scheduled` | Lister les notifications en attente |
| DELETE | `/api/scheduled/{id}` | Annuler une notification |
| POST | `/api/tasks` | Enregistrer une tâche Claude Code planifiée |
| GET | `/api/tasks` | Lister les tâches enregistrées |
| DELETE | `/api/tasks/{id}` | Supprimer une tâche |
| PATCH | `/api/tasks/{id}` | Mettre à jour une tâche (activer/désactiver, changer le planning) |
| POST | `/api/spawn` | Créer un nouveau fil Discord et démarrer une session Claude Code (non bloquant) ; passez `auto_start: false` pour différer Claude jusqu'à la première réponse de l'utilisateur |
| POST | `/api/ingest` | Spawn externe authentifié (extension de navigateur / webhook) avec pièces jointes base64 ; renvoie un `result_id` quand la récupération de résultats est configurée |
| GET | `/api/ingest/{result_id}` | Interroger la réponse finale de la session créée (`status`/`result`/`error`/`thread_id`) |
| POST | `/api/mark-resume` | Marquer un fil pour reprise automatique au prochain démarrage du bot |
| GET | `/api/lounge` | Lire les messages récents de l'AI Lounge |
| POST | `/api/lounge` | Publier un message dans l'AI Lounge (avec `label` optionnel) |
| GET | `/api/sessions` | Lister chaque session — active et stockée — avec l'état, le répertoire de travail et la dernière note de lounge (`state=running`, `exclude_thread`, `limit`) |
| GET | `/api/threads/{thread_id}/messages` | Lire la conversation d'un autre fil, du plus ancien au plus récent (`limit`) |
| POST | `/api/claims` | Réclamer une ressource avant d'y travailler — 201 si acquise, 409 avec le détenteur si prise |
| GET | `/api/claims` | Lister les réclamations actives (filtre `resource` optionnel) |
| DELETE | `/api/claims` | Libérer une réclamation (`resource`, `thread_id`, `force=true` optionnel) |
| POST | `/api/threads/{thread_id}/message` | Relayer un message d'une session à une autre (`text`, `from_thread`, `mode`, `hop`) |

```bash
# Send notification (embed format, default)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Build succeeded!", "title": "CI/CD"}'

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
  -d '{"prompt": "Daily standup summary", "interval_seconds": 86400}'
```
