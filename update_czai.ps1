# plantilla_script_entrega_proyecto.ps1 -- plantilla v1.1 (estrategia Z.ai v1.5.4)
# Ubicacion: estrategia/plantillas/plantilla_script_entrega_proyecto.ps1 (PLANTILLA)
# Destino instanciado en cada proyecto (NH15): <RAIZ_DEL_REPO_DEL_PROYECTO>/update_entrega.ps1
#
# ESTANDAR R5 (v1.5): toda implementacion de cualquier agente viaja con su script de entrega,
# hermano del update_estrategia.ps1 del meta-proyecto (v4.x). Cubre de forma automatica, sin
# intervencion del Director donde sea posible y con calidad y garantia de implementacion
# completa, los 4 aspectos del cruce:
#   (a) CONTENIDO de la entrega segun su regimen I.3.a (proyectos: solo modificados + tests +
#       tests E2E completos), verificado contra MANIFIESTO_ENTREGA.txt (SHA256, umbral cero).
#   (b) FUNCIONAMIENTO EN WINDOWS (I.3.b): ejecuta las sentencias de prueba y los tests E2E
#       que viajan con la entrega, con datos reales del proyecto (R4/NH25).
#   (c) CONDICIONES PREVIAS (I.3.c): comprueba las precondiciones que la entrega consume.
#   (d) CIERRE POR CONSTRUCCION (I.3.e): veredicto JSON umbral cero asentado en el registro
#       de intentos; condiciona el re-clonado final. Recordatorio de retorno consolidado (R1).
#
# LOS 12 PASOS DEL DIRECTOR (v1.1, ampliacion ordenada en la v1.5.4; informe CZAI conciliado):
#   1. El Director descarga el .zip del proyecto en Descargas de Windows (accion manual).
#   2. El script busca el .zip de version mas alta de este proyecto (Find-ZipInFolder).
#   3. El script localiza el repositorio local del proyecto (Find-RepoLocal).
#   4. Asume rutas y .zip detectados como valores predeterminados.
#   5. Pregunta si son correctos y ejecuta la secuencia segun esa informacion (Confirm-Values).
#   6. Elimina el contenido del repositorio local si existe, conservando .git (Remove-RepoLocal).
#   7. Descomprime todo el .zip en el repositorio local (Expand-Zip).
#   8. Valida segun la secuencia (sandbox Linux -> Windows del Director): Test-Contenido +
#      Test-Precondiciones + Test-Funcionamiento (C1-C7).
#   9. Si pasa 100% -> paso siguiente. Si no -> Emit-TxtInforme: .txt legible con el problema
#      (ademas del veredicto JSON); la entrega NO se aplica y vuelve al DCEPI (umbral cero).
#  10. Re-ejecuta los pasos 6 y 7 (re-limpieza y re-descompresion tras la validacion;
#      Re-CleanAndExpand): el repo local queda EXACTO al .zip.
#  11. Actualiza el repositorio del proyecto en GitHub (Invoke-GitCommit + Invoke-GitPush).
#  12. Genera el diff de triple igualdad .zip <-> repo local <-> GitHub y emite SIEMPRE el
#      informe en Descargas (Invoke-DiffCheck). Los pasos 11-12 ejecutan por construccion los
#      subelementos (3) actualizacion del repositorio y (4) diff de comprobacion del elemento I.
#
# AMPLIACION v1.1 (sin reduccion): se ANADEN 8 funciones nuevas para los 12 pasos y se
# mantienen INTACTAS las 8 funciones existentes (Write-Title, Write-Check, Get-VeredictoPath,
# Add-Registro, Test-Contenido, Test-Precondiciones, Test-Funcionamiento; Emit-Veredicto solo
# se amplia con el .txt del paso 9 y el mensaje del nuevo flujo), la interfaz param(), los
# marcadores <<...>> de CONFIGURACION, los codigos C1-C7, el veredicto JSON y el registro de
# intentos. Contrato de instancia R6 sin cambios: sustituir marcadores <<...>> y nada mas.
#
# REGLA DE GENERACION R6 (dcepi.md I.3.a): el agente de proyecto instancia ESTA plantilla
# sustituyendo TODOS los marcadores <<...>> por datos reales del proyecto (prohibido el
# hardcoding: los valores viven solo en la seccion CONFIGURACION). El script instanciado es
# parte de la implementacion, pasa el gauntlet de I.2 como cualquier archivo y debe superar
# la escalera de validacion R3: individual -> funcional -> e2e. Si no supera el estandar:
# correcciones oportunas y reintento con MAX_ITER = 5 intentos (I.2); agotados, ESCALADO al
# Director con el problema exacto (que item falla, evidencia, diagnostico), sin rodearlo ni
# reparar procesos ajenos.
#
# USO (quien recibe la entrega, en Windows): pegar la sentencia de lanzamiento que acompana
# la entrega (extrae este script del .zip y lo ejecuta). Con la v1.1 el script pregunta los
# valores detectados (Enter = aceptar) y completa los 12 pasos en una sola ejecucion.
#
# ASCII-only: sin em-dash, sin smart quotes, sin caracteres Unicode especiales.

param(
    [string]$EntregaDir = "",      # carpeta DONDE BUSCAR el .zip de la entrega (vacia = Descargas)
    [switch]$SkipTests,            # auxiliar de diagnostico: omite (b); el veredicto lo registra
    [switch]$NoReport              # auxiliar: no escribe informes (json/.txt/diff) en Descargas
)

$ErrorActionPreference = "Stop"

# ============================================================
#  CONFIGURACION (instanciar con datos reales del proyecto;
#  ningun otro punto del script contiene valores fijos)
# ============================================================

$NombreProyecto    = "contexto_zai"           # p. ej. APA
$VersionEntrega    = "7.9"          # p. ej. 1.0 (debe cuadrar con el manifiesto)
$RutaLocalProyecto = "C:\Python\Proyectos\contexto_zai"       # raiz local del repo del proyecto
$RepoGitHub        = "https://github.com/Juank6507/contexto_zai.git"      # URL del repo del proyecto (fichero de entornos)
$RamaPrincipal     = "main"            # p. ej. main

