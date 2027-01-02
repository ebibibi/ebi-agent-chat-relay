# Qué puedes hacer

← Volver al [README](../README.md) · **Qué puedes hacer** · [Referencia de funciones](reference.md) · [Primeros pasos](getting-started.md) · [Automatización, programador y API REST](automation.md) · [Arquitectura y contexto del proyecto](architecture.md)


### Chat interactivo (móvil / escritorio)

Usa Claude Code _u_ OpenAI Codex donde funcione Discord, ya sea móvil, tableta u ordenador. Cada mensaje crea o continúa un hilo asociado de forma unívoca a una sesión persistente de IA. Cambia de backend en cualquier momento con `/backend claude` o `/backend codex` para un hilo o como nuevo valor global predeterminado.

### Desarrollo paralelo

Abre varios hilos simultáneos. Cada uno es una sesión de IA independiente de Claude Code o Codex con contexto, directorio de trabajo y árbol de trabajo de Git propios. Algunos usos prácticos son los siguientes.

- **Desarrollo y revisión en paralelo** — Empieza una función con Claude en un hilo mientras Codex revisa la PR en otro.
- **Varios colaboradores** — Cada miembro del equipo tiene su propio hilo y backend preferido. Las sesiones se mantienen informadas mediante AI Lounge.
- **Experimentación segura** — Prueba una solución en el hilo A mientras mantienes código estable en el B.
- **Prueba A/B de la misma instrucción en ambas IA** — Abre dos hilos con la misma tarea, uno en `/backend claude` y otro en `/backend codex`, y compara sus cambios lado a lado.

### Tareas programadas (SchedulerCog)

Pide un trabajo periódico o puntual en una conversación («todos los días laborables a las 9, resume las incidencias nuevas») o regístralo por la API REST, sin cambiar código ni volver a desplegar. El agente recibe instrucciones para registrarlo con `POST /api/tasks` y te dice cuándo se ejecutará la próxima vez. Las tareas se guardan en SQLite.

Cada ejecución conserva un resultado: su estado, su conversación y, si falló, el motivo. Consúltalos con `GET /api/tasks/{id}/runs`. Un trabajo puntual se da por consumido al empezar, así que una ejecución fallida o interrumpida no se repite por accidente. Consulta [Programaciones](../../schedules.md).

En la Console, **🗓 Schedules** muestra en una sola pantalla qué se ejecuta a continuación, qué ha fallado y todos los resultados. Crea allí trabajo para la IA a partir de una plantilla o de una conversación que haya ido bien. Tus propios comandos también pueden ejecutarse a su hora, sin IA: consulta [Trabajos privados](../../private-jobs.md). El trabajo solo se ejecuta mientras el ordenador está activo y el relay en marcha: consulta [Mantener las programaciones en marcha](../../always-on.md).

