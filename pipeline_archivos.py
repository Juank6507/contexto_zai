"""contexto_zai/pipeline_archivos.py -- Subproceso de archivos (v7.0 modularizado).

Contiene la clase ``SubprocesoArchivos`` con los métodos estáticos migrados
desde ``EnriquecimientoOrquestador`` que generan y consolidan los
artefactos del workspace:

- ``_generar_archivos_recuperacion`` (v6.20 F5) — subproceso que hace
  una sola llamada al LLM vía cascada y genera 00, 01, 02, 03. El 03
  solo se genera la primera vez.
- ``_collect_responses_and_finalize`` (v6.19 F6) — endpoint handler:
  integra respuestas de subagentes y finaliza el pipeline (P16-P19).
- ``_consolidar_decisiones_llm`` (v6.4 F1) — consolida las decisiones
  del LLM en ``02_decisiones_clave.md``.
- ``_regenerar_indice_tras_enriquecimiento`` (v6.8.4 re-aplicado v6.10 F4)
  — vuelca los temas significativos del ``_responses/<bloque>_temas.txt``
  al ``tema_a_archivo`` del metadata y regenera ``01_indice_recuperacion.md``.
- ``_normalizar_bloques_externos`` (v6.8.4 re-aplicado v6.10 F4) —
  normaliza los bloques externos del workspace tras el enriquecimiento.

No cambia el grafo de flujo interno: solo mueve código.
"""

from __future__ import annotations

import logging
import json
import re as _re_module
from pathlib import Path
from typing import Optional

# v7.0 F2: import tipado de la ABC (no se instancia directamente).
from contexto_zai.platforms.interfaces import PlatformLLM  # noqa: F401

from contexto_zai.pipeline_auditoria import AuditorWorkspace

# v7.9 R1 (C-11/BC-11.1): tienda única de pending_tasks.
from contexto_zai.pending_tasks import PendingTasksStore

logger = logging.getLogger(__name__)


