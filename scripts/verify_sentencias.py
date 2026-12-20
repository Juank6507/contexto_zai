#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# verify_sentencias.py -- hook de verificacion SENTENCIA A SENTENCIA v1.0 (sesion 37)
# Origen: orden del Director (trace 1a293ea083063a89). La I anterior verifico sintaxis
# (E8/E9) pero NO ejecuto cada sentencia contra el grafo en un entorno equivalente al
# Windows del Director (PYTHONPATH = padre del repo, cwd = raiz del repo). Resultado:
# 2 de 48 sentencias fallaron SOLO en el entorno real (stale s12 + f-string 3.12-only
# en verify_v79.py). Este hook ejecuta TODAS las sentencias de update_czai.ps1
# (CondicionesPrevias + SentenciasPrueba + TestsE2E) una a una contra el repo y
# bloquea la entrega si ALGUNA falla (umbral cero).
#
# Ademas (gate 0): escaneo de compatibilidad Python < 3.12 -- f-strings cuyo campo de
# reemplazo cruza lineas (PEP 701, ilegal antes de 3.12; SyntaxError silencioso que el
# sandbox 3.12 no ve). Cero tolerancia.
#
# Uso: python scripts/verify_sentencias.py [--ps1 update_czai.ps1] [--repo RAIZ] [--gate0-only]
# Exit 0 = 100% PASS; exit 1 = fallos.

import argparse
import glob
import os
import subprocess
import sys
import tokenize

RE_TIMEOUT = 600  # segundos por sentencia (suites pytest incluidas)


def gate0_compat_py311(repo):
    """0 campos de reemplazo f-string que crucen lineas (PEP 701) en todo el grafo."""
    fallos = []
    n = 0
    for f in glob.glob(os.path.join(repo, "**", "*.py"), recursive=True):
        rf = os.path.relpath(f, repo)
        if ".git" in rf or "_golden" in rf or os.sep + ".venv" in rf:
            continue
        n += 1
        try:
            with open(f, "rb") as fh:
                toks = list(tokenize.tokenize(fh.readline))
        except Exception as e:
            fallos.append(f"gate0: {rf}: fichero no tokenizable ({e})")
            continue
        in_fs = False
        depth = 0
        field_line = None
        for t in toks:
            if t.type == tokenize.FSTRING_START:
                in_fs = True
            elif t.type == tokenize.FSTRING_END:
                in_fs = False
                depth = 0
            elif in_fs and t.type == tokenize.OP:
                if t.string == "{":
                    depth += 1
                    if depth == 1:
                        field_line = t.start[0]
                elif t.string == "}":
                    depth -= 1
            elif in_fs and depth > 0 and field_line is not None:
                if t.start[0] != field_line and t.type not in (
                    tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT
                ):
                    fallos.append(
                        f"gate0: {rf}: f-string con campo multi-linea (Python<3.12 "
                        f"incompatible) inicia linea {field_line}, token en {t.start[0]}"
                    )
                    field_line = None  # un reporte por f-string
    return fallos, n


def extraer_secciones(ps1):
    """Extrae CondicionesPrevias + SentenciasPrueba + TestsE2E del update_czai.ps1."""
    texto = open(ps1, "rb").read().decode("utf-8-sig")
    lineas = texto.split("\n")
    secciones, nombres = {}, ["CondicionesPrevias", "SentenciasPrueba", "TestsE2E"]
    for nombre in nombres:
        ini = None
        for i, l in enumerate(lineas):
            if l.strip().startswith(f"${nombre}") and "= @(" in l:
                ini = i + 1
                break
        if ini is None:
            secciones[nombre] = None
            continue
        elems = []
        for l in lineas[ini:]:
            if l.strip() == ")":
                break
            s = l.strip()
            if not (s.startswith('"') and (s.endswith('",') or s.endswith('"'))):
                continue
            body = s.rstrip(",")
            if body.endswith('"'):
                body = body[1:-1]
            else:
                continue
            body = body.replace('`"', '"')  # escape PS -> comilla literal
            elems.append(body)
        secciones[nombre] = elems
    return secciones


