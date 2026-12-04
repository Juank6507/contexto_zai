# Spec v7.3 — D7 como terminación + eliminación de placeholders + auditoría inicial comunicada + obligación conductual del agente

**Versión:** 7.3
**Fecha:** 2026-12-04
**Estado:** Especificación emitida tras fase C (Conciliación) cerrada.
**Previa:** v7.2 (commit `a4a66bc`).
**Conciliación base:** `/home/z/my-project/download/informe_conciliacion_v7.3_al_agente_CZAI.md` (A1-A5 + C1/C2).

---

## 1. Propósito

Cerrar **5 acuerdos** (A1-A5) conciliados sobre la base v7.2. Los acuerdos corrigen problemas sistémicos detectados en la observación del daemon con workspace existente y en la revisión de calidad de los archivos de recuperación.

Los 5 acuerdos se agrupan en tres ejes:

- **Eje 1 — Integración agente-daemon (A1):** el agente se invoca en tres formas y momentos distintos (actuador, crítico, D7). La garantía de que el agente procese lo que el daemon le pide es estructural dentro del daemon (entrega inline + pausa), no post-proceso. El agente actúa silenciosamente sin permiso del Director usando Opción C (híbrida).
- **Eje 2 — Pipeline y modularización (A2, A4):** cada subproceso tiene su propio grafo de pipeline. El D7 es la terminación del proceso: entrega el déficit al agente, no re-lanza W3, garantiza pending=0 o informe de incompletitud.
- **Eje 3 — Calidad y auditoría (A3, A5):** eliminación de placeholders (norte por W3, datos del Director por código, sin duplicación 00/03, G0.B sólo tema activo). La auditoría inicial comunica su fallo al usuario y deja que el usuario decida continuar o abortar.

---

## 2. Criterios verificables

### A1 — Integración agente-daemon

#### Criterio A1.1 — Tres invocaciones del agente
- **A1.1a (Actuador):** cuando W3 necesita un actuador para enriquecimiento de bloques o generación de los 4 archivos, el agente lanza el subagente N3. El daemon entrega el bundle inline (especificación + bloque/archivo + criterios). W3 no continúa hasta que el agente responde.
- **A1.1b (Crítico):** cuando el actuador produce output, W3 invoca al agente como crítico. El agente revisa según el Gauntlet de la tarea. Si aprueba → W3 continúa. Si rechaza → el agente termina su tarea de crítico, pasa rechazo a W3, W3 regenera y vuelve a invocar al agente. Cada iteración es una invocación separada.
- **A1.1c (D7):** al terminar el pipeline con pending_task>0, el agente toma las pending tasks una por una, las ejecuta él mismo. D7 no marca DONE hasta que el agente procesa todas.

#### Criterio A1.1.1 — Bundle entregado vía proceso
- El daemon entrega el bundle completo inline: `task_id`, `tipo`, `motivación`, `datos_entrada`, `documentacion`.
- El agente no consulta `/pending-tasks` por separado — la tarea le llega en la respuesta del daemon.

#### Criterio A1.1.3 — Obligación conductual del agente (C2)
- El agente actúa sin permiso expreso del Director.
- De forma silenciosa (sin anunciar ni pedir autorización).
- Usando Opción C: bajo riesgo → subagentes (concurrencia); alto riesgo → agente mismo (daemon espera); D7 → agente mismo.

#### Criterio A1.2 — Barreras eficientes
- No se reintenta contra proxy caído. Se tienen opciones inmediatamente después de que el servicio se restaure.

### A2 — Modularización

#### Criterio A2.1 — Grafo de pipeline por subproceso
- Cada subproceso (ampliar-contexto, generar-archivos, W3, D7, auditoría) define su propio grafo de pipeline secuencial.
- Los grafos no comparten lógica.

#### Criterio A2.2 — W3 con 9 pasos
- Pasos 1-8: generación/enriquecimiento vía N3 (cascada con LLM).
- Paso 9: Crítico (agente si comunicación fluye, si no N3 interno).
- El paso 9 NO pertenece al D7.

### A3 — Eliminación de placeholders

#### Criterio A3.1 — Norte generado una vez por W3
- El objetivo del proyecto se genera una vez por W3 leyendo los resúmenes de bloques.
- No se regenera en cada ciclo. No se rellena con placeholder.
- **Verificar:** `03_objetivo_proyecto.md` no contiene "(A definir por el Director)", "Objetivo derivado automáticamente", "Proyecto sobre:".

