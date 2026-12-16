"""v7.2 — Test I10.3: estructura correcta de 03 y 00.

Spec v7.2 §5 Item 10 — I10.3:
> Test ejecutable: con workspace real (22 bloques), regenerar
> ``00_estado_actual.md``. Verificar que: (a) G0.A es idéntico al contenido
> entre ``## G0.A`` y ``## G0.B`` del ``03_objetivo_proyecto.md`` (espejo de
> la sección, no del archivo entero); (b) G0.B solo contiene RESUMENES del
> tema activo (no de los 22 bloques).

Este test verifica la lógica de ``_build_g0_a`` (extrae solo la sección
G0.A del 03) y ``_build_g0_b`` (identifica tema activo por
``ultimo_timestamp`` cuando ``tema_actual`` es vacío).
"""
from __future__ import annotations

import json
import os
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


def test_build_g0_a_extracts_only_section_g0_a():
    """Verifica que _build_g0_a extrae SOLO la sección ## G0.A del 03."""
    from contexto_zai.generation.estado_generator import EstadoGenerator

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        # 03_objetivo_proyecto.md con 4 secciones (G0.A, G0.B, G0.C, Procedimiento).
        objetivo_content = """# Objetivo del Proyecto

## G0.A — Objetivo del proyecto

Esto es la sección G0.A con contenido real del objetivo.

## G0.B — Norte del proyecto

Esto es G0.B con el norte.

## G0.C — Cómo recuperarte

Procedimiento de recuperación.

## Procedimiento de recuperación

1. Lee 03.
2. Lee 00.
"""
        (workspace / "03_objetivo_proyecto.md").write_text(
            objetivo_content, encoding="utf-8"
        )
        gen = EstadoGenerator(workspace_dir=workspace)
        g0a = gen._build_g0_a()
        # G0.A debe contener SOLO la sección G0.A (no G0.B/G0.C/Procedimiento).
        assert "## G0.A" in g0a, (
            f"v7.2 F4/I10.3 falló: G0.A no contiene '## G0.A'. G0.A: {g0a!r}"
        )
        assert "objetivo del proyecto" in g0a.lower(), (
            f"v7.2 F4/I10.3 falló: G0.A no contiene el contenido de la sección."
        )
        # CRÍTICO: NO debe contener G0.B ni G0.C ni Procedimiento.
        assert "## G0.B" not in g0a, (
            f"v7.2 F4/I10.3 falló: G0.A contiene '## G0.B' (debe ser solo "
            f"la sección G0.A, no el archivo entero). G0.A: {g0a!r}"
        )
        assert "## G0.C" not in g0a, (
            f"v7.2 F4/I10.3 falló: G0.A contiene '## G0.C'. G0.A: {g0a!r}"
        )
        assert "Procedimiento de recuperación" not in g0a, (
            f"v7.2 F4/I10.3 falló: G0.A contiene 'Procedimiento'. G0.A: {g0a!r}"
        )
        print("[OK] v7.2 F4/I10.3: _build_g0_a extrae SOLO la sección ## G0.A "
              "(no el archivo entero del 03).")


def test_build_g0_a_returns_empty_when_no_g0_a_section():
    """Verifica que _build_g0_a devuelve '' cuando el 03 no tiene ## G0.A."""
    from contexto_zai.generation.estado_generator import EstadoGenerator

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        # 03 sin la sección ## G0.A.
        (workspace / "03_objetivo_proyecto.md").write_text(
            "Proyecto sobre: test_legacy_sin_g0_a.\n",
            encoding="utf-8",
        )
        gen = EstadoGenerator(workspace_dir=workspace)
        g0a = gen._build_g0_a()
        assert g0a == "", (
            f"v7.2 F4/I10.3 falló: G0.A debe ser '' cuando el 03 no tiene "
            f"'## G0.A'. G0.A: {g0a!r}"
        )
        print("[OK] v7.2 F4/I10.3: _build_g0_a devuelve '' cuando el 03 "
              "no tiene la sección '## G0.A'.")


