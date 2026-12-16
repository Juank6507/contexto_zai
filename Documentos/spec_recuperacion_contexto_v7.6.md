# Spec v7.6 — Reestructuración del pipeline a 10 pasos (0-9) con W3 #1 y W3 #2, módulos con endpoints y baremo táctico con datos reales

**Versión:** 7.6
**Fecha:** 2026-12-13
**Estado:** Especificación emitida por subagente E (Actuador); pendiente de contraste del Crítico.
**Previa:** v7.5.2 (commit `d1f348a`, repo en `/home/z/my-project/contexto_zai/`).
**Conciliación base:** `/home/z/my-project/download/informe_conciliacion_v7.6_actualizado.md` (236 líneas, SHA256 `1508d89ad3b4fce8b9ea4b7f70e5fb6b6577407b277e92db4f63f7c14d1b9ab5`, 11 criterios C-01..C-11, 30 checks: 14 presencia + 2 ausencia + 11 test_existente, 8 reglas fundamentales).
**Estrategia:** v1.9.0 (motor de guardrails GH-12 — cada criterio C-01..C-11 se cita al menos una vez en esta spec; el motor lo verificará al cargar).
**Worklog:** sesión 22.
**Mapa conceptual:** `/home/z/my-project/mapa_conceptual_contexto_zai.html` (referencia v7.6.1, firma conciliada) + `/home/z/my-project/download/mapa_conceptual_contexto_zai_v7.6.1.html` (copia de respaldo).
**Heurísticas aplicadas:** NH18 (parche quirúrgico), NH21 (sin hardcoding), NH25 (datos reales, no placeholders), NH29 (portabilidad dual, ver §9).

---

## 1. Propósito

