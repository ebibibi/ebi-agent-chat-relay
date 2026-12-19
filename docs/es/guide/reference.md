# Referencia de funciones

[Volver al inicio](../README.md)

## Características

### Chat Interactivo

#### 🔗 Conceptos Básicos de Sesión
- **Modo solo chat** — Cuando `CHAT_ONLY_CHANNEL_IDS` incluye un canal, solo se muestran las respuestas de texto de Claude; se ocultan los embeds de herramientas, los bloques de pensamiento, los embeds de inicio/fin de sesión y las listas de tareas. Las solicitudes de permisos y `AskUserQuestion` siempre se muestran. Ideal para canales públicos donde observan usuarios no técnicos.
- **Hilo = Sesión** — Mapeo 1:1 entre un hilo de Discord y una sesión de Claude Code
- **Seguimiento de objetivos** — `/goal <condición>` establece una condición de finalización; Claude sigue trabajando hasta cumplirla. Omite la condición para consultar el estado; pasa `clear` para cancelar
- **Persistencia de sesión** — Reanuda conversaciones entre mensajes mediante `--resume`
- **Recuperación automática de reanudación de Codex** — Si una sesión de Codex reanudada pierde repetidamente su WebSocket antes de producir salida, ccdb inicia una sesión de reemplazo con una transcripción acotada y solo de texto de la conversación previa; se excluyen las cargas útiles de imágenes y herramientas
- **Sesiones concurrentes** — Múltiples sesiones en paralelo con límite configurable
- **Detener sin borrar** — `/stop` detiene una sesión preservándola para reanudarla
- **Interrupción de sesión** — Enviar un mensaje nuevo a un hilo activo envía SIGINT a la sesión en ejecución y comienza de cero con la nueva instrucción; no se necesita `/stop` manual
- **Auto-renombrado de hilos** — Con `THREAD_AUTO_RENAME=true`, cada hilo nuevo se renombra automáticamente con un título generado por Claude a partir del primer mensaje (tarea en segundo plano, nunca retrasa el inicio de la sesión). El título se mantiene al día: cuando el trabajo cambia claramente de tema, el hilo se vuelve a titular (como máximo una vez cada 15 minutos, y solo en hilos creados por ccdb)

#### 📡 Retroalimentación en Tiempo Real
- **Estado en tiempo real** — Reacciones emoji: 🧠 pensando, 🛠️ leyendo archivos, 💻 editando, 🌐 búsqueda web
- **Texto en streaming** — El texto intermedio del asistente aparece mientras Claude trabaja
- **Embeds de resultados de herramientas** — Resultados de llamadas a herramientas en vivo con el tiempo transcurrido mostrado de inmediato (0s) y aumentando cada 5s; las salidas de una sola línea se muestran en línea, las de múltiples líneas se colapsan tras un botón de expandir
- **Pensamiento extendido** — El razonamiento se muestra como embeds etiquetados con spoiler (haz clic para revelar)
- **Panel de hilos** — Embed fijado en vivo que muestra qué hilos están activos vs. esperando; se @menciona al propietario cuando se necesita entrada

#### 🤝 Human-in-the-Loop
- **Preguntas interactivas** — `AskUserQuestion` se renderiza como botones o menú de selección de Discord; la sesión se reanuda con tu respuesta; los botones sobreviven a los reinicios del bot; se @menciona al solicitante cuando se necesita entrada
- **Modo Plan** — Cuando Claude llama a `ExitPlanMode`, un embed de Discord muestra el plan completo con botones Aprobar/Cancelar; Claude continúa solo tras la aprobación; se @menciona al solicitante en el prompt; auto-cancelación a los 5 minutos de timeout
- **Solicitudes de permisos de herramientas** — Cuando Claude necesita permiso para ejecutar una herramienta, Discord muestra botones Permitir/Denegar con el nombre de la herramienta y la entrada; se @menciona al solicitante; auto-rechazo después de 2 minutos
- **MCP Elicitation** — Los servidores MCP pueden solicitar entrada del usuario a través de Discord (modo formulario: hasta 5 campos de Modal a partir de un JSON schema; modo url: botón de URL + confirmación Done); se @menciona al solicitante; timeout de 5 minutos
- **Progreso TodoWrite en vivo** — Cuando Claude llama a `TodoWrite`, se publica un único embed de Discord y se edita en su lugar en cada actualización; muestra ✅ completadas, 🔄 activas (con etiqueta `activeForm`), ⬜ pendientes

