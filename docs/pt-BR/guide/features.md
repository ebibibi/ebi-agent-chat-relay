# Recursos e coordenação

[Voltar ao início](../README.md)

## Novidades do v5

A versão 5 dá ao relay **uma GUI própria: o Ebi AI Console**, uma tela web, no desktop ou no
celular, onde você vê todas as threads de agentes de uma vez, decide o que fazer agora e age.

- **Visão Focus** (a padrão) responde "o que eu faço agora?". Um modelo rápido — o mais barato do
  backend que você usa, em uma única chamada e sem ferramentas — preenche prioridade, prazo,
  próximo passo, se dá para fazer já e se depende de um lugar. Um valor definido por uma pessoa
  sempre prevalece.
- **Aja sem sair da tela**: responda anexando qualquer arquivo, visualize arquivos no lugar, troque
  backend, modelo e effort com um seletor, ajuste o limite de sessões simultâneas e pause, retome
  ou pare o trabalho em andamento.
- **Mantenha o trabalho delegado ao lado da conversa principal**: um painel recolhível mostra o
  status de filhos e netos, os relatórios mais recentes e as contagens de tarefas concluídas.
  Inspecione um filho e volte à conversa pai para decidir; responder diretamente a um filho exige
  uma escolha explícita.
- **Opcional e aditivo**: nada inicia a menos que `CCDB_CONSOLE_PORT` esteja definido, e Discord,
  Teams, os backends, a API REST e o agendador não mudam. Com o console ativado, a triagem
  automática fica ligada por padrão; `CCDB_CONSOLE_TRIAGE=0` a desliga.

**A versão 5.1 adiciona a integração com o Workspace e mais formas de gerenciar conversas:**

- **Tarefas do Ebi Workspace**: navegue por contextos e projetos, leia visões gerais, adicione,
  edite e conclua tarefas, e inicie trabalho de IA a partir de uma tarefa. O `status.md` do
  projeto e o `single-actions.md` do contexto continuam sendo a fonte da verdade; verificações de
  revisão rejeitam edições desatualizadas.
- **Busca de mensagens**: encontre texto no histórico de conversas disponível e nas transcrições
  locais, com trechos e links para a thread correspondente, sem chamadas de IA.
- **Gerencie famílias de threads**: configure separadamente backend, modelo e effort do gerente e
  dos filhos, e selecione várias threads para concluir juntas. Concluir um pai inclui os
  descendentes.
- **Controles no desktop e no celular**: copie o conteúdo de arquivos de texto e links de threads,
  alterne entre japonês e inglês sem perder rascunhos ou anexos, e mantenha o editor acessível no
  celular.

Veja as [notas da versão 5.1.0](../../releases/v5.1.0.md), o [guia do console](../../console.md) e o
[ADR-0014](../../adr/0014-publish-the-ebi-ai-console-as-v5.md) (em inglês). A seguir vem a
**integração com o agendador**.

## Novidades do v4

A versão 4 torna explícitas duas escolhas independentes: **onde as pessoas conversam** e
**qual agente faz o trabalho**. Qualquer frontend suportado pode usar qualquer backend
suportado.

### Frontend × backend

| | Claude Code | OpenAI Codex | Local | AG-UI | pi |
|---|---:|---:|---:|---:|---:|
| Discord | ✅ | ✅ | ✅ | ✅ | ✅ |
| Microsoft Teams | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Discord** continua sendo o padrão sem migração. Implantações existentes iniciam
  exatamente como antes.
- **Microsoft Teams** está pronto para produção por meio de um pequeno receptor público e de
  um `ActivityPuller` somente-saída no host privado de sessões. Discord e Teams podem rodar
  juntos em um único processo com `CCDB_FRONTENDS=discord,teams`.
- **AG-UI** conecta qualquer uma das superfícies de chat a um agente HTTP/SSE que implemente
  o Agent–User Interaction Protocol. Claude Code, Codex e o backend local protegido continuam
  disponíveis.
