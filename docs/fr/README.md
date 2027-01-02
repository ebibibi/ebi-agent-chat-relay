# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Un poste de pilotage pour tous vos agents de développement.** Faites travailler côte à côte Claude Code, OpenAI Codex, des modèles locaux, pi et des agents AG-UI. Échangez avec eux depuis une console web dédiée sur ordinateur ou téléphone (avec connexion Entra ID), Discord ou Microsoft Teams. Confiez la coordination à un modèle puissant et l’exécution à des modèles moins coûteux. Intervenez quand une décision vous revient.

**[English](../../README.md)** | **[日本語](../ja/README.md)** | **[简体中文](../zh-CN/README.md)** | **[한국어](../ko/README.md)** | **[Español](../es/README.md)** | **[Português](../pt-BR/README.md)**

![Ebi AI Console, avec un agent sur Claude Opus qui coordonne des agents enfants sur Codex et un modèle local](../images/readme/console-family.png)

<sub>Toutes les captures de ce README utilisent des données fictives. Pour les reproduire, utilisez [`scripts/readme_screenshots.cjs`](../../scripts/readme_screenshots.cjs).</sub>

## Nouveautés de la [6.3](../releases/v6.3.0.md)

**Chaque matin, vous demandez la même chose à l’IA. Laissez-la commencer sans vous.** **🗓 Schedules** montre sur un seul écran ce qui va s’exécuter, ce qui a échoué et tous les résultats, chacun à un clic de sa conversation.

![L’écran Schedules : un échec à vérifier, les prochaines exécutions, les planifications et leurs résultats](../images/schedules/schedules.png)

