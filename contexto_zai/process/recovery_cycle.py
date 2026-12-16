# contexto_zai/process/recovery_cycle.py -- Ciclo de recuperacion completo: orquesta pasos 5-9 (extraccion -> clasificacion -> generacion).
"""Ciclo de recuperación completo (v6.0).

Coordina los pasos 5-9 del flujo de la spec:
5. Extracción de mensajes desde chat.z.ai.
6. Clasificación por capas y empaquetado en bloques temáticos.
   - Capa 1: léxica (MessageClassifier).
   - Capa 2: intención (IntentionClassifier, integrada en MessageClassifier).
   - v6.0: Capa 3 eliminada. Los temas grandes se reparten en varios
     bloques (multi-bloque) en vez de subdividirse en subtemas.
7. Generación de los 3 archivos (estado, índice, decisiones).
8. Subagente de estado actual (extrae contexto del tema activo).
9. Barrido por temas cuando sigue faltando contexto.

Es un script de dependencia: orquesta varios atómicos.
"""

from __future__ import annotations

# Auto-configuracion de sys.path para ejecucion directa (Windows/Linux)
# Soporta Estructura A (<workspace>/contexto_zai/) y Estructura B (workspace=contexto_zai/)
import os as _os, sys as _sys
_here = _os.path.dirname(_os.path.abspath(__file__))
_candidate = _here
_package_root = None
for _ in range(10):
    if not _os.path.isfile(_os.path.join(_candidate, '__init__.py')):
        break  # salimos del paquete
    _parent = _os.path.dirname(_candidate)
    if not _os.path.isfile(_os.path.join(_parent, '__init__.py')):
        _package_root = _candidate
        break
    _candidate = _parent
if _package_root:
    _workspace = _os.path.dirname(_package_root)
    if _workspace not in _sys.path:
        _sys.path.insert(0, _workspace)
else:
    _parent = _os.path.dirname(_here)
    if _parent not in _sys.path:
        _sys.path.insert(0, _parent)

import json
import logging
import time  # v7.2 F8 (item 3): para marcas P{n} inicio/fin con duración.
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from contexto_zai.config import DOWNLOAD_OUTPUT_DIR, WORKSPACE_OUTPUT_DIR
from contexto_zai.generation.recovery_generator import RecoveryGenerator
from contexto_zai.metadata.manager import MetadataManager
from contexto_zai.models import RecoveryFile
from contexto_zai.processing.attachment_detector import AttachmentDetector
from contexto_zai.processing.block_packer import BlockPacker
from contexto_zai.processing.classifier import MessageClassifier
from contexto_zai.processing.content_delegator import DocumentDelegator
from contexto_zai.processing.exchange_builder import ExchangeBuilder
from contexto_zai.processing.message_extractor import MessageExtractor
from contexto_zai.subagents.decisiones_subagent import DecisionesSubagent
from contexto_zai.subagents.documento_indexer_subagent import (
    DocumentoIndexResult,
    DocumentoIndexerSubagent,
)
from contexto_zai.subagents.launcher import SubagentLauncher

logger = logging.getLogger(__name__)
# v7.2 F8 (item 3): logger dedicado ``pipeline_pasos`` para las marcas
# P{n} inicio/fin/duración. Hereda los handlers del root logger
# (stdout + RotatingFileHandler ``serve.log`` configurado por el daemon).
# ``pipeline.py`` ya emite las marcas P1-P19 desde su orquestación;
# aquí añadimos marcas adicionales para los sub-pasos internos del
# ``RecoveryCycle`` (extracción, clasificación, generación) que viven
# físicamente en este módulo y que el pipeline.py envuelve como P5/P6.
pipeline_pasos = logging.getLogger("pipeline_pasos")

@dataclass
class RecoveryCycleResult:
    """Resultado del ciclo de recuperación.

    Attributes:
        success: Si el ciclo completó sin errores.
        messages_count: Mensajes extraídos.
        exchanges_count: Intercambios construidos.
        blocks_count: Bloques generados.
        files_count: Archivos escritos.
        share_id: Share utilizado.
        error: Mensaje de error si falló.
        attachments_indexados: Lista de attachments indexados por subagente (v3.5).
    """

    success: bool
    messages_count: int = 0
    exchanges_count: int = 0
    blocks_count: int = 0
    files_count: int = 0
    share_id: str = ""
    error: str = ""
    attachments_indexados: list = None
    pending_tasks: list = None  # H9: SubagentTask diferidas para el agente principal

    def __post_init__(self):
        if self.attachments_indexados is None:
            self.attachments_indexados = []
        if self.pending_tasks is None:
            self.pending_tasks = []

