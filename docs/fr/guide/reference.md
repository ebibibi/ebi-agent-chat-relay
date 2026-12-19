# Référence des fonctionnalités

[Retour à l’accueil](../README.md)

## Fonctionnalités

### Chat Interactif

#### 🔗 Bases de Session
- **Mode chat uniquement** — Lorsque `CHAT_ONLY_CHANNEL_IDS` inclut un canal, seules les réponses textuelles de Claude sont affichées ; les embeds d'outils, blocs de réflexion, embeds de début/fin de session et listes de tâches sont masqués. Les demandes de permission et `AskUserQuestion` sont toujours affichées. Idéal pour les canaux publics où des utilisateurs non techniques observent.
- **Fil = Session** — Mappage 1:1 entre un fil Discord et une session Claude Code
- **Suivi d'objectif** — `/goal <condition>` définit une condition de complétion ; Claude continue de travailler jusqu'à ce qu'elle soit remplie. Omettez la condition pour vérifier le statut ; passez `clear` pour annuler
- **Persistance de session** — Reprenez les conversations entre les messages via `--resume`
- **Récupération automatique de reprise Codex** — Si une session Codex reprise perd de manière répétée son WebSocket avant de produire une sortie, ccdb démarre une session de remplacement avec une transcription textuelle bornée de la conversation précédente ; les charges utiles d'images et d'outils sont exclues
- **Sessions concurrentes** — Plusieurs sessions parallèles avec limite configurable
- **Arrêter sans effacer** — `/stop` arrête une session tout en la préservant pour une reprise
- **Interruption de session** — Envoyer un nouveau message à un fil actif envoie un SIGINT à la session en cours et repart avec la nouvelle instruction ; pas besoin de `/stop` manuel
- **Renommage automatique des fils** — Avec `THREAD_AUTO_RENAME=true`, chaque nouveau fil est automatiquement renommé avec un titre généré par Claude à partir du premier message (tâche en arrière-plan, ne retarde jamais le démarrage de la session)

#### 📡 Retour en Temps Réel
- **Statut en temps réel** — Réactions emoji : 🧠 réflexion, 🛠️ lecture de fichiers, 💻 édition, 🌐 recherche web
- **Texte en streaming** — Le texte intermédiaire de l'assistant apparaît pendant que Claude travaille
- **Embeds de résultat d'outil** — Résultats d'appels d'outils en direct avec temps écoulé affiché immédiatement (0 s) et incrémenté toutes les 5 s ; les sorties sur une seule ligne sont affichées en ligne, les sorties multi-lignes repliées derrière un bouton d'expansion
- **Réflexion étendue** — Raisonnement affiché sous forme d'embeds à balise spoiler (cliquer pour révéler)
- **Tableau de bord des fils** — Embed épinglé en direct montrant quels fils sont actifs vs. en attente ; le propriétaire est @-mentionné quand une saisie est nécessaire

