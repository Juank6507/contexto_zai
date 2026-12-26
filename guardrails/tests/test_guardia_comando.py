# -*- coding: utf-8 -*-
"""Gauntlet de la E: guardia_comando (GH-01: sin commit/push; merge permitido)."""
import validators


def test_gh01_git_push_viola(regla_por_id):
    veredicto = validators.guardia_comando(regla_por_id("GH-01"), "git push origin main")
    assert veredicto.estado == "VIOLACION"


def test_gh01_git_commit_viola(regla_por_id):
    veredicto = validators.guardia_comando(regla_por_id("GH-01"), "git commit -m x")
    assert veredicto.estado == "VIOLACION"


def test_gh01_git_merge_ok(regla_por_id):
    veredicto = validators.guardia_comando(regla_por_id("GH-01"), "git merge feature")
    assert veredicto.estado == "OK"


def test_gh01_git_status_ok(regla_por_id):
    veredicto = validators.guardia_comando(regla_por_id("GH-01"), "git status")
    assert veredicto.estado == "OK"


def test_gh01_los_permitidos_se_evaluan_antes(regla_por_id):
    """Un comando permitido explicitamente no viola aunque la cadena contenga
    la palabra de un patron prohibido (permitidos primero)."""
    veredicto = validators.guardia_comando(regla_por_id("GH-01"), "git merge origin/main")
    assert veredicto.estado == "OK"
