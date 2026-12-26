// Ubicacion: src/app/api/czai/control/status/route.ts -- GET del plano de control (C-04/C-05, ciclo R1-R5 v8.0).
//
// Disponibilidad MEDIDA EN CADA LECTURA por HTTP real (sin estados declarados,
// sin caché): los 4 elementos (devserver, proxy, worker, daemon — SIN N3) +
// deseado (única fuente .czai/plano_control.json, siembra por código si no
// existe) + reconciliación (el proxy NO se muestra "reconciliando": sigue al
// dev server — S40 c) + registro de evidencia de las últimas operaciones
// (cola acotada en .czai/plano_control_registro.json).
import { NextResponse } from 'next/server';
import {
  medirTodo,
  leerDeseado,
  calcularReconciliando,
  leerRegistro,
} from '@/lib/czai/control-plane';

export const dynamic = 'force-dynamic';

export async function GET() {
  try {
    const real = await medirTodo(); // HTTP real, medición fresca en cada lectura
    const deseado = leerDeseado();
    const body = {
      medido_en: new Date().toISOString(),
      real,
      deseado,
      reconciliando: calcularReconciliando(deseado, real),
      registro: leerRegistro(),
    };
    return NextResponse.json(body, {
      status: 200,
      headers: { 'Cache-Control': 'no-store' },
    });
  } catch (e) {
    return NextResponse.json(
      { error: `plano de control: fallo midiendo disponibilidad: ${String(e).slice(0, 200)}` },
      { status: 500 },
    );
  }
}
