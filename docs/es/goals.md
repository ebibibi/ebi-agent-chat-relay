# Objetivos en la consola

## Abrir y configurar los objetivos

Elige **🧭 Goals** al principio del menú, pulsa **g → o** o visita `/#goals`. Siguen funcionando los enlaces antiguos a `/#page/goals-preview` y las preferencias guardadas en el navegador. Si la URL no indica una vista, se abre el tablero de inicio elegido. Si no has elegido ninguno o no está disponible, se abre la vista de objetivos.

Configura Ebi Workspace e indica la ruta de la [nota de objetivos](../console.md#goals) dentro de la bóveda. **＋ Add goal** escribe en esa nota. Para filtrar por área, agrupa los números de los objetivos al principio de la nota.

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Comprueba los grupos después de renumerar. Elige **All** para volver al informe general de la IA.

## Definir los criterios de cumplimiento

**Goals and outcomes** encabeza la lista y respeta el orden de la nota. Incluso los objetivos con métricas muestran tus criterios. Pulsa **Open** para leer el texto completo. Selecciona **Edit** en el panel de detalles, escribe los criterios y pulsa **Save changes**. Cambiar la fecha límite sustituye todo el campo, incluidas las anotaciones.

Si necesitas ayuda, elige **Open** → **Refine with AI**. En un hilo nuevo verás la redacción actual y la propuesta. Si una métrica contiene `?`, usa **Review metric with AI**. Aprueba los cambios en el hilo.

## Delegar y seguir el trabajo

Goals y Focus comparten el campo de entrada. Elige un espacio de trabajo o deja que se asigne automáticamente. También puedes fijar la tarea, adjuntar archivos y elegir un objetivo. Al cambiar de vista se conservan el borrador, los adjuntos y el objetivo elegido. Si ya no quieres vincularle la tarea, desmarca el objetivo antes de enviar la petición.

Marca **AI starts right away** para iniciar el trabajo o déjalo sin marcar para guardar la tarea como pendiente. Pulsa Ctrl+Enter (⌘+Enter en Mac) para enviar la petición. Si falla el envío, el borrador permanece en el campo para que puedas volver a intentarlo.

En la cabecera del hilo puedes elegir un objetivo, **No goal** para impedir la asignación automática o **Automatic** para volver a asignar por proyecto y otras reglas. Responde a las tarjetas bajo cada criterio o en **Unlinked decisions**.

Dentro del objetivo, abre **Projects and decisions** para ver hitos y tareas pendientes. Edita el estado o la petición en **Check or delegate** y pulsa **Send to AI** para iniciar un hilo del proyecto. Confirma **Check with AI** para contrastar registros y conversaciones en otro hilo. **Open milestone note** aparece cuando se identifica el proyecto.

**Next actions** destaca tres tareas. Despliega **more · by project** y elige un proyecto para trabajar en cualquiera de las filas restantes. En las listas largas, usa **Next** y **Previous** para cambiar de página. En cada fila puedes cambiar la fecha límite, confirmar que has terminado la tarea o abrir una conversación existente. Si los datos cambian mientras editas, actualiza la página.

Al iniciar una conversación, 🧑 solicita solo la preparación y ⏳ pide un borrador de recordatorio. Puedes encargar el resto de las tareas a la IA. La marca 🧑 de tarea personal tiene prioridad. Estas instrucciones orientan al agente y no cambian los permisos de las herramientas. Cuando termines tu parte, marca la tarea personal original como completada. Secretary agrupa las tareas pendientes por vencimiento en cuatro grupos: atrasadas, para hoy, para los próximos siete días y para más adelante o sin fecha.

## Interpretar las cifras

Pulsa una cifra para ver los hilos en ejecución, los terminados esta semana (estimación basada en los finalizados y actualizados desde el lunes) o las decisiones pendientes. **Thread activity and tools** indica qué proporción de los hilos en los que escribiste durante los últimos 7 y 30 días está vinculada a objetivos. Las cifras no miden horas trabajadas ni progreso.

Con el [importador local opcional](../../examples/monthly/README.md), **Monthly results** muestra en el detalle los resultados mensuales por fuente y una línea de meta opcional. Despliega un mes para ver el período cubierto y los valores. Cualquiera que pueda leer el objetivo verá los resultados.

## Actualizar el progreso y las tareas

Con la [vista previa del árbol de objetivos](../console.md#goal-tree-preview) activada, elige **Reconcile all goals** en **AI review and next steps**. Un toque inicia la actualización sin pedir confirmación. Abarca todos los objetivos, incluso los que oculta un filtro. La IA usa registros, conversaciones y repositorios para actualizar las notas del espacio de trabajo. Durante la actualización, elige **Open goals reconciliation** para seguir la misma conversación.

Para limitar la actualización a un solo pilar, contexto o carpeta, elige **Update** en la fila correspondiente y confirma.

## Revisar las prioridades

En **Manage goals** (o **AI review and next steps** si no hay sugerencias disponibles), confirma **Review goals with AI** para revisar varios proyectos en una conversación con tu cuota habitual de IA. El agente consulta los registros y propone cambios en la nota. Apruébalos, recházalos o pide ajustes en ese hilo. El agente comprueba la aprobación y edita la nota.

El tablero muestra los informes preparados para esta vista en los hilos de la consola, con fecha y hora. Al editar la nota se oculta el informe general anterior. Se muestran hasta tres informes de seguimiento diario, del más reciente al más antiguo. Si los últimos 40 mensajes de un hilo no contienen una respuesta apta para mostrar, consulta el hilo original.

La sección contraída **Dates and focus** muestra hasta dos objetivos activos. Prioriza vencimientos o inicios recomendados en los próximos siete días, luego prioridades registradas y finalmente fechas vencidas. Si el nombre del siguiente hito incluye `7 consecutive days`, el cálculo retrocede contando el día de vencimiento. Comprueba si el trabajo ya empezó.

Si está disponible la clasificación automática, al abrir Goals se usa la misma IA y la cuota habitual para revisar juntos todos los objetivos activos, aunque filtres la vista. La IA recibe títulos, prioridades, criterios de cumplimiento, fechas y restricciones, extractos de métricas (incluidas observaciones mensuales parciales), próximos hitos y fragmentos de hasta tres tareas relacionadas por objetivo. Las sugerencias y las horas de análisis permanecen en memoria hasta el reinicio. Por defecto, al consultar el tablero pasadas 24 horas se solicita otra revisión. La primera sugerencia visible aparece encima de la lista. Las sugerencias nunca se ejecutan solas. Durante la espera o si no están disponibles, el tablero muestra los registros. Usa `CCDB_CONSOLE_GOAL_ADVICE=0` para desactivar las sugerencias.

Selecciona **Discuss suggestion** para editar el mensaje antes de iniciar una conversación vinculada al objetivo. Si la sugerencia se actualiza mientras escribes y la conversación sigue vinculada al mismo objetivo, puedes enviar el mensaje editado.

Si la sugerencia desaparece o cambia el objetivo y el formulario muestra **Not sent**, el borrador permanece en el cuadro de diálogo. Cópialo antes de cerrar el cuadro. Revisa la sugerencia y el objetivo actuales. Si la opción **Discuss suggestion** sigue disponible, vuelve a abrirla y pega el borrador.

### Elegir cuándo revisar

Abre **Review settings** bajo la primera sugerencia. Los ajustes se aplican a toda la consola y se conservan al reiniciar. **While open** mantiene el comportamiento predeterminado. **Off** solo permite revisiones manuales. **On · background** consume la cuota habitual de IA incluso con el navegador cerrado. Elige un intervalo de 15 minutos a 24 horas y, si quieres, una hora de inicio diaria en la hora local del servidor. Guarda los ajustes en el idioma que prefieras para las sugerencias programadas. La primera comprobación en segundo plano se realiza en el siguiente ciclo de Workspace, normalmente en menos de un minuto. En los modos automáticos, las revisiones fallidas o incompletas se reintentan a los 15 minutos.

En segundo plano también puedes activar una revisión al completar un hilo vinculado o responder a una tarjeta de decisión vinculada en la consola. Se agrupan los eventos que ocurren en el plazo de un minuto. La revisión usa registros actualizados y tipos de eventos sin reenviar el texto de la respuesta. **Last review** indica cuándo se obtuvo el último resultado completo. **Next review** muestra la hora de inicio prevista, que puede adelantarse si hay actividad. **Review now** omite la espera y aprovecha la revisión en curso si ya hay una. Las revisiones no inician tareas ni editan notas.

### Contar a la IA qué ha cambiado

Usa **Share an update** en un objetivo activo para sustituir la última actualización fechada (hasta 500 caracteres) y repetir la revisión. Para eliminarla, borra el texto y guarda. El texto se comparte en esta consola, se guarda en su configuración y se incluye en futuras revisiones del objetivo. Tu bóveda no cambia.

Para trabajar con el propio registro, elige **Open → Related notes and AI**. Abre la nota de objetivos, el estado de un proyecto o el archivo AGENTS.md de un contexto. Con **Ask AI** en el visor, al enviar el mensaje se inicia una conversación que usa esa nota como contexto. También puedes continuar en un hilo iniciado desde esa nota.

## Activar el seguimiento diario

Los objetivos funcionan con **Board pages** desactivado en las funciones en prueba para desarrolladores. **Goal tree** muestra la jerarquía de carpetas. No se inicia ninguna programación automáticamente. Activa ambas opciones y confirma **Enable daily follow-up** en un objetivo apto con criterios de cumplimiento. Cada día, la investigación y la preparación de borradores usan los permisos y la cuota habituales. Desactivar cualquiera de las opciones pausa las ejecuciones.