- **pi** executa a CLI do [pi](https://github.com/earendil-works/pi), que alcança Anthropic,
  OpenAI, Google, GitHub Copilot e servidores locais compatíveis com OpenAI através de um
  único agente. Ela não tem sandbox nos modos não interativos usados pelo ccdb, então se
  recusa a iniciar até que `CCDB_PI_ALLOW_UNSANDBOXED=1` declare que o isolamento do próprio
  host é confiável.

Comece pelo [guia de backends](../../backends.md). Para o Teams, siga o
[guia completo de configuração do Microsoft Teams](../../teams-setup.md) e depois use as
referências mais detalhadas de [comportamento da superfície](../../teams.md) e
[modelo de segurança do relay](../../teams-relay.md).



> **Aviso:** Este projeto não é afiliado, endossado ou oficialmente conectado à Anthropic ou OpenAI. "Claude" e "Claude Code" são marcas registradas da Anthropic, PBC; "OpenAI", "Codex" e "ChatGPT" são marcas registradas da OpenAI. Esta é uma ferramenta de código aberto independente que faz interface com o Claude Code CLI e o OpenAI Codex CLI.

> **Construído inteiramente pelo Claude Code.** Todo este codebase — arquitetura, implementação, testes, documentação — foi escrito pelo próprio Claude Code. O autor humano forneceu requisitos e direcionamento via linguagem natural. Veja [Como Este Projeto Foi Construído](architecture.md#como-este-projeto-foi-construído).

## A Grande Ideia: Sessões Paralelas Sem Medo

Quando você envia tarefas para o Claude Code ou o OpenAI Codex em threads separadas do Discord, a bridge faz quatro coisas automaticamente — independentemente de qual backend você escolheu:

1. **Injeção de aviso de concorrência** — O system prompt de cada sessão inclui instruções obrigatórias: criar um git worktree, trabalhar apenas dentro dele, nunca tocar o diretório de trabalho principal diretamente.

2. **Registro de sessões ativas** — Cada sessão em execução conhece as outras. Se duas sessões estão prestes a tocar o mesmo repositório, elas podem coordenar em vez de conflitar.

3. **AI Lounge** — Uma "sala de descanso" sessão-a-sessão injetada em cada prompt. Antes de começar, cada sessão lê as mensagens recentes do lounge para ver o que as outras sessões estão fazendo, e reivindica o repositório, issue ou arquivo que está prestes a tocar (veja [Reivindicações de Recursos](features.md#reivindicações-de-recursos)) para que uma segunda sessão seja rejeitada antes de duplicar o trabalho. Antes de operações destrutivas (force push, reinício do bot, drop de DB), as sessões verificam o lounge primeiro para não atropelar o trabalho umas das outras.

4. **Superfície agnóstica de backend** — A mesma UI do Discord, comandos slash, agendador, API e Lounge funcionam da mesma forma quer uma thread rode Claude ou Codex. Misture backends entre threads se quiser — por exemplo, Claude para refatorações, Codex para revisão de código — usando `/backend` por thread.

```
Thread A (feature)    ──→  Claude Code  (worktree-A)  ─┐
Thread B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Thread C (docs)       ──→  Claude Code  (worktree-C)  ─┘    "A: auth refactor in progress"
                                                             "B: PR #42 review done (codex)"
                                                             "C: updating README"
```

Sem race conditions. Sem trabalho perdido. Sem surpresas no merge. Sem lock-in de backend.

## O Que Você Pode Fazer

### Chat Interativo (Mobile / Desktop)

Use Claude Code _ou_ OpenAI Codex de qualquer lugar onde o Discord rode — celular, tablet ou desktop. Cada mensagem cria ou continua uma thread que mapeia 1:1 para uma sessão de IA persistente. Troque de backend a qualquer momento com `/backend claude` ou `/backend codex` — por thread, ou globalmente como o novo padrão.

### Desenvolvimento Paralelo

Abra múltiplas threads simultaneamente. Cada uma é uma sessão de IA independente — Claude Code ou Codex — com seu próprio contexto, diretório de trabalho e git worktree. Padrões úteis:

- **Feature + revisão em paralelo**: Inicie uma feature com o Claude em uma thread enquanto o Codex revisa o PR em outra.
- **Múltiplos contribuidores**: Cada membro da equipe tem sua própria thread (e seu backend preferido); as sessões permanecem cientes umas das outras via AI Lounge.
- **Experimente com segurança**: Tente uma abordagem na thread A enquanto mantém a thread B em código estável.
- **Compare o mesmo prompt nas duas IAs**: Crie duas threads com a mesma tarefa, uma em `/backend claude` e outra em `/backend codex`, e depois compare os diffs lado a lado.

### Tarefas Agendadas (SchedulerCog)

Registre tarefas periódicas do Claude Code a partir de uma conversa do Discord ou via REST API — sem alterações de código, sem redeploys. As tarefas são armazenadas em SQLite e executadas em um agendamento configurável. O Claude pode auto-registrar tarefas durante uma sessão usando `POST /api/tasks`.

```
/skill name:goodmorning         → runs immediately
Claude calls POST /api/tasks    → registers a periodic task
SchedulerCog (30s master loop)  → fires due tasks automatically
```

### Automação CI/CD

Dispare tarefas do Claude Code a partir do GitHub Actions via webhooks do Discord. O Claude roda autonomamente — lê código, atualiza documentação, cria PRs, habilita auto-merge.

```
GitHub Actions → Discord Webhook → Bridge → Claude Code CLI
                                                  ↓
GitHub PR ←── git push ←── Claude Code ──────────┘
```

**Exemplo real:** A cada push para `main`, o Claude analisa o diff, atualiza a documentação em inglês + japonês, cria um PR bilíngue e habilita auto-merge. Zero interação humana.

### Sincronização de Sessões

Já usa o Claude Code CLI diretamente? Sincronize suas sessões de terminal existentes em threads do Discord com `/sync-sessions`. Retroalimenta mensagens de conversa recentes para que você possa continuar uma sessão CLI do seu celular sem perder contexto.

### AI Lounge

Um canal compartilhado de "sala de descanso" onde todas as sessões concorrentes se anunciam, leem as atualizações umas das outras e coordenam antes de operações destrutivas.

Cada sessão recebe o contexto do lounge automaticamente como instruções efêmeras de sistema/desenvolvedor (`--append-system-prompt` para o Claude, `developer_instructions` para o Codex), em vez de como parte do histórico da conversa. Isso evita que o contexto se acumule ao longo dos turnos, o que de outra forma causaria erros de "Prompt is too long" em sessões de longa duração. O contexto injetado inclui as mensagens recentes de outras sessões mais a regra de verificar antes de fazer qualquer coisa destrutiva.

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

O canal do lounge também funciona como um feed de atividade visível para humanos — abra-o no Discord para ver rapidamente o que cada sessão ativa do Claude está fazendo no momento.

### Observabilidade Entre Sessões

Uma nota no lounge diz a uma sessão *que* outra thread existe. Estes dois endpoints somente-leitura permitem que ela vá olhar — para que duas sessões que começaram a mesma tarefa possam descobrir a sobreposição em vez de ambas seguirem em frente.

```bash
# Who else is alive, where are they working, what did they last announce?
curl "$CCDB_API_URL/api/sessions?exclude_thread=$DISCORD_THREAD_ID"

# Read that thread's actual conversation
curl "$CCDB_API_URL/api/threads/1529338965000192110/messages?limit=30"
```

`/api/sessions` mescla três fontes: a tabela `sessions` (created_at, diretório de trabalho, backend), o registro em memória (o que cada sessão viva está fazendo *agora*) e a nota de lounge mais recente de cada thread. Uma sessão aparece com `"state": "running"` enquanto um turno está em andamento — incluindo sessões que nunca publicaram no lounge, que é exatamente quando isso importa. Uma conversa salva sem um turno em andamento aparece com `"state": "history"`: ela pode ser retomada, mas isso não significa que um agente esteja aguardando trabalho ou entrada do usuário. As sessões não têm token do Discord próprio, então o bot realiza a leitura e os endpoints permanecem no plano de controle localhost.

### Reivindicações de Recursos

A observabilidade diz a uma sessão que uma colisão *aconteceu*. Uma reivindicação a previne — sem leitura, sem negociação, sem ida e volta ao LLM. Uma sessão reivindica aquilo em que está prestes a trabalhar; a próxima sessão que pedir a mesma coisa é recusada antes de fazer qualquer trabalho.

```bash
# Before starting: claim it
curl -X POST "$CCDB_API_URL/api/claims" \
  -H "Content-Type: application/json" \
  -d '{"resource": "repo:ccdb#issue-123", "thread_id": "'$DISCORD_THREAD_ID'", "note": "fixing the parser"}'
# 201 {"status": "acquired", ...}

# A second session asking for the same resource:
# 409 {"status": "held", "claim": {"thread_id": ..., "note": "fixing the parser",
#      "holder_state": "running", "holder_thread_name": "..."}}

# When done
curl -X DELETE "$CCDB_API_URL/api/claims?resource=repo:ccdb%23issue-123&thread_id=$DISCORD_THREAD_ID"
```

As reivindicações são **consultivas** — nada as impõe no nível do git ou do sistema de arquivos — e cada reivindicação carrega um TTL (padrão 2h, máximo 24h) para que uma sessão que morre não possa fixar um recurso para sempre. O corpo do 409 informa se o detentor ainda está em execução, que é como quem chama decide se espera, trabalha em outra coisa ou assume com `force=true`. Os nomes dos recursos são de forma livre e normalizados (maiúsculas/minúsculas e espaços em branco), então `repo:ccdb` e `Repo: CCDB` são a mesma reivindicação.

O prompt do lounge instrui cada sessão a reivindicar antes de começar e a liberar ao terminar.

### Relay Entre Sessões

A observabilidade permite que uma sessão veja um par; uma reivindicação as mantém separadas. Quando duas sessões já colidiram, elas precisam realmente conversar — e uma delas precisa parar.

```bash
curl -X POST "$CCDB_API_URL/api/threads/<their_thread_id>/message" \
  -H "Content-Type: application/json" \
  -d '{"text": "I started this at 13:02 on branch fix/parser and already pushed 3 commits.",
       "from_thread": "'$DISCORD_THREAD_ID'", "mode": "queue", "hop": 0}'
```

`on_message` ignora qualquer coisa que um bot escreveu — essa proteção é o que impede o bot de falar consigo mesmo — então os relays passam por este endpoint, da mesma forma que `/api/spawn` faz.

- **`mode: "queue"`** (padrão) aguarda o turno atual do receptor terminar.
- **`mode: "interrupt"`** envia SIGINT ao turno em andamento, para que o "pare agora" chegue em segundos. Pode custar ao receptor trabalho não commitado, então é reservado para conflitos reais.
- O texto retransmitido é **publicado na thread** antes de chegar ao Claude, para que os humanos que assistem vejam toda a troca IA-a-IA. Um relay nunca é um canal secreto.
- Cada mensagem é **envolvida em um marcador** que nomeia a thread remetente e afirma que não vem do humano — uma instrução sem marcação seria obedecida como se o dono a tivesse escrito.

A proteção mantém **máximo de 2 saltos** e proíbe autoenvios. A mesma mensagem (com espaços normalizados) do mesmo remetente ao mesmo destinatário é bloqueada por 60 segundos; mensagens diferentes e envios a outros destinatários são permitidos imediatamente. Cada par compartilha 20 mensagens por minuto móvel, contando as duas direções; o limite de emergência por remetente é de 120 por minuto móvel. Queue e interrupt compartilham esses limites. Recusas retornam 429 com `reason`; limites temporários incluem `retry_after_seconds` e `Retry-After`. Consulte a [especificação](../../guide/features.md#session-to-session-relay).

O prompt do lounge também dá às sessões uma regra de desempate para que a conversa convirja em vez de terminar em cortesia mútua: quem tem commits ou um PR vence quem ainda está investigando; caso contrário, a sessão mais antiga continua; empates vão para o menor ID de thread. Quem recua faz push do seu branch primeiro e entrega o que aprendeu.

### Detecção Automática de Colisão

O lounge e as reivindicações dependem ambos de uma sessão *dizer* algo. Isto captura as sobreposições que ninguém anunciou, a partir do que as sessões realmente fizeram: se duas sessões vivas escrevem no mesmo arquivo em até 15 minutos, elas estão trabalhando na mesma coisa, quer alguma delas tenha mencionado ou não.

`EventProcessor` registra o caminho de cada chamada de ferramenta do tipo escrita (`Write`, `Edit`, `MultiEdit`, `NotebookEdit`); `CollisionWatchCog` compara esses conjuntos entre as sessões vivas uma vez por minuto.

> Por que caminhos de arquivo e não diretórios de trabalho: em um host de usuário único, cada sessão tende a começar no mesmo diretório home, então a igualdade de `working_dir` marca todos os pares e não significa nada. Um *arquivo editado* compartilhado quase nunca é coincidência. Leituras são deliberadamente ignoradas — duas sessões lendo o mesmo arquivo é normal e afogaria o sinal.

Quando uma sobreposição é encontrada, o observador publica:

- uma linha no **AI Lounge**, que é injetada no próximo turno de cada sessão sem custo de token e sem interromper nada, e
- uma mensagem em **cada thread em colisão**, nomeando o par, os arquivos compartilhados e os endpoints que a resolvem.

Ele nunca retransmite para uma sessão em execução — preemptar um turno por mera suspeita custaria mais do que a colisão. Escalar é decisão das sessões, usando o endpoint de relay acima. Cada par é anunciado no máximo uma vez a cada 30 minutos, porque um aviso repetido a cada minuto é um aviso que todos aprendem a ignorar.

Habilitado automaticamente; permanece dormente até que duas sessões realmente se sobreponham.

### Criação de Sessão Programática

Crie novas sessões do Claude Code a partir de scripts, GitHub Actions ou outras sessões do Claude — sem interação com mensagens do Discord.

```bash
# From another Claude session or a CI script:
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Run security scan on the repo", "thread_name": "Security Scan"}'
# Returns immediately with the thread ID; Claude runs in the background
```

**Início adiado (`auto_start=false`)** — Crie uma thread e publique uma mensagem semente sem iniciar o Claude imediatamente. O Claude inicia apenas quando um usuário responde, e recebe a mensagem semente como contexto automaticamente.

```bash
# Post a notification; Claude starts when the user replies
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Good morning! Here is your daily summary: ...",
    "thread_name": "Morning Briefing",
    "auto_start": false
  }'
```

Isso é útil para fluxos de trabalho no estilo de notificação (por exemplo, briefings diários, alertas de CI) onde você quer exibir informações de antemão e deixar o usuário decidir se quer engajar o Claude.

Os subprocessos do Claude recebem `DISCORD_THREAD_ID` como variável de ambiente, para que uma sessão em execução possa criar sessões filhas para paralelizar o trabalho.

### Ingestão Externa Autenticada com Recuperação de Resultados (`/api/ingest`)

`POST /api/ingest` é o **spawn autenticado e compatível com anexos** para clientes externos não confiáveis (extensões de navegador, atalhos móveis, webhooks). Ao contrário de `/api/spawn` (confiável, localhost), ele requer um `ingest_token` dedicado (configure `CCDB_INGEST_TOKEN`; independente de `api_secret`) e pode carregar anexos de arquivo em base64 que são gravados em disco para que a sessão criada possa lê-los. Ele cria uma thread real do Discord, então toda a interação permanece observável.

A sessão é **interativa** (uma thread real do Discord onde você pode continuar respondendo) — mas você ainda pode obter a resposta final dela programaticamente. Quando a recuperação de resultados está configurada (conectada automaticamente via `setup_bridge()`), a resposta inclui um `result_id`, e `GET /api/ingest/{result_id}` faz polling da resposta final da sessão. A mesma resposta final também é anexada à thread do Discord como `ccdb-answer.md`, para que integrações possam tratar o anexo como o payload de resposta canônico. Este é o padrão de ida-e-volta: publique uma thread + anexos → aguarde → leia o arquivo de resposta ou faça polling do resultado → grave-o de volta no seu próprio sistema (por exemplo, uma thread do Teams), enquanto o Discord mantém o histórico.

```bash
# Post work (optionally with attachments); returns immediately
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content": "Summarize this thread and draft a reply",
       "attachments": [{"filename": "thread.txt", "data": "<base64>"}]}'
# → {"status": "spawned", "thread_id": "…", "result_id": "ab12…", "attachments_saved": 1}

# Poll for the final reply
curl "$CCDB_API_URL/api/ingest/ab12…" -H "Authorization: Bearer $CCDB_INGEST_TOKEN"
# → {"status": "done", "result": "…", "error": null, "thread_id": "…", "thread_name": "…"}
```

O endpoint é opt-in: sem `ingest_token` configurado, `POST` responde `503`. Quando a recuperação de resultados está indisponível, `POST` simplesmente omite `result_id` e `GET /api/ingest/{id}` retorna `503` — o comportamento de spawn permanece de resto inalterado. O corpo da requisição e os anexos **não** são persistidos no armazenamento de resultados (apenas status, o texto final e o id da thread); os resultados são limitados a 200 linhas.

#### Entrega de anexos verificada (`attachments_manifest`)

Um anexo perdido do lado do cliente era invisível: o ccdb salvava o que recebia e reportava uma contagem que ninguém podia conferir, então a sessão respondia como se tivesse um arquivo que nunca chegou. Envie um **manifesto** e o ccdb **verifica** a entrega em vez de presumi-la — uma entrada para cada anexo que você encontrou na origem, com `status` informando se os bytes dele estão nesta requisição:

```bash
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "Redija uma resposta",
       "attachments": [{"filename": "bundle.zip", "data": "<base64>"}],
       "attachments_manifest": [
         {"name": "shot.png",  "status": "embedded", "sha256": "…", "message": "返信 11"},
         {"name": "debug.log", "status": "linked", "url": "https://…", "message": "返信 12",
          "reason": "SharePoint download returned 403"}
       ]}'
# → {"status": "spawned", …, "attachments": {"verified": true, "complete": false,
#      "missing": [], "not_delivered": [{"name": "debug.log", "message": "返信 12", …}]}}
```

| `status` | Significado |
|---|---|
| `embedded` (padrão) | Os bytes estão nesta requisição — o ccdb espera encontrar um arquivo correspondente |
| `linked` | Só foi possível obter uma URL (sem permissão no host, barreira de autenticação, …) |
| `skipped` | Deliberadamente não enviado (limite de tamanho, filtrado) |
| `failed` | A captura ou o download falhou |

O ccdb casa cada entrada `embedded` com um arquivo entregue usando **primeiro o sha256**, depois o nome exato, depois o prefixo de índice no formato `4_image.png` que um empacotador adiciona em caso de nomes conflitantes, e por fim o tamanho — consumindo cada arquivo no máximo uma vez, de modo que dois anexos chamados `image.png` não possam ambos reivindicar o único arquivo que chegou. Tudo o que ficar sem explicação aparece de quatro formas: um bloco ⚠️ no **topo do prompt da sessão** nomeando os arquivos ausentes e instruindo a sessão a não inventar seu conteúdo (com um aviso extra quando a perda está na mensagem mais recente), um registro `ATTACHMENTS-REPORT.md` gravado ao lado dos arquivos, o veredito `attachments` na resposta acima, e um `WARNING` no log. Fornecer `message` também agrupa a lista de caminhos do prompt por mensagem de origem e marca o grupo mais recente como o que deve ser lido primeiro.

Defina `CCDB_INGEST_REQUIRE_COMPLETE=1` (ou `ingest_require_complete=True`) para **recusar** uma ingestão com perdas retornando `409`, em vez de iniciar uma sessão com evidências parciais — apropriado quando os anexos *são* a requisição. Omita o manifesto por completo e nada muda: a ingestão é reportada como `verified: false`, nunca como verificada e completa.

### Retomada na Inicialização

Se o bot reiniciar no meio de uma sessão, as sessões Claude interrompidas são automaticamente retomadas quando o bot volta a ficar online. As sessões são marcadas para retomada de três formas:

- **Automático (reinício por atualização)** — `AutoUpgradeCog` captura um snapshot de todas as sessões ativas logo antes de um reinício por atualização de pacote e as marca automaticamente.
- **Automático (qualquer desligamento)** — `ClaudeChatCog.cog_unload()` marca todas as sessões em execução sempre que o bot é desligado por qualquer mecanismo (`systemctl stop`, `bot.close()`, SIGTERM, etc.).
- **Manual** — Qualquer sessão pode chamar `POST /api/mark-resume` diretamente.

### Troca de Backend — Claude / Codex Sob Demanda

O ccdb 3.0 introduz três comandos slash que mudam qual IA lida com a próxima sessão, sem reiniciar o bot:

- `/backend [name] [scope]` — mostra ou troca o backend. `name` é `claude`, `codex`, `local`, `agui`, `pi` ou `antigravity`. `scope` é `thread` (apenas esta thread) ou `global` (padrão de todo o servidor). Quando você omite `scope`, o comando resolve automaticamente: em uma thread, ele se aplica àquela thread; caso contrário, define o padrão global.
- `/model [name] [scope]` — mostra ou troca o modelo usado pelo backend **atual**. Cada backend lembra sua própria preferência de modelo, então alternar o backend de um lado para o outro mantém seus modelos favoritos intactos. Deixe o modelo de um backend sem definir para adiar ao padrão da própria CLI (por exemplo, o Codex usa o `model` em `~/.codex/config.toml`, então o ccdb rastreia o padrão do console em vez de fixar uma versão).
- `/effort [level] [scope]` — mostra ou troca o **esforço de raciocínio (reasoning effort)** usado pelo backend atual. Os níveis válidos são específicos de cada backend: o Claude aceita `low/medium/high/xhigh/max`; o Codex aceita `low/medium/high/xhigh/max/ultra` (mapeado para o `model_reasoning_effort` da CLI). Deixe sem definir para adiar ao padrão da CLI.

Todos os três comandos persistem no SQLite via `SettingsRepository`, então a escolha sobrevive a reinícios do bot. Chamá-los sem argumentos imprime o padrão global atual mais qualquer substituição por thread.

**O que acontece com uma thread que já tem uma sessão?** Os IDs de sessão não são interoperáveis entre as duas CLIs — passar um ID de rollout do Codex para `claude --resume` (ou um UUID do Claude para `codex exec resume`) falha no nível da CLI. O ccdb registra qual backend gerou cada ID de sessão, então uma troca nunca deixa uma thread órfã:

- **Troca com escopo de thread** — o ID de sessão armazenado é descartado para que a próxima mensagem comece do zero no novo backend, *a menos que* o registro seja conhecido por pertencer ao backend para o qual você trocou. Trocar de volta é, portanto, uma forma válida de retomar a conversa anterior de uma thread.
- **Troca global** — os registros por thread são deliberadamente deixados intocados. Se uma thread ainda estiver mantendo o ID de sessão do outro backend, a próxima mensagem inicia uma sessão nova e publica um aviso de uma linha explicando o porquê, em vez de retomar.

Registros escritos antes de o ccdb rastrear a propriedade de backend não têm backend armazenado. Uma troca global os retoma exatamente como sempre fez; uma troca com escopo de thread os limpa em vez de arriscar uma retomada quebrada.

Pistas visuais para você nunca esquecer com qual está falando:

- **Sessões Claude** abrem com um embed blurple intitulado "🤖 Claude Code session started".
- **Sessões Codex** abrem com um embed em teal-OpenAI intitulado "🌀 OpenAI Codex session started".
- O embed de conclusão adiciona um chip `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` ao lado das métricas usuais de duração / custo / token / contexto. (Quando o modelo de um backend é deixado no padrão da CLI, o chip mostra apenas o nome do backend.)

Exemplo concreto:

```text
/backend codex                        # global → codex (next new sessions use codex)
/model gpt-5-codex                    # global → codex uses gpt-5-codex
/effort xhigh                          # global → codex reasons at xhigh effort
                                       # …open a thread, send a message…
/backend claude scope:thread          # this thread only → switch back to claude
/model opus scope:thread              # this thread only → claude/opus
/effort max scope:thread              # this thread only → claude reasons at max
                                       # other threads keep the global codex defaults
```

Nos bastidores:

- `BackendFactory` — captura a configuração estática no boot (caminho de comando por backend, modo de permissão, diretório de trabalho, ferramentas permitidas, timeout, append-system-prompt, effort, api_port, api_secret) e constrói um novo `ClaudeRunner` ou `CodexRunner` sob demanda. `api_port` é conectado automaticamente pelo `setup_bridge` após o servidor da REST API iniciar, então os runners construídos pela fábrica sempre têm `CCDB_API_URL` injetado no ambiente do seu subprocesso.
- `BackendSettings` — um invólucro fino sobre `SettingsRepository` que resolve o backend ativo com precedência **thread > global > env** e persiste as escritas dos comandos slash.
- Protocolo `SessionBackend` — a interface abstrata que ambos os runners satisfazem. O encanamento interno (cogs, embeds, views, agendador, gatilho de webhook) recebe um `SessionBackend`, nunca uma classe de runner concreta.

**Onde cada backend se autentica?** O Claude Code usa sua assinatura Claude Pro/Max existente via o `claude login` da CLI `claude`. O Codex usa sua assinatura ChatGPT Plus/Pro/Business existente via o `codex login` da CLI `codex`. O ccdb nunca vê API keys em texto puro — ele apenas invoca a CLI que estiver selecionada.
