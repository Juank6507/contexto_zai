// contexto_zai/mini-services/worker-cascade/index.ts
// Worker Bun persistente (v7.9) — EJECUTOR MECÁNICO N1 de la cascada (spec v7.9 §3.4).
//
// v7.9 F3 (C-04/BC-04): el worker ya no es especializado en bloques. Es un
// ejecutor mecánico: prompt YA compuesto entra (POST /generate en el health
// server 8090) → texto sale. Sin composición ni validación en el worker.
// Los prompts de tarea migraron a los endpoints de bloques del daemon
// (F4/I-b); el canal propio fue retirado (el único canal del worker es la
// interfaz HTTP).
//
// Infraestructura interna INTACTA (factor 6, spec §8.7):
//   #2 — callLLM() con backoff exponencial [2,4,8,16,32,64]s y respeto del header Retry-After.
//   #3 — Cache por SHA256(model+sysPrompt+userPrompt) (lógica intacta; la
//        carpeta pasa a _llm_cache/ al retirarse el canal de bloques).
//   #5 — Modelo dual por env vars CZAI_MODEL_HEAVY/CZAI_MODEL_LIGHT.
//   LLMProvider + factory por env var (v7.0 F3) — transporte configurable
//        por plugin (MB si está, proxy APA si no).
//   Cola secuencial con ritmo anti-429 (delay configurable CZAI_GENERATE_DELAY_MS,
//        default 5000ms) para las llamadas del ejecutor.
//
// Modos de uso:
//   bun run index.ts                    → ejecutor mecánico: health server 8090 (GET /health + POST /generate).
//   bun run cli.ts generate "prompt"    → cliente: POST /generate → texto (ver cli.ts).
//
// Puerto: 8090 (health check HTTP en /health + POST /generate).
// Env vars:
//   CZAI_WORKSPACE_DIR         — directorio del workspace (default /home/z/my-project/contexto_recuperacion).
//   CZAI_LLM_PROVIDER          — transporte del ejecutor (default "zai"; "mb" cuando MB esté disponible).
//   CZAI_PROXY_URL             — URL del transporte (default http://localhost:3000/api/zai-proxy/v1/chat/completions).
//   CZAI_MODEL_HEAVY           — modelo heavy (default glm-4-plus).
//   CZAI_MODEL_LIGHT           — modelo light (default glm-4-flash).
//   CZAI_CACHE_DIR             — carpeta de cache de respuestas (default _llm_cache dentro del workspace).
//   CZAI_GENERATE_DELAY_MS     — ritmo anti-429 de la cola secuencial (default 5000).
//   CZAI_PING_ATTEMPTS / CZAI_PING_INTERVAL_MS — ping de arranque al transporte (6 × 20000ms).
// Cuando MB esté disponible, MBLLMProvider leerá sus propias env vars (CZAI_MB_URL, etc.).

import { readFileSync, writeFileSync, existsSync, mkdirSync } from "fs";
import { join } from "path";
import { createHash } from "crypto";

// ── LLMProvider: interfaz abstracta (v7.0 F3) ───────────────────
//
// Abstrae el acceso al LLM. La implementación concreta se elige por env var
// CZAI_LLM_PROVIDER. Default: "zai" (proxy APA interno del sandbox). Cuando
// MB esté disponible (v7.1), se añade MBLLMProvider.

interface LLMProvider {
  /** Devuelve el nombre del proveedor (para logs). */
  name(): string;
  /** Devuelve la URL del proxy (para logs y health check). */
  url(): string;
  /** Devuelve el modelo heavy (calidad). */
  modelHeavy(): string;
  /** Devuelve el modelo light (velocidad). */
  modelLight(): string;
  /** Hace una llamada HTTP al LLM con los mensajes dados. Devuelve el raw response. */
  callRaw(
    model: string,
    systemPrompt: string,
    userPrompt: string,
    fetchImpl?: typeof fetch
  ): Promise<{ content: string; status: number; retryAfterMs: number | null }>;
}

// ── ZaiLLMProvider: implementación concreta con proxy APA Zai ────

class ZaiLLMProvider implements LLMProvider {
  private readonly proxyUrl: string;
  private readonly modelHeavyName: string;
  private readonly modelLightName: string;

