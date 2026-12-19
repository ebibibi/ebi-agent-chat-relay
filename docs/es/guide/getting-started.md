# Primeros pasos y configuración

[Volver al inicio](../README.md)

## Inicio Rápido — Claude o Codex en Discord en 5 Minutos

**Prerrequisitos:**

- Python 3.12+
- Al menos uno de:
  - [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) — instalado y autenticado (`claude login`). Recomendado para suscriptores de Anthropic Pro/Max.
  - [OpenAI Codex CLI](https://github.com/openai/codex) — `npm install -g @openai/codex` y luego `codex login`. Usa tu suscripción ChatGPT Plus/Pro/Business existente.
- Puedes instalar ambos. Cambia entre ellos en tiempo de ejecución con `/backend` (ver [Cambio de Backend](features.md#cambio-de-backend--claude--codex-bajo-demanda)).

**Soporte de plataformas:** Principalmente desarrollado y probado en **Linux**. macOS y Windows son compatibles y pasan CI, pero reciben menos pruebas en el mundo real — se agradecen los reportes de errores.

### Paso 1 — Crear un Bot de Discord (una vez, ~2 minutos)

1. Ve a [discord.com/developers/applications](https://discord.com/developers/applications) → **New Application**
2. Navega a **Bot** → habilita **Message Content Intent** en Privileged Gateway Intents
3. Copia el **Token** del bot
4. Ve a **OAuth2 → URL Generator**: Scopes `bot` + `applications.commands`, Permisos: Send Messages, Create Public Threads, Send Messages in Threads, Add Reactions, Manage Messages, Read Message History
5. Abre la URL generada → invita al bot a tu servidor

### Paso 2 — Ejecutar el Asistente de Configuración

Sin necesidad de clonar ni editar `.env` — el asistente lo hace por ti:

```bash
# With uvx (no install needed):
uvx --from "git+https://github.com/ebibibi/ebi-agent-chat-relay.git" ccdb setup

# Or after cloning:
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv run ccdb setup
```

El asistente hará lo siguiente:
1. Validar tu token del bot contra la API de Discord
2. **Listar automáticamente los canales disponibles** — solo elige un número (sin copiar IDs)
3. Preguntar por tu directorio de trabajo y preferencia de modelo
4. Escribir `.env` y ofrecer iniciar el bot de inmediato

```
╔══════════════════════════════════════════════════════╗
║          ccdb setup — interactive wizard             ║
╚══════════════════════════════════════════════════════╝

Step 1 — Claude Code CLI
  ✅  claude found

Step 2 — Discord Bot Token
  Bot Token: [paste here]
  Validating token… ✅  Logged in as MyBot#1234

Step 3 — Discord Channel ID
  Fetching channels via Discord API… ✅  Found 5 text channel(s)

   1. #general        (My Server)
   2. #claude-code    (My Server)
   3. #dev            (My Server)
   ...

  Select channel [1-5]: 2
  ✅  #claude-code (123456789012345678)

  ...

  ✅  Written: .env
  Start the bot now? [Y/n]: y
```

### Iniciar / Detener

```bash
ccdb start    # start the bot (reads .env in current dir)
ccdb start --env /path/to/.env   # custom .env location
```

Envía un mensaje en el canal configurado — Claude responderá en un nuevo hilo.

### Ejecutar como Servicio systemd (Producción)

Para despliegues de producción, ejecuta el bot bajo systemd para que inicie al arrancar y se reinicie automáticamente en caso de fallo.

El repositorio incluye una plantilla lista para adaptar (`discord-bot.service`) y un script de pre-arranque (`scripts/pre-start.sh`). Cópialos y personalízalos:

```bash
# 1. Edit the service file — replace /home/ebi and User=ebi with your paths/user
sudo cp discord-bot.service /etc/systemd/system/mybot.service
sudo nano /etc/systemd/system/mybot.service

# 2. Enable and start
sudo systemctl daemon-reload
sudo systemctl enable mybot.service
sudo systemctl start mybot.service

# 3. Check status
sudo systemctl status mybot.service
journalctl -u mybot.service -f
```

**Qué hace `scripts/pre-start.sh`** (se ejecuta como `ExecStartPre` antes del proceso del bot):

1. **`git pull --ff-only`** — trae el código más reciente de `origin main`
2. **`uv sync`** — mantiene las dependencias en sincronía con `uv.lock`
3. **Validación de imports** — verifica que `claude_discord.main` se importe sin errores
4. **Auto-rollback** — si el import falla, revierte al commit anterior y reintenta; publica una notificación de webhook de Discord en caso de fallo o éxito
5. **Limpieza de worktree** — elimina los git worktrees obsoletos dejados por sesiones que se cayeron

El script detecta la raíz del repositorio dinámicamente (vía `readlink -f` sobre `$0`), así que funciona para cualquier usuario sin importar dónde clonó el repositorio — no se necesita editar rutas en el propio script. También descubre automáticamente el binario `uv` desde `PATH`; anúlalo con la variable de entorno `CCDB_UV_BIN` si es necesario.

El script requiere la variable `DISCORD_WEBHOOK_URL` en `.env` para las notificaciones de fallo (opcional — el script funciona sin ella).

#### PATH del Toolchain — configúralo en `.env`

systemd inicia una unidad con un `PATH` por defecto mínimo (típicamente `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`) y nunca carga `~/.bashrc` ni `~/.profile`. El bot hereda ese `PATH`, y también lo hace cada sesión de Claude/Codex que genera — las sesiones se ejecutan con el entorno del bot menos los secretos eliminados.

El resultado es confuso: una compilación que funciona en tu terminal falla dentro de una sesión de Discord, o se ejecuta silenciosamente contra un binario más antiguo a nivel de sistema, porque las herramientas instaladas bajo `~/.local/bin` o `~/.npm-global/bin` son invisibles para el servicio.

Como el servicio carga `.env` vía `EnvironmentFile=`, configurar `PATH` allí arregla el bot y cada sesión de una sola vez:

```bash
# .env — match your interactive shell's PATH
PATH=/home/you/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin
```

Reinicia el servicio (`sudo systemctl restart mybot.service`), luego confírmalo desde una sesión de Discord pidiéndole a Claude que ejecute `which node && node --version`.

### Cogs Personalizados (Extiende Sin Hacer Fork)

Añade tus propias características dejando archivos Python en un directorio — sin fork, sin subclase, sin paquete necesario:

```bash
ccdb start --cogs-dir ./my-cogs/
# Or: CUSTOM_COGS_DIR=./my-cogs ccdb start
```

Cada archivo `.py` del directorio debe exponer un `async def setup(bot, runner, components)`:

```python
from discord.ext import commands

class GreeterCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member):
        channel = self.bot.get_channel(self.bot.channel_id)
        await channel.send(f"Welcome {member.mention}!")

async def setup(bot, runner, components):
    await bot.add_cog(GreeterCog(bot))
```

Los archivos con prefijo `_` se omiten. Si un Cog falla al cargar, los demás se cargan normalmente.

Ver [`examples/ebibot/`](../../../examples/ebibot) para un ejemplo completo del mundo real con recordatorios, auto-actualización y sincronización de documentación.

**Ejemplos integrados en `examples/ebibot/cogs/`:**

| Cog | Propósito |
|-----|-----------|
| `ReminderCog` | Programación de recordatorios basada en Discord |
| `AutoUpgradeCog` | Actualización de paquete disparada por webhook |
| `DocsSyncCog` | Sincronización automática de documentación en cada push |
| `AlertResponderCog` | Monitoreo genérico de alertas — reenvía alertas de sistemas de monitoreo a Discord y dispara una sesión de investigación de Claude Code |

---

### Bot Mínimo (Instalar como Paquete)

Si ya tienes un bot de discord.py, añade ccdb como paquete en su lugar:

```bash
uv add git+https://github.com/ebibibi/ebi-agent-chat-relay.git
```

Crea un `bot.py`:

```python
import asyncio
import os
from dotenv import load_dotenv
import discord
from discord.ext import commands
from claude_discord import ClaudeRunner, setup_bridge

load_dotenv()

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
runner = ClaudeRunner(
    command="claude",
    model="sonnet",
    working_dir="/path/to/your/project",
)

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    await setup_bridge(
        bot,
        runner,
        claude_channel_id=int(os.environ["DISCORD_CHANNEL_ID"]),
        allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
    )

asyncio.run(bot.start(os.environ["DISCORD_BOT_TOKEN"]))
```

`setup_bridge()` conecta todos los Cogs automáticamente. Actualiza a la última versión:

```bash
uv lock --upgrade-package claude-code-discord-bridge && uv sync
```

#### Configuración Multi-Canal

Para desplegar el bot en múltiples canales de Discord, pasa `claude_channel_ids` además de (o en lugar de) `claude_channel_id`:

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_id=int(os.environ["DISCORD_CHANNEL_ID"]),   # primary (fallback for thread creation)
    claude_channel_ids={
        int(os.environ["DISCORD_CHANNEL_ID"]),
        int(os.environ["DISCORD_CHANNEL_ID_2"]),
    },
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

Cada canal es totalmente independiente — los mensajes en cualquiera de los canales configurados generan un nuevo hilo de sesión de Claude, y los comandos `/skill` funcionan en todos ellos. `claude_channel_id` se conserva por retrocompatibilidad y se usa como objetivo de fallback para la creación de hilos cuando el comando `/skill` se invoca fuera de un canal configurado.

#### Canales Solo-Mención

Para hacer que el bot responda **solo cuando se le @menciona** en canales específicos (útil para canales compartidos donde no quieres que el bot reaccione a cada mensaje):

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 222},
    mention_only_channel_ids={222},  # bot ignores messages in #222 unless @mentioned
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

O mediante una variable de entorno (IDs de canal separados por comas):

```
MENTION_ONLY_CHANNEL_IDS=222,333
```

Los hilos **heredan la política de su canal padre**. Un hilo que un humano crea en un canal solo-mención no inicia una sesión de Claude — de lo contrario cualquiera podría eludir la configuración simplemente abriendo un hilo. Claude interviene en tal hilo solo cuando:

- se **@menciona** explícitamente al bot en el mensaje, o
- ccdb **ya es dueño del hilo** — un hilo de sesión que creó el bot, o uno creado vía `/api/spawn`. Una vez que existe una sesión, cada respuesta se maneja normalmente sin necesidad de una mención.

Los hilos bajo canales que *no* están listados en `mention_only_channel_ids` no se ven afectados y siempre se manejan.

#### Canales de Respuesta en Línea

Para hacer que el bot responda **directamente en el canal** (sin crear un hilo) en canales específicos (útil para canales personales de comandos donde los hilos añaden desorden innecesario):

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 333},
    inline_reply_channel_ids={333},  # bot replies inline in #333, no thread created
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

O mediante una variable de entorno (IDs de canal separados por comas):

```
INLINE_REPLY_CHANNEL_IDS=333,444
```

En el modo de respuesta en línea, la respuesta de Claude se envía directamente como un mensaje en el canal en lugar de generar un nuevo hilo. Las sesiones aún se rastrean internamente, así que los mensajes de seguimiento en el canal continúan la misma sesión de Claude.

#### Canales Solo-Chat

Para ocultar la UI técnica (embeds de herramientas, bloques de pensamiento, avisos de inicio/fin de sesión, listas de tareas) y mostrar **solo las respuestas de texto de Claude** en canales específicos — útil para canales de cara al público donde observan usuarios no técnicos:

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 444},
    chat_only_channel_ids={444},  # only text shown in #444; tool details hidden
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

O mediante una variable de entorno (IDs de canal separados por comas):

```
CHAT_ONLY_CHANNEL_IDS=444,555
```

En el modo solo-chat, las solicitudes de permisos y los prompts de `AskUserQuestion` **siempre se muestran** sin importar la configuración — requieren entrada humana y deben ser visibles.

## Configuración

| Variable | Descripción | Por defecto |
|----------|-------------|-------------|
| `DISCORD_BOT_TOKEN` | Tu token del bot de Discord | (requerido) |
| `DISCORD_CHANNEL_ID` | ID del canal para el chat de Claude | (requerido) |
| `CCDB_BACKEND` | Backend CLI a usar: `claude` (Claude Code CLI) o `codex` (OpenAI Codex CLI) | `claude` |
| `CCDB_COMMAND` | Ruta o nombre del binario del CLI (reemplaza a `CLAUDE_COMMAND`). Lo usa el runner inicial elegido según `CCDB_BACKEND`; queda sustituido por las dos variables por backend de abajo cuando `/backend` cambia en tiempo de ejecución. | _(auto: `claude` o `codex`)_ |
| `CCDB_CLAUDE_COMMAND` | Ruta explícita al binario del CLI de Claude. La usa `BackendFactory` siempre que `/backend claude` esté activo, sin importar el `CCDB_BACKEND` inicial. Recurre a `CLAUDE_COMMAND`, luego a `claude` (PATH). | (opcional) |
| `CCDB_CODEX_COMMAND` | Ruta explícita al binario del CLI de OpenAI Codex. Requerida al ejecutar el bot bajo systemd (el PATH por defecto del servicio no incluye `~/.npm-global/bin`). Recurre a `codex` (PATH). | (opcional) |
| `PATH` | Ruta de búsqueda de binarios para el bot **y cada sesión CLI que genera** — las sesiones heredan el entorno del bot. Configúralo en `.env` al ejecutar bajo systemd, que inicia las unidades con un PATH mínimo y nunca lee `~/.bashrc` / `~/.profile`. Ver [PATH del Toolchain](getting-started.md#path-del-toolchain--configúralo-en-env). | (heredado del proceso padre) |
| `CCDB_MODEL` | Modelo a usar (reemplaza a `CLAUDE_MODEL`) | `sonnet` |
| `CCDB_PERMISSION_MODE` | Modo de permisos para el CLI (reemplaza a `CLAUDE_PERMISSION_MODE`) | `acceptEdits` |
| `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` | Omitir todas las verificaciones de permisos — reemplaza a `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | `false` |
| `CCDB_WORKING_DIR` | Directorio de trabajo para el CLI (reemplaza a `CLAUDE_WORKING_DIR`) | directorio actual |
| `CCDB_ALLOWED_TOOLS` | Lista separada por comas de herramientas permitidas (reemplaza a `CLAUDE_ALLOWED_TOOLS`) | (opcional) |
| `CCDB_CHANNEL_IDS` | IDs de canal adicionales, separados por comas (reemplaza a `CLAUDE_CHANNEL_IDS`) | (opcional) |
| `CLAUDE_COMMAND` | Ruta o nombre del binario del CLI de Claude (nombre heredado — prefiere `CCDB_COMMAND`). Úsalo para fijar una versión específica (p. ej. `CLAUDE_COMMAND=/usr/local/lib/node_modules/@anthropic-ai/claude-code@2.1.77/cli.js`) — útil para evitar regresiones en versiones más nuevas del CLI. | `claude` |
| `CLAUDE_MODEL` | Modelo a usar (heredado — prefiere `CCDB_MODEL`) | `sonnet` |
| `CLAUDE_PERMISSION_MODE` | Modo de permisos para el CLI (heredado — prefiere `CCDB_PERMISSION_MODE`) | `acceptEdits` |
| `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | Omitir todas las verificaciones de permisos (heredado — prefiere `CCDB_DANGEROUSLY_SKIP_PERMISSIONS`) | `false` |
| `CLAUDE_WORKING_DIR` | Directorio de trabajo para Claude (heredado — prefiere `CCDB_WORKING_DIR`) | directorio actual |
| `MAX_CONCURRENT_SESSIONS` | Máximo de sesiones CLI de Claude en paralelo en todas las rutas de código (chat, habilidades, scheduler, webhooks) | `3` |
| `SESSION_TIMEOUT_SECONDS` | Timeout de inactividad de sesión | `300` |
| `DISCORD_OWNER_ID` | ID de usuario a @mencionar cuando Claude necesita entrada | (opcional) |
| `COORDINATION_CHANNEL_ID` | ID de canal usado como fallback predeterminado para el canal AI Lounge | (opcional) |
| `MENTION_ONLY_CHANNEL_IDS` | IDs de canal, separados por comas, donde el bot solo responde cuando se le @menciona (los hilos bajo ellos heredan la política) | (opcional) |
| `INLINE_REPLY_CHANNEL_IDS` | IDs de canal, separados por comas, donde el bot responde en línea (sin crear hilo) | (opcional) |
| `CHAT_ONLY_CHANNEL_IDS` | IDs de canal, separados por comas, en modo solo-chat — solo se muestran las respuestas de texto de Claude; se ocultan todos los embeds técnicos (herramientas, pensamiento, info de sesión, todos) | (opcional) |
| `WORKTREE_BASE_DIR` | Directorio base a escanear en busca de worktrees de sesión (habilita la limpieza automática) | (opcional) |
| `CLI_SESSIONS_PATH` | Ruta a `~/.claude/projects` para el descubrimiento de sesiones CLI (habilita `/sync-sessions`) | (opcional) |
| `CUSTOM_COGS_DIR` | Directorio con archivos Cog personalizados a cargar al inicio (ver [Cogs Personalizados](getting-started.md#cogs-personalizados-extiende-sin-hacer-fork)) | (opcional) |
| `CLAUDE_ALLOWED_TOOLS` | Lista separada por comas de herramientas permitidas para el CLI de Claude (heredado — prefiere `CCDB_ALLOWED_TOOLS`) | (opcional) |
| `CLAUDE_CHANNEL_IDS` | IDs de canal adicionales (separados por comas) para configuración multi-canal (heredado — prefiere `CCDB_CHANNEL_IDS`) | (opcional) |
| `THREAD_INBOX_ENABLED` | Habilitar la bandeja de entrada persistente de hilos (clasifica sesiones como `waiting`/`done`/`ambiguous` vía `claude -p`; se muestra en el panel de hilos) | `false` |
| `THREAD_AUTO_RENAME` | Auto-renombrar los títulos de los hilos nuevos usando Claude AI — genera un título breve y descriptivo a partir del primer mensaje del usuario mediante una llamada en segundo plano a `claude -p` (nunca retrasa el inicio de la sesión) y vuelve a titular el hilo cuando su tema cambia claramente (un renombrado cada 15 minutos como máximo; se conservan las etiquetas de linaje) | `false` |
| `CCDB_CLI_ENV_FILE` | Ruta a un archivo `KEY=VALUE` cuyas variables se fusionan en el entorno del subproceso CLI en cada invocación. Los cambios surten efecto inmediatamente sin reiniciar el bot. Útil para enrutamiento temporal de API (p. ej., Azure Foundry) | (opcional) |
| `CCDB_LOG_FILE` | Ruta a un archivo de log. Cuando se define, se añade un manejador de archivo rotativo (10 MB × 5 copias) junto al manejador de stdout por defecto. Útil para monitoreo y alertas. | (opcional) |
| `API_HOST` | Dirección de enlace del REST API | `127.0.0.1` |
| `API_PORT` | Puerto del REST API (habilita el REST API cuando se define) | (opcional) |
| `CCDB_INGEST_TOKEN` | Token Bearer para `POST /api/ingest` (independiente de `api_secret`); si no se define, el endpoint responde `503` | (opcional) |
| `CCDB_INGEST_REQUIRE_COMPLETE` | Ponlo en `1` para rechazar una ingesta con `409` cuando su `attachments_manifest` demuestre que se perdieron adjuntos, en vez de iniciar una sesión con evidencia parcial | `0` |

### Modos de Permisos — Qué Funciona en Modo `-p`

Claude Code CLI se ejecuta en **modo `-p` (no interactivo)** cuando se usa a través de ccdb. En este modo, el CLI **no puede pedir permiso** — las herramientas que requieren aprobación se rechazan de inmediato. Esta es una [restricción de diseño del CLI](https://code.claude.com/docs/en/headless), no una limitación de ccdb.

| Modo | Comportamiento en modo `-p` | Recomendación |
|------|-----------------------------|---------------|
| `default` | ❌ **Todas las herramientas rechazadas** — inservible | No usar |
| `acceptEdits` | ⚠️ Edit/Write auto-aprobados, Bash rechazado (Claude recurre a Write para operaciones de archivo) | Opción mínima viable |
| `bypassPermissions` | ✅ Todas las herramientas aprobadas | Funciona, pero prefiere el flag de abajo |
| **`auto`** | ✅ **Seguridad clasificada por IA** — operaciones seguras auto-aprobadas, operaciones peligrosas bloqueadas | **Recomendado** — el mejor equilibrio entre seguridad y usabilidad |
| `plan` | ✅ Clasificado por IA (sesgo de solo lectura) — similar a auto pero más conservador | Para flujos de trabajo con mucha lectura |
| **`CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`** | ✅ **Todas las herramientas aprobadas, sin verificaciones de seguridad** | Modo "yolo" heredado — úsalo cuando el modo auto sea demasiado restrictivo |

**Nuestra recomendación:** Configura `CLAUDE_PERMISSION_MODE=auto`. El modo auto usa un clasificador de IA para aprobar automáticamente operaciones seguras (ediciones de archivos, pruebas locales, git push a la rama de trabajo) mientras bloquea las peligrosas (force push, despliegues a producción, filtración de credenciales). Esto le da a Claude autonomía completa para el trabajo de desarrollo normal sin el riesgo de "todo vale" del modo yolo.

**Fallback al modo yolo:** Si el modo auto bloquea operaciones que necesitas, configura `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true` en su lugar. Como ccdb controla quién puede interactuar con Claude vía `allowed_user_ids`, las verificaciones de permisos a nivel del CLI añaden fricción sin un beneficio de seguridad significativo. El "dangerously" del nombre refleja la advertencia de propósito general del CLI; en el contexto de ccdb, donde el acceso ya está restringido, es una elección práctica.

> **Nota:** Cuando `CLAUDE_PERMISSION_MODE` se establece en `auto` o `plan`, `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` se ignora automáticamente — estos modos tienen sus propios clasificadores de seguridad que el flag yolo anularía.

**Para un control granular**, usa `CLAUDE_ALLOWED_TOOLS` para permitir herramientas específicas sin eludir completamente los permisos:

```env
# Example: allow file operations and code execution, but not web access
CLAUDE_ALLOWED_TOOLS=Bash,Read,Write,Edit,Glob,Grep

# Example: read-only mode — Claude can explore but not modify
CLAUDE_ALLOWED_TOOLS=Read,Glob,Grep
```

Nombres de herramientas comunes: `Bash`, `Read`, `Write`, `Edit`, `Glob`, `Grep`, `WebFetch`, `WebSearch`, `NotebookEdit`. Configura `CLAUDE_PERMISSION_MODE=default` al usar esto (otros modos pueden anularlo).

**Cambios en tiempo de ejecución vía Discord:** Usa `/tools-set` para cambiar las herramientas permitidas en tiempo de ejecución sin reiniciar el bot. La configuración se persiste y surte efecto para todas las nuevas sesiones de inmediato. Usa `/tools-show` para ver la configuración actual, o `/tools-reset` para revertir al valor por defecto de `.env`.

> **Botones de permisos en Discord:** Cuando `CLAUDE_PERMISSION_MODE=default`, Claude emite eventos `permission_request` y ccdb muestra botones Permitir/Denegar en el hilo. stdin se mantiene siempre abierto (modo de entrada stream-json) para que el bot pueda enviar respuestas de vuelta a Claude. Si usas el modo `auto` o `plan`, Claude gestiona los permisos automáticamente sin requerir interacción del usuario. Cuando `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true` (modo yolo), ccdb **auto-aprueba** cualquier evento `permission_request` de inmediato — no se muestran botones Permitir/Denegar. Esto es una solución alternativa para una regresión del CLI (v2.1.78+, upstream [#35895](https://github.com/anthropics/claude-code/issues/35895)) donde `--dangerously-skip-permissions` no logra eludir la verificación de rutas sensibles a nivel de archivo.

## Configuración del Bot de Discord

1. Crea una nueva aplicación en el [Portal de Desarrolladores de Discord](https://discord.com/developers/applications)
2. Crea un bot y copia el token
3. Habilita **Message Content Intent** en Privileged Gateway Intents
4. Invita al bot con estos permisos:
   - Send Messages
   - Create Public Threads
   - Send Messages in Threads
   - Add Reactions
   - Manage Messages (para la limpieza de reacciones)
   - Read Message History
