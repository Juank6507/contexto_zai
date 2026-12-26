# contexto_zai/config.py -- Constantes y configuracion del sistema (limites, rutas, reglas tematicas).
"""Constantes y configuración del sistema Contexto Z.ai.

Centraliza todos los parámetros del spec de recuperación de contexto.
"""

from __future__ import annotations

import os

from dataclasses import dataclass, field
from pathlib import Path

# -- v6.16 F7 (criterio 40): versión del pipeline (invalidación de caché) ----
# El hash de caché de ``_enriquecer_con_proxy_zai`` incluye la versión del
# pipeline. Si la versión cambia, el hash cambia y la caché se invalida,
# forzando re-generación de RESUMEN+artefactos con el prompt vigente.
PIPELINE_VERSION = "6.18"

# -- Rutas por defecto ----------------------------------------------

DEFAULT_OUTPUT_DIR = Path("contexto_recuperacion")
DEFAULT_MESSAGES_FILE = Path("chat_messages.json")

# -- Límites de tokens (Sección 4 del spec) -------------------------

@dataclass(frozen=True)
class TokenLimits:
    """Límites de tokens definidos en el spec.

    Atributos:
        ventana_agente: Ventana total del agente (128K).
        margen_seguridad: Porcentaje reservado (20%).
        capacidad_util: Ventana - margen.
        max_tokens_bloque: Máximo por bloque temático.
        max_tokens_estado: Máximo para 00_estado_actual.md.
        max_tokens_indice: Máximo para 01_indice_recuperacion.md.
        max_tokens_decisiones: Máximo para 02_decisiones_clave.md.
        carga_principal_max: Suma de los 3 archivos de carga rápida.
        conversion_rate: Chars por token (promedio es-código).
    """

    ventana_agente: int = 128_000
    margen_seguridad_pct: float = 0.20
    max_tokens_bloque: int = 70_000
    max_tokens_estado: int = 20_000
    max_tokens_indice: int = 8_000
    max_tokens_decisiones: int = 12_000
    carga_principal_max: int = 40_000
    conversion_rate: float = 3.5
    umbral_compresion_pct: float = 0.90

    @property
    def margen_seguridad(self) -> int:
        return int(self.ventana_agente * self.margen_seguridad_pct)

    @property
    def capacidad_util(self) -> int:
        return self.ventana_agente - self.margen_seguridad

    @property
    def max_chars_estado(self) -> int:
        return int(self.max_tokens_estado * self.conversion_rate)

    @property
    def max_chars_indice(self) -> int:
        return int(self.max_tokens_indice * self.conversion_rate)

    @property
    def max_chars_decisiones(self) -> int:
        return int(self.max_tokens_decisiones * self.conversion_rate)

    @property
    def max_chars_bloque(self) -> int:
        return int(self.max_tokens_bloque * self.conversion_rate)

    @property
    def umbral_disparo_tokens(self) -> int:
        """Tokens consumidos a partir de los cuales se dispara la recuperación preventiva."""
        return int(self.capacidad_util * self.umbral_compresion_pct)

TOKEN_LIMITS = TokenLimits()

# -- v6.11 F1: APIConfig se mudó a client/zai_config.py (separación de capas) --
# Todo lo particular de Z.ai (URLs, cookies, endpoints) vive ahora en client/zai_config.py.
# Este archivo solo contiene configuración general (portable a cualquier plataforma).

# v6.11 F2: Tamaño del lote para paginación de get_messages_batch().
# Los message_ids se dividen en lotes de BATCH_SIZE para no exceder el timeout.
BATCH_SIZE = 100

# v6.13 P2: ProgressMonitor - monitoreo de progreso del Worker Bun.
# Constantes justificadas empiricamente (prueba B: backoff del Worker Bun = factor 2.0).
# 20s iniciales: da tiempo al Worker Bun para 1-2 ciclos de backoff (2-4s cada uno).
# Factor 2.0: backoff exponencial del Worker Bun (2, 4, 8, 16, 32, 64s).
# 10 intervalos maximo, 2 sin progreso = caida.
PROGRESS_INTERVAL_INITIAL = 20  # segundos del primer intervalo
PROGRESS_MAX_INTERVALS = 10     # maximo de comprobaciones
PROGRESS_GROWTH = 2.0            # factor de crecimiento (backoff del Worker Bun)
PROGRESS_MAX_NO_PROGRESS = 2     # intervalos sin progreso antes de declarar caida

# -- v6.13 C10: MAX_ITER para W3 (validacion de RESUMEN) --
# W3 valida: 600-900 chars, 4 oraciones, sin etiquetas.
# Si el LLM no cumple en el primer intento, se reintenta con feedback
# hasta MAX_ITER=5. Si despues de MAX_ITER sigue sin cumplir:
#   - contenido del bloque > 2000 chars  -> pending_task (mejorable)
#   - contenido del bloque <= 2000 chars  -> aceptado con observaciones
MAX_ITER_W3 = 5