#### 📊 Observabilidad
- **Uso de tokens** — Tasa de aciertos en caché y conteo de tokens mostrados en el embed de sesión completada
- **Uso de contexto** — Porcentaje de la ventana de contexto (tokens de entrada + caché, excluyendo salida) y capacidad restante hasta el auto-compact, mostrados en el embed de sesión completada; advertencia ⚠️ por encima del 83.5%
- **Detección de compact** — Notifica en el hilo cuando ocurre una compactación de contexto (tipo de disparador + conteo de tokens antes del compact)
- **Notificación de bloqueo prolongado** — Mensaje en el hilo tras un periodo sin actividad (pensamiento extendido o compresión de contexto); se reinicia automáticamente cuando Claude retoma. Los umbrales son conscientes del modelo: 30 s para modelos estándar, 120 s para Opus (que tiene pausas de pensamiento más largas)
- **Notificaciones de timeout** — Embed con el tiempo transcurrido y guía de reanudación en caso de timeout
- **Visualización de StatusLine** — Cuando Claude configura un `statusLine` (vía `/statusline-setup`), el estado actual se muestra en Discord después de cada sesión como un indicador conciso y siempre visible
- **Indicador de proveedor de API** — Después de cada sesión, una línea `🔗 API: <provider>` muestra qué endpoint está usando realmente el CLI (`Anthropic API (direct)`, `AWS Bedrock`, `Google Vertex AI`, `Azure AI Foundry`, o una URL base personalizada), derivado del entorno real del subproceso para que las superposiciones de env del CLI queden reflejadas. Siempre se muestra — incluso sin un `statusLine` configurado.
- **Bandeja de entrada de hilos** — Con `THREAD_INBOX_ENABLED=true`, el panel muestra una sección persistente 📬 de bandeja de entrada: después de que termina cada sesión, Claude clasifica el mensaje final (`waiting` / `done` / `ambiguous`) mediante una llamada ligera a `claude -p`; los hilos que esperan tu respuesta sobreviven a los reinicios del bot y se resaltan hasta que respondes

#### 🔌 Entrada y Habilidades
- **Soporte de archivos adjuntos** — Los archivos de texto se añaden automáticamente al prompt (hasta 5 archivos, 200 KB c/u / 500 KB en total; los archivos demasiado grandes se truncan con un aviso en lugar de omitirse); las imágenes se envían como URLs del CDN de Discord vía `--input-format stream-json` (hasta 4 × 5 MB); los mensajes pegados largos que Discord convierte automáticamente en archivos adjuntos (sin `content_type`) se gestionan mediante detección basada en la extensión
- **Entrega de archivos bajo demanda** — Pídele a Claude que te "envíe" o "adjunte" un archivo y escribirá la ruta en `.ccdb-attachments`; el bot la lee y entrega el archivo como adjunto de Discord cuando la sesión termina. Las instrucciones locales también pueden exigir que los entregables escritos sustanciales se guarden como Markdown y se adjunten.
- **Ejecución de habilidades** — Comando `/skill` con autocompletado, argumentos opcionales, reanudación en el hilo; las habilidades de los plugins instalados también se descubren automáticamente
- **Recarga en caliente** — Las nuevas habilidades añadidas a `~/.claude/skills/` se detectan automáticamente (actualización cada 60s, sin reiniciar)

