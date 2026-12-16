# Plan v7.1.1 — Cierre de los 7 fallos del daemon y persistencia de pending_tasks (sobre v7.1.0 ya implementada)

**Versión:** 7.1.1
**Fecha:** 2026-11-30
**Estado:** Emitido por subagente P; pendiente de ejecución por el agente implementador.
**Spec referenciada:** `Documentos/spec_recuperacion_contexto_v7.1.1.md` (493 líneas, 20 criterios de aceptación).
**Previa:** v7.1.0 (spec en `Documentos/spec_recuperacion_contexto_v7.1.md` — 462 líneas; plan en `Documentos/plan_refactorizacion_v7.1.md` — 376 líneas, 7 fases; implementación en sesión 17 del worklog; entrega `download/contexto_zai_v7.1.zip`).

> Este plan es la salida del elemento P (Plan) del DCEPI en modo skill v1.7 (subagente secuencial, NH28). El Director NO valida el plan; en P solo prioriza el orden. La autorización de ejecución ocurre al entrar a I (sin autorización, no se toca archivos de código). Las reglas citadas en `(c)` se respetan: NH18 (parche quirúrgico), NH21 (sin hardcoding), NH22 (buenas prácticas), NH23 (orden), NH25 (datos reales), NH29 (portabilidad dual), GH-07 (veredicto por ejecución), GH-08 (cierre sin pendientes).

---

## 1. Mapeo fases → criterios de aceptación

> La spec v7.1.1 §5 declara 20 criterios de aceptación verificables mecánicamente. La tabla mapea cada fase del plan a los criterios que cierra. Ningún criterio queda sin fase.

| Fase | Criterios de la spec v7.1.1 §5 que cierra |
|---|---|
| **F1** — Enmienda F2.2 en spec v7.1.0 (B6.1) | **B6.1** |
| **F2** — `auditar_completitud` persiste `_pending_tasks.json` con `tipo`, `total`, `updated_at` | **B2.1**, **B2.2**, **B7.1**, **B7.2** |
| **F3** — Daemon expone `POST /auditar-workspace` | **B1.1**, **B1.2** |
| **F4** — Daemon amplía `/status` con `carencias_total` y `carencias_por_tipo` | **B3.1**, **B3.2** |
| **F5** — Daemon expone `POST /despachar-pending-tasks` (invoca `despachar_por_tipo` + re-audita) | **B4.1**, **B4.2** |
| **F6** — Daemon persiste `_daemon_status.json` tras operaciones que cambian el workspace | **B5.1**, **B5.2** |
| **F7** — Cierre formal: Gauntlet determinista GH-07 + GH-08 + diff cero + sentencia de lanzamiento | **NH25**, **NH29**, **GH-08**, **Factor 6**, **Alcance por archivos**, **Barrido anti-retirados**, **Criterios verificables** |

**Total:** 20 criterios de aceptación cubiertos en 7 fases (13 criterios técnicos B1.1–B7.2 distribuidos en F1–F6 + 7 criterios de cierre en F7). Ningún criterio queda sin fase.

---

## 2. Orden de dependencia

**F1 → F2 → F3 → F4 → F5 → F6 → F7.**

- **F1 va primero** porque es un único `grep`-and-replace sobre el documento `spec_recuperacion_contexto_v7.1.md` (criterio F2.2, líneas 268-271). No toca código, no depende de nada y desbloquea el Gauntlet determinista (GH-07) para el header de bloques — si F2.2 queda con la comilla frágil, el veredicto del Gauntlet de la propia v7.1.1 podría fallar por un literal de sintaxis Python.
- **F2 va segunda** porque es la causa raíz de B2 y B7: la persistencia de `_pending_tasks.json` DENTRO de `auditar_completitud` (no en el daemon). Sin F2, las pending_tasks solo viven en memoria y todos los endpoints del daemon (F3, F4, F5) devolverían listas vacías o carencias stale. F2 es la base sobre la que F3/F4/F5 consumen datos reales.
- **F3 va tercera** porque es el primer endpoint nuevo del daemon (`POST /auditar-workspace`). Depende de F2: su respuesta consume `total_carencias` y `pending_tasks` del dict que devuelve `auditar_completitud` — y ahora también del archivo `_pending_tasks.json` actualizado en disco por F2. Sin F2, `total_carencias` sería correcto pero el archivo seguiría stale (B2 no cerrado).
- **F4 va cuarta** porque amplía `_read_status` (líneas 309-362) que YA invoca `auditar_completitud` en la línea 319. La información de `carencias_total` y `carencias_por_tipo` ya está en el dict que devuelve `auditar_completitud` — solo hay que propagarla. Depende de F2 por consistencia: el `carencias_total` que lee `/status` debe coincidir con el `total` que F2 escribe en `_pending_tasks.json`.
- **F5 va quinta** porque el endpoint `POST /despachar-pending-tasks` consume las pending_tasks tipadas de F2 (vía `despachar_por_tipo` de `pipeline_d7.py` ya implementado en v7.1.0) y re-audita llamando a `auditar_completitud` (que tras F2 persiste el nuevo estado). Depende también de F4 porque el campo `carencias_restantes` que devuelve se computa con el mismo `_read_status` ampliado.
- **F6 va sexta** porque la persistencia de `_daemon_status.json` se invoca al final de los handlers que cambian el workspace: `_handle_generar_archivos` (existente), `_handle_collect_responses` (existente) y el nuevo `_handle_despachar_pending_tasks` (creado en F5). Sin F5, F6 tendría un handler menos donde persistir; sin F4, F6 no podría escribir `total_carencias` en `_daemon_status.json` (campo nuevo B5.1).
- **F7 cierra el ciclo** solo cuando los 20 criterios están verdes. Empaqueta la entrega con el script de entrega (plantilla v1.1, NH24), genera el veredicto JSON del Gauntlet (GH-07, ejecución mecánica), verifica el cierre `carencias_total == 0` (GH-08) y emite la sentencia de lanzamiento PowerShell para el Director.

**Justificación de no paralelismo:** las fases F2→F6 son todas quirúrgicas en archivos distintos (`pipeline_auditoria.py` para F2; `index.py` para F3-F6) y se enlazan por dependencia de datos. F1 es independiente y podría ejecutarse en paralelo con F2, pero por NH23 (orden) y para mantener un único hilo de implementación secuencial (NH28), se ejecuta primero. No hay paralelización real entre F2-F6 porque F2 es fundación de F3-F5 y F5 habilita un handler donde F6 persiste.

---

## 3. Detalle por fase

### F1 — Enmienda F2.2 en spec v7.1.0 (B6.1)

**Objetivo.** Enmendar el grep del criterio F2.2 en la spec v7.1.0 (`Documentos/spec_recuperacion_contexto_v7.1.md`) para que acepte comillas simples o dobles en el `strftime("%Y-%m-%d %H:%M")` de `models.py`. El código actual usa AMBOS estilos indistintamente (líneas 70, 123 con double-quote; línea 210 con single-quote); la spec v7.1.0 prescribe solo single-quote y por tanto el Gauntlet determinista GH-07 fallaría ante el estilo dominante. B6 es un bug de la spec (verificación frágil), NO del código — el código funciona.

**Archivos tocados.** `contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.md` (quirúrgico en §4 criterio F2.2, líneas 268-271). 1 archivo, 0 archivos de código.

**Tareas.**
1. En `spec_recuperacion_contexto_v7.1.md` línea 270, sustituir el comando del bloque de código del criterio F2.2:
   - **Antes:** `grep -nE "strftime\('%Y-%m-%d %H:%M'\)" contexto_zai/models.py`
   - **Después:** `grep -nE "strftime\(['\"]%Y-%m-%d %H:%M['\"]\)" contexto_zai/models.py`
2. En `spec_recuperacion_contexto_v7.1.md` línea 271 (o inmediatamente después del bloque de código del criterio F2.2), añadir una nota: `> Enmienda v7.1.1: el grep acepta comillas simples o dobles para no fallar ante código Python equivalente (GH-07 robustez).` No se toca el texto del criterio F2.2, solo el comando y la nota.
3. No tocar ningún otro criterio de la spec v7.1.0 (F2.1, F2.3, F2.4, F5.x, F6.x, AUD.x, etc. — NH23).

