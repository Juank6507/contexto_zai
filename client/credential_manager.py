# contexto_zai/client/credential_manager.py -- Gestiona el JWT del Director: persiste, valida, pide si falta (v3.8, endurecimiento dual de sedes).
"""Gestor de credenciales JWT del Director (v3.7, ciclo R1-R5 C-01).

v3.7 -- la credencial VIAJA CON EL PROYECTO: lectura en CASCADA
proyecto (PROJECT_CREDENTIALS_FILE, <proyecto>/.czai/credentials.json) ->
home (~/.czai/credentials.json). save_jwt escribe AMBAS sedes con permisos
0600. needs_jwt(relaxed=True POR DEFECTO) NO hace llamada HTTP (existencia
+ formato de 3 segmentos) y NO exige coincidencia con el chat activo;
strict=True conserva la conducta v3.6 (validación HTTP por chequeo contra
/api/v1/auths/). estado() devuelve {ausente|guardada|invalida};
delete_jwt borra TODAS las sedes; get_email y get_jwt leen en cascada.

v3.8 -- el endurecimiento de las sedes es DUAL (fix ciclo v8.1): chmod 0600
(stat) en POSIX; en Windows, icacls con /inheritance:r + /grant:r solo para
el usuario actual, que es el equivalente REAL de 0600 — el stat de Windows
no puede reflejar 0600 (st_mode siempre 0666/0444). La cascada v3.7
(proyecto -> home) y la conducta relaxed/strict quedan intactas.

v3.6 -- persiste el JWT, valida contra /api/v1/auths/ antes de usarlo.
Si el JWT no existe o es inválido, el agente lo detecta y
solicita al Director que ejecute el script .bat.

Atómico standalone: importa config y httpx.
"""

from __future__ import annotations

# Auto-configuracion de sys.path para ejecucion directa (Windows/Linux)
import os as _os, sys as _sys
_here = _os.path.dirname(_os.path.abspath(__file__))
_candidate = _here
_package_root = None
for _ in range(10):
    if not _os.path.isfile(_os.path.join(_candidate, '__init__.py')):
        break
    _parent = _os.path.dirname(_candidate)
    if not _os.path.isfile(_os.path.join(_parent, '__init__.py')):
        _package_root = _candidate
        break
    _candidate = _parent
if _package_root:
    _workspace = _os.path.dirname(_package_root)
    if _workspace not in _sys.path:
        _sys.path.insert(0, _workspace)
else:
    _parent = _os.path.dirname(_here)
    if _parent not in _sys.path:
        _sys.path.insert(0, _parent)

import json
import logging
from pathlib import Path
from typing import Optional

import httpx

from contexto_zai.client.zai_config import API_CONFIG
from contexto_zai.config import CREDENTIALS_FILE, PROJECT_CREDENTIALS_FILE

logger = logging.getLogger(__name__)


def _endurecer_sede(sede: Path) -> None:
    """v3.8: permisos equivalentes a 0600 en la sede, según el entorno.

    POSIX: chmod 0600 (stat real). Windows: icacls elimina la herencia
    (/inheritance:r) y concede acceso solo al usuario actual (/grant:r
    <usuario>:(F)) — el equivalente real de 0600, porque el stat de Windows
    no puede reflejar 0600. Es best-effort: si icacls o USERNAME no están
    disponibles se registra y NO rompe save_jwt (la credencial ya quedó
    escrita; el test v80 verifica el endurecimiento en cada entorno).
    """
    if _os.name == "nt":
        import subprocess

        usuario = _os.environ.get("USERNAME") or _os.environ.get("USER") or ""
        if not usuario:
            logger.warning("icacls omitido: sin USERNAME en el entorno (%s)", sede)
            return
        try:
            proc = subprocess.run(
                ["icacls", str(sede), "/inheritance:r", "/grant:r", usuario + ":(F)"],
                capture_output=True, text=True, check=False, timeout=15,
            )
            if proc.returncode != 0:
                logger.warning(
                    "icacls no pudo endurecer %s: %s", sede,
                    (proc.stderr or proc.stdout or "").strip()[:200],
                )
        except Exception as e:  # noqa: BLE001 -- endurecer es best-effort, jamás rompe save_jwt
            logger.warning("icacls fallo en %s: %s", sede, e)
        return
    try:
        sede.chmod(0o600)
    except OSError:
        # plataformas sin chmod efectivo: no rompe la escritura de la credencial
        pass


