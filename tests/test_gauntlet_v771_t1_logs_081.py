"""Gauntlet v7.7.1 T1 — Logs deben referir pipeline 0+8+1 (no 19 pasos).

Verifica que ningún `pipeline_pasos.info(...)` en el código use la numeración
vieja (P1, P2, P4, P10, P11, P14, P15, P16, P17, P18, P19) como paso del pipeline.
"""
import re
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
ARCHIVOS = [
    "pipeline.py",
    "pipeline_archivos.py",
    "pipeline_auditoria.py",
    "pipeline_w3.py",
    "pipeline_d7.py",
    "process/orchestrator.py",
    "process/incremental_cycle.py",
    "process/recovery_cycle.py",
]
PATRON_VIEJO = re.compile(r'pipeline_pasos\.info\("(P1|P2|P4|P10|P11|P12|P13|P14|P15|P16|P17|P18|P19) ')


def main() -> int:
    violaciones = []
    for arch in ARCHIVOS:
        p = PROYECTO / arch
        if not p.exists():
            continue
        for i, linea in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if PATRON_VIEJO.search(linea):
                violaciones.append(f"{arch}:{i}: {linea.strip()[:100]}")
    if violaciones:
        print(f"[FAIL] T1: {len(violaciones)} marca(s) vieja(s) encontrada(s):")
        for v in violaciones[:10]:
            print(f"  {v}")
        return 1
    print("[OK] T1: ninguna marca vieja de pipeline de 19 pasos en los logs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
