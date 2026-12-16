# Spec v7.5 — Reestructuración arquitectónica del daemon y W3

**Versión:** 7.5
**Fecha:** 2026-12-05
**Estado:** Especificación emitida por subagente E; pendiente de contraste del Crítico.
**Previa:** v7.4 (commit v7.4 aplicado en `mini-services/pipeline-daemon/index.py`; commit base `62322aa` para el resto).
**Conciliación base:** `download/informe_conciliacion_v7.5_completo.md` (289 líneas, 10 decisiones D1-D10 + 4 criterios C-11..C-14 que se mantienen de v7.3 + propuesta de verificación mecánica con 14 criterios C-01..C-14 y 36 checks en catálogo cerrado: presencia, ausencia, test_existente, inventario).
**Mapa conceptual:** `/home/z/my-project/mapa_conceptual_contexto_zai.html` (referencia v7.3).
**Trazabilidad GH-12:** cada criterio C-01..C-14 se cita al menos una vez en esta spec (motor v1.9.0 verificará al cargar).

---

## 1. Propósito

Cerrar las **10 decisiones conciliadas D1-D10** del informe de conciliación v7.5 y los **4 criterios que se mantienen de v7.3 (C-11..C-14)** sin tocar el factor 6 (grafos internos protegidos).

Las D1-D10 reestructuran la arquitectura del daemon y el W3 porque 14 bugs reales (M0B0-M7B14) detectados al comparar el código contra el mapa conceptual v7.3 no son fixes aislados sino síntomas de una arquitectura que no coincide con lo conciliado:

- **D1** — El Crítico pasa a ser un subagente (no el agente). Reversión de v7.2 Invariante 2 y v7.3 A1.1.2.
- **D2** — La cascada es sólo acceso al LLM; el W3 gestiona las tareas. La cascada no crea pending tasks.
- **D3** — Paralelización del W3. Múltiples subagentes en paralelo, cada uno con su propio W3.
- **D4** — Eliminación de regex y placeholders para tareas de LLM. Sin marcador `pendiente_enriquecer_w3`.
- **D5** — Auditoría = sólo completitud. `auditar_calidad` se elimina o simplifica.
- **D6** — Dos caminos en el daemon. Camino 1: pipeline. Camino 2: acceso del agente.
- **D7** — Pending tasks se resuelven dentro del daemon por el W3. El agente sólo interviene tras D7.
- **D8** — El daemon es un proceso de vigilancia (bibliotecario). No pasivo, vigila y informa proactivamente.
- **D9** — Bundle con contexto completo. `task_id`, `tipo`, `motivación`, `contexto`, `motivo_fallo`, `datos_entrada`, `intentos`.
- **D10** — Logger unificado por módulo/función con I/O data. Aplica a TODOS los pasos P1-P19.

**Criterios que se mantienen de v7.3 (sin cambios):**
- **C-11** — D7 no re-lanza W3 (mantiene de v7.3 A4.1).
- **C-12** — D7 produce informe de incompletitud (mantiene de v7.3 A4.3).
- **C-13** — Datos del Director por código (mantiene de v7.3 A3.2).
- **C-14** — Sin duplicación 00/03 (mantiene de v7.3 A3.3).

**Factor 6 (qué NO se toca) — declarado explícitamente en §6.**

---

## 2. Los 13 factores del DCEPI (estrategia/agent-context/dcepi.md §5)

### Imprescindibles (5)

1. **Qué falla:** el código actual no materializa las 10 decisiones D1-D10. Síntomas:
   - El Crítico del W3 (`pipeline_w3._validar_resumen_critico_subagente`) es una llamada LLM directa dentro del propio W3, no un subagente independiente lanzado por código (D1 no implementada).
   - `pipeline_cascada._persistir_pending_task_en_disco` crea pending tasks desde la cascada (D2 violada).
   - `pipeline_cascada._nivel3_subagentes` publica pending_tasks; el W3 no las crea tras 5 iteraciones (D2 invertida).
   - No hay paralelización del W3 con múltiples subagentes (D3 no implementada; `pipeline_cascada._procesar_lote_paralelo` paraleliza bloques, no W3).
   - `generation/estado_generator.py` emite `<!-- pendiente_enriquecer_w3:d4|a3|a4 -->` (líneas 465, 745, 1061, 1066) y `pipeline_archivos.py` línea 231 emite `pendiente_enriquecer_w3:norte` (D4 violada).
   - `pipeline_auditoria.auditar_calidad` (líneas 280-360) verifica contenido semántico: placeholders, escapes, calidad de texto (D5 violada).
   - `mini-services/pipeline-daemon/index.py` `main()` sólo levanta HTTP + bucle keep-alive; no dispara el pipeline (D6 camino 1 ausente). Los endpoints `/ampliar-contexto`, `/pipeline-run`, `/collect-responses`, `/generar-archivos`, `/elegir-opcion-contexto` lanzan partes del pipeline por separado (D6 violada).
   - El W3 no resuelve pending tasks durante el pipeline; el endpoint `/despachar-pending-tasks` no existe (D7 parcial: ausencia correcta, presencia faltante).
   - El daemon no vigila ni informa proactivamente carencias al agente (D8 no implementada).
   - Las pending tasks actuales (`pipeline_cascada._persistir_pending_task_en_disco`) sólo llevan `task_id`, `block_id`, `prompt`, `context` parcial — sin `motivo_fallo` ni `intentos` explícitos (D9 violada).
   - `process/incremental_cycle.py` no emite marcas `P{n} inicio/fin`; `process/recovery_cycle.py` no emite P4 ni P8-P13; `mini-services/pipeline-daemon/index.py` no tiene `RotatingFileHandler` (D10 parcial).

2. **Por qué falla:** la arquitectura del código creció incrementalmente desde v6.x sin una reestructuración que alineara daemon, cascada y W3 con el mapa conceptual v7.3. Las conciliaciones v7.2 y v7.3 cerraron acuerdos pero el código siguió acumulando mecanismos paralelos (cascada creando pending tasks, placeholders legacy, auditoría de calidad) que la re-conciliación v7.5 declara retirados.

3. **Dónde falla:** ver §3 (tabla archivo/símbolo/línea).

4. **Cómo reproducirlo:** ver §4 (comandos grep/curl/test ejecutables en Linux + Windows).

5. **Qué debe pasar después:** ver §5 y §10 (los 14 criterios C-01..C-14 con comando verificable mecánico).

### Necesarios (5)

6. **Qué no se toca (factor 6):** ver §6. En resumen: grafos internos de cascada (N1→N2→N3), el método `CicloW3._ciclo_w3`, `pipeline_d7.CicloD7._bucle_d7` como terminación (sin re-lanzar W3), los 4 archivos de recuperación (00-03), el pipeline como grafo secuencial, la abstracción `platforms/`, el `RotatingFileHandler` existente en mini-services-externos/pipeline-daemon. Fuera de su intervención quirúrgica concreta, estos elementos no se tocan.

7. **Precondiciones:**
   - Daemon corriendo en 8088 (Linux + Windows).
   - Workspace con `_metadata.json` (escrito por `process.orchestrator.Orchestrator.activate()`).
   - Subagente launcher disponible (`subagents/launcher.py` y `subagents/_task_bridge.py`).
   - Cascada N1→N2→N3 funcional (Worker Bun + Proxy Z.ai + subagentes del agente CZAI).