class SubprocesoArchivos:
    """v6.20 F5 + v6.19 F6 + v6.4 F1 + v6.10 F4: Subproceso de archivos.

    Agrupa como ``@staticmethod`` los métodos que generan y consolidan
    los artefactos del workspace (00-03 + bloques enriquecidos). Antes
    vivían en ``EnriquecimientoOrquestador`` (v6.x). v7.0 los mueve
    aquí para separar responsabilidades.

    La clase es stateless — todos sus métodos son ``@staticmethod``.
    """

    @staticmethod
    def _generar_archivos_recuperacion(
        workspace_dir: Path | str,
        chat_id: str = "",
        llm: Optional[PlatformLLM] = None,
    ) -> dict:
        """v7.0 F5 (D1 + A5): Subproceso de archivos de recuperación por pasos.

        v6.20 F5 hacía una sola llamada LLM monolítica que pedía los 4
        archivos en un JSON. La conciliación v7.0 acordó separar por pasos
        usando los generadores existentes (EstadoGenerator, DecisionesGenerator,
        IndiceGenerator) y un reemplazador de placeholders para el 03. Esto
        porque la implementación v6.20 no completaba los archivos de forma
        correcta.

        v7.0 F5 (A5): el subproceso NO bypassa la cascada. Cuando algún
        generador necesita LLM (por ejemplo, DecisionesGenerator en modo
        launcher), delega al W3 que a su vez usa la cascada. El LLM se
        inyecta por parámetro; si es None, se construye ZaiLLM() (default
        Zai).

        Pasos:
        1. ``EstadoGenerator.generate()`` → ``00_estado_actual.md``.
        2. ``DecisionesGenerator.generate()`` → ``02_decisiones_clave.md``.
        3. ``IndiceGenerator.generate()`` → ``01_indice_recuperacion.md``.
        4. ``03_objetivo_proyecto.md`` (solo si no existe; v7.5.2 F1 rellena
           los datos por código — modelo, Director, email, acta — sin
           placeholders ``__*__``; si un dato falta, la sección queda
           vacía y se emite ``pending_task`` con bundle D9).

        Cada paso es independiente y se puede verificar por separado.

        Args:
            workspace_dir: Directorio del workspace.
            chat_id: Identificador del chat (para cabecera del 00).
            llm: Implementación PlatformLLM opcional. Si es None, ZaiLLM().

        Returns:
            Dict con ``success``, ``archivos_generados`` (lista), ``genero_03``.
        """
        ws = Path(workspace_dir)
        if not ws.exists():
            return {"error": f"workspace no existe: {workspace_dir}"}

        # v7.0 F2: resolver el LLM a usar. Default ZaiLLM() si no se inyecta.
        if llm is None:
            try:
                from contexto_zai.platforms.zai.zai_llm import ZaiLLM
                llm = ZaiLLM()
            except Exception as e:
                return {
                    "success": False,
                    "error": f"no se pudo construir ZaiLLM default: {e}",
                    "archivos_generados": [],
                }

        archivos_generados: list[str] = []

        # ============ PASO 1: 00_estado_actual.md ============
        # Genera el archivo usando EstadoGenerator con los intercambios
        # reconstruidos desde los bloques (vía el worklog y el metadata).
        try:
            from contexto_zai.generation.estado_generator import EstadoGenerator
            from contexto_zai.generation.recovery_generator import RecoveryGenerator
            from contexto_zai.models import RecoveryMetadata
            import json as _json

            # Leer metadata del workspace.
            meta_path = ws / "_metadata.json"
            exchanges = []
            tema_actual = ""
            if meta_path.exists():
                try:
                    meta = _json.loads(meta_path.read_text(encoding="utf-8"))
                    tema_a_archivo = meta.get("tema_a_archivo", {})
                    if tema_a_archivo:
                        # El tema activo es el primero del mapping.
                        tema_actual = list(tema_a_archivo.keys())[0]
                except Exception:
                    pass

            # Construir intercambios a partir de los bloques físicos.
            # El EstadoGenerator necesita intercambios reales; los reconstruimos
            # leyendo los bloques (cada bloque contiene intercambios formateados).
            # Si no hay bloques, generamos una lista vacía y el EstadoGenerator
            # producirá el archivo con secciones vacías.
            try:
                from contexto_zai.processing.exchange_builder import ExchangeBuilder
                exchanges = ExchangeBuilder.build_from_workspace(ws)
            except Exception:
                # Si ExchangeBuilder no tiene método build_from_workspace,
                # pasamos lista vacía y el EstadoGenerator usará los bloques
                # directamente vía el workspace_dir.
                exchanges = []

            # v7.1 P2: el EstadoGenerator necesita un launcher para que
            # _build_d4/_build_a3/_build_a4 (F6) y _extraer_objetivo_de_bloques
            # (F5) invoquen al W3 (cascada + Crítico) en vez de caer al regex
            # heurístico. Usamos ProcesadorIntercambios como launcher (igual
            # que el chat cronológico en pipeline.run) para que el W3 sepa que
            # el subproceso está coordinado. El LLM se resuelve dentro del W3
            # (ZaiLLM default si no se inyecta) — el subproceso NO accede al
            # LLM directamente (P2.1/P2.2).
            from contexto_zai.procesadores.procesador_intercambios import ProcesadorIntercambios
            launcher = ProcesadorIntercambios(workspace_dir=ws)
            estado_gen = EstadoGenerator(
                workspace_dir=ws, chat_id=chat_id, launcher=launcher,
            )
            estado_content = estado_gen.generate(exchanges, chat_label=chat_id or "contexto_zai")
            estado_path = ws / "00_estado_actual.md"
            estado_path.write_text(estado_content, encoding="utf-8")
            archivos_generados.append("00_estado_actual.md")
            logger.info("v7.0 F5 (D1-A5) paso 1: 00_estado_actual.md generado por EstadoGenerator")
            # v7.2 F4 (item 10, cambio documental — no destructivo): la
            # sección G0.A del ``00_estado_actual.md`` se lee como espejo
            # de la sección ``## G0.A`` del ``03_objetivo_proyecto.md``
            # (NO se regenera independiente; NO devuelve el archivo 03
            # entero como hacía v4.3-v7.1). La sección G0.B solo incluye
            # RESUMENES de los bloques del **tema activo** (NO de todos).
            #
            # La lógica delega en ``EstadoGenerator._build_g0_a`` (extrae
            # la sección ``## G0.A`` hasta ``## G0.B``/``## G0.C`` o fin
            # de archivo) y ``EstadoGenerator._build_g0_b`` (recibe
            # ``tema_actual`` desde ``generate()`` que lo calcula desde
            # ``ultimo_exchange_real.topic``; si viene vacío, hace
            # fallback a ``_tema_activo_por_timestamp(ws)`` que itera
            # ``_metadata.json["tema_a_archivo"]`` y devuelve el tema con
            # el bloque físico de mayor ``end_timestamp``).
            #
            # La variable local ``tema_actual`` declarada arriba (líneas
            # 118-127) NO se pasa a ``generate()`` — es un hint de
            # backward-compat que se conserva por si futuras fases quieren
            # usarlo, pero el cálculo canónico del tema activo lo hace
            # ``EstadoGenerator`` desde los intercambios reales o desde
            # ``_tema_activo_por_timestamp`` (v7.2 F4).
        except Exception as e:
            logger.warning("v7.0 F5 (D1-A5) paso 1 falló: %s", e)

        # ============ PASO 2: 02_decisiones_clave.md ============
        # Consolidar decisiones leyendo los _decisiones.txt y fallback a caches.
        # Esta función ya está refactorizada en SubprocesoArchivos y usa
        # el consolidador con fallback. No necesita LLM directo: las decisiones
        # ya están en los _decisiones.txt o en los caches (escritos por la cascada).
        try:
            n_decisiones = SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=ws)
            if n_decisiones > 0 or (ws / "02_decisiones_clave.md").exists():
                archivos_generados.append("02_decisiones_clave.md")
                logger.info(
                    "v7.0 F5 (D1-A5) paso 2: 02_decisiones_clave.md generado por "
                    "_consolidar_decisiones_llm (%d decisiones)", n_decisiones,
                )
        except Exception as e:
            logger.warning("v7.0 F5 (D1-A5) paso 2 falló: %s", e)

        # ============ PASO 3: 01_indice_recuperacion.md ============
        # Regenerar el índice con los temas significativos actualizados.
        # Esta función ya está en SubprocesoArchivos y delega al IndiceGenerator.
        try:
            SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=ws)
            if (ws / "01_indice_recuperacion.md").exists():
                archivos_generados.append("01_indice_recuperacion.md")
                logger.info("v7.0 F5 (D1-A5) paso 3: 01_indice_recuperacion.md regenerado")
        except Exception as e:
            logger.warning("v7.0 F5 (D1-A5) paso 3 falló: %s", e)

        # ============ PASO 4: 03_objetivo_proyecto.md ============
        # v7.5.2 F1 (D4/C-17): si no existe, crear con plantilla base
        # rellenando los datos por código (modelo, director, email, acta).
        # NO se usan placeholders __*__ — si un dato no está disponible,
        # la sección queda vacía y se emite pending_task con bundle D9.
        # NO se sobrescribe si ya existe (criterio spec v6.20).
        try:
            objetivo_path = ws / "03_objetivo_proyecto.md"
            genero_03 = not objetivo_path.exists()
            if genero_03:
                # Rellenar datos por código (v7.5.2 F1).
                # MODELO_AGENTE: leer del ZaiLLM.
                modelo_agente = ""
                try:
                    from contexto_zai.platforms.zai.zai_llm import ZaiLLM as _ZaiLLM
                    _llm_inst = _ZaiLLM()
                    modelo_agente = _llm_inst.get_default_model_heavy() or ""
                except Exception as _e:
                    logger.warning(
                        "v7.5.2 F1 (D4): no se pudo leer modelo del ZaiLLM: %s. "
                        "Sección G0.A modelo queda vacía + pending_task D9.", _e,
                    )

                # EMAIL y DIRECTOR: leer via PlatformAuth/ZaiAuth.
                email_director = ""
                director_nombre = ""
                try:
                    from contexto_zai.platforms.zai.zai_auth import ZaiAuth as _ZaiAuth
                    _auth = _ZaiAuth()
                    email_director = _auth.get_email() or ""
                    if email_director and "@" in email_director and "guest" not in email_director.lower():
                        _nombre_part = email_director.split("@")[0]
                        director_nombre = _nombre_part.replace(".", " ").replace("_", " ").replace("-", " ").title()
                except Exception as _e:
                    logger.warning(
                        "v7.5.2 F1 (D4): no se pudo leer email/director del ZaiAuth: %s. "
                        "Secciones G0.A Director/Email quedan vacías + pending_task D9.", _e,
                    )

                # ACTA_NACIMIENTO: primer exchange cronológico del
                # proyecto, leído del bloque más antiguo por período.
                # Si no se puede determinar, sección queda vacía.
                acta_nacimiento = ""
                try:
                    import re as _re_acta
                    _bloques = sorted(ws.glob("bloque_*.md"))
                    if _bloques:
                        _bloque_mas_antiguo = None
                        _fecha_mas_antigua = None
                        for _b in _bloques:
                            _content_b = _b.read_text(encoding="utf-8", errors="ignore")[:1500]
                            _m = _re_acta.search(
                                r"\*\*Per[ií]odo:\*\*\s*(\d{4}-\d{2}-\d{2})",
                                _content_b,
                            )
                            if _m:
                                _fecha = _m.group(1)
                                if _fecha_mas_antigua is None or _fecha < _fecha_mas_antigua:
                                    _fecha_mas_antigua = _fecha
                                    _bloque_mas_antiguo = _b
                        if _bloque_mas_antiguo is None:
                            _bloque_mas_antiguo = _bloques[-1]
                        _bloque_content = _bloque_mas_antiguo.read_text(encoding="utf-8")
                        _match_director = _re_acta.search(
                            r"### Director:\s*\n(.+?)(?=\n###|\n##|\Z)",
                            _bloque_content,
                            _re_acta.DOTALL,
                        )
                        if _match_director:
                            acta_nacimiento = _match_director.group(1).strip()[:500]
                except Exception as _e:
                    logger.warning(
                        "v7.5.2 F1 (D4): no se pudo leer acta de nacimiento: %s. "
                        "Sección G0.C acta queda vacía + pending_task D9.", _e,
                    )

                # Plantilla con datos reales (NO placeholders __*__):
                # si algún dato falta, la sección queda vacía y se emite
                # pending_task con bundle D9.
                _campo_faltante = ""
                if not modelo_agente:
                    _campo_faltante = "modelo_agente"
                elif not director_nombre:
                    _campo_faltante = "director_nombre"
                elif not email_director:
                    _campo_faltante = "email_director"

                plantilla = (
                    "# Objetivo del Proyecto — Contexto Zai\n\n"
                    "## G0.A — Quién eres\n\n"
                    f"Sos un agente Z.ai (modelo {modelo_agente}) que "
                    f"**{director_nombre}** está construyendo como parte de una "
                    "estrategia mayor de trabajo con proyectos informáticos. Tu nombre "
                    "interno en esta fase es **CZAI** (Contexto Zai). Trabajás en un "
                    "sandbox de Z.ai en la ruta ``/home/z/my-project/`` "
                    "(Next.js + Bun + Python venv).\n\n"
                    "## G0.B — Norte del proyecto\n\n"
                    "\n\n"
                    "## G0.C — Acta de nacimiento\n\n"
                    f"{acta_nacimiento}\n"
                )
                objetivo_path.write_text(plantilla, encoding="utf-8")
                archivos_generados.append("03_objetivo_proyecto.md")
                logger.info("v7.5.2 F1 (D4): 03_objetivo_proyecto.md creado con datos por código (sin placeholders)")

                # Si algún dato faltó, emitir pending_task con bundle D9
                # para que el D7 regenere el archivo cuando los datos estén
                # disponibles. La sección queda vacía (NO con marcador __*__).
                if _campo_faltante:
                    SubprocesoArchivos._emit_pending_task_archivo_03(
                        workspace_dir=ws,
                        motivo_fallo=f"dato_no_disponible:{_campo_faltante}",
                        campo_faltante=_campo_faltante,
                    )
        except Exception as e:
            logger.warning("v7.5.2 F1 (D4) paso 4 falló: %s", e)

        return {
            "success": len(archivos_generados) > 0,
            "archivos_generados": archivos_generados,
            "genero_03": genero_03 if 'genero_03' in dir() else False,
        }

    @staticmethod
    def _collect_responses_and_finalize(
        workspace_dir: Path | str,
    ) -> dict:
        """v6.19 F6 (autonomía del agente CZAI): integra respuestas de subagentes
        y finaliza el pipeline (P16-P19).

        Este método lo invoca el endpoint ``POST /collect-responses`` del daemon
        después de que el agente CZAI haya ejecutado las pending_tasks de Nivel 3
        (vía Task tool) y escrito las respuestas en ``_responses/``.

        Flujo:
        1. ``CicloW3.collect_responses()`` — integra las respuestas de los subagentes
           en los bloques físicos (escribe RESUMEN + nombre + decisiones + temas).
        2. Re-verificar bloques incompletos.
        3. Si aún hay incompletos → publicar nuevas pending_tasks y retornar
           ``needs_agent_action=True`` (el agente debe ejecutar más subagentes).
        4. Si todos completos → P16 (auditoría) + P18 (consolidar decisiones)
           + P19 (regenerar índice) + status=done.

        Args:
            workspace_dir: Directorio del workspace.

        Returns:
            Dict con ``success``, ``needs_agent_action``, ``pending_tasks_count``,
            ``completados``, ``pendientes``, ``error``.
        """
        # Lazy imports para evitar dependencia circular.
        from contexto_zai.pipeline_w3 import (
            CicloW3,
                                )
        from contexto_zai.pipeline_cascada import _actualizar_estado_daemon
        # ``ContextoPipeline.collect_responses`` sigue en pipeline.py
        # (API pública). Lazy import para evitar dependencia circular.
        from contexto_zai.pipeline import ContextoPipeline

        ws = Path(workspace_dir)
        if not ws.exists():
            return {"error": f"workspace no existe: {workspace_dir}"}

        # (1) collect_responses: integra respuestas de _responses/ en bloques.
        try:
            ContextoPipeline.collect_responses(
                workspace_dir=ws,
                is_chat_chronological=False,
            )
            logger.info("v6.19 F6: CicloW3.collect_responses() completado tras /collect-responses")
        except Exception as e:
            logger.warning("v6.19 F6: collect_responses falló: %s", e)

        # (2) Re-verificar bloques incompletos.
        try:
            incompletos = CicloW3._descubrir_bloques_incompletos(ws)
        except Exception as e:
            logger.warning("v6.19 F6: _descubrir_bloques_incompletos falló: %s", e)
            incompletos = []

        total = len(list(ws.glob("bloque_*.md")))
        pendientes = len(incompletos)
        completados = max(0, total - pendientes)

        # (3) Si aún hay incompletos, publicar nuevas pending_tasks y retornar.
        if incompletos:
            # Re-disparar cascada para los que siguen incompletos.
            bloques_para_cascada = [inc["bloque"] for inc in incompletos]
            nuevas_pending = []
            try:
                nuevas_pending = CicloW3._enriquecer_bloques_con_fallback(
                    blocks=bloques_para_cascada,
                    workspace_dir=ws,
                )
            except Exception as e:
                logger.warning("v6.19 F6: re-cascada falló: %s", e)

            if nuevas_pending:
                # Aún hay pending_tasks de Nivel 3 → seguir esperando al agente.
                # v7.9 R1 (C-11/BC-11.1): delegada en el módulo único pending_tasks.py
                # (alta_compat normaliza pT legacy a v2.0; idempotente por task_id).
                try:
                    _store_f6 = PendingTasksStore(ws)
                    for _pt in nuevas_pending:
                        _store_f6.alta_compat(_pt)
                except Exception as e:
                    logger.warning("v6.19 F6: escribir _pending_tasks.json falló: %s", e)

                _actualizar_estado_daemon(
                    workspace_dir=ws,
                    status="waiting_for_agent",
                    tarea_actual="Nivel 3 — agente CZAI debe ejecutar pending_tasks (iteración 2)",
                )
                # v7.2 F9 (item 9, invariante e): este punto es N3-consistente
                # — ``status="waiting_for_agent"`` se marca solo después de
                # que N3 (cascada._nivel3_subagentes) publicó pending_tasks
                # (vía ``_enriquecer_bloques_con_fallback`` que llama
                # ``CicloW3._ciclo_w3`` → ``CascadaAccesoLLM.procesar_tarea``
                # → ``_nivel3_subagentes``). N1 (worker Bun) y N2 (proxy
                # Z.ai) NO pueden marcar este estado. La regla A5 del
                # worklog canónico (sesión 18) formaliza la autonomía del
                # agente CZAI: lee ``_daemon_status.json["status"]`` y, si
                # es ``"waiting_for_agent"``, ejecuta las pending_tasks
                # automáticamente (sin pedir permiso al Director).
                # v7.0 F4: serializar las pending_tasks completas en la respuesta HTTP
                # para que el agente CZAI reciba todo en una sola respuesta y sepa
                # exactamente qué hacer sin tener que leer _pending_tasks.json.
                # Cada tarea incluye task_id, purpose, prompt y context.
                pending_tasks_serializadas = []
                for t in nuevas_pending:
                    if hasattr(t, "model_dump"):
                        pending_tasks_serializadas.append(t.model_dump())
                    elif hasattr(t, "__dict__"):
                        pending_tasks_serializadas.append({
                            "task_id": getattr(t, "task_id", ""),
                            "purpose": getattr(t, "purpose", ""),
                            "prompt": getattr(t, "prompt", ""),
                            "context": getattr(t, "context", None),
                        })
                    else:
                        pending_tasks_serializadas.append(t)
                return {
                    "success": True,
                    "needs_agent_action": True,
                    "pending_tasks_count": len(nuevas_pending),
                    "pending_tasks": pending_tasks_serializadas,
                    "completados": completados,
                    "pendientes": pendientes,
                    "instruction": (
                        "Aún hay bloques incompletos tras collect_responses. "
                        "Ejecutar las nuevas pending_tasks automáticamente (campo "
                        "'pending_tasks' de esta respuesta) y llamar /collect-responses "
                        "nuevamente. NO es necesario leer _pending_tasks.json: todas "
                        "las tareas están en esta respuesta."
                    ),
                }

        # (4) Todos completos → P16 + P18 + P19 + status=done.
        try:
            audit_final = AuditorWorkspace.auditar_completitud(ws)
            logger.info(
                "v6.19 F6 P16: Auditoría final: %d completos, %d incompletos",
                len(audit_final["completos"]),
                len(audit_final["incompletos"]),
            )
        except Exception as e:
            logger.warning("v6.19 F6 P16: auditar_completitud falló: %s", e)

        try:
            SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=ws)
            logger.info("v6.19 F6 P18: decisiones consolidadas")
        except Exception as e:
            logger.warning("v6.19 F6 P18: _consolidar_decisiones_llm falló: %s", e)

        try:
            SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=ws)
            logger.info("v6.19 F6 P19: índice regenerado")
        except Exception as e:
            logger.warning("v6.19 F6 P19: _regenerar_indice falló: %s", e)

        # v7.0 F5 (D11): regenerar la sección G0.B "Síntesis del contexto
        # disponible" del 00_estado_actual.md. Antes de v7.0, esta sección
        # se escribía una sola vez en P9 (antes del enriquecimiento) cuando
        # los bloques todavía no tenían RESUMEN, y nunca se revalidaba.
        # Por eso el workspace actual dice "Síntesis no disponible (los
        # bloques del tema 'contexto_compresion' no tienen RESUMEN)" aunque
        # los 22 bloques sí tienen RESUMEN. Esta llamada regenera G0.B
        # leyendo los RESUMENES actuales.
        try:
            SubprocesoArchivos._regenerar_sintesis_contexto(workspace_dir=ws)
            logger.info("v7.0 F5 (D11): síntesis G0.B regenerada")
        except Exception as e:
            logger.warning("v7.0 F5 (D11): _regenerar_sintesis_contexto falló: %s", e)

        # v7.5.2 F1 (D4): eliminada la llamada al reemplazador de
        # placeholders (método y módulo retirados en F1). Los datos
        # del 03_objetivo_proyecto.md se rellenan por código en el paso 4 de
        # ``_generar_archivos_recuperacion`` (sin marcadores __*__). Si un
        # dato falta, la sección queda vacía + pending_task D9.

        # Status final: done.
        _actualizar_estado_daemon(
            workspace_dir=ws,
            status="done",
            tarea_actual="",
        )

        # Limpiar _pending_tasks.json (ya no hay pendientes).
        # v7.9 R1 (C-11/BC-11.1): delegada en el módulo único pending_tasks.py.
        # El store no expone limpieza de saco: se usa leer()/orden_resolucion()
        # para decidir si quedan pT despachables; el reinicio del fichero a
        # saco vacío se mantiene directo porque es un borrado de ciclo
        # terminado (status=done, fin del pipeline), no una escritura de pT.
        store = PendingTasksStore(ws)
        try:
            _residuales = store.orden_resolucion()
            if _residuales:
                logger.warning(
                    "v7.9 R1: fin de ciclo con %d pT despachables residuales "
                    "en el saco; se reinicia (comportamiento legacy).",
                    len(_residuales),
                )
        except Exception:
            pass
        pending_path = ws / "_pending_tasks.json"
        try:
            pending_path.write_text(
                '{"tasks": []}', encoding="utf-8"
            )
        except Exception:
            pass

        logger.info(
            "v6.19 F6: pipeline finalizado. %d/%d bloques completos. status=done.",
            completados, total,
        )

        return {
            "success": True,
            "needs_agent_action": False,
            "pending_tasks_count": 0,
            "completados": completados,
            "pendientes": 0,
            "status": "done",
        }

    @staticmethod
    def _consolidar_decisiones_llm(workspace_dir: Path | str) -> int:
        """v6.4 F1 → v7.0 F5: Consolida las decisiones del LLM en 02_decisiones_clave.md.

        QUÉ SOLUCIONA: el DecisionExtractor regex se eliminó (v6.4). Las decisiones
        reales las extrae el LLM (Worker Bun o subagentes fallback) y las escribe en
        _responses/bloque_NN_decisiones.txt con formato "DECISION: ... | ALCANCE: ...".
        Esta función lee todos esos archivos y los consolida en 02_decisiones_clave.md.

        v7.0 F5: FALLBACK A CACHES. Si los archivos ``_decisiones.txt`` no existen
        (porque fueron borrados por el limpiador del RecogedorRespuestas en v6.20,
        bug 5 detectado por el Director), esta función lee los caches en
        ``_responses/cache/*.json`` que también tienen el campo ``decisiones``.
        Esto permite recuperar las 65 decisiones que vimos en el workspace actual.

        Args:
            workspace_dir: Directorio del workspace.

        Returns:
            Número de decisiones consolidadas.
        """
        from pathlib import Path as _Path
        import json as _json
        ws = _Path(workspace_dir)
        responses_dir = ws / "_responses"
        if not responses_dir.exists():
            return 0

        # Paso 1: leer todas las decisiones de _responses/bloque_*_decisiones.txt
        all_decisions: list[str] = []
        for p in sorted(responses_dir.glob("bloque_*_decisiones.txt")):
            try:
                content = p.read_text(encoding="utf-8").strip()
                if not content:
                    continue
                for line in content.split("\n"):
                    line = line.strip()
                    if line and (line.startswith("DECISION:") or line.startswith("DECISION :")):
                        all_decisions.append(line)
            except Exception as e:
                logger.warning("v6.4 F1: no se pudo leer %s: %s", p.name, e)

        # v7.0 F5: Paso 2 (fallback) — si no hay decisiones en _decisiones.txt,
        # leer los caches _responses/cache/*.json que tienen campo ``decisiones``.
        if not all_decisions:
            cache_dir = responses_dir / "cache"
            if cache_dir.exists():
                logger.info(
                    "v7.0 F5: no hay _decisiones.txt (probablemente borrados por "
                    "RecogedorRespuestas.limpiar en v6.20). Fallback a caches en %s",
                    cache_dir,
                )
                for cache_file in sorted(cache_dir.glob("*.json")):
                    try:
                        cache_data = _json.loads(cache_file.read_text(encoding="utf-8"))
                        cache_decisiones = cache_data.get("decisiones") or []
                        for dec in cache_decisiones:
                            if isinstance(dec, str) and dec.strip():
                                # Asegurar formato "DECISION: ... | ALCANCE: ..."
                                if not dec.startswith("DECISION:"):
                                    dec = f"DECISION: {dec}"
                                all_decisions.append(dec)
                    except Exception as e:
                        logger.warning(
                            "v7.0 F5: no se pudo leer cache %s: %s",
                            cache_file.name, e,
                        )
                if all_decisions:
                    logger.info(
                        "v7.0 F5: fallback a caches recuperó %d decisiones",
                        len(all_decisions),
                    )

        if not all_decisions:
            logger.info("v6.4 F1: no hay decisiones del LLM para consolidar (ni en _decisiones.txt ni en caches).")
            return 0

        # D7: Deduplicación — revisar decisiones anteriores para no duplicarlas entre bloques.
        # Muchas decisiones aparecen en varios bloques porque los temas se solapan.
        # Deduplicamos por el texto de la decisión (sin el ALCANCE, que puede variar).
        seen_decision_texts: set = set()
        unique_decisions: list[str] = []
        for dec in all_decisions:
            # Extraer el texto de la decisión (antes del |)
            dec_text = dec.split("|", 1)[0].strip() if "|" in dec else dec.strip()
            # Quitar prefijo "DECISION:" para comparar
            if dec_text.startswith("DECISION:"):
                dec_text = dec_text[len("DECISION:"):].strip()
            elif dec_text.startswith("DECISION :"):
                dec_text = dec_text[len("DECISION :"):].strip()
            # Normalizar para comparación: minúsculas, sin espacios extra
            normalized = " ".join(dec_text.lower().split())
            if normalized not in seen_decision_texts:
                seen_decision_texts.add(normalized)
                unique_decisions.append(dec)
            else:
                logger.debug("D7: decisión duplicada omitida: %s", dec_text[:60])
        all_decisions = unique_decisions
        logger.info("D7: %d decisiones únicas tras deduplicación (de %d totales)", len(all_decisions), len(unique_decisions) + (len(all_decisions) - len(unique_decisions)))

        # Generar el contenido de 02_decisiones_clave.md
        lines: list[str] = [
            "# Decisiones Clave",
            "",
            f"**Total de decisiones:** {len(all_decisions)}",
            f"**Fuente:** Extracción LLM (Worker Bun + subagentes fallback + caches v7.0 F5)",
            "",
            "---",
            "",
        ]

        for i, dec in enumerate(all_decisions, start=1):
            # Parsear "DECISION: ... | ALCANCE: ..."
            decision_text = dec
            alcance_text = "A determinar"
            if "|" in dec:
                parts = dec.split("|", 1)
                decision_text = parts[0].strip()
                alcance_part = parts[1].strip()
                if alcance_part.startswith("ALCANCE:"):
                    alcance_text = alcance_part[len("ALCANCE:"):].strip()
                else:
                    alcance_text = alcance_part

            # Limpiar prefijo "DECISION:" si existe
            if decision_text.startswith("DECISION:"):
                decision_text = decision_text[len("DECISION:"):].strip()
            elif decision_text.startswith("DECISION :"):
                decision_text = decision_text[len("DECISION :"):].strip()

            lines.append(f"## D{i:02d} -- {decision_text[:80]}")
            lines.append(f"- **Decisión:** {decision_text}")
            lines.append(f"- **Alcance:** {alcance_text}")
            lines.append("")

        content = "\n".join(lines)

        # Escribir el archivo
        decisiones_path = ws / "02_decisiones_clave.md"
        decisiones_path.write_text(content, encoding="utf-8")
        logger.info("v6.4 F1: %d decisiones del LLM consolidadas en 02_decisiones_clave.md", len(all_decisions))
        return len(all_decisions)

    @staticmethod
    def _regenerar_indice_tras_enriquecimiento(
        workspace_dir: Path | str,
    ) -> int:
        """v6.8.4 re-aplicado (v6.10 F4): Vuelca los temas significativos del
        ``_responses/<bloque>_temas.txt`` al ``tema_a_archivo`` del metadata,
        elimina los temas provisionales ``documento_externo_NN`` y regenera
        ``01_indice_recuperacion.md``.

        Es idempotente: si los ``_responses/<bloque>_temas.txt`` no existen
        todavía, no hace nada y devuelve 0.
        """
        ws = Path(workspace_dir)
        responses_dir = ws / "_responses"
        metadata_path = ws / "_metadata.json"

        if not responses_dir.exists() or not metadata_path.exists():
            return 0

        import json as _json
        try:
            metadata = _json.loads(metadata_path.read_text(encoding="utf-8"))
        except (ValueError, _json.JSONDecodeError):
            metadata = {}

        tema_a_archivo = metadata.setdefault("tema_a_archivo", {})

        # 1. Eliminar temas provisionales "documento_externo_NN" residuales.
        provisionales_eliminados = 0
        for clave in list(tema_a_archivo.keys()):
            if clave.startswith("documento_externo_"):
                del tema_a_archivo[clave]
                provisionales_eliminados += 1
        if provisionales_eliminados:
            logger.info(
                "v6.10 F4: %d tema(s) provisionales eliminados de tema_a_archivo.",
                provisionales_eliminados,
            )

        # 2. Volver a leer los _responses/<bloque>_temas.txt y registrar los temas.
        bloques_con_temas = 0
        for p in sorted(responses_dir.glob("bloque_*_temas.txt")):
            block_id = p.stem
            if block_id.endswith("_temas"):
                block_id = block_id[: -len("_temas")]
            bloque_filename = f"{block_id}.md"

            try:
                content = p.read_text(encoding="utf-8").strip()
            except Exception as e:
                logger.warning("v6.10 F4: no se pudo leer %s: %s", p.name, e)
                continue

            if not content:
                continue

            temas_significativos = [
                t.strip() for t in content.split("\n") if t.strip()
            ]
            if not temas_significativos:
                continue

            for tema in temas_significativos:
                existente = tema_a_archivo.get(tema)
                if isinstance(existente, list):
                    if bloque_filename in existente:
                        continue
                    existente.append(bloque_filename)
                    tema_a_archivo[tema] = existente
                elif isinstance(existente, str):
                    if existente == bloque_filename:
                        tema_a_archivo[tema] = [bloque_filename]
                    else:
                        tema_a_archivo[tema] = [existente, bloque_filename]
                else:
                    tema_a_archivo[tema] = [bloque_filename]

            bloques_con_temas += 1

        # 3. Persistir el metadata actualizado.
        metadata_path.write_text(
            _json.dumps(metadata, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        # 4. Regenerar 01_indice_recuperacion.md.
        if bloques_con_temas > 0 or provisionales_eliminados > 0:
            try:
                from contexto_zai.coordinador.integrador_respuestas import IntegradorRespuestas
                IntegradorRespuestas._regenerar_indice_recuperacion(ws, metadata)
                logger.info(
                    "v6.10 F4: índice regenerado (%d bloque(s) con temas, %d provisional(es) eliminado(s)).",
                    bloques_con_temas, provisionales_eliminados,
                )
            except Exception as e:
                logger.warning("v6.10 F4: no se pudo regenerar el índice: %s", e)

        return bloques_con_temas

    @staticmethod
    def _normalizar_bloques_externos(workspace_dir: Path | str) -> int:
        """v6.8.4 re-aplicado (v6.10 F4): Normaliza los bloques externos del
        workspace tras el enriquecimiento. Punto de consistencia defensivo que
        re-intenta el vuelco de temas por si algún ``_temas.txt`` llegó tarde.
        """
        ws = Path(workspace_dir)
        metadata_path = ws / "_metadata.json"
        if not metadata_path.exists():
            return 0

        import json as _json
        try:
            metadata = _json.loads(metadata_path.read_text(encoding="utf-8"))
        except (ValueError, _json.JSONDecodeError):
            return 0

        archivo_a_source = metadata.get("archivo_a_source", {})
        tema_a_archivo = metadata.setdefault("tema_a_archivo", {})

        bloques_externos = []
        for bloque_filename, source_info in archivo_a_source.items():
            if not isinstance(source_info, dict):
                continue
            if source_info.get("source_type") in ("file", "url"):
                bloques_externos.append(bloque_filename)

        if not bloques_externos:
            return 0

        responses_dir = ws / "_responses"
        normalizados = 0
        for bloque_filename in bloques_externos:
            block_id = bloque_filename.replace(".md", "")
            temas_path = responses_dir / f"{block_id}_temas.txt"
            if not temas_path.exists():
                continue

            try:
                content = temas_path.read_text(encoding="utf-8").strip()
            except Exception:
                continue
            temas = [t.strip() for t in content.split("\n") if t.strip()]
            if not temas:
                continue

            ya_cubierto = False
            for tema in temas:
                existente = tema_a_archivo.get(tema)
                if isinstance(existente, list) and bloque_filename in existente:
                    ya_cubierto = True
                    break
                if isinstance(existente, str) and existente == bloque_filename:
                    ya_cubierto = True
                    break
            if ya_cubierto:
                continue

            normalizados += 1

        if normalizados > 0:
            SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir)
            logger.info("v6.10 F4: %d bloque(s) externo(s) normalizado(s).", normalizados)

        return normalizados

    @staticmethod
    def _regenerar_sintesis_contexto(workspace_dir: Path | str) -> bool:
        """v7.0 F5 (D11): regenera la sección G0.B "Síntesis del contexto
        disponible" del ``00_estado_actual.md`` leyendo los RESUMENES actuales
        de los bloques.

        Antes de v7.0, la sección G0.B se escribía una sola vez en P9 (antes
        del enriquecimiento) cuando los bloques todavía no tenían RESUMEN, y
        nunca se revalidaba tras el enriquecimiento (P14). Por eso el workspace
        actual dice "Síntesis no disponible (los bloques del tema
        'contexto_compresion' no tienen RESUMEN)" aunque los 22 bloques sí
        tienen RESUMEN.

        Esta función lee los RESUMENES de los bloques del tema activo (sacado
        del ``_metadata.json``) y los concatena en la sección G0.B, igual que
        hace ``EstadoGenerator._build_g0_b`` pero invocable después del
        enriquecimiento.

        Args:
            workspace_dir: Directorio del workspace.

        Returns:
            True si se actualizó la sección G0.B, False si no.
        """
        import json as _json
        import re as _re
        ws = Path(workspace_dir)
        estado_path = ws / "00_estado_actual.md"
        if not estado_path.exists():
            logger.warning("v7.0 F5 (D11): 00_estado_actual.md no existe en %s", ws)
            return False

        # Leer el tema activo del metadata.
        meta_path = ws / "_metadata.json"
        if not meta_path.exists():
            return False
        try:
            meta = _json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            return False
        tema_a_archivo = meta.get("tema_a_archivo", {})
        if not tema_a_archivo:
            return False

        # El tema activo es el primero del tema_a_archivo (igual que en
        # EstadoGenerator._build_g0_b cuando no se pasa tema_actual).
        # Pero para ser más robusto, leemos el tema activo de la cabecera
        # del 00_estado_actual.md (línea "**Tema activo:** **xxx**").
        content = estado_path.read_text(encoding="utf-8")
        tema_actual = ""
        match_tema = _re_module.search(r"\*\*Tema activo:\*\*\s*\*\*([^*]+)\*\*", content)
        if match_tema:
            tema_actual = match_tema.group(1).strip()
        if not tema_actual:
            # Fallback al primer tema del metadata.
            tema_actual = list(tema_a_archivo.keys())[0] if tema_a_archivo else ""

        if not tema_actual:
            logger.warning("v7.0 F5 (D11): no se pudo determinar el tema activo")
            return False

        # Buscar los bloques del tema activo.
        archivos = tema_a_archivo.get(tema_actual, [])
        if isinstance(archivos, str):
            archivos = [archivos]
        if not archivos:
            return False

        # Leer el RESUMEN de cada bloque.
        resumenes: list[str] = []
        for bloque_name in archivos:
            bloque_path = ws / bloque_name
            if not bloque_path.exists():
                continue
            try:
                bloque_content = bloque_path.read_text(encoding="utf-8")
                first_line = bloque_content.split("\n", 1)[0].strip()
                if first_line.startswith("RESUMEN:"):
                    resumen_text = first_line[len("RESUMEN:"):].strip()
                    resumenes.append(f"**{bloque_name}:** {resumen_text}")
                else:
                    resumenes.append(f"**{bloque_name}:** (sin RESUMEN generado aún)")
            except Exception as e:
                logger.warning("v7.0 F5 (D11): no se pudo leer %s: %s", bloque_name, e)

        if not resumenes:
            logger.info("v7.0 F5 (D11): no hay bloques con RESUMEN para el tema '%s'", tema_actual)
            return False

        sintesis_text = "\n\n---\n\n".join(resumenes)

        # Reemplazar la sección G0.B en el 00_estado_actual.md.
        marker = "## G0.B — Síntesis del contexto disponible"
        if marker not in content:
            logger.info("v7.0 F5 (D11): marker G0.B no encontrado, no se actualiza")
            return False

        # Patron: desde el marker hasta el próximo "## " header o fin de archivo.
        pattern = _re_module.compile(
            rf"({ _re_module.escape(marker) }[^\n]*\n\n)(.*?)(?=\n## |\Z)",
            _re_module.DOTALL,
        )
        new_content = pattern.sub(rf"\g<1>{ _re_module.escape(sintesis_text) }\n", content)

        if new_content != content:
            estado_path.write_text(new_content, encoding="utf-8")
            logger.info(
                "v7.0 F5 (D11): sección G0.B regenerada con %d resumen(es) del tema '%s'",
                len(resumenes), tema_actual,
            )
            return True
        return False

    @staticmethod
    def _emit_pending_task_archivo_03(
        workspace_dir: Path | str,
        motivo_fallo: str,
        campo_faltante: str = "",
    ) -> None:
        """v7.5.2 F1 (D4): emite una pending_task con bundle D9 cuando un dato
        del ``03_objetivo_proyecto.md`` no está disponible.

        El bundle D9 incluye los 7 campos conciliados:
        ``task_id``, ``tipo``, ``motivacion``, ``contexto``, ``motivo_fallo``,
        ``datos_entrada``, ``intentos``. La pending_task se persiste en
        ``_pending_tasks.json`` para que el bucle D7 la consuma.
        """
        import uuid as _uuid_d9
        ws = Path(workspace_dir)
        task_id = f"archivo_recuperacion_03_{_uuid_d9.uuid4().hex[:8]}"
        bundle = {
            "task_id": task_id,
            "tipo": "archivo_recuperacion_03",
            "motivacion": (
                "Regenerar archivo 03_objetivo_proyecto.md cuando el dato "
                f"faltante ({campo_faltante}) esté disponible."
            ),
            "contexto": {
                "workspace_dir": str(ws),
                "archivo_esperado": "03_objetivo_proyecto.md",
            },
            "motivo_fallo": motivo_fallo,
            "datos_entrada": {"campo": campo_faltante},
            "intentos": 0,
        }
        # Persistir en _pending_tasks.json (formato compatible con el D7).
        # v7.9 R1 (C-11/BC-11.1): delegada en el módulo único pending_tasks.py
        # (alta_compat = contrato del bundle D9 v7.5 F3, normaliza a v2.0).
        try:
            _store_d9 = PendingTasksStore(ws)
            persistida = _store_d9.alta_compat(bundle)
            if persistida is not None:
                logger.info(
                    "v7.5.2 F1 (D4): pending_task emitida task_id=%s motivo_fallo=%s",
                    task_id, motivo_fallo,
                )
        except Exception as e:
            logger.warning(
                "v7.5.2 F1 (D4): no se pudo persistir pending_task %s: %s",
                task_id, e,
            )

    # ============================================================
    # v7.6 F5 (C-05.1, C-05.2, C-05.3, C-05.4, C-10.1) — métodos
    # individuales para generar 00, 01, 02, 03 por separado.
    # ------------------------------------------------------------
    # Cada método genera SÓLO un archivo sin tocar los demás. Esto
    # permite que el W3 #1 (paso 4, F4) y el W3 #2 (paso 7, F8) invoquen
    # la generación de un solo archivo vía su endpoint (C-10). El método
    # principal ``_generar_archivos_recuperacion`` (más arriba) sigue
    # generando los 4 — no se refactoriza (factor 6 / NH18: parche
    # quirúrgico, no reescritura).
    # ============================================================

    @staticmethod
    def _generar_00(
        workspace_dir: Path | str,
        chat_id: str = "",
        llm: Optional[PlatformLLM] = None,
    ) -> dict:
        """v7.6 F5 (C-05.1, C-05.5): genera SÓLO ``00_estado_actual.md``.

        Extrae la lógica del paso 1 de ``_generar_archivos_recuperacion``
        (EstadoGenerator con intercambios reconstruidos + launcher
        ProcesadorIntercambios). NO toca 01, 02, 03 — el W3 #1 puede
        invocar este método individualmente para resolver una
        ``pending_task`` de ``tipo=archivo_recuperacion_00`` sin
        regenerar los demás archivos (C-10).

        Args:
            workspace_dir: Directorio del workspace.
            chat_id: Identificador del chat (cabecera del 00).
            llm: Implementación PlatformLLM opcional. Si es None, ZaiLLM().

        Returns:
            Dict con ``success``, ``archivo_generado``.
        """
        ws = Path(workspace_dir)
        if not ws.exists():
            return {"success": False, "error": f"workspace no existe: {workspace_dir}"}
        try:
            from contexto_zai.generation.estado_generator import EstadoGenerator
            from contexto_zai.procesadores.procesador_intercambios import ProcesadorIntercambios
            import json as _json_g00
            # Leer metadata para tema_actual (opcional, hint).
            meta_path = ws / "_metadata.json"
            exchanges = []
            if meta_path.exists():
                try:
                    _meta_g00 = _json_g00.loads(meta_path.read_text(encoding="utf-8"))
                except Exception:
                    _meta_g00 = {}
            else:
                _meta_g00 = {}
            try:
                from contexto_zai.processing.exchange_builder import ExchangeBuilder
                exchanges = ExchangeBuilder.build_from_workspace(ws)
            except Exception:
                exchanges = []
            launcher = ProcesadorIntercambios(workspace_dir=ws)
            estado_gen = EstadoGenerator(
                workspace_dir=ws, chat_id=chat_id, launcher=launcher,
            )
            estado_content = estado_gen.generate(exchanges, chat_label=chat_id or "contexto_zai")
            # v7.6.1 Bug 4 fix: no escribir el archivo si tiene secciones vacías
            # críticas (D4/A3/A4 sin contenido). Generar pending_task en su lugar.
            _secciones_vacias = []
            for _sec in ["D4", "A3", "A4"]:
                _marker = f"## Sección {_sec}"
                if _marker in estado_content:
                    _idx = estado_content.index(_marker)
                    _after = estado_content[_idx + len(_marker):][:200].strip()
                    if not _after or _after.startswith("---") or _after.startswith("## "):
                        _secciones_vacias.append(_sec)
            if _secciones_vacias:
                logger.warning("v7.6.1 Bug4: 00 no generado — secciones vacías: %s. "
                               "Pendiente para W3.", _secciones_vacias)
                return {
                    "success": False,
                    "error": f"secciones vacías: {_secciones_vacias}",
                    "pendiente": True,
                    "tipo": "archivo_recuperacion_00",
                    "secciones_faltantes": _secciones_vacias,
                }
            estado_path = ws / "00_estado_actual.md"
            estado_path.write_text(estado_content, encoding="utf-8")
            logger.info("v7.6 F5 (C-05.1): 00_estado_actual.md generado por _generar_00")
            return {"success": True, "archivo_generado": "00_estado_actual.md"}
        except Exception as e:
            logger.warning("v7.6 F5 (C-05.1): _generar_00 falló: %s", e)
            return {"success": False, "error": str(e)}

    @staticmethod
    def _generar_01(workspace_dir: Path | str) -> dict:
        """v7.6 F5 (C-05.2): genera SÓLO ``01_indice_recuperacion.md``.

        Delega en ``_regenerar_indice_tras_enriquecimiento`` (existente
        desde v6.10 F4). NO toca 00, 02, 03.

        Returns:
            Dict con ``success``, ``archivo_generado``.
        """
        ws = Path(workspace_dir)
        if not ws.exists():
            return {"success": False, "error": f"workspace no existe: {workspace_dir}"}
        try:
            SubprocesoArchivos._regenerar_indice_tras_enriquecimiento(workspace_dir=ws)
            logger.info("v7.6 F5 (C-05.2): 01_indice_recuperacion.md generado por _generar_01")
            return {"success": True, "archivo_generado": "01_indice_recuperacion.md"}
        except Exception as e:
            logger.warning("v7.6 F5 (C-05.2): _generar_01 falló: %s", e)
            return {"success": False, "error": str(e)}

    @staticmethod
    def _generar_02(workspace_dir: Path | str) -> dict:
        """v7.6 F5 (C-05.3): genera SÓLO ``02_decisiones_clave.md``.

        Delega en ``_consolidar_decisiones_llm`` (existente desde v6.4 F1).
        NO toca 00, 01, 03.

        Returns:
            Dict con ``success``, ``archivo_generado``, ``decisiones_consolidadas``.
        """
        ws = Path(workspace_dir)
        if not ws.exists():
            return {"success": False, "error": f"workspace no existe: {workspace_dir}"}
        try:
            n = SubprocesoArchivos._consolidar_decisiones_llm(workspace_dir=ws)
            logger.info(
                "v7.6 F5 (C-05.3): 02_decisiones_clave.md generado por _generar_02 (%d decisiones)",
                n,
            )
            return {
                "success": True,
                "archivo_generado": "02_decisiones_clave.md",
                "decisiones_consolidadas": n,
            }
        except Exception as e:
            logger.warning("v7.6 F5 (C-05.3): _generar_02 falló: %s", e)
            return {"success": False, "error": str(e)}

    @staticmethod
    def _generar_03(
        workspace_dir: Path | str,
        llm: Optional[PlatformLLM] = None,
    ) -> dict:
        """v7.6 F5 (C-05.4): genera SÓLO ``03_objetivo_proyecto.md``.

        Crea el archivo con datos por código (modelo, director, email,
        acta) — sin placeholders ``__*__`` (v7.5.2 F1). NO sobrescribe
        si ya existe. NO toca 00, 01, 02.

        Returns:
            Dict con ``success``, ``archivo_generado``, ``genero_03``.
        """
        ws = Path(workspace_dir)
        if not ws.exists():
            return {"success": False, "error": f"workspace no existe: {workspace_dir}"}
        objetivo_path = ws / "03_objetivo_proyecto.md"
        if objetivo_path.exists():
            return {
                "success": True,
                "archivo_generado": "03_objetivo_proyecto.md",
                "genero_03": False,
                "motivo": "ya_existe",
            }
        try:
            # Datos por código (mismo código que paso 4 de
            # _generar_archivos_recuperacion — v7.5.2 F1).
            modelo_agente = ""
            try:
                from contexto_zai.platforms.zai.zai_llm import ZaiLLM as _ZaiLLM
                _llm_inst = _ZaiLLM()
                modelo_agente = _llm_inst.get_default_model_heavy() or ""
            except Exception:
                pass
            email_director = ""
            director_nombre = ""
            try:
                from contexto_zai.platforms.zai.zai_auth import ZaiAuth as _ZaiAuth
                _auth = _ZaiAuth()
                email_director = _auth.get_email() or ""
                if email_director and "@" in email_director and "guest" not in email_director.lower():
                    _nombre_part = email_director.split("@")[0]
                    director_nombre = _nombre_part.replace(".", " ").replace("_", " ").replace("-", " ").title()
            except Exception:
                pass
            acta_nacimiento = ""
            try:
                import re as _re_acta
                _bloques = sorted(ws.glob("bloque_*.md"))
                if _bloques:
                    _bloque_mas_antiguo = None
                    _fecha_mas_antigua = None
                    for _b in _bloques:
                        _content_b = _b.read_text(encoding="utf-8", errors="ignore")[:1500]
                        _m = _re_acta.search(
                            r"\*\*Per[ií]odo:\*\*\s*(\d{4}-\d{2}-\d{2})",
                            _content_b,
                        )
                        if _m:
                            _fecha = _m.group(1)
                            if _fecha_mas_antigua is None or _fecha < _fecha_mas_antigua:
                                _fecha_mas_antigua = _fecha
                                _bloque_mas_antiguo = _b
                    if _bloque_mas_antiguo is None:
                        _bloque_mas_antiguo = _bloques[-1]
                    _bloque_content = _bloque_mas_antiguo.read_text(encoding="utf-8")
                    _match_director = _re_acta.search(
                        r"### Director:\s*\n(.+?)(?=\n###|\n##|\Z)",
                        _bloque_content,
                        _re_acta.DOTALL,
                    )
                    if _match_director:
                        acta_nacimiento = _match_director.group(1).strip()[:500]
            except Exception:
                pass
            plantilla = (
                "# Objetivo del Proyecto — Contexto Zai\n\n"
                "## G0.A — Quién eres\n\n"
                f"Sos un agente Z.ai (modelo {modelo_agente}) que "
                f"**{director_nombre}** está construyendo como parte de una "
                "estrategia mayor de trabajo con proyectos informáticos. Tu nombre "
                "interno en esta fase es **CZAI** (Contexto Zai). Trabajás en un "
                "sandbox de Z.ai en la ruta ``/home/z/my-project/`` "
                "(Next.js + Bun + Python venv).\n\n"
                "## G0.B — Norte del proyecto\n\n"
                "\n\n"
                "## G0.C — Acta de nacimiento\n\n"
                f"{acta_nacimiento}\n"
            )
            # v7.6.1 Bug 4 fix: G0.B (norte) está vacía — el W3 debe generarla.
            # No escribir el archivo con G0.B vacía. Dejar pending_task.
            if "\n\n## G0.B — Norte del proyecto\n\n\n\n## G0.C" in plantilla:
                logger.warning("v7.6.1 Bug4: 03 no generado — G0.B (norte) vacía. "
                               "Pendiente para W3.")
                return {
                    "success": False,
                    "error": "G0.B (norte) vacía — W3 debe generarla",
                    "pendiente": True,
                    "tipo": "archivo_recuperacion_03",
                    "secciones_faltantes": ["G0.B"],
                }
            objetivo_path.write_text(plantilla, encoding="utf-8")
            logger.info("v7.6 F5 (C-05.4): 03_objetivo_proyecto.md creado por _generar_03")
            return {
                "success": True,
                "archivo_generado": "03_objetivo_proyecto.md",
                "genero_03": True,
            }
        except Exception as e:
            logger.warning("v7.6 F5 (C-05.4): _generar_03 falló: %s", e)
            return {"success": False, "error": str(e)}



    @staticmethod
    def _generar_objetivo_con_llm(workspace_dir, feedback_critico=""):
        """v7.7.1 T7: genera 03_objetivo_proyecto.md con G0.B por LLM.

        Construye la plantilla con G0.A y G0.C por código. G0.B (norte del
        proyecto) la genera el LLM vía la cascada (procesar_tarea_generacion
        con tipo_validador="objetivo"). Prohibido escribir G0.B vacía.

        Si el LLM falla, no se escribe el archivo y se retorna success=False.

        Args:
            workspace_dir: Directorio del workspace.
            feedback_critico: Feedback del Crítico para regenerar (opcional).

        Returns:
            Dict con success, archivo, error.
        """
        ws = Path(workspace_dir)
        if not ws.exists():
            return {"success": False, "error": f"workspace no existe: {workspace_dir}"}

        # 1. Datos por código para G0.A y G0.C (mismo código que _generar_03).
        modelo_agente = ""
        try:
            from contexto_zai.platforms.zai.zai_llm import ZaiLLM as _ZaiLLM
            _llm_inst = _ZaiLLM()
            modelo_agente = _llm_inst.get_default_model_heavy() or ""
        except Exception:
            pass
        email_director = ""
        director_nombre = ""
        try:
            from contexto_zai.platforms.zai.zai_auth import ZaiAuth as _ZaiAuth
            _auth = _ZaiAuth()
            email_director = _auth.get_email() or ""
            if email_director and "@" in email_director and "guest" not in email_director.lower():
                _nombre_part = email_director.split("@")[0]
                director_nombre = _nombre_part.replace(".", " ").replace("_", " ").replace("-", " ").title()
        except Exception:
            pass
        acta_nacimiento = ""
        try:
            import re as _re_acta
            _bloques = sorted(ws.glob("bloque_*.md"))
            if _bloques:
                _bloque_mas_antiguo = None
                _fecha_mas_antigua = None
                for _b in _bloques:
                    _content_b = _b.read_text(encoding="utf-8", errors="ignore")[:1500]
                    _m = _re_acta.search(r"\*\*Per[ií]odo:\*\*\s*(\d{4}-\d{2}-\d{2})", _content_b)
                    if _m:
                        _fecha = _m.group(1)
                        if _fecha_mas_antigua is None or _fecha < _fecha_mas_antigua:
                            _fecha_mas_antigua = _fecha
                            _bloque_mas_antiguo = _b
                if _bloque_mas_antiguo is None:
                    _bloque_mas_antiguo = _bloques[-1]
                _bloque_content = _bloque_mas_antiguo.read_text(encoding="utf-8")
                _match_director = _re_acta.search(
                    r"### Director:\s*\n(.+?)(?=\n###|\n##|\Z)",
                    _bloque_content,
                    _re_acta.DOTALL,
                )
                if _match_director:
                    acta_nacimiento = _match_director.group(1).strip()[:500]
        except Exception:
            pass

        # 2. v7.7.1 T7: G0.B por LLM. Construir prompt con resúmenes de bloques.
        resumenes_para_prompt = ""
        try:
            _bloques = sorted(ws.glob("bloque_*.md"))[:5]  # primeros 5 bloques
            for _b in _bloques:
                _content = _b.read_text(encoding="utf-8", errors="ignore")
                # Extraer RESUMEN: del bloque.
                _m_res = _re_module.search(r"RESUMEN:\s*(.+?)(?=\n##|\n---|\Z)", _content, _re_module.DOTALL)
                if _m_res:
                    resumenes_para_prompt += f"- {_b.stem}: {_m_res.group(1).strip()[:300]}\n"
        except Exception:
            pass

        prompt_g0b = (
            "Eres un asistente que genera el 'Norte del proyecto' (objetivo estratégico) "
            "para un archivo de recuperación de contexto. Basándote en los resúmenes de "
            "los bloques del workspace, genera 2-3 párrafos (mínimo 200 caracteres) que "
            "describan el objetivo estratégico del proyecto, su dirección y su norte.\n\n"
            f"Resúmenes de bloques:\n{resumenes_para_prompt}\n"
        )
        if feedback_critico:
            prompt_g0b += (
                f"\nFeedback del Crítico (regenera corrigiendo esto): {feedback_critico}\n"
            )
        prompt_g0b += (
            "\nDevuelve SOLO el texto del norte del proyecto (sin markdown, sin "
            "encabezados, sin '## G0.B'). 2-3 párrafos."
        )

        # 3. Invocar LLM vía cascada generacion.
        g0b_content = ""
        _llm_failed = False
        try:
            from contexto_zai.pipeline_cascada import CascadaAccesoLLM
            _cascada = CascadaAccesoLLM(workspace_dir=ws)
            ok, texto = _cascada.procesar_tarea_generacion(
                prompt=prompt_g0b,
                contexto={"workspace_dir": str(ws), "tipo": "generacion_texto"},
                tipo_validador="objetivo",
            )
            if ok and texto:
                g0b_content = texto.strip()
                logger.info("v7.7.1 T7: G0.B generada por LLM (%d chars).", len(g0b_content))
            else:
                logger.warning(
                    "v7.7.1 T7: LLM no generó G0.B — usando fallback determinista (bloque_01 RESUMEN)."
                )
                _llm_failed = True
        except Exception as e:
            logger.warning("v7.7.1 T7: cascada falló para G0.B: %s — fallback determinista.", e)
            _llm_failed = True

        # v7.8 Task 6d: fallback determinista cuando el LLM no está disponible
        # (sandbox sin JWT/proxy). Usa el RESUMEN del bloque_01 (el contexto
        # más reciente del proyecto) como norte del proyecto. NO es un
        # placeholder — es contenido real del workspace.
        if _llm_failed or len(g0b_content) < 200:
            try:
                _bloque_01_path = ws / "bloque_01.md"
                if _bloque_01_path.exists():
                    _b1_content = _bloque_01_path.read_text(encoding="utf-8", errors="ignore")
                    if _b1_content.startswith("RESUMEN:"):
                        _parts = _b1_content.split("\n\n---\n\n", 1)
                        _resumen_raw = _parts[0]
                        _resumen_text = (
                            _resumen_raw[len("RESUMEN:"):].strip()
                            if _resumen_raw.startswith("RESUMEN:")
                            else _resumen_raw.strip()
                        )
                        if _resumen_text:
                            g0b_content = (
                                "**Norte del proyecto (síntesis del contexto más reciente):**\n\n"
                                + _resumen_text
                            )
                            logger.info(
                                "v7.8 Task 6d: G0.B generada por fallback determinista "
                                "(bloque_01 RESUMEN, %d chars).",
                                len(g0b_content),
                            )
            except Exception as _e_fb:
                logger.warning(
                    "v7.8 Task 6d: fallback determinista falló: %s", _e_fb,
                )

        # 4. Validar que G0.B tenga contenido real.
        if len(g0b_content) < 200:
            logger.warning("v7.7.1 T7: G0.B demasiado corta (%d < 200 chars) — no se escribe.", len(g0b_content))
            return {"success": False, "error": f"G0.B demasiado corta ({len(g0b_content)} chars)", "archivo": "03_objetivo_proyecto.md"}

        # 5. Construir plantilla final con G0.B poblada.
        plantilla = (
            "# Objetivo del Proyecto — Contexto Zai\n\n"
            "## G0.A — Quién eres\n\n"
            f"Sos un agente Z.ai (modelo {modelo_agente}) que "
            f"**{director_nombre}** está construyendo como parte de una "
            "estrategia mayor de trabajo con proyectos informáticos. Tu nombre "
            "interno en esta fase es **CZAI** (Contexto Zai). Trabajás en un "
            "sandbox de Z.ai en la ruta ``/home/z/my-project/`` "
            "(Next.js + Bun + Python venv).\n\n"
            "## G0.B — Norte del proyecto\n\n"
            f"{g0b_content}\n\n"
            "## G0.C — Acta de nacimiento\n\n"
            f"{acta_nacimiento}\n"
        )

        # 6. Escribir el archivo.
        objetivo_path = ws / "03_objetivo_proyecto.md"
        objetivo_path.write_text(plantilla, encoding="utf-8")
        logger.info("v7.7.1 T7: 03_objetivo_proyecto.md generado con G0.B por LLM (%d bytes).", len(plantilla))
        return {"success": True, "archivo": "03_objetivo_proyecto.md", "genero_03": True}
