# Automatisation, planificateur et API REST

← Retour au [README](../README.md) · [Possibilités](features.md) · [Référence des fonctionnalités](reference.md) · [Prise en main](getting-started.md) · **Automatisation, planificateur et API REST** · [Architecture et historique du projet](architecture.md)

## Planifications intégrées dans la Console

Ouvrez **🗓 Schedules → ⚙️ AI of your jobs, and check details** ; les planifications intégrées se trouvent en haut. Un administrateur enregistre des tâches de confiance au démarrage. Workspace n’est pas nécessaire. Vous ne pouvez saisir ici ni commande ni chemin. Les paramètres d’IA sous la liste s’appliquent à vos [tâches privées](../../private-jobs.md#jobs-that-use-an-ai).

Chaque Console comprend la **Goal consistency check**. Elle recherche du travail en cours sur des objectifs atteints et des enregistrements contradictoires, sans IA et sans rien modifier. Elle démarre en pause : choisissez **Run once** pour l’essayer, puis **Enable** pour l’exécuter toutes les 24 heures.

![Automation : la Goal consistency check après une exécution, avec Enable, Run once et l’historique des exécutions](../../images/guide/en/automation.png)

<sub>Données fictives. Pour les reproduire, utilisez [`scripts/docs_screenshots/run.sh`](../../../scripts/docs_screenshots/run.sh).</sub>

- **Enable** démarre la planification. **Pause** arrête les exécutions futures. **Cancel and pause** demande en plus l’annulation de l’exécution en cours. Le travail déjà effectué n’est pas annulé.
- **Run once** fonctionne même en pause. **Refresh** affiche la prochaine exécution et le dernier résultat dans l’heure locale de votre appareil. Dépliez **Run history** pour voir les heures de début et de fin, les tentatives et les paramètres de délai d’expiration.
- **Pending review** signifie que vous devez examiner la sortie de la tâche. La planification normale continue sans relance automatique pour ce résultat. Après un échec, un dépassement de délai ou une interruption, vérifiez les journaux et les résultats partiels avant **Retry once** pour éviter de répéter des effets de bord. Si une exécution est déjà en cours, actualisez la page au lieu de renvoyer la demande.

## Automatisation avec GitHub et Claude Code

### Exemple de synchronisation automatique de la documentation

À chaque push sur `main`, Claude Code effectue les opérations suivantes.
1. Récupérer les derniers changements et analyser les différences.
2. Actualiser la documentation anglaise.
3. La traduire en japonais ou dans les langues cibles souhaitées.
4. Créer une PR avec un résumé bilingue.
5. Activer la fusion automatique pour que la PR soit fusionnée dès que la CI réussit.

**GitHub Actions**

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

**Configuration du bot**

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

**Sécurité.** Les instructions sont définies côté serveur. Les webhooks choisissent uniquement le déclencheur à activer, sans possibilité d’injecter des instructions arbitraires.

### Exemple d’approbation automatique des PR du propriétaire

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
    steps:
      - name: Approve with the workflow token
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr review "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --approve
      - name: Enable auto-merge as the repository owner
        env:
          GH_TOKEN: ${{ secrets.ADMIN_PAT }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr merge "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --auto --squash
```

Pour `ADMIN_PAT`, utilisez un jeton du propriétaire aux droits strictement limités. Stockez-le dans les secrets Actions du dépôt et protégez le workflow comme tout identifiant de publication. Le choix du jeton importe, car la fusion est attribuée à l’identité qui active la fusion automatique. Une fusion attribuée à `GITHUB_TOKEN` ne produit aucun événement `push` et ne clôt pas les tickets désignés par `Closes #123`. Une fusion attribuée au propriétaire fait les deux. Placez les opérations après fusion dans un workflow distinct déclenché par un `push` sur `main` pour éviter de garder cette tâche active dans une boucle d’interrogation. Voir les mesures et compromis dans [docs/merge-events.md](../merge-events.md).

## Tâches planifiées

Enregistrez des tâches périodiques Claude Code pendant l’exécution, sans modification du code ni redéploiement. Pour les jours de la semaine, les travaux ponctuels, les résultats d’exécution et la [question sur une tâche qui échoue sans cesse](../../schedules.md#a-task-that-keeps-failing), voir [Planifications](../../schedules.md). Pour exécuter à l’heure une de vos commandes sans IA, utilisez une [tâche privée](../../private-jobs.md).

Claude peut enregistrer une tâche depuis une session Discord.

```bash
# Claude calls this inside a session:
curl -X POST "$CCDB_API_URL/api/tasks" \
  -H "Content-Type: application/json" \
  -d '{"name": "outdated-deps", "prompt": "Check for outdated deps and open an issue if found", "interval_seconds": 604800}'
```

Vous pouvez aussi l’enregistrer depuis vos propres scripts.

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"name": "security-scan", "prompt": "Weekly security scan", "interval_seconds": 604800}'
```

Toutes les 30 secondes, la boucle principale repère les tâches arrivées à échéance et lance automatiquement les sessions Claude Code.

### Associer une tâche à un moteur et à un modèle

Une tâche utilise le moteur que détermine `/backend` au déclenchement. C’est généralement pratique puisque le passage du déploiement à Codex y transfère aussi les tâches nocturnes. Il existe des exceptions. Une synthèse économique doit garder un petit modèle quel que soit le choix des utilisateurs, et une tâche écrite pour les outils d’un agent ne doit pas passer discrètement à un autre.

`backend` fixe le moteur et `model` le modèle dans ce moteur.

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{"name": "nightly-digest", "prompt": "Summarise today'"'"'s commits",
       "interval_seconds": 86400, "channel_id": 123,
       "backend": "codex", "model": "gpt-5.6-sol"}'
```

- `backend` doit prendre l’une des valeurs `claude`, `codex`, `local`, `agui`, `pi`, `antigravity`.
- `model` est un champ libre acceptant les mêmes identifiants que `/model set`. Il exige **un moteur associé**, car un identifiant de modèle appartient à un moteur. Envoyer uniquement un modèle produit une erreur `400` et évite de créer une tâche qui échouerait chaque nuit selon le moteur actif.
- Sans ces deux champs, la tâche continue de suivre le réglage du fil ou le réglage global comme toutes les tâches existantes.
- `PATCH /api/tasks/{id}` définit ou modifie l’association et `null` la supprime. Pour la même raison, supprimer le moteur en gardant un modèle fixé est refusé.
- `/effort` **reste variable** et dépend des paramètres du moteur retenu. Les changements d’effort s’appliquent donc aussi aux tâches associées à un moteur précis.

### Anonymiser une tâche

Envoyez `"anonymize": true` lors de l’enregistrement d’une tâche pour que ses conversations soient [anonymisées](../../anonymize-contexts.md). La valeur doit être un booléen ; toute autre valeur renvoie `400`. L’omettre ne désactive pas l’anonymisation lorsqu’un contexte ou le réglage par défaut l’active. `PATCH` ignore `anonymize` : pour modifier cette valeur, supprimez la tâche et enregistrez-la de nouveau. Seuls les moteurs `claude` et `codex` peuvent s’exécuter avec anonymisation ; avec tout autre moteur, l’exécution est refusée. Codex nécessite sa [connexion ChatGPT](../../anonymization.md#codex).

Une tâche est également anonymisée lorsque `from_thread` ou `thread_id` désigne une conversation anonymisée lors de l’enregistrement, même avec `"anonymize": false`. `from_thread` a le même effet lorsque vous modifiez une tâche avec `PATCH`.

## Mise à niveau automatique

Configurez le bot pour qu’il se mette à niveau automatiquement dès la publication d’une version.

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

#### Déclenchement manuel via `/upgrade`

Lorsque `slash_command_enabled=True`, tout utilisateur autorisé peut exécuter `/upgrade` directement dans Discord pour lancer le même processus de mise à niveau sans webhook. La commande fonctionne dans les salons textuels et les fils. Depuis un fil, elle crée le fil de mise à niveau dans le salon parent. Elle respecte les conditions `upgrade_approval` et `restart_approval`, crée un fil de suivi et gère les appels simultanés en répondant par un message éphémère si une mise à niveau est déjà en cours.

Le titre du fil porte les mêmes marqueurs de résultat que les fils d’agents. 📋 indique une approbation attendue, ✅ le début du redémarrage ou la fin d’une mise à niveau sans redémarrage, ⚠️ l’échec d’une étape. Une mise à niveau qui a seulement réservé un redémarrage reste ouverte et passe à ✅ après ce redémarrage. Les conversations de mise à niveau dans la console portent les mêmes marqueurs. Si le bot redémarre avant toute approbation, la demande restante est clôturée avec ✅. La prochaine version ouvre un autre fil. La console liste ainsi uniquement la mise à niveau qui attend réellement votre intervention.

Avant le redémarrage, `AutoUpgradeCog` procède en quatre étapes.

1. **Recensement des sessions actives** — Collecte tous les fils avec une session Claude en cours. Par typage canard, tout Cog disposant d’un dictionnaire `_active_runners` est détecté automatiquement.
2. **Attente** — Laisse les sessions en cours se terminer naturellement.
3. **Marquage pour reprise** — Enregistre les identifiants des fils actifs dans la table des reprises en attente. Au démarrage suivant, une consigne de prudence demande à Claude de décrire le travail en cours et d’obtenir une nouvelle confirmation avant toute reprise de l’implémentation (code, commits, PR). Cela évite des actions involontaires si la compression du contexte a effacé l’état de l’autorisation.
4. **Redémarrage** — Exécute la commande de redémarrage configurée.

Tout Cog possédant une propriété `active_count` est détecté automatiquement et ses sessions peuvent se terminer avant l’arrêt.

```python
class MyCog(commands.Cog):
    @property
    def active_count(self) -> int:
        return len(self._running_tasks)
```

Le marquage des sessions est facultatif et exige que `setup_bridge()` ait initialisé la base des sessions (comportement par défaut). Une fois activé, il assure la continuité via `--resume` pour que Claude Code reprenne la conversation exactement où elle s’est interrompue.

> **Couverture.** `AutoUpgradeCog` couvre les redémarrages dus aux mises à niveau. Pour *tous les autres* arrêts (`systemctl stop`, `bot.close()`, SIGTERM), `ClaudeChatCog.save_running_turns()` offre une seconde protection automatique, pour les fils Discord comme pour les conversations de la Console. Les tours coupés par un plantage sont récupérés séparément. Voir [Fiabilité à l’exécution](../../runtime-reliability.md#turns-cut-off-by-a-crash).

## API REST

L’API REST facultative gère notifications et tâches. Elle nécessite aiohttp.

```bash
uv sync --extra api
```

### Points de terminaison

| Méthode | Chemin | Description |
|--------|------|-------------|
| GET | `/api/health` | Vérifier le bon fonctionnement |
| POST | `/api/notify` | Envoyer immédiatement une notification (`channel_id` accepte aussi l’identifiant d’une conversation [Ebi AI Console](../../console.md), auquel cas le message y est publié sans les mentions Discord). Les champs facultatifs `kind` (`action` / `incident` / `fyi`) et `key` orientent un avis sans destinataire joignable vers une carte, un fil d’investigation ou une synthèse quotidienne. Voir les [types d’avis](../../notice-kinds.md) |
| POST | `/api/schedule` | Planifier une notification |
| GET | `/api/scheduled` | Lister les notifications en attente |
| DELETE | `/api/scheduled/{id}` | Annuler une notification |
| POST | `/api/tasks` | Enregistrer une tâche Claude Code planifiée, récurrente, certains `weekdays` ou une seule fois avec `run_at` ([champs](../../schedules.md#register-through-the-api)) ; `anonymize: true` [anonymise ses conversations](#anonymiser-une-tâche) |
| GET | `/api/tasks` | Lister les tâches enregistrées |
| GET | `/api/tasks/{id}/runs` | Lister les 20 dernières exécutions de la tâche, de la plus récente à la plus ancienne, avec [état](../../schedules.md#results), conversation et erreur |
| DELETE | `/api/tasks/{id}` | Supprimer une tâche |
| PATCH | `/api/tasks/{id}` | Modifier une tâche (activation, désactivation, calendrier, moteur et modèle imposés) |
| GET | `/api/skills/{name}` | Une compétence fournie avec le relais, en Markdown |
| POST | `/api/spawn` | Créer un fil Discord et démarrer une session Claude Code sans bloquer. Utiliser `auto_start: false` pour attendre, avant de lancer l’agent, la première réponse de l’utilisateur, qui lui parvient [avec la publication initiale comme contexte](features.md#création-programmatique-de-sessions) (une carte demande s’il faut commencer), `user_id` pour ajouter le demandeur au fil ou `ai` (`{backend, model, effort, connection}`) pour fixer l’IA pour tous les tours du fil (voir [moteurs](../../backends.md#choosing-the-ai-per-spawn)). Renvoie 409 lorsque `parent_thread_id` est une [session sur les objectifs](../goals.md#prendre-le-temps-de-réfléchir-à-vos-objectifs), qui ne lance aucun autre travail |
| POST | `/api/ingest` | Lancement externe authentifié (extension de navigateur ou webhook) avec pièces jointes en base64. Renvoie un `result_id` si la récupération du résultat est configurée |
| GET | `/api/ingest/{result_id}` | Interroger périodiquement la réponse finale de la session lancée (`status`/`result`/`error`/`thread_id`) |
| GET | `/api/ingest/summary` | Lire le résumé évolutif et `marker` d’un long fil d’ingestion via `key` (jeton d’ingestion requis) pour que le client exporte seulement les différences |
| POST | `/api/ingest/summary` | Enregistrer depuis la session un résumé évolutif actualisé (`result_id` et `summary`) via le service de contrôle sur localhost. ccdb avance le `marker` à partir de la ligne d’ingestion |
| DELETE | `/api/ingest/summary` | Effacer le résumé enregistré pour `key` et imposer une synthèse complète à la prochaine ingestion |
| POST | `/api/teams/sync/plan` | Déterminer ce qui manque au miroir d’un fil source en envoyant les identifiants et empreintes pour recevoir `want_messages`/`want_attachments`/`newest_have_mid` (jeton d’ingestion requis) |
| POST | `/api/teams/sync/push` | Enregistrer les messages demandés dans le coffre, un fichier par message, avec les pièces jointes et un `chain.jsonl` alimenté uniquement par ajout |
| POST | `/api/teams/sync/ignore` | Arrêter (`ignore: true`) ou reprendre (`ignore: false`) le suivi des pièces jointes manquantes d’un fil. Les fichiers ignorés quittent `pending`/`unavailable`, ne sont plus demandés et restent répertoriés sous `ignored` et dans le README |
| POST | `/api/teams/reply/status` | Lecture seule avec jeton d’ingestion. État de la dernière réponse du fil selon les messages affichés, `none`, `generating`, `ready`, `unverified`, `stale`, `posted` ou `failed`, avec le corps et les changements |
| POST | `/api/teams/reply/done` | Jeton d’ingestion requis. La personne a répondu. Clôturer tous les fils de réponse créés pour ce fil Teams comme le bouton Done de la console. 409 si l’un est en cours (aucune clôture), 404 si aucun n’existe |
| POST | `/api/teams/reply/stop` | Jeton d’ingestion requis. Arrêter le tour en cours de chaque fil de réponse créé pour ce fil Teams comme le bouton Stop de la console. `stopped: []` si aucun tour ne s’exécute, 404 si aucun fil n’existe |
| POST | `/api/mark-resume` | Marquer un fil pour reprise automatique au prochain démarrage du bot |
| GET | `/api/lounge` | Lire les messages récents d’AI Lounge |
| POST | `/api/lounge` | Publier dans AI Lounge (avec `label` facultatif). Renvoie un champ `hint` au-delà de 200 caractères |
| GET | `/api/sessions` | Lister toutes les sessions actives et enregistrées avec état, répertoire de travail et dernière annonce dans AI Lounge (`state=running`, `exclude_thread`, `limit`) |
| GET | `/api/slots` | File des sessions avec `max_slots`, fils occupant une place (`running`) et file dans l’ordre de démarrage (`waiting`) |
| GET | `/api/restart` | État du redémarrage réservé avec `reserved`, `phase` (`idle` / `draining` / `restarting`), nombres de sessions actives et en attente, `last_error` |
| POST | `/api/restart` | Réserver un redémarrage en suspendant la file, redémarrer une fois toute exécution terminée, puis rejouer la file (202, ou 200 si déjà réservé) |
| DELETE | `/api/restart` | Annuler la réservation et reprendre la file. Une conversation qui devait continuer après le redémarrage reçoit une carte si rien d’autre ne la fait avancer (404 si aucune, 409 si redémarrage en cours) |
| POST | `/api/slots/{thread_id}/{action}` | Piloter la file avec `prioritize` / `defer` pour un fil en attente et `pause` pour un fil actif (404 état incorrect, 409 conflit comme `nothing_waiting`, 503 aucune limite configurée) |
| GET | `/api/search` | Retrouver un fil par mot-clé avec `LIKE` sur le résumé et le répertoire. Ajouter `body=1` pour chercher aussi dans les transcriptions Claude locales (chaque résultat inclut alors `snippet` et `source`). Chaque résultat comporte un `deep_link` Discord (`q` obligatoire, `origin` facultatif, `limit` limité à 50) |
| GET | `/api/threads/{thread_id}/messages` | Lire une autre conversation dans l’ordre chronologique (`limit`) |
| POST | `/api/claims` | Réserver une ressource avant d’y travailler. 201 en cas de succès, 409 avec le détenteur si déjà prise |
| GET | `/api/claims` | Lister les réservations actives (filtre `resource` facultatif) |
| DELETE | `/api/claims` | Libérer une réservation (`resource`, `thread_id` et éventuellement `force=true`) |
| POST | `/api/threads/{thread}/board-snapshot` | Récupérez une seule fois, via l’interface de bouclage, la [liste de la Console partagée avec ce fil](../../console.md#test-menu-navigation-with-local-data). En plus des informations d’authentification requises par l’API, envoyez la valeur de `CCDB_BOARD_KEY` du fil dans l’en-tête `X-Board-Key`. Renvoie 403 si la requête n’est pas locale ou si la clé est invalide et 404 si l’instantané est absent, a expiré ou a déjà été utilisé. |
| POST | `/api/waits` | Terminer le tour pendant la CI en enregistrant une commande de vérification (`thread_id`, `argv`, `pending_exit_codes` et/ou `done_values`, en option `interval_seconds`, `timeout_seconds`, `label`, `note`, `cwd`). Reprise du fil à la fin, à l’expiration ou après cinq échecs consécutifs. 201 création, 200 vérification identique déjà en attente, 429 limite dépassée, 503 attentes désactivées. Voir [docs/waits.md](../../waits.md) |
| GET | `/api/waits` | Attentes actives avec dernier résultat de vérification (`thread_id` facultatif). `status=undeliverable` liste à la place les attentes terminées dont le résultat n’est parvenu à aucune conversation, avec la raison dans `delivery_error` ; 400 pour tout autre `status` sauf `active`. Voir [Attentes non remises](../../waits.md#undeliverable-waits) |
| DELETE | `/api/waits/{id}` | Annuler une attente (avec `thread_id`, uniquement si elle appartient au fil) |
| POST | `/api/threads/{thread_id}/message` | Relayer un message entre sessions (`text`, `from_thread`, `mode`, `hop`) |
| POST | `/api/threads/{thread_id}/candidate` | Proposer la clôture du fil en préfixant son titre par `🏁` (idempotent). Seul un humain le déclare terminé |
| POST | `/api/threads/{thread_id}/done` | Équivalent de `/candidate` conservé pour les instructions existantes |
| POST | `/api/threads/{thread_id}/complete` | Clôturer un fil **uniquement à la demande explicite de l’utilisateur**, comme Done dans la console. Corps `{"from_thread": <caller>, "user_request": "<the user's words>"}`. L’appelant peut se clôturer ou clôturer un descendant à toute profondeur. 400 sans `user_request`, 403 hors de sa famille, 409 si la cible est encore active |
| POST | `/api/threads/{thread_id}/waiting` | Signaler qu’un fil attend une réponse humaine (préfixe `❓` remplaçant `✅`/`⚠️`, retiré à la prochaine réponse humaine, idempotent) |
| POST | `/api/threads/{thread_id}/review` | Signaler un livrable à examiner (préfixe `👀` remplaçant tout autre marqueur de résultat, retiré à la prochaine réponse humaine, idempotent) |
| POST | `/api/threads/{thread_id}/action` | Signaler une action humaine nécessaire hors discussion (préfixe `📋` remplaçant tout autre marqueur de résultat, retiré à la prochaine réponse humaine, idempotent) |

Ces quatre points de marquage renvoient `200` avec `marked` ou `unchanged`, ou encore `202` avec `queued` si le renommage attend la levée de la limite de débit Discord. Le changement s’applique en arrière-plan, ne réessayez pas.

```bash
# Send notification (embed format, default)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Build succeeded!", "title": "CI/CD"}'

# A notice the person must act on: a card on the Console's secretary home
curl -X POST http://localhost:8080/api/notify \
  -H "Content-Type: application/json" \
  -d '{"message": "Meeting starts in 21 minutes", "kind": "action", "key": "meeting:weekly"}'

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
  -d '{"name": "daily-standup", "prompt": "Daily standup summary", "interval_seconds": 86400}'
```

---

[Possibilités](features.md) · [Référence des fonctionnalités](reference.md) · [Prise en main](getting-started.md) · **Automatisation, planificateur et API REST** · [Architecture et historique du projet](architecture.md)