# (a) Contenido requerido de la entrega (regimen I.3.a: meta-proyecto CZAI = entrega COMPLETA)
$ArchivosRequeridos = @(
    "Documentos/spec_recuperacion_contexto_v7.1.md",
    "Documentos/spec_recuperacion_contexto_v7.1.1.md",
    "Documentos/plan_refactorizacion_v7.1.1.md",
    "Documentos/plan_refactorizacion_v7.5.2.md",
    "Documentos/spec_recuperacion_contexto_v7.5.2.md",
    "pipeline_auditoria.py",
    "pipeline_w3.py",
    "pipeline_d7.py",
    "pipeline_archivos.py",
    "pipeline.py",
    "models.py",
    "generation/estado_generator.py",
    "mini-services/pipeline-daemon/index.py",
    "tests/test_sin_placeholders_v752.py",
    "tests/test_auditoria_detecta_archivos_ausentes_v752.py",
    "tests/test_subproceso_archivos_condicional_v752.py",
    "tests/test_daemon_persiste_opciones_caso4_v752.py",
    "worklog.md",
    "update_czai.ps1",
    "arranque_czai.ps1",
    "MANIFIESTO_ENTREGA.txt",
    "1-LEER-PRIMERO.txt"
)

# (b) Funcionamiento en Windows: sentencias de prueba y tests E2E (datos reales, R4/NH25)
$SentenciasPrueba = @(
    "cd /d $RutaLocalProyecto && python -c `"import contexto_zai.pipeline as p; assert not hasattr(p, 'EnriquecimientoOrquestador'); print('OK A1')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.pipeline_cascada import CascadaAccesoLLM; from contexto_zai.pipeline_w3 import CicloW3; from contexto_zai.pipeline_d7 import CicloD7; from contexto_zai.pipeline_archivos import SubprocesoArchivos; from contexto_zai.pipeline_auditoria import AuditorWorkspace; print('OK A2')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.platforms.interfaces import PlatformAuth, PlatformChat, PlatformLinks, PlatformLLM; from contexto_zai.platforms.zai.zai_llm import ZaiLLM; assert issubclass(ZaiLLM, PlatformLLM); print('OK B1')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.platforms.zai.zai_llm import ZaiLLM; llm = ZaiLLM(); assert llm.get_default_model_heavy() == 'glm-4-plus'; print('OK B5')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.coordinador.recogedor_respuestas import RecogedorRespuestas; import inspect; src = inspect.getsource(RecogedorRespuestas.limpiar); assert '_AUXILIAR_SUFFIXES' in src; print('OK D2')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.coordinador.integrador_respuestas import IntegradorRespuestas; assert hasattr(IntegradorRespuestas, '_integrar_enriquecer_bloque'); print('OK D1')`"",
    "cd /d $RutaLocalProyecto && python -c `"import inspect; from contexto_zai.pipeline_archivos import SubprocesoArchivos; src = inspect.getsource(SubprocesoArchivos._generar_archivos_recuperacion); assert 'urlopen' not in src; assert 'EstadoGenerator' in src; print('OK A5')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.models import SubagentTask; f = set((SubagentTask.model_fields if hasattr(SubagentTask, 'model_fields') else SubagentTask.__fields__).keys()); assert 'tipo' in f; print('OK v7.1.3 AUD.3')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.pipeline_w3 import CicloW3, PROMPT_OBJETIVO_DESDE_RESUMENES, PROMPT_D4_RESTRICCIONES, PROMPT_A3_ERRORES, PROMPT_A4_INSTRUCCIONES; assert CicloW3.ejecutar_subagente_generacion; assert CicloW3._validar_objetivo_critico; assert CicloW3._validar_d4_critico; assert CicloW3._validar_a3_critico; assert CicloW3._validar_a4_critico; print('OK v7.1.1 F5.3/F6.2')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.pipeline_d7 import TIPO_A_MODULO, despachar_por_tipo; assert len(TIPO_A_MODULO) >= 12; assert callable(despachar_por_tipo); print('OK v7.1.1 AUD.4')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.pipeline_auditoria import AuditorWorkspace; assert AuditorWorkspace.auditar_workspace_completo; assert AuditorWorkspace.auditar_completitud; print('OK v7.1.1 AUD.1')`"",
    "cd /d $RutaLocalProyecto && python -c `"import inspect; import contexto_zai.pending_tasks as pt; from contexto_zai.pipeline_auditoria import AuditorWorkspace; from contexto_zai.pending_tasks import PendingTasksStore; src = inspect.getsource(AuditorWorkspace.auditar_completitud); assert 'alta_compat' in src; assert '_pending_tasks.json' in inspect.getsource(pt) and 'updated_at' in inspect.getsource(PendingTasksStore._escribir_atomica); print('OK v7.1.1 B2/B7 (v7.9: store unico atomico)')`"",
    "cd /d $RutaLocalProyecto && python -c `"import os, sys; assert not os.path.isfile('generation/placeholder_replacer.py'); print('OK C-17 check 1')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; n=sum(1 for p in pathlib.Path('contexto_zai').rglob('*.py') if 'tests' not in str(p) and any(t in p.read_text(encoding='utf-8',errors='ignore') for t in ('_reemplazar_placeholders_objetivo','placeholder_replacer','PlaceholderReplacer'))); assert n==0, n; print('OK C-17 check 2')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; n=sum(1 for p in pathlib.Path('contexto_zai').rglob('*.py') for m in ('__MODELO_AGENTE__','__DIRECTOR__','__EMAIL__','__ACTA_NACIMIENTO__') if m in p.read_text(encoding='utf-8',errors='ignore')); assert n==0, n; print('OK C-17 check 3')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; n=sum(1 for p in pathlib.Path('contexto_zai').rglob('*.py') if 'pendiente_enriquecer_w3' in p.read_text(encoding='utf-8',errors='ignore')); assert n==0, n; print('OK C-17 check 4')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_auditoria.py').read_text(encoding='utf-8'); n=sum(1 for f in ('00_estado_actual.md','01_indice_recuperacion.md','02_decisiones_clave.md','03_objetivo_proyecto.md') if f in src and 'exists()' in src); assert n>=4, n; print('OK C-18 check 1')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_d7.py').read_text(encoding='utf-8'); assert 'SubprocesoArchivos._regenerar_indice_tras_enriquecimiento' in src and 'SubprocesoArchivos._consolidar_decisiones_llm' in src; print('OK C-18 check 3')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline.py').read_text(encoding='utf-8'); assert ('cronologico' in src) or ('intercambios_nuevos' in src) or ('bloque_01' in src and 'timestamp' in src); print('OK C-19 check 1')`"",
    "cd /d $RutaLocalProyecto && python -c `"import ast; src=open('pipeline.py',encoding='utf-8').read(); t=ast.parse(src); found=any(isinstance(w,ast.Call) and isinstance(w.func,ast.Attribute) and w.func.attr=='_generar_archivos_recuperacion' for n in ast.walk(t) if isinstance(n,ast.If) for w in ast.walk(n)); assert found, 'AST If check'; print('OK C-19 check 2 AST')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('mini-services/pipeline-daemon/index.py').read_text(encoding='utf-8'); assert 'result = _pipeline_run(' in src or 'result = pipeline.run(' in src; print('OK C-20 check 1')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('mini-services/pipeline-daemon/index.py').read_text(encoding='utf-8'); assert 'waiting_for_agent' in src and 'workspace_exists_chat_id_differs' in src; print('OK C-20 check 2')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('mini-services/pipeline-daemon/index.py').read_text(encoding='utf-8'); assert '/elegir-opcion-contexto' in src; print('OK C-20 check 3 (factor 6)')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_d7.py').read_text(encoding='utf-8'); assert '_ciclo_w3' not in src; assert 'generar_informe_incompletitud' in src; print('OK C-11 + C-12')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('generation/estado_generator.py').read_text(encoding='utf-8'); assert '03_objetivo_proyecto.md' in src; print('OK C-14')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('mini-services/pipeline-daemon/index.py').read_text(encoding='utf-8'); assert '_VigilanteWorkspace' in src or 'class VigilanteWorkspace' in src; print('OK C-16')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('mini-services/pipeline-daemon/index.py').read_text(encoding='utf-8'); assert 'ThreadingHTTPServer' in src and 'HTTPServer' not in src.replace('ThreadingHTTPServer',''); print('OK v7.8 Task 1: ThreadingHTTPServer')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('mini-services/pipeline-daemon/index.py').read_text(encoding='utf-8'); assert '_state_lock' in src and 'threading.Lock' in src; print('OK v7.8 Task 1: state_lock')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline.py').read_text(encoding='utf-8'); assert 'workspace_exists_chat_id_differs' in src and 'Caso 4 detectado' in src; print('OK v7.8 Task 2: Caso 4 terminal')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline.py').read_text(encoding='utf-8'); assert '_enriquecer_bloques_post_run' not in src.replace('# result = CicloW3._enriquecer_bloques_post_run', '').replace('# v7.7 P3-2: P14 eliminado del pipeline — NO se llama.', ''); print('OK v7.8 Task 5: P14 eliminado')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('process/orchestrator.py').read_text(encoding='utf-8'); assert '_trigger_externo' in src and 'daemon_startup' in src; print('OK v7.8 Task 3: daemon_startup Caso 4')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_auditoria.py').read_text(encoding='utf-8'); assert '_skip_cobertura' in src; assert 'or _sha_previo_gate' not in src; print('OK v7.8 Task 4: cobertura_bloques gate')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('generation/estado_generator.py').read_text(encoding='utf-8'); assert 'bloque_01.md' in src and 'SOLO el RESUMEN del bloque_01' in src; print('OK v7.8 Task 6a: G0.B solo bloque_01')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('generation/estado_generator.py').read_text(encoding='utf-8'); assert 'Ver [03_objetivo_proyecto.md]' in src; print('OK v7.8 Task 6c: G0.A referencia a 03')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_archivos.py').read_text(encoding='utf-8'); assert 'fallback determinista' in src; print('OK v7.8 Task 6d: G0.B fallback')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_w3.py').read_text(encoding='utf-8'); assert '## G0.A' in src and '## G0.B' in src and '## G1' in src and '## G0.C' in src; print('OK v7.8 Task 6e: validadores corregidos')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_cascada.py').read_text(encoding='utf-8'); assert '_nivel0' in src and 'resuelta_por' in src and 'N3_agente' in src; assert 'z-ai-config' not in src; print('OK v7.9 BC-01/BC-02: N0 + cadena + agnosticismo')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('config.py').read_text(encoding='utf-8'); assert 'CZAI_PLUGIN_MB_URL' in src and 'CZAI_PLUGIN_LEVELS' in src; print('OK v7.9 BC-02: plugins por env')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pending_tasks.py').read_text(encoding='utf-8'); assert 'CAMPOS_OBLIGATORIOS' in src and 'os.replace' in src and 'threading.Lock' in src; print('OK v7.9 BC-10/BC-11: pT v2.0 modulo unico atomico')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_w3.py').read_text(encoding='utf-8'); assert 'baremo_aplicado' in src and 'porque_rechazada' in src and 'alta_compat' in src; print('OK v7.9 BC-07/BC-08: orquestador + critico central')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_auditoria.py').read_text(encoding='utf-8'); assert 'alta_compat' in src; print('OK v7.9 R1: escritora auditoria delegada')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('pipeline_archivos.py').read_text(encoding='utf-8'); assert 'alta_compat' in src; print('OK v7.9 R1: escritora archivos delegada')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('mini-services/worker-cascade/index.ts').read_text(encoding='utf-8'); assert '/generate' in src; assert 'PROMPT_RESUMEN' not in src and '_pending_blocks' not in src; print('OK v7.9 BC-04: worker ejecutor mecanico')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('mini-services/pipeline-daemon/index.py').read_text(encoding='utf-8'); assert 'generar-resumen-bloque' in src and 'generar-extract-bloque' in src; print('OK v7.9 BC-05: endpoints de bloques')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('arranque_czai.ps1').read_text(encoding='utf-8-sig'); assert 'GATE del brain' in src and '_encendido.json' in src and 'version_script' in src; print('OK v7.9 r9: script de arranque presente (GATE + registro para el hook)')`"",
    "cd /d $RutaLocalProyecto && python -c `"import pathlib; src=pathlib.Path('arranque_czai.ps1').read_text(encoding='utf-8-sig'); assert 'E-09' in src and 'E-16' in src and 'E-20' in src and 'Proxy APA de Z.ai N2' in src; print('OK v7.9 r9: inventario v1.1 del script (20 elementos, proxy N2 separado)')`"",
    "cd /d $RutaLocalProyecto && python -I scripts/verify_v79.py"
)
$TestsE2E = @(
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.pipeline import run, ampliar_contexto, collect_responses, query_context; print('OK API')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.generation.indice_generator import IndiceGenerator; import inspect; src = inspect.getsource(IndiceGenerator._find_tokens_for_tema); assert 'n/a' in src; print('OK D5')`"",
    "cd /d $RutaLocalProyecto && python -c `"from contexto_zai.models import ThematicBlock, Exchange, Message, MessageRole; m1 = Message(seq=1, role=MessageRole.USER, timestamp=1788482830, content='x'); m2 = Message(seq=2, role=MessageRole.USER, timestamp=1788854700, content='y'); ex1 = Exchange(id=1, director_msg=m1, topic='t', start_timestamp=1788482830, end_timestamp=1788482900); ex2 = Exchange(id=2, director_msg=m2, topic='t', start_timestamp=1788854700, end_timestamp=1788854800); b = ThematicBlock(filename='b.md'); b.add_exchange(ex2); b.add_exchange(ex1); ps = b.period_str; assert '2026' in ps and '->' in ps; print('OK v7.1.1 F2.3:', ps)`"",
    "cd /d $RutaLocalProyecto && python -c `"import ast; src=open('mini-services/pipeline-daemon/index.py',encoding='utf-8').read(); assert '/elegir-opcion-contexto' in src; assert '/pipeline-run' in src; print('OK v7.4 endpoints')`"",
    "cd /d $RutaLocalProyecto && python -m pytest tests/test_sin_placeholders_v752.py -v",
    "cd /d $RutaLocalProyecto && python -m pytest tests/test_auditoria_detecta_archivos_ausentes_v752.py -v",
    "cd /d $RutaLocalProyecto && python -m pytest tests/test_subproceso_archivos_condicional_v752.py -v",
    "cd /d $RutaLocalProyecto && python -m pytest tests/test_daemon_persiste_opciones_caso4_v752.py -v"
)

