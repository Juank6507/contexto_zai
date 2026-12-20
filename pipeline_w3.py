"""contexto_zai/pipeline_w3.py -- Ciclo W3 (validación con Crítico) + cascada (v7.0 modularizado).

Contiene la clase ``CicloW3`` con los métodos estáticos migrados desde
``EnriquecimientoOrquestador`` que implementan el ciclo W3:

- ``_ciclo_w3`` (v6.20 F1) — bucle externo que llama a ``CascadaAccesoLLM``
  para acceder al LLM. Hasta ``MAX_ITER_W3=5`` iteraciones. Si la cascada
  completa el bloque, el Crítico valida la respuesta. Si falla, elimina
  el RESUMEN y reintenta con feedback.
- ``_validar_resumen_w3`` (v6.13 C7+C8+C10) — validación de formato
  rígido (longitud, oraciones, etiquetas prohibidas).
- ``_validar_resumen_critico_subagente`` (v6.20 F3) — Crítico que valida
  fidelidad del resumen al contenido del bloque (vía LLM).
- ``_llamar_cascada_llm`` (v6.20 F1) — llama a la cascada para acceso al
  LLM, devuelve la respuesta parseada o None.
- ``_enriquecer_bloques_con_fallback`` (v6.15 F7) — arnés thin que delega
  a ``CascadaAccesoLLM.procesar_tarea()`` por bloque.
- ``_enriquecer_bloques_post_run`` (v6.2) — post-procesa un
  ``OrchestratorResult`` para añadir fallback de bloques sin RESUMEN.
- ``_descubrir_bloques_incompletos`` (v6.17 F1) — función única que
  detecta bloques incompletos (4 artefactos: RESUMEN + 3 archivos).
- ``_bloque_esta_completo`` (v6.12 F5) — verificación de los 4 artefactos.
- ``_auditar_y_completar`` (v6.17 F7 → v6.18 F3) — si contexto_recuperacion
  existe, solo auditar + completar lo faltante.
- ``collect_responses`` (v4.2 → v6.17 F4) — recoge respuestas de
  ``_responses/`` y las integra al workspace vía ``Orquestador``.

La constante ``PROMPT_FUSIONADO_W1W2W3`` (v6.13 F5) vive aquí. Es el
prompt fusionado W1+W2+W3 que usan tanto el Nivel 2 de la cascada como
el Nivel 3 (subagentes del agente CZAI).

No cambia el grafo de flujo interno: solo mueve código.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

# v7.5 F3 (D3 — paralelización): ThreadPoolExecutor para lanzar W3 en paralelo.
from concurrent.futures import ThreadPoolExecutor, as_completed

# v7.0 F2: import tipado de la ABC (no se instancia directamente).
from contexto_zai.platforms.interfaces import PlatformLLM  # noqa: F401

from contexto_zai.config import WORKSPACE_OUTPUT_DIR
from contexto_zai.pipeline_auditoria import AuditorWorkspace

logger = logging.getLogger(__name__)


# ============================================================
# v6.13 F5: Prompt fusionado W1+W2+W3 en 1 sola llamada
# ============================================================

PROMPT_FUSIONADO_W1W2W3 = """Lee el siguiente bloque de intercambios entre un Director y un agente.

Genera una respuesta JSON con las siguientes claves:

1. "resumen": Un párrafo de 600-900 caracteres, exactamente 4 oraciones, separadas por punto y seguido. Sin secciones, sin listas, sin negritas, sin etiquetas. Estructura: (1) tema central, (2) decisiones principales, (3) temas específicos, (4) tipo de actividad.

2. "nombre": Un identificador en snake_case que resuma de qué trata el bloque (ej: "worker_bun_proxy_zai").

3. "decisiones": Una lista (array) de strings, cada uno con el formato "DECISION: descripción | ALCANCE: contexto". Si no hay decisiones reales, devuelve una lista vacía [].

CRITERIO DE DECISIONES (D8): Solo incluye decisiones IMPORTANTES del Director. Una decisión importante es aquella que:
- Define la arquitectura o el enfoque del proyecto (ej: "usar OOP", "separar en 3 capas").
- Cambia el rumbo del proyecto (ej: "eliminar el regex", "pasar a v6.12").
- Establece una regla o restricción permanente (ej: "prohibido indigo", "no mocks con datos reales").
NO incluyas descripciones de actividades técnicas del agente (ej: "crear la clase ProgressMonitor", "paginar get_messages_batch", "separar config.py"). Esas son implementaciones, no decisiones del Director.

4. "temas": Una lista (array) de strings con los temas abordados (2-5 keywords).

5. "verificacion": Un objeto con:
   - "completo": true si el bloque tiene contenido suficiente y el resumen cumple el rango de 600-900 chars. false si no.
   - "observaciones": texto explicando por qué está completo o no. Si el bloque tiene poco contenido (<2000 chars), indicar "bloque con contenido limitado, resumen proporcional". Si el resumen no cumple el rango pero el bloque tiene >2000 chars, indicar "resumen mejorable".

PROHIBICIONES:
- No uses etiquetas como "Tema central:", "Decisiones:", etc. en el resumen.
- No hagas listas con guiones ni numeración en el resumen.
- No incluyas código ni rutas de archivos en el resumen.
- El resumen debe ser texto natural en un solo párrafo.

Responde SOLO con el JSON, sin texto adicional.

Bloque:
{bloque_content}
"""


class CicloW3:
    """v6.20 F1: Ciclo W3 + helpers de enriquecimiento (refactor OOP v6.11 F5).

    Agrupa como ``@staticmethod`` los métodos relacionados con el ciclo W3
    (validación con Crítico) y el enriquecimiento de bloques. Antes vivían
    en ``EnriquecimientoOrquestador`` (v6.x). v7.0 los mueve aquí para
    separar responsabilidades.

    La clase es stateless — todos sus métodos son ``@staticmethod``.

    v7.3 A2.2 — Pipeline del W3 (9 pasos):

        Pasos 1-8 (generación/enriquecimiento vía N3, cascada con LLM):
        1. Recibir bloque/tarea a procesar.
        2. Construir prompt para el actuador (subagente N3).
        3. Invocar cascada N1→N2→N3 para acceso al LLM.
        4. N3 (subagente actuador) genera output usando el LLM.
        5. Recibir output del actuador.
        6. Validar formato del output (regex, longitud, estructura).
        7. Si formato OK → pasar al Crítico (paso 9).
        8. Si formato falla → reintentar con feedback (volver al paso 2).

        Paso 9 (Crítico — agente si comunicación fluye, si no N3 interno):
        9. El Crítico revisa el output según el Gauntlet de la tarea.
           - Si aprueba → W3 retorna el output.
           - Si rechaza → el agente termina su tarea de crítico, pasa
             rechazo a W3, W3 regenera (paso 2) y vuelve a invocar al
             agente como crítico (paso 9). Loop hasta aprobar o agotar
             iteraciones → tarea pasa a pending_task.

    El paso 9 NO pertenece al D7 (A4: el D7 no re-lanza W3).
    """

    @staticmethod
    def _validar_resumen_w3(
        resumen: str,
        bloque_content_len: int,
    ) -> tuple[bool, str]:
        """v6.13 C7+C8+C10: W3 validación ajena al ejecutor.

        Valida que el RESUMEN cumpla el formato rígido:
        1. Longitud 600-900 chars (RESUMEN_MIN_CHARS..RESUMEN_MAX_CHARS).
        2. Exactamente 4 oraciones (cuenta '.', '!', '?').
        3. Sin etiquetas prohibidas (Tema central:, Decisiones:, etc.).

        Devuelve (ok, motivo). Si ``ok=False``, ``motivo`` describe qué falló
        y se usará como feedback para el reintento (hasta MAX_ITER_W3).

        Regla de borde: si el bloque tiene < 2000 chars de contenido, se acepta
        el resumen con observaciones (no se exige rango estricto).
        """
        from contexto_zai.config import (
            RESUMEN_MIN_CHARS, RESUMEN_MAX_CHARS,
            RESUMEN_ORACIONES_ESPERADAS, RESUMEN_ETIQUETAS_PROHIBIDAS,
        )

        if not resumen or not resumen.strip():
            return False, "resumen vacío"

        r = resumen.strip()

        # v6.20 F3: sin excepción por tamaño de bloque — el Crítico siempre valida.

        # 1. Validar etiquetas prohibidas
        for etiqueta in RESUMEN_ETIQUETAS_PROHIBIDAS:
            if etiqueta in r:
                return False, f"contiene etiqueta prohibida: '{etiqueta}'"

        # 2. Validar longitud
        if len(r) < RESUMEN_MIN_CHARS:
            return False, f"longitud {len(r)} < {RESUMEN_MIN_CHARS} (muy corto)"
        if len(r) > RESUMEN_MAX_CHARS:
            return False, f"longitud {len(r)} > {RESUMEN_MAX_CHARS} (muy largo)"

        # 3. Validar número de oraciones
        # Cuenta '.', '!' y '?' como terminadores de oración,
        # PERO ignora puntos dentro de números (ej: "v6.13", "2.8%").
        # Heurística: split por ". " (punto + espacio) y contar segmentos no vacíos.
        # Para '!' y '?' sí se cuentan directamente (no aparecen en números).
        import re as _re
        # Contar '. ' (punto seguido de espacio o fin de string)
        puntos_oracion = len(_re.findall(r'\.\s+', r)) + (1 if r.endswith('.') else 0)
        # Sumar '!' y '?' (rara vez aparecen en números/códigos)
        signos_adic = r.count('!') + r.count('?')
        oraciones = puntos_oracion + signos_adic
        if oraciones != RESUMEN_ORACIONES_ESPERADAS:
            return False, f"{oraciones} oraciones (esperadas {RESUMEN_ORACIONES_ESPERADAS})"

        return True, "cumple formato rígido"

    @staticmethod
    def _validar_resumen_critico_subagente(
        resumen: str,
        bloque_content: str,
        block_id: str = "",
        llm: Optional[PlatformLLM] = None,
    ) -> tuple[bool, str]:
        """v6.20 F3: Crítico subagente que valida fidelidad del resumen al contenido.

        El Crítico es invocado por el W3 (no por la cascada) después de que la
        cascada devuelve la respuesta del LLM. Lo más importante es validar que
        el resumen se corresponda con la información del bloque; el formato es
        secundario.

        v7.0 F2: el modelo ``"glm-4-flash"`` hardcoded se reemplaza por
        ``llm.get_default_model_light()``. La llamada HTTP se delega en
        ``llm.call()``. ``llm`` se inyecta por parámetro; si es ``None``,
        se construye ``ZaiLLM()`` (default Zai).
        """
        # 1. Validación de formato rápida (sin LLM)
        formato_ok, formato_motivo = CicloW3._validar_resumen_w3(
            resumen, len(bloque_content)
        )
        if not formato_ok:
            return False, f"Formato: {formato_motivo}"

        # 2. Validación de fidelidad (con LLM vía cascada/proxy)
        import json as _json_c

        # v7.0 F2: resolver el LLM a usar. Default ZaiLLM() si no se inyecta.
        if llm is None:
            try:
                from contexto_zai.platforms.zai.zai_llm import ZaiLLM
                llm = ZaiLLM()
            except Exception as e:
                logger.warning(
                    "v6.20 F3 Crítico: %s no se pudo construir ZaiLLM default (%s) — "
                    "rechazando (la tarea pasa a pending_task).",
                    block_id, e,
                )
                # v7.2 F2 (item 7): el Crítico NO acepta automáticamente.
                # Devuelve False con motivo claro; el W3 reintenta con
                # feedback y, si agota MAX_ITER_W3, la tarea pasa a
                # pending_task. Antes devolvía (True, "Formato OK (Crítico
                # omitido)") — eso aceptaba sin validar (GH-07).
                return False, "Crítico: ZaiLLM no disponible — la tarea pasa a pending_task"
        # v7.0 F2: PROXY_LLM_TIMEOUT reemplaza PROXY_ZAI_TIMEOUT (alias deprecated
        # en config.py que apunta al mismo valor 10). El timeout efectivo es
        # PROXY_LLM_TIMEOUT * 3 (30s) para el Crítico (preserva v6.20 F3).
        try:
            from contexto_zai.config import PROXY_LLM_TIMEOUT
        except ImportError:
            try:
                from contexto_zai.config import PROXY_ZAI_TIMEOUT as PROXY_LLM_TIMEOUT
            except ImportError:
                logger.warning(
                    "v6.20 F3 Crítico: %s no se pudo importar config del proxy — "
                    "rechazando (la tarea pasa a pending_task).",
                    block_id,
                )
                # v7.2 F2 (item 7): el Crítico NO acepta automáticamente.
                return False, "Crítico: config no disponible — la tarea pasa a pending_task"

        bloque_truncado = bloque_content[:30000] if len(bloque_content) > 30000 else bloque_content

        prompt_critico = f"""Eres un Crítico que valida la fidelidad de un resumen respecto al contenido de un bloque.

## Criterios (en orden de importancia):

1. **Fidelidad al contenido**: ¿el resumen captura el tema central, decisiones principales y temas específicos?
2. **No omite información crítica**: ¿hay decisiones o temas importantes que el resumen no menciona?
3. **No inventa información**: ¿el resumen dice algo que no está en el bloque?
4. **Proporcionalidad**: ¿el resumen es proporcional al tamaño del bloque?
5. **Formato**: entre 600-900 caracteres, 4 oraciones, sin etiquetas prohibidas.

## Respuesta

Responde SOLO con JSON:
{{"valido": true/false, "motivo": "explicación"}}

## Bloque:

{bloque_truncado}

## Resumen:

{resumen}
"""
        # v7.0 F2: llamada al LLM vía PlatformLLM.call() en vez de
        # urllib directo. El modelo ``"glm-4-flash"`` hardcoded se
        # reemplaza por ``llm.get_default_model_light()``.
        try:
            proxy_resp = llm.call(
                messages=[{"role": "user", "content": prompt_critico}],
                model=llm.get_default_model_light(),
                max_tokens=500,
                temperature=0.1,
                timeout=PROXY_LLM_TIMEOUT * 3,
            )
            content_text = proxy_resp.get("choices", [{}])[0].get("message", {}).get("content", "")
            content_text = content_text.strip()
            if content_text.startswith("```json"):
                content_text = content_text[7:]
            if content_text.startswith("```"):
                content_text = content_text[3:]
            if content_text.endswith("```"):
                content_text = content_text[:-3]
            result = _json_c.loads(content_text.strip())
            valido = result.get("valido", False)
            motivo = result.get("motivo", "sin motivo")
            if valido:
                logger.info("v6.20 F3 Crítico: %s OK", block_id)
                return True, "Fidelidad validada"
            else:
                logger.info("v6.20 F3 Crítico: %s FAIL (%s)", block_id, motivo[:80])
                return False, f"Fidelidad: {motivo}"
        except Exception as e:
            logger.warning(
                "v6.20 F3 Crítico: %s error (%s) — rechazando (la tarea pasa a pending_task).",
                block_id, e,
            )
            # v7.2 F2 (item 7): el Crítico NO acepta automáticamente.
            # Antes aceptaba el resumen sin validar (violaba GH-07). Ahora
            # devuelve False con motivo claro; el W3 reintenta con
            # feedback y, si agota MAX_ITER_W3, la tarea pasa a
            # pending_task.
            return False, f"Crítico: llamada LLM falló ({e}) — la tarea pasa a pending_task"

    # ============================================================
    # v7.1 F2: validadores + ejecutar_subagente_generacion
    # ------------------------------------------------------------
    # Cuatro validadores para las tareas de generación genérica que
    # el W3 expone desde v7.1 (objetivo del proyecto, D4, A3, A4).
    # Son ``@staticmethod`` (paridad con ``_validar_resumen_w3`` y
    # ``_validar_resumen_critico_subagente``). ``ejecutar_subagente_generacion``
    # es la entrada genérica que el ``EstadoGenerator`` usa para F5/F6.
    # ============================================================

    @staticmethod
    def _validar_objetivo_critico(texto: str) -> tuple[bool, str]:
        """v7.1 F2/F5: Crítico para el objetivo del proyecto generado vía W3.

        Valida:
        1. Rechazo explícito del placeholder legacy ``"Proyecto sobre:"``.
        2. Presencia de las 4 secciones esperadas: ``G0.A``, ``G0.B``,
           ``G0.C`` y un procedimiento de recuperación (cualquiera de
           las palabras ``recuperarte``/``recuperación``/``procedimiento``).
        3. Longitud mínima razonable: ``OBJETIVO_MIN_CHARS`` de
           ``config.py`` si existe; si no, 300 chars.

        Devuelve ``(ok, motivo)``.
        """
        if not texto or not texto.strip():
            return False, "objetivo vacío"
        r = texto.strip()
        # 1. Rechazo explícito del placeholder legacy.
        if "Proyecto sobre:" in r:
            return False, "contiene placeholder legacy 'Proyecto sobre:'"
        # 2. Presencia de las 4 secciones.
        marcadores = ["G0.A", "G0.B", "G0.C"]
        faltan = [m for m in marcadores if m not in r]
        if faltan:
            return False, f"faltan secciones: {faltan}"
        # Procedimiento de recuperación.
        tiene_proc = any(p in r.lower() for p in (
            "recuperarte", "recuperación", "recuperacion", "procedimiento",
        ))
        if not tiene_proc:
            return False, "falta procedimiento de recuperación"
        # 3. Longitud mínima (sin hardcoding: de config.py si existe).
        try:
            from contexto_zai.config import OBJETIVO_MIN_CHARS as _MIN
        except ImportError:
            _MIN = 300
        if len(r) < _MIN:
            return False, f"longitud {len(r)} < {_MIN} (muy corto)"
        return True, "objetivo cumple G0.A/G0.B/G0.C/procedimiento"

    @staticmethod
    def _validar_d4_critico(texto: str) -> tuple[bool, str]:
        """v7.1 F2/F6: Crítico para la sección D4 (restricciones) vía W3.

        Valida:
        1. Rechazo explícito del mensaje ``"No se identifican restricciones explícitas"``
           (placeholder del regex histórico).
        2. Al menos una línea que empiece con ``-`` (lista de restricciones)
           o un párrafo descriptivo de >= 80 chars.
        """
        if not texto or not texto.strip():
            return False, "D4 vacío"
        r = texto.strip()
        # 1. Rechazo del placeholder del regex histórico.
        if "No se identifican restricciones explícitas" in r:
            return False, "contiene placeholder 'No se identifican restricciones explícitas'"
        # 2. Lista con guiones o párrafo >= 80 chars.
        tiene_lista = any(line.lstrip().startswith("-") for line in r.splitlines())
        parrafo_largo = any(len(p.strip()) >= 80 for p in r.split("\n\n"))
        if not (tiene_lista or parrafo_largo):
            return False, "sin lista (líneas con '-') ni párrafo >= 80 chars"
        return True, "D4 tiene restricciones reales"

    @staticmethod
    def _validar_a3_critico(texto: str) -> tuple[bool, str]:
        """v7.1 F2/F6: Crítico para la sección A3 (errores abiertos) vía W3.

        Valida:
        1. Rechazo explícito del mensaje ``"No se identifican errores abiertos"``
           (placeholder del regex histórico).
        2. Al menos una línea que empiece con ``-`` (lista de errores)
           o un párrafo descriptivo de >= 80 chars.
        """
        if not texto or not texto.strip():
            return False, "A3 vacío"
        r = texto.strip()
        # 1. Rechazo del placeholder del regex histórico.
        if "No se identifican errores abiertos" in r:
            return False, "contiene placeholder 'No se identifican errores abiertos'"
        # 2. Lista con guiones o párrafo >= 80 chars.
        tiene_lista = any(line.lstrip().startswith("-") for line in r.splitlines())
        parrafo_largo = any(len(p.strip()) >= 80 for p in r.split("\n\n"))
        if not (tiene_lista or parrafo_largo):
            return False, "sin lista (líneas con '-') ni párrafo >= 80 chars"
        return True, "A3 tiene errores reales"

    @staticmethod
    def _validar_a4_critico(texto: str) -> tuple[bool, str]:
        """v7.1 F2/F6: Crítico para la sección A4 (siguiente paso) vía W3.

        Valida:
        1. Rechazo explícito del mensaje ``"El agente respondió al último intercambio"``
           (placeholder del fallback heurístico histórico).
        2. Al menos un párrafo de >= 80 chars describiendo el siguiente paso.
        """
        if not texto or not texto.strip():
            return False, "A4 vacío"
        r = texto.strip()
        # 1. Rechazo del placeholder del fallback heurístico.
        if "El agente respondió al último intercambio" in r:
            return False, "contiene placeholder 'El agente respondió al último intercambio'"
        # 2. Al menos un párrafo >= 80 chars describiendo el siguiente paso.
        parrafo_largo = any(len(p.strip()) >= 80 for p in r.split("\n\n"))
        if not parrafo_largo:
            # También aceptar un único bloque largo si no hay doble newline.
            if len(r) >= 80:
                return True, "A4 tiene párrafo >= 80 chars"
            return False, "sin párrafo >= 80 chars describiendo el siguiente paso"
        return True, "A4 tiene párrafo >= 80 chars"

    @staticmethod
    def ejecutar_subagente_generacion(
        prompt: str,
        contexto: dict,
        tipo_validador: str,
        llm: Optional[PlatformLLM] = None,
        cascada: Optional["CascadaAccesoLLM"] = None,
    ) -> str:
        """v7.1 F2 → v7.2 F2 (item 4 — Bug 3): entrada genérica del W3 para
        tareas de generación.

        Es el método público que el ``EstadoGenerator`` (F5/F6) invoca
        cuando necesita generar texto con LLM y validarlo con el Crítico.
        v7.2 F2: **delega a la cascada** (``CascadaAccesoLLM.procesar_tarea_generacion``)
        en vez de llamar a ``llm.call()`` directo. Si la cascada no completa,
        la tarea pasa a ``pending_task`` con ``tipo="generacion_texto"``.

        Reutiliza la infraestructura existente de la cascada (N1 worker Bun
        → N2 proxy Z.ai → N3 subagentes del agente CZAI) sin tocar
        ``_ciclo_w3`` ni ``PROMPT_FUSIONADO_W1W2W3`` ni ``procesar_tarea``
        (factor 6).

        Flujo:
        1. Selecciona el validador por ``tipo_validador`` (uno de:
           ``"objetivo"``, ``"d4"``, ``"a3"``, ``"a4"``). Si no existe,
           lanza ``ValueError``.
        2. Resuelve la cascada: si ``cascada`` es ``None``, construye una
           ``CascadaAccesoLLM`` con ``workspace_dir`` (de ``contexto``) y
           ``llm`` (default ``ZaiLLM()`` si es ``None``).
        3. Bucle interno (hasta ``MAX_ITER_W3`` intentos):
           a. Invoca ``cascada.procesar_tarea_generacion(prompt, contexto,
              tipo_validador)``. La cascada intenta N1 (no aplica a prompts
              libres) → N2 (proxy Z.ai con ``llm.call(prompt)``) → N3
              (publica ``pending_task`` con ``tipo="generacion_texto"``).
           b. Si la cascada devuelve ``(True, texto)``, el Crítico valida
              con ``_validar_<tipo>_critico``. Si aprueba, devuelve el
              texto validado. Si rechaza, reinterpola el feedback en el
              prompt para el próximo intento.
           c. Si la cascada devuelve ``(False, "")`` (N3 publicó
              ``pending_task``), el W3 sale del bucle y devuelve ``""`` —
              NO se devuelve ``ultima_respuesta`` sin validar (item 7 +
              GH-07).
        4. Si agota ``MAX_ITER_W3`` con el Crítico rechazando, publicar
           una ``pending_task`` final con ``tipo="generacion_texto"`` y
           devolver ``""``.

        Args:
            prompt: Prompt completo ya interpolado (la plantilla
                ``PROMPT_*`` con los marcadores reemplazados por el
                llamador). El W3 NO reinterpola ``contexto`` en el prompt
                — el llamador lo hace antes de invocar este método.
            contexto: Metadatos para logging y trazabilidad (workspace_dir,
                tema, resumenes, etc.). No se interpola en el prompt. Se
                propaga al ``context`` de la ``pending_task`` de N3.
            tipo_validador: Clave del validador a usar (``"objetivo"``,
                ``"d4"``, ``"a3"``, ``"a4"``).
            llm: Implementación ``PlatformLLM`` opcional. Si es ``None``,
                la cascada construye ``ZaiLLM()`` (default Zai).
            cascada: Instancia ``CascadaAccesoLLM`` opcional inyectada
                (v7.2 F2). Si es ``None``, se construye una con
                ``workspace_dir`` de ``contexto`` y ``llm``.

        Returns:
            Texto generado por el LLM (vía cascada) y validado por el
            Crítico. Si la cascada no completa (N3 publicó
            ``pending_task``) o el Crítico agota ``MAX_ITER_W3``,
            devuelve ``""`` — el llamador (``EstadoGenerator``) lo
            interpreta como "sección pendiente de enriquecer" y deja
            la sección vacía (v7.5.2 F1: sin marcadores placeholder).

        Raises:
            ValueError: si ``tipo_validador`` no es uno de los válidos.
        """
        from contexto_zai.config import MAX_ITER_W3 as _MAX_ITER_W3

        # 1. Selector de validador.
        validadores = {
            "objetivo": CicloW3._validar_objetivo_critico,
            "d4": CicloW3._validar_d4_critico,
            "a3": CicloW3._validar_a3_critico,
            "a4": CicloW3._validar_a4_critico,
        }
        if tipo_validador not in validadores:
            raise ValueError(
                f"tipo_validador desconocido: {tipo_validador!r}. "
                f"Válidos: {sorted(validadores)}"
            )
        validar = validadores[tipo_validador]

        # 2. Resolver la cascada. v7.2 F2: delegar a la cascada en vez
        # de llamar a llm.call() directo (Bug 3).
        # Lazy import para evitar dependencia circular.
        from contexto_zai.pipeline_cascada import CascadaAccesoLLM
        if cascada is None:
            workspace_dir = ""
            if isinstance(contexto, dict):
                workspace_dir = contexto.get("workspace_dir", "") or ""
            if not workspace_dir:
                logger.warning(
                    "v7.2 W3gen: contexto sin workspace_dir — no se puede "
                    "construir CascadaAccesoLLM. Devolviendo '' (sección "
                    "pendiente de enriquecer).",
                )
                return ""
            cascada = CascadaAccesoLLM(workspace_dir=workspace_dir, llm=llm)

        # 3. Bucle interno (idéntico en estructura al de _ciclo_w3).
        prompt_actual = prompt
        for intento in range(1, _MAX_ITER_W3 + 1):
            # v7.2 F2 (item 4 — Bug 3): invocar la cascada en vez de
            # llm.call() directo. La cascada hace N1 → N2 → N3.
            ok_cascada, content_text = cascada.procesar_tarea_generacion(
                prompt=prompt_actual,
                contexto=contexto,
                tipo_validador=tipo_validador,
            )
            if not ok_cascada or not content_text:
                # La cascada no completó (N3 publicó pending_task con
                # tipo="generacion_texto"). Salir del bucle — NO se
                # devuelve ultima_respuesta sin validar (item 7 + GH-07).
                logger.warning(
                    "v7.2 W3gen: %s intento %d — cascada no completó (ok=%s, "
                    "content_len=%d). N3 publicó pending_task. Devolviendo ''.",
                    tipo_validador, intento, ok_cascada,
                    len(content_text or ""),
                )
                return ""

            ok, motivo = validar(content_text)
            if ok:
                logger.info(
                    "v7.2 W3gen: %s OK en intento %d (%s)",
                    tipo_validador, intento, motivo[:80],
                )
                return content_text

            # El Crítico rechazó — reinterpolar feedback en el prompt.
            logger.info(
                "v7.2 W3gen: %s intento %d rechazado (%s) — reintentando con feedback",
                tipo_validador, intento, motivo[:80],
            )
            feedback = (
                f"\n\n## FEEDBACK DEL CRÍTICO (intento {intento} falló)\n\n"
                f"La respuesta anterior no cumplió: {motivo}\n"
                f"Genera de nuevo cumpliendo los criterios del prompt.\n"
            )
            if "FEEDBACK DEL CRÍTICO" not in prompt_actual:
                prompt_actual = prompt_actual + feedback
            else:
                # Reemplazar el feedback anterior (igual que _ciclo_w3).
                import re as _re_fb
                cleaned = _re_fb.sub(
                    r"\n\n## FEEDBACK DEL CRÍTICO.*$",
                    "",
                    prompt_actual,
                    flags=_re_fb.DOTALL,
                ).strip()
                prompt_actual = cleaned + feedback

        # 4. Agotado MAX_ITER_W3 con el Crítico rechazando. Publicar
        # pending_task final con tipo="generacion_texto" si no se había
        # publicado ninguna en el bucle (el Crítico rechazó pero la
        # cascada completó cada vez — distinto del caso (3c) donde la
        # cascada no completa).
        logger.warning(
            "v7.2 W3gen: %s agotado tras %d intentos (Crítico rechazando). "
            "Publicando pending_task tipo=generacion_texto. Devolviendo ''.",
            tipo_validador, _MAX_ITER_W3,
        )
        if not cascada.get_pending_tasks():
            cascada.procesar_tarea_generacion(
                prompt=prompt_actual,
                contexto=contexto,
                tipo_validador=tipo_validador,
            )
        return ""

    @staticmethod
    def _descubrir_bloques_incompletos(workspace_dir: Path | str) -> list:
        """v6.17 F1 (criterio 7): función única que detecta bloques incompletos.

        Verifica los 4 artefactos de cada ``bloque_*.md``:

        1. RESUMEN al inicio del ``bloque_*.md``.
        2. ``_responses/{block_id}_nombre.txt``.
        3. ``_responses/{block_id}_decisiones.txt``.
        4. ``_responses/{block_id}_temas.txt``.

        Lee cada ``bloque_*.md`` del workspace y devuelve lista de los
        bloques incompletos (los que faltan al menos 1 artefacto). Para
        cada uno, indica qué artefactos faltan.

        Args:
            workspace_dir: Directorio del workspace.

        Returns:
            Lista de dicts, uno por bloque incompleto:
            - ``block_id``: str (ej. ``bloque_05``).
            - ``filename``: str (ej. ``bloque_05.md``).
            - ``faltantes``: list[str] (subset de
              ``["RESUMEN", "nombre.txt", "decisiones.txt", "temas.txt"]``).
            - ``bloque``: ThematicBlock (con ``temas`` y
              ``external_size_chars`` poblados para compatibilidad con
              la cascada de acceso LLM).
        """
        from contexto_zai.models import ThematicBlock as _TB
        ws = Path(workspace_dir)
        if not ws.exists():
            return []

        responses_dir = ws / "_responses"
        incompletos: list = []

        for p in sorted(ws.glob("bloque_*.md")):
            try:
                content = p.read_text(encoding="utf-8", errors="ignore")
            except Exception as e:
                logger.warning(
                    "v6.17 F1: no se pudo leer bloque %s: %s", p.name, e
                )
                continue
            if len(content) < 100:
                # Bloque vacío o casi vacío: lo saltamos (no se puede
                # enriquecer un bloque sin contenido).
                continue

            block_id = p.stem
            filename = p.name

            # Verificar los 4 artefactos.
            faltantes: list[str] = []
            if not content.startswith("RESUMEN:"):
                faltantes.append("RESUMEN")
            if not (responses_dir / f"{block_id}_nombre.txt").exists():
                faltantes.append("nombre.txt")
            if not (responses_dir / f"{block_id}_decisiones.txt").exists():
                faltantes.append("decisiones.txt")
            if not (responses_dir / f"{block_id}_temas.txt").exists():
                faltantes.append("temas.txt")

            if not faltantes:
                continue  # bloque completo, no se devuelve

            # Extraer temas del header (para compatibilidad con la cascada).
            temas: list[str] = []
            for line in content.split("\n"):
                if line.startswith("# Bloque tematico:") or line.startswith("# Bloque temático:"):
                    temas_str = line.split(":", 1)[1].strip()
                    temas = [t.strip() for t in temas_str.split(",") if t.strip()]
                    break
                elif line.startswith("# Bloque externo"):
                    nombre = line.split(":", 1)[1].strip() if ":" in line else ""
                    temas = [nombre.lower().replace(" ", "_")[:50]] if nombre else []
                    break
            if not temas:
                temas = ["contexto_externo"]

            block = _TB(
                filename=filename,
                temas=temas,
                external_size_chars=len(content),
            )
            incompletos.append({
                "block_id": block_id,
                "filename": filename,
                "faltantes": faltantes,
                "bloque": block,
            })

        logger.info(
            "v6.17 F1: %d bloque(s) incompleto(s) descubiertos (4 artefactos).",
            len(incompletos),
        )
        return incompletos

    @staticmethod
    def _bloque_esta_completo(
        bloque,
        workspace_dir: Path | str,
    ) -> bool:
        """v6.12 F5: Verifica si un bloque esta realmente completo.

        Un bloque esta completo cuando tiene:
        1. RESUMEN: al inicio del archivo bloque_NN.md
        2. _responses/bloque_NN_nombre.txt
        3. _responses/bloque_NN_decisiones.txt
        4. _responses/bloque_NN_temas.txt

        Args:
            bloque: ThematicBlock con filename.
            workspace_dir: Directorio del workspace.

        Returns:
            True si el bloque esta completo, False si falta algo.
        """
        ws = Path(workspace_dir)
        filename = bloque.filename
        block_id = filename.replace(".md", "")

        # 1. Verificar RESUMEN al inicio
        bloque_path = ws / filename
        if not bloque_path.exists():
            return False
        content = bloque_path.read_text(encoding="utf-8", errors="ignore")
        if not content.startswith("RESUMEN:"):
            return False

        # 2. Verificar los 3 archivos de _responses/
        responses_dir = ws / "_responses"
        if not responses_dir.exists():
            return False
        if not (responses_dir / f"{block_id}_nombre.txt").exists():
            return False
        if not (responses_dir / f"{block_id}_decisiones.txt").exists():
            return False
        if not (responses_dir / f"{block_id}_temas.txt").exists():
            return False

        return True

    @staticmethod
    def _ciclo_w3(
        bloque,
        workspace_dir: Path | str,
        llm: Optional[PlatformLLM] = None,
    ) -> tuple[bool, list]:
        """v6.20 F1: El ciclo W3 es el bucle externo que llama a la cascada.

        El W3 usa la cascada para acceder al LLM. No al revés.

        Flujo:
        1. Llama a la cascada (CascadaAccesoLLM.procesar_tarea) que intenta N1→N2→N3.
        2. Si la cascada completa el bloque, el Crítico valida la respuesta.
        3. Si el Crítico falla, elimina el RESUMEN y vuelve a llamar a la cascada.
        4. Hasta 5 iteraciones. Si no completa, devuelve (False, pending_tasks).
        5. Si la cascada cae a N3, recoge las pending tasks de la cascada y las devuelve.

        v7.0 F2: el parámetro ``llm`` se propaga a ``CascadaAccesoLLM`` y
        al Crítico. Si es ``None``, se construye ``ZaiLLM()`` (default Zai)
        dentro de cada uno.

        Returns:
            Tupla (completado, pending_tasks). Si completado=True, pending_tasks=[].
            Si completado=False, pending_tasks contiene las tareas que el agente debe ejecutar.
        """
        from contexto_zai.config import MAX_ITER_W3 as _MAX_ITER_W3
        # Lazy import para evitar dependencia circular (pipeline_cascada
        # importa pipeline_w3 en runtime).
        from contexto_zai.pipeline_cascada import CascadaAccesoLLM

        ws = Path(workspace_dir)
        block_id = bloque.filename.replace(".md", "")

        # Crear una instancia de la cascada para usarla
        # v7.0 F2: se inyecta ``llm`` si llega; si no, la cascada construye
        # ZaiLLM() por defecto internamente.
        cascada = CascadaAccesoLLM(workspace_dir=workspace_dir, llm=llm)

        for intento in range(1, _MAX_ITER_W3 + 1):
            # 1. Llamar a la cascada (intenta N1 → N2 → N3)
            cascada_ok = cascada.procesar_tarea(bloque)

            if not cascada_ok:
                # La cascada no pudo completar el bloque en ningún nivel.
                # Si N3 publicó pending tasks, recogerlas.
                pending_de_cascada = cascada.get_pending_tasks()
                if pending_de_cascada:
                    logger.info("v6.20 W3: %s - cascada falló, %d pending tasks de N3",
                                block_id, len(pending_de_cascada))
                    return False, pending_de_cascada
                # Si N3 no publicó pending tasks, crear una propia
                from contexto_zai.models import SubagentTask
                bloque_path_n3 = ws / bloque.filename
                bloque_content_n3 = ""
                if bloque_path_n3.exists():
                    bloque_content_n3 = bloque_path_n3.read_text(encoding="utf-8", errors="ignore")[:50000]
                prompt_n3 = PROMPT_FUSIONADO_W1W2W3.format(bloque_content=bloque_content_n3)
                task_n3 = SubagentTask(
                    task_id=f"enriquecer_{block_id}",
                    purpose=f"v6.20.w3_cascada_fallo.{bloque.filename}",
                    prompt=prompt_n3,
                    context={"filename": bloque.filename},
                )
                logger.warning("v6.20 W3: %s - cascada falló, pending task creada", block_id)
                return False, [task_n3]

            # 2. La cascada completó el bloque. El Crítico valida la calidad.
            bloque_path = ws / bloque.filename
            if not bloque_path.exists():
                logger.warning("v6.20 W3: %s - cascada OK pero archivo no existe", block_id)
                return False, []

            bloque_content = bloque_path.read_text(encoding="utf-8", errors="ignore")
            if not bloque_content.startswith("RESUMEN:"):
                logger.warning("v6.20 W3: %s - cascada dijo OK pero sin RESUMEN", block_id)
                return False, []

            parts = bloque_content.split("\n\n---\n\n", 1)
            resumen = parts[0][len("RESUMEN:"):].strip()

            w3_ok, w3_motivo = CicloW3._validar_resumen_critico_subagente(
                resumen, bloque_content, block_id, llm=cascada._llm
            )

            if w3_ok:
                logger.info("v6.20 W3: %s OK en intento %d (%s)", block_id, intento, w3_motivo)
                return True, []

            # 3. El Crítico falló — eliminar RESUMEN y archivos auxiliares para reintentar
            logger.info("v6.20 W3: %s intento %d falló Crítico (%s) — reintentando con feedback",
                        block_id, intento, w3_motivo[:80])
            # Restaurar el bloque sin RESUMEN
            if len(parts) > 1:
                bloque_path.write_text(parts[1], encoding="utf-8")
            else:
                bloque_path.write_text("", encoding="utf-8")
            # Eliminar archivos auxiliares
            for aux_file in ws.glob(f"_responses/{block_id}_*.txt"):
                try:
                    aux_file.unlink()
                except Exception:
                    pass
            # v6.20 F4: inyectar feedback del Crítico en el contenido del bloque
            # para que la cascada lo pase al LLM en el siguiente intento.
            # Se añade como nota al inicio del contenido del bloque.
            feedback_note = (
                f"\n\n## FEEDBACK DEL CRÍTICO (intento {intento} falló)\n\n"
                f"El resumen anterior no cumplió: {w3_motivo}\n"
                f"Genera de nuevo cumpliendo: 600-900 caracteres, 4 oraciones, "
                f"sin etiquetas prohibidas, texto natural que refleje fielmente el contenido.\n"
            )
            current_content = bloque_path.read_text(encoding="utf-8", errors="ignore")
            if "FEEDBACK DEL CRÍTICO" not in current_content:
                bloque_path.write_text(current_content + feedback_note, encoding="utf-8")
            else:
                # Reemplazar el feedback anterior
                import re as _re_fb
                cleaned = _re_fb.sub(r"\n\n## FEEDBACK DEL CRÍTICO.*$", "", current_content, flags=_re_fb.DOTALL).strip()
                bloque_path.write_text(cleaned + feedback_note, encoding="utf-8")

        # 4. Agotadas las 5 iteraciones → pending task
        logger.warning("v6.20 W3: %s no completó tras %d intentos → pending task", block_id, _MAX_ITER_W3)
        # Recoger pending tasks de N3 si las hay
        pending_de_cascada_final = cascada.get_pending_tasks()
        if pending_de_cascada_final:
            return False, pending_de_cascada_final
        # Crear una propia si N3 no publicó
        from contexto_zai.models import SubagentTask
        bloque_path_final = ws / bloque.filename
        bloque_content_final = ""
        if bloque_path_final.exists():
            bloque_content_final = bloque_path_final.read_text(encoding="utf-8", errors="ignore")[:50000]
        prompt_final = PROMPT_FUSIONADO_W1W2W3.format(bloque_content=bloque_content_final)
        task_final = SubagentTask(
            task_id=f"enriquecer_{block_id}",
            purpose=f"v6.20.w3_agotado.{bloque.filename}",
            prompt=prompt_final,
            context={"filename": bloque.filename},
        )
        return False, [task_final]

    @staticmethod
    def _llamar_cascada_llm(
        messages: list,
        workspace_dir: Path | str,
        block_id: str = "",
        llm: Optional[PlatformLLM] = None,
    ) -> dict | None:
        """v6.20 F1: Llama a la cascada para acceder al LLM.

        La cascada intenta sus 3 niveles (Worker Bun → Proxy Z.ai → subagentes)
        y devuelve la respuesta del LLM o None si todos fallaron.

        Esta función NO valida calidad — eso lo hace el W3 que la llama.

        v7.0 F2: el modelo ``"glm-4-plus"`` hardcoded se reemplaza por
        ``llm.get_default_model_heavy()``. La llamada HTTP se delega en
        ``llm.call()``. ``llm`` se inyecta por parámetro; si es ``None``,
        se construye ``ZaiLLM()`` (default Zai).
        """
        import json as _json_llm
        import urllib.error as _ue_llm
        # Lazy import para evitar dependencia circular.
        from contexto_zai.pipeline_cascada import CascadaAccesoLLM

        # v7.0 F2: resolver el LLM a usar. Default ZaiLLM() si no se inyecta.
        if llm is None:
            try:
                from contexto_zai.platforms.zai.zai_llm import ZaiLLM
                llm = ZaiLLM()
            except Exception as e:
                logger.warning("v6.20 Cascada: %s no se pudo construir ZaiLLM default: %s", block_id, e)
                return None

        # v7.0 F2: PROXY_LLM_TIMEOUT reemplaza PROXY_ZAI_TIMEOUT (alias
        # deprecated en config.py que apunta al mismo valor 10). El timeout
        # efectivo es PROXY_LLM_TIMEOUT * 6 (60s) para preservar v6.20.
        try:
            from contexto_zai.config import PROXY_LLM_TIMEOUT
        except ImportError:
            try:
                from contexto_zai.config import PROXY_ZAI_TIMEOUT as PROXY_LLM_TIMEOUT
            except ImportError:
                logger.warning("v6.20 Cascada: %s no se pudo importar config del proxy", block_id)
                return None

        # Nivel 2: Proxy Z.ai directo (el más confiable para llamadas puntuales)
        # v7.0 F2: llamada al LLM vía PlatformLLM.call() en vez de urllib
        # directo. El modelo ``"glm-4-plus"`` hardcoded se reemplaza por
        # ``llm.get_default_model_heavy()``.
        try:
            proxy_resp = llm.call(
                messages=messages,
                model=llm.get_default_model_heavy(),
                max_tokens=3000,
                temperature=0.3,
                timeout=PROXY_LLM_TIMEOUT * 6,
            )
            content_text = proxy_resp.get("choices", [{}])[0].get("message", {}).get("content", "")

            # Limpiar fences
            content_text = content_text.strip()
            if content_text.startswith("```json"):
                content_text = content_text[7:]
            if content_text.startswith("```"):
                content_text = content_text[3:]
            if content_text.endswith("```"):
                content_text = content_text[:-3]

            result = _json_llm.loads(content_text.strip())
            logger.info("v6.20 Cascada: %s respuesta OK vía proxy Z.ai", block_id)
            return result
        except _ue_llm.HTTPError as e:
            if e.code == 429:
                CascadaAccesoLLM._ultimo_error_proxy_429 = True
            logger.warning("v6.20 Cascada: %s HTTP %d", block_id, e.code)
            return None
        except Exception as e:
            logger.warning("v6.20 Cascada: %s error %s", block_id, e)
            return None

    @staticmethod
    def _enriquecer_bloques_con_fallback(
        blocks: list,
        workspace_dir: Path | str,
        chat_label: str = "",
    ) -> list:
        """v6.15 F7 (criterios 29-32): Arnés thin que delega a ``CascadaAccesoLLM``.

        Reemplaza la lógica procedural de v6.13 F4 (que procesaba todos los
        bloques en bloque: Nivel 1 para todos → Nivel 2 para los restantes
        → Nivel 3 para los que quedaran) por una invocación de
        ``CascadaAccesoLLM.procesar_tarea()`` por cada bloque individual.

        Una instancia de ``CascadaAccesoLLM`` se crea una vez y se reutiliza
        por bloque (criterio 30). Las ``pending_tasks`` que publique la
        cascada (en Nivel 3) se devuelven al llamador para que las propague
        al ``OrchestratorResult.pending_tasks`` (procesadas por el agente CZAI
        vía Task tool y reintegradas vía ``CicloW3.collect_responses()``).

        Sigue siendo un arnés que NUNCA se detiene: si un bloque no se
        completa en la cascada, su pending_task se publica y el control
        vuelve al llamador (P14 sigue con el siguiente bloque; P17 itera
        después). Al final, sincroniza ``_processed_blocks.json`` con el
        estado físico real.

        Args:
            blocks: Lista de ThematicBlock (típicamente todos los del workspace).
            workspace_dir: Directorio del workspace.
            chat_label: Etiqueta del chat (no se usa directamente — la
                cascada publica pending_tasks con ``chat_label='cascada_n3'``).

        Returns:
            Lista de SubagentTask pendientes (publicadas por Nivel 3 de la
            cascada para los bloques que Ni N1 ni N2 pudieron completar).
        """
        # Lazy imports para evitar dependencia circular.
        from contexto_zai.pipeline_cascada import (
            _proxy_zai_disponible,
            _persistir_pending_task_en_disco,
        )

        # 1. Bloques sin RESUMEN (filtro rápido para no invocar la cascada
        # sobre bloques ya completos; la cascada también filtra por idempotencia).
        bloques_sin_resumen = [
            b for b in blocks
            if not b.tiene_resumen(workspace_dir=workspace_dir)
        ]

        # v6.16 F2 (criterio 36): leer ``_cascada_checkpoint.json`` si existe
        # y saltar los bloques ya completos (reanudación tras caída).
        checkpoint_path = Path(workspace_dir, "_cascada_checkpoint.json")
        if checkpoint_path.exists() and bloques_sin_resumen:
            try:
                import json as _json_chk
                checkpoint = _json_chk.loads(
                    checkpoint_path.read_text(encoding="utf-8")
                )
                completados = set(checkpoint.get("completados", []))
                antes = len(bloques_sin_resumen)
                bloques_sin_resumen = [
                    b for b in bloques_sin_resumen
                    if b.filename not in completados
                ]
                saltados = antes - len(bloques_sin_resumen)
                if saltados:
                    logger.info(
                        "v6.16 F2: checkpoint leído — %d bloque(s) saltado(s) "
                        "por ya completo(s) (criterio 36).",
                        saltados,
                    )
            except Exception as e:
                logger.warning(
                    "v6.16 F2: leer checkpoint falló (se ignora): %s", e
                )

        if not bloques_sin_resumen:
            logger.info(
                "v6.15 F7: Todos los bloques ya tienen RESUMEN. Nada que hacer."
            )
            AuditorWorkspace.sincronizar_registro(workspace_dir)
            return []

        logger.info(
            "v6.15 F7: %d bloque(s) sin RESUMEN. W3 + cascada por bloque.",
            len(bloques_sin_resumen),
        )

        # v6.20 F1: el W3 es el bucle externo que llama a la cascada.
        # _ciclo_w3 llama a CascadaAccesoLLM.procesar_tarea y valida con el Crítico.
        pending_tasks: list = []

        # v7.2 F2 (item 4 — Bug 4): el atajo v6.20 que saltaba la cascada
        # cuando ``_proxy_zai_disponible()`` era False está ELIMINADO.
        # Siempre llamar ``CicloW3._ciclo_w3(bloque, workspace_dir)`` para
        # cada bloque sin RESUMEN. ``_ciclo_w3`` invoca la cascada
        # N1→N2→N3 que intenta el worker Bun, el proxy Z.ai y, si ambos
        # caen, publica pending_task con ``purpose`` normal (no
        # ``v6.20.proxy_caido.<bloque>``). Si N3 no completa, sus
        # pending_tasks ya vienen con el ``purpose`` correcto.
        # Invariante (b) de la spec v7.2: el atajo v6.20 está eliminado.
        for bloque in bloques_sin_resumen:
            completado, w3_pending = CicloW3._ciclo_w3(bloque, workspace_dir)
            if not completado:
                # El W3 no pudo completar — las pending tasks vienen del W3
                pending_tasks.extend(w3_pending)
                for task_w3 in w3_pending:
                    _persistir_pending_task_en_disco(
                        workspace_dir=workspace_dir, task=task_w3
                    )
                logger.info(
                    "v7.2 W3: bloque %s no completado → %d pending task(s). Continuando.",
                    getattr(bloque, "filename", str(bloque)),
                    len(w3_pending),
                )

        # 3. v7.2: las pending_tasks ya se acumularon en el bucle W3 arriba.

        # 4. Sincronizar _processed_blocks.json con el estado físico real.
        AuditorWorkspace.sincronizar_registro(workspace_dir)

        return pending_tasks

    @staticmethod
    def _enriquecer_bloques_post_run(
        result: "OrchestratorResult",
        workspace_dir: Path | str,
        chat_label: str = "",
        is_chat_chronological: bool = True,
    ) -> "OrchestratorResult":
        """v6.2: Post-procesa un OrchestratorResult para añadir fallback de bloques.

        Llamada por ``pipeline.run()`` después de ``orch.activate()``. Examina los
        bloques físicos del workspace, identifica los que no tienen RESUMEN:, y
        orquesta el enriquecimiento (proxy Z.ai → worker, si no → fallback al agente).

        Las pending_tasks que devuelve el Orchestrator original se conservan; las
        nuevas (fallback de bloques) se añaden a la lista.

        v6.10 F2: SIN try/except silencioso. Si el enriquecimiento falla, el error
        se propaga y se registra claramente. Las pending_tasks se capturan del
        valor de retorno directamente (v6.8.1 re-aplicado).

        v6.11 F6: ``is_chat_chronological`` se acepta por simetría con
        ``CicloW3.collect_responses()``. Hoy en día ``_enriquecer_bloques_post_run`` solo
        se invoca desde ``pipeline.run()`` (chat-cronológico), pero el parámetro
        permite llamarlo en el futuro desde ``ampliar_contexto()`` para enriquecer
        bloques externos sin disparar la consolidación de los 4 archivos.

        Args:
            result: OrchestratorResult devuelto por orch.activate().
            workspace_dir: Directorio del workspace.
            chat_label: Etiqueta del chat (opcional).
            is_chat_chronological: v6.11 F6 — ``True`` (default) si la operación
                viene de ``pipeline.run()`` (chat cronológico). ``False`` si viene
                de ``ampliar_contexto()`` (fuente externa, no cronológica).

        Returns:
            El mismo OrchestratorResult con pending_tasks actualizadas.
        """
        # v6.10 F2: sin try/except silencioso. Si el workspace no existe o no hay
        # bloques, simplemente devolvemos result sin cambios (no es error).
        workspace_path = Path(workspace_dir)
        if not workspace_path.exists():
            return result
        from contexto_zai.models import ThematicBlock
        blocks = []
        for p in sorted(workspace_path.glob("bloque_*.md")):
            block = ThematicBlock(filename=p.name)
            blocks.append(block)
        if not blocks:
            return result

        # Orquestar enriquecimiento (v6.10 F3: el arnés detecta caída del Worker
        # Bun en menos de 5s y devuelve las pending_tasks inmediatamente).
        fallback_tasks = CicloW3._enriquecer_bloques_con_fallback(
            blocks=blocks,
            workspace_dir=workspace_dir,
            chat_label=chat_label,
        )

        # Añadir a pending_tasks existentes (v6.8.1 re-aplicado: capturar del retorno).
        if fallback_tasks:
            if result.pending_tasks is None:
                result.pending_tasks = []
            result.pending_tasks.extend(fallback_tasks)
            logger.info("v6.10: %d tarea(s) de fallback añadidas a pending_tasks.",
                        len(fallback_tasks))

        return result

    @staticmethod
    def _auditar_y_completar(
        workspace_dir: Path | str,
    ) -> dict:
        """v6.17 F7 (criterio 6) → v6.18 F3 (criterio 3): si contexto_recuperacion existe, solo auditar + completar.

        v6.18 F3 (criterio 3): si ``contexto_recuperacion/`` no existe,
        esta función NO se llama. P2 (auditoría inicial) carece de
        sentido sobre un workspace vacío. El proceso va directo a
        procesar la fuente (``ampliar_contexto()`` o ``RecoveryCycle``).

        Si ``contexto_recuperacion/`` existe (con bloques físicos), el
        daemon/process NO re-extrae ni re-construye. Audita qué está
        completo, qué está incompleto, y completa lo faltante:

        1. Audita con ``CicloW3._descubrir_bloques_incompletos()`` (F1).
        2. Completa solo los incompletos (sin re-extraer, sin
           re-construir, sin borrar caché, sin quitar RESUMENES).
        3. Auditoría final + P17 + P18 + P19.

        Si ``contexto_recuperacion/`` no existe, el llamador debe
        ejecutar ``RecoveryCycle`` completo o ``ampliar_contexto()``
        (que internamente invoca RecoveryCycle si estructura=cronologico).

        Args:
            workspace_dir: Directorio del workspace (donde viven los
                ``bloque_*.md`` y ``_responses/``).

        Returns:
            Dict con:
            - ``audited``: True si se ejecutó la auditoría.
            - ``incompletos_iniciales``: Número de bloques incompletos al inicio.
            - ``pending_tasks``: Número de pending_tasks tras completar.
            - ``contexto_existia``: True si el workspace tenía bloques.
        """
        # Lazy imports para evitar dependencia circular.
        from contexto_zai.pipeline_cascada import CascadaAccesoLLM
        from contexto_zai.pipeline_d7 import CicloD7
        from contexto_zai.pipeline_archivos import SubprocesoArchivos

        ws = Path(workspace_dir)
        contexto_existia = ws.exists() and any(ws.glob("bloque_*.md"))
        if not contexto_existia:
            logger.info(
                "v6.17 F7: contexto_recuperacion no existe — no se audita "
                "(el llamador debe ejecutar RecoveryCycle completo)."
            )
            return {
                "audited": False,
                "incompletos_iniciales": 0,
                "pending_tasks": 0,
                "contexto_existia": False,
            }

        # 1. Auditar bloques incompletos con F1.
        incompletos = CicloW3._descubrir_bloques_incompletos(ws)
        logger.info(
            "v6.17 F7: contexto_recuperacion existe — %d bloque(s) incompleto(s) "
            "de %d total. Completando solo los incompletos (sin re-extraer, "
            "sin re-construir, sin borrar caché, sin quitar RESUMENES).",
            len(incompletos), len(list(ws.glob("bloque_*.md"))),
        )

        # 2. Procesar solo los incompletos con la cascada.
        cascada = CascadaAccesoLLM(workspace_dir=ws)
        for inc in incompletos:
            cascada.procesar_tarea(inc["bloque"])
        pending_tasks_count = len(cascada.get_pending_tasks())

        # 3. Auditoría final + P17 + P18 + P19.
        # P16 — auditoría final post-enriquecimiento.
        try:
            audit_final = AuditorWorkspace.auditar_completitud(ws)
            logger.info(
                "v6.17 F7: Auditoría final: %d completos, %d incompletos, "
                "metadata_valida=%s",
                len(audit_final["completos"]), len(audit_final["incompletos"]),
                audit_final["metadata_valida"],
            )
        except Exception as e:
            logger.warning("v6.17 F7: auditar_completitud falló: %s", e)

        # P17 — bucle D7 encapsulado (F12) para reintentar con feedback.
        try:
            from contexto_zai.models import OrchestratorResult
            dummy_result = OrchestratorResult(success=True)
            dummy_result.pending_tasks = cascada.get_pending_tasks()
            CicloD7._bucle_d7_completitud(
                result=dummy_result,
                workspace_dir=ws,
            )
        except Exception as e:
            logger.warning("v6.17 F7: bucle D7 (P17) falló: %s", e)

        # P18 — consolidar decisiones del LLM en 02_decisiones_clave.md.
        try:
            SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=ws)
        except Exception as e:
            logger.warning("v6.17 F7: _consolidar_decisiones_llm (P18) falló: %s", e)

        # P19 — regenerar 01_indice_recuperacion.md tras enriquecimiento.
        try:
            SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=ws)
        except Exception as e:
            logger.warning("v6.17 F7: _regenerar_indice (P19) falló: %s", e)

        return {
            "audited": True,
            "incompletos_iniciales": len(incompletos),
            "pending_tasks": pending_tasks_count,
            "contexto_existia": True,
        }

    @staticmethod
    def collect_responses(
        workspace_dir: Path | str = WORKSPACE_OUTPUT_DIR,
        is_chat_chronological: bool = True,
    ) -> dict:
        """v4.2 → v6.17 F4 (criterio 3): Recoge respuestas y las integra al workspace.

        v6.17 F4 (criterio 3): ``CicloW3.collect_responses()`` SOLO integra
        respuestas. Lee ``_responses/``, las aplica al workspace según
        el ``purpose`` de cada tarea, y devuelve resultado.

        NO verifica bloques incompletos. NO dispara la cascada W1+W2+W3
        (P14). Esa verificación y disparo la hace el proceso
        (daemon/pipeline) tras llamar ``CicloW3.collect_responses()`` —
        típicamente ``ContextoPipeline.run()`` invoca el enriquecimiento
        (que dispara la cascada) y luego el bucle D7
        (P17, separado de la cascada según F3).

        v6.17 F10 (criterio 10): si la operación NO es cronológica
        (``is_chat_chronological=False``, viene de ampliar_contexto),
        lee ``_estructura_externa`` del ``_metadata.json`` para decidir
        si el bloque externo tiene estructura cronológica. Los bloques
        externos con estructura cronológica SÍ generan los 4 archivos
        de recuperación (consolidan decisiones y regeneran índice).

        La consolidación de decisiones y la regeneración del índice
        (``_consolidar_decisiones_llm`` y
        ``_regenerar_indice_tras_enriquecimiento``) no son parte de la
        cascada — son pasos de post-integración que se mantienen aquí
        para preservar el comportamiento del chat cronológico.

        El agente nunca ve el contenido crudo de las respuestas — solo
        llama a esta función y recibe el resultado estructurado.

        Args:
            workspace_dir: Directorio del workspace donde viven
                _pending_tasks.json y _responses/.
            is_chat_chronological: ``True`` (default) si la operación
                viene de ``pipeline.run()`` (chat cronológico).
                ``False`` si viene de ``ampliar_contexto()`` (fuente
                externa, no cronológica).

        Returns:
            Dict con el resultado estructurado devuelto por
            ``Orquestador.aplicar_respuestas()``.
        """
        from contexto_zai.coordinador import Orquestador, IntegradorRespuestas
        # Lazy import para evitar dependencia circular.
        from contexto_zai.pipeline_archivos import SubprocesoArchivos

        orch = Orquestador(workspace_dir=workspace_dir)
        integrador = IntegradorRespuestas(workspace_dir=workspace_dir)

        # v6.11 F6: reenviar is_chat_chronological para que el integrador
        # salte los handlers que regeneran 00_estado_actual.md cuando la
        # operación no es cronológica (viene de ampliar_contexto).
        resultado = orch.aplicar_respuestas(
            integrador=integrador,
            is_chat_chronological=is_chat_chronological,
        )

        # v6.17 F4 (criterio 3): CicloW3.collect_responses() SOLO integra.
        # NO verifica bloques incompletos. NO dispara la cascada de
        # acceso LLM (P14). Esa lógica la asume el proceso
        # (daemon/pipeline) tras llamar CicloW3.collect_responses().
        # La consolidación de decisiones y regeneración del índice se
        # mantienen aquí (no son parte de la cascada).
        #
        # v6.17 F10 (criterio 10): si la operación no es cronológica
        # (ampliar_contexto), leer _estructura_externa del metadata.json.
        # Los bloques externos con estructura cronológica SÍ generan los
        # 4 archivos de recuperación — consolidan decisiones y
        # regeneran índice igual que el chat cronológico.
        should_consolidate = is_chat_chronological
        if not should_consolidate:
            # Verificar si hay un bloque externo con estructura cronológica.
            import json as _json_f10
            metadata_path = Path(workspace_dir) / "_metadata.json"
            if metadata_path.exists():
                try:
                    meta = _json_f10.loads(metadata_path.read_text(encoding="utf-8"))
                    estructura_externa = meta.get("_estructura_externa", "")
                    if estructura_externa == "cronologico":
                        should_consolidate = True
                        logger.info(
                            "v6.17 F10: ampliar_contexto con estructura=cronologico — "
                            "consolidando decisiones y regenerando índice (4 archivos)."
                        )
                except Exception as e:
                    logger.warning(
                        "v6.17 F10: leer _estructura_externa del metadata falló: %s", e
                    )

        if should_consolidate:
            SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=workspace_dir)
            SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=workspace_dir)
        else:
            logger.info(
                "v6.17 F4: collect_responses no cronológico — solo integración. "
                "Consolidación de decisiones y regeneración del índice omitidas. "
                "La verificación de bloques incompletos y el disparo de la cascada "
                "los hace el proceso (daemon/pipeline) tras esta llamada."
            )

        return resultado

    # ============================================================
    # v7.5 F3 — D1 (Crítico=subagente) + D7 (W3 resuelve pending) + D9 (bundle)
    # ------------------------------------------------------------
    # Cuatro métodos nuevos que implementan la F3 del plan v7.5:
    # - ``_lanzar_subagente_critico`` (D1): lanza un subagente Crítico
    #   **independiente** del actuador. Devuelve (aprueba, feedback,
    #   motivo_fallo). Reemplaza la validación inline que aceptaba
    #   automáticamente cuando el LLM no estaba disponible.
    # - ``_crear_pending_task`` (D9): persiste en ``_pending_tasks.json``
    #   un bundle completo (task_id, tipo, motivacion, contexto,
    #   motivo_fallo, datos_entrada, intentos).
    # - ``_resolver_pending_task`` (D7): re-intenta la tarea vía cascada.
    # - ``_lanzar_w3_paralelo`` (D3): ejecuta varias tareas W3 en paralelo
    #   con ThreadPoolExecutor.
    #
    # Estos métodos NO tocan ``_ciclo_w3``, ``PROMPT_FUSIONADO_W1W2W3``,
    # ``procesar_tarea`` ni los grafos de cascada (factor 6).
    # ============================================================

    @staticmethod
    def _lanzar_subagente_critico(
        prompt_actuador: str,
        respuesta_actuador: str,
        *,
        contexto_extra: str = "",
        llm: Optional[PlatformLLM] = None,
    ) -> tuple[bool, str, str]:
        """v7.5 F3 (D1): lanza un subagente Crítico **independiente**.

        D1 del plan v7.5: el Crítico es un subagente separado del
        actuador (no inline en el mismo LLM). Recibe el ``prompt`` que
        se le dio al actuador y la ``respuesta`` que devolvió, y decide
        si la respuesta cumple el Gauntlet de la tarea.

        Si el Crítico no puede arrancar (LLM no disponible, subagente
        cae), devuelve ``(False, "", "Crítico no disponible")`` — NUNCA
        acepta automáticamente (v7.2 F2 ítem 7 / GH-07). El llamador
        (``_ciclo_w3`` o ``ejecutar_subagente_generacion``) trata el
        rechazo como feedback y, si agota ``MAX_ITER_W3``, crea una
        ``pending_task`` vía ``_crear_pending_task``.

        Args:
            prompt_actuador: Prompt completo que se le dio al actuador.
            respuesta_actuador: Respuesta que devolvió el actuador.
            contexto_extra: Contexto adicional para el Crítico (ej:
                contenido del bloque, sección esperada, criterios
                específicos). Se concatena al prompt del Crítico.
            llm: Implementación ``PlatformLLM`` opcional. Si es
                ``None``, se construye ``ZaiLLM()`` (default Zai).

        Returns:
            Tupla ``(aprueba, feedback, motivo_fallo)``:
            - ``aprueba``: True si el Crítico aprueba la respuesta.
            - ``feedback``: Texto con el feedback del Crítico para
              reintentar (vacío si ``aprueba=True``).
            - ``motivo_fallo``: Descripción corta del motivo de rechazo
              (vacío si ``aprueba=True``).
        """
        # v7.5 F3 (D1): el Crítico es un subagente independiente. Se
        # implementa como un prompt Crítico separado vía LLM (no es el
        # mismo subagente que actuó).
        try:
            if llm is None:
                from contexto_zai.platforms.zai.zai_llm import ZaiLLM
                llm = ZaiLLM()
        except Exception as e:
            logger.warning(
                "v7.5 F3 Crítico: no se pudo construir LLM (%s) — "
                "rechazando (NO se acepta automáticamente, GH-07).", e,
            )
            return (
                False,
                "",
                f"Crítico: LLM no disponible ({e}) — la tarea pasa a pending_task",
            )

        # Resolver timeout del proxy (mismo patrón que _validar_resumen_critico_subagente).
        try:
            from contexto_zai.config import PROXY_LLM_TIMEOUT as _PROXY_T
        except ImportError:
            try:
                from contexto_zai.config import PROXY_ZAI_TIMEOUT as _PROXY_T
            except ImportError:
                logger.warning(
                    "v7.5 F3 Crítico: no se pudo importar config del proxy — "
                    "rechazando (NO se acepta automáticamente)."
                )
                return (
                    False,
                    "",
                    "Crítico: config no disponible — la tarea pasa a pending_task",
                )

        prompt_critico = f"""Eres un Crítico independiente. Tu única tarea es decidir si la respuesta del actuador cumple el Gauntlet de la tarea.

