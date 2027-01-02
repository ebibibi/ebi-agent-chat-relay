# Referência de recursos

← Voltar ao [README](../README.md) · [O que você pode fazer](features.md) · **Referência de recursos** · [Primeiros passos](getting-started.md) · [Automação, agendador e API REST](automation.md) · [Arquitetura e contexto do projeto](architecture.md)

## Recursos

### Conversa Interativa

#### 🔗 Fundamentos das sessões
- **Modo somente chat** — Quando `CHAT_ONLY_CHANNEL_IDS` inclui um canal, apenas as respostas de texto do Claude são mostradas; embeds de ferramentas, blocos de pensamento, embeds de início/conclusão de sessão e listas de tarefas ficam ocultos. Solicitações de permissão e `AskUserQuestion` são sempre mostradas. Ideal para canais públicos onde usuários não técnicos estão assistindo.
- **Thread = Sessão** — Mapeamento 1:1 entre thread do Discord e sessão do Claude Code
- **As threads permanecem visíveis por uma semana** — Cada thread ccdb cria pede Discord para sua janela de auto-arquivar máxima (7 dias), então uma conversa que você ainda está trabalhando mantém seu lugar na lista de threads do canal em vez de sair da barra lateral uma hora após a última resposta
- **Acompanhamento de objetivo** — `/goal <condition>` define uma condição de conclusão; o Claude continua trabalhando até a condição ser atendida. Omita a condição para verificar o status; passe `clear` para cancelar
- **Persistência de sessão** — Retome conversas entre mensagens via `--resume`
- **Recuperação automática de retomada do Codex** — Se uma sessão Codex retomada perde repetidamente seu WebSocket antes de produzir saída, o ccdb inicia uma sessão substituta com uma transcrição limitada e somente texto da conversa anterior; payloads de imagem e ferramenta são excluídos
- **Recuperação automática do currículo Codex** — Se uma sessão Codex retomada perder repetidamente seu WebSocket antes de produzir a saída, o ccdb inicia uma sessão de substituição com uma transcrição limitada, somente de texto da conversa anterior; as cargas úteis de imagem e ferramenta são excluídas
- **Sessões simultâneas** — Múltiplas sessões paralelas com limite configurável
- **Fila de sessões ajustável** — Quando todas as vagas de `MAX_CONCURRENT_SESSIONS` estão ocupadas, a mensagem de espera mostra os botões **⏫ Run this next** / **⏬ Let others go first**. Em qualquer canal, `/queue` lista as threads em execução e em espera. Use **⏸ pause** para liberar a vaga de uma thread em execução. Ela é retomada automaticamente (mesma sessão, via `--resume`) quando terminam as threads que passaram à frente. Sem fila de espera, a pausa é recusada. Os mesmos controles estão disponíveis em `GET /api/slots` e `POST /api/slots/{thread_id}/{prioritize|defer|pause}`. Veja [docs/session-queue.md](../../session-queue.md)
- **Parar sem limpar** — `/stop` interrompe uma sessão preservando-a para retomada
- **Interrupção de sessão** — Enviar uma nova mensagem para uma thread ativa envia SIGINT à sessão em execução e recomeça com a nova instrução; sem necessidade de `/stop` manual
- **[Títulos automáticos das conversas](#títulos-automáticos-das-conversas)** — Ative com `THREAD_AUTO_RENAME=true` para novas threads do Discord e conversas criadas pela captura rápida do Console.

#### 📡 Feedback em tempo real
- **Status em tempo real** — Reações emoji: 🧠 pensando, 🛠️ lendo arquivos, 💻 editando, 🌐 busca na web
- **Texto em streaming** — Texto intermediário do assistente aparece enquanto o Claude trabalha
- **Embeds de resultado de ferramenta** — Resultados de chamadas de ferramentas ao vivo com o tempo decorrido mostrado imediatamente (0s) e incrementando a cada 5s; saídas de uma linha mostradas inline, saídas de várias linhas recolhidas atrás de um botão de expandir
- **Pensamento estendido** — Raciocínio mostrado como embeds com tag de spoiler (clique para revelar)
- **Dashboard de thread** — Embed fixado ao vivo mostrando quais threads estão ativas vs. aguardando; o dono é @-mencionado quando uma entrada é necessária

#### 🤝 Intervenção humana
- **Perguntas interativas** — `AskUserQuestion` renderiza como Botões ou Menu de Seleção do Discord; a sessão retoma com sua resposta; os botões sobrevivem a reinícios do bot; o solicitante é @mencionado quando uma entrada é necessária
- **Modo Plan** — Quando o Claude chama `ExitPlanMode`, um embed do Discord mostra o plano completo com botões Aprovar/Cancelar; o Claude prossegue apenas após a aprovação; o solicitante é @mencionado no prompt; auto-cancelamento após timeout de 5 minutos
- **Solicitações de permissão de ferramenta** — Quando o Claude precisa de permissão para executar uma ferramenta, o Discord mostra botões Permitir/Negar com o nome da ferramenta e a entrada; o solicitante é @mencionado; auto-negação após 2 minutos
- **MCP Elicitation** — Servidores MCP podem solicitar entrada do usuário via Discord (modo formulário: até 5 campos de Modal a partir do JSON schema; modo url: botão de URL + confirmação Done); o solicitante é @mencionado; timeout de 5 minutos
- **Progresso do TodoWrite ao vivo** — Quando o Claude chama `TodoWrite`, um único embed do Discord é publicado e editado no lugar a cada atualização; mostra ✅ concluído, 🔄 ativo (com o rótulo `activeForm`), ⬜ itens pendentes

#### 📊 Observabilidade
- **Uso de tokens** — Taxa de acerto de cache e contagens de tokens mostradas no embed de conclusão de sessão
- **Uso de contexto** — Percentual da janela de contexto (tokens de entrada + cache, excluindo saída) e capacidade restante até o auto-compact mostrados no embed de conclusão de sessão; aviso ⚠️ quando acima de 83.5%
- **Detecção de compactação** — Notifica na thread quando ocorre compactação de contexto (tipo do gatilho + contagem de tokens antes da compactação)
- **Notificação de travamento forte (hard stall)** — Mensagem na thread após nenhuma atividade (pensamento estendido ou compressão de contexto); reseta automaticamente quando o Claude retoma. Os limiares consideram o modelo: 30 s para modelos padrão, 120 s para o Opus (que tem pausas de pensamento mais longas)
- **Notificações de timeout** — Embed com tempo decorrido e orientação de retomada no timeout
- **Exibição de StatusLine** — Quando o Claude configura uma `statusLine` (via `/statusline-setup`), o status atual é mostrado no Discord após cada sessão como um indicador conciso e sempre visível
- **Indicador de provedor de API** — Após cada sessão, uma linha `🔗 API: <provider>` mostra qual endpoint a CLI está realmente usando (`Anthropic API (direct)`, `AWS Bedrock`, `Google Vertex AI`, `Azure AI Foundry`, ou uma base URL personalizada), derivado do ambiente real do subprocesso para que sobreposições de env da CLI sejam refletidas. Sempre mostrado — mesmo sem uma `statusLine` configurada.
- **Caixa de entrada de thread** — Quando `THREAD_INBOX_ENABLED=true`, o dashboard mostra uma seção de caixa de entrada 📬 persistente: após cada sessão terminar, o Claude classifica a mensagem final (`waiting` / `done` / `ambiguous`) via uma chamada leve `claude -p`; as threads aguardando sua resposta sobrevivem a reinícios do bot e são exibidas até você responder

#### 🔌 Entrada e skills
- **Suporte a anexos** — Arquivos de texto adicionados automaticamente ao prompt (até 5 arquivos, 200 KB cada / 500 KB no total; arquivos grandes demais são truncados com um aviso em vez de ignorados); imagens enviadas como URLs de CDN do Discord via `--input-format stream-json` (até 4 × 5 MB); mensagens longas coladas que o Discord converte automaticamente em anexos de arquivo (sem `content_type`) são tratadas via detecção baseada em extensão
- **Entrega de arquivos sob demanda** — Peça ao Claude para "me enviar" ou "anexar" um arquivo e ele escreve o caminho em `.ccdb-attachments`; o bot o lê e entrega o arquivo como um anexo do Discord quando a sessão termina. Instruções locais também podem exigir que entregáveis escritos substanciais sejam salvos como Markdown e anexados.
- **Execução de habilidades** — Comando `/skill` com autocompletar, argumentos opcionais, retomada na thread; habilidades de plugins instalados e a que acompanha o relay também são descobertas automaticamente
- **Hot reload** — Novas habilidades adicionadas a `~/.claude/skills/` são detectadas automaticamente (atualização de 60s, sem reinício)

### Concorrência & Coordenação
- **Instruções de worktree auto-injetadas** — Cada sessão é instruída a usar `git worktree` antes de tocar em qualquer arquivo
- **Limpeza automática da árvore de trabalho** — Requer `WORKTREE_BASE_DIR`; deixa-o desactivado e a instrução da árvore de trabalho ainda dispara, de modo que o diretório se enche silenciosamente. Quando definido, as árvores de trabalho de sessão são removidas no final da sessão e os órfãos são varridos na inicialização do bot. Uma worktree é identificada pelo seu ramo `session/{thread_id}`, não pelo seu nome de diretório, então as worktrees de uma sessão com rótulo extra (`wt-{thread_id}-obsidian`, `wt-obsidian-{thread_id}`) também são coletadas. Árvores de trabalho com alterações pendentes nunca são removidas automaticamente.
  - No Workspace Git configurado, a limpeza preserva até mesmo uma árvore sem alterações se o último commit dela não estiver no histórico da cópia de trabalho principal ou se o Git não puder confirmar isso. Só fazer push não basta para passar na [verificação do Vault](../../vault-guard.md).
- **Registro de sessões ativas** — Registro em memória; cada sessão vê o que as outras estão fazendo
- **AI Lounge** — Canal compartilhado de "sala de descanso"; contexto injetado como instruções de sistema/desenvolvedor específicas do backend (efêmeras, nunca se acumulam no histórico) para que sessões longas nunca atinjam "Prompt is too long"; sessões publicam intenções, leem o status umas das outras e verificam antes de operações destrutivas; humanos veem isso como um feed de atividade ao vivo
- **Observabilidade entre sessões** — `GET /api/sessions` lista cada sessão (viva e armazenada) com seu estado, diretório de trabalho e nota de lounge mais recente; `GET /api/threads/{thread_id}/messages` lê a conversa de outra thread. Somente-leitura, para que uma sessão possa olhar antes de editar — inclusive sessões que nunca publicaram no lounge
- **Reivindicações de recursos** — `POST /api/claims` reserva um repositório, issue ou arquivo antes de o trabalho começar; uma segunda sessão que pede o mesmo recurso recebe 409 com a thread, nota e estado ao vivo do detentor. Consultivas e limitadas por TTL (padrão 2h, máximo 24h), para que uma sessão morta não possa fixar um recurso para sempre
- **Relay de sessão a sessão** — `POST /api/threads/{thread_id}/message` permite que uma sessão fale com outra quando já colidiram; `queue` espera pela vez do receptor, `interrupt` SIGINTS. Cada relay é colocado na thread (nunca um canal de volta), envolto em um marcador para que não seja confundido com o humano, e delimitado por limites de salto / duplicado / explosão para que duas sessões não possam se repetir. Conversas Ebi AI Console (sem canal Discord) recebem o relay em sua própria transcrição com o mesmo significado de fila/interrupção, e uma entrega falhada do Console retorna 4xx/5xx em vez de 202
- **Detecção automática de colisão** — `CollisionWatchCog` compara os arquivos que as sessões vivas realmente escreveram (registrados de `Write`/`Edit`/`MultiEdit`/`NotebookEdit`) uma vez por minuto; duas sessões escrevendo o mesmo arquivo em até 15 minutos são anunciadas no AI Lounge e em ambas as threads. Captura as sobreposições que ninguém anunciou; um alerta por par a cada 30 minutos, e nunca interrompe um turno em execução
- **Canal de coordenação** — A variável de ambiente `COORDINATION_CHANNEL_ID` é usada como fallback padrão para o canal do AI Lounge (sem eventos de ciclo de vida separados do lado do bot)

### Tarefas Agendadas
- **SchedulerCog** — Executor de tarefas com suporte SQLite e um loop mestre de 30 segundos
- **Tela de agendamentos** — **🗓 Schedules**, no Console, mostra o que será executado a seguir, todos os agendamentos e todos os resultados com suas conversas; crie, edite, pause, execute uma vez ou exclua ali o trabalho para a IA (veja [Agendamentos](../../schedules.md))
- **Auto-registro** — Peça um agendamento em uma conversa e o agente o registra via `POST /api/tasks`
- **Dias e datas** — Execute em um intervalo, nos `weekdays` escolhidos ou uma única vez em `run_at`; um trabalho único é considerado consumido quando começa e não se repete após uma falha
- **Resultados por execução** — `GET /api/tasks/{id}/runs` lista como terminaram as execuções mais recentes, com suas conversas (veja [Agendamentos](../../schedules.md))
- **Oferta de pausa** — Após três execuções seguidas com falha, um cartão no Console pergunta se você quer pausar uma tarefa recorrente; nada é pausado sem o seu toque (veja [Uma tarefa que continua falhando](../../schedules.md#a-task-that-keeps-failing))
- **Habilidade incluída** — `/relay-schedules` ensina um agente a registrar e alterar agendamentos e a descobrir por que uma execução falhou; backends que não conseguem carregá-la leem `GET /api/skills/relay-schedules`
- **Tarefas privadas** — Execute seus próprios comandos na hora certa a partir de arquivos `*.toml` privados, sem IA, com limites de tempo, novas tentativas e um log por execução; `ccdb jobs serve` as executa fora do Console (veja [Tarefas privadas](../../private-jobs.md))
- **Tarefas padrão** — Ative na tela Schedules a verificação de consistência das metas, ou **File notes** com o Ebi Workspace opcional (veja [Tarefas padrão](../../schedules.md#standard-jobs))
- **Sem alterações de código** — Adicione, remova ou modifique tarefas em tempo de execução
- **Ativar/desativar** — Pause tarefas sem excluí-las (`PATCH /api/tasks/{id}`)
- **Backend e modelo por tarefa** — uma tarefa para um backend (e opcionalmente um modelo) com `backend` / `model`; tarefas não fixas continuam seguindo o `/backend` e `/model` ativos
- **Esperas** — `POST /api/waits` permite que uma sessão termine sua vez enquanto CI corre; ccdb sonda a sonda e retoma a thread quando é feito (persistente em reinicializações, veja `docs/waits.md`)
- **Um próximo passo após cada turno** — Um turno que termina sem cartão, sem candidato a conclusão e sem nada que retome a thread recebe um único acompanhamento automático e, se isso não resolver, você recebe um cartão (veja [Como um turno termina](../../turn-endings.md))

### Automação CI/CD
- **Gatilhos de webhook** — Dispare tarefas do Claude Code a partir do GitHub Actions ou de qualquer sistema CI/CD
- **Auto-upgrade** — Atualiza o bot automaticamente quando pacotes upstream são lançados
- **Reinício DrainAware** — Aguarda sessões ativas terminarem antes de reiniciar
- **Reiniciar Reservado** — `POST /api/restart` mantém a fila de sessão, permite que as voltas de execução terminem, reinicia uma vez que nada está em execução (via `CCDB_RESTART_COMMAND`, ou fechando o bot para seu supervisor reiniciar), em seguida, reproduz tudo o que foi enfileirado em ordem; `GET` mostra o estado, `DELETE` cancela. Ver [docs/session-queue.md](../../session-queue.md)
- **Marcação de auto-retomada** — Sessões ativas são automaticamente marcadas para retomada em qualquer desligamento (reinício por atualização via `AutoUpgradeCog`, ou qualquer outro desligamento limpo via `ClaudeChatCog.save_running_turns()`); na reinicialização, o Claude relata seu estado anterior e reconfirma com o usuário antes de retomar qualquer trabalho de implementação
- **Reiniciar a aprovação** — Confirmação opcional de atualizações. Aprove com uma reação ✅ na thread de atualização ou pelo botão publicado no canal pai. Quando chegam mensagens, o botão reaparece no fim para continuar visível. Se o bot desligar enquanto aguarda confirmação, o botão é removido e a thread recebe um aviso de que a solicitação expirou (execute `/upgrade` novamente para aplicar a versão)
- **Gatilho manual de atualização** — O comando slash `/upgrade` permite que usuários autorizados disparem o pipeline de atualização diretamente do Discord (opt-in via `slash_command_enabled=True`)

### Gestão de Sessões
- **Ajuda integrada** — `/help` mostra todos os comandos slash disponíveis e o uso básico (efêmero, visível apenas para quem chama)
- **Sincronização de sessão** — Importa sessões CLI como threads do Discord (`/sync-sessions`); `/sync-settings` para ver ou alterar as preferências de sincronização (estilo de thread, janela de tempo, resultados mínimos)
- **Lista de sessões** — `/sessions` com filtragem por origem (Discord / CLI / todas) e janela de tempo
- **Busca de threads** — `/search <query>` encontra uma thread anterior por palavra-chave, combinando o resumo persistente por linha (o prompt de abertura) e diretório de trabalho; torna hits como uma incorporação escaneável com um link profundo Discord que reabre até mesmo uma thread arquivada (escondido na barra lateral); filtro `origin` opcional (Discord / CLI). Adicione `body:True` para também grefar as transcrições locais completas do Claude (`~/.claude/projects`), de modo que palavras-chave que aparecem apenas no meio da conversa também são encontradas — Cada corpo atingido mostra o trecho correspondente com um emblema `💬`, e uma transcrição sem thread Discord oferece uma dica `claude --resume <id>` em vez de um link. A mesma pesquisa é exposta como `GET /api/search` (adicionar `body=1`) para outras sessões e habilidades. Não tokens de IA — uma consulta `LIKE` sobre dados ccdb já mantém, além de um `grep` seguro (nunca `shell=True`) sobre as transcrições no disco
- **Retomar sessão** — `/resume` mostra um menu de seleção de sessões recentes (até 25) e retoma a selecionada em uma nova thread; parâmetro `query` opcional para busca por palavra-chave (compara resumo e diretório de trabalho); `filter=orphaned` opcional para mostrar apenas sessões de threads excluídas; funciona de qualquer canal ou thread — sempre cria uma nova thread no canal principal configurado
- **Info de retomada** — `/resume-info` mostra o comando CLI para continuar a sessão atual em um terminal (apenas em thread)
- **Sessão clara** — `/clear` redefine a sessão Claude Code para a conversa atual (thread ou canal de resposta em linha), começando de novo sem criar um novo thread
- **Retomada na inicialização** — Sessões interrompidas no Discord e no Console reiniciam automaticamente após um reinício ou uma falha do bot; `AutoUpgradeCog` (reinícios por atualização), `ClaudeChatCog.save_running_turns()` (todos os outros desligamentos limpos) e a recuperação de falhas (SIGKILL, falta de memória) as marcam automaticamente, ou use `POST /api/mark-resume` manualmente
- **Spawn programático** — `POST /api/spawn` cria uma nova thread do Discord + sessão do Claude a partir de qualquer script ou subprocesso do Claude; retorna 201 não bloqueante imediatamente após a criação da thread
- **Injeção de ID de thread** — A variável de ambiente `DISCORD_THREAD_ID` é passada a cada subprocesso do Claude, permitindo que sessões criem sessões filhas via `$CCDB_API_URL/api/spawn`
- **Exibição de StatusLine** — Se o seu `settings.json` do Claude Code tiver uma `statusLine` configurada, sua saída é mostrada no Discord após cada resposta de sessão
- **Gerenciamento de worktree** — `/worktree-list` mostra todos os worktrees de sessão ativos com status limpo/sujo; `/worktree-cleanup` remove worktrees limpos órfãos (suporta preview `dry_run`)
- **Troca de modelo em tempo de execução** — `/model-show` exibe o modelo global atual e o modelo de sessão por thread; `/model-set` altera o modelo para todas as novas sessões sem reiniciar
- **Permissões de ferramenta em tempo de execução** — `/tools-show` exibe as ferramentas permitidas atuais; `/tools-set` abre um menu de seleção para ligar/desligar ferramentas; `/tools-reset` reverte ao padrão do `.env` — tudo sem reiniciar
- **Uso de contexto** — `/context` mostra o percentual da janela de contexto com uma barra de progresso visual; aviso ⚠️ ao se aproximar do limiar de auto-compact de 83.5%; efêmero (visível apenas para quem chama)
- **Uso de limite de taxa** — `/usage` mostra a utilização do limite de taxa da API do Claude com barra de percentual e contagem regressiva do tempo até o reset para as janelas de 5 horas e 7 dias; sinalização ⚠️ quando a utilização ≥ 80%
- **Rebobinagem de conversa** — `/rewind` mostra um menu de seleção de turnos anteriores do usuário e trunca o JSONL da sessão no ponto escolhido, removendo aquela mensagem e tudo depois dela para que a sessão retome do estado exato anterior àquele turno; mantém todos os arquivos de trabalho que o Claude criou; útil quando uma sessão saiu dos trilhos
- **Bifurcação de conversa** — `/fork` ramifica a thread atual em uma nova thread que continua do mesmo estado de sessão via `--fork-session`, criando uma cópia de sessão verdadeiramente independente; permite explorar uma direção diferente sem afetar a original

### Links de contexto
- **Links do projeto sobre criação de threads** — Quando o nome de um novo thread corresponde a um projeto configurado, o `ContextLinksCog` publica um conjunto compacto de links para esse projeto (notas, repositórios, painéis). A correspondência é uma pesquisa de substring insensível ao caso sobre o nome da thread, e o **primeiro** O projeto correspondente ganha, então peça sua configuração do mais específico para o menos
- **Zero-configuração** — O Cog é sempre registrado, mas permanece em silêncio até que um arquivo de configuração exista. Ele lê `context_links.json` a partir do diretório de trabalho, ou o caminho em `CONTEXT_LINKS_CONFIG`. Um arquivo ausente ou mal formado desabilita o recurso em vez de aumentar
- **Dois tipos de link** — `{"label": ..., "url": ...}` para um URL simples e `{"label": ..., "obsidian": "path/to/note.md"}` que é expandido contra o `obsidian_vault` da configuração
- **Por que alguns links são botões e alguns são texto** — Os botões de link Discord aceitam apenas URLs `http(s)`, portanto, um `obsidian://` URI não pode ser um. Em vez disso, eles são renderizados como texto na incorporação. Defina `CCDB_PUBLIC_API_URL` para uma base URL que 302s `/open/obsidian?vault=…&file=…` para o `obsidian://` URI e eles se tornam botões reais. **ccdb não serve para esse redirecionamento** — Atribua a variável ao seu próprio ponto final

```json
{
  "obsidian_vault": "MyVault",
  "projects": [
    {
      "match": ["ccdb", "discord-bridge"],
      "links": [
        { "label": "Repo", "url": "https://github.com/ebibibi/ebi-agent-chat-relay" },
        { "label": "Notes", "obsidian": "Projects/ccdb.md" }
      ]
    }
  ]
}
```

### Segurança
- **Sem injeção de shell** — Apenas `asyncio.create_subprocess_exec`, nunca `shell=True`
- **Validação de ID de sessão** — Regex estrita antes de passar para `--resume`
- **Prevenção de injeção de flags** — Separador `--` antes de todos os prompts
- **Isolamento de secrets** — Token do bot removido do ambiente do subprocesso
- **Ambientes de execução** — agentes executados atrás de um limite do sistema operacional (`bwrap`, sandbox do próprio agente, um contêiner ou outro host) escolhido pelo operador; os usuários só podem escolher na lista de permissões do operador com `/sandbox` — ver [docs/execution-environments.md](../../execution-environments.md)
- **Autorização de usuário** — `allowed_user_ids` restringe quem pode invocar o Claude
- **Prevenção de injeção de log** — Valores de API fornecidos pelo usuário são sanitizados (quebras de linha removidas) antes de serem escritos nos logs
- **Arquivos de credenciais fora do controle de versão** — `.gitignore` cobre `.env.*`, não apenas `.env`, porque os operadores deixam backups datados (`.env.bak-…`) ao lado do arquivo real e cada um detém um token de bot ao vivo; `.env.example` é re-incluído explicitamente para que o modelo permaneça rastreado
- **Backend de modelo local** (opcional) — `/backend local` corre uma thread contra um modelo em seu próprio hardware. ccdb possui um diretório pessoal separado para a CLI com a verificação de atualização e análise desativada, porque uma execução "local" de outra forma ainda entra em contato com o fornecedor; ele se recusa a começar se essas configurações estiverem faltando — Ver [docs/local-backend.md](../../local-backend.md). `/ollama` gerencia esse tempo de execução a partir de Discord, e o modelo em uso é o que foi selecionado lá — Não há nenhuma variável de ambiente que possa discordar silenciosamente dela.
- **Backend remoto AG-UI** (opcional) — `/backend agui` conecta a máquina de sessão Discord/Teams existente a qualquer agente HTTP/SSE AG-UI, preservando o registro de sessão, renderização, cancelamento e controles operacionais do ccdb — ver [docs/agui-backend.md](../../agui-backend.md)
- **backend pi** (opcional) — `/backend pi` executa a [pi](https://github.com/earendil-works/pi) CLI, que unifica Anthropic, OpenAI, Google, GitHub Copilot e servidores locais compatíveis com OpenAI em um único agente. Nos modos não interativos, o pi não oferece sandbox nem ciclo de aprovação. Por isso, ccdb recusa o turno até que `CCDB_PI_ALLOW_UNSANDBOXED=1` esteja definido no ambiente de implantação (nunca por thread, para impedir que qualquer usuário do Discord conceda a permissão a si mesmo) e rejeita configurações, skills e extensões locais do projeto em `.pi/`, salvo se `CCDB_PI_APPROVE_PROJECT=1` — ver [docs/pi-backend.md](../../pi-backend.md)
- **`/ask` — escalada explícita** (opcional) — envia uma pergunta anonimizada e autossuficiente a um modelo externo potente, sem contexto do projeto, arquivos ou ferramentas, e restaura os nomes reais na resposta. A lista de ferramentas *permitidas* fica vazia (`--tools ""`), evitando atualizar uma lista de bloqueio a cada ferramenta nova da CLI. O isolamento é verificado antes de iniciar cada processo. Um avaliador local verifica primeiro se a substituição ocultou o próprio assunto da pergunta — "Pedir os prós e contras de `org-002`" é perfeitamente anônimo e irrespondível — e nesse caso impede o envio (`force: true` ignora esse bloqueio) — ver [docs/escalation.md](../../escalation.md)
- **gateway de anonimização** (opcional) — Substitui os termos de identificação da organização por aliases estáveis antes que o prompt atinja Claude ou Codex, e os restaura na resposta. Um modelo local verifica se algum termo escapou à substituição e, por padrão, bloqueia o envio se encontrar algum. Com `CCDB_ANONYMIZE_POLICY=adopt`, o sistema cria um alias para o termo na tabela de mapeamento e envia a pergunta. Assim, um novo nome de cliente não bloqueia o comando até alguém editar manualmente o arquivo de regras. Desativado até que você crie um arquivo de regras — ver [docs/anonymization.md](../../anonymization.md)
- **Conversas anonimizadas** (opcional) — Um relay local substitui os nomes em tudo o que o Claude Code, ou o Codex com o [login do ChatGPT](../../anonymization.md#codex), envia ao modelo, incluindo arquivos, saída de comandos e argumentos de ferramentas, e os restaura na resposta. Os nomes são encontrados na CPU depois de `ccdb anonymize install`; o que não pode ser protegido é recusado. Ative por contexto ou projeto no Console, ou para uma única conversa com `/anonymize on` — ver [docs/anonymize-contexts.md](../../anonymize-contexts.md) e [docs/anonymization.md](../../anonymization.md#anonymizing-a-whole-conversation)

---

[O que você pode fazer](features.md) · **Referência de recursos** · [Primeiros passos](getting-started.md) · [Automação, agendador e API REST](automation.md) · [Arquitetura e contexto do projeto](architecture.md)

## Títulos automáticos das conversas

Com `THREAD_AUTO_RENAME=true`, o relay pede à CLI do Claude um título curto em segundo plano. O Discord usa a mensagem de abertura. O Console usa o rótulo obtido da primeira linha da caixa de captura rápida, mesmo quando o Discord está desativado. Um título explícito enviado pela API permanece fixo, a menos que o cliente marque o rótulo como provisório com `auto_title: true` ao criar a captura. Editar o título no Console interrompe as atualizações automáticas. Uma renomeação manual detectada no Discord também as interrompe. Os rótulos existentes são preservados: no Discord, somente as threads que o relay abre a partir da mensagem de uma pessoa enquanto a opção está ativada podem receber um título automático.

O Discord permite renomear uma thread duas vezes a cada dez minutos, e os títulos compartilham esse limite com os marcadores de status. Quando ele se esgota, o título sugerido é ignorado, enquanto um marcador aguarda e é aplicado mais tarde.

A primeira resposta humana inicia uma janela de 15 minutos. Depois de pelo menos três respostas humanas e 15 minutos, uma resposta aciona a verificação de mudança de assunto. O relay mantém até cinco trechos de 400 caracteres em seu banco de dados local de sessões, inclusive após reinicializações. Cada verificação reinicia a janela. Se a CLI não estiver disponível, a solicitação falhar ou o assunto não tiver mudado, o nome permanece como está. As solicitações de título seguem a política de anonimização da conversa. O Teams mantém seu cartão de sessão.
