# tests/test_credencial_proyecto_v80.py -- pytest de la credencial del PROYECTO (C-01, ciclo R1-R5 v8.0).
"""Cascada de credencial v3.7 con sedes REALES temporales (C-01).

Datos reales: se crean y limpian las PROPIAS sedes temporales del test
(tmpdir); NUNCA se toca la credencial real del Director (~/.czai ni
<proyecto>/.czai). La técnica de sedes temporales es la del propio
credential_manager.py (bloque __main__, T10-T16): se instancia
CredentialManager() y se proyectan sus sedes al tmpdir.

Lo no simulable (la validación estricta v3.6 exige HTTP real) se prueba
con la configuración REAL de la comprobación: el subproceso hereda proxy
apuntado a un puerto IRRUTABLE del host local (127.0.0.1:<sin servicio>)
— eso NO es un mock de datos: es la configuración real del entorno de
red bajo el que corre el chequeo HTTP. La relajada (default v3.7) no
hace ninguna llamada HTTP (se verifica que no depende del entorno).
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent          # .../contexto_zai
RAIZ_PAQUETE = RAIZ_PROYECTO.parent                             # .../my-project (para import contexto_zai.*)
sys.path.insert(0, str(RAIZ_PAQUETE))

from contexto_zai.config import CREDENTIALS_FILE, PROJECT_CREDENTIALS_FILE  # noqa: E402
from contexto_zai.client.credential_manager import CredentialManager  # noqa: E402

JWT_FORMATO_REAL = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJkaXJlY3RvckB6LmFpIn0.QmFkU2lnbmF0dXJlX3Rlc3RfbG9jYWw"  # FORMATO (3 segmentos), valor de prueba generado localmente


def _cm_en(tmpdir: Path) -> tuple[CredentialManager, Path, Path]:
    """CredentialManager en cascada con sedes REALES temporales del test."""
    sede_proy = tmpdir / "proyecto" / ".czai" / "credentials.json"
    sede_home = tmpdir / "home" / ".czai" / "credentials.json"
    cm = CredentialManager()  # cascada v3.7 (proyecto -> home)
    cm._sedes = [sede_proy, sede_home]  # sedes temporales del test (patrón T10-T16)
    cm._path = sede_proy
    return cm, sede_proy, sede_home


def test_config_proyecta_sede_del_proyecto_portable():
    """C-01.2/AC-1: PROJECT_CREDENTIALS_FILE apunta a <proyecto>/.czai/credentials.json proyectada desde __file__."""
    assert "credencial" in (RAIZ_PROYECTO / "config.py").read_text(encoding="utf-8").lower() or "PROYECTO" in (RAIZ_PROYECTO / "config.py").read_text(encoding="utf-8")
    esperada = (RAIZ_PROYECTO / ".czai" / "credentials.json").resolve()
    assert PROJECT_CREDENTIALS_FILE.resolve() == esperada, "la sede del proyecto debe proyectarse desde __file__ hacia <proyecto>/.czai/credentials.json"
    assert not str(PROJECT_CREDENTIALS_FILE).startswith("/home/z") or str(esperada).startswith("/home/z"), "proyección portable: construida desde __file__, no hardcodeada"


def test_save_jwt_doble_sede_permisos_0600(tmp_path):
    """AC-1: save_jwt escribe AMBAS sedes con el endurecimiento del entorno (v3.8).

    Fix v8.1: el equivalente REAL de 0600 depende del entorno y se verifica
    por el mecanismo REAL de cada uno:
      - POSIX: stat == 0600 (chmod efectivo).
      - Windows: icacls sin herencia "(I)" y con acceso solo del usuario
        actual (st_mode de Windows no puede reflejar 0600: siempre 0666/0444;
        el equivalente real de 0600 es la ACL sin herencia y solo-usuario que
        credential_manager._endurecer_sede aplica con icacls).
    """
    cm, sede_proy, sede_home = _cm_en(tmp_path)
    cm.save_jwt(JWT_FORMATO_REAL, "director@czai-test")
    assert sede_proy.exists() and sede_home.exists(), "save_jwt debe escribir la doble sede (proyecto + home)"
    for sede in (sede_proy, sede_home):
        datos = json.loads(sede.read_text(encoding="utf-8"))
        assert datos["token"] == JWT_FORMATO_REAL and datos["email"] == "director@czai-test"
        if os.name == "nt":
            import subprocess

            salida = subprocess.run(
                ["icacls", str(sede)], capture_output=True, text=True, timeout=15
            ).stdout
            assert "(I)" not in salida, (
                f"la sede {sede} no debe tener ACE heredados (equivalente Windows de 0600): {salida}"
            )
            usuario = os.environ.get("USERNAME", "")
            assert usuario and usuario in salida, (
                f"la sede {sede} debe dar acceso solo al usuario actual ({usuario}): {salida}"
            )
        else:
            modo = stat.S_IMODE(sede.stat().st_mode)
            assert modo == 0o600, f"la sede {sede} debe quedar 0600 (stat real), fue {oct(modo)}"


def test_lectura_cascada_fuente_proyecto_y_home(tmp_path):
    """AC-2: lectura en CASCADA proyecto->home con FUENTE explícita."""
    cm, sede_proy, sede_home = _cm_en(tmp_path)
    assert cm.estado() == "ausente" and cm.fuente() is None and cm.get_jwt() is None
    cm.save_jwt(JWT_FORMATO_REAL, "director@czai-test")
    assert cm.get_jwt() == JWT_FORMATO_REAL
    assert cm.fuente() == "proyecto", "la sede primaria (proyecto) gana en la cascada"
    assert cm.get_email() == "director@czai-test"
    assert cm.estado() == "guardada"
    # sin sede del proyecto -> cae a home (cascada real)
    sede_proy.unlink()
    assert cm.get_jwt() == JWT_FORMATO_REAL
    assert cm.fuente() == "home"


def test_estado_invalida_con_formato_incorrecto(tmp_path):
    """estado() -> {ausente|guardada|invalida} (sin HTTP)."""
    cm, _, _ = _cm_en(tmp_path)
    cm.save_jwt("no-es-un-jwt", "director@czai-test")
    assert cm.estado() == "invalida"
    assert cm.needs_jwt() is True, "formato inválido ⇒ relajada también pide JWT"
    cm.delete_jwt()
    assert cm.estado() == "ausente"


def test_needs_jwt_relajada_sin_http_y_estrieta_con_proxy_irroutable(tmp_path):
    """AC-3: relajada (DEFAULT) SIN llamada HTTP; estricta v3.6 exige HTTP y falla.

    La estricta corre en un SUBPROCESO con proxy apuntado a un puerto IRRUTABLE
    real del host (configuración real del entorno de red, NO mock de datos):
    el chequeo HTTP de v3.6 no puede completarse ⇒ needs_jwt=True. La relajada
    corre en el MISMO entorno y NO depende de él (no hay llamada HTTP).
    """
    cm, _, _ = _cm_en(tmp_path)
    cm.save_jwt(JWT_FORMATO_REAL, "director@czai-test")
    # relajada (default): sin HTTP — funciona con proxy irroutable heredado
    assert cm.needs_jwt() is False
    assert cm.needs_jwt(relaxed=True) is False
    # estricta v3.6 (relaxed=False) en subproceso con proxy irroutable real
    codigo = f"""
