# contexto_zai/generation/estado_generator.py -- Generador del archivo 00_estado_actual.md con 5 secciones (D1, D4, A1, A2, A3, A4) y truncado inteligente (v4.0 M3).
"""Generador del archivo 00_estado_actual.md (v4.0, M3).

Produce las 5 secciones obligatorias que capturan el contexto completo
del tema activo al momento de la activación:
- D1: Última instrucción del Director (literal).
- D4: Restricciones activas del último tema (subagente o regex).
- A1: Qué estaba haciendo el agente (con truncado inteligente).
- A2: Entregables producidos (patrones ampliados).
- A3: Errores abiertos (patrones ampliados).
- A4: Siguiente paso lógico (analiza intercambios recientes).

Cambios v4.0 (M3):
- Se eliminan D2 y D3 del ensamblado (los métodos _build_d2 y _build_d3
  se conservan en el código por compatibilidad pero no se llaman).
- A1 ahora implementa "truncado inteligente": toma el tema activo en
  orden cronológico, trunca a ~16K de texto textual, y le suma ~4K de
  resumen del contenido truncado hecho por un subagente.
- D4 ahora puede usar un subagente (IntercambiosClasificadorSubagent
  modo RESTRICCIONES_TEMA) si se pasa un SubagentLauncher. Si no se
  pasa, cae al regex anterior (backward compatible).
- A2 y A3 tienen patrones ampliados (más tipos de rutas y errores).
- A4 analiza los últimos intercambios para detectar qué quedó pendiente.

Tamaño máximo: 20K tokens (~70KB chars).

Atómico standalone: importa config, models y subagents.launcher. Nada más.
"""

from __future__ import annotations

# Auto-configuracion de sys.path para ejecucion directa (Windows/Linux)
# Soporta Estructura A (<workspace>/contexto_zai/) y Estructura B (workspace=contexto_zai/)
import os as _os, sys as _sys
_here = _os.path.dirname(_os.path.abspath(__file__))
_candidate = _here
_package_root = None
for _ in range(10):
    if not _os.path.isfile(_os.path.join(_candidate, '__init__.py')):
        break  # salimos del paquete
    _parent = _os.path.dirname(_candidate)
    if not _os.path.isfile(_os.path.join(_parent, '__init__.py')):
        _package_root = _candidate
        break
    _candidate = _parent
if _package_root:
    _workspace = _os.path.dirname(_package_root)
    if _workspace not in _sys.path:
        _sys.path.insert(0, _workspace)
else:
    _parent = _os.path.dirname(_here)
    if _parent not in _sys.path:
        _sys.path.insert(0, _parent)

import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from contexto_zai.config import (
    ESTADO_TRUNCADO_RESUMEN_TOKENS,
    ESTADO_TRUNCADO_TEXTUAL_TOKENS,
    TOKEN_LIMITS,
)
from contexto_zai.subagents.launcher import SubagentLauncher

if TYPE_CHECKING:
    from contexto_zai.models import Exchange

logger = logging.getLogger(__name__)

# Patrones para detectar errores reales (no conversaciones sobre errores)
# v4.0 → v7.0 F5: patrones reescritos para exigir contexto sintáctico de error
# real, no menciones en conversación. Antes de v7.0, patrones como r"\btimeout\b"
# capturaban cualquier mención de la palabra (aunque fuera parte de una
# discusión sobre el timeout del Worker Bun, ya resuelto). Ahora exigen
# estructura de error: dos puntos seguidos de palabra, signo igual con número
# no cero, etc.
_ERROR_PATTERNS = [
    # Stack traces: siempre son errores reales.
    r"\bTraceback\b",
    r"\bFile \"[^\"]+\", line \d+",
    # Errores con dos puntos seguidos de palabra (estructura de excepción).
    # v7.0 F5 iteración 3: excluir menciones tipo "ERROR: ver sección X" que
    # son referencias en conversación, no errores reales. Exigir que la
    # palabra después de los dos puntos NO sea un verbo de referencia
    # (ver, revisar, consultar, discutir, mencionar, etc.).
    r"\bError:\s*(?!ver\b|revisar\b|consultar\b|discutir\b|mencionar\b|comprobar\b|chequear\b)\w",
    r"\bERROR:\s*(?!ver\b|revisar\b|consultar\b|discutir\b|mencionar\b|comprobar\b|chequear\b)\w",
    r"\bFAILED:\s*(?!ver\b|revisar\b|consultar\b)\w",
    r"\bException:\s*\w",
    r"\bAttributeError:\s*\w",
    r"\bTypeError:\s*\w",
    r"\bKeyError:\s*\w",
    r"\bValueError:\s*\w",
    r"\bAssertionError:\s*\w",
    r"\bImportError:\s*\w",
    r"\bPermissionError:\s*\w",
    r"\bRuntimeError:\s*\w",
    r"\bJSONDecodeError:\s*\w",
    r"\bHTTPError:\s*\w",
    r"\bConnectionError:\s*\w",
    r"\bStopIteration:\s*\w",
    r"\bZeroDivisionError:\s*\w",
    r"\bIndexError:\s*\w",
    r"\bNotImplementedError:\s*\w",
    # Nombres de error sin dos puntos: solo si están pegados a un paréntesis
    # o corchetes (típico de Python: "FileNotFound('xxx')").
    r"\bFileNotFound\(",
    r"\bModuleNotFound\(",
    # exit_code != 0 (estructura de error verificable).
    r"\bexit_code=(?!0\b)\d+",
    # Comandos fallidos con texto explicativo.
    r"\bcommand failed:\s*\w",
    # Timeout como error: solo si tiene estructura `timeout=N` o `TimeoutError`.
    r"\bTimeoutError\b",
    r"\btimeout=\d+\s*s\b",
    r"\bTIMEOUT\(\d+s\)",
    # Conexión: solo con dos puntos (estructura de error).
    r"\bconnection refused:\s*\w",
    r"\bconnection reset:\s*\w",
    # Señales del sistema: solo si aparecen con contexto de kill.
    r"\bSIGKILL\b.*\bkill\b",
    r"\bSIGTERM\b.*\bkill\b",
    r"\bsegmentation fault.*core dumped\b",
    r"\bOOM\b.*\bkilled\b",
]
_ERROR_REGEX = re.compile("|".join(_ERROR_PATTERNS))

# Patrones para detectar rutas de archivos en mensajes del agente
# v7.0 F5: patrón reescrito para NO capturar comillas, llaves ni paréntesis
# como parte del path. Antes de v7.0, _FILE_PATH_PATTERN aceptaba `[^\s`]+`
# que incluía ', ", }, ), ] (puntuación Python que nunca aparece en paths
# reales pero sí en código embebido en mensajes). Eso producía paths corruptos
# como `/home/z/my-project/upload'}` en la sección A2.
#
# La nueva versión usa una clase negada que excluye puntuaciónProblemática:
# NO acepta: comillas (' "), llaves ({}), paréntesis (), corchetes ([]),
# ni backticks (`), ni caracteres especiales (--, >, +, =, !, ?, ;, :).
# D6: ampliación para excluir caracteres especiales que se pegan a los paths.
# Sí acepta: /, _, ., -, alfanuméricos (pero no -- seguido de espacio).
_FILE_PATH_PATTERN = re.compile(
    r"`?"  # backtick inicial opcional (no se captura)
    r"("
    r"/home/z/[^'\"`{}\[\]()\-+>=!?;:]+"
    r"|/tmp/[^'\"`{}\[\]()\-+>=!?;:]+"
    r"|contexto_zai/[^'\"`{}\[\]()\-+>=!?;:]+\.(?:py|md|json|ts|tsx|sh|bat|ps1)"
    r"|[A-Za-z]:\\[^'\"`{}\[\]()\-+>=!?;:]+\.(?:py|md|json|ts|tsx|sh|bat|ps1)"
    r"|mini-services/[^'\"`{}\[\]()\-+>=!?;:]+\.(?:py|sh|ts)"
    r"|src/[^'\"`{}\[\]()\-+>=!?;:]+\.(?:ts|tsx|js|jsx)"
    r"|download/[^'\"`{}\[\]()\-+>=!?;:]+\.(?:md|json|zip|bat|ps1)"
    r")"
    r"`?"  # backtick final opcional (no se captura)
)

# v4.0: Palabras que indican tarea pendiente (para A4).
_PALABRAS_PENDIENTE = [
    "pendiente", "falta", "toca", "siguiente paso", "próximo paso",
    "tengo que", "necesito", "voy a", "continúo con", "continuo con",
    "después", "luego", "aún no", "todavía no", "no terminé", "no completé",
]

