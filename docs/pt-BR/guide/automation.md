# Automação e API REST

[Voltar ao início](../README.md)

## Automação GitHub + Claude Code

### Exemplo: Sincronização Automática de Documentação

A cada push para `main`, o Claude Code:
1. Puxa as últimas mudanças e analisa o diff
2. Atualiza a documentação em inglês
3. Traduz para o japonês (ou quaisquer idiomas alvo)
4. Cria um PR com um resumo bilíngue
5. Habilita auto-merge — faz merge automaticamente quando o CI passa

**GitHub Actions:**

```yaml
# .github/workflows/docs-sync.yml
name: Documentation Sync
on:
  push:
    branches: [main]
jobs:
  trigger:
    if: "!contains(github.event.head_commit.message, '[docs-sync]')"
    runs-on: ubuntu-latest
    steps:
      - run: |
          curl -X POST "${{ secrets.DISCORD_WEBHOOK_URL }}" \
            -H "Content-Type: application/json" \
            -d '{"content": "🔄 docs-sync"}'
```

**Configuração do bot:**

```python
from claude_discord import WebhookTriggerCog, WebhookTrigger, ClaudeRunner

runner = ClaudeRunner(command="claude", model="sonnet")

triggers = {
    "🔄 docs-sync": WebhookTrigger(
        prompt="Analyze changes, update docs, create a PR with bilingual summary, enable auto-merge.",
        working_dir="/home/user/my-project",
        timeout=600,
    ),
}

await bot.add_cog(WebhookTriggerCog(
    bot=bot,
    runner=runner,
    triggers=triggers,
    channel_ids={YOUR_CHANNEL_ID},
))
```

**Segurança:** Os prompts são definidos no lado do servidor. Os webhooks apenas selecionam qual gatilho disparar — sem injeção arbitrária de prompt.

### Exemplo: Auto-Aprovar PRs do Dono

```yaml
# .github/workflows/auto-approve.yml
name: Auto Approve Owner PRs
on:
  pull_request:
    types: [opened, synchronize, reopened]
jobs:
  auto-approve:
    if: github.event.pull_request.user.login == 'your-username'
    runs-on: ubuntu-latest
    permissions:
      pull-requests: write
      contents: write
    steps:
      - env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: |
          gh pr review "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --approve
          gh pr merge "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --auto --squash
```

## Tarefas Agendadas

Registre tarefas periódicas do Claude Code em tempo de execução — sem alterações de código, sem redeploys.

De dentro de uma sessão do Discord, o Claude pode registrar uma tarefa:

```bash
# Claude calls this inside a session:
curl -X POST "$CCDB_API_URL/api/tasks" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Check for outdated deps and open an issue if found", "interval_seconds": 604800}'
```

Ou registre a partir dos seus próprios scripts:

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Weekly security scan", "interval_seconds": 604800}'
```

O loop mestre de 30 segundos captura as tarefas vencidas e cria sessões do Claude Code automaticamente.

## Auto-Upgrade

Atualize automaticamente o bot quando um novo release é publicado:

```python
from claude_discord import AutoUpgradeCog, UpgradeConfig

config = UpgradeConfig(
    package_name="claude-code-discord-bridge",
    trigger_prefix="🔄 bot-upgrade",
    working_dir="/home/user/my-bot",
    restart_command=["sudo", "systemctl", "restart", "my-bot.service"],
    restart_approval=True,       # React ✅ in thread, or click button in channel
    slash_command_enabled=True,  # Enable /upgrade slash command (opt-in, default False)
)

await bot.add_cog(AutoUpgradeCog(bot, config))
```

#### Gatilho Manual via `/upgrade`

Quando `slash_command_enabled=True`, qualquer usuário autorizado pode rodar `/upgrade` diretamente no Discord para disparar o mesmo pipeline de atualização — sem necessidade de webhook. O comando funciona tanto em canais de texto quanto em threads (rodá-lo dentro de uma thread cria a thread de atualização no canal pai). Ele respeita as barreiras `upgrade_approval` e `restart_approval`, cria uma thread de progresso e lida graciosamente com execuções concorrentes (responde de forma efêmera se uma atualização já estiver em andamento).

Antes de reiniciar, o `AutoUpgradeCog`:

1. **Captura snapshot das sessões ativas** — Coleta todas as threads com sessões do Claude em execução (duck-typed: qualquer Cog com um dict `_active_runners` é descoberto automaticamente).
2. **Drena** — Aguarda as sessões ativas terminarem naturalmente.
3. **Marca para retomada** — Salva os IDs das threads ativas na tabela de retomadas pendentes. Na próxima inicialização, essas sessões são retomadas com um prompt de segurança em primeiro lugar: o Claude relata no que estava trabalhando e pede ao usuário para reconfirmar antes de retomar qualquer trabalho de implementação (mudanças de código, commits, PRs). Isso evita ações não intencionais depois que a compressão de contexto pode ter apagado o estado de aprovação da tarefa.
4. **Reinicia** — Executa o comando de reinício configurado.

Qualquer Cog com uma propriedade `active_count` é descoberto automaticamente e drenado:

```python
class MyCog(commands.Cog):
    @property
    def active_count(self) -> int:
        return len(self._running_tasks)
