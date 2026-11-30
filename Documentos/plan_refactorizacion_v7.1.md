# Plan v7.1 — Header con timestamps completos + objetivo y secciones operativas vía W3 + auditoría completa con pending_tasks que enrutan

**Versión:** 7.1
**Fecha:** 2026-11-22
**Estado:** Emitido por subagente P; pendiente de ejecución por el agente implementador.
**Spec referenciada:** `Documentos/spec_recuperacion_contexto_v7.1.md` (461 líneas, 21 criterios de aceptación).
**Previa:** v7.0 (plan en `Documentos/plan_refactorizacion_v7.0.md`, commit local `a6a0b59`).

## 1. Mapeo fases → criterios de aceptación

| Fase | Criterios de la spec que cierra |
|---|---|
| F1 — F2: Período del header con timestamps completos | F2.1, F2.2, F2.3, F2.4 |
| F2 — Base compartida: `SubagentTask.tipo` + entrada genérica del W3 + prompts/validadores | AUD.3, F5.3, F6.2 |
| F3 — F5: Objetivo del proyecto vía subagente W3 | F5.1, F5.2, F5.4 |
| F4 — F6: Secciones D4/A3/A4 vía subagente W3 | F6.1, F6.3, F6.4 |
| F5 — P2: Subproceso de archivos invoca al W3 (no al LLM directo) | F5.5, P2.1, P2.2 |
| F6 — Auditoría completa con pending_tasks que enrutan | AUD.1, AUD.2, AUD.4, AUD.5, AUD.6, AUD.7 |
| F7 — Cierre formal | E1, E2, E3, E4, P29.1–P29.6 |

**Total:** 21 criterios de aceptación cubiertos en 7 fases. Ningún criterio queda sin fase.

## 2. Orden de dependencia

F1 → F2 → (F3 ∥ F4) → F5 → F6 → F7.

- **F1 va primero** porque es quirúrgico en `models.py:ThematicBlock.period_str` (líneas 195-203) y no depende de ningún otro cambio. Cerrar F1 primero desbloquea el header correcto del workspace actual sin esperar a la cascada de cambios.
- **F2 va segunda** porque prepara la base compartida: añade el campo `tipo` a `SubagentTask` (necesario para la auditoría de F6) y añade el método `CicloW3.ejecutar_subagente_generacion` con sus cuatro prompts y cuatro validadores (necesario para F3 y F4). Sin esta fase, F3/F4 no tendrían dónde invocar al W3 genérico.
- **F3 y F4 son paralelizables** entre sí (ambas dependen de F2 y son quirúrgicas en `estado_generator.py` sobre funciones distintas: `_extraer_objetivo_de_bloques` vs `_build_d4`/`_build_a3`/`_build_a4`). El orden de ejecución es indistinto; el plan las enumera en orden F3 → F4 por legibilidad.
- **F5 depende de F3 y F4** porque el subproceso de archivos (`pipeline_archivos.py`) debe pasar un `launcher` al `EstadoGenerator` para que los `_build_*` y `_extraer_objetivo_de_bloques` efectivamente invoquen al W3. Sin F3/F4 implementados, pasar el launcher no produce ningún efecto nuevo.
- **F6 depende de F2** porque las pending_tasks nuevas usan el campo `tipo` añadido en F2. La auditoría es la última funcionalidad nueva porque desencadena pending_tasks que consumen los módulos terminados en F3/F4/F5; si se implementase antes, generaría tareas para módulos que aún no saben responderlas.
- **F7 cierra el ciclo** con el worklog, el Gauntlet determinista y la entrega empaquetada. Solo se ejecuta cuando los 21 criterios están verdes.

## 3. Detalle por fase

### F1 — F2: Período del header con timestamps completos

**Objetivo.** `ThematicBlock.period_str` deja de asumir orden ascendente en `self.exchanges` y deja de descartar la hora. Calcula `min()` y `max()` sobre todos los `start_datetime`/`end_datetime` de los exchanges del bloque y los formatea con `strftime('%Y-%m-%d %H:%M')`.

**Archivos tocados.** `contexto_zai/models.py` (quirúrgico en líneas 194-203).

**Tareas.**
1. En `ThematicBlock.period_str` (`models.py:195-203`):
   - Sustituir `first = self.exchanges[0].start_datetime` por `starts = [ex.start_datetime for ex in self.exchanges]`.
   - Sustituir `last = self.exchanges[-1].end_datetime` por `ends = [ex.end_datetime for ex in self.exchanges]`.
   - Calcular `first = min(starts)` y `last = max(ends)` sobre las dos listas combinadas (de forma que el período cubra desde el primer inicio hasta el último fin, sin depender del orden).
   - Eliminar la rama `if last < first: last = first` (queda cubierta por construction por `min/max`).
   - Cambiar `strftime('%Y-%m-%d')` por `strftime('%Y-%m-%d %H:%M')` en ambos extremos.
   - Mantener la salida `f"{first.strftime(...)} -> {last.strftime(...)}"` y el early return `"sin datos"` cuando `self.exchanges` es vacío.
2. Verificar que el header del workspace actual deja de mostrar `2026-11-03 -> 2026-11-03` y pasa a mostrar `2026-10-30 14:54 -> 2026-11-03 02:05` en el bloque de ejemplo.

