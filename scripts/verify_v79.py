#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_v79.py -- Gauntlet mecanico de terminacion del ciclo v7.9 (CZAI, GH-17).

Subagente Critico independiente (tarea GH-17). Verifica CONTRA la ficha
congelada CON ENMIENDA R1 (SHA256 fdef4b95bb8fe8bd24a50fc70ec1ad63a1763ba7f9b
049b10b96fee7d71d07b4), el baremo BC-01..BC-13 (informe de conciliacion §10)
y la spec v7.9 (§5/§8/§13). Umbral cero: un solo FAIL bloquea.

Bloque A -- criterios de la ficha (C-01..C-13): presencia | ausencia |
    test_existente | inventario (catalogo cerrado).
Bloque B -- tests mecanicos (funciones test_bc*): simulados sin red externa,
    sin LLM real, sin pipeline completo ni daemon real.
Bloque C -- reglas permanentes: py_compile del grafo + factor 6 (zonas
    protegidas 57-89 y 751-889 de pipeline_w3.py + simbolos protegidos).

Salida: informe PASS/FAIL por criterio con evidencia + ``TOTAL: X/Y PASS``;
exit 0 solo si TODO pasa; exit 1 con la lista de fallas; exit 2 ante error
tecnico (p. ej. hash de ficha distinto al esperado -- fail-closed).

Ejecucion: ``python3 -I contexto_zai/scripts/verify_v79.py`` (solo stdlib;
rutas derivadas del propio archivo, sin depender del cwd; UTF-8 sin BOM, LF).
"""
from __future__ import annotations

import copy
import difflib
import hashlib
import importlib.util
import json
import logging
import os
import py_compile
import re
import socket
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Guardia de salida Windows (r5, sesion 38): invocado desde cmd.exe/PowerShell 5.1
# con salida redirigida, stdout usa la codepage ANSI (CP1252) y cualquier caracter
# no-ASCII en la evidencia mata el gauntlet con UnicodeEncodeError (fallo r4-C4-s45:
# U+2286 'subconjunto' en test_bc03_unica_puerta, invisible en Linux UTF-8).
# Reconfiguramos a ASCII con escapes \uXXXX: la evidencia sobrevive a cualquier
# codepage (CP1252/CP850/CP437) sin perder informacion.
for _flujo in (sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="ascii", errors="backslashreplace")
    except (AttributeError, ValueError):
        pass

# r6 (sesion 39): determinismo de red del gauntlet. TODO su trafico es local
# (stubs 127.0.0.1 y puertos cerrados); en Windows el opener global de urllib
# se construye UNA vez por proceso con el proxy del REGISTRO del sistema
# (getproxies_registry) y se CACHEA: si un proxy de sistema estaba activo en
# ese instante (fallo r5-C4-s45: r4 PASS 19:36 vs r5 FAIL 20:22 con el mismo
# codigo), TODAS las conexiones loopback posteriores salian por el proxy ->
# WinError 10061 -> N0 degeneraba contra un stub VIVO. Instalamos opener sin
# proxy para todo el proceso: el gauntlet jamas habla con la red externa.
urllib.request.install_opener(
    urllib.request.build_opener(urllib.request.ProxyHandler({}))
)

# ============================================================
# Constantes de configuracion (NH21)
# ============================================================
SCRIPT_DIR = Path(__file__).resolve().parent      # contexto_zai/scripts
CZAI_ROOT = SCRIPT_DIR.parent                     # raiz del proyecto contexto_zai (parent de parent)
PROJECT_ROOT = CZAI_ROOT.parent                   # raiz del arbol visible (my-project)

# v7.9 empaquetado (NH29): la ficha viaja DENTRO del paquete
# (Documentos/registro_conciliacion_czai_v7.9.yaml, copia congelada con enmienda R1)
# para que el verificador sea autocontenido desde el zip extraido; si existe el
# original del meta-proyecto (estrategia/, sandbox) se prefiere ese (misma firma).
_FICHA_PACK = CZAI_ROOT / "Documentos/registro_conciliacion_czai_v7.9.yaml"
_FICHA_META = PROJECT_ROOT / "estrategia/guardrails/registros/registro_conciliacion_czai_v7.9.yaml"
FICHA_PATH = _FICHA_META if _FICHA_META.exists() else _FICHA_PACK
HASH_FICHA_ESPERADO = "fdef4b95bb8fe8bd24a50fc70ec1ad63a1763ba7f9b049b10b96fee7d71d07b4"
GOLDEN_DIR = CZAI_ROOT / "scripts" / "_golden_master_v79"
W3_ACTUAL = CZAI_ROOT / "pipeline_w3.py"
W3_GOLDEN = GOLDEN_DIR / "pipeline_w3.py"
CASCADA_ACTUAL = CZAI_ROOT / "pipeline_cascada.py"
CASCADA_GOLDEN = GOLDEN_DIR / "pipeline_cascada.py"
DAEMON_PY = CZAI_ROOT / "mini-services/pipeline-daemon/index.py"
WORKER_INDEX_TS = CZAI_ROOT / "mini-services/worker-cascade/index.ts"
WORKER_CLI_TS = CZAI_ROOT / "mini-services/worker-cascade/cli.ts"
CONFIG_PY = CZAI_ROOT / "config.py"
PENDING_PY = CZAI_ROOT / "pending_tasks.py"
WORKLOG = CZAI_ROOT / "worklog.md"
SPEC_V79 = CZAI_ROOT / "Documentos/spec_implementacion_v7.9.md"
PLAN_V79 = CZAI_ROOT / "Documentos/plan_implementacion_v7.9.md"

ARCHIVOS_PY_COMPILE = (
    CZAI_ROOT / "pipeline_cascada.py",
    CZAI_ROOT / "pipeline_w3.py",
    CZAI_ROOT / "pipeline_auditoria.py",
    CZAI_ROOT / "pipeline_archivos.py",
    CZAI_ROOT / "pipeline.py",
    CZAI_ROOT / "config.py",
    CZAI_ROOT / "pending_tasks.py",
    DAEMON_PY,
)

ZONAS_PROTEGIDAS_W3 = ((57, 89), (751, 889))   # PROMPT_FUSIONADO_W1W2W3 / CicloW3._ciclo_w3 (spec §8)

# Estado N0 determinista para TODO el gauntlet: MB apuntado a un puerto
# cerrado de localhost (BC-01.3); cadena canonica por defecto (BC-01.1).
def _puerto_cerrado() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    puerto = s.getsockname()[1]
    s.close()
    return puerto


_PUERTO_MB_CERRADO = _puerto_cerrado()
os.environ["CZAI_PLUGIN_MB_URL"] = f"http://127.0.0.1:{_PUERTO_MB_CERRADO}"
os.environ["CZAI_PLUGIN_LEVELS"] = "N0,N1,N2,N3"
os.environ["CZAI_PLUGIN_MB_TIMEOUT_HEALTH_S"] = "3"
os.environ["CZAI_PLUGIN_MB_TIMEOUT_MAXIMO_S"] = "20"

_T0 = time.time()


# ============================================================
# Registro de resultados e informe
# ============================================================
_RESULTADOS: list = []


def _reg(id_: str, ok: bool, evidencia: str) -> bool:
    _RESULTADOS.append({"id": id_, "ok": bool(ok), "evidencia": str(evidencia)})
    marca = "PASS" if ok else "FAIL"
    print(f"[{marca}] {id_} :: {evidencia}")
    return bool(ok)


# ============================================================
# Utilidades
# ============================================================
def _leer(p: Path) -> str:
    return Path(p).read_text(encoding="utf-8", errors="replace")


def _tmpws() -> str:
    return tempfile.mkdtemp(prefix="czai_v79_")


def _extraer_funcion(txt: str, nombre: str) -> "str | None":
    """Extrae ``def <nombre>`` (a cualquier nivel) hasta el siguiente
    ``def``/``class`` con indentacion <= (o EOF)."""
    m = re.search(rf"^(\s*)def {re.escape(nombre)}\b.*$", txt, re.M)
    if not m:
        return None
    indent = len(m.group(1))
    inicio = m.start()
    resto = txt[m.end():]
    for m2 in re.finditer(r"^(\s*)(?:def |class )\w", resto, re.M):
        if len(m2.group(1)) <= indent:
            return txt[inicio:m.end() + m2.start()]
    return txt[inicio:]


def _extraer_const_triple(txt: str, nombre: str) -> "str | None":
    m = re.search(rf"^{re.escape(nombre)} = \"\"\"", txt, re.M)
    if not m:
        return None
    fin = txt.find('"""', m.end())
    if fin == -1:
        return None
    return txt[m.start():fin + 3]


