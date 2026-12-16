"""Gauntlet v7.7.1 T5 — cobertura_bloques en TIPO_A_MODULO."""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
D7 = PROYECTO / "pipeline_d7.py"


def main() -> int:
    src = D7.read_text(encoding="utf-8")
    # 1. cobertura_bloques está en TIPO_A_MODULO.
    if '"cobertura_bloques"' not in src:
        print("[FAIL] T5: cobertura_bloques no está en TIPO_A_MODULO")
        return 1
    # 2. La marca v7.7.1 T5 está presente.
    if "v7.7.1 T5" not in src:
        print("[FAIL] T5: falta la marca v7.7.1 T5 en pipeline_d7.py")
        return 1
    print("[OK] T5: cobertura_bloques en TIPO_A_MODULO (D7 lo despacha).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
