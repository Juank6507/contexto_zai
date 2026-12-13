# Spec contexto_zai v7.7.1

**Fecha:** 2026-12-13
**Origen:** conciliación v7.7.1 con el Director (sesión 25, chat 6a00fcb8)
**Baseline:** v7.7 (commit 80e27fe)
**Alcance:** 12 tickets quirúrgicos sobre el código de v7.7 para cerrar los bugs detectados en las sesiones 24-25.

## Contexto

La v7.7 se subió al repo (commit 80e27fe) pero al lanzar el daemon se detectaron 4 categorías de bugs:

1. El Caso 4 es código muerto (`if True:` hardcodeado en `orchestrator.py:242`).
2. `cobertura_bloques` se emite aunque la fuente sea la misma (Ruta B ignora el guard por `source_sha256`).
3. Existen dos métodos que generan el 03, uno con G0.B vacía y otro con fix; el Paso 5 usa el defectuoso.
4. El Paso 5 no tiene guard condicional cableado; el Paso 9 regenera 01/02 sin necesidad; el estado final dice `completed` aunque `success=False`.

La v7.7.1 cierra estos 4 bugs con 12 tickets quirúrgicos. Cada ticket genera un Gauntlet individual.

## Pipeline de referencia (0+8+1)

El pipeline canónico es **0+8+1** (Paso 0 previos + 8 pasos del pipeline + Paso 9 actualización de índices). Los logs deben referir esta estructura. Prohibido referencia al pipeline viejo de 19 pasos.

- **Paso 0** — previos (cargar JWT, leer metadata, activar orchestrator)
- **Paso 1** — auditoría inicial (AuditorWorkspace)
- **Paso 2** — generar bloques (solo si hay intercambios nuevos)
- **Paso 3** — enriquecimiento W3 #1 (resuelve pending_tasks vía endpoints de módulos)
- **Paso 4** — subproceso de archivos (genera 00/01/02/03 vía endpoints con Crítico)
- **Paso 5** — segunda auditoría (P16)
- **Paso 6** — W3 #2 (resuelve pending_tasks restantes)
- **Paso 7** — D7 (bucle de déficit, MAX_ITER=5)
- **Paso 8** — actualización de índices (solo si D7 hizo cambios)
- **Paso 9** — finalización (escribir _daemon_status.json consistente)

> **Nota de mapeo:** los pasos actuales del código (P1, P2, P4, P10, P11, P14, P15, P16, P17) se mapean a esta nueva numeración 0+8+1. Los logs futuros usan la nueva numeración.

## Tickets

### T1 — Gauntlet de logs 0+8+1
**Problema:** los logs del proceso aún referencian el pipeline viejo de 19 pasos (P1, P2, P4, P10, P11, P14, P15, P16, P17). El pipeline canónico es 0+8+1.
**Cambio:** renombrar las marcas de log a la numeración 0+8+1. Gauntlet que verifica que ningún log menciona "P1", "P2", "P4", "P10", "P11", "P14", "P15", "P16", "P17" como pasos del pipeline.
**Archivos:** `pipeline.py`, `pipeline_archivos.py`, `pipeline_auditoria.py`, `pipeline_w3.py`, `pipeline_d7.py`, `process/orchestrator.py`, `process/incremental_cycle.py`, `process/recovery_cycle.py`.
**Gauntlet:** `test_gauntlet_v771_t1_logs_081.py` — assert que ningún `pipeline_pasos.info(...)` en el código usa la numeración vieja.

### T2 — Caso 4 vivo, no hardcode
**Problema:** `orchestrator.py:242` tiene `if True:` hardcodeado que mata el Caso 4.
**Cambio:** reemplazar `if True:` por la comparación real por `source_sha256` entre el workspace actual (`_metadata.json`) y la fuente entrante (`source_sha256_actual`). Si difieren → Caso 4 (devuelve 4 opciones al Director). Si coinciden → Caso 2/3 (IncrementalCycle). Prohibido hardcode.
**Archivos:** `process/orchestrator.py:242-304`.
**Gauntlet:** `test_gauntlet_v771_t2_caso4_vivo.py` — assert que no existe `if True:` en `orchestrator.py` y que el Caso 4 se dispara cuando los hashes difieren.

### T3 — daemon pasa chat_id real
**Problema:** el daemon camino 1 pasa `chat_id=str(WORKSPACE_DIR.name)` (nombre del directorio), no el chat_id real.
**Cambio:** el daemon lee `_metadata.json` del workspace y pasa `chat_id` de ahí. Si no hay metadata, pasa el chat_id del IM si está disponible; si no, string vacío (que dispara Caso 1, no Caso 2/3 falso).
**Archivos:** `mini-services/pipeline-daemon/index.py:799-809`.
**Gauntlet:** `test_gauntlet_v771_t3_daemon_chat_id_real.py` — assert que el daemon no pasa `WORKSPACE_DIR.name` como chat_id.

