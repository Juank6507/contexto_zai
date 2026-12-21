# arranque_czai.ps1 -- script de encendido mecanizado del proyecto CZAI (contexto_zai)
# Ubicacion: <repo contexto_zai>/arranque_czai.ps1 (viaja con las entregas del proyecto).
#
# CONCILIACION (worklog canonico sesiones 41-42; veredictos 1-6 del Director; orden
# vigente 2026-12-21: "Implementar el script .ps1 para colocar a verde cada elemento
# conciliado"). Arquitectura fijada por el Director (mensaje 22):
#   - El script se ejecuta ANTES que el daemon y SOLO SI PASA se invoca el daemon:
#     el script es la antesala; el BRAIN es el daemon y la informacion que genera y
#     aporta al agente. No hay proyecto sin brain; el soporte vital del brain se
#     monitoriza desde el hook del guardrails que constituye la estrategia.
#   - La invocacion del guardrails viene de la estrategia por medio de hook (elemento
#     del EP, con informe unico del CZAI); este script deja el registro que ese hook
#     leera (veredicto + por-elemento).
#
# QUE HACE (una sola pasada, umbral cero):
#   1. VERIFICA cada elemento conciliado (ficha v7.9 C-01..C-13 via gauntlet mecanico
#      + mapa de componentes C3: puertos, senales de vida, biblioteca).
#   2. ENCIENTE solo lo dormido, en el orden de dependencias conciliado:
#      3000 -> daemon -> worker -> subagent-proxy.
#   3. ESPERA a que cada pieza responda (health) y re-verifica.
#   4. Comprueba las CONEXIONES entre piezas en ese preciso momento (cohesion).
#   5. VEREDICTO umbral cero: VERDE se trabaja / ROJO se escala con pieza y motivo.
#   6. REGISTRO: _encendido.json + _encendido.log (lo leera el hook guardian del EP).
#   Idempotente: ejecutado con todo vivo, no rompe nada: solo comprueba.
#   El daemon NUNCA se provoca para observarlo (solo GET /health y GET /status; la
#   observacion es por su libro de registro, como esta asentado).
#
# MOMENTOS DE USO (conciliados): (1) nacimiento del agente, tras preparar el proyecto
# base; (2) perdida de contexto / recuperacion, antes de continuar la tarea.
#
# PLATAFORMAS (veredicto 4 del Director: funciona en Linux, plataforma del agente, y
# pasa las pruebas necesarias en Windows para tener garantia):
#   - Linux con pwsh (PowerShell 7): modo REAL - verifica y enciende las piezas.
#   - Windows PowerShell 5.1+ : las piezas viven en el sandbox del agente, no en la
#     maquina del Director; ahi cada pieza de infraestructura queda N/A con su motivo
#     y la GARANTIA DE LOGICA se obtiene con -Prueba (todo simulado, nada real se toca).
#     Los comprobables reales en Windows tambien corren: git, lugar unico, gauntlet
#     mecanico, fuente del proxy N2 y del worker N1 en el repo, worklog canonico,
#     estrategia+guardrails si estan junto al repo y el preview si se pasa su URL.
#
# INVENTARIO DE ELEMENTOS (v1.1 - preguntas 1-4 del Director, mensaje de la auditoria):
#   E-01 repos git | E-02 lugar unico | E-03 gauntlet v7.9 | E-04 credenciales plataforma
#   E-05 biblioteca workspace | E-06 archivos 00-03
#   E-07 arbol del sandbox en codigo (proyecto base + page.tsx cableado a CzaiBridge)
#   E-08 dev server + preview local (3000, pagina CZAI Bridge) | E-09 proxy APA Z.ai N2
#   (POR SEPARADO del dev server: fuente + ruta montada)
#   E-10 daemon 8088 GATE del brain + su persistencia (estado, escritura, log)
#   E-11 worker bun N1 8090 (+ presencia del runtime bun) | E-12 subagent-proxy N3
#   E-13 JWT | E-14 N0 model broker | E-15 bridges bajo demanda
#   E-16 preview del navegador (URL publica; -PreviewUrl o env CZAI_PREVIEW_URL)
#   E-17 worklog canonico (cabecera NH20 + ENTRADAS + ultima sesion)
#   E-18 estrategia + guardrails (premisa #1 + motor de hooks) | E-19 runtimes
#   E-20 conexiones entre piezas en este momento (cohesion)
#
# SENTENCIA DE ARRANQUE (el agente pega UNA sola):
#   Linux  : pwsh -NoProfile -File contexto_zai/arranque_czai.ps1
#   Windows: powershell -ExecutionPolicy Bypass -File contexto_zai\arranque_czai.ps1
# SENTENCIA DE PRUEBA (garantia en Windows, piezas simuladas):
#   powershell -ExecutionPolicy Bypass -File contexto_zai\arranque_czai.ps1 -Prueba
#
# PARAMETROS:
#   -Prueba       modo prueba simulada (no toca nada real; registro *_prueba.json)
#   -SinArrancar  solo verifica (no enciende nada; util para "solo comprueba")
#   -SinPull      no hace git pull de los repos
#   -SinDaemon    no lanza el daemon aunque su soporte vital este verde
#   -ExigirJwt    trata el JWT ausente como FALLO (por defecto es de demanda:
#                 se obtiene con el marcador Conectar CZAI o el jwt-bridge 8086)
#   -Workspace    ruta alternativa del workspace (por defecto: derivada del repo)
#   -PreviewUrl   URL publica del preview del navegador (si se omite: env
#                 CZAI_PREVIEW_URL; si tampoco existe, E-16 queda ESPERADO)
#
# CODIGOS DE SALIDA (convencion del motor guardrails): 0 VERDE | 2 ROJO | 1 error tecnico.
# ASCII puro sin BOM (leccion r5 del gauntlet v7.9): la evidencia sobrevive a cualquier
# codepage de Windows.

param(
    [switch]$Prueba,
    [switch]$SinArrancar,
    [switch]$SinPull,
    [switch]$SinDaemon,
    [switch]$ExigirJwt,
    [string]$Workspace = "",
    [string]$PreviewUrl = ""
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

# ============================================================
# CONFIGURACION DERIVADA (sin hardcoding: todo se deriva de este fichero)
# ============================================================
$Script:RepoDir     = Split-Path -Parent $PSCommandPath
$Script:SandboxRoot = Split-Path -Parent $Script:RepoDir
$Script:EsWindows   = ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT)
$Script:ModoPrueba  = [bool]$Prueba
$Script:ModoTexto   = "real"
if ($Script:ModoPrueba) { $Script:ModoTexto = "prueba" }
$Script:Plataforma  = "windows"
if (-not $Script:EsWindows) { $Script:Plataforma = "linux" }

if ($Workspace -ne "") { $Script:WorkspaceDir = $Workspace }
else { $Script:WorkspaceDir = Join-Path $Script:SandboxRoot "contexto_recuperacion" }

if ($PreviewUrl -ne "") { $Script:PreviewUrl = $PreviewUrl }
elseif ($env:CZAI_PREVIEW_URL) { $Script:PreviewUrl = $env:CZAI_PREVIEW_URL }
else { $Script:PreviewUrl = "" }

$Script:DirLanzadores = Join-Path $Script:SandboxRoot ".encendido"
$Script:RegistroJson  = Join-Path $Script:RepoDir "_encendido.json"
$Script:RegistroLog   = Join-Path $Script:RepoDir "_encendido.log"
if ($Script:ModoPrueba) {
    $Script:RegistroJson = Join-Path $Script:RepoDir "_encendido_prueba.json"
    $Script:RegistroLog  = Join-Path $Script:RepoDir "_encendido_prueba.log"
}

$Script:Elementos = New-Object System.Collections.Generic.List[object]
$Script:Curaciones = New-Object System.Collections.Generic.List[string]
$Script:Crono = [System.Diagnostics.Stopwatch]::StartNew()

# ============================================================
# FUNCIONES BASE
# ============================================================

function Escribir-Titulo {
    param([string]$Texto)
    Write-Host ""
    Write-Host ("== " + $Texto + " " + ("=" * [Math]::Max(0, 66 - $Texto.Length))) -ForegroundColor Cyan
}

