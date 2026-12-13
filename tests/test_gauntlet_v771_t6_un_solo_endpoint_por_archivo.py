"""Gauntlet v7.7.1 T6 — un solo endpoint por archivo (sin dualidad)."""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
W3 = PROYECTO / "pipeline_w3.py"


def main() -> int:
    src = W3.read_text(encoding="utf-8")
    # 1. TIPO_A_ENDPOINT_MODULO usa nombres semánticos.
    if '"archivo_recuperacion_00": "/generar-estado"' not in src:
        print("[FAIL] T6: archivo_recuperacion_00 no mapea a /generar-estado")
        return 1
    if '"archivo_recuperacion_03": "/generar-objetivo"' not in src:
        print("[FAIL] T6: archivo_recuperacion_03 no mapea a /generar-objetivo")
        return 1
    # 2. No quedan los endpoints viejos como principales (solo como alias en daemon).
    # En pipeline_w3.py TIPO_A_ENDPOINT_MODULO no debe tener /generar-00.
    idx_tabla = src.find("TIPO_A_ENDPOINT_MODULO = {")
    idx_fin = src.find("}", idx_tabla)
    tabla = src[idx_tabla:idx_fin]
    if '"/generar-00"' in tabla or '"/generar-03"' in tabla:
        print("[FAIL] T6: TIPO_A_ENDPOINT_MODULO aún tiene endpoints viejos /generar-00..03")
        return 1
    print("[OK] T6: un solo endpoint semántico por archivo en TIPO_A_ENDPOINT_MODULO.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
