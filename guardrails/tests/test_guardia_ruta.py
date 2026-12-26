# -*- coding: utf-8 -*-
"""Gauntlet de la E: guardia_ruta (GH-02 ubicacion de entregas, GH-04 append-only)."""
import validators


def test_gh02_entrega_fuera_de_download_viola(regla_por_id):
    veredicto = validators.guardia_ruta(regla_por_id("GH-02"), "informes/entrega_v1.8.zip",
                                        {"operacion": "entrega"})
    assert veredicto.estado == "VIOLACION"
    assert veredicto.remediacion  # cable de rechazo del registro


def test_gh02_entrega_en_download_ok(regla_por_id):
    veredicto = validators.guardia_ruta(regla_por_id("GH-02"), "download/estrategia_v1.8.zip",
                                        {"operacion": "entrega"})
    assert veredicto.estado == "OK"


def test_gh02_no_aplica_fuera_de_operacion_entrega(regla_por_id):
    veredicto = validators.guardia_ruta(regla_por_id("GH-02"), "informes/nota.md",
                                        {"operacion": "escritura"})
    assert veredicto.estado == "OK"


def test_gh04_reescritura_del_worklog_viola(regla_por_id, tmp_path):
    existente = "--- ENTRADAS ---\n### Sesion 1\n"
    protegido = tmp_path / "worklog_EP.md"
    protegido.write_text("historia reescrita sin el pasado\n", encoding="utf-8")
    veredicto = validators.guardia_ruta(
        regla_por_id("GH-04"), str(protegido),
        {"operacion": "escritura", "contenido_existente": existente,
         "contenido_propuesto": protegido.read_text(encoding="utf-8")})
    assert veredicto.estado == "VIOLACION"


def test_gh04_append_del_worklog_ok(regla_por_id, tmp_path):
    existente = "--- ENTRADAS ---\n### Sesion 1\n"
    propuesto = existente + "### Sesion 2\n"
    protegido = tmp_path / "worklog_EP.backup.md"
    protegido.write_text(propuesto, encoding="utf-8")
    veredicto = validators.guardia_ruta(
        regla_por_id("GH-04"), str(protegido),
        {"operacion": "escritura", "contenido_existente": existente,
         "contenido_propuesto": propuesto})
    assert veredicto.estado == "OK"


def test_gh04_operacion_append_ok(regla_por_id, tmp_path):
    protegido = tmp_path / "worklog_EP.md"
    protegido.write_text("lo que sea\n", encoding="utf-8")
    veredicto = validators.guardia_ruta(regla_por_id("GH-04"), str(protegido),
                                        {"operacion": "append"})
    assert veredicto.estado == "OK"


def test_gh04_fichero_no_protegido_ok(regla_por_id, tmp_path):
    ajeno = tmp_path / "otro.md"
    ajeno.write_text("x\n", encoding="utf-8")
    veredicto = validators.guardia_ruta(regla_por_id("GH-04"), str(ajeno),
                                        {"operacion": "escritura"})
    assert veredicto.estado == "OK"
