# -*- coding: utf-8 -*-
"""Gauntlet de la E: comparacion_inventario (GH-03 completitud, GH-06 recursivo)."""
import validators


def test_gh03_faltantes_violan(regla_por_id):
    contexto = {"modificados": ["guardrails/engine.py", "agent-context/contrato.md"],
                "incluidos": ["guardrails/engine.py"]}
    veredicto = validators.comparacion_inventario(regla_por_id("GH-03"), None, contexto)
    assert veredicto.estado == "VIOLACION"
    assert "contrato.md" in veredicto.mensaje  # diagnostico del faltante


def test_gh03_todo_incluido_ok(regla_por_id):
    contexto = {"modificados": ["guardrails/engine.py"],
                "incluidos": ["guardrails/engine.py", "guardrails/rules.yaml"]}
    veredicto = validators.comparacion_inventario(regla_por_id("GH-03"), None, contexto)
    assert veredicto.estado == "OK"


def test_gh03_sin_inventarios_viola(regla_por_id):
    veredicto = validators.comparacion_inventario(regla_por_id("GH-03"), None, {})
    assert veredicto.estado == "VIOLACION"


def test_gh06_carpeta_esperada_ausente_viola(regla_por_id):
    contexto = {"esperadas": ["guardrails/", "guardrails/hooks/", "meta/"],
                "presentes": ["guardrails/", "meta/"]}
    veredicto = validators.comparacion_inventario(regla_por_id("GH-06"), None, contexto)
    assert veredicto.estado == "VIOLACION"
    assert "hooks" in veredicto.mensaje


def test_gh06_extra_viola(regla_por_id):
    contexto = {"esperadas": ["guardrails/", "meta/"],
                "presentes": ["guardrails/", "meta/", "residuo/"]}
    veredicto = validators.comparacion_inventario(regla_por_id("GH-06"), None, contexto)
    assert veredicto.estado == "VIOLACION"


def test_gh06_inventarios_iguales_ok(regla_por_id):
    contexto = {"esperadas": ["guardrails/", "guardrails/hooks/", "meta/"],
                "presentes": ["meta/", "guardrails/hooks/", "guardrails/"]}
    veredicto = validators.comparacion_inventario(regla_por_id("GH-06"), None, contexto)
    assert veredicto.estado == "OK"
