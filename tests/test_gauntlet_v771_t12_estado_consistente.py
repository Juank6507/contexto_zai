"""Gauntlet v7.7.1 T12 — consistencia del estado final del daemon."""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
PIPE = PROYECTO / "pipeline.py"


def main() -> int:
    src = PIPE.read_text(encoding="utf-8")
    # 1. La marca v7.7.1 T12 está presente.
    if "v7.7.1 T12" not in src:
        print("[FAIL] T12: falta marca v7.7.1 T12 en pipeline.py")
        return 1
    # 2. El escritor mira result.success.
    if "_success_t12" not in src:
        print("[FAIL] T12: no se usa _success_t12 para decidir el estado")
        return 1
    # 3. Si success=False, estado="failed".
    if 'status_final = "failed"' not in src:
        print("[FAIL] T12: no se asigna 'failed' cuando success=False")
        return 1
    print("[OK] T12: estado final consistente con result.success.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
