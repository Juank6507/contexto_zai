# -*- coding: utf-8 -*-
"""Biblioteca de validadores de guardrails (v1.8).

Cinco tipos de validador, cada uno una funcion pequena y reutilizable por el
motor unico (engine.py). Ningun validador contiene rutas ni valores fijos del
proyecto (NH21): todo entra por los params de la regla (rules.yaml) y por el
contexto que aporta quien invoca.

Semantica de veredictos (spec v1.8, E1):
  - OK            sin incidencia; no bloquea.
  - VIOLACION     regla DETERMINISTA incumplida -> bloqueo (exit 2), con el
                  cable de rechazo del registro (mensaje y remediacion).
  - DUDA          regla HEURISTICA coincidente -> permitir + registrar en
                  audit.log; JAMAS bloquea en vuelo (E4).
  - ERROR_TECNICO cualquier excepcion interna -> bloqueo fail-closed; el motor
                  lo produce, los validadores solo deben devolver Veredicto.
"""
import ast
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone

OK = "OK"
VIOLACION = "VIOLACION"
DUDA = "DUDA"
ERROR_TECNICO = "ERROR_TECNICO"


@dataclass
class Veredicto:
    """Resultado de validar un objetivo contra una regla del registro."""
    estado: str
    regla_id: str
    mensaje: str
    remediacion: str


def _con_rechazo(regla, estado, detalle=""):
    """Construye el veredicto no-OK usando el cable de rechazo de la regla (E3)."""
    rechazo = regla.get("rechazo") or {}
    mensaje = str(rechazo.get("mensaje", ""))
    if detalle:
        mensaje = f"{mensaje} {detalle}".strip()
    return Veredicto(estado=estado, regla_id=str(regla.get("id", "?")),
                     mensaje=mensaje, remediacion=str(rechazo.get("remediacion", "")))


def _aprobado(regla, mensaje="sin incidencias"):
    return Veredicto(estado=OK, regla_id=str(regla.get("id", "?")), mensaje=mensaje, remediacion="")


def _ruta_normalizada(objetivo):
    return str(objetivo).replace("\\", "/").lstrip("/")


def guardia_ruta(regla, objetivo, contexto=None):
    """Reglas de ubicacion/operacion sobre rutas (GH-02 y GH-04).

    El objetivo es una ruta; el contexto trae flags de operacion:
    {"operacion": "entrega"|"escritura"|"append"}. Para GH-04 compara el
    contenido propuesto contra el existente: si el nuevo NO contiene el
    antiguo como prefijo/subcadena hay reescritura -> violacion.
    """
    params = regla.get("params") or {}
    contexto = contexto or {}
    ruta = _ruta_normalizada(objetivo)
    if "operacion" in params and "destino_autorizado" in params:
        if contexto.get("operacion") != params["operacion"]:
            return _aprobado(regla, "la regla no aplica a esta operacion")
        destino = _ruta_normalizada(params["destino_autorizado"]).rstrip("/")
        if ruta == destino or ruta.startswith(destino + "/"):
            return _aprobado(regla, "entrega por el canal autorizado")
        return _con_rechazo(regla, VIOLACION, f"(ruta: {ruta})")
    if "ficheros" in params:
        nombre = os.path.basename(ruta)
        if nombre not in params["ficheros"]:
            return _aprobado(regla, "fichero no protegido por esta regla")
        if contexto.get("operacion") == params.get("permitido"):
            return _aprobado(regla, "operacion permitida por la regla")
        propuesto = contexto.get("contenido_propuesto")
        existente = contexto.get("contenido_existente")
        if propuesto is None:
            return _con_rechazo(regla, DUDA, "(sin contenidos para comparar; se registra, no bloquea)")
        if not str(existente or ""):
            return _aprobado(regla, "fichero nuevo, sin historia que reescribir")
        if str(propuesto).startswith(str(existente)) or str(existente) in str(propuesto):
            return _aprobado(regla, "append: la historia se conserva")
        return _con_rechazo(regla, VIOLACION, f"(reescritura detectada en {nombre})")
    raise ValueError("guardia_ruta exige params 'operacion'+'destino_autorizado' o 'ficheros'")


