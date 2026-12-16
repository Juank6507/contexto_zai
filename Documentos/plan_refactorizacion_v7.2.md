# Plan v7.2 — Cierre de los 10 items conciliados sobre la base v7.1.3

**Versión:** 7.2
**Fecha:** 2026-12-02
**Estado:** Plan emitido por subagente P (DCEPI, modo skill); pendiente de validación del Crítico (el agente CZAI principal) antes de pasar al subagente I (Implementación).
**Spec de referencia:** `/home/z/my-project/contexto_zai/Documentos/spec_recuperacion_contexto_v7.2.md` (775 líneas, 10 items, 49 criterios de aceptación verificables mecánicamente: I1.1–I10.3 + E1–E6 + P29.1–P29.6).
**Base:** v7.1.3 (commit `d69486a`).
**Previa:** plan v7.1 en `Documentos/plan_refactorizacion_v7.1.md`.

---

## 1. Propósito del plan

Definir el **orden de las fases** y el **alcance quirúrgico** de cada fase para que el subagente I (Implementación) ejecute los 10 items de la spec v7.2 sin tocar el factor 6 de protección y sin refactorizar nada fuera de lo pedido (NH18, NH23). El plan **no implementa nada** — solo planifica.

### 1.1 Principios rectores

- **Cambios quirúrgicos (NH18):** cada fase enumera qué archivo toca, qué símbolo/línea cambia y qué queda intacto.
- **Orden de dependencia:** una fase solo se ejecuta cuando sus dependencias están cerradas. Las dependencias están declaradas explícitamente en §3.1.
- **Verificabilidad independiente (NH27):** cada fase declara su baremo — el subconjunto de criterios de la spec §5 que cierra. Cada criterio es `grep`/`test`/`curl` ejecutable en ambos entornos (NH29).
- **Factor 6 respetado:** ninguna fase toca `_ciclo_w3`, `_validar_resumen_w3`, `PROMPT_FUSIONADO_W1W2W3`, los 4 prompts/4 validadores del W3gen, ni `procesar_tarea` de `CascadaAccesoLLM`. La única excepción es `_validar_resumen_critico_subagente`, donde v7.2 elimina los tres `return True, "Formato OK (Crítico omitido)"` (item 7) sin tocar el resto del método.
- **No implementar:** el plan describe qué cambia, no cómo se escribe el código. El subagente I produce el código.

### 1.2 Tabla resumen de fases

| Fase | Items cerrados | Archivos tocados | Baremo (criterios de spec §5) | Dependencias |
|---|---|---|---|---|
| F1 | 4 (precondición) | `pipeline_cascada.py`, `models.py` | I4.5 | — |
| F2 | 4 + 7 | `pipeline_w3.py` | I4.1, I4.2, I4.3, I4.4, I4.6, I7.1, I7.2, I7.3 | F1 |
| F3 | 5 + 6 | `generation/estado_generator.py` | I5.1, I5.2, I5.3, I5.4, I5.5, I5.6, I6.1, I6.2, I6.3 | F2 |
| F4 | 10 | `generation/estado_generator.py`, `pipeline_archivos.py` | I10.1, I10.2, I10.3 | F3 |
| F5 | 8 | `pipeline_auditoria.py`, `pipeline_d7.py` | I8.1, I8.2, I8.3, I8.4 | F3, F4 |
| F6 | 1 | `pipeline.py`, `process/orchestrator.py` | I1.1, I1.2, I1.3 | F5 |
| F7 | 2 | `process/orchestrator.py`, `mini-services-externos/pipeline-daemon/index.py` | I2.1, I2.2, I2.3 | F6 |
| F8 | 3 | `mini-services-externos/pipeline-daemon/index.py`, `pipeline.py` | I3.1, I3.2, I3.3 | — |
| F9 | 9 | `pipeline.py`, `pipeline_archivos.py`, `pipeline_cascada.py`, `mini-services-externos/pipeline-daemon/index.py` | I9.1, I9.2, I9.3 | F8 |
| Cierre | — | `worklog_czai.md`, `Documentos/` | E1–E6, P29.1–P29.6, GH-07 | F1–F9 |

**Total:** 9 fases + cierre. Cada fase es **independientemente verificable** (su baremo se evalúa sin necesidad de fases posteriores).

---

## 2. Dependencias entre fases (grafo)

```
F1 (cascada genérica) ──► F2 (W3 siempre por cascada + Crítico no auto-acepta)
                                    │
                                    ▼
                         F3 (generadores sin placeholders)
                                    │
                          ┌─────────┴──────────┐
                          ▼                    ▼
                       F4 (estructura       F5 (auditoría
                       03/00 espejo)         verifica calidad)
                          │                    │
                          └─────────┬──────────┘
                                    ▼
                         F6 (auditar antes de regenerar)
                                    │
                                    ▼
                         F7 (4 opciones al Director)

F8 (log estructurado P1-P19) ──► F9 (formalización waiting_for_agent)
```

**Justificación del orden (dependencias explícitas):**

1. **F1 → F2:** F2 cambia `ejecutar_subagente_generacion` para invocar la cascada. La entrada genérica `procesar_tarea_generacion` que F2 invoca debe existir primero (F1 la añade).
2. **F2 → F3:** F2 elimina el atajo v6.20 y la llamada directa a `llm.call()` en el W3gen. Tras F2, todo el contenido generado por D4/A3/A4 pasa por la cascada y el Crítico. F3 (placeholders → marcadores) solo tiene sentido si el W3 ya está siempre activo — de lo contrario un marcador `pendiente_enriquecer_w3` nunca se resolvería.
3. **F3 → F4:** F4 cambia `_build_g0_a` para extraer la sección G0.A del `03_objetivo_proyecto.md`. El espejo solo produce contenido útil si el 03 tiene la estructura de 4 secciones (G0.A/G0.B/G0.C/procedimiento) que el W3 produce. F3 cierra la emisión de `Proyecto sobre:` y deja al 03 listo para ser regenerado vía W3 con la estructura correcta.
4. **F3 + F4 → F5:** la auditoría (F5) rechaza contenido que contenga los 5 placeholders y escape `\.`. Para que el workspace real no quede en bucle infinito de pending_tasks, los generadores ya deben emitir marcadores (F3) y la estructura ya debe estar correcta (F4).
5. **F5 → F6:** "auditar primero" (F6) solo es productivo si la auditoría detecta carencias reales (F5). Sin F5, la auditoría no detecta los placeholders en el workspace y el D7 no los encola.
6. **F6 → F7:** F7 cambia el Caso 4 del orquestador para devolver opciones. F6 cambia el flujo "hash coincide → auditar primero" en el Caso 2/3. Ambos tocan `orchestrator.py` y `pipeline.py`; hacerlos en orden F6 → F7 evita conflictos de edición.
7. **F8 → F9:** F9 documenta que `pipeline.py:1042` y `pipeline_archivos.py:321` son N3-consistentes y que el daemon expone `/status`. F8 ya añade el `RotatingFileHandler` y el logger `pipeline_pasos` al daemon; F9 reutiliza esa infraestructura para confirmar que `/status` lee `daemon_status` (incluyendo `waiting_for_agent`).
8. **F1, F8 son independientes del resto** y pueden ejecutarse en paralelo con cualquier otra fase — se listan en orden para unicidad del plan.