- **Partez d’un modèle ou demandez simplement.** Dites « chaque jour ouvré à 9 h, résume les nouveaux tickets » dans une conversation, ou transformez en planification une conversation qui s’est bien passée. Les agents savent faire : la compétence est incluse.
- **Tous les jours, certains jours, toutes les quelques heures ou une seule fois.** Modifiez, suspendez, lancez une fois maintenant ou supprimez au même endroit.
- **Les échecs ne passent pas inaperçus.** Le menu compte ceux que personne n’a vérifiés.
- **Vos propres commandes aussi.** Exécutez un script à l’heure, avec une limite de temps, de nouvelles tentatives et un journal, sans IA. [Tâches privées](../private-jobs.md).
- **Tâches standard.** Activez la vérification des objectifs, ou **File notes** si vous possédez [Ebi Workspace](../console.md#optional-ebi-workspace) 2.5, facultatif.
- **Aucun serveur nécessaire pour commencer.** Les planifications s’exécutent tant que votre ordinateur est actif, et le travail manqué s’exécute une fois plus tard. Pour être à l’heure chaque jour, [gardez un ordinateur allumé](../always-on.md). [Guide](../schedules.md).

## Nouveautés de la [6.2](../releases/v6.2.0.md)

**Les conversations anonymisées fonctionnent désormais avec Codex, avec la connexion ChatGPT que vous avez déjà.** Aucune clé d’API ni facture séparée. Les noms présents dans les fichiers, la sortie des commandes et les programmes écrits par Codex sont remplacés sur votre ordinateur, puis rétablis dans la réponse. [Fonctionnement et limites](../anonymization.md#codex).

## Nouveautés de la [6.1](../releases/v6.1.0.md)

**Vous voulez le meilleur modèle pour travailler sur les documents d’un client, mais le nom de ce client ne doit pas quitter votre ordinateur.** Activez une seule fois 🛡️ l’anonymisation pour un contexte. Dans toutes ses conversations Claude Code, les noms sont remplacés sur votre ordinateur avant tout envoi au modèle, puis rétablis dans la réponse.

![Une conversation avec l’anonymisation activée : l’en-tête l’indique et en donne la raison, et la Console affiche les vrais noms](../images/guide/en/anonymize-conversation.png)

- **Pas seulement le message.** Les fichiers lus par l’agent, la sortie des commandes et les arguments des outils sont également couverts. Vos fichiers, vos commandes et la Console conservent les vrais noms.
- **Sur votre CPU.** Aucun GPU ni autre service n’est nécessaire. Installez le détecteur une seule fois avec `ccdb anonymize install` (environ 3 Go).
- **On, Off ou Inherit pour chaque contexte.** Vous voyez l’état et sa raison avant l’envoi. Si l’anonymisation ne peut pas fonctionner, rien n’est envoyé. [Guide](../anonymize-contexts.md).
- **Connaissez les limites.** La détection peut manquer des noms : ajoutez au dictionnaire ceux que vous connaissez. Les images, les fichiers PDF, la recherche web, les serveurs MCP et les autres moteurs sont indisponibles dans ces conversations. Codex fonctionne avec sa connexion ChatGPT. [Ce qui n’est pas protégé](../anonymization.md#what-it-does-not-protect-1).

## Nouveautés de la [6.0](../releases/v6.0.0.md)

**Vous avez terminé vingt fils aujourd’hui. Combien vous ont rapproché de ce qui compte ?** Les agents permettent d’abattre beaucoup de travail, y compris du travail qui ne mène nulle part où vous voulez aller. Utilisez les [objectifs](goals.md) pour ce que vous voulez voir réalisé dans six mois, dans quelques années ou dans votre vie, et vérifiez si vos journées vous en rapprochent. Une tâche isolée n’a pas besoin d’objectif.

![Objectifs : la part de vos conversations ayant servi un objectif sur 7 et 30 jours, et chaque objectif avec son projet, son jalon et sa prochaine action](../images/guide/en/goals-activity.png)

- **🧭 Des objectifs sans extension.** Enregistrez vos objectifs et ce qui indique qu’ils sont atteints, puis choisissez **Plan with AI** ou **💬 Talk to AI**. Les conversations lancées depuis un objectif y restent associées. Aucune extension ni aucun planificateur externe n’est nécessaire. [Démarrer avec la Console seule](goals.md#démarrer-avec-la-console-seule).
- **Voyez quels objectifs requièrent votre attention maintenant.** L’écran Goals et l’accueil de Secretary présentent jusqu’à trois objectifs à l’arrêt, dont une date est dépassée ou auxquels il manque un élément, chacun avec la raison et une prochaine étape. Des règles fixes les repèrent, sans IA. [Fonctionnement](goals.md#voir-ce-qui-requiert-votre-attention-maintenant).
- **🧭 Prenez le temps de réfléchir à vos objectifs.** Repensez les objectifs eux-mêmes avec l’IA sur un écran épuré. Elle pose une question à la fois et a pour consigne de ne lancer aucun autre travail. [Fonctionnement](goals.md#prendre-le-temps-de-réfléchir-à-vos-objectifs).
- **Voyez où est allée votre attention.** Connectez une note des objectifs, par exemple celle de l’[Ebi Workspace](../console.md#optional-ebi-workspace) facultatif, pour classer les conversations sous vos objectifs, voir les parts sur 7 et 30 jours et repérer les objectifs délaissés. **Review goals with AI** propose ce sur quoi vous concentrer ou ce qu’il faut abandonner cette semaine. C’est vous qui décidez.
- **⚙️ Tâches standard.** Sous **Schedules**, lancez la [vérification de cohérence des objectifs](../routines.md) une fois ou chaque jour. Elle n’appelle aucun modèle. Les opérateurs peuvent enregistrer des tâches de confiance, que vous pouvez lancer, suspendre et relancer. [Guide](guide/automation.md#planifications-intégrées-dans-la-console).
- **📣 Destinations sociales par réseau.** Choisissez une langue, ou deux dans une même publication, et ajoutez vos propres consignes pour chaque réseau. [Guide](guide/features.md#publier-sur-les-réseaux-sociaux-depuis-la-saisie-rapide).
- **ℹ️ About this Console** affiche la version en cours d’exécution, les notes de version, le guide et le formulaire de ticket.
  **⏱ Load times**, dans ce panneau, indique le temps d’ouverture de la console et les routes d’API lentes. [Guide](../console.md#how-long-the-console-takes).

Vous passez d’une version 5.x ? Lisez les [étapes de mise à niveau et de retour arrière](../releases/v6.0.0.md#upgrade-from-5x).

## Pourquoi utiliser le relais ?

| | |
|---|---|
| 🖥️ **Une interface graphique conçue pour superviser les agents** | Ebi AI Console regroupe tous les fils sur un écran et les classe selon *la personne ou l’agent qui doit agir*. Elle indique la prochaine étape et permet de répondre, de joindre des fichiers, de changer de modèle, de suspendre ou d’arrêter le travail sans ouvrir de terminal. |
| 📱 **Plusieurs interfaces** | Discord, Microsoft Teams ou la console web dédiée, séparément ou simultanément dans un seul processus. Intégrez le relais au locataire Teams de votre équipe et connectez-vous à la console avec Entra ID, Google, tout fournisseur OIDC ou des clés d’accès. |
| 🔀 **Plusieurs outils** | Choisissez Claude Code, OpenAI Codex, un modèle local, la CLI pi ou un agent AG-UI pour chaque conversation. Vous pouvez en changer en cours de route sans perdre le fil. |
| 💸 **Plusieurs agents et des coûts maîtrisés** | Un agent coordinateur utilise votre meilleur modèle et délègue à des agents enfants sur des modèles moins chers ou au forfait. Le tri utilise votre modèle le moins cher. Vous exploitez ainsi vos abonnements actuels. |
| 🛡️ **Travail parallèle sans conflit** | Chaque session dispose de son propre arbre de travail Git, voit ce que font les autres et réserve les ressources qu’elle utilise. Dix agents sur un dépôt sans écraser le travail des autres. |

---

<a id="whats-new-in-v5"></a>

## 🖥️ Ebi AI Console — supervisez les agents sans surveiller les terminaux

![Vue Focus où la console choisit la prochaine action et affiche le brouillon de réponse de l’agent](../images/readme/console-focus.png)

Lancer plusieurs agents est facile. Suivre leur travail l’est moins. La console répond d’abord à une question, **« Que dois-je faire maintenant ? »**

- **Objectifs du Workspace** — Saisissez la demande dans le même champ que dans Focus. Sélectionnez un objectif pour y rattacher la tâche. Cochez **AI starts right away** pour lancer le travail dès l’envoi ou laissez la case vide pour enregistrer une tâche à faire. Choisissez **Social destinations** sous **⚙️ Settings** dans la barre latérale ou via la roue dentée à côté de **Post to social networks**. Pour chaque réseau, choisissez une langue, ou deux dans une même publication (par exemple **English → Japanese**), et ajoutez vos propres consignes avec ✏️. La console conserve les paramètres sur tous vos appareils. Cochez la case pour cette seule demande et confirmez le texte d’origine, le nombre de pièces jointes, les destinations, les langues et les consignes. Au début du travail, l’agent publie via ses intégrations existantes. Consultez les résultats dans le fil. Dans **Goals and outcomes**, répondez aux cartes de décision sous les critères de réussite de chaque objectif. Sélectionnez **All** dans le filtre par axe pour afficher **Unlinked decisions**, les décisions sans objectif associé. Dans **Goal tree**, choisissez **Reconcile all goals** sous **AI review and next steps**. Confirmez pour mettre à jour la progression et les tâches de tous les objectifs, même dans une vue filtrée. Sélectionnez **Review goals with AI** et confirmez pour lancer une conversation décomptée de votre quota habituel. L’agent examine les travaux récents, suggère les priorités et les reports et demande votre accord avant de modifier la note des objectifs. Le tableau affiche le rapport daté et un lien vers la conversation. Modifier la note masque le rapport précédent couvrant plusieurs projets. Si vous activez les bilans quotidiens, le tableau affiche aussi jusqu’à trois bilans récents. Développez **Dates and focus** pour voir jusqu’à deux objectifs actifs sélectionnés selon la date et les priorités enregistrées, sans appel à l’IA. Ouvrez un objectif pour voir les critères d’achèvement, l’échéance, les jalons et les tâches Workspace associées. Vous pouvez ouvrir le fil d’une tâche, la déléguer, la cocher ou ajouter une autre tâche. Les tableaux de bord mentionnés dans la note apparaissent sous forme de liens. Les statistiques sur 7 et 30 jours mesurent la part des fils rattachés à des objectifs. Elles ne mesurent ni le temps passé ni l’avancement.
- **Vue Focus** — Un modèle économique sans outils lit chaque fil qui a évolué et indique sa priorité, son échéance, la prochaine étape et les éventuelles contraintes de lieu (📍 bureau, domicile). Votre prochaine action reste épinglée en haut. Les valeurs saisies manuellement ont toujours priorité.
- **Modes Focus** — 🎯 Affichez un fil en plein écran ou 🔁 traitez dans l’ordre tout ce qui vous attend. Dès l’envoi, le fil suivant s’ouvre. Une estimation du temps nécessaire par élément (⚡ rapide / ⏱ court / 🧘 approfondi) permet de traiter seulement les plus rapides quand vous avez cinq minutes.
- **Fenêtre séparée** — 🪟 Gardez un fil dans sa propre fenêtre, par exemple sur un second écran, pendant que la console passe à la suite. La diffusion en direct et l’envoi fonctionnent comme dans la fenêtre principale.
- **Classement selon qui doit agir** — ❓ en attente de votre réponse, 👀 à vérifier, 📋 à faire par vous, ⚠️ échec, en cours, inactif, terminé. Les agents signalent les résultats via le relais et le tableau reste à jour sans relance. Un tour qui se termine sans prochaine étape donne lieu à une seule relance de l’agent, puis, si cela ne suffit pas, à une carte pour vous. Voir [Comment un tour se termine](../turn-endings.md).
- **Réponse en un geste** — Quand un agent a besoin de vous, il envoie une carte de décision avec des options aux effets explicites, une valeur à saisir (date, nombre…), plusieurs cases à cocher ou une réponse libre, ainsi qu’une note d’une ligne. Un geste suffit pour que l’agent continue sans redemander. Répondez en fin de conversation ou dans le panneau de suivi. Les deux vues affichent la note pendant la saisie. Le relais accepte toutes les cartes et corrige les erreurs de format. Les agents les envoient avec `ccdb-ask`. Voir [docs/decision-cards.md](../decision-cards.md).
- **Actions sur place** — Répondez avec des pièces jointes, prévisualisez images, Markdown, HTML, CSV et journaux dans le fil, profitez de l’autocomplétion des commandes slash et des compétences, puis ⏸ suspendez, ■ arrêtez ou ▶ reprenez le travail en cours.
- **Suivi des coûts** — L’en-tête affiche les quotas sur cinq heures et sur la semaine pour Claude et Codex. Chaque fil indique le taux de remplissage de sa fenêtre de contexte (🧠 41 %).
- **Saisie immédiate** — Notez une tâche et un agent s’y met aussitôt dans une conversation gérée par la console, sans application de messagerie.
- **Recherche, partage et clôture groupée** — Cherchez dans les conversations, copiez les liens des fils et terminez plusieurs fils à la fois. Terminer un parent termine aussi ses enfants. Vous pouvez aussi passer en revue [un par un](../console.md#confirming-completion-candidates-one-by-one), en plein écran, d’une touche ou d’un balayage, ceux que les agents estiment terminés. Ou [laissez l’IA vérifier](../console.md#letting-the-ai-check-and-complete) les fils à l’arrêt et les candidats à la clôture : elle termine ceux où il ne reste rien à faire et indique ce qui reste dans les autres.
- **[Pages du tableau](../console-pages.md#board-pages-development-preview)** — Activez **🧪 Development preview → 🧩 Board pages** pour voir les chiffres, arborescences, textes et liens que publient les agents ou scripts en JSON via `PUT /api/pages/{slug}/board`.
- **[Disposition Kanban](../console.md#kanban-layout-development-preview)** — Activez **🧪 Development preview → Kanban** pour afficher une liste de travail en colonnes par statut, section, projet ou objectif, et terminer ou reporter un travail depuis sa carte.
- **[En-tête compact pour téléphone](../console.md#compact-phone-header-development-preview)** — Activez **🧪 Development preview → 📱 Compact phone header** pour donner à la liste plus de place sur l’écran du téléphone.
- **[Apparence Fluent 2](../console.md#fluent-2-appearance-development-preview)** — Activez **🧪 Development preview → Fluent 2 appearance** pour essayer une palette sombre neutre où la sélection ressort mieux.
- **[Ask AI](../console.md#ask-ai-a-short-question-without-a-thread-development-preview)** — Activez **🧪 Development preview → Ask AI**, puis appuyez sur **Alt+Q** pour poser une question courte sans démarrer de fil.
- **[Diagrammes draw.io](../drawio.md)** — Connectez un éditeur draw.io que vous hébergez pour modifier des fichiers `.drawio` dans la console et demander des changements à l’IA du fil (aperçu de développement).

<img src="../images/readme/console-mobile.png" alt="La console sur téléphone" width="260" align="right">

**Sur téléphone aussi.** Installez la console sur l’écran d’accueil. La version mobile garde la zone de saisie à portée de main. Depuis le train, vérifiez le travail des agents, répondez à la question qui les bloque et laissez-les continuer.

**Sécurité par défaut.** La console exige toujours une authentification. Elle propose d’emblée les clés d’accès (WebAuthn) et, en option, Microsoft Entra ID, Google ou tout fournisseur OIDC, Cloudflare Access et une liste d’adresses électroniques autorisées. L’API JSON sous `/console/api` définit le contrat que respecte notamment le client web fourni.

La console est facultative. Elle n’écoute sur aucun port tant que `CCDB_CONSOLE_PORT` reste indéfini. Elle peut aussi être votre seule interface, sans compte Discord (voir le [démarrage rapide](#-quick-start--the-console-in-2-minutes)). Guide complet dans [docs/console.md](../console.md).

<br clear="right">

---

<a id="whats-new-in-v4"></a>

## 📱 Plusieurs interfaces — échangez avec vos agents dans vos applications habituelles

Choisissez indépendamment l’interface et l’agent. Toutes les combinaisons fonctionnent. Un processus du relais peut servir plusieurs interfaces à la fois (`CCDB_FRONTENDS=discord,teams,console`) avec les mêmes sessions, le même planificateur et la même API.

| Interface × moteur | Claude Code | OpenAI Codex | Local (Ollama, etc.) | pi | AG-UI | Antigravity |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Ebi AI Console** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Discord** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Microsoft Teams** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Ebi AI Console** — L’interface graphique dédiée présentée ci-dessus fonctionne sur ordinateur et téléphone. Elle suffit à elle seule, sans compte de messagerie.
- **Discord** — Un fil par session, des réactions emoji pour l’état et des commandes slash. C’est le moyen le plus rapide de démarrer sur un serveur personnel.
- **Microsoft Teams** — Intégrez les agents au locataire Microsoft 365 de votre organisation. Un petit service public reçoit les activités Bot Framework. L’hôte privé des sessions les récupère uniquement par des connexions sortantes. La machine des agents n’ouvre donc aucun port entrant. [Guide de configuration](../teams-setup.md) · [modèle de sécurité](../teams-relay.md).
- **Connexion Entra ID** — En complément des clés d’accès, la console accepte Microsoft Entra ID (ou Google, tout fournisseur OpenID Connect, Cloudflare Access) avec une liste d’adresses autorisées. [Authentification de la console](../console.md#optional-sign-in-with-google-entra-id-or-any-openid-connect-provider).

---

## 🔀 Plusieurs outils — une seule interface pour toutes les CLI d’agents

Le relais lance les **CLI officielles** comme sous-processus. Chaque agent conserve ses outils, ses compétences, sa mémoire et les instructions du projet. Vous utilisez vos connexions existantes et le relais ne voit jamais de clé API.

- **Choix par conversation** — `/backend`, `/model` et `/effort` (ou le sélecteur au-dessus de la réponse) modifient l’agent dès le tour suivant. Les listes de modèles sont détectées en direct, donc un modèle sorti ce matin est disponible sans mise à jour du relais.
- **Passage de relais sans repartir de zéro** — Les identifiants de session ne sont pas portables entre CLI. Lors d’un changement, le relais transmet la transcription au nouvel agent et la conversation continue.
- **Exécution locale si nécessaire** — Le moteur `local` lance Codex sur un modèle hébergé sur votre matériel. Il refuse de démarrer si la CLI risque encore de contacter son fournisseur. `/ollama` gère les modèles.
- **Consultation externe sécurisée** — `/ask` envoie une question isolée et anonymisée à un modèle externe.

Pour en savoir plus, consultez le [guide des moteurs](../backends.md) · [moteur local](../local-backend.md) · [pi](../pi-backend.md) · [AG-UI](../agui-backend.md) · [escalade](../escalation.md).

---

## 💸 Plusieurs agents et des coûts maîtrisés

Certaines tâches se passent de votre modèle le plus cher. Le relais vous laisse choisir **quel modèle réfléchit et lequel écrit**.

- **Réglez séparément le coordinateur et ses enfants.** Une conversation parente sur Claude Opus, par exemple, découpe le travail et le délègue à des fils enfants sur Codex, un modèle Claude plus petit ou un modèle local. Fixez les valeurs par défaut des enfants pour tous les fils ou par parent depuis la console.
- **Gardez le travail délégué en vue.** Le panneau *Delegated work* du parent présente l’état et le dernier rapport de chaque enfant. Vous échangez avec le coordinateur, qui dirige les enfants.
- **Répartissez la charge entre abonnements.** Claude et Codex ont des quotas distincts. En utilisant l’un pour le coordinateur et l’autre pour les exécutants, vous exploitez les deux forfaits en parallèle sans en épuiser un. Les [groupes de comptes](../account-pools.md) peuvent alterner les connexions. Ils contiennent uniquement les comptes du propriétaire de l’instance. Ne faites jamais passer les tours d’une personne par la licence d’une autre ([ADR-0013](../adr/0013-keep-the-relay-an-interface-layer.md)).
- **Confiez la gestion courante au modèle le moins cher.** Pour le tri, la console utilise le modèle le moins cher du moteur (Haiku pour Claude, le moins cher du catalogue pour Codex), en un seul appel sans outils.
- **Associez les tâches planifiées à un modèle.** Un petit modèle peut effectuer les audits et synthèses nocturnes pendant que les échanges interactifs gardent le grand modèle.
- **Ajustez en direct la limite de sessions simultanées** pour maîtriser le nombre d’agents actifs et la facture.

```text
Ship storefront v2.0              Claude Opus 5.5     manager: plans, reviews, asks you
 ├─ Implement checkout flow       Codex gpt-6.1-sol   running
 ├─ Write E2E tests               Codex gpt-6.1-sol   running
 ├─ Security review of PR #128    Codex gpt-6.1-sol   done
 └─ Update API reference          Local gpt-oss:120b  waiting for your review
```

---

## 🛡️ Des sessions parallèles en toute sérénité

Chaque conversation correspond à une session d’agent isolée et persistante. Le relais fournit à chacune les mêmes moyens de coordination, quel que soit le moteur.

1. **Isolation des arbres de travail** — Chaque session reçoit pour consigne de créer un arbre de travail Git et de ne jamais toucher au répertoire principal. Si le Workspace utilise Git, le relais [vérifie aussi les notes de session](../vault-guard.md) à la fin du tour. Si un tour laisse de nouvelles notes non enregistrées ou non livrées, le même agent reçoit une seule relance automatique pour terminer leur enregistrement. La conversation n’affiche aucun avertissement Git.
2. **Registre des sessions actives** — Les sessions voient lesquelles sont en cours et où elles travaillent.
3. **AI Lounge** — Dans cet espace commun, les sessions annoncent leurs intentions avant d’agir et consultent les annonces avant les opérations perturbatrices comme les redémarrages ou les envois forcés.
4. **Réservation de ressources** — Une session réserve le dépôt, le ticket ou le fichier qu’elle s’apprête à modifier. Une seconde session se voit refuser la réservation pour éviter les doublons.

```
Thread A (feature)    ──→  Claude Code  (worktree-A)  ─┐
Thread B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Thread C (docs)       ──→  local model  (worktree-C)  ─┘    "A: auth refactor in progress"
                                                             "B: PR #42 review done (codex)"
                                                             "C: updating README"
```

Le relais propose aussi un **planificateur** de tâches récurrentes, des **attentes de CI** qui libèrent la place jusqu’à la fin du pipeline, la **reprise au démarrage** après redémarrage, une **API REST** pour lancer des sessions et leur envoyer des messages depuis des scripts et la CI, et des **environnements d’exécution** (bubblewrap, conteneurs, SSH) isolant l’agent au niveau du système. Voir [Possibilités](guide/features.md).

---

<a id="-quick-start--the-console-in-2-minutes"></a>

## ⚡ Démarrage rapide — la console en 2 minutes

La console web seule suffit, sans Discord, Teams ni jeton de bot. Il vous faut Python 3.12 ou ultérieur, [uv](https://docs.astral.sh/uv/) et au moins une CLI d’agent déjà connectée (`claude`, `codex`, …).

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

Par défaut, les agents démarrent dans cette copie du dépôt et lisent donc aussi les instructions de ce projet destinées aux développeurs. Pour les faire travailler dans votre propre dossier, créez-le et ajoutez `CCDB_WORKING_DIR=/path/to/folder` à `.env`.

Ouvrez <http://localhost:8100>, saisissez le code de configuration à usage unique affiché dans le journal, enregistrez une clé d’accès et notez votre première tâche. Vous voulez aussi Discord ? Lancez `uv run ccdb setup`. L’assistant liste vos salons et écrit `.env` pour vous. Suivez le guide **[Prise en main](guide/getting-started.md)**.

---

## 📚 Documentation

| Guide | Contenu |
|---|---|
| **[Prise en main](guide/getting-started.md)** | Bot Discord, assistant de configuration, systemd, Cogs personnalisés, configuration, modes d’autorisation, Microsoft Teams |
| **[Possibilités](guide/features.md)** | Sessions parallèles, AI Lounge, réservations, relais entre sessions, API d’ingestion, changement de moteur, groupes de comptes, bacs à sable |
| **[Référence des fonctionnalités](guide/reference.md)** | Vue d’ensemble des fonctionnalités de discussion, coordination, planification, CI/CD, sessions et sécurité |
| **[Automatisation, planificateur et API REST](guide/automation.md)** | Exemples GitHub Actions, tâches planifiées, mise à niveau automatique, API REST |
| **[Planifications](../schedules.md)** · [Les garder actives](../always-on.md) · [Tâches privées](../private-jobs.md) | Le travail qui démarre tout seul : pour l’IA, vos propres commandes, et s’il vous faut un ordinateur toujours allumé |
| **[Architecture et historique](guide/architecture.md)** | Articulation des composants, principes de conception, tests et réalisation du projet |
| [Ebi AI Console](../console.md) · [Moteurs](../backends.md) · [Configuration de Teams](../teams-setup.md) | Guides détaillés |
| [Sécurité](../SECURITY.md) · [Environnements d’exécution](../execution-environments.md) · [Décisions d’architecture](../adr/) | Justification des choix |

Avec Discord, les tâches reçues par ingestion conservent `ccdb-answer.md` comme pièce jointe de référence et fournissent une copie identique `ccdb-answer.txt` pour les aperçus en texte brut. Les exécutions sans interface de la console renvoient leur réponse par interrogation périodique avec `result_id`. Consultez le [guide de l’API d’ingestion](guide/features.md).

---

## 🤝 Contributions — humains et agents sont les bienvenus

Ce projet est **écrit par des agents IA sous direction humaine**. Le code, les tests et la documentation proviennent intégralement de Claude Code ([récit](guide/architecture.md#how-this-project-was-built)). C’est donc l’occasion d’essayer de contribuer avec votre propre Claude Code ou Codex. Les PR des humains et des agents sont également bienvenues.

- 🌱 **Première PR ?** Choisissez un ticket portant l’étiquette [`good first issue`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/good%20first%20issue) ou [`help wanted`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/help%20wanted).
- 🌍 Les **traductions** du README et des guides (chinois, coréen, espagnol, portugais, français) sont toujours appréciées.
- 🐛 **Vous utilisez macOS ou Windows ?** La production tourne sous Linux. Vos [rapports de bogues](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=bug_report.md) sont précieux.
- 💡 Présentez vos **idées** dans une [demande de fonctionnalité](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=feature_request.md).

Les pull requests externes sont bienvenues, **sans DCO ni CLA** à signer. Les contributions sont sous licence MIT comme le reste du projet. Chaque pull request clôt un ticket, la CI démarre dès qu’un responsable autorise l’exécution et chaque fusion déclenche automatiquement une publication.

Une commande suffit pour l’installation (`uv sync --dev`). Consultez **[CONTRIBUTING.md](CONTRIBUTING.md)** pour les étapes du fork à la publication. Signalez les problèmes de sécurité [en privé](../../.github/SECURITY.md), jamais dans les tickets.

---

## 👤 À propos de l’auteur

**Masahiko Ebisuda** ([@ebibibi](https://github.com/ebibibi)), Microsoft MVP Azure Hybrid & Windows Server pendant 14 années consécutives, a conçu ce relais. Il délègue à une équipe d’agents IA au lieu de diriger une équipe humaine et utilise cet outil tous les jours.

- 📺 YouTube — [胡田昌彦 / Windows, Azure, M365, 生成AI](https://www.youtube.com/@ebibibi) (en japonais, plus de 11 000 abonnés)
- 🌐 Site web — [ebisuda.net](https://ebisuda.net)

---

## ⭐ Historique des étoiles

Si le relais vous fait gagner du temps, une étoile aidera d’autres personnes à le découvrir.

[![Star History Chart](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

*Auparavant Claude Code Discord Bridge, puis Claude & Codex Discord Bridge, voir [ADR-0001](../adr/0001-adopt-ebi-agent-chat-relay.md). Tous les identifiants existants fonctionnent encore. Le paquet est `claude-code-discord-bridge` et la commande `ccdb`. Notes de version [v6.3.0](../releases/v6.3.0.md) · [v6.2.0](../releases/v6.2.0.md) · [v6.1.0](../releases/v6.1.0.md) · [v6.0.0](../releases/v6.0.0.md) · [v5.1.0](../releases/v5.1.0.md) · [v5.0.0](../releases/v5.0.0.md) · [v4.0.0](../releases/v4.0.0.md) · [CHANGELOG](../../CHANGELOG.md).*

> **Avertissement.** Ce projet indépendant n’est ni affilié à Anthropic ou OpenAI, ni approuvé par ces sociétés, ni officiellement lié à elles. « Claude » et « Claude Code » sont des marques d’Anthropic, PBC. « OpenAI », « Codex » et « ChatGPT » sont des marques d’OpenAI. Cet outil open source indépendant communique avec les CLI Claude Code et OpenAI Codex.

## Licence

MIT
