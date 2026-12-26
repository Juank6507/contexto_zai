# Instalador de guardrails (v1.8, NH29). Gemelo PowerShell de install.sh.
# Sin rutas absolutas: la raiz del repo se detecta con git rev-parse.
$ErrorActionPreference = "Stop"
$raiz = (git rev-parse --show-toplevel).Trim()
if (-not (Get-Command python3 -ErrorAction SilentlyContinue)) {
  Write-Error "ERROR: python3 no disponible; instala Python 3 para el motor de guardrails."
  exit 1
}
git -C $raiz config core.hooksPath guardrails/hooks
Write-Host "Guardrails instalados (core.hooksPath=guardrails/hooks)."
Write-Host "IMPORTANTE (post-clonado I.3.e): tras cada re-clonado vuelve a ejecutar este instalador; .git/config no viaja en las entregas."