def guardia_comando(regla, objetivo, contexto=None):
    """El objetivo es un comando string. Los params definen 'prohibidos'
    (patrones que violan) y 'permitidos' (patrones OK que se evaluan ANTES:
    un comando permitido no viola aunque contenga la palabra de uno prohibido).
    """
    params = regla.get("params") or {}
    comando = str(objetivo)
    for patron in params.get("permitidos") or []:
        if patron in comando:
            return _aprobado(regla, f"comando permitido explicitamente ({patron})")
    for patron in params.get("prohibidos") or []:
        if patron in comando:
            return _con_rechazo(regla, VIOLACION, f"(patron hallado: {patron})")
    return _aprobado(regla, "comando sin patrones prohibidos")


def _delta(izquierda, derecha):
    faltantes = sorted(set(izquierda) - set(derecha))
    extras = sorted(set(derecha) - set(izquierda))
    return faltantes, extras


def _resumir(elementos, limite=8):
    elementos = sorted(elementos)
    vistos = elementos[:limite]
    texto = ", ".join(vistos)
    if len(elementos) > limite:
        texto += f" (+{len(elementos) - limite} mas)"
    return texto


def comparacion_inventario(regla, objetivo, contexto=None):
    """Compara dos inventarios de rutas relativas (ficheros Y carpetas) y
    reporta faltantes/extras. Modos por params['alcance']:
    - 'ficheros_modificados' (GH-03): contexto {"modificados": [...], "incluidos": [...]}.
    - 'inventario_recursivo' (GH-06): contexto {"esperadas": [...], "presentes": [...]}.
    """
    params = regla.get("params") or {}
    alcance = params.get("alcance")
    contexto = contexto or {}
    if alcance == "ficheros_modificados":
        if "modificados" not in contexto and "incluidos" not in contexto:
            return _con_rechazo(regla, VIOLACION, "(sin inventarios para verificar: la completitud no se puede declarar)")
        faltantes, _ = _delta(contexto.get("modificados") or [], contexto.get("incluidos") or [])
        if faltantes:
            return _con_rechazo(regla, VIOLACION, f"(faltantes en el paquete: {_resumir(faltantes)})")
        return _aprobado(regla, "los ficheros modificados estan incluidos en el paquete")
    if alcance == "inventario_recursivo":
        if "esperadas" not in contexto and "presentes" not in contexto:
            return _con_rechazo(regla, VIOLACION, "(sin inventarios para verificar: la integridad no se puede declarar)")
        esperadas = contexto.get("esperadas") or []
        presentes = contexto.get("presentes") or []
        faltantes, extras = _delta(esperadas, presentes)
        if faltantes or extras:
            detalle = []
            if faltantes:
                detalle.append(f"ausentes: {_resumir(faltantes)}")
            if extras:
                detalle.append(f"extras: {_resumir(extras)}")
            return _con_rechazo(regla, VIOLACION, "(" + "; ".join(detalle) + ")")
        return _aprobado(regla, f"inventarios identicos ({len(esperadas)} rutas)")
    raise ValueError("comparacion_inventario exige params 'alcance' conocido")


def evidencia_requerida(regla, objetivo, contexto=None):
    """Puerta de AVANCE: exige evidencia mecanica registrada en el contexto
    {"evidencias": {clave: {"presente": bool, "fuente": str}}} segun params
    {'evidencias_requeridas': [...]}. Si params declara 'campos_requeridos'
    (dict clave -> lista de campos, p. ej. 'ejecucion' para GH-07), cada campo
    debe existir y ser verdadero: la evidencia vale por ejecucion, no por
    asentimiento del agente. Falta o presente=false -> violacion.
    """
    params = regla.get("params") or {}
    evidencias = (contexto or {}).get("evidencias") or {}
    ausentes, incompletas = [], []
    for clave in params.get("evidencias_requeridas") or []:
        evidencia = evidencias.get(clave)
        if not isinstance(evidencia, dict) or not evidencia.get("presente") \
                or not str(evidencia.get("fuente") or "").strip():
            ausentes.append(clave)
            continue
        for campo in (params.get("campos_requeridos") or {}).get(clave) or []:
            if not evidencia.get(campo):
                incompletas.append(f"{clave}.{campo}")
    if ausentes or incompletas:
        detalle = []
        if ausentes:
            detalle.append("sin evidencia mecanica: " + ", ".join(ausentes))
        if incompletas:
            detalle.append("sin campos de ejecucion: " + ", ".join(incompletas))
        return _con_rechazo(regla, VIOLACION, "(" + "; ".join(detalle) + ")")
    return _aprobado(regla, "evidencia mecanica presente")


