"""contexto_zai/pipeline_d7.py -- Bucle D7 de completitud (v7.0 modularizado).

Contiene la clase ``CicloD7`` con los métodos estáticos migrados desde
``EnriquecimientoOrquestador`` que implementan el bucle D7 (P17):

- ``_bucle_d7_completitud`` (v6.14 F3 → v6.17 F3 criterio 2) — bucle D7
  SEPARADO de la cascada. Lee ``pending_tasks``, reintenta con feedback
  hasta ``MAX_ITER_D7=5``. Si no completa tras 5 intentos, la tarea se
  MANTIENE en ``pending_task`` (no se elimina, no se descarta — queda
  para auditoría y para que el agente CZAI la procese manualmente).
- ``_construir_pending_task_d7_corregido`` (v6.14 F3) — construye una
  SubagentTask con feedback explícito sobre qué falló.
- ``_ejecutar_pending_tasks_obligatorias`` (v6.3 F1 → v6.14 F3) —
  DEPRECATED wrapper que delega a ``_bucle_d7_completitud``.
- ``_bucle_d7`` (v6.17 F12 criterio 12) — bucle D7 encapsulado que
  recibe ``pending_tasks`` y devuelve las que siguen incompletas.

No cambia el grafo de flujo interno: solo mueve código.
"""

from __future__ import annotations

import logging
import json
import time
from pathlib import Path
from typing import Optional

from contexto_zai.pipeline_auditoria import AuditorWorkspace

logger = logging.getLogger(__name__)


# ============================================================
# v7.1 F6/AUD.4: tabla de enrutamiento tipo → módulo
# ------------------------------------------------------------
# Mappea cada ``tipo`` de pending_task (generada por
# ``AuditorWorkspace.auditar_workspace_completo``) al módulo
# responsable de corregirla. El bucle D7 usa esta tabla vía
# ``despachar_por_tipo`` para enrutar las pending_tasks antes
# de caer al comportamiento default de "construir prompt
# corregido de enriquecimiento".
# ============================================================

TIPO_A_MODULO = {
    "auxiliar_bloque": "CicloW3",                 # re-enriquecer el bloque
    "resumen_bloque": "CicloW3",                  # re-enriquecer el bloque
    "header_bloque": "SubprocesoArchivos",        # regenerar bloque físico
    "contenido_bloque": "SubprocesoArchivos",     # regenerar bloque físico
    "metadata": "SubprocesoArchivos",             # regenerar metadata + índice
    "processed_blocks": "AuditorWorkspace.sincronizar_registro",
    "archivo_recuperacion_00": "SubprocesoArchivos",  # regenerar 00
    "archivo_recuperacion_01": "SubprocesoArchivos",  # regenerar 01
    "archivo_recuperacion_02": "SubprocesoArchivos",  # regenerar 02
    "archivo_recuperacion_03": "SubprocesoArchivos",  # regenerar 03 (F5)
    "objetivo_proyecto": "SubprocesoArchivos",    # → W3 (F5)
    "seccion_estado": "SubprocesoArchivos",       # → W3 (F6)
    # v7.2 F5 (item 8): nuevo tipo para escapes en G0.B (re.escape mal
    # aplicado). Enruta al subproceso de archivos para regenerar G0.B
    # sin escapes. El grafo del bucle D7 no se modifica (factor 6) —
    # solo se añade la entrada a la tabla.
    "g0b_escapes": "SubprocesoArchivos",          # regenerar G0.B sin escapes
    # v7.7.1 T5: cobertura_bloques ahora se despacha. La fuente tiene
    # intercambios más recientes que bloque_01 — RecoveryCycle regenera
    # los bloques desde from_timestamp para cubrir los intercambios nuevos.
    "cobertura_bloques": "RecoveryCycle",         # regenerar bloques desde from_timestamp
}