**Verificación (criterios de la spec).**
- **F2.1.** `grep -nE "min\(.*start_datetime|max\(.*end_datetime" contexto_zai/models.py` debe mostrar las dos llamadas en `period_str`.
- **F2.2.** `grep -nE "strftime\('%Y-%m-%d %H:%M'\)" contexto_zai/models.py` debe mostrar al menos una coincidencia en `period_str`.
- **F2.3.** Test ejecutable: construir un `ThematicBlock` con dos exchanges en orden descendente (timestamp del exchange 2 > timestamp del exchange 1, pero el exchange 2 se añade primero) y verificar `period_str == "2026-10-30 14:54 -> 2026-11-03 02:05"`. Script de prueba: `tests/test_period_str_v71.py`.
- **F2.4.** En el workspace actual (commit `a6a0b59`), abrir cualquier `bloque_*.md` y verificar que el header `**Período:**` muestra fecha+hora y los dos extremos son distintos cuando el bloque abarca más de un día.

### F2 — Base compartida: `SubagentTask.tipo` + entrada genérica del W3 + prompts/validadores

**Objetivo.** Sentar la base que consumen F3, F4, F5 y F6:
1. `SubagentTask` gana el campo `tipo: str = ""` (backward compatible, default vacío).
2. `CicloW3` gana el método público `ejecutar_subagente_generacion(prompt, contexto, tipo_validador, llm=None) -> str` que ejecuta el grafo interno del W3 (cascada → Crítico → reintento hasta `MAX_ITER_W3`) sobre una tarea de generación genérica (no solo bloques).
3. Se añaden las constantes de prompt `PROMPT_OBJETIVO_DESDE_RESUMENES`, `PROMPT_D4_RESTRICCIONES`, `PROMPT_A3_ERRORES`, `PROMPT_A4_INSTRUCCIONES` y los validadores `_validar_objetivo_critico`, `_validar_d4_critico`, `_validar_a3_critico`, `_validar_a4_critico`.
4. No se tocan `PROMPT_FUSIONADO_W1W2W3` ni `_ciclo_w3` (factor 6 de protección).

**Archivos tocados.** `contexto_zai/models.py` (quirúrgico en `SubagentTask`, líneas 770-789) y `contexto_zai/pipeline_w3.py` (quirúrgico: nuevo método + nuevas constantes + nuevas funciones validadoras).

**Tareas.**
1. En `models.py:SubagentTask` (líneas 770-789):
   - Añadir el campo `tipo: str = ""` después de `context: dict = Field(default_factory=dict)`.
   - Actualizar el docstring para documentar el campo `tipo` (categorías: `"auxiliar_bloque"`, `"resumen_bloque"`, `"header_bloque"`, `"contenido_bloque"`, `"metadata"`, `"processed_blocks"`, `"archivo_recuperacion_00"`…`"_03"`, `"objetivo_proyecto"`, `"seccion_estado"`).
   - No tocar `task_id`, `purpose`, `prompt`, `context`. Sin breaking change.
2. En `pipeline_w3.py` (al final del módulo, después de la clase `CicloW3`):
   - Añadir las cuatro constantes de prompt como strings de módulo:
     - `PROMPT_OBJETIVO_DESDE_RESUMENES` — pide al LLM que, dados los RESUMENES de los bloques, redacte el objetivo del proyecto en 4 secciones (G0.A identidad, G0.B norte, G0.C acta de nacimiento + evolución, procedimiento de recuperación). Con marcador `{resumenes}` para interpolar el texto.
     - `PROMPT_D4_RESTRICCIONES` — pide al LLM que, dados los intercambios del tema activo, liste las restricciones explícitas del Director (prohibe/exige/prefiere). Con marcadores `{tema}` y `{intercambios}`.
     - `PROMPT_A3_ERRORES` — pide al LLM que identifique los errores técnicos discutidos (stack traces, fallos, bloqueos) en los intercambios. Con marcador `{intercambios}`.
     - `PROMPT_A4_INSTRUCCIONES` — pide al LLM que identifique las instrucciones emitidas por el Director y cuál sería el siguiente paso lógico. Con marcadores `{tema}` y `{intercambios}`.
   - Añadir las cuatro funciones validadoras (módulo-level, no métodos de clase, para mantener paridad con `_validar_resumen_w3`):
     - `_validar_objetivo_critico(texto: str) -> tuple[bool, str]` — valida que el texto tenga las 4 secciones esperadas (G0.A/G0.B/G0.C/procedimiento) y longitud mínima razonable (sin hardcoding: el umbral se toma de `OBJETIVO_MIN_CHARS` en `config.py` si existe; si no, 300 chars). Rechaza `Proyecto sobre:` explícitamente.
     - `_validar_d4_critico(texto: str) -> tuple[bool, str]` — valida que el texto no contenga `"No se identifican restricciones explícitas"` y que tenga al menos una línea que empiece con `-` (lista de restricciones) o un párrafo descriptivo de >= 80 chars.
     - `_validar_a3_critico(texto: str) -> tuple[bool, str]` — valida que el texto no contenga `"No se identifican errores abiertos"` y que tenga al menos una línea que empiece con `-` (lista de errores) o un párrafo descriptivo de >= 80 chars.
     - `_validar_a4_critico(texto: str) -> tuple[bool, str]` — valida que el texto no contenga `"El agente respondió al último intercambio"` y que tenga al menos un párrafo de >= 80 chars describiendo el siguiente paso.
   - Añadir en `CicloW3` el método `@staticmethod ejecutar_subagente_generacion(prompt: str, contexto: dict, tipo_validador: str, llm: Optional[PlatformLLM] = None) -> str`:
     - Selector de validador por `tipo_validador` (`"objetivo"` → `_validar_objetivo_critico`, `"d4"` → `_validar_d4_critico`, `"a3"` → `_validar_a3_critico`, `"a4"` → `_validar_a4_critico`). Si el `tipo_validador` no existe, lanza `ValueError`.
     - Bucle interno idéntico al de `_ciclo_w3` (líneas 413-551): hasta `MAX_ITER_W3` intentos. En cada intento:
       1. Construye el prompt final interpolando `contexto` en el prompt plantilla recibido.
       2. Llama a la cascada (`CascadaAccesoLLM`) con el prompt como tarea de generación. Reutiliza el método existente de la cascada para llamar al LLM; si la cascada no expone una entrada de "generar texto" genérica, llamar directamente a `llm.call(prompt)` vía el `_llm` inyectado (la cascada es el acceso al LLM; el W3 la usa; el subproceso no).
       3. El Crítico valida la respuesta (`_validar_<tipo>_critico`).
       4. Si el Crítico aprueba, devuelve el texto validado.
       5. Si el Crítico rechaza, reinterpolar el feedback en el prompt para el próximo intento (igual que `_ciclo_w3` hace con el RESUMEN).
     - Si agota `MAX_ITER_W3`, devolver la última respuesta aunque no haya validado (con warning en log). El subproceso decide qué hacer con el texto.
   - El método usa lazy imports (`from contexto_zai.pipeline_cascada import CascadaAccesoLLM`) para evitar dependencia circular, igual que `_ciclo_w3`.
