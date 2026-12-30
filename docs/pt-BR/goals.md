# Metas no Console

Quando os agentes concluem trabalho o dia inteiro, é fácil ficar ocupado e ainda assim perder o que importa. As metas ajudam você a conferir isso. Anote o que você quer daqui a seis meses, em alguns anos ou na sua vida e veja se o trabalho do dia a dia avança nessa direção. Uma tarefa isolada não precisa de meta: peça-a em uma conversa.

Um bom ritmo é reservar dez minutos uma vez por semana: veja quais metas receberam atenção, escolha no que focar e abandone o que não serve a nenhuma delas. Só com o Console, você guarda suas metas e as conversas iniciadas a partir delas. Organizar as outras conversas sob as metas, as proporções de 7 e 30 dias e a revisão pela IA exigem uma [nota de metas conectada](#conectar-um-workspace-opcional).

![Metas com uma nota de metas: a proporção das suas conversas que serviram a uma meta nos últimos 7 e 30 dias, e cada meta com seu projeto, marco e próxima ação](../images/guide/en/goals-activity.png)

<sub>Todas as capturas de tela desta página usam dados fictícios. Gere-as novamente com
[`scripts/docs_screenshots/run.sh`](../../scripts/docs_screenshots/run.sh).</sub>

| | Só o Console | Com uma nota de metas |
|---|---|---|
| Onde as metas ficam | No banco de dados de configurações do Console | Em uma nota Markdown que você escolhe |
| Salvar, editar e marcar metas como alcançadas | ✅ | ✅ (edita a nota) |
| Plan with AI, Talk to AI, conversas vinculadas | ✅ | ✅ |
| Dedicar tempo às suas metas: uma conversa tranquila sobre as próprias metas | ✅ depois que você salva uma meta; você insere as mudanças combinadas | ✅ grava na nota as mudanças combinadas |
| Organizar outras conversas sob as metas | — | ✅ por escolha sua, projeto, conversa principal ou contexto |
| Metas paradas, datas vencidas e o próximo passo, sem IA | ✅ | ✅ também marcos, tarefas e métricas |
| Proporções de 7 e 30 dias, metas negligenciadas | — | ✅ |
| Revisão de prioridades pela IA, árvore de metas, marcos | — | ✅ |
| Exige um plugin ou um agendador | Não | Não. Basta uma pasta de notas Markdown; o [Ebi Workspace](../console.md#optional-ebi-workspace) pode fornecer uma |

## Ver o que precisa de você agora

**Goals that need you now** fica no topo da tela Goals e aparece na página inicial do Secretary. Mostra até três metas, por que cada uma está ali e um passo que a faz avançar. Na tela Goals, as demais ficam em **more**. Filtrar por área oculta esta seção. A lista vem dos seus registros, por regras fixas. Ela nunca usa IA e nunca inicia trabalho por conta própria.

| O que ela percebe | O que o primeiro botão faz |
|---|---|
| O prazo da meta venceu | Editar a meta |
| Um marco passou da data, ou um registro é mais antigo que as conversas dele | Atualizar os registros da meta com IA, após uma confirmação. Na lista simples, um marco atrasado pede à IA um próximo passo em vez disso |
| Uma tarefa está atrasada | Executá-la, pedir os passos ou abrir a conversa dela |
| Uma conversa terminou, mas a tarefa dela continua pendente | Marcar a tarefa como concluída, sem IA |
| Todas as conversas de uma meta do Console terminaram | Planejar o próximo passo ou marcar a meta como alcançada |
| Nenhuma conversa vinculada avançou em 14 dias, ou nada foi iniciado | Iniciar a próxima tarefa ou pedir à IA um próximo passo. Em uma meta do Console, abrir a conversa parada ou planejar com a IA |
| Falta a próxima ação, os critérios de conclusão, o valor de uma métrica ou uma data | Escrever o que falta ou definir com a IA |

Escolha **Later** para adiar uma meta por 7 dias, ou por 30 dias quando falta alguma informação ou um registro está desatualizado. Ela volta antes se as datas, tarefas ou conversas mudarem. Depois que você inicia um trabalho por um cartão, a meta só pode aparecer de novo após três dias.

Se a sua pasta de notas tiver uma [fila de entrega](../workspace-delivery.md), a seção também informa quantas atualizações de notas ainda não chegaram, quantas pararam e precisam de verificação, e desde quando. Até que cheguem, esta tela mostra o texto antigo. Consulte essas informações antes de iniciar a mesma atualização de novo.

Marcos, tarefas e métricas precisam de uma nota de metas. As duas verificações que comparam notas com conversas também precisam do layout de árvore de metas. As tarefas atrasadas têm uma lista própria na página inicial do Secretary, por isso essa página não as inclui aqui.

## Dedicar tempo às suas metas

**🧭 Take time with your goals**, no topo da tela Goals, abre uma conversa sobre as próprias metas: o que você já fez, o que está em andamento, o que vem a seguir e se cada meta ainda é a certa. O menu, as listas e os controles da thread desaparecem, e as outras threads não emitem som nessa janela.

A IA lê primeiro os seus registros e depois faz uma pergunta por vez. Ela é instruída a não iniciar nenhum outro trabalho. Um bug, uma tarefa ou uma ideia que surja vai para uma lista de itens deixados de lado, mesmo que você peça na hora. O relay também se recusa a abrir threads filhas a partir desta conversa. A regra sobre edições é uma instrução para a IA, não um bloqueio técnico.

Você pode manter uma meta como está, registrar o progresso ou alterar, adicionar, pausar ou abandonar uma meta. A IA mostra o texto de antes e o de depois e o grava na sua nota de metas quando você concorda. Para metas guardadas só pelo Console, ela fornece o texto para você inserir com **Edit**.

Quando você diz que quer parar, a IA faz um resumo e pergunta se deve registrar a lista de itens deixados de lado. Depois disso, **✅ End this session** marca a conversa como concluída. **✕ Full console** (ou Esc) volta à tela normal sem encerrá-la. Até você encerrá-la, o botão em Goals mostra **🧭 Continue the last session**, e **Start afresh** abre uma nova.

Se quiser um relatório escrito com propostas em vez de uma conversa, use [Review goals with AI](#rever-as-prioridades).

## Abrir e configurar as metas

Escolha **🧭 Goals** no topo do menu, pressione **g → o** ou acesse `/#goals`. Os links antigos para `/#page/goals-preview` e as preferências salvas no navegador continuam funcionando. Se a URL não indicar uma visualização, o Console abre o quadro inicial escolhido. Se você não escolheu um quadro ou ele estiver indisponível, o Console abre as metas.

### Comece só com o Console

1. Em **Console goals**, escolha **＋ Add goal**. Digite algo que você quer alcançar ao longo de meses ou anos, como saberá que chegou lá e, se quiser, um prazo. Por exemplo, “A TI do escritório funciona sem mim” está concluída quando “Tiro duas semanas de folga e ninguém precisa me ligar.”

   ![O formulário Add goal: um título e como será o resultado quando a meta estiver alcançada](../images/guide/en/goal-add.png)
2. Escolha **Save**. Qualquer pessoa que use este Console pode ver e editar essas metas. Salvar não inicia nenhum trabalho de IA. Depois de uma reinicialização, abra as metas novamente para ver os mesmos registros no banco de dados de configurações do Console.

   ![Três metas do Console, cada uma com Edit, Mark achieved, Talk to AI e Plan with AI](../images/guide/en/goals-console.png)
3. Escolha **Plan with AI** e confirme para iniciar uma conversa com suas permissões e sua cota habituais. O prompt inclui o título e os critérios de conclusão e pede um plano antes de agir. Essa instrução não restringe as ferramentas.

   ![Plan with AI abre uma conversa que propõe um plano e aguarda aprovação](../images/guide/en/goal-plan-thread.png)

   Para fazer uma pergunta ou dar uma instrução própria, use **💬 Talk to AI**. Sua mensagem é enviada com o título e os critérios de conclusão.

   ![Talk to AI: escreva sua própria pergunta sobre a meta e inicie a conversa](../images/guide/en/goal-talk.png)

   Expanda a meta (▸) para ver e reabrir as conversas vinculadas. A linha informa quantas terminaram e sinaliza um prazo vencido. A contagem é atividade, não progresso: só você marca a meta como alcançada. Quando a meta já tem uma conversa vinculada, **Plan with AI** passa a ser **Plan the next step with AI**. Ele fornece à nova conversa os títulos de até dez conversas concluídas.

   ![Uma meta expandida lista as conversas iniciadas a partir dela](../images/guide/en/goals-console-linked.png)
4. Use **Edit** para revisar o registro. Confirme **Mark achieved** quando os critérios forem atendidos. **Reopen** desfaz essa alteração. Se uma ação estiver desatualizada, atualize a página antes de tentar de novo.

O quadro aceita 100 metas do Console, incluindo as concluídas, com títulos de até 160 caracteres e critérios de até 480. Cada meta mostra até dez conversas vinculadas. Mantenha o banco de dados de configurações ao atualizar. Não é preciso Workspace, cofre, agendador nem a prévia de Board pages.

Para verificar se ainda há trabalho pendente depois de marcar metas como alcançadas, execute a
[verificação de consistência das metas](../routines.md#check-a-goal-without-starting-ai) em Automation.

### Conectar um Workspace opcional

As metas existentes do Console continuam em sua própria seção. Conectar uma nota nunca as copia nem as mescla. As seções seguintes descrevem as metas armazenadas em uma nota.

Configure o Ebi Workspace. Se o Console já estava em execução, abra **Ebi Workspace** e escolha **Check connection**. Depois, informe o caminho da [nota de metas](../console.md#goals) no cofre. **＋ Add goal** grava a meta nessa nota. Para filtrar por área, agrupe os números das metas no início da nota.
Cada título `###` é uma meta. As linhas **Done when**, **Due**, **Metric** e **Projects** são lidas pelo rótulo.

![Uma nota de metas: cada título é uma meta com as linhas Done when, Due, Metric e Projects](../images/guide/en/note-viewer.png)

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Confira os grupos depois de renumerar as metas. Selecione **All** para voltar ao relatório geral da IA.

## Definir os critérios de conclusão

**Goals and outcomes** aparece primeiro e segue a ordem da nota. Até as metas com métricas mostram os critérios que você escreveu. Use **Open** para ler o texto completo. Selecione **Edit** no painel de detalhes, digite os critérios e selecione **Save changes**. Alterar o prazo substitui todo o campo, inclusive as anotações.

![Goals and outcomes de uma nota de metas, abaixo de AI review and next steps](../images/guide/en/goals-note-board.png)

Para pedir ajuda, escolha **Open** → **Refine with AI**. Uma nova conversa mostra o texto atual e a proposta de alteração. Se a métrica contiver `?`, use **Review metric with AI**. Aprove as alterações na conversa.

## Delegar e acompanhar o trabalho

**💬 Talk to AI** em uma meta abre uma mensagem vazia para ela. Envie uma pergunta ou uma instrução para iniciar uma conversa vinculada a essa meta. Se o quadro for atualizado enquanto você escreve, o rascunho ainda pode ser enviado.

Goals e Focus compartilham o campo de entrada. Escolha um espaço de trabalho ou mantenha a atribuição automática. Você também pode fixar a tarefa, anexar arquivos e selecionar uma meta. Ao alternar entre as duas telas, o campo mantém o rascunho, os anexos e a meta selecionada. Se não quiser mais vincular a tarefa à meta, desmarque a meta antes de enviar.

Marque **AI starts right away** para iniciar o trabalho ou deixe a opção desmarcada para salvar a tarefa como pendente. Pressione Ctrl+Enter (⌘+Enter no Mac) para enviar. Se o envio falhar, o rascunho fica no campo para você tentar de novo.
Cada linha do Focus mostra a meta correspondente e um seletor para alterá-la.

![Focus: o campo de entrada e cada conversa com sua meta](../images/guide/en/focus-goals.png)

No cabeçalho da conversa, selecione uma meta, **No goal** para impedir a atribuição automática ou **Automatic** para voltar a usar o projeto e as demais regras. Responda aos cartões abaixo dos critérios de cada meta ou em **Unlinked decisions**.

![Uma meta aberta: critérios de conclusão, próximo marco, projeto e próximas ações](../images/guide/en/goal-detail.png)

Abra **Projects and decisions** na meta para ver marcos e tarefas pendentes. Edite a situação ou o pedido em **Check or delegate** e selecione **Send to AI** para iniciar uma conversa do projeto. Confirme **Check with AI** para comparar registros e conversas em uma nova conversa. **Open milestone note** aparece quando é possível identificar o projeto.

**Next actions** destaca três tarefas. Expanda **more · by project** e escolha um projeto para trabalhar em qualquer uma das linhas restantes. Em listas longas, use **Next** e **Previous** para mudar de página. Em cada linha, você pode alterar o prazo, confirmar a conclusão ou abrir uma conversa existente. Se os dados mudarem durante a edição, atualize a página.

Ao iniciar uma conversa, 🧑 solicita apenas a preparação e ⏳ pede um rascunho de lembrete. Você pode delegar as demais tarefas à IA. A marca de responsável tem prioridade. Essas instruções orientam o agente e não alteram as permissões das ferramentas. Depois de realizar a tarefa que cabe a você, marque a tarefa original como concluída. O Secretary agrupa as tarefas pendentes em atrasadas, para hoje, para os próximos sete dias e para mais tarde ou sem data.

## Alternar o layout

A [árvore de metas](../adr/0042-build-the-goal-tree-from-the-workspace-folders.md) é o layout padrão para as metas armazenadas em uma nota. Use **Use flat list** ou **Use goal tree** abaixo das ferramentas de atividade para mudar o layout compartilhado. Alternar a visualização preserva a nota, os metadados das pastas e os vínculos existentes. Alterações explícitas de atribuição podem gravar uma linha `goal:` no `AGENTS.md` ou no `status.md` de uma pasta.

A configuração original `console.preview.goal_tree` e o endpoint `/console/api/preview/goal-tree` continuam funcionando. Um `CCDB_CONSOLE_GOAL_TREE=1` explícito força a árvore. Caso contrário, prevalece a escolha salva de ativar ou desativar. Sem escolha salva, `CCDB_CONSOLE_GOAL_TREE=0` seleciona a lista simples. Para desfazer um layout forçado, remova a variável, reinicie e escolha a visualização desejada.

## Interpretar os números

Selecione uma contagem para ver as conversas em andamento, as concluídas nesta semana (estimativa pelas conversas concluídas atualizadas desde segunda-feira) ou as decisões pendentes. **Thread activity and tools** mostra a proporção de conversas vinculadas a metas entre aquelas em que você escreveu nos últimos 7 e 30 dias. As [conversas sobre as próprias metas](#dedicar-tempo-às-suas-metas) ficam de fora. As contagens não medem horas trabalhadas nem progresso.
Em **Projects and conversations**, cada meta mostra em quantas conversas você escreveu nos últimos 7 e 30 dias, quantas avançaram só com a IA e o progresso dos marcos.
Uma meta com **You 7d 0 · 30d 0** não recebeu nenhuma atenção sua: decida se vai começá-la, pausá-la ou abandoná-la.

Com o [importador local opcional](../../examples/monthly/README.md), **Monthly results** mostra nos detalhes os resultados mensais por fonte e uma linha de meta opcional. Expanda um mês para ver o período coberto e os valores. Quem pode ler a meta também pode ver os resultados.

## Atualizar o progresso e as tarefas

Na árvore de metas, escolha **Reconcile all goals** em **AI review and next steps**. Confirme para iniciar a atualização. Ela abrange todas as metas, inclusive as ocultas por filtros. A IA usa logs, conversas e repositórios para atualizar as notas do espaço de trabalho. Durante a atualização, selecione **Open goals reconciliation** para acompanhar a mesma conversa.

Para limitar a atualização a um único eixo, contexto ou pasta, selecione **Update** na linha correspondente e confirme.

Quando algo precisa da sua decisão, a IA é instruída a fazer no máximo cinco perguntas em um único cartão de decisão, começando pelas que travam mais trabalho. Ela adiciona as demais às notas do projeto como tarefas 🧑 com opções e uma recomendação. No máximo duas recebem a mesma data, a partir de amanhã, para que apareçam junto com o seu trabalho diário. A ação **Check** da árvore pergunta da mesma forma.

## Rever as prioridades

Em **Manage goals** (ou **AI review and next steps** quando as sugestões não estiverem disponíveis), confirme **Review goals with AI** para iniciar uma revisão entre projetos usando sua cota habitual de IA. O agente consulta os registros e propõe alterações na nota. Aprove, recuse ou peça ajustes nessa conversa. O agente confere a aprovação e faz as edições ali.

O quadro mostra os relatórios preparados nas conversas do Console para essa tela, com data e hora. Editar a nota oculta o relatório geral anterior. Aparecem até três relatórios de acompanhamento diário, do mais recente ao mais antigo. Se as últimas 40 mensagens de uma conversa não incluírem uma resposta adequada, consulte a conversa original.

A seção recolhida **Dates and focus** lista até duas metas ativas. Primeiro vêm prazos ou inícios sugeridos nos próximos sete dias, depois o foco registrado e por fim datas vencidas. Se o próximo marco se chamar `7 consecutive days`, conte para trás incluindo o dia do prazo. Confira se o trabalho já começou.

Quando a triagem automática está disponível e **While open** está selecionado, abrir Goals usa a mesma IA e a cota habitual para revisar todas as metas ativas em conjunto, mesmo com filtros na tela. A IA recebe títulos, focos, critérios de conclusão, datas e restrições, trechos de métricas (incluindo observações mensais parciais), próximos marcos e trechos de até três tarefas relacionadas por meta. As sugestões e os horários das análises ficam na memória até a reinicialização. Por padrão, as revisões são manuais. As preferências salvas têm prioridade. A primeira sugestão visível aparece acima da lista. As sugestões nunca são executadas automaticamente. Durante a espera ou se não houver sugestões disponíveis, o quadro exibe os registros. Use `CCDB_CONSOLE_GOAL_ADVICE=0` para desativar as sugestões.

Selecione **Discuss suggestion** para editar a mensagem antes de iniciar uma conversa vinculada à meta. Se a sugestão for atualizada enquanto você digita e a conversa continuar vinculada à mesma meta, você ainda poderá enviar a mensagem editada.

Se a sugestão desaparecer ou a meta mudar e o formulário exibir **Not sent**, o rascunho ficará na caixa de diálogo. Copie o rascunho antes de fechar a caixa. Confira a sugestão mais recente e a meta correspondente. Se a opção **Discuss suggestion** estiver disponível, abra-a novamente e cole o rascunho.

### Escolher quando revisar

Abra **Review settings** ao lado de **Review now** em **AI review and next steps** (ou abaixo da primeira sugestão). As configurações valem para todo o Console e persistem após a reinicialização.

![Review settings: modo de revisão automática, intervalo, horário de início e gatilhos em segundo plano](../images/guide/en/goals-review-settings.png)

**While open** verifica se é hora de revisar quando o quadro é exibido, normalmente a cada 24 horas. **Off** permite apenas revisões manuais. **On · background** usa a cota habitual de IA mesmo com o navegador fechado. Escolha um intervalo de 15 minutos a 24 horas e, se quiser, defina um horário diário de início na hora local do servidor. Salve as configurações no idioma desejado para as sugestões agendadas. A primeira verificação em segundo plano ocorre no próximo ciclo do Workspace, normalmente em até um minuto. Nos modos automáticos, se a revisão falhar ou ficar incompleta, haverá nova tentativa após 15 minutos.

Em segundo plano, você também pode acionar uma revisão ao concluir uma conversa vinculada ou responder a um cartão de decisão vinculado no Console. Eventos ocorridos no intervalo de um minuto são agrupados. A revisão usa registros atualizados e tipos de evento sem encaminhar o texto da resposta. **Last review** indica quando foi obtido o último resultado completo. **Next review** mostra o início previsto, que pode ser antecipado após alguma atividade. **Review now** ignora o intervalo e aproveita a revisão em andamento, se houver. As revisões não iniciam tarefas nem editam notas.

### Informar à IA o que mudou

Use **Share an update** em uma meta ativa para substituir a última atualização datada (até 500 caracteres) e repetir a revisão. Para removê-la, apague o texto e salve. O texto é compartilhado neste Console, salvo nas configurações e incluído nas próximas revisões dessa meta. Seu cofre permanece intacto.

Para trabalhar no próprio registro, escolha **Open → Related notes and AI**. Abra a nota de metas, o status de um projeto ou o AGENTS.md de um contexto. Com **Ask AI** no visualizador, o envio da mensagem inicia uma conversa com a nota como contexto. Você também pode continuar em uma conversa iniciada a partir da nota.

## Ativar o acompanhamento diário

As metas funcionam com **Board pages** desativado. Nenhum agendamento começa sozinho. Para usar o acompanhamento diário opcional, selecione o layout de árvore, ative **Board pages** nas prévias para desenvolvedores e confirme **Enable daily follow-up** em uma meta elegível com critérios de conclusão. A pesquisa diária e a criação de rascunhos usam as permissões e a cota habituais. Mudar para a lista simples ou desativar Board pages pausa as execuções.
