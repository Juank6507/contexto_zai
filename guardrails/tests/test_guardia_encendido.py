# -*- coding: utf-8 -*-
"""Gauntlet del guardian del despertar (GH-20): el registro _encendido.json del
proyecto gobierna el permiso de trabajo; VERDE y fresco permite, ROJO/ausente/
antiguo/sin contrato bloquea con pieza y motivo. Fixtures tmp_path + chdir
(los datos sinteticos son legitimos en pruebas unitarias, NH25)."""
import json

import pytest

import validators
from validators import OK, VIOLACION

REGLA = {
    "id": "GH-20",
    "params": {"ruta_registro": "_encendido.json", "clave_veredicto": "veredicto",
               "veredicto_ok": "VERDE", "max_horas": 24,
               "claves_minimas": ["modo", "veredicto", "fecha_iso", "elementos"]},
    "rechazo": {"accion": "bloquear", "mensaje": "m", "remediacion": "r"},
}


def _registro(veredicto="VERDE", horas=0.0):
    from datetime import datetime, timedelta, timezone
    fecha = datetime.now(timezone.utc) - timedelta(hours=horas)
    return json.dumps({"veredicto": veredicto, "fecha_iso": fecha.isoformat(),
                       "modo": "real", "elementos": []})


def _evaluar(tmp_path, contenido):
    (tmp_path / "_encendido.json").write_text(contenido, encoding="utf-8")
    return validators.registro_encendido(REGLA, None, {})


def test_verde_fresco_permite(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    veredicto = _evaluar(tmp_path, _registro())
    assert veredicto.estado == OK and "fresco" in veredicto.mensaje


def test_rojo_bloquea(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    veredicto = _evaluar(tmp_path, _registro(veredicto="ROJO"))
    assert veredicto.estado == VIOLACION and "ROJO" in veredicto.mensaje


def test_ausente_bloquea(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    veredicto = validators.registro_encendido(REGLA, None, {})
    assert veredicto.estado == VIOLACION and "ausente" in veredicto.mensaje


def test_antiguo_bloquea(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    veredicto = _evaluar(tmp_path, _registro(horas=48.0))
    assert veredicto.estado == VIOLACION and "antiguo" in veredicto.mensaje


def test_claves_del_contrato_bloquean(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    veredicto = _evaluar(tmp_path, json.dumps({"veredicto": "VERDE",
                                               "fecha_iso": "2026-12-26T00:00:00+00:00"}))
    assert veredicto.estado == VIOLACION and "contrato" in veredicto.mensaje


def test_ilegible_bloquea(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    veredicto = _evaluar(tmp_path, "{no-json")
    assert veredicto.estado == VIOLACION and "ilegible" in veredicto.mensaje