# -- v6.14 F3 (criterio 18): MAX_ITER para el bucle D7 de completitud (P17) --
# P17 garantiza que el workspace quede completo: para cada bloque incompleto
# tras P14-P16, publica pending_tasks con feedback sobre qué falló. El
# agente CZAI lanza los subagentes y reintegra vía CicloW3.collect_responses().
# Si el bloque sigue incompleto, P17 itera hasta MAX_ITER_D7=5. Si se agota,
# genera informe de escalado al Director con las 4 preguntas por iteración
# (qué falló → qué se diagnosticó → cómo se corrigió → qué se implementó).
MAX_ITER_D7 = 5

# -- v6.15 F5 (criterio 32): Polling de progreso de la cascada de acceso LLM --
# La cascada baja niveles 1→2→3. En cada transición de nivel hay un bucle D7
# corto que hace polling de progreso: intervalo fijo de 5s, umbral de 3
# intervalos consecutivos sin progreso = 15s sin progreso = caída del nivel.
# Se eliminó el backoff exponencial (v6.13 C10) — el polling de progreso es
# más eficiente y más predecible: si no hay nuevos bloques completos en 15s,
# el nivel se declara caído y la cascada prueba el siguiente nivel.
CASCADA_INTERVALO_PROGRESO = 5   # segundos entre comprobaciones
CASCADA_UMBRAL_SIN_PROGRESO = 3   # intervalos consecutivos sin progreso = caída

# -- v6.13 C7+C8: Umbrales de validacion del RESUMEN --
RESUMEN_MIN_CHARS = 600
RESUMEN_MAX_CHARS = 900
RESUMEN_ORACIONES_ESPERADAS = 4
RESUMEN_ETIQUETAS_PROHIBIDAS = (
    "Tema central:", "Decisiones:", "Temas:", "Actividad:",
    "**Tema central:**", "**Decisiones:**", "**Temas:**", "**Actividad:**",
)

# -- Reglas temáticas por defecto -----------------------------------

@dataclass
class ThemeRule:
    """Regla de clasificación temática.

    Attributes:
        name: Nombre interno del tema.
        display_name: Nombre legible para títulos de bloque.
        keywords: Lista de palabras clave para clasificación.
        block_prefix: Prefijo del nombre de archivo.
        description: Descripción del contenido para el índice.
    """

    name: str
    display_name: str
    keywords: list[str] = field(default_factory=list)
    block_prefix: str = "bloque"
    description: str = ""

DEFAULT_THEME_RULES: list[ThemeRule] = [
    ThemeRule(
        name="validaciones",
        display_name="Validaciones",
        keywords=[
            "server.py", "router.py", "broker.py", "valida", "test", "pytest",
            "passed", "failed", "assert", "ERROR", "FAIL", "SKIP",
            "test_", "_test.py", "unittest", "coverage",
        ],
        block_prefix="bloque_validaciones",
        description="Resultados de pruebas, validaciones de código, tests pasados/fallidos y correcciones.",
    ),
    ThemeRule(
        name="planificador",
        display_name="Planificador",
        keywords=[
            "planner", "planificador", "core/planner", "planificación",
            "plan de tareas", "task_queue", "Pipeline", "pipeline",
            "task_queue", "orchestrator",
        ],
        block_prefix="bloque_planificador",
        description="Diseño e implementación del planificador/orquestador, colas de tareas, estructuras de datos.",
    ),
    ThemeRule(
        name="quota_rate_limit",
        display_name="Cuotas y Rate Limits",
        keywords=[
            "quota", "429", "límite", "cuota", "rate_limit",
            "rate limit", "usage", "token_count", "throttl",
        ],
        block_prefix="bloque_quota",
        description="Gestión de cuotas, rate limiting, contadores de uso y límites de API.",
    ),
    ThemeRule(
        name="almacenamiento",
        display_name="Almacenamiento",
        keywords=[
            "NAS", "nas", "almacenam", "backup", "directorio",
            "storage", "ruta de archivos", "guardar archivos",
            "path", "sandbox", "archivo",
        ],
        block_prefix="bloque_almacenamiento",
        description="Gestión de almacenamiento, NAS, backups, rutas de archivos y sandbox.",
    ),
    ThemeRule(
        name="configuracion_proyecto",
        display_name="Configuración del Proyecto",
        keywords=[
            "worklog", "tareas_inmediatas", "estrategia", "proyecto",
            "repositorio", "repo", "clone", "branch", "estructura",
            "entorno.md", "proyecto.md", "contrato.md", "dcpa.md",
            "identidad.md", "comunicacion.md", ".env", "configur",
        ],
        block_prefix="bloque_configuracion",
        description="Configuración del proyecto, archivos de estrategia, repositorios, estructura de directorios.",
    ),
    ThemeRule(
        name="metodologia",
        display_name="Metodología y Contrato",
        keywords=[
            "DCPA", "DPCA", "diagnóstico", "consenso",
            "autorización", "comunicación", "identidad", "contrato",
            "agente", "sesión", "frase de detección", "handoff",
            "OOP", "orientada a objetos", "clase", "herencia",
        ],
        block_prefix="bloque_metodologia",
        description="Metodología de trabajo, DCPA, contratos de agente, comunicación y sesiones.",
    ),
    ThemeRule(
        name="contexto_compresion",
        display_name="Contexto y Compresión",
        keywords=[
            "tool-results", "tool_results", "caché", "compresión",
            "contexto", "ventana", "tokens", "comprimi",
            "recuperación", "amnesia", "pérdida de contexto",
        ],
        block_prefix="bloque_contexto",
        description="Mecanismos de compresión de contexto, recuperación y gestión de ventana de tokens.",
    ),
    ThemeRule(
        name="general",
        display_name="General",
        keywords=[],
        block_prefix="bloque_general",
        description="Mensajes que no clasifican en ningún tema específico.",
    ),
]