def patron_advertencia(regla, objetivo, contexto=None):
    """Aplica las regex de params {'patrones': [...]} sobre el contenido del
    objetivo (string). Si coincide -> DUDA (registra, no bloquea; accion del
    registro = 'duda'). Una regex invalida lanza excepcion y el motor la
    convierte en ERROR_TECNICO (fail-closed).
    """
    params = regla.get("params") or {}
    contenido = str(objetivo or "")
    patrones = params.get("patrones") or []
    hallados = [p for p in patrones if re.search(p, contenido, re.IGNORECASE)]
    if hallados:
        return _con_rechazo(regla, DUDA, "(patron(es): " + "; ".join(hallados) + ")")
    return _aprobado(regla, "sin patrones de advertencia")


# --------------------------------------------------- v1.9: ficha y trazabilidad

def _ids_de_ficha(ficha):
    """Ids de la ficha congelada: (ids de items C-XX, ids de criterios C-XX.k)
    con k = 1..n en el orden declarado de cada item (mismo numerado que la
    puerta y el veredicto del Critico)."""
    ids_items, ids_criterios = [], []
    for item in ficha.get("items") or []:
        item_id = str(item.get("id") or "")
        ids_items.append(item_id)
        for k, _criterio in enumerate(item.get("criterios") or [], start=1):
            ids_criterios.append(f"{item_id}.{k}")
    return ids_items, ids_criterios


def trazabilidad_registro(regla, objetivo, contexto=None):
    """Trazabilidad C→E→P→I de la ficha congelada (v1.9, params['rol']):
    - 'spec': el texto del documento objetivo debe citar TODOS los ids C-XX
      y C-XX.k (conciliacion -> especificacion, GH-12).
    - 'plan': el texto debe citar TODOS los C-XX.k en ALGUNA fase, sin exigir
      linealidad (especificacion -> plan, GH-13).
    - 'veredictos': el objetivo es el veredicto del Critico YA CARGADO (dict con
      'items' -> [{id, estado, ...}]); todo C-XX.k debe tener estado 'OK' (GH-14).
    El contexto trae {'ficha': ficha congelada cargada por el motor}."""
    params = regla.get("params") or {}
    contexto = contexto or {}
    ficha = contexto.get("ficha")
    if not isinstance(ficha, dict):
        raise ValueError("trazabilidad_registro exige contexto {'ficha': dict}")
    ids_items, ids_criterios = _ids_de_ficha(ficha)
    rol = str(params.get("rol") or "")
    if rol in ("spec", "plan"):
        esperados = ids_items + ids_criterios if rol == "spec" else ids_criterios
        texto = str(objetivo or "")
        ausentes = [ident for ident in esperados if ident not in texto]
        if ausentes:
            return _con_rechazo(regla, VIOLACION, "(sin citar: " + _resumir(ausentes) + ")")
        return _aprobado(regla, f"citacion completa ({len(esperados)} ids, rol {rol})")
    if rol == "veredictos":
        items = objetivo.get("items") if isinstance(objetivo, dict) else None
        estados = {}
        if isinstance(items, list):
            for entrada in items:
                if isinstance(entrada, dict) and entrada.get("id"):
                    estados[str(entrada["id"])] = str(entrada.get("estado") or "")
        fallados = [f"{ident}={estados.get(ident) or 'SIN VEREDICTO'}"
                    for ident in ids_criterios if estados.get(ident) != "OK"]
        if fallados:
            return _con_rechazo(regla, VIOLACION,
                                "(criterios sin veredicto OK: " + _resumir(fallados) + ")")
        return _aprobado(regla, f"veredicto completo ({len(ids_criterios)} criterios OK)")
    raise ValueError("trazabilidad_registro exige params 'rol' en {spec, plan, veredictos}")


