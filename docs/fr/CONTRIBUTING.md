# Contribuer à Ebi Agent Chat Relay

Merci de votre intérêt ! Claude Code a réalisé ce projet qui accueille les contributions des humains comme celles des agents IA.

## Les pull requests externes sont les bienvenues

Pour corriger un bogue, ajouter un test, rectifier la documentation ou proposer une traduction, vous pouvez intervenir sans être membre du projet ni demander l’autorisation préalable. Créez un fork du dépôt et ouvrez une pull request.

- **Ni DCO ni CLA.** Aucune signature ni ligne `Signed-off-by` à ajouter. Le projet est sous licence MIT. Ouvrir une pull request vaut accord pour placer votre contribution sous la même licence MIT à l’entrée et à la sortie.
- **Les pull requests rédigées par une IA sont acceptées**, que vous utilisiez Claude Code, Codex ou un autre outil. Les critères sont les mêmes que pour un humain. Le changement doit fonctionner, être testé et pouvoir être expliqué par vos soins.
- **Changements importants** (nouveau moteur, nouvelle interface, modification du modèle de sécurité ou des paramètres publics de configuration) — Ouvrez d’abord un ticket ou une [discussion](https://github.com/ebibibi/ebi-agent-chat-relay/discussions) pour convenir de la conception avant d’y investir du temps.
- **Ne créez pas de ticket pour un problème de sécurité.** Signalez-le en privé conformément à [`.github/SECURITY.md`](../../.github/SECURITY.md).

## Du fork à la publication

| Étape | Déroulement | Responsable |
|---|---|---|
| 1. Ticket | Toute pull request vers `main` doit clôturer un ticket (contrôle `require-linked-issue`). Utilisez un ticket existant ou ouvrez-en un décrivant le problème et les critères de résolution | Vous |
| 2. Branche | Créez un fork, puis une branche depuis `main` (noms ci-dessous) | Vous |
| 3. Pull request | Ouvrez-la vers `main` avec `Closes #<issue>` dans la description. Le modèle énumère les contrôles | Vous |
| 4. Autorisation de la CI | Les workflows issus de forks attendent l’accord d’un responsable pour chaque contributeur externe. Cette précaution de sécurité ne préjuge pas de votre travail. Au-delà de quelques jours, laissez un commentaire sur la pull request | Responsable |
| 5. CI | Sur `test (3.12)` et `test (3.13)`, exécution de `ruff check`, `ruff format --check`, `pyright` et `pytest` avec au moins 75 % de couverture des branches. S’ajoutent CodeQL (`Analyze`), `require-linked-issue` et `console-browser`, qui ne réussit que si tous les [tests de la Console dans le navigateur](#tests-de-la-console-dans-le-navigateur) et la [vérification de l’accessibilité de la Console](#vérification-de-laccessibilité-de-la-console) réussissent. Tout doit réussir | Automatique |
| 6. Revue | Un responsable examine chaque pull request externe. L’approbation automatique est volontairement réservée aux PR du propriétaire. Attendez-vous à des questions ou demandes de modification | Responsable |
| 7. Fusion | Fusion en un seul commit dans `main` | Responsable |
| 8. Publication | Quand une PR d’incrément est ouverte, les fusions admissibles sont publiées ensemble dans une même version corrective automatique (voir [Gestion des versions](#versioning)). Vous ne modifiez jamais la version | Automatique |

Si un échec de CI est sans rapport avec votre modification, signalez-le dans la pull request. Ne désactivez aucun contrôle et n’abaissez pas le seuil de couverture pour faire passer la CI.

## Travail sur les branches

Nous utilisons **GitHub Flow**, un processus simple fondé sur les PR.

```
main (always releasable)
  ├── feature/add-xxx   → PR → CI passes → review → merge
  ├── fix/issue-123     → PR → CI passes → review → merge
  └── (direct push to main is not allowed)
```

### Étapes

1. **Ouvrez ou choisissez un ticket** (obligatoire, la pull request doit en clôturer un).
2. **Créez un fork** du dépôt (ou une branche si vous avez les droits d’écriture).
3. **Créez une branche** à partir de `main`.
   ```bash
   git checkout -b feature/your-feature-name
   ```
4. **Apportez vos changements** en écrivant le code et les tests.
5. **Poussez** votre branche et **ouvrez une PR** vers `main` avec `Closes #<issue>` dans la description.
6. **La CI démarre** après accord d’un responsable. Tests, analyse statique et vérification des types sur Python 3.12 et 3.13, plus tests de la Console dans le navigateur et analyse de sécurité CodeQL.
7. Après réussite de la CI et revue, la PR est **fusionnée dans main en un seul commit**.

### Noms de branches

- `feature/description` — Nouvelle fonctionnalité
- `fix/description` ou `fix/issue-123` — Corrections de bogues
- `docs/description` — Documentation seule
- `refactor/description` — Restructuration du code à comportement constant

## Préparer l’environnement de développement

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv sync --dev
make setup   # register git hooks (one-time per clone)
```

> **`make setup` est obligatoire** après chaque nouveau clonage. Cette commande configure Git pour utiliser
> le hook de pré-commit situé dans `.githooks/`, qui formate et analyse automatiquement les fichiers Python indexés.
> Sans cette étape, le hook ne s’exécute jamais et du code défectueux peut passer localement.
> La CI le détectera tout de même, avec un échec inattendu à la clé.
>
> Lancez `make check-setup` à tout moment pour vérifier que votre environnement est prêt.

Si vous ouvrez la copie de travail dans Claude Code, les hooks du projet définis dans `.claude/settings.json`
règlent aussi `core.hooksPath` sur `.githooks` lorsque vous envoyez un prompt, et formatent chaque fichier Python
de la copie après sa modification par Claude. Le formateur a besoin de `python3` dans votre `PATH` et de
l’environnement que `uv sync --dev` crée dans cette copie ; sans eux, il ne fait rien. Lancez aussi
`uv sync --dev` dans chaque nouveau worktree.

## Lancer les tests

```bash
uv run pytest tests/ -v --cov=claude_discord
```

Tous les tests doivent réussir avant de soumettre une PR.

Un test qui dure à lui seul plus de 5 minutes est considéré comme bloqué. pytest affiche la ligne où il se trouve et ce qu’il attend, puis met fin à l’exécution. Cherchez `Timeout (0:05:00)!` dans le journal de la CI. Le test concerné est le dernier nommé au-dessus de cette ligne.

### Tests de la Console dans le navigateur

La CI exécute tous les fichiers `tests/*.browser.cjs`, et un échec bloque la fusion (`console-browser`). Une fois les paquets de la section suivante installés, lancez un seul fichier ou tous les fichiers :

```bash
node --test tests/console_phone_squeeze.browser.cjs
tests/run_browser_tests.sh
```

Un fichier qui échoue est relancé une fois, seul. Deux échecs font échouer la vérification ; un seul échec affiche un avertissement sur la pull request.

`console_phone_squeeze` ouvre toutes les vues sur un petit téléphone avec plus de contenu que l’écran ne peut en afficher. Lorsque vous ajoutez une ligne au-dessus d’une liste, donnez-lui `flex-shrink: 0` : une ligne à défilement horizontal n’a pas de hauteur minimale, et une longue liste l’écrase jusqu’à la faire disparaître.

### Vérification de l’accessibilité de la Console

Si vous modifiez le balisage, les styles, la gestion du clavier ou les mises à jour des listes de la Console, lancez la vérification dans le navigateur que la CI exécute sous le nom `console-accessibility`. La CI utilise Node 22 :

```bash
npm install --no-save --ignore-scripts playwright@1.63.0 axe-core@4.14.1
./node_modules/.bin/playwright install --with-deps chromium
node --test tests/console_accessibility.browser.cjs
```

Elle ouvre les écrans des captures du README (Focus, l’arborescence des fils et l’affichage sur téléphone) avec des données d’exemple en anglais et en japonais. Elle échoue si le contraste du texte est insuffisant, si les règles axe-core de structure et d’étiquetage énumérées dans `tests/console_a11y/` ne sont pas respectées ou si des commandes mesurent moins de 24px (44px sur les écrans d’une largeur de 700px ou moins). Des tests distincts couvrent le focus clavier, les commandes sur téléphone et la [suspension des mises à jour de la liste](../console.md#pause-list-updates). Elle ne mesure pas le contraste des bordures des commandes ni des anneaux de focus ; vérifiez-les donc à l’œil. Pour ajouter une vérification, placez un fichier `.cjs` dans `tests/console_a11y/` ; il est pris en compte automatiquement. `node_modules/` ne figure pas dans `.gitignore` ; ne l’incluez pas dans votre commit.

## Tester sur un bot actif avec un arbre de développement

Les tests unitaires ne couvrent pas tous les comportements de l’interface Discord. Si votre bot utilise ce dépôt, vous pouvez le diriger vers un arbre de travail pour charger votre branche à la place de l’arbre principal, sans réinstallation ni manipulation du mode éditable.

```bash
git worktree add ../wt-my-feature -b feature/my-feature
cd ../wt-my-feature
make dev-on    # write ~/.ccdb-dev-worktree and restart the bot
# ... exercise the change on Discord ...
make dev-off   # remove the marker and restart back onto the main tree
make drift     # is the bot running the newest code on origin/main?
```

`make dev-on` écrit le chemin de l’arbre de travail dans `~/.ccdb-dev-worktree`. Le hook d’import installé par `scripts/pre-start.sh` lit ce marqueur et redirige les imports de `claude_discord` et `claude_code_core` vers cet arbre. `dev-on` et `dev-off` redémarrent une unité systemd nommée `discord-bot`. Adaptez le Makefile si votre déploiement diffère.

**Le mode développement n’expire jamais.** Un `make dev-on` oublié laisse indéfiniment une branche secondaire en production. Chaque PR fusionnée *semble* alors déployée sans l’être. `make drift` (`scripts/check-deploy-drift.sh`) indique l’arbre et la branche, vérifie si le commit est un ancêtre de `origin/main`, compte les commits fusionnés absents de l’exécution et indique depuis combien de temps ce mode est actif. La comparaison utilise la référence distante, car la branche locale `main` peut elle-même être obsolète. `pre-start.sh` imprime le même rapport à chaque démarrage.

**L’arbre principal peut aussi prendre du retard.** Vérifier uniquement l’arbre de développement et répondre `OK` dans les autres cas laisserait passer tout autre écart. Seul `pre-start.sh` actualise la copie locale. Sans redémarrage, le bot continue de servir les changements fusionnés avant son lancement, sans indice visible puisque l’arbre indique `main` et chaque `git pull` réussit. C’est pourquoi `make drift` compare aussi le *processus en cours* à `origin/main`. Récupérer le code sans redémarrer ne change rien au processus. La mesure utile recense les commits arrivés depuis le démarrage selon `ActiveEnterTimestamp` du service. Elle indique depuis combien de temps le **plus ancien** attend, durée réelle de l’attente que masquerait l’âge du dernier commit. Les redémarrages sont volontairement regroupés car ils interrompent les sessions en cours. Le contrôle signale donc les écarts dès le premier jour, mais échoue seulement au-delà de `CCDB_STALE_DAYS` (par défaut `3`). Il signale aussi l’absence de systemd ou une unité illisible. `CCDB_SERVICE` permet de remplacer le nom d’unité (par défaut `discord-bot`).

**Seuls comptent les commits dont un redémarrage changerait réellement l’effet.** Un redémarrage tue toutes les sessions en cours. Si une alerte injustifiée en demande un, l’opérateur refuse et le contrôle reste en échec pendant des jours jusqu’à ce que plus personne ne le lise. Un commit limité à `docs/`, `tests/`, `examples/`, `.github/`, `LICENSE` ou un fichier `*.md` à la racine ne change rien au comportement du bot. Même chose pour une mise à jour Dependabot limitée à `uv.lock` où chaque dépendance mise à jour porte la mention `dependency-type: direct:development`. Ces deux cas sont ignorés. L’âge indiqué part du plus ancien commit qui *exige* un redémarrage. Tout le reste compte, y compris un commit dont la liste de fichiers est illisible. L’impossibilité de classer un changement impose de le compter, sans présumer qu’il est inoffensif.

Les codes de sortie sont `0` pour le code à jour ou le mode développement sur du code déjà fusionné, `1` pour un écart (code non fusionné en développement ou commits fusionnés non déployés au-delà du seuil), `2` pour un mode développement configuré mais inutilisable car le marqueur pointe dans le vide (le hook revient silencieusement à l’arbre principal).

Avant de revenir en arrière, vérifiez `.env`. Une valeur comprise uniquement par votre branche sera remplacée par une valeur par défaut dans l’arbre principal, ce qui change le comportement sans erreur.

## Style du code

- **Formatage** — `ruff format`
- **Analyse statique** — `ruff check`
- **Annotations de type** — Obligatoires sur toutes les signatures de fonctions
- **Python** — 3.12 ou ultérieur (utilisez `from __future__ import annotations` pour la syntaxe moderne)

```bash
uv run ruff check claude_discord/
uv run ruff format claude_discord/
```

## Créer des fils Discord

Chaque appel à `create_thread()` doit fournir la durée commune avant archivage automatique.

```python
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

thread = await channel.create_thread(
    name=name,
    auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
)
```

Discord fixe cette durée à la création du fil et utilise par défaut une durée courte. Un fil archivé quitte la liste du salon, si bien qu’une conversation encore ouverte aux yeux de l’utilisateur paraît supprimée. `tests/test_thread_policy.py` analyse `claude_discord/` et les Cogs d’exemple dans `examples/ebibot/cogs/`. Il échoue si un appel omet l’argument nommé ou inscrit un nombre en dur au lieu d’utiliser la constante. Cette règle découle du comportement de Discord et s’applique à tout paquet, y compris aux Cogs personnalisés.

## Garder les informations personnelles hors des sources distribuées

Ce dépôt est public et `examples/ebibot/` contient la configuration d’une instance réelle, ce qui en fait un point de fuite potentiel. Il est naturel de décrire dans une docstring *pourquoi* un Cog existe et de citer spontanément la personne dont il sert les méthodes de travail.

`tests/test_no_personal_identifiers.py` analyse `claude_discord/`, `claude_code_core/`, `claude_teams/` et `examples/` et échoue si les sources distribuées nomment une personne réelle. Le contrôle cible précisément les noms et laisse les sujets libres. Une interdiction générale du japonais ou une liste d’outils utilisés par quelqu’un générerait des faux positifs que l’on finirait par neutraliser, privant le contrôle de son utilité.

Lorsqu’une fonctionnalité dépend vraiment des conventions d’une personne, référencez-les depuis l’extérieur du dépôt. `ThreadCompletionCog` illustre cette méthode. Le Cog conserve la partie générique (regroupement, résolution des sessions et transcriptions, manifeste) et lit les instructions propres à l’instance dans le fichier désigné par `THREAD_COMPLETION_PROMPT_FILE`. Si le chemin est illisible, il utilise des instructions génériques pour poursuivre le travail.

## Structure du projet

- `claude_code_core/` — Bibliothèque centrale indépendante du moteur, protocole `SessionBackend`, `ClaudeRunner`, `CodexRunner`, fabrique `create_backend()`, analyseur, types, modèles SQLite
- `claude_discord/claude/` — Réexportations depuis `claude_code_core` pour la rétrocompatibilité
- `claude_discord/cogs/` — Cogs Discord.py (discussion, commande de compétence, déclencheur webhook, mise à niveau automatique)
- `claude_discord/database/` — Persistance SQLite des sessions et notifications
- `claude_discord/discord_ui/` — Composants d’interface Discord (état, découpage, encarts)
- `claude_discord/console/` — API authentifiée de la console, stockage des conversations, recherche de messages et intégration facultative à Workspace. `static/` contient le client web. Voir le [guide de la console](../console.md)
- `claude_discord/jobs/` — Tâches de commande privées et commande `ccdb jobs`. Voir [tâches privées](../private-jobs.md)
- `claude_discord/ext/` — Extensions facultatives (serveur API REST nécessitant aiohttp)
- `tests/` — Suite de tests pytest

## Soumettre des modifications

1. Créez un fork du dépôt et une branche de fonctionnalité.
2. Écrivez les tests des nouvelles fonctionnalités.
3. Avant le push, exécutez localement les commandes de la CI.
   ```bash
   uv run ruff check claude_discord/ claude_teams/
   uv run ruff format --check claude_discord/ claude_teams/
   uv run pyright claude_discord/ claude_teams/
   uv run pytest tests/ --cov=claude_discord --cov-branch --cov-fail-under=75
   ```
4. Soumettez une PR clôturant un ticket (`Closes #123`) en expliquant clairement la modification et sa raison.
5. La CI démarre après autorisation d’un responsable. Tous les contrôles doivent réussir.

<a id="versioning"></a>

## Gestion des versions

La gestion des versions est automatique. Pour les contributions ordinaires, **vous n’avez jamais à incrémenter manuellement la version**.

- **Version corrective automatique** — Chaque fusion admissible dans `main` entraîne un incrément correctif automatique (par exemple `1.3.0` → `1.3.1`). La fusion de cet incrément publie une version GitHub avec étiquette (`v1.3.1`) et notes générées. Les annonces sont réservées aux versions mineures et majeures. Modifiez la documentation en anglais. La [synchronisation des traductions](../translation-sync.md) suit les changements de la version anglaise indépendamment des publications. L’incrément ne va pas directement sur `main`. La liste d’exceptions des règles de `issue-driven-main` étant vide, le workflow ouvre une PR `auto/bump-v<version>` avec son propre ticket, puisque chaque PR doit en clôturer un. Cette PR est fusionnée comme les autres. Les fusions suivantes partagent la PR d’incrément ouverte. Si la publication se bloque, consultez [Comment le workflow vérifie une PR d’incrément ouverte](merge-events.md#comment-le-workflow-vérifie-une-pr-dincrément-ouverte).
- **Version mineure ou majeure manuelle** — Pour publier une version mineure ou majeure (par exemple `1.4.0`), modifiez manuellement `pyproject.toml` et `CHANGELOG.md`, puis exécutez `uv lock` pour aligner la version de l’entrée éditable dans `uv.lock`. Insérez ensuite `[release]` dans le titre de la PR. Cela étiquette et publie la version actuelle sur GitHub sans incrément correctif.
- **Test sur machine vierge** — Une version mineure ou majeure exige la réussite du contrôle [`clean-install`](../clean-install-test.md). Il suit le README sur une nouvelle machine, utilise la Console, la redémarre, effectue la mise à niveau depuis la version précédente et revient en arrière. Sans ce contrôle, le workflow de publication n’étiquette pas `x.y.0`.

## Ajouter un Cog

1. Créez `claude_discord/cogs/your_cog.py`.
2. Utilisez `_run_helper.run_claude_with_config(RunConfig(...))` pour exécuter la CLI Claude (l’ancienne couche de compatibilité `run_claude_in_thread()` reste disponible, mais privilégiez `run_claude_with_config`).
3. Exportez le Cog depuis `claude_discord/cogs/__init__.py`.
4. Ajoutez-le à l’API publique de `claude_discord/__init__.py`.
5. Écrivez des tests dans `tests/test_your_cog.py`.

## À propos du code généré par IA

Claude Code a écrit ce projet. Vous pouvez tout à fait utiliser Claude Code ou d’autres outils d’IA pour contribuer. Vérifiez simplement que le code fonctionne, qu’il est testé et qu’il est cohérent.
