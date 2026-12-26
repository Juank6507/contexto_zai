<!-- Ubicacion: Documentos/plan_ciclo_R1_R5_v8.0.md
     Proyecto: contexto_zai. Ciclo: R1-R5. Elemento: P del DCEPI (dcepi.md §1.1, modo skill v1.7/v2.0).
     Responde a: Documentos/spec_ciclo_R1_R5_v8.0.md (aprobada; ficha re-congelada 1, SHA
     11255f36bf5b7b8d900c3f4fc633b80790987591cd64988584614ab86b500f3b). Conciliacion CERRADA
     y CONGELADA (ficha C-01..C-09). Baremo: download/baremo_conciliacion_contexto_zai_R1-R5_v1.0.md.
     Reglas: NH1-NH29, guardrails GH-12/GH-13 (citacion de criterios en fases, cobertura
     completa sin linealidad), GH-19 (grafo ANTES de tocar), NH29 P1-P6, NH25 datos reales,
     NH5 sin commit/push. El Director NO valida el plan; en P solo prioriza el orden.
-->

# PLAN DEL CICLO R1-R5 — contexto_zai (v8.0)

## 0. Orden de fases (fase técnica del agente; cada fase nace con su verificación)

F0 Precondiciones → F1 Golden master → F2 Credencial del proyecto (C-01) → F3 Plano de control + botonera (C-04/C-05) → F4 Daemon quirúrgico (C-04/C-05) → F5 Espejo sandbox-src → F6 Motor guardrails EN EL PROYECTO → F7 Tests y regresión → F8 Gauntlet + veredictos + evidencias + puerta.

## 1. FASE F0 — Precondiciones (sin ellas no se empieza; I.1)

Qué se hace: verificación mecánica del estado de entrada.

| # | Verificación umbral cero | Esperado |
|---|---|---|
| F0.1 | `python3` lee `_encendido.json`: `veredicto=="VERDE"` y `fecha_iso` < 24 h | GH-20 fresco |
| F0.2 | `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:3000/` | 200 |
| F0.3 | Estado físico daemon 8088 / worker 8090 por HTTP real | asentado (S43: ON) |
| F0.4 | `sha256sum` ficha == SHA re-congelación vigente | True (fail-closed E2) |
| F0.5 | `git status --porcelain` | solo `worklog.md` |
| F0.6 | Lanzadores oficiales presentes | `.encendido/lanzar_{daemon,worker}.sh` |

## 2. FASE F1 — Golden master (I.1, snapshot de regresión)

Qué se hace: copia snapshot de TODOS los archivos que la I va a modificar a `scripts/_golden_master_v80/` (misma estructura relativa): `config.py`, `client/credential_manager.py`, `mini-services/pipeline-daemon/index.py`, `.gitignore`, y los czai del árbol vivo (`src/app/api/czai/recibir-jwt/route.ts`, `src/app/api/czai/jwt-status/route.ts`, `src/components/czai/czai-bridge.tsx`) + respaldo del espejo viejo (`sandbox-src/api/czai/*`, `sandbox-src/lib/czai/*`, `sandbox-src/components/czai/czai-bridge.tsx`).

Verificación: `sha256sum` por archivo copiado == `sha256sum` del original en el momento de la copia (registro en `scripts/_golden_master_v80/MD5_BASELINE.txt` con SHA256 y timestamps).

## 3. FASE F2 — Credencial del proyecto (C-01) · criterios C-01.1, C-01.2

Archivos: `config.py` (MODIFICADO — adición pura), `client/credential_manager.py` (MODIFICADO v3.6→v3.7), `src/app/api/czai/recibir-jwt/route.ts` + `src/app/api/czai/jwt-status/route.ts` (MODIFICADOS, árbol vivo), `.gitignore` (MODIFICADO — adición `.czai/`).

1. `config.py`: `PROJECT_CREDENTIALS_FILE` proyectada desde `__file__` hacia `<proyecto>/.czai/credentials.json` (portable, NH21; deletions=0).
2. `credential_manager.py` v3.7: lectura en CASCADA proyecto→home; `save_jwt` escribe AMBAS sedes (0600); `needs_jwt(relaxed=True POR DEFECTO)` SIN llamada HTTP (existencia + formato de 3 segmentos); `strict=True` conserva la conducta v3.6 (HTTP por chequeo); `estado()` → {ausente|guardada|invalida}; `delete_jwt` borra TODAS las sedes; `get_email` en cascada. La relajada NO exige coincidencia con el chat activo.
3. Rutas TS espejo: `recibir-jwt` escribe doble sede; `jwt-status` lee la cascada indicando la FUENTE (proyecto|home) con validación relajada.

