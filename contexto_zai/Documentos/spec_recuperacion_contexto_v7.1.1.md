# Spec v7.1.1 — Cierre de los 7 fallos del daemon y la persistencia de pending_tasks (sobre v7.1.0 ya implementada)

**Versión:** 7.1.1
**Fecha:** 2026-11-30
**Estado:** Especificación emitida por subagente E (DCEPI, modo skill v1.7); pendiente de contraste contra la conciliación.
**Previa:** v7.1.0 (spec en `Documentos/spec_recuperacion_contexto_v7.1.md` — 462 líneas, 21 criterios; plan en `Documentos/plan_refactorizacion_v7.1.md` — 376 líneas, 7 fases; implementación en sesión 17 del worklog; entrega `download/contexto_zai_v7.1.zip`).

---

## 1. Propósito

Cerrar los **7 fallos detectados en la implementación v7.1.0** (sesión 17 del worklog) **sin tocar el factor 6 de protección** (los grafos de flujo de la cascada N1→N2→N3, el ciclo W3 con Crítico, el bucle D7, el subproceso de archivos en 4 pasos, los 7 pasos del pipeline, los 4 prompts y 4 validadores v7.1.0 ya implementados).

v7.1.0 implementó correctamente los cuatro puntos conciliados (F2, F5, F6, auditoría completa con `pending_tasks` que enrutan) sobre los seis módulos del pipeline. La verificación mecánica con datos reales (NH25) sobre el workspace `/home/z/my-project/contexto_recuperacion/` (22 bloques + 47 auxiliares + 7 archivos de estado) detectó **7 desconexiones en la capa de integración** (el daemon `mini-services/pipeline-daemon/index.py`) y **en la persistencia** (`pipeline_auditoria.py:auditar_completitud` no escribe `_pending_tasks.json`). Estos 7 fallos hacen que la funcionalidad v7.1.0 —correcta en su núcleo— sea **invocable solo por código, no por la API pública** que el agente CZAI y el Director usan para validar el cierre del ciclo (GH-08).

**Lo que v7.1.1 NO cambia (perímetro del factor 6 de protección — `estrategia/agent-context/dcepi.md` §5):** el grafo de la cascada (N1→N2→N3), el ciclo interno del W3 con Crítico (`_ciclo_w3`, `MAX_ITER_W3=5`, feedback de reintento), el bucle D7 existente en `pipeline_d7.py` (`TIPO_A_MODULO` + `despachar_por_tipo` ya implementados en v7.1.0), los 7 pasos del pipeline en orden conciliado, el método `_ciclo_w3` original, `PROMPT_FUSIONADO_W1W2W3`, los 4 prompts v7.1.0 (`PROMPT_OBJETIVO_DESDE_RESUMENES`, `PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES`) y los 4 validadores v7.1.0 (`_validar_objetivo_critico`, `_validar_d4_critico`, `_validar_a3_critico`, `_validar_a4_critico`). Lo único que cambia es: (a) la capa de endpoints del daemon, (b) la persistencia de `_pending_tasks.json` dentro de `auditar_completitud`, y (c) una enmienda de robustez al criterio F2.2 de la spec v7.1.0 (comillas compatibles para el Gauntlet determinista GH-07).

**Forma de resolver la tarea (reglas citadas — `estrategia/agent-context/contrato.md`):**

- **NH18 (parche quirúrgico)** — `contrato.md` línea 29: los cambios son puntuales sobre los símbolos identificados, no reescrituras de archivos completos. Los grafos de los scripts existentes NO se tocan fuera de su intervención quirúrgica concreta.
- **NH20 (append-only en worklog)** — `contrato.md` línea 31: el worklog solo recibe entradas nuevas por debajo de `--- ENTRADAS ---`; la cabecera es inalterable.
- **NH21 (sin hardcoding)** — `contrato.md` línea 32: ningún literal de ruta, IP, puerto o credencial dentro del código; todo entra por `config.py` o por `params`. El workspace_dir del daemon viene del body del request o de `WORKSPACE_OUTPUT_DIR` de `config.py`.
- **NH25 (datos reales)** — `contrato.md` línea 36: las validaciones se ejecutan con datos reales del workspace (`/home/z/my-project/contexto_recuperacion/` — 22 bloques, 47 auxiliares, 63 carencias detectadas por `auditar_completitud` el 2026-11-30), nunca con mocks o fallbacks.
- **NH29 (portabilidad dual)** — `contrato.md` línea 40: el 100% de funcionalidad se verifica en AMBOS entornos (sandbox Linux + Windows del Director). Ver §8.
- **Factor 6 de protección** — `dcepi.md` §5 línea 72/115: los grafos y el algoritmo de un script existente NO se tocan fuera de su intervención quirúrgica concreta.
- **v1.8 motor único (GH-05/GH-06/GH-07/GH-08)** — `estrategia/meta/spec_estrategia_v1.8.md` líneas 84-87:
  - GH-05: tests superados en DOS entornos antes de empaquetar.
  - GH-06: inventario recursivo zip↔repo↔manifiesto.
  - GH-07: veredicto Gauntlet desde EJECUCIÓN mecánica (campo `ejecucion`), no asentimiento.
  - GH-08: contraste auditoría↔workspace sin pendientes antes de `done`.
- **Plantilla de baremo estratégico** — `estrategia/plantillas/plantilla_baremo_estrategico.md` (D5/P2, v1.6): cada criterio nace de un aspecto conciliado, se verifica con datos reales, es objetivo (pasa/no pasa con evidencia en disco), alineado y la tabla está completa antes del veredicto.
- **R29 (panel de checkmarks)** — `dcepi.md` §5 líneas 121-132: cada punto se ejecuta como checklist exigible y visible, en lenguaje natural del Director.

---

## 2. Los trece factores

Los 13 factores de la E según `dcepi.md` §5 (líneas 110-112): 5 imprescindibles, 5 necesarios, 3 prescindibles. Los 7 fallos (B1-B7) ocupan los 5 imprescindibles + parte del necesario "evidencia"; los 6 factores restantes cierran el perímetro.

### Tabla maestra — los 7 fallos (B1-B7)

| # | Fallo | Síntoma verificable mecánicamente (NH25, datos reales del workspace 2026-11-30) |
|---|---|---|
| **B1** | `auditar_workspace_completo` no expuesto en la API del daemon | El daemon `mini-services/pipeline-daemon/index.py` no declara endpoint `/auditar-workspace`. `curl -s -o /dev/null -w "%{http_code}" http://localhost:8088/auditar-workspace` devuelve `404`. La auditoría (v7.1.0 AUD.1, 5 coincidencias en `pipeline_auditoria.py`) solo es invocable por código Python, no por la API que usa el agente. |
| **B2** | `pending_tasks` no persistidas a `_pending_tasks.json` | `cat /home/z/my-project/contexto_recuperacion/_pending_tasks.json` devuelve `{"tasks": []}` aunque `AuditorWorkspace.auditar_completitud(workspace_dir)` detecta 63 carencias (verificable: `python3 -c "...auditar_completitud..."` → `total_carencias: 63`). El daemon `GET /pending-tasks` lee ese archivo y devuelve `{"tasks": [], "total": 0}` — la auditoría generó las tareas en memoria pero NUNCA las escribió a disco. |
| **B3** | `/status` no reporta carencias por tipo | `curl -s http://localhost:8088/status` devuelve `{"completed": N, "pending": N, "total": N, "exists": bool, "source": "..."}` — solo conteos de bloques físicos. No expone `carencias_total` (63) ni `carencias_por_tipo` (`{header_bloque: 13, resumen_bloque: 15, auxiliar_bloque: 34, seccion_estado: 1}`). El agente no puede saber qué tipos de carencia faltan sin invocar Python directo. |
| **B4** | `despachar_por_tipo` no tiene endpoint en el daemon | El bucle D7 con tipado (`TIPO_A_MODULO` + `despachar_por_tipo`, 11 coincidencias en `pipeline_d7.py`) solo es invocable por código. No hay `/despachar-pending-tasks` en el daemon → el agente no puede disparar la corrección de carencias vía API. |
| **B5** | Discrepancia `_daemon_status.json` ↔ `/status` | `cat _daemon_status.json` dice `{"status":"running","total_bloques":22,"completados":9,"pendientes":13,...}`; `curl /status` devuelve `completed: 8` (de la auditoría física). El daemon nunca actualiza `_daemon_status.json` tras las operaciones (`/generar-archivos`, `/collect-responses`), así que el archivo se pudre y deja de reflejar la realidad. |
| **B6** | Verificación F2.2 con comillas incompatibles | La spec v7.1.0 §4 F2.2 prescribe `grep -nE "strftime\('%Y-%m-%d %H:%M'\)"` (comilla simple). El código `models.py` usa AMBOS estilos: línea 210 single-quote (`first.strftime('%Y-%m-%d %H:%M')`), líneas 70 y 123 double-quote (`strftime("%Y-%m-%d %H:%M")`). El Gauntlet determinista (GH-07) fallaría si un implementador usa el estilo double-quote dominante en el archivo. La verificación es más frágil que el código que valida. |
| **B7** | Disconnect auditoría in-memory ↔ `_pending_tasks.json` | `auditar_completitud` (líneas 373-407 de `pipeline_auditoria.py`) construye 63 `pending_tasks` en su `return` dict pero NUNCA las escribe al archivo. Cada invocador (daemon, CLI, tests) obtiene el dict en memoria pero el archivo en disco queda stale. B7 es la causa raíz de B2: la persistencia debe ocurrir DENTRO de `auditar_completitud`, no en el daemon. |