3. No tocar `_ciclo_w3`, `_validar_resumen_w3`, `_validar_resumen_critico_subagente`, `PROMPT_FUSIONADO_W1W2W3` (factor 6 de protección).

**Verificación (criterios de la spec).**
- **AUD.3.** `grep -nE "tipo:\s*str\s*=\s*\"\"" contexto_zai/models.py` debe mostrar el campo en `SubagentTask`.
- **F5.3.** `grep -nE "PROMPT_OBJETIVO_DESDE_RESUMENES|_validar_objetivo_critico" contexto_zai/pipeline_w3.py` debe mostrar al menos dos coincidencias.
- **F6.2.** `grep -nE "PROMPT_(D4|A3|A4)_|_validar_(d4|a3|a4)_critico" contexto_zai/pipeline_w3.py` debe mostrar las 6 constantes/funciones (3 prompts + 3 validadores).

### F3 — F5: Objetivo del proyecto vía subagente W3

**Objetivo.** `_extraer_objetivo_de_bloques` deja de generar `Proyecto sobre: {temas_str}.`. En su lugar lee los RESUMENES de los bloques del workspace e invoca a `CicloW3.ejecutar_subagente_generacion(prompt=PROMPT_OBJETIVO_DESDE_RESUMENES, contexto={"resumenes": ...}, tipo_validador="objetivo", llm=self._llm)`. Las dos primeras fuentes de la cascada (`_extraer_objetivo_de_worklog`, `_extraer_objetivo_de_documentacion`) no se tocan.

**Archivos tocados.** `contexto_zai/generation/estado_generator.py` (quirúrgico en `_extraer_objetivo_de_bloques`, líneas 1354-1383).

**Tareas.**
1. En `EstadoGenerator._extraer_objetivo_de_bloques` (líneas 1354-1383):
   - Sustituir el cuerpo actual (que lee `_metadata.json["tema_a_archivo"]` y formatea `Proyecto sobre: {temas_str}.`) por:
     1. Verificar `self._workspace_dir`; si no, devolver `None`.
     2. Listar todos los `bloque_*.md` del workspace con `sorted(ws.glob("bloque_*.md"))`.
     3. Para cada bloque, leer las primeras líneas y extraer el RESUMEN (línea que empieza con `RESUMEN:`). Acumular los RESUMENES no vacíos en una lista.
     4. Si la lista está vacía, devolver `None` (cae al Caso C en `_asegurar_objetivo_proyecto`).
     5. Concatenar los RESUMENES en un string único (`resumenes_str`) separados por `\n\n---\n\n`.
     6. Lazy import: `from contexto_zai.pipeline_w3 import CicloW3, PROMPT_OBJETIVO_DESDE_RESUMENES` dentro del método.
     7. Interpolar `resumenes_str` en el prompt: `prompt_final = PROMPT_OBJETIVO_DESDE_RESUMENES.format(resumenes=resumenes_str)`.
     8. Llamar a `CicloW3.ejecutar_subagente_generacion(prompt=prompt_final, contexto={"resumenes": resumenes_str, "workspace_dir": str(self._workspace_dir)}, tipo_validador="objetivo", llm=getattr(self, "_llm", None))`.
     9. Devolver el texto validado (puede ser el contenido completo de `03_objetivo_proyecto.md`).
   - El método sigue devolviendo `Optional[str]` (devuelve `None` si no hay bloques con RESUMEN; lanza la excepción del W3 hacia arriba si la cascada falla y `MAX_ITER_W3` se agota — el llamador `_asegurar_objetivo_proyecto` la captura con `try/except`).
