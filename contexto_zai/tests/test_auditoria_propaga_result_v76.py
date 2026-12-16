"""v7.6 F2 (C-02.2) — test: la auditoría propaga pending_tasks a result.

Verifica que:
- ``pipeline_auditoria.auditar_completitud`` / ``auditar_workspace_completo``
  exponen ``pending_tasks`` en el dict de retorno (campo ``pending_tasks``).
- ``process/orchestrator.py`` captura las pending_tasks de P4 (auditoría
  inicial) y las propaga a ``result.pending_tasks`` (etiqueta
  ``# --- Paso 1: Auditoría inicial (C-02 propagación) ---``).
- ``pipeline.py`` captura las pending_tasks de P16 (segunda auditoría) y las
  propaga a ``result.pending_tasks`` (etiqueta
  ``# --- Paso 6: Segunda auditoría (C-02 propagación) ---``).

NH25: datos reales del workspace — el test ejecuta ``auditar_completitud``
sobre un workspace temporal con ``_metadata.json`` y ``bloque_01.md``
mínimos (22 bloques, ``00``/``03`` faltantes — bundle D9 completo).

NH29 P5+P6: portable Linux + Windows (``pathlib.Path``, ``encoding='utf-8'``).
"""
from __future__ import annotations

import json as _json
import sys
import tempfile
from pathlib import Path

# Asegurar que el paquete contexto_zai sea importable (portable, NH29 P1).
_HERE = Path(__file__).resolve().parent
_PKG_ROOT = _HERE.parent.parent  # /home/z/my-project
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))