  constructor() {
    const DEFAULT_PROXY_URL = "http://localhost:3000/api/zai-proxy/v1/chat/completions";
    this.proxyUrl = process.env.CZAI_PROXY_URL || DEFAULT_PROXY_URL;
    this.modelHeavyName = process.env.CZAI_MODEL_HEAVY || "glm-4-plus";
    this.modelLightName = process.env.CZAI_MODEL_LIGHT || "glm-4-flash";
  }

  name(): string {
    return "zai-apa";
  }

  url(): string {
    return this.proxyUrl;
  }

  modelHeavy(): string {
    return this.modelHeavyName;
  }

  modelLight(): string {
    return this.modelLightName;
  }

  async callRaw(
    model: string,
    systemPrompt: string,
    userPrompt: string,
    fetchImpl: typeof fetch = globalThis.fetch
  ): Promise<{ content: string; status: number; retryAfterMs: number | null }> {
    const body = JSON.stringify({
      model,
      messages: [
        { role: "system", content: systemPrompt },
        { role: "user", content: userPrompt },
      ],
    });

    const resp = await fetchImpl(this.proxyUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
    });

    if (!resp.ok) {
      let retryAfterMs: number | null = null;
      const retryAfterHeader = resp.headers.get("retry-after");
      if (retryAfterHeader) {
        const parsed = parseInt(retryAfterHeader, 10);
        if (!isNaN(parsed)) retryAfterMs = parsed * 1000;
      }
      return { content: "", status: resp.status, retryAfterMs };
    }

    const data = await resp.json() as any;
    const content = data.choices?.[0]?.message?.content || "";
    if (!content) throw new Error("Respuesta vacía del LLM");
    return { content, status: 200, retryAfterMs: null };
  }
}

// ── Factory: elegir implementación por env var ───────────────────

function createLLMProvider(): LLMProvider {
  const provider = process.env.CZAI_LLM_PROVIDER || "zai";
  if (provider === "mb") {
    // v7.1: cuando MB esté disponible, devolver MBLLMProvider.
    throw new Error(
      "CZAI_LLM_PROVIDER=mb pero MBLLMProvider no está implementado todavía (v7.1). " +
      "Usa CZAI_LLM_PROVIDER=zai (default) o implementa MBLLMProvider."
    );
  }
  return new ZaiLLMProvider();
}

// Provider global — se construye una sola vez al arrancar.
const LLM = createLLMProvider();

// ── Configuración ──────────────────────────────────────────────
//
// v7.9 F3: canal propio de bloques retirado (C-04.k2/BC-04.2) — el worker
// ya no lee/escribe el canal de bloques ni la carpeta de respuestas
// asociada. La cache de respuestas (#3, lógica intacta) vive ahora en
// _llm_cache/ dentro del workspace (carpeta configurable, NH21).

const WORKSPACE_DIR = process.env.CZAI_WORKSPACE_DIR || "/home/z/my-project/contexto_recuperacion";
const CACHE_DIR = process.env.CZAI_CACHE_DIR || join(WORKSPACE_DIR, "_llm_cache");

const PORT = 8090;

// Aliases para no tocar el resto del código que usaba MODEL_HEAVY, MODEL_LIGHT, PROXY_URL.
const MODEL_HEAVY = LLM.modelHeavy();
const MODEL_LIGHT = LLM.modelLight();
const PROXY_URL = LLM.url();

// ── Configuración de backoff (#2) ──────────────────────────────
// Delays exponenciales para reintentar llamadas LLM que devuelven 429 o errores de red.
// Total máximo de espera: 126s (suma de todos los delays) si todos fallan.
const BACKOFF_DELAYS_MS = [2000, 4000, 8000, 16000, 32000, 64000]; // exponencial 2^n * 1000
const MAX_RETRIES = BACKOFF_DELAYS_MS.length; // = 6 → 7 intentos contando el inicial

function log(msg: string) {
  const ts = new Date().toISOString();
  console.log(`[${ts}] ${msg}`);
}

function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}

// ── Tipos ──────────────────────────────────────────────────────
//
// v7.9 F3: sin tipos del canal de bloques (PendingBlock retirado junto al
// canal propio). El ejecutor mecánico solo manipula prompts compuestos.

