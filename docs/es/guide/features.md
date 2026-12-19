# Funciones y coordinación

[Volver al inicio](../README.md)

## Novedades de v5

La versión 5 le da al relay **una GUI propia: Ebi AI Console**, una pantalla web, en escritorio o
móvil, donde ves todos los hilos de agentes a la vez, decides qué hacer ahora y actúas.

- **Vista Focus** (la predeterminada) responde "¿qué hago ahora?". Un modelo rápido —el más barato
  del backend que usas, en una sola llamada y sin herramientas— rellena prioridad, fecha límite,
  siguiente paso, si se puede hacer ya y si depende de un lugar. Un valor fijado por una persona
  siempre gana.
- **Actúa sin salir de la pantalla**: responde adjuntando cualquier archivo, previsualiza archivos
  en el sitio, cambia backend, modelo y effort con un selector, ajusta el límite de sesiones
  concurrentes y pausa, reanuda o detén el trabajo en curso.
- **Mantén el trabajo delegado junto a la conversación principal**: un panel plegable muestra el
  estado de hijos y nietos, los últimos informes y los recuentos de tareas completadas. Revisa un
  hijo y vuelve a la conversación padre para decidir; responder directamente a un hijo requiere
  elegirlo de forma explícita.
- **Opcional y aditiva**: no arranca nada salvo que se defina `CCDB_CONSOLE_PORT`, y Discord, Teams,
  los backends, la API REST y el planificador no cambian. Con la consola activada, el triaje
  automático está activo por defecto; `CCDB_CONSOLE_TRIAGE=0` lo desactiva.

**La versión 5.1 añade la integración con Workspace y más formas de gestionar conversaciones:**

- **Tareas de Ebi Workspace**: explora contextos y proyectos, lee resúmenes, añade, edita y
  completa tareas, e inicia trabajo de IA desde una tarea. El `status.md` del proyecto y el
  `single-actions.md` del contexto siguen siendo la fuente de verdad; las comprobaciones de
  revisión rechazan ediciones obsoletas.
- **Búsqueda de mensajes**: encuentra texto en el historial de conversaciones disponible y en las
  transcripciones locales, con extractos y enlaces al hilo correspondiente, sin llamadas a la IA.
- **Gestión de familias de hilos**: configura por separado el backend, el modelo y el effort del
  gestor y de los hijos, y selecciona varios hilos para completarlos a la vez. Completar un padre
  incluye a sus descendientes.
- **Controles de escritorio y móvil**: copia el contenido de archivos de texto y los enlaces de los
  hilos, cambia entre japonés e inglés sin perder borradores ni adjuntos, y mantén accesible el
  editor en el móvil.

Consulta las [notas de la versión 5.1.0](../../releases/v5.1.0.md), la [guía de la consola](../../console.md)
y el [ADR-0014](../../adr/0014-publish-the-ebi-ai-console-as-v5.md) (en inglés). Lo siguiente es la
**integración con el planificador**.

## Novedades de v4

La versión 4 hace explícitas dos decisiones independientes: **dónde habla la gente** y
**qué agente hace el trabajo**. Cualquier frontend compatible puede usar cualquier backend
compatible.

### Frontend × backend

| | Claude Code | OpenAI Codex | Local | AG-UI | pi |
|---|---:|---:|---:|---:|---:|
| Discord | ✅ | ✅ | ✅ | ✅ | ✅ |
| Microsoft Teams | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Discord** sigue siendo el valor por defecto sin migración. Los despliegues existentes
  arrancan exactamente igual que antes.
- **Microsoft Teams** está listo para producción mediante un pequeño receptor público y un
  `ActivityPuller` de solo salida en el host privado de sesiones. Discord y Teams pueden
  convivir en un mismo proceso con `CCDB_FRONTENDS=discord,teams`.
- **AG-UI** conecta cualquiera de las dos superficies de chat con un agente HTTP/SSE que
  implemente el Agent–User Interaction Protocol. Claude Code, Codex y el backend local
  protegido siguen disponibles.
