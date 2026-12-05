# Spec v7.4 — Unificación pipeline-run + endpoint elegir-opcion-contexto

**Versión:** 7.4
**Fecha:** 2026-12-04
**Estado:** Especificación emitida (E del DCEPI); implementación ya verificada mecánicamente.
**Previa:** v7.3 (commit `62322aa`).
**Conciliación base:** el mapa conceptual v7.3 dice "un solo camino, 3 fuentes" pero el daemon tenía `/pipeline-run` (solo fuente C) y `/ampliar-contexto` (solo fuentes A/B) separados, sin comunicación entre sí, y sin endpoint para que el Director eligiera opción en el Flujo 3. Esto ya estaba conciliado desde v7.2 (item 2: 4 opciones del Caso 4) pero el daemon no lo materializaba.

## 1. Propósito

Alinear el daemon con el mapa conceptual: **un solo endpoint `/pipeline-run`** que acepte las 3 fuentes (C chat propio, A archivo cronológico, B documento arbitrario/hipervínculo) y corra los 7 pasos del pipeline (auditar → generar bloques → cascada → pending tasks → archivos → auditar final → D7). Añadir **`POST /elegir-opcion-contexto`** para que el Director elija una de las 4 opciones cuando el Flujo 3 (workspace existe + chat_id no coincide) lo requiera.

## 2. Los 13 factores

### Imprescindibles (5)
1. **Qué falla:** el daemon tiene 2 endpoints separados (`/pipeline-run` y `/ampliar-contexto`) que no se comunican. `/pipeline-run` solo extrae del chat (fuente C). `/ampliar-contexto` solo procesa fuente externa (A/B) y no corre P14-P19. El Flujo 3 devuelve 4 opciones pero no hay endpoint para recibirlas.
2. **Por qué falla:** separación histórica de v6.x cuando las fuentes eran distintas. v7.2 concilió el Flujo 3 con 4 opciones pero el daemon no materializó el endpoint `/elegir-opcion-contexto` que el mapa conceptual menciona.
3. **Dónde falla:** `contexto_zai/mini-services/pipeline-daemon/index.py` — `_handle_pipeline_run` (no acepta fuente externa) + ausencia de `_handle_elegir_opcion_contexto`.
4. **Cómo reproducirlo:** invocar `POST /pipeline-run` con `source_type`+`source_path` → error "faltan campos obligatorios: chat_id". Invocar `POST /elegir-opcion-contexto` → 404 (no existe).
5. **Qué debe pasar después:** `/pipeline-run` acepta las 3 fuentes y corre el pipeline completo. `/elegir-opcion-contexto` enruta la opción elegida al ciclo correcto.

### Necesarios (5)
6. **Qué no se toca (factor 6):** `pipeline.py`, `process/orchestrator.py` (ya devolvía 4 opciones desde v7.2 F7), `pipeline_archivos.py`, `pipeline_w3.py`, `pipeline_cascada.py`, `pipeline_d7.py`, `pipeline_auditoria.py`, `models.py`.
7. **Precondiciones:** daemon corriendo en 8088, workspace con metadata.
8. **Invariantes:** invariante de acceso al LLM (W3→cascada→N1→N2→N3) intacta. `/ampliar-contexto` queda como backward-compatible.
9. **Impacto colateral:** ningún endpoint existente cambia su comportamiento. Solo se añaden campos opcionales a `/pipeline-run` y un endpoint nuevo.
10. **Severidad:** media — el Flujo 3 no se podía completar sin este endpoint.

### Prescindibles (3)
11. **Evidencia:** verificación mecánica con `curl` (ver §4).
12. **Antecedentes:** v7.2 item 2 (4 opciones del Caso 4), v7.3 A5 (auditoría inicial comunica fallo).
13. **Alternativas descartadas:** eliminar `/ampliar-contexto` (rompe backward-compat); mover la lógica al `Orchestrator` (factor 6).

## 3. Alcance por archivos

| Archivo | Cambio |
|---|---|
| `contexto_zai/mini-services/pipeline-daemon/index.py` | `/pipeline-run` reescrito (acepta 3 fuentes + propaga opciones) + `_handle_elegir_opcion_contexto` nuevo |

**0 archivos nuevos. 1 archivo modificado.**

## 4. Criterios de aceptación verificables mecánicamente

- **CA1:** `grep -nE "/elegir-opcion-contexto" contexto_zai/mini-services/pipeline-daemon/index.py` muestra el endpoint.
- **CA2:** `curl -X POST /pipeline-run -d '{"source_type":"file","source_path":"/x"}'` no devuelve "faltan chat_id" (acepta fuente externa).
- **CA3:** `curl -X POST /pipeline-run -d '{}'` devuelve error "faltan campos obligatorios: chat_id o (source_type + source_path)".
- **CA4:** `curl -X POST /elegir-opcion-contexto -d '{"opcion":5}'` devuelve error "opción inválida".
- **CA5:** `curl -X POST /elegir-opcion-contexto -d '{"opcion":1}'` devuelve error "opción 1 requiere chat_id".
- **CA6:** `curl -X POST /elegir-opcion-contexto -d '{"opcion":3}'` devuelve error "opción 3 requiere source_type + source_path".
- **CA7:** `/ampliar-contexto` sigue respondiendo (backward-compatible).
- **CA8:** `python3 -c "import py_compile; py_compile.compile('contexto_zai/mini-services/pipeline-daemon/index.py', doraise=True)"` OK.
- **CA9:** Flujo 3 verificado: `Orchestrator.activate()` con `chat_id` distinto al metadata devuelve `reason="workspace_exists_chat_id_differs"` + 4 opciones.
- **CA10:** factor 6 intacto: `grep -c "_ciclo_w3\|PROMPT_FUSIONADO_W1W2W3\|procesar_tarea" contexto_zai/pipeline_w3.py contexto_zai/pipeline_cascada.py` sin cambios.

## 5. Portabilidad dual (NH29)

- [P1] Imports sin rutas absolutas.
- [P2] Rutas relativas; `pathlib.Path`.
- [P3] UTF-8 sin BOM; `encoding="utf-8"`.
- [P4] Fines de línea LF.
- [P5] Sentencias de prueba ejecutables en Linux + Windows.
- [P6] Sin comandos Unix-only.