// ── Cache (#3) ─────────────────────────────────────────────────

function hashContent(content: string): string {
  return createHash("sha256").update(content).digest("hex").slice(0, 32);
}

function cachePath(model: string, systemPrompt: string, userPrompt: string): string {
  const key = `${model}::${systemPrompt}::${userPrompt}`;
  return join(CACHE_DIR, `${hashContent(key)}.txt`);
}

function readCache(model: string, systemPrompt: string, userPrompt: string): string | null {
  const p = cachePath(model, systemPrompt, userPrompt);
  if (!existsSync(p)) return null;
  try {
    return readFileSync(p, "utf-8");
  } catch {
    return null;
  }
}

function writeCache(model: string, systemPrompt: string, userPrompt: string, content: string): void {
  if (!existsSync(CACHE_DIR)) mkdirSync(CACHE_DIR, { recursive: true });
  const p = cachePath(model, systemPrompt, userPrompt);
  try {
    writeFileSync(p, content, "utf-8");
  } catch (e) {
    log(`  [cache] no se pudo escribir: ${e}`);
  }
}

// ── LLM con backoff exponencial (#2) + cache (#3) ──────────────

async function callLLMRaw(
  model: string,
  systemPrompt: string,
  userPrompt: string,
  fetchImpl: typeof fetch = globalThis.fetch
): Promise<{ content: string; status: number; retryAfterMs: number | null }> {
  // v7.0 F3: delega en el LLMProvider inyectado (default ZaiLLMProvider).
  // Antes de v7.0, esta función hacía la llamada HTTP directa a PROXY_URL.
  // Ahora enruta a través del provider, manteniendo el grafo de flujo.
  return LLM.callRaw(model, systemPrompt, userPrompt, fetchImpl);
}

async function callLLM(
  model: string,
  systemPrompt: string,
  userPrompt: string,
  opts: { cacheable?: boolean; tag?: string; fetchImpl?: typeof fetch; skipSleep?: boolean } = {}
): Promise<string> {
  const { cacheable = true, tag = "", fetchImpl, skipSleep = false } = opts;

  // #3 — Cache hit
  if (cacheable) {
    const cached = readCache(model, systemPrompt, userPrompt);
    if (cached !== null) {
      log(`  [cache HIT]${tag ? ` ${tag}` : ""} modelo=${model}`);
      return cached;
    }
  }

  // #2 — Backoff exponencial
  let lastError: Error | null = null;
  for (let attempt = 0; attempt <= MAX_RETRIES; attempt++) {
    if (attempt > 0) {
      // Si la respuesta anterior trajo Retry-After, respetarlo; si no, usar delay exponencial
      const delay = lastRetryAfterMs ?? BACKOFF_DELAYS_MS[attempt - 1];
      log(`  [retry]${tag ? ` ${tag}` : ""} intento ${attempt}/${MAX_RETRIES} esperando ${delay}ms`);
      if (!skipSleep) await sleep(delay);
      lastRetryAfterMs = null;
    }

    try {
      const result = await callLLMRaw(model, systemPrompt, userPrompt, fetchImpl);
      if (result.status === 200) {
        // #3 — Guardar en cache
        if (cacheable) writeCache(model, systemPrompt, userPrompt, result.content);
        return result.content;
      }
      if (result.status === 429) {
        lastRetryAfterMs = result.retryAfterMs;
        lastError = new Error(`HTTP 429: rate limit`);
        continue;
      }
      // Otros errores (5xx, 4xx) — reintentar igual, podría ser transitorio
      lastError = new Error(`HTTP ${result.status}`);
      continue;
    } catch (e: any) {
      lastError = e instanceof Error ? e : new Error(String(e));
      // Errores de red (fetch failed) — reintentar
      continue;
    }
  }

  throw lastError ?? new Error("callLLM falló tras reintentos");
}

let lastRetryAfterMs: number | null = null;

// ── Ejecutor mecánico: POST /generate (v7.9 F3) ────────────────
//
// Interfaz de ejecutor (C-04.k3/BC-04.3): prompt YA compuesto entra,
// texto sale. Sin composición, sin validación, sin baremos en el worker.
// El transporte es el LLMProvider configurable por env var (factory
// v7.0 F3, INTACTA — BC-04.4). La cola secuencial con ritmo anti-429
// (delay configurable, default 5000ms) espacia las llamadas para no
// saturar el servicio (informe de conciliación §3.1).

