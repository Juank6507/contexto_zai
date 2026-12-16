# Spec v7.5.1 — C-15 Orchestrator Caso 4 sin share_id + C-16 VigilanteWorkspace monitor de progreso

**Versión:** 7.5.1
**Fecha:** 2026-12-07
**Base:** v7.5 (commit f8c3b40)
**Ficha congelada:** C-15 + C-16 (8 criterios, aprobados por el Director)

---

## C-15 — Orchestrator presenta 4 opciones cuando workspace existe y chat_id difiere (incluso sin share_id)

### Factor 1 — Qué falla
`_has_metadata()` en `orchestrator.py` exige `meta.chat_id and meta.share_id`. Los contextos generados desde fuente externa no tienen `share_id`. Cuando `_has_metadata()` retorna `False` por falta de `share_id`, el Orchestrator trata el workspace existente como "primera vez" (Caso 1 → RecoveryCycle) en vez de detectar que el chat_id difiere y presentar las 4 opciones (Caso 4).

### Factor 3 — Dónde falla
`process/orchestrator.py` línea 399: `return bool(meta.chat_id and meta.share_id)`

### Factor 5 — Qué debe pasar después
`_has_metadata()` retorna `True` si tiene `chat_id` (aunque no tenga `share_id`). El Orchestrator llega a la comparación de chat_ids, detecta que difieren, y devuelve `reason="workspace_exists_chat_id_differs"` con 4 opciones.

---

## C-16 — VigilanteWorkspace es monitor de progreso, no escáner de carencias

### Factor 1 — Qué falla
El `_VigilanteWorkspace` actual escanea carencias (archivos faltantes, pending tasks) y marca `waiting_for_agent`. Debería ser un monitor de progreso: contar bloques completos en T1, esperar, contar en T2. Si no hay progreso → N1 o N2 está stuck.

### Factor 3 — Dónde falla
`mini-services/pipeline-daemon/index.py` líneas 582-650: `_escanear_carencias()`, `_notificar_agente()` que marca `waiting_for_agent`.

### Factor 5 — Qué debe pasar después
VigilanteWorkspace monitorea progreso (bloques completos T1 vs T2). No marca `waiting_for_agent`. No escanea archivos faltantes. No escribe `_daemon_status.json`.

---

## Criterios verificables (ficha congelada)

| ID | Tipo | Objetivo | Patrón | Esperado |
|---|---|---|---|---|
| C-15.1 | ausencia | orchestrator.py | `and meta.share_id` | 0 |
| C-15.2 | presencia | orchestrator.py | `workspace_exists_chat_id_differs` | 1 |
| C-15.3 | test_existente | tests/test_caso4_sin_shareid.py | exit 0 | — |
| C-16.4 | ausencia | index.py _VigilanteWorkspace | `waiting_for_agent` | 0 |
| C-16.5 | ausencia | index.py _VigilanteWorkspace | `_escanear_carencias` | 0 |
| C-16.6 | ausencia | index.py _VigilanteWorkspace | `_notificar_agente` | 0 |
| C-16.7 | presencia | index.py _VigilanteWorkspace | `progreso` o `bloques_completos` | 1 |
| C-16.8 | test_existente | tests/test_vigilante_progreso.py | exit 0 | — |
