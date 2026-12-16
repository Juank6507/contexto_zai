# Plan v7.5 — Reestructuración arquitectónica del daemon y W3

**Versión:** 7.5
**Fecha:** 2026-12-05
**Estado:** Emitido por subagente P; pendiente de ejecución por el agente implementador.
**Spec referenciada:** `Documentos/spec_recuperacion_contexto_v7.5.md` (637 líneas, 14 criterios C-01..C-14, 36 checks en catálogo cerrado).
**Previa:** v7.4 (`Documentos/plan_refactorizacion_v7.4.md`, 48 líneas; commit v7.4 aplicado en `mini-services/pipeline-daemon/index.py`; commit base `62322aa` para el resto).
**Conciliación base:** `download/informe_conciliacion_v7.5_completo.md` (290 líneas, 10 decisiones D1-D10 + 4 criterios C-11..C-14 que se mantienen de v7.3).
**Mapa conceptual:** `/home/z/my-project/mapa_conceptual_contexto_zai.html` (referencia v7.3).
**Trazabilidad GH-13:** cada criterio C-01..C-14 está asignado a ≥1 fase en §1 (motor v1.9.0 verificará al cargar).

---

## 1. Mapeo fases → criterios (cobertura total 14/14)

| Fase | Módulo | Criterios que cierra | Bug M{n}B{n} asociados (spec §3) | # checks asignados |
|---|---|---|---|---|
| **F1** | PipelineDaemonServer | **C-06**, **C-08**, **C-10** (RotatingFileHandler) | M6B10, M6B11, M7B13, M0B0 | 4 + 2 + 1 = 7 |
| **F2** | CascadaAccesoLLM | **C-02** (ausencia + docstring), **C-09** (parcial bundle) | M2B2, M2B3, M7B14 | 4 + 1 = 5 |
| **F3** | CicloW3 | **C-01**, **C-02** (presencia W3 crea pending), **C-03**, **C-07**, **C-09** | M1B1, M3B4, M7B12 | 3 + 1 + 2 + 4 + 1 = 11 |
| **F4** | EstadoGenerator + ArchivosGenerator | **C-04**, **C-14** (preservar) | M4B5, M4B6, M4B7, M9B19 | 4 + 1 = 5 |
| **F5** | AuditorWorkspace | **C-05** | M5B8, M5B9 | 2 |
| **F6** | RecoveryCycle + IncrementalCycle | **C-10** (P4 + P8-P13 + P{n} incremental) | M8B15, M8B16 | 2 |
| **F7** | pipeline.py (ContextoPipeline) | **C-10** (I/O data en P{n} fin) | M9B17 | 1 |
| **F8** | Cierre + Gauntlet + empaquetado | **C-11**, **C-12**, **C-13**, **C-14** (verificación) | M9B20, M9B21, M9B18, M9B19 | 1 + 1 + 1 + 1 = 4 |

**Cobertura total:** **14/14 criterios cubiertos** (C-01..C-14 cada uno en ≥1 fase). **36/36 checks asignados.**

**Reparto de criterios compartidos:**
- **C-02** se cierra parcialmente en F2 (ausencia de `_persistir_pending_task` en cascada + docstring) y parcialmente en F3 (presencia de `_crear_pending_task` en W3 + test).
- **C-09** se cierra parcialmente en F2 (bundle transitorio en cascada) y parcialmente en F3 (`motivo_fallo` + `intentos` en bundle del W3; test compartido con C-07).
- **C-10** se cierra en 3 fases: F1 (RotatingFileHandler), F6 (marcas P4 + P8-P13 + P{n} incremental), F7 (I/O data en P{n} fin de pipeline.py).
- **C-14** se preserva en F4 (línea 1094 NO se toca) y se verifica en F8 (presencia grep).

---

## 2. Orden de dependencia (justificación)

**Orden:** F1 → F2 → F3 → F4 → F5 → F6 → F7 → F8.

**Justificación fase por fase:**

1. **F1 (daemon) primero.** D6 (dos caminos) y D8 (vigilancia) definen la **frontera agente-daemon** que los demás módulos respetan. Si no se fija primero, los demás módulos no saben qué endpoints existen para invocar (C-06 camino 2) ni cómo el daemon les notifica carencias (C-08). El `RotatingFileHandler` (C-10 parcial) también vive aquí — se instala al principio para que el log de las fases siguientes ya rote.
2. **F2 (cascada) antes que F3 (W3).** D2 retira de la cascada la creación de pending tasks; el W3 (F3) debe asumirlas. Si se toca el W3 primero, heredaría la firma de `_persistir_pending_task_en_disco` y habría que re-hacer el cableado. Retirando primero de la cascada, el W3 se conecta a una entrada limpia.
3. **F3 (W3) antes que F4 (EstadoGenerator).** D4 elimina placeholders en EstadoGenerator; el W3 debe estar listo para generar D4/A3/A4 sin caída a regex. Si se retiran los placeholders primero, el W3 aún no sabe generar y la salida del EstadoGenerator queda vacía (regresión).
4. **F4 (EstadoGenerator) antes que F5 (AuditorWorkspace).** D5 elimina `auditar_calidad` que busca placeholders de EstadoGenerator. Si quedan placeholders, la auditoría no debe buscarlos (D5); retirando primero los placeholders, la auditoría pierde su razón de buscarlos y la simplificación de F5 no deja referencias rotas.
5. **F5 (AuditorWorkspace) antes que F6 (logger).** El logger unificado (D10) es ortogonal a la auditoría pero debe respetar sus emisiones. Cambiar la auditoría primero evita que el logger capture emisiones de `auditar_calidad` que van a desaparecer.
6. **F6 (RecoveryCycle + IncrementalCycle) antes que F7 (pipeline.py).** `pipeline.py` orquesta los ciclos; sus marcas `P{n} fin` deben propagar el I/O data que los ciclos emiten. Si se toca `pipeline.py` primero, no hay I/O data que propagar.
7. **F7 (pipeline.py) último entre código.** Cierre del logger unificado (D10) — todas las marcas P1-P19 con I/O data, alineadas con las marcas que los ciclos ya emiten en F6.
8. **F8 (cierre) al final.** Verificación de criterios v7.3 mantenidos (C-11..C-14), Gauntlet determinista con datos reales del workspace, empaquetado `.zip` con `update_czai.ps1` actualizado a `VersionEntrega="7.5"`.