def _ejecutar_criterio(criterio, raiz, prefijos):
    """Ejecuta UN criterio del catalogo cerrado; devuelve (ok, detalle).
    Nada se ejecuta como shell libre: test_existente SOLO corre si su prefijo
    esta en params['comandos_permitidos'] de la regla (P8, fail-closed)."""
    tipo = str(criterio.get("tipo") or "")
    if tipo in ("presencia", "ausencia"):
        ruta = os.path.join(raiz, str(criterio.get("objetivo") or ""))
        with open(ruta, "r", encoding="utf-8") as manejador:
            contenido = manejador.read()
        por_defecto = 1 if tipo == "presencia" else 0
        esperado = int(criterio.get("esperado") if criterio.get("esperado") is not None else por_defecto)
        hallados = len(re.findall(re.escape(str(criterio.get("patron") or "")), contenido))
        if tipo == "presencia":
            return hallados >= esperado, f"hallados={hallados} >= {esperado}"
        return hallados == esperado, f"hallados={hallados} == {esperado}"
    if tipo == "inventario":
        ruta = os.path.join(raiz, str(criterio.get("ruta") or ""))
        existe = os.path.exists(ruta)
        return existe, "existe" if existe else "ausente"
    if tipo == "test_existente":
        comando = str(criterio.get("comando") or "").strip()
        autorizado = any(comando.startswith(str(p)) for p in prefijos)
        if not autorizado:
            return False, f"comando fuera del catalogo autorizado: {comando!r}"
        resultado = subprocess.run(comando.split(), cwd=raiz, capture_output=True,
                                   text=True, timeout=600)
        return resultado.returncode == 0, f"exit={resultado.returncode}"
    raise ValueError(f"tipo de criterio fuera del catalogo cerrado: {tipo!r}")


def ejecutar_todos_los_criterios(ficha, raiz, prefijos):
    """Ejecuta TODOS los criterios de la ficha congelada y devuelve la lista de
    resultados [{id, tipo, ok, detalle}] (utilidad de la puerta; sin veredicto)."""
    resultados = []
    for item in ficha.get("items") or []:
        for k, criterio in enumerate(item.get("criterios") or [], start=1):
            ident = f"{item.get('id')}.{k}"
            try:
                ok, detalle = _ejecutar_criterio(criterio, str(raiz), prefijos or [])
            except Exception as exc:
                ok, detalle = False, f"error: {type(exc).__name__}: {exc}"
            resultados.append({"id": ident, "tipo": str(criterio.get("tipo") or ""),
                               "ok": bool(ok), "detalle": detalle})
    return resultados


def ejecucion_criterios(regla, objetivo, contexto=None):
    """Gauntlet nacido en la Conciliacion (v1.9): ejecuta TODOS los criterios de
    la ficha congelada (presencia | ausencia | test_existente | inventario) y
    bloquea si alguno falla; un criterio fuera del catalogo o un comando sin
    prefijo autorizado -> violacion (fail-closed). El contexto trae {'ficha':
    ficha congelada, 'raiz': raiz del repo}; params['comandos_permitidos'] fija
    los prefijos de comando autorizados y params['alcance'] rotula (gauntlet /
    contraste)."""
    params = regla.get("params") or {}
    contexto = contexto or {}
    ficha, raiz = contexto.get("ficha"), contexto.get("raiz")
    if not isinstance(ficha, dict) or not raiz:
        raise ValueError("ejecucion_criterios exige contexto {'ficha': dict, 'raiz': ruta}")
    resultados = ejecutar_todos_los_criterios(ficha, raiz, params.get("comandos_permitidos") or [])
    fallados = [f"{r['id']} ({r['detalle']})" for r in resultados if not r["ok"]]
    if fallados:
        return _con_rechazo(regla, VIOLACION,
                            f"({len(fallados)} de {len(resultados)} criterios fallan: "
                            + _resumir(fallados) + ")")
    return _aprobado(regla,
                     f"{len(resultados)} criterios ejecutados desde la ficha congelada "
                     f"(alcance {params.get('alcance')})")


