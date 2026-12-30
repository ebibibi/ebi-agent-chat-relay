# Qué fusiones generan eventos de flujo de trabajo

Un comportamiento de GitHub determina el diseño de gran parte de la automatización de CI de este repositorio.

> Una fusión atribuida a `GITHUB_TOKEN` no genera eventos `push` ni `pull_request`.
> Una fusión atribuida a un usuario real sí los genera.

GitHub suprime eventos causados por `GITHUB_TOKEN` para impedir que los flujos se activen a sí mismos. Un token de acceso personal clásico o de permisos específicos actúa como su propietario y genera los eventos normales.

## Qué se midió

El 2026-09-22 se observaron 16 fusiones en `main` en un solo día.

| Autor de la fusión | Cierre de la incidencia vinculada | Evento `push` en `main` |
|-----------|---------------------|------------------------|
| `ebibibi` (7 fusiones) | Sí, 1–2 s después de la fusión | Sí, 2–3 s después de la fusión |
| `github-actions` (9 fusiones) | Nunca | Nunca |

Siete fusiones atribuidas al propietario del repositorio produjeron exactamente siete ejecuciones de CI en `main` con evento `push`. Nueve fusiones atribuidas a `github-actions` no produjeron ninguna. La correlación fue uno a uno sin excepciones en la muestra.

La PR #758 probó después la ruta exacta de fusión automática en lugar de la manual. La automatización activó primero la fusión automática con `GITHUB_TOKEN` y después el propietario ejecutó el mismo comando `gh pr merge --auto --squash` con su token. Al terminar las comprobaciones obligatorias, GitHub atribuyó la fusión a `ebibibi`, cerró
#757 un segundo después y activó los flujos de envío a `main` tres segundos después. El último token que activa la fusión automática determina el actor final.

Es fácil equivocarse en dos consecuencias y se cometieron ambos errores.

- **`issues: write` no restablece el cierre de incidencias vinculadas en fusiones de bot.** GitHub completa la fusión automática posteriormente sin heredar los permisos del trabajo que la activó. Se midió en #743 con el permiso presente. `github-actions` completó la fusión y ambas incidencias siguieron abiertas hasta que el flujo las cerró explícitamente.
- **Una PR creada por `GITHUB_TOKEN` presenta el mismo problema un paso antes.** No genera un evento `pull_request`, por lo que sus comprobaciones obligatorias nunca se ejecutan y nunca puede fusionarse. Se revirtieron dos intentos de incrementar la versión mediante PR precisamente por este motivo antes de que #725 creara la PR como usuario real.

## Diseño actual

| Dónde | Cómo utiliza la regla |
|-------|-----------------------|
| `auto-approve.yml` | Aprueba con `GITHUB_TOKEN` y luego activa con `ADMIN_PAT` la fusión automática de PR del propietario. No espera a que termine |
| `post-merge.yml` | Responde al envío resultante a `main`, identifica la PR fusionada a partir del commit, envía los webhooks de actualización y sincronización de documentación y despacha `pr-merged` |
| `auto-version-bump.yml` | Crea su rama, incidencia y PR con `ADMIN_PAT` para que se ejecuten las comprobaciones de la propia PR de incremento |
| `ci.yml`, `codeql.yml` | Se ejecutan en la PR y según sus horarios sin repetirse en el envío resultante a `main` |
| El propio GitHub | Cierra las incidencias indicadas mediante `Closes #N` porque la fusión se atribuye a un usuario |

Dependabot mantiene deliberadamente la atribución al bot. Sus actualizaciones del archivo de bloqueo no reinician el bot ni generan otro incremento de versión. Surten efecto en el siguiente reinicio natural.

## Cómo comprueba el flujo una PR de incremento abierta

Cuando una fusión posterior activa un incremento de parche, el flujo busca una PR abierta de una rama `auto/bump-*` de este repositorio dirigida a `main`. Si la encuentra, usa `GITHUB_TOKEN` para comprobar la última ejecución de `ci.yml` para la PR de esa rama y su commit de cabecera actual. En todos los casos conserva la PR existente.

- Si la CI está pendiente o ha tenido éxito, el flujo omite el incremento. Si no hay ninguna ejecución, la considera pendiente.
- Si se canceló el primer intento, el flujo vuelve a ejecutar la CI una sola vez.
- Si se cancela el reintento o la CI termina con cualquier otro resultado no satisfactorio, falla el flujo de incremento. El error identifica la PR e incluye un enlace a la ejecución de CI que hay que revisar.

## Por qué los eventos sustituyeron a las consultas periódicas tras la fusión

Un trabajo de consulta periódica debe adivinar cuánto tiempo permanecerán en cola las comprobaciones obligatorias. El anterior esperaba primero 15 minutos y luego 40. Aun así la PR #749 se fusionó aproximadamente un minuto después del plazo más largo. Al terminar la espera se perdieron todas las operaciones posteriores. Un evento `push` evita estimar la duración porque solo existe tras la fusión y activa los consumidores inmediatamente.

Las fusiones atribuidas a usuarios normalmente repetirían también CI y CodeQL en `main`, justo después de que la PR los haya superado. Esas comprobaciones costosas ahora se ejecutan únicamente en PR y según horarios. Todos los trabajos, incluido el ligero plano de control posterior a la fusión, se ejecutan en un ejecutor alojado por GitHub.
