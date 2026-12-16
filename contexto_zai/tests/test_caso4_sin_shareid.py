# tests/test_caso4_sin_shareid.py — v7.5.1 C-15.3
# Test: Orchestrator devuelve Caso 4 (4 opciones) cuando workspace existe,
# metadata tiene chat_id pero NO share_id, y el chat_id actual difiere.
"""Test C-15: _has_metadata() no exige share_id → Orchestrator llega a Caso 4.

Crea un workspace con _metadata.json que tiene chat_id pero no share_id.
Pasa un chat_id distinto al Orchestrator.
Verifica que devuelve reason='workspace_exists_chat_id_differs' con opciones.
NO debe ir a Caso 1 (RecoveryCycle).
"""
import sys
import json
import tempfile
from pathlib import Path

# Configurar sys.path para imports absolutos
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from contexto_zai.process.orchestrator import Orchestrator, OrchestratorResult


def test_has_metadata_sin_shareid():
    """_has_metadata() retorna True con chat_id aunque no haya share_id."""
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "contexto_recuperacion"
        ws.mkdir()

        # Crear _metadata.json con chat_id pero SIN share_id
        meta = {
            "chat_id": "chat-original-12345",
            # NO hay share_id — simula fuente externa
            "source_sha256": "abc123",
            "source_type": "external_file",
            "tema_a_archivo": {},
            "ultimo_timestamp": 1700000000,
        }
        (ws / "_metadata.json").write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8"
        )

        # Crear Orchestrator con chat_id DISTINTO al de la metadata
        orch = Orchestrator(
            chat_id="chat-actual-diferente",
            jwt="fake-jwt",
            workspace_dir=ws,
        )

        # _has_metadata() debe retornar True (tiene chat_id, aunque no share_id)
        assert orch._has_metadata(), "FALLO: _has_metadata() retornó False con chat_id pero sin share_id"
        print("[OK] C-15.1: _has_metadata() retorna True con chat_id aunque no haya share_id")


def test_caso4_sin_shareid():
    """Orchestrator devuelve Caso 4 cuando chat_id difiere y no hay share_id."""
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "contexto_recuperacion"
        ws.mkdir()

        # Crear _metadata.json con chat_id pero SIN share_id
        meta = {
            "chat_id": "chat-original-12345",
            "source_sha256": "abc123",
            "source_type": "external_file",
            "tema_a_archivo": {},
            "ultimo_timestamp": 1700000000,
        }
        (ws / "_metadata.json").write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8"
        )

        # Crear Orchestrator con chat_id DISTINTO
        orch = Orchestrator(
            chat_id="chat-actual-diferente",
            jwt="fake-jwt",
            workspace_dir=ws,
        )

        result = orch.activate(reason="test_caso4")

        # Debe devolver Caso 4: success=False, reason='workspace_exists_chat_id_differs'
        assert not result.success, "FALLO: result.success debe ser False (Caso 4)"
        assert result.reason == "workspace_exists_chat_id_differs", \
            f"FALLO: reason debe ser 'workspace_exists_chat_id_differs', fue '{result.reason}'"
        assert hasattr(result, "opciones") and len(result.opciones) == 4, \
            f"FALLO: debe tener 4 opciones, tiene {len(getattr(result, 'opciones', []))}"
        print(f"[OK] C-15.3: Orchestrator devuelve Caso 4 (4 opciones) sin share_id — reason={result.reason}")


if __name__ == "__main__":
    test_has_metadata_sin_shareid()
    test_caso4_sin_shareid()
    print("\n[TODOS LOS TESTS PASARON] C-15 verificado")
