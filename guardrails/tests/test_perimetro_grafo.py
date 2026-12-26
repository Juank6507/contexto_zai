# -*- coding: utf-8 -*-
"""Gauntlet de la E (v1.9): validador perimetro_grafo (GH-19) — intervencion
quirurgica: nada se toca fuera del grafo declarado en la ficha congelada."""
import pytest

import engine
import validators

REGLA = {"id": "T-19", "nh": "NH0", "descripcion": "prueba", "clase": "determinista",
         "validador": "perimetro_grafo", "params": {"excluidos": ["download/"]},
         "rechazo": {"accion": "bloquear", "mensaje": "m", "remediacion": "r"}}


def _contexto(grafo, modificados):
    return {"grafo": grafo, "modificados": modificados}


def test_todo_dentro_del_grafo_ok():
    veredicto = validators.perimetro_grafo(
        REGLA, None, _contexto(["a.py", "b/c.py"], ["a.py", "b/c.py"]))
    assert veredicto.estado == "OK" and "2 modificados" in veredicto.mensaje


def test_fichero_fuera_del_grafo_bloquea():
    veredicto = validators.perimetro_grafo(
        REGLA, None, _contexto(["a.py"], ["a.py", "intruso.py"]))
    assert veredicto.estado == "VIOLACION" and "intruso.py" in veredicto.mensaje


def test_canal_excluido_no_cuenta_fuera():
    veredicto = validators.perimetro_grafo(
        REGLA, None, _contexto(["a.py"], ["a.py", "download/entrega.zip"]))
    assert veredicto.estado == "OK"


def test_normalizacion_de_rutas_windows():
    veredicto = validators.perimetro_grafo(
        REGLA, None, _contexto(["b/c.py"], ["b\\c.py"]))
    assert veredicto.estado == "OK"


def test_contexto_incompleto_error_tecnico():
    veredicto = engine.validar(REGLA, None, {"grafo": ["a.py"]})
    assert veredicto.estado == "ERROR_TECNICO"  # fail-closed (E1)
    veredicto_vacio = engine.validar(REGLA, None, {"modificados": []})
    assert veredicto_vacio.estado == "ERROR_TECNICO"


def test_directorio_del_grafo_cubre_sus_ficheros():
    """D7-1 (v2.0): una entrada de DIRECTORIO en el grafo (p. ej. guardrails/tests)
    cubre los ficheros nuevos bajo ella (defecto descubierto por el Gauntlet v2.0)."""
    veredicto = validators.perimetro_grafo(
        REGLA, None, {"grafo": ["guardrails/tests"], "modificados": ["guardrails/tests/test_nuevo.py"]})
    assert veredicto.estado == "OK"