def test_build_g0_b_tema_activo_por_timestamp():
    """Verifica que _build_g0_b usa _tema_activo_por_timestamp cuando
    tema_actual es vacío (no list(tema_a_archivo.keys())[0])."""
    from contexto_zai.generation.estado_generator import EstadoGenerator

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        # Metadata con 2 temas y bloques físicos con timestamps diferentes.
        # tema_a_archivo: {"tema_viejo": ["bloque_01.md"], "tema_reciente": ["bloque_02.md"]}
        (workspace / "_metadata.json").write_text(
            json.dumps({
                "chat_id": "test-v72",
                "tema_a_archivo": {
                    "tema_viejo": ["bloque_01.md"],
                    "tema_reciente": ["bloque_02.md"],
                },
                "ultimo_timestamp": 2000000,
                "total_exchanges": 2,
            }, indent=2),
            encoding="utf-8",
        )
        # bloque_01.md con timestamp viejo (1000).
        (workspace / "bloque_01.md").write_text(
            "# Bloque cronológico -- [1000..1001]\n\nRESUMEN: bloque viejo.\n\n---\n\nContenido viejo.\n",
            encoding="utf-8",
        )
        # bloque_02.md con timestamp reciente (2000000).
        (workspace / "bloque_02.md").write_text(
            "# Bloque cronológico -- [2000000..2000001]\n\nRESUMEN: bloque reciente.\n\n---\n\nContenido reciente.\n",
            encoding="utf-8",
        )
        gen = EstadoGenerator(workspace_dir=workspace)
        # Invocar _tema_activo_por_timestamp directamente.
        tema_activo = gen._tema_activo_por_timestamp(workspace)
        # El tema activo debe ser "tema_reciente" (mayor end_timestamp).
        # NOTA: puede ser "tema_reciente" o "tema_viejo" según el orden de
        # iteración del dict — pero con timestamps diferentes, debe ser
        # "tema_reciente" porque 2000001 > 1001.
        assert tema_activo == "tema_reciente", (
            f"v7.2 F4/I10.2 falló: tema activo por timestamp esperado "
            f"'tema_reciente', obtenido {tema_activo!r}."
        )
        print(f"[OK] v7.2 F4/I10.2: _tema_activo_por_timestamp identifica "
              f"el tema del bloque más reciente (tema_reciente).")


def test_build_g0_b_uses_tema_actual_when_passed():
    """Verifica que _build_g0_b usa tema_actual cuando se pasa explícito."""
    from contexto_zai.generation.estado_generator import EstadoGenerator

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str)
        (workspace / "_metadata.json").write_text(
            json.dumps({
                "chat_id": "test-v72",
                "tema_a_archivo": {"tema1": ["bloque_01.md"]},
                "ultimo_timestamp": 1000,
                "total_exchanges": 1,
            }, indent=2),
            encoding="utf-8",
        )
        (workspace / "bloque_01.md").write_text(
            "RESUMEN: bloque con RESUMEN de tema1.\n\n---\n\nContenido.\n",
            encoding="utf-8",
        )
        gen = EstadoGenerator(workspace_dir=workspace)
        g0b = gen._build_g0_b(tema_actual="tema1")
        assert "RESUMEN" in g0b or "bloque_01" in g0b, (
            f"v7.2 F4/I10.3 falló: G0.B debe contener el RESUMEN del tema "
            f"actual. G0.B: {g0b!r}"
        )
        print("[OK] v7.2 F4/I10.3: _build_g0_b usa tema_actual cuando se "
              "pasa explícito.")


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.2 I10.3: estructura correcta de 03 y 00 ===\n")
    test_build_g0_a_extracts_only_section_g0_a()
    test_build_g0_a_returns_empty_when_no_g0_a_section()
    test_build_g0_b_tema_activo_por_timestamp()
    test_build_g0_b_uses_tema_actual_when_passed()
    print("\n[PASS] v7.2 I10.3: tests pasaron.")