2. No tocar `_extraer_objetivo_de_worklog` (líneas 1077-1291) ni `_extraer_objetivo_de_documentacion` (líneas 1293-1352). Solo cambia la tercera fuente de la cascada.
3. Mantener el comentario histórico sobre `Proyecto sobre:` solo en docstrings o comentarios explicativos, NO en código activo.

**Verificación (criterios de la spec).**
- **F5.1.** `grep -nE "CicloW3\.ejecutar_subagente_generacion|_extraer_objetivo_de_bloques" contexto_zai/generation/estado_generator.py` debe mostrar la invocación al W3 dentro de `_extraer_objetivo_de_bloques`.
- **F5.2.** `grep -nE 'f?"Proyecto sobre:' contexto_zai/generation/estado_generator.py` debe mostrar 0 coincidencias en código activo (solo en comentarios docstring históricos si los hay).
- **F5.4.** Test ejecutable sobre el workspace real: borrar (o renombrar temporalmente) `/home/z/my-project/worklog.md` y el `03_objetivo_proyecto.md` del workspace, ejecutar `SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=...)` y verificar que el `03` generado contiene las 4 secciones (G0.A/G0.B/G0.C/procedimiento) y NO contiene `Proyecto sobre:`. Script de prueba: `tests/test_objetivo_via_w3_v71.py`.

### F4 — F6: Secciones D4/A3/A4 vía subagente W3

**Objetivo.** `_build_d4`, `_build_a3`, `_build_a4` mantienen el regex como fallback de backward-compatibilidad (sin launcher), pero cuando hay `launcher`:
- `_build_d4`: invoca al W3 con `PROMPT_D4_RESTRICCIONES` y validador `d4`.
- `_build_a3`: invoca al W3 con `PROMPT_A3_ERRORES` y validador `a3`.
- `_build_a4`: invoca al W3 con `PROMPT_A4_INSTRUCCIONES` y validador `a4`.

Cada llamada pasa por el W3 (prepara prompt → cascada → Crítico → reintento). El subproceso de archivos recibe el texto validado y lo escribe en la sección correspondiente del `00_estado_actual.md`.

**Archivos tocados.** `contexto_zai/generation/estado_generator.py` (quirúrgico en `_build_d4` líneas 387-456, `_build_a3` líneas 641-709, `_build_a4` líneas 812-889).

**Tareas.**
1. En `_build_d4` (líneas 387-456):
   - Añadir al inicio del método (después del docstring) una rama:
     ```python
     if self._launcher is not None:
         try:
             from contexto_zai.pipeline_w3 import CicloW3, PROMPT_D4_RESTRICCIONES
             intercambios_str = "\n\n".join(
                 f"[Director]: {ex.director_msg.content[:2000]}\n[Agente]: {ex.agent_msgs[-1].content[:2000] if ex.agent_msgs else ''}"
                 for ex in (recent[-15:] if len(recent) > 15 else recent)
             )
             prompt_final = PROMPT_D4_RESTRICCIONES.format(
                 tema=tema_actual or "(sin tema activo)",
                 intercambios=intercambios_str,
             )
             return CicloW3.ejecutar_subagente_generacion(
                 prompt=prompt_final,
                 contexto={"tema": tema_actual, "workspace_dir": str(self._workspace_dir) if self._workspace_dir else ""},
                 tipo_validador="d4",
                 llm=getattr(self, "_llm", None),
             )
         except Exception as e:
             logger.warning("F6 D4: invocación W3 falló, cayendo a regex: %s", e)
             # Caer al regex histórico (código existente abajo)
     ```
   - El código del regex histórico (líneas 422-456) se mantiene intacto como fallback.
2. En `_build_a3` (líneas 641-709):
   - Añadir al inicio del método (después del docstring) una rama análoga:
     ```python
     if self._launcher is not None:
         try:
             from contexto_zai.pipeline_w3 import CicloW3, PROMPT_A3_ERRORES
             intercambios_str = "\n\n".join(
                 f"[Exchange {ex.id}] [Director]: {ex.director_msg.content[:1500]}\n[Agente]: {ex.agent_msgs[-1].content[:1500] if ex.agent_msgs else ''}"
                 for ex in (recent[-15:] if len(recent) > 15 else recent)
             )
             prompt_final = PROMPT_A3_ERRORES.format(intercambios=intercambios_str)
             return CicloW3.ejecutar_subagente_generacion(
                 prompt=prompt_final,
                 contexto={"workspace_dir": str(self._workspace_dir) if self._workspace_dir else ""},
                 tipo_validador="a3",
                 llm=getattr(self, "_llm", None),
             )
         except Exception as e:
             logger.warning("F6 A3: invocación W3 falló, cayendo a regex: %s", e)
             # Caer al regex histórico (código existente abajo)
     ```
   - El código del regex histórico (líneas 651-709) se mantiene intacto como fallback. Las constantes `_ERROR_PATTERNS` y `_ERROR_REGEX` se preservan.