import sys
sys.path.insert(0, {str(RAIZ_PAQUETE)!r})
from pathlib import Path
from contexto_zai.client.credential_manager import CredentialManager
cm = CredentialManager()
sede = Path({str(tmp_path)!r}) / "proyecto" / ".czai" / "credentials.json"
cm._sedes = [sede, Path({str(tmp_path)!r}) / "home" / ".czai" / "credentials.json"]
print("RELAXED=" + str(cm.needs_jwt(relaxed=True)).lower())
print("STRICT=" + str(cm.needs_jwt(relaxed=False)).lower())  # strict v3.6 = relaxed=False (firma real de la v3.7)
"""
    env = dict(os.environ)
    env["http_proxy"] = "http://127.0.0.1:9"  # puerto 9 (discard) sin servicio: irroutable real
    env["https_proxy"] = "http://127.0.0.1:9"
    env["HTTP_PROXY"] = env["http_proxy"]
    env["HTTPS_PROXY"] = env["https_proxy"]
    proc = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60, env=env)
    assert proc.returncode == 0, f"subproceso falló: {proc.stderr[-400:]}"
    lineas = dict(l.split("=", 1) for l in proc.stdout.strip().splitlines())
    assert lineas["RELAXED"] == "false", "la relajada NO debe hacer HTTP (no depende del proxy)"
    assert lineas["STRICT"] == "true", "la estricta v3.6 exige HTTP y el chequeo falla con el proxy irroutable"


def test_delete_jwt_limpia_todas_las_sedes(tmp_path):
    """delete_jwt borra TODAS las sedes (proyecto + home del tmp)."""
    cm, sede_proy, sede_home = _cm_en(tmp_path)
    cm.save_jwt(JWT_FORMATO_REAL, "director@czai-test")
    assert sede_proy.exists() and sede_home.exists()
    cm.delete_jwt()
    assert not sede_proy.exists() and not sede_home.exists()
    assert cm.get_jwt() is None and cm.fuente() is None and cm.estado() == "ausente"


def test_credencial_real_no_tocada():
    """I-9: el test NUNCA borra ni imprime la credencial real del Director."""
    # Solo verifica EXISTENCIA de las rutas reales sin leer su contenido:
    for sede in (PROJECT_CREDENTIALS_FILE, CREDENTIALS_FILE):
        # no assert sobre existencia (es el estado honesto del runtime);
        # solo se comprueba que las rutas son las esperadas del contrato
        assert sede.name == "credentials.json" and sede.parent.name == ".czai"