class EstadoGenerator:
    """Genera el archivo 00_estado_actual.md con 5 secciones (v4.0).

    Args:
        max_chars: Límite máximo de caracteres. Por defecto usa
            TOKEN_LIMITS.max_chars_estado (70K).
        launcher: SubagentLauncher opcional para D4 (subagente) y A1
            (truncado inteligente). Si no se pasa, D4 cae al regex
            anterior y A1 cae al truncado simple (backward compatible).

    Usage:
        >>> gen = EstadoGenerator()  # sin launcher, modo backward compatible
        >>> content = gen.generate(exchanges, chat_label="CZAI Sesión 5")
        >>> # Con launcher (modo v4.0):
        >>> gen_v4 = EstadoGenerator(launcher=launcher)
        >>> content = gen_v4.generate(exchanges, chat_label="CZAI Sesión 5")
    """

    def __init__(
        self,
        max_chars: int = TOKEN_LIMITS.max_chars_estado,
        launcher: Optional[SubagentLauncher] = None,
        workspace_dir: Optional[Path] = None,
        chat_id: str = "",
    ) -> None:
        self._max_chars = max_chars
        self._launcher = launcher
        # v4.3: workspace_dir para leer 03_objetivo_proyecto.md (sección G0.A)
        # y preparar la tarea SINTESIS_CONTEXTO (sección G0.B).
        # Si no se pasa, las secciones G0 se omiten (backward compatible).
        self._workspace_dir = Path(workspace_dir) if workspace_dir else None
        # v6.19 F1 (P1 conciliado): chat_id del chat actual para la cabecera
        # de 00_estado_actual.md. Si está vacío, se usa chat_label como fallback.
        self._chat_id = chat_id or ""
        logger.debug(
            "EstadoGenerator inicializado: max_chars=%d (%d tokens), launcher=%s, workspace=%s, chat_id=%s",
            max_chars, int(max_chars / 3.5), "sí" if launcher else "no",
            self._workspace_dir.name if self._workspace_dir else "no",
            self._chat_id[:12] + "..." if self._chat_id else "(vacío)",
        )

    # -- API pública ------------------------------------------------

    def generate(
        self,
        exchanges: list["Exchange"],
        chat_label: str = "",
    ) -> str:
        """Genera el contenido markdown del estado actual (v4.3).

        v4.3: añade 3 secciones nuevas al inicio del archivo (G0.A, G0.B, G1)
        antes de las secciones operativas existentes (D1, D4, A1, A2, A3, A4).
        Las secciones G0 solo se incluyen si ``workspace_dir`` se pasó al
        constructor. Si no, se omite G0 y G1 (backward compatible con v4.0).

        Args:
            exchanges: Lista de intercambios (se usan los últimos 15-20).
            chat_label: Etiqueta descriptiva del chat.

        Returns:
            Contenido markdown con las secciones G0.A, G0.B, G1 (si workspace)
            más las secciones operativas (D1, D4, A1, A2, A3, A4).
        """
        if not exchanges:
            return "# Estado Actual\n\n(Sin intercambios)\n"

        # Usar los últimos 15-20 intercambios (los más relevantes)
        recent = exchanges[-20:] if len(exchanges) > 20 else exchanges
        ultimo_exchange = exchanges[-1]

        # v6.0 D1: si el último exchange es virtual (director_msg empieza con
        # "Lee este link:" — generado por ExchangeBuilder para adjuntos), buscar
        # hacia atrás el último exchange REAL para usarlo como último intercambio
        # del cual extraer la instrucción del Director y el tema activo.
        # También cubre el caso en que el tema sea "link_externo" (clasificación
        # de un exchange virtual).
        ultimo_exchange_real = ultimo_exchange
        for ex in reversed(exchanges):
            content = ex.director_msg.content.strip()
            is_virtual = content.startswith("Lee este link:") or ex.topic == "link_externo"
            if not is_virtual:
                ultimo_exchange_real = ex
                break
        tema_actual = ultimo_exchange_real.topic
        # v6.0 A1: filtrar intercambios virtuales de la lista de recientes
        recent_reales = [
            ex for ex in recent
            if not (
                ex.director_msg.content.strip().startswith("Lee este link:")
                or ex.topic == "link_externo"
            )
        ]
        if not recent_reales:
            # Todos virtuales (caso extremo): mantener original
            recent_reales = recent

        # v4.3: secciones nuevas G0.A (objetivo), G0.B (síntesis), G1 (guía)
        g0_a = self._build_g0_a() if self._workspace_dir else ""
        g0_b = self._build_g0_b(tema_actual) if self._workspace_dir else ""
        g1 = self._build_g1() if self._workspace_dir else ""

        # v4.3: preparar la tarea SINTESIS_CONTEXTO (publica vía ProcesadorIntercambios)
        if self._workspace_dir and self._launcher is not None:
            try:
                self._build_sintesis_contexto_task(recent, tema_actual)
            except Exception as e:
                logger.warning("F3 v4.3: no se pudo preparar tarea SINTESIS_CONTEXTO: %s", e)

        # Sección D1 -- Última instrucción del Director (literal)
        # v6.0 D1: usar el último exchange REAL (no virtual de adjuntos).
        d1 = self._build_d1(ultimo_exchange_real)

        # Sección D4 -- Restricciones y preferencias activas del último tema
        # v4.0: usa subagente si hay launcher, sino regex.
        # v6.0: pasar los intercambios reales (sin virtuales).
        d4 = self._build_d4(recent_reales, tema_actual)

        # Sección A1 -- Qué estaba haciendo el agente (con truncado inteligente v4.0)
        # v6.0 A1: pasar solo intercambios reales.
        a1 = self._build_a1(recent_reales, tema_actual)

        # Sección A2 -- Entregables producidos (patrones ampliados v4.0)
        # v6.0 A2: filtrar virtuales y cortar tool_calls.
        a2 = self._build_a2(recent_reales)

        # Sección A3 -- Errores abiertos (patrones ampliados v4.0)
        # v6.0 A3: filtrar virtuales y cortar tool_calls.
        a3 = self._build_a3(recent_reales)

        # Sección A4 -- Siguiente paso lógico (analiza intercambios v4.0)
        a4 = self._build_a4(recent_reales, tema_actual)

        # v4.3: ensamblar con secciones G0 (si workspace) + secciones operativas
        content = self._assemble(
            chat_label=chat_label or "Chat",
            tema_actual=tema_actual,
            g0_a=g0_a, g0_b=g0_b, g1=g1,
            d1=d1, d4=d4,
            a1=a1, a2=a2, a3=a3, a4=a4,
        )

        # Truncar si excede el límite (preservando las secciones críticas D1, A1, A4)
        if len(content) > self._max_chars:
            content = self._truncate(content, self._max_chars)

        logger.info(
            "Estado actual generado: %d chars (%.0f tokens), tema activo='%s'",
            len(content), len(content) / 3.5, tema_actual,
        )
        return content

    @property
    def max_chars(self) -> int:
        return self._max_chars

    def __repr__(self) -> str:
        return f"EstadoGenerator(max_chars={self._max_chars}, launcher={'sí' if self._launcher else 'no'})"

    # -- Construcción de secciones ---------------------------------

    def _build_d1(self, ultimo_exchange: "Exchange") -> str:
        """Sección D1: Última instrucción del Director (literal)."""
        return ultimo_exchange.director_msg.content.strip()

    def _build_d2(
        self,
        recent: list["Exchange"],
        tema_actual: str,
    ) -> str:
        """Sección D2: Contexto del tema activo.

        Resume los intercambios recientes del mismo tema, sin truncar
        la información operativa (rutas, decisiones).
        """
        # Filtrar intercambios del tema actual
        same_topic = [ex for ex in recent if ex.topic == tema_actual]
        if not same_topic:
            same_topic = recent

        lines: list[str] = [
            f"Tema activo: **{tema_actual}**",
            "",
            f"Se han procesado {len(same_topic)} intercambios en este tema "
            f"durante los últimos {len(recent)} intercambios.",
            "",
            "**Intercambios relevantes del tema:**",
            "",
        ]

        for ex in same_topic[-5:]:  # Últimos 5 del tema
            director_text = ex.director_msg.content[:500]
            if len(ex.director_msg.content) > 500:
                director_text += "..."
            lines.append(f"- **Exchange {ex.id}** [{ex.datetime_str}]:")
            lines.append(f"  Director: {director_text}")
            if ex.agent_msgs:
                agent_text = ex.agent_msgs[-1].content[:300]
                if len(ex.agent_msgs[-1].content) > 300:
                    agent_text += "..."
                lines.append(f"  Agente: {agent_text}")
            lines.append("")

        return "\n".join(lines)

    def _build_d3(self, recent: list["Exchange"]) -> str:
        """Sección D3: Decisiones pendientes del Director."""
        # Detectar preguntas abiertas del Director en intercambios recientes
        pending: list[str] = []
        for ex in recent[-5:]:
            content = ex.director_msg.content
            # Preguntas del Director
            if "?" in content:
                for line in content.split("\n"):
                    if "?" in line:
                        q = line.strip()
                        if q and len(q) < 200 and not q.startswith("http"):
                            pending.append(q)
                            break

        if not pending:
            return "No se identifican decisiones pendientes explícitas."

        return "\n".join(f"- {q}" for q in pending[:5])

    def _build_d4(
        self,
        recent: list["Exchange"],
        tema_actual: str = "",
    ) -> str:
        """Sección D4: Restricciones y preferencias activas del último tema (v4.0).

        Si hay launcher disponible, usa un subagente (IntercambiosClasificadorSubagent
        modo RESTRICCIONES_TEMA) para interpretar las restricciones enfocadas
        al tema activo. Si no hay launcher, cae al regex anterior (backward compatible).

        Args:
            recent: Lista de intercambios recientes.
            tema_actual: Tema activo (para filtrar intercambios del tema).
        """
        # F4 v4.2 → v7.1 F6: si hay launcher, invocar al W3 (cascada +
        # Crítico) para generar D4 con restricciones reales extraídas por
        # LLM. Si falla, caer al regex histórico (backward compatible).
        # El launcher es el signal de que el subproceso de archivos está
        # coordinado y el W3 está disponible (P2/F5).
        if self._launcher is not None and recent:
            try:
                from contexto_zai.pipeline_w3 import CicloW3, PROMPT_D4_RESTRICCIONES
                recent_d4 = recent[-15:] if len(recent) > 15 else recent
                intercambios_str = "\n\n".join(
                    f"[Director]: {ex.director_msg.content[:2000]}\n"
                    f"[Agente]: {ex.agent_msgs[-1].content[:2000] if ex.agent_msgs else ''}"
                    for ex in recent_d4
                )
                prompt_final = PROMPT_D4_RESTRICCIONES.format(
                    tema=tema_actual or "(sin tema activo)",
                    intercambios=intercambios_str,
                )
                return CicloW3.ejecutar_subagente_generacion(
                    prompt=prompt_final,
                    contexto={
                        "tema": tema_actual,
                        "workspace_dir": str(self._workspace_dir) if self._workspace_dir else "",
                    },
                    tipo_validador="d4",
                    llm=getattr(self, "_llm", None),
                )
            except Exception as e:
                logger.warning("v7.1 F6 D4: invocación W3 falló, cayendo a regex: %s", e)
                # Caer al regex histórico (código existente abajo)

        # Regex histórico (backward compatible, sin launcher o subagente no coordinado aún)
        restrictions: list[str] = []
        patterns = [
            (r"(?:no\s+|sin\s+)(?:uses?|usar)\s+([\w\s,]+)", "No usar: {}"),
            (r"(?:usa|utiliza)\s+(?:solo\s+)?([\w\s,]+)", "Usar: {}"),
            (r"(?:obligatorio|siempre)\s+([\w\s,]+)", "Obligatorio: {}"),
            (r"(?:prohibido|nunca)\s+([\w\s,]+)", "Prohibido: {}"),
        ]

        # v4.0: si hay tema_actual, solo buscar en intercambios del tema
        intercambios_a_buscar = (
            [ex for ex in recent if ex.topic == tema_actual] if tema_actual else recent
        )
        if not intercambios_a_buscar:
            intercambios_a_buscar = recent

        for ex in intercambios_a_buscar[-10:]:
            content = ex.director_msg.content.lower()
            for regex, template in patterns:
                for match in re.finditer(regex, content):
                    captured = match.group(1).strip()[:100]
                    if captured:
                        restrictions.append(template.format(captured))

        if not restrictions:
            # v7.5 F4 (D4): el placeholder hueco "No se identifican
            # restricciones explícitas..." está ELIMINADO. Cuando el regex
            # no atrapa nada Y no hay launcher (W3), se devuelve cadena
            # vacía (la sección se omite; el W3 la generará vía LLM si
            # procede). El marcador W3 previo está eliminado
            # (D4: sin regex/placeholder para tareas LLM).
            return ""

        # Deduplicar
        seen = set()
        unique = []
        for r in restrictions:
            if r not in seen:
                seen.add(r)
                unique.append(r)
        return "\n".join(f"- {r}" for r in unique[:8])

    def _build_a1(
        self,
        recent: list["Exchange"],
        tema_actual: str = "",
    ) -> str:
        """Sección A1: Qué estaba haciendo el agente (v4.0 truncado + v6.3 robusto).

        v6.3 F3: Mejoras de calidad:
        1. Filtra volcados externos: si el último intercambio real tiene
           > A1_VOLCADO_UMBRAL_CHARS chars (10K), se considera volcado de
           documentación externa (no actividad real) y se salta al anterior.
        2. Garantiza tema completo: toma TODOS los intercambios del tema
           activo (no solo el último), aplicando truncado inteligente si la
           suma supera ~16K chars.

        Args:
            recent: Lista de intercambios recientes.
            tema_actual: Tema activo (para filtrar intercambios del tema).
        """
        if not recent:
            return "Sin actividad reciente registrada."

        # v6.3 F3: filtrar volcados externos (> A1_VOLCADO_UMBRAL_CHARS)
        try:
            from contexto_zai.config import A1_VOLCADO_UMBRAL_CHARS
        except ImportError:
            A1_VOLCADO_UMBRAL_CHARS = 10000

        intercambios_sin_volcados = []
        for ex in recent:
            # v6.4 F2: verificar tanto director_msg como agent_msgs
            director_len = len(ex.director_msg.content)
            agent_max_len = max((len(msg.content) for msg in ex.agent_msgs), default=0)
            max_content_len = max(director_len, agent_max_len)
            if max_content_len > A1_VOLCADO_UMBRAL_CHARS:
                logger.info(
                    "v6.4 A1: saltando exchange %d (volcado externo %d chars > %d)",
                    ex.id, max_content_len, A1_VOLCADO_UMBRAL_CHARS,
                )
                continue
            intercambios_sin_volcados.append(ex)

        if not intercambios_sin_volcados:
            # Caso extremo: todos son volcados. Usar el último como fallback.
            intercambios_sin_volcados = recent[-1:]
            logger.warning("v6.3 A1: todos los intercambios son volcados, usando último como fallback")

        # v4.0: filtrar intercambios del tema activo (sobre los ya filtrados)
        if tema_actual:
            intercambios_tema = [ex for ex in intercambios_sin_volcados if ex.topic == tema_actual]
        else:
            intercambios_tema = intercambios_sin_volcados
        if not intercambios_tema:
            intercambios_tema = intercambios_sin_volcados

        # Construir el texto cronológico del tema activo
        # v6.4 F2: aplicar ContentCleaner al contenido del agente para parsear tool_calls
        from contexto_zai.processing.content_cleaner import ContentCleaner as _ContentCleaner
        _cleaner = _ContentCleaner()
        texto_tema_parts: list[str] = []
        for ex in intercambios_tema:
            texto_tema_parts.append(f"--- Exchange {ex.id} [{ex.datetime_str}] ---")
            texto_tema_parts.append(f"Director: {ex.director_msg.content}")
            for msg in ex.agent_msgs:
                # v6.4 F2: limpiar tool_calls del contenido del agente
                cleaned_content = _cleaner.format_message_content(msg.content, msg.role)
                texto_tema_parts.append(f"Agente: {cleaned_content}")
            texto_tema_parts.append("")

        texto_completo = "\n".join(texto_tema_parts)

        # Calcular límites en chars (regla 1 token ≈ 3.5 chars)
        max_textual_chars = int(ESTADO_TRUNCADO_TEXTUAL_TOKENS * 3.5)
        max_resumen_chars = int(ESTADO_TRUNCADO_RESUMEN_TOKENS * 3.5)

        # Si el texto completo cabe en el límite textual, no hace falta truncar
        if len(texto_completo) <= max_textual_chars:
            return (
                f"Última acción del agente (Exchange {recent[-1].id}, "
                f"tema='{tema_actual or recent[-1].topic}'):\n\n{texto_completo}"
            )

        # v4.0: truncado inteligente
        # 1. Texto textual: los últimos ~16K chars (lo más reciente al final)
        texto_textual = texto_completo[-max_textual_chars:]
        # Marcar que se truncó al inicio
        texto_textual = "[... contenido truncado al inicio ...]\n\n" + texto_textual

        # 2. Contenido truncado (lo que se excluyó del texto textual)
        contenido_truncado = texto_completo[:-max_textual_chars] if len(texto_completo) > max_textual_chars else ""

        # 3. Si hay launcher (ProcesadorIntercambios), pedir resumen del contenido truncado
        # F4 v4.2: usar ProcesadorIntercambios para preparar la tarea.
        # El resumen se aplica cuando el agente llama a CicloW3.collect_responses().
        resumen_texto = ""
        if self._launcher is not None and contenido_truncado:
            # Crear un exchange sintético con el contenido truncado
            from contexto_zai.models import Exchange as _Exchange, Message as _Message, MessageRole as _MessageRole
            exchange_sintetico = _Exchange(
                id=0,
                director_msg=_Message(
                    seq=0,
                    role=_MessageRole.USER,
                    timestamp=intercambios_tema[0].start_timestamp,
                    content=contenido_truncado[:int(ESTADO_TRUNCADO_RESUMEN_TOKENS * 3.5) * 3],
                ),
                agent_msgs=[],
                topic=tema_actual or "truncado",
                start_timestamp=intercambios_tema[0].start_timestamp,
                end_timestamp=intercambios_tema[0].end_timestamp,
            )
            try:
                self._launcher.procesar(
                    modo="RESUMEN_TRUNCADO",
                    intercambios=[exchange_sintetico],
                    context={"section": "A1", "tema_actual": tema_actual},
                    task_id_suffix="a1_resumen",
                )
            except Exception as e:
                logger.warning("F4: no se pudo preparar tarea A1 resumen: %s", e)

        # Ensamblar el resultado final
        header = (
            f"Última acción del agente (Exchange {recent[-1].id}, "
            f"tema='{tema_actual or recent[-1].topic}'):\n"
        )

        if resumen_texto:
            return (
                f"{header}"
                f"**Truncado inteligente:** texto textual reciente + resumen del contenido truncado.\n\n"
                f"## Texto textual (últimos ~{ESTADO_TRUNCADO_TEXTUAL_TOKENS} tokens)\n\n"
                f"{texto_textual}\n\n"
                f"## Resumen del contenido truncado (~{ESTADO_TRUNCADO_RESUMEN_TOKENS} tokens)\n\n"
                f"{resumen_texto}"
            )
        else:
            # Sin launcher: solo texto textual con aviso de truncado
            return (
                f"{header}\n{texto_textual}\n\n"
                f"... (contenido truncado, ver bloque temático para detalle)"
            )

    def _build_a2(self, recent: list["Exchange"]) -> str:
        """Sección A2: Entregables producidos.

        v6.0 A2: saltar intercambios virtuales (director_msg empieza con
        "Lee este link:") y cortar contenido de tool_calls en los mensajes
        del agente (buscar `{"type": "tool_calls"` y procesar solo el texto
        anterior a esa marca).
        """
        # Buscar menciones de archivos creados/modificados en mensajes del agente
        files: dict[str, str] = {}  # ruta -> contexto

        for ex in recent:
            # v6.0 A2: saltar virtuales
            if ex.director_msg.content.strip().startswith("Lee este link:"):
                continue
            if not ex.agent_msgs:
                continue
            for msg in ex.agent_msgs:
                # v6.0 A2: cortar tool_calls
                content = self._strip_tool_calls(msg.content)
                # v6.19 F2 (P2 conciliado): cortar bloques bash para que A2
                # no extraiga rutas dentro de bloques de código como entregables.
                content = self._strip_bash_blocks(content)
                for match in _FILE_PATH_PATTERN.finditer(content):
                    path = match.group(1)
                    if path not in files:
                        # Contexto: las 50 chars anteriores
                        start = max(0, match.start() - 50)
                        context = content[start:match.start()].strip()
                        files[path] = context[:80]

        if not files:
            return "No se identifican archivos entregados en intercambios recientes."

        lines: list[str] = []
        for path, ctx in list(files.items())[:15]:
            ctx_str = f" -- {ctx}" if ctx else ""
            lines.append(f"- `{path}`{ctx_str}")
        return "\n".join(lines)

    def _build_a3(self, recent: list["Exchange"]) -> str:
        """Sección A3: Errores abiertos (con detección precisa, no ingenua).

        v6.0 A3: saltar intercambios virtuales y cortar tool_calls (igual que A2).
        v6.19 F2 (P2 conciliado): cortar bloques bash igual que A2.
        v6.19 F3 (P3/P8 conciliados): marcar errores como históricos cuando
        el exchange donde aparecen tiene > 7 días de antigüedad respecto al
        último timestamp del workspace. Los RESUMENES de los bloques NO se
        censuran (preservan contenido histórico tal cual).

        v7.1 F6: si hay launcher, invocar al W3 (cascada + Crítico) para
        extraer errores reales con LLM en vez del regex. Si falla, caer
        al regex histórico (backward compatible). ``_ERROR_PATTERNS`` y
        ``_ERROR_REGEX`` se preservan como fallback.
        """
        # v7.1 F6: rama W3 si hay launcher coordinado.
        if self._launcher is not None and recent:
            try:
                from contexto_zai.pipeline_w3 import CicloW3, PROMPT_A3_ERRORES
                recent_a3 = recent[-15:] if len(recent) > 15 else recent
                intercambios_str = "\n\n".join(
                    f"[Exchange {ex.id}] [Director]: {ex.director_msg.content[:1500]}\n"
                    f"[Agente]: {ex.agent_msgs[-1].content[:1500] if ex.agent_msgs else ''}"
                    for ex in recent_a3
                )
                prompt_final = PROMPT_A3_ERRORES.format(intercambios=intercambios_str)
                return CicloW3.ejecutar_subagente_generacion(
                    prompt=prompt_final,
                    contexto={
                        "workspace_dir": str(self._workspace_dir) if self._workspace_dir else "",
                    },
                    tipo_validador="a3",
                    llm=getattr(self, "_llm", None),
                )
            except Exception as e:
                logger.warning("v7.1 F6 A3: invocación W3 falló, cayendo a regex: %s", e)
                # Caer al regex histórico (código existente abajo)

        # v6.19 F3: calcular timestamp del workspace para detectar históricos.
        workspace_ts = self._obtener_timestamp_workspace()
        historico_umbral_seg = 7 * 24 * 3600  # 7 días en segundos

        # Estructura: (descripcion, contexto, es_historico, fecha_iso)
        errors: list[tuple[str, str, bool, str]] = []

        for ex in recent:
            # v6.0 A3: saltar virtuales
            if ex.director_msg.content.strip().startswith("Lee este link:"):
                continue
            if not ex.agent_msgs:
                continue
            # v6.19 F3: timestamp del exchange para marcar históricos
            ex_ts = getattr(ex, "start_timestamp", None) or 0.0
            es_historico = False
            fecha_iso = ""
            if ex_ts and workspace_ts:
                antiguedad_seg = workspace_ts - ex_ts
                es_historico = antiguedad_seg > historico_umbral_seg
                # Formatear fecha para mostrarla en A3
                from datetime import datetime as _dt, timezone as _tz
                try:
                    fecha_iso = _dt.fromtimestamp(ex_ts, tz=_tz.utc).strftime("%Y-%m-%d")
                except (ValueError, OSError, OverflowError):
                    fecha_iso = ""
            for msg in ex.agent_msgs:
                # v6.0 A3: cortar tool_calls
                content = self._strip_tool_calls(msg.content)
                # v6.19 F2 (P2): cortar bloques bash igual que A2
                content = self._strip_bash_blocks(content)
                for match in _ERROR_REGEX.finditer(content):
                    # Contexto: las 100 chars posteriores
                    start = match.start()
                    context = content[start:start + 200].strip()
                    # Tomar las 50 chars anteriores como prefijo
                    prefix_start = max(0, start - 50)
                    prefix = content[prefix_start:start].strip()
                    error_text = match.group(0)
                    errors.append((error_text, f"{prefix} ... {context}", es_historico, fecha_iso))

        if not errors:
            # v7.5 F4 (D4): el placeholder hueco "No se identifican
            # errores abiertos..." está ELIMINADO. Cuando el regex no
            # atrapa nada Y no hay launcher (W3), se devuelve cadena
            # vacía (la sección se omite; el W3 la generará vía LLM si
            # procede). El marcador W3 previo está eliminado
            # (D4: sin regex/placeholder para tareas LLM).
            return ""

        # Deduplicar por texto de error (preservando la primera ocurrencia)
        seen = set()
        unique: list[tuple[str, str, bool, str]] = []
        for err, ctx, es_hist, fecha in errors:
            if err not in seen:
                seen.add(err)
                unique.append((err, ctx, es_hist, fecha))

        lines: list[str] = []
        for err, ctx, es_hist, fecha in unique[:8]:
            # v6.19 F3 (P3): marcar como histórico cuando corresponda
            marca = f" [histórico {fecha}]" if es_hist and fecha else ""
            lines.append(f"- **{err}**{marca}")
            lines.append(f"  Contexto: {ctx[:200]}")
        return "\n".join(lines)

    def _obtener_timestamp_workspace(self) -> float:
        """v6.19 F3 (P3/P8): obtiene el timestamp más reciente del workspace.

        Lee ``_metadata.json["ultimo_timestamp"]`` del workspace y lo devuelve
        como float. Si no existe o falla, devuelve el timestamp actual (ahora)
        para que la comparación de antigüedad no marque todo como histórico.
        """
        if not self._workspace_dir:
            import time as _time
            return _time.time()
        meta_path = self._workspace_dir / "_metadata.json"
        if not meta_path.exists():
            import time as _time
            return _time.time()
        try:
            import json as _json
            meta = _json.loads(meta_path.read_text(encoding="utf-8"))
            ts = meta.get("ultimo_timestamp", 0.0)
            if isinstance(ts, (int, float)) and ts > 0:
                return float(ts)
        except Exception:
            pass
        import time as _time
        return _time.time()

    def _tema_activo_por_timestamp(self, ws) -> str:
        """v7.2 F4 (item 10): identifica el tema activo por ``ultimo_timestamp``.

        Lee ``_metadata.json["tema_a_archivo"]`` e itera por cada tema. Para
        cada tema, lee los ``bloque_*.md`` que lista y obtiene el
        ``end_timestamp`` del bloque (parseado del header ``# Bloque
        cronológico -- [start_ts..end_ts]`` si existe; si no, del último
        exchange del bloque).

        El tema activo es el cuyo archivo contiene el bloque físico más
        reciente (mayor ``end_timestamp``). Esto sustituye el fallback
        ``list(tema_a_archivo.keys())[0]`` (v6.4) que devolvía el primer
        tema alfabéticamente, NO el del bloque más reciente.

        Si no puede determinar el tema activo (sin metadata, sin bloques
        físicos, sin timestamps), devuelve ``""`` — el llamador cae al
        mensaje "Síntesis no disponible".

        Args:
            ws: ``Path`` del workspace (donde están ``_metadata.json`` y
                los ``bloque_*.md``).

        Returns:
            Nombre del tema activo, o ``""`` si no puede determinarlo.
        """
        if not ws or not ws.exists():
            return ""
        meta_path = ws / "_metadata.json"
        if not meta_path.exists():
            return ""
        try:
            import json as _json_tat
            meta = _json_tat.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            return ""
        tema_a_archivo = meta.get("tema_a_archivo", {}) or {}
        if not tema_a_archivo:
            return ""

        import re as _re_tat
        # Para cada tema, calcular el máximo ``end_timestamp`` entre sus
        # archivos ``bloque_*.md`` físicos. El header del bloque cronológico
        # incluye ``[start_ts..end_ts]`` (timestamps Unix). Si el header no
        # tiene timestamps, caer a ``0`` (el tema no aporta info temporal).
        tema_a_max_ts: dict = {}
        for tema, archivos in tema_a_archivo.items():
            if isinstance(archivos, str):
                archivos = [archivos]
            max_ts_tema = 0.0
            for nombre in archivos:
                bloque_path = ws / nombre
                if not bloque_path.exists():
                    continue
                try:
                    content = bloque_path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                # Buscar el header ``# Bloque cronológico -- [start..end]``
                # o cualquier patrón ``end=12345.67`` o ``end_timestamp=12345``.
                first_block = content.split("\n\n---\n\n", 1)[0]
                # Header del bloque (primera línea o primeras 5 líneas).
                head_lines = first_block.split("\n", 5)
                head_text = "\n".join(head_lines)
                # Patrón cronológico: ``[1234.56..7890.12]``.
                m_ts = _re_tat.search(
                    r"\[(\d+(?:\.\d+)?)\.\.\s*(\d+(?:\.\d+)?)\]",
                    head_text,
                )
                if m_ts:
                    try:
                        end_ts = float(m_ts.group(2))
                        if end_ts > max_ts_tema:
                            max_ts_tema = end_ts
                    except ValueError:
                        pass
                # Patrón alternativo: ``end_timestamp=12345`` o ``end=12345``.
                m_end = _re_tat.search(
                    r"(?:end|end_timestamp)\s*[=:]\s*(\d+(?:\.\d+)?)",
                    head_text,
                )
                if m_end:
                    try:
                        end_ts = float(m_end.group(1))
                        if end_ts > max_ts_tema:
                            max_ts_tema = end_ts
                    except ValueError:
                        pass
            tema_a_max_ts[tema] = max_ts_tema

        if not tema_a_max_ts:
            return ""
        # El tema activo es el de mayor ``max_ts``. Si hay empate (todos 0),
        # se devuelve el primero encontrado (mejor esfuerzo).
        tema_activo = max(tema_a_max_ts.items(), key=lambda kv: kv[1])[0]
        return tema_activo or ""

    @staticmethod
    def _strip_tool_calls(content: str) -> str:
        """v6.0 → v7.0 F5: corta contenido de tool_calls en un mensaje.

        Busca la marca `{"type": "tool_calls"` y devuelve solo el texto
        anterior a esa marca. Si no la encuentra, devuelve el contenido
        original. Esto evita que A2/A3 detecten rutas o errores falsos en
        el JSON serializado de tool_calls.

        v7.0 F5: cobertura ampliada. Antes de v7.0, solo probaba 2 variantes
        del marker: ``{"type": "tool_calls"`` (con espacios) y ``{"type":"tool_calls"``
        (sin espacios). Fallaba con JSON compacto donde el campo ``type`` no
        aparece primero (por ejemplo: ``{"id":"...","type":"tool_calls",...}``).
        Ahora usa regex que cubre cualquier orden de claves.
        """
        if not content:
            return content
        import re as _re
        # v7.0 F5: regex que encuentra el primer objeto JSON que contiene
        # "type":"tool_calls" en cualquier posición de las claves.
        # Cubre: {"type": "tool_calls", ...}, {"type":"tool_calls",...},
        # {"id":"...","type":"tool_calls",...}, etc.
        pattern = _re.compile(
            r'\{[^{}]*"type"\s*:\s*"tool_calls"[^{}]*\}',
            _re.DOTALL,
        )
        match = pattern.search(content)
        if match:
            return content[:match.start()].rstrip()
        # Fallback: si el JSON está truncado (no cierra llaves), buscar la
        # primera ocurrencia de "type":"tool_calls" y cortar ahí.
        idx_simple = content.find('"type":"tool_calls"')
        if idx_simple == -1:
            idx_simple = content.find('"type": "tool_calls"')
        if idx_simple == -1:
            return content
        # Retroceder hasta la llave de apertura más cercana.
        brace_idx = content.rfind("{", 0, idx_simple)
        if brace_idx == -1:
            brace_idx = idx_simple
        return content[:brace_idx].rstrip()

    @staticmethod
    def _strip_bash_blocks(content: str) -> str:
        """v6.19 F2 → v7.0 F5: corta bloques de código bash de un mensaje.

        Elimina todo el contenido entre ` ```bash ` y ` ``` ` (o ```` ```bash ````
        sin lenguaje) para que A2/A3 no detecten rutas ni errores falsos en
        bloques de código. Mantiene el texto natural del agente (fuera de
        bloques de código) intacto.

        v7.0 F5: el regex ``_FILE_PATH_PATTERN`` ya fue reescrito para NO
        capturar comillas, llaves, paréntesis ni corchetes como parte del
        path. Esto elimina la necesidad de sustituir paths inline por un
        placeholder ``__PATH__`` (que era un placeholder en la lógica de
        parsing, prohibido por el baremo del Gauntlet v7.0).

        Si un path aparece en texto natural (fuera de un bloque cercado),
        el regex lo captura correctamente SIN puntuación Python pegada. Eso
        es lo que se quiere: que A2 liste los paths reales que el agente
        mencionó, sin falsos positivos de puntuación.

        Aplicación encadenada con ``_strip_tool_calls``: primero se corta
        tool_calls, después se cortan los bloques bash, después se aplican
        los regex de detección.
        """
        if not content:
            return content
        import re as _re
        # Quitar bloques cercados con triple backtick.
        pattern = _re.compile(
            r"```(?:bash|sh|shell|python|python3|py|cmd|powershell|ps1|js|javascript|ts|typescript)?\s*\n.*?```",
            _re.DOTALL | _re.IGNORECASE,
        )
        return pattern.sub("", content)

    def _build_a4(
        self,
        recent: list["Exchange"],
        tema_actual: str,
    ) -> str:
        """Sección A4: Siguiente paso lógico (v4.0).

        Analiza los últimos intercambios para detectar qué quedó pendiente,
        en vez de repetir "continuar con la instrucción del Director".

        v7.1 F6: si hay launcher, invocar al W3 (cascada + Crítico) para
        derivar el siguiente paso con LLM en vez de las heurísticas. Si
        falla, caer a las heurísticas existentes (backward compatible).
        ``_PALABRAS_PENDIENTE`` se preserva como fallback.

        Args:
            recent: Lista de intercambios recientes.
            tema_actual: Tema activo.
        """
        # v7.1 F6: rama W3 si hay launcher coordinado y hay intercambios.
        if self._launcher is not None and recent:
            try:
                from contexto_zai.pipeline_w3 import CicloW3, PROMPT_A4_INSTRUCCIONES
                recent_a4 = recent[-10:] if len(recent) > 10 else recent
                intercambios_str = "\n\n".join(
                    f"[Exchange {ex.id}] [Director]: {ex.director_msg.content[:2000]}\n"
                    f"[Agente]: {ex.agent_msgs[-1].content[:1500] if ex.agent_msgs else ''}"
                    for ex in recent_a4
                )
                prompt_final = PROMPT_A4_INSTRUCCIONES.format(
                    tema=tema_actual or "(sin tema activo)",
                    intercambios=intercambios_str,
                )
                return CicloW3.ejecutar_subagente_generacion(
                    prompt=prompt_final,
                    contexto={
                        "tema": tema_actual,
                        "workspace_dir": str(self._workspace_dir) if self._workspace_dir else "",
                    },
                    tipo_validador="a4",
                    llm=getattr(self, "_llm", None),
                )
            except Exception as e:
                logger.warning("v7.1 F6 A4: invocación W3 falló, cayendo a heurísticas: %s", e)
                # Caer a las heurísticas existentes (código abajo)

        if not recent:
            return "Sin intercambios recientes para analizar."

        ultimo = recent[-1]
        director_msg = ultimo.director_msg.content.strip()

        # Caso 1: el último mensaje del Director es una pregunta
        if "?" in director_msg:
            # Extraer la pregunta (primera línea con ?)
            for line in director_msg.split("\n"):
                if "?" in line:
                    q = line.strip()[:200]
                    if q and not q.startswith("http"):
                        return (
                            f"Responder la pregunta del Director del último intercambio "
                            f"(Exchange {ultimo.id}, tema='{tema_actual}'):\n"
                            f"> {q}"
                        )
            return (
                f"Responder la pregunta del Director del último intercambio "
                f"(Exchange {ultimo.id}, tema='{tema_actual}')."
            )

        # Caso 2: el último mensaje del Director es una instrucción
        # v4.0: buscar si el agente ya respondió
        if not ultimo.agent_msgs:
            # El agente todavía no respondió → siguiente paso es ejecutar la instrucción
            return (
                f"Ejecutar la instrucción del Director del último intercambio "
                f"(Exchange {ultimo.id}, tema='{tema_actual}')."
            )

        # El agente ya respondió. Analizar si la respuesta indica que algo quedó pendiente.
        ultima_respuesta = ultimo.agent_msgs[-1].content.lower()

        # Buscar palabras que indican tarea pendiente en la respuesta del agente
        for palabra in _PALABRAS_PENDIENTE:
            if palabra in ultima_respuesta:
                # Extraer la línea que contiene la palabra
                for line in ultimo.agent_msgs[-1].content.split("\n"):
                    if palabra in line.lower():
                        return (
                            f"Continuar con la tarea pendiente detectada en el último "
                            f"intercambio (Exchange {ultimo.id}, tema='{tema_actual}'):\n"
                            f"> {line.strip()[:200]}"
                        )

        # Caso 3: el agente respondió sin indicar pendientes
        # Verificar si el Director confirmó o pidió algo nuevo en el penúltimo intercambio
        if len(recent) >= 2:
            penultimo = recent[-2]
            if not penultimo.agent_msgs:
                # v7.5 F4 (D4): placeholder hueco eliminado — se devuelve
                # cadena vacía (la sección se omite; el W3 la generará vía
                # LLM si procede). El marcador W3 previo está eliminado
                # (D4: sin regex/placeholder para tareas LLM).
                return ""

        # Caso default
        # v7.5 F4 (D4): placeholder hueco "El agente respondió al
        # último intercambio..." eliminado — cadena vacía en su lugar
        # (D4: sin regex/placeholder para tareas LLM).
        return ""

    # -- Ensamblado y truncado --------------------------------------

    def _assemble(
        self,
        chat_label: str,
        tema_actual: str,
        d1: str, d4: str,
        a1: str, a2: str, a3: str, a4: str,
        g0_a: str = "", g0_b: str = "", g1: str = "",
    ) -> str:
        """Ensambla las secciones en el contenido final (v4.3).

        v4.3: añade las secciones G0.A (objetivo), G0.B (síntesis placeholder),
        G1 (guía de uso) al inicio del archivo, antes de las operativas.
        Si las secciones G0/G1 están vacías (no se pasó workspace_dir),
        se omite la cabecera de "Visión general y guía" y el archivo queda
        con el formato v4.0 (solo D1, D4, A1, A2, A3, A4).
        """
        # v4.3: bloque de visión general + guía (solo si hay contenido)
        bloques_g = ""
        if g0_a or g0_b or g1:
            bloques_g = f"""
---

## G0.A — Objetivo del proyecto

{g0_a or '_Ver 03_objetivo_proyecto.md (G0.B — Norte del proyecto)._'}

## G0.B — Síntesis del contexto disponible

{g0_b or '_Síntesis del contexto no disponible. Ejecuta `pipeline.collect_responses()` para generarla._'}

## G1 — Cómo usar este contexto

{g1}

---

"""

        # v6.19 F1 (P1 conciliado): cabecera con chat_id del chat actual si
        # está disponible; si no, fallback a chat_label (nombre legible).
        cabecera_estado = self._chat_id if self._chat_id else chat_label

        return f"""# Estado Actual -- {cabecera_estado}

**Tema activo:** **{tema_actual}**
{bloques_g}
## Sección D1 -- Última instrucción del Director

{d1}

## Sección D4 -- Restricciones y preferencias activas del tema

{d4}

---

## Sección A1 -- Qué estaba haciendo el agente

{a1}

## Sección A2 -- Entregables producidos

{a2}

## Sección A3 -- Errores abiertos

{a3}

## Sección A4 -- Siguiente paso lógico

{a4}

## Sección A5 -- Autonomía del agente CZAI frente al daemon (v6.19 F6)

**Regla de autonomía:** si ``_daemon_status.json`` dice ``status=waiting_for_agent``,
el agente CZAI debe ejecutar las ``pending_tasks`` de ``_pending_tasks.json``
**automáticamente, sin pedir permiso al Director**. La instrucción «sólo puedes
actuar según el proceso te lo pida» significa: actuar cuando el proceso lo pida,
no esperar a que el Director lo confirme.

**Flujo automático:**
1. Leer ``_pending_tasks.json`` del workspace.
2. Para cada ``task``, lanzar un subagente (vía Task tool) que la ejecute.
3. Cuando todos los subagentes terminen, llamar ``POST /collect-responses`` al
   daemon (puerto 8088) con ``{{"workspace_dir": "<ruta>"}}``.
4. El daemon integra respuestas (``collect_responses``), verifica bloques
   incompletos y, si todos completos, ejecuta P16+P18+P19 y pone ``status=done``.
5. Si el daemon responde ``needs_agent_action=True`` otra vez, repetir desde
   paso 1 (hay más pending_tasks).
"""

    # -- v4.3: Secciones nuevas G0.A, G0.B, G1 ----------------------

    def _build_g0_a(self) -> str:
        """v4.3 → v7.2 F4 (item 10): Sección G0.A — espejo de la sección
        G0.A del ``03_objetivo_proyecto.md``.

        Lee ``03_objetivo_proyecto.md`` del workspace y extrae **solo la
        sección ``## G0.A``** (desde el marcador ``## G0.A`` hasta el
        siguiente ``## G0.B`` o ``## G0.C`` o fin de archivo). El espejo
        es de la sección, NO del archivo entero (v7.2 corrige el bug v4.3
        que devolvía todo el 03 como G0.A — cuando 03 tiene las 4
        secciones, G0.A en 00 incluía también G0.B/G0.C/procedimiento).

        Si el 03 no existe, devuelve ``""`` (cadena vacía) — la
        auditoría (F5) detecta la carencia y encola ``pending_task`` con
        ``tipo="objetivo_proyecto"``. Si el 03 existe pero no contiene el
        marcador ``## G0.A``, también devuelve ``""`` (la auditoría
        detecta que falta la sección).

        Antes (v4.3-v7.1): ``return objetivo_path.read_text(...).strip()``
        — devolvía TODO el 03 como G0.A. v7.2 F4 extrae solo la sección.
        """
        if not self._workspace_dir:
            return ""
        objetivo_path = self._workspace_dir / "03_objetivo_proyecto.md"
        if not objetivo_path.exists():
            logger.info("D9: 03_objetivo_proyecto.md no existe — el subproceso de archivos lo creará")
            return ""
        try:
            contenido = objetivo_path.read_text(encoding="utf-8")
        except Exception as e:
            logger.warning("G0.A: no se pudo leer 03_objetivo_proyecto.md: %s", e)
            return ""

        # v7.2 F4 (item 10): extraer solo la sección ``## G0.A`` hasta el
        # siguiente ``## G0.B`` (o ``## G0.C`` o ``## Procedimiento`` o
        # fin de archivo si no hay más secciones).
        import re as _re_g0a
        # Localizar el inicio de la sección G0.A.
        # Patrón: línea que empieza con ``## G0.A`` (con espacios opcionales).
        match_inicio = _re_g0a.search(r"(?m)^##\s*G0\.A\b", contenido)
        if not match_inicio:
            logger.warning(
                "v7.2 F4: 03_objetivo_proyecto.md no contiene la sección '## G0.A' — "
                "G0.A en 00 queda vacía (la auditoría la detectará como carencia)."
            )
            return ""
        # Localizar el fin: el siguiente marcador ``## G0.B``, ``## G0.C``,
        # ``## Procedimiento`` o fin de archivo.
        inicio = match_inicio.start()
        match_fin = _re_g0a.search(
            r"(?m)^##\s*(?:G0\.B|G0\.C|Procedimiento)\b",
            contenido[inicio + 1:],
        )
        if match_fin:
            fin = inicio + 1 + match_fin.start()
            seccion_g0a = contenido[inicio:fin]
        else:
            # Sin siguiente sección: G0.A va hasta el final del archivo.
            seccion_g0a = contenido[inicio:]
        return seccion_g0a.strip()

    def _asegurar_objetivo_proyecto(self) -> None:
        """v4.3 (F5) → v6.19 F4 (P4 conciliado): Crea ``03_objetivo_proyecto.md``.

        v6.19 F4 (P4 conciliado): la fuente de identidad del proyecto pasa
        de ``estrategia/agent-context/proyecto.md`` (que antes era específico
        por proyecto pero ahora es compartido por toda la estrategia) al
        **worklog canónico del proyecto** (``/home/z/my-project/worklog.md``).

        Estructura del archivo generado (4 secciones):
        - **Título:** del worklog (``proyecto contexto_zai`` → «Objetivo del
          Proyecto — Contexto Z.ai»).
        - **G0.A (quién eres):** agente (cabecera del worklog), modelo
          (leído por código desde ``ZaiLLM`` — sin placeholder), Director +
          email (leídos por código desde ``ZaiAuth`` — sin placeholder), ruta
          sandbox. Si algún dato no está disponible, la sección queda vacía y
          se emite ``pending_task`` con bundle D9 (v7.5.2 F1).
        - **G0.B (norte del proyecto):** de las entradas de sesión del
          worklog (tarea + qué se hizo).
        - **G0.C (qué te pasó y cómo recuperarte):**
          - **Acta de nacimiento:** primer exchange cronológico del proyecto
            (leído por código del bloque más antiguo por período — sin
            placeholder). Si no se puede determinar, la sección queda vacía.
          - **Evolución:** de las entradas de sesión del worklog.
          - **Cómo recuperarte:** procedimiento fijo (lee 03, lee 00, lee 01,
            lanza subagente, lee 02).

        Aplica una cascada de dos fuentes para derivar el contenido inicial:

        - **Caso A (worklog canónico):** lee ``/home/z/my-project/worklog.md``
          y construye las secciones G0.A, G0.B y G0.C (evolución) con su
          contenido.
        - **Caso B (bloques):** si el worklog no está disponible, lee
          ``_metadata.json["tema_a_archivo"]`` y construye un objetivo
          tentativo con los temas más representativos.
        - **Caso C (sin fuentes):** si no hay ni worklog ni bloques, escribe
          un contenido mínimo pidiendo al Director que lo declare.

        Si el archivo ya existe, NO se sobrescribe (la cascada solo se
        ejecuta la primera vez). El archivo se genera **una sola vez** en
        el contexto del chat, ya que no cambia.
        """
        if not self._workspace_dir:
            return
        objetivo_path = self._workspace_dir / "03_objetivo_proyecto.md"
        if objetivo_path.exists():
            return  # No sobrescribir si ya existe (v6.19: una sola vez)

        # Localizar el workspace raíz del proyecto (donde está el worklog canónico)
        from contexto_zai.config import WORKSPACE_ROOT as _PROJECT_ROOT

        contenido_objetivo = self._extraer_objetivo_de_worklog(_PROJECT_ROOT)
        if not contenido_objetivo:
            contenido_objetivo = self._extraer_objetivo_de_bloques()
        if not contenido_objetivo:
            contenido_objetivo = ("Proyecto sin objetivo declarado. "
                                  "Edita este archivo para declararlo.")

        try:
            objetivo_path.parent.mkdir(parents=True, exist_ok=True)
            objetivo_path.write_text(contenido_objetivo, encoding="utf-8")
            logger.info("v6.19 F4: 03_objetivo_proyecto.md creado (%d chars) "
                        "desde worklog canónico", len(contenido_objetivo))
        except Exception as e:
            logger.warning("v6.19 F4: no se pudo crear 03_objetivo_proyecto.md: %s", e)

    @staticmethod
    def _extraer_objetivo_de_worklog(project_root: Path) -> Optional[str]:
        """v6.19 F4 (P4 conciliado): Caso A — extrae el objetivo del worklog canónico.

        Lee ``/home/z/my-project/worklog.md`` (worklog canónico del proyecto)
        y construye el contenido completo del ``03_objetivo_proyecto.md`` con
        las 4 secciones (título + G0.A + G0.B + G0.C).

        - **Título:** parsea la cabecera del worklog (línea
          ``WORKLOG DEL AGENTE <AGENTE> — proyecto <proyecto>``).
        - **G0.A (quién eres):** agente (de la cabecera del worklog),
          modelo (leído por código desde ``ZaiLLM`` — sin placeholder),
          Director + email (leídos por código desde ``ZaiAuth`` — sin
          placeholder; si no se pueden extraer del worklog o del
          ``ZaiAuth``, las secciones quedan vacías), ruta sandbox
          (constante).
        - **G0.B (norte):** de las entradas de sesión del worklog (primeras
          3 sesiones: tarea + qué se hizo).
        - **G0.C (cómo recuperarte):** acta de nacimiento como primer
          exchange cronológico del proyecto (leído por código del bloque
          más antiguo por período — sin placeholder), evolución (resumen
          de las sesiones), procedimiento fijo de recuperación.

        Devuelve ``None`` si el worklog no existe o no se puede parsear la
        cabecera (agente + proyecto).
        """
        if not project_root:
            return None
        worklog_path = project_root / "worklog.md"
        if not worklog_path.exists():
            return None
        try:
            contenido = worklog_path.read_text(encoding="utf-8")
        except Exception:
            return None

        # Parsear la cabecera del worklog para obtener agente y proyecto.
        # La cabecera es: ``WORKLOG DEL AGENTE <AGENTE> — proyecto <proyecto>``
        # (entre comentarios HTML en las primeras 15 líneas).
        agente = ""
        proyecto = ""
        for line in contenido.splitlines()[:30]:
            line_lower = line.lower()
            if "worklog del agente" in line_lower and "proyecto" in line_lower:
                # Extraer agente: texto entre "AGENTE " y "—"
                import re as _re
                m_agente = _re.search(
                    r"AGENTE\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]+)", line, _re.IGNORECASE
                )
                if m_agente:
                    agente = m_agente.group(1).strip()
                # Extraer proyecto: texto entre "proyecto " y "║" o fin de línea
                m_proy = _re.search(
                    r"proyecto\s+([a-záéíóúñ_0-9]+)", line, _re.IGNORECASE
                )
                if m_proy:
                    proyecto = m_proy.group(1).strip()
                break
        if not agente or not proyecto:
            return None

        # Normalizar nombres: agente en mayúsculas, proyecto en minúsculas.
        agente_upper = agente.upper()
        proyecto_title = proyecto.replace("_", " ").title()
        proyecto_lower = proyecto.lower()

        # v7.5.2 F1 (D4): Director + email por código (sin placeholder).
        # Se leen del ``ZaiAuth`` (vía PlatformAuth). Si no están
        # disponibles, las secciones quedan vacías (NO se emiten
        # marcadores de doble guión bajo para Director ni Email).
        director_nombre = ""
        email_director = ""
        try:
            from contexto_zai.platforms.zai.zai_auth import ZaiAuth as _ZaiAuth_wl
            _auth_wl = _ZaiAuth_wl()
            email_director = _auth_wl.get_email() or ""
            if email_director and "@" in email_director and "guest" not in email_director.lower():
                _nombre_part = email_director.split("@")[0]
                director_nombre = _nombre_part.replace(".", " ").replace("_", " ").replace("-", " ").title()
        except Exception as _e:
            logger.warning(
                "v7.5.2 F1 (D4): no se pudo leer email/director del ZaiAuth "
                "en _extraer_objetivo_de_worklog: %s. Secciones quedan vacías.", _e,
            )

        # v7.5.2 F1 (D4): modelo por código (sin placeholder).
        modelo_agente = ""
        try:
            from contexto_zai.platforms.zai.zai_llm import ZaiLLM as _ZaiLLM_wl
            _llm_wl = _ZaiLLM_wl()
            modelo_agente = _llm_wl.get_default_model_heavy() or ""
        except Exception as _e:
            logger.warning(
                "v7.5.2 F1 (D4): no se pudo leer modelo del ZaiLLM en "
                "_extraer_objetivo_de_worklog: %s. Sección modelo queda vacía.", _e,
            )

        # G0.B (norte del proyecto): extraer las primeras 3 sesiones del
        # worklog (tarea + qué se hizo).
        sesiones_str = EstadoGenerator._extraer_sesiones_worklog(contenido, max_sesiones=3)

        # G0.C (evolución): extraer todas las sesiones (fecha + tarea corta).
        evolucion_str = EstadoGenerator._extraer_evolucion_worklog(contenido, max_sesiones=10)

        # G0.C (acta de nacimiento): v7.5.2 F1 (D4) — primer exchange
        # cronológico del proyecto, leído por código del bloque más antiguo
        # por período. Si no se puede determinar, la sección queda vacía
        # (NO se emite marcador de doble guión bajo para Acta de Nacimiento).
        acta_nacimiento = ""
        try:
            import re as _re_acta_wl
            _bloques = sorted(self._workspace_dir.glob("bloque_*.md")) if self._workspace_dir else []
            if _bloques:
                _bloque_mas_antiguo = None
                _fecha_mas_antigua = None
                for _b in _bloques:
                    _content_b = _b.read_text(encoding="utf-8", errors="ignore")[:1500]
                    _m = _re_acta_wl.search(
                        r"\*\*Per[ií]odo:\*\*\s*(\d{4}-\d{2}-\d{2})", _content_b,
                    )
                    if _m:
                        _fecha = _m.group(1)
                        if _fecha_mas_antigua is None or _fecha < _fecha_mas_antigua:
                            _fecha_mas_antigua = _fecha
                            _bloque_mas_antiguo = _b
                if _bloque_mas_antiguo is None:
                    _bloque_mas_antiguo = _bloques[-1]
                _bloque_content = _bloque_mas_antiguo.read_text(encoding="utf-8")
                _match_director = _re_acta_wl.search(
                    r"### Director:\s*\n(.+?)(?=\n###|\n##|\Z)",
                    _bloque_content, _re_acta_wl.DOTALL,
                )
                if _match_director:
                    acta_nacimiento = _match_director.group(1).strip()[:500]
        except Exception as _e:
            logger.warning(
                "v7.5.2 F1 (D4): no se pudo leer acta de nacimiento en "
                "_extraer_objetivo_de_worklog: %s. Sección acta queda vacía.", _e,
            )

        # G0.C (cómo recuperarte): procedimiento fijo.
        como_recuperarse = (
            "**Cómo recuperarte si perdiste contexto:**\n\n"
            "1. **Leé este archivo** (``03_objetivo_proyecto.md``) — te dice "
            "quién sos y a qué venís.\n"
            "2. **Leé ``00_estado_actual.md``** — dónde quedaste, qué estabas "
            "haciendo, qué errores tenés abiertos y cuál es el siguiente paso "
            "lógico.\n"
            "3. **Leé ``01_indice_recuperacion.md``** — para saber en qué "
            "bloque está cada tema que necesitás consultar.\n"
            "4. Si necesitás profundizar en un tema, lanzá un subagente con "
            "una pregunta concreta sobre ese bloque (ver el mapeo en el "
            "índice).\n"
            "5. Las decisiones explicitadas por el Director viven en "
            "``02_decisiones_clave.md``."
        )

        # G0.A (quién eres). v7.5.2 F1 (D4): datos por código (sin
        # placeholders __*__). Si un dato falta, la sección queda vacía.
        g0_a = (
            f"Sos un agente Z.ai (modelo {modelo_agente}) que el Director "
            f"**{director_nombre}** (``{email_director}``) está "
            f"construyendo como parte de una estrategia mayor de trabajo "
            f"con proyectos informáticos. Tu nombre interno en esta fase "
            f"es **{agente_upper}** ({proyecto_title}). Trabajás en un "
            f"sandbox de Z.ai en la ruta ``/home/z/my-project/`` "
            f"(Next.js + Bun + Python venv)."
        )

        # G0.B (norte del proyecto).
        g0_b = (
            f"**Norte del proyecto ``{proyecto_lower}``:**\n\n"
            f"{sesiones_str}"
        )

        # G0.C (qué te pasó y cómo recuperarte).
        g0_c = (
            f"{acta_nacimiento}\n\n"
            f"**Evolución del proyecto (resumen de sesiones del worklog):**\n\n"
            f"{evolucion_str}\n\n"
            f"{como_recuperarse}"
        )

        # Título + secciones.
        return (
            f"# Objetivo del Proyecto — {proyecto_title}\n\n"
            f"## G0.A — Quién eres\n\n"
            f"{g0_a}\n\n"
            f"## G0.B — Norte del proyecto\n\n"
            f"{g0_b}\n\n"
            f"## G0.C — Qué te pasó y cómo recuperarte\n\n"
            f"{g0_c}\n"
        )

    @staticmethod
    def _extraer_sesiones_worklog(contenido: str, max_sesiones: int = 3) -> str:
        """v6.19 F4: extrae las primeras ``max_sesiones`` sesiones del worklog.

        Cada sesión tiene el formato:
        ``### YYYY-MM-DD — Sesión N — <Agente>``
        seguido de ``- **Tarea:** ...`` y ``- **Qué se hizo:** ...``.

        Devuelve un string con la tarea y el qué se hizo de cada sesión,
        separados por líneas en blanco.
        """
        if not contenido:
            return ""
        import re as _re
        # Patrón: cabecera de sesión.
        pattern_sesion = _re.compile(
            r"^###\s+(\d{4}-\d{2}-\d{2})\s+—\s+Sesión\s+(\S+)\s+—\s+(.+?)$",
            _re.MULTILINE,
        )
        sesiones = []
        for m in pattern_sesion.finditer(contenido):
            if len(sesiones) >= max_sesiones:
                break
            fecha = m.group(1)
            sesion_n = m.group(2)
            agente = m.group(3).strip()
            # Buscar la tarea en las siguientes líneas (siguiente bloque).
            start = m.end()
            end = contenido.find("\n###", start)
            if end == -1:
                end = len(contenido)
            bloque = contenido[start:end]
            # Extraer ``- **Tarea:** ...``
            m_tarea = _re.search(
                r"-\s*\*\*Tarea:\*\*\s*(.+?)(?:\n|$)",
                bloque, _re.DOTALL,
            )
            tarea = m_tarea.group(1).strip() if m_tarea else "(sin tarea)"
            # Truncar a 200 chars para mantener el archivo legible.
            if len(tarea) > 200:
                tarea = tarea[:197] + "..."
            sesiones.append(f"- **Sesión {sesion_n} ({fecha}):** {tarea}")
        return "\n".join(sesiones) if sesiones else "(sin sesiones registradas)"

    @staticmethod
    def _extraer_evolucion_worklog(contenido: str, max_sesiones: int = 10) -> str:
        """v6.19 F4: extrae la evolución del proyecto desde el worklog.

        Similar a ``_extraer_sesiones_worklog`` pero con más sesiones y más
        conciso (solo fecha + tarea en una línea corta).
        """
        if not contenido:
            return ""
        import re as _re
        pattern_sesion = _re.compile(
            r"^###\s+(\d{4}-\d{2}-\d{2})\s+—\s+Sesión\s+(\S+)\s+—\s+(.+?)$",
            _re.MULTILINE,
        )
        sesiones = []
        for m in pattern_sesion.finditer(contenido):
            if len(sesiones) >= max_sesiones:
                break
            fecha = m.group(1)
            sesion_n = m.group(2)
            start = m.end()
            end = contenido.find("\n###", start)
            if end == -1:
                end = len(contenido)
            bloque = contenido[start:end]
            m_tarea = _re.search(
                r"-\s*\*\*Tarea:\*\*\s*(.+?)(?:\n|$)",
                bloque, _re.DOTALL,
            )
            tarea = m_tarea.group(1).strip() if m_tarea else ""
            if len(tarea) > 120:
                tarea = tarea[:117] + "..."
            sesiones.append(f"- {fecha} (Sesión {sesion_n}): {tarea}")
        return "\n".join(sesiones) if sesiones else "(sin sesiones registradas)"

    @staticmethod
    def _extraer_objetivo_de_documentacion(project_root: Path) -> Optional[str]:
        """v4.3 (F5) → v6.19 F4: DEPRECATED. Mantenido por compatibilidad con
        tests antiguos, pero ``_asegurar_objetivo_proyecto()`` ya no lo llama.

        v6.19 F4 (P4 conciliado): la fuente de identidad pasa al worklog
        canónico (``_extraer_objetivo_de_worklog``). Este método se conserva
        para no romper tests existentes que lo invoquen directamente, pero
        la lógica de generación del 03 usa el worklog.

        Antes (v4.3): buscaba en ``estrategia/agent-context/proyecto.md`` y
        ``upload/worklog_*.md``. Ahora: se mantiene la búsqueda por
        compatibilidad pero el método principal es ``_extraer_objetivo_de_worklog``.
        """
        if not project_root:
            return None
        # v6.19 F4: priorizar el worklog canónico sobre la estrategia.
        worklog_path = project_root / "worklog.md"
        if worklog_path.exists():
            return EstadoGenerator._extraer_objetivo_de_worklog(project_root)
        # Fallback al comportamiento v4.3 si no hay worklog canónico.
        candidatos = [
            project_root / "estrategia" / "agent-context" / "proyecto.md",
            project_root / "estrategia" / "agent-context" / "identidad.md",
            project_root / "estrategia" / "agent-context" / "entorno.md",
        ]
        upload_dir = project_root / "upload"
        if upload_dir.exists():
            candidatos.extend(sorted(upload_dir.glob("worklog_*.md")))

        for candidato in candidatos:
            if not candidato.exists():
                continue
            try:
                contenido = candidato.read_text(encoding="utf-8").strip()
            except Exception:
                continue
            # v6.19 F4: filtrar comentarios HTML multilínea (no solo líneas
            # que empiezan con <!--, sino bloques completos <!-- ... -->).
            import re as _re
            contenido_limpio = _re.sub(
                r"<!--.*?-->", "", contenido, flags=_re.DOTALL
            ).strip()
            parrafos = [p.strip() for p in contenido_limpio.split("\n\n") if p.strip()]
            for parrafo in parrafos:
                limpio = "\n".join(
                    line for line in parrafo.split("\n")
                    if not line.strip().startswith("#")
                ).strip()
                if not limpio:
                    continue
                if "proyecto" in limpio.lower() or "objetivo" in limpio.lower():
                    return limpio
            for parrafo in parrafos:
                limpio = "\n".join(
                    line for line in parrafo.split("\n")
                    if not line.strip().startswith("#")
                ).strip()
                if limpio and len(limpio) > 30:
                    return limpio
        return None

    def _extraer_objetivo_de_bloques(self) -> Optional[str]:
        """v4.3 (F5) → v7.1 F5 (F5.1/F5.2): Caso B — deriva el objetivo vía W3.

        v6.x: leía ``_metadata.json["tema_a_archivo"]`` y formateaba un
        placeholder hueco listando los temas detectados como objetivo. Eso
        producía un objetivo sin valor real que el Crítico rechazaba y el
        Director corregía manualmente.

        v7.1 F5: ahora lee los RESUMENES de los bloques físicos del
        workspace e invoca a ``CicloW3.ejecutar_subagente_generacion``
        con ``PROMPT_OBJETIVO_DESDE_RESUMENES`` y validador ``"objetivo"``.
        El W3 llama a la cascada (LLM) y el Crítico valida que la
        respuesta tenga las 4 secciones (G0.A/G0.B/G0.C/procedimiento)
        y que NO contenga el placeholder hueco histórico (el Crítico lo
        rechaza explícitamente — ver ``_validar_objetivo_critico``).

        Flujo:
        1. Verifica ``self._workspace_dir``. Si no, devuelve ``None``.
        2. Lista los ``bloque_*.md`` del workspace con ``sorted(ws.glob(...))``.
        3. Para cada bloque, lee la primera sección (antes de
           ``\\n\\n---\\n\\n``) y extrae el RESUMEN si el archivo
           empieza con ``RESUMEN:``.
        4. Si no hay RESUMENES, devuelve ``None`` (cae al Caso C en
           ``_asegurar_objetivo_proyecto``).
        5. Concatena los RESUMENES con ``\\n\\n---\\n\\n``.
        6. Lazy import: ``CicloW3``, ``PROMPT_OBJETIVO_DESDE_RESUMENES``.
        7. Interpola ``resumenes_str`` en el prompt.
        8. Invoca ``CicloW3.ejecutar_subagente_generacion(prompt=...,
           contexto={...}, tipo_validador="objetivo",
           llm=getattr(self, "_llm", None))``.
        9. Devuelve el texto validado.

        Si la invocación al W3 falla (LLM no disponible, timeout, etc.),
        devuelve ``None`` para que el llamador caiga al Caso C. Esto
        preserva el comportamiento de v6.x en escenarios sin LLM.

        ``None`` si no hay bloques con RESUMEN o la invocación al W3
        falla.
        """
        if not self._workspace_dir:
            return None
        ws = self._workspace_dir
        # 1. Listar bloques físicos y extraer RESUMENES.
        resumenes: list[str] = []
        for bloque_path in sorted(ws.glob("bloque_*.md")):
            try:
                content = bloque_path.read_text(encoding="utf-8", errors="ignore")
            except Exception as e:
                logger.warning(
                    "v7.1 F5: no se pudo leer bloque %s: %s", bloque_path.name, e,
                )
                continue
            if not content.startswith("RESUMEN:"):
                continue
            # El RESUMEN es la primera sección, antes del separador ``\n\n---\n\n``.
            parts = content.split("\n\n---\n\n", 1)
            resumen_text = parts[0][len("RESUMEN:"):].strip()
            if resumen_text:
                # Encabezado para que el W3 sepa a qué bloque pertenece cada RESUMEN.
                resumenes.append(f"### {bloque_path.stem}\n\n{resumen_text}")

        if not resumenes:
            logger.info(
                "v7.1 F5: ningún bloque tiene RESUMEN — objetivo via W3 no se puede generar."
            )
            return None

        # 2. Concatenar RESUMENES.
        resumenes_str = "\n\n---\n\n".join(resumenes)
        logger.info(
            "v7.1 F5: %d RESUMEN(es) leídos — invocando W3 para generar objetivo.",
            len(resumenes),
        )

        # 3. Lazy import + invocación al W3.
        try:
            from contexto_zai.pipeline_w3 import CicloW3, PROMPT_OBJETIVO_DESDE_RESUMENES
            prompt_final = PROMPT_OBJETIVO_DESDE_RESUMENES.format(resumenes=resumenes_str)
            texto = CicloW3.ejecutar_subagente_generacion(
                prompt=prompt_final,
                contexto={
                    "resumenes": resumenes_str,
                    "workspace_dir": str(self._workspace_dir),
                    "num_bloques": len(resumenes),
                },
                tipo_validador="objetivo",
                llm=getattr(self, "_llm", None),
            )
            if not texto or not texto.strip():
                logger.warning(
                    "v7.1 F5: W3 devolvió texto vacío para objetivo — cayendo a Caso C."
                )
                return None
            return texto
        except Exception as e:
            logger.warning(
                "v7.1 F5: invocación al W3 falló (%s) — cayendo a Caso C.", e,
            )
            return None

    def _build_g0_b(self, tema_actual: str = "") -> str:
        """v6.4 F3 (fix): Sección G0.B — Síntesis = RESUMEN del bloque del tema activo.

        Recibe ``tema_actual`` directamente desde ``generate()`` (donde se calcula
        a partir del último intercambio real), en vez de adivinarlo del metadata.

        Si el tema está en 1 bloque → G0.B = ese RESUMEN.
        Si el tema está en N bloques → G0.B = concatenación de N RESUMEN separados por ---.
        Si no hay bloques con RESUMEN → G0.B = aviso.
        """
        if not self._workspace_dir:
            return "Síntesis no disponible (sin workspace_dir)."

        from pathlib import Path as _Path
        ws = _Path(self._workspace_dir)

        # v6.4 F3 fix: usar el tema_actual que viene de generate(), no adivinarlo del metadata.
        tema_a_buscar = tema_actual
        if not tema_a_buscar:
            # v7.2 F4 (item 10): fallback por ``ultimo_timestamp`` en vez
            # de ``list(tema_a_archivo.keys())[0]`` (que devolvía el primer
            # tema alfabéticamente, NO el del bloque más reciente).
            #
            # El tema activo es el cuyo archivo contiene el bloque físico
            # más reciente (mayor ``end_timestamp`` entre sus exchanges).
            # Se identifica iterando ``tema_a_archivo`` y, para cada tema,
            # leyendo los ``bloque_*.md`` que lista para obtener el
            # ``end_timestamp`` del bloque (parseado del header o del
            # último exchange del bloque).
            tema_a_buscar = self._tema_activo_por_timestamp(ws)
            if tema_a_buscar:
                logger.info(
                    "v7.2 F4: tema activo por ultimo_timestamp=%r "
                    "(fallback cuando tema_actual es vacío).",
                    tema_a_buscar,
                )

        if not tema_a_buscar:
            return "Síntesis no disponible (sin tema activo identificado)."

        # Buscar bloques que contienen el tema activo
        bloques_con_tema: list[str] = []
        try:
            import json as _json
            meta_path = ws / "_metadata.json"
            if meta_path.exists():
                meta = _json.loads(meta_path.read_text(encoding="utf-8"))
                tema_a_archivo = meta.get("tema_a_archivo", {})
                archivos = tema_a_archivo.get(tema_a_buscar, [])
                if isinstance(archivos, str):
                    archivos = [archivos]
                bloques_con_tema = archivos
        except Exception:
            pass

        if not bloques_con_tema:
            # Buscar por header en los archivos
            for p in sorted(ws.glob("bloque_*.md")):
                try:
                    content = p.read_text(encoding="utf-8")
                    for line in content.split("\n"):
                        if line.startswith("# Bloque tematico:") or line.startswith("# Bloque temático:") or line.startswith("# Bloque cronológico"):
                            temas_str = line.split(":", 1)[1].strip()
                            if tema_a_buscar in [t.strip() for t in temas_str.split(",")]:
                                bloques_con_tema.append(p.name)
                            break
                except Exception:
                    continue

        if not bloques_con_tema:
            return f"Síntesis no disponible (no se encontraron bloques para el tema '{tema_a_buscar}')."

        # Leer el RESUMEN: al inicio de cada bloque encontrado
        resumenes: list[str] = []
        for bloque_name in bloques_con_tema:
            bloque_path = ws / bloque_name
            if not bloque_path.exists():
                continue
            try:
                content = bloque_path.read_text(encoding="utf-8")
                first_line = content.split("\n", 1)[0].strip()
                if first_line.startswith("RESUMEN:"):
                    resumen_text = first_line[len("RESUMEN:"):].strip()
                    resumenes.append(f"**{bloque_name}:** {resumen_text}")
                else:
                    resumenes.append(f"**{bloque_name}:** (sin RESUMEN generado aún)")
            except Exception as e:
                logger.warning("v6.4 F3: no se pudo leer %s: %s", bloque_name, e)

        if not resumenes:
            return f"Síntesis no disponible (los bloques del tema '{tema_a_buscar}' no tienen RESUMEN)."

        return "\n\n---\n\n".join(resumenes)

    def _build_g1(self) -> str:
        """v4.3: Sección G1 — Guía de uso del contexto (texto fijo).

        Texto fijo que el proceso incluye siempre. El agente lo consume,
        no lo escribe. Explica los arneses disponibles y cuándo usarlos.
        """
        return """1. Estás leyendo `00_estado_actual.md` — el resumen ejecutivo del proyecto.
   Empieza por aquí siempre.

2. Si necesitas encontrar información específica, consulta:
   - `01_indice_recuperacion.md` → mapa de bloques temáticos (qué tema está en qué archivo).
   - `02_decisiones_clave.md` → decisiones formales tomadas (no repetir lo ya decidido).

3. Si necesitas detalle de un tema, lanza una consulta al proceso:
   - `pipeline.query_context("tu pregunta")` → el proceso identifica bloques candidatos
     y te devuelve prompts para lanzar subagentes que los lean.

4. Si el Director te pasa un documento o link nuevo para incorporar:
   - `pipeline.ampliar_contexto(source_type, source_path, jwt, metadata)`.
   - Para links `/s/` de otros chats de Z.ai: `metadata={"jwt": "..."}`.

5. Si el proceso publicó tareas pendientes (en `_pending_tasks.json`):
   - Lee `_pending_tasks.json`.
   - Lanza los subagentes con el Task tool.
   - Llama `pipeline.collect_responses()` para que el proceso integre las respuestas.

6. Los bloques temáticos viven como archivos `bloque_*.md` en este workspace.
   NO los leas directamente en tu ventana — son muy grandes.
   Usa `query_context()` o lanza subagentes para consultarlos.
"""

    def _build_sintesis_contexto_task(
        self,
        recent: list,
        tema_actual: str,
    ) -> None:
        """v4.3: Prepara la tarea SINTESIS_CONTEXTO para que el agente la lance.

        Construye el contexto adicional (objetivo + índice + decisiones +
        resúmenes de otros bloques) y lo pasa al ``ProcesadorIntercambios``
        en modo ``SINTESIS_CONTEXTO``. El ``ProcesadorIntercambios`` publica
        la tarea vía el ``Orquestador`` (igual que D4, A1, decisiones).

        El resultado se aplica después con ``pipeline.collect_responses()``.
        """
        if not self._workspace_dir:
            return
        try:
            from contexto_zai.procesadores.procesador_intercambios import ProcesadorIntercambios
            # Verificar que el launcher es un ProcesadorIntercambios
            if not isinstance(self._launcher, ProcesadorIntercambios):
                logger.debug("F3 v4.3: launcher no es ProcesadorIntercambios, no se prepara SINTESIS_CONTEXTO")
                return

            # Construir el contexto adicional para el subagente
            contexto_adicional_parts: list[str] = []

            # 1. Objetivo del proyecto
            objetivo = self._build_g0_a()
            if objetivo and "no declarado" not in objetivo:
                contexto_adicional_parts.append(f"OBJETIVO DEL PROYECTO:\n{objetivo}")

            # 2. Índice de recuperación
            indice_path = self._workspace_dir / "01_indice_recuperacion.md"
            if indice_path.exists():
                try:
                    indice_content = indice_path.read_text(encoding="utf-8")
                    # Truncar si es muy largo
                    if len(indice_content) > 4000:
                        indice_content = indice_content[:4000] + "\n... (índice truncado)"
                    contexto_adicional_parts.append(f"ÍNDICE DE RECUPERACIÓN:\n{indice_content}")
                except Exception:
                    pass

            # 3. Decisiones clave
            decisiones_path = self._workspace_dir / "02_decisiones_clave.md"
            if decisiones_path.exists():
                try:
                    decisiones_content = decisiones_path.read_text(encoding="utf-8")
                    if len(decisiones_content) > 4000:
                        decisiones_content = decisiones_content[:4000] + "\n... (decisiones truncadas)"
                    contexto_adicional_parts.append(f"DECISIONES CLAVE:\n{decisiones_content}")
                except Exception:
                    pass

            contexto_adicional = "\n\n".join(contexto_adicional_parts) or "(sin contexto adicional)"

            # Llamar al ProcesadorIntercambios para que publique la tarea.
            # El contexto adicional se pasa vía context["contexto_adicional"]
            # (convención del modo SINTESIS_CONTEXTO en ProcesadorIntercambios).
            self._launcher.procesar(
                modo="SINTESIS_CONTEXTO",
                intercambios=recent,
                context={
                    "tema_actual": tema_actual,
                    "contexto_adicional": contexto_adicional,
                },
                task_id_suffix="estado",
            )

            logger.info("F3 v4.3: tarea SINTESIS_CONTEXTO preparada y publicada")
        except Exception as e:
            logger.warning("F3 v4.3: no se pudo preparar tarea SINTESIS_CONTEXTO: %s", e)

    def _truncate(self, content: str, max_chars: int) -> str:
        """Truncamiento logico (v3.4).

        Si el contenido supera el limite:
        1. Identifica la parte mas antigua que no cabe (la que va al final).
        2. Resume esa parte sin perder informacion clave.
        3. Anade el resumen al final del estado actual.
        4. Mantiene el orden cronologico: primero lo mas reciente, luego el resumen.
        """
        overage = len(content) - max_chars
        if overage <= 0:
            return content

        logger.warning(
            "Estado actual excede limite (%d > %d chars), aplicando truncamiento logico",
            len(content), max_chars,
        )

        # Calcular cuanto espacio necesitamos para el resumen
        # El resumen ocupa ~500 chars, dejamos margen
        resumen_space = 1000
        chars_to_keep = max_chars - resumen_space

        # La parte que se mantiene (mas reciente, al inicio del contenido)
        kept_part = content[:chars_to_keep]

        # La parte que se excluye (mas antigua, al final del contenido)
        excluded_part = content[chars_to_keep:]

        # Resumir la parte excluida
        # Extraer las lineas clave: decisiones, archivos, errores, rutas
        excluded_lines = excluded_part.split("\n")
        key_lines = []
        for line in excluded_lines:
            stripped = line.strip()
            if not stripped:
                continue
            # Preservar lineas con informacion clave
            if any(kw in stripped.lower() for kw in [
                "decision", "archivo", "error", "ruta", "bug",
                "fix", "cambio", "modificado", "entregado",
                "pendiente", "fallo", "correcto",
            ]):
                key_lines.append(stripped)

        # Construir el resumen
        if key_lines:
            resumen = "\n".join(key_lines[:20])  # Maximo 20 lineas clave
        else:
            # Si no hay lineas clave, tomar las primeras y ultimas lineas
            if len(excluded_lines) > 10:
                resumen = "\n".join(excluded_lines[:5]) + "\n...\n" + "\n".join(excluded_lines[-5:])
            else:
                resumen = "\n".join(excluded_lines)

        # Construir el contenido final
        result = kept_part
        result += "\n\n## Resumen del contexto excluido (truncamiento logico)\n\n"
        result += f"**Período excluido:** contenido anterior al punto de corte.\n"
        result += f"**Motivo:** El contenido del tema activo supera los {max_chars} chars.\n\n"
        result += resumen

        logger.info(
            "Truncamiento logico aplicado: %d chars mantenidos + %d chars de resumen",
            len(kept_part), len(resumen),
        )
        return result

