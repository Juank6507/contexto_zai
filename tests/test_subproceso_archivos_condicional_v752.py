"""v7.5.2 F3 (D3 / C-19) — SubprocesoArchivos condicional.

Verificación del criterio C-19:

1. ``pipeline.py`` implementa ``_es_cronologico(fuente)`` y
   ``_hay_intercambios_nuevos(fuente, workspace_dir)``.
2. La invocación a ``SubprocesoArchivos._generar_archivos_recuperacion``
   está dentro de un ``if`` (verificación AST).
3. ``_generar_archivos_recuperacion_condicional`` devuelve
   ``{"skipped": True, "motivo": ...}`` cuando la fuente no es
   cronológica o no hay intercambios nuevos; invoca al subproceso
   sólo cuando ambas condiciones se cumplen.

Ejecutable en Linux + Windows (NH29). Usa workspace temporal con
``bloque_01.md`` real (NH25).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

# Auto-config sys.path (portable Windows/Linux).
_HERE = os.path.dirname(os.path.abspath(__file__))
_PKG_ROOT = None
_candidate = _HERE
for _ in range(10):
    if not os.path.isfile(os.path.join(_candidate, "__init__.py")):
        break
    _parent = os.path.dirname(_candidate)
    if not os.path.isfile(os.path.join(_parent, "__init__.py")):
        _PKG_ROOT = _candidate
        break
    _candidate = _parent
if _PKG_ROOT:
    _WORKSPACE = os.path.dirname(_PKG_ROOT)
    if _WORKSPACE not in sys.path:
        sys.path.insert(0, _WORKSPACE)
else:
    _PARENT = os.path.dirname(_HERE)
    if _PARENT not in sys.path:
        sys.path.insert(0, _PARENT)


class _FakeExchange:
    """Exchange mínimo para tests (sin depender de models.Exchange)."""
    def __init__(self, ts: int):
        self.start_timestamp = ts
        self.end_timestamp = ts + 100
        self.timestamp = ts


def test_es_cronologico_true_cuando_hay_timestamps():
    from contexto_zai.pipeline import _es_cronologico
    fuente = [_FakeExchange(1788854700), _FakeExchange(1788941100)]
    assert _es_cronologico(fuente) is True


def test_es_cronologico_false_cuando_no_hay_timestamps():
    from contexto_zai.pipeline import _es_cronologico
    # Sin timestamps (objetos vacíos).
    class _Vacio:
        pass
    fuente = [_Vacio(), _Vacio()]
    assert _es_cronologico(fuente) is False


def test_es_cronologico_false_cuando_fuente_vacia():
    from contexto_zai.pipeline import _es_cronologico
    assert _es_cronologico(None) is False
    assert _es_cronologico([]) is False


def test_hay_intercambios_nuevos_true_cuando_fuente_mas_reciente():
    """La fuente tiene timestamps más recientes que el bloque_01.md."""
    from contexto_zai.pipeline import _hay_intercambios_nuevos
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        # bloque_01.md con período 2026-01-01 (timestamp ~1767225600).
        (ws / "bloque_01.md").write_text(
            "RESUMEN: bloque antiguo\n\n---\n\n"
            "**Período:** 2026-01-01 -> 2026-01-15\n",
            encoding="utf-8",
        )
        # Fuente con timestamps posteriores a 2026-01-01.
        fuente = [_FakeExchange(1788854700)]  # ~2026-09-30
        assert _hay_intercambios_nuevos(fuente, ws) is True


def test_hay_intercambios_nuevos_false_cuando_fuente_mas_antigua():
    """La fuente tiene timestamps más antiguos que el bloque_01.md."""
    from contexto_zai.pipeline import _hay_intercambios_nuevos
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        # bloque_01.md con período 2026-09-30 (timestamp ~1788854700).
        (ws / "bloque_01.md").write_text(
            "RESUMEN: bloque reciente\n\n---\n\n"
            "**Período:** 2026-09-30 -> 2026-10-15\n",
            encoding="utf-8",
        )
        # Fuente con timestamps anteriores a 2026-09-30.
        fuente = [_FakeExchange(1767225600)]  # ~2026-01-01
        assert _hay_intercambios_nuevos(fuente, ws) is False


def test_generar_archivos_recuperacion_condicional_no_invoca_si_no_cronologico():
    """Cuando la fuente no es cronológica, SubprocesoArchivos NO se invoca."""
    from contexto_zai.pipeline import _generar_archivos_recuperacion_condicional
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        # Fuente no cronológica (lista vacía).
        with patch("contexto_zai.pipeline_archivos.SubprocesoArchivos._generar_archivos_recuperacion") as mock_invocar:
            resultado = _generar_archivos_recuperacion_condicional([], ws)
            assert resultado.get("skipped") is True
            assert resultado.get("motivo") == "fuente_no_cronologica"
            mock_invocar.assert_not_called()


def test_generar_archivos_recuperacion_condicional_no_invoca_sin_nuevos():
    """Cuando no hay intercambios nuevos, SubprocesoArchivos NO se invoca."""
    from contexto_zai.pipeline import _generar_archivos_recuperacion_condicional
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        # bloque_01.md muy reciente.
        (ws / "bloque_01.md").write_text(
            "RESUMEN: reciente\n\n---\n\n**Período:** 2026-12-01 -> 2026-12-15\n",
            encoding="utf-8",
        )
        # Fuente cronológica pero con timestamps antiguos.
        fuente = [_FakeExchange(1767225600)]  # ~2026-01-01
        with patch("contexto_zai.pipeline_archivos.SubprocesoArchivos._generar_archivos_recuperacion") as mock_invocar:
            resultado = _generar_archivos_recuperacion_condicional(fuente, ws)
            assert resultado.get("skipped") is True
            assert resultado.get("motivo") == "sin_intercambios_nuevos"
            mock_invocar.assert_not_called()


def test_generar_archivos_recuperacion_condicional_invoca_si_cumple():
    """Cuando la fuente es cronológica y hay intercambios nuevos, SubprocesoArchivos SÍ se invoca."""
    from contexto_zai.pipeline import _generar_archivos_recuperacion_condicional
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        # bloque_01.md antiguo.
        (ws / "bloque_01.md").write_text(
            "RESUMEN: antiguo\n\n---\n\n**Período:** 2026-01-01 -> 2026-01-15\n",
            encoding="utf-8",
        )
        # Fuente cronológica con timestamps posteriores.
        fuente = [_FakeExchange(1788854700)]
        with patch("contexto_zai.pipeline_archivos.SubprocesoArchivos._generar_archivos_recuperacion") as mock_invocar:
            mock_invocar.return_value = {"success": True, "archivos_generados": ["00_estado_actual.md"]}
            resultado = _generar_archivos_recuperacion_condicional(fuente, ws)
            mock_invocar.assert_called_once()
            assert resultado == mock_invocar.return_value


def test_ast_invocacion_dentro_de_if():
    """C-19 check 2 (AST): la invocación a _generar_archivos_recuperacion
    está dentro de un If en pipeline.py."""
    import ast
    ruta = Path(_PKG_ROOT) / "pipeline.py" if _PKG_ROOT else Path(_HERE).parent / "pipeline.py"
    src = ruta.read_text(encoding="utf-8")
    tree = ast.parse(src)
    found = False
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            for w in ast.walk(node):
                if (isinstance(w, ast.Call)
                        and isinstance(w.func, ast.Attribute)
                        and w.func.attr == "_generar_archivos_recuperacion"):
                    found = True
                    break
        if found:
            break
    assert found, (
        "C-19 check 2 fallo: la invocación a _generar_archivos_recuperacion "
        "no está dentro de un If en pipeline.py (AST)."
    )


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.5.2 F3 (D3/C-19): SubprocesoArchivos condicional ===\n")
    test_es_cronologico_true_cuando_hay_timestamps()
    print("[OK] _es_cronologico: True con timestamps.")
    test_es_cronologico_false_cuando_no_hay_timestamps()
    print("[OK] _es_cronologico: False sin timestamps.")
    test_es_cronologico_false_cuando_fuente_vacia()
    print("[OK] _es_cronologico: False con fuente vacía.")
    test_hay_intercambios_nuevos_true_cuando_fuente_mas_reciente()
    print("[OK] _hay_intercambios_nuevos: True cuando fuente > bloque_01.")
    test_hay_intercambios_nuevos_false_cuando_fuente_mas_antigua()
    print("[OK] _hay_intercambios_nuevos: False cuando fuente < bloque_01.")
    test_generar_archivos_recuperacion_condicional_no_invoca_si_no_cronologico()
    print("[OK] Condicional: NO invoca si no cronológico.")
    test_generar_archivos_recuperacion_condicional_no_invoca_sin_nuevos()
    print("[OK] Condicional: NO invoca sin intercambios nuevos.")
    test_generar_archivos_recuperacion_condicional_invoca_si_cumple()
    print("[OK] Condicional: SÍ invoca cuando cumple ambas.")
    test_ast_invocacion_dentro_de_if()
    print("[OK] C-19 check 2 (AST): invocación dentro de If.")
    print("\n[PASS] v7.5.2 F3 (D3/C-19): tests pasaron.")