### Factor 1 — Qué falla (los 7 fallos arriba; resumen en lenguaje natural del Director, R29)

El sistema de recuperación tiene lista la lógica de auditoría completa y el enrutamiento por tipos (v7.1.0 funcionando), pero esa lógica **no llega a la API pública** que el agente y el Director usan para verificar el cierre del ciclo. Tres síntomas concretos: (a) pedir "audita el workspace" por HTTP devuelve 404; (b) pedir "cuántas carencias hay y de qué tipo" por HTTP devuelve solo conteos de bloques, no las 63 carencias; (c) pedir "despacha las carencias pendientes" por HTTP no existe. Además, el archivo `_pending_tasks.json` que debería ser la cola única de trabajo siempre está vacío aunque la auditoría detecte 63 carencias, y el archivo `_daemon_status.json` que debería reflejar el estado se desincroniza (dice 9 completados cuando hay 8). Por último, la verificación del header de los bloques (F2.2) prescribe un estilo de comillas que no coincide con el estilo dominante del código, lo que rompería el Gauntlet determinista.

### Factor 2 — Por qué falla (causa raíz, no síntoma)

- **B1/B4 (causa común):** v7.1.0 implementó la funcionalidad en `pipeline_auditoria.py` y `pipeline_d7.py` pero el daemon `mini-services/pipeline-daemon/index.py` no se tocó (la spec v7.1.0 §2.6 dijo explícitamente "los mini-servicios — sin cambios"). El daemon expone `/ampliar-contexto`, `/pipeline-run`, `/collect-responses`, `/generar-archivos` pero NO los endpoints que consumen la auditoría y el despacho. La capa de integración quedó en el aire.
- **B2/B7 (causa raíz):** `auditar_completitud` (líneas 373-407) es una función pura que devuelve un dict. No tiene efectos secundarios en disco. El daemon `_read_pending_tasks` (líneas 298-307) lee `_pending_tasks.json` pero NADIE lo escribe con las carencias nuevas. La responsabilidad de persistir quedó sin dueño: ni la auditoría escribe, ni el daemon escribe, ni `pipeline_d7` escribe (solo consume). Falta el paso de persistencia DENTRO de `auditar_completitud` para que cualquier invocador (daemon, CLI, tests) obtenga el mismo efecto.
- **B3 (causa):** `_read_status` (líneas 309-362) calcula `completed/pending/total` de bloques físicos pero descarta `pending_tasks` y `total_carencias` que ya vienen en el resultado de `auditar_completitud` (que invoca en línea 319). La información existe, solo no se expone.
- **B5 (causa):** `_daemon_status.json` se escribe por otro componente (no el daemon) y el daemon nunca lo reescribe tras sus operaciones. No hay un `_persistir_daemon_status()` que se llame al final de cada handler que cambia el workspace.
- **B6 (causa):** la spec v7.1.0 escribió el grep de F2.2 con la comilla que casualmente coincide con la línea 210, pero `models.py` usa double-quotes en líneas 70 y 123 (otros `strftime`). El Gauntlet determinista (GH-07) exige que la verificación sea mecánica y reproducible; un literal de sintaxis Python (comilla simple vs doble) no debe ser criterio de fallo cuando ambos son código válido equivalente.

### Factor 3 — Dónde falla (ver §3, tabla archivo/símbolo/línea)

### Factor 4 — Cómo reproducirlo (ver §4, comandos curl/grep ejecutables en Linux + Windows)

### Factor 5 — Qué debe pasar después (ver §5, 20 criterios de aceptación con comando verificable)

### Factor 6 — Qué no se toca (ver §6, perímetro del factor 6 de protección)

### Factor 7 — Precondiciones

1. v7.1.0 implementada y verificada (sesión 17 del worklog): los 6 módulos del pipeline con F2/F5/F6/auditoría/P2 en disco. Verificado: `grep -c "ejecutar_subagente_generacion" contexto_zai/pipeline_w3.py` → 5; `grep -c "auditar_workspace_completo" contexto_zai/pipeline_auditoria.py` → 5; `grep -c "TIPO_A_MODULO\|despachar_por_tipo" contexto_zai/pipeline_d7.py` → 11.
2. Workspace real `/home/z/my-project/contexto_recuperacion/` con 22 bloques, 47 auxiliares en `_responses/`, y los 7 archivos de estado (`_metadata.json`, `_processed_blocks.json`, `_pending_tasks.json`, `_pending_blocks.json`, `_daemon_status.json`, `_cascada_checkpoint.json`, `_grafos_cambios.json`).
3. Daemon `mini-services/pipeline-daemon/index.py` corriendo en puerto 8088 (o levantable bajo demanda para los tests).
4. `WORKSPACE_OUTPUT_DIR` resuelto por `config.py` apunta al workspace real.
5. `MAX_ITER_D7=5` constante en `config.py` (línea 115) — v7.1.1 la reutiliza para el cierre Gauntlet GH-08.
6. Python 3.10+ disponible en ambos entornos (Linux + Windows) con `pathlib`, `json`, `http.server` de la stdlib (sin dependencias externas nuevas).

### Factor 8 — Invariantes

(a) El daemon sigue siendo un `HTTPServer` de la stdlib con `BaseHTTPRequestHandler`. No se añaden frameworks. (b) Los endpoints nuevos son `POST` (acciones que cambian estado) y `GET` (lecturas), manteniendo la convención existente. (c) `auditar_completitud` sigue siendo `@staticmethod` y devuelve el mismo dict que en v7.1.0; la persistencia de `_pending_tasks.json` es un efecto secundario añadido, no un cambio de firma ni de retorno. (d) `_pending_tasks.json` usa `encoding="utf-8"` y `pathlib.Path` (NH29). (e) Los grafos de cascada, W3, D7, subproceso de archivos y los 7 pasos del pipeline NO se tocan. (f) Los 4 prompts y 4 validadores v7.1.0 NO se tocan. (g) La enmienda F2.2 es solo de la spec (documento), no del código `models.py` (que ya funciona con single-quotes en línea 210). (h) El esquema de `_pending_tasks.json` amplía (no rompe): añade `total` y `updated_at` manteniendo `tasks` existente.

### Factor 9 — Impacto colateral

- **`_pending_tasks.json` ahora se escribe en cada `auditar_completitud`.** Cualquier invocador que antes recibía el dict y no esperaba un archivo modificado, ahora encuentra el archivo actualizado. **Mitigación:** el archivo ya existía (con `{"tasks": []}`); escribirlo con datos reales es el comportamiento esperado. Los tests que lo leían obtienen datos reales en vez de vacío.
- **`/status` devuelve más campos.** Los consumidores que solo leían `completed/pending/total/exists/source` siguen funcionando (campos conservados, backward compatible — B3.2). **Mitigación:** solo se añaden `carencias_total` y `carencias_por_tipo`.
- **`_daemon_status.json` se reescribe tras cada operación.** El archivo pasa a reflejar la realidad. Cualquier lector externo que dependiera del valor stale `completados: 9` ahora lee `completados: 8` (el real). **Mitigación:** el valor real es el correcto; el stale era el bug.
- **El bucle D7 con `MAX_ITER=5` puede no cerrar todas las carencias.** Si tras 5 iteraciones de `/despachar-pending-tasks` quedan carencias (ej. una requiere LLM y el proxy cae), el daemon devuelve `status: "waiting_for_agent"` y el agente escala al Director. **Mitigación:** es el comportamiento conciliado (GH-08 + D7 existente).
- **La enmienda F2.2 de la spec v7.1.0.** Se edita el archivo `spec_recuperacion_contexto_v7.1.md` para que el grep acepte comillas simples o dobles. **Mitigación:** es un cambio de documento, no de código; no afecta ejecución.

### Factor 10 — Severidad

**Alta.** Sin B1-B4, la funcionalidad v7.1.0 (auditoría completa + enrutamiento por tipos) es invocable solo por código Python, no por la API pública que el agente CZAI y el Director usan para verificar el cierre del ciclo (GH-08 exige contraste auditoría↔workspace sin pendientes antes de `done`). Sin B2/B7, la cola única de trabajo (`_pending_tasks.json`) siempre está vacía y el D7 no tiene qué consumir. Sin B5, el estado del daemon miente. Sin B6, el Gauntlet determinista (GH-07) es frágil ante un literal de sintaxis. Los 7 son bloqueadores para que el sistema de recuperación cierre su ciclo de forma verificable por la API.

### Factor 11 — Evidencia (NH25, datos reales del workspace 2026-11-30)