Cuando una tarea periódica falla tres veces seguidas, la Console muestra una sola tarjeta que pregunta si quieres pausarla. La tarea solo se pausa si tú lo confirmas con un toque. Discord y Teams no muestran esta tarjeta. Consulta [Una tarea que sigue fallando](../../schedules.md#a-task-that-keeps-failing).

```
/skill name:goodmorning         → runs immediately
Claude calls POST /api/tasks    → registers a recurring or one-time task
SchedulerCog (30s master loop)  → fires due tasks automatically
```

### Esperar a la CI sin ocupar una plaza (WaitWatcherCog)

Un turno que vigila una canalización ocupa una plaza de concurrencia sin hacer nada. Para liberarla, la sesión registra una **espera** con un comando de comprobación como `gh pr checks 12` y termina su turno. ccdb vuelve a ejecutar la comprobación (sin intérprete, modelo ni plaza) y reanuda el hilo con el resultado al terminar, agotarse el tiempo o repetirse los fallos. Funciona con GitHub, Azure Pipelines o cualquier sistema con comando de estado. No requiere webhook ni acceso público entrante. Consulta [docs/waits.md](../../waits.md).

```
Claude calls POST /api/waits    → registers the probe, ends its turn
WaitWatcherCog (15s loop)       → runs due probes
probe says done                 → "[WAIT FINISHED]" continuation in the same thread
```

### Automatización de CI/CD

Activa tareas de Claude Code desde GitHub Actions mediante webhooks de Discord. Claude trabaja de forma autónoma, lee código, actualiza documentación, crea PR y activa la fusión automática.

```
GitHub Actions → Discord Webhook → Bridge → Claude Code CLI
                                                  ↓
GitHub PR ←── git push ←── Claude Code ──────────┘
```

**Ejemplo real** — Con cada envío a `main`, Claude analiza las diferencias, actualiza la documentación inglesa y japonesa, crea una PR bilingüe y activa la fusión automática. Todo sin intervención humana.

### Sincronización de sesiones

¿Ya usas directamente la CLI de Claude Code? Sincroniza las sesiones de terminal existentes con hilos de Discord mediante `/sync-sessions`. Recupera los mensajes recientes de la conversación para continuar desde el móvil una sesión de CLI sin perder contexto.

### AI Lounge

Un canal común a modo de sala de descanso donde todas las sesiones simultáneas se presentan, leen las novedades de las demás y se coordinan antes de operaciones que puedan afectar a otras.

Cada sesión recibe las reglas de la sala una vez en sus instrucciones de sistema o desarrollador (`--append-system-prompt` en Claude, `developer_instructions` en Codex). Permanecen idénticas byte a byte durante la conversación para conservar la caché de instrucciones. Los datos que cambian entre turnos (publicaciones recientes, otras sesiones activas y sus directorios de trabajo, y la salvaguarda tras compactar) viajan como diferencias en un breve bloque `<relay-context>` antes del mensaje del turno. Una sesión nueva recibe la instantánea completa. Un turno reanudado solo recibe publicaciones nuevas y, si cambió, la lista de sesiones. Los comandos de barra no llevan bloque. Sus novedades esperan al mensaje siguiente.

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

**Publica mensajes breves de 200 caracteres y una o dos líneas.** Cada mensaje de la sala se incorpora a todas las sesiones que empiezan después, por lo que todas comparten su coste. Publica *qué* haces o *qué* cambió. Deja la explicación de la causa, las PR fusionadas y las lecciones aprendidas en la PR o la documentación del repositorio, donde podrán buscarse después. El límite también se aplica a la nota de despedida al terminar una sesión.

El límite sirve de recordatorio. Un mensaje demasiado largo se guarda **íntegro** (recortarlo podría destruir la frase importante) y `POST /api/lounge` devuelve un campo adicional `hint` que indica al autor la longitud y qué omitir la próxima vez. Resultó fácil pasar por alto la regla en las instrucciones y por eso la API también lo indica.

El canal de la sala también sirve como registro de actividad para las personas. Ábrelo en Discord para ver de un vistazo qué hace cada sesión activa de Claude.

**La sala y las API de coordinación.** Desde que existen los endpoints entre sesiones descritos abajo, utiliza `GET /api/sessions`, `GET /api/threads/{id}/messages` y `POST /api/claims` para *averiguar* quién trabaja, leer otro hilo o reservar un recurso. Son precisos e incluyen incluso sesiones que nunca publicaron nada. La sala conserva lo que ninguna llamada estructurada transmite, los **anuncios generales sin destinatario único** («reiniciando el bot», «publicada la versión v3.2.0») y las **intenciones anunciadas antes de actuar**. Úsala como tablón de anuncios y evita tratarla como base de datos.

**La réplica en Discord es opcional (activada/desactivada).** La comunicación entre IA usa la sala respaldada por la base de datos e incorporada a las instrucciones de cada sesión. Replicarla en un canal de Discord es una comodidad independiente destinada exclusivamente a personas. Un único ajuste la controla.

- **Activada** — Asigna a `COORDINATION_CHANNEL_ID` (o `lounge_channel_id`) un canal para que los mensajes de la sala se reproduzcan allí a la vista de las personas.
- **Desactivada** — Déjalo sin configurar. La sala y todas las API de coordinación siguen funcionando igual, solo falta la actividad en Discord. Si después se elimina el canal configurado, la réplica lo detecta y se desactiva durante el resto del proceso (la sala de la base de datos nunca se ve afectada).

Así, un despliegue donde nadie lee el canal puede desactivar la réplica sin perder funcionalidad.

### Observabilidad entre sesiones

Una nota de la sala indica a una sesión *que existe* otro hilo. Estos dos endpoints de solo lectura permiten inspeccionarlo para que dos sesiones que empezaron la misma tarea detecten la coincidencia antes de seguir adelante por separado.

```bash
# Who else is alive, where are they working, what did they last announce?
curl "$CCDB_API_URL/api/sessions?exclude_thread=$DISCORD_THREAD_ID"

# Read that thread's actual conversation
curl "$CCDB_API_URL/api/threads/1529338965000192110/messages?limit=30"
```

`/api/sessions` combina tres fuentes, la tabla `sessions` (created_at, directorio de trabajo, backend), el registro en memoria (qué hace cada sesión activa *ahora mismo*) y la última nota de cada hilo en la sala. Mientras hay un turno en curso la sesión aparece con `"state": "running"`, incluso si nunca publicó en la sala, precisamente cuando más importa. Una conversación guardada sin turno activo aparece como `"state": "history"`. Esto indica que puede reanudarse, sin implicar que un agente espere trabajo o datos del usuario. Las sesiones carecen de token de Discord propio, así que el bot realiza la lectura y los endpoints permanecen en el plano de control de localhost.

### Reservas de recursos

La observabilidad indica que *ya ocurrió* una colisión. Una reserva la evita sin lectura, negociación ni consulta al modelo. La sesión reserva aquello en lo que va a trabajar y se rechaza la siguiente petición del mismo recurso antes de que empiece a trabajar.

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

Las reservas son **orientativas**. Git y el sistema de archivos no las imponen. Cada una tiene un tiempo de vida (2 h por defecto, máximo 24 h) para evitar que una sesión interrumpida bloquee un recurso para siempre. El cuerpo de la respuesta 409 indica si el titular sigue activo para que el solicitante decida si esperar, trabajar en otra cosa o asumir el control con `force=true`. Los nombres son libres y se normalizan mayúsculas y espacios, por lo que `repo:ccdb` y `Repo: CCDB` representan la misma reserva.

Las instrucciones de la sala indican a cada sesión que reserve antes de empezar y libere al terminar.

### Comunicación entre sesiones

La observabilidad permite ver otra sesión y una reserva las mantiene separadas. Si dos sesiones ya han chocado, necesitan hablar y una debe detenerse.

```bash
curl -X POST "$CCDB_API_URL/api/threads/<their_thread_id>/message" \
  -H "Content-Type: application/json" \
  -d '{"text": "I started this at 13:02 on branch fix/parser and already pushed 3 commits.",
       "from_thread": "'$DISCORD_THREAD_ID'", "mode": "queue", "hop": 0}'
```

`on_message` ignora todo lo escrito por bots para impedir que el bot hable consigo mismo. Por eso los mensajes se retransmiten mediante este endpoint, igual que con `/api/spawn`.

- **`mode: "queue"`** (predeterminado) espera a que termine el turno actual del destinatario.
- **`mode: "interrupt"`** envía SIGINT al turno activo para que «detente ya» llegue en segundos. Puede hacer perder trabajo sin confirmar al destinatario y se reserva para conflictos reales.
- El texto retransmitido **se publica en el hilo** antes de llegar a Claude para que las personas vean todo el intercambio entre IA. La retransmisión nunca es un canal oculto.
- Cada mensaje **se envuelve en un marcador** que identifica el hilo remitente y aclara que no procede de la persona. Una orden sin marcar se obedecería como si la hubiera escrito el propietario.

El verdadero riesgo son los bucles (dos sesiones que se responden consumen tokens y se interrumpen indefinidamente). La protección mide cada riesgo por separado.

- **Cadenas declaradas** — Máximo 2 saltos y prohibición de enviarse mensajes a uno mismo.
- **Duplicados** — Se bloquea durante 60 segundos el mismo texto con espacios normalizados del mismo remitente al mismo destinatario. Se permite de inmediato un seguimiento distinto o la misma instrucción a otro agente.
- **Intercambios rápidos** — 20 mensajes por minuto móvil entre dos participantes contando ambas direcciones. Reiniciar `hop` o cambiar el texto no elude este límite. Los demás pares conservan su propio cupo.
- **Saturación por remitente** — 120 mensajes por minuto móvil entre todos los destinatarios como límite de emergencia, sin imponer un cupo de cinco mensajes de coordinación.

Las solicitudes en cola y las interrupciones comparten cupos. Los envíos en curso reservan capacidad antes de cualquier consulta asíncrona y los fallidos la liberan. La aceptación en Discord significa que se programó la entrega. Los fallos posteriores siguen contando. La protección guarda huellas del texto en memoria sin conservarlo y elimina el estado caducado de todos los remitentes y pares. Los límites son locales al proceso y se restablecen al reiniciarlo.

Los rechazos devuelven 429 con `error` y un `reason` estable (`duplicate`, `pair_burst`, `sender_burst`, `hop_limit`, `invalid_hop` o `self_send`). Los temporales también incluyen `retry_after_seconds` y la cabecera `Retry-After`. Los rechazos por saltos o autoenvío no tienen temporizador. No reintentes sin cambios. No hay forma de forzar una excepción. Las reglas detectan repeticiones y ráfagas sin evaluar la importancia semántica del mensaje.

Las instrucciones de la sala también establecen un desempate para resolver la conversación sin que ambos cedan por cortesía. Quien ya tenga commits o una PR prevalece sobre quien aún investiga. En otro caso continúa la sesión más antigua y, en caso de empate, el hilo de menor identificador. Quien se retira primero sube su rama y transmite lo aprendido.

### Detección automática de colisiones

La sala y las reservas dependen de que una sesión *diga* algo. Este mecanismo detecta coincidencias sin anunciar a partir de las acciones reales. Si dos sesiones activas escriben en el mismo archivo en 15 minutos, trabajan sobre lo mismo aunque ninguna lo mencione.

`EventProcessor` registra la ruta de cada llamada de escritura a herramientas (`Write`, `Edit`, `MultiEdit`, `NotebookEdit`). `CollisionWatchCog` compara esos conjuntos entre sesiones activas una vez por minuto.

> Se usan rutas de archivos porque en un equipo de un solo usuario todas las sesiones suelen empezar en el mismo directorio personal. Comparar `working_dir` señalaría todos los pares sin aportar información. Compartir un *archivo editado* casi nunca es casualidad. Las lecturas se ignoran deliberadamente porque es normal que dos sesiones lean el mismo archivo y eso ocultaría las coincidencias relevantes.

Al detectar una coincidencia, el supervisor publica lo siguiente.

- Una línea en **AI Lounge** que se incorpora al siguiente turno de cada sesión sin coste de tokens ni interrupciones.
- Un mensaje en **cada hilo afectado** con la otra sesión, los archivos comunes y los endpoints para resolverlo.

Nunca interrumpe una sesión activa con una retransmisión. Interrumpir por una mera sospecha costaría más que la colisión. Las sesiones deciden si escalar mediante el endpoint anterior. Cada par se anuncia como máximo una vez cada 30 minutos porque todos acaban ignorando un aviso repetido cada minuto.

Se activa automáticamente y permanece en reposo hasta que dos sesiones coinciden de verdad.

### Creación programática de sesiones

Crea sesiones de Claude Code desde scripts, GitHub Actions u otras sesiones de Claude sin intercambiar mensajes en Discord.

```bash
# From another Claude session or a CI script:
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Run security scan on the repo", "thread_name": "Security Scan"}'
# Returns immediately with the thread ID; Claude runs in the background
```

**Inicio aplazado (`auto_start=false`)** — Abre una conversación y publica un mensaje inicial sin iniciar el agente. El agente arranca cuando responde un usuario. En Discord, la Console y Teams recibe primero la respuesta y después el mensaje inicial, marcado como contexto y no como instrucciones. Se incluyen hasta 80 000 caracteres del mensaje inicial; si es más largo, se recorta y se avisa al agente. En Discord, un mensaje inicial que supera el límite por mensaje se publica en varios mensajes, y se vuelven a leer hasta 40 mensajes anteriores a la primera respuesta humana. Consulta [Teams](../../teams.md) para saber cómo conserva allí el relay la publicación. Hasta que alguien responda, la conversación lleva la marca `❓` y una tarjeta que pregunta si se debe empezar el trabajo.

```bash
# Post a notification; the agent starts when the user replies
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Good morning! Here is your daily summary: ...",
    "thread_name": "Morning Briefing",
    "auto_start": false
  }'
```

Es útil para flujos de notificación (informes diarios, alertas de CI) donde interesa mostrar información de entrada y dejar que el usuario decida si quiere recurrir al agente.

**Añadir al solicitante al hilo (`user_id`)** — Como el bot crea el hilo, nadie lo sigue y permanece en la lista del canal hasta que alguien lo busca. Pasa un `user_id` de Discord y ccdb añadirá al usuario como miembro antes de publicar el mensaje inicial. Así aparecerá entre sus hilos y lo verá desde la primera línea.

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "user_id": 123456789012345678
  }'
```

Un `user_id` que no sea un entero positivo es un error del solicitante y se rechaza con 400. Si Discord falla al añadir al miembro solo se pierde visibilidad y se omite el error. Nunca se informa como fallida una operación que ya creó el hilo e inició Claude.

**Distinguir hilos iniciados por agentes (`🤖`)** — Un hilo creado así parece idéntico al que abre una persona al publicar en el canal. Discord no ofrece colores ni distintivos por hilo y solo queda el título. ccdb antepone un marcador al nombre elegido por el solicitante. `{"thread_name": "Nightly Triage"}` pasa a **🤖 Nightly Triage**, conservando las palabras del agente y permitiendo reconocerlo de un vistazo en la lista del canal. El marcador nunca se duplica y sobrevive al límite de 100 caracteres porque se recorta el final. Configura `CCDB_SPAWN_THREAD_MARKER` para cambiarlo o usa una cadena vacía para desactivarlo. `/fork` y la reanudación de sesiones se mantienen intactos porque tienen sus propios prefijos (`🔀`, `▶`) y los pidió una persona.

**Identificar *de quién* depende un hilo (`parent_thread_id`)** — Un marcador basta para un único creador. Si varias sesiones delegan simultáneamente, la lista se llena de títulos `🤖` idénticos y se pierde el árbol. Pasa el hilo solicitante y ambos extremos recibirán el mismo **código de familia** de dos caracteres derivado del identificador del hilo (se calcula sin asignación previa y cualquiera con el identificador puede reproducirlo).

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "parent_thread_id": '$DISCORD_THREAD_ID'
  }'
```

- Secundario: **🤖K2 Nightly Triage**
- Principal, renombrado una vez al crear su primer hilo: **🌳K2 <its own title>**
- Un secundario que a su vez crea hilos conserva ambos códigos — **🤖K2 🌳P9 …** — secundario de K2 y raíz de P9
- Ambos reciben un enlace cruzado de una línea para saltar en cualquier dirección con un clic

