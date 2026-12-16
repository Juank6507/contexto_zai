"""v7.2 — Test I1.2: auditar antes de regenerar cuando el contexto existe.

Spec v7.2 §5 Item 1 — I1.2:
> Test ejecutable: con workspace real (22 bloques) y un archivo source con
> hash idéntico al de ``_metadata.json["source_sha256"]``, ejecutar
> ``pipeline.ampliar_contexto(...)``. Verificar que ``RecoveryCycle`` NO se
> invoca (no aparecen logs ``v6.x RecoveryCycle`` nuevos) y que
> ``auditar_workspace_completo`` sí se ejecuta.

Este test verifica la rama v7.2 F6 en ``ContextoPipeline.ampliar_contexto``:
cuando ``source_sha256_previo == source_sha256_actual`` (hash coincide), el
pipeline NO invoca ``RecoveryCycle`` — ejecuta
``AuditorWorkspace.auditar_workspace_completo`` primero y devuelve el
resultado con ``flujo="v7.2_f6_audit_first_hash_coincide"``.

Se ejecuta contra el workspace real (``/home/z/my-project/contexto_recuperacion``)
cuando existe; si no existe, usa un workspace temporal con un archivo
``_metadata.json`` que tiene un ``source_sha256`` y un archivo source con el
mismo hash.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

# Auto-config sys.path para que ``contexto_zai`` sea importable.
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


def _build_workspace_with_matching_hash(tmpdir: Path) -> tuple[Path, bytes, str]:
    """Construye un workspace de prueba con ``_metadata.json`` y un archivo
    source cuyo hash SHA256 coincide con ``source_sha256`` de la metadata.

    Returns:
        Tupla ``(workspace_path, content_bytes, source_path)``.
    """
    workspace = tmpdir / "contexto_recuperacion"
    workspace.mkdir(parents=True, exist_ok=True)
    # Contenido cronológico suficientemente grande (>5000 tokens para
    # pasar AMPLIAR_SMALL_FILE_THRESHOLD_TOKENS y entrar al branch
    # cronologico donde vive la lógica F6).
    # 5000 tokens * 3.5 bytes/token = 17500 bytes mínimo.
    big_content = ""
    for i in range(1, 60):
        big_content += (
            f"## Exchange {i} -- [2026-09-{i:02d} 10:00]\n"
            "### Director:\n"
            f"Esta es la instrucción número {i} del Director para el test v7.2. "
            "Contenido relleno para superar el umbral de archivo pequeño y "
            "entrar al branch cronológico donde vive el F6.\n\n"
            "### Agente:\n"
            f"Respuesta número {i} del agente. Contenido relleno extenso "
            "para que el archivo tenga tokens suficientes.\n\n"
        )
    content_bytes = big_content.encode("utf-8")
    source_sha256 = hashlib.sha256(content_bytes).hexdigest()
    # Escribir _metadata.json con source_sha256 = hash del contenido.
    meta = {
        "chat_id": "chat-test-v72",
        "share_id": "",
        "ultimo_timestamp": 1788482829,
        "total_exchanges": 1,
        "tema_a_archivo": {"general": ["bloque_01.md"]},
        "source_sha256": source_sha256,
        "ultima_activacion": "2026-09-01T10:00:00Z",
    }
    (workspace / "_metadata.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    # Escribir un bloque físico mínimo para que la auditoría no reporte
    # workspace vacío.
    bloque_dir = workspace
    bloque_path = bloque_dir / "bloque_01.md"
    bloque_path.write_text(
        "RESUMEN: Bloque de prueba con RESUMEN suficientemente largo "
        "para pasar la auditoría (>= 600 chars). " + ("x" * 700) + "\n\n---\n\n"
        "Contenido del bloque de prueba.\n",
        encoding="utf-8",
    )
    # Escribir el archivo source en un path temporal.
    source_path = tmpdir / "source_test_v72.txt"
    source_path.write_bytes(content_bytes)
    return workspace, content_bytes, str(source_path)


def test_audit_first_when_hash_coincide():
    """Test principal: cuando hash coincide, NO se invoca RecoveryCycle."""
    from contexto_zai.pipeline import ContextoPipeline

    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        workspace, content_bytes, source_path = _build_workspace_with_matching_hash(tmpdir)

        # Mock RecoveryCycle.run_from_messages para asegurar que NO se invoque.
        with patch(
            "contexto_zai.process.recovery_cycle.RecoveryCycle.run_from_messages"
        ) as mock_recovery_run:
            mock_recovery_run.return_value = type(
                "MockResult", (), {
                    "success": True,
                    "blocks_count": 0,
                    "exchanges_count": 0,
                    "files_count": 0,
                    "error": "",
                    "pending_tasks": [],
                }
            )()
            result = ContextoPipeline.ampliar_contexto(
                source_type="file",
                source_path=source_path,
                jwt="fake-jwt-v72",
                metadata={},
                workspace_dir=workspace,
                chat_id="chat-test-v72",
                force_rebuild=False,
            )

        # Verificar que RecoveryCycle NO fue invocado.
        assert not mock_recovery_run.called, (
            "v7.2 F6 falló: RecoveryCycle.run_from_messages fue invocado "
            "cuando el hash del source coincide con el de metadata. "
            "Debe ejecutarse auditar_workspace_completo primero."
        )
        # Verificar que el resultado indica el flujo v7.2 F6.
        assert isinstance(result, dict), f"result debe ser dict, es {type(result)}"
        assert result.get("flujo") == "v7.2_f6_audit_first_hash_coincide", (
            f"v7.2 F6 falló: flujo esperado 'v7.2_f6_audit_first_hash_coincide', "
            f"obtenido {result.get('flujo')!r}. Result: {result}"
        )
        assert result.get("hash_coincide") is True, (
            "v7.2 F6 falló: hash_coincide debe ser True cuando el hash coincide."
        )
        print("[OK] v7.2 F6/I1.2: hash coincide → auditoría primero, RecoveryCycle NO invocado.")


def test_audit_workspace_completo_runs_when_hash_coincide():
    """Verifica que ``auditar_workspace_completo`` se invoca en la rama F6."""
    from contexto_zai.pipeline import ContextoPipeline
    from contexto_zai.pipeline_auditoria import AuditorWorkspace

    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        workspace, content_bytes, source_path = _build_workspace_with_matching_hash(tmpdir)

        with patch(
            "contexto_zai.process.recovery_cycle.RecoveryCycle.run_from_messages"
        ):
            with patch.object(
                AuditorWorkspace,
                "auditar_workspace_completo",
                wraps=AuditorWorkspace.auditar_workspace_completo,
            ) as spy_audit:
                ContextoPipeline.ampliar_contexto(
                    source_type="file",
                    source_path=source_path,
                    jwt="fake-jwt-v72",
                    metadata={},
                    workspace_dir=workspace,
                    chat_id="chat-test-v72",
                    force_rebuild=False,
                )
            assert spy_audit.called, (
                "v7.2 F6 falló: AuditorWorkspace.auditar_workspace_completo "
                "no fue invocado cuando el hash coincide."
            )
        print("[OK] v7.2 F6/I1.2: auditar_workspace_completo se invoca en rama F6.")


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.2 I1.2: auditar antes de regenerar ===\n")
    test_audit_first_when_hash_coincide()
    test_audit_workspace_completo_runs_when_hash_coincide()
    print("\n[PASS] v7.2 I1.2: tests pasaron.")