- **B1:** `grep -n "auditar-workspace" mini-services/pipeline-daemon/index.py` → 0 coincidencias (endpoint no declarado). El `do_POST` (líneas 124-147) solo maneja `/ampliar-contexto`, `/pipeline-run`, `/collect-responses`, `/generar-archivos`.
- **B2/B7:** `python3 -c "import sys; sys.path.insert(0,'/home/z/my-project'); from contexto_zai.pipeline_auditoria import AuditorWorkspace; r=AuditorWorkspace.auditar_completitud('/home/z/my-project/contexto_recuperacion'); print('carencias:', r['total_carencias'], 'tasks:', len(r['pending_tasks']))"` → `carencias: 63 tasks: 63`. Pero `python3 -c "import json; print(len(json.load(open('/home/z/my-project/contexto_recuperacion/_pending_tasks.json'))['tasks']))"` → `0`. Disconnect confirmado.
- **B3:** `grep -n "carencias_total\|carencias_por_tipo" mini-services/pipeline-daemon/index.py` → 0. `_read_status` (líneas 309-362) no los computa.
- **B4:** `grep -n "despachar-pending-tasks" mini-services/pipeline-daemon/index.py` → 0.
- **B5:** `python3 -c "import json; print(json.load(open('/home/z/my-project/contexto_recuperacion/_daemon_status.json'))['completados'])"` → `9`. `python3 -c "import sys; sys.path.insert(0,'/home/z/my-project'); from contexto_zai.pipeline_auditoria import AuditorWorkspace; r=AuditorWorkspace.auditar_completitud('/home/z/my-project/contexto_recuperacion'); print('completos:', len(r['completos']))"` → `completos: 8`. Discrepancia 9 vs 8.
- **B6:** `grep -nE "strftime\('%Y-%m-%d %H:%M'\)" contexto_zai/models.py` → solo línea 210. `grep -nE "strftime\(\"%Y-%m-%d %H:%M\"\)" contexto_zai/models.py` → líneas 70, 123. El grep de la spec v7.1.0 (single-quote) NO atrapa las líneas 70/123.
- **Distribución real de tipos (verificada 2026-11-30):** `{header_bloque: 13, resumen_bloque: 15, auxiliar_bloque: 34, seccion_estado: 1}` (total 63; el worklog sesión 17 registró 64 con `seccion_estado: 2` — el workspace evolucionó un bloque entre sesiones; el orden de magnitud y los 4 tipos se mantienen).

### Factor 12 — Antecedentes

- v7.1.0 (sesión 17, worklog líneas 648-721) implementó F2/F5/F6/auditoría/P2 sobre 6 módulos. La verificación circular DCEPI cerró 31/31 criterios. La entrega se empaquetó en `download/contexto_zai_v7.1.zip`.
- La spec v7.1.0 §2.6 declaró "los mini-servicios — sin cambios", lo que era correcto para los mini-servicios internos (worker-cascade, subagent-proxy, jwt-bridge, task-bridge) pero dejó al `pipeline-daemon` (la capa de integración API) sin los endpoints que consumen la nueva funcionalidad. Esa declaración es la causa de B1/B4.
- v6.14 F5 introdujo el daemon `pipeline-daemon` como API pública permanente del proceso. v6.19 F6 añadió `/collect-responses`. v6.20 F5 añadió `/generar-archivos`. v7.1.0 NO añadió endpoints. v7.1.1 los añade para cerrar el ciclo de auditoría↔despacho.
- El bug B6 (comillas de F2.2) es una deuda de robustez del Gauntlet determinista (GH-07) detectada al contrastar la spec v7.1.0 contra el código real, donde `models.py` usa ambos estilos de comilla indistintamente.
- Conciliación previa vigente: P1 (la auditoría detecta, el `pending_task` enruta, el módulo responsable ejecuta — la auditoría NO ejecuta) y P2 (el subproceso invoca al W3, no accede al LLM directo). v7.1.1 los respeta: la persistencia (B2/B7) es efecto secundario de la auditoría, no una ejecución de corrección; el despacho (B4) invoca al D7 existente, no a los módulos directo.

### Factor 13 — Alternativas descartadas

- **(a) Que el daemon escriba `_pending_tasks.json` en lugar de la auditoría.** Descartada: violaría B7.1 (la persistencia debe ocurrir DENTRO de `auditar_completitud` para que CLI, tests y daemon obtengan el mismo efecto). Si el daemon escribe, la CLI y los tests no.
- **(b) Que `/status` reemplace los campos existentes por `carencias_total`/`carencias_por_tipo`.** Descartada: rompería backward compatibility (B3.2 exige mantener `completed/pending/total/exists/source`). Se añaden campos, no se reemplazan.
- **(c) Un endpoint único `/auditar-y-despachar` que haga ambos.** Descartada: viola la separación P1 (auditar ≠ despachar) y dificulta el control iterativo del Gauntlet GH-08 (MAX_ITER=5 con re-auditoría entre iteraciones). Se mantienen dos endpoints: `/auditar-workspace` (detecta) y `/despachar-pending-tasks` (ejecuta el D7 existente).
- **(d) Reescribir el daemon con un framework (Flask/FastAPI).** Descartada por NH18 (parche quirúrgico) y NH23 (solo lo que el Director pide): el daemon sigue siendo `http.server` de la stdlib; se añaden handlers puntuales.
- **(e) Tocar `models.py` para uniformizar las comillas de `strftime`.** Descartada: el código funciona (línea 210 usa single-quote y coincide con la spec). El bug B6 es de la SPEC (verificación frágil), no del código. La enmienda es al documento, no al código (NH23: no se toca lo que no se pide).
- **(f) Que la auditoría ejecute las correcciones después de detectar.** Descartada por P1 conciliado: la auditoría detecta y persiste; el D7 despacha. La persistencia (B2/B7) es un efecto secundario de detección, no una ejecución.
- **(g) Un `_daemon_status.json` con esquema radicalmente nuevo.** Descartada: se mantienen los campos existentes (`status`, `total_bloques`, `completados`, `pendientes`, `tarea_actual`, `timestamp`) y se añaden `total_carencias` y `updated_at`. Backward compatible.

---

## 3. Dónde falla — tabla archivo / símbolo / línea

| Bug | Archivo | Símbolo | Líneas (v7.1.0) | Verificación mecánica |
|---|---|---|---|---|
| **B1** | `mini-services/pipeline-daemon/index.py` | `Handler.do_POST` | 124-147 | `grep -n "auditar-workspace" mini-services/pipeline-daemon/index.py` → 0 |
| **B2/B7** | `contexto_zai/pipeline_auditoria.py` | `AuditorWorkspace.auditar_completitud` | 373-407 | `grep -n "_pending_tasks.json" contexto_zai/pipeline_auditoria.py` → 0 (no escribe el archivo) |
| **B3** | `mini-services/pipeline-daemon/index.py` | `PipelineDaemonServer._read_status` | 309-362 | `grep -n "carencias_total\|carencias_por_tipo" mini-services/pipeline-daemon/index.py` → 0 |
| **B4** | `mini-services/pipeline-daemon/index.py` | `Handler.do_POST` | 124-147 | `grep -n "despachar-pending-tasks" mini-services/pipeline-daemon/index.py` → 0 |
| **B5** | `mini-services/pipeline-daemon/index.py` | (ausencia de `_persistir_daemon_status`) | — | `grep -n "_daemon_status.json" mini-services/pipeline-daemon/index.py` → 0 (no lo actualiza) |
| **B6** | `contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.md` | §4 criterio F2.2 | 268-271 | `grep -nE "strftime\\\\\('%Y-%m-%d %H:%M'\\\\\)" contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.md` → solo single-quote |
| **B7** | `contexto_zai/pipeline_auditoria.py` | `AuditorWorkspace.auditar_completitud` (return sin write) | 398-407 | `grep -n "write_text\|json.dump" contexto_zai/pipeline_auditoria.py` dentro de `auditar_completitud` → 0 |

**Nota de portabilidad (NH29):** las rutas usan `pathlib.Path` y los greps son compatibles con `ripgrep`/`grep -E` en Linux y `findstr` (o Git Bash `grep`) en Windows. Los `curl` son multiplataforma (disponible en Windows 10+ nativo).

---

## 4. Cómo reproducirlo — comandos ejecutables en Linux + Windows

> Todos los comandos se ejecutan desde `/home/z/my-project` (Linux sandbox) o el directorio equivalente del repositorio en Windows. `curl` está disponible en ambos (Windows 10+ nativo, o Git Bash). Los `python3` se invocan como `python` en Windows si solo hay `python`; ambos aceptan el flag `-c`. Las rutas usan barras normales (`/`) que Python y `pathlib` aceptan en ambos entornos.

### B1 — `/auditar-workspace` no existe

```bash
# Linux (daemon corriendo en :8088) o Windows (PowerShell/Git Bash)
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8088/auditar-workspace -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\"}"
# Esperado v7.1.0: 404   |   Esperado v7.1.1: 200
```

### B2/B7 — `_pending_tasks.json` vacío aunque hay 63 carencias