8. **Invariantes (intactos durante toda la implementación):**
   - **Invariante 1 (reformulado por D2):** toda tarea con LLM pasa por el W3, que usa la cascada N1→N2→N3 para acceder al LLM. El W3 itera hasta 5 veces. Si no completa, la tarea pasa a `pending_task`. La cascada no crea pending tasks — sólo proporciona LLM.
   - **Invariante 2 (reformulado por D1):** el Crítico es un subagente lanzado por código (N1/N2) o por el agente (N3). El agente nunca es el Crítico.
   - **Invariante 3 (mantenido):** el D7 no re-lanza W3 (C-11); produce informe de incompletitud (C-12); garantiza `pending=0`.
   - **Invariante 4 (mantenido):** los 4 archivos de recuperación (00, 01, 02, 03) son inalterables en su semántica; sólo cambian los generadores que los producen.
   - **Invariante 5 (mantenido):** el pipeline es un grafo secuencial P1-P19; no se introducen pasos paralelos fuera del W3.

9. **Impacto colateral (declarado):**
   - Los endpoints `/ampliar-contexto`, `/collect-responses`, `/generar-archivos` se reformulan como consultas del camino 2 (acceso del agente) o se eliminan si duplican el camino 1 (D6).
   - El endpoint `/despachar-pending-tasks` no se crea (su ausencia es C-07).
   - `auditar_calidad` se elimina; la auditoría sólo verifica existencia y estructura.
   - Los placeholders `pendiente_enriquecer_w3` desaparecen del código activo; los rechazos defensivos en `pipeline_w3.py` (líneas 322-395) se mantienen como mecanismo de seguridad del Crítico.
   - El log de pipeline gana marcas P4, P8-P13 en `recovery_cycle.py` y marcas P{n} en `incremental_cycle.py`; el log del daemon gana `RotatingFileHandler`.

10. **Severidad:** alta — sin D1-D10 el código no coincide con lo conciliado y los 14 bugs M0B0-M7B14 persisten como síntomas.

### Prescindibles (3)

11. **Evidencia:** verificación mecánica con `grep`, `curl`, `test`, `python -c` (ver §4, §5, §10). El motor v1.9.0 GH-12 verificará que cada C-01..C-14 está citado en esta spec.

12. **Antecedentes:**
    - v7.2 Invariante 2 + item 5+6+8 (retirados por D1, D4, D5).
    - v7.3 A1.1.2 (retirada por D1), A1.1 (modificada por D7), A3.2/A3.3 (mantenidas como C-13/C-14), A4.1/A4.3 (mantenidas como C-11/C-12).
    - v7.4 Bug 1 (daemon audita al arrancar) — completado en parte; D8 lo generaliza a vigilancia proactiva.
    - Mapa conceptual v7.3 (`/home/z/my-project/mapa_conceptual_contexto_zai.html`) — referencia canónica del proceso.

13. **Alternativas descartadas:**
    - Reescribir desde cero `pipeline_cascada.py` o `pipeline_w3.py` — descartada por NH18 (parche quirúrgico, no reescritura).
    - Mover la lógica de pending tasks al daemon HTTP — descartada por D7 (el W3 las resuelve dentro del pipeline).
    - Eliminar `/ampliar-contexto` — descartada por D6 camino 2 (acceso del agente a información del daemon).
    - Eliminar los rechazos placeholder del Crítico en `pipeline_w3.py` — descartada: son defensas del Crítico subagente, no de la auditoría.

---

## 3. Dónde falla (tabla archivo/símbolo/línea)

| Bug (M{n}B{n}) | Decisión | Archivo | Símbolo | Línea | Síntoma |
|---|---|---|---|---|---|
| M0B0 | D10 | `mini-services/pipeline-daemon/index.py` | (módulo) | 50-55 | `logging.basicConfig` sin `RotatingFileHandler`; log no rota. |
| M1B1 | D1 | `pipeline_w3.py` | `CicloW3._validar_resumen_critico_subagente` | 180-307 | El Crítico es una llamada LLM directa dentro del W3; no lanza un subagente independiente (Actuador + Crítico). |
| M2B2 | D2 | `pipeline_cascada.py` | `_persistir_pending_task_en_disco` | 164-245 | La cascada crea pending tasks. |
| M2B3 | D2 | `pipeline_cascada.py` | `CascadaAccesoLLM._nivel3_subagentes` | 833-1060 | Nivel 3 publica pending_tasks en `self._pending_tasks`. |
| M3B4 | D3 | `pipeline_w3.py` / `pipeline.py` | (módulo) | — | No hay `ThreadPoolExecutor` que lance múltiples W3 en paralelo. |
| M4B5 | D4 | `generation/estado_generator.py` | `EstadoGenerator._seccion_d4` / `_seccion_a3` / `_seccion_a4` | 461-465, 742-745, 1059-1066 | Emite `<!-- pendiente_enriquecer_w3:d4\|a3\|a4 -->`. |
| M4B6 | D4 | `pipeline_archivos.py` | (sección norte) | 231 | Emite `<!-- pendiente_enriquecer_w3:norte -->`. |
| M4B7 | D4 | `generation/estado_generator.py` | `EstadoGenerator._seccion_d4` | 409-431 | Cae a regex cuando W3 falla (backward compatible). |
| M5B8 | D5 | `pipeline_auditoria.py` | `AuditorWorkspace.auditar_calidad` | 280-360 | Verifica contenido semántico: placeholders, escapes, calidad. |
| M5B9 | D5 | `pipeline_auditoria.py` | `AuditorWorkspace.auditar_completitud` | 403-460 | Delega a `auditar_calidad` (debe simplificarse a sólo existencia/estructura). |
| M6B10 | D6 | `mini-services/pipeline-daemon/index.py` | `main` | 499-525 | `main()` no dispara el pipeline; sólo HTTP + bucle keep-alive. |
| M6B11 | D6 | `mini-services/pipeline-daemon/index.py` | `Handler.do_POST` | 131-152 | Endpoints que lanzan partes del pipeline: `/ampliar-contexto`, `/pipeline-run`, `/collect-responses`, `/generar-archivos`, `/elegir-opcion-contexto`. |
| M7B12 | D7 | `pipeline_w3.py` / `pipeline_archivos.py` | (módulo) | — | El W3 no resuelve pending tasks durante el pipeline. |
| M7B13 | D8 | `mini-services/pipeline-daemon/index.py` | (módulo) | 58-171 | El daemon no vigila ni informa proactivamente carencias al agente. |
| M7B14 | D9 | `pipeline_cascada.py` | `_persistir_pending_task_en_disco` | 164-245 | Pending task sin `motivo_fallo` ni `intentos` explícitos. |
| M8B15 | D10 | `process/recovery_cycle.py` | `RecoveryCycle._run_from_messages` / `_run` | 71-510 | Sin marcas P4 ni P8-P13 (sólo P5, P6, P7). |
| M8B16 | D10 | `process/incremental_cycle.py` | (módulo) | 1-465 | Sin marcas `P{n} inicio/fin`. |
| M9B17 | D10 | `pipeline.py` | (orquestación) | 209-380 | P1, P2, P3, P14, P15, P16, P17 con timestamp+duración; el `extra` de I/O data está parcial. |
| M9B18 | C-13 | código activo (verificar) | (varios) | — | Buscar literales `Director (email no disponible)` / `(A definir por el Director)` (se confirmó ausente tras v7.3 A3.2; re-verificar). |
| M9B19 | C-14 | `generation/estado_generator.py` | `EstadoGenerator._secciones_g0_g1` | 1092-1094 | G0.A referencia `03_objetivo_proyecto.md` — confirmado presente ✓. |
| M9B20 | C-11 | `pipeline_d7.py` | `CicloD7._bucle_d7` | 697-760 | No contiene `_ciclo_w3` — confirmado ausente ✓. |
| M9B21 | C-12 | `pipeline_d7.py` | `CicloD7.generar_informe_incompletitud` | 533-617 | Presente ✓. |

**Nota:** los 14 bugs M0B0-M7B14 mencionados en el informe se expanden a esta tabla con 21 entradas para mapear cada decisión/criterio a su punto de intervención quirúrgica. Los marcadores `M{n}B{n}` son informativos; la trazabilidad canónica es por criterio C-01..C-14 (ver §10).