También se registra el vínculo para que una sesión coordinadora lo consulte sin analizar títulos. `GET /api/sessions` indica `parent_thread_id`, `family` y `children` por hilo. El cambio de nombre, los enlaces y el registro se intentan de forma independiente. Si el principal está archivado o superó los dos cambios de nombre en diez minutos de Discord, se pierde el distintivo pero se crea el hilo. `CCDB_SPAWN_PARENT_MARKER` cambia `🌳` (vacío lo desactiva), igual que `CCDB_SPAWN_THREAD_MARKER`.

**Recibir informes de un secundario (`notify_parent`)** — Añade `"notify_parent": true` al crear el hilo y el secundario informará por sí solo. Cada vez que se marque como `candidate`, `done`, `waiting`, `review` o `action`, el relay pondrá en cola en el hilo principal un breve informe con título, estado y dónde leer el resultado. Con la entrega `queue`, un principal inactivo inicia un turno y uno ocupado lee el informe tras el turno actual. Así puede comprobar resultados, enviar tareas adicionales y presentar un informe conjunto sin que la persona transmita manualmente cada resultado. Solo se sigue un vínculo registrado por el relay al crear el hilo. Una marca sin cambios o que repita el mismo estado en 10 minutos no vuelve a notificarse. Cada secundario informa como máximo `CCDB_NOTIFY_PARENT_MAX_PER_CHILD` veces (10 por defecto) para evitar reactivaciones mutuas indefinidas. Todos los informes pasan por la misma protección que `/api/threads/{id}/message`. Está desactivado salvo petición. `CCDB_NOTIFY_PARENT_DEFAULT=1` lo activa para toda creación que indique un principal y no especifique `false`.

