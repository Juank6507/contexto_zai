"""v7.6 F5 (C-05.5) — test canónico: generar 00 individualmente.

Este es el test canónico exigido por el Gauntlet v7.6 (C-05.5). Re-exporta
los tests de ``test_modulos_endpoint_v76.py`` para evitar duplicación.

El test verifica que ``SubprocesoArchivos._generar_00`` genera SÓLO
``00_estado_actual.md`` sin tocar ``01``, ``02``, ``03`` (C-05.5 + C-10.1).
"""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

# Re-exportar los tests canónicos de F5 desde test_modulos_endpoint_v76.
from test_modulos_endpoint_v76 import (  # noqa: F401
    test_generar_00_crea_00_ausente,
    test_generar_00_no_toca_01_02_03,
    test_endpoint_generar_00_registrado,
    test_metodos_individuales_existen,
    test_archivos_compilan,
)


if __name__ == "__main__":
    test_generar_00_crea_00_ausente()
    test_generar_00_no_toca_01_02_03()
    test_endpoint_generar_00_registrado()
    test_metodos_individuales_existen()
    test_archivos_compilan()
    print("OK v7.6 F5 (C-05.5): test_generar_00_individual_v76 pasa")