---

## 4. Cómo reproducirlo (Linux + Windows, NH29 P5+P6)

Todos los comandos usan rutas relativas a `/home/z/my-project` (o al workspace del agente CZAI en Windows) y son ejecutables en AMBOS entornos.

### R1 — Crítico no es subagente (D1 / C-01)

```bash
# Linux + Windows (PowerShell con grep alternativa Select-String, ver P5)
grep -nE "Crítico omitido|Formato OK.*omitido" contexto_zai/pipeline_w3.py
# esperado actual: 0 (ya limpio desde v7.2 F2)

grep -nE "_validar_resumen_critico_subagente|lanzar_subagente_critico|Task tool.*Crítico" contexto_zai/pipeline_w3.py
# esperado actual: 1 (la función existe pero NO lanza subagente — bug D1)

grep -nE "def _lanzar_subagente_critico|subagent_launch.*critico" contexto_zai/pipeline_w3.py
# esperado actual: 0 (falta la función que lanza el Crítico como subagente)
```

### R2 — Cascada crea pending tasks (D2 / C-02)

```bash
grep -nE "_persistir_pending_task_en_disco|_persistir_pending_task" contexto_zai/pipeline_cascada.py
# esperado actual: presencia (línea 164) — debe desaparecer o moverse a pipeline_w3.py

grep -nE "sólo acceso al LLM|solo acceso al LLM|cascada.*s[óo]lo.*LLM" contexto_zai/pipeline_cascada.py
# esperado actual: 0 — debe añadirse docstring
```

### R3 — Sin paralelización del W3 (D3 / C-03)

```bash
grep -nE "ThreadPoolExecutor|concurrent\.futures" contexto_zai/pipeline_w3.py contexto_zai/pipeline.py
# esperado actual: 0 en pipeline_w3.py y pipeline.py (sólo pipeline_cascada.py línea 1394)

grep -nE "def _lanzar_w3_paralelo|procesar_lote_w3_paralelo" contexto_zai/pipeline_w3.py contexto_zai/pipeline.py
# esperado actual: 0 — falta la función que lanza múltiples W3 en paralelo
```

### R4 — Placeholders pendiente_enriquecer_w3 (D4 / C-04)

```bash
grep -rnE "pendiente_enriquecer_w3" contexto_zai/ --include="*.py"
# esperado actual: 9 coincidencias (estado_generator.py 6, pipeline_archivos.py 1, pipeline_auditoria.py 2)
# esperado tras v7.5: 0 en código activo

grep -nE "No se identifican restricciones|No se identifican errores|esperar la siguiente instrucci|Proyecto sobre:|Objetivo derivado autom" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py
# esperado actual: en pipeline_auditoria.py (búsquedas) y pipeline_w3.py (rechazos)
# esperado tras v7.5: 0 en estado_generator.py y pipeline_archivos.py (los placeholders no se emiten)
```

### R5 — Auditoría de calidad (D5 / C-05)

```bash
grep -nE "def auditar_calidad" contexto_zai/pipeline_auditoria.py
# esperado actual: 1 (línea 280)
# esperado tras v7.5: 0 o reformulado a sólo existencia/estructura

grep -nE "placeholder|escape|calidad.*contenido" contexto_zai/pipeline_auditoria.py
# esperado actual: presencia (líneas 301, 315, 319, 324, 327, 349, 352, 355, 358)
# esperado tras v7.5: 0
```

### R6 — Daemon main() no dispara pipeline (D6 / C-06)

```bash
grep -nE "def main" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: 1 (línea 499) — sólo HTTP + bucle keep-alive

grep -nE "from contexto_zai.pipeline import run|pipeline\.run\(|ampliar_contexto\(" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: presencia (líneas 207, 310, 325, 344, 396, 402, 415, 428, 438, 455) — endpoints que lanzan pipeline

grep -nE "self\.path == \"/(ampliar-contexto|pipeline-run|collect-responses|generar-archivos|elegir-opcion-contexto)\"" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: 5 (líneas 131, 134, 139, 143, 150) — endpoints que lanzan pipeline por separado
# esperado tras v7.5: 0 o reformulados como camino 2 (sólo consulta, no ejecución)
```

### R7 — Daemon vigilancia proactiva (D8 / C-08)

```bash
grep -nE "vigilar|proactive|proactivamente|notify_agent|informar_carencia|_vigilar_workspace" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: 0
# esperado tras v7.5: presencia (≥1)
```

### R8 — Bundle sin motivo_fallo ni intentos (D9 / C-09)

```bash
grep -nE "motivo_fallo|intentos" contexto_zai/pipeline_cascada.py contexto_zai/pipeline_w3.py
# esperado actual: 0 (no se registran estos campos en el bundle de pending tasks)
# esperado tras v7.5: presencia (≥1) en pipeline_w3.py o pipeline_cascada.py
```

### R9 — Logger unificado (D10 / C-10)

```bash
grep -nE "RotatingFileHandler" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: 0 — debe añadirse

grep -nE "P[48]\s+(inicio|fin)|P9.*inicio|P1[0-3]\s+(inicio|fin)" contexto_zai/process/recovery_cycle.py
# esperado actual: 0 (sólo P5, P6, P7)
# esperado tras v7.5: presencia de P4 y P8-P13

grep -nE "P[0-9]+\s+(inicio|fin)" contexto_zai/process/incremental_cycle.py
# esperado actual: 0
# esperado tras v7.5: presencia (≥2)
```

### R10 — Criterios v7.3 mantenidos (C-11..C-14)

```bash
grep -nE "_ciclo_w3" contexto_zai/pipeline_d7.py
# esperado: 0 (C-11 ✓)

grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py
# esperado: presencia (línea 533, C-12 ✓)

grep -rnE "Director \(email no disponible\)|A definir por el Director" contexto_zai/ --include="*.py"
# esperado: 0 (C-13 — verificar; se confirmó limpio tras v7.3 A3.2)

grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py
# esperado: presencia (línea 1094, C-14 ✓)
```

### R11 — Compilación Python (sanidad, Linux + Windows)

```bash
# Linux
python3 -c "import py_compile; py_compile.compile('contexto_zai/mini-services/pipeline-daemon/index.py', doraise=True); py_compile.compile('contexto_zai/pipeline_w3.py', doraise=True); py_compile.compile('contexto_zai/pipeline_cascada.py', doraise=True); py_compile.compile('contexto_zai/pipeline_d7.py', doraise=True); py_compile.compile('contexto_zai/pipeline_auditoria.py', doraise=True); py_compile.compile('contexto_zai/generation/estado_generator.py', doraise=True); py_compile.compile('contexto_zai/process/recovery_cycle.py', doraise=True); py_compile.compile('contexto_zai/process/incremental_cycle.py', doraise=True); py_compile.compile('contexto_zai/pipeline.py', doraise=True); py_compile.compile('contexto_zai/pipeline_archivos.py', doraise=True); print('OK')"

# Windows (PowerShell)
python -c "import py_compile; [py_compile.compile(f'contexto_zai/{p}', doraise=True) for p in ['mini-services/pipeline-daemon/index.py','pipeline_w3.py','pipeline_cascada.py','pipeline_d7.py','pipeline_auditoria.py','generation/estado_generator.py','process/recovery_cycle.py','process/incremental_cycle.py','pipeline.py','pipeline_archivos.py']]; print('OK')"
```

---

## 5. Qué debe pasar después — los 14 criterios C-01..C-14 con comando verificable mecánico

Cada criterio se cita y se acompaña de su comando mecánico (catálogo cerrado: presencia, ausencia, test_existente, inventario). La trazabilidad GH-12 exige que cada C-01..C-14 esté citado al menos una vez en esta spec — todos lo están en §1, §2, §3, §5, §7, §9 y §10.

