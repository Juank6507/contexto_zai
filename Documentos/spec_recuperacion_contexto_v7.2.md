# Spec v7.2 — Preservar contexto existente + acceso al LLM siempre por cascada + eliminar placeholders que dan falsos positivos + Crítico = agente CZAI

**Versión:** 7.2
**Fecha:** 2026-12-02
**Estado:** Especificación emitida por subagente E (DCEPI, modo skill); pendiente de contraste del Crítico (el agente CZAI principal) antes de pasar al subagente P (Plan).
**Previa:** v7.1 (spec en `Documentos/spec_recuperacion_contexto_v7.1.md`); enmienda v7.1.1 (spec en `Documentos/spec_recuperacion_contexto_v7.1.1.md`); entrega final v7.1.3 (commit local `d69486a`).
**Conciliación base:** `/home/z/my-project/download/lista_unica_conciliacion_v7.2.md` (9 items originales) + item 10 añadido por el Director (estructura correcta de `00_estado_actual.md` y `03_objetivo_proyecto.md`).

---

## 1. Propósito

Cerrar **10 items** conciliados sobre la base v7.1.3 (commit `d69486a`) sin tocar el factor 6 de protección y sin refactorizar nada fuera de lo pedido. Los 10 items se agrupan en tres ejes:

- **Eje A — Acceso al LLM (items 4 y 7):** el acceso al LLM SIEMPRE es por la cascada N1→N2→N3 vía W3. Sin llamadas directas a `llm.call()` fuera de la cascada (Bug 3). Sin atajos que salten la cascada cuando N2 cae (Bug 4). El Crítico soy yo (el agente CZAI), no el código: eliminar los `return True, "Formato OK (Crítico omitido)"` que aceptan automáticamente cuando el Crítico no puede verificar.
- **Eje B — Calidad de contenido (items 5, 6, 8 y 10):** eliminar los placeholders que dan falsos positivos en auditoría (`Proyecto sobre:`, `No se identifican restricciones explícitas`, `No se identifican errores abiertos`, `esperar la siguiente instrucción del Director`, `Objetivo derivado automáticamente`). Lo que regex puede resolver lo hace; lo que necesita comprensión semántica lo delega al LLM vía W3. La auditoría verifica calidad de contenido, no solo estructura. Estructura correcta de `03_objetivo_proyecto.md` y `00_estado_actual.md` (G0.A espejo de 03; G0.B solo resúmenes del tema activo).
- **Eje C — Flujo del pipeline (items 1, 2, 3 y 9):** cuando el contexto existe (hash coincide), auditar primero, no regenerar bloques. Cuando `chat_id_actual != chat_id_metadata`, presentar 4 opciones al Director. Log estructurado de los 19 pasos (P1-P19) con `RotatingFileHandler` dedicado. El `status="waiting_for_agent"` se marca solo en N3 de la cascada y el agente CZAI ejecuta las pending_tasks automáticamente.

**Lo que v7.2 NO cambia (factor 6 de protección explícito):** los grafos internos de cascada (`N1 → N2 → N3`), el método `_ciclo_w3` del W3, el validador `_validar_resumen_w3`, el validador `_validar_resumen_critico_subagente`, el prompt `PROMPT_FUSIONADO_W1W2W3`, los 4 prompts/4 validadores del W3gen (`PROMPT_OBJETIVO_DESDE_RESUMENES`, `PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES` y `_validar_objetivo_critico`, `_validar_d4_critico`, `_validar_a3_critico`, `_validar_a4_critico`) y el método `procesar_tarea` de `CascadaAccesoLLM`. Lo único que cambia es: (a) `ejecutar_subagente_generacion` deja de llamar a `llm.call()` directo y delega a la cascada (con una entrada genérica nueva si hace falta); (b) `_enriquecer_bloques_con_fallback` elimina el atajo v6.20 que salta la cascada cuando N2 cae; (c) el Crítico deja de aceptar automáticamente; (d) los placeholders se eliminan del código activo y la auditoría los rechaza.

---

## 2. Alcance del ciclo (los 10 items)

A continuación los 10 items con la formulación canónica de la conciliación v7.2 y la precisión técnica que v7.2 adopta.

### Item 1 — Auditar antes de regenerar cuando el contexto existe

Cuando `contexto_recuperacion/` existe Y el hash SHA256 del source coincide con `_metadata.json["source_sha256"]`:
- **No regenerar bloques.** Lo primero es la auditoría (`AuditorWorkspace.auditar_workspace_completo`).
- La auditoría evalúa el contexto existente y genera `pending_tasks` tipadas para lo incompleto.
- Solo si el hash NO coincide o el workspace NO existe, se genera desde cero (`RecoveryCycle`).
- El hash ya está implementado en `pipeline.py` líneas 822-836 y 1150-1160 (`source_sha256_previo` vs `source_sha256_actual`). v7.2 reutiliza esa comparación: si coinciden, NO invocar `RecoveryCycle` aunque `chat_id_actual != chat_id_metadata`.

### Item 2 — Preguntar cuando chat_id no coincide con metadata

Cuando `contexto_recuperacion/` existe Y `chat_id_actual != chat_id_metadata`:
- Presentar al Director **4 opciones**:
  1. Sobrescribir el contexto existente (crear nuevo desde fuente elegida).
  2. Actualizar desde la misma fuente (si la fuente original era el chat actual).
  3. Ampliar desde otra fuente (añadir sin pisar).
  4. Actualizar desde el chat actual.
- Cuando `chat_id_actual == chat_id_metadata`: **no preguntar**, pasar directo a auditoría + `IncrementalCycle`.
- Cuando el workspace NO existe: `RecoveryCycle` directo, sin preguntar.
- Implementación: `Orchestrator.activate()` líneas 173-197 hoy decide automáticamente entre los 4 casos (Caso 1 → recovery, Caso 2/3 → incremental, Caso 4 → recovery sin preguntar). v7.2 cambia el Caso 4: en vez de `RecoveryCycle` directo, devuelve un `OrchestratorResult` con `success=False`, `reason="workspace_exists_chat_id_differs"` y un campo `opciones: list[dict]` con las 4 opciones. El daemon expone `POST /elegir-opcion-contexto` que recibe `{opcion: 1|2|3|4, fuente: ...}` y enruta al ciclo correcto.

### Item 3 — Log estructurado de los 19 pasos (P1-P19)

- `RotatingFileHandler` dedicado en `mini-services/pipeline-daemon/index.py` para `serve.log` (max 10 MB, 3 backups).
- Cada paso P1-P19 marca inicio, fin, duración y resultado (OK/FALLO) con el formato:
  ```
  P14 inicio timestamp=1700000000.000
  P14 fin timestamp=1700000015.123 duracion_ms=15123 resultado=OK
  ```
- Los pasos P1-P13 viven en `RecoveryCycle` y `RecoveryGenerator`; hoy no tienen marca. v7.2 añade la marca a P1-P19.
- Sin log estructurado no hay veredicto verde (GH-07).

### Item 4 — Toda tarea con LLM pasa por W3 → cascada → N1→N2→N3

- **Bug 3:** `CicloW3.ejecutar_subagente_generacion` (líneas 390-554 de `pipeline_w3.py`) llama a `llm.call()` directo en línea 486. **Eliminar.** Debe invocar `CascadaAccesoLLM.procesar_tarea` (o añadir una entrada genérica a la cascada para "generar texto validado por Crítico"). Si ningún nivel completa, la tarea pasa a `pending_task` (igual que con los bloques).
- **Bug 4:** atajo v6.20 en `_enriquecer_bloques_con_fallback` (líneas 1018-1037 de `pipeline_w3.py`) salta la cascada cuando `_proxy_zai_disponible()` devuelve `False`. **Eliminar.** Siempre llamar a `CicloW3._ciclo_w3` que invoca la cascada N1→N2→N3. Si N3 no puede completar, publica `pending_task`. No hay salto.
- **Invariante:** toda tarea con LLM pasa por W3 → cascada → N1→N2→N3. Si falla, `pending_task`. No hay atajos, no hay llamadas directas a `llm.call()` fuera de la cascada, no hay saltos de cascada.

### Item 5 — Eliminar placeholders que dan falsos positivos

Cinco placeholders a eliminar del código activo (pueden permanecer en docstrings/comentarios históricos):
1. `"Proyecto sobre:"` — generado por el legacy `_extraer_objetivo_de_bloques` (hoy ya reemplazado por W3 en v7.1, pero el string sigue apareciendo en `03_objetivo_proyecto.md` real del workspace).
2. `"Objetivo derivado automáticamente"` — comentario HTML al inicio del `03_objetivo_proyecto.md` legacy (`<!-- Objetivo derivado automáticamente de los bloques existentes. El Director puede confirmarlo o corregirlo. -->`).
3. `"No se identifican restricciones explícitas"` — fallback de `_build_d4` (`estado_generator.py:458`).
4. `"No se identifican errores abiertos"` — fallback de `_build_a3` (`estado_generator.py:732`).
5. `"esperar la siguiente instrucción del Director"` — fallback de `_build_a4` (`estado_generator.py:952`).

Eliminación física: borrar las líneas que devuelven esos strings. Si el regex no atrapa nada, devolver un marcador claro `<!-- pendiente_enriquecer_w3:d4 -->` (o `:a3`, `:a4`) que la auditoría detecta y encola como `pending_task` con `tipo="seccion_estado"`. El W3 produce el contenido real.

### Item 6 — Estructura por regex sin placeholder + W3 cuando haga falta

- Las secciones D4/A3/A4 se generan con regex (estructura) pero SIN mensajes de fallback.
- Si el regex no encuentra nada, la sección queda con marcador `<!-- pendiente_enriquecer_w3:{seccion} -->` (NO con el placeholder hueco).
- Cuando se necesite contenido real (D4, A3, A4, objetivo, G0.B), se lanza el W3 con el prompt correspondiente (`PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES`, `PROMPT_OBJETIVO_DESDE_RESUMENES`).
- El W3 decide qué necesita LLM y qué no. Lo que el regex puede resolver lo hace. Lo que necesita comprensión semántica lo delega al LLM vía W3.

### Item 7 — El Crítico soy yo, no el código

- El W3 NO acepta nada automáticamente. Eliminar las líneas 192-210 y 266-267 de `pipeline_w3.py` que dicen `return True, "Formato OK (Crítico omitido)"`:
  - Líneas 192-196: cuando `ZaiLLM()` no se puede construir.
  - Líneas 206-210: cuando no se puede importar `PROXY_LLM_TIMEOUT`.
  - Líneas 265-267: cuando la llamada al LLM falla con excepción.
- En los tres casos, el Crítico debe devolver `False` con un motivo claro (no `True` con "Crítico omitido"). El W3 reintenta con feedback; si agota `MAX_ITER_W3`, la tarea pasa a `pending_task`.
- Cuando el subagente (Actuador) termina, el resultado se devuelve al agente (Crítico = yo). Yo decido si está bien con evidencia real (GH-07: veredicto desde ejecución mecánica, no asentimiento del agente).

### Item 8 — La auditoría verifica calidad de contenido, no solo estructura

`AuditorWorkspace.auditar_workspace_completo` (o `auditar_calidad` si se extiende) debe verificar:
- **`03_objetivo_proyecto.md`**: NO contiene `"Proyecto sobre:"` ni `"Objetivo derivado automáticamente"` (incondicional, no solo cuando `len < 500` como hace `auditar_calidad:328` hoy).
- **`00_estado_actual.md` G0.B**: NO contiene escapes literales (`\*`, `\.`, `\-`, `\(`). Hoy `auditar_calidad:319` solo chequea `\*`, `\-`, `\(` — añadir `\.`.
- **`00_estado_actual.md` D4**: NO contiene `"No se identifican restricciones explícitas"`.
- **`00_estado_actual.md` A3**: NO contiene `"No se identifican errores abiertos"`.
- **`00_estado_actual.md` A4**: NO contiene `"esperar la siguiente instrucción del Director"` ni `"El agente respondió al último intercambio"`.
- Cada carencia detectada se encola como `pending_task` con `tipo` específico (`"objetivo_proyecto"` para 03; `"seccion_estado"` para D4/A3/A4; `"g0b_escapes"` para G0.B).

