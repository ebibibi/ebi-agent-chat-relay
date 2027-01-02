# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Um painel único para todos os seus agentes de programação.** Execute Claude Code, OpenAI Codex, modelos locais, pi e agentes AG-UI lado a lado — e converse com eles onde preferir: em um console web dedicado no computador ou celular (com login pelo Entra ID), no Discord ou no Microsoft Teams. Deixe um modelo mais potente coordenar o trabalho, delegue as tarefas operacionais a modelos mais baratos e intervenha só quando a decisão for sua.

**[English](../../README.md)** | **[日本語](../ja/README.md)** | **[简体中文](../zh-CN/README.md)** | **[한국어](../ko/README.md)** | **[Español](../es/README.md)** | **Português** | **[Français](../fr/README.md)**

![Ebi AI Console: um agente coordenador no Claude Opus orienta agentes filhos no Codex e em um modelo local](../images/readme/console-family.png)

<sub>Todas as capturas de tela deste README usam dados fictícios. Gere-as novamente com [`scripts/readme_screenshots.cjs`](../../scripts/readme_screenshots.cjs).</sub>

## Novidades da [6.3](../releases/v6.3.0.md)

**Toda manhã você pede a mesma coisa à IA. Deixe que ela comece sem você.** **🗓 Schedules** mostra em uma única tela o que será executado a seguir, o que falhou e todos os resultados, cada um a um toque da sua conversa.

![A tela Schedules: uma falha a verificar, o que será executado a seguir, os agendamentos e seus resultados](../images/schedules/schedules.png)