### C-01 (D1 — Crítico = subagente)
- **presencia** en `pipeline_w3.py`: código que lanza el Crítico como subagente (no auto-verificación del W3).
- **ausencia** en `pipeline_w3.py`: `Crítico omitido` o `Formato OK.*omitido` → 0.
- **test_existente**: test que verifica que el Crítico se lanza como subagente independiente → exit 0.

```bash
# presencia
grep -nE "def _lanzar_subagente_critico|Task\(tool=.*[Cc]r[ií]tico|lanzar_subagente.*critico" contexto_zai/pipeline_w3.py
# ausencia
grep -nE "Crítico omitido|Formato OK.*omitido" contexto_zai/pipeline_w3.py | wc -l  # → 0
# test_existente
python3 -m pytest contexto_zai/tests/test_critico_subagente_v75.py -v  # → exit 0
```

### C-02 (D2 — cascada = sólo LLM)
- **ausencia** en `pipeline_cascada.py`: `_persistir_pending_task` o `_nivel3_subagentes` publicando tasks → 0.
- **presencia** en `pipeline_w3.py`: código que crea pending_tasks tras 5 iteraciones fallidas → 1.
- **presencia** en `pipeline_cascada.py`: docstring/comentario "sólo acceso al LLM" → 1.
- **test_existente**: test que lanza una tarea, ejecuta el ciclo W3 con cada nivel de la cascada y verifica que la misma tarea se procesa en todos los niveles → exit 0.

```bash
# ausencia
grep -nE "def _persistir_pending_task_en_disco|def _persistir_pending_task" contexto_zai/pipeline_cascada.py | wc -l  # → 0
grep -nE "self\._pending_tasks\.append|_pending_tasks\s*=\s*\[\]" contexto_zai/pipeline_cascada.py | wc -l  # → 0
# presencia (W3 crea pending tasks)
grep -nE "def _crear_pending_task|_persistir_pending_task_bundle|MAX_ITER_W3.*pending" contexto_zai/pipeline_w3.py  # → ≥1
# presencia (docstring)
grep -nE "s[óo]lo acceso al LLM|cascada.*s[óo]lo.*LLM" contexto_zai/pipeline_cascada.py  # → ≥1
# test_existente
python3 -m pytest contexto_zai/tests/test_cascada_solo_llm_v75.py -v  # → exit 0
```

### C-03 (D3 — paralelización del W3)
- **presencia** en `pipeline_w3.py` o `pipeline.py`: código que lanza múltiples W3 en paralelo (`ThreadPoolExecutor` o similar) → 1.
- **test_existente**: el test de C-02 lanzado para dos tareas a la vez → exit 0.

```bash
grep -nE "ThreadPoolExecutor|concurrent\.futures" contexto_zai/pipeline_w3.py contexto_zai/pipeline.py  # → ≥1
python3 -m pytest contexto_zai/tests/test_w3_paralelo_v75.py -v  # → exit 0
```

### C-04 (D4 — sin regex/placeholder para tareas de LLM)
- **ausencia** en `generation/estado_generator.py`: `pendiente_enriquecer_w3` → 0.
- **ausencia** en `generation/estado_generator.py`: regex fallback para D4/A3/A4 cuando W3 está disponible → 0.
- **ausencia** en código activo: `No se identifican restricciones`, `No se identifican errores`, `esperar la siguiente instrucción`, `Proyecto sobre:`, `Objetivo derivado automáticamente` → 0 (en `estado_generator.py` y `pipeline_archivos.py`).
- **presencia** en `generation/estado_generator.py`: D4/A3/A4 generados exclusivamente por W3 → 1.

```bash
# ausencia marcador
grep -rnE "pendiente_enriquequer_w3" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py | wc -l  # → 0
# ausencia literales placeholders
grep -rnE "No se identifican restricciones|No se identifican errores|esperar la siguiente instrucci|Proyecto sobre:|Objetivo derivado autom" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py | wc -l  # → 0
# presencia W3
grep -nE "from contexto_zai\.pipeline_w3 import CicloW3|ejecutar_subagente_generacion" contexto_zai/generation/estado_generator.py  # → ≥1
```

### C-05 (D5 — auditoría = sólo completitud)
- **ausencia** en `pipeline_auditoria.py`: `auditar_calidad` como función que verifica contenido semántico → 0.
- **presencia** en `pipeline_auditoria.py`: auditoría sólo verifica existencia y estructura → 1.

```bash
# ausencia (auditar_calidad eliminada o simplificada)
grep -nE "def auditar_calidad" contexto_zai/pipeline_auditoria.py | wc -l  # → 0 o reformulado
grep -nE "placeholder|escape|calidad.*contenido" contexto_zai/pipeline_auditoria.py | wc -l  # → 0
# presencia (sólo existencia/estructura)
grep -nE "def auditar_completitud|exists\(\)|is_file\(\)" contexto_zai/pipeline_auditoria.py  # → ≥1
```

### C-06 (D6 — dos caminos en el daemon)
- **presencia** en `mini-services/pipeline-daemon/index.py`: `main()` invoca el pipeline (camino 1) → 1.
- **presencia** en `mini-services/pipeline-daemon/index.py`: endpoints para que el agente busque y reciba información (camino 2) → 1.
- **ausencia** en `mini-services/pipeline-daemon/index.py`: endpoints que lanzan partes del pipeline por separado → 0.
- **test_existente**: test que verifica `main()` dispara el pipeline → exit 0.

```bash
# presencia (camino 1: main invoca pipeline)
grep -nE "def main|from contexto_zai\.pipeline import run|pipeline\.run\(" contexto_zai/mini-services/pipeline-daemon/index.py  # main + pipeline.run en main()
# presencia (camino 2: acceso del agente — /health, /status, /pending-tasks, /contexto, /carencias)
grep -nE "self\.path == \"/(health|status|pending-tasks|contexto|carencias)\"" contexto_zai/mini-services/pipeline-daemon/index.py  # ≥1
# ausencia (endpoints que lanzan pipeline por separado)
grep -nE "self\.path == \"/(ampliar-contexto|pipeline-run|collect-responses|generar-archivos|elegir-opcion-contexto)\"" contexto_zai/mini-services/pipeline-daemon/index.py | wc -l  # → 0 o reformulados como camino 2
# test_existente
python3 -m pytest contexto_zai/tests/test_daemon_dos_caminos_v75.py -v  # → exit 0
```

### C-07 (D7 — pending tasks por W3)
- **ausencia** en `mini-services/pipeline-daemon/index.py`: endpoint `/despachar-pending-tasks` → 0.
- **presencia** en `pipeline_w3.py` o `pipeline_archivos.py`: el W3 resuelve pending tasks durante el pipeline → 1.
- **presencia** en `pipeline_d7.py`: el D7 como último paso del pipeline antes del agente → 1.
- **test_existente** (compartido con C-09): test que genera una pending task con bundle completo, el W3 la captura, la ejecuta completamente lanzando la cascada y valida su terminación → exit 0.

```bash
# ausencia endpoint
grep -nE "/despachar-pending-tasks" contexto_zai/mini-services/pipeline-daemon/index.py | wc -l  # → 0
# presencia W3 resuelve pending
grep -nE "def _resolver_pending_task|resolver_pending_tasks_during_pipeline" contexto_zai/pipeline_w3.py contexto_zai/pipeline_archivos.py  # ≥1
# presencia D7 último paso
grep -nE "class CicloD7|def _bucle_d7\b" contexto_zai/pipeline_d7.py  # ≥1
# test_existente (compartido C-09)
python3 -m pytest contexto_zai/tests/test_w3_resuelve_pending_bundle_v75.py -v  # → exit 0
```