```bash
# 1. Archivo en disco (ambos entornos):
python3 -c "import json; d=json.load(open('/home/z/my-project/contexto_recuperacion/_pending_tasks.json', encoding='utf-8')); print('tasks:', len(d.get('tasks', [])))"
# Esperado v7.1.0: tasks: 0   |   Esperado v7.1.1: tasks: 63 (o el conteo real de la auditoría)

# 2. Auditoría en memoria (ambos entornos):
python3 -c "import sys; sys.path.insert(0, '/home/z/my-project'); from contexto_zai.pipeline_auditoria import AuditorWorkspace; r=AuditorWorkspace.auditar_completitud('/home/z/my-project/contexto_recuperacion'); print('carencias:', r['total_carencias'])"
# Esperado (ambas versiones): carencias: 63  (la auditoría SÍ detecta; el archivo NO refleja)
```

### B3 — `/status` no reporta carencias por tipo

```bash
curl -s http://localhost:8088/status
# Esperado v7.1.0: {"completed": 8, "pending": 14, "total": 22, "exists": true, "source": "auditoria_fisica"}
# Esperado v7.1.1: {... mismo + "carencias_total": 63, "carencias_por_tipo": {"header_bloque": 13, "resumen_bloque": 15, "auxiliar_bloque": 34, "seccion_estado": 1}}
```

### B4 — `/despachar-pending-tasks` no existe

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8088/despachar-pending-tasks -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\"}"
# Esperado v7.1.0: 404   |   Esperado v7.1.1: 200
```

### B5 — Discrepancia `_daemon_status.json` ↔ `/status`

```bash
python3 -c "import json; d=json.load(open('/home/z/my-project/contexto_recuperacion/_daemon_status.json', encoding='utf-8')); print('daemon_status completados:', d['completados'])"
# Esperado v7.1.0: completados: 9 (stale)
curl -s http://localhost:8088/status | python3 -c "import sys,json; print('status completed:', json.load(sys.stdin)['completed'])"
# Esperado v7.1.0: completed: 8  →  discrepancia 9 vs 8
# Esperado v7.1.1: ambos coinciden tras cada operación que cambia el workspace
```

### B6 — F2.2 con comillas incompatibles

```bash
# Spec v7.1.0 prescribe solo single-quote:
grep -nE "strftime\('%Y-%m-%d %H:%M'\)" contexto_zai/models.py
# → línea 210 (single-quote) solamente

# Pero el código también usa double-quote en otras líneas:
grep -nE "strftime\(\"%Y-%m-%d %H:%M\"\)" contexto_zai/models.py
# → líneas 70, 123 (double-quote) — el grep de la spec v7.1.0 NO las atrapa