def _capturar_logs(nombre_logger: str):
    """Contexto: captura los mensajes del logger dado en una lista."""
    import contextlib

    @contextlib.contextmanager
    def _ctx():
        registros: list = []

        class _Cap(logging.Handler):
            def emit(self, record) -> None:
                try:
                    registros.append(record.getMessage())
                except Exception:
                    pass

        lg = logging.getLogger(nombre_logger)
        h = _Cap()
        nivel_previo = lg.level
        lg.setLevel(logging.INFO)  # garantiza captura aunque root este a WARNING
        lg.addHandler(h)
        try:
            yield registros
        finally:
            lg.removeHandler(h)
            lg.setLevel(nivel_previo)

    return _ctx


_DAEMON_MOD = None


def _cargar_daemon():
    """Importa el index.py del daemon por ruta (sin lanzar el servidor)."""
    global _DAEMON_MOD
    if _DAEMON_MOD is None:
        spec = importlib.util.spec_from_file_location(
            "czai_daemon_index_gauntlet_v79", str(DAEMON_PY)
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)  # NOTA: efecto: truncado de serve.log (runtime)
        _DAEMON_MOD = mod
    return _DAEMON_MOD


_SENTENCIA = (
    "El intercambio {i:02d} del bloque registra decisiones de refactorizacion, "
    "acuerdos de verificacion y seguimiento mecanico de los criterios del ciclo, "
    "con persistencia de resultados en el workspace del proyecto. "
)
TEXTO_RESUMEN_OK = "".join(_SENTENCIA.format(i=i) for i in range(1, 5))  # 600-900 chars


# ============================================================
# BLOQUE A -- criterios de la ficha congelada (catalogo cerrado)
# ============================================================
def _parsear_ficha(texto: str) -> list:
    """Parser minimo (solo stdlib) del formato YAML regular de la ficha."""
    items: list = []
    actual = None
    crit = None
    en_items = False
    for raw in texto.splitlines():
        line = raw.rstrip()
        if re.match(r"^items:\s*$", line):
            en_items = True
            continue
        if not en_items:
            continue
        m = re.match(r"^  - id: (.+?)\s*$", line)
        if m:
            actual = {"id": m.group(1).strip(), "criterios": []}
            items.append(actual)
            crit = None
            continue
        m = re.match(r"^      - tipo: (.+?)\s*$", line)
        if m and actual is not None:
            crit = {"tipo": m.group(1).strip()}
            actual["criterios"].append(crit)
            continue
        m = re.match(r"^        (objetivo|patron|esperado): (.+?)\s*$", line)
        if m and crit is not None:
            clave, valor = m.group(1), m.group(2).strip().strip('"').strip("'")
            crit[clave] = int(valor) if clave == "esperado" else valor
    return items


def _evaluar_criterio(crit: dict, fuente_verificador: str) -> tuple:
    tipo = crit.get("tipo", "")
    objetivo = crit.get("objetivo", "")
    patron = crit.get("patron", "")
    esperado = crit.get("esperado")
    # v7.9 empaquetado (NH29): objetivos "contexto_zai/..." relativos a my-project;
    # desde el zip extraido el prefijo no existe -> resolver contra CZAI_ROOT.
    ruta = PROJECT_ROOT / objetivo
    if not ruta.exists() and objetivo.startswith("contexto_zai/"):
        ruta = CZAI_ROOT / objetivo[len("contexto_zai/"):]

    if tipo == "inventario":
        destino = (ruta / patron) if ruta.is_dir() else ruta
        ok = destino.exists()
        return ok, f"inventario: {'EXISTS' if ok else 'AUSENTE'}: {destino}"

    if tipo == "test_existente":
        n = len(re.findall(rf"^def {re.escape(patron)}\(", fuente_verificador, re.M))
        ok = n >= int(esperado or 1)
        return ok, (
            f"test_existente: {n} definicion(es) de {patron}() en este verificador "
            f"(esperado >= {esperado})"
        )

    texto = _leer(ruta)
    n = texto.count(patron)
    if tipo == "presencia":
        ok = n >= int(esperado or 1)
        return ok, f"presencia '{patron}' en {objetivo}: {n} hits (esperado >= {esperado})"
    if tipo == "ausencia":
        ok = n == int(esperado or 0)
        return ok, f"ausencia '{patron}' en {objetivo}: {n} hits (esperado == {esperado})"
    return False, f"tipo de criterio desconocido: {tipo}"


def bloque_a(fuente_verificador: str) -> None:
    print("\n--- BLOQUE A: criterios de la ficha (C-01..C-13) ---")
    items = _parsear_ficha(_leer(FICHA_PATH))
    if not items:
        _reg("FICHA-PARSE", False, "el parser no extrajo items de la ficha")
        return
    _reg("FICHA-PARSE", True, f"{len(items)} items C-01..C-13 parseados de la ficha")
    for item in items:
        for i, crit in enumerate(item["criterios"], start=1):
            cid = f"{item['id']}.k{i}"
            try:
                ok, ev = _evaluar_criterio(crit, fuente_verificador)
            except Exception as e:  # error tecnico de evaluacion -> FAIL
                ok, ev = False, f"error evaluando criterio: {type(e).__name__}: {e}"
            _reg(cid, ok, ev)


# ============================================================
# BLOQUE B -- tests mecanicos (sin red externa, sin LLM real)
# ============================================================
def test_bc01_degeneracion_secuencial() -> tuple:
    """BC-01.3: MB en puerto cerrado + N1 ausente + N2 fail determinista ->
    orden EXACTO N0->N1->N2->N3 en LOG-1, sin saltos ni reintentos; retorno
    honesto (False, '')."""
    _cap = _capturar_logs("contexto_zai.pipeline_cascada")
    from contexto_zai.pipeline_cascada import CascadaAccesoLLM

    orig_n1 = CascadaAccesoLLM._nivel1_worker_generate
    orig_n2 = CascadaAccesoLLM._nivel2_llm_generate
    try:
        # worker ausente (determinista) y N2 fail determinista (mandato GH-17).
        CascadaAccesoLLM._nivel1_worker_generate = (
            lambda self, prompt, contexto, tipo_validador: (False, "")
        )
        CascadaAccesoLLM._nivel2_llm_generate = (
            lambda self, prompt, contexto, tipo_validador: (False, "")
        )
        with _cap() as logs:
            ws = _tmpws()
            casc = CascadaAccesoLLM(workspace_dir=ws)
            resultado = casc.procesar_tarea_generacion(
                prompt="p",
                contexto={"workspace_dir": ws},
                tipo_validador="bc01",
            )
    finally:
        CascadaAccesoLLM._nivel1_worker_generate = orig_n1
        CascadaAccesoLLM._nivel2_llm_generate = orig_n2

    seq = re.findall(r"v7\.9 LOG-1: (N\d) invocado", "\n".join(logs))
    degeneros = re.findall(r"v7\.9 LOG-1: (N\d) degener", "\n".join(logs))
    ok = (
        seq == ["N0", "N1", "N2", "N3"]
        and degeneros == ["N0", "N1", "N2", "N3"]
        and resultado == (False, "")
    )
    ev = (
        f"orden LOG-1={seq} (sin saltos), degeneraciones={degeneros} "
        f"(sin reintentos: cada nivel exactamente 1 vez), retorno={resultado!r}; "
        f"MB=http://127.0.0.1:{_PUERTO_MB_CERRADO} (puerto cerrado)"
    )
    return ok, ev


