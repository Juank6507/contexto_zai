# -*- coding: utf-8 -*-
"""Gauntlet de la E (v1.9): validador trazabilidad_registro (GH-12/GH-13/GH-14)."""
import pytest

import engine
import validators

from conftest import FICHA_SINTETICA

REGLA = {"id": "T-12", "nh": "NH0", "descripcion": "prueba", "clase": "determinista",
         "validador": "trazabilidad_registro", "params": {"rol": "spec"},
         "rechazo": {"accion": "bloquear", "mensaje": "m", "remediacion": "r"}}


def test_spec_sin_citar_todo_bloquea():
    veredicto = validators.trazabilidad_registro(REGLA, "solo C-99", {"ficha": FICHA_SINTETICA})
    assert veredicto.estado == "VIOLACION" and "C-99.1" in veredicto.mensaje


def test_spec_con_citacion_completa_ok():
    texto = "la spec cita C-99 y su criterio C-99.1"
    veredicto = validators.trazabilidad_registro(REGLA, texto, {"ficha": FICHA_SINTETICA})
    assert veredicto.estado == "OK" and "2 ids" in veredicto.mensaje


def test_plan_cubre_criterio_ok_y_omision_bloquea():
    regla_plan = dict(REGLA, params={"rol": "plan"})
    ok = validators.trazabilidad_registro(regla_plan, "fase: C-99.1", {"ficha": FICHA_SINTETICA})
    fallo = validators.trazabilidad_registro(regla_plan, "fase sin criterios", {"ficha": FICHA_SINTETICA})
    assert ok.estado == "OK"
    assert fallo.estado == "VIOLACION"


def test_veredictos_cobertura_ok_y_fallo():
    regla_ver = dict(REGLA, params={"rol": "veredictos"})
    ok = validators.trazabilidad_registro(
        regla_ver, {"items": [{"id": "C-99.1", "estado": "OK", "evidencia": "salida"}]},
        {"ficha": FICHA_SINTETICA})
    fallo = validators.trazabilidad_registro(
        regla_ver, {"items": [{"id": "C-99.1", "estado": "FALLO"}]},
        {"ficha": FICHA_SINTETICA})
    vacio = validators.trazabilidad_registro(regla_ver, {}, {"ficha": FICHA_SINTETICA})
    assert ok.estado == "OK" and fallo.estado == "VIOLACION" and vacio.estado == "VIOLACION"


def test_rol_desconocido_y_sin_ficha_error_tecnico():
    veredicto = engine.validar(dict(REGLA, params={"rol": "otro"}), "x", {"ficha": FICHA_SINTETICA})
    assert veredicto.estado == "ERROR_TECNICO"  # fail-closed (E1)
    veredicto_sin = engine.validar(REGLA, "x", None)
    assert veredicto_sin.estado == "ERROR_TECNICO"
