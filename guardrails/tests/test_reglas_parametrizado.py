# -*- coding: utf-8 -*-
"""Gauntlet de la E: cada regla del registro despacha y resuelve un caso
minimo sintetico coherente con sus params (fixtures tmp_path; los datos
sinteticos son legitimos en pruebas unitarias, NH25)."""
import json
import os
from datetime import datetime, timezone

import pytest

import engine
import validators
from conftest import FICHA_SINTETICA

CASOS_MINIMOS = {
    "GH-01": ("git status", None),
    "GH-02": ("download/entrega.zip", {"operacion": "entrega"}),
    "GH-03": (None, {"modificados": ["a.py"], "incluidos": ["a.py"]}),
    "GH-05": (None, {"evidencias": {"tests_dos_entornos": {"presente": True,
                                                           "fuente": "salidas con timestamps"}}}),
    "GH-06": (None, {"esperadas": ["guardrails/", "meta/"], "presentes": ["guardrails/", "meta/"]}),
    "GH-07": (None, {"evidencias": {"gauntlet_verde": {"presente": True, "fuente": "consola",
                                                       "ejecucion": "exit 0"}}}),
    "GH-08": (None, {"evidencias": {"contraste_workspace_limpio": {"presente": True,
                                                                   "fuente": "salidas"}}}),
    "GH-09": ("cambio quirurgico de una linea", None),
    "GH-10": ("valor leido de config externa con ruta relativa", None),
    "GH-11": ("datos reales del repositorio del proyecto", None),
    "GH-12": ("cita C-99 y C-99.1", {"ficha": FICHA_SINTETICA}),
    "GH-13": ("fase con C-99.1", {"ficha": FICHA_SINTETICA}),
    "GH-14": ({"items": [{"id": "C-99.1", "estado": "OK"}]}, {"ficha": FICHA_SINTETICA}),
    "GH-15": (None, {"ficha": FICHA_SINTETICA, "raiz": "RAIZ_TMP"}),
    "GH-16": (None, {"ficha": FICHA_SINTETICA, "raiz": "RAIZ_TMP"}),
    "GH-17": (None, {"evidencias": {"critico_subagente": {"presente": True,
                                                          "fuente": "subagente",
                                                          "subagente": "verificador",
                                                          "veredicto": "sin items_fallados"}}}),
    "GH-18": (None, {"raiz": "RAIZ_RAIZ"}),
    "GH-19": (None, {"grafo": ["a.py"], "modificados": ["a.py"]}),
    "GH-20": (None, {}),
    "GH-21": (None, {}),
}


def _caso_gh04(regla_por_id, tmp_path):
    existente = "historia\n"
    protegido = tmp_path / "worklog_EP.md"
    protegido.write_text(existente + "### sesion nueva\n", encoding="utf-8")
    contexto = {"operacion": "escritura", "contenido_existente": existente,
                "contenido_propuesto": protegido.read_text(encoding="utf-8")}
    return protegido.name, contexto


def _caso_gh20(regla, tmp_path, monkeypatch):
    """Registro VERDE y fresco en el CWD temporal (el validador lee desde el CWD)."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "_encendido.json").write_text(
        json.dumps({"modo": "real", "veredicto": "VERDE",
                    "fecha_iso": datetime.now(timezone.utc).isoformat(),
                    "elementos": []}), encoding="utf-8")
    return None, {}


def _caso_gh21(tmp_path, monkeypatch):
    """Stub de PATH portable (NH29): un ejecutable 'pwsh' de prueba en cada plataforma."""
    carpeta = tmp_path / "bin"
    carpeta.mkdir()
    destino = carpeta / ("pwsh.CMD" if os.name == "nt" else "pwsh")
    destino.write_text("@echo off\r\n" if os.name == "nt" else "#!/bin/sh\n", encoding="utf-8")
    if os.name != "nt":
        destino.chmod(0o755)
    monkeypatch.setenv("PATH", str(carpeta) + os.pathsep + os.environ.get("PATH", ""))
    return None, {}


@pytest.mark.parametrize("regla_id", [f"GH-{numero:02d}" for numero in range(1, 22)])
def test_despacho_y_caso_minimo_de_cada_regla(regla_por_id, regla_id, tmp_path, ruta_raiz, monkeypatch):
    regla = regla_por_id(regla_id)
    # el despacho no lanza KeyError: el validador declarado existe en validators.py
    assert callable(getattr(validators, regla["validador"], None)), regla_id
    assert regla["validador"] in engine.VALIDADORES, regla_id
    if regla_id == "GH-04":
        objetivo, contexto = _caso_gh04(regla_por_id, tmp_path)
    elif regla_id in ("GH-15", "GH-16"):
        # el criterio sintetico es de inventario contra la raiz temporal
        (tmp_path / "x.txt").write_text("hola", encoding="utf-8")
        ficha = {"items": [{"id": "C-99", "criterios":
                            [{"tipo": "inventario", "ruta": "x.txt"}]}]}
        objetivo, contexto = None, {"ficha": ficha, "raiz": str(tmp_path)}
    elif regla_id == "GH-18":
        objetivo, contexto = None, {"raiz": ruta_raiz}
    elif regla_id == "GH-20":
        objetivo, contexto = _caso_gh20(regla, tmp_path, monkeypatch)
    elif regla_id == "GH-21":
        objetivo, contexto = _caso_gh21(tmp_path, monkeypatch)
    else:
        objetivo, contexto = CASOS_MINIMOS[regla_id]
    veredicto = engine.validar(regla, objetivo, contexto)
    # el caso minimo es coherente con los params: no produce bloqueo
    assert veredicto.estado in ("OK", "DUDA"), (regla_id, veredicto.mensaje)