Verificación de fase (umbral cero): `py_compile` de ambos .py; `python3 config.py` (validación interna PASS); `python3 client/credential_manager.py` (tests internos PASS); grep `PROJECT_CREDENTIALS_FILE` ≥1 en `config.py`; grep `relaxed` ≥1 en `credential_manager.py`; `stat -c "%a"` de sedes tras escritura real → 600.

## 4. FASE F3 — Plano de control + botonera (C-04/C-05/C-06) · criterios C-04.1, C-04.2, C-05.1

Archivos NUEVOS (árbol vivo): `src/lib/czai/control-plane.ts`, `src/app/api/czai/control/status/route.ts`, `src/app/api/czai/control/set/route.ts`; MODIFICADO: `src/components/czai/czai-bridge.tsx` (tarjeta "Plano de control").

1. `.czai/plano_control.json` (dentro del proyecto, gitignored) = ÚNICA fuente del DESEADO; siembra por código si no existe con los defaults R4 por estado físico: `devserver: ON`; `proxy: OFF`; `worker: OFF`; `daemon: OFF`. 4 elementos SIN N3.
2. `GET /api/czai/control/status`: disponibilidad MEDIDA EN CADA LECTURA por HTTP real (devserver 3000 GET /; worker 8090 /health; daemon 8088 /health; proxy sigue al dev server — SIN estados declarados) + deseado + reconciliando + registro de evidencia de las últimas operaciones.
3. `POST /api/czai/control/set`: GATE — pedir daemon ON auto-enciende proxy+worker CON VERIFICACIÓN de health; si el dev server está OFF y se pide daemon ON → RECHAZO 409 CON MOTIVO (NUNCA auto-encendido del dev server); lanzamiento REUTILIZANDO `.encendido/lanzar_*.sh` (spawn detached — defecto S40 a corregido); apagado por puerto (worker 8090, daemon 8088 — defecto S40 b corregido); el proxy NO se muestra "reconciliando" (defecto S40 c corregido).
4. UI: tarjeta con 4 elementos, UN botón por elemento (disabled si disponibilidad roja), punto de disponibilidad medida, etiqueta de estado real, registro colapsable, refresco cada 8 s. N3 AUSENTE.

Verificación de fase: TypeScript compila (`npx tsc --noEmit` o el validador disponible en el sandbox — límite documentado si falta; la mitad Windows viaja en el script de entrega); `curl` de ambas rutas contra el dev server real (status 200 con estructura de medición; set con GATE); grep del componente: 4 elementos y 0 entradas N3 en la botonera.

## 5. FASE F4 — Daemon quirúrgico (C-04/C-05) · criterios C-04.1, C-04.2, C-05.1

Archivo: `mini-services/pipeline-daemon/index.py` — intervención QUIRÚRGICA (NH18; factor 6: grafos y algoritmos existentes intactos fuera de la intervención).

1. Precondición dura en `_handle_ampliar_contexto` (la acción): ANTES de ejecutar la acción verifica el dev server por HTTP REAL (127.0.0.1:3000); si está OFF → RECHAZA la acción con el motivo (sin auto-encendido del dev server).
2. `_read_status`: añade disponibilidad de las piezas MEDIDA por HTTP real EN CADA LECTURA (sin estados declarados) junto a los conteos existentes.
3. REINICIO del daemon con el lanzador oficial (un solo camino) para activar la conducta nueva.

Verificación de fase: `py_compile` OK; `curl http://127.0.0.1:8088/health` → 200 tras reinicio; `curl http://127.0.0.1:8088/status` → claves de disponibilidad presentes; Umbrales de perímetro de líneas: la intervención añade una función de verificación HTTP + 2 llamadas (adición ≤60 líneas; deletions=0 salvo las líneas que la propia intervención sustituye en `_read_status` y `_handle_ampliar_contexto`).

## 6. FASE F5 — Espejo sandbox-src · criterios C-01.1, C-01.2 (el espejo hace que la credencial VIAJE en la entrega)

Antes de sincronizar: respaldo del espejo viejo en `scripts/_golden_master_v80/` (F1). Sincroniza SOLO los czai del árbol vivo: `sandbox-src/api/czai/{recibir-jwt,jwt-status,control/status,control/set}/route.ts`, `sandbox-src/lib/czai/control-plane.ts`, `sandbox-src/components/czai/czai-bridge.tsx`.

Verificación: `diff` árbol vivo ↔ espejo → sin diferencias para esos archivos.

