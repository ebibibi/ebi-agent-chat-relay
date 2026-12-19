# Referência de recursos

[Voltar ao início](../README.md)

## Funcionalidades

### Chat Interativo

#### 🔗 Básico de Sessão
- **Modo somente chat** — Quando `CHAT_ONLY_CHANNEL_IDS` inclui um canal, apenas as respostas de texto do Claude são mostradas; embeds de ferramentas, blocos de pensamento, embeds de início/conclusão de sessão e listas de tarefas ficam ocultos. Solicitações de permissão e `AskUserQuestion` são sempre mostradas. Ideal para canais públicos onde usuários não técnicos estão assistindo.
- **Thread = Sessão** — Mapeamento 1:1 entre thread do Discord e sessão do Claude Code
- **Acompanhamento de objetivo** — `/goal <condition>` define uma condição de conclusão; o Claude continua trabalhando até a condição ser atendida. Omita a condição para verificar o status; passe `clear` para cancelar
- **Persistência de sessão** — Retome conversas entre mensagens via `--resume`
- **Recuperação automática de retomada do Codex** — Se uma sessão Codex retomada perde repetidamente seu WebSocket antes de produzir saída, o ccdb inicia uma sessão substituta com uma transcrição limitada e somente texto da conversa anterior; payloads de imagem e ferramenta são excluídos
- **Sessões concorrentes** — Múltiplas sessões paralelas com limite configurável
- **Parar sem limpar** — `/stop` interrompe uma sessão preservando-a para retomada
- **Interrupção de sessão** — Enviar uma nova mensagem para uma thread ativa envia SIGINT à sessão em execução e recomeça com a nova instrução; sem necessidade de `/stop` manual
- **Auto-renomear threads** — Quando `THREAD_AUTO_RENAME=true`, cada nova thread é automaticamente renomeada com um título gerado pelo Claude derivado da primeira mensagem (tarefa em segundo plano, nunca atrasa o início da sessão). O título continua honesto ao longo da thread: quando o trabalho muda claramente de assunto, ela é retitulada (no máximo uma vez a cada 15 minutos e apenas em threads criadas pelo ccdb)

#### 📡 Feedback em Tempo Real
- **Status em tempo real** — Reações emoji: 🧠 pensando, 🛠️ lendo arquivos, 💻 editando, 🌐 busca na web
- **Texto em streaming** — Texto intermediário do assistente aparece enquanto o Claude trabalha
- **Embeds de resultado de ferramenta** — Resultados de chamadas de ferramentas ao vivo com o tempo decorrido mostrado imediatamente (0s) e incrementando a cada 5s; saídas de uma linha mostradas inline, saídas de várias linhas recolhidas atrás de um botão de expandir
- **Pensamento estendido** — Raciocínio mostrado como embeds com tag de spoiler (clique para revelar)
- **Dashboard de thread** — Embed fixado ao vivo mostrando quais threads estão ativas vs. aguardando; o dono é @-mencionado quando uma entrada é necessária

#### 🤝 Human-in-the-Loop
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

#### 🔌 Entrada e Habilidades
- **Suporte a anexos** — Arquivos de texto adicionados automaticamente ao prompt (até 5 arquivos, 200 KB cada / 500 KB no total; arquivos grandes demais são truncados com um aviso em vez de ignorados); imagens enviadas como URLs de CDN do Discord via `--input-format stream-json` (até 4 × 5 MB); mensagens longas coladas que o Discord converte automaticamente em anexos de arquivo (sem `content_type`) são tratadas via detecção baseada em extensão
- **Entrega de arquivos sob demanda** — Peça ao Claude para "me enviar" ou "anexar" um arquivo e ele escreve o caminho em `.ccdb-attachments`; o bot o lê e entrega o arquivo como um anexo do Discord quando a sessão termina. Instruções locais também podem exigir que entregáveis escritos substanciais sejam salvos como Markdown e anexados.
- **Execução de habilidades** — Comando `/skill` com autocompletar, argumentos opcionais, retomada na thread; habilidades de plugins instalados também são descobertas automaticamente
- **Hot reload** — Novas habilidades adicionadas a `~/.claude/skills/` são detectadas automaticamente (atualização de 60s, sem reinício)

