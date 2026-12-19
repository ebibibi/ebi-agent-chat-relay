# Automatización y API REST

[Volver al inicio](../README.md)

## Automatización con GitHub + Claude Code

### Ejemplo: Sincronización Automática de Documentación

En cada push a `main`, Claude Code:
1. Trae los últimos cambios y analiza el diff
2. Actualiza la documentación en inglés
3. Traduce al japonés (o a cualquier idioma objetivo)
4. Crea un PR con un resumen bilingüe
5. Habilita auto-merge — hace merge automáticamente cuando pasa CI

**GitHub Actions:**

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

**Configuración del bot:**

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

**Seguridad:** Los prompts se definen del lado del servidor. Los webhooks solo seleccionan qué disparador activar — sin inyección arbitraria de prompts.

### Ejemplo: Auto-Aprobar PRs del Propietario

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
      contents: write
    steps:
      - env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: |
          gh pr review "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --approve
          gh pr merge "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --auto --squash
```

## Tareas Programadas

Registra tareas periódicas de Claude Code en tiempo de ejecución — sin cambios de código, sin redespliegues.

Desde dentro de una sesión de Discord, Claude puede registrar una tarea:

```bash
# Claude calls this inside a session:
curl -X POST "$CCDB_API_URL/api/tasks" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Check for outdated deps and open an issue if found", "interval_seconds": 604800}'
```

O regístralas desde tus propios scripts:

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Weekly security scan", "interval_seconds": 604800}'
```

El ciclo maestro de 30 segundos recoge las tareas vencidas y genera sesiones de Claude Code automáticamente.

## Auto-Actualización

Actualiza el bot automáticamente cuando se publica una nueva versión:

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

#### Disparador Manual vía `/upgrade`

Cuando `slash_command_enabled=True`, cualquier usuario autorizado puede ejecutar `/upgrade` directamente en Discord para disparar el mismo pipeline de actualización — sin necesidad de webhook. El comando funciona tanto desde canales de texto como desde hilos (ejecutarlo dentro de un hilo crea el hilo de actualización en el canal padre). Respeta las puertas `upgrade_approval` y `restart_approval`, crea un hilo de progreso y maneja con elegancia las ejecuciones concurrentes (responde de forma efímera si ya hay una actualización en curso).

Antes de reiniciar, `AutoUpgradeCog`:

1. **Captura una instantánea de las sesiones activas** — Recopila todos los hilos con sesiones de Claude en ejecución (mediante duck typing: cualquier Cog con un dict `_active_runners` se descubre automáticamente).
2. **Drena** — Espera a que las sesiones activas terminen de forma natural.
3. **Marca para reanudar** — Guarda los IDs de los hilos activos en la tabla de reanudaciones pendientes. En el siguiente inicio, esas sesiones se reanudan con un prompt que prioriza la seguridad: Claude informa en qué estaba trabajando y pide al usuario que vuelva a confirmar antes de reanudar cualquier trabajo de implementación (cambios de código, commits, PRs). Esto evita acciones no deseadas después de que la compresión de contexto pudo haber borrado el estado de aprobación de la tarea.
4. **Reinicia** — Ejecuta el comando de reinicio configurado.

Cualquier Cog con una propiedad `active_count` se descubre y drena automáticamente:

```python
class MyCog(commands.Cog):
    @property
    def active_count(self) -> int:
        return len(self._running_tasks)
```

El marcado de sesiones es totalmente opt-in — solo se activa cuando `setup_bridge()` ha inicializado la base de datos de sesiones (el valor por defecto). Cuando está habilitado, las sesiones se reanudan con la continuidad de `--resume` para que Claude Code pueda retomar la conversación exactamente donde la dejó.

> **Cobertura:** `AutoUpgradeCog` cubre los reinicios disparados por actualización. Para *todos los demás* apagados (`systemctl stop`, `bot.close()`, SIGTERM), `ClaudeChatCog.cog_unload()` proporciona una segunda red de seguridad automática.

## REST API

REST API opcional para notificaciones y gestión de tareas. Requiere aiohttp:

```bash
uv add "claude-code-discord-bridge[api]"
```

### Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/api/health` | Verificación de salud |
| POST | `/api/notify` | Enviar notificación inmediata |
| POST | `/api/schedule` | Programar una notificación |
| GET | `/api/scheduled` | Listar notificaciones pendientes |
| DELETE | `/api/scheduled/{id}` | Cancelar una notificación |
| POST | `/api/tasks` | Registrar una tarea programada de Claude Code |
| GET | `/api/tasks` | Listar tareas registradas |
| DELETE | `/api/tasks/{id}` | Eliminar una tarea |
| PATCH | `/api/tasks/{id}` | Actualizar una tarea (activar/desactivar, cambiar horario) |
| POST | `/api/spawn` | Crear un nuevo hilo de Discord e iniciar una sesión de Claude Code (no bloqueante); pasa `auto_start: false` para diferir Claude hasta la primera respuesta del usuario |
| POST | `/api/ingest` | Spawn externo autenticado (extensión de navegador / webhook) con adjuntos en base64; devuelve un `result_id` cuando la recuperación de resultados está configurada |
| GET | `/api/ingest/{result_id}` | Sondear la respuesta final de la sesión generada (`status`/`result`/`error`/`thread_id`) |
| POST | `/api/mark-resume` | Marcar un hilo para reanudación automática en el próximo inicio del bot |
| GET | `/api/lounge` | Leer los mensajes recientes del AI Lounge |
| POST | `/api/lounge` | Publicar un mensaje en el AI Lounge (con `label` opcional) |
| GET | `/api/sessions` | Listar cada sesión — activa y almacenada — con estado, directorio de trabajo y última nota del lounge (`state=running`, `exclude_thread`, `limit`) |
| GET | `/api/threads/{thread_id}/messages` | Leer la conversación de otro hilo, del más antiguo al más reciente (`limit`) |
| POST | `/api/claims` | Reclamar un recurso antes de trabajar en él — 201 cuando se adquiere, 409 con el titular cuando está tomado |
| GET | `/api/claims` | Listar las reclamaciones activas (filtro `resource` opcional) |
| DELETE | `/api/claims` | Liberar una reclamación (`resource`, `thread_id`, `force=true` opcional) |
| POST | `/api/threads/{thread_id}/message` | Retransmitir un mensaje de una sesión a otra (`text`, `from_thread`, `mode`, `hop`) |

```bash
# Send notification (embed format, default)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Build succeeded!", "title": "CI/CD"}'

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
  -d '{"prompt": "Daily standup summary", "interval_seconds": 86400}'
```