if __name__ == "__main__":
    # Compatibilidad Windows: reconfigurar stdout/stderr a UTF-8
    import io as _io, sys as _sys
    try:
        if hasattr(_sys.stdout, 'buffer') and 'utf' not in (getattr(_sys.stdout, 'encoding', '') or '').lower():
            _sys.stdout = _io.TextIOWrapper(_sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)
        if hasattr(_sys.stderr, 'buffer') and 'utf' not in (getattr(_sys.stderr, 'encoding', '') or '').lower():
            _sys.stderr = _io.TextIOWrapper(_sys.stderr.buffer, encoding='utf-8', errors='replace', line_buffering=True)
    except (AttributeError, _io.UnsupportedOperation):
        pass
    # -- Validación interna de estado_generator.py (v4.0) --
    print("=== Validacion de estado_generator.py (v4.0) ===\n")

    from contexto_zai.models import Exchange, Message, MessageRole

    # Test sin launcher (backward compatible)
    gen = EstadoGenerator()

    # Intercambios de prueba (tema "validaciones")
    exchanges = [
        Exchange(
            id=1,
            director_msg=Message(seq=1, role=MessageRole.USER, timestamp=1788482829, content="Ejecuta el pytest de server.py"),
            agent_msgs=[Message(seq=2, role=MessageRole.ASSISTANT, timestamp=1788482830, content="Tests ejecutados. 5 passed.")],
            topic="validaciones",
            start_timestamp=1788482829,
            end_timestamp=1788482830,
        ),
        Exchange(
            id=2,
            director_msg=Message(seq=3, role=MessageRole.USER, timestamp=1788482900, content="¿Por qué respondes eso si ya acordamos X?"),
            agent_msgs=[Message(seq=4, role=MessageRole.ASSISTANT, timestamp=1788482901, content="Tienes razón. Traceback encontrado: FileNotFound: /home/z/test.txt"),
                        Message(seq=5, role=MessageRole.ASSISTANT, timestamp=1788482902, content="Queda pendiente verificar el archivo.")],
            topic="validaciones",
            start_timestamp=1788482900,
            end_timestamp=1788482902,
        ),
    ]
    content = gen.generate(exchanges, chat_label="Test")

    # Test 1: 5 secciones presentes (D1, D4, A1, A2, A3, A4) — NO D2 ni D3
    for section in ["D1", "D4", "A1", "A2", "A3", "A4"]:
        assert f"Sección {section}" in content, f"Sección {section} no encontrada"
    assert "Sección D2" not in content, "D2 no debe estar en v4.0 (eliminada)"
    assert "Sección D3" not in content, "D3 no debe estar en v4.0 (eliminada)"
    print(f"[OK] 5 secciones presentes (D1, D4, A1, A2, A3, A4) — D2/D3 eliminadas")

    # Test 2: D1 contiene literalmente el último mensaje del Director
    assert "¿Por qué respondes eso si ya acordamos X?" in content
    print(f"[OK] D1: última instrucción del Director literal")

    # Test 3: tema activo en el header (no en D2 que ya no existe)
    assert "**validaciones**" in content  # tema en bold en el header
    print(f"[OK] Header: tema activo 'validaciones' en bold")

    # Test 4: A3 detecta error real (Traceback), no falsos positivos
    assert "Traceback" in content
    # "passed" no debe aparecer en la sección de errores
    a3_part = content.split("Sección A3")[1].split("Sección A4")[0]
    assert "passed" not in a3_part.lower()
    print(f"[OK] A3: detecta Traceback real, evita falsos positivos")

    # Test 5: A4 no repite "continuar con la instrucción" — analiza intercambios
    a4_section = content.split("Sección A4")[1]
    # El agente respondió "Queda pendiente verificar el archivo" → A4 debe detectarlo
    assert "pendiente" in a4_section.lower() or "Responder" in a4_section or "Ejecutar" in a4_section
    print(f"[OK] A4: analiza intercambios (detecta tarea pendiente o pregunta)")

    # Test 6: lista vacía → mensaje apropiado
    empty = gen.generate([], chat_label="Empty")
    assert "Sin intercambios" in empty
    print(f"[OK] Lista vacía: mensaje apropiado")

    # Test 7: A2 detecta rutas de archivos (patrón ampliado v4.0)
    exchanges_with_paths = [
        Exchange(
            id=1,
            director_msg=Message(seq=1, role=MessageRole.USER, timestamp=1, content="Crea el archivo"),
            agent_msgs=[Message(seq=2, role=MessageRole.ASSISTANT, timestamp=2,
                                content="Creé /home/z/my-project/contexto_zai/subagents/clasificador_subagent.py y también src/app/page.tsx")],
            topic="desarrollo",
            start_timestamp=1,
            end_timestamp=2,
        ),
    ]
    content_paths = gen.generate(exchanges_with_paths, chat_label="Paths")
    assert "clasificador_subagent.py" in content_paths
    assert "page.tsx" in content_paths
    print(f"[OK] A2: detecta rutas .py y .tsx (patrón ampliado v4.0)")

    # Test 8: A3 detecta errores nuevos v4.0 (timeout, SIGKILL, etc.)
    exchanges_with_errors = [
        Exchange(
            id=1,
            director_msg=Message(seq=1, role=MessageRole.USER, timestamp=1, content="Ejecuta"),
            agent_msgs=[Message(seq=2, role=MessageRole.ASSISTANT, timestamp=2,
                                content="Error: el proceso murió por SIGKILL después de un timeout de 30s")],
            topic="debug",
            start_timestamp=1,
            end_timestamp=2,
        ),
    ]
    content_errors = gen.generate(exchanges_with_errors, chat_label="Errors")
    assert "SIGKILL" in content_errors or "timeout" in content_errors.lower()
    print(f"[OK] A3: detecta SIGKILL/timeout (patrones nuevos v4.0)")

    # Test 9: truncado inteligente sin launcher (backward compatible)
    # Crear un tema con mucho contenido para forzar truncado
    # Cada intercambio tiene ~4000 chars (Director 2000 + Agente 2000)
    # 25 intercambios = ~100000 chars >> 56000 chars (límite textual ~16K tokens)
    long_exchanges = [
        Exchange(
            id=i,
            director_msg=Message(seq=i*2, role=MessageRole.USER, timestamp=i, content=f"Director msg {i} " + "x" * 2000),
            agent_msgs=[Message(seq=i*2+1, role=MessageRole.ASSISTANT, timestamp=i+0.5, content=f"Agent {i} " + "y" * 2000)],
            topic="tema_largo",
            start_timestamp=i,
            end_timestamp=i+1,
        )
        for i in range(1, 26)  # 25 intercambios grandes
    ]
    content_long = gen.generate(long_exchanges, chat_label="Long")
    # Sin launcher, debe incluir aviso de truncado
    assert "truncado" in content_long.lower() or "contenido truncado" in content_long.lower()
    print(f"[OK] Truncado (sin launcher): avisa que se truncó contenido")

    # Test 10: con launcher (mock) — F1 v4.2: generador no ejecuta sub.run() síncrono
    # El generador con launcher cae a regex (backward compatible) hasta que F4 cablee
    # el ProcesadorIntercambios. El launcher se conserva para que F4 lo use.
    def mock_invoker_resumen(prompt: str) -> str:
        return "Resumen del contenido truncado: se detectaron 5 intercambios sobre OOP."

    from contexto_zai.subagents.launcher import SubagentLauncher
    launcher_mock = SubagentLauncher(task_invoker=mock_invoker_resumen)
    gen_with_launcher = EstadoGenerator(launcher=launcher_mock)

    content_with_launcher = gen_with_launcher.generate(long_exchanges, chat_label="WithLauncher")
    # F1 v4.2: el generador con launcher cae a regex (no hay deferred_tasks)
    assert not hasattr(gen_with_launcher, "_deferred_tasks") or not gen_with_launcher.__dict__.get("_deferred_tasks")
    print(f"[OK] F1 v4.2: generador con launcher cae a regex (sin deferred_tasks)")

    # Test 11: D4 con launcher (mock) — F1 v4.2: generador cae a regex
    def mock_invoker_restricciones(prompt: str) -> str:
        return "RESTRICCION: No usar hardcoding\nALCANCE: Aplica a todas las constantes nuevas."

    launcher_rest = SubagentLauncher(task_invoker=mock_invoker_restricciones)
    gen_rest = EstadoGenerator(launcher=launcher_rest)

    exchanges_with_restriction = [
        Exchange(
            id=1,
            director_msg=Message(seq=1, role=MessageRole.USER, timestamp=1,
                                 content="No uses hardcoding en las constantes nuevas"),
            agent_msgs=[Message(seq=2, role=MessageRole.ASSISTANT, timestamp=2, content="Entendido.")],
            topic="configuracion",
            start_timestamp=1,
            end_timestamp=2,
        ),
    ]
    content_rest = gen_rest.generate(exchanges_with_restriction, chat_label="Restr")
    # F1 v4.2: el generador cae a regex, "hardcoding" aparece por regex match
    assert "hardcoding" in content_rest.lower() or "restric" in content_rest.lower(), \
        f"Debería detectar restricción por regex, got: {content_rest[:200]}"
    print(f"[OK] F1 v4.2 D4 con launcher: cae a regex (backward compatible)")

    # Test 12: __repr__ muestra si tiene launcher o no
    repr_sin = repr(gen)
    repr_con = repr(gen_with_launcher)
    assert "EstadoGenerator" in repr_sin
    assert "EstadoGenerator" in repr_con
    print(f"[OK] __repr__ sin launcher: {repr_sin}")
    print(f"[OK] __repr__ con launcher: {repr_con}")

    # === Tests v4.3 (F3): secciones G0.A, G0.B, G1 ===

    # Test (F3 v4.3): generate() con workspace_dir incluye las 3 secciones nuevas en orden
    import tempfile as _tempfile_v43
    with _tempfile_v43.TemporaryDirectory() as tmpdir:
        # Crear 03_objetivo_proyecto.md
        Path(tmpdir, "03_objetivo_proyecto.md").write_text(
            "Sistema de recuperación de contexto para agentes Z.ai.", encoding="utf-8"
        )
        gen_v43 = EstadoGenerator(workspace_dir=tmpdir)
        content_v43 = gen_v43.generate(exchanges, chat_label="test")
        # Las 3 secciones nuevas existen y en el orden correcto
        assert "## G0.A — Objetivo del proyecto" in content_v43
        assert "## G0.B — Síntesis del contexto disponible" in content_v43
        assert "## G1 — Cómo usar este contexto" in content_v43
        # Orden: G0.A < G0.B < G1 < D1
        idx_g0a = content_v43.find("## G0.A")
        idx_g0b = content_v43.find("## G0.B")
        idx_g1 = content_v43.find("## G1")
        idx_d1 = content_v43.find("## Sección D1")
        assert 0 <= idx_g0a < idx_g0b < idx_g1 < idx_d1, \
            f"F3: orden esperado G0.A<G0.B<G1<D1, got {idx_g0a},{idx_g0b},{idx_g1},{idx_d1}"
        # G0.A tiene el contenido del archivo
        assert "Sistema de recuperación de contexto para agentes Z.ai." in content_v43
        # G0.B tiene contenido de síntesis (v6.4: ya no es placeholder, es RESUMEN del bloque o aviso)
        assert "Síntesis" in content_v43 or "síntesis" in content_v43 or "no disponible" in content_v43, \
            f"G0.B debe tener contenido de síntesis, got: {content_v43[:500]}"
        # G1 tiene el texto fijo
        assert "pipeline.query_context" in content_v43
        # Las secciones operativas siguen presentes
        assert "## Sección D1" in content_v43
        assert "## Sección A1" in content_v43
        print(f"[OK] F3 generate() con workspace: G0.A+G0.B+G1 en orden, antes de operativas")

    # Test (F3 v4.3): G0.A muestra placeholder si no existe 03_objetivo_proyecto.md
    # v4.3 (F5): este caso ya no aplica — si el archivo no existe, el proceso lo crea
    # automáticamente con la cascada documentación → bloques. Lo probamos en los tests F5 de abajo.
    # Aquí verificamos que si el archivo no existe y no hay fuentes para derivarlo,
    # se crea con el contenido mínimo.
    with _tempfile_v43.TemporaryDirectory() as tmpdir:
        gen_v43_no_obj = EstadoGenerator(workspace_dir=tmpdir)
        content_no_obj = gen_v43_no_obj.generate(exchanges, chat_label="test")
        # El archivo se crea automáticamente tras generate()
        assert Path(tmpdir, "03_objetivo_proyecto.md").exists(), \
            "F5: 03_objetivo_proyecto.md debe crearse automáticamente si no existe"
        # Y el contenido está en G0.A (no en un placeholder de "no declarado")
        assert "## G0.A — Objetivo del proyecto" in content_no_obj
        print(f"[OK] F3+F5 G0.A: 03_objetivo_proyecto.md se crea automáticamente si no existe")

    # Test (F3 v4.3): sin workspace_dir, no se añaden G0 ni G1 (backward compatible)
    gen_v40 = EstadoGenerator()  # sin workspace_dir
    content_v40 = gen_v40.generate(exchanges, chat_label="test")
    assert "## G0.A" not in content_v40
    assert "## G0.B" not in content_v40
    assert "## G1" not in content_v40
    assert "## Sección D1" in content_v40  # operativas siguen
    print(f"[OK] F3 sin workspace: sin G0/G1 (backward compatible v4.0)")

    # === Tests v4.3 (F5): creación automática de 03_objetivo_proyecto.md ===

    # Test (F5 v4.3): Caso A — si existe documentación, el objetivo se deriva de ahí
    import tempfile as _tempfile_f5
    import shutil as _shutil_f5
    with _tempfile_f5.TemporaryDirectory() as tmpdir:
        # Crear estructura de documentación simulada en el workspace
        estrategiaDir = Path(tmpdir, "estrategia", "agent-context")
        estrategiaDir.mkdir(parents=True)
        (estrategiaDir / "proyecto.md").write_text(
            "# Proyecto\n\nEste proyecto trata sobre el sistema de "
            "recuperación de contexto para agentes Z.ai. Su objetivo es "
            "permitir que los agentes retomen el hilo tras perder contexto.",
            encoding="utf-8",
        )
        # Mock WORKSPACE_ROOT apuntando a tmpdir
        import config as _cfg
        original_root = _cfg.WORKSPACE_ROOT
        _cfg.WORKSPACE_ROOT = Path(tmpdir)
        try:
            gen_f5_a = EstadoGenerator(workspace_dir=Path(tmpdir, "ws"))
            gen_f5_a._asegurar_objetivo_proyecto()
            objetivo_path = Path(tmpdir, "ws", "03_objetivo_proyecto.md")
            assert objetivo_path.exists(), "F5 Caso A: 03_objetivo_proyecto.md debe existir"
            contenido = objetivo_path.read_text(encoding="utf-8")
            assert "recuperación de contexto" in contenido, \
                f"F5 Caso A: el objetivo debe venir de la documentación, got: {contenido[:200]}"
            print(f"[OK] F5 Caso A: objetivo derivado de documentación (proyecto.md)")
        finally:
            _cfg.WORKSPACE_ROOT = original_root

    # Test (F5 v4.3): Caso B — si no hay documentación pero hay bloques, deriva de temas
    with _tempfile_f5.TemporaryDirectory() as tmpdir:
        import json as _json_f5
        # No crear estrategia/ (sin documentación)
        # Crear workspace con _metadata.json que tiene temas
        ws_f5b = Path(tmpdir, "ws")
        ws_f5b.mkdir(parents=True)
        (ws_f5b / "_metadata.json").write_text(_json_f5.dumps({
            "tema_a_archivo": {
                "autenticacion_jwt": "bloque_01.md",
                "validaciones": "bloque_02.md",
                "configuracion": "bloque_03.md",
            }
        }), encoding="utf-8")
        # Mock WORKSPACE_ROOT
        import config as _cfg_b
        original_root_b = _cfg_b.WORKSPACE_ROOT
        _cfg_b.WORKSPACE_ROOT = Path(tmpdir)
        try:
            gen_f5_b = EstadoGenerator(workspace_dir=ws_f5b)
            gen_f5_b._asegurar_objetivo_proyecto()
            objetivo_path = Path(ws_f5b, "03_objetivo_proyecto.md")
            assert objetivo_path.exists(), "F5 Caso B: 03_objetivo_proyecto.md debe existir"
            contenido = objetivo_path.read_text(encoding="utf-8")
            assert "derivado automáticamente" in contenido.lower(), \
                f"F5 Caso B: debe indicar que es derivado, got: {contenido[:200]}"
            assert "autenticacion_jwt" in contenido or "validaciones" in contenido, \
                f"F5 Caso B: debe mencionar temas, got: {contenido[:200]}"
            print(f"[OK] F5 Caso B: objetivo derivado de bloques (temas)")
        finally:
            _cfg_b.WORKSPACE_ROOT = original_root_b

    # Test (F5 v4.3): Caso C — si no hay ni documentación ni bloques, contenido mínimo
    with _tempfile_f5.TemporaryDirectory() as tmpdir:
        import config as _cfg_c
        original_root_c = _cfg_c.WORKSPACE_ROOT
        _cfg_c.WORKSPACE_ROOT = Path(tmpdir)
        try:
            ws_f5c = Path(tmpdir, "ws")
            ws_f5c.mkdir(parents=True)
            # No crear estrategia/, ni upload/, ni _metadata.json
            gen_f5_c = EstadoGenerator(workspace_dir=ws_f5c)
            gen_f5_c._asegurar_objetivo_proyecto()
            objetivo_path = Path(ws_f5c, "03_objetivo_proyecto.md")
            assert objetivo_path.exists(), "F5 Caso C: 03_objetivo_proyecto.md debe existir"
            contenido = objetivo_path.read_text(encoding="utf-8")
            assert "sin objetivo declarado" in contenido.lower(), \
                f"F5 Caso C: debe tener contenido mínimo, got: {contenido}"
            print(f"[OK] F5 Caso C: contenido mínimo cuando no hay fuentes")
        finally:
            _cfg_c.WORKSPACE_ROOT = original_root_c

    # Test (F5 v4.3): si el archivo ya existe, NO se sobrescribe
    with _tempfile_f5.TemporaryDirectory() as tmpdir:
        import config as _cfg_d
        original_root_d = _cfg_d.WORKSPACE_ROOT
        _cfg_d.WORKSPACE_ROOT = Path(tmpdir)
        try:
            ws_f5d = Path(tmpdir, "ws")
            ws_f5d.mkdir(parents=True)
            objetivo_path = Path(ws_f5d, "03_objetivo_proyecto.md")
            contenido_original = "Objetivo escrito por el Director manualmente."
            objetivo_path.write_text(contenido_original, encoding="utf-8")
            # Llamar a _asegurar_objetivo_proyecto() — no debe sobrescribir
            gen_f5_d = EstadoGenerator(workspace_dir=ws_f5d)
            gen_f5_d._asegurar_objetivo_proyecto()
            contenido_final = objetivo_path.read_text(encoding="utf-8")
            assert contenido_final == contenido_original, \
                "F5: el archivo existente no debe sobrescribirse"
            print(f"[OK] F5: archivo existente no se sobrescribe")

            # Verificar que _build_g0_a() devuelve el contenido original
            g0_a = gen_f5_d._build_g0_a()
            assert "Objetivo escrito por el Director manualmente." in g0_a
            print(f"[OK] F5: _build_g0_a() devuelve contenido del archivo existente")
        finally:
            _cfg_d.WORKSPACE_ROOT = original_root_d

    print("\n[PASS] estado_generator.py: todos los tests v4.3 pasaron")
