"""v7.6 F3 (C-03.2) — test: la auditoría compara con la fuente.

Verifica que ``AuditorWorkspace._comparar_bloque_01_con_fuente``:
- Devuelve lista vacía cuando la fuente NO tiene intercambios más recientes
  que el primer exchange del bloque_01 (verde — bloque_01 ya cubre).
- Devuelve 1 pending_task con ``tipo=cobertura_bloques`` cuando la fuente
  SÍ tiene intercambios más recientes (bundle D9 completo).
- ``auditar_workspace_completo`` invoca al helper y fusiona el resultado.

NH25: datos reales del workspace — workspace temporal con bloque_01.md
mínimo (formato ``**Período:** YYYY-MM-DD -> ...``) y _metadata.json con
``ultimo_timestamp`` y ``chat_id=1587a945-1eb0-405a-ad0f-d9a00fa9ae6c``.

NH29 P5+P6: portable Linux + Windows.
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


def _setup_workspace(ultimo_ts: float, primer_fecha_bloque: str = "2026-01-01") -> Path:
    """Crea un workspace temporal con bloque_01 + metadata + 00/01/02/03.

    Args:
        ultimo_ts: valor de ``ultimo_timestamp`` en _metadata.json.
        primer_fecha_bloque: primera fecha del Período del bloque_01.
    """
    tmpdir = Path(tempfile.mkdtemp(prefix="czai_v76_f3_"))
    # _metadata.json con ultimo_timestamp + chat_id reales.
    meta = {
        "tema_a_archivo": {"contexto_compresion": ["bloque_01.md"]},
        "ultimo_timestamp": ultimo_ts,
        "total_exchanges": 649,
        "chat_id": "1587a945-1eb0-405a-ad0f-d9a00fa9ae6c",
    }
    (tmpdir / "_metadata.json").write_text(
        _json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    # bloque_01.md con Período que cubre desde primer_fecha_bloque.
    bloque = (
        f"RESUMEN: " + ("x" * 700) + ". " + ("y" * 50) + ". " + ("z" * 50) + ". " + ("w" * 50) + ".\n\n"
        "---\n\n"
        f"# Bloque cronológico\n\n**Período:** {primer_fecha_bloque} -> 2026-12-13\n\nContenido.\n"
    )
    (tmpdir / "bloque_01.md").write_text(bloque, encoding="utf-8")
    # _processed_blocks.json
    pb = {"blocks": [{"block_id": "bloque_01", "status": "completed"}]}
    (tmpdir / "_processed_blocks.json").write_text(
        _json.dumps(pb, indent=2), encoding="utf-8"
    )
    # 00, 01, 02, 03 presentes para que la auditoría sólo dispare cobertura_bloques.
    (tmpdir / "00_estado_actual.md").write_text("# Estado\n", encoding="utf-8")
    (tmpdir / "01_indice_recuperacion.md").write_text("# Índice\n", encoding="utf-8")
    (tmpdir / "02_decisiones_clave.md").write_text("# Decisiones\n", encoding="utf-8")
    (tmpdir / "03_objetivo_proyecto.md").write_text("# Objetivo\n", encoding="utf-8")
    # _responses/
    responses_dir = tmpdir / "_responses"
    responses_dir.mkdir(exist_ok=True)
    (responses_dir / "bloque_01_nombre.txt").write_text("nombre", encoding="utf-8")
    (responses_dir / "bloque_01_decisiones.txt").write_text("DECISION: x", encoding="utf-8")
    (responses_dir / "bloque_01_temas.txt").write_text("tema1", encoding="utf-8")
    return tmpdir


def test_verde_cuando_fuente_no_tiene_nuevos():
    """C-03.2: si ultimo_timestamp <= primer_exchange_bloque_01, no hay pending de cobertura."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    # 2026-01-01 ≈ epoch 1735689600. ultimo_ts = 1735689600 (igual al primer ts).
    ws = _setup_workspace(ultimo_ts=1735689600.0, primer_fecha_bloque="2026-01-01")
    try:
        tasks = AuditorWorkspace._comparar_bloque_01_con_fuente(ws)
        assert tasks == [], (
            f"C-03.2: cuando la fuente no tiene intercambios nuevos, no debe emitir "
            f"pending_tasks de cobertura. Tasks: {tasks}"
        )
    finally:
        import shutil
        shutil.rmtree(ws, ignore_errors=True)


