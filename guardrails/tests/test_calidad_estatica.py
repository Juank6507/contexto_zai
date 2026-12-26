# -*- coding: utf-8 -*-
"""Gauntlet de la E (v1.9): validador calidad_estatica (GH-18) — umbrales
mecanicos por AST: renglones, parametros y decisiones por funcion."""
import pytest

import engine
import validators

REGLA = {"id": "T-18", "nh": "NH0", "descripcion": "prueba", "clase": "determinista",
         "validador": "calidad_estatica",
         "params": {"rutas": ["modulo.py"],
                    "umbrales": {"max_lineas_funcion": 10, "max_parametros": 3,
                                 "max_decisiones_funcion": 4, "max_lineas_modulo": 60}},
         "rechazo": {"accion": "bloquear", "mensaje": "m", "remediacion": "r"}}

CODIGO_DENTRO = "def pequena(a, b):\n    if a:\n        return b\n    return 0\n"
CODIGO_LARGA = ("def larga():\n" + "\n".join(f"    x = {i}" for i in range(15)) + "\n")
CODIGO_PARAMETROS = "def muchos(a, b, c, d):\n    return a\n"
CODIGO_DECISIONES = ("def ramas(a):\n" + "".join(f"    if a > {i}:\n        a = a - 1\n"
                                                 for i in range(6)) + "\n")


def _contexto(tmp_path):
    return {"raiz": str(tmp_path)}


def test_dentro_de_umbrales_ok(tmp_path):
    (tmp_path / "modulo.py").write_text(CODIGO_DENTRO, encoding="utf-8")
    veredicto = validators.calidad_estatica(REGLA, None, _contexto(tmp_path))
    assert veredicto.estado == "OK"


@pytest.mark.parametrize("codigo,espera", [
    (CODIGO_LARGA, "renglones"),
    (CODIGO_PARAMETROS, "parametros"),
    (CODIGO_DECISIONES, "decisiones"),
])
def test_excesos_de_umbral_bloquean(tmp_path, codigo, espera):
    (tmp_path / "modulo.py").write_text(codigo, encoding="utf-8")
    veredicto = validators.calidad_estatica(REGLA, None, _contexto(tmp_path))
    assert veredicto.estado == "VIOLACION" and espera in veredicto.mensaje


def test_modulo_excesivo_bloquea(tmp_path):
    (tmp_path / "modulo.py").write_text(CODIGO_DENTRO * 40, encoding="utf-8")
    veredicto = validators.calidad_estatica(REGLA, None, _contexto(tmp_path))
    assert veredicto.estado == "VIOLACION" and "modulo de" in veredicto.mensaje


def test_sin_raiz_o_sin_rutas_error_tecnico(tmp_path):
    veredicto = engine.validar(REGLA, None, None)
    assert veredicto.estado == "ERROR_TECNICO"  # fail-closed (E1)
    (tmp_path / "modulo.py").write_text(CODIGO_DENTRO, encoding="utf-8")
    regla_sin_rutas = dict(REGLA, params={"umbrales": {}})
    veredicto_sin = engine.validar(regla_sin_rutas, None, _contexto(tmp_path))
    assert veredicto_sin.estado == "ERROR_TECNICO"
