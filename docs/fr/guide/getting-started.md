# Premiers pas et configuration

[Retour à l’accueil](../README.md)

## Démarrage Rapide — Claude ou Codex dans Discord en 5 Minutes

**Prérequis :**

- Python 3.12+
- Au moins l'un des deux :
  - [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) — installé et authentifié (`claude login`). Recommandé pour les abonnés Anthropic Pro/Max.
  - [OpenAI Codex CLI](https://github.com/openai/codex) — `npm install -g @openai/codex` puis `codex login`. Utilise votre abonnement ChatGPT Plus/Pro/Business existant.
- Vous pouvez installer les deux. Basculez entre eux à l'exécution avec `/backend` (voir [Changement de Backend](features.md#changement-de-backend--claude--codex-à-la-demande)).

**Support des plateformes :** Principalement développé et testé sur **Linux**. macOS et Windows sont pris en charge et passent la CI, mais reçoivent moins de tests réels — les rapports de bugs sont les bienvenus.

### Étape 1 — Créer un Bot Discord (une fois, ~2 minutes)

1. Allez sur [discord.com/developers/applications](https://discord.com/developers/applications) → **New Application**
2. Naviguez vers **Bot** → activez **Message Content Intent** sous Privileged Gateway Intents
3. Copiez le **Token** du bot
4. Allez dans **OAuth2 → URL Generator** : Portées `bot` + `applications.commands`, Permissions : Send Messages, Create Public Threads, Send Messages in Threads, Add Reactions, Manage Messages, Read Message History
5. Ouvrez l'URL générée → invitez le bot sur votre serveur

### Étape 2 — Exécuter l'Assistant de Configuration

Pas besoin de cloner ni d'éditer `.env` — l'assistant le fait pour vous :

```bash
# With uvx (no install needed):
uvx --from "git+https://github.com/ebibibi/ebi-agent-chat-relay.git" ccdb setup

# Or after cloning:
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv run ccdb setup
```

L'assistant va :
1. Valider votre token de bot auprès de l'API Discord
2. **Lister automatiquement les canaux disponibles** — choisissez simplement un numéro (pas d'ID à copier)
3. Demander votre répertoire de travail et votre préférence de modèle
4. Écrire `.env` et proposer de démarrer le bot immédiatement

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

### Démarrer / Arrêter

```bash
ccdb start    # start the bot (reads .env in current dir)
ccdb start --env /path/to/.env   # custom .env location
```

Envoyez un message dans le canal configuré — Claude répondra dans un nouveau fil.

### Exécuter comme Service systemd (Production)

Pour les déploiements en production, exécutez le bot sous systemd afin qu'il démarre au boot et redémarre automatiquement en cas d'échec.

Le dépôt fournit un modèle prêt à adapter (`discord-bot.service`) et un script de pré-démarrage (`scripts/pre-start.sh`). Copiez-les et personnalisez-les :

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

**Ce que fait `scripts/pre-start.sh`** (exécuté comme `ExecStartPre` avant le processus du bot) :

1. **`git pull --ff-only`** — récupère le dernier code depuis `origin main`
2. **`uv sync`** — maintient les dépendances synchronisées avec `uv.lock`
3. **Validation des imports** — vérifie que `claude_discord.main` s'importe proprement
4. **Rollback automatique** — si l'import échoue, revient au commit précédent et réessaie ; publie une notification via webhook Discord en cas d'échec ou de succès
5. **Nettoyage des worktrees** — supprime les worktrees git périmés laissés par des sessions plantées

Le script détecte dynamiquement la racine du dépôt (via `readlink -f` sur `$0`), donc il fonctionne pour tout utilisateur quel que soit l'endroit où il a cloné le dépôt — aucune édition de chemin nécessaire dans le script lui-même. Il découvre aussi automatiquement le binaire `uv` depuis le `PATH` ; surchargez via la variable d'environnement `CCDB_UV_BIN` si besoin.

Le script nécessite la variable `DISCORD_WEBHOOK_URL` dans `.env` pour les notifications d'échec (optionnel — le script fonctionne sans).

#### PATH de la chaîne d'outils — définissez-le dans `.env`

systemd démarre une unité avec un `PATH` par défaut minimal (typiquement `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`) et ne source jamais `~/.bashrc` ni `~/.profile`. Le bot hérite de ce `PATH`, tout comme chaque session Claude/Codex qu'il crée — les sessions s'exécutent avec l'environnement du bot, moins les secrets retirés.

Le résultat est déroutant : un build qui fonctionne dans votre terminal échoue dans une session Discord, ou s'exécute silencieusement contre un binaire système plus ancien, parce que les outils installés sous `~/.local/bin` ou `~/.npm-global/bin` sont invisibles pour le service.

Comme le service charge `.env` via `EnvironmentFile=`, définir `PATH` là-bas corrige le bot et toutes les sessions d'un coup :

```bash
# .env — match your interactive shell's PATH
PATH=/home/you/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin
```

Redémarrez le service (`sudo systemctl restart mybot.service`), puis confirmez depuis une session Discord en demandant à Claude d'exécuter `which node && node --version`.

### Cogs Personnalisés (Étendez Sans Forker)

Ajoutez vos propres fonctionnalités en déposant des fichiers Python dans un répertoire — sans fork, sans sous-classe, sans package :

```bash
ccdb start --cogs-dir ./my-cogs/
# Or: CUSTOM_COGS_DIR=./my-cogs ccdb start
```

Chaque fichier `.py` du répertoire doit exposer un `async def setup(bot, runner, components)` :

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

Les fichiers préfixés par `_` sont ignorés. Si un Cog échoue au chargement, les autres se chargent quand même normalement.

Voir [`examples/ebibot/`](../../../examples/ebibot) pour un exemple complet et réel avec rappels, auto-mise à jour et synchronisation de docs.

**Exemples intégrés dans `examples/ebibot/cogs/` :**

| Cog | Objectif |
|-----|---------|
| `ReminderCog` | Planification de rappels basée sur Discord |
| `AutoUpgradeCog` | Mise à jour de package déclenchée par webhook |
| `DocsSyncCog` | Synchronisation automatique de la documentation au push |
| `AlertResponderCog` | Surveillance d'alertes générique — transfère les alertes des systèmes de monitoring vers Discord et déclenche une session d'investigation Claude Code |

---

### Bot Minimal (Installer comme Package)

Si vous avez déjà un bot discord.py, ajoutez plutôt ccdb comme package :

```bash
uv add git+https://github.com/ebibibi/ebi-agent-chat-relay.git
```

Créez un `bot.py` :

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

`setup_bridge()` connecte automatiquement tous les Cogs. Mettez à jour vers la dernière version :

```bash
uv lock --upgrade-package claude-code-discord-bridge && uv sync
```

#### Configuration Multi-Canal

Pour déployer le bot sur plusieurs canaux Discord, passez `claude_channel_ids` en plus de (ou à la place de) `claude_channel_id` :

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

Chaque canal est totalement indépendant — les messages dans l'un des canaux configurés créent un nouveau fil de session Claude, et les commandes `/skill` fonctionnent dans tous. `claude_channel_id` est conservé pour rétrocompatibilité et sert de cible de repli pour la création de fils lorsque la commande `/skill` est invoquée en dehors d'un canal configuré.

#### Canaux Sur Mention Uniquement

Pour que le bot ne réponde **que lorsqu'il est @mentionné** dans certains canaux (utile pour les canaux partagés où vous ne voulez pas qu'il réagisse à chaque message) :

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 222},
    mention_only_channel_ids={222},  # bot ignores messages in #222 unless @mentioned
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Ou via une variable d'environnement (IDs de canaux séparés par des virgules) :

```
MENTION_ONLY_CHANNEL_IDS=222,333
```

Les fils **héritent de la politique de leur canal parent**. Un fil qu'un humain crée dans un canal sur mention uniquement ne démarre pas de session Claude — sinon n'importe qui pourrait contourner le réglage juste en ouvrant un fil. Claude n'intervient dans un tel fil que lorsque :

- le bot est explicitement **@mentionné** dans le message, ou
- ccdb **possède déjà le fil** — un fil de session que le bot a créé, ou un fil créé via `/api/spawn`. Une fois qu'une session existe, chaque réponse est traitée normalement sans nécessiter de mention.

Les fils sous des canaux qui *ne* figurent *pas* dans `mention_only_channel_ids` ne sont pas affectés et sont toujours traités.

#### Canaux à Réponse en Ligne

Pour que le bot réponde **directement dans le canal** (sans créer de fil) pour certains canaux (utile pour les canaux de commandes personnels où les fils ajoutent un encombrement inutile) :

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 333},
    inline_reply_channel_ids={333},  # bot replies inline in #333, no thread created
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Ou via une variable d'environnement (IDs de canaux séparés par des virgules) :