## 7. FASE F6 — Motor guardrails EN EL PROYECTO (exigencia mecánica GH-18) · criterios C-06.1, C-06.2, C-07.1, C-07.2 (sede de la congelación y del motor que la ejecuta)

1. Copia bit-a-bit desde `estrategia/guardrails/`: `engine.py`, `validators.py`, `rules.yaml`, `README.md`, `report.py`, `install.sh`, `install.ps1`, `hooks/pre-commit`, `tests/` COMPLETOS.
2. `guardrails/registros/`: copia sincronizada de la ficha CZAI (ya ejecutada en la re-congelación 1; re-sincronizada en cada re-congelación). NO se copian las fichas de la estrategia (registro_conciliacion_estrategia_*, evidencias_estrategia_*, veredicto_gauntlet_estrategia_*).
3. `bash guardrails/install.sh` dentro del proyecto (core.hooksPath) + evidencia.

Verificación: `sha256sum` cruzado de `engine.py`, `validators.py`, `rules.yaml` (proyecto vs estrategia) → idénticos; `git config core.hooksPath` → `guardrails/hooks`; `ls guardrails/registros/` → ficha CZAI presente, fichas de la estrategia AUSENTES.

## 8. FASE F7 — Tests y regresión (NH19/NH10) · criterios de todas las fases consolidados

1. Tests NUEVOS en `tests/` (pytest, datos reales donde existan; lo no simulable se prueba contra los servicios reales): `tests/test_credencial_proyecto_v80.py` (cascada, sede proyecto, permisos 0600, estado(), needs_jwt relajado sin HTTP con proxy irroutable, strict conserva v3.6), `tests/test_plano_control_v80.py` (siembra defaults R4, gramática del deseado, 4 elementos sin N3).
2. Regresión: `python3 -I scripts/verify_v79.py` → 55/55 PASS; batería pytest del proyecto → 0 fallos NUEVOS vs. baseline (baseline capturado en F0: 29 fallos preexistentes, 216 passed); tests existentes NO se renombran (NH10).

Verificación: salidas reales de ambas baterías con timestamps; diff de la lista de fallos vs. baseline → vacío (0 fallos nuevos).

## 9. FASE F8 — Gauntlet de I + veredictos + evidencias + puerta (orden OBLIGATORIO; I.2 ACCL v2)

Orden: 1) regresión vs golden master + verify_v79 + pytest; 2) perímetro de archivos (git status --porcelain vs grafo, excluidos download/ y upload/); 3) estática (py_compile de los 3 .py del grafo; TypeScript del árbol vivo según disponibilidad del compilador — límite documentado; la mitad Windows viaja en el script de entrega); 4) dinámica con datos reales (NH25 — nada de mocks como validación): (a) GATE real daemon ON ⇒ proxy+worker ON con healths HTTP reales y apagado verificado; (b) precondición dura: rechazo con dev server OFF (prueba REAL controlada, dev server RESTAURADO INMEDIATAMENTE, `GET /` 200); (c) disponibilidad medida matando el worker (proceso real) y relanzándolo con el lanzador oficial; (d) credencial: escritura dual-sede 0600 + cascada fuente=proyecto + needs_jwt relajado sin HTTP + estado() + actualización de contexto REAL desde un chat con credencial distinta (workspace dedicado — límite honesto declarado; condición S43 de contexto intacto); (e) defaults R4 (plano_control.json); (f) inventario botonera 4 elementos, N3 ausente; 5) lógica/fuzzing derivado de la spec (factor 5: qué debe pasar después); 6) veredicto JSON del Crítico + los 20 criterios C-XX.k OK.

Cierre: `veredicto_gauntlet_contexto_zai_R1-R5.yaml` + `evidencias_contexto_zai_R1-R5.yaml` en `guardrails/registros/` del proyecto; re-congelación 3; puerta del motor `--fase pre` y `--fase final` desde la estrategia → exit 0 (GH-12..GH-19).

## 10. Asignación de criterios C-XX.k a fases (cobertura completa, GH-13; sin exigir linealidad)

| Fase | Criterios asignados |
|---|---|
| F0 Precondiciones | C-09.1, C-09.2, C-09.3 (GH-20 VERDE y fresco; registro presente) |
| F1 Golden master | (soporte de regresión de todos los C-XX.k; sin criterio propio) |
| F2 Credencial del proyecto | C-01.1, C-01.2 |
| F3 Plano de control + botonera | C-04.1, C-04.2, C-05.1 |
| F4 Daemon quirúrgico | C-04.1, C-04.2, C-05.1 |
| F5 Espejo sandbox-src | C-01.1, C-01.2 (la credencial del proyecto viaja en la entrega por el espejo) |
| F6 Motor en el proyecto | C-06.1, C-06.2, C-07.1, C-07.2 |
| F7 Tests y regresión | C-01.2, C-04.2, C-05.1 (validación pytest de las piezas) |
| F8 Gauntlet + puerta | C-01.1, C-01.2, C-02.1, C-02.2, C-03.1, C-03.2, C-03.3, C-04.1, C-04.2, C-05.1, C-06.1, C-06.2, C-07.1, C-07.2, C-08.1, C-08.2, C-08.3, C-09.1, C-09.2, C-09.3 (ejecución completa desde la ficha congelada, GH-15/GH-16) |