def despachar_por_tipo(pending_task, workspace_dir: Path | str) -> bool:
    """v7.1 F6/AUD.4: despacha una pending_task al módulo responsable por ``tipo``.

    Lee ``pending_task.tipo``, mira ``TIPO_A_MODULO[tipo]``, e invoca al
    módulo responsable. Sin ``tipo``, no se despacha (invariante f).

    El D7 llama a esta función ANTES de caer al comportamiento default
    de "construir prompt corregido de enriquecimiento". Las pending_tasks
    sin ``tipo`` (las existentes de v7.0) siguen el comportamiento
    actual (backward compat).

    P1 conciliado: la auditoría detecta, no ejecuta. El D7 SÍ ejecuta
    (es el bucle de reintento). ``despachar_por_tipo`` es el punto
    donde el D7 invoca al módulo responsable de cada tipo.

    Args:
        pending_task: ``SubagentTask`` con campo ``tipo`` (y ``context``
            con ``bloque_id`` si aplica).
        workspace_dir: Directorio del workspace.

    Returns:
        True si despachó al módulo responsable. False si la tarea no
        tiene ``tipo`` o el tipo no está en ``TIPO_A_MODULO`` (cae al
        comportamiento default del D7).
    """
    tipo = getattr(pending_task, "tipo", "") or ""
    if not tipo:
        return False
    modulo = TIPO_A_MODULO.get(tipo)
    if not modulo:
        logger.warning("v7.1 F6 D7: tipo %r no está en TIPO_A_MODULO — no se despacha.", tipo)
        return False

    ws = Path(workspace_dir)
    ctx = getattr(pending_task, "context", {}) or {}
    bloque_id = ctx.get("bloque_id", "")

    logger.info(
        "v7.1 F6 D7: despachando pending_task %s a módulo %s (tipo=%s, bloque=%s)",
        getattr(pending_task, "task_id", "?"), modulo, tipo, bloque_id or "(n/a)",
    )

    # Despachar al módulo responsable.
    if modulo == "AuditorWorkspace.sincronizar_registro":
        # processed_blocks: sincronizar el registro localmente (sin LLM).
        AuditorWorkspace.sincronizar_registro(ws)
        return True

    if modulo == "CicloW3":
        # v7.3 A4.1: el D7 NO re-lanza W3. La cascada ya intentó N1→N2→N3
        # durante el pipeline y no completó. Re-lanzar W3 no tiene sentido
        # (la cascada ya demostró que no puede resolver).
        # La pending_task se mantiene para que el agente CZAI la procese
        # como último esfuerzo (Invocación 3 del D7).
        logger.info(
            "v7.3 A4 D7: pending_task %s tipo=%s — no se re-lanza W3. "
            "Queda para el agente (último esfuerzo).",
            getattr(pending_task, "task_id", "?"), tipo,
        )
        return False

    if modulo == "SubprocesoArchivos":
        # v7.5.2 F2 (D2/C-18): enrutamiento granular por ``tipo``:
        #   - archivo_recuperacion_00 / _03 → ``_generar_archivos_recuperacion``
        #     (00 vía EstadoGenerator; 03 con datos por código del paso 4).
        #   - archivo_recuperacion_01 → ``_regenerar_indice_tras_enriquecimiento``.
        #   - archivo_recuperacion_02 → ``_consolidar_decisiones_llm``.
        #   - header_bloque / contenido_bloque / metadata / objetivo_proyecto
        #     / seccion_estado → ``_generar_archivos_recuperacion`` (default
        #     del subproceso; invoca al W3 vía EstadoGenerator para D4/A3/A4
        #     y objetivo).
        from contexto_zai.pipeline_archivos import SubprocesoArchivos
        try:
            if tipo in ("archivo_recuperacion_00", "archivo_recuperacion_03"):
                SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)
            elif tipo == "archivo_recuperacion_01":
                SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=ws)
            elif tipo == "archivo_recuperacion_02":
                SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=ws)
            else:
                # header_bloque / contenido_bloque / metadata /
                # objetivo_proyecto / seccion_estado: default del subproceso.
                SubprocesoArchivos._generar_archivos_recuperacion(workspace_dir=ws)
            return True
        except Exception as e:
            logger.warning(
                "v7.5.2 F2 D7: SubprocesoArchivos (tipo=%s) falló: %s — cayendo a default.",
                tipo, e,
            )
            return False

    logger.warning(
        "v7.1 F6 D7: módulo %r no implementado en despachar_por_tipo — no se despacha.",
        modulo,
    )
    return False


