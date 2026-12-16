# Spec v7.5.2 — Eliminación de placeholders, auditoría de ausencia, SubprocesoArchivos condicional, daemon persiste opciones del Caso 4

**Versión:** 7.5.2
**Fecha:** 2026-12-07
**Estado:** Especificación emitida por subagente E (Actuador); pendiente de contraste del Crítico.
**Previa:** v7.5.1 (commit `3433994`, re-clonado en `/home/z/my-project/contexto_zai/`).
**Conciliación base:** `/home/z/my-project/download/informe_conciliacion_v7.5.2.md` (92 líneas, 4 decisiones D1-D4, orden de ataque D4→D2→D3→D1).
**Estrategia:** v1.9.0 (motor de guardrails GH-12 — cada criterio C-17..C-20 se cita al menos una vez en esta spec; el motor lo verificará al cargar).
**Worklog:** sesión 20.
**Mapa conceptual:** `/home/z/my-project/mapa_conceptual_contexto_zai.html` (referencia v7.3, inalterada).
**Heurísticas aplicadas:** NH18 (parche quirúrgico), NH21 (sin hardcoding), NH25 (datos reales, no placeholders), NH29 (portabilidad dual, ver §9).

---

## 1. Propósito

Cerrar las **4 decisiones conciliadas D1-D4** del informe de conciliación v7.5.2 sobre la base v7.5.1 (commit `3433994`), sin tocar el factor 6 (grafos internos protegidos — ver §7) y respetando los 4 criterios C-17..C-20 con verificación mecánica (ver §6 y §10).

Las 4 decisiones son fixes quirúrgicos sobre v7.5.1, no una reestructuración arquitectónica (a diferencia de v7.5 que reestructuró daemon + W3 + cascada con 10 decisiones):

- **D4** — Eliminar TODO lo que sea generado por placeholder: `placeholder_replacer.py` entero (127 líneas) + llamadas desde `SubprocesoArchivos._generar_archivos_recuperacion` y `_reemplazar_placeholders_objetivo` + marcadores `__MODELO_AGENTE__`, `__DIRECTOR__`, `__EMAIL__`, `__ACTA_NACIMIENTO__` en plantillas y reemplazadores + marcadores `pendiente_enriquecer_w3:*` (si quedan). Cuando el W3 no completa, la sección queda vacía y se genera `pending_task` con bundle completo D9 (`task_id`, `tipo`, `motivación`, `contexto`, `motivo_fallo`, `datos_entrada`, `intentos`). Los datos del Director (nombre, email) se rellenan por código (v7.3 A3.2 / C-13), no por W3 ni por placeholder.
- **D2** — `auditar_workspace_completo` verifica existencia explícita de cada uno de los 4 archivos de recuperación (00, 01, 02, 03). Si falta alguno, genera `pending_task` con `tipo` específico (`archivo_recuperacion_00`, `_01`, `_02`, `_03`) y bundle completo D9. El enrutamiento en `pipeline_d7.despachar_por_tipo` se granula: `_00` y `_03` → `SubprocesoArchivos._generar_archivos_recuperacion` (invoca al W3 para D4/A3/A4/objetivo); `_01` → `SubprocesoArchivos._regenerar_indice_tras_enriquecimiento`; `_02` → `SubprocesoArchivos._consolidar_decisiones_llm`.
- **D3** — `SubprocesoArchivos._generar_archivos_recuperacion` se invoca cuando: (1) el chat es cronológico (estructura de exchanges con timestamps), Y (2) el exchange más reciente de la fuente es más reciente que el primer exchange del `bloque_01` del contexto existente. No es "siempre" — si la fuente no es cronológica o no hay intercambios nuevos, no se invoca.
- **D1** — El daemon `main()`, tras ejecutar `pipeline.run()`, captura el resultado. Si trae `reason="workspace_exists_chat_id_differs"` con `opciones` (Caso 4 del `Orchestrator.activate()`), las persiste en `_daemon_status.json` con `status="waiting_for_agent"` y `motivo="workspace_exists_chat_id_differs"`. El agente lee `_daemon_status.json`, ve las opciones, pregunta al Director. El Director responde vía `POST /elegir-opcion-contexto` (ya existe en v7.5.1). El agente no se desentiende — actúa como intermediario entre el daemon y el Director.

**Criterios que se mantienen sin cambios (heredados de v7.3/v7.5/v7.5.1):**
- **C-11** — D7 no re-lanza W3 (v7.3 A4.1).
- **C-12** — D7 produce informe de incompletitud (v7.3 A4.3).
- **C-13** — Datos del Director por código (v7.3 A3.2). D4 lo refuerza: los datos del Director NO se rellenan por placeholder, sino por código (ya conciliado en v7.3 A3.2).
- **C-14** — Sin duplicación 00/03 (v7.3 A3.3).
- **C-15** — Orchestrator Caso 4 sin share_id (v7.5.1).
- **C-16** — VigilanteWorkspace monitor de progreso (v7.5.1).

**Nuevos criterios de v7.5.2 (uno por decisión, en orden de ataque D4→D2→D3→D1):**
- **C-17** — D4 — Sin placeholders en código activo (ver §6 y §10).
- **C-18** — D2 — Auditoría detecta archivos ausentes (ver §6 y §10).
- **C-19** — D3 — SubprocesoArchivos condicional (ver §6 y §10).
- **C-20** — D1 — Daemon persiste opciones del Caso 4 (ver §6 y §10).

**Factor 6 (qué NO se toca) — declarado explícitamente en §7.**

---

## 2. Los 13 factores del DCEPI (estrategia/agent-context/dcepi.md §5)

### Imprescindibles (5)

1. **Qué falla:** el código v7.5.1 (commit `3433994`) no materializa las 4 decisiones D1-D4. Síntomas concretos:
   - **D4 (placeholders activos):** `generation/placeholder_replacer.py` existe (127 líneas, archivo completo). `pipeline_archivos.py:239, 433` llama a `SubprocesoArchivos._reemplazar_placeholders_objetivo`. `pipeline_archivos.py:224-225, 233` contiene literales `__MODELO_AGENTE__`, `__DIRECTOR__`, `__ACTA_NACIMIENTO__` en la plantilla del 03. `pipeline_archivos.py:895-1001` contiene el método `_reemplazar_placeholders_objetivo` con `content.replace("__MODELO_AGENTE__", ...)`, `"__DIRECTOR__"`, `"__EMAIL__"`, `"__ACTA_NACIMIENTO__"`. `generation/estado_generator.py:1236, 1241, 1299-1305, 1353-1354, 1365, 1391` referencia los mismos marcadores `__*__` en docstrings y en el prompt que se envía al W3. Cuando el W3 no completa, los archivos de recuperación quedan con placeholders degradados.
   - **D2 (auditoría no detecta ausencia):** `pipeline_auditoria.py:377` `auditar_workspace_completo` tiene un docstring (líneas 398-401) que dice "Los 4 archivos de recuperación: delega al `auditar_calidad` existente, pero mapea las deficiencias a pending_tasks". No verifica existencia explícita de cada archivo; si un archivo no existe, `auditar_calidad` puede no reportarlo como carencia. Resultado: si falta `02_decisiones_clave.md` o `03_objetivo_proyecto.md`, la auditoría reporta 0 carencias y el pipeline no las regenera.
   - **D3 (SubprocesoArchivos no condicional):** `pipeline_d7.py:134` invoca `SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)` para cualquier pending_task con tipo `archivo_recuperacion_00..03`. `mini-services/pipeline-daemon/index.py:285` la invoca desde el endpoint `/generar-archivos`. No hay comparación entre el timestamp del exchange más reciente de la fuente y el timestamp del primer exchange del `bloque_01` del contexto existente. Si la fuente no es cronológica o no hay intercambios nuevos, `SubprocesoArchivos` se invoca igual — desperdicio + riesgo de sobreescribir archivos correctos.
   - **D1 (daemon no persiste opciones del Caso 4):** `mini-services/pipeline-daemon/index.py:530` `main()` lanza el pipeline en un hilo daemon (líneas 543-558) pero el resultado de `_pipeline_run(...)` se descarta (no se asigna a variable, no se inspecciona). El `Orchestrator.activate()` puede devolver Caso 4 con `reason="workspace_exists_chat_id_differs"` y 4 opciones, pero el daemon no las captura, no las persiste en `_daemon_status.json`, no marca `status="waiting_for_agent"`. El agente nunca ve las opciones, no pregunta al Director, el proceso queda paralizado. El endpoint `/elegir-opcion-contexto` (líneas 165, 381) existe y funciona, pero no recibe consultas porque el agente no sabe que hay opciones pendientes.