### T4 — cobertura_bloques respeta source_sha256
**Problema:** la Ruta B en `pipeline_auditoria.py` (`_comparar_bloque_01_con_fuente`, línea 799) ignora el guard `_skip_cobertura` y dispara por comparación de timestamps sola.
**Cambio:** `_comparar_bloque_01_con_fuente` verifica primero el guard `source_sha256 == source_sha256_actual`. Si coinciden (misma fuente), NO dispara. Solo dispara si los hashes difieren Y hay intercambios nuevos.
**Archivos:** `pipeline_auditoria.py:799-898`.
**Gauntlet:** `test_gauntlet_v771_t4_cobertura_respeta_sha.py` — assert que con `source_sha256 == source_sha256_actual`, no se emite `cobertura_bloques`.

### T5 — cobertura_bloques en TIPO_A_MODULO
**Problema:** `cobertura_bloques` no está en `TIPO_A_MODULO` (`pipeline_d7.py:45-63`). El D7 lo descarta con warning.
**Cambio:** añadir `"cobertura_bloques": "RecoveryCycle"` a `TIPO_A_MODULO`. El RecoveryCycle regenera los bloques desde `from_timestamp` para cubrir los intercambios nuevos.
**Archivos:** `pipeline_d7.py:45-63`, `process/recovery_cycle.py` (añadir entry point para regeneración parcial).
**Gauntlet:** `test_gauntlet_v771_t5_cobertura_en_tipo_a_modulo.py` — assert que `cobertura_bloques` está en `TIPO_A_MODULO` y el D7 lo despacha.

### T6 — un solo endpoint por archivo
**Problema:** existen dos métodos que generan el 03 (`_generar_03` y `_generar_archivos_recuperacion`). El Paso 5 usa el defectuoso.
**Cambio:** eliminar la dualidad. Un solo endpoint por archivo: `/generar-estado`, `/generar-indice`, `/generar-decisiones`, `/generar-objetivo`. El método `_generar_archivos_recuperacion` se elimina (o se convierte en mero dispatchador que invoca los 4 endpoints). El Paso 5 no genera archivos directamente; si necesita generarlos, invoca los endpoints.
**Archivos:** `pipeline_archivos.py`, `mini-services/pipeline-daemon/index.py`, `pipeline_w3.py` (mapping `TIPO_A_ENDPOINT_MODULO`).
**Gauntlet:** `test_gauntlet_v771_t6_un_solo_endpoint_por_archivo.py` — assert que no existe `_generar_archivos_recuperacion` como escritor directo; solo endpoints individuales.

### T7 — G0.B generada por LLM, nunca placeholder
**Problema:** el endpoint `/generar-objetivo` escribe G0.B vacía (`"\n\n"` hardcodeado). Placeholder encubierto.
**Cambio:** el endpoint `/generar-objetivo` construye la plantilla con G0.A y G0.C por código, pero G0.B la genera el LLM vía la cascada (`procesar_tarea_generacion` con `tipo_validador="objetivo"`). Prohibido escribir el archivo con G0.B vacía. Si el LLM falla, no se escribe el archivo y la pending_task queda sin resolver.
**Archivos:** `pipeline_archivos.py` (método `_generar_objetivo` nuevo), `generation/estado_generator.py` (ya tiene la lógica de SINTESIS_CONTEXTO, reutilizar).
**Gauntlet:** `test_gauntlet_v771_t7_g0b_por_llm.py` — assert que el 03 generado tiene G0.B con contenido real (no vacío).

### T8 — bucle Crítico→endpoint→rechazo→log
**Problema:** no existe el bucle. El endpoint genera, devuelve success, el W3 marca resuelto. Sin Crítico, sin rechazo, sin log de feedback.
**Cambio:** implementar el flujo completo:
1. El W3 invoca el endpoint.
2. El endpoint genera la tarea (contenido del archivo).
3. El Crítico (invocando la cascada) revisa lo generado.
4. Si no sirve, devuelve rechazo con feedback.
5. El endpoint recibe el rechazo, modifica el prompt con el feedback, regenera.
6. Bucle hasta aprobar o agotar intentos (MAX_ITER=3).
7. Todo el ciclo (generación, rechazo, feedback, regeneración, aprobación) queda en el log con marcas `v7.7.1 T8`.
**Archivos:** `pipeline_w3.py` (clase `CicloCriticoEndpoint` nueva), `pipeline_archivos.py` (endpoints usan el bucle).
**Gauntlet:** `test_gauntlet_v771_t8_bucle_critico.py` — assert que el bucle existe, el Crítico puede rechazar, y el log registra el feedback.