# -- Generación de archivos -----------------------------------------

ESTADO_ACTUAL_FILENAME = "00_estado_actual.md"
INDICE_RECUPERACION_FILENAME = "01_indice_recuperacion.md"
DECISIONES_CLAVE_FILENAME = "02_decisiones_clave.md"
METADATA_FILENAME = "_metadata.json"

SUPPORTED_MESSAGES_FORMATS = {".json"}

# -- Rutas del workspace v3.2 --------------------------------------
#
# Compatibilidad multiplataforma (Windows/Linux/macOS):
# - Si la variable de entorno CZAI_WORKSPACE_DIR está definida, se usa.
# - Si no, se usa el directorio padre del paquete contexto_zai (que es
#   el workspace del agente) o Path.home() / "czai_workspace" como fallback.
# - Los paths se construyen con pathlib.Path (no strings con barras).

import os

def _resolve_workspace_root() -> Path:
    """Resuelve la raíz del workspace del agente de forma multiplataforma.

    Orden de prioridad:
    1. Variable de entorno CZAI_WORKSPACE_DIR.
    2. Directorio padre del paquete contexto_zai (3 niveles arriba de este archivo).
    3. Path.home() / "czai_workspace" como fallback.
    """
    env = os.environ.get("CZAI_WORKSPACE_DIR")
    if env:
        return Path(env)
    # Este archivo está en <workspace>/contexto_zai/config.py
    # El workspace es el padre de contexto_zai.
    here = Path(__file__).resolve().parent
    workspace = here.parent
    # Verificar que el workspace parece razonable (contiene contexto_zai)
    if (workspace / "contexto_zai").is_dir():
        return workspace
    return Path.home() / "czai_workspace"

WORKSPACE_ROOT = _resolve_workspace_root()
WORKSPACE_OUTPUT_DIR = WORKSPACE_ROOT / "contexto_recuperacion"
DOWNLOAD_OUTPUT_DIR = WORKSPACE_ROOT / "download" / "contexto_recuperacion"
BROWSER_AUTH_STATE_PATH = WORKSPACE_ROOT / ".browser_auth_state.json"

# -- v6.2/v6.13 → v7.0 F2: Proxy LLM (renamed PROXY_ZAI_* → PROXY_LLM_*) -------
# El pipeline.run() consulta el proxy LLM antes de arrancar el Worker Bun.
# Si el proxy no responde (429, error, timeout), los bloques sin RESUMEN: van a
# pending_tasks para que el agente principal los procese lanzando subagentes
# (exactamente como se hacía antes del Worker Bun, v5.0).
#
# v7.0 F2: las constantes pasan a nombres genéricos (PROXY_LLM_URL,
# PROXY_LLM_TIMEOUT) porque la abstracción de plataforma vive en
# ``platforms/``. Los valores concretos de Zai (URL, timeout, modelos)
# se duplican en ``platforms/zai/zai_config.py`` para que el subpaquete
# sea autocontenible. Los nombres viejos (``PROXY_ZAI_URL`` etc.) se
# mantienen como alias deprecated por una versión más para no romper
# imports externos.
PROXY_LLM_URL = "http://localhost:3000/api/zai-proxy/v1/chat/completions"
PROXY_LLM_TIMEOUT = 10  # segundos para el ping inicial

# Alias deprecated (mantener por compatibilidad una versión más).
# Preferir ``PROXY_LLM_URL`` / ``PROXY_LLM_TIMEOUT`` en código nuevo.
PROXY_ZAI_URL = PROXY_LLM_URL  # deprecated: usar PROXY_LLM_URL
PROXY_ZAI_TIMEOUT = PROXY_LLM_TIMEOUT  # deprecated: usar PROXY_LLM_TIMEOUT

WORKER_BUN_TIMEOUT = 120  # segundos máximos para que el worker procese todos los bloques
WORKER_BUN_DIR = str(Path(_resolve_workspace_root()) / "contexto_zai" / "mini-services" / "worker-cascade") \
    if (Path(_resolve_workspace_root()) / "contexto_zai" / "mini-services" / "worker-cascade").exists() \
    else str(Path(__file__).parent / "mini-services" / "worker-cascade")

