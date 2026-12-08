# Plan v7.5.2 — Eliminación de placeholders, auditoría de ausencia, SubprocesoArchivos condicional, daemon persiste opciones del Caso 4

**Versión:** 7.5.2
**Fecha:** 2026-12-07
**Estado:** Emitido por subagente P (Actuador); pendiente de ejecución por el agente implementador.
**Spec referenciada:** `Documentos/spec_recuperacion_contexto_v7.5.2.md` (482 líneas, 4 criterios C-17..C-20, 16 checks en catálogo cerrado).
**Previa:** v7.5.1 (commit `3433994`, re-clonado en `/home/z/my-project/contexto_zai/`). El `update_czai.ps1` actual declara `$VersionEntrega = "7.5.1"`; F5 lo actualiza a `"7.5.2"`.
**Conciliación base:** `download/informe_conciliacion_v7.5.2.md` (92 líneas, 4 decisiones D1-D4, orden de ataque D4→D2→D3→D1).
**Plan estructural de referencia:** `Documentos/plan_refactorizacion_v7.5.md` (8 fases F1-F8; este plan v7.5.2 reutiliza su forma —tabla de cobertura, orden de dependencia justificado, detalle por fase con líneas quirúrgicas, factor 6 por fase, NH29 P1-P6, tests nuevos, sentencia PowerShell— pero la reduce a 5 fases porque son 4 fixes quirúrgicos, no una reestructuración arquitectónica).
**Mapa conceptual:** `/home/z/my-project/mapa_conceptual_contexto_zai.html` (referencia v7.3, inalterada).
**Worklog:** sesión 20 (continúa tras la sesión de conciliación v7.5.2).
**Heurísticas aplicadas:** NH18 (parche quirúrgico), NH21 (sin hardcoding), NH25 (datos reales, no placeholders), NH29 (portabilidad dual, ver §6).
**Trazabilidad GH-13 (v1.9.0):** cada criterio C-17..C-20 está asignado a ≥1 fase en §1. El motor v1.9.0 lo verificará al cargar.

---

## 1. Mapeo fases → criterios (cobertura total 4/4)

| Fase | Módulo principal | Decisión (D) | Criterio que cierra | # checks asignados (spec §10) |
|---|---|---|---|---|
| **F1** | `generation/placeholder_replacer.py` + `pipeline_archivos.py` + `generation/estado_generator.py` + `pipeline_w3.py` (docstring) + tests legacy | **D4** | **C-17** (sin placeholders en código activo) | 5 (4 ausencia + 1 test_existente) |
| **F2** | `pipeline_auditoria.py` + `pipeline_d7.py` (enrutamiento granular) | **D2** | **C-18** (auditoría detecta archivos ausentes) | 4 (3 presencia + 1 test_existente) |
| **F3** | `pipeline.py` (guard) + `mini-services/pipeline-daemon/index.py` (`/generar-archivos`) | **D3** | **C-19** (SubprocesoArchivos condicional) | 3 (1 presencia + 1 AST + 1 test_existente) |
| **F4** | `mini-services/pipeline-daemon/index.py` (`main`) | **D1** | **C-20** (daemon persiste opciones del Caso 4) | 4 (3 presencia + 1 test_existente) |
| **F5** | Cierre + Gauntlet + empaquetado | (cierre) | **C-11..C-16** (mantenidos, verificación final) + 4 tests `test_*_v752.py` | 6 verificaciones (preservación C-11..C-16) + Gauntlet 16 checks |

**Cobertura total:** **4/4 criterios nuevos cubiertos** (C-17, C-18, C-19, C-20 cada uno en exactamente 1 fase — no hay criterios compartidos porque cada decisión toca un módulo distinto). **16/16 checks asignados** (5 + 4 + 3 + 4 = 16, exactamente los del catálogo cerrado de la spec §10).

**Criterios mantenidos (C-11..C-16, heredados de v7.3/v7.5/v7.5.1) — verificación en F5:**
- **C-11** — D7 no re-lanza W3 (v7.3 A4.1). F5 verifica ausencia de `_ciclo_w3` en `pipeline_d7.py`.
- **C-12** — D7 produce informe de incompletitud (v7.3 A4.3). F5 verifica presencia de `generar_informe_incompletitud`.
- **C-13** — Datos del Director por código (v7.3 A3.2). D4/F1 lo refuerza eliminando los marcadores `__DIRECTOR__`/`__EMAIL__`.
- **C-14** — Sin duplicación 00/03 (v7.3 A3.3). F5 verifica presencia de la referencia a `03_objetivo_proyecto.md` en `estado_generator.py` (línea 1094, no tocada).
- **C-15** — Orchestrator Caso 4 sin share_id (v7.5.1). F5 verifica que `process/orchestrator.py` no fue modificado (factor 6).
- **C-16** — VigilanteWorkspace monitor de progreso (v7.5.1). F5 verifica que `_VigilanteWorkspace` sigue presente (factor 6, D1 no lo toca).

**Reparto de archivos por fase (sin solapes):**
- `generation/placeholder_replacer.py` → F1 (eliminación completa).
- `pipeline_archivos.py` → F1 (líneas 218-239 paso 4, 433, ~890-1010 método `_reemplazar_placeholders_objetivo`).
- `generation/estado_generator.py` → F1 (líneas 1236, 1241, 1299-1305, 1353-1354, 1365, 1391: docstring + prompt W3).
- `pipeline_w3.py` → F1 (líneas 498, 1841: docstring que menciona `pendiente_enriquecer_w3`).
- `tests/test_secciones_estado_regex_w3_v72.py` → F1 (retirada/actualización del archivo completo).
- `pipeline_auditoria.py` → F2 (líneas 377-506, especialmente 398-401: bloque nuevo de verificación de existencia).
- `pipeline_d7.py` → F2 (líneas 48-57, 127-138: enrutamiento granular en `despachar_por_tipo`).
- `pipeline.py` → F3 (alrededores del alias línea 2591: guard `_es_cronologico` + `_hay_intercambios_nuevos`).
- `mini-services/pipeline-daemon/index.py` → F3 (líneas 273-285: `/generar-archivos` condicional) + F4 (líneas 530-579: `main` captura resultado + `_persistir_opciones_caso4`).
- `update_czai.ps1` → F5 (`$VersionEntrega = "7.5.2"` + 4 tests `$TestsE2E` + 16 `$SentenciasPrueba`).
- `MANIFIESTO_ENTREGA.txt`, `worklog.md` → F5 (regeneración).

**Sin solapes de líneas entre fases** — `index.py` se toca en F3 (endpoint `/generar-archivos`, líneas 273-285) y F4 (`main`, líneas 530-579); son regiones distintas del mismo archivo (NH18: dos intervenciones quirúrgicas aisladas, no una reescritura).

---

## 2. Orden de dependencia (justificación)

**Orden:** F1 → F2 → F3 → F4 → F5.

El orden coincide con el **orden de ataque conciliado** (informe v7.5.2 §4): D4 → D2 → D3 → D1, más F5 (cierre) al final. Cada fase se justifica por qué va antes que la siguiente:

1. **F1 (D4 — eliminar placeholders) primero.** D2 (auditoría) y D3 (SubprocesoArchivos condicional) operan sobre los 4 archivos de recuperación. Si los archivos se generan con marcadores `__MODELO_AGENTE__`, `__DIRECTOR__`, `__EMAIL__`, `__ACTA_NACIMIENTO` o `pendiente_enriquecer_w3:*`, la auditoría "ve" el archivo como existente (porque `exists()` devuelve `True`), pero su contenido está degradado; y SubprocesoArchivos regeneraría con placeholders. F1 garantiza que los archivos son reales (datos por código) o están vacíos + `pending_task` D9. **Sin F1, F2 y F3 fallan silenciosamente.**

