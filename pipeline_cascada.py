"""contexto_zai/pipeline_cascada.py -- Cascada de acceso al LLM (v7.0 modularizado).

v7.5 D2 (C-02): Esta cascada es SÓLO acceso al LLM (N1→N2→N3). No crea ni
persiste pending tasks — esa responsabilidad es del W3
(``pipeline_w3.CicloW3._crear_pending_task``). La cascada proporciona LLM;
el W3 gestiona las tareas, itera hasta 5 veces, y si no completa, crea
la pending task con bundle completo (D9).

Contiene:
- ``CascadaAccesoLLM`` (v6.15 F3-F5) — clase que ejecuta la cascada
  3 niveles por bloque (N1 Worker Bun → N2 Proxy Z.ai → N3 subagentes
  del agente CZAI).
- 7 funciones módulo-nivel (migradas como ``@staticmethod`` de
  ``EnriquecimientoOrquestador`` en v6.x):
    * ``_proxy_zai_disponible`` (v6.2)
    * ``_arrancar_worker_y_esperar`` (v6.12)
    * ``_persistir_pending_task_en_disco`` (v6.17 F11)
    * ``_post_bloque`` (v6.16 F8)
    * ``_actualizar_estado_daemon`` (v6.17 F5 → v6.19 F6)
    * ``_escribir_artefactos_bloque`` (v6.20 F1)
    * ``_enriquecer_con_proxy_zai`` (v6.13 F5)

El atributo de clase ``_ultimo_error_proxy_429`` vive ahora en
``CascadaAccesoLLM`` (antes en ``EnriquecimientoOrquestador``). Lo
gestionan ``_nivel2_proxy_zai``, ``_procesar_bloque_nivel2``,
``_enriquecer_con_proxy_zai`` y ``_llamar_cascada_llm`` (este último
se mudó a ``pipeline_w3``).

No cambia el grafo de flujo interno: solo mueve código.

v7.0 F2 — Abstracción de plataforma:
- ``CascadaAccesoLLM.__init__`` recibe ``llm: PlatformLLM = None`` por
  constructor. Si no se inyecta, se usa ``ZaiLLM()`` (default Zai).
- ``_proxy_zai_disponible`` delega en ``PlatformLLM.is_available()``.
- ``_enriquecer_con_proxy_zai`` recibe ``llm: PlatformLLM = None`` y
  usa ``llm.call()`` en vez de ``urllib`` directo. El modelo
  ``"glm-4-plus"`` hardcoded se reemplaza por
  ``llm.get_default_model_heavy()``.
"""

from __future__ import annotations

import logging
import os as _os
import time
import json
from pathlib import Path
from typing import Optional

# v7.0 F2: import tipado de la ABC (no se instancia directamente).
from contexto_zai.platforms.interfaces import PlatformLLM  # noqa: F401

from contexto_zai.pipeline_auditoria import AuditorWorkspace, ProgressMonitor

logger = logging.getLogger(__name__)


# ============================================================
# v6.2 / v6.12 / v6.17 F11 / v6.16 F8 / v6.20 F1 —
# Funciones módulo-nivel migradas de EnriquecimientoOrquestador
# ============================================================

def _proxy_zai_disponible(llm: Optional[PlatformLLM] = None) -> bool:
    """v6.2: Hace un ping mínimo al proxy Zai. Devuelve True si responde 200.

    v7.0 F2: delega en ``PlatformLLM.is_available()``. Si ``llm`` es
    ``None``, se construye un ``ZaiLLM()`` por defecto. El
    comportamiento es idéntico al de v6.2 (ping con ``max_tokens=3`` al
    proxy APA, devolver True solo si HTTP 200).

    Args:
        llm: Implementación ``PlatformLLM`` opcional. Si es ``None``,
            se usa ``ZaiLLM()`` (default Zai).
    """
    try:
        if llm is None:
            # Lazy import para evitar dependencia circular en tiempo de
            # carga del módulo (ZaiLLM importa platforms.interfaces que
            # importa typing, no problema en runtime).
            from contexto_zai.platforms.zai.zai_llm import ZaiLLM
            llm = ZaiLLM()
        return llm.is_available()
    except Exception as e:
        logger.info("v6.2 _proxy_zai_disponible(): error %s", e)
        return False