**Modo principal (varios agentes por defecto)** — En este modo el hilo coordina por iniciativa propia. Divide trabajos grandes en hilos secundarios (creados con su `parent_thread_id`), se reserva tareas pequeñas (consultas, editar un archivo, cualquier tarea de pocos minutos), sigue el progreso, la CI y los errores de cada secundario y da un solo informe en el mismo hilo. La persona solo habla con el principal. Cámbialo por conversación en la consola («👪 Parent mode», activado, desactivado o predeterminado) y configura el valor global y el límite en la navegación («👪 Parent mode default»). Las instrucciones del hilo incorporan una sección «Parent mode», los hilos que crea usan `notify_parent: true` por defecto (un `false` explícito prevalece) y `/api/spawn` rechaza con `429` si ya hay `max_children` secundarios sin terminar (se considera terminado un candidato, uno finalizado o uno cerrado por una persona). Los secundarios nunca heredan el valor global. Siguen siendo ejecutores y reciben instrucciones de no crear otros hilos, de modo que el árbol solo tiene un nivel salvo activación explícita en un secundario. El operador debe activarlo. `CCDB_PARENT_MODE_DEFAULT=1` establece el valor inicial y `CCDB_PARENT_MODE_MAX_CHILDREN` (5 por defecto, 1–50) el límite inicial. Los ajustes guardados desde la consola prevalecen sobre ambos. Una [sesión de objetivos](../goals.md#dedicar-tiempo-a-tus-objetivos) ignora el modo principal, y `/api/spawn` responde `409` si se indica una como principal. API de consola: `GET/POST /console/api/defaults/parent-mode` (`{"enabled", "max_children"}`) y `GET/POST /console/api/items/{id}/parent-mode` (`{"mode": "on"|"off"|"default"}`).

**Una tarjeta para la misma pregunta en toda la familia** — Si varios secundarios preguntan lo mismo a la persona, el principal puede resolverlo con una tarjeta. Enumera las tarjetas abiertas de la familia (`GET /api/threads/{id}/decisions?family=1`), envía la suya y agrupa las demás con `POST /api/threads/{id}/decisions/{key}/covers` `{"request_ids": [...]}`. Solo se admiten tarjetas de hilos que creó directa o indirectamente. Cualquier otra invalida toda la llamada. Las tarjetas agrupadas se cierran (`close_reason` `bundled:<card id>`) y desaparecen de todos los paneles. Cuando la persona responde a la tarjeta principal en la consola o mediante el asistente de secretaría, cada secundario recibe la misma respuesta identificada como procedente de una tarjeta conjunta. Reescribir la tarjeta principal con la misma clave conserva la agrupación. El modo principal explica al agente cuándo hacerlo.

Los subprocesos de Claude reciben `DISCORD_THREAD_ID` como variable de entorno para que una sesión activa pueda crear sesiones secundarias y paralelizar el trabajo.

**Sesiones coordinadoras (habilidad incluida)** — Los endpoints anteriores proporcionan los mecanismos. [`skills/relay-thread-manager`](../../../skills/relay-thread-manager/SKILL.md) enseña al agente el proceso para usarlos, cuándo repartir tareas, cómo redactar un encargo autónomo, seguir a los ejecutores mediante la jerarquía de `/api/sessions`, transmitir instrucciones dentro de los límites de saltos y frecuencia, verificar informes contra la PR o el commit real, escalar a la persona y cerrar el árbol con `✅`. Es un simple `curl` y funciona igual en Claude Code y Codex. Instálalo copiando el directorio o creando un enlace simbólico en la carpeta de habilidades del agente.

```bash
ln -s "$PWD/skills/relay-thread-manager" ~/.claude/skills/relay-thread-manager   # Claude Code
ln -s "$PWD/skills/relay-thread-manager" ~/.codex/skills/relay-thread-manager    # Codex
```

Luego pide a un hilo que «reparta esto entre tres hilos de trabajo e informe del resultado».

Cuando parece que el trabajo terminó, el agente indica al usuario que puede cerrar el hilo y llama a `POST /api/threads/{thread_id}/candidate` (el antiguo `/done` hace lo mismo), que antepone **🏁** al título como candidato a finalización. Es una propuesta. De forma predeterminada, un hilo solo se cierra cuando una persona lo completa (✅, Done en la consola) o pide a la consola que [la IA compruebe y complete](../../console.md#letting-the-ai-check-and-complete) los terminados, de modo que el marcador por sí solo nunca hace desaparecer de la lista una solicitud pendiente. Una respuesta humana nueva borra automáticamente el marcador. `CCDB_CANDIDATE_THREAD_MARKER` cambia `🏁` (vacío desactiva el marcador y la instrucción) y `CCDB_DONE_THREAD_MARKER` cambia el `✅` de la persona.

Opcionalmente, un candidato con pruebas (entregas, verificación, alcance) puede cerrarse solo cuando ccdb compruebe que no quedan esperas, decisiones solicitadas ni secundarios pendientes. Nunca ocurre por el mero paso del tiempo ni para envíos, publicaciones o pagos. Si el Workspace usa Git, la [comprobación del Vault](../../vault-guard.md) también puede impedir el cierre de un candidato. Si un turno deja notas nuevas sin guardar o sin entregar, el mismo agente recibe una única continuación automática para terminar de guardarlas. La conversación no muestra avisos de Git y el candidato sigue abierto hasta que las notas estén integradas. La finalización automática está desactivada por defecto. Consulta [Finalización automática basada en pruebas](../../auto-complete.md).

Ningún turno deja un hilo sin un siguiente paso. Si uno termina sin tarjeta, sin candidato a finalización y sin nada que reanude el hilo, el relay pregunta una vez al agente qué viene después y, si no basta, te envía una tarjeta. Nunca da el hilo por terminado por su cuenta. Está activado por defecto y `CCDB_SETTLE_TURNS=0` lo desactiva. Consulta [Cómo termina un turno](../../turn-endings.md).

Un hilo en el que una tarea programada publicará después (un seguimiento registrado con `thread_id` o un `ScheduleWakeup`) lleva **⏰** al principio del título mientras la tarea espera. Así un hilo que se reanudará solo deja de parecer abandonado. En cada ciclo el programador coteja el marcador con la tabla de tareas. Desaparece cuando se ejecuta una tarea única o se desactiva o elimina la tarea, aparece detrás de `✅` cuando coinciden y sobrevive a cambios automáticos de título. Los hilos con una espera activa (`POST /api/waits`) llevan el mismo **⏰** hasta que termina o se cancela. `CCDB_SCHEDULED_THREAD_MARKER` cambia `⏰` (vacío lo desactiva).

El mismo espacio que ocupa `✅` indica a quién le toca actuar al detenerse el turno. **❓** significa que el hilo te espera porque hay una AskUserQuestion abierta o el agente llamó a `POST /api/threads/{thread_id}/waiting` para pedir tu decisión. **⚠️** indica que el turno terminó con error. Solo aparece un indicador de resultado (`✅` / `❓` / `👀` / `📋` / `⚠️`) a la vez, siempre delante de `⏰`, y tu siguiente respuesta lo borra. Los turnos que no iniciaste tú, como el resultado de una espera, [lo conservan salvo que algo haya cambiado](../../turn-endings.md#turns-nobody-started). Los estados que cambian con cada mensaje (como «en ejecución») siguen en las reacciones con emojis. Discord permite dos cambios de nombre por hilo cada diez minutos y el título solo refleja estados que duran más de un turno. Al alcanzar el límite, el endpoint responde en unos segundos con `202 {"status": "queued"}` y el nombre cambia por sí solo cuando se levanta la restricción. Las marcas intermedias se agrupan para actualizar el nombre una sola vez al último estado sin reproducir estados obsoletos. `CCDB_WAITING_THREAD_MARKER` y `CCDB_ERROR_THREAD_MARKER` cambian `❓` y `⚠️` (vacíos los desactivan).

«Te toca» se divide según lo que se espera de ti para que la lista del canal sirva también de lista de tareas. **❓** basta con responder (pregunta, elección, autorización), **👀** hay una entrega para revisar (`POST /api/threads/{thread_id}/review`) y **📋** hay una tarea que solo tú puedes hacer fuera del chat, como un paso manual en una interfaz, iniciar sesión/MFA, aprobar o pagar (`POST /api/threads/{thread_id}/action`). El agente elige uno al terminar su turno. Todos comparten el único espacio de resultado con `✅` / `⚠️`. `CCDB_REVIEW_THREAD_MARKER` y `CCDB_ACTION_THREAD_MARKER` cambian `👀` y `📋` (vacíos los desactivan).

### Ingesta externa autenticada con recuperación de resultados (`/api/ingest`)

`POST /api/ingest` permite **crear sesiones con autenticación y adjuntos** desde clientes externos no confiables (extensiones de navegador, atajos móviles, webhooks). A diferencia de `/api/spawn` (confianza local en localhost), exige un `ingest_token` dedicado (configura `CCDB_INGEST_TOKEN`, independiente de `api_secret`) y admite archivos en base64 que se escriben en `{working_dir}/ingest/{thread_id}/` para que la sesión pueda leerlos. Crea un hilo real de Discord para que toda la interacción sea observable.

**Entra ID en lugar de un token compartido.** Configura `CCDB_INGEST_ENTRA_TENANT_ID`, `CCDB_INGEST_ENTRA_CLIENT_ID` y `CCDB_INGEST_ENTRA_ALLOWED_OIDS` para que las mismas rutas (`/api/ingest*`, `/api/teams/sync/*`) acepten también `Authorization: Bearer <Entra ID v2 access token>`. El token se verifica con las claves de firma del inquilino (solo RS256). `iss`/`tid` deben corresponder al inquilino, `aud` a la aplicación (identificador de cliente o `api://<client ID>`), `scp` debe contener `CCDB_INGEST_ENTRA_SCOPE` (por defecto `access_as_user`) y `oid` debe figurar en la lista autorizada. Se rechaza incluso un token válido de otro miembro del inquilino. El token estático sigue funcionando en paralelo. Expón un ámbito `access_as_user` en el registro de aplicación y solicita `api://<client ID>/access_as_user` desde el cliente.

La sesión es **interactiva** (un hilo real de Discord donde puedes seguir respondiendo), pero también puedes recuperar su respuesta final mediante programación. Cuando está configurada la recuperación de resultados (conexión automática mediante `setup_bridge()`), la respuesta incluye un `result_id` y `GET /api/ingest/{result_id}` consulta periódicamente la respuesta final. En una ingesta con Discord que crea un hilo, esa respuesta se adjunta como `ccdb-answer.md` (contenido oficial) y como `ccdb-answer.txt` de texto plano idéntico byte a byte para clientes que previsualizan adjuntos Markdown sin conservar saltos de línea. Las ejecuciones de consola sin interfaz gráfica no crean hilo de Discord y solo devuelven la respuesta consultando `result_id`. El recorrido completo consiste en publicar hilo y adjuntos → esperar → leer el archivo oficial de respuesta o consultar el resultado → copiarlo a tu sistema (por ejemplo un hilo de Teams), mientras Discord conserva el historial.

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

**Etiqueta lo que creas (`tags`).** Añade `"tags": ["monthly-report"]` y el hilo llevará esas etiquetas en el tablero de Ebi AI Console, de modo que una vista guardada como `tag:monthly-report` enumere exactamente los hilos creados por tu integración. Las etiquetas son palabras individuales (letras, dígitos, `. _ : / -`) en minúsculas, como máximo 20. Una etiqueta incorrecta produce `400` antes de crear nada. Una solicitud de borrador de respuesta de Teams Channel Exporter recibe automáticamente la etiqueta `teams-exporter`. Consulta [docs/console.md](../../console.md#saved-views-and-the-filter-language).

El endpoint requiere activación. Sin configurar `ingest_token`, `POST` responde `503`. Si no se puede recuperar el resultado, `POST` simplemente omite `result_id` y `GET /api/ingest/{id}` devuelve `503`. La creación de la sesión sigue igual en todo lo demás. El almacén de resultados **no** conserva el cuerpo de la solicitud ni los adjuntos (solo estado, texto final e identificador del hilo). Los resultados se limitan a 200 filas.

#### Los borradores de respuesta de Teams empiezan en P0

Una solicitud de Teams Channel Exporter (reconocible por su formato fijo, consulta `claude_discord/teams_exporter.py`) corresponde a una respuesta que alguien espera en Teams. Al crearse, su hilo entra en el tablero de la consola con **P0** como prioridad propia del elemento para que la clasificación no la modifique y aún puedas bajarla. Ningún modelo lo clasifica como terminado. Sin consola esto no tiene efecto.

#### Los paquetes zip se descomprimen al llegar

Un cliente puede empaquetar todos los archivos de un hilo en un `.zip` para respetar los límites de 20 adjuntos y 50 MB por solicitud. ccdb lo extrae en un directorio vecino `<name>_files/` y entrega a la sesión las rutas de los archivos extraídos en lugar del paquete. Así las instrucciones solo incluyen rutas y la sesión lee lo necesario. La extracción se limita a 5000 entradas y 200 MB descomprimidos y omite cualquier entrada que saldría de su directorio.

El paquete **solo** se sustituye si la extracción produjo archivos. `zipfile.is_zipfile()` busca un registro de fin de directorio central cerca del *final* del archivo sin exigir que *empiece* como archivo comprimido. Un binario opaco grande (registro `.evtx` de Windows, volcado de memoria o captura de paquetes) podría confundirse por azar con un paquete vacío. Tanto ese archivo como un zip realmente vacío se conservan tal como llegaron, sin «descomprimirlos» a nada y borrarlos. También quedan intactos los paquetes rechazados o mal formados. Nada se pierde al entrar.

#### Entrega verificada de adjuntos (`attachments_manifest`)

Antes, si se perdía un adjunto en el cliente, nadie lo detectaba. ccdb guardaba lo recibido e indicaba una cantidad imposible de comprobar y la sesión respondía como si tuviera un archivo que nunca recibió. Envía un **manifiesto** para que ccdb verifique la entrega. Incluye una entrada por cada adjunto del origen e indica con `status` si sus bytes viajan en esta solicitud.

```bash
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "Draft a reply",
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
| `embedded` (predeterminado) | Los bytes están en esta solicitud y ccdb espera encontrar un archivo coincidente |
| `linked` | Solo se obtuvo una URL (sin permiso del servidor, barrera de autenticación, …) |
| `skipped` | Se omitió deliberadamente (límite de tamaño, filtro) |
| `failed` | Falló la captura o descarga |

ccdb asocia cada entrada `embedded` a un archivo entregado **primero por sha256**, después por nombre exacto, luego por el prefijo de índice `4_image.png` que añade el empaquetador para nombres repetidos y por último por tamaño. Cada archivo se usa como máximo una vez para que dos adjuntos llamados `image.png` no puedan atribuirse el único archivo recibido. Las discrepancias se comunican de cuatro maneras. Un bloque ⚠️ **al principio de las instrucciones de sesión** enumera los archivos ausentes y pide no inventar su contenido (con aviso adicional si afecta al mensaje más reciente), se escribe un registro `ATTACHMENTS-REPORT.md` junto a los archivos, se incluye el veredicto `attachments` en la respuesta anterior y se anota un `WARNING` en el registro. Proporcionar `message` también agrupa las rutas por mensaje de origen y marca el grupo más reciente para leerlo primero.

Configura `CCDB_INGEST_REQUIRE_COMPLETE=1` (o `ingest_require_complete=True`) para **rechazar** con `409` una ingesta con pérdidas y evitar iniciar una sesión con pruebas parciales, especialmente cuando los adjuntos *son* la solicitud. Si omites por completo el manifiesto, nada cambia. La ingesta se indica como `verified: false` y nunca como completa verificada.

#### Resúmenes acumulados por hilo para ingestas largas (`/api/ingest/summary`)

Un cliente de ingesta que siga respondiendo durante meses en el mismo hilo **de origen** (en particular la extensión de Teams) tendría que volver a exportar todo el historial en cada ejecución. El modelo «Hilo = Sesión» de ccdb crea un hilo de Discord y una sesión de Claude *nuevos* por ingesta y no recuerda el hilo de origen. Activa un **resumen acumulado** compacto identificado por un `summary_key` estable proporcionado por el cliente (por ejemplo, el identificador del mensaje raíz de origen) y guardado en la nueva tabla `thread_summaries`. Así el cliente puede enviar solo las **diferencias** y la sesión sigue recibiendo todo el contexto histórico.

1. Antes de exportar, el cliente llama a `GET /api/ingest/summary?key=…` (externo, requiere token de ingesta) para leer `summary` y `marker` almacenados y limita la exportación a mensajes posteriores a `marker`.
2. `POST /api/ingest` acepta `summary_key` y `latest_marker`. ccdb incorpora el resumen almacenado como contexto a las instrucciones y pide a la sesión que guarde uno actualizado.
3. La sesión llama a `POST /api/ingest/summary` (plano de control interno, localhost, mismo modelo de confianza que `/api/tasks`) con su propio `result_id` y el nuevo `summary`. ccdb resuelve la clave y avanza `marker` **a partir de la fila de ingesta**. La posición de lectura solo avanza cuando se guarda un resumen (tras un fallo se vuelven a exportar las mismas diferencias sin saltarse mensajes).

`DELETE /api/ingest/summary?key=…` fuerza un resumen completo. El marcador es opaco para ccdb y la sesión nunca lo manipula, lo que impide desajustes. Es totalmente compatible con versiones anteriores y no requiere configuración. Omite `summary_key` y la ingesta funcionará como antes. El servicio externo solo expone la ruta `GET` (lectura). Escribir un resumen solo se permite desde localhost. `ingest_results` incorpora las columnas `summary_key`/`pending_marker` (migración automática en bases existentes).

#### Réplica de un hilo de origen en archivos sin procesar (`/api/teams/sync`)

El resumen acumulado anterior conserva una *síntesis* del hilo de origen. Para guardar en disco la **conversación original**, de modo que la sesión pueda leer lo que realmente se dijo y puedas comprobar una respuesta, usa el par de operaciones de sincronización. Guarda un archivo por mensaje y el cliente **no tiene que mantener ningún estado de sincronización**.

1. `POST /api/teams/sync/plan` — El cliente envía el identificador y el hash de contenido de cada mensaje visible (sin cuerpos, así un hilo de 1000 respuestas cuesta decenas de KB). ccdb responde con `want_messages` / `want_attachments`, el subconjunto que le falta o cuyo hash difiere, además de `newest_have_mid` para que el cliente deje de desplazarse antes.
2. `POST /api/teams/sync/push` — El cliente sube exactamente ese subconjunto con los bytes de los adjuntos en base64.

Un hash *cambiado* y un identificador *nunca visto* plantean la misma consulta. Seguir una **edición** en origen surge de la misma comparación, sin función aparte. La versión anterior se conserva bajo `_history/` sin sobrescribirla.

Solo se comparan hashes del mismo esquema. Si el cliente cambia la fórmula (`fnv1a:` → `fnv1a2:`), se actualiza la clave del mensaje almacenado en el sitio sin escribir `_history/`. Así una actualización del cliente no parece miles de ediciones. Teams carga imágenes bajo demanda. Un adjunto ya en disco conserva su enlace `📎` aunque un envío posterior no lo declare y un nombre declarado dos veces solo se muestra una.

```
{title}--{root_mid}/
  thread.json      identity, coverage, unresolved attachment gaps
  chain.jsonl      append-only order + revision journal
  README.md        how a session should read this folder
  messages/{mid}.md          one message, YAML frontmatter (author, timestamp, prev, hash, edited, deleted)
  messages/{mid}/…           that message's attachments
  _history/{mid}.{hash}.md   superseded versions
```

Se evita guardar `next` **deliberadamente** porque obligaría a reescribir un archivo existente en cada respuesta. El orden se conserva en `chain.jsonl` y, como la identidad es el identificador de mensaje de origen en milisegundos Unix, los nombres se ordenan cronológicamente por sí solos.

#### Devolver la respuesta al hilo de origen (`/api/teams/reply/status`)

Un cliente que envía `reply_target: {"thread": …}` con `POST /api/ingest` vincula la ejecución a ese hilo. ccdb registra como base el mensaje almacenado más reciente e indica a la sesión que guarde el cuerpo de la respuesta en texto plano en `reply-drafts/{result_id}.txt` dentro de la carpeta del hilo, también en turnos posteriores.

`POST /api/teams/reply/status` recibe el mismo cuerpo que `/plan`, con el texto de cada mensaje, y responde según la última ejecución vinculada. El cliente no guarda estado, así que al reabrirlo en cualquier hilo obtiene la respuesta correspondiente.

| Estado | Significado |
|---|---|
| `none` | No hay ejecución vinculada al hilo |
| `generating` | Hay un turno activo o la ejecución acaba de empezar |
| `ready` | El cuerpo guardado está actualizado |
| `unverified` | Sin archivo de cuerpo, `draft` es el mensaje final de la sesión. Podría ser un informe de trabajo, así que muéstralo antes de copiarlo |
| `stale` | Hay un mensaje posterior a la base o se editó uno anterior. `changes` los enumera y se sigue devolviendo `draft` |
| `posted` | El hilo contiene el cuerpo, con posibles retoques menores, y nada después |
| `failed` | La ejecución terminó sin cuerpo. `reason` explica el motivo |

Un fallo de vinculación nunca detiene la sesión. La respuesta de `/api/ingest` lo indica en `reply_link`.

Cuando la persona haya publicado su respuesta, `POST /api/teams/reply/done` (mismo cuerpo y token) cierra todos los hilos que ccdb creó para ese hilo de Teams como el botón Done de la consola. Solo se pueden cerrar esos hilos, nunca un identificador arbitrario. Si alguno aún tiene un turno activo, se rechaza con 409 y no se cierra ninguno. Sin hilo vinculado responde 404. `/status` anuncia la ruta como `capabilities.reply_done` para que el cliente pueda ocultar el botón en servidores antiguos.

Si el hilo original avanza mientras aún se redacta la respuesta, `POST /api/teams/reply/stop` (mismo cuerpo y token) detiene el turno activo de cada hilo creado para ese hilo de Teams como el botón Stop de la consola. Luego el cliente sincroniza y solicita otra respuesta como siempre. Si no hay nada en ejecución no se considera error (`stopped: []`) y se puede regenerar enseguida. Devuelve 404 si nunca se creó ningún hilo. Se anuncia como `capabilities.reply_stop`.

El directorio es la única fuente de verdad. `plan` se responde leyéndolo. Si borras un archivo de mensaje, la siguiente sincronización lo recupera. Una subida interrumpida se completa en la siguiente y pulsar dos veces no tiene efecto adicional. Un adjunto que no se pudo guardar **nunca** se da por entregado. Figura en `thread.json`, en el `README.md` de la carpeta, en la respuesta de subida y sigue apareciendo en `want_attachments` hasta que llegan sus bytes.

Los hilos se archivan en una carpeta por empresa según `{root}/{company}/{title}--{root_mid}/`. El cliente puede enviar `thread.org`, pero manda `orgs.json` en la raíz de sincronización, un mapa `team GUID → company` editable a mano que prevalece sobre el cliente para que las correcciones perduren. El primer nombre que envía el cliente sirve para aprender un equipo desconocido. Sin etiqueta, se usa lo que ya muestra la bóveda. El hilo va a la empresa donde haya otro hilo del mismo equipo o, para chats cuyo equipo derivado siempre es nuevo, a la única empresa en la que figuren sus participantes (se excluyen personas presentes en varias, como el operador, y la inferencia requiere al menos dos empresas en disco). La empresa inferida se registra en `orgs.json` igual que una escrita a mano. Los casos ambiguos quedan en la raíz. La empresa es una etiqueta ajena a la identidad (`{team}/{root_mid}`), de modo que reclasificar nunca vuelve a subir datos. Un hilo movido a mano a una carpeta de empresa sigue sincronizándose. Así se migra una bóveda plana existente.

Los hilos se guardan por defecto bajo `{working_dir}/teams` junto al árbol `ingest/`. Configura `CCDB_TEAMS_VAULT_ROOT` (o `teams_vault_root=`) para guardarlos en otro sitio, como una bóveda de notas que ya lees en un editor. Ambas rutas usan el mismo token bearer de ingesta que `/api/ingest`, están disponibles en el servicio externo y no crean sesiones.

### Medir tu propia atención (`/attention`)

El tiempo de agente es barato. Lo que se agota es el del operador al leer respuestas, decidir y dar instrucciones. El relay registra metadatos (nunca texto) de cada mensaje humano que llega a una sesión de Discord o Teams y estima minutos de atención humana por día e hilo. Los mensajes separados por hasta 10 minutos forman una ráfaga. Se suma a su duración una preparación de 2 minutos y se reparten los minutos entre hilos según los caracteres escritos (cada adjunto cuenta como 50 caracteres).

```bash
/attention                                   # ephemeral: today, last 7 days, top threads
curl "$CCDB_API_URL/api/attention?group_by=thread&from=2026-09-28&to=2026-10-04"
ccdb attention-backfill --guild <id> --since 2026-09-01   # seed history (owner only)
```

Activo por defecto (`CCDB_ATTENTION_ENABLED=false` detiene el registro). Cada cifra se identifica como estimación e indica sus parámetros. Consulta [docs/attention.md](../../attention.md).

### Ebi AI Console — clasifica el trabajo de los agentes desde el ordenador o el móvil

Pantalla de clasificación diseñada en torno a la API con su propio servicio autenticado. La vista predeterminada **Focus** responde a «¿qué hago ahora?». Un modelo rápido (el más barato del backend elegido con `/backend`, en una consulta sin herramientas) lee cada hilo abierto con novedades y completa los datos que nadie fijó a mano, como prioridad, plazo mencionado, siguiente paso, si puede hacerse ya o debe esperar y si exige un lugar o dispositivo (📍 casa, oficina, ordenador de trabajo). Solo se sitúa primero lo que puedes hacer aquí y ahora. Un valor manual siempre prevalece y queda fijado (`CCDB_CONSOLE_TRIAGE=0` desactiva la clasificación). La misma consulta indica si la conversación daría para un vídeo de tu canal. Si es así, añade la etiqueta `video-idea` (**🎬 Video ideas** bajo ＃ Tags) con un título provisional y puntos para tratar que aparecen bajo cada fila al abrir la etiqueta. Se excluye material confidencial y si quitas la etiqueta nunca se repone ([detalles](../../console.md#video-ideas)). Los hilos también se ordenan según a quién le toca actuar en **Inbox** (❓ / 👀 / 📋 / ⚠️ te toca a ti), **Running / waiting** (en ejecución, en cola o a la espera de que se reanude automáticamente), **To do**, **Idle**, un **Tree** de proyectos e hilos principales, **Snoozed** y **Done**, más una vista **Recent** de todos los elementos, incluidos los terminados, por última actividad. Hay prioridades P0–P3, fechas límite y aplazamientos. Cada hilo muestra la ocupación del contexto tras el último turno (🧠 45%, ámbar desde el 70%, rojo desde el 90%) para anticipar la compactación. Responde, marca como terminado o anota trabajo nuevo. La captura rápida lo entrega de inmediato a un agente por defecto (una casilla recordada por navegador permite conservarlo como nota simple). Se ejecuta en una conversación propia de la consola sin hilo de chat, con el mismo ejecutor de sesiones y la transcripción en la base de sesiones. Las respuestas reanudan la misma sesión. El estado se deduce de datos que ccdb ya conoce (marcadores de resultado, turnos activos, cola de plazas y jerarquía de creación), sin tareas nuevas para los agentes. Solo prioridad, plazo, aplazamiento, proyecto y principal se guardan en una tabla nueva `work_items`. Los hilos se muestran en Markdown y el botón «⚙ Activity» agrupa la actividad propia del relay (llamadas a herramientas, líneas de estado e instrucciones automáticas). Puedes ajustar columnas. El trabajo nuevo para ti emite un sonido y puede mostrar una notificación de escritorio. Se previsualizan sin descargar imágenes y archivos de texto (Markdown, HTML aislado que conserva su CSS pero no ejecuta scripts ni descarga recursos, CSV, JSON, registros y código). Puedes pegar, arrastrar o elegir cualquier archivo para una respuesta o trabajo nuevo. El cuadro de respuesta autocompleta comandos de barra y habilidades (con un `/compact` real en conversaciones de Codex). La navegación muestra sesiones activas / límite con − / + para modificar al instante la concurrencia, que se conserva tras reinicios. Cada hilo ofrece ⏸ Pause, ■ Stop y ▶ Resume con un clic, o ⏫ First / ⏬ Later mientras espera plaza. Un selector sobre la respuesta cambia backend, modelo y esfuerzo desde el próximo turno y el mismo selector en la navegación fija los valores iniciales de conversaciones nuevas. Admite teclado en ordenador e instalación en la pantalla de inicio del móvil.

Para leer una lista sin que se reordene mientras tanto, elige **Pause list updates** en la parte superior del menú. Un aviso indica cuándo hay cambios en espera, y la conversación abierta sigue recibiendo mensajes. Se aplica a una sola pestaña hasta que reanudes las actualizaciones o recargues la página. Consulta [Pausar las actualizaciones de la lista](../../console.md#pause-list-updates).

Para ver una lista de trabajo en columnas por estado, sección, proyecto u objetivo, activa **🧪 Development preview → Kanban**. Las columnas por sección muestran las listas de trabajo de la barra lateral una junto a otra. Marca un trabajo como hecho o posponlo hasta las 9:00 de mañana desde su tarjeta, o selecciona una columna entera para completar todos sus trabajos a la vez. Está desactivado de forma predeterminada y arrastrar una tarjeta no cambia nada. Consulta [Vista Kanban](../../console.md#kanban-layout-development-preview).

Para que la lista ocupe más espacio en la pantalla del móvil, activa **🧪 Development preview → 📱 Compact phone header**. El uso de IA, la búsqueda de mensajes y el filtro pasan a ser iconos en una sola fila de la cabecera, y el cuadro de captura rápida muestra una sola línea hasta que lo tocas. Está desactivado de forma predeterminada y las pantallas anchas no cambian. Consulta [Cabecera compacta para móvil](../../console.md#compact-phone-header-development-preview).

Para probar una paleta oscura neutra con esquinas Fluent y una selección más visible, activa **🧪 Development preview → Fluent 2 appearance**. La disposición no cambia. Está desactivado de forma predeterminada y se aplica a todas las personas que usan el servidor. Consulta [Apariencia Fluent 2](../../console.md#fluent-2-appearance-development-preview).

Para cambiar la Console entre japonés e inglés, usa el selector **JA | EN** situado junto al nombre en la parte superior del menú. El navegador recuerda la elección.

Para hacer una pregunta breve sin iniciar un hilo, activa **🧪 Development preview → Ask AI** y pulsa **Alt+Q** o el botón **Ask AI**. Claude, Codex, pi o agy responde en una ventana pequeña. No se guarda nada a menos que elijas **Continue in a thread**. Está desactivado de forma predeterminada. Consulta [Ask AI](../../console.md#ask-ai-a-short-question-without-a-thread-development-preview).

Para editar archivos `.drawio` en la Console, configura `CONSOLE_DRAWIO_ORIGIN` con un editor de draw.io alojado por ti y activa **🧪 Development preview → draw.io diagrams**. Al guardar se comprueba que nadie más haya cambiado el archivo, y puedes pedir a la IA del hilo que cambie una sola forma o todo el diagrama. Está desactivado de forma predeterminada. Consulta [Editar diagramas de draw.io en la Console](../../drawio.md).

Para despejar los hilos detenidos y los candidatos a finalización sin abrirlos uno a uno, pulsa **🤖 Let the AI check and complete**. La IA lee cómo terminó cada hilo, completa los que no tienen nada pendiente y enumera lo que falta en los demás, con el siguiente paso. El trabajo en ejecución o en espera y las decisiones abiertas mantienen abierto un hilo, y **Reopen** deshace una finalización. Consulta [Dejar que la IA compruebe y complete](../../console.md#letting-the-ai-check-and-complete).

#### Objetivos: comprueba que el trabajo diario sirve a lo importante

**🧭 Goals** te permite comprobar si el trabajo diario sirve a lo que quieres conseguir en meses o años. La Console por sí sola guarda objetivos, planifica con la IA y vincula conversaciones. Una nota de objetivos opcional añade un árbol de objetivos y revisiones con IA. Para replantear los propios objetivos, elige **🧭 Take time with your goals**: una [conversación tranquila](../goals.md#dedicar-tiempo-a-tus-objetivos) con instrucciones de no iniciar ningún otro trabajo. Consulta [Objetivos](../goals.md).

![Objetivos en la Console con Talk to AI y Plan with AI](../../images/guide/en/goals-console.png)

En **🗓 Schedules → Standard jobs**, ejecuta **Goal consistency check** una vez o a diario, y ejecuta, pausa o reintenta los trabajos que un operador haya [registrado](../../routines.md). Consulta [Programaciones integradas](automation.md#programaciones-integradas-en-la-console).

#### Publicar en redes sociales desde la captura rápida

La captura rápida también te permite [publicar en redes sociales](../../console.md#post-to-social-networks).
El servidor de la Console recuerda los destinos y, para cada uno, los idiomas (uno, o dos en una misma publicación en el orden que elijas) y tus propias instrucciones. Todos los dispositivos parten de las últimas opciones guardadas, y las comparten todas las personas que inician sesión en esta Console. Al enviar la solicitud, autorizas cada publicación por separado.
Abre **⚙️ Social destinations** en el menú o el engranaje junto a **Post to social networks**. ✏️ añade una instrucción para una red.

![Social destinations: LinkedIn publica en inglés y después en japonés con su propia instrucción](../../images/guide/en/social-destinations.png)

#### Acerca de esta Console

**ℹ️ About this Console** en el menú muestra la versión en ejecución, con enlaces al repositorio, las notas de la versión, la guía y el formulario de incidencias. También presenta el plugin opcional Ebi Workspace y al autor.

![About this Console: versión 6.0.0 y enlaces](../../images/guide/en/about.png)

Si la Console te parece lenta, elige ahí **⏱ Load times**. Muestra cuánto tardó en abrirse la Console durante los últimos 7 días y qué rutas de la API son las más lentas en el servidor. Las mediciones se quedan en tu relay y solo contienen números y nombres de listas fijas, como patrones de rutas; nunca títulos, identificadores ni contenido. Consulta [Cuánto tarda la Console](../../console.md#how-long-the-console-takes).

#### Leer una nota sin salir de la Console

Con un Workspace configurado, `#note/<vault path>` o **📝 Find a note** abre cualquier nota de la bóveda, renderizada con sus enlaces. **Ask AI** abre una conversación junto a ella: la nota se vuelve a mostrar a medida que la IA la actualiza, con las partes modificadas marcadas, y puedes editarla a mano en cualquier momento. Las tareas de objetivos del inicio de Secretary abren su nota de esta forma. Con el plugin Ebi Workspace, cada tarea bajo **🗂️ From Ebi Workspace** en Focus tiene un botón **📝 Note** que abre la nota de origen con la línea de la tarea marcada, y **🤖 Tell the AI** admite una línea sobre qué debe hacerse con la tarea («no me corresponde, quítala de mi lista»), con archivos si hace falta: la IA actualiza las notas o te responde con una pregunta, y su respuesta aparece encima de la lista.

![El visor de notas mostrando una nota de objetivos](../../images/guide/en/note-viewer.png)

El 📄 junto al cuadro de respuesta lo rellena con una petición para resumir el hilo en una página HTML y adjuntarla. Como 🌃, no envía nada. En pantallas de 700 px de ancho o menos, se coloca con 📎, 🌃 y **Send** en un bloque de 2×2 a la derecha del cuadro; solo se oculta cuando una pantalla así tiene además 500 px de alto o menos, como un móvil pequeño en horizontal. `CCDB_HTML_BRIEF_TEMPLATE_FILE` sustituye el texto integrado y `{{project}}` se convierte en el proyecto de Ebi Workspace del hilo.

Las conversaciones principales muestran un panel plegable **Delegated work** con el estado de hijos y nietos, últimos informes de agentes y cantidades de tareas activas, pendientes de atención y terminadas. Abre un secundario para inspeccionarlo, usa **Back to parent** para volver al superior inmediato o **Main conversation** para la raíz y envía solicitudes y decisiones normales al principal. La respuesta al secundario permanece oculta hasta elegir **Reply directly to this child**. Consulta la [guía de consola](../../console.md#parent-conversations-and-delegated-work).

Los recordatorios programados y avisos de API con el color estándar de notificación aparecen en la vista normal, incluidas las tarjetas entregadas antes de esta actualización. No necesitas activar «⚙ Activity» para verlos. Programar una notificación publica un recordatorio sin iniciar un turno de agente. Responder inicia el agente. Consulta la [guía de consola](../../console.md#reading-a-thread).

```bash
uv add "claude-code-discord-bridge[console] @ git+https://github.com/ebibibi/ebi-agent-chat-relay.git"
CCDB_CONSOLE_PORT=8100                                     # off unless set; passkey sign-in by default
# Optional extras on top of (or instead of) passkeys:
# CCDB_CONSOLE_ACCESS_TEAM_DOMAIN=myteam.cloudflareaccess.com  # Cloudflare Access JWT…
# CCDB_CONSOLE_ACCESS_AUD=<aud tag>
# CCDB_CONSOLE_ALLOWED_EMAILS=me@example.com               # …plus a required allowlist
# CCDB_CONSOLE_TOKEN=...                                   # a 32+ char bearer token for scripts
```

**Siempre exige autenticación**. Por defecto se usa una **clave de acceso** (WebAuthn con verificación de usuario obligatoria), inicio multifactor resistente al phishing sin cuenta de terceros. La primera clave se registra con un código de configuración de un solo uso que ccdb escribe en su registro. Añade otros dispositivos desde uno autenticado. Las sesiones se gestionan en el servidor con cookies `HttpOnly`, `SameSite=Strict` (solo se guarda un hash). Las claves necesitan un origen seguro (`https://…` o `http://localhost`, no una dirección IP). La API JSON bajo `/console/api` define el contrato y el cliente web incluido es uno de sus consumidores. Consulta [docs/console.md](../../console.md), [ADR-0010](../../adr/0010-add-an-api-first-console-on-its-own-listener.md), [ADR-0011](../../adr/0011-let-the-console-own-its-conversations.md) y [ADR-0012](../../adr/0012-sign-in-to-the-console-with-passkeys-by-default.md).

### Reanudación al arrancar

Si el bot se reinicia en plena sesión, las sesiones interrumpidas de los hilos de Discord y las conversaciones de la Console se reanudan automáticamente cuando vuelve a estar en línea. Hay cuatro formas de marcarlas para reanudación.

- **Automática (reinicio por actualización)** — `AutoUpgradeCog` captura todas las sesiones activas justo antes del reinicio por actualización de paquete y las marca automáticamente.
- **Automática (apagado limpio)** — `ClaudeChatCog.save_running_turns()` marca todas las sesiones en curso cada vez que el bot se apaga limpiamente (`systemctl stop`, `bot.close()`, SIGTERM, etc.).
- **Automática (caída)** — Cada turno en curso también queda registrado mientras se ejecuta, por lo que un turno cortado por SIGKILL o por falta de memoria se reanuda en el siguiente arranque. Tras dos reanudaciones automáticas seguidas que también terminen en caída, o una interrupción de más de 5 minutos, se avisa en la conversación de que se detuvo y se marca con `⚠️` en lugar de reanudarla, y basta con responder para continuarla. Consulta [Fiabilidad en ejecución](../../runtime-reliability.md#turns-cut-off-by-a-crash).
- **Manual** — Cualquier sesión puede llamar directamente a `POST /api/mark-resume`.

Un turno reanudado puede repetir algo que el interrumpido ya hizo, como una publicación o una llamada a otro servicio. El prompt de reanudación pide al agente que primero informe de en qué punto está todo.

### Cambio de backend — Claude / Codex / local / AG-UI / pi bajo demanda

ccdb incorpora cuatro comandos de barra que cambian qué IA atiende la próxima sesión sin reiniciar el bot.

- `/backend [name] [scope]` — Muestra o cambia el backend. `name` admite `claude`, `codex`, `local`, `agui`, `pi` o `antigravity`. `scope` admite `thread` (solo este hilo) o `global` (predeterminado para todo el servidor). Si omites `scope`, se resuelve automáticamente. En un hilo se aplica a ese hilo y fuera de él establece el valor global.
- `/model [name] [scope]` — Muestra o cambia el modelo del backend **actual**. Cada backend recuerda su preferencia y cambiar de uno a otro conserva tus modelos favoritos. Deja el modelo sin configurar para usar el valor predeterminado de la CLI (por ejemplo, Codex usa `model` en `~/.codex/config.toml` y ccdb sigue el valor de la consola sin fijar una versión). El autocompletado de `name` se **descubre en directo**. ccdb consulta al endpoint de modelos de Anthropic con las credenciales que ya tiene la CLI de Claude Code para saber qué modelos ve tu cuenta. Así un modelo publicado esta mañana aparece en el desplegable sin actualizar ccdb. Los alias (`opus`, `sonnet`, …) indican a qué modelo remiten actualmente. Sin conexión, sin autenticación o en Bedrock/Vertex/Foundry se usa discretamente una pequeña lista estática. Configura `CCDB_MODEL_DISCOVERY=0` para usarla siempre. Las sugerencias de Codex también se descubren, pero localmente. Su CLI no ofrece una lista de modelos, así que ccdb lee el catálogo ya descargado por la CLI (`$CODEX_HOME/models_cache.json`) sin llamar a OpenAI. Una generación nueva como `gpt-6-astra` aparece en cuanto la CLI de Codex la ha visto. Si nunca se ejecutó en este equipo se usa una pequeña lista estática. pi se descubre igual y por el mismo motivo. ccdb lee dos catálogos en `~/.pi/agent` (cambia el directorio con `CCDB_PI_HOME`), `models-store.json`, descargado por pi para proveedores conocidos, y `models.json`, donde declaras los tuyos (un endpoint local de Ollama, una pasarela). Se combinan porque de otro modo un hilo cuyo único proveedor útil sea el declarado a mano no vería el único modelo que puede ejecutar. Las sugerencias de pi están totalmente calificadas (`anthropic/claude-opus-5`, `ollama/gpt-oss:120b`) porque un `--model` simple de pi es un *patrón* aproximado. `opus` se resuelve al primer opus que pi clasifique, una decisión que ccdb no debe tomar por ti. Sigue funcionando cualquier identificador que escribas.
- `/effort [level] [scope]` — Muestra o cambia el **esfuerzo de razonamiento** del backend actual. Los niveles dependen del backend. Claude admite `low/medium/high/xhigh/max` y Codex admite `minimal/low/medium/high/xhigh/max/ultra` (asociado a `model_reasoning_effort` de la CLI). El conjunto de Codex es la *unión* entre modelos y cada uno acepta solo una parte. `minimal` solo está disponible en los antiguos GPT-5.x y `max`/`ultra` solo en GPT-5.6 y GPT-6. La CLI de Codex rechaza niveles incompatibles con el modelo elegido y el error llega al hilo. Déjalo sin configurar para usar el valor predeterminado de la CLI.
- `/ollama status|list|ps|show|pull|rm|use` — Gestiona el entorno de ejecución del backend `local`. `/backend` y `/model` eligen modelo pero no indican qué hay instalado, qué cabe ni qué reside en memoria, las únicas preguntas relevantes si fallan los backends en la nube. `/ollama` refleja la API de Ollama precisamente para ello, con autocompletado de argumentos de modelo. Señala modelos que no anuncian la capacidad `tools` (Codex actúa solo mediante llamadas a herramientas y esos modelos *describen* la edición sin realizarla) y se niega a eliminar el elegido. Consulta [docs/local-backend.md](../../local-backend.md#managing-the-runtime-ollama).

**El modelo local no tiene variable de entorno.** Se eliminó `CCDB_LOCAL_MODEL` porque era una segunda fuente de verdad invisible que podía discrepar de la selección de Discord. Se ejecuta lo elegido por `/ollama use` (o `/model`) y `/ollama list` lo marca con `▶`.

Los cuatro comandos guardan la selección en SQLite mediante `SettingsRepository` y esta sobrevive a reinicios del bot. Sin argumentos muestran el valor global actual y cualquier ajuste propio del hilo.

**¿Qué pasa si el hilo ya tiene sesión?** Los identificadores de sesión no son interoperables entre CLI. Pasar un identificador de ejecución de Codex a `claude --resume` (o un UUID de Claude a `codex exec resume`) falla en la propia CLI. Por eso ccdb realiza una **transferencia de conversación mediante archivos** tanto para cambios por hilo como globales.

1. Conserva el identificador anterior lo suficiente para localizar el JSONL local del backend (`~/.claude/projects` o `~/.codex/sessions`).
2. Extrae una transcripción limitada del texto de usuario y asistente. Excluye instrucciones de sistema y desarrollador, razonamiento oculto, llamadas y resultados de herramientas y datos de imágenes.
3. Abre una sesión nativa en el nuevo backend y antepone la transcripción al primer mensaje nuevo del usuario. El nuevo identificador sustituye entonces la asignación anterior de forma normal.

Los seguimientos programados que publican en un hilo existente (tareas registradas con `thread_id`, `ScheduleWakeup`) aplican la misma comprobación. Si el backend que creó la sesión difiere del que ejecuta la tarea, el programador inicia una sesión nueva con la transcripción transferida sin intentar reanudar un identificador que la CLI no encuentra. Una reanudación rechazada por la CLI nunca se guarda en el hilo, por lo que un fallo no puede etiquetar mal la sesión para todos los turnos posteriores.

Si el JSONL local falta o es ilegible, ccdb inicia de forma segura una sesión nueva y registra que faltó la transferencia. Los registros anteriores al seguimiento de titularidad por backend conservan el comportamiento antiguo porque no se puede identificar con fiabilidad su origen.

Hay indicadores visuales para recordar con quién hablas.

- Las **sesiones de Claude** empiezan con una tarjeta azul violácea titulada «🤖 Claude Code session started».
- Las **sesiones de Codex** empiezan con una tarjeta verde azulado de OpenAI titulada «🌀 OpenAI Codex session started».
- La tarjeta final antepone una insignia `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` a las métricas habituales de duración, coste, tokens y contexto. (Si se conserva el modelo predeterminado de la CLI, la insignia solo muestra el nombre del backend).

Ejemplo concreto

```text
/backend codex                        # global → codex (next new sessions use codex)
/model gpt-6-astra                    # global → codex uses GPT-6
/effort xhigh                          # global → codex reasons at xhigh effort
                                       # …open a thread, send a message…
/backend claude scope:thread          # this thread only → switch back to claude
/backend agui scope:thread            # this thread only → configured remote AG-UI agent
/model opus scope:thread              # this thread only → claude/opus
/effort max scope:thread              # this thread only → claude reasons at max
                                       # other threads keep the global codex defaults
```

Funcionamiento interno

- `BackendFactory` — Captura al arrancar la configuración estática (ruta del comando por backend o endpoint AG-UI, modo de permisos, directorio de trabajo, herramientas permitidas, tiempo límite, append-system-prompt, esfuerzo, api_port, api_secret) y crea bajo demanda un nuevo `ClaudeRunner`, `CodexRunner` o `AgUiBackend`. `api_port` se conecta automáticamente mediante `setup_bridge` tras arrancar el servidor de la API REST. Los ejecutores de CLI creados por la fábrica siempre reciben `CCDB_API_URL` en el entorno del subproceso.
- `BackendSettings` — Envoltorio ligero sobre `SettingsRepository` que resuelve el backend activo con prioridad **hilo > global > entorno** y guarda los cambios de los comandos de barra.
- Protocolo `SessionBackend` — Interfaz abstracta que cumplen ambos ejecutores. Los componentes internos (cogs, tarjetas, vistas, programador y disparador webhook) reciben un `SessionBackend` sin depender de una clase concreta de ejecutor.

**¿Dónde se autentica cada backend?** Claude Code utiliza tu suscripción actual Claude Pro/Max mediante la CLI `claude` y su `claude login`. Codex usa tu suscripción actual ChatGPT Plus/Pro/Business mediante la CLI `codex` y su `codex login`. ccdb nunca ve las claves de API en bruto, solo invoca la CLI elegida.

### Grupos de cuentas — varias sesiones de acceso por backend

Cuando una cuenta alcanza su límite de uso, normalmente se detienen todos los hilos de ese backend hasta que se renueva la cuota. Si dispones de varias cuentas, enuméralas en un archivo TOML y apunta `CCDB_ACCOUNT_POOLS_FILE` hacia él. El relay elegirá un perfil (un `CLAUDE_CONFIG_DIR` o `CODEX_HOME` con sesión ya iniciada) para cada sesión o turno.

```toml
[pools.claude]
strategy = "priority"        # priority | sticky | round_robin | most_headroom
[[pools.claude.profiles]]
name = "personal"            # the relay's own login
[[pools.claude.profiles]]
name = "work"
config_dir = "/home/me/.claude-work"
```

- **Estrategias** — `priority` agota los perfiles en orden y vuelve a uno anterior cuando se restablece, `sticky` cambia al agotarse y permanece ahí, `round_robin` rota con cada sesión nueva y `most_headroom` elige la menor utilización.
- **Continuidad** — Al pasar un hilo a otro perfil, se copia allí su transcripción y se reanuda la misma sesión (medido en Claude Code 2.1.289 y codex-cli 0.160.0). Si resulta imposible, la nueva sesión recibe el texto de la conversación como contexto inicial.
- **Conmutación por error** — Un rechazo por cuota marca el perfil como agotado hasta el restablecimiento e indica al hilo qué perfil sigue. Con `retry_on_exhaustion = true` se vuelve a ejecutar allí el turno.
- **Visibilidad** — `/usage` enumera todos los perfiles y el aviso final indica cuál atendió el turno.

**Condiciones de servicio.** Eres responsable de cumplir las condiciones de cada proveedor para cada cuenta del grupo. La función solo selecciona entre cuentas que ya tienes. Establece una variable de entorno en el proceso secundario y nunca lee, copia ni guarda tokens.

Las credenciales de proveedor del entorno del relay (`ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY`, …) prevalecen sobre las de cada perfil e impiden usar el grupo. Elimínalas del entorno. El relay avisa al arrancar.

Sin el archivo nada cambia. Referencia completa en [docs/account-pools.md](../../account-pools.md) y ejemplo en [examples/account-pools.example.toml](../../../examples/account-pools.example.toml).

### Entornos de ejecución — dónde se ejecuta el agente

Por defecto todos los backends de CLI se ejecutan en el equipo anfitrión con el usuario del relay (`host`, igual que en versiones anteriores). El operador puede aislarlos a nivel del sistema operativo. `bwrap`, `container` y `ssh` están en **versión preliminar**. `host` sigue siendo el predeterminado y para despliegues aislados se recomienda un `CLAUDE_CONFIG_DIR` / `CODEX_HOME` dedicado (nunca tu propio `~/.claude`).

| Modo | Función |
|---|---|
| `host` | Comportamiento actual y predeterminado |
| `native` | Aislamiento propio del agente. Claude Code usa ajustes `sandbox` mediante `--settings` y Codex usa `--sandbox workspace-write`. pi lo rechaza porque carece de aislamiento propio |
| `bwrap` (preliminar) | bubblewrap con sistema de solo lectura y **`$HOME` vacío** donde solo se vuelven a montar el directorio de trabajo, el estado del agente (archivos de hooks y configuración de solo lectura) y la instalación de la CLI. Sin `sudo`. Se ocultan `.env` del relay, el directorio de ejecución del usuario / D-Bus y el socket de Docker. Se comparte la red |
| `container` (preliminar) | `docker run --rm -i` con tu imagen y la misma protección de configuración y Git que `bwrap` ([Dockerfile de ejemplo](../../../deploy/agent-container/Dockerfile)) |
| `ssh` (preliminar) | Ejecuta la CLI en otra máquina transmitiendo stdin/stdout |

El operador define el valor predeterminado y una lista de modos permitidos en el entorno (`CCDB_EXECUTION_MODE`, `CCDB_EXECUTION_ALLOWED_MODES`). `/sandbox` permite al usuario elegir un modo para un hilo **solo de esa lista**. Si fallan las comprobaciones previas (falta `bwrap`, imagen ausente, equipo inaccesible), el turno falla con una frase sin iniciar ningún proceso. El aviso final indica qué entorno atendió el turno. Consulta [docs/execution-environments.md](../../execution-environments.md) y ADR-0008.

### Conversaciones anonimizadas — Los nombres se quedan en tu ordenador

Trabaja con los documentos de un cliente en Claude Code o Codex mientras un relay en tu ordenador sustituye los nombres que encuentra en todo lo que se envía al modelo, incluidos los archivos que lee el agente, la salida de los comandos y los argumentos de las herramientas. Los nombres reales se restauran en la respuesta. Está desactivado por defecto.

```bash
ccdb anonymize install   # once: the detector, about 3 GB, runs on the CPU
ccdb anonymize status    # can it run here, and if not, why
```

Después, pon un contexto o proyecto en **On** en la Console, o escribe `/anonymize on` en una conversación (Discord, Teams o la Console). `/anonymize` sin argumentos muestra el estado y el motivo. Si no puede funcionar, no se envía nada.

La detección puede pasar por alto algún nombre, así que añade los que conozcas al [diccionario](../../anonymization.md#give-it-a-dictionary). En una Console abierta en el mismo ordenador que la ejecuta, puedes añadir nombres y [ver el último texto que se envió](../../anonymize-contexts.md#check-the-outgoing-text-and-add-a-name). Estas conversaciones necesitan el backend `claude`, o `codex` con su [inicio de sesión de ChatGPT](../../anonymization.md#codex), y el entorno de ejecución `host`, y no admiten imágenes, archivos PDF, búsqueda web ni servidores MCP. Guía: [docs/anonymize-contexts.md](../../anonymize-contexts.md) · límites: [docs/anonymization.md](../../anonymization.md#what-it-does-not-protect-1).

---

**Qué puedes hacer** · [Referencia de funciones](reference.md) · [Primeros pasos](getting-started.md) · [Automatización, programador y API REST](automation.md) · [Arquitectura y contexto del proyecto](architecture.md)