def _excesos_de_funcion(nodo, relativa, umbrales):
    """Excesos de umbral de una funcion AST: renglones, parametros y decisiones."""
    excesos = []
    renglones = nodo.end_lineno - nodo.lineno + 1
    if renglones > int(umbrales.get("max_lineas_funcion", 10 ** 9)):
        excesos.append(f"{relativa}:{nodo.lineno} {nodo.name}: {renglones} renglones")
    argumentos = (len(nodo.args.posonlyargs + nodo.args.args + nodo.args.kwonlyargs)
                  + (1 if nodo.args.vararg else 0) + (1 if nodo.args.kwarg else 0))
    if argumentos > int(umbrales.get("max_parametros", 10 ** 9)):
        excesos.append(f"{relativa}:{nodo.lineno} {nodo.name}: {argumentos} parametros")
    decisiones = sum(1 for sub in ast.walk(nodo)
                     if isinstance(sub, (ast.If, ast.For, ast.While, ast.IfExp,
                                         ast.ExceptHandler, ast.BoolOp)))
    if decisiones > int(umbrales.get("max_decisiones_funcion", 10 ** 9)):
        excesos.append(f"{relativa}:{nodo.lineno} {nodo.name}: {decisiones} decisiones")
    return excesos


def calidad_estatica(regla, objetivo, contexto=None):
    """Calidad estatica mecanica (v1.9): analisis AST de los ficheros Python de
    params['rutas'] (relativas a contexto['raiz']) contra params['umbrales']
    (max_lineas_funcion, max_parametros, max_decisiones_funcion,
    max_lineas_modulo). La calidad se garantiza por UMBRAL conciliado, no por
    valoracion del agente (P5: NH, buenas practicas, OOP, modularizacion,
    atomicidad -> deteccion rapida)."""
    params = regla.get("params") or {}
    contexto = contexto or {}
    raiz, umbrales = contexto.get("raiz"), params.get("umbrales") or {}
    if not raiz or not params.get("rutas"):
        raise ValueError("calidad_estatica exige params 'rutas' y contexto {'raiz': ruta}")
    excesos = []
    for relativa in params["rutas"]:
        ruta = os.path.join(str(raiz), str(relativa))
        with open(ruta, "r", encoding="utf-8") as manejador:
            arbol = ast.parse(manejador.read())
        renglones_modulo = arbol.body[-1].end_lineno if arbol.body else 0
        if renglones_modulo > int(umbrales.get("max_lineas_modulo", 10 ** 9)):
            excesos.append(f"{relativa}: modulo de {renglones_modulo} renglones")
        for nodo in ast.walk(arbol):
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
                excesos += _excesos_de_funcion(nodo, relativa, umbrales)
    if excesos:
        return _con_rechazo(regla, VIOLACION, "(" + "; ".join(excesos[:8]) + ")")
    return _aprobado(regla, f"calidad estatica dentro de umbrales ({len(params['rutas'])} modulos)")


def perimetro_grafo(regla, objetivo, contexto=None):
    """Perimetro del grafo quirurgico (v1.9, P4): los ficheros modificados
    reales (contexto['modificados'], p. ej. desde git status --porcelain) deben
    quedar DENTRO del grafo declarado en la ficha congelada
    (contexto['grafo']); params['excluidos'] lista prefijos de canal excluidos
    (p. ej. download/, upload/). Fuera del grafo -> violacion: la intervencion
    quirurgica no toca nada fuera del grafo declarado."""
    params = regla.get("params") or {}
    contexto = contexto or {}
    grafo = {str(r).replace("\\", "/").strip("/") for r in contexto.get("grafo") or []}
    modificados = [str(m).replace("\\", "/").strip("/")
                   for m in contexto.get("modificados") or []]
    excluidos = [str(e).strip("/") for e in params.get("excluidos") or []]
    if not grafo or "modificados" not in contexto:
        raise ValueError("perimetro_grafo exige contexto {'grafo': [...], 'modificados': [...]}")
    fuera = [ruta for ruta in modificados
             if not any(ruta == exc or ruta.startswith(exc + "/") for exc in excluidos)
             and not any(ruta == exc or ruta.startswith(exc + "/") for exc in grafo)]
    if fuera:
        return _con_rechazo(regla, VIOLACION, "(fuera del grafo: " + _resumir(fuera) + ")")
    return _aprobado(regla, f"perimetro del grafo respetado ({len(modificados)} modificados)")


