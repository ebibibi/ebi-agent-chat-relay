# Possibilités

← Retour au [README](../README.md) · **Possibilités** · [Référence des fonctionnalités](reference.md) · [Prise en main](getting-started.md) · [Automatisation, planificateur et API REST](automation.md) · [Architecture et historique du projet](architecture.md)


### Discussion interactive sur mobile et ordinateur

Utilisez Claude Code _ou_ OpenAI Codex partout où fonctionne Discord, sur téléphone, tablette ou ordinateur. Chaque message ouvre ou poursuit un fil associé à une seule session IA persistante. Changez de moteur à tout moment avec `/backend claude` ou `/backend codex`, pour un fil ou comme nouveau réglage global par défaut.

### Développement en parallèle

Ouvrez plusieurs fils simultanément. Chacun constitue une session IA indépendante, Claude Code ou Codex, avec son propre contexte, répertoire de travail et arbre de travail Git. Voici quelques usages.

- **Développement et revue en parallèle** — Lancez une fonctionnalité avec Claude dans un fil pendant que Codex examine la PR dans un autre.
- **Plusieurs contributeurs** — Chaque membre dispose de son propre fil et du moteur de son choix. Les sessions se tiennent informées via AI Lounge.
- **Expérimentation sans risque** — Essayez une approche dans le fil A tout en gardant le code stable dans le fil B.
- **Comparaison des deux IA sur une même consigne** — Lancez deux fils sur la même tâche, l’un avec `/backend claude` et l’autre avec `/backend codex`, puis comparez les différences côte à côte.

### Tâches planifiées (SchedulerCog)

Demandez un travail récurrent ou ponctuel dans une conversation (« chaque jour ouvré à 9 h, résume les nouvelles issues ») ou enregistrez-le via l’API REST, sans modifier le code ni redéployer. L’agent sait comment l’enregistrer avec `POST /api/tasks` et vous indique la date de la prochaine exécution. Les tâches sont conservées dans SQLite.

Chaque exécution conserve un résultat : son état, sa conversation et, en cas d’échec, la raison. Consultez-les avec `GET /api/tasks/{id}/runs`. Un travail ponctuel est considéré comme consommé dès son démarrage : une exécution échouée ou interrompue n’est donc pas répétée par accident. Voir [Planifications](../../schedules.md).

Dans la Console, **🗓 Schedules** montre sur un seul écran ce qui va s’exécuter, ce qui a échoué et tous les résultats. Créez-y du travail pour l’IA à partir d’un modèle ou d’une conversation qui s’est bien passée. Vos propres commandes peuvent aussi s’exécuter à l’heure, sans IA : voir [Tâches privées](../../private-jobs.md). Le travail ne s’exécute que si l’ordinateur est actif et le relais en marche : voir [Garder les planifications actives](../../always-on.md).

