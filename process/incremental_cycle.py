# contexto_zai/process/incremental_cycle.py -- Ciclo incremental: orquesta paso 10 (actualizacion con mensajes nuevos desde ultimo_timestamp).
"""Ciclo de actualización incremental (v3.2).

Coordina el paso 10 del flujo:
- Lee la metadata para saber el último timestamp procesado.
- Extrae solo mensajes nuevos desde ese timestamp.
- Los clasifica y añade a los archivos temáticos existentes.
- Actualiza la metadata con el nuevo timestamp.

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

import logging
import time  # v7.5 F6 (D10): para marcas P{n} inicio/fin con duración.
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from contexto_zai.config import DOWNLOAD_OUTPUT_DIR, WORKSPACE_OUTPUT_DIR
from contexto_zai.metadata.manager import MetadataManager
from contexto_zai.models import RecoveryFile
from contexto_zai.processing.block_packer import BlockPacker
from contexto_zai.processing.classifier import MessageClassifier
from contexto_zai.processing.exchange_builder import ExchangeBuilder
from contexto_zai.processing.message_extractor import MessageExtractor

logger = logging.getLogger(__name__)
# v7.5 F6 (D10): logger dedicado ``pipeline_pasos`` para las marcas
# P{n} inicio/fin/duración con I/O data. Hereda los handlers del root
# logger (mismo patrón que ``process/recovery_cycle.py``).
pipeline_pasos = logging.getLogger("pipeline_pasos")

@dataclass
class IncrementalCycleResult:
    """Resultado del ciclo incremental.

    Attributes:
        success: Si la actualización fue exitosa.
        new_messages_count: Mensajes nuevos procesados.
        new_exchanges_count: Intercambios nuevos procesados.
        new_blocks_count: Bloques nuevos generados (0 si solo se actualizaron).
        files_updated: Archivos actualizados.
        previous_timestamp: Timestamp anterior (antes de actualizar).
        new_timestamp: Nuevo timestamp registrado.
        error: Mensaje de error si falló.
    """

    success: bool
    new_messages_count: int = 0
    new_exchanges_count: int = 0
    new_blocks_count: int = 0
    files_updated: int = 0
    previous_timestamp: float = 0.0
    new_timestamp: float = 0.0
    error: str = ""

class IncrementalCycle:
    """Orquesta la actualización incremental de los archivos.

    Args:
        jwt: JWT del Director.
        chat_id: UUID interno del chat.
        workspace_dir: Directorio del workspace.
        download_dir: Directorio de descarga.

    Usage:
        >>> cycle = IncrementalCycle(jwt="...", chat_id="...")
        >>> result = cycle.run()
    """

    def __init__(
        self,
        jwt: str,
        chat_id: str,
        workspace_dir: Path | str = WORKSPACE_OUTPUT_DIR,
        download_dir: Path | str = DOWNLOAD_OUTPUT_DIR,
        share_id: Optional[str] = None,
    ) -> None:
        self._jwt = jwt
        self._chat_id = chat_id
        self._share_id_externo = share_id  # v4.4: share externo (F3 lo hará funcional)
        self._workspace_dir = Path(workspace_dir)
        self._download_dir = Path(download_dir)

        self._exchange_builder = ExchangeBuilder()
        self._classifier = MessageClassifier()
        # v6.0: Subdivider eliminado — los temas grandes se reparten en bloques (multi-bloque).
        self._packer = BlockPacker()
        self._metadata_mgr = MetadataManager(output_dir=self._workspace_dir)

    # -- API pública ------------------------------------------------

    def run(self) -> IncrementalCycleResult:
        """Ejecuta la actualización incremental.

        v4.4: reempaquetado selectivo (solo temas afectados), acepta
        ``share_id`` externo, y regenera el índice tras actualizar.

        Returns:
            IncrementalCycleResult con el resultado.
        """
        try:
            # 1. Leer metadata actual
            # v7.5 F6 (D10): marca P10 inicio/fin con timestamp + duración + I/O data.
            _t_p10_inc = time.time()
            pipeline_pasos.info(
                "P10 inicio: leer metadata actual (chat_id=%s)",
                (self._chat_id or "")[:12],
            )
            metadata = self._metadata_mgr.read()
            previous_ts = metadata.ultimo_timestamp
            pipeline_pasos.info(
                "P10 fin (%.3fs): OK metadata_leida=%s datos_salida=previous_ts=%s",
                time.time() - _t_p10_inc,
                bool(metadata),
                previous_ts,
            )

            if not metadata.share_id and not self._share_id_externo:
                return IncrementalCycleResult(
                    success=False,
                    error="No hay metadata previa ni share_id. Ejecutar RecoveryCycle primero.",
                )

            # 2. Extraer mensajes nuevos (filtrar por timestamp)
            # v6.11 F3/F4: usa MessageExtractor que filtra ANTES de descargar
            # el contenido. Esto resuelve el timeout en chats grandes.
            # Si hay share_id externo, se pasa al extractor para que no cree uno nuevo.
            # v7.5 F6 (D10): marca P11 inicio/fin con timestamp + duración + I/O data.
            _t_p11_inc = time.time()
            pipeline_pasos.info(
                "P11 inicio: extraer mensajes nuevos (since_timestamp=%s) "
                "datos_entrada=chat_id=%s",
                previous_ts,
                (self._chat_id or "")[:12],
            )
            if self._share_id_externo:
                extractor = MessageExtractor(jwt=self._jwt, chat_id=self._chat_id)
                extractor._share_id = self._share_id_externo  # usar share externo
            else:
                extractor = MessageExtractor(jwt=self._jwt, chat_id=self._chat_id)

            new_messages = extractor.get_new_messages(since_timestamp=previous_ts)

            # v4.4: para el reempaquetado selectivo necesitamos también los
            # intercambios viejos de los temas afectados. Los obtenemos del
            # extractor (que ya tiene el árbol cargado).
            if new_messages:
                # Obtener TODOS los mensajes para reconstruir intercambios
                # de temas afectados (viejos + nuevos). El extractor ya paginó
                # el batch, así que esto no hace timeout.
                all_messages = extractor.get_all_messages()
            else:
                all_messages = []
            pipeline_pasos.info(
                "P11 fin (%.3fs): OK new_messages=%d all_messages=%d "
                "datos_salida=new_ts_posible=%s",
                time.time() - _t_p11_inc,
                len(new_messages),
                len(all_messages),
                (max(m.timestamp for m in all_messages) if all_messages else previous_ts),
            )

            logger.info(
                "Incremental: %d/%d mensajes son nuevos (ts > %d)",
                len(new_messages),
                len(all_messages),
                previous_ts,
            )

            if not new_messages:
                return IncrementalCycleResult(
                    success=True,
                    new_messages_count=0,
                    new_exchanges_count=0,
                    previous_timestamp=previous_ts,
                    new_timestamp=previous_ts,
                )

            # 3. Construir intercambios nuevos
            # v7.5 F6 (D10): marca P12 inicio/fin con timestamp + duración + I/O data.
            _t_p12_inc = time.time()
            pipeline_pasos.info(
                "P12 inicio: construir intercambios nuevos + reempaquetado selectivo "
                "datos_entrada=new_messages=%d",
                len(new_messages),
            )
            new_exchanges = self._exchange_builder.build(new_messages)
            self._classifier.classify_exchanges(new_exchanges)

            # 4. v4.4: Reempaquetado selectivo.
            # Solo reempaquetar los temas que recibieron intercambios nuevos.
            # Los demás bloques no se tocan.
            by_topic_new: dict = {}
            for ex in new_exchanges:
                by_topic_new.setdefault(ex.topic, []).append(ex)

            # Temas afectados (los que recibieron intercambios nuevos)
            temas_afectados = set(by_topic_new.keys())
            logger.info(
                "Incremental: %d temas afectados de %d totales",
                len(temas_afectados),
                len(metadata.tema_a_archivo),
            )

            # Reempaquetar solo los temas afectados
            # Para esto, reconstruir los intercambios de los temas afectados
            # (viejos + nuevos) y reempaquetarlos.
            all_exchanges = self._exchange_builder.build(all_messages)
            self._classifier.classify_exchanges(all_exchanges)

            all_by_topic: dict = {}
            for ex in all_exchanges:
                all_by_topic.setdefault(ex.topic, []).append(ex)

            # Solo reempaquetar temas afectados
            # v6.0: Subdivider eliminado — los temas grandes se reparten en bloques (multi-bloque).
            expanded: dict = {}
            for tema, exs in all_by_topic.items():
                if tema in temas_afectados:
                    expanded[tema] = exs

            blocks = self._packer.pack(expanded) if expanded else []
            pipeline_pasos.info(
                "P12 fin (%.3fs): OK new_exchanges=%d temas_afectados=%d blocks=%d "
                "datos_salida=blocks=%d",
                time.time() - _t_p12_inc,
                len(new_exchanges),
                len(temas_afectados),
                len(blocks),
                len(blocks),
            )

            # Actualizar metadata
            new_ts = max(m.timestamp for m in all_messages)
            metadata.ultimo_timestamp = new_ts
            metadata.total_exchanges = len(all_exchanges)
            from datetime import datetime, timezone
            metadata.ultima_activacion = datetime.now(timezone.utc).isoformat()
            # v4.4: actualizar tema_a_archivo solo para los temas reempaquetados
            # v6.0: usar registrar_tema() (multi-bloque) en vez de asignar str directo.
            for block in blocks:
                for tema in block.temas:
                    metadata.registrar_tema(tema, block.filename)
            # v4.4: actualizar timestamp del chat en la lista de chats procesados
            metadata.actualizar_timestamp_chat(self._chat_id, new_ts)
            self._metadata_mgr.write(metadata)

            # v6.6 F5 (Bug 11 fix): escribir los bloques físicos al disco.
            # Antes de v6.6, los bloques se generaban en memoria pero no se
            # persistían, causando que el metadata y el índice quedaran
            # desincronizados con los bloques físicos.
            # v7.5 F6 (D10): marca P13 inicio/fin con timestamp + duración + I/O data.
            _t_p13_inc = time.time()
            pipeline_pasos.info(
                "P13 inicio: escribir bloques físicos + generar archivos recuperación "
                "datos_entrada=blocks=%d exchanges=%d",
                len(blocks),
                len(all_exchanges),
            )
            self._escribir_bloques_fisicos(blocks)

            # v6.6 F5 (Bug 11 fix): invocar EstadoGenerator y DecisionesGenerator
            # para que el estado refleje el último intercambio. Antes de v6.6,
            # el incremental no invocaba estos generadores, dejando el estado
            # congelado en la última recuperación completa.
            # v7.6 C-04: SubprocesoArchivos se separa del ciclo — se invoca
            # desde pipeline.py (paso 5) después del enriquecimiento (paso 3)
            # y del W3 #1 (paso 4), no aquí dentro del IncrementalCycle.
            # self._generar_archivos_recuperacion(all_exchanges, blocks, metadata)  # MOVIDO A pipeline.py paso 5

            # v4.4: regenerar el índice (Sistema 3)
            self._regenerar_indice(metadata)
            pipeline_pasos.info(
                "P13 fin (%.3fs): OK bloques_escritos=%d archivos_regenerados=true "
                "datos_salida=new_ts=%s",
                time.time() - _t_p13_inc,
                len(blocks),
                new_ts,
            )

            logger.info(
                "Incremental completado: %d nuevos intercambios, %d bloques regenerados (selectivo)",
                len(new_exchanges),
                len(blocks),
            )

            return IncrementalCycleResult(
                success=True,
                new_messages_count=len(new_messages),
                new_exchanges_count=len(new_exchanges),
                new_blocks_count=len(blocks),
                files_updated=0,
                previous_timestamp=previous_ts,
                new_timestamp=new_ts,
            )

        except Exception as e:
            logger.exception("Error en ciclo incremental")
            return IncrementalCycleResult(success=False, error=str(e))

    def _regenerar_indice(self, metadata: RecoveryMetadata) -> None:
        """v4.4: Regenera ``01_indice_recuperacion.md`` tras un incremental.

        Usa el ``IndiceGenerator`` para que el índice legible refleje
        los bloques actualizados (incluyendo los reempaquetados).
        """
        try:
            from contexto_zai.generation.indice_generator import IndiceGenerator
            from contexto_zai.models import ThematicBlock

            indice_gen = IndiceGenerator()

            # Construir ThematicBlock a partir de los archivos físicos
            # v6.0: tema_a_archivo es dict[str, list[str]] (multi-bloque).
            tema_a_archivo = metadata.tema_a_archivo
            blocks: list[ThematicBlock] = []
            archivos_vistos: set[str] = set()
            for tema, archivos in tema_a_archivo.items():
                # v6.0: archivos puede ser str (legacy) o list[str]
                if isinstance(archivos, str):
                    archivos_list = [archivos]
                else:
                    archivos_list = list(archivos)
                for archivo in archivos_list:
                    if archivo in archivos_vistos:
                        continue
                    archivos_vistos.add(archivo)
                    bloque_path = self._workspace_dir / archivo
                    if not bloque_path.exists():
                        continue
                    # Temas en este archivo (pueden ser varios)
                    temas_en_este_archivo = []
                    for t, archs_t in tema_a_archivo.items():
                        archs_t_list = [archs_t] if isinstance(archs_t, str) else list(archs_t)
                        if archivo in archs_t_list:
                            temas_en_este_archivo.append(t)
                    # v6.6 F6 (Bug 1+2 fix): construir ThematicBlock con temas y
                    # external_size_chars poblados. Antes se usaba el hack
                    # block._temas = ... que no se reflejaba en el property temas,
                    # y estimated_tokens quedaba en 0 → el índice mostraba ~? y ~0.0K.
                    try:
                        bloque_content = bloque_path.read_text(encoding="utf-8")
                        ext_size = len(bloque_content)
                    except Exception:
                        ext_size = 0
                    block = ThematicBlock(
                        filename=archivo,
                        temas=list(temas_en_este_archivo),
                        external_size_chars=ext_size,
                    )
                    blocks.append(block)

            indice_content = indice_gen.generate(
                blocks=blocks,
                metadata=metadata,
                chat_label=self._chat_id[:8] if self._chat_id else "Chat",
            )
            indice_path = self._workspace_dir / "01_indice_recuperacion.md"
            indice_path.write_text(indice_content, encoding="utf-8")
            logger.info(
                "Incremental: 01_indice_recuperacion.md regenerado (%d bloques)",
                len(blocks),
            )
        except Exception as e:
            logger.warning("Incremental: no se pudo regenerar índice: %s", e)

    def _escribir_bloques_fisicos(self, blocks: list) -> None:
        """v6.6 F5 (Bug 11 fix): Escribe los bloques físicos al disco.

        Antes de v6.6, el IncrementalCycle generaba los bloques en memoria
        pero no los persistía. Ahora los escribe usando BloqueGenerator
        para que el formato sea canónico (# Bloque tematico: <temas>).
        """
        try:
            from contexto_zai.generation.bloque_generator import BloqueGenerator
            from contexto_zai.processing.content_cleaner import ContentCleaner
        except ImportError as e:
            logger.warning("v6.6 F5: no se pudo importar BloqueGenerator: %s", e)
            return

        self._workspace_dir.mkdir(parents=True, exist_ok=True)
        gen = BloqueGenerator()
        cleaner = ContentCleaner()
        escritos = 0
        for block in blocks:
            try:
                content = gen.generate(block=block, cleaner=cleaner)
                path = self._workspace_dir / block.filename
                path.write_text(content, encoding="utf-8")
                escritos += 1
            except Exception as e:
                logger.warning("v6.6 F5: no se pudo escribir bloque %s: %s", block.filename, e)
        logger.info("v6.6 F5: %d bloques físicos escritos en %s", escritos, self._workspace_dir)

    def _generar_archivos_recuperacion(
        self,
        all_exchanges: list,
        blocks: list,
        metadata,
    ) -> None:
        """v6.6 F5 (Bug 11 fix): Genera 00_estado_actual.md y 02_decisiones_clave.md.

        Invoca EstadoGenerator y DecisionesGenerator con los intercambios
        completos (no solo los nuevos) para que el estado refleje el último
        intercambio. Antes de v6.6, el incremental no invocaba estos
        generadores, dejando el estado congelado en la última recuperación.
        """
        try:
            from contexto_zai.generation.estado_generator import EstadoGenerator
            from contexto_zai.generation.decisiones_generator import DecisionesGenerator
            from contexto_zai.config import ESTADO_ACTUAL_FILENAME, DECISIONES_CLAVE_FILENAME

            # Estado (00_estado_actual.md)
            estado_gen = EstadoGenerator(workspace_dir=self._workspace_dir)
            estado_content = estado_gen.generate(
                all_exchanges,
                chat_label=self._chat_id[:8] if self._chat_id else "Chat",
            )
            estado_path = self._workspace_dir / ESTADO_ACTUAL_FILENAME
            estado_path.write_text(estado_content, encoding="utf-8")
            logger.info("v6.6 F5: %s regenerado (%d chars)", ESTADO_ACTUAL_FILENAME, len(estado_content))

            # Decisiones (02_decisiones_clave.md) — modo offline placeholder;
            # las decisiones reales llegan vía SubprocesoArchivos._consolidar_decisiones_llm() en pipeline.py.
            decisiones_gen = DecisionesGenerator()
            decisiones_content, _ = decisiones_gen.generate(all_exchanges)
            decisiones_path = self._workspace_dir / DECISIONES_CLAVE_FILENAME
            decisiones_path.write_text(decisiones_content, encoding="utf-8")
            logger.info("v6.6 F5: %s regenerado (%d chars)", DECISIONES_CLAVE_FILENAME, len(decisiones_content))
        except Exception as e:
            logger.warning("v6.6 F5: error generando archivos de recuperación: %s", e)

    def __repr__(self) -> str:
        return f"IncrementalCycle(chat_id={self._chat_id[:8]}...)"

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
    # -- Validación interna de incremental_cycle.py (atómico standalone) --
    # Tests básicos. Los tests de integración con API simulada están en
    # tests/test_incremental_cycle.py
    print("=== Validacion de incremental_cycle.py ===\n")

    import tempfile
    from pathlib import Path

    # Test 1: construcción del ciclo
    with tempfile.TemporaryDirectory() as tmpdir:
        cycle = IncrementalCycle(
            jwt="fake-jwt",
            chat_id="fake-chat-id",
            workspace_dir=Path(tmpdir) / "ws",
            download_dir=Path(tmpdir) / "dl",
        )
        assert cycle._jwt == "fake-jwt"
        assert cycle._chat_id == "fake-chat-id"
        assert cycle._exchange_builder is not None
        assert cycle._classifier is not None
        assert cycle._packer is not None
        assert cycle._metadata_mgr is not None
        print(f"[OK] Construccion con componentes inyectados")

    # Test 2: paths multiplataforma
    with tempfile.TemporaryDirectory() as tmpdir:
        ws_dir = Path(tmpdir) / "ws"
        dl_dir = Path(tmpdir) / "dl"
        cycle = IncrementalCycle(
            jwt="x", chat_id="abc",
            workspace_dir=ws_dir, download_dir=dl_dir,
        )
        assert isinstance(cycle._workspace_dir, Path)
        assert isinstance(cycle._download_dir, Path)
        print(f"[OK] Paths multiplataforma (Path objects)")

    # Test 3: IncrementalCycleResult estructura
    r = IncrementalCycleResult(success=True, new_messages_count=5, new_exchanges_count=2, new_blocks_count=3, previous_timestamp=100.0, new_timestamp=200.0)
    assert r.success
    assert r.new_messages_count == 5
    assert r.new_timestamp == 200.0
    print(f"[OK] IncrementalCycleResult: estructura correcta")

    # Test 4: error si no hay metadata previa
    with tempfile.TemporaryDirectory() as tmpdir:
        cycle = IncrementalCycle(
            jwt="x", chat_id="abc",
            workspace_dir=Path(tmpdir), download_dir=Path(tmpdir) / "dl",
        )
        result = cycle.run()
        assert not result.success
        assert "metadata" in result.error.lower()
        print(f"[OK] Sin metadata previa: error reportado")

    # Test 5: repr
    cycle = IncrementalCycle(jwt="x", chat_id="abc-123-def")
    assert "abc-123" in repr(cycle)
    print(f"[OK] repr: {cycle!r}")

    print("\n[PASS] incremental_cycle.py: tests basicos pasaron")
    print("   Tests de integracion: tests/test_incremental_cycle.py")
