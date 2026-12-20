// contexto_zai/mini-services/worker-cascade/cli.ts
// Dispatcher CLI para el Worker Cascade v7.9 — ejecutor mecánico N1 (F3).
//
// QUÉ SOLUCIONA: el `index.ts` arranca automáticamente `main()` al importarlo,
// lo que impide soportar subcomandos como `--self-test` o `--help`.
// CÓMO LO HACE: este dispatcher lee `process.argv`, decide qué ejecutar, y
// delega al módulo adecuado:
//   - sin args / `run`        → index.ts (ejecutor mecánico: health server + POST /generate)
//   - `generate <prompt>`     → cliente: POST /generate al ejecutor vivo → imprime el texto
//   - `generate-stdin`        → cliente: cola de prompts compuestos por stdin (1 por línea,
//                               prompt_in → texto_out vía POST /generate)
//   - `--self-test` / `test`  → tests/self_test.ts (carga DINÁMICA: los tests legacy
//                               importan símbolos retirados en v7.9 F3)
//   - `--help` / `-h`         → muestra ayuda
//   - `--version` / `-v`      → muestra versión
//
// Uso:
//   bun run cli.ts                          → ejecutor mecánico (health server 8090)
//   bun run cli.ts generate "Resume esto…"  → POST /generate → texto
//   cat prompts.txt | bun run cli.ts generate-stdin
//   bun run cli.ts --help                   → muestra ayuda
//   bun run cli.ts --version                → muestra versión

import { createInterface } from "readline";
import { main } from "./index.ts";

const VERSION = "7.9.0";

// NH21: URL del ejecutor por env var (sin hardcoding).
const GENERATE_URL =
  process.env.CZAI_WORKER_GENERATE_URL || "http://localhost:8090/generate";

/** Cliente del ejecutor mecánico: prompt compuesto entra → texto sale. */
async function generarPorHttp(prompt: string): Promise<string> {
  const resp = await fetch(GENERATE_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt }),
  });
  if (!resp.ok) {
    throw new Error(`POST ${GENERATE_URL} HTTP ${resp.status}`);
  }
  const data = (await resp.json()) as { text?: string; error?: string };
  if (data.error) throw new Error(data.error);
  return data.text || "";
}

function showHelp(): void {
  console.log(`
Worker Cascade v${VERSION} — CZAI (ejecutor mecánico N1, v7.9 F3)

USO:
  bun run cli.ts [COMANDO]

COMANDOS:
  (sin args) / run      Ejecutor mecánico: health server 8090 (GET /health + POST /generate).
  generate <prompt>     Cliente: POST /generate al ejecutor vivo e imprime el texto generado.
  generate-stdin        Cliente: cola de prompts compuestos por stdin (1 por línea,
                        prompt_in → texto_out) enviados por POST /generate.
  --self-test, test     Tests legacy (carga dinámica; los tests v6.x importan símbolos
                        retirados en v7.9 F3 — ver informe de la intervención).
  --help, -h            Muestra esta ayuda.
  --version, -v         Muestra la versión.

ENV VARS:
  CZAI_WORKER_GENERATE_URL  URL del ejecutor (default: http://localhost:8090/generate).
  CZAI_WORKSPACE_DIR        Directorio del workspace (default: /home/z/my-project/contexto_recuperacion).
  CZAI_MODEL_HEAVY          Modelo heavy (default: glm-4-plus).
  CZAI_MODEL_LIGHT          Modelo light (default: glm-4-flash).
  CZAI_PROXY_URL            URL del transporte (default: http://localhost:3000/api/zai-proxy/v1/chat/completions).
  CZAI_LLM_PROVIDER         Transporte del ejecutor (default: zai; "mb" cuando MB esté disponible).
  CZAI_GENERATE_DELAY_MS    Ritmo anti-429 de la cola secuencial (default: 5000).

SALIDA:
  El ejecutor mecánico devuelve TEXTO generado por el transporte configurable:
  POST /generate {prompt} -> {text}. Sin composición ni validación en el worker.
`);
}

async function dispatch(): Promise<void> {
  const args = process.argv.slice(2);
  const cmd = args[0] || "run";

  switch (cmd) {
    case "--help":
    case "-h":
    case "help":
      showHelp();
      process.exit(0);
      break;

    case "--version":
    case "-v":
    case "version":
      console.log(`Worker Cascade v${VERSION}`);
      process.exit(0);
      break;

    case "--self-test":
    case "test":
    case "self-test": {
      // v7.9 F3: carga DINÁMICA — los tests legacy importan símbolos
      // retirados del worker (prompts de tarea migrados a los endpoints del
      // daemon en F4/I-b); un import estático rompería todo el dispatcher.
      const testMod = await import("./tests/self_test.ts");
      await testMod.runSelfTest();
      process.exit(0);
      break;
    }

    case "generate": {
      // Cliente del ejecutor mecánico: prompt compuesto → texto.
      const prompt = args.slice(1).join(" ").trim();
      if (!prompt) {
        console.error('Uso: bun run cli.ts generate "<prompt compuesto>"');
        process.exit(1);
      }
      try {
        const texto = await generarPorHttp(prompt);
        console.log(texto);
      } catch (e: any) {
        console.error(
          `generate falló: ${e?.message || e} — ¿está vivo el ejecutor? (bun run cli.ts run)`
        );
        process.exit(1);
      }
      break;
    }

    case "generate-stdin": {
      // Cola de prompts compuestos (prompt_in → texto_out): 1 prompt por
      // línea de stdin; para cada uno, POST /generate e impresión del texto.
      const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
      let idx = 0;
      let fallos = 0;
      for await (const linea of rl) {
        const prompt = linea.trim();
        if (!prompt) continue;
        idx++;
        try {
          const texto = await generarPorHttp(prompt);
          console.log(texto);
        } catch (e: any) {
          fallos++;
          console.error(
            `[generate-stdin] prompt ${idx} falló: ${e?.message || e}`
          );
        }
      }
      if (fallos > 0) process.exitCode = 1;
      break;
    }

    case "run":
    default:
      // Ejecutor mecánico: delega a index.ts main()
      await main();
      break;
  }
}

dispatch().catch((e) => {
  console.error(`FATAL: ${e?.message || e}`);
  process.exit(1);
});
