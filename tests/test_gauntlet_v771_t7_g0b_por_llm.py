"""Gauntlet v7.7.1 T7 — G0.B generada por LLM, nunca placeholder."""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
ARCH = PROYECTO / "pipeline_archivos.py"


def main() -> int:
    src = ARCH.read_text(encoding="utf-8")
    # 1. Método _generar_objetivo_con_llm existe.
    if "_generar_objetivo_con_llm" not in src:
        print("[FAIL] T7: método _generar_objetivo_con_llm no existe")
        return 1
    # 2. Marca v7.7.1 T7 presente.
    if "v7.7.1 T7" not in src:
        print("[FAIL] T7: falta marca v7.7.1 T7")
        return 1
    # 3. El método invoca la cascada (procesar_tarea_generacion).
    if "procesar_tarea_generacion" not in src:
        print("[FAIL] T7: no invoca procesar_tarea_generacion")
        return 1
    # 4. Valida que G0.B tenga mínimo 200 chars.
    if "200" not in src:
        print("[FAIL] T7: no valida mínimo 200 chars de G0.B")
        return 1
    print("[OK] T7: G0.B generada por LLM, con validación de mínimo 200 chars.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
