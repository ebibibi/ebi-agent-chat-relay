# Metas no Console

Quando os agentes passam o dia concluindo trabalhos, é fácil ficar ocupado e ainda assim perder o que importa. As metas ajudam você a verificar isso. Escreva o que você quer em seis meses, em alguns anos ou na sua vida e veja se o trabalho do dia a dia avança nessa direção. Uma tarefa isolada não precisa de meta: peça-a em uma conversa.

Um ritmo útil é dedicar dez minutos por semana: veja quais metas receberam atenção, escolha em que focar e abandone o que não serve a nenhuma delas. Só com o Console, você mantém suas metas e as conversas iniciadas a partir delas. Organizar outras conversas sob as metas, as proporções de 7 e 30 dias e a revisão por IA exigem uma [nota de metas conectada](#conectar-um-workspace-opcional).

## Abrir e configurar as metas

Escolha **🧭 Goals** no topo do menu, pressione **g → o** ou acesse `/#goals`. Os links antigos para `/#page/goals-preview` e as preferências salvas no navegador continuam funcionando. Se a URL não indicar uma visualização, o Console abre o quadro inicial escolhido. Se você não escolheu um quadro ou ele estiver indisponível, o Console abre as metas.

### Começar só com o Console

1. Em **Console goals**, escolha **＋ Add goal**. Digite algo que você quer alcançar em meses ou anos e como saberá que chegou lá. Por exemplo, “A TI do escritório funciona sem mim” está concluída quando “tiro duas semanas de folga e ninguém precisa me ligar”.
2. Escolha **Save**. Todos que usam este Console podem ver e editar essas metas. Salvar não inicia nenhum trabalho de IA. Reabra Goals após uma reinicialização para ver os mesmos registros no banco de dados de configurações do Console.
3. Escolha **Plan with AI** e confirme para iniciar uma conversa com suas permissões e cota habituais. O prompt inclui o título e os critérios de conclusão e pede um plano antes de agir. Essa instrução não restringe ferramentas. Expanda a meta para reabrir uma thread vinculada.
   Para uma pergunta ou instrução própria, use **💬 Talk to AI**. Sua mensagem é enviada com o título e os critérios de conclusão.
4. Use **Edit** para revisar o registro. Confirme **Mark achieved** quando os critérios forem atendidos. **Reopen** desfaz essa alteração. Atualize a página antes de repetir uma ação desatualizada.

O quadro aceita 100 metas do Console, incluindo as concluídas, com títulos de até 160 caracteres e critérios de até 480. Cada meta mostra até dez conversas vinculadas. Mantenha o banco de dados de configurações ao atualizar. Não é necessário Workspace, cofre, agendador nem a prévia de Board pages.

Para verificar se ainda há trabalho em aberto depois de marcar metas como alcançadas, execute a
[verificação de consistência das metas](../routines.md#check-a-goal-without-starting-ai) em Automation.

### Conectar um Workspace opcional

As metas existentes do Console permanecem em sua própria seção. Conectar uma nota nunca as copia nem as mescla. As seções seguintes descrevem as metas registradas em nota.

Configure o Ebi Workspace e informe o caminho da [nota de metas](../console.md#goals) no cofre. **＋ Add goal** grava a meta nessa nota. Para filtrar por área, agrupe os números das metas no início da nota.

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Confira os grupos depois de renumerar as metas. Selecione **All** para voltar ao relatório geral da IA.

## Definir os critérios de conclusão

**Goals and outcomes** aparece primeiro e segue a ordem da nota. Até as metas com métricas mostram os critérios que você escreveu. Use **Open** para ler o texto completo. Selecione **Edit** no painel de detalhes, digite os critérios e selecione **Save changes**. Alterar o prazo substitui todo o campo, inclusive as anotações.

Para pedir ajuda, escolha **Open** → **Refine with AI**. Uma nova conversa mostra o texto atual e a proposta de alteração. Se a métrica contiver `?`, use **Review metric with AI**. Aprove as alterações na conversa.

## Delegar e acompanhar o trabalho

**💬 Talk to AI** em uma meta abre uma mensagem vazia para ela. Envie uma pergunta ou instrução para iniciar uma conversa vinculada a essa meta. Se o quadro for atualizado enquanto você escreve, o rascunho ainda poderá ser enviado.

Goals e Focus compartilham o campo de entrada. Escolha um espaço de trabalho ou mantenha a atribuição automática. Você também pode fixar a tarefa, anexar arquivos e selecionar uma meta. Ao alternar entre as duas telas, o campo mantém o rascunho, os anexos e a meta selecionada. Se não quiser mais vincular a tarefa à meta, desmarque a meta antes de enviar.

Marque **AI starts right away** para iniciar o trabalho ou deixe a opção desmarcada para salvar a tarefa como pendente. Pressione Ctrl+Enter (⌘+Enter no Mac) para enviar. Se o envio falhar, o rascunho fica no campo para você tentar de novo.

No cabeçalho da conversa, selecione uma meta, **No goal** para impedir a atribuição automática ou **Automatic** para voltar a usar o projeto e as demais regras. Responda aos cartões abaixo dos critérios de cada meta ou em **Unlinked decisions**.

Abra **Projects and decisions** na meta para ver marcos e tarefas pendentes. Edite a situação ou o pedido em **Check or delegate** e selecione **Send to AI** para iniciar uma conversa do projeto. Confirme **Check with AI** para comparar registros e conversas em uma nova conversa. **Open milestone note** aparece quando é possível identificar o projeto.

**Next actions** destaca três tarefas. Expanda **more · by project** e escolha um projeto para trabalhar em qualquer uma das linhas restantes. Em listas longas, use **Next** e **Previous** para mudar de página. Em cada linha, você pode alterar o prazo, confirmar a conclusão ou abrir uma conversa existente. Se os dados mudarem durante a edição, atualize a página.

Ao iniciar uma conversa, 🧑 solicita apenas a preparação e ⏳ pede um rascunho de lembrete. Você pode delegar as demais tarefas à IA. A marca 🧑 de tarefa pessoal tem prioridade. Essas instruções orientam o agente e não alteram as permissões das ferramentas. Depois de realizar a tarefa que cabe a você, marque a tarefa original como concluída. O Secretary agrupa as tarefas pendentes por prazo em quatro grupos: atrasadas, para hoje, para os próximos sete dias e para mais tarde ou sem data.

## Alternar layouts

A [árvore de metas](../adr/0042-build-the-goal-tree-from-the-workspace-folders.md) é o padrão para metas registradas em nota. Use **Use flat list** ou **Use goal tree** abaixo das ferramentas de atividade para alterar o layout compartilhado. Alternar as visualizações preserva a nota, os metadados das pastas e os vínculos existentes. Edições explícitas de posicionamento podem gravar uma linha `goal:` no `AGENTS.md` ou `status.md` de uma pasta.

A configuração original `console.preview.goal_tree` e o endpoint `/console/api/preview/goal-tree` continuam funcionando. Um `CCDB_CONSOLE_GOAL_TREE=1` explícito força a árvore. Caso contrário, prevalece a escolha salva de ativar ou desativar. Sem escolha salva, `CCDB_CONSOLE_GOAL_TREE=0` seleciona o layout plano. Para desfazer um layout forçado, remova a variável, reinicie e escolha a visualização desejada.

## Interpretar os números

Selecione uma contagem para ver as conversas em andamento, as concluídas nesta semana (estimativa pelas conversas concluídas atualizadas desde segunda-feira) ou as decisões pendentes. **Thread activity and tools** mostra a proporção de conversas vinculadas a metas entre aquelas em que você escreveu nos últimos 7 e 30 dias. As contagens não medem horas trabalhadas nem progresso.

Com o [importador local opcional](../../examples/monthly/README.md), **Monthly results** mostra nos detalhes os resultados mensais por fonte e uma linha de meta opcional. Expanda um mês para ver o período coberto e os valores. Quem pode ler a meta também pode ver os resultados.

## Atualizar o progresso e as tarefas

Na árvore de metas, selecione **Reconcile all goals** em **AI review and next steps**. Confirme para iniciar a atualização. Ela abrange todas as metas, inclusive as ocultas por filtros. A IA usa logs, conversas e repositórios para atualizar as notas do espaço de trabalho. Durante a atualização, selecione **Open goals reconciliation** para acompanhar a mesma conversa.

Para limitar a atualização a um único eixo, contexto ou pasta, selecione **Update** na linha correspondente e confirme.

## Rever as prioridades

Em **Manage goals** (ou **AI review and next steps** quando as sugestões não estiverem disponíveis), confirme **Review goals with AI** para iniciar uma conversa de revisão entre projetos usando sua cota habitual de IA. O agente consulta os registros e propõe alterações na nota. Aprove, recuse ou peça ajustes nessa conversa. O agente confere a aprovação e faz as edições.

O quadro mostra os relatórios preparados nas conversas do Console para essa tela, com data e hora. Editar a nota oculta o relatório geral anterior. Aparecem até três relatórios de acompanhamento diário, do mais recente ao mais antigo. Se as últimas 40 mensagens de uma conversa não incluírem uma resposta própria para exibição, consulte a conversa original.

A seção recolhida **Dates and focus** lista até duas metas ativas. Primeiro vêm prazos ou inícios sugeridos nos próximos sete dias, depois prioridades registradas e por fim datas vencidas. Se o nome do próximo marco incluir `7 consecutive days`, a contagem regressiva inclui o dia do prazo. Confira se o trabalho já começou.

Quando a triagem automática está disponível e **While open** está selecionado, abrir Goals usa a mesma IA e a cota habitual para revisar todas as metas ativas em conjunto, mesmo com filtros na tela. A IA recebe títulos, focos, critérios de conclusão, datas e restrições, trechos de métricas (incluindo observações mensais parciais), próximos marcos e trechos de até três tarefas relacionadas por meta. As sugestões e os horários das análises ficam na memória até a reinicialização. As revisões são manuais por padrão. As preferências salvas têm prioridade. A primeira sugestão visível aparece acima da lista. As sugestões nunca são executadas automaticamente. Durante a espera ou se não houver sugestões disponíveis, o quadro exibe os registros. Use `CCDB_CONSOLE_GOAL_ADVICE=0` para desativar as sugestões.

Selecione **Discuss suggestion** para editar a mensagem antes de iniciar uma conversa vinculada à meta. Se a sugestão for atualizada enquanto você digita e a conversa continuar vinculada à mesma meta, você ainda poderá enviar a mensagem editada.

Se a sugestão desaparecer ou a meta mudar e o formulário exibir **Not sent**, o rascunho ficará na caixa de diálogo. Copie o rascunho antes de fechar a caixa. Confira a sugestão mais recente e a meta correspondente. Se a opção **Discuss suggestion** estiver disponível, abra-a novamente e cole o rascunho.

### Escolher quando revisar

Abra **Review settings** abaixo da primeira sugestão. As configurações valem para todo o Console e persistem após a reinicialização. **While open** verifica se há uma revisão ao visualizar o quadro, normalmente a cada 24 horas. **Off** permite apenas revisões manuais. **On · background** usa a cota habitual de IA mesmo com o navegador fechado. Escolha um intervalo de 15 minutos a 24 horas e, se quiser, defina um horário diário de início na hora local do servidor. Salve as configurações no idioma desejado para as sugestões agendadas. A primeira verificação em segundo plano ocorre no próximo ciclo do Workspace, normalmente em até um minuto. Nos modos automáticos, se a revisão falhar ou ficar incompleta, haverá nova tentativa após 15 minutos.

Em segundo plano, você também pode acionar uma revisão ao concluir uma conversa vinculada ou responder a um cartão de decisão vinculado no Console. Eventos ocorridos no intervalo de um minuto são agrupados. A revisão usa registros atualizados e tipos de evento sem encaminhar o texto da resposta. **Last review** indica quando foi obtido o último resultado completo. **Next review** mostra o início previsto, que pode ser antecipado após alguma atividade. **Review now** ignora o intervalo e aproveita a revisão em andamento, se houver. As revisões não iniciam tarefas nem editam notas.

### Informar à IA o que mudou

Use **Share an update** em uma meta ativa para substituir a última atualização datada (até 500 caracteres) e repetir a revisão. Para removê-la, apague o texto e salve. O texto é compartilhado neste Console, salvo nas configurações e incluído nas próximas revisões dessa meta. Seu cofre permanece intacto.

Para trabalhar no próprio registro, escolha **Open → Related notes and AI**. Abra a nota de metas, o status de um projeto ou o AGENTS.md de um contexto. Com **Ask AI** no visualizador, o envio da mensagem inicia uma conversa com a nota como contexto. Você também pode continuar em uma conversa iniciada a partir da nota.

## Ativar o acompanhamento diário

As metas funcionam mesmo com **Board pages** desativado. Nenhum agendamento começa sozinho. Para usar o acompanhamento diário opcional, selecione o layout em árvore, ative **Board pages** nas prévias de desenvolvimento e confirme **Enable daily follow-up** em uma meta elegível com critérios de conclusão. A pesquisa diária e a criação de rascunhos usam as permissões e a cota habituais. Mudar para a lista plana ou desativar Board pages pausa as execuções.