2. **F2 (D2 — auditoría detecta ausencia) segundo.** Depende de F1: si los archivos se generan sin placeholders, la verificación de existencia explícita (`path.exists()`) en `auditar_workspace_completo` tiene sentido real —detecta archivos realmente ausentes, no "existentes pero degradados". Además, el enrutamiento granular en `despachar_por_tipo` (D2: 00/03 → `_generar_archivos_recuperacion`; 01 → `_regenerar_indice_tras_enriquecimiento`; 02 → `_consolidar_decisiones_llm`) sólo tiene sentido si los métodos de `SubprocesoArchivos` producen contenido real (F1). **Sin F2, los archivos ausentes no se detectan y el pipeline no los regenera.**

3. **F3 (D3 — SubprocesoArchivos condicional) tercero.** Depende de F2: si la auditoría detecta ausencia (F2) y D7 regenera vía el enrutamiento granular (F2), entonces la invocación proactiva de `SubprocesoArchivos._generar_archivos_recuperacion` (desde el pipeline y desde el endpoint `/generar-archivos`) debe ser **condicional** para no sobreescribir lo que D7 acaba de regenerar. La condicionalidad compara el timestamp del exchange más reciente de la fuente contra el timestamp del primer exchange del `bloque_01.md` — `bloque_01` tiene que estar bien generado (F1). **Sin F3, SubprocesoArchivos se ejecuta incondicionalmente y puede sobreescribir archivos correctos.**

4. **F4 (D1 — daemon persiste opciones del Caso 4) cuarto.** Es ortogonal a D4/D2/D3 (es sobre la captura del resultado del pipeline, no sobre los archivos de recuperación), pero se hace al final del código para que el Caso 4 (que dispara `main()` a capturar opciones) funcione sobre un pipeline ya corregido (sin placeholders, con auditoría detectando ausencia, con SubprocesoArchivos condicional). El endpoint `/elegir-opcion-contexto` ya existe (factor 6); D1 sólo añade la persistencia en `main()` y la lectura del `result.opciones`. **Sin F4, el Caso 4 del Orchestrator queda paralizado — el agente nunca ve las opciones.**

5. **F5 (cierre + Gauntlet + empaquetado) último.** Verifica que los 4 criterios nuevos (C-17..C-20) están cerrados por F1-F4, verifica que los 6 criterios mantenidos (C-11..C-16) no se rompieron, ejecuta el Gauntlet determinista con datos reales del workspace (NH25), actualiza `update_czai.ps1` a `$VersionEntrega = "7.5.2"`, regenera `MANIFIESTO_ENTREGA.txt` con SHA256, y añade la sesión al `worklog.md`. **Sin F5, no hay entrega — el Director no recibe el `.zip` con la sentencia PowerShell ejecutable.**

**Invariantes intactos durante toda la implementación (spec §2.8):**
- **Invariante 1 (mantenido de v7.5):** toda tarea con LLM pasa por el W3, que usa la cascada N1→N2→N3.
- **Invariante 2 (mantenido de v7.5):** el Crítico es un subagente lanzado por código (N1/N2) o por el agente (N3).
- **Invariante 3 (mantenido de v7.3 A4.1/A4.3):** el D7 no re-lanza W3 (C-11); produce informe de incompletitud (C-12).
- **Invariante 4 (mantenido de v7.3 A3.3):** los 4 archivos de recuperación (00, 01, 02, 03) son inalterables en su semántica.
- **Invariante 5 (mantenido de v7.5):** el pipeline es un grafo secuencial P1-P19; F3 añade un `if` (guard), no un paso paralelo.
- **Invariante 6 (nuevo v7.5.2 D4/F1):** ningún archivo del workspace sale con marcadores `__*__` ni `pendiente_enriquecer_w3:*`. Si el W3 no completa, la sección queda vacía + `pending_task` D9.
- **Invariante 7 (nuevo v7.5.2 D1/F4):** el daemon nunca descarta el resultado de `pipeline.run()`. Si trae opciones (Caso 4), se persisten en `_daemon_status.json` y el agente es notificado.

---

## 3. Detalle por fase

### F1 — Eliminación de placeholders (D4 / C-17)

**Decisión cerrada:** D4 (informe §2.D4).
**Criterio:** C-17 (spec §6, §10).
**Objetivo.** Eliminar TODO lo que sea generado por placeholder: el archivo `generation/placeholder_replacer.py` (completo), el método `SubprocesoArchivos._reemplazar_placeholders_objetivo` (completo), las 2 llamadas a ese método, los marcadores `__MODELO_AGENTE__`/`__DIRECTOR__`/`__EMAIL__`/`__ACTA_NACIMIENTO__` en plantillas y prompts, los marcadores `pendiente_enriquecer_w3:*` en docstrings, y los tests legacy que los esperan. Cuando el W3 no completa, la sección queda vacía y se genera `pending_task` con bundle completo D9. Los datos del Director (nombre, email) se rellenan por código (v7.3 A3.2/C-13), no por W3 ni por placeholder.

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `generation/placeholder_replacer.py` (1-127, archivo completo) — **eliminar el archivo entero.** Sin sustitución por otro reemplazador.
- `pipeline_archivos.py`:
  - **líneas 218-239** (`SubprocesoArchivos._generar_archivos_recuperacion` paso 4: plantilla del 03 con `__MODELO_AGENTE__`, `__DIRECTOR__`, `__ACTA_NACIMIENTO__` en líneas 224-225, 233 + llamada a `_reemplazar_placeholders_objetivo` en 239) — reescribir el paso 4: rellenar datos por código (`ZaiLLM().modelo` para el modelo; `PlatformAuth`/`CredentialManager` para Director y email; primer exchange cronológico del `bloque_01.md` para acta de nacimiento — o cadena vacía si no aplica) antes de `write_text`. Si un dato no está disponible, la sección queda vacía y se emite `_emit_pending_task(tipo="archivo_recuperacion_03", bundle_D9)`.
  - **línea 433** (segunda llamada a `_reemplazar_placeholders_objetivo` en `_collect_responses_and_finalize` u otro método) — **eliminar la llamada.**
  - **líneas ~890-1010** (método `_reemplazar_placeholders_objetivo` completo) — **eliminar el método entero.**
  - **Pasos 1-3 (líneas 51-217)** — **NO tocar (factor 6).** D4 sólo toca el paso 4.
- `generation/estado_generator.py`:
  - **líneas 1236, 1241, 1299-1305, 1353-1354, 1365, 1391** (docstring + prompt W3 que mencionan `__MODELO_AGENTE__`, `__DIRECTOR__`, `__EMAIL__`, `__ACTA_NACIMIENTO__`) — limpiar docstring y prompt: eliminar toda mención a marcadores `__*__`. El W3 genera contenido real o la sección queda vacía + `pending_task` D9.
  - **línea 1094** (`_secciones_g0_g1` G0.A referencia a `03_objetivo_proyecto.md`) — **NO tocar (C-14 preservar).**
- `pipeline_w3.py`:
  - **líneas 498, 1841** (docstring/comentario que menciona `pendiente_enriquecer_w3`) — limpiar docstring: eliminar mención al marcador. **No tocar `_ciclo_w3` cuerpo (factor 6).**
- `tests/test_secciones_estado_regex_w3_v72.py` (1-124, archivo completo) — actualizar o retirar tests que esperan `pendiente_enriquecer_w3:d4|a3|a4` (ya no se emiten desde v7.5 D4). Si se retiran, registrar la retirada en `tests/README.md` o como comentario en el commit.