Lorsqu’une tâche récurrente échoue trois fois de suite, la Console affiche une seule carte qui demande s’il faut la suspendre. Seul votre appui suspend la tâche. Discord et Teams n’affichent pas cette carte. Voir [Une tâche qui échoue sans cesse](../../schedules.md#a-task-that-keeps-failing).

```
/skill name:goodmorning         → runs immediately
Claude calls POST /api/tasks    → registers a recurring or one-time task
SchedulerCog (30s master loop)  → fires due tasks automatically
```

### Attendre la CI sans occuper de place (WaitWatcherCog)

Un tour qui surveille un pipeline occupe inutilement une place d’exécution. La session peut enregistrer une **attente** avec une commande de vérification telle que `gh pr checks 12`, puis terminer son tour. ccdb relance cette commande sans shell, modèle ni place de session et reprend le fil avec le résultat à la fin, à l’expiration ou après des échecs répétés. Cela fonctionne avec GitHub, Azure Pipelines et tout système doté d’une commande d’état, sans webhook ni entrée publique. Voir [docs/waits.md](../../waits.md).

```
Claude calls POST /api/waits    → registers the probe, ends its turn
WaitWatcherCog (15s loop)       → runs due probes
probe says done                 → "[WAIT FINISHED]" continuation in the same thread
```

### Automatisation CI/CD

Déclenchez des tâches Claude Code depuis GitHub Actions via des webhooks Discord. Claude lit le code, actualise la documentation, crée les PR et active la fusion automatique en toute autonomie.

```
GitHub Actions → Discord Webhook → Bridge → Claude Code CLI
                                                  ↓
GitHub PR ←── git push ←── Claude Code ──────────┘
```

**Exemple réel.** À chaque push sur `main`, Claude analyse les différences, actualise la documentation anglaise et japonaise, crée une PR bilingue et active la fusion automatique sans intervention humaine.

### Synchronisation des sessions

Vous utilisez déjà directement la CLI Claude Code ? Synchronisez vos sessions de terminal existantes dans des fils Discord avec `/sync-sessions`. Les messages récents sont importés pour poursuivre une session CLI depuis votre téléphone sans perdre le contexte.

### AI Lounge

Ce salon de pause partagé permet à toutes les sessions simultanées de se présenter, de lire les nouvelles des autres et de se coordonner avant les opérations perturbatrices.

Chaque session reçoit une seule fois les règles du salon dans ses instructions système ou développeur (`--append-system-prompt` pour Claude, `developer_instructions` pour Codex). Elles restent identiques à l’octet près pendant toute la conversation pour préserver le cache des instructions. Les éléments variables (annonces récentes, autres sessions actives et leurs répertoires, protection après compactage) précèdent le message du tour dans un court bloc `<relay-context>` différentiel. Une nouvelle session reçoit l’état complet. Un tour repris reçoit uniquement les annonces inédites et la liste des sessions si elle a changé. Une commande slash ne reçoit aucun bloc. Les changements attendent le message suivant.

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

**Limitez les annonces à 200 caractères sur une ou deux lignes.** Chaque annonce est injectée dans toutes les sessions démarrées ensuite. Sa longueur coûte donc à tout le monde. Indiquez *ce que vous faites* ou *ce qui a changé*. L’analyse des causes, la liste des PR fusionnées et les enseignements vont dans la PR ou la documentation du dépôt, où on pourra les retrouver. La même limite vaut pour la note de fin de session.

La limite sert de rappel. Une annonce trop longue reste enregistrée **intégralement** pour éviter de perdre la seule phrase importante. `POST /api/lounge` renvoie simplement un champ supplémentaire `hint` indiquant la longueur et les éléments à omettre la prochaine fois. Une règle dans les instructions s’étant révélée trop facile à oublier, l’API la rappelle aussi.

Le salon sert également de flux d’activité pour les humains. Ouvrez-le dans Discord pour voir d’un coup d’œil le travail de chaque session Claude active.

**Rôles du salon et des API de coordination.** Les interfaces entre sessions décrites ci-dessous permettent de *découvrir* les sessions actives, de lire un autre fil et de réserver une ressource. `GET /api/sessions`, `GET /api/threads/{id}/messages` et `POST /api/claims` le font précisément, même pour les sessions sans annonce. Le salon conserve ce qu’aucun appel structuré ne transmet, les **annonces générales sans destinataire unique** (« redémarrage du bot », « publication de la version 3.2.0 ») et les **intentions annoncées avant d’agir**. Utilisez-le pour les annonces collectives et réservez les recherches aux API.

**Le miroir Discord est facultatif.** Les échanges entre IA passent par le salon stocké en base et injecté dans les instructions de chaque session. La copie dans un salon Discord est une commodité distincte pour les humains, contrôlée par un seul réglage.

- **Activé** — Indiquez un salon dans `COORDINATION_CHANNEL_ID` (ou `lounge_channel_id`) pour y recopier les annonces à l’intention des humains.
- **Désactivé** — Laissez ce paramètre vide. Le salon interne et toutes les API de coordination fonctionnent à l’identique, sans flux Discord. Si le salon configuré est ensuite supprimé, le miroir le détecte et se désactive jusqu’à la fin du processus, sans effet sur le salon en base.

Un déploiement où personne ne lit le salon peut donc désactiver le miroir sans rien perdre.

### Observation des autres sessions

Une annonce révèle *l’existence* d’un autre fil. Ces deux points de terminaison en lecture seule permettent de l’examiner pour que deux sessions ayant démarré la même tâche détectent le doublon avant de poursuivre chacune de son côté.

```bash
# Who else is alive, where are they working, what did they last announce?
curl "$CCDB_API_URL/api/sessions?exclude_thread=$DISCORD_THREAD_ID"

# Read that thread's actual conversation
curl "$CCDB_API_URL/api/threads/1529338965000192110/messages?limit=30"
```

`/api/sessions` réunit trois sources, la table `sessions` (created_at, répertoire de travail, moteur), le registre en mémoire (activité de chaque session *à cet instant*) et la dernière annonce de chaque fil. Toute session avec un tour en cours apparaît avec `"state": "running"`, même si elle n’a jamais publié d’annonce, précisément le cas où cette visibilité compte. Une conversation enregistrée sans tour actif apparaît avec `"state": "history"`. Elle peut être reprise, ce qui ne signifie pas qu’un agent attend du travail ou une réponse. Les sessions ne disposant pas de leur propre jeton Discord, le bot effectue la lecture et ces points restent sur le service de contrôle localhost.

### Réservation de ressources

L’observation permet de constater qu’un conflit *a eu lieu*. Une réservation le prévient sans lecture, négociation ni aller-retour avec un modèle. Une session réserve ce sur quoi elle va travailler. La suivante demandant la même ressource essuie un refus avant de commencer.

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

Les réservations sont **indicatives**. Git et le système de fichiers ne les imposent pas. Chacune expire après un délai (2 h par défaut, 24 h maximum) pour qu’une session morte ne bloque pas indéfiniment la ressource. Le corps de la réponse 409 précise si le détenteur travaille encore. L’appelant peut alors attendre, travailler ailleurs ou reprendre la main avec `force=true`. Les noms sont libres et normalisés pour la casse et les espaces. Ainsi `repo:ccdb` et `Repo: CCDB` désignent la même réservation.

Les instructions du salon demandent à chaque session de réserver avant de commencer et de libérer à la fin.

### Relais entre sessions

L’observation permet de repérer les autres sessions et les réservations évitent les chevauchements. Lorsque deux sessions sont déjà en conflit, elles doivent communiquer et l’une doit s’arrêter.

```bash
curl -X POST "$CCDB_API_URL/api/threads/<their_thread_id>/message" \
  -H "Content-Type: application/json" \
  -d '{"text": "I started this at 13:02 on branch fix/parser and already pushed 3 commits.",
       "from_thread": "'$DISCORD_THREAD_ID'", "mode": "queue", "hop": 0}'
```

`on_message` ignore tout texte d’un bot pour éviter que le bot se parle à lui-même. Les messages relayés passent donc par ce point de terminaison comme le fait `/api/spawn`.

- **`mode: "queue"`** (par défaut) attend la fin du tour en cours du destinataire.
- **`mode: "interrupt"`** envoie SIGINT au tour actif pour faire passer un ordre d’arrêt en quelques secondes. Réservez-le aux vrais conflits car le destinataire peut perdre du travail non validé.
- Le texte relayé est **publié dans le fil** avant de parvenir à Claude. Les humains voient ainsi tout l’échange entre IA, sans canal caché.
- Chaque message est **entouré d’un marqueur** indiquant le fil émetteur et précisant son origine non humaine. Sans marqueur, la consigne serait suivie comme si le propriétaire l’avait écrite.

Le véritable risque est la boucle entre deux sessions qui consomment des jetons et s’interrompent indéfiniment en se répondant. La protection distingue plusieurs risques.

- **Chaînes déclarées** — Deux sauts maximum et aucun envoi à soi-même.
- **Doublons** — Un même texte après normalisation des espaces est bloqué pendant 60 secondes entre le même émetteur et le même destinataire. Une suite différente ou la même consigne à un autre exécutant passe immédiatement.
- **Échanges rapides** — 20 messages par minute glissante pour une paire, les deux sens cumulés. Remettre `hop` à zéro ou changer le texte ne contourne pas cette limite. Les autres paires gardent leur propre quota.
- **Saturation par un émetteur** — 120 messages par minute glissante tous destinataires confondus. C’est un plafond d’urgence, plus large qu’un quota de cinq messages de coordination.

Les modes attente et interruption partagent ces quotas. Les envois en cours réservent leur capacité avant toute recherche asynchrone et la libèrent en cas d’échec. Pour Discord, l’acceptation signifie que la livraison a été planifiée. Les échecs ultérieurs comptent encore. La protection ne conserve en mémoire que l’empreinte du texte et purge les états expirés de tous les émetteurs et paires. Ces limites sont propres au processus et repartent à zéro au redémarrage.

Les refus renvoient 429 avec `error` et un code `reason` stable (`duplicate`, `pair_burst`, `sender_burst`, `hop_limit`, `invalid_hop` ou `self_send`). Les refus temporaires incluent aussi `retry_after_seconds` et l’en-tête `Retry-After`. Les refus liés aux sauts et aux envois à soi-même n’expirent pas. Ne renouvelez pas la même demande. Aucun passage en force n’est possible. Ces règles détectent les répétitions et rafales sans évaluer l’importance du sens du message.

Les instructions donnent aussi une règle de départage pour éviter une suite de politesses mutuelles. La session qui possède des commits ou une PR prime sur celle encore en phase d’étude. Sinon, la plus ancienne continue. En cas d’égalité, le plus petit identifiant de fil l’emporte. La session qui s’arrête pousse d’abord sa branche et transmet ses découvertes.

### Détection automatique des conflits

Le salon et les réservations dépendent de ce qu’une session *déclare*. Ce mécanisme repère les chevauchements non annoncés à partir des actions réelles. Deux sessions actives écrivant dans le même fichier à moins de 15 minutes d’intervalle travaillent sur le même élément, même sans le signaler.

`EventProcessor` enregistre le chemin de chaque appel d’outil d’écriture (`Write`, `Edit`, `MultiEdit`, `NotebookEdit`). `CollisionWatchCog` compare ces ensembles entre sessions actives une fois par minute.

> Pourquoi comparer les chemins des fichiers plutôt que les répertoires de travail ? Sur une machine mono-utilisateur, toutes les sessions démarrent souvent dans le même répertoire personnel. L’égalité de `working_dir` signalerait toutes les paires sans rien révéler. Un *fichier modifié* en commun est rarement une coïncidence. Les lectures sont volontairement ignorées car lire le même fichier est normal et noierait les vrais signaux.

Lorsqu’il détecte un chevauchement, le service de surveillance publie deux avertissements.

- Une ligne dans **AI Lounge**, injectée au prochain tour de chaque session sans coût en jetons ni interruption.
- Un message dans **chaque fil en conflit**, indiquant l’autre session, les fichiers communs et les points de terminaison permettant de résoudre le conflit.

Il ne relaie jamais de message dans une session en cours. Interrompre un tour sur un simple soupçon coûterait plus que le conflit. Les sessions décident elles-mêmes d’intervenir via le relais décrit plus haut. Une paire est signalée au plus une fois toutes les 30 minutes, car chacun finit par ignorer un avertissement répété chaque minute.

Activé automatiquement, ce mécanisme reste en veille jusqu’au chevauchement réel de deux sessions.

### Création programmatique de sessions

Lancez de nouvelles sessions Claude Code depuis des scripts, GitHub Actions ou d’autres sessions Claude sans échanger de message dans Discord.

```bash
# From another Claude session or a CI script:
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Run security scan on the repo", "thread_name": "Security Scan"}'
# Returns immediately with the thread ID; Claude runs in the background
```

**Démarrage différé (`auto_start=false`)** — Ouvrez une conversation et publiez un message initial sans lancer l’agent. L’agent démarre lorsqu’un utilisateur répond. Sur Discord, dans la Console et sur Teams, il reçoit d’abord la réponse, puis le message initial, signalé comme contexte et non comme instructions. Jusqu’à 80 000 caractères du message initial sont inclus ; au-delà, il est coupé et l’agent en est informé. Sur Discord, un message initial dépassant la limite par message est publié en plusieurs messages, et jusqu’à 40 messages précédant la première réponse humaine sont relus. Voir [Teams](../../teams.md) pour la façon dont le relais y conserve la publication. Tant que personne n’a répondu, la conversation porte le marqueur `❓` et une carte demande s’il faut commencer le travail.

```bash
# Post a notification; the agent starts when the user replies
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Good morning! Here is your daily summary: ...",
    "thread_name": "Morning Briefing",
    "auto_start": false
  }'
```

Ce mécanisme convient aux notifications (bilans quotidiens, alertes CI) où vous souhaitez afficher l’information immédiatement et laisser l’utilisateur décider de solliciter l’agent.

**Ajouter le demandeur au fil (`user_id`)** — Un fil créé par le bot n’a initialement aucun observateur et reste dans la liste du salon jusqu’à ce que quelqu’un le cherche. Passez un `user_id` Discord pour que ccdb ajoute l’utilisateur comme membre avant la publication initiale. Le fil apparaît ainsi parmi ceux qu’il a rejoints, dès la première ligne.

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "user_id": 123456789012345678
  }'
```

Une valeur de `user_id` autre qu’un entier strictement positif est une erreur de l’appelant et entraîne un refus 400. Un échec de l’ajout du membre côté Discord concerne uniquement la visibilité et reste sans effet sur le résultat. Un lancement ayant déjà créé le fil et démarré Claude n’est jamais déclaré en échec pour cette raison.

**Reconnaître les fils lancés par un agent (`🤖`)** — Un tel fil ressemble exactement à celui qu’une personne ouvre en écrivant dans le salon. Discord ne propose ni couleur ni badge par fil. Il reste donc le titre. ccdb ajoute un préfixe au nom choisi par l’appelant. `{"thread_name": "Nightly Triage"}` devient **🤖 Nightly Triage**. Le texte de l’agent est conservé et repérable dans la liste du salon. Le préfixe ne se répète jamais et survit à la limite de 100 caractères car la fin est tronquée. Définissez `CCDB_SPAWN_THREAD_MARKER` pour changer le marqueur ou utilisez une chaîne vide pour le désactiver. `/fork` et la reprise de session conservent leurs propres préfixes (`🔀`, `▶`), car un humain les a demandés.

**Identifier le *parent* d’un enfant (`parent_thread_id`)** — Un marqueur suffit pour un seul créateur. Quand plusieurs sessions délèguent simultanément, les titres `🤖` identiques masquent l’arborescence. Indiquez le fil appelant pour attribuer aux deux extrémités le même **code familial** de deux caractères, calculé à partir de son identifiant. Il n’est jamais alloué séparément, donc quiconque possède l’identifiant peut le recalculer.

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "parent_thread_id": '$DISCORD_THREAD_ID'
  }'
```

- Enfant — **🤖K2 Nightly Triage**
- Parent, renommé une seule fois au premier lancement — **🌳K2 son propre titre**
- Un enfant qui délègue à son tour garde les deux marques — **🤖K2 🌳P9 …**, enfant de K2 et racine de P9.
- Chaque fil reçoit un lien d’une ligne vers l’autre pour passer de l’un à l’autre en un clic.

