# Spec v7.1 — Header con timestamps completos + objetivo y secciones operativas vía W3 + auditoría completa con pending_tasks que enrutan

**Versión:** 7.1 (con enmienda v7.1.1 — B6.1)
**Fecha:** 2026-11-22 (enmienda v7.1.1: 2026-11-30)
**Estado:** Especificación emitida por subagente E (DCEPI); pendiente de contraste contra la conciliación. **Enmienda v7.1.1 aplicada al criterio F2.2 (B6.1)**: el grep de verificación ahora acepta comillas simples o dobles para no fallar ante código Python equivalente (GH-07 robustez). Ver línea 270.
**Previa:** v7.0 (spec en `Documentos/spec_recuperacion_contexto_v7.0.md`, plan en `Documentos/plan_refactorizacion_v7.0.md`, commit local `a6a0b59`).

## 1. Propósito

Cerrar cuatro puntos de la conciliación v7.1 sobre la base ya modularizada de v7.0:

1. **F2** — el período del header de cada bloque temático pierde la hora y se confunde cuando los exchanges están en orden descendente (caso real del workspace actual). El header muestra `2026-11-03 -> 2026-11-03` cuando debería mostrar `2026-10-30 14:54 -> 2026-11-03 02:05`.
2. **F5** — el objetivo del proyecto (`03_objetivo_proyecto.md`) cae a una lista de temas ("Proyecto sobre: contexto_compresion, configuracion_proyecto...") cuando no hay worklog ni documentación. La tercera fuente de la cascada debe usar un subagente LLM en el ciclo W3 que lea los RESUMENES de los bloques y genere el objetivo real.
3. **F6** — las secciones operativas D4 (restricciones), A3 (errores) y A4 (instrucciones) del `00_estado_actual.md` se construyen con regex de patrones fijos y mensajes de fallback vacíos ("No se identifican restricciones explícitas..."). Deben construirse con subagente LLM vía W3 que lea los intercambios y extraiga el contenido real.
4. **Auditoría completa con pending_tasks que enrutan** — la auditoría actual solo verifica los 4 archivos de recuperación (`00` a `03`) y la metadata. Debe verificar existencia y calidad de TODOS los archivos del workspace: bloques temáticos, archivos auxiliares, metadata y registro de procesados. Las carencias detectadas se encolan en `pending_tasks` con un campo `tipo` que enruta al módulo responsable (la auditoría NO enruta directamente: P1 conciliado).

**P2 conciliado (atraviesa los cuatro puntos):** el subproceso de generación de archivos ejecuta cada paso. Cuando un paso necesita LLM (F5, F6), el subproceso invoca al W3; el W3 prepara el prompt, llama a la cascada, valida con el Crítico y devuelve el resultado. El subproceso escribe el resultado. El subproceso NO accede al LLM directamente.

**Lo que v7.1 NO cambia (perímetro del factor 6 de protección):** el grafo de flujo de cada subproceso (cascada N1→N2→N3, ciclo W3 con Crítico, bucle D7, subproceso de archivos en 4 pasos, los 7 pasos del pipeline en orden conciliado). El grafo interno del W3 — llamar cascada, validar con Crítico, reintentar con feedback hasta `MAX_ITER_W3` — se mantiene. Lo único que cambia es qué TAREAS (qué prompts) recibe el W3, no cómo las procesa.

## 2. Los trece factores

### 1. Qué falla

Cuatro síntomas observables en el workspace actual (22 bloques + 15 caches, commit `a6a0b59`):

- **F2 — header con período recortado.** El bloque cuyo primer exchange es del `2026-10-30 14:54` y último del `2026-11-03 02:05` muestra el header `**Período:** 2026-11-03 -> 2026-11-03`. El síntoma es doble: pierde la hora (queda solo la fecha) y muestra el mismo día en ambos extremos aunque el bloque abarca cuatro días distintos.
- **F5 — objetivo con lista de temas.** Cuando el worklog canónico no se puede parsear (cabecera `WORKLOG DEL AGENTE ... — proyecto ...` rota o ausente) y no hay documentación específica, el `03_objetivo_proyecto.md` cae a `Proyecto sobre: contexto_compresion, configuracion_proyecto, ...` — una lista de temas sacada del `tema_a_archivo` del `_metadata.json`, sin declaración de norte, identidad ni evolución.
- **F6 — secciones operativas vacías o genéricas.** D4 dice "No se identifican restricciones explícitas en el tema activo." aunque el Director dio varias. A3 dice "No se identifican errores abiertos en intercambios recientes." aunque hay stack traces en bloques anteriores. A4 repite "El agente respondió al último intercambio..." sin detectar la instrucción pendiente real.
- **Auditoría parcial.** `AuditorWorkspace.auditar_calidad` solo examina `00_estado_actual.md`, `01_indice_recuperacion.md`, `02_decisiones_clave.md`, `03_objetivo_proyecto.md` y (parcialmente) `_metadata.json`. No examina: los bloques temáticos (`bloque_*.md`), los auxiliares (`_responses/bloque_NN_{nombre,decisiones,temas}.txt`), el `_processed_blocks.json`. Si un bloque pierde su RESUMEN o un auxiliar falta, la auditoría no lo detecta y por lo tanto no se encola como `pending_task`.

### 2. Por qué falla

- **F2 — dos causas en `models.py` `ThematicBlock.period_str` (líneas 195-203):**
  - (a) Calcula `first = self.exchanges[0].start_datetime` y `last = self.exchanges[-1].end_datetime` asumiendo que los exchanges están en orden ascendente cronológico. En el workspace real, los exchanges de cada bloque están en orden descendente (bloque_01 = más reciente). Por eso `first` y `last` quedan invertidos o son el mismo día.
  - (b) Aplica `strftime('%Y-%m-%d')` sobre ambos extremos, descartando la hora. El header debería llevar `strftime('%Y-%m-%d %H:%M')` para que el período sea informativo cuando todos los exchanges caen en el mismo día.
- **F5 — `_extraer_objetivo_de_bloques()` en `generation/estado_generator.py` (líneas 1354-1383)** genera la cadena `Proyecto sobre: {temas_str}.` leyendo las claves de `tema_a_archivo` del `_metadata.json`. No hay subagente LLM involucrado. La tercera fuente de la cascada de objetivo (worklog → documentación → bloques) nunca invoca al W3.
- **F6 — `_build_d4`, `_build_a3`, `_build_a4` en `generation/estado_generator.py`:**
  - `_build_d4` (líneas 387-456): cuando hay `launcher`, solo prepara una tarea `RESTRICCIONES_TEMA` vía `ProcesadorIntercambios.procesar(...)` pero devuelve el resultado del regex histórico; el resultado del subagente llega asincrónicamente vía `collect_responses()` después, lo que produce el archivo con la sección D4 en regex-estado hasta la próxima llamada. Si el regex no atrapa nada, devuelve el mensaje vacío genérico.
  - `_build_a3` (líneas 641-709): solo aplica patrones regex (`_ERROR_PATTERNS`) sobre el contenido de los agentes. Si ningún patrón atrapa, devuelve el mensaje vacío.
  - `_build_a4` (líneas 812-889): heurísticas de palabras clave (`_PALABRAS_PENDIENTE`) y casos fijos. Si nada matchea, devuelve "El agente respondió al último intercambio...".
  - Las tres funciones están limitadas al poder expresivo de los patrones regex; ningún subagente LLM interpreta los intercambios cuando los patrones no atrapan.