def test_bc01_n0_stub_resuelve_en_n0() -> tuple:
    """BC-01.4: stub OpenAI local (health 200 + completions 200) -> resuelve
    en N0 con resuelta_por='N0_mb' y N1/N2 NO se invocan (contadores 0)."""
    contenido_stub = "TEXTO_STUB_N0_RESUELVE_EN_EL_PRIMER_NIVEL"
    llamadas = {"N1": 0, "N2": 0}
    hits = {"health": 0, "completions": 0}
    # r7 (sesion 40): medicion honesta del lado del STUB.
    drenado = {"bytes": 0, "post": 0}

    class _StubMB(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def _drenar_peticion(self) -> None:
            # r7 (sesion 40) -- ANTI-RST, causa raiz del fallo r6-C4-s45.
            # Si el handler responde y cierra el socket SIN leer el cuerpo de
            # la peticion recibida, el SO envia RST (no FIN) y el RST DESCARTA
            # en el cliente los bytes de respuesta ya recibidos y aun no
            # leidos. N0 hace POST con cuerpo JSON; el stub r4-r6 no lo leia:
            # cerrar con ese cuerpo sin consumir disparaba la carrera
            # cliente-read vs RST -> en Linux el read ganaba (PASS) y en
            # Windows el RST ganaba (FAIL: retorno=False, 0 chars,
            # resuelta_por=None, con trafico real x1/x1 medido en el stub).
            # Drenar el cuerpo ANTES de responder garantiza cierre limpio
            # (FIN) y entrega determinista de la respuesta en ambas
            # plataformas. (GET sin cuerpo: drenaje defensivo sin coste.)
            try:
                _pendiente = int(self.headers.get("Content-Length") or 0)
            except Exception:
                _pendiente = 0
            if _pendiente > 0:
                try:
                    self.rfile.read(_pendiente)
                    drenado["bytes"] += _pendiente
                except Exception:
                    pass

        def _json(self, obj: dict, status: int = 200) -> None:
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self._drenar_peticion()
            if self.path.startswith("/health"):
                hits["health"] += 1
                self._json({"status": "ok", "models": ["glm-4-flash"]})
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self) -> None:
            self._drenar_peticion()  # CRITICO: antes de responder (anti-RST)
            if self.path.startswith("/v1/chat/completions"):
                hits["completions"] += 1
                drenado["post"] += 1
                self._json({
                    "request_id": "stub-bc01",
                    "usage": {"total_tokens": 42},
                    "choices": [{"message": {"content": contenido_stub}}],
                })
            else:
                self.send_response(404)
                self.end_headers()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _StubMB)
    puerto = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()

    # r6: sonda de disponibilidad del fixture (evita carreras de arranque del
    # hilo servidor en maquinas frias). La sonda NO cuenta como trafico del
    # sujeto: se resetean los contadores tras verificar que el stub responde.
    _plazo = time.time() + 5.0
    while time.time() < _plazo:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{puerto}/health", timeout=1.0
            ) as _r:
                _r.read()  # r7: leer el cuerpo antes de cerrar (FIN limpio)
                if getattr(_r, "status", 200) == 200:
                    break
        except Exception:
            time.sleep(0.1)
    hits["health"] = 0

    _cap = _capturar_logs("contexto_zai.pipeline_cascada")
    from contexto_zai import config as cfg
    from contexto_zai.pipeline_cascada import CascadaAccesoLLM

    plugin_original = copy.deepcopy(cfg.CZAI_PLUGINS["model_broker"])
    orig_n1 = CascadaAccesoLLM._nivel1_worker_generate
    orig_n2 = CascadaAccesoLLM._nivel2_llm_generate
    try:
        plugin = cfg.CZAI_PLUGINS["model_broker"]
        plugin["enabled"] = True
        plugin["base_url"] = f"http://127.0.0.1:{puerto}"
        plugin["api_key"] = ""
        plugin.setdefault("modelos", {})["heavy"] = "glm-4-flash"
        plugin.setdefault("timeouts", {}).update({"health_s": 3.0, "call_s": 20.0})

        def _n1(self, prompt, contexto, tipo_validador):
            llamadas["N1"] += 1
            return False, ""

        def _n2(self, prompt, contexto, tipo_validador):
            llamadas["N2"] += 1
            return False, ""

        CascadaAccesoLLM._nivel1_worker_generate = _n1
        CascadaAccesoLLM._nivel2_llm_generate = _n2

        with _cap() as logs_n0:
            ws = _tmpws()
            casc = CascadaAccesoLLM(workspace_dir=ws)
            resultado = casc.procesar_tarea_generacion(
                prompt="p",
                contexto={"workspace_dir": ws},
                tipo_validador="bc01",
            )
            resuelta_por = casc.resuelta_por
    finally:
        CascadaAccesoLLM._nivel1_worker_generate = orig_n1
        CascadaAccesoLLM._nivel2_llm_generate = orig_n2
        cfg.CZAI_PLUGINS["model_broker"] = plugin_original
        srv.shutdown()
        srv.server_close()

    ok = (
        resultado == (True, contenido_stub)
        and resuelta_por == "N0_mb"
        and llamadas == {"N1": 0, "N2": 0}
    )
    # r7 (sesion 40): evidencia AUTO-DIAGNOSTICA -- los ultimos logs de N0
    # (sanitizados ASCII para sobrevivir a cualquier codepage) revelan la
    # razon EXACTA de degeneracion si algo volviera a fallar.
    _logs_n0 = " | ".join(
        s.encode("ascii", "backslashreplace").decode("ascii")
        for s in logs_n0
    )[-600:]
    ev = (
        f"stub OpenAI en 127.0.0.1:{puerto} -> trafico REAL medido en el stub: "
        f"GET /health x{hits['health']} (200), POST /v1/chat/completions "
        f"x{hits['completions']} (200); retorno={resultado[0]} "
        f"({len(resultado[1])} chars), resuelta_por={resuelta_por!r}, "
        f"contadores N1/N2={llamadas} (exigido: 0 invocaciones); "
        f"r7 anti-RST: cuerpo de peticion drenado antes de responder "
        f"({drenado['bytes']} bytes, POST drenados={drenado['post']}); "
        f"logs-N0=[{_logs_n0}]"
    )
    return ok, ev


