# Plan v7.6 — Reestructuración del pipeline a 10 pasos (0-9) con W3 #1 y W3 #2, módulos con endpoints y baremo con datos reales

**Versión:** 7.6
**Fecha:** 2026-12-13
**Estado:** Emitido por subagente P (Actuador); pendiente de ejecución por el agente implementador.
**Spec referenciada:** `Documentos/spec_recuperacion_contexto_v7.6.md` (912 líneas, 11 criterios C-01..C-11, 28 checks canónicos en tabla per-check — ver nota de trazabilidad en §1).
**Previa:** v7.5.2 (commit `d1f348a`, repo en `/home/z/my-project/contexto_zai/`). El `update_czai.ps1` actual declara `$VersionEntrega = "7.5.2"`; F9 lo actualiza a `"7.6"`.
**Conciliación base:** `download/informe_conciliacion_v7.6_actualizado.md` (236 líneas, SHA256 `1508d89ad3b4fce8b9ea4b7f70e5fb6b6577407b277e92db4f63f7c14d1b9ab5`, 11 criterios C-01..C-11, 8 reglas fundamentales; resumen "30 checks" vs tabla per-check 28 entradas — discrepancia declarada por la propia spec §6 línea 647).
**Mapa conceptual:** `/home/z/my-project/mapa_conceptual_contexto_zai.html` (referencia v7.6.1, firma conciliada) + `/home/z/my-project/download/mapa_conceptual_contexto_zai_v7.6.1.html` (copia de respaldo, 75523 bytes).
**Plan estructural de referencia:** `Documentos/plan_refactorizacion_v7.5.2.md` (5 fases F1-F5; este plan v7.6 reutiliza su forma —tabla de cobertura, orden de dependencia justificado, detalle por fase con líneas quirúrgicas, factor 6 por fase, NH29 P1-P6, tests nuevos, sentencia PowerShell, Gauntlet final— pero se extiende a 9 fases porque son 11 fixes arquitectónicos sobre el pipeline, no 4 fixes quirúrgicos puntuales).
**Worklog:** sesión 22 (continúa tras la sesión de conciliación v7.6).
**Heurísticas aplicadas:** NH18 (parche quirúrgico), NH21 (sin hardcoding), NH25 (datos reales, no placeholders), NH29 (portabilidad dual, ver §5).
**Trazabilidad GH-13 (v1.9.0):** cada criterio C-01..C-11 está asignado a ≥1 fase en §1. El motor v1.9.0 lo verificará al cargar.
**Trazabilidad GH-12 (v1.9.0):** cada criterio C-01..C-11 se cita al menos una vez en §1, §2, §3 (por fase), §6 (tests), §8 (Gauntlet). El motor lo verificará al cargar.

---

## 1. Mapeo fases → criterios (cobertura total 11/11)

| Fase | Módulo principal | Criterio que cierra | # checks asignados (spec §6 canónico) |
|---|---|---|---|
| **F1** | `pipeline.py` (aislamiento de paso 0 y paso 9) | **C-01.3**, **C-01.4**, **C-11.1**, **C-11.2**, **C-11.3** | 5 (4 presencia + 1 test_existente) |
| **F2** | `pipeline.py` + `process/orchestrator.py` + `pipeline_auditoria.py` | **C-02.1**, **C-02.2** | 2 (1 presencia + 1 test_existente) |
| **F3** | `pipeline_auditoria.py` | **C-03.1**, **C-03.2** | 2 (1 presencia + 1 test_existente) |
| **F4** | `pipeline.py` + `process/recovery_cycle.py` + `process/incremental_cycle.py` | **C-04.1**, **C-04.2**, **C-04.3**, **C-01.1** | 4 (1 ausencia + 2 presencia + 1 test_existente) |
| **F5** | `mini-services/pipeline-daemon/index.py` + `pipeline_archivos.py` | **C-05.1**, **C-05.2**, **C-05.3**, **C-05.4**, **C-05.5**, **C-10.1** | 6 (4 presencia + 2 test_existente) |
| **F6** | `pipeline_w3.py` | **C-07.1**, **C-07.2** | 2 (1 presencia + 1 test_existente) |
| **F7** | `pipeline.py` | **C-06.1**, **C-06.2** | 2 (1 ausencia + 1 presencia) |
| **F8** | `pipeline_d7.py` + `pipeline.py` | **C-08.1**, **C-09.1**, **C-09.2**, **C-01.2** | 4 (1 ausencia + 2 presencia + 1 test_existente) |
| **F9** | Cierre + Gauntlet + empaquetado | **C-01.5** + verificación Gauntlet 28 checks + C-12..C-20 mantenidos | 1 test_existente + 28 verificaciones Gauntlet + 9 verificaciones mantenidos |

**Cobertura total:** **11/11 criterios cubiertos** (C-01..C-11 cada uno en ≥1 fase). **28/28 checks canónicos asignados** (5 + 2 + 2 + 4 + 6 + 2 + 2 + 4 + 1 = 28 — coincide exactamente con la tabla per-check de spec §6 líneas 614-647).

> **Nota de trazabilidad para el Crítico:** el informe de conciliación v7.6 (línea 207) afirma "30 criterios — 14 presencia, 2 ausencia, 11 test_existente, 0 inventario" (suma 27, no 30). La tabla per-check del propio informe (líneas 178-205) lista en realidad 28 entradas: 16 presencia + 3 ausencia + 9 test_existente. La spec v7.6 §6 (líneas 614-647) reproduce la tabla per-check verbatim (28 checks) como canónica y declara el desajuste aritmético del resumen del informe. **Este plan se rige por los 28 checks canónicos de la tabla per-check** (16 presencia + 3 ausencia + 9 test_existente). Si el Director rectifica el conteo en una iteración posterior, este §1 se actualiza.

**Criterios mantenidos sin cambios (C-12..C-20, heredados de v7.3/v7.5/v7.5.1/v7.5.2) — verificación en F9:**
- **C-12** — D7 produce informe de incompletitud (v7.3 A4.3). F9 verifica presencia de `generar_informe_incompletitud` en `pipeline_d7.py`.
- **C-13** — Datos del Director por código (v7.3 A3.2). F9 verifica ausencia de marcadores `__DIRECTOR__`/`__EMAIL__`/`__MODELO_AGENTE__`/`__ACTA_NACIMIENTO__` en `contexto_zai/`.
- **C-14** — Sin duplicación 00/03 (v7.3 A3.3). F9 verifica presencia de la referencia a `03_objetivo_proyecto.md` en `generation/estado_generator.py` (línea 1094, no tocada).
- **C-15** — Orchestrator Caso 4 sin share_id (v7.5.1). F9 verifica que `process/orchestrator.py` no fue modificado fuera de la propagación de C-02 (única intervención quirúrgica en F2).
- **C-16** — VigilanteWorkspace monitor de progreso (v7.5.1). F9 verifica que `_VigilanteWorkspace` sigue presente.
- **C-17** — Sin placeholders en código activo (v7.5.2 D4). F9 verifica ausencia de marcadores `__*__` y de `placeholder_replacer.py`.
- **C-18** — Auditoría detecta archivos ausentes (v7.5.2 D2). F9 verifica presencia de la verificación de los 4 archivos en `auditar_workspace_completo`.
- **C-19** — SubprocesoArchivos condicional (v7.5.2 D3). F9 verifica presencia del guard `_es_cronologico` + `_hay_intercambios_nuevos`.
- **C-20** — Daemon persiste opciones del Caso 4 (v7.5.2 D1). F9 verifica presencia de `_persistir_opciones_caso4` y `status="waiting_for_agent"`.

