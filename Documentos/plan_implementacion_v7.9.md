# Plan v7.9 — Orden de intervención en dos intervenciones secuenciales (I-a → I-b), fases F1-F8 con cobertura completa de la ficha congelada y del baremo BC, grafo declarado antes de tocar y verificación dual por fase

**Versión:** 7.9
**Fecha:** 2026-12-20
**Estado:** Plan emitido por el subagente Actuador del elemento P (protocolo DCEPI modo skill, `estrategia/agent-context/dcepi.md` §6 y §1.1; Task ID 2, ciclo v7.9, secuencial tras la E — Task ID 1). Documento SOLO de planificación: no modifica código ni ningún otro archivo. El Director NO valida el plan (dcepi.md §6): el orden ya está priorizado por su modo de invocación (§0); este plan lo declara, asigna cada criterio a UNA fase con su archivo, fija las zonas quirúrgicas y cierra cada fase con su verificación (NH27). Pasa a valoración del Crítico subagente independiente (GH-17) con Gauntlet de elemento (NH27).
**Spec respondida:** `Documentos/spec_implementacion_v7.9.md` (691 líneas, 12 secciones). Este plan RESPONDE a esa spec fase por fase (dcepi.md §6): respeta sus nomenclaturas F1-F8 (§5.0) y V1-V6 (§6.3), su tabla de alcance de 15 archivos (§7) y su grafo secuencial (§9.1.5); no introduce requisitos nuevos ni re-descompone nada.
**Contrato (fase C cerrada y congelada):** ficha `estrategia/guardrails/registros/registro_conciliacion_czai_v7.9.yaml` (13 ítems C-01..C-13 = 33 criterios de catálogo; SHA256 `4738d378f3058e637755700dfba7b791b0fac4864e43fbb116e447ee2a037002`) + baremo BC-01..BC-13 (42 criterios) del informe de conciliación §10, citado íntegro en spec §6. Fuentes: `my-project/Download/informe_conciliacion_post_v7.8.md` y `my-project/Download/informe_requisitos_model_broker.md` (contrato N0 — única fuente, ningún agente lo re-define).
**Intervención de la I (orden del Director):** DOS intervenciones SECUENCIALES — **I-a** (cascada+plugins+worker+H3: fases F2, F3, F6, F7 y la parte de F1 que toca `pipeline_cascada`, con creación del módulo pT como prerrequisito) e **I-b** (módulo pT integrado con W3 + W3 orquestador + crítico central + N3-terminal lado bucle: resto de F1, F4, F5). F8 cierra el ciclo tras I-b. Sincronización y puerta de entrada a I-b: §2.
**Worklog:** sesiones 28-32 (auditoría + conciliación); la fase P se registra en nueva sesión al entrar a I (append-only NH20, marcadores `<!-- sesión: N -->`).
**Heurísticas aplicadas:** NH18 (parche quirúrgico), NH21 (sin hardcoding), NH22 (OOP cuando aplique), NH23 (solo lo pedido), NH27 (cada fase con su verificación), NH28 (modo skill), NH29 (portabilidad dual por fase), NH2 (nada se entrega sin prueba).

---

## 0. Prioridad del orden — ya fijada por el Director (dcepi.md §6)

El Director no valida el plan; en P **solo prioriza el orden** según su estrategia de trabajo. Esa priorización ya está dada por su orden de invocación de la skill (modo skill, §1.1 punto 3): la I se ejecuta en **I-a → I-b**, y **F8** cierra tras I-b. Este plan declara ese orden, no lo re-prioriza. La autorización de ejecución ocurre al entrar a I (sin autorización, no se toca nada).

---

## 1. Grafo de intervención declarado ANTES de tocar (dcepi.md §1.1 punto 3; P4 v1.9; GH-13/GH-19)

### 1.1 Universo cerrado — los 15 archivos del grafo de la ficha (GH-19: nada fuera del grafo)

| # | Archivo (relativo a la raíz `my-project/`) | Clasificación | Fase | Intervención | Cambio previsto |
|---|---|---|---|---|---|
| 1 | `contexto_zai/pending_tasks.py` | **NUEVO** | F1 | **I-a** (creación) + **I-b** (integración W3) | Módulo único de persistencia de pT: esquema v2.0, `CAMPOS_OBLIGATORIOS`, validación al nacer, escritura atómica tmp+`os.replace`, lock ligero, API encapsulada (NH22) |
| 2 | `contexto_zai/config.py` | MODIFICADO | F2 | **I-a** | Configuración de plugins de plataforma (`CZAI_PLUGIN`, entrada del plugin MB: base_url/auth/modelos/timeout/paths), cadena de niveles y valores configurables (NH21) |
| 3 | `contexto_zai/pipeline_cascada.py` | MODIFICADO | F2, F6, F7 + F1 (delegación) | **I-a** | `_nivel0` MB + cadena configurable por plugins + degeneración secuencial + `resuelta_por`; N3-terminal (1526-1645); H3 (1029-1180); retirada de `_persistir_pending_task_en_disco` (170); rewiring `_nivel1_worker_bun` (1229-1355) a `POST /generate` — N2 (1357-1524) sin cambios funcionales |
| 4 | `contexto_zai/mini-services/worker-cascade/index.ts` | MODIFICADO | F3 | **I-a** | Ejecutor mecánico: `POST /generate` en 8090; prompts de tarea migrados fuera; canal `_pending_blocks.json`/`_responses/` propio retirado; cola/backoff/cache/LLMProvider intactos |
| 5 | `contexto_zai/mini-services/worker-cascade/cli.ts` | MODIFICADO | F3 | **I-a** | Idem index.ts (modo de invocación por cola de prompts compuestos); barrido de cadenas muertas en docstrings |
| 6 | `contexto_zai/mini-services/pipeline-daemon/index.py` | MODIFICADO | F4 | **I-b** | Endpoints `/generar-resumen-bloque` y `/generar-extract-bloque` con catálogo, baremo y pre-filtro estático propio; completitud por endpoint; llamadas LLM solo vía cascada |
| 7 | `contexto_zai/pipeline_w3.py` | MODIFICADO | F5 + F1 (delegación) | **I-b** | W3 orquestador (pasos 1-3); invocación por campo `endpoint`; `TIPO_A_ENDPOINT_MODULO` (1978) relegada a catálogo de creación; `CicloCriticoEndpoint` (2112-2261) → crítico LLM vía cascada con `baremo_aplicado`; rechazo persiste `porque_rechazada`+`iteracion`; orden de resolución; retirada de `_crear_pending_task` (1546) |
| 8 | `contexto_zai/scripts/verify_v79.py` | **NUEVO** | F8 | **cierre (tras I-b)** | Baremo mecánico: 13 `test_bc*` + verificación de criterios de catálogo |
| 9 | `contexto_zai/update_czai.ps1` | MODIFICADO (entrega/verificación) | F8 | **cierre** | Sentencias de verificación estática v7.9 para el Director (réplica de los criterios de catálogo) |
| 10 | `contexto_zai/MANIFIESTO_ENTREGA.txt` | REGENERADO (entrega) | F8 | **cierre** | SHA256 por archivo + `VERSION: 7.9` |
| 11 | `contexto_zai/1-LEER-PRIMERO.txt` | MODIFICADO (entrega) | F8 | **cierre** | Instrucciones de actualización v7.9 |
| 12 | `contexto_zai/worklog.md` | MODIFICADO (append-only, NH20) | F8 (registro por intervención) | **por intervención** | Registro de sesiones de P/I; C-13.k1 verificada en F8 |
| 13 | `contexto_zai/Documentos/spec_implementacion_v7.9.md` | DOCUMENTO (emitido por la E) | — | **sin intervención en I** | Criterio C-13.k2 (inventario=1) ya satisfecho; F8 lo verifica |
| 14 | `contexto_zai/Documentos/plan_implementacion_v7.9.md` | DOCUMENTO (este, fase P) | — | **sin intervención en I** | Este plan |
| 15 | `contexto_zai/pipeline.py` | EN GRAFO — **sin intervención funcional prevista** | — | **sin intervención** | Reservado a verificación/contraste (V6 espejo); cualquier cambio funcional aquí exigiría re-conciliación |

**INTOCABLES (todo lo demás):** en particular `pipeline_archivos.py`, `pipeline_auditoria.py`, `pipeline_d7.py`, `models.py`, `generation/*.py`, `processing/*.py`, `process/orchestrator.py`, los artefactos 00-03 y los símbolos protegidos del §8 de la spec (§1.3 de este plan).

### 1.2 Orden secuencial de módulos (P4 v1.9 — maestro y troceado por intervención)

**Orden maestro** (spec §9.1.5, se declara aquí ANTES de tocar y se respeta en ambas intervenciones):

```
golden master verificado (I.1)
  → pending_tasks.py            (F1.a — creación; I-a)
  → config.py                   (F2; I-a)
  → pipeline_cascada.py         (F2, F6, F7 + F1.a delegación :170; I-a)
  → worker-cascade/index.ts + cli.ts  (F3; I-a)
  ── PUERTA DE SINCRONIZACIÓN I-a → I-b (§2: S1-S6) ──
  → mini-services/pipeline-daemon/index.py  (F4; I-b)
  → pipeline_w3.py              (F1.b delegación :1546 + F5; I-b)
  ── PUERTA DE CIERRE I-b (§2: S1'-S6') ──
  → scripts/verify_v79.py       (F8; cierre)
  → entrega (update_czai.ps1, MANIFIESTO_ENTREGA.txt, 1-LEER-PRIMERO.txt, worklog; F8)
```

**Troceado por intervención:**