def test_bc02_agnosticismo() -> tuple:
    """BC-02: 0 hits 'z-ai-config' en pipeline_cascada.py; >=1 'CZAI_PLUGIN'
    en config.py; cadena construida desde configuracion."""
    cascada = _leer(CASCADA_ACTUAL)
    cfg_txt = _leer(CONFIG_PY)
    n_zai_config = cascada.count("z-ai-config")
    n_plugin = cfg_txt.count("CZAI_PLUGIN")
    n_levels_cascada = cascada.count("CZAI_PLUGIN_LEVELS")
    ok = n_zai_config == 0 and n_plugin >= 1 and n_levels_cascada >= 1
    ev = (
        f"z-ai-config en pipeline_cascada.py={n_zai_config} (0 exigido); "
        f"CZAI_PLUGIN en config.py={n_plugin} (>=1); cadena desde config: "
        f"CZAI_PLUGIN_LEVELS en pipeline_cascada.py={n_levels_cascada} (>=1)"
    )
    return ok, ev


def test_bc03_unica_puerta() -> tuple:
    """BC-03.1 regla mecanica precisa (documentada):
    (1) 'requests.post(' == 0 en pipeline_w3.py y daemon index.py;
    (2) construcciones 'PlatformLLM(' == 0 en ambos (tipado no construye);
    (3) daemon: 0 'ZaiLLM(' y 0 'llm.call(';
    (4) pipeline_w3: el conjunto de funciones con 'llm.call(' o 'ZaiLLM(' es
        SUBCONJETO del golden master v7.8 (0 NUEVOS sitios de llamada directa
        LLM en v7.9; los legacy estan protegidos por factor 6 §8);
    (5) '_critico_central_llm' NO llama directo (0 'llm.call('/'ZaiLLM(') y
        SI pasa por 'procesar_tarea_generacion' (unica puerta);
    (6) PERMITIDO y documentado: '_invoke_module_endpoint' (HTTP al PROPIO
        daemon localhost:8088 para invocar endpoints) y el daemon usando la
        cascada ('procesar_tarea_generacion')."""
    w3 = _leer(W3_ACTUAL)
    w3g = _leer(W3_GOLDEN)
    daemon = _leer(DAEMON_PY)

    r1 = w3.count("requests.post(") + daemon.count("requests.post(")
    r2 = w3.count("PlatformLLM(") + daemon.count("PlatformLLM(")
    r3 = daemon.count("ZaiLLM(") + daemon.count("llm.call(")

    def _funcs_con_llm_directo(txt: str) -> set:
        funcs = set()
        for nombre in set(re.findall(r"^\s*def (\w+)", txt, re.M)):
            cuerpo = _extraer_funcion(txt, nombre) or ""
            if "llm.call(" in cuerpo or "ZaiLLM(" in cuerpo:
                funcs.add(nombre)
        return funcs

    actuales = _funcs_con_llm_directo(w3)
    golden = _funcs_con_llm_directo(w3g)
    r4_nuevos = actuales - golden
    r4_total = w3.count("llm.call(")

    cuerpo_critico = _extraer_funcion(w3, "_critico_central_llm") or ""
    r5 = (
        "procesar_tarea_generacion" in cuerpo_critico
        and "llm.call(" not in cuerpo_critico
        and "ZaiLLM(" not in cuerpo_critico
    )

    cuerpo_invoke = _extraer_funcion(w3, "_invoke_module_endpoint") or ""
    r6 = (
        bool(cuerpo_invoke) and "localhost:8088" in cuerpo_invoke
        and daemon.count("procesar_tarea_generacion") >= 1
        and daemon.count("CascadaAccesoLLM") >= 1
    )

    ok = (
        r1 == 0 and r2 == 0 and r3 == 0 and not r4_nuevos
        and actuales == golden and r5 and r6
    )
    ev = (
        f"requests.post={r1}, PlatformLLM(={r2}, daemon ZaiLLM/llm.call={r3}; "
        f"funcs con LLM directo w3={sorted(actuales)} subconjunto-de golden={sorted(golden)} "
        f"(nuevos={sorted(r4_nuevos) or 0}, total llm.call {r4_total}==golden "
        f"{w3g.count('llm.call(')}); _critico_central_llm via "
        f"procesar_tarea_generacion={r5}; permitido: _invoke_module_endpoint "
        f"-> localhost:8088 + daemon usa CascadaAccesoLLM={r6}"
    )
    return ok, ev


def test_bc04_worker_mecanico() -> tuple:
    """BC-04: 0 prompts de tarea y 0 canal propio en index.ts/cli.ts;
    '/generate' presente y health server 8090 intacto."""
    idx = _leer(WORKER_INDEX_TS)
    cli = _leer(WORKER_CLI_TS)
    patrones_cero = (
        "PROMPT_RESUMEN", "PROMPT_EXTRACT_ALL", "SYSTEM_PROMPT_HEAVY",
        "SYSTEM_PROMPT_LIGHT", "_pending_blocks", "_responses",
    )
    cero = {p: idx.count(p) + cli.count(p) for p in patrones_cero}
    n_generate = idx.count("/generate")
    n_8090 = idx.count("8090")
    ok = all(v == 0 for v in cero.values()) and n_generate >= 1 and n_8090 >= 1
    ev = (
        f"hits prohibidos index.ts+cli.ts={cero} (todos 0); '/generate' en "
        f"index.ts={n_generate} (>=1); health server 8090={n_8090} (>=1)"
    )
    return ok, ev


def test_bc05_endpoints_bloques() -> tuple:
    """BC-05: endpoints /generar-resumen-bloque y /generar-extract-bloque del
    daemon con prueba funcional sin LLM (cascada monkeypatch con texto fijo,
    workspace temporal) y verificacion de ESCRITURA FISICA (RESUMEN: en el
    bloque + _responses/)."""
    mod = _cargar_daemon()
    from contexto_zai.pipeline_cascada import CascadaAccesoLLM

    orig_ptg = CascadaAccesoLLM.procesar_tarea_generacion
    contador = {"n": 0}

    def _fake_ptg(self, prompt, contexto, tipo_validador):
        contador["n"] += 1
        if tipo_validador == "resumen_bloque":
            return True, TEXTO_RESUMEN_OK
        return True, (
            '{"nombre": "Modulo Verificacion", '
            '"decisiones": ["Congelar ficha", "Ejecutar gauntlet"], '
            '"temas": ["conciliacion", "cascada"]}'
        )

    try:
        CascadaAccesoLLM.procesar_tarea_generacion = _fake_ptg
        ws = Path(_tmpws())
        (ws / "bloque_00.md").write_text(
            "Contenido original del bloque 00 para el gauntlet v7.9.\n",
            encoding="utf-8", newline="\n",
        )
        srv = mod.PipelineDaemonServer(port=0, workspace_dir=str(ws))
        resp_r = srv._generar_bloque_generico(
            {"workspace_dir": str(ws), "bloque_id": "bloque_00",
             "entrada": "x" * 50},
            "/generar-resumen-bloque",
        )
        resp_e = srv._generar_bloque_generico(
            {"workspace_dir": str(ws), "bloque_id": "bloque_00",
             "entrada": "y" * 50},
            "/generar-extract-bloque",
        )
    finally:
        CascadaAccesoLLM.procesar_tarea_generacion = orig_ptg

    p_res_txt = ws / "_responses" / "bloque_00_resumen.txt"
    p_bloque = ws / "bloque_00.md"
    aux = [
        ws / "_responses" / "bloque_00_nombre.txt",
        ws / "_responses" / "bloque_00_decisiones.txt",
        ws / "_responses" / "bloque_00_temas.txt",
    ]
    ok = (
        resp_r.get("success") is True
        and resp_r.get("prefiltro_ok") is True
        and resp_r.get("resuelta_por") == ""
        and p_res_txt.exists()
        and str(p_bloque.read_text(encoding="utf-8")).startswith("RESUMEN:")
        and resp_e.get("success") is True
        and resp_e.get("prefiltro_ok") is True
        and all(a.exists() for a in aux)
        and contador["n"] == 2
    )
    ev = (
        f"daemon contiene endpoints (presencia ficha); handler real sin LLM: "
        f"resumen success={resp_r.get('success')} prefiltro={resp_r.get('prefiltro_ok')} "
        f"artefactos={resp_r.get('artefactos')} RESUMEN: en bloque_00.md="
        f"{str(p_bloque.read_text(encoding='utf-8'))[:8]!r}; extract success="
        f"{resp_e.get('success')} artefactos={resp_e.get('artefactos')}; "
        f"cascada invocada {contador['n']} veces (unica puerta); "
        f"workspace temporal={ws.name}"
    )
    return ok, ev