```

A marcação de sessão é totalmente opt-in — ela só ativa quando `setup_bridge()` inicializou o banco de dados de sessões (o padrão). Quando habilitada, as sessões retomam com a continuidade `--resume` para que o Claude Code possa continuar exatamente a conversa de onde parou.

> **Cobertura:** `AutoUpgradeCog` cobre reinícios disparados por atualização. Para *todos os outros* desligamentos (`systemctl stop`, `bot.close()`, SIGTERM), `ClaudeChatCog.cog_unload()` fornece uma segunda rede de segurança automática.

## REST API

REST API opcional para notificações e gerenciamento de tarefas. Requer aiohttp:

```bash
uv add "claude-code-discord-bridge[api]"
```

### Endpoints

| Método | Caminho | Descrição |
|--------|---------|-----------|
| GET | `/api/health` | Verificação de saúde |
| POST | `/api/notify` | Enviar notificação imediata |
| POST | `/api/schedule` | Agendar uma notificação |
| GET | `/api/scheduled` | Listar notificações pendentes |
| DELETE | `/api/scheduled/{id}` | Cancelar uma notificação |
| POST | `/api/tasks` | Registrar uma tarefa agendada do Claude Code |
| GET | `/api/tasks` | Listar tarefas registradas |
| DELETE | `/api/tasks/{id}` | Remover uma tarefa |
| PATCH | `/api/tasks/{id}` | Atualizar uma tarefa (ativar/desativar, mudar agendamento) |
| POST | `/api/spawn` | Criar uma nova thread do Discord e iniciar uma sessão do Claude Code (não bloqueante); passe `auto_start: false` para adiar o Claude até a primeira resposta do usuário |
| POST | `/api/ingest` | Spawn externo autenticado (extensão de navegador / webhook) com anexos base64; retorna um `result_id` quando a recuperação de resultados está configurada |
| GET | `/api/ingest/{result_id}` | Fazer polling da resposta final da sessão criada (`status`/`result`/`error`/`thread_id`) |
| POST | `/api/mark-resume` | Marcar uma thread para retomada automática na próxima inicialização do bot |
| GET | `/api/lounge` | Ler mensagens recentes do AI Lounge |
| POST | `/api/lounge` | Publicar uma mensagem no AI Lounge (com `label` opcional) |
| GET | `/api/sessions` | Listar cada sessão — viva e armazenada — com estado, diretório de trabalho e nota de lounge mais recente (`state=running`, `exclude_thread`, `limit`) |
| GET | `/api/threads/{thread_id}/messages` | Ler a conversa de outra thread, das mais antigas primeiro (`limit`) |
| POST | `/api/claims` | Reivindicar um recurso antes de trabalhar nele — 201 quando adquirido, 409 com o detentor quando já tomado |
| GET | `/api/claims` | Listar reivindicações ao vivo (filtro `resource` opcional) |
| DELETE | `/api/claims` | Liberar uma reivindicação (`resource`, `thread_id`, `force=true` opcional) |
| POST | `/api/threads/{thread_id}/message` | Retransmitir uma mensagem de uma sessão para outra (`text`, `from_thread`, `mode`, `hop`) |

```bash
# Send notification (embed format, default)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Build succeeded!", "title": "CI/CD"}'

# Send plain text notification (no embed)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Deployment done!", "format": "text"}'

# Send a Discord Poll
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Vote now",
    "poll": {
      "question": "Which release track?",
      "answers": ["Stable", "Beta", "Nightly"],
      "duration_hours": 24,
      "allow_multiselect": false
    }
  }'

# Register a recurring task
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Daily standup summary", "interval_seconds": 86400}'
```