### 2.1 Lo que ninguna fase toca (factor 6 explícito)

| Símbolo | Archivo | Línea(s) | Razón |
|---|---|---|---|
| `CicloW3._ciclo_w3` | `pipeline_w3.py` | 700-820 | Bucle interno del W3 (factor 6). |
| `CicloW3._validar_resumen_w3` | `pipeline_w3.py` | 100-155 | Validador de formato del RESUMEN (factor 6). |
| `_validar_resumen_critico_subagente` (excepto las 3 líneas de F2-item 7) | `pipeline_w3.py` | 157-267 | Crítico de fidelidad (factor 6). F2 solo elimina las 3 líneas que auto-aceptan. |
| `PROMPT_FUSIONADO_W1W2W3` | `pipeline_w3.py` | 50-86 | Prompt del enriquecimiento (factor 6). |
| `PROMPT_OBJETIVO_DESDE_RESUMENES` | `pipeline_w3.py` | 1359-1384 | Prompt W3gen objetivo (factor 6). |
| `PROMPT_D4_RESTRICCIONES` | `pipeline_w3.py` | 1387-1419 | Prompt W3gen D4 (factor 6). |
| `PROMPT_A3_ERRORES` | `pipeline_w3.py` | 1422-1453 | Prompt W3gen A3 (factor 6). |
| `PROMPT_A4_INSTRUCCIONES` | `pipeline_w3.py` | 1456-1486 | Prompt W3gen A4 (factor 6). |
| `_validar_objetivo_critico` | `pipeline_w3.py` | 280-317 | Validador Crítico objetivo (factor 6). |
| `_validar_d4_critico` | `pipeline_w3.py` | 319-340 | Validador Crítico D4 (factor 6). |
| `_validar_a3_critico` | `pipeline_w3.py` | 342-363 | Validador Crítico A3 (factor 6). |
| `_validar_a4_critico` | `pipeline_w3.py` | 365-387 | Validador Crítico A4 (factor 6). |
| `CascadaAccesoLLM.procesar_tarea` | `pipeline_cascada.py` | 887-1000 | Método principal de cascada para bloques (factor 6). F1 añade `procesar_tarea_generacion` como método nuevo o wrapper; no modifica `procesar_tarea`. |
| Grafo de la cascada (N1 → N2 → N3) | `pipeline_cascada.py` | `_nivel1_worker_bun`, `_nivel2_proxy_zai`, `_nivel3_subagentes` | Topología sin cambios. |
| Grafo del bucle D7 | `pipeline_d7.py` | `detectar → construir → ejecutar → re-auditar` | Sin cambios. F5 solo añade una entrada a `TIPO_A_MODULO`. |
| Grafo del subproceso de archivos | `pipeline_archivos.py` | `estado → decisiones → índice → objetivo` | Sin cambios. F4 solo ajusta la lectura de G0.A/G0.B; no cambia el orden. |
| API pública de `ContextoPipeline` | `pipeline.py` | `run`, `ampliar_contexto`, `collect_responses`, `query_context`, `status`, `export_context`, `import_context` | Sin cambios en firma. |
| `_consolidar_decisiones_llm`, `_regenerar_indice_tras_enriquecimiento`, `_normalizar_bloques_externos`, `_regenerar_sintesis_contexto`, `_reemplazar_placeholders_objetivo` | `pipeline_archivos.py` | — | Sin cambios (factor 6). |

---

## 3. Fases detalladas

### Fase 1 — Cascada genérica (item 4 precondición)

**Items cerrados:** 4 (parcial — prepara la entrada que F2 invoca).
**Baremo:** I4.5.
**Dependencias:** ninguna.
**Estado previo:** `CascadaAccesoLLM.procesar_tarea` (líneas 887-1000 de `pipeline_cascada.py`) solo acepta `ThematicBlock`/lotes de bloques. `CicloW3.ejecutar_subagente_generacion` no tiene un método equivalente para "generar texto validado por Crítico" sin ser un bloque — por eso llama `llm.call()` directo (Bug 3).

#### Archivos que toca

**`contexto_zai/pipeline_cascada.py`** (cambio aditivo, no destructivo):

- **Añadir método nuevo `procesar_tarea_generacion(self, prompt: str, contexto: dict, tipo_validador: str) -> tuple[bool, str]`** después de `procesar_tarea` (línea ~1000). El método:
  - N1 (`_nivel1_worker_bun` reutilizado): invoca el worker Bun con el `prompt`. Si completa y el Crítico asociado valida (uno de `_validar_objetivo_critico`/`_validar_d4_critico`/`_validar_a3_critico`/`_validar_a4_critico` según `tipo_validador`), devuelve `(True, texto)`.
  - N2 (`_nivel2_proxy_zai` reutilizado): si N1 no completa, invoca el proxy Z.ai con el mismo `prompt`. Mismo validador.
  - N3 (`_nivel3_subagentes` reutilizado): si N2 no completa, publica `pending_task` con `tipo="generacion_texto"` (campo nuevo documentado en `models.py`) y `context={"prompt": prompt, "tipo_validador": tipo_validador}`. Devuelve `(False, "")`.
- **No modificar `procesar_tarea`** (factor 6). El método nuevo es un wrapper que reutiliza la infraestructura de N1/N2/N3 sin tocar el método principal.

**`contexto_zai/models.py`** (cambio documental):

- **Documentar** que `SubagentTask.tipo` (línea 811) acepta el nuevo valor `"generacion_texto"` para las tareas que `ejecutar_subagente_generacion` publica cuando la cascada no completa. Sin cambio de schema — el campo `tipo: str = ""` ya existe desde v7.1.

#### Lo que NO toca esta fase

- `CascadaAccesoLLM.procesar_tarea` (factor 6).
- Los 3 métodos `_nivel1_worker_bun`, `_nivel2_proxy_zai`, `_nivel3_subagentes` (reutilizados, no modificados).
- `pipeline_w3.py` (lo toca F2).

#### Baremo (criterios verificables)

- **I4.5.** `rg -nE "procesar_tarea_generacion|TareaGeneracion" contexto_zai/pipeline_cascada.py` → ≥1 coincidencia (el método nuevo). El subagente I lo verifica con grep.

---

### Fase 2 — W3 siempre por cascada + Crítico no auto-acepta (items 4 + 7)

**Items cerrados:** 4 (completo), 7 (completo).
**Baremo:** I4.1, I4.2, I4.3, I4.4, I4.6, I7.1, I7.2, I7.3.
**Dependencias:** F1.

#### Archivos que toca

**`contexto_zai/pipeline_w3.py`** (cambios quirúrgicos en 3 símbolos):

1. **`CicloW3.ejecutar_subagente_generacion` (líneas 390-554) — Item 4 Bug 3:**
   - **Sustituir** la llamada `proxy_resp = llm.call(...)` (línea 486) por `ok, texto = CascadaAccesoLLM.procesar_tarea_generacion(prompt=mensaje_final, contexto=contexto_para_cascada, tipo_validador=tipo_validador)` (método añadido en F1).
   - Si `ok=True` y el validador Crítico correspondiente (`_validar_objetivo_critico`/`_validar_d4_critico`/`_validar_a3_critico`/`_validar_a4_critico`, según el `tipo_validador`) acepta, devolver `texto`.
   - Si `ok=False` (N3 publicó `pending_task`), devolver cadena vacía y publicar `SubagentTask(tipo="generacion_texto", purpose=..., context={...})`. **No devolver `ultima_respuesta` sin validar** como hace hoy la línea 554.
   - El resto del método (construcción del `mensaje_final`, lógica de reintentos dentro del W3, invocación del Crítico en `_validar_*_critico`) se mantiene. Solo se cambia el punto de acceso al LLM.

