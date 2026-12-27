# tests/test_precondicion_daemon_v80.py -- pytest de la precondición dura del daemon (C-04, ciclo R1-R5 v8.0).
"""Precondición dura del daemon: verificación HTTP REAL a nivel de FUNCIÓN DE CHEQUEO.

La función de chequeo es `_verificar_servicio` en
mini-services/pipeline-daemon/index.py (intervención quirúrgica v8.0,
C-04/C-05). Se importa el módulo real con el patrón del proyecto
(importlib.util.spec_from_file_location — mismo que test_vigilante_progreso.py;
efecto colateral conocido: el import trunca serve.log, igual que en los tests
existentes). El chequeo es HTTP REAL: contra el dev server vivo (3000) mide
ON; contra un puerto REAL SIN SERVICIO mide OFF — eso NO es un mock de datos:
es la configuración real de la comprobación HTTP.

La prueba con el dev server FÍSICAMENTE detenido (rechazo END-TO-END del
endpoint con restauración inmediata) la ejecuta el Crítico: el permiso de
trabajo de esta intervención prohíbe detener el dev server. Aquí se prueba
la MISMA decisión del manejador inyectando el chequeo a nivel de módulo
(monkeypatch declarado): se fuerza la rama OFF para verificar que
_handle_ampliar_contexto RECHAZA con motivo y sin auto-encendido.
"""
import importlib.util
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
DAEMON = RAIZ_PROYECTO / "mini-services" / "pipeline-daemon" / "index.py"


def _url_viva(url: str, timeout: float = 2.0) -> bool:
    """Sonda HTTP honesta (fix v8.1): True si un servicio responde en esa URL.

    Cualquier respuesta HTTP (incluida 4xx) cuenta como servicio vivo: lo que
    se averigua es si hay alguien escuchando. Sirve para SALTAR con motivo
    honesto las pruebas real-ON cuando el entorno no tiene los servicios
    encendidos (p. ej. la PC del Director): el Gauntlet del sandbox las
    ejecuta con el entorno real en marcha.
    """
    try:
        urllib.request.urlopen(url, timeout=timeout)
        return True
    except urllib.error.HTTPError:
        return True  # el servicio responde (el código lo decide el endpoint)
    except Exception:
        return False


