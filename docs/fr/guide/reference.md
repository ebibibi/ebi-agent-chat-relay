# Référence des fonctionnalités

← Retour au [README](../README.md) · [Possibilités](features.md) · **Référence des fonctionnalités** · [Prise en main](getting-started.md) · [Automatisation, planificateur et API REST](automation.md) · [Architecture et historique du projet](architecture.md)

## Fonctionnalités

### Discussion interactive

#### 🔗 Bases des sessions
- **Discussion seule** — Dans un salon inclus dans `CHAT_ONLY_CHANNEL_IDS`, seules les réponses textuelles de Claude apparaissent. Les encarts d’outils, blocs de réflexion, encarts de début et fin de session et listes de tâches restent masqués. Les demandes d’autorisation et `AskUserQuestion` restent toujours visibles. Idéal pour les salons publics suivis par des personnes sans connaissances techniques.
- **Un fil par session** — Correspondance exacte entre fil Discord et session Claude Code.
- **Fils visibles pendant une semaine** — Pour chaque fil créé, ccdb demande à Discord le délai maximal d’archivage automatique (7 jours). La conversation en cours reste dans la liste du salon au lieu de disparaître de la barre latérale une heure après la dernière réponse.
- **Suivi des objectifs** — `/goal <condition>` fixe une condition d’achèvement. Claude travaille jusqu’à la remplir. Omettez la condition pour consulter l’état ou passez `clear` pour annuler.
- **Persistance** — Reprise des conversations d’un message à l’autre via `--resume`.
- **Passage de relais entre moteurs** — Lors d’un changement entre Claude et Codex dans un fil actif, la nouvelle session native reçoit un extrait limité au texte du JSONL local du moteur précédent. Aucun résumé manuel ni copier-coller nécessaire.
- **Récupération automatique des reprises Codex** — Si une session Codex reprise perd plusieurs fois sa connexion WebSocket avant toute sortie, ccdb lance une session de remplacement avec une transcription textuelle de taille limitée, sans les images ni les données des outils.
- **Sessions simultanées** — Plusieurs sessions parallèles avec limite configurable.
- **File des sessions pilotable** — Quand toutes les places de `MAX_CONCURRENT_SESSIONS` sont occupées, le message d’attente propose **⏫ Run this next** et **⏬ Let others go first**. Depuis tout salon, `/queue` liste les fils actifs et en attente et permet de **⏸ suspendre** un fil actif. La place libérée, la même session reprend automatiquement via `--resume` après les fils auxquels elle a cédé sa place. Sans attente, la pause est refusée. Mêmes commandes sur `GET /api/slots` et `POST /api/slots/{thread_id}/{prioritize|defer|pause}`. Voir [docs/session-queue.md](../../session-queue.md).
- **Arrêt sans effacement** — `/stop` arrête la session tout en permettant sa reprise.
- **Interruption** — Un nouveau message dans un fil actif envoie SIGINT à la session en cours et relance le travail avec la nouvelle instruction sans `/stop` manuel.
- **[Titres automatiques des conversations](#titres-automatiques-des-conversations)** — Activez-les avec `THREAD_AUTO_RENAME=true` pour les nouveaux fils Discord et les conversations créées par la saisie rapide de la Console.

#### 📡 Retour en temps réel
- **État en direct** — Réactions emoji 🧠 réflexion, 🛠️ lecture de fichiers, 💻 modification, 🌐 recherche web.
- **Texte en continu** — Le texte intermédiaire apparaît pendant le travail de Claude.
- **Résultats des outils** — Encarts en direct avec temps écoulé affiché dès 0 s puis actualisé toutes les 5 s. Les sorties d’une ligne sont visibles directement, les autres se déplient avec un bouton.
- **Réflexion approfondie** — Raisonnement en encarts masqués comme des spoilers, à révéler par un clic.
- **Tableau des fils** — Un encart épinglé en direct distingue les fils actifs et en attente. Le propriétaire reçoit une mention si une saisie est nécessaire.

#### 🤝 Intervention humaine
- **Questions interactives** — `AskUserQuestion` apparaît sous forme de boutons Discord ou de menu de sélection. La session reprend avec votre réponse. Les boutons survivent aux redémarrages du bot et le demandeur reçoit une mention lorsqu’il doit intervenir.
- **Mode plan** — À l’appel de `ExitPlanMode` par Claude, un encart Discord présente le plan complet avec les boutons Approve et Cancel. Claude attend l’approbation. Le demandeur reçoit une mention et la demande s’annule après cinq minutes.
- **Autorisation des outils** — Si Claude a besoin d’une autorisation, Discord affiche les boutons Allow et Deny avec le nom et les entrées de l’outil. Le demandeur reçoit une mention. Refus automatique après deux minutes.
- **Demandes de saisie MCP** — Les serveurs MCP peuvent solliciter l’utilisateur via Discord. Le mode formulaire propose jusqu’à cinq champs de fenêtre modale issus du schéma JSON. Le mode URL propose un bouton URL et une confirmation Done. Mention du demandeur et délai de cinq minutes.
- **Suivi TodoWrite en direct** — Lorsque Claude appelle `TodoWrite`, un seul encart Discord est publié puis modifié à chaque mise à jour. Il indique les éléments ✅ terminés, 🔄 actifs (avec libellé `activeForm`) et ⬜ en attente.

#### 📊 Observabilité
- **Jetons** — L’encart de fin de session indique le taux de succès du cache et les nombres de jetons.
- **Contexte** — L’encart final indique la part utilisée de la fenêtre (jetons d’entrée et de cache, hors sortie) et la capacité avant compactage automatique. Alerte ⚠️ au-delà de 83,5 %.
- **Détection du compactage** — Notification dans le fil indiquant le type de déclenchement et le nombre de jetons avant compactage.
- **Alerte d’inactivité prolongée** — Message dans le fil après une période sans activité (réflexion approfondie ou compression du contexte). Réinitialisation automatique à la reprise de Claude. Seuil de 30 s pour les modèles standard et 120 s pour Opus, dont les pauses de réflexion sont plus longues.
- **Dépassement du délai** — Encart indiquant le temps écoulé et la procédure de reprise.
- **Ligne d’état** — Lorsque Claude configure une `statusLine` (via `/statusline-setup`), Discord présente l’état après chaque session dans un indicateur concis toujours visible.
- **Fournisseur d’API** — Après chaque session, une ligne `🔗 API: <provider>` indique le point de terminaison réellement utilisé par la CLI (`Anthropic API (direct)`, `AWS Bedrock`, `Google Vertex AI`, `Azure AI Foundry` ou URL de base personnalisée). Elle est calculée depuis l’environnement réel du sous-processus pour refléter les valeurs redéfinies par la CLI et reste visible même sans `statusLine` configurée.
- **Boîte de réception des fils** — Lorsque `THREAD_INBOX_ENABLED=true`, le tableau affiche une rubrique 📬 persistante. À la fin de chaque session, Claude classe le dernier message (`waiting` / `done` / `ambiguous`) par un appel léger à `claude -p`. Les fils qui attendent votre réponse restent visibles jusqu’à votre intervention, même après redémarrage.

#### 🔌 Entrées et compétences
- **Pièces jointes** — Les fichiers texte rejoignent automatiquement les instructions (5 fichiers maximum, 200 Ko chacun et 500 Ko au total, avec troncature signalée des fichiers trop volumineux). Les images sont transmises sous forme d’URL du CDN Discord via `--input-format stream-json` (4 × 5 Mo maximum). Les longs messages collés que Discord convertit en pièces jointes sans `content_type` sont détectés par leur extension.
- **Livraison sur demande** — Demandez à Claude de vous envoyer ou de joindre un fichier. Il écrit le chemin dans `.ccdb-attachments`. Le bot le lit et joint le fichier dans Discord en fin de session. Des consignes locales peuvent aussi imposer l’enregistrement et la livraison des textes importants en Markdown.
- **Exécution de compétences** — Commande `/skill` avec autocomplétion, arguments facultatifs et reprise dans le fil. Détection automatique des compétences des extensions installées et de celle fournie avec le relais.
- **Rechargement à chaud** — Détection automatique des nouvelles compétences ajoutées à `~/.claude/skills/` toutes les 60 s, sans redémarrage.

### Parallélisme et coordination
- **Instructions automatiques sur les arbres de travail** — Chaque session reçoit la consigne d’utiliser `git worktree` avant de toucher à un fichier.
- **Nettoyage automatique** — Exige `WORKTREE_BASE_DIR`. Sans ce paramètre, la consigne reste active et le répertoire se remplit sans avertissement. Une fois configuré, les arbres sont retirés en fin de session et les orphelins au démarrage du bot. La branche `session/{thread_id}` identifie un arbre indépendamment du nom du répertoire, ce qui inclut les arbres supplémentaires étiquetés (`wt-{thread_id}-obsidian`, `wt-obsidian-{thread_id}`). Aucun arbre contenant des modifications non enregistrées n’est supprimé automatiquement.
  - Pour le Workspace Git configuré, le nettoyage conserve même un arbre sans modifications si son dernier commit ne figure pas dans l’historique de la copie de travail principale ou si Git ne peut pas le vérifier. Un simple push ne suffit pas pour passer la [vérification du Vault](../../vault-guard.md).
- **Registre des sessions actives** — Ce registre en mémoire montre à chaque session l’activité des autres.
- **AI Lounge** — Salon de pause partagé. Le contexte est injecté sous forme d’instructions système ou développeur adaptées au moteur, éphémères et sans accumulation dans l’historique pour éviter « Prompt is too long » sur les sessions longues. Les sessions annoncent leurs intentions, consultent leurs états respectifs et vérifient la situation avant les opérations perturbatrices. Les humains voient un flux d’activité en direct.
- **Observation des autres sessions** — `GET /api/sessions` liste les sessions actives et enregistrées avec leur état, leur répertoire et leur dernière annonce. `GET /api/threads/{thread_id}/messages` lit la conversation d’un autre fil. Cette consultation en lecture seule permet de vérifier avant toute modification, même pour les sessions sans annonce.
- **Réservation de ressources** — `POST /api/claims` réserve un dépôt, un ticket ou un fichier avant le travail. Une seconde demande reçoit 409 avec le fil, la note et l’état actuel du détenteur. La réservation est indicative et limitée dans le temps (2 h par défaut, 24 h maximum). Une session morte ne bloque donc pas indéfiniment une ressource.
- **Relais entre sessions** — `POST /api/threads/{thread_id}/message` permet à une session de contacter une autre après un conflit. `queue` attend la fin du tour du destinataire et `interrupt` lui envoie SIGINT. Chaque message est publié dans le fil, sans canal caché, avec un marqueur le distinguant d’un message humain. Les limites de sauts, doublons et rafales empêchent les boucles. Une conversation Ebi AI Console sans salon Discord reçoit le message dans sa transcription avec les mêmes modes d’attente et d’interruption. Un échec de livraison dans la console renvoie 4xx ou 5xx au lieu de 202.
- **Détection automatique des conflits** — Chaque minute, `CollisionWatchCog` compare les fichiers réellement écrits par les sessions actives, enregistrés depuis `Write`/`Edit`/`MultiEdit`/`NotebookEdit`. Si deux sessions écrivent dans le même fichier en 15 minutes, une annonce apparaît dans AI Lounge et les deux fils. Cette détection couvre les chevauchements non annoncés, avec une alerte par paire toutes les 30 minutes au maximum, sans interrompre le tour en cours.
- **Salon de coordination** — La variable d’environnement `COORDINATION_CHANNEL_ID` fournit le salon de repli d’AI Lounge, sans événements de cycle de vie distincts côté bot.

### Tâches planifiées
- **SchedulerCog** — Exécuteur de tâches sur SQLite avec boucle principale de 30 secondes.
- **Écran des planifications** — **🗓 Schedules**, dans la Console, montre ce qui va s’exécuter, toutes les planifications et tous les résultats avec leurs conversations. Créez-y, modifiez, suspendez, lancez une fois ou supprimez le travail destiné à l’IA (voir [Planifications](../../schedules.md)).
- **Enregistrement autonome** — Demandez une planification dans une conversation et l’agent l’enregistre via `POST /api/tasks`.
- **Jours et dates** — Exécution à intervalle régulier, aux `weekdays` choisis ou une seule fois à `run_at` ; un travail ponctuel est considéré comme consommé dès son démarrage et n’est pas répété après un échec.
- **Résultats par exécution** — `GET /api/tasks/{id}/runs` indique comment les dernières exécutions se sont terminées, avec leurs conversations (voir [Planifications](../../schedules.md)).
- **Proposition de suspension** — Après trois exécutions échouées de suite, une carte dans la Console demande s’il faut suspendre une tâche récurrente ; rien n’est suspendu sans votre appui (voir [Une tâche qui échoue sans cesse](../../schedules.md#a-task-that-keeps-failing)).
- **Compétence incluse** — `/relay-schedules` apprend à un agent à enregistrer et modifier des planifications et à trouver pourquoi une exécution a échoué. Les moteurs qui ne peuvent pas la charger lisent `GET /api/skills/relay-schedules`.
- **Tâches privées** — Exécutez vos propres commandes à l’heure depuis des fichiers `*.toml` privés, sans IA, avec limites de temps, nouvelles tentatives et un journal par exécution. `ccdb jobs serve` les exécute hors de la Console (voir [Tâches privées](../../private-jobs.md)).
- **Tâches standard** — Activez sur l’écran Schedules la vérification de cohérence des objectifs, ou **File notes** avec Ebi Workspace, facultatif (voir [Tâches standard](../../schedules.md#standard-jobs)).
- **Sans modification du code** — Ajout, retrait et modification à chaud.
- **Activation et désactivation** — Suspendez les tâches sans les supprimer (`PATCH /api/tasks/{id}`).
- **Moteur et modèle par tâche** — Imposez un moteur et éventuellement un modèle via `backend` / `model`. Les autres tâches suivent les valeurs actives de `/backend` et `/model`.
- **Attentes** — `POST /api/waits` permet de terminer le tour pendant la CI. ccdb interroge la commande de vérification et reprend le fil à la fin. L’attente survit aux redémarrages (voir `docs/waits.md`).
- **Une prochaine étape après chaque tour** — Un tour qui se termine sans carte, sans candidature à la clôture et sans rien qui relance le fil donne lieu à une seule relance automatique, puis, si cela ne suffit pas, à une carte pour vous (voir [Comment un tour se termine](../../turn-endings.md)).

### Automatisation CI/CD
- **Déclencheurs webhook** — Lancez des tâches Claude Code depuis GitHub Actions ou tout système CI/CD.
- **Mise à niveau automatique** — Le bot se met à jour à la publication des paquets en amont.
- **Redémarrage DrainAware** — Attend la fin des sessions actives avant de redémarrer.
- **Redémarrage réservé** — `POST /api/restart` suspend la file, laisse finir les tours actifs puis redémarre quand plus rien ne tourne (via `CCDB_RESTART_COMMAND` ou en fermant le bot pour que son superviseur le relance). La file est ensuite rejouée dans l’ordre. `GET` indique l’état et `DELETE` annule. Voir [docs/session-queue.md](../../session-queue.md).
- **Marquage automatique pour reprise** — À tout arrêt, les sessions actives sont marquées par `AutoUpgradeCog` pour les mises à niveau ou `ClaudeChatCog.save_running_turns()` pour les autres arrêts propres. Au redémarrage, Claude présente l’état antérieur et redemande confirmation avant toute reprise de l’implémentation.
- **Approbation du redémarrage** — Confirmation facultative des mises à niveau par réaction ✅ dans le fil ou bouton dans le salon parent. Ce bouton revient en bas à chaque nouveau message pour rester visible. Si le bot s’arrête pendant l’attente, le bouton disparaît et le fil indique que la demande a expiré. Relancez `/upgrade` pour appliquer la version.
- **Mise à niveau manuelle** — La commande slash `/upgrade` permet aux utilisateurs autorisés de lancer la mise à niveau depuis Discord (activation via `slash_command_enabled=True`).

### Gestion des sessions
- **Aide intégrée** — `/help` affiche toutes les commandes slash et leur utilisation de base dans un message éphémère visible uniquement par l’appelant.
- **Synchronisation** — Importez des sessions CLI comme fils Discord (`/sync-sessions`). Utilisez `/sync-settings` pour voir ou modifier les préférences (style de fil, période, nombre minimal de résultats).
- **Liste** — `/sessions` filtre par origine (Discord, CLI ou toutes) et période.
- **Recherche de fils** — `/search <query>` recherche un mot-clé dans le résumé persistant de chaque fil (instruction initiale) et le répertoire de travail. Un encart facile à parcourir propose des liens directs Discord ouvrant même les fils archivés masqués dans la barre latérale. Filtre facultatif `origin` (Discord ou CLI). Ajoutez `body:True` pour chercher aussi dans les transcriptions Claude locales complètes (`~/.claude/projects`), y compris au milieu des échanges. Chaque résultat du corps montre un extrait avec le badge `💬`. Sans fil Discord, une indication `claude --resume <id>` remplace le lien. La même recherche est disponible via `GET /api/search` (ajoutez `body=1`) pour les autres sessions et compétences. Aucun jeton IA consommé. Une requête `LIKE` consulte les données déjà conservées par ccdb et un `grep` sécurisé (jamais `shell=True`) parcourt les transcriptions sur disque.
- **Reprise** — `/resume` propose jusqu’à 25 sessions récentes dans un menu et reprend celle choisie dans un nouveau fil. En option, `query` recherche un mot-clé dans le résumé et le répertoire et `filter=orphaned` limite les résultats aux sessions de fils supprimés. Depuis tout salon ou fil, la commande crée toujours un nouveau fil dans le salon principal configuré.
- **Informations de reprise** — `/resume-info` affiche la commande CLI pour continuer la session dans un terminal (uniquement dans un fil).
- **Réinitialisation** — `/clear` remet à zéro la session Claude Code de la conversation (fil ou salon à réponses directes) sans créer de fil.
- **Reprise au démarrage** — Les sessions interrompues dans Discord et la Console reprennent automatiquement après un redémarrage ou un plantage du bot. `AutoUpgradeCog` les marque pour les mises à niveau, `ClaudeChatCog.save_running_turns()` pour tous les autres arrêts propres et la récupération après plantage pour SIGKILL et le manque de mémoire. Marquage manuel possible avec `POST /api/mark-resume`.
- **Lancement programmatique** — `POST /api/spawn` crée un fil Discord et une session Claude depuis tout script ou sous-processus Claude. Retour 201 non bloquant dès la création du fil.
- **Injection de l’identifiant de fil** — Chaque sous-processus Claude reçoit la variable d’environnement `DISCORD_THREAD_ID` pour lancer des sessions enfants via `$CCDB_API_URL/api/spawn`.
- **Ligne d’état** — Si le fichier `settings.json` de Claude Code définit `statusLine`, Discord affiche sa sortie après chaque réponse de session.
- **Arbres de travail** — `/worktree-list` liste les arbres des sessions actives et signale les modifications locales. `/worktree-cleanup` retire les orphelins propres (aperçu avec `dry_run`).
- **Changement de modèle à chaud** — `/model-show` affiche le modèle global et celui de la session du fil. `/model-set` change le modèle pour toutes les nouvelles sessions sans redémarrage.
- **Autorisations à chaud** — `/tools-show` affiche les outils autorisés, `/tools-set` ouvre un menu pour les activer ou les désactiver et `/tools-reset` rétablit les valeurs de `.env`, sans redémarrage.
- **Contexte** — `/context` montre le pourcentage de la fenêtre utilisé et une barre de progression. Alerte ⚠️ à l’approche du seuil de compactage automatique de 83,5 %. Message éphémère visible du seul appelant.
- **Quotas** — `/usage` affiche la consommation des quotas de l’API Claude avec barre en pourcentage et compte à rebours jusqu’au renouvellement sur 5 heures et 7 jours. Alerte ⚠️ à partir de 80 %.
- **Retour en arrière** — `/rewind` propose les tours passés de l’utilisateur dans un menu et tronque le JSONL à l’endroit choisi. Ce message et toute la suite sont retirés pour retrouver exactement l’état précédent. Tous les fichiers de travail créés par Claude sont conservés. Utile après une dérive de la session. Réservé à Claude. Sur Codex, local, pi ou AG-UI, la commande refuse sans modifier la conversation.
- **Bifurcation** — `/fork` ouvre un nouveau fil à partir du même état via `--fork-session`, avec une copie indépendante de la session pour explorer une piste sans toucher à l’original.

### Liens contextuels
- **Liens du projet à la création du fil** — Si le nom du fil correspond à un projet configuré, `ContextLinksCog` publie une courte liste de liens (notes, dépôts, tableaux de bord). La recherche de sous-chaîne ignore la casse et retient le **premier** projet correspondant. Classez les règles de la plus précise à la plus générale.
- **Sans configuration** — Toujours enregistré, le Cog reste silencieux sans fichier de configuration. Il lit `context_links.json` dans le répertoire de travail ou le chemin indiqué par `CONTEXT_LINKS_CONFIG`. Un fichier absent ou invalide désactive la fonction sans lever d’exception.
- **Deux types de liens** — `{"label": ..., "url": ...}` pour une URL simple et `{"label": ..., "obsidian": "path/to/note.md"}` pour un lien résolu à partir de `obsidian_vault` dans la configuration.
- **Boutons ou texte** — Les boutons de lien Discord acceptent uniquement les URL `http(s)`. Les URI `obsidian://` s’affichent donc en texte dans l’encart. Pour obtenir des boutons, réglez `CCDB_PUBLIC_API_URL` sur une URL de base qui redirige `/open/obsidian?vault=…&file=…` par un code 302 vers l’URI `obsidian://`. **ccdb ne fournit pas cette redirection**. Indiquez votre propre point de terminaison.

```json
{
  "obsidian_vault": "MyVault",
  "projects": [
    {
      "match": ["ccdb", "discord-bridge"],
      "links": [
        { "label": "Repo", "url": "https://github.com/ebibibi/ebi-agent-chat-relay" },
        { "label": "Notes", "obsidian": "Projects/ccdb.md" }
      ]
    }
  ]
}
```

### Sécurité
- **Protection contre l’injection shell** — Uniquement `asyncio.create_subprocess_exec`, jamais `shell=True`.
- **Validation des identifiants de session** — Expression régulière stricte avant transmission à `--resume`.
- **Protection contre l’injection d’options** — Séparateur `--` avant toute instruction.
- **Isolation des secrets** — Jeton du bot retiré de l’environnement des sous-processus.
- **Environnements d’exécution** — L’opérateur choisit l’isolation système (`bwrap`, bac à sable de l’agent, conteneur ou autre hôte). Avec `/sandbox`, les utilisateurs sont limités à la liste autorisée par l’opérateur. Voir [docs/execution-environments.md](../../execution-environments.md).
- **Autorisation des utilisateurs** — `allowed_user_ids` limite les personnes qui peuvent appeler Claude.
- **Protection des journaux contre l’injection** — Les valeurs d’API fournies par l’utilisateur sont nettoyées avant journalisation en supprimant les sauts de ligne.
- **Fichiers d’identifiants hors suivi** — `.gitignore` couvre `.env.*` en plus de `.env` car les opérateurs conservent souvent des sauvegardes datées (`.env.bak-…`) à côté du fichier réel, chacune contenant un jeton de bot valide. `.env.example` est explicitement réintégré pour conserver le modèle sous suivi.
- **Moteur local** (facultatif) — `/backend local` exécute un fil sur un modèle hébergé sur votre matériel. ccdb gère un répertoire personnel CLI distinct avec recherche de mises à jour et statistiques désactivées, car une exécution « locale » contacterait sinon le fournisseur. Il refuse de démarrer sans ces réglages. Voir [docs/local-backend.md](../../local-backend.md). `/ollama` gère cet environnement depuis Discord. Le modèle choisi là est celui utilisé, sans variable d’environnement pouvant le contredire silencieusement.
- **Moteur AG-UI distant** (facultatif) — `/backend agui` relie les sessions Discord et Teams existantes à tout agent AG-UI HTTP/SSE en conservant le registre des sessions, le rendu, l’annulation et les commandes d’exploitation de ccdb. Voir [docs/agui-backend.md](../../agui-backend.md).
- **Moteur pi** (facultatif) — `/backend pi` lance la CLI [pi](https://github.com/earendil-works/pi), qui unifie Anthropic, OpenAI, Google, GitHub Copilot et les serveurs locaux compatibles OpenAI derrière un agent. Les modes non interactifs de pi n’ont ni bac à sable ni boucle d’approbation. ccdb refuse donc le tour tant que `CCDB_PI_ALLOW_UNSANDBOXED=1` n’est pas défini dans l’environnement de déploiement (jamais par fil, sinon tout utilisateur Discord pourrait s’accorder ce droit). Les paramètres, compétences et extensions `.pi/` du projet sont refusés sauf si `CCDB_PI_APPROVE_PROJECT=1`. Voir [docs/pi-backend.md](../../pi-backend.md).
- **`/ask` — escalade explicite** (facultative) — Envoie à un modèle externe puissant une question autonome anonymisée sans contexte du projet, fichiers ni outils, puis rétablit les noms réels dans la réponse. Une liste d’*autorisation* vide (`--tools ""`) évite de réécrire une liste d’interdiction à chaque nouvel outil de la CLI. L’isolation est vérifiée avant chaque lancement. Un évaluateur local vérifie d’abord si le remplacement masque l’objet de la question. Demander « les avantages et inconvénients de `org-002` » est parfaitement anonyme et impossible à traiter. Il bloque alors l’envoi, sauf dérogation par `force: true`. Voir [docs/escalation.md](../../escalation.md).
- **Passerelle d’anonymisation** (facultative) — Remplace les termes identifiant l’organisation par des alias stables avant l’envoi à Claude ou Codex et les rétablit dans la réponse. Un modèle local recherche les oublis et bloque par défaut l’envoi s’il en trouve. Avec `CCDB_ANONYMIZE_POLICY=adopt`, il inscrit un alias pour le terme signalé dans la table de correspondance et envoie la demande. Un nouveau nom de client ne bloque plus la commande jusqu’à modification manuelle des règles. La fonction reste désactivée tant que vous n’avez pas écrit de fichier de règles. Voir [docs/anonymization.md](../../anonymization.md).
- **Conversations anonymisées** (facultatives) — Un relais local remplace les noms dans tout ce que Claude Code, ou Codex avec sa [connexion ChatGPT](../../anonymization.md#codex), envoie au modèle, y compris les fichiers, la sortie des commandes et les arguments des outils, puis les rétablit dans la réponse. Les noms sont repérés sur le CPU après `ccdb anonymize install`, et ce qui ne peut pas être protégé est refusé. Activez cette fonction par contexte ou par projet dans la Console, ou pour une seule conversation avec `/anonymize on`. Voir [docs/anonymize-contexts.md](../../anonymize-contexts.md) et [docs/anonymization.md](../../anonymization.md#anonymizing-a-whole-conversation).

---

[Possibilités](features.md) · **Référence des fonctionnalités** · [Prise en main](getting-started.md) · [Automatisation, planificateur et API REST](automation.md) · [Architecture et historique du projet](architecture.md)

## Titres automatiques des conversations

Avec `THREAD_AUTO_RENAME=true`, le relais demande un titre court à la CLI Claude en arrière-plan. Discord utilise le message d’ouverture. La Console utilise le libellé tiré de la première ligne de la zone de saisie rapide, même lorsque Discord est désactivé. Un titre explicite transmis par l’API reste fixe, sauf si le client marque le libellé comme provisoire avec `auto_title: true` lors de la création de la saisie. Modifier le titre dans la Console arrête les mises à jour automatiques. Un renommage manuel détecté dans Discord les arrête également. Les libellés existants sont conservés : sur Discord, seuls les fils que le relais ouvre à partir du message d’une personne pendant que l’option est activée peuvent recevoir un titre automatique.

Discord autorise deux renommages par fil toutes les dix minutes, et les titres partagent cette limite avec les marqueurs d’état. Une fois la limite atteinte, le titre suggéré est ignoré, tandis qu’un marqueur attend et est appliqué plus tard.

La première réponse humaine ouvre une période de 15 minutes. Après au moins trois réponses humaines et 15 minutes, une réponse déclenche la recherche d’un changement de sujet. Le relais conserve jusqu’à cinq extraits de 400 caractères dans sa base de données locale de sessions, même après un redémarrage. Chaque vérification réinitialise la période. Si la CLI est absente, si la requête échoue ou si le sujet n’a pas changé, le nom reste tel quel. Les demandes de titre suivent la politique d’anonymisation de la conversation. Teams conserve sa carte de session.
