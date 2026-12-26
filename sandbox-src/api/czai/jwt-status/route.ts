import { NextResponse } from 'next/server';
import fs from 'fs';
import path from 'path';
import os from 'os';

// v3.7 (ciclo R1-R5, C-01): lectura de la credencial en CASCADA
// proyecto -> home, indicando la FUENTE ('proyecto'|'home'|null) y con
// validación RELAJADA (sin HTTP; formato de 3 segmentos; sin exigir
// coincidencia con el chat activo).
function resolverProyectoCzai(): string {
  const candidatos = [
    path.join(process.cwd(), 'contexto_zai'),
    process.cwd(),
  ];
  for (const c of candidatos) {
    try {
      if (fs.existsSync(path.join(c, 'config.py'))) return c;
    } catch {}
  }
  return path.join(process.cwd(), 'contexto_zai');
}

function leerSede(credsPath: string): { token?: string; email?: string } | null {
  try {
    if (!fs.existsSync(credsPath)) return null;
    return JSON.parse(fs.readFileSync(credsPath, 'utf-8'));
  } catch {
    return null;
  }
}

function formatoJwtOk(token: unknown): boolean {
  if (typeof token !== 'string' || !token) return false;
  const segmentos = token.split('.');
  return segmentos.length === 3 && segmentos.every((s) => s.trim().length > 0);
}

export async function GET() {
  try {
    const sedes: Array<{ ruta: string; fuente: 'proyecto' | 'home' }> = [
      { ruta: path.join(resolverProyectoCzai(), '.czai', 'credentials.json'), fuente: 'proyecto' },
      { ruta: path.join(os.homedir(), '.czai', 'credentials.json'), fuente: 'home' },
    ];
    for (const sede of sedes) {
      const creds = leerSede(sede.ruta);
      if (creds && creds.token) {
        return NextResponse.json({
          needs_jwt: !formatoJwtOk(creds.token),
          email: creds.email || '',
          fuente: sede.fuente,
          validacion: 'relajada',
        });
      }
    }
    return NextResponse.json({ needs_jwt: true, email: '', fuente: null, validacion: 'relajada' });
  } catch {
    return NextResponse.json({ needs_jwt: true, email: '', fuente: null, validacion: 'relajada' });
  }
}