const GENERATE_DELAY_MS = parseInt(
  process.env.CZAI_GENERATE_DELAY_MS || "5000",
  10
);

let ultimaGeneracionMs = 0;

async function respetarRitmoCola(): Promise<void> {
  const ahora = Date.now();
  const transcurrido = ahora - ultimaGeneracionMs;
  if (ultimaGeneracionMs > 0 && transcurrido < GENERATE_DELAY_MS) {
    await sleep(GENERATE_DELAY_MS - transcurrido);
  }
  ultimaGeneracionMs = Date.now();
}

/**
 * Ejecuta un prompt ya compuesto y devuelve el texto generado.
 * v7.9 F3: entrada del ejecutor mecánico N1 — sin composición ni
 * validación (eso es del W3 y de los endpoints del daemon).
 */
async function handleGenerate(
  prompt: string,
  opts: { model?: string; fetchImpl?: typeof fetch } = {}
): Promise<string> {
  const model = opts.model || MODEL_HEAVY;
  await respetarRitmoCola();
  // systemPrompt vacío: el prompt llega YA compuesto (sin composición en
  // el worker). La cache (#3) y el backoff (#2) se aplican igual.
  const texto = await callLLM(model, "", prompt, {
    cacheable: true,
    tag: "generate",
    fetchImpl: opts.fetchImpl,
  });
  return texto;
}

// ── Health check HTTP + ejecutor mecánico (v7.9 F3) ────────────────
//
// v7.9 F3 (C-04.k1/C-04.k2/BC-04.1/BC-04.2): las funciones de tareas de
// bloques (worker1_resumen, worker2_extract_all, processBlock,
// markBlockProcessed, isBlockProcessed, readPendingBlocks) fueron
// RETIRADAS junto a su canal propio — sus prompts migran a los endpoints
// del daemon (/generar-resumen-bloque, /generar-extract-bloque, F4/I-b).
// El worker solo ejecuta prompts compuestos vía POST /generate.

async function startHealthServer(): Promise<void> {
  const server = Bun.serve({
    port: PORT,
    async fetch(req: Request): Promise<Response> {
      const url = new URL(req.url);
      if (url.pathname === "/health" || url.pathname === "/") {
        return new Response(
          JSON.stringify({
            status: "ok",
            version: "v7.9",
            rol: "ejecutor_mecanico_n1",
            generate: "POST /generate {prompt} -> {text}",
            models: { heavy: MODEL_HEAVY, light: MODEL_LIGHT },
            workspace: WORKSPACE_DIR,
          }),
          { headers: { "Content-Type": "application/json" } }
        );
      }
      // v7.9 F3 (C-04.k3/BC-04.3): interfaz de ejecutor — prompt compuesto
      // entra, texto sale. Sin composición ni validación en el worker.
      if (url.pathname === "/generate" && req.method === "POST") {
        try {
          const body = (await req.json()) as { prompt?: string; model?: string };
          const prompt = (body.prompt || "").trim();
          if (!prompt) {
            return new Response(
              JSON.stringify({ error: "Campo 'prompt' vacío o ausente" }),
              { status: 400, headers: { "Content-Type": "application/json" } }
            );
          }
          const texto = await handleGenerate(prompt, { model: body.model });
          return new Response(
            JSON.stringify({
              text: texto,
              model: body.model || MODEL_HEAVY,
            }),
            { headers: { "Content-Type": "application/json" } }
          );
        } catch (e: any) {
          log(`  [generate] error: ${e?.message || e}`);
          return new Response(
            JSON.stringify({ error: String(e?.message || e) }),
            { status: 502, headers: { "Content-Type": "application/json" } }
          );
        }
      }
      return new Response("Not Found", { status: 404 });
    },
  });
  log(`Health check en http://localhost:${PORT}/health — POST /generate disponible`);
  // Mantener referencia al server para que no sea GC'd
  void server;
}

// ── Main loop ──────────────────────────────────────────────────
//
// La función `main()` se define abajo (sección "Punto de entrada") para
// permitir que este archivo sea importado por tests sin ejecutar main() al
// cargar. Bun ejecuta `if (import.meta.main)` solo cuando es el entrypoint.

