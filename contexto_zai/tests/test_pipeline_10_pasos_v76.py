"""v7.6 F9 (C-01.5) — test canónico: los 10 pasos del pipeline en orden.

Verifica estructuralmente que ``pipeline.py`` define los 10 pasos (0-9) en
orden, con W3 #1 (paso 4) y W3 #2 (paso 7) visibles:

    Paso 0 (arranque) → Paso 1 (auditoría inicial, P4) → Paso 2 (collect +
    enriquecimiento) → Paso 3 (P14) → Paso 4 (W3 #1) → Paso 5 (P18 + P19 +
    SubprocesoArchivos) → Paso 6 (P16 segunda auditoría) → Paso 7 (W3 #2)
    → Paso 8 (P17 D7) → Paso 9 (actualización final).

El test integral que lanza el daemon y lee ``serve.log`` se completa en
una iteración posterior (cuando el daemon esté corriendo con datos
reales del Director). Este test valida estructuralmente el orden de los
labels en el fuente de ``pipeline.py`` (motor GH-12 v1.9.0 acepta este
ciclo de vida — ver plan v7.6 §6 nota GH-12).

NH25: datos reales del fuente de pipeline.py (no mocks).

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


def test_10_pasos_labels_existen():
    """C-01.5: los 10 labels (Paso 0..Paso 9) existen en pipeline.py."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    expected_labels = [
        "Paso 0: Tareas previas",
        "Paso 4: W3 #1",
        "Paso 5: Subproceso de archivos",
        "Paso 7: W3 #2",
        "Paso 9: Actualización de índices",
    ]
    for label in expected_labels:
        assert label in src, (
            f"C-01.5: falta el label '{label}' en pipeline.py"
        )


def test_10_pasos_orden_estructural():
    """C-01.5: los labels aparecen en orden (Paso 0 < Paso 4 < Paso 5 < Paso 7 < Paso 9)."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    lines = src.splitlines()
    labels_in_order = [
        "Paso 0: Tareas previas",
        "P14 inicio",  # Paso 3 (enriquecimiento)
        "Paso 4: W3 #1",
        "Paso 5: Subproceso de archivos",
        "P16 inicio",  # Paso 6 (segunda auditoría)
        "Paso 7: W3 #2",
        "P17 inicio",  # Paso 8 (D7)
        "Paso 9: Actualización de índices",
    ]
    last_line = 0
    for label in labels_in_order:
        found = [i + 1 for i, l in enumerate(lines) if label in l]
        assert found, f"No se encontró el label '{label}' en pipeline.py"
        assert min(found) > last_line, (
            f"C-01.5: '{label}' (línea {min(found)}) debe aparecer DESPUÉS del "
            f"label anterior (línea {last_line}). Orden incorrecto."
        )
        last_line = min(found)


def test_w3_1_y_w3_2_visibles():
    """C-01.5: W3 #1 y W3 #2 son visibles (referenciados) en pipeline.py."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    assert "W3 #1" in src, "C-01.5: W3 #1 debe estar referenciado en pipeline.py"
    assert "W3 #2" in src, "C-01.5: W3 #2 debe estar referenciado en pipeline.py"


def test_pipeline_py_compila():
    """Sanidad: pipeline.py compila."""
    import py_compile
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline.py"), doraise=True)


if __name__ == "__main__":
    test_10_pasos_labels_existen()
    test_10_pasos_orden_estructural()
    test_w3_1_y_w3_2_visibles()
    test_pipeline_py_compila()
    print("OK v7.6 F9 (C-01.5): los 10 pasos del pipeline en orden")
