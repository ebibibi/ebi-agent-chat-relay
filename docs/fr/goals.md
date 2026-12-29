# Les objectifs dans la Console

Quand des agents terminent du travail toute la journée, il est facile de rester occupé tout en passant à côté de l’essentiel. Les objectifs vous aident à le vérifier. Notez ce que vous voulez atteindre dans six mois, dans quelques années ou dans votre vie, puis regardez si votre travail quotidien vous en rapproche. Une tâche isolée n’a pas besoin d’objectif : demandez-la simplement dans une conversation.

Un bon rythme consiste à y consacrer dix minutes une fois par semaine : regardez quels objectifs ont reçu de l’attention, choisissez ce sur quoi vous concentrer et abandonnez ce qui ne sert aucun d’eux. La Console seule conserve vos objectifs et les conversations que vous lancez depuis eux. Le classement des autres conversations sous les objectifs, les parts sur 7 et 30 jours et l’examen par l’IA nécessitent une [note des objectifs connectée](#connecter-un-workspace-facultatif).

![Objectifs avec une note des objectifs : la part de vos conversations ayant servi un objectif sur 7 et 30 jours, et chaque objectif avec son projet, son jalon et sa prochaine action](../images/guide/en/goals-activity.png)

<sub>Toutes les captures de cette page utilisent des données fictives. Pour les reproduire, utilisez
[`scripts/docs_screenshots/run.sh`](../../scripts/docs_screenshots/run.sh).</sub>

| | Console seule | Avec une note des objectifs |
|---|---|---|
| Emplacement des objectifs | La base de données des paramètres de la Console | Une note Markdown de votre choix |
| Enregistrer, modifier et marquer les objectifs comme atteints | ✅ | ✅ (modifie la note) |
| Plan with AI, Talk to AI, conversations associées | ✅ | ✅ |
| Prendre le temps de réfléchir à vos objectifs : une conversation au calme sur les objectifs eux-mêmes | ✅ dès qu’un objectif est enregistré ; vous saisissez les changements convenus | ✅ écrit les changements convenus dans la note |
| Classer les autres conversations sous les objectifs | — | ✅ selon votre choix, le projet, le parent ou le contexte |
| Objectifs à l’arrêt, dates dépassées et prochaine étape, sans IA | ✅ | ✅ aussi les jalons, tâches et indicateurs |
| Parts sur 7 et 30 jours, objectifs délaissés | — | ✅ |
| Examen des priorités par l’IA, arborescence des objectifs, jalons | — | ✅ |
| Nécessite une extension ou un planificateur | Non | Non. Un dossier de notes Markdown suffit ; [Ebi Workspace](../console.md#optional-ebi-workspace) peut en fournir un |

## Voir ce qui requiert votre attention maintenant

**Goals that need you now** figure en tête de l’écran Goals et apparaît sur l’accueil de Secretary. Cette section présente jusqu’à trois objectifs, la raison de leur présence et une étape pour faire avancer chacun d’eux. Sur l’écran Goals, les autres se trouvent sous **more**. Filtrer par domaine masque cette section. La liste est établie à partir de vos données selon des règles fixes. Elle n’utilise jamais l’IA et ne lance jamais de travail d’elle-même.

| Ce qu’elle repère | Ce que fait le premier bouton |
|---|---|
| L’échéance de l’objectif est dépassée | Modifier l’objectif |
| Un jalon a dépassé sa date, ou des données sont plus anciennes que leurs conversations | Mettre à jour les données de l’objectif avec l’IA, après confirmation. Dans la liste simple, un jalon en retard demande plutôt une prochaine étape à l’IA |
| Une tâche est en retard | L’exécuter, demander la marche à suivre ou ouvrir sa conversation |
| Une conversation est terminée, mais sa tâche est toujours ouverte | Marquer la tâche comme terminée, sans IA |
| Toutes les conversations d’un objectif de la Console sont terminées | Planifier la prochaine étape ou marquer l’objectif comme atteint |
| Aucune conversation associée n’a avancé depuis 14 jours, ou rien n’a été lancé | Lancer la tâche suivante ou demander une prochaine étape à l’IA. Pour un objectif de la Console, ouvrir la conversation inactive ou planifier avec l’IA |
| Il manque une prochaine action, des critères d’achèvement, la valeur d’un indicateur ou une date | Compléter vous-même ou avec l’IA |

Choisissez **Later** pour reporter un objectif de 7 jours, ou de 30 jours s’il manque une information ou si une donnée n’est plus à jour. Il revient plus tôt si ses dates, ses tâches ou ses conversations changent. Une fois un travail lancé depuis une carte, l’objectif ne peut réapparaître qu’au bout de trois jours.

Si votre dossier de notes dispose d’une [file de livraison](../workspace-delivery.md), la section indique aussi combien de mises à jour de notes ne sont pas encore arrivées, combien se sont arrêtées et demandent une vérification, et depuis quand. Tant qu’elles ne sont pas arrivées, cet écran affiche l’ancien texte. Consultez ces informations avant de relancer la même mise à jour.

Les jalons, les tâches et les indicateurs nécessitent une note des objectifs. Les deux vérifications qui comparent les notes aux conversations nécessitent aussi la disposition en arborescence des objectifs. Les tâches en retard ont leur propre liste sur l’accueil de Secretary, qui ne les affiche donc pas ici.

## Prendre le temps de réfléchir à vos objectifs

**🧭 Take time with your goals**, en haut de l’écran Goals, ouvre une conversation sur les objectifs eux-mêmes : ce que vous avez fait, ce qui avance, ce qui vient ensuite et si chaque objectif est toujours le bon. Le menu, les listes et les commandes du fil disparaissent, et les autres fils n’émettent aucun signal sonore dans cette fenêtre.

L’IA lit d’abord vos données, puis pose une question à la fois. Elle a pour consigne de ne lancer aucun autre travail. Un bug, une tâche ou une idée qui surgit rejoint une liste de points mis de côté, même si vous demandez de vous en occuper sur-le-champ. Le relais refuse aussi d’ouvrir des fils enfants depuis cette conversation. La règle sur les modifications est une consigne donnée à l’IA, pas un verrou technique.

Vous pouvez garder un objectif tel quel, noter une progression, ou modifier, ajouter, mettre en pause ou abandonner un objectif. L’IA montre la formulation avant et après, puis l’écrit dans votre note des objectifs une fois que vous êtes d’accord. Pour les objectifs conservés par la Console seule, elle vous donne la formulation à saisir avec **Edit**.

Quand vous dites vouloir arrêter, l’IA fait un résumé et demande s’il faut consigner la liste des points mis de côté. Ensuite, **✅ End this session** marque la conversation comme terminée. **✕ Full console** (ou Échap) ramène l’écran normal sans y mettre fin. Tant que vous n’y avez pas mis fin, le bouton de l’écran Goals affiche **🧭 Continue the last session**, et **Start afresh** en ouvre une nouvelle.

Pour un rapport écrit avec des propositions plutôt qu’une conversation, utilisez [Review goals with AI](#revoir-les-priorités).

## Ouvrir et configurer les objectifs

Choisissez **🧭 Goals** en haut du menu, appuyez sur **g → o** ou accédez à `/#goals`. Les anciens liens `/#page/goals-preview` et les préférences enregistrées dans le navigateur restent valables. Si l’URL ne précise aucune vue, la Console ouvre le tableau d’accueil choisi. À défaut ou si celui-ci est indisponible, elle ouvre les objectifs.

### Démarrer avec la Console seule

1. Sous **Console goals**, choisissez **＋ Add goal**. Saisissez ce que vous voulez obtenir sur plusieurs mois ou années, comment vous saurez que vous y êtes et, si vous le souhaitez, une échéance. Par exemple, « L’informatique du bureau fonctionne sans moi » est atteint quand « je prends deux semaines de congé et personne n’a besoin de m’appeler ».

   ![Le formulaire Add goal : un titre et la définition de l’objectif atteint](../images/guide/en/goal-add.png)
2. Choisissez **Save**. Toute personne utilisant cette Console peut voir et modifier ces objectifs. L’enregistrement ne lance aucun travail de l’IA. Après un redémarrage, rouvrez les objectifs pour retrouver les mêmes enregistrements dans la base de données des paramètres de la Console.

   ![Trois objectifs de la Console, chacun avec Edit, Mark achieved, Talk to AI et Plan with AI](../images/guide/en/goals-console.png)
3. Choisissez **Plan with AI** et confirmez pour lancer une conversation avec vos autorisations et votre quota habituels. L’invite comprend le titre et les critères d’achèvement et demande un plan avant toute action. Cette consigne ne restreint pas les outils.

   ![Plan with AI ouvre une conversation qui propose un plan et attend votre accord](../images/guide/en/goal-plan-thread.png)

   Pour poser votre propre question ou donner votre propre consigne, utilisez **💬 Talk to AI**. Votre message part avec le titre et les critères d’achèvement.

   ![Talk to AI : rédigez votre propre question sur l’objectif et lancez la conversation](../images/guide/en/goal-talk.png)

   Dépliez l’objectif (▸) pour voir et rouvrir les conversations associées. La ligne indique combien sont terminées et signale une échéance dépassée. Ce nombre est une mesure d’activité, pas de progression : vous seul pouvez marquer l’objectif comme atteint. Dès qu’un objectif a une conversation associée, **Plan with AI** devient **Plan the next step with AI**. La nouvelle conversation reçoit alors les titres de dix conversations terminées au maximum.

   ![Un objectif déplié liste les conversations lancées depuis lui](../images/guide/en/goals-console-linked.png)
4. Utilisez **Edit** pour modifier l’enregistrement. Confirmez **Mark achieved** quand les critères sont remplis. **Reopen** annule ce changement. Actualisez la page avant de réessayer une action dont les données ont changé.

Le tableau prend en charge 100 objectifs de la Console, objectifs terminés compris, avec des titres de 160 caractères et des critères de 480 caractères au maximum. Chaque objectif affiche jusqu’à dix conversations associées. Conservez la base de données des paramètres lors des mises à niveau. Aucun Workspace, coffre, planificateur ni aperçu Board pages n’est nécessaire.

Pour vérifier s’il reste du travail en cours après avoir marqué des objectifs comme atteints, lancez la
[vérification de cohérence des objectifs](../routines.md#check-a-goal-without-starting-ai) dans Automation.

### Connecter un Workspace facultatif

Les objectifs existants de la Console restent dans leur propre section. Connecter une note ne les copie ni ne les fusionne jamais. Les sections suivantes décrivent les objectifs stockés dans une note.

Configurez Ebi Workspace. Si la Console était déjà en cours d’exécution, ouvrez **Ebi Workspace** et choisissez **Check connection**. Indiquez ensuite le chemin de la [note des objectifs](../console.md#goals) dans le coffre. **＋ Add goal** écrit dans cette note. Pour filtrer par domaine, regroupez les numéros des objectifs au début de la note.
Chaque titre `###` correspond à un objectif. Les lignes **Done when**, **Due**, **Metric** et **Projects** sont lues d’après leur libellé.

![Une note des objectifs : chaque titre est un objectif avec les lignes Done when, Due, Metric et Projects](../images/guide/en/note-viewer.png)

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Vérifiez les groupes après toute renumérotation. Sélectionnez **All** pour retrouver le rapport global de l’IA.

## Définir les critères de réussite

**Goals and outcomes** vient en premier et suit l’ordre de la note. Même les objectifs chiffrés affichent vos critères de réussite. Sélectionnez **Open** pour lire le texte intégral. Choisissez **Edit** dans le volet des détails, saisissez les critères et choisissez **Save changes**. Modifier l’échéance remplace tout le champ, annotations comprises.

![Goals and outcomes depuis une note des objectifs, sous AI review and next steps](../images/guide/en/goals-note-board.png)

Pour demander conseil, choisissez **Open** → **Refine with AI**. Un nouveau fil présente le texte actuel et la formulation proposée. Si un indicateur contient `?`, utilisez **Review metric with AI**. Approuvez les changements dans le fil.

## Déléguer et suivre le travail

**💬 Talk to AI** sur un objectif ouvre un message vide pour celui-ci. Envoyez une question ou une consigne pour lancer une conversation associée à cet objectif. Si le tableau s’actualise pendant la saisie, vous pouvez quand même envoyer le brouillon.

Goals et Focus partagent le même champ de saisie. Choisissez un espace de travail ou conservez l’affectation automatique. Vous pouvez aussi épingler la tâche, joindre des fichiers et sélectionner un objectif. Le brouillon, les pièces jointes et l’objectif restent dans le champ quand vous passez d’une vue à l’autre. Pour dissocier la tâche de l’objectif, désélectionnez celui-ci avant l’envoi.

Cochez **AI starts right away** pour lancer le travail ou laissez la case vide pour enregistrer une tâche à faire. Appuyez sur Ctrl+Enter (⌘+Enter sur Mac) pour envoyer la demande. En cas d’échec, le brouillon reste dans le champ pour vous permettre de réessayer.
Chaque ligne de Focus affiche son objectif et un sélecteur pour le changer.

![Focus : le champ de saisie et chaque conversation avec son objectif](../images/guide/en/focus-goals.png)

Dans l’en-tête du fil, choisissez un objectif, **No goal** pour bloquer l’affectation automatique ou **Automatic** pour rétablir l’affectation par projet et les autres règles. Répondez aux cartes de décision sous les critères de chaque objectif ou dans **Unlinked decisions**.

![Un objectif ouvert : critères d’achèvement, prochain jalon, projet et prochaines actions](../images/guide/en/goal-detail.png)

Dans un objectif, ouvrez **Projects and decisions** pour consulter les jalons et les tâches en cours ou à faire. Modifiez le point de situation ou la demande dans **Check or delegate**, puis lancez un fil pour le projet avec **Send to AI**. Confirmez **Check with AI** pour comparer les journaux et les conversations dans un nouveau fil. **Open milestone note** apparaît si le projet est identifiable.

**Next actions** met trois tâches en avant. Dépliez **more · by project** et choisissez un projet pour agir sur l’une des lignes restantes. Pour parcourir une longue liste, utilisez **Next** et **Previous**. Chaque ligne permet de modifier l’échéance, de confirmer que la tâche est terminée ou d’ouvrir une conversation existante. Si les données ont changé pendant la modification, actualisez la page.

Dans une nouvelle conversation, 🧑 demande uniquement un travail préparatoire et ⏳ un brouillon de rappel. Vous pouvez confier les autres tâches à l’IA. Le symbole 🧑, qui indique une tâche à votre charge, est prioritaire. Ces consignes guident l’agent sans modifier les autorisations des outils. Une fois votre tâche effectuée, marquez la tâche d’origine comme terminée. Secretary répartit les tâches en attente en quatre groupes selon leur échéance : en retard, aujourd’hui, dans les sept prochains jours et plus tard ou sans date.

## Changer de disposition

L’[arborescence des objectifs](../adr/0042-build-the-goal-tree-from-the-workspace-folders.md) est la disposition par défaut des objectifs stockés dans une note. Utilisez **Use flat list** ou **Use goal tree** sous les outils d’activité pour changer la disposition partagée. Changer de vue préserve la note, les métadonnées des dossiers et les liens existants. Une modification explicite de l’affectation peut écrire une ligne `goal:` dans le fichier `AGENTS.md` ou `status.md` d’un dossier.

Le paramètre d’origine `console.preview.goal_tree` et le point de terminaison `/console/api/preview/goal-tree` fonctionnent toujours. Une valeur explicite `CCDB_CONSOLE_GOAL_TREE=1` impose l’arborescence. Sinon, un choix activé ou désactivé enregistré l’emporte. Sans choix enregistré, `CCDB_CONSOLE_GOAL_TREE=0` sélectionne la liste simple. Pour annuler une disposition imposée, supprimez la variable, redémarrez et choisissez la vue souhaitée.

## Lire les chiffres

Sélectionnez un compteur pour voir les fils actifs, ceux terminés cette semaine (estimation fondée sur les fils terminés mis à jour depuis lundi) ou les décisions en attente. **Thread activity and tools** indique, parmi les fils où vous avez écrit sur 7 et 30 jours, la part liée à des objectifs. Les [conversations sur les objectifs eux-mêmes](#prendre-le-temps-de-réfléchir-à-vos-objectifs) ne sont pas comptées. Ces chiffres ne mesurent ni le temps de travail ni l’avancement.
Sous **Projects and conversations**, chaque objectif indique le nombre de fils où vous avez écrit sur 7 et 30 jours, les fils qui n’ont avancé qu’avec l’IA et la progression des jalons.
Un objectif affichant **You 7d 0 · 30d 0** n’a reçu aucune attention de votre part : décidez de le commencer, de le mettre en pause ou de l’abandonner.

Avec l’[outil local d’importation facultatif](../../examples/monthly/README.md), **Monthly results** affiche dans le détail les résultats mensuels par source et, au choix, une ligne cible. Dépliez un mois pour voir la période couverte et les valeurs. Toute personne ayant accès à l’objectif peut consulter les résultats.

## Mettre à jour la progression et les tâches

Dans l’arborescence des objectifs, choisissez **Reconcile all goals** sous **AI review and next steps**. Confirmez pour lancer la mise à jour. Elle couvre tous les objectifs, même ceux qu’un filtre masque. L’IA utilise les journaux, les conversations et les dépôts pour mettre à jour les notes de votre espace de travail. Pendant la mise à jour, sélectionnez **Open goals reconciliation** pour suivre la même conversation.

Pour limiter la mise à jour à un seul pilier, contexte ou dossier, sélectionnez **Update** sur la ligne correspondante et confirmez.

Quand un point nécessite votre jugement, l’IA a pour consigne de poser au plus cinq questions dans une seule carte de décision, en commençant par celles qui bloquent le plus de travail. Elle ajoute les autres aux notes du projet sous forme de tâches 🧑 avec des choix et une recommandation. Deux au maximum sont datées du même jour, à partir de demain, afin qu’elles apparaissent avec votre travail quotidien. L’action **Check** de l’arborescence pose ses questions de la même façon.

## Revoir les priorités

Dans **Manage goals** (ou **AI review and next steps** si les suggestions sont indisponibles), confirmez **Review goals with AI** pour lancer un examen transversal des projets dans un fil utilisant votre quota habituel d’IA. L’agent consulte les dossiers et propose des modifications de la note. Acceptez, refusez ou demandez des ajustements dans ce fil. L’agent vérifie votre accord et effectue les modifications.

Le tableau présente les rapports préparés pour cette vue dans les fils de la Console, avec la date et l’heure. Modifier la note masque le rapport global précédent. Jusqu’à trois rapports de suivi quotidien apparaissent, du plus récent au plus ancien. Si les 40 derniers messages d’un fil ne contiennent aucune réponse prévue pour cet affichage, consultez le fil d’origine.

La rubrique repliée **Dates and focus** retient au plus deux objectifs actifs. Elle privilégie les échéances ou débuts conseillés dans les sept jours, puis les priorités consignées et enfin les dates dépassées. Si le nom du prochain jalon contient `7 consecutive days`, le décompte à rebours inclut le jour de l’échéance. Vérifiez si le travail a déjà commencé.

Si le tri automatique est disponible et que **While open** est sélectionné, ouvrir Goals mobilise la même IA et le quota habituel pour examiner ensemble tous les objectifs actifs, même si vous filtrez l’affichage. L’IA reçoit les titres, les priorités, les critères de réussite, les dates et contraintes, des extraits des indicateurs (dont les observations mensuelles partielles), les prochains jalons et des extraits de trois tâches associées au maximum par objectif. Les suggestions et les heures d’analyse restent en mémoire jusqu’au redémarrage. Par défaut, les analyses sont manuelles. Les préférences enregistrées sont prioritaires. La première suggestion visible apparaît au-dessus de la liste. Les suggestions ne s’exécutent jamais automatiquement. Pendant l’attente ou si elles sont indisponibles, le tableau affiche les données enregistrées. Utilisez `CCDB_CONSOLE_GOAL_ADVICE=0` pour désactiver les suggestions.

Choisissez **Discuss suggestion** pour modifier le message avant de lancer une conversation liée à l’objectif. Si la suggestion s’actualise pendant la saisie et que la discussion porte toujours sur le même objectif, vous pouvez envoyer le message modifié.

Si la suggestion disparaît ou que l’objectif change et que le formulaire affiche **Not sent**, votre brouillon reste dans la boîte de dialogue. Copiez-le avant de la fermer. Vérifiez la dernière suggestion et l’objectif associé, puis rouvrez **Discuss suggestion** si cette option est disponible et collez votre brouillon.

### Choisir le moment de l’analyse

Ouvrez **Review settings** à côté de **Review now** dans **AI review and next steps** (ou sous la première suggestion). Les paramètres s’appliquent à toute la Console et persistent après redémarrage.

![Review settings : mode d’analyse automatique, intervalle, heure de début et déclencheurs en arrière-plan](../images/guide/en/goals-review-settings.png)

**While open** vérifie s’il faut une analyse lors de la consultation, normalement toutes les 24 heures. **Off** autorise uniquement les analyses manuelles. **On · background** consomme le quota habituel d’IA même si le navigateur est fermé. Choisissez un intervalle de 15 minutes à 24 heures et, si vous le souhaitez, une heure de début quotidienne selon l’heure locale du serveur. Enregistrez les paramètres dans la langue souhaitée pour les suggestions programmées. La première vérification en arrière-plan a lieu au prochain passage de Workspace, généralement dans la minute. En mode automatique, une analyse incomplète ou en échec est relancée après 15 minutes.

En arrière-plan, vous pouvez aussi déclencher une analyse après avoir terminé un fil associé ou répondu à une carte de décision associée dans la Console. Les événements survenus en l’espace d’une minute sont regroupés. L’analyse utilise les données à jour et les types d’événements sans transmettre le texte de la réponse. **Last review** indique l’heure du dernier résultat complet. **Next review** affiche l’heure de début prévue, qui peut être avancée en cas d’activité. **Review now** ignore l’intervalle et réutilise l’analyse en cours le cas échéant. Les analyses ne lancent aucun travail et ne modifient aucune note.

### Indiquer à l’IA ce qui a changé

Sur un objectif actif, utilisez **Share an update** pour remplacer la dernière mise à jour datée (500 caractères maximum) et relancer l’analyse. Effacez le texte et enregistrez pour le supprimer. Ce texte est partagé dans cette Console, enregistré dans ses paramètres et inclus dans les prochaines analyses de cet objectif. Votre coffre reste intact.

Pour travailler directement sur les données, choisissez **Open → Related notes and AI**. Ouvrez la note des objectifs, l’état d’un projet ou le fichier AGENTS.md d’un contexte. Avec **Ask AI** dans la visionneuse, l’envoi du message lance une conversation qui prend cette note comme contexte. Vous pouvez aussi poursuivre un échange dans un fil ouvert depuis cette note.

## Activer le suivi quotidien

Les objectifs fonctionnent même si **Board pages** est désactivé. Aucune planification ne démarre automatiquement. Pour utiliser le suivi quotidien facultatif, sélectionnez la disposition en arborescence, activez **Board pages** dans les fonctionnalités en préversion pour développeurs et confirmez **Enable daily follow-up** sur un objectif admissible doté de critères de réussite. La recherche quotidienne et la préparation de brouillons utilisent les autorisations et le quota habituels. Passer à la liste simple ou désactiver Board pages suspend les exécutions.