- **Auditoría parcial — `AuditorWorkspace.auditar_calidad` en `pipeline_auditoria.py` (líneas 254-348):** solo recorre los 4 archivos de recuperación + metadata. `auditar_bloques` (líneas 176-211) verifica RESUMEN + 3 auxiliares pero su salida se usa para `sincronizar_registro` y `auditar_completitud`, no se enruta a `pending_tasks`. `auditar_completitud` junta ambos pero no clasifica las carencias por tipo ni las encola. El pipeline actual las reporta como `deficiencias` (strings sueltos) sin tipo, sin módulo responsable y sin flujo de reintento.
- **Fondo común:** falta un punto único de invocación LLM para tareas de generación distintas del enriquecimiento de bloques. El W3 solo sabe procesar bloques; no tiene una entrada "ejecuta este prompt y devuélveme texto validado" genérica. Por eso F5 y F6 caen a regex/lista-de-temas: no hay forma de pedirle al W3 "léeme estos intercambios y dime las restricciones del Director".

### 3. Dónde falla

| Síntoma | Archivo(s) | Símbolo(s) |
|---|---|---|
| F2 header recortado | `contexto_zai/models.py` | `ThematicBlock.period_str` (líneas 195-203) |
| F5 objetivo con lista de temas | `contexto_zai/generation/estado_generator.py` | `_extraer_objetivo_de_bloques` (1354-1383); cascada de objetivo en `_asegurar_objetivo_proyecto` (1012-1074) |
| F6 D4 vacío | `contexto_zai/generation/estado_generator.py` | `_build_d4` (387-456) |
| F6 A3 vacío | `contexto_zai/generation/estado_generator.py` | `_build_a3` (641-709) |
| F6 A4 genérico | `contexto_zai/generation/estado_generator.py` | `_build_a4` (812-889) |
| Sin entrada W3 genérica | `contexto_zai/pipeline_w3.py` | `CicloW3` (solo `_ciclo_w3` que procesa bloques) |
| Auditoría parcial | `contexto_zai/pipeline_auditoria.py` | `AuditorWorkspace.auditar_calidad` (254-348), `auditar_completitud` (350-374) |
| Sin tipado en pending_tasks | `contexto_zai/pipeline_archivos.py` (escritor del `_pending_tasks.json`), `contexto_zai/pipeline_d7.py` (consumidor del `_pending_tasks.json`) | modelo `SubagentTask` en `models.py` sin campo `tipo` |
| Subproceso de archivos sin invocar W3 para F5/F6 | `contexto_zai/pipeline_archivos.py` | `SubprocesoArchivos._generar_archivos_recuperacion` (50-213) — solo llama al EstadoGenerator directo; el EstadoGenerator a su vez no invoca al W3 para D4/A3/A4/objetivo |

### 4. Cómo reproducirlo

Workspace actual (commit `a6a0b59`) — los pasos se ejecutan en el sandbox Linux del agente y deben ser equivalentes en Windows del Director (NH29):

1. **F2 (período recortado):**
   ```bash
   cd /home/z/my-project/contexto_zai && python -c "
   from models import ThematicBlock, Exchange, Message, MessageRole
   from datetime import datetime, timezone
   m1 = Message(seq=1, role=MessageRole.USER, timestamp=1788482830, content='x')  # 2026-10-30 14:54 UTC aprox
   m2 = Message(seq=2, role=MessageRole.USER, timestamp=1788854700, content='y')  # 2026-11-03 02:05 UTC aprox
   ex1 = Exchange(id=1, director_msg=m1, topic='t', start_timestamp=1788482830, end_timestamp=1788482900)
   ex2 = Exchange(id=2, director_msg=m2, topic='t', start_timestamp=1788854700, end_timestamp=1788854800)
   b = ThematicBlock(filename='b.md'); b.add_exchange(ex1); b.add_exchange(ex2)
   print('actual:', b.period_str)
   # Esperado v7.1: '2026-10-30 14:54 -> 2026-11-03 02:05'
   "
   ```
   Síntoma actual: imprime `2026-10-30 -> 2026-11-03` (sin hora, y dependerá del orden).

2. **F5 (objetivo con lista de temas):** borrar (o renombrar temporalmente) `/home/z/my-project/worklog.md` y ejecutar el subproceso de archivos sobre un workspace sin `03_objetivo_proyecto.md`. El archivo generado dice `Proyecto sobre: contexto_compresion, ...`. Esperado v7.1: una declaración real generada por LLM a partir de los RESUMENES.

3. **F6 (secciones vacías):** en el workspace actual, abrir `00_estado_actual.md` y leer las secciones D4, A3, A4. Confirmar que dicen "No se identifican..." o "El agente respondió...". Esperado v7.1: contenido real (restricciones, errores, siguiente paso) extraído por el LLM.

4. **Auditoría parcial:** ejecutar `AuditorWorkspace.auditar_completitud(workspace_dir)` sobre el workspace actual. Confirmar que devuelve `deficiencias` solo para los 4 archivos principales. Borrar (en un workspace de prueba) un archivo `_responses/bloque_05_temas.txt` y volver a ejecutar: la auditoría actual no reporta la carencia. Esperado v7.1: la carencia aparece como `pending_task` con `tipo="auxiliar_bloque"` (o equivalente) que enruta al W3.

### 5. Qué debe pasar después

**F2 — período con timestamps completos.** `ThematicBlock.period_str` calcula el mínimo y el máximo sobre TODOS los `start_datetime`/`end_datetime` de los exchanges (no sobre posición 0/−1) y los formatea con `strftime('%Y-%m-%d %H:%M')`. El header de cada bloque muestra el rango real con hora, sin depender del orden de los exchanges en la lista.

**F5 — objetivo vía subagente W3.** `_extraer_objetivo_de_bloques` deja de generar `Proyecto sobre: ...`. En su lugar:
- Lee los RESUMENES de todos los bloques del workspace (`bloque_*.md` primera línea `RESUMEN: ...`).
- Invoca al W3 con un prompt que pide al LLM: "Dados los siguientes resúmenes de bloques de un proyecto, redacta el objetivo del proyecto en 4 secciones (G0.A identidad, G0.B norte, G0.C acta de nacimiento + evolución, procedimiento de recuperación)."
- El W3 prepara el prompt, llama a la cascada, valida con el Crítico, reintenta hasta `MAX_ITER_W3` si el Crítico rechaza.
- El subproceso de archivos escribe el resultado en `03_objetivo_proyecto.md` solo la primera vez (criterio v6.20: no sobrescribir si existe).

Las tres funciones de la cascada de objetivo se mantienen:
1. `_extraer_objetivo_de_worklog` (sin cambios).
2. `_extraer_objetivo_de_documentacion` (sin cambios — delega a la 1).
3. `_extraer_objetivo_de_bloques` (cambia: de generar lista de temas a invocar W3).

**F6 — D4/A3/A4 vía subagente W3.** `_build_d4`, `_build_a3`, `_build_a4` mantienen el regex como fallback de backward-compatibilidad (sin launcher), pero cuando hay `launcher`:
- `_build_d4`: invoca al W3 con un prompt que pide: "Lee estos intercambios del tema '{tema}'. Lista las restricciones explícitas que el Director emitió (cosas que prohíbe, exige o prefiere)."
- `_build_a3`: invoca al W3 con un prompt que pide: "Lee estos intercambios. Identifica los errores y problemas técnicos que el agente o el Director discutieron (stack traces, fallos, bloqueos)."
- `_build_a4`: invoca al W3 con un prompt que pide: "Lee estos intercambios. Identifica las instrucciones emitidas por el Director y cuál sería el siguiente paso lógico."
- Cada llamada pasa por el W3 (prepara prompt → cascada → Crítico → reintento). El subproceso de archivos recibe el texto validado y lo escribe en la sección correspondiente del `00_estado_actual.md`.