```
INLINE_REPLY_CHANNEL_IDS=333,444
```

En mode réponse en ligne, la réponse de Claude est envoyée directement comme message dans le canal plutôt que de créer un nouveau fil. Les sessions sont tout de même suivies en interne, donc les messages de suivi dans le canal continuent la même session Claude.

#### Canaux en Chat Uniquement

Pour masquer l'UI technique (embeds d'outils, blocs de réflexion, avis de début/fin de session, listes de tâches) et n'afficher **que les réponses textuelles de Claude** dans certains canaux — utile pour les canaux publics où des utilisateurs non techniques observent :

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 444},
    chat_only_channel_ids={444},  # only text shown in #444; tool details hidden
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Ou via une variable d'environnement (IDs de canaux séparés par des virgules) :

```
CHAT_ONLY_CHANNEL_IDS=444,555
```

En mode chat uniquement, les demandes de permission et les invites `AskUserQuestion` sont **toujours affichées** quel que soit le réglage — elles nécessitent une saisie humaine et doivent être visibles.

## Configuration

| Variable | Description | Défaut |
|----------|-------------|--------|
| `DISCORD_BOT_TOKEN` | Votre token de bot Discord | (requis) |
| `DISCORD_CHANNEL_ID` | ID de canal pour le chat Claude | (requis) |
| `CCDB_BACKEND` | Backend CLI à utiliser : `claude` (Claude Code CLI) ou `codex` (OpenAI Codex CLI) | `claude` |
| `CCDB_COMMAND` | Chemin ou nom du binaire CLI (remplace `CLAUDE_COMMAND`). Utilisé par le runner initial choisi selon `CCDB_BACKEND` ; supplanté par les deux variables par backend ci-dessous lorsque `/backend` bascule à l'exécution. | _(auto : `claude` ou `codex`)_ |
| `CCDB_CLAUDE_COMMAND` | Chemin explicite vers le binaire CLI Claude. Utilisé par `BackendFactory` chaque fois que `/backend claude` est actif, quel que soit le `CCDB_BACKEND` initial. Se rabat sur `CLAUDE_COMMAND`, puis `claude` (PATH). | (optionnel) |
| `CCDB_CODEX_COMMAND` | Chemin explicite vers le binaire CLI OpenAI Codex. Requis lors de l'exécution du bot sous systemd (le PATH par défaut du service n'inclut pas `~/.npm-global/bin`). Se rabat sur `codex` (PATH). | (optionnel) |
| `PATH` | Chemin de recherche des binaires pour le bot **et chaque session CLI qu'il crée** — les sessions héritent de l'environnement du bot. Définissez-le dans `.env` lors de l'exécution sous systemd, qui démarre les unités avec un PATH minimal et ne lit jamais `~/.bashrc` / `~/.profile`. Voir [PATH de la chaîne d'outils](getting-started.md#path-de-la-chaîne-doutils--définissez-le-dans-env). | (hérité du processus parent) |
| `CCDB_MODEL` | Modèle à utiliser (remplace `CLAUDE_MODEL`) | `sonnet` |
| `CCDB_PERMISSION_MODE` | Mode de permission pour la CLI (remplace `CLAUDE_PERMISSION_MODE`) | `acceptEdits` |
| `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` | Ignorer toutes les vérifications de permission — remplace `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | `false` |
| `CCDB_WORKING_DIR` | Répertoire de travail pour la CLI (remplace `CLAUDE_WORKING_DIR`) | répertoire courant |
| `CCDB_ALLOWED_TOOLS` | Liste d'outils autorisés séparés par des virgules (remplace `CLAUDE_ALLOWED_TOOLS`) | (optionnel) |
| `CCDB_CHANNEL_IDS` | IDs de canaux supplémentaires, séparés par des virgules (remplace `CLAUDE_CHANNEL_IDS`) | (optionnel) |
| `CLAUDE_COMMAND` | Chemin ou nom du binaire CLI Claude (nom hérité — préférez `CCDB_COMMAND`). À utiliser pour épingler une version spécifique (par ex. `CLAUDE_COMMAND=/usr/local/lib/node_modules/@anthropic-ai/claude-code@2.1.77/cli.js`) — utile pour éviter les régressions des versions plus récentes de la CLI. | `claude` |
| `CLAUDE_MODEL` | Modèle à utiliser (hérité — préférez `CCDB_MODEL`) | `sonnet` |
| `CLAUDE_PERMISSION_MODE` | Mode de permission pour la CLI (hérité — préférez `CCDB_PERMISSION_MODE`) | `acceptEdits` |
| `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | Ignorer toutes les vérifications de permission (hérité — préférez `CCDB_DANGEROUSLY_SKIP_PERMISSIONS`) | `false` |
| `CLAUDE_WORKING_DIR` | Répertoire de travail pour Claude (hérité — préférez `CCDB_WORKING_DIR`) | répertoire courant |
| `MAX_CONCURRENT_SESSIONS` | Maximum de sessions CLI Claude parallèles sur tous les chemins de code (chat, skills, planificateur, webhooks) | `3` |
| `SESSION_TIMEOUT_SECONDS` | Timeout d'inactivité de session | `300` |
| `DISCORD_OWNER_ID` | ID utilisateur à @-mentionner quand Claude a besoin d'une saisie | (optionnel) |
| `COORDINATION_CHANNEL_ID` | ID de canal utilisé comme repli par défaut pour le canal AI Lounge | (optionnel) |
| `MENTION_ONLY_CHANNEL_IDS` | IDs de canaux (séparés par des virgules) où le bot ne répond que lorsqu'il est @mentionné (les fils sous ces canaux héritent de la politique) | (optionnel) |
| `INLINE_REPLY_CHANNEL_IDS` | IDs de canaux (séparés par des virgules) où le bot répond en ligne (sans créer de fil) | (optionnel) |
| `CHAT_ONLY_CHANNEL_IDS` | IDs de canaux (séparés par des virgules) en mode chat uniquement — seules les réponses textuelles de Claude sont affichées ; tous les embeds techniques (outils, réflexion, infos de session, tâches) sont masqués | (optionnel) |
| `WORKTREE_BASE_DIR` | Répertoire de base à scanner pour les worktrees de session (active le nettoyage automatique) | (optionnel) |
| `CLI_SESSIONS_PATH` | Chemin vers `~/.claude/projects` pour la découverte de sessions CLI (active `/sync-sessions`) | (optionnel) |
| `CUSTOM_COGS_DIR` | Répertoire contenant les fichiers Cog personnalisés à charger au démarrage (voir [Cogs Personnalisés](getting-started.md#cogs-personnalisés-étendez-sans-forker)) | (optionnel) |
| `CLAUDE_ALLOWED_TOOLS` | Liste d'outils autorisés séparés par des virgules pour la CLI Claude (hérité — préférez `CCDB_ALLOWED_TOOLS`) | (optionnel) |
| `CLAUDE_CHANNEL_IDS` | IDs de canaux supplémentaires (séparés par des virgules) pour une configuration multi-canal (hérité — préférez `CCDB_CHANNEL_IDS`) | (optionnel) |
| `THREAD_INBOX_ENABLED` | Activer la boîte de réception de fils persistante (classe les sessions en `waiting`/`done`/`ambiguous` via `claude -p` ; affichée dans le tableau de bord des fils) | `false` |
| `THREAD_AUTO_RENAME` | Renommer automatiquement les titres des nouveaux fils via l'IA Claude — génère un titre court et descriptif à partir du premier message utilisateur via un appel `claude -p` en arrière-plan (ne retarde jamais le démarrage de la session) | `false` |
| `CCDB_CLI_ENV_FILE` | Chemin vers un fichier `KEY=VALUE` dont les variables sont fusionnées dans l'environnement du sous-processus CLI à chaque invocation. Les changements prennent effet immédiatement sans redémarrer le bot. Utile pour un routage d'API temporaire (par ex. Azure Foundry) | (optionnel) |
| `CCDB_LOG_FILE` | Chemin vers un fichier de log. Quand défini, un gestionnaire de fichier rotatif (10 Mo × 5 sauvegardes) est ajouté en plus du gestionnaire stdout par défaut. Utile pour la surveillance et les alertes. | (optionnel) |
| `API_HOST` | Adresse de liaison de l'API REST | `127.0.0.1` |
| `API_PORT` | Port de l'API REST (active l'API REST quand défini) | (optionnel) |
| `CCDB_INGEST_TOKEN` | Jeton Bearer pour `POST /api/ingest` (indépendant de `api_secret`) ; non défini ⇒ l'endpoint répond `503` | (optionnel) |
| `CCDB_INGEST_REQUIRE_COMPLETE` | Mettre à `1` pour refuser une ingestion avec un `409` quand son `attachments_manifest` prouve que des pièces jointes ont été perdues, au lieu de démarrer une session sur des preuves partielles | `0` |

### Modes de Permission — Ce Qui Fonctionne en Mode `-p`

Claude Code CLI s'exécute en **mode `-p` (non interactif)** lorsqu'il est utilisé via ccdb. Dans ce mode, la CLI **ne peut pas demander de permission** — les outils nécessitant une approbation sont immédiatement rejetés. C'est une [contrainte de conception de la CLI](https://code.claude.com/docs/en/headless), pas une limitation de ccdb.

| Mode | Comportement en mode `-p` | Recommandation |
|------|----------------------|----------------|
| `default` | ❌ **Tous les outils rejetés** — inutilisable | Ne pas utiliser |
| `acceptEdits` | ⚠️ Edit/Write auto-approuvés, Bash rejeté (Claude se rabat sur Write pour les opérations de fichiers) | Option minimale viable |
| `bypassPermissions` | ✅ Tous les outils approuvés | Fonctionne, mais préférez le flag ci-dessous |
| **`auto`** | ✅ **Sécurité classée par IA** — opérations sûres auto-approuvées, opérations dangereuses bloquées | **Recommandé** — meilleur équilibre entre sécurité et facilité d'usage |
| `plan` | ✅ Classé par IA (biais lecture seule) — similaire à auto mais plus conservateur | Pour les flux à forte lecture |
| **`CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`** | ✅ **Tous les outils approuvés, aucune vérification de sécurité** | Mode « yolo » hérité — à utiliser quand le mode auto est trop restrictif |

**Notre recommandation :** Définissez `CLAUDE_PERMISSION_MODE=auto`. Le mode auto utilise un classificateur IA pour approuver automatiquement les opérations sûres (éditions de fichiers, tests locaux, git push vers la branche de travail) tout en bloquant les dangereuses (force push, déploiements en production, fuite d'identifiants). Cela donne à Claude une autonomie complète pour le travail de développement normal sans le risque du « tout est permis » du mode yolo.

**Repli vers le mode yolo :** Si le mode auto bloque des opérations dont vous avez besoin, définissez plutôt `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`. Comme ccdb contrôle qui peut interagir avec Claude via `allowed_user_ids`, les vérifications de permission au niveau de la CLI ajoutent des frictions sans bénéfice de sécurité significatif. Le « dangerously » dans le nom reflète l'avertissement général de la CLI ; dans le contexte ccdb où l'accès est déjà verrouillé, c'est un choix pratique.

> **Note :** Lorsque `CLAUDE_PERMISSION_MODE` est défini sur `auto` ou `plan`, `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` est automatiquement ignoré — ces modes ont leurs propres classificateurs de sécurité qui seraient outrepassés par le flag yolo.

**Pour un contrôle fin**, utilisez `CLAUDE_ALLOWED_TOOLS` pour autoriser des outils spécifiques sans contourner entièrement les permissions :

```env
# Example: allow file operations and code execution, but not web access
CLAUDE_ALLOWED_TOOLS=Bash,Read,Write,Edit,Glob,Grep

# Example: read-only mode — Claude can explore but not modify
CLAUDE_ALLOWED_TOOLS=Read,Glob,Grep
```

Noms d'outils courants : `Bash`, `Read`, `Write`, `Edit`, `Glob`, `Grep`, `WebFetch`, `WebSearch`, `NotebookEdit`. Définissez `CLAUDE_PERMISSION_MODE=default` en utilisant ceci (d'autres modes peuvent l'outrepasser).

**Changements à l'exécution via Discord :** Utilisez `/tools-set` pour changer les outils autorisés à l'exécution sans redémarrer le bot. Le réglage est persisté et prend effet immédiatement pour toutes les nouvelles sessions. Utilisez `/tools-show` pour voir la configuration actuelle, ou `/tools-reset` pour revenir au défaut `.env`.

> **Boutons de permission dans Discord :** Lorsque `CLAUDE_PERMISSION_MODE=default`, Claude émet des événements `permission_request` et ccdb affiche des boutons Autoriser/Refuser dans le fil. stdin est toujours maintenu ouvert (mode d'entrée stream-json) pour que le bot puisse renvoyer des réponses à Claude. Si vous utilisez le mode `auto` ou `plan`, Claude gère les permissions automatiquement sans nécessiter d'interaction utilisateur. Lorsque `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true` (mode yolo), ccdb **auto-approuve** immédiatement tout événement `permission_request` — aucun bouton Autoriser/Refuser n'est affiché. C'est un contournement pour une régression de la CLI (v2.1.78+, en amont [#35895](https://github.com/anthropics/claude-code/issues/35895)) où `--dangerously-skip-permissions` échoue à contourner la vérification de chemin sensible au niveau des fichiers.

## Configuration du Bot Discord

1. Créez une nouvelle application sur le [Portail Développeur Discord](https://discord.com/developers/applications)
2. Créez un bot et copiez le token
3. Activez **Message Content Intent** sous Privileged Gateway Intents
4. Invitez le bot avec ces permissions :
   - Send Messages
   - Create Public Threads
   - Send Messages in Threads
   - Add Reactions
   - Manage Messages (pour le nettoyage des réactions)
   - Read Message History