3. En `_build_a4` (líneas 812-889):
   - Añadir al inicio del método (después del docstring) una rama análoga:
     ```python
     if self._launcher is not None:
         try:
             from contexto_zai.pipeline_w3 import CicloW3, PROMPT_A4_INSTRUCCIONES
             intercambios_str = "\n\n".join(
                 f"[Exchange {ex.id}] [Director]: {ex.director_msg.content[:2000]}\n[Agente]: {ex.agent_msgs[-1].content[:1500] if ex.agent_msgs else ''}"
                 for ex in (recent[-10:] if len(recent) > 10 else recent)
             )
             prompt_final = PROMPT_A4_INSTRUCCIONES.format(
                 tema=tema_actual or "(sin tema activo)",
                 intercambios=intercambios_str,
             )
             return CicloW3.ejecutar_subagente_generacion(
                 prompt=prompt_final,
                 contexto={"tema": tema_actual, "workspace_dir": str(self._workspace_dir) if self._workspace_dir else ""},
                 tipo_validador="a4",
                 llm=getattr(self, "_llm", None),
             )
         except Exception as e:
             logger.warning("F6 A4: invocación W3 falló, cayendo a heurísticas: %s", e)
             # Caer a las heurísticas existentes (código abajo)
     ```
   - El código de las heurísticas (líneas 826-889) se mantiene intacto como fallback. La constante `_PALABRAS_PENDIENTE` se preserva.
4. No tocar `_build_d2`, `_build_d3`, `_build_a1`, `_build_a2`. Lo conciliado es solo D4/A3/A4.

**Verificación (criterios de la spec).**
- **F6.1.** `grep -nE "_build_d4|_build_a3|_build_a4|CicloW3\.ejecutar_subagente_generacion" contexto_zai/generation/estado_generator.py` debe mostrar que cada `_build_*` tiene una rama `if self._launcher is not None:` que invoca al W3.
- **F6.3.** Test ejecutable sobre el workspace real: regenerar `00_estado_actual.md` (con launcher) y verificar que las secciones D4, A3, A4 contienen texto real extraído (no los mensajes `No se identifican...` ni `El agente respondió...`). Script de prueba: `tests/test_secciones_estado_via_w3_v71.py`.
- **F6.4.** `grep -nE "patterns\s*=|_ERROR_PATTERNS|_PALABRAS_PENDIENTE" contexto_zai/generation/estado_generator.py` debe mostrar que las constantes de fallback siguen existiendo.

### F5 — P2: Subproceso de archivos invoca al W3 (no al LLM directo)

**Objetivo.** El subproceso de archivos (`SubprocesoArchivos._generar_archivos_recuperacion`) pasa un `launcher` al `EstadoGenerator` para que los `_build_d4`/`_build_a3`/`_build_a4` y `_extraer_objetivo_de_bloques` (implementados en F3/F4) efectivamente invoquen al W3. El subproceso NO accede al LLM directamente; toda llamada LLM pasa por el W3 vía el `EstadoGenerator`.

**Archivos tocados.** `contexto_zai/pipeline_archivos.py` (quirúrgico en `_generar_archivos_recuperacion`, línea 143).

**Tareas.**
1. En `_generar_archivos_recuperacion` (línea 143):
   - Cambiar la construcción del `EstadoGenerator` para pasarle un `launcher`:
     ```python
     # v7.1 P2: el EstadoGenerator necesita un launcher para que _build_d4/_build_a3/_build_a4
     # y _extraer_objetivo_de_bloques invoquen al W3 (F5/F6). El launcher es un
     # ProcesadorIntercambios configurado para despachar al W3.
     from contexto_zai.subagents.launcher import SubagentLauncher
     launcher = SubagentLauncher()
     estado_gen = EstadoGenerator(
         workspace_dir=ws, chat_id=chat_id, launcher=launcher
     )
     ```
   - Si el constructor de `SubagentLauncher` requiere parámetros (workspace_dir, llm, etc.), pasárselos. Si `SubagentLauncher` no es la clase correcta (el código existente en `estado_generator.py:1523` valida `isinstance(self._launcher, ProcesadorIntercambios)`), usar `ProcesadorIntercambios` en su lugar. Verificar el import correcto en `subagents/launcher.py` o `procesadores/`.
   - El `llm` ya está resuelto en el subproceso (líneas 92-102 de `pipeline_archivos.py`); pasarlo al launcher si su constructor lo acepta, para que el W3 lo reciba por inyección y no construya otro `ZaiLLM()` por defecto.
2. No añadir nuevas llamadas a `CascadaAccesoLLM`, `urllib`, `requests.post`, ni `ZaiLLM().call` en `pipeline_archivos.py`. Toda llamada LLM pasa por el `EstadoGenerator` → `CicloW3.ejecutar_subagente_generacion` → `CascadaAccesoLLM` (inyectada dentro del W3).
3. No tocar `_consolidar_decisiones_llm`, `_regenerar_indice_tras_enriquecimiento`, `_normalizar_bloques_externos`, `_regenerar_sintesis_contexto`, `_reemplazar_placeholders_objetivo`. Estas funciones no necesitan LLM nuevo.

