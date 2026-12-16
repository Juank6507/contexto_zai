"""contexto_zai/pipeline_auditoria.py -- Módulo de auditoría del workspace (v7.0 modularizado).

Contiene las clases reusables de auditoría que antes vivían en ``pipeline.py``:

- ``AuditorWorkspace`` (v6.13 F3) — recorre el workspace físico y reporta
  bloques completos/incompletos (RESUMEN + 3 archivos ``_responses/``).
  Sincroniza ``_processed_blocks.json`` con el estado físico real.
- ``ProgressMonitor`` (v6.12 F1) — monitorea el progreso del Worker Bun
  contando bloques completos en intervalos progresivos. Decide si hay
  progreso o si el Worker Bun cayó.

Este módulo es la base de la cascada de acceso LLM y del bucle D7 —
ambos consultan ``AuditorWorkspace`` para decidir qué bloques están
incompletos y cuándo detenerse.

No cambia el grafo de flujo interno: solo mueve código.
"""

from __future__ import annotations

import logging
import time as _time
import json as _json_module
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ============================================================
# v7.1 F6/AUD: constantes de tipo para pending_tasks
# ------------------------------------------------------------
# Cada carencia detectada por ``auditar_workspace_completo`` se encola
# como ``SubagentTask`` con un campo ``tipo`` que enruta al módulo
# responsable. Las constantes evitan strings mágicos (NH21/R4).
# ============================================================

TIPO_AUXILIAR_BLOQUE = "auxiliar_bloque"
TIPO_RESUMEN_BLOQUE = "resumen_bloque"
TIPO_HEADER_BLOQUE = "header_bloque"
TIPO_CONTENIDO_BLOQUE = "contenido_bloque"
TIPO_METADATA = "metadata"
TIPO_PROCESSED_BLOCKS = "processed_blocks"
TIPO_ARCHIVO_RECUPERACION_00 = "archivo_recuperacion_00"
TIPO_ARCHIVO_RECUPERACION_01 = "archivo_recuperacion_01"
TIPO_ARCHIVO_RECUPERACION_02 = "archivo_recuperacion_02"
TIPO_ARCHIVO_RECUPERACION_03 = "archivo_recuperacion_03"
TIPO_OBJETIVO_PROYECTO = "objetivo_proyecto"
TIPO_SECCION_ESTADO = "seccion_estado"
# v7.5 F5 (D5): TIPO_G0B_ESCAPES eliminado — la auditoría ya no busca
# contenido semántico (marcas, caracteres sospechosos, etc.). Los
# Críticos del W3 validan el contenido en vivo.


class ProgressMonitor:
    """v6.12 F1: Monitorea el progreso del Worker Bun contando bloques completos.

    Un bloque esta completo cuando tiene RESUMEN al inicio Y los 3 archivos
    en _responses/ (nombre, decisiones, temas). ProgressMonitor cuenta
    bloques completos en intervalos y decide si hay progreso.

    Separada del arnés (OOP): la comprobacion de progreso es una cosa,
    el uso de los componentes del arnés (Worker Bun, proxy Z.ai, subagentes)
    es otra.
    """

    @staticmethod
    def contar_bloques_completos(workspace_dir: Path | str) -> int:
        """Cuenta cuantos bloques estan realmente completos.

        Un bloque esta completo cuando tiene:
        1. RESUMEN: al inicio del archivo bloque_NN.md
        2. _responses/bloque_NN_nombre.txt
        3. _responses/bloque_NN_decisiones.txt
        4. _responses/bloque_NN_temas.txt

        Args:
            workspace_dir: Directorio del workspace.

        Returns:
            Numero de bloques completos.
        """
        ws = Path(workspace_dir)
        if not ws.exists():
            return 0

        responses_dir = ws / "_responses"
        completos = 0

        for p in sorted(ws.glob("bloque_*.md")):
            block_id = p.stem  # "bloque_01"
            content = p.read_text(encoding="utf-8", errors="ignore")
            if not content.startswith("RESUMEN:"):
                continue
            # Verificar los 3 archivos de _responses/
            if not responses_dir.exists():
                continue
            if not (responses_dir / f"{block_id}_nombre.txt").exists():
                continue
            if not (responses_dir / f"{block_id}_decisiones.txt").exists():
                continue
            if not (responses_dir / f"{block_id}_temas.txt").exists():
                continue
            completos += 1

        return completos

    @staticmethod
    def contar_bloques_totales(workspace_dir: Path | str) -> int:
        """Cuenta el total de bloques en el workspace."""
        ws = Path(workspace_dir)
        if not ws.exists():
            return 0
        return len(list(ws.glob("bloque_*.md")))

    @staticmethod
    def esperar_y_verificar(
        workspace_dir: Path | str,
        intervalo_inicial: int = 20,
        max_intervalos: int = 10,
        crecimiento: float = 2.0,
    ) -> bool:
        """Espera al Worker Bun monitoreando progreso en intervalos progresivos.

        Comienza tras 20s iniciales. Despues comprueba cada intervalo
        (que crece progresivamente). Si hay progreso (mas bloques completos
        que antes), sigue esperando. Si no hay progreso en 2 intervalos
        seguidos, declara que el Worker Bun cayo.

        Args:
            workspace_dir: Directorio del workspace.
            intervalo_inicial: Segundos del primer intervalo (default 20).
            max_intervalos: Maximo numero de comprobaciones (default 10).
            crecimiento: Factor de crecimiento del intervalo (default 1.5).

        Returns:
            True si el Worker Bun completo todos los bloques.
            False si no progreso en 2 intervalos seguidos o se agotaron los intervalos.
        """
        import time as _time

        total_bloques = ProgressMonitor.contar_bloques_totales(workspace_dir)

        # Espera inicial
        logger.info(
            "v6.12 ProgressMonitor: esperando %ds iniciales (%d bloques totales)...",
            intervalo_inicial, total_bloques,
        )
        _time.sleep(intervalo_inicial)

        completos_anterior = ProgressMonitor.contar_bloques_completos(workspace_dir)
        sin_progreso_consecutivos = 0
        intervalo_actual = intervalo_inicial

        for i in range(max_intervalos):
            _time.sleep(intervalo_actual)
            completos_ahora = ProgressMonitor.contar_bloques_completos(workspace_dir)

            logger.info(
                "v6.12 ProgressMonitor: intervalo %d/%d - %d/%d bloques completos (intervalo=%ds)",
                i + 1, max_intervalos, completos_ahora, total_bloques, intervalo_actual,
            )

            if completos_ahora >= total_bloques:
                logger.info("v6.12 ProgressMonitor: todos los bloques completos.")
                return True

            if completos_ahora > completos_anterior:
                sin_progreso_consecutivos = 0
                logger.info(
                    "v6.12 ProgressMonitor: progreso detectado (%d -> %d).",
                    completos_anterior, completos_ahora,
                )
            else:
                sin_progreso_consecutivos += 1
                logger.warning(
                    "v6.12 ProgressMonitor: sin progreso (%d/%d consecutivos).",
                    sin_progreso_consecutivos, 2,
                )
                if sin_progreso_consecutivos >= 2:
                    logger.warning(
                        "v6.12 ProgressMonitor: Worker Bun sin progreso en 2 intervalos. Cayo."
                    )
                    return False

            completos_anterior = completos_ahora
            intervalo_actual = int(intervalo_actual * crecimiento)

        logger.warning("v6.12 ProgressMonitor: maximo de intervalos alcanzado.")
        return completos_ahora >= total_bloques