def preparar(sentencia, repo):
    """cd /d $RutaLocalProyecto && X -> X (cwd=repo ya hace el cd)."""
    s = sentencia
    prefijo = "cd /d $RutaLocalProyecto && "
    if s.startswith(prefijo):
        s = s[len(prefijo):]
    if "$" in s:
        return None, f"sentencia con variable PS sin resolver: {s[:80]}"
    return s, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ps1", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "update_czai.ps1"))
    ap.add_argument("--repo", default=None)
    ap.add_argument("--gate0-only", action="store_true")
    args = ap.parse_args()

    ps1 = os.path.abspath(args.ps1)
    repo = os.path.abspath(args.repo) if args.repo else os.path.dirname(ps1)
    parent = os.path.dirname(repo)

    # ---- gate 0: compatibilidad Python < 3.12 ----
    fallos0, n_py = gate0_compat_py311(repo)
    print(f"gate0 compatibilidad Python<3.12 ({n_py} ficheros .py escaneados): "
          f"{'PASS' if not fallos0 else 'FAIL'}")
    for f in fallos0:
        print("  -", f)
    if args.gate0_only:
        return 1 if fallos0 else 0
    if fallos0:
        print("gate0 RECHAZA la entrega (umbral cero)")
        return 1

    # ---- extraccion de sentencias ----
    secs = extraer_secciones(ps1)
    plan = []
    for nombre in ("CondicionesPrevias", "SentenciasPrueba", "TestsE2E"):
        if secs[nombre] is None:
            print(f"ERROR: seccion ${nombre} no encontrada en {ps1}")
            return 1
        for j, s in enumerate(secs[nombre], 1):
            plan.append((nombre, j, s))
    total = len(plan)
    print(f"sentencias extraidas de {os.path.basename(ps1)}: {total} "
          f"(C3={len(secs['CondicionesPrevias'])}, C4={len(secs['SentenciasPrueba'])}, "
          f"E2E={len(secs['TestsE2E'])})")

    env = dict(os.environ)
    env["PYTHONPATH"] = parent + os.pathsep + env.get("PYTHONPATH", "")

    fallos = []
    idx = 0
    for nombre, j, raw in plan:
        idx += 1
        s, err = preparar(raw, repo)
        etiqueta = f"{nombre}#{j}"
        if err:
            fallos.append(f"{etiqueta}: {err}")
            print(f"[{idx:3}/{total}] {etiqueta}: MALFORMADA ({err})")
            continue
        try:
            r = subprocess.run(s, shell=True, cwd=repo, env=env,
                               capture_output=True, text=True, timeout=RE_TIMEOUT)
        except subprocess.TimeoutExpired:
            fallos.append(f"{etiqueta}: TIMEOUT ({RE_TIMEOUT}s): {s[:90]}")
            print(f"[{idx:3}/{total}] {etiqueta}: TIMEOUT")
            continue
        salida = (r.stdout or "") + (r.stderr or "")
        if r.returncode == 0:
            print(f"[{idx:3}/{total}] {etiqueta}: PASS  {s[:64]}")
        else:
            cola = salida.strip().splitlines()[-6:]
            fallos.append(f"{etiqueta} exit={r.returncode}: {s[:90]} :: " + " | ".join(cola))
            print(f"[{idx:3}/{total}] {etiqueta}: FAIL exit={r.returncode}")
            for cl in cola:
                print(f"         | {cl[:150]}")

    print()
    if fallos:
        print(f"VEREDICTO: RECHAZO (umbral cero) -- {len(fallos)} sentencia(s) fallida(s):")
        for f in fallos:
            print("  -", f)
        return 1
    print(f"VEREDICTO: {total}/{total} sentencias PASS (ejecucion real, cwd=repo, "
          f"PYTHONPATH=padre) -- apta para I.3.b")
    return 0


if __name__ == "__main__":
    sys.exit(main())
