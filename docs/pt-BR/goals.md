# Metas no Console

## Abrir e configurar as metas

Escolha **🧭 Goals** no topo do menu, pressione **g → o** ou acesse `/#goals`. Os links antigos para `/#page/goals-preview` e as preferências salvas no navegador continuam funcionando. Se a URL não indicar uma visualização, o Console abre o quadro inicial escolhido. Se você não escolheu um quadro ou ele estiver indisponível, o Console abre as metas.

Configure o Ebi Workspace e informe o caminho da [nota de metas](../console.md#goals) no cofre. **＋ Add goal** grava a meta nessa nota. Para filtrar por área, agrupe os números das metas no início da nota.

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Confira os grupos depois de renumerar as metas. Selecione **All** para voltar ao relatório geral da IA.

## Definir os critérios de conclusão

**Goals and outcomes** aparece primeiro e segue a ordem da nota. Até as metas com métricas mostram os critérios que você escreveu. Use **Open** para ler o texto completo. Em **Edit goal**, digite os critérios e selecione **Save changes**. Alterar o prazo substitui todo o campo, inclusive as anotações.

Para pedir ajuda, escolha **Open** → **Refine with AI**. Uma nova conversa mostra o texto atual e a proposta de alteração. Se a métrica contiver `?`, use **Review metric with AI**. Aprove as alterações na conversa.

## Delegar e acompanhar o trabalho

Use o mesmo campo de entrada do Focus. Escolha um espaço de trabalho ou mantenha a atribuição automática. Se quiser, fixe a tarefa ou anexe arquivos. Depois, pressione Ctrl+Enter (⌘+Enter no Mac). Ative o início imediato para delegar a tarefa à IA ou deixe essa opção desativada para salvá-la como pendente. Se escolher uma meta, a nova conversa ficará vinculada a ela. No cabeçalho da conversa, selecione uma meta, **No goal** para impedir a atribuição automática ou **Automatic** para voltar a usar o projeto e as demais regras. Responda aos cartões abaixo dos critérios de cada meta ou em **Unlinked decisions**.

Abra **Projects and decisions** na meta para ver marcos e tarefas pendentes. Edite a situação ou o pedido em **Check or delegate** e selecione **Send to AI** para iniciar uma conversa do projeto. Confirme **Check with AI** para comparar registros e conversas em uma nova conversa. **Open milestone note** aparece quando é possível identificar o projeto.

Os detalhes mostram as três primeiras tarefas. Consulte até mais 500 agrupadas por projeto. Confira a tarefa antes de confirmar **Done**. Nas suas tarefas, **Ask for steps** pede apenas a preparação. Também é possível iniciar pelo Secretary tarefas das metas que ninguém começou.

## Interpretar os números

Selecione uma contagem para ver as conversas em andamento, as concluídas nesta semana (estimativa pelas conversas concluídas atualizadas desde segunda-feira) ou as decisões pendentes. **Thread activity and tools** mostra a proporção de conversas vinculadas a metas entre aquelas em que você escreveu nos últimos 7 e 30 dias. As contagens não medem horas trabalhadas nem progresso.

Com o [importador local opcional](../../examples/monthly/README.md), **Monthly results** mostra nos detalhes os resultados mensais por fonte e uma linha de meta opcional. Expanda um mês para ver o período coberto e os valores. Quem pode ler a meta também pode ver os resultados.

## Rever as prioridades

Em **AI review and next steps**, confirme **Review goals with AI** para iniciar uma conversa de revisão entre projetos usando sua cota habitual de IA. O agente consulta os registros e propõe alterações na nota. Aprove, recuse ou peça ajustes nessa conversa. O agente confere a aprovação e faz as edições.

O quadro mostra os relatórios preparados nas conversas do Console para essa tela, com data e hora. Editar a nota oculta o relatório geral anterior. Aparecem até três relatórios de acompanhamento diário, do mais recente ao mais antigo. Se as últimas 40 mensagens de uma conversa não incluírem uma resposta própria para exibição, consulte a conversa original.

A seção recolhida **Dates and focus** lista até duas metas ativas. Primeiro vêm prazos ou inícios sugeridos nos próximos sete dias, depois prioridades registradas e por fim datas vencidas. Se o nome do próximo marco incluir `7 consecutive days`, a contagem regressiva inclui o dia do prazo. Confira se o trabalho já começou.

Quando a triagem automática está disponível, abrir as metas usa a mesma IA e a cota habitual para sugerir um próximo passo por prioridade. A IA recebe o título da meta, o próximo projeto e marco, datas e trechos de até três tarefas desse projeto. Na falta de projeto, usa o foco registrado. As sugestões ficam na memória por uma hora e nunca são executadas automaticamente. Durante a espera ou em caso de falha, aparecem os registros. Use `CCDB_CONSOLE_GOAL_ADVICE=0` para desativar as sugestões.

## Ativar o acompanhamento diário

As metas funcionam mesmo com **Board pages** desativado nas prévias para desenvolvedores. **Goal tree** mostra a hierarquia de pastas. Nenhum agendamento começa sozinho. Ative as duas prévias e confirme **Enable daily follow-up** em uma meta elegível com critérios de conclusão. A pesquisa diária e a criação de rascunhos usam as permissões e a cota habituais. Desativar qualquer uma das prévias pausa as execuções.
