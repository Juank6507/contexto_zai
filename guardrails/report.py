# -*- coding: utf-8 -*-
"""Informe de guardrails (v1.8): lee guardrails/audit.log y emite metricas.

Formato de linea del audit.log: ISO8601|regla_id|estado|mensaje.
Metricas: total de bloqueos (VIOLACION + ERROR_TECNICO, ambos interrumpen)
vs dudas (DUDA, se permiten y registran), tasa de duda por regla
(dudas / (dudas + bloqueos) cuando hay eventos) y una seccion de
"consultas al Director en vuelo" alimentada por el contador auto-declarado
por el agente desde su worklog (--consultas N; objetivo E4 = 0).

CLI: python3 guardrails/report.py [--audit guardrails/audit.log] [--consultas N]
"""
import argparse
import collections
import os

ESTADOS_BLOQUEO = ("VIOLACION", "ERROR_TECNICO")
ESTADO_DUDA = "DUDA"


def leer_auditoria(ruta_audit):
    """Devuelve la lista de eventos (regla_id, estado) bien formados."""
    eventos = []
    if not os.path.exists(ruta_audit):
        return eventos
    with open(ruta_audit, "r", encoding="utf-8") as manejador:
        for linea in manejador:
            partes = linea.strip().split("|", 3)
            if len(partes) != 4:
                continue  # linea malformada: se ignora, no se inventa
            _, regla_id, estado, _mensaje = partes
            eventos.append((regla_id, estado))
    return eventos


def informe(ruta_audit, consultas):
    eventos = leer_auditoria(ruta_audit)
    lineas = []
    lineas.append("== INFORME DE GUARDRAILS (v1.8) ==")
    lineas.append(f"audit.log: {ruta_audit}")
    if not eventos:
        lineas.append("sin eventos registrados (audit.log ausente o vacio)")
    else:
        bloqueos = sum(1 for _r, estado in eventos if estado in ESTADOS_BLOQUEO)
        dudas = sum(1 for _r, estado in eventos if estado == ESTADO_DUDA)
        total = len(eventos)
        tasa = (dudas / (dudas + bloqueos)) if (dudas + bloqueos) else 0.0
        lineas.append(f"eventos: {total} | bloqueos: {bloqueos} | dudas: {dudas}")
        lineas.append(f"tasa de duda: {tasa:.2%}  (dudas / (dudas + bloqueos))")
        por_regla = collections.Counter(eventos)
        lineas.append("")
        lineas.append("por regla (regla | dudas | bloqueos | tasa de duda):")
        reglas = sorted({regla for regla, _e in eventos})
        for regla in reglas:
            dudas_r = por_regla[(regla, ESTADO_DUDA)]
            bloqueos_r = sum(por_regla[(regla, estado)] for estado in ESTADOS_BLOQUEO)
            tasa_r = (dudas_r / (dudas_r + bloqueos_r)) if (dudas_r + bloqueos_r) else 0.0
            lineas.append(f"  {regla} | {dudas_r} | {bloqueos_r} | {tasa_r:.2%}")
    lineas.append("")
    lineas.append("== consultas al Director en vuelo ==")
    lineas.append(f"contador auto-declarado por el agente (worklog): {consultas}")
    if consultas == 0:
        lineas.append("E4 cumplido en la sesion: ninguna consulta al Director en vuelo.")
    else:
        lineas.append("ATENCION (E4): el motor jamas consulta al Director en vuelo; revisa el")
        lineas.append("origen de esas consultas en el worklog y eleva el patron al Director en la")
        lineas.append("conciliacion (C), no durante la ejecucion.")
    return "\n".join(lineas)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Informe de guardrails (v1.8)")
    parser.add_argument("--audit", default=os.path.join("guardrails", "audit.log"),
                        help="ruta del audit.log (por defecto guardrails/audit.log)")
    parser.add_argument("--consultas", type=int, default=0,
                        help="consultas al Director en vuelo, auto-declaradas desde el worklog")
    args = parser.parse_args(argv)
    print(informe(args.audit, args.consultas))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