## Prompt que se le dio al actuador

{prompt_actuador}

## Contexto adicional

{contexto_extra or "(sin contexto adicional)"}

## Respuesta del actuador

{respuesta_actuador}

## Criterios (en orden de importancia)

1. **Fidelidad**: ¿la respuesta cumple lo que pedía el prompt?
2. **No omite información crítica**: ¿hay puntos clave que faltan?
3. **No inventa información**: ¿la respuesta dice algo no derivable del prompt o contexto?
4. **Formato**: ¿respeta el formato exigido por el prompt?

## Respuesta

Responde SOLO con JSON:
{{"aprueba": true/false, "feedback": "explicación corta con qué corregir si rechaza", "motivo_fallo": "motivo corto (vacío si aprueba)"}}

NO aceptes automáticamente. Si tienes dudas, rechaza con feedback claro.
"""
        try:
            proxy_resp = llm.call(
                messages=[{"role": "user", "content": prompt_critico}],
                model=llm.get_default_model_light(),
                max_tokens=500,
                temperature=0.1,
                timeout=_PROXY_T * 3,
            )
            content_text = (
                proxy_resp.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            if content_text.startswith("```json"):
                content_text = content_text[7:]
            if content_text.startswith("```"):
                content_text = content_text[3:]
            if content_text.endswith("```"):
                content_text = content_text[:-3]
            import json as _json_crit
            result = _json_crit.loads(content_text.strip())
            aprueba = bool(result.get("aprueba", False))
            feedback = str(result.get("feedback", "") or "")
            motivo_fallo = str(result.get("motivo_fallo", "") or "")
            if aprueba:
                logger.info("v7.5 F3 Crítico: aprueba (feedback=%d chars)", len(feedback))
                return True, "", ""
            logger.info(
                "v7.5 F3 Crítico: rechaza (motivo=%s, feedback=%d chars)",
                motivo_fallo[:80], len(feedback),
            )
            return False, feedback, motivo_fallo
        except Exception as e:
            logger.warning(
                "v7.5 F3 Crítico: error LLM (%s) — rechazando (NO se acepta "
                "automáticamente, la tarea pasa a pending_task).", e,
            )
            return (
                False,
                "",
                f"Crítico: llamada LLM falló ({e}) — la tarea pasa a pending_task",
            )

    @staticmethod
    def _crear_pending_task(bundle: dict) -> None:
        """v7.9 F1.b (C-11): delegada en el módulo único ``pending_tasks.py``.

        La creación de pT vive SOLO en ``PendingTasksStore`` (alta
        validada — pT incompleta al nacer NO se persiste —, normalización
        a v2.0 del bundle D9 vía ``alta_compat``, escritura atómica tmp +
        ``os.replace``, lock ligero, idempotencia por ``task_id`` —
        garantías H4 del spec v7.9 §4.4). Este wrapper de compatibilidad
        conserva la firma v7.5 F3 (D9) para los llamadores existentes.
        Absorción declarada por el plan v7.9 F1.b (zona quirúrgica
        ``pipeline_w3.py:1546``); modelo de delegación:
        ``pipeline_cascada.py:_persistir_pending_task_en_disco`` (F1.a).
        """
        from contexto_zai.pending_tasks import PendingTasksStore

        workspace_dir = (
            bundle.get("workspace_dir")
            or (bundle.get("contexto") or {}).get("workspace_dir")
            or (bundle.get("context") or {}).get("workspace_dir")
            or WORKSPACE_OUTPUT_DIR
        )
        PendingTasksStore(workspace_dir).alta_compat(bundle)

    @staticmethod
    def _resolver_pending_task(pending_task: dict) -> bool:
        """v7.5 F3 (D7): re-intenta una pending_task vía cascada.

        D7 del plan v7.5: el W3 resuelve las pending_tasks (no las
        deja al agente si la cascada puede resolverlas). Este método
        toma una pending_task (con bundle D9), reconstruye la tarea
        original y la reintenta vía ``CascadaAccesoLLM.procesar_tarea``
        (para enriquecimiento de bloques) o
        ``CascadaAccesoLLM.procesar_tarea_generacion`` (para
        generación de texto).

        Si la cascada completa la tarea (Crítico aprueba), devuelve
        ``True``. Si la cascada sigue sin completar, devuelve ``False``
        y el llamador decide si re-encolar la pending_task o abortar.

        Args:
            pending_task: Dict con bundle D9 (task_id, tipo,
                datos_entrada, contexto, etc.).

        Returns:
            True si la tarea se resolvió (cascada completó + Crítico
            aprueba). False si sigue pendiente.
        """
        # Lazy import para evitar dependencia circular.
        from contexto_zai.pipeline_cascada import CascadaAccesoLLM
        from contexto_zai.models import ThematicBlock

        # Resolver workspace_dir desde el bundle.
        workspace_dir = (
            pending_task.get("workspace_dir")
            or (pending_task.get("contexto") or {}).get("workspace_dir")
            or (pending_task.get("context") or {}).get("workspace_dir")
        )
        if not workspace_dir:
            from contexto_zai.config import WORKSPACE_OUTPUT_DIR
            workspace_dir = WORKSPACE_OUTPUT_DIR

        tipo = pending_task.get("tipo", "enriquecer_bloque")
        datos_entrada = pending_task.get("datos_entrada", {}) or {}
        task_id = pending_task.get("task_id", "")

        try:
            cascada = CascadaAccesoLLM(workspace_dir=workspace_dir)
        except Exception as e:
            logger.warning(
                "v7.5 F3 D7: %s no se pudo construir cascada (%s) — sigue pendiente.",
                task_id, e,
            )
            return False

        if tipo == "generacion_texto":
            prompt = datos_entrada.get("prompt", "") or pending_task.get("prompt", "")
            contexto = pending_task.get("contexto", {}) or pending_task.get("context", {}) or {}
            tipo_validador = (
                datos_entrada.get("tipo_validador")
                or (pending_task.get("contexto") or {}).get("tipo_validador")
                or "objetivo"
            )
            try:
                ok_cascada, content_text = cascada.procesar_tarea_generacion(
                    prompt=prompt,
                    contexto=contexto,
                    tipo_validador=tipo_validador,
                )
            except Exception as e:
                logger.warning(
                    "v7.5 F3 D7: %s cascada.procesar_tarea_generacion falló (%s).",
                    task_id, e,
                )
                return False
            if ok_cascada and content_text:
                logger.info(
                    "v7.5 F3 D7: %s resuelta vía cascada generacion (%d chars).",
                    task_id, len(content_text),
                )
                return True
            logger.info(
                "v7.5 F3 D7: %s sigue pendiente (cascada generacion no completó).",
                task_id,
            )
            return False

        # Tipo default: enriquecer_bloque. Reconstruir el ThematicBlock.
        filename = datos_entrada.get("filename") or (pending_task.get("contexto") or {}).get("filename")
        if not filename:
            logger.warning(
                "v7.5 F3 D7: %s sin filename en datos_entrada — no se puede "
                "reconstruir el bloque. Sigue pendiente.", task_id,
            )
            return False
        try:
            bloque = ThematicBlock(filename=filename)
        except Exception as e:
            logger.warning(
                "v7.5 F3 D7: %s no se pudo reconstruir ThematicBlock (%s).",
                task_id, e,
            )
            return False
        try:
            completado = cascada.procesar_tarea(bloque)
        except Exception as e:
            logger.warning(
                "v7.5 F3 D7: %s cascada.procesar_tarea falló (%s).",
                task_id, e,
            )
            return False
        if completado:
            logger.info(
                "v7.5 F3 D7: %s resuelta vía cascada enriquecer_bloque.", task_id,
            )
            return True
        logger.info(
            "v7.5 F3 D7: %s sigue pendiente (cascada no completó).", task_id,
        )
        return False

    @staticmethod
    def _lanzar_w3_paralelo(tareas: list) -> list:
        """v7.5 F3 (D3): ejecuta varias tareas W3 en paralelo.

        D3 del plan v7.5: paralelización del W3 para acelerar el
        enriquecimiento de múltiples bloques / pending_tasks.

        Cada tarea es un callable (``() -> tuple[bool, any]``) que
        ejecuta el W3 sobre un bloque o pending_task individual. El
        método reparte las tareas entre ``max_workers`` hilos (default
        3, configurable vía ``config.W3_PARALLEL_WORKERS`` si existe).

        Args:
            tareas: Lista de callables. Cada callable devuelve
                ``(completado, payload)``. El payload puede ser una
                lista de pending_tasks (caso W3 bloque) o un string
                (caso W3 generación).

        Returns:
            Lista de resultados en el MISMO orden que ``tareas``. Cada
            elemento es el valor devuelto por el callable
            correspondiente. Si una tarea lanza excepción, su entrada
            es ``(False, [])`` para preservar el orden.
        """
        if not tareas:
            return []

        # Resolver max_workers (sin hardcoding: de config si existe).
        try:
            from contexto_zai.config import W3_PARALLEL_WORKERS as _MW
        except ImportError:
            _MW = 3
        max_workers = max(1, min(_MW, len(tareas)))

        resultados: list = [None] * len(tareas)  # type: ignore

        def _ejecutar_una(idx: int, fn):
            try:
                return idx, fn()
            except Exception as e:
                logger.warning(
                    "v7.5 F3 W3 paralelo: tarea %d falló (%s) — devolviendo (False, []).",
                    idx, e,
                )
                return idx, (False, [])

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(_ejecutar_una, i, fn): i
                for i, fn in enumerate(tareas)
            }
            for future in as_completed(futures):
                idx, result = future.result()
                resultados[idx] = result

        logger.info(
            "v7.5 F3 W3 paralelo: %d tarea(s) ejecutadas (max_workers=%d).",
            len(tareas), max_workers,
        )
        return resultados


# ============================================================
# v7.1 F2: prompts para ejecutar_subagente_generacion
# ------------------------------------------------------------
# Cuatro constantes de módulo (NO strings inline) que usa el
# ``EstadoGenerator`` (F5/F6) para invocar al W3 con tareas de
# generación genérica. El llamador interpola los marcadores
# (``{resumenes}``, ``{tema}``, ``{intercambios}``) antes de
# pasar el prompt a ``CicloW3.ejecutar_subagente_generacion``.
# ============================================================

PROMPT_OBJETIVO_DESDE_RESUMENES = """Eres un subagente del proceso contexto_zai. Tu tarea es redactar el archivo ``03_objetivo_proyecto.md`` del workspace a partir de los RESUMENES de los bloques temáticos existentes.