- **pi** ejecuta la CLI de [pi](https://github.com/earendil-works/pi), que alcanza
  Anthropic, OpenAI, Google, GitHub Copilot y servidores locales compatibles con OpenAI a
  través de un único agente. No tiene sandbox en los modos no interactivos que usa ccdb, así
  que se niega a arrancar hasta que `CCDB_PI_ALLOW_UNSANDBOXED=1` declare que se confía en el
  aislamiento del propio host.

Empieza por la [guía de backends](../../backends.md). Para Teams, sigue la
[guía completa de configuración de Microsoft Teams](../../teams-setup.md) y consulta después
las referencias más detalladas de [comportamiento de la superficie](../../teams.md) y
[modelo de seguridad del relay](../../teams-relay.md).



> **Descargo de responsabilidad:** Este proyecto no está afiliado, respaldado ni tiene relación oficial con Anthropic u OpenAI. "Claude" y "Claude Code" son marcas comerciales de Anthropic, PBC; "OpenAI", "Codex" y "ChatGPT" son marcas comerciales de OpenAI. Esta es una herramienta de código abierto independiente que interactúa con Claude Code CLI y OpenAI Codex CLI.

> **Construido enteramente por Claude Code.** Todo este codebase — arquitectura, implementación, pruebas, documentación — fue escrito por el propio Claude Code. El autor humano proporcionó requisitos y dirección mediante lenguaje natural. Ver [Cómo se construyó este proyecto](architecture.md#cómo-se-construyó-este-proyecto).

## La Gran Idea: Sesiones Paralelas Sin Miedo

Cuando envías tareas a Claude Code o a OpenAI Codex en hilos de Discord separados, el bridge hace cuatro cosas automáticamente — sin importar qué backend hayas elegido:

1. **Inyección de aviso de concurrencia** — El prompt del sistema de cada sesión incluye instrucciones obligatorias: crear un git worktree, trabajar solo dentro de él, nunca tocar el directorio de trabajo principal directamente.

2. **Registro de sesiones activas** — Cada sesión en ejecución conoce a las demás. Si dos sesiones están por tocar el mismo repositorio, pueden coordinarse en lugar de entrar en conflicto.

3. **AI Lounge** — Una "sala de descanso" de sesión a sesión inyectada en cada prompt. Antes de empezar, cada sesión lee los mensajes recientes del lounge para ver qué están haciendo las otras sesiones, y reclama el repositorio, issue o archivo que está por tocar (ver [Reclamaciones de Recursos](features.md#reclamaciones-de-recursos)) para que una segunda sesión sea rechazada antes de duplicar el trabajo. Antes de operaciones disruptivas (force push, reinicio del bot, eliminación de DB), las sesiones consultan primero el lounge para no arruinar el trabajo de las demás.

4. **Superficie agnóstica al backend** — La misma UI de Discord, comandos slash, scheduler, API y Lounge funcionan igual tanto si un hilo ejecuta Claude como Codex. Mezcla backends entre hilos si quieres — p. ej. Claude para refactorizaciones, Codex para revisión de código — usando `/backend` por hilo.

```
Hilo A (función)    ──→  Claude Code  (worktree-A)  ─┐
Hilo B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Hilo C (docs)       ──→  Claude Code  (worktree-C)  ─┘    "A: refactor de auth en progreso"
                                                          "B: revisión del PR #42 lista (codex)"
                                                          "C: actualizando README"
```

Sin condiciones de carrera. Sin trabajo perdido. Sin sorpresas en los merges. Sin quedar atado a un solo backend.

## Qué Puedes Hacer

### Chat Interactivo (Móvil / Escritorio)

Usa Claude Code _o_ OpenAI Codex desde cualquier lugar donde Discord funcione — teléfono, tablet o escritorio. Cada mensaje crea o continúa un hilo que mapea 1:1 a una sesión de IA persistente. Cambia de backend en cualquier momento con `/backend claude` o `/backend codex` — por hilo, o globalmente como el nuevo valor por defecto.

### Desarrollo Paralelo

Abre múltiples hilos simultáneamente. Cada uno es una sesión de IA independiente — Claude Code o Codex — con su propio contexto, directorio de trabajo y git worktree. Patrones útiles:

- **Función + revisión en paralelo**: Inicia una función con Claude en un hilo mientras Codex revisa el PR en otro.
- **Múltiples contribuidores**: Cada miembro del equipo obtiene su propio hilo (y su backend preferido); las sesiones se mantienen conscientes entre sí a través del AI Lounge.
- **Experimenta con seguridad**: Prueba un enfoque en el hilo A mientras mantienes el hilo B en código estable.
- **A/B del mismo prompt en ambas IAs**: Genera dos hilos con la misma tarea, uno en `/backend claude` y otro en `/backend codex`, y luego compara los diffs lado a lado.

### Tareas Programadas (SchedulerCog)

Registra tareas periódicas de Claude Code desde una conversación de Discord o mediante REST API — sin cambios de código, sin redespliegues. Las tareas se almacenan en SQLite y se ejecutan en un horario configurable. Claude puede autorregistrar tareas durante una sesión usando `POST /api/tasks`.

```
/skill name:goodmorning         → ejecuta inmediatamente
Claude llama POST /api/tasks    → registra una tarea periódica
SchedulerCog (ciclo maestro 30s)→ dispara tareas vencidas automáticamente
```

### Automatización CI/CD

Dispara tareas de Claude Code desde GitHub Actions a través de webhooks de Discord. Claude se ejecuta de forma autónoma — lee código, actualiza documentación, crea PRs, habilita auto-merge.

```
GitHub Actions → Discord Webhook → Bridge → Claude Code CLI
                                                  ↓
GitHub PR ←── git push ←── Claude Code ──────────┘
```

**Ejemplo real:** En cada push a `main`, Claude analiza el diff, actualiza la documentación en inglés + japonés, crea un PR bilingüe y habilita auto-merge. Cero interacción humana.

### Sincronización de Sesiones

¿Ya usas Claude Code CLI directamente? Sincroniza tus sesiones de terminal existentes en hilos de Discord con `/sync-sessions`. Rellena los mensajes de conversación recientes para que puedas continuar una sesión CLI desde tu teléfono sin perder el contexto.

### AI Lounge

Un canal compartido de "sala de descanso" donde todas las sesiones concurrentes se anuncian, leen las actualizaciones de las demás y se coordinan antes de operaciones disruptivas.

Cada sesión recibe el contexto del lounge automáticamente como instrucciones efímeras de sistema/desarrollador (`--append-system-prompt` para Claude, `developer_instructions` para Codex), en lugar de como parte del historial de conversación. Esto evita que el contexto se acumule turno a turno, lo que de otro modo causaría errores de "Prompt is too long" en sesiones de larga duración. El contexto inyectado incluye los mensajes recientes de otras sesiones más la regla de verificar antes de hacer cualquier cosa destructiva.

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

El canal del lounge funciona además como un feed de actividad visible para humanos — ábrelo en Discord para ver de un vistazo qué está haciendo actualmente cada sesión activa de Claude.

### Observabilidad Entre Sesiones

Una nota del lounge le dice a una sesión *que* existe otro hilo. Estos dos endpoints de solo lectura le permiten ir a mirar — para que dos sesiones que empezaron en la misma tarea puedan descubrir el solapamiento en lugar de avanzar ambas a ciegas.

```bash
# Who else is alive, where are they working, what did they last announce?
curl "$CCDB_API_URL/api/sessions?exclude_thread=$DISCORD_THREAD_ID"

# Read that thread's actual conversation
curl "$CCDB_API_URL/api/threads/1529338965000192110/messages?limit=30"
```

`/api/sessions` combina tres fuentes: la tabla `sessions` (created_at, directorio de trabajo, backend), el registro en memoria (lo que cada sesión activa está haciendo *justo ahora*) y la última nota del lounge de cada hilo. Una sesión aparece con `"state": "running"` mientras un turno está en curso — incluidas las sesiones que nunca publicaron en el lounge, que es exactamente cuando esto importa. Una conversación guardada sin un turno en curso aparece con `"state": "history"`: está disponible para reanudarse, pero no significa que un agente esté esperando trabajo o la intervención del usuario. Las sesiones no tienen token propio de Discord, así que el bot realiza la lectura y los endpoints permanecen en el plano de control de localhost.

### Reclamaciones de Recursos

La observabilidad le dice a una sesión que *ocurrió* una colisión. Una reclamación la previene — sin lecturas, sin negociación, sin ida y vuelta al LLM. Una sesión reclama aquello en lo que está por trabajar; la siguiente sesión que pida lo mismo es rechazada antes de hacer trabajo alguno.

```bash
# Before starting: claim it
curl -X POST "$CCDB_API_URL/api/claims" \
  -H "Content-Type: application/json" \
  -d '{"resource": "repo:ccdb#issue-123", "thread_id": "'$DISCORD_THREAD_ID'", "note": "fixing the parser"}'
# 201 {"status": "acquired", ...}

# A second session asking for the same resource:
# 409 {"status": "held", "claim": {"thread_id": ..., "note": "fixing the parser",
#      "holder_state": "running", "holder_thread_name": "..."}}

# When done
curl -X DELETE "$CCDB_API_URL/api/claims?resource=repo:ccdb%23issue-123&thread_id=$DISCORD_THREAD_ID"
```

Las reclamaciones son **consultivas** — nada las hace cumplir a nivel de git ni del sistema de archivos — y cada reclamación lleva un TTL (por defecto 2 h, máximo 24 h) para que una sesión que muere no pueda inmovilizar un recurso para siempre. El cuerpo del 409 informa si el titular sigue en ejecución, que es como quien llama decide si esperar, trabajar en otra cosa o tomar el control con `force=true`. Los nombres de recursos son de forma libre y se normalizan (mayúsculas/minúsculas y espacios en blanco), así que `repo:ccdb` y `Repo: CCDB` son la misma reclamación.

El prompt del lounge indica a cada sesión que reclame antes de empezar y que libere al terminar.

### Retransmisión de Sesión a Sesión

La observabilidad permite que una sesión vea a un par; una reclamación las mantiene separadas. Cuando dos sesiones ya han colisionado, necesitan hablar de verdad — y una de ellas necesita detenerse.

```bash
curl -X POST "$CCDB_API_URL/api/threads/<their_thread_id>/message" \
  -H "Content-Type: application/json" \
  -d '{"text": "I started this at 13:02 on branch fix/parser and already pushed 3 commits.",
       "from_thread": "'$DISCORD_THREAD_ID'", "mode": "queue", "hop": 0}'
```

`on_message` ignora todo lo que escriba un bot — esa protección es lo que impide que el bot se hable a sí mismo — así que las retransmisiones pasan por este endpoint en su lugar, del mismo modo que lo hace `/api/spawn`.

- **`mode: "queue"`** (por defecto) espera a que termine el turno actual del receptor.
- **`mode: "interrupt"`** envía SIGINT al turno en curso, de modo que "detente ahora" llega en segundos. Puede costarle al receptor trabajo sin commit, así que se reserva para conflictos reales.
- El texto retransmitido se **publica en el hilo** antes de llegar a Claude, para que los humanos que observan vean todo el intercambio entre IAs. Una retransmisión nunca es un canal encubierto.
- Cada mensaje se **envuelve en un marcador** que nombra el hilo emisor e indica que no proviene del humano — una instrucción sin marcar sería obedecida como si la hubiera escrito el propietario.

La protección mantiene **máximo 2 saltos** y prohíbe los autoenvíos. El mismo texto (con espacios normalizados) del mismo emisor al mismo destinatario se bloquea durante 60 segundos; otro texto u otro destinatario se permite inmediatamente. Cada par comparte 20 mensajes por minuto móvil, contando ambas direcciones; el límite de emergencia por emisor es de 120 por minuto móvil. Queue e interrupt comparten estos límites. Los rechazos devuelven 429 con `reason`; los límites temporales incluyen `retry_after_seconds` y `Retry-After`. Véase la [especificación](../../guide/features.md#session-to-session-relay).

El prompt del lounge también da a las sesiones una regla de desempate para que la conversación converja en lugar de terminar en cortesía mutua: quien tenga commits o un PR gana a quien todavía está investigando; en caso contrario, continúa la sesión anterior; los empates se resuelven a favor del ID de hilo más bajo. Quien se retira empuja primero su rama y entrega lo que aprendió.

### Detección Automática de Colisiones

Tanto el lounge como las reclamaciones dependen de que una sesión *diga* algo. Esto atrapa los solapamientos que nadie anunció, a partir de lo que las sesiones realmente hicieron: si dos sesiones activas escriben en el mismo archivo dentro de 15 minutos, están trabajando en lo mismo, lo mencionaran o no.

`EventProcessor` registra la ruta de cada llamada a herramienta de tipo escritura (`Write`, `Edit`, `MultiEdit`, `NotebookEdit`); `CollisionWatchCog` compara esos conjuntos entre sesiones activas una vez por minuto.

> Por qué rutas de archivos y no directorios de trabajo: en un host de un solo usuario, cada sesión tiende a empezar en el mismo directorio home, así que la igualdad de `working_dir` marca cada par y no significa nada. Un *archivo editado* compartido casi nunca es coincidencia. Las lecturas se ignoran deliberadamente — dos sesiones leyendo el mismo archivo es normal y ahogaría la señal.

Cuando se encuentra un solapamiento, el vigilante publica:

- una línea en el **AI Lounge**, que se inyecta en el siguiente turno de cada sesión sin costo de tokens y sin interrumpir nada, y
- un mensaje en **cada hilo en colisión**, nombrando al par, los archivos compartidos y los endpoints que lo resuelven.

Nunca retransmite dentro de una sesión en ejecución — interrumpir un turno por una mera sospecha costaría más que la colisión. Escalar es decisión de las sesiones, usando el endpoint de retransmisión de arriba. Cada par se anuncia como mucho una vez cada 30 minutos, porque una advertencia repetida cada minuto es una advertencia que todos aprenden a ignorar.

Se habilita automáticamente; permanece inactivo hasta que dos sesiones realmente se solapan.

### Creación de Sesiones Programática

Genera nuevas sesiones de Claude Code desde scripts, GitHub Actions u otras sesiones de Claude — sin interacción con mensajes de Discord.

```bash
# From another Claude session or a CI script:
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Run security scan on the repo", "thread_name": "Security Scan"}'
# Returns immediately with the thread ID; Claude runs in the background
```

**Inicio diferido (`auto_start=false`)** — Crea un hilo y publica un mensaje inicial sin iniciar Claude de inmediato. Claude inicia solo cuando un usuario responde, y recibe el mensaje inicial como contexto automáticamente.

```bash
# Post a notification; Claude starts when the user replies
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Good morning! Here is your daily summary: ...",
    "thread_name": "Morning Briefing",
    "auto_start": false
  }'
```

Esto es útil para flujos de trabajo tipo notificación (p. ej. briefings diarios, alertas de CI) donde quieres mostrar información de antemano y dejar que el usuario decida si involucra a Claude.

Los subprocesos de Claude reciben `DISCORD_THREAD_ID` como variable de entorno, así que una sesión en ejecución puede generar sesiones hijas para paralelizar el trabajo.

### Ingesta Externa Autenticada con Recuperación de Resultados (`/api/ingest`)

`POST /api/ingest` es el **spawn autenticado y compatible con adjuntos** para clientes externos no confiables (extensiones de navegador, atajos móviles, webhooks). A diferencia de `/api/spawn` (confiable, localhost), requiere un `ingest_token` dedicado (configura `CCDB_INGEST_TOKEN`; independiente de `api_secret`) y puede llevar archivos adjuntos en base64 que se escriben en disco para que la sesión generada los lea. Crea un hilo real de Discord, por lo que toda la interacción permanece observable.

La sesión es **interactiva** (un hilo real de Discord en el que puedes seguir respondiendo) — pero aún puedes recuperar su respuesta final de forma programática. Cuando la recuperación de resultados está configurada (conectada automáticamente vía `setup_bridge()`), la respuesta incluye un `result_id`, y `GET /api/ingest/{result_id}` sondea la respuesta final de la sesión. Esa misma respuesta final también se adjunta al hilo de Discord como `ccdb-answer.md`, así que las integraciones pueden tratar el adjunto como la carga útil canónica de la respuesta. Este es el patrón de ida y vuelta: publicar un hilo + adjuntos → esperar → leer el archivo de respuesta o sondear el resultado → escribirlo de vuelta en tu propio sistema (p. ej. un hilo de Teams), mientras Discord conserva el historial.

```bash
# Post work (optionally with attachments); returns immediately
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content": "Summarize this thread and draft a reply",
       "attachments": [{"filename": "thread.txt", "data": "<base64>"}]}'
# → {"status": "spawned", "thread_id": "…", "result_id": "ab12…", "attachments_saved": 1}

# Poll for the final reply
curl "$CCDB_API_URL/api/ingest/ab12…" -H "Authorization: Bearer $CCDB_INGEST_TOKEN"
# → {"status": "done", "result": "…", "error": null, "thread_id": "…", "thread_name": "…"}
```

El endpoint es opcional: sin un `ingest_token` configurado, `POST` responde `503`. Cuando la recuperación de resultados no está disponible, `POST` simplemente omite `result_id` y `GET /api/ingest/{id}` devuelve `503` — por lo demás, el comportamiento del spawn no cambia. El cuerpo de la solicitud y los adjuntos **no** se persisten en el almacén de resultados (solo el estado, el texto final y el ID del hilo); los resultados están limitados a 200 filas.

#### Entrega de adjuntos verificada (`attachments_manifest`)

Un adjunto que se perdía del lado del cliente era invisible: ccdb guardaba lo que le entregaban y reportaba un conteo que nadie podía comprobar, así que la sesión respondía como si tuviera un archivo que nunca recibió. Envía un **manifiesto** y ccdb **verifica** la entrega en lugar de darla por hecha — una entrada por cada adjunto que encontraste en el origen, con `status` indicando si sus bytes vienen en esta solicitud:

```bash
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "Redacta una respuesta",
       "attachments": [{"filename": "bundle.zip", "data": "<base64>"}],
       "attachments_manifest": [
         {"name": "shot.png",  "status": "embedded", "sha256": "…", "message": "返信 11"},
         {"name": "debug.log", "status": "linked", "url": "https://…", "message": "返信 12",
          "reason": "SharePoint download returned 403"}
       ]}'
# → {"status": "spawned", …, "attachments": {"verified": true, "complete": false,
#      "missing": [], "not_delivered": [{"name": "debug.log", "message": "返信 12", …}]}}
```

| `status` | Significado |
|---|---|
| `embedded` (por defecto) | Los bytes vienen en esta solicitud — ccdb espera encontrar un archivo que coincida |
| `linked` | Solo se obtuvo una URL (sin permiso sobre el host, muro de autenticación, …) |
| `skipped` | No se envió deliberadamente (límite de tamaño, filtrado) |
| `failed` | La captura o la descarga falló |

ccdb empareja cada entrada `embedded` con un archivo entregado usando **primero el sha256**, luego el nombre exacto, luego el prefijo de índice tipo `4_image.png` que un empaquetador añade ante nombres en conflicto, y por último el tamaño — consumiendo cada archivo como máximo una vez, de modo que dos adjuntos llamados `image.png` no puedan reclamar ambos el único archivo que llegó. Todo lo que quede sin explicar se expone por cuatro vías: un bloque ⚠️ **al principio del prompt de la sesión** que nombra los archivos faltantes y le indica a la sesión que no invente su contenido (con un aviso adicional cuando la pérdida está en el mensaje más reciente), un libro mayor `ATTACHMENTS-REPORT.md` escrito junto a los archivos, el veredicto `attachments` de la respuesta anterior, y un `WARNING` en el log. Proporcionar `message` también agrupa la lista de rutas del prompt por mensaje de origen y marca el grupo más reciente como el que debe leerse primero.

Define `CCDB_INGEST_REQUIRE_COMPLETE=1` (o `ingest_require_complete=True`) para **rechazar** con `409` una ingesta con pérdidas en lugar de iniciar una sesión con evidencia parcial — apropiado cuando los adjuntos *son* la solicitud. Omite el manifiesto por completo y nada cambia: la ingesta se reporta como `verified: false`, nunca como verificada y completa.

### Reanudación al Inicio

Si el bot se reinicia a mitad de una sesión, las sesiones de Claude interrumpidas se reanudan automáticamente cuando el bot vuelve a estar en línea. Las sesiones se marcan para reanudar de tres formas:

- **Automática (reinicio por actualización)** — `AutoUpgradeCog` captura una instantánea de todas las sesiones activas justo antes de un reinicio por actualización de paquete y las marca automáticamente.
- **Automática (cualquier apagado)** — `ClaudeChatCog.cog_unload()` marca todas las sesiones en curso cada vez que el bot se apaga por cualquier mecanismo (`systemctl stop`, `bot.close()`, SIGTERM, etc.).
- **Manual** — Cualquier sesión puede llamar `POST /api/mark-resume` directamente.

### Cambio de Backend — Claude / Codex Bajo Demanda

ccdb 3.0 introduce tres comandos slash que cambian qué IA maneja la siguiente sesión, sin reiniciar el bot:

- `/backend [name] [scope]` — muestra o cambia el backend. `name` es `claude`, `codex`, `local`, `agui`, `pi` o `antigravity`. `scope` es `thread` (solo este hilo) o `global` (predeterminado a nivel de servidor). Cuando omites `scope`, el comando se autorresuelve: dentro de un hilo lo aplica a ese hilo, de lo contrario establece el predeterminado global.
- `/model [name] [scope]` — muestra o cambia el modelo usado por el backend **actual**. Cada backend recuerda su propia preferencia de modelo, así que alternar de un backend a otro mantiene intactos tus modelos favoritos. Deja sin definir el modelo de un backend para diferir al valor por defecto de ese CLI (p. ej. Codex usa el `model` de `~/.codex/config.toml`, así que ccdb rastrea el valor por defecto de la consola en lugar de fijar una versión).
- `/effort [level] [scope]` — muestra o cambia el **esfuerzo de razonamiento** usado por el backend actual. Los niveles válidos son específicos del backend: Claude acepta `low/medium/high/xhigh/max`; Codex acepta `low/medium/high/xhigh/max/ultra` (mapeado al `model_reasoning_effort` del CLI). Déjalo sin definir para diferir al valor por defecto del CLI.

Los tres comandos persisten en SQLite vía `SettingsRepository`, así que la elección sobrevive a los reinicios del bot. Llamarlos sin argumentos imprime el valor por defecto global actual más cualquier anulación por hilo.

**¿Qué le pasa a un hilo que ya tiene una sesión?** Los IDs de sesión no son interoperables entre los dos CLIs — entregar un ID de rollout de Codex a `claude --resume` (o un UUID de Claude a `codex exec resume`) falla a nivel del CLI. ccdb registra qué backend acuñó cada ID de sesión, así que un cambio nunca deja un hilo abandonado:

- **Cambio con alcance de hilo** — el ID de sesión almacenado se descarta para que el siguiente mensaje empiece de cero en el nuevo backend, *a menos que* se sepa que el registro pertenece al backend al que cambiaste. Por tanto, volver a cambiar es una forma válida de retomar la conversación anterior de un hilo.
- **Cambio global** — los registros por hilo se dejan deliberadamente intactos. Si un hilo todavía retiene el ID de sesión del otro backend, el siguiente mensaje inicia una sesión nueva y publica un aviso de una línea que explica por qué, en lugar de reanudar.

Los registros escritos antes de que ccdb rastreara la propiedad de backend no tienen backend almacenado. Un cambio global los reanuda exactamente como siempre lo hizo; un cambio con alcance de hilo los limpia en lugar de arriesgar una reanudación rota.

Pistas visuales para que nunca olvides con cuál estás hablando:

- Las **sesiones de Claude** abren con un embed color blurple titulado "🤖 Claude Code session started".
- Las **sesiones de Codex** abren con un embed color teal de OpenAI titulado "🌀 OpenAI Codex session started".
- El embed de finalización antepone un chip `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` junto a las métricas habituales de duración / costo / tokens / contexto. (Cuando el modelo de un backend se deja en el valor por defecto del CLI, el chip muestra solo el nombre del backend.)

Ejemplo concreto:

```text
/backend codex                        # global → codex (next new sessions use codex)
/model gpt-5-codex                    # global → codex uses gpt-5-codex
/effort xhigh                          # global → codex reasons at xhigh effort
                                       # …open a thread, send a message…
/backend claude scope:thread          # this thread only → switch back to claude
/model opus scope:thread              # this thread only → claude/opus
/effort max scope:thread              # this thread only → claude reasons at max
                                       # other threads keep the global codex defaults
```

Tras bambalinas:

- `BackendFactory` — captura la configuración estática al arrancar (ruta del comando por backend, modo de permisos, directorio de trabajo, herramientas permitidas, timeout, append-system-prompt, effort, api_port, api_secret) y construye un `ClaudeRunner` o `CodexRunner` nuevo bajo demanda. `api_port` se conecta automáticamente mediante `setup_bridge` después de que arranca el servidor REST API, así que los runners construidos por la fábrica siempre tienen `CCDB_API_URL` inyectado en el entorno de su subproceso.
- `BackendSettings` — un envoltorio fino sobre `SettingsRepository` que resuelve el backend activo con precedencia **thread > global > env** y persiste las escrituras de los comandos slash.
- Protocolo `SessionBackend` — la interfaz abstracta que ambos runners satisfacen. La fontanería interna (cogs, embeds, views, scheduler, disparador de webhook) recibe un `SessionBackend`, nunca una clase de runner concreta.

**¿Dónde se autentica cada backend?** Claude Code usa tu suscripción Claude Pro/Max existente vía el `claude login` del CLI `claude`. Codex usa tu suscripción ChatGPT Plus/Pro/Business existente vía el `codex login` del CLI `codex`. ccdb nunca ve API keys en crudo — simplemente delega al CLI que esté seleccionado.
