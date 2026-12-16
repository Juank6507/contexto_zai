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
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Optional

# Asegurar que el paquete contexto_zai sea importable.
sys.path.insert(0, "/home/z/my-project")

from config import WORKSPACE_OUTPUT_DIR


PORT = 8088
WORKSPACE_DIR = WORKSPACE_OUTPUT_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
# Logger del daemon (definido ANTES del try/except del RotatingFileHandler
# para que las ramas info/warning dentro del try y del except tengan ``log``
# disponible — bug v7.2 F8 detectado al importar: antes ``log`` se definía
# DESPUÉS del try/except y causaba NameError al cargar el módulo).
log = logging.getLogger("pipeline-daemon")

# v7.2 F8 (item 3): RotatingFileHandler dedicado para ``serve.log``
# (max 10 MB, 3 backups). Escribe además del stream a stdout — no lo
# reemplaza. El Crítico (agente CZAI) inspecciona ``serve.log`` para
# verificar las marcas P1-P19 (criterio I3.1/I3.3).
try:
    from logging.handlers import RotatingFileHandler as _RotatingFileHandler
    _serve_log_path = str(Path(__file__).resolve().parent / "serve.log")
    _serve_log_handler = _RotatingFileHandler(
        _serve_log_path,
        maxBytes=10 * 1024 * 1024,  # 10 MB (10485760 bytes)
        backupCount=3,
        encoding="utf-8",
    )
    _serve_log_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    logging.getLogger().addHandler(_serve_log_handler)
    log.info("v7.2 F8: RotatingFileHandler configurado: %s (10MB, 3 backups)", _serve_log_path)
except Exception as _e_rfh:
    log.warning("v7.2 F8: no se pudo configurar RotatingFileHandler para serve.log: %s", _e_rfh)