### Item 9 — Regla de `status="waiting_for_agent"`

- El `status="waiting_for_agent"` se marca **únicamente en Nivel 3 de la cascada** (`CascadaAccesoLLM._nivel3_subagentes` o el punto donde la cascada publica `pending_tasks` para que el agente CZAI las ejecute vía Task tool). N1 (worker Bun) y N2 (proxy Z.ai) NO marcan este estado.
- El agente CZAI ejecuta las `pending_tasks` automáticamente (sin pedir permiso al Director) cuando lee `status="waiting_for_agent"` en `_daemon_status.json`. Pasos: leer `_pending_tasks.json` → lanzar subagentes vía Task tool → `POST /collect-responses` → repetir si `needs_agent_action=True`.
- Esta regla ya está en el worklog canónico (sesión 18, regla de autonomía A5). v7.2 la codifica en el pipeline: el único punto que escribe `status="waiting_for_agent"` es el lugar donde N3 publica `pending_tasks`. Los puntos existentes (`pipeline.py:1042`, `pipeline_archivos.py:321`) son N3-consistentes — v7.2 los documenta como tales y prohibe que N1 o N2 lo marquen.

### Item 10 — Estructura correcta de `03_objetivo_proyecto.md` y `00_estado_actual.md`

- **`03_objetivo_proyecto.md`**: plantilla con datos reales (las 4 secciones G0.A/G0.B/G0.C/procedimiento de recuperación, generadas vía W3). NO `"Proyecto sobre:"` ni el comentario HTML `"Objetivo derivado automáticamente"`.
- **`00_estado_actual.md` G0.A**: espejo de **la sección G0.A del `03_objetivo_proyecto.md`** (no del archivo entero). Hoy `_build_g0_a` (`estado_generator.py:1057-1081`) hace `return objetivo_path.read_text(...)` — devuelve TODO el 03 como G0.A. Cuando 03 tenga las 4 secciones, G0.A en 00 incluiría también G0.B/G0.C/procedimiento (bug). v7.2 extrae solo el bloque que empieza con `## G0.A` hasta el siguiente `## G0.B` (o fin de archivo si no hay G0.B).
- **`00_estado_actual.md` G0.B**: solo RESUMENES del tema activo. Hoy `_build_g0_b` (`estado_generator.py:1524-1603`) ya filtra por `tema_actual` cuando se le pasa; pero el fallback cuando `tema_actual` es vacío (líneas 1550-1551) hace `tema_a_buscar = list(tema_a_archivo.keys())[0]` — el primer tema alfabéticamente, NO el tema del bloque más reciente. v7.2 sustituye el fallback por: leer `_metadata.json["ultimo_timestamp"]` + `tema_a_archivo`, identificar el bloque físico más reciente (mayor `start_timestamp`/`end_timestamp` entre sus exchanges) y usar el `tema_a_archivo` cuya lista de archivos contiene ese bloque.

---

## 3. Tabla de alcance

### Archivos nuevos

Ninguno. v7.2 NO crea archivos nuevos: aprovecha la modularización v7.0/v7.1. Todos los cambios viven en archivos ya existentes (NH18, NH23).

> Excepción documentada: el log `serve.log` es un artefacto de runtime producido por el `RotatingFileHandler`, no un archivo nuevo del repositorio.

### Archivos modificados

| Archivo | Cambios quirúrgicos (item a item) |
|---|---|
| `contexto_zai/pipeline_w3.py` | **(Item 4 — Bug 3)** `ejecutar_subagente_generacion` líneas 390-554: sustituir `proxy_resp = llm.call(...)` (línea 486) por invocación a `CascadaAccesoLLM.procesar_tarea` con una nueva entrada genérica para "generar texto validado por Crítico". Si la cascada no completa, devolver cadena vacía y publicar `pending_task` con `tipo="generacion_texto"` (NO devolver `ultima_respuesta` sin validar como hace hoy la línea 554). **(Item 4 — Bug 4)** `_enriquecer_bloques_con_fallback` líneas 1011-1037: eliminar la rama `if not proxy_disponible:` que publica `pending_tasks` sin cascada. Siempre llamar a `CicloW3._ciclo_w3(bloque, workspace_dir)` para todos los bloques sin RESUMEN. Si `_ciclo_w3` no completa, sus `pending_tasks` ya vienen con `purpose` correcto. **(Item 7)** `_validar_resumen_critico_subagente` líneas 192-210 y 265-267: sustituir los tres `return True, "Formato OK (Crítico omitido)"` por `return False, "<motivo>"`. El W3 reintenta con feedback; si agota `MAX_ITER_W3`, la tarea pasa a `pending_task`. **(Item 9)** Documentar que el único punto que escribe `status="waiting_for_agent"` en el W3/cascada es N3 (donde `_nivel3_subagentes` publica pending_tasks). |
| `contexto_zai/generation/estado_generator.py` | **(Item 5)** `_build_d4` (líneas 457-458): sustituir `return "No se identifican restricciones explícitas en el tema activo."` por `return "<!-- pendiente_enriquecer_w3:d4 -->"` (o devolver string vacío que el subproceso reemplace con el marcador). **(Item 5)** `_build_a3` (líneas 731-732): sustituir `return "No se identifican errores abiertos en intercambios recientes."` por `return "<!-- pendiente_enriquecer_w3:a3 -->"`. **(Item 5)** `_build_a4` (líneas 944-959): sustituir los strings `"esperar la siguiente instrucción del Director"` (línea 952) y `"El agente respondió al último intercambio"` (línea 957) por `return "<!-- pendiente_enriquecer_w3:a4 -->"`. **(Item 6)** `_build_d4`/`_build_a3`/`_build_a4`: cuando hay `launcher`, la invocación al W3 (líneas 407-428, etc.) sigue igual — solo cambia el fallback sin launcher. **(Item 10)** `_build_g0_a` (líneas 1057-1081): sustituir `return objetivo_path.read_text(...).strip()` por una extracción de la sección `## G0.A` hasta `## G0.B` (o fin de archivo). El espejo es de la sección, no del archivo entero. **(Item 10)** `_build_g0_b` (líneas 1550-1551): sustituir el fallback `tema_a_buscar = list(tema_a_archivo.keys())[0]` por una identificación del tema activo vía `ultimo_timestamp` (el bloque físico más reciente determina el tema activo). |
| `contexto_zai/pipeline_auditoria.py` | **(Item 8)** `auditar_calidad` líneas 315-320 (escapes en G0.B): añadir `\\.` al patrón. **(Item 8)** `auditar_calidad` líneas 328-329 (Proyecto sobre): hacer la verificación incondicional (no solo `len < 500`). Añadir check `"Objetivo derivado automáticamente"` (comentario HTML). **(Item 8)** `auditar_calidad` líneas 309-314 (sección A3): añadir check `"No se identifican errores abiertos"`. **(Item 8)** Añadir checks para sección D4 (`"No se identifican restricciones explícitas"`) y sección A4 (`"esperar la siguiente instrucción del Director"` y `"El agente respondió al último intercambio"`). **(Item 8)** `auditar_workspace_completo` línea 682-685: el mapeo `03_objetivo` → `tipo="objetivo_proyecto"` ya existe; el mapeo `00_estado` → `tipo="seccion_estado"` ya existe. Añadir un nuevo `tipo="g0b_escapes"` para los escapes en G0.B. |
| `contexto_zai/pipeline.py` | **(Item 1)** En `ampliar_contexto` y/o el flujo del `Orchestrator.activate()`: cuando `source_sha256_previo == source_sha256_actual` (hash coincide) Y workspace existe, NO invocar `RecoveryCycle`. Auditar primero (`AuditorWorkspace.auditar_workspace_completo`) y dejar que el D7 complete lo faltante. **(Item 3)** Añadir marca `P{n} inicio` / `P{n} fin duracion_ms=X resultado=OK|FALLO` a P1-P19. Usar `logging.getLogger("pipeline_pasos")` que el daemon configura con `RotatingFileHandler`. **(Item 9)** Confirmar que `pipeline.py:1042` (`_cascada_actualizar_estado_daemon(status="waiting_for_agent")`) se invoca solo cuando `cascada_pending_tasks` es no vacío (eso significa que N3 publicó tareas) — ya es N3-consistente. |
| `contexto_zai/process/orchestrator.py` | **(Item 2)** `activate()` líneas 173-197: el Caso 4 (`chat_id_real != chat_id_metadata`) hoy ejecuta `self._ejecutar_recovery(chat_label)` directo. Sustituir por: devolver `OrchestratorResult(success=False, reason="workspace_exists_chat_id_differs", opciones=[...4 opciones...])`. El daemon expone el endpoint `POST /elegir-opcion-contexto` que recibe la elección y enruta al ciclo correcto (sobrescribir → recovery con `force_rebuild=true`; actualizar misma fuente → incremental; ampliar → `ampliar_contexto` desde archivo/link; actualizar desde chat actual → incremental desde chat). |
| `contexto_zai/mini-services-externos/pipeline-daemon/index.py` | **(Item 3)** `logging.basicConfig` línea 50-54: añadir `RotatingFileHandler('serve.log', maxBytes=10*1024*1024, backupCount=3)` además del stream a `stdout`. **(Item 3)** Crear logger dedicado `pipeline_pasos = logging.getLogger("pipeline_pasos")` que escribe al `RotatingFileHandler`. **(Item 2)** Añadir endpoint `POST /elegir-opcion-contexto` que recibe `{opcion: 1|2|3|4, fuente: ...}` y enruta al ciclo correcto. **(Item 9)** Documentar que el daemon lee `_daemon_status.json["status"]` y lo expone en `/status`; cuando es `waiting_for_agent`, el agente CZAI debe ejecutar las pending_tasks automáticamente. |
| `contexto_zai/pipeline_cascada.py` | **(Item 4)** Si la cascada no tiene entrada genérica para "generar texto validado por Crítico", añadirla como un nuevo método `procesar_tarea_generacion(prompt, contexto, tipo_validador) -> tuple[bool, str]` (o extender `procesar_tarea` para aceptar `ThematicBlock` o `TareaGeneracion`). N1 intenta el worker Bun con el prompt; N2 intenta el proxy Z.ai; N3 publica `pending_task` para que el agente CZAI la ejecute. **(Item 9)** Confirmar que `_nivel3_subagentes` es el único punto que puede escribir `status="waiting_for_agent"` — N1 (`_nivel1_worker_bun`) y N2 (`_nivel2_proxy_zai`) NO lo hacen. **No tocar `procesar_tarea` existente** (factor 6) — solo añadir el método nuevo o un wrapper. |
| `contexto_zai/pipeline_archivos.py` | **(Item 9)** Confirmar que `pipeline_archivos.py:319-323` (`status="waiting_for_agent"` en la iteración 2 del subproceso) se invoca solo cuando `nuevas_pending` es no vacío (eso significa que N3 publicó tareas) — ya es N3-consistente. **(Item 10)** `_generar_archivos_recuperacion` paso de `00_estado_actual.md`: la sección G0.A se lee de `03_objetivo_proyecto.md` (espejo), no se regenera independiente. La sección G0.B solo incluye RESUMENES del tema activo. **No tocar** `_consolidar_decisiones_llm`, `_regenerar_indice_tras_enriquecimiento`, `_normalizar_bloques_externos`, `_regenerar_sintesis_contexto`, `_reemplazar_placeholders_objetivo`. |
| `contexto_zai/pipeline_d7.py` | **(Item 8)** Tabla `TIPO_A_MODULO` (ya existe): añadir entrada para `tipo="g0b_escapes"` que enruta al subproceso de archivos (regenerar G0.B sin escapes). **(Item 4)** Confirmar que el D7 consume `_pending_tasks.json` con `tipo` y despacha por `tipo` (ya existe `despachar_por_tipo`). **No tocar el grafo del bucle D7** (detectar → construir → ejecutar → re-auditar). |
| `contexto_zai/models.py` | **(Item 4)** Añadir campo `tipo: str = "generacion_texto"` para las pending_tasks que `ejecutar_subagente_generacion` publica cuando la cascada no completa. El campo `tipo` ya existe desde v7.1 — solo se documenta el nuevo valor. **No tocar** otros campos de `SubagentTask` ni `ThematicBlock` ni `Exchange`/`Message`. |