# -- v7.9 F2: Plugins de plataforma (CZAI_PLUGIN*) — cadena de niveles N0..N3 -
# NH21: nada de URLs/credenciales/modelos hardcodeados en la ruta de
# ejecución. El plugin N0 (Model Broker, MB) se configura 100% por entorno
# según el registro del contrato N0 (``my-project/Download/
# informe_requisitos_model_broker.md`` §7): mientras CZAI_PLUGIN_MB_URL no
# esté definida, el plugin se considera NO configurado y la cascada
# degenera a N1 sin llamar (BC-01.2). Añadir/quitar un plugin = sólo
# configuración (BC-02.3): la cascada consume este registro como dato, sin
# acoplarse a ninguna plataforma por nombre (C-02).
CZAI_PLUGIN_MB_URL = os.environ.get("CZAI_PLUGIN_MB_URL", "")
CZAI_PLUGIN_MB_API_KEY = os.environ.get("CZAI_PLUGIN_MB_API_KEY", "")
CZAI_PLUGIN_MB_AUTH_TIPO = os.environ.get("CZAI_PLUGIN_MB_AUTH_TIPO", "bearer")      # bearer | header-custom | none
CZAI_PLUGIN_MB_AUTH_HEADER = os.environ.get("CZAI_PLUGIN_MB_AUTH_HEADER", "Authorization")
CZAI_PLUGIN_MB_AUTH_PLANTILLA = os.environ.get("CZAI_PLUGIN_MB_AUTH_PLANTILLA", "Bearer {token}")
CZAI_PLUGIN_MB_MODEL_HEAVY = os.environ.get("CZAI_PLUGIN_MB_MODEL_HEAVY", "")
CZAI_PLUGIN_MB_MODEL_LIGHT = os.environ.get("CZAI_PLUGIN_MB_MODEL_LIGHT", "")
CZAI_PLUGIN_MB_PATH_GENERACION = os.environ.get("CZAI_PLUGIN_MB_PATH_GENERACION", "/v1/chat/completions")
CZAI_PLUGIN_MB_PATH_HEALTH = os.environ.get("CZAI_PLUGIN_MB_PATH_HEALTH", "/health")
CZAI_PLUGIN_MB_TIMEOUT_HEALTH_S = float(os.environ.get("CZAI_PLUGIN_MB_TIMEOUT_HEALTH_S", "5"))
CZAI_PLUGIN_MB_TIMEOUT_MAXIMO_S = float(os.environ.get("CZAI_PLUGIN_MB_TIMEOUT_MAXIMO_S", "120"))
CZAI_PLUGIN_MB_MAX_TOKENS = int(os.environ.get("CZAI_PLUGIN_MB_MAX_TOKENS", "3000"))
CZAI_PLUGIN_MB_TEMPERATURE = float(os.environ.get("CZAI_PLUGIN_MB_TEMPERATURE", "0.3"))
CZAI_PLUGIN_MB_FORMATO = os.environ.get("CZAI_PLUGIN_MB_FORMATO", "openai-compatible")

# Cadena configurable de niveles de la cascada (BC-01.1): lista de niveles
# con handler por nivel, construida desde configuración (no constantes).
# Los niveles deshabilitados por configuración se invocan igualmente y
# degeneran sin llamar (log secuencial sin saltos, I-1).
CZAI_PLUGIN_LEVELS = tuple(
    _lvl.strip().upper()
    for _lvl in os.environ.get("CZAI_PLUGIN_LEVELS", "N0,N1,N2,N3").split(",")
    if _lvl.strip()
)

# Registro de plugins de plataforma (contrato N0 §7 — la cascada lo consume
# como dato). Semillas vigentes de transporte: PlatformLLM v7.0 F2 (N2) y
# factory por env var v7.0 F3 del worker bun (N1).
CZAI_PLUGINS = {
    "model_broker": {
        "nombre": "model_broker",
        "nivel": "N0",
        "enabled": bool(CZAI_PLUGIN_MB_URL),
        "base_url": CZAI_PLUGIN_MB_URL.rstrip("/") if CZAI_PLUGIN_MB_URL else "",
        "auth": {
            "tipo": CZAI_PLUGIN_MB_AUTH_TIPO,
            "header": CZAI_PLUGIN_MB_AUTH_HEADER,
            "plantilla": CZAI_PLUGIN_MB_AUTH_PLANTILLA,
        },
        "api_key": CZAI_PLUGIN_MB_API_KEY,
        "modelos": {
            "heavy": CZAI_PLUGIN_MB_MODEL_HEAVY,
            "light": CZAI_PLUGIN_MB_MODEL_LIGHT,
        },
        "paths": {
            "completions": CZAI_PLUGIN_MB_PATH_GENERACION,
            "health": CZAI_PLUGIN_MB_PATH_HEALTH,
        },
        "timeouts": {
            "health_s": CZAI_PLUGIN_MB_TIMEOUT_HEALTH_S,
            "call_s": CZAI_PLUGIN_MB_TIMEOUT_MAXIMO_S,
        },
        "generacion": {
            "max_tokens": CZAI_PLUGIN_MB_MAX_TOKENS,
            "temperature": CZAI_PLUGIN_MB_TEMPERATURE,
        },
        "formato": CZAI_PLUGIN_MB_FORMATO,
    },
}

