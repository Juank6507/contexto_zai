# Plan contexto_zai v7.7.1

**Fecha:** 2026-12-13
**Spec de referencia:** `spec_recuperacion_contexto_v7.7.1.md`
**Baseline:** v7.7 (commit 80e27fe)
**Estrategia:** 12 tickets quirúrgicos, cada uno con su Gauntlet individual. Implementación en orden de dependencia.

## Orden de implementación

### Fase 1 — Pipeline 0+8+1 y Caso 4 (T1, T2, T3)

**T1 — Logs 0+8+1:**
1. Mapear los pasos viejos a los nuevos:
   - P1 → Paso 0 (previos: JWT)
   - P2 → Paso 0 (previos: orchestrator)
   - P4 → Paso 1 (auditoría inicial)
   - P10 → sub-paso de Paso 0 (leer metadata)
   - P11 → Paso 2 (extraer mensajes nuevos)
   - P14 → sub-paso de Paso 2 (enriquecimiento)
   - P15 → sub-paso de Paso 5 (sincronizar registro)
   - P16 → Paso 5 (segunda auditoría)
   - P17 → Paso 7 (D7)
2. Reemplazar todas las marcas `pipeline_pasos.info("P1 ...")` por `pipeline_pasos.info("[Paso 0] ...")` etc.
3. Gauntlet: `test_gauntlet_v771_t1_logs_081.py` — grep que no queden marcas viejas.

**T2 — Caso 4 vivo:**
1. En `orchestrator.py:242`, reemplazar `if True:` por:
   ```python
   meta = self._metadata_mgr.read()
   sha_previo = getattr(meta, "source_sha256", "") or ""
   sha_actual = getattr(meta, "source_sha256_actual", "") or ""
   if sha_previo and sha_actual and sha_previo == sha_actual:
       # Caso 2/3: misma fuente → IncrementalCycle
   else:
       # Caso 4: fuente distinta → devolver 4 opciones
   ```
2. Gauntlet: `test_gauntlet_v771_t2_caso4_vivo.py`.

**T3 — daemon chat_id real:**
1. En `mini-services/pipeline-daemon/index.py:799-809`, leer `_metadata.json` del workspace y usar `chat_id` de ahí.
2. Si no hay metadata, pasar string vacío (dispara Caso 1).
3. Gauntlet: `test_gauntlet_v771_t3_daemon_chat_id_real.py`.

### Fase 2 — cobertura_bloques (T4, T5)

**T4 — cobertura_bloques respeta source_sha256:**
1. En `pipeline_auditoria.py:799-898` (`_comparar_bloque_01_con_fuente`), añadir el guard al inicio:
   ```python
   meta = json.loads(meta_path.read_text())
   sha_previo = meta.get("source_sha256", "") or ""
   sha_actual = meta.get("source_sha256_actual", "") or ""
   if sha_previo and sha_actual and sha_previo == sha_actual:
       return []  # misma fuente, no disparar
   ```
2. Gauntlet: `test_gauntlet_v771_t4_cobertura_respeta_sha.py`.

**T5 — cobertura_bloques en TIPO_A_MODULO:**
1. En `pipeline_d7.py:45-63`, añadir:
   ```python
   "cobertura_bloques": "RecoveryCycle",  # regenerar bloques desde from_timestamp
   ```
2. En `process/recovery_cycle.py`, añadir entry point `regenerar_desde_timestamp(workspace_dir, from_timestamp)`.
3. En `pipeline_d7.py:despachar_por_tipo`, añadir el caso `cobertura_bloques` que invoca `RecoveryCycle.regenerar_desde_timestamp`.
4. Gauntlet: `test_gauntlet_v771_t5_cobertura_en_tipo_a_modulo.py`.

### Fase 3 — Archivos de recuperación (T6, T7, T8, T9)

**T6 — un solo endpoint por archivo:**
1. En `pipeline_archivos.py`, eliminar `_generar_archivos_recuperacion` como escritor directo. Convertirlo en dispatchador que invoca los 4 endpoints HTTP (o los 4 métodos individuales).
2. Los 4 métodos individuales quedan como únicos escritores:
   - `_generar_estado` → escribe `00_estado_actual.md`
   - `_generar_indice` → escribe `01_indice_recuperacion.md`
   - `_generar_decisiones` → escribe `02_decisiones_clave.md`
   - `_generar_objetivo` → escribe `03_objetivo_proyecto.md`
3. En `mini-services/pipeline-daemon/index.py`, los endpoints `/generar-00`, `/generar-01`, `/generar-02`, `/generar-03` se renombran a `/generar-estado`, `/generar-indice`, `/generar-decisiones`, `/generar-objetivo` (mantener los viejos como alias por compatibilidad).
4. En `pipeline_w3.py`, actualizar `TIPO_A_ENDPOINT_MODULO`:
   ```python
   "archivo_recuperacion_00": "/generar-estado",
   "archivo_recuperacion_01": "/generar-indice",
   "archivo_recuperacion_02": "/generar-decisiones",
   "archivo_recuperacion_03": "/generar-objetivo",
   ```
5. Gauntlet: `test_gauntlet_v771_t6_un_solo_endpoint_por_archivo.py`.

**T7 — G0.B por LLM:**
1. En `pipeline_archivos.py`, método `_generar_objetivo`:
   - Construir plantilla con G0.A y G0.C por código.
   - G0.B la genera el LLM vía `procesar_tarea_generacion` con `tipo_validador="objetivo"`.
   - Si el LLM falla, no escribir el archivo. Retornar `success=False`.
2. El prompt para G0.B: "Genera el norte del proyecto (objetivo estratégico) en 2-3 párrafos, basándote en los resúmenes de los bloques del workspace."
3. Gauntlet: `test_gauntlet_v771_t7_g0b_por_llm.py`.