class RecoveryCycle:
    """Orquesta el ciclo completo de recuperación (pasos 5-9).

    Args:
        jwt: JWT del Director (para autenticación).
        chat_id: UUID interno del chat.
        workspace_dir: Directorio del workspace (donde viven los archivos).
        download_dir: Directorio de descarga (copia para el Director).
        decision_extractor: Extractor LLM de decisiones (opcional).

    Usage:
        >>> cycle = RecoveryCycle(jwt="...", chat_id="...")
        >>> result = cycle.run()
    """

    def __init__(
        self,
        jwt: str,
        chat_id: str,
        workspace_dir: Path | str = WORKSPACE_OUTPUT_DIR,
        download_dir: Path | str = DOWNLOAD_OUTPUT_DIR,
        decision_extractor=None,
        subagent_launcher: Optional[SubagentLauncher] = None,
        enable_attachments: bool = True,
        share_id: Optional[str] = None,
        origen: str = "cronologico",  # v6.14 F8 (criterio 24)
        estructura: str = "cronologico",  # v6.15 F2 (criterio 28)
    ) -> None:
        self._jwt = jwt
        self._chat_id = chat_id
        self._share_id_externo = share_id  # v4.2: share público existente (link /s/)
        self._workspace_dir = Path(workspace_dir)
        self._download_dir = Path(download_dir)
        self._decision_extractor = decision_extractor
        self._enable_attachments = enable_attachments
        # v6.14 F8: origen del contenido ("cronologico" para chat Z.ai,
        # "externo" para documentos vía ampliar_contexto). Se propaga al
        # RecoveryGenerator.generate_all() para decidir si se genera
        # 00_estado_actual.md (solo cronológico) o no (externo).
        self._origen = origen
        # v6.15 F2 (criterio 28): estructura del contenido ("cronologico" si
        # tiene marcadores cronológicos ## Exchange N o ### 📅 YYYY-MM-DD,
        # "arbitrario" en caso contrario). Se propaga al
        # RecoveryGenerator.generate_all() para decidir si se omiten
        # EstadoGenerator y DecisionesGenerator (estructura != "cronologico").
        # Un archivo externo con estructura cronológica SÍ genera los 4
        # archivos. La detecta P4.2 (_detectar_estructura_contenido) en
        # ampliar_contexto() y la pasa aquí.
        self._estructura = estructura

        # Componentes atómicos (inyectados en constructor)
        # v3.5: ExchangeBuilder recibe delegator y attachments
        self._delegator = DocumentDelegator() if enable_attachments else None
        self._exchange_builder = ExchangeBuilder(delegator=self._delegator)
        self._classifier = MessageClassifier()
        self._packer = BlockPacker()
        # Componentes atómicos (inyectados en constructor)
        # v6.19 F1 (P1 conciliado): pasar chat_id al RecoveryGenerator para
        # que la cabecera de 00_estado_actual.md muestre el chat_id del chat actual.
        self._recovery_gen = RecoveryGenerator(
            decisiones_generator=self._build_decisiones_generator(),
            workspace_dir=self._workspace_dir,  # v6.3 F2: para incluir bloques anteriores
            chat_id=self._chat_id,  # v6.19 F1
        )
        self._metadata_mgr = MetadataManager(output_dir=self._workspace_dir)

        # F4 v4.2: si el launcher es un ProcesadorIntercambios, lo pasamos directamente.
        # Si no, creamos un ProcesadorIntercambios con Orquestador y lo pasamos.
        # Esto unifica el patrón diferido para todos los generadores.
        # v6.0: Subdivider eliminado — los temas grandes se reparten en bloques (multi-bloque).
        from contexto_zai.procesadores.procesador_intercambios import ProcesadorIntercambios
        from contexto_zai.coordinador.orquestador import Orquestador

        if subagent_launcher is not None and isinstance(subagent_launcher, ProcesadorIntercambios):
            procesador_intercambios = subagent_launcher
        elif subagent_launcher is not None:
            # F4: crear Orquestador + ProcesadorIntercambios
            orquestador = Orquestador(workspace_dir=self._workspace_dir)
            procesador_intercambios = ProcesadorIntercambios(
                workspace_dir=self._workspace_dir,
                orquestador=orquestador,
            )
        else:
            procesador_intercambios = None

        self._launcher = procesador_intercambios or subagent_launcher

        # F4 v4.2: pasar ProcesadorIntercambios al RecoveryGenerator para que
        # EstadoGenerator y DecisionesGenerator publiquen tareas vía el Orquestador.
        if procesador_intercambios is not None:
            from contexto_zai.generation.estado_generator import EstadoGenerator
            from contexto_zai.generation.decisiones_generator import DecisionesGenerator
            # v6.0 Fix 9: pasar workspace_dir al EstadoGenerator (F4 v6.0 — Fases 1-3).
            # v6.19 F1: pasar también chat_id para la cabecera de 00_estado_actual.md.
            estado_gen = EstadoGenerator(
                launcher=procesador_intercambios,
                workspace_dir=self._workspace_dir,
                chat_id=self._chat_id,
            )
            decisiones_gen = DecisionesGenerator(launcher=procesador_intercambios)
            self._recovery_gen = RecoveryGenerator(
                estado_generator=estado_gen,
                decisiones_generator=decisiones_gen,
                workspace_dir=self._workspace_dir,  # v6.3 F2: para incluir bloques anteriores
                chat_id=self._chat_id,  # v6.19 F1
            )

    def _build_decisiones_generator(self):
        """v6.4 F1: Construye el generador de decisiones SIN regex.

        El DecisionExtractor regex se elimina (v6.4). Las decisiones reales
        las extrae el LLM (Worker Bun o subagentes fallback) y se consolidan
        en 02_decisiones_clave.md vía pipeline._consolidar_decisiones_llm().
        Aquí devolvemos un DecisionesGenerator en modo offline (placeholder)
        que se actualiza después con las decisiones del LLM.
        """
        from contexto_zai.generation.decisiones_generator import DecisionesGenerator
        # v6.4 F1: sin extractor regex, sin launcher — modo offline placeholder.
        # Las decisiones reales llegan vía SubprocesoArchivos._consolidar_decisiones_llm() en pipeline.py.
        return DecisionesGenerator()

    # -- API pública ------------------------------------------------

    def run_from_messages(
        self,
        messages: list,
        chat_label: str = "",
    ) -> RecoveryCycleResult:
        """v6.18 F1 (criterio 1): Ejecuta el ciclo desde mensajes pre-extraídos.

        Acepta una lista de ``Message`` ya construida (p.ej. parseada desde
        un archivo externo con ``## Exchange N -- [timestamp]``) y ejecuta
        los pasos 6-9 del ciclo: construcción de intercambios (ExchangeBuilder),
        clasificación por capas (MessageClassifier), empaquetado con
        ``BlockPacker`` (que ordena por timestamp descendente cuando
        ``origen != "externo"``), generación de los archivos de recuperación
        y escritura en workspace/download.

        Se usa desde ``ampliar_contexto()`` cuando la estructura del archivo
        externo es ``cronologico`` — reusar ``RecoveryCycle`` sin duplicar
        la lógica de clasificación/empaquetado/generación. ``RecoveryCycle``
        ya hace P5 (construir intercambios) + P6 (clasificar) + P7
        (BlockPacker) + generación de los 4 archivos (00-03).

        Diferencias con ``run()``:
        - Salta P5 (extracción de chat Z.ai vía MessageExtractor).
        - Salta el indexado de attachments (no hay raw_messages).
        - Recibe ``messages`` ya construidos por el llamador.

        Args:
            messages: Lista de ``Message`` pre-extraídos (con ``seq``,
                ``role``, ``timestamp`` y ``content`` poblados).
            chat_label: Etiqueta opcional del chat.

        Returns:
            RecoveryCycleResult con el resultado del ciclo.
        """
        try:
            if not messages:
                return RecoveryCycleResult(
                    success=False,
                    error="No se pasaron mensajes a run_from_messages.",
                )

            logger.info(
                "v6.18 F1 run_from_messages: %d mensajes — construyendo intercambios...",
                len(messages),
            )

            # PASO 6: Clasificación por capas y empaquetado.
            _t_p6_rfm = time.time()  # v7.2 F8 (item 3): marca P6 inicio/fin (run_from_messages)
            pipeline_pasos.info("P6 inicio: clasificacion + empaquetado (run_from_messages)")
            exchanges = self._exchange_builder.build(messages)
            self._classifier.classify_exchanges(exchanges)

            # Agrupar por tema
            by_topic: dict = {}
            for ex in exchanges:
                by_topic.setdefault(ex.topic, []).append(ex)

            # v6.0: Capa 3 eliminada — los temas grandes se reparten en
            # multi-bloque vía BlockPacker.
            expanded = by_topic

            # Empaquetar en bloques por tamaño.
            # v6.18 F1+F2 (criterios 1, 2): para estructura="cronologico"
            # el packer usa default origen="cronologico" → ordena por
            # start_timestamp descendente (bloque_01 = más reciente).
            # Los intercambios parseados del archivo externo llevan
            # start_timestamp poblado por ExchangeBuilder a partir del
            # timestamp parseado del ``## Exchange N -- [timestamp]``.
            blocks = self._packer.pack(expanded)

            # Actualizar metadata con mapeo tema->archivo.
            metadata = self._metadata_mgr.read()
            metadata.chat_id = self._chat_id
            metadata.share_id = ""
            metadata.total_exchanges = len(exchanges)
            for block in blocks:
                for tema in block.temas:
                    metadata.registrar_tema(tema, block.filename)
            try:
                metadata.ultimo_timestamp = max(m.timestamp for m in messages)
            except (ValueError, TypeError):
                metadata.ultimo_timestamp = 0.0
            from datetime import datetime, timezone
            metadata.ultima_activacion = datetime.now(timezone.utc).isoformat()
            self._metadata_mgr.write(metadata)

            # PASO 6b (v3.3): Detectar y versionar scripts.
            self._detect_and_version_scripts(exchanges)

            # v7.2 F8 (item 3): P6 fin — clasificación + empaquetado completados.
            pipeline_pasos.info("P6 fin (%.3fs): OK bloques=%d (run_from_messages)", time.time() - _t_p6_rfm, len(blocks))

            # PASO 7: Generación de los 3 archivos + bloques.
            _t_p7_rfm = time.time()  # v7.2 F8 (item 3): marca P7 inicio/fin (run_from_messages)
            pipeline_pasos.info("P7 inicio: generacion archivos recuperacion (run_from_messages estructura=%s)", self._estructura)
            logger.info(
                "v6.18 F1 run_from_messages: generando archivos de recuperación..."
            )
            recovery_files = self._recovery_gen.generate_all(
                exchanges=exchanges,
                blocks=blocks,
                chat_label=chat_label or (self._chat_id[:8] if self._chat_id else "externo"),
                metadata=metadata,
                attachments_indexados=[],
                origen=self._origen,
                estructura=self._estructura,
            )

            # v7.2 F8 (item 3): P7 fin — generación de archivos completada.
            pipeline_pasos.info("P7 fin (%.3fs): OK archivos=%d (run_from_messages)", time.time() - _t_p7_rfm, len(recovery_files))

            # Escribir archivos en workspace y download.
            self._write_files(recovery_files, self._workspace_dir)
            self._write_files(recovery_files, self._download_dir)

            # v6.0 Fix 9: copiar 03_objetivo_proyecto.md a download si existe.
            objetivo_ws = self._workspace_dir / "03_objetivo_proyecto.md"
            objetivo_dl = self._download_dir / "03_objetivo_proyecto.md"
            if objetivo_ws.exists() and not objetivo_dl.exists():
                try:
                    objetivo_dl.write_text(
                        objetivo_ws.read_text(encoding="utf-8"),
                        encoding="utf-8",
                    )
                except Exception as e:
                    logger.warning(
                        "v6.18 F1: no se pudo copiar 03_objetivo_proyecto.md a download: %s", e
                    )

            # v6.0: generar _pending_blocks.json (1 entrada por bloque).
            try:
                pending_blocks_data = {"blocks": []}
                for block in blocks:
                    block_path = self._workspace_dir / block.filename
                    pending_blocks_data["blocks"].append({
                        "block_id": block.filename.replace(".md", ""),
                        "filename": block.filename,
                        "path": str(block_path),
                    })
                pending_blocks_path = self._workspace_dir / "_pending_blocks.json"
                pending_blocks_path.write_text(
                    json.dumps(pending_blocks_data, indent=2),
                    encoding="utf-8",
                )
                logger.info(
                    "v6.18 F1: _pending_blocks.json generado con %d bloques",
                    len(blocks),
                )
            except Exception as e:
                logger.warning(
                    "v6.18 F1: no se pudo generar _pending_blocks.json: %s", e
                )

            # F4 v4.2: recolectar pending_tasks del Orquestador (si hay).
            pending_tasks: list = []
            try:
                from contexto_zai.coordinador.orquestador import Orquestador
                from contexto_zai.procesadores.procesador_intercambios import ProcesadorIntercambios
                if isinstance(self._launcher, ProcesadorIntercambios):
                    orquestador = self._launcher._orquestador
                    if orquestador is not None:
                        pending_tasks = orquestador.leer_tareas_pendientes()
            except Exception as e:
                logger.warning(
                    "v6.18 F1: no se pudieron recolectar pending_tasks: %s", e
                )

            logger.info(
                "v6.18 F1 run_from_messages: ciclo completado — %d archivos, "
                "%d bloques, %d intercambios",
                len(recovery_files), len(blocks), len(exchanges),
            )

            return RecoveryCycleResult(
                success=True,
                messages_count=len(messages),
                exchanges_count=len(exchanges),
                blocks_count=len(blocks),
                files_count=len(recovery_files),
                share_id="",
                attachments_indexados=[],
                pending_tasks=pending_tasks,
            )
        except Exception as e:
            logger.exception("v6.18 F1: error en run_from_messages")
            return RecoveryCycleResult(success=False, error=str(e))

    def run(
        self,
        chat_label: str = "",
    ) -> RecoveryCycleResult:
        """Ejecuta el ciclo completo de recuperación.

        Args:
            chat_label: Etiqueta descriptiva del chat.

        Returns:
            RecoveryCycleResult con el resultado.
        """
        try:
            # PASO 4b (v3.6): Verificar/obtener JWT automáticamente
            # v7.5 F6 (D10): marca P4 inicio/fin con timestamp + duración + I/O data.
            _t_p4_rc = time.time()
            pipeline_pasos.info(
                "P4 inicio: verificar/obtener JWT (chat_id=%s)",
                (self._chat_id or "")[:12],
            )
            jwt = self._ensure_jwt()
            pipeline_pasos.info(
                "P4 fin (%.3fs): OK jwt_present=%s datos_entrada=chat_id=%s "
                "datos_salida=jwt_len=%d",
                time.time() - _t_p4_rc,
                bool(jwt),
                (self._chat_id or "")[:12],
                len(jwt) if jwt else 0,
            )
            if not jwt:
                return RecoveryCycleResult(
                    success=False,
                    error="No se pudo obtener el JWT del Director. Ejecuta el script .bat.",
                )

            # PASO 5: Extracción de mensajes
            _t_p5_rc = time.time()  # v7.2 F8 (item 3): marca P5 inicio/fin
            pipeline_pasos.info("P5 inicio: extraccion mensajes (chat_id=%s)", (self._chat_id or "")[:12])
            logger.info("Paso 5: Extrayendo mensajes...")
            # v6.11 F4: usar MessageExtractor (capa general) en vez de
            # AuthClient/ChatClient directamente. Respeta separación de capas.
            # v4.2: si llega un share_id externo (link /s/ de otra sesión),
            # inyectarlo en el extractor para saltar create_share().
            extractor = MessageExtractor(jwt=jwt, chat_id=self._chat_id)
            if self._share_id_externo:
                extractor._share_id = self._share_id_externo
                logger.info(
                    "Usando share_id externo (link /s/): %s — se salta create_share()",
                    self._share_id_externo,
                )

            # v4.2: si el chat_id venía vacío (caso link /s/ externo),
            # descubrirlo del árbol para que los pasos siguientes
            # (metadata, logging) lo tengan.
            if not self._chat_id:
                try:
                    tree_data = extractor.get_message_tree()
                    discovered_chat_id = tree_data.get("chat", {}).get("id", "")
                    if discovered_chat_id:
                        self._chat_id = discovered_chat_id
                        logger.info(
                            "chat_id descubierto del share externo: %s",
                            self._chat_id,
                        )
                except Exception as e:
                    logger.warning(
                        "No se pudo descubrir el chat_id del árbol: %s", e
                    )

            messages = extractor.get_all_messages()
            # v6.11 F4: ya no se accede al batch crudo desde aquí (capa general).
            # La detección de attachments se desactiva si no hay raw_messages
            # (ver _index_attachments: retorna [] si raw_messages es None/vacío).
            raw_messages = None
            share_id = extractor._share_id or ""

            if not messages:
                return RecoveryCycleResult(
                    success=False,
                    error="No se extrajeron mensajes del chat.",
                )

            logger.info(
                "Extraidos: %d mensajes (%d chars)",
                len(messages),
                sum(len(m.content) for m in messages),
            )

            # v7.2 F8 (item 3): P5 fin — extracción completada.
            pipeline_pasos.info("P5 fin (%.3fs): OK mensajes=%d", time.time() - _t_p5_rc, len(messages))

            # PASO 5b (v3.5): Detectar y procesar attachments
            attachments_indexados: list[DocumentoIndexResult] = []
            if self._enable_attachments:
                attachments_indexados = self._index_attachments(raw_messages)
                if attachments_indexados:
                    # Pasar attachments al ExchangeBuilder para que cree intercambios virtuales
                    attachments_objs = [att for att in attachments_indexados]  
                    # Nota: el indexer ya creó el intercambio virtual internamente
                    logger.info(
                        "Paso 5b: %d attachments indexados",
                        len(attachments_indexados),
                    )

            # PASO 6: Clasificación por capas y empaquetado
            _t_p6_rc = time.time()  # v7.2 F8 (item 3): marca P6 inicio/fin
            pipeline_pasos.info("P6 inicio: clasificacion por capas + empaquetado")
            logger.info("Paso 6: Clasificando por capas (1=lexica, 2=intencion)...")
            exchanges = self._exchange_builder.build(messages)
            self._classifier.classify_exchanges(exchanges)

            # Agrupar por tema
            by_topic: dict = {}
            for ex in exchanges:
                by_topic.setdefault(ex.topic, []).append(ex)

            # v6.0: Capa 3 (DiscriminatorSubagent) eliminada. Los temas grandes
            # se reparten en varios bloques (multi-bloque) en el BlockPacker.
            # No hay subdivision léxica ni discriminador.
            expanded = by_topic

            # Empaquetar en bloques por tamano
            blocks = self._packer.pack(expanded)

            # Actualizar metadata con mapeo tema->archivo
            metadata = self._metadata_mgr.read()
            metadata.chat_id = self._chat_id
            metadata.share_id = share_id
            metadata.total_exchanges = len(exchanges)
            for block in blocks:
                for tema in block.temas:
                    metadata.registrar_tema(tema, block.filename)
            metadata.ultimo_timestamp = max(
                m.timestamp for m in messages
            )
            from datetime import datetime, timezone
            metadata.ultima_activacion = datetime.now(timezone.utc).isoformat()
            self._metadata_mgr.write(metadata)

            # v7.2 F8 (item 3): P6 fin — clasificación + empaquetado completados.
            pipeline_pasos.info("P6 fin (%.3fs): OK bloques=%d temas=%d", time.time() - _t_p6_rc, len(blocks), len(by_topic))

            # PASO 6b (v3.3): Detectar y versionar scripts
            logger.info("Paso 6b: Detectando scripts y construyendo grafos de cambios...")
            self._detect_and_version_scripts(exchanges)

            # PASO 7: Generación de los 3 archivos + bloques
            _t_p7_rc = time.time()  # v7.2 F8 (item 3): marca P7 inicio/fin
            pipeline_pasos.info("P7 inicio: generacion archivos recuperacion (estructura=%s)", self._estructura)
            logger.info("Paso 7: Generando archivos de recuperacion...")
            # v6.15 F2 (criterio 28): pasar estructura al RecoveryGenerator.
            # RecoveryCycle se invoca tanto desde pipeline.run() (chat Z.ai,
            # estructura="cronologico") como desde ampliar_contexto()
            # (archivo externo; estructura depende de P4.2 — puede ser
            # "cronologico" si el archivo tiene marcadores cronológicos, o
            # "arbitrario" si no). Cuando estructura != "cronologico", se
            # omiten EstadoGenerator y DecisionesGenerator (los otros 2
            # archivos siempre se generan).
            # v6.14 F8: origen se mantiene por compatibilidad retroactiva.
            recovery_files = self._recovery_gen.generate_all(
                exchanges=exchanges,
                blocks=blocks,
                chat_label=chat_label or self._chat_id[:8],
                metadata=metadata,
                attachments_indexados=attachments_indexados,
                origen=self._origen,
                estructura=self._estructura,
            )

            # v7.2 F8 (item 3): P7 fin — generación de archivos completada.
            pipeline_pasos.info("P7 fin (%.3fs): OK archivos=%d", time.time() - _t_p7_rc, len(recovery_files))

            # PASO 8: (Subagente de estado actual) ya integrado en la generación
            # El estado_actual.md se genera con el contexto del tema del último exchange.
            # El subagente de estado se lanzaría en runtime para extraer contexto más rico,
            # pero la generación base del archivo se hace aquí.
            # v7.5 F6 (D10): marca P8 inicio/fin con timestamp + duración + I/O data.
            _t_p8_rc = time.time()
            pipeline_pasos.info(
                "P8 inicio: subagente estado actual (integrado en P7) "
                "datos_entrada=exchanges=%d",
                len(exchanges),
            )
            # No-op: el subagente de estado se ejecuta bajo demanda del agente
            # en runtime. La generación base ya ocurrió en P7.
            pipeline_pasos.info(
                "P8 fin (%.3fs): OK estado_base_ya_generado datos_salida=no_op=true",
                time.time() - _t_p8_rc,
            )

            # PASO 9: (Barrido por temas) se lanza bajo demanda del agente,
            # no en este ciclo automático.
            # v7.5 F6 (D10): marca P9 inicio/fin con timestamp + duración.
            _t_p9_rc = time.time()
            pipeline_pasos.info("P9 inicio: barrido por temas (bajo demanda del agente)")
            # No-op en este ciclo automático.
            pipeline_pasos.info(
                "P9 fin (%.3fs): OK barrido_bajo_demanda datos_salida=no_op=true",
                time.time() - _t_p9_rc,
            )

            # Escribir archivos en workspace y en download
            self._write_files(recovery_files, self._workspace_dir)
            self._write_files(recovery_files, self._download_dir)

            # v6.0 Fix 9: si EstadoGenerator creó 03_objetivo_proyecto.md en workspace
            # (F5 v4.3: creación automática), copiarlo también al download para que
            # el Director tenga acceso al espejo completo del workspace.
            # v7.5 F6 (D10): marca P10 inicio/fin con timestamp + duración + I/O data.
            _t_p10_rc = time.time()
            pipeline_pasos.info(
                "P10 inicio: copiar 03_objetivo_proyecto.md a download "
                "datos_entrada=recovery_files=%d",
                len(recovery_files),
            )
            objetivo_ws = self._workspace_dir / "03_objetivo_proyecto.md"
            objetivo_dl = self._download_dir / "03_objetivo_proyecto.md"
            _p10_copiado = False
            if objetivo_ws.exists() and not objetivo_dl.exists():
                try:
                    objetivo_dl.write_text(
                        objetivo_ws.read_text(encoding="utf-8"),
                        encoding="utf-8",
                    )
                    _p10_copiado = True
                except Exception as e:
                    logger.warning("v6.0 Fix 9: no se pudo copiar 03_objetivo_proyecto.md a download: %s", e)
            pipeline_pasos.info(
                "P10 fin (%.3fs): OK copiado=%s datos_salida=objetivo_dl_existe=%s",
                time.time() - _t_p10_rc,
                _p10_copiado,
                objetivo_dl.exists(),
            )

            # v6.0: generar _pending_blocks.json (1 entrada por bloque para la cascada)
            # v7.5 F6 (D10): marca P11 inicio/fin con timestamp + duración + I/O data.
            _t_p11_rc = time.time()
            pipeline_pasos.info(
                "P11 inicio: generar _pending_blocks.json datos_entrada=blocks=%d",
                len(blocks),
            )
            try:
                pending_blocks_data = {"blocks": []}
                for block in blocks:
                    block_path = self._workspace_dir / block.filename
                    pending_blocks_data["blocks"].append({
                        "block_id": block.filename.replace(".md", ""),
                        "filename": block.filename,
                        "path": str(block_path),
                    })
                pending_blocks_path = self._workspace_dir / "_pending_blocks.json"
                pending_blocks_path.write_text(
                    json.dumps(pending_blocks_data, indent=2),
                    encoding="utf-8",
                )
                logger.info("v6.0: _pending_blocks.json generado con %d bloques", len(blocks))
            except Exception as e:
                logger.warning("v6.0: no se pudo generar _pending_blocks.json: %s", e)
            pipeline_pasos.info(
                "P11 fin (%.3fs): OK pending_blocks=%d datos_salida=pending_blocks_path=%s",
                time.time() - _t_p11_rc,
                len(blocks),
                str(self._workspace_dir / "_pending_blocks.json"),
            )

            # F2/F4 v4.2: recolectar pending_tasks del Orquestador (si hay).
            # Los generadores publicaron tareas vía el ProcesadorIntercambios → Orquestador.
            # v7.5 F6 (D10): marca P12 inicio/fin con timestamp + duración + I/O data.
            _t_p12_rc = time.time()
            pipeline_pasos.info(
                "P12 inicio: recolectar pending_tasks del Orquestador "
                "datos_entrada=launcher=%s",
                type(self._launcher).__name__,
            )
            pending_tasks: list = []
            try:
                from contexto_zai.coordinador.orquestador import Orquestador
                from contexto_zai.procesadores.procesador_intercambios import ProcesadorIntercambios
                # Si el launcher era un ProcesadorIntercambios, leer tareas del Orquestador
                if isinstance(self._launcher, ProcesadorIntercambios):
                    # El ProcesadorIntercambios tiene referencia al Orquestador
                    orquestador = self._launcher._orquestador
                    if orquestador is not None:
                        pending_tasks = orquestador.leer_tareas_pendientes()
            except Exception as e:
                logger.warning("F4: no se pudieron recolectar pending_tasks: %s", e)
            pipeline_pasos.info(
                "P12 fin (%.3fs): OK pending_tasks=%d datos_salida=pending_tasks=%d",
                time.time() - _t_p12_rc,
                len(pending_tasks),
                len(pending_tasks),
            )

            logger.info(
                "Ciclo completado: %d archivos, %d bloques, %d intercambios",
                len(recovery_files),
                len(blocks),
                len(exchanges),
            )

            # v7.5 F6 (D10): marca P13 inicio/fin con timestamp + duración + I/O data.
            _t_p13_rc = time.time()
            pipeline_pasos.info(
                "P13 inicio: ciclo completado datos_entrada=files=%d blocks=%d exchanges=%d",
                len(recovery_files), len(blocks), len(exchanges),
            )
            pipeline_pasos.info(
                "P13 fin (%.3fs): OK success=true datos_salida=RecoveryCycleResult",
                time.time() - _t_p13_rc,
            )

            return RecoveryCycleResult(
                success=True,
                messages_count=len(messages),
                exchanges_count=len(exchanges),
                blocks_count=len(blocks),
                files_count=len(recovery_files),
                share_id=share_id,
                attachments_indexados=attachments_indexados,
                pending_tasks=pending_tasks,
            )

        except Exception as e:
            logger.exception("Error en ciclo de recuperacion")
            return RecoveryCycleResult(success=False, error=str(e))

    # -- Métodos privados -------------------------------------------

    def _ensure_jwt(self) -> Optional[str]:
        """Obtiene el JWT del Director desde CredentialManager (única fuente de verdad) (v3.6).

        Flujo:
        1. Si se pasó jwt en el constructor, usarlo.
        2. Si hay JWT en CredentialManager y es válido, usarlo.
        3. Si no, devolver None (el Director debe ejecutar el .bat).

        Returns:
            JWT string, o None si no se pudo obtener.
        """
        # 1. JWT explícito del constructor
        if self._jwt:
            return self._jwt

        # 2. JWT desde CredentialManager (única fuente de verdad)
        # v6.11 F4: el JWT lo carga pipeline.run() antes de crear el ciclo.
        # Si llegamos aquí sin JWT, es que pipeline no lo cargó.
        # El recovery_cycle ya no importa directamente de client/ (separación de capas).
        logger.warning("No hay JWT disponible. pipeline.run() debe cargar el JWT del CredentialManager.")

        # 3. No hay JWT disponible
        logger.warning("No hay JWT disponible. El Director debe ejecutar el script .bat.")
        return None

    def _index_attachments(self, raw_messages: dict) -> list[DocumentoIndexResult]:
        """Detecta y procesa attachments del chat (v3.5).

        Args:
            raw_messages: JSON crudo del batch endpoint.

        Returns:
            Lista de DocumentoIndexResult con los attachments indexados.
        """
        if not raw_messages:
            return []

        detector = AttachmentDetector()
        attachments = detector.detect_in_raw_messages(raw_messages)

        if not attachments:
            logger.info("No se detectaron attachments en el chat")
            return []

        logger.info("Detectados %d attachments para indexar", len(attachments))

        # v6.11 F4: AttachmentClient se inyecta desde fuera (separación de capas).
        # El recovery_cycle no importa de client/ directamente.
        att_client = getattr(self, '_attachment_client', None)
        if att_client is None:
            logger.warning("No hay AttachmentClient configurado. Asignaciones de attachments omitidas.")
            return []

        # Subagente indexador
        launcher = self._launcher or SubagentLauncher()
        indexer = DocumentoIndexerSubagent(
            launcher=launcher,
            attachment_client=att_client,
        )

        results: list[DocumentoIndexResult] = []
        for att in attachments:
            try:
                # v3.6: elegir flujo según tamaño
                from contexto_zai.config import PARTITION_THRESHOLD_TOKENS
                estimated_tokens = int(att.estimated_tokens)
                if estimated_tokens > PARTITION_THRESHOLD_TOKENS:
                    # Documento grande → flujo de 3 niveles
                    logger.info(
                        "Attachment grande: %s (%d tokens > %d) → flujo de 3 niveles",
                        att.filename, estimated_tokens, PARTITION_THRESHOLD_TOKENS,
                    )
                    result = indexer.run_3_levels(att)
                else:
                    # Documento mediano → subagente único
                    result = indexer.run(att)
                if result.success:
                    results.append(result)
                    logger.info(
                        "Attachment indexado: %s (%d temas, %d chars resumen)",
                        att.filename, len(result.temas_detectados),
                        len(result.resumen_breve),
                    )
                else:
                    logger.warning(
                        "Error indexando %s: %s", att.filename, result.error
                    )
            except Exception as e:
                logger.error("Excepción indexando %s: %s", att.filename, e)

        att_client.close()
        return results

    def _detect_and_version_scripts(self, exchanges: list) -> None:
        """Detecta scripts en los intercambios y construye grafos de cambios (v3.3).

        Para cada intercambio, usa CodeDetector para identificar scripts.
        Agrupa versiones del mismo script y construye un ChangeGraph
        con diffs forward y reverse.
        """
        try:
            from contexto_zai.processing.code_detector import CodeDetector
            from contexto_zai.processing.version_graph import VersionGraphBuilder
        except ImportError as e:
            logger.warning("CodeDetector o VersionGraph no disponibles: %s", e)
            return

        detector = CodeDetector()
        builder = VersionGraphBuilder()

        # Recopilar todas las versiones de cada script
        script_versions: dict[str, list[tuple[str, float, int, str]]] = {}

        for ex in exchanges:
            if not ex.agent_msgs:
                continue
            for msg in ex.agent_msgs:
                scripts = detector.detect_scripts(msg.content, exchange_id=ex.id)
                for script in scripts:
                    name = script.name
                    if name not in script_versions:
                        script_versions[name] = []
                    version_id = f"v{len(script_versions[name]) + 1}"
                    script_versions[name].append((
                        version_id,
                        msg.timestamp,
                        ex.id,
                        script.content,
                    ))

        # Construir y guardar grafos
        if script_versions:
            for name, versions in script_versions.items():
                graph = builder.build(name, versions)
                builder.save_graph(graph, self._workspace_dir)
                logger.info(
                    "Script '%s' versionado: %d versiones",
                    name, len(versions),
                )
        else:
            logger.info("No se detectaron scripts versionables en el chat")

    def _write_files(
        self,
        files: list[RecoveryFile],
        output_dir: Path,
    ) -> None:
        """Escribe los archivos de recuperación en el directorio."""
        output_dir.mkdir(parents=True, exist_ok=True)
        for f in files:
            file_path = output_dir / f.filename
            file_path.write_text(f.content, encoding="utf-8")
        logger.info("Escritos %d archivos en %s", len(files), output_dir)

    def __repr__(self) -> str:
        return f"RecoveryCycle(chat_id={self._chat_id[:8]}...)"