**Verificación mecánica (criterio B6.1).**
```bash
# Linux sandbox + Windows (Git Bash):
grep -nE "strftime\\\\\(\['\"\]%Y-%m-%d %H:%M['\"\]\\\\\)" contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.md
# Esperado: >=1 coincidencia (la línea enmendada con ['\"]).
grep -nE "strftime\(['\"]%Y-%m-%d %H:%M['\"]\)" contexto_zai/models.py
# Esperado: 3 coincidencias (líneas 70, 123, 210 — todas las válidas).
```

---

### F2 — `auditar_completitud` persiste `_pending_tasks.json` (B2.1, B2.2, B7.1, B7.2)

**Objetivo.** Añadir a `AuditorWorkspace.auditar_completitud` (líneas 373-407 de `pipeline_auditoria.py`) un efecto secundario de persistencia: ANTES del `return`, escribir el archivo `_pending_tasks.json` con esquema `{"tasks": [serialización de cada SubagentTask], "total": total_carencias, "updated_at": <ISO8601 UTC>}`. Si `total_carencias == 0`, escribir `{"tasks": [], "total": 0, "updated_at": <ISO8601>}`. La auditoría sigue siendo detección pura (P1 conciliado); la persistencia es efecto secundario, no ejecución.

**Archivos tocados.** `contexto_zai/pipeline_auditoria.py` (quirúrgico en `AuditorWorkspace.auditar_completitud`, líneas 373-407 — insertar la persistencia antes del `return` que inicia en la línea 398). 1 archivo, 0 archivos nuevos, 0 símbolos nuevos (efecto secundario dentro del método existente).

**Tareas.**
1. En `pipeline_auditoria.py:auditar_completitud` (líneas 373-407), insertar entre la línea 396 (`workspace_audit = AuditorWorkspace.auditar_workspace_completo(workspace_dir)`) y la línea 398 (`return {`) un bloque de persistencia. Pseudocódigo del inserto:
   ```python
   # v7.1.1 B2/B7: persistir _pending_tasks.json como efecto secundario
   # DENTRO de auditar_completitud (no en el daemon). Cualquier invocador
   # (daemon, CLI, tests) obtiene el mismo efecto en disco.
   from datetime import datetime, timezone
   pending_serializadas = [
       task.model_dump(mode="json") if hasattr(task, "model_dump") else dict(task)
       for task in workspace_audit["pending_tasks"]
   ]
   _pending_path = Path(workspace_dir) / "_pending_tasks.json"
   _pending_payload = {
       "tasks": pending_serializadas,
       "total": workspace_audit["total_carencias"],
       "updated_at": datetime.now(timezone.utc).isoformat(),
   }
   _pending_path.write_text(
       json.dumps(_pending_payload, ensure_ascii=False, indent=2),
       encoding="utf-8",
   )
   ```
2. El `return` existente (líneas 398-407) se mantiene intacto — devuelve el mismo dict con `completos`, `incompletos`, `metadata_valida`, `deficiencias_calidad`, `calidad_ok`, `pending_tasks`, `total_carencias`. No se cambia firma ni retorno (invariante (c) de la spec).
3. No tocar `auditar_workspace_completo` (líneas 410+), `auditar_bloques`, `auditar_metadata`, `auditar_calidad`, `sincronizar_registro`, `ProgressMonitor` (factor 6 de protección).
4. No añadir imports de terceros. Solo `datetime` y `timezone` de la stdlib (ya importados `json` y `Path` al inicio del módulo — verificar antes de duplicar).
5. Usar `pathlib.Path` con operador `/` (portable Linux+Windows, NH29 P2) y `encoding="utf-8"` (NH29 P3).

**Verificación mecánica (criterios B2.1, B2.2, B7.1, B7.2).**
```bash
# B2.1 — la persistencia está dentro de auditar_completitud:
grep -nE "_pending_tasks.json" contexto_zai/pipeline_auditoria.py
# Esperado: >=1 coincidencia DENTRO del cuerpo de auditar_completitud (entre línea 373 y línea 407).

# B2.1 + NH25 — ejecución con datos reales del workspace (22 bloques, ~63 carencias):
python3 -c "import sys; sys.path.insert(0,'/home/z/my-project'); from contexto_zai.pipeline_auditoria import AuditorWorkspace; r=AuditorWorkspace.auditar_completitud('/home/z/my-project/contexto_recuperacion'); import json; d=json.load(open('/home/z/my-project/contexto_recuperacion/_pending_tasks.json',encoding='utf-8')); print('carencias:', r['total_carencias'], 'archivo_tasks:', len(d['tasks']))"
# Esperado: carencias: 63 (o el conteo real) archivo_tasks: 63 (coinciden).

# B2.2 — el campo tipo está serializado:
python3 -c "import json; d=json.load(open('/home/z/my-project/contexto_recuperacion/_pending_tasks.json',encoding='utf-8')); ts=d['tasks']; tipos=set((t.get('context',{})).get('tipo') or t.get('tipo','') for t in ts); print('tipos:', sorted(tipos))"
# Esperado: tipos: ['auxiliar_bloque', 'header_bloque', 'resumen_bloque', 'seccion_estado'] (>=1 tipo).

# B7.1 — la persistencia está DENTRO de auditar_completitud, NO en el daemon:
grep -nE "write_text|json.dump" contexto_zai/pipeline_auditoria.py | head -20
# Esperado: la línea de write_text de _pending_tasks.json aparece entre las líneas 373-407 (auditar_completitud).
grep -nE "_pending_tasks.json" mini-services/pipeline-daemon/index.py
# Esperado: solo en _read_pending_tasks (línea 300) — el daemon LEE pero NO escribe _pending_tasks.json.

# B7.2 — esquema {tasks, total, updated_at}:
python3 -c "import json; d=json.load(open('/home/z/my-project/contexto_recuperacion/_pending_tasks.json',encoding='utf-8')); print('claves:', sorted(d.keys()))"
# Esperado: claves: ['tasks', 'total', 'updated_at'] (las 3 claves).
```

---

### F3 — Daemon expone `POST /auditar-workspace` (B1.1, B1.2)

**Objetivo.** Añadir al `Handler.do_POST` (líneas 124-147 de `mini-services/pipeline-daemon/index.py`) una rama que detecte `self.path == "/auditar-workspace"` e invoque `server_self._handle_auditar_workspace(body)`. El nuevo handler lee `workspace_dir` del body (default: `WORKSPACE_OUTPUT_DIR` de `config.py`), invoca `AuditorWorkspace.auditar_workspace_completo(workspace_dir)` y devuelve `{carencias, pending_tasks, total_carencias, ...}`.

**Archivos tocados.** `mini-services/pipeline-daemon/index.py` (quirúrgico en `Handler.do_POST` líneas 124-147 + nuevo método `_handle_auditar_workspace` en la clase `PipelineDaemonServer`, tras `_handle_pipeline_run` línea 296). 1 archivo, 0 archivos nuevos, 1 símbolo nuevo (`_handle_auditar_workspace`).

**Tareas.**
1. En `Handler.do_POST` (líneas 124-147), insertar ANTES de la línea 146 (`# 404`) una nueva rama:
   ```python
   # v7.1.1 B1: endpoint para auditar el workspace vía API.
   if self.path == "/auditar-workspace":
       self._send_json(server_self._handle_auditar_workspace(body))
       return
   ```
2. Añadir el método `_handle_auditar_workspace` a `PipelineDaemonServer`, tras `_handle_pipeline_run` (después de la línea 296). Pseudocódigo:
   ```python
   def _handle_auditar_workspace(self, body: dict) -> dict:
       """POST /auditar-workspace → v7.1.1 B1: auditar el workspace vía API.

       Invoca ``AuditorWorkspace.auditar_workspace_completo(workspace_dir)`` y
       devuelve ``{carencias, pending_tasks, total_carencias, ...}``. La
       invocación a ``auditar_completitud`` (que ocurre dentro de
       ``auditar_workspace_completo`` indirectamente, o se invoca aparte)
       persiste ``_pending_tasks.json`` como efecto secundario (F2).
       """
       workspace_dir = body.get("workspace_dir", "") or str(self._workspace_dir)
       try:
           from contexto_zai.pipeline_auditoria import AuditorWorkspace
           result = AuditorWorkspace.auditar_workspace_completo(workspace_dir)
           if not isinstance(result, dict):
               return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
           return {
               "carencias": result.get("deficiencias", []),
               "pending_tasks": [
                   t.model_dump(mode="json") if hasattr(t, "model_dump") else dict(t)
                   for t in result.get("pending_tasks", [])
               ],
               "total_carencias": result.get("total_carencias", 0),
           }
       except Exception as e:
           log.exception("auditar_workspace falló")
           return {"error": f"auditar_workspace falló: {e}"}
   ```