**Tareas (quirúrgicas, NH18 — sin reescrituras):**
1. **Eliminar el archivo** `contexto_zai/generation/placeholder_replacer.py` (vía `git rm` o eliminación + `git add -A`).
2. **Eliminar el método** `SubprocesoArchivos._reemplazar_placeholders_objetivo` (~890-1010) en `pipeline_archivos.py`. Borrar el bloque `def _reemplazar_placeholders_objetivo(...)` entero.
3. **Eliminar las 2 llamadas** a `_reemplazar_placeholders_objetivo` en `pipeline_archivos.py` (líneas 239 y 433). Dejar el flujo del paso 4 intacto hasta el punto donde se invocaba el reemplazador; a partir de ahí, los datos se rellenan por código.
4. **Reescribir el paso 4** (líneas 218-239): sustituir los marcadores `__MODELO_AGENTE__`, `__DIRECTOR__`, `__ACTA_NACIMIENTO__` por interpolación real:
   - `modelo = ZaiLLM().modelo` (o el campo equivalente en `models.py`/`platforms/`).
   - `director = PlatformAuth(...).director_nombre` o `CredentialManager().get("director_nombre")` (lo que ya use v7.5.1 — verificar antes; si no existe, leer de `_metadata.json` campo `director.nombre`).
   - `email = ...` análogo, campo `director.email`.
   - `acta = ""` si no aplica, o el primer exchange cronológico del `bloque_01.md` si la plantilla lo requiere.
   - Si algún dato falta, dejar la sección del 03 con `""` y emitir `_emit_pending_task(tipo="archivo_recuperacion_03", bundle_D9={"task_id":..., "tipo":"archivo_recuperacion_03", "motivacion":"...", "contexto":{"workspace_dir":str(ws),"archivo_esperado":"03_objetivo_proyecto.md"}, "motivo_fallo":"dato_no_disponible:<campo>", "datos_entrada":{"campo":<campo>}, "intentos":0})`.
5. **Limpiar docstring y prompt** en `estado_generator.py` líneas 1236, 1241, 1299-1305, 1353-1354, 1365, 1391: eliminar toda mención a `__*__`. El W3 recibe el prompt sin instrucciones de placeholder; genera contenido real o devuelve `None`/vacío (que dispara `pending_task` D9 en el llamador).
6. **Limpiar docstring** en `pipeline_w3.py` líneas 498, 1841: eliminar `pendiente_enriquecer_w3`. No tocar el cuerpo de `_ciclo_w3`.
7. **Retirar o actualizar** `tests/test_secciones_estado_regex_w3_v72.py`. Preferimos **retirar** (los marcadores ya no se emiten desde v7.5 D4; el test es legacy). Registrar la retirada en el mensaje del commit.
8. **Crear el test nuevo** `tests/test_sin_placeholders_v752.py` (ver §7) — verificación de C-17.
9. **NO tocar** `indice_generator.py`, `decisiones_generator.py`, `recovery_generator.py`, `resumenes_generator.py`, `bloque_generator.py`, `contexto_generator.py`. **NO tocar** el cuerpo de `_ciclo_w3` (factor 6). **NO tocar** `estado_generator.py` línea 1094 (C-14).

**Verificación mecánica (Linux + Windows, NH29 P5+P6):**
```bash
# C-17 check 1 — placeholder_replacer.py no existe
test ! -f contexto_zai/generation/placeholder_replacer.py && echo "OK" || echo "FAIL"
# esperado: OK

# C-17 check 2 — ausencia de llamadas a _reemplazar_placeholders_objetivo y PlaceholderReplacer en código activo
grep -rnE "_reemplazar_placeholders_objetivo|placeholder_replacer|PlaceholderReplacer" contexto_zai/ --include="*.py" | grep -v "/tests/" | wc -l
# esperado: 0

# C-17 check 3 — ausencia de marcadores __*__ en código (incluye tests)
grep -rnE "__MODELO_AGENTE__|__DIRECTOR__|__EMAIL__|__ACTA_NACIMIENTO__" contexto_zai/ --include="*.py" | wc -l
# esperado: 0

# C-17 check 4 — ausencia de pendiente_enriquecer_w3 en código Y tests Y docstrings
grep -rnE "pendiente_enriquecer_w3" contexto_zai/ --include="*.py" | wc -l
# esperado: 0

# C-17 check 5 — test_existente
python3 -m pytest contexto_zai/tests/test_sin_placeholders_v752.py -v
# esperado: exit 0

# Compilación (sanidad, R11)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline_archivos.py', doraise=True); py_compile.compile('contexto_zai/generation/estado_generator.py', doraise=True); py_compile.compile('contexto_zai/pipeline_w3.py', doraise=True); print('OK')"
```

---

### F2 — Auditoría detecta archivos ausentes (D2 / C-18)

**Decisión cerrada:** D2 (informe §2.D2).
**Criterio:** C-18 (spec §6, §10).
**Objetivo.** `auditar_workspace_completo` verifica existencia explícita de cada uno de los 4 archivos de recuperación (00, 01, 02, 03). Si falta alguno, emite `pending_task` con `tipo` específico (`archivo_recuperacion_00`, `_01`, `_02`, `_03`) y bundle completo D9 (`task_id`, `tipo`, `motivación`, `contexto`, `motivo_fallo`, `datos_entrada`, `intentos`). El enrutamiento en `pipeline_d7.despachar_por_tipo` se granula: 00/03 → `_generar_archivos_recuperacion`; 01 → `_regenerar_indice_tras_enriquecimiento`; 02 → `_consolidar_decisiones_llm`.

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `pipeline_auditoria.py`:
  - **líneas 377-506** (`AuditorWorkspace.auditar_workspace_completo`, especialmente 398-401 docstring) — añadir bloque explícito ANTES de delegar a `auditar_calidad`: para cada uno de los 4 archivos (`00_estado_actual.md`, `01_indice_recuperacion.md`, `02_decisiones_clave.md`, `03_objetivo_proyecto.md`), `if not (ws / nombre).exists(): _emit(tipo=f"archivo_recuperacion_0X", ...)`. El bundle D9 de cada pending task: `task_id` (uuid4), `tipo`, `motivación` ("Regenerar archivo de recuperación 0X ausente"), `contexto` (`{"workspace_dir": str(ws), "archivo_esperado": nombre}`), `motivo_fallo` ("archivo_ausente"), `datos_entrada` (`{"ruta_esperada": str(ws / nombre)}`), `intentos` (0).
  - **Cuerpo de `auditar_calidad` (280-360), `auditar_bloques` (202), `auditar_metadata` (239)** — **NO tocar (factor 6).** D2 sólo añade el bloque nuevo en `auditar_workspace_completo`.
- `pipeline_d7.py`:
  - **líneas 48-57** (`TIPO_A_MODULO` mapa) — verificar que `archivo_recuperacion_00..03` están mapeados a `"SubprocesoArchivos"` (ya lo están en v7.5.1).
  - **líneas 127-138** (rama `SubprocesoArchivos` en `despachar_por_tipo`) — granular:
    - `if tipo in ("archivo_recuperacion_00", "archivo_recuperacion_03"): SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)`.
    - `elif tipo == "archivo_recuperacion_01": SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=ws)`.
    - `elif tipo == "archivo_recuperacion_02": SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=ws)`.
  - **`_bucle_d7` / `_bucle_d7_completitud`** — **NO tocar (factor 6).** D2 sólo granula `despachar_por_tipo`.

**Tareas (quirúrgicas, NH18):**
1. En `pipeline_auditoria.py:auditar_workspace_completo` (377-506), añadir un bloque nuevo (~20-30 líneas) ANTES de la llamada a `auditar_calidad`. El bloque define la lista de los 4 archivos esperados y, para cada uno, `if not (ws / nombre).exists(): _emit(tipo=..., bundle_D9=...)`. El `_emit` es el mecanismo existente de `AuditorWorkspace` para publicar pending tasks (verificar su firma antes; si no existe un `_emit`, usar el helper que v7.5.1 ya tenga para emitir pending tasks desde la auditoría).
2. Asegurar que el `_emit` o helper construye el bundle D9 con los 7 campos: `task_id` (`str(uuid.uuid4())`), `tipo`, `motivacion`, `contexto`, `motivo_fallo`, `datos_entrada`, `intentos`.
3. En `pipeline_d7.py:despachar_por_tipo` (127-138), sustituir la invocación incondicional `SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)` por el bloque granular (3 ramas `if`/`elif` según `tipo`).
4. Verificar que `SubprocesoArchivos._regenerar_indice_tras_enriquecimiento` y `SubprocesoArchivos._consolidar_decisiones_llm` existen y aceptan `workspace_dir` (deben existir desde v7.0/v7.5; si no, levantar error en F2 antes de cablear — el plan asume que existen por el docstring de `pipeline_auditoria.py:400-401` que ya los menciona).
5. **NO tocar** `auditar_calidad` cuerpo. **NO tocar** `auditar_bloques`, `auditar_metadata`. **NO tocar** `verification/verifier.py`.
6. **Crear el test nuevo** `tests/test_auditoria_detecta_archivos_ausentes_v752.py` (ver §7) — verificación de C-18: crea un workspace temporal sin uno de los 4 archivos, ejecuta `auditar_workspace_completo`, verifica que se emite una `pending_task` con `tipo=archivo_recuperacion_0X` y bundle D9 completo.

