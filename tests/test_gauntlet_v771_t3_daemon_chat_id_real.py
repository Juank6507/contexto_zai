"""Gauntlet v7.7.1 T3 — daemon pasa chat_id real, no nombre del workspace."""
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
DAEMON = PROYECTO / "mini-services" / "pipeline-daemon" / "index.py"


def main() -> int:
    src = DAEMON.read_text(encoding="utf-8")
    # 1. No pasa WORKSPACE_DIR.name como chat_id.
    if 'chat_id=str(WORKSPACE_DIR.name)' in src:
        print("[FAIL] T3: daemon aún pasa WORKSPACE_DIR.name como chat_id")
        return 1
    # 2. Lee _metadata.json para obtener chat_id.
    if "_metadata.json" not in src or "v7.7.1 T3" not in src:
        print("[FAIL] T3: daemon no lee _metadata.json para chat_id real")
        return 1
    print("[OK] T3: daemon lee chat_id real de _metadata.json.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