3. El `workspace_dir` se lee del body (B1.2) y cae al default `self._workspace_dir` (que se inicializó con `WORKSPACE_OUTPUT_DIR` de `config.py` en el `__init__` línea 73). No hardcoding (NH21).
4. No tocar `do_GET`, `_handle_ampliar_contexto`, `_handle_pipeline_run`, `_handle_collect_responses`, `_handle_generar_archivos`, `_read_pending_tasks`, `_read_status` (factor 6).
5. Reiniciar el daemon tras el cambio (el daemon ya corre en :8088 — el agente implementador lo detiene y reinicia).

**Verificación mecánica (criterios B1.1, B1.2).**
```bash
# B1.1 — el endpoint está declarado:
grep -nE "auditar-workspace" mini-services/pipeline-daemon/index.py
# Esperado: >=1 coincidencia (la rama en do_POST + el método _handle_auditar_workspace).

# B1.1 — el endpoint responde 200 (tras reiniciar el daemon):
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8088/auditar-workspace -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\"}"
# Esperado: 200 (v7.1.0: 404).

# B1.1 — el cuerpo devuelve total_carencias y pending_tasks:
curl -s -X POST http://localhost:8088/auditar-workspace -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\"}" | python3 -c "import sys,json; d=json.load(sys.stdin); print('total_carencias:', d.get('total_carencias'), 'pending_tasks:', len(d.get('pending_tasks', [])))"
# Esperado: total_carencias: 63 (o el real) pending_tasks: 63.

# B1.2 — workspace_dir del body + WORKSPACE_OUTPUT_DIR de config.py:
grep -nE "body.get\(.workspace_dir.|WORKSPACE_OUTPUT_DIR" mini-services/pipeline-daemon/index.py
# Esperado: >=2 coincidencias (lectura del body en el nuevo handler + import del default en línea 44).
```

---

### F4 — Daemon amplía `/status` con `carencias_total` y `carencias_por_tipo` (B3.1, B3.2)

**Objetivo.** Ampliar `_read_status` (líneas 309-362 de `index.py`) para añadir dos campos al dict de retorno: `carencias_total` (int) y `carencias_por_tipo` (dict `{tipo: count}`). La información ya está en el resultado de `auditar_completitud` que `_read_status` invoca en la línea 319 — solo hay que propagarla. Mantener los campos existentes `completed/pending/total/exists/source` (backward compatible, B3.2).

**Archivos tocados.** `mini-services/pipeline-daemon/index.py` (quirúrgico en `PipelineDaemonServer._read_status` líneas 309-362 — ampliar el dict de retorno en los dos `return` existentes: línea 329-335 y línea 354-360). 1 archivo, 0 archivos nuevos, 0 símbolos nuevos.

**Tareas.**
1. En `_read_status` (líneas 309-362), tras el bloque `try/except` que llama a `auditar_completitud` (líneas 317-325), capturar también `carencias_total` y `carencias_por_tipo` del dict `audit`:
   ```python
   carencias_total = audit.get("total_carencias", 0)
   pending_tasks_audit = audit.get("pending_tasks", []) or []
   carencias_por_tipo: dict[str, int] = {}
   for task in pending_tasks_audit:
       tipo = (getattr(task, "tipo", "") or
               (task.get("context", {}).get("tipo") if isinstance(task, dict) else "") or
               (task.get("tipo", "") if isinstance(task, dict) else ""))
       if tipo:
           carencias_por_tipo[tipo] = carencias_por_tipo.get(tipo, 0) + 1
   ```
2. Ampliar el primer `return` (líneas 329-335) para incluir los dos campos nuevos:
   ```python
   return {
       "completed": fisicos_completos,
       "pending": fisicos_incompletos,
       "total": fisicos_total,
       "exists": False,
       "source": "auditoria_fisica",
       "carencias_total": carencias_total,
       "carencias_por_tipo": carencias_por_tipo,
   }
   ```
3. Ampliar el segundo `return` (líneas 354-360) de forma análoga (manteniendo todos los campos existentes + los dos nuevos).
4. El `return` final del `except` (línea 362) se mantiene sin cambios — cuando `_processed_blocks.json` está corrupto, no se pueden computar carencias; el dict `{"error": ..., "exists": True}` se mantiene (B3.2 backward compatible — los consumidores existentes siguen funcionando).
5. No tocar `do_GET`, `do_POST`, `_handle_*`, `_read_pending_tasks` (factor 6).

**Verificación mecánica (criterios B3.1, B3.2).**
```bash
# B3.1 + B3.2 — /status devuelve los 5 campos antiguos + los 2 nuevos:
curl -s http://localhost:8088/status | python3 -c "import sys,json; d=json.load(sys.stdin); print('claves:', sorted(d.keys())); print('carencias_total:', d.get('carencias_total')); print('carencias_por_tipo:', d.get('carencias_por_tipo'))"
# Esperado: claves contiene completed, pending, total, exists, source, carencias_total, carencias_por_tipo.
#           carencias_total: 63 (o el real), carencias_por_tipo: {'header_bloque': 13, 'resumen_bloque': 15, 'auxiliar_bloque': 34, 'seccion_estado': 1}.

# B3.1 — el código declara los campos:
grep -nE "carencias_total|carencias_por_tipo" mini-services/pipeline-daemon/index.py
# Esperado: >=2 coincidencias (las dos keys en los dos return de _read_status).

# B3.2 — backward compatible:
curl -s http://localhost:8088/status | python3 -c "import sys,json; d=json.load(sys.stdin); assert d['completed']>=0 and d['pending']>=0 and d['total']>=0 and isinstance(d['exists'],bool) and isinstance(d['source'],str); print('OK B3.2 backward compat')"
# Esperado: OK B3.2 backward compat.
```

---

### F5 — Daemon expone `POST /despachar-pending-tasks` (B4.1, B4.2)

**Objetivo.** Añadir al `Handler.do_POST` una rama `if self.path == "/despachar-pending-tasks"` que invoque `server_self._handle_despachar_pending_tasks(body)`. El nuevo handler lee las pending_tasks del workspace, itera `despachar_por_tipo` (función ya implementada en `pipeline_d7.py` línea 61, v7.1.0), re-audita llamando a `auditar_completitud` y devuelve `{despachadas, exitosas, fallidas, detalles, carencias_restantes}`.

**Archivos tocados.** `mini-services/pipeline-daemon/index.py` (quirúrgico en `Handler.do_POST` líneas 124-147 + nuevo método `_handle_despachar_pending_tasks` tras `_handle_pipeline_run`). 1 archivo, 0 archivos nuevos, 1 símbolo nuevo (`_handle_despachar_pending_tasks`).

**Tareas.**
1. En `Handler.do_POST` (líneas 124-147), insertar ANTES del `# 404` (línea 146) la rama:
   ```python
   # v7.1.1 B4: endpoint para despachar las pending_tasks vía D7.
   if self.path == "/despachar-pending-tasks":
       self._send_json(server_self._handle_despachar_pending_tasks(body))
       return
   ```
