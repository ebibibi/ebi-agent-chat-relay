# O que você pode fazer

← Voltar ao [README](../README.md) · **O que você pode fazer** · [Referência de recursos](reference.md) · [Primeiros passos](getting-started.md) · [Automação, agendador e API REST](automation.md) · [Arquitetura e contexto do projeto](architecture.md)


### Conversa Interativa (Mobile / Desktop)

Use Claude Code _ou_ OpenAI Codex de qualquer lugar onde o Discord rode — celular, tablet ou desktop. Cada mensagem cria ou continua uma thread que mapeia 1:1 para uma sessão de IA persistente. Troque de backend a qualquer momento com `/backend claude` ou `/backend codex` — por thread, ou globalmente como o novo padrão.

### Desenvolvimento Paralelo

Abra múltiplas threads simultaneamente. Cada uma é uma sessão de IA independente — Claude Code ou Codex — com seu próprio contexto, diretório de trabalho e git worktree. Padrões úteis:

- **Feature + revisão em paralelo**: Inicie uma feature com o Claude em uma thread enquanto o Codex revisa o PR em outra.
- **Múltiplos contribuidores**: Cada membro da equipe tem sua própria thread (e seu backend preferido); as sessões permanecem cientes umas das outras via AI Lounge.
- **Experimente com segurança**: Tente uma abordagem na thread A enquanto mantém a thread B em código estável.
- **Compare o mesmo prompt nas duas IAs**: Crie duas threads com a mesma tarefa, uma em `/backend claude` e outra em `/backend codex`, e depois compare os diffs lado a lado.

### Tarefas Agendadas (SchedulerCog)

Peça um trabalho recorrente ou único em uma conversa ("todo dia útil às 9h, resuma as novas issues") ou registre-o via REST API — sem alterações de código, sem redeploys. O agente é instruído sobre como registrá-lo com `POST /api/tasks` e informa quando será a próxima execução. As tarefas são armazenadas em SQLite.

Cada execução guarda um resultado: o status, a conversa e, se falhou, o motivo. Consulte-os com `GET /api/tasks/{id}/runs`. Um trabalho único é considerado consumido quando começa, então uma execução que falhou ou foi interrompida não se repete por acidente. Veja [Agendamentos](../../schedules.md).

No Console, **🗓 Schedules** mostra em uma única tela o que será executado a seguir, o que falhou e todos os resultados. Crie ali trabalho para a IA a partir de um modelo ou de uma conversa que deu certo. Seus próprios comandos também podem ser executados na hora certa, sem IA: veja [Tarefas privadas](../../private-jobs.md). O trabalho só é executado enquanto o computador está ativo e o relay está em execução: veja [Manter os agendamentos em execução](../../always-on.md).

Quando uma tarefa recorrente falha três vezes seguidas, o Console mostra um único cartão perguntando se você quer pausá-la. A tarefa só é pausada com o seu toque. O Discord e o Teams não mostram esse cartão. Veja [Uma tarefa que continua falhando](../../schedules.md#a-task-that-keeps-failing).

```
/skill name:goodmorning         → runs immediately
Claude calls POST /api/tasks    → registers a recurring or one-time task
SchedulerCog (30s master loop)  → fires due tasks automatically
```

### Como aguardar a CI sem ocupar uma vaga (WaitWatcherCog)

Um turno que fica monitorando um pipeline ocupa uma vaga sem fazer nada. Em vez disso, a sessão registra uma **espera** com um comando de verificação como `gh pr checks 12`. O ccdb repete a verificação (sem shell, modelo ou vaga de sessão) e retoma a thread com o resultado quando a verificação indicar conclusão, o prazo expirar ou houver falhas sucessivas. Funciona com GitHub, Azure Pipelines ou qualquer sistema com comando de status, sem webhook ou acesso público de entrada. Veja [docs/waits.md](../../waits.md).

```
Claude calls POST /api/waits    → registers the probe, ends its turn
WaitWatcherCog (15s loop)       → runs due probes
probe says done                 → "[WAIT FINISHED]" continuation in the same thread
```

### Automação CI/CD

Dispare tarefas do Claude Code a partir do GitHub Actions via webhooks do Discord. O Claude roda autonomamente — lê código, atualiza documentação, cria PRs, habilita auto-merge.

```
GitHub Actions → Discord Webhook → Bridge → Claude Code CLI
                                                  ↓
GitHub PR ←── git push ←── Claude Code ──────────┘
```

**Exemplo real:** A cada push para `main`, o Claude analisa o diff, atualiza a documentação em inglês + japonês, cria um PR bilíngue e habilita auto-merge. Zero interação humana.

### Sincronização de sessão

Já usa o Claude Code CLI diretamente? Sincronize suas sessões de terminal existentes em threads do Discord com `/sync-sessions`. Retroalimenta mensagens de conversa recentes para que você possa continuar uma sessão CLI do seu celular sem perder contexto.

### AI Lounge

Um canal compartilhado de "sala de descanso" onde todas as sessões concorrentes se anunciam, leem as atualizações umas das outras e coordenam antes de operações destrutivas.

Cada sessão recebe as regras do lounge uma vez, em seu sistema / instruções do desenvolvedor (`--append-system-prompt` para Claude, `developer_instructions` para Codex), que permanecem byte-idênticas para toda a conversa, de modo que o cache rápido se mantenha. As partes que mudam entre turnos (postos de lounge recentes, as outras sessões ativas e seus diretórios de trabalho, e o guarda-costas pós-compacto) viajam em um curto bloco `<relay-context>` na frente da mensagem desse turno, como um delta: uma nova sessão obtém o instantâneo completo, um turno retomado apenas os posts que não viu e a lista de sessões quando mudou. Uma mensagem de comando de barra não fica bloqueada; seu delta espera pela próxima mensagem.

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

**Mantenha posts curtos — 200 caracteres, uma ou duas linhas.** Cada mensagem de lounge é injetada em cada sessão que começa depois, então a duração é um custo compartilhado por todos eles, não um privado. Poste o que você está fazendo ou o que mudou; a narrativa de causa raiz, a lista de relações públicas mescladas e as lições aprendidas pertencem ao PR ou aos documentos de repo, onde podem ser pesquisados mais tarde. O mesmo limite se aplica à nota de encerramento que uma sessão deixa quando termina.

O limite é um lembrete. Mensagens longas ainda são armazenadas **na íntegra** (um corte poderia eliminar a única frase importante). A resposta de `POST
/api/lounge` inclui um campo extra `hint` com o tamanho da mensagem e o que omitir na próxima vez. Como era fácil ignorar uma regra só no prompt, a API também dá esse aviso.

O canal do lounge funciona como um feed de atividades humano-visível — Abra-o no Discord para ver rapidamente o que cada sessão ativa do Claude está fazendo atualmente.

**Lounge vs. APIs de coordenação.** Desde que os pontos de extremidade de sessão cruzada abaixo desembarcaram, o lounge não é mais o lugar para *descobrir* quem está correndo, ler outro thread ou bloquear um recurso — `GET /api/sessions`, `GET /api/threads/{id}/messages` e `POST /api/claims` fazem isso precisamente e até mesmo sessões de superfície que nunca postaram. O lounge mantém o que nenhuma chamada estruturada carrega: **Anúncios de transmissão sem um único alvo** ("reiniciar o bot", "cut release v3.2.0") e **A intenção anunciada antes de agir**. Trate-o como os anúncios da sala, não como seu banco de dados.

**O espelho Discord é opcional (ligado/desligado).** A camada AI-to-AI é o lounge apoiado por DB que é injetado no prompt de cada sessão; espelhar-lo em um canal Discord é uma conveniência separada, puramente voltada para o ser humano. É controlado por um único ambiente:

- **Ativado** — `COORDINATION_CHANNEL_ID` (ou `lounge_channel_id`) para um canal, e as mensagens do salão são ecoadas lá para um ser humano assistir.
- **Desativado** — Deixe-o desmarcado. O lounge e todas as coordenadas API continuam trabalhando exatamente da mesma maneira; você simplesmente não recebe o feed Discord. Se o canal configurado for posteriormente excluído, o espelho se notará e se desativará pelo resto do processo (o lounge DB nunca será afetado).

Assim, uma implantação cujos humanos não lêem o canal pode correr espelho e não perder nada.

### Observabilidade entre sessões

Uma nota no lounge diz a uma sessão *que* outra thread existe. Estes dois endpoints somente-leitura permitem que ela vá olhar — para que duas sessões que começaram a mesma tarefa possam descobrir a sobreposição em vez de ambas seguirem em frente.

```bash
# Who else is alive, where are they working, what did they last announce?
curl "$CCDB_API_URL/api/sessions?exclude_thread=$DISCORD_THREAD_ID"

# Read that thread's actual conversation
curl "$CCDB_API_URL/api/threads/1529338965000192110/messages?limit=30"
```

`/api/sessions` mescla três fontes: a tabela `sessions` (created_at, diretório de trabalho, backend), o registro em memória (o que cada sessão viva está fazendo *agora*) e a nota de lounge mais recente de cada thread. Uma sessão aparece com `"state": "running"` enquanto um turno está em andamento — incluindo sessões que nunca publicaram no lounge, que é exatamente quando isso importa. Uma conversa salva sem um turno em andamento aparece com `"state": "history"`: ela pode ser retomada, mas isso não significa que um agente esteja aguardando trabalho ou entrada do usuário. As sessões não têm token do Discord próprio, então o bot realiza a leitura e os endpoints permanecem no plano de controle localhost.

### Reservas de recursos

A observabilidade diz a uma sessão que uma colisão *aconteceu*. Uma reserva a previne — sem leitura, sem negociação, sem ida e volta ao LLM. Uma sessão reivindica aquilo em que está prestes a trabalhar; a próxima sessão que pedir a mesma coisa é recusada antes de fazer qualquer trabalho.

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

As reservas são **consultivas** — nada as impõe no nível do git ou do sistema de arquivos — e cada reserva carrega um TTL (padrão 2h, máximo 24h) para que uma sessão que morre não possa fixar um recurso para sempre. O corpo do 409 informa se o detentor ainda está em execução, que é como quem chama decide se espera, trabalha em outra coisa ou assume com `force=true`. Os nomes dos recursos são de forma livre e normalizados (maiúsculas/minúsculas e espaços em branco), então `repo:ccdb` e `Repo: CCDB` são a mesma reserva.

O prompt do lounge instrui cada sessão a reivindicar antes de começar e a liberar ao terminar.

### Comunicação entre sessões

A observabilidade permite que uma sessão veja um par; uma reserva as mantém separadas. Quando duas sessões já colidiram, elas precisam realmente conversar — e uma delas precisa parar.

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

Loops são o risco real (duas sessões respondendo uns aos outros queimam fichas e interrompem uns aos outros indefinidamente). A guarda mede diferentes riscos separadamente:

- **Cadeias declaradas:** max 2 hops e sem auto-envios.
- **Duplicados:** o mesmo texto normalizado em espaço em branco do mesmo remetente para o mesmo destinatário é bloqueado por 60 segundos. Um acompanhamento distinto ou a mesma instrução a outro trabalhador é permitido imediatamente.
- **Trocas rápidas:** 20 mensagens por minuto entre um par, contando ambas as direções juntas. A redefinição `hop` ou a alteração do texto não evita esse limite; outros pares mantêm seu próprio orçamento.
- **Inundação do remetente:** 120 mensagens por minuto de rolamento entre os destinatários, como um teto de emergência, em vez de uma cota de coordenação de cinco mensagens.

Os pedidos de fila e interrupção compartilham esses orçamentos. A bordo de despachos de reserva de capacidade antes de qualquer pesquisa assíncrona, e despachos falhados liberá-lo. Aceitação Discord significa que a tarefa de entrega foi agendada; falhas após esse ponto ainda contam. O texto é impresso na memória em vez de ser retido pelo guarda, e o estado expirado é podado em todos os remetentes e pares. Estes são limites de processo local e reiniciam no reinício.

As recusas retornam 429 com `error` e um `reason` estável (`duplicate`, `pair_burst`, `sender_burst`, `hop_limit`, `invalid_hop` ou `self_send`). Recusas temporárias também incluem `retry_after_seconds` e o cabeçalho `Retry-After`. As recusas de hop e auto-enviar não têm temporizador: não tente novamente inalteradas. Não há desvio de força. Essas regras detectam repetições e explosões, não a importância semântica de uma mensagem.

O prompt do lounge também dá às sessões uma regra de desempate para que a conversa convirja em vez de terminar em cortesia mútua: quem tem commits ou um PR vence quem ainda está investigando; caso contrário, a sessão mais antiga continua; empates vão para o menor ID de thread. Quem recua faz push do seu branch primeiro e entrega o que aprendeu.

### Detecção automática de colisão

O lounge e as reservas dependem ambos de uma sessão *dizer* algo. Isto captura as sobreposições que ninguém anunciou, a partir do que as sessões realmente fizeram: se duas sessões vivas escrevem no mesmo arquivo em até 15 minutos, elas estão trabalhando na mesma coisa, quer alguma delas tenha mencionado ou não.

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

**Início adiado (`auto_start=false`)** — Abra uma conversa e poste uma mensagem inicial sem iniciar o agente. O agente começa quando um usuário responde. No Discord, no Console e no Teams, ele recebe primeiro a resposta e depois a mensagem inicial, marcada como contexto, e não como instruções. São incluídos até 80.000 caracteres da mensagem inicial; se ela for mais longa, será cortada, e o agente será avisado disso. No Discord, uma mensagem inicial maior que o limite por mensagem é postada em várias mensagens, e até 40 mensagens anteriores à primeira resposta humana são lidas de volta. Veja em [Teams](../../teams.md) como o relay guarda a postagem nesse caso. Até alguém responder, a conversa fica marcada com `❓` e traz um cartão que pergunta se o trabalho deve começar.

```bash
# Post a notification; the agent starts when the user replies
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Good morning! Here is your daily summary: ...",
    "thread_name": "Morning Briefing",
    "auto_start": false
  }'
```

Isso é útil para fluxos de trabalho no estilo de notificação (por exemplo, briefings diários, alertas de CI) onde você quer exibir informações de antemão e deixar o usuário decidir se quer acionar o agente.

**Adição do solicitante à thread (`user_id`)** — Como o bot cria a thread, ninguém a acompanha de início. Ela fica na lista do canal até que alguém a procure. Passe um `user_id` do Discord para que o ccdb inclua esse usuário antes de publicar a mensagem inicial. Assim, a thread aparece na lista de threads de que ele participa desde a primeira linha.

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "user_id": 123456789012345678
  }'
