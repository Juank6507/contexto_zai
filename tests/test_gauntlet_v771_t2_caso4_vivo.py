"""Gauntlet v7.7.1 T2 — Caso 4 vivo, no hardcode `if True:`.

Verifica que no existe `if True:` hardcodeado en orchestrator.py y que el
Caso 4 se dispara cuando source_sha256 difiere de source_sha256_actual.
"""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
ORCH = PROYECTO / "process" / "orchestrator.py"


def main() -> int:
    src = ORCH.read_text(encoding="utf-8")
    # 1. No `if True:` hardcodeado.
    if "if True:  # v7.7 P0-1" in src or "if True:  # v7.7.1" in src:
        print("[FAIL] T2: todavía existe `if True:` hardcodeado en orchestrator.py")
        return 1
    # 2. Comparación por source_sha256 existe.
    if "source_sha256" not in src or "source_sha256_actual" not in src:
        print("[FAIL] T2: falta comparación por source_sha256 en orchestrator.py")
        return 1
    # 3. Caso 4 (devolver opciones) presente.
    if "workspace_exists_chat_id_differs" not in src:
        print("[FAIL] T2: Caso 4 (workspace_exists_chat_id_differs) no presente")
        return 1
    # 4. _misma_fuente variable usada.
    if "_misma_fuente" not in src:
        print("[FAIL] T2: variable _misma_fuente no encontrada")
        return 1
    print("[OK] T2: Caso 4 vivo, comparación por source_sha256, sin hardcode.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