if __name__ == "__main__":
    # Compatibilidad Windows: reconfigurar stdout/stderr a UTF-8
    import io as _io, sys as _sys
    try:
        if hasattr(_sys.stdout, 'buffer') and 'utf' not in (getattr(_sys.stdout, 'encoding', '') or '').lower():
            _sys.stdout = _io.TextIOWrapper(_sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)
        if hasattr(_sys.stderr, 'buffer') and 'utf' not in (getattr(_sys.stderr, 'encoding', '') or '').lower():
            _sys.stderr = _io.TextIOWrapper(_sys.stderr.buffer, encoding='utf-8', errors='replace', line_buffering=True)
    except (AttributeError, _io.UnsupportedOperation):
        pass
    # -- Validación interna de recovery_cycle.py (atómico standalone) --
    # Tests básicos de construcción e invariante.
    # Los tests de integración con API simulada están en tests/test_recovery_cycle.py
    print("=== Validacion de recovery_cycle.py ===\n")

    import tempfile
    from pathlib import Path

    # Test 1: construcción del ciclo con componentes inyectados
    with tempfile.TemporaryDirectory() as tmpdir:
        cycle = RecoveryCycle(
            jwt="fake-jwt",
            chat_id="fake-chat-id",
            workspace_dir=Path(tmpdir) / "workspace",
            download_dir=Path(tmpdir) / "download",
        )
        assert cycle._jwt == "fake-jwt"
        assert cycle._chat_id == "fake-chat-id"
        assert cycle._exchange_builder is not None
        assert cycle._classifier is not None
        assert cycle._packer is not None
        assert cycle._recovery_gen is not None
        assert cycle._metadata_mgr is not None
        print(f"[OK] Construccion con componentes inyectados")

    # Test 1b (v4.2 Bug A fix): RecoveryCycle acepta share_id opcional
    with tempfile.TemporaryDirectory() as tmpdir:
        cycle_share = RecoveryCycle(
            jwt="fake-jwt",
            chat_id="",  # vacío: se descubre del árbol del share
            workspace_dir=tmpdir,
            share_id="abc-123-share-id",
        )
        assert cycle_share._share_id_externo == "abc-123-share-id"
        print(f"[OK] RecoveryCycle acepta share_id externo (link /s/)")

    # Test 1c (v4.2): sin share_id, _share_id_externo es None (backward compatible)
    with tempfile.TemporaryDirectory() as tmpdir:
        cycle_no_share = RecoveryCycle(
            jwt="fake-jwt",
            chat_id="fake-chat-id",
            workspace_dir=tmpdir,
        )
        assert cycle_no_share._share_id_externo is None
        print(f"[OK] RecoveryCycle sin share_id: backward compatible (_share_id_externo=None)")

    # Test 2: paths multiplataforma (no hardcodear /home/z/...)
    with tempfile.TemporaryDirectory() as tmpdir:
        ws_dir = Path(tmpdir) / "workspace"
        dl_dir = Path(tmpdir) / "download"
        cycle = RecoveryCycle(
            jwt="fake-jwt",
            chat_id="fake-chat-id",
            workspace_dir=ws_dir,
            download_dir=dl_dir,
        )
        # Los paths deben ser objetos Path, no strings
        assert isinstance(cycle._workspace_dir, Path)
        assert isinstance(cycle._download_dir, Path)
        # En Windows, los paths deben usar backslashes automáticamente
        assert cycle._workspace_dir == ws_dir
        assert cycle._download_dir == dl_dir
        print(f"[OK] Paths multiplataforma (Path objects, no strings)")

    # Test 3: ResultType estructura correcta
    result = RecoveryCycleResult(success=True, messages_count=10, exchanges_count=5, blocks_count=3, files_count=8, share_id="abc")
    assert result.success
    assert result.messages_count == 10
    assert result.exchanges_count == 5
    assert result.blocks_count == 3
    assert result.files_count == 8
    assert result.share_id == "abc"
    print(f"[OK] RecoveryCycleResult: estructura correcta")

    # Test 4: repr
    cycle = RecoveryCycle(jwt="x", chat_id="abc-123-def")
    assert "abc-123" in repr(cycle)
    print(f"[OK] repr: {cycle!r}")

    # v6.0: Tests 5-10 eliminados (Capa 3 / DiscriminatorSubagent / temas_subdivididos).

    print("\n[PASS] recovery_cycle.py: tests basicos pasaron")
    print("   Tests de integracion con API simulada: tests/test_recovery_cycle.py")