- **I-a — cascada+plugins+worker+H3:** F1.a (creación de `pending_tasks.py` + delegación/retirada en `pipeline_cascada.py:170`) → F2 (`config.py` + `pipeline_cascada.py`) → F6 (`pipeline_cascada.py:1526-1645`) → F7 (`pipeline_cascada.py:1029-1180`) → F3 (`worker-cascade/index.ts` + `cli.ts`). La creación del módulo pT se asigna a I-a porque (i) la delegación de `pipeline_cascada.py:170` la exige (F1 no puede retirar un escritor sin el módulo que lo absorbe) y (ii) la puerta de entrada a I-b exige el módulo importable (§2, S1 — contrato del Director).
- **I-b — módulo pT+W3 orquestador+crítico central+N3-terminal (lado bucle):** F4 (`pipeline-daemon/index.py`) → F1.b (retirada de `_crear_pending_task` en `pipeline_w3.py:1546` + consumo del helper de orden del módulo) → F5 (`pipeline_w3.py:1978-2099` y `2112-2261`). El "N3-terminal" citado para I-b es su **garantía de bucle**: las pT resueltas con `resuelta_por=N3_agente` (persistidas por F6 en I-a) NO re-entran al despacho del W3 — se materializa y verifica en F5 (BC-09.1 lado bucle). La fase F6 (cascada) permanece en I-a según la lista explícita de fases de esa intervención.
- **F8 — baremo mecánico + documentación + entrega:** tras I-b (los 13 tests exigen F4 y F5 en sitio; el grafo coloca `verify_v79.py` después de `pipeline_w3.py`).

**Reglas del grafo:** intervención quirúrgica — nada fuera del grafo (GH-19); el código existente no se rompe (regresión verde, V6); cada fase cierra con su verificación (NH27) antes de abrir la siguiente; dentro de `pipeline_cascada.py` y `pipeline_w3.py` el orden interno de zonas es el de la spec §8.1.

### 1.3 Zonas quirúrgicas (spec §8.1) y símbolos protegidos (factor 6) — matriz de respeto

Las 9 zonas de intervención quirúrgica de la spec §8.1 son las ÚNICAS zonas tocables. **Este plan no asigna NINGÚN cambio a símbolos protegidos:**

| Símbolo/infraestructura protegida (spec §8) | Ubicación | Fases que NO la tocan y cómo lo garantizan |
|---|---|---|
| `CicloW3._ciclo_w3` | `pipeline_w3.py:751-889` | F1.b/F5: el orden de resolución se consume en la zona de despacho 1978-2099 y en el helper del módulo único — nunca dentro de `_ciclo_w3`; el diff contra espejo no debe contener hunks en 751-889 |
| `_validar_resumen_w3` | `pipeline_w3.py` | Intacto (F5 no redefine validadores: el pre-filtro estático barato vive en el endpoint, F4) |
| `_validar_resumen_critico_subagente` | `pipeline_w3.py` | Intacto (el Crítico central es LLM vía cascada en 2112-2261; no se tocan validadores externos a la zona) |
| `PROMPT_FUSIONADO_W1W2W3` | `pipeline_w3.py:57-89` | Intacto (F5 no lo modifica; grep de identidad + diff) |
| Infraestructura central de la cascada fuera de las zonas §8.1 | `pipeline_cascada.py` | F2/F6/F7 operan SOLO en 170, 1029-1180, 1229-1355, 1357-1524 (solo cableado), 1526-1645; diff contra espejo con hunks restringidos a esas zonas |
| Camino N2 completo (`_nivel2_proxy_zai` y afines) | `pipeline_cascada.py:1357-1524` | F2: SOLO cableado (invocado tras N1); timeout, `ThreadPoolExecutor`, 429-polling (15s + 1 reintento) y flag `_ultimo_error_proxy_429` intactos (BC-06.1) — el identificador histórico con "zai" NO se renombra (NH23 + factor 6; ver nota de precisión en §3.2) |
| Infraestructura del worker (cola secuencial delay 5s, backoff [2,4,8,16,32,64]s, cache por hash, modelo dual, health server 8090, ping proxy 6×20s) | `worker-cascade/index.ts` | F3: solo migración de prompts/canal + exposición `POST /generate`; infraestructura INTACTA (BC-04.4) |
| `LLMProvider` + factory por env var (v7.0 F3) | `worker-cascade/index.ts:128-141` | Intacta (F3) — transporte configurable |
| `MAX_ITER_W3` y `CicloCriticoEndpoint.MAX_ITER` (semántica de reintentos en el bucle W3; la cascada no reintenta, invariante I-1) | `pipeline_w3.py` | F5 conserva la semántica; los reintentos viven en el bucle del W3 con feedback |
| Regla de hierro 00-03 y sus validadores de módulo | módulos de generación | Intactos (ninguna fase los toca; I-3) |
| `ThreadingHTTPServer` + `_state_lock`, `PORT 8088` | `pipeline-daemon/index.py:37/:47/:270` | F4 no los modifica (v7.8 T1 vigente) |
| `ejecutar_subagente_generacion` (fuera de zonas quirúrgicas declaradas) | `pipeline_w3.py:431-605` | Intacto en F1.b/F5 (no está en §8.1) |

---

## 2. Sincronización I-a → I-b (puntos de sincronización explícitos)

**Contrato del Director:** para que I-b empiece deben existir — (1) módulo `pending_tasks.py` importable, (2) N0 activo, (3) worker mecánico. La puerta de entrada a I-b (GH-19/verificación de precondición I.1) es la checklist S1-S6 con umbral cero; un solo FAIL detiene el arranque de I-b.

| # | Punto de sincronización | Evidencia exigida (umbral) | Sentencia sandbox Linux | Sentencia Windows del Director |
|---|---|---|---|---|
| **S1** | **Módulo `pending_tasks.py` importable** (creado en F1.a) | `import pending_tasks` → exit 0 e imprime `OK` | `python3 -I -c "import sys; sys.path.insert(0, 'contexto_zai'); import pending_tasks; print('OK')"` | `python -I -c "import sys; sys.path.insert(0, 'contexto_zai'); import pending_tasks; print('OK')"` (sentencia idéntica salvo el intérprete; rutas con `/` válidas en ambos) |
| **S2** | **N0 activo** (F2 verde): nivel N0 registrado en la cadena configurable, health-check barato operativo, degeneración secuencial sin reintentos; `CZAI_PLUGIN` presente | `_nivel0` ≥1 · `resuelta_por` ≥1 · `z-ai-config` = 0 · `CZAI_PLUGIN` ≥1 · `_ultimo_error_proxy_429` ≥1 · py_compile exit 0 (detalles §3.2) | `rg -n "_nivel0\|resuelta_por" contexto_zai/pipeline_cascada.py` · `rg -n "z-ai-config" contexto_zai/pipeline_cascada.py` · `rg -n "CZAI_PLUGIN" contexto_zai/config.py` | `Select-String -Path contexto_zai\pipeline_cascada.py -Pattern "_nivel0","resuelta_por"` · `Select-String -Path contexto_zai\pipeline_cascada.py -Pattern "z-ai-config"` · `Select-String -Path contexto_zai\config.py -Pattern "CZAI_PLUGIN"` |
| **S3** | **Worker mecánico** (F3 verde): 0 prompts de tarea, 0 canal propio, `/generate` presente, factory intacta | greps = 0 en `index.ts`+`cli.ts` para `PROMPT_RESUMEN\|PROMPT_EXTRACT_ALL\|SYSTEM_PROMPT_HEAVY\|SYSTEM_PROMPT_LIGHT\|_pending_blocks\|_responses`; `/generate` ≥1 en `index.ts`; `createLLMProvider` ≥1 (detalles §3.3) | `rg -n "PROMPT_RESUMEN\|PROMPT_EXTRACT_ALL\|SYSTEM_PROMPT_HEAVY\|SYSTEM_PROMPT_LIGHT\|_pending_blocks\|_responses" contexto_zai/mini-services/worker-cascade/index.ts contexto_zai/mini-services/worker-cascade/cli.ts` · `rg -n "generate" contexto_zai/mini-services/worker-cascade/index.ts` | `Select-String -Path contexto_zai\mini-services\worker-cascade\index.ts,contexto_zai\mini-services\worker-cascade\cli.ts -Pattern "PROMPT_RESUMEN","PROMPT_EXTRACT_ALL","SYSTEM_PROMPT_HEAVY","SYSTEM_PROMPT_LIGHT","_pending_blocks","_responses"` · `Select-String -Path contexto_zai\mini-services\worker-cascade\index.ts -Pattern "generate"` |
| **S4** | H3 honesto (F7) y N3-terminal (F6) estáticos: retornos `(False, "")` en ramas de fallo; `N3_agente` y `baremo_aplicado` en la zona N3 | `N3_agente` ≥1 · `baremo_aplicado` ≥1 en `pipeline_cascada.py` · py_compile exit 0 · diff con hunks solo en 1029-1180 y 1526-1645 (detalles §3.6/§3.7) | `rg -n "N3_agente\|baremo_aplicado" contexto_zai/pipeline_cascada.py` | `Select-String -Path contexto_zai\pipeline_cascada.py -Pattern "N3_agente","baremo_aplicado"` |
| **S5** | **Sin regresión** tras I-a (V6 parcial): MD5 de los 6 archivos del baseline contra `MD5_BASELINE.txt` SOLO para los no tocados por I-a — aquí `pipeline_w3.py` y `mini-services/pipeline-daemon/index.py` deben seguir idénticos; los 3 espejos sin MD5 (`models.py`, `pipeline.py`, `update_czai.ps1`) diff contra espejo → 0 desviaciones | 0 desviaciones (detalles §5.2) | `cd contexto_zai && md5sum -c scripts/_golden_master_v79/MD5_BASELINE.txt` (esperado: FAIL solo en los 3 ya tocados por I-a: `pipeline_cascada.py`, `config.py`, `mini-services/worker-cascade/index.ts`; OK en `pipeline_w3.py` y `mini-services/pipeline-daemon/index.py`) + `diff` de los 3 espejos sin MD5 | `cd contexto_zai; Get-Content scripts\_golden_master_v79\MD5_BASELINE.txt \| ForEach-Object { $h=$_.Substring(0,32).ToLower(); $p=$_.Substring(34); if ((Get-FileHash -Algorithm MD5 $p).Hash.ToLower() -ne $h) { "DIFF $p" } }` (misma expectativa) + `fc` de los 3 espejos |
| **S6** | **Estado intermedio controlado declarado:** entre I-a e I-b NO se ejecuta el pipeline ni el daemon contra datos reales; el productor de RESUMEN de bloques queda transitoriamente sin destino (el worker ya no procesa bloques; los endpoints llegan en F4/I-b) — la compatibilidad del canal de bloques se restablece en F4 y se verifica en F8 (BC-05.3) | Declaración en worklog de la sesión de I-a (append-only) | — (conductual) | — |

