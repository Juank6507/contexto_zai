// Ubicacion: src/app/api/czai/control/set/route.ts -- POST del plano de control (C-04/C-05, ciclo R1-R5 v8.0).
//
// POST {elemento, accion(on|off)} — aplica el GATE conciliado:
//   * daemon ON ⇒ auto-enciende proxy+worker CON VERIFICACIÓN de health tras el
//     lanzamiento (lanzadores oficiales .encendido/lanzar_*.sh, spawn detached;
//     apagado por puerto con lsof).
//   * dev server OFF + daemon ON ⇒ RECHAZO HTTP 409 CON MOTIVO explícito (NUNCA
//     auto-encendido del dev server — precondición dura C-04).
//   * devserver ON/OFF desde la botonera ⇒ RECHAZO 409 (la botonera jamás toca
//     el dev server).
//   * proxy ON/OFF solo asienta el DESEADO (sin ejecutor propio; su estado real
//     sigue al dev server — S40 c).
// Todas las acciones (aplicadas y rechazadas) quedan registradas en el registro
// del plano (.czai/plano_control_registro.json, cola acotada).
import { NextRequest, NextResponse } from 'next/server';
import { ELEMENTOS, aplicarAccion, type Elemento } from '@/lib/czai/control-plane';

export const dynamic = 'force-dynamic';

export async function POST(request: NextRequest) {
  let elemento: string = '';
  let accion: string = '';
  try {
    const body = await request.json();
    elemento = String(body?.elemento ?? '');
    accion = String(body?.accion ?? '');
  } catch {
    return NextResponse.json(
      { ok: false, motivo: 'body JSON inválido: se espera {elemento, accion(on|off)}' },
      { status: 400 },
    );
  }

  if (!(ELEMENTOS as readonly string[]).includes(elemento)) {
    return NextResponse.json(
      {
        ok: false,
        motivo: `elemento desconocido: "${elemento}" (los elementos del plano son exactamente [${ELEMENTOS.join(', ')}] — 4, SIN N3)`,
      },
      { status: 400 },
    );
  }
  if (accion !== 'on' && accion !== 'off') {
    return NextResponse.json(
      { ok: false, motivo: `accion inválida: "${accion}" (solo "on"|"off")` },
      { status: 400 },
    );
  }

  try {
    const resultado = await aplicarAccion(elemento as Elemento, accion);
    return NextResponse.json(resultado, {
      status: resultado.status,
      headers: { 'Cache-Control': 'no-store' },
    });
  } catch (e) {
    return NextResponse.json(
      { ok: false, motivo: `fallo aplicando ${accion} a ${elemento}: ${String(e).slice(0, 200)}` },
      { status: 500 },
    );
  }
}
