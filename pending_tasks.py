"""contexto_zai/pending_tasks.py -- Modulo unico de persistencia de pending tasks (pT) v2.0.

v7.9 F1.a (C-10, C-11 / BC-10, BC-11, H4): UN modulo de escritura de pT para
todo el ciclo de vida. Absorbe las dos implementaciones divergentes que
existian en v7.8:

- ``_persistir_pending_task_en_disco`` (``pipeline_cascada.py:170``, v6.17
  F11) — retirada en v7.9 I-a: la cascada delega aqui via wrapper de
  compatibilidad (``PendingTasksStore.alta_compat``).
- ``_crear_pending_task`` (``pipeline_w3.py:1546``, v7.5 F3 / D9) — se
  retira en I-b (F1.b): la auditoria y el Critico pasan a crear pT via
  este modulo.

Garantias H4 conciliadas (spec v7.9 §4.4):

1. Modulo UNICO de escritura de pT — grep de escrituras de
   ``_pending_tasks.json`` fuera de este modulo -> 0 (BC-11.1).
2. Escritura ATOMICA: fichero temporal + ``os.replace`` — elimina los
   "JSON corrupto, se reinicia" que hoy pierden tareas (BC-11.2).
3. TODA transicion de estado se persiste inmediatamente
   (pendiente -> en_progreso -> rechazada -> resuelta/fallida) (BC-11.3).
4. El disco es la UNICA fuente de verdad: lectura fresca en cada
   operacion; nada vive solo en memoria (BC-11.4 / I-4).
5. Lock ligero ``threading.Lock`` para ThreadingHTTPServer (BC-11.5).
6. Ubicacion: el store escribe SOLO dentro del workspace_dir (sandbox del
   proyecto contexto_zai) que se le inyecta — nunca en el disco del
   Director (BC-11.6 / BC-13.2 / I-6).

Esquema pT v2.0 (spec v7.9 §4.1, evolucion del bundle D9 v7.5 F3 —
compat I-11: los campos previos no se renombran ni eliminan). Toda pT
nace con TODOS los campos obligatorios (``CAMPOS_OBLIGATORIOS``); una pT
incompleta al nacer -> ``PendingTaskInvalidaError`` y NO se persiste
(BC-10.1). Si una pT llega incompleta a una iteracion, la completa y
cumplimenta el ENDPOINT declarado (su catalogo, su baremo) — el W3 no
completa por su cuenta (spec v7.9 §3.6 paso 1).

NH21: constantes de configuracion arriba del archivo (nombre de fichero,
defaults de iteracion/orden, estados y transiciones), sobregrabables por
env var; sin URLs ni rutas hardcodeadas en la logica.
NH29: solo biblioteca estandar, UTF-8 sin BOM, fin de linea LF, rutas
relativas al workspace_dir inyectado; portable Windows/Linux.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ============================================================
# Configuracion (NH21): constantes arriba, sobregrabables por env var.
# ============================================================

# Nombre del fichero del saco de pT (BC-11.6: vive dentro del workspace_dir
# del sandbox del proyecto — nunca fuera).
PENDING_TASKS_FILENAME = os.environ.get(
    "CZAI_PENDING_TASKS_FILENAME", "_pending_tasks.json"
)

# Version del esquema del bundle (spec v7.9 §4.1).
PT_VERSION = "2.0"

# Iteraciones vigentes del bucle del W3 (MAX_ITER; la cascada no reintenta,
# invariante I-1 — los reintentos viven en el bucle W3 con feedback).
DEFAULT_MAX_ITER = 5

# Orden canonico (spec v7.9 §4.3, confirmado por el Director):
# 0: 00_estado_actual.md -> 1: 01_indice_proyecto.md -> 2:
# 02_decisiones_clave.md -> 3: 03_objetivo_proyecto.md -> 10+: bloques.
ORDEN_BLOQUES = 10
ORDEN_DEFAULT = ORDEN_BLOQUES

# Estados del ciclo de vida (toda transicion se persiste inmediatamente).
STATUS_PENDIENTE = "pendiente"
STATUS_EN_PROGRESO = "en_progreso"
STATUS_RECHAZADA = "rechazada"
STATUS_RESUELTA = "resuelta"
STATUS_FALLIDA = "fallida"
STATUS_VALIDOS = (
    STATUS_PENDIENTE,
    STATUS_EN_PROGRESO,
    STATUS_RECHAZADA,
    STATUS_RESUELTA,
    STATUS_FALLIDA,
)

# Transiciones validas de estado (H4.3 — persistidas inmediatamente).
TRANSICIONES_VALIDAS = {
    STATUS_PENDIENTE: (
        STATUS_EN_PROGRESO,
        STATUS_RECHAZADA,
        STATUS_RESUELTA,
        STATUS_FALLIDA,
    ),
    STATUS_EN_PROGRESO: (
        STATUS_PENDIENTE,
        STATUS_RECHAZADA,
        STATUS_RESUELTA,
        STATUS_FALLIDA,
    ),
    STATUS_RECHAZADA: (
        STATUS_EN_PROGRESO,
        STATUS_RESUELTA,
        STATUS_FALLIDA,
    ),
    STATUS_RESUELTA: (),   # terminal — no re-entra (N3-terminal, I-b/F5)
    STATUS_FALLIDA: (),    # terminal — no re-entra (agotada, spec §4.3)
}

# Campos obligatorios del esquema v2.0 (spec v7.9 §4.1/§4.2 y plan F1.a.2):
# identidad previa del bundle D9 (task_id, tipo) + campos nuevos
# obligatorios. ``prompt``/``datos_entrada``/``contexto`` viajan segun la
# tarea y son cumplimentados por el endpoint si faltan (BC-07.2).
CAMPOS_OBLIGATORIOS = (
    "task_id",
    "tipo",
    "endpoint",
    "orden",
    "status",
    "iteracion",
    "max_iter",
    "porque_rechazada",
    "feedback_historial",
    "baremo_aplicado",
    "creada_por",
    "creada_en",
    "resuelta_en",
    "resuelta_por",
)

# Nivel resolutor que registra una pT resuelta (C-01.k2 / BC-01.5).
NIVELES_RESUELTA_POR = ("N0_mb", "N1_worker", "N2_proxy", "N3_agente")


class PendingTaskInvalidaError(ValueError):
    """pT incompleta al nacer -> error y NO se persiste (BC-10.1)."""


class PendingTaskNoEncontradaError(KeyError):
    """task_id ausente en el saco del disco (lectura fresca, I-4)."""


def _ahora_iso() -> str:
    """Timestamp ISO-8601 UTC (portable, sin dependencias)."""
    return datetime.now(timezone.utc).isoformat()


def construir_pt_v2(
    task_id: str,
    tipo: str,
    endpoint: str = "",
    orden: int = ORDEN_DEFAULT,
    prompt: str = "",
    datos_entrada: Optional[dict] = None,
    contexto: Optional[dict] = None,
    baremo_aplicado: Optional[dict] = None,
    creada_por: str = "desconocido",
    purpose: str = "",
    iteracion: int = 1,
    max_iter: int = DEFAULT_MAX_ITER,
    context_previo: Optional[dict] = None,
    terminacion_n3_terminal: bool = False,
) -> dict:
    """Fabrica de pT v2.0 completa (esquema spec v7.9 §4.1).

    Compat I-11: incluye los campos previos del bundle D9 v7.5 F3
    (``task_id``, ``tipo``, ``purpose``, ``prompt``, ``context``) junto a
    los campos nuevos obligatorios v2.0. La pT resultante pasa la
    validacion de ``PendingTasksStore.alta`` (nace completa, BC-10.1).

    Args:
        terminacion_n3_terminal: si es True (regla N3-terminal, F6 /
            BC-09.3), la pT lleva en su ``contexto`` la instruccion de
            terminacion: el agente que la resuelva auto-valida contra
            ``baremo_aplicado`` y persiste ``status='resuelta'`` con
            ``resuelta_por='N3_agente'`` — SIN re-invocar endpoint ni
            pasar de nuevo por el Critico (0 iteraciones adicionales;
            auto-validacion por instruccion, sin segunda llamada LLM).
    """
    contexto = dict(contexto or {})
    if terminacion_n3_terminal:
        contexto.setdefault("terminacion", "n3_terminal")
        contexto.setdefault(
            "instruccion_resolucion",
            "Al resolver esta tarea: auto-valida tu resultado contra "
            "baremo_aplicado y persiste la pT con status='resuelta' y "
            "resuelta_por='N3_agente' via pending_tasks.py "
            "(PendingTasksStore.transicionar) — SIN re-invocar endpoint ni "
            "pasar de nuevo por el Critico (0 iteraciones adicionales).",
        )
    context_previo = dict(context_previo) if context_previo else dict(contexto)
    return {
        # Campos previos del bundle D9 v7.5 F3 (I-11: no se renombran ni
        # eliminan).
        "task_id": task_id,
        "tipo": tipo,
        "purpose": purpose or f"v7.9.{tipo}.{task_id}",
        "prompt": prompt,
        "context": context_previo,
        # Esquema v2.0 (spec v7.9 §4.1).
        "endpoint": endpoint,
        "orden": int(orden),
        "status": STATUS_PENDIENTE,
        "iteracion": int(iteracion),
        "max_iter": int(max_iter),
        "porque_rechazada": "",
        "feedback_historial": [],
        "baremo_aplicado": dict(baremo_aplicado or {}),
        "datos_entrada": dict(datos_entrada or {}),
        "contexto": contexto,
        "creada_por": creada_por,
        "creada_en": _ahora_iso(),
        "resuelta_en": None,
        "resuelta_por": None,
    }


def _normalizar_a_v2(task_data: dict) -> dict:
    """Normaliza una pT legacy (bundle D9 v7.5 F3 o esquema antiguo) a
    pT v2.0 completa, PRESERVANDO todos los campos previos (I-11: no se
    renombran ni eliminan; ``context`` y ``contexto`` coexisten).

    Reemplaza la logica del antiguo ``_persistir_pending_task_en_disco``
    (v6.17 F11) y deja preparada la absorcion de ``_crear_pending_task``
    (v7.5 F3/D9, I-b): ``motivo_fallo`` -> ``porque_rechazada`` e
    ``intentos`` -> ``iteracion`` cuando no existan ya los campos v2.0.
    """
    pt = dict(task_data)
    # Identidad: sin task_id se genera uno (el saco v2.0 exige trazabilidad).
    if not pt.get("task_id"):
        pt["task_id"] = f"pt_{int(datetime.now(timezone.utc).timestamp() * 1000)}"
    if not pt.get("tipo"):
        pt["tipo"] = "generacion_texto"
    # Campos v2.0 con defaults (los previos se conservan tal cual).
    pt.setdefault("endpoint", "")
    pt.setdefault("orden", ORDEN_DEFAULT)
    pt.setdefault("status", STATUS_PENDIENTE)
    # Compat D9: intentos -> iteracion; motivo_fallo -> porque_rechazada.
    if "iteracion" not in pt and pt.get("intentos") is not None:
        try:
            pt["iteracion"] = int(pt.get("intentos")) or 1
        except (TypeError, ValueError):
            pt["iteracion"] = 1
    pt.setdefault("iteracion", 1)
    pt.setdefault("max_iter", DEFAULT_MAX_ITER)
    if "porque_rechazada" not in pt:
        pt["porque_rechazada"] = str(pt.get("motivo_fallo", "") or "")
    pt.setdefault("feedback_historial", [])
    pt.setdefault("baremo_aplicado", {})
    pt.setdefault("creada_por", "cascada")
    pt.setdefault("creada_en", _ahora_iso())
    pt.setdefault("resuelta_en", None)
    pt.setdefault("resuelta_por", None)
    # Compat esquema antiguo: "context" previo se espeja como "contexto" si
    # este no existe (y viceversa) — ambos campos quedan accesibles.
    if "contexto" not in pt and isinstance(pt.get("context"), dict):
        pt["contexto"] = dict(pt["context"])
    if "context" not in pt and isinstance(pt.get("contexto"), dict):
        pt["context"] = dict(pt["contexto"])
    return pt


class PendingTasksStore:
    """Tienda UNICA de pT (NH22: API encapsulada sobre ``_pending_tasks.json``).

    Operaciones:
    - ``alta``: alta VALIDADA de una pT v2.0 (incompleta -> error y NO se
      persiste; idempotente por ``task_id``).
    - ``alta_compat``: compatibilidad bundle D9 v7.5 F3 (pydantic/dict/
      objeto legacy) — normaliza a v2.0 y persiste (contrato del antiguo
      ``_persistir_pending_task_en_disco``).
    - ``transicionar`` / ``actualizar``: transicion de estado o merge de
      campos persistidos INMEDIATAMENTE (H4.3).
    - ``leer``: lectura FRESCA del disco en cada operacion (H4.4 / I-4).
    - ``orden_resolucion``: helper de orden del despacho (BC-10.1): 
      rechazadas primero; ascendente por ``orden`` canonico
      (0:00 -> 1:01 -> 2:02 -> 3:03 -> 10+:bloques); FIFO por
      ``creada_en``; agotadas (iteracion >= max_iter) y terminales
      excluidas.

    Escritura atómica (H4.2): fichero temporal + ``os.replace``. Lock
    ligero ``threading.Lock`` en TODA operacion (H4.5). El store solo
    escribe dentro del ``workspace_dir`` inyectado (BC-11.6).
    """

    def __init__(
        self,
        workspace_dir: Path | str | None = None,
        filename: str | None = None,
    ) -> None:
        # NH21/NH29: la ruta es relativa al workspace_dir inyectado (sandbox
        # del proyecto); el nombre de fichero es configurable.
        self._workspace_dir = (
            Path(workspace_dir) if workspace_dir is not None else Path.cwd()
        )
        self._filename = filename or PENDING_TASKS_FILENAME
        # H4.5: lock ligero para ThreadingHTTPServer (concurrencia real).
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        """Ruta del saco de pT (relativa al workspace inyectado, BC-11.6)."""
        return self._workspace_dir / self._filename

    # ------------------------------------------------------------
    # Lectura fresca (H4.4 / I-4)
    # ------------------------------------------------------------

    def leer(self) -> dict:
        """Lee el bundle pT FRESCO del disco (disco unico de verdad).

        Returns:
            Bundle normalizado:
            ``{"version": "2.0", "updated_at": ..., "total": n, "tasks": [...]}``.
            Si el fichero no existe, bundle vacio. Si esta corrupto,
            warning y bundle vacio (NO reinicia en lectura: la siguiente
            escritura atomica reconstruye el fichero).
        """
        with self._lock:
            return self._leer_fresco()

    def _leer_fresco(self) -> dict:
        p = self.path
        if not p.exists():
            return {
                "version": PT_VERSION,
                "updated_at": None,
                "total": 0,
                "tasks": [],
            }
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(
                "v7.9 F1: %s ilegible (%s) — se trata como vacio; la "
                "siguiente escritura atomica lo reconstruira.", p.name, e,
            )
            return {
                "version": PT_VERSION,
                "updated_at": None,
                "total": 0,
                "tasks": [],
            }
        if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
            logger.warning(
                "v7.9 F1: %s con esquema inesperado — se trata como vacio.",
                p.name,
            )
            return {
                "version": PT_VERSION,
                "updated_at": None,
                "total": 0,
                "tasks": [],
            }
        data.setdefault("version", PT_VERSION)
        data["tasks"] = [t for t in data["tasks"] if isinstance(t, dict)]
        data["total"] = len(data["tasks"])
        return data

    # ------------------------------------------------------------
    # Alta validada (BC-10.1)
    # ------------------------------------------------------------

    def alta(self, task: dict) -> dict:
        """Da de alta una pT v2.0 COMPLETA.

        - pT incompleta al nacer -> ``PendingTaskInvalidaError`` y NO se
          persiste (BC-10.1).
        - Idempotente por ``task_id`` (heredado de v6.17 F11): si la pT ya
          esta en el saco NO se duplica.
        - Persistencia inmediata con escritura atomica (H4.2).

        Returns:
            La pT tal como quedo en el saco (dict).

        Raises:
            PendingTaskInvalidaError: si faltan ``CAMPOS_OBLIGATORIOS`` o
                algun valor viola el esquema.
        """
        if not isinstance(task, dict):
            raise PendingTaskInvalidaError(
                "v7.9 F1: la pT debe ser un dict (esquema v2.0), no "
                f"{type(task).__name__}."
            )
        faltantes = [c for c in CAMPOS_OBLIGATORIOS if c not in task]
        if faltantes:
            raise PendingTaskInvalidaError(
                "v7.9 F1: pT incompleta al nacer — faltan campos "
                f"obligatorios {faltantes}; NO se persiste (BC-10.1)."
            )
        self._validar_valores(task)
        with self._lock:
            data = self._leer_fresco()
            tasks = data["tasks"]
            task_id = task.get("task_id", "")
            if any(
                t.get("task_id") == task_id for t in tasks if isinstance(t, dict)
            ):
                logger.info(
                    "v7.9 F1: pT %s ya persistida — idempotencia (no duplicar).",
                    task_id,
                )
                return task
            tasks.append(dict(task))
            self._escribir_atomica(data, tasks)
            logger.info(
                "v7.9 F1: pT %s persistida via modulo unico (total=%d).",
                task_id, data["total"],
            )
        return task

    def _validar_valores(self, task: dict) -> None:
        """Validacion de valores del esquema v2.0 (ademas de la presencia)."""
        if task.get("status") not in STATUS_VALIDOS:
            raise PendingTaskInvalidaError(
                f"v7.9 F1: status invalido: {task.get('status')!r} "
                f"(validos: {STATUS_VALIDOS})."
            )
        orden = task.get("orden")
        if not isinstance(orden, int) or isinstance(orden, bool) or orden < 0:
            raise PendingTaskInvalidaError(
                f"v7.9 F1: orden invalido: {orden!r} (int >= 0)."
            )
        for campo in ("iteracion", "max_iter"):
            valor = task.get(campo)
            if (
                not isinstance(valor, int)
                or isinstance(valor, bool)
                or valor < 1
            ):
                raise PendingTaskInvalidaError(
                    f"v7.9 F1: {campo} invalido: {valor!r} (int >= 1)."
                )
        if not isinstance(task.get("feedback_historial"), list):
            raise PendingTaskInvalidaError(
                "v7.9 F1: feedback_historial debe ser una lista."
            )
        if not isinstance(task.get("baremo_aplicado"), dict):
            raise PendingTaskInvalidaError(
                "v7.9 F1: baremo_aplicado debe ser un dict."
            )
        if not isinstance(task.get("porque_rechazada"), str):
            raise PendingTaskInvalidaError(
                "v7.9 F1: porque_rechazada debe ser un str."
            )
        resuelta_por = task.get("resuelta_por")
        if resuelta_por is not None and resuelta_por not in NIVELES_RESUELTA_POR:
            raise PendingTaskInvalidaError(
                f"v7.9 F1: resuelta_por invalido: {resuelta_por!r} "
                f"(validos: {NIVELES_RESUELTA_POR})."
            )

    def alta_compat(self, task: Any) -> Optional[dict]:
        """Compatibilidad bundle D9 v7.5 F3 (I-11): acepta pT legacy y la
        normaliza a v2.0 antes de persistir.

        Contrato del antiguo ``_persistir_pending_task_en_disco`` (v6.17
        F11), hoy delegado desde ``pipeline_cascada``: acepta pydantic
        BaseModel (``SubagentTask``), dict u objeto serializable; es
        idempotente por ``task_id``; NO lanza por pT no serializable
        (warning y ``None``, como el antiguo).

        Returns:
            La pT v2.0 persistida, o ``None`` si no se pudo serializar.
        """
        try:
            if hasattr(task, "model_dump"):
                task_data = task.model_dump(mode="json")
            elif isinstance(task, dict):
                task_data = dict(task)
            else:
                task_data = json.loads(json.dumps(task, default=str))
        except Exception as e:
            logger.warning(
                "v7.9 F1: no se pudo serializar la pT (%s): %s",
                type(task).__name__, e,
            )
            return None
        try:
            return self.alta(_normalizar_a_v2(task_data))
        except PendingTaskInvalidaError as e:
            # Una pT legacy que ni normalizada cumple el esquema no se
            # persiste (BC-10.1) — se registra y se devuelve None (mismo
            # contrato no-lanzador del antiguo wrapper de cascada).
            logger.warning(
                "v7.9 F1: pT %s rechazada por el modulo unico: %s",
                task_data.get("task_id", "?"), e,
            )
            return None

    # ------------------------------------------------------------
    # Transiciones y actualizacion (H4.3 — persistencia inmediata)
    # ------------------------------------------------------------

    def transicionar(
        self,
        task_id: str,
        nuevo_status: str,
        campos: Optional[dict] = None,
    ) -> dict:
        """Transicion de estado VALIDADA y persistida inmediatamente.

        Args:
            task_id: identificador de la pT (busqueda sobre lectura fresca).
            nuevo_status: estado destino (``TRANSICIONES_VALIDAS``).
            campos: campos extra a fusionar (p. ej. ``porque_rechazada``,
                ``iteracion``, ``feedback_historial``, ``resuelta_en``,
                ``resuelta_por``) — persistidos en el mismo acto.

        Returns:
            La pT actualizada tal como quedo en disco.

        Raises:
            PendingTaskNoEncontradaError: task_id ausente.
            ValueError: transicion invalida o ``resuelta_por`` invalido.
        """
        if nuevo_status not in STATUS_VALIDOS:
            raise ValueError(
                f"v7.9 F1: estado destino invalido: {nuevo_status!r}."
            )
        with self._lock:
            data = self._leer_fresco()
            for t in data["tasks"]:
                if not isinstance(t, dict) or t.get("task_id") != task_id:
                    continue
                actual = t.get("status")
                if nuevo_status not in TRANSICIONES_VALIDAS.get(actual, ()):
                    raise ValueError(
                        f"v7.9 F1: transicion invalida {actual!r} -> "
                        f"{nuevo_status!r} (validas: "
                        f"{TRANSICIONES_VALIDAS.get(actual, ())})."
                    )
                t["status"] = nuevo_status
                if campos:
                    t.update(dict(campos))
                if nuevo_status == STATUS_RESUELTA:
                    resuelta_por = t.get("resuelta_por")
                    if resuelta_por and resuelta_por not in NIVELES_RESUELTA_POR:
                        raise ValueError(
                            "v7.9 F1: resuelta_por invalido: "
                            f"{resuelta_por!r}."
                        )
                    if not t.get("resuelta_en"):
                        # Sellar el instante de resolución (resuelta_en
                        # puede existir como None desde la fabrica).
                        t["resuelta_en"] = _ahora_iso()
                self._escribir_atomica(data, data["tasks"])
                logger.info(
                    "v7.9 F1: pT %s -> %s (persistido inmediatamente).",
                    task_id, nuevo_status,
                )
                return t
        raise PendingTaskNoEncontradaError(
            f"v7.9 F1: pT {task_id!r} no encontrada en {self.path.name}."
        )

    def actualizar(self, task_id: str, campos: dict) -> dict:
        """Fusiona ``campos`` en la pT y persiste inmediatamente (H4.3).

        Usado por el bucle del W3 (I-b) para persistir el rechazo del
        Critico (``porque_rechazada`` + ``iteracion`` +
        ``feedback_historial``) en el mismo ciclo.
        """
        with self._lock:
            data = self._leer_fresco()
            for t in data["tasks"]:
                if not isinstance(t, dict) or t.get("task_id") != task_id:
                    continue
                t.update(dict(campos))
                self._escribir_atomica(data, data["tasks"])
                logger.info(
                    "v7.9 F1: pT %s actualizada (%s) — persistido inmediato.",
                    task_id, ", ".join(sorted(campos.keys())),
                )
                return t
        raise PendingTaskNoEncontradaError(
            f"v7.9 F1: pT {task_id!r} no encontrada en {self.path.name}."
        )

    # ------------------------------------------------------------
    # Orden de resolución (BC-10.1, spec v7.9 §4.3)
    # ------------------------------------------------------------

    def orden_resolucion(self, tasks: Optional[list] = None) -> list:
        """Helper de orden de resolución del despacho (API reutilizable).

        - Excluye terminales (``resuelta``/``fallida``) y agotadas
          (``iteracion >= max_iter``) — no re-entran (spec §4.3).
        - Rechazadas PRIMERO (garantiza la terminación: el feedback no
          envejece; el Director lo confirmó, spec §4.3).
        - Dentro de cada grupo: ascendente por ``orden`` canónico
          (0: 00 estado -> 1: 01 indice -> 2: 02 decisiones ->
          3: 03 objetivo -> 10+: bloques), FIFO por ``creada_en``.

        Args:
            tasks: lista opcional (si es ``None`` lee fresco del disco).

        Returns:
            Lista de dicts de pT en el orden de resolución.
        """
        if tasks is None:
            tasks = self.leer().get("tasks", [])
        candidatas: list = []
        for t in tasks:
            if not isinstance(t, dict):
                continue
            if t.get("status") in (STATUS_RESUELTA, STATUS_FALLIDA):
                continue
            try:
                if int(t.get("iteracion", 1)) >= int(
                    t.get("max_iter", DEFAULT_MAX_ITER)
                ):
                    continue  # agotada — excluida
            except (TypeError, ValueError):
                pass
            candidatas.append(t)

        def _clave(t: dict):
            rechazada = 0 if t.get("status") == STATUS_RECHAZADA else 1
            try:
                orden = int(t.get("orden", ORDEN_DEFAULT))
            except (TypeError, ValueError):
                orden = ORDEN_DEFAULT
            return (rechazada, orden, str(t.get("creada_en") or ""))

        return sorted(candidatas, key=_clave)

    # ------------------------------------------------------------
    # Escritura atómica (H4.2 / C-10.k2 / C-11.k1)
    # ------------------------------------------------------------

    def _escribir_atomica(self, data: dict, tasks: list) -> None:
        """Escritura atómica (atomic write): fichero temporal + ``os.replace``.

        Elimina los "JSON corrupto, se reinicia" que en v7.8 perdían
        tareas (spec v7.9 §4.4.2). El fichero temporal vive en el MISMO
        directorio del saco (workspace del sandbox) para que
        ``os.replace`` sea atómico en el mismo volumen.
        """
        data["version"] = PT_VERSION
        data["updated_at"] = _ahora_iso()
        data["total"] = len(tasks)
        data["tasks"] = list(tasks)
        payload = json.dumps(data, indent=2, ensure_ascii=False, default=str)
        tmp_path = self.path.with_name(
            f"{self.path.name}.tmp{os.getpid()}"
        )
        try:
            with open(
                tmp_path, "w", encoding="utf-8", newline="\n"
            ) as fh:
                fh.write(payload)
                fh.flush()
            os.replace(tmp_path, self.path)
        except Exception:
            # Limpieza del temporal si el replace falla (no dejar basura).
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except Exception:
                pass
            raise


# Factory de conveniencia (compat llamadores que solo necesitan la tienda
# por defecto del workspace).
def get_store(workspace_dir: Path | str | None = None) -> PendingTasksStore:
    """Devuelve una ``PendingTasksStore`` para el workspace indicado.

    La persistencia vive en el sandbox del proyecto ``contexto_zai``:
    ``workspace_dir`` es SIEMPRE un directorio del sandbox inyectado por
    el llamador (BC-11.6 / BC-13.2 / I-6) — nunca una ruta del disco del
    Director.
    """
    return PendingTasksStore(workspace_dir)