### Archivos eliminados

Ninguno.

### Archivos de cierre

- `/home/z/my-project/worklog_czai.md` — entrada de sesión con cierre formal v7.2 (al final del elemento I, no ahora).
- `/home/z/my-project/contexto_zai/Documentos/spec_recuperacion_contexto_v7.2.md` — esta especificación.
- `/home/z/my-project/contexto_zai/Documentos/plan_refactorizacion_v7.2.md` — el plan (a emitir por el subagente P).

---

## 4. Los trece factores del DCEPI respondidos

### Factor 1 — Qué falla

Diez síntomas observables en el workspace actual (22 bloques + caches en `/home/z/my-project/contexto_recuperacion/`, commit v7.1.3 `d69486a`):

- **Item 1 — workspace pisado:** cuando el hash del source coincide con `source_sha256` de la metadata, el pipeline igualmente ejecuta `RecoveryCycle` si el `chat_id` difiere. Los bloques existentes se re-extraen y re-construyen, perdiendo los RESUMENES enriquecidos.
- **Item 2 — sin opciones al Director:** `Orchestrator.activate()` Caso 4 decide automáticamente `RecoveryCycle` sin consultar. El workspace del chat anterior se pierde sin que el Director pueda elegir ampliar o actualizar.
- **Item 3 — sin log estructurado:** `mini-services/pipeline-daemon/index.py:50-54` solo hace `logging.basicConfig(stream=sys.stdout)`. No hay `RotatingFileHandler`, no hay `serve.log`. Los pasos P1-P19 solo tienen `logger.info` sin marca de inicio/fin/duración/resultado.
- **Item 4 — Bug 3 (W3gen llama `llm.call()` directo):** `pipeline_w3.py:486` hace `proxy_resp = llm.call(messages=..., model=llm.get_default_model_heavy(), ...)`. NO invoca `CascadaAccesoLLM.procesar_tarea`. Solo golpea N2 (proxy Z.ai). Si N2 cae (429), reintenta 5 veces contra el mismo proxy y se rinde. N1 (worker Bun) y N3 (subagentes del agente CZAI) no se intentan.
- **Item 4 — Bug 4 (atajo v6.20):** `pipeline_w3.py:1011-1037` hace `proxy_disponible = _proxy_zai_disponible(); if not proxy_disponible: <publicar pending_tasks sin cascada>`. Cuando N2 cae, la cascada NO se invoca. N1 y N3 no se intentan. Las `pending_tasks` se publican con `purpose="v6.20.proxy_caido.<bloque>"` en vez de con el `purpose` normal de N3.
- **Item 5 — placeholders activos:** `estado_generator.py:458` devuelve `"No se identifican restricciones explícitas en el tema activo."`; línea 732 devuelve `"No se identifican errores abiertos en intercambios recientes."`; líneas 952 y 957 devuelven strings con `"esperar la siguiente instrucción del Director"` y `"El agente respondió al último intercambio"`. El workspace real `/home/z/my-project/contexto_recuperacion/03_objetivo_proyecto.md` contiene `Proyecto sobre: contexto_compresion, configuracion_proyecto, validaciones, general, almacenamiento.` + el comentario HTML `<!-- Objetivo derivado automáticamente de los bloques existentes. El Director puede confirmarlo o corregirlo. -->` (verificado: 214 bytes).
- **Item 6 — regex con fallback hueco:** los `_build_d4`/`_build_a3`/`_build_a4` (`estado_generator.py:387-467, 641-709, 812-889`) aplican regex; cuando no atrapan nada, devuelven el placeholder hueco. No hay marcador claro de "pendiente de enriquecer con LLM". La auditoría actual (v7.1) no detecta el marcador y el D7 no lo enruta al W3.
- **Item 7 — Crítico omitido:** `pipeline_w3.py:196, 210, 267` devuelven `return True, "Formato OK (Crítico omitido)"` cuando (a) `ZaiLLM()` no se puede construir, (b) `PROXY_LLM_TIMEOUT` no se puede importar, (c) la llamada LLM falla con excepción. El W3 acepta automáticamente y el archivo se escribe con contenido sin validar.
- **Item 8 — auditoría solo estructura:** `pipeline_auditoria.py:auditar_calidad` (líneas 277-370) verifica estructura (placeholders `__*__`, escapes `\\*`/`\\-`/`\\(` en G0.B sin `\\.`, Traceback sin stack trace, tokens hardcodeados, decisiones duplicadas). NO verifica que D4 no diga `"No se identifican restricciones explícitas"`, que A3 no diga `"No se identifican errores abiertos"`, que A4 no diga `"esperar la siguiente instrucción del Director"`, que 03 no diga `"Proyecto sobre:"` (lo hace solo si `len < 500`, pero el placeholder puede tener cualquier longitud).
- **Item 9 — status sin dueño claro:** `pipeline.py:1042` y `pipeline_archivos.py:321` escriben `status="waiting_for_agent"` cuando `cascada_pending_tasks` o `nuevas_pending` son no vacíos (esos puntos son N3-consistentes: son la salida del bucle donde N3 publica). Pero la regla no está formalizada: nada impide que N1 o N2 marquen ese estado en el futuro. La regla de autonomía del agente CZAI (ejecutar pending_tasks automáticamente cuando ve `waiting_for_agent`) está en el worklog pero no en el código del pipeline.
- **Item 10 — estructura incorrecta:** `00_estado_actual.md` G0.A se regenera independiente del `03_objetivo_proyecto.md` (puede desincronizarse). G0.B lista RESUMENES de todos los bloques (22) en vez de solo los del tema activo. `03_objetivo_proyecto.md` puede caer a `"Proyecto sobre:"` si se regenera sin W3.

### Factor 2 — Por qué falla

- **Item 1:** `pipeline.py:836` compara `source_sha256_previo != source_sha256_actual` solo para decidir si pedir `force_rebuild=true`. No hay rama "si coinciden, no regenerar bloques". La lógica cae siempre a `RecoveryCycle` si `chat_id` difiere.
- **Item 2:** `Orchestrator.activate():173-197` implementa 4 casos: Caso 1 (sin metadata → recovery), Caso 2/3 (mismo chat → incremental), Caso 4 (otro chat → recovery sin preguntar). El Caso 4 no prevé devolver opciones al Director.
- **Item 3:** `pipeline-daemon/index.py:50-54` configura logging solo a `stdout`. Los pasos P1-P19 solo tienen `logger.info` sin marca estructurada.
- **Item 4 — Bug 3:** `ejecutar_subagente_generacion:486` fue añadido en v7.1 F2 con la intención declarada (docstring líneas 396-402) de "reutilizar la infraestructura existente de la cascada sin tocar `_ciclo_w3`". Pero la implementación real copia el patrón de `_llamar_cascada_llm` (líneas 890) que también llama `llm.call()` directo. La cascada NO se invoca desde `ejecutar_subagente_generacion`.
- **Item 4 — Bug 4:** `_enriquecer_bloques_con_fallback:1011-1037` fue añadido en v6.20 con la premisa "si el proxy no está disponible, la cascada no podrá acceder al LLM". Esa premisa es falsa: N1 (worker Bun) y N3 (subagentes) no dependen de N2 (proxy Z.ai). El atajo v6.20 salta la cascada entera.
- **Item 5:** los placeholders fueron añadidos en v4.0 como soluciones iniciales para `_build_d4`/`_build_a3`/`_build_a4` cuando los regex no atrapaban nada. `Proyecto sobre:` fue añadido en v6.19 F4 como tercera fuente del objetivo. Ninguno fue eliminado cuando v7.1 añadió el W3.
- **Item 6:** `_build_d4`/`_build_a3`/`_build_a4` aplican regex y devuelven el placeholder hueco cuando no matchean. No hay marcador intermedio entre "regex matcheó" y "W3 produce contenido real".
- **Item 7:** `_validar_resumen_critico_subagente:192-210, 265-267` fue añadido en v6.20 F3 con la premisa "si el LLM no está disponible, aceptar el resumen para no bloquear el pipeline". Esa premisa contradice GH-07 (veredicto desde ejecución mecánica) y el principio P1 (la auditoría detecta, el pending_task enruta): si el Crítico no puede verificar, debe rechazar y la tarea pasa a `pending_task`.
- **Item 8:** `auditar_calidad` fue diseñada en v6.x para detectar placeholders `__*__` y escapes en G0.B. Los placeholders de texto (`No se identifican`, `Proyecto sobre:`, `esperar la siguiente`) no estaban en el alcance de v6.x porque los placeholders se consideraban "contenido válido". v7.1 añadió `auditar_workspace_completo` pero delegó a `auditar_calidad` para los 4 archivos de recuperación, heredando la limitación.
- **Item 9:** la regla de `status="waiting_for_agent"` se documentó en el worklog canónico (sesión 18) pero no se codificó como invariante en el pipeline. La marca se hace en dos puntos (pipeline.py:1042, pipeline_archivos.py:321) que son N3-consistentes, pero nada impide que futuras modificaciones añadan marcas desde N1 o N2.
- **Item 10:** `EstadoGenerator._build_g0_a` y `_build_g0_b` fueron diseñados en v4.0 como generadores independientes. La sincronización con `03_objetivo_proyecto.md` no se formalizó. G0.B lista todos los bloques porque en v4.0 no había concepto de "tema activo".

### Factor 3 — Dónde falla

| Item | Archivo(s) | Símbolo(s) / Línea(s) |
|---|---|---|
| 1 | `pipeline.py`, `process/orchestrator.py` | `pipeline.py:822-836` (comparación hash, solo para `force_rebuild`); `orchestrator.py:173-197` (decisión recovery vs incremental) |
| 2 | `contexto_zai/process/orchestrator.py` | `Orchestrator.activate():173-197` (Caso 4) |
| 3 | `contexto_zai/mini-services-externos/pipeline-daemon/index.py`, `pipeline.py` | `index.py:50-54` (logging.basicConfig solo stdout); pasos P1-P19 dispersos en `pipeline.py` |
| 4 (Bug 3) | `contexto_zai/pipeline_w3.py` | `CicloW3.ejecutar_subagente_generacion:390-554`, línea 486 (`proxy_resp = llm.call(...)`) |
| 4 (Bug 4) | `contexto_zai/pipeline_w3.py` | `CicloW3._enriquecer_bloques_con_fallback:1011-1037` (rama `if not proxy_disponible`) |
| 5 | `contexto_zai/generation/estado_generator.py` | `_build_d4:457-458`; `_build_a3:731-732`; `_build_a4:944-959` (3 placeholders) |
| 6 | `contexto_zai/generation/estado_generator.py` | `_build_d4/_build_a3/_build_a4` (regex sin marcador intermedio) |
| 7 | `contexto_zai/pipeline_w3.py` | `_validar_resumen_critico_subagente:192-210, 265-267` (tres `return True, "Formato OK (Crítico omitido)"`) |
| 8 | `contexto_zai/pipeline_auditoria.py` | `auditar_calidad:277-370` (sin checks de contenido); `auditar_workspace_completo:673-698` (mapeo limitado) |
| 9 | `contexto_zai/pipeline.py`, `pipeline_archivos.py`, `pipeline_cascada.py` | `pipeline.py:1040-1044`; `pipeline_archivos.py:319-323`; `pipeline_cascada.py:_nivel1_worker_bun, _nivel2_proxy_zai, _nivel3_subagentes` |
| 10 | `contexto_zai/generation/estado_generator.py`, `pipeline_archivos.py` | `_build_g0_a`, `_build_g0_b` (G0.A no espejo de 03; G0.B lista todos los bloques) |

