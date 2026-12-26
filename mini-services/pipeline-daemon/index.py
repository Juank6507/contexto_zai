# /home/z/my-project/mini-services/pipeline-daemon/index.py
"""Mini-servicio daemon del proceso contexto_zai (puerto 8088).

v6.14 F5 (criterios 20, 21): daemon siempre corriendo que expone la API
pública del proceso contexto_zai. El agente CZAI no escribe scripts
``runner_*.py`` para invocar el proceso — usa esta API pública.

Endpoints
---------
- ``POST /ampliar-contexto`` → invoca ``ampliar_contexto(source_type, source_path, jwt, metadata)``.
  Body JSON: ``{source_type, source_path, jwt?, metadata?}``.
- ``POST /pipeline-run`` → invoca ``pipeline.run(chat_id, jwt, reason, chat_label)``.
  Body JSON: ``{chat_id, jwt, reason?, chat_label?}``.
- ``GET /pending-tasks`` → lee ``_pending_tasks.json`` del workspace y lo devuelve.
- ``GET /status`` → lee ``_processed_blocks.json`` y devuelve conteos de completed/pending.
- ``GET /health`` → devuelve ``{"status": "ok"}``.

Errores
-------
Los errores se devuelven como JSON ``{"error": "..."}`` con el status code apropiado:
- 400 Bad Request: body inválido o faltan campos obligatorios.
- 404 Not Found: endpoint desconocido.
- 405 Method Not Allowed: método no permitido para el endpoint.
- 500 Internal Server Error: excepción en la lógica del proceso.

El daemon se lanza con doble setsid (patrón ``_launch.sh``) para sobrevivir
entre llamadas del Bash tool. Ver ``mini-services/_launch.sh``.
"""
from __future__ import annotations

import json
import logging
import signal
import sys
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Optional

# Asegurar que el paquete contexto_zai sea importable.
sys.path.insert(0, "/home/z/my-project")

from contexto_zai.config import WORKSPACE_OUTPUT_DIR


PORT = 8088
WORKSPACE_DIR = WORKSPACE_OUTPUT_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("pipeline-daemon")

# v7.5 D10 (C-10): RotatingFileHandler dedicado para serve.log (max 10MB, 3 backups).
# v7.6.1 Bug 2 fix: un solo handler para root y pipeline_pasos, sin duplicación.
from logging.handlers import RotatingFileHandler as _RotatingFileHandler
_serve_log_path = Path(__file__).parent / "serve.log"
_rotate_handler = _RotatingFileHandler(
    _serve_log_path, maxBytes=10_000_000, backupCount=3, encoding="utf-8",
)
_rotate_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
# Eliminar handlers previos del root logger (basicConfig añade uno a stdout).
_root_logger = logging.getLogger()
for _h in list(_root_logger.handlers):
    _root_logger.removeHandler(_h)
_root_logger.addHandler(_rotate_handler)
_stdout_handler = logging.StreamHandler(sys.stdout)
_stdout_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
_root_logger.addHandler(_stdout_handler)
# pipeline_pasos propaga al root logger (no añadir handler propio — evita duplicados).
logging.getLogger("pipeline_pasos").propagate = True
open(str(_serve_log_path), 'w').close()  # v7.7 LOG-1: truncar log al arranque
log.info("v7.5 D10: RotatingFileHandler instalado en %s (max 10MB, 3 backups)", _serve_log_path)

# ============================================================
# v8.0 R1-R5 (C-04/C-05): GUARDIA DE DISPONIBILIDAD POR HTTP REAL.
# Intervención QUIRÚRGICA del ciclo R1-R5 (factor 6: solo 2 zonas —
# precondición dura en la acción y medición en /status; sin estados
# declarados). URL inyectable por parámetro para pruebas: apuntarla a un
# puerto SIN SERVICIO es la configuración real del chequeo, no un mock.
# ============================================================
DEVSERVER_URL = "http://127.0.0.1:3000/"
PROXY_RUTA_URL = "http://127.0.0.1:3000/api/zai-proxy/v1/chat/completions"
WORKER_HEALTH_URL = "http://127.0.0.1:8090/health"
CHEQUEO_TIMEOUT_S = 2.0


def _verificar_servicio(url: str = DEVSERVER_URL, timeout: float = CHEQUEO_TIMEOUT_S, criterio: str = "200"):
    """v8.0 R1-R5 (C-04/C-05): verifica un servicio por HTTP REAL (GET).
    criterio "200": disponible si HTTP 200 (health/raíz); "no404": disponible
    si HTTP != 404 (ruta montada — criterio E-09 del arranque oficial: la ruta
    POST-only del proxy N2 responde GET con 405 cuando está montada).
    Devuelve la tupla (disponible: bool, detalle: str).
    """
    try:
        import urllib.request, urllib.error
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "czai-daemon-guardia"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            codigo = resp.status
    except urllib.error.HTTPError as e:
        codigo = e.code
    except Exception as e:  # conexión rechazada, timeout, DNS, ...
        return False, f"GET {url} -> sin respuesta ({e})"
    disponible = (codigo == 200) if criterio == "200" else (codigo != 404)
    return disponible, f"GET {url} -> HTTP {codigo}"


# ============================================================
# v7.9 F4 (C-05 / BC-05): endpoints de bloques — catálogo, baremo,
# pre-filtro estático y cumplimentación de pT (DATO declarado, NH21).
# ------------------------------------------------------------
# Las antiguas tareas W1 (resumen) y W2-fusionado (extract) del worker
# bun migran a endpoints del daemon (spec v7.9 §3.6.4; plan F4). Cada
# endpoint declara catálogo y baremo como constante de módulo (el baremo
# viaja a la pT como ``baremo_aplicado`` — BC-08.2); el pre-filtro
# estático barato (longitud/secciones/prohibidos) vive AQUÍ (BC-08.1) y
# actúa ANTES del Crítico central único (pipeline_w3.py, vía cascada).
# Regla de hierro (I-3): generación SOLO LLM por la ÚNICA puerta
# (``CascadaAccesoLLM.procesar_tarea_generacion``) — sin fallback
# determinista en estos endpoints.
# ============================================================

ENDPOINTS_BLOQUES = {
    "/generar-resumen-bloque": {
        "tipo": "resumen_bloque",
        "artefacto": "RESUMEN",
        # Baremo (dato): semántica de la antigua W1 del worker — párrafo
        # único de 600-900 chars sin etiquetas (composición propia v7.9).
        "baremo": {
            "min_len": 600,
            "max_len": 900,
            "oraciones_exactas": 4,
            "secciones": [],
            "prohibidos": [
                "Decisiones destacadas:", "Tema central:", "__", "TODO", "TBD",
            ],
        },
    },
    "/generar-extract-bloque": {
        "tipo": "extract_bloque",
        "artefacto": "extract",
        # Baremo (dato): JSON único con las 3 piezas de la antigua
        # W2-fusionado (nombre/decisiones/temas).
        "baremo": {
            "min_len": 20,
            "secciones": ["nombre", "decisiones", "temas"],
            "prohibidos": ["__", "TODO", "TBD"],
        },
    },
}

# v7.9 F4 (NH21): umbrales como configuración de módulo (no en la lógica).
RESUMEN_BLOQUE_MAX_ENTRADA = 50000  # tope de entrada del bloque (W1 worker)
RESPONSES_DIRNAME = "_responses"  # canal de bloques (compat física BC-05.3)


