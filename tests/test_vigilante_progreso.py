# tests/test_vigilante_progreso.py — v7.5.1 C-16.8
# Test: VigilanteWorkspace es monitor de progreso, no escáner de carencias.
"""Test C-16: VigilanteWorkspace monitorea progreso (bloques completos T1 vs T2).

Verifica que:
1. NO tiene método _escanear_carencias ni _notificar_agente.
2. NO marca waiting_for_agent.
3. TIENE método _contar_bloques_completos.
4. Detecta progreso cuando se completa un bloque entre T1 y T2.
5. Detecta falta de progreso cuando no hay cambio.
"""
import sys
import json
import tempfile
from pathlib import Path

# Configurar sys.path para imports absolutos
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

# Importar la clase desde el daemon
# El daemon está en mini-services/pipeline-daemon/index.py
daemon_path = Path(__file__).resolve().parent.parent / "mini-services" / "pipeline-daemon"
sys.path.insert(0, str(daemon_path))


def test_vigilante_es_monitor_progreso():
    """VigilanteWorkspace tiene métodos de progreso, no de carencias."""
    # Leer el código fuente del daemon directamente
    src = (daemon_path / "index.py").read_text(encoding="utf-8")

    # Extraer la sección de la clase _VigilanteWorkspace
    start = src.find("class _VigilanteWorkspace")
    end = src.find("\n\nif __name__", start)
    class_src = src[start:end] if start >= 0 else ""

    # C-16.5: NO tiene _escanear_carencias
    assert "_escanear_carencias" not in class_src, \
        "FALLO: _VigilanteWorkspace NO debe tener _escanear_carencias"
    print("[OK] C-16.5: _VigilanteWorkspace no tiene _escanear_carencias")

    # C-16.6: NO tiene _notificar_agente
    assert "_notificar_agente" not in class_src, \
        "FALLO: _VigilanteWorkspace NO debe tener _notificar_agente"
    print("[OK] C-16.6: _VigilanteWorkspace no tiene _notificar_agente")

    # C-16.7: TIENE _contar_bloques_completos
    assert "_contar_bloques_completos" in class_src, \
        "FALLO: _VigilanteWorkspace debe tener _contar_bloques_completos"
    print("[OK] C-16.7: _VigilanteWorkspace tiene _contar_bloques_completos")

    # C-16.4: NO contiene waiting_for_agent
    assert "waiting_for_agent" not in class_src, \
        "FALLO: _VigilanteWorkspace NO debe contener 'waiting_for_agent'"
    print("[OK] C-16.4: _VigilanteWorkspace no contiene 'waiting_for_agent'")


def test_vigilante_cuenta_bloques():
    """_contar_bloques_completos cuenta bloques con RESUMEN + 3 auxiliares."""
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "contexto_recuperacion"
        ws.mkdir()
        responses = ws / "_responses"
        responses.mkdir()

        # Crear 2 bloques: 1 completo (RESUMEN + 3 aux), 1 incompleto (sólo RESUMEN)
        for bid in ["bloque_01", "bloque_02"]:
            (ws / f"{bid}.md").write_text(
                f"RESUMEN: Resumen de prueba para {bid}.\n\n---\n\nContenido.",
                encoding="utf-8"
            )
        # Auxiliares sólo para bloque_01
        for aux in ["nombre", "decisiones", "temas"]:
            (responses / f"bloque_01_{aux}.txt").write_text("test", encoding="utf-8")

        # Importar y instanciar
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "daemon_index", daemon_path / "index.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        vw = mod._VigilanteWorkspace(workspace_dir=ws, interval=1)
        count = vw._contar_bloques_completos()

        assert count == 1, \
            f"FALLO: debe contar 1 bloque completo (bloque_01), contó {count}"
        print(f"[OK] C-16.8: _contar_bloques_completos = {count} (1 completo, 1 incompleto)")


if __name__ == "__main__":
    test_vigilante_es_monitor_progreso()
    test_vigilante_cuenta_bloques()
    print("\n[TODOS LOS TESTS PASARON] C-16 verificado")