def _cargar_daemon():
    spec = importlib.util.spec_from_file_location("daemon_index_v80", str(DAEMON))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _puerto_muerto() -> int:
    """Puerto REAL sin servicio (bind ephemeral + close). Configuración real del chequeo, no mock."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    puerto = s.getsockname()[1]
    s.close()
    return puerto


@pytest.fixture()
def daemon():
    return _cargar_daemon()


def test_verificar_servicio_real_on_contra_dev_server_vivo(daemon):
    """La función de chequeo mide el dev server REAL (3000 ON en este entorno) por HTTP real.

    Fix v8.1 (skip honesto): si el dev server no está encendido en el entorno,
    no hay medición ON que afirmar: se salta con motivo. La rama OFF se
    prueba SIEMPRE aparte contra un puerto real sin servicio.
    """
    if not _url_viva(daemon.DEVSERVER_URL):
        pytest.skip(
            "dev server no vivo en este entorno (sin respuesta HTTP en "
            + daemon.DEVSERVER_URL + "): la prueba real-ON la ejecuta el Gauntlet "
            "del sandbox; la medición OFF se prueba en test_verificar_servicio_off"
        )
    disponible, detalle = daemon._verificar_servicio()
    assert disponible is True
    assert "HTTP 200" in detalle, f"chequeo HTTP real contra {daemon.DEVSERVER_URL}: {detalle}"


def test_verificar_servicio_off_contra_puerto_sin_servicio(daemon):
    """La función de chequeo mide OFF por HTTP real contra un puerto REAL sin servicio."""
    muerto = _puerto_muerto()
    disponible, detalle = daemon._verificar_servicio(url=f"http://127.0.0.1:{muerto}/", timeout=1.5)
    assert disponible is False
    assert "sin respuesta" in detalle, f"puerto {muerto} sin servicio ⇒ sin respuesta: {detalle}"


def test_criterio_no404_proxy_montado(daemon):
    """Criterio E-09 (no404): la ruta del proxy N2 montada responde GET != 404 (hoy 405).

    Fix v8.1 (skip honesto): si el dev server (donde vive el proxy N2) no
    está encendido, la ruta no puede estar montada: se salta con motivo.
    """
    if not _url_viva(daemon.PROXY_RUTA_URL):
        pytest.skip(
            "proxy N2 no vivo en este entorno (sin respuesta HTTP en "
            + daemon.PROXY_RUTA_URL + "): la prueba con el proxy montado la "
            "ejecuta el Gauntlet del sandbox"
        )
    disponible, detalle = daemon._verificar_servicio(daemon.PROXY_RUTA_URL, criterio="no404")
    assert disponible is True and "405" in detalle
    # y el criterio estricto 200 la daría por no disponible (es POST-only)
    estricto, _ = daemon._verificar_servicio(daemon.PROXY_RUTA_URL)
    assert estricto is False


def test_manejador_rechaza_con_dev_server_off(daemon, monkeypatch):
    """C-04 en el manejador: chequeo OFF ⇒ rechazo con motivo, SIN auto-encendido del dev server.

    Monkeypatch declarado: se sustituye la función de chequeo A NIVEL DE MÓDULO
    para forzar la rama OFF y verificar la DECISIÓN del manejador (la función de
    chequeo real se prueba aparte contra servicios reales). La prueba física con
    el dev server detenido corresponde al Crítico (restauración inmediata).
    """
    llamada = {"n": 0}

    def _chequeo_off(*args, **kwargs):
        llamada["n"] += 1
        return False, f"GET http://127.0.0.1:{_puerto_muerto()}/ -> sin respuesta (chequeo OFF inyectado)"

    monkeypatch.setattr(daemon, "_verificar_servicio", _chequeo_off)
    resultado = daemon.PipelineDaemonServer._handle_ampliar_contexto(object(), {"source_type": "file", "source_path": "x"})
    assert llamada["n"] == 1, "el chequeo corre ANTES de ejecutar la acción"
    assert resultado.get("rechazado") is True
    assert "dev server" in resultado["error"], "el rechazo nombra la precondición dura del dev server"
    assert "sin respuesta" in resultado["motivo"], "el motivo porta la medición real (chequeo HTTP sin servicio)"
    assert resultado.get("no_auto_encendido_dev_server") is True


def test_manejador_no_rechaza_con_dev_server_on(daemon, monkeypatch):
    """Con chequeo ON la precondición deja pasar (luego fallaría en la validación de campos, NO por precondición)."""
    monkeypatch.setattr(daemon, "_verificar_servicio", lambda *a, **k: (True, "GET http://127.0.0.1:3000/ -> HTTP 200"))
    resultado = daemon.PipelineDaemonServer._handle_ampliar_contexto(object(), {})
    assert resultado.get("rechazado") is None, "con dev server ON la precondición dura NO rechaza"
    assert "faltan campos" in resultado.get("error", ""), "sin la precondición activa, el error es el de validación de campos"


def test_status_mide_disponibilidad_en_cada_lectura(daemon, monkeypatch):
    """C-05: _read_status incluye disponibilidad MEDIDA (3 piezas) junto a los conteos.

    Fix v8.1 (skip honesto): la disponibilidad se MIDE contra servicios
    reales; si el dev server o el worker no están encendidos en el entorno,
    no hay disponibilidad que afirmar: se salta con motivo. El Gauntlet del
    sandbox la ejecuta con los servicios vivos.
    """
    import tempfile, json

    caidos = [n for n, u in (("devserver", daemon.DEVSERVER_URL), ("worker", daemon.WORKER_HEALTH_URL)) if not _url_viva(u)]
    if caidos:
        pytest.skip(
            "servicios no vivos en este entorno (" + ", ".join(caidos) + "): la medición "
            "real-ON de disponibilidad la ejecuta el Gauntlet del sandbox"
        )
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        # sin _processed_blocks.json: conteos a 0 + disponibilidad medida
        server = daemon.PipelineDaemonServer.__new__(daemon.PipelineDaemonServer)  # sin bind de puerto
        server._workspace_dir = ws
        cuerpo = server._read_status()
        assert cuerpo["exists"] is False
        disp = cuerpo["disponibilidad"]
        assert sorted(disp.keys()) == ["devserver", "proxy", "worker"]
        assert disp["devserver"]["disponible"] is True, "dev server real ON en este entorno (HTTP 200)"
        assert disp["proxy"]["disponible"] is True and "405" in disp["proxy"]["detalle"]
        # con bloque completado: conteos reales + disponibilidad de nuevo MEDIDA
        (ws / "_processed_blocks.json").write_text(json.dumps({"blocks": [{"status": "completed"}]}), encoding="utf-8")
        cuerpo2 = server._read_status()
        assert cuerpo2["completed"] == 1 and cuerpo2["total"] == 1
        assert "disponibilidad" in cuerpo2 and cuerpo2["disponibilidad"]["worker"]["disponible"] is True, "cada lectura mide de nuevo (worker real ON)"
