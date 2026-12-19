# Objetivos en la consola

## Abrir y configurar los objetivos

Elige **🧭 Goals** al principio del menú, pulsa **g → o** o visita `/#goals`. Siguen funcionando los enlaces antiguos a `/#page/goals-preview` y las preferencias guardadas en el navegador. Si la URL no indica una vista, se abre el tablero de inicio elegido. Si no has elegido ninguno o no está disponible, se abre la vista de objetivos.

Configura Ebi Workspace e indica la ruta de la [nota de objetivos](../console.md#goals) dentro de la bóveda. **＋ Add goal** escribe en esa nota. Para filtrar por área, agrupa los números de los objetivos al principio de la nota.

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Comprueba los grupos después de renumerar. Elige **All** para volver al informe general de la IA.

## Definir los criterios de cumplimiento

**Goals and outcomes** encabeza la lista y respeta el orden de la nota. Incluso los objetivos con métricas muestran tus criterios. Pulsa **Open** para leer el texto completo. En **Edit goal**, escribe los criterios y pulsa **Save changes**. Cambiar la fecha límite sustituye todo el campo, incluidas las anotaciones.

Si necesitas ayuda, elige **Open** → **Refine with AI**. En un hilo nuevo verás la redacción actual y la propuesta. Si una métrica contiene `?`, usa **Review metric with AI**. Aprueba los cambios en el hilo.

## Delegar y seguir el trabajo

Usa el mismo campo de entrada que en Focus. Elige un espacio de trabajo o deja que se asigne automáticamente. Si quieres, fija la tarea o adjunta archivos. Luego pulsa Ctrl+Enter (⌘+Enter en Mac). Activa el inicio inmediato para encargar la tarea a la IA o déjalo desactivado para guardarla como pendiente. Si eliges un objetivo, el nuevo hilo quedará vinculado a él. En la cabecera del hilo puedes elegir un objetivo, **No goal** para impedir la asignación automática o **Automatic** para volver a asignar por proyecto y otras reglas. Responde a las tarjetas bajo cada criterio o en **Unlinked decisions**.

Dentro del objetivo, abre **Projects and decisions** para ver hitos y tareas pendientes. Edita el estado o la petición en **Check or delegate** y pulsa **Send to AI** para iniciar un hilo del proyecto. Confirma **Check with AI** para contrastar registros y conversaciones en otro hilo. **Open milestone note** aparece cuando se identifica el proyecto.

El detalle muestra las tres primeras tareas. Puedes consultar hasta 500 más agrupadas por proyecto. Comprueba la tarea antes de confirmar **Done**. Para tus propias tareas, **Ask for steps** solo pide preparar los pasos. Desde Secretary también puedes iniciar tareas de objetivos que nadie haya empezado.

## Interpretar las cifras

Pulsa una cifra para ver los hilos en ejecución, los terminados esta semana (estimación basada en los finalizados y actualizados desde el lunes) o las decisiones pendientes. **Thread activity and tools** indica qué proporción de los hilos en los que escribiste durante los últimos 7 y 30 días está vinculada a objetivos. Las cifras no miden horas trabajadas ni progreso.

Con el [importador local opcional](../../examples/monthly/README.md), **Monthly results** muestra en el detalle los resultados mensuales por fuente y una línea de meta opcional. Despliega un mes para ver el período cubierto y los valores. Cualquiera que pueda leer el objetivo verá los resultados.

## Revisar las prioridades

En **AI review and next steps**, confirma **Review goals with AI** para revisar varios proyectos en una conversación con tu cuota habitual de IA. El agente consulta los registros y propone cambios en la nota. Apruébalos, recházalos o pide ajustes en ese hilo. El agente comprueba la aprobación y edita la nota.

El tablero muestra los informes preparados para esta vista en los hilos de la consola, con fecha y hora. Al editar la nota se oculta el informe general anterior. Se muestran hasta tres informes de seguimiento diario, del más reciente al más antiguo. Si los últimos 40 mensajes de un hilo no contienen una respuesta apta para mostrar, consulta el hilo original.

La sección contraída **Dates and focus** muestra hasta dos objetivos activos. Prioriza vencimientos o inicios recomendados en los próximos siete días, luego prioridades registradas y finalmente fechas vencidas. Si el nombre del siguiente hito incluye `7 consecutive days`, el cálculo retrocede contando el día de vencimiento. Comprueba si el trabajo ya empezó.

Si está disponible la clasificación automática, abrir esta vista usa la misma IA y la cuota habitual para sugerir un paso por prioridad. La IA recibe el título del objetivo, el próximo proyecto e hito, fechas y extractos de hasta tres tareas de ese proyecto. Sin proyecto, usa la prioridad registrada. Las sugerencias permanecen en memoria una hora y nunca se ejecutan solas. Durante la espera o si hay un error se muestran los registros. Usa `CCDB_CONSOLE_GOAL_ADVICE=0` para desactivar las sugerencias.

## Activar el seguimiento diario

Los objetivos funcionan con **Board pages** desactivado en las funciones en prueba para desarrolladores. **Goal tree** muestra la jerarquía de carpetas. No se inicia ninguna programación automáticamente. Activa ambas opciones y confirma **Enable daily follow-up** en un objetivo apto con criterios de cumplimiento. Cada día, la investigación y la preparación de borradores usan los permisos y la cuota habituales. Desactivar cualquiera de las opciones pausa las ejecuciones.
