"""v7.6 F6 (C-07.2) — test: W3 invoca módulos vía endpoints.

Verifica que:
- ``pipeline_w3.py`` define ``_invoke_module_endpoint`` (helper HTTP).
- ``pipeline_w3.py`` define ``TIPO_A_ENDPOINT_MODULO`` (tabla tipo→endpoint).
- ``CicloW3._resolver_pending_tasks_via_endpoints`` está registrado como
  método de la clase ( alias del helper a nivel módulo).
- ``pipeline_w3.py`` NO instancia directamente ``EstadoGenerator()``,
  ``IndiceGenerator()``, ``DecisionesGenerator()``, ``ObjetivoGenerator()``
  o ``EnrichmentModule()`` (bonus NH18).
- El helper ``_invoke_module_endpoint`` correctamente invoca un endpoint
  HTTP (mockeado) y devuelve la respuesta parseada.

NH25: datos reales — el test mockea el endpoint HTTP con un servidor
HTTP de prueba en un puerto aleatorio (no requiere daemon real).

NH29 P5+P6: portable Linux + Windows (usa ``urllib.request`` stdlib).
"""
from __future__ import annotations

import json as _json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# Asegurar que el paquete contexto_zai sea importable (portable, NH29 P1).
_HERE = Path(__file__).resolve().parent
_PKG_ROOT = _HERE.parent.parent  # /home/z/my-project
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))


def test_invoke_module_endpoint_existe():
    """C-07.1: ``_invoke_module_endpoint`` está definido en pipeline_w3.py."""
    w3_path = _PKG_ROOT / "contexto_zai" / "pipeline_w3.py"
    src = w3_path.read_text(encoding="utf-8")
    assert "def _invoke_module_endpoint" in src, (
        "C-07.1: falta _invoke_module_endpoint en pipeline_w3.py"
    )
    assert "TIPO_A_ENDPOINT_MODULO" in src, (
        "C-07.1: falta TIPO_A_ENDPOINT_MODULO en pipeline_w3.py"
    )


def test_resolver_pending_tasks_via_endpoints_metodo_registrado():
    """C-07.2: ``CicloW3._resolver_pending_tasks_via_endpoints`` está registrado."""
    w3_path = _PKG_ROOT / "contexto_zai" / "pipeline_w3.py"
    src = w3_path.read_text(encoding="utf-8")
    assert "_resolver_pending_tasks_via_endpoints" in src, (
        "C-07.2: falta _resolver_pending_tasks_via_endpoints en pipeline_w3.py"
    )
    # Verificar que está asignado como atributo de CicloW3.
    assert "CicloW3._resolver_pending_tasks_via_endpoints = " in src, (
        "C-07.2: _resolver_pending_tasks_via_endpoints no está registrado como método de CicloW3"
    )


def test_no_instanciacion_directa_generadores():
    """Bonus NH18: pipeline_w3.py NO instancia generadores directamente."""
    w3_path = _PKG_ROOT / "contexto_zai" / "pipeline_w3.py"
    src = w3_path.read_text(encoding="utf-8")
    # Excluir comentarios y strings (búsqueda superficial de llamadas).
    for pattern in [
        "EstadoGenerator()",
        "IndiceGenerator()",
        "DecisionesGenerator()",
        "ObjetivoGenerator()",
        "EnrichmentModule()",
    ]:
        # Buscar sólo en líneas que NO son comentarios.
        for i, line in enumerate(src.splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            assert pattern not in line, (
                f"Bonus NH18: pipeline_w3.py línea {i} instancia {pattern} "
                f"directamente — debe invocar el endpoint del módulo."
            )


def test_invoke_module_endpoint_funciona_con_mock():
    """C-07.2: ``_invoke_module_endpoint`` invoca un endpoint HTTP y parsea respuesta."""
    from contexto_zai.pipeline_w3 import _invoke_module_endpoint

    # Levantar un HTTP server mock en un puerto aleatorio.
    import random
    port = random.randint(9000, 9999)
    received = {"body": None}

    class _MockHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(length).decode("utf-8") if length else ""
            received["body"] = raw
            resp = _json.dumps({"success": True, "archivo_generado": "00_estado_actual.md"})
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp.encode("utf-8"))

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", port), _MockHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        resp = _invoke_module_endpoint(
            "/generar-00",
            {"workspace_dir": "/tmp/test", "chat_id": "abc"},
            base_url=f"http://127.0.0.1:{port}",
            timeout=5.0,
        )
        assert isinstance(resp, dict), f"Resp debe ser dict, got {type(resp)}"
        assert resp.get("success") is True, f"Resp success debe ser True: {resp}"
        assert resp.get("archivo_generado") == "00_estado_actual.md"
        # Verificar que el body se envió como JSON.
        assert received["body"] is not None, "El body no se recibió en el mock"
        body_parsed = _json.loads(received["body"])
        assert body_parsed["workspace_dir"] == "/tmp/test"
        assert body_parsed["chat_id"] == "abc"
    finally:
        server.shutdown()
        server.server_close()


def test_resolver_pending_tasks_via_endpoints_despacha_por_tipo():
    """C-07.2: ``resolver_pending_tasks_via_endpoints`` despacha por tipo."""
    from contexto_zai.pipeline_w3 import (
        TIPO_A_ENDPOINT_MODULO,
        resolver_pending_tasks_via_endpoints_modulo,
    )
    # La tabla de enrutamiento tiene los 4 tipos canónicos.
    assert TIPO_A_ENDPOINT_MODULO["archivo_recuperacion_00"] == "/generar-00"
    assert TIPO_A_ENDPOINT_MODULO["archivo_recuperacion_01"] == "/generar-01"
    assert TIPO_A_ENDPOINT_MODULO["archivo_recuperacion_02"] == "/generar-02"
    assert TIPO_A_ENDPOINT_MODULO["archivo_recuperacion_03"] == "/generar-03"
    # Sin pending_tasks → lista vacía.
    resueltas = resolver_pending_tasks_via_endpoints_modulo([], "/tmp/test")
    assert resueltas == []


def test_pipeline_w3_compila():
    """Sanidad: pipeline_w3.py compila."""
    import py_compile
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline_w3.py"), doraise=True)


if __name__ == "__main__":
    test_invoke_module_endpoint_existe()
    test_resolver_pending_tasks_via_endpoints_metodo_registrado()
    test_no_instanciacion_directa_generadores()
    test_invoke_module_endpoint_funciona_con_mock()
    test_resolver_pending_tasks_via_endpoints_despacha_por_tipo()
    test_pipeline_w3_compila()
    print("OK v7.6 F6 (C-07.2): W3 invoca módulos vía endpoints")