**Verificación mecánica (Linux + Windows):**
```bash
# C-18 check 1 — auditar_workspace_completo verifica existence de los 4 archivos
grep -nE "00_estado_actual\.md.*exists\(\)|01_indice_recuperacion\.md.*exists\(\)|02_decisiones_clave\.md.*exists\(\)|03_objetivo_proyecto\.md.*exists\(\)" contexto_zai/pipeline_auditoria.py | wc -l
# esperado: ≥4 (uno por archivo)

# C-18 check 2 — pending_task emitida con tipo archivo_recuperacion_0X
grep -nE "archivo_recuperacion_0[0-3]" contexto_zai/pipeline_auditoria.py | wc -l
# esperado: ≥4

# C-18 check 3 — D7 enruta 01 → _regenerar_indice_tras_enriquecimiento y 02 → _consolidar_decisiones_llm
grep -nE "SubprocesoArchivos\._regenerar_indice_tras_enriquecimiento|SubprocesoArchivos\._consolidar_decisiones_llm" contexto_zai/pipeline_d7.py | wc -l
# esperado: ≥2

# C-18 check 4 — test_existente
python3 -m pytest contexto_zai/tests/test_auditoria_detecta_archivos_ausentes_v752.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline_auditoria.py', doraise=True); py_compile.compile('contexto_zai/pipeline_d7.py', doraise=True); print('OK')"
```

---

### F3 — SubprocesoArchivos condicional (D3 / C-19)

**Decisión cerrada:** D3 (informe §2.D3).
**Criterio:** C-19 (spec §6, §10).
**Objetivo.** `SubprocesoArchivos._generar_archivos_recuperacion` se invoca sólo cuando: (1) el chat es cronológico (estructura de exchanges con timestamps), Y (2) el exchange más reciente de la fuente es más reciente que el primer exchange del `bloque_01.md` del contexto existente (hay intercambios nuevos que actualizar). Si la fuente no es cronológica o no hay intercambios nuevos, no se invoca. La condicionalidad aplica a la invocación proactiva del pipeline y a la del endpoint `/generar-archivos` del daemon (la invocación reactiva desde `despachar_por_tipo` en D7, cableada en F2, NO es condicional — D7 despacha pending tasks explícitas emitidas por la auditoría F2).

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `pipeline.py`:
  - **Sitio de invocación de `SubprocesoArchivos._generar_archivos_recuperacion`** (alrededores del alias línea 2591, donde `ContextoPipeline.run` lo invoca) — envolver la invocación en un `if`:
    ```python
    if _es_cronologico(fuente) and _hay_intercambios_nuevos(fuente, ws):
        SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)
    ```
  - **Añadir 2 funciones helper** (`_es_cronologico(fuente) -> bool` y `_hay_intercambios_nuevos(fuente, ws) -> bool`) en el módulo `pipeline.py` o en un helper de `processing/` si v7.5.1 ya tiene un sitio para ellas. `_es_cronologico` verifica que la fuente tiene estructura de exchanges con timestamps. `_hay_intercambios_nuevos` lee el `bloque_01.md` del workspace, extrae el timestamp del primer exchange, lo compara con el timestamp del exchange más reciente de la fuente; devuelve `True` si la fuente es más reciente.
  - **No introducir pasos paralelos** (Invariante 5). El `if` es un guard secuencial, no un `ThreadPoolExecutor`.
- `mini-services/pipeline-daemon/index.py`:
  - **líneas 273-285** (`Handler.do_POST` endpoint `/generar-archivos`) — el endpoint debe respetar la misma condicionalidad: si no es cronológico o no hay intercambios nuevos, retornar `{"skipped": true, "motivo": "fuente_no_cronologica" o "sin_intercambios_nuevos"}` sin invocar `SubprocesoArchivos._generar_archivos_recuperacion`.
  - **`/elegir-opcion-contexto` (líneas 165, 381-481)** — **NO tocar (factor 6).** D3 sólo toca `/generar-archivos`.

**Tareas (quirúrgicas, NH18):**
1. En `pipeline.py`, implementar `_es_cronologico(fuente) -> bool`. La "fuente" es el chat crudo (lista de exchanges). Cronológico = cada exchange tiene un campo `timestamp` (ISO8601) o equivalente. Si la fuente no tiene estructura de exchanges o no tiene timestamps, devuelve `False`.
2. En `pipeline.py`, implementar `_hay_intercambios_nuevos(fuente, ws) -> bool`. Lee `ws / "bloque_01.md"`, extrae el timestamp del primer exchange (con un regex portátil sobre el encabezado del bloque — el formato es el de v7.0+ `bloque_generator.py`). Compara contra el timestamp del exchange más reciente de la fuente. Devuelve `True` si la fuente es estrictamente más reciente.
3. Envolver la invocación `SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)` en `ContextoPipeline.run` (alrededores de la línea 2591) dentro del `if _es_cronologico(fuente) and _hay_intercambios_nuevos(fuente, ws):`.
4. En `mini-services/pipeline-daemon/index.py:Handler.do_POST` `/generar-archivos` (273-285), añadir el mismo guard antes de invocar `SubprocesoArchivos._generar_archivos_recuperacion`. Si el guard falla, devolver `200 OK` con `{"skipped": true, "motivo": ...}` (no error — el endpoint funciona, sólo decide no invocar).
5. **NO tocar** `pipeline_d7.despachar_por_tipo` (ya cableado en F2; la condicionalidad NO aplica a D7 porque D7 despacha pending tasks explícitas, no invocación proactiva).
6. **NO tocar** `process/recovery_cycle.py`, `process/incremental_cycle.py`, `pipeline_archivos.SubprocesoArchivos._generar_archivos_recuperacion` cuerpo (factor 6 — D3 añade condicionalidad FUERA del método, no dentro).
7. **Crear el test nuevo** `tests/test_subproceso_archivos_condicional_v752.py` (ver §7) — verificación de C-19: 2 escenarios (cronológico con intercambios nuevos → invoca; no cronológico o sin intercambios nuevos → no invoca).

**Verificación mecánica (Linux + Windows):**
```bash
# C-19 check 1 — el pipeline compara timestamps antes de invocar SubprocesoArchivos
grep -nE "timestamp.*bloque_01|bloque_01.*timestamp|cronologico|intercambios_nuevos" contexto_zai/pipeline.py | wc -l
# esperado: ≥1

# C-19 check 2 — la invocación a SubprocesoArchivos._generar_archivos_recuperacion está dentro de un If (AST)
python3 -c "
import ast
src = open('contexto_zai/pipeline.py', encoding='utf-8').read()
tree = ast.parse(src)
found = False
for node in ast.walk(tree):
    if isinstance(node, ast.If):
        for w in ast.walk(node):
            if isinstance(w, ast.Call) and isinstance(w.func, ast.Attribute) and w.func.attr == '_generar_archivos_recuperacion':
                found = True
print('OK' if found else 'FAIL')
"
# esperado: OK

# C-19 check 3 — test_existente
python3 -m pytest contexto_zai/tests/test_subproceso_archivos_condicional_v752.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/pipeline.py', doraise=True); py_compile.compile('contexto_zai/mini-services/pipeline-daemon/index.py', doraise=True); print('OK')"
```

---

### F4 — Daemon persiste opciones del Caso 4 (D1 / C-20)