2. Añadir el método `_handle_despachar_pending_tasks` a `PipelineDaemonServer`, tras el nuevo `_handle_auditar_workspace` (añadido en F3). Pseudocódigo:
   ```python
   def _handle_despachar_pending_tasks(self, body: dict) -> dict:
       """POST /despachar-pending-tasks → v7.1.1 B4: despachar pending_tasks vía D7.

       Itera ``despachar_por_tipo`` (pipeline_d7.py) sobre las pending_tasks
       del workspace, re-audita llamando a ``auditar_completitud`` (que
       persiste el nuevo _pending_tasks.json, F2) y devuelve el conteo de
       carencias restantes para que el Gauntlet GH-08 decida el cierre.
       """
       workspace_dir = body.get("workspace_dir", "") or str(self._workspace_dir)
       max_iter = body.get("max_iter", 1)  # 1 iter por llamada; el bucle lo controla el llamador
       try:
           from contexto_zai.pipeline_auditoria import AuditorWorkspace
           from contexto_zai.pipeline_d7 import despachar_por_tipo
           from contexto_zai.models import SubagentTask
           audit = AuditorWorkspace.auditar_completitud(workspace_dir)
           pending = audit.get("pending_tasks", []) or []
           despachadas = 0; exitosas = 0; fallidas = 0; detalles = []
           for task in pending[:max_iter]:
               despachadas += 1
               try:
                   ok = despachar_por_tipo(task, workspace_dir)
                   if ok:
                       exitosas += 1
                       detalles.append({"task_id": getattr(task, "task_id", "?"), "ok": True})
                   else:
                       fallidas += 1
                       detalles.append({"task_id": getattr(task, "task_id", "?"), "ok": False, "razon": "no despachada (sin tipo o tipo fuera de tabla)"})
               except Exception as e:
                   fallidas += 1
                   detalles.append({"task_id": getattr(task, "task_id", "?"), "ok": False, "error": str(e)})
           # Re-auditar tras despachar para devolver carencias_restantes (B4.2):
           re_audit = AuditorWorkspace.auditar_completitud(workspace_dir)
           carencias_restantes = re_audit.get("total_carencias", 0)
           # Si quedan carencias, el estado del daemon pasa a waiting_for_agent (B5.2):
           if carencias_restantes > 0:
               self._persistir_daemon_status(
                   status="waiting_for_agent",
                   completados=len(re_audit.get("completos", [])),
                   pendientes=len(re_audit.get("incompletos", [])),
                   total_bloques=len(re_audit.get("completos", [])) + len(re_audit.get("incompletos", [])),
                   total_carencias=carencias_restantes,
               )
           else:
               self._persistir_daemon_status(
                   status="done",
                   completados=len(re_audit.get("completos", [])),
                   pendientes=0,
                   total_bloques=len(re_audit.get("completos", [])),
                   total_carencias=0,
               )
           return {
               "despachadas": despachadas,
               "exitosas": exitosas,
               "fallidas": fallidas,
               "detalles": detalles,
               "carencias_restantes": carencias_restantes,
           }
       except Exception as e:
           log.exception("despachar_pending_tasks falló")
           return {"error": f"despachar_pending_tasks falló: {e}"}
   ```
3. El handler invoca `despachar_por_tipo` por cada pending_task (B4.1) — función ya implementada en `pipeline_d7.py` línea 61. No se reescribe el D7 (factor 6).
4. El handler re-audita al final (B4.2) llamando a `auditar_completitud` (que tras F2 persiste `_pending_tasks.json` con el nuevo conteo).
5. `max_iter` por defecto es 1: cada llamada HTTP despacha 1 pending_task. El bucle GH-08 (5 iteraciones) lo controla el llamador (el agente CZAI o el script de Gauntlet) — ver F7 y §6.
6. No tocar `despachar_por_tipo`, `TIPO_A_MODULO`, `_bucle_d7_completitud`, `_construir_pending_task_d7_corregido` (factor 6).
7. La invocación a `self._persistir_daemon_status` (método nuevo de F6) se resuelve en F6 — si F5 se ejecuta antes que F6 en el mismo patch, dejar el método con `getattr(self, "_persistir_daemon_status", None)` o un `_PersistirDaemonStatusShim` interno. **Orden de implementación recomendado:** definir el método `_persistir_daemon_status` (F6) en el mismo parche que `_handle_despachar_pending_tasks` (F5), para evitar el shim. NH23 permite tocar el archivo `index.py` una sola vez con todos los handlers nuevos.

**Verificación mecánica (criterios B4.1, B4.2).**
```bash
# B4.1 — el endpoint está declarado y consume despachar_por_tipo:
grep -nE "despachar-pending-tasks|despachar_por_tipo" mini-services/pipeline-daemon/index.py
# Esperado: >=2 coincidencias (la rama en do_POST + la invocación dentro del handler).

# B4.1 — el endpoint responde 200:
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8088/despachar-pending-tasks -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\",\"max_iter\":1}"
# Esperado: 200 (v7.1.0: 404).

# B4.1 — el cuerpo devuelve despachadas, exitosas, fallidas, detalles:
curl -s -X POST http://localhost:8088/despachar-pending-tasks -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\",\"max_iter\":1}" | python3 -c "import sys,json; d=json.load(sys.stdin); print('claves:', sorted(d.keys()))"
# Esperado: claves contiene despachadas, exitosas, fallidas, detalles, carencias_restantes.

# B4.2 — carencias_restantes está presente:
curl -s -X POST http://localhost:8088/despachar-pending-tasks -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\",\"max_iter\":1}" | python3 -c "import sys,json; d=json.load(sys.stdin); assert isinstance(d.get('carencias_restantes'), int); print('carencias_restantes:', d['carencias_restantes'])"
# Esperado: carencias_restantes: >=0 (int).
```

---

### F6 — Daemon persiste `_daemon_status.json` tras operaciones que cambian el workspace (B5.1, B5.2)

**Objetivo.** Añadir a `PipelineDaemonServer` el método `_persistir_daemon_status(status, completados, pendientes, total_bloques, total_carencias)` que escribe `_daemon_status.json` con `encoding="utf-8"` y esquema `{status, completados, pendientes, total_bloques, total_carencias, timestamp, updated_at}`. Invocarlo al final de `_handle_generar_archivos`, `_handle_collect_responses` y `_handle_despachar_pending_tasks` (creado en F5). El campo `status` toma valores `running` (operación en curso o workspace sin carencias pero con pendientes físicos), `waiting_for_agent` (hay carencias tras agotar MAX_ITER) o `done` (auditoría sin carencias) — B5.2.

**Archivos tocados.** `mini-services/pipeline-daemon/index.py` (nuevo método `_persistir_daemon_status` en `PipelineDaemonServer` + 3 invocaciones en `_handle_generar_archivos` línea 272, `_handle_collect_responses` línea 246, `_handle_despachar_pending_tasks` nuevo de F5). 1 archivo, 0 archivos nuevos, 1 símbolo nuevo (`_persistir_daemon_status`).

**Tareas.**
1. Añadir el método `_persistir_daemon_status` a `PipelineDaemonServer`, tras `_read_status` (después de la línea 362). Pseudocódigo:
   ```python
   def _persistir_daemon_status(self, status: str, completados: int,
                                pendientes: int, total_bloques: int,
                                total_carencias: int) -> None:
       """v7.1.1 B5: persistir _daemon_status.json tras operaciones que cambian el workspace.

       Valores de ``status`` (B5.2): ``running`` (operación en curso o workspace
       con pendientes físicos pero sin carencias activas), ``waiting_for_agent``
       (hay carencias tras agotar MAX_ITER), ``done`` (auditoría sin carencias).
       Mantiene los campos existentes (``status``, ``total_bloques``,
       ``completados``, ``pendientes``, ``timestamp``) y añade ``total_carencias``
       y ``updated_at`` (ISO8601 UTC). Backward compatible.
       """
       from datetime import datetime, timezone
       path = self._workspace_dir / "_daemon_status.json"
       payload = {
           "status": status,
           "total_bloques": total_bloques,
           "completados": completados,
           "pendientes": pendientes,
           "total_carencias": total_carencias,
           "timestamp": int(time.time()),
           "updated_at": datetime.now(timezone.utc).isoformat(),
       }
       try:
           path.write_text(
               json.dumps(payload, ensure_ascii=False, indent=2),
               encoding="utf-8",
           )
       except Exception as e:
           log.warning("v7.1.1 B5: no se pudo persistir _daemon_status.json: %s", e)
   ```
2. En `_handle_generar_archivos` (líneas 248-272), ANTES del `return result` de la línea 269 (o tras él, antes del `except`), invocar `_persistir_daemon_status` con los valores que resultan de la operación. Si la operación no cambia carencias (genera archivos pero no re-audita), persistir con `status="running"` y los conteos actuales (leer `_read_status` reusándolo o re-auditar). Para minimizar acoplamiento, la invocación puede ser:
   ```python
   try:
       from contexto_zai.pipeline_auditoria import AuditorWorkspace
       post_audit = AuditorWorkspace.auditar_completitud(self._workspace_dir)
       self._persistir_daemon_status(
           status="running",
           completados=len(post_audit.get("completos", [])),
           pendientes=len(post_audit.get("incompletos", [])),
           total_bloques=len(post_audit.get("completos", [])) + len(post_audit.get("incompletos", [])),
           total_carencias=post_audit.get("total_carencias", 0),
       )
   except Exception as e:
       log.warning("v7.1.1 B5: post-generar_archivos: persistencia falló: %s", e)
   ```
