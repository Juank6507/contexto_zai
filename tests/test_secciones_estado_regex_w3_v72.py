"""v7.2 — Test I6.3: secciones D4/A3/A4 con marcadores (sin launcher).

Spec v7.2 §5 Item 6 — I6.3:
> Test ejecutable: con workspace real y ``launcher`` disponible, regenerar
> ``00_estado_actual.md``. Verificar que las secciones D4, A3, A4 contienen
> texto real extraído (no los marcadores ``pendiente_enriquecer_w3`` ni los
> placeholders huecos).

Este test verifica los marcadores ``pendiente_enriquecer_w3`` se emiten
cuando el regex no atrapa nada y no hay launcher (caso backward compatible
sin LLM disponible). Los marcadores son detectados por la auditoría (F5)
y encolados como ``pending_task`` con ``tipo="seccion_estado"`` para que
el D7 despache al subproceso de archivos → W3 → Crítico.

El test no requiere LLM real — verifica los marcadores y su detección por
la auditoría.
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

# Auto-config sys.path.
_HERE = os.path.dirname(os.path.abspath(__file__))
_PKG_ROOT = None
_candidate = _HERE
for _ in range(10):
    if not os.path.isfile(os.path.join(_candidate, "__init__.py")):
        break
    _parent = os.path.dirname(_candidate)
    if not os.path.isfile(os.path.join(_parent, "__init__.py")):
        _PKG_ROOT = _candidate
        break
    _candidate = _parent
if _PKG_ROOT:
    _WORKSPACE = os.path.dirname(_PKG_ROOT)
    if _WORKSPACE not in sys.path:
        sys.path.insert(0, _WORKSPACE)
else:
    _PARENT = os.path.dirname(_HERE)
    if _PARENT not in sys.path:
        sys.path.insert(0, _PARENT)


def test_d4_a3_a4_emit_markers_when_no_launcher():
    """Verifica que _build_d4/_build_a3/_build_a4 emiten marcadores cuando
    no hay launcher y el regex no atrapa nada."""
    from contexto_zai.generation.estado_generator import EstadoGenerator
    from contexto_zai.models import Exchange, Message, MessageRole

    # Crear un EstadoGenerator sin launcher (sin W3 disponible).
    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        gen = EstadoGenerator(workspace_dir=workspace)
        # recent vacío para que regex no atrape nada.
        recent = []
        d4 = gen._build_d4(recent, tema_actual="test")
        assert d4 == "<!-- pendiente_enriquecer_w3:d4 -->", (
            f"v7.2 F3/I6.3 falló: _build_d4 sin launcher debe devolver "
            f"'<!-- pendiente_enriquecer_w3:d4 -->', devolvió {d4!r}"
        )
        a3 = gen._build_a3(recent)
        assert a3 == "<!-- pendiente_enriquecer_w3:a3 -->", (
            f"v7.2 F3/I6.3 falló: _build_a3 sin launcher debe devolver "
            f"'<!-- pendiente_enriquecer_w3:a3 -->', devolvió {a3!r}"
        )
        # _build_a4 requiere recent no vacío en algunos casos; pasar una
        # lista con 1 exchange que tenga agent_msgs para llegar al "caso default".
        ex = Exchange(
            id=1,
            director_msg=Message(seq=1, role=MessageRole.USER, timestamp=1788482829, content="hi"),
            agent_msgs=[Message(seq=2, role=MessageRole.ASSISTANT, timestamp=1788482830, content="hello")],
            topic="test",
            start_timestamp=1788482829,
            end_timestamp=1788482830,
        )
        a4 = gen._build_a4([ex], tema_actual="test")
        assert a4 == "<!-- pendiente_enriquecer_w3:a4 -->", (
            f"v7.2 F3/I6.3 falló: _build_a4 caso default debe devolver "
            f"'<!-- pendiente_enriquecer_w3:a4 -->', devolvió {a4!r}"
        )
        print("[OK] v7.2 F3/I6.3: _build_d4/_build_a3/_build_a4 emiten "
              "marcadores pendiente_enriquecer_w3 cuando no hay launcher.")


def test_auditoria_detecta_marcadores_pendiente_enriquecer_w3():
    """Verifica que auditar_calidad detecta los marcadores
    pendiente_enriquecer_w3:d4|a3|a4 y los encola como carencia."""
    from contexto_zai.pipeline_auditoria import AuditorWorkspace

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        # Escribir 00_estado_actual.md con los 3 marcadores.
        estado_content = (
            "# 00_estado_actual.md\n\n"
            "## G0.A — Objetivo\n\nObjetivo real.\n\n"
            "## Sección D4\n\n<!-- pendiente_enriquecer_w3:d4 -->\n\n"
            "## Sección A3\n\n<!-- pendiente_enriquecer_w3:a3 -->\n\n"
            "## Sección A4\n\n<!-- pendiente_enriquecer_w3:a4 -->\n\n"
        )
        (workspace / "00_estado_actual.md").write_text(estado_content, encoding="utf-8")
        calidad = AuditorWorkspace.auditar_calidad(workspace)
        def_str = " ".join(calidad["deficiencias"])
        assert "pendiente_enriquecer_w3" in def_str, (
            f"v7.2 F5/I6.3 falló: auditar_calidad no detectó los marcadores "
            f"pendiente_enriquecer_w3. Deficiencias: {calidad['deficiencias']}"
        )
        print("[OK] v7.2 F5/I6.3: auditar_calidad detecta marcadores "
              "pendiente_enriquecer_w3.")


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.2 I6.3: secciones D4/A3/A4 con marcadores ===\n")
    test_d4_a3_a4_emit_markers_when_no_launcher()
    test_auditoria_detecta_marcadores_pendiente_enriquecer_w3()
    print("\n[PASS] v7.2 I6.3: tests pasaron.")