**Decisión cerrada:** D1 (informe §2.D1).
**Criterio:** C-20 (spec §6, §10).
**Objetivo.** `main()` del daemon captura el resultado de `_pipeline_run(...)`. Si `result.reason == "workspace_exists_chat_id_differs"` (Caso 4 del `Orchestrator.activate()`) con `result.opciones`, las persiste en `_daemon_status.json` con `status="waiting_for_agent"`, `motivo="workspace_exists_chat_id_differs"`, `opciones=[...]`, `updated_at=<ISO8601>`. El agente lee `_daemon_status.json`, ve las opciones, pregunta al Director. El Director responde vía `POST /elegir-opcion-contexto` (ya existe — factor 6). El agente actúa como intermediario.

**Archivos tocados (líneas quirúrgicas — ver spec §3, §8):**
- `mini-services/pipeline-daemon/index.py`:
  - **líneas 530-579** (`main`, especialmente 543-558 hilo `_disparar_pipeline`) — `main()` lanza `_pipeline_run(...)` en un hilo daemon; v7.5.1 descarta el resultado. F4 captura el resultado y, si trae opciones del Caso 4, llama a `_persistir_opciones_caso4(result.opciones, workspace_dir=WORKSPACE_DIR)`.
  - **Añadir 1 función helper nueva** `_persistir_opciones_caso4(opciones: list, workspace_dir: Path) -> None` (~10-15 líneas) que escribe `_daemon_status.json` con `{"status": "waiting_for_agent", "motivo": "workspace_exists_chat_id_differs", "opciones": [...], "updated_at": <ISO8601>}` vía `Path(workspace_dir) / "_daemon_status.json"` y `path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")`.
  - **`/elegir-opcion-contexto` (líneas 165, 381-481)** — **NO tocar (factor 6).** El endpoint ya existe y funciona; D1 no lo modifica.
  - **`_read_carencias` (494-508)** — **NO tocar (factor 6).** Ya lee `_daemon_status.json`; D1 añade escritura desde `main()`, no modifica la lectura.
  - **`_VigilanteWorkspace` (582-650)** — **NO tocar (factor 6).** C-16 (v7.5.1) lo definió como monitor de progreso; D1 escribe `_daemon_status.json` desde `main()`, no desde el vigilante.
  - **línea 42** (`sys.path.insert(0, "/home/z/my-project")`) — **NO tocar.** Excepción NH29 P1 conocida y aceptada (propuesta C1.1 de v7.5, fuera del informe v7.5.2 D1-D4).

**Tareas (quirúrgicas, NH18):**
1. En `main()` (530-579), modificar el hilo daemon que lanza `_pipeline_run(...)`. Capturar el resultado: `result = _pipeline_run(...)` (en lugar de descartarlo). Tras la llamada (dentro del `try` del hilo), inspeccionar:
   ```python
   if result and getattr(result, "reason", "") == "workspace_exists_chat_id_differs" and getattr(result, "opciones", None):
       _persistir_opciones_caso4(result.opciones, workspace_dir=WORKSPACE_DIR)
   ```
2. Implementar `_persistir_opciones_caso4(opciones: list, workspace_dir: Path) -> None`:
   ```python
   def _persistir_opciones_caso4(opciones, workspace_dir):
       from datetime import datetime, timezone
       payload = {
           "status": "waiting_for_agent",
           "motivo": "workspace_exists_chat_id_differs",
           "opciones": list(opciones),
           "updated_at": datetime.now(timezone.utc).isoformat(),
       }
       path = Path(workspace_dir) / "_daemon_status.json"
       path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
   ```
   Colocar la función como helper de módulo (no dentro de una clase) para que `main()` la pueda invocar sin instanciación.
3. Verificar que `Orchestrator.activate()` (en `process/orchestrator.py`) efectivamente devuelve un objeto con `reason` y `opciones` en el Caso 4 (factor 6 — no se toca `orchestrator.py`, sólo se consume su contrato). Si el contrato cambia (campo `reason` se llama diferente), levantar error en F4 antes de cablear.
4. Verificar que el hilo daemon captura excepciones (no tumba el daemon si `_pipeline_run` lanza) — el `try/except` existente en v7.5.1 (líneas 543-558) se mantiene; sólo se añade la captura del resultado dentro del `try`.
5. **NO tocar** `/elegir-opcion-contexto`, `_read_carencias`, `_VigilanteWorkspace`, `process/orchestrator.py`.
6. **Crear el test nuevo** `tests/test_daemon_persiste_opciones_caso4_v752.py` (ver §7) — verificación de C-20: mockea `Orchestrator.activate()` para devolver Caso 4 con 4 opciones, ejecuta `main()` (o sólo la función helper `_persistir_opciones_caso4`), verifica que `_daemon_status.json` se escribe con `status=waiting_for_agent` y `opciones` con 4 elementos.

**Verificación mecánica (Linux + Windows):**
```bash
# C-20 check 1 — main() captura el resultado de _pipeline_run
grep -nE "result\s*=\s*_pipeline_run\(|result\s*=\s*pipeline\.run\(" contexto_zai/mini-services/pipeline-daemon/index.py | wc -l
# esperado: ≥1

# C-20 check 2 — main() escribe _daemon_status.json con status=waiting_for_agent cuando Caso 4
grep -nE "waiting_for_agent|workspace_exists_chat_id_differs" contexto_zai/mini-services/pipeline-daemon/index.py | wc -l
# esperado: ≥1

# C-20 check 3 — /elegir-opcion-contexto sigue existiendo (factor 6, no se toca)
grep -nE "/elegir-opcion-contexto" contexto_zai/mini-services/pipeline-daemon/index.py | wc -l
# esperado: ≥1 (sin cambios)

# C-20 check 4 — test_existente
python3 -m pytest contexto_zai/tests/test_daemon_persiste_opciones_caso4_v752.py -v
# esperado: exit 0

# Compilación (sanidad)
python3 -c "import py_compile; py_compile.compile('contexto_zai/mini-services/pipeline-daemon/index.py', doraise=True); print('OK')"
```

---

### F5 — Cierre + Gauntlet + empaquetado

**Decisión cerrada:** ninguna (cierre de las 4 decisiones D1-D4 + verificación de los 6 criterios mantenidos C-11..C-16).
**Criterio:** verificación de C-11..C-16 (mantenidos) + 16 checks del Gauntlet C-17..C-20.
**Objetivo.** Verificar que las 4 fases anteriores cerraron C-17..C-20 sin romper C-11..C-16. Ejecutar el Gauntlet determinista con datos reales del workspace (NH25). Actualizar `update_czai.ps1` a `$VersionEntrega = "7.5.2"`. Regenerar `MANIFIESTO_ENTREGA.txt` con SHA256. Añadir la sesión al `worklog.md`. Empaquetar el `.zip` para la entrega al Director.

**Archivos tocados:**
- `update_czai.ps1` — actualizar `$VersionEntrega = "7.5.2"`. Añadir los 4 tests `test_*_v752.py` a `$TestsE2E`. Añadir las 16 sentencias de C-17..C-20 a `$SentenciasPrueba`. Instanciar desde plantilla v1.2 (NH15) si el archivo actual lo está; si ya está instanciado, editar los marcadores.
- `MANIFIESTO_ENTREGA.txt` — regenerar con SHA256 desde zip bytes.
- `worklog.md` — añadir la sesión 20 (v7.5.2): 4 decisiones D1-D4, 4 criterios C-17..C-20, 5 fases, 9 archivos Python modificados + 1 eliminado + 1 test retirado + 4 tests nuevos.