### C-08 (D8 — daemon vigilancia)
- **presencia** en `mini-services/pipeline-daemon/index.py`: código que proactivamente informa al agente cuando hay carencias → 1.
- **test_existente**: test que verifica el daemon notifica carencias al agente → exit 0.

```bash
grep -nE "vigilar|notify_agent|informar_carencia|_vigilar_workspace|carencias" contexto_zai/mini-services/pipeline-daemon/index.py  # ≥1
python3 -m pytest contexto_zai/tests/test_daemon_vigilancia_v75.py -v  # → exit 0
```

### C-09 (D9 — bundle completo)
- **presencia** en `pipeline_w3.py` o `pipeline_cascada.py`: pending tasks incluyen `motivo_fallo` y `intentos` → 1.
- **test_existente** (compartido con C-07): el mismo test que C-07 → exit 0.

```bash
grep -nE "motivo_fallo|intentos" contexto_zai/pipeline_w3.py contexto_zai/pipeline_cascada.py  # ≥1
python3 -m pytest contexto_zai/tests/test_w3_resuelve_pending_bundle_v75.py -v  # → exit 0
```

### C-10 (D10 — logger unificado)
- **presencia** en `pipeline.py`: todas las marcas `P{n} fin` incluyen datos de salida (`extra` no vacío) → 1.
- **presencia** en `process/recovery_cycle.py`: marcas P4, P8-P13 con inicio/fin → 1.
- **presencia** en `process/incremental_cycle.py`: patrón `P{n} inicio/fin` → 1.
- **presencia** en `mini-services/pipeline-daemon/index.py`: `RotatingFileHandler` → 1.
- **test_existente**: test que verifica el formato del log (módulo, función, I/O data, timestamp, duración) → exit 0.

```bash
# presencia pipeline.py con I/O data en P{n} fin
grep -nE "P[0-9]+ fin .* (extra|datos_entrada|datos_salida|resultado=OK|resultado=FALLO)" contexto_zai/pipeline.py  # ≥1
# presencia recovery_cycle P4 + P8-P13
grep -nE "P4 (inicio|fin)|P(8|9|10|11|12|13) (inicio|fin)" contexto_zai/process/recovery_cycle.py  # ≥1
# presencia incremental_cycle P{n}
grep -nE "P[0-9]+ (inicio|fin)" contexto_zai/process/incremental_cycle.py  # ≥2
# presencia RotatingFileHandler
grep -nE "RotatingFileHandler|from logging\.handlers import RotatingFileHandler" contexto_zai/mini-services/pipeline-daemon/index.py  # ≥1
# test_existente
python3 -m pytest contexto_zai/tests/test_log_unificado_p1_p19_v75.py -v  # → exit 0
```

### C-11 (mantiene v7.3 A4.1 — D7 no re-lanza W3)
- **ausencia** en `pipeline_d7.py`: `_ciclo_w3` → 0.

```bash
grep -nE "_ciclo_w3" contexto_zai/pipeline_d7.py | wc -l  # → 0
```

### C-12 (mantiene v7.3 A4.3 — D7 informe de incompletitud)
- **presencia** en `pipeline_d7.py`: `generar_informe_incompletitud` → 1.

```bash
grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py  # ≥1
```

### C-13 (mantiene v7.3 A3.2 — datos del Director por código)
- **ausencia** en código activo: `Director (email no disponible)`, `(A definir por el Director)` → 0.

```bash
grep -rnE "Director \(email no disponible\)|A definir por el Director" contexto_zai/ --include="*.py" | wc -l  # → 0
```

### C-14 (mantiene v7.3 A3.3 — sin duplicación 00/03)
- **presencia** en `generation/estado_generator.py`: G0.A referencia a `03_objetivo_proyecto.md` → 1.

```bash
grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py  # ≥1
```

---

## 6. Qué NO se toca (factor 6 de protección, NH6)

Los siguientes elementos son **grafos internos protegidos** — no se modifican fuera de su intervención quirúrgica concreta (declarada en §7):

| Elemento | Archivo | Por qué no se toca |
|---|---|---|
| Grafo de cascada N1→N2→N3 | `pipeline_cascada.py` (clase `CascadaAccesoLLM` orquestación general) | Es el mecanismo de acceso al LLM. D2 sólo retira la creación de pending tasks; el flujo N1→N2→N3 se mantiene. |
| `CicloW3._ciclo_w3` | `pipeline_w3.py` línea 748 | Método central del W3. D1/D2/D3 tocan los alrededores (lanzar subagente Crítico, crear pending task, paralelizar), no el cuerpo del bucle. |
| `CicloD7._bucle_d7` / `_bucle_d7_completitud` | `pipeline_d7.py` líneas 162, 697 | Terminación del pipeline. C-11 exige ausencia de `_ciclo_w3`; C-12 exige `generar_informe_incompletitud`. El bucle D7 se mantiene. |
| 4 archivos de recuperación | `00_estado_actual.md`, `01_indice_recuperacion.md`, `02_decisiones_clave.md`, `03_objetivo_proyecto.md` | Semántica inalterable. Sólo cambian los generadores (`estado_generator.py`, `indice_generator.py`, `decisiones_generator.py`). |
| Pipeline como grafo secuencial P1-P19 | `pipeline.py` | No se introducen pasos paralelos fuera del W3 (D3 paraleliza W3, no el pipeline). |
| Abstracción `platforms/` | `platforms/__init__.py`, `platforms/interfaces.py`, `platforms/zai/` | Portabilidad NH29 ya materializada. |
| `RotatingFileHandler` existente | `mini-services-externos/pipeline-daemon/index.py` | Ya existe; D10 lo añade al daemon activo `mini-services/pipeline-daemon/index.py`. |
| `subagents/launcher.py`, `subagents/_task_bridge.py` | `subagents/` | Launcher de subagentes — D1/D3 lo usan, no lo modifican. |
| `process/orchestrator.py` (4 opciones del Flujo 3) | `process/orchestrator.py` | Ya devuelve 4 opciones desde v7.2 F7. |
| `models.py` | `models.py` | Modelos Pydantic inalterables. |
| `pipeline_archivos.py` (4 generadores de archivos) | `pipeline_archivos.py` (excepto línea 231) | D4 toca sólo la línea 231 (placeholder `pendiente_enriquecer_w3:norte`); el resto no. |
| `pipeline_auditoria.auditar_bloques` / `auditar_metadata` | `pipeline_auditoria.py` líneas 202, 239 | D5 sólo toca `auditar_calidad` y `auditar_completitud` (líneas 280, 403). |

**Regla NH6:** cualquier modificación fuera de la intervención quirúrgica declarada en §7 se considera violación del factor 6 y bloquea el paso a P.

---

## 7. Alcance por archivos (tabla con archivos tocables por módulo, marcadores de líneas quirúrgicas)