**Auditoría completa con pending_tasks que enrutan.** `AuditorWorkspace.auditar_calidad` (o un método nuevo `auditar_workspace_completo`) verifica existencia y calidad de:
- Los 4 archivos de recuperación (`00` a `03`) — sin cambios.
- Cada bloque temático (`bloque_*.md`): existence, header `# Bloque temático: ...` o `# Bloque cronológico`, primera línea `RESUMEN: ...` con longitud en rango `RESUMEN_MIN_CHARS`..`RESUMEN_MAX_CHARS`, separador `\n\n---\n\n` entre RESUMEN y contenido, contenido no vacío.
- Cada trío de auxiliares (`_responses/bloque_NN_{nombre,decisiones,temas}.txt`): existence + no vacío + formato esperado (`DECISION: ... | ALCANCE: ...` en decisiones, snake_case en nombre, keywords en temas).
- `_metadata.json`: existence + campos obligatorios (`tema_a_archivo`, `ultimo_timestamp`, `total_exchanges`) + consistencia con bloques físicos.
- `_processed_blocks.json`: existence + todos los bloques físicos representados como `completed` o `pending` + sin entradas huérfanas.

Cada carencia detectada se encola como `pending_task` con:
- `task_id`: identificador estable (`auditar_<tipo>_<bloque_id>` o `auditar_<tipo>`).
- `purpose`: descripción legible.
- `prompt`: prompt completo listo para que el módulo responsable lo ejecute.
- `context`: diccionario con `workspace_dir`, `bloque_id` (si aplica), `tipo` (la clave de enrutamiento).
- `tipo`: el campo que enruta. Valores posibles:
  - `"auxiliar_bloque"` — falta un `_responses/bloque_NN_*.txt` → enruta al W3 (re-enriquecer el bloque).
  - `"resumen_bloque"` — RESUMEN ausente o fuera de rango → enruta al W3 (re-enriquecer el bloque).
  - `"header_bloque"` — header mal formado → enruta al subproceso de archivos (regenerar bloque físico).
  - `"contenido_bloque"` — bloque vacío o sin separador → enruta al subproceso de archivos (regenerar bloque físico).
  - `"metadata"` — `_metadata.json` desactualizado o inconsistente → enruta al subproceso de archivos (regenerar metadata + índice).
  - `"processed_blocks"` — `_processed_blocks.json` desactualizado → enruta a `AuditorWorkspace.sincronizar_registro`.
  - `"archivo_recuperacion_00"`, `"_01"`, `"_02"`, `"_03"` — carencia en un archivo de recuperación → enruta al subproceso de archivos (regenerar el archivo específico).
  - `"objetivo_proyecto"` — `03` con `Proyecto sobre:` o placeholders → enruta al subproceso de archivos → W3 (F5).
  - `"seccion_estado"` — sección D4/A3/A4 vacía → enruta al subproceso de archivos → W3 (F6).

El campo `tipo` es la ÚNICA vía de enrutamiento. La auditoría NO llama directamente al módulo responsable. El consumidor del `_pending_tasks.json` (típicamente el bucle D7 o el handler `/collect-responses`) lee `tipo` y despacha al módulo correcto. **P1 conciliado: la auditoría detecta, el pending_task enruta.**

**P2 conciliado (atraviesa F5 y F6):** el subproceso de archivos (`SubprocesoArchivos._generar_archivos_recuperacion`) ejecuta cada paso. Cuando un paso necesita LLM:
1. El subproceso prepara el contexto (intercambios, RESUMENES, etc.).
2. El subproceso llama a `CicloW3.ejecutar_subagente_generacion(prompt, contexto, tipo_validador)` — un nuevo método genérico del W3.
3. El W3 prepara el prompt, llama a la cascada (`CascadaAccesoLLM`), valida con el Crítico (un validador específico por `tipo_validador`), reintenta hasta `MAX_ITER_W3` si el Crítico rechaza.
4. El W3 devuelve el texto validado al subproceso.
5. El subproceso escribe el resultado en el archivo correspondiente.

El subproceso NO accede al LLM directamente. Toda llamada LLM pasa por el W3. Toda llamada al LLM desde el W3 pasa por la cascada. Toda respuesta del LLM se valida con el Crítico antes de devolverse.

### 6. Qué no se toca (factor 6 de protección)

- **El grafo de flujo de la cascada** (N1 Worker Bun → N2 Subagent Proxy → N3 Subagentes del agente CZAI) — sin cambios.
- **El grafo de flujo del ciclo W3** (llamada cascada → validación Crítico → reintento con feedback hasta `MAX_ITER_W3`) — sin cambios. Lo único que cambia es la firma de entrada: el W3 acepta una tarea genérica de generación además de una tarea de enriquecimiento de bloque.
- **El grafo de flujo del bucle D7** (detectar incompletos → construir pending_task → ejecutar obligatorias → re-auditar) — sin cambios.
- **El grafo de flujo del subproceso de archivos** (4 pasos: estado → decisiones → índice → objetivo) — sin cambios en el orden ni en la responsabilidad. Los pasos pueden invocar al W3 internamente, pero el orden y la escritura en disco siguen siendo del subproceso.
- **Los 7 pasos del pipeline** en el orden conciliado (auditar, generar bloques, cascada, pending task, subproceso archivos, auditar final, D7) — sin cambios.
- **La API pública** de `ContextoPipeline` (`run`, `ampliar_contexto`, `collect_responses`, `query_context`, `status`, `export_context`, `import_context`) — sin cambios en firma.
- **Los 4 archivos de recuperación** mantienen nombre y propósito (`00_estado_actual.md`, `01_indice_recuperacion.md`, `02_decisiones_clave.md`, `03_objetivo_proyecto.md`).
- **El modelo `SubagentTask`** mantiene su estructura actual; el campo `tipo` se añade como opcional con default `""` para no romper llamadores existentes (backward compatibility).
- **El `PROMPT_FUSIONADO_W1W2W3`** en `pipeline_w3.py` — sin cambios. Sigue siendo el prompt del enriquecimiento de bloques. Los nuevos prompts de F5 y F6 son constantes nuevas, no reemplazan el existente.
- **Las implementaciones concretas de Zai** (`platforms/zai/*`) — sin cambios. v7.1 no toca la abstracción de plataforma.
- **Los mini-servicios** (`worker-cascade`, `subagent-proxy`, `pipeline-daemon`, `jwt-bridge`, `task-bridge`) — sin cambios.
- **El comportamiento de `EstadoGenerator._build_d2`, `_build_d3`, `_build_a1`, `_build_a2`** — sin cambios. Solo se toca D4, A3, A4 (lo conciliado).
- **El comportamiento de `_extraer_objetivo_de_worklog` y `_extraer_objetivo_de_documentacion`** — sin cambios. Solo se toca la tercera fuente (`_extraer_objetivo_de_bloques`).

### 7. Precondiciones

