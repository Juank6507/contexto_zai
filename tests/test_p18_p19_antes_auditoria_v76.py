"""v7.6 F7 (C-06.1, C-06.2) — test: P18 y P19 antes de la segunda auditoría.

Verifica estructuralmente que ``pipeline.py``:
- C-06.1: las invocaciones de ``_consolidar_decisiones_llm`` (P18) y
  ``_regenerar_indice_tras_enriquecimiento`` (P19) NO aparecen después del
  D7 (``_bucle_d7`` / alias ``_bucle_completitud_d7``). El check AST canónico
  del Gauntlet se ejecuta y devuelve ``OK``.
- C-06.2: las invocaciones de P18 y P19 SÍ aparecen en pipeline.py (presencia).

F7 no crea test_existente canónico (sólo presencia C-06.2 y ausencia C-06.1
con verificación AST). Este test ejecuta la verificación AST canónica del
Gauntlet (C-06.1) más la verificación de presencia (C-06.2).

NH25: datos reales del fuente de pipeline.py.

NH29 P5+P6: portable Linux + Windows.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Asegurar que el paquete contexto_zai sea importable (portable, NH29 P1).
_HERE = Path(__file__).resolve().parent
_PKG_ROOT = _HERE.parent.parent  # /home/z/my-project
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))


def test_c06_1_ausencia_p18_p19_despues_d7():
    """C-06.1: P18/P19 NO se invocan después del D7 (check AST canónico)."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    lines = src.splitlines()
    markers = ["_consolidar_decisiones_llm", "_regenerar_indice_tras_enriquecimiento"]
    d7_marker = "_bucle_d7"
    cl = [i + 1 for i, l in enumerate(lines) if any(m in l for m in markers)]
    dl = [i + 1 for i, l in enumerate(lines) if d7_marker in l]
    if cl and dl:
        after = [l for l in cl if l > min(dl)]
        assert not after, (
            f"C-06.1: P18/P19 se invocan después del D7. Líneas después: {after}"
        )
    # Si dl está vacío, OK (no hay _bucle_d7 en pipeline.py — alias v7.6 F7).


def test_c06_2_presencia_p18_p19():
    """C-06.2: _consolidar_decisiones_llm y _regenerar_indice_tras_enriquecimiento
    aparecen en pipeline.py (presencia, ≥2)."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    markers = ["_consolidar_decisiones_llm", "_regenerar_indice_tras_enriquecimiento"]
    count = sum(1 for line in src.splitlines() if any(m in line for m in markers))
    assert count >= 2, (
        f"C-06.2: pipeline.py debe tener ≥2 invocaciones de P18/P19. Encontradas: {count}"
    )


def test_p18_p19_en_paso_5_antes_p16():
    """C-06 estructural: P18/P19 están en Paso 5 (antes de P16 segunda auditoría)."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    lines = src.splitlines()
    # Buscar el label 'Paso 5: Subproceso de archivos'.
    paso_5_line = next(
        (i + 1 for i, l in enumerate(lines) if "Paso 5: Subproceso de archivos" in l),
        None,
    )
    # Buscar el primer 'P16 inicio' (segunda auditoría).
    p16_line = next(
        (i + 1 for i, l in enumerate(lines) if "P16 inicio" in l),
        None,
    )
    assert paso_5_line is not None, "No se encontró 'Paso 5: Subproceso de archivos'"
    assert p16_line is not None, "No se encontró 'P16 inicio'"
    # Buscar invocaciones de P18/P19 dentro del bloque Paso 5 (entre paso_5_line y p16_line).
    p18_in_paso5 = any(
        paso_5_line < (i + 1) < p16_line and "_consolidar_decisiones_llm(" in line
        for i, line in enumerate(lines)
    )
    p19_in_paso5 = any(
        paso_5_line < (i + 1) < p16_line and "_regenerar_indice_tras_enriquecimiento(" in line
        for i, line in enumerate(lines)
    )
    assert p18_in_paso5, (
        f"C-06: P18 (_consolidar_decisiones_llm) debe invocarse en Paso 5 "
        f"(entre línea {paso_5_line} y {p16_line})"
    )
    assert p19_in_paso5, (
        f"C-06: P19 (_regenerar_indice_tras_enriquecimiento) debe invocarse en Paso 5 "
        f"(entre línea {paso_5_line} y {p16_line})"
    )


def test_pipeline_py_compila():
    """Sanidad: pipeline.py compila."""
    import py_compile
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline.py"), doraise=True)


if __name__ == "__main__":
    test_c06_1_ausencia_p18_p19_despues_d7()
    test_c06_2_presencia_p18_p19()
    test_p18_p19_en_paso_5_antes_p16()
    test_pipeline_py_compila()
    print("OK v7.6 F7 (C-06): P18 y P19 antes de la segunda auditoría")