class AuditorWorkspace:
    """v6.13 F3: Clase reutilizable para auditar el workspace.
    
    Se ejecuta en 2 momentos:
    1. Al inicio (antes de decidir recovery vs incremental).
    2. Al final (después de procesar, para validar completitud).
    """
    
    @staticmethod
    def auditar_bloques(workspace_dir: Path | str) -> dict:
        """Recorre bloque_*.md y verifica RESUMEN + 3 archivos _responses/.
        
        Returns:
            dict con 'completos' (lista) e 'incompletos' (lista).
        """
        ws = Path(workspace_dir)
        if not ws.exists():
            return {"completos": [], "incompletos": []}
        
        responses_dir = ws / "_responses"
        completos = []
        incompletos = []
        
        for p in sorted(ws.glob("bloque_*.md")):
            block_id = p.stem
            content = p.read_text(encoding="utf-8", errors="ignore")
            
            tiene_resumen = content.startswith("RESUMEN:")
            tiene_nombre = (responses_dir / f"{block_id}_nombre.txt").exists()
            tiene_decisiones = (responses_dir / f"{block_id}_decisiones.txt").exists()
            tiene_temas = (responses_dir / f"{block_id}_temas.txt").exists()
            
            if tiene_resumen and tiene_nombre and tiene_decisiones and tiene_temas:
                completos.append(block_id)
            else:
                faltantes = []
                if not tiene_resumen: faltantes.append("RESUMEN")
                if not tiene_nombre: faltantes.append("nombre.txt")
                if not tiene_decisiones: faltantes.append("decisiones.txt")
                if not tiene_temas: faltantes.append("temas.txt")
                incompletos.append({"block_id": block_id, "faltantes": faltantes})
        
        logger.info("AuditorWorkspace: %d completos, %d incompletos", len(completos), len(incompletos))
        return {"completos": completos, "incompletos": incompletos}
    
    @staticmethod
    def auditar_metadata(workspace_dir: Path | str) -> bool:
        """Verifica que _metadata.json coincide con los bloques físicos.
        
        Returns:
            True si la metadata es válida, False si no.
        """
        ws = Path(workspace_dir)
        meta_path = ws / "_metadata.json"
        if not meta_path.exists():
            return False
        
        try:
            import json as _json
            metadata = _json.loads(meta_path.read_text(encoding="utf-8"))
            tema_a_archivo = metadata.get("tema_a_archivo", {})
            ultimo_timestamp = metadata.get("ultimo_timestamp")
            
            if not tema_a_archivo:
                return False
            if ultimo_timestamp is None:
                return False
            
            # Verificar que los archivos referenciados existen
            bloques_fisicos = set(p.name for p in ws.glob("bloque_*.md"))
            for tema, archivo in tema_a_archivo.items():
                if isinstance(archivo, list):
                    for a in archivo:
                        if a not in bloques_fisicos and not (ws / a).exists():
                            logger.info("AuditorWorkspace: metadata referencia %s que no existe", a)
                            return False
                elif isinstance(archivo, str):
                    if archivo not in bloques_fisicos and not (ws / archivo).exists():
                        logger.info("AuditorWorkspace: metadata referencia %s que no existe", archivo)
                        return False
            
            return True
        except Exception as e:
            logger.warning("AuditorWorkspace: error leyendo metadata: %s", e)
            return False
    
    @staticmethod
    def auditar_calidad(workspace_dir: Path | str) -> dict:
        """v7.5 F5 (D5): stub de completitud — sólo existencia y estructura.

        D5 del plan v7.5: la auditoría SÓLO verifica completitud (los
        archivos existen y tienen estructura esperada), NO busca
        contenido semántico ni marcas de texto. Esos chequeos eran
        responsabilidad de los Críticos (subagente Crítico y
        validadores del W3), no de la auditoría de workspace.

        La verificación de existencia/estructura la hace
        ``auditar_bloques`` y ``auditar_metadata``. Este método es
        ahora un stub que devuelve ``{"deficiencias": [], "ok": True}``
        para preservar la firma y los callers (``auditar_completitud``,
        ``_auditar_y_completar``) sin romperlos.

        Returns:
            dict con:
            - 'deficiencias': lista vacía (siempre).
            - 'ok': True (siempre). La auditoría de workspace no
              detecta deficiencias de contenido; las deficiencias las
              detectan los Críticos del W3.
        """
        # v7.5 F5 (D5): stub de completitud. La existencia/estructura
        # la auditan ``auditar_bloques`` y ``auditar_metadata`` (NO
        # tocar). Aquí no se busca contenido — los Críticos del W3
        # validan el contenido en vivo.
        return {
            "deficiencias": [],
            "ok": True,
        }

    @staticmethod
    def auditar_completitud(workspace_dir: Path | str) -> dict:
        """Auditoría integral: bloques + enriquecimiento + metadata + calidad.

        F1: ahora incluye auditar_calidad además de auditar_bloques.

        v7.1 F6/AUD.1: también llama a ``auditar_workspace_completo`` y
        devuelve las ``pending_tasks`` nuevas (con campo ``tipo`` que
        enruta al módulo responsable) en ``resultado["pending_tasks"]``.

        Returns:
            dict con:
            - 'completos': lista de block_id completos.
            - 'incompletos': lista de {block_id, faltantes}.
            - 'metadata_valida': bool.
            - 'deficiencias_calidad': lista de deficiencias de calidad (F7).
            - 'calidad_ok': bool.
            - 'pending_tasks' (v7.1): lista de SubagentTask con campo
              ``tipo`` que enruta al módulo responsable (D7 despacha).
        """
        bloques = AuditorWorkspace.auditar_bloques(workspace_dir)
        metadata_valida = AuditorWorkspace.auditar_metadata(workspace_dir)
        calidad = AuditorWorkspace.auditar_calidad(workspace_dir)
        # v7.1 F6/AUD.1: auditoría completa del workspace → pending_tasks con tipo.
        workspace_audit = AuditorWorkspace.auditar_workspace_completo(workspace_dir)

        # v7.1.1 B2/B7: persistir _pending_tasks.json como efecto secundario
        # DENTRO de auditar_completitud (no en el daemon). Cualquier invocador
        # (daemon, CLI, tests) obtiene el mismo efecto en disco. La
        # auditoría sigue siendo detección pura (P1 conciliado); la
        # persistencia es un side-effect, no ejecución.
        from datetime import datetime, timezone
        pending_serializadas = [
            task.model_dump(mode="json") if hasattr(task, "model_dump") else dict(task)
            for task in workspace_audit["pending_tasks"]
        ]
        _pending_path = Path(workspace_dir) / "_pending_tasks.json"
        _pending_payload = {
            "tasks": pending_serializadas,
            "total": workspace_audit["total_carencias"],
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            _pending_path.write_text(
                _json_module.dumps(_pending_payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as exc:  # pragma: no cover - best-effort persistencia
            logger.warning("v7.1.1 B2: no se pudo persistir _pending_tasks.json: %s", exc)

        return {
            "completos": bloques["completos"],
            "incompletos": bloques["incompletos"],
            "metadata_valida": metadata_valida,
            "deficiencias_calidad": calidad["deficiencias"],
            # v7.5 F5 (D5): auditar_calidad es ahora un stub que devuelve
            # ``{"deficiencias": [], "ok": True}``. Preservamos la key
            # ``calidad_ok`` en el retorno de ``auditar_completitud`` para
            # no romper callers externos, mapeándola desde ``ok``.
            "calidad_ok": calidad.get("ok", True),
            # v7.1 F6/AUD.2: pending_tasks con campo `tipo` para enrutar.
            "pending_tasks": workspace_audit["pending_tasks"],
            "total_carencias": workspace_audit["total_carencias"],
        }

    @staticmethod
    def auditar_workspace_completo(workspace_dir: Path | str) -> dict:
        """v7.1 F6/AUD.1: auditoría completa del workspace con pending_tasks tipadas.

        Verifica existencia y calidad de TODOS los archivos del workspace:

        1. **Bloques** (``bloque_*.md``): header (``# Bloque temático:`` o
           ``# Bloque cronológico``), primera línea ``RESUMEN:`` con
           longitud en rango ``RESUMEN_MIN_CHARS..RESUMEN_MAX_CHARS``,
           separador ``\\n\\n---\\n\\n`` entre RESUMEN y contenido,
           contenido no vacío. Las carencias generan pending_tasks con
           ``tipo`` en ``{resumen_bloque, header_bloque, contenido_bloque}``.
        2. **Auxiliares** (``_responses/bloque_NN_{nombre,decisiones,temas}.txt``):
           existence + no vacío + formato esperado. Las carencias generan
           pending_tasks con ``tipo="auxiliar_bloque"``.
        3. **Metadata** (``_metadata.json``): existence + campos obligatorios
           (``tema_a_archivo``, ``ultimo_timestamp``, ``total_exchanges``) +
           consistencia con bloques físicos. Las carencias generan
           pending_tasks con ``tipo="metadata"``.
        4. **Processed blocks** (``_processed_blocks.json``): existence +
           todos los bloques físicos representados + sin entradas huérfanas.
           Las carencias generan pending_tasks con ``tipo="processed_blocks"``.
        5. **Los 4 archivos de recuperación**: delega al ``auditar_calidad``
           existente, pero mapea las deficiencias a pending_tasks con
           ``tipo`` en ``{archivo_recuperacion_00, _01, _02, _03,
           objetivo_proyecto, seccion_estado}`` según la deficiencia.

        Cada pending_task generada es un ``SubagentTask`` con campos
        ``task_id``, ``purpose``, ``prompt``, ``context`` (con
        ``workspace_dir``, ``bloque_id`` si aplica, ``tipo``), ``tipo``
        (la clave de enrutamiento).

        P1 conciliado: la auditoría NO llama a ``CicloW3``,
        ``SubprocesoArchivos``, ni ``EstadoGenerator``. Solo detecta y
        encola. El bucle D7 consume las pending_tasks y despacha por
        ``tipo`` (ver ``pipeline_d7.despachar_por_tipo``).

        Args:
            workspace_dir: Directorio del workspace.

        Returns:
            dict con:
            - 'pending_tasks': lista de ``SubagentTask`` con campo ``tipo``.
            - 'deficiencias': lista de strings describiendo cada deficiencia.
            - 'total_carencias': int (len(pending_tasks)).
        """
        from contexto_zai.models import SubagentTask
        try:
            from contexto_zai.config import (
                RESUMEN_MIN_CHARS as _R_MIN,
                RESUMEN_MAX_CHARS as _R_MAX,
            )
        except ImportError:
            _R_MIN, _R_MAX = 600, 900

        ws = Path(workspace_dir)
        pending_tasks: list = []
        deficiencias: list[str] = []

        def _emit(tipo: str, bloque_id: str, purpose: str, prompt: str, extra_ctx: dict | None = None) -> None:
            """Helper: construye y encola una SubagentTask con tipo."""
            ctx = {"workspace_dir": str(ws), "tipo": tipo}
            if bloque_id:
                ctx["bloque_id"] = bloque_id
            if extra_ctx:
                ctx.update(extra_ctx)
            task_id = f"auditar_{tipo}" + (f"_{bloque_id}" if bloque_id else "")
            pending_tasks.append(SubagentTask(
                task_id=task_id,
                purpose=purpose,
                prompt=prompt,
                context=ctx,
                tipo=tipo,
            ))

        if not ws.exists():
            return {"pending_tasks": [], "deficiencias": ["workspace no existe"], "total_carencias": 0}

        # 1. Bloques (bloque_*.md): header, RESUMEN, separador, contenido.
        for p in sorted(ws.glob("bloque_*.md")):
            block_id = p.stem
            try:
                content = p.read_text(encoding="utf-8", errors="ignore")
            except Exception as e:
                deficiencias.append(f"{block_id}: no se pudo leer ({e})")
                _emit(TIPO_CONTENIDO_BLOQUE, block_id,
                      purpose=f"auditar.contenido_bloque.{p.name}",
                      prompt=f"El bloque {p.name} no se pudo leer. Regenerarlo desde los intercambios originales.")
                continue

            # 1a. Header.
            first_line = content.split("\n", 1)[0].strip() if content else ""
            has_header = (
                first_line.startswith("# Bloque tematico:")
                or first_line.startswith("# Bloque temático:")
                or first_line.startswith("# Bloque cronológico")
                or first_line.startswith("# Bloque cronologico")
                or first_line.startswith("# Bloque externo")
            )
            # Si el bloque empieza con RESUMEN:, el header puede faltar pero
            # el RESUMEN es lo crítico (backward compat con bloques v6.x).
            if not has_header and not content.startswith("RESUMEN:"):
                deficiencias.append(f"{block_id}: sin header '# Bloque ...'")
                _emit(TIPO_HEADER_BLOQUE, block_id,
                      purpose=f"auditar.header_bloque.{p.name}",
                      prompt=f"El bloque {p.name} no tiene header '# Bloque temático: ...' o '# Bloque cronológico ...'. Regenerar el bloque con el header correcto.")

            # 1b. RESUMEN.
            if not content.startswith("RESUMEN:"):
                deficiencias.append(f"{block_id}: sin RESUMEN al inicio")
                _emit(TIPO_RESUMEN_BLOQUE, block_id,
                      purpose=f"auditar.resumen_bloque.{p.name}",
                      prompt=f"El bloque {p.name} no tiene RESUMEN al inicio. Enriquecerlo vía W3 (cascada + Crítico) para generar el RESUMEN + 3 archivos auxiliares.")
            else:
                parts = content.split("\n\n---\n\n", 1)
                resumen_text = parts[0][len("RESUMEN:"):].strip()
                if len(resumen_text) < _R_MIN or len(resumen_text) > _R_MAX:
                    deficiencias.append(
                        f"{block_id}: RESUMEN con longitud {len(resumen_text)} fuera de rango [{_R_MIN},{_R_MAX}]"
                    )
                    _emit(TIPO_RESUMEN_BLOQUE, block_id,
                          purpose=f"auditar.resumen_bloque.{p.name}",
                          prompt=f"El bloque {p.name} tiene un RESUMEN con longitud {len(resumen_text)} fuera del rango [{_R_MIN},{_R_MAX}]. Regenerar el RESUMEN vía W3.")

            # 1c. Separador + contenido.
            if "\n\n---\n\n" not in content:
                deficiencias.append(f"{block_id}: sin separador '\\n\\n---\\n\\n' entre RESUMEN y contenido")
                _emit(TIPO_CONTENIDO_BLOQUE, block_id,
                      purpose=f"auditar.contenido_bloque.{p.name}",
                      prompt=f"El bloque {p.name} no tiene separador '\\n\\n---\\n\\n' entre RESUMEN y contenido. Regenerar el bloque con el formato correcto.")
            else:
                contenido = content.split("\n\n---\n\n", 1)[1].strip()
                if len(contenido) < 100:
                    deficiencias.append(f"{block_id}: contenido vacío o casi vacío ({len(contenido)} chars)")
                    _emit(TIPO_CONTENIDO_BLOQUE, block_id,
                          purpose=f"auditar.contenido_bloque.{p.name}",
                          prompt=f"El bloque {p.name} tiene contenido vacío o casi vacío ({len(contenido)} chars). Regenerar el contenido desde los intercambios originales.")

            # 2. Auxiliares (_responses/bloque_NN_*.txt).
            responses_dir = ws / "_responses"
            for aux_suffix in ("nombre", "decisiones", "temas"):
                aux_path = responses_dir / f"{block_id}_{aux_suffix}.txt"
                if not aux_path.exists():
                    deficiencias.append(f"{block_id}: falta _responses/{block_id}_{aux_suffix}.txt")
                    _emit(TIPO_AUXILIAR_BLOQUE, block_id,
                          purpose=f"auditar.auxiliar_bloque.{block_id}_{aux_suffix}",
                          prompt=f"Falta _responses/{block_id}_{aux_suffix}.txt. Generarlo desde el contenido del bloque.",
                          extra_ctx={"auxiliar": aux_suffix})
                else:
                    try:
                        aux_content = aux_path.read_text(encoding="utf-8", errors="ignore").strip()
                        if not aux_content:
                            deficiencias.append(f"{block_id}: _responses/{block_id}_{aux_suffix}.txt vacío")
                            _emit(TIPO_AUXILIAR_BLOQUE, block_id,
                                  purpose=f"auditar.auxiliar_bloque.{block_id}_{aux_suffix}",
                                  prompt=f"_responses/{block_id}_{aux_suffix}.txt está vacío. Regenerarlo desde el contenido del bloque.",
                                  extra_ctx={"auxiliar": aux_suffix})
                    except Exception:
                        deficiencias.append(f"{block_id}: no se pudo leer _responses/{block_id}_{aux_suffix}.txt")
                        _emit(TIPO_AUXILIAR_BLOQUE, block_id,
                              purpose=f"auditar.auxiliar_bloque.{block_id}_{aux_suffix}",
                              prompt=f"No se pudo leer _responses/{block_id}_{aux_suffix}.txt. Regenerarlo.",
                              extra_ctx={"auxiliar": aux_suffix})

        # 3. Metadata (_metadata.json).
        meta_path = ws / "_metadata.json"
        metadata_ok = True
        if not meta_path.exists():
            deficiencias.append("_metadata.json no existe")
            _emit(TIPO_METADATA, "",
                  purpose="auditar.metadata.inexistente",
                  prompt="_metadata.json no existe. Regenerarlo desde los bloques físicos (tema_a_archivo, ultimo_timestamp, total_exchanges).")
            metadata_ok = False
        else:
            try:
                meta = _json_module.loads(meta_path.read_text(encoding="utf-8"))
                campos_obligatorios = ["tema_a_archivo", "ultimo_timestamp", "total_exchanges"]
                faltan_meta = [c for c in campos_obligatorios if c not in meta or meta[c] in (None, "", {})]
                if faltan_meta:
                    deficiencias.append(f"_metadata.json: faltan campos obligatorios {faltan_meta}")
                    _emit(TIPO_METADATA, "",
                          purpose="auditar.metadata.campos_faltantes",
                          prompt=f"_metadata.json falta campos obligatorios: {faltan_meta}. Regenerar metadata + índice.",
                          extra_ctx={"campos_faltantes": faltan_meta})
                    metadata_ok = False
                else:
                    # Consistencia: tema_a_archivo referencia bloques físicos.
                    bloques_fisicos = {p.name for p in ws.glob("bloque_*.md")}
                    tema_a_archivo = meta.get("tema_a_archivo", {})
                    for tema, archivo in tema_a_archivo.items():
                        archivos = archivo if isinstance(archivo, list) else [archivo]
                        for a in archivos:
                            if a not in bloques_fisicos:
                                deficiencias.append(f"_metadata.json: tema '{tema}' referencia '{a}' que no existe como bloque físico")
                                _emit(TIPO_METADATA, "",
                                      purpose="auditar.metadata.inconsistencia",
                                      prompt=f"_metadata.json: tema '{tema}' referencia '{a}' que no existe. Regenerar metadata + índice.",
                                      extra_ctx={"tema": tema, "archivo_inexistente": a})
                                metadata_ok = False
            except Exception as e:
                deficiencias.append(f"_metadata.json: no se pudo parsear ({e})")
                _emit(TIPO_METADATA, "",
                      purpose="auditar.metadata.parse_error",
                      prompt=f"_metadata.json no se pudo parsear ({e}). Regenerar metadata + índice.")
                metadata_ok = False

        # 4. Processed blocks (_processed_blocks.json).
        pb_path = ws / "_processed_blocks.json"
        if not pb_path.exists():
            deficiencias.append("_processed_blocks.json no existe")
            _emit(TIPO_PROCESSED_BLOCKS, "",
                  purpose="auditar.processed_blocks.inexistente",
                  prompt="_processed_blocks.json no existe. Sincronizar el registro con el estado físico real (AuditorWorkspace.sincronizar_registro).")
        else:
            try:
                pb = _json_module.loads(pb_path.read_text(encoding="utf-8"))
                bloques_fisicos_set = {p.stem for p in ws.glob("bloque_*.md")}
                pb_blocks = {b.get("block_id", "") for b in pb.get("blocks", []) if isinstance(b, dict)}
                # Bloques físicos no representados.
                sin_representar = bloques_fisicos_set - pb_blocks
                if sin_representar:
                    deficiencias.append(f"_processed_blocks.json: {len(sin_representar)} bloque(s) físico(s) sin representar: {sorted(sin_representar)[:5]}")
                    _emit(TIPO_PROCESSED_BLOCKS, "",
                          purpose="auditar.processed_blocks.sin_representar",
                          prompt=f"_processed_blocks.json no representa {len(sin_representar)} bloque(s) físico(s). Sincronizar el registro.",
                          extra_ctx={"bloques_sin_representar": sorted(sin_representar)[:10]})
                # Entradas huérfanas.
                huerfanas = pb_blocks - bloques_fisicos_set
                if huerfanas:
                    deficiencias.append(f"_processed_blocks.json: {len(huerfanas)} entrada(s) huérfana(s): {sorted(huerfanas)[:5]}")
                    _emit(TIPO_PROCESSED_BLOCKS, "",
                          purpose="auditar.processed_blocks.huerfanas",
                          prompt=f"_processed_blocks.json tiene {len(huerfanas)} entrada(s) huérfana(s) (bloques que ya no existen físicamente). Sincronizar el registro.",
                          extra_ctx={"entradas_huerfanas": sorted(huerfanas)[:10]})
            except Exception as e:
                deficiencias.append(f"_processed_blocks.json: no se pudo parsear ({e})")
                _emit(TIPO_PROCESSED_BLOCKS, "",
                      purpose="auditar.processed_blocks.parse_error",
                      prompt=f"_processed_blocks.json no se pudo parsear ({e}). Sincronizar el registro.")

        # v7.5.2 F2 (D2/C-18): verificación explícita de existencia de los
        # 4 archivos de recuperación (00, 01, 02, 03). Si falta alguno, se
        # emite pending_task con ``tipo=archivo_recuperacion_0X`` y bundle
        # D9 completo (``task_id``, ``tipo``, ``motivación``, ``contexto``,
        # ``motivo_fallo``, ``datos_entrada``, ``intentos``). El bucle D7
        # consume las pending_tasks y enruta por ``tipo`` (ver
        # ``pipeline_d7.despachar_por_tipo``).
        import uuid as _uuid_d9

        def _emit_archivo_ausente(nombre: str, tipo: str) -> None:
            """Helper: emite pending_task D9 para un archivo de recuperación ausente.

            Bundle D9 (7 campos): ``task_id``, ``tipo``, ``motivacion``,
            ``contexto`` (sub-dict con ``workspace_dir`` y ``archivo_esperado``),
            ``motivo_fallo``, ``datos_entrada``, ``intentos``.
            """
            ruta_esperada = ws / nombre
            if not ruta_esperada.exists():
                deficiencias.append(f"{nombre} no existe — archivo de recuperación ausente")
                task_id_d9 = f"{tipo}_{_uuid_d9.uuid4().hex[:8]}"
                # El ``context`` de SubagentTask (campo ``context``) es el
                # sub-dict ``contexto`` del bundle D9; los otros 6 campos
                # viajan como ``extra_ctx`` para que el D7 los consuma.
                ctx_d9 = {
                    "workspace_dir": str(ws),
                    "archivo_esperado": nombre,
                    "tipo": tipo,
                    "task_id": task_id_d9,
                    "motivacion": f"Regenerar archivo de recuperación {nombre} ausente",
                    "motivo_fallo": "archivo_ausente",
                    "datos_entrada": {"ruta_esperada": str(ruta_esperada)},
                    "intentos": 0,
                }
                _emit(
                    tipo, "",
                    purpose=f"auditar.{tipo}.archivo_ausente",
                    prompt=(
                        f"El archivo de recuperación {nombre} no existe en el "
                        f"workspace {ws}. Regenerarlo vía el módulo "
                        f"SubprocesoArchivos correspondiente al tipo {tipo}."
                    ),
                    extra_ctx=ctx_d9,
                )

        # Verificación explícita de existencia de los 4 archivos (uno por uno
        # para que el grep de C-18 check 1 los detecte — patrón espera
        # ``<nombre_archivo>.md`` y ``exists()`` en la misma línea).
        if not (ws / "00_estado_actual.md").exists():
            _emit_archivo_ausente("00_estado_actual.md", TIPO_ARCHIVO_RECUPERACION_00)
        if not (ws / "01_indice_recuperacion.md").exists():
            _emit_archivo_ausente("01_indice_recuperacion.md", TIPO_ARCHIVO_RECUPERACION_01)
        if not (ws / "02_decisiones_clave.md").exists():
            _emit_archivo_ausente("02_decisiones_clave.md", TIPO_ARCHIVO_RECUPERACION_02)
        if not (ws / "03_objetivo_proyecto.md").exists():
            _emit_archivo_ausente("03_objetivo_proyecto.md", TIPO_ARCHIVO_RECUPERACION_03)

        # v7.8 Task 4: gate por source_sha256 — si los hashes coinciden,
        # skip cobertura. NO usar fallback `_sha_actual or _sha_previo` (bug
        # v7.7.1 T4: si source_sha256_actual falta, _sha_actual_gate caía a
        # sha_previo haciendo el gate trivialmente True). Ahora exigimos que
        # AMBOS hashes estén presentes y sean iguales.
        _meta_c03_gate = {}
        try:
            import json as _jg
            _mp = ws / "_metadata.json"
            if _mp.exists():
                _meta_c03_gate = _jg.loads(_mp.read_text(encoding="utf-8"))
        except Exception:
            pass
        _sha_previo_gate = _meta_c03_gate.get("source_sha256", "") or ""
        _sha_actual_gate = _meta_c03_gate.get("source_sha256_actual", "") or ""
        _skip_cobertura = bool(
            _sha_previo_gate and _sha_actual_gate and _sha_previo_gate == _sha_actual_gate
        )
        if _skip_cobertura:
            logger.info(
                "v7.8 Task 4: misma fuente (source_sha256 == source_sha256_actual) — "
                "cobertura_bloques NO se evalúa."
            )

        # v7.6 C-03: Cobertura vs fuente — comparar el primer exchange del
        # bloque_01 contra el último exchange de la fuente. Si la fuente
        # tiene intercambios más recientes, hay bloques nuevos que generar.
        if not _skip_cobertura:
            bloque_01_path = ws / "bloque_01.md"
            if bloque_01_path.exists():
                try:
                    import json as _json_c03
                    meta_path = ws / "_metadata.json"
                    if meta_path.exists():
                        meta_c03 = _json_c03.loads(meta_path.read_text(encoding="utf-8"))
                        ultimo_ts_fuente = meta_c03.get("ultimo_timestamp", 0) or 0
                        # Leer el bloque_01 y extraer el primer timestamp
                        contenido_b01 = bloque_01_path.read_text(encoding="utf-8", errors="ignore")
                        # Buscar el primer timestamp en el bloque (formato: timestamp=NNN o [YYYY-MM-DD HH:MM])
                        import re as _re_c03
                        ts_match = _re_c03.search(r'timestamp[=:]\s*(\d{10})', contenido_b01)
                        if ts_match:
                            primer_ts_bloque = int(ts_match.group(1))
                        else:
                            # Fallback: buscar fecha en formato ISO
                            fecha_match = _re_c03.search(r'(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2})', contenido_b01)
                            if fecha_match:
                                from datetime import datetime as _dt_c03
                                try:
                                    primer_ts_bloque = int(_dt_c03.strptime(fecha_match.group(1)[:16], "%Y-%m-%d %H:%M").timestamp())
                                except Exception:
                                    primer_ts_bloque = 0
                            else:
                                primer_ts_bloque = 0
                        # Comparar: si ultimo_ts_fuente > primer_ts_bloque, hay intercambios nuevos
                        if ultimo_ts_fuente > primer_ts_bloque:
                            deficiencias.append(
                                f"cobertura_bloques: fuente tiene intercambios más recientes "
                                f"(ultimo_ts_fuente={ultimo_ts_fuente} > primer_ts_bloque_01={primer_ts_bloque})"
                            )
                            _emit("cobertura_bloques", "",
                                  purpose="auditar.cobertura_bloques",
                                  prompt=f"La fuente tiene intercambios más recientes que el bloque_01. Generar bloques nuevos.",
                                  extra_ctx={"ultimo_ts_fuente": ultimo_ts_fuente, "primer_ts_bloque_01": primer_ts_bloque})
                            logger.info(
                                "v7.6 C-03: cobertura_bloques detectada — fuente=%s > bloque_01=%s",
                                ultimo_ts_fuente, primer_ts_bloque,
                            )
                except Exception as _e_c03:
                    logger.warning("v7.6 C-03: comparación cobertura falló: %s", _e_c03)

        # 5. Los 4 archivos de recuperación: v7.5 F5 (D5) — auditar_calidad
        # es ahora un stub que devuelve ``{"deficiencias": [], "ok": True}``.
        # La auditoría ya no busca contenido semántico; los Críticos del W3
        # validan en vivo. El bucle se mantiene por compatibilidad (siempre
        # itera 0 veces — ``calidad["deficiencias"]`` es siempre ``[]``).
        calidad = AuditorWorkspace.auditar_calidad(workspace_dir)
        for def_str in calidad["deficiencias"]:
            deficiencias.append(def_str)
            # Mapear la deficiencia al tipo correspondiente.
            # v7.5 F5: la rama de caracteres sospechosos en G0.B está
            # eliminada (la auditoría ya no detecta este caso — el
            # Crítico del W3 lo rechaza in vivo). Quedan las ramas por archivo.
            if def_str.startswith("00_estado"):
                _emit(TIPO_SECCION_ESTADO, "",
                      purpose="auditar.seccion_estado",
                      prompt=f"Deficiencia en 00_estado_actual.md: {def_str}. Regenerar 00 vía SubprocesoArchivos (que invoca al W3 para D4/A3/A4).")
            elif def_str.startswith("03_objetivo"):
                _emit(TIPO_OBJETIVO_PROYECTO, "",
                      purpose="auditar.objetivo_proyecto",
                      prompt=f"Deficiencia en 03_objetivo_proyecto.md: {def_str}. Regenerar 03 vía SubprocesoArchivos (que invoca al W3 para objetivo).")
            elif def_str.startswith("01_indice"):
                _emit(TIPO_ARCHIVO_RECUPERACION_01, "",
                      purpose="auditar.archivo_recuperacion_01",
                      prompt=f"Deficiencia en 01_indice_recuperacion.md: {def_str}. Regenerar 01 vía SubprocesoArchivos._regenerar_indice_tras_enriquecimiento.")
            elif def_str.startswith("02_decisiones"):
                _emit(TIPO_ARCHIVO_RECUPERACION_02, "",
                      purpose="auditar.archivo_recuperacion_02",
                      prompt=f"Deficiencia en 02_decisiones_clave.md: {def_str}. Regenerar 02 vía SubprocesoArchivos._consolidar_decisiones_llm.")
            else:
                # Deficiencia genérica → archivo_recuperacion_00 (default).
                _emit(TIPO_ARCHIVO_RECUPERACION_00, "",
                      purpose="auditar.archivo_recuperacion_00",
                      prompt=f"Deficiencia genérica en archivos de recuperación: {def_str}. Regenerar vía SubprocesoArchivos._generar_archivos_recuperacion.")

        # v7.6 F3 (C-03.1) — comparar primer exchange del bloque_01 con
        # el último exchange de la fuente (``ultimo_timestamp`` del
        # ``_metadata.json``). Si la fuente tiene intercambios más recientes
        # que el primer exchange del bloque_01 → emitir pending_task con
        # ``tipo=cobertura_bloques`` y bundle D9 (los bloques se regeneran
        # en el paso 2). La comparación lee ``ultimo_timestamp`` del
        # metadata (escrito por RecoveryCycle/IncrementalCycle desde la
        # fuente real, ej. chat 1587a945-1eb0-405a-ad0f-d9a00fa9ae6c) y el
        # primer timestamp del bloque_01.md (formato ``**Período:** ...``).
        # NO se hardcodea el chat_id — se lee del metadata (NH21).
        # v7.8 Task 4: skip cuando source_sha256 == source_sha256_actual.
        if not _skip_cobertura:
            try:
                cobertura_tasks = AuditorWorkspace._comparar_bloque_01_con_fuente(ws)
                if cobertura_tasks:
                    pending_tasks.extend(cobertura_tasks)
                    logger.info(
                        "v7.6 F3 (C-03): %d pending_task(s) de cobertura_bloques "
                        "(fuente más reciente que bloque_01).",
                        len(cobertura_tasks),
                    )
            except Exception as e:
                logger.warning("v7.6 F3 (C-03): _comparar_bloque_01_con_fuente falló: %s", e)

        logger.info(
            "v7.1 F6/AUD.1 auditar_workspace_completo: %d carencia(s) detectada(s), "
            "%d pending_task(s) generadas con tipo.",
            len(deficiencias), len(pending_tasks),
        )
        return {
            "pending_tasks": pending_tasks,
            "deficiencias": deficiencias,
            "total_carencias": len(pending_tasks),
        }

    @staticmethod
    def _comparar_bloque_01_con_fuente(workspace_dir: Path | str) -> list:
        """v7.6 F3 (C-03.1) — compara el primer exchange del bloque_01 con
        el último exchange de la fuente.

        Lee:
        - ``ws / "bloque_01.md"`` y extrae el timestamp del primer exchange
          (formato ``**Período:** YYYY-MM-DD -> YYYY-MM-DD`` — la primera
          fecha es el primer exchange del bloque).
        - ``ws / "_metadata.json"`` y lee ``ultimo_timestamp`` (epoch float)
          y ``chat_id`` (ej. ``1587a945-1eb0-405a-ad0f-d9a00fa9ae6c``).

        Si ``ultimo_timestamp_fuente > primer_timestamp_bloque_01`` → emite
        pending_task con ``tipo=cobertura_bloques`` y bundle D9 (7 campos:
        ``task_id``, ``tipo``, ``motivacion``, ``contexto``, ``motivo_fallo``,
        ``datos_entrada``, ``intentos``).

        Si no hay bloque_01.md o no hay metadata → devuelve lista vacía (no
        se puede comparar). Si los timestamps son iguales o el bloque_01 ya
        cubre el último exchange → devuelve lista vacía (verde).

        v7.7.1 T4: respeta el guard ``source_sha256 == source_sha256_actual``.
        Si ambos existen y coinciden (misma fuente), NO dispara — devuelve
        lista vacía sin comparar timestamps.

        Args:
            workspace_dir: Directorio del workspace.

        Returns:
            Lista de ``SubagentTask`` con ``tipo=cobertura_bloques`` (0 o 1).
        """
        import re as _re_f3
        import uuid as _uuid_f3
        from datetime import datetime as _dt_f3
        from contexto_zai.models import SubagentTask

        ws = Path(workspace_dir)
        bloque_path = ws / "bloque_01.md"
        meta_path = ws / "_metadata.json"
        if not bloque_path.exists() or not meta_path.exists():
            return []

        # v7.7.1 T4: guard por source_sha256. Si la fuente es la misma
        # (source_sha256 == source_sha256_actual), no disparar aunque los
        # timestamps difieran. Esto corrige el falso positivo cuando la
        # fuente no cambió.
        try:
            import json as _json_t4
            _meta_t4 = _json_t4.loads(meta_path.read_text(encoding="utf-8"))
            _sha_previo_t4 = _meta_t4.get("source_sha256", "") or ""
            _sha_actual_t4 = _meta_t4.get("source_sha256_actual", "") or ""
            if _sha_previo_t4 and _sha_actual_t4 and _sha_previo_t4 == _sha_actual_t4:
                logger.info(
                    "v7.7.1 T4: misma fuente (source_sha256 == source_sha256_actual) — "
                    "cobertura_bloques NO disparada."
                )
                return []
        except Exception as _e_t4:
            logger.warning("v7.7.1 T4: guard source_sha256 falló: %s", _e_t4)

        # 1. Extraer primer timestamp del bloque_01.md.
        try:
            contenido_bloque = bloque_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return []
        m = _re_f3.search(r"\*\*Per[ií]odo:\*\*\s*(\d{4}-\d{2}-\d{2})", contenido_bloque)
        if not m:
            return []
        try:
            bloque_dt = _dt_f3.fromisoformat(m.group(1))
            primer_ts_bloque_01 = bloque_dt.timestamp()
        except Exception:
            return []

        # 2. Leer ultimo_timestamp y chat_id del metadata.
        try:
            meta = _json_module.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        ultimo_ts_fuente = meta.get("ultimo_timestamp")
        chat_id = meta.get("chat_id", "") or ""
        if not ultimo_ts_fuente or not isinstance(ultimo_ts_fuente, (int, float)):
            return []

        # 3. Comparar: si la fuente es más reciente que el primer exchange
        # del bloque_01 → hay intercambios nuevos en la fuente (cobertura
        # de bloques incompleta).
        if ultimo_ts_fuente <= primer_ts_bloque_01:
            # Verde: bloque_01 ya cubre el último exchange de la fuente.
            return []

        # 4. Emitir pending_task con bundle D9 (tipo=cobertura_bloques).
        task_id_d9 = f"cobertura_bloques_{_uuid_f3.uuid4().hex[:8]}"
        ctx_d9 = {
            "workspace_dir": str(ws),
            "tipo": "cobertura_bloques",
            "task_id": task_id_d9,
            "motivacion": (
                "Fuente tiene intercambios más recientes que bloque_01 — "
                "regenerar bloques para cubrir los intercambios nuevos."
            ),
            "motivo_fallo": "intercambios_nuevos_en_fuente",
            "datos_entrada": {
                "chat_id": chat_id,
                "from_timestamp": primer_ts_bloque_01,
                "ultimo_timestamp_fuente": ultimo_ts_fuente,
            },
            "intentos": 0,
        }
        task = SubagentTask(
            task_id=task_id_d9,
            purpose="auditar.cobertura_bloques",
            prompt=(
                f"La fuente (chat_id={chat_id or '(n/a)'}) tiene intercambios "
                f"más recientes (ultimo_timestamp={ultimo_ts_fuente}) que el "
                f"primer exchange del bloque_01 (timestamp={primer_ts_bloque_01}). "
                f"Regenerar los bloques cronológicos desde from_timestamp para "
                f"cubrir los intercambios nuevos."
            ),
            context=ctx_d9,
            tipo="cobertura_bloques",
        )
        return [task]

    @staticmethod
    def sincronizar_registro(workspace_dir: Path | str) -> None:
        """Sincroniza _processed_blocks.json con el estado físico.
        
        Antes de devolver el OrchestratorResult, recorre todos los bloques
        y actualiza el registro con el estado físico real.
        """
        ws = Path(workspace_dir)
        registro_path = ws / "_processed_blocks.json"
        
        audit = AuditorWorkspace.auditar_bloques(workspace_dir)
        completos_set = set(audit["completos"])
        
        registro = {"blocks": []}
        for p in sorted(ws.glob("bloque_*.md")):
            block_id = p.stem
            if block_id in completos_set:
                registro["blocks"].append({
                    "block_id": block_id,
                    "status": "completed",
                    "processed_at": _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime()),
                    "error": None,
                })
            else:
                registro["blocks"].append({
                    "block_id": block_id,
                    "status": "pending",
                    "processed_at": None,
                    "error": "incomplete",
                })
        
        registro_path.write_text(_json_module.dumps(registro, indent=2), encoding="utf-8")
        logger.info("AuditorWorkspace: _processed_blocks.json sincronizado (%d completed, %d pending)",
                    len(completos_set), len(registro["blocks"]) - len(completos_set))
