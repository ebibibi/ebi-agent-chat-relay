# Prise en main

← Retour au [README](../README.md) · [Possibilités](features.md) · [Référence des fonctionnalités](reference.md) · **Prise en main** · [Automatisation, planificateur et API REST](automation.md) · [Architecture et historique du projet](architecture.md)

## Démarrage rapide — Claude ou Codex dans Discord en 5 minutes

**Prérequis**

- Python 3.12 ou ultérieur
- Au moins un des deux outils suivants
  - [CLI Claude Code](https://docs.anthropic.com/en/docs/claude-code) installée et authentifiée (`claude login`). Recommandée aux abonnés Anthropic Pro/Max.
  - [CLI OpenAI Codex](https://github.com/openai/codex) avec `npm install -g @openai/codex` puis `codex login`. Utilise votre abonnement ChatGPT Plus, Pro ou Business existant.
- Vous pouvez installer les deux et passer de l’un à l’autre à chaud avec `/backend` (voir [Changement de moteur](features.md#backend-switching--claude--codex--local--ag-ui--pi-on-demand)).

**Plateformes prises en charge.** Développement, tests et production sous **Linux**, où s’exécute la suite de tests complète. Sous **macOS** et **Windows**, la CI installe la Console, exécute des planifications et la démarre automatiquement, avec un substitut de la CLI d’IA. Ces plateformes sont peu utilisées en conditions réelles. Les rapports de bogues sont bienvenus.

### Étape 1 — Créer un bot Discord (une seule fois, environ 2 minutes)

1. Sur [discord.com/developers/applications](https://discord.com/developers/applications), choisissez **New Application**.
2. Dans **Bot**, activez **Message Content Intent** sous Privileged Gateway Intents.
3. Copiez le **Token** du bot.
4. Sous **OAuth2 → URL Generator**, choisissez les portées `bot` et `applications.commands` et les autorisations Send Messages, Create Public Threads, Send Messages in Threads, Add Reactions, Manage Messages et Read Message History.
5. Ouvrez l’URL générée et invitez le bot sur votre serveur.

### Étape 2 — Lancer l’assistant de configuration

L’assistant s’occupe de tout, sans clonage ni modification manuelle de `.env`.

```bash
# With uvx (no install needed):
uvx --from "git+https://github.com/ebibibi/ebi-agent-chat-relay.git" ccdb setup

# Or after cloning:
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv run ccdb setup
```

L’assistant effectue les opérations suivantes.
1. Vérifier le jeton du bot auprès de l’API Discord.
2. **Lister automatiquement les salons disponibles** pour vous laisser choisir un numéro sans copier d’identifiant.
3. Vous demander le répertoire de travail et le modèle souhaité.
4. Écrire `.env` et proposer de démarrer immédiatement le bot.

```
╔══════════════════════════════════════════════════════╗
║          ccdb setup — interactive wizard             ║
╚══════════════════════════════════════════════════════╝

Step 1 — Claude Code CLI
  ✅  claude found

Step 2 — Discord Bot Token
  Bot Token: [paste here]
  Validating token… ✅  Logged in as MyBot#1234

Step 3 — Discord Channel ID
  Fetching channels via Discord API… ✅  Found 5 text channel(s)

   1. #general        (My Server)
   2. #claude-code    (My Server)
   3. #dev            (My Server)
   ...

  Select channel [1-5]: 2
  ✅  #claude-code (123456789012345678)

  ...

  ✅  Written: .env
  Start the bot now? [Y/n]: y
```

### Démarrage et arrêt

```bash
ccdb start    # start the bot (reads .env in current dir)
ccdb start --env /path/to/.env   # custom .env location
ccdb start --mode console        # web console only: no Discord, no .env needed
```

Envoyez un message dans le salon configuré. Claude répondra dans un nouveau fil.

`--mode console` nécessite l’[extra `console`](../../console.md#enable-it) ; voir [Exécuter sans Discord](../../console.md#run-without-discord).

Si `ccdb start` s’arrête aussitôt, le message indique quoi faire :

- **`No .env file found`** — lancez `ccdb setup` pour le créer, ou démarrez uniquement la console. Si vous avez passé `--env`, vérifiez le chemin : le fichier indiqué doit exister, même avec `--mode console`.
- **`Port … is already in use`** — ccdb est peut-être déjà en cours d’exécution. Arrêtez l’autre processus ou attribuez un port libre à la variable indiquée dans le message (comme `API_PORT`).

### Exécution en tant que service systemd en production

En production, exécutez le bot sous systemd pour qu’il se lance au démarrage du système et redémarre automatiquement en cas d’échec.
Pour la Console seule, ou sous macOS ou Windows, voir [Garder les planifications actives](../../always-on.md#start-by-itself).

Le dépôt fournit un modèle à adapter (`discord-bot.service`) et un script de pré-démarrage (`scripts/pre-start.sh`). Copiez-les et personnalisez-les.

```bash
# 1. Edit the service file — replace /home/ebi and User=ebi with your paths/user
sudo cp discord-bot.service /etc/systemd/system/mybot.service
sudo nano /etc/systemd/system/mybot.service

# 2. Enable and start
sudo systemctl daemon-reload
sudo systemctl enable mybot.service
sudo systemctl start mybot.service

# 3. Check status
sudo systemctl status mybot.service
journalctl -u mybot.service -f
```

**Fonctionnement de `scripts/pre-start.sh`**, lancé comme `ExecStartPre` avant le processus du bot

1. **`git pull --ff-only`** — Récupère le dernier code de `origin main`.
2. **`uv sync`** — Synchronise les dépendances avec `uv.lock`.
3. **Validation de l’import** — Vérifie que `claude_discord.main` s’importe sans erreur.
4. **Retour arrière automatique** — En cas d’échec de l’import, revient au commit précédent et réessaie. Envoie une notification Discord par webhook en cas de réussite ou d’échec.
5. **Nettoyage des arbres de travail** — Retire les arbres Git obsolètes laissés par les sessions qui ont planté.

Le script trouve dynamiquement la racine du dépôt avec `readlink -f` sur `$0`. Il fonctionne ainsi pour tout utilisateur quel que soit le répertoire de clonage, sans modification de chemin dans le script. Il trouve aussi automatiquement l’exécutable `uv` via `PATH`. La variable d’environnement `CCDB_UV_BIN` permet de le remplacer si nécessaire.

Pour les notifications d’échec, le script exige la variable `DISCORD_WEBHOOK_URL` dans `.env`. Il fonctionne aussi sans ces notifications facultatives.

<a id="toolchain-path--set-it-in-env"></a>

#### PATH des outils — à définir dans `.env`

systemd démarre chaque unité avec un `PATH` minimal par défaut (généralement `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`) sans jamais charger `~/.bashrc` ni `~/.profile`. Le bot hérite de ce `PATH` et le transmet aux sessions Claude ou Codex qu’il lance. Celles-ci reçoivent son environnement après retrait des secrets.

Cela peut dérouter. Une compilation réussie dans le terminal échoue dans Discord ou utilise sans le signaler un ancien exécutable système, car le service ne voit pas les outils installés sous `~/.local/bin` ou `~/.npm-global/bin`.

Comme le service charge `.env` via `EnvironmentFile=`, y définir `PATH` corrige le bot et toutes les sessions à la fois.

```bash
# .env — match your interactive shell's PATH
PATH=/home/you/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin
```

Redémarrez le service (`sudo systemctl restart mybot.service`), puis vérifiez depuis une session Discord en demandant à Claude d’exécuter `which node && node --version`.

<a id="custom-cogs-extend-without-forking"></a>

### Cogs personnalisés — étendre sans créer de fork

Déposez des fichiers Python dans un répertoire pour ajouter vos fonctions, sans fork, sous-classe ni paquet.

```bash
ccdb start --cogs-dir ./my-cogs/
# Or: CUSTOM_COGS_DIR=./my-cogs ccdb start
```

Chaque fichier `.py` du répertoire doit exposer une fonction `async def setup(bot, runner, components)`.

```python
from discord.ext import commands

class GreeterCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member):
        channel = self.bot.get_channel(self.bot.channel_id)
        await channel.send(f"Welcome {member.mention}!")

async def setup(bot, runner, components):
    await bot.add_cog(GreeterCog(bot))
```

Les fichiers préfixés par `_` sont ignorés. L’échec du chargement d’un Cog n’empêche pas les autres de se charger.

Voir [`examples/ebibot/`](../../../examples/ebibot) pour un exemple réel complet avec rappels, mise à niveau automatique et synchronisation documentaire.

**Exemples fournis dans `examples/ebibot/cogs/`**

| Cog | Rôle |
|-----|---------|
| `ReminderCog` | Planification de rappels dans Discord |
| `AutoUpgradeCog` | Mise à niveau du paquet déclenchée par webhook |
| `DocsSyncCog` | Synchronisation automatique de la documentation à chaque push |
| `AlertResponderCog` | Surveillance générique des alertes, transfert des alertes des systèmes de supervision vers Discord et lancement d’une enquête Claude Code |
| `JobFailureTriageCog` | Analyse automatique des échecs de tâches planifiées publiés dans des encarts webhook |
| `ThreadCompletionCog` | Interprète la suppression d’un fil par l’utilisateur comme la fin du travail, regroupe les suppressions et archive un compte rendu tiré des transcriptions restantes. Désactivé jusqu’à `/thread-completion on` |

---

### Bot minimal par installation du paquet

Si vous disposez déjà d’un bot discord.py, ajoutez ccdb comme paquet.

```bash
uv add git+https://github.com/ebibibi/ebi-agent-chat-relay.git
```

Créez un fichier `bot.py`.

```python
import asyncio
import os
from dotenv import load_dotenv
import discord
from discord.ext import commands
from claude_discord import ClaudeRunner, setup_bridge

load_dotenv()

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
runner = ClaudeRunner(
    command="claude",
    model="sonnet",
    working_dir="/path/to/your/project",
)

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    await setup_bridge(
        bot,
        runner,
        claude_channel_id=int(os.environ["DISCORD_CHANNEL_ID"]),
        allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
    )

asyncio.run(bot.start(os.environ["DISCORD_BOT_TOKEN"]))
```

`setup_bridge()` raccorde automatiquement tous les Cogs. Pour passer à la dernière version, utilisez la commande suivante.

```bash
uv lock --upgrade-package claude-code-discord-bridge && uv sync
```

#### Configuration de plusieurs salons

Pour déployer le bot dans plusieurs salons Discord, passez `claude_channel_ids` en complément ou à la place de `claude_channel_id`.

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_id=int(os.environ["DISCORD_CHANNEL_ID"]),   # primary (fallback for thread creation)
    claude_channel_ids={
        int(os.environ["DISCORD_CHANNEL_ID"]),
        int(os.environ["DISCORD_CHANNEL_ID_2"]),
    },
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Les salons sont indépendants. Dans chacun, un message ouvre une nouvelle session Claude dans un fil et les commandes `/skill` fonctionnent partout. `claude_channel_id` reste disponible pour la rétrocompatibilité et sert de destination de repli pour créer un fil lorsque la commande `/skill` est appelée hors d’un salon configuré.

#### Où le bot écoute — salons sans mention et mentions explicites

`claude_channel_ids` liste les salons **sans mention obligatoire**. Tous les messages de ces salons et de leurs fils vont directement à Claude. Ailleurs sur le serveur, le bot répond **uniquement si on le mentionne**.

La configuration détermine donc où ccdb s’exprime *librement*. Un salon oublié reste silencieux par défaut et le bot demeure joignable par son nom partout sans changement de configuration.

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111},          # #111: no mention needed, every message runs Claude
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
# Anywhere else in the guild: "@YourBot what do you think?" starts a session; silence otherwise.
```

Claude intervient dans l’un des deux cas suivants.

- Le message arrive dans un **salon sans mention obligatoire** ou dans un de ses fils. C’est le fonctionnement par session. Un message du salon ouvre un fil et les réponses dans ce fil poursuivent la session.
- Le bot est **mentionné dans le message**. Partout ailleurs, il faut le mentionner à *chaque* message, même dans les fils ouverts par ccdb. Créer un fil ne vaut pas consentement permanent. Des personnes continuent d’y discuter entre elles et une exécution non sollicitée les gênerait.

**Le bot répond à une mention sur place.** Aucun fil n’est créé. Une mention dans un salon reçoit sa réponse dans le salon et une mention dans un fil dans ce fil. Créer un fil éloignerait la réponse de la discussion et laisserait une session active sans lecteur. Si le salon ou le fil possède déjà une session, elle reprend. Une nouvelle mention poursuit donc le même travail.

Le mécanisme des mentions ignore toujours les messages privés. Le contrôle par utilisateur (`allowed_user_ids`) s’applique en premier partout.

Pour rétablir le comportement strict antérieur où le bot intervient *uniquement* dans les salons configurés et ignore les mentions ailleurs, désactivez ce mécanisme.

```
CCDB_MENTION_ANYWHERE=false
```

##### Prendre connaissance de la discussion avant de répondre

Une mention survient souvent au milieu d’une conversation inconnue de Claude. Avant la réponse, ccdb ajoute au début des instructions la transcription des **7 derniers jours de ce salon ou fil précis** pour répondre au sujet réellement discuté. Lire un fil entier vieux de plusieurs mois coûterait beaucoup de jetons peu utiles. Trois limites s’appliquent donc, l’ancienneté, le nombre de messages (200) et la taille totale (12 000 caractères, tronqués en commençant par les plus anciens pour préserver les échanges auxquels on répond).

```
CCDB_THREAD_CONTEXT_DAYS=7   # 0 disables the transcript entirely
```

Dans les salons sans mention obligatoire, la transcription sert uniquement aux fils créés par d’autres. Dans ses propres fils, ccdb a déjà vu chaque tour et les renvoyer gaspillerait des jetons.

##### Salons exigeant une mention (ancien réglage)

`mention_only_channel_ids` retire un salon de l’ensemble sans mention obligatoire. Quand les mentions sont actives, il suffit de *ne pas lister* le salon pour obtenir le même effet. Ce réglage sert donc uniquement à exclure un enfant d’un salon parent déjà listé.

```
MENTION_ONLY_CHANNEL_IDS=222,333
```

#### Salons à réponse directe

Pour que le bot réponde **directement dans certains salons** sans créer de fil, utilisez cette configuration. Elle convient aux salons personnels de commandes où les fils encombreraient l’affichage.

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 333},
    inline_reply_channel_ids={333},  # bot replies inline in #333, no thread created
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Vous pouvez aussi utiliser une variable d’environnement avec les identifiants de salons séparés par des virgules.

```
INLINE_REPLY_CHANNEL_IDS=333,444
```

En mode réponse directe, Claude envoie un message dans le salon sans ouvrir de fil. Le salon constitue une conversation continue. Grâce au suivi interne des sessions, les messages suivants reprennent la même session Claude jusqu’à sa réinitialisation par `/clear`.

#### Salons de discussion seule

Pour masquer l’interface technique (encarts d’outils, blocs de réflexion, avis de début et de fin de session, listes de tâches) et afficher **seulement les réponses textuelles de Claude** dans certains salons, utilisez ce réglage. Il convient aux salons publics suivis par des personnes sans connaissances techniques.

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 444},
    chat_only_channel_ids={444},  # only text shown in #444; tool details hidden
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Autre possibilité, une variable d’environnement avec les identifiants de salons séparés par des virgules.

```
CHAT_ONLY_CHANNEL_IDS=444,555
```

En mode discussion seule, les demandes d’autorisation et les questions `AskUserQuestion` restent **toujours visibles**, quel que soit le réglage, car elles exigent une intervention humaine.

## Configuration

Consultez le guide de [récupération à l’exécution et limites du service de contrôle](../../runtime-reliability.md) pour les délais d’inactivité, nouvelles tentatives de livraison des pièces jointes, identifiants et retours arrière au démarrage.

| Variable | Description | Par défaut |
|----------|-------------|---------|
| `DISCORD_BOT_TOKEN` | Jeton de votre bot Discord | (obligatoire) |
| `DISCORD_CHANNEL_ID` | Identifiant du salon de discussion avec Claude | (obligatoire) |
| `CCDB_BACKEND` | Moteur à utiliser parmi `claude`, `codex`, `local`, `agui`, `pi` ou `antigravity` | `claude` |
| `CCDB_COMMAND` | Chemin ou nom de l’exécutable CLI (remplace `CLAUDE_COMMAND`). Utilisé par l’exécuteur initial choisi selon `CCDB_BACKEND`. Les deux variables propres aux moteurs ci-dessous prennent le relais lors d’un changement à chaud par `/backend`. | _(auto: `claude` ou `codex`)_ |
| `CCDB_CLAUDE_COMMAND` | Chemin explicite de la CLI Claude. Utilisé par `BackendFactory` lorsque `/backend claude` est actif, indépendamment de la valeur initiale de `CCDB_BACKEND`. Repli sur `CLAUDE_COMMAND` puis `claude` (PATH). | (facultatif) |
| `CCDB_CODEX_COMMAND` | Chemin explicite de la CLI OpenAI Codex. Obligatoire sous systemd car le PATH du service ne comprend pas `~/.npm-global/bin` par défaut. Repli sur `codex` (PATH). | (facultatif) |
| `CCDB_CODEX_SANDBOX_OVERRIDE` | Remplacement facultatif de `--sandbox` pour Codex sur tout le déploiement par `read-only`, `workspace-write` ou `danger-full-access`. Laissez vide pour le réglage par défaut de la CLI. Réservez `danger-full-access` aux cas où l’isolation externe de l’hôte est fiable et où les restrictions des espaces de noms du système empêchent le démarrage du bac à sable de Codex. Ce paramètre est volontairement inaccessible par fil. | (facultatif) |
| `CCDB_AGUI_URL` | URL HTTP(S) exacte d’exécution pour `/backend agui`. Redirections refusées. | (obligatoire pour `agui`) |
| `CCDB_AGUI_TOKEN` | Jeton Bearer facultatif du service AG-UI. Retiré de l’environnement des sous-processus Claude et Codex. | (facultatif) |
| `CCDB_AGY_COMMAND` | Chemin explicite de la CLI Google Antigravity (`agy`) utilisée par `/backend antigravity`. agy s’installe dans `~/.local/bin`, généralement absent du PATH d’une unité systemd. Repli sur `agy` (PATH). Voir [Antigravity](../../backends.md#google-antigravity-agy). | (facultatif) |
| `CCDB_PI_COMMAND` | Chemin explicite de la CLI [pi](https://github.com/earendil-works/pi). Repli sur `pi` (PATH). | (facultatif) |
| `CCDB_PI_ALLOW_UNSANDBOXED` | La valeur `1` est nécessaire pour autoriser tout lancement par `/backend pi`. En mode non interactif, pi n’a ni bac à sable ni boucle d’approbation. ccdb refuse donc par défaut le tour pour éviter une exécution sans isolation. Voir [moteur pi](../../pi-backend.md). | `0` (moteur refusé) |
| `CCDB_PI_MODEL` | Nom complet du modèle pi par défaut (`anthropic/claude-opus-5`, `ollama/gpt-oss:120b`). Sinon pi choisit son propre modèle, auquel les identifiants du compte ne donnent pas forcément accès. `/model set` remplace ce choix par fil ou globalement. Voir [moteur pi](../../pi-backend.md). | (facultatif) |
| `CCDB_PI_HOME` | Répertoire de configuration de pi si différent de `~/.pi`. Sert uniquement à localiser le catalogue des modèles lu par l’autocomplétion de `/model`. | `~/.pi` |
| `CONTEXT_LINKS_CONFIG` | Chemin du fichier JSON de liens contextuels lu par `ContextLinksCog`. Un fichier absent ou mal formé désactive silencieusement la fonction. | `context_links.json` |
| `CCDB_PUBLIC_API_URL` | URL de base d’un service HTTPS redirigeant `/open/obsidian?vault=…&file=…` vers l’URI `obsidian://` correspondante. Permet d’afficher les liens Obsidian comme boutons Discord cliquables au lieu de texte dans l’encart. ccdb ne fournit pas cette redirection. | (facultatif) |
| `CCDB_PI_APPROVE_PROJECT` | Avec `1`, pi peut charger les réglages, compétences et extensions `.pi/` du projet. Désactivé par défaut pour empêcher un dépôt extrait de reconfigurer l’agent qui y travaille. | `0` |
| `CCDB_PI_CLAUDE_PLUGIN_SKILLS` | Transmet à pi sous forme de `--skill` les compétences de toutes les extensions Claude Code activées au niveau de l’utilisateur. Un fil pi conserve ainsi les compétences des extensions d’un fil Claude. Désactivation avec `0`. | `1` |
| `PATH` | Chemin de recherche des exécutables pour le bot **et toutes les sessions CLI qu’il lance**, car elles héritent de son environnement. Sous systemd, définissez-le dans `.env`. systemd lance les unités avec un PATH minimal sans lire `~/.bashrc` ni `~/.profile`. Voir [PATH des outils](#toolchain-path--set-it-in-env). | (hérité du processus parent) |
| `CCDB_MODEL` | Modèle à utiliser (remplace `CLAUDE_MODEL`) | `sonnet` |
| `CCDB_MODEL_DISCOVERY` | Avec `0`, l’autocomplétion de `/model` utilise toujours les suggestions statiques sans demander à l’API des modèles Anthropic lesquels sont visibles avec vos identifiants ni lire les catalogues CLI locaux de Codex et pi. La détection en lecture seule utilise l’authentification de la CLI Claude Code et revient déjà automatiquement à la liste statique hors ligne, sans authentification ou sur Bedrock, Vertex et Foundry. | `1` |
| `CCDB_PERMISSION_MODE` | Mode d’autorisation de la CLI (remplace `CLAUDE_PERMISSION_MODE`) | `acceptEdits` |
| `CCDB_STATUS_LANG` | Langue des libellés de la ligne d’état Codex (`週次` / `クレジット` / `上限到達`). Avec `en`, ils deviennent `7d` / `credits` / `limit reached`, comme le reste de l’interface anglaise. Valeur inconnue, repli sur `ja`. Seuls les libellés changent. Les instructions japonaises et la détection des expressions restent intactes. | `ja` |
| `CCDB_PERMISSION_TIMEOUT_SECONDS` | Durée d’attente d’une réponse à une demande d’autorisation avant qu’elle soit considérée comme refusée. Voir [Modes d’autorisation](#modes-dautorisation--ce-qui-fonctionne-en-mode--p) | `120` |
| `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` | Ignorer toutes les vérifications d’autorisation (remplace `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS`) | `false` |
| `CCDB_WORKING_DIR` | Répertoire de travail de la CLI (remplace `CLAUDE_WORKING_DIR`) | répertoire courant |
| `CCDB_ALLOWED_TOOLS` | Outils autorisés séparés par des virgules (remplace `CLAUDE_ALLOWED_TOOLS`) | (facultatif) |
| `CCDB_CHANNEL_IDS` | Identifiants de salons supplémentaires séparés par des virgules (remplace `CLAUDE_CHANNEL_IDS`) | (facultatif) |
| `CLAUDE_COMMAND` | Chemin ou nom de l’exécutable Claude (ancien nom, préférer `CCDB_COMMAND`). Permet d’imposer une version précise comme `CLAUDE_COMMAND=/usr/local/lib/node_modules/@anthropic-ai/claude-code@2.1.77/cli.js` pour éviter les régressions des nouvelles versions. | `claude` |
| `CLAUDE_MODEL` | Modèle à utiliser (ancien nom, préférer `CCDB_MODEL`) | `sonnet` |
| `CLAUDE_PERMISSION_MODE` | Mode d’autorisation de la CLI (ancien nom, préférer `CCDB_PERMISSION_MODE`) | `acceptEdits` |
| `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | Ignorer toutes les vérifications d’autorisation (ancien nom, préférer `CCDB_DANGEROUSLY_SKIP_PERMISSIONS`) | `false` |
| `CLAUDE_WORKING_DIR` | Répertoire de travail de Claude (ancien nom, préférer `CCDB_WORKING_DIR`) | répertoire courant |
| `MAX_CONCURRENT_SESSIONS` | Maximum de sessions Claude CLI parallèles toutes sources confondues (discussions, compétences, planificateur, webhooks). La limite modifiée depuis [Ebi AI Console](../../console.md#running-work) (1 à 32) est enregistrée et prime sur cette valeur au redémarrage. | `3` |
| `SESSION_TIMEOUT_SECONDS` | Délai d’**inactivité** de la session en secondes, remis à zéro à chaque sortie. Un flux actif peut donc durer plus longtemps. Utilisez `0` pour désactiver explicitement le délai. | `300` |
| `CCDB_PR_COMPLETION_OWNER` | Propriétaire GitHub dont les PR `session/<thread_id>` hors brouillon déclenchent une reprise automatique unique pour finalisation. Exige `gh` authentifié. Vide pour désactiver. | (facultatif) |
| `DISCORD_OWNER_ID` | Identifiant de l’utilisateur à mentionner lorsque Claude attend une saisie | (facultatif) |
| `COORDINATION_CHANNEL_ID` | Identifiant du salon de repli par défaut pour AI Lounge | (facultatif) |
| `CCDB_MENTION_ANYWHERE` | Si vrai, une mention appelle Claude dans tout salon ou fil du serveur. Avec `false`, le bot écoute uniquement les salons configurés. | `true` |
| `CCDB_THREAD_CONTEXT_DAYS` | Nombre de jours d’historique du salon ou du fil ajoutés avant les instructions quand une mention y appelle Claude (`0` désactive) | `7` |
| `MENTION_ONLY_CHANNEL_IDS` | Identifiants des salons retirés de la liste sans mention obligatoire, séparés par des virgules (ancien réglage, omettre un salon a désormais le même effet) | (facultatif) |
| `INLINE_REPLY_CHANNEL_IDS` | Identifiants des salons à réponse directe sans création de fil, séparés par des virgules | (facultatif) |
| `CHAT_ONLY_CHANNEL_IDS` | Identifiants des salons de discussion seule séparés par des virgules. Seules les réponses textuelles de Claude apparaissent. Tous les encarts techniques (outils, réflexion, session, tâches) sont masqués. | (facultatif) |
| `WORKTREE_BASE_DIR` | Répertoire parent des dépôts à parcourir pour trouver les arbres des sessions. Fortement recommandé car les sessions reçoivent toujours la consigne de créer `wt-{thread_id}` et rien ne les retire si ce champ reste vide. | (facultatif) |
| `CLI_SESSIONS_PATH` | Chemin de `~/.claude/projects` pour détecter les sessions CLI (active `/sync-sessions`) et rechercher dans les transcriptions (`/search body:True`, `GET /api/search?body=1`). La valeur standard `~/.claude/projects` permet la recherche sans configuration partout où Claude Code a déjà tourné. | (facultatif) |
| `CUSTOM_COGS_DIR` | Répertoire des fichiers de Cogs personnalisés à charger au démarrage (voir [Cogs personnalisés](#custom-cogs-extend-without-forking)) | (facultatif) |
| `CLAUDE_ALLOWED_TOOLS` | Outils autorisés pour la CLI Claude séparés par des virgules (ancien nom, préférer `CCDB_ALLOWED_TOOLS`) | (facultatif) |
| `CLAUDE_CHANNEL_IDS` | Identifiants des salons supplémentaires séparés par des virgules pour la configuration multisalons (ancien nom, préférer `CCDB_CHANNEL_IDS`) | (facultatif) |
| `CCDB_SPAWN_THREAD_MARKER` | Préfixe des titres des fils ouverts par `POST /api/spawn` pour reconnaître ceux lancés par les agents dans la liste du salon. Chaîne vide pour désactiver. | `🤖` |
| `CCDB_SPAWN_PARENT_MARKER` | Préfixe placé devant le nom d’un fil ayant lancé des enfants. Chaîne vide pour désactiver. | `🌳` |
| `CCDB_DONE_THREAD_MARKER` | Préfixe des fils déclarés terminés par l’agent, retiré à la prochaine réponse humaine. Chaîne vide pour désactiver. | `✅` |
| `CCDB_WAITING_THREAD_MARKER` | Préfixe de fin de tour en attente d’une personne (AskUserQuestion ouvert ou `POST /api/threads/{id}/waiting`), retiré à la prochaine réponse humaine. Chaîne vide pour désactiver. | `❓` |
| `CCDB_REVIEW_THREAD_MARKER` | Préfixe de fin de tour avec livrable à examiner (`POST /api/threads/{id}/review`), retiré à la prochaine réponse humaine. Chaîne vide pour désactiver. | `👀` |
| `CCDB_ACTION_THREAD_MARKER` | Préfixe de fin de tour avec tâche à effectuer hors discussion (`POST /api/threads/{id}/action`), retiré à la prochaine réponse humaine. Chaîne vide pour désactiver. | `📋` |
| `CCDB_ERROR_THREAD_MARKER` | Préfixe de fin de tour en erreur, retiré à la prochaine réponse humaine. Chaîne vide pour désactiver. | `⚠️` |
| `CCDB_SETTLE_TURNS` | Lorsqu’un tour se termine sans carte, sans candidature à la clôture et sans rien qui relance la conversation, demander une fois à l’agent quelle est la suite, puis, si cela ne suffit pas, envoyer une carte à la personne. `0` pour désactiver. Voir [Comment un tour se termine](../../turn-endings.md). | `1` |
| `CCDB_SCHEDULED_THREAD_MARKER` | Préfixe indiquant qu’une tâche planifiée attend de publier dans le fil. Retiré au déclenchement, à la désactivation ou à la suppression de la tâche. Chaîne vide pour désactiver. | `⏰` |
| `CCDB_JOBS_DIR` | Dossier des fichiers `*.toml` qui définissent vos [tâches privées](../../private-jobs.md) | `jobs.d` à côté de la base de données du relais |
| `CCDB_JOBS_HOST` | Ce qui exécute les tâches privées : `console`, ou `process` lorsque `ccdb jobs serve` s’en charge. Voir [Tâches longues](../../private-jobs.md#long-jobs-run-them-outside-the-console) | la Console, jusqu’à ce que `ccdb jobs serve` les ait exécutées une fois |
| `CCDB_AUTOMATION_JOBS_URL` | Adresse d’une liste JSON des tâches d’un planificateur externe, affichée sur l’écran Schedules. Voir [le format](../../schedules.md#show-the-jobs-of-your-own-scheduler) | (facultatif) |
| `CCDB_WAIT_CWD_ROOTS` | Répertoires sous lesquels doit se trouver le `cwd` d’une commande de vérification d’attente (séparés par `os.pathsep`, vérifiés après `realpath`) | répertoire personnel de l’utilisateur du relais |
| `THREAD_INBOX_ENABLED` | Active la boîte de réception persistante des fils (classement en `waiting`/`done`/`ambiguous` par `claude -p`, affichage dans le tableau des fils) | `false` |
| `THREAD_AUTO_RENAME` | Propose des titres courts pour les nouveaux fils Discord et les conversations créées par la saisie rapide de la Console, y compris en mode Console seule. Un appel à la CLI Claude en arrière-plan peut réexaminer le titre après trois réponses humaines et 15 minutes. Les titres explicites et les libellés existants restent protégés. Voir [titres automatiques](reference.md#titres-automatiques-des-conversations). | `false` |
| `CCDB_ACCOUNT_POOLS_FILE` | Chemin du fichier TOML énumérant par moteur les répertoires de profils Claude Code et Codex déjà connectés et la stratégie de sélection par session ou tour. Validation au démarrage. Sans réglage, une connexion implicite par moteur. Voir [Groupes de comptes](../../account-pools.md). | (facultatif) |
| `CCDB_CLI_ENV_FILE` | Chemin d’un fichier `KEY=VALUE` dont les variables rejoignent l’environnement du sous-processus CLI à chaque appel. Effet immédiat sans redémarrage du bot, utile pour un routage temporaire de l’API (par exemple Azure Foundry). | (facultatif) |
| `CCDB_LOG_FILE` | Chemin d’un journal. Ajoute une rotation des fichiers (10 Mo × 5 sauvegardes) à la sortie standard par défaut. Utile pour la surveillance et les alertes. | (facultatif) |
| `API_HOST` | Adresse d’écoute de l’API REST | `127.0.0.1` |
| `API_PORT` | Port de l’API REST (active l’API si défini) | (facultatif) |
| `CCDB_API_SECRET` | Secret Bearer facultatif du service de contrôle, aussi transmis aux exécuteurs de session. Obligatoire hors boucle locale. | (facultatif) |
| `CCDB_CONTROL_PLANE_HOST_GUARD` | Refuse les en-têtes Host et Origin non locaux ainsi que ceux de transfert sur le service de contrôle. `0` lève cette restriction pour les proxys expressément authentifiés. | `1` |
| `CCDB_INGEST_TOKEN` | Jeton Bearer pour `POST /api/ingest` (indépendant de `api_secret`). Sans valeur, le service répond `503`. | (facultatif) |
| `CCDB_INGEST_ENTRA_TENANT_ID` / `CCDB_INGEST_ENTRA_CLIENT_ID` / `CCDB_INGEST_ENTRA_ALLOWED_OIDS` | Accepte aussi un jeton d’accès Entra ID v2 comme Bearer pour l’ingestion et la synchronisation Teams. Les trois valeurs sont requises (liste autorisée d’identifiants d’objet utilisateur séparés par des virgules). Une configuration partielle est journalisée et reste inactive. Cette configuration ou `CCDB_INGEST_TOKEN` active l’écoute externe. | (facultatif) |
| `CCDB_INGEST_ENTRA_SCOPE` | Portée déléguée requise dans `scp` du jeton | `access_as_user` |
| `CCDB_INGEST_REQUIRE_COMPLETE` | Avec `1`, refuse l’ingestion avec `409` si son `attachments_manifest` prouve que des pièces jointes manquent, pour éviter de démarrer une session sur des éléments incomplets. | `0` |
| `CCDB_TEAMS_VAULT_ROOT` | Répertoire où `POST /api/teams/sync` reproduit les fils sources, un fichier par message. Contrôlé par `CCDB_INGEST_TOKEN`. | `{working_dir}/teams` |
| `CCDB_CONSOLE_PORT` | Port d’écoute d’[Ebi AI Console](../../console.md) (nécessite le supplément `console`). Console désactivée si absent et toujours authentifiée (clé d’accès par défaut). | (facultatif) |
| `CCDB_CONSOLE_HOST` | Adresse d’écoute d’Ebi AI Console. Conservez la boucle locale derrière un tunnel. | `127.0.0.1` |
| `CCDB_CONSOLE_ACCESS_TEAM_DOMAIN` | Domaine d’équipe Cloudflare Access (`myteam.cloudflareaccess.com`) dont la console vérifie les JWT | (facultatif) |
| `CCDB_CONSOLE_ACCESS_AUD` | Étiquette AUD de l’application Cloudflare Access devant la console | (facultatif) |
| `CCDB_CONSOLE_ALLOWED_EMAILS` | Adresses électroniques autorisées par Access, séparées par des virgules. Obligatoire avec Access pour que la console reste fermée même en cas d’erreur dans une règle Access. | (facultatif) |
| `CCDB_CONSOLE_TOKEN` | Jeton Bearer d’au moins 32 caractères pour les clients locaux. Employé seul, à réserver à un réseau privé (tailnet, tunnel SSH, boucle locale). | (facultatif) |
| `CCDB_CONSOLE_PASSKEYS` | `0` désactive la connexion par clé d’accès (Access ou jeton alors obligatoire) | `1` |
| `CCDB_CONSOLE_ORIGIN` | Origines autorisées pour la console, séparées par des virgules (par exemple `https://console.example.com`). À définir si un proxy réécrit `Host`. | (selon la requête) |
| `CONSOLE_DRAWIO_ORIGIN` | Origine d’un éditeur draw.io de confiance que vous hébergez, pour [les diagrammes draw.io dans la Console](../../drawio.md) (aperçu de développement). `https://`, ou `http://` uniquement sur `localhost` / `127.0.0.1` | (facultatif) |
| `CCDB_CONSOLE_SESSION_DAYS` | Durée de connexion à la console en jours | `30` |
| `CCDB_CONSOLE_ENROLL` | `1` inscrit au démarrage un nouveau code de configuration à usage unique, même si des clés existent déjà (récupération après perte de toutes les clés d’accès). | (facultatif) |
| `CCDB_CONSOLE_OIDC_ADDS_PASSKEYS` | `1` autorise une session Google ou Entra ID à inviter un nouvel appareil sous **🔑 Passkeys → Add a device**. La suppression reste réservée aux sessions par clé d’accès. Utile pour les appareils refusés par le fournisseur d’identité, par exemple hors Intune. | (facultatif) |
| `CCDB_CONSOLE_TRIAGE` | `0` désactive le [tri automatique](../../console.md#automatic-triage) de la console (priorité, échéance, prochaine étape et lieu estimés par un modèle rapide). | `1` |
| `CCDB_CONSOLE_TRIAGE_MODEL` | Modèle de tri du moteur Claude (`claude --model`) | `haiku` |
| `CCDB_CONSOLE_TIDY_MODEL` | Modèle qui lit les fils pour [**Let the AI check and complete**](../../console.md#letting-the-ai-check-and-complete) sur le moteur Claude | `sonnet` |
| `CCDB_CONSOLE_TRIAGE_CODEX_MODEL` | Modèle de tri du moteur Codex (`codex exec -m`) | (le moins cher du catalogue Codex) |
| `EBI_WORKSPACE_NOTES_FOLDER` | Chemin absolu du dossier de notes pour l’[intégration Workspace à la console](../../console.md#optional-ebi-workspace) facultative. Doit contenir `02_Contexts`. Accepte aussi `CLAUDE_WORKSPACE_NOTES_FOLDER`. Sans réglage, vérifie `${XDG_CONFIG_HOME:-~/.config}/ebi-workspace/notes-folder` puis les mêmes variables sous `env` dans `~/.claude/settings.local.json`. Aucun coffre par défaut n’est déduit. | (facultatif) |

### Modes d’autorisation — ce qui fonctionne en mode `-p`

Via ccdb, la CLI Claude Code fonctionne en **mode `-p` non interactif**. La CLI n’a pas de terminal où poser ses questions. ccdb transmet donc ses demandes d’autorisation à la Console, à Discord ou à Teams, où vous les acceptez ou les refusez. Une demande restée sans réponse pendant deux minutes (`CCDB_PERMISSION_TIMEOUT_SECONDS`) est considérée comme refusée, et Claude continue sans cette étape. Pour le travail exécuté en votre absence, choisissez un mode qui ne demande rien. Voir [Planifications](../../schedules.md#permissions-when-nobody-is-there).

| Mode | Comportement en mode `-p` | Recommandation |
|------|----------------------|----------------|
| `default` | ⚠️ Demande avant les modifications et la plupart des commandes | Quand vous voulez décider de chaque étape et êtes là pour répondre |
| `acceptEdits` | ⚠️ Edit et Write approuvés automatiquement, demande avant la plupart des commandes Bash | La valeur par défaut. Convient tant que vous êtes là pour répondre |
| `bypassPermissions` | ✅ Tous les outils approuvés | Fonctionne, mais préférer l’option ci-dessous |
| **`auto`** | ✅ **Sécurité par classification IA**, approbation automatique des opérations sûres et blocage des opérations dangereuses | **Recommandé** pour le meilleur équilibre entre sécurité et facilité d’utilisation |
| `plan` | ✅ Classification IA privilégiant la lecture seule, proche du mode auto mais plus prudente | Pour les tâches surtout axées sur la lecture |
| **`CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`** | ✅ **Tous les outils approuvés sans contrôle de sécurité** | Ancien mode « yolo », à utiliser quand le mode auto est trop restrictif |

**Notre recommandation.** Définissez `CLAUDE_PERMISSION_MODE=auto`. Le mode auto utilise un classificateur IA pour approuver automatiquement les opérations sûres (édition de fichiers, tests locaux, push Git vers la branche de travail) et bloquer les opérations dangereuses (push forcé, déploiements en production, fuite d’identifiants). Claude bénéficie ainsi d’une autonomie complète en développement courant sans le risque de tout autoriser en mode yolo.

**Repli sur le mode yolo.** Si le mode auto bloque des opérations nécessaires, définissez `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true` à la place. Comme ccdb contrôle déjà via `allowed_user_ids` qui peut interagir avec Claude, les contrôles d’autorisation de la CLI ajoutent des contraintes sans avantage de sécurité significatif selon le projet. Le mot « dangerously » reflète l’avertissement général de la CLI. Dans le contexte de ccdb où l’accès est déjà contrôlé, ce choix peut être pratique.

> **Remarque.** Lorsque `CLAUDE_PERMISSION_MODE` vaut `auto` ou `plan`, `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` est automatiquement ignoré. Ces modes possèdent leurs propres classificateurs de sécurité que l’option yolo neutraliserait.

**Pour un contrôle précis**, utilisez `CLAUDE_ALLOWED_TOOLS` afin d’autoriser certains outils sans contourner toutes les autorisations.

```env
# Example: allow file operations and code execution, but not web access
CLAUDE_ALLOWED_TOOLS=Bash,Read,Write,Edit,Glob,Grep

# Example: read-only mode — Claude can explore but not modify
CLAUDE_ALLOWED_TOOLS=Read,Glob,Grep
```

Les noms courants sont `Bash`, `Read`, `Write`, `Edit`, `Glob`, `Grep`, `WebFetch`, `WebSearch` et `NotebookEdit`. Définissez `CLAUDE_PERMISSION_MODE=default` en utilisant cette option car les autres modes peuvent primer.

**Modification à chaud depuis Discord.** Utilisez `/tools-set` pour modifier les outils autorisés sans redémarrer le bot. Le réglage est enregistré et s’applique immédiatement à toutes les nouvelles sessions. Utilisez `/tools-show` pour voir la configuration actuelle ou `/tools-reset` pour rétablir la valeur par défaut de `.env`.

> **Boutons d’autorisation dans Discord.** Lorsqu’un mode demande l’autorisation, comme `default` ou `acceptEdits`, Claude émet des événements `permission_request` et ccdb affiche les boutons Allow et Deny dans le fil. L’entrée standard reste ouverte (mode d’entrée stream-json) pour que le bot puisse transmettre les réponses à Claude. En mode `auto` ou `plan`, Claude décide lui-même de la plupart des autorisations. Lorsque `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true` (mode yolo), ccdb **approuve automatiquement** et immédiatement tous les événements `permission_request` sans afficher les boutons. Cela contourne une régression de la CLI (v2.1.78 et suivantes, ticket amont [#35895](https://github.com/anthropics/claude-code/issues/35895)) où `--dangerously-skip-permissions` ne contourne pas le contrôle des chemins sensibles au niveau des fichiers.

## Configuration du bot Discord

1. Créez une application sur le [portail développeur Discord](https://discord.com/developers/applications).
2. Créez un bot et copiez son jeton.
3. Activez **Message Content Intent** sous Privileged Gateway Intents.
4. Invitez le bot avec les autorisations suivantes.
   - Send Messages
   - Create Public Threads
   - Send Messages in Threads
   - Add Reactions
   - Manage Messages (pour nettoyer les réactions)
   - Read Message History

## Microsoft Teams

Teams est une interface de production **au même titre que Discord**, développée indépendamment. `claude_discord` et `claude_teams` implémentent chacun le vocabulaire de `claude_code_core.frontend` sans s’importer mutuellement. Le même contrat de conformité est testé sur les deux pour éviter qu’un utilisateur découvre des mois plus tard une lacune côté Teams.

```bash
uv sync --extra teams
python -m claude_teams manifest --out dist/teams-app.zip
```

Le lanceur habituel exécute simultanément Discord et Teams avec `CCDB_FRONTENDS=discord,teams`. Le récepteur public vérifie les jetons Bot Framework et met les activités en file. Le composant privé `ActivityPuller` les consomme par connexion sortante, transmet chaque demande au même exécuteur de sessions que Discord et renvoie le résultat à Teams. L’hôte des sessions n’a besoin d’aucune écoute entrante Teams.

L’interface Teams a son propre fonctionnement. Une réponse que Discord découpe en quinze messages arrive **en un seul**. La colonne d’encarts produite par les appels d’outils Discord devient **une seule carte mise à jour en continu**. Teams autorise 1 800 opérations par heure et par conversation. Le modèle Discord épuiserait le budget d’une longue session rien qu’en alimentant l’historique.

Les demandes permettent une réponse. Un clic sur une carte produit une invocation, contrôlée par rapport à la conversation d’origine, qui débloque la session en attente. Une demande d’autorisation sans réponse entraîne un refus, tout comme une carte impossible à publier. Une demande invisible ne doit pas être moins contraignante qu’une demande restée sans réponse.

Dans les discussions personnelles Teams, le consentement au transfert de fichier utilise une URL de téléversement à usage unique. Son hôte est vérifié parmi les domaines de Microsoft avant tout transfert. La livraison de fichiers dans les canaux n’est pas prise en charge et le relais de file privée ne transmet pas encore l’invocation de consentement. Cette différence impose deux exécutions du contrat de conformité. Une discussion personnelle réussit les 18 contrôles et un canal échoue à un seul contrôle, dont le test vérifie l’identité.

Contrairement à Discord, Teams nécessite un **point de terminaison HTTPS public**, une application Entra, un Azure Bot, un paquet d’application Teams installable et une file entre parties publique et privée. Les valeurs dépendent du locataire. Aucun manifeste universel versionné ne pourrait donc être à la fois sûr et correct.

Suivez le [guide complet de configuration de Teams](../../teams-setup.md) de l’enregistrement au premier aller-retour Teams → agent → Teams. Consultez le [fonctionnement de l’interface Teams](../../teams.md) pour les détails des capacités et le [modèle de sécurité du relais](../../teams-relay.md) pour la frontière de confiance et les mesures en fonctionnement.

---

[Possibilités](features.md) · [Référence des fonctionnalités](reference.md) · **Prise en main** · [Automatisation, planificateur et API REST](automation.md) · [Architecture et historique du projet](architecture.md)