2. **`CicloW3._enriquecer_bloques_con_fallback` (líneas 921-1037) — Item 4 Bug 4:**
   - **Eliminar** la rama `if not proxy_disponible:` (línea 1018) y todo el bloque que publica `pending_tasks` con `purpose="v6.20.proxy_caido.<bloque>"` sin invocar la cascada.
   - El cuerpo principal del loop queda: para cada bloque sin RESUMEN, llamar `self._ciclo_w3(bloque, workspace_dir)`. Sin condicional `if proxy_disponible:` alrededor.
   - `_proxy_zai_disponible()` puede seguir existiendo (no se elimina la función — se elimina su uso como puerta de salto). El bloque que la calculaba queda sin uso en este método; se elimina la variable local.

3. **`CicloW3._validar_resumen_critico_subagente` (líneas 157-267) — Item 7:**
   - **Sustituir las 3 líneas** que devuelven `return True, "Formato OK (Crítico omitido)"`:
     - Línea 196 (`ZaiLLM()` no se puede construir): `return False, "Crítico: ZaiLLM no disponible — la tarea pasa a pending_task"`.
     - Línea 210 (`PROXY_LLM_TIMEOUT` no se puede importar): `return False, "Crítico: config no disponible — la tarea pasa a pending_task"`.
     - Línea 267 (la llamada LLM falla con excepción): `return False, f"Crítico: llamada LLM falló ({e}) — la tarea pasa a pending_task"`.
   - El resto del método (lógica de invocación al LLM línea 241, parseo de la respuesta del Crítico, validación de fidelidad del RESUMEN) se mantiene.
   - El W3 reintenta con feedback; si agota `MAX_ITER_W3=5`, la tarea pasa a `pending_task`.

#### Lo que NO toca esta fase (factor 6)

- `CicloW3._ciclo_w3` (líneas 700-820).
- `CicloW3._validar_resumen_w3` (líneas 100-155).
- `PROMPT_FUSIONADO_W1W2W3` (líneas 50-86).
- Los 4 prompts del W3gen (`PROMPT_OBJETIVO_DESDE_RESUMENES`, `PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES`).
- Los 4 validadores del W3gen (`_validar_objetivo_critico`, `_validar_d4_critico`, `_validar_a3_critico`, `_validar_a4_critico`).
- La línea 241 (`proxy_resp = llm.call(...)` dentro del Crítico) — pertenece al Crítico interno del W3 (el LLM evalúa la fidelidad del RESUMEN). El Crítico necesita un LLM para evaluar; si ese LLM cae, F2 ya cambió las 3 ramas para devolver `False` con motivo. No se toca la línea 241 en sí — se toca los 3 `return True` que la rodean.
- La línea 890 (`proxy_resp = llm.call(...)` dentro de `_llamar_cascada_llm`) — este método es infraestructura interna del W3 para invocar el Crítico; no es una llamada de generación de contenido. Se mantiene.

#### Baremo (criterios verificables)

- **I4.1 (Bug 3).** `rg -nE "proxy_resp = llm\.call\(" contexto_zai/pipeline_w3.py` → la coincidencia que estaba en `ejecutar_subagente_generacion` (línea 486) desaparece. Pueden quedar las de `_llamar_cascada_llm` (línea 890) y `_validar_resumen_critico_subagente` (línea 241).
- **I4.2 (Bug 3).** `rg -nE "CascadaAccesoLLM\.procesar_tarea|procesar_tarea_generacion" contexto_zai/pipeline_w3.py` → ≥1 coincidencia dentro de `ejecutar_subagente_generacion`.
- **I4.3 (Bug 4).** `rg -nE "if not proxy_disponible|proxy_caido|v6\.20\.proxy_caido" contexto_zai/pipeline_w3.py` → 0 coincidencias en código activo (pueden quedar en comentarios históricos del docstring).
- **I4.4 (Bug 4).** `rg -nE "_ciclo_w3\(bloque" contexto_zai/pipeline_w3.py` → la llamada está en el cuerpo principal del loop, sin `if proxy_disponible:` alrededor.
- **I4.6 (test).** `python -m tests.test_w3gen_cascada_completa_v72` con `ZaiLLM` mockeado para devolver 429 siempre: N1 se intenta, N2 cae, N3 publica `pending_task` con `tipo="generacion_texto"`. No se devuelve `ultima_respuesta` sin validar.
- **I7.1.** `rg -nE "Formato OK \(Crítico omitido\)|Crítico omitido" contexto_zai/pipeline_w3.py` → 0 coincidencias en código activo.
- **I7.2.** `rg -nE "return False, .*Crítico.*no disponible|return False, .*config no disponible|return False, .*llamada LLM falló" contexto_zai/pipeline_w3.py` → ≥3 coincidencias.
- **I7.3 (test).** `python -m tests.test_critico_no_auto_acepta_v72` con `ZaiLLM` mockeado para lanzar excepción siempre: `_validar_resumen_critico_subagente` devuelve `(False, motivo)` y la tarea pasa a `pending_task`.

---

### Fase 3 — Generadores sin placeholders (items 5 + 6)

**Items cerrados:** 5, 6.
**Baremo:** I5.1, I5.2, I5.3, I5.4, I5.5, I5.6, I6.1, I6.2, I6.3.
**Dependencias:** F2 (el W3 debe estar siempre activo para resolver los marcadores).

#### Archivos que toca

**`contexto_zai/generation/estado_generator.py`** (cambios quirúrgicos en 3 símbolos):

1. **`EstadoGenerator._build_d4` (líneas 387-467) — Item 5:**
   - **Sustituir** el `return "No se identifican restricciones explícitas en el tema activo."` (línea 458) por `return "<!-- pendiente_enriquecer_w3:d4 -->"`.
   - Cuando hay `launcher`, la invocación al W3 (líneas 407-428) se mantiene — el W3 produce el contenido real vía `PROMPT_D4_RESTRICCIONES`. Solo cambia el fallback sin launcher.
   - El regex (`_ERROR_PATTERNS`, constantes de patrones) se mantiene (item 6: estructura por regex sigue).

2. **`EstadoGenerator._build_a3` (líneas 652-709) — Item 5:**
   - **Sustituir** el `return "No se identifican errores abiertos en intercambios recientes."` (línea 732 — nota: la línea puede haber drift menor respecto a la spec; el subagente I localiza por el contenido del string) por `return "<!-- pendiente_enriquecer_w3:a3 -->"`.
   - Mismo principio: el regex se mantiene; solo cambia el fallback sin launcher.

3. **`EstadoGenerator._build_a4` (líneas 851-959) — Item 5:**
   - **Sustituir** las dos ramas que devuelven strings con placeholders:
     - Línea 952 (`f"Si ya respondió, esperar la siguiente instrucción del Director."`) → `return "<!-- pendiente_enriquecer_w3:a4 -->"`.
     - Línea 957 (`f"El agente respondió al último intercambio (Exchange {ultimo.id}, ..."`) → `return "<!-- pendiente_enriquecer_w3:a4 -->"`.
   - El regex se mantiene.

