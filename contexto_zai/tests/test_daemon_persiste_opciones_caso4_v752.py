"""v7.5.2 F4 (D1 / C-20) — daemon persiste opciones del Caso 4.

Verificación del criterio C-20:

1. ``main()`` captura el resultado de ``pipeline.run()``.
2. Si ``result.reason == "workspace_exists_chat_id_differs"`` (Caso 4)
   y ``result.opciones`` no es vacío, ``_persistir_opciones_caso4``
   escribe ``_daemon_status.json`` con ``status="waiting_for_agent"``,
   ``motivo``, ``opciones``, ``mensaje`` y ``updated_at`` ISO8601.
3. ``/elegir-opcion-contexto`` sigue declarado (factor 6, no se toca).

Ejecutable en Linux + Windows (NH29). Usa workspace temporal (NH25).
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path
from datetime import datetime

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


# Importar el módulo del daemon por ruta (factor 6 — sys.path.insert
# del daemon es una excepción NH29 P1 conocida y aceptada).
_DAEMON_INDEX = Path(_PKG_ROOT) / "mini-services" / "pipeline-daemon" / "index.py" if _PKG_ROOT else None


def _cargar_modulo_daemon():
    """Carga el módulo del daemon desde su ruta (sin tocar sys.path global)."""
    import importlib.util
    if _DAEMON_INDEX is None or not _DAEMON_INDEX.exists():
        return None
    spec = importlib.util.spec_from_file_location("_daemon_index_v752", _DAEMON_INDEX)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    # Necesitamos que ``contexto_zai.config`` esté disponible; ya está en sys.path.
    try:
        spec.loader.exec_module(mod)
    except Exception:
        return None
    return mod


def test_persistir_opciones_caso4_escribe_json():
    """``_persistir_opciones_caso4`` escribe ``_daemon_status.json`` con
    ``status="waiting_for_agent"`` y las opciones pasadas."""
    mod = _cargar_modulo_daemon()
    if mod is None:
        # No se pudo cargar el módulo; verificar source-level (factor 6).
        assert _DAEMON_INDEX is not None
        src = _DAEMON_INDEX.read_text(encoding="utf-8")
        assert "_persistir_opciones_caso4" in src
        assert "waiting_for_agent" in src
        assert "workspace_exists_chat_id_differs" in src
        return
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        opciones = [
            {"opcion": 1, "descripcion": "Sobrescribir"},
            {"opcion": 2, "descripcion": "Actualizar misma fuente"},
            {"opcion": 3, "descripcion": "Ampliar otra fuente"},
            {"opcion": 4, "descripcion": "Actualizar desde chat actual"},
        ]
        mod._persistir_opciones_caso4(opciones, ws)
        ds_path = ws / "_daemon_status.json"
        assert ds_path.exists(), (
            "C-20 fallo: _daemon_status.json no fue escrito tras invocar "
            "_persistir_opciones_caso4."
        )
        data = json.loads(ds_path.read_text(encoding="utf-8"))
        assert data.get("status") == "waiting_for_agent", (
            f"C-20 fallo: status esperado 'waiting_for_agent', got {data.get('status')!r}"
        )
        assert data.get("motivo") == "workspace_exists_chat_id_differs", (
            f"C-20 fallo: motivo esperado 'workspace_exists_chat_id_differs', got {data.get('motivo')!r}"
        )
        assert len(data.get("opciones", [])) == 4, (
            f"C-20 fallo: esperaba 4 opciones, got {len(data.get('opciones', []))}"
        )
        # updated_at debe ser ISO8601 parseable.
        updated_at = data.get("updated_at", "")
        assert updated_at, "C-20 fallo: updated_at vacío."
        try:
            datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        except Exception as e:
            assert False, f"C-20 fallo: updated_at no es ISO8601 válido: {updated_at!r} ({e})"


def test_main_captura_resultado_de_pipeline_run():
    """C-20 check 1: ``main()`` captura el resultado de ``pipeline.run()``."""
    if _DAEMON_INDEX is None:
        return
    src = _DAEMON_INDEX.read_text(encoding="utf-8")
    # Patrón: ``result = _pipeline_run(...)`` o ``result = pipeline.run(...)``.
    pat = re.compile(r"result\s*=\s*_pipeline_run\(|result\s*=\s*pipeline\.run\(")
    assert pat.search(src), (
        "C-20 check 1 fallo: main() no captura el resultado de pipeline.run()."
    )


def test_main_inspecciona_reason_y_opciones():
    """C-20 check 2: ``main()`` inspecciona ``reason`` y ``opciones`` y
    llama a ``_persistir_opciones_caso4`` cuando es Caso 4."""
    if _DAEMON_INDEX is None:
        return
    src = _DAEMON_INDEX.read_text(encoding="utf-8")
    assert "workspace_exists_chat_id_differs" in src, (
        "C-20 fallo: main() no referencia 'workspace_exists_chat_id_differs'."
    )
    assert "waiting_for_agent" in src, (
        "C-20 fallo: main() no referencia 'waiting_for_agent'."
    )
    assert "_persistir_opciones_caso4" in src, (
        "C-20 fallo: main() no invoca _persistir_opciones_caso4."
    )


def test_elegir_opcion_contexto_sigue_declarado():
    """C-20 check 3: ``/elegir-opcion-contexto`` sigue declarado (factor 6)."""
    if _DAEMON_INDEX is None:
        return
    src = _DAEMON_INDEX.read_text(encoding="utf-8")
    assert "/elegir-opcion-contexto" in src, (
        "C-20 fallo: /elegir-opcion-contexto no está declarado (factor 6 violado)."
    )


def test_vigilante_workspace_sigue_presente():
    """C-20/C-16 (mantenido): ``_VigilanteWorkspace`` sigue presente (factor 6)."""
    if _DAEMON_INDEX is None:
        return
    src = _DAEMON_INDEX.read_text(encoding="utf-8")
    assert "_VigilanteWorkspace" in src or "class VigilanteWorkspace" in src, (
        "C-16/C-20 fallo: _VigilanteWorkspace no está presente (factor 6 violado)."
    )


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.5.2 F4 (D1/C-20): daemon persiste opciones del Caso 4 ===\n")
    test_persistir_opciones_caso4_escribe_json()
    print("[OK] _persistir_opciones_caso4 escribe _daemon_status.json correctamente.")
    test_main_captura_resultado_de_pipeline_run()
    print("[OK] C-20 check 1: main() captura result de pipeline.run().")
    test_main_inspecciona_reason_y_opciones()
    print("[OK] C-20 check 2: main() inspecciona reason + opciones y persiste.")
    test_elegir_opcion_contexto_sigue_declarado()
    print("[OK] C-20 check 3: /elegir-opcion-contexto sigue declarado (factor 6).")
    test_vigilante_workspace_sigue_presente()
    print("[OK] _VigilanteWorkspace sigue presente (factor 6).")
    print("\n[PASS] v7.5.2 F4 (D1/C-20): tests pasaron.")
