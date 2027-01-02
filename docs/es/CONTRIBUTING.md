# Contribuir a Ebi Agent Chat Relay

¡Gracias por tu interés en contribuir! Claude Code creó este proyecto y se aceptan contribuciones tanto de personas como de agentes de IA.

## Aceptamos pull requests externas

No necesitas ser colaborador ni pedir permiso para corregir un error, añadir una prueba, arreglar documentación o traducir. Bifurca el repositorio y abre una pull request.

- **Sin DCO ni CLA.** No firmas nada ni añades líneas `Signed-off-by`. El proyecto tiene licencia MIT y al abrir una PR aceptas que tu contribución se publique bajo esa misma licencia (entrada = salida).
- **Se admiten PR escritas por IA**, con tu Claude Code, Codex o cualquier otra herramienta. El criterio es el mismo que para una persona. Debe funcionar, tener pruebas y poder explicarse.
- **Cambios mayores** (backend o interfaz nuevos, cambios del modelo de seguridad o de la configuración pública). Abre primero una incidencia o un [debate](https://github.com/ebibibi/ebi-agent-chat-relay/discussions) para acordar el diseño antes de invertir tiempo.
- **No abras incidencias por problemas de seguridad.** Comunícalos en privado. Consulta [`.github/SECURITY.md`](../../.github/SECURITY.md).

## De la bifurcación a la publicación

| Paso | Qué ocurre | Responsable |
|---|---|---|
| 1. Incidencia | Toda PR hacia `main` debe cerrar una incidencia (comprobación `require-linked-issue`). Usa una existente o abre una indicando el problema y qué significa resolverlo | Tú |
| 2. Rama | Bifurca y crea una rama desde `main` (nombres más abajo) | Tú |
| 3. Pull request | Ábrela hacia `main` con `Closes #<issue>` en la descripción. La plantilla enumera las comprobaciones | Tú |
| 4. Aprobación de CI | Los flujos de bifurcaciones esperan aprobación de un responsable (el repositorio la exige a todo colaborador externo). Es una medida de seguridad independiente de la valoración del cambio. Si pasan varios días, comenta en la PR | Responsable del mantenimiento |
| 5. CI | `test (3.12)` y `test (3.13)` con `ruff check`, `ruff format --check`, `pyright` y `pytest` con cobertura de ramas de al menos el 75%. También CodeQL (`Analyze`), `require-linked-issue` y `console-browser`, que solo pasa cuando pasan todas las [pruebas de la Console en navegador](#pruebas-de-la-console-en-navegador) y la [comprobación de accesibilidad de la Console](#comprobación-de-accesibilidad-de-la-console). Todo debe pasar | Automático |
| 6. Revisión | Un responsable revisa toda PR externa. Solo las del propietario se aprueban automáticamente por diseño. Es normal recibir preguntas o solicitudes de cambios | Responsable del mantenimiento |
| 7. Fusión | Fusión en un solo commit en `main` | Responsable del mantenimiento |
| 8. Publicación | Si hay una PR de incremento abierta, las fusiones que cumplen los requisitos se publican juntas en un parche automático (consulta [Versionado](#versionado)). Nunca subas tú la versión | Automático |

Si la CI falla por algo ajeno a tus cambios, indícalo en la PR. No desactives comprobaciones ni reduzcas el umbral de cobertura para que pase.

## Flujo de ramas

Usamos **GitHub Flow**, un proceso sencillo basado en PR.

```
main (always releasable)
  ├── feature/add-xxx   → PR → CI passes → review → merge
  ├── fix/issue-123     → PR → CI passes → review → merge
  └── (direct push to main is not allowed)
```

### Pasos

1. **Abre o elige una incidencia** (obligatorio, la PR debe cerrar una)
2. **Bifurca** el repositorio (o crea una rama si tienes acceso de escritura)
3. **Crea una rama** desde `main` mediante
   ```bash
   git checkout -b feature/your-feature-name
   ```
4. **Realiza tus cambios** — Escribe código y añade pruebas
5. **Sube** tu rama y **abre una PR** hacia `main` con `Closes #<issue>` en la descripción
6. **Se ejecuta la CI** tras la aprobación de un responsable. Pruebas, lint y tipos en Python 3.12/3.13, además de las pruebas de la Console en navegador y el análisis de seguridad de CodeQL
7. Una vez superada la CI y revisada la PR, se **fusiona en main como un solo commit**

### Nombres de ramas

- `feature/description` — Funciones nuevas
- `fix/description` o `fix/issue-123` — Correcciones de errores
- `docs/description` — Solo documentación
- `refactor/description` — Reestructuración de código sin cambiar su comportamiento

## Preparación del entorno de desarrollo

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv sync --dev
make setup   # register git hooks (one-time per clone)
```

> **Se requiere `make setup`** después de cada clonación nueva. Configura Git para usar el
> hook de pre-commit de `.githooks/`, que aplica formato y lint automáticamente a los archivos Python preparados.
> Sin él, el hook nunca se ejecuta y pueden pasar errores en local (la CI los detectará,
> pero te sorprenderá una compilación fallida).
>
> Ejecuta `make check-setup` en cualquier momento para comprobar que el entorno está listo.

Si abres la copia de trabajo en Claude Code, los hooks del proyecto en `.claude/settings.json` también
asignan `.githooks` a `core.hooksPath` cuando envías un prompt y dan formato a cada archivo Python de la copia
después de que Claude lo edite. El formateador necesita `python3` en tu `PATH` y el entorno que
`uv sync --dev` crea en esa copia; sin ellos, no hace nada. Ejecuta también `uv sync --dev` en cada
worktree nuevo.

## Ejecución de pruebas

```bash
uv run pytest tests/ -v --cov=claude_discord
```

Todas las pruebas deben pasar antes de presentar una PR.

Si una sola prueba tarda más de 5 minutos, se considera bloqueada. pytest imprime la línea en la que está y qué está esperando, y después termina la ejecución. Busca `Timeout (0:05:00)!` en el registro de la CI. La prueba es la última que se nombra por encima de esa línea.

### Pruebas de la Console en navegador

La CI ejecuta todos los archivos `tests/*.browser.cjs`, y un fallo bloquea la fusión (`console-browser`). Con los paquetes de la sección siguiente instalados, ejecuta un archivo o todos:

```bash
node --test tests/console_phone_squeeze.browser.cjs
tests/run_browser_tests.sh
```

Un archivo que falla se ejecuta una vez más por separado. Si falla dos veces, la comprobación falla; si falla una sola vez, se muestra una advertencia en la pull request.

`console_phone_squeeze` abre todas las vistas en un teléfono pequeño con más contenido del que cabe. Cuando añadas una fila encima de una lista, asígnale `flex-shrink: 0`: una fila que se desplaza horizontalmente no tiene altura mínima, y una lista larga la comprime hasta hacerla desaparecer.

### Comprobación de accesibilidad de la Console

Si cambias el marcado, los estilos, el manejo del teclado o las actualizaciones de listas de la Console, ejecuta la comprobación en navegador que la CI ejecuta como `console-accessibility`. La CI usa Node 22:

```bash
npm install --no-save --ignore-scripts playwright@1.63.0 axe-core@4.14.1
./node_modules/.bin/playwright install --with-deps chromium
node --test tests/console_accessibility.browser.cjs
```

Abre las pantallas de las capturas del README (Focus, el árbol de hilos y el diseño para móvil) con datos de ejemplo en inglés y japonés. Falla si el contraste del texto es bajo, si se incumplen las reglas de estructura y etiquetas de axe-core enumeradas en `tests/console_a11y/` o si hay controles de menos de 24px (44px en pantallas de 700px de ancho o menos). Otras pruebas cubren el foco del teclado, los controles en móvil y la [pausa de las actualizaciones de la lista](../console.md#pause-list-updates). No mide el contraste de los bordes de los controles ni de los anillos de foco, así que compruébalos a simple vista. Para añadir una comprobación, coloca un archivo `.cjs` en `tests/console_a11y/`; se detecta automáticamente. `node_modules/` no está en `.gitignore`; no lo incluyas en tu commit.

## Pruebas con un bot activo (modo de desarrollo con árbol de trabajo)

Las pruebas unitarias no cubren todo lo que hace la interfaz de Discord. Si ejecutas un bot desde este repositorio puedes apuntarlo a un árbol de trabajo para cargar tu rama en lugar del árbol principal, sin reinstalar ni gestionar instalaciones editables.

```bash
git worktree add ../wt-my-feature -b feature/my-feature
cd ../wt-my-feature
make dev-on    # write ~/.ccdb-dev-worktree and restart the bot
# ... exercise the change on Discord ...
make dev-off   # remove the marker and restart back onto the main tree
make drift     # is the bot running the newest code on origin/main?
```

`make dev-on` escribe la ruta del árbol de trabajo en `~/.ccdb-dev-worktree`. El hook de importación que instala `scripts/pre-start.sh` lee ese marcador y redirige las importaciones `claude_discord` / `claude_code_core` al árbol. `dev-on` / `dev-off` reinician la unidad systemd llamada `discord-bot`. Ajusta el Makefile si tu despliegue es distinto.

**El modo de desarrollo nunca caduca.** Olvidar un `make dev-on` deja una rama secundaria en producción indefinidamente mientras cada PR fusionada *parece* desplegarse sin hacerlo. `make drift` (`scripts/check-deploy-drift.sh`) lo detecta indicando el árbol y rama, si el commit es antecesor de `origin/main`, cuántos commits fusionados quedan por ejecutar y cuánto tiempo lleva activo el modo. Compara con la referencia remota porque un `main` local también puede estar desactualizado. `pre-start.sh` imprime el mismo informe en cada arranque.

**El modo de árbol principal también puede quedarse atrás.** Comprobar solo el árbol de desarrollo y devolver `OK` para todo lo demás dejaría pasar todos los demás casos. Solo `pre-start.sh` descarga cambios, así que un bot sin reiniciar sigue ejecutando lo fusionado antes de arrancar. Es igual de silencioso porque el árbol indica `main` y cada `git pull` sigue teniendo éxito. Por eso `make drift` también compara el *proceso en ejecución* con `origin/main`. Lo relevante es qué commits llegaron tras arrancar el bot (descargar sin reiniciar no cambia nada). Se usa `ActiveEnterTimestamp` del servicio y se informa de cuánto lleva esperando el **más antiguo** de ellos para medir la espera real en lugar de la edad del más reciente. Como se agrupan deliberadamente los reinicios (las sesiones activas no sobreviven), se informa desde el primer día pero solo se marca fallo al superar `CCDB_STALE_DAYS` (por defecto `3`). Si el equipo carece de systemd o la unidad es ilegible, se indica expresamente. `CCDB_SERVICE` cambia el nombre de unidad (por defecto `discord-bot`).

**Solo cuentan los commits cuyo efecto cambiaría algo tras reiniciar.** Reiniciar termina todas las sesiones activas y una alerta que lo solicite debe merecer la pena. De lo contrario, el operador la rechaza y la comprobación queda en rojo días hasta que nadie la lee. Un commit que solo toque `docs/`, `tests/`, `examples/`, `.github/`, `LICENSE` o un `*.md` de nivel superior no cambia el comportamiento del bot. Tampoco una actualización de Dependabot que solo cambie `uv.lock` y etiquete cada dependencia actualizada como `dependency-type: direct:development`. Se omiten ambos y la antigüedad se calcula desde el primer commit que *sí* requiere reinicio. Todo lo demás cuenta, incluidos commits cuya lista de archivos sea ilegible. Lo inclasificable se cuenta sin presumir que sea inocuo.

Códigos de salida: `0` indica código más reciente en ejecución o modo de desarrollo con código ya fusionado. `1` indica divergencia por modo de desarrollo con código sin fusionar o commits fusionados sin desplegar más allá del umbral. `2` indica modo de desarrollo configurado pero inutilizable porque el marcador no apunta a nada (el hook vuelve silenciosamente al árbol principal).

Antes de volver comprueba `.env`. Un valor que solo entienda tu rama vuelve al predeterminado en el árbol principal y cambia el comportamiento sin generar errores.

## Estilo de código

- **Formateador**: `ruff format`
- **Linter**: `ruff check`
- **Anotaciones de tipos** obligatorias en todas las firmas de funciones
- **Python**: 3.12+ (usa `from __future__ import annotations` para sintaxis moderna)

```bash
uv run ruff check claude_discord/
uv run ruff format claude_discord/
```

## Creación de hilos de Discord

Toda llamada a `create_thread()` debe pasar el plazo compartido de archivo automático.

```python
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

thread = await channel.create_thread(
    name=name,
    auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
)
```

Discord fija el plazo al crear el hilo y usa uno corto por defecto. Al archivarse, el hilo desaparece de la lista del canal y una conversación que el usuario aún considera abierta parece borrada. `tests/test_thread_policy.py` analiza tanto `claude_discord/` como los Cogs de ejemplo de `examples/ebibot/cogs/` y falla si se omite el argumento nombrado o se escribe un número fijo en lugar de la constante. La regla se debe al comportamiento de Discord con independencia del paquete que haga la llamada y también afecta a Cogs personalizados.

## Mantener los datos personales fuera del código distribuido

Este repositorio es público y `examples/ebibot/` configura una instancia real, por lo que es un punto de entrada de datos personales. Es natural escribir una cadena de documentación explicando *por qué* existe un Cog y al hacerlo nombrar a la persona cuyo flujo de trabajo atiende.

`tests/test_no_personal_identifiers.py` analiza `claude_discord/`, `claude_code_core/`, `claude_teams/` y `examples/` y falla si el código distribuido nombra a una persona real. La comprobación se limita deliberadamente a nombres y deja fuera los temas. Una prohibición general del japonés o una lista de herramientas que alguien podría usar produciría falsos positivos que acabarían silenciándose y una protección silenciada deja de proteger.

Si una función realmente necesita las convenciones de alguien, haz referencia a ellas desde fuera del repositorio sin incrustarlas. `ThreadCompletionCog` es el patrón de referencia. El Cog conserva la parte genérica (agrupación, resolución de sesiones y transcripciones, manifiesto) y lee las instrucciones de instancia del archivo indicado por `THREAD_COMPLETION_PROMPT_FILE`. Si la ruta es ilegible, unas instrucciones genéricas permiten conservar el trabajo.

## Estructura del proyecto

- `claude_code_core/` — Biblioteca central independiente del backend con protocolo `SessionBackend`, `ClaudeRunner`, `CodexRunner`, fábrica `create_backend()`, analizador, tipos y modelos SQLite
- `claude_discord/claude/` — Reexportaciones de `claude_code_core` por compatibilidad con versiones anteriores
- `claude_discord/cogs/` — Cogs de Discord.py (chat, comando de habilidades, disparador webhook, actualización automática)
- `claude_discord/database/` — Persistencia de sesiones y notificaciones en SQLite
- `claude_discord/discord_ui/` — Componentes de interfaz de Discord (estado, divisor de mensajes, tarjetas)
- `claude_discord/console/` — API autenticada de consola, almacenamiento de conversaciones, búsqueda de mensajes e integración opcional con Workspace. `static/` contiene el cliente web. Consulta la [guía de consola](../console.md)
- `claude_discord/jobs/` — Trabajos de comandos privados y el comando `ccdb jobs`. Consulta [trabajos privados](../private-jobs.md)
- `claude_discord/ext/` — Extensiones opcionales (servidor de API REST, requiere aiohttp)
- `tests/` — Conjunto de pruebas pytest

## Envío de cambios

1. Bifurca el repositorio y crea una rama de función
2. Escribe pruebas para las funciones nuevas
3. Ejecuta localmente antes de subir los mismos comandos que la CI:
   ```bash
   uv run ruff check claude_discord/ claude_teams/
   uv run ruff format --check claude_discord/ claude_teams/
   uv run pyright claude_discord/ claude_teams/
   uv run pytest tests/ --cov=claude_discord --cov-branch --cov-fail-under=75
   ```
4. Presenta una PR que cierre una incidencia (`Closes #123`) explicando claramente qué cambias y por qué
5. La CI se ejecuta cuando un responsable aprueba la ejecución. Todas las comprobaciones deben pasar

## Versionado

El proyecto usa versionado automático. Para contribuciones ordinarias **nunca tienes que aumentar manualmente la versión**.

- **Publicación automática de parches** — Cada fusión en `main` que cumple los requisitos activa un incremento automático de parche (p. ej. `1.3.0` → `1.3.1`). Fusionar ese incremento lo publica como GitHub Release etiquetada (`v1.3.1`) con notas generadas. Los anuncios se publican para las versiones mayores y menores. Edita la documentación en inglés. La [sincronización de traducciones](../translation-sync.md) sigue los cambios del original en inglés sin esperar a que se publique una versión. El incremento no llega directamente a `main`. Las reglas de `issue-driven-main` tienen una lista de excepciones vacía y el flujo abre una PR `auto/bump-v<version>` (con incidencia propia porque cada PR debe cerrar una) que se fusiona como las demás. Las fusiones posteriores comparten la PR de incremento abierta. Si la publicación se detiene, consulta [Cómo comprueba el flujo una PR de incremento abierta](merge-events.md#cómo-comprueba-el-flujo-una-pr-de-incremento-abierta).
- **Publicación manual de versiones menores o mayores** — Para publicar una versión menor o mayor (p. ej. `1.4.0`), actualiza `pyproject.toml` y `CHANGELOG.md` manualmente, ejecuta `uv lock` para que la entrada editable de `uv.lock` lleve la misma versión e incluye `[release]` en el título de la PR. Así se etiqueta y publica la versión actual como GitHub Release sin incrementar el parche.
- **Prueba en una máquina limpia** — Una versión menor o mayor necesita superar la comprobación [`clean-install`](../clean-install-test.md). Sigue el README en una máquina nueva, usa la Console, la reinicia, actualiza desde la versión anterior y revierte la actualización. El flujo de publicación no etiqueta `x.y.0` sin ella.

## Añadir un Cog

1. Crea `claude_discord/cogs/your_cog.py`
2. Usa `_run_helper.run_claude_with_config(RunConfig(...))` para ejecutar la CLI de Claude (la capa de compatibilidad antigua `run_claude_in_thread()` sigue disponible pero se prefiere `run_claude_with_config`)
3. Exporta desde `claude_discord/cogs/__init__.py`
4. Añádelo a la API pública de `claude_discord/__init__.py`
5. Escribe pruebas en `tests/test_your_cog.py`

## Una nota sobre código generado por IA

Claude Code escribió este proyecto. Puedes usar Claude Code u otras herramientas de IA para contribuir. Solo asegúrate de que el código funcione, tenga pruebas y sea coherente.
