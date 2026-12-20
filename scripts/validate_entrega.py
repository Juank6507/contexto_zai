#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# validate_entrega.py -- pre-vuelo de entrega (umbral cero) v1.2
# Origen: sesion 35 (leccion aprendida de la sesion 34). El gauntlet verify_v79.py
# verifica el CODIGO del repo (55 criterios) pero no el ARTEFACTO de entrega.
# Este validador cubre la capa que fallo en v7.9 (r1):
#   - parse-bomb PS 5.1: .ps1 en UTF-8 sin BOM con no-ASCII (em-dash -> comilla
#     tipografica U+201D bajo CP1252 -> delimitador de cadena -> cascada de errores).
#   - MANIFIESTO_ENTREGA.txt ausente del zip (C1/C2 habrian rechazado la entrega).
# v1.2 (sesion 38): E10 ahora ejecuta cada sentencia con stdout CP1252 estricto
# (fallo r4-C4-s45: U+2286 en evidencia de verify_v79.py, invisible en Linux UTF-8).
# Uso: python scripts/validate_entrega.py <ruta_zip> --version 7.9
# Exit 0 = 100% OK; exit 1 = fallos (umbral cero: cualquier fallo bloquea entrega).
# Portable (stdlib), corre en Linux (sandbox) ANTES de subir el zip a Download/.

import sys
import zipfile
import hashlib
import re
import ast
import os
import subprocess
import tempfile

sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")
from ps_lexer_check import lex_ps

MANIFIESTO = "MANIFIESTO_ENTREGA.txt"
CRITICOS = ["MANIFIESTO_ENTREGA.txt", "1-LEER-PRIMERO.txt"]
RE_HASH = re.compile(r"^([0-9a-f]{64})\s{2}(.+)$")
SMART_QUOTES = ("\u201c", "\u201d")  # comillas tipograficas que PS 5.1 acepta como delimitadores


def check_ps1_policy(nombre, data, fallos):
    """E5: todo .ps1 de la entrega debe ser ASCII puro o UTF-8 con BOM."""
    bom = data[:3] == b"\xef\xbb\xbf"
    cuerpo = data[3:] if bom else data
    try:
        texto = cuerpo.decode("utf-8")
    except UnicodeDecodeError:
        fallos.append(f"E5: {nombre} no es UTF-8 valido")
        return
    no_ascii = [c for c in texto if ord(c) > 127]
    if no_ascii and not bom:
        # bajo CP1252 estos bytes pueden volverse U+201C/U+201D (delimitadores de cadena en PS 5.1)
        fantasma = sum(1 for c in cuerpo.decode("cp1252", errors="replace") if c in SMART_QUOTES)
        fallos.append(
            f"E5: {nombre} es UTF-8 SIN BOM con {len(set(no_ascii))} chars no-ASCII "
            f"(bajo ANSI de PS 5.1 generaria {fantasma} comillas tipograficas = parse-bomb)"
        )
        return
    if any(c in SMART_QUOTES for c in texto):
        fallos.append(f"E5: {nombre} contiene comillas tipograficas literales (U+201C/U+201D)")