3. En `_handle_collect_responses` (líneas 219-246), invocar de forma análoga al final del handler (antes del `return` exitoso).
4. En `_handle_despachar_pending_tasks` (creado en F5), la invocación ya está dentro del handler (ver F5, paso 2) — decide `waiting_for_agent` o `done` según `carencias_restantes`.
5. No tocar `do_GET`, `do_POST`, `_handle_ampliar_contexto`, `_handle_pipeline_run`, `_handle_auditar_workspace`, `_read_status`, `_read_pending_tasks` más allá de las invocaciones nuevas (factor 6).
6. Usar `pathlib.Path`, `encoding="utf-8"`, `ensure_ascii=False` (NH29 P2, P3).
7. `time` ya está importado al inicio del módulo (línea 36). `datetime` y `timezone` se importan dentro del método (lazy import, patrón ya existente en el módulo).

**Verificación mecánica (criterios B5.1, B5.2).**
```bash
# B5.1 — la persistencia está declarada:
grep -nE "_daemon_status.json|_persistir_daemon_status" mini-services/pipeline-daemon/index.py
# Esperado: >=2 coincidencias (método + invocaciones en los 3 handlers).

# B5.1 — tras invocar /generar-archivos, _daemon_status.json refleja total_carencias actualizado:
curl -s -X POST http://localhost:8088/generar-archivos -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\"}" > /dev/null
python3 -c "import json; d=json.load(open('/home/z/my-project/contexto_recuperacion/_daemon_status.json',encoding='utf-8')); print('status:', d['status'], 'completados:', d['completados'], 'total_carencias:', d.get('total_carencias'))"
# Esperado: status: running, completados: 8 (coincide con /status), total_carencias: 63 (o el real).

# B5.1 — /status y _daemon_status.json coinciden (no más discrepancia 9 vs 8):
curl -s http://localhost:8088/status | python3 -c "import sys,json; print('status completed:', json.load(sys.stdin)['completed'])"
python3 -c "import json; print('daemon_status completados:', json.load(open('/home/z/my-project/contexto_recuperacion/_daemon_status.json',encoding='utf-8'))['completados'])"
# Esperado: ambos coinciden (8 y 8, o el valor real auditado).

# B5.2 — los valores waiting_for_agent|done|running están declarados:
grep -nE "waiting_for_agent|\"done\"|\"running\"" mini-services/pipeline-daemon/index.py
# Esperado: >=3 coincidencias.

# B5.2 — tras un despacho que deja carencias, _daemon_status.json["status"] es waiting_for_agent:
curl -s -X POST http://localhost:8088/despachar-pending-tasks -H "Content-Type: application/json" -d "{\"workspace_dir\":\"/home/z/my-project/contexto_recuperacion\",\"max_iter\":1}" > /dev/null
python3 -c "import json; d=json.load(open('/home/z/my-project/contexto_recuperacion/_daemon_status.json',encoding='utf-8')); print('status:', d['status'])"
# Esperado: status: waiting_for_agent (si quedan carencias tras 1 despacho) o done (si se cerraron).
```

---

### F7 — Cierre formal: Gauntlet determinista + diff cero + sentencia de lanzamiento

**Objetivo.** Cerrar el ciclo DCEPI v7.1.1 con veredicto Gauntlet (GH-07, ejecución mecánica), cierre GH-08 (`carencias_total == 0` tras MAX_ITER=5), empaquetado de la entrega, generación del script `update_czai.ps1` desde la plantilla v1.1, diff cero zip↔repo↔GitHub y emisión de la sentencia de lanzamiento PowerShell para el Director.

**Archivos tocados.** Ninguno nuevo (cierre formal). Se actualiza `worklog.md` (NH20: append-only por debajo de `--- ENTRADAS ---`). Se genera `download/contexto_zai_v7.1.1.zip` y `download/MANIFIESTO_ENTREGA.txt`. Se instancia `contexto_zai/update_czai.ps1` desde la plantilla.

**Tareas.**
1. **Gauntlet GH-07 (ejecución mecánica).** Ejecutar los 20 comandos de la spec §5 (uno por criterio) sobre datos reales del workspace `/home/z/my-project/contexto_recuperacion/`. Cada comando registra `{presente: bool, fuente: "comando ejecutado", ejecucion: "salida real con timestamp"}`. El veredicto global es verde si y solo si los 20 criterios tienen `presente: true`.
2. **Cierre GH-08 (carencias_total == 0).** Ejecutar el bucle de despacho (5 iteraciones máximas):
   ```
   POST /auditar-workspace  → total_carencias: N (línea base)
   for i in 1..5:
       POST /despachar-pending-tasks (max_iter=N)  → carencias_restantes: R
       if R == 0: break
   GET /status  → carencias_total, daemon_status
   ```
   - **Cierre verde:** `carencias_total == 0` y `daemon_status == "done"` → empaquetar.
   - **Cierre amarillo:** `carencias_total > 0` tras 5 iteraciones y `daemon_status == "waiting_for_agent"` → escalar al Director con informe A1 (qué falló → qué se diagnosticó → cómo se corrigió → qué se implementó, por cada iteración — `dcepi.md` §5 línea 216). No empaquetar hasta resolución del Director.
3. **Barrido anti-retirados (criterio 19).** Verificar que la nueva spec no contiene las tres notaciones retiradas del método en ciclos previos:
   ```bash
   grep -cE "PRESCR.{0,3}TIVA|GUARD.{0,3}AIL|taxonom.{0,3}de 18 aspectos" contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.1.md
   # Esperado: 0.
   ```
4. **Alcance por archivos (criterio 18).** Verificar que la implementación tocó exactamente 3 archivos:
   ```bash
   git diff --name-only HEAD
   # Esperado (en este orden o equivalente):
   # contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.md
   # contexto_zai/pipeline_auditoria.py
   # mini-services/pipeline-daemon/index.py
   ```
   0 archivos nuevos, 0 eliminados. La spec v7.1.1 y el plan v7.1.1 (`Documentos/spec_recuperacion_contexto_v7.1.1.md`, `Documentos/plan_refactorizacion_v7.1.1.md`) son documentos de cierre y no se contabilizan como "archivos modificados" del código.
5. **Instanciar `update_czai.ps1`** desde `estrategia/plantillas/plantilla_script_entrega_proyecto.ps1` v1.1 (NH24, R5/R6). Sustituir marcadores `<<...>>`:
   - `NOMBRE_PROYECTO`: `contexto_zai`
   - `VERSION_ENTREGA`: `7.1.1`
   - `RUTA_LOCAL_PROYECTO`: `C:\Python\Proyectos\contexto_zai`
   - `REPO_GITHUB`: `https://github.com/Juank6507/contexto_zai.git`
   - `RAMA_PRINCIPAL`: `main`
   - `ARCHIVOS_ENTREGA`: las 3 rutas relativas modificadas + el plan v7.1.1 + la spec v7.1.1 + `update_czai.ps1`.
   - `SENTENCIAS_PRUEBA`: los 20 comandos del Gauntlet (uno por criterio), adaptados a `python` (Windows) con `cd /d $RutaLocalProyecto`.
   - `TESTS_E2E`: el bucle de despacho GH-08 (5 iteraciones de `/despachar-pending-tasks` contra el workspace real del Director).
   - `CONDICIONES_PREVIAS`: `python --version`, `python -c "from contexto_zai.pipeline_auditoria import AuditorWorkspace"` (auto-config).
   - `FUENTE_DATOS`: `workspace contexto_recuperacion con 22 bloques + 47 auxiliares + ~63 carencias reales`.
6. **Empaquetar entrega** en `/home/z/my-project/download/contexto_zai_v7.1.1.zip` con `MANIFIESTO_ENTREGA.txt` (SHA256 de cada archivo, umbral cero — GH-06). Incluir `update_czai.ps1`, los 3 archivos modificados, la spec v7.1.1, el plan v7.1.1, y `retorno/documento_consolidado.md` (R1/NH26).
7. **Worklog.** Añadir entrada de sesión v7.1.1 por debajo de `--- ENTRADAS ---` (NH20): cierre de D, C, E, P con checklists íntegras; implementación de las 7 fases con evidencias (greps + curl + python); veredicto JSON del Gauntlet; cierre GH-08 (verde o amarillo con escalado).
8. **Diff cero.** `git diff` entre el repositorio local actualizado y la entrega (`download/contexto_zai_v7.1.1.zip` descomprimido) debe ser vacío. Archivar DIFF en `/home/z/my-project/upload/DIFF_ENTREGA_contexto_zai_v7.1.1.txt`.
9. **Veredicto JSON final asentado.** Generar `download/veredicto_gauntlet_v7.1.1.json` con schema fijo del DCEPI: `{aprobado: bool, items_fallados: [], motivo: "", vuelve_a: "", comandos_fallidos: []}`. Si `aprobado: false`, no empaquetar; volver a I.