def test_bc06_n2_sin_cambios() -> tuple:
    """BC-06.1: '_nivel2_proxy_zai' y '_procesar_bloque_nivel2' identicos al
    golden master v7.8 (diferencias SOLO docstring/firma toleradas y
    declaradas); flag _ultimo_error_proxy_429 y ThreadPoolExecutor intactos."""
    cur = _leer(CASCADA_ACTUAL)
    gold = _leer(CASCADA_GOLDEN)
    evidencia = []
    ok_global = True
    for nombre in ("_nivel2_proxy_zai", "_procesar_bloque_nivel2"):
        a = _extraer_funcion(cur, nombre) or ""
        b = _extraer_funcion(gold, nombre) or ""
        if a == b:
            evidencia.append(f"{nombre}: IDENTICA al golden ({len(a)} chars)")
            continue
        # tolerancia declarada: diferencias SOLO dentro del docstring
        def _sin_docstring(f: str) -> str:
            return re.sub(r'"""[\s\S]*?"""', '""', f, count=1)
        if _sin_docstring(a) == _sin_docstring(b):
            evidencia.append(
                f"{nombre}: diff SOLO en docstring (tolerado y declarado)"
            )
        else:
            ok_global = False
            diffs = [
                ln for ln in difflib.unified_diff(
                    b.splitlines(), a.splitlines(), lineterm="", n=0
                )
            ][:10]
            evidencia.append(f"{nombre}: DIFF FUNCIONAL: {diffs}")
    cuerpo_n2 = _extraer_funcion(cur, "_nivel2_proxy_zai") or ""
    flag_ok = "_ultimo_error_proxy_429" in cuerpo_n2
    tpe_ok = "ThreadPoolExecutor" in cuerpo_n2
    ok = ok_global and flag_ok and tpe_ok
    ev = (
        "; ".join(evidencia)
        + f"; _ultimo_error_proxy_429 en N2={flag_ok}; ThreadPoolExecutor={tpe_ok}"
    )
    return ok, ev


def test_bc07_completitud_endpoint() -> tuple:
    """BC-07.2: pT incompleta -> cumplimentar_pending_task (catalogo/baremo del
    endpoint) -> pT completa persistida y leida del disco."""
    mod = _cargar_daemon()
    from contexto_zai.pending_tasks import (
        CAMPOS_OBLIGATORIOS, ORDEN_BLOQUES, PendingTasksStore,
    )

    ws = _tmpws()
    pt_incompleta = {
        "task_id": "bc07_pt",
        "tipo": "resumen_bloque",
        "datos_entrada": {"bloque_id": "bloque_00"},
    }
    completa = mod.cumplimentar_pending_task(pt_incompleta, "/generar-resumen-bloque")
    faltantes = [c for c in CAMPOS_OBLIGATORIOS if c not in completa]
    store = PendingTasksStore(ws)
    store.alta(completa)
    disco = json.loads((Path(ws) / "_pending_tasks.json").read_text(encoding="utf-8"))
    en_disco = next(t for t in disco["tasks"] if t["task_id"] == "bc07_pt")
    ok = (
        not faltantes
        and en_disco.get("endpoint") == "/generar-resumen-bloque"
        and int(en_disco.get("orden", 0)) == int(ORDEN_BLOQUES)
        and en_disco.get("status") == "pendiente"
        and en_disco.get("baremo_aplicado") == dict(
            mod.ENDPOINTS_BLOQUES["/generar-resumen-bloque"]["baremo"]
        )
        and disco.get("total") == 1
    )
    ev = (
        f"pT incompleta ({len(pt_incompleta)} campos) -> endpoint la cumplimenta: "
        f"faltantes tras cumplimentar={faltantes or 0}; disco: endpoint="
        f"{en_disco.get('endpoint')!r}, orden={en_disco.get('orden')}, "
        f"status={en_disco.get('status')!r}, baremo_aplicado="
        f"{en_disco.get('baremo_aplicado')}; saco total={disco.get('total')}"
    )
    return ok, ev