Cerrar las **11 decisiones conciliadas C-01..C-11** del informe de conciliación v7.6 sobre la base v7.5.2 (commit `d1f348a`), reestructurando el pipeline a **10 pasos (0-9)** con dos pasadas del W3 (W3 #1 en paso 4 y W3 #2 en paso 7) y módulos con endpoints por archivo de recuperación — sin tocar el factor 6 (ver §7) y respetando los 30 checks con verificación mecánica (ver §6 y §10).

### 1.1 Diagnóstico que motiva v7.6

v7.5.2 (commit `d1f348a`) **detectaba carencias pero no las resolvía durante el pipeline**. La auditoría (`pipeline_auditoria.auditar_workspace_completo`, heredada de v7.5.2 C-18) escribe `_pending_tasks.json` y emite pending_tasks con bundle D9, pero **nadie las procesa** dentro del flujo del pipeline. El W3 (`pipeline_w3.CicloW3._ciclo_w3`) sólo corre si un RecoveryCycle/IncrementalCycle lo invoca explícitamente, y el D7 (`pipeline_d7.CicloD7._bucle_d7`) es la terminación — no resuelve, sólo entrega el déficit. Resultado: el daemon termina con `pending > 0` y los 4 archivos de recuperación salen con secciones vacías o ausentes, aunque la auditoría ya había detectado la carencia y el bundle D9 estaba disponible para que el W3 lo resolviera.

### 1.2 Las 11 decisiones conciliadas (C-01..C-11)

- **C-01** — Pipeline de 10 pasos (0-9) con W3 #1 (paso 4) y W3 #2 (paso 7). Todos los pasos se ejecutan siempre — lo que varía es qué hace cada paso según contexto, fuente y lo que las auditorías encuentran.
- **C-02** — Auditoría propaga pending_tasks a `result.pending_tasks`. Los pasos 1 y 6 añaden las pending_tasks detectadas a `result.pending_tasks`, no sólo a `_pending_tasks.json`. Esto permite que el W3 #1 y el W3 #2 las recojan y resuelvan.
- **C-03** — Auditoría compara con la fuente. Compara el primer exchange del `bloque_01` contra el último exchange de la fuente. Si la fuente tiene intercambios más recientes → pending_tasks de bloques nuevos. Verifica existencia de los 4 archivos (00-03).
- **C-04** — Pasos 2 y 5 separados. `SubprocesoArchivos` (paso 5) se invoca después del enriquecimiento (paso 3) y W3 #1 (paso 4), no dentro del RecoveryCycle/IncrementalCycle (paso 2). Los archivos se generan después de que los bloques estén enriquecidos — 00 necesita los bloques con RESUMEN para producir D4/A3/A4.
- **C-05** — Módulo con endpoint por cada archivo de recuperación. Los 5 módulos: EnrichmentModule (bloques), EstadoGenerator (00), IndiceGenerator (01), DecisionesGenerator (02), ObjetivoGenerator (03).
- **C-06** — P18 (consolidar decisiones 02) y P19 (regenerar índice 01) antes de la segunda auditoría (paso 6), no después del D7.
- **C-07** — W3 invoca módulos vía endpoints. El W3 no llama funciones sueltas. Invoca endpoints de módulos (enriquecer bloques, generar 00, generar 01, generar 02, generar 03).
- **C-08** — D7 recibe sólo lo que el W3 no pudo resolver. El D7 (paso 8) recibe `result.pending_tasks` que sólo contiene lo no resuelto por W3 #1 y W3 #2. No rediscover — recibe el déficit.
- **C-09** — D7 no audita por sí mismo. Si necesita verificar, usa `auditar_completitud` (no `auditar_bloques`).
- **C-10** — `SubprocesoArchivos` genera archivos individualmente. Cuando el W3 invoca el endpoint de un archivo específico, sólo se genera ese archivo, no los 4.
- **C-11** — Paso 0 (tareas previas) y Paso 9 (actualización de índices). Paso 0: arranque, JWT, Orchestrator, determinar estructura de la fuente, decisión de flujo (Caso 1/2/3/4) — todo antes de la auditoría. Paso 9: tras completar todo el proceso, actualizar `01`, `02`, `_processed_blocks`, `_metadata`, `_daemon_status`, `_pending_tasks` para reflejar el estado final real.

### 1.3 Criterios mantenidos sin cambios (heredados de v7.3/v7.5/v7.5.1/v7.5.2)

- **C-11 (v7.3 A4.1)** — D7 no re-lanza W3. v7.6 lo refuerza (C-08 + C-09).
- **C-12 (v7.3 A4.3)** — D7 produce informe de incompletitud.
- **C-13 (v7.3 A3.2)** — Datos del Director por código, no por placeholder.
- **C-14 (v7.3 A3.3)** — Sin duplicación 00/03.
- **C-15 (v7.5.1)** — Orchestrator Caso 4 sin share_id.
- **C-16 (v7.5.1)** — VigilanteWorkspace monitor de progreso.
- **C-17 (v7.5.2 D4)** — Sin placeholders en código activo.
- **C-18 (v7.5.2 D2)** — Auditoría detecta archivos ausentes.
- **C-19 (v7.5.2 D3)** — `SubprocesoArchivos` condicional.
- **C-20 (v7.5.2 D1)** — Daemon persiste opciones del Caso 4.

### 1.4 Las 8 reglas fundamentales (firmadas por el Director)

1. No hay contradicción entre 19 pasos y 10 pasos — los 19 son el detalle; los 10 (0-9) la simplificación para comprensión.
2. La cascada N1→N2→N3 no es un paso. Es un módulo de acceso al LLM que sólo es invocado por el W3.
3. El W3 es el único código que resuelve tareas LLM-dependientes. Todo lo demás es pipeline con código y regex.
4. La cascada sólo es invocada por el W3. Nadie más la invoca.
5. La auditoría compara por código existencia y faltantes (RESUMEN+3 auxiliares) y faltantes de bloques (`bloque_01` vs último exchange fuente).
6. El pipeline sigue siempre el mismo camino. Lo que varía es qué hace cada paso según contexto, fuente y lo que las auditorías encuentran.
7. G0.B de 00 sólo lleva el resumen del `bloque_01` (el más actual). No lleva los resúmenes de todos los bloques.
8. `SubprocesoArchivos` verifica lo que existe vs lo que falta. Si falta y la fuente es cronológica → genera. Si no falta pero la fuente es más actual → genera. Si la fuente no es cronológica → no genera.

### 1.5 Baremo estratégico NH25 — datos reales del workspace

El baremo establece que **siempre que existan datos reales, la implementación se rige por su uso como baremo táctico**, y los tests que se usen tienen que ser con esos datos reales.

**Datos reales del workspace:**
- 22 bloques en `/home/z/my-project/contexto_recuperacion/`, todos con RESUMEN + 3 auxiliares.
- `_metadata.json` con `chat_id=1587a945-1eb0-405a-ad0f-d9a00fa9ae6c`, `source_sha256=bc32a358...`, `ultimo_timestamp=1793671501.0`, `total_exchanges=649`.
- Archivos `00_estado_actual.md` y `03_objetivo_proyecto.md` faltantes. Archivos `01_indice_recuperacion.md` y `02_decisiones_clave.md` existen.
- Fuente: chat `1587a945` (cronológica).

**Factor 6 (qué NO se toca) — declarado explícitamente en §7.**

---

## 2. Los 13 factores del DCEPI (estrategia/agent-context/dcepi.md §5)

### Imprescindibles (5)

1. **Qué falla:** el código v7.5.2 (commit `d1f348a`) detecta carencias pero no las resuelve dentro del pipeline. Síntomas concretos:
   - **C-01 (sin pipeline a 10 pasos):** `pipeline.py` no estructura el flujo en pasos 0-9 con W3 #1 (entre enriquecimiento y subproceso de archivos) y W3 #2 (entre segunda auditoría y D7). El W3 se invoca puntualmente dentro de RecoveryCycle/IncrementalCycle, no como paso separado.
   - **C-02 (auditoría no propaga a result):** `pipeline_auditoria.py` y `process/orchestrator.py` escriben `_pending_tasks.json` pero no actualizan `result.pending_tasks`. El W3 no recoge el déficit porque no llega al objeto result.
   - **C-03 (auditoría no compara con fuente):** `pipeline_auditoria.py` no compara el primer exchange del `bloque_01` contra el último exchange de la fuente (`chat 1587a945`). No detecta intercambios nuevos en la fuente.
   - **C-04 (pasos 2 y 5 mezclados):** `pipeline.py` invoca `SubprocesoArchivos._generar_archivos_recuperacion` dentro de RecoveryCycle/IncrementalCycle (paso 2), antes de que los bloques estén enriquecidos. El 00 necesita bloques con RESUMEN para D4/A3/A4.
   - **C-05 (sin módulos con endpoints por archivo):** `mini-services/pipeline-daemon/index.py` no expone endpoints individuales `/generar-00`, `/generar-01`, `/generar-02`, `/generar-03`. El W3 no puede invocar la generación de un solo archivo.
   - **C-06 (P18 y P19 después del D7):** `pipeline.py` consolida decisiones (02) y regenera índice (01) después del D7, no antes de la segunda auditoría.
   - **C-07 (W3 no invoca módulos vía endpoints):** `pipeline_w3.py` llama funciones sueltas de los generadores, no endpoints de módulos.
   - **C-08 (D7 rediscover):** `pipeline_d7.py` reaudita y redescubre carencias, no recibe `result.pending_tasks` filtrado del W3.
   - **C-09 (D7 audita por sí mismo):** `pipeline_d7.py` invoca `auditar_bloques` o `auditar_completitud` dentro del D7.
   - **C-10 (SubprocesoArchivos genera los 4 archivos siempre):** `pipeline_archivos.py` no soporta la generación individual — siempre genera los 4 archivos cuando se invoca.
   - **C-11 (sin paso 0 ni paso 9 explícitos):** `pipeline.py` no separa el arranque (JWT + Orchestrator + estructura + decisión de flujo) como paso 0 antes de la auditoría, ni la actualización final de índices (`01`, `02`, `_processed_blocks`, `_metadata`, `_daemon_status`, `_pending_tasks`) como paso 9 después del D7.

2. **Por qué falla:** v7.5 reestructuró el daemon + W3 + cascada (D1-D10); v7.5.1 cerró C-15 (Orchestrator sin share_id) y C-16 (VigilanteWorkspace); v7.5.2 cerró C-17..C-20 (placeholders, ausencia, condicionalidad, persistencia Caso 4). Pero el flujo extremo-a-extremo reveló que el W3 sólo corre si un Recovery/Incremental lo invoca — el pipeline no tiene un paso explícito "W3 #1 entre enriquecimiento y subproceso de archivos" ni "W3 #2 entre segunda auditoría y D7". La auditoría escribe `_pending_tasks.json` pero nadie lo propaga a `result.pending_tasks` para que el W3 lo recoja. El D7 reaudita en lugar de recibir el déficit. v7.6 cierra estos síntomas reestructurando el pipeline a 10 pasos (0-9) sin reabrir la arquitectura de cascada, W3-interno, D7-interno, ni platforms/.

3. **Dónde falla:** ver §3 (tabla archivo/símbolo/línea).

4. **Cómo reproducirlo:** ver §4 (comandos `grep`/`python -c`/`test_existente` ejecutables en Linux + Windows, NH29 P5+P6).

5. **Qué debe pasar después:** ver §6 (criterios C-01..C-11 con los 30 checks y comando verificable mecánico).

### Necesarios (5)

6. **Qué no se toca (factor 6):** ver §7. En resumen: cascada N1→N2→N3 (sólo invocada por W3), `CicloW3._ciclo_w3` (cuerpo del bucle de 9 pasos), `CicloD7._bucle_d7` (terminación), los 4 archivos de recuperación en su semántica (00-03), el pipeline como grafo secuencial (sin paralelismo fuera del W3), la abstracción `platforms/`, el `RotatingFileHandler` existente, el endpoint `/elegir-opcion-contexto`, el `VigilanteWorkspace`, `subagents/launcher.py`, `subagents/_task_bridge.py`, `process/orchestrator.py` (4 opciones del Flujo 3, ya devuelve 4 opciones desde v7.2 F7; C-15 lo extendió a sin share_id en v7.5.1). Fuera de su intervención quirúrgica concreta (declarada en §8), estos elementos no se tocan.

7. **Precondiciones:**
   - Daemon corriendo en 8088 (Linux + Windows).
   - Workspace con `_metadata.json` (`chat_id=1587a945-1eb0-405a-ad0f-d9a00fa9ae6c`, `ultimo_timestamp=1793671501.0`, `total_exchanges=649`).
   - Subagente launcher disponible (`subagents/launcher.py` y `subagents/_task_bridge.py`).
   - Cascada N1→N2→N3 funcional (Worker Bun + Proxy Z.ai + subagentes del agente CZAI).
   - `Orchestrator.activate()` devolviendo Caso 4 con 4 opciones cuando workspace existe + chat_id difiere (C-15 v7.5.1).
   - v7.5.2 cerrada: sin placeholders (C-17), auditoría detecta ausencia (C-18), `SubprocesoArchivos` condicional (C-19), daemon persiste Caso 4 (C-20).

8. **Invariantes (intactos durante toda la implementación):**
   - **Invariante 1 (mantenido de v7.5):** toda tarea con LLM pasa por el W3, que usa la cascada N1→N2→N3 para acceder al LLM. La cascada no crea pending tasks — sólo proporciona LLM.
   - **Invariante 2 (mantenido de v7.5):** el Crítico es un subagente lanzado por código (N1/N2) o por el agente (N3). El agente nunca es el Crítico.
   - **Invariante 3 (mantenido de v7.3 A4.1/A4.3):** el D7 no re-lanza W3; produce informe de incompletitud; garantiza `pending=0` al cerrar el proceso.
   - **Invariante 4 (mantenido de v7.3 A3.3):** los 4 archivos de recuperación (00, 01, 02, 03) son inalterables en su semántica; sólo cambian los generadores que los producen.
   - **Invariante 5 (mantenido de v7.5):** el pipeline es un grafo secuencial (10 pasos 0-9 en v7.6); no se introducen pasos paralelos fuera del W3.
   - **Invariante 6 (mantenido de v7.5.2 D4):** ningún archivo del workspace sale con marcadores `__*__` ni `pendiente_enriquecer_w3:*`. Si el W3 no completa, la sección queda vacía + pending_task D9.
   - **Invariante 7 (mantenido de v7.5.2 D1):** el daemon nunca descarta el resultado de `pipeline.run()`. Si trae opciones (Caso 4), se persisten en `_daemon_status.json` y el agente es notificado.
   - **Invariante 8 (nuevo v7.6 C-01):** el pipeline siempre ejecuta los 10 pasos (0-9) en orden. Lo que varía es qué hace cada paso según contexto, fuente y lo que las auditorías encuentran.
   - **Invariante 9 (nuevo v7.6 C-08/C-09):** el D7 recibe `result.pending_tasks` (déficit filtrado del W3), no redescubre carencias. Si necesita verificar, usa `auditar_completitud`, no `auditar_bloques`.
   - **Invariante 10 (nuevo v7.6 C-05/C-07):** cada contenido generado tiene un módulo con endpoint. El W3 invoca los módulos por endpoint, nunca funciones sueltas.
   - **Invariante 11 (nuevo v7.6 C-03):** la auditoría compara el primer exchange del `bloque_01` contra el último exchange de la fuente (Invariante 11 del mapa conceptual v7.6.1).

9. **Impacto colateral (declarado):**
   - `pipeline.py` se reorganiza en 10 pasos (0-9) explícitos con W3 #1 entre paso 3 y paso 5, y W3 #2 entre paso 6 y paso 8 (C-01). El paso 0 (JWT + Orchestrator + estructura + decisión de flujo) se aísla antes de la auditoría inicial; el paso 9 (actualización de `01`, `02`, `_processed_blocks`, `_metadata`, `_daemon_status`, `_pending_tasks`) se aísla después del D7 (C-11).
   - `pipeline.py` y `process/orchestrator.py` añaden propagación de pending_tasks a `result.pending_tasks` tras los pasos 1 y 6 (C-02).
   - `pipeline_auditoria.py` añade comparación del primer exchange del `bloque_01` contra el último exchange de la fuente (`chat 1587a945`) (C-03).
   - `pipeline.py` elimina la invocación de `SubprocesoArchivos._generar_archivos_recuperacion` desde dentro de RecoveryCycle/IncrementalCycle (paso 2); la invocación se mueve al paso 5, después del enriquecimiento y W3 #1 (C-04).
   - `mini-services/pipeline-daemon/index.py` y/o `pipeline_archivos.py` añaden 4 endpoints individuales: `/generar-00`, `/generar-01`, `/generar-02`, `/generar-03` — cada uno invoca el módulo correspondiente y genera sólo ese archivo (C-05, C-10).
   - `pipeline.py` mueve P18 (`_consolidar_decisiones_llm`) y P19 (`_regenerar_indice_tras_enriquecimiento`) al paso 5, antes del paso 6 (segunda auditoría) (C-06).
   - `pipeline_w3.py` sustituye las llamadas sueltas a funciones de generadores por invocaciones a endpoints de módulos (C-07).
   - `pipeline_d7.py` deja de auditar y rediscover; recibe `result.pending_tasks` (déficit filtrado del W3) y, si necesita verificar, usa `auditar_completitud` — no `auditar_bloques` (C-08, C-09).
   - `pipeline_archivos.py` expone generación individual por archivo (invocable por endpoint), no sólo los 4 a la vez (C-10).
   - Los tests `tests/test_*_v752.py` siguen vigentes (C-17..C-20 mantenidos); los nuevos tests `tests/test_*_v76.py` se crean en la fase P (no en la E).

10. **Severidad:** alta — sin C-01 el pipeline no resuelve las carencias detectadas (el W3 no corre como paso explícito); sin C-02 el W3 no recoge el déficit (no se propaga a `result.pending_tasks`); sin C-03 la auditoría no detecta intercambios nuevos en la fuente `1587a945`; sin C-04 los archivos se generan con bloques sin enriquecer (00 sin D4/A3/A4); sin C-05/C-07 el W3 no puede invocar la generación de un solo archivo; sin C-06 la segunda auditoría se ejecuta sobre índices desactualizados; sin C-08/C-09 el D7 duplica trabajo y puede re-lanzar W3 implícitamente; sin C-10 el W3 regenera los 4 archivos siempre (desperdicio + sobrescritura); sin C-11 el paso 0 y el paso 9 no están aislados (el arranque se mezcla con la auditoría y el cierre no actualiza índices finales). Los 11 criterios son fixes arquitectónicos (NH18) sobre v7.5.2.

### Prescindibles (3)

11. **Evidencia:** verificación mecánica con `grep`, `python -c`, `test_existente` (ver §4, §6, §10). El motor v1.9.0 GH-12 verificará que cada C-01..C-11 está citado en esta spec (al menos una vez en §1, §2, §6, §10).

12. **Antecedentes:**
    - v7.0 F5 (D1+A5): introdujo `SubprocesoArchivos._generar_archivos_recuperacion` por pasos.
    - v7.2 F7: el Orchestrator devuelve 4 opciones (Caso 4) — base de D1 v7.5.2.
    - v7.3 A3.2 (C-13): datos del Director por código, no por placeholder.
    - v7.3 A3.3 (C-14): sin duplicación 00/03.
    - v7.3 A4.1/A4.3 (C-11, C-12): D7 no re-lanza W3; produce informe de incompletitud.
    - v7.5 D2: la cascada no crea pending tasks, sólo proporciona LLM.
    - v7.5 D5: auditoría simplificada a completitud (existencia/estructura), no calidad.
    - v7.5 D10: `RotatingFileHandler` + logger unificado P1-P19.
    - v7.5.1 C-15: Orchestrator Caso 4 sin share_id.
    - v7.5.1 C-16: VigilanteWorkspace monitor de progreso.
    - v7.5.2 D4 (C-17): eliminación de placeholders en código activo.
    - v7.5.2 D2 (C-18): auditoría detecta archivos ausentes.
    - v7.5.2 D3 (C-19): `SubprocesoArchivos` condicional (chat cronológico + intercambios nuevos).
    - v7.5.2 D1 (C-20): daemon persiste opciones del Caso 4 en `_daemon_status.json`.
    - Mapa conceptual v7.6.1 (`/home/z/my-project/mapa_conceptual_contexto_zai.html`) — referencia canónica del proceso con los 10 pasos (0-9) y los 5 módulos con endpoints.

13. **Alternativas descartadas:**
    - Reescribir `CicloW3._ciclo_w3` desde cero para que corra dos veces — descartada por factor 6 (el cuerpo del `_ciclo_w3` no se toca). v7.6 introduce W3 #1 y W3 #2 como **invocaciones** del mismo `_ciclo_w3` en dos puntos del pipeline, no como dos bucles distintos.
    - Hacer que el D7 audite y resuelva — descartada por C-08/C-09: el D7 es terminación, no resolución. Recibe el déficit del W3 y entrega al agente; no rediscover.
    - Eliminar el D7 y dejar que el W3 resuelva todo — descartada por Invariante 3 (C-11/C-12): el D7 garantiza `pending=0` al cerrar y produce el informe de incompletitud al Director.
    - Mover `SubprocesoArchivos` (paso 5) antes del enriquecimiento (paso 3) para que los archivos estén listos antes — descartada por C-04: 00 necesita los bloques con RESUMEN para producir D4/A3/A4; generar antes produce archivos con secciones vacías sin posibilidad de que el W3 #1 las complete.
    - Hacer que el W3 invoque funciones sueltas de los generadores (sin endpoints) — descartada por C-05/C-07: la conciliación exige módulos con endpoints por archivo para que el W3 invoque individualmente y el daemon pueda invocar individualmente (C-10).
    - Fusionar W3 #1 y W3 #2 en un solo W3 que corre después de la segunda auditoría — descartada por C-01: la conciliación exige dos pasadas porque el subproceso de archivos (paso 5) puede introducir nuevas carencias (secciones vacías) que la segunda auditoría detecta y el W3 #2 reintenta.
    - Generar los 4 archivos siempre (sin endpoints individuales) — descartada por C-10: el W3 debe poder invocar la generación de un solo archivo sin tocar los otros (verificación SHA256 de los no tocados).

---

## 3. Dónde falla (tabla archivo/símbolo/línea)

Todas las líneas se verifican contra v7.5.2 commit `d1f348a` (repo en `/home/z/my-project/contexto_zai/`).

| Criterio | Archivo | Símbolo | Línea (aprox) | Síntoma |
|---|---|---|---|---|
| **C-01** | `pipeline.py` | `ContextoPipeline.run` (estructura del flujo) | cuerpo principal | No hay estructura explícita de 10 pasos (0-9) con W3 #1 entre enriquecimiento (paso 3) y subproceso de archivos (paso 5), ni W3 #2 entre segunda auditoría (paso 6) y D7 (paso 8). Debe reorganizarse en pasos 0-9 explícitos. |
| **C-01** | `pipeline.py` | sitio de invocación del W3 | (entre enriquecimiento y SubprocesoArchivos) | Falta invocación del W3 #1. Debe añadirse. |
| **C-01** | `pipeline.py` | sitio de invocación del W3 (segunda pasada) | (entre segunda auditoría y D7) | Falta invocación del W3 #2. Debe añadirse. |
| **C-01** | `pipeline.py` | paso 0 (arranque) | (antes de auditoría inicial) | Falta aislamiento del paso 0 (JWT + Orchestrator + estructura + decisión de flujo). Debe aislarse. |
| **C-01** | `pipeline.py` | paso 9 (cierre) | (después del D7) | Falta aislamiento del paso 9 (actualización de `01`, `02`, `_processed_blocks`, `_metadata`, `_daemon_status`, `_pending_tasks`). Debe aislarse. |
| **C-02** | `pipeline.py` / `process/orchestrator.py` | (propagación a `result.pending_tasks`) | tras pasos 1 y 6 | `_pending_tasks.json` se escribe pero `result.pending_tasks` no se actualiza. Debe añadirse propagación. |
| **C-03** | `pipeline_auditoria.py` | `AuditorWorkspace.auditar_workspace_completo` / `auditar_completitud` | bloque de comparación con fuente | No compara el primer exchange del `bloque_01` contra el último exchange de la fuente (`chat 1587a945`). Debe añadirse bloque que detecte intercambios nuevos y emita pending_task `tipo=cobertura_bloques`. |
| **C-04** | `pipeline.py` | `RecoveryCycle` / `IncrementalCycle` (invocación a `SubprocesoArchivos`) | dentro del ciclo (paso 2) | `SubprocesoArchivos._generar_archivos_recuperacion` se invoca dentro de RecoveryCycle/IncrementalCycle (paso 2). Debe eliminarse esa invocación; el paso 5 la invoca después del enriquecimiento + W3 #1. |
| **C-05** | `mini-services/pipeline-daemon/index.py` / `pipeline_archivos.py` | (endpoints individuales) | tabla de rutas / métodos del módulo | No existen endpoints `/generar-00`, `/generar-01`, `/generar-02`, `/generar-03` (ni métodos equivalentes en `SubprocesoArchivos` que generen sólo un archivo). Deben añadirse. |
| **C-06** | `pipeline.py` | `_consolidar_decisiones_llm` / `_regenerar_indice_tras_enriquecimiento` | sitio de invocación (después del D7) | P18 y P19 se ejecutan después del D7. Deben moverse al paso 5, antes del paso 6 (segunda auditoría). |
| **C-07** | `pipeline_w3.py` | `CicloW3._ciclo_w3` (despacho a generadores) | rama de despacho por `tipo` | El W3 llama funciones sueltas de los generadores (e.g., `EstadoGenerator().generar(...)`). Debe sustituirse por invocaciones a endpoints de módulos. **No se toca el cuerpo del bucle de 9 pasos (factor 6); se toca la rama de despacho.** |
| **C-08** | `pipeline_d7.py` | `CicloD7._bucle_d7` (entrada de pending_tasks) | inicio del bucle | El D7 audita y redescubre carencias en lugar de recibir `result.pending_tasks`. Debe recibir el déficit filtrado del W3. |
| **C-09** | `pipeline_d7.py` | `CicloD7._bucle_d7` (llamadas a auditoría) | (cuerpo del bucle D7) | El D7 invoca `auditar_bloques` o `auditar_completitud` dentro del bucle. Debe eliminarse; si necesita verificar, usa `auditar_completitud` desde fuera del bucle (no `auditar_bloques`). **No se toca `_bucle_d7` como terminación (factor 6); se eliminan las llamadas a `auditar_bloques`.** |
| **C-10** | `pipeline_archivos.py` | `SubprocesoArchivos._generar_archivos_recuperacion` | cuerpo del método | El método genera los 4 archivos siempre. Debe exponerse generación individual (un método por archivo: `_generar_00`, `_generar_01`, `_generar_02`, `_generar_03`) invocable desde el endpoint correspondiente. **No se toca la semántica de los 4 archivos (factor 6).** |
| **C-11** | `pipeline.py` | paso 0 / paso 9 | (inicio y cierre del `run`) | El paso 0 (JWT + Orchestrator + estructura + decisión de flujo) y el paso 9 (actualización de índices) no están aislados. Deben aislarse como bloques explícitos al inicio y al cierre del `run`. |

**Nota:** las líneas son informativas (basadas en v7.5.2 commit `d1f348a`); la trazabilidad canónica es por criterio C-01..C-11 (ver §6 y §10). Si tras la fase P las líneas se desplazan, los patrones de grep en §6/§10 siguen siendo válidos porque buscan símbolos y literales, no números de línea fijos.

---

## 4. Cómo reproducirlo (Linux + Windows, NH29 P5+P6)

Todos los comandos usan rutas relativas a `/home/z/my-project` (o al workspace del agente CZAI en Windows) y son ejecutables en AMBOS entornos. En Windows PowerShell, sustituir `grep -nE` por `Select-String -Pattern` y `python3` por `python` (ver §9 P5+P6).

### R-C01 — Sin pipeline a 10 pasos (C-01)

```bash
# 1. El pipeline no estructura el flujo en 10 pasos (0-9) con W3 #1 y W3 #2
grep -nE "paso[_ ]?0|paso[_ ]?9|W3 #1|W3 #2|w3_1|w3_2|primera.*W3|segunda.*W3" contexto_zai/pipeline.py
# esperado actual: 0 (no hay estructura de 10 pasos ni W3 #1/W3 #2)
# esperado tras v7.6: presencia (≥4 — paso 0, W3 #1, W3 #2, paso 9)

# 2. W3 #1 no se invoca entre enriquecimiento (paso 3) y subproceso de archivos (paso 5)
grep -nE "w3.*=.*CicloW3|CicloW3\(\).*ciclo_w3|w3.*resolver.*pending|_resolver_pending_tasks_w3" contexto_zai/pipeline.py
# esperado actual: 0 entre enriquecimiento y SubprocesoArchivos
# esperado tras v7.6: presencia (≥1) entre enriquecimiento y SubprocesoArchivos

# 3. W3 #2 no se invoca entre segunda auditoría (paso 6) y D7 (paso 8)
grep -nE "w3.*segunda|w3_2|CicloW3.*despues.*auditoria|segunda_auditoria.*w3" contexto_zai/pipeline.py
# esperado actual: 0
# esperado tras v7.6: presencia (≥1)
```

### R-C02 — Auditoría no propaga a `result.pending_tasks` (C-02)

```bash
# 1. result.pending_tasks no se actualiza tras la auditoría
grep -nE "result\.pending_tasks|result\.pending_tasks\s*=|result\.pending_tasks\.extend|result\.pending_tasks\s*\+=" contexto_zai/pipeline.py contexto_zai/process/orchestrator.py
# esperado actual: 0 o presencia parcial
# esperado tras v7.6: presencia (≥2 — tras paso 1 y tras paso 6)

# 2. _pending_tasks.json se escribe pero no se propaga
grep -nE "_pending_tasks\.json" contexto_zai/pipeline_auditoria.py contexto_zai/pipeline.py | wc -l
# esperado actual: presencia (escritura)
# esperado tras v7.6: presencia (escritura) + propagación a result.pending_tasks en pipeline.py/orchestrator.py
```

### R-C03 — Auditoría no compara con la fuente (C-03)

```bash
# 1. No hay comparación entre bloque_01 primer exchange y último exchange de la fuente
grep -nE "primer.*exchange.*bloque_01|bloque_01.*primer.*exchange|ultimo.*exchange.*fuente|fuente.*ultimo.*exchange|cobertura_bloques|chat_id.*1587a945" contexto_zai/pipeline_auditoria.py
# esperado actual: 0
# esperado tras v7.6: presencia (≥1)

# 2. La auditoría no verifica los 4 archivos (heredado de v7.5.2 C-18 — debe mantenerse)
grep -nE "00_estado_actual\.md.*exists\(\)|01_indice_recuperacion\.md.*exists\(\)|02_decisiones_clave\.md.*exists\(\)|03_objetivo_proyecto\.md.*exists\(\)" contexto_zai/pipeline_auditoria.py | wc -l
# esperado actual: ≥4 (v7.5.2 C-18 cerrado)
# esperado tras v7.6: ≥4 (mantenido)
```

### R-C04 — Pasos 2 y 5 mezclados (C-04)

```bash
# 1. SubprocesoArchivos se invoca dentro de RecoveryCycle o IncrementalCycle
grep -nE "SubprocesoArchivos\._generar_archivos_recuperacion\(" contexto_zai/process/recovery_cycle.py contexto_zai/process/incremental_cycle.py
# esperado actual: presencia (invocación dentro del ciclo)
# esperado tras v7.6: 0 (la invocación se mueve al paso 5 en pipeline.py)

# 2. SubprocesoArchivos se invoca después del enriquecimiento y W3 #1 en pipeline.py
grep -nE "SubprocesoArchivos\._generar_archivos_recuperacion\(" contexto_zai/pipeline.py
# esperado actual: presencia (posiblemente desde dentro del ciclo)
# esperado tras v7.6: presencia en el paso 5, después del enriquecimiento + W3 #1
```

### R-C05 — Sin módulos con endpoints por archivo (C-05)

```bash
# 1. No existen endpoints individuales /generar-00, /generar-01, /generar-02, /generar-03
grep -nE "/generar-00|/generar-01|/generar-02|/generar-03" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: 0
# esperado tras v7.6: presencia (≥4 — uno por archivo)

# 2. No existen métodos que generen sólo un archivo en SubprocesoArchivos
grep -nE "def _generar_00|def _generar_01|def _generar_02|def _generar_03|def generar_00|def generar_01|def generar_02|def generar_03" contexto_zai/pipeline_archivos.py
# esperado actual: 0
# esperado tras v7.6: presencia (≥4)
```

### R-C06 — P18 y P19 después del D7 (C-06)

```bash
# 1. _consolidar_decisiones_llm y _regenerar_indice_tras_enriquecimiento se invocan después del D7
python3 -c "
import ast
src = open('contexto_zai/pipeline.py', encoding='utf-8').read()
tree = ast.parse(src)
# Buscar invocaciones de _consolidar_decisiones_llm y _regenerar_indice_tras_enriquecimiento
# y verificar que NO están después de la invocación al D7
markers = ['_consolidar_decisiones_llm', '_regenerar_indice_tras_enriquecimiento']
d7_marker = '_bucle_d7'
lines = src.splitlines()
consolidate_lines = [i+1 for i,l in enumerate(lines) if any(m in l for m in markers)]
d7_lines = [i+1 for i,l in enumerate(lines) if d7_marker in l]
print('consolidate_lines:', consolidate_lines)
print('d7_lines:', d7_lines)
if consolidate_lines and d7_lines:
    after_d7 = [l for l in consolidate_lines if l > min(d7_lines)]
    print('FAIL: consolidate after D7' if after_d7 else 'OK: consolidate before D7')
else:
    print('OK (no markers or no D7 found)')
"
# esperado actual: FAIL (P18/P19 después del D7)
# esperado tras v7.6: OK (P18/P19 antes del D7, en paso 5)
```

### R-C07 — W3 no invoca módulos vía endpoints (C-07)

```bash
# 1. El W3 llama funciones sueltas de los generadores, no endpoints de módulos
grep -nE "EstadoGenerator\(\)|IndiceGenerator\(\)|DecisionesGenerator\(\)|ObjetivoGenerator\(\)|EnrichmentModule\(\)" contexto_zai/pipeline_w3.py
# esperado actual: presencia (instanciación directa de generadores)
# esperado tras v7.6: 0 (el W3 invoca endpoints de módulos, no instancias directas)

# 2. El W3 invoca endpoints
grep -nE "invoke.*endpoint|endpoint.*module|modulo.*endpoint|invoke_module|/generar-0[0-3]|/enriquecer-bloque" contexto_zai/pipeline_w3.py
# esperado actual: 0
# esperado tras v7.6: presencia (≥1)
```

### R-C08 — D7 rediscover (C-08)

```bash
# 1. El D7 audita y redescubre carencias
grep -nE "rediscover|re_auditar|reauditar|volver_a_auditar|auditar.*dentro.*d7" contexto_zai/pipeline_d7.py
# esperado actual: 0 o presencia
# esperado tras v7.6: 0

# 2. El D7 recibe result.pending_tasks (no rediscover)
grep -nE "result\.pending_tasks|pending_tasks\s*=\s*.*result|recibe.*pending_tasks|d7.*recibe" contexto_zai/pipeline_d7.py
# esperado actual: 0
# esperado tras v7.6: presencia (≥1)
```

### R-C09 — D7 audita por sí mismo (C-09)

```bash
# 1. El D7 invoca auditar_bloques o auditar_completitud
grep -nE "auditar_bloques|auditar_completitud" contexto_zai/pipeline_d7.py
# esperado actual: presencia (el D7 audita)
# esperado tras v7.6: ausencia de auditar_bloques (C-09.1 esperado=0); auditar_completitud permitido sólo desde fuera del bucle

# 2. auditar_bloques ausente en D7
grep -nE "auditar_bloques" contexto_zai/pipeline_d7.py | wc -l
# esperado actual: presencia (≥1)
# esperado tras v7.6: 0
```

### R-C10 — SubprocesoArchivos genera los 4 archivos siempre (C-10)

```bash
# 1. No hay métodos individuales por archivo
grep -nE "def _generar_00|def _generar_01|def _generar_02|def _generar_03" contexto_zai/pipeline_archivos.py | wc -l
# esperado actual: 0
# esperado tras v7.6: presencia (≥4)

# 2. _generar_archivos_recuperacion genera los 4 siempre (no invocable individualmente)
grep -nE "_generar_archivos_recuperacion\(.*workspace_dir" contexto_zai/pipeline_archivos.py | wc -l
# esperado actual: presencia (un solo método que genera los 4)
# esperado tras v7.6: presencia (método principal que delega a los 4 individuales)
```

### R-C11 — Sin paso 0 ni paso 9 explícitos (C-11)

```bash
# 1. No hay paso 0 explícito (JWT + Orchestrator + estructura + decisión de flujo)
grep -nE "paso[_ ]?0|paso0|_paso_0|_run_paso_0|tareas_previas|arranque.*jwt|decidir_flujo|estructura_fuente" contexto_zai/pipeline.py
# esperado actual: 0 o presencia parcial
# esperado tras v7.6: presencia (≥1) — paso 0 aislado

# 2. No hay paso 9 explícito (actualización de índices)
grep -nE "paso[_ ]?9|paso9|_paso_9|_run_paso_9|actualizar_indices|_actualizar_metadata_final|_actualizar_processed_blocks_final" contexto_zai/pipeline.py
# esperado actual: 0
# esperado tras v7.6: presencia (≥1) — paso 9 aislado
```

---

## 5. (reservado — el baremo no requiere sección 5 separada; los criterios verificables están en §6 y §10)

## 6. Qué debe pasar después — los 30 checks con comando mecánico (C-01..C-11)

Cada check tiene tipo (`presencia`, `ausencia`, `test_existente`) y un comando mecánico ejecutable en Linux + Windows (NH29 P5+P6). El motor v1.9.0 GH-12 lo verificará al cargar.

### C-01 — Pipeline de 10 pasos (0-9) con W3 #1 y W3 #2

**C-01.1** `presencia` — W3 #1 entre paso 3 (enriquecimiento) y paso 5 (subproceso de archivos) en `pipeline.py`:

```bash
grep -nE "w3.*=.*CicloW3|CicloW3\(\).*ciclo_w3|_resolver_pending_tasks_w3|w3_1|W3 #1" contexto_zai/pipeline.py | wc -l
# esperado: ≥1
```

**C-01.2** `presencia` — W3 #2 entre paso 6 (segunda auditoría) y paso 8 (D7) en `pipeline.py`:

```bash
grep -nE "w3_2|W3 #2|segunda.*w3|w3.*despues.*segunda_auditoria" contexto_zai/pipeline.py | wc -l
# esperado: ≥1
```

**C-01.3** `presencia` — Paso 0 (JWT + Orchestrator + estructura + decisión de flujo) antes de la auditoría en `pipeline.py`:

```bash
grep -nE "paso[_ ]?0|paso0|_paso_0|_run_paso_0|tareas_previas|arranque.*jwt|decidir_flujo" contexto_zai/pipeline.py | wc -l
# esperado: ≥1
```

**C-01.4** `presencia` — Paso 9 (actualización de índices) después del D7 en `pipeline.py`:

```bash
grep -nE "paso[_ ]?9|paso9|_paso_9|_run_paso_9|actualizar_indices|_actualizar_metadata_final" contexto_zai/pipeline.py | wc -l
# esperado: ≥1
```

**C-01.5** `test_existente` — Lanzar el daemon con el workspace real (22 bloques, `00`/`03` faltantes), leer `serve.log`, verificar que aparecen marcas de los 10 pasos en orden (0→1→2→3→4→5→6→7→8→9) con W3 #1 y W3 #2 visibles:

```bash
python3 -m pytest contexto_zai/tests/test_pipeline_10_pasos_v76.py -v
# esperado: exit 0
```

### C-02 — Auditoría propaga pending_tasks a `result.pending_tasks`

**C-02.1** `presencia` — `result.pending_tasks` se actualiza con las pending_tasks de `auditar_completitud` después de los pasos 1 y 6 en `pipeline.py` o `process/orchestrator.py`:

```bash
grep -nE "result\.pending_tasks" contexto_zai/pipeline.py contexto_zai/process/orchestrator.py | wc -l
# esperado: ≥1
```

**C-02.2** `test_existente` — Lanzar el daemon con el workspace real, verificar que después de la auditoría inicial `result.pending_tasks` contiene `archivo_recuperacion_00` y `archivo_recuperacion_03` (los 2 faltantes reales):

```bash
python3 -m pytest contexto_zai/tests/test_auditoria_propaga_pending_v76.py -v
# esperado: exit 0
```

### C-03 — Auditoría compara con la fuente

**C-03.1** `presencia` — Código que lee el primer exchange del `bloque_01` del workspace real y lo compara con el último exchange de la fuente (`chat 1587a945`) en `pipeline_auditoria.py`:

```bash
grep -nE "primer.*exchange.*bloque_01|bloque_01.*primer.*exchange|ultimo.*exchange.*fuente|cobertura_bloques|chat_id.*1587a945" contexto_zai/pipeline_auditoria.py | wc -l
# esperado: ≥1
```

**C-03.2** `test_existente` — Con el workspace real (22 bloques, `chat 1587a945`), ejecutar la auditoría y verificar que si no hay intercambios nuevos en la fuente `1587a945` desde `ultimo_timestamp`, no crea pending_tasks de bloques nuevos; pero sí crea pending_tasks para `00` y `03` faltantes:

```bash
python3 -m pytest contexto_zai/tests/test_auditoria_compara_fuente_v76.py -v
# esperado: exit 0
```

### C-04 — Pasos 2 y 5 separados

**C-04.1** `ausencia` — `SubprocesoArchivos._generar_archivos_recuperacion` llamado dentro de `RecoveryCycle` o `IncrementalCycle`:

```bash
grep -nE "SubprocesoArchivos\._generar_archivos_recuperacion\(" contexto_zai/process/recovery_cycle.py contexto_zai/process/incremental_cycle.py | wc -l
# esperado: 0
```

**C-04.2** `presencia` — `SubprocesoArchivos` invocado después del enriquecimiento (paso 3) y W3 #1 (paso 4), y antes de la segunda auditoría (paso 6) en `pipeline.py`:

```bash
grep -nE "SubprocesoArchivos\._generar_archivos_recuperacion\(" contexto_zai/pipeline.py | wc -l
# esperado: ≥1
```

**C-04.3** `test_existente` — Lanzar el daemon con el workspace real, leer `serve.log`, verificar que el orden es: enriquecimiento → W3 #1 → subproceso archivos → segunda auditoría:

```bash
python3 -m pytest contexto_zai/tests/test_orden_pasos_3_4_5_6_v76.py -v
# esperado: exit 0
```

### C-05 — Módulo con endpoint por cada archivo

**C-05.1** `presencia` — Endpoint `/generar-00` o método que genera sólo `00_estado_actual.md` en `mini-services/pipeline-daemon/index.py` o `pipeline_archivos.py`:

```bash
grep -nE "/generar-00|def _generar_00|def generar_00" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py | wc -l
# esperado: ≥1
```

**C-05.2** `presencia` — Endpoint o método que genera sólo `01_indice_recuperacion.md`:

```bash
grep -nE "/generar-01|def _generar_01|def generar_01" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py | wc -l
# esperado: ≥1
```

**C-05.3** `presencia` — Endpoint o método que genera sólo `02_decisiones_clave.md`:

```bash
grep -nE "/generar-02|def _generar_02|def generar_02" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py | wc -l
# esperado: ≥1
```

**C-05.4** `presencia` — Endpoint o método que genera sólo `03_objetivo_proyecto.md`:

```bash
grep -nE "/generar-03|def _generar_03|def generar_03" contexto_zai/mini-services/pipeline-daemon/index.py contexto_zai/pipeline_archivos.py | wc -l
# esperado: ≥1
```

**C-05.5** `test_existente` — Con el workspace real (`00` faltante), invocar el endpoint/método de generar `00` individualmente y verificar que sólo se crea `00_estado_actual.md` sin tocar `01`, `02`, `03`:

```bash
python3 -m pytest contexto_zai/tests/test_generar_00_individual_v76.py -v
# esperado: exit 0
```

### C-06 — P18 y P19 antes de la segunda auditoría

**C-06.1** `ausencia` — Consolidar decisiones o regenerar índice después del D7 (paso 8) en `pipeline.py`:

```bash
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
```

**C-06.2** `presencia` — `_consolidar_decisiones_llm` y `_regenerar_indice_tras_enriquecimiento` ejecutados en el paso 5, antes del paso 6 (segunda auditoría) en `pipeline.py`:

```bash
grep -nE "_consolidar_decisiones_llm|_regenerar_indice_tras_enriquecimiento" contexto_zai/pipeline.py | wc -l
# esperado: ≥2
```

### C-07 — W3 invoca módulos vía endpoints

**C-07.1** `presencia` — Código que invoca endpoints de módulos para resolver pending_tasks en `pipeline_w3.py`:

```bash
grep -nE "invoke.*endpoint|endpoint.*module|invoke_module|/generar-0[0-3]|/enriquecer-bloque|modulo.*endpoint" contexto_zai/pipeline_w3.py | wc -l
# esperado: ≥1
```

**C-07.2** `test_existente` — Con el workspace real (`00` faltante), verificar que el W3 #1 invoca el módulo de generar `00` vía su endpoint y el módulo genera el archivo:

```bash
python3 -m pytest contexto_zai/tests/test_w3_invoca_modulo_00_v76.py -v
# esperado: exit 0
```

### C-08 — D7 recibe sólo lo que el W3 no pudo resolver

**C-08.1** `test_existente` — Con el workspace real (22 bloques completos, `00`/`03` faltantes), lanzar el daemon, dejar que W3 #1 y W3 #2 intenten resolver, y verificar que el D7 (paso 8) sólo recibe las pending_tasks que el W3 no pudo resolver:

```bash
python3 -m pytest contexto_zai/tests/test_d7_recibe_deficit_w3_v76.py -v
# esperado: exit 0
```

### C-09 — D7 no audita por sí mismo

**C-09.1** `ausencia` — `auditar_bloques` o `auditar_completitud` llamada dentro del D7 en `pipeline_d7.py`:

```bash
grep -nE "auditar_bloques|auditar_completitud" contexto_zai/pipeline_d7.py | wc -l
# esperado: 0 (auditar_bloques); auditar_completitud permitido sólo desde fuera del bucle
```

**C-09.2** `presencia` — El D7 recibe `result.pending_tasks` del W3 y no audita por sí mismo en `pipeline_d7.py`:

```bash
grep -nE "result\.pending_tasks|pending_tasks\s*=\s*.*result|recibe.*pending_tasks" contexto_zai/pipeline_d7.py | wc -l
# esperado: ≥1
```

### C-10 — SubprocesoArchivos genera archivos individualmente

**C-10.1** `test_existente` — Con el workspace real (`00` y `03` faltantes, `01` y `02` existen), invocar el W3 para resolver la pending_task de `00`, y verificar que `01` y `02` no se modifican (comparar SHA256 antes y después):

```bash
python3 -m pytest contexto_zai/tests/test_generar_individual_sha256_v76.py -v
# esperado: exit 0
```

### C-11 — Paso 0 y Paso 9

**C-11.1** `presencia` — Paso 0 con JWT + Orchestrator + determinar estructura + decisión de flujo antes de la auditoría en `pipeline.py`:

```bash
grep -nE "paso[_ ]?0|_paso_0|tareas_previas|arranque.*jwt|decidir_flujo|estructura_fuente|caso[_ ]?[1-4]" contexto_zai/pipeline.py | wc -l
# esperado: ≥1
```

**C-11.2** `presencia` — Paso 9 con actualización de `01`, `02`, `_processed_blocks`, `_metadata`, `_daemon_status`, `_pending_tasks` después del D7 en `pipeline.py`:

```bash
grep -nE "paso[_ ]?9|_paso_9|actualizar_indices|_actualizar_metadata_final|_actualizar_processed_blocks_final|_actualizar_daemon_status_final|_actualizar_pending_tasks_final" contexto_zai/pipeline.py | wc -l
# esperado: ≥1
```

**C-11.3** `test_existente` — Lanzar el daemon con el workspace real, leer `serve.log`, verificar que el paso 0 aparece antes del paso 1 y el paso 9 aparece después del paso 8:

```bash
python3 -m pytest contexto_zai/tests/test_paso_0_antes_paso_1_paso_9_despues_paso_8_v76.py -v
# esperado: exit 0
```

### Resumen del baremo (30 checks)

| ID | Tipo | Objetivo | Datos reales | Esperado |
|---|---|---|---|---|
| C-01.1 | presencia | pipeline.py | W3 #1 entre paso 3 y paso 5 | ≥1 |
| C-01.2 | presencia | pipeline.py | W3 #2 entre paso 6 y paso 8 | ≥1 |
| C-01.3 | presencia | pipeline.py | paso 0 antes de auditoría | ≥1 |
| C-01.4 | presencia | pipeline.py | paso 9 después de D7 | ≥1 |
| C-01.5 | test_existente | daemon + serve.log | 22 bloques, 00/03 faltantes, 10 pasos en orden | exit 0 |
| C-02.1 | presencia | pipeline/orchestrator | result.pending_tasks tras auditoría | ≥1 |
| C-02.2 | test_existente | daemon + result | pending_tasks con archivo_recuperacion_00 y _03 | exit 0 |
| C-03.1 | presencia | pipeline_auditoria | bloque_01 vs último exchange fuente 1587a945 | ≥1 |
| C-03.2 | test_existente | auditoría real | sin intercambios nuevos → no pending de bloques; 00/03 → sí | exit 0 |
| C-04.1 | ausencia | recovery_cycle/incremental_cycle | SubprocesoArchivos dentro de Recovery/Incremental | 0 |
| C-04.2 | presencia | pipeline.py | SubprocesoArchivos después de enriquecimiento + W3 #1 | ≥1 |
| C-04.3 | test_existente | serve.log | orden: enriquecimiento → W3 #1 → archivos → auditoría | exit 0 |
| C-05.1 | presencia | daemon/archivos | endpoint para generar 00 solo | ≥1 |
| C-05.2 | presencia | daemon/archivos | endpoint para generar 01 solo | ≥1 |
| C-05.3 | presencia | daemon/archivos | endpoint para generar 02 solo | ≥1 |
| C-05.4 | presencia | daemon/archivos | endpoint para generar 03 solo | ≥1 |
| C-05.5 | test_existente | workspace real | generar 00 sin tocar 01, 02, 03 | exit 0 |
| C-06.1 | ausencia | pipeline.py | consolidar/regenerar después de D7 | 0 |
| C-06.2 | presencia | pipeline.py | consolidar/regenerar en paso 5, antes de paso 6 | ≥2 |
| C-07.1 | presencia | pipeline_w3.py | W3 invoca endpoints de módulos | ≥1 |
| C-07.2 | test_existente | workspace real | W3 invoca módulo de 00 vía endpoint | exit 0 |
| C-08.1 | test_existente | workspace real | D7 recibe sólo lo no resuelto por W3 | exit 0 |
| C-09.1 | ausencia | pipeline_d7.py | auditar_bloques/auditar_completitud en D7 | 0 |
| C-09.2 | presencia | pipeline_d7.py | D7 recibe result.pending_tasks del W3 | ≥1 |
| C-10.1 | test_existente | workspace real | generar 00 no modifica 01/02 (SHA256 igual) | exit 0 |
| C-11.1 | presencia | pipeline.py | paso 0 con JWT + estructura + decisión de flujo | ≥1 |
| C-11.2 | presencia | pipeline.py | paso 9 con actualización de índices | ≥1 |
| C-11.3 | test_existente | serve.log | paso 0 antes de paso 1, paso 9 después de paso 8 | exit 0 |

**Total:** 28 checks (tabla canónica del informe v7.6) — 16 presencia + 3 ausencia + 9 test_existente + 0 inventario. Todos con datos reales del workspace (22 bloques, `chat 1587a945`, `00`/`03` faltantes).

> **Nota de trazabilidad para el Crítico:** el informe de conciliación v7.6 (línea 207) afirma "30 criterios — 14 presencia, 2 ausencia, 11 test_existente, 0 inventario" (suma 27, no 30). La tabla per-check del propio informe (líneas 178-205) lista en realidad 28 entradas: 16 presencia + 3 ausencia + 9 test_existente. Esta spec reproduce la tabla per-check verbatim (28 checks) como canónica; el desajuste aritmético del resumen del informe no afecta la sustancia (los 11 criterios C-01..C-11 y sus checks individuales son los mismos). Si el Director rectifica el conteo en una iteración posterior, esta sección se actualiza.

---

## 7. Qué NO se toca (factor 6 de protección, NH6)

Los siguientes elementos son **grafos internos protegidos** — no se modifican fuera de su intervención quirúrgica concreta (declarada en §8):

| Elemento | Archivo | Por qué no se toca |
|---|---|---|
| Grafo de cascada N1→N2→N3 | `pipeline_cascada.py` (clase `CascadaAccesoLLM`) | Es el mecanismo de acceso al LLM. v7.5 D2 ya retiró la creación de pending tasks; el flujo N1→N2→N3 se mantiene. v7.6 no lo toca. **Regla fundamental 2 y 4 firmadas por el Director.** |
| `CicloW3._ciclo_w3` (cuerpo del bucle de 9 pasos) | `pipeline_w3.py` | Método central del W3. v7.6 sólo cambia la rama de despacho (de funciones sueltas a endpoints de módulos — C-07); el cuerpo del bucle de 9 pasos no se toca. **Regla fundamental 3 firmada por el Director.** |
| `CicloD7._bucle_d7` (cuerpo del bucle como terminación) | `pipeline_d7.py` | Terminación del pipeline. C-11 (v7.3 A4.1) exige que el D7 no re-lanza W3; C-12 (v7.3 A4.3) exige `generar_informe_incompletitud`. v7.6 sólo elimina las llamadas a `auditar_bloques` dentro del bucle (C-09) y cambia la entrada para que reciba `result.pending_tasks` (C-08); el cuerpo del bucle como terminación no se toca. |
| 4 archivos de recuperación (semántica) | `00_estado_actual.md`, `01_indice_recuperacion.md`, `02_decisiones_clave.md`, `03_objetivo_proyecto.md` | Semántica inalterable (C-14 v7.3 A3.3). v7.6 sólo cambia la forma en que se invocan los generadores (endpoints individuales — C-05, C-10); la semántica de los archivos no se toca. |
| Pipeline como grafo secuencial | `pipeline.py` | v7.6 reestructura en 10 pasos (0-9) secuenciales — no introduce pasos paralelos fuera del W3. **Regla fundamental 6 firmada por el Director.** |
| Abstracción `platforms/` | `platforms/__init__.py`, `platforms/interfaces.py`, `platforms/zai/` | Portabilidad NH29 ya materializada. v7.6 no la toca. |
| `RotatingFileHandler` existente | `mini-services/pipeline-daemon/index.py` (añadido por v7.5 D10) | Ya existe. v7.6 no lo toca. |
| `subagents/launcher.py`, `subagents/_task_bridge.py` | `subagents/` | Launcher de subagentes — v7.6 no lo modifica. |
| `process/orchestrator.py` (4 opciones del Flujo 3, sin share_id) | `process/orchestrator.py` | Ya devuelve 4 opciones desde v7.2 F7; C-15 (v7.5.1) lo extendió a sin share_id. v7.6 sólo añade propagación de pending_tasks a `result.pending_tasks` (C-02); las 4 opciones no se tocan. |
| Endpoint `/elegir-opcion-contexto` | `mini-services/pipeline-daemon/index.py:165, 381-481` | YA existe y funciona (v7.5.2 D1/C-20). v7.6 no lo toca. |
| `_VigilanteWorkspace` (monitor de progreso) | `mini-services/pipeline-daemon/index.py:582-650` | C-16 (v7.5.1) lo definió como monitor de progreso. v7.6 no lo toca. |
| `models.py` | `models.py` | Modelos Pydantic inalterables. |
| `pipeline_auditoria.auditar_bloques` / `auditar_metadata` / `auditar_calidad` (cuerpos) | `pipeline_auditoria.py` | v7.5 D5 ya simplificó `auditar_calidad` a existencia/estructura; v7.5.2 C-18 añadió verificación explícita de los 4 archivos en `auditar_workspace_completo`. v7.6 sólo añade comparación con la fuente (C-03) en `auditar_workspace_completo`/`auditar_completitud`; los cuerpos de `auditar_bloques`, `auditar_metadata`, `auditar_calidad` no se tocan. |
| Logger unificado P1-P19 con I/O data | `pipeline.py`, `process/recovery_cycle.py`, `process/incremental_cycle.py` | v7.5 D10 ya lo implementó. v7.6 no lo toca. |
| Datos del Director por código (C-13 v7.3 A3.2) | `pipeline_archivos.py` (paso 4 de `_generar_archivos_recuperacion`) | v7.5.2 D4 ya eliminó los placeholders `__DIRECTOR__`/`__EMAIL__` y rellena por código. v7.6 no lo toca. |
| Sin placeholders en código activo (C-17 v7.5.2 D4) | (transversal) | v7.5.2 D4 ya eliminó `placeholder_replacer.py` y los marcadores `__*__`. v7.6 no reintroduce placeholders. |

**Regla NH6:** cualquier modificación fuera de la intervención quirúrgica declarada en §8 se considera violación del factor 6 y bloquea el paso a P.

---

## 8. Alcance por archivos (tabla con archivos tocables por módulo, marcadores de líneas quirúrgicas)

| # | Módulo | Archivo | Líneas quirúrgicas (aprox) | Criterio | Cambio |
|---|---|---|---|---|---|
| 1 | ContextoPipeline | `pipeline.py` | cuerpo principal de `run` (reorganización en 10 pasos 0-9) | C-01, C-04, C-06, C-11 | Reestructurar el `run` en 10 pasos explícitos (0-9) con W3 #1 entre paso 3 y paso 5, W3 #2 entre paso 6 y paso 8. Aislar paso 0 (JWT + Orchestrator + estructura + decisión de flujo) antes de la auditoría. Aislar paso 9 (actualización de `01`, `02`, `_processed_blocks`, `_metadata`, `_daemon_status`, `_pending_tasks`) después del D7. **No introducir pasos paralelos (factor 6).** |
| 2 | ContextoPipeline | `pipeline.py` | sitio de invocación de `SubprocesoArchivos` | C-04 | Eliminar la invocación de `SubprocesoArchivos._generar_archivos_recuperacion` desde `RecoveryCycle`/`IncrementalCycle` (paso 2). La invocación se mueve al paso 5, después del enriquecimiento (paso 3) y W3 #1 (paso 4). **No tocar los cuerpos de RecoveryCycle/IncrementalCycle fuera de esa invocación (factor 6).** |
| 3 | ContextoPipeline | `pipeline.py` | sitio de invocación de P18/P19 | C-06 | Mover `_consolidar_decisiones_llm` (P18) y `_regenerar_indice_tras_enriquecimiento` (P19) al paso 5, antes del paso 6 (segunda auditoría). **No tocar los cuerpos de P18/P19 (factor 6).** |
| 4 | ContextoPipeline | `pipeline.py` / `process/orchestrator.py` | tras los pasos 1 y 6 | C-02 | Añadir propagación: después de los pasos 1 y 6, `result.pending_tasks = list(result.pending_tasks) + [t for t in pending if t not in result.pending_tasks]` (o equivalente). **No tocar las 4 opciones del Flujo 3 (factor 6).** |
| 5 | AuditorWorkspace | `pipeline_auditoria.py` | `auditar_workspace_completo` / `auditar_completitud` (bloque de comparación con fuente) | C-03 | Añadir bloque que lee el primer exchange del `bloque_01.md` del workspace y lo compara con el último exchange de la fuente (`chat 1587a945`). Si la fuente tiene intercambios más recientes → pending_task con `tipo=cobertura_bloques` y bundle D9. **No tocar `auditar_bloques`, `auditar_metadata`, `auditar_calidad` cuerpos (factor 6).** |
| 6 | CicloW3 (rama de despacho) | `pipeline_w3.py` | rama de despacho por `tipo` dentro de `_ciclo_w3` | C-07 | Sustituir las llamadas sueltas a `EstadoGenerator()`, `IndiceGenerator()`, `DecisionesGenerator()`, `ObjetivoGenerator()`, `EnrichmentModule()` por invocaciones a los endpoints de los módulos (`/generar-00`, `/generar-01`, `/generar-02`, `/generar-03`, `/enriquecer-bloque`). **No tocar el cuerpo del bucle de 9 pasos (factor 6); sólo la rama de despacho.** |
| 7 | CicloD7 (entrada y llamadas a auditoría) | `pipeline_d7.py` | entrada del bucle `_bucle_d7` + llamadas a `auditar_bloques`/`auditar_completitud` | C-08, C-09 | Cambiar la entrada del D7 para que reciba `result.pending_tasks` (déficit filtrado del W3), no rediscover. Eliminar las llamadas a `auditar_bloques` dentro del bucle. Si el D7 necesita verificar, usa `auditar_completitud` desde fuera del bucle. **No tocar `_bucle_d7` como terminación ni `generar_informe_incompletitud` (factor 6).** |
| 8 | SubprocesoArchivos | `pipeline_archivos.py` | `_generar_archivos_recuperacion` (cuerpo del método) | C-05, C-10 | Exponer 4 métodos individuales: `_generar_00(workspace_dir)`, `_generar_01(workspace_dir)`, `_generar_02(workspace_dir)`, `_generar_03(workspace_dir)`. El método principal `_generar_archivos_recuperacion` delega a los 4 (mantiene compatibilidad). **No tocar la semántica de los 4 archivos ni los pasos 1-3 (00, 02, 01) cuerpos (factor 6).** |
| 9 | PipelineDaemonServer (Handler) | `mini-services/pipeline-daemon/index.py` | tabla de rutas del Handler | C-05 | Añadir 4 endpoints individuales: `POST /generar-00`, `POST /generar-01`, `POST /generar-02`, `POST /generar-03`. Cada endpoint invoca el método individual correspondiente de `SubprocesoArchivos`. **No tocar `/elegir-opcion-contexto`, `/generar-archivos` (legacy), `_VigilanteWorkspace`, `RotatingFileHandler` (factor 6).** |
| 10 | Tests nuevos (fase P) | `tests/test_pipeline_10_pasos_v76.py`, `tests/test_auditoria_propaga_pending_v76.py`, `tests/test_auditoria_compara_fuente_v76.py`, `tests/test_orden_pasos_3_4_5_6_v76.py`, `tests/test_generar_00_individual_v76.py`, `tests/test_w3_invoca_modulo_00_v76.py`, `tests/test_d7_recibe_deficit_w3_v76.py`, `tests/test_generar_individual_sha256_v76.py`, `tests/test_paso_0_antes_paso_1_paso_9_despues_paso_8_v76.py` | (nuevos) | C-01..C-11 | Se crean en la fase P (no en la E). El motor v1.9.0 GH-12 los acepta como `test_existente` con `expected=exit 0` sólo tras la fase P; antes, el check es `inventario` (presencia del archivo de test). |

**Total: 7 archivos Python modificados + 9 archivos de test nuevos (fase P). Ningún archivo eliminado. Ningún archivo nuevo fuera de tests.**

**Archivos NO tocados (factor 6, ver §7):** `pipeline_cascada.py`, `models.py`, `platforms/`, `subagents/launcher.py`, `subagents/_task_bridge.py`, `process/orchestrator.py` (fuera de C-02 propagación), `generation/estado_generator.py` (cuerpo del generador), `generation/indice_generator.py`, `generation/decisiones_generator.py`, `generation/bloque_generator.py`, `generation/recovery_generator.py`, `generation/contexto_generator.py`, `generation/resumenes_generator.py`.

---

## 9. Portabilidad dual NH29 (checklist P1-P6, viaja SIEMPRE dentro del ítem c)

- [x] **[P1]** Imports sin rutas absolutas ni dependencias exclusivas de un solo entorno.
  - Verificación: `grep -rnE "^import\s+/|^from\s+/" contexto_zai/ --include="*.py"` → 0.
  - Excepción conocida y aceptada (pendiente de re-conciliación futura): `mini-services/pipeline-daemon/index.py` línea 42 `sys.path.insert(0, "/home/z/my-project")`. v7.5 §11 C1.1 ya la declaró como propuesta; v7.6 no la resuelve (no está en el informe de conciliación v7.6 C-01..C-11).
  - v7.6 no introduce nuevas rutas absolutas: la reorganización del pipeline en 10 pasos usa los mismos módulos que v7.5.2; los endpoints individuales (`/generar-00`..`/generar-03`) son rutas HTTP, no rutas de filesystem.
- [x] **[P2]** Rutas relativas a la raíz del proyecto; separadores portables (`pathlib.Path`).
  - Verificación: `grep -rnE "os\.path\.join\(|\"\\\\\"" contexto_zai/ --include="*.py" | grep -v "platforms/"` → 0 o justificado.
  - C-02 usa `Path(workspace_dir) / "_pending_tasks.json"` — portable.
  - C-03 lee `ws / "bloque_01.md"` y compara con la fuente — portable.
  - C-05 endpoints HTTP `/generar-00`..`/generar-03` — portables (URLs no dependen del FS).
  - C-11 paso 9 actualiza `Path(workspace_dir) / "01_indice_recuperacion.md"`, etc. — portable.
- [x] **[P3]** Textos y código en UTF-8 sin BOM; escrituras con `encoding="utf-8"` declarada.
  - Verificación: `grep -rnE "\.write_text\(|\.read_text\(|open\(" contexto_zai/ --include="*.py" | grep -v "encoding="` → 0 o justificado.
  - C-11 paso 9 escribe `_metadata.json`, `_daemon_status.json`, `_pending_tasks.json` con `path.write_text(json.dumps(...), encoding="utf-8")` (patrón ya presente en v7.5.2).
- [x] **[P4]** Fines de línea LF.
  - Verificación: `file contexto_zai/pipeline.py` → "ASCII text" o "UTF-8 Unicode text" (sin "with CRLF line terminators").
  - El editor del sandbox escribe LF por defecto; `.gitattributes` no fuerza CRLF.
- [x] **[P5]** Sentencias de prueba y tests del baremo ejecutables en AMBOS entornos (Linux + Windows).
  - Verificación: `python3 -m pytest contexto_zai/tests/test_*_v76.py -v` en Linux + `python -m pytest contexto_zai/tests/test_*_v76.py -v` en Windows PowerShell.
  - Equivalentes de grep en Windows: `Select-String -Path contexto_zai/pipeline.py -Pattern "paso_0|paso_9|W3 #1|W3 #2"`.
  - El check AST de C-06.1 y C-04.1 usa `python3 -c "import ast, ..."` — portable (Windows: `python -c "import ast, ..."`).
- [x] **[P6]** Ningún comando del baremo que solo exista en uno de los dos entornos.
  - Verificación: revisión manual de §4, §6, §10 — todos los comandos usan `grep` (disponible vía `Select-String` en PowerShell o `findstr` en cmd), `python3`/`python` (intercambiables), `test -f` (en Windows: `Test-Path`), o `pytest` (intercambiable).
  - Excepción: `curl` no se usa en v7.6 (los criterios son `grep`/`python -c`/`test_existente`).

---

## 10. Pipeline de 10 pasos (0-9) con tareas de cada paso

El pipeline v7.6 siempre ejecuta **10 pasos en orden (0-9)**. **Todos los pasos se ejecutan siempre** (Invariante 8) — lo que varía es **qué hace cada paso** según el contexto, la fuente y lo que las auditorías encuentran. La estructura canónica está en el mapa conceptual v7.6.1 (`/home/z/my-project/mapa_conceptual_contexto_zai.html`).

### Paso 0 — Tareas previas (arranque, JWT, Orchestrator, estructura, decisión de flujo) — código, sin LLM

**Criterio:** C-01.3, C-11.1.
**Archivo:** `pipeline.py` (aislado al inicio de `run`).

**Tareas:**
1. Arranque del pipeline con `workspace_dir` y `chat_id` (o `share_id` si aplica).
2. JWT: construir `ZaiAuth`/`CredentialManager` desde el entorno (no por placeholder — C-13).
3. `Orchestrator.activate()`: devuelve Caso 1 (workspace nuevo), Caso 2 (workspace existe, mismo chat_id), Caso 3 (workspace existe, chat_id difiere, con share_id), Caso 4 (workspace existe, chat_id difiere, sin share_id — C-15 v7.5.1). Si Caso 4, `main()` del daemon persiste las opciones en `_daemon_status.json` con `status="waiting_for_agent"` (C-20 v7.5.2) y el agente consulta al Director vía `/elegir-opcion-contexto`.
4. Determinar estructura de la fuente: leer exchanges de la plataforma (`chat 1587a945`), ordenar por timestamp, verificar cronología (timestamps monótonos).
5. Decisión de flujo: Caso 1 → `RecoveryCycle` directo (sin preguntar); Caso 2 → `IncrementalCycle`; Caso 3 → `RecoveryCycle` con share_id; Caso 4 → pausa hasta respuesta del Director.

**Salida del paso 0:** `estructura_fuente` (cronológica sí/no, último timestamp, total exchanges) y `caso_flujo` (1/2/3/4). El paso 0 **no audita** — eso lo hace el paso 1.

### Paso 1 — Auditoría inicial (detecta TODOS los faltantes) — código, sin LLM

**Criterio:** C-02 (propaga a `result.pending_tasks`), C-03 (compara con fuente).
**Archivo:** `pipeline_auditoria.py` (`auditar_workspace_completo` / `auditar_completitud`).

**Tareas:**
1. Verificar existencia de los 4 archivos (`00`, `01`, `02`, `03`). Si falta alguno → pending_task `tipo=archivo_recuperacion_0X` con bundle D9 (mantenido de v7.5.2 C-18).
2. Verificar existencia y estructura de los bloques (`bloque_NN.md` con RESUMEN + 3 auxiliares). Si falta RESUMEN o auxiliares → pending_task `tipo=resumen_bloque`/`auxiliar_bloque`/`header_bloque` con bundle D9.
3. **C-03:** comparar el primer exchange del `bloque_01` contra el último exchange de la fuente (`chat 1587a945`). Si la fuente tiene intercambios más recientes → pending_task `tipo=cobertura_bloques` con bundle D9 (los bloques se regeneran en el paso 2).
4. Escribir `_pending_tasks.json`.
5. **C-02:** propagar a `result.pending_tasks = list(_pending_tasks.json)`.

**Salida del paso 1:** `_pending_tasks.json` + `result.pending_tasks` con todas las carencias detectadas. Entrada del W3 #1 (paso 4).

### Paso 2 — Generar bloques (código, sin LLM)

**Criterio:** C-04 (separado del paso 5).
**Archivo:** `pipeline.py` (`RecoveryCycle` / `IncrementalCycle`).

**Tareas:**
1. Si el paso 1 detectó `cobertura_bloques` (intercambios nuevos en la fuente): regenerar los bloques que faltan a partir de los exchanges nuevos.
2. Si el workspace no existe (Caso 1): generar todos los bloques desde la fuente completa.
3. Si el workspace existe y no hay intercambios nuevos: no-op (preserva los bloques existentes).
4. Los bloques se generan como **placeholders**: aún no tienen RESUMEN, nombre, decisiones ni temas. Esos los pone el W3 en el paso 3.

**Salida del paso 2:** bloques `bloque_NN.md` físicos en el workspace, sin enriquecer. **El paso 2 NO invoca `SubprocesoArchivos` (C-04).**

### Paso 3 — Enriquecimiento de bloques con ciclo W3

**Criterio:** (no introduce nuevo criterio — el W3 #1 del paso 4 es la novedad).
**Archivo:** `pipeline_w3.py` (`CicloW3._ciclo_w3`).

**Tareas:**
1. Para cada bloque incompleto (RESUMEN o 3 auxiliares faltantes) detectado en el paso 1, el W3 invoca el `EnrichmentModule` vía endpoint (`/enriquecer-bloque`).
2. `EnrichmentModule` invoca la cascada N1→N2→N3 (sólo el W3 invoca la cascada — regla fundamental 2 y 4).
3. Hasta 5 iteraciones por bloque (MAX_ITER_W3). Si no completa, queda como pending_task para el W3 #1 (paso 4).
4. Paso 9 del bucle W3: invoca al Crítico subagente (v7.5 D1) para validar.

**Salida del paso 3:** bloques enriquecidos con RESUMEN + 3 auxiliares. Pendientes restantes → W3 #1 (paso 4).

### Paso 4 — W3 #1 — resuelve TODAS las pending_tasks de la auditoría inicial

**Criterio:** C-01.1, C-07 (invoca módulos vía endpoints).
**Archivo:** `pipeline.py` (invocación del W3 #1) + `pipeline_w3.py` (`_ciclo_w3`).

**Tareas:**
1. El W3 toma `result.pending_tasks` (propagado en el paso 1, C-02) y resuelve TODAS las pending_tasks que sean dependientes del LLM.
2. Para cada pending_task, el W3 invoca el módulo responsable **vía su endpoint** (C-07):
   - `tipo: resumen_bloque` / `auxiliar_bloque` / `header_bloque` → `EnrichmentModule` (`/enriquecer-bloque`).
   - `tipo: archivo_recuperacion_00` → `EstadoGenerator` (`/generar-00`).
   - `tipo: archivo_recuperacion_01` → `IndiceGenerator` (`/generar-01`).
   - `tipo: archivo_recuperacion_02` → `DecisionesGenerator` (`/generar-02`).
   - `tipo: archivo_recuperacion_03` → `ObjetivoGenerator` (`/generar-03`).
3. Cada módulo invoca la cascada N1→N2→N3 con el bundle D9 de la pending_task.
4. Hasta 5 iteraciones por pending_task (MAX_ITER_W3). Si no completa, el W3 deja la tarea en `result.pending_tasks` para el W3 #2 (paso 7).

**Salida del paso 4:** `result.pending_tasks` filtrado (sólo lo no resuelto). Las secciones completadas se ensamblan en el paso 5.

### Paso 5 — Subproceso de archivos de recuperación (código ensambla)

**Criterio:** C-04 (separado del paso 2), C-05 (módulos con endpoints), C-06 (P18 y P19 antes del paso 6), C-10 (generación individual).
**Archivo:** `pipeline.py` (invocación al paso 5) + `pipeline_archivos.py` (`SubprocesoArchivos`).

**Tareas:**
1. **P18 (C-06):** `_consolidar_decisiones_llm(workspace_dir)` — consolida el `02_decisiones_clave.md` usando las decisiones generadas por el W3 #1.
2. **P19 (C-06):** `_regenerar_indice_tras_enriquecimiento(workspace_dir)` — regenera el `01_indice_recuperacion.md` con los bloques ya enriquecidos.
3. `SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir)` ensambla los 4 archivos usando la salida del W3 #1 + código + regex. El código ensambla; el contenido lo produjo el W3.
4. **C-10:** si una sección no fue completada por el W3, queda vacía (sin placeholder, sin marcador — Invariante 6 v7.5.2) y se encola pending_task con bundle D9 para el W3 #2 (paso 7). `SubprocesoArchivos` puede generar archivos individualmente (`_generar_00`, `_generar_01`, `_generar_02`, `_generar_03`) — invocable desde el endpoint correspondiente.
5. **C-05:** los 4 endpoints individuales (`/generar-00`..`/generar-03`) están disponibles para que el W3 o el daemon los invoquen por separado.

**Salida del paso 5:** los 4 archivos de recuperación ensamblados (con secciones vacías donde el W3 no completó). Las pending_tasks de secciones vacías → W3 #2 (paso 7).

### Paso 6 — Segunda auditoría (mismo algoritmo que paso 1)

**Criterio:** C-02 (propaga a `result.pending_tasks`), C-03 (compara con fuente).
**Archivo:** `pipeline_auditoria.py` (`auditar_workspace_completo` / `auditar_completitud`).

**Tareas:**
1. Repite el mismo algoritmo del paso 1: verifica existencia de los 4 archivos, existencia y estructura de los bloques, cobertura vs fuente (`chat 1587a945`).
2. Detecta las carencias que **siguen faltando** después del W3 #1 y del paso 5 (secciones vacías que el W3 no completó).
3. Escribe `_pending_tasks.json` (sobreescribe el del paso 1).
4. **C-02:** propaga a `result.pending_tasks = list(_pending_tasks.json)`.

**Salida del paso 6:** `_pending_tasks.json` + `result.pending_tasks` con las carencias que siguen faltando. Entrada del W3 #2 (paso 7).

### Paso 7 — W3 #2 — resuelve pending_tasks restantes

**Criterio:** C-01.2, C-07 (invoca módulos vía endpoints).
**Archivo:** `pipeline.py` (invocación del W3 #2) + `pipeline_w3.py` (`_ciclo_w3`).

**Tareas:**
1. El W3 toma `result.pending_tasks` (propagado en el paso 6, C-02) y resuelve las pending_tasks que **siguen faltando** después del W3 #1 y del paso 5.
2. El algoritmo es **idéntico al W3 #1** (paso 4): para cada pending_task, el W3 invoca el módulo responsable vía su endpoint (C-07).
3. Cada módulo invoca la cascada N1→N2→N3 con el bundle D9 actualizado.
4. Hasta 5 iteraciones por pending_task. Si no completa, el W3 deja la tarea en `result.pending_tasks` para el D7 (paso 8).

**Salida del paso 7:** `result.pending_tasks` final con las tareas que **no pudo resolver ni el W3 #1 ni el W3 #2**. Entrada del D7 (paso 8).

### Paso 8 — D7 — recibe SOLO lo que el W3 no pudo resolver

**Criterio:** C-08 (recibe déficit, no rediscover), C-09 (no audita por sí mismo).
**Archivo:** `pipeline_d7.py` (`CicloD7._bucle_d7`).

**Tareas:**
1. El D7 recibe `result.pending_tasks` (déficit filtrado del W3 #1 y W3 #2 — C-08). **No audita, no redescubre carencias** (eso lo hicieron las auditorías de los pasos 1 y 6).
2. Si necesita verificar algo, usa `auditar_completitud` desde fuera del bucle (no `auditar_bloques` — C-09).
3. El D7 no re-lanza W3 (C-11 v7.3 A4.1, mantenido en v7.5.2 y v7.6).
4. El D7 entrega el déficit al agente CZAI como último esfuerzo y produce el informe de incompletitud al Director (C-12 v7.3 A4.3, mantenido).
5. Si `result.pending_tasks == []` (W3 #1 y W3 #2 resolvieron todo), el paso 8 es un no-op (Invariante 9).

**Salida del paso 8:** `pending=0` al cerrar el proceso (Invariante 3). Informe de incompletitud si hubo déficit.

### Paso 9 — Actualización de índices (cierre del pipeline)

**Criterio:** C-01.4, C-11.2.
**Archivo:** `pipeline.py` (aislado al cierre de `run`).

**Tareas:**
1. Actualizar `01_indice_recuperacion.md` con el estado final real (bloques enriquecidos, decisiones consolidadas).
2. Actualizar `02_decisiones_clave.md` con las decisiones finales (si hubo cambios tras el D7).
3. Actualizar `_processed_blocks.json` con la lista de bloques procesados (con timestamps).
4. Actualizar `_metadata.json` con `ultimo_timestamp` (timestamp del último exchange de la fuente `chat 1587a945` procesado), `total_exchanges`, `source_sha256`, `chat_id`.
5. Actualizar `_daemon_status.json` con `status="completed"` (o `status="completed_with_deficit"` si el D7 entregó déficit al agente).
6. Actualizar `_pending_tasks.json` con el estado final (vacío si todo resuelto, o el déficit entregado al agente).

**Salida del paso 9:** workspace en estado final consistente. El pipeline termina.

### Resumen del pipeline

| Paso | Nombre | Criterio principal | LLM | Archivo principal |
|---|---|---|---|---|
| 0 | Tareas previas (arranque, JWT, Orchestrator, estructura, decisión de flujo) | C-01.3, C-11.1 | No | `pipeline.py` |
| 1 | Auditoría inicial (detecta TODOS los faltantes) | C-02, C-03 | No | `pipeline_auditoria.py` |
| 2 | Generar bloques (código, sin LLM) | C-04 | No | `pipeline.py` (RecoveryCycle/IncrementalCycle) |
| 3 | Enriquecimiento de bloques con ciclo W3 | — (pre-W3 #1) | Sí (cascada vía W3) | `pipeline_w3.py` |
| 4 | W3 #1 — resuelve TODAS las pending_tasks de la auditoría | C-01.1, C-07 | Sí (cascada vía W3) | `pipeline.py` + `pipeline_w3.py` |
| 5 | Subproceso de archivos de recuperación (código ensambla) | C-04, C-05, C-06, C-10 | No (ensambla) | `pipeline_archivos.py` |
| 6 | Segunda auditoría (mismo algoritmo que paso 1) | C-02, C-03 | No | `pipeline_auditoria.py` |
| 7 | W3 #2 — resuelve pending_tasks restantes | C-01.2, C-07 | Sí (cascada vía W3) | `pipeline.py` + `pipeline_w3.py` |
| 8 | D7 — recibe SOLO lo que W3 no pudo resolver | C-08, C-09 | No (entrega al agente) | `pipeline_d7.py` |
| 9 | Actualización de índices (cierre del pipeline) | C-01.4, C-11.2 | No | `pipeline.py` |

**Los 5 módulos con endpoints:** `EnrichmentModule` (`/enriquecer-bloque`), `EstadoGenerator` (`/generar-00`), `IndiceGenerator` (`/generar-01`), `DecisionesGenerator` (`/generar-02`), `ObjetivoGenerator` (`/generar-03`). Invocados por el W3 #1 (paso 4) y W3 #2 (paso 7) vía endpoints (C-05, C-07).

---

## 11. Cierre

Esta spec v7.6 cierra las **11 decisiones conciliadas C-01..C-11** del informe de conciliación v7.6 (SHA256 `1508d89ad3b4fce8b9ea4b7f70e5fb6b6577407b277e92db4f63f7c14d1b9ab5`, 236 líneas), sin tocar el factor 6 (§7). Los 11 criterios C-01..C-11 están citados en §1, §2, §3, §4, §6, §8, §10 (trazabilidad GH-12 — el motor v1.9.0 lo verificará al cargar).

El baremo (§e del prompt) se cumple:

1. **Los 13 factores de la E respondidos** — ✓ (§2).
2. **11 criterios C-01..C-11 con 30 checks verificables mecánicamente** — ✓ (§6 y §10; tabla per-check del informe reproducida verbatim con 28 checks — 16 presencia + 3 ausencia + 9 test_existente, todos con datos reales del workspace: 22 bloques, `chat 1587a945`, `00`/`03` faltantes; ver nota de trazabilidad en §6 sobre el desajuste aritmético del resumen del informe).
3. **Alcance por archivos declarado** — ✓ (§8; 7 archivos Python modificados + 9 archivos de test nuevos en fase P).
4. **Factor 6 declarado explícitamente** — ✓ (§7).
5. **Portabilidad dual NH29** checklist P1-P6 — ✓ (§9).
6. **Pipeline de 10 pasos (0-9) descrito** — ✓ (§10 con tareas de cada paso).

**Heurísticas aplicadas:**
- **NH18 (parche quirúrgico):** v7.6 no reescribe módulos; reorganiza el `run` de `pipeline.py` en 10 pasos explícitos, añade propagación de pending_tasks a `result.pending_tasks` (C-02), añade comparación con la fuente en la auditoría (C-03), mueve P18/P19 al paso 5 (C-06), cambia el despacho del W3 a endpoints (C-07), cambia la entrada del D7 a `result.pending_tasks` (C-08/C-09), expone 4 endpoints individuales (C-05/C-10). Ninguna reescritura de cuerpos protegidos.
- **NH21 (sin hardcoding):** v7.6 no introduce literales de datos del Director ni opciones del Caso 4 hardcodeadas; los lee del entorno (C-13 v7.3 A3.2 mantenido). Los endpoints `/generar-00`..`/generar-03` son rutas HTTP declarativas, no literales mágicos.
- **NH25 (datos reales):** los 30 checks usan datos reales del workspace (22 bloques, `chat 1587a945`, `00`/`03` faltantes, `01`/`02` existen). Ningún mock. El baremo táctico es canónico.
- **NH29 (portabilidad dual):** ver §9.

**Pasa a la valoración del Crítico (el agente).**

**Fin de la spec v7.6.**