# Transporte del ejecutor mecánico N1 (worker bun): POST /generate en el
# health server 8090 (spec v7.9 §3.4). Configurable por entorno (NH21).
CZAI_WORKER_GENERATE_URL = os.environ.get(
    "CZAI_WORKER_GENERATE_URL", "http://localhost:8090/generate"
)
CZAI_WORKER_GENERATE_TIMEOUT_S = float(
    os.environ.get("CZAI_WORKER_GENERATE_TIMEOUT_S", "300")
)

# -- v6.3: Calidad de contexto ----------------------------------------------
# F3: Umbral para detectar volcados externos en A1 (contenido > 10K chars se
# considera volcado de documentación, no actividad real del agente).
A1_VOLCADO_UMBRAL_CHARS = 10000
# F5: Longitud del RESUMEN que genera el Worker Bun (riguroso, 600-900 chars).
RESUMEN_MIN_CHARS = 600
RESUMEN_MAX_CHARS = 900
# F2: Preservar bloques de chats anteriores al regenerar el índice.
INDICE_PRESERVAR_ANTERIORES = True

# -- v6.4 F4: Prompt riguroso del Worker Bun (versión Python para fallback) ----
# Es idéntico al PROMPT_RESUMEN de mini-services/worker-cascade/index.ts.
# Garantiza que los subagentes de fallback generen resúmenes con el mismo formato
# que el Worker Bun (600-900 chars, 4 oraciones, sin secciones/listas/negritas).
PROMPT_RESUMEN_RIGIDO = """Lee el siguiente bloque de intercambios entre un Director y un agente.

Genera un resumen del bloque con estas reglas RÍGIDAS:

FORMATO OBLIGATORIO:
- Un solo párrafo de texto natural (sin secciones, sin listas, sin numeración).
- Longitud EXACTA entre 600 y 900 caracteres.
- Exactamente 4 oraciones, separadas por punto y seguido.
- Sin negritas, sin ALL CAPS, sin emojis.
- Sin "Decisiones destacadas:", sin "Tema central:", sin etiquetas.

ESTRUCTURA DE LAS 4 ORACIONES:
1. Tema central (qué se discutió en el bloque).
2. Decisiones principales tomadas (si no hay, decir "sin decisiones formales").
3. Temas específicos mencionados (2-3 keywords máximo).
4. Tipo de actividad (debugging/diseño/implementación/discusión).

EJEMPLO de resumen bien formado:
"Implementación del milestone H2 del plan v4.0 con intervención quirúrgica del EstadoGenerator para reducir el estado actual de 8 a 5 secciones. Se decidió eliminar D2 y D3 del ensamblado pero conservándolos en código, inyectar SubagentLauncher opcional con fallback regex, y añadir 12 auto-tests nuevos. Los temas principales fueron estado_generator, truncado inteligente y subagentes clasificación. La actividad predominante fue implementación con validación de tests reales."

PROHIBICIONES:
- No uses "Decisiones destacadas:" ni "Tema central:" ni etiquetas similares.
- No hagas listas con guiones ni numeración.
- No superes los 900 caracteres ni bajes de 600.
- No incluyas código ni rutas de archivos.

Bloque:
{bloque_content}

Resumen:"""

# -- Detección de pérdida de contexto (Sección 6 del spec v3.2) ----

LEXIC_TRIGGER_PHRASES: list[str] = [
    "ya te dije", "lo hablamos", "no repitas", "otra vez lo mismo",
    "estás olvidando", "ya no recuerdas", "por qué respondes eso si ya acordamos",
    "olvidaste", "no recuerdas que", "ya acordamos",
]

SELF_QUESTIONS: list[str] = [
    "¿Sé en qué archivo estoy trabajando?",
    "¿Sé qué decidimos sobre esto?",
    "¿Sé qué sigue?",
]

# -- v3.4: Patrones para links externos y clasificación por intención ----

import re as _re

# Patrón regex para detectar URLs http(s) en texto.
# Captura URLs completas (con esquido) para que web_reader las descargue.
# No captura URLs relativas ni fragmentos sueltos.
URL_PATTERN: _re.Pattern = _re.compile(
    r"\bhttps?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+\b",
    _re.IGNORECASE,
)