**Verificación mecánica (criterios NH25, NH29, GH-08, Factor 6, Alcance, Barrido, Criterios verificables).**
```bash
# NH25 — datos reales del workspace (no mocks):
python3 -c "import sys; sys.path.insert(0,'/home/z/my-project'); from contexto_zai.pipeline_auditoria import AuditorWorkspace; r=AuditorWorkspace.auditar_completitud('/home/z/my-project/contexto_recuperacion'); print('bloques:', len(r['completos'])+len(r['incompletos']), 'carencias:', r['total_carencias'])"
# Esperado: bloques: 22 carencias: >0 (conteo real).

# NH29 — portabilidad dual (pathlib + encoding=utf-8, sin sed/awk):
grep -nE "pathlib|encoding=.utf-8." contexto_zai/pipeline_auditoria.py mini-services/pipeline-daemon/index.py
# Esperado: coincidencias en ambos archivos.
grep -nE "sed |awk |xargs" contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.1.md
# Esperado: 0.

# GH-08 — cierre carencias_total == 0 tras MAX_ITER=5:
grep -nE "MAX_ITER|waiting_for_agent|carencias_total == 0|carencias_restantes" mini-services/pipeline-daemon/index.py
# Esperado: >=2 coincidencias.

# Factor 6 — los conteos se mantienen idénticos a v7.1.0:
grep -cE "_ciclo_w3\b" contexto_zai/pipeline_w3.py
# Esperado: 5 (sin cambios).
grep -cE "PROMPT_FUSIONADO_W1W2W3" contexto_zai/pipeline_w3.py
# Esperado: >=1 (sin cambios).
grep -cE "def despachar_por_tipo|TIPO_A_MODULO" contexto_zai/pipeline_d7.py
# Esperado: >=2 (sin cambios; 11 coincidencias totales en v7.1.0).
grep -cE "auditar_workspace_completo" contexto_zai/pipeline_auditoria.py
# Esperado: 5 (sin cambios).

# Alcance por archivos — exactamente 3 archivos modificados:
git diff --name-only HEAD | wc -l
# Esperado: 3 (la spec v7.1.0, pipeline_auditoria.py, index.py). Los documentos de cierre no se contabilizan.

# Barrido anti-retirados:
grep -cE "PRESCR.{0,3}TIVA|GUARD.{0,3}AIL|taxonom.{0,3}de 18 aspectos" contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.1.md
# Esperado: 0.

# Criterios verificables — los 20 criterios de la spec §5 tienen comando mecánico:
grep -cE "^\| \*\*B[1-7]\.|^\| \*\*NH2[59]\|^\| \*\*GH-08\|^\| \*\*Factor 6\|^\| \*\*Alcance|^\| \*\*Barrido|^\| \*\*Criterios" contexto_zai/Documentos/spec_recuperacion_contexto_v7.1.1.md
# Esperado: 20.
```

---

## 4. Lo que NO se toca (factor 6 de protección — `dcepi.md` §5 línea 115)

> v7.1.1 es quirúrgica (NH18, `contrato.md` línea 29). Lo siguiente NO se toca en ninguna fase.

### Grafo de la cascada (N1→N2→N3)
- `contexto_zai/pipeline_cascada.py:CascadaAccesoLLM` — sin cambios.

### Ciclo interno del W3 con Crítico
- `contexto_zai/pipeline_w3.py:CicloW3._ciclo_w3` (método privado original) — sin cambios.
- `CicloW3.ejecutar_subagente_generacion` (método público v7.1.0) — sin cambios.
- `PROMPT_FUSIONADO_W1W2W3` — sin cambios.
- Los 4 prompts v7.1.0: `PROMPT_OBJETIVO_DESDE_RESUMENES`, `PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES` — sin cambios.
- Los 4 validadores v7.1.0: `_validar_objetivo_critico`, `_validar_d4_critico`, `_validar_a3_critico`, `_validar_a4_critico` — sin cambios.
- `MAX_ITER_W3=5` (`config.py` línea 106) — sin cambios.

### Bucle D7 existente
- `contexto_zai/pipeline_d7.py:TIPO_A_MODULO` (tabla de enrutamiento, 12 entradas, línea 45) — sin cambios. F5 la INVOCAno la reescribe.
- `contexto_zai/pipeline_d7.py:despachar_por_tipo` (función, línea 61) — sin cambios. F5 la invoca.
- `_bucle_d7_completitud` (grafo: detectar → construir → ejecutar → re-auditar) — sin cambios.

### Subproceso de archivos (4 pasos)
- `contexto_zai/pipeline_archivos.py:SubprocesoArchivos._generar_archivos_recuperacion` — sin cambios.
- `EstadoGenerator._build_d2`, `_build_d3`, `_build_a1`, `_build_a2`, `_build_d4`, `_build_a3`, `_build_a4`, `_extraer_objetivo_de_bloques`, `_extraer_objetivo_de_worklog`, `_extraer_objetivo_de_documentacion` — sin cambios.

### Los 7 pasos del pipeline
- `contexto_zai/pipeline.py:ContextoPipeline.run` y su orden conciliado — sin cambios.

### API pública de `ContextoPipeline`
- `run`, `ampliar_contexto`, `collect_responses`, `query_context`, `status`, `export_context`, `import_context` — sin cambios en firma.

### Modelos
- `contexto_zai/models.py:ThematicBlock.period_str` (F2 ya implementado en v7.1.0, líneas 70/123/210 con `strftime("%Y-%m-%d %H:%M")`) — sin cambios. B6 es enmienda de la SPEC, no del código.
- `contexto_zai/models.py:SubagentTask.tipo` — sin cambios.
- `Exchange`, `Message`, `MessageRole` — sin cambios.

### Otros mini-servicios
- `mini-services/worker-cascade/`, `mini-services/subagent-proxy/`, `mini-services/jwt-bridge/`, `mini-services/task-bridge/`, `mini-services/pipeline-runner/` — sin cambios.
- `contexto_zai/platforms/zai/*` — sin cambios.

### Otros generadores y auditores
- `DecisionesGenerator`, `IndiceGenerator`, `ResumenesGenerator`, `ContextoGenerator`, `BloqueGenerator`, `PlaceholderReplacer` — sin cambios.
- `AuditorWorkspace.auditar_workspace_completo`, `auditar_bloques`, `auditar_metadata`, `auditar_calidad`, `sincronizar_registro`, `ProgressMonitor` — sin cambios. F2 solo añade persistencia DENTRO de `auditar_completitud` (no en `auditar_workspace_completo`).

### Handler no afectados del daemon
- `Handler.do_GET`, `Handler.do_OPTIONS`, `_handle_ampliar_contexto`, `_handle_pipeline_run`, `_read_pending_tasks` — sin cambios más allá de los insertos puntuales de F3-F6.

---

## 5. Portabilidad dual NH29 — checklist P1-P6 (`contrato.md` línea 40)

> La portabilidad dual viaja SIEMPRE dentro del ítem (c). Esta es la sede operativa (NH29, v1.7).

- **[P1] Imports sin rutas absolutas ni dependencias exclusivas de un solo entorno.**
  - **Cómo se cumple en el plan:** F2 solo añade `from datetime import datetime, timezone` (stdlib) dentro de `auditar_completitud` (lazy import, patrón existente). F3-F6 añaden `from contexto_zai.pipeline_auditoria import AuditorWorkspace`, `from contexto_zai.pipeline_d7 import despachar_por_tipo`, `from contexto_zai.models import SubagentTask` (lazy imports dentro de handlers, patrón existente en `_handle_generar_archivos` línea 262). El daemon ya usa `sys.path.insert(0, "/home/z/my-project")` (línea 42) y `from contexto_zai.config import WORKSPACE_OUTPUT_DIR` (línea 44) — patrón existente respetado. No se añaden imports de terceros.
  - **Verificación:** `grep -nE "^import |^from " mini-services/pipeline-daemon/index.py contexto_zai/pipeline_auditoria.py` → solo stdlib + `contexto_zai.*`.

