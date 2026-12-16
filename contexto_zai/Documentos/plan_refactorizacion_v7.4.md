# Plan v7.4 — Unificación pipeline-run + elegir-opcion-contexto

**Versión:** 7.4
**Fecha:** 2026-12-04
**Estado:** Plan emitido (P del DCEPI); implementación ya verificada.
**Spec referenciada:** `Documentos/spec_recuperacion_contexto_v7.4.md`.

## 1. Mapeo fases → criterios

| Fase | Criterios que cierra |
|---|---|
| F1 — `/pipeline-run` unificado (3 fuentes) | CA2, CA3 |
| F2 — `/elegir-opcion-contexto` nuevo | CA1, CA4, CA5, CA6 |
| F3 — `/ampliar-contexto` backward-compatible | CA7 |
| F4 — Compilación + factor 6 intacto | CA8, CA10 |
| F5 — Flujo 3 verificado | CA9 |
| F6 — Gauntlet determinista + empaquetado .zip | entrega |

## 2. Orden de dependencia

F1 → F2 → F3 → F4 → F5 → F6.

## 3. Detalle por fase

### F1 — `/pipeline-run` unificado
- **Archivo:** `contexto_zai/mini-services/pipeline-daemon/index.py` (`_handle_pipeline_run`).
- **Tareas:** aceptar `source_type`+`source_path` además de `chat_id`+`jwt`. Si trae fuente externa, enrutar a `ampliar_contexto()` + `pipeline.run()`. Propagar `reason` y `opciones` del `OrchestratorResult`.
- **Verificación:** CA2, CA3.

### F2 — `/elegir-opcion-contexto` nuevo
- **Archivo:** mismo.
- **Tareas:** añadir endpoint + handler. Recibe `opcion` (1-4). Opción 1/2/4 → `pipeline.run()`. Opción 3 → `ampliar_contexto()` + `pipeline.run()`.
- **Verificación:** CA1, CA4, CA5, CA6.

### F3 — `/ampliar-contexto` backward-compatible
- **Archivo:** mismo (sin cambios).
- **Verificación:** CA7.

### F4 — Compilación + factor 6
- **Verificación:** CA8 (`py_compile`), CA10 (`grep` factor 6 intacto).

### F5 — Flujo 3 verificado
- **Verificación:** CA9 (simular con `share_id` poblado).

### F6 — Gauntlet + empaquetado
- **Tareas:** ejecutar los 10 criterios con datos reales. Generar `update_czai.ps1` desde plantilla v1.2. Empaquetar .zip sin `.git` (L022). Sentencias con prefijo `contexto_zai.` + PYTHONPATH=parent (L023).
- **Verificación:** veredicto JSON `{aprobado: true, items_fallados: []}`.
