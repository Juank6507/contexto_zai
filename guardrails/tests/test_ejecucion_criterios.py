# -*- coding: utf-8 -*-
"""Gauntlet de la E (v1.9): validador ejecucion_criterios (GH-15/GH-16) —
catalogo cerrado presencia/ausencia/test_existente/inventario, fail-closed."""
import pytest

import engine
import validators

REGLA = {"id": "T-15", "nh": "NH0", "descripcion": "prueba", "clase": "determinista",
         "validador": "ejecucion_criterios",
         "params": {"alcance": "gauntlet", "comandos_permitidos": ["python3 -m pytest"]},
         "rechazo": {"accion": "bloquear", "mensaje": "m", "remediacion": "r"}}


def _ficha(criterios):
    return {"items": [{"id": "C-98", "decision": "prueba", "criterios": criterios}]}


def _contexto(tmp_path, ficha):
    return {"ficha": ficha, "raiz": str(tmp_path)}


def test_presencia_ok_y_fallo_por_umbral(tmp_path):
    (tmp_path / "a.txt").write_text("hola hola", encoding="utf-8")
    ok = validators.ejecucion_criterios(
        REGLA, None, _contexto(tmp_path, _ficha([{"tipo": "presencia", "objetivo": "a.txt",
                                                  "patron": "hola", "esperado": 2}])))
    fallo = validators.ejecucion_criterios(
        REGLA, None, _contexto(tmp_path, _ficha([{"tipo": "presencia", "objetivo": "a.txt",
                                                  "patron": "hola", "esperado": 3}])))
    assert ok.estado == "OK" and fallo.estado == "VIOLACION"


def test_ausencia_con_cero_coincidencias_ok(tmp_path):
    (tmp_path / "b.txt").write_text("limpio", encoding="utf-8")
    veredicto = validators.ejecucion_criterios(
        REGLA, None, _contexto(tmp_path, _ficha([{"tipo": "ausencia", "objetivo": "b.txt",
                                                  "patron": "retirado", "esperado": 0}])))
    assert veredicto.estado == "OK" and "1 criterios" in veredicto.mensaje


def test_inventario_existe_y_ausente(tmp_path):
    (tmp_path / "c.txt").write_text("x", encoding="utf-8")
    ok = validators.ejecucion_criterios(
        REGLA, None, _contexto(tmp_path, _ficha([{"tipo": "inventario", "ruta": "c.txt"}])))
    fallo = validators.ejecucion_criterios(
        REGLA, None, _contexto(tmp_path, _ficha([{"tipo": "inventario", "ruta": "no/esta"}])))
    assert ok.estado == "OK" and fallo.estado == "VIOLACION"


def test_comando_fuera_del_prefijo_autorizado_bloquea(tmp_path):
    ficha = _ficha([{"tipo": "test_existente", "comando": "rm -rf /", "esperado": "exit_0"}])
    veredicto = validators.ejecucion_criterios(REGLA, None, _contexto(tmp_path, ficha))
    assert veredicto.estado == "VIOLACION" and "catalogo autorizado" in veredicto.mensaje


def test_comando_autorizado_exit_0(tmp_path):
    ficha = _ficha([{"tipo": "test_existente", "comando": "python3 -m pytest --version",
                     "esperado": "exit_0"}])
    resultados = validators.ejecutar_todos_los_criterios(ficha, str(tmp_path),
                                                         ["python3 -m pytest"])
    assert resultados[0]["ok"] and "exit=0" in resultados[0]["detalle"]
    veredicto = validators.ejecucion_criterios(REGLA, None, _contexto(tmp_path, ficha))
    assert veredicto.estado == "OK"


def test_tipo_fuera_del_catalogo_es_fallo(tmp_path):
    ficha = _ficha([{"tipo": "shell_libre", "comando": "cualquier cosa"}])
    veredicto = validators.ejecucion_criterios(REGLA, None, _contexto(tmp_path, ficha))
    assert veredicto.estado == "VIOLACION" and "catalogo cerrado" in veredicto.mensaje


def test_ids_de_criterios_con_numeracion_por_item(tmp_path):
    (tmp_path / "a.txt").write_text("hola", encoding="utf-8")
    ficha = _ficha([{"tipo": "presencia", "objetivo": "a.txt", "patron": "hola"},
                    {"tipo": "inventario", "ruta": "a.txt"}])
    resultados = validators.ejecutar_todos_los_criterios(ficha, str(tmp_path), [])
    assert [r["id"] for r in resultados] == ["C-98.1", "C-98.2"]
    assert all(r["ok"] for r in resultados)


def test_contexto_incompleto_error_tecnico():
    veredicto = engine.validar(REGLA, None, {"raiz": "/tmp"})
    assert veredicto.estado == "ERROR_TECNICO"  # fail-closed (E1)


def test_patron_literal_con_metacaracteres_regex(tmp_path):
    """D7-1 (v2.0): el patron del criterio es LITERAL (re.escape), no regex --
    patrones congelados como ') instancia esta plantilla' o '[Categor' cuentan
    como subcadena exacta (defecto descubierto por el Gauntlet v2.0)."""
    (tmp_path / "b.txt").write_text("(Critico) instancia esta plantilla\nplantilla retirada\n",
                                    encoding="utf-8")
    ok = validators.ejecucion_criterios(
        REGLA, None, _contexto(tmp_path, _ficha([{"tipo": "presencia", "objetivo": "b.txt",
                                                  "patron": ") instancia esta plantilla",
                                                  "esperado": 1}])))
    ausente = validators.ejecucion_criterios(
        REGLA, None, _contexto(tmp_path, _ficha([{"tipo": "ausencia", "objetivo": "b.txt",
                                                  "patron": "[Categor", "esperado": 0}])))
    assert ok.estado == "OK"
    assert ausente.estado == "OK"