2. **Por qué falla:** v7.5 cerró la reestructuración arquitectónica (D1-D10) y v7.5.1 cerró C-15 (Orchestrator sin share_id) y C-16 (VigilanteWorkspace monitor). Pero el flujo extremo-a-extremo reveló 4 síntomas residuales que v7.5/v7.5.1 no cubrieron: (a) el `placeholder_replacer` y los marcadores `__*__` siguieron vivos en `pipeline_archivos.py` y `estado_generator.py` como mecanismo legacy anterior a v7.5 D4; (b) la auditoría se quedó con la delegación a `auditar_calidad` sin verificar existencia; (c) `SubprocesoArchivos` se invoca incondicionalmente desde D7 y el daemon; (d) `main()` del daemon no captura el resultado del pipeline. La conciliación v7.5.2 cierra estos 4 síntomas sin reabrir la arquitectura.

3. **Dónde falla:** ver §3 (tabla archivo/símbolo/línea).

4. **Cómo reproducirlo:** ver §4 (comandos `grep`/`python -c`/`test_existente` ejecutables en Linux + Windows, NH29 P5+P6).

5. **Qué debe pasar después:** ver §6 (criterios C-17..C-20 con comando verificable mecánico).

### Necesarios (5)

6. **Qué no se toca (factor 6):** ver §7. En resumen: grafo de cascada N1→N2→N3, método `CicloW3._ciclo_w3`, `CicloD7._bucle_d7` como terminación, los 4 archivos de recuperación en su semántica (00-03), el pipeline como grafo secuencial, la abstracción `platforms/`, el `RotatingFileHandler` existente, `subagents/launcher.py`, `subagents/_task_bridge.py`, `process/orchestrator.py` (4 opciones del Flujo 3 — ya devuelve 4 opciones desde v7.2 F7, C-15 lo extiende a sin share_id en v7.5.1), el endpoint `/elegir-opcion-contexto` (ya existe), el `_VigilanteWorkspace` (monitor de progreso, C-16 v7.5.1). Fuera de su intervención quirúrgica concreta (declarada en §8), estos elementos no se tocan.

7. **Precondiciones:**
   - Daemon corriendo en 8088 (Linux + Windows).
   - Workspace con `_metadata.json` (escrito por `process.orchestrator.Orchestrator.activate()`).
   - Subagente launcher disponible (`subagents/launcher.py` y `subagents/_task_bridge.py`).
   - Cascada N1→N2→N3 funcional (Worker Bun + Proxy Z.ai + subagentes del agente CZAI).
   - `Orchestrator.activate()` devolviendo Caso 4 con 4 opciones cuando workspace existe + chat_id difiere (C-15 v7.5.1).

8. **Invariantes (intactos durante toda la implementación):**
   - **Invariante 1 (mantenido de v7.5):** toda tarea con LLM pasa por el W3, que usa la cascada N1→N2→N3 para acceder al LLM. La cascada no crea pending tasks — sólo proporciona LLM.
   - **Invariante 2 (mantenido de v7.5):** el Crítico es un subagente lanzado por código (N1/N2) o por el agente (N3). El agente nunca es el Crítico.
   - **Invariante 3 (mantenido de v7.3 A4.1/A4.3):** el D7 no re-lanza W3 (C-11); produce informe de incompletitud (C-12); garantiza `pending=0`.
   - **Invariante 4 (mantenido de v7.3 A3.3):** los 4 archivos de recuperación (00, 01, 02, 03) son inalterables en su semántica; sólo cambian los generadores que los producen.
   - **Invariante 5 (mantenido de v7.5):** el pipeline es un grafo secuencial P1-P19; no se introducen pasos paralelos fuera del W3.
   - **Invariante 6 (nuevo v7.5.2 D4):** ningún archivo del workspace sale con marcadores `__*__` ni `pendiente_enriquecer_w3:*`. Si el W3 no completa, la sección queda vacía + pending_task D9.
   - **Invariante 7 (nuevo v7.5.2 D1):** el daemon nunca descarta el resultado de `pipeline.run()`. Si trae opciones (Caso 4), se persisten en `_daemon_status.json` y el agente es notificado.

9. **Impacto colateral (declarado):**
   - `generation/placeholder_replacer.py` se elimina (archivo completo, 127 líneas).
   - `SubprocesoArchivos._reemplazar_placeholders_objetivo` se elimina (método en `pipeline_archivos.py`, líneas ~890-1010).
   - Las llamadas a `_reemplazar_placeholders_objetivo` en `pipeline_archivos.py:239, 433` se eliminan.
   - La plantilla del 03 en `pipeline_archivos.py:221-235` pierde los marcadores `__*__`; los datos reales (modelo, Director, email, acta) se rellenan por código antes de escribir el archivo. Si algún dato no está disponible, la sección queda vacía y se genera pending_task D9.
   - El prompt que `estado_generator.py:1353-1391` envía al W3 pierde las instrucciones sobre placeholders `__*__`; el W3 genera el contenido real o falla (pending_task D9).
   - `pipeline_auditoria.auditar_workspace_completo` (línea 377) gana un bloque explícito de verificación de existencia de los 4 archivos antes de delegar a `auditar_calidad`.
   - `pipeline_d7.despachar_por_tipo` (líneas 127-138) granula el enrutamiento: en lugar de invocar siempre `_generar_archivos_recuperacion`, enruta por `tipo` (00/03 → generar; 01 → regenerar_indice; 02 → consolidar_decisiones).
   - `SubprocesoArchivos._generar_archivos_recuperacion` (línea 51) se invoca condicionalmente: el pipeline compara el timestamp del exchange más reciente de la fuente contra el timestamp del primer exchange del `bloque_01` del contexto existente; si la fuente no es cronológica o no hay intercambios nuevos, no se invoca.
   - `main()` del daemon (línea 530) captura el resultado de `_pipeline_run(...)`; si `result.reason == "workspace_exists_chat_id_differs"` y `result.opciones`, escribe `_daemon_status.json` con `status="waiting_for_agent"`, `motivo="workspace_exists_chat_id_differs"`, `opciones=[...]`, `updated_at=<ISO8601>`.
   - El endpoint `/elegir-opcion-contexto` (ya existe) es el único mecanismo por el que el Director responde; el agente lo invoca tras leer `_daemon_status.json` y consultar al Director.
   - Los tests `tests/test_secciones_estado_regex_w3_v72.py` que aún esperan `pendiente_enriquecer_w3:d4|a3|a4` se actualizan o retiran (ver §8); los nuevos tests `test_*_v752.py` se crean en la fase P (no en la E).