def test_bc08_critico_central() -> tuple:
    """BC-08: crítico central unico via cascada. RECHAZADO -> rechazo
    persistido en el mismo ciclo (porque_rechazada + iteracion +
    feedback_historial, evidencia en disco); APROBADO -> resuelta con
    resuelta_por del nivel; el prompt del crítico incluye baremo_aplicado."""
    import contexto_zai.pipeline_w3 as w3
    from contexto_zai.pipeline_cascada import CascadaAccesoLLM
    from contexto_zai.pending_tasks import PendingTasksStore, construir_pt_v2

    orig_ptg = CascadaAccesoLLM.procesar_tarea_generacion
    orig_invoke = w3._invoke_module_endpoint
    estado = {"veredicto": None, "snapshots": []}
    prompts: list = []

    def _fake_ptg(self, prompt, contexto, tipo_validador):
        prompts.append(prompt)
        return True, estado["veredicto"]

    def _fake_invoke(endpoint, payload, base_url="", timeout=0.0):
        ws_dir = payload.get("workspace_dir")
        estado["snapshots"].append(
            json.loads(json.dumps(PendingTasksStore(ws_dir).leer().get("tasks", []),
                                  default=str))
        )
        return {
            "success": True,
            "contenido": TEXTO_RESUMEN_OK,
            "resuelta_por": "N1_worker",
            "endpoint": endpoint,
        }

    try:
        CascadaAccesoLLM.procesar_tarea_generacion = _fake_ptg
        w3._invoke_module_endpoint = _fake_invoke

        # (a) veredicto RECHAZADO: el rechazo queda persistido en el mismo ciclo
        ws1 = _tmpws()
        store1 = PendingTasksStore(ws1)
        baremo1 = {"min_len": 777, "oraciones_exactas": 4,
                   "prohibidos": ["PLACEHOLDER_VETADO"]}
        store1.alta(construir_pt_v2(
            task_id="bc08_rej", tipo="resumen_bloque",
            endpoint="/generar-resumen-bloque", orden=10, prompt="p",
            datos_entrada={"bloque_id": "bloque_00"},
            baremo_aplicado=baremo1, creada_por="gauntlet", max_iter=3,
        ))
        estado["veredicto"] = json.dumps({
            "veredicto": "RECHAZADO",
            "motivo": "falta el ajuste exigido por el baremo 777",
        })
        w3.resolver_pending_tasks_via_endpoints_modulo([], ws1)
        disco1 = PendingTasksStore(ws1).leer().get("tasks", [])
        rej = next(t for t in disco1 if t["task_id"] == "bc08_rej")
        snapshot2 = estado["snapshots"][1] if len(estado["snapshots"]) > 1 else []
        rej_en_ciclo = next(
            (t for t in snapshot2 if t.get("task_id") == "bc08_rej"), {}
        )
        rechazo_mismo_ciclo = (
            rej_en_ciclo.get("status") == "en_progreso"
            and rej_en_ciclo.get("porque_rechazada")
            == "falta el ajuste exigido por el baremo 777"
            and len(rej_en_ciclo.get("feedback_historial") or []) >= 1
            and int(rej_en_ciclo.get("iteracion") or 0) == 1
        )
        agotada_fallida = (
            rej.get("status") == "fallida"
            and len(rej.get("feedback_historial") or []) == 3
            and int(rej.get("iteracion") or 0) == 3
            and bool(rej.get("porque_rechazada"))
        )

        # (b) el prompt del crítico incluye el baremo_aplicado de la pT
        baremo_en_prompt = any(
            "777" in p and "PLACEHOLDER_VETADO" in p for p in prompts
        )

        # (c) _critico_central_llm directo con RECHAZADO
        estado["veredicto"] = json.dumps(
            {"veredicto": "RECHAZADO", "motivo": "motivo directo del critico"}
        )
        casc = CascadaAccesoLLM(workspace_dir=ws1)
        okc, motivo = w3._critico_central_llm(
            TEXTO_RESUMEN_OK, baremo1, ws1, cascada=casc, contexto={},
        )
        critico_rechaza = (okc is False and motivo == "motivo directo del critico")

        # (d) veredicto APROBADO -> resuelta con resuelta_por del nivel
        prompts.clear()
        estado["snapshots"] = []
        ws2 = _tmpws()
        store2 = PendingTasksStore(ws2)
        store2.alta(construir_pt_v2(
            task_id="bc08_apr", tipo="resumen_bloque",
            endpoint="/generar-resumen-bloque", orden=10, prompt="p",
            datos_entrada={"bloque_id": "bloque_00"},
            baremo_aplicado={"min_len": 888}, creada_por="gauntlet", max_iter=5,
        ))
        estado["veredicto"] = json.dumps({"veredicto": "APROBADO", "motivo": ""})
        w3.resolver_pending_tasks_via_endpoints_modulo([], ws2)
        disco2 = PendingTasksStore(ws2).leer().get("tasks", [])
        apr = next(t for t in disco2 if t["task_id"] == "bc08_apr")
        aprobado_resuelta = (
            apr.get("status") == "resuelta"
            and apr.get("resuelta_por") == "N1_worker"
            and bool(apr.get("resuelta_en"))
        )
    finally:
        CascadaAccesoLLM.procesar_tarea_generacion = orig_ptg
        w3._invoke_module_endpoint = orig_invoke

    ok = (rechazo_mismo_ciclo and agotada_fallida and baremo_en_prompt
          and critico_rechaza and aprobado_resuelta)
    ev = (
        f"RECHAZADO: rechazo persistido en el mismo ciclo (snapshot disco en la "
        f"re-invocacion: status={rej_en_ciclo.get('status')!r}, "
        f"porque_rechazada={rej_en_ciclo.get('porque_rechazada')!r}, "
        f"feedback_historial={len(rej_en_ciclo.get('feedback_historial') or [])}); "
        f"agotada->fallida (status={rej.get('status')!r}, historial="
        f"{len(rej.get('feedback_historial') or [])}, iteracion={rej.get('iteracion')}); "
        f"baremo_aplicado en prompt del critico={baremo_en_prompt} (min_len 777 + "
        f"prohibido vetado presentes); _critico_central_llm RECHAZADO->(False, "
        f"'{motivo}'); APROBADO->status={apr.get('status')!r}, resuelta_por="
        f"{apr.get('resuelta_por')!r}, resuelta_en={bool(apr.get('resuelta_en'))}"
    )
    return ok, ev


def test_bc09_n3_terminal() -> tuple:
    """BC-09: CZAI_PLUGIN_LEVELS='N0,N3' con MB cerrado -> (False, '') honesto;
    pT persistida con instruccion N3-terminal + baremo viajero; el orquestador
    NO re-cicla (0 invocaciones al endpoint); resolucion del agente ->
    resuelta/N3_agente y no re-entra. Juzgado CONTRA spec §3.7."""
    from contexto_zai import config as cfg
    from contexto_zai.pipeline_cascada import CascadaAccesoLLM
    from contexto_zai.pending_tasks import PendingTasksStore
    import contexto_zai.pipeline_w3 as w3

    _cap = _capturar_logs("contexto_zai.pipeline_cascada")
    niveles_original = cfg.CZAI_PLUGIN_LEVELS
    orig_invoke = w3._invoke_module_endpoint
    llamadas = {"n": 0}

    def _fake_invoke(endpoint, payload, base_url="", timeout=0.0):
        llamadas["n"] += 1
        return {"success": False, "error": "no debe invocarse (n3-terminal)"}

    try:
        cfg.CZAI_PLUGIN_LEVELS = ("N0", "N3")
        w3._invoke_module_endpoint = _fake_invoke
        ws = _tmpws()
        with _cap() as logs:
            casc = CascadaAccesoLLM(workspace_dir=ws)
            resultado = casc.procesar_tarea_generacion(
                prompt="prompt para el agente CZAI",
                contexto={"workspace_dir": ws, "baremo_aplicado": {"min_len": 999}},
                tipo_validador="bc09",
            )
        seq = re.findall(r"v7\.9 LOG-1: (N\d) invocado", "\n".join(logs))

        disco = PendingTasksStore(ws).leer().get("tasks", [])
        t = disco[0] if disco else {}
        tid = t.get("task_id", "")
        pt_ok = (
            t.get("contexto", {}).get("terminacion") == "n3_terminal"
            and t.get("baremo_aplicado") == {"min_len": 999}
            and "N3_agente" in (t.get("contexto", {}).get("instruccion_resolucion") or "")
            and t.get("status") == "pendiente"
            and t.get("resuelta_por") is None
        )

        # BC-09.1: la pT N3-terminal NO re-entra al bucle endpoint->Critico
        w3.resolver_pending_tasks_via_endpoints_modulo([], ws)
        sin_reciclo = llamadas["n"] == 0

        # resolucion del agente (simulada, mecanica): transicion terminal
        store = PendingTasksStore(ws)
        store.transicionar(tid, "resuelta", campos={"resuelta_por": "N3_agente"})
        t2 = next(
            x for x in store.leer().get("tasks", []) if x.get("task_id") == tid
        )
        agente_ok = (
            t2.get("status") == "resuelta"
            and t2.get("resuelta_por") == "N3_agente"
            and bool(t2.get("resuelta_en"))
        )
        no_reentra = store.orden_resolucion() == []
    finally:
        cfg.CZAI_PLUGIN_LEVELS = niveles_original
        w3._invoke_module_endpoint = orig_invoke

    ok = (
        resultado == (False, "") and pt_ok and seq == ["N0", "N3"]
        and sin_reciclo and agente_ok and no_reentra
    )
    ev = (
        f"LEVELS=('N0','N3') MB cerrado -> retorno={resultado!r} (honesto); "
        f"orden LOG-1={seq}; pT en disco: terminacion="
        f"{t.get('contexto', {}).get('terminacion')!r}, baremo="
        f"{t.get('baremo_aplicado')}, instruccion_N3_agente="
        f"{('N3_agente' in (t.get('contexto', {}).get('instruccion_resolucion') or ''))}, "
        f"status={t.get('status')!r}; orquestador sin re-ciclo (invocaciones "
        f"endpoint={llamadas['n']}); agente->resuelta_por={t2.get('resuelta_por')!r}, "
        f"resuelta_en={bool(t2.get('resuelta_en'))}, orden_resolucion() tras "
        f"resolver={no_reentra}"
    )
    return ok, ev