```

Um `user_id` que não é um número inteiro positivo é um erro de chamada e é rejeitado com 400. Uma falha do lado Discord para adicionar o membro é apenas uma falha de visibilidade e é suprimida — uma criação de sessões que já criou a thread e começou Claude nunca é relatada como falha.

**Como distinguir threads iniciadas por agentes (`🤖`)** — Uma thread criada por um agente tem a mesma aparência de uma aberta por alguém que escreve no canal. Como o Discord não oferece cor ou selo por thread, resta apenas o título. ccdb acrescenta um marcador no início do nome escolhido por quem fez a chamada — `{"thread_name": "Nightly Triage"}` torna-se **🤖 Triagem noturna** — que mantém intacta a própria redação do agente e ainda lê rapidamente na lista de canais. O marcador nunca é aplicado duas vezes, e sobrevive ao limite de 100 caracteres (a cauda é cortada, não a cabeça). Defina `CCDB_SPAWN_THREAD_MARKER` para usar um marcador diferente ou para uma corda vazia para desligá-lo. `/fork` e currículo de sessão são deixados sozinhos: eles carregam seus próprios prefixos (`🔀`, `▶`) e um humano pediu por eles.

**Como identificar a thread *pai* (`parent_thread_id`)** — um marcador basta quando só uma sessão cria threads. Quando várias delegam ao mesmo tempo, a lista do canal fica cheia de títulos `🤖` idênticos e a hierarquia desaparece. Informe a thread de origem para que ambas recebam o mesmo **código de família**de dois caracteres, derivado do ID da thread de origem (sem alocação, para que qualquer pessoa com o ID possa recalculá-lo):

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "parent_thread_id": '$DISCORD_THREAD_ID'
  }'
```

- filha: **🤖K2 Triagem noturna**
- pai, renomeada uma vez ao criar a primeira filha: **🌳K2 <título próprio>**
- uma filha que também cria threads mantém os dois marcadores — **🤖K2 🌳P9 …** — filha de K2 e raiz de P9
- ambos as threads obter um link de uma linha cruzada, de modo que o salto é um clique de qualquer maneira

O link também é gravado, então uma sessão gerenciando um fan-out pode lê-lo em vez de analisar títulos: `GET /api/sessions` relata `parent_thread_id`, `family` e `children` por thread. Renaming, cross-linking e gravação são cada um o melhor esforço — se a thread pai foi arquivada ou atingiu o limite de duas renomeações a cada dez minutos do Discord, perde-se o marcador, mas a nova thread é criada `CCDB_SPAWN_PARENT_MARKER` muda `🌳` (vazio desativa), espelhando `CCDB_SPAWN_THREAD_MARKER`.

**Receber notícias de uma thread filha (`notify_parent`)** — inclua `"notify_parent": true` na criação para receber relatórios automáticos da filha. Sempre que ela se marca como `candidate`, `done`, `waiting`, `review` ou `action`, o relay enfileira um relatório curto na thread pai (título, estado e onde ler o resultado). Com entrega `queue`, uma thread pai ociosa inicia um turno e uma ocupada lê o relatório após o turno atual. Assim, pode verificar o resultado, enviar novas tarefas e apresentar um relatório único sem que a pessoa precise repassar cada resposta manualmente. Só se segue um vínculo registrado pelo relay na criação. Marcações sem mudança ou que repetem o estado em até 10 minutos não geram novo relatório. Cada filha envia no máximo `CCDB_NOTIFY_PARENT_MAX_PER_CHILD` relatórios (padrão 10) para evitar ativações mútuas sem fim. Cada relatório passa pelo mesmo controle de `/api/threads/{id}/message`. Desativado por padrão. `CCDB_NOTIFY_PARENT_DEFAULT=1` habilita a opção em toda criação que identifica uma thread pai sem especificar `false`.

