"""v7.5.2 F2 (D2 / C-18) — auditoría detecta archivos ausentes.

Verificación del criterio C-18:

1. ``AuditorWorkspace.auditar_workspace_completo`` verifica existencia
   explícita de los 4 archivos de recuperación (00, 01, 02, 03).
2. Si falta alguno, emite ``pending_task`` con
   ``tipo=archivo_recuperacion_0X`` y bundle D9 completo
   (``task_id``, ``tipo``, ``motivacion``, ``contexto``,
   ``motivo_fallo``, ``datos_entrada``, ``intentos``).
3. ``pipeline_d7.despachar_por_tipo`` enruta:
   - ``archivo_recuperacion_00`` / ``_03`` → ``_generar_archivos_recuperacion``.
   - ``archivo_recuperacion_01`` → ``_regenerar_indice_tras_enriquecimiento``.
   - ``archivo_recuperacion_02`` → ``_consolidar_decisiones_llm``.

Ejecutable en Linux + Windows (NH29). Sin mocks que oculten el contrato
(NH25 — usa workspace temporal con ``_metadata.json`` válido).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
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


def _crear_workspace_minimo(tmpdir: Path) -> Path:
    """Crea un workspace mínimo con ``_metadata.json`` válido (NH25)."""
    metadata = {
        "tema_a_archivo": {"tema_test": ["bloque_01.md"]},
        "ultimo_timestamp": 1788854700,
        "total_exchanges": 1,
        "chat_id": "test-chat-id",
    }
    (tmpdir / "_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    # _processed_blocks.json vacío pero válido.
    (tmpdir / "_processed_blocks.json").write_text(
        json.dumps({"blocks": []}, indent=2), encoding="utf-8"
    )
    return tmpdir


def test_auditoria_detecta_ausencia_00():
    """Si falta ``00_estado_actual.md``, se emite pending_task con
    ``tipo=archivo_recuperacion_00`` y bundle D9."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    from contexto_zai.pipeline_auditoria import TIPO_ARCHIVO_RECUPERACION_00

    with tempfile.TemporaryDirectory() as tmp:
        ws = _crear_workspace_minimo(Path(tmp))
        # No crear 00_estado_actual.md (sí crear los otros 3 para aislar).
        (ws / "01_indice_recuperacion.md").write_text("# 01", encoding="utf-8")
        (ws / "02_decisiones_clave.md").write_text("# 02", encoding="utf-8")
        (ws / "03_objetivo_proyecto.md").write_text("# 03", encoding="utf-8")
        resultado = AuditorWorkspace.auditar_workspace_completo(ws)
        tipos = [getattr(t, "tipo", "") for t in resultado["pending_tasks"]]
        assert TIPO_ARCHIVO_RECUPERACION_00 in tipos, (
            f"C-18 fallo: esperaba pending_task tipo={TIPO_ARCHIVO_RECUPERACION_00}. "
            f"Tipos emitidos: {tipos}"
        )
        # Verificar que el bundle D9 tiene los 7 campos.
        tarea = next(t for t in resultado["pending_tasks"] if getattr(t, "tipo", "") == TIPO_ARCHIVO_RECUPERACION_00)
        ctx = tarea.context or {}
        assert ctx.get("motivo_fallo") == "archivo_ausente", (
            f"C-18 fallo: motivo_fallo esperado 'archivo_ausente', got {ctx.get('motivo_fallo')!r}"
        )
        # Bundle D9 (7 campos): task_id, tipo, motivacion, contexto (workspace_dir+archivo_esperado),
        # motivo_fallo, datos_entrada, intentos.
        for campo in ("task_id", "tipo", "motivacion", "motivo_fallo", "datos_entrada", "intentos"):
            assert campo in ctx, f"C-18 fallo: bundle D9 sin campo {campo!r}. ctx={ctx}"
        # contexto sub-dict (workspace_dir + archivo_esperado).
        assert ctx.get("workspace_dir", "") and ctx.get("archivo_esperado", ""), (
            f"C-18 fallo: bundle D9 sin 'contexto' (workspace_dir+archivo_esperado). ctx={ctx}"
        )