### Factor 4 — Cómo reproducirlo

Workspace actual (commit `d69486a`), los pasos se ejecutan en el sandbox Linux del agente y deben ser equivalentes en Windows del Director (NH29):

1. **Item 1 (workspace pisado):** con `contexto_recuperacion/` existente (22 bloques) y un archivo source con hash idéntico al de `_metadata.json["source_sha256"]`, ejecutar `pipeline.ampliar_contexto(...)`. Síntoma actual: `RecoveryCycle` se ejecuta y los bloques se re-extraen. Esperado v7.2: auditoría primero, no regenerar bloques.
   ```bash
   cd /home/z/my-project && python3 -c "
   import json
   m = json.load(open('contexto_recuperacion/_metadata.json'))
   print('source_sha256:', m.get('source_sha256', '(no existe)'))
   print('chat_id:', m.get('chat_id', '(no existe)'))
   "
   ```

2. **Item 2 (sin opciones):** con `contexto_recuperacion/` existente y `chat_id_actual` distinto del de metadata, ejecutar `orch.activate()`. Síntoma actual: cae a `RecoveryCycle` directo. Esperado v7.2: devuelve `success=False, reason="workspace_exists_chat_id_differs"` con 4 opciones.

3. **Item 3 (sin log estructurado):**
   ```bash
   ls /home/z/my-project/contexto_zai/mini-services-externos/pipeline-daemon/serve.log 2>&1
   # Síntoma actual: No such file or directory
   grep -c "P14 inicio\|P14 fin" /home/z/my-project/contexto_zai/mini-services-externos/pipeline-daemon/serve.log 2>/dev/null
   # Síntoma actual: 0
   ```

4. **Item 4 (Bug 3 + Bug 4):**
   ```bash
   cd /home/z/my-project && grep -nE "proxy_resp = llm\.call" contexto_zai/pipeline_w3.py
   # Síntoma actual: línea 486 (Bug 3)
   grep -nE "if not proxy_disponible" contexto_zai/pipeline_w3.py
   # Síntoma actual: línea 1018 (Bug 4)
   ```

5. **Item 5 (placeholders activos):**
   ```bash
   cd /home/z/my-project && grep -nE "No se identifican restricciones explícitas|No se identifican errores abiertos|esperar la siguiente instrucción del Director|Proyecto sobre:" contexto_zai/generation/estado_generator.py
   # Síntoma actual: 5 coincidencias en código activo
   cat contexto_recuperacion/03_objetivo_proyecto.md | head -2
   # Síntoma actual: "Proyecto sobre: contexto_compresion, ..."
   ```

6. **Item 7 (Crítico omitido):**
   ```bash
   cd /home/z/my-project && grep -nE "Formato OK \(Crítico omitido\)" contexto_zai/pipeline_w3.py
   # Síntoma actual: 3 coincidencias (líneas 196, 210, 267)
   ```

7. **Item 8 (auditoría sin checks de contenido):**
   ```bash
   cd /home/z/my-project && grep -nE "No se identifican restricciones explícitas|No se identifican errores abiertos|esperar la siguiente instrucción" contexto_zai/pipeline_auditoria.py
   # Síntoma actual: 0 coincidencias (la auditoría no busca los placeholders)
   ```

8. **Item 9 (status sin dueño formal):**
   ```bash
   cd /home/z/my-project && grep -nE 'status="waiting_for_agent"' contexto_zai/pipeline.py contexto_zai/pipeline_archivos.py contexto_zai/pipeline_cascada.py
   # Síntoma actual: 2 puntos (pipeline.py:1042, pipeline_archivos.py:321) — ambos N3-consistentes pero no documentados como invariante
   ```

9. **Item 10 (estructura incorrecta):**
   ```bash
   cd /home/z/my-project && grep -nE "_build_g0_a|_build_g0_b|G0\.A|G0\.B" contexto_zai/generation/estado_generator.py | head -20
   # Síntoma actual: _build_g0_a no lee 03_objetivo_proyecto.md; _build_g0_b lista todos los bloques
   ```

### Factor 5 — Qué debe pasar después

**Item 1:** cuando el hash del source coincide con `source_sha256` de metadata y el workspace existe, el pipeline NO invoca `RecoveryCycle`. Ejecuta `AuditorWorkspace.auditar_workspace_completo(ws)` → genera `pending_tasks` tipadas → D7 despacha por tipo → los módulos responsables completan lo faltante. Solo si el hash difiere o el workspace no existe, `RecoveryCycle`.

**Item 2:** cuando `chat_id_actual != chat_id_metadata` y el workspace existe, `Orchestrator.activate()` devuelve `OrchestratorResult(success=False, reason="workspace_exists_chat_id_differs", opciones=[...4 opciones...])`. El daemon expone `POST /elegir-opcion-contexto` que recibe `{opcion, fuente}` y enruta:
- Opción 1 (sobrescribir): `RecoveryCycle` con `force_rebuild=true`.
- Opción 2 (actualizar misma fuente): `IncrementalCycle` desde la fuente original.
- Opción 3 (ampliar otra fuente): `ampliar_contexto(fuente nueva)`.
- Opción 4 (actualizar desde chat actual): `IncrementalCycle` desde el chat actual.

**Item 3:** `RotatingFileHandler('serve.log', maxBytes=10*1024*1024, backupCount=3)` añadido al daemon. Cada paso P1-P19 marca `P{n} inicio timestamp={ts}` y `P{n} fin timestamp={ts} duracion_ms={ms} resultado={OK|FALLO}`. El log está disponible en `mini-services-externos/pipeline-daemon/serve.log` para inspección del agente y del Director.

**Item 4 (Bug 3):** `ejecutar_subagente_generacion` deja de llamar `llm.call()` directo. Invoca `CascadaAccesoLLM.procesar_tarea_generacion(prompt, contexto, tipo_validador)` (método nuevo o extensión de `procesar_tarea`). La cascada hace N1 (worker Bun con el prompt) → N2 (proxy Z.ai) → N3 (publica `pending_task` para que el agente CZAI la ejecute vía Task tool). Si la cascada completa, el W3 valida con el Crítico (uno de `_validar_objetivo_critico`/`_validar_d4_critico`/`_validar_a3_critico`/`_validar_a4_critico`). Si la cascada no completa o el Crítico rechaza tras `MAX_ITER_W3` intentos, la tarea pasa a `pending_task` con `tipo="generacion_texto"`.

**Item 4 (Bug 4):** `_enriquecer_bloques_con_fallback` elimina la rama `if not proxy_disponible:`. Siempre llama `CicloW3._ciclo_w3(bloque, workspace_dir)` para cada bloque sin RESUMEN. `_ciclo_w3` invoca `CascadaAccesoLLM.procesar_tarea(bloque)` que hace N1→N2→N3. Si N3 no completa, publica `pending_task` con `purpose` normal (no `v6.20.proxy_caido`).

**Item 5:** los 5 placeholders se eliminan del código activo:
- `_build_d4:458` → `return "<!-- pendiente_enriquecer_w3:d4 -->"`.
- `_build_a3:732` → `return "<!-- pendiente_enriquecer_w3:a3 -->"`.
- `_build_a4:952, 957` → `return "<!-- pendiente_enriquecer_w3:a4 -->"`.
- `Proyecto sobre:` → ya no se genera (v7.1 lo reemplazó por W3); v7.2 elimina las referencias residuales en docstrings activos y en el `03_objetivo_proyecto.md` real del workspace (regenerándolo vía W3).
- `Objetivo derivado automáticamente` → eliminado del template legacy.

**Item 6:** cuando el regex no atrapa nada, la sección queda con marcador `<!-- pendiente_enriquecer_w3:{seccion} -->`. La auditoría detecta el marcador y encola `pending_task` con `tipo="seccion_estado"`. El D7 despacha al subproceso de archivos → W3 → cascada → Crítico. El W3 produce el contenido real.

**Item 7:** `_validar_resumen_critico_subagente:192-210, 265-267` devuelve `False` con motivo claro:
- `ZaiLLM()` no se puede construir: `return False, "Crítico: ZaiLLM no disponible — la tarea pasa a pending_task"`.
- `PROXY_LLM_TIMEOUT` no se puede importar: `return False, "Crítico: config no disponible — la tarea pasa a pending_task"`.
- Llamada LLM falla con excepción: `return False, f"Crítico: llamada LLM falló ({e}) — la tarea pasa a pending_task"`.

El W3 reintenta con feedback; si agota `MAX_ITER_W3`, la tarea pasa a `pending_task`. El agente CZAI (Crítico) decide con evidencia real (GH-07).

**Item 8:** `auditar_calidad` añade checks:
- 03_objetivo: incondicional `"Proyecto sobre:"` y `"Objetivo derivado automáticamente"`.
- G0.B: `\\.` añadido al patrón de escapes.
- D4: `"No se identifican restricciones explícitas"`.
- A3: `"No se identifican errores abiertos"`.
- A4: `"esperar la siguiente instrucción del Director"` y `"El agente respondió al último intercambio"`.
- Cada carencia → `pending_task` con `tipo` específico.

**Item 9:** el único punto que escribe `status="waiting_for_agent"` es N3 de la cascada. N1 y N2 no lo marcan. El agente CZAI lee `_daemon_status.json["status"]` y, si es `waiting_for_agent`, ejecuta las pending_tasks automáticamente (regla A5 del worklog canónico sesión 18).

**Item 10:** `EstadoGenerator._build_g0_a` lee `03_objetivo_proyecto.md` y replica su sección G0.A en `00_estado_actual.md` (espejo). `_build_g0_b` solo incluye RESUMENES de los bloques del tema activo (identificado de `_metadata.json["tema_a_archivo"]` + `ultimo_timestamp`). El tema activo es el del bloque más reciente.

### Factor 6 — Qué no se toca (perímetro protegido)

- **`CicloW3._ciclo_w3`** — el bucle interno del W3 para enriquecimiento de bloques (líneas 700-820). No se toca.
- **`CicloW3._validar_resumen_w3`** — validador de formato del RESUMEN (líneas 100-155). No se toca.
- **`CicloW3._validar_resumen_critico_subagente`** — el Crítico de fidelidad del RESUMEN (líneas 157-267). v7.2 **sí** elimina los tres `return True, "Formato OK (Crítico omitido)"` (item 7), pero no toca el resto del método.
- **`PROMPT_FUSIONADO_W1W2W3`** — el prompt del enriquecimiento de bloques (líneas 50-86). No se toca.
- **Los 4 prompts del W3gen:** `PROMPT_OBJETIVO_DESDE_RESUMENES`, `PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES` (líneas 1359-1486). No se tocan.
- **Los 4 validadores del W3gen:** `_validar_objetivo_critico`, `_validar_d4_critico`, `_validar_a3_critico`, `_validar_a4_critico` (líneas 280-387). No se tocan.
- **`CascadaAccesoLLM.procesar_tarea`** — el método principal de la cascada para bloques (líneas 887-1000 de `pipeline_cascada.py`). No se toca. v7.2 puede AÑADIR un método nuevo `procesar_tarea_generacion` o un wrapper, pero no modificar `procesar_tarea`.
- **El grafo de la cascada** (N1 worker Bun → N2 proxy Z.ai → N3 subagentes del agente CZAI). Sin cambios.
- **El grafo del bucle D7** (detectar → construir → ejecutar → re-auditar). Sin cambios.
- **El grafo del subproceso de archivos** (4 pasos: estado → decisiones → índice → objetivo). Sin cambios en el orden.
- **Los 7 pasos del pipeline** en el orden conciliado. Sin cambios.
- **La API pública** de `ContextoPipeline` (`run`, `ampliar_contexto`, `collect_responses`, `query_context`, `status`, `export_context`, `import_context`). Sin cambios en firma.
- **Los 4 archivos de recuperación** (`00`, `01`, `02`, `03`) mantienen nombre y propósito.
- **Las implementaciones concretas de Zai** (`platforms/zai/*`). Sin cambios.
- **Los mini-servicios** (`worker-cascade`, `subagent-proxy`, `jwt-bridge`, `task-bridge`) — sin cambios. Solo `pipeline-daemon` se toca (items 2 y 3).
- **`_consolidar_decisiones_llm`, `_regenerar_indice_tras_enriquecimiento`, `_normalizar_bloques_externos`, `_regenerar_sintesis_contexto`, `_reemplazar_placeholders_objetivo`** en `pipeline_archivos.py`. Sin cambios.