**Puerta de cierre de I-b (antes de F8):** S1'-S6' = mismas verificaciones con expectativas invertidas — `pipeline_w3.py` y `mini-services/pipeline-daemon/index.py` ahora tocados (MD5 cambia; diff contra espejo con hunks solo en sus zonas), `_crear_pending_task` = 0, `completitud`/`baremo_aplicado`/`porque_rechazada` ≥1 en `pipeline_w3.py`, endpoints de bloques ≥1 en el daemon, `models.py`/`pipeline.py`/`update_czai.ps1` siguen sin desviaciones, py_compile de los 5 archivos Python del grafo → exit 0.

---

## 3. Fases F1-F8 — detalle quirúrgico, criterios asignados y verificación por fase

### 3.0 Mapa fases → intervención → criterios

| Fase | Intervención | Archivo(s) | Criterios C (ficha) | Criterios BC (baremo) |
|---|---|---|---|---|
| F1 (F1.a / F1.b) | I-a (creación) / I-b (integración W3) | `pending_tasks.py` (NUEVO); delegación en `pipeline_cascada.py:170` y `pipeline_w3.py:1546` | C-10.k1, C-10.k2, C-11.k1, C-11.k2* | BC-08.2*, BC-09.2*, BC-10.1, BC-11.1, BC-11.2, BC-11.3*, BC-11.4*, BC-11.5*, BC-11.6*, BC-13.2* |
| F2 | I-a | `config.py`; `pipeline_cascada.py` | C-01.k1, C-01.k2, C-02.k1, C-02.k2, C-06.k1, C-11.k2* | BC-01.1, BC-01.2, BC-01.3*, BC-01.4*, BC-01.5, BC-02.1, BC-02.2, BC-02.3, BC-03.1*, BC-06.1 |
| F3 | I-a | `worker-cascade/index.ts`, `cli.ts` | C-04.k1, C-04.k2, C-04.k3 | BC-04.1, BC-04.2, BC-04.3, BC-04.4 |
| F4 | I-b | `pipeline-daemon/index.py` | C-05.k1, C-05.k2 | BC-03.1*, BC-05.1, BC-05.2*, BC-05.3*, BC-07.2* |
| F5 | I-b | `pipeline_w3.py` | C-07.k1, C-08.k1, C-08.k2 | BC-03.1*, BC-03.2*, BC-07.1, BC-07.2*, BC-07.3, BC-08.1, BC-08.2*, BC-08.3*, BC-08.4, BC-10.2*, BC-10.3*, BC-10.4*, BC-11.5* |
| F6 | I-a | `pipeline_cascada.py` (1526-1645) | C-09.k1 | BC-09.1*, BC-09.2, BC-09.3 |
| F7 | I-a | `pipeline_cascada.py` (1029-1180) | — (C-12.k1 se satisface aquí; asignada a F8) | BC-12.1, BC-12.2* |
| F8 | cierre (tras I-b) | `scripts/verify_v79.py` (NUEVO), `update_czai.ps1`, `MANIFIESTO_ENTREGA.txt`, `1-LEER-PRIMERO.txt`, `worklog.md`, `Documentos/` | C-01.k3, C-01.k4, C-02.k3, C-03.k1, C-04.k4, C-05.k3, C-06.k2, C-07.k2, C-08.k3, C-09.k2, C-10.k3, C-11.k3, C-12.k1, C-13.k1, C-13.k2† | BC-01.3*, BC-01.4*, BC-03.2*, BC-05.2*, BC-05.3*, BC-07.2*, BC-08.3*, BC-09.1*, BC-10.2*, BC-10.3*, BC-10.4*, BC-11.3*, BC-11.4*, BC-11.5*, BC-11.6*, BC-12.2*, BC-13.1, BC-13.2* |

`*` = criterio compartido entre fases (se satisface en la fase que interviene y se verifica mecánicamente en F8). `†` = C-13.k2 la satisface la E (documento ya existente); F8 la verifica por inventario. Cobertura: 33/33 C + 42/42 BC, cero huérfanos (matriz completa en §4).

---

### 3.1 F1 — Módulo único de persistencia de pT (F1.a en I-a; F1.b en I-b)

- **Objetivo:** UN módulo de escritura de pT para todo el ciclo de vida (C-11), esquema v2.0 con completitud al nacer (C-10) y orden de resolución como API reutilizable.
- **Archivos y anclajes:** `contexto_zai/pending_tasks.py` (NUEVO); retirada/delegación de `_persistir_pending_task_en_disco` (`pipeline_cascada.py:170`, zona quirúrgica §8.1 — I-a); retirada/delegación de `_crear_pending_task` (`pipeline_w3.py:1546`, zona quirúrgica §8.1 — I-b).
- **Cambios quirúrgicos F1.a (I-a):**
  1. Módulo nuevo con API encapsulada (NH22): clase única de tienda de pT (p. ej. `PendingTasksStore`) con operaciones de **alta validada** (pT incompleta al nacer → error y NO se persiste), **transición de estado persistida inmediatamente** (`pendiente→en_progreso→rechazada→resuelta/fallida`), **lectura fresca** (cada pasada del W3 lee `_pending_tasks.json` del disco — disco único de verdad, I-4), **orden de resolución** (helper: ascendente por `orden` canónico 0:00→1:01→2:02→3:03→10+:bloques, FIFO por `creada_en`, rechazadas primero, agotadas excluidas) y **lock ligero** (`threading.Lock`) para `ThreadingHTTPServer`.
  2. `CAMPOS_OBLIGATORIOS` del esquema v2.0 (spec §4.1): `endpoint`, `orden`, `status`, `iteracion`+`max_iter`, `porque_rechazada`, `feedback_historial`, `baremo_aplicado`, `creada_por/en`, `resuelta_en`, `resuelta_por` — compat con el bundle D9 v7.5 F3 (campos previos no se renombran ni eliminan, I-11).
  3. Escritura atómica: fichero temporal + `os.replace` (elimina los "JSON corrupto, se reinicia").
  4. NH21: ruta de `_pending_tasks.json`, umbrales y constantes arriba del archivo como configuración; **ubicación en el sandbox del proyecto `contexto_zai`, nunca en el disco del Director** (BC-11.6/BC-13.2, I-6). NH29: UTF-8 sin BOM, fin de línea del repo, rutas relativas.
  5. Retirada de `_persistir_pending_task_en_disco` (`pipeline_cascada.py:170`) en favor del módulo: la cascada pasa a persistir vía `pending_tasks.py` (grep del símbolo → 0).
- **Cambios quirúrgicos F1.b (I-b):**
  1. Retirada de `_crear_pending_task` (`pipeline_w3.py:1546`) — la auditoría y el Crítico crean pT vía el módulo único (grep del símbolo → 0; escrituras de `_pending_tasks.json` fuera del módulo → 0 en todo el repo).
  2. Consumo del helper de orden por el despacho del W3 (junto con F5, zona 1978-2099).
- **Factor 6 respetado:** ninguna otra zona de `pipeline_cascada.py`/`pipeline_w3.py` se toca en F1; `_ciclo_w3` no consume el helper (el orden vive en el despacho 1978-2099).
- **Criterios:** C-10.k1 (`CAMPOS_OBLIGATORIOS` ≥1), C-10.k2 (`os.replace` ≥1), C-11.k1 (`atomic` ≥1), C-11.k2* (`_persistir_pending_task_en_disco` = 0 en `pipeline_cascada.py` — parte cascada en I-a, parte w3 en I-b); BC-10.1, BC-11.1, BC-11.2 (propios); BC-08.2* (campo `baremo_aplicado` definido en el esquema), BC-09.2* (persistencia en el mismo acto usada por F6), BC-11.3*, BC-11.4*, BC-11.5*, BC-11.6*, BC-13.2*.
- **Verificación (umbral cero; NH27):**
  - Sintaxis e importabilidad: `python3 -I -m py_compile contexto_zai/pending_tasks.py` → exit 0 · Windows `python -I -m py_compile contexto_zai\pending_tasks.py` · import: sentencia S1 (§2) → exit 0 + `OK`.
  - Presencias: `rg -n "CAMPOS_OBLIGATORIOS|os\.replace|atomic" contexto_zai/pending_tasks.py` → ≥1 cada patrón · Windows `Select-String -Path contexto_zai\pending_tasks.py -Pattern "CAMPOS_OBLIGATORIOS","os.replace","atomic"`.
  - Ausencias (tras F1 completa, cierre de I-b): `rg -n "_persistir_pending_task_en_disco" contexto_zai/pipeline_cascada.py` → 0 y `rg -n "def _crear_pending_task" contexto_zai/pipeline_w3.py` → 0 · Windows `Select-String`. **Umbral interino tras I-a** (evita falso FAIL): `_crear_pending_task` aún =1 en `pipeline_w3.py` (se retira en I-b).
  - Escrituras fuera del módulo: `rg -ln "_pending_tasks.json" contexto_zai --glob '!pending_tasks.py'` revisado en el diff (umbral definitivo mecánico: `test_bc11_persistencia_atomica`, F8).
  - NH29: BOM ausente — `head -c 3 contexto_zai/pending_tasks.py | od -An -tx1` ≠ `ef bb bf` · Windows `[System.IO.File]::ReadAllBytes("contexto_zai\pending_tasks.py")[0..2]`.
  - Definitivo: `test_bc11_persistencia_atomica` + `test_bc10_orden_rechazadas` (F8).

### 3.2 F2 — Cascada N0→N1→N2→N3 con degeneración secuencial y agnosticismo por plugins (I-a)