def test_auditoria_detecta_ausencia_01():
    """Si falta ``01_indice_recuperacion.md``, se emite pending_task con
    ``tipo=archivo_recuperacion_01``."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    from contexto_zai.pipeline_auditoria import TIPO_ARCHIVO_RECUPERACION_01

    with tempfile.TemporaryDirectory() as tmp:
        ws = _crear_workspace_minimo(Path(tmp))
        (ws / "00_estado_actual.md").write_text("# 00", encoding="utf-8")
        (ws / "02_decisiones_clave.md").write_text("# 02", encoding="utf-8")
        (ws / "03_objetivo_proyecto.md").write_text("# 03", encoding="utf-8")
        resultado = AuditorWorkspace.auditar_workspace_completo(ws)
        tipos = [getattr(t, "tipo", "") for t in resultado["pending_tasks"]]
        assert TIPO_ARCHIVO_RECUPERACION_01 in tipos, (
            f"C-18 fallo: esperaba pending_task tipo={TIPO_ARCHIVO_RECUPERACION_01}. "
            f"Tipos emitidos: {tipos}"
        )


def test_auditoria_detecta_ausencia_02():
    """Si falta ``02_decisiones_clave.md``, se emite pending_task con
    ``tipo=archivo_recuperacion_02``."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    from contexto_zai.pipeline_auditoria import TIPO_ARCHIVO_RECUPERACION_02

    with tempfile.TemporaryDirectory() as tmp:
        ws = _crear_workspace_minimo(Path(tmp))
        (ws / "00_estado_actual.md").write_text("# 00", encoding="utf-8")
        (ws / "01_indice_recuperacion.md").write_text("# 01", encoding="utf-8")
        (ws / "03_objetivo_proyecto.md").write_text("# 03", encoding="utf-8")
        resultado = AuditorWorkspace.auditar_workspace_completo(ws)
        tipos = [getattr(t, "tipo", "") for t in resultado["pending_tasks"]]
        assert TIPO_ARCHIVO_RECUPERACION_02 in tipos, (
            f"C-18 fallo: esperaba pending_task tipo={TIPO_ARCHIVO_RECUPERACION_02}. "
            f"Tipos emitidos: {tipos}"
        )


def test_auditoria_detecta_ausencia_03():
    """Si falta ``03_objetivo_proyecto.md``, se emite pending_task con
    ``tipo=archivo_recuperacion_03``."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace
    from contexto_zai.pipeline_auditoria import TIPO_ARCHIVO_RECUPERACION_03

    with tempfile.TemporaryDirectory() as tmp:
        ws = _crear_workspace_minimo(Path(tmp))
        (ws / "00_estado_actual.md").write_text("# 00", encoding="utf-8")
        (ws / "01_indice_recuperacion.md").write_text("# 01", encoding="utf-8")
        (ws / "02_decisiones_clave.md").write_text("# 02", encoding="utf-8")
        resultado = AuditorWorkspace.auditar_workspace_completo(ws)
        tipos = [getattr(t, "tipo", "") for t in resultado["pending_tasks"]]
        assert TIPO_ARCHIVO_RECUPERACION_03 in tipos, (
            f"C-18 fallo: esperaba pending_task tipo={TIPO_ARCHIVO_RECUPERACION_03}. "
            f"Tipos emitidos: {tipos}"
        )


def test_d7_enrutamiento_granular():
    """C-18 check 3: ``despachar_por_tipo`` enruta 01 → regenerar_indice
    y 02 → consolidar_decisiones (no siempre a ``_generar_archivos_recuperacion``).
    Verifica la presencia de las dos invocaciones en el source del módulo."""
    import inspect
    from contexto_zai.pipeline_d7 import despachar_por_tipo

    src = inspect.getsource(despachar_por_tipo)
    assert "SubprocesoArchivos._regenerar_indice_tras_enriquecimiento" in src, (
        "C-18 fallo: despachar_por_tipo no enruta 01 a _regenerar_indice_tras_enriquecimiento."
    )
    assert "SubprocesoArchivos._consolidar_decisiones_llm" in src, (
        "C-18 fallo: despachar_por_tipo no enruta 02 a _consolidar_decisiones_llm."
    )


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.5.2 F2 (D2/C-18): auditoría detecta archivos ausentes ===\n")
    test_auditoria_detecta_ausencia_00()
    print("[OK] C-18: auditoría detecta ausencia 00_estado_actual.md.")
    test_auditoria_detecta_ausencia_01()
    print("[OK] C-18: auditoría detecta ausencia 01_indice_recuperacion.md.")
    test_auditoria_detecta_ausencia_02()
    print("[OK] C-18: auditoría detecta ausencia 02_decisiones_clave.md.")
    test_auditoria_detecta_ausencia_03()
    print("[OK] C-18: auditoría detecta ausencia 03_objetivo_proyecto.md.")
    test_d7_enrutamiento_granular()
    print("[OK] C-18: despachar_por_tipo enruta 01/02 granularmente.")
    print("\n[PASS] v7.5.2 F2 (D2/C-18): tests pasaron.")
