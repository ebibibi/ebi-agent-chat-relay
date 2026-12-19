# Les objectifs dans la Console

## Ouvrir et configurer les objectifs

Choisissez **🧭 Goals** en haut du menu, appuyez sur **g → o** ou accédez à `/#goals`. Les anciens liens `/#page/goals-preview` et les préférences enregistrées dans le navigateur restent valables. Si l’URL ne précise aucune vue, la Console ouvre le tableau d’accueil choisi. À défaut ou si celui-ci est indisponible, elle ouvre les objectifs.

Configurez Ebi Workspace et indiquez le chemin de la [note des objectifs](../console.md#goals) dans le coffre. **＋ Add goal** écrit dans cette note. Pour filtrer par domaine, regroupez les numéros des objectifs au début de la note.

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Vérifiez les groupes après toute renumérotation. Sélectionnez **All** pour retrouver le rapport global de l’IA.

## Définir les critères de réussite

**Goals and outcomes** vient en premier et suit l’ordre de la note. Même les objectifs chiffrés affichent vos critères de réussite. Sélectionnez **Open** pour lire le texte intégral. Dans **Edit goal**, saisissez les critères et choisissez **Save changes**. Modifier l’échéance remplace tout le champ, annotations comprises.

Pour demander conseil, choisissez **Open** → **Refine with AI**. Un nouveau fil présente le texte actuel et la formulation proposée. Si un indicateur contient `?`, utilisez **Review metric with AI**. Approuvez les changements dans le fil.

## Déléguer et suivre le travail

Utilisez le même champ de saisie que dans Focus. Choisissez un espace de travail ou conservez l’affectation automatique. Vous pouvez épingler la tâche ou joindre des fichiers avant d’appuyer sur Ctrl+Enter (⌘+Enter sur Mac). Activez le démarrage immédiat pour confier la tâche à l’IA ou laissez cette option désactivée pour enregistrer la tâche à faire. Sélectionnez un objectif pour y rattacher le nouveau fil. Dans son en-tête, choisissez un objectif, **No goal** pour bloquer l’affectation automatique ou **Automatic** pour rétablir l’affectation par projet et les autres règles. Répondez aux cartes de décision sous les critères de chaque objectif ou dans **Unlinked decisions**.

Dans un objectif, ouvrez **Projects and decisions** pour consulter les jalons et les tâches en cours ou à faire. Modifiez le point de situation ou la demande dans **Check or delegate**, puis lancez un fil pour le projet avec **Send to AI**. Confirmez **Check with AI** pour comparer les journaux et les conversations dans un nouveau fil. **Open milestone note** apparaît si le projet est identifiable.

La vue détaillée affiche les trois premières tâches. Consultez jusqu’à 500 tâches supplémentaires regroupées par projet. Vérifiez la tâche avant de confirmer **Done**. Pour vos propres tâches, **Ask for steps** demande uniquement un travail préparatoire. Secretary permet aussi de lancer les tâches des objectifs que personne n’a encore commencées.

## Lire les chiffres

Sélectionnez un compteur pour voir les fils actifs, ceux terminés cette semaine (estimation fondée sur les fils terminés mis à jour depuis lundi) ou les décisions en attente. **Thread activity and tools** indique, parmi les fils où vous avez écrit sur 7 et 30 jours, la part liée à des objectifs. Ces chiffres ne mesurent ni le temps de travail ni l’avancement.

Avec l’[outil local d’importation facultatif](../../examples/monthly/README.md), **Monthly results** affiche dans le détail les résultats mensuels par source et, au choix, une ligne cible. Dépliez un mois pour voir la période couverte et les valeurs. Toute personne ayant accès à l’objectif peut consulter les résultats.

## Revoir les priorités

Dans **AI review and next steps**, confirmez **Review goals with AI** pour lancer un examen transversal des projets dans un fil utilisant votre quota habituel d’IA. L’agent consulte les dossiers et propose des modifications de la note. Acceptez, refusez ou demandez des ajustements dans ce fil. L’agent vérifie votre accord et effectue les modifications.

Le tableau présente les rapports préparés pour cette vue dans les fils de la Console, avec la date et l’heure. Modifier la note masque le rapport global précédent. Jusqu’à trois rapports de suivi quotidien apparaissent, du plus récent au plus ancien. Si les 40 derniers messages d’un fil ne contiennent aucune réponse prévue pour cet affichage, consultez le fil d’origine.

La rubrique repliée **Dates and focus** retient au plus deux objectifs actifs. Elle privilégie les échéances ou débuts conseillés dans les sept jours, puis les priorités consignées et enfin les dates dépassées. Si le nom du prochain jalon contient `7 consecutive days`, le décompte à rebours inclut le jour de l’échéance. Vérifiez si le travail a déjà commencé.

Si le tri automatique est disponible, ouvrir les objectifs mobilise la même IA et le quota habituel pour suggérer une prochaine étape par priorité. L’IA reçoit le titre de l’objectif, le prochain projet et son jalon, les dates et des extraits de trois tâches au plus de ce projet. Sans projet, elle utilise la priorité consignée. Les suggestions restent en mémoire une heure et ne sont jamais exécutées automatiquement. Pendant l’attente ou en cas d’échec, les données enregistrées restent visibles. Utilisez `CCDB_CONSOLE_GOAL_ADVICE=0` pour désactiver les suggestions.

## Activer le suivi quotidien

Les objectifs fonctionnent même si **Board pages** est désactivé dans les fonctionnalités en préversion pour développeurs. **Goal tree** montre la hiérarchie des dossiers. Aucune planification ne démarre automatiquement. Activez les deux options et confirmez **Enable daily follow-up** sur un objectif admissible doté de critères de réussite. La recherche quotidienne et la préparation de brouillons utilisent les autorisations et le quota habituels. Désactiver l’une ou l’autre option suspend les exécutions.