### Concurrencia y Coordinación
- **Instrucciones de worktree auto-inyectadas** — A cada sesión se le indica usar `git worktree` antes de tocar cualquier archivo
- **Limpieza automática de worktree** — Los worktrees de sesión (`wt-{thread_id}`) se eliminan automáticamente al final de la sesión y al arrancar el bot; los worktrees sucios nunca se eliminan automáticamente (invariante de seguridad)
- **Registro de sesiones activas** — Registro en memoria; cada sesión ve lo que hacen las demás
- **AI Lounge** — Canal compartido de "sala de descanso"; el contexto se inyecta como instrucciones de sistema/desarrollador específicas del backend (efímeras, nunca se acumulan en el historial) para que las sesiones largas nunca choquen con "Prompt is too long"; las sesiones publican intenciones, leen el estado de las demás y verifican antes de operaciones disruptivas; los humanos lo ven como un feed de actividad en vivo
- **Observabilidad entre sesiones** — `GET /api/sessions` lista cada sesión (activa y almacenada) con su estado, directorio de trabajo y última nota del lounge; `GET /api/threads/{thread_id}/messages` lee la conversación de otro hilo. De solo lectura, para que una sesión pueda mirar antes de editar — incluso a sesiones que nunca publicaron en el lounge
- **Reclamaciones de recursos** — `POST /api/claims` reserva un repositorio, issue o archivo antes de empezar el trabajo; una segunda sesión que pida el mismo recurso recibe 409 con el hilo, la nota y el estado en vivo del titular. Consultivas y acotadas por TTL (por defecto 2 h, máximo 24 h), para que una sesión muerta no pueda inmovilizar un recurso para siempre
- **Retransmisión de sesión a sesión** — `POST /api/threads/{thread_id}/message` permite que una sesión hable con otra cuando ya han colisionado; `queue` espera el turno del receptor, `interrupt` le envía SIGINT. Cada retransmisión se publica en el hilo (nunca un canal encubierto), envuelta en un marcador para que no se confunda con el humano, y acotada por límites de saltos/enfriamiento/tasa para que dos sesiones no puedan entrar en bucle
- **Detección automática de colisiones** — `CollisionWatchCog` compara los archivos que las sesiones activas realmente escribieron (registrados de `Write`/`Edit`/`MultiEdit`/`NotebookEdit`) una vez por minuto; dos sesiones que escriben el mismo archivo dentro de 15 minutos se anuncian en el AI Lounge y en ambos hilos. Atrapa los solapamientos que nadie anunció; una alerta por par cada 30 minutos, y nunca interrumpe un turno en ejecución
- **Canal de coordinación** — La variable de entorno `COORDINATION_CHANNEL_ID` se usa como fallback predeterminado para el canal del AI Lounge (sin eventos de ciclo de vida separados del lado del bot)

### Tareas Programadas
- **SchedulerCog** — Ejecutor de tareas periódicas respaldado por SQLite con un ciclo maestro de 30 segundos
- **Auto-registro** — Claude registra tareas vía `POST /api/tasks` durante una sesión de chat
- **Sin cambios de código** — Añade, elimina o modifica tareas en tiempo de ejecución
- **Activar/desactivar** — Pausa tareas sin eliminarlas (`PATCH /api/tasks/{id}`)

### Automatización CI/CD
- **Disparadores de webhook** — Dispara tareas de Claude Code desde GitHub Actions o cualquier sistema CI/CD
- **Auto-actualización** — Actualiza el bot automáticamente cuando se publican paquetes upstream
- **Reinicio DrainAware** — Espera a que las sesiones activas terminen antes de reiniciar
- **Marcado automático de reanudación** — Las sesiones activas se marcan automáticamente para reanudar en cualquier apagado (reinicio por actualización vía `AutoUpgradeCog`, o cualquier otro apagado vía `ClaudeChatCog.cog_unload()`); al reiniciar, Claude informa su estado previo y vuelve a confirmar con el usuario antes de reanudar cualquier trabajo de implementación
- **Aprobación de reinicio** — Puerta opcional para confirmar actualizaciones; aprueba con una reacción ✅ en el hilo de actualización o mediante un botón publicado en el canal padre; el botón se vuelve a publicar al final a medida que llegan nuevos mensajes para que permanezca visible
- **Disparador manual de actualización** — El comando slash `/upgrade` permite a los usuarios autorizados disparar el pipeline de actualización directamente desde Discord (opt-in mediante `slash_command_enabled=True`)