## Estructura obligatoria (4 secciones)

El archivo debe tener EXACTAMENTE estas 4 secciones en este orden:

1. ``## G0.A — Quién eres``: identidad del agente (nombre, modelo, sandbox, Director). Si los datos no aparecen en los RESUMENES, deja la sección vacía (v7.5.2 F1: sin placeholders ``__*__``; el llamador rellenará por código o emitirá ``pending_task`` con bundle D9).
2. ``## G0.B — Norte del proyecto``: el norte/objetivo del proyecto, derivado de los temas y decisiones mencionados en los RESUMENES.
3. ``## G0.C — Qué te pasó y cómo recuperarte``: acta de nacimiento del proyecto (cómo empezó, según los RESUMENES) + evolución cronológica + procedimiento de recuperación.
4. **Procedimiento de recuperación** (dentro de G0.C o como sub-sección): pasos numerados que el agente debe seguir si pierde contexto (leer 03, leer 00, leer 01, lanzar subagente, leer 02).

## Restricciones

- NO uses el placeholder legacy ``Proyecto sobre:`` — ese formato está prohibido en v7.1.
- NO uses placeholders con marcadores de doble guión bajo (``__*__``) — prohibidos desde v7.5.2 F1. Si un dato falta, deja la sección vacía (el llamador la rellena por código o emite ``pending_task`` con bundle D9).
- NO inventes información que no esté en los RESUMENES. Si un dato falta, deja la sección vacía.
- El archivo debe tener al menos 300 caracteres.
- Escribe en segunda persona ("sos", "trabajás", "tu tarea") como estilo del agente.