1. Workspace actual con 22 bloques + 15 caches (commit `a6a0b59`) — para evidencia con datos reales.
2. v7.0 implementada: los 5 módulos (`pipeline_cascada.py`, `pipeline_w3.py`, `pipeline_d7.py`, `pipeline_archivos.py`, `pipeline_auditoria.py`) existen y exportan sus clases concretas.
3. `platforms/` con las 4 interfaces abstractas + 4 implementaciones Zai funcionando.
4. `CicloW3` expone `_ciclo_w3` (privado, para bloques) — v7.1 añade un método público `ejecutar_subagente_generacion` para tareas de generación genéricas.
5. `SubagentTask` modelo Pydantic existe en `models.py`.
6. `SubagentLauncher` / `ProcesadorIntercambios` disponible para que `EstadoGenerator` pueda invocar al W3 (ya llega por constructor en v7.0).
7. `MAX_ITER_W3=5` constante en `config.py` — v7.1 la reutiliza para F5 y F6.
8. Confirmación del Director de que la auditoría ampliada no rompe el flujo existente: las pending_tasks nuevas con `tipo` son compatibles con el bucle D7 actual.

### 8. Invariantes

(a) Todo acceso al LLM se hace usando la cascada (N1 → N2 → N3). El subproceso de archivos no llama al LLM directamente; el W3 no llama al LLM directamente; ambos pasan por la cascada.

(b) El W3 valida con el Crítico después de que la cascada devuelve respuesta. Esto aplica tanto al enriquecimiento de bloques (existente) como a las nuevas tareas de F5 y F6 (conciliación v7.1).

(c) Los 7 pasos del pipeline se ejecutan en orden conciliado. v7.1 no añade ni quita pasos.

(d) La auditoría detecta; las pending_tasks enrutan; el módulo responsable ejecuta. La auditoría NUNCA ejecuta la corrección directamente (P1 conciliado).

(e) El subproceso de archivos escribe; el W3 produce. El subproceso NUNCA accede al LLM directamente (P2 conciliado).

(f) El campo `tipo` de las pending_tasks es la ÚNICA vía de enrutamiento. Sin `tipo`, una pending_task no se despacha.

(g) El modelo `SubagentTask` añade `tipo` como campo opcional sin romper a los llamadores existentes que no lo pasan.

(h) Los grafos de flujo internos de cascada, W3, D7 y subproceso de archivos se mantienen. v7.1 solo añade entradas/salidas, no cambia la topología.

### 9. Impacto colateral

- **Auditoría más estricta puede generar muchas pending_tasks en el workspace actual.** El workspace actual (commit `a6a0b59`) tiene carencias que la auditoría v7.0 no detecta. La primera corrida de la auditoría v7.1 puede detectar deficiencias en bloques, auxiliares, metadata, etc. **Mitigación:** las pending_tasks se encolan y el D7 las procesa iterativamente (`MAX_ITER_W3` por tarea); no se rompe nada, solo se hace visible lo que ya estaba roto.
- **F5 y F6 aumentan el número de llamadas LLM.** Antes de v7.1, el `00_estado_actual.md` y el `03_objetivo_proyecto.md` se generaban sin LLM (regex/lista de temas). v7.1 añade hasta 4 llamadas LLM controladas (objetivo, D4, A3, A4). **Mitigación:** cada llamada pasa por la cascada con su lógica N1→N2→N3, lo que implica que solo las que realmente necesitan N3 consumen pending_tasks del agente CZAI. Las que resuelve N1 o N2 no aumentan la carga del agente.
- **Cambio de firma del W3.** `CicloW3` añade un método público `ejecutar_subagente_generacion`. Los llamadores existentes (`_ciclo_w3` para bloques) no cambian. **Mitigación:** el método nuevo no rompe la API existente.
- **Cambio del modelo `SubagentTask`.** Se añade el campo `tipo` (opcional, default `""`). Los llamadores existentes (`pipeline_archivos.py`, `pipeline_d7.py`) que no lo pasan siguen funcionando. **Mitigación:** el campo es opcional; los nuevos llamadores lo pasan.
- **El header de los bloques cambia.** El header ahora incluye hora. Cualquier test que dependa del formato `YYYY-MM-DD -> YYYY-MM-DD` se rompe. **Mitigación:** revisar tests existentes y actualizar las aserciones.
- **El `03_objetivo_proyecto.md` regenerado.** Si se borra el archivo actual y se re-genera con F5, el contenido cambia de `Proyecto sobre: ...` a una declaración real. Si el Director ya editó el archivo manualmente, no se sobrescribe (criterio v6.20 preservado). **Mitigación:** el subproceso solo genera si no existe; el Director mantiene la última palabra sobre el archivo.

### 10. Severidad

**Alta.** Sin F2, el header de los bloques es engañoso (mismo día en ambos extremos) y la hora se pierde. Sin F5 y F6, el `00_estado_actual.md` y el `03_objetivo_proyecto.md` no reflejan el contexto real del proyecto; el agente que se recupera lee mensajes vacíos donde debería haber restricciones, errores y siguiente paso. Sin la auditoría ampliada, las carencias en bloques y auxiliares no se detectan y el pipeline cierra con archivos rotos. Los tres son bloqueadores para que el sistema de recuperación cumpla su propósito.

### 11. Evidencia

- **F2:** código en `models.py:195-203` mostrando `first = self.exchanges[0]` y `strftime('%Y-%m-%d')`. Workspace actual: cualquier `bloque_*.md` muestra el header con período sin hora.
- **F5:** código en `estado_generator.py:1354-1383` mostrando `f"Proyecto sobre: {temas_str}."`. Workspace actual: `03_objetivo_proyecto.md` contiene `Proyecto sobre: contexto_compresion, configuracion_proyecto, ...` (antes de que el subproceso v7.0 reemplazara placeholders; si se borra y se regenera, vuelve a salir).
- **F6:** código en `estado_generator.py:387-456` (`_build_d4`), `641-709` (`_build_a3`), `812-889` (`_build_a4`) mostrando los regex y los mensajes de fallback. Workspace actual: `00_estado_actual.md` con secciones D4, A3, A4 diciendo "No se identifican...".
- **Auditoría parcial:** código en `pipeline_auditoria.py:254-348` mostrando que `auditar_calidad` solo recorre los 4 archivos. `auditar_bloques` (176-211) verifica RESUMEN + auxiliares pero su salida no se encola como pending_tasks con tipo.
- **Subproceso de archivos sin invocar W3 para F5/F6:** código en `pipeline_archivos.py:50-213` mostrando que llama al `EstadoGenerator` directo sin pasar por el W3 para D4/A3/A4/objetivo.
- **W3 sin entrada genérica:** código en `pipeline_w3.py:89-551` mostrando que `CicloW3` solo expone `_ciclo_w3` (privado) que recibe un `bloque`; no hay método público para tareas de generación genéricas.

### 12. Antecedentes

- v7.0 cerró la modularización y la abstracción de plataforma; los 4 puntos de v7.1 son la siguiente capa de calidad sobre esa base.
- v6.19 F4 concilió la cascada de objetivo (worklog → documentación → bloques) pero la tercera fuente quedó como lista de temas. v7.1 la promueve a LLM vía W3.
- v4.0 introdujo D4/A3/A4 con regex como solución inicial; el `launcher` se añadió para D4 pero solo prepara tareas asincrónicas. v7.1 los unifica bajo el W3 síncrono.
- v6.13 F3 introdujo `AuditorWorkspace` con `auditar_bloques`, `auditar_metadata`, `auditar_calidad`. v7.0 amplió `auditar_calidad` (F1-F7). v7.1 amplía a todo el workspace y añade el campo `tipo` a las pending_tasks para que enruten solas.
- El bug del header con período recortado fue detectado al revisar el workspace actual: los headers decían `2026-11-03 -> 2026-11-03` cuando el bloque abarcaba 4 días. La causa raíz (orden descendente + sin hora) se diagnosticó al leer `models.py:195-203`.
- Conciliación previa: P1 (auditoría detecta, pending_task enruta) y P2 (subproceso invoca W3, W3 llama cascada, subproceso escribe) son los principios operativos que atraviesan los cuatro puntos.