**Tareas:**
1. **Verificación C-11** (D7 no re-lanza W3): `grep -nE "_ciclo_w3" contexto_zai/pipeline_d7.py | wc -l` → 0 (ausencia). F1-F4 no tocan `pipeline_d7._bucle_d7`; este check debe seguir pasando.
2. **Verificación C-12** (D7 informe incompletitud): `grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py` → ≥1 (presencia). F2 sólo granula `despachar_por_tipo`; este check debe seguir pasando.
3. **Verificación C-13** (datos Director por código): `grep -rnE "Director \(email no disponible\)|A definir por el Director" contexto_zai/ --include="*.py" | wc -l` → 0 (ausencia). F1 elimina los placeholders `__DIRECTOR__`/`__EMAIL__`; los datos se rellenan por código vía `PlatformAuth`/`CredentialManager`.
4. **Verificación C-14** (sin duplicación 00/03): `grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py` → ≥1 (presencia). F1 NO toca la línea 1094.
5. **Verificación C-15** (Orchestrator Caso 4 sin share_id): `git diff 3433994 -- contexto_zai/process/orchestrator.py` → vacío (factor 6 respetado).
6. **Verificación C-16** (VigilanteWorkspace monitor de progreso): `grep -nE "_VigilanteWorkspace|class VigilanteWorkspace" contexto_zai/mini-services/pipeline-daemon/index.py` → ≥1 (presencia). F4 NO toca el vigilante.
7. **Gauntlet completo (16 checks):** ejecutar los 4 criterios C-17..C-20 con sus 16 checks (5 + 4 + 3 + 4 = 16) contra el workspace real `_metadata.json` activo (NH25). Veredicto JSON `{"aprobado": true, "items_fallados": []}`.
8. **Compilación Python (sanidad, R11):** `python3 -c "import py_compile; [py_compile.compile(f'contexto_zai/{p}', doraise=True) for p in ['mini-services/pipeline-daemon/index.py','pipeline_archivos.py','pipeline_auditoria.py','pipeline_d7.py','pipeline.py','generation/estado_generator.py','pipeline_w3.py']]; print('OK')"` — los 7 archivos Python modificados/verificados (F1 toca `pipeline_archivos.py`, `estado_generator.py`, `pipeline_w3.py`; F2 toca `pipeline_auditoria.py`, `pipeline_d7.py`; F3 toca `pipeline.py`, `index.py`; F4 toca `index.py`).
9. **Actualizar `update_czai.ps1`:**
   - `$VersionEntrega = "7.5.2"`.
   - `$TestsE2E`: `python -m pytest contexto_zai/tests/test_*_v752.py -v` (4 tests).
   - `$SentenciasPrueba`: las 16 sentencias de C-17..C-20 (grep + wc + pytest + AST).
   - `$ArchivosRequeridos`: los 7 archivos Python modificados + `generation/placeholder_replacer.py` (eliminado — se verifica ausencia) + 4 tests nuevos + `update_czai.ps1` + `MANIFIESTO_ENTREGA.txt` + `1-LEER-PRIMERO.txt` + `worklog.md`.
10. **Empaquetar `.zip` sin `.git` (L022).** Sentencias con prefijo `contexto_zai.` + `PYTHONPATH=parent` (L023).
11. **`git add && git commit -m "v7.5.2: D1-D4 fixes quirúrgicos sobre v7.5.1 (placeholders, auditoría ausencia, SubprocesoArchivos condicional, daemon Caso 4)"`.**
12. **Generar `MANIFIESTO_ENTREGA.txt`** con SHA256 desde zip bytes.
13. **Añadir sesión 20 al `worklog.md`** con el resumen de las 5 fases.

**Verificación mecánica (Linux + Windows):**
```bash
# C-11 ausencia (D7 no re-lanza W3)
grep -nE "_ciclo_w3" contexto_zai/pipeline_d7.py | wc -l  # → 0
# C-12 presencia (D7 informe incompletitud)
grep -nE "generar_informe_incompletitud" contexto_zai/pipeline_d7.py  # → ≥1
# C-13 ausencia (datos Director por código)
grep -rnE "Director \(email no disponible\)|A definir por el Director" contexto_zai/ --include="*.py" | wc -l  # → 0
# C-14 presencia (sin duplicación 00/03)
grep -nE "03_objetivo_proyecto\.md" contexto_zai/generation/estado_generator.py  # → ≥1
# C-15 (Orchestrator no modificado)
git diff 3433994 -- contexto_zai/process/orchestrator.py | wc -l  # → 0
# C-16 presencia (VigilanteWorkspace intacto)
grep -nE "_VigilanteWorkspace|class VigilanteWorkspace" contexto_zai/mini-services/pipeline-daemon/index.py  # → ≥1

# Gauntlet C-17..C-20 (16 checks) — re-ejecutar los 4 bloques de F1-F4
python3 -m pytest contexto_zai/tests/test_*_v752.py -v  # → 4 tests, exit 0

# Compilación (sanidad)
python3 -c "import py_compile; [py_compile.compile(f'contexto_zai/{p}', doraise=True) for p in ['mini-services/pipeline-daemon/index.py','pipeline_archivos.py','pipeline_auditoria.py','pipeline_d7.py','pipeline.py','generation/estado_generator.py','pipeline_w3.py']]; print('OK')"
```

---

## 4. Lo que NO se toca (factor 6 por fase)

| Fase | NO se toca (factor 6 — grafos internos protegidos) |
|---|---|
| **F1** | `pipeline_archivos.SubprocesoArchivos._generar_archivos_recuperacion` pasos 1-3 (líneas 51-217: archivos 00, 02, 01). `generation/estado_generator.py` línea 1094 (C-14, ref `03_objetivo_proyecto.md`). `indice_generator.py`, `decisiones_generator.py`, `recovery_generator.py`, `resumenes_generator.py`, `bloque_generator.py`, `contexto_generator.py`. `pipeline_w3._ciclo_w3` cuerpo (factor 6 — F1 sólo limpia docstring). Rechazos placeholder del Crítico en `pipeline_w3.py` líneas 322-395 (defensas del Crítico subagente, no emisiones — se mantienen). |
| **F2** | `pipeline_auditoria.auditar_calidad` cuerpo (líneas 280-360). `auditar_bloques` (202), `auditar_metadata` (239). `verification/verifier.py`. `pipeline_d7._bucle_d7` / `_bucle_d7_completitud` (factor 6 — F2 sólo granula `despachar_por_tipo`). `TIPO_A_MODULO` mapa (sólo se verifica, no se modifica). |
| **F3** | `process/recovery_cycle.py`, `process/incremental_cycle.py`. `pipeline_archivos.SubprocesoArchivos._generar_archivos_recuperacion` cuerpo (D3 añade condicionalidad FUERA del método, no dentro). `pipeline_d7.despachar_por_tipo` (ya cableado en F2; la condicionalidad NO aplica a D7). `mini-services/pipeline-daemon/index.py:/elegir-opcion-contexto` (líneas 165, 381-481 — factor 6). |
| **F4** | `mini-services/pipeline-daemon/index.py:/elegir-opcion-contexto` (165, 381-481). `_read_carencias` (494-508). `_VigilanteWorkspace` (582-650). `process/orchestrator.py` (4 opciones del Flujo 3 — factor 6). `subagents/launcher.py`, `subagents/_task_bridge.py`. `models.py`. `pipeline_cascada.py` (cascada N1→N2→N3). Línea 42 (`sys.path.insert(0, "/home/z/my-project")` — excepción NH29 P1, propuesta C1.1 fuera del informe). |
| **F5** | Ningún archivo de código Python. Sólo `update_czai.ps1`, `MANIFIESTO_ENTREGA.txt`, `worklog.md`. Verifica (no modifica) los 7 archivos Python tocados en F1-F4 y los 6 criterios mantenidos C-11..C-16. |

**Regla NH6 (recordatorio):** cualquier modificación fuera de la intervención quirúrgica declarada en §3 se considera violación del factor 6 y bloquea el paso a I (implementación).

**Grafos internos protegidos (espejo de spec §7):** grafo de cascada N1→N2→N3 (`pipeline_cascada.py`); `CicloW3._ciclo_w3` (`pipeline_w3.py`); `CicloD7._bucle_d7`/`_bucle_d7_completitud` (`pipeline_d7.py`); los 4 archivos de recuperación en su semántica (00-03); el pipeline como grafo secuencial P1-P19; la abstracción `platforms/`; el `RotatingFileHandler` existente; `subagents/launcher.py` y `subagents/_task_bridge.py`; `process/orchestrator.py` (4 opciones del Flujo 3); el endpoint `/elegir-opcion-contexto`; el `_VigilanteWorkspace`; `models.py`; el logger unificado P1-P19 con I/O data.