#### 🤝 Human-in-the-Loop
- **Questions interactives** — `AskUserQuestion` s'affiche sous forme de boutons ou de menu de sélection Discord ; la session reprend avec votre réponse ; les boutons survivent aux redémarrages du bot ; le demandeur est @mentionné quand une saisie est nécessaire
- **Mode Plan** — Lorsque Claude appelle `ExitPlanMode`, un embed Discord affiche le plan complet avec des boutons Approuver/Annuler ; Claude ne poursuit qu'après approbation ; le demandeur est @mentionné à l'invite ; annulation automatique après un timeout de 5 minutes
- **Demandes de permission d'outil** — Lorsque Claude a besoin d'une permission pour exécuter un outil, Discord affiche des boutons Autoriser/Refuser avec le nom de l'outil et l'entrée ; le demandeur est @mentionné ; refus automatique après 2 minutes
- **MCP Elicitation** — Les serveurs MCP peuvent demander une saisie utilisateur via Discord (mode formulaire : jusqu'à 5 champs Modal depuis un schéma JSON ; mode url : bouton URL + confirmation Done) ; le demandeur est @mentionné ; timeout de 5 minutes
- **Progression TodoWrite en direct** — Lorsque Claude appelle `TodoWrite`, un unique embed Discord est publié et édité sur place à chaque mise à jour ; affiche ✅ terminé, 🔄 actif (avec libellé `activeForm`), ⬜ éléments en attente

#### 📊 Observabilité
- **Utilisation de tokens** — Taux de succès du cache et comptages de tokens affichés dans l'embed de fin de session
- **Utilisation du contexte** — Pourcentage de la fenêtre de contexte (tokens d'entrée + cache, hors sortie) et capacité restante avant l'auto-compaction affichés dans l'embed de fin de session ; avertissement ⚠️ au-dessus de 83,5 %
- **Détection de compaction** — Notifie dans le fil lorsqu'une compaction de contexte se produit (type de déclencheur + nombre de tokens avant compaction)
- **Notification de blocage prolongé** — Message dans le fil après une absence d'activité (réflexion étendue ou compression de contexte) ; se réinitialise automatiquement quand Claude reprend. Les seuils tiennent compte du modèle : 30 s pour les modèles standard, 120 s pour Opus (qui a de plus longues pauses de réflexion)
- **Notifications de timeout** — Embed avec temps écoulé et conseils de reprise en cas de timeout
- **Affichage StatusLine** — Lorsque Claude configure un `statusLine` (via `/statusline-setup`), le statut actuel est affiché dans Discord après chaque session sous forme d'indicateur concis et toujours visible
- **Indicateur de fournisseur d'API** — Après chaque session, une ligne `🔗 API: <provider>` indique quel endpoint la CLI utilise réellement (`Anthropic API (direct)`, `AWS Bedrock`, `Google Vertex AI`, `Azure AI Foundry`, ou une URL de base personnalisée), dérivé de l'environnement réel du sous-processus pour que les superpositions d'env CLI soient reflétées. Toujours affiché — même sans `statusLine` configuré.
- **Boîte de réception des fils** — Avec `THREAD_INBOX_ENABLED=true`, le tableau de bord affiche une section 📬 persistante : après la fin de chaque session, Claude classe le message final (`waiting` / `done` / `ambiguous`) via un léger appel `claude -p` ; les fils en attente de votre réponse survivent aux redémarrages du bot et sont mis en avant jusqu'à ce que vous répondiez

#### 🔌 Entrée et Compétences
- **Support des pièces jointes** — Fichiers texte automatiquement ajoutés au prompt (jusqu'à 5 fichiers, 200 Ko chacun / 500 Ko au total ; les fichiers trop volumineux sont tronqués avec un avis plutôt qu'ignorés) ; images envoyées comme URLs CDN Discord via `--input-format stream-json` (jusqu'à 4 × 5 Mo) ; les longs messages collés que Discord convertit automatiquement en pièces jointes (sans `content_type`) sont gérés par détection basée sur l'extension
- **Livraison de fichiers à la demande** — Demandez à Claude de « m'envoyer » ou « joindre » un fichier et il écrit le chemin dans `.ccdb-attachments` ; le bot le lit et livre le fichier comme pièce jointe Discord à la fin de la session. Les instructions locales peuvent aussi exiger que les livrables écrits substantiels soient enregistrés en Markdown et joints.
- **Exécution de compétences** — Commande `/skill` avec autocomplétion, arguments optionnels, reprise dans le fil ; les compétences des plugins installés sont aussi découvertes automatiquement
- **Hot reload** — Les nouvelles compétences ajoutées à `~/.claude/skills/` sont détectées automatiquement (actualisation 60 s, sans redémarrage)

### Concurrence et Coordination
- **Instructions Worktree auto-injectées** — Chaque session est invitée à utiliser `git worktree` avant de toucher un fichier
- **Nettoyage automatique des worktrees** — Les worktrees de session (`wt-{thread_id}`) sont supprimés automatiquement à la fin de la session et au démarrage du bot ; les worktrees sales ne sont jamais supprimés automatiquement (invariant de sécurité)
- **Registre de sessions actives** — Registre en mémoire ; chaque session voit ce que font les autres
- **AI Lounge** — Canal « salon de repos » partagé ; contexte injecté comme instructions système/développeur spécifiques au backend (éphémères, ne s'accumulent jamais dans l'historique) pour que les longues sessions ne rencontrent jamais « Prompt is too long » ; les sessions publient leurs intentions, lisent le statut des autres et vérifient avant les opérations perturbatrices ; les humains le voient comme un fil d'activité en direct
- **Observabilité inter-sessions** — `GET /api/sessions` liste chaque session (active et stockée) avec son état, son répertoire de travail et sa dernière note de lounge ; `GET /api/threads/{thread_id}/messages` lit la conversation d'un autre fil. En lecture seule, pour qu'une session puisse regarder avant d'éditer — y compris les sessions qui n'ont jamais rien publié dans le lounge
- **Réclamations de ressources** — `POST /api/claims` réserve un dépôt, une issue ou un fichier avant le début du travail ; une deuxième session demandant la même ressource obtient un 409 avec le fil, la note et l'état en direct du détenteur. Consultatives et bornées par TTL (2 h par défaut, 24 h max), pour qu'une session morte ne puisse pas bloquer une ressource indéfiniment
- **Relais de session à session** — `POST /api/threads/{thread_id}/message` permet à une session de parler à une autre lorsqu'elles sont déjà entrées en collision ; `queue` attend le tour du destinataire, `interrupt` l'interrompt par SIGINT. Chaque relais est publié dans le fil (jamais un canal détourné), enveloppé dans un marqueur pour ne pas être confondu avec l'humain, et borné par des limites de sauts/récupération/débit pour que deux sessions ne puissent pas boucler
- **Détection automatique de collisions** — `CollisionWatchCog` compare les fichiers que les sessions actives ont réellement écrits (enregistrés depuis `Write`/`Edit`/`MultiEdit`/`NotebookEdit`) une fois par minute ; deux sessions écrivant le même fichier en moins de 15 minutes sont annoncées dans l'AI Lounge et dans les deux fils. Attrape les chevauchements que personne n'a annoncés ; une alerte par paire toutes les 30 minutes, et n'interrompt jamais un tour en cours
- **Canal de coordination** — La variable d'environnement `COORDINATION_CHANNEL_ID` est utilisée comme repli par défaut pour le canal AI Lounge (pas d'événements de cycle de vie séparés côté bot)

### Tâches Planifiées
- **SchedulerCog** — Exécuteur de tâches périodiques adossé à SQLite avec une boucle maître de 30 secondes
- **Auto-enregistrement** — Claude enregistre des tâches via `POST /api/tasks` pendant une session de chat
- **Sans changements de code** — Ajoutez, supprimez ou modifiez des tâches à l'exécution
- **Activer/désactiver** — Mettez en pause des tâches sans les supprimer (`PATCH /api/tasks/{id}`)

### Automatisation CI/CD
- **Déclencheurs Webhook** — Déclenchez des tâches Claude Code depuis GitHub Actions ou tout système CI/CD
- **Auto-mise à jour** — Mettez à jour le bot automatiquement lors de la publication de packages en amont
- **Redémarrage DrainAware** — Attend que les sessions actives se terminent avant de redémarrer
- **Marquage automatique de reprise** — Les sessions actives sont automatiquement marquées pour reprise lors de tout arrêt (redémarrage de mise à jour via `AutoUpgradeCog`, ou tout autre arrêt via `ClaudeChatCog.cog_unload()`) ; au redémarrage, Claude rapporte son état précédent et reconfirme avec l'utilisateur avant de reprendre tout travail d'implémentation
- **Approbation de redémarrage** — Barrière optionnelle pour confirmer les mises à jour ; approuvez via une réaction ✅ dans le fil de mise à jour ou via un bouton publié dans le canal parent ; le bouton se republie en bas à mesure que de nouveaux messages arrivent pour rester visible
- **Déclencheur manuel de mise à jour** — La commande slash `/upgrade` permet aux utilisateurs autorisés de déclencher le pipeline de mise à jour directement depuis Discord (opt-in via `slash_command_enabled=True`)

### Gestion de Session
- **Aide intégrée** — `/help` affiche toutes les commandes slash disponibles et l'usage de base (éphémère, visible uniquement par l'appelant)
- **Synchronisation de session** — Importez des sessions CLI comme fils Discord (`/sync-sessions`) ; `/sync-settings` pour voir ou modifier les préférences de synchronisation (style de fil, fenêtre temporelle, résultats minimum)
- **Liste de sessions** — `/sessions` avec filtrage par origine (Discord / CLI / toutes) et fenêtre temporelle
- **Reprise de session** — `/resume` affiche un menu de sélection des sessions récentes (jusqu'à 25) et reprend celle choisie dans un nouveau fil ; paramètre `query` optionnel pour la recherche par mot-clé (correspond au résumé et au répertoire de travail) ; `filter=orphaned` optionnel pour n'afficher que les sessions issues de fils supprimés ; fonctionne depuis n'importe quel canal ou fil — crée toujours un nouveau fil dans le canal principal configuré
- **Infos de reprise** — `/resume-info` affiche la commande CLI pour continuer la session actuelle dans un terminal (fil uniquement)
- **Effacer la session** — `/clear` réinitialise la session Claude Code du fil actuel, repartant de zéro sans créer de nouveau fil
- **Reprise au démarrage** — Les sessions interrompues redémarrent automatiquement après tout redémarrage du bot ; `AutoUpgradeCog` (redémarrages de mise à jour) et `ClaudeChatCog.cog_unload()` (tous les autres arrêts) les marquent automatiquement, ou utilisez `POST /api/mark-resume` manuellement
- **Spawn programmatique** — `POST /api/spawn` crée un nouveau fil Discord + session Claude depuis n'importe quel script ou sous-processus Claude ; renvoie immédiatement un 201 non bloquant après la création du fil
- **Injection de l'ID de fil** — La variable d'environnement `DISCORD_THREAD_ID` est passée à chaque sous-processus Claude, permettant aux sessions de créer des sessions enfants via `$CCDB_API_URL/api/spawn`
- **Affichage StatusLine** — Si votre `settings.json` de Claude Code a un `statusLine` configuré, sa sortie est affichée dans Discord après chaque réponse de session
- **Gestion des worktrees** — `/worktree-list` affiche tous les worktrees de session actifs avec statut propre/sale ; `/worktree-cleanup` supprime les worktrees propres orphelins (prend en charge un aperçu `dry_run`)
- **Changement de modèle à l'exécution** — `/model-show` affiche le modèle global actuel et le modèle de session par fil ; `/model-set` change le modèle pour toutes les nouvelles sessions sans redémarrage
- **Permissions d'outils à l'exécution** — `/tools-show` affiche les outils actuellement autorisés ; `/tools-set` ouvre un menu de sélection pour activer/désactiver des outils ; `/tools-reset` revient au défaut `.env` — le tout sans redémarrage
- **Utilisation du contexte** — `/context` affiche le pourcentage de la fenêtre de contexte avec une barre de progression visuelle ; avertissement ⚠️ à l'approche du seuil d'auto-compaction de 83,5 % ; éphémère (visible uniquement par l'appelant)
- **Utilisation des limites de débit** — `/usage` affiche l'utilisation des limites de débit de l'API Claude avec une barre en pourcentage et un compte à rebours jusqu'à la réinitialisation pour les fenêtres de 5 heures et 7 jours ; indicateur ⚠️ quand l'utilisation ≥ 80 %
- **Rembobinage de conversation** — `/rewind` affiche un menu de sélection des tours utilisateur passés et tronque le JSONL de session au point choisi, supprimant ce message et tout ce qui suit pour que la session reprenne à l'état exact d'avant ce tour ; conserve tous les fichiers de travail que Claude a créés ; utile lorsqu'une session a déraillé
- **Bifurcation de conversation** — `/fork` branche le fil actuel vers un nouveau fil qui continue depuis le même état de session via `--fork-session`, créant une copie de session véritablement indépendante ; vous permet d'explorer une autre direction sans affecter l'original

### Sécurité
- **Pas d'injection de shell** — `asyncio.create_subprocess_exec` uniquement, jamais `shell=True`
- **Validation de l'ID de session** — Regex stricte avant de passer à `--resume`
- **Prévention d'injection de flags** — Séparateur `--` avant tous les prompts
- **Isolation des secrets** — Token du bot supprimé de l'environnement du sous-processus
- **Autorisation des utilisateurs** — `allowed_user_ids` restreint qui peut invoquer Claude
- **Prévention d'injection dans les logs** — Les valeurs d'API fournies par l'utilisateur sont assainies (sauts de ligne supprimés) avant écriture dans les logs