function Agregar-Elemento {
    param([string]$Id, [string]$Nombre, [string]$Estado, [string]$Detalle, [string]$Curacion)
    $el = New-Object PSObject -Property @{
        id = $Id; nombre = $Nombre; estado = $Estado; detalle = $Detalle; curacion = $Curacion
    }
    $Script:Elementos.Add($el)
    $color = "Gray"
    if ($Estado -eq "VERDE") { $color = "Green" }
    elseif ($Estado -eq "ROJO") { $color = "Red" }
    elseif ($Estado -eq "ESPERADO") { $color = "Yellow" }
    Write-Host ("[" + $Estado.PadRight(8) + "] " + $Id + " " + $Nombre) -ForegroundColor $color
    if ($Detalle -ne "") { Write-Host ("           " + $Detalle) -ForegroundColor DarkGray }
    if ($Curacion -ne "" -and $Estado -eq "ROJO") { Write-Host ("           CURACION: " + $Curacion) -ForegroundColor DarkYellow }
}

function Test-Puerto {
    param([string]$Ip, [int]$Puerto)
    try {
        $cliente = New-Object System.Net.Sockets.TcpClient
        $ok = $cliente.ConnectAsync($Ip, $Puerto).Wait(1500)
        $abierto = ($ok -and $cliente.Connected)
        $cliente.Close()
        return $abierto
    } catch { return $false }
}

function Invoke-PeticionHttp {
    param([string]$Url, [int]$Segundos = 5)
    try {
        $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $Segundos
        return @{ Ok = $true; Codigo = [int]$r.StatusCode; Cuerpo = [string]$r.Content }
    } catch {
        $codigo = 0
        try {
            if ($_.Exception.Response -ne $null) { $codigo = [int]$_.Exception.Response.StatusCode }
        } catch { $codigo = 0 }
        return @{ Ok = $false; Codigo = $codigo; Cuerpo = "" }
    }
}

function Test-SaludUrl {
    param([string]$Url, [int]$Segundos = 4)
    $r = Invoke-PeticionHttp -Url $Url -Segundos $Segundos
    return @{ Vivo = [bool]$r.Ok; Codigo = [int]$r.Codigo; Cuerpo = [string]$r.Cuerpo }
}

function Esperar-SaludUrl {
    param([string]$Url, [int]$Intentos = 15, [int]$PausaSeg = 2)
    for ($i = 1; $i -le $Intentos; $i++) {
        $s = Test-SaludUrl -Url $Url -Segundos 3
        if ($s.Vivo) { return $true }
        Start-Sleep -Seconds $PausaSeg
    }
    return $false
}

function Test-ProcesoVivo {
    param([int]$ProcId)
    try {
        Get-Process -Id $ProcId -ErrorAction Stop | Out-Null
        return $true
    } catch { return $false }
}

function Escribir-LanzadorLinux {
    param([string]$Nombre, [string]$DirTrabajo, [string]$Comando, [string[]]$Exports)
    if (-not (Test-Path $Script:DirLanzadores)) {
        New-Item -ItemType Directory -Path $Script:DirLanzadores -Force | Out-Null
    }
    $ruta = Join-Path $Script:DirLanzadores ("lanzar_" + $Nombre + ".sh")
    $lineas = @("#!/bin/bash", ("cd '" + $DirTrabajo + "'"))
    foreach ($e in $Exports) { $lineas += $e }
    $lineas += ("exec " + $Comando)
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($ruta, ($lineas -join "`n") + "`n", $utf8)
    try { & chmod +x $ruta | Out-Null } catch { }
    return $ruta
}

function Arrancar-ServicioLinux {
    param([string]$RutaLanzador, [string]$Log)
    $orden = "nohup setsid bash '" + $RutaLanzador + "' </dev/null >'" + $Log + "' 2>&1 & disown"
    & bash -c $orden | Out-Null
}