---

## 5. Portabilidad dual NH29 (P1-P6, viaja SIEMPRE dentro del ítem c)

La portabilidad dual viaja SIEMPRE dentro del ítem c. Aplicada por fase:

- **[P1] Imports sin rutas absolutas ni dependencias exclusivas de un solo entorno.**
  - Verificación: `grep -rnE "^import\s+/|^from\s+/" contexto_zai/ --include="*.py"` → 0.
  - Excepción conocida y aceptada (pendiente de re-conciliación futura C1.1): `mini-services/pipeline-daemon/index.py` línea 42 `sys.path.insert(0, "/home/z/my-project")`. v7.5 §11 C1.1 la declaró como propuesta; v7.5.2 no la resuelve (no está en el informe de conciliación v7.5.2 D1-D4). F4 NO toca la línea 42 (factor 6).
  - F1 no introduce nuevas rutas absolutas: el reemplazo de placeholders se hace por código con `ZaiLLM()`, `PlatformAuth`/`CredentialManager`, y el primer exchange cronológico se lee del `bloque_01.md` del workspace (ruta relativa al workspace).
  - F4 no hardcodea opciones del Caso 4; las lee de `result.opciones` que devuelve `Orchestrator.activate()`.
- **[P2] Rutas relativas a la raíz del proyecto; separadores portables (`pathlib.Path`).**
  - Verificación: `grep -rnE "os\.path\.join\(|\"\\\\\"" contexto_zai/ --include="*.py" | grep -v "platforms/"` → 0 o justificado.
  - F1: las rutas a plantillas y al `bloque_01.md` usan `Path(ws) / nombre`.
  - F2: `(ws / "00_estado_actual.md").exists()` etc. — portable.
  - F3: `ws / "bloque_01.md"` — portable.
  - F4: `Path(workspace_dir) / "_daemon_status.json"` — portable.
- **[P3] Textos y código en UTF-8 sin BOM; escrituras con `encoding="utf-8"` declarada.**
  - Verificación: `grep -rnE "\.write_text\(|\.read_text\(|open\(" contexto_zai/ --include="*.py" | grep -v "encoding="` → 0 o justificado.
  - F1: `objetivo_path.write_text(plantilla, encoding="utf-8")` (ya presente en v7.5.1, se preserva).
  - F4: `path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")`.
- **[P4] Fines de línea LF.**
  - Verificación: `file contexto_zai/mini-services/pipeline-daemon/index.py` → "ASCII text" o "UTF-8 Unicode text" (sin "with CRLF line terminators").
  - El editor del sandbox escribe LF por defecto; `.gitattributes` no fuerza CRLF. F1-F5 respetan LF.
- **[P5] Sentencias de prueba y tests del baremo ejecutables en AMBOS entornos (Linux + Windows).**
  - Verificación: `python3 -m pytest contexto_zai/tests/test_*_v752.py -v` en Linux + `python -m pytest contexto_zai/tests/test_*_v752.py -v` en Windows PowerShell.
  - Equivalentes de grep en Windows: `Select-String -Path contexto_zai/pipeline_archivos.py -Pattern "__MODELO_AGENTE__"`.
  - El check AST de C-19 (F3 check 2) usa `python3 -c "import ast, ..."` — portable (Windows: `python -c "import ast, ..."`).
- **[P6] Ningún comando del baremo que solo exista en uno de los dos entornos.**
  - Verificación: revisión manual de §3 — todos los comandos usan `grep` (disponible vía `Select-String` en PowerShell o `findstr` en cmd), `python3`/`python` (intercambiables), `test -f` (en Windows: `Test-Path`), o `pytest` (intercambiable).
  - Excepción: `curl` no se usa en v7.5.2 (los criterios son `grep`/`python -c`/`test_existente`).

---

## 6. Tests nuevos a crear (los `test_*_v752.py` que los criterios exigen)

Se crean en `contexto_zai/tests/`. Cada test debe ser portable (P1-P6), usar `pathlib.Path`, `encoding="utf-8"`, y datos reales del workspace o un workspace temporal con `_metadata.json` (NH25). Cada test se crea en la fase que cierra su criterio (la fase P — implementación — lo cablea).

| Test | Criterio que cierra | Fase que lo crea | Descripción |
|---|---|---|---|
| `tests/test_sin_placeholders_v752.py` | **C-17** | F1 | Verifica ausencia de placeholders en código activo: (a) `placeholder_replacer.py` no existe (`test -f` vía `pathlib.Path(...).exists()` → `False`); (b) `grep` simbólico sobre `contexto_zai/` con `pathlib` recorre los `.py` y verifica 0 ocurrencias de `_reemplazar_placeholders_objetivo`, `placeholder_replacer`, `PlaceholderReplacer`, `__MODELO_AGENTE__`, `__DIRECTOR__`, `__EMAIL__`, `__ACTA_NACIMIENTO__`, `pendiente_enriquecer_w3`. |
| `tests/test_auditoria_detecta_archivos_ausentes_v752.py` | **C-18** | F2 | Crea un workspace temporal (`tmp_path`) con `_metadata.json` válido (NH25) sin uno de los 4 archivos de recuperación. Ejecuta `AuditorWorkspace.auditar_workspace_completo(ws)`. Verifica que se emite una `pending_task` con `tipo=archivo_recuperacion_0X` (X = índice del archivo ausente) y bundle D9 completo (`task_id`, `tipo`, `motivacion`, `contexto`, `motivo_fallo`, `datos_entrada`, `intentos`). Repite para los 4 archivos. |
| `tests/test_subproceso_archivos_condicional_v752.py` | **C-19** | F3 | 2 escenarios: (a) fuente cronológica con intercambios nuevos → `_hay_intercambios_nuevos` devuelve `True`, `SubprocesoArchivos._generar_archivos_recuperacion` se invoca (mock con `unittest.mock.patch`); (b) fuente no cronológica o sin intercambios nuevos → `_hay_intercambios_nuevos` devuelve `False`, `SubprocesoArchivos._generar_archivos_recuperacion` NO se invoca. Usa un workspace temporal con `bloque_01.md` real (NH25). |
| `tests/test_daemon_persiste_opciones_caso4_v752.py` | **C-20** | F4 | Mockea `Orchestrator.activate()` para devolver Caso 4 (`reason="workspace_exists_chat_id_differs"`, `opciones=[opt1, opt2, opt3, opt4]`). Invoca `_persistir_opciones_caso4(opciones, workspace_dir=tmp_path)` (o `main()` con mocks). Verifica que `tmp_path / "_daemon_status.json"` existe y contiene `status="waiting_for_agent"`, `motivo="workspace_exists_chat_id_differs"`, `opciones` con 4 elementos, `updated_at` ISO8601 válido. Verifica que `/elegir-opcion-contexto` sigue declarado (factor 6 — no se toca). |

**Total: 4 tests nuevos.** Cada criterio C-17..C-20 tiene exactamente 1 `test_existente` con `expected=exit 0`.

**Convención de creación (GH-12 / motor v1.9.0):** los tests se crean como `inventario` (presencia del archivo) en la fase que los exige (F1-F4), y pasan a `test_existente` con `expected=exit 0` tras la fase que los cablea (la propia F1-F4 — el implementador crea el test Y el código en la misma fase). El motor v1.9.0 GH-12 acepta este ciclo de vida.

**Tests legacy retirados (F1):** `tests/test_secciones_estado_regex_w3_v72.py` (1-124, archivo completo) — esperan `pendiente_enriquecer_w3:d4|a3|a4`, ya no se emiten desde v7.5 D4. Se retiran; F1 los sustituye por `tests/test_sin_placeholders_v752.py`.

