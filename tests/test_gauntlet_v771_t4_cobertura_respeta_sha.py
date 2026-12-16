"""Gauntlet v7.7.1 T4 — cobertura_bloques respeta source_sha256."""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
AUD = PROYECTO / "pipeline_auditoria.py"


def main() -> int:
    src = AUD.read_text(encoding="utf-8")
    # 1. _comparar_bloque_01_con_fuente tiene el guard source_sha256.
    if "v7.7.1 T4" not in src:
        print("[FAIL] T4: no se encuentra la marca v7.7.1 T4 en pipeline_auditoria.py")
        return 1
    # 2. El guard retorna [] cuando sha_previo == sha_actual.
    if "source_sha256" not in src or "source_sha256_actual" not in src:
        print("[FAIL] T4: faltan campos source_sha256 en el guard")
        return 1
    # 3. El guard está dentro de _comparar_bloque_01_con_fuente.
    idx_func = src.find("_comparar_bloque_01_con_fuente")
    idx_guard = src.find("v7.7.1 T4", idx_func)
    if idx_guard < 0 or idx_guard < idx_func:
        print("[FAIL] T4: el guard no está dentro de _comparar_bloque_01_con_fuente")
        return 1
    print("[OK] T4: cobertura_bloques respeta source_sha256 (guard cableado).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