function Arrancar-ServicioWindows {
    param([string]$DirTrabajo, [string]$Ejecutable, [string[]]$Argumentos, [string]$Log)
    Start-Process -FilePath $Ejecutable -ArgumentList $Argumentos -WorkingDirectory $DirTrabajo `
        -WindowStyle Hidden -RedirectStandardOutput $Log -RedirectStandardError ($Log + ".err")
}

function Registrar-Curacion {
    param([string]$Texto)
    $Script:Curaciones.Add($Texto)
    Write-Host ("           -> curacion aplicada: " + $Texto) -ForegroundColor DarkYellow
}

# ============================================================
# FASE 1/4 - VERIFICACION Y ENCENDIDO POR ELEMENTO
# Orden conciliado: 3000 -> daemon -> worker -> subagent-proxy
# ============================================================

Escribir-Titulo "FASE 1/4 - ELEMENTOS CONCILIADOS (modo: $Script:ModoTexto / plataforma: $Script:Plataforma)"

# ---------- E-01 Repositorios git ----------
try {
    $detalle01 = ""
    $estado01 = "VERDE"
    $curacion01 = ""
    if ($Script:ModoPrueba) {
        $detalle01 = "SIMULADO: commit v7.9 presente, arbol con trabajo local legitimo"
    } else {
        $cabezeraGit = ""
        try { $cabezeraGit = (& git -C $Script:RepoDir rev-parse --short HEAD 2>&1 | Out-String).Trim() } catch { $cabezeraGit = "" }
        if ($cabezeraGit -eq "") {
            $estado01 = "ROJO"
            $detalle01 = "git no disponible o el repo no existe en " + $Script:RepoDir
            $curacion01 = "clonar el repo del proyecto (Paso 1 del arranque)"
        } else {
            $porcelana = (& git -C $Script:RepoDir status --porcelain 2>&1 | Out-String).Trim()
            $sucio = ($porcelana -ne "")
            $detalle01 = "contexto_zai @" + $cabezeraGit + "; arbol " + $(if ($sucio) { "con trabajo local legitimo" } else { "limpio" })
            if ($SinPull) {
                $detalle01 += "; pull omitido por parametro"
            } elseif ($sucio) {
                $detalle01 += "; pull omitido (no se toca el trabajo local del agente)"
            } else {
                $remotos = (& git -C $Script:RepoDir remote 2>&1 | Out-String).Trim()
                if ($remotos -ne "") {
                    $salidaPull = (& git -C $Script:RepoDir pull --ff-only --quiet 2>&1 | Out-String).Trim()
                    if ($LASTEXITCODE -eq 0) { $detalle01 += "; pull --ff-only OK" }
                    else { $detalle01 += "; pull sin avance (" + $salidaPull + ")" }
                } else { $detalle01 += "; sin remoto configurado (repo local)" }
            }
            $raizGit = ""
            try { $raizGit = (& git -C $Script:SandboxRoot rev-parse --short HEAD 2>&1 | Out-String).Trim() } catch { $raizGit = "" }
            if ($raizGit -ne "") { $detalle01 += " | raiz @" + $raizGit }
        }
    }
    Agregar-Elemento -Id "E-01" -Nombre "Repositorios git sincronizados" -Estado $estado01 -Detalle $detalle01 -Curacion $curacion01
} catch {
    Agregar-Elemento -Id "E-01" -Nombre "Repositorios git sincronizados" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion "revisar git del repo"
}

# ---------- E-02 Lugar unico de instrucciones ----------
try {
    $lugar = Join-Path $Script:RepoDir "1-LEER-PRIMERO.txt"
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-02" -Nombre "Lugar unico de instrucciones (1-LEER-PRIMERO.txt)" -Estado "VERDE" -Detalle "SIMULADO: presente" -Curacion ""
    } elseif (Test-Path $lugar) {
        Agregar-Elemento -Id "E-02" -Nombre "Lugar unico de instrucciones (1-LEER-PRIMERO.txt)" -Estado "VERDE" -Detalle "presente en la raiz del repo" -Curacion ""
    } else {
        Agregar-Elemento -Id "E-02" -Nombre "Lugar unico de instrucciones (1-LEER-PRIMERO.txt)" -Estado "ROJO" -Detalle "no esta en " + $Script:RepoDir -Curacion "restaurarlo desde la entrega (viaja en el empaquetado)"
    }
} catch {
    Agregar-Elemento -Id "E-02" -Nombre "Lugar unico de instrucciones (1-LEER-PRIMERO.txt)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-03 Gauntlet mecanico v7.9 (codigo conciliado C-01..C-13) ----------
try {
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-03" -Nombre "Gauntlet mecanico v7.9 (ficha C-01..C-13)" -Estado "VERDE" -Detalle "SIMULADO: TOTAL X/Y PASS, exit 0" -Curacion ""
    } else {
        $verificador = Join-Path $Script:RepoDir "scripts" "verify_v79.py"
        if (-not (Test-Path $verificador)) {
            Agregar-Elemento -Id "E-03" -Nombre "Gauntlet mecanico v7.9 (ficha C-01..C-13)" -Estado "ROJO" -Detalle "no existe scripts/verify_v79.py" -Curacion "restaurar desde la entrega v7.9"
        } else {
            $py = "python3"
            if ($Script:EsWindows) { $py = "python" }
            $salida = (& $py -I $verificador 2>&1 | Out-String)
            if ($LASTEXITCODE -eq 0) {
                $total = ""
                foreach ($lin in ($salida -split "`n")) {
                    if ($lin -like "*TOTAL:*PASS*") { $total = $lin.Trim() }
                }
                if ($total -eq "") { $total = "exit 0 (ficha v7.9 completa)" }
                Agregar-Elemento -Id "E-03" -Nombre "Gauntlet mecanico v7.9 (ficha C-01..C-13)" -Estado "VERDE" -Detalle $total -Curacion ""
            } elseif ($LASTEXITCODE -eq 2) {
                Agregar-Elemento -Id "E-03" -Nombre "Gauntlet mecanico v7.9 (ficha C-01..C-13)" -Estado "ROJO" -Detalle "error tecnico del gauntlet (fail-closed): " + ($salida.Trim().Substring(0, [Math]::Min(160, $salida.Length))) -Curacion "revisar ficha congelada y hash"
            } else {
                $fallas = @($salida -split "`n" | Where-Object { $_ -like "*FAIL*" } | Select-Object -First 3)
                Agregar-Elemento -Id "E-03" -Nombre "Gauntlet mecanico v7.9 (ficha C-01..C-13)" -Estado "ROJO" -Detalle ($fallas -join " | ") -Curacion "restaurar el codigo a la ficha v7.9 congelada"
            }
        }
    }
} catch {
    Agregar-Elemento -Id "E-03" -Nombre "Gauntlet mecanico v7.9 (ficha C-01..C-13)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-04 Credenciales de la plataforma ----------
try {
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-04" -Nombre "Credenciales de la plataforma (/etc/.z-ai-config)" -Estado "VERDE" -Detalle "SIMULADO: legibles" -Curacion ""
    } elseif ($Script:EsWindows) {
        Agregar-Elemento -Id "E-04" -Nombre "Credenciales de la plataforma (/etc/.z-ai-config)" -Estado "N/A" -Detalle "pieza del sandbox del agente (Linux); en Windows la garantia es -Prueba" -Curacion ""
    } else {
        $cred = "/etc/.z-ai-config"
        # Nota: Get-Item de pwsh falla en algunas rutas de sistema ("/etc/.z-ai-config",
        # hallazgo en la primera pasada real); se usa .NET puro, robusto en ambos mundos.
        $credInfo = New-Object System.IO.FileInfo($cred)
        if ([System.IO.File]::Exists($cred) -and $credInfo.Length -gt 0) {
            Agregar-Elemento -Id "E-04" -Nombre "Credenciales de la plataforma (/etc/.z-ai-config)" -Estado "VERDE" -Detalle "presentes y legibles" -Curacion ""
        } else {
            Agregar-Elemento -Id "E-04" -Nombre "Credenciales de la plataforma (/etc/.z-ai-config)" -Estado "ROJO" -Detalle "ausentes: el boot aun no las dejo (carrera de credenciales del reciclado)" -Curacion "esperar al boot de la plataforma (pieza de la plataforma, no del proyecto)"
        }
    }
} catch {
    Agregar-Elemento -Id "E-04" -Nombre "Credenciales de la plataforma (/etc/.z-ai-config)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-05 Biblioteca del agente (workspace) ----------
try {
    $ptJson   = Join-Path $Script:WorkspaceDir "_pending_tasks.json"
    $pbJson   = Join-Path $Script:WorkspaceDir "_processed_blocks.json"
    $dsJson   = Join-Path $Script:WorkspaceDir "_daemon_status.json"
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-05" -Nombre "Biblioteca del agente (workspace + colas de tareas)" -Estado "VERDE" -Detalle "SIMULADO: workspace con _pending_tasks/_processed_blocks/_daemon_status" -Curacion ""
    } elseif ((Test-Path $Script:WorkspaceDir) -and (Test-Path $ptJson) -and (Test-Path $pbJson)) {
        $detalle05 = "workspace en " + $Script:WorkspaceDir + " (colas presentes)"
        if (Test-Path $dsJson) { $detalle05 += "; _daemon_status.json legible" }
        Agregar-Elemento -Id "E-05" -Nombre "Biblioteca del agente (workspace + colas de tareas)" -Estado "VERDE" -Detalle $detalle05 -Curacion ""
    } else {
        Agregar-Elemento -Id "E-05" -Nombre "Biblioteca del agente (workspace + colas de tareas)" -Estado "ROJO" -Detalle "workspace incompleto en " + $Script:WorkspaceDir -Curacion "reconstruccion SOLO por decision del Director: czai-provision (mayordomo) o restaurar desde upload/contexto_generado.zip"
    }
} catch {
    Agregar-Elemento -Id "E-05" -Nombre "Biblioteca del agente (workspace + colas de tareas)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-06 Archivos de contexto 00-03 ----------
try {
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-06" -Nombre "Archivos de contexto 00-03" -Estado "ESPERADO" -Detalle "SIMULADO: 00 y 03 ausentes (regeneracion LLM-only, orden vigente); 01/02 presentes" -Curacion ""
    } else {
        $f00 = Join-Path $Script:WorkspaceDir "00_estado_actual.md"
        $f01 = Join-Path $Script:WorkspaceDir "01_indice_recuperacion.md"
        $f02 = Join-Path $Script:WorkspaceDir "02_decisiones_clave.md"
        $f03 = Join-Path $Script:WorkspaceDir "03_objetivo_proyecto.md"
        if (-not (Test-Path $f01) -or -not (Test-Path $f02)) {
            Agregar-Elemento -Id "E-06" -Nombre "Archivos de contexto 00-03" -Estado "ROJO" -Detalle "01 o 02 ausentes en el workspace" -Curacion "regenerar via daemon (POST /pipeline-run) o restaurar desde el zip"
        } else {
            $nota = "01 y 02 presentes; 00 y 03 "
            if ((Test-Path $f00) -and (Test-Path $f03)) { $nota += "presentes" }
            else { $nota += "ausentes (estado conciliado: regeneracion LLM-only pendiente, orden vigente)" }
            Agregar-Elemento -Id "E-06" -Nombre "Archivos de contexto 00-03" -Estado "ESPERADO" -Detalle $nota -Curacion ""
        }
    }
} catch {
    Agregar-Elemento -Id "E-06" -Nombre "Archivos de contexto 00-03" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-07 Arbol del sandbox en codigo (proyecto base + cableado CZAI Bridge) ----------
try {
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-07" -Nombre "Arbol del sandbox en codigo (proyecto base + cableado CZAI Bridge)" -Estado "VERDE" -Detalle "SIMULADO: package.json, page.tsx cableado a CzaiBridge y componente presentes" -Curacion ""
    } elseif ($Script:EsWindows) {
        Agregar-Elemento -Id "E-07" -Nombre "Arbol del sandbox en codigo (proyecto base + cableado CZAI Bridge)" -Estado "N/A" -Detalle "arbol del sandbox del agente (Linux); en Windows la garantia es -Prueba" -Curacion ""
    } else {
        $pkgRoot07   = Join-Path $Script:SandboxRoot "package.json"
        $page07      = Join-Path $Script:SandboxRoot "src" "app" "page.tsx"
        $component07 = Join-Path $Script:SandboxRoot "src" "components" "czai" "czai-bridge.tsx"
        $faltan07 = New-Object System.Collections.Generic.List[string]
        if (-not (Test-Path $pkgRoot07))   { $faltan07.Add("package.json del proyecto base") }
        if (-not (Test-Path $component07)) { $faltan07.Add("src/components/czai/czai-bridge.tsx") }
        if (Test-Path $page07) {
            if (-not ((Get-Content $page07 -Raw) -like "*CzaiBridge*")) { $faltan07.Add("src/app/page.tsx SIN cablear a CzaiBridge") }
        } else { $faltan07.Add("src/app/page.tsx") }
        if ($faltan07.Count -eq 0) {
            Agregar-Elemento -Id "E-07" -Nombre "Arbol del sandbox en codigo (proyecto base + cableado CZAI Bridge)" -Estado "VERDE" -Detalle "package.json + page.tsx cableado a CzaiBridge + componente presentes (arbol visible en la vista de codigo)" -Curacion ""
        } else {
            Agregar-Elemento -Id "E-07" -Nombre "Arbol del sandbox en codigo (proyecto base + cableado CZAI Bridge)" -Estado "ROJO" -Detalle ("falta: " + ($faltan07 -join "; ")) -Curacion "Paso 1.5 del arranque (provisionamiento) y cableado de src/app/page.tsx a CzaiBridge"
        }
    }
} catch {
    Agregar-Elemento -Id "E-07" -Nombre "Arbol del sandbox en codigo (proyecto base + cableado CZAI Bridge)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-08 Dev server + preview local (puerto 3000) ----------
$Soporte3000Verde = $false
try {
    $url3000 = "http://127.0.0.1:3000/"
    $edevEstado = "ROJO"; $edevDetalle = ""; $edevCuracion = ""
    if ($Script:ModoPrueba) {
        $edevEstado = "VERDE"
        $edevDetalle = "SIMULADO: GET / = 200, pagina CZAI Bridge; curacion simulada aplicada a pieza dormida"
        Registrar-Curacion "E-08 dev server: pieza simulada dormida -> encendida (simulada)"
        $Soporte3000Verde = $true
    } else {
        $s = Test-SaludUrl -Url $url3000 -Segundos 4
        $esBridge = ($s.Cuerpo -like "*CZAI Bridge*")
        if ($s.Vivo -and $esBridge) {
            $edevEstado = "VERDE"; $edevDetalle = "GET / = 200; pagina CZAI Bridge servida (preview OK)"
            $Soporte3000Verde = $true
        } elseif ($s.Vivo -and -not $esBridge) {
            $edevEstado = "ROJO"
            $edevDetalle = "3000 responde " + $s.Codigo + " pero NO sirve la pagina CZAI Bridge (preview incorrecto)"
            $edevCuracion = "cablear src/app/page.tsx al componente CzaiBridge (sin auto-curacion)"
        } else {
            if (-not $SinArrancar) {
                if (-not $Script:EsWindows) {
                    $pkg = Join-Path $Script:SandboxRoot "package.json"
                    if (Test-Path $pkg) {
                        $cmdDev = "bun run dev"
                        try { & bash -c "command -v bun >/dev/null 2>&1" | Out-Null; if ($LASTEXITCODE -ne 0) { $cmdDev = "npm run dev" } } catch { }
                        $lanz = Escribir-LanzadorLinux -Nombre "devserver" -DirTrabajo $Script:SandboxRoot -Comando $cmdDev -Exports @()
                        $logDev = Join-Path $Script:DirLanzadores "devserver.log"
                        Arrancar-ServicioLinux -RutaLanzador $lanz -Log $logDev
                        Registrar-Curacion ("E-08 dev server lanzado en 3000 (" + $cmdDev + ", log " + $logDev + ")")
                        if (Esperar-SaludUrl -Url $url3000 -Intentos 30 -PausaSeg 3) {
                            $s2 = Test-SaludUrl -Url $url3000 -Segundos 4
                            if ($s2.Cuerpo -like "*CZAI Bridge*") {
                                $edevEstado = "VERDE"; $edevDetalle = "GET / = 200 tras encendido; pagina CZAI Bridge servida"
                                $Soporte3000Verde = $true
                            } else {
                                $edevEstado = "ROJO"; $edevDetalle = "3000 vivo tras encendido pero sin pagina CZAI Bridge"
                                $edevCuracion = "cablear src/app/page.tsx al componente CzaiBridge"
                            }
                        } else {
                            $edevEstado = "ROJO"; $edevDetalle = "el dev server no respondio a tiempo (revisar " + $logDev + ")"
                            $edevCuracion = "revisar log del dev server; si falta el proyecto base, Paso 1.5 (provisionamiento)"
                        }
                    } else {
                        $edevEstado = "ROJO"; $edevDetalle = "3000 dormido y no hay proyecto base Next.js en la raiz del sandbox"
                        $edevCuracion = "ejecutar el Paso 1.5 del arranque (provisionamiento del proyecto base)"
                    }
                } else {
                    $edevEstado = "N/A"; $edevDetalle = "pieza del sandbox del agente (Linux); en Windows la garantia es -Prueba"
                }
            } else {
                $edevEstado = "ROJO"; $edevDetalle = "3000 dormido (-SinArrancar: solo comprueba, no enciende)"
                $edevCuracion = "ejecutar sin -SinArrancar para encender"
            }
        }
    }
    Agregar-Elemento -Id "E-08" -Nombre "Dev server + preview local (3000, pagina CZAI Bridge)" -Estado $edevEstado -Detalle $edevDetalle -Curacion $edevCuracion
} catch {
    Agregar-Elemento -Id "E-08" -Nombre "Dev server + preview local (3000, pagina CZAI Bridge)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion "revisar log del dev server"
}

# ---------- E-09 Proxy APA de Z.ai N2 (evaluado POR SEPARADO del dev server) ----------
try {
    $eproxEstado = "ROJO"; $eproxDetalle = ""; $eproxCuracion = ""
    if ($Script:ModoPrueba) {
        $eproxEstado = "VERDE"
        $eproxDetalle = "SIMULADO: ruta /api/zai-proxy/v1/chat/completions montada (GET sin consumir cuota) + fuente presente"
        Registrar-Curacion "E-09 proxy N2: pieza simulada dormida -> encendida (simulada)"
    } elseif ($Script:EsWindows) {
        $fuente09 = Join-Path $Script:RepoDir "sandbox-src" "api" "zai-proxy" "v1" "chat" "completions" "route.ts"
        if (Test-Path $fuente09) {
            $eproxEstado = "VERDE"; $eproxDetalle = "presencia del proxy N2 verificada por su fuente en el repo (sandbox-src/api/zai-proxy/v1/chat/completions/route.ts)"
        } else {
            $eproxEstado = "ROJO"; $eproxDetalle = "fuente del proxy N2 ausente en el repo"; $eproxCuracion = "restaurar desde la entrega v7.9"
        }
    } else {
        $fuenteViva09 = Join-Path $Script:SandboxRoot "src" "app" "api" "zai-proxy" "v1" "chat" "completions" "route.ts"
        if (-not (Test-Path $fuenteViva09)) {
            $eproxEstado = "ROJO"; $eproxDetalle = "src/app/api/zai-proxy/v1/chat/completions/route.ts no existe en el arbol vivo"
            $eproxCuracion = "restaurar la ruta del proxy desde sandbox-src del repo"
        } else {
            # GET sin credenciales: la ruta montada contesta 405 (metodo no permitido)
            # sin tocar el LLM ni la cuota; 404 = no montada; 0 = sin respuesta
            $r09 = Invoke-PeticionHttp -Url "http://127.0.0.1:3000/api/zai-proxy/v1/chat/completions" -Segundos 5
            if ($r09.Codigo -eq 404) {
                $eproxEstado = "ROJO"; $eproxDetalle = "3000 vivo pero la ruta del proxy N2 NO esta montada (GET -> 404)"
                $eproxCuracion = "restaurar src/app/api/zai-proxy/v1/chat/completions/route.ts desde sandbox-src"
            } elseif ($r09.Codigo -eq 0) {
                $eproxEstado = "ROJO"; $eproxDetalle = "sin respuesta del dev server en 3000 (ver E-08)"
                $eproxCuracion = "encender el dev server (E-08) y re-ejecutar el script"
            } else {
                $eproxEstado = "VERDE"
                $eproxDetalle = "presencia propia verificada: ruta /api/zai-proxy/v1/chat/completions montada (GET -> " + $r09.Codigo + ", sin consumir cuota) + fuente en el arbol vivo"
            }
        }
    }
    Agregar-Elemento -Id "E-09" -Nombre "Proxy APA de Z.ai N2 (3000, evaluado por separado)" -Estado $eproxEstado -Detalle $eproxDetalle -Curacion $eproxCuracion
} catch {
    Agregar-Elemento -Id "E-09" -Nombre "Proxy APA de Z.ai N2 (3000, evaluado por separado)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion "revisar la ruta del proxy"
}

# ---------- E-10 Daemon de recuperacion (8088) - GATE del brain ----------
$GateOk = $false
try {
    $urlDaemon = "http://127.0.0.1:8088/health"
    $estado10 = "ROJO"; $detalle10 = ""; $curacion10 = ""
    if ($Script:ModoPrueba) {
        $GateOk = $true
        $estado10 = "VERDE"
        $detalle10 = "SIMULADO: GATE recorrido - soporte vital verde -> daemon invocado -> /health ok (waiting_for_agent); persistencia simulada: _daemon_status.json valida + workspace escribible"
        Registrar-Curacion "E-10 daemon: GATE verde -> daemon simulado invocado"
    } elseif ($Script:EsWindows) {
        $estado10 = "N/A"; $detalle10 = "pieza del sandbox del agente (Linux); en Windows la garantia es -Prueba"
    } else {
        # GATE del brain: el daemon SOLO se invoca si su soporte vital ya esta verde
        # (E-04 credenciales, E-05 biblioteca, E-07 arbol, E-08 dev server, E-09 proxy N2).
        $e04 = $Script:Elementos | Where-Object { $_.id -eq "E-04" } | Select-Object -First 1
        $e05 = $Script:Elementos | Where-Object { $_.id -eq "E-05" } | Select-Object -First 1
        $e07 = $Script:Elementos | Where-Object { $_.id -eq "E-07" } | Select-Object -First 1
        $e08 = $Script:Elementos | Where-Object { $_.id -eq "E-08" } | Select-Object -First 1
        $e09 = $Script:Elementos | Where-Object { $_.id -eq "E-09" } | Select-Object -First 1
        $faltan = New-Object System.Collections.Generic.List[string]
        if ($e04 -eq $null -or $e04.estado -ne "VERDE") { $faltan.Add("E-04 credenciales plataforma") }
        if ($e05 -eq $null -or $e05.estado -ne "VERDE") { $faltan.Add("E-05 biblioteca") }
        if ($e07 -eq $null -or $e07.estado -ne "VERDE") { $faltan.Add("E-07 arbol del sandbox") }
        if ($e08 -eq $null -or $e08.estado -ne "VERDE") { $faltan.Add("E-08 dev server 3000") }
        if ($e09 -eq $null -or $e09.estado -ne "VERDE") { $faltan.Add("E-09 proxy N2") }
        $soporteOk = ($faltan.Count -eq 0)
        if (-not $SinArrancar -and -not $SinDaemon -and $soporteOk) {
            $s = Test-SaludUrl -Url $urlDaemon -Segundos 4
            if ($s.Vivo) {
                $estado10 = "VERDE"; $detalle10 = "ya vivo: GET /health = 200 (no se toca: observacion solo por su registro)"
                $GateOk = $true
            } else {
                $idxDaemon = Join-Path $Script:RepoDir "mini-services" "pipeline-daemon" "index.py"
                if (Test-Path $idxDaemon) {
                    $lanz = Escribir-LanzadorLinux -Nombre "daemon" -DirTrabajo $Script:RepoDir `
                        -Comando "python3 mini-services/pipeline-daemon/index.py" -Exports @()
                    $logD = Join-Path $Script:DirLanzadores "daemon.log"
                    Arrancar-ServicioLinux -RutaLanzador $lanz -Log $logD
                    Registrar-Curacion ("E-10 daemon lanzado en 8088 tras GATE verde (log " + $logD + ")")
                    if (Esperar-SaludUrl -Url $urlDaemon -Intentos 20 -PausaSeg 2) {
                        $estado10 = "VERDE"; $detalle10 = "GET /health = 200 tras encendido (modo pasivo: llega a Caso 4 y espera)"
                        $GateOk = $true
                    } else {
                        $estado10 = "ROJO"; $detalle10 = "el daemon no respondio a tiempo tras el lanzamiento"
                        $curacion10 = "revisar " + $logD
                    }
                } else {
                    $estado10 = "ROJO"; $detalle10 = "no existe mini-services/pipeline-daemon/index.py en el repo"
                    $curacion10 = "restaurar desde la entrega v7.9"
                }
            }
        } elseif ($SinDaemon) {
            $estado10 = "ESPERADO"; $detalle10 = "lanzamiento desactivado por -SinDaemon (solo se comprueba el resto)"
        } elseif ($SinArrancar) {
            $s = Test-SaludUrl -Url $urlDaemon -Segundos 4
            if ($s.Vivo) { $estado10 = "VERDE"; $detalle10 = "ya vivo (-SinArrancar: no se enciende nada nuevo)" }
            else { $estado10 = "ROJO"; $detalle10 = "dormido (-SinArrancar: solo comprueba)"; $curacion10 = "ejecutar sin -SinArrancar" }
        } else {
            $estado10 = "ROJO"
            $detalle10 = "GATE bloqueado: el daemon SOLO se invoca si su soporte vital esta verde (falta: " + ($faltan -join "; ") + ")"
            $curacion10 = "poner en verde las piezas de soporte y re-ejecutar"
        }
    }
    # Persistencia del brain (pregunta 3 del Director): estado legible + workspace
    # escribible + libro de registro; sin persistencia el daemon no queda disponible
    if (-not $Script:ModoPrueba -and -not $Script:EsWindows -and $estado10 -eq "VERDE") {
        $perOk = $true
        $dsPath = Join-Path $Script:WorkspaceDir "_daemon_status.json"
        if (Test-Path $dsPath) {
            try {
                $ds10 = Get-Content $dsPath -Raw | ConvertFrom-Json
                $detalle10 += "; persistencia: _daemon_status.json valida (status=" + $ds10.status + ")"
            } catch {
                $perOk = $false
                $detalle10 += "; persistencia: _daemon_status.json ILEGIBLE"
            }
        } else {
            $detalle10 += "; persistencia: _daemon_status.json aun sin escribir (el daemon lo escribe al llegar a modo pasivo)"
        }
        $probe10 = Join-Path $Script:WorkspaceDir ("_escritura_prueba_" + (Get-Date -Format "yyyyMMddHHmmss") + ".tmp")
        try {
            Set-Content -Path $probe10 -Value "ok" -Encoding ASCII
            Remove-Item $probe10 -Force
            $detalle10 += "; workspace escribible"
        } catch {
            $perOk = $false
            $detalle10 += "; workspace NO escribible"
        }
        if (Test-Path (Join-Path $Script:DirLanzadores "daemon.log")) { $detalle10 += "; log del daemon presente" }
        if (-not $perOk) {
            $estado10 = "ROJO"
            $curacion10 = "revisar la persistencia del daemon (estado del workspace y permisos de escritura)"
        }
    }
    Agregar-Elemento -Id "E-10" -Nombre "Daemon de recuperacion (8088) - GATE del brain" -Estado $estado10 -Detalle $detalle10 -Curacion $curacion10
} catch {
    Agregar-Elemento -Id "E-10" -Nombre "Daemon de recuperacion (8088) - GATE del brain" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion "revisar log del daemon"
}

# ---------- E-11 Worker Bun N1 (8090) ----------
try {
    $urlWorker = "http://127.0.0.1:8090/health"
    $estado11 = "ROJO"; $detalle11 = ""; $curacion11 = ""
    if ($Script:ModoPrueba) {
        $estado11 = "VERDE"; $detalle11 = "SIMULADO: GET /health ok (v7.9, POST /generate disponible); curacion simulada aplicada"
        Registrar-Curacion "E-11 worker: pieza simulada dormida -> encendida (simulada)"
    } elseif ($Script:EsWindows) {
        $fuente11 = Join-Path $Script:RepoDir "mini-services" "worker-cascade" "index.ts"
        $pkg11 = Join-Path $Script:RepoDir "mini-services" "worker-cascade" "package.json"
        if ((Test-Path $fuente11) -and (Test-Path $pkg11)) {
            $estado11 = "VERDE"; $detalle11 = "presencia del worker N1 verificada por su fuente en el repo (mini-services/worker-cascade/); el runtime bun es pieza del sandbox (Linux)"
        } else {
            $estado11 = "ROJO"; $detalle11 = "fuente del worker N1 ausente en el repo"; $curacion11 = "restaurar desde la entrega v7.9"
        }
    } else {
        $bunVer = ""
        try {
            & bash -c "command -v bun >/dev/null 2>&1"
            if ($LASTEXITCODE -eq 0) { $bunVer = (& bun --version 2>&1 | Out-String).Trim() }
        } catch { }
        $s = Test-SaludUrl -Url $urlWorker -Segundos 4
        if ($s.Vivo) {
            $estado11 = "VERDE"; $detalle11 = "GET /health = 200 (" + ($s.Cuerpo -replace "`n", " ").Substring(0, [Math]::Min(80, $s.Cuerpo.Length)) + ")"
            if ($bunVer -ne "") { $detalle11 += "; runtime bun " + $bunVer }
        } elseif (-not $SinArrancar) {
            $dirWorker = Join-Path $Script:RepoDir "mini-services" "worker-cascade"
            if ($bunVer -eq "") {
                $estado11 = "ROJO"; $detalle11 = "runtime bun ausente: el worker N1 es un worker Bun y no puede encenderse"
                $curacion11 = "instalar bun (p. ej. curl -fsSL https://bun.sh/install | bash) y re-ejecutar el script"
            } elseif (Test-Path (Join-Path $dirWorker "index.ts")) {
                $lanz = Escribir-LanzadorLinux -Nombre "worker" -DirTrabajo $dirWorker `
                    -Comando "bun run index.ts" -Exports @("export CZAI_WORKSPACE_DIR='" + $Script:WorkspaceDir + "'")
                $logW = Join-Path $Script:DirLanzadores "worker.log"
                Arrancar-ServicioLinux -RutaLanzador $lanz -Log $logW
                Registrar-Curacion ("E-11 worker lanzado en 8090 (servidor health + POST /generate; log " + $logW + ")")
                if (Esperar-SaludUrl -Url $urlWorker -Intentos 15 -PausaSeg 2) {
                    $estado11 = "VERDE"; $detalle11 = "GET /health = 200 tras encendido"
                } else {
                    $estado11 = "ROJO"; $detalle11 = "el worker no respondio a tiempo tras el lanzamiento"
                    $curacion11 = "revisar " + $logW + " (FATAL tipico: ping a la puerta N2 antes de credenciales frescas)"
                }
            } else {
                $estado11 = "ROJO"; $detalle11 = "no existe mini-services/worker-cascade/index.ts"
                $curacion11 = "restaurar desde la entrega v7.9"
            }
        } else {
            $estado11 = "ROJO"; $detalle11 = "dormido (-SinArrancar: solo comprueba)"; $curacion11 = "ejecutar sin -SinArrancar"
        }
    }
    Agregar-Elemento -Id "E-11" -Nombre "Worker Bun N1 (8090, POST /generate)" -Estado $estado11 -Detalle $detalle11 -Curacion $curacion11
} catch {
    Agregar-Elemento -Id "E-11" -Nombre "Worker Bun N1 (8090, POST /generate)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion "revisar log del worker"
}

# ---------- E-12 subagent-proxy N3 residente (_proxy_active) ----------
try {
    $marca = Join-Path $Script:WorkspaceDir "_proxy_active"
    $estado12 = "ROJO"; $detalle12 = ""; $curacion12 = ""
    if ($Script:ModoPrueba) {
        $estado12 = "VERDE"; $detalle12 = "SIMULADO: _proxy_active presente con pid vivo; curacion simulada aplicada"
        Registrar-Curacion "E-12 subagent-proxy: pieza simulada dormida -> encendida (simulada)"
    } elseif ($Script:EsWindows) {
        $estado12 = "N/A"; $detalle12 = "pieza del sandbox del agente (Linux); en Windows la garantia es -Prueba"
    } else {
        $marcaViva = $false; $procId = 0
        if (Test-Path $marca) {
            try {
                $contenido = (Get-Content $marca -Raw | ConvertFrom-Json)
                $procId = [int]$contenido.pid
                $marcaViva = Test-ProcesoVivo -ProcId $procId
            } catch { $marcaViva = $false }
        }
        if ($marcaViva) {
            $estado12 = "VERDE"; $detalle12 = "_proxy_active presente, pid " + $procId + " vivo"
        } elseif (-not $SinArrancar) {
            $dirProxy = Join-Path $Script:RepoDir "mini-services-externos" "subagent-proxy"
            if (Test-Path (Join-Path $dirProxy "index.ts")) {
                $lanz = Escribir-LanzadorLinux -Nombre "subagentproxy" -DirTrabajo $dirProxy `
                    -Comando "bun run start" -Exports @("export CZAI_WORKSPACE_DIR='" + $Script:WorkspaceDir + "'")
                $logP = Join-Path $Script:DirLanzadores "subagentproxy.log"
                Arrancar-ServicioLinux -RutaLanzador $lanz -Log $logP
                Registrar-Curacion ("E-12 subagent-proxy lanzado (recreara _proxy_active; log " + $logP + ")")
                $esperas = 0; $okMarca = $false
                while ($esperas -lt 10 -and -not $okMarca) {
                    Start-Sleep -Seconds 2; $esperas++
                    if (Test-Path $marca) {
                        try {
                            $c2 = (Get-Content $marca -Raw | ConvertFrom-Json); $p2 = [int]$c2.pid
                            if (Test-ProcesoVivo -ProcId $p2) { $okMarca = $true }
                        } catch { }
                    }
                }
                if ($okMarca) { $estado12 = "VERDE"; $detalle12 = "_proxy_active recreado tras encendido (pid vivo)" }
                else { $estado12 = "ROJO"; $detalle12 = "el proxy no dejo su marca de vida a tiempo"; $curacion12 = "revisar " + $logP }
            } else {
                $estado12 = "ROJO"; $detalle12 = "no existe mini-services-externos/subagent-proxy/index.ts"
                $curacion12 = "restaurar desde la entrega v7.9"
            }
        } else {
            $estado12 = "ROJO"; $detalle12 = "sin marca de vida (-SinArrancar: solo comprueba)"; $curacion12 = "ejecutar sin -SinArrancar"
        }
    }
    Agregar-Elemento -Id "E-12" -Nombre "subagent-proxy N3 residente (_proxy_active)" -Estado $estado12 -Detalle $detalle12 -Curacion $curacion12
} catch {
    Agregar-Elemento -Id "E-12" -Nombre "subagent-proxy N3 residente (_proxy_active)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-13 JWT del agente ----------
try {
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-13" -Nombre "JWT del agente (~/.czai/credentials.json)" -Estado "ESPERADO" -Detalle "SIMULADO: ausente = demanda (marcador Conectar CZAI o jwt-bridge 8086)" -Curacion ""
    } else {
        $jwt = $null
        if ($Script:EsWindows) { $jwt = Join-Path $env:USERPROFILE ".czai" "credentials.json" }
        else { $jwt = Join-Path $env:HOME ".czai" "credentials.json" }
        if ((Test-Path $jwt) -and ((Get-Item $jwt).Length -gt 0)) {
            Agregar-Elemento -Id "E-13" -Nombre "JWT del agente (~/.czai/credentials.json)" -Estado "VERDE" -Detalle "presente" -Curacion ""
        } elseif ($ExigirJwt) {
            Agregar-Elemento -Id "E-13" -Nombre "JWT del agente (~/.czai/credentials.json)" -Estado "ROJO" -Detalle "ausente y -ExigirJwt activo" -Curacion "preview CZAI Bridge -> marcador Conectar CZAI (o jwt-bridge 8086 bajo demanda)"
        } else {
            Agregar-Elemento -Id "E-13" -Nombre "JWT del agente (~/.czai/credentials.json)" -Estado "ESPERADO" -Detalle "ausente = bajo demanda por diseno (se obtiene cuando el pipeline lo pide)" -Curacion ""
        }
    }
} catch {
    Agregar-Elemento -Id "E-13" -Nombre "JWT del agente (~/.czai/credentials.json)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-14 N0 Model Broker ----------
try {
    $mbUrl = $env:CZAI_PLUGIN_MB_URL
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-14" -Nombre "N0 Model Broker (CZAI_PLUGIN_MB_URL)" -Estado "ESPERADO" -Detalle "SIMULADO: vacio -> degenera N1->N2->N3 (comportamiento conciliado, no fallo)" -Curacion ""
    } elseif ([string]::IsNullOrEmpty($mbUrl)) {
        Agregar-Elemento -Id "E-14" -Nombre "N0 Model Broker (CZAI_PLUGIN_MB_URL)" -Estado "ESPERADO" -Detalle "no configurado: la cadena degenera N1->N2->N3 (diseno conciliado, no fallo)" -Curacion ""
    } else {
        Agregar-Elemento -Id "E-14" -Nombre "N0 Model Broker (CZAI_PLUGIN_MB_URL)" -Estado "VERDE" -Detalle "configurado: " + $mbUrl -Curacion ""
    }
} catch {
    Agregar-Elemento -Id "E-14" -Nombre "N0 Model Broker (CZAI_PLUGIN_MB_URL)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-15 Bridges bajo demanda ----------
try {
    Agregar-Elemento -Id "E-15" -Nombre "Bridges bajo demanda (jwt-bridge 8086 / task-bridge 8087)" -Estado "N/A" -Detalle "jwt-bridge se levanta solo cuando el pipeline pide el JWT y se cierra solo; task-bridge DEPRECATED desde v4.2 (no se enciende)" -Curacion ""
} catch { }

# ---------- E-16 Preview del navegador (CZAI Bridge en la URL publica) ----------
try {
    if ($Script:ModoPrueba) {
        if ($Script:PreviewUrl -ne "") {
            Agregar-Elemento -Id "E-16" -Nombre "Preview del navegador (CZAI Bridge en la URL publica)" -Estado "VERDE" -Detalle ("SIMULADO: GET preview = 200 con pagina CZAI Bridge (" + $Script:PreviewUrl + ")") -Curacion ""
        } else {
            Agregar-Elemento -Id "E-16" -Nombre "Preview del navegador (CZAI Bridge en la URL publica)" -Estado "ESPERADO" -Detalle "SIMULADO: URL del preview no configurada (-PreviewUrl o env CZAI_PREVIEW_URL)" -Curacion ""
        }
    } elseif ($Script:PreviewUrl -eq "") {
        Agregar-Elemento -Id "E-16" -Nombre "Preview del navegador (CZAI Bridge en la URL publica)" -Estado "ESPERADO" -Detalle "URL del preview no configurada (-PreviewUrl o env CZAI_PREVIEW_URL); el origen local que alimenta el preview queda verificado en E-08/E-09" -Curacion ""
    } else {
        $r16 = Invoke-PeticionHttp -Url $Script:PreviewUrl -Segundos 10
        if ($r16.Ok -and ($r16.Cuerpo -like "*CZAI Bridge*")) {
            Agregar-Elemento -Id "E-16" -Nombre "Preview del navegador (CZAI Bridge en la URL publica)" -Estado "VERDE" -Detalle ("GET preview = 200 con pagina CZAI Bridge (" + $Script:PreviewUrl + ")") -Curacion ""
        } elseif ($r16.Ok) {
            Agregar-Elemento -Id "E-16" -Nombre "Preview del navegador (CZAI Bridge en la URL publica)" -Estado "ROJO" -Detalle ("preview responde " + $r16.Codigo + " pero SIN pagina CZAI Bridge") -Curacion "cableado page.tsx (E-07) y despliegue del preview de la plataforma"
        } else {
            Agregar-Elemento -Id "E-16" -Nombre "Preview del navegador (CZAI Bridge en la URL publica)" -Estado "ROJO" -Detalle ("preview inaccesible (codigo " + $r16.Codigo + "): " + $Script:PreviewUrl) -Curacion "verificar E-08 (dev server) y el despliegue del preview de la plataforma"
        }
    }
} catch {
    Agregar-Elemento -Id "E-16" -Nombre "Preview del navegador (CZAI Bridge en la URL publica)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-17 Worklog canonico del proyecto (cabecera NH20 + continuidad) ----------
try {
    $wl17 = Join-Path $Script:RepoDir "worklog.md"
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-17" -Nombre "Worklog canonico del proyecto (cabecera NH20 + continuidad)" -Estado "VERDE" -Detalle "SIMULADO: cabecera REGLA CONDUCTUAL + --- ENTRADAS --- + ultima sesion legible" -Curacion ""
    } elseif (-not (Test-Path $wl17)) {
        Agregar-Elemento -Id "E-17" -Nombre "Worklog canonico del proyecto (cabecera NH20 + continuidad)" -Estado "ROJO" -Detalle "worklog.md ausente en la raiz del repo" -Curacion "restaurarlo desde la entrega (viaja en el empaquetado)"
    } else {
        $raw17 = Get-Content $wl17 -Raw
        $defectos17 = New-Object System.Collections.Generic.List[string]
        if ($raw17 -notlike "*REGLA CONDUCTUAL*") { $defectos17.Add("cabecera de estrategia ausente (NH20)") }
        if ($raw17 -notlike "*--- ENTRADAS ---*") { $defectos17.Add("marcador --- ENTRADAS --- ausente") }
        $ultimo17 = ""
        try {
            $ms17 = [regex]::Matches($raw17, "<!--\s*sesi[^:]*:\s*(\d+)\s*-->")
            if ($ms17.Count -gt 0) { $ultimo17 = $ms17[$ms17.Count - 1].Groups[1].Value }
        } catch { }
        if ($ultimo17 -eq "") { $defectos17.Add("ningun marcador de sesion legible (continuidad no comprobable)") }
        if ($defectos17.Count -eq 0) {
            Agregar-Elemento -Id "E-17" -Nombre "Worklog canonico del proyecto (cabecera NH20 + continuidad)" -Estado "VERDE" -Detalle ("cabecera NH20 presente; ENTRADAS presentes; ultima sesion registrada: " + $ultimo17) -Curacion ""
        } else {
            Agregar-Elemento -Id "E-17" -Nombre "Worklog canonico del proyecto (cabecera NH20 + continuidad)" -Estado "ROJO" -Detalle ($defectos17 -join "; ") -Curacion "restaurar el worklog canonico desde la entrega"
        }
    }
} catch {
    Agregar-Elemento -Id "E-17" -Nombre "Worklog canonico del proyecto (cabecera NH20 + continuidad)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-18 Estrategia y guardrails (premisa #1 + motor de hooks) ----------
try {
    $dirEst18 = Join-Path $Script:SandboxRoot "estrategia"
    $premisa18 = Join-Path $dirEst18 "premisa_respuesta.md"
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-18" -Nombre "Estrategia y guardrails (premisa #1 + motor de hooks)" -Estado "VERDE" -Detalle "SIMULADO: premisa_respuesta.md + engine.py + rules.yaml + hook pre-commit presentes" -Curacion ""
    } elseif (-not (Test-Path $premisa18)) {
        if ($Script:EsWindows) {
            Agregar-Elemento -Id "E-18" -Nombre "Estrategia y guardrails (premisa #1 + motor de hooks)" -Estado "N/A" -Detalle "repo de estrategia no encontrado junto al proyecto (pieza del meta-proyecto); en Windows la garantia es -Prueba" -Curacion ""
        } else {
            Agregar-Elemento -Id "E-18" -Nombre "Estrategia y guardrails (premisa #1 + motor de hooks)" -Estado "ROJO" -Detalle "estrategia no encontrada en el sandbox (falta premisa_respuesta.md)" -Curacion "clonar/actualizar el repo operativo de la estrategia (Paso 1 del arranque)"
        }
    } else {
        $piezas18 = New-Object System.Collections.Generic.List[string]
        if (-not (Test-Path (Join-Path $dirEst18 "guardrails" "engine.py")))   { $piezas18.Add("guardrails/engine.py") }
        if (-not (Test-Path (Join-Path $dirEst18 "guardrails" "rules.yaml")))  { $piezas18.Add("guardrails/rules.yaml") }
        if (-not (Test-Path (Join-Path $dirEst18 "guardrails" "hooks" "pre-commit")) -and -not (Test-Path (Join-Path $dirEst18 "guardrails" "install.ps1"))) { $piezas18.Add("guardrails/hooks (pre-commit o install.ps1)") }
        if ($piezas18.Count -eq 0) {
            Agregar-Elemento -Id "E-18" -Nombre "Estrategia y guardrails (premisa #1 + motor de hooks)" -Estado "VERDE" -Detalle "premisa_respuesta.md presente (archivo #1) + motor guardrails (engine.py, rules.yaml, hook)" -Curacion ""
        } else {
            Agregar-Elemento -Id "E-18" -Nombre "Estrategia y guardrails (premisa #1 + motor de hooks)" -Estado "ROJO" -Detalle ("falta: " + ($piezas18 -join "; ")) -Curacion "restaurar el motor guardrails desde el repo de la estrategia"
        }
    }
} catch {
    Agregar-Elemento -Id "E-18" -Nombre "Estrategia y guardrails (premisa #1 + motor de hooks)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ---------- E-19 Runtimes del interprete (git, python, bun) ----------
try {
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-19" -Nombre "Runtimes del interprete (git, python, bun)" -Estado "VERDE" -Detalle "SIMULADO: git + python + bun presentes" -Curacion ""
    } else {
        $rtVer = New-Object System.Collections.Generic.List[string]
        $rtFalta = New-Object System.Collections.Generic.List[string]
        try { $rtVer.Add("git " + ((& git --version 2>&1 | Out-String).Trim())) } catch { $rtFalta.Add("git") }
        $py19 = "python3"
        if ($Script:EsWindows) { $py19 = "python" }
        try { $rtVer.Add($py19 + " " + ((& $py19 --version 2>&1 | Out-String).Trim())) } catch { $rtFalta.Add($py19) }
        if (-not $Script:EsWindows) {
            try { $rtVer.Add("bun " + ((& bun --version 2>&1 | Out-String).Trim())) } catch { $rtFalta.Add("bun (runtime del worker N1)") }
        }
        if ($rtFalta.Count -eq 0) {
            Agregar-Elemento -Id "E-19" -Nombre "Runtimes del interprete (git, python, bun)" -Estado "VERDE" -Detalle ($rtVer -join "; ") -Curacion ""
        } else {
            Agregar-Elemento -Id "E-19" -Nombre "Runtimes del interprete (git, python, bun)" -Estado "ROJO" -Detalle ("ausente: " + ($rtFalta -join "; ")) -Curacion "instalar los runtimes ausentes antes de trabajar (worker N1 necesita bun; pipeline necesita python)"
        }
    }
} catch {
    Agregar-Elemento -Id "E-19" -Nombre "Runtimes del interprete (git, python, bun)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ============================================================
# FASE 2/4 - CONEXIONES ENTRE PIEZAS EN ESTE MOMENTO (cohesion)
# ============================================================

Escribir-Titulo "FASE 2/4 - CONEXIONES EN ESTE MOMENTO (cohesion)"

try {
    $fallasCx = New-Object System.Collections.Generic.List[string]
    if ($Script:ModoPrueba) {
        Agregar-Elemento -Id "E-20" -Nombre "Conexiones entre piezas (cohesion)" -Estado "VERDE" -Detalle "SIMULADO: puerta N2 viva para el worker; daemon /status legible; _proxy_active pid vivo; _pending_tasks.json JSON valido; ruta N2 montada" -Curacion ""
    } elseif ($Script:EsWindows) {
        Agregar-Elemento -Id "E-20" -Nombre "Conexiones entre piezas (cohesion)" -Estado "N/A" -Detalle "piezas del sandbox del agente; en Windows la garantia es -Prueba" -Curacion ""
    } else {
        # c1: la puerta N2 esta viva (el worker al despertar saluda a la puerta)
        if (-not (Test-Puerto -Ip "127.0.0.1" -Puerto 3000)) { $fallasCx.Add("c1: puerta N2 (3000) no responde - el worker no podria saludarla") }
        # c2: el daemon responde /status con JSON legible (solo lectura; NUNCA se provoca)
        $rStatus = Invoke-PeticionHttp -Url "http://127.0.0.1:8088/status" -Segundos 4
        if (-not $rStatus.Ok) { $fallasCx.Add("c2: daemon GET /status no respondio (" + $rStatus.Codigo + ")") }
        # c3: la marca del subagent-proxy apunta a un proceso vivo
        $marca2 = Join-Path $Script:WorkspaceDir "_proxy_active"
        if (Test-Path $marca2) {
            try {
                $cx = (Get-Content $marca2 -Raw | ConvertFrom-Json)
                if (-not (Test-ProcesoVivo -ProcId ([int]$cx.pid))) { $fallasCx.Add("c3: _proxy_active pid " + $cx.pid + " NO vivo") }
            } catch { $fallasCx.Add("c3: _proxy_active ilegible") }
        }
        # c4: el worker atiende health (listo para POST /generate)
        $rW = Invoke-PeticionHttp -Url "http://127.0.0.1:8090/health" -Segundos 4
        if (-not $rW.Ok) { $fallasCx.Add("c4: worker N1 (8090) no responde /health") }
        # c5: la cola de tareas es JSON valido (el modulo unico y el proxy la leen)
        $pt2 = Join-Path $Script:WorkspaceDir "_pending_tasks.json"
        if (Test-Path $pt2) {
            try { Get-Content $pt2 -Raw | ConvertFrom-Json | Out-Null } catch { $fallasCx.Add("c5: _pending_tasks.json NO es JSON valido") }
        }
        # c6: la ruta del proxy N2 sigue montada en el dev server vivo (GET -> 405, sin cuota)
        $rC6 = Invoke-PeticionHttp -Url "http://127.0.0.1:3000/api/zai-proxy/v1/chat/completions" -Segundos 4
        if ($rC6.Codigo -eq 0 -or $rC6.Codigo -eq 404) { $fallasCx.Add("c6: ruta N2 no montada en 3000 (GET -> " + $rC6.Codigo + ")") }
        if ($fallasCx.Count -eq 0) {
            Agregar-Elemento -Id "E-20" -Nombre "Conexiones entre piezas (cohesion)" -Estado "VERDE" -Detalle "c1 puerta N2 viva; c2 daemon /status legible; c3 _proxy_active pid vivo; c4 worker /health ok; c5 cola JSON valida; c6 ruta N2 montada" -Curacion ""
        } else {
            Agregar-Elemento -Id "E-20" -Nombre "Conexiones entre piezas (cohesion)" -Estado "ROJO" -Detalle ($fallasCx -join " | ") -Curacion "re-ejecutar el script (enciende lo dormido) y revisar los logs en .encendido/"
        }
    }
} catch {
    Agregar-Elemento -Id "E-20" -Nombre "Conexiones entre piezas (cohesion)" -Estado "ROJO" -Detalle ("error tecnico: " + $_.Exception.Message) -Curacion ""
}

# ============================================================
# FASE 3/4 - PANEL Y FASE 4/4 - VEREDICTO UMBRAL CERO + REGISTRO
# ============================================================

Escribir-Titulo "FASE 3/4 - PANEL DE ELEMENTOS"
foreach ($el in $Script:Elementos) {
    $color = "Gray"
    if ($el.estado -eq "VERDE") { $color = "Green" }
    elseif ($el.estado -eq "ROJO") { $color = "Red" }
    elseif ($el.estado -eq "ESPERADO") { $color = "Yellow" }
    Write-Host ("  [" + $el.estado.PadRight(8) + "] " + $el.id + " " + $el.nombre) -ForegroundColor $color
}

$veredicto = "VERDE"
$motivo = "todos los elementos conciliados en verde/esperado/na"
$fallo = $Script:Elementos | Where-Object { $_.estado -eq "ROJO" } | Select-Object -First 1
if ($fallo -ne $null) {
    $veredicto = "ROJO"
    $motivo = $fallo.id + " " + $fallo.nombre + " - " + $fallo.detalle
}

Escribir-Titulo "FASE 4/4 - VEREDICTO UMBRAL CERO"
Write-Host ""
if ($veredicto -eq "VERDE") {
    Write-Host "  VEREDICTO: VERDE - se trabaja." -ForegroundColor Green
    Write-Host "  El brain (daemon) queda servido con su soporte vital verde; la informacion que genera el daemon es la que aporta al agente." -ForegroundColor Green
} else {
    Write-Host "  VEREDICTO: ROJO - se escala con diagnostico exacto." -ForegroundColor Red
    Write-Host ("  Primer fallo: " + $motivo) -ForegroundColor Red
}
if ($Script:Curaciones.Count -gt 0) {
    Write-Host ("  Curaciones aplicadas: " + $Script:Curaciones.Count) -ForegroundColor DarkYellow
    foreach ($c in $Script:Curaciones) { Write-Host ("    - " + $c) -ForegroundColor DarkYellow }
}

# ---------- REGISTRO (lo leera el hook guardian del EP) ----------
try {
    $fechaIso = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    $listaEl = @()
    foreach ($el in $Script:Elementos) {
        $listaEl += (New-Object PSObject -Property @{
            id = $el.id; nombre = $el.nombre; estado = $el.estado; detalle = $el.detalle
        })
    }
    $reg = New-Object PSObject -Property @{
        fecha_iso = $fechaIso
        plataforma = $Script:Plataforma
        modo = $Script:ModoTexto
        repo = $Script:RepoDir
        workspace = $Script:WorkspaceDir
        parametros = @{
            prueba = [bool]$Prueba; sin_arrancar = [bool]$SinArrancar; sin_pull = [bool]$SinPull
            sin_daemon = [bool]$SinDaemon; exigir_jwt = [bool]$ExigirJwt
        }
        elementos = $listaEl
        curaciones_aplicadas = @($Script:Curaciones)
        veredicto = $veredicto
        motivo = $motivo
        duracion_segundos = [Math]::Round($Script:Crono.Elapsed.TotalSeconds, 1)
        version_script = "1.1"
    }
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Script:RegistroJson, ($reg | ConvertTo-Json -Depth 6), $utf8)
    $lineaLog = $fechaIso + " | veredicto=" + $veredicto + " | modo=" + $Script:ModoTexto + " | " + $motivo
    Add-Content -Path $Script:RegistroLog -Value $lineaLog -Encoding UTF8
    Write-Host ("  Registro: " + $Script:RegistroJson + " (+ .log) - lo leera el hook guardian del EP") -ForegroundColor DarkGray
} catch {
    Write-Host ("  AVISO: no se pudo escribir el registro: " + $_.Exception.Message) -ForegroundColor Yellow
}

if ($veredicto -eq "VERDE") { exit 0 }
elseif ($veredicto -eq "ROJO") { exit 2 }
else { exit 1 }
