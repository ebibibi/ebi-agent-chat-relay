# Objetivos en la consola

Cuando los agentes terminan trabajo todo el día, es fácil estar ocupado y aun así perder de vista lo importante. Goals te ayuda a comprobarlo. Escribe lo que quieres conseguir en seis meses, en unos años o en tu vida y comprueba si tu trabajo diario avanza hacia ello. Una tarea concreta no necesita un objetivo: pídela en una conversación.

Un ritmo útil son diez minutos una vez por semana: mira qué objetivos han recibido atención, elige en qué centrarte y descarta lo que no sirve a ninguno. La consola por sí sola guarda tus objetivos y las conversaciones que inicias desde ellos. Clasificar otras conversaciones bajo los objetivos, las proporciones de 7 y 30 días y la revisión con IA necesitan una [nota de objetivos conectada](#conectar-un-workspace-opcional).

![Objetivos con una nota de objetivos: la proporción de tus conversaciones que sirvieron a un objetivo en 7 y 30 días, y cada objetivo con su proyecto, hito y siguiente acción](../images/guide/en/goals-activity.png)

<sub>Todas las capturas de esta página usan datos de ejemplo ficticios. Vuelve a generarlas con
[`scripts/docs_screenshots/run.sh`](../../scripts/docs_screenshots/run.sh).</sub>

| | Solo la consola | Con una nota de objetivos |
|---|---|---|
| Dónde se guardan los objetivos | La base de datos de configuración de la consola | Una nota Markdown que eliges |
| Guardar, editar y marcar objetivos como alcanzados | ✅ | ✅ (edita la nota) |
| Plan with AI, Talk to AI, conversaciones vinculadas | ✅ | ✅ |
| Dedicar tiempo a tus objetivos: una conversación tranquila sobre los propios objetivos | ✅ cuando guardas un objetivo; tú introduces los cambios acordados | ✅ escribe en la nota los cambios acordados |
| Clasificar otras conversaciones bajo los objetivos | — | ✅ por tu elección, proyecto, principal o contexto |
| Objetivos detenidos, fechas vencidas y el siguiente paso, sin IA | ✅ | ✅ también hitos, tareas y métricas |
| Proporciones de 7 y 30 días, objetivos desatendidos | — | ✅ |
| Revisión con IA de prioridades, árbol de objetivos e hitos | — | ✅ |
| Necesita un plugin o un programador | No | No. Basta una carpeta de notas Markdown; [Ebi Workspace](../console.md#optional-ebi-workspace) puede proporcionarla |

## Ver qué te necesita ahora

**Goals that need you now** encabeza la pantalla Goals y aparece en el inicio de Secretary. Muestra hasta tres objetivos, por qué está ahí cada uno y un paso que lo hace avanzar. En la pantalla Goals, el resto está en **more**. Si filtras por área, esta sección se oculta. La lista sale de tus registros mediante reglas fijas. Nunca usa IA ni inicia trabajo por sí sola.

| Qué detecta | Qué hace el primer botón |
|---|---|
| Venció la fecha límite del objetivo | Editar el objetivo |
| Un hito ha superado su fecha, o un registro es más antiguo que sus conversaciones | Poner al día los registros del objetivo con IA, tras una confirmación. En la lista plana, un hito atrasado pide en su lugar un siguiente paso a la IA |
| Una tarea está vencida | Ejecutarla, pedir los pasos o abrir su conversación |
| Una conversación terminó, pero su tarea sigue pendiente | Marcar la tarea como terminada, sin IA |
| Terminaron todas las conversaciones de un objetivo de la consola | Planificar el siguiente paso o marcar el objetivo como alcanzado |
| Ninguna conversación vinculada avanzó en 14 días, o no se inició nada | Iniciar la siguiente tarea o pedir a la IA un siguiente paso. En un objetivo de la consola, abrir la conversación sin actividad o planificar con IA |
| Falta la siguiente acción, los criterios de cumplimiento, el valor de una métrica o una fecha | Escribirlo o definirlo con la IA |

Elige **Later** para aplazar un objetivo 7 días, o 30 días cuando falta algún dato o un registro está desactualizado. Vuelve antes si cambian sus fechas, tareas o conversaciones. Después de iniciar trabajo desde una tarjeta, pasan tres días antes de que el objetivo pueda aparecer de nuevo.

Si tu carpeta de notas tiene una [cola de entrega](../workspace-delivery.md), la sección también indica cuántas actualizaciones de notas no han llegado, cuántas se detuvieron y necesitan revisión, y desde cuándo. Hasta que lleguen, esta pantalla muestra el texto anterior. Consulta esta información antes de volver a iniciar la misma actualización.

Los hitos, las tareas y las métricas necesitan una nota de objetivos. Las dos comprobaciones que comparan las notas con las conversaciones también necesitan la disposición en árbol de objetivos. Las tareas vencidas tienen su propia lista en el inicio de Secretary, así que ese inicio no las incluye aquí.

## Dedicar tiempo a tus objetivos

**🧭 Take time with your goals**, en la parte superior de la pantalla Goals, abre una conversación sobre los propios objetivos: qué has hecho, qué está en marcha, qué viene después y si cada objetivo sigue siendo el adecuado. El menú, las listas y los controles del hilo desaparecen, y los demás hilos no emiten ningún aviso sonoro en esa ventana.

La IA lee primero tus registros y después hace una pregunta cada vez. Tiene instrucciones de no iniciar ningún otro trabajo. Los errores, tareas o ideas que surjan pasan a una lista de asuntos apartados, aunque pidas que se hagan en el momento. El relay también se niega a abrir hilos secundarios desde esta conversación. La regla sobre las ediciones es una instrucción para la IA, no un bloqueo técnico.

Puedes dejar un objetivo como está, registrar el progreso, o cambiar, añadir, pausar o descartar uno. La IA muestra el texto de antes y el de después, y lo escribe en tu nota de objetivos cuando das tu acuerdo. Para los objetivos que guarda solo la consola, te da el texto que debes introducir con **Edit**.

Cuando dices que quieres parar, la IA hace un resumen y pregunta si debe dejar por escrito la lista de asuntos apartados. Después, **✅ End this session** marca la conversación como terminada. **✕ Full console** (o Esc) vuelve a la pantalla normal sin terminarla. Hasta que la termines, el botón de Goals muestra **🧭 Continue the last session**, y **Start afresh** abre una nueva.

Si prefieres un informe escrito con propuestas en lugar de una conversación, usa [Review goals with AI](#revisar-las-prioridades).

## Abrir y configurar los objetivos

Elige **🧭 Goals** al principio del menú, pulsa **g → o** o visita `/#goals`. Siguen funcionando los enlaces antiguos a `/#page/goals-preview` y las preferencias guardadas en el navegador. Si la URL no indica una vista, se abre el tablero de inicio elegido. Si no has elegido ninguno o no está disponible, se abre la vista de objetivos.

### Empezar solo con la consola

1. En **Console goals**, elige **＋ Add goal**. Escribe algo que quieras conseguir en meses o años, cómo sabrás que lo has logrado y, si quieres, una fecha límite. Por ejemplo, «La informática de la oficina funciona sin mí» se cumple cuando «me tomo dos semanas libres y nadie tiene que llamarme».

   ![El formulario Add goal: un título y cómo se ve el objetivo cumplido](../images/guide/en/goal-add.png)
2. Elige **Save**. Cualquiera que use esta consola puede ver y editar estos objetivos. Guardar no inicia trabajo de IA. Vuelve a abrir Goals después de reiniciar para ver los mismos registros en la base de datos de configuración de la consola.

   ![Tres objetivos de la consola, cada uno con Edit, Mark achieved, Talk to AI y Plan with AI](../images/guide/en/goals-console.png)
3. Elige **Plan with AI** y confirma para iniciar una conversación con tus permisos y tu cuota habituales. La instrucción incluye el título y los criterios de cumplimiento y pide un plan antes de actuar. Esta instrucción no restringe las herramientas.

   ![Plan with AI abre una conversación que propone un plan y espera la aprobación](../images/guide/en/goal-plan-thread.png)

   Para una pregunta o una instrucción propia, usa **💬 Talk to AI**. Tu mensaje se envía con el título y los criterios de cumplimiento.

   ![Talk to AI: escribe tu propia pregunta sobre el objetivo e inicia la conversación](../images/guide/en/goal-talk.png)

   Despliega el objetivo (▸) para ver y volver a abrir sus conversaciones vinculadas. La fila indica cuántas han terminado y señala si ha vencido la fecha límite. El recuento es actividad, no progreso: solo tú marcas el objetivo como alcanzado. Cuando un objetivo ya tiene una conversación vinculada, **Plan with AI** pasa a ser **Plan the next step with AI**. Proporciona a la nueva conversación los títulos de hasta diez conversaciones terminadas.

   ![Un objetivo desplegado muestra las conversaciones iniciadas desde él](../images/guide/en/goals-console-linked.png)
4. Usa **Edit** para revisar el registro. Confirma **Mark achieved** cuando se cumplan los criterios. **Reopen** deshace ese cambio. Actualiza la página antes de reintentar una acción con datos desactualizados.

El tablero admite 100 objetivos de la consola, incluidos los completados, con títulos de hasta 160 caracteres y criterios de hasta 480. Cada objetivo muestra hasta diez conversaciones vinculadas. Conserva la base de datos de configuración al actualizar. No se necesita Workspace, bóveda, programador ni la vista previa de Board pages.

Para buscar trabajo abierto después de marcar objetivos como alcanzados, ejecuta la
[comprobación de coherencia de objetivos](../routines.md#check-a-goal-without-starting-ai) en Automation.

### Conectar un Workspace opcional

Los objetivos de la consola existentes permanecen en su propia sección. Conectar una nota nunca los copia ni los fusiona. Las secciones siguientes describen los objetivos basados en una nota.

Configura Ebi Workspace. Si la Console ya estaba en ejecución, abre **Ebi Workspace** y elige **Check connection**. Después, indica la ruta de la [nota de objetivos](../console.md#goals) dentro de la bóveda. **＋ Add goal** escribe en esa nota. Para filtrar por área, agrupa los números de los objetivos al principio de la nota.
Cada encabezado `###` es un objetivo. Las líneas **Done when**, **Due**, **Metric** y **Projects** se leen por su etiqueta.

![Una nota de objetivos: cada encabezado es un objetivo con líneas Done when, Due, Metric y Projects](../images/guide/en/note-viewer.png)

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Comprueba los grupos después de renumerar. Elige **All** para volver al informe general de la IA.

## Definir los criterios de cumplimiento

**Goals and outcomes** encabeza la lista y respeta el orden de la nota. Incluso los objetivos con métricas muestran tus criterios. Pulsa **Open** para leer el texto completo. Selecciona **Edit** en el panel de detalles, escribe los criterios y pulsa **Save changes**. Cambiar la fecha límite sustituye todo el campo, incluidas las anotaciones.

![Goals and outcomes de una nota de objetivos, bajo AI review and next steps](../images/guide/en/goals-note-board.png)

Si necesitas ayuda, elige **Open** → **Refine with AI**. En un hilo nuevo verás la redacción actual y la propuesta. Si una métrica contiene `?`, usa **Review metric with AI**. Aprueba los cambios en el hilo.

## Delegar y seguir el trabajo

**💬 Talk to AI** en un objetivo abre un mensaje vacío para él. Envía una pregunta o una instrucción para iniciar una conversación vinculada a ese objetivo. Si el tablero se actualiza mientras escribes, todavía puedes enviar el borrador.

Goals y Focus comparten el campo de entrada. Elige un espacio de trabajo o deja que se asigne automáticamente. También puedes fijar la tarea, adjuntar archivos y elegir un objetivo. Al cambiar entre Goals y Focus se conservan en el campo el borrador, los adjuntos y el objetivo elegido. Si ya no quieres vincularle la tarea, desmarca el objetivo antes de enviar la petición.

Marca **AI starts right away** para iniciar el trabajo o déjalo sin marcar para guardar la tarea como pendiente. Pulsa Ctrl+Enter (⌘+Enter en Mac) para enviar la petición. Si falla el envío, el borrador permanece en el campo para que puedas volver a intentarlo.
Cada fila de Focus muestra su objetivo y un selector para cambiarlo.

![Focus: el campo de entrada y cada conversación con su objetivo](../images/guide/en/focus-goals.png)

En la cabecera del hilo puedes elegir un objetivo, **No goal** para impedir la asignación automática o **Automatic** para volver a asignar por proyecto y otras reglas. Responde a las tarjetas bajo cada criterio o en **Unlinked decisions**.

![Un objetivo abierto: criterios de cumplimiento, siguiente hito, proyecto y siguientes acciones](../images/guide/en/goal-detail.png)

Dentro del objetivo, abre **Projects and decisions** para ver hitos y tareas pendientes. Edita el estado o la petición en **Check or delegate** y pulsa **Send to AI** para iniciar un hilo del proyecto. Confirma **Check with AI** para contrastar registros y conversaciones en otro hilo. **Open milestone note** aparece cuando se identifica el proyecto.

**Next actions** destaca tres tareas. Despliega **more · by project** y elige un proyecto para trabajar en cualquiera de las filas restantes. En las listas largas, usa **Next** y **Previous** para cambiar de página. En cada fila puedes cambiar la fecha límite, confirmar que has terminado la tarea o abrir una conversación existente. Si los datos cambian mientras editas, actualiza la página.

Al iniciar una conversación, 🧑 solicita solo la preparación y ⏳ pide un borrador de recordatorio. Puedes encargar el resto de las tareas a la IA. La marca 🧑 de tarea personal tiene prioridad. Estas instrucciones orientan al agente y no cambian los permisos de las herramientas. Cuando termines tu parte, marca la tarea personal original como completada. Secretary agrupa las tareas pendientes por vencimiento en cuatro grupos: atrasadas, para hoy, para los próximos siete días y para más adelante o sin fecha.

## Cambiar la disposición

El [árbol de objetivos](../adr/0042-build-the-goal-tree-from-the-workspace-folders.md) es la disposición predeterminada para los objetivos basados en una nota. Usa **Use flat list** o **Use goal tree** bajo las herramientas de actividad para cambiar la disposición compartida. Cambiar de vista conserva la nota, los metadatos de las carpetas y los vínculos existentes. Las ediciones explícitas de ubicación pueden escribir una línea `goal:` en el `AGENTS.md` o el `status.md` de una carpeta.

El ajuste original `console.preview.goal_tree` y el endpoint `/console/api/preview/goal-tree` siguen funcionando. Un `CCDB_CONSOLE_GOAL_TREE=1` explícito fuerza el árbol. En caso contrario, prevalece la elección guardada de activado o desactivado. Sin elección guardada, `CCDB_CONSOLE_GOAL_TREE=0` selecciona la lista plana. Para deshacer una disposición forzada, elimina la variable, reinicia y elige la vista que quieras.

## Interpretar las cifras

Pulsa una cifra para ver los hilos en ejecución, los terminados esta semana (estimación basada en los finalizados y actualizados desde el lunes) o las decisiones pendientes. **Thread activity and tools** indica qué proporción de los hilos en los que escribiste durante los últimos 7 y 30 días está vinculada a objetivos. Las [conversaciones sobre los propios objetivos](#dedicar-tiempo-a-tus-objetivos) no se cuentan. Las cifras no miden horas trabajadas ni progreso.
En **Projects and conversations**, cada objetivo muestra en cuántos hilos escribiste en 7 y 30 días, los hilos que avanzaron solo con la IA y el progreso de los hitos.
Un objetivo con **You 7d 0 · 30d 0** no ha recibido nada de tu atención: decide si empezarlo, pausarlo o descartarlo.

Con el [importador local opcional](../../examples/monthly/README.md), **Monthly results** muestra en el detalle los resultados mensuales por fuente y una línea de meta opcional. Despliega un mes para ver el período cubierto y los valores. Cualquiera que pueda leer el objetivo verá los resultados.

## Actualizar el progreso y las tareas

En el árbol de objetivos, elige **Reconcile all goals** en **AI review and next steps**. Confirma para iniciar la actualización. Abarca todos los objetivos, incluso los que oculta un filtro. La IA usa registros, conversaciones y repositorios para actualizar las notas del espacio de trabajo. Durante la actualización, elige **Open goals reconciliation** para seguir la misma conversación.

Para limitar la actualización a un solo pilar, contexto o carpeta, elige **Update** en la fila correspondiente y confirma.

Cuando algo requiere tu criterio, la IA tiene instrucciones de hacer como máximo cinco preguntas en una sola tarjeta de decisión, empezando por las que frenan más trabajo. Añade las demás a las notas del proyecto como tareas 🧑 con opciones y una recomendación. Asigna como máximo dos al mismo día, a partir de mañana, para que aparezcan con tu trabajo diario. La acción **Check** del árbol pregunta de la misma manera.

## Revisar las prioridades

En **Manage goals** (o **AI review and next steps** si no hay sugerencias disponibles), confirma **Review goals with AI** para revisar varios proyectos en una conversación con tu cuota habitual de IA. El agente consulta los registros y propone cambios en la nota. Apruébalos, recházalos o pide ajustes en ese hilo. El agente comprueba la aprobación y edita la nota.

El tablero muestra los informes preparados para esta vista en los hilos de la consola, con fecha y hora. Al editar la nota se oculta el informe general anterior. Se muestran hasta tres informes de seguimiento diario, del más reciente al más antiguo. Si los últimos 40 mensajes de un hilo no contienen una respuesta apta para mostrar, consulta el hilo original.

La sección contraída **Dates and focus** muestra hasta dos objetivos activos. Prioriza vencimientos o inicios recomendados en los próximos siete días, luego prioridades registradas y finalmente fechas vencidas. Si el nombre del siguiente hito incluye `7 consecutive days`, el cálculo retrocede contando el día de vencimiento. Comprueba si el trabajo ya empezó.

Si está disponible la clasificación automática y está seleccionado **While open**, al abrir Goals se usa la misma IA y la cuota habitual para revisar juntos todos los objetivos activos, aunque filtres la vista. La IA recibe títulos, prioridades, criterios de cumplimiento, fechas y restricciones, extractos de métricas (incluidas observaciones mensuales parciales), próximos hitos y fragmentos de hasta tres tareas relacionadas por objetivo. Las sugerencias y las horas de análisis permanecen en memoria hasta el reinicio. Las revisiones son manuales por defecto. Las preferencias guardadas tienen prioridad. La primera sugerencia visible aparece encima de la lista. Las sugerencias nunca se ejecutan solas. Durante la espera o si no están disponibles, el tablero muestra los registros. Usa `CCDB_CONSOLE_GOAL_ADVICE=0` para desactivar las sugerencias.

Selecciona **Discuss suggestion** para editar el mensaje antes de iniciar una conversación vinculada al objetivo. Si la sugerencia se actualiza mientras escribes y la conversación sigue vinculada al mismo objetivo, puedes enviar el mensaje editado.

Si la sugerencia desaparece o cambia el objetivo y el formulario muestra **Not sent**, el borrador permanece en el cuadro de diálogo. Cópialo antes de cerrar el cuadro. Revisa la sugerencia y el objetivo actuales. Si la opción **Discuss suggestion** sigue disponible, vuelve a abrirla y pega el borrador.

### Elegir cuándo revisar

Abre **Review settings** junto a **Review now** en **AI review and next steps** (o bajo la primera sugerencia). Los ajustes se aplican a toda la consola y se conservan al reiniciar.

![Review settings: modo de revisión automática, intervalo, hora de inicio y activadores en segundo plano](../images/guide/en/goals-review-settings.png)

**While open** comprueba si toca una revisión al consultar la vista, normalmente cada 24 horas. **Off** solo permite revisiones manuales. **On · background** consume la cuota habitual de IA incluso con el navegador cerrado. Elige un intervalo de 15 minutos a 24 horas y, si quieres, una hora de inicio diaria en la hora local del servidor. Guarda los ajustes en el idioma que prefieras para las sugerencias programadas. La primera comprobación en segundo plano se realiza en el siguiente ciclo de Workspace, normalmente en menos de un minuto. En los modos automáticos, las revisiones fallidas o incompletas se reintentan a los 15 minutos.

En segundo plano también puedes activar una revisión al completar un hilo vinculado o responder a una tarjeta de decisión vinculada en la consola. Se agrupan los eventos que ocurren en el plazo de un minuto. La revisión usa registros actualizados y tipos de eventos sin reenviar el texto de la respuesta. **Last review** indica cuándo se obtuvo el último resultado completo. **Next review** muestra la hora de inicio prevista, que puede adelantarse si hay actividad. **Review now** omite la espera y aprovecha la revisión en curso si ya hay una. Las revisiones no inician tareas ni editan notas.

### Contar a la IA qué ha cambiado

Usa **Share an update** en un objetivo activo para sustituir la última actualización fechada (hasta 500 caracteres) y repetir la revisión. Para eliminarla, borra el texto y guarda. El texto se comparte en esta consola, se guarda en su configuración y se incluye en futuras revisiones del objetivo. Tu bóveda no cambia.

Para trabajar con el propio registro, elige **Open → Related notes and AI**. Abre la nota de objetivos, el estado de un proyecto o el archivo AGENTS.md de un contexto. Con **Ask AI** en el visor, al enviar el mensaje se inicia una conversación que usa esa nota como contexto. También puedes continuar en un hilo iniciado desde esa nota.

## Activar el seguimiento diario

Goals funciona con **Board pages** desactivado. No se inicia ninguna programación automáticamente. Para usar la función opcional de seguimiento diario, selecciona la disposición en árbol, activa **Board pages** en las funciones en prueba para desarrolladores y confirma **Enable daily follow-up** en un objetivo apto con criterios de cumplimiento. Cada día, la investigación y la preparación de borradores usan los permisos y la cuota habituales. Cambiar a la lista plana o desactivar Board pages pausa las ejecuciones.