# v7.1.1 enmienda la spec para aceptar ambas:
grep -nE "strftime\(['\"]%Y-%m-%d %H:%M['\"]\)" contexto_zai/models.py
# → líneas 70, 123, 210 (todas las coincidencias válidas)
```

---

## 5. Qué debe pasar después — 20 criterios de aceptación verificables (GH-07)

> Cada criterio tiene UN comando verificable mecánicamente (curl/grep/python). El veredicto proviene de la EJECUCIÓN (campo `ejecucion`), no del asentimiento (GH-07, `spec_estrategia_v1.8.md` línea 86). Los comandos son ejecutables en Linux + Windows (NH29, P5/P6).

| # | Criterio | Comando verificable (Linux + Windows) | Resultado esperado |
|---|---|---|---|
| **B1.1** | La spec declara un endpoint `POST /auditar-workspace` que invoca `AuditorWorkspace.auditar_workspace_completo(workspace_dir)` y devuelve `{carencias: N, pending_tasks: [...], total_carencias: N}`. | `grep -nE "auditar-workspace" mini-services/pipeline-daemon/index.py` Y `curl -s -X POST http://localhost:8088/auditar-workspace -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\"}"` | El grep devuelve ≥1 línea; el curl devuelve JSON con `total_carencias` >= 0 y `pending_tasks` array. |
| **B1.2** | El endpoint acepta `workspace_dir` del body (default: `WORKSPACE_OUTPUT_DIR` de `config.py`). | `grep -nE "body.get\(.workspace_dir.\|WORKSPACE_OUTPUT_DIR" mini-services/pipeline-daemon/index.py` | ≥2 coincidencias (lectura del body + import del default). |
| **B2.1** | `auditar_completitud` PERSISTE las pending_tasks a `_pending_tasks.json` (escribe si hay carencias; deja `{"tasks": []}` si no hay). | `grep -nE "_pending_tasks.json\|write_text\|json.dump" contexto_zai/pipeline_auditoria.py` y `python3 -c "import sys; sys.path.insert(0,'/home/z/my-project'); from contexto_zai.pipeline_auditoria import AuditorWorkspace; AuditorWorkspace.auditar_completitud('/home/z/my-project/contexto_recuperacion'); import json; print(len(json.load(open('/home/z/my-project/contexto_recuperacion/_pending_tasks.json',encoding='utf-8'))['tasks']))"` | El grep muestra el write dentro de `auditar_completitud`; el python imprime un número > 0 (igual a `total_carencias`). |
| **B2.2** | El campo `tipo` de cada `SubagentTask` se serializa en `_pending_tasks.json` (compatibilidad con el consumidor D7). | `python3 -c "import json; d=json.load(open('/home/z/my-project/contexto_recuperacion/_pending_tasks.json',encoding='utf-8')); ts=d['tasks']; print('tipos presentes:', len(set(t.get('context',{}).get('tipo') or t.get('tipo','') for t in ts)))"` | >= 1 tipo distinto (idealmente 4: `header_bloque`, `resumen_bloque`, `auxiliar_bloque`, `seccion_estado`). |
| **B3.1** | `/status` añade los campos `carencias_total` y `carencias_por_tipo` (dict `{tipo: count}`). | `curl -s http://localhost:8088/status` (inspeccionar JSON) | JSON contiene `carencias_total` (int) y `carencias_por_tipo` (dict no vacío tras auditoría). |
| **B3.2** | `/status` MANTIENE los campos existentes `completed/pending/total/exists/source` (backward compatible). | `curl -s http://localhost:8088/status` y verificar las 5 claves | Las 5 claves siguen presentes con sus valores. |
| **B4.1** | Endpoint `POST /despachar-pending-tasks` ejecuta el bucle D7 sobre las pending_tasks con `tipo` (invoca `despachar_por_tipo` por cada una) y devuelve `{despachadas: N, exitosas: N, fallidas: N, detalles: [...]}`. | `grep -nE "despachar-pending-tasks\|despachar_por_tipo" mini-services/pipeline-daemon/index.py` y `curl -s -X POST http://localhost:8088/despachar-pending-tasks -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\"}"` | El grep devuelve ≥1 línea por término; el curl devuelve JSON con `despachadas`, `exitosas`, `fallidas`, `detalles`. |
| **B4.2** | El endpoint re-audita tras despachar y devuelve el nuevo conteo de carencias. | `curl -s -X POST http://localhost:8088/despachar-pending-tasks ...` (inspeccionar `carencias_restantes` en la respuesta) | La respuesta incluye `carencias_restantes` (int) tras el re-audit. |
| **B5.1** | Tras cada operación que cambia el estado (`/generar-archivos`, `/despachar-pending-tasks`, `/collect-responses`), el daemon actualiza `_daemon_status.json` con `{status, completados, pendientes, total_bloques, total_carencias, timestamp}`. | `grep -nE "_daemon_status.json\|_persistir_daemon_status" mini-services/pipeline-daemon/index.py` y tras `curl -X POST .../generar-archivos`: `python3 -c "import json; print(json.load(open('/home/z/my-project/contexto_recuperacion/_daemon_status.json',encoding='utf-8'))['total_carencias'])"` | El grep muestra la persistencia en los 3 handlers; el `total_carencias` se actualiza tras la operación. |
| **B5.2** | `status` en `_daemon_status.json` toma valores `running\|waiting_for_agent\|done`, donde `waiting_for_agent` = hay pending_tasks con tipo esperando al agente y `done` = auditoría sin carencias. | `grep -nE "waiting_for_agent\|\"done\"\|\"running\"" mini-services/pipeline-daemon/index.py` | ≥3 coincidencias; tras un despacho que deja carencias, `_daemon_status.json["status"]` es `waiting_for_agent`. |
| **B6.1** | La spec enmienda el criterio F2.2 de v7.1.0 a `strftime\(['\"]%Y-%m-%d %H:%M['\"]\)` (acepta comillas simples o dobles). | `grep -nE "strftime\\\\\(\['\"\]%Y-%m-%d %H:%M['\"\]\\\\\)" contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.md` | ≥1 coincidencia (la versión enmendada del grep de F2.2). |
| **B7.1** | La persistencia de `_pending_tasks.json` (B2.1) ocurre DENTRO de `auditar_completitud` (no en el daemon), de modo que cualquier invocador obtiene el mismo efecto. | `grep -nE "def auditar_completitud" contexto_zai/pipeline_auditoria.py` y verificar que el `write_text`/`json.dump` de `_pending_tasks.json` está DENTRO del cuerpo de ese método (no en `mini-services/`). | El `write_text`/`json.dump` de `_pending_tasks.json` aparece entre la línea `def auditar_completitud` y su `return`; NO aparece en `mini-services/pipeline-daemon/index.py`. |
| **B7.2** | El esquema de `_pending_tasks.json` es `{"tasks": [SubagentTask...], "total": N, "updated_at": ISO8601}`. | `python3 -c "import json; d=json.load(open('/home/z/my-project/contexto_recuperacion/_pending_tasks.json',encoding='utf-8')); print(sorted(d.keys()))"` | `['tasks', 'total', 'updated_at']` (las 3 claves; `updated_at` es string ISO8601). |
| **NH25** | La verificación con datos reales se hace contra el workspace `/home/z/my-project/contexto_recuperacion/` (22 bloques, 47 auxiliares, ~63 carencias esperadas). | `python3 -c "import sys; sys.path.insert(0,'/home/z/my-project'); from contexto_zai.pipeline_auditoria import AuditorWorkspace; r=AuditorWorkspace.auditar_completitud('/home/z/my-project/contexto_recuperacion'); print('bloques:', len(r['completos'])+len(r['incompletos']), 'carencias:', r['total_carencias'])"` | `bloques: 22 carencias: >0` (conteo real, no mock). |
| **NH29** | TODOS los comandos de verificación son ejecutables en Linux y Windows (sin dependencias Unix-only; `pathlib.Path` para rutas; `encoding="utf-8"` en escrituras). | `grep -nE "pathlib|encoding=.utf-8." contexto_zai/pipeline_auditoria.py mini-services/pipeline-daemon/index.py` y verificar que ningún comando del baremo use `sed`/`awk`/rutas con barra invertida. | Coincidencias de `pathlib` y `encoding="utf-8"` en ambos archivos; 0 usos de `sed`/`awk`/`\` en rutas de los comandos del baremo. |
| **GH-08** | El cierre del ciclo exige `carencias_total == 0` tras `/despachar-pending-tasks` reiterado (máximo 5 iteraciones, `MAX_ITER`); si no se alcanza, el daemon devuelve `status: "waiting_for_agent"` y el agente escala al Director. | `grep -nE "MAX_ITER\|waiting_for_agent\|carencias_total == 0\|carencias_restantes" mini-services/pipeline-daemon/index.py` | ≥2 coincidencias (`MAX_ITER` referenciado + `waiting_for_agent` devuelto cuando se agota). |
| **Factor 6** | La spec declara explícitamente qué NO se toca: grafo de cascada (W1→W2→W3), ciclo interno W3 con Crítico, bucle D7 existente en `pipeline_d7.py`, los 7 pasos del pipeline, `_ciclo_w3` original, `PROMPT_FUSIONADO_W1W2W3`, los 4 prompts y 4 validadores v7.1.0. | `grep -cE "_ciclo_w3\b" contexto_zai/pipeline_w3.py` (sin cambios) y `grep -cE "PROMPT_FUSIONADO_W1W2W3" contexto_zai/pipeline_w3.py` (sin cambios) y `grep -cE "def despachar_por_tipo\|TIPO_A_MODULO" contexto_zai/pipeline_d7.py` (sin cambios — v7.1.1 no los reescribe) | Los conteos se mantienen idénticos a v7.1.0 (5 para `_ciclo_w3`, ≥1 para `PROMPT_FUSIONADO_W1W2W3`, 11 para `TIPO_A_MODULO+despachar_por_tipo`). |
| **Alcance por archivos** | La spec lista los archivos tocables: `mini-services/pipeline-daemon/index.py`, `pipeline_auditoria.py`, `spec_recuperacion_contexto_v7.1.md` (enmienda F2.2). NINGÚN otro archivo se toca. | `git diff --name-only HEAD` tras la implementación (o el inventario de GH-06) | Exactamente 3 archivos modificados; 0 archivos nuevos; 0 archivos eliminados. |
| **Barrido anti-retirados** | Las tres notaciones retiradas del método en ciclos previos (la marca de prescripción, la marca de barrera de protección, y la taxonomía de dieciocho aspectos) siguen en 0 coincidencias literales en la nueva spec. El patrón de verificación usa clases de caracteres con cuantificador intermedio para que la propia línea de comando no se auto-coincida. | `grep -cE "PRESCR.{0,3}TIVA|GUARD.{0,3}AIL|taxonom.{0,3}de 18 aspectos" contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.1.md` | 0. |
| **Criterios verificables** | Cada uno de los 19 criterios anteriores puede verificarse con un `curl` o `grep` o test ejecutable, no con asentimiento. | Inspección de la columna "Comando verificable" de esta tabla | 20/20 criterios con comando mecánico declarado (este es el criterio 20). |

---

## 6. Qué NO se toca (factor 6 de protección — `dcepi.md` §5 línea 115)

v7.1.1 es quirúrgica (NH18, `contrato.md` línea 29). **No se toca** ninguno de los siguientes grafos, algoritmos, símbolos o archivos:

### Grafo de la cascada (N1→N2→N3)
- `contexto_zai/pipeline_cascada.py` — `CascadaAccesoLLM` y su flujo N1 Worker Bun → N2 Subagent Proxy → N3 Subagentes del agente CZAI. Sin cambios.

### Ciclo interno del W3 con Crítico
- `contexto_zai/pipeline_w3.py:CicloW3._ciclo_w3` (método privado original para enriquecimiento de bloques). Sin cambios.
- `CicloW3.ejecutar_subagente_generacion` (método público v7.1.0 para tareas genéricas). Sin cambios — el daemon lo invoca indirectamente vía el D7, no lo modifica.
- `PROMPT_FUSIONADO_W1W2W3` (prompt del enriquecimiento de bloques). Sin cambios.
- Los 4 prompts v7.1.0: `PROMPT_OBJETIVO_DESDE_RESUMENES`, `PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES`. Sin cambios.
- Los 4 validadores v7.1.0: `_validar_objetivo_critico`, `_validar_d4_critico`, `_validar_a3_critico`, `_validar_a4_critico`. Sin cambios.
- `MAX_ITER_W3=5` (`config.py` línea 106). Sin cambios.

### Bucle D7 existente
- `contexto_zai/pipeline_d7.py:TIPO_A_MODULO` (tabla de enrutamiento, 12 entradas). Sin cambios.
- `contexto_zai/pipeline_d7.py:despachar_por_tipo` (función que invoca al módulo responsable por `tipo`). Sin cambios — el daemon la invoca, no la reescribe.
- `_bucle_d7_completitud` (grafo: detectar → construir → ejecutar → re-auditar). Sin cambios.

### Subproceso de archivos (4 pasos)
- `contexto_zai/pipeline_archivos.py:SubprocesoArchivos._generar_archivos_recuperacion` (estado → decisiones → índice → objetivo). Sin cambios.
- `EstadoGenerator._build_d2`, `_build_d3`, `_build_a1`, `_build_a2` (sin cambios, como en v7.1.0).
- `EstadoGenerator._extraer_objetivo_de_worklog`, `_extraer_objetivo_de_documentacion` (sin cambios).

### Los 7 pasos del pipeline
- `contexto_zai/pipeline.py:ContextoPipeline.run` y su orden conciliado (auditar → generar bloques → cascada → pending task → subproceso archivos → auditar final → D7). Sin cambios.

### API pública de `ContextoPipeline`
- `run`, `ampliar_contexto`, `collect_responses`, `query_context`, `status`, `export_context`, `import_context` — sin cambios en firma.

### Modelos
- `contexto_zai/models.py:ThematicBlock.period_str` (F2 ya implementado en v7.1.0, líneas 195-210). Sin cambios — B6 es enmienda de la SPEC, no del código.
- `contexto_zai/models.py:SubagentTask.tipo` (campo añadido en v7.1.0). Sin cambios.
- `Exchange`, `Message`, `MessageRole` — sin cambios.

### Otros mini-servicios
- `mini-services/worker-cascade/`, `mini-services/subagent-proxy/`, `mini-services/jwt-bridge/`, `mini-services/task-bridge/`, `mini-services/pipeline-runner/` — sin cambios.
- `contexto_zai/platforms/zai/*` — sin cambios.

### Otros generadores
- `DecisionesGenerator`, `IndiceGenerator`, `ResumenesGenerator`, `ContextoGenerator`, `BloqueGenerator`, `PlaceholderReplacer` — sin cambios.

---

## 7. Alcance por archivos — tabla con marcadores quirúrgicos

| Archivo | Cambios quirúrgicos (NH18) | Marcadores de línea v7.1.0 | Símbolos nuevos |
|---|---|---|---|
| `mini-services/pipeline-daemon/index.py` (391 líneas) | (B1) Añadir rama `if self.path == "/auditar-workspace":` en `Handler.do_POST` (tras línea 145, antes del 404) que invoca `server_self._handle_auditar_workspace(body)`. (B3) Ampliar `_read_status` (líneas 309-362) para añadir `carencias_total` y `carencias_por_tipo` al dict de retorno, leyéndolos del resultado de `auditar_completitud` que ya invoca en línea 319. (B4) Añadir rama `if self.path == "/despachar-pending-tasks":` en `Handler.do_POST` que invoca `server_self._handle_despachar_pending_tasks(body)`. (B5) Añadir método `_persistir_daemon_status(status, completados, pendientes, total_bloques, total_carencias)` que escribe `_daemon_status.json` con `encoding="utf-8"`; invocarlo al final de `_handle_generar_archivos`, `_handle_despachar_pending_tasks` y `_handle_collect_responses`. | `do_POST`: 124-147. `_read_status`: 309-362. `_handle_generar_archivos`: 248-272. `_handle_collect_responses`: 219-246. | `_handle_auditar_workspace`, `_handle_despachar_pending_tasks`, `_persistir_daemon_status`. |
| `contexto_zai/pipeline_auditoria.py` (721 líneas) | (B2/B7) En `auditar_completitud` (líneas 373-407), ANTES del `return`, añadir la persistencia: construir el dict `{"tasks": [serializar cada SubagentTask], "total": total_carencias, "updated_at": datetime.now(timezone.utc).isoformat()}` y escribirlo a `Path(workspace_dir) / "_pending_tasks.json"` con `encoding="utf-8"`. Si `total_carencias == 0`, escribir `{"tasks": [], "total": 0, "updated_at": ...}`. No tocar `auditar_workspace_completo` (líneas 410+), `auditar_bloques`, `auditar_metadata`, `auditar_calidad`, `sincronizar_registro`, `ProgressMonitor`. | `auditar_completitud`: 373-407 (insertar persistencia antes de la línea 398 `return`). | (sin símbolos nuevos; efecto secundario dentro de método existente) |
| `contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.md` (462 líneas) | (B6) En §4 criterio F2.2 (líneas 268-271), enmendar el comando grep de `strftime\('%Y-%m-%d %H:%M'\)` a `strftime\(['\"]%Y-%m-%d %H:%M['\"]\)` (acepta comillas simples o dobles). Añadir una nota: "Enmienda v7.1.1: el grep acepta comillas simples o dobles para no fallar ante código Python equivalente (GH-07 robustez)." No tocar ningún otro criterio de la spec v7.1.0. | F2.2: 268-271. | (enmienda de documento) |

### Archivos nuevos
Ninguno. v7.1.1 NO crea archivos de código nuevos (NH18, NH23). El único archivo nuevo es esta spec: `contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.1.md`.

### Archivos eliminados
Ninguno.

### Archivos de cierre
- `/home/z/my-project/worklog.md` — entrada de sesión con cierre formal v7.1.1 (al final del elemento I, no ahora; NH20: append-only por debajo de `--- ENTRADAS ---`).
- `/home/z/my-project/contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.1.md` — esta especificación.
- `/home/z/my-project/contexto_zai/Documentos/plan_refactorizacion_v7.1.1.md` — el plan (a emitir por el subagente P).

---

## 8. Portabilidad dual NH29 — checklist P1-P6 (`contrato.md` línea 40)

> La portabilidad dual viaja SIEMPRE dentro del ítem (c) del prompt del subagente DCEPI. Esta es la sede operativa (NH29, v1.7).

- **[P1] Imports sin rutas absolutas ni dependencias exclusivas de un solo entorno.**
  - **Cómo se cumple:** el daemon ya usa `sys.path.insert(0, "/home/z/my-project")` (línea 42) y `from contexto_zai.config import WORKSPACE_OUTPUT_DIR` (línea 44) — patrón existente respetado. `pipeline_auditoria.py` usa imports relativos al paquete `contexto_zai.` (líneas 19-25). v7.1.1 no añade imports nuevos de terceros; solo `datetime` (stdlib) para `updated_at`.
  - **Verificación:** `grep -nE "^import |^from " mini-services/pipeline-daemon/index.py contexto_zai/pipeline_auditoria.py` → solo stdlib + `contexto_zai.*`.

- **[P2] Rutas relativas a la raíz del proyecto; separadores portátiles (`pathlib.Path`).**
  - **Cómo se cumple:** `_pending_tasks.json` se construye como `Path(workspace_dir) / "_pending_tasks.json"` (el `/` de `Path` es portable en Windows y Linux). `_daemon_status.json` idem. El daemon recibe `workspace_dir` del body o del default `WORKSPACE_OUTPUT_DIR` (que es un `Path` de `config.py`).
  - **Verificación:** `grep -nE "Path\(.*\) / " contexto_zai/pipeline_auditoria.py mini-services/pipeline-daemon/index.py` → uso de operador `/` de `pathlib`.

- **[P3] Textos y código en UTF-8 sin BOM; escrituras con `encoding="utf-8"` declarada.**
  - **Cómo se cumple:** toda escritura nueva usa `path.write_text(json.dumps(...), encoding="utf-8")` (patrón ya existente en `_read_pending_tasks` línea 304). El `json.dumps` usa `ensure_ascii=False` para preservar tildes (patrón existente en `_send_json` línea 93).
  - **Verificación:** `grep -nE "encoding=.utf-8." mini-services/pipeline-daemon/index.py contexto_zai/pipeline_auditoria.py` → coincidencias en los puntos de escritura nuevos.

- **[P4] Fines de línea LF.**
  - **Cómo se cumple:** los archivos Python se entregan con LF (sin CRLF). El script de entrega (v1.5, NH24) normaliza. v7.1.1 no introduce CRLF.
  - **Verificación:** `python3 -c "d=open('mini-services/pipeline-daemon/index.py','rb').read(); print('CRLF count:', d.count(b'\r\n'))"` → 0.

- **[P5] Sentencias de prueba y tests del baremo ejecutables en AMBOS entornos (Linux + Windows).**
  - **Cómo se cumple:** todos los comandos del §5 usan `curl` (disponible en Windows 10+ nativo y en Linux), `python3 -c "..."` (o `python -c` en Windows), y `grep -nE` (Git Bash en Windows, nativo en Linux). Ningún comando usa `sed`, `awk`, `xargs`, o rutas con barra invertida. Los `curl` usan `-d "{...}"` con comillas dobles escapadas (`\"`) que funcionan en ambos shells.
  - **Verificación:** revisar que ningún comando del §5 contenga `sed\|awk\|xargs` ni barras invertidas en rutas: `grep -nE "sed |awk |xargs|\\\\" contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.1.md` → 0 (excepto dentro de bloques de regex `strftime\(...)` que son patrones, no rutas).

- **[P6] Ningún comando del baremo que solo exista en uno de los dos entornos.**
  - **Cómo se cumple:** `curl`, `python3`/`python`, `grep`/`findstr`, `pathlib.Path` existen en ambos. El daemon usa `http.server` de la stdlib (multiplataforma). No se usa `os.fork`, `signal.SIGKILL`, ni nada Unix-only. El `signal.SIGTERM`/`SIGINT` del `main()` (líneas 378-379) funciona en Windows (Python traduce).
  - **Verificación:** `grep -nE "os\.fork\|SIGKILL\|/tmp/\|/var/" mini-services/pipeline-daemon/index.py contexto_zai/pipeline_auditoria.py` → 0.

---

## 9. Cierre Gauntlet GH-08 (`spec_estrategia_v1.8.md` línea 87; `dcepi.md` §5 línea 216)

> GH-08: contraste auditoría↔workspace sin pendientes antes de `done`. El veredicto proviene de EJECUCIÓN mecánica (GH-07), no de asentimiento.

### Condición de cierre

El ciclo v7.1.1 se considera `done` **si y solo si** tras reiterar `POST /despachar-pending-tasks` (máximo `MAX_ITER=5` iteraciones, reutilizando `MAX_ITER_D7=5` de `config.py` línea 115) el endpoint `/status` reporta `carencias_total == 0`.

### Flujo del cierre (declarado, no implementado por esta spec — lo ejecuta el subagente I)

1. `POST /auditar-workspace` → devuelve `total_carencias: N` (típicamente 63 en el workspace actual).
2. Bucle `for i in range(MAX_ITER)`:
   - `POST /despachar-pending-tasks` → devuelve `{despachadas, exitosas, fallidas, detalles, carencias_restantes}`.
   - Si `carencias_restantes == 0`: salir del bucle, `_daemon_status.json["status"] = "done"`.
   - Si `carencias_restantes > 0` y `i < MAX_ITER-1`: reiterar.
   - Si `carencias_restantes > 0` y `i == MAX_ITER-1`: `_daemon_status.json["status"] = "waiting_for_agent"`, devolver el estado al agente.
3. Si el daemon devuelve `waiting_for_agent`, el agente escala al Director con el informe D7 (qué falló → qué se diagnosticó → cómo se corrigió → qué se implementó, por cada iteración — `dcepi.md` §5 línea 216 / A1).

### Por qué MAX_ITER=5 y no infinito

`MAX_ITER_D7=5` ya está conciliado en `config.py` (v6.14 F3, línea 115) y reutilizado por el W3 (`MAX_ITER_W3=5`, línea 106). v7.1.1 reutiliza el mismo techo para no introducir una constante nueva (NH21: sin hardcoding; la constante ya vive en `config.py`). Si 5 iteraciones no cierran, es señal de que una carencia requiere acción del Director (ej. el LLM proxy cayó y las `resumen_bloque`/`auxiliar_bloque` no se pueden regenerar) — no de que falten más iteraciones.

### Verificación del cierre (criterio GH-08 del §5)

```bash
# Tras 5 iteraciones máximas de despacho:
curl -s http://localhost:8088/status | python3 -c "import sys,json; d=json.load(sys.stdin); print('carencias_total:', d.get('carencias_total'), 'status:', d.get('daemon_status'))"
# Cierre verde: carencias_total: 0, status: done
# Cierre amarillo (escala al Director): carencias_total: >0, status: waiting_for_agent
```

### Veredicto Gauntlet (GH-07 — ejecución mecánica, no asentimiento)

El veredicto del Gauntlet de terminación para v7.1.1 se construye campo `ejecucion` por cada uno de los 20 criterios del §5: cada criterio registra `{presente: bool, fuente: "comando ejecutado", ejecucion: "salida real con timestamp"}`. El veredicto global es verde si y solo si los 20 criterios tienen `presente: true` Y el cierre GH-08 anterior es verde (o amarillo con escalado documentado). El paquete se empaqueta solo con veredicto verde (NH27, `contrato.md` línea 38; GH-06 inventario recursivo zip↔repo↔manifiesto).

---

## 10. Principios conciliados que se respetan (vigentes de v7.1.0)

- **P1.** La auditoría detecta; las `pending_tasks` enrutan; el módulo responsable ejecuta. La auditoría NO ejecuta. v7.1.1 añade persistencia (efecto secundario de detectar), no ejecución.
- **P2.** El subproceso invoca al W3 cuando necesita LLM; el W3 llama a la cascada y valida con el Crítico; el subproceso escribe. El subproceso NO accede al LLM directo. v7.1.1 no toca el subproceso.
- **P3.** Los 7 pasos del pipeline se ejecutan en orden conciliado. v7.1.1 no añade ni quita pasos.
- **P4.** La cascada es acceso al LLM. El W3 la usa. El subproceso de archivos usa el W3. No se mezclan.
- **P5.** El grafo de flujo de cada subproceso se mantiene. v7.1.1 solo añade endpoints de daemon + persistencia, no cambia la topología.
- **P6.** Worklog se actualiza al cierre de cada elemento del DCEPI (NH20: append-only).
- **P7.** Cambios quirúrgicos, no reescribir (NH18). v7.1.1 toca 3 archivos con edits puntuales.
- **P8.** Sin hardcoding (NH21). Los `workspace_dir` vienen del body o de `config.py`; `MAX_ITER` viene de `config.py`.
- **P9.** Datos reales, no mocks (NH25). Todas las verificaciones del §5 se ejecutan contra `/home/z/my-project/contexto_recuperacion/`.

---

## 11. Lo que se mantiene fuera del alcance (va a re-conciliación C1 si se detecta)

- **Integración concreta con MB** (la app web que provee LLM a múltiples apps). Mencionada en v7.0 §6 como pendiente para v7.1, no conciliada para v7.1 ni v7.1.1. Si se detecta oportunidad de integrar MB en la cascada, NO se implementa; se explica para re-conciliación.
- **Eliminación efectiva de los defaults Zai en mini-servicios.** v7.1.1 no los toca.
- **Refactor del `EstadoGenerator._build_g0_b` (síntesis del contexto).** Sin cambios.
- **Cambios en `DecisionesGenerator` o `IndiceGenerator`.** Sin cambios.
- **Cambios en el `SubagentLauncher` / `ProcesadorIntercambios`.** v7.1.1 los reutiliza sin modificar.
- **Cambios en `Exchange` o `Message` modelos.** Sin cambios.
- **Unificación de las comillas de `strftime` en `models.py`** (B6 es enmienda de la spec, no del código). Si se detecta que conviene uniformizar el código a un solo estilo, NO se hace; se explica para re-conciliación (la spec enmendada ya acepta ambos).
- **WebSockets o SSE para el daemon** (para que el agente reciba notificaciones de avance en vez de polear `/status`). No conciliado. Si se detecta oportunidad, NO se implementa; se explica para re-conciliación.

---

## 12. Panel de checkmarks R29 (lenguaje natural del Director — `dcepi.md` §5 líneas 121-132)

> Cada checkmark se redacta en lenguaje natural. El detalle técnico (rutas, símbolos, comandos) queda en el cuerpo de la spec como evidencia (R29 punto 7).

### Panel E — Especificación v7.1.1

- [x] **¿Qué falla hoy y no puede seguir así?** — Sí: la auditoría completa y el despacho por tipos que v7.1.0 implementó no llegan a la API pública que el agente y el Director usan; pedir "audita el workspace" o "despacha las carencias" por HTTP da 404; la cola única de trabajo siempre está vacía aunque haya 63 carencias; el estado del daemon miente (dice 9 completados cuando hay 8); y la verificación del header de los bloques prescribe un estilo de comillas que no coincide con el código real. (Evidencia: §2 tabla B1-B7, §4 comandos de reproducción.)
- [x] **¿Por qué falla (causa raíz, no síntoma)?** — Sí: v7.1.0 implementó la funcionalidad en los módulos del pipeline pero no tocó el daemon (la spec v7.1.0 dijo "mini-servicios sin cambios"); la auditoría es una función pura que devuelve un dict sin escribir a disco; el daemon lee `_pending_tasks.json` pero nadie lo escribe con datos reales; y el grep de F2.2 se escribió con la comilla que casualmente coincide con una línea pero no con las otras dos del mismo archivo. (Evidencia: §2 factor 2.)
- [x] **¿Dónde falla (qué archivos y símbolos)?** — Sí: tres archivos con marcadores de línea exactos en §3 — el daemon (endpoints y `_read_status`), la auditoría (`auditar_completitud`), y la spec v7.1.0 (criterio F2.2). (Evidencia: §3.)
- [x] **¿Cómo lo reproduzco yo (el Director) si quiero verlo?** — Sí: seis bloques de comandos `curl`/`python3`/`grep` ejecutables en Linux y Windows en §4, uno por bug, sobre el workspace real. (Evidencia: §4.)
- [x] **¿Qué debe pasar después de implementar v7.1.1?** — Sí: 20 criterios verificables mecánicamente en §5, cada uno con su comando — el daemon expone `/auditar-workspace` y `/despachar-pending-tasks`; `/status` reporta carencias por tipo; la auditoría persiste la cola en disco; el estado del daemon se sincroniza tras cada operación; y la verificación del header acepta ambos estilos de comillas. (Evidencia: §5.)
- [x] **¿Qué NO se toca (perímetro protegido)?** — Sí: listado en §6 — los grafos de cascada, W3 (con sus 4 prompts y 4 validadores), D7 (con su tabla de enrutamiento), subproceso de archivos y los 7 pasos del pipeline; la API pública; los modelos; los otros mini-servicios; los generadores. (Evidencia: §6.)
- [x] **¿Qué necesito para empezar (precondiciones)?** — Sí: 6 precondiciones en §2 factor 7 — v7.1.0 implementada, workspace real con 22 bloques y 63 carencias, daemon levantable, `config.py` con `MAX_ITER`, Python 3.10+ en ambos entornos. (Evidencia: §2 factor 7.)
- [x] **¿Qué no puede cambiar durante la implementación (invariantes)?** — Sí: 8 invariantes en §2 factor 8 — daemon sigue siendo stdlib, `auditar_completitud` no cambia firma ni retorno, `_pending_tasks.json` amplía sin romper, grafos intactos, prompts/validadores intactos, enmienda F2.2 es de documento no de código. (Evidencia: §2 factor 8.)
- [x] **¿Qué puede romperse (impacto colateral) y cómo se mitiga?** — Sí: 5 impactos en §2 factor 9 con su mitigación — la cola ahora tiene datos reales, `/status` tiene más campos, el estado del daemon deja de mentir, el D7 puede no cerrar en 5 iteraciones, la enmienda es de documento. (Evidencia: §2 factor 9.)
- [x] **¿Qué tan grave es (severidad)?** — Sí: alta, justificada en §2 factor 10 — sin estos 7 fixes la funcionalidad v7.1.0 no es verificable por la API y el cierre del ciclo GH-08 no se puede ejecutar. (Evidencia: §2 factor 10.)
- [x] **¿Qué evidencia respalda cada afirmación?** — Sí: 6 bloques de evidencia con datos reales del workspace 2026-11-30 en §2 factor 11, incluyendo la distribución real de tipos (`header_bloque: 13, resumen_bloque: 15, auxiliar_bloque: 34, seccion_estado: 1`). (Evidencia: §2 factor 11.)
- [x] **¿De dónde viene esto (antecedentes)?** — Sí: en §2 factor 12, referencia a v7.1.0 sesión 17, v6.14 F5 (daemon), v6.19 F6, v6.20 F5, y la conciliación P1/P2 vigente. (Evidencia: §2 factor 12.)
- [x] **¿Qué alternativas se descartaron y por qué?** — Sí: 7 alternativas descartadas en §2 factor 13 con razón de descarte. (Evidencia: §2 factor 13.)
- [x] **¿Tabla de alcance (archivos nuevos, modificados, eliminados)?** — Sí: §7 — 0 archivos de código nuevos, 3 archivos modificados con cambios quirúrgicos y marcadores de línea, 0 eliminados, 3 de cierre. (Evidencia: §7.)
- [x] **¿Criterios de aceptación verificables (greps, tests, diffs)?** — Sí: 20 criterios en §5, cada uno con comando `curl`/`grep`/`python3` ejecutable en ambos entornos. (Evidencia: §5.)
- [x] **¿Portabilidad dual Windows+Linux (NH29)?** — Sí: checklist P1-P6 en §8 con cómo se cumple cada uno y su verificación. (Evidencia: §8.)
- [x] **¿Cierre Gauntlet GH-08?** — Sí: condición `carencias_total == 0` tras 5 iteraciones de despacho, escalado al Director si no se alcanza, en §9. (Evidencia: §9.)
- [x] **¿Barrido anti-retirados?** — Sí: las tres notaciones retiradas del método en ciclos previos (la marca de prescripción, la marca de barrera de protección, y la taxonomía de dieciocho aspectos) están en 0 coincidencias literales en esta spec (criterio 19 del §5, verificado con un grep de patrón con cuantificador intermedio para evitar auto-coincidencia). (Evidencia: §5 criterio 19.)
- [x] **¿Factor 6 de protección declarado?** — Sí: §6 lista exhaustiva de grafos, símbolos y archivos que no se tocan, con criterio 17 del §5 que verifica mecánicamente que los conteos se mantienen. (Evidencia: §6, §5 criterio 17.)

### Subpanel — los 7 fallos

- [x] **B1 — `/auditar-workspace` no expuesto.** Especificado en §2 (tabla B1), §3 (daemon `do_POST` 124-147), §4 (comando curl), §5 (criterio B1.1, B1.2), §7 (daemon, nuevo handler).
- [x] **B2/B7 — `_pending_tasks.json` no persistido.** Especificado en §2 (tabla B2/B7), §3 (`auditar_completitud` 373-407), §4 (comandos python3), §5 (criterios B2.1, B2.2, B7.1, B7.2), §7 (`pipeline_auditoria.py`, efecto secundario dentro del método existente).
- [x] **B3 — `/status` sin carencias por tipo.** Especificado en §2 (tabla B3), §3 (`_read_status` 309-362), §4 (comando curl), §5 (criterios B3.1, B3.2), §7 (daemon, ampliar `_read_status`).
- [x] **B4 — `/despachar-pending-tasks` no expuesto.** Especificado en §2 (tabla B4), §3 (daemon `do_POST`), §4 (comando curl), §5 (criterios B4.1, B4.2), §7 (daemon, nuevo handler).
- [x] **B5 — Discrepancia `_daemon_status.json` ↔ `/status`.** Especificado en §2 (tabla B5), §3 (daemon, ausencia de persistencia), §4 (comandos python3 + curl), §5 (criterios B5.1, B5.2), §7 (daemon, nuevo `_persistir_daemon_status`).
- [x] **B6 — F2.2 comillas incompatibles.** Especificado en §2 (tabla B6), §3 (spec v7.1.0 F2.2 268-271), §4 (comandos grep), §5 (criterio B6.1), §7 (enmienda de documento).

### Subpanel — principios P1 y P2 (vigentes)

- [x] **P1 — La auditoría detecta, el `pending_task` enruta.** v7.1.1 añade persistencia (efecto secundario), no ejecución. La auditoría sigue sin llamar a `CicloW3`/`SubprocesoArchivos`/`EstadoGenerator`.
- [x] **P2 — El subproceso invoca al W3, no accede al LLM directo.** v7.1.1 no toca el subproceso.

### Subpanel — NH aplicadas

- [x] **NH2 — Probar todo código antes de entregar.** Tests en §5 (cada criterio tiene comando ejecutable con datos reales).
- [x] **NH6 — Entregar en `/home/z/my-project/download/`.** Aplica al elemento I (no a esta spec).
- [x] **NH14 — No decisiones de arquitectura sin consenso.** v7.1.1 NO crea archivos nuevos; las decisiones (esquema de `_pending_tasks.json`, valores de `status`) son derivaciones de lo conciliado.
- [x] **NH18 — Cambios quirúrgicos, no reescribir.** Tabla §7 lista cambios puntuales por archivo con marcadores de línea.
- [x] **NH20 — Append-only en worklog.** La entrada de sesión se añade por debajo de `--- ENTRADAS ---`; cabecera inalterable.
- [x] **NH21 — Sin hardcoding.** `workspace_dir` del body o de `config.py`; `MAX_ITER` de `config.py`; los `tipo` ya son constantes en `pipeline_auditoria.py`.
- [x] **NH23 — Solo tocar lo que el Director pide.** §11 lista lo que se mantiene fuera del alcance.
- [x] **NH25 — Datos reales.** Todas las verificaciones del §5 contra `/home/z/my-project/contexto_recuperacion/` (22 bloques, 63 carencias reales).
- [x] **NH27 — Gauntlet por elemento.** §5 define 20 criterios verificables; §9 define el cierre GH-08.
- [x] **NH28 — Modo skill con subagente secuencial.** Esta spec es emitida por subagente E (secuencial).
- [x] **NH29 — Portabilidad dual.** §8 con checklist P1-P6.
- [x] **Factor 6 de protección.** §6 lista los grafos y algoritmos que no se tocan.
- [x] **R29 — Panel de checkmarks en lenguaje natural.** Este panel.
- [x] **GH-05/06/07/08 — Motor único v1.8.** §5 (GH-07 ejecución mecánica), §8 (GH-05 dos entornos), §9 (GH-08 cierre sin pendientes), empaquetado con GH-06 (inventario recursivo).

---

## 13. Baremo estratégico (D5/P2, `plantilla_baremo_estrategico.md` v1.6)

### Cabecera de identidad
- **Proyecto:** `contexto_zai`
- **Versión del ciclo:** `7.1.1`
- **Fecha:** `2026-11-30`
- **Fijado por el Director en la Conciliación de este ciclo** (los 7 fallos derivan del diagnóstico complementario sobre v7.1.0, conciliado punto por punto).

### Parte fija (no rellenable — los 4 principios)
- (a) Todo lo conciliado se verifica con el chat y sus datos reales.
- (b) REAL: datos reales si existen; prohibido apoyar veredictos en mocks.
- (c) Nada terminado sin su examen: Gauntlet en sus dos niveles.
- (d) Umbral cero con evidencia guardada en disco.

### Tabla de derivación (una fila por aspecto conciliado)

| Aspecto conciliado | Qué se exige | Cómo se verifica con datos reales | Qué evidencia lo acredita | Resultado |
|---|---|---|---|---|
| B1 — API de auditoría | `POST /auditar-workspace` devuelve carencias y pending_tasks | `curl -X POST .../auditar-workspace` con workspace real | salida del curl en disco + log del daemon | verde/rojo |
| B2/B7 — Persistencia de la cola | `auditar_completitud` escribe `_pending_tasks.json` con las carencias reales | `python3 -c "...auditar_completitud..."` seguido de leer el archivo | el archivo `_pending_tasks.json` con `total > 0` | verde/rojo |
| B3 — Status con carencias por tipo | `/status` incluye `carencias_total` y `carencias_por_tipo` | `curl -s .../status` y verificar las claves | salida del curl en disco | verde/rojo |
| B4 — API de despacho | `POST /despachar-pending-tasks` ejecuta el D7 y re-audita | `curl -X POST .../despachar-pending-tasks` y verificar `carencias_restantes` | salida del curl en disco | verde/rojo |
| B5 — Estado del daemon sincronizado | `_daemon_status.json` coincide con `/status` tras cada operación | comparar `cat _daemon_status.json` con `curl .../status` tras `/generar-archivos` | los dos archivos/salidas en disco | verde/rojo |
| B6 — Verificación F2.2 robusta | La spec acepta comillas simples o dobles en `strftime` | `grep -nE "strftime\(['\"]%Y-%m-%d %H:%M['\"]\)"` en la spec enmendada | la línea enmendada de la spec | verde/rojo |
| NH29 — Portabilidad dual | Los 20 comandos del baremo corren en Linux y Windows | ejecutar el baremo en ambos entornos | salidas de ambos entornos en disco | verde/rojo |
| GH-08 — Cierre sin pendientes | `carencias_total == 0` tras ≤5 despachos, o escalado al Director | `curl .../status` tras el bucle de despacho | `_daemon_status.json["status"]` final | verde/amarillo |

### Veredicto
Verde global si y solo si las 8 filas son verdes (o la fila GH-08 es amarilla con escalado documentado al Director). Rojo global si cualquier fila es roja → iteración autónoma (máximo 5, `MAX_ITER`), sin intervención del Director; agotados, escalado con informe A1.

---

**Fin de la spec v7.1.1.**

> Esta especificación se emite como salida del elemento E (Especificación) del DCEPI en modo skill v1.7 (subagente secuencial, NH28). Pasa a la valoración del Crítico (el agente) en el contraste final contra lo conciliado. Si el Crítico aprueba, habilita al subagente P (Plan) a emitir el plan v7.1.1; si rechaza, vuelve a E con feedback estructurado. Las propuestas de re-conciliación (C1) detectadas fuera del perímetro conciliado se listan en §11 y no se implementan en este ciclo.