La relation est aussi enregistrée pour que la session coordinatrice la lise sans analyser les titres. `GET /api/sessions` indique `parent_thread_id`, `family` et `children` pour chaque fil. Renommage, liens croisés et enregistrement sont tentés indépendamment sans garantie. Un parent archivé ou ayant atteint la limite de deux renommages Discord en dix minutes peut perdre la décoration sans empêcher le lancement. `CCDB_SPAWN_PARENT_MARKER` modifie `🌳` (vide pour le désactiver), sur le modèle de `CCDB_SPAWN_THREAD_MARKER`.

**Recevoir les nouvelles d’un enfant (`notify_parent`)** — Ajoutez `"notify_parent": true` à la création. Chaque fois que l’enfant se marque `candidate`, `done`, `waiting`, `review` ou `action`, le relais place un bref rapport dans la file du parent avec titre, état et emplacement du résultat. La livraison `queue` démarre un tour si le parent est inactif. Sinon, il lit le rapport après le tour en cours. Il peut vérifier le résultat, demander un complément et donner un bilan unique à l’utilisateur qui n’a plus à relayer manuellement chaque enfant. Seule une relation enregistrée par le relais à la création est suivie. Une marque sans changement ou répétant le même état dans les dix minutes ne produit pas de nouveau rapport. Chaque enfant envoie au maximum `CCDB_NOTIFY_PARENT_MAX_PER_CHILD` rapports (10 par défaut) pour éviter des réveils mutuels sans fin. Tous passent par les mêmes protections que `/api/threads/{id}/message`. Désactivé sauf demande explicite. `CCDB_NOTIFY_PARENT_DEFAULT=1` active la fonction pour chaque lancement indiquant un parent sans spécifier `false`.

