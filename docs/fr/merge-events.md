# Quelles fusions déclenchent les événements de workflow ?

Un comportement de GitHub détermine l’essentiel de l’automatisation de la CI de ce dépôt.

> Une fusion attribuée à `GITHUB_TOKEN` ne déclenche aucun événement `push` ou `pull_request`.
> Une fusion attribuée à un utilisateur réel les déclenche.

GitHub supprime les événements provoqués par `GITHUB_TOKEN` pour empêcher les workflows de se déclencher eux-mêmes. Un jeton d’accès personnel classique ou à permissions fines agit au nom de son propriétaire et produit donc les événements habituels.

## Mesures effectuées

Le 22 septembre 2026, 16 fusions vers `main` ont eu lieu en une journée.

| Auteur de la fusion | Ticket lié clôturé | Événement `push` sur `main` |
|-----------|---------------------|------------------------|
| `ebibibi` (7 fusions) | oui, 1 à 2 s après la fusion | oui, 2 à 3 s après la fusion |
| `github-actions` (9 fusions) | jamais | jamais |

Les sept fusions attribuées au propriétaire du dépôt ont produit exactement sept exécutions de CI sur `main` avec l’événement `push`. Les neuf fusions attribuées à `github-actions` n’en ont produit aucune. Cette correspondance n’a connu aucune exception dans l’échantillon.

La PR #758 a ensuite testé précisément le parcours de fusion automatique, et non une fusion manuelle. L’automatisation a d’abord activé la fusion automatique avec `GITHUB_TOKEN`. Le propriétaire a ensuite lancé la même commande `gh pr merge --auto --squash` avec son propre jeton. À la fin des vérifications obligatoires, GitHub a attribué la fusion à `ebibibi`, clôturé le ticket
#757 une seconde plus tard et lancé les workflows de push sur `main` trois secondes
après la fusion. Le dernier jeton utilisé pour activer la fusion automatique détermine l’auteur final.

Deux conséquences ont prêté à confusion dans les deux cas suivants.

- **`issues: write` ne rétablit pas la clôture des tickets liés pour une fusion par un bot.** GitHub termine la fusion automatique ultérieurement sans reprendre les autorisations de la tâche qui l’a activée. Pour #743, l’autorisation était présente, `github-actions` a réalisé la fusion et les deux tickets liés sont restés ouverts jusqu’à leur clôture explicite par le workflow.
- **Une pull request créée avec `GITHUB_TOKEN` rencontre le même problème une étape plus tôt.** Sans événement `pull_request`, les vérifications requises ne démarrent jamais et la fusion est impossible. Deux tentatives d’incrément de version par PR ont été annulées pour cette raison avant que #725 crée la PR sous l’identité d’un utilisateur réel.

## Conception actuelle

| Composant | Application de la règle |
|-------|-----------------------|
| `auto-approve.yml` | Approuve avec `GITHUB_TOKEN`, puis active la fusion automatique des PR du propriétaire avec `ADMIN_PAT` sans attendre la fin |
| `post-merge.yml` | Réagit au push sur `main`, retrouve la PR fusionnée à partir du commit, envoie les webhooks de mise à niveau et de synchronisation documentaire et déclenche `pr-merged` |
| `auto-version-bump.yml` | Crée branche, ticket et pull request avec `ADMIN_PAT` pour lancer les vérifications de la PR d’incrément de version |
| `ci.yml`, `codeql.yml` | S’exécutent sur la PR et selon leur calendrier, sans nouvelle exécution lors du push sur `main` qui en résulte |
| GitHub | Clôt les tickets désignés par `Closes #N` car la fusion est attribuée à un utilisateur |

Les fusions de Dependabot restent volontairement attribuées au bot. Ses mises à jour du fichier de verrouillage ne redémarrent pas le bot et ne provoquent pas d’autre incrément de version. Elles prennent effet au prochain redémarrage normal.

## Comment le workflow vérifie une PR d’incrément ouverte

Lorsqu’une fusion ultérieure déclenche un incrément correctif, le workflow recherche une PR ouverte depuis une branche `auto/bump-*` de ce dépôt vers `main`. S’il en trouve une, il utilise `GITHUB_TOKEN` pour vérifier la dernière exécution de `ci.yml` pour la demande de fusion de cette branche et son commit de tête actuel. Dans tous les cas, il conserve la PR existante.

- Si la CI est en attente ou a réussi, le workflow saute l’incrément. Une exécution manquante est considérée comme en attente.
- Si la première tentative a été annulée, le workflow relance la CI une seule fois.
- Si cette nouvelle tentative est annulée ou si la CI se termine sans succès pour toute autre raison, le workflow d’incrément échoue. Le message d’erreur indique la PR et fournit un lien vers l’exécution de CI à examiner.

## Pourquoi les événements ont remplacé les interrogations périodiques après fusion

Une tâche qui interroge régulièrement GitHub doit estimer la durée de mise en attente des vérifications obligatoires. L’ancienne tâche attendait d’abord 15 minutes, puis 40. La fusion de la PR #749 est tout de même survenue environ une minute après l’expiration du délai prolongé. À l’expiration, toutes les opérations suivantes étaient perdues. Un événement `push` évite cette estimation, car il survient uniquement après la fusion et lance immédiatement les traitements associés.

Les fusions attribuées à des utilisateurs relanceraient normalement la CI et CodeQL sur `main`, juste après leur réussite sur la pull request. Ces vérifications coûteuses s’exécutent désormais uniquement sur les pull requests et selon leur calendrier. Toutes les tâches, y compris la coordination légère après fusion, s’exécutent sur un exécuteur hébergé par GitHub.