def _fecha_iso(valor):
    """Convierte una fecha ISO-8601 a datetime con zona; None si no es valida."""
    try:
        fecha = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    return fecha


def registro_encendido(regla, objetivo, contexto):
    """GH-20 (v2.0): guardian del despertar -- lee el registro _encendido.json del
    proyecto (emitido por su script de arranque; el contrato de claves lo posee el
    codigo del script, la regla no copia comandos). VERDE y fresco -> OK; ROJO,
    ausente, antiguo o sin claves del contrato -> VIOLACION con pieza y motivo."""
    del objetivo, contexto
    params = regla.get("params") or {}
    ruta = str(params.get("ruta_registro") or "_encendido.json")
    if not os.path.exists(ruta):
        return _con_rechazo(regla, VIOLACION, "registro de encendido ausente: " + ruta)
    try:
        with open(ruta, "r", encoding="utf-8") as manejador:
            registro = json.load(manejador)
    except (OSError, ValueError) as error:
        return _con_rechazo(regla, VIOLACION, "registro de encendido ilegible: " + str(error))
    if not isinstance(registro, dict):
        return _con_rechazo(regla, VIOLACION, "registro de encendido sin estructura de objeto")
    estado = str(registro.get(params.get("clave_veredicto") or "veredicto") or "").strip().upper()
    if estado != str(params.get("veredicto_ok") or "VERDE").upper():
        return _con_rechazo(regla, VIOLACION, "veredicto del despertar: " + (estado or "SIN VEREDICTO"))
    faltantes = [str(clave) for clave in params.get("claves_minimas") or [] if clave not in registro]
    if faltantes:
        return _con_rechazo(regla, VIOLACION, "claves del contrato ausentes: " + ", ".join(faltantes))
    fecha = _fecha_iso(registro.get("fecha_iso"))
    if fecha is None:
        return _con_rechazo(regla, VIOLACION, "fecha_iso ausente o no ISO-8601")
    horas = (datetime.now(timezone.utc) - fecha).total_seconds() / 3600.0
    max_horas = float(params.get("max_horas") or 24)
    if horas < 0 or horas > max_horas:
        return _con_rechazo(regla, VIOLACION, f"registro antiguo: {horas:.1f}h > {max_horas}h")
    return _aprobado(regla, f"despertar {estado} y fresco ({horas:.1f}h)")


def herramienta_volatil(regla, objetivo, contexto):
    """GH-21 (v2.0, C-08): herramientas volatiles del encendido -- nunca se asume el
    estado de una sesion anterior (precedente S133: pwsh perdido por reinicio del
    sandbox). Verifica la presencia de cada herramienta exigida (params) en el PATH
    del entorno (resolucion multiplataforma) y ante ausencia bloquea remitiendo a
    la ruta de re-provision documentada en la spec (fuente oficial, version fijada)."""
    del objetivo, contexto
    params = regla.get("params") or {}
    exigidas = [str(nombre) for nombre in params.get("herramientas") or []]
    if not exigidas:
        raise ValueError("herramienta_volatil exige params {'herramientas': [...]}")
    faltantes = [nombre for nombre in exigidas if shutil.which(nombre) is None]
    if faltantes:
        return _con_rechazo(regla, VIOLACION, "herramientas volatiles ausentes: " + ", ".join(faltantes))
    return _aprobado(regla, "herramientas volatiles presentes: " + ", ".join(exigidas))