### 13. Alternativas descartadas

- **(a) F2 solo sumando la hora sin tocar el orden.** Descartada: el bug es doble (sin hora + orden mal asumido). Si solo se añade la hora, el caso del header `2026-11-03 02:05 -> 2026-11-03 02:05` (mismo exchange en ambos extremos por orden invertido) sigue siendo erróneo. La solución completa usa `min()` y `max()` sobre los timestamps para no depender del orden.
- **(b) F5 generando el objetivo desde el worklog únicamente, eliminando la tercera fuente.** Descartada: el Director concilió que las tres funciones se mantienen (worklog, documentación, bloques). La tercera cambia de regex a W3, no se elimina. Esto preserva la cascada cuando el worklog no está disponible.
- **(c) F6 haciendo una sola llamada LLM que genere D4+A3+A4 juntos.** Descartada: una sola llamada con tres secciones reduce la calidad de cada sección (el LLM atiende peor tres tareas que una) y dificulta la validación del Crítico (un validador por sección es más estricto). v7.1 mantiene las tres llamadas separadas, cada una con su validador.
- **(d) F6 eliminando el regex de backward compatibility.** Descartada: el regex sigue siendo útil cuando no hay launcher (caso de tests unitarios sin W3 disponible). v7.1 lo preserva como fallback.
- **(e) Auditoría que ejecuta las correcciones directamente.** Descartada por P1 conciliado: la auditoría detecta, el pending_task enruta. Si la auditoría corrije, se viola la separación de responsabilidades y se pierde la trazabilidad del D7.
- **(f) Auditoría sin campo `tipo`, encolando strings.** Descartada: sin `tipo`, el consumidor del `_pending_tasks.json` no sabe a qué módulo despachar. v7.1 añade `tipo` como campo obligatorio en las pending_tasks nuevas (opcional en el modelo para no romper llamadores existentes).
- **(g) Subproceso de archivos accediendo al LLM directo para F5/F6.** Descartada por P2 conciliado: el subproceso no toca el LLM; siempre vía W3. Esto preserva la invariante (a) de que toda llamada LLM pasa por la cascada, validada por el Crítico.
- **(h) Reemplazar el `PROMPT_FUSIONADO_W1W2W3` por un prompt único para todo.** Descartada: el prompt fusionado es para enriquecer bloques (devuelve JSON con resumen/nombre/decisiones/temas). F5 y F6 devuelven texto natural con estructuras distintas. Mezclarlos rompería el validador. v7.1 añade prompts nuevos, no reemplaza el existente.

## 3. Tabla de alcance

### Archivos nuevos

Ninguno. v7.1 NO crea archivos nuevos: aprovecha la modularización de v7.0. Todos los cambios viven en archivos ya existentes. Esto preserva la invariante de no-expandir el perímetro innecesariamente (NH18, NH23).

> Excepción: si la implementación decide separar los nuevos prompts de F5/F6 en un módulo dedicado (`generation/prompts_w3.py` o similar), esa decisión es de arquitectura menor (NH22) y queda a criterio del agente que implemente. No es obligatorio.

### Archivos modificados

| Archivo | Cambios quirúrgicos |
|---|---|
| `contexto_zai/models.py` | (F2) `ThematicBlock.period_str` (líneas 195-203): usar `min()` y `max()` sobre los `start_datetime` y `end_datetime` de todos los exchanges, formatear con `%Y-%m-%d %H:%M`. (Auditoría) `SubagentTask`: añadir campo `tipo: str = ""` con default vacío. |
| `contexto_zai/generation/estado_generator.py` | (F5) `_extraer_objetivo_de_bloques` (1354-1383): reemplazar la generación de `Proyecto sobre: ...` por invocación a `CicloW3.ejecutar_subagente_generacion(prompt=..., contexto={resumenes}, tipo_validador="objetivo")`. (F6) `_build_d4` (387-456), `_build_a3` (641-709), `_build_a4` (812-889): cuando hay `launcher`, invocar al W3 con prompt específico y validador; usar el resultado del W3 como contenido de la sección. Mantener el regex como fallback si no hay launcher. (Imports) añadir import de `CicloW3` desde `pipeline_w3` (lazy import dentro del método para evitar dependencia circular). |
| `contexto_zai/pipeline_w3.py` | (F5+F6) Añadir método público `ejecutar_subagente_generacion(prompt: str, contexto: dict, tipo_validador: str, llm: Optional[PlatformLLM] = None) -> str` en `CicloW3`. Flujo interno: preparar prompt → llamar `CascadaAccesoLLM` → validar con Crítico (selector por `tipo_validador`) → reintento hasta `MAX_ITER_W3` con feedback → devolver texto validado. Añadir las constantes de prompt nuevas: `PROMPT_OBJETIVO_DESDE_RESUMENES`, `PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES`. Añadir las funciones validadoras: `_validar_objetivo_critico`, `_validar_d4_critico`, `_validar_a3_critico`, `_validar_a4_critico`. No tocar `PROMPT_FUSIONADO_W1W2W3` ni `_ciclo_w3`. |
| `contexto_zai/pipeline_auditoria.py` | (Auditoría) Ampliar `auditar_calidad` o añadir `auditar_workspace_completo` que recorra: bloques (header, RESUMEN, separador, contenido), auxiliares (`_responses/bloque_NN_{nombre,decisiones,temas}.txt`), metadata (campos + consistencia), processed_blocks. Cada carencia se encola como dict con `task_id`, `purpose`, `prompt`, `context`, `tipo`. Ampliar `auditar_completitud` para incluir las nuevas pending_tasks. No tocar `auditar_bloques` (sigue siendo la base para `sincronizar_registro`). No tocar `ProgressMonitor`. |
| `contexto_zai/pipeline_archivos.py` | (P2) En `_generar_archivos_recuperacion`, los pasos que necesitan LLM (EstadoGenerator con launcher, _reemplazar_placeholders_objetivo cuando hay que generar objetivo) delegan al W3 vía el EstadoGenerator, no acceden al LLM directo. Sin cambios estructurales: el subproceso sigue llamando a `EstadoGenerator.generate()` y este a su vez invoca al W3 internamente. El subproceso sigue escribiendo el archivo en disco. No tocar `_consolidar_decisiones_llm`, `_regenerar_indice_tras_enriquecimiento`, `_normalizar_bloques_externos`, `_regenerar_sintesis_contexto`, `_reemplazar_placeholders_objetivo` (estas no necesitan LLM nuevo). |
| `contexto_zai/pipeline_d7.py` | (Enrutamiento) El bucle D7 consume `_pending_tasks.json` y despacha por `tipo`. Añadir tabla de enrutamiento `TIPO_A_MODULO` que mapea cada `tipo` al módulo responsable. No tocar el grafo del bucle D7 (detectar → construir → ejecutar → re-auditar). |
| `contexto_zai/config.py` | (Constantes) Añadir `MAX_ITER_W3` ya existe; reutilizar. Añadir constantes de prompts y validadores solo si se escogen al archivo de constantes (opcional: pueden vivir en `pipeline_w3.py`). Sin hardcoding de valores que deban ser configurables (NH21). |

### Archivos eliminados