#### Criterio A3.2 — Datos del Director por código
- Los datos del Director (nombre, email) se rellenan por código, no por W3 ni por placeholders.
- **Verificar:** no aparece "Director (email no disponible)" ni "Director Director" en ningún archivo de recuperación.

#### Criterio A3.3 — Sin duplicación 00/03
- `00_estado_actual.md` y `03_objetivo_proyecto.md` no duplican contenido.
- `G0.A` referencia a `03_objetivo` en lugar de repetirlo.
- **Verificar:** G0.A dice "ver 03_objetivo_proyecto.md" o similar, no repite el objetivo.

#### Criterio A3.4 — G0.B sólo tema activo
- `G0.B` muestra sólo el resumen del tema activo, no todos los resúmenes de bloques.
- **Verificar:** G0.B contiene un único resumen (el tema activo), no una lista de todos los bloques.

### A4 — D7 como terminación

#### Criterio A4.1 — D7 no re-lanza W3
- El D7 no llama a `CicloW3._ciclo_w3`.
- `despachar_por_tipo` NO enruta a `_ciclo_w3`.
- **Verificar:** grep `_ciclo_w3` en `pipeline_d7.py` → 0 resultados.

#### Criterio A4.2 — D7 entrega déficit al agente
- Cuando pending_task>0 al final del pipeline, el D7 entrega las pending tasks al agente.
- El agente las toma una por una, ejecuta según tipo, salta las que no pueda.

#### Criterio A4.3 — D7 produce informe de incompletitud
- Al finalizar, el D7 produce un informe de incompletitud al Director.
- El informe lista las tareas que quedaron en pending_task con motivo.
- **Verificar:** existe un método `generar_informe_incompletitud` o similar en `pipeline_d7.py`.

#### Criterio A4.4 — D7 garantiza pending=0 o informe
- D7 no marca "done" mientras pending_task>0 sin informe de incompletitud.
- **Verificar:** el código verifica `len(pending_tasks)==0` antes de marcar done.

### A5 — Auditoría inicial con comunicación al usuario

#### Criterio A5.1 — P4 comunica fallo al usuario
- Cuando la auditoría inicial (P4) falla (entra el except), el pipeline NO continúa silenciosamente.
- Comunica al usuario que la auditoría falló (motivo, error).
- **Verificar:** el except de P4 en `orchestrator.py` no sólo loguea warning — comunica al usuario.

#### Criterio A5.2 — Usuario decide continuar/abortar
- El pipeline espera la decisión del usuario: continuar o abortar.
- Si continuar → prosigue sin pending tasks de la auditoría.
- Si abortar → el pipeline se detiene.
- **Verificar:** existe un mecanismo de decisión del usuario cuando P4 falla.

---

## 3. Lo que v7.3 NO cambia

- La cascada N1→N2→N3 y su invariante de acceso al LLM (restaurada en v7.2).
- El método `_ciclo_w3` del W3 (sus 9 pasos internos).
- Los prompts y validadores del W3/W3gen.
- El RotatingFileHandler y las marcas P1-P19 (v7.2 F8).
- Las 4 opciones del Caso 4 (v7.2 F7).
- El endpoint `/elegir-opcion-contexto`.

---

## 4. Verificación final (Gauntlet v7.3)

1. `grep -rn "_ciclo_w3" pipeline_d7.py` → 0 resultados (A4.1).
2. `grep -rn "informe_incompletitud\|informe.*incomplet" pipeline_d7.py` → ≥1 resultado (A4.3).
3. `grep -rn "(A definir\|email no disponible\|Director Director\|sin declaración\|Proyecto sobre:" generation/ pipeline_archivos.py` → 0 resultados en código activo (A3).
4. `grep -rn "auditar_calidad" pipeline_auditoria.py` → la función existe pero la auditoría de completitud no depende de ella para aprobar (calidad = W3).
5. El except de P4 en `orchestrator.py` comunica al usuario y espera decisión (A5).
6. `pipeline_d7.py` verifica `len(pending_tasks)==0` antes de done (A4.4).
7. `update_czai.ps1` tiene `VersionEntrega="7.3"` y `PYTHONPATH` configurado.
8. Sentencias de prueba con prefijo `contexto_zai.`.
9. Zip sin `.git`.
10. `MANIFIESTO_ENTREGA.txt` con SHA256 verificado.
