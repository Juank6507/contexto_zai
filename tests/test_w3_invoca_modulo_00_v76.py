"""v7.6 F6 (C-07.2) — test canónico: W3 invoca módulo 00 vía endpoint.

Este es el test canónico exigido por el Gauntlet v7.6 (C-07.2). Verifica
que el W3 #1 invoca el módulo de generar 00 vía su endpoint HTTP. Re-exporta
los tests de ``test_w3_invoca_modulos_v76.py`` para evitar duplicación.
"""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

# Re-exportar los tests canónicos de F6 desde test_w3_invoca_modulos_v76.
from test_w3_invoca_modulos_v76 import (  # noqa: F401
    test_invoke_module_endpoint_existe,
    test_resolver_pending_tasks_via_endpoints_metodo_registrado,
    test_no_instanciacion_directa_generadores,
    test_invoke_module_endpoint_funciona_con_mock,
    test_resolver_pending_tasks_via_endpoints_despacha_por_tipo,
    test_pipeline_w3_compila,
)


if __name__ == "__main__":
    test_invoke_module_endpoint_existe()
    test_resolver_pending_tasks_via_endpoints_metodo_registrado()
    test_no_instanciacion_directa_generadores()
    test_invoke_module_endpoint_funciona_con_mock()
    test_resolver_pending_tasks_via_endpoints_despacha_por_tipo()
    test_pipeline_w3_compila()
    print("OK v7.6 F6 (C-07.2): test_w3_invoca_modulo_00_v76 pasa")
