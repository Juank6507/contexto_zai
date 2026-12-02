"""v7.2 — Test I7.3: Crítico no auto-acepta cuando LLM falla.

Spec v7.2 §5 Item 7 — I7.3:
> Test ejecutable: con ``ZaiLLM`` mockeado para lanzar excepción siempre,
> invocar ``_validar_resumen_critico_subagente``. Verificar que devuelve
> ``(False, motivo)`` y la tarea pasa a ``pending_task`` (no se acepta
> automáticamente).
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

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


class _FakeLLMThrows:
    """Fake LLM que siempre lanza excepción."""

    def call(self, **kwargs):
        raise RuntimeError("LLM caído (mock v7.2 test I7.3)")

    def get_default_model_heavy(self):
        return "mock-model-heavy"

    def get_default_model_light(self):
        return "mock-model-light"

    def is_available(self):
        return False


def test_critico_devuelve_false_cuando_llm_falla():
    """Verifica que _validar_resumen_critico_subagente devuelve (False,
    motivo) cuando el LLM lanza excepción (no (True, 'Crítico omitido'))."""
    from contexto_zai.pipeline_w3 import CicloW3

    # RESUMEN que cumple formato (4 oraciones, 600-900 chars) para pasar
    # la primera validación de formato y llegar a la validación de fidelidad.
    oracion_1 = (
        "El bloque trata sobre la implementación del módulo de cascada con "
        "tres niveles de fallback para garantizar acceso al LLM."
    )
    oracion_2 = (
        "Se discutió la integración del worker Bun como primer nivel y el "
        "proxy Z.ai como segundo nivel para máxima disponibilidad."
    )
    oracion_3 = (
        "Se acordó que el Crítico debe rechazar automáticamente cuando el "
        "LLM no está disponible en vez de aceptar sin validar."
    )
    oracion_4 = (
        "El procedimiento de recuperación pasa por el agente CZAI que "
        "ejecuta las pending_tasks con el Task tool de forma autónoma."
    )
    resumen = f"{oracion_1} {oracion_2} {oracion_3} {oracion_4}"
    # Rellenar a 600+ chars para pasar validación de longitud si hace falta.
    if len(resumen) < 650:
        resumen = resumen + " " + ("x" * (650 - len(resumen)))
    bloque_content = "Contenido del bloque de prueba. " * 50

    ok, motivo = CicloW3._validar_resumen_critico_subagente(
        resumen=resumen,
        bloque_content=bloque_content,
        block_id="bloque_test_v72",
        llm=_FakeLLMThrows(),
    )
    assert ok is False, (
        f"v7.2 F2/I7.3 falló: _validar_resumen_critico_subagente debe "
        f"devolver ok=False cuando el LLM lanza excepción. Devolvió ok={ok}. "
        f"Motivo: {motivo!r}"
    )
    assert "Crítico" in motivo or "pending_task" in motivo, (
        f"v7.2 F2/I7.3 falló: motivo debe mencionar 'Crítico' o 'pending_task', "
        f"motivo={motivo!r}"
    )
    print(f"[OK] v7.2 F2/I7.3: _validar_resumen_critico_subagente devuelve "
          f"(False, motivo) cuando LLM falla. Motivo: {motivo!r}")


def test_no_formato_ok_critico_omitido_in_source():
    """Verifica estáticamente que pipeline_w3.py no contiene
    'Formato OK (Crítico omitido)' en código activo."""
    from contexto_zai import pipeline_w3
    contenido = Path(pipeline_w3.__file__).read_text(encoding="utf-8")
    # Buscar "Formato OK (Crítico omitido)" — debe estar ausente.
    assert "Formato OK (Crítico omitido)" not in contenido, (
        "v7.2 F2/I7.1 falló: pipeline_w3.py todavía contiene "
        "'Formato OK (Crítico omitido)' en código activo."
    )
    assert "Crítico omitido" not in contenido, (
        "v7.2 F2/I7.1 falló: pipeline_w3.py todavía contiene 'Crítico omitido'."
    )
    print("[OK] v7.2 F2/I7.1: pipeline_w3.py no contiene 'Formato OK "
          "(Crítico omitido)' en código activo.")


def test_tres_returns_false_en_validar_resumen_critico_subagente():
    """Verifica que hay 3 returns False con motivos específicos."""
    from contexto_zai import pipeline_w3
    contenido = Path(pipeline_w3.__file__).read_text(encoding="utf-8")
    # Buscar el cuerpo del método _validar_resumen_critico_subagente.
    inicio = contenido.find("def _validar_resumen_critico_subagente(")
    assert inicio >= 0, "_validar_resumen_critico_subagente no encontrada"
    fin = contenido.find("\n    @staticmethod", inicio + 1)
    if fin < 0:
        fin = contenido.find("\n    def ", inicio + 1)
    if fin < 0:
        fin = len(contenido)
    cuerpo = contenido[inicio:fin]
    expected_motives = [
        "Crítico: ZaiLLM no disponible",
        "Crítico: config no disponible",
        "Crítico: llamada LLM falló",
    ]
    for motive in expected_motives:
        assert motive in cuerpo, (
            f"v7.2 F2/I7.2 falló: el método no devuelve False con motivo "
            f"'{motive}'. Cuerpo:\n{cuerpo[:2000]}"
        )
    print("[OK] v7.2 F2/I7.2: _validar_resumen_critico_subagente tiene 3 "
          "returns False con motivos específicos.")


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.2 I7.3: Crítico no auto-acepta ===\n")
    test_no_formato_ok_critico_omitido_in_source()
    test_tres_returns_false_en_validar_resumen_critico_subagente()
    test_critico_devuelve_false_cuando_llm_falla()
    print("\n[PASS] v7.2 I7.3: tests pasaron.")