### T9 — fin del falso éxito por ya_existe
**Problema:** el endpoint retorna `success=True` con `motivo="ya_existe"` sin verificar contenido.
**Cambio:** si el archivo existe, el endpoint verifica contenido (secciones no vacías). Si está incompleto, lo regenera. Solo retorna `success=True` si el contenido pasa el Crítico.
**Archivos:** `pipeline_archivos.py` (métodos `_generar_estado`, `_generar_indice`, `_generar_decisiones`, `_generar_objetivo`).
**Gauntlet:** `test_gauntlet_v771_t9_fin_falso_exito.py` — assert que con un 03 existente pero G0.B vacía, el endpoint regenera.

### T10 — Paso 5 con guard condicional cableado
**Problema:** el Paso 5 (`pipeline.py:379`) no usa el guard `_hay_intercambios_nuevos`. El guard existe pero está huérfano.
**Cambio:** el Paso 5 invoca `_generar_archivos_recuperacion_condicional` (que usa `_es_cronologico` + `_hay_intercambios_nuevos`). Si no hay intercambios nuevos, el Paso 5 se salta (log: `[Paso 4] Subproceso de archivos saltado (sin intercambios nuevos)`).
**Archivos:** `pipeline.py:379-390`.
**Gauntlet:** `test_gauntlet_v771_t10_paso5_guard_cableado.py` — assert que el Paso 5 invoca el guard y se salta cuando no hay intercambios nuevos.

### T11 — Paso 9 condicional
**Problema:** el Paso 9 regenera 01 y 02 siempre, aunque el D7 no haya hecho cambios.
**Cambio:** el Paso 9 solo regenera 01 y 02 si el D7 generó nuevos RESUMENES o nuevas decisiones. Si el D7 no hizo nada (0 bloques incompletos, 0 pending_tasks resueltas), el Paso 9 se salta (log: `[Paso 8] Actualización de índices saltada (D7 sin cambios)`).
**Archivos:** `pipeline.py` (Paso 9, actual).
**Gauntlet:** `test_gauntlet_v771_t11_paso9_condicional.py` — assert que con D7 sin cambios, el Paso 9 no regenera 01/02.

### T12 — consistencia del estado final
**Problema:** el escritor del `_daemon_status.json` (`pipeline.py:638`) solo mira `len(result.pending_tasks)`. Si `result.success=False` pero `pending_tasks=[]`, escribe `status="completed"`.
**Cambio:** el escritor mira `result.success` además de `len(result.pending_tasks)`. Estados posibles:
- `result.success=True` + `pending_tasks=[]` → `status="completed"`
- `result.success=True` + `pending_tasks>0` → `status="completed_with_deficit"`
- `result.success=False` → `status="failed"` (sin importar pending_tasks)
**Archivos:** `pipeline.py:638-653`.
**Gauntlet:** `test_gauntlet_v771_t12_estado_consistente.py` — assert que con `success=False`, el estado es `failed`.

## Criterios de aceptación

1. Los 12 tickets están implementados.
2. Los 12 Gauntlets pasan.
3. El log del pipeline usa la numeración 0+8+1.
4. El Caso 4 se dispara cuando los hashes difieren.
5. `cobertura_bloques` no se emite si la fuente es la misma.
6. El 03 generado tiene G0.B con contenido real.
7. El Crítico puede rechazar y el endpoint regenera con feedback.
8. El Paso 5 se salta si no hay intercambios nuevos.
9. El Paso 9 se salta si el D7 no hizo cambios.
10. El `_daemon_status.json` es consistente con `result.success`.

## Factor 6 — grafos protegidos

No se tocan:
- `_ciclo_w3` (método principal del W3 para bloques)
- `PROMPT_FUSIONADO_W1W2W3`
- `procesar_tarea` (cascada N1→N2→N3 para bloques)
- `/elegir-opcion-contexto` (endpoint del Director)
- `platforms/` (capa de plataforma)
- `RotatingFileHandler` (logs)

## Entrega

- `.zip` con todos los archivos modificados + spec + plan + 12 Gauntlets + sentencia PowerShell.
- La sentencia PowerShell actualiza el repo `Juank6507/contexto_zai` en GitHub.
- Solo se entrega si los 12 Gauntlets pasan.
