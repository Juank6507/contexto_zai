# -*- coding: utf-8 -*-
"""Gauntlet de herramientas volatiles (GH-21): el encendido nunca asume el estado
de una sesion anterior (precedente S133, pwsh); verifica el PATH real del entorno
con resolucion portable (NH29); ante ausencia remite a la ruta de re-provision."""
import pytest

import validators
from validators import OK, VIOLACION

RECHAZO = {"accion": "bloquear", "mensaje": "m", "remediacion": "r"}


def _con(herramientas):
    return {"id": "GH-21", "params": {"herramientas": herramientas}, "rechazo": RECHAZO}


def test_herramienta_presente_permite():
    veredicto = validators.herramienta_volatil(_con(["git"]), None, {})
    assert veredicto.estado == OK and "git" in veredicto.mensaje


def test_herramienta_ausente_bloquea():
    veredicto = validators.herramienta_volatil(_con(["herramienta_inexistente_gh21"]), None, {})
    assert veredicto.estado == VIOLACION and "herramienta_inexistente_gh21" in veredicto.mensaje


def test_varias_herramientas_reporta_todas_las_faltantes():
    veredicto = validators.herramienta_volatil(
        _con(["git", "herramienta_inexistente_gh21"]), None, {})
    assert veredicto.estado == VIOLACION and "git" not in veredicto.mensaje.split("ausentes: ")[1]


def test_sin_params_es_error_tecnico_fail_closed():
    with pytest.raises(ValueError):
        validators.herramienta_volatil({"id": "GH-21", "params": {}, "rechazo": RECHAZO}, None, {})