**Invariantes intactos durante toda la implementación (spec §2.8):**
- **Invariante 1 (reformulado por D2):** toda tarea con LLM pasa por el W3, que usa la cascada N1→N2→N3. El W3 itera hasta 5 veces. Si no completa, la tarea pasa a `pending_task`. La cascada no crea pending tasks — sólo proporciona LLM.
- **Invariante 2 (reformulado por D1):** el Crítico es un subagente lanzado por código (N1/N2) o por el agente (N3). El agente nunca es el Crítico.
- **Invariante 3 (mantenido):** el D7 no re-lanza W3 (C-11); produce informe de incompletitud (C-12); garantiza `pending=0`.
- **Invariante 4 (mantenido):** los 4 archivos de recuperación (00, 01, 02, 03) son inalterables en su semántica; sólo cambian los generadores que los producen.
- **Invariante 5 (mantenido):** el pipeline es un grafo secuencial P1-P19; no se introducen pasos paralelos fuera del W3.

---

## 3. Detalle por fase

### F1 — PipelineDaemonServer (`mini-services/pipeline-daemon/index.py`)

**Objetivo.** Cerrar D6 (dos caminos), D8 (vigilancia) y la parte de D10 que vive en el daemon (`RotatingFileHandler`). El daemon pasa de ser HTTP pasivo a proceso de vigilancia con `main()` que dispara el pipeline.

**Archivos tocados (líneas quirúrgicas):**
- `mini-services/pipeline-daemon/index.py` (525 líneas totales):
  - **líneas 50-55** (`logging.basicConfig`) — sustituir por `RotatingFileHandler` con `maxBytes=5_000_000`, `backupCount=5`, `encoding="utf-8"`, apuntando a `serve.log` en el workspace del daemon.
  - **líneas 58-171** (`Handler.do_POST` / `do_GET`) — reformular endpoints:
    - Conservar camino 2 (acceso del agente): `/health` (línea 112), `/pending-tasks` (115), `/status` (118), y añadir `/contexto` y `/carencias` (nuevo, devuelve carencias detectadas por el vigilante).
    - Reformular camino 1: `/ampliar-contexto` (131), `/pipeline-run` (134), `/collect-responses` (139), `/generar-archivos` (143), `/elegir-opcion-contexto` (150) dejan de ejecutar el pipeline por separado. `/ampliar-contexto` se conserva como consulta de metadatos (sin ejecutar `ampliar_contexto()` directamente, según C1.4). Los otros 4 devuelven `410 Gone` con mensaje "Usar `main()` — el pipeline se ejecuta al arrancar".
  - **líneas 499-525** (`main`) — `main()` arranca un hilo daemon que invoca `pipeline.run()` (camino 1) antes de levantar HTTP. Si el pipeline está corriendo, `main()` sólo levanta HTTP + bucle keep-alive. Arranca también el hilo vigilante.
  - **Añadir ~30-50 líneas nuevas** (sin reenumerar existentes): clase `VigilanteWorkspace` con método `vigilar()` que escanea `_metadata.json` y `_pending_tasks.json` periódicamente (cada 30 s) y construye lista de carencias. Se arranca en `main()` como `threading.Thread(target=self.vigilar, daemon=True).start()`.

**Tareas (quirúrgicas, NH18):**
1. Añadir `from logging.handlers import RotatingFileHandler` al inicio del módulo; sustituir `logging.basicConfig(...)` (líneas 50-55) por handler rotativo a `serve.log` con `encoding="utf-8"`.
2. En `main()` (499-525): antes del `httpd.serve_forever()`, añadir `threading.Thread(target=pipeline.run, daemon=True).start()` envuelto en `try/except` para que un fallo del pipeline no tumbe el daemon.
3. En `Handler.do_POST` (131-152): reformular los 5 endpoints de camino 1. `/ampliar-contexto` → consulta de metadatos (sin `ampliar_contexto()`). `/pipeline-run`, `/collect-responses`, `/generar-archivos`, `/elegir-opcion-contexto` → `410 Gone`.
4. Añadir endpoint `/carencias` (camino 2) que devuelve JSON con carencias detectadas por el vigilante.
5. Añadir clase `VigilanteWorkspace` con método `vigilar()` que periódicamente escanea `_metadata.json` y `_pending_tasks.json` y construye lista de carencias (carencia = bloque sin enriquecer, pending task sin resolver, archivo de recuperación ausente). Se arranca en `main()` como hilo daemon.
6. **NO tocar línea 42** (`sys.path.insert(0, "/home/z/my-project")`) — propuesta de re-conciliación C1.1, fuera del informe.

**Verificación mecánica (Linux + Windows):**
```bash
# C-06 presencia (camino 1: main invoca pipeline)
grep -nE "def main|from contexto_zai\.pipeline import run|pipeline\.run\(" contexto_zai/mini-services/pipeline-daemon/index.py
# C-06 presencia (camino 2: acceso del agente)
grep -nE 'self\.path == "/(health|status|pending-tasks|contexto|carencias)"' contexto_zai/mini-services/pipeline-daemon/index.py
# C-06 ausencia (endpoints que lanzan pipeline por separado)
grep -nE 'self\.path == "/(ampliar-contexto|pipeline-run|collect-responses|generar-archivos|elegir-opcion-contexto)"' contexto_zai/mini-services/pipeline-daemon/index.py | wc -l  # → 0 o reformulados
# C-08 presencia (vigilancia)
grep -nE "vigilar|notify_agent|informar_carencia|_vigilar_workspace|carencias" contexto_zai/mini-services/pipeline-daemon/index.py
# C-10 presencia (RotatingFileHandler)
grep -nE "RotatingFileHandler|from logging\.handlers import RotatingFileHandler" contexto_zai/mini-services/pipeline-daemon/index.py
# C-06 test_existente
python3 -m pytest contexto_zai/tests/test_daemon_dos_caminos_v75.py -v  # → exit 0
# C-08 test_existente
python3 -m pytest contexto_zai/tests/test_daemon_vigilancia_v75.py -v  # → exit 0
```

---

### F2 — CascadaAccesoLLM (`pipeline_cascada.py`)

**Objetivo.** Cerrar D2 (cascada = sólo LLM, no crea pending tasks) y la parte de D9 que vive en la cascada (bundle con `motivo_fallo` + `intentos` si queda alguna pending task transitoria).

**Archivos tocados (líneas quirúrgicas):**
- `pipeline_cascada.py` (1700 líneas totales):
  - **líneas 164-245** (`_persistir_pending_task_en_disco`) — eliminar la función o mover el cuerpo a `pipeline_w3.py` como `_crear_pending_task` (F3). La cascada ya no persiste pending tasks.
  - **línea 885** (`self._pending_tasks: list = []` en `__init__`) — mantener como caché interna sólo para reportar al W3, no para persistir.
  - **línea 1169** (`self._pending_tasks.append(task)` en `_procesar_lote_paralelo`) — sustituir por `return task` (devuelve al llamador W3 sin persistir).
  - **línea 1622** (`self._pending_tasks.append(task)` en `_nivel3_subagentes`) — sustituir por `return task`.
  - **docstring del módulo (líneas 1-20)** — añadir nota: "Esta cascada es sólo acceso al LLM (N1→N2→N3). No crea ni persiste pending tasks — esa responsabilidad es del W3 (`pipeline_w3.CicloW3._crear_pending_task`)."