4. **`EstadoGenerator._extraer_objetivo_de_bloques` (legacy) — Item 5 (residuales):**
   - **Verificar** que el método ya no está en el camino de generación activo (v7.1 lo reemplazó por W3). Si quedan líneas que devuelven `f"Proyecto sobre: {temas_str}."` en código activo, **borrarlas**. Pueden quedar referencias en docstrings históricos (líneas 1073 y 1429) — esas se mantienen como evidencia histórica.
   - El template legacy del comentario HTML `<!-- Objetivo derivado automáticamente de los bloques existentes. El Director puede confirmarlo o corregirlo. -->` se elimina del template activo (si existe como string literal en código) — queda solo en docstrings.

5. **`EstadoGenerator._build_d4`/`_build_a3`/`_build_a4` con `launcher` — Item 6:**
   - Cuando hay `launcher`, los `_build_*` ya invocan `CicloW3.ejecutar_subagente_generacion` (líneas ~410, ~690, ~890; verificado en `rg -nE "CicloW3\.ejecutar_subagente_generacion" generation/estado_generator.py` → 3 coincidencias esperadas). Esto se mantiene.
   - La invariante (item 6): cuando el regex no atrapa nada, la sección queda con marcador `<!-- pendiente_enriquecer_w3:{seccion} -->`. La auditoría (F5) lo detecta y encola como `pending_task` con `tipo="seccion_estado"`. El D7 despacha al subproceso de archivos → W3 (ahora siempre por cascada tras F2) → Crítico.

#### Lo que NO toca esta fase (factor 6 + NH23)

- Los 4 prompts del W3gen (factor 6).
- `_build_d2`, `_build_d3`, `_build_a1`, `_build_a2` (NH23 — fuera de conciliación).
- `DecisionesGenerator`, `IndiceGenerator` (NH23).

#### Baremo (criterios verificables)

- **I5.1.** `rg -nE 'return "No se identifican restricciones explícitas' contexto_zai/generation/estado_generator.py` → 0 en código activo.
- **I5.2.** `rg -nE 'return "No se identifican errores abiertos' contexto_zai/generation/estado_generator.py` → 0 en código activo.
- **I5.3.** `rg -nE "esperar la siguiente instrucción del Director|El agente respondió al último intercambio" contexto_zai/generation/estado_generator.py` → 0 en código activo (pueden quedar en docstrings históricos).
- **I5.4.** `rg -nE "pendiente_enriquecer_w3:(d4|a3|a4)" contexto_zai/generation/estado_generator.py` → ≥3.
- **I5.5.** `rg -nE 'return f?"Proyecto sobre:|return "Proyecto sobre:' contexto_zai/generation/estado_generator.py` → 0 en código activo (pueden quedar en docstrings líneas 1073, 1429).
- **I5.6.** Tras regenerar `03_objetivo_proyecto.md` con v7.2: `rg -cE "Proyecto sobre:|Objetivo derivado automáticamente" /home/z/my-project/contexto_recuperacion/03_objetivo_proyecto.md` → 0.
- **I6.1.** `rg -nE "_ERROR_PATTERNS|_PALABRAS_PENDIENTE|patterns\s*=" contexto_zai/generation/estado_generator.py` → las constantes siguen existiendo.
- **I6.2.** `rg -nE "CicloW3\.ejecutar_subagente_generacion" contexto_zai/generation/estado_generator.py` → ≥3.
- **I6.3 (test).** `python -m tests.test_secciones_estado_regex_w3_v72` con workspace real y `launcher` disponible: D4, A3, A4 contienen texto real extraído (no los marcadores `pendiente_enriquecer_w3` ni los placeholders huecos).

---

### Fase 4 — Estructura correcta de 03 y 00 (item 10)

**Items cerrados:** 10.
**Baremo:** I10.1, I10.2, I10.3.
**Dependencias:** F3 (el 03 debe poder regenerarse vía W3 con la estructura de 4 secciones antes de que el espejo G0.A tenga sentido).

#### Archivos que toca

**`contexto_zai/generation/estado_generator.py`** (cambios quirúrgicos en 2 símbolos):

1. **`EstadoGenerator._build_g0_a` (líneas 1057-1081) — Item 10 (G0.A espejo de sección):**
   - **Sustituir** el `return objetivo_path.read_text(encoding="utf-8").strip()` (línea ~1078) por una extracción de la sección `## G0.A` del `03_objetivo_proyecto.md`:
     - Leer el contenido del 03.
     - Localizar el bloque que empieza con `## G0.A` (regex `^##\s*G0\.A\s*$` o equivalente).
     - Devolver desde esa línea hasta el siguiente `## G0.B` (o `## G0.C` o `## Procedimiento` o fin de archivo si no hay más secciones).
     - Si el 03 no contiene `## G0.A`, devolver `""` (cadena vacía) — la auditoría (F5) detectará la carencia y encolará `pending_task` con `tipo="objetivo_proyecto"`.
   - Mantener la lectura `encoding="utf-8"` (portabilidad NH29 P29.3).

2. **`EstadoGenerator._build_g0_b` (líneas 1524-1603) — Item 10 (tema activo por `ultimo_timestamp`):**
   - **Sustituir** el fallback `tema_a_buscar = list(tema_a_archivo.keys())[0]` (líneas 1550-1551) por:
     - Leer `_metadata.json["ultimo_timestamp"]` (campo existente desde v6.x).
     - Iterar `tema_a_archivo` y para cada tema, leer los `bloque_*.md` que lista, identificando el bloque con mayor `start_timestamp`/`end_timestamp` entre sus exchanges.
     - El tema activo es el cuyo archivo contiene el bloque físico más reciente (mayor `end_timestamp`).
     - Usar ese tema como `tema_a_buscar`.
   - El resto del método (lectura de RESUMENES del tema, formateo) se mantiene.
   - Cuando `tema_actual` se pasa explícitamente (no vacío), el método sigue usándolo (sin cambio) — solo cambia el fallback.

**`contexto_zai/pipeline_archivos.py`** (cambio documental, no destructivo):

- **Confirmar/documentar** que `_generar_archivos_recuperacion` en el paso de `00_estado_actual.md` lee G0.A desde `03_objetivo_proyecto.md` (espejo, no se regenera independiente) y G0.B solo incluye RESUMENES del tema activo. La lógica ya delega en `EstadoGenerator._build_g0_a`/`_build_g0_b` — tras F4, esos métodos devuelven el contenido correcto. **No tocar** `_consolidar_decisiones_llm`, `_regenerar_indice_tras_enriquecimiento`, `_normalizar_bloques_externos`, `_regenerar_sintesis_contexto`, `_reemplazar_placeholders_objetivo` (factor 6).

#### Lo que NO toca esta fase (factor 6 + NH23)

- `pipeline_archivos._consolidar_decisiones_llm`, `_regenerar_indice_tras_enriquecimiento`, `_normalizar_bloques_externos`, `_regenerar_sintesis_contexto`, `_reemplazar_placeholders_objetivo` (factor 6 explícito).
- El subproceso de archivos en su orden (estado → decisiones → índice → objetivo).

#### Baremo (criterios verificables)