## RESUMENES de los bloques

{resumenes}

## Tu respuesta

Redacta el contenido completo de ``03_objetivo_proyecto.md`` (sin fences markdown, sin prefijos). Empieza con ``# Objetivo del Proyecto — Contexto Zai``.
"""


PROMPT_D4_RESTRICCIONES = """Eres un subagente del proceso contexto_zai. Tu tarea es identificar las restricciones activas del Director sobre el tema activo, leyendo los intercambios recientes.

## Tema activo

{tema}

## Intercambios recientes (Director + Agente)

{intercambios}

## Tu tarea

Identifica las restricciones EXPLÍCITAS que el Director ha declarado en estos intercambios. Una restricción es una afirmación del Director que:

- **Prohíbe** algo (``no uses``, ``prohibido``, ``nunca``).
- **Exige** algo (``obligatorio``, ``siempre``, ``usá solo``).
- **Prefiere** algo (``preferí``, ``mejor``, ``en lo posible``).

NO incluyas:

- Descripciones de actividades técnicas del agente (esas son implementaciones, no restricciones del Director).
- El mensaje placeholder ``No se identifican restricciones explícitas en el tema activo.`` (ese es el fallback del regex histórico — si NO hay restricciones, generá una lista vacía explicando que el tema activo no tiene restricciones explícitas pero sí implícitas derivadas del contexto).