# Temas de intención para la Capa 2 (IntentionClassifier).
# Cada tema es una categoría de la intención del mensaje del Director.
# Centralizado en config.py para configuración sin tocar el código.
INTENTION_THEMES: dict[str, list[str]] = {
    "solicitud_documentacion": [
        "describe", "explica", "paso a paso", "dime que entiendes",
        "que entiendes", "resumen", "resume",
    ],
    "solicitud_implementacion": [
        "implementa", "ejecuta", "a ejecutar", "a implementar",
        "codifica", "programa", "desarrolla",
    ],
    "aprobacion": [
        "correcto", "aprobado", "ok", "adelante", "continua",
        "sigue", "procede",
    ],
    "rechazo": [
        "no estoy de acuerdo", "incorrecto", "no sirve",
        "no me gusta", "negado", "descarta",
    ],
    "correccion": [
        "no lo que te pedi", "mejor hacer", "en lugar de",
        "cambiemos", "no es eso",
    ],
    "consulta_estado": [
        "como vamos", "estado", "que falta", "donde quedamos",
        "progreso", "avance",
    ],
    "handoff": [
        "relee el worklog", "perdiste contexto", "ya te dije",
        "no repitas", "estas olvidando",
    ],
    "priorizacion": [
        "entrega primero", "necesito que", "primero haz",
        "prioriza", "urgente",
    ],
}

# Límites para el subagente discriminador (Capa 3)
DISCRIMINATOR_MAX_SUBTEMAS: int = 5
DISCRIMINATOR_MIN_EXCHANGES_PER_SUBTEMA: int = 2

# -- v3.5: Delegación de lectura de documentos adjuntos ----------------

# Umbral en tokens: documentos > DELEGATION_THRESHOLD_TOKENS se delegan al subagente
DELEGATION_THRESHOLD_TOKENS: int = 5000

# Porcentaje de contexto del agente: si está > 80% ocupado, delega aunque el doc sea mediano
DELEGATION_CONTEXT_LIMIT_PCT: int = 80

# Tamaño trivial: documentos < TRIVIAL_SIZE_TOKENS se incorporan directo (no delegar)
TRIVIAL_SIZE_TOKENS: int = 1000

# Tamaño máximo del resumen breve que devuelve el DocumentoIndexerSubagent
DOCUMENTO_INDEXER_RESUMEN_MAX_CHARS: int = 500

# Directorios para attachments (temporales y definitivos)
ATTACHMENTS_TEMP_DIR = WORKSPACE_ROOT / "download" / "uploads" / "temp"
ATTACHMENTS_INDEXED_DIR = WORKSPACE_ROOT / "download" / "uploads" / "indexed"

# -- v3.6: Particionado de documentos grandes (flujo de 3 niveles) ----------

# Umbral para activar el flujo de 3 niveles (N1 → N2×N → N3)
PARTITION_THRESHOLD_TOKENS: int = 30000

# Tamaño máximo que un subagente N2 puede procesar cómodamente
MAX_TOKENS_POR_SUBAGENTE_N2: int = 30000

# Límites de subagentes paralelos por tipo de tarea
MAX_SUBAGENTES_LECTURA_ARCHIVOS: int = 5
MAX_SUBAGENTES_BUSQUEDA_PUNTUAL: int = 8
MAX_SUBAGENTES_CLASIFICACION_PROFUNDA: int = 3  # N2 usa este límite

# El N2 hace clasificación profunda, así que usa el límite más restrictivo
MAX_SUBAGENTES_N2_PARALELOS: int = MAX_SUBAGENTES_CLASIFICACION_PROFUNDA  # = 3

# -- v3.6: JWT Bridge Server (mini HTTP server en sandbox) --------------------

# -- v4.0: ClasificadorSubagent (clase base OOP para subagentes) -------------

# Tamaño máximo de contexto (en tokens aprox) que se le pasa al subagente.
# Aplica a IntercambiosClasificadorSubagent (M3 D4/A1, M4, M7, M8).
CLASIFICADOR_MAX_CONTEXT_TOKENS: int = 15000

# Timeout en segundos para esperar la respuesta del subagente.
# Si se excede, el error sube al Director (no hay fallback silencioso).
CLASIFICADOR_TIMEOUT_SECONDS: int = 60

# Truncado inteligente del EstadoGenerator (M3 A1):
# ~16K de texto textual del tema activo + ~4K de resumen del contenido truncado.
# Las cifras son aproximadas, no rígidas.
ESTADO_TRUNCADO_TEXTUAL_TOKENS: int = 16000
ESTADO_TRUNCADO_RESUMEN_TOKENS: int = 4000

# Lote de intercambios que se le pasa al subagente de decisiones (M4).
DECISIONES_LOTE_SIZE: int = 30
DECISIONES_MAX_CONTEXT_TOKENS: int = 12000

# Subdivider (M7): nombre legible de subtemas vía subagente.
SUBDIVIDER_NAMER_MAX_CONTEXT_TOKENS: int = 2000
SUBDIVIDER_NAMER_MAX_PALABRAS: int = 5

# query_context (M8): límites de la consulta bajo demanda.
QUERY_MAX_RESULTS: int = 3
QUERY_MAX_RESPONSE_TOKENS: int = 5000
# v4.0 revisada: umbral para elegir modo directo vs distribuido.
# Si los bloques candidatos juntos superan este umbral, se usa modo distribuido.
QUERY_DIRECT_MODE_THRESHOLD_TOKENS: int = 100000