### Factor 7 — Precondiciones

1. Workspace actual con 22 bloques + caches en `/home/z/my-project/contexto_recuperacion/` (verificado el 2026-12-02). El `03_objetivo_proyecto.md` real contiene `Proyecto sobre:` (214 bytes, verificado).
2. v7.1.3 implementada y verificada (commit `d69486a`): los 6 módulos del pipeline + el daemon + el W3gen funcionando.
3. `CascadaAccesoLLM.procesar_tarea` existe y funciona para bloques (`pipeline_cascada.py:887`).
4. `CicloW3.ejecutar_subagente_generacion` existe (líneas 390-554) y los 4 prompts/4 validadores existen (líneas 280-387, 1359-1486).
5. `AuditorWorkspace.auditar_workspace_completo` existe (`pipeline_auditoria.py:434`) y genera `pending_tasks` con `tipo`.
6. `Orchestrator.activate()` implementa los 4 casos (`process/orchestrator.py:115-204`).
7. `pipeline.py:822-836` ya compara `source_sha256` (para `force_rebuild`). v7.2 reutiliza esa comparación.
8. `pipeline-daemon/index.py` es un `HTTPServer` de stdlib con `BaseHTTPRequestHandler`.
9. `MAX_ITER_W3=5` en `config.py`. v7.2 la reutiliza.
10. Confirmación del Director de que el endpoint nuevo `/elegir-opcion-contexto` y el método nuevo `procesar_tarea_generacion` (o equivalente) son compatibles con el factor 6.

### Factor 8 — Invariantes

(a) Toda llamada al LLM pasa por la cascada N1→N2→N3. No hay llamadas directas a `llm.call()` fuera de la cascada. `ejecutar_subagente_generacion` invoca la cascada, no `llm.call()`.

(b) El atajo v6.20 está eliminado. `_enriquecer_bloques_con_fallback` siempre llama `_ciclo_w3` para cada bloque sin RESUMEN, sin importar si `_proxy_zai_disponible()` es `True` o `False`.

(c) El Crítico nunca acepta automáticamente. Los tres `return True, "Formato OK (Crítico omitido)"` se eliminan. Si el Crítico no puede verificar, devuelve `False` y la tarea pasa a `pending_task`.

(d) La auditoría verifica calidad de contenido, no solo estructura. Los 5 placeholders son rechazados incondicionalmente.

(e) El `status="waiting_for_agent"` se marca únicamente en N3 de la cascada. N1 y N2 no lo marcan.

(f) El `Orchestrator.activate()` Caso 4 devuelve opciones, no decide automáticamente.

(g) Cuando el hash del source coincide con `source_sha256` de metadata y el workspace existe, el pipeline audita primero, no regenera bloques.

(h) Los grafos internos de cascada, W3 (con Crítico), D7 y subproceso de archivos se mantienen. v7.2 solo añade entradas/salidas, no cambia la topología.

(i) Los 4 prompts y 4 validadores del W3gen, `_ciclo_w3`, `_validar_resumen_w3`, `_validar_resumen_critico_subagente` (salvo las 3 líneas eliminadas), `PROMPT_FUSIONADO_W1W2W3` y `procesar_tarea` de la cascada NO se modifican.

(j) El log estructurado P1-P19 se escribe al `RotatingFileHandler` dedicado; no interfiere con el `stdout` existente.

### Factor 9 — Impacto colateral

- **Más `pending_tasks` en el workspace actual.** Tras eliminar los placeholders y los auto-aceptar del Crítico, el workspace real (`/home/z/my-project/contexto_recuperacion/`) puede tener más carencias detectadas (especialmente D4/A3/A4 con marcador `pendiente_enriquecer_w3` y `03_objetivo_proyecto.md` con `Proyecto sobre:`). **Mitigación:** las pending_tasks se encolan y el D7 las procesa iterativamente. El agente CZAI ejecuta las de N3 automáticamente (regla A5).

- **Más llamadas LLM vía cascada.** `ejecutar_subagente_generacion` ahora pasa por N1→N2→N3. Si N1 (worker Bun) está caído, cae a N2; si N2 cae, cae a N3 (subagentes del agente CZAI vía Task tool). Esto puede aumentar la carga del agente CZAI. **Mitigación:** es el comportamiento conciliado. N1 y N2 resuelven la mayoría; N3 es el último recurso.

- **Cambios de firma en `OrchestratorResult`.** El Caso 4 ahora devuelve `success=False` con `opciones`. Los consumidores que esperaban `success=True` siempre pueden romper. **Mitigación:** los consumidores del daemon ya manejan `success=False` (caso `waiting_for_authorization`); el nuevo `reason="workspace_exists_chat_id_differs"` es un caso adicional.

- **Endpoint nuevo `/elegir-opcion-contexto`.** El daemon añade un endpoint POST. **Mitigación:** no rompe los existentes; es aditivo.

- **Método nuevo `procesar_tarea_generacion` (o extensión de `procesar_tarea`).** La cascada añade una entrada para tareas de generación genérica. **Mitigación:** no rompe `procesar_tarea` existente (factor 6); es un wrapper o método nuevo.

- **Eliminación del atajo v6.20.** Cuando el proxy Z.ai cae, los bloques sin RESUMEN ya no se publican como pending_tasks inmediatamente. La cascada intenta N1 (worker Bun) primero. **Mitigación:** si N1 también cae, cae a N3 (pending_tasks normales). El comportamiento es el conciliado: si N3 no puede, pending_task.

- **El `03_objetivo_proyecto.md` se regenera.** El workspace real contiene `Proyecto sobre:`. Tras v7.2, si se invoca el subproceso de archivos, el 03 se regenera vía W3 con contenido real. **Mitigación:** el subproceso solo genera si no existe o si la auditoría lo encola como pending_task; el Director mantiene la última palabra.

### Factor 10 — Severidad

**Alta.** Sin item 4 (Bug 3 + Bug 4), el acceso al LLM se rompe cuando el proxy Z.ai cae: ni N1 ni N3 se intentan. Sin item 7, el Crítico acepta automáticamente cuando el LLM no está disponible, produciendo archivos sin validar. Sin items 5, 6, 8 y 10, los archivos de recuperación contienen placeholders huecos que la auditoría no detecta. Sin items 1 y 2, el workspace existente se pisa sin consultar al Director. Sin item 3, no hay log estructurado y el diagnóstico de fallos es imposible. Sin item 9, la regla de autonomía del agente CZAI no está formalizada. Los 10 items son bloqueadores para que el sistema de recuperación cumpla su propósito.

### Factor 11 — Evidencia (NH25, datos reales del workspace 2026-12-02)

- **Item 1:** `pipeline.py:822-836` muestra `source_sha256_actual` y `source_sha256_previo` comparados solo para `force_rebuild`. Workspace real: `_metadata.json` tiene `source_sha256` (verificable con `python3 -c "import json; print(json.load(open('/home/z/my-project/contexto_recuperacion/_metadata.json')).get('source_sha256', 'N/A'))"`).
- **Item 2:** `orchestrator.py:190-197` muestra el Caso 4 ejecutando `self._ejecutar_recovery(chat_label)` directo.
- **Item 3:** `pipeline-daemon/index.py:50-54` muestra `logging.basicConfig(stream=sys.stdout)`. `ls /home/z/my-project/contexto_zai/mini-services-externos/pipeline-daemon/serve.log` → No such file.
- **Item 4 (Bug 3):** `pipeline_w3.py:486` muestra `proxy_resp = llm.call(messages=..., model=llm.get_default_model_heavy(), ...)`.
- **Item 4 (Bug 4):** `pipeline_w3.py:1011-1037` muestra la rama `if not proxy_disponible:` que publica pending_tasks sin cascada.
- **Item 5:** `estado_generator.py:458, 732, 952, 957` muestra los 4 strings placeholder. `cat /home/z/my-project/contexto_recuperacion/03_objetivo_proyecto.md` muestra `Proyecto sobre: contexto_compresion, configuracion_proyecto, validaciones, general, almacenamiento.` + comentario HTML `Objetivo derivado automáticamente`.
- **Item 6:** `estado_generator.py:_build_d4:449-458` muestra el regex y el fallback hueco.
- **Item 7:** `pipeline_w3.py:196, 210, 267` muestra los tres `return True, "Formato OK (Crítico omitido)"`.
- **Item 8:** `pipeline_auditoria.py:auditar_calidad:277-370` no busca los 5 placeholders. `auditar_calidad:319` solo chequea `\\*`, `\\-`, `\\(` (no `\\.`). `auditar_calidad:328` solo chequea `Proyecto sobre:` si `len(objetivo) < 500`.
- **Item 9:** `pipeline.py:1040-1044` y `pipeline_archivos.py:319-323` escriben `status="waiting_for_agent"` cuando `cascada_pending_tasks` o `nuevas_pending` son no vacíos (N3-consistentes). `pipeline_cascada.py` no marca este estado desde N1 o N2 — pero la invariante no está documentada.
- **Item 10:** `estado_generator.py:_build_g0_a` y `_build_g0_b` no leen `03_objetivo_proyecto.md` ni filtran por tema activo (verificable con `grep -n "_build_g0_a\|_build_g0_b" contexto_zai/generation/estado_generator.py`).

### Factor 12 — Antecedentes

- v7.1 (commit `4fd892d`) cerró F2/F5/F6/auditoría completa. v7.1.1 (commit `5dea4f6`) cerró los 7 fallos del daemon. v7.1.3 (commit `d69486a`) es la entrega final estabilizada.
- v6.19 F4 introdujo `source_sha256` en la metadata para `force_rebuild`. v7.2 lo reutiliza para "no regenerar si coincide".
- v6.20 F1 introdujo `_ciclo_w3` y la cascada N1→N2→N3. v6.20 F3 introdujo `_validar_resumen_critico_subagente` con los auto-aceptar. v6.20 también introdujo el atajo v6.20 en `_enriquecer_bloques_con_fallback`. v7.2 elimina ambos.
- v7.1 F2 introdujo `ejecutar_subagente_generacion` con la intención de usar la cascada, pero la implementación real llama `llm.call()` directo. v7.2 corrige la desviación.
- v4.0 introdujo `_build_d4`/`_build_a3`/`_build_a4` con regex y placeholders huecos. v7.2 los elimina y los sustituye por marcadores `pendiente_enriquecer_w3`.
- Sesión 18 del worklog canónico (2026-12-01) concilió los 4 bugs (H1, H2, H3a, H3b) y formalizó la regla de `status="waiting_for_agent"` para el agente CZAI.
- `/home/z/my-project/download/lista_unica_conciliacion_v7.2.md` consolida los 9 items originales + el item 10 añadido por el Director.

### Factor 13 — Alternativas descartadas

