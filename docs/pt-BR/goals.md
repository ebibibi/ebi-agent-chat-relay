# Metas no Console

## Abrir e configurar as metas

Escolha **🧭 Goals** no topo do menu, pressione **g → o** ou acesse `/#goals`. Os links antigos para `/#page/goals-preview` e as preferências salvas no navegador continuam funcionando. Se a URL não indicar uma visualização, o Console abre o quadro inicial escolhido. Se você não escolheu um quadro ou ele estiver indisponível, o Console abre as metas.

Configure o Ebi Workspace e informe o caminho da [nota de metas](../console.md#goals) no cofre. **＋ Add goal** grava a meta nessa nota. Para filtrar por área, agrupe os números das metas no início da nota.

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Confira os grupos depois de renumerar as metas. Selecione **All** para voltar ao relatório geral da IA.

## Definir os critérios de conclusão

**Goals and outcomes** aparece primeiro e segue a ordem da nota. Até as metas com métricas mostram os critérios que você escreveu. Use **Open** para ler o texto completo. Selecione **Edit** no painel de detalhes, digite os critérios e selecione **Save changes**. Alterar o prazo substitui todo o campo, inclusive as anotações.

Para pedir ajuda, escolha **Open** → **Refine with AI**. Uma nova conversa mostra o texto atual e a proposta de alteração. Se a métrica contiver `?`, use **Review metric with AI**. Aprove as alterações na conversa.

## Delegar e acompanhar o trabalho

Goals e Focus compartilham o campo de entrada. Escolha um espaço de trabalho ou mantenha a atribuição automática. Você também pode fixar a tarefa, anexar arquivos e selecionar uma meta. Ao alternar entre as duas telas, o campo mantém o rascunho, os anexos e a meta selecionada. Se não quiser mais vincular a tarefa à meta, desmarque a meta antes de enviar.

Marque **AI starts right away** para iniciar o trabalho ou deixe a opção desmarcada para salvar a tarefa como pendente. Pressione Ctrl+Enter (⌘+Enter no Mac) para enviar. Se o envio falhar, o rascunho fica no campo para você tentar de novo.

No cabeçalho da conversa, selecione uma meta, **No goal** para impedir a atribuição automática ou **Automatic** para voltar a usar o projeto e as demais regras. Responda aos cartões abaixo dos critérios de cada meta ou em **Unlinked decisions**.

Abra **Projects and decisions** na meta para ver marcos e tarefas pendentes. Edite a situação ou o pedido em **Check or delegate** e selecione **Send to AI** para iniciar uma conversa do projeto. Confirme **Check with AI** para comparar registros e conversas em uma nova conversa. **Open milestone note** aparece quando é possível identificar o projeto.

**Next actions** destaca três tarefas. Expanda **more · by project** e escolha um projeto para trabalhar em qualquer uma das linhas restantes. Em listas longas, use **Next** e **Previous** para mudar de página. Em cada linha, você pode alterar o prazo, confirmar a conclusão ou abrir uma conversa existente. Se os dados mudarem durante a edição, atualize a página.

Ao iniciar uma conversa, 🧑 solicita apenas a preparação e ⏳ pede um rascunho de lembrete. Você pode delegar as demais tarefas à IA. A marca 🧑 de tarefa pessoal tem prioridade. Essas instruções orientam o agente e não alteram as permissões das ferramentas. Depois de realizar a tarefa que cabe a você, marque a tarefa original como concluída. O Secretary agrupa as tarefas pendentes por prazo em quatro grupos: atrasadas, para hoje, para os próximos sete dias e para mais tarde ou sem data.

## Interpretar os números

Selecione uma contagem para ver as conversas em andamento, as concluídas nesta semana (estimativa pelas conversas concluídas atualizadas desde segunda-feira) ou as decisões pendentes. **Thread activity and tools** mostra a proporção de conversas vinculadas a metas entre aquelas em que você escreveu nos últimos 7 e 30 dias. As contagens não medem horas trabalhadas nem progresso.

Com o [importador local opcional](../../examples/monthly/README.md), **Monthly results** mostra nos detalhes os resultados mensais por fonte e uma linha de meta opcional. Expanda um mês para ver o período coberto e os valores. Quem pode ler a meta também pode ver os resultados.

## Atualizar o progresso e as tarefas

Com a [prévia da árvore de metas](../console.md#goal-tree-preview) ativada, selecione **Reconcile all goals** em **AI review and next steps**. Um toque inicia a atualização sem pedir confirmação. Ela abrange todas as metas, inclusive as ocultas por filtros. A IA usa logs, conversas e repositórios para atualizar as notas do espaço de trabalho. Durante a atualização, selecione **Open goals reconciliation** para acompanhar a mesma conversa.

Para limitar a atualização a um único eixo, contexto ou pasta, selecione **Update** na linha correspondente e confirme.

## Rever as prioridades

Em **Manage goals** (ou **AI review and next steps** quando as sugestões não estiverem disponíveis), confirme **Review goals with AI** para iniciar uma conversa de revisão entre projetos usando sua cota habitual de IA. O agente consulta os registros e propõe alterações na nota. Aprove, recuse ou peça ajustes nessa conversa. O agente confere a aprovação e faz as edições.

O quadro mostra os relatórios preparados nas conversas do Console para essa tela, com data e hora. Editar a nota oculta o relatório geral anterior. Aparecem até três relatórios de acompanhamento diário, do mais recente ao mais antigo. Se as últimas 40 mensagens de uma conversa não incluírem uma resposta própria para exibição, consulte a conversa original.

A seção recolhida **Dates and focus** lista até duas metas ativas. Primeiro vêm prazos ou inícios sugeridos nos próximos sete dias, depois prioridades registradas e por fim datas vencidas. Se o nome do próximo marco incluir `7 consecutive days`, a contagem regressiva inclui o dia do prazo. Confira se o trabalho já começou.

Quando a triagem automática está disponível, abrir Goals usa a mesma IA e a cota habitual para revisar todas as metas ativas em conjunto, mesmo com filtros na tela. A IA recebe títulos, focos, critérios de conclusão, datas e restrições, trechos de métricas (incluindo observações mensais parciais), próximos marcos e trechos de até três tarefas relacionadas por meta. As sugestões e os horários das análises ficam na memória até a reinicialização. Por padrão, ao visualizar o quadro após 24 horas, você solicita uma nova revisão. A primeira sugestão visível aparece acima da lista. As sugestões nunca são executadas automaticamente. Durante a espera ou se não houver sugestões disponíveis, o quadro exibe os registros. Use `CCDB_CONSOLE_GOAL_ADVICE=0` para desativar as sugestões.

Selecione **Discuss suggestion** para editar a mensagem antes de iniciar uma conversa vinculada à meta. Se a sugestão for atualizada enquanto você digita e a conversa continuar vinculada à mesma meta, você ainda poderá enviar a mensagem editada.

Se a sugestão desaparecer ou a meta mudar e o formulário exibir **Not sent**, o rascunho ficará na caixa de diálogo. Copie o rascunho antes de fechar a caixa. Confira a sugestão mais recente e a meta correspondente. Se a opção **Discuss suggestion** estiver disponível, abra-a novamente e cole o rascunho.

### Escolher quando revisar

Abra **Review settings** abaixo da primeira sugestão. As configurações valem para todo o Console e persistem após a reinicialização. **While open** mantém o comportamento padrão. **Off** permite apenas revisões manuais. **On · background** usa a cota habitual de IA mesmo com o navegador fechado. Escolha um intervalo de 15 minutos a 24 horas e, se quiser, defina um horário diário de início na hora local do servidor. Salve as configurações no idioma desejado para as sugestões agendadas. A primeira verificação em segundo plano ocorre no próximo ciclo do Workspace, normalmente em até um minuto. Nos modos automáticos, se a revisão falhar ou ficar incompleta, haverá nova tentativa após 15 minutos.

Em segundo plano, você também pode acionar uma revisão ao concluir uma conversa vinculada ou responder a um cartão de decisão vinculado no Console. Eventos ocorridos no intervalo de um minuto são agrupados. A revisão usa registros atualizados e tipos de evento sem encaminhar o texto da resposta. **Last review** indica quando foi obtido o último resultado completo. **Next review** mostra o início previsto, que pode ser antecipado após alguma atividade. **Review now** ignora o intervalo e aproveita a revisão em andamento, se houver. As revisões não iniciam tarefas nem editam notas.

### Informar à IA o que mudou

Use **Share an update** em uma meta ativa para substituir a última atualização datada (até 500 caracteres) e repetir a revisão. Para removê-la, apague o texto e salve. O texto é compartilhado neste Console, salvo nas configurações e incluído nas próximas revisões dessa meta. Seu cofre permanece intacto.

Para trabalhar no próprio registro, escolha **Open → Related notes and AI**. Abra a nota de metas, o status de um projeto ou o AGENTS.md de um contexto. Com **Ask AI** no visualizador, o envio da mensagem inicia uma conversa com a nota como contexto. Você também pode continuar em uma conversa iniciada a partir da nota.

## Ativar o acompanhamento diário

As metas funcionam mesmo com **Board pages** desativado nas prévias para desenvolvedores. **Goal tree** mostra a hierarquia de pastas. Nenhum agendamento começa sozinho. Ative as duas prévias e confirme **Enable daily follow-up** em uma meta elegível com critérios de conclusão. A pesquisa diária e a criação de rascunhos usam as permissões e a cota habituais. Desativar qualquer uma das prévias pausa as execuções.