10. **Severidad:** alta — sin D4 los archivos de recuperación salen con placeholders degradados cuando el W3 falla (NH25 violado); sin D2 la auditoría no detecta archivos ausentes y el pipeline no los regenera; sin D3 `SubprocesoArchivos` se ejecuta innecesariamente y puede sobreescribir archivos correctos; sin D1 el Caso 4 del Orchestrator queda paralizado (el agente nunca ve las opciones). Los 4 son fixes quirúrgicos (NH18) sobre v7.5.1.

### Prescindibles (3)

11. **Evidencia:** verificación mecánica con `grep`, `python -c`, `test_existente` (ver §4, §6, §10). El motor v1.9.0 GH-12 verificará que cada C-17..C-20 está citado en esta spec (al menos una vez en §1, §2, §6, §10).

12. **Antecedentes:**
    - v7.0 F5 (D1+A5): introdujo `SubprocesoArchivos._generar_archivos_recuperacion` por pasos + `placeholder_replacer.py` (retirado por D4 v7.5.2).
    - v7.2 F7: el Orchestrator devuelve 4 opciones (Caso 4) — base de D1 v7.5.2.
    - v7.3 A3.2 (C-13): datos del Director por código, no por placeholder — D4 v7.5.2 lo refuerza eliminando los marcadores `__DIRECTOR__`/`__EMAIL__`.
    - v7.3 A3.3 (C-14): sin duplicación 00/03 — D2 v7.5.2 lo respeta al enrutar 00 y 03 al mismo método.
    - v7.5 D4: retiró `pendiente_enriquecer_w3` del código activo — D4 v7.5.2 completa la limpieza (marcadores `__*__` + `placeholder_replacer.py`).
    - v7.5 D5: simplificó `auditar_calidad` a existencia/estructura — D2 v7.5.2 añade verificación explícita de los 4 archivos en `auditar_workspace_completo`.
    - v7.5 D6: `main()` del daemon dispara el pipeline — D1 v7.5.2 captura el resultado.
    - v7.5.1 C-15: Orchestrator Caso 4 sin share_id — base de D1 v7.5.2.
    - v7.5.1 C-16: VigilanteWorkspace monitor de progreso — D1 v7.5.2 no lo toca (sólo `_daemon_status.json` para Caso 4).
    - Mapa conceptual v7.3 (`/home/z/my-project/mapa_conceptual_contexto_zai.html`) — referencia canónica del proceso.

13. **Alternativas descartadas:**
    - Reescribir `SubprocesoArchivos._generar_archivos_recuperacion` desde cero — descartada por NH18 (parche quirúrgico: sólo se eliminan llamadas a placeholder_replacer y se granula el enrutamiento en D7).
    - Mover la persistencia de opciones del Caso 4 a un endpoint nuevo `/caso4-opciones` — descartada por D1: el endpoint `/elegir-opcion-contexto` ya existe; sólo falta que `main()` capture el resultado del pipeline y lo persista en `_daemon_status.json`.
    - Hacer que la auditoría regenere los archivos ausentes directamente (sin pending_task) — descartada por P1 conciliado (la auditoría detecta, no ejecuta; el D7 despacha).
    - Invocar `SubprocesoArchivos._generar_archivos_recuperacion` "siempre" para asegurar frescura — descartada por D3: la conciliación exige condicionalidad (chat cronológico + intercambios nuevos); invocar siempre sobreescribe archivos correctos.
    - Sustituir los marcadores `__*__` por nuevos marcadores `{{modelo}}`, `{{director}}`, etc. — descartada por D4: la conciliación dice "eliminar TODO lo que sea placeholder", no "renombrar". Los datos reales se rellenan por código antes de escribir el archivo.
    - Delegar la verificación de existencia de los 4 archivos a `auditar_calidad` (que ya verifica calidad) — descartada por D2: la conciliación exige verificación explícita de existencia con `tipo` específico y bundle D9, independiente de `auditar_calidad`.

---

## 3. Dónde falla (tabla archivo/símbolo/línea)

Todas las líneas se verifican contra v7.5.1 commit `3433994` (re-clonado en `/home/z/my-project/contexto_zai/`).

| Decisión | Archivo | Símbolo | Línea | Síntoma |
|---|---|---|---|---|
| **D4** | `generation/placeholder_replacer.py` | (archivo completo) | 1-127 | Archivo entero dedicado a reemplazar `__MODELO_AGENTE__`, `__DIRECTOR__`, `__EMAIL__`, `__ACTA_NACIMIENTO__`. Debe eliminarse. |
| **D4** | `pipeline_archivos.py` | `SubprocesoArchivos._reemplazar_placeholders_objetivo` | ~890-1010 | Método que invoca a `placeholder_replacer.PlaceholderReplacer.reemplazar()`. Debe eliminarse. |
| **D4** | `pipeline_archivos.py` | `SubprocesoArchivos._generar_archivos_recuperacion` (paso 4) | 218-239 | Crea plantilla con `__MODELO_AGENTE__`, `__DIRECTOR__`, `__ACTA_NACIMIENTO__` (líneas 224-225, 233) y llama a `_reemplazar_placeholders_objetivo` (línea 239). Debe rellenar datos por código o dejar sección vacía + pending_task D9. |
| **D4** | `pipeline_archivos.py` | `SubprocesoArchivos._collect_responses_and_finalize` (u otro método) | 433 | Segunda llamada a `_reemplazar_placeholders_objetivo`. Debe eliminarse. |
| **D4** | `generation/estado_generator.py` | `EstadoGenerator._build_g0_a` (docstring + prompt W3) | 1236, 1241, 1299-1305, 1353-1354, 1365, 1391 | Referencia `__MODELO_AGENTE__`, `__DIRECTOR__`, `__EMAIL__`, `__ACTA_NACIMIENTO__` en docstring y en el prompt que se envía al W3. Debe eliminarse la mención a placeholders; el W3 genera contenido real o la sección queda vacía + pending_task D9. |
| **D4** | `pipeline_w3.py` | (docstring / comentario) | 498, 1841 | Referencia `pendiente_enriquecer_w3` en docstring. Debe limpiarse (los marcadores ya no se emiten desde v7.5 D4, pero el docstring sigue mencionándolos). |
| **D4** | `tests/test_secciones_estado_regex_w3_v72.py` | (varios tests) | 6, 9, 61, 63, 66, 68, 81, 83, 86, 89, 91, 100-102, 107, 109, 112, 124 | Tests v7.2 que aún esperan `pendiente_enriquecer_w3:d4|a3|a4`. Deben retirarse o actualizarse (la auditoría ya no busca estos marcadores desde v7.5 D5). |
| **D2** | `pipeline_auditoria.py` | `AuditorWorkspace.auditar_workspace_completo` | 377-506 (especialmente 398-401) | Docstring dice "Los 4 archivos de recuperación: delega al `auditar_calidad` existente". No verifica existencia explícita. Debe añadirse bloque que compruebe `exists()` de cada archivo y emita pending_task con `tipo=archivo_recuperacion_00..03` y bundle D9. |
| **D2** | `pipeline_d7.py` | `despachar_por_tipo` ( TIPO_A_MODULO + branch SubprocesoArchivos) | 48-57, 127-138 | El mapa enruta `archivo_recuperacion_00..03` → "SubprocesoArchivos" (líneas 52-55) pero la rama (líneas 132-138) invoca siempre `SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)` sin distinguir `tipo`. Debe granular: 00/03 → `_generar_archivos_recuperacion`; 01 → `_regenerar_indice_tras_enriquecimiento`; 02 → `_consolidar_decisiones_llm`. |
| **D3** | `pipeline.py` | `ContextoPipeline.run` (decisión de invocar SubprocesoArchivos) | ~2580-2600 (alias `_generar_archivos_recuperacion`) + sitio de invocación | No hay comparación entre timestamp del exchange más reciente de la fuente y timestamp del primer exchange del `bloque_01` del contexto. Debe añadirse guard que invoque `SubprocesoArchivos._generar_archivos_recuperacion` sólo si: (1) la fuente es cronológica, Y (2) el exchange más reciente de la fuente > primer exchange del `bloque_01`. |
| **D3** | `pipeline_d7.py` | `despachar_por_tipo` (rama SubprocesoArchivos) | 132-138 | Invoca `_generar_archivos_recuperacion` sin condicionalidad. D3 añade la condicionalidad en el pipeline (D7 despacha pending_tasks explícitas; la condicionalidad aplica a la invocación proactiva del pipeline, no a la reactiva del D7). |
| **D3** | `mini-services/pipeline-daemon/index.py` | `Handler.do_POST` (`/generar-archivos`) | 273-285 | Invoca `SubprocesoArchivos._generar_archivos_recuperacion(...)` sin condicionalidad. D3 aplica: el endpoint debe respetar la misma condicionalidad (chat cronológico + intercambios nuevos). |
| **D1** | `mini-services/pipeline-daemon/index.py` | `main` | 530-579 | Lanza `_pipeline_run(...)` en un hilo daemon (líneas 543-558) pero el resultado se descarta. Debe capturarse y, si `result.reason == "workspace_exists_chat_id_differs"` con `result.opciones`, escribir `_daemon_status.json` con `status="waiting_for_agent"`, `motivo`, `opciones`, `updated_at`. |
| **D1** | `mini-services/pipeline-daemon/index.py` | `Handler.do_POST` (`/elegir-opcion-contexto`) | 165, 381-481 | Endpoint YA existe y funciona. **No se toca** (factor 6). D1 sólo añade la persistencia en `main()`; el endpoint es el mecanismo de respuesta del Director. |
| **D1** | `mini-services/pipeline-daemon/index.py` | `_read_carencias` (lectura `_daemon_status.json`) | 494-508 | Ya lee `_daemon_status.json`. El agente consulta vía `/carencias` o `/status`. D1 añade la escritura desde `main()`; la lectura no se toca. |

