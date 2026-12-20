# Spec v7.9 — Cascada N0→N1→N2→N3 con Model Broker (N0), worker bun ejecutor mecánico, ciclo W3 orquestador con Crítico central vía cascada, pT v2.0 con módulo único de persistencia atómica, regla N3-terminal y corrección H3

**Versión:** 7.9
**Fecha:** 2026-12-20
**Estado:** Especificación emitida por el subagente Actuador del elemento E (protocolo DCEPI modo skill, `estrategia/agent-context/dcepi.md` §5 y §1.1; Task ID 1, ciclo v7.9). Documento SOLO de especificación: no modifica código ni ningún otro archivo. Pasa a valoración del Crítico subagente independiente (GH-17); su Gauntlet de elemento (NH27) evalúa esta entrega contra los 13 factores de la E y sus reglas.
**Previa:** v7.8 implementada y verificada estáticamente 10/10 (sesión 27, paquete `contexto_zai_v7.8.zip`); Gauntlet runtime v7.8 pendiente de validación del Director en Windows (I.3.b) por la limitación `no_automatizable` del sandbox.
**Conciliación base (fase C cerrada y congelada):** ficha `estrategia/guardrails/registros/registro_conciliacion_czai_v7.9.yaml`, congelada por el Director el 2026-12-19, firma SHA256 asentada y verificada en este sandbox antes de emitir esta spec:
`4738d378f3058e637755700dfba7b791b0fac4864e43fbb116e447ee2a037002`
(comando de verificación: `sha256sum estrategia/guardrails/registros/registro_conciliacion_czai_v7.9.yaml`, ejecutado desde la raíz `my-project/` el 2026-12-20; el motor guardrails la verifica al cargar con `--hash-ficha`, fail-closed). Cierre de la C validado por el Director: "Correcto ya puedes invocar la skills EPI…" (trace `1a290fd5d23e419d`, 2026-12-19).
**Fuente narrativa de la conciliación:** `my-project/Download/informe_conciliacion_post_v7.8.md` (§1-§12; su §10 es el baremo BC-01..BC-13 que esta spec cita íntegro, criterio a criterio, en §6) y `contexto_zai/worklog.md` sesiones 28-32.
**Fuente única del contrato N0 (Model Broker):** `my-project/Download/informe_requisitos_model_broker.md` — ningún agente re-define ese contrato.
**Worklog:** sesiones 28-32 (auditoría + conciliación); esta spec abre el registro de la fase E.
**Heurísticas aplicadas:** NH18 (parche quirúrgico), NH21 (sin hardcoding — valores configurables), NH22 (OOP cuando aplique), NH23 (solo lo pedido), NH25 (datos reales; mocks marcados como desarrollo), NH29 (portabilidad dual), NH2 (nada se entrega sin prueba: `scripts/verify_v79.py`).

---

## 1. Propósito y diagnóstico que motiva v7.9 (factores E.1-E.4)

### 1.1 Qué falla (E.1)

La auditoría de la sesión 28 (informe §1, todo con file:line) encontró que el ciclo W3 no es un único bucle sino 4 modos de invocación, y que el nivel N1 de la cascada viola el principio del Director ("la cascada es el acceso al LLM y todos sus niveles deben poder ejecutar cualquier tarea, sin especialización"):