| Módulo (orden §9) | Archivo | Líneas quirúrgicas | Decisión / Criterio | Cambio |
|---|---|---|---|---|
| 1. PipelineDaemonServer | `mini-services/pipeline-daemon/index.py` | 50-55 (logging), 58-171 (Handler), 499-525 (main) | D6 / C-06, D8 / C-08, D10 / C-10 | `main()` invoca pipeline (camino 1); reformular endpoints como camino 2; vigilar y notificar carencias; `RotatingFileHandler`. |
| 2. CascadaAccesoLLM | `pipeline_cascada.py` | 164-245 (`_persistir_pending_task_en_disco`), 815-1060 (`_nivel3_subagentes`), docstring módulo | D2 / C-02, D9 / C-09 | Eliminar/mover `_persistir_pending_task_en_disco` a `pipeline_w3.py`; añadir docstring "sólo acceso al LLM"; enriquecer bundle (si queda alguna pending task transitoria) con `motivo_fallo`+`intentos`. |
| 3. CicloW3 | `pipeline_w3.py` | 180-307 (`_validar_resumen_critico_subagente`), 428-535 (`ejecutar_subagente_generacion`), 586-595 (publicar pending tras MAX_ITER_W3), 748+ (`_ciclo_w3` periferia) | D1 / C-01, D2 / C-02, D3 / C-03, D7 / C-07, D9 / C-09 | Lanzar Crítico como subagente (no LLM directo); crear pending tasks con bundle completo tras 5 iteraciones; paralelizar múltiples W3 con `ThreadPoolExecutor`; resolver pending tasks durante el pipeline. **`_ciclo_w3` cuerpo intacto (factor 6).** |
| 4. EstadoGenerator | `generation/estado_generator.py` | 409-431 (caer a regex), 461-465 (`pendiente_enriquecer_w3:d4`), 742-745 (`pendiente_enriquecer_w3:a3`), 1059-1066 (`pendiente_enriquecer_w3:a4`), 1092-1094 (G0.A ref 03 — **NO tocar, C-14**) | D4 / C-04, C-14 (preservar) | Eliminar placeholders `pendiente_enriquecer_w3`; D4/A3/A4 exclusivamente por W3; eliminar caída a regex cuando hay launcher. **Línea 1094 (ref 03) NO se toca.** |
| 4b. ArchivosGenerator | `pipeline_archivos.py` | 231 (`pendiente_enriquecer_w3:norte`) | D4 / C-04 | Eliminar el placeholder `pendiente_enriquequer_w3:norte`. Resto del archivo intacto. |
| 5. AuditorWorkspace | `pipeline_auditoria.py` | 280-360 (`auditar_calidad`), 403-460 (`auditar_completitud`), 464-720 (`auditar_workspace_completo`), 703-714 (mapeo `auditar_calidad`) | D5 / C-05 | Eliminar `auditar_calidad` o simplificar a verificación de existencia/estructura; `auditar_completitud` ya no delega a `auditar_calidad`; eliminar búsquedas de placeholders (líneas 301, 315, 319, 324, 327, 349, 352, 355, 358). |
| 6. RecoveryCycle | `process/recovery_cycle.py` | 71-510 (métodos `_run` / `_run_from_messages`) | D10 / C-10 | Añadir marcas P4 inicio/fin y P8-P13 inicio/fin con timestamp+duración+I/O data (mismo formato que P5/P6/P7 ya existentes). |
| 6b. IncrementalCycle | `process/incremental_cycle.py` | 1-465 (módulo completo) | D10 / C-10 | Añadir marcas `P{n} inicio/fin` con mismo formato que `recovery_cycle.py` y `pipeline.py`. |
| 7. pipeline.py | `pipeline.py` | 209-380 (P1, P2, P3, P14-P17 inicio/fin) | D10 / C-10 | Asegurar que TODAS las marcas `P{n} fin` incluyen I/O data (`extra` no vacío: datos_entrada + datos_salida). |

**Total: 9 archivos Python modificados, 0 archivos nuevos (los tests de C-01..C-10 se crean en `contexto_zai/tests/` pero son parte de la fase P/I, no de la spec).**

---

## 8. Portabilidad dual NH29 (checklist P1-P6, viaja SIEMPRE dentro del ítem c)

- [x] **[P1]** Imports sin rutas absolutas ni dependencias exclusivas de un solo entorno.
  - Verificación: `grep -rnE "^import\s+/|^from\s+/" contexto_zai/ --include="*.py"` → 0.
  - Excepción conocida y aceptada: `mini-services/pipeline-daemon/index.py` línea 42 `sys.path.insert(0, "/home/z/my-project")` — **propuesta de re-conciliación C1.1 (ver §11)** para sustituir por `Path(__file__).resolve().parents[3]`.
- [x] **[P2]** Rutas relativas a la raíz del proyecto; separadores portables (`pathlib.Path`).
  - Verificación: `grep -rnE "os\.path\.join\(|\"\\\\\"" contexto_zai/ --include="*.py" | grep -v "platforms/"` → 0 o justificado.
  - `pathlib.Path` ya es el estándar en el código activo (`pipeline_cascada.py`, `pipeline_w3.py`, `pipeline_d7.py`, etc.).
- [x] **[P3]** Textos y código en UTF-8 sin BOM; escrituras con `encoding="utf-8"` declarada.
  - Verificación: `grep -rnE "\.write_text\(|\.read_text\(|open\(" contexto_zai/ --include="*.py" | grep -v "encoding="` → 0 o justificado (e.g., `open(..., "rb")` para binarios).
  - Patrón ya presente: `path.read_text(encoding="utf-8")` en `pipeline_auditoria.py` línea 474.
- [x] **[P4]** Fines de línea LF.
  - Verificación: `file contexto_zai/mini-services/pipeline-daemon/index.py` → "ASCII text" o "UTF-8 Unicode text" (sin "with CRLF line terminators").
  - El editor del sandbox escribe LF por defecto; `.gitattributes` no fuerza CRLF.
- [x] **[P5]** Sentencias de prueba y tests del baremo ejecutables en AMBOS entornos (Linux + Windows).
  - Verificación: `python3 -m pytest contexto_zai/tests/test_*_v75.py -v` en Linux + `python -m pytest contexto_zai/tests/test_*_v75.py -v` en Windows PowerShell.
  - Equivalentes de grep en Windows: `Select-String -Path contexto_zai/pipeline_w3.py -Pattern "Crítico omitido"`.
- [x] **[P6]** Ningún comando del baremo que solo exista en uno de los dos entornos.
  - Verificación: revisión manual de §4, §5, §10 — todos los comandos usan `grep` (disponible vía `Select-String` en PowerShell o `findstr` en cmd) o `python3`/`python` (intercambiables).
  - Excepción: `curl` (disponible en Windows 10+ como `curl.exe`, no como alias de `Invoke-WebRequest`). Para portabilidad estricta, usar `python3 -c "import urllib.request; ..."`.

---

## 9. Orden de ataque por módulo (los 7 módulos en orden conciliado)

El orden es el conciliado en el informe de conciliación v7.5 §7:

| # | Módulo | Archivo principal | Decisiones que cierra | Criterios que verifica |
|---|---|---|---|---|
| 1 | `PipelineDaemonServer` | `mini-services/pipeline-daemon/index.py` | D6, D8, D10 (parcial) | C-06, C-08, C-10 (RotatingFileHandler) |
| 2 | `CascadaAccesoLLM` | `pipeline_cascada.py` | D2, D9 (parcial) | C-02, C-09 (parcial) |
| 3 | `CicloW3` | `pipeline_w3.py` | D1, D2 (parcial), D3, D7, D9 | C-01, C-02 (parcial), C-03, C-07, C-09 |
| 4 | `EstadoGenerator` (+ `pipeline_archivos.py`) | `generation/estado_generator.py`, `pipeline_archivos.py` | D4, C-14 (preservar) | C-04, C-14 |
| 5 | `AuditorWorkspace` | `pipeline_auditoria.py` | D5 | C-05 |
| 6 | `RecoveryCycle` + `IncrementalCycle` | `process/recovery_cycle.py`, `process/incremental_cycle.py` | D10 (parcial) | C-10 (P4, P8-P13, P{n} incremental) |
| 7 | `pipeline.py` (ContextoPipeline) | `pipeline.py` | D10 (cierre) | C-10 (I/O data en P{n} fin) |