**Tareas (quirúrgicas, NH18):**
1. Eliminar `def _persistir_pending_task_en_disco` (164-245). El cuerpo se mueve a `pipeline_w3.CicloW3._crear_pending_task` en F3 (con bundle completo D9).
2. En `_nivel3_subagentes` (1529-1700): sustituir `self._pending_tasks.append(task)` (1622) por `return task` (devuelve al llamador W3 sin persistir).
3. En `_procesar_lote_paralelo` (alrededor de línea 1394): idem para `self._pending_tasks.append(task)` (1169).
4. Añadir docstring al inicio del módulo (líneas 1-20): "CascadaAccesoLLM: sólo acceso al LLM. N1→N2→N3. No crea pending tasks."
5. (Opcional) Si la caché transitoria `self._pending_tasks` conserva tareas entre llamadas internas, enriquecer el dict con `motivo_fallo` y `intentos` antes de devolver al W3. Si no hay caché transitoria tras los pasos 2-3, este paso es no-op.
6. **NO tocar** el grafo N1→N2→N3 (factor 6). **NO tocar** `_procesar_lote_paralelo` cuerpo (sólo la línea 1169). **NO tocar** `platforms/`.

**Verificación mecánica (Linux + Windows):**
```bash
# C-02 ausencia (cascada no persiste pending tasks)
grep -nE "def _persistir_pending_task_en_disco|def _persistir_pending_task" contexto_zai/pipeline_cascada.py | wc -l  # → 0
grep -nE "self\._pending_tasks\.append|_pending_tasks\s*=\s*\[\]" contexto_zai/pipeline_cascada.py | wc -l  # → 0
# C-02 presencia (docstring)
grep -nE "s[óo]lo acceso al LLM|cascada.*s[óo]lo.*LLM" contexto_zai/pipeline_cascada.py  # → ≥1
# C-09 presencia (parcial bundle si hay caché transitoria)
grep -nE "motivo_fallo|intentos" contexto_zai/pipeline_cascada.py  # → ≥0 (≥1 si hay caché transitoria)
# C-02 test_existente
python3 -m pytest contexto_zai/tests/test_cascada_solo_llm_v75.py -v  # → exit 0
```

---

### F3 — CicloW3 (`pipeline_w3.py`)

**Objetivo.** Cerrar D1 (Crítico=subagente), D3 (paralelización), D7 (W3 resuelve pending tasks durante el pipeline) y completar D2/D9 (crear pending tasks con bundle completo tras 5 iteraciones).

**Archivos tocados (líneas quirúrgicas):**
- `pipeline_w3.py` (1514 líneas totales):
  - **líneas 180-307** (`_validar_resumen_critico_subagente`) — refactor: en lugar de llamar al LLM directamente dentro del W3, lanzar un subagente Crítico independiente vía `subagents/launcher.py`. Añadir método nuevo `_lanzar_subagente_critico`.
  - **líneas 428-535** (`ejecutar_subagente_generacion`) — añadir, tras agotar `MAX_ITER_W3`, llamada al nuevo método `_crear_pending_task(bundle)` que persiste con `motivo_fallo` + `intentos` + `datos_entrada` + `contexto` + `motivación`.
  - **líneas 586-595** (publicar pending tras `MAX_ITER_W3`) — reformular para llamar a `_crear_pending_task` (definido arriba) con bundle completo D9.
  - **línea 748+** (`_ciclo_w3`) — **NO tocar el cuerpo del método (factor 6)**. Sólo añadir en la periferia del módulo un método `_resolver_pending_task(pending_task)` que el pipeline (F7) y el SubprocesoArchivos (F4) pueden invocar para resolver pending tasks durante el pipeline.
  - **Añadir ~40-60 líneas nuevas**: método estático `_lanzar_w3_paralelo(tareas: list) -> list` que usa `ThreadPoolExecutor` para lanzar múltiples W3 en paralelo (uno por tarea). Cada W3 paralelo tiene su propio Actuador + Crítico.
  - Import `from concurrent.futures import ThreadPoolExecutor, as_completed` al inicio del módulo.
  - **NO tocar** líneas 322-395 (rechazos placeholder del Crítico — son defensas del Crítico subagente, no emisiones; se mantienen según spec §12 excepciones).

**Tareas (quirúrgicas, NH18):**
1. Añadir método `_lanzar_subagente_critico(prompt_actuador: str, respuesta_actuador: str) -> tuple[bool, str, str]` que invoca `subagents/launcher.py` con un prompt de Crítico. Devuelve `(aprueba, feedback, motivo_fallo)`.
2. Refactor `_validar_resumen_critico_subagente` (180-307): sustituir la llamada LLM directa por `_lanzar_subagente_critico`. Mantener la firma y el contrato (devuelve `(aprueba, feedback)`).
3. Añadir método `_crear_pending_task(bundle: dict) -> None` que persiste en `_pending_tasks.json` con campos D9: `task_id`, `tipo`, `motivación`, `contexto`, `motivo_fallo`, `datos_entrada`, `intentos`. Usa `pathlib.Path` y `encoding="utf-8"`.
4. En `ejecutar_subagente_generacion` (428-535), sustituir la publicación actual (líneas 586-595) por `_crear_pending_task(bundle_completo)`.
5. Añadir método `_resolver_pending_task(pending_task: dict) -> bool` que re-intenta la tarea vía cascada (N1→N2→N3) hasta completar o agotar `MAX_ITER_W3`. Devuelve `True` si resuelve, `False` si no. Lo invocan el pipeline (F7) y el SubprocesoArchivos (F4).
6. Añadir método estático `_lanzar_w3_paralelo(tareas: list) -> list` que usa `ThreadPoolExecutor` para ejecutar múltiples W3 en paralelo. Cada W3 tiene su propio Actuador + Crítico. Si un W3 recibe 429, la cascada sube de nivel y continúa iterando.
7. Import `from concurrent.futures import ThreadPoolExecutor, as_completed` al inicio del módulo.
8. **`_ciclo_w3` (748+) intacto (factor 6).**

