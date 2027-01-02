# Automação, agendador e API REST

← Voltar ao [README](../README.md) · [O que você pode fazer](features.md) · [Referência de recursos](reference.md) · [Primeiros passos](getting-started.md) · **Automação, agendador e API REST** · [Arquitetura e contexto do projeto](architecture.md)

## Agendamentos integrados no Console

Abra **🗓 Schedules → ⚙️ AI of your jobs, and check details**; os agendamentos integrados ficam no topo. Um administrador registra as tarefas confiáveis na inicialização. Não é preciso ter o Workspace. Não é possível digitar um comando ou caminho aqui. As configurações de IA abaixo da lista valem para as suas [tarefas privadas](../../private-jobs.md#jobs-that-use-an-ai).

Todo Console inclui a **Goal consistency check**. Ela procura trabalho pendente em metas já alcançadas e registros que não batem entre si, sem IA e sem editar nada. Ela começa pausada: escolha **Run once** para experimentá-la e depois **Enable** para executá-la a cada 24 horas.

![Automation: a Goal consistency check após uma execução, com Enable, Run once e o histórico de execuções](../../images/guide/en/automation.png)

<sub>Dados fictícios. Gere novamente com [`scripts/docs_screenshots/run.sh`](../../../scripts/docs_screenshots/run.sh).</sub>

- **Enable** inicia o agendamento. **Pause** interrompe as próximas execuções. **Cancel and pause** também solicita o cancelamento da execução ativa. Não desfaz o trabalho já realizado.
- **Run once** funciona mesmo com o agendamento pausado. **Refresh** mostra a próxima execução e o resultado mais recente no horário local do seu dispositivo. Expanda **Run history** para ver os horários de início e término, as tentativas e as configurações de tempo limite.
- **Pending review** significa que você deve examinar a saída da tarefa. O agendamento regular continua, sem nova tentativa automática para esse resultado. Depois de uma falha, um tempo esgotado ou uma interrupção, confira os logs e os resultados parciais antes de **Retry once** para não repetir efeitos colaterais. Se uma execução já estiver ativa, atualize a página em vez de enviar de novo.

## Automação com GitHub e Claude Code

### Exemplo: Sincronização automática da documentação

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

### Exemplo: Aprovação automática dos PRs do proprietário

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
    steps:
      - name: Approve with the workflow token
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr review "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --approve
      - name: Enable auto-merge as the repository owner
        env:
          GH_TOKEN: ${{ secrets.ADMIN_PAT }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr merge "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --auto --squash
```

Use um token de proprietário com escopo estreito para `ADMIN_PAT`, armazene-o como um segredo de ações de repositório e proteja o fluxo de trabalho como qualquer outra credencial de liberação. O token importa porque o ator que permite a auto-fusão se torna o eventual ator de fusão. Uma fusão atribuída ao `GITHUB_TOKEN` não emite nenhum evento `push` e não fecha questões nomeadas pelo `Closes #123`; uma fusão atribuída ao proprietário faz as duas coisas. Coloque o trabalho pós-merge em um fluxo de trabalho separado desencadeado pelo `push` para o `main` em vez de manter esse trabalho aberto em um loop de votação. Veja as medidas e trade-offs em [docs/merge-events.md](../merge-events.md).

## Tarefas Agendadas

Registre tarefas periódicas do Claude Code em tempo de execução — sem alterações de código, sem redeploys. Para dias da semana, trabalhos únicos, resultados das execuções e a [pergunta sobre uma tarefa que continua falhando](../../schedules.md#a-task-that-keeps-failing), veja [Agendamentos](../../schedules.md). Para executar um comando seu na hora certa, sem IA, use uma [tarefa privada](../../private-jobs.md).

De dentro de uma sessão do Discord, o Claude pode registrar uma tarefa:

```bash
# Claude calls this inside a session:
curl -X POST "$CCDB_API_URL/api/tasks" \
  -H "Content-Type: application/json" \
  -d '{"name": "outdated-deps", "prompt": "Check for outdated deps and open an issue if found", "interval_seconds": 604800}'
```

Ou registre a partir dos seus próprios scripts:

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"name": "security-scan", "prompt": "Weekly security scan", "interval_seconds": 604800}'
```

O loop mestre de 30 segundos captura as tarefas vencidas e cria sessões do Claude Code automaticamente.

### Como fixar o backend e o modelo de uma tarefa

Uma tarefa é executada em qualquer backend `/backend` resolve quando ele dispara. Isso geralmente é o que você quer — mudar a implantação para Codex e os empregos noturnos se movem com ele — Mas nem sempre: um digest barato pertence a um modelo pequeno, não importa o que os humanos estejam usando, e uma tarefa escrita contra o vocabulário de ferramentas de um agente não deve se mover silenciosamente para outro.

`backend` pinos o backend, `model` pinos o modelo dentro dele:

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{"name": "nightly-digest", "prompt": "Summarise today'"'"'s commits",
       "interval_seconds": 86400, "channel_id": 123,
       "backend": "codex", "model": "gpt-5.6-sol"}'
```

- `backend` deve ser um dos `claude`, `codex`, `local`, `agui`, `pi`, `antigravity`.
- `model` é texto livre — A mesma IDs que `/model set` aceita — mas é apenas válido **Juntamente com um backend**, porque um ID modelo pertence a um backend. Enviar um modelo sozinho é um `400` em vez de uma tarefa que falha todas as noites em qualquer backend que esteja ativo.
- Omitem tanto e nada muda: a tarefa segue o cenário thread/global, como toda tarefa existente já faz.
- `PATCH /api/tasks/{id}` define ou muda o pino; `null` limpa-lo. Limpar o backend enquanto um modelo ainda é fixado é recusado pela mesma razão.
- `/effort` é **Não** Pinado. Ele resolve a partir das configurações de qualquer backend que a tarefa termina, de modo que uma mudança de esforço ainda atinge tarefas fixadas.

### Como anonimizar uma tarefa

Envie `"anonymize": true` ao registrar uma tarefa, e as conversas dela serão [anonimizadas](../../anonymize-contexts.md). O valor precisa ser booleano; qualquer outra coisa resulta em `400`. Omiti-lo não desativa a anonimização quando um contexto ou o padrão a ativa. `PATCH` ignora `anonymize`: para alterá-lo, exclua a tarefa e registre-a novamente. Somente os backends `claude` e `codex` podem ser executados com anonimização; em qualquer outro, a execução é recusada. O Codex precisa do [login do ChatGPT](../../anonymization.md#codex).

Uma tarefa também passa a ser anonimizada quando `from_thread` ou `thread_id` indica uma conversa anonimizada no registro, mesmo com `"anonymize": false`. `from_thread` tem o mesmo efeito quando você altera uma tarefa com `PATCH`.

## Auto-Atualização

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

#### Acionamento manual via `/upgrade`

Quando `slash_command_enabled=True`, qualquer usuário autorizado pode rodar `/upgrade` diretamente no Discord para disparar o mesmo pipeline de atualização — sem necessidade de webhook. O comando funciona tanto em canais de texto quanto em threads (rodá-lo dentro de uma thread cria a thread de atualização no canal pai). Ele respeita as barreiras `upgrade_approval` e `restart_approval`, cria uma thread de progresso e lida graciosamente com execuções concorrentes (responde de forma efêmera se uma atualização já estiver em andamento).

O título da thread de atualização usa o mesmo marcador de resultado das threads de agentes: 📋 enquanto espera aprovação, ✅ ao iniciar a reinicialização (ou concluir a atualização sem reiniciar) e ⚠️ se alguma etapa falhar. Uma atualização que apenas reservou uma reinicialização continua aberta e passa a ✅ depois dessa reinicialização. As conversas de atualização no Console trazem os mesmos marcadores. Se o bot reiniciar antes que alguém aprove a solicitação, ela é encerrada com ✅ — A próxima versão abre um novo thread. Então, o Console lista apenas a atualização que realmente espera por você.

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

> **Cobertura:** `AutoUpgradeCog` cobre reinícios disparados por atualização. Para *todos os outros* desligamentos (`systemctl stop`, `bot.close()`, SIGTERM), `ClaudeChatCog.save_running_turns()` fornece uma segunda rede de segurança automática, tanto para threads do Discord quanto para conversas do Console. Turnos interrompidos por uma falha são recuperados separadamente; veja [Confiabilidade em execução](../../runtime-reliability.md#turns-cut-off-by-a-crash).

## REST API

REST API opcional para notificações e gerenciamento de tarefas. Requer aiohttp:

```bash
uv sync --extra api
```

### Endpoints

| Método | Caminho | Descrição |
|--------|------|-------------|
| GET | `/api/health` | Verificação de saúde |
| POST | `/api/notify` | Enviar notificação imediata (`channel_id` também pode ser um ID de conversação [Ebi AI Console](../../console.md) — a mensagem é postada lá, com menções Discord despidas). `kind` opcional (`action` / `incident` / `fyi`) e `key` rota um aviso sem um alvo alcançável para um cartão, uma thread de investigação ou um digest diário — ver [Tipos de aviso](../../notice-kinds.md) |
| POST | `/api/schedule` | Agendar uma notificação |
| GET | `/api/scheduled` | Listar notificações pendentes |
| DELETE | `/api/scheduled/{id}` | Cancelar uma notificação |
| POST | `/api/tasks` | Registrar uma tarefa agendada do Claude Code, recorrente, em determinados `weekdays` ou uma única vez com `run_at` ([campos](../../schedules.md#register-through-the-api)); `anonymize: true` [anonimiza as conversas dela](#como-anonimizar-uma-tarefa) |
| GET | `/api/tasks` | Listar tarefas registradas |
| GET | `/api/tasks/{id}/runs` | Listar as 20 execuções mais recentes da tarefa, da mais nova para a mais antiga, com [status](../../schedules.md#results), conversa e erro |
| DELETE | `/api/tasks/{id}` | Remover uma tarefa |
| PATCH | `/api/tasks/{id}` | Atualizar uma tarefa (ativar/desativar, mudar agendamento, fixar backend/modelo) |
| GET | `/api/skills/{name}` | Uma habilidade que acompanha o relay, em Markdown |
| POST | `/api/spawn` | Crie uma thread no Discord e inicie uma sessão do Claude Code sem bloquear. Use `auto_start: false` para adiar o agente até a primeira resposta do usuário, que chega a ele [com a postagem inicial como contexto](features.md#criação-de-sessão-programática) (um cartão pergunta se deve começar), `user_id` para incluir o solicitante ou `ai` (`{backend, model, effort, connection}`) para fixar a IA em todos os turnos da thread (veja [backends](../../backends.md#choosing-the-ai-per-spawn)). Retorna 409 quando `parent_thread_id` é uma [sessão de metas](../goals.md#dedicar-tempo-às-suas-metas), que não inicia nenhum outro trabalho |
| POST | `/api/ingest` | Spawn externo autenticado (extensão de navegador / webhook) com anexos base64; retorna um `result_id` quando a recuperação de resultados está configurada |
| GET | `/api/ingest/{result_id}` | Fazer polling da resposta final da sessão criada (`status`/`result`/`error`/`thread_id`) |
| GET | `/api/ingest/summary` | Leia o resumo acumulado e o `marker` de uma thread longa de ingestão por `key` (exige token de ingestão) para que o cliente exporte apenas as diferenças |
| POST | `/api/ingest/summary` | Salve o resumo atualizado (`result_id` + `summary`) a partir da sessão — plano de controle em localhost. ccdb avança o `marker` com base no registro de ingestão |
| DELETE | `/api/ingest/summary` | Limpar o resumo armazenado para `key`, forçando um resumo completo na próxima ingestão |
| POST | `/api/teams/sync/plan` | Consulte o que falta no espelho da thread de origem — envie IDs e hashes e receba `want_messages`/`want_attachments`/`newest_have_mid` (exige token de ingestão) |
| POST | `/api/teams/sync/push` | Armazene cada mensagem solicitada em um arquivo no vault, com anexos e um `chain.jsonl` que só aceita acréscimos |
| POST | `/api/teams/sync/ignore` | Interrompa (`ignore: true`) ou retome (`ignore: false`) o acompanhamento de anexos ausentes de uma thread. Os arquivos ignorados deixam o `pending`/`unavailable`, não são mais solicitados e permanecem listados no `ignored` e no README |
| POST | `/api/teams/reply/status` | Somente leitura. Exige token de ingestão. Estado da última resposta de uma thread com base nas mensagens em tela: `none`, `generating`, `ready`, `unverified`, `stale`, `posted` ou `failed`, com o corpo da resposta e as mudanças |
| POST | `/api/teams/reply/done` | Exige token de ingestão. A pessoa respondeu. Feche todas as threads de resposta criadas para essa thread do Teams como o botão Done do Console. Retorna 409 se alguma estiver em execução (nenhuma é fechada) e 404 se não existir nenhuma |
| POST | `/api/teams/reply/stop` | Exige token de ingestão. Interrompa o turno em execução de cada thread de resposta criada para essa thread do Teams, como o botão Stop do Console. `stopped: []` quando nada corre, 404 quando não existe |
| POST | `/api/mark-resume` | Marcar uma thread para retomada automática na próxima inicialização do bot |
| GET | `/api/lounge` | Ler mensagens recentes do AI Lounge |
| POST | `/api/lounge` | Postar uma mensagem no AI Lounge (com opcional `label`); retorna um campo `hint` quando a mensagem exceder 200 caracteres |
| GET | `/api/sessions` | Listar cada sessão — viva e armazenada — com estado, diretório de trabalho e nota de lounge mais recente (`state=running`, `exclude_thread`, `limit`) |
| GET | `/api/slots` | Fila de slot de sessão: `max_slots`, threads segurando uma vaga (`running`) e a fila em ordem de início (`waiting`) |
| GET | `/api/restart` | Estado de reinício reservado: `reserved`, `phase` (`idle` / `draining` / `restarting`), contagem de execução e espera, `last_error` |
| POST | `/api/restart` | Reserve uma reinicialização. Suspenda a fila, reinicie quando não houver mais tarefas em execução e processe tudo que ficou na fila (202 ou 200 se já reservado) |
| DELETE | `/api/restart` | Cancelar a reserva; a fila retoma, e uma conversa que continuaria após a reinicialização recebe um cartão se nada mais a fizer avançar (404 nenhuma, 409 já reiniciando) |
| POST | `/api/slots/{thread_id}/{action}` | Alinhar a fila — `prioritize` / `defer` uma thread de espera, `pause` um corredor um (404 estado errado, 409 conflito, como `nothing_waiting`, 503 sem limite configurado) |
| GET | `/api/search` | Encontrar uma thread anterior por palavra-chave — `LIKE` no resumo e no diretório de trabalho. Adicione `body=1` para incluir as transcrições locais do Claude (cada resultado inclui `snippet` e `source`). Cada ocorrência inclui Discord `deep_link` (`q` obrigatório, `origin` opcional, `limit` limitado a 50) |
| GET | `/api/threads/{thread_id}/messages` | Ler a conversa de outra thread, das mais antigas primeiro (`limit`) |
| POST | `/api/claims` | Reivindicar um recurso antes de trabalhar nele — 201 quando adquirido, 409 com o detentor quando já tomado |
| GET | `/api/claims` | Listar reservas ao vivo (filtro `resource` opcional) |
| DELETE | `/api/claims` | Liberar uma reserva (`resource`, `thread_id`, `force=true` opcional) |
| POST | `/api/threads/{thread}/board-snapshot` | Obtenha uma única vez pela interface de loopback a [lista do Console compartilhada com esta thread](../../console.md#test-menu-navigation-with-local-data). Além da autenticação exigida pela API, envie a `CCDB_BOARD_KEY` da thread no cabeçalho `X-Board-Key`. Retorna 403 se a solicitação não for local ou a chave for inválida e 404 se o snapshot não existir, tiver expirado ou já tiver sido usado. |
| POST | `/api/waits` | Encerre o turno enquanto a CI roda. Registre uma verificação (`thread_id`, `argv`, `pending_exit_codes` e/ou `done_values`, opcionais `interval_seconds`, `timeout_seconds`, `label`, `note`, `cwd`). A thread é retomada na conclusão, ao esgotar o prazo ou após 5 falhas consecutivas. Retorna 201 na criação, 200 se a mesma verificação já aguarda, 429 acima do limite e 503 se as esperas estiverem desativadas. Ver [docs/waits.md](../../waits.md) |
| GET | `/api/waits` | Esperas ativas com o último resultado da sonda (opcional `thread_id`). `status=undeliverable` lista, em vez disso, as esperas concluídas cujo resultado não chegou a nenhuma conversa, com o motivo em `delivery_error`; 400 para qualquer outro `status`, exceto `active`. Ver [Esperas não entregues](../../waits.md#undeliverable-waits) |
| DELETE | `/api/waits/{id}` | Cancelar uma espera (com `thread_id`, somente se essa thread possuir) |
| POST | `/api/threads/{thread_id}/message` | Retransmitir uma mensagem de uma sessão para outra (`text`, `from_thread`, `mode`, `hop`) |
| POST | `/api/threads/{thread_id}/candidate` | Propor o fechamento de uma thread: um candidato a conclusão (prefixa o título com `🏁`; idempotente). Apenas um humano marca que fez |
| POST | `/api/threads/{thread_id}/done` | Mesmo que `/candidate`, mantido para prompts existentes |
| POST | `/api/threads/{thread_id}/complete` | Fechar uma thread **apenas a pedido explícito do usuário** — efeito semelhante ao do console. Corpo `{"from_thread": <caller>, "user_request": "<the user's words>"}`. Quem chama pode encerrar a própria thread ou uma descendente de qualquer nível. Retorna 400 sem `user_request`, 403 fora da família e 409 se o destino ainda estiver em execução |
| POST | `/api/threads/{thread_id}/waiting` | Marcar uma thread como esperando no humano (prefixa o título com `❓`, substituindo `✅`/`⚠️`; removido na próxima resposta humana; idempotente) |
| POST | `/api/threads/{thread_id}/review` | Marcar uma thread como tendo um produto para o ser humano revisar (prefixa o título com `👀`, substituindo qualquer outro marcador de resultado; removido na próxima resposta humana; idempotente) |
| POST | `/api/threads/{thread_id}/action` | Marcar uma thread como esperando por uma tarefa que o humano deve fazer fora do chat — a todo (prefixa o título com `📋`, substituindo qualquer outro marcador de resultado; removido na próxima resposta humana; idempotente) |

Os quatro endpoints de marcação retornam `200` com `marked` ou `unchanged`, ou `202` com `queued` quando a mudança de nome aguarda o fim do limite de requisições do Discord (a mudança ocorre em segundo plano — não tente novamente).

```bash
# Send notification (embed format, default)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Build succeeded!", "title": "CI/CD"}'

# A notice the person must act on: a card on the Console's secretary home
curl -X POST http://localhost:8080/api/notify \
  -H "Content-Type: application/json" \
  -d '{"message": "Meeting starts in 21 minutes", "kind": "action", "key": "meeting:weekly"}'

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
  -d '{"name": "daily-standup", "prompt": "Daily standup summary", "interval_seconds": 86400}'
```

---

[O que você pode fazer](features.md) · [Referência de recursos](reference.md) · [Primeiros passos](getting-started.md) · **Automação, agendador e API REST** · [Arquitetura e contexto do projeto](architecture.md)