**Nota:** las líneas son informativas (basadas en v7.5.1 commit `3433994`); la trazabilidad canónica es por criterio C-17..C-20 (ver §6 y §10). Si tras la fase P las líneas se desplazan, los patrones de grep en §6/§10 siguen siendo válidos porque buscan símbolos y literales, no números de línea fijos.

---

## 4. Cómo reproducirlo (Linux + Windows, NH29 P5+P6)

Todos los comandos usan rutas relativas a `/home/z/my-project` (o al workspace del agente CZAI en Windows) y son ejecutables en AMBOS entornos. En Windows PowerShell, sustituir `grep -nE` por `Select-String -Pattern` y `python3` por `python` (ver §9 P5+P6).

### R-D4 — Placeholders activos (D4 / C-17)

```bash
# 1. placeholder_replacer.py existe (debe desaparecer tras v7.5.2)
test -f contexto_zai/generation/placeholder_replacer.py && echo "EXISTS" || echo "MISSING"
# esperado actual: EXISTS
# esperado tras v7.5.2: MISSING

# 2. Llamadas a _reemplazar_placeholders_objetivo (deben desaparecer)
grep -nE "_reemplazar_placeholders_objetivo|placeholder_replacer|PlaceholderReplacer" contexto_zai/ --include="*.py" -r
# esperado actual: presencia (pipeline_archivos.py:239, 433, 890-1010; generation/placeholder_replacer.py:1-127)
# esperado tras v7.5.2: 0 en código activo

# 3. Marcadores __*__ en plantillas y reemplazadores (deben desaparecer)
grep -rnE "__MODELO_AGENTE__|__DIRECTOR__|__EMAIL__|__ACTA_NACIMIENTO__" contexto_zai/ --include="*.py"
# esperado actual: presencia (estado_generator.py:1236,1241,1299,1300,1305,1353,1354,1365,1391; pipeline_archivos.py:224,225,233,895,897,901,902,925,934,938,940,957,958,960,1001; placeholder_replacer.py:6,7,8,9,64,73,75,88,89,91,118)
# esperado tras v7.5.2: 0

# 4. Marcadores pendiente_enriquecer_w3 en código activo (deben seguir a 0)
grep -rnE "pendiente_enriquecer_w3" contexto_zai/ --include="*.py" | grep -v "tests/" | grep -v "\.pyc"
# esperado actual: 0 (ya limpio desde v7.5 D4) — pero quedan en tests/test_secciones_estado_regex_w3_v72.py y en docstrings pipeline_w3.py:498,1841
# esperado tras v7.5.2: 0 (incluyendo tests y docstrings)
```

### R-D2 — Auditoría no detecta ausencia (D2 / C-18)

```bash
# 1. auditar_workspace_completo no verifica existencia explícita de los 4 archivos
grep -nE "00_estado_actual\.md.*exists\(\)|01_indice_recuperacion\.md.*exists\(\)|02_decisiones_clave\.md.*exists\(\)|03_objetivo_proyecto\.md.*exists\(\)" contexto_zai/pipeline_auditoria.py
# esperado actual: 0 (la auditoría delega a auditar_calidad, no verifica exists)
# esperado tras v7.5.2: presencia (≥4 — uno por archivo)

# 2. pending_task con tipo archivo_recuperacion_0X generada desde auditar_workspace_completo
grep -nE "archivo_recuperacion_0[0-3]" contexto_zai/pipeline_auditoria.py
# esperado actual: presencia en docstring (líneas 400-401) pero sin emisión real desde exists()
# esperado tras v7.5.2: presencia (≥4 — uno por archivo) con _emit("archivo_recuperacion_0X", ...)

# 3. Bundle D9 completo en la pending_task emitida
grep -nE "motivo_fallo|intentos|task_id|motivacion" contexto_zai/pipeline_auditoria.py
# esperado actual: presencia parcial (task_id existe; motivo_fallo e intentos pueden faltar)
# esperado tras v7.5.2: presencia (≥1) en el _emit de archivos ausentes

# 4. Enrutamiento granular en D7
grep -nE "SubprocesoArchivos\._regenerar_indice_tras_enriquecimiento|SubprocesoArchivos\._consolidar_decisiones_llm" contexto_zai/pipeline_d7.py
# esperado actual: 0 (D7 sólo invoca _generar_archivos_recuperacion)
# esperado tras v7.5.2: presencia (≥2 — uno por tipo 01 y 02)
```

### R-D3 — SubprocesoArchivos no condicional (D3 / C-19)

```bash
# 1. No hay comparación de timestamps entre fuente y bloque_01
grep -nE "primer.*bloque_01|timestamp.*bloque_01|bloque_01.*timestamp|exchange.*reciente.*fuente|cronologico.*chat|chat.*cronologico" contexto_zai/pipeline.py
# esperado actual: 0
# esperado tras v7.5.2: presencia (≥1) — guard que decide invocar SubprocesoArchivos

# 2. SubprocesoArchivos._generar_archivos_recuperacion se invoca desde pipeline sin condicionalidad
grep -nE "SubprocesoArchivos\._generar_archivos_recuperacion\(" contexto_zai/pipeline.py
# esperado actual: presencia (alias línea 2591 + invocación)
# esperado tras v7.5.2: la invocación está dentro de un if (chat cronológico + intercambios nuevos)

# 3. Condicionalidad respetada en el daemon
grep -nE "if.*cronologico|if.*hay_intercambios_nuevos|if.*timestamp_fuente.*>.*timestamp_bloque_01" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: 0
# esperado tras v7.5.2: presencia (≥1) — el endpoint /generar-archivos respeta la condicionalidad
```