def _arrancar_worker_y_esperar(
    workspace_dir: Path | str,
    timeout: Optional[int] = None,
) -> bool:
    """v6.12: Arranca el Worker Bun y monitorea progreso con ProgressMonitor.

    v6.12 F2: Reemplaza el timeout fijo por monitoreo de progreso.
    El Worker Bun arranca en background (no bloqueante) y
    ProgressMonitor comprueba cada intervalo si hay progreso
    (mas bloques completos). Si no progresa en 2 intervalos
    seguidos, se declara que cayo y se devuelve False.

    v6.8.2 F2: verifica si el puerto 8090 ya está en uso antes
    de intentar arrancar otro Worker Bun.

    Args:
        workspace_dir: Directorio del workspace.
        timeout: Ignorado en v6.12 (se usa ProgressMonitor).

    Returns:
        True si el Worker Bun completo todos los bloques.
        False si no progresa o falla.
    """
    import subprocess
    import socket as _socket
    try:
        from contexto_zai.config import WORKER_BUN_DIR
    except ImportError:
        logger.warning("v6.12: no se pudo importar WORKER_BUN_DIR, fallback desactivado")
        return False
    if not Path(WORKER_BUN_DIR).exists():
        logger.warning("v6.12: WORKER_BUN_DIR no existe: %s", WORKER_BUN_DIR)
        return False

    # v6.8.2 F2: verificar si el puerto 8090 ya está en uso
    WORKER_BUN_PORT = 8090
    puerto_en_uso = False
    try:
        sock = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        sock.settimeout(1)
        result_sock = sock.connect_ex(("localhost", WORKER_BUN_PORT))
        sock.close()
        puerto_en_uso = (result_sock == 0)
    except Exception:
        puerto_en_uso = False

    if puerto_en_uso:
        logger.info("v6.12: puerto %d en uso — Worker Bun ya corriendo, monitoreando progreso",
                   WORKER_BUN_PORT)
        # v6.12 F2: usar ProgressMonitor en vez de sleep fijo
        return ProgressMonitor.esperar_y_verificar(workspace_dir)

    # v6.12 F2: arrancar Worker Bun en background (no bloqueante)
    env = {**_os.environ, "CZAI_WORKSPACE_DIR": str(workspace_dir)}
    try:
        proc = subprocess.Popen(
            ["bun", "run", "cli.ts", "run"],
            cwd=WORKER_BUN_DIR,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        logger.info("v6.12: Worker Bun arrancado en background (PID %d). Monitoreando progreso...", proc.pid)

        # v6.12 F2: ProgressMonitor decide si hay progreso
        todo_completo = ProgressMonitor.esperar_y_verificar(workspace_dir)

        # Si el proceso sigue corriendo, dejarlo (puede seguir procesando)
        if proc.poll() is None:
            logger.info("v6.12: Worker Bun sigue corriendo en background.")

        return todo_completo

    except FileNotFoundError:
        logger.warning("v6.12: 'bun' no está en PATH. Fallback desactivado.")
        return False
    except Exception as e:
        logger.warning("v6.12: Error arrancando Worker Bun: %s", e)
        return False


def _persistir_pending_task_en_disco(
    workspace_dir: Path | str, task,
) -> None:
    """v7.9 F1.a (C-11): delegada en el módulo único ``pending_tasks.py``.

    La lógica de persistencia de pT vive SOLO en
    ``PendingTasksStore`` (validación de pT completa al nacer, escritura
    atómica tmp + ``os.replace``, lock ligero ``threading.Lock``,
    idempotencia por ``task_id`` — garantías H4 del spec v7.9 §4.4). Este
    wrapper de compatibilidad conserva la firma v6.17 F11 para los
    llamadores existentes (``_post_bloque``, ``pipeline_d7``,
    ``pipeline_w3``, ``pipeline.py``). Absorción declarada por el plan
    v7.9 F1.a (zona quirúrgica ``pipeline_cascada.py:170``).
    """
    from contexto_zai.pending_tasks import PendingTasksStore
    PendingTasksStore(workspace_dir).alta_compat(task)


def _post_bloque(
    workspace_dir: Path | str,
    bloque,
    resultado: bool,
    cascada: "CascadaAccesoLLM",
) -> None:
    """v6.16 F8 (propuesta del Director): encapsula tareas post-bloque.

    Ejecuta la secuencia de pasos que siempre son los mismos tras
    procesar un bloque:

    1. Escribir checkpoint (``_cascada_checkpoint.json``) — refresca el
       estado físico real.
    2. Si el bloque cayó a Nivel 3 (``resultado == False``) → persistir
       pending_task en ``_pending_tasks.json`` (idempotente por block_id)
       vía ``_persistir_pending_task_en_disco`` (F11).
    3. Actualizar ``_processed_blocks.json`` (marcar completed o pending)
       vía ``AuditorWorkspace.sincronizar_registro``.
    4. Actualizar ``_pending_blocks.json`` (quitar el bloque de pendientes
       si se completó).

    Es **stateless** (criterio del Actuador: función, no clase): toma el
    estado actual y lo persiste. No preserva nada entre llamadas. Vive
    como función módulo-nivel de ``pipeline_cascada`` por encapsulación,
    pero su contrato es funcional.

    Args:
        workspace_dir: Directorio del workspace.
        bloque: ThematicBlock que se acaba de procesar.
        resultado: True si el bloque quedó completo; False si cayó a
            Nivel 3 (pending_task publicada en ``cascada._pending_tasks``).
        cascada: Instancia de ``CascadaAccesoLLM`` con los métodos
            ``_escribir_checkpoint`` y ``_pending_tasks``.
    """
    import json as _json
    ws = Path(workspace_dir)
    filename = getattr(bloque, "filename", str(bloque))
    block_id = filename.replace(".md", "")

    # 1. Escribir checkpoint.
    if cascada is not None and hasattr(cascada, "_escribir_checkpoint"):
        try:
            cascada._escribir_checkpoint()
        except Exception as e:
            logger.warning("v6.16 F8: _escribir_checkpoint falló: %s", e)

    # 2. Si el bloque cayó a Nivel 3 → persistir pending_task (idempotente).
    #    v6.17 F11: usar la función única _persistir_pending_task_en_disco.
    if not resultado and cascada is not None:
        pending_path = ws / "_pending_tasks.json"
        ya_persistida = False
        try:
            if pending_path.exists():
                data = _json.loads(pending_path.read_text(encoding="utf-8"))
                tasks = data.get("tasks", []) if isinstance(data, dict) else []
                # Idempotencia: buscar por task_id == "enriquecer_{block_id}"
                # o por context.filename == filename.
                for t in tasks:
                    if not isinstance(t, dict):
                        continue
                    if t.get("task_id") == f"enriquecer_{block_id}":
                        ya_persistida = True
                        break
                    ctx = t.get("context") or {}
                    if isinstance(ctx, dict) and ctx.get("filename") == filename:
                        ya_persistida = True
                        break
        except Exception as e:
            logger.warning(
                "v6.16 F8: leer _pending_tasks.json para idempotencia falló: %s", e
            )
        if not ya_persistida:
            # Buscar la task en cascada._pending_tasks para este bloque.
            pending_tasks = getattr(cascada, "_pending_tasks", []) or []
            for task in pending_tasks:
                task_id = getattr(task, "task_id", "")
                ctx = getattr(task, "context", {}) or {}
                if task_id == f"enriquecer_{block_id}" or ctx.get("filename") == filename:
                    try:
                        _persistir_pending_task_en_disco(
                            workspace_dir=workspace_dir, task=task
                        )
                    except Exception as e:
                        logger.warning(
                            "v6.16 F8: _persistir_pending_task_en_disco falló: %s", e
                        )
                    break

    # 3. Actualizar _processed_blocks.json (marcar completed o pending).
    #    ``sincronizar_registro`` ya hace esto en bloque (recorre todos los
    #    bloque_*.md), pero lo invocamos aquí para que el estado refleje
    #    este bloque específico justo después de procesarse.
    try:
        AuditorWorkspace.sincronizar_registro(workspace_dir)
    except Exception as e:
        logger.warning("v6.16 F8: sincronizar_registro falló: %s", e)

    # 4. Actualizar _pending_blocks.json (quitar el bloque de pendientes
    #    si se completó). Si no se completó, la entrada ya existe (la
    #    creó RecoveryCycle o _integrar_documento) y se deja.
    if resultado:
        pending_blocks_path = ws / "_pending_blocks.json"
        try:
            if pending_blocks_path.exists():
                data = _json.loads(pending_blocks_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("blocks"), list):
                    antes = len(data["blocks"])
                    data["blocks"] = [
                        b for b in data["blocks"]
                        if not (isinstance(b, dict) and b.get("block_id") == block_id)
                    ]
                    if len(data["blocks"]) < antes:
                        pending_blocks_path.write_text(
                            _json.dumps(data, indent=2, ensure_ascii=False),
                            encoding="utf-8",
                        )
                        logger.info(
                            "v6.16 F8: %s quitado de _pending_blocks.json "
                            "(completado).", filename,
                        )
        except Exception as e:
            logger.warning(
                "v6.16 F8: actualizar _pending_blocks.json falló: %s", e
            )

    # 5. v6.17 F5 (criterio 4): actualizar _daemon_status.json.
    #    El daemon lee el estado del workspace y escribe progreso para
    #    que el agente CZAI lo incluya en la frase de control.
    try:
        _actualizar_estado_daemon(
            workspace_dir=workspace_dir,
            tarea_actual=block_id,
        )
    except Exception as e:
        logger.warning("v6.17 F5: actualizar_estado_daemon falló: %s", e)


def _actualizar_estado_daemon(
    workspace_dir: Path | str,
    status: str = "running",
    tarea_actual: str = "",
) -> None:
    """v6.17 F5 → v6.19 F6: escribe ``_daemon_status.json`` en el workspace.

    v6.19 F6 (autonomía): añade estado ``waiting_for_agent`` para cuando
    el daemon publica pending_tasks de Nivel 3. También corrige el bug
    donde ``status=running`` se mantenía aunque todos los bloques estuvieran
    completos: si ``pendientes == 0`` y ``completados == total``, el
    status se cambia automáticamente a ``done``.

    Cuenta bloques completos/pendientes con
    ``_W3._descubrir_bloques_incompletos()`` (F1) y escribe el estado del
    daemon en ``_daemon_status.json``:

    .. code-block:: json

        {
          "status": "running|idle|done|waiting_for_agent",
          "total_bloques": 50,
          "completados": 23,
          "pendientes": 27,
          "tarea_actual": "bloque_24",
          "timestamp": 1234567890
        }

    El agente CZAI lee ``_daemon_status.json`` antes de responder al
    Director e incluye el estado en la frase de control. Si el daemon
    no está haciendo nada (status=idle), lo dice. Cuando termina
    (status=done), lo dice.

    Args:
        workspace_dir: Directorio del workspace.
        status: ``running``, ``idle`` o ``done``.
        tarea_actual: ``block_id`` del bloque en proceso (o vacío si idle).
    """
    import json as _json_d
    import time as _time_d
    ws = Path(workspace_dir)
    if not ws.exists():
        return
    try:
        total = len(list(ws.glob("bloque_*.md")))
        # Lazy import para evitar dependencia circular (pipeline_w3 importa
        # pipeline_cascada en runtime).
        from contexto_zai.pipeline_w3 import CicloW3 as _W3
        incompletos = _W3._descubrir_bloques_incompletos(workspace_dir)
        pendientes = len(incompletos)
        completados = max(0, total - pendientes)
    except Exception as e:
        logger.warning("v6.17 F5: contar bloques falló: %s", e)
        total = completados = pendientes = 0
    # v6.19 F6 (bug fix): si status=running pero todos los bloques están
    # completos (pendientes=0, completados=total), cambiar a done.
    # Evita el bug donde _daemon_status.json decía "running" cuando el
    # proceso ya había terminado.
    if status == "running" and total > 0 and pendientes == 0:
        status = "done"
        logger.info(
            "v6.19 F6 (bug fix): status running→done (todos los bloques completos)"
        )
    status_path = ws / "_daemon_status.json"
    payload = {
        "status": status,
        "total_bloques": total,
        "completados": completados,
        "pendientes": pendientes,
        "tarea_actual": tarea_actual,
        "timestamp": int(_time_d.time()),
    }
    try:
        status_path.write_text(
            _json_d.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception as e:
        logger.warning("v6.17 F5: escribir _daemon_status.json falló: %s", e)


def _escribir_artefactos_bloque(
    workspace_dir: Path | str,
    bloque,
    respuesta: dict,
) -> None:
    """v6.20 F1: Escribe los 4 artefactos del bloque tras validar con el Crítico."""
    ws = Path(workspace_dir)
    bloque_path = ws / bloque.filename

    # Leer contenido original
    original = ""
    if bloque_path.exists():
        content = bloque_path.read_text(encoding="utf-8", errors="ignore")
        if content.startswith("RESUMEN:"):
            parts = content.split("\n\n---\n\n", 1)
            original = parts[1] if len(parts) > 1 else content
        else:
            original = content

    # Escribir RESUMEN al inicio
    resumen = respuesta.get("resumen", "").strip()
    nombre = respuesta.get("nombre", "").strip()
    decisiones = respuesta.get("decisiones", [])
    temas = respuesta.get("temas", [])

    bloque_path.write_text(
        f"RESUMEN: {resumen}\n\n---\n\n{original}",
        encoding="utf-8",
    )

    # Escribir archivos auxiliares
    responses_dir = ws / "_responses"
    responses_dir.mkdir(exist_ok=True)
    block_id = bloque.filename.replace(".md", "")

    (responses_dir / f"{block_id}_nombre.txt").write_text(nombre, encoding="utf-8")

    decisiones_text = "\n".join(
        str(d) if isinstance(d, str) else str(d)
        for d in (decisiones if isinstance(decisiones, list) else [decisiones])
    )
    (responses_dir / f"{block_id}_decisiones.txt").write_text(decisiones_text, encoding="utf-8")

    temas_text = "\n".join(
        str(t) if isinstance(t, str) else str(t)
        for t in (temas if isinstance(temas, list) else [temas])
    )
    (responses_dir / f"{block_id}_temas.txt").write_text(temas_text, encoding="utf-8")


def _enriquecer_con_proxy_zai(
    bloque,
    workspace_dir: Path | str,
    llm: Optional[PlatformLLM] = None,
) -> bool:
    """v6.13 F5: Nivel 2 del arnés - enriquecer un bloque con W1+W2+W3 fusionados en 1 llamada.

    Lee el bloque, llama al proxy Z.ai con el prompt fusionado W1+W2+W3,
    y escribe los 4 artefactos (RESUMEN + 3 archivos) a partir de una sola
    respuesta JSON.

    v6.13 C10: Si el RESUMEN no cumple el formato rígido (600-900, 4 oraciones,
    sin etiquetas), reintenta hasta MAX_ITER_W3=5 con feedback al LLM.

    v7.0 F2: el modelo ``"glm-4-plus"`` hardcoded se reemplaza por
    ``llm.get_default_model_heavy()``. La llamada HTTP se delega en
    ``llm.call()`` (en vez de ``urllib`` directo). ``llm`` se inyecta
    por parámetro; si es ``None``, se construye ``ZaiLLM()`` (default
    Zai). El timeout se pasa como ``PROXY_LLM_TIMEOUT * 6`` (60s) para
    preservar el comportamiento del v6.13.

    Args:
        bloque: ThematicBlock con filename.
        workspace_dir: Directorio del workspace.
        llm: Implementación ``PlatformLLM`` opcional. Si es ``None``,
            se construye ``ZaiLLM()`` (default Zai).

    Returns:
        True si el bloque se completo, False si fallo.
    """
    import json as _json
    import urllib.error as _ue
    import hashlib as _hashlib

    ws = Path(workspace_dir)
    filename = bloque.filename
    block_id = filename.replace(".md", "")
    bloque_path = ws / filename
    responses_dir = ws / "_responses"
    cache_dir = responses_dir / "cache"

    if not bloque_path.exists():
        logger.warning("v6.13 Nivel 2: bloque %s no existe.", filename)
        return False

    responses_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    bloque_content = bloque_path.read_text(encoding="utf-8")
    if len(bloque_content) < 100:
        logger.warning("v6.13 Nivel 2: bloque %s demasiado corto.", filename)
        return False

    max_chars = 50000
    if len(bloque_content) > max_chars:
        bloque_content = bloque_content[:max_chars] + "\n...(contenido truncado)..."

    # v7.0 F2: resolver el LLM a usar. Default ZaiLLM() si no se inyecta.
    if llm is None:
        try:
            from contexto_zai.platforms.zai.zai_llm import ZaiLLM
            llm = ZaiLLM()
        except Exception as e:
            logger.warning("v7.0 F2: no se pudo construir ZaiLLM default: %s", e)
            return False

    # v7.0 F2: PROXY_LLM_TIMEOUT reemplaza PROXY_ZAI_TIMEOUT (alias deprecated
    # en config.py que apunta al mismo valor 10). El timeout efectivo de la
    # llamada es PROXY_LLM_TIMEOUT * 6 (60s) para no cortar respuestas largas.
    try:
        from contexto_zai.config import PROXY_LLM_TIMEOUT
    except ImportError:
        # Fallback: alias deprecated (backward-compat).
        try:
            from contexto_zai.config import PROXY_ZAI_TIMEOUT as PROXY_LLM_TIMEOUT
        except ImportError:
            logger.warning("v6.13 Nivel 2: no se pudo importar config del proxy.")
            return False

    # v6.13 F5: Prompt fusionado W1+W2+W3
    # Lazy import para evitar dependencia circular (pipeline_w3 importa
    # pipeline_cascada en runtime).
    from contexto_zai.pipeline_w3 import PROMPT_FUSIONADO_W1W2W3
    prompt = PROMPT_FUSIONADO_W1W2W3.format(bloque_content=bloque_content)

    # v6.16 F7 (criterio 40): el hash de caché incluye la versión del
    # pipeline. Si la versión cambia, el hash cambia y la caché se
    # invalida, forzando re-generación de RESUMEN+artefactos con el
    # prompt vigente.
    try:
        from contexto_zai.config import PIPELINE_VERSION
        prompt_hash = _hashlib.sha256(
            (prompt + PIPELINE_VERSION).encode("utf-8")
        ).hexdigest()
    except ImportError:
        # Fallback: sin PIPELINE_VERSION, hash solo del prompt.
        prompt_hash = _hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    cache_file = cache_dir / f"{prompt_hash}.json"

    if cache_file.exists():
        logger.info("v6.13 Nivel 2: caché hit para %s (hash %s...)", block_id, prompt_hash[:8])
        try:
            result = _json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            result = None
    else:
        # v6.20 F1: la cascada NO hace W3. Solo hace 1 llamada al LLM.
        # El W3 (con Crítico y feedback) lo hace _ciclo_w3 externamente.
        CascadaAccesoLLM._ultimo_error_proxy_429 = False

        messages = [{"role": "user", "content": prompt}]
        result = None

        # v7.0 F2: llamada al LLM vía PlatformLLM.call() en vez de
        # urllib directo. El modelo ``"glm-4-plus"`` hardcoded se
        # reemplaza por ``llm.get_default_model_heavy()``. El timeout
        # pasa explícito (PROXY_LLM_TIMEOUT * 6 = 60s) para preservar
        # el comportamiento del v6.13.
        try:
            proxy_resp = llm.call(
                messages=messages,
                model=llm.get_default_model_heavy(),
                max_tokens=3000,
                temperature=0.3,
                timeout=PROXY_LLM_TIMEOUT * 6,
            )
        except _ue.HTTPError as e:
            if e.code == 429:
                CascadaAccesoLLM._ultimo_error_proxy_429 = True
                logger.warning("v6.20 Cascada N2: HTTP 429 para %s", block_id)
            else:
                logger.warning("v6.20 Cascada N2: HTTP %d para %s", e.code, block_id)
            return False
        except Exception as e:
            logger.warning("v6.20 Cascada N2: error %s para %s", e, block_id)
            return False

        # Parsear respuesta del proxy
        try:
            content_text = proxy_resp.get("choices", [{}])[0].get("message", {}).get("content", "")
        except Exception:
            logger.warning("v6.20 Cascada N2: respuesta no parseable para %s", block_id)
            return False

        # Parsear JSON del contenido
        try:
            content_text = content_text.strip()
            if content_text.startswith("```json"):
                content_text = content_text[7:]
            if content_text.startswith("```"):
                content_text = content_text[3:]
            if content_text.endswith("```"):
                content_text = content_text[:-3]
            content_text = content_text.strip()
            result = _json.loads(content_text)
        except Exception:
            logger.warning("v6.20 Cascada N2: JSON no parseable para %s", block_id)
            return False

        # Guardar en caché
        cache_file.write_text(_json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

        # v6.20 F1: la cascada NO valida. El Crítico (en _ciclo_w3) lo hará.
        logger.info("v6.20 Cascada N2: %s respuesta recibida", block_id)

        if result is None:
            return False

    # Extraer campos del JSON
    resumen = result.get("resumen", "").strip()
    nombre = result.get("nombre", "").strip()
    decisiones = result.get("decisiones", [])
    temas = result.get("temas", [])
    verificacion = result.get("verificacion", {})
    completo = verificacion.get("completo", True)
    observaciones = verificacion.get("observaciones", "")

    # v6.17 F9 (criterio 9): enriquecimiento ATÓMICO.
    # Generar los 4 contenidos primero. Si los 4 son válidos (no vacíos),
    # escribirlos todos. Si alguno falla, NO escribir ninguno — el bloque
    # queda en su estado anterior.
    # Implementación: escribir a archivos temporales primero, luego
    # renombrar todos a sus paths finales. Si cualquier write falla,
    # eliminar los temporales y devolver False (sin tocar los reales).
    decisiones_text = "\n".join(decisiones) if decisiones else "SIN_DECISIONES_REALES"
    temas_text = ", ".join(temas) if temas else "general"

    # Validar los 4 contenidos antes de escribir nada.
    artefactos_validos = bool(resumen) and bool(nombre) and bool(decisiones_text) and bool(temas_text)
    if not artefactos_validos:
        logger.warning(
            "v6.17 F9: %s - contenido inválido (alguno vacío). No se escribe "
            "nada — el bloque queda en su estado anterior.",
            block_id,
        )
        return False

    # Generar el contenido del .md con RESUMEN al inicio.
    current_content = bloque_path.read_text(encoding="utf-8")
    if current_content.startswith("RESUMEN:"):
        parts = current_content.split("\n\n---\n\n", 1)
        new_content = f"RESUMEN: {resumen}\n\n---\n\n" + (parts[1] if len(parts) > 1 else "")
    else:
        new_content = f"RESUMEN: {resumen}\n\n---\n\n{current_content}"

    # Escribir a archivos temporales primero (átomico por archivo).
    # Si cualquier write falla, eliminar los temporales y devolver False.
    import os as _os_mod
    tmp_paths: list = []
    try:
        # Temporal 1: bloque_NN.md.tmp
        bloque_tmp = bloque_path.with_suffix(bloque_path.suffix + ".tmp")
        bloque_tmp.write_text(new_content, encoding="utf-8")
        tmp_paths.append(bloque_tmp)
        # Temporal 2: bloque_NN_nombre.txt.tmp
        nombre_tmp = responses_dir / f"{block_id}_nombre.txt.tmp"
        nombre_tmp.write_text(nombre, encoding="utf-8")
        tmp_paths.append(nombre_tmp)
        # Temporal 3: bloque_NN_decisiones.txt.tmp
        decisiones_tmp = responses_dir / f"{block_id}_decisiones.txt.tmp"
        decisiones_tmp.write_text(decisiones_text, encoding="utf-8")
        tmp_paths.append(decisiones_tmp)
        # Temporal 4: bloque_NN_temas.txt.tmp
        temas_tmp = responses_dir / f"{block_id}_temas.txt.tmp"
        temas_tmp.write_text(temas_text, encoding="utf-8")
        tmp_paths.append(temas_tmp)
    except Exception as e:
        logger.warning(
            "v6.17 F9: %s - fallo escribiendo temporales (%s). Limpiando — "
            "el bloque queda en su estado anterior.",
            block_id, e,
        )
        for tp in tmp_paths:
            try:
                if tp.exists():
                    tp.unlink()
            except Exception:
                pass
        return False

    # Renombrar todos los temporales a sus paths finales (átomico).
    # En Linux, rename sobrescribe. En Windows, hay que eliminar el
    # destino primero.
    try:
        # 1. RESUMEN al inicio del bloque.
        if bloque_path.exists():
            bloque_path.unlink()
        bloque_tmp.rename(bloque_path)
        # 2. _nombre.txt
        nombre_final = responses_dir / f"{block_id}_nombre.txt"
        if nombre_final.exists():
            nombre_final.unlink()
        nombre_tmp.rename(nombre_final)
        # 3. _decisiones.txt
        decisiones_final = responses_dir / f"{block_id}_decisiones.txt"
        if decisiones_final.exists():
            decisiones_final.unlink()
        decisiones_tmp.rename(decisiones_final)
        # 4. _temas.txt
        temas_final = responses_dir / f"{block_id}_temas.txt"
        if temas_final.exists():
            temas_final.unlink()
        temas_tmp.rename(temas_final)
    except Exception as e:
        logger.warning(
            "v6.17 F9: %s - fallo renombrando temporales (%s). Los temporales "
            "pueden haber quedado en disco — el bloque puede estar en estado "
            "inconsistente. Reintentar con bucle D7 lo resolverá.",
            block_id, e,
        )
        # Limpiar temporales que puedan haber quedado.
        for tp in tmp_paths:
            try:
                if tp.exists():
                    tp.unlink()
            except Exception:
                pass
        return False

    # W3 final: confirmar completitud (ya validado arriba, pero mantener log informativo)
    if not completo:
        logger.info("v6.13 W3: %s - LLM reportó completo=False, observaciones: %s",
                    block_id, observaciones)

    logger.info("v6.13 Nivel 2 + v6.17 F9: %s completado atómicamente (W1+W2+W3 en 1 llamada, %d intento(s)).",
                block_id, intento)
    return True


# ============================================================
# v6.15 F3+F4+F5 (criterios 29-32): CascadaAccesoLLM
# ============================================================

class CascadaAccesoLLM:
    """v6.15 F3-F5: Cascada de acceso al LLM por tarea individual.

    La cascada baja niveles 1→2→3. En cada transición de nivel hay un bucle
    D7 corto que hace polling de progreso (``_esperar_y_verificar_progreso``):
    intervalo fijo de ``CASCADA_INTERVALO_PROGRESO=5s``, umbral de
    ``CASCADA_UMBRAL_SIN_PROGRESO=3`` intervalos consecutivos sin progreso
    = 15s sin progreso = caída del nivel. Se eliminó el backoff exponencial
    de v6.13 C10 (criterio 32).

    Las ``pending_tasks`` se acumulan en ``self._pending_tasks`` durante
    todo P14 y se resuelven en P17 (``_bucle_d7_completitud``). El nivel 3
    (subagentes del agente CZAI) no las ejecuta directamente: las publica
    para que el agente CZAI las procese con Task tool, llame
    ``CicloW3.collect_responses()``, y el proceso re-verifique (criterio 31).

    Una instancia se crea una vez y se reutiliza por tarea (criterio 30).

    Flujo (criterios 29, 30, 31, 32) — v6.17 D3+D5: cascada secuencial,
    sin reintentos dentro de la cascada:

    1. Nivel 1 (Worker Bun) → si todas completas, return True.
    2. Nivel 2 (proxy Z.ai directo, 1 intento por tarea) → si todas
       completas, return True.
    3. Si Nivel 2 cayó (429 u otra causa) → cae directo a Nivel 3. NO se
       reintenta Nivel 1 dentro de la cascada (conciliado: "Si Nivel 1 cae
       por 429, no tiene sentido probar Nivel 2 (mismo proxy). Caer a
       Nivel 3.").
    4. Nivel 3 (subagentes del agente CZAI): publica pending_tasks en
       ``self._pending_tasks`` y devuelve False si hay pendientes.
       Los reintentos los hace el bucle D7 (F12) sobre pending_tasks, no
       la cascada. El D7 no baja niveles.

    Filtra tareas ya completas (idempotencia con
    ``_bloque_esta_completo``) al inicio y tras cada nivel.

    Atributo de clase ``_ultimo_error_proxy_429`` (v6.15 F5, criterio 32):
    flag para señalar que ``_enriquecer_con_proxy_zai()`` falló por HTTP
    429 (rate limit). La gestión del 429 la hace ``_nivel2_proxy_zai()``
    con polling de progreso (5s × 3 = 15s), NO la función de
    enriquecimiento (que hace un solo intento por llamada y devuelve
    False inmediatamente al recibir 429, seteando este flag).
    """

    # v6.15 F5 (criterio 32): flag de clase para señalar 429 del proxy.
    _ultimo_error_proxy_429: bool = False

    def __init__(
        self,
        workspace_dir: Path | str,
        llm: Optional[PlatformLLM] = None,
    ) -> None:
        """Inicializa la cascada con el workspace_dir.

        v7.0 F2: el parámetro ``llm`` se inyecta por constructor. Si
        no se inyecta, se construye ``ZaiLLM()`` (default Zai) para
        preservar el comportamiento previo. El ``llm`` se pasa a
        ``_enriquecer_con_proxy_zai`` vía ``_procesar_bloque_nivel2``
        para que las llamadas LLM usen la abstracción.

        Args:
            workspace_dir: Directorio del workspace donde viven los bloques
                bloque_*.md y el directorio _responses/.
            llm: Implementación ``PlatformLLM`` opcional. Si es
                ``None``, se construye ``ZaiLLM()`` (default Zai).
        """
        self._workspace_dir = workspace_dir
        # v7.0 F2: default ZaiLLM() si no se inyecta nada.
        if llm is None:
            try:
                from contexto_zai.platforms.zai.zai_llm import ZaiLLM
                llm = ZaiLLM()
            except Exception as e:
                logger.warning(
                    "v7.0 F2: no se pudo construir ZaiLLM default: %s", e
                )
                llm = None
        self._llm = llm
        # v6.15 F3 (criterio 31): las pending_tasks se acumulan aquí durante
        # todo P14 y se resuelven en P17. Se rellenan solo en Nivel 3.
        self._pending_tasks: list = []

    def procesar_tarea(self, tarea_o_lote) -> bool:
        """Ejecuta la cascada para una tarea individual o un lote.

        v6.17 F8 (criterio 8) — conciliado P19: NO se hacen pings al proxy.
        La llamada de enriquecimiento ES la verificación: si Nivel 2 recibe
        429 o error al llamar ``_enriquecer_con_proxy_zai()``, la tarea cae
        a Nivel 3. Si Nivel 1 cae por causa que NO es 429 → Nivel 2 SÍ se
        prueba.

        Filtra tareas ya completas (idempotencia con
        ``_bloque_esta_completo``) al inicio y tras cada nivel.

        v7.2 F9 (item 9, invariante e): ``procesar_tarea`` NO escribe
        ``status="waiting_for_agent"`` en ``_daemon_status.json`` — esa
        marca la hace el **caller** (en ``pipeline.py`` P10 o
        ``pipeline_archivos.py`` iteración 2) cuando, tras invocar
        ``procesar_tarea``, observa ``cascada._pending_tasks`` no vacío
        (lo que indica que ``_nivel3_subagentes`` publicó tareas). N1 y
        N2 no pueden marcar ese estado; solo la rama N3 (publicación de
        pending_tasks) lo justifica.

        Args:
            tarea_o_lote: ThematicBlock individual o lista de ThematicBlock.

        Returns:
            True si todas las tareas quedaron completas tras la cascada.
            False si alguna tarea quedó pendiente (publicada en
            ``self._pending_tasks`` para que el agente CZAI la procese vía
            Nivel 3 y P17).
        """
        # Lazy import para evitar dependencia circular (pipeline_w3 importa
        # pipeline_cascada en runtime).
        from contexto_zai.pipeline_w3 import CicloW3 as _W3

        # Normalizar a lista.
        if isinstance(tarea_o_lote, list):
            tareas_originales = list(tarea_o_lote)
        else:
            tareas_originales = [tarea_o_lote]

        # Idempotencia: filtrar tareas ya completas.
        tareas = [
            t for t in tareas_originales
            if not _W3._bloque_esta_completo(
                t, workspace_dir=self._workspace_dir
            )
        ]
        if not tareas:
            logger.info(
                "CascadaAccesoLLM: todas las tareas ya completas (idempotencia)."
            )
            # v6.16 F2: aun sin trabajo que hacer, refrescar el checkpoint para
            # que _cascada_checkpoint.json refleje el estado fisico actual.
            self._escribir_checkpoint()
            # v6.16 F8: post-bloque para todas las tareas (ya completas).
            for bloque in tareas_originales:
                _post_bloque(
                    self._workspace_dir, bloque, True, self
                )
            return True

        # Nivel 1: Worker Bun.
        logger.info("v7.7 LOG-2: N1 invocado (Worker Bun)")
        if self._nivel1_worker_bun(tareas):
            logger.info(
                "CascadaAccesoLLM: Nivel 1 (Worker Bun) completó %d tarea(s).",
                len(tareas),
            )
            # v6.16 F2 (criterio 35): checkpoint tras procesar el bloque.
            self._escribir_checkpoint()
            # v6.16 F8: post-bloque para todas las tareas (N1 completó).
            for bloque in tareas_originales:
                _post_bloque(
                    self._workspace_dir, bloque, True, self
                )
            return True

        # Filtrar completas tras Nivel 1.
        tareas_restantes = [
            t for t in tareas
            if not _W3._bloque_esta_completo(
                t, workspace_dir=self._workspace_dir
            )
        ]
        if not tareas_restantes:
            # v6.16 F2 (criterio 35): checkpoint.
            self._escribir_checkpoint()
            # v6.16 F8: post-bloque para todas las tareas (completas tras N1).
            for bloque in tareas_originales:
                _post_bloque(
                    self._workspace_dir, bloque, True, self
                )
            return True

        # Nivel 2: proxy Z.ai directo. Se prueba SIEMPRE que N1 cayó
        # (sea por 429 o por otra causa). Si N2 recibe 429 o error, la
        # verificación la hace la propia llamada de enriquecimiento
        # (conciliado P19: no hay ping previo).
        logger.info("v7.7 LOG-2: N2 invocado (Proxy Z.ai)")
        nivel2_ok = self._nivel2_proxy_zai(tareas_restantes)
        if nivel2_ok:
            logger.info(
                "CascadaAccesoLLM: Nivel 2 (proxy Z.ai) completó %d tarea(s).",
                len(tareas_restantes),
            )
            # v6.16 F2 (criterio 35): checkpoint.
            self._escribir_checkpoint()
            # v6.16 F8: post-bloque para todas las tareas (N2 completó).
            for bloque in tareas_originales:
                _post_bloque(
                    self._workspace_dir, bloque, True, self
                )
            return True

        # Nivel 3: subagentes del agente CZAI.
        # v6.17 D3: si Nivel 2 cayó (por 429 o por otra causa), cae directo a
        # Nivel 3 — no se reintenta Nivel 1 (conciliado: 'Si Nivel 1 cae por
        # 429, no tiene sentido probar Nivel 2 (mismo proxy). Caer a Nivel 3').
        # La cascada queda secuencial: N1 → N2 → N3 sin reintentos dentro de
        # la cascada. Los reintentos los hace el D7 sobre pending_tasks.
        logger.info("v7.7 LOG-2: N3 invocado (subagentes agente CZAI)")
        ok = self._nivel3_subagentes(tareas_restantes)
        # v6.16 F2 (criterio 35): checkpoint tras procesar el bloque (haya
        # ido o no a Nivel 3 — el estado fisico pudo cambiar).
        self._escribir_checkpoint()
        # v6.16 F8: post-bloque para todas las tareas originales.
        # ``resultado`` por bloque = si está completo físicamente tras la cascada.
        for bloque in tareas_originales:
            bloque_ok = _W3._bloque_esta_completo(
                bloque, workspace_dir=self._workspace_dir
            )
            _post_bloque(
                self._workspace_dir, bloque, bloque_ok, self
            )
        return ok

    # v7.9 F2 (C-01.k2/BC-01.5): nivel resolutor registrado por la cascada
    # de generación. Valores válidos: N0_mb | N1_worker | N2_proxy |
    # N3_agente (definidos en pending_tasks.NIVELES_RESUELTA_POR). El
    # llamador (W3, I-b) lo persiste en la pT resuelta vía el módulo único.
    resuelta_por: Optional[str] = None

    def procesar_tarea_generacion(
        self,
        prompt: str,
        contexto: dict,
        tipo_validador: str,
    ) -> tuple[bool, str]:
        """v7.9 F2/F7: cascada N0→N1→N2→N3 para tareas de generación genérica.

        Entrada genérica que ``CicloW3.ejecutar_subagente_generacion`` invoca
        para generar texto validado por Crítico (objetivo, D4, A3, A4).
        Reutiliza la infraestructura de niveles **sin tocar**
        ``procesar_tarea`` (factor 6 — el método principal para bloques
        permanece intacto).

        v7.9 F2 (C-01/BC-01, spec §3.1-§3.2): cadena CONFIGURABLE de
        niveles N0→N1→N2→N3 con handler por nivel, construida desde la
        configuración de plugins (``config.CZAI_PLUGIN_LEVELS`` — BC-01.1,
        NH21). Degeneración SECUENCIAL sin reintentos dentro de la
        cascada (I-1): los reintentos viven en el bucle del W3 con
        feedback. Log secuencial de niveles sin saltos.

        v7.9 F7 (H3/C-12, invariante I-5): contrato de retorno HONESTO —
        TODAS las ramas de fallo retornan ``(False, "")``; nunca un
        objeto en el slot booleano. El llamador actual (que además
        chequea contenido vacío) queda operativo sin cambios (spec §10.1).

        Handlers por nivel (cada uno degenera con ``(False, "")``):

        1. **N0** (``_nivel0_model_broker``): plugin Model Broker — se
           invoca SOLO tras health-check barato ``GET /health`` sin
           cuota; sin health OK → degenera sin llamar (BC-01.2).
           Errores interpretables (401/403/429/503/5xx/timeout/conexión
           rechazada/contenido vacío) → degeneración inmediata.
        2. **N1** (``_nivel1_worker_generate``): ejecutor mecánico del
           worker bun vía ``POST /generate`` (spec §3.4). Si el worker
           no está activo → degenera (el lanzamiento del worker sigue
           siendo responsabilidad de ``_nivel1_worker_bun``).
        3. **N2** (``_nivel2_llm_generate``): plataforma vía
           ``PlatformLLM.call`` (misma lógica v7.2, ahora como handler
           de la cadena). El camino N2 de BLOQUES (``_nivel2_proxy_zai``:
           timeout, ThreadPoolExecutor, 429-polling 15s + 1 reintento,
           flag ``_ultimo_error_proxy_429``) NO se toca (BC-06.1).
        4. **N3** (``_nivel3_generacion``): TERMINAL — persiste la pT
           v2.0 vía el módulo único ``pending_tasks.py`` (H4/BC-09.2)
           con ``baremo_aplicado`` y la instrucción de terminación
           N3-terminal (``resuelta_por='N3_agente'``, sin re-ciclo).

        El nivel que resuelve registra ``self.resuelta_por`` (C-01.k2).

        Args:
            prompt: Prompt completo ya interpolado (la plantilla
                ``PROMPT_*`` con los marcadores reemplazados por el
                llamador). La cascada NO reinterpola ``contexto`` en el
                prompt — el llamador lo hace antes de invocar este método.
            contexto: Metadatos para logging y trazabilidad
                (``workspace_dir``, ``tema``, ``resumenes``, etc.). Se
                propagan al ``contexto`` de la ``pending_task`` de N3
                (y al ``context`` de compat).
            tipo_validador: Clave del validador que el W3 usará para
                validar la respuesta (``"objetivo"``, ``"d4"``, ``"a3"``,
                ``"a4"``). Se propaga a la ``pending_task`` de N3.

        Returns:
            Tupla ``(ok, texto)``:

            - ``(True, texto)`` si N0/N1/N2 resolvió (el W3 valida con
              el Crítico después).
            - ``(False, "")`` si la cascada degeneró hasta N3 (pT
              publicada/persistida para el agente CZAI) o si todos los
              niveles fallaron — contrato honesto H3 (I-5).
        """
        # v7.9 F2 (BC-01.1): cadena configurable de niveles con handler
        # por nivel, construida desde la configuración de plugins
        # (config.CZAI_PLUGIN_LEVELS; orden canónico por defecto).
        try:
            from contexto_zai.config import CZAI_PLUGIN_LEVELS
        except ImportError:
            CZAI_PLUGIN_LEVELS = ("N0", "N1", "N2", "N3")
        cadena = {
            "N0": self._nivel0_model_broker,
            "N1": self._nivel1_worker_generate,
            "N2": self._nivel2_llm_generate,
            "N3": self._nivel3_generacion,
        }
        niveles = [
            (nombre, cadena[nombre])
            for nombre in CZAI_PLUGIN_LEVELS
            if nombre in cadena
        ]

        # v7.9 F2 (C-01.k2): reset del nivel resolutor por invocación.
        self.resuelta_por = None

        # v7.9 F2 (I-1): degeneración SECUENCIAL sin reintentos dentro de
        # la cascada — log de niveles sin saltos.
        for nombre, handler in niveles:
            logger.info(
                "v7.9 LOG-1: %s invocado (generacion_texto, tipo=%s).",
                nombre, tipo_validador,
            )
            ok, texto = handler(prompt, contexto, tipo_validador)
            if ok:
                logger.info(
                    "v7.9 LOG-1: %s completó la generación (tipo=%s, "
                    "resuelta_por=%s, %d chars).",
                    nombre, tipo_validador, self.resuelta_por, len(texto),
                )
                return True, texto
            logger.info(
                "v7.9 LOG-1: %s degeneró — siguiente nivel (sin "
                "reintentos dentro de la cascada, I-1).",
                nombre,
            )

        # v7.9 F7 (H3/I-5): TODAS las ramas de fallo retornan (False, "")
        # honesto — nunca un objeto en el slot booleano.
        return False, ""

    def _limpiar_fences(self, texto: str) -> str:
        """v7.9 F2: limpieza de fences markdown (lógica v7.2 de N2,
        extraída para reutilizarla en los niveles N0/N1/N2 de la cadena
        de generación)."""
        texto = (texto or "").strip()
        if texto.startswith("```markdown"):
            texto = texto[len("```markdown"):]
        elif texto.startswith("```json"):
            texto = texto[len("```json"):]
        elif texto.startswith("```"):
            texto = texto[3:]
        if texto.endswith("```"):
            texto = texto[:-3]
        return texto.strip()

    def _nivel0_model_broker(
        self,
        prompt: str,
        contexto: dict,
        tipo_validador: str,
    ) -> tuple[bool, str]:
        """v7.9 F2 (C-01.k1): nivel N0 — plugin Model Broker (MB).

        Contrato N0 (``informe_requisitos_model_broker.md``): acceso
        genérico compatible OpenAI, SIN lógica de negocio (no compone
        prompts, no valida, no decide baremos); health-check barato sin
        cuota; errores interpretables → degeneración secuencial SIN
        reintentos dentro de la cascada (I-1; contrato N0 §3.3).

        BC-01.2: N0 se invoca SOLO tras health-check barato ``GET
        /health``; sin health OK → degenera SIN llamar a generación.

        Configuración 100% por plugin (``config.CZAI_PLUGINS
        ['model_broker']``, registro del contrato N0 §7 — NH21): sin
        URLs/credenciales/modelos hardcodeados en código. Si el plugin
        no está configurado (``CZAI_PLUGIN_MB_URL`` vacío) degenera sin
        llamar — añadir/quitar el plugin es sólo configuración (BC-02.3).

        Args:
            prompt: Prompt ya compuesto (la cascada no compone).
            contexto: Metadatos de trazabilidad (no se envían al MB).
            tipo_validador: Clave de validador W3 (no se envía al MB).

        Returns:
            ``(True, texto)`` si N0 resolvió (registra
            ``self.resuelta_por="N0_mb"``); ``(False, "")`` si degenera.
        """
        import urllib.error
        import urllib.parse
        import urllib.request

        try:
            from contexto_zai.config import CZAI_PLUGINS
        except ImportError:
            logger.warning("v7.9 N0: config.CZAI_PLUGINS no disponible — degenera.")
            return False, ""
        plugin = (CZAI_PLUGINS or {}).get("model_broker") or {}
        base_url = (plugin.get("base_url") or "").strip()
        if not plugin.get("enabled") or not base_url:
            # BC-01.2: sin plugin configurado, N0 degenera SIN llamar.
            logger.info(
                "v7.9 N0: plugin model_broker no configurado — degenera "
                "sin llamar (BC-01.2)."
            )
            return False, ""

        # 1) Health-check barato (GET, sin cuota, sin auth exigente —
        #    contrato N0 §3.2).
        health_url = base_url + (
            (plugin.get("paths") or {}).get("health") or "/health"
        )
        # r6 (sesion 39): el trafico hacia un Model Broker en LOOPBACK jamas
        # sale por un proxy. En Windows, urlopen usa el opener global construido
        # UNA sola vez por proceso con el proxy del REGISTRO del sistema
        # (getproxies_registry) y lo cachea: si un proxy de sistema estaba
        # activo en ese instante, la health/call al broker local salia por el
        # proxy -> WinError 10061 -> N0 degeneraba SIEMPRE (fallo r5-C4-s45:
        # r4 PASS 19:36 vs r5 FAIL 20:22 con el mismo codigo). Para host de
        # loopback construimos un opener explicito SIN proxy; para host externos
        # se respeta el comportamiento estandar (proxy si el sistema lo declara).
        _anfitrion = (
            urllib.parse.urlparse(base_url).hostname or ""
        ).lower().strip("[]")
        if _anfitrion in ("127.0.0.1", "localhost", "::1"):
            _opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({})
            )
        else:
            _opener = urllib.request.build_opener()
        health_timeout = float(
            (plugin.get("timeouts") or {}).get("health_s") or 5
        )
        try:
            with _opener.open(
                urllib.request.Request(health_url, method="GET"),
                timeout=health_timeout,
            ) as resp:
                if getattr(resp, "status", 200) != 200:
                    logger.info(
                        "v7.9 N0: health HTTP %s — degenera sin llamar "
                        "(BC-01.2).", resp.status,
                    )
                    return False, ""
                health_body = json.loads(
                    (resp.read() or b"{}").decode("utf-8") or "{}"
                )
            logger.info(
                "v7.9 N0: health OK (status=%s, models=%s).",
                health_body.get("status"), health_body.get("models"),
            )
        except Exception as e:
            logger.info(
                "v7.9 N0: health no disponible (%s) — degenera sin llamar "
                "(BC-01.2).", e,
            )
            return False, ""

        # 2) Generación compatible OpenAI (contrato N0 §3.1).
        modelo_heavy = (plugin.get("modelos") or {}).get("heavy") or ""
        if not modelo_heavy:
            logger.info(
                "v7.9 N0: modelo heavy no declarado en el registro del "
                "plugin — degenera (modelos por configuración, NH21)."
            )
            return False, ""
        generacion = plugin.get("generacion") or {}
        payload = {
            "model": modelo_heavy,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": int(generacion.get("max_tokens") or 3000),
            "temperature": float(generacion.get("temperature") or 0.3),
        }
        headers = {"Content-Type": "application/json"}
        auth = plugin.get("auth") or {}
        api_key = plugin.get("api_key") or ""
        auth_tipo = str(auth.get("tipo") or "bearer").lower()
        if api_key and auth_tipo == "bearer":
            headers["Authorization"] = f"Bearer {api_key}"
        elif api_key and auth_tipo == "header-custom":
            headers[str(auth.get("header") or "Authorization")] = api_key
        call_url = base_url + (
            (plugin.get("paths") or {}).get("completions")
            or "/v1/chat/completions"
        )
        call_timeout = float(
            (plugin.get("timeouts") or {}).get("call_s") or 120
        )
        try:
            req = urllib.request.Request(
                call_url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with _opener.open(req, timeout=call_timeout) as resp:
                status = getattr(resp, "status", 200)
                raw_body = resp.read()
            if status != 200:
                logger.info(
                    "v7.9 N0: HTTP %s — degenera sin reintento (contrato "
                    "N0 §3.3, I-1).", status,
                )
                return False, ""
            data = json.loads((raw_body or b"{}").decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            retry_after = ""
            try:
                retry_after = (e.headers or {}).get("Retry-After") or ""
            except Exception:
                retry_after = ""
            logger.info(
                "v7.9 N0: HTTPError %s%s — degenera sin reintento "
                "(contrato N0 §3.3, I-1).",
                e.code,
                f" (Retry-After: {retry_after}s)" if retry_after else "",
            )
            return False, ""
        except Exception as e:
            logger.info(
                "v7.9 N0: conexión rechazada/timeout (%s) — degenera "
                "inmediatamente (I-1).", e,
            )
            return False, ""

        # 3) Contenido: 200 con contenido vacío = fallo (contrato N0
        #    §3.3) → degenera.
        choices = data.get("choices") or [{}]
        content_text = (
            ((choices[0] or {}).get("message") or {}).get("content") or ""
        )
        content_text = self._limpiar_fences(content_text)
        if not content_text:
            logger.info(
                "v7.9 N0: respuesta con contenido vacío — degenera "
                "(contrato N0 §3.3)."
            )
            return False, ""
        # Trazabilidad mínima (usage + request_id) al log del ciclo
        # (contrato N0 §4.4).
        logger.info(
            "v7.9 N0: resolución en N0 (request_id=%s, usage=%s).",
            data.get("request_id"), data.get("usage"),
        )
        self.resuelta_por = "N0_mb"
        return True, content_text

    def _nivel1_worker_generate(
        self,
        prompt: str,
        contexto: dict,
        tipo_validador: str,
    ) -> tuple[bool, str]:
        """v7.9 F2: nivel N1 — ejecutor mecánico del worker bun vía
        ``POST /generate`` (spec §3.4, rewiring del transporte N1).

        El worker (F3) es un ejecutor mecánico: prompt compuesto entra,
        texto sale; sin composición ni validación en el worker. Este
        nivel NO compone prompts y NO arranca el worker: si no está
        activo en su puerto → degenera (el lanzamiento en background
        sigue siendo responsabilidad de ``_nivel1_worker_bun`` en el
        camino de bloques — decisión documentada en el informe I-a;
        "N1 puede fallar si no hay worker activo").

        Returns:
            ``(True, texto)`` si N1 resolvió (registra
            ``self.resuelta_por="N1_worker"``); ``(False, "")`` si
            degenera (worker no activo, timeout, respuesta vacía).
        """
        import socket
        import urllib.parse
        import urllib.request

        try:
            from contexto_zai.config import (
                CZAI_WORKER_GENERATE_URL,
                CZAI_WORKER_GENERATE_TIMEOUT_S,
            )
        except ImportError:
            logger.warning(
                "v7.9 N1: config de transporte /generate no disponible — degenera."
            )
            return False, ""
        # Verificación barata de vida del worker (puerto del health server).
        parsed = urllib.parse.urlparse(CZAI_WORKER_GENERATE_URL)
        host = parsed.hostname or "localhost"
        port = parsed.port or 80
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            vivo = sock.connect_ex((host, port)) == 0
            sock.close()
        except Exception:
            vivo = False
        if not vivo:
            logger.info(
                "v7.9 N1: worker mecánico no activo en %s:%s — degenera.",
                host, port,
            )
            return False, ""
        try:
            req = urllib.request.Request(
                CZAI_WORKER_GENERATE_URL,
                data=json.dumps({"prompt": prompt}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(
                req, timeout=float(CZAI_WORKER_GENERATE_TIMEOUT_S)
            ) as resp:
                status = getattr(resp, "status", 200)
                raw_body = resp.read()
            if status != 200:
                logger.info(
                    "v7.9 N1: /generate HTTP %s — degenera (sin "
                    "reintentos, I-1).", status,
                )
                return False, ""
            data = json.loads((raw_body or b"{}").decode("utf-8") or "{}")
        except Exception as e:
            logger.info(
                "v7.9 N1: /generate falló (%s) — degenera (I-1).", e,
            )
            return False, ""
        texto = self._limpiar_fences(str(data.get("text") or ""))
        if not texto:
            logger.info(
                "v7.9 N1: /generate devolvió texto vacío — degenera."
            )
            return False, ""
        self.resuelta_por = "N1_worker"
        return True, texto

    def _nivel2_llm_generate(
        self,
        prompt: str,
        contexto: dict,
        tipo_validador: str,
    ) -> tuple[bool, str]:
        """v7.9 F2: nivel N2 para prompts libres — plataforma vía
        ``PlatformLLM.call``.

        Misma lógica v7.2 (llamada con timeout alargado + limpieza de
        fences), ahora como handler de la cadena configurable (BC-01.1).
        El camino N2 de BLOQUES (``_nivel2_proxy_zai``: timeout,
        ThreadPoolExecutor, 429-polling 15s + 1 reintento, flag de clase
        ``_ultimo_error_proxy_429``) NO se toca (BC-06.1/factor 6).

        Returns:
            ``(True, texto)`` si N2 resolvió (registra
            ``self.resuelta_por="N2_proxy"``); ``(False, "")`` si
            degenera (sin LLM, excepción, contenido vacío).
        """
        # v7.2 F1: timeout (mismo patrón que _llamar_cascada_llm).
        try:
            from contexto_zai.config import PROXY_LLM_TIMEOUT
        except ImportError:
            try:
                from contexto_zai.config import (
                    PROXY_ZAI_TIMEOUT as PROXY_LLM_TIMEOUT,
                )
            except ImportError:
                PROXY_LLM_TIMEOUT = 10

        # N2: plataforma (usa self._llm inyectado o construye default).
        llm = self._llm
        if llm is None:
            try:
                from contexto_zai.platforms.zai.zai_llm import ZaiLLM
                llm = ZaiLLM()
                self._llm = llm
            except Exception as e:
                logger.warning(
                    "v7.9 N2: no se pudo construir LLM default para N2: %s", e,
                )
                return False, ""
        try:
            proxy_resp = llm.call(
                messages=[{"role": "user", "content": prompt}],
                model=llm.get_default_model_heavy(),
                max_tokens=3000,
                temperature=0.3,
                timeout=PROXY_LLM_TIMEOUT * 6,
            )
            content_text = (
                proxy_resp.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
            )
            content_text = self._limpiar_fences(content_text)
            if content_text:
                self.resuelta_por = "N2_proxy"
                return True, content_text
            logger.warning(
                "v7.9 N2: contenido vacío para generacion_texto (tipo=%s) — "
                "degenera a N3.",
                tipo_validador,
            )
            return False, ""
        except Exception as e:
            logger.warning(
                "v7.9 N2: falló para generacion_texto (tipo=%s): %s — "
                "degenera a N3.",
                tipo_validador, e,
            )
            return False, ""

    def _nivel3_generacion(
        self,
        prompt: str,
        contexto: dict,
        tipo_validador: str,
    ) -> tuple[bool, str]:
        """v7.9 F2/F6/F7: nivel N3 (TERMINAL) para prompts libres.

        Persiste la pT v2.0 en el MISMO acto vía el módulo único
        ``pending_tasks.PendingTasksStore`` (H4/BC-09.2 — corrige H4 de
        v7.8: la ``SubagentTask`` se construía pero nunca se persistía).
        La pT lleva:

        - ``baremo_aplicado`` — viaja en la pT que el agente recibe en
          N3 (auto-validación por instrucción, sin segunda llamada LLM;
          BC-09.3).
        - La instrucción de terminación N3-TERMINAL: al resolver, el
          agente persiste ``status='resuelta'`` con
          ``resuelta_por='N3_agente'`` SIN re-invocar endpoint ni pasar
          de nuevo por el Crítico (0 iteraciones adicionales). El lado
          bucle (no re-entrada al despacho del W3) se materializa y
          verifica en F5 (I-b).

        Compat v7.5 (NH19): la ``SubagentTask`` también se propaga en
        ``self._pending_tasks`` para el mecanismo P10/P17 existente.

        Contrato honesto (H3/I-5): retorna ``(False, "")`` — nunca un
        objeto en el slot booleano.

        Returns:
            Siempre ``(False, "")`` (la tarea queda para el agente CZAI).
        """
        try:
            from contexto_zai.pending_tasks import (
                ORDEN_DEFAULT,
                PendingTasksStore,
                construir_pt_v2,
            )
            store = PendingTasksStore(self._workspace_dir)
        except ImportError as e:
            logger.warning(
                "v7.9 N3: módulo único pending_tasks no disponible (%s); "
                "la pT no se persiste en disco (degradación controlada).",
                e,
            )
            store = None

        ctx = {
            "workspace_dir": str(self._workspace_dir),
            "tipo_validador": tipo_validador,
            "tipo": "generacion_texto",
        }
        if isinstance(contexto, dict):
            for k, v in contexto.items():
                # No sobrescribir las claves reservadas.
                if k not in ctx:
                    ctx[k] = v
        task_id = f"generacion_{tipo_validador}_{int(time.time() * 1000)}"
        baremo = (
            contexto.get("baremo_aplicado")
            if isinstance(contexto, dict)
            else None
        )
        if store is not None:
            try:
                store.alta(
                    construir_pt_v2(
                        task_id=task_id,
                        tipo="generacion_texto",
                        endpoint="",
                        orden=ORDEN_DEFAULT,
                        prompt=prompt,
                        datos_entrada={},
                        contexto=dict(ctx),
                        baremo_aplicado=(
                            dict(baremo) if isinstance(baremo, dict) else {}
                        ),
                        creada_por="cascada",
                        purpose=f"v7.9.nivel3.generacion_texto.{tipo_validador}",
                        terminacion_n3_terminal=True,
                    )
                )
            except Exception as e:
                logger.warning(
                    "v7.9 N3: persistencia de la pT %s falló: %s",
                    task_id, e,
                )
        # Compat v7.5 (NH19): propagar la SubagentTask al llamador (P10 la
        # propaga a OrchestratorResult.pending_tasks).
        from contexto_zai.models import SubagentTask
        task = SubagentTask(
            task_id=task_id,
            purpose=f"v7.9.nivel3.generacion_texto.{tipo_validador}",
            prompt=prompt,
            context=ctx,
            tipo="generacion_texto",
        )
        self._pending_tasks.append(task)
        # v7.9 F7 (H3/I-5): contrato honesto — nunca un objeto en el slot
        # booleano.
        return False, ""

    def _escribir_checkpoint(self) -> None:
        """v6.16 F2 (criterios 35, 36): escribe ``_cascada_checkpoint.json``.

        Persiste el estado de la cascada a disco tras procesar cada bloque.
        Contiene la lista de bloques completos, pendientes y un timestamp.
        Al relanzar la cascada (``_enriquecer_bloques_con_fallback``), se lee
        el checkpoint y se saltan los bloques ya completos (criterio 36).

        Es stateless respecto a ``self._todos_los_bloques``: descubre los
        bloques físicos del workspace con ``AuditorWorkspace`` en cada
        invocación — no necesita que se le pase el lote por parámetro.
        """
        import json as _json
        import time as _time
        ws = Path(self._workspace_dir)
        try:
            audit = AuditorWorkspace.auditar_bloques(self._workspace_dir)
            completos = list(audit.get("completos", []))
            completos_set = set(completos)
            # Pendientes: todos los bloque_*.md físicos menos los completos.
            pendientes = []
            try:
                for p in sorted(ws.glob("bloque_*.md")):
                    if p.stem not in completos_set:
                        pendientes.append(p.name)
            except Exception as e:
                logger.warning(
                    "CascadaAccesoLLM._escribir_checkpoint: glob falló: %s", e
                )
            checkpoint = {
                "completados": completos,
                "pendientes": pendientes,
                "timestamp": _time.time(),
            }
            checkpoint_path = ws / "_cascada_checkpoint.json"
            checkpoint_path.write_text(
                _json.dumps(checkpoint, indent=2), encoding="utf-8"
            )
            logger.info(
                "v6.16 F2: checkpoint escrito (%d completos, %d pendientes)",
                len(completos), len(pendientes),
            )
        except Exception as e:
            logger.warning(
                "v6.16 F2: _escribir_checkpoint falló: %s", e
            )

    def _nivel1_worker_bun(self, tareas: list) -> bool:
        """v6.16 F5 (criterio 39): arranca Worker Bun y monitorea con ``_esperar_y_verificar_progreso()``.

        Reemplaza la llamada a ``_arrancar_worker_y_esperar()``
        (que usa ``ProgressMonitor.esperar_y_verificar()`` con 20s+40s=60s) por:

        1. Arrancar el Worker Bun (subprocess, igual que antes).
        2. Usar ``self._esperar_y_verificar_progreso()`` (5s×3=15s) para monitorear.
        3. Si hay progreso → seguir esperando.
        4. Si 3 intervalos sin progreso → return False (caída).

        v7.2 F9 (item 9, invariante e): N1 (worker Bun) NO escribe el
        estado ``waiting_for_agent`` en ``_daemon_status.json``. Solo N3
        (``_nivel3_subagentes``) puede escribir ese estado — es la salida
        que ordena al agente CZAI ejecutar las pending_tasks vía Task tool.
        N1 y N2 no necesitan al agente; solo N3 sí.

        v7.9 F2 (rewiring del transporte — plan F2, zona 1229-1355): el
        worker es el EJECUTOR MECÁNICO (``POST /generate`` en el health
        server 8090, spec v7.9 §3.4). El lanzamiento arranca el worker en
        modo SERVIDOR (``bun run index.ts``): el canal propio
        ``_pending_blocks.json``/``_responses/`` del worker fue retirado en
        F3, así que el worker ya no procesa bloques por sí mismo (estado
        intermedio controlado S6 del plan: el productor de RESUMEN de
        bloques queda transitoriamente sin destino hasta F4/I-b). El bucle
        de monitorización de progreso se CONSERVA (factor 6): si otro
        proceso escribe los artefactos, el nivel sigue esperando; sin
        progreso → cae a N2 (log secuencial sin saltos, I-1). El
        transporte ``POST /generate`` para prompts libres vive en
        ``_nivel1_worker_generate`` (cadena de generación).

        Args:
            tareas: Lista de ThematicBlock pendientes.

        Returns:
            True si todas las tareas quedaron completas. False si el nivel
            cayó (sin progreso en 15s) o si hay tareas aún incompletas.
        """
        if not tareas:
            return True
        # Lazy import para evitar dependencia circular (pipeline_w3 importa
        # pipeline_cascada en runtime).
        from contexto_zai.pipeline_w3 import CicloW3 as _W3
        # v6.16 F5 (criterio 39): arrancar el Worker Bun directamente aquí con
        # subprocess (igual que ``_arrancar_worker_y_esperar``), sin llamar a
        # ``ProgressMonitor.esperar_y_verificar()`` (que tarda 60s). El
        # monitoreo de progreso lo hace el bucle de abajo con
        # ``_esperar_y_verificar_progreso()`` (5s × 3 = 15s por ronda).
        import subprocess as _subprocess
        import socket as _socket
        import os as _os_mod
        try:
            from contexto_zai.config import WORKER_BUN_DIR
        except ImportError:
            logger.warning(
                "v6.16 F5: no se pudo importar WORKER_BUN_DIR, fallback desactivado"
            )
            return False
        if not Path(WORKER_BUN_DIR).exists():
            logger.warning("v6.16 F5: WORKER_BUN_DIR no existe: %s", WORKER_BUN_DIR)
            return False

        # v6.8.2 F2: verificar si el puerto 8090 ya está en uso.
        WORKER_BUN_PORT = 8090
        puerto_en_uso = False
        try:
            sock = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
            sock.settimeout(1)
            result_sock = sock.connect_ex(("localhost", WORKER_BUN_PORT))
            sock.close()
            puerto_en_uso = (result_sock == 0)
        except Exception:
            puerto_en_uso = False

        proc = None
        if not puerto_en_uso:
            env = {**_os_mod.environ, "CZAI_WORKSPACE_DIR": str(self._workspace_dir)}
            try:
                proc = _subprocess.Popen(
                    # v7.9 F2: modo SERVIDOR del ejecutor mecánico (health
                    # server 8090 + POST /generate). El modo antiguo
                    # (``cli.ts run``) procesaba _pending_blocks.json — canal
                    # retirado por F3 (spec v7.9 §3.4).
                    ["bun", "run", "index.ts"],
                    cwd=WORKER_BUN_DIR,
                    env=env,
                    stdout=_subprocess.PIPE,
                    stderr=_subprocess.PIPE,
                    text=True,
                )
                logger.info(
                    "v6.16 F5: Worker Bun arrancado en background (PID %d). "
                    "Monitoreando con _esperar_y_verificar_progreso (5s×3=15s).",
                    proc.pid,
                )
            except FileNotFoundError:
                logger.warning("v6.16 F5: 'bun' no está en PATH. Fallback desactivado.")
                return False
            except Exception as e:
                logger.warning("v6.16 F5: Error arrancando Worker Bun: %s", e)
                return False
        else:
            logger.info(
                "v6.16 F5: puerto %d en uso — Worker Bun ya corriendo, "
                "monitoreando progreso con _esperar_y_verificar_progreso.",
                WORKER_BUN_PORT,
            )

        # Bucle de monitoreo: mientras haya progreso, seguir esperando.
        # Si una ronda completa (3 intervalos = 15s) no detecta progreso →
        # caída del nivel, return False.
        MAX_RONDAS = 12  # 12 rondas × 15s = 180s como techo de seguridad.
        for ronda in range(MAX_RONDAS):
            progreso = self._esperar_y_verificar_progreso()
            # ¿Todas las tareas completas tras la ronda?
            completas = [
                t for t in tareas
                if _W3._bloque_esta_completo(
                    t, workspace_dir=self._workspace_dir
                )
            ]
            if len(completas) == len(tareas):
                logger.info(
                    "v6.16 F5: Nivel 1 completó %d tarea(s) en ronda %d.",
                    len(tareas), ronda + 1,
                )
                return True
            if not progreso:
                # 3 intervalos sin progreso → caída del nivel.
                logger.info(
                    "v6.16 F5: Nivel 1 caído tras ronda %d (sin progreso 15s).",
                    ronda + 1,
                )
                return False
            # Hay progreso pero faltan tareas → otra ronda.
            logger.info(
                "v6.16 F5: progreso detectado en ronda %d, continuando.",
                ronda + 1,
            )
        # Techo de seguridad: tras MAX_RONDAS sin completar todo, cae.
        logger.warning(
            "v6.16 F5: Nivel 1 agotó %d rondas sin completar todas las tareas.",
            MAX_RONDAS,
        )
        return False

    def _nivel2_proxy_zai(self, tareas: list) -> bool:
        """v6.16 F6 (criterio 40): procesa un lote de bloques en paralelo con ``ThreadPoolExecutor``.

        Reemplaza el bucle secuencial (1 bloque a la vez) por una ejecución
        paralela de hasta 5 llamadas HTTP simultáneas al proxy Z.ai. Cada
        thread ejecuta ``_procesar_bloque_nivel2(bloque)`` que hace 1
        intento de ``_enriquecer_con_proxy_zai()``. Si recibe 429, espera
        progreso (15s) y reintenta 1 vez. Si no hay progreso → return False
        (caída a Nivel 3 vía ``procesar_tarea``).

        Los bloques que fallan (por cualquier motivo) NO se completan aquí;
        ``procesar_tarea`` decide si reintenta Nivel 1 (429) o cae a Nivel 3.

        v7.2 F9 (item 9, invariante e): N2 (proxy Z.ai) NO escribe el
        estado ``waiting_for_agent`` en ``_daemon_status.json``. Solo N3
        (``_nivel3_subagentes``) puede escribir ese estado. Si N2 cae (429
        sostenido), la cascada cae a N3 que publica ``pending_tasks`` y el
        caller (``procesar_tarea``) marca ``waiting_for_agent``. N2 en sí
        no marca ese estado.

        Args:
            tareas: Lista de ThematicBlock pendientes.

        Returns:
            True si todas las tareas quedaron completas. False si alguna
            tarea falló (429 sostenido, W3 fallida tras MAX_ITER_W3, etc.).
        """
        if not tareas:
            return True
        # Reset del flag 429 antes de empezar (lo gestiona esta función,
        # no _enriquecer_con_proxy_zai que solo lo setea).
        CascadaAccesoLLM._ultimo_error_proxy_429 = False

        # v6.16 F6 (criterio 40): paralelismo con ThreadPoolExecutor(5).
        from concurrent.futures import ThreadPoolExecutor, as_completed
        # Lazy import para evitar dependencia circular.
        from contexto_zai.pipeline_w3 import CicloW3 as _W3

        # Idempotencia: filtrar tareas ya completas (no lanzar threads
        # innecesarios sobre bloques que otra ronda ya completó).
        pendientes = [
            t for t in tareas
            if not _W3._bloque_esta_completo(
                t, workspace_dir=self._workspace_dir
            )
        ]
        if not pendientes:
            return True

        max_workers = min(5, len(pendientes))
        resultados: dict = {}  # bloque -> (ok, was_429)
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(self._procesar_bloque_nivel2, b): b
                for b in pendientes
            }
            for future in as_completed(futures):
                bloque = futures[future]
                try:
                    ok, was_429 = future.result()
                except Exception as e:
                    logger.warning(
                        "CascadaAccesoLLM._nivel2_proxy_zai: excepción %s para %s",
                        e, getattr(bloque, "filename", str(bloque)),
                    )
                    ok, was_429 = False, False
                resultados[bloque.filename] = (ok, was_429)
                # Si el bloque se completó, refrescar checkpoint (criterio 35).
                if ok:
                    self._escribir_checkpoint()
                # Si el flag de 429 quedó activo en algún thread, propagarlo
                # al flag de clase para que ``procesar_tarea`` active el
                # retry-Nivel-1 (criterio 32). Es conservador: si ALGÚN
                # bloque vio 429, el lote cae por 429.
                if was_429:
                    CascadaAccesoLLM._ultimo_error_proxy_429 = True

        # Verificar que todas las tareas quedaron completas.
        completas = [
            t for t in tareas
            if _W3._bloque_esta_completo(
                t, workspace_dir=self._workspace_dir
            )
        ]
        return len(completas) == len(tareas)

    def _procesar_bloque_nivel2(self, bloque) -> tuple:
        """v6.16 F6 (criterio 40): procesa 1 bloque en Nivel 2 (worker del ThreadPool).

        Llama ``_enriquecer_con_proxy_zai()`` (1 intento). Si 429 → espera
        progreso (``_esperar_y_verificar_progreso()``). Si hay progreso →
        reintenta. Si no → return (False, True) (429 sin progreso, caída).

        Args:
            bloque: ThematicBlock a enriquecer.

        Returns:
            Tupla ``(ok, was_429)``:
            - ``ok=True`` si el bloque quedó completo.
            - ``ok=False, was_429=True`` si cayó por 429 sostenido.
            - ``ok=False, was_429=False`` si cayó por otra razón (W3, JSON,
              HTTP != 429, etc.) — caída directa a Nivel 3.

        Nota sobre thread-safety: ``_ultimo_error_proxy_429`` es un atributo
        de clase compartido entre threads. Cada worker lo resetea antes de
        su llamada y captura su valor inmediatamente después. La race window
        es estrecha y el comportamiento conservador (propagar 429 al lote
        si ALGÚN thread lo vio) previene pérdida de señales 429.
        """
        # Lazy import para evitar dependencia circular.
        from contexto_zai.pipeline_w3 import CicloW3 as _W3
        # Idempotencia: si otra ronda ya completó este bloque, ok.
        if _W3._bloque_esta_completo(
            bloque, workspace_dir=self._workspace_dir
        ):
            return (True, False)
        # Reset del flag 429 antes de mi llamada (mi sección crítica).
        CascadaAccesoLLM._ultimo_error_proxy_429 = False
        try:
            ok = _enriquecer_con_proxy_zai(
                bloque, workspace_dir=self._workspace_dir, llm=self._llm
            )
        except Exception as e:
            logger.warning(
                "CascadaAccesoLLM._procesar_bloque_nivel2: excepción %s para %s",
                e, getattr(bloque, "filename", str(bloque)),
            )
            return (False, False)
        # Capturar el flag inmediatamente (mi sección crítica).
        was_429 = bool(CascadaAccesoLLM._ultimo_error_proxy_429)

        if ok:
            return (True, False)
        if not was_429:
            # Falló por otra razón (W3, JSON parse, HTTP != 429, etc.) → Nivel 3.
            logger.info(
                "CascadaAccesoLLM._procesar_bloque_nivel2: %s falló por razón "
                "distinta a 429, caída a Nivel 3.",
                getattr(bloque, "filename", str(bloque)),
            )
            return (False, False)
        # 429: polling de progreso (15s).
        progreso = self._esperar_y_verificar_progreso()
        if not progreso:
            logger.info(
                "CascadaAccesoLLM._procesar_bloque_nivel2: sin progreso tras 429 "
                "para %s, return (False, True) (caída a Nivel 3).",
                getattr(bloque, "filename", str(bloque)),
            )
            return (False, True)
        logger.info(
            "CascadaAccesoLLM._procesar_bloque_nivel2: progreso detectado tras "
            "429, reintentando %s.",
            getattr(bloque, "filename", str(bloque)),
        )
        # Reset del flag antes de reintentar.
        CascadaAccesoLLM._ultimo_error_proxy_429 = False
        try:
            ok = _enriquecer_con_proxy_zai(
                bloque, workspace_dir=self._workspace_dir, llm=self._llm
            )
        except Exception as e:
            logger.warning(
                "CascadaAccesoLLM._procesar_bloque_nivel2 (retry): %s", e
            )
            return (False, True)
        was_429_retry = bool(CascadaAccesoLLM._ultimo_error_proxy_429)
        return (bool(ok), was_429_retry)

    def _nivel3_subagentes(self, tareas: list) -> bool:
        """Nivel 3: subagentes del agente CZAI — v6.17 F2 + D1; v7.9 F6:
        regla N3-TERMINAL (C-09.k1 / BC-09.2 / BC-09.3).

        El proceso Python NO puede invocar el Task tool directamente. Pero
        puede publicar pending_tasks y devolver el control al agente CZAI
        para que las ejecute. Ese es el "mecanismo que el proceso tenga
        para invocar subagentes" (plan F2).

        Para cada bloque en Nivel 3:

        1. Construir el prompt con ``PROMPT_FUSIONADO_W1W2W3`` (el mismo
           prompt fusionado W1+W2+W3 que usa Nivel 2 al llamar al proxy).
        2. v7.9 F6 (BC-09.2): persistir la pT v2.0 en el MISMO acto de
           resolución vía el módulo único ``pending_tasks.py`` — con el
           prompt construido, el ``baremo_aplicado`` del endpoint de
           bloque (el baremo viaja en la pT que el agente recibe:
           auto-validación por instrucción, sin segunda llamada LLM —
           BC-09.3) y la INSTRUCCIÓN de terminación N3-terminal: al
           resolver, el agente persiste la pT como ``resuelta`` con
           ``resuelta_por="N3_agente"`` SIN re-invocar endpoint ni pasar
           de nuevo por el Crítico (0 iteraciones adicionales). El lado
           bucle (no re-entrada al despacho del W3) se materializa y
           verifica en F5 (I-b).
        3. Propagar la ``SubagentTask`` en ``self._pending_tasks``
           (compat v7.5: el caller P10 la propaga a
           ``OrchestratorResult.pending_tasks``).

        v7.9 F6 (I-5): contrato honesto de retorno — devuelve ``False``
        (bool); nunca un objeto en el slot booleano (v7.8 retornaba la
        task dentro del bucle — defecto H3/I-5 corregido).

        Nivel 3 no llama al proxy: si lo hiciera, sería Nivel 2. Nivel 3
        publica/persiste pending_tasks para que el agente CZAI las
        resuelva con Task tool.

        v7.2 F9 (item 9, invariante e): N3 es el ÚNICO nivel de la
        cascada autorizado a publicar ``pending_tasks`` cuyo efecto es
        que el caller (en ``pipeline.py`` P10 o
        ``pipeline_archivos.py`` iteración 2) marque
        ``status="waiting_for_agent"`` en ``_daemon_status.json`` tras
        detectar ``cascada_pending_tasks`` no vacío. N1
        (``_nivel1_worker_bun``) y N2 (``_nivel2_proxy_zai``) NO
        publican pending_tasks ni marcan ese estado — si caen, el
        control retorna a ``procesar_tarea`` que decide reintentar o
        caer a N3. La regla A5 del worklog canónico (sesión 18)
        formaliza la autonomía del agente CZAI: lee
        ``_daemon_status.json["status"]`` y, si es
        ``"waiting_for_agent"``, ejecuta las pending_tasks
        automáticamente (sin pedir permiso al Director).

        Args:
            tareas: Lista de ThematicBlock pendientes que Ni Nivel 1 ni
                Nivel 2 pudieron completar.

        Returns:
            True si no hay tareas que procesar. False si hay pending_tasks
            publicadas/persistidas para que el agente CZAI las procese
            con Task tool (y el bucle D7 las reintente con feedback hasta
            ``MAX_ITER_D7=5``).
        """
        if not tareas:
            return True

        from contexto_zai.models import SubagentTask
        # Lazy import para evitar dependencia circular.
        from contexto_zai.pipeline_w3 import PROMPT_FUSIONADO_W1W2W3
        # v7.9 F6 (BC-09.2): módulo único de persistencia de pT (F1.a).
        from contexto_zai.pending_tasks import (
            ORDEN_BLOQUES,
            PendingTasksStore,
            construir_pt_v2,
        )
        try:
            from contexto_zai.config import (
                RESUMEN_ETIQUETAS_PROHIBIDAS,
                RESUMEN_MAX_CHARS,
                RESUMEN_MIN_CHARS,
            )
        except ImportError:
            RESUMEN_MIN_CHARS, RESUMEN_MAX_CHARS = 600, 900
            RESUMEN_ETIQUETAS_PROHIBIDAS = ()

        ws = Path(self._workspace_dir)
        store = PendingTasksStore(ws)

        # v6.17 F2 + D1: Nivel 3 publica pending_tasks con el prompt
        # construido con PROMPT_FUSIONADO_W1W2W3. El agente CZAI las procesa
        # con Task tool (mecanismo que el proceso tiene para invocar
        # subagentes). Nivel 3 no llama al proxy directamente.
        for tarea in tareas:
            filename = getattr(tarea, "filename", "")
            block_id = filename.replace(".md", "")
            bloque_path = ws / filename

            # 1. Construir el prompt con PROMPT_FUSIONADO_W1W2W3.
            #    Leer el bloque del disco para incluir su contenido en el prompt.
            bloque_content = ""
            try:
                if bloque_path.exists():
                    bloque_content = bloque_path.read_text(
                        encoding="utf-8", errors="ignore"
                    )
                    max_chars = 50000
                    if len(bloque_content) > max_chars:
                        bloque_content = (
                            bloque_content[:max_chars]
                            + "\n...(contenido truncado)..."
                        )
            except Exception as e:
                logger.warning(
                    "v6.17 F2: Nivel 3 no pudo leer bloque %s: %s", filename, e,
                )

            prompt = PROMPT_FUSIONADO_W1W2W3.format(bloque_content=bloque_content)

            # 2. v7.9 F6 (BC-09.2/BC-09.3): persistir la pT v2.0 COMPLETA en
            #    el mismo acto vía el módulo único, con baremo del endpoint
            #    de bloque e instrucción de terminación N3-terminal.
            baremo_bloque = {
                "min_len": RESUMEN_MIN_CHARS,
                "max_len": RESUMEN_MAX_CHARS,
                "secciones": [],
                "prohibidos": list(RESUMEN_ETIQUETAS_PROHIBIDAS),
            }
            try:
                pt = construir_pt_v2(
                    task_id=f"enriquecer_{block_id}",
                    tipo="enriquecer_bloque",
                    endpoint="/generar-resumen-bloque",
                    orden=ORDEN_BLOQUES,
                    prompt=prompt,
                    datos_entrada={"filename": filename},
                    contexto={
                        "filename": filename,
                        "chat_label": "cascada_n3",
                        "workspace_dir": str(ws),
                    },
                    baremo_aplicado=baremo_bloque,
                    creada_por="cascada",
                    purpose=f"v7.9.nivel3.{filename}",
                    terminacion_n3_terminal=True,
                )
                store.alta(pt)
            except Exception as e:
                logger.warning(
                    "v7.9 F6: persistencia de la pT de bloque %s falló: %s",
                    block_id, e,
                )
                pt = None

            # 3. Compat v7.5: propagar la SubagentTask al caller (P10/P17).
            #    El ``context`` de compat lleva el mismo ``contexto`` v2.0
            #    de la pT (incluye terminación N3-terminal).
            self._pending_tasks.append(
                SubagentTask(
                    task_id=f"enriquecer_{block_id}",
                    purpose=f"v7.9.nivel3.{filename}",
                    prompt=prompt,
                    context=dict((pt or {}).get("contexto")
                                 or {"filename": filename,
                                     "chat_label": "cascada_n3"}),
                )
            )

        # 4. v7.6.1 Bug 5 (conservado): la cascada marca waiting_for_agent en
        #    _daemon_status.json cuando cae a N3 — el agente debe ser
        #    notificado de que tiene que actuar.
        try:
            import json as _json_n3
            import time as _time_n3
            from datetime import datetime, timezone as _tz_n3
            _ds_path = ws / "_daemon_status.json"
            _ds = {
                "status": "waiting_for_agent",
                "motivo": "cascada_cayo_a_N3",
                "timestamp": int(_time_n3.time()),
                "updated_at": datetime.now(_tz_n3.utc).isoformat(),
            }
            _ds_path.write_text(
                _json_n3.dumps(_ds, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            logger.warning(
                "v7.6.1 Bug5: cascada cayó a N3 — _daemon_status.json "
                "marcado waiting_for_agent (motivo=cascada_cayo_a_N3)."
            )
        except Exception as _e_n3:
            logger.warning("v7.6.1 Bug5: no se pudo marcar waiting_for_agent: %s", _e_n3)

        # 5. v7.9 F6 (I-5): contrato honesto de retorno — False (bool).
        return False

    def _esperar_y_verificar_progreso(self) -> bool:
        """Polling fijo de ``CASCADA_INTERVALO_PROGRESO``s × ``CASCADA_UMBRAL_SIN_PROGRESO``.

        Usa ``AuditorWorkspace.auditar_completitud()`` para contar completados.
        Si en 3 intervalos consecutivos (5s cada uno = 15s total) no hay
        nuevo bloque completo → devuelve False (nivel caído). Si hay
        progreso en algún intervalo → devuelve True inmediatamente.

        Returns:
            True si se detectó progreso (al menos un bloque nuevo completo).
            False si tras 15s no hay progreso (caída del nivel).
        """
        from contexto_zai.config import (
            CASCADA_INTERVALO_PROGRESO as _INTERVALO,
            CASCADA_UMBRAL_SIN_PROGRESO as _UMBRAL,
        )
        try:
            audit = AuditorWorkspace.auditar_completitud(self._workspace_dir)
        except Exception as e:
            logger.warning(
                "CascadaAccesoLLM._esperar_y_verificar_progreso: audit inicial falló: %s",
                e,
            )
            return False
        prev_completos = set(audit.get("completos", []))
        for i in range(_UMBRAL):
            time.sleep(_INTERVALO)
            try:
                audit = AuditorWorkspace.auditar_completitud(self._workspace_dir)
            except Exception as e:
                logger.warning(
                    "CascadaAccesoLLM._esperar_y_verificar_progreso: audit falló: %s",
                    e,
                )
                return False
            curr_completos = set(audit.get("completos", []))
            nuevos = curr_completos - prev_completos
            if nuevos:
                logger.info(
                    "CascadaAccesoLLM: progreso detectado (+%d completos): %s",
                    len(nuevos), sorted(nuevos),
                )
                return True
            prev_completos = curr_completos
        logger.info(
            "CascadaAccesoLLM: sin progreso tras %d×%ds = %ds. Caída del nivel.",
            _UMBRAL, _INTERVALO, _UMBRAL * _INTERVALO,
        )
        return False

    def get_pending_tasks(self) -> list:
        """Devuelve las ``pending_tasks`` acumuladas durante P14.

        Se rellenan en Nivel 3 (subagentes). El llamador (típicamente
        ``_enriquecer_bloques_con_fallback`` o ``_enriquecer_bloques_post_run``)
        las propaga al ``OrchestratorResult.pending_tasks`` para que el
        agente CZAI las ejecute con Task tool.

        Returns:
            Lista de SubagentTask pendientes (vacía si todas las tareas
            se completaron en Nivel 1 o Nivel 2).
        """
        return self._pending_tasks
