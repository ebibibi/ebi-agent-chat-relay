# Fonctionnalités et coordination

[Retour à l’accueil](../README.md)

## Nouveautés de la v5

La version 5 dote le relais d'**une interface graphique propre : l'Ebi AI Console**, un écran web,
sur ordinateur ou téléphone, où vous voyez tous les fils d'agents à la fois, décidez quoi faire
maintenant et agissez.

- **Vue Focus** (par défaut) répond à « que dois-je faire maintenant ? ». Un modèle rapide — le
  moins cher du backend utilisé, en un seul appel et sans outils — renseigne la priorité,
  l'échéance, la prochaine étape, si elle est faisable maintenant et si elle dépend d'un lieu. Une
  valeur fixée par une personne l'emporte toujours.
- **Agir sans quitter l'écran** : répondre avec n'importe quel fichier joint, prévisualiser les
  fichiers sur place, changer de backend, de modèle et d'effort via un sélecteur, modifier la
  limite de sessions simultanées, et mettre en pause, reprendre ou arrêter le travail en cours.
- **Garder le travail délégué à côté de la conversation parente** : un panneau repliable affiche
  l'état des enfants et petits-enfants, les derniers rapports et le nombre de tâches terminées.
  Inspectez un enfant, puis revenez au parent pour décider ; répondre directement à un enfant
  demande un choix explicite.
- **Optionnelle et additive** : rien ne démarre tant que `CCDB_CONSOLE_PORT` n'est pas défini, et
  Discord, Teams, les backends, l'API REST et le planificateur ne changent pas. Console activée, le
  triage automatique est actif par défaut ; `CCDB_CONSOLE_TRIAGE=0` le désactive.

**La version 5.1 ajoute l'intégration Workspace et de nouvelles façons de gérer les conversations :**

- **Tâches Ebi Workspace** : parcourir les contextes et les projets, lire les vues d'ensemble,
  ajouter, modifier et terminer des tâches, et lancer un travail d'IA depuis une tâche. Le
  `status.md` du projet et le `single-actions.md` du contexte restent la source de vérité ; des
  contrôles de révision rejettent les modifications obsolètes.
- **Recherche de messages** : retrouver du texte dans l'historique des conversations disponible et
  dans les transcriptions locales, avec des extraits et des liens vers le fil correspondant, sans
  appel à l'IA.
- **Gérer les familles de fils** : configurer séparément le backend, le modèle et l'effort du
  gestionnaire et des enfants, et sélectionner plusieurs fils pour les terminer ensemble. Terminer
  un parent inclut ses descendants.
- **Contrôles sur ordinateur et mobile** : copier le contenu des fichiers texte et les liens des
  fils, passer du japonais à l'anglais sans perdre brouillons ni pièces jointes, et garder la zone
  de saisie mobile accessible.

Voir les [notes de version 5.1.0](../../releases/v5.1.0.md), le [guide de la console](../../console.md) et
l'[ADR-0014](../../adr/0014-publish-the-ebi-ai-console-as-v5.md) (en anglais). Prochaine étape :
**l'intégration du planificateur**.

## Nouveautés de la v4

La version 4 rend explicites deux choix indépendants : **où les gens discutent** et **quel
agent fait le travail**. N'importe quel frontend pris en charge peut utiliser n'importe quel
backend pris en charge.

### Frontend × backend

| | Claude Code | OpenAI Codex | Local | AG-UI | pi |
|---|---:|---:|---:|---:|---:|
| Discord | ✅ | ✅ | ✅ | ✅ | ✅ |
| Microsoft Teams | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Discord** reste la valeur par défaut sans migration. Les déploiements existants démarrent
  exactement comme avant.
- **Microsoft Teams** est prêt pour la production grâce à un petit récepteur public et à un
  `ActivityPuller` sortant uniquement sur l'hôte de sessions privé. Discord et Teams peuvent
  fonctionner ensemble dans un même processus avec `CCDB_FRONTENDS=discord,teams`.
- **AG-UI** relie l'une ou l'autre surface de chat à un agent HTTP/SSE implémentant l'Agent–User
  Interaction Protocol. Claude Code, Codex et le backend local encadré restent disponibles.