---

## 7. Sentencia de lanzamiento PowerShell para el Director

```powershell
# Sentencia de lanzamiento v7.5.2 — ejecutar en Windows PowerShell desde Descargas.
# Extrae update_czai.ps1 del .zip de la entrega y lo ejecuta con los pasos del Director.
$ErrorActionPreference = "Stop"
$zip = Get-ChildItem -Path "$env:USERPROFILE\Downloads" -Filter "contexto_zai_v7.5.2*.zip" |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $zip) { throw "No se encontro contexto_zai_v7.5.2*.zip en Descargas" }
$tmp = Join-Path $env:TEMP ("czai_v752_" + (Get-Random))
Expand-Archive -Path $zip.FullName -DestinationPath $tmp -Force
$script = Join-Path $tmp "contexto_zai\update_czai.ps1"
if (-not (Test-Path $script)) { throw "update_czai.ps1 no encontrado en el .zip" }
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& $script
```

**Resultado esperado:** el script `update_czai.ps1` (instanciado desde plantilla v1.2, NH15; `$VersionEntrega = "7.5.2"`) ejecuta los pasos del Director y produce veredicto JSON `{"aprobado": true, "items_fallados": []}` en `$env:USERPROFILE\Downloads\veredicto_contexto_zai_v7.5.2.json`. Si algún ítem falla (los 16 checks de C-17..C-20 + las 6 verificaciones de C-11..C-16 + los 4 tests `test_*_v752.py`), emite `.txt` legible con el problema y la entrega NO se aplica (umbral cero).

**Configuración del script instanciado (marcadores `<<...>>` sustituidos en F5):**
- `$NombreProyecto = "contexto_zai"`
- `$VersionEntrega = "7.5.2"`
- `$RutaLocalProyecto = "C:\Python\Proyectos\contexto_zai"` (raíz local del repo del proyecto).
- `$RepoGitHub = "https://github.com/Juank6507/contexto_zai.git"`
- `$RamaPrincipal = "main"`
- `$ArchivosRequeridos`: los 7 archivos Python modificados + `generation/placeholder_replacer.py` (eliminado — se verifica ausencia) + 4 tests nuevos (`test_*_v752.py`) + `update_czai.ps1` + `MANIFIESTO_ENTREGA.txt` + `1-LEER-PRIMERO.txt` + `worklog.md`.
- `$SentenciasPrueba`: las 16 sentencias de C-17..C-20 (5 + 4 + 3 + 4) + las 6 verificaciones de C-11..C-16 (mantenidos).
- `$TestsE2E`: `python -m pytest contexto_zai/tests/test_*_v752.py -v` (4 tests).
- `$CondicionesPrevias`: `python --version`.
- `$ComandosPortabilidad`: 6 comandos (uno por ítem P1-P6 de §5).
- `$FuenteDatos`: workspace real con `_metadata.json` y `_pending_tasks.json` (NH25).

---

## 8. Cumplimiento del baremo (§e del prompt)

| # | Requisito del baremo | Cumplimiento |
|---|---|---|
| 1 | Cobertura total — fases cubren C-17..C-20 | ✓ §1 (4/4 criterios en 5 fases; 16/16 checks) |
| 2 | Orden de dependencia declarado | ✓ §2 (5 fases, 5 justificaciones encadenadas; orden D4→D2→D3→D1→cierre = F1→F2→F3→F4→F5) |
| 3 | Detalle por fase — objetivo, archivos con líneas, tareas, verificación | ✓ §3 (5 fases, cada una con los 4 elementos + bloque `bash` de verificación) |
| 4 | Sin reescrituras (NH18) | ✓ §3 (cada tarea marca líneas concretas; F1 elimina 1 archivo + 1 método + 2 llamadas; F2 añade 1 bloque + granula 1 rama; F3 añade 1 guard + 2 helpers; F4 añade 1 captura + 1 helper; F5 sólo verifica y empaqueta) |
| 5 | Factor 6 por fase | ✓ §4 (tabla por fase + regla NH6) |
| 6 | Portabilidad dual NH29 | ✓ §5 (P1-P6 con verificación por ítem) |
| 7 | Tests nuevos | ✓ §6 (4 tests `test_*_v752.py`, uno por criterio C-17..C-20; tabla con criterio y fase) |
| 8 | Sentencia de lanzamiento PowerShell | ✓ §7 (script + configuración de marcadores) |

**Trazabilidad GH-13 (v1.9.0):** cada criterio C-17..C-20 está asignado a ≥1 fase en §1. El motor lo verificará al cargar.

**Trazabilidad GH-12 (v1.9.0):** cada criterio C-17..C-20 se cita al menos una vez en §1, §2, §3 (por fase), §6 (tests), §8 (baremo). El motor lo verificará al cargar.

---

## 9. Propuestas de re-conciliación (C2) detectadas — NO se implementan

Estas propuestas NO se implementan en v7.5.2 (NH18: parche quirúrgico sobre lo conciliado). Se explican para que el Crítico las valore en el siguiente ciclo C.

### C2.1 — `sys.path.insert(0, "/home/z/my-project")` en el daemon (NH21 + NH29)
- **Heredada de v7.5 C1.1.** No se implementa en v7.5.2 porque no está en el informe de conciliación v7.5.2 D1-D4. F4 NO toca la línea 42.
- **Propuesta:** sustituir por `sys.path.insert(0, str(Path(__file__).resolve().parents[3]))`.

### C2.2 — `_es_cronologico` y `_hay_intercambios_nuevos` (F3): ubicación del helper
- **Detección:** F3 introduce 2 funciones helper. ¿Viven en `pipeline.py` como funciones privadas de módulo, o en `processing/` (que ya tiene procesadores de chat)?
- **Impacto:** si viven en `pipeline.py`, el módulo crece; si viven en `processing/`, hay que añadir un módulo nuevo.
- **Propuesta:** mientras la conciliación no decida, este plan las coloca en `pipeline.py` como funciones privadas (`_es_cronologico`, `_hay_intercambios_nuevos`) — son helpers del guard del pipeline, no procesadores reutilizables. Si la conciliación futura quiere reutilizarlos (por ejemplo, desde el endpoint `/generar-archivos`), se mueven a `processing/chat_utils.py` (o equivalente) y se importa. F3 cablea el endpoint para llamar a las mismas funciones (vía import desde `pipeline.py` o vía el módulo nuevo si se decide).

### C2.3 — `_persistir_opciones_caso4` (F4): ¿se sobreescribe `_daemon_status.json` o se fusiona?
- **Detección:** el `_daemon_status.json` ya lo escribe `_VigilanteWorkspace` (C-16, v7.5.1) con `status="running"` u otros. Si F4 lo sobreescribe con `status="waiting_for_agent"`, puede borrar el estado del vigilante.
- **Impacto:** si el vigilante escribe `status="running"` y F4 lo sobreescribe con `status="waiting_for_agent"`, el agente ve "waiting_for_agent" y pregunta al Director — correcto. Pero si el vigilante reescribe después con `status="running"`, el Caso 4 se pierde.
- **Propuesta:** mientras la conciliación no decida, este plan asume que F4 escribe `_daemon_status.json` desde `main()` DESPUÉS de que `_pipeline_run(...)` retorna (Caso 4), y que el vigilante NO reescribe si `status=="waiting_for_agent"` (condición de guarda en el vigilante — se asume ya presente en v7.5.1; si no, se levanta en F4 como propuesta de re-conciliación). El vigilante sólo escribe `status="running"` o `status="idle"` cuando el pipeline no está en Caso 4.

### C2.4 — Tests `test_*_v752.py` como inventario antes de P (heredada de v7.5 C1.3)
- **Heredada de v7.5 C1.3.** Los tests se crean en la fase que los exige (F1-F4) y pasan a `test_existente` con `expected=exit 0` tras la misma fase. El motor v1.9.0 GH-12 debe aceptar este ciclo de vida.

---

**Pasa a la valoración del Crítico (el agente).**

**Fin del plan v7.5.2.**
