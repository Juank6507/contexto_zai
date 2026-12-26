#!/usr/bin/env bash
# Instalador de guardrails (v1.8, NH29). Gemelo PowerShell: install.ps1.
# Sin rutas absolutas: la raiz del repo se detecta con git rev-parse.
set -eu
RAIZ="$(git rev-parse --show-toplevel)"
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 no disponible; instala Python 3 para el motor de guardrails." >&2
  exit 1
fi
git -C "$RAIZ" config core.hooksPath guardrails/hooks
chmod +x "$RAIZ/guardrails/hooks/pre-commit"
echo "Guardrails instalados (core.hooksPath=guardrails/hooks)."
echo "IMPORTANTE (post-clonado I.3.e): tras cada re-clonado vuelve a ejecutar este instalador; .git/config no viaja en las entregas."