**T8 — bucle Crítico→endpoint→rechazo→log:**
1. En `pipeline_w3.py`, añadir clase `CicloCriticoEndpoint`:
   ```python
   class CicloCriticoEndpoint:
       MAX_ITER = 3
       
       @staticmethod
       def ejecutar(endpoint_path, payload, workspace_dir, tipo_validador):
           for intento in range(1, MAX_ITER + 1):
               # 1. Invocar endpoint (genera)
               resp = _invoke_module_endpoint(endpoint_path, payload)
               if not resp.get("success"):
                   return resp
               # 2. Crítico valida
               contenido = leer_archivo_generado(resp)
               ok, feedback = Critico.validar(contenido, tipo_validador)
               logger.info("v7.7.1 T8: intento %d/%d — Crítico %s", intento, MAX_ITER, "OK" if ok else f"RECHAZO ({feedback[:80]})")
               if ok:
                   return {"success": True, "intentos": intento}
               # 3. Modificar prompt con feedback y reintentar
               payload["feedback_critico"] = feedback
               payload["intento"] = intento
           return {"success": False, "error": "Crítico rechazó tras 3 intentos", "intentos": MAX_ITER}
   ```
2. El Crítico valida:
   - Para `objetivo`: G0.B no vacía, mínimo 200 chars, sin placeholder.
   - Para `estado`: G0.B tiene resúmenes de los bloques.
   - Para `indice`: tiene entradas por bloque.
   - Para `decisiones`: tiene decisiones del LLM.
3. Los endpoints reciben `feedback_critico` en el payload y lo interpolan en el prompt.
4. Gauntlet: `test_gauntlet_v771_t8_bucle_critico.py`.

**T9 — fin falso éxito ya_existe:**
1. En los métodos `_generar_estado`, `_generar_indice`, `_generar_decisiones`, `_generar_objetivo`:
   - Si el archivo existe, verificar contenido (secciones no vacías).
   - Si está incompleto, regenerar.
   - Solo retornar `success=True` si el contenido pasa el Crítico.
2. Gauntlet: `test_gauntlet_v771_t9_fin_falso_exito.py`.

### Fase 4 — Guards y consistencia (T10, T11, T12)

**T10 — Paso 5 con guard cableado:**
1. En `pipeline.py:379-390`, reemplazar la invocación directa por:
   ```python
   fuente = _leer_fuente(workspace_dir)  # lee exchanges del workspace
   if _es_cronologico(fuente) and _hay_intercambios_nuevos(fuente, workspace_dir):
       SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=workspace_dir)
       SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=workspace_dir)
       # Invocar endpoints individuales (no _generar_archivos_recuperacion)
       for endpoint in ["/generar-estado", "/generar-indice", "/generar-decisiones", "/generar-objetivo"]:
           _invoke_module_endpoint(endpoint, {"workspace_dir": str(workspace_dir)})
       pipeline_pasos.info("[Paso 4] Subproceso de archivos completado timestamp=%.3f", time.time())
   else:
       pipeline_pasos.info("[Paso 4] Subproceso de archivos saltado (sin intercambios nuevos)")
   ```
2. Gauntlet: `test_gauntlet_v771_t10_paso5_guard_cableado.py`.

**T11 — Paso 9 condicional:**
1. En `pipeline.py` (Paso 9 actual), añadir guard:
   ```python
   d7_hizo_cambios = _d7_genero_cambios(result)
   if d7_hizo_cambios:
       SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=workspace_dir)
       SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=workspace_dir)
       pipeline_pasos.info("[Paso 8] Actualización de índices completada timestamp=%.3f", time.time())
   else:
       pipeline_pasos.info("[Paso 8] Actualización de índices saltada (D7 sin cambios)")
   ```
2. `_d7_genero_cambios` retorna True si el D7 resolvió alguna pending_task o generó nuevos RESUMENES.
3. Gauntlet: `test_gauntlet_v771_t11_paso9_condicional.py`.

**T12 — consistencia estado final:**
1. En `pipeline.py:638-653`, reemplazar:
   ```python
   if not result.success:
       status_final = "failed"
   elif pending_count > 0:
       status_final = "completed_with_deficit"
   else:
       status_final = "completed"
   ```
2. Gauntlet: `test_gauntlet_v771_t12_estado_consistente.py`.

## Gauntlets

12 Gauntlets individuales, uno por ticket. Cada Gauntlet:
- Archivo: `tests/test_gauntlet_v771_t{N}_{slug}.py`
- Función `main()` que ejecuta el test y retorna 0 si pasa, 1 si falla.
- Sin dependencias externas (solo stdlib + código del proyecto).
- Se ejecuta con `python3 tests/test_gauntlet_v771_t{N}_{slug}.py`.

## Empaquetado

1. Crear `MANIFIESTO_ENTREGA_v7.7.1.txt` con SHA256 de cada archivo modificado.
2. Crear `update_czai_v771.ps1` (sentencia PowerShell) que:
   - Descarga el .zip a la carpeta Descargas.
   - Verifica integridad contra el manifiesto (umbral cero).
   - Borra la carpeta local `contexto_zai` y la reemplaza.
   - Hace commit + push al repo `Juank6507/contexto_zai` en GitHub.
   - Genera un informe DIFF en Descargas.
3. Empaquetar todo en `contexto_zai_v7.7.1.zip`.
4. Colocar en `/home/z/my-project/download/`.

## Criterios de cierre

- Los 12 Gauntlets pasan.
- El .zip está en `/home/z/my-project/download/`.
- La sentencia PowerShell está lista para que el Director la ejecute.