- **Objetivo:** N0 (Model Broker) como primer nivel plugin, cadena configurable, degeneración secuencial sin reintentos, registro de `resuelta_por`, agnosticismo de plataforma; rewiring del transporte N1.
- **Archivos y anclajes:** `contexto_zai/config.py` (bloque de plugins; referencia `WORKER_BUN_DIR` en `:310`); `contexto_zai/pipeline_cascada.py` — zonas quirúrgicas §8.1: `1029-1180` (cableado N0 + H3, esta última con F7), `1229-1355` (`_nivel1_worker_bun` → `POST /generate`, conservando lanzamiento/health/monitorización), `1357-1524` (N2, SOLO cableado), `:170` (F1.a).
- **Cambios quirúrgicos:**
  1. `config.py`: registro de plugins declarado por configuración `CZAI_PLUGIN` (entrada del plugin MB: base_url/auth/modelos/timeout/paths según `informe_requisitos_model_broker.md`; semillas vigentes: `PlatformLLM` v7.0 F2 y factory por env var v7.0 F3 del worker); niveles de la cadena y valores configurables (NH21). Añadir/quitar un plugin = sólo configuración (BC-02.3).
  2. `pipeline_cascada.py`: cadena como **lista configurable de niveles N0..N3 con handler por nivel**, construida desde la configuración (no constantes — BC-01.1). Nuevo `_nivel0` (C-01.k1): invocación SOLO tras health-check barato `GET /health` sin cuota; sin health OK → degenera sin llamar (BC-01.2); errores interpretables (no responde, 503, 429 sostenido, timeout, contenido vacío) → degeneración secuencial **sin reintentos dentro de la cascada** (cascada estricta I-1; los reintentos viven en el bucle del W3). Log secuencial de niveles sin saltos.
  3. `resuelta_por` (C-01.k2): la pT resuelta registra el nivel resolutor `N0_mb|N1_worker|N2_proxy|N3_agente` (campo definido en F1, persistido vía módulo único — BC-01.5).
  4. Limpieza de acoplamiento: `z-ai-config` → 0 en la ruta de ejecución (C-02.k1); 0 nombres de plataforma por nombre fuera de la capa plugins/config (BC-02.1).
  5. Rewiring N1 (`1229-1355`): transporte al ejecutor mecánico `POST /generate` del worker; N2 (`1357-1524`) pasa a invocarse tras N1 — **sólo cableado** (BC-06.1): timeout, `ThreadPoolExecutor`, 429-polling (15s + 1 reintento) y flag `_ultimo_error_proxy_429` intactos.