Cobertura: los 20 criterios C-01.1, C-01.2, C-02.1, C-02.2, C-03.1, C-03.2, C-03.3, C-04.1, C-04.2, C-05.1, C-06.1, C-06.2, C-07.1, C-07.2, C-08.1, C-08.2, C-08.3, C-09.1, C-09.2, C-09.3 quedan asignados a ALGUNA fase (los 9 ítems C-01, C-02, C-03, C-04, C-05, C-06, C-07, C-08, C-09 de la ficha quedan cubiertos por sus criterios; el registro histórico de cada C-XX se verifica en F8 contra worklog.md y _encendido.json).

## 11. Grafo de intervención declarado ANTES de tocar (GH-19; rutas relativas a la raíz del proyecto)

Conserva los 12 objetivos originales de la ficha y AÑADE los archivos y directorios que la intervención tocará. Este grafo se asienta en la ficha (re-congelación 2). Las rutas del árbol vivo (`src/...` del sandbox) viven FUERA del repo del proyecto (no aparecen en `git status` del proyecto) y viajan por el espejo `sandbox-src/` — quedan documentadas en esta sección, no en el grafo git:

- Grafo original conservado (12): `worklog.md`, `config.py`, `pipeline.py`, `pipeline_cascada.py`, `pipeline_w3.py`, `pipeline_archivos.py`, `pipeline_auditoria.py`, `pending_tasks.py`, `mini-services/pipeline-daemon/index.py`, `mini-services/worker-cascade`, `arranque_czai.ps1`, `_encendido.json`.
- Añadidos (9): `client/credential_manager.py`, `.gitignore`, `Documentos/spec_ciclo_R1_R5_v8.0.md`, `Documentos/plan_ciclo_R1_R5_v8.0.md`, `Documentos`, `sandbox-src/`, `guardrails/`, `scripts/`, `tests/`.
- Re-congelación 2 EJECUTADA (2026-12-26): el grafo (21 entradas) y el campo `plan` quedaron asentados en la ficha con el protocolo de re-congelación administrativa (cabecera + campos + sha256sum + copia sincronizada bit-a-bit al proyecto). SHA256 tras re-congelación 2 = `23f5d33475c7b2cc16da04ec5bc41c32d43fd1458e3af223ec7f731de2accd56`.
- Árbol vivo documentado aparte (NO está en git status del proyecto): `src/app/api/czai/recibir-jwt/route.ts`, `src/app/api/czai/jwt-status/route.ts`, `src/lib/czai/control-plane.ts`, `src/app/api/czai/control/status/route.ts`, `src/app/api/czai/control/set/route.ts`, `src/components/czai/czai-bridge.tsx`.

## 12. Baremo táctico derivado (del baremo congelado: qué se exige → cómo se verifica con datos reales → evidencia → verde/rojo)

