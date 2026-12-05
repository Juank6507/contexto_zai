# Plan de refactorización v7.4

**Versión:** 7.4
**Fecha:** 2026-12-05
**Spec:** `Documentos/spec_recuperacion_contexto_v7.4.md`

---

## Fases

### Fase 1 — Bug 1: Daemon audita al arrancar
- `mini-services/pipeline-daemon/index.py`: `main()` llama `AuditorWorkspace.auditar_completitud(workspace_dir)` tras iniciar HTTP server.
- Si carencias > 0 → `status="waiting_for_agent"` + persistir pending_tasks.
- Si carencias = 0 → `status="running"`.
- Log: "P0 auditoria_startup: N carencias, status=X".

### Fase 2 — Bug 2.3: RotatingFileHandler en daemon
- `mini-services/pipeline-daemon/index.py`: reemplazar `basicConfig(stream=sys.stdout)` por `RotatingFileHandler` para `serve.log` (10MB, 3 backups) + stdout.

### Fase 3 — Bug 3: _launch.sh incluye pipeline-daemon
- `mini-services/_launch.sh`: añadir lanzamiento de pipeline-daemon (port 8088).

### Fase 4 — Bug 2.1: P4, P8-P13 markers en recovery_cycle.py
- Añadir marcas P{n} inicio/fin con `_paso_inicio`/`_paso_fin` para P4, P8-P13.

### Fase 5 — Bug 2.4: P{n} markers en incremental_cycle.py
- Añadir marcas P{n} inicio/fin para los pasos del incremental cycle.

### Fase 6 — Bug 2.2: Datos I/O en marcas P{n}
- Añadir datos de salida (bloques=N, mensajes=N, etc.) a las marcas P{n} fin que no los tienen.

### Fase 7 — Gauntlet + empaquetado
- Test: lanzar daemon, verificar P0 auditoria_startup en log, verificar _daemon_status.json refleja carencias.
- Empaquetar zip v7.4.
