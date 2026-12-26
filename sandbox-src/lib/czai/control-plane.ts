// Ubicacion: src/lib/czai/control-plane.ts -- Plano de control CZAI (C-04/C-05, ciclo R1-R5 v8.0).
//
// ÚNICA fuente del DESEADO: <proyecto>/.czai/plano_control.json (gitignored).
// Siembra por código si no existe: {devserver: ON, proxy: OFF, worker: OFF, daemon: OFF}
// (4 elementos, SIN N3 — el N3 lo lanza el propio agente y NO aparece en la botonera).
//
// Disponibilidad: MEDIDA POR HTTP REAL EN CADA LECTURA (sin estados declarados).
// Criterio del proxy N2 = el del arranque oficial E-09 (arranque_czai.ps1): GET
// /api/zai-proxy/v1/chat/completions montada ⇒ cualquier código != 404 (hoy 405,
// es ruta POST-only); 404 ⇒ NO montada; sin respuesta del dev server ⇒ OFF.
//   devserver: GET http://127.0.0.1:3000/            → disponible si 200
//   proxy:     GET .../api/zai-proxy/v1/chat/completions → disponible si != 404
//   worker N1: GET http://127.0.0.1:8090/health      → disponible si 200
//   daemon N2: GET http://127.0.0.1:8088/health      → disponible si 200
//
// Defectos S40 corregidos (C-04/C-05):
//   (a) lanzamiento = spawn DETACHED con fd de append del lanzador oficial
//       (.encendido/lanzar_*.sh — un solo camino; NO exec de Node vía /bin/sh).
//   (b) apagado POR PUERTO con lsof (worker 8090, daemon 8088; NO pkill por nombre).
//   (c) el proxy NO se muestra "reconciliando": no tiene ejecutor propio, su
//       estado real SIGUE al dev server.
//
// GATE (C-04, precondición dura): pedir daemon ON auto-enciende proxy+worker CON
// VERIFICACIÓN de health tras el lanzamiento; si el dev server está OFF ⇒ RECHAZO
// con motivo (NUNCA auto-encendido del dev server). Pedir devserver ON/OFF desde
// la botonera también se rechaza: la gestión del dev server es del entorno, la
// botonera jamás lo toca.
//
// Portabilidad (NH29 P1-P6): rutas proyectadas (sin hardcodeo salvo los puertos
// oficiales, que son constantes del servicio); .encendido/ se resuelve desde
// process.cwd() con fallback DECLARADO a la raíz del sandbox (los lanzadores
// viven fuera del proyecto). En la entrega Windows estas rutas .sh no aplican:
// esa mitad viaja como presencia de fuentes en contexto_zai/sandbox-src/
// (patrón E-08 del arranque oficial; equivalente PowerShell documentado).
// Codificación UTF-8 sin BOM en todos los archivos que escribe.

import fs from 'fs';
import path from 'path';
import { spawn, execFileSync } from 'child_process';

// -- Constantes del servicio (NH21: sin hardcodeo disperso) --------------------

export const ELEMENTOS = ['devserver', 'proxy', 'worker', 'daemon'] as const;
export type Elemento = (typeof ELEMENTOS)[number];

export type EstadoDeseado = 'ON' | 'OFF';
export type Deseado = Record<Elemento, EstadoDeseado>;

// Defaults R4 por estado físico (siembra; 4 elementos SIN N3).
export const DESEADO_SIEMBRA: Deseado = {
  devserver: 'ON',
  proxy: 'OFF',
  worker: 'OFF',
  daemon: 'OFF',
};

const PUERTO_DEVSERVER = 3000;
const PUERTO_WORKER = 8090;
const PUERTO_DAEMON = 8088;