### R-D1 — Daemon no persiste opciones del Caso 4 (D1 / C-20)

```bash
# 1. main() no captura el resultado de _pipeline_run
grep -nE "result.*=.*_pipeline_run\(|_pipeline_run\([^)]*\)\s*$|result = pipeline\.run\(" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: 0 (main() lanza en hilo sin capturar resultado)
# esperado tras v7.5.2: presencia (≥1) — main() captura result

# 2. main() no escribe _daemon_status.json con status=waiting_for_agent
grep -nE "waiting_for_agent|workspace_exists_chat_id_differs|opciones.*_daemon_status" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: 0 (nadie escribe waiting_for_agent para Caso 4)
# esperado tras v7.5.2: presencia (≥1) — main() escribe _daemon_status.json tras Caso 4

# 3. /elegir-opcion-contexto existe (factor 6, no se toca)
grep -nE "/elegir-opcion-contexto" contexto_zai/mini-services/pipeline-daemon/index.py
# esperado actual: presencia (líneas 165, 381)
# esperado tras v7.5.2: presencia (sin cambios — factor 6)
```

---

## 5. (reservado — el baremo no requiere sección 5 separada; los criterios verificables están en §6 y §10)

## 6. Qué debe pasar después — criterios verificables C-17..C-20

Cada criterio tiene 3-5 checks en catálogo cerrado (presencia, ausencia, test_existente). El comando es ejecutable en Linux + Windows (NH29 P5+P6). El motor v1.9.0 GH-12 lo verificará al cargar.

### C-17 (D4 — sin placeholders en código activo)

**Tipo:** ausencia + ausencia + ausencia + test_existente.

```bash
# 1. placeholder_replacer.py no existe
test ! -f contexto_zai/generation/placeholder_replacer.py && echo "OK" || echo "FAIL"
# esperado: OK

# 2. No hay llamadas a _reemplazar_placeholders_objetivo ni a placeholder_replacer
grep -rnE "_reemplazar_placeholders_objetivo|placeholder_replacer|PlaceholderReplacer" contexto_zai/ --include="*.py" | grep -v "/tests/" | wc -l
# esperado: 0

# 3. No hay marcadores __*__ en código activo (excluye tests legacy que se actualizan)
grep -rnE "__MODELO_AGENTE__|__DIRECTOR__|__EMAIL__|__ACTA_NACIMIENTO__" contexto_zai/ --include="*.py" | wc -l
# esperado: 0

# 4. No hay marcadores pendiente_enriquecer_w3 en código activo NI en tests NI en docstrings
grep -rnE "pendiente_enriquecer_w3" contexto_zai/ --include="*.py" | wc -l
# esperado: 0

# 5. test_existente (se crea en fase P)
python3 -m pytest contexto_zai/tests/test_sin_placeholders_v752.py -v
# esperado: exit 0
```

### C-18 (D2 — auditoría detecta archivos ausentes)

**Tipo:** presencia + presencia + presencia + test_existente.

```bash
# 1. auditar_workspace_completo verifica existence de los 4 archivos
grep -nE "00_estado_actual\.md.*exists\(\)|01_indice_recuperacion\.md.*exists\(\)|02_decisiones_clave\.md.*exists\(\)|03_objetivo_proyecto\.md.*exists\(\)" contexto_zai/pipeline_auditoria.py | wc -l
# esperado: ≥4 (uno por archivo)

# 2. pending_task emitida con tipo archivo_recuperacion_0X y bundle D9
grep -nE "archivo_recuperacion_0[0-3]" contexto_zai/pipeline_auditoria.py | wc -l
# esperado: ≥4

# 3. D7 enruta 01 → _regenerar_indice_tras_enriquecimiento y 02 → _consolidar_decisiones_llm
grep -nE "SubprocesoArchivos\._regenerar_indice_tras_enriquecimiento|SubprocesoArchivos\._consolidar_decisiones_llm" contexto_zai/pipeline_d7.py | wc -l
# esperado: ≥2

# 4. test_existente (se crea en fase P)
python3 -m pytest contexto_zai/tests/test_auditoria_detecta_archivos_ausentes_v752.py -v
# esperado: exit 0
```

### C-19 (D3 — SubprocesoArchivos condicional)

**Tipo:** presencia + presencia + test_existente.

```bash
# 1. El pipeline compara timestamps antes de invocar SubprocesoArchivos
grep -nE "timestamp.*bloque_01|bloque_01.*timestamp|cronologico|intercambios_nuevos" contexto_zai/pipeline.py | wc -l
# esperado: ≥1

# 2. La invocación a SubprocesoArchivos._generar_archivos_recuperacion está dentro de un if
python3 -c "
import ast, sys
src = open('contexto_zai/pipeline.py', encoding='utf-8').read()
tree = ast.parse(src)
# Buscar llamadas a SubprocesoArchivos._generar_archivos_recuperacion y verificar que están dentro de un If
found = False
class Visitor(ast.NodeVisitor):
    def visit_If(self, node):
        for child in ast.walk(node):
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute):
                if child.func.attr == '_generar_archivos_recuperacion':
                    global found
                    found = True
        self.generic_visit(node)
Visitor().visit(tree)
print('OK' if found else 'FAIL')
"
# esperado: OK

# 3. test_existente (se crea en fase P)
python3 -m pytest contexto_zai/tests/test_subproceso_archivos_condicional_v752.py -v
# esperado: exit 0
```

### C-20 (D1 — daemon persiste opciones del Caso 4)

**Tipo:** presencia + presencia + ausencia + test_existente.

```bash
# 1. main() captura el resultado de _pipeline_run
grep -nE "result\s*=\s*_pipeline_run\(|result\s*=\s*pipeline\.run\(" contexto_zai/mini-services/pipeline-daemon/index.py | wc -l
# esperado: ≥1

# 2. main() escribe _daemon_status.json con status=waiting_for_agent cuando Caso 4
grep -nE "waiting_for_agent|workspace_exists_chat_id_differs" contexto_zai/mini-services/pipeline-daemon/index.py | wc -l
# esperado: ≥1

# 3. /elegir-opcion-contexto sigue existiendo (factor 6, no se toca)
grep -nE "/elegir-opcion-contexto" contexto_zai/mini-services/pipeline-daemon/index.py | wc -l
# esperado: ≥1 (sin cambios)

# 4. test_existente (se crea en fase P)
python3 -m pytest contexto_zai/tests/test_daemon_persiste_opciones_caso4_v752.py -v
# esperado: exit 0
```

---

## 7. Qué NO se toca (factor 6 de protección, NH6)

Los siguientes elementos son **grafos internos protegidos** — no se modifican fuera de su intervención quirúrgica concreta (declarada en §8):