## Formato de salida

Una lista con guiones (``-``), una restricción por línea, con el formato:

- **[Prohíbe/Exige/Prefiere]** descripción de la restricción (mencionando el intercambio donde se declaró).

Si hay 5+ restricciones, listá las 5 más importantes. Si no hay ninguna explícita, escribí un párrafo (>= 80 chars) explicando qué restricciones implícitas se derivan del contexto.

NO uses fences markdown. NO uses el placeholder ``No se identifican restricciones explícitas``.
"""


PROMPT_A3_ERRORES = """Eres un subagente del proceso contexto_zai. Tu tarea es identificar los errores técnicos reales discutidos en los intercambios recientes.

## Intercambios recientes (Director + Agente)

{intercambios}

## Tu tarea

Identifica los errores TÉCNICOS REALES discutidos. Un error técnico real es:

- Un **stack trace** (``Traceback``, ``File "...", line N``, ``most recent call last``).
- Una **excepción** lanzada (``Error:``, ``Exception:``, ``KeyError:``, etc.) seguida de un mensaje técnico.
- Un **fallo de infraestructura** (timeout del worker, caída del proxy, 429, etc.).
- Un **bloqueo** (deadlock, proceso colgado, etc.).

NO incluyas:

- Menciones de errores en conversación (``hablamos del error del timeout``) — solo errores que realmente ocurrieron.
- Errores ya resueltos sin impacto actual (marcarlos como ``[histórico YYYY-MM-DD]`` si aparecen pero ya están resueltos).
- El mensaje placeholder ``No se identifican errores abiertos en intercambios recientes.`` (ese es el fallback del regex histórico).

## Formato de salida

Una lista con guiones (``-``), un error por línea, con el formato:

- **{{tipo_de_error}}** [histórico YYYY-MM-DD si aplica]
  Contexto: las 200 chars posteriores al error (truncadas si exceden).

Si no hay errores reales, escribí un párrafo (>= 80 chars) explicando que el tema activo no tiene errores técnicos abiertos, mencionando qué tipo de errores se descartaron y por qué.

NO uses fences markdown. NO uses el placeholder ``No se identifican errores abiertos``.
"""


PROMPT_A4_INSTRUCCIONES = """Eres un subagente del proceso contexto_zai. Tu tarea es identificar las instrucciones emitidas por el Director en los intercambios recientes y derivar cuál sería el siguiente paso lógico.

## Tema activo

{tema}

## Intercambios recientes (Director + Agente)

{intercambios}

## Tu tarea

1. Identificá las **instrucciones emitidas por el Director** en estos intercambios (directivas, pedidos, tareas asignadas).
2. Para cada instrucción, verificá si el agente ya respondió o si quedó pendiente.
3. Derivá cuál sería el **siguiente paso lógico** que el agente debería ejecutar al retomar el contexto.

NO uses el placeholder ``El agente respondió al último intercambio...`` (ese es el fallback heurístico histórico). Si el agente efectivamente respondió al último intercambio, explicá qué debería hacer ahora (verificar, esperar siguiente instrucción, continuar con la próxima tarea del tema, etc.).

## Formato de salida

Un párrafo (o varios) describiendo:

1. Las instrucciones del Director detectadas (con el Exchange donde aparecen).
2. El estado de cada una (respondida/pendiente).
3. El siguiente paso lógico recomendado, con justificación.

El párrafo principal debe tener al menos 80 caracteres. Escribe en segunda persona (``deberías``, ``te conviene``).

