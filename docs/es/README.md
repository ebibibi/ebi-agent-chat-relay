# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Un solo panel para todos tus agentes de programación.** Ejecuta Claude Code, OpenAI Codex, modelos locales, pi y agentes AG-UI en paralelo y habla con ellos donde quieras, desde una consola web dedicada en tu ordenador o móvil (con inicio de sesión mediante Entra ID), Discord o Microsoft Teams. Deja la coordinación a un modelo potente, encarga el trabajo rutinario a otros más económicos e intervén solo cuando realmente te toque decidir.

**[English](../../README.md)** | **[日本語](../ja/README.md)** | **[简体中文](../zh-CN/README.md)** | **[한국어](../ko/README.md)** | **[Português](../pt-BR/README.md)** | **[Français](../fr/README.md)**

![Ebi AI Console con un agente coordinador en Claude Opus que dirige agentes secundarios en Codex y un modelo local](../images/readme/console-family.png)

<sub>Todas las capturas de este README usan datos ficticios de ejemplo. Puedes regenerarlas con [`scripts/readme_screenshots.cjs`](../../scripts/readme_screenshots.cjs).</sub>

## Novedades de la [6.3](../releases/v6.3.0.md)

**Cada mañana le pides lo mismo a la IA. Deja que empiece sin ti.** **🗓 Schedules** muestra en una sola pantalla qué se ejecuta a continuación, qué ha fallado y todos los resultados, cada uno a un toque de su conversación.

![La pantalla Schedules: un fallo por revisar, lo que se ejecuta a continuación, las programaciones y sus resultados](../images/schedules/schedules.png)