**Verificación mecánica (Linux + Windows):**
```bash
# C-01 presencia (Crítico subagente)
grep -nE "def _lanzar_subagente_critico|Task\(tool=.*[Cc]r[ií]tico|lanzar_subagente.*critico" contexto_zai/pipeline_w3.py
# C-01 ausencia (auto-verificación retirada)
grep -nE "Crítico omitido|Formato OK.*omitido" contexto_zai/pipeline_w3.py | wc -l  # → 0
# C-01 test_existente
python3 -m pytest contexto_zai/tests/test_critico_subagente_v75.py -v  # → exit 0
# C-02 presencia (W3 crea pending tasks con bundle)
grep -nE "def _crear_pending_task|_persistir_pending_task_bundle|MAX_ITER_W3.*pending" contexto_zai/pipeline_w3.py
# C-03 presencia (paralelización)
grep -nE "ThreadPoolExecutor|concurrent\.futures" contexto_zai/pipeline_w3.py contexto_zai/pipeline.py
# C-03 test_existente
python3 -m pytest contexto_zai/tests/test_w3_paralelo_v75.py -v  # → exit 0
# C-07 presencia (W3 resuelve pending)
grep -nE "def _resolver_pending_task|resolver_pending_tasks_during_pipeline" contexto_zai/pipeline_w3.py contexto_zai/pipeline_archivos.py
# C-07 presencia (D7 último paso — verificar preservado)
grep -nE "class CicloD7|def _bucle_d7\b" contexto_zai/pipeline_d7.py
# C-07 + C-09 test_existente (compartido)
python3 -m pytest contexto_zai/tests/test_w3_resuelve_pending_bundle_v75.py -v  # → exit 0
# C-09 presencia (bundle completo)
grep -nE "motivo_fallo|intentos" contexto_zai/pipeline_w3.py contexto_zai/pipeline_cascada.py
```

---

### F4 — EstadoGenerator + ArchivosGenerator (`generation/estado_generator.py`, `pipeline_archivos.py`)

**Objetivo.** Cerrar D4 (sin regex/placeholder para tareas de LLM) y preservar C-14 (sin duplicación 00/03).

**Archivos tocados (líneas quirúrgicas):**
- `generation/estado_generator.py` (2271 líneas totales):
  - **líneas 409-431** (`_seccion_d4` caer a regex) — eliminar la rama que cae a regex cuando hay launcher (líneas 425-431). Si el W3 falla, devolver cadena vacía y publicar pending task (no regex, no placeholder).
  - **líneas 461-465** (`_seccion_d4` placeholder `pendiente_enriquecer_w3:d4`) — eliminar el `return "<!-- pendiente_enriquecer_w3:d4 -->"` (465).
  - **líneas 742-745** (`_seccion_a3` placeholder `pendiente_enriquecer_w3:a3`) — eliminar el `return "<!-- pendiente_enriquecer_w3:a3 -->"` (745).
  - **líneas 1059-1066** (`_seccion_a4` placeholder `pendiente_enriquecer_w3:a4`) — eliminar ambos returns (1061, 1066).
  - **líneas 1092-1094** (`_secciones_g0_g1` G0.A ref `03_objetivo_proyecto.md`) — **NO tocar (C-14 preservar).**
- `pipeline_archivos.py` (1007 líneas totales):
  - **línea 231** (placeholder `pendiente_enriquecer_w3:norte`) — eliminar el `<!-- pendiente_enriquecer_w3:norte -->\n\n` de la cadena. Si el W3 no generó norte, devolver cadena vacía y publicar pending task.

**Tareas (quirúrgicas, NH18):**
1. En `_seccion_d4` (409-465): eliminar la rama de caer a regex (425-431) y el `return "<!-- pendiente_enriquecer_w3:d4 -->"` (465). Si el W3 falla, devolver `""` y llamar `CicloW3._crear_pending_task(bundle)`.
2. En `_seccion_a3` (670-745): idem para `<!-- pendiente_enriquecer_w3:a3 -->` (745).
3. En `_seccion_a4` (1050-1066): idem para ambos `<!-- pendiente_enriquecer_w3:a4 -->` (1061, 1066).
4. En `pipeline_archivos.py` línea 231: eliminar el placeholder `<!-- pendiente_enriquecer_w3:norte -->`. Si el W3 no generó norte, devolver `""` y publicar pending task.
5. Import `from contexto_zai.pipeline_w3 import CicloW3` (lazy import dentro del método para evitar circular) en `estado_generator.py`.
6. **NO tocar línea 1094** (`{g0_a or '_Ver 03_objetivo_proyecto.md (G0.B — Norte del proyecto)._'}`
) — C-14 preservar.
7. **NO tocar** `indice_generator.py`, `decisiones_generator.py`, `recovery_generator.py`, `resumenes_generator.py`, `bloque_generator.py`. **NO tocar** resto de `pipeline_archivos.py` (excepto línea 231).

**Verificación mecánica (Linux + Windows):**
```bash
# C-04 ausencia (marcador)
grep -rnE "pendiente_enriquecer_w3" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py | wc -l  # → 0
# C-04 ausencia (literales placeholders)
grep -rnE "No se identifican restricciones|No se identifican errores|esperar la siguiente instrucci|Proyecto sobre:|Objetivo derivado autom" contexto_zai/generation/estado_generator.py contexto_zai/pipeline_archivos.py | wc -l  # → 0
# C-04 presencia (W3 exclusivo)
grep -nE "from contexto_zai\.pipeline_w3 import CicloW3|ejecutar_subagente_generacion" contexto_zai/generation/estado_generator.py
# C-14 presencia (preservado)
grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py
```

---

### F5 — AuditorWorkspace (`pipeline_auditoria.py`)

**Objetivo.** Cerrar D5 (auditoría = sólo completitud).

**Archivos tocados (líneas quirúrgicas):**
- `pipeline_auditoria.py` (781 líneas totales):
  - **líneas 280-360** (`auditar_calidad`) — eliminar el método o reformular a verificación de sólo existencia y estructura (sin buscar placeholders, escapes, calidad de texto).
  - **líneas 403-460** (`auditar_completitud`) — ya no delega a `auditar_calidad`. Sólo verifica existencia de los 4 archivos + estructura básica de bloques.
  - **líneas 464-720** (`auditar_workspace_completo`) — ajustar para no llamar `auditar_calidad`.
  - **líneas 703-714** (mapeo `auditar_calidad` a `TIPO_G0B_ESCAPES`) — eliminar el mapeo o dejarlo como legacy no invocado.
  - **líneas 301, 315, 319, 324, 327, 349, 352, 355, 358** (búsquedas de placeholders/escapes/calidad) — eliminar todas las que buscan contenido semántico.