// URLs reales de medición (por defecto; inyectables por parámetro para pruebas:
// apuntar el chequeo HTTP REAL a un puerto sin servicio NO es un mock de datos).
export const URLS_CHEQUEO: Record<Elemento, string> = {
  devserver: `http://127.0.0.1:${PUERTO_DEVSERVER}/`,
  proxy: `http://127.0.0.1:${PUERTO_DEVSERVER}/api/zai-proxy/v1/chat/completions`,
  worker: `http://127.0.0.1:${PUERTO_WORKER}/health`,
  daemon: `http://127.0.0.1:${PUERTO_DAEMON}/health`,
};

const TIMEOUT_HTTP_MS = 2500;

// Verificación de health tras el lanzamiento (daemon boot ≈ 25 s según S40).
const HEALTH_VERIFICACION: Record<'worker' | 'daemon', { intentos: number; pausaMs: number }> = {
  worker: { intentos: 20, pausaMs: 500 },
  daemon: { intentos: 30, pausaMs: 1000 },
};

// Lanzadores oficiales (un solo camino de lanzamiento — I-7).
// proxy NO tiene ejecutor propio (sigue al dev server); devserver NUNCA se
// lanza desde aquí (precondición dura C-04).
const LANZADORES: Partial<Record<Elemento, string>> = {
  worker: 'lanzar_worker.sh',
  daemon: 'lanzar_daemon.sh',
};

const LOGS_LANZADOR: Partial<Record<Elemento, string>> = {
  worker: 'worker.log',
  daemon: 'daemon.log',
};

// Apagado por puerto (defecto S40 b corregido): worker 8090, daemon 8088.
const PUERTOS_APAGADO: Partial<Record<Elemento, number>> = {
  worker: PUERTO_WORKER,
  daemon: PUERTO_DAEMON,
};

const REGISTRO_MAX = 30; // cola acotada de evidencia de las últimas operaciones

// -- Resolución de rutas (portable, NH21) --------------------------------------

export function resolverProyectoCzai(): string {
  const candidatos = [path.join(process.cwd(), 'contexto_zai'), process.cwd()];
  for (const c of candidatos) {
    try {
      if (fs.existsSync(path.join(c, 'config.py'))) return c;
    } catch {}
  }
  return path.join(process.cwd(), 'contexto_zai');
}

// .encendido/ vive en la RAÍZ del sandbox (fuera del proyecto). Fallback
// absoluto DECLARADO: solo si el cwd no lo expone (portabilidad documentada
// en la cabecera; en la entrega Windows no aplica — patrón E-08).
function resolverEncendido(): string {
  const candidatos = [process.cwd(), '/home/z/my-project'];
  for (const c of candidatos) {
    try {
      if (fs.existsSync(path.join(c, '.encendido'))) return path.join(c, '.encendido');
    } catch {}
  }
  return path.join('/home/z/my-project', '.encendido');
}

function rutaPlano(): string {
  return path.join(resolverProyectoCzai(), '.czai', 'plano_control.json');
}

function rutaRegistro(): string {
  return path.join(resolverProyectoCzai(), '.czai', 'plano_control_registro.json');
}

// -- Deseado (única fuente; siembra por código si no existe) --------------------

function esDeseadoValido(d: unknown): d is Deseado {
  if (typeof d !== 'object' || d === null) return false;
  const claves = Object.keys(d as object).sort();
  const esperadas = [...ELEMENTOS].sort();
  if (claves.length !== esperadas.length || claves.some((k, i) => k !== esperadas[i])) return false;
  return ELEMENTOS.every((e) => (d as Record<string, unknown>)[e] === 'ON' || (d as Record<string, unknown>)[e] === 'OFF');
}

export function sembrarDeseadoSiHaceFalta(): void {
  const ruta = rutaPlano();
  if (fs.existsSync(ruta)) return;
  fs.mkdirSync(path.dirname(ruta), { recursive: true });
  fs.writeFileSync(ruta, JSON.stringify(DESEADO_SIEMBRA, null, 2) + '\n', 'utf-8');
}

