# Primeros pasos

← Volver al [README](../README.md) · [Qué puedes hacer](features.md) · [Referencia de funciones](reference.md) · **Primeros pasos** · [Automatización, programador y API REST](automation.md) · [Arquitectura y contexto del proyecto](architecture.md)

## Inicio rápido — Claude o Codex en Discord en 5 minutos

**Requisitos previos**

- Python 3.12+
- Al menos una de estas opciones:
   - [CLI de Claude Code](https://docs.anthropic.com/en/docs/claude-code) — Instalada y autenticada (`claude login`). Recomendada para suscriptores de Anthropic Pro/Max.
   - [CLI de OpenAI Codex](https://github.com/openai/codex) — `npm install -g @openai/codex` y luego `codex login`. Usa tu suscripción actual a ChatGPT Plus/Pro/Business.
- Puedes instalar ambas y alternar durante la ejecución con `/backend` (consulta [Cambio de backend](features.md#cambio-de-backend--claude--codex--local--ag-ui--pi-bajo-demanda)).

**Plataformas compatibles** — Desarrollado, probado y ejecutado en producción en **Linux**, donde se ejecuta el conjunto completo de pruebas. En **macOS** y **Windows**, la CI instala la Console, ejecuta programaciones y la inicia automáticamente, con un sustituto de la CLI de IA. Ambos tienen poco uso real. Se agradecen informes de errores.

### Paso 1 — Crear un bot de Discord (una vez, unos 2 minutos)

1. Ve a [discord.com/developers/applications](https://discord.com/developers/applications) → **New Application**
2. En **Bot** activa **Message Content Intent** en Privileged Gateway Intents
3. Copia el **Token** del bot
4. Ve a **OAuth2 → URL Generator**, elige los ámbitos `bot` + `applications.commands` y los permisos Send Messages, Create Public Threads, Send Messages in Threads, Add Reactions, Manage Messages, Read Message History
5. Abre la URL generada e invita al bot a tu servidor

### Paso 2 — Ejecutar el asistente de configuración

El asistente se ocupa de todo sin necesidad de clonar ni editar `.env`.

```bash
# With uvx (no install needed):
uvx --from "git+https://github.com/ebibibi/ebi-agent-chat-relay.git" ccdb setup

# Or after cloning:
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv run ccdb setup
```

El asistente realiza los siguientes pasos.
1. Valida tu token de bot con la API de Discord
2. **Enumera automáticamente los canales disponibles** — Solo eliges un número sin copiar identificadores
3. Pregunta por el directorio de trabajo y el modelo preferido
4. Escribe `.env` y ofrece iniciar el bot inmediatamente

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

### Iniciar / detener

```bash
ccdb start    # start the bot (reads .env in current dir)
ccdb start --env /path/to/.env   # custom .env location
ccdb start --mode console        # web console only: no Discord, no .env needed
```

Envía un mensaje en el canal configurado y Claude responderá en un hilo nuevo.

`--mode console` necesita el [extra `console`](../../console.md#enable-it); consulta [Ejecutar sin Discord](../../console.md#run-without-discord).

Si `ccdb start` se detiene de inmediato, el mensaje indica qué hacer:

- **`No .env file found`** — ejecuta `ccdb setup` para crearlo o inicia solo la consola. Si pasaste `--env`, comprueba la ruta: el archivo que indiques debe existir, incluso con `--mode console`.
- **`Port … is already in use`** — puede que ccdb ya esté en ejecución. Detén el otro proceso o asigna un puerto libre a la variable que indica el mensaje (como `API_PORT`).

### Ejecución como servicio systemd (producción)

En producción ejecuta el bot con systemd para que arranque con el sistema y se reinicie automáticamente si falla.
Para usar solo la Console, o en macOS o Windows, consulta [Mantener las programaciones en marcha](../../always-on.md#start-by-itself).

El repositorio incluye una plantilla adaptable (`discord-bot.service`) y un script previo al arranque (`scripts/pre-start.sh`). Cópialos y personalízalos.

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

**Qué hace `scripts/pre-start.sh`** (se ejecuta como `ExecStartPre` antes del proceso del bot)

1. **`git pull --ff-only`** — Descarga el código más reciente de `origin main`
2. **`uv sync`** — Mantiene sincronizadas las dependencias con `uv.lock`
3. **Validación de importación** — Comprueba que `claude_discord.main` se importe sin errores
4. **Reversión automática** — Si falla la importación, vuelve al commit anterior y reintenta. Publica una notificación por webhook de Discord tanto si falla como si tiene éxito
5. **Limpieza de árboles de trabajo** — Elimina árboles de Git obsoletos que dejaron sesiones interrumpidas

El script detecta dinámicamente la raíz del repositorio (mediante `readlink -f` sobre `$0`). Funciona para cualquier usuario con independencia de dónde clonó el repositorio sin editar rutas en el script. También descubre automáticamente el binario `uv` desde `PATH`. Puedes cambiarlo con la variable de entorno `CCDB_UV_BIN`.

El script requiere la variable `DISCORD_WEBHOOK_URL` en `.env` para avisar de fallos (opcional, funciona sin ella).

#### PATH de herramientas — configúralo en `.env`

systemd inicia las unidades con un `PATH` mínimo (normalmente `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`) y nunca carga `~/.bashrc` ni `~/.profile`. El bot hereda ese `PATH` y también cada sesión de Claude/Codex que crea. Las sesiones usan el entorno del bot una vez retirados los secretos.

El resultado confunde. Una compilación que funciona en el terminal falla en una sesión de Discord o utiliza silenciosamente un binario anterior de todo el sistema porque el servicio no ve las herramientas instaladas en `~/.local/bin` o `~/.npm-global/bin`.

Como el servicio carga `.env` mediante `EnvironmentFile=`, configurar `PATH` allí corrige a la vez el bot y todas las sesiones.

```bash
# .env — match your interactive shell's PATH
PATH=/home/you/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin
```

Reinicia el servicio (`sudo systemctl restart mybot.service`) y compruébalo desde una sesión de Discord pidiendo a Claude que ejecute `which node && node --version`.

### Cogs personalizados (extender sin bifurcar)

Añade funciones colocando archivos Python en un directorio sin necesidad de bifurcar, crear subclases ni empaquetar.

```bash
ccdb start --cogs-dir ./my-cogs/
# Or: CUSTOM_COGS_DIR=./my-cogs ccdb start
```

Cada archivo `.py` del directorio debe exponer un `async def setup(bot, runner, components)`.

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

Se omiten archivos con prefijo `_`. Si falla la carga de un Cog, los demás se cargan normalmente.

Consulta [`examples/ebibot/`](../../../examples/ebibot) para ver un ejemplo real completo con recordatorios, actualización automática y sincronización de documentación.

**Ejemplos incluidos en `examples/ebibot/cogs/`**

| Cog | Finalidad |
|-----|---------|
| `ReminderCog` | Programación de recordatorios desde Discord |
| `AutoUpgradeCog` | Actualización del paquete activada por webhook |
| `DocsSyncCog` | Sincronización automática de documentación al enviar cambios |
| `AlertResponderCog` | Supervisión genérica de alertas. Reenvía alertas de sistemas de supervisión a Discord e inicia una sesión de investigación de Claude Code |
| `JobFailureTriageCog` | Investiga automáticamente fallos de trabajos del programador publicados como tarjetas de webhook |
| `ThreadCompletionCog` | Interpreta «el usuario eliminó el hilo» como «el trabajo terminó». Agrupa eliminaciones y archiva un registro de trabajo a partir de las transcripciones restantes. Desactivado hasta `/thread-completion on` |

---

### Bot mínimo (instalación como paquete)

Si ya tienes un bot de discord.py, añade ccdb como paquete.

```bash
uv add git+https://github.com/ebibibi/ebi-agent-chat-relay.git
```

Crea un `bot.py`.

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

`setup_bridge()` conecta todos los Cogs automáticamente. Actualiza a la última versión.

```bash
uv lock --upgrade-package claude-code-discord-bridge && uv sync
```

#### Configuración multicanal

Para desplegar el bot en varios canales de Discord, pasa `claude_channel_ids` además de `claude_channel_id` o en su lugar.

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

Cada canal es independiente. Los mensajes de cualquier canal configurado crean un hilo nuevo de sesión de Claude y los comandos `/skill` funcionan en todos. Se conserva `claude_channel_id` por compatibilidad y se usa como destino alternativo para crear hilos al invocar `/skill` fuera de los canales configurados.

#### Dónde escucha el bot — canales sin mención y @menciones

`claude_channel_ids` enumera canales que **no requieren @mención**. Todo lo publicado allí o en sus hilos va directamente a Claude. En el resto del servidor el bot responde **solo cuando alguien lo @menciona**.

La configuración describe dónde habla *libremente* ccdb. En un canal que nadie tuvo en cuenta guarda silencio por diseño y aún puedes llamarlo por su nombre desde cualquier lugar sin cambiar la configuración.

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111},          # #111: no mention needed, every message runs Claude
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
# Anywhere else in the guild: "@YourBot what do you think?" starts a session; silence otherwise.
```

Claude interviene cuando se cumple una de estas condiciones.

- El mensaje está en un **canal sin mención** (o uno de sus hilos). Es el flujo de sesión habitual. Un mensaje en el canal abre un hilo y las respuestas continúan su sesión.
- El bot recibe una **@mención en ese mensaje**. Se exige en *cada* mensaje de cualquier otro lugar, incluso hilos abiertos por ccdb. Crear un hilo no equivale a consentimiento permanente. Las personas siguen hablando entre ellas allí y una ejecución que nadie pidió solo añade ruido.

**Las menciones se responden en el mismo sitio.** No se crea ningún hilo. Una mención en un canal se responde allí y una en un hilo se responde en ese hilo. Abrir otro alejaría la respuesta de la conversación que la motivó y dejaría una sesión donde nadie lee. Si el canal o hilo ya tiene sesión, se reanuda para que otra mención continúe el trabajo.

Las menciones nunca activan mensajes directos y en todas partes se aplica primero el control por usuario (`allowed_user_ids`).

Para recuperar el comportamiento estricto anterior, donde el bot *solo* existe en los canales configurados e ignora menciones en otros, desactiva la vía de menciones.

```
CCDB_MENTION_ANYWHERE=false
```

##### Leer el contexto antes de responder

Una mención suele llegar en mitad de una conversación que Claude no ha visto. Antes de responder, ccdb antepone una transcripción de los **últimos 7 días de ese canal o hilo concreto** para responder sobre lo que realmente se debatía. Leer el hilo entero parece obvio pero sería un error. Un hilo de meses consumiría muchos tokens en contenido mayormente irrelevante. La ventana tiene tres límites, antigüedad, número de mensajes (200) y tamaño total (12 000 caracteres, recortados desde el extremo más antiguo para conservar los turnos a los que se responde).

```
CCDB_THREAD_CONTEXT_DAYS=7   # 0 disables the transcript entirely
```

En canales sin mención la transcripción solo se usa para hilos que ccdb no creó. En sus propios hilos de sesión ya vio todos los turnos y reenviarlos solo gastaría tokens.

##### Canales solo con mención (heredados)

`mention_only_channel_ids` excluye un canal del conjunto sin mención. Con las menciones activadas basta con *no incluir* el canal para lograr lo mismo. Solo resulta útil si se incluyó un canal principal y hay que excluir un secundario.

```
MENTION_ONLY_CHANNEL_IDS=222,333
```

#### Canales de respuesta directa

Para que el bot responda **directamente en el canal** sin crear un hilo en ciertos canales (útil en canales personales de comandos donde los hilos solo añaden desorden), usa esta configuración.

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 333},
    inline_reply_channel_ids={333},  # bot replies inline in #333, no thread created
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

También puedes usar la variable de entorno (identificadores de canal separados por comas).

```
INLINE_REPLY_CHANNEL_IDS=333,444
```

En este modo, la respuesta de Claude se envía como mensaje al canal sin crear un hilo. El canal entero es una conversación continua. Se mantiene un seguimiento interno de sesiones y los mensajes posteriores reanudan la misma sesión de Claude hasta que `/clear` la restablece.

#### Canales de solo chat

Para ocultar la interfaz técnica (tarjetas de herramientas, bloques de pensamiento, avisos de inicio y fin de sesión y listas de tareas) y mostrar **solo las respuestas de texto de Claude** en determinados canales, usa esta opción. Es útil en canales públicos con espectadores no técnicos.

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 444},
    chat_only_channel_ids={444},  # only text shown in #444; tool details hidden
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

También puedes usar la variable de entorno (identificadores de canal separados por comas).

```
CHAT_ONLY_CHANNEL_IDS=444,555
```

En modo de solo chat, las solicitudes de permisos y preguntas de `AskUserQuestion` **siempre se muestran** independientemente del ajuste porque requieren intervención humana y deben quedar visibles.

## Configuración

Consulta [recuperación durante la ejecución y límites del plano de control](../../runtime-reliability.md) para plazos de inactividad, reintentos de adjuntos, credenciales y reversión al arrancar.

| Variable | Descripción | Valor predeterminado |
|----------|-------------|---------|
| `DISCORD_BOT_TOKEN` | Token de tu bot de Discord | (obligatorio) |
| `DISCORD_CHANNEL_ID` | Identificador del canal para hablar con Claude | (obligatorio) |
| `CCDB_BACKEND` | Backend que se usará: `claude`, `codex`, `local`, `agui`, `pi` o `antigravity` | `claude` |
| `CCDB_COMMAND` | Ruta o nombre del binario de la CLI (anula `CLAUDE_COMMAND`). Lo usa el ejecutor inicial elegido con `CCDB_BACKEND`. Lo sustituyen las dos variables por backend siguientes cuando `/backend` cambia durante la ejecución. | _(automático: `claude` o `codex`)_ |
| `CCDB_CLAUDE_COMMAND` | Ruta explícita del binario de la CLI de Claude. La usa `BackendFactory` siempre que esté activo `/backend claude`, sea cual sea el `CCDB_BACKEND` inicial. Si falta se usa `CLAUDE_COMMAND` y luego `claude` (PATH). | (opcional) |
| `CCDB_CODEX_COMMAND` | Ruta explícita del binario de la CLI de OpenAI Codex. Necesaria con systemd (el PATH predeterminado del servicio omite `~/.npm-global/bin`). Si falta se usa `codex` (PATH). | (opcional) |
| `CCDB_CODEX_SANDBOX_OVERRIDE` | Ajuste opcional de `--sandbox` de Codex para todo el despliegue: `read-only`, `workspace-write` o `danger-full-access`. Déjalo sin definir para usar el valor de la CLI. Usa `danger-full-access` solo si confías en el aislamiento externo del equipo y las restricciones de espacios de nombres del sistema impiden iniciar el aislamiento propio de Codex. Se evita deliberadamente ofrecerlo por hilo. | (opcional) |
| `CCDB_AGUI_URL` | Endpoint HTTP(S) exacto de ejecución para `/backend agui`. Se rechazan redirecciones. | (obligatorio para `agui`) |
| `CCDB_AGUI_TOKEN` | Token bearer opcional del endpoint AG-UI. Se retira de los entornos de subprocesos de Claude/Codex. | (opcional) |
| `CCDB_AGY_COMMAND` | Ruta explícita de la CLI de Google Antigravity (`agy`) que usa `/backend antigravity`. agy se instala en `~/.local/bin`, que suele faltar en el PATH de una unidad systemd. Si falta se usa `agy` (PATH). Consulta [Antigravity](../../backends.md#google-antigravity-agy). | (opcional) |
| `CCDB_PI_COMMAND` | Ruta explícita del binario de la CLI de [pi](https://github.com/earendil-works/pi). Si falta se usa `pi` (PATH). | (opcional) |
| `CCDB_PI_ALLOW_UNSANDBOXED` | Asigna `1` para permitir que se inicie `/backend pi`. pi carece de aislamiento y de ciclo de aprobación en modos no interactivos, así que por defecto ccdb rechaza el turno para evitar ejecutarlo sin aislamiento. Consulta [backend pi](../../pi-backend.md). | `0` (el backend lo rechaza) |
| `CCDB_PI_MODEL` | Modelo predeterminado de pi, totalmente calificado (`anthropic/claude-opus-5`, `ollama/gpt-oss:120b`). Sin definir, pi elige su valor predeterminado y las credenciales de la cuenta podrían no admitirlo. `/model set` lo cambia por hilo o globalmente. Consulta [backend pi](../../pi-backend.md). | (opcional) |
| `CCDB_PI_HOME` | Directorio de configuración de pi si difiere de `~/.pi`. Solo se usa para localizar el catálogo de modelos que lee el autocompletado de `/model`. | `~/.pi` |
| `CONTEXT_LINKS_CONFIG` | Ruta del archivo JSON de enlaces de contexto que lee `ContextLinksCog`. Si falta o tiene formato incorrecto, se desactiva la función sin aviso. | `context_links.json` |
| `CCDB_PUBLIC_API_URL` | URL base de un endpoint HTTPS que redirige `/open/obsidian?vault=…&file=…` al URI `obsidian://` correspondiente. Configúralo para mostrar enlaces de contexto de Obsidian como botones de Discord en lugar de texto de tarjeta. ccdb no proporciona esta redirección. | (opcional) |
| `CCDB_PI_APPROVE_PROJECT` | Asigna `1` para permitir a pi cargar ajustes, habilidades y extensiones locales de `.pi/` del proyecto. Desactivado por defecto para que el repositorio extraído no reconfigure el agente que se ejecuta en él. | `0` |
| `CCDB_PI_CLAUDE_PLUGIN_SKILLS` | Pasa a pi como `--skill` las habilidades de cada complemento activo de Claude Code del ámbito del usuario para que un hilo de pi conserve las de Claude. Asigna `0` para desactivarlo. | `1` |
| `PATH` | Ruta de búsqueda de binarios para el bot **y cada sesión de CLI que crea**. Las sesiones heredan su entorno. Configúrala en `.env` con systemd, que inicia unidades con PATH mínimo y nunca lee `~/.bashrc` / `~/.profile`. Consulta [PATH de herramientas](#path-de-herramientas--configúralo-en-env). | (heredado del proceso principal) |
| `CCDB_MODEL` | Modelo que se usará (anula `CLAUDE_MODEL`) | `sonnet` |
| `CCDB_MODEL_DISCOVERY` | Asigna `0` para impedir que el autocompletado de `/model` consulte al endpoint de modelos de Anthropic cuáles ven tus credenciales (y lea los catálogos locales de las CLI de Codex y pi), usando siempre la lista estática de sugerencias. El descubrimiento es de solo lectura, reutiliza la autenticación de la CLI de Claude Code y ya recurre automáticamente a la lista sin conexión, sin autenticar o en Bedrock/Vertex/Foundry | `1` |
| `CCDB_PERMISSION_MODE` | Modo de permisos de la CLI (anula `CLAUDE_PERMISSION_MODE`) | `acceptEdits` |
| `CCDB_STATUS_LANG` | Idioma de las etiquetas de estado de Codex (`週次` / `クレジット` / `上限到達`). `en` las muestra como `7d` / `credits` / `limit reached` en consonancia con el inglés del resto de la interfaz. Los valores desconocidos vuelven a `ja`. Solo afecta a estas etiquetas, sin cambiar instrucciones japonesas ni coincidencias de frases. | `ja` |
| `CCDB_PERMISSION_TIMEOUT_SECONDS` | Cuánto espera respuesta una pregunta de permiso antes de darse por denegada. Consulta [Modos de permisos](#modos-de-permisos--qué-funciona-en-modo--p) | `120` |
| `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` | Omitir todas las comprobaciones de permisos, anula `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | `false` |
| `CCDB_WORKING_DIR` | Directorio de trabajo de la CLI (anula `CLAUDE_WORKING_DIR`) | directorio actual |
| `CCDB_ALLOWED_TOOLS` | Lista de herramientas permitidas separadas por comas (anula `CLAUDE_ALLOWED_TOOLS`) | (opcional) |
| `CCDB_CHANNEL_IDS` | Identificadores adicionales de canal separados por comas (anula `CLAUDE_CHANNEL_IDS`) | (opcional) |
| `CLAUDE_COMMAND` | Ruta o nombre del binario de la CLI de Claude (nombre antiguo, se prefiere `CCDB_COMMAND`). Permite fijar una versión (p. ej. `CLAUDE_COMMAND=/usr/local/lib/node_modules/@anthropic-ai/claude-code@2.1.77/cli.js`) para evitar regresiones en versiones posteriores de la CLI. | `claude` |
| `CLAUDE_MODEL` | Modelo que se usará (antiguo, se prefiere `CCDB_MODEL`) | `sonnet` |
| `CLAUDE_PERMISSION_MODE` | Modo de permisos de la CLI (antiguo, se prefiere `CCDB_PERMISSION_MODE`) | `acceptEdits` |
| `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | Omitir todas las comprobaciones de permisos (antiguo, se prefiere `CCDB_DANGEROUSLY_SKIP_PERMISSIONS`) | `false` |
| `CLAUDE_WORKING_DIR` | Directorio de trabajo de Claude (antiguo, se prefiere `CCDB_WORKING_DIR`) | directorio actual |
| `MAX_CONCURRENT_SESSIONS` | Máximo de sesiones paralelas de la CLI de Claude entre todas las vías (chat, habilidades, programador, webhooks). Si se cambia en [Ebi AI Console](../../console.md#running-work) (1–32), el límite se guarda y prevalece sobre este valor al reiniciar | `3` |
| `SESSION_TIMEOUT_SECONDS` | Tiempo límite de **inactividad** de la sesión en segundos. Se reinicia cada vez que llega salida y una transmisión activa puede durar más. Asigna `0` para desactivarlo explícitamente | `300` |
| `CCDB_PR_COMPLETION_OWNER` | Propietario de GitHub cuyas PR `session/<thread_id>` fuera de borrador activan una continuación automática única para completar el trabajo. Requiere `gh` autenticado. Vacío lo desactiva. | (opcional) |
| `DISCORD_OWNER_ID` | Identificador del usuario al que @mencionar cuando Claude necesite datos | (opcional) |
| `COORDINATION_CHANNEL_ID` | Identificador de canal alternativo predeterminado para AI Lounge | (opcional) |
| `CCDB_MENTION_ANYWHERE` | Si es verdadero, una @mención llama a Claude en cualquier canal o hilo del servidor. Asigna `false` para escuchar solo en canales configurados | `true` |
| `CCDB_THREAD_CONTEXT_DAYS` | Días de historial del canal o hilo que se anteponen a la instrucción cuando una mención activa a Claude allí (`0` desactiva) | `7` |
| `MENTION_ONLY_CHANNEL_IDS` | Identificadores de canal separados por comas excluidos del conjunto sin mención (antiguo, omitir un canal tiene ahora el mismo efecto) | (opcional) |
| `INLINE_REPLY_CHANNEL_IDS` | Identificadores separados por comas de canales con respuesta directa del bot (sin crear hilo) | (opcional) |
| `CHAT_ONLY_CHANNEL_IDS` | Identificadores separados por comas de canales de solo chat. Solo se muestran respuestas de texto de Claude y se ocultan tarjetas técnicas (herramientas, pensamiento, información de sesión, tareas) | (opcional) |
| `WORKTREE_BASE_DIR` | Directorio superior de tus repositorios donde se buscan árboles de trabajo de sesión. Muy recomendable porque las sesiones siempre reciben la orden de crear `wt-{thread_id}` y sin este ajuste nada los elimina | (opcional) |
| `CLI_SESSIONS_PATH` | Ruta de `~/.claude/projects` para descubrir sesiones de CLI (activa `/sync-sessions`) y buscar en transcripciones (`/search body:True`, `GET /api/search?body=1`). Usa por defecto la ruta estándar `~/.claude/projects` y mantiene la búsqueda sin configuración donde ya se haya ejecutado Claude Code | (opcional) |
| `CUSTOM_COGS_DIR` | Directorio de Cogs personalizados que se cargan al arrancar (consulta [Cogs personalizados](#cogs-personalizados-extender-sin-bifurcar)) | (opcional) |
| `CLAUDE_ALLOWED_TOOLS` | Herramientas permitidas para la CLI de Claude separadas por comas (antiguo, se prefiere `CCDB_ALLOWED_TOOLS`) | (opcional) |
| `CLAUDE_CHANNEL_IDS` | Identificadores adicionales de canal separados por comas para configuración multicanal (antiguo, se prefiere `CCDB_CHANNEL_IDS`) | (opcional) |
| `CCDB_SPAWN_THREAD_MARKER` | Marcador antepuesto al título de un hilo abierto por `POST /api/spawn` para distinguir en la lista los iniciados por agentes. Una cadena vacía lo desactiva | `🤖` |
| `CCDB_SPAWN_PARENT_MARKER` | Marcador antepuesto al nombre de un hilo que creó secundarios. Una cadena vacía lo desactiva | `🌳` |
| `CCDB_DONE_THREAD_MARKER` | Marcador antepuesto a un hilo que el agente declaró terminado (se borra en la siguiente respuesta humana). Una cadena vacía lo desactiva | `✅` |
| `CCDB_WAITING_THREAD_MARKER` | Marcador antepuesto si un turno termina esperando a la persona (AskUserQuestion abierta o `POST /api/threads/{id}/waiting`). Se borra en la siguiente respuesta humana. Una cadena vacía lo desactiva | `❓` |
| `CCDB_REVIEW_THREAD_MARKER` | Marcador antepuesto si un turno termina con una entrega para revisión humana (`POST /api/threads/{id}/review`). Se borra en la siguiente respuesta humana. Una cadena vacía lo desactiva | `👀` |
| `CCDB_ACTION_THREAD_MARKER` | Marcador antepuesto si el turno termina con una tarea que la persona debe hacer fuera del chat (`POST /api/threads/{id}/action`). Se borra en la siguiente respuesta humana. Una cadena vacía lo desactiva | `📋` |
| `CCDB_ERROR_THREAD_MARKER` | Marcador antepuesto si un turno termina con error. Se borra en la siguiente respuesta humana. Una cadena vacía lo desactiva | `⚠️` |
| `CCDB_SETTLE_TURNS` | Cuando un turno termina sin tarjeta, sin candidato a finalización y sin nada que reanude la conversación, pregunta una vez al agente qué sigue y, si no basta, envía una tarjeta a la persona. `0` lo desactiva. Consulta [Cómo termina un turno](../../turn-endings.md) | `1` |
| `CCDB_SCHEDULED_THREAD_MARKER` | Marcador antepuesto a un hilo mientras una tarea programada espera para publicar en él (se borra al ejecutarse, desactivarse o eliminarse la tarea). Una cadena vacía lo desactiva | `⏰` |
| `CCDB_JOBS_DIR` | Carpeta de los archivos `*.toml` que definen tus [trabajos privados](../../private-jobs.md) | `jobs.d` junto a la base de datos del relay |
| `CCDB_JOBS_HOST` | Qué ejecuta los trabajos privados: `console`, o `process` cuando lo hace `ccdb jobs serve`. Consulta [Trabajos largos](../../private-jobs.md#long-jobs-run-them-outside-the-console) | la Console, hasta que `ccdb jobs serve` los haya ejecutado una vez |
| `CCDB_AUTOMATION_JOBS_URL` | Dirección de una lista JSON con los trabajos de un programador externo, que se muestra en la pantalla Schedules. Consulta [el formato](../../schedules.md#show-the-jobs-of-your-own-scheduler) | (opcional) |
| `CCDB_WAIT_CWD_ROOTS` | Directorios bajo los que debe estar `cwd` de una comprobación de espera (separados por `os.pathsep`, verificados tras `realpath`) | directorio personal del usuario del relay |
| `THREAD_INBOX_ENABLED` | Activar la bandeja persistente de hilos (clasifica sesiones como `waiting`/`done`/`ambiguous` mediante `claude -p` y aparece en el panel de hilos) | `false` |
| `THREAD_AUTO_RENAME` | Sugiere títulos breves para los hilos nuevos de Discord y las conversaciones creadas con la captura rápida de la Console, incluso en el modo de solo Console. Una llamada en segundo plano a la CLI de Claude puede reconsiderar el título tras tres respuestas humanas y 15 minutos. Los títulos explícitos y las etiquetas existentes quedan protegidos. Consulta [títulos automáticos](reference.md#títulos-automáticos-de-las-conversaciones). | `false` |
| `CCDB_ACCOUNT_POOLS_FILE` | Ruta de un TOML con directorios de perfiles autenticados de Claude Code / Codex por backend y estrategia de selección por sesión o turno. Se valida al arrancar. Sin definir mantiene una cuenta implícita por backend. Consulta [Grupos de cuentas](../../account-pools.md) | (opcional) |
| `CCDB_CLI_ENV_FILE` | Ruta de un archivo `KEY=VALUE` cuyas variables se incorporan al entorno del subproceso de CLI en cada invocación. Los cambios se aplican inmediatamente sin reiniciar el bot. Útil para enrutamiento temporal de API (p. ej., Azure Foundry) | (opcional) |
| `CCDB_LOG_FILE` | Ruta de archivo de registro. Añade un gestor rotativo de archivo (10 MB × 5 copias) junto al gestor predeterminado de stdout. Útil para supervisión y alertas. | (opcional) |
| `API_HOST` | Dirección de escucha de la API REST | `127.0.0.1` |
| `API_PORT` | Puerto de la API REST (al definirlo se activa la API) | (opcional) |
| `CCDB_API_SECRET` | Secreto bearer opcional del plano de control, también entregado a ejecutores de sesión. Obligatorio para escuchar fuera de loopback | (opcional) |
| `CCDB_CONTROL_PLANE_HOST_GUARD` | Rechazar Host/Origin no locales y cabeceras de reenvío en el plano de control. `0` lo desactiva para proxies autenticados deliberadamente | `1` |
| `CCDB_INGEST_TOKEN` | Token bearer de `POST /api/ingest` (independiente de `api_secret`). Sin definir ⇒ el endpoint responde `503` | (opcional) |
| `CCDB_INGEST_ENTRA_TENANT_ID` / `CCDB_INGEST_ENTRA_CLIENT_ID` / `CCDB_INGEST_ENTRA_ALLOWED_OIDS` | Admitir también un token de acceso Entra ID v2 como bearer en rutas de ingesta y sincronización de Teams. Se requieren los tres valores (lista de identificadores de objeto de usuario separados por comas). Un ajuste parcial se registra y queda desactivado. Esto o `CCDB_INGEST_TOKEN` activa el servicio externo | (opcional) |
| `CCDB_INGEST_ENTRA_SCOPE` | Ámbito delegado que el token debe incluir en `scp` | `access_as_user` |
| `CCDB_INGEST_REQUIRE_COMPLETE` | Asigna `1` para rechazar la ingesta con `409` cuando `attachments_manifest` demuestre que faltan adjuntos y evitar iniciar una sesión con pruebas parciales | `0` |
| `CCDB_TEAMS_VAULT_ROOT` | Directorio donde `POST /api/teams/sync` replica hilos de origen (un archivo por mensaje). Controlado por `CCDB_INGEST_TOKEN` | `{working_dir}/teams` |
| `CCDB_CONSOLE_PORT` | Puerto del servicio de [Ebi AI Console](../../console.md) (requiere el extra `console`). La consola queda apagada si se omite y siempre exige autenticación (por defecto con clave de acceso) | (opcional) |
| `CCDB_CONSOLE_HOST` | Dirección de escucha de Ebi AI Console. Mantenla en loopback detrás de un túnel | `127.0.0.1` |
| `CCDB_CONSOLE_ACCESS_TEAM_DOMAIN` | Dominio de equipo de Cloudflare Access (`myteam.cloudflareaccess.com`) cuyos JWT verifica la consola | (opcional) |
| `CCDB_CONSOLE_ACCESS_AUD` | Etiqueta AUD de la aplicación Cloudflare Access delante de la consola | (opcional) |
| `CCDB_CONSOLE_ALLOWED_EMAILS` | Correos separados por comas autorizados mediante Access. Obligatorio con Access para que un error al editar su política mantenga cerrada la consola | (opcional) |
| `CCDB_CONSOLE_TOKEN` | Token bearer (32 caracteres o más) para clientes locales. Si se usa solo, hazlo únicamente en red privada (tailnet, túnel SSH, loopback) | (opcional) |
| `CCDB_CONSOLE_PASSKEYS` | `0` desactiva el acceso mediante claves de acceso (entonces requiere Access o un token) | `1` |
| `CCDB_CONSOLE_ORIGIN` | Orígenes separados por comas desde los que se puede usar la consola (p. ej. `https://console.example.com`). Configúralo si un proxy reescribe `Host` | (de la solicitud) |
| `CONSOLE_DRAWIO_ORIGIN` | Origen de un editor de draw.io de confianza alojado por ti, para [los diagramas de draw.io en la Console](../../drawio.md) (vista previa de desarrollo). `https://`, o `http://` solo en `localhost` / `127.0.0.1` | (opcional) |
| `CCDB_CONSOLE_SESSION_DAYS` | Duración en días del inicio de sesión en la consola | `30` |
| `CCDB_CONSOLE_ENROLL` | `1` registra al arrancar un nuevo código de configuración de un solo uso incluso si ya hay claves de acceso (recuperación tras perderlas todas) | (opcional) |
| `CCDB_CONSOLE_OIDC_ADDS_PASSKEYS` | `1` permite a una sesión de Google / Entra ID invitar un dispositivo nuevo con clave de acceso en **🔑 Passkeys → Add a device** (eliminar sigue requiriendo sesión con clave de acceso). Para dispositivos que el proveedor de identidad no admite, p. ej. sin inscripción en Intune | (opcional) |
| `CCDB_CONSOLE_TRIAGE` | `0` desactiva la [clasificación automática](../../console.md#automatic-triage) de la consola (un modelo rápido estima prioridad, plazo, siguiente paso y lugar) | `1` |
| `CCDB_CONSOLE_TRIAGE_MODEL` | Modelo de clasificación en el backend Claude (`claude --model`) | `haiku` |
| `CCDB_CONSOLE_TIDY_MODEL` | Modelo que lee los hilos para [**Let the AI check and complete**](../../console.md#letting-the-ai-check-and-complete) en el backend Claude | `sonnet` |
| `CCDB_CONSOLE_TRIAGE_CODEX_MODEL` | Modelo de clasificación en el backend Codex (`codex exec -m`) | (el más barato del catálogo de Codex) |
| `EBI_WORKSPACE_NOTES_FOLDER` | Ruta absoluta de la carpeta de notas para la [integración opcional con Workspace en la consola](../../console.md#optional-ebi-workspace). Debe contener `02_Contexts`. También acepta `CLAUDE_WORKSPACE_NOTES_FOLDER`. Sin definir comprueba `${XDG_CONFIG_HOME:-~/.config}/ebi-workspace/notes-folder` y luego las mismas variables bajo `env` en `~/.claude/settings.local.json`. No presupone una bóveda por defecto | (opcional) |

### Modos de permisos — qué funciona en modo `-p`

Al usarla mediante ccdb, la CLI de Claude Code se ejecuta en **modo `-p` (no interactivo)**. La CLI no tiene un terminal en el que preguntar, así que ccdb traslada sus preguntas de permiso a la Console, Discord o Teams, donde las permites o deniegas. Una pregunta que nadie responde en dos minutos (`CCDB_PERMISSION_TIMEOUT_SECONDS`) se da por denegada y Claude continúa sin ese paso. Para el trabajo que se ejecuta mientras no estás, elige un modo que no pregunte. Consulta [Programaciones](../../schedules.md#permissions-when-nobody-is-there).

| Modo | Comportamiento en modo `-p` | Recomendación |
|------|----------------------|----------------|
| `default` | ⚠️ Pregunta antes de las ediciones y de la mayoría de los comandos | Cuando quieres decidir cada paso y estás presente para responder |
| `acceptEdits` | ⚠️ Edit/Write se aprueban automáticamente, pregunta antes de la mayoría de los comandos Bash | El valor predeterminado. Adecuado mientras estés presente para responder |
| `bypassPermissions` | ✅ Todas las herramientas aprobadas | Funciona, pero se prefiere la opción inferior |
| **`auto`** | ✅ **Seguridad clasificada por IA** — aprueba automáticamente operaciones seguras y bloquea las peligrosas | **Recomendado** por su equilibrio entre seguridad y facilidad de uso |
| `plan` | ✅ Clasificación por IA (preferencia por solo lectura), similar a auto pero más conservadora | Para flujos con mucha lectura |
| **`CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`** | ✅ **Todas las herramientas aprobadas sin comprobaciones de seguridad** | Modo «yolo» heredado, para cuando auto resulte demasiado restrictivo |

**Recomendación del proyecto** — Configura `CLAUDE_PERMISSION_MODE=auto`. El modo auto usa un clasificador de IA para aprobar automáticamente operaciones seguras (editar archivos, pruebas locales, git push a la rama de trabajo) y bloquear las peligrosas (envíos forzados, despliegues en producción, filtración de credenciales). Así Claude tiene autonomía plena para el desarrollo habitual sin el riesgo de permitirlo todo del modo yolo.

**Alternativa con modo yolo** — Si auto bloquea operaciones necesarias, configura `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true` en su lugar. Dado que ccdb controla quién puede interactuar con Claude mediante `allowed_user_ids`, las comprobaciones de permisos de la CLI añaden fricción sin un beneficio de seguridad significativo. «dangerously» refleja la advertencia general de la CLI. En el contexto de ccdb, con acceso ya restringido, es una opción práctica.

> **Nota** — Cuando `CLAUDE_PERMISSION_MODE` vale `auto` o `plan`, se ignora automáticamente `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` porque estos modos tienen clasificadores de seguridad propios que la opción yolo anularía.

**Para un control detallado**, usa `CLAUDE_ALLOWED_TOOLS` para permitir herramientas concretas sin omitir todos los permisos.

```env
# Example: allow file operations and code execution, but not web access
CLAUDE_ALLOWED_TOOLS=Bash,Read,Write,Edit,Glob,Grep

# Example: read-only mode — Claude can explore but not modify
CLAUDE_ALLOWED_TOOLS=Read,Glob,Grep
```

Nombres habituales de herramientas: `Bash`, `Read`, `Write`, `Edit`, `Glob`, `Grep`, `WebFetch`, `WebSearch`, `NotebookEdit`. Configura `CLAUDE_PERMISSION_MODE=default` al usar esta opción (otros modos pueden anularla).

**Cambios desde Discord durante la ejecución** — Usa `/tools-set` para cambiar las herramientas permitidas sin reiniciar el bot. El ajuste se guarda y se aplica inmediatamente a todas las sesiones nuevas. Usa `/tools-show` para ver la configuración actual o `/tools-reset` para recuperar el valor predeterminado de `.env`.

> **Botones de permisos en Discord** — Cuando un modo pregunta, como `default` o `acceptEdits`, Claude emite eventos `permission_request` y ccdb muestra botones Allow/Deny en el hilo. stdin permanece siempre abierto (modo de entrada stream-json) para que el bot envíe respuestas a Claude. En modo `auto` o `plan`, Claude decide por sí mismo la mayoría de los permisos. Cuando `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true` (modo yolo), ccdb **aprueba automáticamente** de inmediato todos los eventos `permission_request` sin mostrar botones Allow/Deny. Es una solución provisional para una regresión de la CLI (v2.1.78+, incidencia original [#35895](https://github.com/anthropics/claude-code/issues/35895)) en la que `--dangerously-skip-permissions` no omite la comprobación de rutas sensibles a nivel de archivo.

## Configuración del bot de Discord

1. Crea una aplicación en [Discord Developer Portal](https://discord.com/developers/applications)
2. Crea un bot y copia el token
3. Activa **Message Content Intent** en Privileged Gateway Intents
4. Invita al bot con estos permisos:
   - Send Messages
   - Create Public Threads
   - Send Messages in Threads
   - Add Reactions
   - Manage Messages (para limpiar reacciones)
   - Read Message History

## Microsoft Teams

Teams es una interfaz **hermana** de producción con implementación propia. `claude_discord` y `claude_teams` implementan por separado el vocabulario de `claude_code_core.frontend` sin importarse entre sí y se ejecuta el mismo contrato de conformidad en ambas. Así se evita que meses después un usuario descubra una carencia en Teams.

```bash
uv sync --extra teams
python -m claude_teams manifest --out dist/teams-app.zip
```

El iniciador normal ejecuta Discord y Teams a la vez con `CCDB_FRONTENDS=discord,teams`. El receptor público verifica tokens de Bot Framework y encola actividades. El `ActivityPuller` privado las consume mediante conexiones salientes, envía cada instrucción al mismo ejecutor de sesiones de Discord y publica el resultado en Teams. El equipo de sesiones no necesita escuchar conexiones entrantes de Teams.

Teams ofrece una experiencia propia. Una respuesta que Discord fragmenta en quince mensajes llega como **uno solo** y la columna de tarjetas que Discord publica por llamada a herramientas se convierte en **una única tarjeta que se mantiene actualizada**. Teams permite 1800 operaciones por hora y conversación y el diseño de Discord gastaría todo el cupo de una sesión larga en el historial.

Se puede responder a las solicitudes. Pulsar una tarjeta genera una invocación que se contrasta con la conversación donde se publicó y resuelve la espera de la sesión. Se deniega una solicitud de permiso sin respuesta y también una cuya tarjeta no se pudo publicar. Ignorar una solicitud invisible no debe ser más seguro que ignorar una sin responder.

Teams admite consentimiento de archivos en chats personales mediante una URL de subida de un solo uso cuyo servidor se comprueba contra los dominios propios de Microsoft antes de transferir un solo byte. No se permite entregar archivos en canales y el relay de cola privada aún no transmite la invocación de consentimiento. Esta diferencia de interfaz obliga a ejecutar dos veces el contrato de conformidad. Un chat personal pasa las 18 comprobaciones y un canal falla exactamente una. La prueba verifica cuál.

A diferencia de Discord, Teams requiere un **endpoint HTTPS público**, una aplicación Entra, un Azure Bot, un paquete instalable de aplicación de Teams y una cola entre la parte pública y la privada. Los valores dependen del inquilino y ningún manifiesto universal incluido en el repositorio podría ser seguro o correcto.

Sigue la [guía completa de configuración de Teams](../../teams-setup.md) desde el registro hasta el primer recorrido Teams → agente → Teams. Consulta [Comportamiento de la interfaz de Teams](../../teams.md) para las funciones y [Modelo de seguridad del relay](../../teams-relay.md) para los límites de confianza y el funcionamiento medido.

---

[Qué puedes hacer](features.md) · [Referencia de funciones](reference.md) · **Primeros pasos** · [Automatización, programador y API REST](automation.md) · [Arquitectura y contexto del proyecto](architecture.md)