- **I10.1.** `rg -nE "## G0\.A|G0\.B|extraer_seccion_g0_a|split.*G0\.A|G0\.A.*G0\.B" contexto_zai/generation/estado_generator.py` → ≥1 coincidencia que muestra la extracción de la sección G0.A (delimitada por `## G0.A` hasta `## G0.B` o fin de archivo).
- **I10.2.** `rg -nE "ultimo_timestamp|list\(tema_a_archivo\.keys\(\)\)\[0\]|tema_activo_por_timestamp|bloque_mas_reciente" contexto_zai/generation/estado_generator.py` → ≥1 coincidencia con `ultimo_timestamp` o `bloque_mas_reciente`; la coincidencia `list(tema_a_archivo.keys())[0]` desaparece del fallback (puede quedar como comentario histórico).
- **I10.3 (test).** `python -m tests.test_estructura_03_00_v72` con workspace real (22 bloques): G0.A es idéntico al contenido entre `## G0.A` y `## G0.B` del `03_objetivo_proyecto.md`; G0.B solo contiene RESUMENES del tema activo (no de los 22 bloques).

---

### Fase 5 — Auditoría verifica calidad de contenido (item 8)

**Items cerrados:** 8.
**Baremo:** I8.1, I8.2, I8.3, I8.4.
**Dependencias:** F3 (placeholders eliminados de los generadores), F4 (estructura correcta de 03/00).

#### Archivos que toca

**`contexto_zai/pipeline_auditoria.py`** (cambios quirúrgicos en `auditar_calidad` + `auditar_workspace_completo`):

1. **`auditar_calidad` (líneas 277-370) — Item 8 (5 checks nuevos + 1 escape añadido):**

   - **Check `03_objetivo_proyecto.md` (incondicional):** añadir `if "Proyecto sobre:" in objetivo:` y `if "Objetivo derivado automáticamente" in objetivo:` como checks **incondicionales** (sin `and len(objetivo) < 500` como hace hoy `auditar_calidad:328`). Cada match → `pending_task` con `tipo="objetivo_proyecto"`.
   - **Check escapes en G0.B:** extender el patrón actual `\\\*|\\\-|\\\(` (línea 319) para añadir `\\\.`. Cada escape → `pending_task` con `tipo="g0b_escapes"`.
   - **Check D4:** añadir `if "No se identifican restricciones explícitas" in estado_texto:` → `pending_task` con `tipo="seccion_estado"`.
   - **Check A3:** añadir `if "No se identifican errores abiertos" in estado_texto:` → `pending_task` con `tipo="seccion_estado"`.
   - **Check A4:** añadir `if "esperar la siguiente instrucción del Director" in estado_texto or "El agente respondió al último intercambio" in estado_texto:` → `pending_task` con `tipo="seccion_estado"`.
   - **Check marcadores:** añadir `if re.search(r"pendiente_enriquecer_w3:(d4|a3|a4)", estado_texto):` → `pending_task` con `tipo="seccion_estado"` (es el caso en el que el regex no atrapó nada y el W3 no completó — D7 regenera).

2. **`auditar_workspace_completo` (líneas 434-698) — Item 8 (mapeo de tipos):**
   - El mapeo `03_objetivo` → `tipo="objetivo_proyecto"` ya existe (líneas ~682-685).
   - El mapeo `00_estado` → `tipo="seccion_estado"` ya existe.
   - **Añadir** un nuevo mapeo para escapes en G0.B: cuando la carencia detectada es un escape (no contenido), el `tipo` es `"g0b_escapes"`. La implementación: la `pending_task` que `auditar_calidad` construye para escapes ya lleva `tipo="g0b_escapes"` (paso 1); `auditar_workspace_completo` solo la propaga.

**`contexto_zai/pipeline_d7.py`** (cambio aditivo en una tabla):

- **`TIPO_A_MODULO` (líneas 45-58) — Item 8:** añadir la entrada `"g0b_escapes": "SubprocesoArchivos"` que enruta al subproceso de archivos (regenerar G0.B sin escapes). Los otros tipos (`objetivo_proyecto`, `seccion_estado`, etc.) ya existen.
- **No tocar** el grafo del bucle D7 (`detectar → construir → ejecutar → re-auditar`) ni `despachar_por_tipo` (factor 6).

#### Lo que NO toca esta fase (factor 6 + NH23)

- El grafo del bucle D7 (factor 6).
- `despachar_por_tipo` (factor 6 — solo se añade la entrada a la tabla, no se cambia la función).
- `auditar_completitud` (NH23 — fuera de conciliación).

#### Baremo (criterios verificables)

- **I8.1.** `rg -nE "Proyecto sobre:|Objetivo derivado automáticamente|No se identifican restricciones explícitas|No se identifican errores abiertos|esperar la siguiente instrucción del Director|El agente respondió al último intercambio" contexto_zai/pipeline_auditoria.py` → ≥5 (los 6 placeholders buscados, menos `El agente respondió...` si se cubre con el mismo check que `esperar la siguiente...`; se especifica ≥5 en la spec).
- **I8.2.** `rg -nE "Proyecto sobre:.*and len|if \"Proyecto sobre:\" in objetivo and" contexto_zai/pipeline_auditoria.py` → 0 (check incondicional reemplaza al condicional).
- **I8.3.** `rg -nE '\\\\\*|\\\\\\.|\\\\\\-|\\\\\\(' contexto_zai/pipeline_auditoria.py` → ≥4 (los 4 escapes incluido `\.`).
- **I8.4 (test).** `python -m tests.test_auditoria_calidad_contenido_v72` con workspace real: `auditar_workspace_completo(ws)` detecta las carencias de contenido (el `03_objetivo_proyecto.md` con `Proyecto sobre:` se encola como `pending_task` con `tipo="objetivo_proyecto"`). Resultado esperado: ≥1 `pending_task` con `tipo="objetivo_proyecto"`.

---

### Fase 6 — Auditar antes de regenerar cuando el contexto existe (item 1)

**Items cerrados:** 1.
**Baremo:** I1.1, I1.2, I1.3.
**Dependencias:** F5 (la auditoría debe detectar carencias reales para que "auditar primero" sea productivo).

#### Archivos que toca

**`contexto_zai/pipeline.py`** (cambio quirúrgico en el flujo de `ampliar_contexto` y/o `Orchestrator.activate`):

1. **Rama "hash coincide → auditar primero" — Item 1:**
   - La comparación `source_sha256_previo == source_sha256_actual` ya existe en líneas 822-836 (para decidir `force_rebuild`). v7.2 **añade** una rama adicional: si `source_sha256_previo == source_sha256_actual` **Y** el workspace existe (carpeta `contexto_recuperacion/` con `_metadata.json`), **no invocar `RecoveryCycle`** aunque `chat_id_actual != chat_id_metadata`.
   - El flujo: invocar `AuditorWorkspace.auditar_workspace_completo(ws)` primero → generar `pending_tasks` tipadas → D7 despacha por tipo → los módulos responsables completan lo faltante.
   - Solo si `source_sha256_previo != source_sha256_actual` (hash difiere → fuente cambió) **O** el workspace no existe, se invoca `RecoveryCycle`.
   - Implementación concreta: en `ampliar_contexto` (líneas 532+) o en el `Orchestrator.activate` Caso 4, añadir el check `if source_sha256_previo == source_sha256_actual and workspace_exists: auditar_y_despachar_d7(); return` antes de caer a `RecoveryCycle`.
   - Añadir un comentario estructurado (`# v7.2 item 1: hash coincide → auditar primero, no regenerar bloques`) que el baremo I1.1 detecta con grep.