export function leerDeseado(): Deseado {
  sembrarDeseadoSiHaceFalta();
  const ruta = rutaPlano();
  try {
    const crudo = JSON.parse(fs.readFileSync(ruta, 'utf-8'));
    if (esDeseadoValido(crudo)) return crudo;
  } catch {}
  // Auto-curación: gramática inválida o claves extra (p. ej. un N3 inyectado)
  // ⇒ re-siembra con los defaults R4 exactos (4 elementos SIN N3).
  fs.writeFileSync(ruta, JSON.stringify(DESEADO_SIEMBRA, null, 2) + '\n', 'utf-8');
  return { ...DESEADO_SIEMBRA };
}

export function escribirDeseado(deseado: Deseado): void {
  if (!esDeseadoValido(deseado)) {
    throw new Error(`deseado inválido: debe tener exactamente [${ELEMENTOS.join(', ')}] con valores ON|OFF`);
  }
  sembrarDeseadoSiHaceFalta();
  fs.writeFileSync(rutaPlano(), JSON.stringify(deseado, null, 2) + '\n', 'utf-8');
}

// -- Registro de evidencia (cola acotada en .czai/) -----------------------------

export type EntradaRegistro = {
  ts: string;
  elemento: Elemento;
  accion: 'on' | 'off';
  resultado: 'ok' | 'rechazado' | 'error';
  motivo: string;
  detalle?: string;
};

export function leerRegistro(): EntradaRegistro[] {
  try {
    const datos = JSON.parse(fs.readFileSync(rutaRegistro(), 'utf-8'));
    return Array.isArray(datos.entradas) ? datos.entradas : [];
  } catch {
    return [];
  }
}

export function registrarEvidencia(entrada: EntradaRegistro): void {
  try {
    const previas = leerRegistro();
    const entradas = [entrada, ...previas].slice(0, REGISTRO_MAX);
    fs.mkdirSync(path.dirname(rutaRegistro()), { recursive: true });
    fs.writeFileSync(rutaRegistro(), JSON.stringify({ entradas }, null, 2) + '\n', 'utf-8');
  } catch {
    // el registro es evidencia, no flujo crítico: nunca bloquea la operación
  }
}

// -- Medición REAL de disponibilidad (HTTP real en cada llamada) ----------------

export type Medicion = {
  disponible: boolean;
  codigo: number | null;
  detalle: string;
};

async function httpCodigo(url: string, timeoutMs: number = TIMEOUT_HTTP_MS): Promise<{ codigo: number | null; detalle: string }> {
  try {
    const res = await fetch(url, {
      method: 'GET',
      redirect: 'manual',
      signal: AbortSignal.timeout(timeoutMs),
      headers: { 'user-agent': 'czai-control-plane' },
      cache: 'no-store',
    });
    return { codigo: res.status, detalle: `HTTP ${res.status}` };
  } catch (e) {
    return { codigo: null, detalle: `sin respuesta (${String(e).slice(0, 120)})` };
  }
}

export async function medirDisponibilidad(
  elemento: Elemento,
  urlsChequeo: Partial<Record<Elemento, string>> = {},
): Promise<Medicion> {
  const url = urlsChequeo[elemento] || URLS_CHEQUEO[elemento];
  const { codigo, detalle } = await httpCodigo(url);
  switch (elemento) {
    case 'devserver':
      return { disponible: codigo === 200, codigo, detalle: `GET ${url} → ${detalle}` };
    case 'proxy':
      // Criterio E-09 del arranque oficial: montada ⇒ != 404 (hoy 405, ruta POST-only).
      return { disponible: codigo !== null && codigo !== 404, codigo, detalle: `GET ${url} → ${detalle}` };
    case 'worker':
    case 'daemon':
      return { disponible: codigo === 200, codigo, detalle: `GET ${url} → ${detalle}` };
  }
}

export async function medirTodo(
  urlsChequeo: Partial<Record<Elemento, string>> = {},
): Promise<Record<Elemento, Medicion>> {
  const pares = await Promise.all(
    ELEMENTOS.map(async (e) => [e, await medirDisponibilidad(e, urlsChequeo)] as const),
  );
  return Object.fromEntries(pares) as Record<Elemento, Medicion>;
}