**Tareas (quirúrgicas, NH18):**
1. Eliminar `def auditar_calidad` (280-360) o reformular a stub que devuelve `{"deficiencias": [], "ok": True}` (sólo existencia y estructura). Preferimos eliminar para evitar código muerto (NH23 orden).
2. Eliminar búsquedas de placeholders y escapes (líneas 301, 315, 319, 324, 327, 349, 352, 355, 358) — todas las que buscan contenido semántico.
3. En `auditar_completitud` (403-460): eliminar la línea que delega a `auditar_calidad`. Sólo verificar existencia de los 4 archivos (`00_estado_actual.md`, `01_indice_recuperacion.md`, `02_decisiones_clave.md`, `03_objetivo_proyecto.md`) y estructura básica de bloques (`## G0`, `## G1`, etc.) vía `path.exists()` y `path.is_file()`.
4. En `auditar_workspace_completo` (464-720): eliminar la llamada a `auditar_calidad`.
5. (Opcional) eliminar el mapeo `TIPO_G0B_ESCAPES` (703-714) o dejarlo como legacy no invocado. Preferimos eliminar (NH23).
6. **NO tocar** `auditar_bloques` (línea 202), `auditar_metadata` (línea 239). **NO tocar** `verification/verifier.py`.

**Verificación mecánica (Linux + Windows):**
```bash
# C-05 ausencia (auditar_calidad como función semántica)
grep -nE "def auditar_calidad" contexto_zai/pipeline_auditoria.py | wc -l  # → 0 o reformulado
grep -nE "placeholder|escape|calidad.*contenido" contexto_zai/pipeline_auditoria.py | wc -l  # → 0
# C-05 presencia (sólo existencia/estructura)
grep -nE "def auditar_completitud|exists\(\)|is_file\(\)" contexto_zai/pipeline_auditoria.py
```

---

### F6 — RecoveryCycle + IncrementalCycle (`process/recovery_cycle.py`, `process/incremental_cycle.py`)

**Objetivo.** Cerrar la parte de D10 que vive en los ciclos (marcas P4, P8-P13, P{n} incremental).

**Archivos tocados (líneas quirúrgicas):**
- `process/recovery_cycle.py` (909 líneas totales):
  - **líneas 71-340** (`_run_from_messages`) — añadir marcas `P4 inicio`/`P4 fin` (detección de estructura), `P8 inicio`/`P8 fin`, `P9 inicio`/`P9 fin`, `P10 inicio`/`P10 fin`, `P11 inicio`/`P11 fin`, `P12 inicio`/`P12 fin`, `P13 inicio`/`P13 fin` con timestamp + duración + I/O data, **mismo formato que P5/P6/P7 ya existentes** (líneas 278-340, 440-574).
  - **líneas 440-510** (`_run`) — añadir marcas P8-P13 inicio/fin alrededor de cada subproceso (enriquecimiento por capas). Mismo patrón que P5/P6/P7.
- `process/incremental_cycle.py` (465 líneas totales):
  - **módulo completo (1-465)** — añadir marcas `P{n} inicio`/`P{n} fin` para cada paso del ciclo incremental. No hay marcas hoy (grep 0 matches). Mismo formato que `recovery_cycle.py` y `pipeline.py`.

**Tareas (quirúrgicas, NH18):**
1. En `recovery_cycle.py._run_from_messages` (71-340): añadir `P4 inicio` antes de `_detectar_estructura_contenido` y `P4 fin (X.XXXs) resultado=OK/FALLO extra=estructura=X bloques=N` después.
2. En `recovery_cycle.py._run` (440-510): añadir marcas P8, P9, P10, P11, P12, P13 inicio/fin alrededor de cada subproceso (enriquecimiento por capas). Mismo patrón que P5/P6/P7.
3. En `incremental_cycle.py` (1-465): identificar los pasos P8-P13 (o equivalentes en incremental) y añadir `P{n} inicio`/`P{n} fin` con timestamp + duración + I/O data. Mínimo 2 marcas (grep ≥2).
4. Import `time` y `logging` si no están (probablemente ya lo están vía `pipeline_pasos = logging.getLogger("contexto_zai.pipeline_pasos")`).
5. **NO tocar** `processing/` (procesadores). **NO tocar** `coordinador/`.

**Verificación mecánica (Linux + Windows):**
```bash
# C-10 presencia (recovery_cycle P4 + P8-P13)
grep -nE "P4 (inicio|fin)|P(8|9|10|11|12|13) (inicio|fin)" contexto_zai/process/recovery_cycle.py  # → ≥1
# C-10 presencia (incremental_cycle P{n})
grep -nE "P[0-9]+ (inicio|fin)" contexto_zai/process/incremental_cycle.py  # → ≥2
```

---

### F7 — pipeline.py (ContextoPipeline)

**Objetivo.** Cerrar la parte de D10 que vive en `pipeline.py` (I/O data en TODAS las marcas `P{n} fin`).

**Archivos tocados (líneas quirúrgicas):**
- `pipeline.py` (2983 líneas totales):
  - **líneas 209-380** (P1, P2, P3, P14, P15, P16, P17 inicio/fin) — ya tienen timestamp + duración + resultado=OK/FALLO. Verificar que TODAS las marcas `P{n} fin` incluyen `extra` no vacío con `datos_entrada` + `datos_salida`.
  - Completar las marcas que falten (P18, P19 si existen) con I/O data.

**Tareas (quirúrgicas, NH18):**
1. Revisar cada `pipeline_pasos.info("P{n} fin ...")` en `pipeline.py`. Si falta `extra` o está vacío, añadir `extra=f" datos_entrada=... datos_salida=..."`.
2. Verificar que el I/O data propagado por los ciclos (F6) se refleja en las marcas de `pipeline.py` que orquestan los ciclos (P14 para enriquecimiento, P17 para D7).
3. Asegurar que `_lanzar_w3_paralelo` (definido en F3) se invoca desde el punto de `pipeline.py` que orquesta el enriquecimiento por bloques, de modo que C-03 (paralelización del W3) también se manifiesta en `pipeline.py` (grep ≥1).
4. No introducir marcas P paralelas (D3 paraleliza W3, no el pipeline — Invariante 5).
5. **NO tocar** `pipeline_d7.py` (C-11/C-12 preservar). **NO tocar** `process/recovery_cycle.py`, `process/incremental_cycle.py` (ya tocados en F6).

**Verificación mecánica (Linux + Windows):**
```bash
# C-10 presencia (pipeline.py I/O data en P{n} fin)
grep -nE "P[0-9]+ fin .* (extra|datos_entrada|datos_salida|resultado=OK|resultado=FALLO)" contexto_zai/pipeline.py  # → ≥1
# C-10 test_existente
python3 -m pytest contexto_zai/tests/test_log_unificado_p1_p19_v75.py -v  # → exit 0
```

---

### F8 — Cierre + Gauntlet + empaquetado

**Objetivo.** Verificar los 4 criterios v7.3 mantenidos (C-11, C-12, C-13, C-14), ejecutar el Gauntlet determinista con datos reales del workspace y empaquetar el `.zip` con `update_czai.ps1` actualizado.