Ninguno. v7.1 no elimina archivos.

### Archivos de cierre

- `/home/z/my-project/worklog.md` — entrada de sesión con cierre formal v7.1 (al final del elemento I, no ahora).
- `/home/z/my-project/contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.md` — esta especificación.
- `/home/z/my-project/contexto_zai/Documentos/plan_refactorizacion_v7.1.md` — el plan (a emitir por el subagente P).

## 4. Criterios de aceptación verificables

> Todos los criterios son grep/test/diff ejecutables en ambos entornos (NH29). Cada criterio incluye el comando de verificación.

### F2 — Período del header con timestamps completos

- **F2.1.** `grep` en `models.py` confirma que `ThematicBlock.period_str` usa `min(...)` y `max(...)` sobre los timestamps de los exchanges, no indexación `[0]`/`[-1]`.
  ```bash
  grep -nE "min\(.*start_datetime|max\(.*end_datetime" contexto_zai/models.py
  ```
- **F2.2.** `grep` en `models.py` confirma el formato `%Y-%m-%d %H:%M` en `period_str`.
  ```bash
  grep -nE "strftime\(['\"]%Y-%m-%d %H:%M['\"]\)" contexto_zai/models.py
  ```

  > Enmienda v7.1.1: el grep acepta comillas simples o dobles para no fallar ante código Python equivalente (GH-07 robustez).
- **F2.3.** Test ejecutable: construir un `ThematicBlock` con dos exchanges de fechas y horas distintas (en orden descendente) y verificar que `period_str` devuelve `"YYYY-MM-DD HH:MM -> YYYY-MM-DD HH:MM"` con los valores correctos en ambos extremos.
  ```bash
  cd contexto_zai && python -m tests.test_period_str_v71
  ```
- **F2.4.** En el workspace actual, abrir cualquier `bloque_*.md` y verificar que el header `**Período:**` muestra fecha+hora y los dos extremos son distintos cuando el bloque abarca más de un día.

### F5 — Objetivo del proyecto vía subagente W3

- **F5.1.** `grep` en `estado_generator.py` confirma que `_extraer_objetivo_de_bloques` invoca a `CicloW3.ejecutar_subagente_generacion` (no genera `Proyecto sobre:`).
  ```bash
  grep -nE "CicloW3\.ejecutar_subagente_generacion|_extraer_objetivo_de_bloques" contexto_zai/generation/estado_generator.py
  ```
- **F5.2.** `grep` en `estado_generator.py` confirma que la cadena `Proyecto sobre:` ya no se genera en `_extraer_objetivo_de_bloques` (puede aparecer en comentarios históricos, no en código activo).
  ```bash
  grep -nE 'f?"Proyecto sobre:' contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: 0 coincidencias en código activo (solo en comentarios docstring).
- **F5.3.** `grep` en `pipeline_w3.py` confirma que existe `PROMPT_OBJETIVO_DESDE_RESUMENES` y `_validar_objetivo_critico`.
  ```bash
  grep -nE "PROMPT_OBJETIVO_DESDE_RESUMENES|_validar_objetivo_critico" contexto_zai/pipeline_w3.py
  ```
- **F5.4.** Test ejecutable: con workspace real sin `03_objetivo_proyecto.md` y sin worklog parseable, ejecutar el subproceso de archivos. El `03` generado contiene una declaración real (4 secciones G0.A/G0.B/G0.C/procedimiento), no `Proyecto sobre:`.
  ```bash
  cd contexto_zai && python -m tests.test_objetivo_via_w3_v71
  ```
- **F5.5.** `grep` en `pipeline_archivos.py` confirma que el paso 4 (objetivo) no accede al LLM directamente (no hay `urllib`, `requests`, ni `ZaiLLM().call()` fuera del W3).
  ```bash
  grep -nE "urllib|requests\.post|ZaiLLM\(\)\.call" contexto_zai/pipeline_archivos.py
  ```
  Resultado esperado: 0 coincidencias nuevas (las existentes de v7.0 son del paso de placeholders, no se añaden nuevas).

### F6 — Secciones D4/A3/A4 vía subagente W3

- **F6.1.** `grep` en `estado_generator.py` confirma que `_build_d4`, `_build_a3`, `_build_a4` invocan a `CicloW3.ejecutar_subagente_generacion` cuando hay `launcher`.
  ```bash
  grep -nE "_build_d4|_build_a3|_build_a4|CicloW3\.ejecutar_subagente_generacion" contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: cada `_build_*` tiene una rama `if self._launcher is not None:` que invoca al W3.
- **F6.2.** `grep` en `pipeline_w3.py` confirma que existen `PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES` y sus validadores `_validar_d4_critico`, `_validar_a3_critico`, `_validar_a4_critico`.
  ```bash
  grep -nE "PROMPT_(D4|A3|A4)_|_validar_(d4|a3|a4)_critico" contexto_zai/pipeline_w3.py
  ```
- **F6.3.** Test ejecutable: con workspace real, regenerar `00_estado_actual.md` y verificar que las secciones D4, A3, A4 contienen texto real extraído (no los mensajes `No se identifican...` ni `El agente respondió...`).
  ```bash
  cd contexto_zai && python -m tests.test_secciones_estado_via_w3_v71
  ```