# ampliar_contexto (M9): umbrales para clasificar fuentes externas.
AMPLIAR_SMALL_FILE_THRESHOLD_TOKENS: int = 5000
AMPLIAR_URL_DOWNLOAD_TIMEOUT: int = 30
AMPLIAR_URL_MAX_SIZE_BYTES: int = 50_000_000

# -- v3.6: JWT Bridge Server (mini HTTP server en sandbox) --------------------

JWT_BRIDGE_SERVER_PORT: int = 8086
JWT_BRIDGE_SERVER_HOST: str = "0.0.0.0"  # accesible desde fuera del sandbox

# Ruta donde se persiste el JWT del Director (v3.6)
CREDENTIALS_DIR = Path.home() / ".czai"
CREDENTIALS_FILE = CREDENTIALS_DIR / "credentials.json"

# -- v3.7 (ciclo R1-R5, C-01): credencial del PROYECTO -------------------------
# La credencial VIAJA CON EL PROYECTO (sede en el proyecto) y sirve para
# actualizar el contexto desde CUALQUIER chat del proyecto sin exigir
# coincidencia con la credencial del chat activo; lo que viaja con el agente
# es su JWT de plataforma. Proyectada desde __file__ para portabilidad (NH21:
# sin rutas absolutas hardcodeadas). La lectura del gestor es en CASCADA
# proyecto -> home (ver client/credential_manager.py v3.7).
PROJECT_CREDENTIALS_FILE = Path(__file__).resolve().parent / ".czai" / "credentials.json"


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
    # -- Validación interna de config.py (atómico standalone) --------
    print("=== Validacion de config.py ===\n")

    # Test 1: límites v3.2 actualizados
    assert TOKEN_LIMITS.max_tokens_estado == 20_000, "max_tokens_estado debe ser 20K (v3.2)"
    assert TOKEN_LIMITS.carga_principal_max == 40_000, "carga_principal_max debe ser 40K (v3.2)"
    assert TOKEN_LIMITS.max_tokens_estado == 20_000
    print(f"[OK] Limites v3.2: estado={TOKEN_LIMITS.max_tokens_estado}, carga={TOKEN_LIMITS.carga_principal_max}")

    # Test 2: umbral de disparo
    expected_umbral = int(TOKEN_LIMITS.capacidad_util * 0.90)
    assert TOKEN_LIMITS.umbral_disparo_tokens == expected_umbral
    print(f"[OK] Umbral disparo: {TOKEN_LIMITS.umbral_disparo_tokens} tokens (90% de {TOKEN_LIMITS.capacidad_util})")

    # Test 3 (v6.11 F1): APIConfig se mudó a client/zai_config.py
    # Verificar que config.py NO contiene definiciones de Z.ai (solo referencias al test)
    _cfg_src = open(__file__, encoding="utf-8").read()
    # Excluir las lineas de este propio test de la verificacion
    _cfg_lines = [l for l in _cfg_src.split("\n") if not l.strip().startswith(("# Test 3", "assert", "_cfg_", "    #"))]
    _cfg_check = "\n".join(_cfg_lines)
    assert "chat.z.ai" not in _cfg_check, "config.py contiene URL de Z.ai fuera del test"
    print(f"[OK] config.py limpio: sin config de Z.ai (v6.11 F1)")

    # Test 4: conversiones chars
    assert TOKEN_LIMITS.max_chars_estado == int(20_000 * 3.5)
    assert TOKEN_LIMITS.max_chars_bloque == int(70_000 * 3.5)
    print(f"[OK] Chars: estado={TOKEN_LIMITS.max_chars_estado}, bloque={TOKEN_LIMITS.max_chars_bloque}")

    # Test 5: reglas temáticas cargadas
    assert len(DEFAULT_THEME_RULES) >= 7
    assert any(r.name == "general" for r in DEFAULT_THEME_RULES)
    print(f"[OK] Reglas tematicas: {len(DEFAULT_THEME_RULES)} reglas cargadas")

    # Test 6: disparadores léxicos y auto-preguntas
    assert len(LEXIC_TRIGGER_PHRASES) >= 5
    assert len(SELF_QUESTIONS) == 3
    print(f"[OK] Disparadores lexicos: {len(LEXIC_TRIGGER_PHRASES)} frases")
    print(f"[OK] Auto-preguntas: {len(SELF_QUESTIONS)} preguntas")

    # Test 7: rutas multiplataforma (v3.2 + Windows)
    # Las rutas deben ser objetos Path, no strings con barras
    assert isinstance(WORKSPACE_ROOT, Path)
    assert isinstance(WORKSPACE_OUTPUT_DIR, Path)
    assert isinstance(DOWNLOAD_OUTPUT_DIR, Path)
    assert isinstance(BROWSER_AUTH_STATE_PATH, Path)
    # WORKSPACE_OUTPUT_DIR debe estar dentro de WORKSPACE_ROOT
    assert WORKSPACE_OUTPUT_DIR.is_relative_to(WORKSPACE_ROOT) if hasattr(WORKSPACE_OUTPUT_DIR, "is_relative_to") else str(WORKSPACE_OUTPUT_DIR).startswith(str(WORKSPACE_ROOT))
    # BROWSER_AUTH_STATE_PATH debe ser un archivo dentro del workspace
    assert BROWSER_AUTH_STATE_PATH.name == ".browser_auth_state.json"
    # Soporta variable de entorno CZAI_WORKSPACE_DIR
    import os as _os
    _os.environ["CZAI_WORKSPACE_DIR"] = "/custom/workspace"
    _custom = _resolve_workspace_root()
    assert str(_custom) == "/custom/workspace" or str(_custom).replace("\\", "/") == "/custom/workspace"
    del _os.environ["CZAI_WORKSPACE_DIR"]
    print(f"[OK] Rutas multiplataforma: WORKSPACE_ROOT={WORKSPACE_ROOT}")
    print(f"  WORKSPACE_OUTPUT_DIR={WORKSPACE_OUTPUT_DIR}")
    print(f"  DOWNLOAD_OUTPUT_DIR={DOWNLOAD_OUTPUT_DIR}")

    # Test 8 (v3.4): URL_PATTERN detecta URLs
    urls = URL_PATTERN.findall(
        "Mira esto: https://example.com/doc y http://test.org/page?x=1"
    )
    assert len(urls) == 2, f"URL_PATTERN debe detectar 2 URLs: {urls}"
    assert urls[0] == "https://example.com/doc"
    assert urls[1] == "http://test.org/page?x=1"
    # No captura fragmentos sueltos
    urls2 = URL_PATTERN.findall("Esto no es URL: ftp://foo ni //example.com")
    assert len(urls2) == 0, f"No debe capturar URLs sin esquema http(s): {urls2}"
    print(f"[OK] URL_PATTERN: detecta {len(urls)} URLs correctamente")

    # Test 9 (v3.4): INTENTION_THEMES cargados
    assert len(INTENTION_THEMES) == 8, f"INTENTION_THEMES debe tener 8 temas: {len(INTENTION_THEMES)}"
    assert "solicitud_documentacion" in INTENTION_THEMES
    assert "aprobacion" in INTENTION_THEMES
    assert "rechazo" in INTENTION_THEMES
    assert "handoff" in INTENTION_THEMES
    assert all(len(kws) >= 4 for kws in INTENTION_THEMES.values()), \
        "Cada tema debe tener al menos 4 keywords"
    print(f"[OK] INTENTION_THEMES: {len(INTENTION_THEMES)} temas cargados")

    # Test 10 (v3.4): límites del discriminador
    assert DISCRIMINATOR_MAX_SUBTEMAS >= 2
    assert DISCRIMINATOR_MIN_EXCHANGES_PER_SUBTEMA >= 1
    print(f"[OK] Discriminador: max_subtemas={DISCRIMINATOR_MAX_SUBTEMAS}, min_exchanges={DISCRIMINATOR_MIN_EXCHANGES_PER_SUBTEMA}")

    # Test 11 (v3.5): constantes de delegación
    assert DELEGATION_THRESHOLD_TOKENS == 5000
    assert TRIVIAL_SIZE_TOKENS == 1000
    assert DELEGATION_CONTEXT_LIMIT_PCT == 80
    assert DOCUMENTO_INDEXER_RESUMEN_MAX_CHARS == 500
    print(f"[OK] Delegación: threshold={DELEGATION_THRESHOLD_TOKENS} tokens, trivial<{TRIVIAL_SIZE_TOKENS}")

    # Test 12 (v3.5): directorios de attachments
    assert ATTACHMENTS_TEMP_DIR.name == "temp"
    assert ATTACHMENTS_INDEXED_DIR.name == "indexed"
    print(f"[OK] Attachments dirs: temp={ATTACHMENTS_TEMP_DIR.name}, indexed={ATTACHMENTS_INDEXED_DIR.name}")

    # Test 13 (v3.6): constantes de particionado
    # v4.2 (decisión Director 2026-09-14): umbral bajado de 50000 a 30000 para
    # evitar timeout del Task tool en documentos 30K-50K tokens que caían en
    # "mediano" (1 subagente) y no terminaban a tiempo. Ahora van a "grande"
    # (3 lotes en paralelo).
    assert PARTITION_THRESHOLD_TOKENS == 30000
    assert MAX_TOKENS_POR_SUBAGENTE_N2 == 30000
    assert MAX_SUBAGENTES_N2_PARALELOS == 3
    print(f"[OK] Particionado: threshold={PARTITION_THRESHOLD_TOKENS}, max_tokens_n2={MAX_TOKENS_POR_SUBAGENTE_N2}, max_paralelos={MAX_SUBAGENTES_N2_PARALELOS}")

    # Test 14 (v3.6): JWT Bridge Server
    assert JWT_BRIDGE_SERVER_PORT == 8086
    assert JWT_BRIDGE_SERVER_HOST == "0.0.0.0"
    print(f"[OK] JWT Bridge: port={JWT_BRIDGE_SERVER_PORT}, host={JWT_BRIDGE_SERVER_HOST}")

    print("\n[PASS] config.py: todos los tests pasaron")