- **Comece com um modelo ou simplesmente peça.** Diga "todo dia útil às 9h, resuma as novas issues" em uma conversa, ou transforme em agendamento uma que deu certo. Os agentes sabem como fazer: a habilidade já vem incluída.
- **Todos os dias, em dias escolhidos, a cada poucas horas ou uma única vez.** Edite, pause, execute uma vez agora ou exclua ali mesmo.
- **As falhas não ficam escondidas.** O menu conta as que ninguém verificou.
- **Seus próprios comandos também.** Execute um script na hora certa, com limite de tempo, novas tentativas e log, sem IA. [Tarefas privadas](../private-jobs.md).
- **Tarefas padrão.** Ative a verificação de metas, ou **File notes** se você tiver o [Ebi Workspace](../console.md#optional-ebi-workspace) 2.5, que é opcional.
- **Não é preciso um servidor para começar.** Os agendamentos são executados enquanto seu computador está ativo, e o trabalho perdido é executado uma vez mais tarde. Para ser pontual todos os dias, [mantenha um computador ligado](../always-on.md). [Guia](../schedules.md).

## Novidades da [6.2](../releases/v6.2.0.md)

**As conversas anonimizadas agora funcionam com o Codex, com o login do ChatGPT que você já tem.** Sem chave de API e sem cobrança separada. Os nomes nos arquivos, na saída dos comandos e nos programas que o Codex escreve são substituídos no seu computador e restaurados na resposta. [Como funciona e quais são os limites](../anonymization.md#codex).

## Novidades da [6.1](../releases/v6.1.0.md)

**Você quer o melhor modelo para trabalhar nos documentos de um cliente, mas o nome do cliente não pode sair do seu computador.** Ative a 🛡️ anonimização de um contexto uma única vez. Em todas as conversas do Claude Code nesse contexto, os nomes são substituídos no seu computador antes que qualquer coisa vá para o modelo e são restaurados na resposta.

![Uma conversa com a anonimização ativada: o cabeçalho informa isso e o motivo, e o Console mostra os nomes reais](../images/guide/en/anonymize-conversation.png)

- **Mais do que a mensagem.** Os arquivos que o agente lê, a saída dos comandos e os argumentos das ferramentas também são cobertos. Seus arquivos, seus comandos e o Console mantêm os nomes reais.
- **Na sua CPU.** Sem GPU e sem nenhum outro serviço. Instale o detector uma única vez com `ccdb anonymize install` (cerca de 3 GB).
- **On, Off ou Inherit em cada contexto.** Você vê o estado e o motivo antes de enviar. Se não for possível executar a anonimização, nada é enviado. [Guia](../anonymize-contexts.md).
- **Conheça os limites.** A detecção pode deixar passar nomes, então adicione ao dicionário os que você conhece. Imagens, arquivos PDF, busca na web, servidores MCP e outros backends não ficam disponíveis nessas conversas; o Codex funciona com o próprio login do ChatGPT. [O que ela não protege](../anonymization.md#what-it-does-not-protect-1).

## Novidades da [6.0](../releases/v6.0.0.md)

**Você concluiu vinte threads hoje. Quantas delas aproximaram você do que importa?** Com agentes, é fácil fazer muita coisa, inclusive trabalho que não leva a lugar nenhum que importe para você. Use as [Metas](goals.md) para o que você quer que seja verdade daqui a seis meses, em alguns anos ou na sua vida, e confira se seus dias avançam nessa direção. Uma tarefa isolada não precisa de meta.

![Metas: a proporção das suas conversas que serviram a uma meta nos últimos 7 e 30 dias, e cada meta com seu projeto, marco e próxima ação](../images/guide/en/goals-activity.png)

- **🧭 Metas sem plugins.** Salve as metas e como será o resultado quando estiverem alcançadas, depois escolha **Plan with AI** ou **💬 Talk to AI**. As conversas iniciadas a partir de uma meta continuam vinculadas a ela. Não é preciso nenhum plugin nem agendador externo. [Comece só com o Console](goals.md#comece-só-com-o-console).
- **Veja quais metas precisam de você agora.** A tela Goals e a página inicial do Secretary mostram até três metas que pararam, passaram de uma data ou têm algo faltando, cada uma com o motivo e um próximo passo. Regras fixas as encontram, sem IA. [Como funciona](goals.md#ver-o-que-precisa-de-você-agora).
- **🧭 Dedique tempo às suas metas.** Repense as próprias metas com a IA em uma tela tranquila. Ela faz uma pergunta por vez e é instruída a não iniciar nenhum outro trabalho. [Como funciona](goals.md#dedicar-tempo-às-suas-metas).
- **Veja para onde foi sua atenção.** Conecte uma nota de metas, como a do [Ebi Workspace](../console.md#optional-ebi-workspace) opcional, para organizar as conversas sob suas metas, ver as proporções de 7 e 30 dias e identificar metas que não receberam nenhuma. **Review goals with AI** propõe no que focar ou o que deixar de lado nesta semana. Quem decide é você.
- **⚙️ Tarefas padrão.** Em **Schedules**, execute a [verificação de consistência das metas](../routines.md) uma vez ou todos os dias. Ela não faz chamadas a modelos. Os operadores podem registrar tarefas confiáveis; você pode executá-las, pausá-las e tentar de novo. [Guia](guide/automation.md#agendamentos-integrados-no-console).
- **📣 Destinos sociais por rede.** Escolha um idioma ou dois na mesma publicação e adicione suas próprias instruções para cada rede. [Guia](guide/features.md#publicar-em-redes-sociais-pela-captura-rápida).
- **ℹ️ About this Console** mostra a versão em execução, as notas de lançamento, o guia e o formulário de issues.
  Nele, **⏱ Load times** mostra quanto tempo o console leva para abrir e quais rotas da API estão lentas. [Guia](../console.md#how-long-the-console-takes).

Está atualizando a partir da 5.x? Leia as [etapas de atualização e reversão](../releases/v6.0.0.md#upgrade-from-5x).

## Por que usar o relay

| | |
|---|---|
| 🖥️ **Uma GUI feita para supervisionar agentes** | O Ebi AI Console mostra todas as threads dos agentes em uma tela, organizadas por *quem deve agir agora*. Ele indica o próximo passo e permite responder, anexar arquivos, trocar de modelo, pausar ou interromper tarefas — sem abrir um terminal. |
| 📱 **Vários frontends** | Discord, Microsoft Teams ou o console web dedicado — use um deles ou todos ao mesmo tempo em um único processo. Integre o relay ao tenant do Teams da sua equipe e entre no console com Entra ID, Google, qualquer provedor OIDC ou chaves de acesso. |
| 🔀 **Vários ambientes de agentes** | Claude Code, OpenAI Codex, um modelo local, a CLI do pi ou qualquer agente AG-UI — escolha um por conversa e troque no meio da thread. A conversa passa para o novo agente sem se perder. |
| 💸 **Vários agentes com controle de custos** | Um agente coordenador usa seu melhor modelo e delega tarefas a agentes filhos que usam modelos mais baratos ou com tarifa fixa. A triagem é executada no modelo mais barato que você tem. As assinaturas que você já paga fazem o trabalho. |
| 🛡️ **Paralelismo sem conflitos** | Cada sessão usa sua própria worktree do Git, acompanha o que as outras fazem e reserva os recursos que vai alterar. Dez agentes, um repositório e nenhum trabalho sobrescrito. |

---

<a id="whats-new-in-v5"></a>

## 🖥️ O Ebi AI Console — supervisione agentes sem precisar vigiar terminais

![Visualização Focus: o console seleciona a próxima ação e mostra a resposta preparada pelo agente](../images/readme/console-focus.png)

Executar vários agentes é fácil. O difícil é acompanhar todos eles. A primeira pergunta que o console responde é: **"O que eu faço agora?"**

- **Metas do Workspace** — Digite o pedido no mesmo campo que você usa no Focus. Selecione uma meta para vincular a tarefa a ela. Marque **AI starts right away** para iniciar o trabalho no envio ou deixe a opção desmarcada para salvar a tarefa como pendente. Escolha **Social destinations** em **⚙️ Settings**, na barra lateral, ou pela engrenagem ao lado de **Post to social networks**. Para cada rede, escolha um idioma ou dois na mesma publicação (como **English → Japanese**) e adicione suas próprias instruções com ✏️. O console lembra as configurações em todos os dispositivos. Marque a caixa para esta solicitação e confirme o texto original, a quantidade de anexos, os destinos, os idiomas e as instruções. Ao iniciar o trabalho, o agente usa as integrações existentes para publicar. Confira os resultados na thread. Em **Goals and outcomes**, responda aos cartões de decisão logo abaixo dos critérios de sucesso de cada meta. Selecione **All** no filtro de eixo para ver **Unlinked decisions** nas tarefas sem meta. Em **Goal tree**, escolha **Reconcile all goals** em **AI review and next steps**. Confirme para atualizar o progresso e as tarefas de todas as metas, mesmo em uma visualização filtrada. Selecione **Review goals with AI** e confirme para iniciar uma conversa usando sua cota normal de IA. O agente revisa o trabalho recente, sugere o que priorizar ou adiar e pede aprovação antes de editar sua nota de metas. O quadro mostra o relatório datado e um link para a conversa. Alterar a nota de metas oculta o relatório anterior que abrangia vários projetos. Se você ativar as revisões diárias, o quadro também mostrará até três relatórios diários recentes. Expanda **Dates and focus** para ver até duas metas ativas selecionadas pela data e pelo foco registrado, sem consultar a IA. Abra uma meta para ver os critérios de conclusão, o prazo, os marcos e as tarefas vinculadas do Workspace. Você pode abrir a thread de uma tarefa, delegá-la, marcá-la como concluída ou adicionar outra. Os painéis citados na nota aparecem como links. Os dados dos últimos 7 e 30 dias mostram a proporção de threads vinculadas a metas, sem medir tempo gasto ou progresso.
- **Visualização Focus** — um modelo barato, sem ferramentas, lê cada thread com atividade recente e preenche prioridade, prazo, próximo passo e se a tarefa exige um local específico (📍 escritório, casa). A próxima ação fica fixada no topo. Os valores definidos manualmente sempre prevalecem.
- **Modos de foco** — 🎯 abra uma thread em tela cheia ou 🔁 resolva as pendências uma a uma. Envie a resposta e a próxima thread se abrirá. A estimativa de tempo por item (⚡ rápido / ⏱ curto / 🧘 longo) permite resolver só os rápidos quando você tem cinco minutos.
- **Janela separada** — 🪟 mantenha uma thread em uma janela própria (em um segundo monitor, por exemplo) enquanto navega pelo console. Ela recebe atualizações em tempo real e envia mensagens como a janela principal.
- **Ordem por quem deve agir** — ❓ aguardando sua resposta, 👀 para revisar, 📋 tarefa sua, ⚠️ falhou, em execução, ociosa, concluída. Os agentes comunicam os resultados pelo relay e mantêm o quadro atualizado sem instruções adicionais. Um turno que termina sem um próximo passo recebe um único acompanhamento e, se isso não resolver, você recebe um cartão. Veja [Como um turno termina](../turn-endings.md).
- **Resposta em um toque** — quando um agente precisa de você, envia um cartão de decisão com opções que explicam exatamente o que vai acontecer, um campo para preencher (data, número…), múltipla escolha ou resposta livre, além de uma nota de uma linha. Um toque já vale como resposta completa, e o agente prossegue sem perguntar novamente. Responda no final da conversa ou no painel de situação. Ambas as visões mostram sua nota enquanto você digita. O relay aceita todos os cartões e corrige erros de formato. Os agentes usam `ccdb-ask` para enviá-los. Ver [docs/decision-cards.md](../decision-cards.md).
- **Ações na própria tela** — responda com anexos, visualize imagens, Markdown, HTML, CSV e logs na conversa, use o preenchimento automático de comandos de barra e skills, ⏸ pause, ■ interrompa ou ▶ retome trabalhos em execução.
- **Acompanhe os custos com antecedência** — o cabeçalho mostra as cotas de 5 horas e semanais de Claude e Codex, e cada thread mostra quanto da janela de contexto já está em uso (🧠 41%).
- **Capturar trabalho instantaneamente** — anote uma tarefa e um agente começa imediatamente, em uma conversa que o console possui (nenhum aplicativo de bate-papo necessário).
- **Pesquise, compartilhe e conclua em lote** — pesquise dentro das conversas, copie links e conclua várias threads de uma vez (concluir uma thread pai também conclui as filhas), ou confira [uma por uma](../console.md#confirming-completion-candidates-one-by-one), em tela cheia e com uma tecla ou um deslize, as que os agentes consideram concluídas. Você também pode [deixar a IA verificar](../console.md#letting-the-ai-check-and-complete) as threads paradas e as candidatas: ela conclui as que não têm nada pendente e diz o que falta nas demais.
- **[Páginas do quadro](../console-pages.md#board-pages-development-preview)** — ative **🧪 Development preview → 🧩 Board pages** para ver números, árvores, texto e links que agentes ou scripts publicam como JSON via `PUT /api/pages/{slug}/board`.
- **[Layout Kanban](../console.md#kanban-layout-development-preview)** — ative **🧪 Development preview → Kanban** para ver uma lista de trabalho em colunas por status, seção, projeto ou objetivo, e concluir ou adiar trabalhos direto no cartão.
- **[Cabeçalho compacto para celular](../console.md#compact-phone-header-development-preview)** — ative **🧪 Development preview → 📱 Compact phone header** para dar à lista mais espaço na tela do celular.
- **[Aparência Fluent 2](../console.md#fluent-2-appearance-development-preview)** — ative **🧪 Development preview → Fluent 2 appearance** para experimentar uma paleta escura neutra com seleção mais visível.
- **[Ask AI](../console.md#ask-ai-a-short-question-without-a-thread-development-preview)** — ative **🧪 Development preview → Ask AI** e pressione **Alt+Q** para fazer uma pergunta curta sem iniciar uma thread.
- **[Diagramas do draw.io](../drawio.md)** — conecte um editor draw.io hospedado por você para editar arquivos `.drawio` no console e pedir alterações à IA da thread (prévia de desenvolvimento).

<img src="../images/readme/console-mobile.png" alt="O console no celular" width="260" align="right">

**No seu telefone também.** Instale o console na tela inicial. No celular, a caixa de mensagem fica sempre ao alcance. Acompanhe seus agentes no trem, responda à pergunta que os impede de prosseguir e deixe-os continuar.

**Seguro por padrão.** O console sempre exige autenticação. Oferece chaves de acesso (WebAuthn) por padrão, login opcional com Microsoft Entra ID, Google ou qualquer provedor OIDC, Cloudflare Access e uma lista de e-mails permitidos. A API JSON em `/console/api` define o contrato. O cliente web incluído é um dos consumidores.

O console é opcional — nenhum serviço fica escutando sem configurar `CCDB_CONSOLE_PORT` — e também pode ser o seu único frontend: nenhuma conta Discord necessária (veja o [Início rápido](#-início-rápido--console-em-2-minutos)). Guia completo: [docs/console.md](../console.md).

<br clear="right">

---

<a id="whats-new-in-v4"></a>

## 📱 Vários frontends — Converse com seus agentes onde você já está

Onde você fala e qual agente funciona são duas escolhas independentes. Qualquer frontend funciona com qualquer agente, e um único processo do relay pode atender vários frontends ao mesmo tempo (`CCDB_FRONTENDS=discord,teams,console`), compartilhando sessões, agendador e API.

| Frontend × backend | Claude Code | OpenAI Codex | Local (Ollama etc.) | pi | AG-UI | Antigravity |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Ebi AI Console** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Discord** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Microsoft Teams** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Ebi AI Console** — a GUI dedicada mostrada acima, para computador e celular. Pode ser seu único frontend, sem precisar de conta de chat.
- **Discord** — uma thread por sessão, reações com emojis de status e comandos de barra. A maneira mais rápida de começar em um servidor pessoal.
- **Microsoft Teams** — Traga agentes para o locatário do Microsoft 365 da sua organização. Um pequeno receptor público aceita atividades do Bot Framework. O host privado das sessões busca essas atividades usando apenas conexões de saída, sem abrir portas de entrada na máquina dos agentes. [Guia de configuração](../teams-setup.md) · [modelo de segurança](../teams-relay.md).
- **Login com Entra ID** — além das chaves de acesso, o console permite entrar com Microsoft Entra ID, Google, qualquer provedor OpenID Connect ou Cloudflare Access, com acesso restrito aos endereços autorizados. [Autenticação do console](../console.md#optional-sign-in-with-google-entra-id-or-any-openid-connect-provider).

---

## 🔀 Vários ambientes de agentes — uma interface para todas as CLIs de agentes

O relay executa as **CLIs oficiais** como subprocessos, de modo que cada agente mantém suas próprias ferramentas, habilidades, memória e instruções do projeto. Você traz seus logins existentes; o relay nunca vê uma chave API.

- **Mudar por conversa** — `/backend`, `/model` e `/effort` (ou o selecionador acima da caixa de resposta) alteram o agente a partir do próximo turno. Listas de modelos são descobertas ao vivo, então um modelo lançado esta manhã é selecionável sem atualizar o relay.
- **Transfira a conversa sem recomeçar** — IDs de sessão não são portáteis entre CLIs, então quando você muda, o relay entrega a transcrição da conversa ao novo agente e continua.
- **Local quando importa** — O backend `local` executa o Codex com um modelo no seu hardware e se recusa a iniciar se a CLI ainda for entrar em contato com o fornecedor. `/ollama` gerencia os modelos.
- **Pergunte ao exterior, com segurança** — `/ask` envia uma pergunta anônima e isolada para um modelo externo.

Detalhes: [guia backend](../backends.md) · [backend local](../local-backend.md) · [pi](../pi-backend.md) · [AG-UI](../agui-backend.md) · [escalada](../escalation.md).

---

## 💸 Vários agentes com controle de custos

Nem todas as tarefas precisam do seu modelo mais caro. O relay permite que você decida **qual modelo pensa e qual digita**:

- **Configure o coordenador e os agentes filhos separadamente.** Uma conversa principal com Claude Opus, por exemplo, divide o trabalho e o delega a threads filhas no Codex, em um modelo menor do Claude ou em um modelo local. Defina os padrões das threads filhas globalmente ou por conversa principal diretamente no console.
- **O trabalho delegado permanece visível.** A conversa principal exibe o painel *Delegated work* com o status e o último relatório de cada agente filho. Você fala com o coordenador, que orienta os agentes filhos.
- **Espalhe a carga entre as assinaturas.** Claude e Codex têm quotas separadas. Executar o coordenador em um plano e os demais agentes no outro aproveita as duas assinaturas de preço fixo em paralelo sem esgotar uma delas. Os [Pools de contas](../account-pools.md) podem alternar logins, mas só contêm contas do próprio dono da instância — nunca encaminhe os turnos de uma pessoa pela licença de outra ([ADR-0013](../adr/0013-keep-the-relay-an-interface-layer.md)).
- **Tarefas de rotina no modelo mais barato.** A triagem do console usa o modelo mais barato do backend (Haiku no Claude, o mais barato do catálogo no Codex), em uma única chamada sem ferramentas.
- **Fixe um modelo para cada tarefa agendada.** Auditorias e resumos noturnos podem ser executados em um modelo pequeno, enquanto o trabalho interativo mantém o grande.
- **Um limite de concorrência que você pode mudar ao vivo** mantém o número de agentes em execução — e a conta — sob seu controle.

```text
Ship storefront v2.0              Claude Opus 5.5     manager: plans, reviews, asks you
 ├─ Implement checkout flow       Codex gpt-6.1-sol   running
 ├─ Write E2E tests               Codex gpt-6.1-sol   running
 ├─ Security review of PR #128    Codex gpt-6.1-sol   done
 └─ Update API reference          Local gpt-oss:120b  waiting for your review
```

---

## 🛡️ Sessões paralelas sem medo

Cada conversa é uma sessão de agente isolada e persistente. O relay fornece instruções de coordenação a cada sessão, independentemente do backend:

1. **Isolamento Worktree** — Cada sessão é orientada a criar uma árvore de trabalho git e nunca tocar no diretório de trabalho principal. Se o Workspace usa Git, o relay também [verifica as notas da sessão](../vault-guard.md) ao fim do turno. Se um turno deixar notas novas sem salvar ou sem entregar, o mesmo agente recebe uma única continuação automática para terminar de salvá-las. A conversa não mostra alertas do Git.
2. **Registro de sessão ativa** — As sessões podem ver quais outras estão em execução e onde.
3. **AI Lounge** — Um espaço compartilhado onde as sessões anunciam suas intenções e consultam avisos antes de operações que afetam outras sessões, como reinicializações ou pushes forçados.
4. **Reservas de recursos** — uma sessão reserva o repositório, a issue ou o arquivo que vai alterar. Uma segunda tentativa de reserva é recusada para evitar trabalho duplicado.

```
Thread A (feature)    ──→  Claude Code  (worktree-A)  ─┐
Thread B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Thread C (docs)       ──→  local model  (worktree-C)  ─┘    "A: auth refactor in progress"
                                                             "B: PR #42 review done (codex)"
                                                             "C: updating README"
```

Há ainda um **agendador** para trabalhos recorrentes de agentes, **esperas de CI** que liberam a vaga da sessão até o pipeline terminar, **retomada automática** após reinicializações, uma **REST API** para criar sessões e enviar mensagens a partir de scripts e da CI, e **ambientes de execução** (bubblewrap, containers, SSH) que colocam um limite de sistema operacional em torno do agente. Ver [O que você pode fazer](guide/features.md).

---

## ⚡ Início rápido — console em 2 minutos

Sem Discord, sem Teams e sem token de bot. Basta o console web. Você precisa do Python 3.12+, do [uv](https://docs.astral.sh/uv/) e de pelo menos uma CLI de agente em que já tenha feito login (`claude`, `codex`, …).

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

Por padrão, os agentes iniciam neste checkout, então também leem as instruções para desenvolvedores deste projeto. Para que trabalhem na sua própria pasta, crie-a e adicione `CCDB_WORKING_DIR=/path/to/folder` ao `.env`.

Abra <http://localhost:8100>, digite o código de configuração de uso único exibido no log, registre uma chave de acesso e anote sua primeira tarefa. Também quer usar o Discord? Execute `uv run ccdb setup` — O assistente lista seus canais e escreve `.env` para você. Passo a passo completo: **[Primeiros passos](guide/getting-started.md)**.

---

## 📚 Documentação

| Guia | O que há dentro |
|---|---|
| **[Primeiros passos](guide/getting-started.md)** | Configuração do bot do Discord, assistente de configuração, systemd, Cogs personalizados, configuração, modos de permissão e Microsoft Teams |
| **[O que você pode fazer](guide/features.md)** | Sessões paralelas, AI Lounge, reservas, comunicação entre sessões, ingestão API, troca de backend, pools de contas e sandboxes |
| **[Referência de recursos](guide/reference.md)** | Visão geral de todos os recursos — chat, coordenação, agendador, CI/CD, sessões, segurança |
| **[Automação, agendador e API REST](guide/automation.md)** | Receitas GitHub Actions, tarefas agendadas, auto-atualização, REST API |
| **[Agendamentos](../schedules.md)** · [Mantê-los em execução](../always-on.md) · [Tarefas privadas](../private-jobs.md) | Trabalho que começa sozinho: para a IA, seus próprios comandos e se você precisa de um computador sempre ligado |
| **[Arquitetura e contexto](guide/architecture.md)** | Integração dos componentes, filosofia de design, testes e histórico do projeto |
| [Ebi AI Console](../console.md) · [Backends](../backends.md) · [Configuração Teams](../teams-setup.md) | guias detalhados |
| [Segurança](../SECURITY.md) · [Ambientes de execução](../execution-environments.md) · [ADRs](../adr) | Por que as coisas são como são |

As execuções de ingestão via Discord mantêm `ccdb-answer.md` como anexo oficial da resposta e também fornecem uma cópia idêntica em `ccdb-answer.txt` para visualização em texto simples. No Console sem interface gráfica, a resposta fica disponível por consultas periódicas a `result_id`. Veja o [guia de ingestão API](guide/features.md) para mais detalhes.

---

## 🤝 Como contribuir — humanos e agentes bem-vindos

Este projeto é **escrito por agentes de IA e dirigido por um humano** — toda a base de código, testes e documentos vieram de Claude Code ([como](guide/architecture.md#como-este-projeto-foi-construído)) — Por isso, é um bom lugar para tentar contribuir com o seu próprio Claude Code ou Codex. PRs de humanos e de agentes são igualmente bem-vindos.

- 🌱 **Primeiro PR?** Escolha uma issue com a etiqueta [`good first issue`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/good%20first%20issue) ou [`help wanted`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/help%20wanted).
- 🌍 **Traduções** do README e dos guias (chinês, coreano, espanhol, português, francês) são sempre bem-vindas.
- 🐛 **Usa macOS ou Windows?** A produção roda no Linux. Seus [relatórios de bugs](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=bug_report.md) valem ouro.
- 💡 **Ideias** Envie uma [solicitação de recurso](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=feature_request.md).

Aceitamos pull requests externos e você não precisa assinar **nenhum DCO ou CLA**: as contribuições seguem a licença MIT, como o restante do projeto. Cada pull request fecha uma issue. A CI roda após a aprovação de um mantenedor e cada merge gera uma versão automaticamente.

A configuração é um comando (`uv sync --dev`). Leia **[CONTRIBUTING.md](CONTRIBUTING.md)** para conhecer o fluxo do fork ao lançamento. Relate problemas de segurança pelo [canal privado](../../.github/SECURITY.md), sem abrir issues.

---

## 👤 Sobre o autor

Construído por **Masahiko Ebisuda** ([@ebibibi](https://github.com/ebibibi)) — Microsoft MVP para Azure Hybrid & Windows Server por 14 anos consecutivos, que trabalha delegando para uma equipe de agentes de IA em vez de gerenciar pessoas. Este relay é a ferramenta que ele usa todos os dias para fazê-lo.

- 📺 YouTube: [胡田昌彦 / Windows, Azure, M365, 生成AI](https://www.youtube.com/@ebibibi) (em japonês, mais de 11 mil inscritos)
- 🌐 Site: [ebisuda.net](https://ebisuda.net)

---

## ⭐ Histórico de estrelas

Se o relay poupar tempo, uma estrela ajuda outras pessoas a encontrá-lo.

[![Gráfico do histórico de estrelas](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

*Antes Claude Code Discord Bridge e depois Claude & Codex Discord Bridge — Ver [ADR-0001](../adr/0001-adopt-ebi-agent-chat-relay.md). Cada identificador existente ainda funciona: o pacote é `claude-code-discord-bridge` e o comando é `ccdb`. Notas de lançamento: [v6.3.0](../releases/v6.3.0.md) · [v6.2.0](../releases/v6.2.0.md) · [v6.1.0](../releases/v6.1.0.md) · [v6.0.0](../releases/v6.0.0.md) · [v5.1.0](../releases/v5.1.0.md) · [v5.0.0](../releases/v5.0.0.md) · [v4.0.0](../releases/v4.0.0.md) · [CHANGELOG](../../CHANGELOG.md).*

> **Aviso:** Este projeto não é afiliado, endossado ou oficialmente conectado à Anthropic ou OpenAI. "Claude" e "Claude Code" são marcas registradas da Anthropic, PBC; "OpenAI", "Codex" e "ChatGPT" são marcas registradas da OpenAI. Esta é uma ferramenta de código aberto independente que faz interface com o Claude Code CLI e o OpenAI Codex CLI.

## Licença

MIT
