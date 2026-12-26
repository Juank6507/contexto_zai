# -*- coding: utf-8 -*-
"""Gauntlet de la E: evidencia_requerida (GH-05, GH-07, GH-08: puertas de avance)."""
import pytest

import validators


@pytest.mark.parametrize("regla_id", ["GH-05", "GH-07", "GH-08"])
def test_sin_evidencia_viola(regla_por_id, regla_id):
    veredicto = validators.evidencia_requerida(regla_por_id(regla_id), None, {})
    assert veredicto.estado == "VIOLACION"


@pytest.mark.parametrize("regla_id", ["GH-05", "GH-07", "GH-08"])
def test_con_evidencia_sin_fuente_viola(regla_por_id, regla_id):
    clave = regla_por_id(regla_id)["params"]["evidencias_requeridas"][0]
    contexto = {"evidencias": {clave: {"presente": True, "fuente": "  "}}}
    veredicto = validators.evidencia_requerida(regla_por_id(regla_id), None, contexto)
    assert veredicto.estado == "VIOLACION"


@pytest.mark.parametrize("regla_id", ["GH-05", "GH-08"])
def test_con_evidencia_presente_y_fuente_ok(regla_por_id, regla_id):
    clave = regla_por_id(regla_id)["params"]["evidencias_requeridas"][0]
    contexto = {"evidencias": {clave: {"presente": True, "fuente": "salida de comandos con timestamp"}}}
    veredicto = validators.evidencia_requerida(regla_por_id(regla_id), None, contexto)
    assert veredicto.estado == "OK"


def test_gh07_exige_campo_ejecucion(regla_por_id):
    """GH-07: el veredicto Gauntlet vale por EJECUCION mecanica (salidas
    reales), no por asentimiento del agente (fallo real del ciclo v1.7)."""
    regla = regla_por_id("GH-07")
    clave = regla["params"]["evidencias_requeridas"][0]
    asentimiento = {"evidencias": {clave: {"presente": True,
                                           "fuente": "el agente afirma que esta verde"}}}
    assert validators.evidencia_requerida(regla, None, asentimiento).estado == "VIOLACION"
    ejecucion = {"evidencias": {clave: {"presente": True, "fuente": "consola",
                                        "ejecucion": "exit 0; salidas con timestamps"}}}
    assert validators.evidencia_requerida(regla, None, ejecucion).estado == "OK"