| Elemento | Archivo | Por qué no se toca |
|---|---|---|
| Grafo de cascada N1→N2→N3 | `pipeline_cascada.py` (clase `CascadaAccesoLLM` orquestación general) | Es el mecanismo de acceso al LLM. v7.5 D2 ya retiró la creación de pending tasks; el flujo N1→N2→N3 se mantiene. v7.5.2 no lo toca. |
| `CicloW3._ciclo_w3` | `pipeline_w3.py` | Método central del W3. v7.5.2 no lo toca (D4 toca el `_reemplazar_placeholders_objetivo` que vive en `pipeline_archivos.py`, no en `pipeline_w3.py`). |
| `CicloD7._bucle_d7` / `_bucle_d7_completitud` | `pipeline_d7.py` | Terminación del pipeline. C-11 exige ausencia de `_ciclo_w3`; C-12 exige `generar_informe_incompletitud`. v7.5.2 sólo granula `despachar_por_tipo` (líneas 48-57, 127-138), no el bucle D7. |
| 4 archivos de recuperación (semántica) | `00_estado_actual.md`, `01_indice_recuperacion.md`, `02_decisiones_clave.md`, `03_objetivo_proyecto.md` | Semántica inalterable. v7.5.2 sólo cambia los generadores (eliminación de placeholders) y la verificación de existencia en la auditoría. |
| Pipeline como grafo secuencial P1-P19 | `pipeline.py` | v7.5.2 añade un guard (if cronológico + intercambios nuevos) antes de invocar `SubprocesoArchivos`; no introduce pasos paralelos. |
| Abstracción `platforms/` | `platforms/__init__.py`, `platforms/interfaces.py`, `platforms/zai/` | Portabilidad NH29 ya materializada. v7.5.2 no la toca. |
| `RotatingFileHandler` existente | `mini-services/pipeline-daemon/index.py` (añadido por v7.5 D10) | Ya existe. v7.5.2 no lo toca. |
| `subagents/launcher.py`, `subagents/_task_bridge.py` | `subagents/` | Launcher de subagentes — v7.5.2 no lo modifica. |
| `process/orchestrator.py` (4 opciones del Flujo 3) | `process/orchestrator.py` | Ya devuelve 4 opciones desde v7.2 F7; C-15 (v7.5.1) lo extiende a sin share_id. v7.5.2 no lo toca. |
| Endpoint `/elegir-opcion-contexto` | `mini-services/pipeline-daemon/index.py:165, 381-481` | YA existe y funciona. v7.5.2 no lo toca (D1 sólo añade persistencia en `main()`). |
| `_VigilanteWorkspace` (monitor de progreso) | `mini-services/pipeline-daemon/index.py:582-650` | C-16 (v7.5.1) lo definió como monitor de progreso. v7.5.2 no lo toca (D1 escribe `_daemon_status.json` desde `main()`, no desde el vigilante). |
| `models.py` | `models.py` | Modelos Pydantic inalterables. |
| `pipeline_auditoria.auditar_bloques` / `auditar_metadata` / `auditar_calidad` (cuerpo) | `pipeline_auditoria.py` (líneas 202, 239, 280-360) | v7.5 D5 ya simplificó `auditar_calidad` a existencia/estructura. v7.5.2 añade verificación explícita de los 4 archivos en `auditar_workspace_completo` (línea 377); no toca `auditar_calidad`. |
| `pipeline_archivos.SubprocesoArchivos._generar_archivos_recuperacion` (cuerpo de pasos 1-3) | `pipeline_archivos.py:51-217` | D4 toca sólo el paso 4 (líneas 218-239: plantilla con `__*__` y llamada a `_reemplazar_placeholders_objetivo`); los pasos 1-3 (00, 02, 01) no se tocan. D3 añade condicionalidad en el pipeline antes de invocar, no dentro del método. |
| Logger unificado P1-P19 con I/O data | `pipeline.py`, `process/recovery_cycle.py`, `process/incremental_cycle.py` | v7.5 D10 ya lo implementó. v7.5.2 no lo toca. |

**Regla NH6:** cualquier modificación fuera de la intervención quirúrgica declarada en §8 se considera violación del factor 6 y bloquea el paso a P.

---

## 8. Alcance por archivos (tabla con archivos tocables por módulo, marcadores de líneas quirúrgicas)

| # | Módulo | Archivo | Líneas quirúrgicas | Decisión / Criterio | Cambio |
|---|---|---|---|---|---|
| 1 | PlaceholderReplacer | `generation/placeholder_replacer.py` | 1-127 (archivo completo) | D4 / C-17 | **Eliminar el archivo entero.** Sin sustitución por otro reemplazador. |
| 2 | SubprocesoArchivos | `pipeline_archivos.py` | 218-239 (paso 4: plantilla 03 + llamada a `_reemplazar_placeholders_objetivo`), 433 (segunda llamada), ~890-1010 (método `_reemplazar_placeholders_objetivo` completo) | D4 / C-17 | Eliminar `_reemplazar_placeholders_objetivo` (método entero). Eliminar las 2 llamadas (líneas 239, 433). Reescribir el paso 4 (líneas 218-239): rellenar datos del modelo, Director, email, acta por código (vía `ZaiLLM`, `PlatformAuth`/`CredentialManager`, primer exchange cronológico) antes de `write_text`; si un dato no está disponible, sección vacía + `_emit_pending_task(tipo="archivo_recuperacion_03", bundle_D9)`. **Los pasos 1-3 (00, 02, 01) no se tocan (factor 6).** |
| 3 | EstadoGenerator | `generation/estado_generator.py` | 1236, 1241, 1299-1305, 1353-1354, 1365, 1391 (docstring + prompt W3 que menciona `__*__`) | D4 / C-17 | Limpiar docstring y prompt: eliminar toda mención a `__MODELO_AGENTE__`, `__DIRECTOR__`, `__EMAIL__`, `__ACTA_NACIMIENTO__`. El W3 genera contenido real o la sección queda vacía + pending_task D9 (lastrado por el W3 que ya retorna None/vacío cuando no completa). **No tocar `_secciones_g0_g1` línea 1092-1094 (C-14, referencia a `03_objetivo_proyecto.md`).** |
| 4 | CicloW3 (sólo docstring) | `pipeline_w3.py` | 498, 1841 (docstring/comentario que menciona `pendiente_enriquecer_w3`) | D4 / C-17 | Limpiar docstring: eliminar mención a `pendiente_enriquecer_w3`. **No tocar `_ciclo_w3` cuerpo (factor 6).** |
| 5 | AuditorWorkspace | `pipeline_auditoria.py` | 377-506 (especialmente 398-401, añadir bloque antes de delegar a `auditar_calidad`) | D2 / C-18 | Añadir bloque explícito: para cada uno de los 4 archivos (`00_estado_actual.md`, `01_indice_recuperacion.md`, `02_decisiones_clave.md`, `03_objetivo_proyecto.md`), `if not (ws / nombre).exists(): _emit(tipo="archivo_recuperacion_0X", bloque_id="", purpose="auditar.archivo_recuperacion_0X", prompt="...", extra_ctx={"bundle": {...D9...}})`. Bundle D9: `task_id`, `tipo`, `motivacion`, `contexto` (workspace_dir + archivo_esperado), `motivo_fallo` ("archivo_ausente"), `datos_entrada` (ruta esperada), `intentos` (0). **No tocar `auditar_calidad` cuerpo (factor 6).** |
| 6 | D7 (despachar_por_tipo) | `pipeline_d7.py` | 48-57 (TIPO_A_MODULO), 127-138 (rama SubprocesoArchivos) | D2 / C-18 | Granular la rama SubprocesoArchivos: si `tipo == "archivo_recuperacion_00" or tipo == "archivo_recuperacion_03"`: `SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)`. Si `tipo == "archivo_recuperacion_01"`: `SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=ws)`. Si `tipo == "archivo_recuperacion_02"`: `SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=ws)`. **No tocar `_bucle_d7` (factor 6).** |
| 7 | ContextoPipeline | `pipeline.py` | sitio de invocación de `SubprocesoArchivos._generar_archivos_recuperacion` (alrededores del alias línea 2591) | D3 / C-19 | Añadir guard: `if _es_cronologico(fuente) and _hay_intercambios_nuevos(fuente, ws): SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)`. Implementar `_es_cronologico(fuente)` (verifica estructura de exchanges con timestamps) y `_hay_intercambios_nuevos(fuente, ws)` (compara timestamp del exchange más reciente de la fuente contra timestamp del primer exchange del `bloque_01.md` del workspace). **No introducir pasos paralelos (factor 6).** |
| 8 | PipelineDaemonServer (Handler) | `mini-services/pipeline-daemon/index.py` | 273-285 (`/generar-archivos` endpoint) | D3 / C-19 | El endpoint `/generar-archivos` respeta la misma condicionalidad: si no es cronológico o no hay intercambios nuevos, retorna `{"skipped": true, "motivo": "..."}` sin invocar `SubprocesoArchivos`. **No tocar `/elegir-opcion-contexto` (factor 6).** |
| 9 | PipelineDaemonServer (main) | `mini-services/pipeline-daemon/index.py` | 530-579 (main, especialmente 543-558 hilo `_disparar_pipeline`) | D1 / C-20 | `main()` captura el resultado de `_pipeline_run(...)`: `result = _pipeline_run(...)`. Tras la llamada, `if result and getattr(result, "reason", "") == "workspace_exists_chat_id_differs" and getattr(result, "opciones", None): _persistir_opciones_caso4(result.opciones, workspace_dir=WORKSPACE_DIR)`. Implementar `_persistir_opciones_caso4(opciones, workspace_dir)`: escribe `_daemon_status.json` con `{"status": "waiting_for_agent", "motivo": "workspace_exists_chat_id_differs", "opciones": [...], "updated_at": <ISO8601>}`. **No tocar `_VigilanteWorkspace` (factor 6).** |
| 10 | Tests legacy | `tests/test_secciones_estado_regex_w3_v72.py` | 1-124 (archivo completo) | D4 / C-17 | Actualizar o retirar tests que esperan `pendiente_enriquecer_w3:d4|a3|a4` (ya no se emiten desde v7.5 D4). Si se retiran, registrar en `tests/README.md` o equivalente. |
| 11 | Tests nuevos (fase P) | `tests/test_sin_placeholders_v752.py`, `tests/test_auditoria_detecta_archivos_ausentes_v752.py`, `tests/test_subproceso_archivos_condicional_v752.py`, `tests/test_daemon_persiste_opciones_caso4_v752.py` | (nuevos) | C-17, C-18, C-19, C-20 | Se crean en la fase P (no en la E). El motor v1.9.0 GH-12 los acepta como `test_existente` con `expected=exit 0` sólo tras la fase P; antes, el check es `inventario` (presencia del archivo de test). |

