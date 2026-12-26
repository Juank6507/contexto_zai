<!-- Ubicacion: Documentos/spec_ciclo_R1_R5_v8.0.md
     Proyecto: contexto_zai (repo git propio, rama main). Ciclo: R1-R5.
     Elemento: E del DCEPI (dcepi.md §1.1, modo skill v1.7/v2.0; metodo en estrategia/agent-context/dcepi.md).
     Conciliacion: CERRADA y CONGELADA por el Director (S42/S43/S45, traces 1a2b056dc0488159 /
     1a2b0724e51b5bd1 / 1a2b0ad1fc9e06a1). Ficha: guardrails/registros/ (sede canonica en
     estrategia/) -- ver §8 Firma. Baremo: download/baremo_conciliacion_contexto_zai_R1-R5_v1.0.md.
     Entrada autorizada: orden de implementacion del Director ("vamos a implementar invocando
     la skills EPI"); NH8 satisfecho; GH-20 VERDE y fresco (2026-12-26T03:47:26Z).
     Reglas: NH1-NH29 (contrato.md), guardrails GH-01..GH-21 (rules.yaml v2.0), portabilidad
     dual NH29 (P1-P6), datos reales NH25, sin commit/push NH5, trabajo en working tree.
-->

# ESPECIFICACIÓN DEL CICLO R1-R5 — contexto_zai (v8.0)

## 0. Cabecera de trazabilidad

| Pieza | Valor |
|---|---|
| Ficha de conciliación congelada | `registro_conciliacion_contexto_zai_R1-R5.yaml` (9 ítems C-01..C-09, 20 criterios C-XX.k) |
| SHA256 de la ficha al congelarse (S45) | `ffe8daf3dcd39c915327033ca1fabadecb4577ac9d81b3e793a6ae11e8d75ceb` |
| Re-congelación 1 (esta E aprobada) | campo administrativo `espec: "Documentos/spec_ciclo_R1_R5_v8.0.md"` — firma nueva asentada en §8 |
| Baremo congelado | `download/baremo_conciliacion_contexto_zai_R1-R5_v1.0.md` (14 filas, parte fija 4 principios) |
| Sesiones de la C | S40 (diseño de referencia, implementación DESECHADA), S41 (desecho), S42/S43/S44/S45 (conciliación y congelación) |
| Base del código | v7.9 S39 = commit cbf492f, working tree limpio salvo worklog.md (historia intocable, NH20) |
| Motor de guardrails | estrategia/guardrails v2.0 (rules.yaml, engine.py, validators.py; GH-12..GH-19 = puerta de la ficha) |

La especificación responde SOLO a lo conciliado en la C (ficha C-01..C-09). Todo lo mejorable sobre lo conciliado queda FUERA de alcance y se anota para re-conciliación (C1).

## 1. Los 13 factores de la especificación (E.1-E.3 de dcepi.md)

### 1.1 Imprescindibles (5)

**1. Qué falla.** El proyecto no dispone de las piezas conciliadas del ciclo R1-R5: (a) la credencial del proyecto (C-01) no existe — hoy rige la v3.6 con sede única `~/.czai/credentials.json` y validación estricta por HTTP en cada chequeo (`needs_jwt()` en `client/credential_manager.py:129-138`), por lo que la credencial no viaja con el proyecto ni sirve desde cualquier chat sin coincidencia; (b) no existe el plano de control ni la botonera (C-04/C-05) — `.czai/plano_control.json` no existe, no hay `GET /api/czai/control/status` ni `POST /api/czai/control/set` ni tarjeta en la UI; (c) el daemon (`mini-services/pipeline-daemon/index.py`) no verifica la precondición dura dev server ON antes de la acción ni mide la disponibilidad de las piezas por HTTP en cada lectura de `/status`; (d) el motor guardrails no vive dentro del proyecto (GH-18 exige `guardrails/engine.py` y `guardrails/validators.py` relativos a la raíz del proyecto); (e) el espejo `sandbox-src/` no contiene las piezas czai nuevas de este ciclo.

**2. Por qué falla.** La implementación de S40 fue DESECHADA por orden del Director (S41: vicio de procedimiento — I ejecutada sin C cerrada); el diseño de referencia de S40 subsiste CONCILIADO con los refinamientos de S42/S43 (C1 re-conciliada, C4 explicada, C5 regla dura, C6 disponibilidad medida) y la ficha congelada (S45) es la entrada de la E. Las piezas simplemente no están en el código: el desecho restauró el árbol a v3.6/v7.9 y ninguna pieza posterior las reconstruyó.

**3. Dónde falla.** Archivos exactos: `config.py` (sin `PROJECT_CREDENTIALS_FILE`), `client/credential_manager.py` (v3.6, sin cascada ni validación relajada), `src/app/api/czai/recibir-jwt/route.ts` y `src/app/api/czai/jwt-status/route.ts` (árbol vivo: sede única home), `src/lib/czai/control-plane.ts` (AUSENTE), `src/app/api/czai/control/{status,set}/route.ts` (AUSENTES), `src/components/czai/czai-bridge.tsx` (sin tarjeta "Plano de control"), `mini-services/pipeline-daemon/index.py` (sin precondición dura ni medición), `contexto_zai/.gitignore` (sin `.czai/`), `contexto_zai/guardrails/` (AUSENTE), `contexto_zai/sandbox-src/` (sin espejo del ciclo).

**4. Cómo reproducirlo.** Reproducción mecánica hoy (umbral cero): `grep -c PROJECT_CREDENTIALS_FILE config.py` → 0; `grep -c "relaxed" client/credential_manager.py` → 0; `ls .czai/plano_control.json` → no existe; `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:3000/api/czai/control/status` → 404; `curl http://127.0.0.1:8088/status` → sin claves de disponibilidad de piezas; `ls guardrails/` (raíz del proyecto) → no existe; `ls sandbox-src/api/czai/control` → no existe. Todos los reproducibles se ejecutan en el Gauntlet de I como criterios de aceptación.

**5. Qué debe pasar después.** (1) Credencial del proyecto (C-01): `config.py` define `PROJECT_CREDENTIALS_FILE` proyectado desde `__file__` hacia `<proyecto>/.czai/credentials.json` (portable, sin rutas absolutas, NH21); `credential_manager.py` v3.7 lee en CASCADA proyecto→home, `save_jwt` escribe AMBAS sedes con 0600, `needs_jwt(relaxed=True POR DEFECTO)` SIN llamada HTTP (existencia + formato de 3 segmentos), `strict=True` conserva la conducta v3.6 (HTTP por chequeo), método `estado()` → {ausente|guardada|invalida}, `delete_jwt` borra TODAS las sedes, `get_email` en cascada. Rutas TS espejo: `recibir-jwt` escribe doble sede; `jwt-status` lee la cascada indicando la FUENTE (proyecto|home) con validación relajada. La credencial del proyecto sirve para actualizar el contexto desde CUALQUIER chat del proyecto sin exigir coincidencia con la credencial del chat activo; lo que viaja con el agente es su JWT de plataforma. (2) Plano de control + botonera (C-04/C-05): `.czai/plano_control.json` (dentro del proyecto, gitignored) es la ÚNICA fuente del DESEADO con siembra por código si no existe — dev server ON; proxy OFF; worker OFF; daemon OFF (defaults R4 por estado físico); 4 elementos SIN N3. `GET /api/czai/control/status` mide la disponibilidad de cada elemento por HTTP REAL en cada lectura (sin estados declarados) y añade deseado + reconciliando + registro de evidencia de las últimas operaciones. `POST /api/czai/control/set` aplica el GATE: pedir daemon ON auto-enciende proxy+worker CON VERIFICACIÓN de health; si el dev server está OFF y se pide daemon ON → RECHAZO 409 CON MOTIVO (NUNCA auto-encendido del dev server); lanzamiento REUTILIZANDO los lanzadores oficiales `.encendido/lanzar_*.sh` (un solo camino de lanzamiento, spawn detached); apagado por puerto (worker 8090, daemon 8088); el proxy NO se muestra "reconciliando" (no tiene ejecutor propio: su estado real sigue al dev server). UI: tarjeta "Plano de control" con 4 elementos, UN botón por elemento (disabled si su disponibilidad medida está roja), punto de disponibilidad medida, etiqueta de estado real, registro colapsable, refresco cada 8 s; N3 AUSENTE. (3) Daemon (C-04/C-05): precondición dura en la acción — antes de ejecutar la acción (actualización de contexto) verifica el dev server por HTTP REAL (127.0.0.1:3000); si está OFF → RECHAZA la acción con el motivo (sin auto-encendido del dev server); `/status` mide la disponibilidad de las piezas por HTTP real EN CADA LECTURA. (4) Espejo sandbox-src: los archivos czai del árbol vivo se sincronizan a `sandbox-src/{api/czai,lib/czai,components/czai}/` (solo los czai), con respaldo previo del espejo viejo. (5) Motor guardrails EN EL PROYECTO: copia bit-a-bit a `guardrails/` del proyecto + `registros/` con la copia sincronizada de la ficha; `install.sh` ejecutado dentro del proyecto (core.hooksPath). (6) Golden master: snapshot previo de todo lo que la I modifica. (7) Tests y regresión: `verify_v79.py` 55/55 y batería pytest del proyecto sin fallos NUEVOS; tests nuevos en `tests/`.

### 1.2 Necesarios (5)

**6. Qué no se toca (perímetro protegido).** `estrategia/` salvo la ficha CZAI (re-congelaciones administrativas) — rules.yaml NO se toca (NH28: solo el Director); `contexto_zai/arranque_czai.ps1` (congelado v1.1); las entradas del worklog (append-only NH20; este ciclo NO escribe el worklog — la entrada S46 la escribe el agente CZAI al cierre); `download/` y `upload/`; credenciales reales (`~/.czai`, `/etc/.z-ai-config` — no se imprimen ni se borran; `Documentos/Token.txt` queda como está); `contexto_recuperacion/`; git push/commit (NH5 — NINGÚN commit; todo queda en working tree); la demo del túnel N0 (pieza externa del Director/MB — C-08: NADA de código N0 en este ciclo); grafos y algoritmos existentes del daemon fuera de su intervención quirúrgica (factor 6); tests existentes NO se renombran (NH10).

**7. Precondiciones.** (P-1) GH-20 VERDE y fresco: `_encendido.json` con `veredicto: VERDE`, `fecha_iso: 2026-12-26T03:47:26Z`, <24 h (verificado en la entrada del ciclo). (P-2) Dev server ON: `curl http://127.0.0.1:3000/` → 200 (es la sede donde convive el método DCEPI; C-09). (P-3) Daemon/worker/proxy según estado físico actual (daemon 8088 ON, worker 8090 ON tras el arranque completo de S43; sus estados al cierre se asientan honestamente en la evidencia). (P-4) Ficha congelada accesible con SHA verificable (`--hash-ficha`, fail-closed E1/E2). (P-5) Working tree limpio salvo worklog.md. (P-6) Golden master creado ANTES de tocar. (P-7) Lanzadores oficiales presentes: `/home/z/my-project/.encendido/lanzar_{daemon,worker,subagentproxy}.sh`.

**8. Invariantes.** (I-1) Factor 6 (protección): los grafos y algoritmos existentes del daemon NO se tocan fuera de su intervención quirúrgica concreta (NH18 — intervención QUIRÚRGICA en `index.py`, no reescritura). (I-2) NH19: la regresión existente no se rompe (`verify_v79.py` 55/55; pytest sin fallos nuevos vs. baseline). (I-3) NH21: sin rutas absolutas hardcodeadas ni dependencias exclusivas de un entorno (`PROJECT_CREDENTIALS_FILE` proyectado desde `__file__`; rutas relativas a la raíz). (I-4) NH25/R4: datos reales donde existan; cero mocks que sostengan veredictos; lo no simulable se prueba contra los servicios reales; límites honestos DECLARADOS en la evidencia. (I-5) NH29 (portabilidad dual P1-P6): imports sin rutas absolutas; rutas relativas y separadores portables; UTF-8 sin BOM; fines de línea definidos; sentencias del baremo ejecutables en AMBOS entornos (equivalente documentado si difiere); ningún comando del baremo que solo exista en un entorno. (I-6) NH5: sin commit ni push; todo en working tree. (I-7) Un solo camino de lanzamiento: `.encendido/lanzar_*.sh` (spawn detached; sin exec de Node con /bin/sh — defecto S40 a corregido). (I-8) N3 AUSENTE de la botonera (lo lanza el propio agente). (I-9) La credencial real del Director (`~/.czai` si existiera) no se borra ni imprime. (I-10) NH10: tests existentes conservan su nombre.

**9. Impacto colateral.** El dev server (3000) sirve 3 rutas nuevas y una tarjeta nueva (hot reload de next dev — sin restart); el daemon MODIFICADO exige REINICIO del proceso 8088 para activar la precondición dura y la medición (el reinicio usa el lanzador oficial — un solo camino); la acción del daemon queda RECHAZADA cuando el dev server esté OFF (cambio de conducta CONCILIADO en C-04); `.czai/` aparece en la raíz del proyecto (gitignored — la credencial del proyecto no viaja al git); `guardrails/` en el proyecto instala `core.hooksPath` (pre-commit del motor: opera sobre commits del Director; NH5 ya impide commits del agente); el espejo `sandbox-src/` crece (viaja en la entrega); la copia de la ficha en `guardrails/registros/` se re-sincroniza en cada re-congelación. Ningún impacto sobre `estrategia/` (salvo la ficha), `contexto_recuperacion/`, `download/` ni credenciales reales.

**10. Severidad.** Media-alta: es la pieza que habilita la operatoria conciliada del ciclo (credencial compartida del proyecto + plano de control + precondición dura + motor en el proyecto). Sin riesgo de datos (credenciales reales intactas; contexto generado del Director intacto — condición S43; la prueba de actualización de contexto se ejecuta en workspace dedicado declarado). La no-implementación bloquea el veredicto global VERDE del ciclo (baremo filas 4-5 y su ejecución en el Gauntlet de I).

### 1.3 Prescindibles (3)

**11. Evidencia.** La evidencia del ciclo es la ejecución MECÁNICA (GH-07/GH-17): salidas reales de comandos con timestamps (curl, grep, python, sha256sum, pytest, verify_v79), registradas en `guardrails/registros/evidencias_contexto_zai_R1-R5.yaml` y en el veredicto del Gauntlet `veredicto_gauntlet_contexto_zai_R1-R5.yaml` (20 criterios C-XX.k con estado OK y comando+resultado). La puerta del motor (`--fase pre` y `--fase final`) es la contraste final mecánico (GH-16). La mitad Windows de la portabilidad dual viaja en la documentación de la entrega (P5: equivalente documentado).

**12. Antecedentes.** S40: diseño de referencia CONCILIADO (credencial v3.7, plano de control v1.0, botonera R5, visión R2) — implementación DESECHADA en S41 (la documentación de S40 es la referencia de construcción); defectos de S40 ya diagnosticados y a corregir: (a) exec de Node usa /bin/sh sin disown → spawn detached; (b) pkill por nombre no funciona tras exec del lanzador → apagado por puerto (worker 8090, daemon 8088); (c) el proxy no debe mostrarse "reconciliando" (su estado real sigue al dev server). S42: veredictos C1-C8 (C1 NEGATIVO a la propuesta del agente en ese asiento; C4 operatoria mantenida; C5 correcciones; C6 disponibilidad medida; C7 baremo real; C8 re-clonado estrategia). S43: C1 RE-CONCILIADA (credencial viaja con el PROYECTO), C4 explicado con 2 aclaraciones PEDIDAS al Director, C5 regla dura del dev server, GH-20 VERDE, informe a MB. S44: respuesta MB sesión 14 (R-20, túneles T1/T2/T3, kit). S45: T2 CONCILIADO y congelación de ficha + baremo (SHA ffe8daf3…).

**13. Alternativas descartadas.** (A-1) La abstracción gateway-plugin del documento desechado S40: RETIRADA por conciliación (C-03) — nada de abstracción gateway/plugins en este ciclo; la escalera N0+N1→N2→N3 ya es la política de degradación. (A-2) Auto-encendido del dev server cuando está OFF: RECHAZADO (C-04 — la acción se rechaza con el motivo). (A-3) Validación estricta v3.6 como default: RECHAZADA (C-01 — la relajada es el default; la estricta queda disponible vía `strict=True`). (A-4) N3 en la botonera: RECHAZADO (C-04 — lo lanza el propio agente; botonera de 4 elementos). (A-5) Estados declarados para disponibilidad: RECHAZADO (C-05 — lectura real por HTTP en cada lectura). (A-6) Consumo de N0 en este ciclo: RECHAZADO (C-03/C-08 — NO se implementa código de consumo N0). (A-7) Operatoria paralela de contexto compartido: NO se implementa (C-02 — anotación para el futuro, hoy no existe).

## 2. Alcance por archivos (nuevos / modificados / eliminados)

### 2.1 Repo del proyecto `contexto_zai` (rutas relativas a la raíz del proyecto)

| Ruta | Tipo | Intervención |
|---|---|---|
| `config.py` | MODIFICADO | constante `PROJECT_CREDENTIALS_FILE` proyectada desde `__file__` hacia `<proyecto>/.czai/credentials.json` (adición pura; deletions=0) |
| `client/credential_manager.py` | MODIFICADO | v3.6 → v3.7: cascada proyecto→home, save_jwt doble sede 0600, needs_jwt(relaxed=True default) sin HTTP + strict=True v3.6, estado(), delete_jwt todas las sedes, get_email en cascada |
| `.gitignore` | MODIFICADO | añade `.czai/` si no está (adición pura; deletions=0) |
| `mini-services/pipeline-daemon/index.py` | MODIFICADO | intervención QUIRÚRGICA: precondición dura dev server en la acción + disponibilidad medida por HTTP real en `/status` (factor 6: grafos y algoritmos existentes intactos fuera de la intervención) |
| `Documentos/spec_ciclo_R1_R5_v8.0.md` | NUEVO | esta especificación |
| `Documentos/plan_ciclo_R1_R5_v8.0.md` | NUEVO | plan de la P (fase siguiente) |
| `sandbox-src/api/czai/recibir-jwt/route.ts` | MODIFICADO (espejo) | sincroniza desde el árbol vivo (respaldo previo del espejo viejo) |
| `sandbox-src/api/czai/jwt-status/route.ts` | MODIFICADO (espejo) | sincroniza desde el árbol vivo |
| `sandbox-src/api/czai/control/status/route.ts` | NUEVO (espejo) | sincroniza desde el árbol vivo |
| `sandbox-src/api/czai/control/set/route.ts` | NUEVO (espejo) | sincroniza desde el árbol vivo |
| `sandbox-src/lib/czai/control-plane.ts` | NUEVO (espejo) | sincroniza desde el árbol vivo |
| `sandbox-src/components/czai/czai-bridge.tsx` | MODIFICADO (espejo) | sincroniza desde el árbol vivo |
| `guardrails/engine.py`, `guardrails/validators.py`, `guardrails/rules.yaml`, `guardrails/README.md`, `guardrails/report.py`, `guardrails/install.sh`, `guardrails/install.ps1`, `guardrails/hooks/pre-commit`, `guardrails/tests/**` | NUEVOS (copia bit-a-bit) | motor v2.0 dentro del proyecto (exigencia mecánica GH-18); NUNCA las fichas de la estrategia (registro_conciliacion_estrategia_*, evidencias_estrategia_*, veredicto_gauntlet_estrategia_*) |
| `guardrails/registros/registro_conciliacion_contexto_zai_R1-R5.yaml` | NUEVO | copia sincronizada bit-a-bit de la ficha (la sede canónica sigue en estrategia/) |
| `guardrails/registros/veredicto_gauntlet_contexto_zai_R1-R5.yaml` | NUEVO | veredicto del Gauntlet (al cierre, C-09.x de la puerta final) |
| `guardrails/registros/evidencias_contexto_zai_R1-R5.yaml` | NUEVO | evidencias mecánicas (al cierre) |
| `scripts/_golden_master_v80/**` | NUEVO | golden master (snapshot previo de todo lo que la I modifica, misma estructura relativa) |
| `tests/test_credencial_proyecto_v80.py` | NUEVO | pytest de la credencial del proyecto (datos reales donde existan) |
| `tests/test_plano_control_v80.py` | NUEVO | pytest del plano de control (siembra de defaults R4, gramática del deseado) |
| `_encendido.json` | SIN CAMBIOS | historia del arranque S43 (queda como está) |
| `worklog.md` | SIN CAMBIOS POR ESTE CICLO | historia intocable (NH20; la entrada S46 la escribe el agente CZAI al cierre) |

### 2.2 Árbol vivo del sandbox (FUERA del repo del proyecto; viaja por el espejo `sandbox-src/`)

| Ruta | Tipo | Intervención |
|---|---|---|
| `src/app/api/czai/recibir-jwt/route.ts` | MODIFICADO | escritura doble sede (proyecto + home) |
| `src/app/api/czai/jwt-status/route.ts` | MODIFICADO | lectura de la cascada con FUENTE (proyecto|home) y validación relajada |
| `src/lib/czai/control-plane.ts` | NUEVO | plano de control: lectura/escritura del deseado, siembra, mediciones HTTP, GATE, lanzadores, apagado por puerto, registro de evidencia |
| `src/app/api/czai/control/status/route.ts` | NUEVO | GET: disponibilidad MEDIDA en cada lectura + deseado + reconciliando + registro |
| `src/app/api/czai/control/set/route.ts` | NUEVO | POST: GATE daemon ON ⇒ proxy+worker ON con verificación; rechazo 409 con motivo si dev server OFF; spawn detached de lanzadores oficiales; apagado por puerto |
| `src/components/czai/czai-bridge.tsx` | MODIFICADO | tarjeta "Plano de control": 4 elementos, un botón por elemento, punto de disponibilidad, etiqueta de estado real, registro colapsable, refresco 8 s, N3 ausente |

ELIMINADOS: ninguno (ninguna pieza conciliada exige eliminar archivos; el desecho S41 ya restauró el árbol).

## 3. Precondiciones del ciclo (verificación umbral cero antes de la I)

1. `python3 -c` lee `_encendido.json`: `veredicto == "VERDE"` y `fecha_iso` < 24 h → GH-20 satisfice (debe seguir fresco al entrar a I; si caduca, el orden es del Director — la I se detiene).
2. `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:3000/` → 200 (dev server ON; C-09).
3. Estado físico de daemon 8088 / worker 8090 medido por HTTP real y asentado (daemon ON y worker ON tras el arranque de S43; el estado al cierre se declara en la evidencia).
4. `sha256sum` de la ficha (estrategia) == SHA asentado en la re-congelación vigente (fail-closed E2).
5. `git -C contexto_zai status --porcelain` → solo `worklog.md` modificado al iniciar la I (P-5).
6. `ls /home/z/my-project/.encendido/lanzar_daemon.sh /home/z/my-project/.encendido/lanzar_worker.sh` → presentes (P-7).

## 4. Criterios de aceptación verificables (umbral cero) y trazabilidad con la ficha

Cada criterio C-XX.k de la ficha congelada (el motor lo ejecuta con GH-15/GH-16: presencia | ausencia | test_existente | inventario, con `re.findall(re.escape(patron))` case-sensitive) y su verificación mecánica del ciclo:

| Id | Criterio de la ficha | Verificación mecánica del ciclo (evidencia real) |
|---|---|---|
| C-01.1 | presencia en `worklog.md`: "credencial viaja con el PROYECTO" ≥1 | motor (GH-15/GH-16) + `grep -c` |
| C-01.2 | presencia en `config.py`: "credencial" ≥1 | motor + `grep -c PROJECT_CREDENTIALS_FILE config.py` ≥1; `python3 -c` importa config y comprueba que la ruta apunta a `<proyecto>/.czai/credentials.json` proyectada desde `__file__` |
| C-02.1 | presencia en `worklog.md`: "contexto compartido = unificación por el daemon" ≥1 | motor (GH-15/GH-16) |
| C-02.2 | presencia en `worklog.md`: "paralelo ANOTADO para el futuro" ≥1 | motor (GH-15/GH-16) |
| C-03.1 | presencia en `worklog.md`: "N1 worker bun" ≥1 | motor (GH-15/GH-16) |
| C-03.2 | presencia en `worklog.md`: "Aclaraciones PEDIDAS al Director" ≥1 | motor (GH-15/GH-16); las 2 aclaraciones quedan ABIERTAS en §6 — nunca se suplan |
| C-03.3 | presencia en `worklog.md`: "gateway-plugin" ≥1 | motor (GH-15/GH-16); el barrido anti-retirados (§5) exige 0 coincidencias en ARCHIVOS OPERATIVOS (el worklog es historia) |
| C-04.1 | presencia en `worklog.md`: "daemon ON exige dev server ON" ≥1 | motor + prueba REAL dinámica: acción rechazada con dev server OFF (motivo en la respuesta) y aceptada con dev server ON |
| C-04.2 | presencia en `worklog.md`: "no auto-encendido del dev server" ≥1 | motor + prueba REAL: `POST /api/czai/control/set` daemon ON con dev server OFF → 409 CON MOTIVO |
| C-05.1 | presencia en `worklog.md`: "disponibilidad MEDIDA en cada lectura" ≥1 | motor + prueba REAL: worker muerto → `GET /api/czai/control/status` disponibilidad roja por fallo HTTP real; worker relanzado con `.encendido/lanzar_worker.sh` → verde |
| C-06.1 | presencia en `worklog.md`: "CONGELADO por orden del Director" ≥1 | motor (GH-15/GH-16) |
| C-06.2 | presencia en `worklog.md`: "baremo_conciliacion_contexto_zai_R1-R5_v1.0.md" ≥1 | motor (GH-15/GH-16) |
| C-07.1 | presencia en `worklog.md`: "eliminada y re-clonada" ≥1 | motor (GH-15/GH-16) |
| C-07.2 | presencia en `worklog.md`: "102/102 PASS" ≥1 | motor (GH-15/GH-16) |
| C-08.1 | presencia en `worklog.md`: "MB_REQUIRE_TOKEN=1" ≥1 | motor (GH-15/GH-16); pieza externa del Director/MB: NADA de código N0 en este ciclo (C-08) |
| C-08.2 | presencia en `worklog.md`: "T2 (Tailscale Funnel) CONCILIADO por el Director" ≥1 | motor (GH-15/GH-16) |
| C-08.3 | presencia en `worklog.md`: "contrato N0 de las sesiones 12/13 INTACTO" ≥1 | motor (GH-15/GH-16) |
| C-09.1 | presencia en `_encendido.json`: "VERDE" ≥1 | motor (GH-15/GH-16) + GH-20 de la puerta |
| C-09.2 | presencia en `_encendido.json`: "2026-12-26" ≥1 | motor (GH-15/GH-16) |
| C-09.3 | inventario `_encendido.json` | motor (GH-15/GH-16): el registro existe |

Criterios de aceptación AÑADIDOS de la implementación (derivados de los factores; todos umbral cero):

- (AC-1, C-01) Escritura dual-sede REAL por la ruta real del dev server: `POST /api/czai/recibir-jwt` con JWT de formato real → `credentials.json` en `<proyecto>/.czai/` y `~/.czai/` con permisos 0600 (comprobados con `stat -c "%a"`).
- (AC-2, C-01) Lectura en cascada con fuente=proyecto: `python3` instancia `CredentialManager` → `estado()=="guardada"`, `get_jwt()` devuelve el token de la sede del proyecto, `get_email()` en cascada.
- (AC-3, C-01) Validación relajada SIN HTTP: con variables de proxy apuntando a un puerto irroutable (entorno del subproceso), `needs_jwt(relaxed=True)` → False (no hubo llamada HTTP que pudiera fallar); `needs_jwt(strict=True)` con el mismo entorno → True (la estricta v3.6 exige HTTP y el chequeo falla). La relajada NO exige coincidencia con el chat activo.
- (AC-4, C-01) Actualización de contexto REAL desde un chat con credencial distinta: `POST http://127.0.0.1:8088/ampliar-contexto` con `chat_id` DISTINTO del activo, `jwt` tomado de la sede del proyecto, `source_type: file` con un archivo real del proyecto y `workspace_dir` DEDICADO (protege el contexto generado del Director — condición S43; límite honesto declarado) → la operación real se acepta y produce evidencia con timestamps. Cero mocks como validación.
- (AC-5, C-04) GATE real: `POST /api/czai/control/set {daemon: ON}` → proxy+worker quedan ON con healths HTTP reales (worker /health 200; daemon /health 200 tras boot); apagado verificado por puerto.
- (AC-6, C-04) Rechazo con dev server OFF: prueba REAL controlada — dev server detenido brevemente → `POST /api/czai/control/set {daemon: ON}` → 409 CON MOTIVO; acción del daemon rechazada con motivo; dev server RESTAURADO INMEDIATAMENTE (`GET /` → 200; el entorno queda como estaba).
- (AC-7, C-05) Disponibilidad medida REAL: worker muerto (proceso real) → `GET /api/czai/control/status` y daemon `/status` disponibilidad roja medida por fallo HTTP real; worker relanzado con el lanzador oficial → verde.
- (AC-8, C-05) Defaults R4 por estado físico en la siembra de `.czai/plano_control.json`: devserver ON; proxy OFF; worker OFF; daemon OFF; 4 elementos SIN N3 (grep del componente: sin entrada N3).
- (AC-9) Motor en el proyecto: `sha256sum` cruzado de `guardrails/{engine.py,validators.py,rules.yaml}` del proyecto vs estrategia → idénticos; `bash guardrails/install.sh` dentro del proyecto → `core.hooksPath` instalado (evidencia `git config core.hooksPath`).
- (AC-10) Espejo: diff entre el árbol vivo y `sandbox-src/` para los archivos czai del ciclo → sin diferencias; respaldo previo en `scripts/_golden_master_v80/`.
- (AC-11) Regresión: `python3 -I scripts/verify_v79.py` → 55/55 PASS; batería pytest del proyecto → 0 fallos NUEVOS vs. baseline (29 fallos preexistentes capturados antes de tocar); tests nuevos PASS.
- (AC-12) Perímetro: `git status --porcelain` del proyecto dentro del grafo declarado en la ficha (GH-19; excluidos download/ y upload/).
- (AC-13) Puerta: `python3 guardrails/engine.py --rules guardrails/rules.yaml --ficha <ficha> --hash-ficha <SHA> --raiz <proyecto> --fase pre` → exit 0 con GH-12..GH-15+GH-18+GH-19 OK; `--fase final --evidencias <evidencias>` → exit 0 con GH-12..GH-19 OK.
- (AC-14) Barrido anti-retirados (§5) → 0 coincidencias en archivos operativos.
- (AC-15) Veredicto del Crítico SUBAGENTE INDEPENDIENTE con los 20 criterios C-XX.k = OK y evidencia de ejecución real (GH-17; sin autoveredicto).

## 5. Barrido anti-retirados (0 coincidencias en archivos operativos)

Notaciones/taxonomías retiradas que NO deben aparecer en archivos operativos:

| Patrón retirado | Motivo de retirada | Alcance del barrido (0 coincidencias) |
|---|---|---|
| `gateway-plugin` | C-03: la propuesta del documento desechado S40 queda RETIRADA — nada de abstracción gateway/plugins en este ciclo | Código y config operativos: `config.py`, `client/`, `mini-services/pipeline-daemon/`, `sandbox-src/`, `scripts/`, `tests/`, `guardrails/` (código), `src/` (árbol vivo). EXCLUIDOS del barrido: `worklog.md` (historia — el patrón vive en S43 como retirada documentada), `download/`, `Documentos/` (esta spec lo cita en alternativas descartadas) |
| `LLMGateway` | Misma retirada (abstracción gateway/plugin) | Mismo alcance |
| `resolucion_orden_R1_R5_v1.0.md` | Documento de S40 desechado y eliminado en S41 | Mismo alcance |
| `N3` como ELEMENTO de la botonera/plano de control | C-04: el N3 no aparece en la botonera (lo lanza el propio agente) | `plano_control.json` (4 claves exactas), `control-plane.ts`, rutas `control/`, tarjeta de `czai-bridge.tsx`: inventario de 4 elementos SIN N3 |

## 6. Aclaraciones ABIERTAS (C-03) — para el Director, NUNCA suplantadas por la implementación

1. **(a)** ¿Dos pilas que coexisten o el mismo arnés con N3 doble (el framework en desarrollo + el nativo de la plataforma Z.ai, operativo hoy)?
2. **(b)** ¿Quién consume el N0 (el worker N1 como fuente LLM alternativa, o el proxy N2 como destino alterno)?

Estado: ABIERTAS, NO bloqueantes. La E las LISTA como abiertas y NO las suplanta; NO se implementa código de consumo N0 en este ciclo (C-03/C-08).

## 7. Checklist R29 del elemento E (panel en lenguaje natural, R29 v1.3)

- [x] Qué se especificó: las piezas conciliadas del ciclo R1-R5 (credencial del proyecto C-01, plano de control y botonera C-04/C-05, precondición dura y disponibilidad medida en el daemon, espejo, motor en el proyecto) — el alcance por archivos está en §2 y nada sale de lo conciliado.
- [x] Cómo se verifica: cada criterio de la ficha y de la implementación tiene su sentencia mecánica umbral cero (§3, §4, AC-1..AC-15) — el Gauntlet de I y la puerta del motor ejecutan TODOS los criterios de la ficha congelada (GH-15/GH-16).
- [x] Qué falta: la implementación (I) y la emisión del veredicto global del ciclo (al Gauntlet de I-close; las evidencias #2/#3/#4 de la pieza C-08 esperan la instalación del Director — condición exacta del baremo).
- [x] Qué debe decidir el Director: las 2 aclaraciones ABIERTAS de C-03 (§6) — la implementación no las suplanta.
- [x] Evidencia en disco: esta spec + el plan de la P + la ficha re-congelada (§8) + las salidas mecánicas que quedan asentadas al cierre.

## 8. Firma de la ficha congelada

- Firma ORIGINAL (S45, congelación): SHA256 `ffe8daf3dcd39c915327033ca1fabadecb4577ac9d81b3e793a6ae11e8d75ceb`.
- Re-congelación 1 (tras aprobar esta E): se asienta el campo administrativo `espec: "Documentos/spec_ciclo_R1_R5_v8.0.md"`; la firma SHA256 anterior queda histórica; los items, criterios y decisiones NO cambian. Protocolo de la re-congelación administrativa ejecutado (patrón EP S133-S135): cabecera + campo + sha256sum + copia sincronizada bit-a-bit al proyecto. SHA256 tras re-congelación 1 = `11255f36bf5b7b8d900c3f4fc633b80790987591cd64988584614ab86b500f3b` (evidencia: `sha256sum` + copia sincronizada con hash idéntico en `guardrails/registros/` del proyecto).
- Re-congelación 2 (tras aprobar la P): campo `plan` + grafo expandido; nueva firma asentada en el plan.
- Re-congelación 3 (tras aprobar la I): campos `veredictos` y `evidencias`; firma FINAL = la que irá en el empaquetado y en el worklog S46.
