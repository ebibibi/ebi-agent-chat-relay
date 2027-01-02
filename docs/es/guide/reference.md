# Referencia de funciones

← Volver al [README](../README.md) · [Qué puedes hacer](features.md) · **Referencia de funciones** · [Primeros pasos](getting-started.md) · [Automatización, programador y API REST](automation.md) · [Arquitectura y contexto del proyecto](architecture.md)

## Funciones

### Chat interactivo

#### 🔗 Fundamentos de las sesiones
- **Modo de solo chat** — Si `CHAT_ONLY_CHANNEL_IDS` incluye un canal, solo se muestran las respuestas de texto de Claude. Se ocultan las tarjetas de herramientas, bloques de pensamiento, tarjetas de inicio y fin de sesión y listas de tareas. Las solicitudes de permisos y `AskUserQuestion` siempre aparecen. Ideal para canales públicos con usuarios no técnicos.
- **Hilo = Sesión** — Correspondencia 1:1 entre hilo de Discord y sesión de Claude Code
- **Hilos visibles una semana** — Para cada hilo que crea, ccdb solicita a Discord el plazo máximo de archivo automático (7 días). La conversación en curso conserva su lugar en la lista de hilos del canal sin desaparecer de la barra lateral una hora después de la última respuesta
- **Seguimiento de objetivos** — `/goal <condition>` establece una condición de finalización y Claude sigue trabajando hasta cumplirla. Omite la condición para consultar el estado o pasa `clear` para cancelar
- **Persistencia de sesión** — Reanuda conversaciones entre mensajes mediante `--resume`
- **Transferencia entre backends** — Al alternar un hilo activo entre Claude y Codex, la nueva sesión nativa recibe una lectura limitada de solo texto del JSONL local del backend anterior sin resúmenes manuales ni copiar y pegar
- **Recuperación automática al reanudar Codex** — Si una sesión reanudada de Codex pierde repetidamente su WebSocket antes de producir salida, ccdb inicia otra sesión con una transcripción limitada de solo texto de la conversación anterior, excluyendo datos de imágenes y herramientas
- **Sesiones simultáneas** — Varias sesiones paralelas con límite configurable
- **Cola de sesiones ajustable** — Si todas las plazas de `MAX_CONCURRENT_SESSIONS` están ocupadas, el mensaje de espera ofrece **⏫ Run this next** / **⏬ Let others go first**. `/queue` enumera hilos activos y en espera desde cualquier canal y permite **⏸ pausar** un hilo activo para liberar su plaza. Se reanuda automáticamente (misma sesión mediante `--resume`) al terminar los hilos a los que cedió el turno. Se rechaza la pausa si no hay nada en espera. Los mismos controles están en `GET /api/slots` y `POST /api/slots/{thread_id}/{prioritize|defer|pause}`. Consulta [docs/session-queue.md](../../session-queue.md)
- **Detener sin borrar** — `/stop` detiene una sesión y la conserva para reanudarla
- **Interrupción de sesión** — Enviar un mensaje nuevo a un hilo activo manda SIGINT a la sesión en curso y empieza de nuevo con la nueva instrucción sin necesidad de `/stop` manual
- **[Títulos automáticos de las conversaciones](#títulos-automáticos-de-las-conversaciones)** — Actívalos con `THREAD_AUTO_RENAME=true` para los hilos nuevos de Discord y las conversaciones creadas con la captura rápida de la Console.

#### 📡 Información en tiempo real
- **Estado en tiempo real** — Reacciones con emojis 🧠 pensando, 🛠️ leyendo archivos, 💻 editando, 🌐 buscando en la web
- **Transmisión de texto** — Aparece texto intermedio del asistente mientras Claude trabaja
- **Tarjetas de resultados de herramientas** — Resultados en directo con tiempo transcurrido visible desde el inicio (0 s) y actualizado cada 5 s. Las salidas de una línea aparecen directamente y las de varias quedan plegadas tras un botón para expandirlas
- **Pensamiento ampliado** — Razonamiento en tarjetas marcadas como contenido oculto (clic para revelar)
- **Panel de hilos** — Tarjeta fija en directo con hilos activos y en espera. Se @menciona al propietario al requerir datos

#### 🤝 Intervención humana
- **Preguntas interactivas** — `AskUserQuestion` aparece como botones o menú de selección de Discord. La sesión se reanuda al responder. Los botones sobreviven a reinicios del bot y se @menciona al solicitante cuando se necesitan datos
- **Modo de planificación** — Cuando Claude llama a `ExitPlanMode`, una tarjeta de Discord muestra el plan completo con botones Approve/Cancel. Claude solo continúa tras la aprobación. Se @menciona al solicitante al preguntar y se cancela automáticamente tras 5 minutos
- **Permisos de herramientas** — Si Claude necesita autorización para ejecutar una herramienta, Discord muestra botones Allow/Deny junto con el nombre y la entrada de la herramienta. Se @menciona al solicitante y se deniega automáticamente tras 2 minutos
- **Solicitud de datos MCP** — Los servidores MCP pueden solicitar datos al usuario por Discord (modo formulario con hasta 5 campos de diálogo a partir de un esquema JSON o modo URL con botón de enlace y confirmación Done). Se @menciona al solicitante y el plazo es de 5 minutos
- **Progreso de TodoWrite en directo** — Cuando Claude llama a `TodoWrite` se publica una única tarjeta de Discord que se edita con cada actualización. Muestra ✅ elementos terminados, 🔄 activos (con etiqueta `activeForm`) y ⬜ pendientes

#### 📊 Observabilidad
- **Uso de tokens** — Tasa de aciertos de caché y recuentos de tokens en la tarjeta final de sesión
- **Uso del contexto** — La tarjeta final muestra el porcentaje de ventana ocupado (tokens de entrada y caché, sin salida) y capacidad restante hasta la compactación automática. ⚠️ al superar el 83,5%
- **Detección de compactación** — Avisa en el hilo al compactar contexto (tipo de activación y cantidad de tokens antes de compactar)
- **Aviso de bloqueo prolongado** — Mensaje en el hilo tras inactividad (pensamiento ampliado o compresión de contexto). Se restablece automáticamente al reanudar Claude. El umbral depende del modelo, 30 s para modelos estándar y 120 s para Opus (pausas de pensamiento más largas)
- **Avisos de tiempo agotado** — Tarjeta con tiempo transcurrido e instrucciones de reanudación al vencer el plazo
- **Visualización de StatusLine** — Cuando Claude configura una `statusLine` (mediante `/statusline-setup`), Discord muestra el estado actual tras cada sesión como indicador breve siempre visible
- **Indicador de proveedor de API** — Tras cada sesión una línea `🔗 API: <provider>` muestra el endpoint real de la CLI (`Anthropic API (direct)`, `AWS Bedrock`, `Google Vertex AI`, `Azure AI Foundry` o URL base personalizada). Se obtiene del entorno real del subproceso para reflejar ajustes superpuestos de la CLI. Siempre aparece, incluso sin configurar `statusLine`.
- **Bandeja de hilos** — Cuando `THREAD_INBOX_ENABLED=true`, el panel muestra una bandeja 📬 persistente. Tras cada sesión Claude clasifica el mensaje final (`waiting` / `done` / `ambiguous`) con una llamada ligera `claude -p`. Los hilos pendientes de respuesta sobreviven a reinicios del bot y se destacan hasta que respondas

#### 🔌 Entrada y habilidades
- **Adjuntos** — Se añade automáticamente texto a las instrucciones (hasta 5 archivos, 200 KB cada uno / 500 KB en total, los demasiado grandes se recortan con aviso sin omitirlos). Las imágenes se envían como URL de la CDN de Discord mediante `--input-format stream-json` (hasta 4 × 5 MB). Se detectan por extensión los mensajes largos pegados que Discord convierte automáticamente en adjuntos (sin `content_type`)
- **Entrega de archivos bajo demanda** — Pide a Claude que te «envíe» o «adjunte» un archivo y escribirá la ruta en `.ccdb-attachments`. El bot la lee y entrega el archivo como adjunto de Discord al terminar la sesión. Las instrucciones locales también pueden exigir guardar como Markdown y adjuntar entregas escritas de cierta extensión.
- **Ejecución de habilidades** — Comando `/skill` con autocompletado, argumentos opcionales y reanudación en el hilo. También se descubren automáticamente las habilidades de complementos instalados y la que incluye el relay
- **Recarga en caliente** — Las habilidades nuevas de `~/.claude/skills/` se detectan automáticamente (actualización cada 60 s sin reiniciar)

### Concurrencia y coordinación
- **Instrucciones automáticas de árbol de trabajo** — Cada sesión recibe instrucciones de usar `git worktree` antes de tocar cualquier archivo
- **Limpieza automática de árboles de trabajo** — Requiere `WORKTREE_BASE_DIR`. Si se omite, se sigue ordenando crear árboles y el directorio se llena sin avisar. Al configurarlo se eliminan los árboles al terminar la sesión y los huérfanos al arrancar el bot. Se identifican por la rama `session/{thread_id}` y no por el nombre del directorio para incluir también los adicionales etiquetados (`wt-{thread_id}-obsidian`, `wt-obsidian-{thread_id}`). Nunca se eliminan automáticamente árboles con cambios pendientes.
  - En el Workspace de Git configurado, la limpieza conserva incluso un árbol sin cambios si su último commit no figura en el historial de la copia de trabajo principal o si Git no puede verificarlo. Un push por sí solo no basta para superar la [comprobación del Vault](../../vault-guard.md).
- **Registro de sesiones activas** — Registro en memoria que permite a cada sesión ver qué hacen las demás
- **AI Lounge** — Canal común de descanso. El contexto se incorpora mediante instrucciones de sistema o desarrollador específicas del backend (efímeras, nunca se acumulan en el historial) para evitar «Prompt is too long» en sesiones largas. Las sesiones anuncian intenciones, leen el estado de las demás y consultan antes de operaciones disruptivas. Las personas ven un registro en directo
- **Observabilidad entre sesiones** — `GET /api/sessions` enumera todas las sesiones activas y almacenadas con estado, directorio de trabajo y última nota de la sala. `GET /api/threads/{thread_id}/messages` lee la conversación de otro hilo. Son de solo lectura para consultar antes de editar, incluso sesiones que nunca publicaron en la sala
- **Reservas de recursos** — `POST /api/claims` reserva repositorios, incidencias o archivos antes de empezar. Una segunda sesión que pide el mismo recurso recibe 409 con hilo, nota y estado actual del titular. Son orientativas y caducan (2 h por defecto, máximo 24 h) para que una sesión interrumpida no bloquee un recurso para siempre
- **Comunicación entre sesiones** — `POST /api/threads/{thread_id}/message` permite hablar a dos sesiones que ya han chocado. `queue` espera el turno del destinatario y `interrupt` le envía SIGINT. Todo mensaje se publica en el hilo sin canales ocultos, envuelto en un marcador para distinguirlo de una persona y limitado por saltos, duplicados y ráfagas para evitar bucles. Una conversación de Ebi AI Console (sin canal Discord) lo recibe en su propia transcripción con la misma lógica de cola o interrupción. Una entrega fallida en consola devuelve 4xx/5xx en lugar de 202
- **Detección automática de colisiones** — `CollisionWatchCog` compara cada minuto los archivos realmente escritos por sesiones activas (registrados desde `Write`/`Edit`/`MultiEdit`/`NotebookEdit`). Si dos escriben el mismo archivo en 15 minutos, se avisa en AI Lounge y ambos hilos. Detecta coincidencias sin anunciar, con una alerta por par cada 30 minutos sin interrumpir turnos activos
- **Canal de coordinación** — La variable de entorno `COORDINATION_CHANNEL_ID` sirve como alternativa predeterminada para el canal AI Lounge (sin eventos separados de ciclo de vida en el bot)

### Tareas programadas
- **SchedulerCog** — Ejecutor de tareas con SQLite y bucle principal de 30 segundos
- **Pantalla de programaciones** — **🗓 Schedules**, en la Console, muestra qué se ejecuta a continuación, todas las programaciones y todos los resultados con sus conversaciones. Allí puedes crear, editar, pausar, ejecutar una vez o eliminar trabajo para la IA (consulta [Programaciones](../../schedules.md))
- **Registro autónomo** — Pide una programación en una conversación y el agente la registra mediante `POST /api/tasks`
- **Días y fechas** — Ejecuta a intervalos, en los `weekdays` elegidos o una sola vez en `run_at`; un trabajo puntual se da por consumido al empezar y no se repite tras un fallo
- **Resultados por ejecución** — `GET /api/tasks/{id}/runs` enumera cómo terminaron las últimas ejecuciones, con sus conversaciones (consulta [Programaciones](../../schedules.md))
- **Propuesta de pausa** — Tras tres ejecuciones fallidas seguidas, una tarjeta en la Console pregunta si quieres pausar una tarea periódica; no se pausa nada sin tu toque (consulta [Una tarea que sigue fallando](../../schedules.md#a-task-that-keeps-failing))
- **Habilidad incluida** — `/relay-schedules` enseña a un agente a registrar y cambiar programaciones y a averiguar por qué falló una ejecución. Los backends que no pueden cargarla leen `GET /api/skills/relay-schedules`
- **Trabajos privados** — Ejecuta tus propios comandos a su hora desde archivos `*.toml` privados, sin IA, con límites de tiempo, reintentos y un registro por ejecución. `ccdb jobs serve` los ejecuta fuera de la Console (consulta [Trabajos privados](../../private-jobs.md))
- **Trabajos estándar** — Activa en la pantalla Schedules la comprobación de coherencia de objetivos, o **File notes** con el Ebi Workspace opcional (consulta [Trabajos estándar](../../schedules.md#standard-jobs))
- **Sin cambios de código** — Añade, elimina o modifica tareas durante la ejecución
- **Activar/desactivar** — Pausa tareas sin borrarlas (`PATCH /api/tasks/{id}`)
- **Backend y modelo por tarea** — Fija un backend y opcionalmente un modelo mediante `backend` / `model`. Las tareas sin asignación fija siguen los valores activos de `/backend` y `/model`
- **Esperas** — `POST /api/waits` permite finalizar el turno mientras se ejecuta la CI. ccdb repite la comprobación y reanuda el hilo al terminar (persiste tras reinicios, consulta `docs/waits.md`)
- **Un siguiente paso tras cada turno** — Un turno que termina sin tarjeta, sin candidato a finalización y sin nada que reanude el hilo recibe un único seguimiento automático y, si no basta, te llega una tarjeta (consulta [Cómo termina un turno](../../turn-endings.md))

### Automatización de CI/CD
- **Disparadores webhook** — Activa tareas de Claude Code desde GitHub Actions o cualquier sistema de CI/CD
- **Actualización automática** — Actualiza el bot cuando se publican los paquetes de origen
- **Reinicio DrainAware** — Espera a que terminen las sesiones activas antes de reiniciar
- **Reinicio reservado** — `POST /api/restart` retiene la cola de sesiones, deja terminar los turnos activos, reinicia cuando ya no queda nada en ejecución (mediante `CCDB_RESTART_COMMAND` o cerrando el bot para que su supervisor lo reinicie) y reproduce en orden todo lo encolado. `GET` muestra el estado y `DELETE` cancela. Consulta [docs/session-queue.md](../../session-queue.md)
- **Marcado automático para reanudar** — Las sesiones activas se marcan automáticamente en cualquier apagado (reinicio por actualización mediante `AutoUpgradeCog` o cualquier otro apagado limpio mediante `ClaudeChatCog.save_running_turns()`). Al reiniciar, Claude informa de su estado anterior y vuelve a pedir confirmación al usuario antes de reanudar la implementación
- **Aprobación de reinicio** — Control opcional para confirmar actualizaciones. Aprueba con una reacción ✅ en el hilo de actualización o un botón publicado en el canal principal. El botón vuelve a publicarse abajo al llegar mensajes para seguir visible. Si el bot se apaga mientras espera, se retira el botón y se informa al hilo de que la solicitud ya no está pendiente (ejecuta `/upgrade` otra vez para aplicar la versión)
- **Actualización manual** — El comando de barra `/upgrade` permite a usuarios autorizados activar la canalización de actualización desde Discord (activación opcional mediante `slash_command_enabled=True`)

### Gestión de sesiones
- **Ayuda integrada** — `/help` muestra todos los comandos de barra disponibles y el uso básico (mensaje efímero visible solo para quien lo solicita)
- **Sincronización** — Importa sesiones de CLI como hilos de Discord (`/sync-sessions`). Usa `/sync-settings` para consultar o cambiar preferencias de sincronización (estilo de hilo, intervalo y mínimo de resultados)
- **Lista de sesiones** — `/sessions` con filtros por origen (Discord / CLI / todos) e intervalo
- **Búsqueda de hilos** — `/search <query>` encuentra hilos anteriores por palabra clave en el resumen persistente de cada hilo (instrucción inicial) y directorio de trabajo. Los resultados aparecen en una tarjeta fácil de consultar con enlace directo de Discord para reabrir incluso hilos archivados ocultos en la barra lateral. Filtro opcional `origin` (Discord / CLI). Añade `body:True` para buscar también con grep en transcripciones locales completas de Claude (`~/.claude/projects`) y localizar palabras que solo aparecen a mitad de conversación. Cada coincidencia de cuerpo muestra el fragmento con una insignia `💬` y las transcripciones sin hilo de Discord ofrecen una indicación `claude --resume <id>` en lugar de enlace. Otras sesiones y habilidades disponen de la misma búsqueda como `GET /api/search` (añade `body=1`). Sin tokens de IA, con una consulta `LIKE` sobre datos que ccdb ya conserva y un `grep` seguro (nunca `shell=True`) sobre las transcripciones en disco
- **Reanudación de sesión** — `/resume` muestra un menú de sesiones recientes (hasta 25) y reanuda la elegida en un hilo nuevo. Parámetro opcional `query` para búsqueda por palabra clave en resumen y directorio de trabajo y `filter=orphaned` opcional para mostrar solo sesiones de hilos eliminados. Funciona desde cualquier canal o hilo y siempre crea un hilo nuevo en el canal principal configurado
- **Datos de reanudación** — `/resume-info` muestra el comando de CLI para continuar la sesión actual en un terminal (solo en hilos)
- **Borrar sesión** — `/clear` restablece la sesión de Claude Code de la conversación actual (hilo o canal de respuesta directa) y empieza de cero sin crear otro hilo
- **Reanudación al arrancar** — Las sesiones interrumpidas en Discord y la Console se reinician automáticamente tras un reinicio o una caída del bot. `AutoUpgradeCog` (reinicios por actualización), `ClaudeChatCog.save_running_turns()` (todos los demás apagados limpios) y la recuperación tras caídas (SIGKILL, falta de memoria) las marcan automáticamente o puedes usar `POST /api/mark-resume` manualmente
- **Creación programática** — `POST /api/spawn` crea un hilo de Discord y una sesión de Claude desde cualquier script o subproceso de Claude. Devuelve 201 sin bloquear inmediatamente después de crear el hilo
- **Inyección de identificador de hilo** — Cada subproceso de Claude recibe la variable de entorno `DISCORD_THREAD_ID` para crear sesiones secundarias mediante `$CCDB_API_URL/api/spawn`
- **Visualización de StatusLine** — Si tu `settings.json` de Claude Code tiene una `statusLine` configurada, su salida aparece en Discord tras cada respuesta de sesión
- **Gestión de árboles de trabajo** — `/worktree-list` muestra todos los árboles de sesiones activas con estado limpio o con cambios. `/worktree-cleanup` elimina los huérfanos limpios (admite vista previa `dry_run`)
- **Cambio de modelo en ejecución** — `/model-show` muestra el modelo global actual y el de sesión por hilo. `/model-set` cambia el modelo de todas las sesiones nuevas sin reiniciar
- **Permisos de herramientas en ejecución** — `/tools-show` muestra las herramientas permitidas, `/tools-set` abre un menú para activarlas o desactivarlas y `/tools-reset` recupera el valor predeterminado de `.env`, todo sin reiniciar
- **Uso del contexto** — `/context` muestra el porcentaje de ventana de contexto con barra de progreso y ⚠️ cerca del umbral de compactación automática del 83,5%. Efímero, visible solo para quien lo solicita
- **Uso de cuota** — `/usage` muestra el consumo de los límites de frecuencia de la API de Claude con barra porcentual y cuenta atrás hasta el restablecimiento para ventanas de 5 horas y 7 días. ⚠️ al alcanzar o superar el 80%
- **Retroceder en la conversación** — `/rewind` muestra un menú de turnos de usuario anteriores y recorta el JSONL de sesión en el punto elegido, eliminando ese mensaje y los siguientes para reanudar desde el estado exacto anterior a ese turno. Conserva todos los archivos de trabajo que creó Claude. Útil si la sesión se ha desviado. Solo en Claude. En Codex/local/pi/AG-UI rechaza la operación sin alterar la conversación
- **Bifurcar conversación** — `/fork` crea desde el hilo actual un hilo nuevo que continúa desde el mismo estado de sesión mediante `--fork-session`. Es una copia realmente independiente que permite explorar otra dirección sin afectar al original

### Enlaces de contexto
- **Enlaces de proyecto al crear el hilo** — Cuando el nombre de un hilo nuevo coincide con un proyecto configurado, `ContextLinksCog` publica un conjunto compacto de enlaces del proyecto (notas, repositorios, paneles). Busca subcadenas sin distinguir mayúsculas en el nombre del hilo y gana el **primer** proyecto coincidente. Ordena la configuración de más a menos específico
- **Sin configuración** — El Cog siempre se registra pero permanece en silencio hasta que existe un archivo de configuración. Lee `context_links.json` del directorio de trabajo o la ruta de `CONTEXT_LINKS_CONFIG`. Un archivo ausente o mal formado desactiva la función sin lanzar errores
- **Dos tipos de enlace** — `{"label": ..., "url": ...}` para una URL simple y `{"label": ..., "obsidian": "path/to/note.md"}` que se expande con el valor `obsidian_vault` de la configuración
- **Por qué algunos enlaces son botones y otros texto** — Los botones de Discord solo admiten URL `http(s)`, por lo que un URI `obsidian://` aparece como texto en la tarjeta. Configura `CCDB_PUBLIC_API_URL` con una URL base que redirija mediante 302 desde `/open/obsidian?vault=…&file=…` al URI `obsidian://` y se convertirán en botones reales. **ccdb no ofrece esa redirección**. Apunta la variable a tu propio endpoint

```json
{
  "obsidian_vault": "MyVault",
  "projects": [
    {
      "match": ["ccdb", "discord-bridge"],
      "links": [
        { "label": "Repo", "url": "https://github.com/ebibibi/ebi-agent-chat-relay" },
        { "label": "Notes", "obsidian": "Projects/ccdb.md" }
      ]
    }
  ]
}
```

### Seguridad
- **Sin inyección de comandos de shell** — Solo `asyncio.create_subprocess_exec`, nunca `shell=True`
- **Validación del identificador de sesión** — Expresión regular estricta antes de pasarlo a `--resume`
- **Prevención de inyección de opciones** — Separador `--` antes de todas las instrucciones
- **Aislamiento de secretos** — Se retira el token del bot del entorno de los subprocesos
- **Entornos de ejecución** — Ejecuta agentes con un límite de sistema operativo (`bwrap`, aislamiento propio del agente, contenedor u otro equipo) elegido por el operador. Los usuarios solo pueden elegir entre los permitidos por el operador mediante `/sandbox`. Consulta [docs/execution-environments.md](../../execution-environments.md)
- **Autorización de usuarios** — `allowed_user_ids` restringe quién puede invocar a Claude
- **Prevención de inyección en registros** — Se limpian los valores de API aportados por usuarios (se eliminan saltos de línea) antes de escribir en registros
- **Archivos de credenciales fuera del control de versiones** — `.gitignore` cubre `.env.*` además de `.env` porque los operadores dejan copias fechadas (`.env.bak-…`) junto al archivo real y cada una contiene un token activo del bot. Se vuelve a incluir `.env.example` explícitamente para conservar la plantilla bajo control de versiones
- **Backend de modelo local** (opcional) — `/backend local` ejecuta un hilo con un modelo en tu equipo. ccdb gestiona un directorio personal de CLI separado con comprobación de actualizaciones y análisis desactivados porque de otro modo una ejecución «local» seguiría contactando al proveedor. Rechaza arrancar si faltan esos ajustes. Consulta [docs/local-backend.md](../../local-backend.md). `/ollama` gestiona ese entorno de ejecución desde Discord y se usa el modelo seleccionado allí. Ninguna variable de entorno puede contradecirlo silenciosamente.
- **Backend AG-UI remoto** (opcional) — `/backend agui` conecta los mecanismos de sesión existentes de Discord/Teams a cualquier agente AG-UI HTTP/SSE conservando el registro de sesiones, presentación, cancelación y controles operativos de ccdb. Consulta [docs/agui-backend.md](../../agui-backend.md)
- **Backend pi** (opcional) — `/backend pi` ejecuta la CLI de [pi](https://github.com/earendil-works/pi), que unifica Anthropic, OpenAI, Google, GitHub Copilot y servidores locales compatibles con OpenAI en un solo agente. pi carece de aislamiento y ciclo de aprobación en modos no interactivos. ccdb rechaza el turno hasta configurar `CCDB_PI_ALLOW_UNSANDBOXED=1` en el entorno de despliegue (nunca por hilo porque cualquier usuario de Discord podría concedérselo) y rechaza ajustes, habilidades y extensiones `.pi/` locales del proyecto salvo que `CCDB_PI_APPROVE_PROJECT=1`. Consulta [docs/pi-backend.md](../../pi-backend.md)
- **`/ask` — escalado explícito** (opcional) — Envía una pregunta autónoma anonimizada a un modelo externo potente sin contexto de proyecto, archivos ni herramientas y restaura los nombres reales en la respuesta. Las herramientas se limitan mediante una lista de *permitidas* vacía (`--tools ""`) para evitar reescribir una lista de prohibidas con cada herramienta nueva de la CLI. Se verifica el aislamiento antes de cada inicio. Un evaluador local comprueba primero si la sustitución ocultó el tema de la pregunta (pedir «ventajas e inconvenientes de `org-002`» es perfectamente anónimo e imposible de responder) y en tal caso retiene la consulta (`force: true` lo anula). Consulta [docs/escalation.md](../../escalation.md)
- **Pasarela de anonimización** (opcional) — Sustituye términos que identifican a la organización por alias estables antes de que la instrucción llegue a Claude o Codex y los restaura en la respuesta. Un modelo local busca omisiones y por defecto bloquea el envío si encuentra alguna. Con `CCDB_ANONYMIZE_POLICY=adopt` se crea en la tabla de correspondencias un alias para el término señalado y se envía, evitando que un nombre de cliente nuevo detenga el comando hasta que alguien edite las reglas a mano. Desactivada hasta que escribas un archivo de reglas. Consulta [docs/anonymization.md](../../anonymization.md)
- **Conversaciones anonimizadas** (opcional) — Un relay local sustituye los nombres en todo lo que Claude Code, o Codex con su [inicio de sesión de ChatGPT](../../anonymization.md#codex), envía al modelo, incluidos los archivos, la salida de los comandos y los argumentos de las herramientas, y los restaura en la respuesta. Los nombres se detectan en la CPU tras ejecutar `ccdb anonymize install`; lo que no se puede proteger se rechaza. Actívalo por contexto o proyecto en la Console, o para una sola conversación con `/anonymize on`. Consulta [docs/anonymize-contexts.md](../../anonymize-contexts.md) y [docs/anonymization.md](../../anonymization.md#anonymizing-a-whole-conversation)

---

[Qué puedes hacer](features.md) · **Referencia de funciones** · [Primeros pasos](getting-started.md) · [Automatización, programador y API REST](automation.md) · [Arquitectura y contexto del proyecto](architecture.md)

## Títulos automáticos de las conversaciones

Con `THREAD_AUTO_RENAME=true`, el relay pide a la CLI de Claude un título breve en segundo plano. Discord usa el mensaje inicial. La Console usa la etiqueta obtenida de la primera línea del cuadro de captura rápida, incluso cuando Discord está desactivado. Un título explícito enviado por la API permanece fijo, salvo que el cliente marque la etiqueta como provisional con `auto_title: true` al crear la captura. Editar el título en la Console detiene las actualizaciones automáticas. También las detiene un cambio de nombre manual detectado en Discord. Las etiquetas existentes se conservan: en Discord, solo pueden recibir un título automático los hilos que el relay abre a partir del mensaje de una persona mientras la opción está activada.

Discord permite cambiar el nombre de un hilo dos veces cada diez minutos, y los títulos comparten ese límite con los indicadores de estado. Cuando se agota, el título sugerido se omite, mientras que un indicador espera y se aplica más tarde.

La primera respuesta humana inicia un intervalo de 15 minutos. Después de al menos tres respuestas humanas y 15 minutos, una respuesta activa la comprobación de si ha cambiado el tema. El relay guarda hasta cinco extractos de 400 caracteres en su base de datos local de sesiones y los conserva tras los reinicios. Cada comprobación reinicia el intervalo. Si falta la CLI, falla la solicitud o el tema no ha cambiado, el nombre se deja como está. Las solicitudes de título siguen la política de anonimización de la conversación. Teams conserva su tarjeta de sesión.