- **pi** exécute la CLI [pi](https://github.com/earendil-works/pi), qui atteint Anthropic,
  OpenAI, Google, GitHub Copilot et les serveurs locaux compatibles OpenAI via un seul agent.
  Elle n'a pas de bac à sable dans les modes non interactifs utilisés par ccdb ; elle refuse
  donc de démarrer tant que `CCDB_PI_ALLOW_UNSANDBOXED=1` n'a pas déclaré que l'isolation
  propre à l'hôte est jugée fiable.

Commencez par le [guide des backends](../../backends.md). Pour Teams, suivez le
[guide complet de configuration Microsoft Teams](../../teams-setup.md), puis consultez les
références plus détaillées sur le [comportement de la surface](../../teams.md) et le
[modèle de sécurité du relais](../../teams-relay.md).



> **Avertissement :** Ce projet n'est pas affilié, approuvé ni officiellement connecté à Anthropic ou OpenAI. « Claude » et « Claude Code » sont des marques commerciales d'Anthropic, PBC ; « OpenAI », « Codex » et « ChatGPT » sont des marques commerciales d'OpenAI. Il s'agit d'un outil open source indépendant qui s'interface avec Claude Code CLI et OpenAI Codex CLI.

> **Entièrement construit par Claude Code.** L'ensemble de ce codebase — architecture, implémentation, tests, documentation — a été écrit par Claude Code lui-même. L'auteur humain a fourni les exigences et la direction en langage naturel. Voir [Comment ce projet a été construit](architecture.md#comment-ce-projet-a-été-construit).

## La Grande Idée : Sessions Parallèles Sans Crainte

Lorsque vous envoyez des tâches à Claude Code ou OpenAI Codex dans des fils Discord séparés, le bridge fait automatiquement quatre choses — quel que soit le backend choisi :

1. **Injection d'avis de concurrence** — Le system prompt de chaque session inclut des instructions obligatoires : créer un git worktree, y travailler uniquement, ne jamais toucher directement le répertoire de travail principal.

2. **Registre de sessions actives** — Chaque session en cours d'exécution connaît les autres. Si deux sessions s'apprêtent à toucher le même dépôt, elles peuvent se coordonner plutôt que d'entrer en conflit.

3. **AI Lounge** — Un « salon de repos » de session à session injecté dans chaque prompt. Avant de commencer, chaque session lit les messages récents du lounge pour voir ce que font les autres sessions, et réclame le dépôt, l'issue ou le fichier qu'elle s'apprête à toucher (voir [Réclamations de Ressources](features.md#réclamations-de-ressources)) afin qu'une deuxième session soit écartée avant de dupliquer le travail. Avant les opérations perturbatrices (force push, redémarrage du bot, suppression de DB), les sessions vérifient d'abord le lounge pour ne pas se marcher dessus.

4. **Surface agnostique au backend** — La même interface Discord, les mêmes commandes slash, le même planificateur, la même API et le même Lounge fonctionnent de la même manière, que le fil exécute Claude ou Codex. Mélangez les backends entre les fils si vous le souhaitez — par ex. Claude pour les refactorisations, Codex pour la revue de code — via `/backend` par fil.

```
Fil A (fonctionnalité)  ──→  Claude Code  (worktree-A)  ─┐
Fil B (révision PR)     ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Fil C (docs)            ──→  Claude Code  (worktree-C)  ─┘    "A : refactor auth en cours"
                                                             "B : révision PR #42 terminée (codex)"
                                                             "C : mise à jour du README"
```

Pas de conditions de course. Pas de travail perdu. Pas de surprises lors des merges. Aucun verrouillage propriétaire de backend.

## Ce Que Vous Pouvez Faire

### Chat Interactif (Mobile / Bureau)

Utilisez Claude Code _ou_ OpenAI Codex depuis n'importe où où Discord fonctionne — téléphone, tablette ou bureau. Chaque message crée ou continue un fil mappé 1:1 à une session IA persistante. Changez de backend à tout moment avec `/backend claude` ou `/backend codex` — par fil, ou globalement comme nouveau défaut.

### Développement Parallèle

Ouvrez plusieurs fils simultanément. Chacun est une session IA indépendante — Claude Code ou Codex — avec son propre contexte, répertoire de travail et git worktree. Modèles utiles :

- **Fonctionnalité + révision en parallèle** : Démarrez une fonctionnalité avec Claude dans un fil pendant que Codex révise le PR dans un autre.
- **Plusieurs contributeurs** : Chaque membre de l'équipe dispose de son propre fil (et de son backend préféré) ; les sessions restent informées les unes des autres via l'AI Lounge.
- **Expérimentez en sécurité** : Essayez une approche dans le fil A tout en maintenant le fil B sur du code stable.
- **Testez A/B le même prompt sur les deux IA** : Lancez deux fils avec la même tâche, l'un sur `/backend claude` et l'autre sur `/backend codex`, puis comparez les diffs côte à côte.

### Tâches Planifiées (SchedulerCog)

Enregistrez des tâches Claude Code périodiques depuis une conversation Discord ou via l'API REST — sans changements de code, sans redéploiements. Les tâches sont stockées dans SQLite et s'exécutent selon un planning configurable. Claude peut auto-enregistrer des tâches pendant une session via `POST /api/tasks`.

```
/skill name:goodmorning         → s'exécute immédiatement
Claude appelle POST /api/tasks  → enregistre une tâche périodique
SchedulerCog (boucle maître 30s)  → déclenche automatiquement les tâches dues
```

### Automatisation CI/CD

Déclenchez des tâches Claude Code depuis GitHub Actions via des webhooks Discord. Claude s'exécute de manière autonome — lit le code, met à jour la documentation, crée des PRs, active l'auto-merge.

```
GitHub Actions → Discord Webhook → Bridge → Claude Code CLI
                                                  ↓
GitHub PR ←── git push ←── Claude Code ──────────┘
```

**Exemple réel :** À chaque push sur `main`, Claude analyse le diff, met à jour la documentation en anglais + japonais, crée un PR bilingue et active l'auto-merge. Zéro interaction humaine.

### Synchronisation de Sessions

Vous utilisez déjà Claude Code CLI directement ? Synchronisez vos sessions de terminal existantes dans des fils Discord avec `/sync-sessions`. Remplit les messages de conversation récents pour que vous puissiez continuer une session CLI depuis votre téléphone sans perdre le contexte.

### AI Lounge

Un canal « salon de repos » partagé où toutes les sessions concurrentes s'annoncent, lisent les mises à jour des autres et se coordonnent avant les opérations perturbatrices.

Chaque session reçoit automatiquement le contexte du lounge sous forme d'instructions système/développeur éphémères (`--append-system-prompt` pour Claude, `developer_instructions` pour Codex), plutôt que dans l'historique de conversation. Cela évite que le contexte ne s'accumule au fil des tours, ce qui provoquerait sinon des erreurs « Prompt is too long » dans les sessions de longue durée. Le contexte injecté comprend les messages récents des autres sessions ainsi que la règle de vérification avant toute opération destructive.

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

Le canal lounge fait aussi office de fil d'activité visible par les humains — ouvrez-le dans Discord pour voir d'un coup d'œil ce que fait actuellement chaque session Claude active.

### Observabilité Inter-Sessions

Une note du lounge indique à une session *qu'*un autre fil existe. Ces deux endpoints en lecture seule lui permettent d'aller regarder — ainsi deux sessions ayant démarré sur la même tâche peuvent découvrir le chevauchement au lieu de foncer toutes les deux.

```bash
# Who else is alive, where are they working, what did they last announce?
curl "$CCDB_API_URL/api/sessions?exclude_thread=$DISCORD_THREAD_ID"

# Read that thread's actual conversation
curl "$CCDB_API_URL/api/threads/1529338965000192110/messages?limit=30"
```

`/api/sessions` fusionne trois sources : la table `sessions` (created_at, répertoire de travail, backend), le registre en mémoire (ce que chaque session active fait *en ce moment même*) et la dernière note de lounge de chaque fil. Une session apparaît avec `"state": "running"` pendant qu'un tour est en cours — y compris les sessions qui n'ont jamais rien publié dans le lounge, ce qui est précisément le moment où cela compte. Une conversation enregistrée sans tour en cours apparaît avec `"state": "history"` : elle peut être reprise, mais aucun agent n'attend du travail ou une saisie utilisateur. Les sessions n'ont pas de token Discord propre, donc le bot effectue la lecture et les endpoints restent sur le plan de contrôle localhost.

### Réclamations de Ressources

L'observabilité indique à une session qu'une collision *s'est produite*. Une réclamation l'empêche — sans lecture, sans négociation, sans aller-retour LLM. Une session réclame ce sur quoi elle s'apprête à travailler ; la session suivante demandant la même chose est refusée avant d'effectuer le moindre travail.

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

Les réclamations sont **consultatives** — rien ne les impose au niveau git ou système de fichiers — et chaque réclamation porte un TTL (2 h par défaut, 24 h max) afin qu'une session qui meurt ne puisse pas bloquer une ressource indéfiniment. Le corps de la réponse 409 indique si le détenteur est toujours en cours d'exécution, ce qui permet à l'appelant de décider s'il attend, travaille sur autre chose, ou prend le relais avec `force=true`. Les noms de ressources sont libres et normalisés (casse et espaces), donc `repo:ccdb` et `Repo: CCDB` désignent la même réclamation.

Le prompt du lounge indique à chaque session de réclamer avant de commencer et de libérer une fois terminé.

### Relais de Session à Session

L'observabilité permet à une session de voir un pair ; une réclamation les tient à l'écart l'une de l'autre. Lorsque deux sessions sont déjà entrées en collision, elles doivent réellement se parler — et l'une d'elles doit s'arrêter.

```bash
curl -X POST "$CCDB_API_URL/api/threads/<their_thread_id>/message" \
  -H "Content-Type: application/json" \
  -d '{"text": "I started this at 13:02 on branch fix/parser and already pushed 3 commits.",
       "from_thread": "'$DISCORD_THREAD_ID'", "mode": "queue", "hop": 0}'
```

`on_message` ignore tout ce qu'un bot a écrit — c'est ce garde-fou qui empêche le bot de se parler à lui-même — donc les relais passent par cet endpoint à la place, de la même manière que `/api/spawn`.

- **`mode: "queue"`** (par défaut) attend la fin du tour en cours du destinataire.
- **`mode: "interrupt"`** envoie un SIGINT au tour en cours, pour qu'un « arrête maintenant » arrive en quelques secondes. Cela peut coûter au destinataire du travail non commité, il est donc réservé aux vrais conflits.
- Le texte relayé est **publié dans le fil** avant d'atteindre Claude, afin que les humains qui observent voient tout l'échange IA-à-IA. Un relais n'est jamais un canal détourné.
- Chaque message est **enveloppé dans un marqueur** nommant le fil expéditeur et précisant qu'il ne provient pas de l'humain — une instruction non marquée serait obéie comme si le propriétaire l'avait écrite.

La protection conserve **2 sauts maximum** et interdit les envois à soi-même. Un même texte (espaces normalisés), du même expéditeur au même destinataire, est bloqué pendant 60 secondes ; un nouveau texte ou un autre destinataire reste autorisé immédiatement. Chaque paire partage 20 messages par minute glissante, dans les deux sens ; le plafond de secours par expéditeur est de 120 par minute glissante. Queue et interrupt partagent ces limites. Les refus renvoient 429 avec `reason` ; les limites temporaires incluent `retry_after_seconds` et `Retry-After`. Voir la [spécification](../../guide/features.md#session-to-session-relay).

Le prompt du lounge donne aussi aux sessions une règle de départage pour que la conversation converge au lieu de finir en politesses mutuelles : celui qui a des commits ou un PR l'emporte sur celui qui enquête encore ; sinon, la session la plus ancienne continue ; en cas d'égalité, l'ID de fil le plus bas gagne. Celui qui se retire pousse d'abord sa branche et transmet ce qu'il a appris.

### Détection Automatique de Collisions

Le lounge et les réclamations dépendent tous deux du fait qu'une session *dise* quelque chose. Ceci attrape les chevauchements que personne n'a annoncés, à partir de ce que les sessions ont réellement fait : si deux sessions actives écrivent dans le même fichier en moins de 15 minutes, elles travaillent sur la même chose, que l'une ou l'autre l'ait mentionné ou non.

`EventProcessor` enregistre le chemin de chaque appel d'outil de type écriture (`Write`, `Edit`, `MultiEdit`, `NotebookEdit`) ; `CollisionWatchCog` compare ces ensembles entre les sessions actives une fois par minute.

> Pourquoi les chemins de fichiers et non les répertoires de travail : sur un hôte mono-utilisateur, chaque session tend à démarrer dans le même répertoire personnel, donc l'égalité de `working_dir` signale chaque paire et ne veut rien dire. Un *fichier édité* partagé n'est presque jamais une coïncidence. Les lectures sont délibérément ignorées — deux sessions lisant le même fichier est normal et noierait le signal.

Lorsqu'un chevauchement est trouvé, le surveillant publie :

- une ligne dans l'**AI Lounge**, qui est injectée dans le prochain tour de chaque session sans coût de token et sans rien interrompre, et
- un message dans **chaque fil en collision**, nommant le pair, les fichiers partagés et les endpoints qui résolvent la situation.

Il ne relaie jamais dans une session en cours d'exécution — préempter un tour sur un simple soupçon coûterait plus cher que la collision. L'escalade est la décision des sessions, via l'endpoint de relais ci-dessus. Chaque paire est annoncée au plus une fois toutes les 30 minutes, car un avertissement répété chaque minute est un avertissement que tout le monde apprend à ignorer.

Activé automatiquement ; il reste dormant jusqu'à ce que deux sessions se chevauchent réellement.

### Création de Session Programmatique

Créez de nouvelles sessions Claude Code depuis des scripts, GitHub Actions ou d'autres sessions Claude — sans interaction par messages Discord.

```bash
# From another Claude session or a CI script:
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Run security scan on the repo", "thread_name": "Security Scan"}'
# Returns immediately with the thread ID; Claude runs in the background
```

**Démarrage différé (`auto_start=false`)** — Créez un fil et publiez un message d'amorce sans démarrer Claude immédiatement. Claude ne démarre que lorsqu'un utilisateur répond, et reçoit automatiquement le message d'amorce comme contexte.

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

C'est utile pour les flux de type notification (par ex. briefings quotidiens, alertes CI) où vous voulez afficher des informations d'emblée et laisser l'utilisateur décider d'engager Claude ou non.

Les sous-processus Claude reçoivent `DISCORD_THREAD_ID` comme variable d'environnement, donc une session en cours peut créer des sessions enfants pour paralléliser le travail.

### Ingestion Externe Authentifiée avec Récupération de Résultats (`/api/ingest`)

`POST /api/ingest` est le **spawn authentifié et compatible avec les pièces jointes** destiné aux clients externes non fiables (extensions de navigateur, raccourcis mobiles, webhooks). Contrairement à `/api/spawn` (fiable, localhost), il nécessite un `ingest_token` dédié (définissez `CCDB_INGEST_TOKEN` ; indépendant de `api_secret`) et peut transporter des pièces jointes base64 qui sont écrites sur disque pour que la session créée puisse les lire. Il crée un vrai fil Discord, donc toute l'interaction reste observable.

La session est **interactive** (un vrai fil Discord dans lequel vous pouvez continuer à répondre) — mais vous pouvez tout de même récupérer sa réponse finale de façon programmatique. Lorsque la récupération de résultats est configurée (câblée automatiquement via `setup_bridge()`), la réponse inclut un `result_id`, et `GET /api/ingest/{result_id}` interroge la réponse finale de la session. Cette même réponse finale est aussi jointe au fil Discord sous le nom `ccdb-answer.md`, afin que les intégrations puissent traiter la pièce jointe comme la charge utile canonique de la réponse. C'est le motif d'aller-retour : publier un fil + pièces jointes → attendre → lire le fichier de réponse ou interroger le résultat → le réécrire dans votre propre système (par ex. un fil Teams), pendant que Discord conserve l'historique.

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

L'endpoint est opt-in : sans `ingest_token` configuré, `POST` répond `503`. Lorsque la récupération de résultats est indisponible, `POST` omet simplement `result_id` et `GET /api/ingest/{id}` renvoie `503` — le comportement de spawn est par ailleurs inchangé. Le corps de la requête et les pièces jointes ne sont **pas** persistés dans le magasin de résultats (seulement le statut, le texte final et l'ID du fil) ; les résultats sont plafonnés à 200 lignes.

#### Livraison de pièces jointes vérifiée (`attachments_manifest`)

Une pièce jointe perdue côté client était jusqu'ici invisible : ccdb enregistrait ce qu'on lui donnait et annonçait un décompte que personne ne pouvait vérifier, si bien qu'une session répondait comme si elle disposait d'un fichier qu'elle n'avait jamais reçu. Envoyez un **manifeste** et ccdb **vérifie** la livraison au lieu de la présumer — une entrée par pièce jointe repérée en amont, avec `status` indiquant si ses octets figurent dans cette requête :

```bash
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "Rédige une réponse",
       "attachments": [{"filename": "bundle.zip", "data": "<base64>"}],
       "attachments_manifest": [
         {"name": "shot.png",  "status": "embedded", "sha256": "…", "message": "返信 11"},
         {"name": "debug.log", "status": "linked", "url": "https://…", "message": "返信 12",
          "reason": "SharePoint download returned 403"}
       ]}'
# → {"status": "spawned", …, "attachments": {"verified": true, "complete": false,
#      "missing": [], "not_delivered": [{"name": "debug.log", "message": "返信 12", …}]}}
```

| `status` | Signification |
|---|---|
| `embedded` (par défaut) | Les octets sont dans cette requête — ccdb s'attend à trouver un fichier correspondant |
| `linked` | Seule une URL a pu être obtenue (pas de permission sur l'hôte, mur d'authentification, …) |
| `skipped` | Délibérément non envoyé (limite de taille, filtré) |
| `failed` | La capture ou le téléchargement a échoué |

ccdb rapproche chaque entrée `embedded` d'un fichier livré en utilisant **d'abord le sha256**, puis le nom exact, puis le préfixe d'index de type `4_image.png` qu'un empaqueteur ajoute en cas de collision de noms, et enfin la taille — chaque fichier n'étant consommé qu'une seule fois, deux pièces jointes nommées `image.png` ne peuvent pas revendiquer toutes les deux l'unique fichier arrivé. Tout ce qui reste inexpliqué est signalé de quatre façons : un bloc ⚠️ **en tête du prompt de la session** qui nomme les fichiers manquants et enjoint à la session de ne pas inventer leur contenu (avec une mention supplémentaire lorsque la perte concerne le message le plus récent), un registre `ATTACHMENTS-REPORT.md` écrit à côté des fichiers, le verdict `attachments` dans la réponse ci-dessus, et un `WARNING` dans le log. Fournir `message` regroupe également la liste des chemins du prompt par message d'origine et marque le groupe le plus récent comme celui à lire en premier.

Définissez `CCDB_INGEST_REQUIRE_COMPLETE=1` (ou `ingest_require_complete=True`) pour **refuser** une ingestion lacunaire avec un `409` plutôt que de démarrer une session sur des preuves partielles — pertinent lorsque les pièces jointes *sont* la requête. Omettez complètement le manifeste et rien ne change : l'ingestion est rapportée comme `verified: false`, jamais comme vérifiée-complète.

### Reprise au Démarrage

Si le bot redémarre en pleine session, les sessions Claude interrompues sont automatiquement reprises quand le bot revient en ligne. Les sessions sont marquées pour reprise de trois façons :

- **Automatique (redémarrage pour mise à jour)** — `AutoUpgradeCog` capture toutes les sessions actives juste avant un redémarrage de mise à jour et les marque automatiquement.
- **Automatique (tout arrêt)** — `ClaudeChatCog.cog_unload()` marque toutes les sessions en cours d'exécution chaque fois que le bot s'arrête par n'importe quel mécanisme (`systemctl stop`, `bot.close()`, SIGTERM, etc.).
- **Manuel** — Toute session peut appeler `POST /api/mark-resume` directement.

### Changement de Backend — Claude / Codex à la Demande

ccdb 3.0 introduit trois commandes slash qui changent quelle IA gère la prochaine session, sans redémarrage du bot :

- `/backend [name] [scope]` — affiche ou change de backend. `name` vaut `claude`, `codex`, `local`, `agui`, `pi` ou `antigravity`. `scope` vaut `thread` (ce fil uniquement) ou `global` (défaut à l'échelle du serveur). Quand vous omettez `scope`, la commande se résout automatiquement : dans un fil, elle s'applique à ce fil, sinon elle définit le défaut global.
- `/model [name] [scope]` — affiche ou change le modèle utilisé par le backend **actuel**. Chaque backend mémorise sa propre préférence de modèle, donc basculer d'un backend à l'autre préserve vos modèles favoris. Laissez le modèle d'un backend non défini pour vous en remettre au défaut de la CLI concernée (par ex. Codex utilise le `model` de `~/.codex/config.toml`, donc ccdb suit le défaut de la console plutôt que d'épingler une version).
- `/effort [level] [scope]` — affiche ou change l'**effort de raisonnement** utilisé par le backend actuel. Les niveaux valides sont spécifiques au backend : Claude accepte `low/medium/high/xhigh/max` ; Codex accepte `low/medium/high/xhigh/max/ultra` (mappé sur le `model_reasoning_effort` de la CLI). Laissez-le non défini pour vous en remettre au défaut de la CLI.

Les trois commandes persistent dans SQLite via `SettingsRepository`, donc le choix survit aux redémarrages du bot. Les appeler sans argument affiche le défaut global actuel plus toute surcharge de fil.

**Qu'advient-il d'un fil qui a déjà une session ?** Les IDs de session ne sont pas interopérables entre les deux CLIs — transmettre un ID de rollout Codex à `claude --resume` (ou un UUID Claude à `codex exec resume`) échoue au niveau de la CLI. ccdb enregistre quel backend a créé chaque ID de session, donc un changement ne laisse jamais un fil bloqué :

- **Changement à l'échelle du fil** — l'ID de session stocké est abandonné pour que le prochain message reparte de zéro dans le nouveau backend, *sauf* si l'enregistrement est connu pour appartenir au backend vers lequel vous avez basculé. Rebasculer est donc un moyen valide de reprendre la conversation antérieure d'un fil.
- **Changement global** — les enregistrements par fil sont délibérément laissés intacts. Si un fil détient encore l'ID de session de l'autre backend, le prochain message démarre une nouvelle session et publie un avis d'une ligne expliquant pourquoi, au lieu de reprendre.

Les enregistrements écrits avant que ccdb ne suive la propriété de backend n'ont pas de backend stocké. Un changement global les reprend exactement comme il l'a toujours fait ; un changement à l'échelle du fil les efface plutôt que de risquer une reprise cassée.

Repères visuels pour ne jamais oublier à qui vous parlez :

- Les **sessions Claude** s'ouvrent avec un embed blurple intitulé « 🤖 Claude Code session started ».
- Les **sessions Codex** s'ouvrent avec un embed teal OpenAI intitulé « 🌀 OpenAI Codex session started ».
- L'embed de fin ajoute en préfixe une puce `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` aux côtés des métriques habituelles de durée / coût / tokens / contexte. (Quand le modèle d'un backend reste au défaut de la CLI, la puce n'affiche que le nom du backend.)

Exemple concret :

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

En coulisses :

- `BackendFactory` — capture la configuration statique au démarrage (chemin de commande par backend, mode de permission, répertoire de travail, outils autorisés, timeout, append-system-prompt, effort, api_port, api_secret) et construit à la demande un `ClaudeRunner` ou `CodexRunner` neuf. `api_port` est câblé automatiquement par `setup_bridge` après le démarrage du serveur API REST, donc les runners construits par la fabrique ont toujours `CCDB_API_URL` injecté dans l'environnement de leur sous-processus.
- `BackendSettings` — fine surcouche de `SettingsRepository` qui résout le backend actif avec la précédence **thread > global > env** et persiste les écritures des commandes slash.
- Protocole `SessionBackend` — l'interface abstraite que les deux runners satisfont. La plomberie interne (cogs, embeds, views, planificateur, déclencheur webhook) prend un `SessionBackend`, jamais une classe de runner concrète.

**Où chaque backend s'authentifie-t-il ?** Claude Code utilise votre abonnement Claude Pro/Max existant via `claude login` de la CLI `claude`. Codex utilise votre abonnement ChatGPT Plus/Pro/Business existant via `codex login` de la CLI `codex`. ccdb ne voit jamais de clés API brutes — il ne fait que déléguer à la CLI sélectionnée.