def main():
    args = sys.argv[1:]
    if len(args) < 3 or args[1] != "--version":
        print("uso: validate_entrega.py <ruta_zip> --version X.Y")
        return 1
    ruta_zip, version = args[0], args[2]
    fallos = []
    try:
        z = zipfile.ZipFile(ruta_zip)
    except Exception as e:
        print(f"FATAL: zip ilegible: {e}")
        return 1
    nombres = z.namelist()
    print(f"[pre-vuelo] {ruta_zip} ({len(nombres)} entradas)")

    # E1: manifiesto presente (C1 lo exige tras extraer)
    ok1 = MANIFIESTO in nombres
    print(f"E1 MANIFIESTO_ENTREGA.txt dentro del zip: {'PASS' if ok1 else 'FAIL'}")
    if not ok1:
        fallos.append("E1: MANIFIESTO_ENTREGA.txt ausente del zip (C1/C2 rechazarian la entrega)")
        _veredicto(fallos)
        return 1

    man_texto = z.read(MANIFIESTO).decode("utf-8", "errors=replace")

    # E2: cada entrada del manifiesto cuadra byte a byte con el zip; sin extras ni faltantes
    listadas, verificados, fallos_e2 = [], 0, []
    for linea in man_texto.splitlines():
        m = RE_HASH.match(linea)
        if m:
            h, rel = m.group(1), m.group(2)
            listadas.append(rel)
            if rel not in nombres:
                fallos_e2.append(f"{rel}: listado en manifiesto pero ausente del zip")
                continue
            if hashlib.sha256(z.read(rel)).hexdigest() != h:
                fallos_e2.append(f"{rel}: SHA256 no cuadra")
            else:
                verificados += 1
    faltan_extra = [n for n in nombres if n not in listadas and n != MANIFIESTO]
    ok2 = not fallos_e2 and not faltan_extra
    print(f"E2 hashes manifiesto<->zip ({verificados}/{len(listadas)} verificados, extras={len(faltan_extra)}): {'PASS' if ok2 else 'FAIL'}")
    for f in fallos_e2:
        fallos.append("E2: " + f)
    for n in faltan_extra:
        fallos.append(f"E2: {n} esta en el zip pero NO listado en el manifiesto")

    # E3: VERSION del manifiesto cuadra con la version de la entrega
    mver = re.search(r"^VERSION:\s*(.+)$", man_texto, re.M)
    ok3 = bool(mver) and mver.group(1).strip() == version
    print(f"E3 VERSION manifiesto ({mver.group(1).strip() if mver else 'ausente'}) == {version}: {'PASS' if ok3 else 'FAIL'}")
    if not ok3:
        fallos.append("E3: VERSION del manifiesto no cuadra con la entrega")

    # E4: Total archivos consistente con entradas listadas
    mtotal = re.search(r"^# Total archivos: (\d+)$", man_texto, re.M)
    ok4 = bool(mtotal) and int(mtotal.group(1)) == len(listadas)
    print(f"E4 Total archivos ({mtotal.group(1) if mtotal else 'ausente'}) == {len(listadas)} listados: {'PASS' if ok4 else 'FAIL'}")
    if not ok4:
        fallos.append("E4: Total archivos del manifiesto no cuadra con las entradas listadas")

    # E5: politica de encoding de todos los .ps1 de la entrega
    ps1 = [n for n in nombres if n.lower().endswith(".ps1")]
    pre = len(fallos)
    for n in ps1:
        check_ps1_policy(n, z.read(n), fallos)
    ok5 = len(fallos) == pre
    print(f"E5 encoding .ps1 ({len(ps1)} ficheros: BOM UTF-8 o ASCII puro, 0 comillas fantasma): {'PASS' if ok5 else 'FAIL'}")

    # E6: ficheros criticos presentes
    faltan = [c for c in CRITICOS if c not in nombres]
    ok6 = not faltan
    print(f"E6 ficheros criticos ({', '.join(CRITICOS)}): {'PASS' if ok6 else 'FAIL: ' + ', '.join(faltan)}")
    for c in faltan:
        fallos.append(f"E6: fichero critico ausente del zip: {c}")

    # E7: $VersionEntrega del .ps1 raiz cuadra
    ok7, valor = False, "?"
    if "update_czai.ps1" in nombres:
        mve = re.search(r'\$VersionEntrega\s*=\s*"([^"]+)"', z.read("update_czai.ps1").decode("utf-8-sig"))
        if mve:
            valor = mve.group(1)
            ok7 = valor == version
    print(f"E7 $VersionEntrega del .ps1 raiz ({valor}) == {version}: {'PASS' if ok7 else 'FAIL'}")
    if not ok7:
        fallos.append("E7: $VersionEntrega del update_czai.ps1 no cuadra con la version de la entrega")

    # E8: balance sintactico PS 5.1 (lexer) de cada .ps1 de la entrega
    # v1.1 (sesion 36): caza cadenas que no cierran en su linea (backtick huerfano de la 148)
    pre = len(fallos)
    for n in ps1:
        texto_ps = z.read(n).decode("utf-8-sig")
        errs, avis = lex_ps(texto_ps, n)
        for e in errs:
            fallos.append("E8: " + e)
        for a in avis:
            fallos.append("E8: " + a)
    ok8 = len(fallos) == pre
    print(f"E8 balance sintactico PS ({len(ps1)} ficheros: cadenas/subexpresiones/here-strings cerrados): {'PASS' if ok8 else 'FAIL'}")

    # E9: sintaxis Python de cada sentencia python -c del .ps1 raiz + verificador presente
    pre = len(fallos)
    n_py = 0
    if "update_czai.ps1" in nombres:
        texto_ps = z.read("update_czai.ps1").decode("utf-8-sig")
        for cuerpo in re.findall(r'-c `"(.+?)`"', texto_ps):
            n_py += 1
            try:
                ast.parse(cuerpo)
            except SyntaxError as e:
                fallos.append(f"E9: sentencia python -c con sintaxis invalida ({e.msg}): {cuerpo[:70]}...")
    if "scripts/verify_v79.py" not in nombres:
        fallos.append("E9: scripts/verify_v79.py (invocado por sentencia -I) ausente del zip")
    ok9 = len(fallos) == pre
    print(f"E9 sintaxis Python de {n_py} sentencias -c + verify_v79.py presente: {'PASS' if ok9 else 'FAIL'}")

    # E10 (sesion 37): verificacion SENTENCIA A SENTENCIA -- ejecucion real de TODAS las
    # sentencias del update_czai.ps1 del zip contra el repo, en entorno equivalente al
    # Windows del Director (cwd = raiz del repo, PYTHONPATH = padre) + gate0 de
    # compatibilidad Python<3.12. Umbral cero: una sola sentencia fallida bloquea.
    pre = len(fallos)
    if "update_czai.ps1" in nombres:
        runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify_sentencias.py")
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        tmpd = tempfile.mkdtemp(prefix="czai_e10_")
        ruta_ps1 = os.path.join(tmpd, "update_czai.ps1")
        open(ruta_ps1, "wb").write(z.read("update_czai.ps1"))
        try:
            r = subprocess.run([sys.executable, runner, "--ps1", ruta_ps1, "--repo", repo_root],
                               capture_output=True, text=True, timeout=5400)
            ok10 = r.returncode == 0
            cola = r.stdout.strip().splitlines()
            resumen = cola[-1] if cola else "(sin salida)"
            print(f"E10 sentencias una a una (gate0 + ejecucion real + stdout CP1252 estricto): {'PASS' if ok10 else 'FAIL'} -- {resumen}")
            if not ok10:
                for cl in cola:
                    if cl.strip().startswith("-") or cl.strip().startswith("["):
                        fallos.append("E10: " + cl.strip())
        except subprocess.TimeoutExpired:
            ok10 = False
            print("E10: TIMEOUT")
            fallos.append("E10: verificacion sentencia a sentencia excedio el tiempo limite")
        finally:
            os.remove(ruta_ps1)
            os.rmdir(tmpd)
    else:
        ok10 = False
        fallos.append("E10: update_czai.ps1 ausente del zip")
        print("E10: FAIL (sin update_czai.ps1)")

    return _veredicto(fallos)


def _veredicto(fallos):
    if fallos:
        print(f"\nVEREDICTO: RECHAZO (umbral cero) -- {len(fallos)} fallo(s):")
        for f in fallos:
            print("  - " + f)
        return 1
    print("\nVEREDICTO: 100% OK -- entrega apta para I.3.b (Director)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