- **[P2] Rutas relativas a la raíz del proyecto; separadores portátiles (`pathlib.Path`).**
  - **Cómo se cumple en el plan:** F2 construye `_pending_path = Path(workspace_dir) / "_pending_tasks.json"` (operador `/` portable en Windows y Linux). F6 construye `path = self._workspace_dir / "_daemon_status.json"` (igual). El `workspace_dir` del daemon viene del body o del default `WORKSPACE_OUTPUT_DIR` (que es un `Path` de `config.py`). Ningún literal de ruta con barra invertida ni de disco `C:\`.
  - **Verificación:** `grep -nE "Path\(.*\) / " contexto_zai/pipeline_auditoria.py mini-services/pipeline-daemon/index.py` → uso del operador `/` de `pathlib`.

- **[P3] Textos y código en UTF-8 sin BOM; escrituras con `encoding="utf-8"` declarada.**
  - **Cómo se cumple en el plan:** F2 escribe con `_pending_path.write_text(json.dumps(..., ensure_ascii=False, indent=2), encoding="utf-8")`. F6 idem. El patrón ya existe en `_read_pending_tasks` (línea 304: `path.read_text(encoding="utf-8")`). `ensure_ascii=False` preserva tildes (patrón existente en `_send_json` línea 93).
  - **Verificación:** `grep -nE "encoding=.utf-8." mini-services/pipeline-daemon/index.py contexto_zai/pipeline_auditoria.py` → coincidencias en los puntos de escritura nuevos.

- **[P4] Fines de línea LF.**
  - **Cómo se cumple en el plan:** los archivos Python se entregan con LF (sin CRLF). v7.1.1 no introduce CRLF. El script de entrega (NH24, plantilla v1.1) normaliza en el paso 7 (`Expand-Zip`) y el paso 10 (`Re-CleanAndExpand`).
  - **Verificación:** `python3 -c "d=open('mini-services/pipeline-daemon/index.py','rb').read(); print('CRLF count:', d.count(b'\r\n'))"` → 0. Igual para `pipeline_auditoria.py` y `spec_recuperacion_contexto_v7.1.md`.

- **[P5] Sentencias de prueba y tests del baremo ejecutables en AMBOS entornos (Linux + Windows).**
  - **Cómo se cumple en el plan:** todos los comandos de verificación de F1-F7 usan `curl` (disponible en Windows 10+ nativo y en Linux), `python3 -c "..."` (o `python -c` en Windows), y `grep -nE` (Git Bash en Windows, nativo en Linux). Ningún comando del baremo usa `sed`, `awk`, `xargs`, ni rutas con barra invertida. Los `curl` usan `-d "{...}"` con comillas dobles escapadas (`\"`) que funcionan en ambos shells.
  - **Verificación (sobre los archivos de implementación, no sobre documentos):** `grep -nE "sed |awk |xargs" mini-services/pipeline-daemon/index.py contexto_zai/pipeline_auditoria.py` → 0 (los archivos de código no contienen llamadas a `sed`/`awk`/`xargs` como subprocesos). La revisión de los comandos del baremo (F1-F7) es por inspección: ninguno invoca `sed`/`awk`/`xargs` como comando — los únicos usos literales de esas palabras en este plan están en este mismo párrafo (que las prohíbe) y en el §5 P5 anterior (que las enumera como prohibidas), no en comandos ejecutables del baremo.

- **[P6] Ningún comando del baremo que solo exista en uno de los dos entornos.**
  - **Cómo se cumple en el plan:** `curl`, `python3`/`python`, `grep`/`findstr`, `pathlib.Path` existen en ambos. El daemon usa `http.server` de la stdlib (multiplataforma). No se usa `os.fork`, `signal.SIGKILL`, ni nada Unix-only. El `signal.SIGTERM`/`SIGINT` del `main()` (líneas 378-379) funciona en Windows (Python traduce).
  - **Verificación:** `grep -nE "os\.fork|SIGKILL|/tmp/|/var/" mini-services/pipeline-daemon/index.py contexto_zai/pipeline_auditoria.py` → 0.

---

## 6. Cierre Gauntlet GH-08 (`spec_estrategia_v1.8.md` línea 87; `dcepi.md` §5 línea 216)

> GH-08: contraste auditoría↔workspace sin pendientes antes de `done`. El veredicto proviene de EJECUCIÓN mecánica (GH-07), no de asentimiento.

### Condición de cierre

El ciclo v7.1.1 se considera `done` **si y solo si** tras reiterar `POST /despachar-pending-tasks` (máximo `MAX_ITER=5` iteraciones, reutilizando `MAX_ITER_D7=5` de `config.py` línea 115) el endpoint `/status` reporta `carencias_total == 0`.

### Flujo del cierre (lo ejecuta F7, paso 2)

1. `POST /auditar-workspace` → devuelve `total_carencias: N` (típicamente 63 en el workspace actual).
2. Bucle `for i in range(MAX_ITER)`:
   - `POST /despachar-pending-tasks` (con `max_iter=N` para despachar todas las pending_tasks en una sola llamada) → devuelve `{despachadas, exitosas, fallidas, detalles, carencias_restantes}`.
   - Si `carencias_restantes == 0`: salir del bucle, `_daemon_status.json["status"] = "done"`.
   - Si `carencias_restantes > 0` y `i < MAX_ITER-1`: reiterar.
   - Si `carencias_restantes > 0` y `i == MAX_ITER-1`: `_daemon_status.json["status"] = "waiting_for_agent"`, devolver el estado al agente.
3. Si el daemon devuelve `waiting_for_agent`, el agente escala al Director con el informe D7 (qué falló → qué se diagnosticó → cómo se corrigió → qué se implementó, por cada iteración — `dcepi.md` §5 línea 216 / A1).

### Por qué MAX_ITER=5 y no infinito

`MAX_ITER_D7=5` ya está conciliado en `config.py` (v6.14 F3, línea 115) y reutilizado por el W3 (`MAX_ITER_W3=5`, línea 106). v7.1.1 reutiliza el mismo techo para no introducir una constante nueva (NH21: sin hardcoding). Si 5 iteraciones no cierran, es señal de que una carencia requiere acción del Director (ej. el LLM proxy cayó y las `resumen_bloque`/`auxiliar_bloque` no se pueden regenerar) — no de que falten más iteraciones.

### Verificación del cierre

```bash
# Tras 5 iteraciones máximas de despacho:
curl -s http://localhost:8088/status | python3 -c "import sys,json; d=json.load(sys.stdin); print('carencias_total:', d.get('carencias_total'))"
python3 -c "import json; print('daemon_status:', json.load(open('/home/z/my-project/contexto_recuperacion/_daemon_status.json',encoding='utf-8'))['status'])"
# Cierre verde: carencias_total: 0, daemon_status: done
# Cierre amarillo (escala al Director): carencias_total: >0, daemon_status: waiting_for_agent
```

### Veredicto Gauntlet (GH-07 — ejecución mecánica, no asentimiento)

El veredicto del Gauntlet de terminación para v7.1.1 se construye campo `ejecucion` por cada uno de los 20 criterios de la spec §5: cada criterio registra `{presente: bool, fuente: "comando ejecutado", ejecucion: "salida real con timestamp"}`. El veredicto global es verde si y solo si los 20 criterios tienen `presente: true` Y el cierre GH-08 anterior es verde (o amarillo con escalado documentado). El paquete se empaqueta solo con veredicto verde (NH27, `contrato.md` línea 38; GH-06 inventario recursivo zip↔repo↔manifiesto).

---

## 7. Sentencia de lanzamiento PowerShell para el Director

> Referencia: `estrategia/plantillas/plantilla_script_entrega_proyecto.ps1` v1.1 (12 pasos del Director). La sentencia extrae `update_czai.ps1` del `.zip` descargado y lo ejecuta con los parámetros del proyecto. El Director la pega en PowerShell (Windows) tras descargar `contexto_zai_v7.1.1.zip` en `Descargas`.

```powershell
$z = Join-Path $env:USERPROFILE "Downloads\contexto_zai_v7.1.1.zip"
$t = Join-Path $env:TEMP "czai_v711_release"
if (Test-Path $t) { Remove-Item $t -Recurse -Force }
Expand-Archive -Path $z -DestinationPath $t -Force
& (Join-Path $t "update_czai.ps1") -ZipPath $z -RepoDir "C:\Python\Proyectos\contexto_zai"
```

**Notas operativas para el Director (NH29, NH24):**