// ── Punto de entrada ────────────────────────────────────────────
//
// Si se ejecuta directamente (`bun index.ts` o `bun run cli.ts`), arranca
// el ejecutor mecánico. Si se importa desde tests u otros módulos, NO se
// ejecuta automáticamente (permite a los tests llamar a `main()`
// explícitamente).

async function main(): Promise<void> {
  log("=== Worker Cascade v7.9 — ejecutor mecánico N1 (POST /generate) ===");
  log(`Workspace: ${WORKSPACE_DIR}`);
  log(`Transporte: ${PROXY_URL} (provider=${LLM.name()})`);
  log(`Puerto: ${PORT}`);
  log(`Modelos: heavy=${MODEL_HEAVY} · light=${MODEL_LIGHT}`);
  log(`Cache dir: ${CACHE_DIR}`);
  log(`Backoff delays (ms): ${BACKOFF_DELAYS_MS.join(", ")}`);
  log(`Cola /generate: delay ${GENERATE_DELAY_MS}ms anti-429`);

  // Health check server (GET /health + POST /generate)
  await startHealthServer();

  // Ping al transporte con reintentos (infraestructura interna del plan
  // §1.3/spec §8.7 — evita el suicidio por carrera de credenciales al boot,
  // fix v6.8.2 F2/S32). Si agota, el ejecutor queda VIVO: las llamadas
  // /generate reintentarán con el backoff exponencial propio (#2) y la
  // cascada degenerará a N2 si el transporte sigue caído.
  const PING_ATTEMPTS = parseInt(process.env.CZAI_PING_ATTEMPTS || "6", 10);
  const PING_INTERVAL_MS = parseInt(
    process.env.CZAI_PING_INTERVAL_MS || "20000",
    10
  );
  let pingOk = false;
  for (let intento = 1; intento <= PING_ATTEMPTS; intento++) {
    try {
      const testResp = await fetch(PROXY_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          model: MODEL_HEAVY,
          messages: [{ role: "user", content: "test" }],
        }),
      });
      if (testResp.ok) {
        pingOk = true;
        log("Transporte: OK");
        break;
      }
      log(
        `Ping transporte intento ${intento}/${PING_ATTEMPTS}: HTTP ${testResp.status}`
      );
    } catch (e) {
      log(`Ping transporte intento ${intento}/${PING_ATTEMPTS}: ${e}`);
    }
    if (intento < PING_ATTEMPTS) await sleep(PING_INTERVAL_MS);
  }
  if (!pingOk) {
    log(
      `WARN: transporte no responde tras ${PING_ATTEMPTS} intentos — el ejecutor queda vivo; ` +
        "las llamadas reintentarán con backoff y la cascada degenerará a N2 si el transporte sigue caído."
    );
  }

  // El ejecutor mecánico queda VIVO sirviendo /generate (el flujo de
  // bloques propio del worker v6.x fue retirado en F3 — sin canal propio).
  log("Ejecutor mecánico listo: POST /generate {prompt} -> {text}.");
}

// Ejecutar `main()` solo si este archivo es el entrypoint directo.
// `import.meta.main` es la API de Bun para detectar esto.
if (import.meta.main) {
  main().catch((e) => {
    log(`FATAL: ${e}`);
    process.exit(1);
  });
}

// Exportaciones para tests E2E y CLI wrapper.
// v7.9 F3: bloque de exports limpiado — sin canal de bloques ni prompts de
// tarea (retirados con el canal propio; migran a los endpoints del daemon
// en F4/I-b).
export {
  // Funciones principales (ejecutor mecánico)
  main,
  callLLM,
  callLLMRaw,
  handleGenerate,
  startHealthServer,
  // Helpers de cache (#3)
  hashContent,
  cachePath,
  readCache,
  writeCache,
  // Constantes configurables
  MODEL_HEAVY,
  MODEL_LIGHT,
  BACKOFF_DELAYS_MS,
  MAX_RETRIES,
  PROXY_URL,
  PORT,
  WORKSPACE_DIR,
  CACHE_DIR,
  GENERATE_DELAY_MS,
  // Logger
  log,
};
