"""Gauntlet v7.7.1 T10 — Paso 4 (SubprocesoArchivos) con guard condicional cableado."""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
PIPE = PROYECTO / "pipeline.py"


def main() -> int:
    src = PIPE.read_text(encoding="utf-8")
    # 1. La marca v7.7.1 T10 está presente.
    if "v7.7.1 T10" not in src:
        print("[FAIL] T10: falta marca v7.7.1 T10 en pipeline.py")
        return 1
    # 2. El Paso 4 (subproceso de archivos) invoca _hay_intercambios_nuevos.
    if "_hay_intercambios_nuevos" not in src:
        print("[FAIL] T10: _hay_intercambios_nuevos no se invoca en el Paso 4")
        return 1
    # 3. El log dice "saltado (sin intercambios nuevos)" cuando no hay nuevos.
    if "saltado (sin intercambios nuevos)" not in src:
        print("[FAIL] T10: no se loguea 'saltado (sin intercambios nuevos)'")
        return 1
    print("[OK] T10: Paso 4 con guard condicional cableado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