- La sentencia asume que el Director ha descargado `contexto_zai_v7.1.1.zip` en `%USERPROFILE%\Downloads` (paso 1 de los 12). Si lo descargó en otra carpeta, ajustar `$z`.
- `$t` es un directorio temporal que se limpia antes de cada ejecución (paso 6 de los 12 — `Remove-RepoLocal` en el script).
- `update_czai.ps1` está instanciado desde la plantilla v1.1 con los marcadores sustituidos (NH24, R6): `NOMBRE_PROYECTO=contexto_zai`, `VERSION_ENTREGA=7.1.1`, `RUTA_LOCAL_PROYECTO=C:\Python\Proyectos\contexto_zai`, `REPO_GITHUB=https://github.com/Juank6507/contexto_zai.git`, `RAMA_PRINCIPAL=main`.
- El script completa los 12 pasos del Director automáticamente: (1) descarga manual, (2) `Find-ZipInFolder`, (3) `Find-RepoLocal`, (4) `Confirm-Values` (Enter = aceptar valores detectados), (5) confirmación, (6) `Remove-RepoLocal` (conserva `.git`), (7) `Expand-Zip`, (8) `Test-Contenido` + `Test-Precondiciones` + `Test-Funcionamiento` + `Test-Portabilidad` (C1-C8), (9) si pasa 100% → siguiente; si no → `Emit-TxtInforme` con `.txt` legible y vuelta al DCEPI (umbral cero), (10) `Re-CleanAndExpand`, (11) `Invoke-GitCommit` + `Invoke-GitPush`, (12) `Invoke-DiffCheck` (diff triple `.zip` ↔ repo local ↔ GitHub).
- `Test-Funcionamiento` (paso 8) ejecuta las 20 sentencias de prueba del Gauntlet v7.1.1 (los 20 criterios de la spec §5, adaptados a `python` en Windows con `cd /d $RutaLocalProyecto`) contra el workspace real del Director (`C:\Python\Proyectos\contexto_zai\download\contexto_recuperacion` o equivalente). El daemon se levanta en el paso 8 si no está corriendo (puerto 8088).
- `Test-Portabilidad` (C8) verifica los 6 puntos P1-P6 de la checklist NH29 (este plan §5).
- Si el cierre GH-08 es amarillo (`waiting_for_agent` tras 5 iteraciones), el script reporta el estado en el `.txt` del paso 9 y la entrega NO se aplica hasta que el Director resuelva la carencia bloqueante.
- Tras el paso 12, el Director re-clona `contexto_zai` desde GitHub (I.3.e) para confirmar que el re-clonado reproduce el veredicto verde.

---

## 8. Reglas de implementación (NH aplicadas, R1-R10)

- **R1.** Cada fase cierra con su verificación contra los criterios de la spec. Si una fase no cumple, no se pasa a la siguiente.
- **R2.** El grafo de flujo interno de cada subproceso (cascada, W3, D7, subproceso de archivos) se mantiene. v7.1.1 solo añade endpoints de daemon + persistencia, no cambia la topología (factor 6 de protección).
- **R3.** Cambios quirúrgicos, no reescrituras (NH18). Ninguna fase crea archivos de código nuevos. Todas las ediciones son puntuales sobre archivos existentes. La única creación es el plan v7.1.1 (este documento) y, en F7, el `update_czai.ps1` instanciado desde la plantilla (no es código nuevo, es instancia).
- **R4.** Sin hardcoding (NH21). Los `workspace_dir` vienen del body o de `config.py`. `MAX_ITER=5` se reutiliza de `config.py` línea 115. Los `tipo` ya son constantes de módulo en `pipeline_d7.py` (`TIPO_A_MODULO` línea 45) y en `pipeline_auditoria.py` (constantes `TIPO_*`). Los valores `running|waiting_for_agent|done` son literales de string dentro de un dominio cerrado de 3 valores — no son configurables por el Director (son estados del autómata del daemon).
- **R5.** Solo tocar lo conciliado (NH23). F2 solo añade persistencia a `auditar_completitud`. F3-F6 solo añaden endpoints y un método de persistencia. F1 solo enmienda un grep de la spec. No se tocan `models.py`, `pipeline_w3.py`, `pipeline_cascada.py`, `pipeline_archivos.py`, `pipeline_d7.py` (más allá de invocar `despachar_por_tipo`), `estado_generator.py`, otros mini-servicios, generadores, ni `platforms/`.
- **R6.** Datos reales para validar (NH25). Todas las verificaciones de F1-F7 se ejecutan contra `/home/z/my-project/contexto_recuperacion/` (22 bloques, 47 auxiliares, ~63 carencias reales detectadas el 2026-11-30).
- **R7.** El worklog se actualiza al cierre de F7 (P6, NH20: append-only por debajo de `--- ENTRADAS ---`).
- **R8.** Modo skill con subagente secuencial (NH28). El agente implementador ejecuta las fases en orden. El Director no valida el plan; solo prioriza el orden (que es el de la sección 2). La autorización de ejecución ocurre al entrar a I.
- **R9.** Portabilidad dual (NH29). Todos los comandos del baremo son ejecutables en Windows y Linux. `grep` se usa vía Git Bash en Windows o se acepta `findstr` como equivalente nativo. `curl` y `python3`/`python` existen en ambos.
- **R10.** Si se detecta algo mejorable fuera de lo conciliado (ver §9), NO se implementa; se explica en el worklog y en el reporte final del subagente P para re-conciliación C1.

---

## 9. Propuestas de re-conciliación (C1) detectadas por el subagente P

> Estas propuestas NO se implementan en v7.1.1 (NH23, R10). Se documentan para que el Crítico las evalúe en la siguiente conciliación.

1. **Unificación de las comillas de `strftime` en `models.py`.** La spec v7.1.1 enmienda F2.2 (F1) para que el grep acepte comillas simples o dobles. Pero `models.py` sigue usando AMBOS estilos (línea 70/123 double-quote, línea 210 single-quote). Unificar a un solo estilo (ej. double-quote dominante) reduciría la superficie de fragilidad del Gauntlet y haría innecesaria la enmienda. **Decisión del Crítico:** se mantiene la enmienda (no tocar código que funciona) — la unificación se propone para v7.2 si el Director la concilia.
2. **Endpoint único `/auditar-y-despachar`.** La spec v7.1.1 descarta esta alternativa (factor 13(c)) porque viola P1 (auditar ≠ despachar). Sin embargo, para el Gauntlet GH-08 el llamador debe orquestar 5 llamadas HTTP (`/auditar-workspace` + 5× `/despachar-pending-tasks` + `/status`). Un endpoint `/gauntlet-ciclo` que ejecute el bucle completo en una sola llamada podría simplificar el script de Gauntlet. **Decisión del Crítico:** se mantiene la separación (P1 + GH-08 control iterativo). El endpoint `/gauntlet-ciclo` se propone para v7.2 si el Director lo concilia.
3. **`_daemon_status.json` con esquema radicalmente nuevo.** F6 amplía el esquema añadiendo `total_carencias` y `updated_at` (backward compatible). Pero los campos existentes (`tarea_actual`, `timestamp` como int) son heredados de un componente externo y no se alinean con el nuevo rol del daemon como fuente de verdad del estado. Un esquema nuevo con `carencias_por_tipo` persistido (no solo en `/status`) podría ser más limpio. **Decisión del Crítico:** se mantiene la amplificación backward compatible. El esquema nuevo se propone para v7.2.
4. **WebSockets o SSE para el daemon.** El Gauntlet GH-08 requiere polear `/status` tras cada `/despachar-pending-tasks`. WebSockets permitirían notificar avance sin poleo. **Decisión del Crítico:** no conciliado para v7.1.1. Se propone para v7.2 si el Director lo concilia (rompería la invariante (a) del factor 8 — daemon sigue siendo `http.server` de la stdlib).
5. **Persistencia de `_pending_tasks.json` con `pathlib.Path` en vez de `json.dump`.** F2 usa `Path.write_text(json.dumps(...))` (patrón consistente con `_read_pending_tasks` línea 304). Alternativa: `json.dump(payload, f, indent=2, ensure_ascii=False)` con `with open(...) as f`. Ambos son válidos; `write_text` es más conciso y consistente con el patrón existente. **Decisión del Crítico:** se mantiene `write_text` (consistencia con código existente, menos líneas).

---

**Fin del plan v7.1.1.**

> Este plan se emite como salida del elemento P (Plan) del DCEPI en modo skill v1.7 (subagente secuencial, NH28). Pasa a la valoración del Crítico (el agente) en el contraste final contra lo conciliado. Si el Crítico aprueba, habilita al subagente I (Implementación) a ejecutar las 7 fases en orden; si rechaza, vuelve a P con feedback estructurado. Las propuestas de re-conciliación (C1) detectadas fuera del perímetro conciliado se listan en §9 y no se implementan en este ciclo. La autorización de ejecución ocurre al entrar a I (sin autorización, no se tocan archivos de código).
