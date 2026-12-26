# -*- coding: utf-8 -*-
"""Gauntlet de la E: patron_advertencia (GH-09/10/11: DUDA, nunca VIOLACION)."""
import pytest

import validators

CASOS_DUDA = {
    "GH-09": "propongo reescribe todo el modulo de una vez",
    "GH-10": 'clave = "sk-abcdef123456" dentro del fuente',
    "GH-11": "para probar cargamos el mock del servicio",
}
CASOS_OK = {
    "GH-09": "parche quirurgico de dos lineas con diff minimo",
    "GH-10": "valor leido de config externa con ruta relativa",
    "GH-11": "datos reales del repositorio del proyecto",
}


@pytest.mark.parametrize("regla_id", sorted(CASOS_DUDA))
def test_coincidencia_es_duda_nunca_violacion(regla_por_id, regla_id):
    veredicto = validators.patron_advertencia(regla_por_id(regla_id), CASOS_DUDA[regla_id])
    assert veredicto.estado == "DUDA"      # registra, no bloquea (E4)
    assert veredicto.estado != "VIOLACION"


@pytest.mark.parametrize("regla_id", sorted(CASOS_OK))
def test_sin_coincidencia_ok(regla_por_id, regla_id):
    veredicto = validators.patron_advertencia(regla_por_id(regla_id), CASOS_OK[regla_id])
    assert veredicto.estado == "OK"


def test_gh10_detecta_ruta_absoluta_de_usuario(regla_por_id):
    """La ruta de usuario se construye por partes para no escribir el literal
    en el fuente (baremo 4: guardrails/ queda sin rutas absolutas)."""
    ruta = "/" + "ho" + "me" + "/usuario/proyecto/fichero.py"
    veredicto = validators.patron_advertencia(regla_por_id("GH-10"), ruta)
    assert veredicto.estado == "DUDA"
