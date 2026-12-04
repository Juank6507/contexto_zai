# Plan de refactorización v7.3

**Versión:** 7.3
**Fecha:** 2026-12-04
**Base:** v7.2 (commit `a4a66bc`)
**Spec:** `Documentos/spec_recuperacion_contexto_v7.3.md`

---

## Fases

### Fase 1 — A4: D7 como terminación (no re-lanza W3, informe, pending=0)

**Archivos:**
- `pipeline_d7.py`:
  - Eliminar llamada `CicloW3._ciclo_w3` en `despachar_por_tipo` (línea 127).
  - `despachar_por_tipo` deja de enrutar a W3 — las pending tasks quedan para el agente.
  - Añadir `generar_informe_incompletitud(pending_tasks) -> str` que produce el informe al Director.
  - `_bucle_d7_completitud` verifica `len(pending_tasks)==0` antes de marcar done. Si >0, genera informe.
  - El D7 entrega las pending tasks al agente (vía daemon inline, no vía W3).

### Fase 2 — A3: Eliminación de placeholders

**Archivos:**
- `generation/estado_generator.py`:
  - Eliminar cualquier string "(A definir por el Director)".
  - Eliminar "Director (email no disponible)" / "Director Director".
  - Eliminar "sin declaración de objetivo".
  - G0.A: referenciar `03_objetivo_proyecto.md` en vez de repetir el objetivo.
  - G0.B: sólo el resumen del tema activo, no todos los bloques.
  - D4/A3/A4: si regex no atrapa, dejar marcador `pendiente_enriquecer_w3` (ya hecho en v7.2, verificar).
- `pipeline_archivos.py`:
  - Datos del Director por código (nombre, email desde config/metadatos, no placeholder).
  - Líneas con "(A definir por el Director)" → eliminar.

### Fase 3 — A5: Auditoría inicial comunica al usuario

**Archivos:**
- `process/orchestrator.py`:
  - El `except` de P4 (líneas 188-189) no sólo loguea warning.
  - Comunica al usuario que la auditoría falló (motivo, error).
  - Devuelve `OrchestratorResult` con `success=False`, `reason="auditoria_inicial_fallo"`, y el error.
  - El daemon maneja este resultado: comunica al usuario, espera decisión (continuar/abortar).
- `mini-services-externos/pipeline-daemon/index.py`:
  - Manejar `reason="auditoria_inicial_fallo"`: comunicar al usuario vía respuesta del endpoint.
  - Endpoint de decisión: `/continuar-tras-fallo-auditoria` (o integrar en flujo existente).

### Fase 4 — A2: Grafo de pipeline por subproceso

**Archivos:**
- Cada subproceso documenta su grafo secuencial (en docstring o archivo separado).
- `pipeline_w3.py`: documentar los 9 pasos del W3 explícitamente (1-8 generación, 9 crítico).
- No es un refactor masivo — es documentación y clarificación de los grafos existentes.

### Fase 5 — A1: Entrega inline + obligación conductual

**Archivos:**
- `mini-services-externos/pipeline-daemon/index.py`:
  - Cuando un subprocess necesita al agente (actuador/crítico/D7), el daemon entrega el bundle inline en la respuesta.
  - El subprocess pausa hasta que el agente responde.
- `pipeline_w3.py`:
  - Cuando W3 necesita un actuador, entrega el bundle inline.
  - Cuando W3 necesita crítico, entrega el bundle inline.
- Documentación de la obligación conductual: en `worklog.md` y en el contexto de recuperación del agente.

### Fase 6 — Verificación y empaquetado

- Grep de verificación (criterios 1-10 del Gauntlet v7.3).
- `update_czai.ps1`: `VersionEntrega="7.3"`.
- Sentencias de prueba con `contexto_zai.` prefix.
- `git add && git commit -m "v7.3: D7 terminación + placeholders + auditoría comunicada + conductual"`.
- Generar zip sin `.git`.
- `MANIFIESTO_ENTREGA.txt` con SHA256 desde zip bytes.

---

## Orden de implementación

1. **Fase 1** (A4 D7) — primero, es el cambio más estructural.
2. **Fase 2** (A3 placeholders) — segundo, afecta calidad de salida.
3. **Fase 3** (A5 auditoría) — tercero, afecta el flujo del orchestrator.
4. **Fase 4** (A2 grafos) — cuarto, documentación/clarificación.
5. **Fase 5** (A1 inline + conductual) — quinto, mecanismo del daemon.
6. **Fase 6** (verificación + empaquetado) — cierre.