def test_bc10_orden_rechazadas() -> tuple:
    """BC-10: orden_resolucion = rechazadas primero -> ascendente por orden
    canonico -> FIFO por creada_en; agotada->fallida NO re-entra."""
    from contexto_zai.pending_tasks import (
        PendingTasksStore, construir_pt_v2,
    )

    ws = _tmpws()
    store = PendingTasksStore(ws)

    def _alta(tid: str, orden: int, creada_en: str, **extra) -> None:
        pt = construir_pt_v2(
            task_id=tid, tipo="resumen_bloque",
            endpoint="/generar-resumen-bloque", orden=orden, prompt="p",
            creada_por="gauntlet",
        )
        pt["creada_en"] = creada_en
        pt.update(extra)
        store.alta(pt)

    _alta("t_rej", 0, "2026-01-01T00:00:01+00:00")
    _alta("t_pend", 1, "2026-01-01T00:00:02+00:00")
    _alta("t_nueva", 2, "2026-01-01T00:00:03+00:00")
    _alta("t_fifo_a", 10, "2026-01-01T00:00:04+00:00")
    _alta("t_fifo_b", 10, "2026-01-01T00:00:05+00:00")
    _alta("t_agot", 3, "2026-01-01T00:00:06+00:00", iteracion=5, max_iter=5)

    store.transicionar(
        "t_rej", "rechazada",
        campos={"porque_rechazada": "m1", "iteracion": 1,
                "feedback_historial": [{"iteracion": 1, "motivo": "m1"}]},
    )
    store.transicionar("t_agot", "fallida", campos={"iteracion": 5})

    orden = [t["task_id"] for t in store.orden_resolucion()]
    esperado = ["t_rej", "t_pend", "t_nueva", "t_fifo_a", "t_fifo_b"]
    ok = orden == esperado and "t_agot" not in orden
    ev = (
        f"orden_resolucion()={orden}; esperado (rechazada->pendiente->nueva, "
        f"FIFO {esperado[3]}<{esperado[4]} por creada_en)={esperado}; "
        f"t_agot (iteracion==max_iter, fallida) excluido={'t_agot' not in orden}"
    )
    return ok, ev


def test_bc11_persistencia_atomica() -> tuple:
    """BC-11.3: alta -> JSON valido; corte simulado (os.replace lanza tras
    escribir el tmp) -> fichero original INTACTO con su version previa."""
    import contexto_zai.pending_tasks as ptmod
    from contexto_zai.pending_tasks import PendingTasksStore, construir_pt_v2

    ws = _tmpws()
    store = PendingTasksStore(ws)
    pt1 = construir_pt_v2(
        task_id="bc11_a", tipo="resumen_bloque",
        endpoint="/generar-resumen-bloque", orden=10, prompt="p",
        creada_por="gauntlet",
    )
    store.alta(pt1)
    path = store.path
    antes = path.read_bytes()
    json.loads(antes.decode("utf-8"))  # JSON valido tras el alta

    orig_replace = os.replace

    def _replace_corte(src, dst):
        raise OSError("verificador v7.9: corte simulado tras escribir el tmp")

    cortado = False
    try:
        os.replace = _replace_corte  # patch DENTRO de pending_tasks (os global)
        pt2 = construir_pt_v2(
            task_id="bc11_b", tipo="resumen_bloque",
            endpoint="/generar-resumen-bloque", orden=11, prompt="p",
            creada_por="gauntlet",
        )
        try:
            store.alta(pt2)
        except OSError:
            cortado = True
        finally:
            os.replace = orig_replace
    except Exception:
        os.replace = orig_replace
        raise

    despues = path.read_bytes()
    tmp_restantes = list(Path(ws).glob("*.tmp*"))
    intacto = (
        cortado and antes == despues and not tmp_restantes
        and all(t["task_id"] != "bc11_b" for t in json.loads(
            despues.decode("utf-8"))["tasks"]
        )
    )
    ok = intacto
    # v7.9-r4 fix (sesion 37): el campo de reemplazo multi-linea era sintaxis
    # solo-3.12 (PEP 701) y producia SyntaxError en Python < 3.12 del Director
    # (sentencia 45, C4). Expresion precomputada + texto ASCII: compatible >= 3.8.
    pt2_ausente = all(
        t['task_id'] != 'bc11_b' for t in json.loads(
            despues.decode('utf-8'))['tasks'])
    ev = (
        f"alta pt1 -> JSON valido ({len(antes)} bytes); os.replace lanzando -> "
        f"excepcion capturada={cortado}; fichero original INTACTO (bytes "
        f"identicos={antes == despues}, pt2 ausente={pt2_ausente}, tmps residuales="
        f"{len(tmp_restantes)})"
    )
    return ok, ev


def test_bc11_wrapper_sin_escritura_directa() -> tuple:
    """C-11 (enmienda R1.b): el cuerpo de '_persistir_pending_task_en_disco'
    delega en el modulo unico: 0 'json.dump'/'open(' escritura/'write_text'."""
    txt = _leer(CASCADA_ACTUAL)
    cuerpo = _extraer_funcion(txt, "_persistir_pending_task_en_disco") or ""
    n_json_dump = cuerpo.count("json.dump")
    n_open = len(re.findall(r"\bopen\(", cuerpo))
    n_write_text = cuerpo.count("write_text")
    n_delega = cuerpo.count("alta_compat")
    ok = n_json_dump == 0 and n_open == 0 and n_write_text == 0 and n_delega >= 1
    ev = (
        f"cuerpo del wrapper ({len(cuerpo)} chars): json.dump={n_json_dump}, "
        f"open(={n_open}, write_text={n_write_text} (todos 0 exigidos); "
        f"delegacion alta_compat={n_delega} (>=1)"
    )
    return ok, ev


def test_bc12_h3_contrato_honesto() -> tuple:
    """BC-12/H3: con TODOS los niveles fallando (LEVELS='N0', MB cerrado) el
    retorno es EXACTO (False, ''); 0 patrones 'return (task'/'return task,';
    todo 'return' de procesar_tarea_generacion es tupla booleana."""
    from contexto_zai import config as cfg
    from contexto_zai.pipeline_cascada import CascadaAccesoLLM

    niveles_original = cfg.CZAI_PLUGIN_LEVELS
    try:
        cfg.CZAI_PLUGIN_LEVELS = ("N0",)
        ws = _tmpws()
        casc = CascadaAccesoLLM(workspace_dir=ws)
        resultado = casc.procesar_tarea_generacion(
            prompt="p", contexto={"workspace_dir": ws}, tipo_validador="bc12",
        )
    finally:
        cfg.CZAI_PLUGIN_LEVELS = niveles_original

    txt = _leer(CASCADA_ACTUAL)
    n_pat1 = txt.count("return (task")
    n_pat2 = len(re.findall(r"\breturn\s+task\s*,", txt))
    cuerpo = _extraer_funcion(txt, "procesar_tarea_generacion") or ""
    retornos = re.findall(r"^\s*return\s+(.+)$", cuerpo, re.M)
    todos_tupla = all(r.startswith(("True,", "False,", "(True,", "(False,"))
                      for r in retornos)
    ok = (
        resultado == (False, "")
        and isinstance(resultado[0], bool)
        and resultado[1] == ""
        and n_pat1 == 0 and n_pat2 == 0 and todos_tupla and len(retornos) >= 2
    )
    ev = (
        f"LEVELS=('N0',) MB cerrado -> retorno={resultado!r} (slot booleano "
        f"honesto: {isinstance(resultado[0], bool)}); patrones 'return (task'="
        f"{n_pat1}, 'return task,'={n_pat2} (0 exigidos); {len(retornos)} "
        f"sentencias return en procesar_tarea_generacion, todas tupla booleana "
        f"(True,/False,)={todos_tupla}"
    )
    return ok, ev


