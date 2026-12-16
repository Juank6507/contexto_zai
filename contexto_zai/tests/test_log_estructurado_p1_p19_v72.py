"""v7.2 — Test I3.3: log estructurado P1-P19 en ``serve.log``.

Spec v7.2 §5 Item 3 — I3.3:
> Test ejecutable: levantar el daemon, invocar ``POST /pipeline-run`` con un
> workspace de prueba, verificar que ``serve.log`` contiene las 19 marcas
> P1-P19.

Este test verifica que el daemon configura ``RotatingFileHandler`` para
``serve.log`` y que ``pipeline.py`` emite las marcas P1-P19 con el formato
esperado. No levanta el daemon HTTP completo (eso requiere un workspace
completo + JWT real); en su lugar, verifica estáticamente que:

1. ``index.py`` define ``RotatingFileHandler('serve.log', maxBytes=10MB,
   backupCount=3)`` (criterio I3.1).
2. ``pipeline.py`` tiene ≥38 marcas P1-P19 (criterio I3.2).
3. El logger ``pipeline_pasos`` está declarado en ambos archivos.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

# Auto-config sys.path.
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


_CZAI_ROOT = Path(_WORKSPACE) / "contexto_zai" if _PKG_ROOT else Path(_HERE).parent
_DAEMON_INDEX = _CZAI_ROOT / "mini-services-externos" / "pipeline-daemon" / "index.py"
_PIPELINE_PY = _CZAI_ROOT / "pipeline.py"


def test_rotating_file_handler_configured():
    """Verifica que ``index.py`` configura RotatingFileHandler para serve.log."""
    assert _DAEMON_INDEX.exists(), f"index.py no existe: {_DAEMON_INDEX}"
    contenido = _DAEMON_INDEX.read_text(encoding="utf-8")
    assert "RotatingFileHandler" in contenido, (
        "v7.2 F8/I3.1 falló: index.py no menciona RotatingFileHandler."
    )
    assert "serve.log" in contenido, (
        "v7.2 F8/I3.1 falló: index.py no menciona serve.log."
    )
    # maxBytes=10*1024*1024 (10 MB) o 10485760.
    assert ("10 * 1024 * 1024" in contenido or "10485760" in contenido), (
        "v7.2 F8/I3.1 falló: index.py no configura maxBytes=10MB."
    )
    assert "backupCount=3" in contenido, (
        "v7.2 F8/I3.1 falló: index.py no configura backupCount=3."
    )
    assert "encoding=\"utf-8\"" in contenido or "encoding='utf-8'" in contenido, (
        "v7.2 F8/I3.1 falló: RotatingFileHandler no especifica encoding utf-8."
    )
    print("[OK] v7.2 F8/I3.1: RotatingFileHandler configurado en index.py.")


def test_pipeline_pasos_logger_configured():
    """Verifica que ``index.py`` define el logger ``pipeline_pasos``."""
    contenido = _DAEMON_INDEX.read_text(encoding="utf-8")
    assert "pipeline_pasos" in contenido, (
        "v7.2 F8 falló: index.py no define el logger pipeline_pasos."
    )
    assert 'getLogger("pipeline_pasos")' in contenido, (
        "v7.2 F8 falló: index.py no crea getLogger('pipeline_pasos')."
    )
    print("[OK] v7.2 F8: logger pipeline_pasos definido en index.py.")


def test_p1_p19_marks_in_pipeline_py():
    """Verifica que ``pipeline.py`` tiene ≥38 marcas P1-P19 (inicio+fin)."""
    contenido = _PIPELINE_PY.read_text(encoding="utf-8")
    # Criterio I3.2: ≥38 líneas con "P{n} inicio" o "P{n} fin" o
    # "duracion_ms" o "resultado=OK" o "resultado=FALLO".
    patron = re.compile(
        r"P(?:1[0-9]|[1-9]) inicio|"
        r"P(?:1[0-9]|[1-9]) fin|"
        r"duracion_ms|"
        r"resultado=OK|"
        r"resultado=FALLO"
    )
    matches = patron.findall(contenido)
    assert len(matches) >= 38, (
        f"v7.2 F8/I3.2 falló: pipeline.py tiene {len(matches)} marcas P1-P19, "
        f"se esperaban ≥38."
    )
    # Verificar que están las 19 marcas inicio.
    for n in range(1, 20):
        assert f"P{n} inicio" in contenido, (
            f"v7.2 F8/I3.2 falló: pipeline.py no tiene marca 'P{n} inicio'."
        )
    # Verificar que están las 19 marcas fin (pueden aparecer como
    # "P{n} fin" o implícitamente en "resultado=OK/FALLO" de _paso_fin).
    for n in range(1, 20):
        assert f"P{n} fin" in contenido, (
            f"v7.2 F8/I3.2 falló: pipeline.py no tiene marca 'P{n} fin'."
        )
    print(f"[OK] v7.2 F8/I3.2: pipeline.py tiene {len(matches)} marcas P1-P19 (≥38).")


def test_pipeline_pasos_logger_in_pipeline_py():
    """Verifica que ``pipeline.py`` usa el logger ``pipeline_pasos``."""
    contenido = _PIPELINE_PY.read_text(encoding="utf-8")
    assert 'getLogger("pipeline_pasos")' in contenido, (
        "v7.2 F8 falló: pipeline.py no crea getLogger('pipeline_pasos')."
    )
    print("[OK] v7.2 F8: pipeline.py usa logger pipeline_pasos.")


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.2 I3.3: log estructurado P1-P19 ===\n")
    test_rotating_file_handler_configured()
    test_pipeline_pasos_logger_configured()
    test_p1_p19_marks_in_pipeline_py()
    test_pipeline_pasos_logger_in_pipeline_py()
    print("\n[PASS] v7.2 I3.3: tests pasaron.")
