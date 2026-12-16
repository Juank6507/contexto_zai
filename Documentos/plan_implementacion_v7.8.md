# Plan v7.8 — Implementación de las 6 tareas conciliadas con baremo de runtime (fases quirúrgicas, verificación estática + Gauntlet runtime, sentencia PowerShell)

**Versión:** 7.8
**Fecha:** 2026-12-16
**Estado:** Plan emitido por el agente CZAI (sesión 27) para subsanar la omisión DCEPI del agente que empaquetó v7.8 originalmente. Se emite retrospectivamente: la implementación de las 6 tareas ya está en sitio (commits del agente original + corrección C4 #27/#30 de la sesión 26). Este plan documenta el cómo que debería haber regido la implementación, mapea cada tarea a sus archivos y cambios quirúrgicos, fija la verificación (estática ejecutada + runtime pendiente del Director), y registra la sentencia PowerShell de actualización.
**Spec referenciada:** `Documentos/spec_implementacion_v7.8.md` (6 tareas conciliadas con baremo de runtime, 7 criterios de cierre, regla Gauntlet).
**Previa:** v7.7 (commit `76b5396`) → v7.8 (commit `5015030`) → v7.8 corregido (sesión 26).
**Worklog:** sesión 27.
**Heurísticas aplicadas:** NH18 (parche quirúrgico), NH21 (sin hardcoding), NH25 (datos reales, no placeholders), NH29 (portabilidad dual).

---

## 1. Mapeo fases → tareas (cobertura 6/6)

| Fase | Tarea | Archivo(s) principal(es) | Cambio | Sentencia C4 | Factor 6 respetado |
|---|---|---|---|---|---|
| **F1** | T1 — ThreadingHTTPServer | `mini-services/pipeline-daemon/index.py` | `HTTPServer` → `ThreadingHTTPServer` + `threading.Lock` para writes concurrentes | #130, #131 | handler HTTP, lógica de endpoints |
| **F2** | T2 — Caso 4 terminal | `pipeline.py` | `return result` inmediato tras `reason="workspace_exists_chat_id_differs"` (no continúa P3-P9) | #132 | pasos 0, 3-9 del pipeline |
| **F3** | T3 — Caso 4 fuente externa | `process/orchestrator.py` | `_trigger_externo` (daemon_startup) → bypass JWT gate → Caso 4; `opcion_elegida_N` → modo `daemon_files_only` | #134 | lógica de hash comparison, recovery/incremental cycles |
| **F4** | T4 — cobertura gate | `pipeline_auditoria.py` | `_skip_cobertura` cuando `source_sha256 == source_sha256_actual`; sin fallback `_sha_actual or _sha_previo` | #135 | emisión de otras pending_tasks, bundle D9 |
| **F5** | T5 — P14 eliminado | `pipeline.py` | eliminación del bloque P14 (invocación a `_enriquecer_bloques_post_run`) del flujo + alias backward-compat | #133 | `CicloW3._enriquecer_bloques_post_run` (sigue definido en `pipeline_w3.py:1094`, no invocado) |
| **F6** | T6 — 00/03 sin placeholders | `generation/estado_generator.py`, `processing/exchange_builder.py`, `pipeline_archivos.py`, `pipeline_w3.py` | 6a G0.B solo bloque_01; 6b tema real del header; 6c G0.A ref a 03; 6d G0.B por LLM + fallback determinista; 6e validadores Crítico (G0.A+G0.B+G1, no G0.C) | #136, #137, #138, #139 | `_ciclo_w3`, `PROMPT_FUSIONADO_W1W2W3`, módulos de índice/decisiones |

Cobertura: **6/6 tareas** mapeadas a **6 fases**, cada una con su sentencia C4 estática de pre-condición y su test de runtime de cierre.

---

## 2. Detalle por fase (cambios quirúrgicos)

### F1 — Tarea 1: ThreadingHTTPServer (`mini-services/pipeline-daemon/index.py`)

- **Import:** línea 37 — `from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler`.
- **Tipo:** línea 97 — `self._server: Optional[ThreadingHTTPServer] = None`.
- **Instanciación:** línea 270 — `self._server = ThreadingHTTPServer(("0.0.0.0", self._port), Handler)`, arrancado en thread daemon (líneas 271-272).
- **Lock para writes concurrentes:** `_state_lock` (`threading.Lock`) protege `_daemon_status.json` y `_pending_tasks.json` frente a peticiones concurrentes (/health, /generar-estado, callbacks internos).
- **Factor 6:** el handler HTTP (`Handler`, `do_GET`, `do_POST`) y la lógica de endpoints no se modifican.
- **Corrección sesión 26 (C4 #27):** el comentario de la línea 268 se reescribió para eliminar la palabra `HTTPServer` ("anteriormente HTTPServer bloqueante" → "antes: servidor bloqueante de un solo hilo"). Las 5 menciones restantes de `HTTPServer` son todas `ThreadingHTTPServer`.

### F2 — Tarea 2: Caso 4 terminal (`pipeline.py`)

- **Líneas 300-307:** tras `orch.activate()`, si `getattr(result, "reason", "") == "workspace_exists_chat_id_differs"`, se loguea "[Paso 1] Caso 4 detectado — pipeline se detiene" y se hace `return result` inmediato. El pipeline **no continúa** con P3/P14/Paso4/Paso5/etc.
- **Persistencia:** el orchestrator persiste las 4 opciones en `_daemon_status.json` con `status="waiting_for_agent"` antes de devolver el resultado (`process/orchestrator.py` líneas 317, 641-670).
- **Factor 6:** los pasos 0 y 3-9 del pipeline no se modifican; sólo se añade la salida temprana tras el Caso 4.

### F3 — Tarea 3: Caso 4 fuente externa (`process/orchestrator.py`)

- **Líneas 251-267:** `_trigger_externo = (trigger.value == "explicito" and reason == "daemon_startup")`; `_daemon_files_only` cuando `reason` empieza con `opcion_elegida_` (líneas 257-279). El JWT gate se bypassa cuando `_trigger_externo` o `_daemon_files_only`.
- **Líneas 267, 292-317:** el Caso 4 se decide cuando la fuente es externa + hashes coincidentes (no sólo por hashes); si la fuente es el chat actual + hashes coincidentes → Caso 2/3 (incremental). Devuelve `reason="workspace_exists_chat_id_differs"` con las 4 opciones.
- **Factor 6:** la lógica de comparación de hashes (`_misma_fuente`), los RecoveryCycle/IncrementalCycle no se modifican.

### F4 — Tarea 4: cobertura gate (`pipeline_auditoria.py`)

- **Líneas 672-699:** `_sha_previo_gate` (de `source_sha256`) y `_sha_actual_gate` (de `source_sha256_actual`); `_skip_cobertura = bool(_sha_previo_gate and _sha_actual_gate and _sha_previo_gate == _sha_actual_gate)`. Cuando `_skip_cobertura`, se loguea "v7.8 Task 4: misma fuente — cobertura_bloques NO se evalúa" y se omite la emisión.
- **Líneas 787-794:** el gate `if not _skip_cobertura` envuelve también el bundle D9 de cobertura_bloques.
- **Bug corregido (v7.7.1 T4):** el fallback `_sha_actual or _sha_previo` (que disparaba cobertura cuando faltaba `source_sha256_actual`) se elimina — ahora se exige que ambos hashes estén presentes **y** coincidan.
- **Factor 6:** la emisión de otras pending_tasks y el bundle D9 (para otros tipos) no se modifican.

### F5 — Tarea 5: P14 eliminado (`pipeline.py`)

- **Líneas 309-339:** el bloque P14 que invocaba `_enriquecer_bloques_post_run` está eliminado del flujo. Los comentarios documentan la eliminación (v7.8 Task 5 / v7.7 P3-2). El enriquecimiento vive en P3/Paso 4 vía `SubprocesoArchivos`.
- **Corrección sesión 26 (C4 #30):** se eliminaron las 7 ocurrencias de `_enriquecer_bloques_post_run` en `pipeline.py` — comentarios/docstrings reescritos + alias backward-compat de la línea 2891 (`_enriquecer_bloques_post_run = CicloW3._enriquecer_bloques_post_run`) eliminado. **0 ocurrencias** en `pipeline.py`.
- **Seguridad:** `CicloW3` sigue definiendo el método en `pipeline_w3.py:1094`, pero no se invoca desde `run()`. Verificado con grep: ningún módulo importa `_enriquecer_bloques_post_run` desde `pipeline` (los tests importan `_enriquecer_bloques_con_fallback`, otro símbolo).
- **Factor 6:** `CicloW3._enriquecer_bloques_post_run` (la definición), `_ciclo_w3`, la cascada LLM no se modifican.

### F6 — Tarea 6: 00/03 sin placeholders (4 archivos)

- **6a** — `generation/estado_generator.py` `_build_g0_b`: lee SOLO el RESUMEN de `bloque_01.md` (no los 22).
- **6b** — `processing/exchange_builder.py` `build_from_workspace` (líneas 547-573): regex `**Temas en este archivo:** N (tema1, tema2, ...)` para extraer el tema real del header; fallback "general" sólo si no hay header.
- **6c** — `generation/estado_generator.py` `_build_g0_a` (líneas 1164-1211): devuelve `Ver [03_objetivo_proyecto.md](03_objetivo_proyecto.md).` como referencia.
- **6d** — `pipeline_archivos.py` `_generar_objetivo_con_llm` (líneas 1282-1430): G0.B por LLM; fallback determinista (bloque_01 RESUMEN) si la cascada falla.
- **6e** — `pipeline_w3.py` (líneas 2121, 2141): validadores del Crítico — estado pide `## G0.A` + `## G0.B` + `## G1` (no `## G0.C`).
- **Factor 6:** `_ciclo_w3`, `_validar_resumen_w3`, `PROMPT_FUSIONADO_W1W2W3`, los generadores de índice (01) y decisiones (02) no se modifican.

---

## 3. Verificación

### 3.1 Estática (pre-condición, ejecutada en sandbox — sesión 26)

Las 10 sentencias C4 del `update_czai.ps1` (líneas 130-139) se replicaron exactamente contra el zip corregido (`scripts/verify_v78_fixes.py` + `scripts/verify_package_v78.py`, `python3 -I`). Resultado: **10/10 PASS**. Adicionalmente `py_compile` sobre `pipeline.py` e `index.py` confirmó sintaxis válida. La integridad del manifiesto se verificó re-extrayendo el zip: **299/299 entradas SHA cuadran**, 0 mismatch, 0 ausentes.

### 3.2 Runtime (cierre, ejecutada por el Director en Windows — I.3.b)

Los tests de runtime de cada tarea (ver `spec_implementacion_v7.8.md` §2) se ejecutan contra el `contexto_recuperacion` real (22 bloques, chat_id `1587a945`). **No se ejecutan en el sandbox** por la limitación `no_automatizable` (mata procesos en background; el workspace `contexto_recuperacion` no está presente en el sandbox). El Director los ejecuta tras aplicar la entrega con la sentencia de §4.

Procedimiento del Director en Windows:
1. Descargar `contexto_zai_v7.8.zip` a `Downloads`.
2. Ejecutar la sentencia PowerShell de §4 (extrae a TEMP y lanza `update_czai.ps1`).
3. `update_czai.ps1` ejecuta Test-Contenido (C1/C2/C6) + Test-Precondiciones (C3) + Test-Funcionamiento (C4-C7, las 10 sentencias) + los tests E2E.
4. Si el Gauntlet estático pasa, el Director lanza el daemon contra el `contexto_recuperacion` y verifica los 7 criterios de cierre (`spec` §3) con el baremo de runtime de §2.
5. Si todo pasa → `git push` (paso 11 del script) + re-clonado (I.3.e).

---

## 4. Sentencia PowerShell de actualización (Windows del Director)

Esta es la sentencia que referencia el paquete por su nombre exacto `contexto_zai_v7.8.zip`:

```powershell
$z = Join-Path $env:USERPROFILE "Downloads\contexto_zai_v7.8.zip"
$t = Join-Path $env:TEMP "czai_v78_release"
if (Test-Path $t) { Remove-Item $t -Recurse -Force }
Expand-Archive -Path $z -DestinationPath $t -Force
& (Join-Path $t "update_czai.ps1") -ZipPath $z -RepoDir "C:\Python\Proyectos\contexto_zai"
```

El `update_czai.ps1` (v1.5.4) ejecuta los 12 pasos del Director: Find-Zip, Find-Repo, Confirm-Values, Remove-RepoLocal, Expand-Zip, Test-Contenido (C1/C2/C6), Test-Precondiciones (C3), Test-Funcionamiento (C4-C7 con las 10 sentencias + tests E2E), Emit-TxtInforme, Re-CleanAndExpand, GitCommit+Push, DiffCheck.

---

## 5. Gauntlet y cierre

- **Gauntlet estático:** 10 sentencias C4 + integridad del manifiesto (umbral cero). Estado: **PASS** (sesión 26).
- **Gauntlet runtime:** 7 criterios de cierre (`spec` §3) contra el `contexto_recuperacion` real. Estado: **pendiente del Director en Windows**.
- **Regla:** sin test de runtime, ninguna tarea se da por cerrada. Si el runtime falla, se itera (corregir → re-empaquetar → re-validar).

---

## 6. Entrega

- **Paquete:** `contexto_zai_v7.8.zip` (nombre exacto, requerido por la sentencia de §4) — 300 archivos, sin `.git`, archivos a raíz (rutas bare compatibles con el regex del `update_czai.ps1`).
- **Sidecar:** `contexto_zai_v7.8.zip.sha256` (hash SHA256 del zip).
- **Manifiesto:** `MANIFIESTO_ENTREGA.txt` — 299 entradas SHA (rutas bare, binario), `VERSION: 7.8`, secciones `## Cambios v7.8` y `## Correccion v7.8`.
- **Spec + Plan:** `Documentos/spec_implementacion_v7.8.md` + `Documentos/plan_implementacion_v7.8.md` (este archivo) — artefactos DCEPI que el agente v7.8 original omitió.
- **Worklog:** actualizado a sesiones 1-27 (sesión 27 = emisión de spec+plan + renombrado del paquete a `contexto_zai_v7.8.zip`).
- **1-LEER-PRIMERO.txt:** nota de corrección C4 #27/#30 al inicio.

---

## 7. Notas y trazabilidad

- **Retrospectividad:** este plan se emite después de la implementación (sesión 27 sobre la sesión 26). En el flujo DCEPI canónico debería haber precedido a I; la omisión del agente v7.8 original se subsana aquí. El plan refleja fielmente lo implementado (verificado por las 10 sentencias C4 PASS y el mapeo file:line de §2).
- **Limitación declarada:** el agente no claima PASS de runtime que no ejecutó. El sandbox no corre el daemon en background (limitación `no_automatizable`); el cierre runtime es del Director.
- **Heurística NH25:** la Tarea 6 es el cierre de "datos reales, no placeholders" — los archivos 00 y 03 deben generarse con datos reales de los bloques, sin `__*__` ni texto hardcodeado.