def test_rojo_cuando_fuente_tiene_nuevos():
    """C-03.2: si ultimo_timestamp > primer_exchange_bloque_01, emite pending cobertura."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    # 2026-01-01 ≈ 1735689600. ultimo_ts = 1793671501 (mucho mayor).
    ws = _setup_workspace(ultimo_ts=1793671501.0, primer_fecha_bloque="2026-01-01")
    try:
        tasks = AuditorWorkspace._comparar_bloque_01_con_fuente(ws)
        assert len(tasks) == 1, (
            f"C-03.2: cuando la fuente tiene intercambios nuevos, debe emitir 1 "
            f"pending_task de cobertura. Tasks: {tasks}"
        )
        task = tasks[0]
        assert getattr(task, "tipo", "") == "cobertura_bloques", (
            f"C-03.2: el tipo debe ser 'cobertura_bloques'. Tipo: {getattr(task, 'tipo', '')}"
        )
        # Bundle D9: contexto con task_id, motivacion, motivo_fallo, datos_entrada, intentos.
        ctx = getattr(task, "context", {}) or {}
        assert "task_id" in ctx, "C-03.2: bundle D9 debe incluir task_id en contexto"
        assert "motivacion" in ctx, "C-03.2: bundle D9 debe incluir motivacion en contexto"
        assert "motivo_fallo" in ctx, "C-03.2: bundle D9 debe incluir motivo_fallo en contexto"
        assert "datos_entrada" in ctx, "C-03.2: bundle D9 debe incluir datos_entrada en contexto"
        assert "intentos" in ctx, "C-03.2: bundle D9 debe incluir intentos en contexto"
        assert ctx["motivo_fallo"] == "intercambios_nuevos_en_fuente"
        assert ctx["datos_entrada"]["chat_id"] == "1587a945-1eb0-405a-ad0f-d9a00fa9ae6c"
    finally:
        import shutil
        shutil.rmtree(ws, ignore_errors=True)


def test_verde_cuando_no_hay_bloque_01():
    """C-03.2: si no hay bloque_01.md, no se puede comparar → lista vacía."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    tmpdir = Path(tempfile.mkdtemp(prefix="czai_v76_f3_nb_"))
    meta = {"ultimo_timestamp": 1793671501.0, "chat_id": "x", "tema_a_archivo": {}, "total_exchanges": 1}
    (tmpdir / "_metadata.json").write_text(_json.dumps(meta), encoding="utf-8")
    try:
        tasks = AuditorWorkspace._comparar_bloque_01_con_fuente(tmpdir)
        assert tasks == [], (
            f"C-03.2: sin bloque_01.md, no se puede comparar → lista vacía. Tasks: {tasks}"
        )
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_auditar_workspace_completo_invoca_comparador():
    """C-03.1: auditar_workspace_completo invoca _comparar_bloque_01_con_fuente."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    # Caso rojo: fuente con intercambios nuevos.
    ws = _setup_workspace(ultimo_ts=1793671501.0, primer_fecha_bloque="2026-01-01")
    try:
        audit = AuditorWorkspace.auditar_workspace_completo(ws)
        tipos = {getattr(t, "tipo", "") for t in audit["pending_tasks"]}
        assert "cobertura_bloques" in tipos, (
            f"C-03.1: auditar_workspace_completo debe emitir 'cobertura_bloques' "
            f"cuando la fuente tiene intercambios nuevos. Tipos: {tipos}"
        )
    finally:
        import shutil
        shutil.rmtree(ws, ignore_errors=True)


def test_auditar_sin_nuevos_no_emite_cobertura():
    """C-03.2: si la fuente no tiene nuevos, la auditoría no emite cobertura_bloques."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    ws = _setup_workspace(ultimo_ts=1735689600.0, primer_fecha_bloque="2026-01-01")
    try:
        audit = AuditorWorkspace.auditar_workspace_completo(ws)
        tipos = {getattr(t, "tipo", "") for t in audit["pending_tasks"]}
        assert "cobertura_bloques" not in tipos, (
            f"C-03.2: sin intercambios nuevos, no debe emitir 'cobertura_bloques'. "
            f"Tipos: {tipos}"
        )
    finally:
        import shutil
        shutil.rmtree(ws, ignore_errors=True)


def test_pipeline_auditoria_compila():
    """Sanidad: pipeline_auditoria.py compila."""
    import py_compile
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline_auditoria.py"), doraise=True)


if __name__ == "__main__":
    test_verde_cuando_fuente_no_tiene_nuevos()
    test_rojo_cuando_fuente_tiene_nuevos()
    test_verde_cuando_no_hay_bloque_01()
    test_auditar_workspace_completo_invoca_comparador()
    test_auditar_sin_nuevos_no_emite_cobertura()
    test_pipeline_auditoria_compila()
    print("OK v7.6 F3 (C-03.2): auditoría compara con la fuente")