1. **Añadir un bypass para `ejecutar_subagente_generacion` que permita `llm.call()` directo cuando la cascada no tiene el método genérico.** Descartada: contradice la invariante "toda llamada al LLM pasa por la cascada" (item 4).
2. **Marcar `status="waiting_for_agent"` desde N1 o N2 cuando caen.** Descartada: el estado es una orden dirigida al agente CZAI (que ejecuta N3). N1 y N2 no necesitan al agente; solo N3 sí (item 9).
3. **Aceptar automáticamente cuando el Crítico no puede verificar y loguear warning.** Descartada: contradice GH-07 (veredicto desde ejecución mecánica). El Crítico debe rechazar y la tarea pasa a `pending_task` (item 7).
4. **Eliminar el regex de `_build_d4`/`_build_a3`/`_build_a4` y usar solo W3.** Descartada: el regex resuelve lo que puede (item 6). El W3 se invoca solo cuando el regex no atrapa nada.
5. **Refactorizar `Orchestrator.activate()` en una clase `DecisionTree`.** Descartada: NH18 (cambios quirúrgicos). v7.2 solo cambia el Caso 4, no refactoriza el árbol.
6. **Añadir un nuevo archivo `pipeline_decision.py` para la lógica de opciones.** Descartada: NH23 (no tocar lo no pedido). La lógica vive en `Orchestrator.activate()` y en el endpoint del daemon.
7. **Eliminar `auditar_calidad` y unificar todo en `auditar_workspace_completo`.** Descartada: NH23. v7.2 extiende `auditar_calidad` con los nuevos checks, no la elimina.
8. **Cambiar `MAX_ITER_W3` a 10 para dar más reintentos al Crítico.** Descartada: factor 6 (no tocar config del W3 sin conciliación). `MAX_ITER_W3=5` se mantiene.
9. **Añadir timestamps timezone-aware a los pasos P1-P19.** Descartada: NH23. v7.2 usa `time.time()` (epoch segundos) como el resto del pipeline.
10. **Sustituir `OrchestratorResult` por un modelo pydantic nuevo.** Descartada: NH23 + factor 6. v7.2 reutiliza `OrchestratorResult` y añade el campo `opciones` como `list[dict]` opcional.

---

## 5. Criterios de aceptación verificables mecánicamente

> Todos los criterios son grep/test/curl ejecutables en ambos entornos (NH29). Cada criterio incluye el comando de verificación y el resultado esperado. Los criterios se verifican con datos reales del workspace (`/home/z/my-project/contexto_recuperacion/`, 22 bloques).

### Item 1 — Auditar antes de regenerar cuando el contexto existe

- **I1.1.** `grep` en `pipeline.py` confirma que existe una rama "si `source_sha256` coincide y workspace existe, no invocar `RecoveryCycle`".
  ```bash
  grep -nE "source_sha256_previo == source_sha256_actual|hash coincide|auditar primero|no_regenerar_si_hash_coincide" contexto_zai/pipeline.py
  ```
  Resultado esperado: ≥1 coincidencia que muestra la rama.
- **I1.2.** Test ejecutable: con workspace real (22 bloques) y un archivo source con hash idéntico al de `_metadata.json["source_sha256"]`, ejecutar `pipeline.ampliar_contexto(...)`. Verificar que `RecoveryCycle` NO se invoca (no aparecen logs `v6.x RecoveryCycle` nuevos) y que `auditar_workspace_completo` sí se ejecuta.
  ```bash
  cd contexto_zai && python -m tests.test_auditar_antes_regenerar_v72
  ```
- **I1.3.** `grep` en `pipeline.py` confirma que la invocación a `AuditorWorkspace.auditar_workspace_completo` ocurre antes que cualquier `RecoveryCycle(...)` cuando el workspace existe.
  ```bash
  grep -nE "auditar_workspace_completo|RecoveryCycle\(" contexto_zai/pipeline.py
  ```
  Resultado esperado: `auditar_workspace_completo` aparece antes que `RecoveryCycle(` en el flujo.

### Item 2 — Preguntar cuando chat_id no coincide

- **I2.1.** `grep` en `process/orchestrator.py` confirma que el Caso 4 devuelve `success=False` con `reason="workspace_exists_chat_id_differs"` y `opciones`.
  ```bash
  grep -nE "workspace_exists_chat_id_differs|opciones.*sobrescribir|opciones.*ampliar" contexto_zai/process/orchestrator.py
  ```
  Resultado esperado: ≥2 coincidencias.
- **I2.2.** `grep` en `mini-services-externos/pipeline-daemon/index.py` confirma que existe el endpoint `POST /elegir-opcion-contexto`.
  ```bash
  grep -nE "/elegir-opcion-contexto|elegir_opcion_contexto" contexto_zai/mini-services-externos/pipeline-daemon/index.py
  ```
  Resultado esperado: ≥1 coincidencia.
- **I2.3.** Test ejecutable: con workspace real y `chat_id_actual` distinto del de metadata, ejecutar `orch.activate()`. Verificar que devuelve `success=False, reason="workspace_exists_chat_id_differs"` y `opciones` con 4 entradas.
  ```bash
  cd contexto_zai && python -m tests.test_chat_id_diff_options_v72
  ```

### Item 3 — Log estructurado de los 19 pasos

- **I3.1.** `grep` en `mini-services-externos/pipeline-daemon/index.py` confirma que existe `RotatingFileHandler` con `serve.log`, `maxBytes=10*1024*1024` (o `10485760`), `backupCount=3`.
  ```bash
  grep -nE "RotatingFileHandler|serve\.log|maxBytes|backupCount" contexto_zai/mini-services-externos/pipeline-daemon/index.py
  ```
  Resultado esperado: ≥4 coincidencias con los valores correctos.
- **I3.2.** `grep` en `pipeline.py` confirma que cada paso P1-P19 marca inicio y fin con duración y resultado.
  ```bash
  grep -nE "P(1[0-9]|[1-9]) inicio|P(1[0-9]|[1-9]) fin|duracion_ms|resultado=OK|resultado=FALLO" contexto_zai/pipeline.py | wc -l
  ```
  Resultado esperado: ≥38 (19 pasos × 2 marcas mínimo: inicio + fin).
- **I3.3.** Test ejecutable: levantar el daemon, invocar `POST /pipeline-run` con un workspace de prueba, verificar que `serve.log` contiene las 19 marcas P1-P19.
  ```bash
  cd contexto_zai && python -m tests.test_log_estructurado_p1_p19_v72
  ```

### Item 4 — Toda tarea con LLM pasa por W3 → cascada → N1→N2→N3

- **I4.1 (Bug 3).** `grep` en `pipeline_w3.py` confirma que `ejecutar_subagente_generacion` NO contiene `proxy_resp = llm.call(...)` (la línea 486 actual).
  ```bash
  grep -nE "proxy_resp = llm\.call\(" contexto_zai/pipeline_w3.py
  ```
  Resultado esperado: la coincidencia que estaba en `ejecutar_subagente_generacion` (línea 486) desaparece. Pueden quedar las de `_llamar_cascada_llm` (línea 890) y `_validar_resumen_critico_subagente` (línea 241) — esas son del Crítico interno, no de `ejecutar_subagente_generacion`.
- **I4.2 (Bug 3).** `grep` en `pipeline_w3.py` confirma que `ejecutar_subagente_generacion` invoca `CascadaAccesoLLM.procesar_tarea` o un método nuevo `procesar_tarea_generacion`.
  ```bash
  grep -nE "CascadaAccesoLLM\.procesar_tarea|procesar_tarea_generacion" contexto_zai/pipeline_w3.py
  ```
  Resultado esperado: ≥1 coincidencia dentro de `ejecutar_subagente_generacion`.
- **I4.3 (Bug 4).** `grep` en `pipeline_w3.py` confirma que `_enriquecer_bloques_con_fallback` NO contiene la rama `if not proxy_disponible:` que publica pending_tasks sin cascada.
  ```bash
  grep -nE "if not proxy_disponible|proxy_caido|v6\.20\.proxy_caido" contexto_zai/pipeline_w3.py
  ```
  Resultado esperado: 0 coincidencias en código activo (pueden quedar en comentarios históricos del docstring).
- **I4.4 (Bug 4).** `grep` en `pipeline_w3.py` confirma que `_enriquecer_bloques_con_fallback` siempre llama `CicloW3._ciclo_w3` para cada bloque sin RESUMEN, sin rama condicional.
  ```bash
  grep -nE "_ciclo_w3\(bloque" contexto_zai/pipeline_w3.py
  ```
  Resultado esperado: la llamada está en el cuerpo principal del loop, sin `if proxy_disponible:` alrededor.
- **I4.5.** `grep` en `pipeline_cascada.py` confirma que existe `procesar_tarea_generacion` (o que `procesar_tarea` acepta `TareaGeneracion`).
  ```bash
  grep -nE "procesar_tarea_generacion|TareaGeneracion" contexto_zai/pipeline_cascada.py
  ```
  Resultado esperado: ≥1 coincidencia (el método nuevo o la clase nueva).
- **I4.6.** Test ejecutable: con `ZaiLLM` mockeado para devolver 429 siempre, invocar `CicloW3.ejecutar_subagente_generacion(prompt=..., tipo_validador="d4", ...)`. Verificar que: (a) N1 (worker Bun) se intenta, (b) N2 (proxy) cae con 429, (c) N3 publica `pending_task` con `tipo="generacion_texto"`. No se devuelve `ultima_respuesta` sin validar.
  ```bash
  cd contexto_zai && python -m tests.test_w3gen_cascada_completa_v72
  ```

### Item 5 — Eliminar placeholders que dan falsos positivos

- **I5.1.** `grep` en `estado_generator.py` confirma que `_build_d4` NO devuelve `"No se identifican restricciones explícitas"`.
  ```bash
  grep -nE 'return "No se identifican restricciones explícitas' contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: 0 coincidencias en código activo.
- **I5.2.** `grep` en `estado_generator.py` confirma que `_build_a3` NO devuelve `"No se identifican errores abiertos"`.
  ```bash
  grep -nE 'return "No se identifican errores abiertos' contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: 0 coincidencias en código activo.
- **I5.3.** `grep` en `estado_generator.py` confirma que `_build_a4` NO devuelve `"esperar la siguiente instrucción del Director"` ni `"El agente respondió al último intercambio"`.
  ```bash
  grep -nE "esperar la siguiente instrucción del Director|El agente respondió al último intercambio" contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: 0 coincidencias en código activo (pueden quedar en docstrings históricos).
- **I5.4.** `grep` en `estado_generator.py` confirma que los fallbacks ahora devuelven el marcador `<!-- pendiente_enriquecer_w3:{seccion} -->`.
  ```bash
  grep -nE "pendiente_enriquecer_w3:(d4|a3|a4)" contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: ≥3 coincidencias (una por sección).
- **I5.5.** `grep` en `estado_generator.py` confirma que `_extraer_objetivo_de_bloques` NO contiene un `return f"Proyecto sobre: ..."` (string activo que genera el placeholder, no comentario histórico).
  ```bash
  grep -nE 'return f?"Proyecto sobre:|return "Proyecto sobre:' contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: 0 coincidencias en código activo (pueden quedar referencias en docstrings/comentarios históricos como las líneas 1073 y 1429 actuales).
- **I5.6.** Tras regenerar `03_objetivo_proyecto.md` con v7.2, `cat /home/z/my-project/contexto_recuperacion/03_objetivo_proyecto.md` NO contiene `"Proyecto sobre:"` ni `"Objetivo derivado automáticamente"`.
  ```bash
  grep -cE "Proyecto sobre:|Objetivo derivado automáticamente" /home/z/my-project/contexto_recuperacion/03_objetivo_proyecto.md
  ```
  Resultado esperado: 0.

### Item 6 — Estructura por regex sin placeholder + W3 cuando haga falta

- **I6.1.** `grep` en `estado_generator.py` confirma que `_build_d4`/`_build_a3`/`_build_a4` mantienen el regex (constantes `_ERROR_PATTERNS`, `_PALABRAS_PENDIENTE`, etc.) pero con marcador en el fallback.
  ```bash
  grep -nE "_ERROR_PATTERNS|_PALABRAS_PENDIENTE|patterns\s*=" contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: las constantes siguen existiendo (backward compatibility).