// Reconciliación SOLO por lectura real: deseado != medido ⇒ reconciliando.
// Excepción C-04/S40 (c): el proxy NO se muestra "reconciliando" (no tiene
// ejecutor propio; su estado real sigue al dev server).
export function calcularReconciliando(deseado: Deseado, real: Record<Elemento, Medicion>): Record<Elemento, boolean> {
  const recon = {} as Record<Elemento, boolean>;
  for (const e of ELEMENTOS) {
    const estadoReal = real[e].disponible ? 'ON' : 'OFF';
    recon[e] = e === 'proxy' ? false : deseado[e] !== estadoReal;
  }
  return recon;
}

// -- GATE (C-04): decisión pura, testeable a nivel de función -------------------

export type PasoGate = { elemento: Elemento; operacion: 'lanzar' | 'verificar' | 'nada'; motivo: string };

export type PlanGate = {
  permitido: boolean;
  motivoRechazo: string;
  pasos: PasoGate[];
};

export function planGate(
  elemento: Elemento,
  accion: 'on' | 'off',
  real: Record<Elemento, Medicion>,
): PlanGate {
  const devserverON = real.devserver.disponible;
  const rechazo = (motivo: string): PlanGate => ({ permitido: false, motivoRechazo: motivo, pasos: [] });

  if (elemento === 'devserver') {
    // C-04 precondición dura: NUNCA auto-encendido del dev server; tampoco
    // apagado desde la botonera (es la precondición de todo el plano).
    return rechazo(
      accion === 'on'
        ? 'precondición dura C-04: no auto-encendido del dev server (su gestión es del entorno, jamás de la botonera)'
        : 'precondición dura C-04: la botonera no apaga el dev server (es la precondición del plano y del daemon)',
    );
  }

  if (elemento === 'proxy') {
    // El proxy no tiene ejecutor propio: sigue al dev server. ON/OFF solo
    // escriben el DESEADO; si el dev server está OFF no hay nada que seguir.
    if (accion === 'on' && !devserverON) {
      return rechazo('proxy sigue al dev server: dev server OFF ⇒ no hay ruta N2 que reconciliar');
    }
    return {
      permitido: true,
      motivoRechazo: '',
      pasos: [
        {
          elemento: 'proxy',
          operacion: accion === 'on' ? 'verificar' : 'nada',
          motivo: 'proxy sin ejecutor propio: su estado real sigue al dev server (S40 c)',
        },
      ],
    };
  }

  if (elemento === 'daemon' && accion === 'on') {
    if (!devserverON) {
      return rechazo(
        'precondición dura C-04: daemon ON exige dev server ON (no auto-encendido del dev server)',
      );
    }
    const pasos: PasoGate[] = [];
    // Auto-encendido del proxy: si el dev server está ON la ruta N2 viene con
    // él; solo queda VERIFICAR que la ruta está montada (health real).
    pasos.push({
      elemento: 'proxy',
      operacion: 'verificar',
      motivo: real.proxy.disponible
        ? 'proxy ya montado en el dev server (medido ON)'
        : 'GATE: verificar ruta N2 montada en el dev server tras el encendido',
    });
    if (!real.worker.disponible) {
      pasos.push({ elemento: 'worker', operacion: 'lanzar', motivo: 'GATE: worker OFF ⇒ auto-encendido con lanzador oficial + health' });
    } else {
      pasos.push({ elemento: 'worker', operacion: 'verificar', motivo: 'GATE: worker ya ON (medido) ⇒ verificar health' });
    }
    pasos.push({ elemento: 'daemon', operacion: 'lanzar', motivo: 'GATE: lanzar daemon con lanzador oficial + health tras boot' });
    return { permitido: true, motivoRechazo: '', pasos };
  }

  // worker on/off, daemon off, resto: sin precondiciones adicionales.
  return { permitido: true, motivoRechazo: '', pasos: [] };
}