1. **H1 — El worker bun (N1) está especializado en bloques, no es acceso LLM genérico.** Prompts de tarea hardcodeados (`PROMPT_RESUMEN`, `PROMPT_EXTRACT_ALL`, `SYSTEM_PROMPT_HEAVY/LIGHT`) y única entrada `_pending_blocks.json`; `procesar_tarea_generacion` documenta que los prompts libres "caen directo a N2" saltándose N1: las tareas de generación (00-03) jamás pasan por N1 y pierden su cola secuencial anti-429 y su cache. La infraestructura del worker SÍ es genérica (`LLMProvider` v7.0 F3, backoff, cache, health 8090) — la especialización está en prompts+entrada.
2. **H2 — Objeto truthy en el slot booleano de `_nivel3_subagentes`:** retorna dentro de la primera iteración del `for` y devuelve un `SubagentTask` (truthy) donde su docstring declara `False`; la pT de N3 se perdía en el flujo de bloques. Resolución conciliada: el comportamiento tiene lógica (re-ciclar la tarea del agente pierde contexto) → se formaliza como **regla N3-terminal** (§3.7).
3. **H3 — Contrato de retorno roto:** `procesar_tarea_generacion` documenta `(False, "")` pero retorna `(task, "")` con objeto truthy en el slot booleano; el único llamador hoy no explota porque además chequea contenido vacío; riesgo latente para cualquier llamador futuro con `if ok_cascada:`. El Director aprobó corregirlo ("lo arreglamos").
4. **H4 — pT no persistida:** en el camino de generación la `SubagentTask` tipo `generacion_texto` se construía pero nunca se persistía en `_pending_tasks.json`; además existen DOS implementaciones divergentes de escritura de pT (`_persistir_pending_task_en_disco`, `pipeline_cascada.py:170` y `_crear_pending_task`, `pipeline_w3.py:1546`), con reinicios por "JSON corrupto" que pierden tareas.
5. **Acoplamiento a plataforma:** la cadena de niveles y el transporte conocen la plataforma actual por nombre en la ruta de ejecución; el Director fija que el daemon sea agnóstico por plugins y que el Model Broker (MB) se enchufe como N0 sin acoplarse a él.
6. **El ciclo W3 no orquesta:** el despacho de pT (W3 #1/#2) resuelve el endpoint desde la tabla `TIPO_A_ENDPOINT_MODULO` en runtime, la completitud no tiene dueño y la validación usa críticos estáticos por módulo, sin rastro persistente del rechazo.

### 1.2 Por qué falla (E.2)

Porque la cascada creció por capas (v6.x → v7.0-7.8) sin que su N1 llegara a ser el acceso genérico que el principio del Director exige, porque la persistencia de pT quedó partida en dos implementaciones sin módulo único ni escritura atómica, y porque el ciclo W3 acumuló despacho por tabla estática y validadores por módulo en lugar de un único Crítico central con baremo del endpoint. La conciliación v7.9 (fichas C-01..C-13, §5) cierra cada causa con una decisión explícita del Director.

### 1.3 Dónde falla (E.3 — anclajes verificados en el código v7.8)

| Hallazgo | Dónde (file:line) |
|---|---|
| H1 — prompts libres saltan N1 (documentado) | `contexto_zai/pipeline_cascada.py:1029-1180` (docstring de `procesar_tarea_generacion`; detalle 1045-1048 y 1093-1095) |
| H1 — especialización del worker | `contexto_zai/mini-services/worker-cascade/index.ts:292` (`PROMPT_RESUMEN`), `:324` (`PROMPT_EXTRACT_ALL`), `:146` (`PENDING_BLOCKS_FILE` = `_pending_blocks.json`), `:151` (`PORT = 8090`) |
| H2 — objeto truthy en slot booleano | `contexto_zai/pipeline_cascada.py:1526-1645` (`_nivel3_subagentes`; bucle de tareas en 1585-1645) |
| H3 — contrato de retorno roto | `contexto_zai/pipeline_cascada.py:1029-1180` (retorno honesto `(False, "")` declarado, no cumplido) |
| H4 — pT no persistida + dos escritores divergentes | `contexto_zai/pipeline_cascada.py:170` (`_persistir_pending_task_en_disco`) y `contexto_zai/pipeline_w3.py:1546` (`_crear_pending_task`) |
| Ciclo W3 en 4 modos | `pipeline_w3.py:751-889` (`_ciclo_w3`, PROTEGIDO), `431-605` (`ejecutar_subagente_generacion`), `1978-2099` (W3 #1/#2 despacho + `TIPO_A_ENDPOINT_MODULO` en `:1978`), `2112-2261` (`CicloCriticoEndpoint` v7.7.1 T8, clase en `:2184`, crítico estático) |
| Config de la cascada y del worker | `contexto_zai/config.py:300-316` (`WORKER_BUN_DIR` en `:310`, dual heavy/light); factory por env var `worker-cascade/index.ts:128-141` (`LLMProvider` v7.0 F3) |
| Daemon | `contexto_zai/mini-services/pipeline-daemon/index.py:47` (`PORT = 8088`), `:37` y `:270` (`ThreadingHTTPServer` v7.8 T1), endpoints `/generar-estado|indice|decisiones|objetivo` (+aliases) |

### 1.4 Cómo reproducirlo (E.4)

Estado v7.8, ejecutable hoy desde la raíz `my-project/` (equivalencias Windows en §11):

1. `rg -n "PROMPT_RESUMEN|PROMPT_EXTRACT_ALL" contexto_zai/mini-services/worker-cascade/index.ts` → ≥1 hoy (292/324): especialización N1 presente.
2. `rg -n "_nivel0|resuelta_por" contexto_zai/pipeline_cascada.py` → 0 hoy: no existe N0 ni registro del nivel resolutor.
3. `rg -n "_persistir_pending_task_en_disco" contexto_zai/pipeline_cascada.py` → 1 definición en `:170`; `rg -n "def _crear_pending_task" contexto_zai/pipeline_w3.py` → 1 en `:1546`: dos escritores de pT divergentes.
4. `python3 -I contexto_zai/scripts/verify_v79.py` → hoy el script no existe (no hay baremo mecánico v7.9).
5. Lectura del docstring vs. el return de `procesar_tarea_generacion` (`pipeline_cascada.py:1029-1180`) → H3 evidente.

Tras la implementación v7.9, los mismos mandatos se invierten con umbral cero según el criterio (§6): ausencias → 0 hits; presencias → ≥ esperado; tests → PASS.

### 1.5 Mapa de los 13 factores de la E → secciones de esta spec

| Factor | Sección |
|---|---|
| E.1 qué falla · E.2 por qué · E.3 dónde · E.4 cómo reproducirlo | §1 |
| E.11 evidencia (parcial: estado del código y fuentes) | §1.3, §1.4, §2 |
| E.5 qué debe pasar después | §3, §4, §5 |
| E.6 qué no se toca (protección) | §8 |
| E.7 precondiciones · E.8 invariantes | §9 |
| E.9 impacto colateral · E.10 severidad | §10 |
| E.11 evidencia (completa) · E.12 antecedentes · E.13 alternativas descartadas | §12 |
| Reglas de la E: alcance por archivos, criterios umbral cero, cita de la ficha, barrido de retirados | §5 (cita C-XX), §6 (baremo + barrido), §7 (alcance) |
| Portabilidad dual NH29 y reglas de ubicación | §11 |

---

## 2. Estado de partida y construcción acumulada (elementos anteriores)

1. **v7.8 implementada y verificada 10/10** (sesiones 25-27): ThreadingHTTPServer en el daemon, Caso 4 terminal, P14 eliminado, 00/03 sin placeholders; paquete `contexto_zai_v7.8.zip` con manifiesto íntegro.
2. **Ficha de conciliación congelada** (`estrategia/guardrails/registros/registro_conciliacion_czai_v7.9.yaml`, SHA256 en cabecera): 13 ítems C-01..C-13 con criterios del catálogo CERRADO (presencia | ausencia | test_existente | inventario — nada se ejecuta como shell libre, fail-closed). Esta spec CITA esos ids (§5) y añade los criterios SIMULADOS del baremo BC (§6), que ejecuta mecánicamente `scripts/verify_v79.py`.
3. **Golden master de la intervención (snapshot de regresión, I.1.1):** `contexto_zai/scripts/_golden_master_v79/` — `MD5_BASELINE.txt` con 6 entradas MD5 (`pipeline_cascada.py`, `pipeline_w3.py`, `config.py`, `mini-services/worker-cascade/index.ts`, `mini-services/pipeline-daemon/index.py`, `mini-services/worker-cascade/cli.ts`) y espejos de 9 archivos operativos v7.8 (añade `models.py`, `pipeline.py`, `update_czai.ps1`). Los archivos no tocados deben conservar su MD5 de base; los tocados se diffan contra el espejo.
4. **Auditoría acumulada:** informe de conciliación §1 (4 modos del ciclo W3 con file:line) y §3 (worker estado actual) — ya absorbidos en §1.
5. **Reglas del Director vigentes (no re-abrir sin su orden, informe §9):** tres momentos de actualización de contexto (M1 manual / M2 autoverificación / M3 latido con canal `_latido.json`); formato de respuesta con frase de control; **regla de hierro 00-03** (SOLO LLM-generated, sin fallback determinista ni placeholders); **worklog append-only** (NH20); **factor 6 de protección**; cascada estricta (log secuencial de niveles sin saltos, sin reintentos dentro de la cascada — los reintentos viven en el bucle del W3, regla desde v6.17 D3); 4º nivel MB = N0 (no hay 5º nivel previsto); reglas de ubicación de las sesiones 31-32 (BC-13, §11).
6. **Motor guardrails (v1.8/v1.9):** ficha congelada verificada por SHA256 al cargar (`--hash-ficha`, fail-closed); GH-12 bloquea si esta E omite un criterio de la ficha; GH-13/GH-19 enforcementan asignación y grafo en P/I; GH-16 contraste final mecánico; GH-17 Crítico subagente independiente con evidencia de origen subagente.

---

## 3. Arquitectura v7.9 conciliada — qué debe pasar después (E.5)

### 3.1 Cascada N0→N1→N2→N3 con degeneración secuencial (C-01 / BC-01)

| Nivel | Qué es | Notas |
|---|---|---|
| **N0** | Endpoint del Model Broker (MB) — acceso directo a los modelos que MB exponga | Plugin externo; otro proyecto del Director; contrato en `my-project/Download/informe_requisitos_model_broker.md` (compatible OpenAI, `GET /health` sin cuota, errores interpretables 429/401/503, dual heavy/light, trazabilidad usage+request_id). Mientras no esté disponible (estado actual), la cascada degenera |
| N1 | Worker bun (puerto 8090) — ejecutor mecánico en cola | Ya NO genérico en resolución de tareas: prompt compuesto entra (`POST /generate`), texto sale, en cola (§3.4) |
| N2 | Proxy APA — llamada directa | Sin cambios funcionales (§3.5) |
| N3 | El agente CZAI ejecuta la tarea | **Terminal** — sin re-ciclo (§3.7) |

**Degeneración secuencial:** N0 no disponible (no responde, 503, 429 sostenido, timeout, contenido vacío) → N1 → N2 → N3, secuencial, **sin reintentos dentro de la cascada** (cascada estricta: log secuencial de niveles sin saltos). Los reintentos los hace el bucle del W3 con feedback. N0 se invoca SOLO tras health-check barato (`GET /health` sin cuota); sin health OK → degenera sin llamar. La pT resuelta registra `resuelta_por` del nivel que la resolvió: `N0_mb | N1_worker | N2_proxy | N3_agente`.

### 3.2 Agnosticismo de plataforma por plugins (C-02 / BC-02)

El daemon y la cascada NO conocen plataformas por nombre: la cadena de niveles N0..N3 se define como lista configurable de niveles con handler por nivel, construida desde la **configuración de plugins** (semillas existentes: `PlatformLLM` v7.0 F2 y factory por env var v7.0 F3 del worker). Añadir/quitar un plugin (p. ej. MB) no exige editar código de la cascada — sólo configuración. Regla: **0 nombres de plataforma en la ruta de ejecución fuera de la capa de plugins/config.**

### 3.3 Única puerta LLM (C-03 / BC-03)

Toda llamada LLM de cualquier pieza — endpoints de módulos, Crítico, worker — recorre la misma cadena N0→N1→N2→N3; 0 llamadas directas a proxy/modelos fuera de la cadena.

### 3.4 Worker bun = ejecutor mecánico N1 (C-04 / BC-04)

- Sin prompts de tarea: `PROMPT_RESUMEN`, `PROMPT_EXTRACT_ALL`, `SYSTEM_PROMPT_HEAVY/LIGHT` **migran fuera del worker** (a los endpoints de bloques, §3.6); tampoco cadenas muertas (grep → 0).
- Sin canal propio: deja de leer/escribir `_pending_blocks.json` y `_responses/` como canal propio (grep → 0).
- Interfaz de ejecutor: prompt ya compuesto entra — `POST /generate` en el health server 8090 — texto sale; sin composición ni validación en el worker.
- Infraestructura interna INTACTA (factor 6, §8): cola secuencial con delay 5s anti-429, backoff exponencial [2,4,8,16,32,64]s, cache de respuestas por hash, modelo dual, abstracción `LLMProvider` (factory por env var v7.0 F3), health server 8090, ping al proxy con reintentos 6×20s (mitigación de la carrera de credenciales al boot).
- Transporte configurable por plugin (MB si está, proxy APA si no).

### 3.5 Proxy APA (N2) sin cambios funcionales (C-06 / BC-06)

Diff del camino N2 (`_nivel2_proxy_zai` y afines, `pipeline_cascada.py:1357-1524`) respecto a v7.8 → sólo cableado (invocado tras N1 en la cadena); timeout, `ThreadPoolExecutor`, 429-polling (15s + 1 reintento) y flag de clase `_ultimo_error_proxy_429` intactos.

### 3.6 Ciclo W3 orquestador + completitud por endpoint (C-07 / BC-07) y Crítico central único (C-08 / BC-08)

El Director fijó: **el ciclo W3 es la forma en que se ejecuta una tarea y orquesta su ciclo de resolución completo.**

1. **Paso 1 — recibir la pT y revisar completitud.** Si la pT llega incompleta en una iteración, **la completa y cumplimenta el ENDPOINT** (cada endpoint tiene su catálogo y su baremo); el W3 NO inventa campos ni completa por su cuenta (grep → 0). La pT cumplimentada por el endpoint se persiste.
2. **Paso 2 — invocar el endpoint declarado en la pT.** El campo `endpoint` viaja en el JSON de cada tarea (obligatorio) y es la fuente de la invocación en runtime; la tabla `TIPO_A_ENDPOINT_MODULO` (`pipeline_w3.py:1978`) queda **relegada a catálogo de creación** para la auditoría (no despacho en runtime).
3. **Paso 3 — resolución, conciliación 3.1:** un **único Crítico LLM llamado vía cascada**, que valida el resultado según el **baremo que determina el endpoint** (`baremo_aplicado` viaja como dato en la pT, se persiste). Si pasa → pT `resuelta` (+ `resuelta_por` del nivel N0-N3 que la resolvió) y persistida. Si rechaza → la pT se actualiza con `porque_rechazada` (entregado por el Crítico) **junto al número de iteración** y persistida en el mismo ciclo; si `iteracion < max_iter`, re-invoca el endpoint con el feedback; si agota, `status=fallida` y persiste. Matiz híbrido conservado: los validadores estáticos baratos (longitud, secciones, prohibidos) siguen en el endpoint como **pre-filtro**; el Crítico central aplica el baremo completo. Continuidad: `CicloCriticoEndpoint` (`pipeline_w3.py:2112-2261`, v7.7.1 T8) evoluciona de crítico estático a crítico LLM vía cascada. **No existen críticos por endpoint.**
4. **Migración de las tareas del worker a endpoints (C-05 / BC-05):** nomenclatura final FIJADA por esta spec (aprobación en sede que la ficha reserva a la spec): **`/generar-resumen-bloque`** y **`/generar-extract-bloque`** en el daemon 8088, patrón `TIPO_A_ENDPOINT_MODULO`, cada uno con su catálogo, su baremo y su pre-filtro estático propio; POST con bloque real produce respuesta vía cascada (con MB ausente degenera como hoy); el resultado sigue siendo físicamente verificable (RESUMEN:/extract escrito donde el flujo lo espera — compatibilidad del canal de bloques).

### 3.7 Regla N3-terminal (C-09 / BC-09)

Si la cascada degenera hasta N3 y **el agente ejecuta la tarea**: el resultado del agente se persiste directamente en disco en el mismo acto de resolución y la pT se marca `resuelta` con `resuelta_por="N3_agente"` — **sin re-invocar endpoint ni pasar de nuevo por el Crítico** (0 iteraciones adicionales). El baremo viaja en la pT que el agente recibe en N3 (auto-validación por instrucción, sin segunda llamada LLM). El contrato honesto de retorno de la cascada se conserva (ningún objeto en el slot booleano). **Ningún agente debe re-introducir el re-ciclo de tareas N3.**

---

## 4. Esquema pT v2.0, orden de resolución y garantía H4 (C-10, C-11 / BC-10, BC-11)

### 4.1 Esquema v2.0 (evolución del bundle D9 v7.5 F3; mantener compat)

```json
{
  "version": "2.0",
  "updated_at": "...",
  "total": 1,
  "tasks": [
    {
      "task_id": "archivo_recuperacion_00_20261219T120000",
      "tipo": "archivo_recuperacion_00",
      "endpoint": "/generar-estado",
      "orden": 0,
      "status": "pendiente|en_progreso|rechazada|resuelta|fallida",
      "iteracion": 1,
      "max_iter": 5,
      "porque_rechazada": "",
      "feedback_historial": [{"iteracion": 1, "motivo": "..."}],
      "baremo_aplicado": {"min_len": 5000, "secciones": ["..."], "prohibidos": ["..."]},
      "prompt": "...",
      "datos_entrada": {},
      "contexto": {},
      "creada_por": "auditoria|critico|w3",
      "creada_en": "...",
      "resuelta_en": null,
      "resuelta_por": null
    }
  ]
}
```

**Campos nuevos obligatorios:** `endpoint`, `orden`, `status`, `iteracion`+`max_iter`, `porque_rechazada`, `feedback_historial`, `baremo_aplicado`, `creada_por/en`, `resuelta_en`, `resuelta_por`.

### 4.2 Completitud al nacer y validación en el módulo único

Toda pT nace con TODOS los campos obligatorios cuando la crea la auditoría o el Crítico. La validación vive en el **módulo único de persistencia** (`contexto_zai/pending_tasks.py`, nuevo): pT incompleta al nacer → error y NO se persiste. Si una pT llega incompleta a una iteración, la completa y cumplimenta el endpoint (su catálogo, su baremo) y la pT cumplimentada se persiste — el W3 no completifica por su cuenta.

### 4.3 Orden de resolución (confirmado por el Director)

- Orden ascendente según el campo `orden`, asignado por la auditoría según el orden canónico del pipeline: **0: `00_estado_actual.md` → 1: `01_indice_proyecto.md` → 2: `02_decisiones_clave.md` → 3: `03_objetivo_proyecto.md` → 10+: bloques**.
- FIFO por `creada_en` dentro del mismo orden.
- **Una pT rechazada tiene prioridad sobre tareas nuevas** (garantiza la terminación: el feedback no envejece). Resolución estrictamente secuencial en el bucle W3 (el paralelismo interno de N2 se mantiene como detalle de un nivel).
- Una pT rechazada con `iteracion < max_iter` re-entra ANTES que cualquier pT nueva, con `feedback_historial` incrementado y persistido. Agotada (`iteracion == max_iter`) → `status=fallida` persistida y no re-entra.

### 4.4 Garantía H4 — persistencia (5 garantías conciliadas)

1. **Módulo único de escritura de pT** para todo el ciclo de vida — nuevo archivo `contexto_zai/pending_tasks.py` que unifica `_persistir_pending_task_en_disco` (`pipeline_cascada.py:170`) y `_crear_pending_task` (`pipeline_w3.py:1546`), hoy dos implementaciones divergentes; grep de escrituras de `_pending_tasks.json` fuera de ese módulo → 0.
2. **Escritura atómica** (fichero temporal + `os.replace`) — elimina los "JSON corrupto, se reinicia" que hoy pierden tareas.
3. **Toda transición de estado se persiste inmediatamente** (`pendiente`→`en_progreso`→`rechazada`→`resuelta`/`fallida`).
4. **El disco es la única fuente de verdad**: cada pasada del W3 lee `_pending_tasks.json` fresco; nada de colas sólo-en-memoria. Reinicio del daemon con pT no resueltas en disco → se retoman desde el punto exacto (iteracion, porque_rechazada, feedback_historial idénticos al disco).
5. **Lock ligero de escritura** — el daemon es `ThreadingHTTPServer` desde v7.8 T1 (concurrencia real).
6. **Ubicación:** la persistencia vive en el sandbox del proyecto `contexto_zai`, **nunca en el disco del Director** (BC-11.6 / BC-13.2).

---

## 5. Las tareas v7.9 — cita de la ficha congelada C-01..C-13 (reglas de la E)

### 5.0 Fases de intervención de referencia

La spec declara el mapa de intervención (el plan P lo ordena y prioriza; GH-13/GH-19 enforcementan):

| Fase | Intervención | Archivo(s) |
|---|---|---|
| F1 | Módulo único de persistencia de pT: esquema v2.0, `CAMPOS_OBLIGATORIOS`, validación al nacer, escritura atómica tmp+`os.replace`, lock ligero, API encapsulada (NH22); absorción de los dos escritores | `contexto_zai/pending_tasks.py` (NUEVO); delegación desde `pipeline_cascada.py:170` y `pipeline_w3.py:1546` |
| F2 | Cascada N0→N1→N2→N3: `_nivel0` MB (health barato, errores interpretables), cadena configurable desde plugins, degeneración secuencial sin reintentos, `resuelta_por`, limpieza de nombres de plataforma en la ruta de ejecución | `contexto_zai/pipeline_cascada.py`; `contexto_zai/config.py` |
| F3 | Worker bun = ejecutor mecánico N1: migración de prompts, retirada del canal propio, `POST /generate` en 8090 | `contexto_zai/mini-services/worker-cascade/index.ts`, `cli.ts` |
| F4 | Endpoints de bloques del daemon con catálogo, baremo y pre-filtro estático propio | `contexto_zai/mini-services/pipeline-daemon/index.py` |
| F5 | Ciclo W3 orquestador: completitud por endpoint, invocación por campo `endpoint`, Crítico central único vía cascada con `baremo_aplicado`, rechazo persiste `porque_rechazada`+`iteracion`, orden de resolución | `contexto_zai/pipeline_w3.py` |
| F6 | Regla N3-terminal: persistencia del resultado del agente + `resuelta_por=N3_agente` sin re-ciclo | `contexto_zai/pipeline_cascada.py` (`_nivel3_subagentes`, 1526-1645) |
| F7 | Corrección H3: retorno honesto `(False, "")` en todas las ramas de fallo | `contexto_zai/pipeline_cascada.py` (`procesar_tarea_generacion`, 1029-1180) |
| F8 | Baremo mecánico + documentación + entrega: 13 tests, sentencias de verificación, manifiesto, worklog | `contexto_zai/scripts/verify_v79.py` (NUEVO), `update_czai.ps1`, `MANIFIESTO_ENTREGA.txt`, `1-LEER-PRIMERO.txt`, `worklog.md`, `Documentos/spec_implementacion_v7.9.md` (este documento) y `Documentos/plan_implementacion_v7.9.md` |

### 5.1 C-01 — Cascada N0→N1→N2→N3 con degeneración secuencial (BC-01)

**Decisión de la ficha (citada):** N0 = endpoint del Model Broker (acceso directo a modelos, plugin externo); si N0 no está disponible (no responde, 503, 429 sostenido, timeout, contenido vacío) degenera secuencialmente N0→N1→N2→N3 sin reintentos dentro de la cascada; toda llamada LLM de cualquier pieza recorre la misma cadena; la pT resuelta registra `resuelta_por` del nivel que la resolvió (`N0_mb|N1_worker|N2_proxy|N3_agente`).

| Criterio (ficha) | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-01.k1 | presencia | contexto_zai/pipeline_cascada.py | `_nivel0` | 1 | F2 | pipeline_cascada.py |
| C-01.k2 | presencia | contexto_zai/pipeline_cascada.py | `resuelta_por` | 1 | F2 | pipeline_cascada.py |
| C-01.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc01_degeneracion_secuencial` | 1 | F8 | scripts/verify_v79.py |
| C-01.k4 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc01_n0_stub_resuelve_en_n0` | 1 | F8 | scripts/verify_v79.py |

### 5.2 C-02 — Agnosticismo de plataforma por plugins (BC-02)

**Decisión (citada):** el daemon y la cascada NO conocen plataformas por nombre; la cadena de niveles se construye desde configuración de plugins (semillas PlatformLLM v7.0 F2 y factory por env var v7.0 F3); 0 nombres de plataforma en la ruta de ejecución fuera de la capa de plugins/config.

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-02.k1 | ausencia | contexto_zai/pipeline_cascada.py | `z-ai-config` | 0 | F2 | pipeline_cascada.py |
| C-02.k2 | presencia | contexto_zai/config.py | `CZAI_PLUGIN` | 1 | F2 | config.py |
| C-02.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc02_agnosticismo` | 1 | F8 | scripts/verify_v79.py |

### 5.3 C-03 — Única puerta LLM (BC-03)

**Decisión (citada):** endpoints de módulos, Crítico y worker resuelven sus llamadas a través de la cascada; 0 llamadas directas a proxy/modelos fuera de la cadena.

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-03.k1 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc03_unica_puerta` | 1 | F8 (la satisfacen F2+F4+F5) | scripts/verify_v79.py |

### 5.4 C-04 — Worker bun = ejecutor mecánico N1 (BC-04)

**Decisión (citada):** sin prompts de tarea (PROMPT_RESUMEN, PROMPT_EXTRACT_ALL, SYSTEM_PROMPT_HEAVY/LIGHT migrados), sin canal propio `_pending_blocks.json` ni `_responses/`; interfaz prompt compuesto entra (POST /generate en el health server 8090) → texto sale; cola secuencial, backoff y cache intactos; transporte configurable por plugin (LLMProvider v7.0 F3).

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-04.k1 | ausencia | mini-services/worker-cascade/index.ts | `PROMPT_RESUMEN` | 0 | F3 | worker-cascade/index.ts |
| C-04.k2 | ausencia | mini-services/worker-cascade/index.ts | `_pending_blocks` | 0 | F3 | worker-cascade/index.ts |
| C-04.k3 | presencia | mini-services/worker-cascade/index.ts | `/generate` | 1 | F3 | worker-cascade/index.ts |
| C-04.k4 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc04_worker_mecanico` | 1 | F8 | scripts/verify_v79.py |

### 5.5 C-05 — Migración de tareas del worker a endpoints del daemon (BC-05)

**Decisión (citada):** `/generar-resumen-bloque` y `/generar-extract-bloque` (nomenclatura final de la spec, fijada en §3.6.4) en el patrón TIPO_A_ENDPOINT_MODULO; POST con bloque real produce respuesta vía cascada; el resultado sigue siendo físicamente verificable (compatibilidad del canal de bloques).

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-05.k1 | presencia | mini-services/pipeline-daemon/index.py | `generar-resumen-bloque` | 1 | F4 | pipeline-daemon/index.py |
| C-05.k2 | presencia | mini-services/pipeline-daemon/index.py | `generar-extract-bloque` | 1 | F4 | pipeline-daemon/index.py |
| C-05.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc05_endpoints_bloques` | 1 | F8 | scripts/verify_v79.py |

### 5.6 C-06 — Proxy APA (N2) sin cambios funcionales (BC-06)

**Decisión (citada):** diff del camino N2 respecto a v7.8 sólo cableado (invocado tras N1); timeout, ThreadPoolExecutor, 429-polling y flag `_ultimo_error_proxy_429` intactos.

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-06.k1 | presencia | contexto_zai/pipeline_cascada.py | `_ultimo_error_proxy_429` | 1 | F2 (se conserva — factor 6) | pipeline_cascada.py |
| C-06.k2 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc06_n2_sin_cambios` | 1 | F8 | scripts/verify_v79.py |

### 5.7 C-07 — Ciclo W3 orquestador + completitud por endpoint (BC-07)

**Decisión (citada):** paso 1 verifica completitud y delega la cumplimentación al endpoint declarado en la pT (cada endpoint tiene su catálogo y su baremo); el W3 no inventa campos; la pT cumplimentada se persiste; el campo `endpoint` de la pT es la fuente de la invocación en runtime y `TIPO_A_ENDPOINT_MODULO` queda relegada a catálogo de creación para la auditoría.

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-07.k1 | presencia | contexto_zai/pipeline_w3.py | `completitud` | 1 | F5 | pipeline_w3.py |
| C-07.k2 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc07_completitud_endpoint` | 1 | F8 | scripts/verify_v79.py |

### 5.8 C-08 — Crítico central único vía cascada (BC-08, conciliación 3.1)

**Decisión (citada):** un único Crítico LLM llamado vía cascada aplicando el baremo que determina el endpoint (`baremo_aplicado` viaja como dato en la pT); rechazo persiste `porque_rechazada` + `iteracion` en el mismo ciclo; pre-filtro estático barato conservado en el endpoint; `CicloCriticoEndpoint` evolucionado de crítico estático a crítico LLM; no existen críticos por endpoint.

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-08.k1 | presencia | contexto_zai/pipeline_w3.py | `baremo_aplicado` | 1 | F5 (campo definido en F1) | pipeline_w3.py |
| C-08.k2 | presencia | contexto_zai/pipeline_w3.py | `porque_rechazada` | 1 | F5 | pipeline_w3.py |
| C-08.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc08_critico_central` | 1 | F8 | scripts/verify_v79.py |

### 5.9 C-09 — Regla N3-terminal (BC-09)

**Decisión (citada):** si la cascada degenera a N3 y el agente resuelve, el resultado se persiste directamente y la pT se marca resuelta con `resuelta_por=N3_agente` SIN re-ciclo (ni endpoint ni Crítico); el baremo viaja en la pT que el agente recibe (auto-validación por instrucción).

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-09.k1 | presencia | contexto_zai/pipeline_cascada.py | `N3_agente` | 1 | F6 | pipeline_cascada.py |
| C-09.k2 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc09_n3_terminal` | 1 | F8 | scripts/verify_v79.py |

### 5.10 C-10 — Esquema pT v2.0 + completitud + orden (BC-10)

**Decisión (citada):** toda pT nace con TODOS los campos obligatorios (endpoint, orden, status, iteracion+max_iter, porque_rechazada, feedback_historial, baremo_aplicado, creada_por/en, resuelta_en, resuelta_por); la validación vive en el módulo único de persistencia (pT incompleta al nacer → error y NO se persiste); orden de resolución ascendente según orden canónico (0: 00 estado → 1: 01 índice → 2: 02 decisiones → 3: 03 objetivo → 10+: bloques), FIFO por creada_en dentro del mismo orden; una pT rechazada tiene prioridad sobre tareas nuevas; agotada → fallida persistida y no re-entra.

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-10.k1 | presencia | contexto_zai/pending_tasks.py | `CAMPOS_OBLIGATORIOS` | 1 | F1 | pending_tasks.py |
| C-10.k2 | presencia | contexto_zai/pending_tasks.py | `os.replace` | 1 | F1 | pending_tasks.py |
| C-10.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc10_orden_rechazadas` | 1 | F8 | scripts/verify_v79.py |

### 5.11 C-11 — Garantía H4 persistencia (BC-11)

**Decisión (citada):** UN módulo de escritura de pT (unificación de `_persistir_pending_task_en_disco` y `_crear_pending_task`); escritura atómica (fichero temporal + `os.replace`); toda transición de estado persiste inmediatamente; el disco es la única fuente de verdad (cada pasada del W3 lee el fichero fresco); lock ligero para ThreadingHTTPServer; la persistencia vive en el sandbox del proyecto contexto_zai, nunca en el disco del Director; reinicio del daemon retoma las pT desde el punto exacto (iteracion, porque_rechazada, feedback_historial).

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-11.k1 | presencia | contexto_zai/pending_tasks.py | `atomic` | 1 | F1 | pending_tasks.py |
| C-11.k2 | ausencia | contexto_zai/pipeline_cascada.py | `_persistir_pending_task_en_disco` | 0 | F1+F2 (unificación) | pipeline_cascada.py |
| C-11.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc11_persistencia_atomica` | 1 | F8 | scripts/verify_v79.py |

### 5.12 C-12 — Corrección H3 aprobada por el Director (BC-12)

**Decisión (citada):** "lo arreglamos" — `procesar_tarea_generacion` retorna `(False, "")` en TODAS sus ramas de fallo y nunca un objeto en el slot booleano; py_compile PASS; desaparición por construcción en v7.9 (la cascada persiste la pT y devuelve el booleano honesto).

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-12.k1 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc12_h3_contrato_honesto` | 1 | F8 (la satisface F7) | scripts/verify_v79.py |

### 5.13 C-13 — Reglas operativas de ubicación (BC-13, sesiones 31-32)

**Decisión (citada):** toda entrega del agente se hace en raíz/Download del árbol visible (`my-project/Download/`, enmienda a NH6 ordenada por el Director); las pT no se escriben nunca en el disco del Director; regla registrada en worklog sesiones 31-32 y en el informe de conciliación §10 (BC-13).

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-13.k1 | presencia | contexto_zai/worklog.md | `my-project/Download` | 1 | F8 (registro de sesión) | worklog.md |
| C-13.k2 | inventario | contexto_zai/Documentos | `spec_implementacion_v7.9.md` | 1 | E (este documento) | Documentos/spec_implementacion_v7.9.md |

**Cobertura de la ficha:** 33/33 criterios de catálogo citados y mapeados (C-01.k1 … C-13.k2), cobertura 13/13 ítems, sin criterio huérfano. Los valores `esperado` se citan verbatim de la ficha; su interpretación operativa la ejecuta el motor guardrails al cargar la ficha (fail-closed).

---

## 6. Baremo de verificación v7.9 — mapeo completo BC-01..BC-13 a fase/archivo (umbral cero)

### 6.0 Reglas de ejecución del baremo (informe §10.3, conciliado)

- Los criterios estáticos y simulados se ejecutan **mecánicamente** con `contexto_zai/scripts/verify_v79.py` (salidas reales con timestamp, estilo `scripts/verify_v78_fixes.py`; resuelve rutas relativas a su propia ubicación — sin dependencia del cwd). **Umbral cero: un solo FAIL bloquea el empaquetado** (I.3.a) y dispara iteración autónoma (máximo 5, MAX_ITER).
- Los 33 criterios de catálogo de la ficha los ejecuta el motor guardrails contra la ficha congelada (GH-12..GH-19, contraste final mecánico GH-16); el veredicto del baremo lo emite el **Crítico subagente independiente** (GH-17), nunca autoveredicto del agente.
- Lo no simulable queda señalado y pasa al Gauntlet runtime del Director en Windows (I.3.b); el único escenario nuevo respecto a la v7.8 es la conexión real al endpoint MB cuando exista.
- Los mocks (stub N0 local compatible OpenAI) quedan marcados como desarrollo, nunca como validación de runtime (NH25).

### 6.1 Mapa del baremo (informe §10.1) y mapeo criterio a criterio (informe §10.2)

| ID | Elemento conciliado (sección del informe) | Verificación principal | Modo |
|---|---|---|---|
| BC-01 | Cascada N0→N1→N2→N3 + degeneración secuencial (§2) | Test simulado MB ausente/presente: orden estricto de niveles en el log | Simulada |
| BC-02 | Agnosticismo de plataforma por plugins (§2.3) | Estática: 0 nombres de plataforma fuera de la capa de plugins | Estática |
| BC-03 | Toda llamada LLM recorre la misma cadena (§2.3) | Estática+simulada: ninguna llamada directa fuera de la cascada | Estática+Simulada |
| BC-04 | Worker bun = ejecutor mecánico N1 (§3.2) | Estática: 0 prompts de tarea y 0 canal de bloques en el worker | Estática |
| BC-05 | Tareas del worker migradas a endpoints (§3.2) | Simulada: POST a los endpoints nuevos con bloque real | Simulada |
| BC-06 | Proxy APA sin cambios funcionales (§4) | Estática: diff nulo del camino N2 salvo cableado | Estática |
| BC-07 | W3 orquestador + completitud por endpoint (§5) | Simulada: pT incompleta → la completa el endpoint y se persiste | Simulada |
| BC-08 | Crítico central único vía cascada, baremo del endpoint — 3.1 (§5.3) | Estática+simulada: 1 crítico LLM, baremo viaja en la pT, rechazo persistido con iteracion | Estática+Simulada |
| BC-09 | Regla N3-terminal (§6) | Simulada: tarea del agente no se re-cicla; resuelta_por=N3_agente | Simulada |
| BC-10 | Esquema pT v2.0 + completitud + orden con prioridad de rechazadas (§7.1-§7.3) | Estática+simulada: campos obligatorios validados al nacer; orden ascendente, FIFO, rechazadas primero | Estática+Simulada |
| BC-11 | Garantía H4: módulo único, escritura atómica, disco único (§7.4) | Simulada: kill a mitad de escritura → JSON válido; reinicio retoma el punto exacto | Simulada |
| BC-12 | Corrección H3 (§1.3) | Estática: `procesar_tarea_generacion` retorna `(False, "")` honesto | Estática |
| BC-13 | Reglas operativas de ubicación (sesión 31) | Entrega por raíz/Download; pT nunca fuera del sandbox | Operativa |

**BC-01 — Cascada N0→N1→N2→N3 y degeneración secuencial (5 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test/criterio asociado |
|---|---|---|---|---|
| BC-01.1 — cadena como lista configurable de niveles N0..N3 con handler por nivel, construida desde configuración de plugins (no constantes) | estática | F2 | pipeline_cascada.py + config.py | C-01.k1 |
| BC-01.2 — N0 se invoca sólo tras health-check barato (GET /health sin cuota); sin health OK → degenera sin llamar | estática | F2 | pipeline_cascada.py | C-01.k1 |
| BC-01.3 — con MB inalcanzable, el log secuencial muestra exactamente N0→N1→N2→N3 en orden, sin saltos ni reintentos internos | simulada | F2+F8 | pipeline_cascada.py; verify_v79.py | `test_bc01_degeneracion_secuencial` (C-01.k3) |
| BC-01.4 — con stub MB 200 (compatible OpenAI), la tarea se resuelve en N0 y N1/N2/N3 no se invocan (0 llamadas) | simulada | F2+F8 | pipeline_cascada.py; verify_v79.py | `test_bc01_n0_stub_resuelve_en_n0` (C-01.k4) |
| BC-01.5 — la pT resuelta registra `resuelta_por` ∈ {N0_mb, N1_worker, N2_proxy, N3_agente} | estática | F2 (+F1 campo) | pipeline_cascada.py + pending_tasks.py | C-01.k2 |

**Bloqueo:** BC-01.3 o BC-01.4 con orden distinto o reintento dentro de la cascada → FAIL.

**BC-02 — Agnosticismo de plataforma por plugins (3 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-02.1 — grep -i de nombres de plataforma (z.ai, zai-proxy, apa, glm…) en el módulo de la cascada y en el daemon → 0 hits fuera de la capa de plugins/config | estática | F2 | pipeline_cascada.py; pipeline-daemon/index.py | `test_bc02_agnosticismo` (C-02.k1/k3) |
| BC-02.2 — existe registro de plugins declarado por configuración (semillas PlatformLLM v7.0 F2, factory por env var v7.0 F3) y la cadena N0-N3 se construye desde él | estática | F2 | config.py (`CZAI_PLUGIN`) | `test_bc02_agnosticismo` (C-02.k2/k3) |
| BC-02.3 — añadir/quitar un plugin (p. ej. MB) no exige editar código de la cascada — sólo configuración | estática | F2 | config.py + pipeline_cascada.py | `test_bc02_agnosticismo` (C-02.k3) |

**Bloqueo:** cualquier nombre de plataforma en la ruta de ejecución → FAIL.

**BC-03 — Toda llamada LLM usa la misma cadena (2 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-03.1 — endpoints de módulos, Crítico y worker resuelven sus llamadas a través de la única puerta de la cascada; grep de llamadas directas a proxy/modelos fuera de ella → 0 | estática | F2+F4+F5 | pipeline_cascada.py; pipeline-daemon/index.py; pipeline_w3.py; worker-cascade/*.ts | `test_bc03_unica_puerta` (C-03.k1) |
| BC-03.2 — una llamada del Crítico con MB ausente degrada igual que una tarea de endpoint (mismo log secuencial N0→N3) | simulada | F5+F8 | pipeline_w3.py; verify_v79.py | `test_bc03_unica_puerta` (C-03.k1) |

**BC-04 — Worker bun = ejecutor mecánico (4 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-04.1 — 0 ocurrencias de PROMPT_RESUMEN, PROMPT_EXTRACT_ALL, SYSTEM_PROMPT_HEAVY/LIGHT como lógica de tarea (migrados; tampoco cadenas muertas: grep → 0) | estática | F3 | worker-cascade/index.ts, cli.ts | `test_bc04_worker_mecanico` (C-04.k1/k4) |
| BC-04.2 — el worker ya no lee/escribe `_pending_blocks.json` ni `_responses/` como canal propio (grep → 0) | estática | F3 | worker-cascade/index.ts, cli.ts | `test_bc04_worker_mecanico` (C-04.k2/k4) |
| BC-04.3 — interfaz de ejecutor presente: prompt ya compuesto entra (HTTP POST al health server 8090, `POST /generate`), texto sale; sin composición ni validación en el worker | estática | F3 | worker-cascade/index.ts | `test_bc04_worker_mecanico` (C-04.k3/k4) |
| BC-04.4 — transporte del worker configurable por plugin (factory LLMProvider v7.0 F3 intacta) | estática | F3 | worker-cascade/index.ts (`createLLMProvider`, 128-141) | `test_bc04_worker_mecanico` (C-04.k4) |

**BC-05 — Migración de tareas del worker a endpoints (3 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-05.1 — existen los endpoints del daemon para las antiguas tareas W1/W2: `/generar-resumen-bloque`, `/generar-extract-bloque` (nomenclatura final fijada por esta spec, §3.6.4), registrados en el catálogo de creación de la auditoría | estática | F4 | pipeline-daemon/index.py; pipeline_w3.py (catálogo) | `test_bc05_endpoints_bloques` (C-05.k1/k2/k3) |
| BC-05.2 — POST a cada endpoint nuevo con un bloque real → respuesta válida producida vía cascada (con MB ausente degenera como hoy) | simulada | F4+F8 | pipeline-daemon/index.py; verify_v79.py | `test_bc05_endpoints_bloques` (C-05.k3) |
| BC-05.3 — el resultado sigue siendo físicamente verificable (RESUMEN:/extract escrito donde el flujo lo espera) — compatibilidad del canal de bloques | simulada | F4+F8 | pipeline-daemon/index.py; verify_v79.py | `test_bc05_endpoints_bloques` (C-05.k3) |

**BC-06 — Proxy APA sin cambios (1 criterio):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-06.1 — diff del camino N2 (`_nivel2_proxy_zai` y afines, 1357-1524) respecto a v7.8 → sólo cambios de cableado (invocado tras N1 en la cadena); timeout, ThreadPoolExecutor, 429-polling y flag `_ultimo_error_proxy_429` intactos | estática | F2 | pipeline_cascada.py | `test_bc06_n2_sin_cambios` (C-06.k1/k2) |

**BC-07 — W3 orquestador y completitud por endpoint (3 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-07.1 — el paso 1 del W3 verifica completitud y delega la cumplimentación al endpoint declarado en la pT; el W3 no crea ni completa campos por su cuenta (grep → 0) | estática | F5 | pipeline_w3.py | `test_bc07_completitud_endpoint` (C-07.k1/k2) |
| BC-07.2 — pT incompleta entregada al endpoint → el endpoint la devuelve completa (su catálogo, su baremo) y la pT cumplimentada queda persistida en disco (comparación JSON antes/después) | simulada | F4+F5+F8 | pipeline-daemon/index.py; pipeline_w3.py; verify_v79.py | `test_bc07_completitud_endpoint` (C-07.k2) |
| BC-07.3 — el campo `endpoint` de la pT es la fuente de la invocación en runtime; `TIPO_A_ENDPOINT_MODULO` queda relegada a catálogo de creación para la auditoría (no despacho en runtime) | estática | F5 | pipeline_w3.py (1978-2099) | `test_bc07_completitud_endpoint` (C-07.k2) |

**BC-08 — Crítico central único vía cascada con baremo del endpoint (4 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-08.1 — un único módulo de Crítico LLM invocado vía cascada; `CicloCriticoEndpoint` (2112-2261) evolucionado de crítico estático a crítico LLM; el pre-filtro estático barato queda en el endpoint | estática | F5 | pipeline_w3.py; pipeline-daemon/index.py | `test_bc08_critico_central` (C-08.k3) |
| BC-08.2 — el baremo del endpoint viaja como dato `baremo_aplicado` en la pT (esquema §4.1) y el Crítico aplica ese objeto, no un baremo propio | estática | F1+F5 | pending_tasks.py; pipeline_w3.py | `test_bc08_critico_central` (C-08.k1/k3) |
| BC-08.3 — rechazo del Crítico → la pT persiste `porque_rechazada` + `iteracion` en el mismo ciclo (lectura en disco inmediata); re-invocación al endpoint con el feedback incluido | simulada | F5+F8 | pipeline_w3.py; pending_tasks.py; verify_v79.py | `test_bc08_critico_central` (C-08.k2/k3) |
| BC-08.4 — no existen críticos por endpoint (grep de validadores por módulo → sólo pre-filtro estático + crítico central) | estática | F5 | pipeline_w3.py; pipeline-daemon/index.py | `test_bc08_critico_central` (C-08.k3) |

**BC-09 — Regla N3-terminal (3 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-09.1 — cuando la cascada cae a N3 y el agente resuelve, la pT pasa a `resuelta` con `resuelta_por="N3_agente"` y no re-entra al bucle endpoint→Crítico (0 iteraciones adicionales) | simulada | F6+F8 | pipeline_cascada.py (1526-1645); verify_v79.py | `test_bc09_n3_terminal` (C-09.k2) |
| BC-09.2 — el resultado del agente se persiste en disco en el mismo acto de resolución | estática | F6 (+F1) | pipeline_cascada.py; pending_tasks.py | `test_bc09_n3_terminal` (C-09.k1/k2) |
| BC-09.3 — el baremo viaja en la pT que el agente recibe en N3 (auto-validación por instrucción) — presencia del campo en el payload N3 | estática | F6 | pipeline_cascada.py | `test_bc09_n3_terminal` (C-09.k2) |

**BC-10 — Esquema pT v2.0, completitud y orden (4 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-10.1 — toda pT creada nace con TODOS los campos obligatorios del esquema v2.0; la validación vive en el módulo único de persistencia: pT incompleta al nacer → error y NO se persiste | estática | F1 | pending_tasks.py | `test_bc10_orden_rechazadas` + C-10.k1/k2 |
| BC-10.2 — con 3 pT (rechazada orden 0, pendiente orden 1, nueva orden 2) la resolución es estrictamente secuencial y ascendente; FIFO por `creada_en` dentro del mismo orden | simulada | F5+F8 | pipeline_w3.py; verify_v79.py | `test_bc10_orden_rechazadas` (C-10.k3) |
| BC-10.3 — una pT rechazada con `iteracion < max_iter` re-entra ANTES que cualquier pT nueva, con `feedback_historial` incrementado y persistido | simulada | F5+F8 | pipeline_w3.py; pending_tasks.py; verify_v79.py | `test_bc10_orden_rechazadas` (C-10.k3) |
| BC-10.4 — pT agotada (`iteracion == max_iter`) → `status=fallida` persistida y no re-entra | simulada | F5+F8 | pipeline_w3.py; pending_tasks.py; verify_v79.py | `test_bc10_orden_rechazadas` (C-10.k3) |

**BC-11 — Garantía H4: persistencia atómica y disco único (6 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-11.1 — UN módulo de escritura de pT (unificación de `_persistir_pending_task_en_disco` y `_crear_pending_task`); grep de escrituras de `_pending_tasks.json` fuera de ese módulo → 0 | estática | F1 | pending_tasks.py; pipeline_cascada.py; pipeline_w3.py | `test_bc11_persistencia_atomica` + C-11.k2 |
| BC-11.2 — escritura atómica (fichero temporal + `os.replace`) | estática | F1 | pending_tasks.py | `test_bc11_persistencia_atomica` + C-10.k2/C-11.k1 |
| BC-11.3 — kill a mitad de escritura (test con escritura grande) → el JSON en disco queda válido (versión previa íntegra), sin reinicio que pierda tareas | simulada | F1+F8 | pending_tasks.py; verify_v79.py | `test_bc11_persistencia_atomica` (C-11.k3) |
| BC-11.4 — cada transición de estado (pendiente→en_progreso→rechazada→resuelta/fallida) deja el disco actualizado en el mismo acto (mtime + contenido verificados) | simulada | F1+F8 | pending_tasks.py; verify_v79.py | `test_bc11_persistencia_atomica` (C-11.k3) |
| BC-11.5 — reinicio del daemon con pT no resueltas en disco → se retoman desde el punto exacto (iteracion, porque_rechazada, feedback_historial idénticos al disco) | simulada | F1+F5+F8 | pending_tasks.py; pipeline_w3.py; verify_v79.py | `test_bc11_persistencia_atomica` (C-11.k3) |
| BC-11.6 — la persistencia vive en el sandbox del proyecto contexto_zai; nunca en el disco del Director | operativa | F1+F8 | pending_tasks.py; regla BC-13 (sin código) | C-13.k1/k2 |

**BC-12 — Corrección H3 (2 criterios):**

| Criterio | Modo | Fase | Archivo(s) | Test asociado |
|---|---|---|---|---|
| BC-12.1 — `procesar_tarea_generacion` (1029-1180) retorna `(False, "")` en TODAS sus ramas de fallo y nunca un objeto en el slot booleano; py_compile PASS | estática | F7 | pipeline_cascada.py | `test_bc12_h3_contrato_honesto` (C-12.k1) |
| BC-12.2 — llamada en condiciones de fallo (MB/worker/proxy ausentes) → el llamador recibe un booleano False honesto | simulada | F7+F8 | pipeline_cascada.py; verify_v79.py | `test_bc12_h3_contrato_honesto` (C-12.k1) |

**BC-13 — Reglas operativas de ubicación (2 criterios, no requieren código):**

| Criterio | Modo | Fase | Archivo(s) | Criterio asociado |
|---|---|---|---|---|
| BC-13.1 — toda entrega del agente (informe o salida) se hace en raíz/Download del árbol visible (`my-project/Download/`) | operativa | F8 | worklog.md (registro); conducta de entrega | C-13.k1 |
| BC-13.2 — las pT no se escriben nunca en el disco del Director | operativa | F1+F8 | pending_tasks.py (ubicación sandbox); conducta | C-13.k1/k2 |

**Cobertura del baremo: 42/42 criterios BC-XX.k mapeados a fase y archivo (13/13 ítems), sin criterio huérfano.**

### 6.2 Funciones de test mecánico de `contexto_zai/scripts/verify_v79.py` (F8)

13 funciones, una por elemento simulable (BC-13 es operativa y se verifica por catálogo/conducta):

`test_bc01_degeneracion_secuencial` · `test_bc01_n0_stub_resuelve_en_n0` · `test_bc02_agnosticismo` · `test_bc03_unica_puerta` · `test_bc04_worker_mecanico` · `test_bc05_endpoints_bloques` · `test_bc06_n2_sin_cambios` · `test_bc07_completitud_endpoint` · `test_bc08_critico_central` · `test_bc09_n3_terminal` · `test_bc10_orden_rechazadas` · `test_bc11_persistencia_atomica` · `test_bc12_h3_contrato_honesto`

Requisitos de construcción (NH21/NH22/NH29): módulo Python 3 de biblioteca estándar (sin dependencias externas), constantes de configuración arriba del archivo, clases/funciones encapsuladas, rutas relativas a su propia ubicación, salida con timestamp y veredicto por test, exit 0 sólo si TODOS pasan (umbral cero).

### 6.3 Criterios de aceptación verificables de la E (umbral cero, sentencias duales)

Ejecutar desde la raíz `my-project/` (equivalencias Windows en §11.2):

| # | Verificación | Sandbox Linux | Windows del Director | Umbral |
|---|---|---|---|---|
| V1 | Sintaxis Python | `python3 -I -m py_compile contexto_zai/pipeline_cascada.py contexto_zai/pipeline_w3.py contexto_zai/pending_tasks.py contexto_zai/config.py contexto_zai/mini-services/pipeline-daemon/index.py` | `python -I -m py_compile contexto_zai\pipeline_cascada.py contexto_zai\pipeline_w3.py contexto_zai\pending_tasks.py contexto_zai\config.py contexto_zai\mini-services\pipeline-daemon\index.py` | exit 0 |
| V2 | Baremo mecánico v7.9 | `python3 -I contexto_zai/scripts/verify_v79.py` | `python -I contexto_zai\scripts\verify_v79.py` | 13/13 test PASS |
| V3 | Criterios de catálogo de la ficha (motor) | carga de la ficha por el motor con `--hash-ficha` (fail-closed) | idem (mismo motor) | 33/33 verdes |
| V4 | Presencia/ausencia puntuales (ilustrativas; la oficial es V2/V3) | `rg -n "PROMPT_RESUMEN|_pending_blocks" contexto_zai/mini-services/worker-cascade/index.ts` | `Select-String -Path contexto_zai\mini-services\worker-cascade\index.ts -Pattern "PROMPT_RESUMEN|_pending_blocks"` | 0 hits |
| V5 | Idem presencia | `rg -n "_nivel0|resuelta_por|N3_agente" contexto_zai/pipeline_cascada.py` | `Select-String -Path contexto_zai\pipeline_cascada.py -Pattern "_nivel0|resuelta_por|N3_agente"` | ≥1 hit cada patrón |
| V6 | Regresión de golden master | `md5sum` de los archivos no tocados del grafo vs. `contexto_zai/scripts/_golden_master_v79/MD5_BASELINE.txt` | `Get-FileHash -Algorithm MD5` | MD5 idénticos (0 desviaciones en no tocados) |

### 6.4 Barrido de retirados (0 coincidencias literales exigidas)

| Patrón retirado | Archivo | Umbral | Origen |
|---|---|---|---|
| `P14`, `pipeline de 19 pasos` | pipeline.py | 0 | v7.8 T5 (vigente) |
| `_enriquecer_bloques_post_run` | pipeline.py | 0 | v7.8 T5 (vigente) |
| `HTTPServer` bare (tras strip de `ThreadingHTTPServer`) | mini-services/pipeline-daemon/index.py | 0 | v7.8 T1 (vigente) |
| `PROMPT_RESUMEN`, `PROMPT_EXTRACT_ALL`, `SYSTEM_PROMPT_HEAVY`, `SYSTEM_PROMPT_LIGHT` | worker-cascade/index.ts, cli.ts | 0 | nuevo v7.9 (C-04.k1) |
| `_pending_blocks` (canal propio del worker) | worker-cascade/index.ts, cli.ts | 0 | nuevo v7.9 (C-04.k2) |
| `z-ai-config` | pipeline_cascada.py | 0 | nuevo v7.9 (C-02.k1) |
| `_persistir_pending_task_en_disco` (tras unificación) | pipeline_cascada.py | 0 | nuevo v7.9 (C-11.k2) |
| Escrituras directas de `_pending_tasks.json` | todo el repo salvo `pending_tasks.py` | 0 | nuevo v7.9 (BC-11.1) |
| Descomposiciones del método distintas de D→C→E→P→I; notación abreviada abolida | archivos operativos | 0 | barrido permanente DCEPI (dcepi.md §1) |

---

## 7. Tabla de alcance por archivos (reglas de la E — coherente con el grafo de la ficha)

El grafo de la ficha congelada es el universo cerrado de archivos tocables (GH-19: nada fuera del grafo). Los 15 archivos del grafo aparecen abajo; todo archivo fuera de esta tabla y del grafo está INTOCABLE.

| Archivo (relativo a la raíz del repo) | Clasificación | Fase | Contenido de la intervención |
|---|---|---|---|
| `contexto_zai/pending_tasks.py` | **NUEVO** | F1 | Módulo único de persistencia de pT (esquema v2.0, `CAMPOS_OBLIGATORIOS`, validación al nacer, escritura atómica tmp+`os.replace`, lock ligero, API encapsulada) |
| `contexto_zai/scripts/verify_v79.py` | **NUEVO** | F8 | Baremo mecánico: 13 test_bc* + verificación de criterios de catálogo |
| `contexto_zai/pipeline_cascada.py` | MODIFICADO | F2, F6, F7 (+F1 delegación) | `_nivel0` MB + cadena configurable por plugins + degeneración secuencial + `resuelta_por`; N3-terminal (1526-1645); H3 (1029-1180); retirada de `_persistir_pending_task_en_disco` (170) en favor del módulo único; rewiring de `_nivel1_worker_bun` (1229-1355) al transporte `/generate` — N2 (1357-1524) sin cambios funcionales |
| `contexto_zai/pipeline_w3.py` | MODIFICADO | F5 (+F1 delegación) | W3 orquestador (pasos 1-3); invocación por campo `endpoint`; `TIPO_A_ENDPOINT_MODULO` (1978) relegada a catálogo de creación; `CicloCriticoEndpoint` (2112-2261) → crítico LLM vía cascada con `baremo_aplicado`; rechazo persiste `porque_rechazada`+`iteracion`; orden de resolución; retirada de `_crear_pending_task` (1546) en favor del módulo único |
| `contexto_zai/config.py` | MODIFICADO | F2 | Configuración de plugins de plataforma (`CZAI_PLUGIN`, entrada del plugin MB: base_url/auth/modelos/timeout/paths), niveles de la cadena y valores configurables (NH21) |
| `contexto_zai/mini-services/pipeline-daemon/index.py` | MODIFICADO | F4 | Endpoints `/generar-resumen-bloque` y `/generar-extract-bloque` con catálogo, baremo y pre-filtro estático propio; completitud por endpoint; todas sus llamadas LLM vía cascada |
| `contexto_zai/mini-services/worker-cascade/index.ts` | MODIFICADO | F3 | Ejecutor mecánico: `POST /generate` en 8090; prompts de tarea migrados fuera; canal `_pending_blocks.json`/`_responses/` propio retirado; cola/backoff/cache/LLMProvider intactos |
| `contexto_zai/mini-services/worker-cascade/cli.ts` | MODIFICADO | F3 | Idem index.ts (modo de invocación por cola de prompts compuestos) |
| `contexto_zai/Documentos/spec_implementacion_v7.9.md` | DOCUMENTO (este) | E | Esta especificación |
| `contexto_zai/Documentos/plan_implementacion_v7.9.md` | DOCUMENTO (fase P) | P | Plan que ordena F1-F8 y asigna criterios |
| `contexto_zai/worklog.md` | MODIFICADO (append-only, NH20) | F8 | Registro de sesiones de E/P/I |
| `contexto_zai/MANIFIESTO_ENTREGA.txt` | REGENERADO (entrega) | F8 | SHA256 por archivo + `VERSION: 7.9` |
| `contexto_zai/1-LEER-PRIMERO.txt` | MODIFICADO (entrega) | F8 | Instrucciones de actualización v7.9 |
| `contexto_zai/update_czai.ps1` | MODIFICADO (entrega/verificación) | F8 | Sentencias de verificación estática v7.9 para el Director (réplica de los criterios de catálogo) |
| `contexto_zai/pipeline.py` | EN GRAFO — sin intervención funcional prevista | — | Reservado a verificación/contraste de entrega; cualquier cambio funcional aquí exigiría re-conciliación |

**INTOCABLES (todo lo demás):** en particular `pipeline_archivos.py`, `pipeline_auditoria.py`, `pipeline_d7.py`, `models.py`, `generation/*.py`, `processing/*.py`, `process/orchestrator.py`, los artefactos 00-03 y los símbolos protegidos del §8.

---

## 8. Factor 6 de protección — símbolos e infraestructura protegidos (E.6, inamovible)

Los grafos y algoritmos de un script existente NO se tocan fuera de su intervención quirúrgica concreta. Lista explícita de símbolos protegidos en v7.9:

1. **`CicloW3._ciclo_w3`** (`pipeline_w3.py:751-889`) — PROTEGIDO: el ciclo canónico de bloques no se toca.
2. **`_validar_resumen_w3`** (`pipeline_w3.py`) — PROTEGIDO.
3. **`_validar_resumen_critico_subagente`** (`pipeline_w3.py`) — PROTEGIDO.
4. **`PROMPT_FUSIONADO_W1W2W3`** (`pipeline_w3.py:57-89`) — PROTEGIDO.
5. **Infraestructura central de la cascada** (`pipeline_cascada.py`) fuera de las intervenciones quirúrgicas que esta spec declara (§8.1).
6. **Camino N2 completo:** `_nivel2_proxy_zai` (`pipeline_cascada.py:1357-1524`) — sin cambios funcionales (BC-06): timeout, `ThreadPoolExecutor`, 429-polling, flag `_ultimo_error_proxy_429`.
7. **Infraestructura del worker:** cola secuencial con delay 5s anti-429, backoff exponencial [2,4,8,16,32,64]s, cache de respuestas por hash, modelo dual (`CZAI_MODEL_HEAVY/LIGHT`), health server 8090, ping al proxy con reintentos 6×20s — INTACTOS.
8. **`LLMProvider` + factory por env var** (v7.0 F3, `worker-cascade/index.ts:128-141`) — INTACTA (transporte configurable).
9. **`MAX_ITER_W3` y `CicloCriticoEndpoint.MAX_ITER`** — la semántica de reintentos vive en el bucle del W3; la cascada no reintenta (invariante I-1).
10. **Regla de hierro 00-03** (generación LLM-only de `00/01/02/03`) y sus validadores de módulo — INTACTOS.

### 8.1 Intervenciones quirúrgicas PERMITIDAS (excepciones declaradas a la protección)

Únicamente estas zonas pueden tocar símbolos del §8 (todo lo demás de esos archivos queda intacto):

- `pipeline_cascada.py:170` — retirada/absorción de `_persistir_pending_task_en_disco` por el módulo único (F1).
- `pipeline_cascada.py:1029-1180` — corrección H3 y cableado N0 (F2, F7).
- `pipeline_cascada.py:1229-1355` — rewiring del transporte de `_nivel1_worker_bun` al ejecutor mecánico (`POST /generate`), conservando su lanzamiento/health/monitorización (F2).
- `pipeline_cascada.py:1357-1524` — SOLO cableado: N2 pasa a ser invocado tras N1 en la cadena (F2).
- `pipeline_cascada.py:1526-1645` — N3-terminal (F6).
- `pipeline_w3.py:1978-2099` — despacho W3 #1/#2 actualizado a invocación por campo `endpoint` (F5).
- `pipeline_w3.py:2112-2261` — `CicloCriticoEndpoint` evoluciona de crítico estático a crítico LLM vía cascada (F5).
- `pipeline_w3.py:1546` — absorción de `_crear_pending_task` por el módulo único (F1).
- `worker-cascade/index.ts` + `cli.ts` — migración de prompts/canal y exposición de `POST /generate`, SIN tocar cola/backoff/cache/provider (F3).

---

## 9. Precondiciones (I.1) e invariantes (E.7-E.8)

### 9.1 Precondiciones — sin ellas no se empieza (dcepi.md I.1)

1. **Snapshot de regresión (golden master):** `contexto_zai/scripts/_golden_master_v79/` con `MD5_BASELINE.txt` (6 entradas MD5) y espejos de 9 archivos operativos v7.8 — verificado antes de intervenir (V6).
2. **Repositorio montado y en estado conocido:** v7.8 implementada, verificada 10/10 (sesión 27).
3. **Tabla de alcance:** §7 (lista de archivos tocables = grafo de la ficha).
4. **Grafos/algoritmos protegidos identificados y excluidos:** §8 y §8.1.
5. **Grafo secuencial declarado (v1.9, P4) — orden de módulos ANTES de intervenir:** `pending_tasks.py` (F1) → `config.py` (F2) → `pipeline_cascada.py` (F2/F6/F7) → `worker-cascade/index.ts` + `cli.ts` (F3) → `pipeline-daemon/index.py` (F4) → `pipeline_w3.py` (F5) → `scripts/verify_v79.py` (F8) → entrega (`update_czai.ps1`, manifiesto, worklog). La intervención es quirúrgica: nada fuera del grafo (GH-19) y el código existente no se rompe (regresión verde).
6. **Ficha congelada verificada** por el motor con `--hash-ficha` (SHA256 `4738d378f3058e637755700dfba7b791b0fac4864e43fbb116e447ee2a037002`).
7. **Autorización de ejecución** ocurre al entrar a I (sin autorización, no se toca nada).

### 9.2 Invariantes que la implementación v7.9 debe conservar

| # | Invariante |
|---|---|
| I-1 | **Cascada estricta:** log secuencial de niveles sin saltos; 0 reintentos dentro de la cascada; los reintentos viven en el bucle del W3 con feedback (desde v6.17 D3). |
| I-2 | **Única puerta LLM:** toda llamada LLM de cualquier pieza recorre N0→N1→N2→N3. |
| I-3 | **Regla de hierro 00-03:** los artefactos 00/01/02/03 son SOLO LLM-generated: sin fallback determinista, sin placeholders; fallo del LLM → no se genera el archivo → el ciclo registra y el daemon detiene/pendencia. |
| I-4 | **Disco único de verdad de las pT:** toda transición persiste inmediatamente; nada vive sólo en memoria; cada pasada del W3 lee el fichero fresco. |
| I-5 | **Contrato honesto de retorno de la cascada:** nunca un objeto en el slot booleano (principio de la corrección H3, generalizado a las ramas nuevas). |
| I-6 | **Ubicación:** pT y ficheros de estado viven en el sandbox del proyecto `contexto_zai`, nunca en el disco del Director; toda entrega del agente se hace en `my-project/Download/` (BC-13). |
| I-7 | **Worklog append-only** (NH20): entradas con marcadores `<!-- sesión: N -->`; la historia no se reescribe. |
| I-8 | **Sin hardcoding (NH21):** endpoints, puertos, niveles de la cadena, umbrales y rutas viajan como configuración (`CZAI_PLUGIN`, env vars, `config.py`); valores nuevos configurables. |
| I-9 | **OOP cuando aplique (NH22):** el módulo único de pT expone API encapsulada; el Crítico central como pieza única reutilizable; sin lógica procedural duplicada. |
| I-10 | **Datos reales (NH25):** los stubs (N0 local compatible OpenAI) quedan marcados como desarrollo; los datos de validación son reales si existen. |
| I-11 | **Compatibilidad del esquema pT:** v2.0 mantiene compat con el bundle D9 v7.5 F3 (campos previos no se renombran ni eliminan). |
| I-12 | **Fines de línea y codificación definidos (NH29):** UTF-8 sin BOM; los archivos `.py`/`.md` del grafo se entregan con el fin de línea que ya usa cada archivo (difiere por archivo: el diff no debe introducir cambios de fin de línea masivos). |

---

## 10. Impacto colateral y severidad (E.9-E.10)

### 10.1 Impacto colateral identificado (con mitigación)

| Zona | Impacto potencial | Mitigación en esta spec |
|---|---|---|
| Flujo de bloques (Modo A) — el productor del RESUMEN pasa del worker al endpoint `/generar-resumen-bloque` | `_ciclo_w3` (PROTEGIDO) consume el canal de bloques; un cambio de formato rompería su verificación física | BC-05.3: resultado físicamente verificable donde el flujo lo espera; golden master + regresión verde (V6); `_ciclo_w3` intocado |
| `_nivel1_worker_bun` (1229-1355) rewired a `POST /generate` | Perder cola/backoff/cache si se reescribe de más | Factor 6: infraestructura intacta; sólo transporte (§8.1) |
| Contrato de `procesar_tarea_generacion` (H3) | El único llamador hoy chequea contenido vacío además del booleano; el cambio de retorno honesto no debe romperlo | Corrección funcional de la rama de fallo; BC-12.2 verifica al llamador en condiciones de fallo |
| Inserción N0 delante de cada llamada LLM | Latencia añadida si el health-check no es barato; llamadas a cuota por error de diseño | BC-01.2: `GET /health` sin cuota, health-check barato obligatorio; contrato MB ya conciliado (informe MB) |
| Reciclado del sandbox y carrera de credenciales al boot | Ventana de fragilidad externa (401 upstream durante ~1 min) | Sin cambios: mitigación vigente del worker (reintentos 6×20s) se conserva (factor 6) |
| Manifiesto de entrega | Nuevos archivos (`pending_tasks.py`, `verify_v79.py`) si no se declaran rompen la integridad | F8: regeneración de `MANIFIESTO_ENTREGA.txt` con umbral cero |
| Orden de resolución y prioridad de rechazadas | Reordenar podría starving de tareas nuevas si el orden se computa mal | BC-10.2/10.3/10.4: test con 3 pT en órdenes distintos |

### 10.2 Severidad del fallo por elemento (si la implementación incumple)

| Elemento | Severidad | Justificación |
|---|---|---|
| BC-01, BC-03 | **Alta** | La cascada es la única puerta LLM: un orden incorrecto o llamadas fuera de la cadena degradan TODA la producción |
| BC-10, BC-11 | **Alta** | Pérdida/corrupción de pT = pérdida de trabajo y de continuidad tras reciclado (dolor H4 original) |
| BC-12 | **Alta** | Contrato de retorno roto = fallos silenciosos para cualquier llamador futuro |
| BC-07, BC-08 | **Media** | Orquestación y validación: fallos visibles (rechazos sin rastro) pero recuperables por re-intento |
| BC-02 | **Media** | Acoplamiento residual: no rompe hoy, contradice la dirección arquitectónica conciliada |
| BC-04, BC-05, BC-09 | **Media** | Funcionalidad migrada: fallos acotados a bloques/agentes |
| BC-06 | **Alta si se toca** (protección) | N2 sin cambios funcionales: cualquier diff funcional es violación del factor 6 |
| BC-13 | **Operativa** | Reglas de ubicación: incumplimiento conductual, sin código |

---

## 11. Portabilidad dual (NH29) y reglas operativas de ubicación (BC-13)

### 11.1 Portabilidad (viaja siempre — contrato NH29)

- **Rutas relativas** a la raíz del proyecto (`my-project/`) y separadores portables; `scripts/verify_v79.py` resuelve rutas relativas a su propia ubicación (`os.path`/`pathlib`), sin depender del cwd.
- **UTF-8 sin BOM** en todos los archivos nuevos/modificados; **fines de línea definidos** (se conserva el fin de línea vigente de cada archivo del grafo — invariante I-12; los archivos nuevos en UTF-8 con el fin de línea del repo).
- **Sentencias de prueba ejecutables en AMBOS entornos** (§6.3, V1-V6): todo mandato tiene equivalencia Linux (`python3`, `rg`) y Windows del Director (`python`, `Select-String`); ninguna sentencia exclusiva de un entorno; las equivalencias PowerShell de §6.3 son ilustrativas — la verificación oficial es mecánica (`verify_v79.py` / motor).
- La checklist de portabilidad viaja en el paso 8 de la plantilla del script de entrega (`Test-Portabilidad`, C8) y se aplica al empaquetado v7.9.

### 11.2 Reglas operativas de ubicación (BC-13, sesiones 31-32 — vigentes, no requieren código)

1. **Toda entrega del agente** (informe o salida) se hace en `my-project/Download/` (raíz del árbol visible del Director) — enmienda a NH6 ordenada por el Director.
2. **Las pT no se escriben nunca en el disco del Director:** viven en el sandbox del agente, dentro del proyecto `contexto_zai` (canal `_pending_tasks.json` del workspace + módulo único de persistencia v7.9). El disco del Director sólo recibe entregas vía `Download/`.

---

## 12. Evidencia, antecedentes, alternativas descartadas y criterios de cierre (E.11-E.13)

### 12.1 Evidencia (E.11)

- **Ficha congelada:** `estrategia/guardrails/registros/registro_conciliacion_czai_v7.9.yaml` (209 líneas, versión_ficha 1.0, congelada 2026-12-19), SHA256 verificado en sandbox: `4738d378f3058e637755700dfba7b791b0fac4864e43fbb116e447ee2a037002`.
- **Informe de conciliación** (12 secciones): `my-project/Download/informe_conciliacion_post_v7.8.md` — §1 auditoría con file:line; §10 baremo BC-01..BC-13 (citado íntegro en §6 de esta spec); validado por el Director (trace `1a290fd5d23e419d`, 2026-12-19).
- **Worklog:** `contexto_zai/worklog.md` sesiones 28-32 (auditoría, conciliación, ajustes, reglas de ubicación, baremo).
- **Estado del código verificado para esta spec** (2026-12-20): anclajes de §1.3 confirmados por grep/lectura; `scripts/verify_v79.py` no existe aún (F8 lo crea); `PROMPT_RESUMEN` en `worker-cascade/index.ts:292`, `PROMPT_EXTRACT_ALL` en `:324`, canal `_pending_blocks.json` en `:146`, `PORT 8090` en `:151`; daemon `ThreadingHTTPServer` en `index.py:37/:270`, `PORT 8088` en `:47`; los endpoints `/generar-resumen-bloque` y `/generar-extract-bloque` no existen aún (sólo se mencionan en worklog); `_nivel0`, `resuelta_por`, `N3_agente`, `CZAI_PLUGIN` no existen aún en el código.
- **Golden master:** `contexto_zai/scripts/_golden_master_v79/` (MD5_BASELINE.txt con 6 entradas; espejos de 9 archivos v7.8).

### 12.2 Antecedentes (E.12)

v6.17 D3 (reintentos en el bucle del W3, cascada sin reintentos); v6.15 F5 (flag `_ultimo_error_proxy_429`); v6.8.2 F2/S32 (ping al proxy 6×20s contra la carrera de credenciales); v7.0 F2/F3 (`PlatformLLM`, `LLMProvider` + factory por env var); v7.5 D9/F3 (bundle `_pending_tasks.json`); v7.6 F4/F8 (W3 #1/#2 despacho de pT); v7.7.1 T8 (`CicloCriticoEndpoint`, crítico estático); v7.8 T1 (`ThreadingHTTPServer` + `_state_lock`); v6.20 (W3 canónico).

### 12.3 Alternativas descartadas (E.13)

1. **3.2 — Crítico independiente por endpoint:** descartada por el Director (duplicaría el Crítico N veces con riesgo de baremos divergentes, descentraría la orquestación asignada al W3, no reduce el coste LLM y debilita la trazabilidad del rechazo en la pT) → **3.1** Crítico central único vía cascada.
2. **Worker bun genérico en resolución de tareas:** descartado (el Director fijó que el worker no compone prompts ni valida) → ejecutor mecánico N1 con tareas migradas a endpoints.
3. **Completitud de pT por el W3 ("completar desde el catálogo"):** descartada (ajuste del Director, sesión 30) → completitud por el endpoint con su catálogo/baremo.
4. **Re-ciclo de tareas resueltas por el agente en N3:** descartado (pérdida de contexto del agente) → regla N3-terminal.
5. **Reintentos dentro de la cascada:** descartados (cascada estricta) → degeneración secuencial; reintentos en el bucle W3.
6. **Persistencia en memoria/colas en RAM:** descartada → disco único de verdad con escritura atómica.
7. **5º nivel de cascada:** no previsto; el Model Broker materializa el 4º concepto como N0.
8. **Unificación de persistencia sin módulo nuevo (editar in situ ambos escritores):** descartada → módulo único nuevo `pending_tasks.py` (NH22: API encapsulada, un solo punto de escritura).

### 12.4 Criterios de cierre de la implementación (la I no se da por terminada hasta cumplir TODOS)

1. V1 `py_compile` exit 0 en los 5 archivos Python del grafo (§6.3).
2. V2 `verify_v79.py` → 13/13 test PASS (umbral cero).
3. V3 motor: ficha 33/33 criterios verdes con `--hash-ficha` (SHA256 íntegro).
4. V6 regresión: MD5 de los archivos no tocados idénticos al golden master; los tocados diffan limpio contra el espejo.
5. Barrido de retirados §6.4 → 0 hits en todos los patrones.
6. Veredicto APROBADO del Crítico subagente independiente (GH-17) contra esta spec.
7. Empaquetado completo con `MANIFIESTO_ENTREGA.txt` íntegro (`VERSION: 7.9`), entrega por `my-project/Download/` (BC-13.1), worklog actualizado (append-only).

### 12.5 Regla del Gauntlet (vigente)

- Sin test que pase, no hay PASS (NH27): cada criterio BC-XX.k y C-XX.k exige su evidencia mecánica real con timestamp.
- Umbral cero: un solo FAIL bloquea el empaquetado (I.3.a) y dispara iteración autónoma — máximo 5 (MAX_ITER); agotadas, informe de TODAS las iteraciones una a una y escalado al Director.
- Lo no simulable en el sandbox (conexión real al endpoint MB cuando exista; Gauntlet runtime completo) queda señalado y pasa al Director en Windows (I.3.b) — el agente no claima PASS de runtime que no ejecutó (NH25/limitación `no_automatizable` vigente).
- Contraste final mecánico (GH-16): el motor contrasta la solución contra la ficha congelada; no hay zip si el contraste no da verde por sí mismo.

### 12.6 Nota de trazabilidad DCEPI de esta spec

Elemento E del ciclo v7.9 emitido por el subagente Actuador (modo skill, dcepi.md §1.1 punto 3): entrada (a) 13 factores E.1-E.13 respondidos (mapa §1.5); entrada (b) ideas conciliadas absorbidas íntegras (§3-§5, ficha citada con SHA256); entrada (c) forma prescrita aplicada (NH18/NH21/NH22/NH23/NH29, factor 6 con lista explícita §8); entrada (d) construcción acumulada absorbida (§2); baremo (e) demostrado (§6, cobertura 33/33 + 42/42, sin criterio huérfano). Siguiente elemento: P (subagente secuencial) — el plan ordena F1-F8 y asigna cada criterio a fase (GH-13/GH-19).

---

## 13. Enmienda R1 de la ficha congelada (aditiva, P11 — eslabón corregido, misma versión)

Durante la intervención I-b, el Actuador declaró el hallazgo C1-a: escritoras legacy directas de `_pending_tasks.json` en `pipeline_auditoria.py` (~347-359) y `pipeline_archivos.py` (~415-428, ~530, ~1006-1007), pre-existentes de la v7.8 y omitidas en el grafo de la ficha. La garantía H4 CONCILIADA POR EL DIRECTOR (informe de conciliación §7.4, garantía 1) es el módulo único de escritura de pT **para TODO el ciclo de vida**; el grafo congelado era defectuoso (error de redacción de la ficha, no de la conciliación). Enmienda aplicada antes del Crítico (2026-12-20):

1. `pipeline_auditoria.py` y `pipeline_archivos.py` incorporados al grafo (delegación quirúrgica de sus escritoras en `PendingTasksStore` — intervención I-c).
2. Criterio de ausencia `_persistir_pending_task_en_disco` en `pipeline_cascada.py` sustituido por la intención real del plan F1.a: presencia `alta_compat` (delegación demostrable) + `test_bc11_wrapper_sin_escritura_directa` (el cuerpo del wrapper no escribe directamente). La intención conciliada (cero lógica de escritura de pT fuera del módulo único) queda intacta y más precisa.
3. Ficha re-firmada. SHA256 congelado ORIGINAL (citado en §5/§9/§12): `4738d378f3058e637755700dfba7b791b0fac4864e43fbb116e447ee2a037002`. SHA256 TRAS ENMIENDA R1 (vigente para el Gauntlet): `fdef4b95bb8fe8bd24a50fc70ec1ad63a1763ba7f9b049b10b96fee7d71d07b4`.

Los criterios de la ficha tabulados en §5 quedan vigentes salvo las dos precisiones anteriores; la cobertura 13/13 y el baremo BC-01..BC-13 no cambian.