- **Empieza con una plantilla o simplemente pídelo.** Di «cada día laborable a las 9, resume las incidencias nuevas» en una conversación, o convierte en programación una que haya ido bien. Los agentes saben cómo hacerlo porque la habilidad está incluida.
- **Cada día, los días que elijas, cada pocas horas o una sola vez.** Edítala, páusala, ejecútala una vez ahora o elimínala allí mismo.
- **Los fallos no quedan ocultos.** El menú cuenta los que nadie ha revisado.
- **También tus propios comandos.** Ejecuta un script a su hora, con límite de tiempo, reintentos y registro, sin IA. [Trabajos privados](../private-jobs.md).
- **Trabajos estándar.** Activa la comprobación de objetivos, o **File notes** si tienes el [Ebi Workspace](../console.md#optional-ebi-workspace) 2.5 opcional.
- **No necesitas un servidor para empezar.** Las programaciones se ejecutan mientras tu ordenador está activo, y el trabajo perdido se ejecuta una vez más tarde. Para que sea puntual todos los días, [mantén un ordenador encendido](../always-on.md). [Guía](../schedules.md).

## Novedades de la [6.2](../releases/v6.2.0.md)

**Las conversaciones anonimizadas ahora funcionan con Codex, con el inicio de sesión de ChatGPT que ya tienes.** Sin clave de API ni factura aparte. Los nombres que aparecen en los archivos, la salida de los comandos y los programas que escribe Codex se sustituyen en tu ordenador y se restauran en la respuesta. [Cómo funciona y sus límites](../anonymization.md#codex).

## Novedades de la [6.1](../releases/v6.1.0.md)

**Quieres usar el mejor modelo con los documentos de un cliente, pero su nombre no debe salir de tu ordenador.** Activa una sola vez la 🛡️ anonimización en un contexto. En todas sus conversaciones de Claude Code, los nombres se sustituyen en tu ordenador antes de enviar nada al modelo y se restauran en la respuesta.

![Una conversación con la anonimización activada: la cabecera lo indica y explica el motivo, y la Console muestra los nombres reales](../images/guide/en/anonymize-conversation.png)

- **Más que el mensaje.** También se cubren los archivos que lee el agente, la salida de los comandos y los argumentos de las herramientas. Tus archivos, tus comandos y la Console conservan los nombres reales.
- **En tu CPU.** Sin GPU ni ningún otro servicio. Instala el detector una sola vez con `ccdb anonymize install` (unos 3 GB).
- **On, Off o Inherit en cada contexto.** Ves el estado y el motivo antes de enviar. Si no puede funcionar, no se envía nada. [Guía](../anonymize-contexts.md).
- **Conoce los límites.** La detección puede pasar por alto algún nombre, así que añade al diccionario los que conozcas. En estas conversaciones no están disponibles las imágenes, los archivos PDF, la búsqueda web, los servidores MCP ni los demás backends. Codex funciona con su inicio de sesión de ChatGPT. [Qué no protege](../anonymization.md#what-it-does-not-protect-1).

## Novedades de la [6.0](../releases/v6.0.0.md)

**Hoy has terminado veinte hilos. ¿Cuántos te han acercado a lo que importa?** Con agentes es fácil hacer mucho, incluido trabajo que no lleva a ningún sitio que te importe. Usa [Objetivos](goals.md) para lo que quieres que sea realidad dentro de seis meses, en unos años o en tu vida, y comprueba si tus días avanzan hacia ello. Una tarea concreta no necesita un objetivo.

![Objetivos: la proporción de tus conversaciones que sirvieron a un objetivo en 7 y 30 días, y cada objetivo con su proyecto, hito y siguiente acción](../images/guide/en/goals-activity.png)

- **🧭 Objetivos sin plugins.** Guarda objetivos y cómo se ve cada uno cumplido, y elige **Plan with AI** o **💬 Talk to AI**. Las conversaciones iniciadas desde un objetivo quedan vinculadas a él. No se necesita ningún plugin ni programador externo. [Empieza solo con la consola](goals.md#empezar-solo-con-la-consola).
- **Mira qué objetivos te necesitan ahora.** Goals y el inicio de Secretary muestran hasta tres objetivos que se han detenido, han superado una fecha o tienen algún dato pendiente, cada uno con el motivo y un siguiente paso. Se detectan con reglas fijas, sin IA. [Cómo funciona](goals.md#ver-qué-te-necesita-ahora).
- **🧭 Dedica tiempo a tus objetivos.** Replantea los propios objetivos con la IA en una pantalla tranquila. Hace una pregunta cada vez y tiene instrucciones de no iniciar ningún otro trabajo. [Cómo funciona](goals.md#dedicar-tiempo-a-tus-objetivos).
- **Mira adónde ha ido tu atención.** Conecta una nota de objetivos, por ejemplo una del [Ebi Workspace](../console.md#optional-ebi-workspace) opcional, para clasificar las conversaciones bajo tus objetivos, ver las proporciones de 7 y 30 días y detectar los objetivos que no han recibido ninguna. **Review goals with AI** propone en qué centrarte o qué descartar esta semana. Tú decides.
- **⚙️ Trabajos estándar.** En **Schedules**, ejecuta la [comprobación de coherencia de objetivos](../routines.md) una vez o cada día. No hace llamadas a modelos. Los operadores pueden registrar trabajos de confianza, y tú puedes ejecutarlos, pausarlos y reintentarlos. [Guía](guide/automation.md#programaciones-integradas-en-la-console).
- **📣 Destinos sociales por red.** Elige un idioma o dos en una misma publicación y añade tus propias instrucciones para cada red. [Guía](guide/features.md#publicar-en-redes-sociales-desde-la-captura-rápida).
- **ℹ️ About this Console** muestra la versión en ejecución, las notas de la versión, la guía y el formulario de incidencias.
  Dentro, **⏱ Load times** muestra cuánto tarda en abrirse la consola y qué rutas de la API son lentas. [Guía](../console.md#how-long-the-console-takes).

¿Actualizas desde 5.x? Lee los [pasos de actualización y reversión](../releases/v6.0.0.md#upgrade-from-5x).

## Por qué se usa

| | |
|---|---|
| 🖥️ **Una interfaz gráfica para supervisar agentes** | Ebi AI Console muestra todos los hilos de los agentes en una sola pantalla, ordenados según *a quién le toca actuar*. Te indica qué hacer a continuación y te permite responder, adjuntar archivos, cambiar de modelo, pausar o detener el trabajo sin abrir un terminal. |
| 📱 **Varias interfaces** | Usa Discord, Microsoft Teams o la consola web dedicada, por separado o a la vez desde un único proceso. Lleva el relay al inquilino de Teams de tu equipo e inicia sesión en la consola con Entra ID, Google, cualquier proveedor OIDC o claves de acceso. |
| 🔀 **Varios entornos de agente** | Elige Claude Code, OpenAI Codex, un modelo local, la CLI de pi o cualquier agente AG-UI para cada conversación y cambia en mitad del hilo. La conversación se transfiere íntegra. |
| 💸 **Varios agentes con control de costes** | Un agente coordinador usa tu mejor modelo y delega en agentes secundarios con modelos más baratos o de tarifa plana. La clasificación usa tu modelo más barato. Aprovecha las suscripciones que ya pagas. |
| 🛡️ **Trabajo paralelo sin conflictos** | Cada sesión trabaja en su propio árbol de trabajo de Git, ve qué hacen las demás y reserva lo que va a tocar. Diez agentes en un repositorio sin sobrescribir el trabajo de nadie. |

---

<a id="whats-new-in-v5"></a>

## 🖥️ Ebi AI Console — supervisa agentes sin estar pendiente de los terminales

![Vista de enfoque con el siguiente paso elegido por la consola y el borrador de respuesta del agente](../images/readme/console-focus.png)

Ejecutar varios agentes es fácil. Lo difícil es seguirles la pista. La consola responde primero a una pregunta fundamental. **¿Qué hago ahora?**

- **Objetivos de Workspace** — Escribe la petición en el mismo campo que usas en Focus. Elige un objetivo para vincularle la tarea. Marca **AI starts right away** para iniciar el trabajo al enviar la petición o déjalo sin marcar para guardar la tarea como pendiente. Elige **Social destinations** en **⚙️ Settings**, en la barra lateral, o con el engranaje junto a **Post to social networks**. Para cada red, elige un idioma o dos en una misma publicación (como **English → Japanese**) y añade tus propias instrucciones con ✏️. La consola recuerda los ajustes en todos tus dispositivos. Marca la casilla para esta petición y confirma el texto original, el número de adjuntos, los destinos, los idiomas y las instrucciones. Al empezar a trabajar, el agente publica mediante sus integraciones existentes. Consulta los resultados en el hilo. En **Goals and outcomes**, responde a las tarjetas de decisión justo debajo de los criterios de éxito de cada objetivo. Selecciona **All** en el filtro de ejes para ver en **Unlinked decisions** las decisiones sobre trabajo sin objetivo. En **Goal tree**, elige **Reconcile all goals** en **AI review and next steps**. Confirma para actualizar el progreso y las tareas de todos los objetivos, incluso en una vista filtrada. Elige **Review goals with AI** y confirma para iniciar una conversación con tu cuota habitual de IA. El agente revisa el trabajo reciente, sugiere qué priorizar o aplazar y pide permiso antes de editar tu nota de objetivos. El tablero muestra el informe fechado y un enlace a la conversación. Al cambiar la nota de objetivos se oculta el informe anterior que abarcaba varios proyectos. Si activas las revisiones diarias, el tablero también muestra hasta tres informes diarios recientes. Despliega **Dates and focus** para ver hasta dos objetivos activos seleccionados según las fechas y el enfoque registrado, sin consultar a la IA. Abre un objetivo para ver sus criterios de finalización, plazo, hitos y tareas vinculadas de Workspace. Puedes abrir el hilo de una tarea, delegarla, marcarla como hecha o añadir otra. Los paneles mencionados en la nota aparecen como enlaces. Los desgloses de 7 y 30 días indican la proporción de hilos vinculados a objetivos. No miden el tiempo dedicado ni el avance hacia su cumplimiento.
- **Vista de enfoque** — Un modelo económico sin herramientas lee cada hilo con actividad nueva y rellena la prioridad, la fecha límite, el siguiente paso y si requiere una ubicación concreta (📍 oficina, casa). Tu siguiente paso queda fijado arriba. Los ajustes manuales siempre prevalecen.
- **Modos de enfoque** — 🎯 Muestra un hilo a pantalla completa o 🔁 recorre uno a uno todos los que te necesitan. Al enviar tu respuesta se abre el siguiente. La estimación del tiempo que te llevará cada elemento (⚡ rápido / ⏱ breve / 🧘 a fondo) te permite resolver solo los rápidos si tienes cinco minutos.
- **Ventana independiente** — 🪟 Mantén un hilo en su propia ventana (por ejemplo, en otro monitor) mientras la consola principal sigue adelante. Recibe actualizaciones y envía mensajes como la ventana principal.
- **Orden según a quién le toca actuar** — ❓ Esperando tu respuesta, 👀 para revisar, 📋 tarea tuya, ⚠️ fallo, en ejecución, inactivo, terminado. Los agentes comunican los resultados a través del relay y mantienen el tablero al día sin instrucciones adicionales. Un turno que termina sin un siguiente paso recibe un único seguimiento y, si no basta, te llega una tarjeta. Consulta [Cómo termina un turno](../turn-endings.md).
- **Responde con un toque** — Cuando un agente te necesita, envía una tarjeta de decisión con opciones que indican exactamente qué pasará, un valor que rellenar (fecha, número…), varias casillas o una respuesta libre, además de una nota de una línea. El toque constituye una respuesta completa y el agente continúa sin volver a preguntar. Responde al final de la conversación o en el panel de situación. Ambas vistas muestran tu nota mientras escribes. El relay acepta todas las tarjetas y corrige los errores de formato. Los agentes las envían con `ccdb-ask`. Consulta [docs/decision-cards.md](../decision-cards.md).
- **Actúa en la misma vista** — Responde con adjuntos, previsualiza imágenes, Markdown, HTML, CSV y registros, autocompleta comandos de barra y habilidades, ⏸ pausa, ■ detén y ▶ reanuda trabajos en curso.
- **Anticípate al coste** — La cabecera indica las cuotas de 5 horas y semanales de Claude y Codex. Cada hilo muestra cuánto ocupa su ventana de contexto (🧠 41%).
- **Anota el trabajo al instante** — Escribe una tarea y un agente empieza enseguida en una conversación gestionada por la consola, sin necesidad de una aplicación de chat.
- **Busca, comparte y termina en bloque** — Busca dentro de conversaciones, copia enlaces a hilos y termina varios hilos a la vez (al terminar el principal también se terminan sus secundarios), o revisa [uno por uno](../console.md#confirming-completion-candidates-one-by-one), a pantalla completa y con una tecla o un deslizamiento, los que los agentes dan por terminados. También puedes [dejar que la IA compruebe](../console.md#letting-the-ai-check-and-complete) los hilos detenidos y los candidatos: completa los que no tienen nada pendiente e indica qué falta en los demás.
- **[Páginas del tablero](../console-pages.md#board-pages-development-preview)** — Activa **🧪 Development preview → 🧩 Board pages** para ver cifras, árboles, texto y enlaces que los agentes o scripts publican en JSON mediante `PUT /api/pages/{slug}/board`.
- **[Vista Kanban](../console.md#kanban-layout-development-preview)** — Activa **🧪 Development preview → Kanban** para ver una lista de trabajo en columnas por estado, sección, proyecto u objetivo, y completar o posponer trabajos desde su tarjeta.
- **[Cabecera compacta para móvil](../console.md#compact-phone-header-development-preview)** — Activa **🧪 Development preview → 📱 Compact phone header** para que la lista ocupe más espacio en la pantalla del móvil.
- **[Apariencia Fluent 2](../console.md#fluent-2-appearance-development-preview)** — Activa **🧪 Development preview → Fluent 2 appearance** para probar una paleta oscura neutra con una selección más visible.
- **[Ask AI](../console.md#ask-ai-a-short-question-without-a-thread-development-preview)** — Activa **🧪 Development preview → Ask AI** y pulsa **Alt+Q** para hacer una pregunta breve sin iniciar un hilo.
- **[Diagramas de draw.io](../drawio.md)** — Conecta un editor de draw.io alojado por ti para editar archivos `.drawio` en la consola y pedir cambios a la IA del hilo (vista previa de desarrollo).

<img src="../images/readme/console-mobile.png" alt="La consola en un móvil" width="260" align="right">

**También en tu móvil.** Instala la consola en la pantalla de inicio. El diseño móvil mantiene el cuadro de redacción al alcance de la mano. Comprueba desde el tren cómo van los agentes, responde a la pregunta que los bloquea y deja que continúen.

**Segura de forma predeterminada.** La consola siempre exige autenticación. Incluye claves de acceso (WebAuthn) y admite opcionalmente inicio de sesión con Microsoft Entra ID, Google o cualquier proveedor OIDC, Cloudflare Access y una lista de correos autorizados. La API JSON bajo `/console/api` define el contrato. El cliente web incluido es uno de sus consumidores.

La consola es opcional y solo escucha si se configura `CCDB_CONSOLE_PORT`. También puede ser tu única interfaz, sin cuenta de Discord (consulta el [inicio rápido](#-inicio-rápido--la-consola-en-2-minutos)). La guía completa está en [docs/console.md](../console.md).

<br clear="right">

---

<a id="whats-new-in-v4"></a>

## 📱 Varias interfaces — habla con tus agentes donde ya trabajas

El lugar donde hablas y el agente que trabaja se eligen por separado. Cualquier interfaz funciona con cualquier agente. Un proceso del relay puede atender varias interfaces simultáneamente (`CCDB_FRONTENDS=discord,teams,console`) con las mismas sesiones, programador y API.

| Interfaz × backend | Claude Code | OpenAI Codex | Local (Ollama, etc.) | pi | AG-UI | Antigravity |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Ebi AI Console** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Discord** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Microsoft Teams** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Ebi AI Console** — La interfaz gráfica dedicada para ordenador y móvil que se muestra arriba. Puede ser tu única interfaz, sin cuenta de chat.
- **Discord** — Un hilo por sesión, reacciones con emojis de estado y comandos de barra. La forma más rápida de empezar en un servidor personal.
- **Microsoft Teams** — Incorpora agentes al inquilino de Microsoft 365 de tu organización. Un pequeño receptor público acepta las actividades de Bot Framework y el servidor privado de sesiones las recoge mediante conexiones exclusivamente salientes. Así, el equipo que ejecuta los agentes nunca abre puertos de entrada. [Guía de configuración](../teams-setup.md) · [modelo de seguridad](../teams-relay.md).
- **Inicio de sesión con Entra ID** — Además de claves de acceso, la consola admite Microsoft Entra ID (o Google, cualquier proveedor OpenID Connect o Cloudflare Access) con una lista restringida de direcciones autorizadas. [Autenticación de la consola](../console.md#optional-sign-in-with-google-entra-id-or-any-openid-connect-provider).

---

## 🔀 Varios entornos — una interfaz para todas las CLI de agentes

El relay ejecuta las **CLI oficiales** como subprocesos. Cada agente conserva sus herramientas, habilidades, memoria e instrucciones del proyecto. Utilizas tus sesiones ya iniciadas y el relay nunca ve una clave de API.

- **Cambia por conversación** — `/backend`, `/model` y `/effort` (o el selector sobre el cuadro de respuesta) cambian el agente a partir del siguiente turno. Las listas de modelos se consultan en directo y puedes elegir un modelo publicado esta mañana sin actualizar el relay.
- **Transfiere la conversación sin reiniciar** — Los identificadores de sesión no son portátiles entre CLI. Al cambiar, el relay entrega la transcripción al nuevo agente y continúa.
- **Ejecución local cuando importa** — El backend `local` ejecuta Codex con un modelo en tu propio equipo y se niega a arrancar si la CLI aún fuera a contactar con su proveedor. `/ollama` gestiona los modelos.
- **Consulta externa segura** — `/ask` envía una sola pregunta anonimizada y aislada a un modelo externo.

Más información en la [guía de backends](../backends.md) · [backend local](../local-backend.md) · [pi](../pi-backend.md) · [AG-UI](../agui-backend.md) · [escalado](../escalation.md).

---

## 💸 Varios agentes con control de costes

No todas las tareas requieren tu modelo más caro. El relay te permite decidir **qué modelo piensa y cuál escribe**.

- **El coordinador y los agentes secundarios se configuran por separado.** Una conversación principal, por ejemplo en Claude Opus, divide el trabajo y lo delega en hilos secundarios con Codex, un modelo Claude más pequeño o un modelo local. Configura los valores predeterminados para los secundarios globalmente o por conversación principal desde la consola.
- **El trabajo delegado sigue visible.** La conversación principal muestra un panel *Delegated work* con el estado y el último informe de cada hilo secundario. Tú hablas con el coordinador y él organiza a los demás.
- **Reparte la carga entre suscripciones.** Claude y Codex tienen cuotas independientes. Ejecutar el coordinador en uno y los demás agentes en el otro permite usar ambas tarifas planas en paralelo sin agotar una sola. Los [grupos de cuentas](../account-pools.md) permiten rotar credenciales, pero solo contienen cuentas del propietario de la instancia. Nunca canalices los turnos de una persona por la licencia de otra ([ADR-0013](../adr/0013-keep-the-relay-an-interface-layer.md)).
- **Tareas rutinarias con el modelo más barato.** La clasificación de la consola usa el modelo más barato de tu backend (Haiku en Claude y el más económico del catálogo en Codex), en una sola consulta sin herramientas.
- **Asigna un modelo fijo a las tareas programadas.** Las auditorías nocturnas y los resúmenes pueden usar un modelo pequeño mientras el trabajo interactivo conserva el grande.
- **Un límite de concurrencia ajustable en directo** te permite controlar el número de agentes activos y la factura.

```text
Ship storefront v2.0              Claude Opus 5.5     manager: plans, reviews, asks you
 ├─ Implement checkout flow       Codex gpt-6.1-sol   running
 ├─ Write E2E tests               Codex gpt-6.1-sol   running
 ├─ Security review of PR #128    Codex gpt-6.1-sol   done
 └─ Update API reference          Local gpt-oss:120b  waiting for your review
```

---

## 🛡️ Sesiones paralelas sin miedo

Cada conversación es una sesión de agente aislada y persistente. El relay aporta mecanismos de coordinación a todas ellas, sea cual sea el backend.

1. **Aislamiento mediante árboles de trabajo** — Cada sesión recibe instrucciones de crear un árbol de trabajo de Git y nunca tocar el directorio de trabajo principal. Si el Workspace usa Git, el relay también [revisa las notas de la sesión](../vault-guard.md) al final del turno. Si un turno deja notas nuevas sin guardar o sin entregar, el mismo agente recibe una única continuación automática para terminar de guardarlas. La conversación no muestra avisos de Git.
2. **Registro de sesiones activas** — Las sesiones pueden ver quién más está trabajando y dónde.
3. **AI Lounge** — Sala común donde las sesiones anuncian sus intenciones antes de actuar y que consultan antes de operaciones que pueden afectar a otras, como reinicios o envíos forzados a Git.
4. **Reservas de recursos** — Una sesión reserva el repositorio, incidencia o archivo que va a tocar. Se rechaza una segunda solicitud para evitar trabajo duplicado.

```
Thread A (feature)    ──→  Claude Code  (worktree-A)  ─┐
Thread B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Thread C (docs)       ──→  local model  (worktree-C)  ─┘    "A: auth refactor in progress"
                                                             "B: PR #42 review done (codex)"
                                                             "C: updating README"
```

También hay un **programador** para trabajos periódicos de agentes, **esperas de CI** que liberan la plaza de sesión hasta que termina una canalización, **reanudación al arrancar** tras reinicios, una **API REST** para crear sesiones y enviarles mensajes desde scripts y CI, y **entornos de ejecución** (bubblewrap, contenedores, SSH) que aíslan al agente a nivel del sistema operativo. Consulta [Qué puedes hacer](guide/features.md).

---

## ⚡ Inicio rápido — la consola en 2 minutos

Solo la consola web, sin Discord, Teams ni token de bot. Necesitas Python 3.12+, [uv](https://docs.astral.sh/uv/) y al menos una CLI de agente con la sesión ya iniciada (`claude`, `codex`, …).

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

Los agentes se inician de forma predeterminada en esta copia del repositorio, por lo que también leen las instrucciones para desarrolladores de este proyecto. Para que trabajen en tu propia carpeta, créala y añade `CCDB_WORKING_DIR=/path/to/folder` a `.env`.

Abre <http://localhost:8100>, introduce el código de configuración de un solo uso que aparece en el registro, registra una clave de acceso y anota tu primera tarea. ¿También quieres Discord? Ejecuta `uv run ccdb setup` y el asistente enumerará tus canales y escribirá `.env` por ti. Consulta el recorrido completo en **[Primeros pasos](guide/getting-started.md)**.

---

## 📚 Documentación

| Guía | Contenido |
|---|---|
| **[Primeros pasos](guide/getting-started.md)** | Configuración del bot de Discord, asistente, systemd, Cogs personalizados, configuración, modos de permisos y Microsoft Teams |
| **[Qué puedes hacer](guide/features.md)** | Sesiones paralelas, AI Lounge, reservas, comunicación entre sesiones, API de ingesta, cambio de backend, grupos de cuentas y entornos aislados |
| **[Referencia de funciones](guide/reference.md)** | Todas las funciones de un vistazo, desde chat y coordinación hasta programador, CI/CD, sesiones y seguridad |
| **[Automatización, programador y API REST](guide/automation.md)** | Recetas de GitHub Actions, tareas programadas, actualización automática y API REST |
| **[Programaciones](../schedules.md)** · [Mantenerlas en marcha](../always-on.md) · [Trabajos privados](../private-jobs.md) | Trabajo que empieza solo: para la IA, tus propios comandos y si necesitas un ordenador siempre encendido |
| **[Arquitectura y contexto](guide/architecture.md)** | Cómo encajan los componentes, filosofía de diseño, pruebas y cómo se creó el proyecto |
| [Ebi AI Console](../console.md) · [Backends](../backends.md) · [Configuración de Teams](../teams-setup.md) | Guías detalladas |
| [Seguridad](../SECURITY.md) · [Entornos de ejecución](../execution-environments.md) · [ADR](../adr/) | Motivos de las decisiones |

Las ejecuciones de ingesta con Discord conservan `ccdb-answer.md` como adjunto oficial de respuesta y proporcionan una copia idéntica `ccdb-answer.txt` para vistas previas en texto plano. Las ejecuciones de consola sin interfaz gráfica devuelven la respuesta mediante consultas periódicas a `result_id`. Consulta la [guía de la API de ingesta](guide/features.md) para más detalles.

---

## 🤝 Contribuciones — se admiten personas y agentes

Este proyecto está **escrito por agentes de IA y dirigido por una persona**. Todo el código, las pruebas y la documentación proceden de Claude Code ([cómo se hizo](guide/architecture.md#cómo-se-creó-este-proyecto)). Es un buen lugar para probar a contribuir con tu propio Claude Code o Codex. Aceptamos por igual PR de personas y de agentes.

- 🌱 **¿Tu primera PR?** Elige una incidencia con la etiqueta [`good first issue`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/good%20first%20issue) o [`help wanted`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/help%20wanted).
- 🌍 Siempre se agradecen las **traducciones** del README y las guías (chino, coreano, español, portugués y francés).
- 🐛 **¿Lo ejecutas en macOS o Windows?** Producción usa Linux. Tus [informes de errores](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=bug_report.md) valen oro.
- 💡 Comparte tus **ideas** en una [solicitud de función](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=feature_request.md).

Aceptamos solicitudes de incorporación de cambios externas y **no hay que firmar DCO ni CLA**. Las contribuciones usan la licencia MIT, igual que el resto del proyecto. Cada PR cierra una incidencia, la CI se ejecuta cuando un responsable aprueba la ejecución y cada fusión se publica automáticamente.

La configuración requiere un comando (`uv sync --dev`). Lee **[CONTRIBUTING.md](CONTRIBUTING.md)** para conocer el proceso desde la bifurcación hasta la publicación. Comunica los problemas de seguridad mediante [informes privados](../../.github/SECURITY.md) y evita abrir incidencias públicas.

---

## 👤 Sobre el autor

Creado por **Masahiko Ebisuda** ([@ebibibi](https://github.com/ebibibi)), Microsoft MVP en Azure Hybrid y Windows Server durante 14 años consecutivos. Trabaja delegando en un equipo de agentes de IA en lugar de dirigir personas. Este relay es la herramienta que utiliza a diario para ello.

- 📺 YouTube: [胡田昌彦 / Windows, Azure, M365, 生成AI](https://www.youtube.com/@ebibibi) (en japonés, más de 11 000 suscriptores)
- 🌐 Sitio web: [ebisuda.net](https://ebisuda.net)

---

## ⭐ Historial de estrellas

Si el relay te ahorra tiempo, una estrella ayuda a que otros lo encuentren.

[![Gráfico del historial de estrellas](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

*Antes Claude Code Discord Bridge y después Claude & Codex Discord Bridge. Consulta [ADR-0001](../adr/0001-adopt-ebi-agent-chat-relay.md). Todos los identificadores existentes siguen funcionando. El paquete es `claude-code-discord-bridge` y el comando es `ccdb`. Notas de versión: [v6.3.0](../releases/v6.3.0.md) · [v6.2.0](../releases/v6.2.0.md) · [v6.1.0](../releases/v6.1.0.md) · [v6.0.0](../releases/v6.0.0.md) · [v5.1.0](../releases/v5.1.0.md) · [v5.0.0](../releases/v5.0.0.md) · [v4.0.0](../releases/v4.0.0.md) · [CHANGELOG](../../CHANGELOG.md).*

> **Aviso:** Este proyecto es independiente y carece de afiliación, respaldo o vínculo oficial con Anthropic u OpenAI. «Claude» y «Claude Code» son marcas de Anthropic, PBC. «OpenAI», «Codex» y «ChatGPT» son marcas de OpenAI. Esta herramienta independiente de código abierto interactúa con las CLI de Claude Code y OpenAI Codex.

## Licencia

MIT
