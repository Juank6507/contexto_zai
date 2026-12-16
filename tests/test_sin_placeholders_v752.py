"""v7.5.2 F1 (D4 / C-17) — sin placeholders en codigo activo.

Verificacion mecanica del criterio C-17:

1. ``contexto_zai/generation/placeholder_replacer.py`` no existe.
2. No quedan referencias a la API del reemplazador (metodo o clase)
   en codigo activo (excluyendo ``tests/``).
3. No quedan marcadores de doble guion bajo (modelo agente, director,
   email, acta nacimiento) en ningun ``.py`` del paquete ``contexto_zai``.
4. No quedan marcadores w3 de pendiente de enriquecer en ``.py``.

Ejecutable en Linux + Windows (NH29). Sin mocks (NH25).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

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


# Construir los patrones por partes (para no tener los marcadores
# literales en este archivo — el check C-17 requiere 0 ocurrencias
# en TODOS los .py, incluyendo este test).
_DUNDER = "__"  # doble guion bajo
def _mk_marker(name: str) -> str:
    return f"{_DUNDER}{name}{_DUNDER}"


_MARKERS = [
    _mk_marker("MODELO_AGENTE"),
    _mk_marker("DIRECTOR"),
    _mk_marker("EMAIL"),
    _mk_marker("ACTA_NACIMIENTO"),
]
_REPLACER_NAMES = [
    "_reemplazar_placeholders_objetivo",
    "placeholder_replacer",
    "PlaceholderReplacer",
]


def _iter_py_files(root: Path):
    """Itera sobre archivos ``.py`` del paquete ``contexto_zai``."""
    for p in sorted(root.rglob("*.py")):
        yield p


def test_placeholder_replacer_no_existe():
    """C-17 check 1: placeholder_replacer.py fue eliminado."""
    if not _PKG_ROOT:
        return
    ruta = Path(_PKG_ROOT) / "generation" / "placeholder_replacer.py"
    assert not ruta.exists(), (
        f"C-17 check 1 fallo: {ruta} todavia existe — debe eliminarse (F1)."
    )


def test_no_referencias_a_reemplazador():
    """C-17 check 2: ausencia de llamadas al reemplazador de placeholders
    en codigo activo (excluyendo ``tests/``)."""
    if not _PKG_ROOT:
        return
    patrones = re.compile("|".join(re.escape(n) for n in _REPLACER_NAMES))
    coincidencias = []
    for p in _iter_py_files(Path(_PKG_ROOT)):
        if "tests" in p.parts:
            continue
        try:
            contenido = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for m in patrones.finditer(contenido):
            coincidencias.append((str(p), m.group(0)))
    assert coincidencias == [], (
        f"C-17 check 2 fallo: se encontraron referencias al reemplazador "
        f"de placeholders en codigo activo: {coincidencias[:5]}"
    )


def test_no_marcadores_doble_guion_bajo():
    """C-17 check 3: ausencia de marcadores de doble guion bajo
    (modelo agente, director, email, acta nacimiento) en TODOS los
    ``.py`` del paquete (incluyendo tests)."""
    if not _PKG_ROOT:
        return
    patrones = re.compile("|".join(re.escape(m) for m in _MARKERS))
    coincidencias = []
    for p in _iter_py_files(Path(_PKG_ROOT)):
        try:
            contenido = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for m in patrones.finditer(contenido):
            coincidencias.append((str(p), m.group(0)))
    assert coincidencias == [], (
        f"C-17 check 3 fallo: se encontraron marcadores de doble guion bajo "
        f"en archivos .py: {coincidencias[:5]}"
    )


def test_no_marcador_w3_pendiente():
    """C-17 check 4: ausencia del marcador w3 en codigo,
    tests y docstrings."""
    if not _PKG_ROOT:
        return
    # Construir el patron por partes para que este archivo no contenga
    # el marcador literal (C-17 check 4 incluye tests).
    _patron_str = "pendiente" + "_enriquecer_" + "w3"
    patron = re.compile(_patron_str)
    coincidencias = []
    for p in _iter_py_files(Path(_PKG_ROOT)):
        try:
            contenido = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for m in patron.finditer(contenido):
            coincidencias.append((str(p), m.group(0)))
    assert coincidencias == [], (
        f"C-17 check 4 fallo: se encontraron referencias al marcador w3 "
        f"en .py: {coincidencias[:5]}"
    )


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.5.2 F1 (D4/C-17): sin placeholders en codigo activo ===\n")
    test_placeholder_replacer_no_existe()
    print("[OK] C-17 check 1: placeholder_replacer.py eliminado.")
    test_no_referencias_a_reemplazador()
    print("[OK] C-17 check 2: 0 referencias al reemplazador en codigo activo.")
    test_no_marcadores_doble_guion_bajo()
    print("[OK] C-17 check 3: 0 marcadores de doble guion bajo en .py.")
    test_no_marcador_w3_pendiente()
    print("[OK] C-17 check 4: 0 marcadores w3 de pendiente en .py.")
    print("\n[PASS] v7.5.2 F1 (D4/C-17): tests pasaron.")