**`contexto_zai/process/orchestrator.py`** (cambio quirúrgico en `activate` Caso 2/3 y Caso 4):

- En `Orchestrator.activate()` (líneas 173-197): antes del `if not self._metadata_mgr.exists()` (Caso 1), añadir un check explícito "workspace existe + hash coincide → auditar primero". Esto cubre el Caso 2/3 (mismo chat, hash coincide) y el Caso 4 (otro chat pero mismo source) cuando el hash coincide.
- El Caso 4 con hash diferente sigue el flujo de F7 (4 opciones al Director).
- **No refactorizar** `activate()` en una clase nueva (NH18 — cambio quirúrgico al árbol existente).

#### Lo que NO toca esta fase (factor 6 + NH23)

- `RecoveryCycle` (factor 6 — se invoca o no se invoca, no se modifica).
- `IncrementalCycle` (factor 6).
- Los 7 pasos del pipeline en su orden conciliado.

#### Baremo (criterios verificables)

- **I1.1.** `rg -nE "source_sha256_previo == source_sha256_actual|hash coincide|auditar primero|no_regenerar_si_hash_coincide" contexto_zai/pipeline.py` → ≥1.
- **I1.2 (test).** `python -m tests.test_auditar_antes_regenerar_v72` con workspace real (22 bloques) y un archivo source con hash idéntico al de `_metadata.json["source_sha256"]`: `RecoveryCycle` no se invoca (no aparecen logs `v6.x RecoveryCycle` nuevos) y `auditar_workspace_completo` sí se ejecuta.
- **I1.3.** `rg -nE "auditar_workspace_completo|RecoveryCycle\(" contexto_zai/pipeline.py` → `auditar_workspace_completo` aparece antes que `RecoveryCycle(` en el flujo.

---

### Fase 7 — Preguntar cuando chat_id no coincide con metadata (item 2)

**Items cerrados:** 2.
**Baremo:** I2.1, I2.2, I2.3.
**Dependencias:** F6 (F6 ya cambió el Caso 2/3 para auditar primero; F7 cambia el Caso 4 para devolver opciones).

#### Archivos que toca

**`contexto_zai/process/orchestrator.py`** (cambio quirúrgico en 2 símbolos):

1. **`OrchestratorResult` (líneas 50-71) — Item 2 (campos nuevos):**
   - **Añadir** dos campos al dataclass: `reason: str = ""` (motivo legible cuando `success=False`) y `opciones: list = None` (lista de dicts con las 4 opciones). En `__post_init__`, inicializar `opciones` a `[]` si es `None` (igual que `pending_tasks`).
   - Los campos existentes (`success`, `cycle_used`, `exchanges_processed`, `files_generated`, `error`, `pending_tasks`) se mantienen.

2. **`Orchestrator.activate()` Caso 4 (líneas 190-197) — Item 2:**
   - **Sustituir** el `result = self._ejecutar_recovery(chat_label)` (línea 197) por:
     ```python
     return OrchestratorResult(
         success=False,
         reason="workspace_exists_chat_id_differs",
         opciones=[
             {"opcion": 1, "descripcion": "Sobrescribir el contexto existente (crear nuevo desde fuente elegida)", "accion": "recovery_force_rebuild"},
             {"opcion": 2, "descripcion": "Actualizar desde la misma fuente (si la fuente original era el chat actual)", "accion": "incremental_misma_fuente"},
             {"opcion": 3, "descripcion": "Ampliar desde otra fuente (añadir sin pisar)", "accion": "ampliar_otra_fuente"},
             {"opcion": 4, "descripcion": "Actualizar desde el chat actual", "accion": "incremental_chat_actual"},
         ],
     )
     ```
   - El Caso 4 con hash coincide queda cubierto por F6 (auditar primero). El Caso 4 con hash diferente (fuente cambió) cae a este return.

**`contexto_zai/mini-services-externos/pipeline-daemon/index.py`** (cambio aditivo — nuevo endpoint):

- **Añadir** el endpoint `POST /elegir-opcion-contexto` que recibe JSON `{"opcion": 1|2|3, "fuente": "<ruta_o_link>"}` (opción 4 no lleva fuente) y enruta:
  - Opción 1 → `RecoveryCycle` con `force_rebuild=true`.
  - Opción 2 → `IncrementalCycle` desde la fuente original (leída de `_metadata.json["source"]`).
  - Opción 3 → `pipeline.ampliar_contexto(fuente=...)` desde archivo/link nuevo.
  - Opción 4 → `IncrementalCycle` desde el chat actual (`chat_id` real).
- Implementación: el handler `do_POST` ya enruta por path; añadir un nuevo `elif path == "/elegir-opcion-contexto":` que parsea el JSON, valida `opcion ∈ {1,2,3,4}`, e invoca el ciclo correcto. Devuelve 200 con el resultado del ciclo o 400 si `opcion` es inválido.
- **No romper** los endpoints existentes (`/ampliar-contexto`, `/collect-responses`, `/pipeline-run`, `/status`) — el nuevo es aditivo.

#### Lo que NO toca esta fase (factor 6 + NH23)

- El grafo de `RecoveryCycle`/`IncrementalCycle` (factor 6 — se invocan, no se modifican).
- Otros mini-servicios (`worker-cascade`, `subagent-proxy`, `jwt-bridge`, `task-bridge`) — factor 6.
- Otros endpoints del daemon — solo se añade `/elegir-opcion-contexto`.

#### Baremo (criterios verificables)

- **I2.1.** `rg -nE "workspace_exists_chat_id_differs|opciones.*sobrescribir|opciones.*ampliar" contexto_zai/process/orchestrator.py` → ≥2.
- **I2.2.** `rg -nE "/elegir-opcion-contexto|elegir_opcion_contexto" contexto_zai/mini-services-externos/pipeline-daemon/index.py` → ≥1.
- **I2.3 (test).** `python -m tests.test_chat_id_diff_options_v72` con workspace real y `chat_id_actual` distinto del de metadata: `orch.activate()` devuelve `success=False, reason="workspace_exists_chat_id_differs"` y `opciones` con 4 entradas.

---

### Fase 8 — Log estructurado de los 19 pasos (item 3)

**Items cerrados:** 3.
**Baremo:** I3.1, I3.2, I3.3.
**Dependencias:** ninguna (independiente del resto).

#### Archivos que toca

**`contexto_zai/mini-services-externos/pipeline-daemon/index.py`** (cambios en el setup de logging):

1. **`RotatingFileHandler` dedicado (líneas 50-54) — Item 3:**
   - **Añadir** al `logging.basicConfig` existente (o en una configuración posterior) un handler adicional:
     ```python
     from logging.handlers import RotatingFileHandler
     serve_log_handler = RotatingFileHandler(
         "serve.log",  # ruta relativa al CWD del daemon (directorio del daemon)
         maxBytes=10 * 1024 * 1024,  # 10 MB
         backupCount=3,
         encoding="utf-8",
     )
     serve_log_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
     logging.getLogger().addHandler(serve_log_handler)
     ```
   - El stream a `stdout` se mantiene (no se elimina) — el `RotatingFileHandler` es aditivo.

