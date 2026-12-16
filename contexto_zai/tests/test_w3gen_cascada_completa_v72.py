"""v7.2 — Test I4.6: cascada completa con ZaiLLM mockeado (429).

Spec v7.2 §5 Item 4 — I4.6:
> Test ejecutable: con ``ZaiLLM`` mockeado para devolver 429 siempre, invocar
> ``CicloW3.ejecutar_subagente_generacion(prompt=..., tipo_validador="d4",
> ...)``. Verificar que: (a) N1 (worker Bun) se intenta, (b) N2 (proxy) cae
> con 429, (c) N3 publica ``pending_task`` con ``tipo="generacion_texto"``.
> No se devuelve ``ultima_respuesta`` sin validar.

Este test mockea ``ZaiLLM`` para que ``llm.call()`` lance siempre una
excepción (simulando 429/timeout). Verifica que
``CicloW3.ejecutar_subagente_generacion`` invoca la cascada
(``CascadaAccesoLLM.procesar_tarea_generacion``) y, cuando N2 falla,
publica una ``pending_task`` con ``tipo="generacion_texto"`` y devuelve
``""`` (NO ``ultima_respuesta`` sin validar).
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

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


class _FakeLLM429:
    """Fake LLM que siempre lanza excepción (simula 429 sostenido)."""

    def call(self, **kwargs):
        raise ConnectionError("HTTP 429 Too Many Requests (mock v7.2 test)")

    def get_default_model_heavy(self):
        return "mock-model-heavy"

    def get_default_model_light(self):
        return "mock-model-light"

    def is_available(self):
        return False


def test_ejecutar_subagente_generacion_cascada_completa():
    """Verifica que ejecutar_subagente_generacion invoca la cascada (no
    llm.call directo) y publica pending_task cuando N2 falla."""
    from contexto_zai.pipeline_w3 import CicloW3
    from contexto_zai.pipeline_cascada import CascadaAccesoLLM

    with tempfile.TemporaryDirectory() as tmpdir_str:
        workspace = Path(tmpdir_str) / "ws"
        workspace.mkdir(parents=True, exist_ok=True)
        cascada = CascadaAccesoLLM(workspace_dir=workspace, llm=_FakeLLM429())

        # Mock _persistir_pending_task_en_disco para no escribir archivos.
        with patch(
            "contexto_zai.pipeline_cascada._persistir_pending_task_en_disco"
        ):
            texto = CicloW3.ejecutar_subagente_generacion(
                prompt="Genera D4 con restricciones reales.",
                contexto={
                    "workspace_dir": str(workspace),
                    "tema": "test_v72",
                },
                tipo_validador="d4",
                cascada=cascada,
            )

        # Verificar que devuelve "" (NO ultima_respuesta sin validar).
        assert texto == "", (
            f"v7.2 F2/I4.6 falló: ejecutar_subagente_generacion debe devolver "
            f"'' cuando la cascada no completa. Devolvió: {texto!r}"
        )
        # Verificar que N3 publicó pending_task con tipo="generacion_texto".
        pending = cascada.get_pending_tasks()
        assert len(pending) >= 1, (
            "v7.2 F2/I4.6 falló: N3 no publicó pending_task cuando N2 cayó."
        )
        for task in pending:
            assert task.tipo == "generacion_texto", (
                f"v7.2 F2/I4.6 falló: pending_task.tipo esperado "
                f"'generacion_texto', obtenido {task.tipo!r}"
            )
            assert task.context.get("tipo_validador") == "d4", (
                f"v7.2 F2/I4.6 falló: context.tipo_validador esperado 'd4', "
                f"obtenido {task.context.get('tipo_validador')!r}"
            )
        print(
            f"[OK] v7.2 F2/I4.6: cascada completa con LLM mockeado (429) → "
            f"N3 publicó {len(pending)} pending_task(s) tipo='generacion_texto'. "
            f"ejecutar_subagente_generacion devolvió ''."
        )


def test_no_llm_call_directo_in_ejecutar_subagente_generacion():
    """Verifica estáticamente que ``ejecutar_subagente_generacion`` NO
    contiene ``proxy_resp = llm.call(...)`` (Bug 3 cerrado)."""
    from contexto_zai import pipeline_w3
    src_path = Path(pipeline_w3.__file__)
    contenido = src_path.read_text(encoding="utf-8")
    # Extraer el cuerpo de ejecutar_subagente_generacion.
    inicio = contenido.find("def ejecutar_subagente_generacion(")
    assert inicio >= 0, "no se encontró ejecutar_subagente_generacion en pipeline_w3.py"
    # Fin: siguiente ``@staticmethod`` o ``def `` después del cuerpo.
    fin = contenido.find("\n    @staticmethod", inicio + 1)
    if fin < 0:
        fin = contenido.find("\n    def ", inicio + 1)
    if fin < 0:
        fin = len(contenido)
    cuerpo = contenido[inicio:fin]
    assert "proxy_resp = llm.call(" not in cuerpo, (
        "v7.2 F2/I4.1 falló: ejecutar_subagente_generacion todavía llama "
        "a 'proxy_resp = llm.call(...)' directo (Bug 3 no cerrado)."
    )
    assert "procesar_tarea_generacion" in cuerpo, (
        "v7.2 F2/I4.2 falló: ejecutar_subagente_generacion no invoca "
        "'procesar_tarea_generacion' (delegación a cascada)."
    )
    print("[OK] v7.2 F2/I4.1+I4.2: ejecutar_subagente_generacion invoca "
          "procesar_tarea_generacion (no llm.call directo).")


if __name__ == "__main__":
    import io
    try:
        if hasattr(sys.stdout, "buffer") and "utf" not in (getattr(sys.stdout, "encoding", "") or "").lower():
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    print("=== v7.2 I4.6: cascada completa con LLM mockeado ===\n")
    test_no_llm_call_directo_in_ejecutar_subagente_generacion()
    test_ejecutar_subagente_generacion_cascada_completa()
    print("\n[PASS] v7.2 I4.6: tests pasaron.")