**Archivos tocados:**
- `update_czai.ps1` — actualizar `VersionEntrega = "7.5"`, añadir los 7 tests nuevos a `$TestsE2E`, añadir los comandos de verificación C-01..C-14 a `$SentenciasPrueba`. Instanciar desde plantilla v1.2 (NH15).
- `MANIFIESTO_ENTREGA.txt` — regenerar con SHA256 desde zip bytes.
- `worklog.md` — añadir sesión 20 (v7.5).

**Tareas:**
1. Verificación C-11 (D7 no re-lanza W3): `grep -nE "_ciclo_w3" contexto_zai/pipeline_d7.py | wc -l` → 0 (ausencia).
2. Verificación C-12 (D7 informe incompletitud): `grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py` → ≥1 (presencia).
3. Verificación C-13 (datos Director por código): `grep -rnE "Director \(email no disponible\)|A definir por el Director" contexto_zai/ --include="*.py" | wc -l` → 0 (ausencia).
4. Verificación C-14 (sin duplicación 00/03): `grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py` → ≥1 (presencia).
5. Ejecutar los 36 checks del Gauntlet (14 criterios × 1-5 checks cada uno) con datos reales del workspace `_metadata.json` activo (NH25). Veredicto JSON `{aprobado: true, items_fallados: []}`.
6. Compilación Python (sanidad, R11): `python3 -c "import py_compile; [py_compile.compile(f'contexto_zai/{p}', doraise=True) for p in [...]]; print('OK')"` para los 9 archivos modificados + 1 (`pipeline_archivos.py`).
7. Generar `update_czai.ps1` desde plantilla v1.2 (NH15). Sustituir marcadores `<<...>>` por datos reales del proyecto (sin hardcoding NH21).
8. Empaquetar `.zip` sin `.git` (L022). Sentencias con prefijo `contexto_zai.` + `PYTHONPATH=parent` (L023).
9. `git add && git commit -m "v7.5: D1-D10 reestructuración arquitectónica daemon y W3"`.
10. Generar `MANIFIESTO_ENTREGA.txt` con SHA256 desde zip bytes.

**Verificación mecánica (Linux + Windows):**
```bash
# C-11 ausencia
grep -nE "_ciclo_w3" contexto_zai/pipeline_d7.py | wc -l  # → 0
# C-12 presencia
grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py  # → ≥1
# C-13 ausencia
grep -rnE "Director \(email no disponible\)|A definir por el Director" contexto_zai/ --include="*.py" | wc -l  # → 0
# C-14 presencia
grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py  # → ≥1
# Compilación (sanidad)
python3 -c "import py_compile; [py_compile.compile(f'contexto_zai/{p}', doraise=True) for p in ['mini-services/pipeline-daemon/index.py','pipeline_w3.py','pipeline_cascada.py','pipeline_d7.py','pipeline_auditoria.py','generation/estado_generator.py','process/recovery_cycle.py','process/incremental_cycle.py','pipeline.py','pipeline_archivos.py']]; print('OK')"
# Gauntlet completo (36 checks)
python3 -m pytest contexto_zai/tests/test_*_v75.py -v  # → 7 tests, exit 0
```

---

## 4. Lo que NO se toca (factor 6 por fase)

| Fase | NO se toca (factor 6 — grafos internos protegidos) |
|---|---|
| **F1** | Grafo HTTP del daemon (sólo se reformulan 5 endpoints y se añaden 2). `RotatingFileHandler` existente en `mini-services-externos/pipeline-daemon/index.py`. `subagents/launcher.py`, `subagents/_task_bridge.py`. `process/orchestrator.py` (4 opciones del Flujo 3). `models.py`. **Línea 42** (`sys.path.insert(0, "/home/z/my-project")`) — propuesta C1.1, fuera del informe. |
| **F2** | Grafo de cascada N1→N2→N3 (clase `CascadaAccesoLLM` orquestación general). `_procesar_lote_paralelo` cuerpo (sólo la línea 1169). `platforms/`. `coordinador/`. |
| **F3** | `CicloW3._ciclo_w3` cuerpo del método (línea 748+). 4 archivos de recuperación (00-03). `pipeline_d7.py` (C-11/C-12 preservar). **Rechazos placeholder en `pipeline_w3.py` líneas 322-395** (defensas del Crítico subagente, no emisiones — se mantienen según spec §12 excepciones). `subagents/launcher.py`. |
| **F4** | `generation/estado_generator.py` línea 1094 (G0.A ref `03_objetivo_proyecto.md`, C-14). `indice_generator.py`, `decisiones_generator.py`, `recovery_generator.py`, `resumenes_generator.py`, `bloque_generator.py`, `placeholder_replacer.py`, `contexto_generator.py`. `pipeline_archivos.py` resto del archivo (excepto línea 231). |
| **F5** | `pipeline_auditoria.auditar_bloques` (línea 202), `auditar_metadata` (línea 239). `verification/verifier.py`. `TIPO_G0B_ESCAPES` si se deja como legacy no invocado. |
| **F6** | `pipeline.py` (no se toca en F6). `processing/` (procesadores). `coordinador/`. `process/orchestrator.py`. |
| **F7** | `process/recovery_cycle.py`, `process/incremental_cycle.py` (ya tocados en F6, no se vuelven a tocar). `pipeline_d7.py` (C-11/C-12). `mini-services/pipeline-daemon/index.py` (ya tocado en F1). |
| **F8** | Ningún archivo de código. Sólo `update_czai.ps1`, `MANIFIESTO_ENTREGA.txt`, `worklog.md`. |

**Regla NH6 (recordatorio):** cualquier modificación fuera de la intervención quirúrgica declarada en §3 se considera violación del factor 6 y bloquea el paso a I.

---

## 5. Portabilidad dual NH29 (P1-P6)

La portabilidad dual viaja SIEMPRE dentro del ítem c. Aplicada por fase:

- **[P1] Imports sin rutas absolutas ni dependencias exclusivas de un solo entorno.**
  - Verificación: `grep -rnE "^import\s+/|^from\s+/" contexto_zai/ --include="*.py"` → 0.
  - Excepción conocida y aceptada: `mini-services/pipeline-daemon/index.py` línea 42 `sys.path.insert(0, "/home/z/my-project")` — propuesta de re-conciliación C1.1 (NO se implementa en v7.5; fuera del informe de conciliación). F1 NO toca la línea 42 (factor 6 parcial).
- **[P2] Rutas relativas a la raíz del proyecto; separadores portables (`pathlib.Path`).**
  - Verificación: `grep -rnE "os\.path\.join\(|\"\\\\\"" contexto_zai/ --include="*.py" | grep -v "platforms/"` → 0 o justificado.
  - Todas las rutas nuevas en F1 (`serve.log`), F3 (bundle JSON `_pending_tasks.json`), F4 (lectura `03_objetivo_proyecto.md`) usan `pathlib.Path`. El `RotatingFileHandler` en F1 recibe `Path(...) / "serve.log"`.
