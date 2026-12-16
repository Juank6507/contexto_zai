"""v7.2 — Test I8.4: auditoría verifica calidad de contenido.

Spec v7.2 §5 Item 8 — I8.4:
> Test ejecutable: con workspace real, ejecutar
> ``AuditorWorkspace.auditar_workspace_completo(ws)``. Verificar que detecta
> las carencias de contenido (el ``03_objetivo_proyecto.md`` con
> ``Proyecto sobre:`` se encola como ``pending_task`` con
> ``tipo="objetivo_proyecto"``).
"""
from __future__ import annotations

import os
import sys
import tempfile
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


def test_auditoria_detecta_proyecto_sobre():
    """Verifica que auditar_workspace_completo detecta 'Proyecto sobre:'
    en 03_objetivo_proyecto.md y lo encola como
    tipo='objetivo_proyecto'."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        # 03_objetivo_proyecto.md con el placeholder 'Proyecto sobre:' y el
        # comentario HTML 'Objetivo derivado automáticamente'.
        (workspace / "03_objetivo_proyecto.md").write_text(
            "<!-- Objetivo derivado automáticamente de los bloques existentes. -->\n"
            "Proyecto sobre: contexto_compresion, configuracion_proyecto, validaciones, "
            "general, almacenamiento.\n",
            encoding="utf-8",
        )
        result = AuditorWorkspace.auditar_workspace_completo(workspace)
        pending = result.get("pending_tasks", [])
        tipos = [t.tipo for t in pending]
        assert "objetivo_proyecto" in tipos, (
            f"v7.2 F5/I8.4 falló: no se generó pending_task con "
            f"tipo='objetivo_proyecto' para 'Proyecto sobre:'. Tipos: {tipos}"
        )
        print(f"[OK] v7.2 F5/I8.4: auditoría detecta 'Proyecto sobre:' → "
              f"tipo='objetivo_proyecto' ({sum(1 for t in tipos if t == 'objetivo_proyecto')} "
              f"pending_task(s)).")


def test_auditoria_detecta_objetivo_derivado_automaticamente():
    """Verifica que auditar_workspace_completo detecta el comentario HTML
    'Objetivo derivado automáticamente'."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        (workspace / "03_objetivo_proyecto.md").write_text(
            "<!-- Objetivo derivado automáticamente de los bloques existentes. -->\n"
            "Objetivo real del proyecto (sin Proyecto sobre:).\n",
            encoding="utf-8",
        )
        result = AuditorWorkspace.auditar_workspace_completo(workspace)
        pending = result.get("pending_tasks", [])
        tipos = [t.tipo for t in pending]
        assert "objetivo_proyecto" in tipos, (
            f"v7.2 F5/I8.4 falló: no se generó pending_task con "
            f"tipo='objetivo_proyecto' para 'Objetivo derivado automáticamente'. "
            f"Tipos: {tipos}"
        )
        print("[OK] v7.2 F5/I8.4: auditoría detecta 'Objetivo derivado "
              "automáticamente' → tipo='objetivo_proyecto'.")


def test_auditoria_detecta_seccion_estado_placeholders():
    """Verifica que auditar_workspace_completo detecta los placeholders de
    D4/A3/A4 y los encola como tipo='seccion_estado'."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        (workspace / "00_estado_actual.md").write_text(
            "## Sección D4\n\nNo se identifican restricciones explícitas en el tema activo.\n\n"
            "## Sección A3\n\nNo se identifican errores abiertos en intercambios recientes.\n\n"
            "## Sección A4\n\nEl agente respondió al último intercambio. "
            "esperar la siguiente instrucción del Director.\n",
            encoding="utf-8",
        )
        result = AuditorWorkspace.auditar_workspace_completo(workspace)
        pending = result.get("pending_tasks", [])
        tipos = [t.tipo for t in pending]
        assert "seccion_estado" in tipos, (
            f"v7.2 F5/I8.4 falló: no se generó pending_task con "
            f"tipo='seccion_estado' para los placeholders D4/A3/A4. Tipos: {tipos}"
        )
        print("[OK] v7.2 F5/I8.4: auditoría detecta placeholders D4/A3/A4 "
              "→ tipo='seccion_estado'.")


def test_auditoria_detecta_g0b_escapes():
    """Verifica que auditar_workspace_completo detecta escapes en G0.B
    (incluido ``\\.``) y los encola como tipo='g0b_escapes'."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        # G0.B con escapes \\* \\- \\( y \\. (el nuevo).
        (workspace / "00_estado_actual.md").write_text(
            "## G0.B — Síntesis\n\n"
            "Texto con escapes \\* \\- \\( y \\. mal aplicados.\n\n"
            "## G1\n\nGuía.\n",
            encoding="utf-8",
        )
        result = AuditorWorkspace.auditar_workspace_completo(workspace)
        pending = result.get("pending_tasks", [])
        tipos = [t.tipo for t in pending]
        assert "g0b_escapes" in tipos, (
            f"v7.2 F5/I8.4 falló: no se generó pending_task con "
            f"tipo='g0b_escapes' para los escapes en G0.B. Tipos: {tipos}"
        )
        print("[OK] v7.2 F5/I8.4: auditoría detecta escapes en G0.B "
              "(incluido \\\\.) → tipo='g0b_escapes'.")


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.2 I8.4: auditoría verifica calidad de contenido ===\n")
    test_auditoria_detecta_proyecto_sobre()
    test_auditoria_detecta_objetivo_derivado_automaticamente()
    test_auditoria_detecta_seccion_estado_placeholders()
    test_auditoria_detecta_g0b_escapes()
    print("\n[PASS] v7.2 I8.4: tests pasaron.")