**Justificación del orden:**
1. **Daemon primero:** porque D6 (dos caminos) y D8 (vigilancia) definen la frontera agente-daemon que los demás módulos respetan.
2. **Cascada antes que W3:** porque D2 retira de la cascada la creación de pending tasks; el W3 debe asumirlas (D2 parcial en W3).
3. **W3 antes que EstadoGenerator:** porque D4 elimina placeholders en EstadoGenerator; el W3 debe estar listo para generar D4/A3/A4 sin caída a regex.
4. **EstadoGenerator antes que AuditorWorkspace:** porque D5 elimina `auditar_calidad` que busca placeholders de EstadoGenerator; si quedan placeholders, la auditoría debe ya no buscarlos (D5).
5. **AuditorWorkspace antes que RecoveryCycle/IncrementalCycle:** porque el logger unificado (D10) es ortogonal a la auditoría pero debe respetar sus emisiones.
6. **RecoveryCycle + IncrementalCycle antes que pipeline.py:** porque pipeline.py orquesta los ciclos; sus marcas P{n} fin deben propagar el I/O data de los ciclos.
7. **pipeline.py último:** cierre del logger unificado (D10) — todas las marcas P1-P19 con I/O data.

---

## 10. Criterios de aceptación verificables (tabla con los 14 criterios C-01..C-14 + comando mecánico)

| Criterio | Decisión | Tipo | Verificación mecánica (Linux + Windows) | Esperado |
|---|---|---|---|---|
| **C-01** | D1 — Crítico=subagente | presencia + ausencia + test_existente | `grep -nE "def _lanzar_subagente_critico\|Task\(tool=.*[Cc]r[ií]tico" contexto_zai/pipeline_w3.py` (≥1); `grep -nE "Crítico omitido\|Formato OK.*omitido" contexto_zai/pipeline_w3.py \| wc -l` (=0); `python3 -m pytest contexto_zai/tests/test_critico_subagente_v75.py -v` (exit 0) | 3 checks |
| **C-02** | D2 — cascada=sólo LLM | ausencia + presencia + presencia + test_existente | `grep -nE "def _persistir_pending_task_en_disco\|def _persistir_pending_task" contexto_zai/pipeline_cascada.py \| wc -l` (=0); `grep -nE "def _crear_pending_task\|_persistir_pending_task_bundle" contexto_zai/pipeline_w3.py` (≥1); `grep -nE "s[óo]lo acceso al LLM\|cascada.*s[óo]lo.*LLM" contexto_zai/pipeline_cascada.py` (≥1); `python3 -m pytest contexto_zai/tests/test_cascada_solo_llm_v75.py -v` (exit 0) | 4 checks |
| **C-03** | D3 — paralelización W3 | presencia + test_existente | `grep -nE "ThreadPoolExecutor\|concurrent\.futures" contexto_zai/pipeline_w3.py contexto_zai/pipeline.py` (≥1); `python3 -m pytest contexto_zai/tests/test_w3_paralelo_v75.py -v` (exit 0) | 2 checks |
| **C-04** | D4 — sin regex/placeholder LLM | ausencia + ausencia + ausencia + presencia | `grep -rnE "pendiente_enriquecer_w3" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py \| wc -l` (=0); `grep -rnE "No se identifican restricciones\|No se identifican errores\|esperar la siguiente instrucci\|Proyecto sobre:\|Objetivo derivado autom" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py \| wc -l` (=0); `grep -nE "from contexto_zai\.pipeline_w3 import CicloW3\|ejecutar_subagente_generacion" contexto_zai/generation/estado_generator.py` (≥1) | 4 checks |
| **C-05** | D5 — auditoría=completitud | ausencia + presencia | `grep -nE "def auditar_calidad" contexto_zai/pipeline_auditoria.py \| wc -l` (=0 o reformulado); `grep -nE "placeholder\|escape\|calidad.*contenido" contexto_zai/pipeline_auditoria.py \| wc -l` (=0); `grep -nE "def auditar_completitud\|exists\(\)\|is_file\(\)" contexto_zai/pipeline_auditoria.py` (≥1) | 2 checks |
| **C-06** | D6 — dos caminos daemon | presencia + presencia + ausencia + test_existente | `grep -nE "def main\|from contexto_zai\.pipeline import run\|pipeline\.run\(" contexto_zai/mini-services/pipeline-daemon/index.py` (main + pipeline.run en main); `grep -nE 'self\.path == "/(health\|status\|pending-tasks\|contexto\|carencias)"' contexto_zai/mini-services/pipeline-daemon/index.py` (≥1); `grep -nE 'self\.path == "/(ampliar-contexto\|pipeline-run\|collect-responses\|generar-archivos\|elegir-opcion-contexto)"' contexto_zai/mini-services/pipeline-daemon/index.py \| wc -l` (=0 o reformulados); `python3 -m pytest contexto_zai/tests/test_daemon_dos_caminos_v75.py -v` (exit 0) | 4 checks |
| **C-07** | D7 — pending tasks por W3 | ausencia + presencia + presencia + test_existente (compartido C-09) | `grep -nE "/despachar-pending-tasks" contexto_zai/mini-services/pipeline-daemon/index.py \| wc -l` (=0); `grep -nE "def _resolver_pending_task\|resolver_pending_tasks_during_pipeline" contexto_zai/pipeline_w3.py contexto_zai/pipeline_archivos.py` (≥1); `grep -nE "class CicloD7\|def _bucle_d7\b" contexto_zai/pipeline_d7.py` (≥1); `python3 -m pytest contexto_zai/tests/test_w3_resuelve_pending_bundle_v75.py -v` (exit 0) | 4 checks |
| **C-08** | D8 — daemon vigilancia | presencia + test_existente | `grep -nE "vigilar\|notify_agent\|informar_carencia\|_vigilar_workspace\|carencias" contexto_zai/mini-services/pipeline-daemon/index.py` (≥1); `python3 -m pytest contexto_zai/tests/test_daemon_vigilancia_v75.py -v` (exit 0) | 2 checks |
| **C-09** | D9 — bundle completo | presencia + test_existente (compartido C-07) | `grep -nE "motivo_fallo\|intentos" contexto_zai/pipeline_w3.py contexto_zai/pipeline_cascada.py` (≥1); `python3 -m pytest contexto_zai/tests/test_w3_resuelve_pending_bundle_v75.py -v` (exit 0) | 2 checks |
| **C-10** | D10 — logger unificado | presencia + presencia + presencia + presencia + test_existente | `grep -nE "P[0-9]+ fin .* (extra\|datos_entrada\|datos_salida\|resultado=OK\|resultado=FALLO)" contexto_zai/pipeline.py` (≥1); `grep -nE "P4 (inicio\|fin)\|P(8\|9\|10\|11\|12\|13) (inicio\|fin)" contexto_zai/process/recovery_cycle.py` (≥1); `grep -nE "P[0-9]+ (inicio\|fin)" contexto_zai/process/incremental_cycle.py` (≥2); `grep -nE "RotatingFileHandler\|from logging\.handlers import RotatingFileHandler" contexto_zai/mini-services/pipeline-daemon/index.py` (≥1); `python3 -m pytest contexto_zai/tests/test_log_unificado_p1_p19_v75.py -v` (exit 0) | 5 checks |
| **C-11** | D7 no re-lanza W3 (v7.3 A4.1) | ausencia | `grep -nE "_ciclo_w3" contexto_zai/pipeline_d7.py \| wc -l` (=0) | 1 check |
| **C-12** | D7 informe incompletitud (v7.3 A4.3) | presencia | `grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py` (≥1) | 1 check |
| **C-13** | Datos Director por código (v7.3 A3.2) | ausencia | `grep -rnE "Director \(email no disponible\)\|A definir por el Director" contexto_zai/ --include="*.py" \| wc -l` (=0) | 1 check |
| **C-14** | Sin duplicación 00/03 (v7.3 A3.3) | presencia | `grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py` (≥1) | 1 check |

**Total: 14 criterios, 36 checks en catálogo cerrado (presencia, ausencia, test_existente, inventario).**

---

## 11. Propuestas de re-conciliación (C1) detectadas

Estas propuestas NO se implementan en v7.5 (NH18: parche quirúrgico sobre lo conciliado). Se explican para que el Crítico las valore en el siguiente ciclo C.