### Gestión de Sesiones
- **Ayuda integrada** — `/help` muestra todos los comandos slash disponibles y el uso básico (efímero, solo visible para quien lo invoca)
- **Sincronización de sesiones** — Importa sesiones CLI como hilos de Discord (`/sync-sessions`); `/sync-settings` para ver o cambiar las preferencias de sincronización (estilo de hilo, ventana de tiempo, resultados mínimos)
- **Lista de sesiones** — `/sessions` con filtrado por origen (Discord / CLI / todos) y ventana de tiempo
- **Reanudar sesión** — `/resume` muestra un menú de selección de sesiones recientes (hasta 25) y reanuda la seleccionada en un nuevo hilo; parámetro opcional `query` para búsqueda por palabra clave (coincide con el resumen y el directorio de trabajo); filtro opcional `filter=orphaned` para mostrar solo sesiones de hilos eliminados; funciona desde cualquier canal o hilo — siempre crea un nuevo hilo en el canal principal configurado
- **Info de reanudación** — `/resume-info` muestra el comando CLI para continuar la sesión actual en una terminal (solo dentro del hilo)
- **Borrar sesión** — `/clear` reinicia la sesión de Claude Code del hilo actual, empezando de cero sin crear un nuevo hilo
- **Reanudación al inicio** — Las sesiones interrumpidas se reinician automáticamente tras cualquier reinicio del bot; `AutoUpgradeCog` (reinicios por actualización) y `ClaudeChatCog.cog_unload()` (todos los demás apagados) las marcan automáticamente, o usa `POST /api/mark-resume` manualmente
- **Generación programática** — `POST /api/spawn` crea un nuevo hilo de Discord + sesión de Claude desde cualquier script o subproceso de Claude; devuelve un 201 no bloqueante inmediatamente después de crear el hilo
- **Inyección de ID de hilo** — La variable de entorno `DISCORD_THREAD_ID` se pasa a cada subproceso de Claude, permitiendo que las sesiones generen sesiones hijas vía `$CCDB_API_URL/api/spawn`
- **Visualización de StatusLine** — Si tu `settings.json` de Claude Code tiene un `statusLine` configurado, su salida se muestra en Discord después de cada respuesta de sesión
- **Gestión de worktree** — `/worktree-list` muestra todos los worktrees de sesión activos con estado limpio/sucio; `/worktree-cleanup` elimina los worktrees limpios huérfanos (soporta la vista previa `dry_run`)
- **Cambio de modelo en tiempo de ejecución** — `/model-show` muestra el modelo global actual y el modelo de sesión por hilo; `/model-set` cambia el modelo para todas las nuevas sesiones sin reiniciar
- **Permisos de herramientas en tiempo de ejecución** — `/tools-show` muestra las herramientas permitidas actuales; `/tools-set` abre un menú de selección para activar/desactivar herramientas; `/tools-reset` revierte al valor por defecto de `.env` — todo sin reiniciar
- **Uso de contexto** — `/context` muestra el porcentaje de la ventana de contexto con una barra de progreso visual; advertencia ⚠️ al acercarse al umbral de auto-compact del 83.5%; efímero (solo visible para quien lo invoca)
- **Uso de límite de tasa** — `/usage` muestra la utilización del límite de tasa de la API de Claude con barra de porcentaje y cuenta regresiva de tiempo hasta el reinicio para las ventanas de 5 horas y 7 días; señal ⚠️ cuando la utilización ≥ 80%
- **Rebobinado de conversación** — `/rewind` muestra un menú de selección de turnos de usuario anteriores y trunca el JSONL de la sesión en el punto elegido, eliminando ese mensaje y todo lo posterior para que la sesión se reanude desde el estado exacto anterior a ese turno; conserva todos los archivos de trabajo que Claude creó; útil cuando una sesión se ha desviado
- **Bifurcación de conversación** — `/fork` ramifica el hilo actual en un nuevo hilo que continúa desde el mismo estado de sesión vía `--fork-session`, creando una copia de sesión verdaderamente independiente; te permite explorar una dirección diferente sin afectar la original

### Seguridad
- **Sin inyección de shell** — Solo `asyncio.create_subprocess_exec`, nunca `shell=True`
- **Validación de ID de sesión** — Regex estricta antes de pasar a `--resume`
- **Prevención de inyección de flags** — Separador `--` antes de todos los prompts
- **Aislamiento de secretos** — El token del bot se elimina del entorno del subproceso
- **Autorización de usuarios** — `allowed_user_ids` restringe quién puede invocar a Claude
- **Prevención de inyección en logs** — Los valores de API proporcionados por el usuario se sanean (se eliminan los saltos de línea) antes de escribir en los logs