**Verificación (criterios de la spec).**
- **P2.1.** `grep -nE "EstadoGenerator\(|launcher=|CicloW3\." contexto_zai/pipeline_archivos.py` debe mostrar que el `EstadoGenerator` se construye con `launcher=...` y no hay llamadas directas al W3 o a la cascada desde el subproceso (la invocación al W3 ocurre dentro del `EstadoGenerator`, no aquí).
- **P2.2.** `grep -nE "CascadaAccesoLLM\(|urllib\.request|requests\.post|ZaiLLM\(\)\.call" contexto_zai/pipeline_archivos.py` debe mostrar 0 coincidencias nuevas (las existentes de v7.0 son del paso de placeholders, se mantienen).
- **F5.5.** `grep -nE "urllib|requests\.post|ZaiLLM\(\)\.call" contexto_zai/pipeline_archivos.py` debe mostrar 0 coincidencias nuevas en el paso 4 (objetivo); el paso 4 delega al `EstadoGenerator._asegurar_objetivo_proyecto()` que a su vez invoca al W3 vía `_extraer_objetivo_de_bloques`.

### F6 — Auditoría completa con pending_tasks que enrutan

**Objetivo.** La auditoría verifica existencia y calidad de TODOS los archivos del workspace (4 archivos de recuperación + bloques + auxiliares + metadata + processed_blocks). Cada carencia se encola como `pending_task` con campo `tipo` que enruta al módulo responsable. La auditoría NO ejecuta la corrección (P1 conciliado). El bucle D7 consume `_pending_tasks.json` y despacha por `tipo` vía una tabla `TIPO_A_MODULO`.

**Archivos tocados.** `contexto_zai/pipeline_auditoria.py` (ampliar `auditar_calidad` o añadir `auditar_workspace_completo`; ampliar `auditar_completitud` para incluir las nuevas pending_tasks), `contexto_zai/pipeline_d7.py` (añadir tabla `TIPO_A_MODULO` y dispatcher).

**Tareas.**
1. En `pipeline_auditoria.py`:
   - Añadir método `@staticmethod auditar_workspace_completo(workspace_dir: Path | str) -> dict` que recorra:
     1. **Bloques** (`bloque_*.md`): para cada bloque verifica header (`# Bloque temático: ...` o `# Bloque cronológico`), primera línea `RESUMEN:` con longitud en rango `RESUMEN_MIN_CHARS`..`RESUMEN_MAX_CHARS`, separador `\n\n---\n\n` entre RESUMEN y contenido, contenido no vacío. Las carencias generan pending_tasks con `tipo` en `{resumen_bloque, header_bloque, contenido_bloque}`.
     2. **Auxiliares** (`_responses/bloque_NN_{nombre,decisiones,temas}.txt`): existence + no vacío + formato esperado (`DECISION: ... | ALCANCE: ...` en decisiones, snake_case en nombre, keywords en temas). Las carencias generan pending_tasks con `tipo="auxiliar_bloque"`.
     3. **Metadata** (`_metadata.json`): existence + campos obligatorios (`tema_a_archivo`, `ultimo_timestamp`, `total_exchanges`) + consistencia con bloques físicos. Las carencias generan pending_tasks con `tipo="metadata"`.
     4. **Processed blocks** (`_processed_blocks.json`): existence + todos los bloques físicos representados como `completed` o `pending` + sin entradas huérfanas. Las carencias generan pending_tasks con `tipo="processed_blocks"`.
     5. **Los 4 archivos de recuperación**: delega al `auditar_calidad` existente (líneas 254-348), pero mapea las deficiencias a pending_tasks con `tipo` en `{archivo_recuperacion_00, _01, _02, _03, objetivo_proyecto, seccion_estado}` según la deficiencia.
   - Cada pending_task generada es un `dict` (o `SubagentTask`) con campos `task_id` (ej: `auditar_resumen_bloque_bloque_05`), `purpose`, `prompt`, `context` (con `workspace_dir`, `bloque_id` si aplica, `tipo`), `tipo` (la clave de enrutamiento).
   - Los `tipo` son constantes de módulo (no strings mágicos). Definir al inicio del archivo:
     ```python
     TIPO_AUXILIAR_BLOQUE = "auxiliar_bloque"
     TIPO_RESUMEN_BLOQUE = "resumen_bloque"
     TIPO_HEADER_BLOQUE = "header_bloque"
     TIPO_CONTENIDO_BLOQUE = "contenido_bloque"
     TIPO_METADATA = "metadata"
     TIPO_PROCESSED_BLOCKS = "processed_blocks"
     TIPO_ARCHIVO_RECUPERACION_00 = "archivo_recuperacion_00"
     TIPO_ARCHIVO_RECUPERACION_01 = "archivo_recuperacion_01"
     TIPO_ARCHIVO_RECUPERACION_02 = "archivo_recuperacion_02"
     TIPO_ARCHIVO_RECUPERACION_03 = "archivo_recuperacion_03"
     TIPO_OBJETIVO_PROYECTO = "objetivo_proyecto"
     TIPO_SECCION_ESTADO = "seccion_estado"
     ```
   - Ampliar `auditar_completitud` (líneas 351-374) para llamar también a `auditar_workspace_completo` y devolver las pending_tasks nuevas en `resultado["pending_tasks"]` (lista de dicts con `tipo`).
   - No tocar `auditar_bloques` (sigue siendo la base para `sincronizar_registro`). No tocar `ProgressMonitor`.
   - La auditoría NO llama a `CicloW3`, `SubprocesoArchivos`, ni `EstadoGenerator` (P1 conciliado: detecta, no ejecuta).