**Total: 9 archivos Python modificados + 1 archivo eliminado (`generation/placeholder_replacer.py`) + 1 archivo de test retirado/actualizado + 4 archivos de test nuevos (fase P).**

---

## 9. Portabilidad dual NH29 (checklist P1-P6, viaja SIEMPRE dentro del ítem c)

- [x] **[P1]** Imports sin rutas absolutas ni dependencias exclusivas de un solo entorno.
  - Verificación: `grep -rnE "^import\s+/|^from\s+/" contexto_zai/ --include="*.py"` → 0.
  - Excepción conocida y aceptada (pendiente de re-conciliación futura): `mini-services/pipeline-daemon/index.py` línea 42 `sys.path.insert(0, "/home/z/my-project")`. v7.5 §11 C1.1 ya la declaró como propuesta; v7.5.2 no la resuelve (no está en el informe de conciliación v7.5.2 D1-D4).
  - D4 no introduce nuevas rutas absolutas: el reemplazo de placeholders se hace por código con `ZaiLLM()`, `PlatformAuth`/`CredentialManager`, y el primer exchange cronológico se lee del `bloque_01.md` del workspace (ruta relativa al workspace).
- [x] **[P2]** Rutas relativas a la raíz del proyecto; separadores portables (`pathlib.Path`).
  - Verificación: `grep -rnE "os\.path\.join\(|\"\\\\\"" contexto_zai/ --include="*.py" | grep -v "platforms/"` → 0 o justificado.
  - D1 usa `Path(workspace_dir) / "_daemon_status.json"` — portable.
  - D2 usa `(ws / "00_estado_actual.md").exists()` etc. — portable.
  - D3 lee `ws / "bloque_01.md"` — portable.
- [x] **[P3]** Textos y código en UTF-8 sin BOM; escrituras con `encoding="utf-8"` declarada.
  - Verificación: `grep -rnE "\.write_text\(|\.read_text\(|open\(" contexto_zai/ --include="*.py" | grep -v "encoding="` → 0 o justificado.
  - D1 escribe `_daemon_status.json` con `path.write_text(json.dumps(...), encoding="utf-8")`.
  - D4 reescribe el paso 4 con `objetivo_path.write_text(plantilla, encoding="utf-8")` (ya presente en v7.5.1).
- [x] **[P4]** Fines de línea LF.
  - Verificación: `file contexto_zai/mini-services/pipeline-daemon/index.py` → "ASCII text" o "UTF-8 Unicode text" (sin "with CRLF line terminators").
  - El editor del sandbox escribe LF por defecto; `.gitattributes` no fuerza CRLF.
- [x] **[P5]** Sentencias de prueba y tests del baremo ejecutables en AMBOS entornos (Linux + Windows).
  - Verificación: `python3 -m pytest contexto_zai/tests/test_*_v752.py -v` en Linux + `python -m pytest contexto_zai/tests/test_*_v752.py -v` en Windows PowerShell.
  - Equivalentes de grep en Windows: `Select-String -Path contexto_zai/pipeline_archivos.py -Pattern "__MODELO_AGENTE__"`.
  - El check AST de C-19 (paso 2) usa `python3 -c "import ast, ..."` — portable (Windows: `python -c "import ast, ..."`).
- [x] **[P6]** Ningún comando del baremo que solo exista en uno de los dos entornos.
  - Verificación: revisión manual de §4, §6, §10 — todos los comandos usan `grep` (disponible vía `Select-String` en PowerShell o `findstr` en cmd), `python3`/`python` (intercambiables), `test -f` (en Windows: `Test-Path`), o `pytest` (intercambiable).
  - Excepción: `curl` no se usa en v7.5.2 (los criterios son `grep`/`python -c`/`test_existente`).

---

## 10. Criterios de aceptación verificables (tabla con los 4 criterios C-17..C-20 + comando mecánico)

