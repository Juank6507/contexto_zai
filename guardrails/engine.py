# -*- coding: utf-8 -*-
"""Motor unico de guardrails de la estrategia (v1.8).

Convierte la Capa 3 del contrato (verificacion programatica post-hoc) en
enforcement EN VUELO, con un solo motor reutilizable (decision del Director,
S112-S113):

  - validar(regla, objetivo, contexto) despacha por regla['validador'] a la
    biblioteca validators.py. Determinista que falla -> VIOLACION (con el
    cable de rechazo del registro); heuristica que coincide -> DUDA (permitir
    + registrar, E4); cualquier excepcion interna -> ERROR_TECNICO (fail-closed).
  - cargar_registro(ruta) lee rules.yaml (parser YAML-minimo propio, sin
    dependencias externas, NH29) y valida la estructura: toda regla debe llevar
    cable de rechazo completo (E3) y ninguna accion puede consultar al Director
    en vuelo (E4); si no, lanza ErrorRegistroInvalido.
  - verificar_hash_registro(ruta, hash) comprueba la integridad del registro
    conciliado (E2, SHA256).
  - CLI: python3 guardrails/engine.py --rules guardrails/rules.yaml --staged
    [--hash-esperado HEX]. Exit 0 = todo OK o solo dudas; exit 2 = alguna
    VIOLACION o ERROR_TECNICO (fail-closed total).
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys
from datetime import datetime

from validators import (OK, DUDA, ERROR_TECNICO, VIOLACION, Veredicto,
                        calidad_estatica, comparacion_inventario,
                        ejecutar_todos_los_criterios, ejecucion_criterios,
                        evidencia_requerida, guardia_comando, guardia_ruta,
                        herramienta_volatil, patron_advertencia, perimetro_grafo,
                        registro_encendido, trazabilidad_registro)

VALIDADORES = {
    "guardia_ruta": guardia_ruta,
    "guardia_comando": guardia_comando,
    "comparacion_inventario": comparacion_inventario,
    "evidencia_requerida": evidencia_requerida,
    "patron_advertencia": patron_advertencia,
    "trazabilidad_registro": trazabilidad_registro,
    "ejecucion_criterios": ejecucion_criterios,
    "calidad_estatica": calidad_estatica,
    "perimetro_grafo": perimetro_grafo,
    "registro_encendido": registro_encendido,
    "herramienta_volatil": herramienta_volatil,
}

CAMPOS_OBLIGATORIOS = ("id", "nh", "descripcion", "clase", "validador", "rechazo")
CAMPOS_RECHAZO = ("accion", "mensaje", "remediacion")
ACCIONES_VALIDAS = ("bloquear", "duda")
CLASES_VALIDAS = ("determinista", "heuristica")


class ErrorRegistroInvalido(Exception):
    """El registro conciliado no cumple la estructura minima (E3/E4)."""


# ------------------------------------------- YAML minimo (dialecto del registro)

def _prof(linea):
    return len(linea) - len(linea.lstrip(" "))


def _flujo(cuerpo):
    """Divide [a, b] / {k: v} por comas fuera de comillas (regex con ',' incluida)."""
    partes, bufer, comilla = [], "", None
    for caracter in cuerpo:
        if comilla:
            bufer += caracter
            comilla = None if caracter == comilla else comilla
        elif caracter in "'\"":
            bufer += caracter
            comilla = caracter
        elif caracter == ",":
            partes.append(bufer)
            bufer = ""
        else:
            bufer += caracter
    partes.append(bufer)
    return [parte.strip() for parte in partes if parte.strip()]


def _escalar(texto):
    """Escalar o coleccion de flujo: [..], {..}, 'literal', "escapado", texto."""
    t = texto.strip()
    if t and t[0] == "[" and t[-1] == "]":
        cuerpo = t[1:-1].strip()
        return [_escalar(parte) for parte in _flujo(cuerpo)] if cuerpo else []
    if t and t[0] == "{" and t[-1] == "}":
        mapa = {}
        for parte in _flujo(t[1:-1].strip()):
            clave, _, resto = parte.partition(":")
            mapa[str(_escalar(clave))] = _escalar(resto)
        return mapa
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "'\"":
        contenido = t[1:-1]
        return (contenido.replace("''", "'") if t[0] == "'"
                else contenido.replace('\\"', '"').replace("\\\\", "\\"))
    return t


def _parsear(lineas, i, col_min):
    """(valor, indice_siguiente); el bloque decide mapa o lista por su sangria."""
    if i >= len(lineas) or _prof(lineas[i]) <= col_min:
        return None, i
    parseador = (_parsear_lista if lineas[i].lstrip().startswith("- ") else _parsear_mapa)
    return parseador(lineas, i, _prof(lineas[i]))


def _parsear_mapa(lineas, i, col):
    mapa = {}
    while i < len(lineas) and _prof(lineas[i]) == col and not lineas[i].lstrip().startswith("- "):
        coincide = re.match(r"^([^:]+):(.*)$", lineas[i].strip())
        if not coincide:
            raise ValueError(f"yaml: linea sin 'clave:': {lineas[i].strip()!r}")
        clave, resto = coincide.group(1).strip(), coincide.group(2).strip()
        if resto:
            mapa[clave] = _escalar(resto)
            i += 1
        else:
            mapa[clave], i = _parsear(lineas, i + 1, col)
    return mapa, i


def _parsear_lista(lineas, i, col):
    items = []
    while i < len(lineas) and _prof(lineas[i]) == col and lineas[i].lstrip().startswith("- "):
        cuerpo = lineas[i].strip()[2:]
        if re.match(r"^[A-Za-z0-9_][\w.-]*\s*:", cuerpo):  # item-mapa (clave desnuda)
            bloque = ["  " + cuerpo]
            j = i + 1
            while j < len(lineas) and _prof(lineas[j]) > col:
                bloque.append(lineas[j][col:])
                j += 1
            items.append(_parsear_mapa(bloque, 0, 2)[0])
            i = j
        else:
            items.append(_escalar(cuerpo))
            i += 1
    return items, i


def _cargar_yaml(ruta_yaml):
    """Parser YAML-minimo del dialecto del registro: mapas, listas, flujo
    [..]/{..}, escalares con comillas simple (literal) o doble (escapes)."""
    with open(ruta_yaml, "r", encoding="utf-8") as manejador:
        lineas = [cruda.rstrip() for cruda in manejador
                  if cruda.strip() and not cruda.lstrip().startswith("#")]
    documento, _ = _parsear(lineas, 0, -1)
    return documento if isinstance(documento, dict) else {}


# --------------------------------------------------------------- carga (E3/E4)

def cargar_registro(ruta_yaml):
    """Carga rules.yaml y valida la estructura de cada regla (E3/E4)."""
    reglas = _cargar_yaml(ruta_yaml).get("reglas")
    if not isinstance(reglas, list) or not reglas:
        raise ErrorRegistroInvalido("el registro no contiene la lista 'reglas'")
    for posicion, regla in enumerate(reglas, start=1):
        _validar_regla(regla, posicion)
    return reglas


def _validar_regla(regla, posicion):
    if not isinstance(regla, dict):
        raise ErrorRegistroInvalido(f"regla #{posicion}: no es un mapa")
    ident = str(regla.get("id", f"#{posicion}"))
    for campo in CAMPOS_OBLIGATORIOS:
        if regla.get(campo) in (None, "", [], {}):
            raise ErrorRegistroInvalido(f"{ident}: falta el campo obligatorio '{campo}' "
                                        f"(E3: no hay regla sin cable de rechazo)")
    if regla["clase"] not in CLASES_VALIDAS:
        raise ErrorRegistroInvalido(f"{ident}: clase desconocida '{regla['clase']}'")
    if not isinstance(regla.get("params"), dict):
        raise ErrorRegistroInvalido(f"{ident}: 'params' debe ser un mapa (E3)")
    rechazo = regla["rechazo"]
    if not isinstance(rechazo, dict):
        raise ErrorRegistroInvalido(f"{ident}: 'rechazo' debe ser un mapa (E3)")
    for campo in CAMPOS_RECHAZO:
        if rechazo.get(campo) in (None, ""):
            raise ErrorRegistroInvalido(f"{ident}: rechazo incompleto, falta '{campo}' (E3)")
    if rechazo["accion"] not in ACCIONES_VALIDAS:
        raise ErrorRegistroInvalido(f"{ident}: accion de rechazo ilegal '{rechazo['accion']}' "
                                    f"(E4: las unicas validas son 'bloquear' y 'duda')")
    if any("pregunt" in str(rechazo[campo]).lower() for campo in CAMPOS_RECHAZO):
        raise ErrorRegistroInvalido(f"{ident}: el rechazo consulta al Director en vuelo "
                                    f"(E4: prohibido; duda = permitir + registrar)")


def verificar_hash_registro(ruta_yaml, hash_esperado):
    """E2: SHA256 del fichero del registro contra el hash conciliado."""
    with open(ruta_yaml, "rb") as manejador:
        digesto = hashlib.sha256(manejador.read()).hexdigest()
    return digesto == str(hash_esperado).strip().lower()


# ------------------------------------------------- puerta de la ficha (v1.9)

ORDEN_PUERTA = {
    "pre": ["GH-12", "GH-13", "GH-15", "GH-18", "GH-19"],
    "final": ["GH-12", "GH-13", "GH-14", "GH-15", "GH-16", "GH-17", "GH-18", "GH-19"],
}


def _cargar_ficha(ruta_ficha, hash_ficha):
    """Carga la ficha congelada con verificacion de firma (E2 de la ficha) y
    estructura minima: items con id y criterios (E3 de la ficha)."""
    if hash_ficha and not verificar_hash_registro(ruta_ficha, hash_ficha):
        raise ErrorRegistroInvalido("el hash de la ficha no coincide (E2): ficha alterada tras congelarse")
    ficha = _cargar_yaml(ruta_ficha)
    if not isinstance(ficha.get("items"), list) or not ficha.get("items"):
        raise ErrorRegistroInvalido("la ficha no contiene la lista 'items'")
    for item in ficha["items"]:
        if not isinstance(item, dict) or not str(item.get("id") or "").strip():
            raise ErrorRegistroInvalido("item de ficha sin 'id'")
        if not isinstance(item.get("criterios"), list):
            raise ErrorRegistroInvalido(f"item {item.get('id')}: sin lista 'criterios'")
    return ficha


def _ficheros_modificados(raiz):
    """Ficheros modificados o nuevos respecto de HEAD (git status --porcelain)."""
    try:
        resultado = subprocess.run(["git", "status", "--porcelain"], cwd=raiz,
                                   capture_output=True, text=True, check=True)
    except Exception:
        return []
    return [linea[3:].strip() for linea in resultado.stdout.splitlines()
            if linea[3:].strip()]


def _contexto_de_regla(regla, ficha, raiz, evidencias, modificados):
    """(objetivo, contexto) de una regla de puerta segun su validador."""
    params = regla.get("params") or {}
    nombre = regla.get("validador")
    if nombre == "trazabilidad_registro" and params.get("rol") in ("spec", "plan"):
        clave = "espec" if params.get("rol") == "spec" else "plan"
        with open(os.path.join(raiz, str(ficha.get(clave) or "")), "r", encoding="utf-8") as m:
            return m.read(), {"ficha": ficha}
    if nombre == "trazabilidad_registro":  # rol veredictos (dict cargado)
        ruta = os.path.join(raiz, str(ficha.get("veredictos") or ""))
        return _cargar_yaml(ruta), {"ficha": ficha}
    if nombre == "ejecucion_criterios":
        return None, {"ficha": ficha, "raiz": raiz}
    if nombre == "calidad_estatica":
        return None, {"raiz": raiz}
    if nombre == "perimetro_grafo":
        return None, {"grafo": ficha.get("grafo") or [], "modificados": modificados}
    if nombre == "evidencia_requerida":
        return None, {"evidencias": evidencias or {}}
    raise ValueError(f"regla de puerta sin contexto conocido: {regla.get('id')}")


def _puerta_ficha(reglas, ruta_ficha, hash_ficha, raiz, evidencias, fase):
    """Puerta de la skill (v1.9): ejecuta GH-12..GH-19 en orden canonico contra
    la ficha congelada. fase 'pre' = Gauntlet por elemento (muestra cada criterio
    ejecutado); fase 'final' = puerta de empaquetado con el contraste final
    mecanico (GH-16). Fail-closed: bloqueo en cualquier VIOLACION o ERROR."""
    ficha = _cargar_ficha(ruta_ficha, hash_ficha)
    por_id = {regla.get("id"): regla for regla in reglas}
    faltantes = [ident for ident in ORDEN_PUERTA[fase] if ident not in por_id]
    if faltantes:
        print("GUARDRAILS [ERROR_TECNICO] el registro no contiene reglas de puerta: "
              + ", ".join(faltantes))
        return 2
    modificados = _ficheros_modificados(raiz)
    hay_bloqueo = False
    for ident in ORDEN_PUERTA[fase]:
        regla = por_id[ident]
        try:
            objetivo, contexto = _contexto_de_regla(regla, ficha, raiz, evidencias, modificados)
        except Exception as exc:
            print(f"GUARDRAILS [ERROR_TECNICO] contexto de {ident}: "
                  f"{type(exc).__name__}: {exc}")
            return 2
        veredicto = validar(regla, objetivo, contexto)
        if veredicto.estado == OK:
            print(f"{veredicto.regla_id} [{veredicto.estado}] {veredicto.mensaje}")
            if regla.get("validador") == "ejecucion_criterios" and fase == "pre":
                prefijos = (regla.get("params") or {}).get("comandos_permitidos") or []
                for resultado in ejecutar_todos_los_criterios(ficha, raiz, prefijos):
                    estado = "OK" if resultado["ok"] else "FALLO"
                    print(f"  {resultado['id']} [{estado}] {resultado['tipo']} "
                          f"{resultado['detalle']}")
            continue
        print(f"{veredicto.regla_id} [{veredicto.estado}] {veredicto.mensaje} "
              f"Remediación: {veredicto.remediacion}")
        if veredicto.estado != OK:
            hay_bloqueo = True
    return 2 if hay_bloqueo else 0


# ------------------------------------------------------------------- el motor

def validar(regla, objetivo, contexto=None):
    """Funcion unica del motor: despacha por regla['validador'] y fail-closed."""
    nombre = regla.get("validador") if isinstance(regla, dict) else None
    ident = str(regla.get("id", "?")) if isinstance(regla, dict) else "?"
    try:
        if nombre not in VALIDADORES:
            raise ValueError(f"validador desconocido o ausente: '{nombre}'")
        veredicto = VALIDADORES[nombre](regla, objetivo, contexto)
        if not isinstance(veredicto, Veredicto):
            raise ValueError("el validador no devolvio un Veredicto")
    except Exception as exc:  # E1: fail-closed, ningun error tecnico deja pasar
        return Veredicto(ERROR_TECNICO, ident,
                         f"error tecnico en '{nombre}': {type(exc).__name__}: {exc}",
                         "revisa los params de la regla y el contexto; el fallo tecnico bloquea")
    return veredicto


# ----------------------------------------------------------------------- CLI

def _ficheros_staged():
    """Nombres de ficheros staged (git); sin repo git: stdin o lista vacia."""
    try:
        resultado = subprocess.run(["git", "diff", "--cached", "--name-only"],
                                   capture_output=True, text=True, check=True)
        return [linea.strip() for linea in resultado.stdout.splitlines() if linea.strip()]
    except Exception:
        if not sys.stdin.isatty():
            return [linea.strip() for linea in sys.stdin.read().splitlines() if linea.strip()]
        return []


def _contenido_git(ruta, revision):
    try:
        return subprocess.run(["git", "show", f"{revision}:{ruta}"],
                              capture_output=True, text=True, check=True).stdout
    except Exception:
        return None


def _preparar_objetivos(reglas, ficheros):
    """Reglas aplicables a ficheros staged: guardia_ruta (ruta + contenidos
    HEAD-indice de los ficheros protegidos) y patron_advertencia (contenido
    staged). guardia_comando, comparacion_inventario y evidencia_requerida
    requieren comando o inventarios/evidencias de contexto: no aplican aqui."""
    objetivos = []
    for ruta in ficheros:
        for regla in reglas:
            nombre = regla.get("validador")
            if nombre == "guardia_ruta":
                contexto = {"operacion": "escritura"}
                protegidos = (regla.get("params") or {}).get("ficheros") or []
                propuesto = _contenido_git(ruta, "") if os.path.basename(ruta) in protegidos else None
                if propuesto is not None:
                    contexto["contenido_propuesto"] = propuesto
                    contexto["contenido_existente"] = _contenido_git(ruta, "HEAD") or ""
                objetivos.append((regla, ruta, contexto))
            elif nombre == "patron_advertencia":
                contenido = _contenido_git(ruta, "")
                if contenido is not None:
                    objetivos.append((regla, contenido, None))
    return objetivos


def _registrar_auditoria(ruta_rules, veredicto):
    """Las DUDA quedan en audit.log junto al registro (ISO8601|regla|estado|mensaje)."""
    destino = os.path.join(os.path.dirname(os.path.abspath(ruta_rules)), "audit.log")
    linea = (f"{datetime.now().isoformat(timespec='seconds')}|{veredicto.regla_id}"
             f"|{veredicto.estado}|{veredicto.mensaje}\n")
    with open(destino, "a", encoding="utf-8") as manejador:
        manejador.write(linea)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Motor unico de guardrails (v1.9)")
    parser.add_argument("--rules", required=True, help="ruta del registro conciliado rules.yaml")
    parser.add_argument("--staged", action="store_true",
                        help="valida los ficheros staged de git (pre-commit)")
    parser.add_argument("--hash-esperado", default=None,
                        help="SHA256 esperado del registro (E2, integridad)")
    parser.add_argument("--ficha", default=None,
                        help="ficha de conciliacion congelada (puerta v1.9)")
    parser.add_argument("--hash-ficha", default=None,
                        help="SHA256 esperado de la ficha congelada (E2 de la ficha)")
    parser.add_argument("--fase", default="pre", choices=["pre", "final"],
                        help="fase de la puerta: pre (Gauntlet por elemento) o "
                             "final (puerta de empaquetado)")
    parser.add_argument("--evidencias", default=None,
                        help="fichero de evidencias mecanicas (p. ej. critico_subagente)")
    parser.add_argument("--raiz", default=None,
                        help="raiz del repo (predeterminada: padre de la carpeta del registro)")
    args = parser.parse_args(argv)
    if args.hash_esperado and not verificar_hash_registro(args.rules, args.hash_esperado):
        print("GUARDRAILS [ERROR_TECNICO] el hash del registro no coincide (E2): registro alterado")
        return 2
    try:
        reglas = cargar_registro(args.rules)
    except ErrorRegistroInvalido as exc:
        print(f"GUARDRAILS [ERROR_TECNICO] registro invalido: {exc}")
        return 2
    except OSError as exc:
        print(f"GUARDRAILS [ERROR_TECNICO] no se pudo leer el registro: {exc}")
        return 2
    if args.ficha:
        if args.fase == "final" and not args.evidencias:
            print("GUARDRAILS [ERROR_TECNICO] --fase final exige --evidencias (fail-closed)")
            return 2
        raiz = args.raiz or os.path.join(os.path.dirname(os.path.abspath(args.rules)), "..")
        evidencias = _cargar_yaml(args.evidencias).get("evidencias") if args.evidencias else None
        try:
            return _puerta_ficha(reglas, args.ficha, args.hash_ficha,
                                 os.path.abspath(raiz), evidencias, args.fase)
        except ErrorRegistroInvalido as exc:
            print(f"GUARDRAILS [ERROR_TECNICO] ficha invalida: {exc}")
            return 2
        except OSError as exc:
            print(f"GUARDRAILS [ERROR_TECNICO] no se pudo leer la ficha: {exc}")
            return 2
    hay_bloqueo = False
    for regla, objetivo, contexto in _preparar_objetivos(reglas, _ficheros_staged()) if args.staged else []:
        veredicto = validar(regla, objetivo, contexto)
        if veredicto.estado == OK:
            continue
        print(f"{veredicto.regla_id} [{veredicto.estado}] {veredicto.mensaje} "
              f"Remediación: {veredicto.remediacion}")
        if veredicto.estado == DUDA:
            _registrar_auditoria(args.rules, veredicto)
        else:
            hay_bloqueo = True
    return 2 if hay_bloqueo else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # fail-closed total (E1)
        print(f"GUARDRAILS [ERROR_TECNICO] fallo no previsto: {type(exc).__name__}: {exc}")
        sys.exit(2)