// -- Lanzamiento y apagado (defectos S40 a/b corregidos) ------------------------

export function lanzar(elemento: 'worker' | 'daemon'): { ok: boolean; detalle: string } {
  const nombre = LANZADORES[elemento];
  if (!nombre) return { ok: false, detalle: `sin lanzador oficial para ${elemento}` };
  const lanzador = path.join(resolverEncendido(), nombre);
  if (!fs.existsSync(lanzador)) {
    return { ok: false, detalle: `lanzador oficial ausente: ${lanzador}` };
  }
  try {
    // (S40 a corregido) spawn DETACHED con fd de APPEND sobre el log oficial;
    // sin exec de Node vía /bin/sh: el hijo sobrevive al request (unref).
    const logPath = path.join(resolverEncendido(), LOGS_LANZADOR[elemento] || `${elemento}.log`);
    const fd = fs.openSync(logPath, 'a');
    const hijo = spawn('/bin/bash', [lanzador], {
      detached: true,
      stdio: ['ignore', fd, fd],
      env: process.env,
    });
    hijo.unref();
    try {
      fs.closeSync(fd); // el hijo conserva su dup del fd
    } catch {}
    return { ok: true, detalle: `spawn detached de ${lanzador} (pid ${hijo.pid ?? '?'}, log ${logPath})` };
  } catch (e) {
    return { ok: false, detalle: `fallo del lanzamiento: ${String(e).slice(0, 160)}` };
  }
}

export async function apagarPorPuerto(puerto: number): Promise<{ ok: boolean; detalle: string }> {
  // (S40 b corregido) apagado POR PUERTO: pkill por nombre no funciona tras el
  // exec del lanzador (el cmdline real es bun/python, no el lanzador).
  try {
    const salida = execFileSync('lsof', ['-t', '-i', `tcp:${puerto}`], { encoding: 'utf-8', timeout: 5000 });
    const pids = salida.split('\n').map((s) => s.trim()).filter((s) => /^\d+$/.test(s));
    if (pids.length === 0) return { ok: true, detalle: `puerto ${puerto} ya libre (sin pids)` };
    for (const pid of pids) {
      try {
        process.kill(Number(pid), 'SIGTERM');
      } catch {}
    }
    // gracia y SIGKILL si sobreviven
    const t0 = Date.now();
    while (Date.now() - t0 < 3000) {
      const restan = execFileSync('lsof', ['-t', '-i', `tcp:${puerto}`], { encoding: 'utf-8', timeout: 5000 }).trim();
      if (!restan) return { ok: true, detalle: `puerto ${puerto} liberado (SIGTERM a pids ${pids.join(',')})` };
      await esperar(300);
    }
    for (const pid of pids) {
      try {
        process.kill(Number(pid), 'SIGKILL');
      } catch {}
    }
    return { ok: true, detalle: `puerto ${puerto}: SIGKILL a pids ${pids.join(',')} tras superar la gracia` };
  } catch (e) {
    const msg = String(e).slice(0, 160);
    if (msg.includes('status 1')) return { ok: true, detalle: `puerto ${puerto} ya libre (lsof sin salida)` };
    return { ok: false, detalle: `apagado por puerto ${puerto} falló: ${msg}` };
  }
}

async function verificarHealthTrasLanzamiento(
  elemento: 'worker' | 'daemon',
  urlsChequeo: Partial<Record<Elemento, string>> = {},
): Promise<Medicion> {
  const { intentos, pausaMs } = HEALTH_VERIFICACION[elemento];
  let ultima: Medicion = { disponible: false, codigo: null, detalle: 'sin intentos' };
  for (let i = 0; i < intentos; i++) {
    ultima = await medirDisponibilidad(elemento, urlsChequeo);
    if (ultima.disponible) return ultima;
    await esperar(pausaMs);
  }
  return ultima;
}

// espera asíncrona (no bloquea el event loop del dev server)
function esperar(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}