- **[P3] UTF-8 sin BOM; escrituras con `encoding="utf-8"`.**
  - Verificación: `grep -rnE "\.write_text\(|\.read_text\(|open\(" contexto_zai/ --include="*.py" | grep -v "encoding="` → 0 o justificado (e.g., `open(..., "rb")` para binarios).
  - Patrón ya presente: `path.read_text(encoding="utf-8")` en `pipeline_auditoria.py` línea 474. F1 (`RotatingFileHandler` con `encoding="utf-8"`), F3 (`_crear_pending_task` con `encoding="utf-8"`), F6/F7 (`pipeline_pasos.info` ya usa encoding heredado del handler).
- **[P4] Fines de línea LF.**
  - Verificación: `file contexto_zai/mini-services/pipeline-daemon/index.py` → "ASCII text" o "UTF-8 Unicode text" (sin "with CRLF line terminators").
  - El editor del sandbox escribe LF por defecto. F1-F8 respetan LF.
- **[P5] Sentencias de prueba y tests del baremo ejecutables en AMBOS entornos (Linux + Windows).**
  - Verificación: `python3 -m pytest contexto_zai/tests/test_*_v75.py -v` en Linux + `python -m pytest contexto_zai/tests/test_*_v75.py -v` en Windows PowerShell.
  - Equivalentes de grep en Windows: `Select-String -Path contexto_zai/pipeline_w3.py -Pattern "Crítico omitido"`.
  - Los 7 tests `test_*_v75.py` deben ser portables (sin rutas absolutas, sin dependencias Unix-only).
- **[P6] Sin comandos Unix-only.**
  - Verificación: revisión manual de §3 — todos los comandos usan `grep` (disponible vía `Select-String` en PowerShell o `findstr` en cmd) o `python3`/`python` (intercambiables).
  - Excepción: `curl` (disponible en Windows 10+ como `curl.exe`, no como alias de `Invoke-WebRequest`). Para portabilidad estricta, los tests usan `python3 -c "import urllib.request; ..."` en lugar de `curl`.

---

## 6. Tests nuevos a crear (los `test_*_v75.py` que los criterios exigen)

Se crean en `contexto_zai/tests/`. Cada test debe ser portable (P1-P6), usar `pathlib.Path`, `encoding="utf-8"`, y datos reales del workspace (NH25).

| Test | Criterio que cierra | Fase que lo crea | Descripción |
|---|---|---|---|
| `tests/test_critico_subagente_v75.py` | **C-01** | F3 | Verifica que el Crítico del W3 se lanza como subagente independiente (no auto-verificación del agente). Mockea `subagents/launcher.py` y comprueba que `_lanzar_subagente_critico` es invocado. |
| `tests/test_cascada_solo_llm_v75.py` | **C-02** | F2 (esqueleto) + F3 (cableado) | Lanza una tarea, ejecuta el ciclo W3 con cada nivel de la cascada (N1, N2, N3), verifica que la misma tarea se procesa en todos los niveles y que la cascada no persiste pending tasks. |
| `tests/test_w3_paralelo_v75.py` | **C-03** | F3 | El test de C-02 lanzado para dos tareas a la vez; cada nivel de la cascada lanza dos agentes que resuelven las mismas dos tareas. Verifica `ThreadPoolExecutor`. |
| `tests/test_daemon_dos_caminos_v75.py` | **C-06** | F1 | Verifica que `main()` dispara el pipeline (camino 1) y que los endpoints del camino 2 (`/health`, `/status`, `/pending-tasks`, `/contexto`, `/carencias`) responden. Verifica ausencia de endpoints que lanzan pipeline por separado. |
| `tests/test_w3_resuelve_pending_bundle_v75.py` | **C-07 + C-09** (compartido) | F3 | Genera una pending task con bundle completo (`task_id`, `tipo`, `motivación`, `contexto`, `motivo_fallo`, `datos_entrada`, `intentos`), el W3 la captura, la ejecuta completamente lanzando la cascada, y valida su terminación. Verifica que el bundle incluye `motivo_fallo` e `intentos`. |
| `tests/test_daemon_vigilancia_v75.py` | **C-08** | F1 | Verifica que el daemon notifica carencias al agente vía endpoint `/carencias` y vía el hilo vigilante. Mockea `_metadata.json` y `_pending_tasks.json` con carencias. |
| `tests/test_log_unificado_p1_p19_v75.py` | **C-10** | F6 (esqueleto) + F7 (cableado) + F8 (verificación) | Verifica el formato del log: módulo, función, I/O data, timestamp, duración, resultado. Comprueba marcas P4 + P8-P13 en `recovery_cycle.py`, P{n} en `incremental_cycle.py`, P{n} fin con I/O data en `pipeline.py`, `RotatingFileHandler` en el daemon. |

**Total: 7 tests nuevos.** Los criterios **C-04, C-05, C-11, C-12, C-13, C-14** no tienen `test_existente` (sólo presencia/ausencia con grep).

**Convención de creación (propuesta C1.3 del spec §11):** los tests se crean como `inventario` (presencia del archivo) en la fase que los exige, y pasan a `test_existente` con `expected=exit 0` tras la fase que los cablea. El motor v1.9.0 GH-12 debe aceptar este ciclo de vida.

---

## 7. Sentencia de lanzamiento PowerShell para el Director

```powershell
# Sentencia de lanzamiento v7.5 — ejecutar en Windows PowerShell desde Descargas.
# Extrae update_czai.ps1 del .zip de la entrega y lo ejecuta con los 12 pasos del Director.
$ErrorActionPreference = "Stop"
$zip = Get-ChildItem -Path "$env:USERPROFILE\Downloads" -Filter "contexto_zai_v7.5*.zip" |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $zip) { throw "No se encontro contexto_zai_v7.5*.zip en Descargas" }
$tmp = Join-Path $env:TEMP ("czai_v75_" + (Get-Random))
Expand-Archive -Path $zip.FullName -DestinationPath $tmp -Force
$script = Join-Path $tmp "contexto_zai\update_czai.ps1"
if (-not (Test-Path $script)) { throw "update_czai.ps1 no encontrado en el .zip" }
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& $script
```

**Resultado esperado:** el script `update_czai.ps1` (instanciado desde plantilla v1.2, NH15) ejecuta los 12 pasos del Director y produce veredicto JSON `{aprobado: true, items_fallados: []}` en `$env:USERPROFILE\Downloads\veredicto_contexto_zai_v7.5.json`. Si algún ítem falla, emite `.txt` legible con el problema y la entrega NO se aplica (umbral cero).