### C1.1 — `sys.path.insert(0, "/home/z/my-project")` en el daemon (NH21 + NH29)

- **Detección:** `mini-services/pipeline-daemon/index.py` línea 42 contiene `sys.path.insert(0, "/home/z/my-project")` — literal de ruta absoluta (NH21) y no portable a Windows (NH29 P1).
- **Impacto:** el daemon no arranca si el proyecto no vive en `/home/z/my-project` (típico en Windows: `C:\Users\...\my-project`).
- **Propuesta:** sustituir por `sys.path.insert(0, str(Path(__file__).resolve().parents[3]))` (sube 3 niveles desde `mini-services/pipeline-daemon/index.py` hasta la raíz del proyecto).
- **Alcance:** 1 línea quirúrgica en `mini-services/pipeline-daemon/index.py` línea 42.
- **No se implementa en v7.5** porque no está en el informe de conciliación (D1-D10 no lo mencionan). Se deja para re-conciliación.

### C1.2 — `process/orchestrator.py` y la auditoría inicial (D8 vs v7.3 A5)

- **Detección:** D8 (daemon vigila y notifica carencias al agente) solapa parcialmente con v7.3 A5 (auditoría inicial comunica fallo al usuario). El informe v7.5 no aclara si D8 reemplaza o complementa A5.
- **Impacto:** si D8 reemplaza A5, `process/orchestrator.py` (factor 6 parcial) debe tocarse; si lo complementa, el daemon notifica al agente (D8) y `orchestrator` notifica al usuario (A5) — coexisten.
- **Propuesta:** aclarar en la próxima conciliación si D8 complementa o reemplaza A5. Mientras tanto, esta spec asume **complementa** (D8 vigila y notifica al agente; A5 sigue notificando al usuario en la auditoría inicial del pipeline).
- **No se implementa en v7.5** porque el informe no resuelve el solape.

### C1.3 — Tests `test_*_v75.py` no existen aún (fase P)

- **Detección:** los criterios C-01..C-10 incluyen `test_existente` con nombres `test_*_v75.py` que aún no existen en `contexto_zai/tests/`.
- **Impacto:** los checks `test_existente` fallarán hasta que la fase P cree los tests.
- **Propuesta:** esta spec los declara como criterios de aceptación; la fase P debe crearlos como primer paso del plan. El motor v1.9.0 GH-12 debe aceptar `test_existente` con `expected=exit 0` sólo tras la fase P; antes, el check es `inventario` (presencia del archivo de test).
- **No se implementa en v7.5** porque la fase E no crea tests (sólo los declara).

### C1.4 — `/ampliar-contexto` y backward-compat (D6)

- **Detección:** D6 dice "los endpoints actuales que lanzan partes del pipeline (`/ampliar-contexto`, `/generar-archivos`, `/pipeline-run`, `/despachar-pending-tasks`) se revisan: los que son del camino 1 se integran en el pipeline; los que son del camino 2 se conservan como acceso del agente". v7.4 declaró `/ampliar-contexto` como backward-compatible.
- **Impacto:** si `/ampliar-contexto` se elimina (camino 1 integrado en `main()`), se rompe backward-compat declarada en v7.4. Si se conserva, ¿es camino 2 (acceso del agente) o camino 1 (lanza pipeline)?
- **Propuesta:** aclarar en la próxima conciliación. Mientras tanto, esta spec asume que `/ampliar-contexto` se conserva como camino 2 (sólo consulta de metadatos del workspace, no ejecuta `ampliar_contexto()` directamente); la ejecución se hace vía `main()`.
- **No se implementa en v7.5** porque el informe no resuelve el conflicto.

---

## 12. Barrido anti-retirados (verificación NH25 + GH-07)

Notaciones retiradas que deben tener 0 coincidencias en código activo tras v7.5:

| Notación retirada | Origen (conciliación) | Verificación | Esperado |
|---|---|---|---|
| `pendiente_enriquecer_w3` | D4 (retira v7.2 items 5+6) | `grep -rnE "pendiente_enriquequer_w3" contexto_zai/ --include="*.py" \| wc -l` | 0 |
| `Crítico omitido` / `Formato OK.*omitido` | D1 (retira v7.2 Invariante 2) | `grep -rnE "Crítico omitido\|Formato OK.*omitido" contexto_zai/ --include="*.py" \| wc -l` | 0 |
| `No se identifican restricciones explícitas` | D4 (placeholder) | `grep -rnE "No se identifican restricciones" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py \| wc -l` | 0 |
| `No se identifican errores abiertos` | D4 (placeholder) | `grep -rnE "No se identifican errores" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py \| wc -l` | 0 |
| `esperar la siguiente instrucción del Director` | D4 (placeholder) | `grep -rnE "esperar la siguiente instrucci" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py \| wc -l` | 0 |
| `Proyecto sobre:` | D4 (placeholder) | `grep -rnE "Proyecto sobre:" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py \| wc -l` | 0 |
| `Objetivo derivado automáticamente` | D4 (placeholder legacy) | `grep -rnE "Objetivo derivado autom" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py \| wc -l` | 0 |
| `Director (email no disponible)` | C-13 (mantiene v7.3 A3.2) | `grep -rnE "Director \(email no disponible\)" contexto_zai/ --include="*.py" \| wc -l` | 0 |
| `(A definir por el Director)` | C-13 (mantiene v7.3 A3.2) | `grep -rnE "A definir por el Director" contexto_zai/ --include="*.py" \| wc -l` | 0 |
| `_persistir_pending_task_en_disco` en `pipeline_cascada.py` | D2 (cascada no crea pending tasks) | `grep -nE "def _persistir_pending_task_en_disco\|def _persistir_pending_task" contexto_zai/pipeline_cascada.py \| wc -l` | 0 |
| `auditar_calidad` como función de contenido semántico | D5 | `grep -nE "def auditar_calidad" contexto_zai/pipeline_auditoria.py \| wc -l` | 0 o reformulado |
| `/despachar-pending-tasks` endpoint | D7 (no existe y no se crea) | `grep -nE "/despachar-pending-tasks" contexto_zai/mini-services/pipeline-daemon/index.py \| wc -l` | 0 |

**Excepciones justificadas (no se retiran):**
- Los rechazos placeholder en `pipeline_w3.py` líneas 322-395 (`if "Proyecto sobre:" in r: return False, ...`) son **defensas del Crítico subagente**, no emisiones de placeholder. Se mantienen como mecanismo de seguridad: si el LLM (pese a todo) devuelve un placeholder, el Crítico lo rechaza y la tarea pasa a pending task.
- Las búsquedas de placeholder en `pipeline_auditoria.py` líneas 314-359 se retiran con D5 (la auditoría ya no busca contenido semántico).

---

## 13. Cierre

Esta spec v7.5 cierra las 10 decisiones D1-D10 y los 4 criterios C-11..C-14 del informe de conciliación v7.5, sin tocar el factor 6 (§6). Los 14 criterios C-01..C-14 están citados en §1, §2, §3, §5, §7, §9 y §10 (trazabilidad GH-12). El baremo abarcador (§e del prompt) se cumple:

1. **Cita todos los criterios C-01..C-14** — ✓ (§5, §10, §11, §12).
2. **Los 13 factores** de la E respondidos — ✓ (§2).
3. **Alcance por archivos** declarado — ✓ (§7).
4. **Criterios de aceptación verificables** con comando mecánico — ✓ (§5, §10).
5. **Factor 6 declarado explícitamente** — ✓ (§6).
6. **Portabilidad dual NH29** checklist P1-P6 — ✓ (§8).
7. **Barrido anti-retirados** — ✓ (§12).
8. **Orden de ataque por módulo** — ✓ (§9).

**Pasa a la valoración del Crítico (el agente).**

**Fin de la spec v7.5.**
