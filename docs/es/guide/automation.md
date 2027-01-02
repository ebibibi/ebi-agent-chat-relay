# Automatización, programador y API REST

← Volver al [README](../README.md) · [Qué puedes hacer](features.md) · [Referencia de funciones](reference.md) · [Primeros pasos](getting-started.md) · **Automatización, programador y API REST** · [Arquitectura y contexto del proyecto](architecture.md)

## Programaciones integradas en la Console

Abre **🗓 Schedules → ⚙️ AI of your jobs, and check details**; las programaciones integradas están arriba. Un administrador registra trabajos de confianza al arrancar. No necesitas Workspace. Aquí no puedes introducir comandos ni rutas. Los ajustes de IA bajo la lista se aplican a tus [trabajos privados](../../private-jobs.md#jobs-that-use-an-ai).

Toda Console incluye **Goal consistency check**. Busca trabajo abierto en objetivos ya alcanzados y registros que se contradicen, sin IA y sin editar nada. Empieza en pausa: elige **Run once** para probarla y después **Enable** para ejecutarla cada 24 horas.

![Automatización: Goal consistency check tras una ejecución, con Enable, Run once e historial de ejecuciones](../../images/guide/en/automation.png)

<sub>Datos de ejemplo ficticios. Vuelve a generarlos con [`scripts/docs_screenshots/run.sh`](../../../scripts/docs_screenshots/run.sh).</sub>

- **Enable** inicia la programación. **Pause** detiene las próximas ejecuciones. **Cancel and pause** además solicita cancelar la ejecución activa. No puede deshacer el trabajo ya hecho.
- **Run once** funciona incluso en pausa. **Refresh** muestra la próxima ejecución y el último resultado en la hora local de tu dispositivo. Despliega **Run history** para ver horas de inicio y fin, intentos y ajustes de tiempo de espera.
- **Pending review** significa que debes revisar la salida del trabajo. La programación habitual continúa sin reintento automático para ese resultado. Tras un fallo, un tiempo de espera agotado o una interrupción, revisa los registros y los resultados parciales antes de **Retry once** para no repetir efectos secundarios. Si ya hay una ejecución activa, actualiza en lugar de volver a enviarla.

## Automatización con GitHub y Claude Code

### Ejemplo de sincronización automática de documentación

Cada vez que se envían cambios a `main`, Claude Code realiza estos pasos.
1. Descarga los últimos cambios y analiza las diferencias
2. Actualiza la documentación en inglés
3. Traduce al japonés (o a los idiomas de destino)
4. Crea una PR con un resumen bilingüe
5. Activa la fusión automática, que se realiza cuando pasa la CI

**GitHub Actions**

```yaml
# .github/workflows/docs-sync.yml
name: Documentation Sync
on:
  push:
    branches: [main]
jobs:
  trigger:
    if: "!contains(github.event.head_commit.message, '[docs-sync]')"
    runs-on: ubuntu-latest
    steps:
      - run: |
          curl -X POST "${{ secrets.DISCORD_WEBHOOK_URL }}" \
            -H "Content-Type: application/json" \
            -d '{"content": "🔄 docs-sync"}'
```

**Configuración del bot**

```python
from claude_discord import WebhookTriggerCog, WebhookTrigger, ClaudeRunner

runner = ClaudeRunner(command="claude", model="sonnet")

triggers = {
    "🔄 docs-sync": WebhookTrigger(
        prompt="Analyze changes, update docs, create a PR with bilingual summary, enable auto-merge.",
        working_dir="/home/user/my-project",
        timeout=600,
    ),
}

await bot.add_cog(WebhookTriggerCog(
    bot=bot,
    runner=runner,
    triggers=triggers,
    channel_ids={YOUR_CHANNEL_ID},
))
```

**Seguridad** — Las instrucciones se definen en el servidor. Los webhooks solo eligen qué disparador activar, sin posibilidad de inyectar instrucciones arbitrarias.

### Ejemplo de aprobación automática de PR del propietario

```yaml
# .github/workflows/auto-approve.yml
name: Auto Approve Owner PRs
on:
  pull_request:
    types: [opened, synchronize, reopened]
jobs:
  auto-approve:
    if: github.event.pull_request.user.login == 'your-username'
    runs-on: ubuntu-latest
    permissions:
      pull-requests: write
    steps:
      - name: Approve with the workflow token
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr review "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --approve
      - name: Enable auto-merge as the repository owner
        env:
          GH_TOKEN: ${{ secrets.ADMIN_PAT }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr merge "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --auto --squash
```

Usa un token del propietario con permisos limitados para `ADMIN_PAT`, guárdalo como secreto de Actions del repositorio y protege el flujo como cualquier credencial de publicación. El token importa porque la fusión se atribuye a quien activa la fusión automática. Una fusión atribuida a `GITHUB_TOKEN` no emite el evento `push` ni cierra las incidencias mencionadas mediante `Closes #123`. Una atribuida al propietario hace ambas cosas. Coloca las tareas posteriores en otro flujo que se active mediante `push` a `main` para evitar mantener este trabajo abierto en un bucle de consultas. Consulta las mediciones y las ventajas e inconvenientes en [docs/merge-events.md](../merge-events.md).

## Tareas programadas

Registra tareas periódicas de Claude Code durante la ejecución sin cambiar código ni volver a desplegar. Para los días de la semana, los trabajos puntuales, los resultados de las ejecuciones y la [pregunta sobre una tarea que sigue fallando](../../schedules.md#a-task-that-keeps-failing), consulta [Programaciones](../../schedules.md). Para ejecutar a su hora un comando propio sin IA, usa un [trabajo privado](../../private-jobs.md).

Claude puede registrar una tarea desde una sesión de Discord.

```bash
# Claude calls this inside a session:
curl -X POST "$CCDB_API_URL/api/tasks" \
  -H "Content-Type: application/json" \
  -d '{"name": "outdated-deps", "prompt": "Check for outdated deps and open an issue if found", "interval_seconds": 604800}'
```

También puedes registrarla desde tus propios scripts.

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"name": "security-scan", "prompt": "Weekly security scan", "interval_seconds": 604800}'
```

El bucle principal detecta cada 30 segundos las tareas pendientes de ejecución e inicia sesiones de Claude Code automáticamente.

### Asignar una tarea a un backend y un modelo fijos

Una tarea usa el backend al que apunta `/backend` cuando se activa. Suele ser lo deseado, pues al cambiar el despliegue a Codex los trabajos nocturnos también cambian. Hay excepciones. Un resumen económico debe usar un modelo pequeño independientemente de lo que usen las personas y una tarea escrita para las herramientas de un agente concreto no debería pasar a otro sin avisar.

`backend` fija el backend y `model` fija el modelo dentro de él.

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{"name": "nightly-digest", "prompt": "Summarise today'"'"'s commits",
       "interval_seconds": 86400, "channel_id": 123,
       "backend": "codex", "model": "gpt-5.6-sol"}'
```

- `backend` debe ser uno de estos valores: `claude`, `codex`, `local`, `agui`, `pi`, `antigravity`.
- `model` es texto libre y admite los mismos identificadores que `/model set`, pero solo es válido **junto con un backend**, pues cada identificador pertenece a uno. Enviar solo el modelo devuelve `400` y evita crear una tarea que fallaría cada noche según el backend activo.
- Si omites ambos, nada cambia. La tarea sigue la configuración del hilo o la global, como todas las tareas existentes.
- `PATCH /api/tasks/{id}` establece o cambia la asignación y `null` la elimina. Por el mismo motivo, se rechaza quitar el backend si aún hay un modelo fijo.
- `/effort` **no** queda fijo. Se obtiene de los ajustes del backend donde termine la tarea, así que los cambios de esfuerzo también se aplican a tareas con asignación fija.

### Anonimizar una tarea

Envía `"anonymize": true` al registrar una tarea y sus conversaciones se [anonimizarán](../../anonymize-contexts.md). Debe ser un booleano; cualquier otro valor devuelve `400`. Omitirlo no desactiva la anonimización cuando un contexto o el valor predeterminado la activan. `PATCH` ignora `anonymize`: para cambiarlo, elimina la tarea y vuelve a registrarla. Solo los backends `claude` y `codex` pueden ejecutarse con anonimización; en cualquier otro se rechaza la ejecución. Codex necesita su [inicio de sesión de ChatGPT](../../anonymization.md#codex).

Una tarea también se anonimiza cuando `from_thread` o `thread_id` indican una conversación anonimizada al registrarla, incluso con `"anonymize": false`. `from_thread` tiene el mismo efecto al modificar una tarea con `PATCH`.

## Actualización automática

Actualiza automáticamente el bot al publicarse una nueva versión.

```python
from claude_discord import AutoUpgradeCog, UpgradeConfig

config = UpgradeConfig(
    package_name="claude-code-discord-bridge",
    trigger_prefix="🔄 bot-upgrade",
    working_dir="/home/user/my-bot",
    restart_command=["sudo", "systemctl", "restart", "my-bot.service"],
    restart_approval=True,       # React ✅ in thread, or click button in channel
    slash_command_enabled=True,  # Enable /upgrade slash command (opt-in, default False)
)

await bot.add_cog(AutoUpgradeCog(bot, config))
```

#### Activación manual mediante `/upgrade`

Cuando `slash_command_enabled=True`, cualquier usuario autorizado puede ejecutar `/upgrade` directamente en Discord para iniciar la misma canalización de actualización sin webhook. El comando funciona tanto en canales de texto como en hilos (desde un hilo, crea el hilo de actualización en el canal principal). Respeta las restricciones `upgrade_approval` y `restart_approval`, crea un hilo de progreso y gestiona ejecuciones simultáneas (si ya hay una actualización en curso responde con un mensaje efímero).

El título del hilo de actualización usa los mismos indicadores de resultado que los hilos de agentes. 📋 indica que espera aprobación, ✅ que ha empezado el reinicio (o que terminó la actualización sin reiniciar) y ⚠️ que falló un paso. Una actualización que solo reservó un reinicio sigue abierta y pasa a ✅ después de ese reinicio. Las conversaciones de actualización en la consola llevan los mismos indicadores. Si el bot se reinició antes de que alguien aprobara una solicitud, esta se cierra con ✅ y la siguiente versión abre un hilo nuevo. Así la consola solo muestra la actualización que realmente te espera.

Antes de reiniciar, `AutoUpgradeCog` realiza estos pasos.

1. **Captura las sesiones activas** — Recopila todos los hilos con sesiones de Claude en ejecución (mediante tipado de pato detecta automáticamente cualquier Cog con un diccionario `_active_runners`).
2. **Espera** — Deja que las sesiones activas terminen de forma natural.
3. **Marca para reanudar** — Guarda los identificadores de hilos activos en la tabla de reanudaciones pendientes. Al arrancar de nuevo, las sesiones se reanudan con una instrucción que prioriza la seguridad. Claude informa de lo que hacía y pide al usuario una nueva confirmación antes de retomar la implementación (cambios de código, commits, PR). Así se evitan acciones involuntarias si la compresión del contexto borró el estado de aprobación de la tarea.
4. **Reinicia** — Ejecuta el comando de reinicio configurado.

Se detecta automáticamente cualquier Cog con una propiedad `active_count` y se espera a que termine.

```python
class MyCog(commands.Cog):
    @property
    def active_count(self) -> int:
        return len(self._running_tasks)
```

El marcado de sesiones es totalmente opcional. Solo se activa si `setup_bridge()` ha inicializado la base de datos de sesiones (opción predeterminada). Cuando está activo, las sesiones se reanudan con continuidad mediante `--resume` para que Claude Code pueda retomar la conversación exactamente donde la dejó.

> **Cobertura** — `AutoUpgradeCog` cubre reinicios por actualización. Para *todos los demás* apagados (`systemctl stop`, `bot.close()`, SIGTERM), `ClaudeChatCog.save_running_turns()` ofrece una segunda protección automática, tanto para los hilos de Discord como para las conversaciones de la Console. Los turnos cortados por una caída se recuperan por separado; consulta [Fiabilidad en ejecución](../../runtime-reliability.md#turns-cut-off-by-a-crash).

## API REST

API REST opcional para notificaciones y gestión de tareas. Requiere aiohttp.

```bash
uv sync --extra api
```

### Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/api/health` | Comprobar el estado del servicio |
| POST | `/api/notify` | Enviar una notificación inmediata (`channel_id` también puede ser el identificador de una conversación de [Ebi AI Console](../../console.md), en cuyo caso el mensaje se publica allí sin menciones de Discord). Los campos opcionales `kind` (`action` / `incident` / `fyi`) y `key` dirigen avisos sin destino accesible a una tarjeta, un hilo de investigación o un resumen diario. Consulta los [tipos de aviso](../../notice-kinds.md) |
| POST | `/api/schedule` | Programar una notificación |
| GET | `/api/scheduled` | Enumerar las notificaciones pendientes |
| DELETE | `/api/scheduled/{id}` | Cancelar una notificación |
| POST | `/api/tasks` | Registrar una tarea programada de Claude Code, periódica, en determinados `weekdays` o una sola vez con `run_at` ([campos](../../schedules.md#register-through-the-api)); `anonymize: true` [anonimiza sus conversaciones](#anonimizar-una-tarea) |
| GET | `/api/tasks` | Enumerar las tareas registradas |
| GET | `/api/tasks/{id}/runs` | Enumerar las últimas 20 ejecuciones de la tarea, de la más reciente a la más antigua, con [estado](../../schedules.md#results), conversación y error |
| DELETE | `/api/tasks/{id}` | Eliminar una tarea |
| PATCH | `/api/tasks/{id}` | Actualizar una tarea (activar/desactivar, cambiar horario, fijar backend/modelo) |
| GET | `/api/skills/{name}` | Una habilidad incluida con el relay, en Markdown |
| POST | `/api/spawn` | Crear un hilo de Discord e iniciar una sesión de Claude Code sin bloquear. Pasa `auto_start: false` para aplazar el agente hasta la primera respuesta del usuario, que le llega [con la publicación inicial como contexto](features.md#creación-programática-de-sesiones) (una tarjeta pregunta si se debe empezar), `user_id` para añadir al solicitante al hilo o `ai` (`{backend, model, effort, connection}`) para fijar la IA del hilo en todos sus turnos (consulta [backends](../../backends.md#choosing-the-ai-per-spawn)). Devuelve 409 cuando `parent_thread_id` es una [sesión de objetivos](../goals.md#dedicar-tiempo-a-tus-objetivos), que no inicia ningún otro trabajo |
| POST | `/api/ingest` | Crear una sesión externa autenticada (extensión del navegador / webhook) con adjuntos en base64. Devuelve `result_id` si está configurada la recuperación de resultados |
| GET | `/api/ingest/{result_id}` | Consultar periódicamente la respuesta final de la sesión creada (`status`/`result`/`error`/`thread_id`) |
| GET | `/api/ingest/summary` | Leer el resumen acumulado y `marker` de un hilo largo de ingesta mediante `key` (requiere token de ingesta) para que el cliente exporte solo las diferencias |
| POST | `/api/ingest/summary` | Guardar un resumen acumulado actualizado (`result_id` + `summary`) desde la sesión en el plano de control de localhost. ccdb avanza `marker` a partir de la fila de ingesta |
| DELETE | `/api/ingest/summary` | Borrar el resumen almacenado de `key` para forzar un resumen completo en la próxima ingesta |
| POST | `/api/teams/sync/plan` | Consultar qué falta en la réplica de un hilo de origen. Envía identificadores y hashes y recibe `want_messages`/`want_attachments`/`newest_have_mid` (requiere token de ingesta) |
| POST | `/api/teams/sync/push` | Guardar cada mensaje solicitado en un archivo de la bóveda, con adjuntos y un `chain.jsonl` que solo admite adiciones |
| POST | `/api/teams/sync/ignore` | Detener (`ignore: true`) o reanudar (`ignore: false`) el seguimiento de adjuntos faltantes de un hilo. Los archivos ignorados salen de `pending`/`unavailable`, dejan de solicitarse y siguen figurando en `ignored` y en el README |
| POST | `/api/teams/reply/status` | Solo lectura, requiere token de ingesta. Indica el estado de la última respuesta de un hilo según los mensajes en pantalla (`none`, `generating`, `ready`, `unverified`, `stale`, `posted` o `failed`), con el cuerpo y los cambios |
| POST | `/api/teams/reply/done` | Requiere token de ingesta. La persona ya respondió. Cierra todos los hilos de respuesta creados para ese hilo de Teams como el botón Done de la consola. 409 si hay alguno en ejecución (no cierra ninguno), 404 si no existe ninguno |
| POST | `/api/teams/reply/stop` | Requiere token de ingesta. Detiene el turno activo de cada hilo de respuesta creado para ese hilo de Teams como el botón Stop de la consola. `stopped: []` si ninguno está en ejecución, 404 si no existe ninguno |
| POST | `/api/mark-resume` | Marcar un hilo para reanudarlo automáticamente al arrancar de nuevo el bot |
| GET | `/api/lounge` | Leer mensajes recientes de AI Lounge |
| POST | `/api/lounge` | Publicar un mensaje en AI Lounge (con `label` opcional). Devuelve un campo `hint` si el mensaje supera los 200 caracteres |
| GET | `/api/sessions` | Enumerar todas las sesiones activas y almacenadas con estado, directorio de trabajo y última nota de la sala (`state=running`, `exclude_thread`, `limit`) |
| GET | `/api/slots` | Cola de plazas de sesión con `max_slots`, hilos que ocupan una plaza (`running`) y cola en orden de inicio (`waiting`) |
| GET | `/api/restart` | Estado del reinicio reservado con `reserved`, `phase` (`idle` / `draining` / `restarting`), cantidades en ejecución y en espera, `last_error` |
| POST | `/api/restart` | Reservar un reinicio. Retiene la cola, reinicia cuando ya no queda nada en ejecución y reproduce todo lo encolado (202, 200 si ya estaba reservado) |
| DELETE | `/api/restart` | Cancelar la reserva y reanudar la cola. Una conversación que iba a continuar tras el reinicio recibe una tarjeta si nada más la hace avanzar (404 sin reserva, 409 reinicio en curso) |
| POST | `/api/slots/{thread_id}/{action}` | Gestionar la cola mediante `prioritize` / `defer` para un hilo en espera o `pause` para uno activo (404 estado incorrecto, 409 conflicto como `nothing_waiting`, 503 sin límite configurado) |
| GET | `/api/search` | Buscar un hilo anterior por palabra clave mediante `LIKE` en resumen y directorio de trabajo. Añade `body=1` para buscar también en transcripciones locales de Claude con grep (cada coincidencia incluye `snippet` y `source`). Devuelve cada resultado con un `deep_link` de Discord (`q` obligatorio, `origin` opcional, `limit` máximo 50) |
| GET | `/api/threads/{thread_id}/messages` | Leer la conversación de otro hilo empezando por lo más antiguo (`limit`) |
| POST | `/api/claims` | Reservar un recurso antes de trabajar en él. 201 si se consigue, 409 con el titular si está ocupado |
| GET | `/api/claims` | Enumerar reservas activas (filtro `resource` opcional) |
| DELETE | `/api/claims` | Liberar una reserva (`resource`, `thread_id`, `force=true` opcional) |
| POST | `/api/threads/{thread}/board-snapshot` | Obtén una sola vez por la interfaz de bucle local la [lista de Console compartida con este hilo](../../console.md#test-menu-navigation-with-local-data). Además de la autenticación que requiera la API, envía la clave `CCDB_BOARD_KEY` del hilo en la cabecera `X-Board-Key`. Devuelve 403 si la solicitud no es local o la clave no es válida y 404 si la instantánea no existe, ha caducado o ya se ha utilizado. |
| POST | `/api/waits` | Terminar el turno mientras se ejecuta la CI. Registra una comprobación (`thread_id`, `argv`, `pending_exit_codes` y/o `done_values`, opcionales `interval_seconds`, `timeout_seconds`, `label`, `note`, `cwd`). El hilo se reanuda al indicarse la finalización, agotarse el tiempo o fallar 5 veces seguidas. 201 creada, 200 si ya se espera la misma comprobación, 429 si se supera el límite, 503 si las esperas están desactivadas. Consulta [docs/waits.md](../../waits.md) |
| GET | `/api/waits` | Esperas activas con el último resultado de su comprobación (`thread_id` opcional). `status=undeliverable` muestra en su lugar las esperas terminadas cuyo resultado no llegó a ninguna conversación, con el motivo en `delivery_error`; 400 para cualquier otro `status` salvo `active`. Consulta [Esperas no entregadas](../../waits.md#undeliverable-waits) |
| DELETE | `/api/waits/{id}` | Cancelar una espera (con `thread_id`, solo si pertenece a ese hilo) |
| POST | `/api/threads/{thread_id}/message` | Transmitir un mensaje de una sesión a otra (`text`, `from_thread`, `mode`, `hop`) |
| POST | `/api/threads/{thread_id}/candidate` | Proponer cerrar un hilo como candidato a finalización (antepone `🏁` al título, idempotente). Solo una persona lo marca como terminado |
| POST | `/api/threads/{thread_id}/done` | Igual que `/candidate`, conservado para instrucciones existentes |
| POST | `/api/threads/{thread_id}/complete` | Cerrar un hilo **solo a petición explícita del usuario**, con el mismo efecto que Done en la consola. Cuerpo `{"from_thread": <caller>, "user_request": "<the user's words>"}`. El solicitante puede cerrarse a sí mismo o cerrar un hilo que haya creado a cualquier profundidad. 400 sin `user_request`, 403 fuera de la familia del solicitante, 409 si el destino sigue en ejecución |
| POST | `/api/threads/{thread_id}/waiting` | Marcar un hilo en espera de una respuesta humana (antepone `❓` al título, sustituye `✅`/`⚠️`, se elimina al recibir la siguiente respuesta humana, idempotente) |
| POST | `/api/threads/{thread_id}/review` | Indicar que un hilo tiene una entrega para revisión humana (antepone `👀` al título, sustituye cualquier otro indicador de resultado, se elimina al recibir la siguiente respuesta humana, idempotente) |
| POST | `/api/threads/{thread_id}/action` | Marcar un hilo pendiente de una tarea que la persona debe realizar fuera del chat (antepone `📋` al título, sustituye cualquier otro indicador de resultado, se elimina al recibir la siguiente respuesta humana, idempotente) |

Los cuatro endpoints de marcado devuelven `200` con `marked` o `unchanged`, o bien `202` con `queued` si el cambio de nombre espera por el límite de frecuencia de Discord (se aplica en segundo plano, no reintentes).

```bash
# Send notification (embed format, default)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Build succeeded!", "title": "CI/CD"}'

# A notice the person must act on: a card on the Console's secretary home
curl -X POST http://localhost:8080/api/notify \
  -H "Content-Type: application/json" \
  -d '{"message": "Meeting starts in 21 minutes", "kind": "action", "key": "meeting:weekly"}'

# Send plain text notification (no embed)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Deployment done!", "format": "text"}'

# Send a Discord Poll
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Vote now",
    "poll": {
      "question": "Which release track?",
      "answers": ["Stable", "Beta", "Nightly"],
      "duration_hours": 24,
      "allow_multiselect": false
    }
  }'

# Register a recurring task
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"name": "daily-standup", "prompt": "Daily standup summary", "interval_seconds": 86400}'
```

---

[Qué puedes hacer](features.md) · [Referencia de funciones](reference.md) · [Primeros pasos](getting-started.md) · **Automatización, programador y API REST** · [Arquitectura y contexto del proyecto](architecture.md)