**Configuración del script instanciado (marcadores `<<...>>` sustituidos):**
- `$NombreProyecto = "contexto_zai"`
- `$VersionEntrega = "7.5"`
- `$RutaLocalProyecto = "C:\Python\Proyectos\contexto_zai"` (raíz local del repo del proyecto)
- `$RepoGitHub = "https://github.com/Juank6507/contexto_zai.git"`
- `$RamaPrincipal = "main"`
- `$ArchivosRequeridos`: los 9 archivos modificados + 7 tests nuevos + `update_czai.ps1` + `MANIFIESTO_ENTREGA.txt` + `1-LEER-PRIMERO.txt` + `worklog.md`.
- `$SentenciasPrueba`: los 36 checks de C-01..C-14 (grep + wc + pytest).
- `$TestsE2E`: `python -m pytest contexto_zai/tests/test_*_v75.py -v` (7 tests).
- `$CondicionesPrevias`: `python --version`.
- `$ComandosPortabilidad`: 6 comandos (uno por item P1-P6).
- `$FuenteDatos`: workspace real con `_metadata.json` y `_pending_tasks.json` (NH25).

---

## 8. Cumplimiento del baremo abarcador (§e del prompt)

| # | Requisito del baremo | Cumplimiento |
|---|---|---|
| 1 | Cobertura total — 14 criterios C-01..C-14 | ✓ §1 (14/14 criterios en 8 fases; 36/36 checks) |
| 2 | Orden de dependencia declarado con justificación | ✓ §2 (8 fases, 8 justificaciones encadenadas) |
| 3 | Detalle por fase — objetivo, archivos con líneas, tareas, verificación | ✓ §3 (8 fases, cada una con los 4 elementos) |
| 4 | Sin reescrituras (NH18) — cada tarea es quirúrgica | ✓ §3 (cada tarea marca líneas concretas; marcadores de líneas quirúrgicas declarados) |
| 5 | Factor 6 respetado — el plan declara qué NO se toca en cada fase | ✓ §4 (tabla por fase) |
| 6 | Portabilidad dual — cada comando verificable en Linux + Windows | ✓ §5 (P1-P6 con verificación por item) |
| 7 | Datos reales (NH25) — verificaciones contra workspace real | ✓ §3 (tests con `_metadata.json`, `_pending_tasks.json` reales; F8 Gauntlet con datos reales) |
| 8 | Verificación mecánica (GH-07) — cada fase termina con 1-3 comandos | ✓ §3 (cada fase con bloque `bash` de 2-8 comandos verificables) |
| 9 | Tests nuevos — `test_*_v75.py` que los criterios C-01..C-10 exigen | ✓ §6 (7 tests nuevos, tabla con criterio y fase) |
| 10 | Sentencia de lanzamiento PowerShell para el Director | ✓ §7 (script + configuración de marcadores) |

**Trazabilidad GH-13:** cada criterio C-01..C-14 está asignado a ≥1 fase en §1. El motor v1.9.0 verificará la trazabilidad al cargar.

---

## 9. Propuestas de re-conciliación (C1) detectadas — NO se implementan

Estas propuestas NO se implementan en v7.5 (NH18: parche quirúrgico sobre lo conciliado). Se explican para que el Crítico las valore en el siguiente ciclo C.

### C1.1 — `sys.path.insert(0, "/home/z/my-project")` en el daemon (NH21 + NH29)
- **Detección:** `mini-services/pipeline-daemon/index.py` línea 42 contiene `sys.path.insert(0, "/home/z/my-project")` — literal de ruta absoluta (NH21) y no portable a Windows (NH29 P1).
- **Impacto:** el daemon no arranca si el proyecto no vive en `/home/z/my-project` (típico en Windows: `C:\Users\...\my-project`).
- **Propuesta:** sustituir por `sys.path.insert(0, str(Path(__file__).resolve().parents[3]))` (sube 3 niveles desde `mini-services/pipeline-daemon/index.py` hasta la raíz del proyecto).
- **Alcance:** 1 línea quirúrgica en `mini-services/pipeline-daemon/index.py` línea 42.
- **No se implementa en v7.5** porque no está en el informe de conciliación (D1-D10 no lo mencionan). F1 NO toca la línea 42.

### C1.2 — `process/orchestrator.py` y la auditoría inicial (D8 vs v7.3 A5)
- **Detección:** D8 (daemon vigila y notifica carencias al agente) solapa parcialmente con v7.3 A5 (auditoría inicial comunica fallo al usuario). El informe v7.5 no aclara si D8 reemplaza o complementa A5.
- **Impacto:** si D8 reemplaza A5, `process/orchestrator.py` (factor 6 parcial) debe tocarse; si lo complementa, el daemon notifica al agente (D8) y `orchestrator` notifica al usuario (A5) — coexisten.
- **Propuesta:** aclarar en la próxima conciliación si D8 complementa o reemplaza A5. Mientras tanto, este plan asume **complementa** (D8 vigila y notifica al agente; A5 sigue notificando al usuario en la auditoría inicial del pipeline).
- **No se implementa en v7.5** porque el informe no resuelve el solape.

### C1.3 — Tests `test_*_v75.py` como inventario antes de P
- **Detección:** los criterios C-01..C-10 incluyen `test_existente` con nombres `test_*_v75.py` que aún no existen en `contexto_zai/tests/`.
- **Impacto:** los checks `test_existente` fallarán hasta que la fase que los exige cree los tests.
- **Propuesta:** este plan los crea en §6 como primer paso de la fase que los exige (F1: 3 tests, F2: 1 test, F3: 3 tests, F6: 1 test). El motor v1.9.0 GH-12 debe aceptar `test_existente` con `expected=exit 0` sólo tras la fase que los cablea; antes, el check es `inventario` (presencia del archivo de test).
- **No se implementa fuera de lo planificado en §6.**

### C1.4 — `/ampliar-contexto` y backward-compat (D6)
- **Detección:** D6 dice "los endpoints actuales que lanzan partes del pipeline (`/ampliar-contexto`, `/generar-archivos`, `/pipeline-run`, `/despachar-pending-tasks`) se revisan: los que son del camino 1 se integran en el pipeline; los que son del camino 2 se conservan como acceso del agente". v7.4 declaró `/ampliar-contexto` como backward-compatible.
- **Impacto:** si `/ampliar-contexto` se elimina (camino 1 integrado en `main()`), se rompe backward-compat declarada en v7.4. Si se conserva, ¿es camino 2 (acceso del agente) o camino 1 (lanza pipeline)?
- **Propuesta:** aclarar en la próxima conciliación. Mientras tanto, este plan asume que `/ampliar-contexto` se conserva como camino 2 (sólo consulta de metadatos del workspace, no ejecuta `ampliar_contexto()` directamente); la ejecución se hace vía `main()`.
- **No se implementa fuera de lo planificado en F1.**

---

**Pasa a la valoración del Crítico (el agente).**

**Fin del plan v7.5.**