- **Nota de precisión BC-02.1 (sin re-abrir lo conciliado):** identificadores históricos con "zai" en el nombre (`_nivel2_proxy_zai`, `_proxy_zai_disponible`) NO se renombran — están dentro del camino N2 protegido (factor 6/BC-06.1) y renombrarlos violaría NH23. El barrido operable de "nombres de plataforma" se acota a los patrones literales de la ficha congelada (C-02.k1 `z-ai-config` → 0) y a URLs/credenciales de plataforma hardcodeadas en la ruta de ejecución; el patrón exacto lo fija `test_bc02_agnosticismo` (F8).
- **Factor 6 respetado:** infraestructura central de la cascada fuera de las 4 zonas listada INTACTA; N2 sin cambios funcionales; `CascadaAccesoLLM._ultimo_error_proxy_429` (v6.15 F5) intacto.
- **Criterios:** C-01.k1 (`_nivel0` ≥1), C-01.k2 (`resuelta_por` ≥1), C-02.k1 (`z-ai-config` = 0), C-02.k2 (`CZAI_PLUGIN` ≥1), C-06.k1 (`_ultimo_error_proxy_429` ≥1 — se conserva), C-11.k2* (parte cascada); BC-01.1, BC-01.2, BC-01.5, BC-02.1, BC-02.2, BC-02.3, BC-06.1 (propios), BC-01.3*, BC-01.4*, BC-03.1* (compartidos — simulados/estáticos definitivos en F8).
- **Verificación (umbral cero):**
  - Presencias/ausencias: `rg -n "_nivel0|resuelta_por|_ultimo_error_proxy_429" contexto_zai/pipeline_cascada.py` → ≥1 cada patrón; `rg -n "z-ai-config" contexto_zai/pipeline_cascada.py` → 0; `rg -n "CZAI_PLUGIN" contexto_zai/config.py` → ≥1 · Windows: `Select-String` con los mismos patrones (V4/V5 de spec §6.3).
  - Sintaxis: `python3 -I -m py_compile contexto_zai/pipeline_cascada.py contexto_zai/config.py` → exit 0 · Windows `python -I -m py_compile ...` con `\`.
  - Diff contra espejo: hunks SOLO en 170, 1029-1180, 1229-1355, 1357-1524 (cableado) — la verificación mecánica definitiva de N2 es `test_bc06_n2_sin_cambios` (F8).
  - Simulados de fase (si el entorno los permite sin daemon en background — si no, quedan señalados para F8/Director, `no_automatizable`): orden del log N0→N1→N2→N3 con MB ausente; con stub MB 200 (marcado como desarrollo, NH25) resolución en N0 con 0 llamadas a N1/N2/N3.
  - NH29: sentencias duales arriba; sin rutas absolutas ni nombres de plataforma nuevos en código de ejecución.
  - Definitivo: `test_bc01_degeneracion_secuencial`, `test_bc01_n0_stub_resuelve_en_n0`, `test_bc02_agnosticismo`, `test_bc06_n2_sin_cambios` (F8).

### 3.3 F3 — Worker bun = ejecutor mecánico N1 (I-a)

- **Objetivo:** el worker deja de ser especializado en bloques: prompt compuesto entra (`POST /generate` en el health server 8090), texto sale; prompts de tarea y canal propio migran fuera.
- **Archivos y anclajes:** `contexto_zai/mini-services/worker-cascade/index.ts` — `PROMPT_RESUMEN` en `:292`, `PROMPT_EXTRACT_ALL` en `:324`, `SYSTEM_PROMPT_HEAVY` en `:283`, `SYSTEM_PROMPT_LIGHT` en `:285`, canal `PENDING_BLOCKS_FILE` en `:146` y `RESPONSES_DIR` (`_responses`) en `:147`, bloque de exports en `:618-626` (incluye `PENDING_BLOCKS_FILE`, `SYSTEM_PROMPT_HEAVY/LIGHT`, `PROMPT_RESUMEN/EXTRACT_ALL` — las cadenas muertas también se barren), `PORT = 8090` en `:151`, factory `createLLMProvider` en `:128-141`; `contexto_zai/mini-services/worker-cascade/cli.ts` — menciones de `_pending_blocks.json`/`_responses/` en docstrings `:14/:32/:47`.
- **Cambios quirúrgicos:**
  1. Migración de prompts: `PROMPT_RESUMEN`, `PROMPT_EXTRACT_ALL`, `SYSTEM_PROMPT_HEAVY/LIGHT` salen del worker → destino: endpoints de bloques del daemon (`/generar-resumen-bloque`, `/generar-extract-bloque`, F4/I-b). Sin cadenas muertas ni en comentarios/docstrings (grep → 0, C-04.k1/BC-04.1).
  2. Retirada del canal propio: el worker deja de leer/escribir `_pending_blocks.json` y `_responses/` (grep → 0, C-04.k2/BC-04.2); el bloque de exports `:618-626` se limpia en consecuencia.
  3. Interfaz de ejecutor: `POST /generate` en el health server 8090 (C-04.k3/BC-04.3) — sin composición ni validación en el worker.
  4. `cli.ts`: modo de invocación por cola de prompts compuestos (prompt_in → texto_out); barrido de docstrings con referencias al canal antiguo.
  5. **INTACTO (factor 6):** cola secuencial con delay 5s anti-429, backoff exponencial [2,4,8,16,32,64]s, cache de respuestas por hash, modelo dual (`CZAI_MODEL_HEAVY/LIGHT`), health server 8090, ping al proxy con reintentos 6×20s, `LLMProvider` + factory por env var (`:128-141`) — transporte configurable por plugin (BC-04.4).
- **Factor 6 respetado:** ningún cambio en la infraestructura interna listada; solo transporte/entrada-salida.
- **Criterios:** C-04.k1, C-04.k2, C-04.k3 (propios); BC-04.1, BC-04.2, BC-04.3, BC-04.4 (propios).
- **Verificación (umbral cero):**
  - Ausencias: `rg -n "PROMPT_RESUMEN|PROMPT_EXTRACT_ALL|SYSTEM_PROMPT_HEAVY|SYSTEM_PROMPT_LIGHT|_pending_blocks|_responses" contexto_zai/mini-services/worker-cascade/index.ts contexto_zai/mini-services/worker-cascade/cli.ts` → **0 hits** · Windows: `Select-String -Path contexto_zai\mini-services\worker-cascade\index.ts,contexto_zai\mini-services\worker-cascade\cli.ts -Pattern "PROMPT_RESUMEN","PROMPT_EXTRACT_ALL","SYSTEM_PROMPT_HEAVY","SYSTEM_PROMPT_LIGHT","_pending_blocks","_responses"` → 0.
  - Presencias: `rg -n "generate" contexto_zai/mini-services/worker-cascade/index.ts` → ≥1; `rg -n "createLLMProvider" ...` → ≥1 · Windows `Select-String` equivalentes.
  - Diff contra espejo (`scripts/_golden_master_v79/index.ts`, `cli.ts`): hunks restringidos a prompts/canal/exports/entrada; 0 cambios en cola/backoff/cache/provider/health (inspección de diff; definitivo mecánico en F8: `test_bc04_worker_mecanico`).
  - Sintaxis TS: sólo si el entorno dispone de `bun`/`tsc` (`bun build --no-bundle` o `npx tsc --noEmit`); si no está disponible → señalado `no_automatizable` y pasa al Gauntlet runtime del Director (I.3.b). En sandbox la verificación de fase es estática (greps + diff).
  - NH29: los archivos conservan su fin de línea vigente (I-12); sin rutas absolutas nuevas.
  - Definitivo: `test_bc04_worker_mecanico` (F8).

### 3.4 F4 — Endpoints de bloques del daemon (I-b)

- **Objetivo:** migrar las antiguas tareas W1/W2 del worker a endpoints del daemon con catálogo, baremo y pre-filtro estático propio (nomenclatura final FIJADA por la spec §3.6.4).
- **Archivos y anclajes:** `contexto_zai/mini-services/pipeline-daemon/index.py` — `ThreadingHTTPServer` en `:37/:270`, `PORT = 8088` en `:47`, endpoints existentes `/generar-estado|indice|decisiones|objetivo` (+aliases) en `:153/:223/:239`.
- **Cambios quirúrgicos:**
  1. Nuevos endpoints **`/generar-resumen-bloque`** y **`/generar-extract-bloque`** en el patrón `TIPO_A_ENDPOINT_MODULO` (C-05.k1, C-05.k2): cada uno con su **catálogo**, su **baremo** (viaja como `baremo_aplicado` en la pT) y su **pre-filtro estático barato** propio (longitud, secciones, prohibidos — BC-08.1: el pre-filtro queda en el endpoint).
  2. Los prompts migrados del worker (F3) aterrizan aquí (constructores de prompt + `SYSTEM_PROMPT_HEAVY/LIGHT`).
  3. Completitud por endpoint (BC-07.2): pT incompleta entregada al endpoint → el endpoint la devuelve completa (su catálogo, su baremo) y la pT cumplimentada se persiste **vía el módulo único** (`pending_tasks.py`, ya existente desde I-a).
  4. Única puerta LLM: todas las llamadas LLM del daemon recorren la cascada (BC-03.1, parte daemon); 0 llamadas directas a proxy/modelos fuera de la cadena.
  5. POST con bloque real produce respuesta vía cascada (con MB ausente degenera como hoy); resultado físicamente verificable (RESUMEN:/extract escrito donde el flujo lo espera — compatibilidad del canal de bloques, BC-05.3).
- **Factor 6 respetado:** `ThreadingHTTPServer`, `_state_lock`, `PORT 8088` y los endpoints existentes intactos; la lógica de los demás endpoints no se modifica (NH18/NH23).
- **Interfaz F4↔F5:** F4 crea los endpoints; F5 los registra en el catálogo de creación (`TIPO_A_ENDPOINT_MODULO`, `pipeline_w3.py:1978`) y los consume — el registro de los endpoints nuevos en el catálogo se asigna a F5 para respetar la tabla de alcance por archivo de la spec §7 (F4 = daemon; F5 = `pipeline_w3.py`).
- **Criterios:** C-05.k1, C-05.k2 (propios); BC-05.1 (propio — lado daemon), BC-03.1*, BC-05.2*, BC-05.3*, BC-07.2* (compartidos).
- **Verificación (umbral cero):**
  - Presencias: `rg -n "generar-resumen-bloque|generar-extract-bloque" contexto_zai/mini-services/pipeline-daemon/index.py` → ≥1 cada patrón · Windows `Select-String` → ≥1.
  - Integridad v7.8: `rg -n "ThreadingHTTPServer" ...` ≥1 (0 hits de `HTTPServer` bare tras strip); `PORT = 8088` intacto.
  - Sintaxis: `python3 -I -m py_compile contexto_zai/mini-services/pipeline-daemon/index.py` → exit 0 · Windows `python -I -m py_compile ...`.
  - Simulado (si el entorno lo permite; si no → F8/Director): POST con bloque real → respuesta vía cascada; JSON antes/después de la pT cumplimentada (BC-07.2).
  - Definitivo: `test_bc05_endpoints_bloques`, `test_bc07_completitud_endpoint` (F8).
  - NH29: sentencias duales; sin hardcoding de URLs/puertos nuevos (configurables, NH21).

### 3.5 F5 — Ciclo W3 orquestador + Crítico central único vía cascada (+F1.b) (I-b)

- **Objetivo:** el ciclo W3 orquesta la resolución completa de una pT: completitud por endpoint, invocación por campo `endpoint`, un único Crítico LLM vía cascada con el baremo del endpoint, rechazo persistido con iteración, orden de resolución.
- **Archivos y anclajes:** `contexto_zai/pipeline_w3.py` — zonas quirúrgicas §8.1: `1978-2099` (despacho W3 #1/#2; `TIPO_A_ENDPOINT_MODULO` en `:1978`), `2112-2261` (`CicloCriticoEndpoint`, clase en `:2184`), `:1546` (F1.b retirada de `_crear_pending_task`).
- **Cambios quirúrgicos:**
  1. **Paso 1 — completitud:** el paso 1 del W3 verifica completitud y **delega la cumplimentación al endpoint declarado en la pT** (cada endpoint tiene su catálogo y su baremo); el W3 NO inventa campos ni completa por su cuenta (grep → 0 se define en `test_bc07_completitud_endpoint`, F8); la pT cumplimentada se persiste (C-07.k1/BC-07.1).
  2. **Paso 2 — invocación por campo `endpoint`:** el campo `endpoint` de la pT es la fuente de la invocación en runtime; `TIPO_A_ENDPOINT_MODULO` queda **relegada a catálogo de creación** para la auditoría (no despacho en runtime) y registra los endpoints nuevos de F4 (BC-07.3, BC-05.1 lado catálogo).
  3. **Paso 3 — Crítico central único (conciliación 3.1):** `CicloCriticoEndpoint` (`2112-2261`) evoluciona de crítico estático a **crítico LLM llamado vía cascada**, aplicando el objeto `baremo_aplicado` que viaja como dato en la pT (no un baremo propio — BC-08.1/BC-08.2). Si pasa → pT `resuelta` (+ `resuelta_por` del nivel resolutor) y persistida. Si rechaza → la pT se actualiza con `porque_rechazada` (entregado por el Crítico) **junto al número de iteración** y se persiste en el mismo ciclo vía el módulo único; si `iteracion < max_iter` re-invoca el endpoint con el feedback incluido; si agota → `status=fallida` persistida y no re-entra (C-08.k1, C-08.k2/BC-08.3).
  4. **No existen críticos por endpoint** (BC-08.4): grep de validadores por módulo → sólo pre-filtro estático (endpoint) + crítico central.
  5. **Orden de resolución (BC-10.2/10.3/10.4):** consumo del helper del módulo único (`pending_tasks.py`, F1) en la zona de despacho `1978-2099` — ascendente por `orden` canónico, FIFO por `creada_en`, **rechazadas primero**, agotadas/resueltas excluidas; resolución estrictamente secuencial (el paralelismo interno de N2 se mantiene como detalle de un nivel).
  6. **F1.b** (junto a esta fase, mismo módulo): retirada de `_crear_pending_task` (`:1546`) — creación de pT sólo vía `pending_tasks.py`.
  7. **Garantía de bucle del N3-terminal (cita I-b):** las pT con `resuelta_por=N3_agente` persistidas por F6 NO re-entran al bucle endpoint→Crítico (0 iteraciones adicionales — BC-09.1 lado bucle).
- **Factor 6 respetado:** `_ciclo_w3` (`751-889`), `_validar_resumen_w3`, `_validar_resumen_critico_subagente`, `PROMPT_FUSIONADO_W1W2W3` (`57-89`), `MAX_ITER_W3`/`CicloCriticoEndpoint.MAX_ITER` (semántica de reintentos en el bucle) y `ejecutar_subagente_generacion` (`431-605`) INTACTOS; el Crítico LLM llama a la cascada por su puerta pública (sin tocar sus zonas internas).
- **Criterios:** C-07.k1, C-08.k1, C-08.k2 (propios); BC-07.1, BC-07.3, BC-08.1, BC-08.4 (propios); BC-03.1*, BC-03.2*, BC-07.2*, BC-08.2*, BC-08.3*, BC-10.2*, BC-10.3*, BC-10.4*, BC-11.5* (compartidos).
- **Verificación (umbral cero):**
  - Presencias: `rg -n "completitud|baremo_aplicado|porque_rechazada" contexto_zai/pipeline_w3.py` → ≥1 cada patrón (C-07.k1, C-08.k1, C-08.k2) · Windows `Select-String` equivalente.
  - Ausencia: `rg -n "def _crear_pending_task" contexto_zai/pipeline_w3.py` → 0 (cierre de I-b).
  - Protegidos intactos: `rg -n "def _ciclo_w3|PROMPT_FUSIONADO_W1W2W3|_validar_resumen_w3|_validar_resumen_critico_subagente" contexto_zai/pipeline_w3.py` → presentes, y diff contra espejo SIN hunks en sus zonas; `TIPO_A_ENDPOINT_MODULO` sigue definido (catálogo) con el despacho runtime migrado al campo `endpoint` (inspección de diff; definitivo: `test_bc07_completitud_endpoint`, F8).
  - Sintaxis: `python3 -I -m py_compile contexto_zai/pipeline_w3.py` → exit 0 · Windows `python -I -m py_compile contexto_zai\pipeline_w3.py`.
  - Simulados (si el entorno lo permite; si no → F8/Director): orden con 3 pT (rechazada orden 0, pendiente orden 1, nueva orden 2); rechazo → disco inmediato con `porque_rechazada`+`iteracion`; llamada del Crítico con MB ausente degrada con el mismo log secuencial N0→N3 (BC-03.2).
  - Definitivo: `test_bc07_completitud_endpoint`, `test_bc08_critico_central`, `test_bc10_orden_rechazadas`, `test_bc03_unica_puerta` (F8).

### 3.6 F6 — Regla N3-terminal (I-a)

- **Objetivo:** si la cascada degenera a N3 y el agente resuelve, el resultado se persiste directamente y la pT se marca resuelta con `resuelta_por=N3_agente` SIN re-ciclo (ni endpoint ni Crítico).
- **Archivos y anclajes:** `contexto_zai/pipeline_cascada.py` — zona quirúrgica §8.1 `1526-1645` (`_nivel3_subagentes`).
- **Cambios quirúrgicos:**
  1. Persistencia del resultado del agente **en el mismo acto de resolución**, vía el módulo único (`pending_tasks.py`, creado en F1.a en esta misma intervención) — BC-09.2.
  2. La pT pasa a `resuelta` con `resuelta_por="N3_agente"` (C-09.k1) — sin re-invocar endpoint ni pasar de nuevo por el Crítico (0 iteraciones adicionales).
  3. `baremo_aplicado` viaja en la pT/payload que el agente recibe en N3 (auto-validación por instrucción, sin segunda llamada LLM) — BC-09.3.
  4. Contrato honesto de retorno conservado: ningún objeto en el slot booleano (invariante I-5, enlaza con F7).
  5. El lado bucle de la regla (no re-entrada al despacho) se materializa y verifica en F5 (I-b) — ver §1.2.
- **Factor 6 respetado:** sólo la zona `1526-1645`; el resto de `_nivel3_subagentes` fuera de la intervención no se reestructura (NH18); nada de re-introducir el re-ciclo N3 (decisión del Director, spec §12.3.4).
- **Criterios:** C-09.k1 (`N3_agente` ≥1, propio); BC-09.2, BC-09.3 (propios), BC-09.1* (compartido — simulado definitivo en F8, lado bucle en F5).
- **Verificación (umbral cero):**
  - Presencias: `rg -n "N3_agente|baremo_aplicado" contexto_zai/pipeline_cascada.py` → ≥1 cada patrón · Windows `Select-String` equivalente.
  - Sintaxis: py_compile `pipeline_cascada.py` → exit 0 (dual).
  - Diff contra espejo: hunks solo en `1526-1645`.
  - Definitivo: `test_bc09_n3_terminal` (F8).
  - NH29: sentencias duales; sin valores hardcodeados (estado y baremo viajan en la pT).

### 3.7 F7 — Corrección H3: contrato de retorno honesto (I-a)

- **Objetivo:** `procesar_tarea_generacion` retorna `(False, "")` en TODAS sus ramas de fallo y nunca un objeto en el slot booleano (aprobado por el Director: "lo arreglamos").
- **Archivos y anclajes:** `contexto_zai/pipeline_cascada.py` — zona quirúrgica §8.1 `1029-1180` (`procesar_tarea_generacion`; docstring declara `(False, "")`, hoy no cumplido).
- **Cambios quirúrgicos:**
  1. Corrección funcional de TODAS las ramas de fallo → retorno `(False, "")` honesto; desaparición por construcción en v7.9 (la cascada persiste la pT vía el módulo único y devuelve el booleano honesto).
  2. El llamador actual (que además chequea contenido vacío) queda operativo sin cambios (spec §10.1); BC-12.2 verifica al llamador en condiciones de fallo (F8).
  3. py_compile PASS.
- **Factor 6 respetado:** la zona `1029-1180` es la declarada; el cableado N0 de esta misma zona lo ejecuta F2 (coordinación intra-zona: F2 y F7 editan la misma función en la misma intervención I-a — orden interno: F2 cableado → F7 contrato de retorno, un solo diff limpio).
- **Criterios:** BC-12.1 (propio); BC-12.2* (compartido — simulado definitivo en F8). C-12.k1 se satisface aquí y su test mecánico vive en F8 (asignación de la spec §5.12).
- **Verificación (umbral cero):**
  - Sintaxis: py_compile → exit 0 (dual).
  - Estática de fase: revisión del diff (hunks solo en `1029-1180`); inspección de que ningún `return` de la función coloca un objeto en el slot booleano.
  - Definitivo: `test_bc12_h3_contrato_honesto` (F8) — estático (ramas) + simulado (llamada con MB/worker/proxy ausentes → booleano False honesto).
  - NH29: sentencias duales.

### 3.8 F8 — Baremo mecánico, documentación y entrega (cierre, tras I-b)

- **Objetivo:** el baremo v7.9 ejecutado mecánicamente (umbral cero), documentación y entrega completa por `my-project/Download/` (BC-13.1).
- **Archivos y anclajes:** `contexto_zai/scripts/verify_v79.py` (NUEVO — no existe hoy, evidencia spec §12.1); `contexto_zai/update_czai.ps1` (plantilla v1.1, sentencias estáticas en su bloque de funcionamiento — hoy réplica v7.8); `contexto_zai/MANIFIESTO_ENTREGA.txt` (regenerado); `contexto_zai/1-LEER-PRIMERO.txt`; `contexto_zai/worklog.md`; `Documentos/spec_implementacion_v7.9.md` (inventario, C-13.k2) y `Documentos/plan_implementacion_v7.9.md` (este).
- **Cambios:**
  1. `verify_v79.py` — 13 funciones de test, una por elemento simulable (spec §6.2): `test_bc01_degeneracion_secuencial`, `test_bc01_n0_stub_resuelve_en_n0`, `test_bc02_agnosticismo`, `test_bc03_unica_puerta`, `test_bc04_worker_mecanico`, `test_bc05_endpoints_bloques`, `test_bc06_n2_sin_cambios`, `test_bc07_completitud_endpoint`, `test_bc08_critico_central`, `test_bc09_n3_terminal`, `test_bc10_orden_rechazadas`, `test_bc11_persistencia_atomica`, `test_bc12_h3_contrato_honesto` + verificación de los criterios de catálogo de la ficha. Requisitos de construcción (NH21/NH22/NH29): módulo Python 3 de biblioteca estándar (sin dependencias externas), constantes de configuración arriba, clases/funciones encapsuladas, **rutas relativas a su propia ubicación** (sin dependencia del cwd), salida con timestamp y veredicto por test, exit 0 sólo si TODOS pasan. Los mocks (stub N0 compatible OpenAI) marcados como desarrollo, nunca validación de runtime (NH25).
  2. `update_czai.ps1`: sentencias de verificación estática v7.9 para el Director (réplica de los criterios de catálogo), sin reducir ni alterar la plantilla (dcepi.md I.3.a — sustitución de marcadores y ampliación declarada).
  3. `MANIFIESTO_ENTREGA.txt` regenerado (umbral cero; `VERSION: 7.9`); `1-LEER-PRIMERO.txt` con instrucciones v7.9; worklog con la sesión de cierre (append-only, presencia `my-project/Download` — C-13.k1).
  4. Entrega del paquete por `my-project/Download/` (BC-13.1); las pT nunca fuera del sandbox (BC-13.2/BC-11.6).
- **Criterios:** C-01.k3, C-01.k4, C-02.k3, C-03.k1, C-04.k4, C-05.k3, C-06.k2, C-07.k2, C-08.k3, C-09.k2, C-10.k3, C-11.k3, C-12.k1, C-13.k1 (propios) + C-13.k2† (verificación de inventario; satisfecha por la E); BC-13.1 (propio) + los 17 compartidos que aquí se verifican mecánicamente (§4.2).
- **Verificación (umbral cero):** V1-V6 completas (§5.1), barrido de retirados §5.3 → 0 hits, Gauntlet completo (§5.4). Lo no simulable (conexión real al endpoint MB cuando exista; Gauntlet runtime completo) queda señalado y pasa al Director en Windows (I.3.b) — el agente no claima PASS de runtime que no ejecutó (NH25).

---

## 4. Matriz de cobertura completa (33 criterios C + 42 criterios BC — cero huérfanos, verificable por grep)

### 4.1 Ficha congelada C-01..C-13 (33 criterios de catálogo — valores verbatim de la ficha)

| Criterio | Tipo | Objetivo | Patrón | Esperado | Fase | Archivo |
|---|---|---|---|---|---|---|
| C-01.k1 | presencia | contexto_zai/pipeline_cascada.py | `_nivel0` | 1 | F2 | pipeline_cascada.py |
| C-01.k2 | presencia | contexto_zai/pipeline_cascada.py | `resuelta_por` | 1 | F2 | pipeline_cascada.py |
| C-01.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc01_degeneracion_secuencial` | 1 | F8 | scripts/verify_v79.py |
| C-01.k4 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc01_n0_stub_resuelve_en_n0` | 1 | F8 | scripts/verify_v79.py |
| C-02.k1 | ausencia | contexto_zai/pipeline_cascada.py | `z-ai-config` | 0 | F2 | pipeline_cascada.py |
| C-02.k2 | presencia | contexto_zai/config.py | `CZAI_PLUGIN` | 1 | F2 | config.py |
| C-02.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc02_agnosticismo` | 1 | F8 | scripts/verify_v79.py |
| C-03.k1 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc03_unica_puerta` | 1 | F8 (la satisfacen F2+F4+F5) | scripts/verify_v79.py |
| C-04.k1 | ausencia | mini-services/worker-cascade/index.ts | `PROMPT_RESUMEN` | 0 | F3 | worker-cascade/index.ts |
| C-04.k2 | ausencia | mini-services/worker-cascade/index.ts | `_pending_blocks` | 0 | F3 | worker-cascade/index.ts |
| C-04.k3 | presencia | mini-services/worker-cascade/index.ts | `/generate` | 1 | F3 | worker-cascade/index.ts |
| C-04.k4 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc04_worker_mecanico` | 1 | F8 | scripts/verify_v79.py |
| C-05.k1 | presencia | mini-services/pipeline-daemon/index.py | `generar-resumen-bloque` | 1 | F4 | pipeline-daemon/index.py |
| C-05.k2 | presencia | mini-services/pipeline-daemon/index.py | `generar-extract-bloque` | 1 | F4 | pipeline-daemon/index.py |
| C-05.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc05_endpoints_bloques` | 1 | F8 | scripts/verify_v79.py |
| C-06.k1 | presencia | contexto_zai/pipeline_cascada.py | `_ultimo_error_proxy_429` | 1 | F2 (se conserva — factor 6) | pipeline_cascada.py |
| C-06.k2 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc06_n2_sin_cambios` | 1 | F8 | scripts/verify_v79.py |
| C-07.k1 | presencia | contexto_zai/pipeline_w3.py | `completitud` | 1 | F5 | pipeline_w3.py |
| C-07.k2 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc07_completitud_endpoint` | 1 | F8 | scripts/verify_v79.py |
| C-08.k1 | presencia | contexto_zai/pipeline_w3.py | `baremo_aplicado` | 1 | F5 (campo definido en F1) | pipeline_w3.py |
| C-08.k2 | presencia | contexto_zai/pipeline_w3.py | `porque_rechazada` | 1 | F5 | pipeline_w3.py |
| C-08.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc08_critico_central` | 1 | F8 | scripts/verify_v79.py |
| C-09.k1 | presencia | contexto_zai/pipeline_cascada.py | `N3_agente` | 1 | F6 | pipeline_cascada.py |
| C-09.k2 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc09_n3_terminal` | 1 | F8 | scripts/verify_v79.py |
| C-10.k1 | presencia | contexto_zai/pending_tasks.py | `CAMPOS_OBLIGATORIOS` | 1 | F1 | pending_tasks.py |
| C-10.k2 | presencia | contexto_zai/pending_tasks.py | `os.replace` | 1 | F1 | pending_tasks.py |
| C-10.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc10_orden_rechazadas` | 1 | F8 | scripts/verify_v79.py |
| C-11.k1 | presencia | contexto_zai/pending_tasks.py | `atomic` | 1 | F1 | pending_tasks.py |
| C-11.k2 | ausencia | contexto_zai/pipeline_cascada.py | `_persistir_pending_task_en_disco` | 0 | F1+F2 (unificación; parte w3 en I-b con F1.b/F5) | pipeline_cascada.py |
| C-11.k3 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc11_persistencia_atomica` | 1 | F8 | scripts/verify_v79.py |
| C-12.k1 | test_existente | contexto_zai/scripts/verify_v79.py | `test_bc12_h3_contrato_honesto` | 1 | F8 (la satisface F7) | scripts/verify_v79.py |
| C-13.k1 | presencia | contexto_zai/worklog.md | `my-project/Download` | 1 | F8 (registro de sesión) | worklog.md |
| C-13.k2 | inventario | contexto_zai/Documentos | `spec_implementacion_v7.9.md` | 1 | E (satisfecho) — verificado en F8 | Documentos/spec_implementacion_v7.9.md |

### 4.2 Baremo BC-01..BC-13 (42 criterios — modo y archivo de la spec §6)

| Criterio | Modo | Fase(s) | Archivo(s) |
|---|---|---|---|
| BC-01.1 | estática | F2 | pipeline_cascada.py + config.py |
| BC-01.2 | estática | F2 | pipeline_cascada.py |
| BC-01.3 | simulada | F2+F8 | pipeline_cascada.py; verify_v79.py |
| BC-01.4 | simulada | F2+F8 | pipeline_cascada.py; verify_v79.py |
| BC-01.5 | estática | F2 (+F1 campo) | pipeline_cascada.py + pending_tasks.py |
| BC-02.1 | estática | F2 | pipeline_cascada.py; pipeline-daemon/index.py |
| BC-02.2 | estática | F2 | config.py (`CZAI_PLUGIN`) |
| BC-02.3 | estática | F2 | config.py + pipeline_cascada.py |
| BC-03.1 | estática | F2+F4+F5 | pipeline_cascada.py; pipeline-daemon/index.py; pipeline_w3.py; worker-cascade/*.ts |
| BC-03.2 | simulada | F5+F8 | pipeline_w3.py; verify_v79.py |
| BC-04.1 | estática | F3 | worker-cascade/index.ts, cli.ts |
| BC-04.2 | estática | F3 | worker-cascade/index.ts, cli.ts |
| BC-04.3 | estática | F3 | worker-cascade/index.ts |
| BC-04.4 | estática | F3 | worker-cascade/index.ts (`createLLMProvider`, 128-141) |
| BC-05.1 | estática | F4 (+F5 catálogo) | pipeline-daemon/index.py; pipeline_w3.py (catálogo) |
| BC-05.2 | simulada | F4+F8 | pipeline-daemon/index.py; verify_v79.py |
| BC-05.3 | simulada | F4+F8 | pipeline-daemon/index.py; verify_v79.py |
| BC-06.1 | estática | F2 | pipeline_cascada.py |
| BC-07.1 | estática | F5 | pipeline_w3.py |
| BC-07.2 | simulada | F4+F5+F8 | pipeline-daemon/index.py; pipeline_w3.py; verify_v79.py |
| BC-07.3 | estática | F5 | pipeline_w3.py (1978-2099) |
| BC-08.1 | estática | F5 (pre-filtro en F4) | pipeline_w3.py; pipeline-daemon/index.py |
| BC-08.2 | estática | F1+F5 | pending_tasks.py; pipeline_w3.py |
| BC-08.3 | simulada | F5+F8 | pipeline_w3.py; pending_tasks.py; verify_v79.py |
| BC-08.4 | estática | F5 | pipeline_w3.py; pipeline-daemon/index.py |
| BC-09.1 | simulada | F6+F8 (lado bucle en F5) | pipeline_cascada.py (1526-1645); pipeline_w3.py; verify_v79.py |
| BC-09.2 | estática | F6 (+F1) | pipeline_cascada.py; pending_tasks.py |
| BC-09.3 | estática | F6 | pipeline_cascada.py |
| BC-10.1 | estática | F1 | pending_tasks.py |
| BC-10.2 | simulada | F5+F8 | pipeline_w3.py; verify_v79.py |
| BC-10.3 | simulada | F5+F8 | pipeline_w3.py; pending_tasks.py; verify_v79.py |
| BC-10.4 | simulada | F5+F8 | pipeline_w3.py; pending_tasks.py; verify_v79.py |
| BC-11.1 | estática | F1 | pending_tasks.py; pipeline_cascada.py; pipeline_w3.py |
| BC-11.2 | estática | F1 | pending_tasks.py |
| BC-11.3 | simulada | F1+F8 | pending_tasks.py; verify_v79.py |
| BC-11.4 | simulada | F1+F8 | pending_tasks.py; verify_v79.py |
| BC-11.5 | simulada | F1+F5+F8 | pending_tasks.py; pipeline_w3.py; verify_v79.py |
| BC-11.6 | operativa | F1+F8 | pending_tasks.py (ubicación sandbox); regla BC-13 |
| BC-12.1 | estática | F7 | pipeline_cascada.py |
| BC-12.2 | simulada | F7+F8 | pipeline_cascada.py; verify_v79.py |
| BC-13.1 | operativa | F8 | worklog.md (registro); conducta de entrega |
| BC-13.2 | operativa | F1+F8 | pending_tasks.py (ubicación sandbox); conducta |

### 4.3 Conteo por fase (propios = únicos de la fase; compartidos = también asignados a otra)

| Fase | Intervención | C propios | C compartidos | BC propios | BC compartidos |
|---|---|---|---|---|---|
| F1 | I-a (creación) + I-b (integración) | 3 (C-10.k1, C-10.k2, C-11.k1) | 1 (C-11.k2) | 3 (BC-10.1, BC-11.1, BC-11.2) | 7 (BC-08.2, BC-09.2, BC-11.3, BC-11.4, BC-11.5, BC-11.6, BC-13.2) |
| F2 | I-a | 5 (C-01.k1, C-01.k2, C-02.k1, C-02.k2, C-06.k1) | 1 (C-11.k2) | 7 (BC-01.1, BC-01.2, BC-01.5, BC-02.1, BC-02.2, BC-02.3, BC-06.1) | 3 (BC-01.3, BC-01.4, BC-03.1) |
| F3 | I-a | 3 (C-04.k1, C-04.k2, C-04.k3) | 0 | 4 (BC-04.1..BC-04.4) | 0 |
| F4 | I-b | 2 (C-05.k1, C-05.k2) | 0 | 1 (BC-05.1) | 4 (BC-03.1, BC-05.2, BC-05.3, BC-07.2) |
| F5 | I-b | 3 (C-07.k1, C-08.k1, C-08.k2) | 0 | 4 (BC-07.1, BC-07.3, BC-08.1, BC-08.4) | 9 (BC-03.1, BC-03.2, BC-07.2, BC-08.2, BC-08.3, BC-10.2, BC-10.3, BC-10.4, BC-11.5) |
| F6 | I-a | 1 (C-09.k1) | 0 | 2 (BC-09.2, BC-09.3) | 1 (BC-09.1) |
| F7 | I-a | 0 (C-12.k1 se satisface aquí; asignada a F8) | 0 | 1 (BC-12.1) | 1 (BC-12.2) |
| F8 | cierre | 15 (C-01.k3, C-01.k4, C-02.k3, C-03.k1, C-04.k4, C-05.k3, C-06.k2, C-07.k2, C-08.k3, C-09.k2, C-10.k3, C-11.k3, C-12.k1, C-13.k1, C-13.k2†) | 0 | 1 (BC-13.1) | 17 (BC-01.3, BC-01.4, BC-03.2, BC-05.2, BC-05.3, BC-07.2, BC-08.3, BC-09.1, BC-10.2, BC-10.3, BC-10.4, BC-11.3, BC-11.4, BC-11.5, BC-11.6, BC-12.2, BC-13.2) |
| **Total** | | **33 únicos** (C-11.k2 compartido F1-F2; C-13.k2 satisfecha en E) | | **42 únicos** | |

---

## 5. Verificación global, golden master y Gauntlet

### 5.1 Sentencias oficiales V1-V6 (spec §6.3 — duales, umbral cero; la oficial es V2/V3, V4-V6 son de regresión y spot-check)

| # | Verificación | Sandbox Linux | Windows del Director | Umbral |
|---|---|---|---|---|
| V1 | Sintaxis Python | `python3 -I -m py_compile contexto_zai/pipeline_cascada.py contexto_zai/pipeline_w3.py contexto_zai/pending_tasks.py contexto_zai/config.py contexto_zai/mini-services/pipeline-daemon/index.py` | `python -I -m py_compile contexto_zai\pipeline_cascada.py contexto_zai\pipeline_w3.py contexto_zai\pending_tasks.py contexto_zai\config.py contexto_zai\mini-services\pipeline-daemon\index.py` | exit 0 |
| V2 | Baremo mecánico v7.9 | `python3 -I contexto_zai/scripts/verify_v79.py` | `python -I contexto_zai\scripts\verify_v79.py` | 13/13 test PASS |
| V3 | Criterios de catálogo de la ficha (motor) | carga de la ficha por el motor con `--hash-ficha` (fail-closed) | idem (mismo motor) | 33/33 verdes |
| V4 | Ausencias puntuales | `rg -n "PROMPT_RESUMEN|_pending_blocks" contexto_zai/mini-services/worker-cascade/index.ts` | `Select-String -Path contexto_zai\mini-services\worker-cascade\index.ts -Pattern "PROMPT_RESUMEN|_pending_blocks"` | 0 hits |
| V5 | Presencias puntuales | `rg -n "_nivel0|resuelta_por|N3_agente" contexto_zai/pipeline_cascada.py` | `Select-String -Path contexto_zai\pipeline_cascada.py -Pattern "_nivel0|resuelta_por|N3_agente"` | ≥1 hit cada patrón |
| V6 | Regresión de golden master | `md5sum` de los archivos no tocados del grafo vs. `MD5_BASELINE.txt` | `Get-FileHash -Algorithm MD5` | MD5 idénticos (0 desviaciones en no tocados) |

### 5.2 Golden master (`contexto_zai/scripts/_golden_master_v79/`) — procedimiento por intervención (incluye la nota de la E sobre los 3 espejos sin MD5)

- **Contenido:** `MD5_BASELINE.txt` con **6 entradas MD5** (`pipeline_cascada.py`, `pipeline_w3.py`, `config.py`, `mini-services/worker-cascade/index.ts`, `mini-services/pipeline-daemon/index.py`, `mini-services/worker-cascade/cli.ts`) y **9 espejos** de archivos operativos v7.8. **Nota de la E absorbida por este plan:** `models.py`, `pipeline.py` y `update_czai.ps1` están espejados pero SIN entrada MD5 en el baseline — la V6 los cubre **por diff contra espejo** (verificado hoy: el baseline contiene exactamente 6 líneas).
- **Pre-intervención (I.1, antes de I-a):** `cd contexto_zai && md5sum -c scripts/_golden_master_v79/MD5_BASELINE.txt` → 6/6 OK · Windows: `cd contexto_zai; Get-Content scripts\_golden_master_v79\MD5_BASELINE.txt | ForEach-Object { $h=$_.Substring(0,32).ToLower(); $p=$_.Substring(34); if ((Get-FileHash -Algorithm MD5 $p).Hash.ToLower() -ne $h) { "DIFF $p" } }` → sin salida DIFF.
- **Tras cada intervención:** los archivos NO tocados por esa intervención conservan su MD5 de base; los tocados se diffan contra el espejo y los hunks deben quedar restringidos a sus zonas quirúrgicas §8.1. Los 3 espejos sin MD5: `diff` → 0 desviaciones SIEMPRE para `models.py` y `pipeline.py` (no se tocan); `update_czai.ps1` → 0 desviaciones hasta F8 (en F8 el diff debe contener SOLO las adiciones v7.9 declaradas). Linux: `diff contexto_zai/models.py contexto_zai/scripts/_golden_master_v79/models.py && diff contexto_zai/pipeline.py contexto_zai/scripts/_golden_master_v79/pipeline.py && diff contexto_zai/update_czai.ps1 contexto_zai/scripts/_golden_master_v79/update_czai.ps1 && echo SIN_DESVIACIONES` · Windows: `fc contexto_zai\models.py contexto_zai\scripts\_golden_master_v79\models.py` (y análogos) → "no differences encountered".
- **Cierre (F8):** V6 completa — 0 desviaciones en no tocados; tocados con diff limpio y acotado.

### 5.3 Barrido de retirados (spec §6.4 — 0 coincidencias literales exigidas, ejecutado en F8)

`P14` y `_enriquecer_bloques_post_run` en `pipeline.py`; `HTTPServer` bare en el daemon (tras strip de `ThreadingHTTPServer`); `PROMPT_RESUMEN`, `PROMPT_EXTRACT_ALL`, `SYSTEM_PROMPT_HEAVY`, `SYSTEM_PROMPT_LIGHT` y `_pending_blocks` en `worker-cascade/index.ts`+`cli.ts` (incluye comentarios/docstrings — cadenas muertas); `z-ai-config` en `pipeline_cascada.py`; `_persistir_pending_task_en_disco` tras unificación; escrituras directas de `_pending_tasks.json` fuera de `pending_tasks.py`; notación DCEPI distinta de D→C→E→P→I. Verificación dual con `rg` / `Select-String` según patrón y archivo (§6.4 de la spec).

### 5.4 Gauntlet y criterios de cierre de la I (spec §12.4-§12.5 — el plan los declara, la I los ejecuta)

1. V1 exit 0 en los 5 archivos Python del grafo; 2. V2 13/13 PASS (umbral cero); 3. V3 motor ficha 33/33 con `--hash-ficha` (SHA256 íntegro); 4. V6 sin desviaciones en no tocados; 5. barrido §5.3 → 0 hits; 6. veredicto APROBADO del Crítico subagente independiente (GH-17) contra la spec; 7. empaquetado íntegro (`VERSION: 7.9`), entrega por `my-project/Download/` (BC-13.1), worklog append-only. Un solo FAIL bloquea el empaquetado y dispara iteración autónoma (máximo 5, MAX_ITER; agotadas, informe de TODAS las iteraciones una a una y escalado al Director). Cada fase de este plan produce su verificación antes de abrir la siguiente (NH27).

---

## 6. Reglas permanentes aplicadas (criterios técnicos del Director — dcepi.md §6)

| Regla | Cómo se cumple en este plan |
|---|---|
| NH18 (quirúrgico) | Cada fase declara sus zonas file:line (§3) restringidas a las 9 zonas §8.1 de la spec; diffs acotados y verificados contra espejo |
| NH21 (sin hardcoding) | `CZAI_PLUGIN`, env vars, `config.py`, constantes arriba de cada archivo nuevo; endpoints/puertos/niveles/umbrales configurables (I-8); verify_v79.py con constantes arriba |
| NH22 (OOP) | Módulo único de pT con API encapsulada (clase única); Crítico central como pieza única reutilizable; sin lógica procedural duplicada (I-9) |
| NH23 (solo lo pedido) | Nada fuera del grafo de 15 archivos (GH-19); identificadores históricos protegidos no se renombran (§3.2 nota de precisión); `pipeline.py` sin intervención funcional |
| NH27 (verificación por fase) | Cada fase cierra con verificación dual y umbral cero antes de abrir la siguiente; puertas S1-S6/S1'-S6' entre intervenciones |
| NH28 (modo skill) | Este plan es el elemento P del ciclo secuencial E (Task 1) → P (Task 2) → I (Task 3); el orden lo prioriza el Director (§0) |
| NH29 (portabilidad dual) | Sentencias duales en §2/§3/§5; rutas relativas a la raíz `my-project/`; UTF-8 sin BOM; fines de línea vigentes por archivo (I-12); verify_v79.py resuelve rutas relativas a su ubicación; checklist de portabilidad en el paso 8 del script de entrega (Test-Portabilidad, C8) |
| Factor 6 (protección) | Matriz §1.3: cero cambios asignados a símbolos protegidos; zonas quirúrgicas exclusivas; infraestructura worker/cascada/N2/validadores intacta |
| NH25 (datos reales) | Stubs (N0 compatible OpenAI) marcados como desarrollo; lo no simulable pasa al Director (`no_automatizable`) sin claim de PASS |

---

## 7. Trazabilidad DCEPI de este plan

Elemento P del ciclo v7.9 emitido por el subagente Actuador (modo skill, dcepi.md §1.1 punto 3, Task ID 2): entrada (a) subelementos §6 respondidos — el plan responde a la spec fase por fase (§3), asigna cada criterio a UNA fase con su archivo (§4, cobertura completa sin exigir linealidad), y declara el grafo de intervención ANTES de tocar (§1, GH-13/GH-19); entrada (b) ideas conciliadas absorbidas íntegras — ficha congelada citada (§4.1) y baremo BC íntegro (§4.2); entrada (c) forma prescrita aplicada — grafo antes de tocar, factor 6 con matriz §1.3, NH18/NH21/NH22/NH23/NH27/NH28/NH29 (§6); entrada (d) construcción acumulada absorbida — spec v7.9 (fases F1-F8, tabla de alcance 15 archivos, grafo §9.1.5, golden master con la nota de los 3 espejos sin MD5 absorbida en §5.2), informe de conciliación §10, plan v7.8 como plantilla de estilo; baremo (e) demostrado — §4 (33/33 C + 42/42 BC, cero huérfanos), §2 (sincronización I-a→I-b), §5 (verificación dual). Siguiente elemento: I (Task ID 3) bajo el orden I-a → I-b de §1.2 con las puertas de sincronización de §2.

## 8. Hallazgos y precisiones para re-conciliación (declarados, NO implementados)

1. **BC-02.1 vs identificadores históricos con "zai":** un barrido literal de "nombres de plataforma" sobre `pipeline_cascada.py` tocaría símbolos del camino N2 protegido (`_nivel2_proxy_zai`, `_proxy_zai_disponible`), contradiciendo BC-06.1/factor 6. Resolución conservadora declarada en §3.2: el barrido operable se acota a los patrones literales de la ficha congelada (`z-ai-config` → 0, C-02.k1) y a URLs/credenciales hardcodeadas; el patrón exacto lo fija `test_bc02_agnosticismo` en F8. Si el Director quiere renombrar esos identificadores, exige re-conciliación (NH23).
2. **"N3-terminal" citado para I-b:** la lista explícita de fases de I-a incluye F6; la mención de I-b se interpreta como su garantía de bucle (no re-entrada al despacho), materializada en F5 (§1.2, §3.5.7). Declarado aquí para trazabilidad.
3. **F1 fraccionado I-a/I-b:** la puerta de entrada a I-b exige `pending_tasks.py` importable (contrato del Director), y la delegación de `pipeline_cascada.py:170` en I-a exige el módulo creado → la creación del módulo se asigna a I-a (F1.a) y su integración W3 a I-b (F1.b). La nomenclatura F1-F8 de la spec se conserva íntegra (una fase, dos tramos).
4. **Canal de bloques entre I-a e I-b:** F3 (I-a) retira el productor de RESUMEN del worker antes de que F4 (I-b) cree los endpoints — estado intermedio controlado S6 (§2): no se ejecuta el pipeline contra datos reales entre ambas intervenciones. Si se deseara continuidad absoluta entre intervenciones, exigiría re-ordenar F3/F4 en el grafo (no conciliado; se mantiene el orden del Director).