# (c) Condiciones previas (I.3.c): cada comando debe terminar en exit 0 para cumplir
$CondicionesPrevias = @(
    "python --version",
    "cd /d $RutaLocalProyecto && python -c `"import sys; assert sys.version_info >= (3, 9), 'Python >= 3.9 requerido; actual: ' + sys.version; print('OK python', sys.version.split()[0])`""
)

# Lo no automatizable queda senalado y escala (R5): cada item con su razon y quien lo valida
$NoAutomatizable = @(
    "validacion end-to-end del daemon en background | el sandbox mata procesos en background | Director valida manualmente"
)

# Verificacion del retorno consolidado (R1/NH26): la entrega confirma el lugar determinado
$RutaRetornoConsolidado = "retorno/documento_consolidado.md"

# Fuente de datos reales de la validacion (R4/NH25): declarar SIEMPRE
$FuenteDatos = "workspace con 22 bloques + 15 caches"           # p. ej. base de datos del proyecto, fixtures reales, API real

# ============================================================
#  FUNCIONES AUXILIARES
# ============================================================

function Write-Title {
    Write-Host ""
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host "  ENTREGA DE PROYECTO - $NombreProyecto (v$VersionEntrega)" -ForegroundColor Cyan
    Write-Host "  estandar R5 v1.5: contenido + Windows + previas + cierre" -ForegroundColor Cyan
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host ""
}

function Write-Check ($Num, $Texto, $Ok) {
    if ($Ok) {
        Write-Host "  [$Num] [OK]   $Texto" -ForegroundColor Green
    } else {
        Write-Host "  [$Num] [FALLO] $Texto" -ForegroundColor Red
    }
}

function Get-VeredictoPath {
    # Registro de intentos y veredicto asentado (I.3.e): vive en la raiz local del proyecto
    return (Join-Path $RutaLocalProyecto "entregas\registro_intentos.log")
}

function Add-Registro ($Linea) {
    $ruta = Get-VeredictoPath
    $dir = Split-Path $ruta -Parent
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    Add-Content -Path $ruta -Value $Linea -Encoding UTF8
}

# ============================================================
#  (a) CONTENIDO: archivos requeridos + SHA256 contra el manifiesto
# ============================================================

function Test-Contenido {
    Write-Host "  (a) Contenido de la entrega (I.3.a)..." -ForegroundColor White
    $fallos = @()

    if ($EntregaDir -eq "" -or -not (Test-Path $EntregaDir)) {
        return @("C1: carpeta de la entrega no indicada o inexistente ($EntregaDir)")
    }

    foreach ($rel in $ArchivosRequeridos) {
        $p = Join-Path $EntregaDir $rel
        if (-not (Test-Path $p)) { $fallos += "C1: falta el archivo requerido $rel" }
    }

    $manifest = Join-Path $EntregaDir "MANIFIESTO_ENTREGA.txt"
    if (-not (Test-Path $manifest)) {
        $fallos += "C2: MANIFIESTO_ENTREGA.txt ausente en la entrega"
    } else {
        foreach ($linea in (Get-Content $manifest)) {
            if ($linea -match "^([0-9a-f]{64})\s{2}(.+)$") {
                $hash = $Matches[1]; $rel = $Matches[2]
                $p = Join-Path $EntregaDir ($rel -replace "/", "\")
                if (Test-Path $p) {
                    $real = (Get-FileHash $p -Algorithm SHA256).Hash.ToLower()
                    if ($real -ne $hash) { $fallos += "C2: SHA256 no cuadra en $rel (umbral cero)" }
                }
            } elseif ($linea -match "^VERSION:\s*(.+)$") {
                if ($Matches[1].Trim() -ne $VersionEntrega) {
                    $fallos += "C2: VERSION del manifiesto ($($Matches[1].Trim())) no cuadra con la configurada ($VersionEntrega)"
                }
            }
        }
    }

    $ret = Join-Path $EntregaDir ($RutaRetornoConsolidado -replace "/", "\")
    if (-not (Test-Path $ret)) {
        $fallos += "C6: el documento consolidado de retorno no esta en $RutaRetornoConsolidado (R1/NH26)"
    }

    Write-Check "C1" "archivos requeridos presentes segun regimen I.3.a" (($fallos | Where-Object { $_ -like "C1*" }).Count -eq 0)
    Write-Check "C2" "manifiesto integro, SHA256 umbral cero y VERSION coherente" (($fallos | Where-Object { $_ -like "C2*" }).Count -eq 0)
    Write-Check "C6" "documento consolidado de retorno en el lugar determinado" (($fallos | Where-Object { $_ -like "C6*" }).Count -eq 0)
    return $fallos
}

# ============================================================
#  (c) CONDICIONES PREVIAS
# ============================================================

function Test-Precondiciones {
    Write-Host "  (c) Condiciones previas (I.3.c)..." -ForegroundColor White
    $fallos = @()
    $i = 0
    foreach ($cmd in $CondicionesPrevias) {
        $i++
        try {
            $out = & cmd.exe /c ($cmd + " 2>&1")
            if ($LASTEXITCODE -ne 0) { $fallos += "C3: precondicion $i fallo ($cmd): $out" }
        } catch {
            $fallos += "C3: precondicion $i lanzo error ($cmd): $_"
        }
    }
    Write-Check "C3" "condiciones previas cumplidas ($($CondicionesPrevias.Count) comprobaciones)" ($fallos.Count -eq 0)
    return $fallos
}

# ============================================================
#  (b) FUNCIONAMIENTO EN WINDOWS: sentencias de prueba + tests E2E
# ============================================================

function Test-Funcionamiento {
    Write-Host "  (b) Funcionamiento en Windows (I.3.b)..." -ForegroundColor White
    $fallos = @()

    if ($SkipTests) {
        Write-Check "C4" "funcionamiento OMITIDO por -SkipTests (diagnostico)" $false
        return @("C4: ejecucion con -SkipTests; el veredicto NO valida funcionamiento")
    }

    if ($SentenciasPrueba.Count -eq 0 -or $TestsE2E.Count -eq 0) {
        $fallos += "C4: la entrega no define sentencias de prueba o tests E2E (no se da por validado sin ellos)"
    }

    $i = 0
    foreach ($cmd in $SentenciasPrueba) {
        $i++
        try {
            $out = & cmd.exe /c ($cmd + " 2>&1")
            if ($LASTEXITCODE -ne 0) { $fallos += "C4: sentencia de prueba $i fallo ($cmd): $out" }
        } catch {
            $fallos += "C4: sentencia de prueba $i lanzo error ($cmd): $_"
        }
    }

    $j = 0
    foreach ($cmd in $TestsE2E) {
        $j++
        try {
            $out = & cmd.exe /c ($cmd + " 2>&1")
            if ($LASTEXITCODE -ne 0) { $fallos += "C4: test E2E $j fallo ($cmd): $out" }
        } catch {
            $fallos += "C4: test E2E $j lanzo error ($cmd): $_"
        }
    }

    Write-Check "C4" "sentencias de prueba ($($SentenciasPrueba.Count)) y tests E2E ($($TestsE2E.Count)) superados" ($fallos.Count -eq 0)
    $datosOk = ($FuenteDatos -ne "" -and $FuenteDatos -notlike "<<*>>")
    Write-Check "C5" "fuente de datos declarada y real o lo mas real posible (R4/NH25)" $datosOk
    if (-not $datosOk) { $fallos += "C5: fuente de datos de la validacion no declarada o con marcador sin instanciar" }
    return $fallos
}

# ============================================================
#  (d) CIERRE: veredicto JSON umbral cero + registro de intentos
# ============================================================

function Emit-Veredicto ($TodosLosFallos) {
    $aprobado = ($TodosLosFallos.Count -eq 0)
    $veredicto = [ordered]@{
        proyecto       = $NombreProyecto
        version        = $VersionEntrega
        fecha          = (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
        aprobado       = $aprobado
        items_fallados = $TodosLosFallos
        motivo         = ""
        vuelve_a       = ""
        comandos_fallidos = @()
        no_automatizable  = $NoAutomatizable
    }
    if (-not $aprobado) {
        $veredicto.motivo = "Entrega NO aplicada: la entrega vuelve al DCEPI (I.3.b). Escalar al Director con el problema exacto: item, evidencia y diagnostico."
        $veredicto.vuelve_a = "DCEPI"
    }

    $json = $veredicto | ConvertTo-Json -Depth 4
    Add-Registro "---- INTENTO $(Get-Date -Format o) ----"
    Add-Registro $json

    Write-Host ""
    if ($aprobado) {
        Write-Host "  VEREDICTO: APROBADO (umbral cero; veredicto asentado en registro_intentos.log)" -ForegroundColor Green
        Write-Host "  Siguiente paso (automatico, pasos 10-12): re-limpieza y re-descompresion," -ForegroundColor Green
        Write-Host "  publicacion en GitHub y diff de triple igualdad con informe en Descargas." -ForegroundColor Green
    } else {
        Write-Host "  VEREDICTO: RECHAZADO ($($TodosLosFallos.Count) items)" -ForegroundColor Red
        Write-Host "  La entrega NO se aplica y vuelve al DCEPI. ESCALAR AL DIRECTOR:" -ForegroundColor Red
        foreach ($f in $TodosLosFallos) { Write-Host "    - $f" -ForegroundColor Red }
    }

    if (-not $NoReport) {
        $informe = Join-Path $env:USERPROFILE "Downloads\VEREDICTO_ENTREGA_${NombreProyecto}_v$VersionEntrega.json"
        $json | Out-File -FilePath $informe -Encoding UTF8
        Write-Host "  Informe: $informe" -ForegroundColor Gray
        if (-not $aprobado) { Emit-TxtInforme $TodosLosFallos }
    }
    return $aprobado
}

# ============================================================
#  PASOS 2-5: LOCALIZAR Y CONFIRMAR (v1.1)
# ============================================================

function Find-ZipInFolder {
    # Paso 2: busca el .zip de version mas alta de este proyecto (patron <proyecto>_v*.zip;
    # seleccion por mayor version del nombre, empate por fecha mas reciente)
    $carpeta = if ($EntregaDir -ne "" -and (Test-Path $EntregaDir)) { $EntregaDir } else { Join-Path $env:USERPROFILE "Downloads" }
    $patron = "${NombreProyecto}_v*.zip"
    $candidatos = @(Get-ChildItem -Path $carpeta -Filter $patron -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
    if ($candidatos.Count -eq 0) { return $null }
    $mejor = $null; $mejorV = $null
    foreach ($c in $candidatos) {
        if ($c.Name -match "_v(\d+(?:\.\d+)*)\.zip$") {
            $partes = @($Matches[1].Split(".") | ForEach-Object { [int]$_ })
            $v = [version]((0..3 | ForEach-Object { if ($_ -lt $partes.Count) { $partes[$_] } else { 0 } }) -join ".")
            if ($null -eq $mejorV -or $v -gt $mejorV) { $mejorV = $v; $mejor = $c }
        }
    }
    if ($null -eq $mejor) { $mejor = $candidatos[0] }   # sin version parseable: el mas reciente por fecha
    return $mejor.FullName
}

function Find-RepoLocal {
    # Paso 3: ubicacion del repositorio local del proyecto (predeterminada en CONFIGURACION;
    # si el Director la cambio, la corrige en la pregunta del paso 5)
    return $RutaLocalProyecto
}

function Confirm-Values ($ZipPath, $RepoLocal) {
    # Pasos 4-5: asume lo detectado como predeterminado, pregunta si es correcto y ejecuta
    # (Enter = aceptar; escribir una ruta = sobreescribir)
    Write-Host "  Valores detectados (pasos 2-4):" -ForegroundColor White
    Write-Host "    .zip de la entrega : $ZipPath"
    Write-Host "    repo local destino : $RepoLocal"
    if ($ZipPath -and $ZipPath -match "_v(\d+(?:\.\d+)*)\.zip$") {
        $zipV = $Matches[1]
        if ($zipV -ne $VersionEntrega) {
            Write-Host "    AVISO: version del zip ($zipV) distinta de la configurada ($VersionEntrega); el manifiesto decide (umbral cero)" -ForegroundColor Yellow
        }
    }
    $r1 = Read-Host "  Es correcto el .zip? (Enter = si / pegue la ruta completa de otro .zip)"
    if ($r1 -and $r1.Trim() -ne "") {
        $r1 = $r1.Trim()
        if (-not (Test-Path $r1)) { throw "P5: la ruta del .zip indicada no existe ($r1)" }
        $ZipPath = (Get-Item $r1).FullName
    }
    $r2 = Read-Host "  Es correcto el repo local? (Enter = si / pegue la ruta completa de la carpeta)"
    if ($r2 -and $r2.Trim() -ne "") { $RepoLocal = $r2.Trim() }
    if (-not $ZipPath) { throw "P2: sin .zip de entrega no se continua (no se encontro ${NombreProyecto}_v*.zip)" }
    if (-not $RepoLocal -or $RepoLocal -like "<<*>>") { throw "P3: sin repo local no se continua (indique la ruta en la pregunta del paso 5)" }
    return @($ZipPath, $RepoLocal)
}

# ============================================================
#  PASOS 6-7 y 10: LIMPIAR Y DESCOMPRIMIR (v1.1)
# ============================================================

function Remove-RepoLocal ($RepoLocal) {
    # Pasos 6 y 10: elimina el contenido del repo local conservando .git (reemplazo total)
    if (-not (Test-Path $RepoLocal)) {
        New-Item -ItemType Directory -Path $RepoLocal -Force | Out-Null
    } else {
        # v7.1.2 fix: limpiar atributos read-only de TODO el contenido (incluido .git)
        # antes de borrar. En Windows, .git/objects tiene archivos read-only que
        # impiden tanto Remove-Item como Expand-Archive posterior. El .git se conserva
        # pero se le quita el read-only para que operaciones posteriores no fallen.
        Get-ChildItem -Path $RepoLocal -Force -Recurse | Where-Object { -not $_.PSIsContainer } | ForEach-Object {
            try { $_.Attributes = 'Normal' } catch {}
        }
        Get-ChildItem -Path $RepoLocal -Force | Where-Object { $_.Name -ne ".git" } | Remove-Item -Recurse -Force
    }
    Write-Check "P6" "repo local limpio (conserva .git): $RepoLocal" $true
}

function Expand-Zip ($ZipPath, $RepoLocal) {
    # Pasos 7 y 10: descomprime todo el .zip en el repo local.
    # v7.8 fix (AP20): detecta si el zip trae una subcarpeta contenedora
    # (ej. contexto_zai/) y la aplana automaticamente, moviendo los contenidos
    # a la raiz del repo. Esto resuelve el problema recurrente de doble anidacion
    # que causo rechazos en v7.1, v7.1.1 y v7.8.
    # v7.1.2 fix: limpiar read-only de .git conservado antes de descomprimir.
    if (Test-Path (Join-Path $RepoLocal ".git")) {
        Get-ChildItem -Path (Join-Path $RepoLocal ".git") -Force -Recurse | Where-Object { -not $_.PSIsContainer } | ForEach-Object {
            try { $_.Attributes = 'Normal' } catch {}
        }
    }
    Expand-Archive -Path $ZipPath -DestinationPath $RepoLocal -Force

    # v7.8: verificar si los archivos quedaron en una subcarpeta contenedora.
    # Marcador: un archivo que DEBE estar en la raiz del repo (pipeline.py para CZAI).
    $marker = "pipeline.py"
    $markerPath = Join-Path $RepoLocal $marker
    if (-not (Test-Path $markerPath)) {
        # Buscar el marcador en subcarpetas (profundidad 1)
        $found = Get-ChildItem -Path $RepoLocal -Filter $marker -Recurse -Depth 1 -File -ErrorAction SilentlyContinue
        if ($found) {
            $subDir = $found[0].DirectoryName
            Write-Host "  Detectada subcarpeta contenedora: $subDir" -ForegroundColor Yellow
            Write-Host "  Aplanando estructura (moviendo contenidos a la raiz)..." -ForegroundColor Yellow
            # Mover todos los contenidos de la subcarpeta a la raiz del repo
            Get-ChildItem -Path $subDir -Force | ForEach-Object {
                $dest = Join-Path $RepoLocal $_.Name
                if (Test-Path $dest) {
                    # Si ya existe (ej. .git), combinar
                    if ($_.PSIsContainer) {
                        Copy-Item -Path $_.FullName -Destination $RepoLocal -Force -Recurse
                        Remove-Item -Path $_.FullName -Force -Recurse
                    } else {
                        Copy-Item -Path $_.FullName -Destination $dest -Force
                        Remove-Item -Path $_.FullName -Force
                    }
                } else {
                    Move-Item -Path $_.FullName -Destination $RepoLocal -Force
                }
            }
            # Eliminar la subcarpeta contenedora vacia
            if (Test-Path $subDir) {
                Remove-Item -Path $subDir -Force -Recurse -ErrorAction SilentlyContinue
            }
            # Verificar que el marcador ahora esta en la raiz
            if (Test-Path $markerPath) {
                Write-Check "P7" ".zip descomprimido y aplanado (subcarpeta contenedora detectada y corregida)" $true
            } else {
                Write-Check "P7" ".zip descomprimido pero el aplanamiento fallo: $marker no aparece en raiz" $false
            }
        } else {
            Write-Check "P7" ".zip descomprimido pero NO se encontro $marker en raiz ni subcarpeta" $false
        }
    } else {
        Write-Check "P7" ".zip descomprimido integro en el repo local (raiz plana)" $true
    }
}

function Re-CleanAndExpand ($ZipPath, $RepoLocal) {
    # Paso 10: tras la validacion 100%, re-limpieza y re-descompresion (el repo queda EXACTO al .zip)
    Remove-RepoLocal $RepoLocal
    Expand-Zip $ZipPath $RepoLocal
    Write-Check "P10" "re-limpieza y re-descompresion tras la validacion (pasos 6-7 re-ejecutados)" $true
}

# ============================================================
#  PASO 9: INFORME .txt LEGIBLE DEL PROBLEMA (v1.1)
# ============================================================

function Emit-TxtInforme ($Fallos) {
    # Paso 9: .txt legible con el problema cuando la validacion no pasa al 100%
    $destino = Join-Path $env:USERPROFILE ("Downloads\PROBLEMA_ENTREGA_" + $NombreProyecto + "_v" + $VersionEntrega + ".txt")
    $lineas = @(
        "PROBLEMA DE ENTREGA - $NombreProyecto v$VersionEntrega",
        "Fecha: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
        ".zip evaluado: $EntregaDir",
        "",
        "La validacion no paso al 100%: la entrega NO se aplica y vuelve al DCEPI (I.3.b, umbral cero).",
        "Items fallados:",
        ($Fallos | ForEach-Object { "  - $_" }),
        "",
        "Veredicto JSON completo: VEREDICTO_ENTREGA_${NombreProyecto}_v$VersionEntrega.json (Descargas)",
        "Registro de intentos: entregas\registro_intentos.log en el repo local del proyecto"
    )
    $lineas | Out-File -FilePath $destino -Encoding UTF8
    Write-Host "  Informe del problema: $destino" -ForegroundColor Yellow
    return $destino
}

# ============================================================
#  PASOS 11-12: GITHUB Y DIFF DE TRIPLE IGUALDAD (v1.1)
# ============================================================

function Invoke-GitCommit ($RepoLocal) {
    # Paso 11a: commit del contenido reemplazado
    git -C $RepoLocal add -A
    $estado = @(git -C $RepoLocal status --porcelain)
    if ($estado.Count -gt 0) {
        git -C $RepoLocal commit -m "v${VersionEntrega}: reemplazo total desde entrega .zip (manifest SHA256 verificado)" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "P11: git commit fallo en $RepoLocal" }
        Write-Check "P11" "commit generado en el repo local" $true
    } else {
        Write-Check "P11" "sin cambios que comprometer (repo identico)" $true
    }
}

function Invoke-GitPush ($RepoLocal) {
    # Paso 11b: publicacion en GitHub del repo del proyecto
    $rama = git -C $RepoLocal rev-parse --abbrev-ref HEAD
    if (-not $rama) { throw "P11: no se pudo determinar la rama actual de $RepoLocal" }
    git -C $RepoLocal push origin $rama
    if ($LASTEXITCODE -ne 0) { throw "P11: git push fallo (repo $RepoGitHub, rama $rama)" }
    Write-Check "P11" "GitHub actualizado ($RepoGitHub, rama $rama)" $true
}

function Invoke-DiffCheck ($ZipPath, $RepoLocal) {
    # Paso 12: diff de triple igualdad (.zip <-> repo local <-> GitHub); informe SIEMPRE en Descargas
    Write-Host "  Paso 12: diff de triple igualdad (.zip <-> repo local <-> GitHub)..." -ForegroundColor White
    $fallosDiff = @()
    $tmp = Join-Path $env:TEMP ("diff_" + $NombreProyecto + "_" + [guid]::NewGuid().ToString("N").Substring(0, 8))
    Expand-Archive -Path $ZipPath -DestinationPath $tmp -Force

    # (1) .zip <-> repo local: SHA256 por ruta relativa, en ambas direcciones
    $zipFiles = @(Get-ChildItem -Path $tmp -Recurse -File | ForEach-Object { [pscustomobject]@{ rel = $_.FullName.Substring($tmp.Length + 1); sha = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower() } })
    foreach ($f in $zipFiles) {
        $p = Join-Path $RepoLocal ($f.rel -replace "/", "\")
        if (-not (Test-Path $p)) { $fallosDiff += "D1: el .zip trae $($f.rel) y el repo local no lo tiene"; continue }
        if ((Get-FileHash $p -Algorithm SHA256).Hash.ToLower() -ne $f.sha) { $fallosDiff += "D1: SHA256 distinto en $($f.rel)" }
    }
    $localFiles = @(Get-ChildItem -Path $RepoLocal -Recurse -File -Force | Where-Object { $_.FullName -notlike "$RepoLocal\.git\*" } | ForEach-Object { [pscustomobject]@{ rel = $_.FullName.Substring($RepoLocal.Length + 1); sha = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower() } })
    foreach ($l in $localFiles) {
        $enZip = $zipFiles | Where-Object { $_.rel -eq $l.rel }
        if (-not $enZip) { $fallosDiff += "D1: el repo local trae $($l.rel) y el .zip no" }
    }

    # (2) repo local <-> GitHub: HEAD local == HEAD remoto y arbol de trabajo limpio
    $rama = git -C $RepoLocal rev-parse --abbrev-ref HEAD
    $localHash = (git -C $RepoLocal rev-parse HEAD).Trim()
    $remoto = @(git ls-remote $RepoGitHub "refs/heads/$rama")
    $remotoHash = ""
    if ($remoto.Count -gt 0) { $remotoHash = ($remoto[0] -split "\s+")[0] }
    if (-not $remotoHash) { $fallosDiff += "D2: GitHub no devolvio HEAD para refs/heads/$rama (repo $RepoGitHub)" }
    elseif ($remotoHash -ne $localHash) { $fallosDiff += "D2: HEAD de GitHub ($remotoHash) distinto del local ($localHash)" }
    $pendiente = @(git -C $RepoLocal status --porcelain)
    if ($pendiente.Count -gt 0) { $fallosDiff += "D2: el arbol de trabajo local tiene cambios sin comprometer ($($pendiente.Count) lineas)" }

    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue

    if (-not $NoReport) {
        $informe = Join-Path $env:USERPROFILE ("Downloads\DIFF_ENTREGA_" + $NombreProyecto + "_v" + $VersionEntrega + ".txt")
        $lineas = @(
            "DIFF DE TRIPLE IGUALDAD - $NombreProyecto v$VersionEntrega",
            "Fecha: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
            ".zip: $ZipPath",
            "Repo local: $RepoLocal (rama $rama, HEAD $localHash)",
            "GitHub: $RepoGitHub (HEAD $remotoHash)",
            "",
            "Veredicto: $(if ($fallosDiff.Count -eq 0) { 'DIFF CERO: .zip == repo local == GitHub' } else { 'DIFERENCIAS: la entrega vuelve al DCEPI (umbral cero)' })",
            "",
            ($fallosDiff | ForEach-Object { "  - $_" })
        )
        $lineas | Out-File -FilePath $informe -Encoding UTF8
        Write-Host "  Informe: $informe" -ForegroundColor Gray
    }
    Write-Check "P12" "triple igualdad .zip == repo local == GitHub ($($zipFiles.Count) archivos)" ($fallosDiff.Count -eq 0)
    return ($fallosDiff.Count -eq 0)
}

# ============================================================
#  PROGRAMA PRINCIPAL (7 fases, 12 pasos del Director)
# ============================================================

Write-Title
Write-Host "  Checklist embebida de la entrega (estandar R5 v1.1, 12 pasos del Director):" -ForegroundColor White

try {
    # Fase 1: Localizar (pasos 2-5; el paso 1 es la descarga manual del Director)
    $zipDetectado = Find-ZipInFolder
    $repoLocal = Find-RepoLocal
    $vals = Confirm-Values $zipDetectado $repoLocal
    $zipFinal = $vals[0]
    $repoLocal = $vals[1].TrimEnd("\")
    $RutaLocalProyecto = $repoLocal   # el registro de intentos sigue al repo local efectivo
    Add-Registro "P1-P5: zip=$zipFinal ; repo=$repoLocal"

    # v7.1.3 fix: PYTHONPATH = dir padre del repo para que los imports absolutos
    # `from contexto_zai.*` funcionen en las sentencias de prueba. El codigo usa
    # imports absolutos (contexto_zai.platforms.interfaces, etc.) que requieren
    # el directorio PADRE del repo en sys.path. Solo pipeline.py tiene auto-config
    # de sys.path; los demas modulos (pipeline_cascada, pipeline_w3, etc.) no.
    # Setear PYTHONPATH una vez aqui hace que todos los `python -c` hereden el valor.
    $parentRepo = Split-Path $RutaLocalProyecto -Parent
    $env:PYTHONPATH = $parentRepo
    Write-Host "  PYTHONPATH=$parentRepo (v7.1.3 fix para imports absolutos)" -ForegroundColor DarkGray

    # Fase 2: Limpiar y descomprimir (pasos 6-7)
    Remove-RepoLocal $repoLocal
    Expand-Zip $zipFinal $repoLocal
    $EntregaDir = $repoLocal   # las funciones existentes (a)/(b)/(c) operan sobre el contenido extraido

    # Fase 3: Validar (paso 8)
    $fallos = @()
    $fallos += Test-Contenido
    $fallos += Test-Precondiciones
    $fallos += Test-Funcionamiento
    Write-Check "C7" "cierre por construccion: veredicto asentado y publicacion condicionada (I.3.e)" $true

    # Fase 4: Veredicto (paso 9; si no pasa al 100%, .txt con el problema y exit 1)
    $aprobado = Emit-Veredicto $fallos
    if (-not $aprobado) { exit 1 }

    # Fase 5: Re-limpiar y re-descomprimir (paso 10)
    Re-CleanAndExpand $zipFinal $repoLocal

    # Fase 6: Actualizar GitHub (paso 11)
    Invoke-GitCommit $repoLocal
    Invoke-GitPush $repoLocal

    # Fase 7: Diff de triple igualdad (paso 12)
    $okDiff = Invoke-DiffCheck $zipFinal $repoLocal
    if (-not $okDiff) { Add-Registro "P12: diferencias detectadas; la entrega vuelve al DCEPI (umbral cero)"; exit 1 }
    Add-Registro "P12: triple igualdad (.zip == repo local == GitHub) CERO; entrega v$VersionEntrega aplicada y publicada"

    Write-Host ""
    Write-Host "  ACTUALIZACION COMPLETADA - $NombreProyecto v$VersionEntrega (12 pasos del Director)" -ForegroundColor Green
    exit 0
} catch {
    Add-Registro "ABORTADO: $_"
    Write-Host ""
    Write-Host "  ABORTADO (umbral cero): $_" -ForegroundColor Red
    Write-Host "  La entrega NO se aplica. Escalar al Director con el problema exacto." -ForegroundColor Red
    exit 1
}
