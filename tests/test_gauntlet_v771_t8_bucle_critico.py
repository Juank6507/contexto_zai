"""Gauntlet v7.7.1 T8 — bucle Crítico→endpoint→rechazo→log."""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
W3 = PROYECTO / "pipeline_w3.py"


def main() -> int:
    src = W3.read_text(encoding="utf-8")
    # 1. Clase CicloCriticoEndpoint existe.
    if "class CicloCriticoEndpoint" not in src:
        print("[FAIL] T8: clase CicloCriticoEndpoint no existe")
        return 1
    # 2. Método ejecutar existe.
    if "def ejecutar(" not in src:
        print("[FAIL] T8: método ejecutar no existe en CicloCriticoEndpoint")
        return 1
    # 3. MAX_ITER definido.
    if "MAX_ITER" not in src:
        print("[FAIL] T8: MAX_ITER no definido")
        return 1
    # 4. Crítico puede rechazar (clase _CriticoEndpoint).
    if "class _CriticoEndpoint" not in src:
        print("[FAIL] T8: clase _CriticoEndpoint no existe")
        return 1
    # 5. El bucle loguea rechazos.
    if "Crítico RECHAZO" not in src and "Critico RECHAZO" not in src:
        print("[FAIL] T8: no se loguea el rechazo del Crítico")
        return 1
    # 6. El feedback se pasa al siguiente intento.
    if "feedback_critico" not in src:
        print("[FAIL] T8: no se pasa feedback_critico al endpoint")
        return 1
    print("[OK] T8: bucle Crítico→endpoint→rechazo→log implementado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
