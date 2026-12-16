"""Gauntlet v7.7.1 T11 — Paso 8 (actualización de índices) condicional."""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
PIPE = PROYECTO / "pipeline.py"


def main() -> int:
    src = PIPE.read_text(encoding="utf-8")
    # 1. La marca v7.7.1 T11 está presente.
    if "v7.7.1 T11" not in src:
        print("[FAIL] T11: falta marca v7.7.1 T11 en pipeline.py")
        return 1
    # 2. El Paso 8 es condicional (log dice "saltada (D7 sin cambios)").
    if "saltada (D7 sin cambios)" not in src:
        print("[FAIL] T11: no se loguea 'saltada (D7 sin cambios)'")
        return 1
    # 3. La marca del paso renombrada de Paso 9 a Paso 8.
    if "[Paso 8] Actualización de índices" not in src:
        print("[FAIL] T11: no se encuentra '[Paso 8] Actualización de índices'")
        return 1
    print("[OK] T11: Paso 8 condicional (salta si D7 sin cambios).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