# v7.2 F8 (item 3): logger dedicado ``pipeline_pasos`` para las marcas
# P1-P19 (inicio/fin/duracion/resultado). Lo usa ``pipeline.py`` vía
# ``logging.getLogger("pipeline_pasos")`` para emitir las marcas sin
# interferir con los logs existentes (hereda del root logger y escribe
# al RotatingFileHandler + stdout).
pipeline_pasos = logging.getLogger("pipeline_pasos")
pipeline_pasos.setLevel(logging.INFO)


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
        self._server: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None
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
                # 404
                self._send_json({"error": f"endpoint desconocido: {self.path}"}, status=404)

            def do_POST(self):
                try:
                    body = self._read_json_body()
                except ValueError as e:
                    self._send_json({"error": str(e)}, status=400)
                    return

                if self.path == "/ampliar-contexto":
                    self._send_json(server_self._handle_ampliar_contexto(body))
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
                # v7.2 F7 (item 2): endpoint para que el Director elija
                # una de las 4 opciones devueltas por el Caso 4 del
                # Orchestrator. Body JSON: ``{opcion: 1|2|3|4, fuente: ...}``.
                # Enruta al ciclo correcto (recovery_force_rebuild /
                # incremental_misma_fuente / ampliar_otra_fuente /
                # incremental_chat_actual).
                if self.path == "/elegir-opcion-contexto":
                    self._send_json(server_self._handle_elegir_opcion_contexto(body))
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

        self._server = HTTPServer(("0.0.0.0", self._port), Handler)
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
        """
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
            from pipeline import ampliar_contexto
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
        ``_collect_responses_and_finalize()`` que:
        1. ``collect_responses()`` — integra respuestas en bloques.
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
            from pipeline import _collect_responses_and_finalize
            result = _collect_responses_and_finalize(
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

        Llama a ``_generar_archivos_recuperacion()`` que hace una sola llamada
        al LLM vía cascada con un prompt estructurado para los 4 archivos.
        """
        workspace_dir = body.get("workspace_dir", "")
        if not workspace_dir:
            return {"error": "faltan campos obligatorios: workspace_dir"}
        chat_id = body.get("chat_id", "")
        try:
            # v7.0 modularización: ``_generar_archivos_recuperacion`` ahora
            # vive en ``SubprocesoArchivos`` (pipeline_archivos.py). Se
            # re-exporta como función módulo-nivel en ``pipeline.py``.
            from pipeline import _generar_archivos_recuperacion
            result = _generar_archivos_recuperacion(
                workspace_dir=workspace_dir,
                chat_id=chat_id,
            )
            if not isinstance(result, dict):
                return {"error": "resultado inesperado (no es dict)", "raw": str(result)}
            return result
        except Exception as e:
            log.exception("generar_archivos falló")
            return {"error": f"generar_archivos falló: {e}"}

    def _handle_pipeline_run(self, body: dict) -> dict:
        """POST /pipeline-run → invoca pipeline.run()."""
        chat_id = body.get("chat_id")
        jwt = body.get("jwt", "")
        if not chat_id:
            return {"error": "faltan campos obligatorios: chat_id"}
        reason = body.get("reason", "")
        chat_label = body.get("chat_label", "")
        try:
            from pipeline import run
            result = run(chat_id=chat_id, jwt=jwt, reason=reason, chat_label=chat_label)
            # OrchestratorResult → dict
            return {
                "success": result.success,
                "cycle_used": result.cycle_used,
                "exchanges_processed": result.exchanges_processed,
                "files_generated": result.files_generated,
                "error": result.error,
                "reason": getattr(result, "reason", ""),
                "pending_tasks_count": len(result.pending_tasks or []),
                # v7.3 A5: si reason="auditoria_inicial_fallo", comunicar al
                # usuario y esperar decisión continuar/abortar.
                "needs_user_decision": getattr(result, "reason", "") == "auditoria_inicial_fallo",
            }
        except Exception as e:
            log.exception("pipeline.run falló")
            return {"error": f"pipeline.run falló: {e}"}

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

    def _read_status(self) -> dict:
        """Lee _processed_blocks.json y devuelve conteos.

        v7.2 F9 (item 9): expone ``daemon_status`` (de
        ``_daemon_status.json``) incluyendo ``waiting_for_agent``. Cuando
        ``status="waiting_for_agent"``, el agente CZAI debe ejecutar las
        pending_tasks automáticamente (regla A5 worklog sesión 18).
        """
        path = self._workspace_dir / "_processed_blocks.json"
        result: dict = {}
        if not path.exists():
            result.update({"completed": 0, "pending": 0, "total": 0, "exists": False})
        else:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                blocks = data.get("blocks", [])
                completed = sum(1 for b in blocks if b.get("status") == "completed")
                pending = sum(1 for b in blocks if b.get("status") == "pending")
                result.update({
                    "completed": completed,
                    "pending": pending,
                    "total": len(blocks),
                    "exists": True,
                })
            except (json.JSONDecodeError, ValueError) as e:
                result.update({"error": f"_processed_blocks.json corrupto: {e}", "exists": True})

        # v7.2 F9 (item 9): exponer daemon_status (incluyendo
        # ``waiting_for_agent``) en el endpoint ``/status``.
        daemon_status_path = self._workspace_dir / "_daemon_status.json"
        daemon_status_value = ""
        if daemon_status_path.exists():
            try:
                daemon_data = json.loads(daemon_status_path.read_text(encoding="utf-8"))
                daemon_status_value = daemon_data.get("status", "") or ""
                result["daemon_status"] = daemon_data
            except (json.JSONDecodeError, ValueError) as e:
                result["daemon_status_error"] = f"_daemon_status.json corrupto: {e}"
        else:
            result["daemon_status"] = {"status": daemon_status_value}
        result["waiting_for_agent"] = (daemon_status_value == "waiting_for_agent")
        return result

    def _handle_elegir_opcion_contexto(self, body: dict) -> dict:
        """POST /elegir-opcion-contexto → v7.2 F7 (item 2): enruta la opción
        elegida por el Director al ciclo correcto.

        Recibe JSON ``{opcion: 1|2|3|4, fuente: ...}`` (opción 4 no lleva
        fuente). Enruta:

        - Opción 1 (``recovery_force_rebuild``): ``RecoveryCycle`` con
          ``force_rebuild=true`` — sobrescribe el workspace existente.
        - Opción 2 (``incremental_misma_fuente``): ``IncrementalCycle``
          desde la fuente original (leída de ``_metadata.json["source"]``).
        - Opción 3 (``ampliar_otra_fuente``): ``ampliar_contexto(fuente
          nueva)`` — añade sin pisar.
        - Opción 4 (``incremental_chat_actual``): ``IncrementalCycle``
          desde el chat actual (``chat_id`` real).

        El endpoint NO invoca directamente los ciclos — delega en
        ``ContextoPipeline.ampliar_contexto`` / ``run`` que ya existen.
        Retorna el resultado del ciclo o 400 si ``opcion`` es inválido.
        """
        opcion = body.get("opcion")
        if opcion not in (1, 2, 3, 4):
            return {
                "error": (
                    f"opcion inválida: {opcion!r}. Debe ser uno de 1, 2, 3, 4 "
                    "(1=sobrescribir, 2=actualizar misma fuente, "
                    "3=ampliar otra fuente, 4=actualizar desde chat actual)."
                ),
                "status_code": 400,
            }
        fuente = body.get("fuente", "")
        workspace_dir = body.get("workspace_dir", "") or str(self._workspace_dir)
        chat_id = body.get("chat_id", "") or ""
        jwt = body.get("jwt", "") or ""

        log.info(
            "v7.2 F7 /elegir-opcion-contexto: opcion=%s fuente=%r workspace=%s chat=%s",
            opcion, fuente[:80] if isinstance(fuente, str) else fuente,
            workspace_dir, (chat_id or "")[:12],
        )

        try:
            if opcion == 1:
                # Sobrescribir: RecoveryCycle con force_rebuild=true.
                from pipeline import ampliar_contexto as _ampliar
                if not fuente:
                    return {"error": "opción 1 requiere 'fuente' (path al archivo)"}
                source_type = "file"
                source_path = fuente
                # Forzar sobrescritura eliminando _metadata.json para que
                # la comparación hash no salte el RecoveryCycle.
                from pathlib import Path as _P
                meta_path = _P(workspace_dir) / "_metadata.json"
                if meta_path.exists():
                    try:
                        meta_path.unlink()
                    except Exception:
                        pass
                result = _ampliar(
                    source_type=source_type,
                    source_path=source_path,
                    jwt=jwt,
                    workspace_dir=workspace_dir,
                    chat_id=chat_id,
                    force_rebuild=True,
                )
                return {"opcion": 1, "accion": "recovery_force_rebuild", "result": result}
            elif opcion == 2:
                # Actualizar desde la misma fuente: IncrementalCycle desde
                # la fuente original (leída de _metadata.json["source"]).
                from pipeline import run as _run
                result = _run(
                    chat_id=chat_id,
                    jwt=jwt,
                    reason="v7.2 F7 opción 2: actualizar misma fuente",
                    workspace_dir=workspace_dir,
                )
                # Serializar OrchestratorResult.
                return {
                    "opcion": 2,
                    "accion": "incremental_misma_fuente",
                    "result": {
                        "success": getattr(result, "success", False),
                        "cycle_used": getattr(result, "cycle_used", ""),
                        "exchanges_processed": getattr(result, "exchanges_processed", 0),
                        "files_generated": getattr(result, "files_generated", 0),
                        "error": getattr(result, "error", ""),
                        "pending_tasks_count": len(getattr(result, "pending_tasks", []) or []),
                    },
                }
            elif opcion == 3:
                # Ampliar desde otra fuente: ampliar_contexto(fuente nueva).
                from pipeline import ampliar_contexto as _ampliar
                if not fuente:
                    return {"error": "opción 3 requiere 'fuente' (path o link)"}
                source_type = "file"
                source_path = fuente
                result = _ampliar(
                    source_type=source_type,
                    source_path=source_path,
                    jwt=jwt,
                    workspace_dir=workspace_dir,
                    chat_id=chat_id,
                    force_rebuild=False,
                )
                return {"opcion": 3, "accion": "ampliar_otra_fuente", "result": result}
            else:  # opcion == 4
                # Actualizar desde el chat actual: IncrementalCycle desde
                # el chat_id real.
                from pipeline import run as _run
                result = _run(
                    chat_id=chat_id,
                    jwt=jwt,
                    reason="v7.2 F7 opción 4: actualizar desde chat actual",
                    workspace_dir=workspace_dir,
                )
                return {
                    "opcion": 4,
                    "accion": "incremental_chat_actual",
                    "result": {
                        "success": getattr(result, "success", False),
                        "cycle_used": getattr(result, "cycle_used", ""),
                        "exchanges_processed": getattr(result, "exchanges_processed", 0),
                        "files_generated": getattr(result, "files_generated", 0),
                        "error": getattr(result, "error", ""),
                        "pending_tasks_count": len(getattr(result, "pending_tasks", []) or []),
                    },
                }
        except Exception as e:
            log.exception("v7.2 F7 /elegir-opcion-contexto falló")
            return {"error": f"v7.2 F7 /elegir-opcion-contexto falló: {e}"}


def main() -> int:
    """Entry point del daemon. Mantiene el proceso vivo hasta SIGINT/SIGTERM."""
    server = PipelineDaemonServer(port=PORT, workspace_dir=WORKSPACE_DIR)
    server.start()
    print(f"[pipeline-daemon] escuchando en puerto {PORT}", flush=True)
    print(f"[pipeline-daemon] workspace_dir={WORKSPACE_DIR}", flush=True)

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


if __name__ == "__main__":
    sys.exit(main())