def test_bc13_ubicaciones() -> tuple:
    """BC-13: regla de ubicacion asentada en worklog (my-project/Download);
    inventario de spec y plan v7.9."""
    worklog = _leer(WORKLOG)
    n_dl = worklog.count("my-project/Download")
    spec_ok = SPEC_V79.exists()
    plan_ok = PLAN_V79.exists()
    ok = n_dl >= 1 and spec_ok and plan_ok
    ev = (
        f"worklog.md contiene 'my-project/Download'={n_dl} (>=1); "
        f"inventario spec_implementacion_v7.9.md={spec_ok}; "
        f"plan_implementacion_v7.9.md={plan_ok}"
    )
    return ok, ev


TESTS_B = (
    test_bc01_degeneracion_secuencial,
    test_bc01_n0_stub_resuelve_en_n0,
    test_bc02_agnosticismo,
    test_bc03_unica_puerta,
    test_bc04_worker_mecanico,
    test_bc05_endpoints_bloques,
    test_bc06_n2_sin_cambios,
    test_bc07_completitud_endpoint,
    test_bc08_critico_central,
    test_bc09_n3_terminal,
    test_bc10_orden_rechazadas,
    test_bc11_persistencia_atomica,
    test_bc11_wrapper_sin_escritura_directa,
    test_bc12_h3_contrato_honesto,
    test_bc13_ubicaciones,
)


def bloque_b() -> None:
    print("\n--- BLOQUE B: tests mecanicos (sin red externa, sin LLM real) ---")
    for fn in TESTS_B:
        try:
            ok, ev = fn()
        except Exception as e:
            ok = False
            ev = (
                f"excepcion no esperada: {type(e).__name__}: {e} :: "
                + " | ".join(traceback.format_exc(limit=4).splitlines()[-4:])
            )
        _reg(f"TEST-{fn.__name__}", ok, ev)


# ============================================================
# BLOQUE C -- reglas permanentes (py_compile + factor 6)
# ============================================================
def bloque_c() -> None:
    print("\n--- BLOQUE C: reglas permanentes ---")

    # C.1 py_compile de todo el grafo Python
    fallas = []
    tmpdir = tempfile.mkdtemp(prefix="czai_v79_pyc_")
    for i, p in enumerate(ARCHIVOS_PY_COMPILE):
        try:
            py_compile.compile(str(p), cfile=str(Path(tmpdir) / f"v{i}.pyc"),
                               doraise=True)
        except Exception as e:
            fallas.append(f"{p.name}: {type(e).__name__}: {e}")
    _reg(
        "BLOQUE-C-py_compile",
        not fallas,
        (f"py_compile exit 0 en {len(ARCHIVOS_PY_COMPILE) - len(fallas)}/"
         f"{len(ARCHIVOS_PY_COMPILE)} archivos del grafo"
         + (f"; FALLAS: {fallas}" if fallas else " (pipeline_cascada, pipeline_w3, "
            "pipeline_auditoria, pipeline_archivos, pipeline.py, config.py, "
            "pending_tasks.py, daemon index.py)")),
    )

    # C.2 factor 6: pipeline_w3 actual vs golden (zonas protegidas + simbolos)
    cur = _leer(W3_ACTUAL)
    gold = _leer(W3_GOLDEN)
    evidencia = []
    ok_f6 = True

    prompt_cur = _extraer_const_triple(cur, "PROMPT_FUSIONADO_W1W2W3") or ""
    prompt_gold = _extraer_const_triple(gold, "PROMPT_FUSIONADO_W1W2W3") or ""
    iguales_prompt = prompt_cur == prompt_gold
    evidencia.append(
        f"PROMPT_FUSIONADO_W1W2W3: {'IDENTICO' if iguales_prompt else 'CAMBIADO'}"
    )
    ok_f6 = ok_f6 and iguales_prompt

    for nombre in ("_ciclo_w3", "_validar_resumen_w3",
                   "_validar_resumen_critico_subagente"):
        a = _extraer_funcion(cur, nombre) or ""
        b = _extraer_funcion(gold, nombre) or ""
        igual = a == b
        evidencia.append(
            f"{nombre}: {'IDENTICA' if igual else 'CAMBIADA'} al golden"
        )
        ok_f6 = ok_f6 and igual

    violaciones = []
    gl = gold.splitlines()
    cl = cur.splitlines()
    for line in difflib.unified_diff(gl, cl, lineterm="", n=0):
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
        if not m:
            continue
        ini = int(m.group(1))
        n = int(m.group(2) or 1)
        for zona in ZONAS_PROTEGIDAS_W3:
            if ini <= zona[1] and (ini + max(n, 1) - 1) >= zona[0]:
                violaciones.append((zona, ini, n))
    ok_f6 = ok_f6 and not violaciones
    evidencia.append(
        f"hunks del diff dentro de zonas protegidas "
        f"{ZONAS_PROTEGIDAS_W3}: {violaciones or 'NINGUNO'}"
    )
    _reg(
        "BLOQUE-C-factor6",
        ok_f6,
        f"pipeline_w3.py vs golden master: {'; '.join(evidencia)} "
        f"(lineas actuales={len(cl)}, golden={len(gl)}; cambios solo fuera de "
        f"zonas protegidas)",
    )


# ============================================================
# MAIN
# ============================================================
def main(argv: list) -> int:
    print("=" * 72)
    print(f"GAUNTLET v7.9 -- CZAI (GH-17 Critico independiente) "
          f"-- {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 72)

    # 0) Hash de la ficha congelada (fail-closed)
    if not FICHA_PATH.exists():
        print(f"ERROR TECNICO: ficha no encontrada: {FICHA_PATH}")
        return 2
    hash_real = hashlib.sha256(FICHA_PATH.read_bytes()).hexdigest()
    if hash_real != HASH_FICHA_ESPERADO:
        print(
            "ERROR TECNICO: SHA256 de la ficha DIFIERE del congelado.\n"
            f"  esperado: {HASH_FICHA_ESPERADO}\n  real:     {hash_real}\n"
            "Abortando (fail-closed)."
        )
        return 2
    print(f"Ficha: {FICHA_PATH}")
    print(f"SHA256 verificado: {hash_real}")
    _reg("FICHA-HASH", True, f"SHA256 == congelado (enmienda R1): {hash_real}")

    sys.path.insert(0, str(PROJECT_ROOT))  # imports de contexto_zai bajo -I
    # v7.9 empaquetado (NH29): desde el zip extraido el contenido vive en la
    # raiz extraida SIN el prefijo contexto_zai/ -> alias de paquete sintetico
    # para que `import contexto_zai.xxx` resuelva igual que en el sandbox.
    if not (PROJECT_ROOT / "contexto_zai").is_dir():
        import types as _types
        _pkg = _types.ModuleType("contexto_zai")
        _pkg.__path__ = [str(CZAI_ROOT)]
        sys.modules["contexto_zai"] = _pkg

    fuente_verificador = _leer(Path(__file__).resolve())
    bloque_a(fuente_verificador)
    bloque_b()
    bloque_c()

    total = len(_RESULTADOS)
    pasados = sum(1 for r in _RESULTADOS if r["ok"])
    fallas = [r for r in _RESULTADOS if not r["ok"]]

    print("\n" + "=" * 72)
    print(f"RESUMEN: TOTAL: {pasados}/{total} PASS")
    if fallas:
        print("FALLAS (umbral cero):")
        for r in fallas:
            print(f"  - {r['id']}: {r['evidencia']}")
    print(f"Duracion: {time.time() - _T0:.1f}s")
    print("=" * 72)
    return 0 if not fallas else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