| # | Qué se exige | Cómo se verifica con datos reales | Evidencia | Verde/rojo |
|---|---|---|---|---|
| 1 | C1: credencial del proyecto en su sede + actualización de contexto real desde un chat con credencial distinta (cero mocks) | POST real `recibir-jwt` (doble sede 0600) → lectura cascada fuente=proyecto → `needs_jwt` relajado sin HTTP (proxy irroutable) → `POST 8088/ampliar-contexto` con chat_id distinto y workspace dedicado | salidas curl + python con timestamps | verde si ambas sedes 0600, fuente=proyecto y la operación real se acepta |
| 2 | C2/C3: contexto compartido por daemon; paralelo ANOTADO (no implementado) | presencia en disco (ficha C-02) + ausencia de código de operatoria paralela | motor GH-15/16 + barrido | verde si patrones presentes y 0 código paralelo |
| 3 | C4: operatoria mantenida N0+N1→N2→N3; gateway-plugin retirado; 2 aclaraciones ABIERTAS | ficha C-03 + barrido 0 `gateway-plugin`/`LLMGateway` en operativos + aclaraciones listadas en la spec | motor + grep | verde si barrido 0 y aclaraciones listadas |
| 4 | C5: precondición dura daemon ON ⇒ dev server ON; rechazo con motivo; no auto-encendido | prueba REAL: dev server OFF breve → rechazo (409 en /set, motivo en acción daemon) → RESTAURAR → 200 | curl con timestamps | verde si ambos rechazos con motivo y dev server restaurado ON |
| 5 | C6: disponibilidad MEDIDA en cada lectura (HTTP real, sin estados declarados) | matar el worker (proceso real) → status roja por fallo HTTP real → relanzar con lanzador oficial → verde | curl + ps | verde si roja tras matar y verde tras relanzar |
| 6 | C7: baremo real y congelado (cero placeholders/mocks que generen falsos positivos) | ficha C-06 + SHA en la sede; veredictos solo desde ejecución mecánica | motor + ficha | verde si la puerta da exit 0 |
| 7 | C8: estrategia v2.0 re-clonada (hecho, S42) | presencia en disco (ficha C-07) | motor GH-15/16 | verde |
| 8 | C9: pieza externa del Director/MB — NADA de código N0 en este ciclo; GH-20 no se rompe | ficha C-08 + barrido (0 código N0) + `_encendido.json` VERDE/fresco al cierre + dev server ON al terminar | motor + curl | verde si C-08 sin código N0 y GH-20/dosdev OK |
| 9 | GATE real: daemon ON ⇒ proxy+worker ON con healths reales; apagado verificado | POST /set daemon ON → healths HTTP reales → OFF → puertos libres | curl + ps | verde si secuencia completa |
| 10 | Defaults R4 por estado físico; botonera 4 elementos SIN N3 | `.czai/plano_control.json` siembra + grep del componente | cat + grep | verde si claves exactas y N3 ausente |
| 11 | Perímetro del grafo (GH-19) | `git status --porcelain` ⊆ grafo (excluidos download/, upload/) | motor GH-19 | verde |
| 12 | Calidad estática del motor en el proyecto (GH-18) | análisis AST de `guardrails/{engine,validators}.py` con umbrales | motor GH-18 | verde |
| 13 | Trazabilidad completa (GH-12/GH-13/GH-14/GH-17) | 29 ids en la spec; 20 criterios en el plan; veredicto OK por criterio; evidencia con origen Crítico | motor | verde |
| 14 | Regresión (NH19) | verify_v79 55/55 + pytest 0 fallos nuevos + golden master sin divergencias fuera del grafo | scripts | verde |

## 13. Umbrales de perímetro de líneas por intervención (ACCL fase 3)

| Intervención | Regla |
|---|---|
| `config.py`, `.gitignore`, spec, plan, tests nuevos, control-plane.ts, rutas control/ | ADICIONES PURAS: deletions=0 |
| `client/credential_manager.py` (v3.6→v3.7) | modificaciones dirigidas a los métodos de la credencial; deletions permitidas SOLO en las líneas sustituidas por la v3.7; sin tocar imports estructurales ni la auto-configuración de sys.path |
| `mini-services/pipeline-daemon/index.py` | QUIRÚRGICO: 2 zonas (precondición en `_handle_ampliar_contexto`; medición en `_read_status` + helper HTTP nuevo); NADA fuera de ellas (factor 6); deletions=0 salvo las líneas mínimas que la intervención sustituye |
| `src/app/api/czai/{recibir-jwt,jwt-status}/route.ts` | modificaciones dirigidas a la lógica de sedes; el HTML de confirmación/error NO se rediseña |
| `src/components/czai/czai-bridge.tsx` | adición de la tarjeta "Plano de control" + ajustes mínimos de estado; el resto de la página intacto |
| `sandbox-src/**` (espejo) | copia exacta del árbol vivo (diff vacío) |

## 14. Portabilidad dual (NH29 P1-P6) — viaja siempre

- [P1] Imports sin rutas absolutas ni dependencias exclusivas de un solo entorno (config proyecta desde `__file__`).
- [P2] Rutas relativas a la raíz del proyecto; separadores portables (`Path`/`path.join`).
- [P3] UTF-8 sin BOM; escrituras con codificación declarada.
- [P4] Fines de línea definidos (LF en el repo; diffs normalizando CRLF↔LF).
- [P5] Sentencias del baremo ejecutables en AMBOS entornos; la mitad Windows viaja en la documentación de la entrega (equivalente documentado; pwsh 7.4.6 de provision persistente `.tools/powershell`).
- [P6] Ningún comando del baremo que solo exista en un entorno (curl/python/git existen en ambos; los lanzadores `.sh` tienen su equivalente PowerShell en el arranque oficial).