**Mode parent (plusieurs agents par défaut)** — Un fil en mode parent assume spontanément la coordination. Il répartit les travaux importants entre des fils enfants créés avec son `parent_thread_id`, garde les petites tâches (recherche, modification d’un fichier, travail de quelques minutes), suit l’avancement, la CI et les échecs de chaque enfant, puis présente un seul rapport dans le fil. L’utilisateur parle uniquement au parent. Dans la console, choisissez par conversation « 👪 Parent mode » (activé, désactivé ou réglage par défaut). Réglez la valeur par défaut du déploiement et le plafond dans la navigation sous « 👪 Parent mode default ». Une section « Parent mode » est ajoutée aux instructions du fil. Les créations utilisent `notify_parent: true` par défaut (un `false` explicite reste prioritaire). `/api/spawn` répond `429` quand le parent a déjà `max_children` enfants inachevés. Un enfant est considéré comme terminé dès qu’il est candidat à la clôture, terminé ou fermé par un humain. Les enfants n’héritent jamais de la valeur par défaut. Ils restent exécutants et reçoivent la consigne de ne pas créer leurs propres enfants. L’arbre reste donc limité à un niveau sauf activation explicite sur un enfant. Le mode reste désactivé jusqu’à son activation par l’opérateur. `CCDB_PARENT_MODE_DEFAULT=1` définit la valeur initiale et `CCDB_PARENT_MODE_MAX_CHILDREN` le plafond initial (5 par défaut, de 1 à 50). Les valeurs enregistrées dans la console priment sur les deux. Une [session sur les objectifs](../goals.md#prendre-le-temps-de-réfléchir-à-vos-objectifs) ignore le mode parent, et `/api/spawn` répond `409` lorsqu’elle est désignée comme parent. L’API de la console expose `GET/POST /console/api/defaults/parent-mode` (`{"enabled", "max_children"}`) et `GET/POST /console/api/items/{id}/parent-mode` (`{"mode": "on"|"off"|"default"}`).

**Une carte pour une même question dans toute la famille** — Quand plusieurs enfants posent la même question à l’utilisateur, le parent peut la résoudre avec une seule carte. Il liste les cartes ouvertes de la famille (`GET /api/threads/{id}/decisions?family=1`), envoie sa propre carte et y rattache celles des enfants avec `POST /api/threads/{id}/decisions/{key}/covers` `{"request_ids": [...]}`. Seules les cartes de ses descendants directs ou indirects sont admissibles. Toute autre carte entraîne le refus de l’appel entier. Les cartes regroupées se ferment (`close_reason` `bundled:<card id>`) et quittent tous les panneaux. Quand l’utilisateur répond à la carte du parent dans la console ou via le secrétariat, chaque enfant concerné reçoit la même réponse, identifiée comme issue d’une carte groupée. Si le parent réécrit sa carte sous la même clé, les rattachements sont conservés. Le mode parent indique à l’agent quand utiliser cette possibilité.

Les sous-processus Claude reçoivent `DISCORD_THREAD_ID` comme variable d’environnement. Une session en cours peut ainsi lancer des sessions enfants pour paralléliser le travail.

**Sessions de coordination (compétence fournie)** — Les interfaces précédentes fournissent les mécanismes. [`skills/relay-thread-manager`](../../../skills/relay-thread-manager/SKILL.md) enseigne à l’agent quand déléguer, comment écrire une mission autonome, suivre les exécutants grâce aux liens de filiation dans `/api/sessions`, transmettre des compléments en respectant les limites de sauts et de débit, vérifier les rapports avec la PR ou le commit réel, solliciter un humain et clôturer l’arbre avec `✅`. Ce simple fichier `curl` fonctionne de la même manière pour Claude Code et Codex. Installez-le en copiant le répertoire ou en créant un lien symbolique dans le dossier des compétences de l’agent.

```bash
ln -s "$PWD/skills/relay-thread-manager" ~/.claude/skills/relay-thread-manager   # Claude Code
ln -s "$PWD/skills/relay-thread-manager" ~/.codex/skills/relay-thread-manager    # Codex
```

Demandez ensuite dans un fil « répartis ce travail entre trois fils exécutants et fais-moi un rapport ».

Lorsque le travail semble terminé, l’agent indique à l’utilisateur que le fil peut être clôturé et appelle `POST /api/threads/{thread_id}/candidate` (l’ancien `/done` fait de même). Le titre reçoit le préfixe **🏁** de candidature à la clôture. Il s’agit d’une proposition. Par défaut, un fil n’est clos que lorsqu’un humain le termine (✅, Done dans la console) ou demande à la console de [laisser l’IA vérifier et terminer](../../console.md#letting-the-ai-check-and-complete) ceux qui sont achevés. Le marqueur seul ne fait donc jamais disparaître de la liste une demande inachevée. Toute nouvelle réponse humaine retire automatiquement le marqueur. `CCDB_CANDIDATE_THREAD_MARKER` modifie `🏁` (une valeur vide désactive le marqueur et la consigne). `CCDB_DONE_THREAD_MARKER` modifie le `✅` de l’utilisateur.

En option, une candidature assortie de preuves (livrables, vérifications, périmètre) peut se clôturer automatiquement après vérification par ccdb de l’absence d’attente, de demande de décision ou d’enfant inachevé. Le temps écoulé seul ne suffit jamais et les envois, publications ou paiements sont exclus. Si le Workspace utilise Git, la [vérification du Vault](../../vault-guard.md) peut aussi empêcher la clôture d’une candidature. Si un tour laisse de nouvelles notes non enregistrées ou non livrées, le même agent reçoit une seule relance automatique pour terminer leur enregistrement. La conversation n’affiche aucun avertissement Git et la candidature reste ouverte jusqu’à l’intégration des notes. La clôture automatique est désactivée par défaut. Voir [Clôture automatique sur preuves](../../auto-complete.md).

Aucun tour ne laisse un fil sans prochaine étape. Si un tour se termine sans carte, sans candidature à la clôture et sans rien qui relance le fil, le relais demande une fois à l’agent quelle est la suite, puis, si cela ne suffit pas, vous envoie une carte. Il ne clôt jamais le fil de lui-même. Cette fonction est activée par défaut et `CCDB_SETTLE_TURNS=0` la désactive. Voir [Comment un tour se termine](../../turn-endings.md).

Le titre d’un fil dans lequel une tâche planifiée doit publier plus tard (suivi enregistré avec `thread_id` ou `ScheduleWakeup`) porte **⏰** pendant l’attente. Un fil qui reprendra seul ne paraît plus abandonné. À chaque cycle, le planificateur synchronise le marqueur avec la table des tâches. Il disparaît au déclenchement d’une tâche ponctuelle ou à la désactivation ou suppression de la tâche, suit `✅` si les deux s’appliquent et survit au renommage automatique. Les fils avec une attente active (`POST /api/waits`) portent le même **⏰** jusqu’à sa fin ou son annulation. `CCDB_SCHEDULED_THREAD_MARKER` modifie `⏰` (vide pour désactiver).

À la fin d’un tour, le même emplacement que `✅` indique qui doit agir. **❓** signale qu’une réponse est attendue (AskUserQuestion ouvert ou appel à `POST /api/threads/{thread_id}/waiting` pour obtenir votre décision) et **⚠️** une erreur. Un seul marqueur de résultat (`✅` / `❓` / `👀` / `📋` / `⚠️`) apparaît à la fois, toujours devant `⏰`. Votre réponse suivante l’efface. Les tours que vous n’avez pas lancés, comme le résultat d’une attente, [le conservent sauf si quelque chose a changé](../../turn-endings.md#turns-nobody-started). Les états variables à chaque message, comme « en cours », restent sur les réactions emoji. Discord autorise deux renommages par fil en dix minutes, donc le titre indique seulement les états qui durent au-delà d’un tour. Une fois cette limite atteinte, le service répond en quelques secondes avec `202 {"status": "queued"}` et le renommage se fait automatiquement dès que possible. Les demandes intermédiaires sont regroupées pour appliquer uniquement le dernier état. `CCDB_WAITING_THREAD_MARKER` et `CCDB_ERROR_THREAD_MARKER` modifient `❓` et `⚠️` (vide pour désactiver).

Les actions attendues sont distinguées pour que la liste des salons serve aussi de liste de tâches. **❓** indique qu’une réponse suffit (question, choix, feu vert ou refus), **👀** un livrable à examiner (`POST /api/threads/{thread_id}/review`) et **📋** une tâche que vous seul pouvez effectuer hors discussion, comme une manipulation dans une interface, une connexion ou MFA, une approbation ou un paiement (`POST /api/threads/{thread_id}/action`). L’agent choisit un marqueur en fin de tour. Tous partagent l’unique emplacement de résultat avec `✅` / `⚠️`. `CCDB_REVIEW_THREAD_MARKER` et `CCDB_ACTION_THREAD_MARKER` modifient `👀` et `📋` (vide pour désactiver).

### Ingestion externe authentifiée et récupération du résultat (`/api/ingest`)

`POST /api/ingest` permet un **lancement authentifié avec pièces jointes** depuis des clients externes non fiables (extensions de navigateur, raccourcis mobiles, webhooks). Contrairement à `/api/spawn` (local et de confiance), il exige un `ingest_token` dédié (définissez `CCDB_INGEST_TOKEN` indépendamment de `api_secret`) et accepte des pièces jointes en base64 écrites dans `{working_dir}/ingest/{thread_id}/` pour que la session créée puisse les lire. Un véritable fil Discord rend toute l’interaction observable.

**Entra ID comme alternative au jeton partagé.** Définissez `CCDB_INGEST_ENTRA_TENANT_ID`, `CCDB_INGEST_ENTRA_CLIENT_ID` et `CCDB_INGEST_ENTRA_ALLOWED_OIDS` pour que les mêmes routes (`/api/ingest*`, `/api/teams/sync/*`) acceptent aussi `Authorization: Bearer <Entra ID v2 access token>`. Le jeton est vérifié avec les clés de signature du locataire (RS256 uniquement). `iss`/`tid` doivent correspondre au locataire, `aud` à l’application (identifiant client ou `api://<client ID>`), `scp` doit contenir `CCDB_INGEST_ENTRA_SCOPE` (par défaut `access_as_user`) et `oid` doit figurer sur la liste autorisée. Même valide, un jeton d’un autre membre du locataire est refusé. Le jeton statique continue de fonctionner en parallèle. Exposez une portée `access_as_user` dans l’inscription de l’application et demandez `api://<client ID>/access_as_user` depuis le client.

La session est **interactive** dans un véritable fil Discord où vous pouvez continuer à répondre. Vous pouvez aussi récupérer la réponse finale par programme. Lorsque la récupération est configurée (raccordement automatique via `setup_bridge()`), la réponse inclut un `result_id` et `GET /api/ingest/{result_id}` permet d’interroger la réponse finale. Lorsqu’une ingestion Discord crée un fil, cette même réponse est jointe sous le nom `ccdb-answer.md` (contenu de référence) et en texte brut sous le nom `ccdb-answer.txt`, identique à l’octet près, pour les clients dont l’aperçu Markdown perd les sauts de ligne. Les exécutions de la console sans interface ne créent aucun fil Discord et ne renvoient le résultat que par interrogation de `result_id`. Le circuit complet consiste à publier un fil et ses pièces jointes, attendre, lire le fichier de référence ou interroger le résultat, puis le réinscrire dans votre système (par exemple un fil Teams). Discord conserve l’historique.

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

**Étiquetez vos créations (`tags`).** Ajoutez `"tags": ["monthly-report"]` pour afficher ces étiquettes sur le tableau d’Ebi AI Console. Une vue enregistrée comme `tag:monthly-report` liste alors exactement les fils créés par votre intégration. Chaque étiquette est un mot (lettres, chiffres, `. _ : / -`) converti en minuscules. Maximum 20 étiquettes. Une étiquette incorrecte produit `400` avant tout lancement. Les demandes de brouillon de réponse de Teams Channel Exporter reçoivent automatiquement `teams-exporter`. Voir [docs/console.md](../../console.md#saved-views-and-the-filter-language).

Cette interface est facultative. Sans `ingest_token` configuré, `POST` répond `503`. Si la récupération des résultats est indisponible, `POST` omet simplement `result_id` et `GET /api/ingest/{id}` renvoie `503`. Le reste du lancement est inchangé. Le stockage des résultats **ne conserve ni le corps de la requête ni les pièces jointes**, seulement l’état, le texte final et l’identifiant du fil. Il est limité à 200 lignes.

#### Les brouillons de réponse Teams démarrent en P0

Une demande de Teams Channel Exporter, reconnue à son enveloppe fixe (voir `claude_discord/teams_exporter.py`), correspond à une réponse attendue par quelqu’un dans Teams. Dès la création, le fil apparaît en **P0** sur le tableau de la console. Cette priorité est enregistrée sur l’élément lui-même pour que le tri la respecte et que vous puissiez l’abaisser. Aucun modèle ne classe ce fil comme terminé. Sans console, cette opération reste sans effet.

#### Décompression des archives ZIP à l’arrivée

Pour respecter les limites de 20 pièces jointes et 50 Mo par requête, un client peut grouper tous les fichiers d’un fil dans un seul `.zip`. ccdb extrait le contenu dans un répertoire voisin `<name>_files/` et transmet les chemins des fichiers à la session à la place de l’archive. Les instructions ne contiennent ainsi que les chemins et la session lit ce dont elle a besoin. L’extraction est limitée à 5 000 entrées et 200 Mo décompressés. Toute entrée qui sortirait du répertoire est ignorée.

L’archive est remplacée **uniquement** si l’extraction a produit des fichiers. `zipfile.is_zipfile()` recherche un enregistrement de fin de répertoire central près de la *fin* du fichier sans exiger qu’il *commence* comme une archive. Un gros binaire opaque (journal Windows `.evtx`, image mémoire ou capture réseau) peut donc passer par hasard pour une archive vide. Un tel fichier et un véritable ZIP vide sont conservés tels quels pour éviter leur disparition lors d’une extraction vide. Une archive refusée ou mal formée reste elle aussi intacte. Rien n’est perdu à l’arrivée.

#### Vérification de la livraison des pièces jointes (`attachments_manifest`)

Auparavant, une pièce jointe perdue côté client passait inaperçue. ccdb enregistrait ce qu’il recevait et renvoyait un nombre invérifiable. Une session répondait donc comme si elle possédait un fichier jamais reçu. Envoyez un **manifeste** pour que ccdb vérifie la livraison. Chaque pièce trouvée en amont a sa propre entrée et `status` indique si ses octets figurent dans cette requête.

```bash
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "Draft a reply",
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
| `embedded` (par défaut) | Les octets figurent dans cette requête et ccdb attend un fichier correspondant |
| `linked` | Seule une URL a été obtenue (autorisation d’hôte manquante, authentification requise, etc.) |
| `skipped` | Omission volontaire (taille maximale, filtrage) |
| `failed` | Échec de capture ou de téléchargement |

ccdb associe chaque entrée `embedded` à un fichier livré en comparant **d’abord le SHA-256**, puis le nom exact, puis le préfixe d’index de type `4_image.png` ajouté par un outil de regroupement en cas de collision de noms, enfin la taille. Chaque fichier sert au plus une fois. Deux pièces jointes nommées `image.png` ne peuvent donc pas toutes deux correspondre à l’unique fichier arrivé. Quatre signaux indiquent les éléments non retrouvés. Un bloc ⚠️ **en tête des instructions de session** nomme les fichiers manquants et interdit d’inventer leur contenu, avec une alerte supplémentaire pour une perte sur le dernier message. Un registre `ATTACHMENTS-REPORT.md` est écrit à côté des fichiers. La réponse ci-dessus fournit le verdict `attachments` et le journal contient un `WARNING`. Fournir `message` regroupe aussi les chemins dans les instructions par message source et désigne le groupe le plus récent comme prioritaire à la lecture.

Définissez `CCDB_INGEST_REQUIRE_COMPLETE=1` (ou `ingest_require_complete=True`) pour **refuser** une ingestion incomplète avec `409` et éviter de démarrer une session sur des éléments partiels. Cela convient quand les pièces jointes *constituent* la demande. Si vous omettez tout le manifeste, le comportement reste inchangé. L’ingestion est signalée comme `verified: false`, jamais comme vérifiée complète.

#### Résumés évolutifs par fil pour les longues ingestions (`/api/ingest/summary`)

Un client qui répond pendant des mois dans le même fil **source** (notamment l’extension Teams du navigateur) devrait normalement réexporter tout l’historique à chaque exécution. Avec le principe « un fil par session », ccdb crée pour chaque ingestion un *nouveau* fil Discord et une nouvelle session Claude sans mémoire du fil source. Activez un **résumé évolutif** compact indexé par un `summary_key` stable fourni par le client, par exemple l’identifiant du message racine du fil source. Le résumé est conservé dans la nouvelle table `thread_summaries`. Le client peut alors envoyer uniquement les **différences** tout en donnant à la session l’ensemble du contexte historique.

1. Avant l’export, le client appelle `GET /api/ingest/summary?key=…` (externe, jeton d’ingestion requis) pour lire les valeurs enregistrées `summary` et `marker`, puis limite l’export aux messages postérieurs à `marker`.
2. `POST /api/ingest` accepte `summary_key` et `latest_marker`. ccdb injecte le résumé enregistré comme contexte dans les instructions et demande à la session d’en enregistrer une version à jour.
3. La session appelle `POST /api/ingest/summary` (service de contrôle interne sur localhost, même modèle de confiance que `/api/tasks`) avec son `result_id` et le nouveau `summary`. ccdb retrouve la clé et avance le `marker` **à partir de la ligne d’ingestion**. La position de lecture avance uniquement lorsqu’un résumé est enregistré. Après un échec, la même différence est réexportée sans sauter de messages.

`DELETE /api/ingest/summary?key=…` force une nouvelle synthèse intégrale. Le marqueur est opaque pour ccdb et jamais manipulé par la session, ce qui évite toute dérive. Rétrocompatibilité totale et aucune configuration nécessaire. Omettre `summary_key` conserve exactement l’ancien fonctionnement. Seule la route `GET` en lecture est exposée sur le port externe. L’écriture reste limitée à localhost. La table `ingest_results` reçoit les colonnes `summary_key` et `pending_marker` avec migration automatique des bases existantes.

#### Copie d’un fil source en fichiers bruts (`/api/teams/sync`)

Le résumé évolutif conserve une *synthèse* du fil source. Pour garder la **conversation brute** sur disque, permettre à une session de lire les propos réels et vérifier une réponse à partir de ceux-ci, utilisez les deux opérations de synchronisation. Elles stockent un fichier par message et n’exigent du client **aucun état de synchronisation**.

1. `POST /api/teams/sync/plan` — Le client envoie l’identifiant et l’empreinte du contenu de chaque message visible. Sans corps de message, un fil de 1 000 réponses représente quelques dizaines de Ko. ccdb répond avec `want_messages` / `want_attachments` pour les éléments manquants ou d’empreinte différente et `newest_have_mid` pour que le client puisse arrêter le défilement plus tôt.
2. `POST /api/teams/sync/push` — Le client téléverse exactement ce sous-ensemble avec les octets des pièces jointes en base64.

Une empreinte *modifiée* et un identifiant *inédit* relèvent de la même comparaison. Les **modifications** en amont sont donc suivies sans fonction supplémentaire. La version remplacée est conservée sous `_history/` sans écrasement.

Seules les empreintes de même format sont comparées. Quand un client change de formule (`fnv1a:` → `fnv1a2:`), la clé du message enregistré est actualisée sur place sans écriture dans `_history/`. Une mise à niveau du client ne ressemble donc pas à des milliers de modifications. Teams charge les images à la demande. Une pièce déjà sur disque conserve son lien `📎` même si un envoi ultérieur ne la déclare plus. Un nom de pièce déclaré deux fois ne s’affiche qu’une fois.

```
{title}--{root_mid}/
  thread.json      identity, coverage, unresolved attachment gaps
  chain.jsonl      append-only order + revision journal
  README.md        how a session should read this folder
  messages/{mid}.md          one message, YAML frontmatter (author, timestamp, prev, hash, edited, deleted)
  messages/{mid}/…           that message's attachments
  _history/{mid}.{hash}.md   superseded versions
```

`next` n’est volontairement **pas** enregistré, car il faudrait réécrire un fichier existant à chaque réponse. L’ordre est conservé dans `chain.jsonl`. Comme l’identifiant du message source exprime le temps Unix en millisecondes, les noms de fichiers se classent naturellement dans l’ordre chronologique.

#### Renvoyer la réponse au fil source (`/api/teams/reply/status`)

En envoyant `reply_target: {"thread": …}` avec `POST /api/ingest`, le client associe l’exécution à ce fil. ccdb enregistre comme référence le dernier message stocké et demande à la session d’écrire le corps de la réponse en texte brut dans `reply-drafts/{result_id}.txt` sous le dossier du fil, y compris lors des tours suivants.

`POST /api/teams/reply/status` accepte le même corps que `/plan` avec le texte de chaque message et répond à partir de la dernière exécution associée. Le client ne conserve aucun état. Il suffit donc de le rouvrir sur un fil pour obtenir la réponse correspondante.

| État | Signification |
|---|---|
| `none` | Aucune exécution liée à ce fil |
| `generating` | Tour en cours ou exécution tout juste commencée |
| `ready` | Le corps enregistré est à jour |
| `unverified` | Aucun fichier de réponse. `draft` contient donc le dernier message de la session. Affichez-le avant copie car il peut s’agir d’un compte rendu de travail |
| `stale` | Un message est plus récent que la référence ou un message antérieur a été modifié. `changes` les énumère et `draft` est toujours renvoyé |
| `posted` | Le fil contient le corps de la réponse, à de légères retouches près, sans message ultérieur |
| `failed` | L’exécution s’est terminée sans corps de réponse. `reason` en indique la raison |

Un échec de liaison n’arrête jamais la session. La réponse de `/api/ingest` le signale sous `reply_link`.

Une fois la réponse publiée par la personne, `POST /api/teams/reply/done` (même corps, même jeton) clôt tous les fils créés par ccdb pour ce fil Teams comme le bouton Done de la console. Seuls ces fils peuvent être clôturés, jamais un identifiant arbitraire. Si un tour est encore actif dans l’un d’eux, la demande est refusée avec 409 et aucun fil n’est fermé. Sans fil associé, la réponse est 404. `/status` annonce la route sous `capabilities.reply_done` pour permettre au client de masquer le bouton sur un ancien serveur.

Si le fil source évolue pendant la rédaction, `POST /api/teams/reply/stop` (même corps, même jeton) arrête le tour actif de chaque fil créé pour ce fil Teams, comme le bouton Stop de la console. Le client synchronise ensuite le fil et demande une nouvelle réponse normalement. L’absence d’exécution active est admise (`stopped: []`), ce qui permet une régénération immédiate. Réponse 404 si aucun fil n’a jamais été créé pour cette conversation. Route annoncée sous `capabilities.reply_stop`.

Le répertoire est l’unique référence. `plan` répond en le lisant. Si vous supprimez un fichier de message, la prochaine synchronisation le récupère. Un envoi interrompu se termine au suivant. Un second clic ne change rien. Une pièce impossible à stocker n’est **jamais** déclarée livrée. Elle apparaît dans `thread.json`, dans le `README.md` du dossier, dans la réponse à l’envoi et dans `want_attachments` jusqu’à réception effective de ses octets.

Les fils sont classés par entreprise selon `{root}/{company}/{title}--{root_mid}/`. Le client peut envoyer `thread.org`, mais `orgs.json` à la racine de synchronisation fait autorité. Cette correspondance `team GUID → company` modifiable à la main prime sur le client, ce qui pérennise les corrections. Pour une équipe inconnue, la première étiquette envoyée par un client est retenue. Sans étiquette, le classement d’un nouveau fil suit les indices du coffre. Il rejoint l’entreprise contenant un autre fil de la même équipe. Pour les discussions dont l’équipe déduite change à chaque fois, il rejoint l’unique entreprise où apparaissent ses participants. Les personnes présentes dans plusieurs entreprises, comme l’opérateur, ne comptent pas. Cette déduction exige au moins deux entreprises sur disque. L’entreprise déduite est enregistrée dans `orgs.json` comme une saisie manuelle. En cas d’ambiguïté, le fil reste à la racine. L’entreprise est une étiquette indépendante de l’identité (`{team}/{root_mid}`). Le reclassement ne provoque donc aucun nouvel envoi. Un fil déplacé manuellement dans un dossier d’entreprise reste synchronisé. C’est ainsi que l’on migre un coffre existant sans hiérarchie.

Les fils résident par défaut sous `{working_dir}/teams` à côté de l’arborescence `ingest/`. Définissez `CCDB_TEAMS_VAULT_ROOT` (ou `teams_vault_root=`) pour les placer ailleurs, par exemple dans un coffre de notes que vous consultez déjà dans un éditeur. Les deux routes utilisent le même jeton Bearer d’ingestion que `/api/ingest`, sont accessibles sur le port externe et ne lancent aucune session.

### Mesurer votre propre attention (`/attention`)

Le temps des agents coûte peu. Celui de l’opérateur se raréfie à force de lire, décider et donner des consignes. Le relais enregistre les métadonnées, jamais le texte, de chaque message humain reçu par une session Discord ou Teams. Il estime les minutes d’attention humaine par jour et par fil. Des messages espacés de dix minutes au maximum forment une séquence. Sa durée est majorée de deux minutes de préparation puis répartie entre les fils au prorata des caractères écrits. Chaque pièce jointe compte pour 50 caractères.

```bash
/attention                                   # ephemeral: today, last 7 days, top threads
curl "$CCDB_API_URL/api/attention?group_by=thread&from=2026-09-28&to=2026-10-04"
ccdb attention-backfill --guild <id> --since 2026-09-01   # seed history (owner only)
```

Activé par défaut (`CCDB_ATTENTION_ENABLED=false` arrête l’enregistrement). Chaque chiffre est présenté comme une estimation avec ses paramètres. Voir [docs/attention.md](../../attention.md).

### Ebi AI Console — trier le travail des agents sur ordinateur ou téléphone

Cet écran de tri repose sur une API avec son propre port d’écoute authentifié. La vue **Focus** par défaut répond à « Que dois-je faire maintenant ? ». Un modèle rapide (le moins cher du moteur choisi avec `/backend`, en un appel sans outils) lit chaque fil ouvert ayant évolué. Il complète les champs laissés vides, notamment la priorité, l’échéance mentionnée, la prochaine étape, la possibilité d’agir immédiatement ou la nécessité d’attendre et les contraintes de lieu ou d’appareil (📍 domicile, bureau, PC professionnel). Seul le travail possible ici et maintenant arrive en tête. Toute valeur saisie par une personne prime et reste épinglée (`CCDB_CONSOLE_TRIAGE=0` désactive le tri). Le même appel évalue le potentiel de la conversation pour une vidéo sur votre chaîne. Si le sujet convient, il ajoute l’étiquette `video-idea` (**🎬 Video ideas** sous ＃ Tags), un titre provisoire et des points à aborder visibles sous chaque ligne à l’ouverture de l’étiquette. Les éléments confidentiels sont exclus et une étiquette retirée ne revient jamais ([détails](../../console.md#video-ideas)). Chaque fil est aussi classé selon qui doit agir, avec les vues **Inbox** (❓ / 👀 / 📋 / ⚠️, à vous de jouer), **Running / waiting** (en cours, en file d’attente ou en attente de reprise automatique), **To do**, **Idle**, **Tree** par projet ou parent, **Snoozed** et **Done**. La vue **Recent** classe tous les éléments, même terminés, par dernière activité. Les priorités P0 à P3, échéances et reports sont disponibles. Chaque fil indique le remplissage de sa fenêtre de contexte après le dernier tour (🧠 45 %, orange dès 70 %, rouge dès 90 %) pour anticiper le compactage. Répondez, marquez le travail terminé ou saisissez une tâche. Par défaut, la saisie rapide la confie immédiatement à un agent. Une case mémorisée par navigateur permet de conserver une simple note. La conversation appartient à la console, sans fil de messagerie. Le même exécuteur assure la session, la base des sessions garde la transcription et les réponses reprennent la session existante. L’état est déduit des données déjà connues de ccdb (marqueurs de résultat, tours actifs, file des places, filiation), sans travail supplémentaire des agents. Seuls la priorité, l’échéance, le report, le projet et le parent sont dans une nouvelle table `work_items`. Les fils s’affichent en Markdown. Le bouton « ⚙ Activity » révèle l’activité du relais (appels d’outils, lignes d’état, consignes automatiques). Les colonnes sont redimensionnables. Une nouvelle tâche pour vous émet un son et peut déclencher une notification de bureau. Les images et fichiers texte (Markdown, HTML isolé conservant son CSS sans exécuter de script ni charger de ressources, CSV, JSON, journaux, code) se prévisualisent sur place sans téléchargement. Collez, déposez ou sélectionnez tout fichier dans une réponse ou une nouvelle tâche. La zone de réponse complète les commandes slash et les compétences (avec un véritable `/compact` pour les conversations Codex). La navigation affiche les sessions actives et la limite, réglable immédiatement avec − / + et conservée après redémarrage. Chaque fil propose en un clic ⏸ Pause, ■ Stop et ▶ Resume ou ⏫ First / ⏬ Later en attente d’une place. Le sélecteur au-dessus de la réponse change le moteur, le modèle et l’effort pour le prochain tour. Le même sélecteur dans la navigation fixe les valeurs initiales des nouvelles conversations. La console se pilote au clavier sur ordinateur et s’installe sur l’écran d’accueil du téléphone.

Pour lire une liste sans que son ordre change entre-temps, choisissez **Pause list updates** en haut du menu. Un avis signale les changements en attente, et la conversation ouverte continue de recevoir les messages. Ce réglage s’applique à un seul onglet jusqu’à la reprise des mises à jour ou au rechargement de la page. Voir [Suspendre les mises à jour de la liste](../../console.md#pause-list-updates).

Pour afficher une liste de travail en colonnes par statut, section, projet ou objectif, activez **🧪 Development preview → Kanban**. Les colonnes par section présentent côte à côte les listes de travail de la barre latérale. Depuis sa carte, marquez un travail comme terminé ou reportez-le à demain 9:00, ou sélectionnez une colonne entière pour tout terminer en une fois. L’option est désactivée par défaut et faire glisser une carte ne change rien. Voir [Disposition Kanban](../../console.md#kanban-layout-development-preview).

Pour donner à la liste plus de place sur l’écran du téléphone, activez **🧪 Development preview → 📱 Compact phone header**. L’utilisation de l’IA, la recherche de messages et le filtre deviennent des icônes sur une seule ligne d’en-tête, et la zone de saisie rapide n’affiche qu’une ligne tant qu’on ne la touche pas. L’option est désactivée par défaut et l’affichage sur grand écran ne change pas. Voir [En-tête compact pour téléphone](../../console.md#compact-phone-header-development-preview).

Pour essayer une palette sombre neutre avec des angles Fluent et une sélection plus visible, activez **🧪 Development preview → Fluent 2 appearance**. La disposition reste la même. L’option est désactivée par défaut et s’applique à toutes les personnes qui utilisent le serveur. Voir [Apparence Fluent 2](../../console.md#fluent-2-appearance-development-preview).

Pour basculer la Console entre le japonais et l’anglais, utilisez le sélecteur **JA | EN** à côté du nom, en haut du menu. Le navigateur mémorise ce choix.

Pour poser une question courte sans démarrer de fil, activez **🧪 Development preview → Ask AI**, puis appuyez sur **Alt+Q** ou sur le bouton **Ask AI**. Claude, Codex, pi ou agy répond dans une petite fenêtre. Rien n’est enregistré, sauf si vous choisissez **Continue in a thread**. L’option est désactivée par défaut. Voir [Ask AI](../../console.md#ask-ai-a-short-question-without-a-thread-development-preview).

Pour modifier des fichiers `.drawio` dans la Console, définissez `CONSOLE_DRAWIO_ORIGIN` sur un éditeur draw.io que vous hébergez et activez **🧪 Development preview → draw.io diagrams**. L’enregistrement vérifie que personne d’autre n’a modifié le fichier, et vous pouvez demander à l’IA du fil de changer une seule forme ou tout le diagramme. L’option est désactivée par défaut. Voir [Modifier des diagrammes draw.io dans la Console](../../drawio.md).

Pour traiter les fils à l’arrêt et les candidats à la clôture sans les ouvrir un par un, appuyez sur **🤖 Let the AI check and complete**. L’IA lit comment chaque fil s’est terminé, termine ceux où il ne reste rien à faire et indique ce qui reste dans les autres, avec la prochaine étape. Un travail en cours ou en attente et une décision en suspens gardent un fil ouvert, et **Reopen** annule une clôture. Voir [Laisser l’IA vérifier et terminer](../../console.md#letting-the-ai-check-and-complete).

#### Objectifs : vérifier que le travail quotidien sert l’essentiel

**🧭 Goals** permet de vérifier si le travail quotidien sert ce que vous voulez sur plusieurs mois ou années. La Console seule enregistre les objectifs, prépare des plans avec l’IA et associe les conversations. Une note des objectifs facultative ajoute une arborescence des objectifs et des examens par l’IA. Pour repenser les objectifs eux-mêmes, choisissez **🧭 Take time with your goals** : une [conversation au calme](../goals.md#prendre-le-temps-de-réfléchir-à-vos-objectifs) avec pour consigne de ne lancer aucun autre travail. Voir [Objectifs](../goals.md).

![Objectifs de la Console avec Talk to AI et Plan with AI](../../images/guide/en/goals-console.png)

Sous **🗓 Schedules → Standard jobs**, lancez la **Goal consistency check** une fois ou chaque jour, et lancez, suspendez ou relancez les tâches qu’un opérateur a [enregistrées](../../routines.md). Voir [Planifications intégrées](automation.md#planifications-intégrées-dans-la-console).

#### Publier sur les réseaux sociaux depuis la saisie rapide

La saisie rapide permet aussi de [publier sur les réseaux sociaux](../../console.md#post-to-social-networks).
Le serveur de la Console mémorise les destinations et, pour chacune, les langues (une seule, ou deux dans une même publication dans l’ordre choisi) ainsi que vos propres consignes. Chaque appareil part des derniers choix enregistrés, partagés par toutes les personnes qui se connectent à cette Console. Vous autorisez chaque publication séparément au moment d’envoyer la demande.
Ouvrez **⚙️ Social destinations** dans le menu ou la roue dentée à côté de **Post to social networks**. ✏️ ajoute une consigne pour un réseau.

![Social destinations : LinkedIn publie en anglais puis en japonais avec sa propre consigne](../../images/guide/en/social-destinations.png)

#### À propos de cette Console

**ℹ️ About this Console** dans le menu affiche la version en cours d’exécution, avec des liens vers le dépôt, les notes de version, le guide et le formulaire de ticket. Il présente aussi l’extension facultative Ebi Workspace et l’auteur.

![About this Console : version 6.0.0 et liens](../../images/guide/en/about.png)

Si la Console vous semble lente, choisissez-y **⏱ Load times**. Cette vue indique le temps d’ouverture de la Console au cours des 7 derniers jours et les routes d’API les plus lentes sur le serveur. Les mesures restent sur votre relais et ne contiennent que des nombres et des noms issus de listes fixes, comme des modèles de routes, jamais de titres, d’identifiants ni de contenu. Voir [Le temps d’ouverture de la Console](../../console.md#how-long-the-console-takes).

#### Lire une note sans quitter la Console

Avec un Workspace configuré, `#note/<vault path>` ou **📝 Find a note** ouvre n’importe quelle note du coffre, affichée avec ses liens. **Ask AI** ouvre une conversation à côté d’elle : la note est réaffichée à mesure que l’IA la met à jour, avec les parties modifiées marquées, et vous pouvez la modifier à la main à tout moment. Les tâches d’objectifs de l’accueil de Secretary ouvrent leur note de cette façon. Avec l’extension Ebi Workspace, chaque tâche sous **🗂️ From Ebi Workspace** dans Focus dispose d’un bouton **📝 Note** qui ouvre la note source avec la ligne de la tâche marquée, et **🤖 Tell the AI** permet d’indiquer en une ligne ce que la tâche doit devenir (« ce n’est pas à moi de le faire, retire-la de ma liste »), avec des fichiers si nécessaire : l’IA met à jour les notes ou vous pose une question en retour, et sa réponse s’affiche au-dessus de la liste.

![La visionneuse de notes affichant une note des objectifs](../../images/guide/en/note-viewer.png)

Le bouton 📄 près de la réponse préremplit une demande de synthèse du fil en une page HTML à joindre. Comme 🌃, il n’envoie rien. Sur les écrans d’une largeur de 700 px ou moins, il se place avec 📎, 🌃 et **Send** dans un bloc 2×2 à droite de la zone de saisie ; il n’est masqué que si un tel écran a aussi une hauteur de 500 px ou moins, comme un petit téléphone en mode paysage. `CCDB_HTML_BRIEF_TEMPLATE_FILE` remplace le texte intégré et `{{project}}` y prend la valeur du projet Ebi Workspace du fil.

Les conversations parentes affichent un panneau repliable **Delegated work** indiquant l’état des enfants et petits-enfants, les derniers rapports et les nombres de tâches actives, à examiner et terminées. Ouvrez un enfant pour l’inspecter. Utilisez **Back to parent** pour le parent direct ou **Main conversation** pour la racine. Adressez normalement demandes et décisions au parent. La possibilité de répondre aux enfants reste masquée jusqu’au choix de **Reply directly to this child**. Voir le [guide de la console](../../console.md#parent-conversations-and-delegated-work).

Les rappels planifiés et les notifications API utilisant la couleur standard de notification apparaissent dans la conversation normale, y compris les cartes livrées avant cette mise à jour. Pas besoin d’activer « ⚙ Activity ». Planifier une notification publie un rappel sans démarrer de tour d’agent. Répondre au rappel démarre l’agent. Voir le [guide de la console](../../console.md#reading-a-thread).

```bash
uv add "claude-code-discord-bridge[console] @ git+https://github.com/ebibibi/ebi-agent-chat-relay.git"
CCDB_CONSOLE_PORT=8100                                     # off unless set; passkey sign-in by default
# Optional extras on top of (or instead of) passkeys:
# CCDB_CONSOLE_ACCESS_TEAM_DOMAIN=myteam.cloudflareaccess.com  # Cloudflare Access JWT…
# CCDB_CONSOLE_ACCESS_AUD=<aud tag>
# CCDB_CONSOLE_ALLOWED_EMAILS=me@example.com               # …plus a required allowlist
# CCDB_CONSOLE_TOKEN=...                                   # a 32+ char bearer token for scripts
```

La console **exige toujours une authentification**. Par défaut, vous utilisez une **clé d’accès** (WebAuthn avec vérification de l’utilisateur obligatoire), authentification multifacteur résistante à l’hameçonnage sans compte tiers. La première clé est enregistrée avec un code de configuration à usage unique que ccdb inscrit dans son journal. Les autres appareils sont ajoutés depuis un appareil connecté. Les sessions sont gérées côté serveur avec des cookies `HttpOnly` et `SameSite=Strict` (seule une empreinte est stockée). Les clés exigent une origine sécurisée (`https://…` ou `http://localhost`, jamais une adresse IP). L’API JSON sous `/console/api` définit le contrat que respecte notamment le client web fourni. Voir [docs/console.md](../../console.md), [ADR-0010](../../adr/0010-add-an-api-first-console-on-its-own-listener.md), [ADR-0011](../../adr/0011-let-the-console-own-its-conversations.md) et [ADR-0012](../../adr/0012-sign-in-to-the-console-with-passkeys-by-default.md).

### Reprise au démarrage

Si le bot redémarre en pleine session, les sessions interrompues des fils Discord et des conversations de la Console reprennent automatiquement dès son retour en ligne. Quatre mécanismes les marquent pour reprise.

- **Automatique lors d’une mise à niveau** — `AutoUpgradeCog` recense toutes les sessions actives juste avant le redémarrage de mise à niveau du paquet et les marque automatiquement.
- **Automatique lors d’un arrêt propre** — `ClaudeChatCog.save_running_turns()` marque toutes les sessions en cours chaque fois que le bot s’arrête proprement (`systemctl stop`, `bot.close()`, SIGTERM, etc.).
- **Automatique après un plantage** — Chaque tour en cours est aussi consigné pendant son exécution. Un tour coupé par SIGKILL ou par un manque de mémoire reprend donc au démarrage suivant. Après deux reprises automatiques consécutives qui se terminent elles aussi par un plantage, ou une interruption de plus de 5 minutes, la conversation est informée de son arrêt et marquée `⚠️` au lieu d’être reprise, et une réponse suffit à la poursuivre. Voir [Fiabilité à l’exécution](../../runtime-reliability.md#turns-cut-off-by-a-crash).
- **Manuel** — Toute session peut appeler directement `POST /api/mark-resume`.

Un tour repris peut répéter une action déjà effectuée par le tour interrompu, comme une publication ou un appel à un autre service. Le prompt de reprise demande à l’agent d’indiquer d’abord où en sont les choses.

<a id="backend-switching--claude--codex--local--ag-ui--pi-on-demand"></a>

### Changement de moteur — Claude / Codex / local / AG-UI / pi à la demande

ccdb propose quatre commandes slash pour changer l’IA qui prendra en charge la prochaine session sans redémarrer le bot.

- `/backend [name] [scope]` — Afficher ou changer le moteur. `name` accepte `claude`, `codex`, `local`, `agui`, `pi` ou `antigravity`. `scope` vaut `thread` (ce fil seulement) ou `global` (valeur par défaut du serveur). Si vous omettez `scope`, la commande déduit la portée. Dans un fil elle s’applique à ce fil, ailleurs elle définit la valeur globale.
- `/model [name] [scope]` — Afficher ou changer le modèle du moteur **actuel**. Chaque moteur mémorise son modèle préféré, même après plusieurs changements de moteur. Laissez le modèle indéfini pour utiliser le choix par défaut de la CLI. Par exemple, Codex utilise `model` dans `~/.codex/config.toml`, ce qui permet à ccdb de suivre le réglage de la console sans figer une version. L’autocomplétion de `name` repose sur une **détection en direct**. ccdb interroge le service des modèles Anthropic avec les identifiants dont dispose déjà la CLI Claude Code pour connaître les modèles accessibles à votre compte. Un modèle publié ce matin apparaît donc dans le menu sans mise à niveau de ccdb. Les alias (`opus`, `sonnet`, etc.) indiquent leur modèle actuel. Hors ligne, sans authentification ou sur Bedrock, Vertex ou Foundry, une courte liste statique prend silencieusement le relais. Définissez `CCDB_MODEL_DISCOVERY=0` pour toujours l’utiliser. Les suggestions Codex sont détectées localement. Sa CLI n’expose aucune liste de modèles. ccdb lit le catalogue déjà récupéré par la CLI (`$CODEX_HOME/models_cache.json`) sans appeler OpenAI. Une nouvelle génération comme `gpt-6-astra` apparaît dès que la CLI Codex l’a vue. Si elle n’a jamais tourné sur cet hôte, une courte liste statique prend le relais. Pour la même raison, ccdb découvre pi de la même façon en lisant les deux catalogues dans `~/.pi/agent` (répertoire modifiable avec `CCDB_PI_HOME`). Le fichier `models-store.json` est téléchargé par pi pour les fournisseurs connus et `models.json` contient vos propres déclarations (service Ollama local, passerelle). Les deux sont fusionnés pour que le menu n’omette pas l’unique modèle utilisable quand seul un fournisseur déclaré manuellement est accessible. Les suggestions pi sont complètement qualifiées (`anthropic/claude-opus-5`, `ollama/gpt-oss:120b`), car la valeur simple de `--model` est un *motif* approximatif. `opus` désigne le premier opus du classement de pi, choix que ccdb doit vous laisser. Vous pouvez toujours saisir un identifiant librement.
- `/effort [level] [scope]` — Afficher ou modifier l’**effort de raisonnement** du moteur actif. Claude accepte `low/medium/high/xhigh/max` et Codex `minimal/low/medium/high/xhigh/max/ultra` (correspondant à `model_reasoning_effort` dans la CLI). Pour Codex, c’est l’*union* des niveaux de tous les modèles. Seuls les anciens GPT-5.x proposent `minimal` et seuls GPT-5.6 et GPT-6 proposent `max`/`ultra`. La CLI Codex refuse les niveaux incompatibles avec le modèle sélectionné et l’erreur est transmise au fil. Laissez le champ vide pour utiliser la valeur par défaut de la CLI.
- `/ollama status|list|ps|show|pull|rm|use` — Gérer l’environnement du moteur `local`. `/backend` et `/model` choisissent le modèle sans indiquer les modèles installés, ceux qui tiennent dans la mémoire disponible et ceux déjà en mémoire. Ce sont les informations essentielles quand les moteurs cloud sont indisponibles. `/ollama` reprend l’API d’Ollama pour ces opérations avec autocomplétion des arguments de modèle. La commande signale les modèles sans capacité `tools` déclarée (Codex agit uniquement par appels d’outils, donc un tel modèle *décrit* la modification sans l’effectuer) et refuse de supprimer le modèle sélectionné. Voir [docs/local-backend.md](../../local-backend.md#managing-the-runtime-ollama).

**Aucune variable d’environnement ne définit le modèle local.** `CCDB_LOCAL_MODEL` a été supprimée car cette seconde référence invisible pouvait contredire le choix affiché dans Discord. Le modèle choisi par `/ollama use` (ou `/model`) est celui qui s’exécute et `/ollama list` le signale par `▶`.

Les quatre commandes enregistrent leurs choix dans SQLite via `SettingsRepository` pour les conserver après redémarrage du bot. Sans argument, elles affichent la valeur globale actuelle et toute exception propre au fil.

**Que devient un fil possédant déjà une session ?** Les identifiants de session ne sont pas compatibles entre CLI. Transmettre un identifiant d’exécution Codex à `claude --resume` ou un UUID Claude à `codex exec resume` échoue au niveau de la CLI. ccdb assure donc un **transfert de conversation à partir des fichiers** lors des changements par fil ou globaux.

1. Il conserve l’ancien identifiant le temps de trouver le JSONL local du moteur (`~/.claude/projects` ou `~/.codex/sessions`).
2. Il extrait une transcription de taille limitée des textes de l’utilisateur et de l’assistant. Il exclut les instructions système et développeur, le raisonnement caché, les appels et résultats d’outils et les données d’images.
3. Il ouvre une session native dans le nouveau moteur et insère la transcription avant le premier nouveau message de l’utilisateur. Le nouvel identifiant remplace ensuite l’ancienne association normalement.

Les suivis planifiés qui publient dans un fil existant (tâches enregistrées avec `thread_id`, `ScheduleWakeup`) appliquent la même vérification. Si le moteur d’origine diffère de celui de l’exécution, le planificateur ouvre une nouvelle session avec la transcription transférée pour éviter de reprendre un identifiant introuvable par la CLI. Une reprise refusée par la CLI n’est jamais réenregistrée dans le fil. Un échec isolé ne peut donc pas fausser l’attribution du moteur pour tous les tours suivants.

Si le JSONL local manque ou est illisible, ccdb démarre prudemment une nouvelle session et journalise le transfert manquant. Les enregistrements antérieurs au suivi du moteur propriétaire conservent l’ancien comportement de reprise car leur moteur d’origine ne peut être identifié de façon fiable.

Des repères visuels rappellent à qui vous parlez.

- Les **sessions Claude** commencent par un encart bleu violet intitulé « 🤖 Claude Code session started ».
- Les **sessions Codex** commencent par un encart bleu vert OpenAI intitulé « 🌀 OpenAI Codex session started ».
- L’encart de fin ajoute une pastille `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` avant les mesures habituelles de durée, coût, jetons et contexte. Si le modèle reste celui par défaut de la CLI, la pastille indique seulement le moteur.

Exemple concret

```text
/backend codex                        # global → codex (next new sessions use codex)
/model gpt-6-astra                    # global → codex uses GPT-6
/effort xhigh                          # global → codex reasons at xhigh effort
                                       # …open a thread, send a message…
/backend claude scope:thread          # this thread only → switch back to claude
/backend agui scope:thread            # this thread only → configured remote AG-UI agent
/model opus scope:thread              # this thread only → claude/opus
/effort max scope:thread              # this thread only → claude reasons at max
                                       # other threads keep the global codex defaults
```

Fonctionnement interne

- `BackendFactory` — Capture au démarrage la configuration statique (chemin de commande par moteur ou URL AG-UI, mode d’autorisation, répertoire, outils autorisés, délai, append-system-prompt, effort, api_port, api_secret) et crée à la demande un nouvel objet `ClaudeRunner`, `CodexRunner` ou `AgUiBackend`. `api_port` est raccordé automatiquement par `setup_bridge` après le démarrage du serveur API REST. Les exécuteurs CLI produits par la fabrique reçoivent donc toujours `CCDB_API_URL` dans l’environnement du sous-processus.
- `BackendSettings` — Fine couche autour de `SettingsRepository` qui détermine le moteur actif selon la priorité **fil > réglage global > environnement** et enregistre les changements des commandes slash.
- Protocole `SessionBackend` — Interface abstraite commune aux deux exécuteurs. Les composants internes (Cogs, encarts, vues, planificateur, déclencheur webhook) acceptent un `SessionBackend` sans dépendre d’une classe concrète d’exécuteur.

**Où chaque moteur s’authentifie-t-il ?** Claude Code utilise votre abonnement Claude Pro/Max via la CLI `claude` et sa commande `claude login`. Codex utilise votre abonnement ChatGPT Plus/Pro/Business via la CLI `codex` et sa commande `codex login`. ccdb ne voit jamais les clés API brutes et invoque simplement la CLI choisie.

### Groupes de comptes — plusieurs connexions par moteur

Lorsqu’un compte atteint son quota, tous les fils du moteur s’arrêtent normalement jusqu’au renouvellement. Si vous détenez plusieurs comptes, listez-les dans un fichier TOML et indiquez son chemin dans `CCDB_ACCOUNT_POOLS_FILE`. Le relais choisit alors pour chaque session ou tour un profil (`CLAUDE_CONFIG_DIR` ou `CODEX_HOME` déjà connecté).

```toml
[pools.claude]
strategy = "priority"        # priority | sticky | round_robin | most_headroom
[[pools.claude.profiles]]
name = "personal"            # the relay's own login
[[pools.claude.profiles]]
name = "work"
config_dir = "/home/me/.claude-work"
```

- **Stratégies** — `priority` épuise les profils dans l’ordre et revient à un profil antérieur au renouvellement de son quota. `sticky` change de profil à épuisement et garde le nouveau. `round_robin` alterne à chaque nouvelle session. `most_headroom` choisit le taux d’utilisation le plus faible.
- **Continuité** — Lorsqu’un fil change de profil, sa transcription est copiée dans le nouveau profil et la même session y reprend (mesuré sur Claude Code 2.1.289 et codex-cli 0.160.0). Si c’est impossible, le texte de la conversation initialise une nouvelle session.
- **Basculement** — Un refus pour dépassement de quota marque le profil comme épuisé jusqu’au renouvellement et annonce le profil suivant dans le fil. Avec `retry_on_exhaustion = true`, le tour est directement rejoué sur ce profil.
- **Visibilité** — `/usage` liste tous les profils et l’avis de fin indique le profil utilisé pour le tour.

**Conditions d’utilisation.** Vous êtes responsable du respect des conditions de chaque fournisseur pour chaque compte ajouté à un groupe. Cette fonction sélectionne uniquement des comptes que vous détenez déjà. Elle définit une variable d’environnement sur le processus enfant sans jamais lire, copier ni stocker de jetons.

Les identifiants de fournisseur dans l’environnement du relais (`ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY`, etc.) priment sur la connexion de chaque profil et empêchent le regroupement. Retirez-les. Le relais vous avertit au démarrage.

Sans ce fichier, rien ne change. [Référence complète](../../account-pools.md) · [exemple TOML](../../../examples/account-pools.example.toml).

### Environnements d’exécution — où travaille l’agent

Par défaut, chaque moteur CLI s’exécute sur l’hôte sous le compte du relais (`host`, comme dans les versions précédentes). L’opérateur peut ajouter une isolation au niveau du système. `bwrap`, `container` et `ssh` sont en **préversion**. `host` reste le réglage par défaut. Pour un déploiement isolé, il est recommandé de dédier un répertoire `CLAUDE_CONFIG_DIR` / `CODEX_HOME` à cet usage (jamais votre propre `~/.claude`).

| Mode | Fonctionnement |
|---|---|
| `host` | Comportement actuel, par défaut |
| `native` | Bac à sable de l’agent, réglages `sandbox` de Claude Code via `--settings`, Codex `--sandbox workspace-write`. pi refuse faute de bac à sable |
| `bwrap` (préversion) | bubblewrap avec système en lecture seule, **`$HOME` vide** où seuls le répertoire de travail, l’état de l’agent (hooks et configuration en lecture seule) et l’installation de la CLI sont remontés. Pas de `sudo`. Le `.env` du relais, le répertoire d’exécution utilisateur, D-Bus et le socket Docker sont masqués. Le réseau reste partagé |
| `container` (préversion) | `docker run --rm -i` avec votre image et les mêmes protections de configuration et de Git que `bwrap` ([exemple de Dockerfile](../../../deploy/agent-container/Dockerfile)) |
| `ssh` (préversion) | CLI sur une autre machine avec diffusion des flux d’entrée et de sortie standard |

L’opérateur définit le choix par défaut et une liste autorisée dans l’environnement (`CCDB_EXECUTION_MODE`, `CCDB_EXECUTION_ALLOWED_MODES`). Avec `/sandbox`, l’utilisateur choisit un mode pour un fil **uniquement dans cette liste**. Un échec des vérifications préalables (`bwrap` absent, image manquante, hôte inaccessible) interrompt le tour avec une phrase d’explication sans lancer de processus. L’avis de fin indique l’environnement utilisé. Voir [docs/execution-environments.md](../../execution-environments.md) et ADR-0008.

### Conversations anonymisées — Gardez les noms sur votre ordinateur

Travaillez sur les documents d’un client avec Claude Code ou Codex pendant qu’un relais sur votre ordinateur remplace les noms qu’il trouve dans tout ce qui est envoyé au modèle, y compris les fichiers lus par l’agent, la sortie des commandes et les arguments des outils. Les vrais noms sont rétablis dans la réponse. Cette fonction est désactivée par défaut.

```bash
ccdb anonymize install   # once: the detector, about 3 GB, runs on the CPU
ccdb anonymize status    # can it run here, and if not, why
```

Réglez ensuite un contexte ou un projet sur **On** dans la Console, ou saisissez `/anonymize on` dans une conversation (Discord, Teams ou la Console). `/anonymize` seul affiche l’état et sa raison. Si l’anonymisation ne peut pas fonctionner, rien n’est envoyé.

La détection peut manquer des noms : ajoutez ceux que vous connaissez au [dictionnaire](../../anonymization.md#give-it-a-dictionary). Dans une Console ouverte sur l’ordinateur qui l’exécute, vous pouvez ajouter des noms et [consulter le dernier texte envoyé](../../anonymize-contexts.md#check-the-outgoing-text-and-add-a-name). Ces conversations nécessitent le moteur `claude`, ou `codex` avec sa [connexion ChatGPT](../../anonymization.md#codex), et l’environnement d’exécution `host`, et n’acceptent ni images, ni fichiers PDF, ni recherche web, ni serveurs MCP. Guide : [docs/anonymize-contexts.md](../../anonymize-contexts.md) · limites : [docs/anonymization.md](../../anonymization.md#what-it-does-not-protect-1).

---

**Possibilités** · [Référence des fonctionnalités](reference.md) · [Prise en main](getting-started.md) · [Automatisation, planificateur et API REST](automation.md) · [Architecture et historique du projet](architecture.md)