### Concorrência e Coordenação
- **Instruções de worktree auto-injetadas** — Cada sessão é instruída a usar `git worktree` antes de tocar em qualquer arquivo
- **Limpeza automática de worktree** — Worktrees de sessão (`wt-{thread_id}`) são removidos automaticamente ao fim da sessão e na inicialização do bot; worktrees sujos nunca são removidos automaticamente (invariante de segurança)
- **Registro de sessões ativas** — Registro em memória; cada sessão vê o que as outras estão fazendo
- **AI Lounge** — Canal compartilhado de "sala de descanso"; contexto injetado como instruções de sistema/desenvolvedor específicas do backend (efêmeras, nunca se acumulam no histórico) para que sessões longas nunca atinjam "Prompt is too long"; sessões publicam intenções, leem o status umas das outras e verificam antes de operações destrutivas; humanos veem isso como um feed de atividade ao vivo
- **Observabilidade entre sessões** — `GET /api/sessions` lista cada sessão (viva e armazenada) com seu estado, diretório de trabalho e nota de lounge mais recente; `GET /api/threads/{thread_id}/messages` lê a conversa de outra thread. Somente-leitura, para que uma sessão possa olhar antes de editar — inclusive sessões que nunca publicaram no lounge
- **Reivindicações de recursos** — `POST /api/claims` reserva um repositório, issue ou arquivo antes de o trabalho começar; uma segunda sessão que pede o mesmo recurso recebe 409 com a thread, nota e estado ao vivo do detentor. Consultivas e limitadas por TTL (padrão 2h, máximo 24h), para que uma sessão morta não possa fixar um recurso para sempre
- **Relay entre sessões** — `POST /api/threads/{thread_id}/message` permite que uma sessão fale com outra quando já colidiram; `queue` aguarda o turno do receptor, `interrupt` envia SIGINT a ele. Cada relay é publicado na thread (nunca um canal secreto), envolvido em um marcador para não ser confundido com o humano, e limitado por saltos/cooldown/limites de taxa para que duas sessões não entrem em loop
- **Detecção automática de colisão** — `CollisionWatchCog` compara os arquivos que as sessões vivas realmente escreveram (registrados de `Write`/`Edit`/`MultiEdit`/`NotebookEdit`) uma vez por minuto; duas sessões escrevendo o mesmo arquivo em até 15 minutos são anunciadas no AI Lounge e em ambas as threads. Captura as sobreposições que ninguém anunciou; um alerta por par a cada 30 minutos, e nunca interrompe um turno em execução
- **Canal de coordenação** — A variável de ambiente `COORDINATION_CHANNEL_ID` é usada como fallback padrão para o canal do AI Lounge (sem eventos de ciclo de vida separados do lado do bot)

### Tarefas Agendadas
- **SchedulerCog** — Executor de tarefas periódicas com suporte SQLite e um loop mestre de 30 segundos
- **Auto-registro** — O Claude registra tarefas via `POST /api/tasks` durante uma sessão de chat
- **Sem alterações de código** — Adicione, remova ou modifique tarefas em tempo de execução
- **Ativar/desativar** — Pause tarefas sem excluí-las (`PATCH /api/tasks/{id}`)

### Automação CI/CD
- **Gatilhos de webhook** — Dispare tarefas do Claude Code a partir do GitHub Actions ou de qualquer sistema CI/CD
- **Auto-upgrade** — Atualiza o bot automaticamente quando pacotes upstream são lançados
- **Reinício DrainAware** — Aguarda sessões ativas terminarem antes de reiniciar
- **Marcação de auto-retomada** — Sessões ativas são automaticamente marcadas para retomada em qualquer desligamento (reinício por atualização via `AutoUpgradeCog`, ou qualquer outro desligamento via `ClaudeChatCog.cog_unload()`); na reinicialização, o Claude relata seu estado anterior e reconfirma com o usuário antes de retomar qualquer trabalho de implementação
- **Aprovação de reinício** — Barreira opcional para confirmar atualizações; aprove via reação ✅ na thread de atualização ou via botão publicado no canal pai; o botão se republica no final à medida que novas mensagens chegam para permanecer visível
- **Gatilho manual de atualização** — O comando slash `/upgrade` permite que usuários autorizados disparem o pipeline de atualização diretamente do Discord (opt-in via `slash_command_enabled=True`)

### Gerenciamento de Sessão
- **Ajuda integrada** — `/help` mostra todos os comandos slash disponíveis e o uso básico (efêmero, visível apenas para quem chama)
- **Sincronização de sessão** — Importa sessões CLI como threads do Discord (`/sync-sessions`); `/sync-settings` para ver ou alterar as preferências de sincronização (estilo de thread, janela de tempo, resultados mínimos)
- **Lista de sessões** — `/sessions` com filtragem por origem (Discord / CLI / todas) e janela de tempo
- **Retomar sessão** — `/resume` mostra um menu de seleção de sessões recentes (até 25) e retoma a selecionada em uma nova thread; parâmetro `query` opcional para busca por palavra-chave (compara resumo e diretório de trabalho); `filter=orphaned` opcional para mostrar apenas sessões de threads excluídas; funciona de qualquer canal ou thread — sempre cria uma nova thread no canal principal configurado
- **Info de retomada** — `/resume-info` mostra o comando CLI para continuar a sessão atual em um terminal (apenas em thread)
- **Limpar sessão** — `/clear` redefine a sessão do Claude Code para a thread atual, começando do zero sem criar uma nova thread
- **Retomada na inicialização** — Sessões interrompidas reiniciam automaticamente após qualquer reboot do bot; `AutoUpgradeCog` (reinícios por atualização) e `ClaudeChatCog.cog_unload()` (todos os outros desligamentos) as marcam automaticamente, ou use `POST /api/mark-resume` manualmente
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

### Segurança
- **Sem injeção de shell** — Apenas `asyncio.create_subprocess_exec`, nunca `shell=True`
- **Validação de ID de sessão** — Regex estrita antes de passar para `--resume`
- **Prevenção de injeção de flags** — Separador `--` antes de todos os prompts
- **Isolamento de secrets** — Token do bot removido do ambiente do subprocesso
- **Autorização de usuário** — `allowed_user_ids` restringe quem pode invocar o Claude
- **Prevenção de injeção de log** — Valores de API fornecidos pelo usuário são sanitizados (quebras de linha removidas) antes de serem escritos nos logs
