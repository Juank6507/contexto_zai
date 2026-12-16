"""v7.6 F1 (C-11.3) — test: Paso 0 antes de Paso 1, Paso 9 después de Paso 8.

Verifica que ``pipeline.py`` define los bloques etiquetados:
- ``# --- Paso 0: Tareas previas (C-01.3, C-11.1) ---`` al inicio del ``run()``.
- ``# --- Paso 9: Actualización de índices (C-01.4, C-11.2) ---`` al cierre del ``run()``.
- ``_actualizar_indices_final`` helper implementado.

El test es de tipo **inventario** (presencia estructural en el código fuente).
El test integral que lanza el daemon y lee ``serve.log`` se completa tras
F8 (cuando el pipeline de 10 pasos está ensamblado con W3 #1 y W3 #2). El
motor GH-12 v1.9.0 acepta este ciclo de vida (ver plan v7.6 §6 nota GH-12).

NH25: datos reales del workspace — el test lee el fuente de ``pipeline.py``
del propio repo (no mocks, no fixtures sintéticas).

NH29 P5+P6: portable Linux + Windows (usa ``pathlib.Path`` y
``encoding='utf-8'``).
"""
from __future__ import annotations

import sys
from pathlib import Path

# Asegurar que el paquete contexto_zai sea importable (portable, NH29 P1).
_HERE = Path(__file__).resolve().parent
_PKG_ROOT = _HERE.parent.parent  # /home/z/my-project
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))


def test_paso_0_label_existe_en_pipeline_py():
    """C-11.1: el bloque 'Paso 0: Tareas previas' está en pipeline.py."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    assert "Paso 0: Tareas previas" in src, (
        "C-11.1: falta el bloque 'Paso 0: Tareas previas' en pipeline.py"
    )
    assert "[Paso 0]" in src, (
        "C-11.1: falta la marca log '[Paso 0]' en pipeline.py"
    )


def test_paso_9_label_existe_en_pipeline_py():
    """C-11.2: el bloque 'Paso 9: Actualización de índices' está en pipeline.py."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    assert "Paso 9: Actualización de índices" in src, (
        "C-11.2: falta el bloque 'Paso 9: Actualización de índices' en pipeline.py"
    )
    assert "[Paso 9]" in src, (
        "C-11.2: falta la marca log '[Paso 9]' en pipeline.py"
    )


def test_actualizar_indices_final_helper_existe():
    """C-01.4: ``_actualizar_indices_final`` está implementado en ContextoPipeline."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    assert "def _actualizar_indices_final" in src, (
        "C-01.4: falta el helper _actualizar_indices_final en pipeline.py"
    )
    assert "_actualizar_indices_final(workspace_dir, result)" in src, (
        "C-01.4: falta la invocación al helper _actualizar_indices_final en run()"
    )


def test_paso_0_antes_de_paso_1_estructural():
    """C-11.3 (estructural): el bloque 'Paso 0' aparece antes del primer P1.

    Verifica en el fuente de ``pipeline.py`` que la línea que contiene
    ``Paso 0: Tareas previas`` tiene número de línea menor que la primera
    línea que contiene ``P1 inicio``. Esto valida estructuralmente que
    Paso 0 se ejecuta antes que Paso 1 (la auditoría P1).
    """
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    lines = src.splitlines()
    paso_0_lines = [i + 1 for i, l in enumerate(lines) if "Paso 0: Tareas previas" in l]
    p1_lines = [i + 1 for i, l in enumerate(lines) if "P1 inicio" in l]
    assert paso_0_lines, "No se encontró 'Paso 0: Tareas previas' en pipeline.py"
    assert p1_lines, "No se encontró 'P1 inicio' en pipeline.py"
    assert min(paso_0_lines) < min(p1_lines), (
        f"C-11.3: Paso 0 (línea {min(paso_0_lines)}) debe aparecer antes que "
        f"P1 inicio (línea {min(p1_lines)})"
    )


def test_paso_9_despues_de_p17_estructural():
    """C-11.3 (estructural): el bloque 'Paso 9' aparece después del D7 (P17).

    Verifica en el fuente de ``pipeline.py`` que la línea que contiene
    ``Paso 9: Actualización de índices`` tiene número de línea mayor que la
    última línea que contiene ``P17 inicio`` (D7). Esto valida estructuralmente
    que Paso 9 se ejecuta después del D7.
    """
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    lines = src.splitlines()
    paso_9_lines = [i + 1 for i, l in enumerate(lines) if "Paso 9: Actualización de índices" in l]
    p17_lines = [i + 1 for i, l in enumerate(lines) if "P17 inicio" in l]
    assert paso_9_lines, "No se encontró 'Paso 9: Actualización de índices' en pipeline.py"
    assert p17_lines, "No se encontró 'P17 inicio' en pipeline.py"
    assert min(paso_9_lines) > max(p17_lines), (
        f"C-11.3: Paso 9 (línea {min(paso_9_lines)}) debe aparecer después que "
        f"P17 inicio (línea {max(p17_lines)})"
    )


def test_pipeline_py_compila():
    """Sanidad: pipeline.py compila sin errores de sintaxis."""
    import py_compile
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    py_compile.compile(str(pipeline_path), doraise=True)


if __name__ == "__main__":
    test_paso_0_label_existe_en_pipeline_py()
    test_paso_9_label_existe_en_pipeline_py()
    test_actualizar_indices_final_helper_existe()
    test_paso_0_antes_de_paso_1_estructural()
    test_paso_9_despues_de_p17_estructural()
    test_pipeline_py_compila()
    print("OK v7.6 F1 (C-11.3): Paso 0 + Paso 9 aislados en pipeline.py")