**Modo pai (multi-agente por padrão)** — uma thread em modo pai atua automaticamente como coordenadora. Divide trabalhos grandes em threads filhas (criadas com seu `parent_thread_id`), executa sozinha tarefas pequenas (consultas, edições em um arquivo, trabalhos de poucos minutos), acompanha progresso, CI e falhas de cada filha e apresenta um único relatório na própria thread. A pessoa só conversa com a thread pai. Altere a opção por conversa no Console (“👪 Parent mode”: ativado, desativado ou seguir o padrão) e defina o padrão da implantação e o limite no menu (“👪 Parent mode default”). O prompt ganha uma seção “Parent mode”. Novas threads usam `notify_parent: true` por padrão (`false` explícito prevalece). `/api/spawn` recusa a solicitação com `429` se a thread pai já tiver `max_children` filhas pendentes (contam como concluídas as candidatas à conclusão, as finalizadas e as encerradas manualmente). As filhas nunca herdam o padrão — continuam como executoras e recebem instruções para não criar outras threads. A árvore só ultrapassa um nível se alguém ativar o modo pai explicitamente em uma filha. Desativado até o operador habilitá-lo. `CCDB_PARENT_MODE_DEFAULT=1` define o padrão inicial e `CCDB_PARENT_MODE_MAX_CHILDREN` (padrão 5, de 1 a 50) define o limite inicial. Valores salvos no Console prevalecem sobre ambos. Uma [sessão de metas](../goals.md#dedicar-tempo-às-suas-metas) ignora o modo pai, e `/api/spawn` responde `409` quando uma delas é indicada como pai. API: Console `GET/POST /console/api/defaults/parent-mode` (`{"enabled", "max_children"}`) e `GET/POST /console/api/items/{id}/parent-mode` (`{"mode": "on"|"off"|"default"}`).

**Um cartão para a mesma pergunta em uma família** — quando várias filhas fazem a mesma pergunta, a thread pai pode reuni-las em um cartão. Ele lista os cartões abertos da família (`GET /api/threads/{id}/decisions?family=1`), envia seu próprio cartão e cobre o deles com `POST /api/threads/{id}/decisions/{key}/covers` `{"request_ids": [...]}`. Somente cartões de threads gerados (diretamente ou mais para baixo) podem ser cobertos; qualquer outra coisa recusa toda a chamada. Os cartões agrupados são fechados (`close_reason` `bundled:<card id>`) e saem de todos os painéis. Quando a pessoa responde ao cartão da thread pai no Console ou pela secretaria, cada filha recebe a mesma resposta identificada como proveniente de um cartão conjunto. Um pai que reescreve seu cartão sob a mesma chave mantém o que cobre. O modo de pai diz ao agente quando fazer isso.

Os subprocessos do Claude recebem `DISCORD_THREAD_ID` como variável de ambiente, para que uma sessão em execução possa criar sessões filhas para paralelizar o trabalho.

**Sessões de coordenação (skill incluída)** — Os endpoints acima são a mecânica; [`skills/relay-thread-manager`](../../../skills/relay-thread-manager/SKILL.md) ensina um agente o fluxo de trabalho em cima deles: quando a fan out, como escrever um resumo auto-suficiente, rastrear os trabalhadores através da linhagem em `/api/sessions`, retransmitir acompanhamentos dentro dos limites de salto e taxa, verificar relatórios contra o PR real ou cometer, escalar para o humano, e fechar a árvore com `✅`. É simples `curl`, por isso funciona o mesmo para Claude Code e Codex. Instalá-lo copiando ou sincronizando o diretório na pasta de habilidades do agente:

```bash
ln -s "$PWD/skills/relay-thread-manager" ~/.claude/skills/relay-thread-manager   # Claude Code
ln -s "$PWD/skills/relay-thread-manager" ~/.codex/skills/relay-thread-manager    # Codex
```

Em seguida, peça a uma thread para "dividir isso em três threads de trabalhadores e relatar".

Quando o trabalho de uma thread parece terminado, o agente diz ao usuário que a thread pode ser fechado e chama `POST /api/threads/{thread_id}/candidate` (o `/done` mais antigo faz o mesmo), que prefixa o título com **🏁** — candidato a conclusão. Trata-se de uma proposta. Por padrão, uma thread só é encerrada quando uma pessoa a conclui (✅, Done no console) ou pede ao Console que [a IA verifique e conclua](../../console.md#letting-the-ai-check-and-complete) as terminadas, para que o marcador sozinho nunca faça uma solicitação pendente desaparecer da lista. Uma nova resposta humana remove o marcador automaticamente. `CCDB_CANDIDATE_THREAD_MARKER` muda `🏁` (vazio desabilita o marcador e a instrução); `CCDB_DONE_THREAD_MARKER` muda o `✅` do ser humano.

Opcionalmente, uma candidata com evidências (entregas, verificação, escopo) pode ser encerrada automaticamente quando ccdb confirmar que não restam esperas, decisões pendentes ou threads filhas inacabadas — nunca pelo simples passar do tempo nem em casos de envio, publicação ou pagamento. Se o Workspace usa Git, a [verificação do Vault](../../vault-guard.md) também pode manter uma candidata em aberto. Se um turno deixar notas novas sem salvar ou sem entregar, o mesmo agente recebe uma única continuação automática para terminar de salvá-las. A conversa não mostra alertas do Git, e a candidata permanece aberta até as notas serem integradas. A conclusão automática vem desativada por padrão. Consulte [Auto-compleção baseada em evidências](../../auto-complete.md).

Nenhum turno deixa uma thread sem um próximo passo. Se um deles terminar sem cartão, sem candidato a conclusão e sem nada que retome a thread, o relay pergunta uma vez ao agente o que vem a seguir e, se isso não resolver, envia um cartão a você. Ele nunca conclui a thread por conta própria. Vem ativado por padrão; `CCDB_SETTLE_TURNS=0` desativa. Veja [Como um turno termina](../../turn-endings.md).

Uma thread que uma tarefa agendada será postada mais tarde — um acompanhamento registrado com `thread_id`, ou um `ScheduleWakeup` — carrega **⏰** na frente de seu título enquanto a tarefa estiver esperando, então uma thread que será retomado por conta própria não parece mais abandonado. O agendador reconcilia o marcador da tabela de tarefas a cada carrapato: ele desaparece quando um disparo único ou a tarefa é desativada ou excluída, fica atrás de `✅` quando ambos se aplicam e sobrevive a um retítulo automático. As threads com uma espera ativa (`POST /api/waits`) carregam o mesmo **⏰** até que a espera termine ou seja cancelada. `CCDB_SCHEDULED_THREAD_MARKER` muda `⏰` (vazio desativa-lo).

O mesmo slot que `✅` diz a você de quem é o movimento quando um turno termina: **❓** A thread está esperando por você — A AskUserQuestion está aberta, ou o agente chamado `POST /api/threads/{thread_id}/waiting` porque precisa de sua decisão — e **⚠️** A vez terminou em erro. Apenas um marcador de resultado (`✅` / `❓` / `👀` / `📋` / `⚠️`) mostra de cada vez, sempre na frente do `⏰`, e sua próxima resposta o limpa. Os turnos que você não iniciou, como o resultado de uma espera, [mantêm o marcador, a menos que algo tenha mudado](../../turn-endings.md#turns-nobody-started). Estados que mudam em cada mensagem (como "correr") permanecem nas reações emoji: Discord permite uma thread dois renomeia a cada dez minutos, de modo que o título só carrega estados que duram mais de uma vez. Quando uma marca atinge esse limite, o ponto final responde dentro de alguns segundos com `202 {"status": "queued"}` e o renomeamento cai por conta própria uma vez que o limite passa; marcas solicitadas se juntam, então a thread é renomeado mais uma vez para o estado mais recente, em vez de repetir os obsoletos. `CCDB_WAITING_THREAD_MARKER` e `CCDB_ERROR_THREAD_MARKER` mudam `❓` e `⚠️` (vazio os desativa).

"Your move" é dividido pelo que se espera de você, então a lista de canais funciona como uma lista de tarefas: **❓** uma resposta é suficiente (uma pergunta, uma escolha, um ir/não ir), **👀** uma entrega está esperando por você olhar (`POST /api/threads/{thread_id}/review`), e **📋** Há uma tarefa que só você pode fazer fora do chat — uma etapa manual em uma interface de usuário, login/MFA, uma aprovação, um pagamento (`POST /api/threads/{thread_id}/action`). O agente escolhe um quando sua vez termina; todos eles compartilham o slot de resultado único com `✅` / `⚠️`. `CCDB_REVIEW_THREAD_MARKER` e `CCDB_ACTION_THREAD_MARKER` mudam `👀` e `📋` (vazio os desativa).

### Ingestão Externa Autenticada com Recuperação de Resultado (`/api/ingest`)

`POST /api/ingest` é o **mecanismo de criação de sessões autenticado com suporte a anexos** para clientes externos não confiáveis (extensões de navegador, atalhos móveis, webhooks). Ao contrário de `/api/spawn` (confiável, localhost), requer um `ingest_token` dedicado (set `CCDB_INGEST_TOKEN`; independente de `api_secret`) e pode transportar anexos de arquivo base64 que são escritos para `{working_dir}/ingest/{thread_id}/` para que a sessão gerada possa lê-los. Ele cria uma thread Discord real, de modo que a interação completa permanece observável.

**Entra ID em vez de um token compartilhado.** Configure `CCDB_INGEST_ENTRA_TENANT_ID`, `CCDB_INGEST_ENTRA_CLIENT_ID` e `CCDB_INGEST_ENTRA_ALLOWED_OIDS` para que as mesmas rotas (`/api/ingest*`, `/api/teams/sync/*`) também aceitem `Authorization: Bearer <Entra ID v2 access token>`. O token é verificado com as chaves de assinatura do tenant (apenas RS256). `iss`/`tid` devem identificar o tenant, `aud` deve identificar o aplicativo (ID do cliente ou `api://<client ID>`), `scp` deve conter `CCDB_INGEST_ENTRA_SCOPE` (padrão `access_as_user`) e `oid` deve estar na lista de permissões — até um token válido de outro membro do tenant é recusado. O token estático continua trabalhando ao lado dele. Exponha um escopo `access_as_user` no registro do aplicativo e solicite `api://<client ID>/access_as_user` ao cliente.

A sessão é **interativa** (uma thread do Discord real que você pode continuar respondendo) — mas você ainda pode obter sua resposta final de volta programaticamente. Quando a recuperação de resultados é configurada (auto-wired via `setup_bridge()`), a resposta inclui uma pesquisa `result_id` e `GET /api/ingest/{result_id}` para a resposta final da sessão. Para uma corrida de ingerência apoiada por Discord que cria uma thread, a mesma resposta final é anexada como `ccdb-answer.md` (a carga útil de resposta canônica) e como um companheiro de texto simples `ccdb-answer.txt` byte-idêntico para clientes que visualizam anexos Markdown sem preservar quebras de linha. As corridas de console sem cabeça não têm nenhum thread criada Discord e retornam a resposta apenas através de pesquisas `result_id`. O ciclo completo é: publicar uma thread com anexos → aguardar → ler o arquivo oficial da resposta ou consultar o resultado → gravar o resultado no seu sistema (por exemplo, em uma thread do Teams), enquanto Discord mantém o histórico.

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

**O que você cria (`tags`).** Adicionar `"tags": ["monthly-report"]` e a thread carrega essas tags no quadro Ebi AI Console, então uma visualização salva, como `tag:monthly-report`, lista exatamente as threads que sua integração criou. As tags são palavras simples (letras, dígitos, `. _ : / -`), minúsculas, no máximo 20; uma etiqueta ruim é um `400` antes de qualquer coisa ser gerada. Um pedido de resposta-projeto do exportador do canal Teams é marcado `teams-exporter` sem pedir — Ver [docs/console.md](../../console.md#saved-views-and-the-filter-language).

O endpoint é opt-in: sem `ingest_token` configurado, `POST` responde `503`. Quando a recuperação de resultados está indisponível, `POST` simplesmente omite `result_id` e `GET /api/ingest/{id}` retorna `503` — o comportamento de spawn permanece de resto inalterado. O corpo da requisição e os anexos **não** são persistidos no armazenamento de resultados (apenas status, o texto final e o id da thread); os resultados são limitados a 200 linhas.

#### Rascunhos de resposta do Teams começam em P0

Um pedido do Teams Channel Exporter (reconhecido pelo seu envelope de solicitação fixa, veja `claude_discord/teams_exporter.py`) é uma resposta que alguém em Teams está esperando. Seu thread é colocado no painel de console em **P0** Assim que for gerado — escrita como prioridade do item, então a triagem deixa-a sozinha e você ainda pode reduzi-la — e nunca é classificado como "feito" por um modelo. Sem o console, isso é um no-op.

#### Pacotes Zip são expandidos na chegada

Um cliente pode embalar arquivos de uma thread inteira em um `.zip` para ficar sob os limites de solicitação de 20 anexos / 50 MB: ccdb extrai-o em um diretório irmão `<name>_files/` e dá à sessão os caminhos dos membros em vez do arquivo, para que o prompt permaneça apenas caminhos e a sessão leia o que precisa. A extração é limitada (5000 membros, 200 MB descompactados) e ignora qualquer membro que escape de seu diretório.

O arquivo foi substituído **apenas** quando a extração realmente produziu arquivos. `zipfile.is_zipfile()` corresponde a um registro de fim de diretoria central perto do *end* de um arquivo — não requer que o arquivo para *start* como um arquivo — um binário opaco tão grande (um log do Windows `.evtx`, um despejo de memória, uma captura de pacotes) pode ser tomado para um arquivo vazio por acaso. Tal arquivo, e um zip genuinamente vazio, é mantido exatamente como chegou, em vez de "expandido" em nada e excluído; um arquivo recusado ou malformado também é deixado intocado. Nada é deixado cair no caminho.

#### Entrega de anexo verificada (`attachments_manifest`)

Um anexo que desaparece no lado do cliente costumava ser invisível: ccdb salvou o que foi dado e relatou uma contagem que ninguém podia verificar, então uma sessão respondeu como se tivesse um arquivo que nunca recebeu. Enviar um **manifesta** ccdb verifica a entrega em vez de presumi-la — uma entrada por anexo que você encontrou de origem, com `status` dizendo ccdb se seus bytes estão neste pedido:

```bash
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "Draft a reply",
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

#### Resumos contínuos por thread em ingestões longas (`/api/ingest/summary`)

Um cliente que continua a responder em uma thread **de origem** por meses (notavelmente a extensão do navegador Teams) teria que reexportar toda a história em cada corrida — O modelo “Thread = Sessão” do ccdb cria uma *nova* thread no Discord e uma sessão do Claude a cada ingestão, sem guardar o histórico da thread de origem. Optar por um compacto **resumo de execução** chaveado por um cliente fornecido estável `summary_key` (por exemplo, o ID de mensagem raiz da thread upstream), armazenado na nova tabela `thread_summaries`, e o cliente pode enviar apenas o **diff** Enquanto a sessão ainda recebe contexto histórico completo:

1. Antes de exportar, o cliente liga para o `GET /api/ingest/summary?key=…` (externo, com o token de ingestão obrigatório) para ler o `summary` armazenado + `marker`, e limita sua exportação para mensagens mais recentes do que o `marker`.
2. `POST /api/ingest` aceita `summary_key` + `latest_marker`; ccdb injeta o resumo armazenado no prompt como contexto e pede à sessão para salvar um atualizado.
3. A sessão chama `POST /api/ingest/summary` (plano de controle interno, localhost — O mesmo modelo de confiança que `/api/tasks`) com seu próprio `result_id` e o novo `summary`; ccdb resolve a chave e avança o `marker` **da linha de inger**, então a posição de leitura só avança quando um resumo é realmente salvo (uma sessão fracassada reexporta o mesmo diff, nunca ignora mensagens).

`DELETE /api/ingest/summary?key=…` força um resumo completo. O marcador é opaco para ccdb e nunca tratado pela sessão, por isso não pode deriva. Totalmente compatível com versões anteriores e Zero-Config: omitir `summary_key` e ingerir comporta-se exatamente como antes. O ouvinte externo expõe apenas a rota `GET` (ler); escrever um resumo é uma ação local. `ingest_results` ganha colunas `summary_key`/`pending_marker` (migração automática em DBs existentes).

#### Espelhamento de uma thread de origem em arquivos brutos (`/api/teams/sync`)

O resumo em execução acima mantém uma *destilação* de uma thread de origem. Quando você quer o **conversa original** em disco em vez — uma sessão pode ler o que foi realmente dito, e assim você pode verificar uma resposta contra ela — Use o par de sincronização. Ele armazena um arquivo por mensagem e pede ao cliente para manter **Nenhum estado de sincronização**:

1. `POST /api/teams/sync/plan` — o cliente envia o id + hash de conteúdo de cada mensagem que pode ver (sem corpos, então uma thread de 1000 respostas custa dezenas de KB). ccdb responde com `want_messages` / `want_attachments`: o subconjunto que está faltando ou mantém em um hash diferente, além de `newest_have_mid` para o cliente parar de rolar cedo.
2. `POST /api/teams/sync/push` — o cliente carrega exatamente esse subconjunto, com bytes de anexo como base64.

Um hash *alterado* e um ID *inédito* passam pela mesma comparação. Acompanhar uma **edição** na origem dispensa um recurso separado: a versão anterior é preservada em `_history/` em vez de ser sobrescrita.

Só se comparam hashes do mesmo esquema. Se um cliente mudar a fórmula do hash (`fnv1a:` → `fnv1a2:`), a chave da mensagem armazenada é atualizada no local sem gravar `_history/`. Assim, atualizar o cliente não simula milhares de edições. Teams carrega imagens preguiçosas, de modo que um anexo já no disco mantém seu link `📎` mesmo quando um empurrão posterior não o declara, e um nome de anexo declarado duas vezes renderiza uma vez.

```
{title}--{root_mid}/
  thread.json      identity, coverage, unresolved attachment gaps
  chain.jsonl      append-only order + revision journal
  README.md        how a session should read this folder
  messages/{mid}.md          one message, YAML frontmatter (author, timestamp, prev, hash, edited, deleted)
  messages/{mid}/…           that message's attachments
  _history/{mid}.{hash}.md   superseded versions
```

`next` é deliberadamente **Não** Armazenado: escrever significaria reescrever um arquivo existente em cada nova resposta. A ordem vive em `chain.jsonl`, e porque a identidade é o ID de mensagem do Unix-ms, os nomes dos arquivos são ordenados cronologicamente por conta própria.

#### Como devolver a resposta à thread de origem (`/api/teams/reply/status`)

Um cliente que envia `reply_target: {"thread": …}` com `POST /api/ingest` liga a execução a essa thread. ccdb registra a mais nova mensagem armazenada como base da execução e diz à sessão para salvar o corpo de resposta simples para `reply-drafts/{result_id}.txt` na pasta de rosca, em voltas posteriores também.

`POST /api/teams/reply/status` pega o mesmo corpo que `/plan`, com o texto de cada mensagem, e respostas da mais nova execução vinculada. O cliente não mantém nenhum estado, então reabri-lo em qualquer thread recebe a resposta desse thread.

| Estado | Significado |
|---|---|
| `none` | Nenhuma execução está ligada a esta thread |
| `generating` | Há um turno em andamento ou a execução acaba de começar |
| `ready` | O corpo salvo é atual |
| `unverified` | Nenhum arquivo do corpo, então `draft` é a mensagem final da sessão. Pode ser um relatório de trabalho, então mostre-o antes de copiar |
| `stale` | Uma mensagem é mais nova que a base, ou uma anterior foi editada. `changes` lista as alterações; `draft` continua disponível na resposta |
| `posted` | A thread contém o corpo, permitindo pequenas edições, e nada depois |
| `failed` | A execução terminou sem um corpo. `reason` diz por que |

Um link falhado nunca para a sessão: a resposta `/api/ingest` relata isso sob `reply_link`.

Uma vez que a pessoa tenha publicado sua resposta, `POST /api/teams/reply/done` (mesmo corpo, mesmo token) fecha cada linha ccdb gerada para essa thread Teams, da maneira que o botão Feito do Console faz. Somente esses threads podem ser fechados, nunca uma identificação de linha arbitrária. Se um deles ainda tem um turno em execução, o pedido é recusado com 409 e nada está fechado; sem thread vinculado, responde 404. `/status` anuncia a rota como `capabilities.reply_done`, para que um cliente possa esconder seu botão em um servidor mais antigo.

Quando a thread de origem se move enquanto uma resposta ainda está sendo escrita, `POST /api/teams/reply/stop` (mesmo corpo, mesmo token) interrompe a virada de cada linha gerada para essa thread Teams, da maneira que o botão Stop do Console faz. O cliente então sincroniza e pede uma nova resposta como de costume. Nada em execução não é um erro (`stopped: []`), então um cliente pode se regenerar imediatamente; 404 quando nenhum thread foi gerado para ele. Anunciado como `capabilities.reply_stop`.

O diretório é a única fonte da verdade — `plan` é respondido lendo-o. Apagar um arquivo de mensagem e a próxima sincronização o busca novamente; um push interrompido completa no próximo; pressionar o botão duas vezes é um no-op. Um anexo que não pode ser armazenado é **nunca** Ele está listado em `thread.json`, na pasta `README.md`, na resposta push, e continua aparecendo em `want_attachments` até que seus bytes realmente cheguem.

As threads são arquivados uma pasta por empresa: `{root}/{company}/{title}--{root_mid}/`. Um cliente pode enviar `thread.org`, mas a autoridade é `orgs.json` na raiz de sincronização — Um mapa `team GUID → company` editável à mão que ganha sobre o cliente, então uma correção feita lá fica. Uma equipe que ainda não sabe é aprendida com o primeiro rótulo que um cliente envia. Sem rótulo, um novo thread é arquivado pelo que o cofre já mostra: sob a empresa onde outro thread da mesma equipe se senta, ou — fors chats, cuja equipe derivada é nova a cada vez — sob a única empresa em que seu povo aparece (pessoas encontradas sob várias empresas, como o operador, não contam; a inferência precisa de pelo menos duas empresas em disco). A empresa inferida é registrada em `orgs.json` como uma digitada. Qualquer coisa ambígua permanece na raiz. A empresa é um rótulo, nunca faz parte da identidade (`{team}/{root_mid}`), portanto, nunca re-arquivos re-uploads nada — e uma thread que você move para uma pasta da empresa à mão continua sincronizando, que é como um cofre plano existente é migrado.

As threads vivem sob `{working_dir}/teams` por padrão, ao lado da árvore `ingest/` — `CCDB_TEAMS_VAULT_ROOT` (ou `teams_vault_root=`) para mantê-los em outro lugar, como um cofre de notas que você já leu em um editor. Ambas as rotas usam o mesmo token Bearer de ingestão que `/api/ingest`, estão disponíveis no ouvinte externo e não geram nada.

### Sua própria atenção, medida (`/attention`)

O tempo do agente é barato; o tempo do próprio operador — leitura, decisão, instrução — É o que se esgota. O relay registra metadados (nunca texto) para cada mensagem humana que chega a uma sessão, em Discord e Teams, e estima minutos de atenção humana por dia e por thread: mensagens dentro de 10 minutos de cada um formam uma explosão, uma explosão custa seu período mais um lead-in de 2 minutos, e seus minutos são divididos em threads por caracteres escritos (cada anexo conta como 50 caracteres).

```bash
/attention                                   # ephemeral: today, last 7 days, top threads
curl "$CCDB_API_URL/api/attention?group_by=thread&from=2026-09-28&to=2026-10-04"
ccdb attention-backfill --guild <id> --since 2026-09-01   # seed history (owner only)
```

Por padrão (`CCDB_ATTENTION_ENABLED=false` para de gravar); cada número é rotulado como uma estimativa e relata seus parâmetros. Ver [docs/attention.md](../../attention.md).

### Ebi AI Console — Triagem do trabalho dos agentes no computador ou celular

Uma tela de triagem baseada em API com serviço autenticado próprio. A visualização padrão **Focus** responde à pergunta "o que eu faço agora?": um modelo rápido (o mais barato do backend escolhido com `/backend`, em uma única chamada sem ferramentas) lê cada thread aberta com nova atividade e preenche o que ninguém define à mão — prioridade, prazo mencionado na conversa, próximo passo, se é possível agir agora ou preciso aguardar e se há restrição de local ou dispositivo (📍 casa, escritório, computador de trabalho). As tarefas que você pode executar agora e neste local aparecem primeiro; um valor que uma pessoa define sempre ganha e é fixado (`CCDB_CONSOLE_TRIAGE=0` desliga a triagem). A mesma chamada diz se uma conversa faria um vídeo para o seu próprio canal; um sim adiciona a tag `video-idea` (**🎬 Ideias para vídeos** sob # Tags) com um título de trabalho e pontos de discussão, mostrados em cada linha quando você abre a tag, material confidencial excluído e a tag nunca mais adicionada quando você a remove ([detalhes](../../console.md#video-ideas)). As threads também são agrupadas de acordo com quem deve agir. As visualizações incluem **Inbox** (❓ / 👀 / 📋 / ⚠️, é sua vez), **Running / waiting** (em execução, na fila ou aguardando a retomada automática), **To do**, **Idle**, **Tree** por projeto ou thread principal, **Snoozed** e **Done**. A visualização **Recent** ordena todos os itens, inclusive os concluídos, pela última atividade — com prioridades P0–P3, prazos e adiamento. Cada thread mostra a ocupação da janela de contexto após o último turno (🧠 45%, âmbar a partir de 70%, vermelho a partir de 90%) para que você perceba quando a compactação estiver próxima. Responder, marcar feito, ou anotar novo trabalho — A captura rápida é entregue a um agente imediatamente por padrão (uma caixa de seleção, lembrada por navegador, mantém como uma nota simples) — e é executado em uma conversa que o console possui (sem thread de bate-papo), no mesmo corredor de sessão, com sua transcrição no banco de dados de sessão e respostas retomando a mesma sessão. O status é derivado do que o ccdb já sabe (marcadores de resultados, turnos em execução, fila de slots, linhagem de criação de sessões), então os agentes não fazem nada de novo; apenas prioridade / atraso / sono / projeto / pai vivem em uma nova mesa `work_items`. As threads são exibidas em Markdown. O botão “⚙ Activity” revela a atividade do relay (chamadas de ferramentas, linhas de status, prompts automáticos). As colunas são redimensionáveis. Novas tarefas para você emitem um som e podem gerar uma notificação na área de trabalho. Imagens e arquivos de texto (Markdown, HTML isolado que mantém seu CSS sem executar scripts nem buscar recursos, CSV, JSON, logs, código) abrem na própria tela sem precisar baixar. Cole, arraste ou selecione qualquer arquivo para uma resposta ou uma nova tarefa. A caixa de resposta completa comandos de barra e skills (com um `/compact` real para conversas do Codex). O menu mostra sessões em execução / limite. Use − / + para alterar o limite imediatamente, inclusive após reiniciar. Cada thread oferece controles de um clique ⏸ Pause, ■ Stop e ▶ Resume ou, enquanto aguarda uma vaga, ⏫ First / ⏬ Later. Um selecionador acima da caixa de resposta muda o backend, modelo e esforço de uma conversa a partir de sua próxima vez, e o mesmo selecionador na nav define o padrão com o qual novas conversas começam. Teclado-driven no desktop, instalável à tela inicial de um telefone.

Para ler uma lista sem que ela seja reordenada enquanto isso, escolha **Pause list updates** no topo do menu. Um aviso informa quando há mudanças aguardando, e a conversa aberta continua recebendo mensagens. Vale para uma única aba até você retomar as atualizações ou recarregar a página. Veja [Pausar as atualizações da lista](../../console.md#pause-list-updates).

Para ver uma lista de trabalho em colunas por status, seção, projeto ou objetivo, ative **🧪 Development preview → Kanban**. As colunas por seção mostram as listas de trabalho da barra lateral lado a lado. Marque um trabalho como concluído ou adie-o até as 9:00 de amanhã direto no cartão, ou selecione uma coluna inteira para concluir tudo de uma vez. O recurso vem desativado por padrão, e arrastar um cartão não altera nada. Veja [Layout Kanban](../../console.md#kanban-layout-development-preview).

Para dar à lista mais espaço na tela do celular, ative **🧪 Development preview → 📱 Compact phone header**. O uso de IA, a pesquisa de mensagens e o filtro viram ícones em uma única linha do cabeçalho, e a caixa de captura rápida mostra apenas uma linha até ser tocada. O recurso vem desativado por padrão, e as telas largas não mudam. Veja [Cabeçalho compacto para celular](../../console.md#compact-phone-header-development-preview).

Para experimentar uma paleta escura neutra com cantos Fluent e seleção mais visível, ative **🧪 Development preview → Fluent 2 appearance**. O layout continua o mesmo. O recurso vem desativado por padrão e se aplica a todos no servidor. Veja [Aparência Fluent 2](../../console.md#fluent-2-appearance-development-preview).

Para alternar o Console entre japonês e inglês, use o seletor **JA | EN** ao lado do nome, no topo do menu. O navegador lembra a escolha.

Para fazer uma pergunta curta sem iniciar uma thread, ative **🧪 Development preview → Ask AI** e pressione **Alt+Q** ou o botão **Ask AI**. Claude, Codex, pi ou agy responde em uma janela pequena. Nada é armazenado, a menos que você escolha **Continue in a thread**. O recurso vem desativado por padrão. Veja [Ask AI](../../console.md#ask-ai-a-short-question-without-a-thread-development-preview).

Para editar arquivos `.drawio` no Console, defina `CONSOLE_DRAWIO_ORIGIN` com um editor draw.io hospedado por você e ative **🧪 Development preview → draw.io diagrams**. Ao salvar, o Console verifica se ninguém mais alterou o arquivo, e você pode pedir à IA da thread que altere uma única forma ou o diagrama inteiro. O recurso vem desativado por padrão. Veja [Editar diagramas do draw.io no Console](../../drawio.md).

Para limpar as threads paradas e as candidatas a conclusão sem abrir cada uma, pressione **🤖 Let the AI check and complete**. A IA lê como cada thread terminou, conclui as que não têm nada pendente e lista o que falta nas demais, com o próximo passo. Trabalhos em execução ou em espera e decisões em aberto mantêm a thread aberta, e **Reopen** desfaz uma conclusão. Veja [Deixar a IA verificar e concluir](../../console.md#letting-the-ai-check-and-complete).

#### Metas: confira se o trabalho diário serve ao que importa

**🧭 Goals** permite conferir se o trabalho diário serve ao que você quer ao longo de meses ou anos. Só com o Console, você salva metas, planeja com a IA e vincula conversas; uma nota de metas opcional acrescenta a árvore de metas e as revisões pela IA. Para repensar as próprias metas, escolha **🧭 Take time with your goals**: uma [conversa tranquila](../goals.md#dedicar-tempo-às-suas-metas) com a instrução de não iniciar nenhum outro trabalho. Veja [Metas](../goals.md).

![Metas do Console com Talk to AI e Plan with AI](../../images/guide/en/goals-console.png)

Em **🗓 Schedules → Standard jobs**, execute a **Goal consistency check** uma vez ou diariamente, e execute, pause ou tente de novo as tarefas que um operador [registrou](../../routines.md). Veja [Agendamentos integrados](automation.md#agendamentos-integrados-no-console).

#### Publicar em redes sociais pela captura rápida

A captura rápida também permite [publicar nas redes sociais](../../console.md#post-to-social-networks).
O servidor do Console memoriza os destinos e, para cada um, os idiomas (um, ou dois na mesma publicação, na ordem que você escolher) e suas próprias instruções. Todos os dispositivos partem das últimas escolhas salvas, e todas as pessoas que entram neste Console as compartilham. Ao enviar a solicitação, você autoriza cada publicação separadamente.
Abra **⚙️ Social destinations** no menu ou a engrenagem ao lado de **Post to social networks**. ✏️ adiciona uma instrução para uma rede.

![Social destinations: o LinkedIn publica em inglês e depois em japonês, com uma instrução própria](../../images/guide/en/social-destinations.png)

#### Sobre este Console

**ℹ️ About this Console** no menu mostra a versão em execução, com links para o repositório, as notas de lançamento, o guia e o formulário de issues. Também apresenta o plugin opcional Ebi Workspace e o autor.

![About this Console: versão 6.0.0 e links](../../images/guide/en/about.png)

Se o Console parecer lento, escolha **⏱ Load times** ali. Ele mostra quanto tempo o Console levou para abrir nos últimos 7 dias e quais rotas da API são as mais lentas no servidor. As medições ficam no seu relay e contêm apenas números e nomes de listas fixas, como padrões de rotas, nunca títulos, IDs ou conteúdo. Veja [Quanto tempo o Console leva](../../console.md#how-long-the-console-takes).

#### Ler uma nota sem sair do Console

Com um Workspace configurado, `#note/<vault path>` ou **📝 Find a note** abre qualquer nota do cofre, renderizada com seus links. **Ask AI** abre uma conversa ao lado dela: a nota é exibida novamente conforme a IA a atualiza, com as partes alteradas marcadas, e você pode editá-la manualmente a qualquer momento. As tarefas de metas na página inicial do Secretary abrem a nota dessa forma. Com o plugin Ebi Workspace, cada tarefa em **🗂️ From Ebi Workspace** no Focus tem um botão **📝 Note** que abre a nota de origem com a linha da tarefa marcada, e **🤖 Tell the AI** recebe uma linha sobre o que deve ser feito com a tarefa ("não é trabalho meu, tire da minha lista"), com arquivos se necessário: a IA atualiza as notas ou responde com uma pergunta, e a resposta dela aparece acima da lista.

![O visualizador de notas mostrando uma nota de metas](../../images/guide/en/note-viewer.png)

O botão 📄 ao lado da caixa de resposta insere um pedido para resumir a thread em uma página HTML e anexá-la. Assim como 🌃, não envia nada. Em telas com 700px de largura ou menos, ele fica com 📎, 🌃 e **Send** em um bloco 2×2 à direita da caixa; só é ocultado quando uma tela assim também tem 500px de altura ou menos, como um celular pequeno na horizontal. `CCDB_HTML_BRIEF_TEMPLATE_FILE` substitui o texto embutido, e `{{project}}` nele se torna o projeto de espaço de trabalho Ebi da thread.

As conversas principais mostram um painel recolhível **Delegated work** com o estado das threads filhas e netas, os relatórios mais recentes dos agentes e a contagem de tarefas em execução, que precisam de atenção e concluídas. Abra uma thread filha para inspecioná-la, use **Back to parent** para ir à thread pai imediata ou **Main conversation** para ir à raiz, e envie pedidos e decisões normais à thread pai. As respostas das threads filhas ficam ocultas até você escolher **Reply directly to this child**. Veja o [guia do console](../../console.md#parent-conversations-and-delegated-work).

Lembretes agendados e notificações da API com a cor padrão aparecem na visualização normal da conversa, inclusive os cartões entregues antes desta atualização. Para vê-los, não é preciso ativar “⚙ Activity”. Agendar uma notificação envia um lembrete sem iniciar uma virada de agente; responder a ele inicia o agente. Veja o [Guia console](../../console.md#reading-a-thread).

```bash
uv add "claude-code-discord-bridge[console] @ git+https://github.com/ebibibi/ebi-agent-chat-relay.git"
CCDB_CONSOLE_PORT=8100                                     # off unless set; passkey sign-in by default
# Optional extras on top of (or instead of) passkeys:
# CCDB_CONSOLE_ACCESS_TEAM_DOMAIN=myteam.cloudflareaccess.com  # Cloudflare Access JWT…
# CCDB_CONSOLE_ACCESS_AUD=<aud tag>
# CCDB_CONSOLE_ALLOWED_EMAILS=me@example.com               # …plus a required allowlist
# CCDB_CONSOLE_TOKEN=...                                   # a 32+ char bearer token for scripts
```

O console **sempre exige autenticação**. Por padrão, você entra com uma **chave de acesso** (WebAuthn, verificação do usuário necessária) — Autenticação multifator resistente a phishing sem conta de terceiros. A primeira chave de acesso é registrada com um código de configuração de uso único que ccdb escreve em seu log; outros dispositivos são adicionados a partir de um dispositivo já conectado. As sessões ficam no servidor com cookies `HttpOnly`, `SameSite=Strict` (apenas um hash é armazenado). As chaves de acesso precisam de uma origem segura (`https://…` ou `http://localhost`, não um endereço IP). A API JSON em `/console/api` define o contrato. O cliente web incluído é um dos consumidores. Veja [docs/console.md](../../console.md), [ADR-0010](../../adr/0010-add-an-api-first-console-on-its-own-listener.md), [ADR-0011](../../adr/0011-let-the-console-own-its-conversations.md) e [ADR-0012](../../adr/0012-sign-in-to-the-console-with-passkeys-by-default.md).

### Retomada na inicialização

Se o bot reiniciar no meio de uma sessão, as sessões interrompidas em threads do Discord e conversas do Console são automaticamente retomadas quando o bot volta a ficar online. As sessões são marcadas para retomada de quatro formas:

- **Automático (reinício por atualização)** — `AutoUpgradeCog` captura um snapshot de todas as sessões ativas logo antes de um reinício por atualização de pacote e as marca automaticamente.
- **Automático (desligamento limpo)** — `ClaudeChatCog.save_running_turns()` marca todas as sessões em execução sempre que o bot é desligado de forma limpa (`systemctl stop`, `bot.close()`, SIGTERM, etc.).
- **Automático (falha)** — cada turno em execução também fica registrado enquanto roda, então um turno interrompido por SIGKILL ou por falta de memória é retomado na próxima inicialização. Após duas retomadas automáticas seguidas que também terminem em falha, ou uma indisponibilidade de mais de 5 minutos, a conversa é avisada de que parou e marcada com `⚠️` em vez de ser retomada, e uma resposta a continua. Veja [Confiabilidade em execução](../../runtime-reliability.md#turns-cut-off-by-a-crash).
- **Manual** — Qualquer sessão pode chamar `POST /api/mark-resume` diretamente.

Um turno retomado pode repetir algo que o interrompido já fez, como uma publicação ou uma chamada a outro serviço. O prompt de retomada pede que o agente primeiro relate em que ponto as coisas estão.

### Troca de backend — Claude / Codex / local / AG-UI / pi sob demanda

O ccdb 3.0 introduz três comandos slash que mudam qual IA lida com a próxima sessão, sem reiniciar o bot:

- `/backend [name] [scope]` — mostrar ou mudar backend. `name` é `claude`, `codex`, `local`, `agui`, `pi` ou `antigravity`. `scope` é `thread` (esta thread apenas) ou `global` (padrão de servidor). Quando omite `scope`, o comando auto-resolve: numa thread ele se estende para essa thread, caso contrário, define o padrão global.
- `/model [name] [scope]` — mostra ou altera o modelo usado pelo backend **atual**. Cada backend lembra sua própria preferência de modelo, por isso você pode alternar entre backends sem perder seus modelos favoritos. Deixe o modelo em branco para usar o padrão da CLI (por exemplo, Codex usa o `model` em `~/.codex/config.toml`, então ccdb rastreia o padrão do console em vez de fixar uma versão). O autocomplete `name` é **gerado em tempo real**: ccdb pergunta ao endpoint dos modelos da Anthropic (usando as credenciais que o Claude Code CLI já possui) quais modelos sua conta pode ver, então um modelo lançado esta manhã aparece no menu suspenso sem uma atualização ccdb. As aliases (`opus`, `sonnet`, ...) são rotuladas com o modelo que atualmente resolvem. Offline, não autenticado, ou em Bedrock/Vertex/Foundry, ele silenciosamente cai de volta para uma pequena lista estática; definir `CCDB_MODEL_DISCOVERY=0` para sempre usar essa lista. Sugestões Codex também são descobertas, mas localmente: o Codex CLI não expõe nenhuma lista de modelos, então ccdb lê o catálogo do CLI já buscado por si (`$CODEX_HOME/models_cache.json`), em vez de chamar OpenAI — Uma nova geração como `gpt-6-astra` aparece assim que o Codex CLI o viu. Nunca execute o Codex CLI neste host e ele cai de volta para uma pequena lista estática. pi é descoberto da mesma maneira e pela mesma razão — ccdb lê os dois catálogos em `~/.pi/agent` (superar o diretório com `CCDB_PI_HOME`): `models-store.json`, que pi baixado para os provedores que conhece, e `models.json`, onde você declara o seu próprio (um ponto final Ollama local, um gateway). Ambos são fundidos, porque uma thread cujo único provedor utilizável é o declarado à mão, de outra forma, veria um dropdown que omite o único modelo que pode ser executado. sugestões pi são totalmente qualificadas (`anthropic/claude-opus-5`, `ollama/gpt-oss:120b`) porque o `--model` nu de pi é um padrão de busca aproximada — `opus` resolve para a primeira correspondência que o pi encontrar para opus, uma escolha que o ccdb não deve fazer por você. Qualquer ID que você digitar ainda funciona.
- `/effort [level] [scope]` — mostra ou altera o **esforço de raciocínio** usado pelo backend atual. Níveis válidos são específicos para backend: Claude aceita `low/medium/high/xhigh/max`; Codex aceita `minimal/low/medium/high/xhigh/max/ultra` (mapeado para CLI `model_reasoning_effort`). Esse conjunto Codex é a união entre modelos, não o que qualquer modelo leva — `minimal` é oferecido apenas pelos modelos GPT-5.x mais antigos, e `max` / `ultra` por GPT-5.6 e GPT-6 apenas. O Codex CLI rejeita um nível que seu modelo selecionado não suporta, e esse erro atinge a thread. Deixe-o desmarcado para adiar para o padrão CLI.
- `/ollama status|list|ps|show|pull|rm|use` — gerenciar o tempo de execução por trás do backend `local`. `/backend` e `/model` escolhem um modelo; eles não podem dizer o que está instalado, o que se encaixa ou o que é residente na memória — e quando os backends da nuvem não estão disponíveis, essas são as únicas questões que importam. `/ollama` espelha a própria API do Ollama para essas consultas, com argumentos de modelo autocompletados. Ele sinaliza um modelo que não anuncia a capacidade `tools` (Codex atua apenas através de chamadas de ferramentas, então tal modelo *descreve* a edição em vez de fazê-lo) e se recusa a excluir o selecionado — Ver [docs/local-backend.md](../../local-backend.md#managing-the-runtime-ollama).

**O modelo local não tem variável de ambiente.** O `CCDB_LOCAL_MODEL` foi removido: era uma segunda fonte invisível de verdade que poderia discordar da seleção mostrada no Discord. O que `/ollama use` (ou `/model`) seleciona é o que corre, e `/ollama list` marca com `▶`.

Todos os três comandos persistem no SQLite via `SettingsRepository`, então a escolha sobrevive a reinícios do bot. Chamá-los sem argumentos imprime o padrão global atual mais qualquer substituição por thread.

**O que acontece com uma thread que já tem uma sessão?** IDs de sessão não são interoperáveis entre as CLIs — A entrega de um ID de implantação Codex para `claude --resume` (ou um Claude UUID para `codex exec resume`) falha no nível CLI. ccdb, portanto, executa um **entrega de conversa com suporte de arquivo** tanto para switches thread-scoped quanto globais:

1. Ele mantém a antiga ID de sessão por tempo suficiente para localizar o JSONL local (`~/.claude/projects` ou `~/.codex/sessions`) do backend.
2. Extrai uma transcrição limitada de texto do usuário e assistente. Instruções do sistema/desenvolvedor, raciocínio oculto, chamadas/resultados de ferramentas e cargas úteis de imagem são excluídos.
3. Inicia uma sessão nativa no novo backend e pré-pende essa transcrição para a primeira nova mensagem de usuário. O novo ID de sessão substitui o mapeamento antigo normalmente.

Acompanhamentos agendados que postam em uma thread existente (tarefas registradas com `thread_id`, `ScheduleWakeup`) aplicam a mesma verificação: se a sessão da thread foi criada por um backend diferente do que a execução usa, o agendador inicia uma nova sessão com a transcrição entregue em vez de retomar uma identificação que o CLI não pode encontrar. Um currículo que o CLI rejeita nunca é salvo de volta à thread, então uma corrida falhada não pode marcar erroneamente a sessão para cada turno posterior.

Registros escritos antes de o ccdb rastrear a propriedade de backend não têm backend armazenado. Uma troca global os retoma exatamente como sempre fez; uma troca com escopo de thread os limpa em vez de arriscar uma retomada quebrada.

Pistas visuais para você nunca esquecer com qual está falando:

- **Sessões Claude** abrem com um embed blurple intitulado "🤖 Claude Code session started".
- **Sessões Codex** abrem com um embed em teal-OpenAI intitulado "🌀 OpenAI Codex session started".
- O embed de conclusão adiciona um chip `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` ao lado das métricas usuais de duração / custo / token / contexto. (Quando o modelo de um backend é deixado no padrão da CLI, o chip mostra apenas o nome do backend.)

Exemplo concreto:

```text
/backend codex                        # global → codex (next new sessions use codex)
/model gpt-6-astra                    # global → codex uses GPT-6
/effort xhigh                          # global → codex reasons at xhigh effort
                                       # …open a thread, send a message…
/backend claude scope:thread          # this thread only → switch back to claude
/backend agui scope:thread            # this thread only → configured remote AG-UI agent
/model opus scope:thread              # this thread only → claude/opus
/effort max scope:thread              # this thread only → claude reasons at max
                                       # other threads keep the global codex defaults
```

Nos bastidores:

- `BackendFactory` — captura a configuração estática na inicialização (caminho de comando por backend ou ponto final AG-UI, modo de permissão, dir de trabalho, ferramentas permitidas, tempo limite, sistema de apêndice-prompt, esforço, api_port, api_secret) e constrói um novo `ClaudeRunner`, `CodexRunner` ou `AgUiBackend` sob demanda. `api_port` é ligado automaticamente pelo `setup_bridge` após o REST API server começa, assim que os corredores CLI fábrica-construídos sempre têm `CCDB_API_URL` injetado em seu ambiente do subprocesso.
- `BackendSettings` — um invólucro fino sobre `SettingsRepository` que resolve o backend ativo com precedência **thread > global > env** e persiste as escritas dos comandos slash.
- Protocolo `SessionBackend` — a interface abstrata que ambos os runners satisfazem. O encanamento interno (cogs, embeds, views, agendador, gatilho de webhook) recebe um `SessionBackend`, nunca uma classe de runner concreta.

**Onde cada backend se autentica?** O Claude Code usa sua assinatura Claude Pro/Max existente através do `claude` CLI `claude login`. Codex usa sua assinatura atual do ChatGPT Plus/Pro/Business usando a interface `codex` CLI e seu `codex login`. ccdb nunca vê as chaves API em formato bruto — Ele apenas lança para fora para o que CLI é selecionado.

### Pools de contas — Vários Logins por Backend

Quando um login atinge seu limite de uso, cada thread nesse backend normalmente para até que a janela seja reiniciada. Se você tiver mais de um login, liste-os em um arquivo TOML e aponte `CCDB_ACCOUNT_POOLS_FILE` para ele; o relay então escolhe um perfil (um `CLAUDE_CONFIG_DIR` pré-logado ou `CODEX_HOME`) para cada sessão ou turno:

```toml
[pools.claude]
strategy = "priority"        # priority | sticky | round_robin | most_headroom
[[pools.claude.profiles]]
name = "personal"            # the relay's own login
[[pools.claude.profiles]]
name = "work"
config_dir = "/home/me/.claude-work"
```

- **Estratégias**: `priority` drena perfis em ordem e retorna a um anterior quando ele é reiniciado; `sticky` liga a exaustão e fica; `round_robin` gira por nova sessão; `most_headroom` escolhe a menor utilização.
- **Continuidade**: quando uma thread se move para outro perfil, sua transcrição de sessão é copiada para esse perfil e a mesma sessão é retomada lá (medida em Claude Code 2.1.289 e codex-cli 0.160.0). Se isso for impossível, a nova sessão é semeada com o texto da conversa.
- **Failover**: uma rejeição de cota marca o perfil esgotado até sua reinicialização e diz à thread qual é o próximo perfil; `retry_on_exhaustion = true` reexecuta a turno lá.
- **Visibilidade**`/usage` lista todos os perfis; o aviso de conclusão nomeia o perfil que serviu a virada.

**Termos de Serviço.** Você é responsável por cumprir os termos de cada fornecedor para cada login que você colocar em um pool. O recurso só seleciona entre logins que você já possui — define uma variável de ambiente no processo filho e nunca lê, copia ou armazena tokens.

As credenciais do provedor no ambiente do relay (`ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY`, ...) têm precedência sobre o login de cada perfil e o agrupamento de derrotas. — Desajuste-os; o relay avisa na inicialização.

Sem o arquivo, nada muda. Referência completa: [docs/account-pools.md](../../account-pools.md) · exemplo: [examples/account-pools.example.toml](../../../examples/account-pools.example.toml).

### Ambientes de Execução — Onde o agente é executado

Por padrão, cada backend CLI é executado no host como o próprio usuário do relay (`host`, inalterado das versões anteriores). Um operador pode colocar um limite de sistema operacional em torno dele. `bwrap`, `container` e `ssh` são **pré-visualização**; `host` permanece o padrão, e a configuração recomendada para uma implantação em sandbox é um `CLAUDE_CONFIG_DIR` / `CODEX_HOME` dedicado (nunca o seu próprio `~/.claude`):

| Modo | O que faz |
|---|---|
| `host` | comportamento de hoje. Padrão |
| `native` | A sandbox do próprio agente: Claude Code's `sandbox` configurações via `--settings`, Codex `--sandbox workspace-write`. pi recusa (não tem nenhum) |
| `bwrap` (preview) | Bubblewrap: sistema somente leitura, **vazio `$HOME`** apenas com o diretório de trabalho, o estado do agente (seus arquivos de gancho / configuração somente leitura) e a instalação do CLI ligada de volta; sem `sudo`; `.env` do relay, o usuário dir / D-Bus e o soquete Docker escondido. Rede permanece compartilhada |
| `container` (preview) | `docker run --rm -i` com sua imagem, mesma proteção de configuração/git como `bwrap` ([exemplo de Dockerfile](../../../deploy/agent-container/Dockerfile)) |
| `ssh` (preview) | Executa o CLI em outra máquina, streaming stdin / stdout |

O operador define o padrão e uma lista de permissões no ambiente (`CCDB_EXECUTION_MODE`, `CCDB_EXECUTION_ALLOWED_MODES`); `/sandbox` permite que um usuário escolha um modo para uma thread **apenas a partir dessa lista**. Falhas de pré-voo (sem `bwrap`, imagem ausente, host inacessível) falham a vez com uma frase e não iniciam nenhum processo, e o aviso de conclusão mostra qual ambiente serviu a vez. Ver [docs/execution-environments.md](../../execution-environments.md) e ADR-0008.

### Conversas anonimizadas — Mantenha os nomes no seu computador

Trabalhe nos documentos de um cliente com o Claude Code ou o Codex enquanto um relay no seu computador substitui os nomes que encontra em tudo o que vai para o modelo, incluindo os arquivos que o agente lê, a saída dos comandos e os argumentos das ferramentas. Os nomes reais são restaurados na resposta. Vem desativado por padrão.

```bash
ccdb anonymize install   # once: the detector, about 3 GB, runs on the CPU
ccdb anonymize status    # can it run here, and if not, why
```

Depois, defina um contexto ou projeto como **On** no Console ou digite `/anonymize on` em uma conversa (Discord, Teams ou Console). `/anonymize` sozinho mostra o estado e o motivo. Quando não é possível executar a anonimização, nada é enviado.

A detecção pode deixar passar nomes, então adicione os que você conhece ao [dicionário](../../anonymization.md#give-it-a-dictionary). Em um Console aberto no próprio computador que o executa, você pode adicionar nomes e [ver o texto mais recente que foi enviado](../../anonymize-contexts.md#check-the-outgoing-text-and-add-a-name). Essas conversas exigem o backend `claude`, ou o `codex` com o [login do ChatGPT](../../anonymization.md#codex), e o ambiente de execução `host`, e não têm imagens, arquivos PDF, busca na web nem servidores MCP. Guia: [docs/anonymize-contexts.md](../../anonymize-contexts.md) · limites: [docs/anonymization.md](../../anonymization.md#what-it-does-not-protect-1).

---

**O que você pode fazer** · [Referência de recursos](reference.md) · [Primeiros passos](getting-started.md) · [Automação, agendador e API REST](automation.md) · [Arquitetura e contexto do projeto](architecture.md)