- **I6.2.** `grep` en `estado_generator.py` confirma que cuando hay `launcher`, los `_build_*` invocan `CicloW3.ejecutar_subagente_generacion` (ya implementado en v7.1, se mantiene).
  ```bash
  grep -nE "CicloW3\.ejecutar_subagente_generacion" contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: ≥3 coincidencias (una por sección).
- **I6.3.** Test ejecutable: con workspace real y `launcher` disponible, regenerar `00_estado_actual.md`. Verificar que las secciones D4, A3, A4 contienen texto real extraído (no los marcadores `pendiente_enriquecer_w3` ni los placeholders huecos).
  ```bash
  cd contexto_zai && python -m tests.test_secciones_estado_regex_w3_v72
  ```

### Item 7 — El Crítico soy yo, no el código

- **I7.1.** `grep` en `pipeline_w3.py` confirma que NO existe `return True, "Formato OK (Crítico omitido)"` (las líneas 196, 210, 267 actuales se eliminan).
  ```bash
  grep -nE "Formato OK \(Crítico omitido\)|Crítico omitido" contexto_zai/pipeline_w3.py
  ```
  Resultado esperado: 0 coincidencias en código activo.
- **I7.2.** `grep` en `pipeline_w3.py` confirma que `_validar_resumen_critico_subagente` devuelve `False` con motivo claro cuando el LLM no está disponible.
  ```bash
  grep -nE "return False, .*Crítico.*no disponible|return False, .*config no disponible|return False, .*llamada LLM falló" contexto_zai/pipeline_w3.py
  ```
  Resultado esperado: ≥3 coincidencias (una por cada caso que antes auto-aceptaba).
- **I7.3.** Test ejecutable: con `ZaiLLM` mockeado para lanzar excepción siempre, invocar `_validar_resumen_critico_subagente`. Verificar que devuelve `(False, motivo)` y la tarea pasa a `pending_task` (no se acepta automáticamente).
  ```bash
  cd contexto_zai && python -m tests.test_critico_no_auto_acepta_v72
  ```

### Item 8 — La auditoría verifica calidad de contenido

- **I8.1.** `grep` en `pipeline_auditoria.py` confirma que `auditar_calidad` busca los 5 placeholders incondicionalmente.
  ```bash
  grep -nE "Proyecto sobre:|Objetivo derivado automáticamente|No se identifican restricciones explícitas|No se identifican errores abiertos|esperar la siguiente instrucción del Director|El agente respondió al último intercambio" contexto_zai/pipeline_auditoria.py
  ```
  Resultado esperado: ≥5 coincidencias (una por placeholder buscado).
- **I8.2.** `grep` en `pipeline_auditoria.py` confirma que el check de `Proyecto sobre:` en `03_objetivo` es incondicional (sin `and len(objetivo) < 500`).
  ```bash
  grep -nE "Proyecto sobre:.*and len|if \"Proyecto sobre:\" in objetivo and" contexto_zai/pipeline_auditoria.py
  ```
  Resultado esperado: 0 coincidencias (el check incondicional reemplaza al condicional).
- **I8.3.** `grep` en `pipeline_auditoria.py` confirma que el check de escapes en G0.B incluye `\\.` además de `\\*`, `\\-`, `\\(`.
  ```bash
  grep -nE '\\\\\*|\\\\\\.|\\\\\\-|\\\\\\(' contexto_zai/pipeline_auditoria.py
  ```
  Resultado esperado: ≥4 coincidencias (los 4 escapes).
- **I8.4.** Test ejecutable: con workspace real, ejecutar `AuditorWorkspace.auditar_workspace_completo(ws)`. Verificar que detecta las carencias de contenido (el `03_objetivo_proyecto.md` con `Proyecto sobre:` se encola como `pending_task` con `tipo="objetivo_proyecto"`).
  ```bash
  cd contexto_zai && python -m tests.test_auditoria_calidad_contenido_v72
  ```
  Resultado esperado: ≥1 `pending_task` con `tipo="objetivo_proyecto"` (porque el workspace real tiene `Proyecto sobre:`).

### Item 9 — Regla de `status="waiting_for_agent"`

- **I9.1.** `grep` en `pipeline.py`, `pipeline_archivos.py`, `pipeline_cascada.py` confirma que el único punto que escribe `status="waiting_for_agent"` está después de detectar `cascada_pending_tasks` o `nuevas_pending` no vacío (salida de N3).
  ```bash
  grep -nE 'status="waiting_for_agent"|status=.waiting_for_agent.' contexto_zai/pipeline.py contexto_zai/pipeline_archivos.py contexto_zai/pipeline_cascada.py
  ```
  Resultado esperado: ≥2 coincidencias (pipeline.py:1042, pipeline_archivos.py:321); 0 coincidencias dentro de `_nivel1_worker_bun` o `_nivel2_proxy_zai`.
- **I9.2.** `grep` en `pipeline_cascada.py` confirma que `_nivel1_worker_bun` y `_nivel2_proxy_zai` NO escriben `status="waiting_for_agent"`.
  ```bash
  grep -nE "def _nivel1_worker_bun|def _nivel2_proxy_zai|def _nivel3_subagentes" contexto_zai/pipeline_cascada.py
  ```
  Resultado esperado: 3 definiciones; solo `_nivel3_subagentes` (o su caller en `procesar_tarea`) puede escribir `status="waiting_for_agent"`.
- **I9.3.** `grep` en `pipeline-daemon/index.py` confirma que el endpoint `/status` expone `daemon_status` (incluyendo `waiting_for_agent`).
  ```bash
  grep -nE "daemon_status|waiting_for_agent|/status" contexto_zai/mini-services-externos/pipeline-daemon/index.py
  ```
  Resultado esperado: ≥3 coincidencias.

### Item 10 — Estructura correcta de 03 y 00

- **I10.1.** `grep` en `estado_generator.py` confirma que `_build_g0_a` extrae SOLO la sección G0.A del `03_objetivo_proyecto.md` (no el archivo entero como hace hoy con `read_text(...)`).
  ```bash
  grep -nE "## G0\.A|G0\.B|extraer_seccion_g0_a|split.*G0\.A|G0\.A.*G0\.B" contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: ≥1 coincidencia que muestra la extracción de la sección G0.A (delimitada por `## G0.A` hasta `## G0.B` o fin de archivo).
- **I10.2.** `grep` en `estado_generator.py` confirma que `_build_g0_b` identifica el tema activo por `ultimo_timestamp` en el fallback (cuando `tema_actual` es vacío), NO por `list(tema_a_archivo.keys())[0]`.
  ```bash
  grep -nE "ultimo_timestamp|list\(tema_a_archivo\.keys\(\)\)\[0\]|tema_activo_por_timestamp|bloque_mas_reciente" contexto_zai/generation/estado_generator.py
  ```
  Resultado esperado: ≥1 coincidencia con `ultimo_timestamp` o `bloque_mas_reciente`; la coincidencia `list(tema_a_archivo.keys())[0]` desaparece del fallback (puede quedar como comentario histórico).
- **I10.3.** Test ejecutable: con workspace real (22 bloques), regenerar `00_estado_actual.md`. Verificar que: (a) G0.A es idéntico al contenido entre `## G0.A` y `## G0.B` del `03_objetivo_proyecto.md` (espejo de la sección, no del archivo entero); (b) G0.B solo contiene RESUMENES del tema activo (no de los 22 bloques).
  ```bash
  cd contexto_zai && python -m tests.test_estructura_03_00_v72
  ```

### Cierre del ciclo

- **E1.** Existe entrada en el worklog canónico para la sesión con el cierre formal v7.2 (al final del elemento I).
- **E2.** Existen spec v7.2 y plan v7.2 en `Documentos/`.
- **E3.** El diff entre el repositorio actualizado y la entrega es cero (verificación del script de entrega).
- **E4.** El veredicto JSON del Gauntlet no tiene items fallados (cada criterio I1-I10 + E1-E4 se verifica individualmente).
- **E5.** El workspace real `/home/z/my-project/contexto_recuperacion/03_objetivo_proyecto.md` NO contiene `Proyecto sobre:` tras regeneración (verificación con `grep -c "Proyecto sobre:" /home/z/my-project/contexto_recuperacion/03_objetivo_proyecto.md` → 0).
- **E6.** El log `serve.log` existe tras una corrida del daemon y contiene las 19 marcas P1-P19.

### Portabilidad NH29

- **P29.1.** Todos los imports son relativos al paquete `contexto_zai/` o usan auto-config de `sys.path`. Sin rutas absolutas hardcodeadas (excepto `/home/z/my-project` en `pipeline-daemon/index.py:42` que ya existe en v7.1 y se mantiene).
- **P29.2.** Las rutas a archivos del workspace usan `pathlib.Path` con separadores portátiles.
- **P29.3.** Todos los archivos se escriben con `encoding="utf-8"` explícito.
- **P29.4.** Fines de línea: los archivos Python se entregan con LF.
- **P29.5.** Las sentencias de prueba (`python -m tests.test_*`) son ejecutables en Windows y Linux. Los tests no usan comandos exclusivos de un entorno.
- **P29.6.** Ningún comando del baremo depende de herramientas solo disponibles en un entorno (`grep` está disponible en ambos vía Git Bash en Windows).

---

## 6. Invariantes que no se tocan (factor 6 de protección — recapitulación)

Los siguientes símbolos y grafos NO se modifican en v7.2. Cualquier cambio en ellos requiere re-conciliación C1.

### Símbolos intocables

| Símbolo | Archivo | Línea(s) | Razón |
|---|---|---|---|
| `CicloW3._ciclo_w3` | `pipeline_w3.py` | 700-820 | Bucle interno del W3 para bloques (factor 6). |
| `CicloW3._validar_resumen_w3` | `pipeline_w3.py` | 100-155 | Validador de formato del RESUMEN (factor 6). |
| `CicloW3._validar_resumen_critico_subagente` (excepto las 3 líneas de item 7) | `pipeline_w3.py` | 157-267 | Crítico de fidelidad del RESUMEN (factor 6). v7.2 solo elimina los 3 `return True, "Formato OK (Crítico omitido)"`. |
| `PROMPT_FUSIONADO_W1W2W3` | `pipeline_w3.py` | 50-86 | Prompt del enriquecimiento de bloques (factor 6). |
| `PROMPT_OBJETIVO_DESDE_RESUMENES` | `pipeline_w3.py` | 1359-1384 | Prompt del W3gen para objetivo (factor 6). |
| `PROMPT_D4_RESTRICCIONES` | `pipeline_w3.py` | 1387-1419 | Prompt del W3gen para D4 (factor 6). |
| `PROMPT_A3_ERRORES` | `pipeline_w3.py` | 1422-1453 | Prompt del W3gen para A3 (factor 6). |
| `PROMPT_A4_INSTRUCCIONES` | `pipeline_w3.py` | 1456-1486 | Prompt del W3gen para A4 (factor 6). |
| `_validar_objetivo_critico` | `pipeline_w3.py` | 280-317 | Validador Crítico para objetivo (factor 6). |
| `_validar_d4_critico` | `pipeline_w3.py` | 319-340 | Validador Crítico para D4 (factor 6). |
| `_validar_a3_critico` | `pipeline_w3.py` | 342-363 | Validador Crítico para A3 (factor 6). |
| `_validar_a4_critico` | `pipeline_w3.py` | 365-387 | Validador Crítico para A4 (factor 6). |
| `CascadaAccesoLLM.procesar_tarea` | `pipeline_cascada.py` | 887-1000 | Método principal de la cascada para bloques (factor 6). v7.2 puede AÑADIR `procesar_tarea_generacion` o wrapper, no modificar este. |

### Grafos intocables

- **Grafo de la cascada** (N1 worker Bun → N2 proxy Z.ai → N3 subagentes del agente CZAI).
- **Grafo del ciclo W3** (llamada cascada → validación Crítico → reintento con feedback hasta `MAX_ITER_W3`).
- **Grafo del bucle D7** (detectar → construir → ejecutar → re-auditar).
- **Grafo del subproceso de archivos** (4 pasos: estado → decisiones → índice → objetivo).
- **Los 7 pasos del pipeline** en el orden conciliado.
- **La API pública** de `ContextoPipeline`.

### Lo que se mantiene fuera del alcance (va a re-conciliación C1 si se detecta)

- **Refactor del `EstadoGenerator._build_d2`, `_build_d3`, `_build_a1`, `_build_a2`.** No están en la conciliación v7.2. Si se detecta que sus salidas empeoran por los cambios de items 5/6/10, NO se tocan.
- **Cambios en `DecisionesGenerator` o `IndiceGenerator`.** No están en la conciliación v7.2.
- **Cambios en `Exchange` o `Message` modelos.** v7.2 no toca los modelos de intercambio.
- **Cambios en `SubagentLauncher` / `ProcesadorIntercambios`.** v7.2 los reutiliza sin modificar.
- **Cambios en las implementaciones de Zai** (`platforms/zai/*`). v7.2 no toca la abstracción de plataforma.
- **Cambios en mini-servicios** (`worker-cascade`, `subagent-proxy`, `jwt-bridge`, `task-bridge`). v7.2 solo toca `pipeline-daemon` (items 2 y 3).

---

## 7. Principios conciliados que se respetan

- **P1.** La auditoría detecta; las `pending_tasks` enrutan; el módulo responsable ejecuta. La auditoría NO ejecuta (item 8 amplía la detección, no la ejecución).
- **P2.** El subproceso invoca al W3 cuando necesita LLM; el W3 llama a la cascada y valida con el Crítico; el subproceso escribe. El subproceso NO accede al LLM directo.
- **P3.** Los 7 pasos del pipeline se ejecutan en orden conciliado. v7.2 no añade ni quita pasos (item 3 solo añade marcaje de log, no pasos nuevos).
- **P4.** La cascada es acceso al LLM. El W3 la usa. El subproceso de archivos usa el W3. No se mezclan (item 4 formaliza: `ejecutar_subagente_generacion` también usa la cascada).
- **P5.** El grafo de flujo de cada subproceso se mantiene. v7.2 solo añade entradas/salidas (endpoint `/elegir-opcion-contexto`, método `procesar_tarea_generacion`), no cambia la topología.
- **P6.** Worklog se actualiza al cierre de cada elemento del DCEPI, no todo al final.
- **P7.** Cambios quirúrgicos, no reescribir archivos completos (NH18). v7.2 no crea archivos nuevos; modifica los existentes con edits puntuales.
- **P8.** Sin hardcoding (NH21). Los placeholders son marcadores estructurados (`<!-- pendiente_enriquecer_w3:{seccion} -->`), no strings mágicos. Los `tipo` son constantes.
- **P9.** Datos reales, no mocks ni fallbacks para validar (NH25). Los tests I1.2, I2.3, I3.3, I4.6, I6.3, I7.3, I8.4, I10.3 se ejecutan con el workspace real (22 bloques en `/home/z/my-project/contexto_recuperacion/`).
- **P10.** El Crítico soy yo (el agente CZAI), no el código. El código no acepta automáticamente (item 7). El agente CZAI decide con evidencia real (GH-07).
- **P11.** El `status="waiting_for_agent"` se marca solo en N3 de la cascada (item 9). N1 y N2 no lo marcan.
- **P12.** Cuando el contexto existe (hash coincide), auditar primero, no regenerar (item 1).
- **P13.** Cuando `chat_id` difiere, presentar 4 opciones al Director (item 2). El pipeline no decide automáticamente.

### NH aplicadas

- **NH1 — Diagnóstico antes de actuar.** Diagnóstico en Factor 2 con causa raíz por cada item.
- **NH2 — Probar todo código antes de entregar.** Tests en §5: I1.2, I2.3, I3.3, I4.6, I6.3, I7.3, I8.4, I10.3.
- **NH6 — Entregar en `/home/z/my-project/download/`.** Aplica al elemento I (no a esta spec).
- **NH14 — No decisiones de arquitectura sin consenso.** v7.2 NO crea archivos nuevos; las decisiones menores (dónde vive `procesar_tarea_generacion`) son NH22.
- **NH18 — Cambios quirúrgicos, no reescribir.** Tabla §3 lista cambios puntuales por archivo, no reescrituras.
- **NH21 — No hardcoding.** Los marcadores `pendiente_enriquecer_w3` son estructurados; los `tipo` son constantes; los validadores son funciones nombradas.
- **NH23 — Solo tocar lo que el Director pide.** §6 lista lo que se mantiene fuera del alcance.
- **NH25 — Datos reales.** Tests se ejecutan sobre el workspace real (commit `d69486a`, 22 bloques).
- **NH27 — Gauntlet por elemento.** §5 define criterios verificables; el Gauntlet de E se pasa al contrastar la spec contra la conciliación.
- **NH29 — Portabilidad dual.** §5 final con 6 puntos P29.
- **Factor 6 de protección.** §6 lista los grafos y algoritmos que no se tocan.

---

## 8. Panel de checkmarks R29 (lenguaje natural del Director)

> Cada checkmark se redacta en lenguaje natural, sin jerga técnica. El detalle técnico queda en el worklog como evidencia (R29 punto 7). El panel se actualiza al cierre de cada elemento; esta es la base del elemento E.

### Panel E — Especificación v7.2

- [x] **¿Qué falla hoy y no puede seguir así?** — Sí, 10 items: el workspace existente se pisa sin auditar; no se presentan opciones al Director cuando el chat_id difiere; no hay log estructurado de los 19 pasos; el W3gen llama al LLM directo sin cascada (Bug 3); el atajo v6.20 salta la cascada cuando N2 cae (Bug 4); los placeholders dan falsos positivos; la auditoría no verifica calidad de contenido; el Crítico acepta automáticamente cuando no puede verificar; el status `waiting_for_agent` no tiene dueño formal; la estructura de 03 y 00 es incorrecta. (Evidencia: Factor 1.)
- [x] **¿Por qué falla (causa raíz)?** — Sí, por item, en Factor 2.
- [x] **¿Dónde falla?** — Sí, listado en Factor 3 con archivo, símbolo y línea.
- [x] **¿Cómo lo reproduzco yo?** — Sí, 9 pasos ejecutables en Factor 4 sobre el workspace actual.
- [x] **¿Qué debe pasar después?** — Sí, 10 objetivos concretos en Factor 5.
- [x] **¿Qué NO se toca (perímetro protegido)?** — Sí, listado en Factor 6 + §6 con tabla de símbolos intocables.
- [x] **¿Qué necesito para empezar?** — Sí, 10 precondiciones en Factor 7.
- [x] **¿Qué no puede cambiar durante la implementación (invariantes)?** — Sí, 10 invariantes en Factor 8.
- [x] **¿Qué puede romperse y cómo se mitiga?** — Sí, 6 impactos en Factor 9 con su mitigación.
- [x] **¿Qué tan grave es?** — Sí: alta, justificada en Factor 10.
- [x] **¿Qué evidencia respalda cada afirmación?** — Sí, listado en Factor 11 con referencias a líneas de código y estado del workspace.
- [x] **¿De dónde viene esto?** — Sí, en Factor 12, referencia a v7.1, v7.1.1, v7.1.3, v6.19, v6.20, v4.0 y la conciliación de la sesión 18 del worklog.
- [x] **¿Qué alternativas se descartaron y por qué?** — Sí, 10 alternativas descartadas en Factor 13.
- [x] **¿Tabla de alcance?** — Sí, §3 — ningún archivo nuevo, 10 archivos modificados con cambios quirúrgicos, ningún archivo eliminado, 3 archivos de cierre.
- [x] **¿Criterios de aceptación verificables?** — Sí, 32 criterios en §5 (I1.1-I1.3, I2.1-I2.3, I3.1-I3.3, I4.1-I4.6, I5.1-I5.6, I6.1-I6.3, I7.1-I7.3, I8.1-I8.4, I9.1-I9.3, I10.1-I10.3, E1-E6, P29.1-P29.6), cada uno con comando de verificación.
- [x] **¿Portabilidad dual Windows+Linux (NH29)?** — Sí, 6 puntos en §5 final.

### Subpanel — los 10 items de la conciliación

- [x] **Item 1 — Auditar antes de regenerar.** Especificado en Factor 1, Factor 2, Factor 5, §3 (`pipeline.py`, `process/orchestrator.py`), §5 (I1.1-I1.3).
- [x] **Item 2 — Preguntar cuando chat_id difiere.** Especificado en Factor 1, Factor 2, Factor 5, §3 (`process/orchestrator.py`, `pipeline-daemon/index.py`), §5 (I2.1-I2.3).
- [x] **Item 3 — Log estructurado P1-P19.** Especificado en Factor 1, Factor 2, Factor 5, §3 (`pipeline-daemon/index.py`, `pipeline.py`), §5 (I3.1-I3.3).
- [x] **Item 4 — Cascada sin atajos (Bug 3 + Bug 4).** Especificado en Factor 1, Factor 2, Factor 5, §3 (`pipeline_w3.py`, `pipeline_cascada.py`), §5 (I4.1-I4.6).
- [x] **Item 5 — Eliminar placeholders.** Especificado en Factor 1, Factor 2, Factor 5, §3 (`estado_generator.py`), §5 (I5.1-I5.6).
- [x] **Item 6 — Regex sin placeholder + W3.** Especificado en Factor 1, Factor 2, Factor 5, §3 (`estado_generator.py`), §5 (I6.1-I6.3).
- [x] **Item 7 — El Crítico soy yo.** Especificado en Factor 1, Factor 2, Factor 5, §3 (`pipeline_w3.py`), §5 (I7.1-I7.3).
- [x] **Item 8 — Auditoría verifica calidad.** Especificado en Factor 1, Factor 2, Factor 5, §3 (`pipeline_auditoria.py`), §5 (I8.1-I8.4).
- [x] **Item 9 — Regla `waiting_for_agent`.** Especificado en Factor 1, Factor 2, Factor 5, §3 (`pipeline.py`, `pipeline_archivos.py`, `pipeline_cascada.py`, `pipeline-daemon/index.py`), §5 (I9.1-I9.3).
- [x] **Item 10 — Estructura 03/00 correcta.** Especificado en Factor 1, Factor 2, Factor 5, §3 (`estado_generator.py`, `pipeline_archivos.py`), §5 (I10.1-I10.3).

### Subpanel — principios conciliados P1-P13

- [x] **P1 — La auditoría detecta, el pending_task enruta.** Especificado en Factor 5 (item 8 amplía detección), Factor 8 invariante (d).
- [x] **P2 — El subproceso invoca al W3, no accede al LLM directo.** Especificado en Factor 5 (item 4 formaliza para W3gen también), Factor 8 invariante (a).
- [x] **P4 — La cascada es acceso al LLM.** Especificado en Factor 8 invariante (a), (b).
- [x] **P10 — El Crítico soy yo.** Especificado en Factor 5 (item 7), Factor 8 invariante (c).
- [x] **P11 — `waiting_for_agent` solo en N3.** Especificado en Factor 5 (item 9), Factor 8 invariante (e).
- [x] **P12 — Auditar primero si hash coincide.** Especificado en Factor 5 (item 1), Factor 8 invariante (g).
- [x] **P13 — 4 opciones al Director.** Especificado en Factor 5 (item 2), Factor 8 invariante (f).

---

**Fin de la spec v7.2.**

> Esta especificación se emite como salida del elemento E (Especificación) del DCEPI en modo skill (subagente secuencial). Pasa a la valoración del Crítico (el agente CZAI principal) en el contraste final contra lo conciliado. Si el Crítico aprueba, habilita al subagente P (Plan) a emitir el plan v7.2; si rechaza, vuelve a E con feedback estructurado.
