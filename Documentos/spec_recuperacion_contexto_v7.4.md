# Spec v7.4 — Daemon auditor al arranque + log estructurado completo + Gauntlet startup

**Versión:** 7.4
**Fecha:** 2026-12-05
**Base:** v7.3 (commit 7a51346)
**Conciliación:** 5 bugs detectados al observar el daemon pasivo + worklog del otro agente CZAI.

---

## 1. Propósito

El daemon del pipeline contexto_zai es **pasivo por diseño** (estrategia v1.8.2 §9: "el daemon es PASIVO, no genera ciclos por sí mismos"). Pero el Director concilió que el daemon **debe auditar el workspace al arrancar**: detectar carencias (archivos faltantes, bloques incompletos), generar pending_tasks, y marcar `status="waiting_for_agent"` si hay carencias. Esto es lo que el proceso "exige" al agente.

Además, el log del daemon debe tener feedback completo de cada etapa del pipeline (P1-P19) con timestamps, duración, resultado Y datos de entrada/salida, para poder detectar bugs.

---

## 2. Criterios verificables

### Bug 1 — Daemon audita al arrancar

**Criterio B1.1:** El `main()` del daemon, tras iniciar el HTTP server, ejecuta `AuditorWorkspace.auditar_completitud(workspace_dir)` automáticamente.

**Criterio B1.2:** Si la auditoría detecta carencias (total_carencias > 0), el daemon marca `status="waiting_for_agent"` en `_daemon_status.json` y persiste las pending_tasks.

**Criterio B1.3:** Si la auditoría detecta 0 carencias, el daemon marca `status="running"` (listo para servir endpoints).

**Criterio B1.4:** El log del daemon registra: "P0 auditoria_startup: N carencias detectadas, status=waiting_for_agent|running".

### Bug 2.1 — P4, P8-P13 con marcas en recovery_cycle.py

**Criterio B2.1:** `recovery_cycle.py` marca P4 (auditoría inicial), P8, P9, P10, P11, P12, P13 con inicio/fin/timestamp/duración.

### Bug 2.2 — Datos de entrada/salida en marcas P{n}

**Criterio B2.2:** Las marcas P{n} fin incluyen datos de salida relevantes (bloques=N, mensajes=N, archivos=N, carencias=N, pending_tasks=N según el paso).

### Bug 2.3 — RotatingFileHandler en daemon

**Criterio B2.3:** El daemon usa `RotatingFileHandler` para `serve.log` (max 10MB, 3 backups), no `basicConfig(stream=sys.stdout)`.

### Bug 2.4 — incremental_cycle.py con marcas P{n}

**Criterio B2.4:** `incremental_cycle.py` marca sus pasos con el patrón P{n} inicio/fin/timestamp/duración.

### Bug 3 — _launch.sh incluye pipeline-daemon

**Criterio B3.1:** `_launch.sh` lanza los 3 mini-servicios: jwt-bridge, task-bridge Y pipeline-daemon.

### Gauntlet — Daemon levanta y hace suyo el pipeline

**Criterio G1:** Tras lanzar el daemon, el log muestra P0 auditoria_startup con carencias detectadas.

**Criterio G2:** `_daemon_status.json` refleja el estado real del workspace (no stale).

**Criterio G3:** Si faltan 00 y 03, el daemon lo detecta y marca waiting_for_agent.

---

## 3. Lo que NO cambia

- La cascada N1→N2→N3 y su invariante.
- El W3 y sus 9 pasos.
- El D7 como terminación (A4 v7.3).
- Los endpoints existentes.
- La abstracción de plataforma.
