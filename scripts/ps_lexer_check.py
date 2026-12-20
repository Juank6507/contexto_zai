#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ps_lexer_check.py -- verificador de balance de cadenas PowerShell (fiel a PS 5.1) v1.1
# v1.1 (sesion 36): fix 1 - los frames de subexpresion $(...) ahora cierran al volver a
#   profundidad 0 (antes quedaban huerfanos y generaban falsos positivos en cascada);
#   fix 2 - terminador de here-string '...: era '@' y debe ser '@.
# Origen: sesion 36. La sesion 35 (E5) verifico encoding pero NO sintaxis: el backtick
# huerfano de la linea 148 de update_czai.ps1 (v7.9 r2) dejo una cadena abierta que
# engullo el ')' del array y cascada de errores de parseo en el Windows del Director.
# Este lexer simula: comillas simples ('), dobles ("), escapadas (`x), here-strings
# (@'...'@ con terminador '@, @"..."@ con terminador "@), subexpresiones $(...),
# comentarios (# y <# #>), y comillas
# tipograficas U+2018/2019/201C/201D (que PS 5.1 acepta como delimitadores).
# Uso: python scripts/ps_lexer_check.py <fichero.ps1> [...]
# Exit 0 = balanceado; exit 1 = desbalance (umbral cero).

import sys

SMART_DQ = ("\u201c", "\u201d")   # comillas tipograficas dobles (delimitador DQ en PS)
SMART_SQ = ("\u2018", "\u2019")   # comillas tipograficas simples (delimitador SQ en PS)


def lex_ps(texto, nombre):
    """Devuelve (errores, avisos). Estado final requerido: un solo frame 'code' con parentesis 0."""
    errores, avisos = [], []
    n = len(texto)
    i = 0
    linea = 1
    # frames: ('code', paren_depth, linea_apertura) | ('dq', la) | ('sq', la) | ('hdq', la) | ('hsq', la)
    stack = [['code', 0, 0]]
    eventos = []  # (tipo, abre_linea, cierra_linea, detalle)

    def frame():
        return stack[-1]

    while i < n:
        c = texto[i]
        kind = frame()[0]
        if c == "\n":
            linea += 1
            i += 1
            continue
        if kind == "code":
            if c == "`":
                i += 2  # escape: siguiente char literal (incluye `n, `" y continuacion de linea)
                continue
            if c == "#" :
                j = texto.find("\n", i)
                i = n if j < 0 else j
                continue
            if texto.startswith("<#", i):
                j = texto.find("#>", i + 2)
                if j < 0:
                    errores.append(f"{nombre}: bloque de comentario <# abierto en linea {linea} sin cerrar")
                    return errores, avisos
                linea += texto.count("\n", i, j)
                i = j + 2
                continue
            if c in ('"',) + SMART_DQ:
                stack.append(["dq", linea])
                eventos.append(("abre-dq", linea))
                i += 1
                continue
            if c in ("'",) + SMART_SQ:
                stack.append(["sq", linea])
                eventos.append(("abre-sq", linea))
                i += 1
                continue
            if c == "@" and i + 1 < n and texto[i + 1] in ('"', "'"):
                # here-string: debe ser lo ultimo de la linea
                resto = texto[i + 2:texto.find("\n", i) if texto.find("\n", i) >= 0 else n]
                if resto.strip() == "":
                    stack.append(["hdq" if texto[i + 1] == '"' else "hsq", linea])
                    eventos.append((f"abre-h{'dq' if texto[i+1]=='\"' else 'sq'}", linea))
                    i += 2
                    continue
            if c == "(":
                frame()[1] += 1
            elif c == ")":
                frame()[1] -= 1
                if frame()[1] < 0:
                    errores.append(f"{nombre}: ')' desbalanceada en linea {linea}")
                    frame()[1] = 0
                elif frame()[1] == 0 and len(stack) > 1:
                    stack.pop()  # subexpresion $(...) completada: volver al frame padre (dq/hsq)
            i += 1
            continue
        if kind == "dq":
            if c == "`":
                i += 2
                continue
            if c == "$" and i + 1 < n and texto[i + 1] == "(":
                stack.append(["code", 1, linea])  # subexpresion: code anidado con 1 paren abierto
                i += 2
                continue
            if c in ('"',) + SMART_DQ:
                la = frame()[1]
                stack.pop()
                eventos.append(("cierra-dq", la, linea))
                if la != linea:
                    avisos.append(f"{nombre}: cadena doble ABIERTA en linea {la} y CERRADA en linea {linea} (cross-line)")
            i += 1
            continue
        if kind == "sq":
            if c in ("'",) + SMART_SQ:
                if i + 1 < n and texto[i + 1] in ("'",) + SMART_SQ:
                    i += 2  # '' = comilla escapada
                    continue
                la = frame()[1]
                stack.pop()
                eventos.append(("cierra-sq", la, linea))
                if la != linea:
                    avisos.append(f"{nombre}: cadena simple ABIERTA en linea {la} y CERRADA en linea {linea} (cross-line)")
            i += 1
            continue
        # here-strings
        if kind in ("hdq", "hsq"):
            col = texto.rfind("\n", 0, i)
            prev = texto[col + 1:i]
            if prev.strip() == "" and texto[i:i + 2] in ('"@', "'@") and \
               (("'@" if kind == "hsq" else '"@') == texto[i:i + 2]):
                la = frame()[1]
                stack.pop()
                eventos.append(("cierra-hs", la, linea))
                i += 2
                continue
            if kind == "hdq":
                if c == "`":
                    i += 2
                    continue
                if c == "$" and i + 1 < n and texto[i + 1] == "(":
                    stack.append(["code", 1, linea])
                    i += 2
                    continue
            i += 1
            continue

    if len(stack) != 1 or stack[0][1] != 0:
        for f in stack[1:]:
            errores.append(f"{nombre}: cadena '{f[0]}' abierta en linea {f[1]} sin cerrar al EOF")
        if stack[0][1] != 0:
            errores.append(f"{nombre}: parentesis sin cerrar al EOF (profundidad {stack[0][1]})")
    # diagnostico dirigido: dq/sq que cierran N lineas despues de abrir (estilo fichero: una linea)
    return errores, avisos


def main():
    fallos = 0
    for ruta in sys.argv[1:]:
        texto = open(ruta, "rb").read()
        bom = texto[:3] == b"\xef\xbb\xbf"
        texto = texto.decode("utf-8-sig")
        errores, avisos = lex_ps(texto, ruta)
        nopen = sum(1 for e in eventos if False) if False else None
        print(f"=== {ruta} (BOM={bom})")
        for e in errores:
            print("  ERROR:", e)
            fallos += 1
        for a in avisos:
            print("  AVISO:", a)
            fallos += 1
        if not errores and not avisos:
            print("  BALANCE OK: todas las cadenas abren y cierran en su linea")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