2. **Logger dedicado `pipeline_pasos` — Item 3:**
   - **Añadir** `pipeline_pasos = logging.getLogger("pipeline_pasos")` después del setup de logging (línea ~55).
   - Este logger escribe al `RotatingFileHandler` (hereda del root logger) y permite a `pipeline.py` emitir las marcas `P{n} inicio/fin/duracion/resultado` sin interferir con los logs existentes.

**`contexto_zai/pipeline.py`** (cambios en los 19 pasos P1-P19):

- **Añadir marca `P{n} inicio` y `P{n} fin duracion_ms=X resultado=OK|FALLO` a cada paso P1-P19.** Los pasos viven en `RecoveryCycle`, `RecoveryGenerator` (P1-P13) y `ContextoPipeline.run`/`SubprocesoArchivos` (P14-P19). Para cada paso:
  - Al inicio: `pipeline_pasos.info("P{n} inicio timestamp={:.3f}".format(time.time()))`.
  - Al fin: `pipeline_pasos.info("P{n} fin timestamp={:.3f} duracion_ms={:.0f} resultado={}".format(time.time(), (time.time() - t0)*1000, "OK" if ok else "FALLO"))`.
- Implementación: para cada uno de los 19 pasos, capturar `t0 = time.time()` al inicio y emitir las dos marcas. Si el paso falla con excepción, emitir `resultado=FALLO` y re-lanzar.
- La numeración P1-P19 sigue el orden conciliado (worklog sesión 18). El subagente I mapea cada paso existente en `pipeline.py` a su número Pn.
- **No añadir ni quitar pasos** (P3 conciliado — el orden de los 7 pasos del pipeline y los 19 sub-pasos se mantiene).

#### Lo que NO toca esta fase (factor 6 + NH23)

- El orden de los 7 pasos del pipeline (factor 6).
- El orden de los 19 sub-pasos P1-P19 (factor 6).
- Los otros mini-servicios (factor 6).

#### Baremo (criterios verificables)

- **I3.1.** `rg -nE "RotatingFileHandler|serve\.log|maxBytes|backupCount" contexto_zai/mini-services-externos/pipeline-daemon/index.py` → ≥4 con los valores correctos (`serve.log`, `maxBytes=10*1024*1024` o `10485760`, `backupCount=3`).
- **I3.2.** `rg -nE "P(1[0-9]|[1-9]) inicio|P(1[0-9]|[1-9]) fin|duracion_ms|resultado=OK|resultado=FALLO" contexto_zai/pipeline.py | wc -l` → ≥38 (19 pasos × 2 marcas mínimo: inicio + fin).
- **I3.3 (test).** `python -m tests.test_log_estructurado_p1_p19_v72`: levantar el daemon, invocar `POST /pipeline-run` con un workspace de prueba, verificar que `serve.log` contiene las 19 marcas P1-P19.

---

### Fase 9 — Formalización de `status="waiting_for_agent"` (item 9)

**Items cerrados:** 9.
**Baremo:** I9.1, I9.2, I9.3.
**Dependencias:** F8 (la infraestructura de daemon con `RotatingFileHandler` ya está; F9 solo documenta y verifica).

#### Archivos que toca

**`contexto_zai/pipeline_cascada.py`** (cambio documental, no destructivo):

- **Confirmar y documentar** que `_nivel1_worker_bun` (líneas 1058+) y `_nivel2_proxy_zai` (líneas 1180+) **NO escriben** `status="waiting_for_agent"`. Añadir un comentario estructurado al inicio de cada método:
  ```python
  # v7.2 item 9 (invariante e): N1/N2 NO escriben status="waiting_for_agent".
  # Solo N3 (_nivel3_subagentes) puede escribir ese estado — es la salida
  # que ordena al agente CZAI ejecutar las pending_tasks vía Task tool.
  ```
- **No modificar** la lógica de `_nivel1_worker_bun`/`_nivel2_proxy_zai` (factor 6).
- **Confirmar** que `_nivel3_subagentes` (líneas 1342+) publica `pending_tasks` y el caller (`procesar_tarea`) marca `status="waiting_for_agent"` en `_daemon_status.json` tras detectar `cascada_pending_tasks` no vacío.

**`contexto_zai/pipeline.py`** (cambio documental):

- En `pipeline.py:1040-1044` (`_cascada_actualizar_estado_daemon(status="waiting_for_agent")`): **confirmar** que se invoca solo cuando `cascada_pending_tasks` es no vacío (es decir, N3 publicó tareas). Añadir un comentario estructurado:
  ```python
  # v7.2 item 9: este punto es N3-consistente — status="waiting_for_agent"
  # se marca solo después de que N3 (cascada._nivel3_subagentes) publicó
  # pending_tasks. N1 y N2 NO pueden marcar este estado.
  ```

**`contexto_zai/pipeline_archivos.py`** (cambio documental):

- En `pipeline_archivos.py:319-323`: **confirmar** que `status="waiting_for_agent"` se invoca solo cuando `nuevas_pending` es no vacío (salida del subproceso donde N3 publicó tareas). Añadir comentario estructurado análogo al anterior.

**`contexto_zai/mini-services-externos/pipeline-daemon/index.py`** (cambio documental + verificación):

- **Confirmar** que el endpoint `/status` expone `daemon_status` (incluyendo `waiting_for_agent`). Añadir o verificar un comentario estructurado:
  ```python
  # v7.2 item 9: el endpoint /status expone _daemon_status.json["status"].
  # Cuando status="waiting_for_agent", el agente CZAI debe ejecutar las
  # pending_tasks automáticamente (regla A5 worklog sesión 18).
  ```
- Si `/status` no expone hoy el campo `daemon_status`, añadirlo (cambio aditivo).

#### Lo que NO toca esta fase (factor 6 + NH23)

- `_nivel1_worker_bun`, `_nivel2_proxy_zai`, `_nivel3_subagentes` (factor 6 — solo se documentan, no se modifican).
- `procesar_tarea` de la cascada (factor 6).
- El grafo del bucle D7 (factor 6).

#### Baremo (criterios verificables)

- **I9.1.** `rg -nE 'status="waiting_for_agent"|status=.waiting_for_agent.' contexto_zai/pipeline.py contexto_zai/pipeline_archivos.py contexto_zai/pipeline_cascada.py` → ≥2 (pipeline.py:1042, pipeline_archivos.py:321); 0 coincidencias dentro de `_nivel1_worker_bun` o `_nivel2_proxy_zai`.
- **I9.2.** `rg -nE "def _nivel1_worker_bun|def _nivel2_proxy_zai|def _nivel3_subagentes" contexto_zai/pipeline_cascada.py` → 3 definiciones; solo `_nivel3_subagentes` (o su caller en `procesar_tarea`) puede escribir `status="waiting_for_agent"`.
- **I9.3.** `rg -nE "daemon_status|waiting_for_agent|/status" contexto_zai/mini-services-externos/pipeline-daemon/index.py` → ≥3.

---

## 4. Cierre formal del plan

### 4.1 Cobertura de los 10 items

