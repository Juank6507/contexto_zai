"""Gauntlet v7.7.1 T9 — fin del falso éxito por ya_existe.

Verifica que el método _generar_03 ya no retorna success=True con
motivo="ya_existe" sin verificar contenido.
"""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
ARCH = PROYECTO / "pipeline_archivos.py"


def main() -> int:
    src = ARCH.read_text(encoding="utf-8")
    # 1. El método _generar_03 ya no retorna success=True por ya_existe sin validar.
    # Buscamos el bloque de _generar_03.
    idx = src.find("def _generar_03(")
    if idx < 0:
        print("[FAIL] T9: método _generar_03 no existe")
        return 1
    idx_fin = src.find("\n    @staticmethod", idx + 1)
    if idx_fin < 0:
        idx_fin = len(src)
    bloque = src[idx:idx_fin]
    # 2. Si existe el branch "ya_existe", debe validar contenido (no solo retornar success=True).
    if '"ya_existe"' in bloque:
        # Verificar que hay validación de contenido después.
        idx_ya = bloque.find('"ya_existe"')
        resto = bloque[idx_ya:]
        if "G0.B" not in resto and "contenido" not in resto.lower():
            print("[FAIL] T9: _generar_03 retorna ya_existe sin validar contenido")
            return 1
    # 3. El método _generar_objetivo_con_llm (T7) es el escritor canónico para 03.
    if "_generar_objetivo_con_llm" not in src:
        print("[FAIL] T9: falta _generar_objetivo_con_llm (escritor canónico T7)")
        return 1
    print("[OK] T9: fin del falso éxito por ya_existe.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
