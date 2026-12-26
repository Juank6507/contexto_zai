# -*- coding: utf-8 -*-
"""Evidencia del Gauntlet de la E: motor y registro (E2/E3/E4)."""
import hashlib

import pytest

import engine
from engine import ErrorRegistroInvalido, validar, verificar_hash_registro

IDS_ESPERADOS = [f"GH-{numero:02d}" for numero in range(1, 22)]

REGLA_SINTETICA = {
    "id": "T-99",
    "nh": "NH0",
    "descripcion": "regla sintetica de prueba",
    "clase": "heuristica",
    "validador": "patron_advertencia",
    "params": {"patrones": ["(["]},  # regex invalido a proposito
    "rechazo": {"accion": "duda", "mensaje": "m", "remediacion": "r"},
}

REGLA_VALIDADOR_FANTASMA = dict(REGLA_SINTETICA, id="T-00", validador="no_existe",
                                params={"patrones": []})


def test_registro_real_tiene_21_reglas_gh(registro):
    assert len(registro) == 21
    assert [regla["id"] for regla in registro] == IDS_ESPERADOS


def test_todas_las_reglas_llevan_rechazo_completo(registro):
    for regla in registro:
        rechazo = regla["rechazo"]
        assert rechazo["accion"] in ("bloquear", "duda"), regla["id"]
        assert str(rechazo["mensaje"]).strip(), regla["id"]
        assert str(rechazo["remediacion"]).strip(), regla["id"]


def test_ninguna_accion_consulta_al_director(registro):
    for regla in registro:
        for campo in ("accion", "mensaje", "remediacion"):
            assert "preguntar" not in str(regla["rechazo"][campo]).lower(), regla["id"]


def test_registro_sin_rechazo_es_invalido(tmp_path):
    ruta = tmp_path / "sin_rechazo.yaml"
    ruta.write_text(
        'version: "t"\n'
        "reglas:\n"
        "  - id: T-01\n"
        "    nh: NH1\n"
        '    descripcion: "prueba"\n'
        "    clase: determinista\n"
        "    validador: guardia_comando\n"
        "    params:\n"
        '      prohibidos: ["git push"]\n',
        encoding="utf-8",
    )
    with pytest.raises(ErrorRegistroInvalido):
        engine.cargar_registro(str(ruta))


def test_registro_con_rechazo_incompleto_es_invalido(tmp_path):
    ruta = tmp_path / "rechazo_incompleto.yaml"
    ruta.write_text(
        'version: "t"\n'
        "reglas:\n"
        "  - id: T-02\n"
        "    nh: NH1\n"
        '    descripcion: "prueba"\n'
        "    clase: determinista\n"
        "    validador: guardia_comando\n"
        "    params: {}\n"
        "    rechazo:\n"
        "      accion: bloquear\n"
        '      mensaje: "falta la remediacion"\n',
        encoding="utf-8",
    )
    with pytest.raises(ErrorRegistroInvalido):
        engine.cargar_registro(str(ruta))


def test_accion_preguntar_director_es_invalida(tmp_path):
    ruta = tmp_path / "preguntar.yaml"
    ruta.write_text(
        'version: "t"\n'
        "reglas:\n"
        "  - id: T-03\n"
        "    nh: NH1\n"
        '    descripcion: "prueba"\n'
        "    clase: determinista\n"
        "    validador: guardia_comando\n"
        "    params: {}\n"
        "    rechazo:\n"
        "      accion: preguntar_director\n"
        '      mensaje: "m"\n'
        '      remediacion: "r"\n',
        encoding="utf-8",
    )
    with pytest.raises(ErrorRegistroInvalido):
        engine.cargar_registro(str(ruta))


def test_mencion_de_consulta_al_director_es_invalida(tmp_path):
    ruta = tmp_path / "mencion.yaml"
    ruta.write_text(
        'version: "t"\n'
        "reglas:\n"
        "  - id: T-04\n"
        "    nh: NH1\n"
        '    descripcion: "prueba"\n'
        "    clase: determinista\n"
        "    validador: guardia_comando\n"
        "    params: {}\n"
        "    rechazo:\n"
        "      accion: duda\n"
        '      mensaje: "detente y pregunta al Director"\n'
        '      remediacion: "r"\n',
        encoding="utf-8",
    )
    with pytest.raises(ErrorRegistroInvalido):
        engine.cargar_registro(str(ruta))


def test_verificar_hash_registro_verdadero_y_falso(ruta_rules):
    with open(ruta_rules, "rb") as manejador:
        esperado = hashlib.sha256(manejador.read()).hexdigest()
    assert verificar_hash_registro(ruta_rules, esperado) is True
    assert verificar_hash_registro(ruta_rules, esperado.upper()) is True
    assert verificar_hash_registro(ruta_rules, "0" * 64) is False


def test_validador_con_excepcion_devuelve_error_tecnico():
    veredicto = validar(REGLA_SINTETICA, "texto cualquiera", None)
    assert veredicto.estado == "ERROR_TECNICO"  # fail-closed (E1)


def test_validador_desconocido_devuelve_error_tecnico():
    veredicto = validar(REGLA_VALIDADOR_FANTASMA, "objetivo", None)
    assert veredicto.estado == "ERROR_TECNICO"


def test_el_motor_despacha_exactamente_los_11_validadores():
    assert set(engine.VALIDADORES) == {
        "guardia_ruta",
        "guardia_comando",
        "comparacion_inventario",
        "evidencia_requerida",
        "patron_advertencia",
        "trazabilidad_registro",
        "ejecucion_criterios",
        "calidad_estatica",
        "perimetro_grafo",
        "registro_encendido",
        "herramienta_volatil",
    }