- **F6.4.** `grep` en `estado_generator.py` confirma que el regex de fallback se preserva (backward compatibility cuando no hay launcher).
  ```bash
  grep -nE "patterns\s*=|_ERROR_PATTERNS|_PALABRAS_PENDIENTE" contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: las constantes siguen existiendo.

### Auditoría completa con pending_tasks que enrutan

- **AUD.1.** `grep` en `pipeline_auditoria.py` confirma que existe `auditar_workspace_completo` (o que `auditar_calidad` amplía su recorrido a bloques, auxiliares, metadata, processed_blocks).
  ```bash
  grep -nE "auditar_workspace_completo|auditar_bloques|auditar_auxiliares|auditar_metadata|auditar_processed_blocks" contexto_zai/pipeline_auditoria.py
  ```
- **AUD.2.** `grep` en `pipeline_auditoria.py` confirma que las carencias se encolan como dicts con campo `tipo`.
  ```bash
  grep -nE '"tipo":|tipo=|tipo_a_modulo' contexto_zai/pipeline_auditoria.py
  ```
- **AUD.3.** `grep` en `models.py` confirma que `SubagentTask` tiene el campo `tipo`.
  ```bash
  grep -nE "tipo:\s*str\s*=\s*\"\"" contexto_zai/models.py
  ```
- **AUD.4.** `grep` en `pipeline_d7.py` confirma que existe la tabla de enrutamiento `TIPO_A_MODULO` (o función equivalente) que despacha por `tipo`.
  ```bash
  grep -nE "TIPO_A_MODULO|despachar_por_tipo|enrutar_por_tipo" contexto_zai/pipeline_d7.py
  ```
- **AUD.5.** Test ejecutable: en un workspace de prueba con deficiencias inducidas (borrar un `_responses/bloque_05_temas.txt`, borrar el RESUMEN de un bloque, corromper el `_metadata.json`), ejecutar `AuditorWorkspace.auditar_workspace_completo` y verificar que devuelve pending_tasks con `tipo` correcto para cada deficiencia.
  ```bash
  cd contexto_zai && python -m tests.test_auditoria_completa_v71
  ```
- **AUD.6.** Test ejecutable: las pending_tasks generadas por la auditoría son consumidas por el D7 y despachadas al módulo correcto. Verificar que cada `tipo` produce la llamada esperada al módulo responsable (W3 para `auxiliar_bloque`/`resumen_bloque`, subproceso de archivos para `header_bloque`/`contenido_bloque`/`metadata`/`archivo_recuperacion_*`, etc.).
  ```bash
  cd contexto_zai && python -m tests.test_enrutamiento_pending_tasks_v71
  ```
- **AUD.7.** `grep` en `pipeline_auditoria.py` confirma que la auditoría NO llama directamente a los módulos responsables (no hay llamadas a `CicloW3`, `SubprocesoArchivos`, etc. dentro de `auditar_*`).
  ```bash
  grep -nE "CicloW3\.|SubprocesoArchivos\.|EstadoGenerator\(" contexto_zai/pipeline_auditoria.py
  ```
  Resultado esperado: 0 coincidencias (P1 conciliado: la auditoría detecta, no ejecuta).

### P2 — Subproceso invoca W3, no accede al LLM directo

- **P2.1.** `grep` en `pipeline_archivos.py` confirma que cuando el subproceso necesita LLM (pasos que tocan `00` y `03`), lo hace vía el `EstadoGenerator` con launcher (que a su vez invoca al W3), no por llamadas directas.
  ```bash
  grep -nE "EstadoGenerator\(|launcher=|CicloW3\." contexto_zai/pipeline_archivos.py
  ```
- **P2.2.** `grep` en `pipeline_archivos.py` confirma que no hay llamadas directas a `CascadaAccesoLLM`, `urllib`, `requests.post`, o `ZaiLLM().call()` nuevas.
  ```bash
  grep -nE "CascadaAccesoLLM\(|urllib\.request|requests\.post|ZaiLLM\(\)\.call" contexto_zai/pipeline_archivos.py
  ```
  Resultado esperado: 0 coincidencias nuevas (las existentes en v7.0 son del paso de placeholders, se mantienen).

### Cierre

- **E1.** Existe entrada en el worklog para la sesión con el cierre formal v7.1 (al final del elemento I).
- **E2.** Existen spec v7.1 y plan v7.1 en `Documentos/`.
- **E3.** El diff entre el repositorio actualizado y la entrega es cero (verificación del script de entrega).
- **E4.** El veredicto JSON del Gauntlet no tiene items fallados (cada criterio de esta spec se verifica individualmente).

### Portabilidad NH29

- **P29.1.** Todos los imports son relativos al paquete `contexto_zai/` o usan auto-config de `sys.path` (patrón ya existente en `estado_generator.py` líneas 32-53). Sin rutas absolutas hardcodeadas.
- **P29.2.** Las rutas a archivos del workspace usan `pathlib.Path` con separadores portátiles (ya existente).
- **P29.3.** Todos los archivos se escriben con `encoding="utf-8"` explícito (ya existente).
- **P29.4.** Fines de línea: los archivos Python se entregan con LF (sin CRLF). El script de entrega normaliza.
- **P29.5.** Las sentencias de prueba (comandos `python -m tests.test_*`) son ejecutables en Windows y Linux. Los tests no usan comandos exclusivos de un entorno.
- **P29.6.** Ningún comando del baremo depende de herramientas solo disponibles en un entorno (`grep` está disponible en ambos vía Git Bash en Windows; alternativamente, `findstr` es el equivalente nativo).

## 5. Principios conciliados que se respetan

- **P1.** La auditoría detecta; las pending_tasks enrutan; el módulo responsable ejecuta. La auditoría NO ejecuta.
- **P2.** El subproceso invoca al W3 cuando necesita LLM; el W3 llama a la cascada y valida con el Crítico; el subproceso escribe. El subproceso NO accede al LLM directo.
- **P3.** Los 7 pasos del pipeline se ejecutan en orden conciliado.
- **P4.** La cascada es acceso al LLM. El W3 la usa. El subproceso de archivos usa el W3. No se mezclan.
- **P5.** El grafo de flujo de cada subproceso se mantiene. v7.1 solo añade entradas/salidas, no cambia la topología.
- **P6.** Worklog se actualiza al cierre de cada elemento del DCEPI, no todo al final.
- **P7.** Cambios quirúrgicos, no reescribir archivos completos (NH18). v7.1 no crea archivos nuevos; modifica los existentes con edits puntuales.
- **P8.** Sin hardcoding (NH21). Los prompts y validadores son constantes de módulo, no strings inline. Los `tipo` de pending_tasks son constantes, no strings mágicos.
- **P9.** Datos reales, no mocks ni fallbacks para validar (NH25). Los tests F5.4, F6.3, AUD.5, AUD.6 se ejecutan con el workspace real del commit `a6a0b59`.

## 6. Lo que se mantiene fuera del alcance (va a re-conciliación C1 si se detecta)

- **Integración concreta con MB** (la app web que provee LLM a múltiples apps). Mencionada en v7.0 §6 como pendiente para v7.1, pero no fue parte de la conciliación cerrada para v7.1. Si se detecta oportunidad de integrar MB en F5/F6 (porque la cascada N1→N2→N3 podría simplificarse con MB), NO se implementa; se explica para re-conciliación.
- **Eliminación efectiva de los defaults Zai en mini-servicios.** v7.0 los dejó intactos. v7.1 no los toca. Si MB se integra en el futuro, esta eliminación va en esa versión.
- **Refactor del `EstadoGenerator._build_g0_b` (síntesis del contexto).** Ya fue arreglado en v7.0 (D11). Si se detecta que la síntesis se desactualiza tras F6, NO se toca; se explica para re-conciliación.
- **Cambios en `DecisionesGenerator` o `IndiceGenerator`.** No están en la conciliación v7.1. Si se detecta que sus salidas empeoran por los cambios de F5/F6, NO se tocan; se explica para re-conciliación.
- **Cambios en el `SubagentLauncher` / `ProcesadorIntercambios`.** v7.1 los reutiliza sin modificar. Si se detecta que necesitan interfaz nueva, NO se hace; se explica para re-conciliación.
- **Cambios en el `Exchange` o `Message` modelos.** v7.1 no toca los modelos de intercambio. Si se detecta que el `start_datetime`/`end_datetime` deberían ser timezone-aware en vez de UTC fijo, NO se hace; se explica para re-conciliación.

## 7. Panel de checkmarks R29 (lenguaje natural del Director)

> Cada checkmark se redacta en lenguaje natural, sin jerga técnica. El detalle técnico (rutas, símbolos, comandos) queda en el worklog como evidencia (R29 punto 7). El panel se actualiza al cierre de cada elemento; esta es la base del elemento E.

### Panel E — Especificación v7.1

- [x] **¿Qué falla hoy y no puede seguir así?** — Sí: los headers de los bloques pierden la hora y se ven mal cuando los intercambios no están en orden; el objetivo del proyecto cae a una lista de temas genérica cuando no hay worklog; las secciones de restricciones, errores y siguiente paso del estado actual dicen "no se identifican..." aunque sí los hay; y la auditoría no revisa todos los archivos del workspace, así que carencias reales pasan desapercibidas. (Evidencia: sección §2.1 de esta spec.)
- [x] **¿Por qué falla (causa raíz, no síntoma)?** — Sí: el cálculo del período asume un orden que no es el real y descarta la hora; la tercera fuente del objetivo no invoca al LLM sino que arma una lista; las secciones operativas se construyen con patrones fijos y mensajes vacíos cuando los patrones no atrapan; y la auditoría está acotada a los 4 archivos principales sin encolar carencias con tipo que enruten al módulo responsable. (Evidencia: §2.2.)
- [x] **¿Dónde falla (qué archivos y símbolos)?** — Sí: listado en §2.3 con archivo, símbolo y línea. (Evidencia: §2.3.)
- [x] **¿Cómo lo reproduzco yo (el Director) si quiero verlo?** — Sí: cuatro pasos ejecutables en §2.4, uno por síntoma, sobre el workspace actual. (Evidencia: §2.4.)
- [x] **¿Qué debe pasar después de implementar v7.1?** — Sí: cuatro objetivos concretos en §2.5 — header con hora y orden correcto, objetivo generado por subagente que lee los resúmenes, secciones operativas con contenido real, y auditoría completa que encola carencias con tipo que enruta solo al módulo responsable. (Evidencia: §2.5.)
- [x] **¿Qué NO se toca (perímetro protegido)?** — Sí: listado en §2.6 — los flujos internos de cascada, W3, D7, subproceso de archivos y los 7 pasos del pipeline; la API pública; los nombres de los 4 archivos de recuperación; las implementaciones de plataforma; los mini-servicios; las secciones D2/D3/A1/A2 del estado; las dos primeras fuentes del objetivo. (Evidencia: §2.6.)
- [x] **¿Qué necesito para empezar (precondiciones)?** — Sí: 8 precondiciones en §2.7 — workspace actual, v7.0 implementada, módulos y abstracciones en su sitio, launcher disponible, etc. (Evidencia: §2.7.)
- [x] **¿Qué no puede cambiar durante la implementación (invariantes)?** — Sí: 8 invariantes en §2.8 — toda llamada LLM por la cascada, W3 valida con Crítico, orden de los 7 pasos, auditoría detecta pero no ejecuta, subproceso escribe pero no toca el LLM, tipo es la única vía de enrutamiento, etc. (Evidencia: §2.8.)
- [x] **¿Qué puede romperse (impacto colateral) y cómo se mitiga?** — Sí: 6 impactos en §2.9 con su mitigación — auditoría más estricta puede generar muchas pending_tasks, más llamadas LLM, cambio de firma del W3, cambio del modelo de tarea, headers que cambian, objetivo regenerado. (Evidencia: §2.9.)
- [x] **¿Qué tan grave es (severidad)?** — Sí: alta, justificada en §2.10. (Evidencia: §2.10.)
- [x] **¿Qué evidencia respalda cada afirmación?** — Sí: listado en §2.11 con referencias a líneas de código y estado del workspace. (Evidencia: §2.11.)
- [x] **¿De dónde viene esto (antecedentes)?** — Sí: en §2.12, referencia a v7.0, v6.19 F4, v4.0, v6.13 F3 y la conciliación previa. (Evidencia: §2.12.)
- [x] **¿Qué alternativas se descartaron y por qué?** — Sí: 8 alternativas descartadas en §2.13 con razón de descarte. (Evidencia: §2.13.)
- [x] **¿Tabla de alcance (archivos nuevos, modificados, eliminados)?** — Sí: §3 — ningún archivo nuevo, 6 archivos modificados con cambios quirúrgicos listados, ningún archivo eliminado, 3 archivos de cierre. (Evidencia: §3.)
- [x] **¿Criterios de aceptación verificables (greps, tests, diffs)?** — Sí: 21 criterios en §4 (F2.1-F2.4, F5.1-F5.5, F6.1-F6.4, AUD.1-AUD.7, P2.1-P2.2, E1-E4, P29.1-P29.6), cada uno con comando de verificación. (Evidencia: §4.)
- [x] **¿Portabilidad dual Windows+Linux (NH29)?** — Sí: 6 puntos en §4 final. (Evidencia: §4 final.)

### Subpanel — los 4 puntos de la conciliación

- [x] **F2 — Período del header con timestamps completos.** Especificado en §2.1 (síntoma), §2.2 (causa), §2.5 (qué debe pasar), §3 (tabla: `models.py`), §4 (F2.1-F2.4).
- [x] **F5 — Objetivo del proyecto vía subagente W3.** Especificado en §2.1, §2.2, §2.5 (las tres fuentes se mantienen, la tercera cambia a W3), §3 (`estado_generator.py`, `pipeline_w3.py`, `pipeline_archivos.py`), §4 (F5.1-F5.5).
- [x] **F6 — Secciones D4/A3/A4 vía subagente W3.** Especificado en §2.1, §2.2, §2.5 (regex como fallback backward-compatible), §3 (`estado_generator.py`, `pipeline_w3.py`), §4 (F6.1-F6.4).
- [x] **Auditoría completa con pending_tasks que enrutan.** Especificado en §2.1, §2.2, §2.5 (campo `tipo` como única vía de enrutamiento, P1 conciliado), §3 (`pipeline_auditoria.py`, `pipeline_d7.py`, `models.py`), §4 (AUD.1-AUD.7).

### Subpanel — principios P1 y P2 conciliados

- [x] **P1 — La auditoría detecta, el pending_task enruta.** Especificado en §2.5 (auditoría no enruta directamente), §2.8 invariante (d), §4 AUD.7 (grep confirma que la auditoría no llama a módulos responsables).
- [x] **P2 — El subproceso invoca al W3, no accede al LLM directo.** Especificado en §2.5 (P2 conciliado), §2.8 invariante (e), §4 P2.1-P2.2 (greps confirman).

### Subpanel — NH aplicadas

- [x] **NH1 — No corregir sin diagnóstico.** Diagnóstico en §2.2 con causa raíz por cada síntoma.
- [x] **NH2 — Probar todo código antes de entregar.** Tests en §4: F2.3, F5.4, F6.3, AUD.5, AUD.6.
- [x] **NH6 — Entregar en `/home/z/my-project/download/`.** Aplica al elemento I (no a esta spec).
- [x] **NH14 — No decisiones de arquitectura sin consenso.** v7.1 NO crea archivos nuevos (decisiones ya conciliadas); decisiones menores (dónde viven las constantes de prompts) son NH22.
- [x] **NH18 — Cambios quirúrgicos, no reescribir.** Tabla §3 lista cambios puntuales por archivo, no reescrituras.
- [x] **NH21 — No hardcoding.** Los prompts son constantes de módulo; los `tipo` son constantes; los validadores son funciones nombradas.
- [x] **NH23 — Solo tocar lo que el Director pide.** §6 lista lo que se mantiene fuera del alcance.
- [x] **NH25 — Datos reales.** Tests se ejecutan sobre el workspace real (commit `a6a0b59`).
- [x] **NH27 — Gauntlet por elemento.** §4 define 21 criterios verificables; el Gauntlet de E se pasa al contrastar la spec contra la conciliación.
- [x] **NH28 — Modo skill con subagente secuencial.** Esta spec es emitida por subagente E (sequencial).
- [x] **NH29 — Portabilidad dual.** §4 final con 6 puntos P29.
- [x] **Factor 6 de protección.** §2.6 lista los grafos y algoritmos que no se tocan.
- [x] **R29 — Panel de checkmarks en lenguaje natural.** Este mismo panel.
- [x] **P5 del DCEPI.** §2.6 confirma que el grafo de flujo de cada subproceso se mantiene.

---

**Fin de la spec v7.1.**

> Esta especificación se emite como salida del elemento E (Especificación) del DCEPI en modo skill (subagente secuencial). Pasa a la valoración del Crítico (el agente) en el contraste final contra lo conciliado. Si el Crítico aprueba, habilita al subagente P (Plan) a emitir el plan v7.1; si rechaza, vuelve a E con feedback estructurado.
