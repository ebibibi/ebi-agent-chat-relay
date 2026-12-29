# Quais merges disparam eventos de workflow

Um único comportamento do GitHub define a forma da maior parte da automação de CI deste repositório:

> Um merge atribuído ao `GITHUB_TOKEN` não dispara eventos `push` nem `pull_request`.
> Um merge atribuído a um usuário real dispara esses eventos.

O GitHub suprime eventos causados pelo `GITHUB_TOKEN` para impedir que workflows acionem a si mesmos. Um token de acesso pessoal clássico ou de permissões granulares age em nome do proprietário e gera os eventos normais.

## O que foi medido

Em 22 de setembro de 2026, foram observados 16 merges em `main` no mesmo dia:

| Responsável pelo merge | Issue vinculada fechada | Evento `push` em `main` |
|-----------|---------------------|------------------------|
| `ebibibi` (7 merges) | sim, 1 a 2 s após o merge | sim, 2 a 3 s após o merge |
| `github-actions` (9 merges) | nunca | nunca |

Os sete merges atribuídos ao proprietário do repositório geraram exatamente sete execuções da CI em `main` com o evento `push`. Os nove merges atribuídos a `github-actions` não geraram nenhuma. A correlação foi um-para-um, sem exceções na amostra.

Em seguida, o PR #758 testou especificamente o fluxo de merge automático em vez do manual. A automação habilitou primeiro o merge automático com `GITHUB_TOKEN`. Depois, o proprietário executou o mesmo comando `gh pr merge --auto --squash` com seu próprio token. Quando as verificações obrigatórias terminaram, o GitHub atribuiu o merge a `ebibibi`, fechou a issue
#757 um segundo depois e disparou os workflows de push em `main` três segundos
depois. O último token usado para habilitar o merge automático determina a quem o GitHub atribui o merge.

Duas consequências dessa regra são fáceis de interpretar mal. Erramos nas duas:

- **`issues: write` não restabelece o fechamento de issues vinculadas em merges feitos por um bot.** O GitHub conclui o merge automático posteriormente, sem herdar as permissões do job que o habilitou. Medimos isso no #743. Mesmo com a permissão presente, `github-actions` concluiu o merge e as duas issues vinculadas permaneceram abertas até o workflow fechá-las explicitamente.
- **Um pull request criado com `GITHUB_TOKEN` apresenta o mesmo problema uma etapa antes.** Ele não dispara o evento `pull_request`. Assim, as verificações obrigatórias nunca rodam e o merge fica bloqueado. Por esse motivo, duas tentativas de atualizar a versão via PR foram revertidas antes que o #725 passasse a criar o PR em nome de um usuário real.

## Design atual

| Onde | Como ele usa essa regra |
|-------|-----------------------|
| `auto-approve.yml` | Aprova com `GITHUB_TOKEN` e depois habilita o merge automático de PRs do proprietário com `ADMIN_PAT`. Não espera pela conclusão |
| `post-merge.yml` | Responde ao push em `main`, identifica o PR integrado a partir do commit, envia os webhooks de atualização e sincronização da documentação e dispara `pr-merged` |
| `auto-version-bump.yml` | Cria a branch, a issue e o pull request com `ADMIN_PAT` para que as verificações do próprio PR de atualização sejam executadas |
| `ci.yml`, `codeql.yml` | Rodam no PR e nos horários agendados, sem repetir no push resultante em `main` |
| GitHub em si | Fecha as issues indicadas por `Closes #N` porque o merge é atribuído a um usuário |

Mantemos de propósito a atribuição dos merges do Dependabot ao bot. Suas alterações no arquivo de lock não reiniciam o bot nem geram outro incremento de versão. Entram em vigor na próxima reinicialização normal.

## Como o workflow verifica um PR de atualização aberto

Quando um merge posterior aciona um incremento de patch, o workflow procura um PR aberto de uma branch `auto/bump-*` deste repositório com destino a `main`. Se encontrar um, usa `GITHUB_TOKEN` para verificar a execução mais recente de `ci.yml` para o pull request dessa branch e seu commit de ponta atual. Em todos os casos, mantém o PR existente.

- Se a CI estiver pendente ou tiver sido bem-sucedida, o workflow pula o incremento. Se não houver registro de execução, considera a CI pendente.
- Se a primeira tentativa tiver sido cancelada, o workflow executa a CI novamente uma única vez.
- Se a nova tentativa for cancelada ou a CI terminar com qualquer outro resultado sem sucesso, o workflow de incremento falha. O erro identifica o PR e inclui um link para a execução da CI que deve ser examinada.

## Por que adotamos eventos em vez de consultas periódicas após o merge

Um job de consulta periódica precisa estimar quanto tempo as verificações obrigatórias ficarão na fila. O job antigo esperava 15 minutos e depois passou a esperar 40. Mesmo assim, o merge do PR #749 só ocorreu cerca de um minuto após o prazo maior. Quando a espera terminava, todas as operações subsequentes se perdiam. Um evento `push` dispensa essa estimativa. Só ocorre após o merge e aciona os consumidores imediatamente.

Merges atribuídos a usuários normalmente também repetiriam a CI e o CodeQL em `main`, logo depois de o pull request ter passado por eles. Essas verificações caras agora rodam apenas em pull requests e nos horários agendados. Todos os jobs, incluindo o controle leve das operações pós-merge, rodam em um runner hospedado pelo GitHub.