def _iso_now() -> str:
    """v7.9 F4: sello ISO-8601 UTC (portable, NH29)."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _prompt_resumen_bloque(contenido_bloque: str, feedback_critico: str = "") -> str:
    """v7.9 F4 (i): compone el prompt de resumen (antigua W1 del worker).

    Composición PROPIA v7.9 con la semántica del golden master (párrafo
    único 600-900 chars, 4 oraciones con estructura fija, etiquetas
    prohibidas) — sin copiar cadenas muertas del worker (BC-04.1).
    """
    reglas = [
        "Lee el siguiente bloque de intercambios entre un Director y un agente",
        "y genera UN resumen con estas reglas rígidas:",
        "",
        "FORMATO OBLIGATORIO:",
        "- Un único párrafo de texto natural (sin secciones, listas ni numeración).",
        "- Longitud entre 600 y 900 caracteres.",
        "- Exactamente 4 oraciones, separadas por punto y seguido.",
        "- Sin negritas, sin MAYÚSCULAS sostenidas, sin emojis, sin código ni rutas.",
        "- Prohibido usar etiquetas tipo 'Decisiones destacadas:' o 'Tema central:'.",
        "",
        "ESTRUCTURA DE LAS 4 ORACIONES:",
        "1. Tema central del bloque (qué se discutió).",
        "2. Decisiones principales tomadas (si no hay: 'sin decisiones formales').",
        "3. Temas específicos mencionados (2-3 keywords).",
        "4. Tipo de actividad (debugging/diseño/implementación/discusión).",
    ]
    if feedback_critico:
        reglas += [
            "",
            "CORRECCIÓN OBLIGATORIA del Crítico (iteración previa rechazada):",
            str(feedback_critico),
        ]
    cuerpo = str(contenido_bloque or "")[:RESUMEN_BLOQUE_MAX_ENTRADA]
    if len(str(contenido_bloque or "")) > RESUMEN_BLOQUE_MAX_ENTRADA:
        cuerpo += "\n...(contenido truncado)..."
    return "\n".join(reglas) + "\n\nBloque:\n" + cuerpo + "\n\nResumen:"


def _prompt_extract_bloque(resumen: str, feedback_critico: str = "") -> str:
    """v7.9 F4 (i): compone el prompt de extracción (antigua W2-fusionado).

    Devuelve EXCLUSIVAMENTE JSON con ``nombre``/``decisiones``/``temas``
    (composición propia v7.9, semántica del golden master).
    """
    reglas = [
        "Basándote en el resumen de un bloque de chat que te doy a continuación,",
        "extrae TRES piezas de información. Devuelve EXCLUSIVAMENTE un JSON",
        "válido con esta forma exacta:",
        "",
        '{"nombre": "<snake_case, max 5 palabras>", "decisiones": '
        '["DECISION: ... | ALCANCE: ..."], "temas": ["tema_uno", "tema_dos"]}',
        "",
        "Reglas:",
        '- "nombre": snake_case, máximo 5 palabras, captura el tema central.',
        '- "decisiones": lista (vacía si no hay decisiones explícitas); cada '
        'item con formato "DECISION: ... | ALCANCE: ...".',
        '- "temas": lista de máximo 5 temas en snake_case.',
        "- Ningún texto fuera del JSON (sin markdown, sin explicaciones).",
    ]
    if feedback_critico:
        reglas += [
            "",
            "CORRECCIÓN OBLIGATORIA del Crítico (iteración previa rechazada):",
            str(feedback_critico),
        ]
    return "\n".join(reglas) + "\n\nResumen:\n" + str(resumen or "") + "\n\nJSON:"


def _parsear_json_tolerante(texto: str):
    """v7.9 F4: parseo JSON tolerante a fences markdown (semántica W2)."""
    import re as _re
    limpio = _re.sub(r"^```(?:json)?\s*", "", str(texto or "").strip(), flags=_re.I)
    limpio = _re.sub(r"\s*```\s*$", "", limpio).strip()
    try:
        return json.loads(limpio)
    except (json.JSONDecodeError, ValueError):
        return None


def prefiltro_resumen_bloque(
    contenido: str, baremo: Optional[dict] = None,
) -> tuple:
    """v7.9 F4 (iii): PRE-FILTRO estático barato del resumen (BC-08.1).

    Chequea longitud, secciones y prohibidos (matiz híbrido conciliado:
    el baremo COMPLETO lo aplica el Crítico central único vía cascada).
    Importable para verificación mecánica sin llamar a la cascada.

    Returns:
        (ok, motivo) — ok=True si pasa el pre-filtro.
    """
    baremo = dict(baremo or ENDPOINTS_BLOQUES["/generar-resumen-bloque"]["baremo"])
    texto = str(contenido or "").strip()
    if not texto:
        return False, "contenido vacío"
    min_len = int(baremo.get("min_len", 0) or 0)
    max_len = int(baremo.get("max_len", 0) or 0)
    if min_len and len(texto) < min_len:
        return False, f"resumen demasiado corto ({len(texto)} < {min_len} chars)"
    if max_len and len(texto) > max_len:
        return False, f"resumen demasiado largo ({len(texto)} > {max_len} chars)"
    for seccion in baremo.get("secciones", []) or []:
        if seccion not in texto:
            return False, f"falta sección: {seccion}"
    for prohibido in baremo.get("prohibidos", []) or []:
        if prohibido in texto:
            return False, f"contiene prohibido: {prohibido}"
    return True, ""


def prefiltro_extract_bloque(
    contenido: str, baremo: Optional[dict] = None,
) -> tuple:
    """v7.9 F4 (iii): PRE-FILTRO estático barato del extract (BC-08.1).

    Exige JSON válido con las secciones-clave del baremo
    (``nombre``/``decisiones``/``temas``) y ausencia de prohibidos.
    """
    baremo = dict(baremo or ENDPOINTS_BLOQUES["/generar-extract-bloque"]["baremo"])
    texto = str(contenido or "").strip()
    if not texto:
        return False, "contenido vacío"
    parseado = _parsear_json_tolerante(texto)
    if not isinstance(parseado, dict):
        return False, "la respuesta no es un JSON válido de objeto"
    for seccion in baremo.get("secciones", []) or []:
        if seccion not in parseado:
            return False, f"falta clave JSON: {seccion}"
    for prohibido in baremo.get("prohibidos", []) or []:
        if prohibido in texto:
            return False, f"contiene prohibido: {prohibido}"
    return True, ""


PREFILTROS_BLOQUES = {
    "/generar-resumen-bloque": prefiltro_resumen_bloque,
    "/generar-extract-bloque": prefiltro_extract_bloque,
}

PROMPTS_BLOQUES = {
    "/generar-resumen-bloque": _prompt_resumen_bloque,
    "/generar-extract-bloque": _prompt_extract_bloque,
}


def cumplimentar_pending_task(pt: dict, endpoint_path: str) -> dict:
    """v7.9 F4 (vi / BC-07.2): EL ENDPOINT cumplimenta una pT incompleta.

    Rellena SOLO los campos ausentes del esquema v2.0 con SU catálogo y
    SU baremo (dato de módulo); no toca los campos presentes (I-11). El
    W3 no completifica por su cuenta (BC-07.1) — la cumplimentación vive
    aquí y la persistencia la hace el llamador vía el módulo único
    ``pending_tasks.py`` (H4).

    Returns:
        La pT cumplimentada (dict completa según ``CAMPOS_OBLIGATORIOS``).

    Raises:
        ValueError: endpoint sin catálogo declarado o pT no-dict.
    """
    from contexto_zai.pending_tasks import (
        CAMPOS_OBLIGATORIOS,
        DEFAULT_MAX_ITER,
        ORDEN_BLOQUES,
    )

    catalogo = ENDPOINTS_BLOQUES.get(endpoint_path)
    if not isinstance(pt, dict):
        raise ValueError(f"v7.9 F4: pT no es dict: {type(pt).__name__}")
    if not catalogo:
        raise ValueError(
            f"v7.9 F4: endpoint {endpoint_path} sin catálogo de cumplimentación"
        )
    cumplida = dict(pt)
    cumplida.setdefault("task_id", f"{catalogo['tipo']}_{_iso_now()}")
    cumplida.setdefault("tipo", catalogo["tipo"])
    defaults = {
        "endpoint": endpoint_path,
        "orden": int(ORDEN_BLOQUES),
        "status": "pendiente",
        "iteracion": 1,
        "max_iter": int(DEFAULT_MAX_ITER),
        "porque_rechazada": "",
        "feedback_historial": [],
        "baremo_aplicado": dict(catalogo["baremo"]),
        "creada_por": "endpoint",
        "creada_en": _iso_now(),
        "resuelta_en": None,
        "resuelta_por": None,
    }
    for campo, valor in defaults.items():
        if campo not in cumplida:
            cumplida[campo] = valor
    faltantes = [c for c in CAMPOS_OBLIGATORIOS if c not in cumplida]
    if faltantes:
        raise ValueError(
            f"v7.9 F4: pT sigue incompleta tras cumplimentación: {faltantes}"
        )
    return cumplida


class PipelineDaemonServer:
    """Mini HTTP server que expone la API pública del proceso contexto_zai.

    Args:
        port: Puerto del servidor (default 8088).
        workspace_dir: Directorio del workspace donde viven _pending_tasks.json
            y _processed_blocks.json.

    Usage:
        >>> server = PipelineDaemonServer(port=8088)
        >>> server.start()
        >>> # El agente CZAI hace POST /ampliar-contexto
        >>> server.stop()
    """

    def __init__(self, port: int = PORT, workspace_dir: Path | str = WORKSPACE_DIR) -> None:
        self._port = port
        self._workspace_dir = Path(workspace_dir)
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        # v7.8 Task 1: lock para acceso thread-safe a archivos compartidos
        # (_daemon_status.json, _pending_tasks.json). ThreadingHTTPServer ya
        # atiende cada request en su propio thread — el lock evita writes
        # concurrentes que corrompan el JSON.
        self._state_lock = threading.Lock()
        log.debug("PipelineDaemonServer inicializado: port=%d workspace=%s", port, self._workspace_dir)

    @property
    def workspace_dir(self) -> Path:
        return self._workspace_dir

    def start(self) -> None:
        """Levanta el servidor HTTP en un thread daemon."""
        if self._server is not None:
            return

        server_self = self

        class Handler(BaseHTTPRequestHandler):
            def _send_json(self, data, status=200):
                body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _read_json_body(self) -> dict:
                length = int(self.headers.get("Content-Length", "0") or "0")
                if length == 0:
                    return {}
                try:
                    raw = self.rfile.read(length).decode("utf-8")
                    return json.loads(raw) if raw.strip() else {}
                except (json.JSONDecodeError, UnicodeDecodeError) as e:
                    raise ValueError(f"body JSON inválido: {e}")

            def do_GET(self):
                if self.path == "/health":
                    self._send_json({"status": "ok", "service": "pipeline-daemon", "port": server_self._port})
                    return
                if self.path == "/pending-tasks":
                    self._send_json(server_self._read_pending_tasks())
                    return
                if self.path == "/status":
                    self._send_json(server_self._read_status())
                    return
                # v7.5 D8 (C-08): camino 2 — acceso del agente a carencias
                if self.path == "/carencias":
                    self._send_json(server_self._read_carencias())
                    return

                # v7.7 END-1..END-5: endpoints individuales para módulos
                if self.path == "/generar-estado":
                    self._send_json(server_self._handle_generar_estado(body))
                    return
                if self.path == "/generar-indice":
                    self._send_json(server_self._handle_generar_indice(body))
                    return
                if self.path == "/generar-decisiones":
                    self._send_json(server_self._handle_generar_decisiones(body))
                    return
                if self.path == "/generar-objetivo":
                    self._send_json(server_self._handle_generar_objetivo(body))
                    return
                if self.path == "/enriquecer-bloque":
                    self._send_json(server_self._handle_enriquecer_bloque(body))
                    return

                # 404
                self._send_json({"error": f"endpoint desconocido: {self.path}"}, status=404)

            def do_POST(self):
                try:
                    body = self._read_json_body()
                except ValueError as e:
                    self._send_json({"error": str(e)}, status=400)
                    return

                if self.path == "/ampliar-contexto":
                    # v8.0 R1-R5 (C-04): la precondición dura devuelve rechazo con motivo.
                    resultado_ac = server_self._handle_ampliar_contexto(body)
                    self._send_json(resultado_ac, status=409 if resultado_ac.get("rechazado") else 200)
                    return
                if self.path == "/pipeline-run":
                    self._send_json(server_self._handle_pipeline_run(body))
                    return
                # v6.19 F6 (autonomía del agente CZAI): endpoint para integrar
                # respuestas de subagentes y finalizar el pipeline (P16-P19).
                if self.path == "/collect-responses":
                    self._send_json(server_self._handle_collect_responses(body))
                    return
                # v6.20 F5: endpoint para generar archivos de recuperación
                if self.path == "/generar-archivos":
                    self._send_json(server_self._handle_generar_archivos(body))
                    return
                # v7.6 F5 (C-05.1, C-05.2, C-05.3, C-05.4): endpoints
                # individuales para generar 00, 01, 02, 03 por separado.
                # El W3 #1 (paso 4) y el W3 #2 (paso 7) los invocan vía
                # ``_invoke_module_endpoint`` (F6) para resolver
                # pending_tasks individuales sin regenerar los demás
                # archivos (C-10).
                if self.path == "/generar-00":
                    self._send_json(server_self._handle_generar_00(body))
                    return
                if self.path == "/generar-01":
                    self._send_json(server_self._handle_generar_01(body))
                    return
                if self.path == "/generar-02":
                    self._send_json(server_self._handle_generar_02(body))
                    return
                if self.path == "/generar-03":
                    self._send_json(server_self._handle_generar_03(body))
                    return
                # v7.4: endpoint para que el Director elija una de las 4 opciones
                # cuando el Flujo 3 (workspace existe + chat_id no coincide) lo
                # requiera. El Orchestrator.activate() devuelve opciones; este
                # endpoint recibe la opción elegida y enruta al ciclo correcto.
                if self.path == "/elegir-opcion-contexto":
                    self._send_json(server_self._handle_elegir_opcion_contexto(body))
                    return

                # v7.7 END-1..END-5: endpoints individuales para módulos
                # v7.7.1 T6: renombrados a endpoints semánticos (un solo endpoint por archivo).
                # Los viejos /generar-00..03 se mantienen como aliases.
                if self.path == "/generar-estado" or self.path == "/generar-00":
                    self._send_json(server_self._handle_generar_estado(body))
                    return
                if self.path == "/generar-indice" or self.path == "/generar-01":
                    self._send_json(server_self._handle_generar_indice(body))
                    return
                if self.path == "/generar-decisiones" or self.path == "/generar-02":
                    self._send_json(server_self._handle_generar_decisiones(body))
                    return
                if self.path == "/generar-objetivo" or self.path == "/generar-03":
                    self._send_json(server_self._handle_generar_objetivo(body))
                    return
                if self.path == "/enriquecer-bloque":
                    self._send_json(server_self._handle_enriquecer_bloque(body))
                    return
                # v7.7.1 T8: endpoints internos (los invoca CicloCriticoEndpoint).
                if self.path == "/generar-estado-interno":
                    self._send_json(server_self._handle_generar_estado_interno(body))
                    return
                if self.path == "/generar-indice-interno":
                    self._send_json(server_self._handle_generar_indice_interno(body))
                    return
                if self.path == "/generar-decisiones-interno":
                    self._send_json(server_self._handle_generar_decisiones_interno(body))
                    return
                if self.path == "/generar-objetivo-interno":
                    self._send_json(server_self._handle_generar_objetivo_interno(body))
                    return
                # v7.9 F4 (C-05/BC-05): endpoints de bloques (antiguas tareas
                # W1/W2 del worker). Generación vía la ÚNICA puerta (cascada),
                # pre-filtro estático propio (BC-08.1) y cumplimentación de
                # pT incompleta (BC-07.2).
                if self.path == "/generar-resumen-bloque":
                    self._send_json(server_self._handle_generar_resumen_bloque(body))
                    return
                if self.path == "/generar-extract-bloque":
                    self._send_json(server_self._handle_generar_extract_bloque(body))
                    return

                # 404
                self._send_json({"error": f"endpoint desconocido: {self.path}"}, status=404)

            def do_OPTIONS(self):
                # CORS preflight
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()

            def log_message(self, format, *args):
                # http.server loguea a stderr por defecto; lo redirigimos a nuestro logger.
                log.info("%s - %s", self.address_string(), format % args)

        # v7.8 Task 1: ThreadingHTTPServer para servir requests en paralelo
        # (antes: servidor bloqueante de un solo hilo — el /health colgaba cuando el
        # pipeline principal estaba corriendo en el mismo proceso).
        self._server = ThreadingHTTPServer(("0.0.0.0", self._port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        log.info("PipelineDaemonServer escuchando en puerto %d (workspace=%s)", self._port, self._workspace_dir)

    def stop(self) -> None:
        """Detiene el servidor HTTP."""
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        log.info("PipelineDaemonServer detenido.")

    # -- Handlers de endpoints -------------------------------------

    def _handle_ampliar_contexto(self, body: dict) -> dict:
        """POST /ampliar-contexto → invoca ampliar_contexto().

        v6.19 F1: chat_id del chat actual.
        v6.20 F6: force_rebuild + workspace_dir aceptados del body.
        v6.20 F7: force_rebuild para autorizar regeneración cuando el hash cambió.
        v8.0 R1-R5 (C-04): PRECONDICIÓN DURA — daemon ON exige dev server ON.
        """
        # v8.0 R1-R5 (C-04): HTTP REAL antes de ejecutar la acción; dev server
        # OFF ⇒ RECHAZA con el motivo (NUNCA auto-encendido del dev server).
        ok_dev, detalle_dev = _verificar_servicio()
        if not ok_dev:
            log.warning("ampliar-contexto RECHAZADO (precondición dura C-04): %s", detalle_dev)
            return {
                "rechazado": True,
                "error": "precondición dura C-04: daemon ON exige dev server ON",
                "motivo": detalle_dev,
                "no_auto_encendido_dev_server": True,
            }
        source_type = body.get("source_type")
        source_path = body.get("source_path")
        if not source_type or not source_path:
            return {"error": "faltan campos obligatorios: source_type, source_path"}
        jwt = body.get("jwt", "")
        metadata = body.get("metadata")
        # v6.19 F1 (P1/P5): chat_id del chat actual.
        chat_id = body.get("chat_id", "") or ""
        if not chat_id and isinstance(metadata, dict):
            chat_id = metadata.get("chat_id", "") or ""
        # v6.20 F6: workspace_dir + force_rebuild
        workspace_dir = body.get("workspace_dir", "")
        force_rebuild = body.get("force_rebuild", False)
        try:
            from contexto_zai.pipeline import ampliar_contexto
            kwargs = {
                "source_type": source_type,
                "source_path": source_path,
                "jwt": jwt,
                "metadata": metadata,
                "chat_id": chat_id,
                "force_rebuild": force_rebuild,
            }
            if workspace_dir:
                kwargs["workspace_dir"] = workspace_dir
            result = ampliar_contexto(**kwargs)
            if not isinstance(result, dict):
                return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
            return result
        except Exception as e:
            log.exception("ampliar_contexto falló")
            return {"error": f"ampliar_contexto falló: {e}"}

    def _handle_collect_responses(self, body: dict) -> dict:
        """POST /collect-responses → v6.19 F6: integra respuestas de subagentes y finaliza.

        El agente CZAI llama este endpoint después de ejecutar las pending_tasks
        de Nivel 3 (vía Task tool). El daemon invoca
        ``SubprocesoArchivos._collect_responses_and_finalize()`` que:
        1. ``CicloW3.collect_responses()`` — integra respuestas en bloques.
        2. Re-verifica bloques incompletos.
        3. Si aún hay → publica nuevas pending_tasks, retorna ``needs_agent_action=True``.
        4. Si todos completos → P16 + P18 + P19 + status=done.
        """
        workspace_dir = body.get("workspace_dir", "")
        if not workspace_dir:
            return {"error": "faltan campos obligatorios: workspace_dir"}
        try:
            # v7.0 modularización: ``_collect_responses_and_finalize`` ahora
            # vive en ``SubprocesoArchivos`` (pipeline_archivos.py). Se
            # re-exporta como función módulo-nivel en ``pipeline.py``.
            from contexto_zai.pipeline import _collect_responses_and_finalize
            result = SubprocesoArchivos._collect_responses_and_finalize(
                workspace_dir=workspace_dir,
            )
            if not isinstance(result, dict):
                return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
            return result
        except Exception as e:
            log.exception("collect_responses falló")
            return {"error": f"collect_responses falló: {e}"}

    def _handle_generar_archivos(self, body: dict) -> dict:
        """POST /generar-archivos → v6.20 F5: genera los 4 archivos de recuperación.

        Llama a ``SubprocesoArchivos._generar_archivos_recuperacion()`` que hace una sola llamada
        al LLM vía cascada con un prompt estructurado para los 4 archivos.

        v7.5.2 F3 (D3/C-19): la invocación es CONDICIONAL — si la fuente
        no es cronológica o no hay intercambios nuevos respecto al
        ``bloque_01.md`` del workspace, no se invoca y se retorna
        ``{"skipped": True, "motivo": "..."}`` (status 200, no error).
        """
        workspace_dir = body.get("workspace_dir", "")
        if not workspace_dir:
            return {"error": "faltan campos obligatorios: workspace_dir"}
        chat_id = body.get("chat_id", "")
        fuente = body.get("fuente") or body.get("exchanges") or []
        try:
            # v7.5.2 F3 (D3): aplicar guard condicional antes de invocar
            # SubprocesoArchivos (cronológico + intercambios nuevos).
            from contexto_zai.pipeline import (
                _es_cronologico as _es_cron,
                _hay_intercambios_nuevos as _hay_nuevos,
            )
            ws_path = Path(workspace_dir)
            if not _es_cron(fuente):
                return {
                    "skipped": True,
                    "motivo": "fuente_no_cronologica",
                    "workspace_dir": workspace_dir,
                }
            if not _hay_nuevos(fuente, ws_path):
                return {
                    "skipped": True,
                    "motivo": "sin_intercambios_nuevos",
                    "workspace_dir": workspace_dir,
                }
            # v7.0 modularización: ``_generar_archivos_recuperacion`` ahora
            # vive en ``SubprocesoArchivos`` (pipeline_archivos.py). Se
            # re-exporta como función módulo-nivel en ``pipeline.py``.
            from contexto_zai.pipeline import _generar_archivos_recuperacion
            result = SubprocesoArchivos._generar_archivos_recuperacion(
                workspace_dir=workspace_dir,
                chat_id=chat_id,
            )
            if not isinstance(result, dict):
                return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
            return result
        except Exception as e:
            log.exception("generar_archivos falló")
            return {"error": f"generar_archivos falló: {e}"}

    def _handle_generar_00(self, body: dict) -> dict:
        """v7.6 F5 (C-05.1): POST /generar-00 → genera sólo 00_estado_actual.md."""
        workspace_dir = body.get("workspace_dir", "") or str(WORKSPACE_DIR)
        chat_id = body.get("chat_id", "")
        try:
            from contexto_zai.pipeline_archivos import SubprocesoArchivos
            result = SubprocesoArchivos._generar_00(
                workspace_dir=workspace_dir, chat_id=chat_id,
            )
            if not isinstance(result, dict):
                return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
            return result
        except Exception as e:
            log.exception("generar-00 falló")
            return {"error": f"generar-00 falló: {e}"}

    def _handle_generar_01(self, body: dict) -> dict:
        """v7.6 F5 (C-05.2): POST /generar-01 → genera sólo 01_indice_recuperacion.md."""
        workspace_dir = body.get("workspace_dir", "") or str(WORKSPACE_DIR)
        try:
            from contexto_zai.pipeline_archivos import SubprocesoArchivos
            result = SubprocesoArchivos._generar_01(workspace_dir=workspace_dir)
            if not isinstance(result, dict):
                return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
            return result
        except Exception as e:
            log.exception("generar-01 falló")
            return {"error": f"generar-01 falló: {e}"}

    def _handle_generar_02(self, body: dict) -> dict:
        """v7.6 F5 (C-05.3): POST /generar-02 → genera sólo 02_decisiones_clave.md."""
        workspace_dir = body.get("workspace_dir", "") or str(WORKSPACE_DIR)
        try:
            from contexto_zai.pipeline_archivos import SubprocesoArchivos
            result = SubprocesoArchivos._generar_02(workspace_dir=workspace_dir)
            if not isinstance(result, dict):
                return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
            return result
        except Exception as e:
            log.exception("generar-02 falló")
            return {"error": f"generar-02 falló: {e}"}

    def _handle_generar_03(self, body: dict) -> dict:
        """v7.6 F5 (C-05.4): POST /generar-03 → genera sólo 03_objetivo_proyecto.md."""
        workspace_dir = body.get("workspace_dir", "") or str(WORKSPACE_DIR)
        try:
            from contexto_zai.pipeline_archivos import SubprocesoArchivos
            result = SubprocesoArchivos._generar_03(workspace_dir=workspace_dir)
            if not isinstance(result, dict):
                return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
            return result
        except Exception as e:
            log.exception("generar-03 falló")
            return {"error": f"generar-03 falló: {e}"}

    def _handle_pipeline_run(self, body: dict) -> dict:
        """POST /pipeline-run → invoca pipeline.run() (unificado, 3 fuentes).

        v7.4: unifica las 3 fuentes del mapa conceptual en un solo endpoint.
        Acepta:
        - Fuente C (chat propio): ``chat_id`` + ``jwt``. Extrae del chat de Z.ai.
        - Fuente A/B (externa): ``source_type`` + ``source_path`` + ``jwt`` opcional.
          Procesa archivo o URL de Z.ai (/s/ o /c/) vía ``ampliar_contexto``.

        El pipeline audita el workspace (P4), decide el flujo (1/2/3) según
        el estado del workspace y el ``chat_id``, y corre los 7 pasos del mapa
        conceptual (auditar → generar bloques → cascada → pending tasks →
        archivos → auditar final → D7).

        Si el Flujo 3 (workspace existe + chat_id no coincide) devuelve 4
        opciones, el Director elige vía ``POST /elegir-opcion-contexto``.
        """
        chat_id = body.get("chat_id", "")
        jwt = body.get("jwt", "")
        source_type = body.get("source_type", "")
        source_path = body.get("source_path", "")
        reason = body.get("reason", "")
        chat_label = body.get("chat_label", "")

        # v7.4: si trae source_type + source_path, es fuente externa (A/B).
        # Enrutar a ampliar_contexto que indexa bloques y luego corre el
        # pipeline completo (P14-P19) sobre el workspace.
        if source_type and source_path:
            try:
                from contexto_zai.pipeline import ampliar_contexto
                result = ampliar_contexto(
                    source_type=source_type,
                    source_path=source_path,
                    jwt=jwt,
                    metadata=body.get("metadata"),
                    chat_id=chat_id,
                    force_rebuild=body.get("force_rebuild", False),
                )
                if not isinstance(result, dict):
                    return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
                # v7.4: ampliar_contexto indexa bloques pero no corre P14-P19.
                # Tras indexar, invocar pipeline.run() para que la cascada +
                # archivos + D7 corran sobre el workspace actualizado.
                if chat_id and jwt:
                    from contexto_zai.pipeline import run as _run
                    run_result = _run(chat_id=chat_id, jwt=jwt, reason=reason or "post-ampliar", chat_label=chat_label)
                    result["pipeline_run"] = {
                        "success": run_result.success,
                        "cycle_used": run_result.cycle_used,
                        "exchanges_processed": run_result.exchanges_processed,
                        "files_generated": run_result.files_generated,
                        "error": run_result.error,
                        "pending_tasks_count": len(run_result.pending_tasks or []),
                    }
                return result
            except Exception as e:
                log.exception("pipeline.run (fuente externa) falló")
                return {"error": f"pipeline.run (fuente externa) falló: {e}"}

        # Fuente C (chat propio): requiere chat_id.
        if not chat_id:
            return {"error": "faltan campos obligatorios: chat_id o (source_type + source_path)"}
        try:
            from contexto_zai.pipeline import run
            result = run(chat_id=chat_id, jwt=jwt, reason=reason, chat_label=chat_label)
            # OrchestratorResult → dict
            # v7.2 F7 (item 2): si el Flujo 3 devuelve opciones, propagarlas.
            response = {
                "success": result.success,
                "cycle_used": result.cycle_used,
                "exchanges_processed": result.exchanges_processed,
                "files_generated": result.files_generated,
                "error": result.error,
                "pending_tasks_count": len(result.pending_tasks or []),
            }
            if result.reason:
                response["reason"] = result.reason
            if result.opciones:
                response["opciones"] = result.opciones
            return response
        except Exception as e:
            log.exception("pipeline.run falló")
            return {"error": f"pipeline.run falló: {e}"}

    def _handle_elegir_opcion_contexto(self, body: dict) -> dict:
        """POST /elegir-opcion-contexto → v7.4: el Director elige una de las 4
        opciones del Flujo 3 (workspace existe + chat_id no coincide).

        Recibe:
        - ``opcion`` (1-4): la opción elegida por el Director.
        - ``chat_id`` + ``jwt`` (para opciones 2 y 4 que requieren extraer del chat).
        - ``source_type`` + ``source_path`` (para opción 3 que requiere fuente externa).
        - ``workspace_dir``: workspace a intervenir.

        Enruta al ciclo correcto:
        - Opción 1 (sobrescribir): ``pipeline.run(force_rebuild=True)``.
        - Opción 2 (actualizar misma fuente): ``pipeline.run()`` incremental.
        - Opción 3 (ampliar otra fuente): ``ampliar_contexto()`` + ``pipeline.run()``.
        - Opción 4 (actualizar desde chat actual): ``pipeline.run()`` incremental.
        """
        opcion = body.get("opcion")
        if opcion is None:
            return {"error": "faltan campos obligatorios: opcion (1-4)"}
        opcion = int(opcion)
        if opcion not in (1, 2, 3, 4):
            return {"error": f"opción inválida: {opcion}. Debe ser 1, 2, 3 o 4."}

        chat_id = body.get("chat_id", "")
        jwt = body.get("jwt", "")
        source_type = body.get("source_type", "")
        source_path = body.get("source_path", "")
        reason = body.get("reason", f"opcion_elegida_{opcion}")
        chat_label = body.get("chat_label", "")

        # v7.8 Task 6d: si no viene chat_id en el body, leerlo del
        # ``_metadata.json`` del workspace. El Director puede elegir una
        # opción sin reenviar el chat_id — el daemon ya lo conoce.
        if not chat_id:
            try:
                _ws_meta = Path(body.get("workspace_dir", "") or str(WORKSPACE_DIR))
                _meta_file = _ws_meta / "_metadata.json"
                if _meta_file.exists():
                    _meta_body = json.loads(_meta_file.read_text(encoding="utf-8"))
                    chat_id = _meta_body.get("chat_id", "") or ""
                    log.info(
                        "v7.8 Task 6d: chat_id leído de _metadata.json: %s",
                        chat_id[:12] if chat_id else "(vacío)",
                    )
            except Exception as _e_meta:
                log.warning("v7.8 Task 6d: leer chat_id de metadata falló: %s", _e_meta)

        try:
            from contexto_zai.pipeline import run, ampliar_contexto

            if opcion == 1:
                # Sobrescribir: recovery con force_rebuild.
                if not chat_id:
                    return {"error": "opción 1 requiere chat_id"}
                result = run(chat_id=chat_id, jwt=jwt, reason=reason, chat_label=chat_label)
                return {
                    "opcion_elegida": 1,
                    "success": result.success,
                    "cycle_used": result.cycle_used,
                    "error": result.error,
                    "pending_tasks_count": len(result.pending_tasks or []),
                }

            if opcion == 2:
                # Actualizar desde la misma fuente (incremental).
                # v7.8 Task 6d: chat_id se lee del metadata si no viene en body.
                # Sin JWT, el orchestrator entra en modo "files-only" (salta el
                # ciclo, va directo a regenerar 00/01/02/03).
                result = run(chat_id=chat_id, jwt=jwt, reason=reason, chat_label=chat_label)
                return {
                    "opcion_elegida": 2,
                    "success": result.success,
                    "cycle_used": result.cycle_used,
                    "error": result.error,
                    "pending_tasks_count": len(result.pending_tasks or []),
                }

            if opcion == 3:
                # Ampliar desde otra fuente.
                if not source_type or not source_path:
                    return {"error": "opción 3 requiere source_type + source_path"}
                amp_result = ampliar_contexto(
                    source_type=source_type,
                    source_path=source_path,
                    jwt=jwt,
                    chat_id=chat_id,
                    force_rebuild=False,
                )
                # Tras ampliar, correr pipeline completo para enriquecer + archivos + D7.
                pipeline_result = None
                if chat_id and jwt:
                    run_result = run(chat_id=chat_id, jwt=jwt, reason=reason, chat_label=chat_label)
                    pipeline_result = {
                        "success": run_result.success,
                        "cycle_used": run_result.cycle_used,
                        "error": run_result.error,
                        "pending_tasks_count": len(run_result.pending_tasks or []),
                    }
                return {
                    "opcion_elegida": 3,
                    "ampliar_result": amp_result,
                    "pipeline_result": pipeline_result,
                }

            if opcion == 4:
                # Actualizar desde el chat actual (incremental).
                if not chat_id:
                    return {"error": "opción 4 requiere chat_id"}
                result = run(chat_id=chat_id, jwt=jwt, reason=reason, chat_label=chat_label)
                return {
                    "opcion_elegida": 4,
                    "success": result.success,
                    "cycle_used": result.cycle_used,
                    "error": result.error,
                    "pending_tasks_count": len(result.pending_tasks or []),
                }

        except Exception as e:
            log.exception("elegir-opcion-contexto falló")
            return {"error": f"elegir-opcion-contexto falló: {e}"}


    def _handle_generar_estado(self, body: dict) -> dict:
        """v7.7.1 T6+T8: genera solo 00_estado_actual.md vía EstadoGenerator.
        Aplica el bucle Crítico (T8) y verifica contenido (T9)."""
        workspace_dir = body.get("workspace_dir", "")
        if not workspace_dir:
            return {"error": "faltan campos: workspace_dir"}
        feedback = body.get("feedback_critico", "")
        try:
            from contexto_zai.pipeline_w3 import CicloCriticoEndpoint
            return CicloCriticoEndpoint.ejecutar(
                endpoint_path="/generar-estado-interno",
                payload={"workspace_dir": workspace_dir, "feedback_critico": feedback},
                workspace_dir=workspace_dir,
                tipo_validador="estado",
                base_url=f"http://localhost:{self._port}",
            )
        except Exception as e:
            log.exception("generar-estado falló")
            return {"error": str(e)}

    def _handle_generar_indice(self, body: dict) -> dict:
        """v7.7.1 T6+T8: genera solo 01_indice_recuperacion.md."""
        workspace_dir = body.get("workspace_dir", "")
        if not workspace_dir:
            return {"error": "faltan campos: workspace_dir"}
        feedback = body.get("feedback_critico", "")
        try:
            from contexto_zai.pipeline_w3 import CicloCriticoEndpoint
            return CicloCriticoEndpoint.ejecutar(
                endpoint_path="/generar-indice-interno",
                payload={"workspace_dir": workspace_dir, "feedback_critico": feedback},
                workspace_dir=workspace_dir,
                tipo_validador="indice",
                base_url=f"http://localhost:{self._port}",
            )
        except Exception as e:
            log.exception("generar-indice falló")
            return {"error": str(e)}

    def _handle_generar_decisiones(self, body: dict) -> dict:
        """v7.7.1 T6+T8: genera solo 02_decisiones_clave.md."""
        workspace_dir = body.get("workspace_dir", "")
        if not workspace_dir:
            return {"error": "faltan campos: workspace_dir"}
        feedback = body.get("feedback_critico", "")
        try:
            from contexto_zai.pipeline_w3 import CicloCriticoEndpoint
            return CicloCriticoEndpoint.ejecutar(
                endpoint_path="/generar-decisiones-interno",
                payload={"workspace_dir": workspace_dir, "feedback_critico": feedback},
                workspace_dir=workspace_dir,
                tipo_validador="decisiones",
                base_url=f"http://localhost:{self._port}",
            )
        except Exception as e:
            log.exception("generar-decisiones falló")
            return {"error": str(e)}

    def _handle_generar_objetivo(self, body: dict) -> dict:
        """v7.7.1 T6+T7+T8: genera solo 03_objetivo_proyecto.md.
        G0.B se genera por LLM (T7). Aplica el bucle Crítico (T8)."""
        workspace_dir = body.get("workspace_dir", "")
        if not workspace_dir:
            return {"error": "faltan campos: workspace_dir"}
        feedback = body.get("feedback_critico", "")
        try:
            from contexto_zai.pipeline_w3 import CicloCriticoEndpoint
            return CicloCriticoEndpoint.ejecutar(
                endpoint_path="/generar-objetivo-interno",
                payload={"workspace_dir": workspace_dir, "feedback_critico": feedback},
                workspace_dir=workspace_dir,
                tipo_validador="objetivo",
                base_url=f"http://localhost:{self._port}",
            )
        except Exception as e:
            log.exception("generar-objetivo falló")
            return {"error": str(e)}

    # v7.7.1 T6+T8: endpoints internos que generan el archivo y lo devuelven
    # para que el Crítico lo valide. El bucle Crítico→endpoint→rechazo vive
    # en CicloCriticoEndpoint.ejecutar (pipeline_w3.py).
    def _handle_generar_estado_interno(self, body: dict) -> dict:
        """v7.7.1 T8: genera 00_estado_actual.md y devuelve contenido para Crítico."""
        workspace_dir = body.get("workspace_dir", "")
        try:
            from contexto_zai.pipeline_archivos import SubprocesoArchivos
            SubprocesoArchivos._generar_00(workspace_dir=workspace_dir, chat_id=body.get("chat_id", ""))
            contenido = (Path(workspace_dir) / "00_estado_actual.md").read_text(encoding="utf-8")
            return {"success": True, "archivo": "00_estado_actual.md", "contenido": contenido[:5000]}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _handle_generar_indice_interno(self, body: dict) -> dict:
        """v7.7.1 T8: genera 01_indice_recuperacion.md y devuelve contenido para Crítico."""
        workspace_dir = body.get("workspace_dir", "")
        try:
            from contexto_zai.pipeline_archivos import SubprocesoArchivos
            SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=workspace_dir)
            contenido = (Path(workspace_dir) / "01_indice_recuperacion.md").read_text(encoding="utf-8")
            return {"success": True, "archivo": "01_indice_recuperacion.md", "contenido": contenido[:5000]}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _handle_generar_decisiones_interno(self, body: dict) -> dict:
        """v7.7.1 T8: genera 02_decisiones_clave.md y devuelve contenido para Crítico."""
        workspace_dir = body.get("workspace_dir", "")
        try:
            from contexto_zai.pipeline_archivos import SubprocesoArchivos
            SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=workspace_dir)
            contenido = (Path(workspace_dir) / "02_decisiones_clave.md").read_text(encoding="utf-8")
            return {"success": True, "archivo": "02_decisiones_clave.md", "contenido": contenido[:5000]}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _handle_generar_objetivo_interno(self, body: dict) -> dict:
        """v7.7.1 T7+T8: genera 03_objetivo_proyecto.md con G0.B por LLM.
        Devuelve contenido para que el Crítico lo valide."""
        workspace_dir = body.get("workspace_dir", "")
        feedback = body.get("feedback_critico", "")
        try:
            from contexto_zai.pipeline_archivos import SubprocesoArchivos
            result = SubprocesoArchivos._generar_objetivo_con_llm(
                workspace_dir=workspace_dir,
                feedback_critico=feedback,
            )
            if not result.get("success"):
                return result
            contenido = (Path(workspace_dir) / "03_objetivo_proyecto.md").read_text(encoding="utf-8")
            return {"success": True, "archivo": "03_objetivo_proyecto.md", "contenido": contenido[:5000]}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _handle_enriquecer_bloque(self, body: dict) -> dict:
        """v7.7 END-5: enriquece un bloque individual vía la lógica existente de CicloW3."""
        workspace_dir = body.get("workspace_dir", "")
        bloque_id = body.get("bloque_id", "")
        if not workspace_dir or not bloque_id:
            return {"error": "faltan campos: workspace_dir, bloque_id"}
        try:
            from contexto_zai.pipeline_w3 import CicloW3
            from contexto_zai.models import ThematicBlock
            bloque = ThematicBlock(filename=f"{bloque_id}.md")
            completado, _ = CicloW3._ciclo_w3(bloque, workspace_dir)
            return {"success": bool(completado), "bloque_id": bloque_id}
        except Exception as e:
            log.exception("enriquecer-bloque falló")
            return {"error": str(e)}

    # ============================================================
    # v7.9 F4 (C-05/BC-05): handlers de los endpoints de bloques.
    # ------------------------------------------------------------
    # Patrón común: (i) composición del prompt (migrada del worker,
    # composición propia); (ii) ÚNICA puerta LLM = cascada
    # (``CascadaAccesoLLM.procesar_tarea_generacion``, BC-03.1) — sin
    # fallback determinista (I-3); (iii) pre-filtro estático propio
    # (BC-08.1, ANTES del crítico central); (iv) escritura física del
    # resultado donde el canal de bloques lo espera (BC-05.3 — RESUMEN:
    # en el bloque + artefactos en ``_responses/``, verificado por
    # ``CicloW3._bloque_esta_completo``); (v) catálogo/baremo declarados
    # como dato (módulo); (vi) pT incompleta → la cumplimenta el
    # endpoint con SU catálogo/baremo y se persiste vía el módulo único
    # (BC-07.2).
    # ============================================================
    def _handle_generar_resumen_bloque(self, body: dict) -> dict:
        """v7.9 F4: POST /generar-resumen-bloque → resumen del bloque (W1)."""
        return self._generar_bloque_generico(body, "/generar-resumen-bloque")

    def _handle_generar_extract_bloque(self, body: dict) -> dict:
        """v7.9 F4: POST /generar-extract-bloque → extract JSON del bloque (W2)."""
        return self._generar_bloque_generico(body, "/generar-extract-bloque")

    def _generar_bloque_generico(self, body: dict, endpoint_path: str) -> dict:
        """v7.9 F4: patrón común de los endpoints de bloques (C-05.k1/k2)."""
        workspace_dir = body.get("workspace_dir") or str(WORKSPACE_DIR)
        catalogo = ENDPOINTS_BLOQUES[endpoint_path]
        tipo = catalogo["tipo"]
        pt = body.get("pending_task") if isinstance(body.get("pending_task"), dict) else {}
        bloque_id = (
            body.get("bloque_id")
            or (pt.get("datos_entrada") or {}).get("bloque_id")
            or ""
        )
        feedback = body.get("feedback_critico") or ""
        try:
            # (vi) BC-07.2: pT incompleta entregada al endpoint → la
            # cumplimenta con SU catálogo/baremo y se persiste (módulo
            # único); comparación JSON antes/después verificable en disco.
            if pt:
                from contexto_zai.pending_tasks import (
                    CAMPOS_OBLIGATORIOS,
                    PendingTasksStore,
                )
                faltantes = [c for c in CAMPOS_OBLIGATORIOS if c not in pt]
                if faltantes:
                    pt_cumplida = cumplimentar_pending_task(pt, endpoint_path)
                    store = PendingTasksStore(workspace_dir)
                    existentes = {
                        t.get("task_id")
                        for t in store.leer().get("tasks", [])
                        if isinstance(t, dict)
                    }
                    if pt_cumplida.get("task_id") in existentes:
                        store.actualizar(pt_cumplida["task_id"], pt_cumplida)
                    else:
                        store.alta(pt_cumplida)
                    log.info(
                        "v7.9 F4 (BC-07.2): pT %s cumplimentada por %s y "
                        "persistida (faltaban %s).",
                        pt_cumplida.get("task_id"), endpoint_path, faltantes,
                    )
                    bloque_id = (
                        bloque_id
                        or (pt_cumplida.get("datos_entrada") or {}).get("bloque_id")
                        or ""
                    )

            # Entrada del artefacto: texto explícito o artefactos previos
            # del canal de bloques (bloque_*.md para resumen;
            # _responses/{id}_resumen.txt para extract).
            entrada = str(body.get("entrada") or "")
            if not entrada and tipo == "resumen_bloque" and bloque_id:
                p_bloque = Path(workspace_dir) / f"{bloque_id}.md"
                if p_bloque.exists():
                    entrada = p_bloque.read_text(encoding="utf-8", errors="ignore")
            if not entrada and tipo == "extract_bloque" and bloque_id:
                p_res = (
                    Path(workspace_dir) / RESPONSES_DIRNAME / f"{bloque_id}_resumen.txt"
                )
                if p_res.exists():
                    entrada = p_res.read_text(encoding="utf-8", errors="ignore")
            if not entrada:
                return {
                    "success": False,
                    "endpoint": endpoint_path,
                    "error": (
                        "sin entrada: falta 'entrada' o 'bloque_id' con el "
                        "artefacto previo del canal de bloques"
                    ),
                }

            # (i) Composición del prompt (con feedback del Crítico si hay).
            prompt = PROMPTS_BLOQUES[endpoint_path](entrada, feedback)

            # (ii) ÚNICA puerta LLM: cascada N0→N1→N2→N3 (BC-03.1).
            from contexto_zai.pipeline_cascada import CascadaAccesoLLM
            cascada = CascadaAccesoLLM(workspace_dir=workspace_dir)
            ok_cascada, texto = cascada.procesar_tarea_generacion(
                prompt=prompt,
                contexto={
                    "workspace_dir": str(workspace_dir),
                    "bloque_id": bloque_id,
                    "endpoint": endpoint_path,
                },
                tipo_validador=tipo,
            )
            if not ok_cascada or not (texto or "").strip():
                # I-3: fallo del LLM → NO se fabrica contenido.
                return {
                    "success": False,
                    "endpoint": endpoint_path,
                    "error": f"cascada no completó {tipo} (ok={ok_cascada})",
                }

            # (iii) Pre-filtro estático barato (BC-08.1; ANTES del crítico).
            ok_pf, motivo_pf = PREFILTROS_BLOQUES[endpoint_path](
                texto, catalogo["baremo"],
            )

            # (iv) Compatibilidad física del canal de bloques (BC-05.3):
            # sólo se escriben artefactos del contenido que pasa el
            # pre-filtro (un rechazo no contamina el bloque).
            escritos = self._escribir_artefactos_bloque(
                workspace_dir, tipo, bloque_id, texto, ok_pf,
            )

            return {
                "success": True,
                "endpoint": endpoint_path,
                "tipo": tipo,
                "bloque_id": bloque_id,
                "contenido": texto,
                "prefiltro_ok": bool(ok_pf),
                "prefiltro_motivo": motivo_pf,
                "artefactos": escritos,
                "resuelta_por": getattr(cascada, "resuelta_por", "") or "",
            }
        except Exception as e:
            log.exception("v7.9 F4: %s falló", endpoint_path)
            return {"success": False, "endpoint": endpoint_path, "error": str(e)}

    def _escribir_artefactos_bloque(
        self,
        workspace_dir: str,
        tipo: str,
        bloque_id: str,
        texto: str,
        prefiltro_ok: bool,
    ) -> list:
        """v7.9 F4 (iv/BC-05.3): escribe el resultado donde el flujo de
        bloques lo espera (compat con ``CicloW3._bloque_esta_completo``).

        - ``resumen_bloque``: ``RESUMEN: <texto>`` al inicio del
          ``bloque_NN.md`` (reemplazando el previo si existía) +
          ``_responses/bloque_NN_resumen.txt``.
        - ``extract_bloque``: ``_responses/bloque_NN_{nombre,decisiones,temas}.txt``.

        Sólo escribe si ``prefiltro_ok`` (un rechazo no contamina el
        bloque). Devuelve la lista de rutas escritas (relativas).
        """
        escritos: list = []
        if not prefiltro_ok or not bloque_id:
            return escritos
        ws = Path(workspace_dir)
        resp_dir = ws / RESPONSES_DIRNAME
        resp_dir.mkdir(parents=True, exist_ok=True)
        try:
            if tipo == "resumen_bloque":
                (resp_dir / f"{bloque_id}_resumen.txt").write_text(
                    texto, encoding="utf-8", newline="\n",
                )
                escritos.append(f"{RESPONSES_DIRNAME}/{bloque_id}_resumen.txt")
                p_bloque = ws / f"{bloque_id}.md"
                if p_bloque.exists():
                    original = p_bloque.read_text(encoding="utf-8", errors="ignore")
                    cuerpo = original
                    if cuerpo.startswith("RESUMEN:"):
                        # Reemplazar el RESUMEN previo (idempotente).
                        partes = cuerpo.split("\n---\n", 1)
                        cuerpo = partes[1].lstrip("\n") if len(partes) > 1 else ""
                    p_bloque.write_text(
                        f"RESUMEN: {texto}\n\n---\n\n{cuerpo}",
                        encoding="utf-8", newline="\n",
                    )
                    escritos.append(f"{bloque_id}.md")
            elif tipo == "extract_bloque":
                parseado = _parsear_json_tolerante(texto) or {}
                nombre = str(parseado.get("nombre", "") or "")
                decisiones = parseado.get("decisiones", []) or []
                temas = parseado.get("temas", []) or []
                (resp_dir / f"{bloque_id}_nombre.txt").write_text(
                    nombre, encoding="utf-8", newline="\n",
                )
                (resp_dir / f"{bloque_id}_decisiones.txt").write_text(
                    "\n".join(str(d) for d in decisiones), encoding="utf-8",
                    newline="\n",
                )
                (resp_dir / f"{bloque_id}_temas.txt").write_text(
                    "\n".join(str(t) for t in temas), encoding="utf-8",
                    newline="\n",
                )
                escritos += [
                    f"{RESPONSES_DIRNAME}/{bloque_id}_nombre.txt",
                    f"{RESPONSES_DIRNAME}/{bloque_id}_decisiones.txt",
                    f"{RESPONSES_DIRNAME}/{bloque_id}_temas.txt",
                ]
        except Exception as e:
            log.warning("v7.9 F4: no se pudieron escribir artefactos: %s", e)
        return escritos

    def _read_pending_tasks(self) -> dict:
        """Lee _pending_tasks.json del workspace."""
        path = self._workspace_dir / "_pending_tasks.json"
        if not path.exists():
            return {"tasks": [], "total": 0}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data
        except (json.JSONDecodeError, ValueError) as e:
            return {"error": f"_pending_tasks.json corrupto: {e}", "tasks": [], "total": 0}

    def _read_carencias(self) -> dict:
        """v7.5 D8 (C-08): devuelve carencias detectadas por el vigilante."""
        ds_path = self._workspace_dir / "_daemon_status.json"
        if not ds_path.exists():
            return {"carencias": [], "total": 0, "status": "unknown"}
        try:
            ds = json.loads(ds_path.read_text(encoding="utf-8"))
            return {
                "carencias": ds.get("carencias", []),
                "total": ds.get("total_carencias", 0),
                "status": ds.get("status", "unknown"),
                "updated_at": ds.get("updated_at", ""),
            }
        except (json.JSONDecodeError, ValueError) as e:
            return {"error": f"_daemon_status.json corrupto: {e}", "carencias": [], "total": 0}

    def _read_status(self) -> dict:
        """Lee _processed_blocks.json y devuelve conteos + disponibilidad MEDIDA por HTTP real (v8.0 R1-R5, C-05)."""
        # v8.0 R1-R5 (C-05): disponibilidad MEDIDA EN CADA LECTURA por HTTP
        # real (sin estados declarados); proxy con criterio E-09 (no404).
        ok_dev, detalle_dev = _verificar_servicio()
        ok_worker, detalle_worker = _verificar_servicio(WORKER_HEALTH_URL)
        ok_proxy, detalle_proxy = _verificar_servicio(PROXY_RUTA_URL, criterio="no404")
        disponibilidad = {
            "devserver": {"disponible": ok_dev, "detalle": detalle_dev},
            "proxy": {"disponible": ok_proxy, "detalle": detalle_proxy},
            "worker": {"disponible": ok_worker, "detalle": detalle_worker},
        }
        path = self._workspace_dir / "_processed_blocks.json"
        if not path.exists():
            return {"completed": 0, "pending": 0, "total": 0, "exists": False, "disponibilidad": disponibilidad}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            blocks = data.get("blocks", [])
            completed = sum(1 for b in blocks if b.get("status") == "completed")
            pending = sum(1 for b in blocks if b.get("status") == "pending")
            return {
                "completed": completed,
                "pending": pending,
                "total": len(blocks),
                "exists": True,
                "disponibilidad": disponibilidad,
            }
        except (json.JSONDecodeError, ValueError) as e:
            return {"error": f"_processed_blocks.json corrupto: {e}", "exists": True, "disponibilidad": disponibilidad}


def _persistir_opciones_caso4(opciones, workspace_dir, lock: Optional[threading.Lock] = None) -> None:
    """v7.5.2 F4 (D1/C-20): persiste las opciones del Caso 4 en ``_daemon_status.json``.

    Cuando ``Orchestrator.activate()`` devuelve ``reason="workspace_exists_chat_id_differs"``
    (Caso 4 — workspace existe + chat_id no coincide), el daemon persiste
    las opciones para que el agente CZAI las lea del archivo (vía
    ``GET /carencias`` o directamente), pregunte al Director y actúe como
    intermediario vía ``POST /elegir-opcion-contexto`` (endpoint ya existente
    — factor 6, NO se toca).

    Args:
        opciones: Lista de opciones (cualquier tipo serializable a JSON).
        workspace_dir: Directorio del workspace donde vive ``_daemon_status.json``.
    """
    from datetime import datetime, timezone
    payload = {
        "status": "waiting_for_agent",
        "motivo": "workspace_exists_chat_id_differs",
        "opciones": list(opciones) if opciones else [],
        "mensaje": (
            "El workspace existe y el chat_id difiere. El Director debe elegir "
            "una de las opciones vía POST /elegir-opcion-contexto."
        ),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    path = Path(workspace_dir) / "_daemon_status.json"
    try:
        # v7.8 Task 1: acquire lock (if provided) to serialize concurrent writes
        # from the HTTP-serving threads and the main pipeline thread.
        _cm = None
        if lock is not None:
            _cm = lock
        else:
            import contextlib as _ctxlib
            _cm = _ctxlib.nullcontext()
        with _cm:
            path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        log.info(
            "v7.5.2 F4 (D1): opciones del Caso 4 persistidas en %s (%d opciones, status=waiting_for_agent).",
            path, len(payload["opciones"]),
        )
    except Exception as e:
        log.warning("v7.5.2 F4 (D1): no se pudo persistir _daemon_status.json: %s", e)


def main() -> int:
    """Entry point del daemon. v7.5 D6+D8: main() dispara pipeline (camino 1) + vigilante.

    D6: dos caminos. Camino 1 = pipeline (main lo dispara). Camino 2 = acceso del agente (HTTP).
    D8: el daemon es vigilante — escanea carencias periódicamente y notifica al agente.
    v7.5.2 F4 (D1): si ``pipeline.run()`` devuelve Caso 4
    (``reason="workspace_exists_chat_id_differs"``), persiste las opciones
    en ``_daemon_status.json`` (``status="waiting_for_agent"``) para que el
    agente las lea y actúe como intermediario con el Director.
    """
    server = PipelineDaemonServer(port=PORT, workspace_dir=WORKSPACE_DIR)
    server.start()
    print(f"[pipeline-daemon] escuchando en puerto {PORT}", flush=True)
    print(f"[pipeline-daemon] workspace_dir={WORKSPACE_DIR}", flush=True)

    # v7.5 D6 (C-06): camino 1 — main() dispara el pipeline al arrancar.
    # El pipeline corre en un hilo daemon para no bloquear el HTTP.
    # v7.7.1 T3: leer chat_id real de _metadata.json (no usar nombre del workspace).
    def _disparar_pipeline():
        try:
            from contexto_zai.pipeline import run as _pipeline_run
            log.info("v7.5 D6: main() disparando pipeline (camino 1)...")
            # v7.7.1 T3: leer chat_id real de _metadata.json del workspace.
            _chat_id_real = ""
            _meta_path = WORKSPACE_DIR / "_metadata.json"
            try:
                if _meta_path.exists():
                    import json as _json_t3
                    _meta_t3 = _json_t3.loads(_meta_path.read_text(encoding="utf-8"))
                    _chat_id_real = _meta_t3.get("chat_id", "") or ""
            except Exception as _e_t3:
                log.warning("v7.7.1 T3: no se pudo leer chat_id de _metadata.json: %s", _e_t3)
            if not _chat_id_real:
                # Sin metadata → Caso 1 (RecoveryCycle). String vacío es correcto.
                log.info("v7.7.1 T3: sin chat_id en metadata — pipeline usará Caso 1 (RecoveryCycle).")
            else:
                log.info("v7.7.1 T3: chat_id real leído de metadata: %s", _chat_id_real[:12])
            result = _pipeline_run(
                chat_id=_chat_id_real,
                jwt="",
                reason="daemon_startup",
                chat_label="daemon",
                workspace_dir=WORKSPACE_DIR,
            )
            # v7.6.1 Bug 3 fix: verificar resultado del pipeline y loguear.
            if result is None:
                log.warning("v7.6.1 Bug3: pipeline retornó None — sin resultado.")
            else:
                _success = getattr(result, "success", False)
                _error = getattr(result, "error", "") or ""
                _reason = getattr(result, "reason", "") or ""
                _pt_count = len(getattr(result, "pending_tasks", None) or [])
                if _success:
                    log.info("v7.5 D6: pipeline completado OK (success=True, pending=%d, reason=%s).",
                             _pt_count, _reason)
                else:
                    log.warning("v7.6.1 Bug3: pipeline completó con FALLO (success=False, "
                                "error=%s, reason=%s, pending=%d).",
                                _error[:200], _reason, _pt_count)
                # v7.5.2 F4 (D1/C-20): si el pipeline devolvió Caso 4 con
                # opciones, persistirlas en _daemon_status.json.
                _opciones = getattr(result, "opciones", None) or []
                if _reason == "workspace_exists_chat_id_differs" and _opciones:
                    _persistir_opciones_caso4(_opciones, WORKSPACE_DIR, lock=server._state_lock)
        except Exception as e:
            log.warning("v7.5 D6: pipeline startup falló (no bloqueante): %s", e)

    threading.Thread(target=_disparar_pipeline, daemon=True).start()

    # v7.5 D8 (C-08): vigilante — escanea carencias cada 30s y notifica al agente.
    vigilante = _VigilanteWorkspace(workspace_dir=WORKSPACE_DIR)
    threading.Thread(target=vigilante.vigilar, daemon=True).start()

    stop = {"flag": False}

    def _on_signal(signum, _frame):
        print(f"[pipeline-daemon] señal {signum} recibida, deteniendo...", flush=True)
        stop["flag"] = True

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    # Bucle de keep-alive
    while not stop["flag"]:
        time.sleep(1.0)

    server.stop()
    print("[pipeline-daemon] servidor detenido. Saliendo.", flush=True)
    return 0


class _VigilanteWorkspace:
    """v7.5.1 C-16: monitor de progreso del proceso.

    Vigila si el pipeline/cascada está progresando entre chequeos. Cuenta
    bloques completos en T1, espera el intervalo, cuenta en T2. Si los
    números no cambiaron → no hay progreso → N1 (Worker Bun) o N2 (proxy)
    está stuck. Esto informa a la cascada que debe mover al siguiente nivel.

    NO marca el estado de espera del agente (eso es exclusivo de N3 de la
    cascada o del D7 final). NO escanea archivos faltantes. NO escribe
    ``_daemon_status.json``.
    """

    def __init__(self, workspace_dir: Path | str, interval: int = 30) -> None:
        self._ws = Path(workspace_dir)
        self._interval = interval
        self._bloques_completos_anterior: int = -1

    def vigilar(self) -> None:
        """Bucle de vigilancia: compara progreso entre intervalos."""
        log.info("v7.5.1 C-16: VigilanteWorkspace arrancado (monitor de progreso, interval=%ds)", self._interval)
        while True:
            try:
                bloques_now = self._contar_bloques_completos()
                if self._bloques_completos_anterior >= 0:
                    if bloques_now > self._bloques_completos_anterior:
                        log.info(
                            "v7.5.1 C-16: progreso detectado — bloques completos: %d → %d (+%d)",
                            self._bloques_completos_anterior, bloques_now,
                            bloques_now - self._bloques_completos_anterior,
                        )
                    elif bloques_now == self._bloques_completos_anterior:
                        log.warning(
                            "v7.7 LOG-3: sin progreso — bloques completos: %d (sin cambio desde último chequeo). "
                            "INFO: workspace ya completo o sin trabajo pendiente.",
                            bloques_now,
                        )
                self._bloques_completos_anterior = bloques_now
            except Exception as e:
                log.warning("v7.5.1 C-16: vigilante falló: %s", e)
            time.sleep(self._interval)

    def _contar_bloques_completos(self) -> int:
        """Cuenta bloques con RESUMEN + 3 archivos auxiliares en el workspace."""
        count = 0
        for p in sorted(self._ws.glob("bloque_*.md")):
            content = p.read_text(encoding="utf-8", errors="ignore")
            if content.startswith("RESUMEN:"):
                block_id = p.stem
                aux_dir = self._ws / "_responses"
                has_aux = (
                    (aux_dir / f"{block_id}_nombre.txt").exists()
                    and (aux_dir / f"{block_id}_decisiones.txt").exists()
                    and (aux_dir / f"{block_id}_temas.txt").exists()
                )
                if has_aux:
                    count += 1
        return count


if __name__ == "__main__":
    sys.exit(main())
