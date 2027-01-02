# Contribuindo para Ebi Agent Chat Relay

Obrigado pelo seu interesse em contribuir! Este projeto foi construído com Claude Code e recebe contribuições de humanos e agentes de IA.

## Pull requests externos são bem-vindos

Para corrigir um bug, adicionar um teste, corrigir a documentação ou traduzir, você não precisa ser colaborador nem pedir autorização antes. Faça um fork do repositório e abra um pull request.

- **Sem DCO nem CLA.** Você não precisa assinar nada nem adicionar linhas `Signed-off-by`. O projeto usa a licença MIT e, ao abrir um pull request, você concorda em licenciar sua contribuição sob a mesma licença MIT (entrada = saída).
- **Aceitamos pull requests escritos por IA**, do seu próprio Claude Code, Codex ou qualquer outra coisa. O critério é o mesmo aplicado a uma pessoa. O código precisa funcionar, ter testes e você deve saber explicá-lo.
- **Mudanças maiores** (novo backend, novo frontend, alteração no modelo de segurança ou na configuração pública): abra uma issue ou uma [discussão](https://github.com/ebibibi/ebi-agent-chat-relay/discussions) primeiro para chegarmos a um acordo sobre o design antes de investir tempo.
- **Não abra issues para problemas de segurança.** Relate-os em particular; ver [`.github/SECURITY.md`](../../.github/SECURITY.md).

## Do fork ao lançamento

| Passo | O que acontece | Quem |
|---|---|---|
| 1. Issue | Todo pull request para `main` deve fechar uma issue (verificação `require-linked-issue`). Use uma issue existente ou abra uma descrevendo o problema e o critério de conclusão | Você |
| 2. Branch | Faça um fork e crie uma branch a partir de `main` (nomes abaixo) | Você |
| 3. Pull request | Abra-o contra `main` com `Closes #<issue>` na descrição. O modelo lista as verificações | Você |
| 4. Aprovação da CI | As execuções de workflows de forks aguardam aprovação de um mantenedor (o repositório exige aprovação para todos os colaboradores externos). É uma medida de segurança, sem relação com o mérito da mudança. Se a espera passar de alguns dias, comente no pull request | Mantenedor |
| 5. CI | `test (3.12)` e `test (3.13)`: `ruff check`, `ruff format --check`, `pyright` e `pytest` com cobertura de branches de pelo menos 75%. Também CodeQL (`Analyze`), `require-linked-issue` e `console-browser`, que só passa quando todos os [testes do Console em navegador](#testes-do-console-em-navegador) e a [verificação de acessibilidade do Console](#verificação-de-acessibilidade-do-console) passam. Todos devem passar | Automático |
| 6. Revisão | Um mantenedor revisa cada pull request externo. Só os pull requests do proprietário recebem aprovação automática. Essa distinção é intencional. Espere perguntas ou pedidos de alteração | Mantenedor |
| 7. Merge | Merge com squash em `main` | Mantenedor |
| 8. Lançamento | Quando há um PR de atualização aberto, os merges elegíveis são agrupados em um único lançamento automático de patch (veja [Versionamento](#versionamento)). Você nunca incrementa a versão | Automático |

Se a CI falhar por algo sem relação com sua alteração, informe isso no pull request. Não desative verificações nem reduza a cobertura mínima para passar.

## Fluxo de branches

Nós usamos **GitHub Flow** — um fluxo de trabalho simples, baseado em PR:

```
main (always releasable)
  ├── feature/add-xxx   → PR → CI passes → review → merge
  ├── fix/issue-123     → PR → CI passes → review → merge
  └── (direct push to main is not allowed)
```

### Passos

1. **Abra ou escolha uma issue** (obrigatório, pois o pull request deve fechar uma)
2. **Faça um fork** do repositório (ou crie uma branch se tiver acesso de escrita)
3. **Crie uma branch** a partir de `main`:
   ```bash
   git checkout -b feature/your-feature-name
   ```
4. **Faça suas mudanças** — escrever código, adicionar testes
5. **Envie** sua branch e **abra um PR** para `main`, com `Closes #<issue>` na descrição
6. **A CI é executada** após a aprovação de um mantenedor — testes, lint e verificação de tipos em Python 3.12/3.13, além dos testes do Console em navegador e da verificação de segurança CodeQL
7. Após a aprovação da CI e a revisão do PR, ele é **integrado à main por squash**

### Nomes das branches

- `feature/description` — Nova funcionalidade
- `fix/description` ou `fix/issue-123` — Correções de bugs
- `docs/description` — Apenas documentação
- `refactor/description` — Reestruturação de código sem mudança de comportamento

## Configuração do Desenvolvimento

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv sync --dev
make setup   # register git hooks (one-time per clone)
```

> **`make setup` é necessário** após cada clone novo. Isso configura o Git para usar o
> hook de pré-commit em `.githooks/`, que formata e verifica automaticamente os arquivos Python preparados para commit.
> Sem isso, o hook nunca roda e erros podem passar despercebidos localmente (a CI ainda
> detectará os erros, mas você terá a surpresa de um build com falha).
>
> Corra `make check-setup` a qualquer momento para verificar se o seu ambiente está pronto.

Se você abrir o checkout no Claude Code, os hooks do projeto em `.claude/settings.json` também
definem `core.hooksPath` como `.githooks` quando você envia um prompt e formatam cada arquivo Python do checkout
depois que o Claude o edita. O formatador precisa do `python3` no seu `PATH` e do ambiente que
`uv sync --dev` cria nesse checkout; sem eles, não faz nada. Execute `uv sync --dev` também em cada
nova worktree.

## Como executar os testes

```bash
uv run pytest tests/ -v --cov=claude_discord
```

Todos os testes devem passar antes de enviar um PR.

Um único teste que leve mais de 5 minutos é considerado travado. O pytest mostra a linha em que ele está e o que está aguardando e, em seguida, encerra a execução. Procure `Timeout (0:05:00)!` no log da CI; o teste é o último mencionado acima dessa linha.

### Testes do Console em navegador

A CI executa todos os arquivos `tests/*.browser.cjs`, e uma falha bloqueia o merge (`console-browser`). Com os pacotes da próxima seção instalados, execute um arquivo ou todos:

```bash
node --test tests/console_phone_squeeze.browser.cjs
tests/run_browser_tests.sh
```

Um arquivo que falha é executado mais uma vez, isoladamente. Se falhar duas vezes, a verificação falha; se falhar uma única vez, um aviso aparece no pull request.

`console_phone_squeeze` abre todas as visualizações em um celular pequeno com mais conteúdo do que cabe na tela. Ao adicionar uma linha acima de uma lista, defina `flex-shrink: 0` nela: uma linha com rolagem horizontal não tem altura mínima, e uma lista longa a comprime até ela desaparecer.

### Verificação de acessibilidade do Console

Se você alterar a marcação, os estilos, o tratamento do teclado ou as atualizações de listas do Console, execute a verificação em navegador que a CI executa como `console-accessibility`. A CI usa Node 22:

```bash
npm install --no-save --ignore-scripts playwright@1.63.0 axe-core@4.14.1
./node_modules/.bin/playwright install --with-deps chromium
node --test tests/console_accessibility.browser.cjs
```

Ela abre as telas das capturas do README (Focus, a árvore de threads e o layout para celular) com dados de exemplo em inglês e japonês. Falha quando há baixo contraste de texto, violações das regras de estrutura e rótulos do axe-core listadas em `tests/console_a11y/` ou controles menores que 24px (44px em telas com 700px de largura ou menos). Testes separados cobrem o foco do teclado, os controles no celular e a [pausa das atualizações da lista](../console.md#pause-list-updates). Ela não mede o contraste das bordas dos controles nem dos anéis de foco, portanto confira-os visualmente. Para adicionar uma verificação, coloque um arquivo `.cjs` em `tests/console_a11y/`; ele é detectado automaticamente. `node_modules/` não está no `.gitignore`; deixe-o fora do seu commit.

## Testes com um bot em execução (modo de desenvolvimento em worktree)

Os testes unitários não cobrem tudo o que uma superfície Discord faz. Se você executa um bot deste repositório, pode apontá-lo para uma worktree para carregar sua branch no lugar da árvore principal — sem reinstalar nem ajustar instalações editáveis:

```bash
git worktree add ../wt-my-feature -b feature/my-feature
cd ../wt-my-feature
make dev-on    # write ~/.ccdb-dev-worktree and restart the bot
# ... exercise the change on Discord ...
make dev-off   # remove the marker and restart back onto the main tree
make drift     # is the bot running the newest code on origin/main?
```

`make dev-on` escreve o caminho da árvore de trabalho para `~/.ccdb-dev-worktree`; o gancho de importação que `scripts/pre-start.sh` instala lê esse marcador e redireciona as importações `claude_discord` / `claude_code_core` para a árvore de trabalho. `dev-on` / `dev-off` reiniciam uma unidade systemd chamada `discord-bot` — ajuste o Makefile se a sua implantação for diferente.

**O modo de desenvolvimento não expira.** Esquecer um `make dev-on` mantém uma branch secundária em produção indefinidamente. Cada PR integrado *parece* entrar em produção sem que isso aconteça. `make drift` (`scripts/check-deploy-drift.sh`) mostra a worktree e a branch, informa se o commit é ancestral de `origin/main`, conta quantos commits integrados ficaram fora da execução e indica há quanto tempo o modo de desenvolvimento está ativo. Compara-se contra o ref remoto em vez de um `main` local, que pode ser obsoleto. `pre-start.sh` imprime o mesmo relatório a cada inicialização.

**A árvore principal também pode ficar desatualizada.** Verificar apenas a worktree de desenvolvimento e retornar `OK` nos demais casos deixaria passar todos os outros problemas. Só `pre-start.sh` atualiza a cópia local. Assim, um bot que não reiniciou continua executando o código integrado antes da inicialização — E isso é silencioso exatamente da mesma maneira: a árvore diz `main` e cada `git pull` continua tendo sucesso. Por isso, `make drift` também compara o *processo em execução* com `origin/main`. Um pull sem reinicialização não muda nada. A medida relevante é quais commits entraram após o início do bot, calculada com base em `ActiveEnterTimestamp` do serviço. O relatório mostra há quanto tempo o commit **mais antigo** desse grupo aguarda implantação, o que mede a espera real em vez da idade do commit mais recente. Como as reinicializações são agrupadas de propósito — nenhuma sessão em andamento sobrevive a uma reinicialização — o relatório aparece desde o primeiro dia, mas a verificação só falha após `CCDB_STALE_DAYS` (padrão `3`). Se a máquina não tiver systemd ou se a unidade não puder ser lida, a verificação informará isso em vez de passar silenciosamente. O `CCDB_SERVICE` substitui o nome da unidade (padrão `discord-bot`).

**Só contam commits cuja aplicação depende de reiniciar.** Reiniciar encerra todas as sessões em andamento, portanto o alerta deve ter uma boa justificativa — caso contrário, o operador recusa e a verificação fica vermelha por dias até ninguém mais ler o aviso. Um commit que só altera `docs/`, `tests/`, `examples/`, `.github/`, `LICENSE` ou um `*.md` na raiz não afeta o comportamento do bot. O mesmo vale para atualizações do Dependabot que alteram apenas `uv.lock` e classificam todas as dependências atualizadas como `dependency-type: direct:development`. Ambos ficam de fora. A idade exibida é a do commit mais antigo que *realmente* exige reinicialização. Tudo o resto conta, incluindo um commit cuja lista de arquivos não pode ser lida: o que não pode ser classificado tem que significar "conta", nunca "presumir que é inofensivo".

Códigos de saída: `0` código mais recente em execução ou modo de desenvolvimento em código já integrado. `1` divergência — modo de desenvolvimento com código não integrado ou commits integrados sem implantação além do prazo. `2` modo de desenvolvimento configurado, mas inutilizável, com marcador inválido (o hook volta silenciosamente à árvore principal).

Antes de voltar, verifique `.env`: um valor que apenas o seu ramo entende cai de volta para um padrão na árvore principal, o que muda o comportamento sem gerar erro.

## Estilo de código

- **Formatador**: `ruff format`
- **Linter**: `ruff check`
- **Anotações de tipo**: Necessário em todas as assinaturas de função
- **Python**: 3.12+ (use `from __future__ import annotations` para sintaxe moderna)

```bash
uv run ruff check claude_discord/
uv run ruff format claude_discord/
```

## Criação de threads no Discord

Cada chamada `create_thread()` deve informar o prazo compartilhado de arquivamento automático:

```python
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

thread = await channel.create_thread(
    name=name,
    auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
)
```

O Discord fixa o prazo ao criar a thread e usa um prazo curto por padrão. Uma thread arquivada deixa a lista de threads do canal, então uma conversa que o usuário ainda considera aberta parece excluída. `tests/test_thread_policy.py` verifica tanto `claude_discord/` quanto os Cogs de exemplo em `examples/ebibot/cogs/` e falha quando uma chamada omite o argumento nomeado ou usa um número literal no lugar da constante. A regra se aplica ao comportamento do Discord em qualquer pacote, inclusive em Cogs personalizados.

## Mantenha dados pessoais fora do código distribuído

Este repositório é público, e `examples/ebibot/` é a configuração de uma instância real — que o torna o lugar onde os detalhes pessoais vazam. Ao escrever uma docstring explicando *por que* um Cog existe, é natural mencionar a pessoa cujo fluxo de trabalho ele atende.

`tests/test_no_personal_identifiers.py` verifica `claude_discord/`, `claude_code_core/`, `claude_teams/` e `examples/`, e falha quando o código-fonte enviado nomeia uma pessoa real. O controle é deliberadamente estreito — nomes, não temas. Uma regra ampla de “nada de japonês”, ou uma lista de ferramentas que alguém pode usar, produz falsos positivos que são suprimidos, e uma proteção suprimida não é uma proteção.

Quando um recurso realmente precisa de convenções de uma pessoa, aponte para eles de fora do repositório, em vez de incorporá-los. `ThreadCompletionCog` é o exemplo de referência. O Cog mantém a parte genérica (processamento em lote, resolução da sessão e transcrição, manifesto) e lê as instruções específicas da instância no arquivo indicado por `THREAD_COMPLETION_PROMPT_FILE`. Se não puder ler o arquivo, usa um prompt genérico e prossegue com a tarefa.

## Estrutura do projeto

- `claude_code_core/` — Biblioteca central independente de backend: protocolo `SessionBackend`, `ClaudeRunner`, `CodexRunner`, fábrica `create_backend()`, analisador, tipos e modelos SQLite
- `claude_discord/claude/` — Reexportações do `claude_code_core` para compatibilidade com versões anteriores
- `claude_discord/cogs/` — Discord.py Cogs (chat, comando de habilidade, gatilho de webhook, auto-upgrade)
- `claude_discord/database/` — Persistência de sessão e notificação SQLite
- `claude_discord/discord_ui/` — Componentes de interface do usuário Discord (status, chunker, embeds)
- `claude_discord/console/` — API autenticada do Console, armazenamento de conversas, pesquisa de mensagens e integração opcional do Workspace; `static/` contém o cliente web. Veja o [Guia console](../console.md)
- `claude_discord/jobs/` — Tarefas de comando privadas e o comando `ccdb jobs`. Veja [tarefas privadas](../private-jobs.md)
- `claude_discord/ext/` — Extensões opcionais (servidor REST API — requer aiohttp)
- `tests/` — suíte de teste pytest

## Submeter Alterações

1. Faça um fork do repositório e crie uma branch para o recurso
2. Escreva testes para novas funcionalidades
3. Execute localmente antes do push (os mesmos comandos da CI):
   ```bash
   uv run ruff check claude_discord/ claude_teams/
   uv run ruff format --check claude_discord/ claude_teams/
   uv run pyright claude_discord/ claude_teams/
   uv run pytest tests/ --cov=claude_discord --cov-branch --cov-fail-under=75
   ```
4. Abra um PR que feche uma issue (`Closes #123`) e descreva claramente a alteração e sua motivação
5. A CI roda após um mantenedor aprovar a execução — Todas as verificações devem passar

## Versionamento

Este projeto utiliza o controle de versão automático — **Você nunca precisa incrementar a versão manualmente** para contribuições regulares.

- **Lançamento automático de patch**: Cada merge elegível em `main` incrementa automaticamente a versão de patch (por exemplo, `1.3.0` → `1.3.1`). O merge dessa atualização publica uma versão no GitHub (`v1.3.1`) com notas geradas automaticamente. Publicamos anúncios de lançamento nas versões principais e secundárias. Edite a documentação em inglês. A [sincronização das traduções](../translation-sync.md) acompanha as alterações em inglês independentemente dos lançamentos. A atualização não entra diretamente em `main` — O conjunto de regras de `issue-driven-main` não admite exceções. O workflow abre um PR `auto/bump-v<version>` com sua própria issue (todo PR deve fechar uma) e ele é integrado como qualquer outro. Os merges seguintes compartilham o PR de atualização aberto. Se o lançamento travar, consulte [Como o workflow verifica um PR de atualização aberto](merge-events.md#como-o-workflow-verifica-um-pr-de-atualização-aberto).
- **Lançamento manual de versão minor ou major**: Para lançar uma versão minor ou major (por exemplo, `1.4.0`), atualize `pyproject.toml` e `CHANGELOG.md` manualmente, execute `uv lock` para que a entrada editável em `uv.lock` tenha a mesma versão e inclua `[release]` no título do PR. Isso cria a tag e publica a versão atual no GitHub sem incrementar o patch.
- **Teste em máquina limpa**: Uma versão minor ou major precisa que a verificação [`clean-install`](../clean-install-test.md) seja aprovada. Ela segue o README em uma máquina nova, usa o Console, reinicia-o, atualiza a partir da versão anterior e reverte a atualização. O workflow de lançamento não cria a tag `x.y.0` sem ela.

## Como adicionar um novo Cog

1. Criar `claude_discord/cogs/your_cog.py`
2. Use `_run_helper.run_claude_with_config(RunConfig(...))` para execução Claude CLI (O legado `run_claude_in_thread()` shim ainda está disponível, mas prefira `run_claude_with_config`)
3. Exporte em `claude_discord/cogs/__init__.py`
4. Adicione à API pública em `claude_discord/__init__.py`
5. Escreva testes em `tests/test_your_cog.py`

## Uma nota sobre o código gerado por IA

Este projeto foi escrito por Claude Code. Se você usar Claude Code ou outras ferramentas de IA para contribuir, tudo bem. — Apenas certifique-se de que o código funciona, é testado e faz sentido.
