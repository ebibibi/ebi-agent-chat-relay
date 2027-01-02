# Primeiros passos

← Voltar ao [README](../README.md) · [O que você pode fazer](features.md) · [Referência de recursos](reference.md) · **Primeiros passos** · [Automação, agendador e API REST](automation.md) · [Arquitetura e contexto do projeto](architecture.md)

## Início Rápido — Claude ou Codex em Discord em 5 minutos

**Pré-requisitos:**

- Python 3.12+
- Pelo menos um de:
  - [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) — instalado e autenticado (`claude login`). Recomendado para assinantes Anthropic Pro/Max.
  - [OpenAI Codex CLI](https://github.com/openai/codex) — `npm install -g @openai/codex` e `codex login`. Usa sua assinatura existente do ChatGPT Plus/Pro/Business.
- Você pode instalar os dois. Alterne entre eles em tempo de execução com `/backend` (veja [Troca de backend](features.md#troca-de-backend--claude--codex--local--ag-ui--pi-sob-demanda)).

**Suporte da plataforma:** desenvolvido, testado e executado em produção em **Linux**, onde roda a suíte de testes completa. No **macOS** e no **Windows**, a CI instala o Console, executa agendamentos e o inicia automaticamente, com um substituto para a CLI de IA. Ambos têm pouco uso no mundo real — relatos de bugs são bem-vindos.

### Passo 1 — Crie um bot no Discord (uma única vez, cerca de 2 minutos)

1. Acesse [discord.com/developers/applications](https://discord.com/developers/applications) → **Novo Aplicativo**
2. Navegue para **Bot** → habilite **Message Content Intent** em Privileged Gateway Intents
3. Copie o **Token** do bot
4. Vá para **OAuth2 → URL Generator**: Escopos `bot` + `applications.commands`, Permissões: Send Messages, Create Public Threads, Send Messages in Threads, Add Reactions, Manage Messages, Read Message History
5. Abra a URL gerada → convide o bot para seu servidor

### Passo 2 — Executar o Assistente de Configuração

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
ccdb start --mode console        # web console only: no Discord, no .env needed
```

Envie uma mensagem no canal configurado — o Claude responderá em uma nova thread.

`--mode console` precisa do [extra `console`](../../console.md#enable-it); veja [Executar sem o Discord](../../console.md#run-without-discord).

Se `ccdb start` parar imediatamente, a mensagem informa o que fazer:

- **`No .env file found`** — execute `ccdb setup` para criá-lo ou inicie apenas o console. Se você passou `--env`, confira o caminho: o arquivo indicado precisa existir, mesmo com `--mode console`.
- **`Port … is already in use`** — o ccdb talvez já esteja em execução. Pare o outro processo ou defina a variável indicada na mensagem (como `API_PORT`) com uma porta livre.

### Executando como um Serviço systemd (Produção)

Para implantações em produção, execute o bot sob systemd para que ele inicie no boot e reinicie automaticamente em caso de falha.
Para usar só o Console, ou no macOS ou no Windows, veja [Manter os agendamentos em execução](../../always-on.md#start-by-itself).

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

#### PATH das ferramentas — configure em `.env`

O systemd inicia uma unit com um `PATH` padrão mínimo (tipicamente `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`) e nunca faz source de `~/.bashrc` ou `~/.profile`. O bot herda esse `PATH`, e o mesmo acontece com cada sessão Claude/Codex que ele cria — as sessões rodam com o ambiente do bot menos os secrets removidos.

O resultado é confuso: um build que funciona no seu terminal falha dentro de uma sessão do Discord, ou silenciosamente roda contra um binário mais antigo de todo o sistema, porque ferramentas instaladas em `~/.local/bin` ou `~/.npm-global/bin` são invisíveis para o serviço.

Como o serviço carrega `.env` via `EnvironmentFile=`, definir `PATH` ali corrige o bot e cada sessão de uma vez:

```bash
# .env — match your interactive shell's PATH
PATH=/home/you/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin
```

Reinicie o serviço (`sudo systemctl restart mybot.service`), depois confirme a partir de uma sessão do Discord pedindo ao Claude para rodar `which node && node --version`.

### Cogs personalizados (extensão sem fork)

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

Veja [`examples/ebibot/`](../../../examples/ebibot) para um exemplo completo do mundo real com lembretes, auto-atualização e sincronização de documentos.

**Exemplos integrados em `examples/ebibot/cogs/`:**

| Cog | Finalidade |
|-----|---------|
| `ReminderCog` | Agendamento de lembretes baseado no Discord |
| `AutoUpgradeCog` | Atualização de pacote disparada por webhook |
| `DocsSyncCog` | Sincronização automática de documentação no push |
| `AlertResponderCog` | Monitoramento genérico de alertas — encaminha alertas de sistemas de monitoramento para o Discord e dispara uma sessão de investigação do Claude Code |
| `JobFailureTriageCog` | Auto-investiga agendador de tarefas falhas postadas como webhook incorpora |
| `ThreadCompletionCog` | Trata "o usuário excluiu a thread" como "esse trabalho está concluído" — elimina e arquiva um registro de trabalho das transcrições sobreviventes. Desligado até `/thread-completion on` |

---

### Bot mínimo (Instalar como um pacote)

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

#### Configuração de vários canais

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

#### Onde o Bot escuta — Canais sem menção e @menções

`claude_channel_ids` é uma lista de canais que precisam de **nenhuma @menção**: tudo postado lá, e em qualquer thread sob eles, vai direto para Claude. Em todo o resto da guilda o bot responde **quando alguém apenas o menciona**.

Assim, a configuração descreve onde ccdb fala *livremente*, não onde existe. Um canal que ninguém pensou é silencioso por construção, e o bot ainda é acessível pelo nome de qualquer lugar sem uma mudança de configuração.

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111},          # #111: no mention needed, every message runs Claude
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
# Anywhere else in the guild: "@YourBot what do you think?" starts a session; silence otherwise.
```

Claude se envolve quando qualquer um destes detém:

- A mensagem está em a **canal no-mention** (ou uma thread sob ele) — este é o fluxo de sessão: uma mensagem de canal abre uma thread, responde nesse thread continuar sua sessão, ou
- O bot é **mencionado com @ nessa mensagem** — *toda* mensagem, em qualquer outro lugar, inclusive nas threads ccdb se abriu. Ter uma thread não é ter um consenso permanente: as pessoas continuam conversando umas com as outras nesses threads, e uma corrida que ninguém pediu é ruído.

**Uma menção é respondida no lugar.** Nenhum thread é criado: uma menção em um canal é respondida nesse canal, uma menção em uma thread é respondida nesse thread. A partir de uma thread, a resposta seria afastar a discussão que a levou e deixar uma sessão em execução onde ninguém está lendo. Se uma sessão já pertence a esse canal ou thread, ela é retomada, então uma menção de acompanhamento continua o mesmo trabalho.

As mensagens diretas nunca são captadas pelo caminho de menção, e o portão por usuário (`allowed_user_ids`) ainda se aplica primeiro em todos os lugares.

Para restaurar o velho comportamento rigoroso — o bot existe *apenas* nos canais configurados e uma menção em outro lugar não faz nada — Desligue o caminho de menção:

```
CCDB_MENTION_ANYWHERE=false
```

##### Ler a sala antes de responder

Uma menção geralmente cai no meio de uma conversa que o Claude não viu. Antes de responder, ccdb prefixa uma transcrição do **7 dias do canal ou thread exato** A resposta é sobre o que realmente estava sendo discutido. Ler toda a linha seria o movimento óbvio e o errado — uma thread de um mês de idade é uma conta de token grande, principalmente irrelevante — para que a janela seja delimitada de três maneiras: por idade, por contagem de mensagens (200), e por tamanho total (12.000 caracteres, aparados a partir do final mais antigo, para que as turnos sejam respondidas para sempre sobreviver).

```
CCDB_THREAD_CONTEXT_DAYS=7   # 0 disables the transcript entirely
```

Dentro dos canais de não-menção a transcrição é usada apenas para as threads ccdb não criou — em seus próprios threads de sessão que viu a cada turno já, então reenviar-los seria apenas queimar tokens.

##### Canais apenas para menções (legado)

`mention_only_channel_ids` esculpe um canal de volta do conjunto de não-menção. Com o caminho de menção, simplesmente *não listar* um canal tem o mesmo efeito, então isso só é útil quando um canal pai é listado e uma thread filha deve ser excluída.

```
MENTION_ONLY_CHANNEL_IDS=222,333
```

#### Canais de resposta em linha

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

No modo de resposta em linha, a resposta do Claude é enviada diretamente como uma mensagem no canal, em vez de gerar um novo thread. O canal em si é uma conversa contínua: as sessões são rastreadas internamente, então as mensagens de acompanhamento retomam a mesma sessão Claude até que o `/clear` a repõe.

#### Canais somente de chat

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

Veja [Recuperação de tempo de execução e limites de plano de controle](../../runtime-reliability.md) para prazos ociosos, tentativas de anexos, credenciais e reversão de inicialização.

| Variável | Descrição | Padrão |
|----------|-------------|---------|
| `DISCORD_BOT_TOKEN` | Seu token de bot do Discord | (obrigatório) |
| `DISCORD_CHANNEL_ID` | ID do canal para o chat do Claude | (obrigatório) |
| `CCDB_BACKEND` | Backend para usar: `claude`, `codex`, `local`, `agui`, `pi` ou `antigravity` | `claude` |
| `CCDB_COMMAND` | Caminho ou nome do binário da CLI (substitui `CLAUDE_COMMAND`). Usado pelo runner inicial escolhido a partir de `CCDB_BACKEND`; substituído pelas duas variáveis por backend abaixo quando `/backend` troca em tempo de execução. | _(auto: `claude` ou `codex`)_ |
| `CCDB_CLAUDE_COMMAND` | Caminho explícito para o binário da CLI do Claude. Usado por `BackendFactory` sempre que `/backend claude` está ativo, independentemente do `CCDB_BACKEND` inicial. Recorre a `CLAUDE_COMMAND`, depois a `claude` (PATH). | (opcional) |
| `CCDB_CODEX_COMMAND` | Caminho explícito para o binário da CLI do OpenAI Codex. Obrigatório ao rodar o bot sob systemd (o PATH padrão do serviço não inclui `~/.npm-global/bin`). Recorre a `codex` (PATH). | (opcional) |
| `CCDB_CODEX_SANDBOX_OVERRIDE` | Substituição opcional do Codex `--sandbox`: `read-only`, `workspace-write` ou `danger-full-access`. Não deixe de usar o padrão Codex CLI. Use `danger-full-access` somente quando o isolamento externo do host for confiável e as restrições do namespace do sistema operacional impedirem que a própria sandbox do Codex comece. Esta configuração não é intencionalmente exposta por thread. | (opcional) |
| `CCDB_AGUI_URL` | Exact HTTP (S) run endpoint for `/backend agui`. Os redirecionamentos são rejeitados. | (obrigatório para `agui`) |
| `CCDB_AGUI_TOKEN` | token Bearer opcional para o ponto final AG-UI. Despojado de ambientes de subprocesso Claude/Codex. | (opcional) |
| `CCDB_AGY_COMMAND` | Caminho explícito para o Google Antigravidade CLI (`agy`) usado pelo `/backend antigravity`. Agy instala para `~/.local/bin`, que PATH de uma unidade systemd geralmente não tem. Volta para `agy` (PATH). Ver [Antigravity](../../backends.md#google-antigravity-agy). | (opcional) |
| `CCDB_PI_COMMAND` | Caminho explícito para o binário [pi](https://github.com/earendil-works/pi) CLI. Volta para `pi` (PATH). | (opcional) |
| `CCDB_PI_ALLOW_UNSANDBOXED` | Defina como `1` para permitir a execução de `/backend pi`. Nos modos não interativos, o pi não tem sandbox nem ciclo de aprovação. Por padrão, o ccdb recusa o turno para evitar a execução sem isolamento. Veja [backend pi](../../pi-backend.md). | `0` (backend recusa a execução) |
| `CCDB_PI_MODEL` | Modelo padrão pi, totalmente qualificado (`anthropic/claude-opus-5`, `ollama/gpt-oss:120b`). Unset significa pi escolhe seu próprio padrão, que não é necessariamente um que as credenciais da conta pode chamar. `/model set` substitui-lo por thread ou globalmente. Ver [backend pi](../../pi-backend.md). | (opcional) |
| `CCDB_PI_HOME` | diretório de configuração de pi, quando não é `~/.pi`. Apenas usado para encontrar o catálogo de modelos que o `/model` autocomplete lê. | `~/.pi` |
| `CONTEXT_LINKS_CONFIG` | Caminho para o arquivo JSON de links de contexto lido por `ContextLinksCog`. Um arquivo ausente ou mal formado silenciosamente desabilita o recurso. | `context_links.json` |
| `CCDB_PUBLIC_API_URL` | Base URL de um endpoint HTTPS que redireciona `/open/obsidian?vault=…&file=…` para o `obsidian://` URI correspondente. Defina-o para renderizar links de contexto Obsidian como botões Discord clicáveis em vez de texto incorporado. ccdb não serve este redirecionamento em si. | (opcional) |
| `CCDB_PI_APPROVE_PROJECT` | Defina para `1` para permitir que pi carregue configurações, habilidades e extensões `.pi/` locais do projeto. Desligado por padrão para que um repositório local não possa reconfigurar o agente que está sendo executado dentro dele. | `0` |
| `CCDB_PI_CLAUDE_PLUGIN_SKILLS` | Passe as habilidades de cada plug-in Claude Code habilitado para o escopo do usuário para pi como `--skill`, então uma thread pi mantém as habilidades de plug-in que uma thread Claude possui. Defina `0` para desligá-lo. | `1` |
| `PATH` | Caminho de busca binário para o bot **e cada sessão CLI que ela gera** — As sessões herdam o ambiente do bot. Coloque-o em `.env` quando estiver em funcionamento sob systemd, que inicia unidades com um PATH mínimo e nunca lê `~/.bashrc` / `~/.profile`. Ver [Toolchain PATH](#path-das-ferramentas--configure-em-env). | (herdado do processo de pais) |
| `CCDB_MODEL` | Modelo a usar (substitui `CLAUDE_MODEL`) | `sonnet` |
| `CCDB_MODEL_DISCOVERY` | Defina `0` para impedir que o autocomplete `/model` pergunte ao endpoint dos modelos Antropicos quais modelos suas credenciais podem ver (e de ler os catálogos de modelos locais Codex e pi CLIs) e sempre use a lista de sugestões estáticas. A descoberta é somente leitura, reutiliza o próprio auth do Claude Code CLI e já cai de volta por conta própria quando offline, não autenticado ou em Bedrock/Vertex/Foundry | `1` |
| `CCDB_PERMISSION_MODE` | Modo de permissão para a CLI (substitui `CLAUDE_PERMISSION_MODE`) | `acceptEdits` |
| `CCDB_STATUS_LANG` | Língua para os rótulos da linha de status Codex (`週次` / `クレジット` / `上限到達`). `en` os torna como `7d` / `credits` / `limit reached`, combinando o inglês usado em outros lugares da interface do usuário. Os valores não reconhecidos voltam a `ja`. Afeta apenas os rótulos — Texto prompt japonês e correspondência de frases não são afetados. | `ja` |
| `CCDB_PERMISSION_TIMEOUT_SECONDS` | Quanto tempo uma pergunta de permissão espera por resposta antes de contar como negada. Veja [Modos de Permissão](#modos-de-permissão--o-que-funciona-no-modo--p) | `120` |
| `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` | Pular todas as verificações de permissão — substitui `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | `false` |
| `CCDB_WORKING_DIR` | Diretório de trabalho para a CLI (substitui `CLAUDE_WORKING_DIR`) | diretório atual |
| `CCDB_ALLOWED_TOOLS` | Lista separada por vírgula de ferramentas permitidas (substitui `CLAUDE_ALLOWED_TOOLS`) | (opcional) |
| `CCDB_CHANNEL_IDS` | IDs de canal adicionais, separados por vírgula (substitui `CLAUDE_CHANNEL_IDS`) | (opcional) |
| `CLAUDE_COMMAND` | Caminho ou nome do binário da CLI do Claude (nome legado — prefira `CCDB_COMMAND`). Use para fixar uma versão específica (por exemplo, `CLAUDE_COMMAND=/usr/local/lib/node_modules/@anthropic-ai/claude-code@2.1.77/cli.js`) — útil para evitar regressões em versões mais novas da CLI. | `claude` |
| `CLAUDE_MODEL` | Modelo a usar (legado — prefira `CCDB_MODEL`) | `sonnet` |
| `CLAUDE_PERMISSION_MODE` | Modo de permissão para a CLI (legado — prefira `CCDB_PERMISSION_MODE`) | `acceptEdits` |
| `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | Pular todas as verificações de permissão (legado — prefira `CCDB_DANGEROUSLY_SKIP_PERMISSIONS`) | `false` |
| `CLAUDE_WORKING_DIR` | Diretório de trabalho para o Claude (legado — prefira `CCDB_WORKING_DIR`) | diretório atual |
| `MAX_CONCURRENT_SESSIONS` | Max paralelo Claude CLI sessões em todos os caminhos de código (chat, habilidades, agendador, webhooks). Alterar o limite no [Ebi AI Console](../../console.md#running-work) (1–32) salva o novo valor, que prevalece sobre este ao reiniciar | `3` |
| `SESSION_TIMEOUT_SECONDS` | Sessão **ocioso** tempo limite em segundos — Reset cada vez que a saída chega, para que um fluxo ativo pode sobreviver a ele. `0` para desativar o prazo explicitamente | `300` |
| `CCDB_PR_COMPLETION_OWNER` | Proprietário do GitHub cujos PRs `session/<thread_id>` não-draft acionam uma continuação de conclusão automática. Requer `gh` autenticado; desativado quando vazio. | (opcional) |
| `DISCORD_OWNER_ID` | ID de usuário a @-mencionar quando o Claude precisa de entrada | (opcional) |
| `COORDINATION_CHANNEL_ID` | ID de canal usado como fallback padrão para o canal do AI Lounge | (opcional) |
| `CCDB_MENTION_ANYWHERE` | Quando ativado, uma @menção chama Claude em qualquer canal ou thread do servidor. Defina `false` para escutar somente nos canais configurados | `true` |
| `CCDB_THREAD_CONTEXT_DAYS` | Dias da história do canal ou da linha circundante prefixados ao alerta quando uma menção acorda Claude lá (desativa `0`) | `7` |
| `MENTION_ONLY_CHANNEL_IDS` | IDs de canal separados por vírgula onde o bot só responde quando @mencionado (as threads sob eles herdam a política) | (opcional) |
| `INLINE_REPLY_CHANNEL_IDS` | IDs de canal separados por vírgula onde o bot responde inline (sem criar thread) | (opcional) |
| `CHAT_ONLY_CHANNEL_IDS` | IDs de canal separados por vírgula em modo somente-chat — apenas as respostas de texto do Claude são mostradas; todos os embeds técnicos (ferramentas, pensamento, info de sessão, tarefas) são ocultados | (opcional) |
| `WORKTREE_BASE_DIR` | Diretório dos pais dos seus repositórios, digitalizado para árvores de trabalho de sessão. Fortemente recomendado: as sessões são sempre ditas para criar `wt-{thread_id}`, e com este não definido nada nunca as remove | (opcional) |
| `CLI_SESSIONS_PATH` | Caminho para `~/.claude/projects` para a descoberta de sessão CLI (permite `/sync-sessions`) e busca de corpo de transcrição (`/search body:True`, `GET /api/search?body=1`). Padrão para o padrão `~/.claude/projects`, de modo que a busca do corpo permanece Zero-Config onde quer que Claude Code tenha executado | (opcional) |
| `CUSTOM_COGS_DIR` | Diretório contendo arquivos Cog personalizados para carregar na inicialização (veja [Cogs Personalizados](#cogs-personalizados-extensão-sem-fork)) | (opcional) |
| `CLAUDE_ALLOWED_TOOLS` | Lista separada por vírgula de ferramentas permitidas para a CLI do Claude (legado — prefira `CCDB_ALLOWED_TOOLS`) | (opcional) |
| `CLAUDE_CHANNEL_IDS` | IDs de canal adicionais (separados por vírgula) para configuração multi-canal (legado — prefira `CCDB_CHANNEL_IDS`) | (opcional) |
| `CCDB_SPAWN_THREAD_MARKER` | Marcador prefixado ao título de uma thread aberta por `POST /api/spawn`, assim as threads iniciados por agentes são distinguíveis na lista de canais. Definir uma string vazia para desativar | `🤖` |
| `CCDB_SPAWN_PARENT_MARKER` | Marcador prefixado ao título de uma thread que gerou filhos, na frente de seu próprio nome. Definir uma string vazia para desativar | `🌳` |
| `CCDB_DONE_THREAD_MARKER` | Marcador prefixado a uma thread que o agente relatou ter terminado (removido na próxima resposta humana). Definir uma string vazia para desativar | `✅` |
| `CCDB_WAITING_THREAD_MARKER` | Marcador prefixado quando uma volta termina esperando no humano (abre AskUserQuestion, ou `POST /api/threads/{id}/waiting`). Removido na próxima resposta humana. Definir uma string vazia para desativar | `❓` |
| `CCDB_REVIEW_THREAD_MARKER` | Marcador prefixado quando uma volta termina em uma entrega para o ser humano revisar (`POST /api/threads/{id}/review`). Removido na próxima resposta humana. Definir uma string vazia para desativar | `👀` |
| `CCDB_ACTION_THREAD_MARKER` | Marcador prefixado quando uma vez termina em uma tarefa que o humano deve fazer fora do bate-papo — um todo (`POST /api/threads/{id}/action`). Removido na próxima resposta humana. Definir uma string vazia para desativar | `📋` |
| `CCDB_ERROR_THREAD_MARKER` | Marcador prefixado quando uma volta termina em um erro. Removido na próxima resposta humana. Definir uma string vazia para desativar | `⚠️` |
| `CCDB_SETTLE_TURNS` | Quando um turno termina sem cartão, sem candidato a conclusão e sem nada que retome a conversa, pergunta uma vez ao agente qual é o próximo passo e, se isso não resolver, envia um cartão à pessoa. `0` desativa. Veja [Como um turno termina](../../turn-endings.md) | `1` |
| `CCDB_SCHEDULED_THREAD_MARKER` | Marcador prefixado a uma thread enquanto uma tarefa agendada está esperando para ser postada (removido quando ele dispara ou a tarefa é desativada ou excluída). Definir uma string vazia para desativar | `⏰` |
| `CCDB_JOBS_DIR` | Pasta dos arquivos `*.toml` que definem suas [tarefas privadas](../../private-jobs.md) | `jobs.d` ao lado do banco de dados do relay |
| `CCDB_JOBS_HOST` | O que executa as tarefas privadas: `console`, ou `process` quando é o `ccdb jobs serve`. Veja [Tarefas longas](../../private-jobs.md#long-jobs-run-them-outside-the-console) | o Console, até que o `ccdb jobs serve` as tenha executado uma vez |
| `CCDB_AUTOMATION_JOBS_URL` | Endereço de uma lista JSON com as tarefas de um agendador externo, mostrada na tela Schedules. Veja [o formato](../../schedules.md#show-the-jobs-of-your-own-scheduler) | (opcional) |
| `CCDB_WAIT_CWD_ROOTS` | Diretórios `cwd` de uma sonda de espera deve sentar-se sob (`os.pathsep`-separado, verificado após `realpath`) | casa do usuário relay |
| `THREAD_INBOX_ENABLED` | Habilita a caixa de entrada de thread persistente (classifica sessões como `waiting`/`done`/`ambiguous` via `claude -p`; mostrada no dashboard de threads) | `false` |
| `THREAD_AUTO_RENAME` | Sugere títulos curtos para novas threads do Discord e conversas criadas pela captura rápida do Console, inclusive no modo somente Console. Uma chamada em segundo plano à CLI do Claude pode reconsiderar o título após três respostas humanas e 15 minutos. Títulos explícitos e rótulos existentes continuam protegidos. Veja [títulos automáticos](reference.md#títulos-automáticos-das-conversas). | `false` |
| `CCDB_ACCOUNT_POOLS_FILE` | Caminho para um arquivo TOML listando diretórios de perfil Claude Code / Codex pré-logados por backend e a estratégia que escolhe um por sessão ou turno. Validado na inicialização; Unset mantém um login implícito por backend. Ver [Pools de contas](../../account-pools.md) | (opcional) |
| `CCDB_CLI_ENV_FILE` | Caminho para um arquivo `KEY=VALUE` cujas variáveis são mescladas no ambiente do subprocesso da CLI em cada invocação. As mudanças têm efeito imediato sem reiniciar o bot. Útil para roteamento temporário de API (por exemplo, Azure Foundry) | (opcional) |
| `CCDB_LOG_FILE` | Caminho para um arquivo de log. Quando definido, um manipulador de arquivo rotativo (10 MB × 5 backups) é adicionado ao lado do manipulador stdout padrão. Útil para monitoramento e alertas. | (opcional) |
| `API_HOST` | Endereço de bind da REST API | `127.0.0.1` |
| `API_PORT` | Porta da REST API (habilita a REST API quando definida) | (opcional) |
| `CCDB_API_SECRET` | Segredo opcional do token Bearer do plano de controle, também fornecido aos executores de sessões. Obrigatório para endereços fora do loopback | (opcional) |
| `CCDB_CONTROL_PLANE_HOST_GUARD` | Rejeitar cabeçalhos não locais de Host/Origem e encaminhamento no plano de controle; `0` opta por proxies deliberadamente autenticados | `1` |
| `CCDB_INGEST_TOKEN` | Token Bearer para `POST /api/ingest` (independente de `api_secret`); se não definido, o endpoint responde `503` | (opcional) |
| `CCDB_INGEST_ENTRA_TENANT_ID` / `CCDB_INGEST_ENTRA_CLIENT_ID` / `CCDB_INGEST_ENTRA_ALLOWED_OIDS` | Também aceite um token de acesso Entra ID v2 como token Bearer nas rotas de sincronização ingest e Teams. Os três valores são obrigatórios (lista de IDs de objeto dos usuários separados por vírgulas). Uma configuração parcial gera um registro no log e mantém o recurso desativado. Essa configuração ou `CCDB_INGEST_TOKEN` habilita o serviço externo | (opcional) |
| `CCDB_INGEST_ENTRA_SCOPE` | Escopo delegado que o token deve incluir em `scp` | `access_as_user` |
| `CCDB_INGEST_REQUIRE_COMPLETE` | Defina como `1` para recusar uma ingestão com `409` quando seu `attachments_manifest` provar que anexos se perderam, em vez de iniciar uma sessão com evidências parciais | `0` |
| `CCDB_TEAMS_VAULT_ROOT` | Diretório onde `POST /api/teams/sync` espelha threads de origem (um arquivo por mensagem). Controlado por `CCDB_INGEST_TOKEN` | `{working_dir}/teams` |
| `CCDB_CONSOLE_PORT` | Porta para o ouvinte [Ebi AI Console](../../console.md) (requer o `console` extra). O console fica desativado se a porta não estiver configurada e sempre exige autenticação (chaves de acesso por padrão). | (opcional) |
| `CCDB_CONSOLE_HOST` | Endereço de ligação Ebi AI Console. Mantenha-o em loopback atrás de um túnel | `127.0.0.1` |
| `CCDB_CONSOLE_ACCESS_TEAM_DOMAIN` | Domínio da equipe no Cloudflare Access (`myteam.cloudflareaccess.com`) cujos JWTs são verificados pelo console | (opcional) |
| `CCDB_CONSOLE_ACCESS_AUD` | Tag AUD do aplicativo Cloudflare Access na frente do console | (opcional) |
| `CCDB_CONSOLE_ALLOWED_EMAILS` | E-mails separados por vírgulas permitidos via Access. Obrigatório com Access, para manter uma segunda barreira mesmo em caso de erro na política do Access | (opcional) |
| `CCDB_CONSOLE_TOKEN` | token Bearer (32+ caracteres) para clientes locais; por conta própria, use apenas em uma rede privada (tailnet, túnel SSH, loopback) | (opcional) |
| `CCDB_CONSOLE_PASSKEYS` | `0` desativa o login por chave de acesso (nesse caso, o Access ou um token é obrigatório) | `1` |
| `CCDB_CONSOLE_ORIGIN` | Origens permitidas para o console, separadas por vírgulas (por exemplo, `https://console.example.com`). Quando um proxy reescreve `Host` | (da solicitação) |
| `CONSOLE_DRAWIO_ORIGIN` | Origem de um editor draw.io confiável hospedado por você, para [diagramas do draw.io no Console](../../drawio.md) (prévia de desenvolvimento). `https://`, ou `http://` somente em `localhost` / `127.0.0.1` | (opcional) |
| `CCDB_CONSOLE_SESSION_DAYS` | Quanto tempo dura um login de console, em dias | `30` |
| `CCDB_CONSOLE_ENROLL` | `1` registra no log um novo código de configuração de chave de acesso de uso único ao iniciar, mesmo se já houver chaves cadastradas (recuperação após perder todas as chaves) | (opcional) |
| `CCDB_CONSOLE_OIDC_ADDS_PASSKEYS` | `1` permite que uma sessão do Google ou do Entra ID convide um novo dispositivo com chave de acesso em **🔑 Passkeys → Add a device** (a remoção ainda exige uma sessão com chave de acesso). Para dispositivos que o provedor de identidade não admitirá, por exemplo, não inscritos no Intune | (opcional) |
| `CCDB_CONSOLE_TRIAGE` | `0` desliga o [triagem automática](../../console.md#automatic-triage) do console (prioridade, data de vencimento, próximo passo e lugar adivinhado por um modelo rápido) | `1` |
| `CCDB_CONSOLE_TRIAGE_MODEL` | Modelo para triagem no backend Claude (`claude --model`) | `haiku` |
| `CCDB_CONSOLE_TIDY_MODEL` | Modelo que lê as threads para [**Let the AI check and complete**](../../console.md#letting-the-ai-check-and-complete) no backend Claude | `sonnet` |
| `CCDB_CONSOLE_TRIAGE_CODEX_MODEL` | Modelo para triagem no backend Codex (`codex exec -m`) | (mais barato no catálogo Codex) |
| `EBI_WORKSPACE_NOTES_FOLDER` | O caminho absoluto da pasta de notas para o [Integração de Workspace](../../console.md#optional-ebi-workspace) opcional; deve conter `02_Contexts`. Também aceita `CLAUDE_WORKSPACE_NOTES_FOLDER`. Quando desmarcado, verifica `${XDG_CONFIG_HOME:-~/.config}/ebi-workspace/notes-folder`, então as mesmas variáveis sob `env` em `~/.claude/settings.local.json`. Não adivinhou o cofre padrão | (opcional) |

### Modos de Permissão — O que funciona no modo `-p`

A CLI do Claude Code é executada em **modo `-p` (não interativo)** quando usada através do ccdb. A CLI não tem um terminal onde perguntar, então o ccdb repassa as perguntas de permissão ao Console, ao Discord ou ao Teams, onde você permite ou nega. Uma pergunta que ninguém responde em dois minutos (`CCDB_PERMISSION_TIMEOUT_SECONDS`) conta como negada, e o Claude continua sem aquela etapa. Para trabalhos executados enquanto você está ausente, escolha um modo que não pergunte; veja [Agendamentos](../../schedules.md#permissions-when-nobody-is-there).

| Modo | Comportamento no modo `-p` | Recomendação |
|------|----------------------|----------------|
| `default` | ⚠️ Pergunta antes de edições e da maioria dos comandos | Quando você quer decidir cada etapa e está presente para responder |
| `acceptEdits` | ⚠️ Edit/Write auto-aprovados, pergunta antes da maioria dos comandos Bash | O padrão. Adequado enquanto você está presente para responder |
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

> **Botões de permissão em Discord:** Quando um modo pergunta, como `default` ou `acceptEdits`, Claude emite eventos `permission_request` e ccdb mostra botões Allow/Deny na thread. A entrada padrão permanece aberta (modo de entrada stream-json) para que o bot possa enviar respostas a Claude. Se você estiver usando o modo `auto` ou `plan`, o Claude decide a maioria das permissões por conta própria. Quando `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true` (modo yolo), ccdb **auto-aprova** Eventos `permission_request` imediatamente — Não são mostrados botões Permitir/Negar. Isso contorna uma regressão da CLI (v2.1.78+, upstream [#35895](https://github.com/anthropics/claude-code/issues/35895)) em que `--dangerously-skip-permissions` não consegue ignorar a verificação de caminhos sensíveis no nível do arquivo.

## Configuração do bot do Discord

1. Criar uma nova aplicação em [Portal de Desenvolvedor Discord](https://discord.com/developers/applications)
2. Crie um bot e copie o token
3. Habilite **Message Content Intent** em Privileged Gateway Intents
4. Convide o bot com estas permissões:
   - Enviar Mensagens
   - Criar Tópicos Públicos
   - Mensagens em Threads
   - Adicionar Reações
   - Manage Messages (para limpeza de reações)
   - Ler o histórico de mensagens

## Microsoft Teams

Teams é uma produção **irmão** Frontend, não um porto. `claude_discord` e `claude_teams` implementam cada um o vocabulário em `claude_code_core.frontend`, nem importam o outro, e o mesmo contrato de conformidade é executado contra ambos — É o que impede que "o lado Teams esteja faltando algo" de ser encontrado por um usuário meses depois.

```bash
uv sync --extra teams
python -m claude_teams manifest --out dist/teams-app.zip
```

O lançador normal roda Discord e Teams simultaneamente com `CCDB_FRONTENDS=discord,teams`. O receptor público verifica os tokens do Bot Framework e enquete as atividades; o `ActivityPuller` privado os consome em saída, envia cada alerta através do mesmo uso do corredor de sessão Discord e publica o resultado de volta para o Teams. O anfitrião da sessão não precisa de um ouvinte Teams de entrada.

A experiência Teams não é um porto da Discord. Uma resposta que Discord fragmentos em quinze mensagens chega como **um**e a coluna de embutir postagens Discord por chamada de ferramenta torna-se **um único cartão que se mantém atualizado** — pois o Teams permite 1.800 operações por hora por conversa, e o design do Discord gastaria todo o orçamento de uma sessão longa apenas no histórico de mensagens.

Os avisos são responsáveis: uma imprensa de cartão chega como uma invocação, é verificada contra a conversa em que foi postada e resolve a sessão que espera por ela. Um pedido de permissão não respondido nega, e o mesmo acontece com um cartão cujo não pode ser postado — Um alerta que ninguém podia ver não deve ser mais seguro de ignorar do que um que ninguém respondeu.

A superfície Teams suporta consentimento de arquivo de bate-papo pessoal através de um upload único URL — cujo anfitrião é verificado contra os próprios domínios da Microsoft antes de um byte se move. A entrega de arquivos de canal não é suportada, e o relay de fila privada ainda não preenche a chamada de consentimento de arquivo. O contrato de conformidade é executado duas vezes por causa da lacuna do canal no nível da superfície: um bate-papo pessoal passa por todas as 18 verificações, um canal falha exatamente uma e o teste afirma qual.

Discord, Teams precisa de um **endpoint público HTTPS**, uma aplicação Entra, um Bot Azure, um pacote de aplicações Teams instalável e uma fila entre os lados público e privado. Os valores são específicos do inquilino, portanto, nenhum manifesto de check-in único pode ser seguro ou correto.

Siga o [Guia de configuração Teams de ponta a ponta](../../teams-setup.md) desde o registro até a primeira interação Teams → agente → Teams. Veja [Comportamento superficial Teams](../../teams.md) para detalhes de capacidade e [o modelo de segurança de relay](../../teams-relay.md) para o limite de confiança e operação medida.

---

[O que você pode fazer](features.md) · [Referência de recursos](reference.md) · **Primeiros passos** · [Automação, agendador e API REST](automation.md) · [Arquitetura e contexto do projeto](architecture.md)