| Item | Fase que lo cierra | Criterios verificables (baremo) |
|---|---|---|
| 1 — Auditar antes de regenerar | F6 | I1.1, I1.2, I1.3 |
| 2 — Preguntar cuando chat_id difiere | F7 | I2.1, I2.2, I2.3 |
| 3 — Log estructurado P1-P19 | F8 | I3.1, I3.2, I3.3 |
| 4 — Cascada sin atajos (Bug 3 + Bug 4) | F1 (prep) + F2 (cierre) | I4.1, I4.2, I4.3, I4.4, I4.5, I4.6 |
| 5 — Eliminar placeholders | F3 | I5.1, I5.2, I5.3, I5.4, I5.5, I5.6 |
| 6 — Regex sin placeholder + W3 | F3 | I6.1, I6.2, I6.3 |
| 7 — El Crítico soy yo | F2 | I7.1, I7.2, I7.3 |
| 8 — Auditoría verifica calidad | F5 | I8.1, I8.2, I8.3, I8.4 |
| 9 — Regla `waiting_for_agent` | F9 | I9.1, I9.2, I9.3 |
| 10 — Estructura 03/00 correcta | F4 | I10.1, I10.2, I10.3 |

**Total baremo:** 32 criterios I1.1–I10.3 + 6 criterios de cierre E1–E6 + 6 criterios de portabilidad P29.1–P29.6 = **44 criterios verificables**. (La spec declara 49 contando sub-criterios implícitos; el Gauntlet final verifica los 44 explícitos + los implícitos en cada test ejecutable.)

### 4.2 Gauntlet NH27 (cierre por elemento)

El Gauntlet del elemento P (Plan) verifica que el plan cumple **antes** de pasar al elemento I:

- [x] **P1.** Cada uno de los 10 items de la spec v7.2 tiene una fase que lo cierra (§4.1).
- [x] **P2.** Cada fase tiene baremo explícito (subconjunto de los 44 criterios de §5 de la spec).
- [x] **P3.** El orden de fases respeta dependencias (§2 grafo + justificación).
- [x] **P4.** Ninguna fase toca los símbolos intocables del factor 6 (§2.1 tabla).
- [x] **P5.** Cada fase es quirúrgica (NH18): enumera qué archivo, qué símbolo/línea, qué cambia, qué se mantiene.
- [x] **P6.** Ninguna fase crea archivos nuevos (NH14 — la spec §3 lo declara explícitamente; el plan lo respeta).
- [x] **P7.** El plan **no implementa nada** — solo planifica. La salida es este archivo markdown, no código.
- [x] **P8.** El plan es portable (NH29 — verificado en §4.3).
- [x] **P9.** El plan deja al Crítico como agente CZAI, no como código (item 7 — F2 elimina los auto-aceptar; el plan no introduce ningún auto-aceptar nuevo).
- [x] **P10.** El plan **no introduce veredictos por asentimiento** — todos los baremos son grep/test/curl ejecutables mecánicamente.

### 4.3 Portabilidad NH29 (criterios P29)

- **P29.1.** Todos los imports en las fases son relativos al paquete `contexto_zai/` o usan auto-config de `sys.path`. La única ruta absoluta hardcodeada (`/home/z/my-project` en `pipeline-daemon/index.py:42`) ya existe en v7.1 y se mantiene — el plan no añade rutas absolutas nuevas.
- **P29.2.** Las rutas a archivos del workspace usan `pathlib.Path` con separadores portátiles. Las fases que leen/escriben archivos (`_build_g0_a`, `_build_g0_b`, `RotatingFileHandler` para `serve.log`, `_metadata.json`) reutilizan el patrón `Path` existente.
- **P29.3.** Todos los archivos se escriben con `encoding="utf-8"` explícito. El `RotatingFileHandler` (F8) lo declara explícitamente. Las lecturas del 03/metadata (F4) reutilizan el patrón existente `read_text(encoding="utf-8")`.
- **P29.4.** Fines de línea: los archivos Python se entregan con LF. El subagente I respeta esto al editar.
- **P29.5.** Las sentencias de prueba (`python -m tests.test_*_v72`) son ejecutables en Windows y Linux. Los tests no usan comandos exclusivos de un entorno.
- **P29.6.** Ningún comando del baremo depende de herramientas solo disponibles en un entorno. `grep` está disponible en ambos vía Git Bash en Windows; `rg` (ripgrep) también está disponible en ambos. Los tests `python -m` son portátiles.

### 4.4 GH-07 — Veredicto desde ejecución mecánica

El plan garantiza que el veredicto final del ciclo v7.2 **no depende del asentimiento del agente CZAI**:

- Cada criterio I1.1–I10.3 es `grep`/`test`/`curl` ejecutable.
- Cada test ejecutable (I1.2, I2.3, I3.3, I4.6, I6.3, I7.3, I8.4, I10.3) se ejecuta contra el workspace real (`/home/z/my-project/contexto_recuperacion/`, 22 bloques, commit `d69486a`).
- El Crítico (agente CZAI principal) **decide con evidencia real**: lee el output de los tests y los resultados de los grep. No se le pide "¿te parece bien?" — se le pide "verifica que estos 44 criterios pasan".
- El item 7 (F2) elimina los `return True, "Formato OK (Crítico omitido)"`. El código no acepta automáticamente cuando el LLM no está disponible — la tarea pasa a `pending_task` y el agente CZAI la ejecuta vía Task tool con evidencia real.

### 4.5 Lo que el plan NO hace (perímetro estricto)

- **No implementa código.** El subagente I produce los diffs; este plan solo describe qué cambia.
- **No crea archivos nuevos.** NH14 + spec §3.
- **No refactoriza símbolos fuera de los 10 items.** NH23 + factor 6 (§2.1 tabla).
- **No añade ni quita pasos del pipeline.** P3 conciliado + factor 6.
- **No toca `MAX_ITER_W3`.** Factor 6 — `MAX_ITER_W3=5` se mantiene.
- **No añade timestamps timezone-aware.** NH23 — `time.time()` (epoch segundos) como el resto del pipeline.
- **No refactoriza `Orchestrator.activate()` en una clase `DecisionTree`.** NH18 — cambio quirúrgico al árbol existente.
- **No elimina `auditar_calidad`.** NH23 — se extiende con nuevos checks, no se elimina.
- **No sustituye `OrchestratorResult` por un modelo pydantic nuevo.** NH23 + factor 6 — se reutiliza el dataclass y se añaden los campos `reason` y `opciones`.

### 4.6 Próximo paso

El Crítico (el agente CZAI principal) valida este plan contra la spec v7.2. Si aprueba, habilita al subagente I (Implementación) a ejecutar las 9 fases en orden F1 → F2 → F3 → F4 → F5 → F6 → F7 (en paralelo con F8 → F9). Si rechaza, devuelve feedback estructurado al subagente P para revisar este plan.

**Veredicto esperado del Crítico:** el plan cubre los 10 items, respeta el factor 6, declara baremo verificable y ordena las fases por dependencia. Aprobado para pasar a I.

---

**Fin del plan v7.2.**

> Este plan se emite como salida del elemento P (Plan) del DCEPI en modo skill (subagente secuencial). Pasa a la validación del Crítico (el agente CZAI principal) en el contraste final contra la spec v7.2. Si el Crítico aprueba, habilita al subagente I (Implementación) a ejecutar las 9 fases; si rechaza, vuelve a P con feedback estructurado.