class CredentialManager:
    """Gestiona el JWT del Director (v3.7: cascada proyecto -> home).

    Args:
        credentials_path: Ruta EXPLÍCITA de credenciales (compat v3.6/tests:
            usa UNA sola sede). Por defecto, cascada v3.7:
            PROJECT_CREDENTIALS_FILE (proyecto) -> CREDENTIALS_FILE (home).

    Usage:
        >>> cm = CredentialManager()
        >>> jwt = cm.get_jwt()  # lee en cascada proyecto -> home
        >>> if not jwt or not cm.needs_jwt(strict=True):
        ...     # pedir al Director que ejecute .bat
        ...     pass
    """

    def __init__(self, credentials_path: Optional[Path | str] = None) -> None:
        if credentials_path is not None:
            # Compat v3.6/tests: sede única explícita.
            self._path = Path(credentials_path)
            self._sedes = [self._path]
        else:
            # v3.7: cascada proyecto -> home (la sede del proyecto es la primaria).
            self._path = PROJECT_CREDENTIALS_FILE
            self._sedes = [PROJECT_CREDENTIALS_FILE, CREDENTIALS_FILE]
        self._fuente = None  # fuente de la última lectura: "proyecto"|"home"|None
        logger.debug("CredentialManager inicializado: sedes=%s", self._sedes)

    # -- API pública ------------------------------------------------

    def _leer_sede(self, sede: Path) -> Optional[dict]:
        """Lee UNA sede y devuelve el dict {token, email} o None."""
        if not sede.exists():
            return None
        try:
            return json.loads(sede.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("Error leyendo credenciales de %s: %s", sede, e)
            return None

    def _datos(self) -> Optional[dict]:
        """v3.7: lectura en CASCADA proyecto -> home; fija self._fuente."""
        for sede, nombre in ((self._sedes[0], "proyecto"), (self._sedes[-1], "home")):
            datos = self._leer_sede(sede)
            if datos is not None and datos.get("token"):
                self._fuente = nombre
                return datos
        self._fuente = None
        return None

    def fuente(self) -> Optional[str]:
        """v3.7: fuente de la credencial leída: 'proyecto'|'home'|None (cascada)."""
        if self._fuente is None and self._datos() is None:
            return None
        return self._fuente

    def get_jwt(self) -> Optional[str]:
        """Lee el JWT persistido (v3.7: en cascada proyecto -> home).

        Returns:
            JWT string, o None si no existe.
        """
        datos = self._datos()
        return datos.get("token") if datos else None

    def save_jwt(self, jwt: str, email: str = "") -> None:
        """v3.8: persiste el JWT en TODAS las sedes con permisos equivalentes a 0600.

        La credencial del proyecto VIAJA CON EL PROYECTO: se escribe la sede
        del proyecto (<proyecto>/.czai/credentials.json) y la de home
        (~/.czai/credentials.json) para que cualquier chat del proyecto y el
        agente mismo la encuentren.

        Args:
            jwt: JWT del Director.
            email: Email del Director (opcional, para verificación).
        """
        data = {"token": jwt, "email": email}
        escritas = []
        for sede in self._sedes:
            try:
                sede.parent.mkdir(parents=True, exist_ok=True)
                sede.write_text(json.dumps(data, indent=2), encoding="utf-8")
                # Endurecimiento dual v3.8: 0600 (POSIX) / icacls solo-usuario (Windows)
                _endurecer_sede(sede)
                escritas.append(str(sede))
            except OSError as e:
                logger.warning("No se pudo escribir la sede %s: %s", sede, e)
        logger.info("JWT persistido en %s (email=%s)", escritas or self._sedes, email or "?")

    def is_valid(self, jwt: str) -> bool:
        """Verifica el JWT contra /api/v1/auths/.

        Args:
            jwt: JWT a verificar.

        Returns:
            True si el JWT es válido (role=user), False si es inválido o de invitado.
        """
        if not jwt:
            return False
        try:
            response = httpx.get(
                f"{API_CONFIG.base_url}/api/v1/auths/",
                cookies={API_CONFIG.cookie_name: jwt},
                timeout=10.0,
            )
            if response.status_code != 200:
                return False
            data = response.json()
            role = data.get("role", "guest")
            return role == "user"
        except httpx.HTTPError as e:
            logger.warning("Error validando JWT: %s", e)
            return False

    @staticmethod
    def _formato_jwt_ok(jwt: str) -> bool:
        """v3.7: formato mínimo de JWT: 3 segmentos no vacíos separados por '.'.

        Validación RELAJADA (sin HTTP, sin exigir coincidencia con el chat
        activo): la credencial del proyecto sirve desde cualquier chat del
        proyecto (C-01).
        """
        if not jwt or not isinstance(jwt, str):
            return False
        segmentos = jwt.split(".")
        return len(segmentos) == 3 and all(seg.strip() for seg in segmentos)

    def needs_jwt(self, relaxed: bool = True) -> bool:
        """v3.7: verifica si el agente necesita JWT.

        Args:
            relaxed: True (DEFAULT v3.7) -- SIN llamada HTTP: existencia en la
                cascada + formato de 3 segmentos; NO exige coincidencia con el
                chat activo (la credencial del proyecto sirve desde cualquier
                chat). False -- conducta v3.6 (strict): validación HTTP por
                chequeo contra /api/v1/auths/.

        Returns:
            True si no hay JWT o el existente no sirve para el modo elegido.
        """
        jwt = self.get_jwt()
        if not jwt:
            return True
        if relaxed:
            return not self._formato_jwt_ok(jwt)
        return not self.is_valid(jwt)

    def estado(self) -> str:
        """v3.7: estado de la credencial en la cascada (sin HTTP).

        Returns:
            'ausente' si no hay credencial en ninguna sede; 'guardada' si hay
            JWT con formato de 3 segmentos; 'invalida' si hay JWT con formato
            incorrecto.
        """
        jwt = self.get_jwt()
        if not jwt:
            return "ausente"
        return "guardada" if self._formato_jwt_ok(jwt) else "invalida"

    def delete_jwt(self) -> None:
        """v3.7: elimina el JWT de TODAS las sedes (para logout o reset)."""
        for sede in self._sedes:
            if sede.exists():
                try:
                    sede.unlink()
                    logger.info("JWT eliminado de %s", sede)
                except OSError as e:
                    logger.warning("No se pudo borrar la sede %s: %s", sede, e)

    def get_email(self) -> Optional[str]:
        """Lee el email persistido junto al JWT (v3.7: en cascada).

        Returns:
            Email del Director, o None si no existe.
        """
        datos = self._datos()
        return datos.get("email") if datos else None

    def __repr__(self) -> str:
        return f"CredentialManager(sedes={[str(s) for s in self._sedes]!r})"


if __name__ == "__main__":
    # Compatibilidad Windows: reconfigurar stdout/stderr a UTF-8
    import io as _io, sys as _sys
    try:
        if hasattr(_sys.stdout, 'buffer') and 'utf' not in (getattr(_sys.stdout, 'encoding', '') or '').lower():
            _sys.stdout = _io.TextIOWrapper(_sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)
        if hasattr(_sys.stderr, 'buffer') and 'utf' not in (getattr(_sys.stderr, 'encoding', '') or '').lower():
            _sys.stderr = _io.TextIOWrapper(_sys.stderr.buffer, encoding='utf-8', errors='replace', line_buffering=True)
    except (AttributeError, _io.UnsupportedOperation):
        pass

    print("=== Validacion de credential_manager.py ===\n")

    import tempfile

    # Test 1: get_jwt sin archivo → None
    with tempfile.TemporaryDirectory() as tmpdir:
        cm = CredentialManager(credentials_path=Path(tmpdir) / "creds.json")
        assert cm.get_jwt() is None
        print("[OK] Sin archivo: get_jwt() devuelve None")

        # Test 2: save_jwt + get_jwt
        cm.save_jwt("eyJhbG.test.jwt", "director@example.com")
        jwt = cm.get_jwt()
        assert jwt == "eyJhbG.test.jwt"
        print(f"[OK] save_jwt + get_jwt: {jwt[:20]}...")

        # Test 3: get_email
        email = cm.get_email()
        assert email == "director@example.com"
        print(f"[OK] get_email: {email}")

        # Test 4: needs_jwt sin JWT → True
        cm2 = CredentialManager(credentials_path=Path(tmpdir) / "no_existe.json")
        assert cm2.needs_jwt() is True  # no hay JWT → necesita
        print("[OK] needs_jwt sin archivo: True")

        # Test 5: needs_jwt con JWT falso → True (is_valid falla)
        # No podemos probar is_valid real sin conexión a Z.ai
        # Pero podemos probar que no crashea
        assert cm.get_jwt() == "eyJhbG.test.jwt"
        print("[OK] JWT persistido correctamente")

        # Test 6: delete_jwt (v3.7: borra TODAS las sedes)
        cm.delete_jwt()
        assert cm.get_jwt() is None
        assert cm.fuente() is None
        print("[OK] delete_jwt: JWT eliminado")

        # Test 7: is_valid con JWT vacío → False
        assert cm.is_valid("") is False
        print("[OK] is_valid(''): False")

        # Test 8: is_valid con None → False
        assert cm.is_valid(None) is False
        print("[OK] is_valid(None): False")

    # Test 9: repr
    cm3 = CredentialManager(credentials_path="/tmp/test_creds.json")
    r = repr(cm3)
    assert "CredentialManager" in r
    print(f"[OK] repr: {r}")

    # -- Tests v3.7: cascada proyecto -> home ---------------------------------
    print("\n-- Tests v3.7 (cascada) --")
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        sede_proy = Path(tmpdir) / "proyecto" / ".czai" / "credentials.json"
        sede_home = Path(tmpdir) / "home" / ".czai" / "credentials.json"
        cm_cascada = CredentialManager()
        cm_cascada._sedes = [sede_proy, sede_home]

        # T10: cascada vacia -> ausente
        assert cm_cascada.get_jwt() is None
        assert cm_cascada.estado() == "ausente"
        assert cm_cascada.fuente() is None
        print("[OK] T10 cascada vacia: estado=ausente, fuente=None")

        # T11: save_jwt escribe AMBAS sedes con el endurecimiento del entorno (v3.8)
        cm_cascada.save_jwt("eyJhbGciOi.eyJzdWIi.ckeSig", "director@czai")
        assert sede_proy.exists() and sede_home.exists()
        if _os.name == "nt":
            import subprocess as _sp
            for _sede in (sede_proy, sede_home):
                _sal = _sp.run(["icacls", str(_sede)], capture_output=True, text=True).stdout
                assert "(I)" not in _sal, "la herencia debe quedar eliminada: %s" % _sal
                assert (_os.environ.get("USERNAME", "") or "") in _sal, "solo el usuario actual debe tener acceso: %s" % _sal
        else:
            import stat as _stat
            assert _stat.S_IMODE(sede_proy.stat().st_mode) == 0o600
            assert _stat.S_IMODE(sede_home.stat().st_mode) == 0o600
        print("[OK] T11 save_jwt doble sede endurecida (%s)" % ("icacls" if _os.name == "nt" else "0600"))

        # T12: lectura en cascada con fuente=proyecto (la primaria gana)
        assert cm_cascada.get_jwt() == "eyJhbGciOi.eyJzdWIi.ckeSig"
        assert cm_cascada.fuente() == "proyecto"
        assert cm_cascada.get_email() == "director@czai"
        print("[OK] T12 cascada: fuente=proyecto")

        # T13: si la sede del proyecto no tiene token, cae a home
        sede_proy.unlink()
        assert cm_cascada.get_jwt() == "eyJhbGciOi.eyJzdWIi.ckeSig"
        assert cm_cascada.fuente() == "home"
        print("[OK] T13 cascada: sin proyecto -> fuente=home")

        # T14: needs_jwt relajado SIN HTTP (formato de 3 segmentos)
        assert cm_cascada.needs_jwt() is False
        assert cm_cascada.needs_jwt(relaxed=True) is False
        assert cm_cascada.estado() == "guardada"
        print("[OK] T14 needs_jwt(relaxed) sin HTTP: False / estado=guardada")

        # T15: formato invalido -> needs_jwt True y estado=invalida
        cm_cascada.save_jwt("no-es-un-jwt", "director@czai")
        assert cm_cascada.needs_jwt() is True
        assert cm_cascada.estado() == "invalida"
        print("[OK] T15 formato invalido: needs_jwt=True / estado=invalida")

        # T16: delete_jwt borra TODAS las sedes
        cm_cascada.delete_jwt()
        assert not sede_proy.exists() and not sede_home.exists()
        print("[OK] T16 delete_jwt borra todas las sedes")

    print("\n[PASS] credential_manager.py: todos los tests pasaron")
