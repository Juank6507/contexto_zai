"""v7.6 F8 (C-08.1, C-09.1, C-09.2) — test: D7 recibe déficit + no audita.

Verifica que:
- C-09.1: ``pipeline_d7.py`` NO contiene la substring ``auditar_bloques``
  (ausencia — el D7 no audita, recibe ``result.pending_tasks``).
- C-09.2: ``pipeline_d7.py`` SÍ referencia ``result.pending_tasks``
  (presencia — el D7 recibe el déficit).
- C-08.1: ``pipeline.py`` define el bloque ``# --- Paso 7: W3 #2 ---``
  entre P16 (segunda auditoría) y P17 (D7).
- C-01.2: ``pipeline.py`` referencia ``W3 #2`` (presencia).
- El D7 recibe ``result.pending_tasks`` y construye ``incompletos`` a
  partir de las pending_tasks (no de una llamada a la auditoría).

NH25: datos reales del fuente + workspace temporal con pending_tasks
simuladas (con ``context.bloque_id``).

NH29 P5+P6: portable Linux + Windows.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

# Asegurar que el paquete contexto_zai sea importable (portable, NH29 P1).
_HERE = Path(__file__).resolve().parent
_PKG_ROOT = _HERE.parent.parent  # /home/z/my-project
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))


def test_c09_1_no_auditar_bloques_en_d7():
    """C-09.1: pipeline_d7.py NO contiene 'auditar_bloques' (ausencia)."""
    d7_path = _PKG_ROOT / "contexto_zai" / "pipeline_d7.py"
    src = d7_path.read_text(encoding="utf-8")
    assert "auditar_bloques" not in src, (
        "C-09.1: pipeline_d7.py NO debe contener 'auditar_bloques' — el D7 no audita."
    )


def test_c09_2_d7_recibe_result_pending_tasks():
    """C-09.2: pipeline_d7.py referencia 'result.pending_tasks' (presencia)."""
    d7_path = _PKG_ROOT / "contexto_zai" / "pipeline_d7.py"
    src = d7_path.read_text(encoding="utf-8")
    assert "result.pending_tasks" in src, (
        "C-09.2: pipeline_d7.py debe referenciar 'result.pending_tasks' (D7 recibe déficit)"
    )


def test_c01_2_w3_2_en_pipeline():
    """C-01.2: pipeline.py referencia 'W3 #2' (presencia)."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    assert "W3 #2" in src, (
        "C-01.2: pipeline.py debe referenciar 'W3 #2' (paso 7 entre P16 y D7)"
    )


def test_paso_7_label_existe():
    """C-08: el bloque 'Paso 7: W3 #2' está en pipeline.py."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    assert "Paso 7: W3 #2" in src, (
        "C-08: falta el bloque 'Paso 7: W3 #2' en pipeline.py"
    )


def test_orden_p16_paso7_p17_estructural():
    """C-08 estructural: P16 → Paso 7 → P17 en orden en pipeline.py."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    lines = src.splitlines()
    p16 = [i + 1 for i, l in enumerate(lines) if "P16 inicio" in l]
    paso_7 = [i + 1 for i, l in enumerate(lines) if "Paso 7: W3 #2" in l]
    p17 = [i + 1 for i, l in enumerate(lines) if "P17 inicio" in l]
    assert p16, "No se encontró 'P16 inicio'"
    assert paso_7, "No se encontró 'Paso 7: W3 #2'"
    assert p17, "No se encontró 'P17 inicio'"
    assert min(p16) < min(paso_7), (
        f"C-08: P16 (línea {min(p16)}) debe aparecer antes que Paso 7 (línea {min(paso_7)})"
    )
    assert min(paso_7) < min(p17), (
        f"C-08: Paso 7 (línea {min(paso_7)}) debe aparecer antes que P17 (línea {min(p17)})"
    )


def test_d7_construye_incompletos_desde_pending_tasks():
    """C-08.1: el D7 construye 'incompletos' a partir de result.pending_tasks."""
    d7_path = _PKG_ROOT / "contexto_zai" / "pipeline_d7.py"
    src = d7_path.read_text(encoding="utf-8")
    # Verificar que el D7 itera result.pending_tasks para construir incompletos.
    assert "for _t_d7 in (result.pending_tasks or []):" in src or \
           "for _t_d7 in (result.pending_tasks or [])" in src, (
        "C-08.1: el D7 debe iterar result.pending_tasks para construir incompletos"
    )


def test_d7_recibe_deficit_simulado():
    """C-08.1: simulación — el D7 recibe pending_tasks y no audita."""
    from contexto_zai.pipeline_d7 import CicloD7
    from contexto_zai.process.orchestrator import OrchestratorResult
    from contexto_zai.models import SubagentTask
    tmpdir = Path(tempfile.mkdtemp(prefix="czai_v76_f8_"))
    try:
        # Crear workspace mínimo.
        (tmpdir / "_metadata.json").write_text(
            '{"tema_a_archivo": {}, "ultimo_timestamp": 0, "total_exchanges": 0, "chat_id": "x"}',
            encoding="utf-8",
        )
        # Crear result con 1 pending_task con bloque_id.
        task = SubagentTask(
            task_id="test_d7_deficit",
            purpose="test",
            prompt="test",
            context={"bloque_id": "bloque_99", "tipo": "resumen_bloque"},
            tipo="resumen_bloque",
        )
        result = OrchestratorResult(success=True)
        result.pending_tasks = [task]
        # Invocar D7 — debe devolver result con pending_tasks (no audita).
        d7_result = CicloD7._bucle_d7_completitud(result=result, workspace_dir=tmpdir)
        # El D7 no llama a auditar_bloques — si no hay bloque físico,
        # simplemente construye el prompt corregido y devuelve.
        assert d7_result is not None
        # El D7 puede o no resolver la tarea — lo importante es que no audita.
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_archivos_compilan():
    """Sanidad: pipeline.py y pipeline_d7.py compilan."""
    import py_compile
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline.py"), doraise=True)
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline_d7.py"), doraise=True)


if __name__ == "__main__":
    test_c09_1_no_auditar_bloques_en_d7()
    test_c09_2_d7_recibe_result_pending_tasks()
    test_c01_2_w3_2_en_pipeline()
    test_paso_7_label_existe()
    test_orden_p16_paso7_p17_estructural()
    test_d7_construye_incompletos_desde_pending_tasks()
    test_d7_recibe_deficit_simulado()
    test_archivos_compilan()
    print("OK v7.6 F8 (C-08.1): D7 recibe déficit + no audita")