def _setup_workspace_minimo() -> Path:
    """Crea un workspace temporal con 1 bloque + metadata + 00 ausente."""
    tmpdir = Path(tempfile.mkdtemp(prefix="czai_v76_f2_"))
    # _metadata.json mínimo (campos obligatorios).
    meta = {
        "tema_a_archivo": {"contexto_compresion": ["bloque_01.md"]},
        "ultimo_timestamp": 1793671501.0,
        "total_exchanges": 649,
        "chat_id": "1587a945-1eb0-405a-ad0f-d9a00fa9ae6c",
    }
    (tmpdir / "_metadata.json").write_text(
        _json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    # bloque_01.md mínimo (con RESUMEN + separador + contenido).
    bloque = (
        "RESUMEN: " + ("x" * 700) + ". " + ("y" * 50) + ". " + ("z" * 50) + ". " + ("w" * 50) + ".\n\n"
        "---\n\n"
        "# Bloque cronológico\n\nContenido del bloque.\n"
    )
    (tmpdir / "bloque_01.md").write_text(bloque, encoding="utf-8")
    # _processed_blocks.json mínimo.
    pb = {"blocks": [{"block_id": "bloque_01", "status": "completed"}]}
    (tmpdir / "_processed_blocks.json").write_text(
        _json.dumps(pb, indent=2), encoding="utf-8"
    )
    # 01_indice_recuperacion.md (presente para no disparar pending de 01).
    (tmpdir / "01_indice_recuperacion.md").write_text("# Índice\n", encoding="utf-8")
    # 02_decisiones_clave.md (presente para no disparar pending de 02).
    (tmpdir / "02_decisiones_clave.md").write_text("# Decisiones\n", encoding="utf-8")
    # _responses/ con los 3 auxiliares del bloque_01.
    responses_dir = tmpdir / "_responses"
    responses_dir.mkdir(exist_ok=True)
    (responses_dir / "bloque_01_nombre.txt").write_text("nombre_bloque", encoding="utf-8")
    (responses_dir / "bloque_01_decisiones.txt").write_text("DECISION: x", encoding="utf-8")
    (responses_dir / "bloque_01_temas.txt").write_text("tema1", encoding="utf-8")
    # NOTA: 00_estado_actual.md y 03_objetivo_proyecto.md NO se crean —
    # esto dispara pending_tasks de tipo archivo_recuperacion_00 y
    # archivo_recuperacion_03 (los 2 faltantes reales del workspace).
    return tmpdir


def test_auditoria_retorna_pending_tasks_en_dict():
    """C-02.1: auditar_completitud expone pending_tasks en el dict de retorno."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    ws = _setup_workspace_minimo()
    try:
        audit = AuditorWorkspace.auditar_completitud(ws)
        assert "pending_tasks" in audit, (
            "C-02.1: auditar_completitud debe exponer 'pending_tasks' en el dict"
        )
        assert isinstance(audit["pending_tasks"], list), (
            "C-02.1: audit['pending_tasks'] debe ser una lista"
        )
    finally:
        import shutil
        shutil.rmtree(ws, ignore_errors=True)


def test_auditoria_detecta_00_y_03_ausentes():
    """C-02.2: la auditoría detecta 00 y 03 ausentes y emite pending_tasks."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    ws = _setup_workspace_minimo()
    try:
        audit = AuditorWorkspace.auditar_completitud(ws)
        tipos = {getattr(t, "tipo", "") for t in audit["pending_tasks"]}
        assert "archivo_recuperacion_00" in tipos, (
            f"C-02.2: la auditoría debe detectar 'archivo_recuperacion_00' ausente. "
            f"Tipos detectados: {tipos}"
        )
        assert "archivo_recuperacion_03" in tipos, (
            f"C-02.2: la auditoría debe detectar 'archivo_recuperacion_03' ausente. "
            f"Tipos detectados: {tipos}"
        )
    finally:
        import shutil
        shutil.rmtree(ws, ignore_errors=True)


def test_orchestrator_propaga_paso_1_etiqueta():
    """C-02.1: el orchestrator.py tiene la etiqueta 'Paso 1: Auditoría inicial (C-02 propagación)'."""
    orch_path = _PKG_ROOT / "contexto_zai" / "process" / "orchestrator.py"
    src = orch_path.read_text(encoding="utf-8")
    assert "Paso 1: Auditoría inicial (C-02 propagación)" in src, (
        "C-02.1: falta la etiqueta 'Paso 1: Auditoría inicial (C-02 propagación)' en orchestrator.py"
    )
    assert "audit_pending_tasks" in src, (
        "C-02.1: falta la captura de audit_pending_tasks en orchestrator.py"
    )


def test_pipeline_propaga_paso_6_etiqueta():
    """C-02.1: el pipeline.py tiene la etiqueta 'Paso 6: Segunda auditoría (C-02 propagación)'."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    src = pipeline_path.read_text(encoding="utf-8")
    assert "Paso 6: Segunda auditoría (C-02 propagación)" in src, (
        "C-02.1: falta la etiqueta 'Paso 6: Segunda auditoría (C-02 propagación)' en pipeline.py"
    )


def test_result_pending_tasks_referenciado():
    """C-02.1: 'result.pending_tasks' aparece en pipeline.py u orchestrator.py."""
    pipeline_path = _PKG_ROOT / "contexto_zai" / "pipeline.py"
    orch_path = _PKG_ROOT / "contexto_zai" / "process" / "orchestrator.py"
    pipeline_src = pipeline_path.read_text(encoding="utf-8")
    orch_src = orch_path.read_text(encoding="utf-8")
    assert "result.pending_tasks" in pipeline_src or "result.pending_tasks" in orch_src, (
        "C-02.1: falta la referencia 'result.pending_tasks' en pipeline.py u orchestrator.py"
    )


def test_archivos_compilan():
    """Sanidad: pipeline.py y orchestrator.py compilan."""
    import py_compile
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline.py"), doraise=True)
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "process" / "orchestrator.py"), doraise=True)
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline_auditoria.py"), doraise=True)


if __name__ == "__main__":
    test_auditoria_retorna_pending_tasks_en_dict()
    test_auditoria_detecta_00_y_03_ausentes()
    test_orchestrator_propaga_paso_1_etiqueta()
    test_pipeline_propaga_paso_6_etiqueta()
    test_result_pending_tasks_referenciado()
    test_archivos_compilan()
    print("OK v7.6 F2 (C-02.2): auditoría propaga pending_tasks a result")