2. En `pipeline_d7.py`:
   - Añadir tabla de enrutamiento `TIPO_A_MODULO: dict[str, str]` que mapea cada `tipo` al módulo responsable:
     ```python
     TIPO_A_MODULO = {
         "auxiliar_bloque": "CicloW3",          # re-enriquecer el bloque
         "resumen_bloque": "CicloW3",            # re-enriquecer el bloque
         "header_bloque": "SubprocesoArchivos",  # regenerar bloque físico
         "contenido_bloque": "SubprocesoArchivos",  # regenerar bloque físico
         "metadata": "SubprocesoArchivos",       # regenerar metadata + índice
         "processed_blocks": "AuditorWorkspace.sincronizar_registro",
         "archivo_recuperacion_00": "SubprocesoArchivos",  # regenerar 00
         "archivo_recuperacion_01": "SubprocesoArchivos",  # regenerar 01
         "archivo_recuperacion_02": "SubprocesoArchivos",  # regenerar 02
         "archivo_recuperacion_03": "SubprocesoArchivos",  # regenerar 03 (F5)
         "objetivo_proyecto": "SubprocesoArchivos",  # → W3 (F5)
         "seccion_estado": "SubprocesoArchivos",     # → W3 (F6)
     }
     ```
   - Añadir función `despachar_por_tipo(pending_task: SubagentTask, workspace_dir: Path | str) -> bool` que lee `pending_task.tipo`, mira `TIPO_A_MODULO[tipo]`, e invoca al módulo responsable. Sin `tipo`, no se despacha (invariante f).
   - Integrar `despachar_por_tipo` en el bucle `_bucle_d7_completitud` existente: antes de caer al comportamiento de "construir prompt corregido de enriquecimiento" (que es el default actual para bloques), mirar si la pending_task tiene `tipo` y despachar al módulo correcto. Las pending_tasks sin `tipo` (las existentes de v7.0) siguen el comportamiento actual (backward compat).
   - No tocar el grafo del bucle D7 (detectar → construir → ejecutar → re-auditar). Solo se añade el dispatcher por `tipo` antes de la lógica existente.

**Verificación (criterios de la spec).**
- **AUD.1.** `grep -nE "auditar_workspace_completo|auditar_bloques|auditar_auxiliares|auditar_metadata|auditar_processed_blocks" contexto_zai/pipeline_auditoria.py` debe mostrar el método nuevo y/o métodos auxiliares.
- **AUD.2.** `grep -nE '"tipo":|tipo=|tipo_a_modulo' contexto_zai/pipeline_auditoria.py` debe mostrar que las carencias se encolan con campo `tipo`.
- **AUD.4.** `grep -nE "TIPO_A_MODULO|despachar_por_tipo|enrutar_por_tipo" contexto_zai/pipeline_d7.py` debe mostrar la tabla y el dispatcher.
- **AUD.5.** Test ejecutable: en un workspace de prueba con deficiencias inducidas (borrar un `_responses/bloque_05_temas.txt`, borrar el RESUMEN de un bloque, corromper el `_metadata.json`), ejecutar `AuditorWorkspace.auditar_workspace_completo` y verificar que devuelve pending_tasks con `tipo` correcto para cada deficiencia. Script de prueba: `tests/test_auditoria_completa_v71.py`.
- **AUD.6.** Test ejecutable: las pending_tasks generadas por la auditoría son consumidas por el D7 y despachadas al módulo correcto. Verificar que cada `tipo` produce la llamada esperada al módulo responsable. Script de prueba: `tests/test_enrutamiento_pending_tasks_v71.py`.
- **AUD.7.** `grep -nE "CicloW3\.|SubprocesoArchivos\.|EstadoGenerator\(" contexto_zai/pipeline_auditoria.py` debe mostrar 0 coincidencias dentro de los métodos `auditar_*` (P1 conciliado: la auditoría detecta, no ejecuta).

### F7 — Cierre formal

**Objetivo.** Cerrar el ciclo DCEPI con veredicto, empaquetado y diff cero.

**Tareas.**
1. Actualizar `worklog.md` con entrada de sesión que registra:
   - Cierre de D, C, E, P con checklists íntegras.
   - Implementación de las 7 fases con evidencias (greps + tests).
   - Veredicto JSON del Gauntlet.
2. Ejecutar Gauntlet determinista: regresión vs golden master, perímetro archivos (sin archivos nuevos), perímetro líneas (cambios quirúrgicos), estática, dinámica, lógica con fuzzing.
3. Generar veredicto JSON con schema fijo del DCEPI.
4. Empaquetar entrega completa en `/home/z/my-project/download/contexto_zai_v7.1.zip`.
5. Generar `update_czai.ps1` desde la plantilla v1.1 con los pasos del script de entrega.
6. Generar sentencias de validación para Windows (NH29).
7. Ejecutar diff cero entre repositorio local y entrega. Archivar DIFF en `/home/z/my-project/upload/DIFF_ENTREGA_contexto_zai_v7.1.txt`.
8. Generar veredicto final asentado.