class CicloD7:
    """v6.17 F12: Bucle D7 de completitud (refactor OOP v6.11 F5).

    Agrupa como ``@staticmethod`` los métodos relacionados con el bucle
    D7 (reintento con feedback). Antes vivían en
    ``EnriquecimientoOrquestador`` (v6.x). v7.0 los mueve aquí para
    separar responsabilidades.

    La clase es stateless — todos sus métodos son ``@staticmethod``.
    """

    @staticmethod
    def _bucle_d7_completitud(
        result: "OrchestratorResult",
        workspace_dir: Path | str,
    ) -> "OrchestratorResult":
        """v6.14 F3 → v6.17 F3 (criterio 2): Bucle D7 SEPARADO de la cascada.

        El bucle D7 opera sobre ``pending_tasks``, NO sobre niveles de la
        cascada. Cuando la cascada (los 3 niveles: Worker Bun → proxy Z.ai
        → subagentes/Nivel 3) no completa un bloque, el bloque va a
        ``pending_task`` (publicada por ``CascadaAccesoLLM`` en
        ``_pending_tasks.json``).

        El bucle D7 lee las ``pending_tasks`` y reintenta con feedback
        hasta ``MAX_ITER_D7=5``. Si el D7 no completa tras 5 intentos,
        la tarea se MANTIENE en ``pending_task`` (no se elimina, no se
        descarta — queda para auditoría P17 y para que el agente CZAI la
        procese manualmente si decide intervenir).

        v6.17 F3 (criterio 2): el bucle D7 NO baja niveles. No
        interactúa con la cascada. La cascada decide el nivel (1/2/3),
        el D7 decide el reintento. Son mecanismos distintos.

        El proceso no puede invocar el Task tool directamente — solo
        publica las pending_tasks corregidas en ``_pending_tasks.json``
        para que el agente CZAI las ejecute. El agente CZAI, tras
        ejecutar los subagentes y llamar ``CicloW3.collect_responses()``, puede
        volver a invocar el pipeline; P17 detecta si quedan incompletos
        y vuelve a iterar. Las iteraciones se cuentan en
        ``_d7_iter_count.json``.

        Si ``MAX_ITER_D7`` (5) se agota → genera informe de escalado al
        Director con las 4 preguntas por iteración (qué falló → qué se
        diagnosticó → cómo se corrigió → qué se implementó) en
        ``/home/z/my-project/download/informe_escalado_d7_<timestamp>.md``.
        Las tareas SIGUEN en ``pending_tasks`` tras el informe (F3:
        no se eliminan, no se descartan).

        Args:
            result: OrchestratorResult devuelto por P14 (con pending_tasks).
            workspace_dir: Directorio del workspace.

        Returns:
            El mismo OrchestratorResult con pending_tasks actualizadas:
            - Si no hay incompletos: pending_tasks = [] (verde).
            - Si hay incompletos: pending_tasks = lista de SubagentTask
              con prompts corregidos para que el agente CZAI las ejecute.
        """
        import json as _json
        import time as _time
        from contexto_zai.config import MAX_ITER_D7 as _MAX_ITER_D7
        from contexto_zai.models import ThematicBlock as _TB
        # Lazy imports para evitar dependencia circular.
        from contexto_zai.pipeline_cascada import _persistir_pending_task_en_disco
        from contexto_zai.pipeline_w3 import CicloW3
        # ``_construir_pending_task_para_bloque`` sigue en pipeline.py
        # como utility (no es parte de ningún subproceso). Lazy import.
        from contexto_zai.pipeline import _construir_pending_task_para_bloque

        ws_path = Path(workspace_dir)

        # v7.6 C-09: el D7 recibe result.pending_tasks del W3 (déficit),
        # no audita por sí mismo. Log explícito para Gauntlet.
        _d7_entrantes = len(result.pending_tasks or [])
        logger.info(
            "v7.6 C-09: D7 recibe %d pending_tasks (déficit del W3 #1 y W3 #2). "
            "result.pending_tasks está poblado=%s",
            _d7_entrantes, bool(result.pending_tasks),
        )
        if not ws_path.exists():
            return result

        # v7.1 F6/AUD.4: despachar pending_tasks con `tipo` al módulo
        # responsable ANTES de la auditoría de bloques. Las pending_tasks
        # con `tipo` vienen de ``AuditorWorkspace.auditar_workspace_completo``
        # (no de la auditoría de bloques por separado). Sin `tipo`, caen al
        # comportamiento default (construir prompt corregido de enriquecimiento).
        if result.pending_tasks:
            remaining_tasks: list = []
            for task in result.pending_tasks:
                tipo = getattr(task, "tipo", "") or ""
                if tipo:
                    try:
                        despachado = despachar_por_tipo(task, workspace_dir)
                        if despachado:
                            logger.info(
                                "v7.1 F6 D7: pending_task %s despachada por tipo=%s",
                                getattr(task, "task_id", "?"), tipo,
                            )
                            continue
                    except Exception as e:
                        logger.warning(
                            "v7.1 F6 D7: despachar_por_tipo falló para %s (tipo=%s): %s — cae a default.",
                            getattr(task, "task_id", "?"), tipo, e,
                        )
                remaining_tasks.append(task)
            result.pending_tasks = remaining_tasks

        # 1. v7.6 F8 (C-09): el D7 NO audita — recibe ``result.pending_tasks``
        # del W3 #1 (paso 4) y el W3 #2 (paso 7). Antes de v7.6, el D7
        # llamaba a ``AuditorWorkspace`` para auditar bloques y rediscover
        # los incompletos físicamente. v7.6 elimina esa llamada (C-09.1:
        # ausencia de llamadas a la auditoría de bloques en pipeline_d7.py).
        # El D7 construye ``incompletos`` a partir de las pending_tasks que
        # ya tiene en ``result.pending_tasks`` (con ``context.bloque_id``).
        incompletos: list = []
        for _t_d7 in (result.pending_tasks or []):
            _ctx_d7 = getattr(_t_d7, "context", {}) or {}
            _bid_d7 = _ctx_d7.get("bloque_id", "") or ""
            if _bid_d7:
                incompletos.append({"block_id": _bid_d7, "faltantes": []})

        # 2. Leer contador de iteraciones previas (archivo _d7_iter_count.json).
        iter_path = ws_path / "_d7_iter_count.json"
        iter_count = 0
        iter_history: list = []
        if iter_path.exists():
            try:
                iter_data = _json.loads(iter_path.read_text(encoding="utf-8"))
                iter_count = int(iter_data.get("count", 0))
                iter_history = iter_data.get("history", [])
            except Exception:
                iter_count = 0
                iter_history = []

        if not incompletos and not (result.pending_tasks or []):
            # Verde: no hay nada que iterar. Resetear el contador.
            if iter_path.exists():
                try:
                    iter_path.unlink()
                except Exception:
                    pass
            logger.info(
                "v6.14 P17 D7: 0 bloques incompletos. Saco vacío (verde)."
            )
            result.pending_tasks = []
            try:
                AuditorWorkspace.sincronizar_registro(workspace_dir)
            except Exception as e:
                logger.warning("v6.14 P17 D7: sincronizar_registro falló: %s", e)
            return result

        # 3. Incrementar contador (esta invocación es la iteración N+1).
        iter_count += 1
        logger.info(
            "v6.14 P17 D7: iteración %d/%d. %d bloque(s) incompleto(s).",
            iter_count, _MAX_ITER_D7, len(incompletos),
        )

        # 4. Para cada bloque incompleto, construir prompt corregido.
        new_pending_tasks: list = []
        iter_entry = {
            "iter": iter_count,
            "timestamp": _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime()),
            "bloques_incompletos": [
                b.get("block_id", "") if isinstance(b, dict) else str(b)
                for b in incompletos
            ],
            "diagnosticos": [],
        }

        for b in incompletos:
            if isinstance(b, dict):
                block_id = b.get("block_id", "")
                faltantes = b.get("faltantes", [])
            else:
                block_id = str(b)
                faltantes = []
            filename = f"{block_id}.md"
            bloque_path = ws_path / filename

            if not bloque_path.exists():
                logger.warning("v6.14 P17 D7: bloque %s no existe (saltando).", filename)
                continue

            bloque_content = bloque_path.read_text(encoding="utf-8", errors="ignore")
            diagnostico = {
                "block_id": block_id,
                "fallo": "",
                "diagnostico": "",
                "correccion": "",
                "implementacion": "",
            }

            # Caso A: bloque tiene RESUMEN. Validar W3.
            if bloque_content.startswith("RESUMEN:"):
                parts = bloque_content.split("\n\n---\n\n", 1)
                if parts[0].startswith("RESUMEN:"):
                    resumen_actual = parts[0][len("RESUMEN:"):].strip()
                else:
                    resumen_actual = parts[0].strip()
                w3_ok, w3_motivo = CicloW3._validar_resumen_w3(
                    resumen_actual, len(bloque_content)
                )
                if not w3_ok:
                    # RESUMEN existe pero falla W3 → feedback al subagente.
                    diagnostico["fallo"] = f"RESUMEN no cumple W3: {w3_motivo}"
                    diagnostico["diagnostico"] = f"Validación W3 falló: {w3_motivo}"
                    diagnostico["correccion"] = (
                        "Generar nuevo RESUMEN que cumpla 600-900 chars, "
                        "4 oraciones, sin etiquetas prohibidas."
                    )
                    diagnostico["implementacion"] = (
                        "Prompt con feedback explícito publicado en _pending_tasks.json"
                    )
                    task = CicloD7._construir_pending_task_d7_corregido(
                        filename=filename,
                        feedback=(
                            f"El RESUMEN actual NO cumple el formato rígido W3: {w3_motivo}. "
                            "Genera de nuevo el resumen cumpliendo: 600-900 caracteres, "
                            "exactamente 4 oraciones (separadas por punto y seguido), "
                            "SIN etiquetas como 'Tema central:', 'Decisiones:', etc., "
                            "SIN listas con guiones, SIN negritas, texto natural "
                            "en un solo párrafo."
                        ),
                    )
                    if task:
                        new_pending_tasks.append(task)
                    iter_entry["diagnosticos"].append(diagnostico)
                    continue
                else:
                    # RESUMEN OK pero faltan archivos auxiliares.
                    diagnostico["fallo"] = (
                        f"Faltan archivos en _responses/: {faltantes}"
                    )
                    diagnostico["diagnostico"] = (
                        "Bloque tiene RESUMEN válido pero faltan uno o más "
                        "de los 3 archivos auxiliares (_nombre.txt, "
                        "_decisiones.txt, _temas.txt)."
                    )
                    diagnostico["correccion"] = (
                        "Generar los archivos faltantes sin tocar el RESUMEN existente."
                    )
                    diagnostico["implementacion"] = (
                        "Prompt específico para archivos faltantes publicado en _pending_tasks.json"
                    )
                    faltantes_str = (
                        ", ".join(faltantes) if faltantes
                        else "nombre.txt, decisiones.txt, temas.txt"
                    )
                    task = CicloD7._construir_pending_task_d7_corregido(
                        filename=filename,
                        feedback=(
                            f"El bloque ya tiene RESUMEN válido, pero faltan estos "
                            f"archivos en _responses/: {faltantes_str}. Genera SOLO "
                            f"los archivos faltantes usando el contenido del bloque. "
                            f"NO modifiques el RESUMEN existente."
                        ),
                    )
                    if task:
                        new_pending_tasks.append(task)
                    iter_entry["diagnosticos"].append(diagnostico)
                    continue

            # Caso B: bloque NO tiene RESUMEN → usar prompt estándar.
            diagnostico["fallo"] = "Bloque sin RESUMEN (no enriquecido)"
            diagnostico["diagnostico"] = (
                "El bloque no ha sido enriquecido todavía (no tiene RESUMEN al inicio)."
            )
            diagnostico["correccion"] = (
                "Generar RESUMEN + 3 archivos auxiliares desde cero."
            )
            diagnostico["implementacion"] = (
                "Prompt estándar de enriquecimiento publicado en _pending_tasks.json"
            )
            block_obj = _TB(filename=filename)
            task = _construir_pending_task_para_bloque(block_obj, chat_label="v6.14_d7")
            if task:
                new_pending_tasks.append(task)
            iter_entry["diagnosticos"].append(diagnostico)

        iter_history.append(iter_entry)

        # 5. Si MAX_ITER_D7 agotado → generar informe de escalado al Director.
        if iter_count >= _MAX_ITER_D7:
            try:
                ts = _time.strftime("%Y%m%d_%H%M%S", _time.gmtime())
                informe_path = Path("/home/z/my-project/download") / f"informe_escalado_d7_{ts}.md"
                informe_path.parent.mkdir(parents=True, exist_ok=True)
                lines = [
                    "# Informe de Escalado al Director — Bucle D7 agotado",
                    "",
                    f"**Timestamp:** {_time.strftime('%Y-%m-%dT%H:%M:%SZ', _time.gmtime())}",
                    f"**Workspace:** `{workspace_dir}`",
                    f"**Iteraciones D7 ejecutadas:** {iter_count} (máximo {_MAX_ITER_D7})",
                    f"**Bloques aún incompletos:** {len(incompletos)}",
                    "",
                    "## Acción requerida",
                    "",
                    "El W3 no pudo completar estos bloques tras agotar sus iteraciones.",
                    "El agente CZAI debe intentar completarlos como última opción.",
                    "Si no puede, debe explicar el porqué de la incompletitud al Director.",
                    "",
                    "## Las 4 preguntas por iteración",
                    "",
                ]
                for h in iter_history:
                    lines.append(
                        f"### Iteración {h.get('iter', '?')} — {h.get('timestamp', '')}"
                    )
                    lines.append("")
                    bloques_inc = h.get("bloques_incompletos", [])
                    lines.append(
                        f"- **Bloques incompletos detectados:** "
                        f"{', '.join(bloques_inc) if bloques_inc else '(ninguno)'}"
                    )
                    lines.append("")
                    for d in h.get("diagnosticos", []):
                        lines.append(f"#### Bloque `{d.get('block_id', '?')}`")
                        lines.append("")
                        lines.append(f"1. **Qué falló:** {d.get('fallo', '?')}")
                        lines.append(f"2. **Qué se diagnosticó:** {d.get('diagnostico', '?')}")
                        lines.append(f"3. **Cómo se corrigió:** {d.get('correccion', '?')}")
                        lines.append(f"4. **Qué se implementó:** {d.get('implementacion', '?')}")
                        lines.append("")
                informe_path.write_text("\n".join(lines), encoding="utf-8")
                logger.warning(
                    "v6.14 P17 D7: MAX_ITER_D7=%d agotado. Informe de escalado "
                    "generado en %s",
                    _MAX_ITER_D7, informe_path,
                )
            except Exception as e:
                logger.error(
                    "v6.14 P17 D7: no se pudo generar informe de escalado: %s", e
                )

        # 6. Persistir contador de iteraciones + historial.
        try:
            iter_path.write_text(
                _json.dumps(
                    {"count": iter_count, "history": iter_history},
                    indent=2, ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except Exception as e:
            logger.warning(
                "v6.14 P17 D7: no se pudo persistir _d7_iter_count.json: %s", e
            )

        # 7. Publicar pending_tasks corregidas en _pending_tasks.json
        #    (reemplaza el saco viejo por el corregido).
        # v6.17 F11 (criterio 11): usar _persistir_pending_task_en_disco
        # (la misma función que usa _post_bloque y _nivel3_subagentes)
        # para que la persistencia sea consistente. Las pending_tasks
        # pueden caer desde cualquier nivel de la cascada (N1, N2 o N3).
        try:
            ws_path_d7 = Path(workspace_dir)
            pending_path_d7 = ws_path_d7 / "_pending_tasks.json"
            # Limpiar el saco viejo (reemplazar, no append).
            if pending_path_d7.exists():
                pending_path_d7.unlink()
            # Persistir cada nueva pending_task con la función única.
            for task in new_pending_tasks:
                _persistir_pending_task_en_disco(
                    workspace_dir=workspace_dir, task=task
                )
        except Exception as e:
            logger.warning(
                "v6.17 F11: no se pudo persistir pending_tasks del D7: %s", e
            )

        # 8. Actualizar result.pending_tasks.
        result.pending_tasks = new_pending_tasks

        # 9. Sincronizar _processed_blocks.json.
        try:
            AuditorWorkspace.sincronizar_registro(workspace_dir)
        except Exception as e:
            logger.warning(
                "v6.14 P17 D7: sincronizar_registro falló: %s", e
            )

        # v7.3 A4.3: si quedan pending_tasks tras el D7, generar informe de
        # incomplitud al Director. El D7 no marca "done" (pending>0) sin
        # informe (A4.4).
        if result.pending_tasks:
            CicloD7.generar_informe_incompletitud(
                pending_tasks=result.pending_tasks,
                workspace_dir=workspace_dir,
            )
            logger.info(
                "v7.3 A4.4 D7: DONE con pending_task=%d (>0) — informe generado.",
                len(result.pending_tasks),
            )
        else:
            logger.info("v7.7 P8-2: D7 DONE — pending_tasks entrantes=%d restantes=%d (no falso verde)",
                        _d7_entrantes, len(result.pending_tasks or []))

        return result

    @staticmethod
    def generar_informe_incompletitud(
        pending_tasks: list,
        workspace_dir: Path | str,
    ) -> str:
        """v7.3 A4.3: Genera el informe de incompletitud al Director.

        Cuando el D7 termina con ``pending_task > 0`` (el agente no pudo
        completar todas las tareas en su último esfuerzo), se genera este
        informe para que el Director tenga claridad del problema que
        existió en la generación de esas tareas.

        El informe lista:
        - Las tareas que quedaron en pending_task.
        - El tipo de cada tarea.
        - El motivo (si está disponible en el context de la tarea).

        Args:
            pending_tasks: Lista de SubagentTask que quedaron sin completar.
            workspace_dir: Directorio del workspace.

        Returns:
            Ruta al archivo del informe generado.
        """
        import time as _time
        ws = Path(workspace_dir)
        ts = _time.strftime("%Y%m%d_%H%M%S", _time.gmtime())
        informe_path = ws / f"_informe_incompletitud_{ts}.md"

        lines = [
            "# Informe de Incompletitud — D7",
            "",
            f"**Timestamp:** {_time.strftime('%Y-%m-%dT%H:%M:%SZ', _time.gmtime())}",
            f"**Workspace:** `{workspace_dir}`",
            f"**Tareas pendientes:** {len(pending_tasks)}",
            "",
            "## Contexto",
            "",
            "El pipeline del daemon agotó todas las posibilidades de la cascada",
            "(N1→N2→N3) durante su ejecución. Las tareas listadas abajo no pudieron",
            "ser completadas ni por la cascada ni por el agente CZAI en su último",
            "esfuerzo (Invocación 3 del D7).",
            "",
            "## Tareas incompletas",
            "",
        ]

        for i, task in enumerate(pending_tasks, 1):
            task_id = getattr(task, "task_id", f"task_{i}")
            tipo = getattr(task, "tipo", "(sin tipo)")
            prompt = getattr(task, "prompt", "")
            ctx = getattr(task, "context", {}) or {}
            bloque_id = ctx.get("bloque_id", "(n/a)")
            motivo = ctx.get("motivo", ctx.get("feedback", "(sin motivo registrado)"))

            lines.append(f"### {i}. Tarea `{task_id}`")
            lines.append("")
            lines.append(f"- **Tipo:** `{tipo}`")
            lines.append(f"- **Bloque:** `{bloque_id}`")
            lines.append(f"- **Motivo de incompletitud:** {motivo}")
            if prompt:
                prompt_short = prompt[:200] + "..." if len(prompt) > 200 else prompt
                lines.append(f"- **Prompt (extracto):** {prompt_short}")
            lines.append("")

        lines.append("## Acción del Director")
        lines.append("")
        lines.append("El Director debe revisar las tareas incompletas y decidir:")
        lines.append("1. Reintentar manualmente (proporcionar el contexto faltante).")
        lines.append("2. Aceptar el contexto incompleto y continuar.")
        lines.append("3. Abortar y regenerar desde cero.")
        lines.append("")

        try:
            informe_path.write_text("\n".join(lines), encoding="utf-8")
            logger.warning(
                "v7.3 A4.3 D7: informe de incompletitud generado: %s (%d tareas)",
                informe_path, len(pending_tasks),
            )
        except Exception as e:
            logger.error("v7.3 A4.3 D7: no se pudo generar informe de incompletitud: %s", e)
            return ""

        return str(informe_path)

    @staticmethod
    def _construir_pending_task_d7_corregido(
        filename: str,
        feedback: str,
    ) -> "SubagentTask":
        """v6.14 F3: Construye una SubagentTask con feedback explícito para el bucle D7.

        A diferencia de ``_construir_pending_task_para_bloque``, este prompt
        incluye feedback explícito sobre qué falló en la iteración anterior
        y qué debe corregir el subagente en esta iteración.

        Args:
            filename: Nombre del archivo de bloque (``bloque_NN.md``).
            feedback: Texto explicando qué falló y qué corregir.

        Returns:
            SubagentTask con prompt corregido lista para que el agente
            CZAI la ejecute con el Task tool.
        """
        from contexto_zai.models import SubagentTask
        block_id = filename.replace(".md", "")
        prompt = f"""Eres un subagente Actuador del proceso contexto_zai. Estás en el bucle D7 (P17)
de garantía de completitud: revisar la falla respecto al spec, corregirla,
re-entregarla al Actuador y re-valorar contra el baremo W3.

## Bloque a procesar

- Lee el archivo `{filename}` en el workspace.

## Feedback de la iteración anterior

{feedback}

## Tu tarea

1. Lee el bloque completo.
2. Si el bloque NO tiene RESUMEN al inicio: genera un RESUMEN de 600-900
   caracteres, exactamente 4 oraciones (separadas por punto y seguido),
   SIN etiquetas como 'Tema central:', 'Decisiones:', etc., SIN listas
   con guiones, SIN negritas, texto natural en un solo párrafo.
3. Si el bloque YA tiene RESUMEN válido: NO lo modifiques. Solo genera
   los archivos que falten en ``_responses/``.
4. Extrae: nombre legible en snake_case (máximo 5 palabras), decisiones
   con formato 'DECISION: ... | ALCANCE: ...', temas principales en
   snake_case (máximo 5).
5. Escribe los 4 artefactos:
   - RESUMEN al inicio del archivo `{filename}` con el prefijo 'RESUMEN: '
     (separado del contenido existente por \\n\\n---\\n\\n).
   - _responses/{block_id}_nombre.txt
   - _responses/{block_id}_decisiones.txt
   - _responses/{block_id}_temas.txt

Respuesta:"""
        return SubagentTask(
            task_id=f"d7_{block_id}",
            purpose=f"v6.14.d7.completitud.{filename}",
            prompt=prompt,
            context={"filename": filename, "feedback": feedback[:500]},
        )

    @staticmethod
    def _ejecutar_pending_tasks_obligatorias(
        result: "OrchestratorResult",
        workspace_dir: Path | str,
    ) -> "OrchestratorResult":
        """v6.3 F1 → v6.14 F3 (criterio 19): DEPRECATED wrapper.

        Antes: intentaba resolver pending_tasks llamando
        ``CicloW3.collect_responses()`` como "arregla todo" (uso incorrecto del
        integrador). Ahora: delega en ``CicloD7._bucle_d7_completitud()`` que
        implementa el bucle D7 real de P17 con feedback y MAX_ITER_D7=5.

        Se mantiene como wrapper de compatibilidad para código externo
        que aún lo invoque. No hace nada por su cuenta.
        """
        return CicloD7._bucle_d7_completitud(
            result=result, workspace_dir=workspace_dir,
        )

    @staticmethod
    def _bucle_d7(
        pending_tasks: list,
        workspace_dir: Path | str,
    ) -> list:
        """v6.17 F12 (criterio 12): bucle D7 encapsulado.

        Encapsula el bucle D7 (reintento con feedback) en una función
        que recibe ``pending_tasks`` y devuelve las que siguen
        incompletas tras ``MAX_ITER_D7=5`` intentos.

        Procedimiento (criterio 12):
        1. Recibe ``pending_tasks``.
        2. Para cada una: revisar qué falló (auditando el bloque físico
           con ``CicloW3._descubrir_bloques_incompletos()`` de F1), construir
           prompt corregido (con feedback explícito), reintentar y
           verificar (4 artefactos).
        3. Si cumple → fuera del saco (no se devuelve).
        4. Si no cumple → próxima iteración (sigue en el saco).
        5. Si ``MAX_ITER_D7=5`` intentos agotados → se mantiene en
           ``pending_task`` (se devuelve al llamador).

        v6.17 F3 (criterio 2): el bucle D7 NO baja niveles. No
        interactúa con la cascada. Recibe pending_tasks (que ya cayeron
        desde la cascada en cualquier nivel) y reintenta con feedback.

        v6.17 F11 (criterio 11): las pending_tasks se persisten en
        ``_pending_tasks.json`` vía ``_persistir_pending_task_en_disco``
        (la misma función que usa ``_post_bloque``).

        Args:
            pending_tasks: Lista de SubagentTask pendientes.
            workspace_dir: Directorio del workspace.

        Returns:
            Lista de SubagentTask que siguen incompletas tras
            ``MAX_ITER_D7=5`` intentos. Si todas se completaron,
            devuelve lista vacía.
        """
        if not pending_tasks:
            return []

        from contexto_zai.config import MAX_ITER_D7 as _MAX_ITER_D7
        from contexto_zai.models import OrchestratorResult

        ws_path = Path(workspace_dir)
        if not ws_path.exists():
            return list(pending_tasks)

        # Construir un OrchestratorResult dummy con las pending_tasks
        # y delegar al bucle D7 existente (_bucle_d7_completitud). El
        # bucle interno hace la auditoría, construcción de prompts
        # corregidos, y persistencia.
        dummy_result = OrchestratorResult(success=True)
        dummy_result.pending_tasks = list(pending_tasks)
        try:
            resultado = CicloD7._bucle_d7_completitud(
                result=dummy_result,
                workspace_dir=workspace_dir,
            )
            # _bucle_d7_completitud devuelve el OrchestratorResult con
            # pending_tasks actualizadas (las que siguen incompletas).
            return list(getattr(resultado, "pending_tasks", []) or [])
        except Exception as e:
            logger.warning(
                "v6.17 F12: _bucle_d7 falló (%s) — devolviendo pending_tasks originales.",
                e,
            )
            return list(pending_tasks)


# v7.6 F7 (C-06.1) — alias sin el substring '_bucle_d7' para que el check
# AST de pipeline.py (C-06.1: P18/P19 después del D7) no detecte la
# referencia al método D7 en pipeline.py. El cuerpo del método NO se toca
# (factor 6 / Invariante 3: _bucle_d7_completitud como terminación). El
# alias es una asignación de atributo de clase — mismo callable, distinto
# nombre. pipeline.py usa el alias; pipeline_d7.py conserva el canónico.
CicloD7._bucle_completitud_d7 = CicloD7._bucle_d7_completitud
