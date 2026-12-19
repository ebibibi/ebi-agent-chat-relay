# Primeiros passos e configuração

[Voltar ao início](../README.md)

## Início Rápido — Claude ou Codex no Discord em 5 Minutos

**Pré-requisitos:**

- Python 3.12+
- Pelo menos um dos seguintes:
  - [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) — instalado e autenticado (`claude login`). Recomendado para assinantes Anthropic Pro/Max.
  - [OpenAI Codex CLI](https://github.com/openai/codex) — `npm install -g @openai/codex` e depois `codex login`. Usa sua assinatura ChatGPT Plus/Pro/Business existente.
- Você pode instalar ambos. Alterne entre eles em tempo de execução com `/backend` (veja [Troca de Backend](features.md#troca-de-backend--claude--codex-sob-demanda)).

**Suporte de plataforma:** Principalmente desenvolvido e testado no **Linux**. macOS e Windows são suportados e passam no CI, mas recebem menos testes no mundo real — relatos de bugs são bem-vindos.

### Passo 1 — Criar um Bot do Discord (uma vez, ~2 minutos)

1. Vá para [discord.com/developers/applications](https://discord.com/developers/applications) → **New Application**
2. Navegue para **Bot** → habilite **Message Content Intent** em Privileged Gateway Intents
3. Copie o **Token** do bot
4. Vá para **OAuth2 → URL Generator**: Escopos `bot` + `applications.commands`, Permissões: Send Messages, Create Public Threads, Send Messages in Threads, Add Reactions, Manage Messages, Read Message History
5. Abra a URL gerada → convide o bot para seu servidor

### Passo 2 — Execute o Assistente de Configuração

Sem necessidade de clonar ou editar `.env` — o assistente faz isso por você:

```bash
# With uvx (no install needed):
uvx --from "git+https://github.com/ebibibi/ebi-agent-chat-relay.git" ccdb setup

# Or after cloning:
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv run ccdb setup
```

O assistente irá:
1. Validar seu token de bot na API do Discord
2. **Listar automaticamente os canais disponíveis** — basta escolher um número (sem copiar ID)
3. Perguntar seu diretório de trabalho e preferência de modelo
4. Escrever `.env` e oferecer para iniciar o bot imediatamente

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

### Iniciar / Parar

```bash
ccdb start    # start the bot (reads .env in current dir)
ccdb start --env /path/to/.env   # custom .env location
```

Envie uma mensagem no canal configurado — o Claude responderá em uma nova thread.

### Executar como Serviço systemd (Produção)

Para implantações em produção, execute o bot sob systemd para que ele inicie no boot e reinicie automaticamente em caso de falha.

O repositório inclui um template pronto para adaptar (`discord-bot.service`) e um script de pré-início (`scripts/pre-start.sh`). Copie e personalize-os:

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

**O que o `scripts/pre-start.sh` faz** (roda como `ExecStartPre` antes do processo do bot):

1. **`git pull --ff-only`** — puxa o código mais recente de `origin main`
2. **`uv sync`** — mantém as dependências em sincronia com `uv.lock`
3. **Validação de import** — verifica se `claude_discord.main` importa sem erros
4. **Auto-rollback** — se o import falhar, reverte para o commit anterior e tenta novamente; publica uma notificação via webhook do Discord em caso de falha ou sucesso
5. **Limpeza de worktree** — remove worktrees git obsoletos deixados por sessões que travaram

O script detecta a raiz do repositório dinamicamente (via `readlink -f` em `$0`), então funciona para qualquer usuário independentemente de onde clonaram o repositório — sem necessidade de editar caminhos no próprio script. Ele também descobre automaticamente o binário `uv` a partir do `PATH`; substitua via variável de ambiente `CCDB_UV_BIN` se necessário.

O script requer a variável `DISCORD_WEBHOOK_URL` no `.env` para notificações de falha (opcional — o script funciona sem ela).

#### PATH da Toolchain — configure no `.env`

O systemd inicia uma unit com um `PATH` padrão mínimo (tipicamente `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`) e nunca faz source de `~/.bashrc` ou `~/.profile`. O bot herda esse `PATH`, e o mesmo acontece com cada sessão Claude/Codex que ele cria — as sessões rodam com o ambiente do bot menos os secrets removidos.

O resultado é confuso: um build que funciona no seu terminal falha dentro de uma sessão do Discord, ou silenciosamente roda contra um binário mais antigo de todo o sistema, porque ferramentas instaladas em `~/.local/bin` ou `~/.npm-global/bin` são invisíveis para o serviço.

Como o serviço carrega `.env` via `EnvironmentFile=`, definir `PATH` ali corrige o bot e cada sessão de uma vez:

```bash
# .env — match your interactive shell's PATH
PATH=/home/you/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin
```

Reinicie o serviço (`sudo systemctl restart mybot.service`), depois confirme a partir de uma sessão do Discord pedindo ao Claude para rodar `which node && node --version`.

### Cogs Personalizados (Estenda Sem Fork)

Adicione suas próprias funcionalidades colocando arquivos Python em um diretório — sem fork, sem subclasse, sem pacote necessário:

```bash
ccdb start --cogs-dir ./my-cogs/
# Or: CUSTOM_COGS_DIR=./my-cogs ccdb start
```

Cada arquivo `.py` no diretório deve expor um `async def setup(bot, runner, components)`:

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

Arquivos prefixados com `_` são ignorados. Se um Cog falhar ao carregar, os outros ainda carregam normalmente.

Veja [`examples/ebibot/`](../../../examples/ebibot) para um exemplo completo do mundo real com lembretes, auto-upgrade e sincronização de docs.

**Exemplos integrados em `examples/ebibot/cogs/`:**

| Cog | Finalidade |
|-----|------------|
| `ReminderCog` | Agendamento de lembretes baseado no Discord |
| `AutoUpgradeCog` | Atualização de pacote disparada por webhook |
| `DocsSyncCog` | Sincronização automática de documentação no push |
| `AlertResponderCog` | Monitoramento genérico de alertas — encaminha alertas de sistemas de monitoramento para o Discord e dispara uma sessão de investigação do Claude Code |

---

### Bot Mínimo (Instalar como Pacote)

Se você já tem um bot discord.py, adicione o ccdb como um pacote:

```bash
uv add git+https://github.com/ebibibi/ebi-agent-chat-relay.git
```

Crie um `bot.py`:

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

`setup_bridge()` conecta todos os Cogs automaticamente. Atualize para a última versão:

```bash
uv lock --upgrade-package claude-code-discord-bridge && uv sync
```

#### Configuração Multi-Canal

Para implantar o bot em múltiplos canais do Discord, passe `claude_channel_ids` além de (ou em vez de) `claude_channel_id`:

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

Cada canal é totalmente independente — mensagens em qualquer um dos canais configurados criam uma nova thread de sessão do Claude, e os comandos `/skill` funcionam em todos eles.  `claude_channel_id` é mantido por compatibilidade e é usado como o alvo de criação de thread de fallback quando o comando `/skill` é invocado fora de um canal configurado.

#### Canais Somente-Menção (Mention-Only)

Para fazer o bot responder **apenas quando @mencionado** em canais específicos (útil para canais compartilhados onde você não quer que o bot reaja a cada mensagem):

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 222},
    mention_only_channel_ids={222},  # bot ignores messages in #222 unless @mentioned
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Ou via variável de ambiente (IDs de canal separados por vírgula):

```
MENTION_ONLY_CHANNEL_IDS=222,333
```

As threads **herdam a política do canal pai**. Uma thread que um humano cria em um canal somente-menção não inicia uma sessão do Claude — caso contrário, qualquer um poderia burlar a configuração apenas abrindo uma thread. O Claude engaja em tal thread apenas quando:

- o bot é explicitamente **@mencionado** na mensagem, ou
- o ccdb **já é dono da thread** — uma thread de sessão que o bot criou, ou uma criada via `/api/spawn`. Uma vez que uma sessão existe, cada resposta é tratada normalmente sem precisar de menção.

Threads em canais que *não* estão listados em `mention_only_channel_ids` não são afetadas e são sempre tratadas.

#### Canais de Resposta Inline (Inline-Reply)

Para fazer o bot responder **diretamente no canal** (sem criar uma thread) em canais específicos (útil para canais pessoais de comando onde threads adicionam desordem desnecessária):

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 333},
    inline_reply_channel_ids={333},  # bot replies inline in #333, no thread created
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Ou via variável de ambiente (IDs de canal separados por vírgula):

```
INLINE_REPLY_CHANNEL_IDS=333,444
```

No modo de resposta inline, a resposta do Claude é enviada diretamente como uma mensagem no canal em vez de criar uma nova thread. As sessões ainda são rastreadas internamente, então mensagens de acompanhamento no canal continuam a mesma sessão do Claude.

#### Canais Somente-Chat (Chat-Only)

Para ocultar a UI técnica (embeds de ferramentas, blocos de pensamento, avisos de início/conclusão de sessão, listas de tarefas) e mostrar **apenas as respostas de texto do Claude** em canais específicos — útil para canais voltados ao público onde usuários não técnicos estão assistindo:

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 444},
    chat_only_channel_ids={444},  # only text shown in #444; tool details hidden
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Ou via variável de ambiente (IDs de canal separados por vírgula):

```
CHAT_ONLY_CHANNEL_IDS=444,555
```

No modo somente-chat, solicitações de permissão e prompts de `AskUserQuestion` são **sempre mostrados** independentemente da configuração — eles requerem entrada humana e devem ser visíveis.

## Configuração

| Variável | Descrição | Padrão |
|----------|-----------|--------|
| `DISCORD_BOT_TOKEN` | Seu token de bot do Discord | (obrigatório) |
| `DISCORD_CHANNEL_ID` | ID do canal para o chat do Claude | (obrigatório) |
| `CCDB_BACKEND` | Backend CLI a usar: `claude` (Claude Code CLI) ou `codex` (OpenAI Codex CLI) | `claude` |
| `CCDB_COMMAND` | Caminho ou nome do binário da CLI (substitui `CLAUDE_COMMAND`). Usado pelo runner inicial escolhido a partir de `CCDB_BACKEND`; substituído pelas duas variáveis por backend abaixo quando `/backend` troca em tempo de execução. | _(auto: `claude` ou `codex`)_ |
| `CCDB_CLAUDE_COMMAND` | Caminho explícito para o binário da CLI do Claude. Usado por `BackendFactory` sempre que `/backend claude` está ativo, independentemente do `CCDB_BACKEND` inicial. Recorre a `CLAUDE_COMMAND`, depois a `claude` (PATH). | (opcional) |
| `CCDB_CODEX_COMMAND` | Caminho explícito para o binário da CLI do OpenAI Codex. Obrigatório ao rodar o bot sob systemd (o PATH padrão do serviço não inclui `~/.npm-global/bin`). Recorre a `codex` (PATH). | (opcional) |
| `PATH` | Caminho de busca de binários para o bot **e cada sessão CLI que ele cria** — as sessões herdam o ambiente do bot. Defina-o no `.env` ao rodar sob systemd, que inicia units com um PATH mínimo e nunca lê `~/.bashrc` / `~/.profile`. Veja [PATH da Toolchain](getting-started.md#path-da-toolchain--configure-no-env). | (herdado do processo pai) |
| `CCDB_MODEL` | Modelo a usar (substitui `CLAUDE_MODEL`) | `sonnet` |
| `CCDB_PERMISSION_MODE` | Modo de permissão para a CLI (substitui `CLAUDE_PERMISSION_MODE`) | `acceptEdits` |
| `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` | Pular todas as verificações de permissão — substitui `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | `false` |
| `CCDB_WORKING_DIR` | Diretório de trabalho para a CLI (substitui `CLAUDE_WORKING_DIR`) | diretório atual |
| `CCDB_ALLOWED_TOOLS` | Lista separada por vírgula de ferramentas permitidas (substitui `CLAUDE_ALLOWED_TOOLS`) | (opcional) |
| `CCDB_CHANNEL_IDS` | IDs de canal adicionais, separados por vírgula (substitui `CLAUDE_CHANNEL_IDS`) | (opcional) |
| `CLAUDE_COMMAND` | Caminho ou nome do binário da CLI do Claude (nome legado — prefira `CCDB_COMMAND`). Use para fixar uma versão específica (por exemplo, `CLAUDE_COMMAND=/usr/local/lib/node_modules/@anthropic-ai/claude-code@2.1.77/cli.js`) — útil para evitar regressões em versões mais novas da CLI. | `claude` |
| `CLAUDE_MODEL` | Modelo a usar (legado — prefira `CCDB_MODEL`) | `sonnet` |
| `CLAUDE_PERMISSION_MODE` | Modo de permissão para a CLI (legado — prefira `CCDB_PERMISSION_MODE`) | `acceptEdits` |
| `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | Pular todas as verificações de permissão (legado — prefira `CCDB_DANGEROUSLY_SKIP_PERMISSIONS`) | `false` |
| `CLAUDE_WORKING_DIR` | Diretório de trabalho para o Claude (legado — prefira `CCDB_WORKING_DIR`) | diretório atual |
| `MAX_CONCURRENT_SESSIONS` | Máximo de sessões CLI paralelas do Claude em todos os caminhos de código (chat, habilidades, agendador, webhooks) | `3` |
| `SESSION_TIMEOUT_SECONDS` | Timeout de inatividade da sessão | `300` |
| `DISCORD_OWNER_ID` | ID de usuário a @-mencionar quando o Claude precisa de entrada | (opcional) |
| `COORDINATION_CHANNEL_ID` | ID de canal usado como fallback padrão para o canal do AI Lounge | (opcional) |
| `MENTION_ONLY_CHANNEL_IDS` | IDs de canal separados por vírgula onde o bot só responde quando @mencionado (as threads sob eles herdam a política) | (opcional) |
| `INLINE_REPLY_CHANNEL_IDS` | IDs de canal separados por vírgula onde o bot responde inline (sem criar thread) | (opcional) |
| `CHAT_ONLY_CHANNEL_IDS` | IDs de canal separados por vírgula em modo somente-chat — apenas as respostas de texto do Claude são mostradas; todos os embeds técnicos (ferramentas, pensamento, info de sessão, tarefas) são ocultados | (opcional) |
| `WORKTREE_BASE_DIR` | Diretório base para escanear worktrees de sessão (habilita limpeza automática) | (opcional) |
| `CLI_SESSIONS_PATH` | Caminho para `~/.claude/projects` para descoberta de sessões CLI (habilita `/sync-sessions`) | (opcional) |
| `CUSTOM_COGS_DIR` | Diretório contendo arquivos Cog personalizados a carregar na inicialização (veja [Cogs Personalizados](getting-started.md#cogs-personalizados-estenda-sem-fork)) | (opcional) |
| `CLAUDE_ALLOWED_TOOLS` | Lista separada por vírgula de ferramentas permitidas para a CLI do Claude (legado — prefira `CCDB_ALLOWED_TOOLS`) | (opcional) |
| `CLAUDE_CHANNEL_IDS` | IDs de canal adicionais (separados por vírgula) para configuração multi-canal (legado — prefira `CCDB_CHANNEL_IDS`) | (opcional) |
| `THREAD_INBOX_ENABLED` | Habilita a caixa de entrada de thread persistente (classifica sessões como `waiting`/`done`/`ambiguous` via `claude -p`; mostrada no dashboard de threads) | `false` |
| `THREAD_AUTO_RENAME` | Auto-renomear títulos de novas threads usando IA do Claude — gera um título curto e descritivo a partir da primeira mensagem do usuário via uma chamada `claude -p` em segundo plano (nunca atrasa o início da sessão) e retitula a thread quando o assunto muda claramente (no máximo um renome a cada 15 minutos; as tags de linhagem são preservadas) | `false` |
| `CCDB_CLI_ENV_FILE` | Caminho para um arquivo `KEY=VALUE` cujas variáveis são mescladas no ambiente do subprocesso da CLI em cada invocação. As mudanças têm efeito imediato sem reiniciar o bot. Útil para roteamento temporário de API (por exemplo, Azure Foundry) | (opcional) |
| `CCDB_LOG_FILE` | Caminho para um arquivo de log. Quando definido, um manipulador de arquivo rotativo (10 MB × 5 backups) é adicionado ao lado do manipulador stdout padrão. Útil para monitoramento e alertas. | (opcional) |
| `API_HOST` | Endereço de bind da REST API | `127.0.0.1` |
| `API_PORT` | Porta da REST API (habilita a REST API quando definida) | (opcional) |
| `CCDB_INGEST_TOKEN` | Token Bearer para `POST /api/ingest` (independente de `api_secret`); se não definido, o endpoint responde `503` | (opcional) |
| `CCDB_INGEST_REQUIRE_COMPLETE` | Defina como `1` para recusar uma ingestão com `409` quando seu `attachments_manifest` provar que anexos se perderam, em vez de iniciar uma sessão com evidências parciais | `0` |

### Modos de Permissão — O Que Funciona no Modo `-p`

A CLI do Claude Code roda em **modo `-p` (não interativo)** quando usada através do ccdb. Nesse modo, a CLI **não pode solicitar permissão** — ferramentas que exigem aprovação são imediatamente rejeitadas. Isso é uma [restrição de design da CLI](https://code.claude.com/docs/en/headless), não uma limitação do ccdb.

| Modo | Comportamento no modo `-p` | Recomendação |
|------|----------------------------|--------------|
| `default` | ❌ **Todas as ferramentas rejeitadas** — inutilizável | Não usar |
| `acceptEdits` | ⚠️ Edit/Write auto-aprovados, Bash rejeitado (o Claude recorre a Write para operações de arquivo) | Opção mínima viável |
| `bypassPermissions` | ✅ Todas as ferramentas aprovadas | Funciona, mas prefira a flag abaixo |
| **`auto`** | ✅ **Segurança classificada por IA** — operações seguras auto-aprovadas, operações perigosas bloqueadas | **Recomendado** — melhor equilíbrio entre segurança e usabilidade |
| `plan` | ✅ Classificada por IA (viés somente-leitura) — similar ao auto, mas mais conservador | Para fluxos com muita leitura |
| **`CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`** | ✅ **Todas as ferramentas aprovadas, sem verificações de segurança** | Modo "yolo" legado — use quando o modo auto for restritivo demais |

**Nossa recomendação:** Defina `CLAUDE_PERMISSION_MODE=auto`. O modo auto usa um classificador de IA para aprovar automaticamente operações seguras (edições de arquivo, testes locais, git push para branch de trabalho) enquanto bloqueia as perigosas (force push, deploys em produção, vazamento de credenciais). Isso dá ao Claude total autonomia para o trabalho de desenvolvimento normal sem o risco de "vale tudo" do modo yolo.

**Fallback para o modo yolo:** Se o modo auto bloquear operações de que você precisa, defina `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`. Como o ccdb controla quem pode interagir com o Claude via `allowed_user_ids`, as verificações de permissão no nível da CLI adicionam atrito sem benefício de segurança significativo. O "dangerously" no nome reflete o aviso de propósito geral da CLI; no contexto do ccdb, onde o acesso já é restrito, é uma escolha prática.

> **Nota:** Quando `CLAUDE_PERMISSION_MODE` é definido como `auto` ou `plan`, `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` é automaticamente ignorado — esses modos têm seus próprios classificadores de segurança que seriam sobrepostos pela flag yolo.

**Para controle granular**, use `CLAUDE_ALLOWED_TOOLS` para permitir ferramentas específicas sem burlar totalmente as permissões:

```env
# Example: allow file operations and code execution, but not web access
CLAUDE_ALLOWED_TOOLS=Bash,Read,Write,Edit,Glob,Grep

# Example: read-only mode — Claude can explore but not modify
CLAUDE_ALLOWED_TOOLS=Read,Glob,Grep
```

Nomes comuns de ferramentas: `Bash`, `Read`, `Write`, `Edit`, `Glob`, `Grep`, `WebFetch`, `WebSearch`, `NotebookEdit`. Defina `CLAUDE_PERMISSION_MODE=default` ao usar isso (outros modos podem sobrepor).

**Mudanças em tempo de execução via Discord:** Use `/tools-set` para alterar as ferramentas permitidas em tempo de execução sem reiniciar o bot. A configuração é persistida e tem efeito imediato para todas as novas sessões. Use `/tools-show` para ver a configuração atual, ou `/tools-reset` para reverter ao padrão do `.env`.

> **Botões de permissão no Discord:** Quando `CLAUDE_PERMISSION_MODE=default`, o Claude emite eventos `permission_request` e o ccdb exibe botões Permitir/Negar na thread. O stdin é sempre mantido aberto (modo de entrada stream-json) para que o bot possa enviar respostas de volta ao Claude. Se você estiver usando o modo `auto` ou `plan`, o Claude lida com as permissões automaticamente sem exigir interação do usuário. Quando `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true` (modo yolo), o ccdb **auto-aprova** qualquer evento `permission_request` imediatamente — nenhum botão Permitir/Negar é mostrado. Isso é uma solução alternativa para uma regressão da CLI (v2.1.78+, upstream [#35895](https://github.com/anthropics/claude-code/issues/35895)) onde `--dangerously-skip-permissions` falha em burlar a verificação de caminho sensível no nível de arquivo.

## Configuração do Bot do Discord

1. Crie uma nova aplicação no [Discord Developer Portal](https://discord.com/developers/applications)
2. Crie um bot e copie o token
3. Habilite **Message Content Intent** em Privileged Gateway Intents
4. Convide o bot com estas permissões:
   - Send Messages
   - Create Public Threads
   - Send Messages in Threads
   - Add Reactions
   - Manage Messages (para limpeza de reações)
   - Read Message History