NO uses fences markdown. NO uses el placeholder ``El agente respondió al último intercambio``.
"""


# ============================================================
# v7.6 F6 (C-07.1, C-07.2) — W3 invoca módulos vía endpoints.
# ------------------------------------------------------------
# El W3 #1 (paso 4) y el W3 #2 (paso 7) consumen
# ``result.pending_tasks`` y despachan por ``tipo`` a los endpoints
# individuales de los módulos (``/generar-00``, ``/generar-01``,
# ``/generar-02``, ``/generar-03``). Esto respeta la letra de la
# spec §10 ("invoca el módulo responsable vía su endpoint") y evita
# instanciaciones directas de generadores en el W3 (bonus NH18).
# ============================================================

# v7.6 F6 (C-07.1): tabla de enrutamiento tipo → endpoint HTTP del módulo.
# v7.7.1 T6: renombrados a endpoints semánticos (un solo endpoint por archivo).
# v7.9 F5 (BC-07.3/BC-05.1): la tabla queda RELEGADA A CATÁLOGO DE CREACIÓN
# para la auditoría (completa el campo ``endpoint`` de una pT al nacer). El
# despacho en runtime usa EXCLUSIVAMENTE el CAMPO ``endpoint`` de la pT —
# NO esta tabla (ver ``resolver_pending_tasks_via_endpoints_modulo``).
TIPO_A_ENDPOINT_MODULO = {
    "archivo_recuperacion_00": "/generar-estado",
    "archivo_recuperacion_01": "/generar-indice",
    "archivo_recuperacion_02": "/generar-decisiones",
    "archivo_recuperacion_03": "/generar-objetivo",
    "seccion_estado": "/generar-estado",
    "objetivo_proyecto": "/generar-objetivo",
    # v7.9 F4/F5 (C-05, BC-05.1): endpoints de bloques (antiguas tareas
    # W1/W2 del worker), registrados en el catálogo de creación.
    "resumen_bloque": "/generar-resumen-bloque",
    "extract_bloque": "/generar-extract-bloque",
    # Tipos sin endpoint individual (header_bloque, etc.) siguen
    # resolviéndose vía la cascada canónica (CicloW3._ciclo_w3): sin
    # entrada aquí → pT sin campo endpoint → no despacha por endpoint.
}


def _invoke_module_endpoint(
    endpoint_path: str,
    payload: dict,
    base_url: str = "http://localhost:8088",
    timeout: float = 30.0,
) -> dict:
    """v7.6 F6 (C-07.1): invoca un endpoint HTTP del módulo responsable.

    Usa ``urllib.request`` (stdlib, portable Linux + Windows — NH29 P5+P6).
    Si el endpoint no responde o falla, devuelve ``{"error": ...}`` (no
    levanta excepción — el W3 maneja el fallo como pending no resuelta).

    Args:
        endpoint_path: Ruta HTTP del endpoint (ej. ``/generar-00``).
        payload: Dict con el body JSON (ej. ``{"workspace_dir": "..."}``).
        base_url: URL base del daemon (default ``http://localhost:8088``).
        timeout: Timeout en segundos (default 30).

    Returns:
        Dict con la respuesta parseada del endpoint, o ``{"error": ...}``
        si falló.
    """
    import json as _json_f6
    import urllib.request as _urllib_f6
    import urllib.error as _urlerr_f6

    url = f"{base_url.rstrip('/')}{endpoint_path}"
    body = _json_f6.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    req = _urllib_f6.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with _urllib_f6.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            try:
                return _json_f6.loads(raw) if raw.strip() else {}
            except (ValueError, _json_f6.JSONDecodeError):
                return {"raw": raw, "status": "ok"}
    except _urlerr_f6.URLError as e:
        logger.warning("v7.6 F6 (C-07): endpoint %s no disponible: %s", url, e)
        return {"error": f"endpoint {url} no disponible: {e}"}
    except Exception as e:
        logger.warning("v7.6 F6 (C-07): endpoint %s falló: %s", url, e)
        return {"error": f"endpoint {url} falló: {e}"}


def _pt_esta_incompleta(pt) -> bool:
    """v7.9 F5 (BC-07.1): ¿pT incompleta según el esquema v2.0?

    Sólo PRESENCIA de ``CAMPOS_OBLIGATORIOS`` — la validación de valores
    vive en el módulo único (``pending_tasks.py``). El W3 NO completa por
    su cuenta: si falta algo, la cumplimentación se delega al ENDPOINT
    (BC-07.2).
    """
    from contexto_zai.pending_tasks import CAMPOS_OBLIGATORIOS
    if not isinstance(pt, dict):
        return True
    return any(c not in pt for c in CAMPOS_OBLIGATORIOS)


def _pt_fresca_en_store(store, task_id: str):
    """v7.9 F5 (H4.4/I-4): re-lee UNA pT fresca del disco (módulo único)."""
    for t in store.leer().get("tasks", []):
        if isinstance(t, dict) and t.get("task_id") == task_id:
            return t
    return None


def _componer_prompt_critico(contenido: str, baremo: dict) -> str:
    """v7.9 F5 (C-08): prompt del Crítico central — el baremo viaja como DATO.

    El objeto ``baremo_aplicado`` de la pT (esquema §4.1) se traduce a
    criterios explícitos; claves del baremo no contempladas aquí son
    ignoradas por el prompt (el pre-filtro estático del endpoint ya
    cubre longitud/secciones/prohibidos — BC-08.1).
    """
    baremo = dict(baremo or {})
    criterios: list = []
    if not baremo:
        criterios.append(
            "- Sin baremo en la pT: el contenido debe ser sustantivo, "
            "coherente y sin placeholders."
        )
    else:
        if baremo.get("min_len"):
            criterios.append(
                f"- Longitud mínima: {baremo['min_len']} caracteres."
            )
        if baremo.get("max_len"):
            criterios.append(
                f"- Longitud máxima: {baremo['max_len']} caracteres."
            )
        if baremo.get("oraciones_exactas"):
            criterios.append(
                f"- Exactamente {baremo['oraciones_exactas']} oraciones "
                "(separadas por punto y seguido)."
            )
        for s in baremo.get("secciones") or []:
            criterios.append(f"- Debe incluir la sección/marcador: {s!r}.")
        for p in baremo.get("prohibidos") or []:
            criterios.append(f"- Prohibido que contenga: {p!r}.")
    return "\n".join([
        "Eres el Crítico CENTRAL del sistema contexto_zai (v7.9, conciliación 3.1).",
        "Evaluas el CONTENIDO generado contra el baremo aplicado (dato que viaja",
        "en la tarea) y emites un veredicto. Devuelve EXCLUSIVAMENTE un JSON válido:",
        '{"veredicto": "APROBADO" | "RECHAZADO", '
        '"motivo": "<si rechaza: el ajuste concreto que falta>"}',
        "",
        "BAREMO APLICADO:",
        *criterios,
        "",
        "CONTENIDO A EVALUAR:",
        "<<<<<<<CONTENIDO",
        str(contenido or ""),
        ">>>>>>>CONTENIDO",
    ])


def _parsear_veredicto_critico(texto: str) -> tuple:
    """v7.9 F5: parsea el veredicto JSON del Crítico (tolerante a fences).

    Formato esperado: ``{"veredicto": "APROBADO"|"RECHAZADO", "motivo": ...}``.
    Veredicto ilegible → rechazo conservador (nunca se acepta
    automáticamente — precedencia v7.5 F3 D1).
    """
    import json as _json_ver
    import re as _re_ver
    limpio = _re_ver.sub(r"^```(?:json)?\s*", "", str(texto or "").strip(), flags=_re_ver.I)
    limpio = _re_ver.sub(r"\s*```\s*$", "", limpio).strip()
    try:
        datos = _json_ver.loads(limpio)
        if isinstance(datos, dict):
            veredicto = str(datos.get("veredicto", "")).strip().upper()
            motivo = str(datos.get("motivo", "") or "")
            if "APROB" in veredicto or veredicto in ("OK", "PASA", "APPROVED"):
                return True, ""
            if "RECHAZ" in veredicto or veredicto in ("FALLA", "REJECTED"):
                return False, motivo or "Crítico rechazó sin motivo"
    except (ValueError, _json_ver.JSONDecodeError):
        pass
    # Fallback textual (compat LLM sin JSON estricto).
    m_ver = _re_ver.search(r'"veredicto"\s*:\s*"([^"]+)"', texto or "", _re_ver.I)
    if m_ver:
        v = m_ver.group(1).upper()
        if "APROB" in v or v in ("OK", "PASA"):
            return True, ""
        if "RECHAZ" in v or v in ("FALLA",):
            m_mot = _re_ver.search(r'"motivo"\s*:\s*"([^"]*)"', texto or "", _re_ver.I)
            return False, (m_mot.group(1) if m_mot else "Crítico rechazó sin motivo")
    mayus = str(texto or "").strip().upper()
    if "APROBADO" in mayus and "RECHAZADO" not in mayus:
        return True, ""
    if "RECHAZADO" in mayus:
        return False, str(texto).strip()[:500]
    return False, "veredicto del Crítico ilegible — rechazo conservador"


def _critico_central_llm(
    contenido: str,
    baremo_aplicado: dict,
    workspace_dir: "Path | str",
    cascada=None,
    contexto: Optional[dict] = None,
) -> tuple:
    """v7.9 F5 (conciliación 3.1, C-08/BC-08): Crítico CENTRAL ÚNICO.

    UN crítico LLM llamado por la ÚNICA puerta
    (``CascadaAccesoLLM.procesar_tarea_generacion`` — BC-03.1) que aplica
    el objeto ``baremo_aplicado`` que viaja como dato en la pT (BC-08.2)
    — NO un baremo propio. Es el único validador LLM de la resolución:
    no existen críticos por endpoint (BC-08.4); el pre-filtro estático
    barato vive en el endpoint y ya actuó ANTES (BC-08.1).

    Returns:
        (ok, motivo): ok=True → APROBADO; ok=False → RECHAZADO con el
        motivo entregado por el Crítico. Fallo de la cascada → rechazo
        conservador (no se acepta automáticamente, v7.5 F3 D1).
    """
    if cascada is None:
        from contexto_zai.pipeline_cascada import CascadaAccesoLLM
        cascada = CascadaAccesoLLM(workspace_dir=workspace_dir)
    prompt = _componer_prompt_critico(contenido, baremo_aplicado)
    try:
        ok_cascada, texto = cascada.procesar_tarea_generacion(
            prompt=prompt,
            contexto=dict(contexto or {}),
            tipo_validador="critico_central",
        )
    except Exception as e:
        logger.warning(
            "v7.9 F5 (C-08): llamada LLM del Crítico falló (%s) — rechazando "
            "(NO se acepta automáticamente).", e,
        )
        return False, f"Crítico: llamada LLM falló ({e}) — no se acepta automáticamente"
    if not ok_cascada or not (texto or "").strip():
        logger.warning(
            "v7.9 F5 (C-08): la cascada no completó el veredicto (ok=%s) — "
            "rechazando (NO se acepta automáticamente).", ok_cascada,
        )
        return False, (
            "Crítico: la cascada no completó el veredicto — no se acepta "
            "automáticamente"
        )
    return _parsear_veredicto_critico(texto)


def resolver_pending_tasks_via_endpoints_modulo(
    pending_tasks: list,
    workspace_dir: "Path | str",
    base_url: str = "http://localhost:8088",
) -> list:
    """v7.9 F5: despacho W3 #1/#2 como ORQUESTADOR de pT (C-07/BC-07, C-08/BC-08, BC-10).

    Evolución de la v7.6 F6 (despacho por tabla) a orquestador v7.9
    (spec §3.6, conciliación 3.1). Por cada pT:

    1. **pT frescas del disco SIEMPRE** (módulo único, H4.4/I-4). Las
       tareas en memoria (``SubagentTask`` del resultado) se dan de alta
       vía el módulo único (creación — F1.b) y su campo ``endpoint``
       ausente se completa desde el CATÁLOGO de creación
       (``TIPO_A_ENDPOINT_MODULO`` — relegado a auditoría).
    2. **Orden de resolución**: ``PendingTasksStore.orden_resolucion()``
       (BC-10.2/10.3/10.4 — rechazadas primero, ascendente por ``orden``
       canónico, FIFO por ``creada_en``; terminales/agotadas excluidas).
       Resolución estrictamente secuencial.
    3. **Completitud** (paso 1 del ciclo, BC-07.1): pT incompleta → la
       cumplimenta el ENDPOINT declarado (BC-07.2); el W3 NO completa por
       su cuenta. La pT cumplimentada queda persistida en disco.
    4. **Invocación por el CAMPO ``endpoint``** de la pT (BC-07.3) — la
       tabla ``TIPO_A_ENDPOINT_MODULO`` NO despacha en runtime.
    5. **Pre-filtro estático del endpoint** ya actuó DENTRO del endpoint,
       ANTES del crítico central (BC-08.1).
    6. **Crítico CENTRAL ÚNICO vía cascada** (``_critico_central_llm``)
       aplicando ``baremo_aplicado`` de la pT (BC-08.1/08.2). Pasa →
       ``resuelta`` (+ ``resuelta_por`` del nivel resolutor cuando el
       endpoint lo reporta). Rechaza → ``rechazada`` persistida en el
       mismo ciclo con ``porque_rechazada``+``iteracion``
       +``feedback_historial``; si ``iteracion < max_iter`` re-invoca el
       endpoint CON el feedback; si agota → ``fallida`` sin re-entrada
       (BC-08.3, MAX_ITER=5 del esquema). Todas las transiciones
       persisten inmediatamente (H4.3) vía el módulo único.
    7. **N3-terminal**: pT con ``contexto.terminacion == "n3_terminal"``
       NO re-entra al bucle endpoint→Crítico (BC-09.1, 0 iteraciones
       adicionales).

    NO se toca ``_ciclo_w3`` (factor 6). Esta función es el punto de
    entrada que el W3 #1 (paso 4) y el W3 #2 (paso 7) invocan.

    Args:
        pending_tasks: Lista de ``SubagentTask`` (compat llamador; la
            fuente de verdad es el disco).
        workspace_dir: Directorio del workspace.
        base_url: URL base del daemon.

    Returns:
        Lista de pending_tasks resueltas (el llamador las elimina de
        ``result.pending_tasks``).
    """
    from contexto_zai.pending_tasks import PendingTasksStore

    store = PendingTasksStore(workspace_dir)

    # (1) Creación vía módulo único: tareas en memoria -> saco v2.0 en
    # disco (idempotente por task_id). El catálogo completa el campo
    # ``endpoint`` ausente en la CREACIÓN (auditoría) — no en runtime.
    for task in (pending_tasks or []):
        try:
            task_id = getattr(task, "task_id", "") or ""
            if not task_id and isinstance(task, dict):
                task_id = task.get("task_id", "")
            if not task_id:
                continue
            if isinstance(task, dict):
                registro = dict(task)
            else:
                registro = {
                    "task_id": task_id,
                    "tipo": getattr(task, "tipo", "") or "",
                    "purpose": getattr(task, "purpose", "") or "",
                    "prompt": getattr(task, "prompt", "") or "",
                    "context": getattr(task, "context", {}) or {},
                }
                dump = getattr(task, "model_dump", None) or getattr(task, "dict", None)
                if callable(dump):
                    try:
                        registro.update(dump() or {})
                    except Exception:
                        pass
            if not registro.get("endpoint"):
                registro["endpoint"] = TIPO_A_ENDPOINT_MODULO.get(
                    registro.get("tipo", ""), "",
                )
            store.alta_compat(registro)
        except Exception as e:
            logger.warning(
                "v7.9 F5: no se pudo dar de alta pT en el módulo único: %s", e,
            )

    # (2) Orden de resolución del módulo único (leer fresco del disco).
    ordenadas = store.orden_resolucion()
    resueltas: list = []
    ids_en_memoria = {
        getattr(t, "task_id", "") for t in (pending_tasks or [])
    }
    cascada_critico = None  # única instancia para el Crítico central
    for pt in ordenadas:
        tid = str(pt.get("task_id", "") or "")
        if not tid:
            continue
        # (7) N3-terminal: sin re-entrada al bucle endpoint→Crítico (BC-09.1).
        if (pt.get("contexto") or {}).get("terminacion") == "n3_terminal":
            logger.info(
                "v7.9 F5 (BC-09.1): pT %s N3-terminal — no re-entra al bucle.", tid,
            )
            continue
        # (4) Invocación por el CAMPO ``endpoint`` de la pT (BC-07.3).
        endpoint = str(pt.get("endpoint", "") or "")
        if not endpoint:
            # Tipos sin endpoint individual: los resuelve la cascada
            # canónica (_ciclo_w3) — igual que v7.6 (no despacha aquí).
            continue
        try:
            # (3) Completitud: pT incompleta → la cumplimenta el ENDPOINT
            # (BC-07.2) y queda persistida en disco; re-lectura fresca.
            if _pt_esta_incompleta(pt):
                resp_fill = _invoke_module_endpoint(
                    endpoint,
                    {"workspace_dir": str(workspace_dir), "pending_task": pt},
                    base_url=base_url,
                    timeout=60.0,
                )
                if not (isinstance(resp_fill, dict) and resp_fill.get("success")):
                    logger.warning(
                        "v7.9 F5 (BC-07.2): endpoint %s no cumplimentó la pT "
                        "incompleta %s: %s — re-entra en la próxima pasada.",
                        endpoint, tid, resp_fill,
                    )
                    continue
                pt = _pt_fresca_en_store(store, tid) or pt

            store.transicionar(tid, "en_progreso")
            pt = _pt_fresca_en_store(store, tid) or pt
            max_iter = int(pt.get("max_iter", 5) or 5)
            it = max(int(pt.get("iteracion", 1) or 1), 1)
            feedback = str(pt.get("porque_rechazada", "") or "")
            resuelta = False
            interrumpida = False
            while it <= max_iter:
                # (4) Invocar el endpoint declarado; el pre-filtro estático
                # del endpoint actúa DENTRO (antes del crítico — BC-08.1).
                payload = {
                    "workspace_dir": str(workspace_dir),
                    "pending_task": pt,
                    "feedback_critico": feedback,
                    "iteracion": it,
                    "chat_id": (pt.get("contexto") or {}).get("chat_id", "") or "",
                }
                resp = _invoke_module_endpoint(
                    endpoint, payload, base_url=base_url, timeout=180.0,
                )
                if isinstance(resp, dict) and "error" in resp and "success" not in resp:
                    # Fallo de TRANSPORTE (daemon no disponible — ``_invoke_
                    # module_endpoint`` devuelve {"error": ...} sin verdicto):
                    # NO consume iteración (no es un rechazo del Crítico, spec
                    # §4.3) — la pT queda ``en_progreso`` persistida y re-entra
                    # en la próxima pasada (H4.4/I-4; comportamiento v7.8).
                    logger.warning(
                        "v7.9 F5: endpoint %s no disponible para pT %s (%s) — "
                        "queda en_progreso, re-entra en la próxima pasada.",
                        endpoint, tid, resp.get("error"),
                    )
                    interrumpida = True
                    break
                if not (isinstance(resp, dict) and resp.get("success")):
                    motivo = (
                        f"endpoint {endpoint} falló: "
                        + str(resp.get("error") if isinstance(resp, dict) else resp)
                    )
                    ok_crit = False
                elif resp.get("prefiltro_ok") is False:
                    motivo = (
                        "pre-filtro del endpoint: "
                        + str(resp.get("prefiltro_motivo") or "rechazo estático")
                    )
                    ok_crit = False
                elif resp.get("critico_aplicado"):
                    # El Crítico central único ya aplicó el baremo de esta
                    # pT dentro del módulo único de crítico (misma pT, mismo
                    # baremo — BC-08.1/08.2): no se re-invoca.
                    ok_crit, motivo = True, ""
                else:
                    contenido = str(resp.get("contenido", "") or "")
                    if not contenido.strip():
                        motivo = "endpoint sin contenido a validar"
                        ok_crit = False
                    else:
                        # (6) Crítico CENTRAL ÚNICO vía cascada (BC-08).
                        if cascada_critico is None:
                            from contexto_zai.pipeline_cascada import CascadaAccesoLLM
                            cascada_critico = CascadaAccesoLLM(
                                workspace_dir=workspace_dir,
                            )
                        ok_crit, motivo = _critico_central_llm(
                            contenido,
                            pt.get("baremo_aplicado") or {},
                            workspace_dir,
                            cascada=cascada_critico,
                            contexto={
                                "workspace_dir": str(workspace_dir),
                                "endpoint": endpoint,
                                "task_id": tid,
                            },
                        )
                if ok_crit:
                    nivel = str(resp.get("resuelta_por", "") or "") if isinstance(resp, dict) else ""
                    store.transicionar(
                        tid, "resuelta",
                        campos={"resuelta_por": nivel or None, "iteracion": it},
                    )
                    logger.info(
                        "v7.9 F5 (BC-08): pT %s RESUELTA (endpoint %s, "
                        "iteracion=%d, resuelta_por=%r).",
                        tid, endpoint, it, nivel or None,
                    )
                    resuelta = True
                    break
                # Rechazo persistido EN EL MISMO CICLO (BC-08.3/H4.3).
                historial = list(pt.get("feedback_historial") or []) + [
                    {"iteracion": it, "motivo": motivo},
                ]
                store.transicionar(
                    tid, "rechazada",
                    campos={
                        "porque_rechazada": motivo,
                        "iteracion": it,
                        "feedback_historial": historial,
                    },
                )
                logger.warning(
                    "v7.9 F5 (BC-08.3): pT %s RECHAZADA (iteracion=%d/%d): %s",
                    tid, it, max_iter, motivo,
                )
                if it < max_iter:
                    # Re-invocación CON el feedback incluido.
                    feedback = motivo
                    it += 1
                    store.transicionar(tid, "en_progreso")
                    pt = _pt_fresca_en_store(store, tid) or pt
                    continue
                # Agotada (iteracion == max_iter) → fallida sin re-entrada.
                store.transicionar(
                    tid, "fallida",
                    campos={"porque_rechazada": motivo, "iteracion": it},
                )
                logger.error(
                    "v7.9 F5: pT %s agotó max_iter=%d — fallida sin re-entrada.",
                    tid, max_iter,
                )
                break
            if resuelta and tid in ids_en_memoria:
                for task in (pending_tasks or []):
                    if getattr(task, "task_id", "") == tid:
                        resueltas.append(task)
                        break
        except Exception as e:
            logger.warning(
                "v7.9 F5: resolución de pT %s interrumpida: %s", tid, e,
            )
            continue
    return resueltas


# v7.6 F6 (C-07.1): alias como método de clase CicloW3 para que el W3 #1
# (paso 4, F4) y el W3 #2 (paso 7, F8) lo invoquen vía
# ``CicloW3._resolver_pending_tasks_via_endpoints(...)``. El cuerpo del
# ``_ciclo_w3`` NO se toca (factor 6).
CicloW3._resolver_pending_tasks_via_endpoints = staticmethod(
    resolver_pending_tasks_via_endpoints_modulo
)


# ============================================================
# v7.9 F5 — CicloCriticoEndpoint: bucle endpoint→pre-filtro→Crítico
# central LLM→rechazo→log (evolución de v7.7.1 T8, conciliación 3.1).
# ------------------------------------------------------------
# El W3 (despacho orquestador v7.9) invoca al endpoint; el endpoint
# genera el contenido y aplica SU pre-filtro estático barato; el Crítico
# CENTRAL ÚNICO (``_critico_central_llm``, vía cascada) aplica el baremo
# de la pT (``baremo_aplicado`` — dato). Si rechaza, el motivo del
# Crítico vuelve al endpoint como feedback y se regenera. Bucle hasta
# aprobar o agotar intentos (MAX_ITER=3 conservado). El rechazo de nivel
# pT (porque_rechazada + iteracion + feedback_historial, max_iter=5) lo
# persiste el despacho orquestador vía el módulo único (BC-08.3).
# ============================================================

class _PreFiltroEstatico:
    """v7.9 F5 (BC-08.1/BC-08.4): PRE-FILTRO estático barato del endpoint.

    Evolución de ``_CriticoEndpoint`` (v7.7.1 T8): la validación estática
    barata (longitud, secciones, prohibidos) queda como PRE-FILTRO que
    actúa ANTES del Crítico central. NO es un crítico por endpoint
    (BC-08.4): el único crítico LLM es ``_critico_central_llm`` vía
    cascada, que aplica el ``baremo_aplicado`` de la pT. Sus tablas de
    configuración son DATO (pueden servir de baremo de respaldo cuando
    una pT vieja viaja sin ``baremo_aplicado``).
    """

    VALIDADORES = {
        "estado": {
            "min_len": 5000,
            # v7.8 Task 6: 00_estado_actual.md tiene G0.A, G0.B y G1 (NO G0.C —
            # esa sección vive en 03_objetivo_proyecto.md). El validador v7.7.1
            # pedía "## G0.C" y siempre rechazaba (3 intentos fallidos).
            "secciones": ["## G0.A", "## G0.B", "## G1"],
            "prohibidos": ["__", "TODO", "TBD", "PENDIENTE", "N/A"],
        },
        "indice": {
            "min_len": 5000,
            # v7.8: el índice real usa "# Índice" o "## Índice" como título
            # principal. Aceptar también "bloque_" como evidencia de contenido.
            "secciones": ["Índice", "Indice", "bloque_"],
            "prohibidos": ["__", "TODO", "TBD"],
        },
        "decisiones": {
            "min_len": 5000,
            # v7.8: el archivo de decisiones usa "## Decisión" o "## Decision"
            # como header. El check de "Decisión"/"Decision" como substring
            # ya está cubierto por los headers. Eliminar duplicación.
            "secciones": ["Decisión", "Decision"],
            "prohibidos": ["__", "TODO", "TBD"],
        },
        "objetivo": {
            "min_len": 500,
            "secciones": ["## G0.A", "## G0.B", "## G0.C"],
            "prohibidos": ["__", "TODO", "TBD", "PENDIENTE", "N/A"],
            "g0b_min_len": 200,  # T7: G0.B debe tener mínimo 200 chars
        },
    }

    @staticmethod
    def validar(contenido: str, tipo_validador: str) -> tuple:
        """Valida el contenido generado. Devuelve (ok, feedback).

        Returns:
            Tupla (ok, feedback). Si ok=True, feedback="". Si ok=False,
            feedback describe qué falló (para que el endpoint regenere).
        """
        config = _PreFiltroEstatico.VALIDADORES.get(tipo_validador, {})
        if not config:
            return True, ""  # sin validador → aceptar
        if not contenido or not contenido.strip():
            return False, "contenido vacío"
        # 1. Longitud mínima.
        if len(contenido) < config.get("min_len", 0):
            return False, f"contenido demasiado corto ({len(contenido)} < {config.get('min_len', 0)} chars)"
        # 2. Secciones presentes.
        for seccion in config.get("secciones", []):
            if seccion not in contenido:
                return False, f"falta sección: {seccion}"
        # 3. Sin placeholders prohibidos.
        for prohibido in config.get("prohibidos", []):
            if prohibido in contenido:
                return False, f"contiene prohibido: {prohibido}"
        # 4. T7: G0.B con contenido real (mínimo 200 chars para objetivo).
        g0b_min = config.get("g0b_min_len", 0)
        if g0b_min > 0:
            import re as _re_t7
            m = _re_t7.search(r"## G0.B — Norte del proyecto\s*\n(.*?)(?=\n## G0\.C|\Z)", contenido, _re_t7.DOTALL)
            if not m:
                return False, "sección G0.B no encontrada"
            g0b_content = m.group(1).strip()
            if len(g0b_content) < g0b_min:
                return False, f"G0.B vacía o demasiado corta ({len(g0b_content)} < {g0b_min} chars)"
        return True, ""


class CicloCriticoEndpoint:
    """v7.9 F5 (conciliación 3.1, C-08/BC-08): bucle endpoint→pre-filtro→
    Crítico central LLM→rechazo→log.

    Evolución de v7.7.1 T8 (crítico estático) a crítico LLM vía cascada:

    Flujo por intento (MAX_ITER=3 conservado — factor 6):
    1. Invoca el endpoint (genera el archivo y devuelve contenido).
    2. PRE-FILTRO estático barato (``_PreFiltroEstatico`` — BC-08.1): el
       rechazo estático actúa ANTES del crítico y no consume LLM.
    3. Crítico CENTRAL ÚNICO vía cascada (``_critico_central_llm``),
       aplicando el objeto ``baremo_aplicado`` que viaja en la pT del
       payload (BC-08.2); sin pT/baremo usa la tabla de pre-filtro como
       baremo de respaldo (dato). Si rechaza, el motivo del Crítico pasa
       como feedback al endpoint y se regenera.
    4. Bucle hasta aprobar o agotar MAX_ITER=3 (interface v7.7.1 T8
       conservada; el rechazo/iteracion de nivel pT lo gestiona el
       despacho orquestador v7.9 con max_iter de la pT).
    """

    MAX_ITER = 3

    @staticmethod
    def ejecutar(
        endpoint_path: str,
        payload: dict,
        workspace_dir: str,
        tipo_validador: str,
        base_url: str = "http://localhost:8088",
        baremo_aplicado: Optional[dict] = None,
    ) -> dict:
        """Ejecuta el bucle endpoint→pre-filtro→Crítico central→rechazo.

        Args:
            endpoint_path: Endpoint interno que genera el archivo (ej. /generar-objetivo-interno).
            payload: Dict con workspace_dir y feedback_critico (opcional);
                si incluye ``pending_task``, su ``baremo_aplicado`` es el
                baremo que el Crítico central aplica (BC-08.2).
            workspace_dir: Directorio del workspace.
            tipo_validador: Tipo de validador (estado, indice, decisiones, objetivo).
            base_url: URL base del daemon.
            baremo_aplicado: baremo explícito (opcional; precede al de la
                pT y al de respaldo del pre-filtro).

        Returns:
            Dict con success, intentos, feedback_ultimo (si rechazado),
            ``critico_aplicado`` (True si el Crítico central aprobó) y
            ``resuelta_por`` (nivel reportado por el endpoint, si lo da).
        """
        # BC-08.2: el baremo es DATO que viaja en la pT del payload; la
        # tabla del pre-filtro es sólo respaldo para pT viejas sin baremo.
        _pt = payload.get("pending_task") if isinstance(payload.get("pending_task"), dict) else {}
        _baremo = dict(baremo_aplicado or _pt.get("baremo_aplicado") or _PreFiltroEstatico.VALIDADORES.get(tipo_validador, {}))
        _feedback = payload.get("feedback_critico", "") or ""
        for _intento in range(1, CicloCriticoEndpoint.MAX_ITER + 1):
            logger.info(
                "v7.9 F5: intento %d/%d — invocando endpoint %s (feedback=%s)",
                _intento, CicloCriticoEndpoint.MAX_ITER, endpoint_path,
                (_feedback[:80] + "...") if len(_feedback) > 80 else _feedback,
            )
            # 1. Invocar endpoint interno (genera).
            _payload_iter = dict(payload)
            _payload_iter["feedback_critico"] = _feedback
            _payload_iter["intento"] = _intento
            resp = _invoke_module_endpoint(endpoint_path, _payload_iter, base_url=base_url, timeout=120.0)
            if not isinstance(resp, dict) or not resp.get("success"):
                logger.warning(
                    "v7.9 F5: intento %d — endpoint %s falló: %s",
                    _intento, endpoint_path, resp.get("error", "(sin detalle)") if isinstance(resp, dict) else resp,
                )
                return {"success": False, "error": f"endpoint falló en intento {_intento}", "intentos": _intento}
            contenido = resp.get("contenido", "")
            # 2. PRE-FILTRO estático barato (BC-08.1 — ANTES del crítico).
            ok, feedback = _PreFiltroEstatico.validar(contenido, tipo_validador)
            if not ok:
                logger.warning(
                    "v7.9 F5: intento %d — pre-filtro RECHAZO (sin LLM): %s",
                    _intento, feedback,
                )
                _feedback = feedback
                continue
            # 3. Crítico CENTRAL ÚNICO vía cascada (BC-08.1/08.2).
            ok_critico, motivo = _critico_central_llm(
                contenido, _baremo, workspace_dir,
                contexto={
                    "workspace_dir": workspace_dir,
                    "endpoint": endpoint_path,
                    "tipo_validador": tipo_validador,
                },
            )
            if ok_critico:
                logger.info(
                    "v7.9 F5: intento %d — Crítico central APROBÓ. Archivo: %s",
                    _intento, resp.get("archivo", "?"),
                )
                return {
                    "success": True,
                    "intentos": _intento,
                    "archivo": resp.get("archivo", ""),
                    "critico_aplicado": True,
                    "resuelta_por": resp.get("resuelta_por", ""),
                }
            # 4. Rechazo del Crítico — el motivo pasa como feedback.
            logger.warning(
                "v7.9 F5: intento %d — Crítico central RECHAZO: %s",
                _intento, motivo,
            )
            _feedback = motivo
        # 5. Agotado MAX_ITER (la pT, si la hay, la marca fallida el
        #    despacho orquestador — aquí sólo se reporta).
        logger.error(
            "v7.9 F5: agotados %d intentos — Crítico central rechazó. "
            "Último feedback: %s",
            CicloCriticoEndpoint.MAX_ITER, _feedback,
        )
        return {
            "success": False,
            "error": f"Crítico central rechazó tras {CicloCriticoEndpoint.MAX_ITER} intentos",
            "intentos": CicloCriticoEndpoint.MAX_ITER,
            "feedback_ultimo": _feedback,
        }
