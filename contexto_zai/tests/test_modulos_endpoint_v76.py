"""v7.6 F5 (C-05.5) — test: generar 00 individual no toca 01/02/03.

Verifica que ``SubprocesoArchivos._generar_00``:
- Crea ``00_estado_actual.md`` si no existe.
- NO modifica ``01_indice_recuperacion.md``, ``02_decisiones_clave.md``,
  ``03_objetivo_proyecto.md`` (comparando SHA256 antes y después).

También verifica que el endpoint ``POST /generar-00`` está registrado en
el daemon (presencia estructural en ``index.py``).

NH25: datos reales del workspace — workspace temporal con bloque_01.md +
_metadata.json + 01/02/03 presentes + 00 ausente (el caso real del
workspace del Director).

NH29 P5+P6: portable Linux + Windows.
"""
from __future__ import annotations

import hashlib
import json as _json
import sys
import tempfile
from pathlib import Path

# Asegurar que el paquete contexto_zai sea importable (portable, NH29 P1).
_HERE = Path(__file__).resolve().parent
_PKG_ROOT = _HERE.parent.parent  # /home/z/my-project
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))


def _setup_workspace_con_00_ausente() -> Path:
    """Crea un workspace con 01/02/03 presentes y 00 ausente."""
    tmpdir = Path(tempfile.mkdtemp(prefix="czai_v76_f5_00_"))
    # _metadata.json
    meta = {
        "tema_a_archivo": {"contexto_compresion": ["bloque_01.md"]},
        "ultimo_timestamp": 1793671501.0,
        "total_exchanges": 649,
        "chat_id": "1587a945-1eb0-405a-ad0f-d9a00fa9ae6c",
    }
    (tmpdir / "_metadata.json").write_text(
        _json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    # bloque_01.md mínimo
    bloque = (
        "RESUMEN: " + ("x" * 700) + ". " + ("y" * 50) + ". " + ("z" * 50) + ". " + ("w" * 50) + ".\n\n"
        "---\n\n# Bloque cronológico\n\nContenido.\n"
    )
    (tmpdir / "bloque_01.md").write_text(bloque, encoding="utf-8")
    # _processed_blocks.json
    (tmpdir / "_processed_blocks.json").write_text(
        _json.dumps({"blocks": [{"block_id": "bloque_01", "status": "completed"}]}),
        encoding="utf-8",
    )
    # 01, 02, 03 presentes (con contenido conocido para comparar SHA256).
    (tmpdir / "01_indice_recuperacion.md").write_text("# Índice original\n", encoding="utf-8")
    (tmpdir / "02_decisiones_clave.md").write_text("# Decisiones originales\n", encoding="utf-8")
    (tmpdir / "03_objetivo_proyecto.md").write_text("# Objetivo original\n", encoding="utf-8")
    # _responses/ con auxiliares
    responses_dir = tmpdir / "_responses"
    responses_dir.mkdir(exist_ok=True)
    (responses_dir / "bloque_01_nombre.txt").write_text("nombre", encoding="utf-8")
    (responses_dir / "bloque_01_decisiones.txt").write_text("DECISION: x", encoding="utf-8")
    (responses_dir / "bloque_01_temas.txt").write_text("tema1", encoding="utf-8")
    return tmpdir


def _sha256(path: Path) -> str:
    """Calcula SHA256 de un archivo (0 si no existe)."""
    if not path.exists():
        return "0"
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def test_generar_00_crea_00_ausente():
    """C-05.5: _generar_00 crea 00_estado_actual.md si no existe."""
    from contexto_zai.pipeline_archivos import SubprocesoArchivos
    ws = _setup_workspace_con_00_ausente()
    try:
        assert not (ws / "00_estado_actual.md").exists()
        SubprocesoArchivos._generar_00(workspace_dir=ws, chat_id="test_chat")
        # 00 debe existir tras la invocación.
        assert (ws / "00_estado_actual.md").exists(), (
            "C-05.5: _generar_00 debe crear 00_estado_actual.md"
        )
    finally:
        import shutil
        shutil.rmtree(ws, ignore_errors=True)


def test_generar_00_no_toca_01_02_03():
    """C-10.1: _generar_00 NO modifica 01, 02, 03 (SHA256 antes == después)."""
    from contexto_zai.pipeline_archivos import SubprocesoArchivos
    ws = _setup_workspace_con_00_ausente()
    try:
        sha_01_before = _sha256(ws / "01_indice_recuperacion.md")
        sha_02_before = _sha256(ws / "02_decisiones_clave.md")
        sha_03_before = _sha256(ws / "03_objetivo_proyecto.md")
        SubprocesoArchivos._generar_00(workspace_dir=ws, chat_id="test_chat")
        sha_01_after = _sha256(ws / "01_indice_recuperacion.md")
        sha_02_after = _sha256(ws / "02_decisiones_clave.md")
        sha_03_after = _sha256(ws / "03_objetivo_proyecto.md")
        assert sha_01_before == sha_01_after, (
            "C-10.1: _generar_00 NO debe modificar 01_indice_recuperacion.md"
        )
        assert sha_02_before == sha_02_after, (
            "C-10.1: _generar_00 NO debe modificar 02_decisiones_clave.md"
        )
        assert sha_03_before == sha_03_after, (
            "C-10.1: _generar_00 NO debe modificar 03_objetivo_proyecto.md"
        )
    finally:
        import shutil
        shutil.rmtree(ws, ignore_errors=True)


def test_endpoint_generar_00_registrado():
    """C-05.1: el endpoint POST /generar-00 está registrado en el daemon."""
    daemon_path = _PKG_ROOT / "contexto_zai" / "mini-services" / "pipeline-daemon" / "index.py"
    src = daemon_path.read_text(encoding="utf-8")
    assert 'self.path == "/generar-00"' in src, (
        "C-05.1: falta el endpoint '/generar-00' en el daemon"
    )
    assert "_handle_generar_00" in src, (
        "C-05.1: falta el handler _handle_generar_00 en el daemon"
    )


def test_metodos_individuales_existen():
    """C-05.1-4: los 4 métodos individuales existen en SubprocesoArchivos."""
    daemon_path = _PKG_ROOT / "contexto_zai" / "pipeline_archivos.py"
    src = daemon_path.read_text(encoding="utf-8")
    assert "def _generar_00" in src, "C-05.1: falta def _generar_00 en pipeline_archivos.py"
    assert "def _generar_01" in src, "C-05.2: falta def _generar_01 en pipeline_archivos.py"
    assert "def _generar_02" in src, "C-05.3: falta def _generar_02 en pipeline_archivos.py"
    assert "def _generar_03" in src, "C-05.4: falta def _generar_03 en pipeline_archivos.py"


def test_archivos_compilan():
    """Sanidad: pipeline_archivos.py y daemon index.py compilan."""
    import py_compile
    py_compile.compile(str(_PKG_ROOT / "contexto_zai" / "pipeline_archivos.py"), doraise=True)
    py_compile.compile(
        str(_PKG_ROOT / "contexto_zai" / "mini-services" / "pipeline-daemon" / "index.py"),
        doraise=True,
    )


if __name__ == "__main__":
    test_generar_00_crea_00_ausente()
    test_generar_00_no_toca_01_02_03()
    test_endpoint_generar_00_registrado()
    test_metodos_individuales_existen()
    test_archivos_compilan()
    print("OK v7.6 F5 (C-05.5): generar 00 individual no toca 01/02/03")