// -- Operación principal (la usa POST /api/czai/control/set) ---------------------

export type ResultadoAccion = {
  status: 200 | 409 | 500;
  ok: boolean;
  elemento: Elemento;
  accion: 'on' | 'off';
  deseado: Deseado;
  motivo: string;
  detalle: string;
  real?: Record<Elemento, Medicion>;
};

export async function aplicarAccion(
  elemento: Elemento,
  accion: 'on' | 'off',
  urlsChequeo: Partial<Record<Elemento, string>> = {},
): Promise<ResultadoAccion> {
  const real = await medirTodo(urlsChequeo);
  const plan = planGate(elemento, accion, real);

  if (!plan.permitido) {
    registrarEvidencia({
      ts: new Date().toISOString(),
      elemento,
      accion,
      resultado: 'rechazado',
      motivo: plan.motivoRechazo,
      detalle: `medición real: devserver=${real.devserver.disponible ? 'ON' : 'OFF'}, worker=${real.worker.disponible ? 'ON' : 'OFF'}, daemon=${real.daemon.disponible ? 'ON' : 'OFF'}, proxy=${real.proxy.disponible ? 'ON' : 'OFF'}`,
    });
    return {
      status: 409,
      ok: false,
      elemento,
      accion,
      deseado: leerDeseado(),
      motivo: plan.motivoRechazo,
      detalle: 'acción RECHAZADA por el GATE (el deseado queda intacto)',
      real,
    };
  }

  const partes: string[] = [];
  let fallo = false;

  try {
    // 1) el DESEADO se asienta PRIMERO (única fuente de la intención).
    const deseado = leerDeseado();
    deseado[elemento] = accion === 'on' ? 'ON' : 'OFF';
    escribirDeseado(deseado);
    partes.push(`deseado.${elemento}=${deseado[elemento]}`);

    // 2) ejecución de los pasos del GATE (solo worker/daemon tienen ejecutor).
    for (const paso of plan.pasos) {
      if (paso.operacion === 'lanzar' && (paso.elemento === 'worker' || paso.elemento === 'daemon')) {
        const l = lanzar(paso.elemento);
        partes.push(`${paso.elemento}: ${l.detalle}`);
        if (!l.ok) {
          fallo = true;
          continue;
        }
        const health = await verificarHealthTrasLanzamiento(paso.elemento, urlsChequeo);
        partes.push(`${paso.elemento} health: ${health.detalle}`);
        if (!health.disponible) fallo = true;
      } else if (paso.operacion === 'verificar') {
        const m = await medirDisponibilidad(paso.elemento, urlsChequeo);
        partes.push(`${paso.elemento} verificación: ${m.detalle}`);
        if (!m.disponible) fallo = true;
      }
    }

    // 3) apagado por puerto para worker off / daemon off (S40 b corregido).
    if (accion === 'off') {
      const puerto = PUERTOS_APAGADO[elemento];
      if (puerto) {
        const ap = await apagarPorPuerto(puerto);
        partes.push(`${elemento} apagado por puerto ${puerto}: ${ap.detalle}`);
        if (!ap.ok) fallo = true;
      }
    }
  } catch (e) {
    fallo = true;
    partes.push(`error: ${String(e).slice(0, 160)}`);
  }

  const resultado: ResultadoAccion = {
    status: fallo ? 500 : 200,
    ok: !fallo,
    elemento,
    accion,
    deseado: leerDeseado(),
    motivo: '',
    detalle: partes.join(' | ') || 'sin pasos',
    real: await medirTodo(urlsChequeo),
  };
  registrarEvidencia({
    ts: new Date().toISOString(),
    elemento,
    accion,
    resultado: resultado.ok ? 'ok' : 'error',
    motivo: resultado.motivo || (resultado.ok ? 'acción aplicada' : 'acción falló tras ejecutarse'),
    detalle: resultado.detalle.slice(0, 400),
  });
  return resultado;
}
