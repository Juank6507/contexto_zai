# Spec v7.8 — Implementación conciliada de 6 tareas con baremo de runtime (ThreadingHTTPServer, Caso 4 terminal, fuente externa, cobertura gate, P14 eliminado, 00/03 sin placeholders)

**Versión:** 7.8
**Fecha:** 2026-12-16
**Estado:** Especificación emitida por el agente CZAI (sesión 27) para subsanar la omisión DCEPI del agente que empaquetó v7.8 originalmente — éste implementó y empaquetó las 6 tareas sin generar antes la spec ni el plan. La implementación ya está en sitio en el repo v7.8 (commits del agente original + corrección C4 #27/#30 de la sesión 26); la verificación estática (10 sentencias C4 del `update_czai.ps1`) pasa 10/10; el Gauntlet de runtime queda pendiente de validación del Director en Windows (I.3.b) por la limitación `no_automatizable` del sandbox (mata procesos en background; además el workspace `contexto_recuperacion` no está presente en el sandbox).
**Previa:** v7.7 (commit `76b5396`, rechazado por `MANIFIESTO_ENTREGA.txt` ausente) → v7.8 (commit `5015030`, rechazado por 2 items C4) → v7.8 corregido (sesión 26: fixes C4 #27/#30).
**Conciliación base:** conciliación v7.8 de 6 tareas con baremo de runtime, proporcionada por el Director (sesión 27). Esta spec la elabora el agente CZAI como artefacto DCEPI que el agente v7.8 original omitió.
**Worklog:** sesión 27 (continúa sobre la sesión 26 — corrección C4).
**Heurísticas aplicadas:** NH18 (parche quirúrgico), NH21 (sin hardcoding), NH25 (datos reales, no placeholders), NH29 (portabilidad dual).

---

## 1. Propósito

Subsanar la **violación grave del DCEPI** cometida por el agente que empaquetó v7.8 originalmente: implementó y empaquetó las 6 tareas sin generar antes la spec ni el plan (elementos D/C y P del DCEPI), lo que dejó la implementación sin contrato verificable y condujo al rechazo por umbral cero en 2 items C4 (sentencias 130 y 133 del `update_czai.ps1`). Esta spec formaliza el contrato que debería haber regido la implementación: las **6 tareas conciliadas** con su **baremo de runtime** contra el contexto real (`contexto_recuperacion`, 22 bloques, chat_id `1587a945`), sus **criterios de bloqueo Gauntlet**, los **criterios de cierre** y la **regla del Gauntlet** (sin test de runtime, sin PASS).

### 1.1 Diagnóstico que motiva v7.8

v7.7 (commit `76b5396`) fue rechazado por falta de `MANIFIESTO_ENTREGA.txt` (items C1/C2 del verificador). v7.8 añadió el manifiesto pero el agente saltó la fase DCEPI de spec+plan e implementó directamente, introduciendo 2 defectos de contenido que el verificador detectó por umbral cero:

- **C4 #27 (sentencia 130):** un comentario en `mini-services/pipeline-daemon/index.py` línea 268 dejaba la palabra `HTTPServer` tras quitar `ThreadingHTTPServer` — el verificador exige `ThreadingHTTPServer` presente y 0 `HTTPServer` residual.
- **C4 #30 (sentencia 133):** el símbolo `_enriquecer_bloques_post_run` permanecía 7 veces en `pipeline.py` (comentarios, docstrings y un alias backward-compat) cuando el verificador sólo tolera 1 ocurrencia en un comentario concreto que descarta.

Ambos se corrigieron en la sesión 26. Esta spec documenta el contrato completo de las 6 tareas para que el Gauntlet de runtime pueda evaluarlas contra el contexto real, y para que futuras versiones no recaigan en la omisión DCEPI.

### 1.2 Las 6 tareas conciliadas (resumen)

| # | Tarea | Archivo principal | Sentencia C4 estática | Estado estático |
|---|---|---|---|---|
| 1 | Servidor multi-hilo (ThreadingHTTPServer) | `mini-services/pipeline-daemon/index.py` | #130, #131 | PASS |
| 2 | Pipeline respeta Caso 4 como terminal | `pipeline.py` | #132 | PASS |
| 3 | Caso 4 cuando fuente externa + misma | `process/orchestrator.py` | #134 | PASS |
| 4 | cobertura_bloques no dispara cuando hashes coinciden | `pipeline_auditoria.py` | #135 | PASS |
| 5 | Eliminar P14 del código (no solo del log) | `pipeline.py` | #133 | PASS |
| 6 | 00 y 03 sin placeholders, generados por LLM con datos reales | `generation/estado_generator.py`, `processing/exchange_builder.py`, `pipeline_archivos.py`, `pipeline_w3.py` | #136, #137, #138, #139 | PASS |

La verificación estática (10 sentencias C4) es necesaria pero **no suficiente**: cada tarea exige además un test de runtime contra el contexto real (ver §3 y §9).

---

## 2. Las 6 tareas (detalle con baremo de runtime y mapeo al código)

### 2.1 Tarea 1 — Servidor multi-hilo (ThreadingHTTPServer)

**Qué se pide:** cambiar `HTTPServer` por `ThreadingHTTPServer` en el daemon para que el servidor pueda atender varias peticiones a la vez (el W3 pidiendo generar un archivo + el chat del Director + callbacks internos) sin bloquearse.

**Baremo de runtime:**
- Lanzar el daemon contra el `contexto_recuperacion` real (22 bloques). Mientras el pipeline corre, hacer `curl http://localhost:8088/health` → debe responder 200 en menos de 1 segundo (no timeout).
- El W3 debe poder invocar `/generar-estado` sin timeout. El log debe mostrar "endpoint /generar-estado atendido" sin "timed out".
- **No-regresión:** el daemon arranca, audita el workspace, detecta carencias — igual que antes.

**Criterio de bloqueo Gauntlet:** si `/health` no responde mientras el pipeline corre → FAIL. Si el log muestra "timed out" en cualquier endpoint → FAIL.

**Mapeo al código:** `mini-services/pipeline-daemon/index.py` — import en línea 37 (`from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler`); tipo del servidor en línea 97 (`self._server: Optional[ThreadingHTTPServer] = None`); instanciación en línea 270 (`self._server = ThreadingHTTPServer(("0.0.0.0", self._port), Handler)`). El servidor arranca en un thread daemon (línea 271-272). Para writes concurrentes se añadió `threading.Lock` (`_state_lock`) protegiendo `_daemon_status.json` y `_pending_tasks.json` (verificado por sentencia #131: `_state_lock` y `threading.Lock` presentes).

**Verificación estática:** sentencia C4 #130 (`ThreadingHTTPServer` presente, 0 `HTTPServer` residual) — PASS (sesión 26); sentencia C4 #131 (`_state_lock` y `threading.Lock` presentes) — PASS.

### 2.2 Tarea 2 — Pipeline respeta Caso 4 como terminal

**Qué se pide:** cuando el orchestrator devuelve `reason="workspace_exists_chat_id_differs"` con las 4 opciones, el pipeline se detiene inmediatamente. No continúa con los pasos 3-9. Persiste las opciones en `_daemon_status.json` con `status="waiting_for_agent"` y espera a que el Director elija.

**Baremo de runtime:**
- Lanzar el daemon contra el `contexto_recuperacion` real. El pipeline debe llegar al Caso 4 y detenerse ahí. El log NO debe mostrar "[Paso 3]", "[Paso 4]", "[Paso 5]" etc. después del Caso 4.
- `_daemon_status.json` debe quedar con `status="waiting_for_agent"` y opciones pobladas (4 opciones) inmediatamente después del Caso 4, no al final del pipeline.

**Criterio de bloqueo Gauntlet:** si el log muestra pasos después del Caso 4 → FAIL. Si `_daemon_status.json` no tiene `waiting_for_agent` al llegar al Caso 4 → FAIL.

**Mapeo al código:** `pipeline.py` líneas 300-307 — tras `orch.activate()`, si `getattr(result, "reason", "") == "workspace_exists_chat_id_differs"`, se loguea "[Paso 1] Caso 4 detectado — pipeline se detiene, esperando al Director (POST /elegir-opcion-contexto)" y se hace `return result` inmediato (no continúa a P3/P14/Paso4/Paso5/etc.). El orchestrator persiste las 4 opciones en `_daemon_status.json` con `status="waiting_for_agent"` antes de devolver el resultado (ver `process/orchestrator.py` líneas 317 y 641-670).

**Verificación estática:** sentencia C4 #132 (`workspace_exists_chat_id_differs` y `Caso 4 detectado` presentes en `pipeline.py`) — PASS.

### 2.3 Tarea 3 — Caso 4 cuando la fuente es externa + misma

**Qué se pide:** la bifurcación del Caso 4 no se decide solo por comparar hashes. Se decide así:
- Si la fuente es externa (viene de un chat exportado o archivo) **Y** los hashes coinciden → Caso 4 (el Director debe decidir qué hacer).
- Si la fuente es el chat actual del sandbox **Y** los hashes coinciden → Caso 2/3 (incremental, sin preguntar).
- Si los hashes difieren → la fuente cambió, camino distinto.

**Baremo de runtime:**
- Con el `contexto_recuperacion` real (fuente externa, hashes coinciden tras fijar `source_sha256_actual`), el pipeline debe ir al Caso 4.
- Si se simula que la fuente es el chat actual (mismo `chat_id` en metadata y en el gateway), debe ir al Caso 2/3.

**Criterio de bloqueo Gauntlet:** si con fuente externa + hashes coincidentes no va al Caso 4 → FAIL.

**Mapeo al código:** `process/orchestrator.py` líneas 251-317 — `_trigger_externo = (trigger.value == "explicito" and reason == "daemon_startup")` (línea 254-255); el bypass del JWT gate ocurre cuando `_trigger_externo` o cuando `reason` empieza con `opcion_elegida_` (líneas 257-279, modo `daemon_files_only`); el Caso 4 se decide cuando `_misma_fuente and not _trigger_externo and not _daemon_files_only` es falso o cuando la fuente difiere (líneas 267, 292-317), devolviendo `reason="workspace_exists_chat_id_differs"` con las 4 opciones.

**Verificación estática:** sentencia C4 #134 (`_trigger_externo` y `daemon_startup` presentes en `process/orchestrator.py`) — PASS.

### 2.4 Tarea 4 — cobertura_bloques no dispara cuando los hashes coinciden

**Qué se pide:** la auditoría no debe emitir `cobertura_bloques` cuando `source_sha256 == source_sha256_actual`. Cuando los hashes difieren, ahí sí puede comparar exchanges para identificar cuáles son nuevos.

**Baremo de runtime:**
- Con el `contexto_recuperacion` real (hashes coinciden tras la fijación), `_pending_tasks.json` NO debe contener ninguna task con `tipo: cobertura_bloques`.
- El log NO debe contener "cobertura_bloques detectada".

**Criterio de bloqueo Gauntlet:** si `_pending_tasks.json` tiene `cobertura_bloques` cuando los hashes coinciden → FAIL.

**Mapeo al código:** `pipeline_auditoria.py` líneas 672-699 y 787-794 — se computa `_sha_previo_gate` (de `source_sha256`) y `_sha_actual_gate` (de `source_sha256_actual`) del meta C-03; `_skip_cobertura = bool(_sha_previo_gate and _sha_actual_gate and _sha_previo_gate == _sha_actual_gate)` (línea 687-688). Cuando `_skip_cobertura` es verdadero, se loguea "v7.8 Task 4: misma fuente — cobertura_bloques NO se evalúa" y se omite la emisión (líneas 690-699, 787-794). El bug v7.7.1 T4 (fallback `_sha_actual or _sha_previo` que disparaba cobertura cuando faltaba `source_sha256_actual`) está corregido: ahora se exige que ambos hashes estén presentes **y** coincidan.

**Verificación estática:** sentencia C4 #135 (`_skip_cobertura` presente y `or _sha_previo_gate` ausente en `pipeline_auditoria.py`) — PASS.

### 2.5 Tarea 5 — Eliminar P14 del código (no solo del log)

**Qué se pide:** eliminar la invocación a `CicloW3._enriquecer_bloques_post_run` del flujo del pipeline. No basta con comentar la línea del log — el código que ejecuta el enriquecimiento residual debe desaparecer del flujo del pipeline v7.8.

**Baremo de runtime:**
- Lanzar el daemon y revisar el log → no debe aparecer "P14" ni "[Paso 3] enriquecimiento" ni mención al pipeline de 19 pasos.
- **Verificación de código:** `grep -n "P14\|_enriquecer_bloques_post_run" pipeline.py` → 0 resultados en el flujo del pipeline (puede existir la función en `pipeline_w3.py` pero no ser invocada desde `run()`).

**Criterio de bloqueo Gauntlet:** si el log menciona P14 o pipeline de 19 pasos → FAIL.

**Mapeo al código:** `pipeline.py` — el bloque P14 que invocaba `_enriquecer_bloques_post_run` está **eliminado del flujo** (líneas 309-339 documentan la eliminación; el `return result` del Caso 4 en línea 307 garantiza que el flujo no llega a P14 en el caso terminal, y en los demás casos el enriquecimiento vive en P3/Paso 4 vía `SubprocesoArchivos`, no vía P14). Tras la corrección de la sesión 26, `pipeline.py` tiene **0 ocurrencias** de `_enriquecer_bloques_post_run` (comentarios reescritos y alias backward-compat de la línea 2891 eliminado). El método sigue definido en `pipeline_w3.CicloW3` (línea 1094) pero **no se invoca desde `run()`**. La verificación de código del baremo pasa: `grep` → 0 resultados.

**Verificación estática:** sentencia C4 #133 (`_enriquecer_bloques_post_run` ausente de `pipeline.py` salvo el comentario descartado) — PASS (sesión 26, 0 ocurrencias).

### 2.6 Tarea 6 — 00 y 03 sin placeholders, generados por LLM con datos reales

**Qué se pide:**
- `00_estado_actual.md`: G0.B debe llevar SOLO el resumen del bloque_01 (no los 22). El tema activo debe ser el real (no "general"). G0.A debe ser referencia a 03, no texto hardcodeado.
- `03_objetivo_proyecto.md`: G0.B debe ser generada por LLM con datos reales de los bloques (no vacía). G0.A no debe ser texto hardcodeado estático. G0.C no debe ser texto crudo sin procesar.

**Baremo de runtime:**
- Tras lanzar el daemon y dejar que el pipeline complete (incluyendo el W3 generando los archivos), leer `00_estado_actual.md`:
  - G0.B debe contener solo el RESUMEN del bloque_01, no de los 22.
  - El tema activo debe ser un tema real extraído del último intercambio, no "general".
  - No debe contener placeholders (`__MODELO_AGENTE__`, `__DIRECTOR__`, etc.).
- Leer `03_objetivo_proyecto.md`:
  - G0.B debe tener más de 200 chars de contenido real generado por LLM.
  - No debe contener placeholders ni texto hardcodeado estático.
  - G0.C debe ser síntesis procesada, no texto crudo.

**Criterio de bloqueo Gauntlet:** si 00 tiene G0.B con más de un bloque → FAIL. Si 03 tiene G0.B vacía o con menos de 200 chars → FAIL. Si cualquiera tiene placeholders → FAIL.

**Mapeo al código (4 sub-tareas):**
- **6a** — `generation/estado_generator.py` `_build_g0_b`: lee SOLO el RESUMEN del `bloque_01.md` (no los 22). Verificación estática: sentencia C4 #136 (`bloque_01.md` y `SOLO el RESUMEN del bloque_01` presentes) — PASS.
- **6b** — `processing/exchange_builder.py` `build_from_workspace` (líneas 504-573): patrón regex para extraer el tema real del header del bloque (`**Temas en este archivo:** N (tema1, tema2, ...)`), líneas 547-573. Si no hay header, queda "general" como fallback (no como valor por defecto oculto).
- **6c** — `generation/estado_generator.py` `_build_g0_a` (líneas 1164-1211): devuelve `Ver [03_objetivo_proyecto.md](03_objetivo_proyecto.md).` como referencia, no texto hardcodeado estático. Verificación estática: sentencia C4 #137 (`Ver [03_objetivo_proyecto.md]` presente) — PASS.
- **6d** — `pipeline_archivos.py` `_generar_objetivo_con_llm` (líneas 1282-1430): genera G0.B con LLM; si la cascada falla, usa **fallback determinista** (bloque_01 RESUMEN), no deja la sección vacía. Verificación estática: sentencia C4 #138 (`fallback determinista` presente) — PASS.
- **6e** — `pipeline_w3.py` (líneas 2121, 2141): validadores del Crítico corregidos — el estado pide `## G0.A` + `## G0.B` + `## G1` (no `## G0.C`, que siempre rechazaba en 3 intentos fallidos). Verificación estática: sentencia C4 #139 (`## G0.A`, `## G0.B`, `## G1`, `## G0.C` presentes) — PASS.

---

## 3. Criterios de cierre de la implementación

La implementación v7.8 **no se da por terminada** hasta que se cumplan **TODAS** estas condiciones verificadas con datos reales del `contexto_recuperacion`:

1. El daemon arranca sin errores.
2. El pipeline llega al Caso 4 y se detiene (no continúa).
3. El servidor responde `/health` mientras el pipeline espera.
4. `_pending_tasks.json` no tiene `cobertura_bloques`.
5. El log no menciona P14 ni pipeline de 19 pasos.
6. `00_estado_actual.md` generado con G0.B solo del bloque_01, tema activo real, sin placeholders.
7. `03_objetivo_proyecto.md` generado con G0.B por LLM (>200 chars), sin placeholders.

Si cualquiera falla, se itera (corregir → volver a probar) hasta que todas pasan. Solo entonces se empaqueta v7.8.

**Nota sobre el cierre en el sandbox:** los puntos 1-7 son tests de runtime contra el contexto real (22 bloques, chat_id `1587a945`). El sandbox del agente CZAI **no puede ejecutarlos** (limitación `no_automatizable`: mata procesos en background, y el workspace `contexto_recuperacion` no está presente en el sandbox). Por tanto, el cierre lo valida el **Director en Windows (I.3.b)** tras aplicar la entrega, usando el baremo de runtime de §2. La verificación estática (10 sentencias C4, ver §5) es una **pre-condición** que el sandbox sí ejecutó (10/10 PASS) pero que no reemplaza el Gauntlet de runtime.

---

## 4. Regla del Gauntlet

Cada tarea tiene al menos un **criterio de bloqueo** que verifica comportamiento en runtime contra el contexto real (22 bloques, chat_id `1587a945`). El Gauntlet **no puede dar PASS** a una tarea sin que el test de runtime correspondiente pase. Si el test de runtime falla, el Gauntlet reporta FAIL y se itera.

El Gauntlet combina dos capas de verificación:

- **Capa estática (pre-condición, ejecutada en sandbox):** las 10 sentencias C4 del `update_czai.ps1` (líneas 130-139) verifican presencia/ausencia de marcadores en el código. Umbral cero: cualquier fallo invalida la entrega y vuelve al DCEPI (I.3.b). Estado actual: **10/10 PASS** (sesión 26).
- **Capa runtime (cierre, ejecutada por el Director en Windows):** los tests de runtime de §2 contra el `contexto_recuperacion` real. Sin esta capa, ninguna tarea se da por cerrada.

---

## 5. Verificación estática ejecutada (10 sentencias C4)

El verificador del Director (`update_czai.ps1`, función `Test-Funcionamiento`) ejecuta 10 sentencias C4 sobre el código extraído del zip. La sesión 26 las replicó exactamente contra el zip corregido (script `scripts/verify_v78_fixes.py` + `scripts/verify_package_v78.py`, `python3 -I`):

| # | Sentencia | Archivo | Resultado |
|---|---|---|---|
| 130 | `ThreadingHTTPServer` presente, 0 `HTTPServer` residual | `mini-services/pipeline-daemon/index.py` | PASS |
| 131 | `_state_lock` y `threading.Lock` presentes | `mini-services/pipeline-daemon/index.py` | PASS |
| 132 | `workspace_exists_chat_id_differs` y `Caso 4 detectado` | `pipeline.py` | PASS |
| 133 | `_enriquecer_bloques_post_run` ausente (salvo comentario descartado) | `pipeline.py` | PASS |
| 134 | `_trigger_externo` y `daemon_startup` | `process/orchestrator.py` | PASS |
| 135 | `_skip_cobertura` presente, `or _sha_previo_gate` ausente | `pipeline_auditoria.py` | PASS |
| 136 | `bloque_01.md` y `SOLO el RESUMEN del bloque_01` | `generation/estado_generator.py` | PASS |
| 137 | `Ver [03_objetivo_proyecto.md]` | `generation/estado_generator.py` | PASS |
| 138 | `fallback determinista` | `pipeline_archivos.py` | PASS |
| 139 | `## G0.A`, `## G0.B`, `## G1`, `## G0.C` | `pipeline_w3.py` | PASS |

Adicionalmente, `py_compile` sobre `pipeline.py` e `index.py` confirmó sintaxis válida (sin imports rotos por la eliminación del alias backward-compat de la línea 2891).

---

## 6. Entrega v7.8

Cuando todos los criterios (estáticos + runtime) pasan:

- **Empaquetado completo del repositorio** (todos los archivos, no solo modificados) — 300 archivos, sin `.git`.
- **`MANIFIESTO_ENTREGA.txt`** con SHA256 binario por archivo (rutas bare, 299 entradas — excluye el propio manifiesto por auto-referencia) + `VERSION: 7.8`.
- **Sentencia de actualización en GitHub** (PowerShell para Windows del Director) — referencia el zip como `contexto_zai_v7.8.zip` en `Downloads` (ver `plan_implementacion_v7.8.md` §4).
- **Verificación de integridad** (SHA256 del manifiesto vs archivos del zip) — umbral cero, 299/299 cuadran (sesión 26).
- **Spec y plan DCEPI** (este archivo + `plan_implementacion_v7.8.md`) incluidos en `Documentos/` — subsanan la omisión del agente v7.8 original.

**Nombre del paquete:** `contexto_zai_v7.8.zip` (exactamente), porque la sentencia de actualización generada por el otro agente lo referencia por ese nombre.

---

## 7. Trazabilidad y notas

- **Factor 6 (lo que no se toca):** `_ciclo_w3`, `_validar_resumen_w3`, `_validar_resumen_critico_subagente`, `PROMPT_FUSIONADO_W1W2W3`, la infraestructura de cascada LLM, y los módulos `pipeline_cascada.py`, `pipeline_d7.py`, `pipeline_archivos.py` en su lógica central. Las 6 tareas son parches quirúrgicos (NH18) sobre puntos concretos.
- **NH25 (datos reales, no placeholders):** la Tarea 6 es el cierre de esta heurística — los archivos 00 y 03 deben generarse con datos reales de los bloques, sin `__*__` ni texto hardcodeado estático.
- **Limitación declarada:** el Gauntlet de runtime no se ejecuta en el sandbox del agente (limitación `no_automatizable` heredada del veredicto v7.7). El Director lo ejecuta en Windows (I.3.b). El agente no claima PASS de runtime que no ejecutó.
- **Trazabilidad DCEPI:** esta spec (elemento D/C) + el plan (elemento P) + la implementación (elemento I, ya en sitio) + la verificación estática (capa C4) + el Gauntlet runtime (cierre, Director). La omisión del agente v7.8 original fue saltar D/C y P antes de I; esta sesión 27 los emite retrospectivamente para cerrar el ciclo.