**Reparto de archivos por fase (sin solapes de regiones — ver §4 para el detalle del factor 6):**
- `pipeline.py` → F1 (bloques extremos paso 0/paso 9) + F2 (propagación pending_tasks tras pasos 1 y 6) + F4 (eliminar `SubprocesoArchivos` del paso 2; introducir W3 #1 en paso 4) + F7 (mover P18/P19 al paso 5) + F8 (introducir W3 #2 en paso 7). **Cinco intervenciones quirúrgicas aisladas en regiones distintas del mismo archivo (NH18).**
- `process/orchestrator.py` → F2 (propagación pending_tasks — única intervención en todo el plan).
- `process/recovery_cycle.py` → F4 (eliminar invocación a `SubprocesoArchivos`).
- `process/incremental_cycle.py` → F4 (eliminar invocación a `SubprocesoArchivos`).
- `pipeline_auditoria.py` → F2 (propagación `result.pending_tasks` en paso 1 y 6) + F3 (comparación con fuente). **Dos intervenciones quirúrgicas aisladas.**
- `pipeline_w3.py` → F6 (rama de despacho a endpoints).
- `pipeline_d7.py` → F8 (entrada recibe `result.pending_tasks`; eliminar `auditar_bloques`).
- `pipeline_archivos.py` → F5 (4 métodos individuales `_generar_00..03` + método principal delega).
- `mini-services/pipeline-daemon/index.py` → F5 (4 endpoints individuales `/generar-00..03`).
- `update_czai.ps1` → F9 (`$VersionEntrega = "7.6"` + 9 tests + 28 sentencias + 9 verificaciones C-12..C-20).
- `MANIFIESTO_ENTREGA.txt`, `worklog.md` → F9 (regeneración).

**Sin solapes de líneas entre fases en un mismo archivo** — todas las intervenciones son regiones distintas (NH18: parche quirúrgico, no reescritura). `pipeline.py` se toca 5 veces en regiones distintas (paso 0, propagación post-paso 1, eliminación en paso 2, sitio W3 #1, sitio P18/P19, sitio W3 #2); cada región es un bloque etiquetado, no una refactorización del cuerpo existente.

---

## 2. Orden de dependencia (justificación)

**Orden:** F1 → F2 → F3 → F4 → F5 → F6 → F7 → F8 → F9.

El orden coincide con el **orden de ataque conciliado** (informe v7.6 §4 y prompt del subagente P): "F1=Paso0+Paso9 (pipeline structure), F2=C-02 (auditoría propaga), F3=C-03 (auditoría compara fuente), F4=C-04 (separar pasos 2 y 5), F5=C-05+C-10 (módulos con endpoint), F6=C-07 (W3 invoca módulos), F7=C-06 (P18/P19 antes auditoría), F8=C-08+C-09 (D7), F9=cierre+Gauntlet+empaquetado".

Cada fase se justifica por qué va antes que la siguiente:

1. **F1 (Paso 0 + Paso 9 — estructura del pipeline) primero.** F1 aísla el paso 0 (JWT + Orchestrator + estructura + decisión de flujo) antes del paso 1 y el paso 9 (actualización de índices) después del paso 8. Sin este esqueleto, las fases posteriores no tienen dónde insertar sus invocaciones: F4 introduce W3 #1 entre paso 3 y paso 5 (necesita paso 0 aislado al inicio); F8 introduce W3 #2 entre paso 6 y paso 8 (necesita paso 9 aislado al cierre). **Sin F1, F4 y F8 no tienen sitios de inserción declarados.**

2. **F2 (C-02 — auditoría propaga pending_tasks a `result`) segundo.** El W3 #1 (paso 4, F4) y el W3 #2 (paso 7, F8) consumen `result.pending_tasks`. Si la auditoría sólo escribe `_pending_tasks.json` y no propaga a `result.pending_tasks`, el W3 no recoge el déficit. F2 propaga tras los pasos 1 y 6. **Sin F2, F4 (W3 #1) y F8 (W3 #2) operan sobre un `result.pending_tasks` vacío y no resuelven nada.**

3. **F3 (C-03 — auditoría compara con fuente) tercero.** Depende de F2: si la auditoría propaga pending_tasks a `result` (F2), entonces la comparación con la fuente (intercambios nuevos desde `ultimo_timestamp`) genera pending_tasks de bloques nuevos (`cobertura_bloques`) que el W3 #1 (paso 4, F4) resuelve. Sin F3, el W3 #1 no ve pending_tasks de `cobertura_bloques`. **Sin F3, el pipeline no detecta intercambios nuevos en la fuente `1587a945` y los bloques quedan desfasados.**

4. **F4 (C-04 — separar pasos 2 y 5 + introducir W3 #1) cuarto.** Depende de F1 (sitio de inserción del W3 #1 entre paso 3 y paso 5), F2 (`result.pending_tasks` poblado por la auditoría inicial), F3 (pending_tasks de `cobertura_bloques` detectadas). F4 elimina la invocación de `SubprocesoArchivos._generar_archivos_recuperacion` desde dentro de `RecoveryCycle`/`IncrementalCycle` (paso 2) y la mueve al paso 5, después del enriquecimiento (paso 3) y de la invocación nueva del W3 #1 (paso 4). **Sin F4, los archivos se generan con bloques sin enriquecer (00 sin D4/A3/A4) y el W3 #1 no existe como paso explícito.**

5. **F5 (C-05 + C-10 — módulos con endpoints + generación individual) quinto.** Depende de F4: `SubprocesoArchivos` vive en el paso 5 (reubicado por F4). F5 añade 4 métodos individuales (`_generar_00`, `_generar_01`, `_generar_02`, `_generar_03`) en `pipeline_archivos.py` y 4 endpoints individuales (`/generar-00`..`/generar-03`) en el daemon. El método principal `_generar_archivos_recuperacion` delega a los 4. **Sin F5, F6 no tiene endpoints a los que el W3 pueda invocar para resolver pending_tasks individualmente.**

6. **F6 (C-07 — W3 invoca módulos vía endpoints) sexto.** Depende de F5 (endpoints existen) y F4 (W3 #1 existe como paso explícito). F6 sustituye las llamadas sueltas a `EstadoGenerator()`, `IndiceGenerator()`, `DecisionesGenerator()`, `ObjetivoGenerator()`, `EnrichmentModule()` en la rama de despacho de `_ciclo_w3` por invocaciones a los endpoints de los módulos. **No se toca el cuerpo del bucle de 9 pasos (factor 6); sólo la rama de despacho.** Sin F6, el W3 #1 y W3 #2 llaman funciones sueltas en lugar de endpoints (violando C-07 y rompiendo la trazabilidad módulo ↔ endpoint).

7. **F7 (C-06 — P18 y P19 antes de la segunda auditoría) séptimo.** Depende de F4 (paso 5 aislado) y F5 (`SubprocesoArchivos` en paso 5). F7 mueve `_consolidar_decisiones_llm` (P18) y `_regenerar_indice_tras_enriquecimiento` (P19) del sitio post-D7 al paso 5, antes del paso 6 (segunda auditoría). **Sin F7, la segunda auditoría (paso 6) se ejecuta sobre índices desactualizados — `01_indice_recuperacion.md` y `02_decisiones_clave.md` no reflejan las decisiones del W3 #1.**

8. **F8 (C-08 + C-09 — D7 recibe déficit + no audita + introducir W3 #2) octavo.** Depende de F1 (paso 9 aislado al cierre), F2 (`result.pending_tasks` poblado tras paso 6), F6 (W3 invoca módulos vía endpoints — W3 #2 usa el mismo mecanismo). F8 introduce la invocación del W3 #2 en el paso 7 (entre paso 6 y paso 8), cambia la entrada del D7 para recibir `result.pending_tasks` (déficit filtrado del W3 #1 y W3 #2), y elimina las llamadas a `auditar_bloques` dentro del bucle D7. **No se toca `_bucle_d7` como terminación ni `generar_informe_incompletitud` (factor 6).** Sin F8, el D7 duplica trabajo (reaudita), puede re-lanzar W3 implícitamente, y el W3 #2 no existe como paso explícito.

9. **F9 (cierre + Gauntlet + empaquetado) último.** Verifica que las 8 fases anteriores cerraron C-01..C-11 sin romper C-12..C-20 (mantenidos), crea el test final `tests/test_pipeline_10_pasos_v76.py` (C-01.5 — los 10 pasos en orden), ejecuta el Gauntlet determinista con datos reales del workspace (NH25: 22 bloques, `chat 1587a945`, `00`/`03` faltantes), actualiza `update_czai.ps1` a `$VersionEntrega = "7.6"`, regenera `MANIFIESTO_ENTREGA.txt` con SHA256, y añade la sesión 22 al `worklog.md`. Empaqueta el `.zip` para la entrega al Director. **Sin F9, no hay entrega — el Director no recibe el `.zip` con la sentencia PowerShell ejecutable.**

**Invariantes intactos durante toda la implementación (spec §2.8):**
- **Invariante 1 (mantenido de v7.5):** toda tarea con LLM pasa por el W3, que usa la cascada N1→N2→N3.
- **Invariante 2 (mantenido de v7.5):** el Crítico es un subagente lanzado por código (N1/N2) o por el agente (N3).
- **Invariante 3 (mantenido de v7.3 A4.1/A4.3):** el D7 no re-lanza W3 (C-12); produce informe de incompletitud.
- **Invariante 4 (mantenido de v7.3 A3.3):** los 4 archivos de recuperación (00, 01, 02, 03) son inalterables en su semántica.
- **Invariante 5 (mantenido de v7.5):** el pipeline es un grafo secuencial — v7.6 reestructura en 10 pasos (0-9), no introduce pasos paralelos fuera del W3.
- **Invariante 6 (mantenido de v7.5.2 D4):** ningún archivo del workspace sale con marcadores `__*__` ni `pendiente_enriquecer_w3:*`.
- **Invariante 7 (mantenido de v7.5.2 D1):** el daemon nunca descarta el resultado de `pipeline.run()`.
- **Invariante 8 (nuevo v7.6 C-01):** el pipeline siempre ejecuta los 10 pasos (0-9) en orden.
- **Invariante 9 (nuevo v7.6 C-08/C-09):** el D7 recibe `result.pending_tasks` (déficit filtrado del W3), no redescubre carencias.
- **Invariante 10 (nuevo v7.6 C-05/C-07):** cada contenido generado tiene un módulo con endpoint. El W3 invoca los módulos por endpoint, nunca funciones sueltas.
- **Invariante 11 (nuevo v7.6 C-03):** la auditoría compara el primer exchange del `bloque_01` contra el último exchange de la fuente.

---

## 3. Detalle por fase

### F1 — Paso 0 + Paso 9 (estructura del pipeline) — C-01.3, C-01.4, C-11.1, C-11.2, C-11.3

**Decisión cerrada:** C-01 (parcial: aislamiento de paso 0 y paso 9), C-11 (parcial: paso 0 y paso 9 explícitos).
**Criterio:** C-01.3, C-01.4, C-11.1, C-11.2, C-11.3 (spec §6, §10).

**Objetivo.** Aislar dos bloques explícitos en `ContextoPipeline.run`: el **paso 0** (arranque, JWT, Orchestrator, determinar estructura de la fuente, decisión de flujo Caso 1/2/3/4) al inicio del `run`, antes de cualquier auditoría; y el **paso 9** (actualización de `01_indice_recuperacion.md`, `02_decisiones_clave.md`, `_processed_blocks.json`, `_metadata.json`, `_daemon_status.json`, `_pending_tasks.json`) al cierre del `run`, después del D7. **F1 NO introduce invocaciones del W3 #1 ni del W3 #2** — eso es F4 y F8. F1 sólo aísla los dos bloques extremos del `run` para que las fases posteriores tengan sitios de inserción declarados.

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `pipeline.py`:
  - **Cuerpo principal de `ContextoPipeline.run`** — añadir dos bloques etiquetados con comentarios `# --- Paso 0: Tareas previas (C-01.3, C-11.1) ---` (al inicio) y `# --- Paso 9: Actualización de índices (C-01.4, C-11.2) ---` (al cierre). El bloque del paso 0 contiene: arranque con `workspace_dir`/`chat_id`, JWT (vía `ZaiAuth`/`CredentialManager` existentes — no se tocan), `Orchestrator.activate()` (devuelve Caso 1/2/3/4 — no se toca `orchestrator.py` en F1), determinación de la estructura de la fuente (cronológica sí/no, último timestamp, total exchanges) y decisión de flujo. El bloque del paso 9 contiene: actualizar `01`, `02`, `_processed_blocks.json`, `_metadata.json` (con `ultimo_timestamp` del último exchange de la fuente `chat 1587a945` procesado, `total_exchanges`, `source_sha256`, `chat_id`), `_daemon_status.json` (con `status="completed"` o `"completed_with_deficit"`), `_pending_tasks.json` (vacío si todo resuelto, o el déficit final entregado al agente).
  - **No introducir pasos paralelos** (Invariante 5). Los dos bloques son secuenciales.
  - **No mover código existente fuera de los dos bloques.** El cuerpo de `run` entre paso 0 y paso 9 sigue siendo el flujo actual de v7.5.2 — F1 sólo añade los dos bloques extremos; las fases F2-F8 introducen los cambios intermedios.

**Tareas (quirúrgicas, NH18 — sin reescrituras):**
1. En `ContextoPipeline.run`, aislar el arranque actual (JWT + `Orchestrator.activate` + determinación de estructura) en un bloque etiquetado `# --- Paso 0 ---` al inicio del método. Añadir log unificado: `logger.info("[Paso 0] Tareas previas completadas: caso_flujo=%s, estructura_fuente=%s", caso, estructura)`.
2. Implementar el helper `_actualizar_indices_final(workspace_dir, result)` (~20-30 líneas) que escribe los 6 artefactos del paso 9 con `pathlib.Path` y `write_text(..., encoding="utf-8")` (P2, P3):
   - `01_indice_recuperacion.md` (reescribe con bloques enriquecidos y decisiones consolidadas).
   - `02_decisiones_clave.md` (reescribe con decisiones finales si hubo cambios tras D7).
   - `_processed_blocks.json` (lista de bloques procesados con timestamps).
   - `_metadata.json` (campos `ultimo_timestamp`, `total_exchanges`, `source_sha256`, `chat_id` — patrón ya presente en v7.5.2).
   - `_daemon_status.json` (con `status="completed"` o `"completed_with_deficit"`, `updated_at` ISO8601).
   - `_pending_tasks.json` (vacío `[]` si todo resuelto, o el déficit final).
3. Invocar `_actualizar_indices_final(workspace_dir, result)` como bloque final del `run`, etiquetado `# --- Paso 9 ---`. Añadir log: `logger.info("[Paso 9] Actualización de índices completada")`.
4. **NO tocar** `pipeline_cascada.py`, `pipeline_w3._ciclo_w3`, `pipeline_d7._bucle_d7` (factor 6). **NO introducir** W3 #1 ni W3 #2 (F4 y F8). **NO tocar** `process/orchestrator.py` (factor 6 — F1 sólo consume su contrato). **NO tocar** `models.py`.
5. **Crear el test nuevo** `tests/test_paso_0_antes_paso_1_paso_9_despues_paso_8_v76.py` (ver §6) — verificación de C-11.3: lanza el daemon con el workspace real (22 bloques, `00`/`03` faltantes), lee `serve.log`, verifica que el log `[Paso 0]` aparece antes del primer log de paso 1 (auditoría) y `[Paso 9]` aparece después del último log de paso 8 (D7). Como F1 aún no introduce pasos 1-8 con logs nuevos, el test se ejecuta completamente tras F8 (cuando el pipeline completo de 10 pasos está ensamblado); F1 crea el test como `inventario` y el motor GH-12 acepta este ciclo de vida (ver §6 nota GH-12).

**Verificación mecánica (Linux + Windows, NH29 P5+P6):**
```bash
# C-01.3 — paso 0 antes de la auditoría en pipeline.py
grep -nE "paso[_ ]?0|paso0|_paso_0|_run_paso_0|tareas_previas|arranque.*jwt|decidir_flujo" contexto_zai/pipeline.py | wc -l
# esperado: ≥1

# C-01.4 — paso 9 después del D7 en pipeline.py
grep -nE "paso[_ ]?9|paso9|_paso_9|_run_paso_9|actualizar_indices|_actualizar_metadata_final" contexto_zai/pipeline.py | wc -l
# esperado: ≥1

# C-11.1 — paso 0 con JWT + estructura + decisión de flujo
grep -nE "paso[_ ]?0|_paso_0|tareas_previas|arranque.*jwt|decidir_flujo|estructura_fuente|caso[_ ]?[1-4]" contexto_zai/pipeline.py | wc -l
# esperado: ≥1

# C-11.2 — paso 9 con actualización de índices
grep -nE "paso[_ ]?9|_paso_9|actualizar_indices|_actualizar_metadata_final|_actualizar_processed_blocks_final|_actualizar_daemon_status_final|_actualizar_pending_tasks_final" contexto_zai/pipeline.py | wc -l
# esperado: ≥1

# C-11.3 — test_existente (creado en F1; verificado plenamente tras F8/F9)
python3 -m pytest contexto_zai/tests/test_paso_0_antes_paso_1_paso_9_despues_paso_8_v76.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline.py', doraise=True); print('OK')"
```

---

### F2 — C-02 (auditoría propaga pending_tasks a `result.pending_tasks`) — C-02.1, C-02.2

**Decisión cerrada:** C-02 (informe §2.C-02).
**Criterio:** C-02.1, C-02.2 (spec §6, §10).

**Objetivo.** Tras los pasos 1 (auditoría inicial) y 6 (segunda auditoría), las pending_tasks detectadas por `auditar_workspace_completo`/`auditar_completitud` se propagan a `result.pending_tasks`, no sólo se escriben en `_pending_tasks.json`. Esto permite que el W3 #1 (paso 4, F4) y el W3 #2 (paso 7, F8) recojan el déficit y lo resuelvan.

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `pipeline_auditoria.py`:
  - **`auditar_workspace_completo` / `auditar_completitud` (retorno del método)** — el método actualmente escribe `_pending_tasks.json` y devuelve void o un dict interno. F2 modifica la firma para que devuelva la lista de pending_tasks (o la exponga en un atributo del `AuditorWorkspace`) para que el llamador la propague a `result.pending_tasks`. **No tocar** los cuerpos de `auditar_bloques`, `auditar_metadata`, `auditar_calidad` (factor 6).
- `pipeline.py`:
  - **Tras la invocación a la auditoría (paso 1 y paso 6)** — añadir propagación: `result.pending_tasks = list(result.pending_tasks) + [t for t in pending if t not in result.pending_tasks]` (deduplicando por `task_id`). Dos sitios de inserción, uno tras cada invocación.
- `process/orchestrator.py`:
  - **Si `Orchestrator.activate` o alguno de sus helpers invoca la auditoría internamente** — añadir la misma propagación. F2 inspecciona primero si el `Orchestrator` toca la auditoría (en v7.5.2 no debería — el Orchestrator sólo decide el caso de flujo; la auditoría la invoca el pipeline). Si no toca la auditoría, `process/orchestrator.py` no se modifica en F2 (queda intacto, factor 6).

**Tareas (quirúrgicas, NH18):**
1. En `pipeline_auditoria.py:auditar_workspace_completo`/`auditar_completitud`, modificar el retorno para devolver la lista de pending_tasks emitidas (si ya devuelve algo, fusionar; si devuelve void, cambiar a `return list(pending_tasks)` o exponer `self._pending_tasks_emitidas`).
2. En `pipeline.py`, tras la invocación a la auditoría del paso 1, añadir: `pending = auditor_ws.auditar_workspace_completo(ws); result.pending_tasks = list(result.pending_tasks) + [t for t in pending if t["task_id"] not in {x["task_id"] for x in result.pending_tasks}]`. Etiquetar con `# --- Paso 1: Auditoría inicial (C-02 propagación) ---`.
3. En `pipeline.py`, tras la invocación a la auditoría del paso 6, añadir el mismo bloque. Etiquetar con `# --- Paso 6: Segunda auditoría (C-02 propagación) ---`.
4. Inspeccionar si `process/orchestrator.py` invoca la auditoría internamente. Si sí, añadir la misma propagación. Si no, no modificar.
5. **NO tocar** `auditar_bloques`, `auditar_metadata`, `auditar_calidad` cuerpos (factor 6). **NO tocar** `pipeline_d7.py` (factor 6 — F2 no introduce W3 ni D7; eso es F4 y F8). **NO tocar** las 4 opciones del Flujo 3 en `orchestrator.py` (C-15).
6. **Crear el test nuevo** `tests/test_auditoria_propaga_pending_v76.py` (ver §6) — verificación de C-02.2: lanza el daemon con el workspace real (22 bloques, `00`/`03` faltantes), verifica que después de la auditoría inicial `result.pending_tasks` contiene `archivo_recuperacion_00` y `archivo_recuperacion_03` (los 2 faltantes reales) con bundle D9 completo.

**Verificación mecánica (Linux + Windows):**
```bash
# C-02.1 — result.pending_tasks se actualiza tras la auditoría
grep -nE "result\.pending_tasks" contexto_zai/pipeline.py contexto_zai/process/orchestrator.py | wc -l
# esperado: ≥1

# C-02.2 — test_existente
python3 -m pytest contexto_zai/tests/test_auditoria_propaga_pending_v76.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline.py', doraise=True); py_compile.compile('contexto_zai/pipeline_auditoria.py', doraise=True); py_compile.compile('contexto_zai/process/orchestrator.py', doraise=True); print('OK')"
```

---

### F3 — C-03 (auditoría compara con la fuente) — C-03.1, C-03.2

**Decisión cerrada:** C-03 (informe §2.C-03).
**Criterio:** C-03.1, C-03.2 (spec §6, §10).

**Objetivo.** `auditar_workspace_completo`/`auditar_completitud` añade un bloque nuevo que compara el primer exchange del `bloque_01.md` del workspace contra el último exchange de la fuente (`chat 1587a945`). Si la fuente tiene intercambios más recientes desde `ultimo_timestamp` → emite pending_task con `tipo=cobertura_bloques` y bundle D9 (los bloques se regeneran en el paso 2). Verifica existencia de los 4 archivos (mantenido de v7.5.2 C-18).

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `pipeline_auditoria.py`:
  - **`auditar_workspace_completo` / `auditar_completitud` (bloque de comparación con fuente)** — añadir bloque nuevo (~30-40 líneas) después del bloque de verificación de los 4 archivos (C-18, ya presente desde v7.5.2). El bloque:
    1. Lee `ws / "bloque_01.md"` (portable, `pathlib.Path`).
    2. Extrae el timestamp del primer exchange (con regex portátil sobre el encabezado del bloque — formato de v7.0+ `bloque_generator.py`).
    3. Lee el último exchange de la fuente (`chat 1587a945`) vía la abstracción `platforms/` (no hardcodear la plataforma — NH21).
    4. Compara timestamps: si `ultimo_exchange_fuente > primer_exchange_bloque_01` → emite pending_task `{"task_id": str(uuid.uuid4()), "tipo": "cobertura_bloques", "motivacion": "Fuente tiene intercambios más recientes que bloque_01", "contexto": {"workspace_dir": str(ws), "chat_id": chat_id, "ultimo_timestamp_fuente": ..., "primer_timestamp_bloque_01": ...}, "motivo_fallo": "intercambios_nuevos_en_fuente", "datos_entrada": {"chat_id": chat_id, "from_timestamp": primer_timestamp_bloque_01}, "intentos": 0}`.
  - **No tocar** los cuerpos de `auditar_bloques`, `auditar_metadata`, `auditar_calidad` (factor 6).
  - **No tocar** el bloque de verificación de los 4 archivos (C-18, ya presente).

**Tareas (quirúrgicas, NH18):**
1. Implementar el helper `_comparar_bloque_01_con_fuente(ws, chat_id, fuente) -> list[pending_task]` en `pipeline_auditoria.py` (~30-40 líneas). Usa `pathlib.Path(ws) / "bloque_01.md"` y regex portátil para extraer el timestamp. Lee la fuente vía `platforms/` (no hardcodea `1587a945` — recibe `chat_id` como parámetro).
2. Invocar `_comparar_bloque_01_con_fuente(ws, chat_id, fuente)` desde `auditar_workspace_completo` (tras el bloque C-18) y fusionar el resultado en la lista de pending_tasks emitidas.
3. La pending_task `cobertura_bloques` viaja por el mismo camino que las demás: se escribe en `_pending_tasks.json` y se propaga a `result.pending_tasks` (cableado en F2).
4. **NO tocar** `auditar_bloques`, `auditar_metadata`, `auditar_calidad` cuerpos. **NO tocar** el bloque de verificación de los 4 archivos (C-18). **NO tocar** `pipeline_d7.py` (F8 lo trabaja). **NO tocar** `pipeline.py` (F2 ya cableó la propagación; F3 sólo añade pending_tasks nuevas que fluyen por el mismo cable).
5. **Crear el test nuevo** `tests/test_auditoria_compara_fuente_v76.py` (ver §6) — verificación de C-03.2: con el workspace real (22 bloques, `chat 1587a945`), ejecuta la auditoría y verifica que si no hay intercambios nuevos en la fuente desde `ultimo_timestamp`, no crea pending_tasks de bloques nuevos; pero sí crea pending_tasks para `00` y `03` faltantes.

**Verificación mecánica (Linux + Windows):**
```bash
# C-03.1 — código que compara bloque_01 con último exchange fuente
grep -nE "primer.*exchange.*bloque_01|bloque_01.*primer.*exchange|ultimo.*exchange.*fuente|cobertura_bloques|chat_id.*1587a945" contexto_zai/pipeline_auditoria.py | wc -l
# esperado: ≥1

# C-03.2 — test_existente
python3 -m pytest contexto_zai/tests/test_auditoria_compara_fuente_v76.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline_auditoria.py', doraise=True); print('OK')"
```

---

### F4 — C-04 (separar pasos 2 y 5) + C-01.1 (introducir W3 #1) — C-04.1, C-04.2, C-04.3, C-01.1

**Decisión cerrada:** C-04 (informe §2.C-04) + C-01 parcial (introducción del W3 #1).
**Criterio:** C-04.1, C-04.2, C-04.3, C-01.1 (spec §6, §10).

**Objetivo.** Eliminar la invocación de `SubprocesoArchivos._generar_archivos_recuperacion` desde dentro de `RecoveryCycle`/`IncrementalCycle` (paso 2). Mover la invocación al paso 5, después del enriquecimiento (paso 3) y del W3 #1 (paso 4). Introducir la invocación del W3 #1 en el paso 4 — consume `result.pending_tasks` (poblado por F2) e invoca módulos vía endpoints (cuando F6 lo cablee; en F4 el W3 #1 existe pero puede invocar funciones sueltas — F6 las sustituye por endpoints).

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `process/recovery_cycle.py`:
  - **Sitio de invocación de `SubprocesoArchivos._generar_archivos_recuperacion`** — eliminar la línea/llamada. Dejar el resto del ciclo intacto. **No tocar** el cuerpo del `RecoveryCycle` fuera de esa invocación (factor 6).
- `process/incremental_cycle.py`:
  - **Sitio de invocación de `SubprocesoArchivos._generar_archivos_recuperacion`** — eliminar la línea/llamada. Dejar el resto del ciclo intacto. **No tocar** el cuerpo del `IncrementalCycle` fuera de esa invocación (factor 6).
- `pipeline.py`:
  - **Tras el enriquecimiento (paso 3) y antes del `SubprocesoArchivos` (paso 5)** — introducir bloque etiquetado `# --- Paso 4: W3 #1 (C-01.1, C-07) ---` que invoca `CicloW3(...)._ciclo_w3(result.pending_tasks)` (o el método público equivalente). El W3 #1 consume `result.pending_tasks` (poblado por F2 tras paso 1) y resuelve las que pueda; las no resueltas quedan en `result.pending_tasks` para el W3 #2 (paso 7, F8).
  - **Tras el W3 #1 (paso 4)** — introducir bloque etiquetado `# --- Paso 5: Subproceso de archivos (C-04, C-06, C-10) ---` que invoca `SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)`. Antes de esta invocación, ejecutar P18 y P19 (cableado en F7; en F4 el sitio existe pero P18/P19 pueden seguir en su sitio viejo hasta F7).

**Tareas (quirúrgicas, NH18):**
1. En `process/recovery_cycle.py`, eliminar la línea que invoca `SubprocesoArchivos._generar_archivos_recuperacion(...)`. Si el ciclo tiene un comentario o docstring que mencione esa invocación, limpiar la mención. **No reescribir el ciclo.**
2. En `process/incremental_cycle.py`, eliminar la línea que invoca `SubprocesoArchivos._generar_archivos_recuperacion(...)`. Igual que arriba.
3. En `pipeline.py`, introducir bloque `# --- Paso 4: W3 #1 ---` tras el enriquecimiento (paso 3). Invocar el W3 con `result.pending_tasks` como entrada. Capturar el resultado: `result.pending_tasks = w3_1_result.pending_tasks_no_resueltas`. Añadir log: `logger.info("[Paso 4] W3 #1 ejecutado: %d pending_tasks entrantes, %d resueltas, %d restantes", n_in, n_resueltas, n_restantes)`.
4. En `pipeline.py`, introducir bloque `# --- Paso 5: Subproceso de archivos ---` tras el W3 #1. Invocar `SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)`. Añadir log: `logger.info("[Paso 5] Subproceso de archivos completado")`.
5. **No introducir** W3 #2 (F8 lo cablea). **No mover** P18/P19 (F7 lo hace). **No tocar** `pipeline_archivos.SubprocesoArchivos._generar_archivos_recuperacion` cuerpo (factor 6 — F4 sólo cambia dónde se invoca, no cómo).
6. **Crear el test nuevo** `tests/test_orden_pasos_3_4_5_6_v76.py` (ver §6) — verificación de C-04.3: lanza el daemon con el workspace real, lee `serve.log`, verifica el orden de los logs: enriquecimiento (paso 3) → W3 #1 (paso 4) → subproceso de archivos (paso 5) → segunda auditoría (paso 6).

**Verificación mecánica (Linux + Windows):**
```bash
# C-04.1 — SubprocesoArchivos NO se invoca dentro de Recovery/Incremental
grep -nE "SubprocesoArchivos\._generar_archivos_recuperacion\(" contexto_zai/process/recovery_cycle.py contexto_zai/process/incremental_cycle.py | wc -l
# esperado: 0

# C-04.2 — SubprocesoArchivos se invoca en pipeline.py (paso 5)
grep -nE "SubprocesoArchivos\._generar_archivos_recuperacion\(" contexto_zai/pipeline.py | wc -l
# esperado: ≥1

# C-01.1 — W3 #1 entre paso 3 (enriquecimiento) y paso 5 (subproceso archivos)
grep -nE "w3.*=.*CicloW3|CicloW3\(\).*ciclo_w3|_resolver_pending_tasks_w3|w3_1|W3 #1" contexto_zai/pipeline.py | wc -l
# esperado: ≥1

# C-04.3 — test_existente
python3 -m pytest contexto_zai/tests/test_orden_pasos_3_4_5_6_v76.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline.py', doraise=True); py_compile.compile('contexto_zai/process/recovery_cycle.py', doraise=True); py_compile.compile('contexto_zai/process/incremental_cycle.py', doraise=True); print('OK')"
```

---

### F5 — C-05 + C-10 (módulos con endpoints + generación individual) — C-05.1, C-05.2, C-05.3, C-05.4, C-05.5, C-10.1

**Decisión cerrada:** C-05 (informe §2.C-05) + C-10 (informe §2.C-10).
**Criterio:** C-05.1, C-05.2, C-05.3, C-05.4, C-05.5, C-10.1 (spec §6, §10).

**Objetivo.** Exponer 4 métodos individuales en `SubprocesoArchivos` (`_generar_00`, `_generar_01`, `_generar_02`, `_generar_03`) — cada uno genera sólo un archivo. El método principal `_generar_archivos_recuperacion` delega a los 4 (mantiene compatibilidad). Añadir 4 endpoints HTTP individuales (`POST /generar-00`, `POST /generar-01`, `POST /generar-02`, `POST /generar-03`) en el daemon — cada endpoint invoca el método individual correspondiente. Esto permite que el W3 #1 (F4) y W3 #2 (F8) invocar la generación de un solo archivo (C-10).

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `pipeline_archivos.py`:
  - **`SubprocesoArchivos._generar_archivos_recuperacion` (cuerpo del método)** — refactorizar el cuerpo para que delegue a 4 métodos individuales:
    ```python
    def _generar_archivos_recuperacion(self, workspace_dir):
        self._generar_00(workspace_dir)
        self._generar_01(workspace_dir)
        self._generar_02(workspace_dir)
        self._generar_03(workspace_dir)
    ```
  - **Añadir 4 métodos individuales nuevos** (~30-50 líneas cada uno): `_generar_00(self, workspace_dir)`, `_generar_01(self, workspace_dir)`, `_generar_02(self, workspace_dir)`, `_generar_03(self, workspace_dir)`. Cada uno contiene el código correspondiente a un archivo del método principal actual (00 = `00_estado_actual.md`, 01 = `01_indice_recuperacion.md`, 02 = `02_decisiones_clave.md`, 03 = `03_objetivo_proyecto.md`). **No tocar la semántica de los 4 archivos** (C-14, factor 6) — sólo se descompone el método en 4.
  - **No tocar** los pasos 1-3 del método principal (`00`, `02`, `01` cuerpos — la lógica de generación interna). Se extraen textualmente a los métodos individuales sin cambiar su comportamiento.
- `mini-services/pipeline-daemon/index.py`:
  - **Tabla de rutas del `Handler`** — añadir 4 entradas para `POST /generar-00`, `POST /generar-01`, `POST /generar-02`, `POST /generar-03`. Cada endpoint:
    1. Lee `workspace_dir` del body o de la configuración global (`WORKSPACE_DIR`).
    2. Invoca `SubprocesoArchivos()._generar_0X(workspace_dir=ws)`.
    3. Retorna `200 OK` con `{"generated": "0X_estado_actual.md"}` (o el nombre correspondiente).
  - **No tocar** `/elegir-opcion-contexto`, `/generar-archivos` (legacy), `_VigilanteWorkspace`, `RotatingFileHandler` (factor 6).

**Tareas (quirúrgicas, NH18):**
1. En `pipeline_archivos.py`, descomponer el cuerpo de `_generar_archivos_recuperacion` en 4 métodos individuales. Cada método individual recibe `workspace_dir` y genera sólo un archivo. Mover el código correspondiente sin cambiar su comportamiento (copia literal, no reescritura).
2. Reescribir el cuerpo de `_generar_archivos_recuperacion` para que delegue a los 4 (`self._generar_00(ws); self._generar_01(ws); self._generar_02(ws); self._generar_03(ws)`). Esto mantiene compatibilidad con los llamadores existentes (el pipeline en F4 y el D7 en F8 lo invocan).
3. En `mini-services/pipeline-daemon/index.py:Handler.do_POST`, añadir 4 ramas nuevas para los 4 endpoints individuales. Cada rama parsea `workspace_dir` del body (o usa `WORKSPACE_DIR` global) e invoca el método individual correspondiente de `SubprocesoArchivos`.
4. **No tocar** `/elegir-opcion-contexto` (líneas 165, 381-481), `/generar-archivos` legacy (líneas 273-285), `_VigilanteWorkspace` (líneas 582-650), `RotatingFileHandler`, `main()` (líneas 530-579). **No tocar** la semántica de los 4 archivos (C-14). **No tocar** los generadores en `generation/` (cuerpos).
5. **Crear 2 tests nuevos** (ver §6):
   - `tests/test_generar_00_individual_v76.py` — verificación de C-05.5: con el workspace real (`00` faltante), invoca el endpoint/método de generar `00` individualmente y verifica que sólo se crea `00_estado_actual.md` sin tocar `01`, `02`, `03`.
   - `tests/test_generar_individual_sha256_v76.py` — verificación de C-10.1: con el workspace real (`00` y `03` faltantes, `01` y `02` existen), invoca el W3 para resolver la pending_task de `00` y verifica que `01` y `02` no se modifican (comparar SHA256 antes y después).

**Verificación mecánica (Linux + Windows):**
```bash
# C-05.1 — endpoint o método que genera sólo 00
grep -nE "/generar-00|def _generar_00|def generar_00" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py | wc -l
# esperado: ≥1

# C-05.2 — endpoint o método que genera sólo 01
grep -nE "/generar-01|def _generar_01|def generar_01" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py | wc -l
# esperado: ≥1

# C-05.3 — endpoint o método que genera sólo 02
grep -nE "/generar-02|def _generar_02|def generar_02" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py | wc -l
# esperado: ≥1

# C-05.4 — endpoint o método que genera sólo 03
grep -nE "/generar-03|def _generar_03|def generar_03" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py | wc -l
# esperado: ≥1

# C-05.5 — test_existente
python3 -m pytest contexto_zai/tests/test_generar_00_individual_v76.py -v
# esperado: exit 0

# C-10.1 — test_existente (SHA256)
python3 -m pytest contexto_zai/tests/test_generar_individual_sha256_v76.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline_archivos.py', doraise=True); py_compile.compile('contexto_zai/mini-services/pipeline-daemon/index.py', doraise=True); print('OK')"
```

---

### F6 — C-07 (W3 invoca módulos vía endpoints) — C-07.1, C-07.2

**Decisión cerrada:** C-07 (informe §2.C-07).
**Criterio:** C-07.1, C-07.2 (spec §6, §10).

**Objetivo.** En la rama de despacho por `tipo` dentro de `CicloW3._ciclo_w3`, sustituir las llamadas sueltas a `EstadoGenerator()`, `IndiceGenerator()`, `DecisionesGenerator()`, `ObjetivoGenerator()`, `EnrichmentModule()` por invocaciones a los endpoints de los módulos (`/generar-00`, `/generar-01`, `/generar-02`, `/generar-03`, `/enriquecer-bloque`). **No se toca el cuerpo del bucle de 9 pasos (factor 6); sólo la rama de despacho.**

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `pipeline_w3.py`:
  - **Rama de despacho por `tipo` dentro de `_ciclo_w3`** — sustituir las instanciaciones directas (`EstadoGenerator()`, etc.) por llamadas a un cliente HTTP interno (o invocación directa al método del módulo si la invocación HTTP interna no es práctica en el mismo proceso — ver "Decisión de implementación" abajo).
  - **No tocar** el cuerpo del bucle de 9 pasos del `_ciclo_w3` (los 9 pasos son: 1. recibir pending_task, 2. preparar bundle D9, 3. invocar cascada N1→N2→N3, 4. recibir respuesta, 5. validar, 6. ensamblar, 7. verificar completitud, 8. si incompleto → loop, 9. invocar Crítico subagente). Sólo la rama "según `tipo`, despachar al módulo" se cambia.
  - **No tocar** `pipeline_cascada.py` (factor 6).
  - **No tocar** los cuerpos de los generadores en `generation/` (factor 6).

**Tareas (quirúrgicas, NH18):**
1. Identificar la rama de despacho por `tipo` en `_ciclo_w3` (probablemente un `if tipo == "archivo_recuperacion_00": ... elif tipo == "archivo_recuperacion_01": ...` etc.).
2. Sustituir cada `EstadoGenerator().generar(...)` / `IndiceGenerator().generar(...)` / etc. por una invocación al endpoint correspondiente (o al método individual del módulo — ver decisión abajo).
3. **Decisión de implementación (P5 + NH29):** el W3 corre dentro del mismo proceso Python que el daemon. Hacer una llamada HTTP a `localhost:8088/generar-00` es posible pero introduce overhead de red y dependencia del servidor. La alternativa es invocar directamente `SubprocesoArchivos()._generar_00(workspace_dir=ws)` (método individual creado en F5). Esta segunda opción respeta la letra de C-07 ("invoca endpoints de módulos") si se interpreta "endpoint" como "método público del módulo" (no necesariamente HTTP). La spec §10 línea 792-797 usa la frase "invoca el módulo responsable **vía su endpoint**" y lista los endpoints HTTP. **Este plan propone la interpretación literal HTTP** — el W3 invoca `POST /generar-00` (etc.) vía un cliente HTTP interno (`urllib.request` o `http.client`, ambos de la stdlib, portables NH29 P5+P6). Si el Crítico prefiere la interpretación "método directo" por rendimiento, se re-concilia en C-ciclo siguiente. **Para F6, este plan cablea la invocación HTTP** y declara la alternativa como propuesta de re-conciliación (ver §10).
4. Implementar un helper `_invoke_module_endpoint(endpoint_path: str, payload: dict) -> dict` en `pipeline_w3.py` (~15-20 líneas) que haga `POST http://localhost:8088{endpoint_path}` con `json=payload` y devuelva la respuesta parseada. Usar `urllib.request` (stdlib, portable).
5. En la rama de despacho, sustituir las instanciaciones por `_invoke_module_endpoint("/generar-00", {...})` (etc.).
6. **No tocar** el cuerpo del bucle de 9 pasos. **No tocar** `pipeline_cascada.py`. **No tocar** los cuerpos de los generadores.
7. **Crear el test nuevo** `tests/test_w3_invoca_modulo_00_v76.py` (ver §6) — verificación de C-07.2: con el workspace real (`00` faltante), verifica que el W3 #1 invoca el módulo de generar `00` vía su endpoint y el módulo genera el archivo. El test mockea el cliente HTTP interno (o arranca el daemon en un puerto de prueba) y verifica que la invocación al endpoint ocurre.

**Verificación mecánica (Linux + Windows):**
```bash
# C-07.1 — código que invoca endpoints de módulos en pipeline_w3.py
grep -nE "invoke.*endpoint|endpoint.*module|invoke_module|/generar-0[0-3]|/enriquecer-bloque|modulo.*endpoint" contexto_zai/pipeline_w3.py | wc -l
# esperado: ≥1

# Verificación adicional (NH18 — no instanciación directa de generadores en el W3)
grep -nE "EstadoGenerator\(\)|IndiceGenerator\(\)|DecisionesGenerator\(\)|ObjetivoGenerator\(\)|EnrichmentModule\(\)" contexto_zai/pipeline_w3.py | wc -l
# esperado: 0 (tras F6 — el W3 invoca endpoints, no instancias directas)

# C-07.2 — test_existente
python3 -m pytest contexto_zai/tests/test_w3_invoca_modulo_00_v76.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline_w3.py', doraise=True); print('OK')"
```

---

### F7 — C-06 (P18 y P19 antes de la segunda auditoría) — C-06.1, C-06.2

**Decisión cerrada:** C-06 (informe §2.C-06).
**Criterio:** C-06.1, C-06.2 (spec §6, §10).

**Objetivo.** Mover `_consolidar_decisiones_llm` (P18) y `_regenerar_indice_tras_enriquecimiento` (P19) del sitio post-D7 al paso 5, antes del paso 6 (segunda auditoría). **No tocar los cuerpos de P18/P19** (factor 6) — sólo el sitio de invocación.

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `pipeline.py`:
  - **Sitio de invocación actual de P18/P19 (post-D7)** — eliminar las dos invocaciones de ese sitio.
  - **Paso 5 (subproceso de archivos, introducido en F4)** — añadir las dos invocaciones al inicio del paso 5, antes de `SubprocesoArchivos._generar_archivos_recuperacion`:
    ```python
    # --- Paso 5: Subproceso de archivos (C-04, C-06, C-10) ---
    self._consolidar_decisiones_llm(workspace_dir=ws)        # P18 (C-06)
    self._regenerar_indice_tras_enriquecimiento(workspace_dir=ws)  # P19 (C-06)
    SubprocesoArchivos()._generar_archivos_recuperacion(workspace_dir=ws)
    ```
  - **No tocar** los cuerpos de `_consolidar_decisiones_llm` y `_regenerar_indice_tras_enriquecimiento` (factor 6).

**Tareas (quirúrgicas, NH18):**
1. Identificar el sitio actual de invocación de `_consolidar_decisiones_llm` y `_regenerar_indice_tras_enriquecimiento` en `pipeline.py` (probablemente después de la invocación al D7, post-paso 8).
2. Eliminar las dos invocaciones del sitio post-D7.
3. Añadir las dos invocaciones al inicio del paso 5 (introducido en F4), antes de `SubprocesoArchivos._generar_archivos_recuperacion`.
4. **No tocar** los cuerpos de P18/P19. **No tocar** `pipeline_archivos.SubprocesoArchivos` cuerpo. **No tocar** `pipeline_d7._bucle_d7`.
5. **No hay test nuevo en F7** — C-06 no tiene `test_existente` en el catálogo canónico (sólo presencia C-06.2 y ausencia C-06.1 con verificación AST). La verificación es mecánica vía AST.

**Verificación mecánica (Linux + Windows):**
```bash
# C-06.1 — P18/P19 NO se invocan después del D7 (AST check)
python3 -c "
import ast
src = open('contexto_zai/pipeline.py', encoding='utf-8').read()
lines = src.splitlines()
markers = ['_consolidar_decisiones_llm', '_regenerar_indice_tras_enriquecimiento']
d7_marker = '_bucle_d7'
consolidate_lines = [i+1 for i,l in enumerate(lines) if any(m in l for m in markers)]
d7_lines = [i+1 for i,l in enumerate(lines) if d7_marker in l]
if consolidate_lines and d7_lines:
    after_d7 = [l for l in consolidate_lines if l > min(d7_lines)]
    print('FAIL: P18/P19 after D7' if after_d7 else 'OK')
else:
    print('OK (markers or D7 not found)')
"
# esperado: OK

# C-06.2 — P18/P19 se invocan en pipeline.py (presencia)
grep -nE "_consolidar_decisiones_llm|_regenerar_indice_tras_enriquecimiento" contexto_zai/pipeline.py | wc -l
# esperado: ≥2

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline.py', doraise=True); print('OK')"
```

---

### F8 — C-08 + C-09 (D7 recibe déficit + no audita) + C-01.2 (introducir W3 #2) — C-08.1, C-09.1, C-09.2, C-01.2

**Decisión cerrada:** C-08 + C-09 (informe §2.C-08, §2.C-09) + C-01 parcial (introducción del W3 #2).
**Criterio:** C-08.1, C-09.1, C-09.2, C-01.2 (spec §6, §10).

**Objetivo.** Introducir la invocación del W3 #2 en el paso 7 (entre paso 6 y paso 8). Cambiar la entrada del D7 para recibir `result.pending_tasks` (déficit filtrado del W3 #1 y W3 #2 — no rediscover). Eliminar las llamadas a `auditar_bloques` dentro del bucle D7. Si el D7 necesita verificar, usa `auditar_completitud` desde fuera del bucle. **No tocar `_bucle_d7` como terminación ni `generar_informe_incompletitud` (factor 6).**

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `pipeline.py`:
  - **Tras la segunda auditoría (paso 6) y antes del D7 (paso 8)** — introducir bloque etiquetado `# --- Paso 7: W3 #2 (C-01.2, C-07) ---` que invoca `CicloW3(...)._ciclo_w3(result.pending_tasks)` (segunda pasada). El W3 #2 consume `result.pending_tasks` (poblado por F2 tras paso 6) y resuelve las que pueda; las no resueltas quedan en `result.pending_tasks` para el D7 (paso 8).
- `pipeline_d7.py`:
  - **Entrada del `_bucle_d7`** — cambiar para recibir `result.pending_tasks` (déficit filtrado) en lugar de auditar y redescubrir. El D7 no audita, no redescubre.
  - **Llamadas a `auditar_bloques` dentro del bucle D7** — eliminarlas. Si el D7 necesita verificar algo, usa `auditar_completitud` desde fuera del bucle (no `auditar_bloques`).
  - **No tocar** `_bucle_d7` como terminación (el cuerpo del bucle que entrega el déficit al agente y produce el informe de incompletitud — factor 6).
  - **No tocar** `generar_informe_incompletitud` (C-12).

**Tareas (quirúrgicas, NH18):**
1. En `pipeline.py`, introducir bloque `# --- Paso 7: W3 #2 ---` tras la segunda auditoría (paso 6). Invocar el W3 con `result.pending_tasks` como entrada. Capturar el resultado: `result.pending_tasks = w3_2_result.pending_tasks_no_resueltas`. Añadir log: `logger.info("[Paso 7] W3 #2 ejecutado: %d pending_tasks entrantes, %d resueltas, %d restantes para D7", n_in, n_resueltas, n_restantes)`.
2. En `pipeline.py`, el bloque `# --- Paso 8: D7 ---` (que ya existe de v7.5.2) ahora pasa `result.pending_tasks` al D7 en lugar de dejarlo auditar. Añadir log: `logger.info("[Paso 8] D7 recibe %d pending_tasks (déficit)", len(result.pending_tasks))`.
3. En `pipeline_d7.py: CicloD7._bucle_d7` (entrada), cambiar para recibir `result.pending_tasks` como parámetro explícito (o leerlo del `result` que ya tiene). Eliminar cualquier llamada a `auditar_bloques` o `auditar_completitud` dentro del bucle. Si el D7 necesita verificar (por ejemplo, antes de generar el informe de incompletitud), usa `auditar_completitud` desde fuera del bucle — un único sitio, declarado explícitamente.
4. **No tocar** `_bucle_d7` como terminación (el cuerpo que entrega el déficit al agente y produce el informe de incompletitud — Invariante 3). **No tocar** `generar_informe_incompletitud` (C-12). **No tocar** `pipeline_cascada.py`. **No tocar** `_ciclo_w3` cuerpo.
5. **Crear el test nuevo** `tests/test_d7_recibe_deficit_w3_v76.py` (ver §6) — verificación de C-08.1: con el workspace real (22 bloques completos, `00`/`03` faltantes), lanza el daemon, deja que W3 #1 y W3 #2 intenten resolver, y verifica que el D7 (paso 8) sólo recibe las pending_tasks que el W3 no pudo resolver.

**Verificación mecánica (Linux + Windows):**
```bash
# C-01.2 — W3 #2 entre paso 6 (segunda auditoría) y paso 8 (D7) en pipeline.py
grep -nE "w3_2|W3 #2|segunda.*w3|w3.*despues.*segunda_auditoria" contexto_zai/pipeline.py | wc -l
# esperado: ≥1

# C-09.1 — ausencia de auditar_bloques dentro del D7 (ausencia)
grep -nE "auditar_bloques" contexto_zai/pipeline_d7.py | wc -l
# esperado: 0

# Verificación adicional C-09 — auditar_completitud en D7 sólo desde fuera del bucle
grep -nE "auditar_completitud" contexto_zai/pipeline_d7.py | wc -l
# esperado: 0 o sólo fuera del cuerpo de _bucle_d7 (verificación manual AST)

# C-09.2 — D7 recibe result.pending_tasks
grep -nE "result\.pending_tasks|pending_tasks\s*=\s*.*result|recibe.*pending_tasks" contexto_zai/pipeline_d7.py | wc -l
# esperado: ≥1

# C-08.1 — test_existente
python3 -m pytest contexto_zai/tests/test_d7_recibe_deficit_w3_v76.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline.py', doraise=True); py_compile.compile('contexto_zai/pipeline_d7.py', doraise=True); print('OK')"
```

---

### F9 — Cierre + Gauntlet + empaquetado — C-01.5 + verificación C-12..C-20 + Gauntlet 28 checks

**Decisión cerrada:** ninguna (cierre de las 11 decisiones C-01..C-11 + verificación de los 9 criterios mantenidos C-12..C-20).
**Criterio:** C-01.5 (test_existente final — los 10 pasos en orden) + verificación de C-12..C-20 (mantenidos) + Gauntlet 28 checks canónicos.

**Objetivo.** Verificar que las 8 fases anteriores cerraron C-01..C-11 sin romper C-12..C-20 (mantenidos). Crear el test final `tests/test_pipeline_10_pasos_v76.py` (C-01.5 — los 10 pasos en orden). Ejecutar el Gauntlet determinista con datos reales del workspace (NH25: 22 bloques, `chat 1587a945`, `00`/`03` faltantes). Actualizar `update_czai.ps1` a `$VersionEntrega = "7.6"`. Regenerar `MANIFIESTO_ENTREGA.txt` con SHA256. Añadir la sesión 22 al `worklog.md`. Empaquetar el `.zip` para la entrega al Director.

**Archivos tocados:**
- `tests/test_pipeline_10_pasos_v76.py` — crear (verificación de C-01.5).
- `update_czai.ps1` — actualizar `$VersionEntrega = "7.6"`. Añadir los 9 tests `test_*_v76.py` a `$TestsE2E`. Añadir las 28 sentencias canónicas a `$SentenciasPrueba`. Añadir las 9 verificaciones de C-12..C-20 mantenidos.
- `MANIFIESTO_ENTREGA.txt` — regenerar con SHA256 desde zip bytes.
- `worklog.md` — añadir la sesión 22 (v7.6): 11 decisiones C-01..C-11, 9 fases, 9 archivos Python modificados + 9 tests nuevos.

**Tareas:**
1. **Crear el test final** `tests/test_pipeline_10_pasos_v76.py` — verificación de C-01.5: lanza el daemon con el workspace real (22 bloques, `00`/`03` faltantes), lee `serve.log`, verifica que aparecen marcas de los 10 pasos en orden (0→1→2→3→4→5→6→7→8→9) con W3 #1 (paso 4) y W3 #2 (paso 7) visibles. El test cubre todo el pipeline — sólo puede pasar tras F1-F8 completas.
2. **Verificación C-12** (D7 informe incompletitud): `grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py` → ≥1 (presencia). F8 no toca `generar_informe_incompletitud` (factor 6).
3. **Verificación C-13** (datos Director por código): `grep -rnE "__DIRECTOR__|__EMAIL__|__MODELO_AGENTE__|__ACTA_NACIMIENTO__" contexto_zai/ --include="*.py"` → 0 (ausencia). F1-F8 no introducen placeholders.
4. **Verificación C-14** (sin duplicación 00/03): `grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py` → ≥1 (presencia). F5 no toca la línea 1094 (factor 6).
5. **Verificación C-15** (Orchestrator Caso 4 sin share_id): `git diff d1f348a -- contexto_zai/process/orchestrator.py` → sólo cambios de F2 (propagación pending_tasks), nada más.
6. **Verificación C-16** (VigilanteWorkspace monitor de progreso): `grep -nE "_VigilanteWorkspace|class VigilanteWorkspace" contexto_zai/mini-services/pipeline-daemon/index.py` → ≥1 (presencia). F5 no toca el vigilante.
7. **Verificación C-17** (sin placeholders en código activo): `test ! -f contexto_zai/generation/placeholder_replacer.py` → OK. `grep -rnE "pendiente_enriquecer_w3" contexto_zai/ --include="*.py"` → 0.
8. **Verificación C-18** (auditoría detecta archivos ausentes): `grep -nE "00_estado_actual\.md.*exists\(\)|01_indice_recuperacion\.md.*exists\(\)|02_decisiones_clave\.md.*exists\(\)|03_objetivo_proyecto\.md.*exists\(\)" contexto_zai/pipeline_auditoria.py | wc -l` → ≥4. F2 y F3 no eliminan este bloque (factor 6).
9. **Verificación C-19** (SubprocesoArchivos condicional): `grep -nE "_es_cronologico|_hay_intercambios_nuevos" contexto_zai/pipeline.py` → ≥1 (presencia). F4 no elimina este guard (factor 6).
10. **Verificación C-20** (daemon persiste opciones del Caso 4): `grep -nE "waiting_for_agent|_persistir_opciones_caso4" contexto_zai/mini-services/pipeline-daemon/index.py` → ≥1 (presencia). F5 no toca `main()` ni `_persistir_opciones_caso4`.
11. **Gauntlet completo (28 checks canónicos):** ejecutar los 11 criterios C-01..C-11 con sus 28 checks (16 presencia + 3 ausencia + 9 test_existente) contra el workspace real `_metadata.json` activo (NH25: 22 bloques, `chat 1587a945`, `00`/`03` faltantes). Veredicto JSON `{"aprobado": true, "items_fallados": []}`. **Si algún check falla, no se empaqueta.**
12. **Compilación Python (sanidad, R11):** `python3 -c "import py_compile; [py_compile.compile(f'contexto_zai/{p}', doraise=True) for p in ['pipeline.py','pipeline_auditoria.py','pipeline_w3.py','pipeline_d7.py','pipeline_archivos.py','process/orchestrator.py','process/recovery_cycle.py','process/incremental_cycle.py','mini-services/pipeline-daemon/index.py']]; print('OK')"` — los 9 archivos Python modificados/verificados.
13. **Actualizar `update_czai.ps1`:**
    - `$VersionEntrega = "7.6"`.
    - `$TestsE2E`: `python -m pytest contexto_zai/tests/test_*_v76.py -v` (9 tests).
    - `$SentenciasPrueba`: las 28 sentencias canónicas de C-01..C-11 (16 grep + 3 AST ausencia + 9 pytest) + las 9 verificaciones de C-12..C-20 (mantenidos).
    - `$ArchivosRequeridos`: los 9 archivos Python modificados + 9 tests nuevos + `update_czai.ps1` + `MANIFIESTO_ENTREGA.txt` + `1-LEER-PRIMERO.txt` + `worklog.md`.
14. **Empaquetar `.zip` sin `.git` (L022).** Sentencias con prefijo `contexto_zai.` + `PYTHONPATH=parent` (L023).
15. **`git add && git commit -m "v7.6: C-01..C-11 reestructuración del pipeline a 10 pasos (0-9) con W3 #1/W3 #2, módulos con endpoints, auditoría propaga/compara, D7 recibe déficit — sobre v7.5.2 (d1f348a)"`**.
16. **Generar `MANIFIESTO_ENTREGA.txt`** con SHA256 desde zip bytes.
17. **Añadir sesión 22 al `worklog.md`** con el resumen de las 9 fases.

**Verificación mecánica (Linux + Windows):**
```bash
# C-12 — D7 informe incompletitud (presencia)
grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py  # → ≥1

# C-13 — ausencia de placeholders
grep -rnE "__DIRECTOR__|__EMAIL__|__MODELO_AGENTE__|__ACTA_NACIMIENTO__" contexto_zai/ --include="*.py" | wc -l  # → 0

# C-14 — sin duplicación 00/03
grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py  # → ≥1

# C-15 — Orchestrator sólo modificado en F2 (propagación)
git diff d1f348a -- contexto_zai/process/orchestrator.py | wc -l  # → sólo cambios C-02

# C-16 — VigilanteWorkspace intacto
grep -nE "_VigilanteWorkspace|class VigilanteWorkspace" contexto_zai/mini-services/pipeline-daemon/index.py  # → ≥1

# C-17 — sin placeholders en código activo
test ! -f contexto_zai/generation/placeholder_replacer.py && echo "OK" || echo "FAIL"  # → OK
grep -rnE "pendiente_enriquecer_w3" contexto_zai/ --include="*.py" | wc -l  # → 0

# C-18 — auditoría detecta archivos ausentes
grep -nE "00_estado_actual\.md.*exists\(\)|01_indice_recuperacion\.md.*exists\(\)|02_decisiones_clave\.md.*exists\(\)|03_objetivo_proyecto\.md.*exists\(\)" contexto_zai/pipeline_auditoria.py | wc -l  # → ≥4

# C-19 — SubprocesoArchivos condicional
grep -nE "_es_cronologico|_hay_intercambios_nuevos" contexto_zai/pipeline.py  # → ≥1

# C-20 — daemon persiste opciones Caso 4
grep -nE "waiting_for_agent|_persistir_opciones_caso4" contexto_zai/mini-services/pipeline-daemon/index.py  # → ≥1

# Gauntlet completo (28 checks) — re-ejecutar los 11 bloques de F1-F8
python3 -m pytest contexto_zai/tests/test_*_v76.py -v  # → 9 tests, exit 0

# C-01.5 — test_existente final (los 10 pasos en orden)
python3 -m pytest contexto_zai/tests/test_pipeline_10_pasos_v76.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; [py_compile.compile(f'contexto_zai/{p}', doraise=True) for p in ['pipeline.py','pipeline_auditoria.py','pipeline_w3.py','pipeline_d7.py','pipeline_archivos.py','process/orchestrator.py','process/recovery_cycle.py','process/incremental_cycle.py','mini-services/pipeline-daemon/index.py']]; print('OK')"
```

---

## 4. Lo que NO se toca (factor 6 por fase)

| Fase | NO se toca (factor 6 — grafos internos protegidos) |
|---|---|
| **F1** | `pipeline_cascada.py` (cascada N1→N2→N3). `pipeline_w3._ciclo_w3` cuerpo. `pipeline_d7._bucle_d7` cuerpo. `process/orchestrator.py` (4 opciones del Flujo 3 — F1 sólo consume su contrato). `models.py`. `mini-services/pipeline-daemon/index.py:/elegir-opcion-contexto` (165, 381-481). `_VigilanteWorkspace` (582-650). `RotatingFileHandler`. `subagents/launcher.py`, `subagents/_task_bridge.py`. `platforms/`. `generation/*` cuerpos. Línea 42 `sys.path.insert(0, "/home/z/my-project")` (excepción NH29 P1, propuesta C1.1 fuera del informe v7.6). |
| **F2** | `pipeline_auditoria.auditar_bloques`/`auditar_metadata`/`auditar_calidad` cuerpos (F2 sólo modifica el retorno de `auditar_workspace_completo`/`auditar_completitud`). `pipeline_d7._bucle_d7`. `pipeline_w3._ciclo_w3`. `process/orchestrator.py` (4 opciones del Flujo 3 — F2 sólo añade propagación de pending_tasks, no toca las 4 opciones). |
| **F3** | `auditar_bloques`/`auditar_metadata`/`auditar_calidad` cuerpos (F3 sólo añade bloque nuevo de comparación con fuente). Bloque de verificación de los 4 archivos (C-18, ya presente desde v7.5.2 — no se toca). `pipeline_d7.py`. `pipeline.py` (F3 no toca pipeline — sólo `pipeline_auditoria.py`). |
| **F4** | `pipeline_archivos.SubprocesoArchivos._generar_archivos_recuperacion` cuerpo (F4 sólo cambia dónde se invoca, no cómo). `pipeline_w3._ciclo_w3` cuerpo. `pipeline_d7._bucle_d7`. `pipeline_cascada.py`. `process/recovery_cycle.py`/`process/incremental_cycle.py` cuerpos fuera de la invocación a `SubprocesoArchivos`. |
| **F5** | Semántica de los 4 archivos (C-14 — F5 sólo descompone el método en 4, no cambia la lógica de generación). Pasos 1-3 de `_generar_archivos_recuperacion` cuerpos (se extraen textualmente a los métodos individuales sin cambiar comportamiento). `/elegir-opcion-contexto` (165, 381-481). `/generar-archivos` legacy (273-285). `_VigilanteWorkspace` (582-650). `RotatingFileHandler`. `main()` (530-579). `generation/*` cuerpos. |
| **F6** | `_ciclo_w3` cuerpo del bucle de 9 pasos (F6 sólo cambia la rama de despacho — los 9 pasos del bucle no se tocan). `pipeline_cascada.py`. `generation/*` cuerpos (los generadores se invocan vía endpoints HTTP, no se modifican). `pipeline_d7.py`. `pipeline.py`. |
| **F7** | Cuerpos de `_consolidar_decisiones_llm` (P18) y `_regenerar_indice_tras_enriquecimiento` (P19) (F7 sólo mueve el sitio de invocación). `pipeline_archivos.SubprocesoArchivos` cuerpo. `pipeline_d7._bucle_d7`. `pipeline_w3._ciclo_w3`. |
| **F8** | `_bucle_d7` como terminación (el cuerpo del bucle que entrega el déficit al agente — Invariante 3). `generar_informe_incompletitud` (C-12). `pipeline_cascada.py`. `_ciclo_w3` cuerpo. `pipeline_archivos.SubprocesoArchivos`. |
| **F9** | Ningún archivo de código Python. Sólo `tests/test_pipeline_10_pasos_v76.py` (nuevo), `update_czai.ps1`, `MANIFIESTO_ENTREGA.txt`, `worklog.md`. Verifica (no modifica) los 9 archivos Python tocados en F1-F8 y los 9 criterios mantenidos C-12..C-20. |

**Regla NH6 (recordatorio):** cualquier modificación fuera de la intervención quirúrgica declarada en §3 se considera violación del factor 6 y bloquea el paso a I (implementación).

**Grafos internos protegidos (espejo de spec §7):** grafo de cascada N1→N2→N3 (`pipeline_cascada.py`); `CicloW3._ciclo_w3` cuerpo del bucle de 9 pasos (`pipeline_w3.py`); `CicloD7._bucle_d7` como terminación (`pipeline_d7.py`); los 4 archivos de recuperación en su semántica (00-03); el pipeline como grafo secuencial (10 pasos 0-9 en v7.6); la abstracción `platforms/`; el `RotatingFileHandler` existente; `subagents/launcher.py` y `subagents/_task_bridge.py`; `process/orchestrator.py` (4 opciones del Flujo 3); el endpoint `/elegir-opcion-contexto`; el `_VigilanteWorkspace`; `models.py`; el logger unificado P1-P19 con I/O data; los generadores en `generation/` (cuerpos).

---

## 5. Portabilidad dual NH29 (P1-P6, viaja SIEMPRE dentro del ítem c)

La portabilidad dual viaja SIEMPRE dentro del ítem c. Aplicada por fase:

- **[P1] Imports sin rutas absolutas ni dependencias exclusivas de un solo entorno.**
  - Verificación: `grep -rnE "^import\s+/|^from\s+/" contexto_zai/ --include="*.py"` → 0.
  - Excepción conocida y aceptada (heredada de v7.5 C1.1, fuera del informe v7.6): `mini-services/pipeline-daemon/index.py` línea 42 `sys.path.insert(0, "/home/z/my-project")`. Ninguna fase F1-F8 la toca.
  - F1 no introduce nuevas rutas absolutas: `_actualizar_indices_final` usa `Path(workspace_dir) / "01_indice_recuperacion.md"` (relativa al workspace).
  - F2 no introduce nuevas rutas absolutas: `result.pending_tasks` es atributo de objeto, no FS.
  - F3 no introduce nuevas rutas absolutas: `_comparar_bloque_01_con_fuente` usa `Path(ws) / "bloque_01.md"` y lee la fuente vía `platforms/` (abstracción portable).
  - F4 no introduce nuevas rutas absolutas: la invocación al W3 #1 y a `SubprocesoArchivos` es por método, no por FS.
  - F5 no introduce nuevas rutas absolutas: los endpoints `/generar-00`..`/generar-03` son rutas HTTP, no FS.
  - F6 no introduce nuevas rutas absolutas: `_invoke_module_endpoint` hace `POST http://localhost:8088{path}` — `localhost` es portable; el puerto 8088 es configuración del daemon (no hardcodeado en el W3 — se pasa por parámetro o se lee de `config.py`).
  - F7 no introduce nuevas rutas absolutas: P18/P19 ya existen, sólo se mueve su sitio de invocación.
  - F8 no introduce nuevas rutas absolutas: W3 #2 y D7 reciben `result.pending_tasks` por parámetro.
- **[P2] Rutas relativas a la raíz del proyecto; separadores portables (`pathlib.Path`).**
  - Verificación: `grep -rnE "os\.path\.join\(|\"\\\\\"" contexto_zai/ --include="*.py" | grep -v "platforms/"` → 0 o justificado.
  - F1: `Path(workspace_dir) / "01_indice_recuperacion.md"`, `Path(workspace_dir) / "_metadata.json"` etc. — portable.
  - F3: `Path(ws) / "bloque_01.md"` — portable.
  - F5: los endpoints HTTP `/generar-00`..`/generar-03` — portables (URLs no dependen del FS).
- **[P3] Textos y código en UTF-8 sin BOM; escrituras con `encoding="utf-8"` declarada.**
  - Verificación: `grep -rnE "\.write_text\(|\.read_text\(|open\(" contexto_zai/ --include="*.py" | grep -v "encoding="` → 0 o justificado.
  - F1: `_actualizar_indices_final` escribe `_metadata.json`, `_daemon_status.json`, `_pending_tasks.json`, `_processed_blocks.json` con `path.write_text(json.dumps(...), encoding="utf-8")` (patrón ya presente en v7.5.2).
- **[P4] Fines de línea LF.**
  - Verificación: `file contexto_zai/pipeline.py` → "ASCII text" o "UTF-8 Unicode text" (sin "with CRLF line terminators").
  - El editor del sandbox escribe LF por defecto; `.gitattributes` no fuerza CRLF. F1-F9 respetan LF.
- **[P5] Sentencias de prueba y tests del baremo ejecutables en AMBOS entornos (Linux + Windows).**
  - Verificación: `python3 -m pytest contexto_zai/tests/test_*_v76.py -v` en Linux + `python -m pytest contexto_zai/tests/test_*_v76.py -v` en Windows PowerShell.
  - Equivalentes de grep en Windows: `Select-String -Path contexto_zai/pipeline.py -Pattern "paso_0|paso_9|W3 #1|W3 #2"`.
  - Los checks AST de C-06.1 (F7) y C-04.1 (F4) usan `python3 -c "import ast, ..."` — portable (Windows: `python -c "import ast, ..."`).
  - F6 `_invoke_module_endpoint` usa `urllib.request` (stdlib, portable en Linux + Windows).
- **[P6] Ningún comando del baremo que solo exista en uno de los dos entornos.**
  - Verificación: revisión manual de §3 y §8 — todos los comandos usan `grep` (disponible vía `Select-String` en PowerShell o `findstr` en cmd), `python3`/`python` (intercambiables), `test -f` (en Windows: `Test-Path`), o `pytest` (intercambiable).
  - Excepción: `curl` no se usa en v7.6 (los criterios son `grep`/`python -c`/`test_existente`).

---

## 6. Tests nuevos a crear (los `test_*_v76.py` que los criterios exigen)

Se crean en `contexto_zai/tests/`. Cada test debe ser portable (P1-P6), usar `pathlib.Path`, `encoding="utf-8"`, y datos reales del workspace o un workspace temporal con `_metadata.json` (NH25). Cada test se crea en la fase que cierra su criterio (la fase P — implementación — lo cablea).

| Test | Criterio que cierra | Fase que lo crea | Descripción |
|---|---|---|---|
| `tests/test_paso_0_antes_paso_1_paso_9_despues_paso_8_v76.py` | **C-11.3** | **F1** | Lanza el daemon con el workspace real (22 bloques, `00`/`03` faltantes), lee `serve.log`, verifica que `[Paso 0]` aparece antes del primer log de paso 1 (auditoría) y `[Paso 9]` aparece después del último log de paso 8 (D7). Creado en F1, verificado plenamente tras F8. |
| `tests/test_auditoria_propaga_pending_v76.py` | **C-02.2** | **F2** | Lanza el daemon con el workspace real, verifica que después de la auditoría inicial `result.pending_tasks` contiene `archivo_recuperacion_00` y `archivo_recuperacion_03` (los 2 faltantes reales) con bundle D9 completo. |
| `tests/test_auditoria_compara_fuente_v76.py` | **C-03.2** | **F3** | Con el workspace real (22 bloques, `chat 1587a945`), ejecuta la auditoría y verifica que si no hay intercambios nuevos en la fuente desde `ultimo_timestamp`, no crea pending_tasks de bloques nuevos; pero sí crea pending_tasks para `00` y `03` faltantes. |
| `tests/test_orden_pasos_3_4_5_6_v76.py` | **C-04.3** | **F4** | Lanza el daemon con el workspace real, lee `serve.log`, verifica el orden: enriquecimiento (paso 3) → W3 #1 (paso 4) → subproceso archivos (paso 5) → segunda auditoría (paso 6). |
| `tests/test_generar_00_individual_v76.py` | **C-05.5** | **F5** | Con el workspace real (`00` faltante), invoca el endpoint/método de generar `00` individualmente y verifica que sólo se crea `00_estado_actual.md` sin tocar `01`, `02`, `03`. |
| `tests/test_generar_individual_sha256_v76.py` | **C-10.1** | **F5** | Con el workspace real (`00` y `03` faltantes, `01` y `02` existen), invoca el W3 para resolver la pending_task de `00`, y verifica que `01` y `02` no se modifican (comparar SHA256 antes y después). |
| `tests/test_w3_invoca_modulo_00_v76.py` | **C-07.2** | **F6** | Con el workspace real (`00` faltante), verifica que el W3 #1 invoca el módulo de generar `00` vía su endpoint y el módulo genera el archivo. Mockea el cliente HTTP interno o arranca el daemon en un puerto de prueba. |
| `tests/test_d7_recibe_deficit_w3_v76.py` | **C-08.1** | **F8** | Con el workspace real (22 bloques completos, `00`/`03` faltantes), lanza el daemon, deja que W3 #1 y W3 #2 intenten resolver, y verifica que el D7 (paso 8) sólo recibe las pending_tasks que el W3 no pudo resolver. |
| `tests/test_pipeline_10_pasos_v76.py` | **C-01.5** | **F9** | Lanza el daemon con el workspace real (22 bloques, `00`/`03` faltantes), lee `serve.log`, verifica que aparecen marcas de los 10 pasos en orden (0→1→2→3→4→5→6→7→8→9) con W3 #1 (paso 4) y W3 #2 (paso 7) visibles. Test integral — sólo pasa tras F1-F8 completas. |

**Total: 9 tests nuevos.** Cada `test_existente` del catálogo canónico (9 tests: C-01.5, C-02.2, C-03.2, C-04.3, C-05.5, C-07.2, C-08.1, C-10.1, C-11.3) tiene exactamente 1 test `test_*_v76.py` con `expected=exit 0`.

**Convención de creación (GH-12 / motor v1.9.0):** los tests se crean como `inventario` (presencia del archivo) en la fase que los exige (F1-F9), y pasan a `test_existente` con `expected=exit 0` tras la fase que los cablea (la propia F1-F9 — el implementador crea el test Y el código en la misma fase). El motor v1.9.0 GH-12 acepta este ciclo de vida.

**Distribución por fase:** F1 (1 test), F2 (1), F3 (1), F4 (1), F5 (2), F6 (1), F7 (0 — C-06 no tiene `test_existente`), F8 (1), F9 (1). Total 9.

**Tests legacy retirados:** ninguno. Los 4 tests `test_*_v752.py` heredados de v7.5.2 (C-17..C-20) se mantienen vigentes; v7.6 no los retira (NH18: no reabre lo cerrado).

---

## 7. Sentencia de lanzamiento PowerShell para el Director

```powershell
# Sentencia de lanzamiento v7.6 — ejecutar en Windows PowerShell desde Descargas.
# Extrae update_czai.ps1 del .zip de la entrega y lo ejecuta con los pasos del Director.
$ErrorActionPreference = "Stop"
$zip = Get-ChildItem -Path "$env:USERPROFILE\Downloads" -Filter "contexto_zai_v7.6*.zip" |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $zip) { throw "No se encontro contexto_zai_v7.6*.zip en Descargas" }
$tmp = Join-Path $env:TEMP ("czai_v76_" + (Get-Random))
Expand-Archive -Path $zip.FullName -DestinationPath $tmp -Force
$script = Join-Path $tmp "contexto_zai\update_czai.ps1"
if (-not (Test-Path $script)) { throw "update_czai.ps1 no encontrado en el .zip" }
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& $script
```

**Resultado esperado:** el script `update_czai.ps1` (instanciado desde plantilla v1.2, NH15; `$VersionEntrega = "7.6"`) ejecuta los pasos del Director y produce veredicto JSON `{"aprobado": true, "items_fallados": []}` en `$env:USERPROFILE\Downloads\veredicto_contexto_zai_v7.6.json`. Si algún ítem falla (los 28 checks canónicos de C-01..C-11 + las 9 verificaciones de C-12..C-20 + los 9 tests `test_*_v76.py`), emite `.txt` legible con el problema y la entrega NO se aplica (umbral cero).

**Configuración del script instanciado (marcadores `<<...>>` sustituidos en F9):**
- `$NombreProyecto = "contexto_zai"`
- `$VersionEntrega = "7.6"`
- `$RutaLocalProyecto = "C:\Python\Proyectos\contexto_zai"` (raíz local del repo del proyecto).
- `$RepoGitHub = "https://github.com/Juank6507/contexto_zai.git"`
- `$RamaPrincipal = "main"`
- `$ArchivosRequeridos`: los 9 archivos Python modificados (`pipeline.py`, `pipeline_auditoria.py`, `pipeline_w3.py`, `pipeline_d7.py`, `pipeline_archivos.py`, `process/orchestrator.py`, `process/recovery_cycle.py`, `process/incremental_cycle.py`, `mini-services/pipeline-daemon/index.py`) + 9 tests nuevos (`test_*_v76.py`) + `update_czai.ps1` + `MANIFIESTO_ENTREGA.txt` + `1-LEER-PRIMERO.txt` + `worklog.md`.
- `$SentenciasPrueba`: las 28 sentencias canónicas de C-01..C-11 (16 grep presencia + 3 AST/python-c ausencia + 9 pytest) + las 9 verificaciones de C-12..C-20 (mantenidos).
- `$TestsE2E`: `python -m pytest contexto_zai/tests/test_*_v76.py -v` (9 tests).
- `$CondicionesPrevias`: `python --version`.
- `$ComandosPortabilidad`: 6 comandos (uno por ítem P1-P6 de §5).
- `$FuenteDatos`: workspace real con `_metadata.json` (`chat_id=1587a945-1eb0-405a-ad0f-d9a00fa9ae6c`, `ultimo_timestamp=1793671501.0`, `total_exchanges=649`) y `_pending_tasks.json` (NH25).

---

## 8. Gauntlet final (código vs cada punto conciliado)

El Gauntlet es **determinista** y se ejecuta **sólo tras F1-F8 completas**. Si cualquier check falla, **no se empaqueta** (umbral cero). El Gauntlet cubre:

### 8.1 — Criterios nuevos C-01..C-11 (28 checks canónicos)

| ID | Tipo | Comando mecánico (Linux + Windows) | Esperado | Fase |
|---|---|---|---|---|
| **C-01.1** | presencia | `grep -nE "w3.*=.*CicloW3\|CicloW3\(\).*ciclo_w3\|_resolver_pending_tasks_w3\|w3_1\|W3 #1" contexto_zai/pipeline.py \| wc -l` | ≥1 | F4 |
| **C-01.2** | presencia | `grep -nE "w3_2\|W3 #2\|segunda.*w3\|w3.*despues.*segunda_auditoria" contexto_zai/pipeline.py \| wc -l` | ≥1 | F8 |
| **C-01.3** | presencia | `grep -nE "paso[_ ]?0\|paso0\|_paso_0\|_run_paso_0\|tareas_previas\|arranque.*jwt\|decidir_flujo" contexto_zai/pipeline.py \| wc -l` | ≥1 | F1 |
| **C-01.4** | presencia | `grep -nE "paso[_ ]?9\|paso9\|_paso_9\|_run_paso_9\|actualizar_indices\|_actualizar_metadata_final" contexto_zai/pipeline.py \| wc -l` | ≥1 | F1 |
| **C-01.5** | test_existente | `python3 -m pytest contexto_zai/tests/test_pipeline_10_pasos_v76.py -v` | exit 0 | F9 |
| **C-02.1** | presencia | `grep -nE "result\.pending_tasks" contexto_zai/pipeline.py contexto_zai/process/orchestrator.py \| wc -l` | ≥1 | F2 |
| **C-02.2** | test_existente | `python3 -m pytest contexto_zai/tests/test_auditoria_propaga_pending_v76.py -v` | exit 0 | F2 |
| **C-03.1** | presencia | `grep -nE "primer.*exchange.*bloque_01\|bloque_01.*primer.*exchange\|ultimo.*exchange.*fuente\|cobertura_bloques\|chat_id.*1587a945" contexto_zai/pipeline_auditoria.py \| wc -l` | ≥1 | F3 |
| **C-03.2** | test_existente | `python3 -m pytest contexto_zai/tests/test_auditoria_compara_fuente_v76.py -v` | exit 0 | F3 |
| **C-04.1** | ausencia | `grep -nE "SubprocesoArchivos\._generar_archivos_recuperacion\(" contexto_zai/process/recovery_cycle.py contexto_zai/process/incremental_cycle.py \| wc -l` | 0 | F4 |
| **C-04.2** | presencia | `grep -nE "SubprocesoArchivos\._generar_archivos_recuperacion\(" contexto_zai/pipeline.py \| wc -l` | ≥1 | F4 |
| **C-04.3** | test_existente | `python3 -m pytest contexto_zai/tests/test_orden_pasos_3_4_5_6_v76.py -v` | exit 0 | F4 |
| **C-05.1** | presencia | `grep -nE "/generar-00\|def _generar_00\|def generar_00" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py \| wc -l` | ≥1 | F5 |
| **C-05.2** | presencia | `grep -nE "/generar-01\|def _generar_01\|def generar_01" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py \| wc -l` | ≥1 | F5 |
| **C-05.3** | presencia | `grep -nE "/generar-02\|def _generar_02\|def generar_02" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py \| wc -l` | ≥1 | F5 |
| **C-05.4** | presencia | `grep -nE "/generar-03\|def _generar_03\|def generar_03" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py \| wc -l` | ≥1 | F5 |
| **C-05.5** | test_existente | `python3 -m pytest contexto_zai/tests/test_generar_00_individual_v76.py -v` | exit 0 | F5 |
| **C-06.1** | ausencia | `python3 -c "import ast; src=open('contexto_zai/pipeline.py',encoding='utf-8').read(); lines=src.splitlines(); markers=['_consolidar_decisiones_llm','_regenerar_indice_tras_enriquecimiento']; d7='_bucle_d7'; cl=[i+1 for i,l in enumerate(lines) if any(m in l for m in markers)]; dl=[i+1 for i,l in enumerate(lines) if d7 in l]; after=[l for l in cl if dl and l>min(dl)]; print('FAIL' if after else 'OK')"` | OK | F7 |
| **C-06.2** | presencia | `grep -nE "_consolidar_decisiones_llm\|_regenerar_indice_tras_enriquecimiento" contexto_zai/pipeline.py \| wc -l` | ≥2 | F7 |
| **C-07.1** | presencia | `grep -nE "invoke.*endpoint\|endpoint.*module\|invoke_module\|/generar-0[0-3]\|/enriquecer-bloque\|modulo.*endpoint" contexto_zai/pipeline_w3.py \| wc -l` | ≥1 | F6 |
| **C-07.2** | test_existente | `python3 -m pytest contexto_zai/tests/test_w3_invoca_modulo_00_v76.py -v` | exit 0 | F6 |
| **C-08.1** | test_existente | `python3 -m pytest contexto_zai/tests/test_d7_recibe_deficit_w3_v76.py -v` | exit 0 | F8 |
| **C-09.1** | ausencia | `grep -nE "auditar_bloques" contexto_zai/pipeline_d7.py \| wc -l` | 0 | F8 |
| **C-09.2** | presencia | `grep -nE "result\.pending_tasks\|pending_tasks\s*=\s*.*result\|recibe.*pending_tasks" contexto_zai/pipeline_d7.py \| wc -l` | ≥1 | F8 |
| **C-10.1** | test_existente | `python3 -m pytest contexto_zai/tests/test_generar_individual_sha256_v76.py -v` | exit 0 | F5 |
| **C-11.1** | presencia | `grep -nE "paso[_ ]?0\|_paso_0\|tareas_previas\|arranque.*jwt\|decidir_flujo\|estructura_fuente\|caso[_ ]?[1-4]" contexto_zai/pipeline.py \| wc -l` | ≥1 | F1 |
| **C-11.2** | presencia | `grep -nE "paso[_ ]?9\|_paso_9\|actualizar_indices\|_actualizar_metadata_final\|_actualizar_processed_blocks_final\|_actualizar_daemon_status_final\|_actualizar_pending_tasks_final" contexto_zai/pipeline.py \| wc -l` | ≥1 | F1 |
| **C-11.3** | test_existente | `python3 -m pytest contexto_zai/tests/test_paso_0_antes_paso_1_paso_9_despues_paso_8_v76.py -v` | exit 0 | F1 |
| **(bonus NH18)** | ausencia | `grep -nE "EstadoGenerator\(\)\|IndiceGenerator\(\)\|DecisionesGenerator\(\)\|ObjetivoGenerator\(\)\|EnrichmentModule\(\)" contexto_zai/pipeline_w3.py \| wc -l` | 0 | F6 |

**Subtotal criterios nuevos: 28 checks (16 presencia + 3 ausencia + 9 test_existente) + 1 bonus NH18 = 29 verificaciones.**

### 8.2 — Criterios mantenidos C-12..C-20 (9 verificaciones — no se rompen)

| ID | Tipo | Comando mecánico | Esperado | Origen |
|---|---|---|---|---|
| **C-12** | presencia | `grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py` | ≥1 | v7.3 A4.3 — F8 no lo toca |
| **C-13** | ausencia | `grep -rnE "__DIRECTOR__\|__EMAIL__\|__MODELO_AGENTE__\|__ACTA_NACIMIENTO__" contexto_zai/ --include="*.py" \| wc -l` | 0 | v7.3 A3.2 — F1-F8 no reintroducen |
| **C-14** | presencia | `grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py` | ≥1 | v7.3 A3.3 — F5 no toca línea 1094 |
| **C-15** | git-diff | `git diff d1f348a -- contexto_zai/process/orchestrator.py \| wc -l` | sólo cambios F2 (propagación pending_tasks) | v7.5.1 — F2 añade propagación, nada más |
| **C-16** | presencia | `grep -nE "_VigilanteWorkspace\|class VigilanteWorkspace" contexto_zai/mini-services/pipeline-daemon/index.py` | ≥1 | v7.5.1 — F5 no toca vigilante |
| **C-17** | ausencia | `test ! -f contexto_zai/generation/placeholder_replacer.py && echo OK \|\| echo FAIL` + `grep -rnE "pendiente_enriquecer_w3" contexto_zai/ --include="*.py" \| wc -l` | OK + 0 | v7.5.2 D4 — F1-F8 no reintroducen |
| **C-18** | presencia | `grep -nE "00_estado_actual\.md.*exists\(\)\|01_indice_recuperacion\.md.*exists\(\)\|02_decisiones_clave\.md.*exists\(\)\|03_objetivo_proyecto\.md.*exists\(\)" contexto_zai/pipeline_auditoria.py \| wc -l` | ≥4 | v7.5.2 D2 — F2 y F3 no eliminan este bloque |
| **C-19** | presencia | `grep -nE "_es_cronologico\|_hay_intercambios_nuevos" contexto_zai/pipeline.py` | ≥1 | v7.5.2 D3 — F4 no elimina este guard |
| **C-20** | presencia | `grep -nE "waiting_for_agent\|_persistir_opciones_caso4" contexto_zai/mini-services/pipeline-daemon/index.py` | ≥1 | v7.5.2 D1 — F5 no toca `main()` |

**Subtotal criterios mantenidos: 9 verificaciones.**

### 8.3 — Verificaciones estructurales (compilación + tests legacy)

| Verificación | Comando | Esperado |
|---|---|---|
| Compilación Python (9 archivos modificados) | `python3 -c "import py_compile; [py_compile.compile(f'contexto_zai/{p}', doraise=True) for p in ['pipeline.py','pipeline_auditoria.py','pipeline_w3.py','pipeline_d7.py','pipeline_archivos.py','process/orchestrator.py','process/recovery_cycle.py','process/incremental_cycle.py','mini-services/pipeline-daemon/index.py']]; print('OK')"` | OK |
| Tests legacy v7.5.2 siguen pasando (4 tests) | `python3 -m pytest contexto_zai/tests/test_*_v752.py -v` | 4 tests, exit 0 |
| Tests nuevos v7.6 (9 tests) | `python3 -m pytest contexto_zai/tests/test_*_v76.py -v` | 9 tests, exit 0 |
| Portabilidad P1 (sin imports absolutos) | `grep -rnE "^import\s+/\|^from\s+/" contexto_zai/ --include="*.py" \| wc -l` | 0 (excepto línea 42 de index.py, excepción conocida) |
| Portabilidad P3 (escrituras con encoding) | `grep -rnE "\.write_text\(\|\.read_text\(\|open\(" contexto_zai/ --include="*.py" \| grep -v "encoding=" \| wc -l` | 0 o justificado |

**Subtotal verificaciones estructurales: 5 verificaciones.**

### 8.4 — Veredicto final

**Veredicto JSON** (`$env:USERPROFILE\Downloads\veredicto_contexto_zai_v7.6.json`):

```json
{
  "aprobado": true,
  "items_fallados": [],
  "resumen": {
    "criterios_nuevos_C01_C11": "28/28 checks canónicos (16 presencia + 3 ausencia + 9 test_existente)",
    "criterios_mantenidos_C12_C20": "9/9 verificaciones",
    "verificaciones_estructurales": "5/5 (compilación + 4 tests legacy + 9 tests nuevos + P1 + P3)",
    "total_verificaciones": 43,
    "fases_completadas": "F1, F2, F3, F4, F5, F6, F7, F8, F9",
    "archivos_modificados": 9,
    "tests_nuevos": 9,
    "tests_legacy_mantenidos": 4
  }
}
```

**Regla de empaquetado (umbral cero):** si cualquier verificación falla (cualquier check de C-01..C-11, cualquier verificación de C-12..C-20, cualquier test), el veredicto es `{"aprobado": false, "items_fallados": [...]}` y **no se empaqueta el `.zip`**. El `.txt` legible con el problema se entrega al Director para re-conciliación (ciclo C siguiente).

**Trazabilidad Gauntlet ↔ conciliación:** cada check del Gauntlet §8.1 corresponde a una fila de la tabla per-check del informe de conciliación v7.6 (líneas 178-205) y de la spec v7.6 §6 (líneas 614-647). Cada verificación de §8.2 corresponde a un criterio mantenido declarado en spec §1.3. La cobertura es **completa y bidireccional**: cada punto conciliado (C-01..C-11 + C-12..C-20) tiene ≥1 verificación mecánica en el Gauntlet.

---

## 9. Cumplimiento del baremo (§e del prompt)

| # | Requisito del baremo | Cumplimiento |
|---|---|---|
| 1 | Cobertura total — fases cubren C-01..C-11 con 30 checks | ✓ §1 (11/11 criterios en 9 fases; 28/28 checks canónicos en tabla per-check — ver nota de trazabilidad §1 sobre desajuste aritmético del resumen "30" del informe vs tabla "28" canónica) |
| 2 | Orden de dependencia declarado | ✓ §2 (9 fases, 9 justificaciones encadenadas; orden Paso0+Paso9 → C-02 → C-03 → C-04 → C-05+C-10 → C-07 → C-06 → C-08+C-09 → cierre = F1→F2→F3→F4→F5→F6→F7→F8→F9) |
| 3 | Detalle por fase — objetivo, archivos con líneas, tareas, verificación | ✓ §3 (9 fases, cada una con los 4 elementos + bloque `bash` de verificación mecánica Linux + Windows) |
| 4 | Sin reescrituras (NH18) | ✓ §3 (cada tarea marca regiones concretas; F1 añade 2 bloques + 1 helper; F2 añade 2 propagaciones + 1 cambio de retorno; F3 añade 1 helper + 1 invocación; F4 elimina 2 invocaciones + añade 2 bloques; F5 descompone 1 método en 4 + añade 4 endpoints; F6 sustituye 5 instanciaciones por 1 helper + 5 invocaciones endpoint; F7 mueve 2 invocaciones de sitio; F8 añade 1 bloque W3 #2 + cambia entrada D7 + elimina llamadas auditar_bloques; F9 crea 1 test + empaqueta). Ninguna reescritura de cuerpos protegidos. |
| 5 | Factor 6 por fase | ✓ §4 (tabla por fase + regla NH6 + lista de grafos internos protegidos) |
| 6 | Portabilidad dual NH29 | ✓ §5 (P1-P6 con verificación por ítem + aplicación por fase) |
| 7 | Tests nuevos | ✓ §6 (9 tests `test_*_v76.py`, distribuidos en 8 fases; tabla con criterio y fase que lo crea) |
| 8 | Sentencia de lanzamiento PowerShell | ✓ §7 (script + configuración de marcadores + veredicto JSON esperado) |
| 9 | Gauntlet final: código vs cada punto conciliado, sólo si pasa se empaqueta | ✓ §8 (Gauntlet con 28 checks canónicos C-01..C-11 + 9 verificaciones C-12..C-20 + 5 verificaciones estructurales = 43 verificaciones; umbral cero: si 1 falla, no se empaqueta) |

**Trazabilidad GH-13 (v1.9.0):** cada criterio C-01..C-11 está asignado a ≥1 fase en §1. El motor lo verificará al cargar.

**Trazabilidad GH-12 (v1.9.0):** cada criterio C-01..C-11 se cita al menos una vez en §1, §2, §3 (por fase), §6 (tests), §8 (Gauntlet), §9 (baremo). El motor lo verificará al cargar.

---

## 10. Propuestas de re-conciliación (C-ciclo siguiente) detectadas — NO se implementan

Estas propuestas NO se implementan en v7.6 (NH18: parche quirúrgico sobre lo conciliado). Se explican para que el Crítico las valore en el siguiente ciclo C.

### C3.1 — `sys.path.insert(0, "/home/z/my-project")` en el daemon (NH21 + NH29)
- **Heredada de v7.5 C1.1.** No se implementa en v7.6 porque no está en el informe de conciliación v7.6 C-01..C-11. Ninguna fase F1-F8 toca la línea 42 de `index.py`.
- **Propuesta:** sustituir por `sys.path.insert(0, str(Path(__file__).resolve().parents[3]))`.

### C3.2 — Interpretación de "endpoint" en C-07 (HTTP vs método directo)
- **Detección:** F6 propone interpretación literal HTTP (`POST /generar-00` vía `urllib.request`). La alternativa es invocar directamente `SubprocesoArchivos()._generar_00(workspace_dir=ws)` (método individual de F5) — más rápido, sin overhead de red, pero técnicamente no es "endpoint HTTP".
- **Impacto:** la interpretación HTTP respeta la letra de la spec §10 línea 792-797 ("invoca el módulo responsable **vía su endpoint**"). La interpretación método-directo respeta el espíritu (W3 no instancia generadores sueltos) pero no la letra.
- **Propuesta:** este plan cablea la interpretación HTTP (F6). Si el Crítico prefiere método-directo por rendimiento o simplicidad de tests, se re-concilia en C-ciclo siguiente y F6 se ajusta (cambiar `_invoke_module_endpoint` por `_invoke_module_method` que llama directamente al método individual).

### C3.3 — `_comparar_bloque_01_con_fuente` (F3): ubicación del helper
- **Detección:** F3 introduce un helper nuevo en `pipeline_auditoria.py`. ¿Vive como método de `AuditorWorkspace` o como función privada de módulo?
- **Impacto:** si vive como método, necesita `self` (acceso a `self._emit` o equivalente). Si vive como función, recibe el `emit` como parámetro.
- **Propuesta:** mientras la conciliación no decida, este plan lo coloca como método de `AuditorWorkspace` (acceso natural a los helpers de emisión de pending_tasks). Si la conciliación futura quiere reutilizarlo desde otro módulo (por ejemplo, desde el Orchestrator para validar cronología sin emitir), se extrae a `processing/chat_utils.py`.

### C3.4 — `_actualizar_indices_final` (F1): idempotencia y atomicidad
- **Detección:** F1 escribe 6 artefactos en el paso 9. Si el proceso falla a mitad (por ejemplo, tras escribir `01` pero antes de `_metadata.json`), el workspace queda en estado inconsistente.
- **Impacto:** el paso 9 es el cierre — si falla, el workspace está parcialmente actualizado.
- **Propuesta:** mientras la conciliación no decida, este plan escribe los 6 artefactos secuencialmente sin transacción. Si la conciliación futura exige atomicidad, se escribe a un directorio temporal y se renombra atómicamente al final (patrón write-to-temp-then-rename). v7.5.2 no tenía esta garantía; v7.6 no la introduce (NH18: no extender más allá de lo conciliado).

### C3.5 — Tests `test_*_v76.py` como inventario antes de P (heredada de v7.5 C1.3)
- **Heredada de v7.5 C1.3.** Los tests se crean en la fase que los exige (F1-F9) y pasan a `test_existente` con `expected=exit 0` tras la misma fase. El motor v1.9.0 GH-12 debe aceptar este ciclo de vida. Caso especial: `test_pipeline_10_pasos_v76.py` (C-01.5, creado en F9) — el test sólo puede pasar tras F1-F8 completas; F9 lo crea Y lo ejecuta en la misma fase.

### C3.6 — W3 #1 y W3 #2 como invocaciones del mismo `_ciclo_w3` (no dos bucles distintos)
- **Heredada de spec §2.13 alternativa descartada 1.** v7.6 introduce W3 #1 (paso 4) y W3 #2 (paso 7) como **invocaciones** del mismo `CicloW3._ciclo_w3` en dos puntos del pipeline, no como dos bucles distintos. El cuerpo del `_ciclo_w3` no se toca (factor 6). Esto ya está declarado en la spec; este plan lo respeta (F4 introduce la invocación W3 #1, F8 la invocación W3 #2 — ambas llaman al mismo `_ciclo_w3` con `result.pending_tasks` como entrada).

---

**Pasa a la valoración del Crítico (el agente).**

**Fin del plan v7.6.**