| Criterio | Decisión | Tipo | Verificación mecánica (Linux + Windows) | Esperado |
|---|---|---|---|---|
| **C-17** | D4 — sin placeholders en código activo | ausencia + ausencia + ausencia + ausencia + test_existente | `test ! -f contexto_zai/generation/placeholder_replacer.py && echo OK` (OK); `grep -rnE "_reemplazar_placeholders_objetivo\|placeholder_replacer\|PlaceholderReplacer" contexto_zai/ --include="*.py" \| grep -v "/tests/" \| wc -l` (=0); `grep -rnE "__MODELO_AGENTE__\|__DIRECTOR__\|__EMAIL__\|__ACTA_NACIMIENTO__" contexto_zai/ --include="*.py" \| wc -l` (=0); `grep -rnE "pendiente_enriquecer_w3" contexto_zai/ --include="*.py" \| wc -l` (=0); `python3 -m pytest contexto_zai/tests/test_sin_placeholders_v752.py -v` (exit 0) | 5 checks |
| **C-18** | D2 — auditoría detecta archivos ausentes | presencia + presencia + presencia + test_existente | `grep -nE "00_estado_actual\.md.*exists\(\)\|01_indice_recuperacion\.md.*exists\(\)\|02_decisiones_clave\.md.*exists\(\)\|03_objetivo_proyecto\.md.*exists\(\)" contexto_zai/pipeline_auditoria.py \| wc -l` (≥4); `grep -nE "archivo_recuperacion_0[0-3]" contexto_zai/pipeline_auditoria.py \| wc -l` (≥4); `grep -nE "SubprocesoArchivos\._regenerar_indice_tras_enriquecimiento\|SubprocesoArchivos\._consolidar_decisiones_llm" contexto_zai/pipeline_d7.py \| wc -l` (≥2); `python3 -m pytest contexto_zai/tests/test_auditoria_detecta_archivos_ausentes_v752.py -v` (exit 0) | 4 checks |
| **C-19** | D3 — SubprocesoArchivos condicional | presencia + presencia (AST) + test_existente | `grep -nE "timestamp.*bloque_01\|bloque_01.*timestamp\|cronologico\|intercambios_nuevos" contexto_zai/pipeline.py \| wc -l` (≥1); `python3 -c "import ast; src=open('contexto_zai/pipeline.py',encoding='utf-8').read(); t=ast.parse(src); found=any(isinstance(w,ast.Call) and isinstance(w.func,ast.Attribute) and w.func.attr=='_generar_archivos_recuperacion' for n in ast.walk(t) if isinstance(n,ast.If) for w in ast.walk(n)); print('OK' if found else 'FAIL')"` (OK); `python3 -m pytest contexto_zai/tests/test_subproceso_archivos_condicional_v752.py -v` (exit 0) | 3 checks |
| **C-20** | D1 — daemon persiste opciones del Caso 4 | presencia + presencia + presencia + test_existente | `grep -nE "result\s*=\s*_pipeline_run\(\|result\s*=\s*pipeline\.run\(" contexto_zai/mini-services/pipeline-daemon/index.py \| wc -l` (≥1); `grep -nE "waiting_for_agent\|workspace_exists_chat_id_differs" contexto_zai/mini-services/pipeline-daemon/index.py \| wc -l` (≥1); `grep -nE "/elegir-opcion-contexto" contexto_zai/mini-services/pipeline-daemon/index.py \| wc -l` (≥1, sin cambios — factor 6); `python3 -m pytest contexto_zai/tests/test_daemon_persiste_opciones_caso4_v752.py -v` (exit 0) | 4 checks |

**Total: 4 criterios, 16 checks en catálogo cerrado (presencia, ausencia, test_existente, AST).**

**Trazabilidad GH-12 (motor v1.9.0):** cada criterio C-17..C-20 se cita al menos una vez en §1, §2, §3, §4, §6, §8, §10. El motor lo verificará al cargar.

---

## 11. Orden de ataque (D4 → D2 → D3 → D1)

El orden es el conciliado en el informe de conciliación v7.5.2 §4:

| # | Decisión | Módulo principal | Criterio | Justificación del orden |
|---|---|---|---|---|
| 1 | **D4** | `generation/placeholder_replacer.py` + `pipeline_archivos.py` + `generation/estado_generator.py` + `pipeline_w3.py` (docstring) + tests legacy | C-17 | **Primero** porque D2 y D3 dependen de que no haya placeholders. Si los placeholders siguen, los archivos de recuperación "parecen" completos pero están degradados; la auditoría (D2) no puede detectarlos como ausentes; SubprocesoArchivos (D3) regeneraría con placeholders. |
| 2 | **D2** | `pipeline_auditoria.py` + `pipeline_d7.py` (enrutamiento) | C-18 | **Segundo** porque depende de D4: si los archivos se generan sin placeholders, la auditoría puede verificar existencia real (no "existe pero con `__*__`"). Además, el enrutamiento granular en D7 (01 → regenerar_indice, 02 → consolidar_decisiones) sólo tiene sentido si los archivos se generan correctamente (D4). |
| 3 | **D3** | `pipeline.py` + `mini-services/pipeline-daemon/index.py` (endpoint `/generar-archivos`) | C-19 | **Tercero** porque depende de D2: si la auditoría detecta ausencia y D7 regenera, entonces la invocación proactiva de SubprocesoArchivos (desde el pipeline y desde el endpoint) debe ser condicional para no sobreescribir lo que D7 acaba de regenerar. |
| 4 | **D1** | `mini-services/pipeline-daemon/index.py` (`main`) | C-20 | **Cuarto** porque es independiente de D4/D2/D3 (es sobre la captura del resultado del pipeline, no sobre los archivos) pero se hace al final para que el Caso 4 (que dispara `main()` a capturar opciones) funcione sobre un pipeline ya corregido (sin placeholders, con auditoría detectando ausencia, con SubprocesoArchivos condicional). |

**Justificación del orden (resumen):**

1. **D4 primero:** D2 (auditoría) y D3 (SubprocesoArchivos) operan sobre archivos de recuperación. Si los archivos tienen placeholders, ambos fallan silenciosamente. D4 garantiza que los archivos son reales o están vacíos + pending_task.
2. **D2 segundo:** la auditoría necesita archivos reales (D4) para que la verificación de existencia tenga sentido. El enrutamiento granular en D7 (01 → regenerar_indice, 02 → consolidar_decisiones) necesita los generadores limpios (D4).
3. **D3 tercero:** SubprocesoArchivos condicional evita sobreescribir lo que D7 (con enrutamiento granular de D2) acaba de regenerar. La condicionalidad compara timestamps del `bloque_01` — que tiene que estar bien generado (D4).
4. **D1 cuarto:** la captura del Caso 4 en `main()` es ortogonal a D4/D2/D3 pero se hace al final para probar sobre un pipeline ya corregido.

---

## 12. Cierre

Esta spec v7.5.2 cierra las 4 decisiones D1-D4 del informe de conciliación v7.5.2, sin tocar el factor 6 (§7). Los 4 criterios C-17..C-20 están citados en §1, §2, §3, §4, §6, §8, §10, §11 (trazabilidad GH-12). El baremo (§e del prompt) se cumple:

1. **Los 13 factores** de la E respondidos — ✓ (§2).
2. **4 decisiones D1-D4 con criterios verificables mecánicamente** — ✓ (§6, §10; 4 criterios C-17..C-20, 16 checks).
3. **Alcance por archivos** declarado — ✓ (§8; 9 archivos modificados + 1 eliminado + 1 test retirado/actualizado + 4 tests nuevos).
4. **Factor 6 declarado explícitamente** — ✓ (§7).
5. **Portabilidad dual NH29** checklist P1-P6 — ✓ (§9).
6. **Orden de ataque D4→D2→D3→D1** — ✓ (§11).

**Heurísticas aplicadas:**
- **NH18 (parche quirúrgico):** v7.5.2 no reescribe módulos; elimina `placeholder_replacer.py` (archivo entero), elimina `_reemplazar_placeholders_objetivo` (método), añade verificación de existencia en `auditar_workspace_completo` (bloque nuevo), granula el enrutamiento en `despachar_por_tipo` (rama SubprocesoArchivos), añade guard en el pipeline (if cronológico + intercambios nuevos), captura el resultado en `main()` (3 líneas nuevas + 1 función helper). Ninguna reescritura.
- **NH21 (sin hardcoding):** D4 no introduce literales de datos del Director; los lee de `PlatformAuth`/`CredentialManager` (vía código). D1 no hardcodea las opciones del Caso 4; las lee de `result.opciones` que devuelve `Orchestrator.activate()`.
- **NH25 (datos reales):** D4 elimina placeholders; los archivos de recuperación salen con datos reales o sección vacía + pending_task D9.
- **NH29 (portabilidad dual):** ver §9.

**Pasa a la valoración del Crítico (el agente).**

**Fin de la spec v7.5.2.**
