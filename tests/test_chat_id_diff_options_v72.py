"""v7.2 — Test I2.3: cuando chat_id no coincide con metadata, devolver opciones.

Spec v7.2 §5 Item 2 — I2.3:
> Test ejecutable: con workspace real y ``chat_id_actual`` distinto del de
> metadata, ejecutar ``orch.activate()``. Verificar que devuelve
> ``success=False, reason="workspace_exists_chat_id_differs"`` y ``opciones``
> con 4 entradas.
"""
from __future__ import annotations

import json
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


def test_caso_4_devuelve_opciones():
    """Caso 4: chat_id_actual != chat_id_metadata → 4 opciones al Director."""
    from contexto_zai.process.orchestrator import Orchestrator, OrchestratorResult
    from contexto_zai.models import DetectionTrigger

    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        workspace = tmpdir / "ws"
        workspace.mkdir(parents=True, exist_ok=True)
        # Crear _metadata.json con chat_id="chat-A".
        (workspace / "_metadata.json").write_text(
            json.dumps({
                "chat_id": "chat-A",
                "share_id": "share-A",
                "ultimo_timestamp": 1000,
                "total_exchanges": 50,
                "tema_a_archivo": {"tema1": "bloque_01.md"},
                "ultima_activacion": "2026-09-15T00:00:00Z",
            }, indent=2),
            encoding="utf-8",
        )
        # Orchestrator con chat_id="chat-B" (distinto del metadata).
        orch = Orchestrator(
            chat_id="chat-B",
            jwt="fake-jwt-v72",
            workspace_dir=workspace,
        )
        result = orch.activate(trigger=DetectionTrigger.EXPLICITO)

        # Verificar que devuelve success=False con reason y 4 opciones.
        assert isinstance(result, OrchestratorResult), (
            f"result debe ser OrchestratorResult, es {type(result)}"
        )
        assert result.success is False, (
            f"v7.2 F7 falló: success debe ser False (Caso 4), es {result.success}"
        )
        assert result.reason == "workspace_exists_chat_id_differs", (
            f"v7.2 F7 falló: reason esperado 'workspace_exists_chat_id_differs', "
            f"obtenido {result.reason!r}"
        )
        assert len(result.opciones) == 4, (
            f"v7.2 F7 falló: opciones debe tener 4 entradas, tiene {len(result.opciones)}"
        )
        acciones = {o["accion"] for o in result.opciones}
        esperadas = {
            "recovery_force_rebuild",
            "incremental_misma_fuente",
            "ampliar_otra_fuente",
            "incremental_chat_actual",
        }
        assert acciones == esperadas, (
            f"v7.2 F7 falló: acciones esperadas {esperadas}, obtenidas {acciones}"
        )
        # Verificar descripciones contienen 'sobrescribir' y 'ampliar'.
        descripciones = " ".join(o["descripcion"] for o in result.opciones).lower()
        assert "sobrescribir" in descripciones, (
            "v7.2 F7 falló: ninguna opción menciona 'sobrescribir'."
        )
        assert "ampliar" in descripciones, (
            "v7.2 F7 falló: ninguna opción menciona 'ampliar'."
        )
        print("[OK] v7.2 F7/I2.3: Caso 4 devuelve success=False, reason="
              "'workspace_exists_chat_id_differs', 4 opciones.")


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.2 I2.3: chat_id no coincide → 4 opciones ===\n")
    test_caso_4_devuelve_opciones()
    print("\n[PASS] v7.2 I2.3: tests pasaron.")