**Verificación (criterios de la spec).**
- **E1.** Existe entrada en el worklog para la sesión con el cierre formal v7.1.
- **E2.** Existen spec v7.1 y plan v7.1 en `Documentos/`.
- **E3.** El diff entre el repositorio actualizado y la entrega es cero.
- **E4.** El veredicto JSON del Gauntlet no tiene items fallados (cada criterio de la spec v7.1 se verifica individualmente).
- **P29.1.** Todos los imports son relativos al paquete `contexto_zai/` o usan auto-config de `sys.path` (patrón ya existente en `estado_generator.py:32-53`). Sin rutas absolutas hardcodeadas.
- **P29.2.** Las rutas a archivos del workspace usan `pathlib.Path` con separadores portátiles.
- **P29.3.** Todos los archivos se escriben con `encoding="utf-8"` explícito.
- **P29.4.** Fines de línea LF (sin CRLF).
- **P29.5.** Las sentencias de prueba (`python -m tests.test_*`) son ejecutables en Windows y Linux.
- **P29.6.** Ningún comando del baremo depende de herramientas solo disponibles en un entorno (`grep` disponible en ambos vía Git Bash en Windows).

## 4. Reglas de implementación

- **R1.** Cada fase cierra con su verificación contra los criterios de la spec. Si una fase no cumple, no se pasa a la siguiente.
- **R2.** El grafo de flujo interno de cada subproceso (cascada, W3, D7, subproceso de archivos) se mantiene. v7.1 solo añade entradas/salidas, no cambia la topología (factor 6 de protección).
- **R3.** Cambios quirúrgicos, no reescrituras (NH18). Ninguna fase crea archivos nuevos. Todas las ediciones son puntuales sobre archivos existentes.
- **R4.** Sin hardcoding (NH21). Los prompts son constantes de módulo (`PROMPT_*`). Los `tipo` de pending_tasks son constantes de módulo (`TIPO_*`). Los validadores son funciones nombradas (`_validar_*_critico`). Los umbrales se toman de `config.py` cuando existan.
- **R5.** Solo tocar lo conciliado (NH23). Las secciones D2/D3/A1/A2 no se tocan. Las dos primeras fuentes del objetivo (`_extraer_objetivo_de_worklog`, `_extraer_objetivo_de_documentacion`) no se tocan. Las implementaciones concretas de Zai (`platforms/zai/*`) no se tocan. Los mini-servicios no se tocan. `PROMPT_FUSIONADO_W1W2W3` y `_ciclo_w3` no se tocan.
- **R6.** Datos reales para validar (NH25). Los tests F2.3, F5.4, F6.3, AUD.5, AUD.6 se ejecutan sobre el workspace real del commit `a6a0b59`.
- **R7.** El worklog se actualiza al cierre de cada fase (P6), no todo al final.
- **R8.** Modo skill con subagente secuencial (NH28). El agente implementador ejecuta las fases en orden. El Director no valida el plan; solo prioriza el orden (que es el de la sección 2).
- **R9.** Portabilidad dual (NH29). Todos los comandos del baremo son ejecutables en Windows y Linux. `grep` se usa vía Git Bash en Windows o se acepta `findstr` como equivalente nativo.
- **R10.** Si se detecta algo mejorable fuera de lo conciliado (ej: integración con MB, refactor de `_build_g0_b`, cambios en `DecisionesGenerator`/`IndiceGenerator`, cambios en `SubagentLauncher`/`ProcesadorIntercambios`, cambios en `Exchange`/`Message`), NO se implementa; se explica en el worklog para re-conciliación C1.

## 5. Baremo de cumplimiento (resumen ejecutivo)

| Punto del baremo | Dónde se verifica | Fase |
|---|---|---|
| F2: grep en `models.py` muestra `min()`/`max()` con formato fecha+hora | F2.1 + F2.2 | F1 |
| F5: grep en `estado_generator.py` muestra invocación al W3 desde `_extraer_objetivo_de_bloques` | F5.1 | F3 |
| F6: grep en `estado_generator.py` muestra invocación al W3 desde `_build_d4`/`_build_a3`/`_build_a4` | F6.1 | F4 |
| Auditoría: `auditar_calidad` (o `auditar_workspace_completo`) verifica bloques, auxiliares, metadata, processed_blocks. Las carencias tienen campo `tipo` | AUD.1 + AUD.2 + AUD.7 | F6 |
| P2: `pipeline_archivos.py` invoca `CicloW3` para F5 y F6 (vía `EstadoGenerator` con launcher) | P2.1 + P2.2 + F5.5 | F5 |
| Portabilidad NH29: imports con auto-config, sentencias ejecutables en Windows y Linux | P29.1–P29.6 | F7 |

## 6. Lo que se mantiene fuera del alcance (va a re-conciliación C1 si se detecta)

- **Integración concreta con MB.** Mencionada en v7.0 §6 como pendiente para v7.1, pero no fue parte de la conciliación cerrada para v7.1. Si se detecta oportunidad de integrar MB en F5/F6 (porque la cascada N1→N2→N3 podría simplificarse con MB), NO se implementa; se explica para re-conciliación.
- **Eliminación efectiva de los defaults Zai en mini-servicios.** v7.0 los dejó intactos. v7.1 no los toca.
- **Refactor del `EstadoGenerator._build_g0_b` (síntesis del contexto).** Ya fue arreglado en v7.0 (D11). Si se detecta que la síntesis se desactualiza tras F6, NO se toca; se explica para re-conciliación.
- **Cambios en `DecisionesGenerator` o `IndiceGenerator`.** No están en la conciliación v7.1.
- **Cambios en el `SubagentLauncher` / `ProcesadorIntercambios`.** v7.1 los reutiliza sin modificar.
- **Cambios en el `Exchange` o `Message` modelos.** v7.1 no toca los modelos de intercambio.

---

**Fin del plan v7.1.**
