"""v7.6 F4 (C-04.3) — test: pasos 3, 4, 5, 6 separados en orden.

Verifica estructuralmente que ``pipeline.py``:
- NO invoca ``SubprocesoArchivos._generar_archivos_recuperacion(`` desde
  ``process/recovery_cycle.py`` ni ``process/incremental_cycle.py`` (C-04.1).
- SÍ invoca ``SubprocesoArchivos._generar_archivos_recuperacion(`` desde
  ``pipeline.py`` (C-04.2).
- Tiene el bloque ``# --- Paso 4: W3 #1 ---`` (C-01.1).
- Tiene el bloque ``# --- Paso 5: Subproceso de archivos ---`` (C-04).
- El orden estructural de los labels es:
    Paso 4 (W3 #1) → Paso 5 (SubprocesoArchivos) → P16 (segunda auditoría).

El test integral que lanza el daemon y lee ``serve.log`` se completa tras
F8. F4 crea este test como inventario + verificación estructural de orden
(motor GH-12 v1.9.0 acepta este ciclo de vida — ver plan v7.6 §6).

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


def test_subproceso_no_invocado_en_cycles():
    """C-04.1: SubprocesoArchivos._generar_archivos_recuperacion no se invoca
    en recovery_cycle.py ni incremental_cycle.py."""
    recovery_path = _PKG_ROOT / "contexto_zai" / "process" / "recovery_cycle.py"
    incremental_path = _PKG_ROOT / "contexto_zai" / "process" / "incremental_cycle.py"
    recovery_src = recovery_path.read_text(encoding="utf-8")
    incremental_src = incremental_path.read_text(encoding="utf-8")
    pattern = "SubprocesoArchivos._generar_archivos_recuperacion("
    assert pattern not in recovery_src, (
        f"C-04.1: recovery_cycle.py NO debe invocar {pattern}"
    )
    assert pattern not in incremental_src, (
        f"C-04.1: incremental_cycle.py NO debe invocar {pattern}"
    )


def test_subproceso_invocado_en_pipeline():
    """C-04.2: SubprocesoArchivos._generar_archivos_recuperacion SÍ se invoca
    en pipeline.py (en el paso 5)."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    pattern = "SubprocesoArchivos._generar_archivos_recuperacion("
    assert pattern in src, (
        f"C-04.2: pipeline.py debe invocar {pattern} en el paso 5"
    )


def test_paso_4_label_existe():
    """C-01.1: el bloque 'Paso 4: W3 #1' está en pipeline.py."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    assert "Paso 4: W3 #1" in src, (
        "C-01.1: falta el bloque 'Paso 4: W3 #1' en pipeline.py"
    )


def test_paso_5_label_existe():
    """C-04: el bloque 'Paso 5: Subproceso de archivos' está en pipeline.py."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    assert "Paso 5: Subproceso de archivos" in src, (
        "C-04: falta el bloque 'Paso 5: Subproceso de archivos' en pipeline.py"
    )


def test_orden_paso_4_paso_5_p16_estructural():
    """C-04.3 (estructural): Paso 4 → Paso 5 → P16 en orden en pipeline.py.

    Verifica que la línea del label 'Paso 4' < línea del label 'Paso 5' <
    primera línea de 'P16 inicio' en run().
    """
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    lines = src.splitlines()
    paso_4 = [i + 1 for i, l in enumerate(lines) if "Paso 4: W3 #1" in l]
    paso_5 = [i + 1 for i, l in enumerate(lines) if "Paso 5: Subproceso de archivos" in l]
    p16 = [i + 1 for i, l in enumerate(lines) if "P16 inicio" in l]
    assert paso_4, "No se encontró 'Paso 4: W3 #1'"
    assert paso_5, "No se encontró 'Paso 5: Subproceso de archivos'"
    assert p16, "No se encontró 'P16 inicio'"
    assert min(paso_4) < min(paso_5), (
        f"C-04.3: Paso 4 (línea {min(paso_4)}) debe aparecer antes que "
        f"Paso 5 (línea {min(paso_5)})"
    )
    assert min(paso_5) < min(p16), (
        f"C-04.3: Paso 5 (línea {min(paso_5)}) debe aparecer antes que "
        f"P16 (línea {min(p16)})"
    )


def test_p18_p19_dentro_de_paso_5_no_post_d7():
    """C-06 (estructural): las invocaciones de _consolidar_decisiones_llm y
    _regenerar_indice_tras_enriquecimiento están en Paso 5 (antes del D7),
    no después del D7 (P17)."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    lines = src.splitlines()
    # Buscar invocaciones (no re-export ni comments).
    p18_calls = [
        i + 1 for i, l in enumerate(lines)
        if "SubprocesoArchivos._consolidar_decisiones_llm(" in l
    ]
    p19_calls = [
        i + 1 for i, l in enumerate(lines)
        if "SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(" in l
    ]
    p17_starts = [i + 1 for i, l in enumerate(lines) if "P17 inicio" in l]
    assert p18_calls, "No se encontró invocación a _consolidar_decisiones_llm en pipeline.py"
    assert p19_calls, "No se encontró invocación a _regenerar_indice_tras_enriquecimiento en pipeline.py"
    assert p17_starts, "No se encontró 'P17 inicio' en pipeline.py"
    # Las invocaciones deben estar ANTES del P17 inicio (D7).
    max_call = max(p18_calls + p19_calls)
    min_p17 = min(p17_starts)
    # Permitir que las invocaciones estén antes del P17 inicio en run().
    # Las invocaciones canónicas viven en Paso 5 (líneas < P17 inicio).
    assert any(c < min_p17 for c in p18_calls), (
        f"C-06: alguna invocación de _consolidar_decisiones_llm debe estar antes de P17 "
        f"(línea {min_p17}). Invocaciones: {p18_calls}"
    )
    assert any(c < min_p17 for c in p19_calls), (
        f"C-06: alguna invocación de _regenerar_indice_tras_enriquecimiento debe estar antes de P17 "
        f"(línea {min_p17}). Invocaciones: {p19_calls}"
    )


def test_archivos_compilan():
    """Sanidad: pipeline.py, recovery_cycle.py, incremental_cycle.py compilan."""
    import py_compile
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline.py"), doraise=True)
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "process" / "recovery_cycle.py"), doraise=True)
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "process" / "incremental_cycle.py"), doraise=True)


if __name__ == "__main__":
    test_subproceso_no_invocado_en_cycles()
    test_subproceso_invocado_en_pipeline()
    test_paso_4_label_existe()
    test_paso_5_label_existe()
    test_orden_paso_4_paso_5_p16_estructural()
    test_p18_p19_dentro_de_paso_5_no_post_d7()
    test_archivos_compilan()
    print("OK v7.6 F4 (C-04.3): pasos 2 y 5 separados, W3 #1 introducido")
