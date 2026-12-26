# guardrails/ — motor único de enforcement en vuelo (v1.9)

## Qué es

El motor ÚNICO que convierte la Capa 3 del contrato (verificación programática
post-hoc) en **enforcement EN VUELO**: valida reglas del registro conciliado
`rules.yaml` en el momento de la operación (pre-commit de git, puertas de avance
del empaquetado, puerta de la ficha de conciliación `--ficha`) y bloquea o
registra según el veredicto. Es un solo motor reutilizable para todas las reglas
(decisión del Director, S112-S113): las reglas son DATOS (`rules.yaml`), no
código; añadir una regla que use los 9 validadores existentes no toca el motor
(nota v1.9: los validadores de trazabilidad/calidad/perímetro se añadieron a la
biblioteca en la v1.9.0 — excepción única documentada).

Motivación histórica (fallos REALES del ciclo v1.7 en producción):
1. Un Crítico aceptó el auto-veredicto del subagente sin evidencia de ejecución
   (juez y parte) → hoy lo impide GH-07 (veredicto desde ejecución mecánica).
2. Una entrega salió con un .zip con carpetas ausentes que la checklist no
   detectó porque verificaba ficheros modificados y no carpetas completas →
   hoy lo impide GH-06 (inventario recursivo ficheros Y carpetas
   zip-repo-manifiesto) y GH-03 (modificados vs incluidos).
   La estadística externa de que la mayoría de los proyectos de IA fracasan
   (el "94%" que se cita en foros) se menciona SOLO como motivación externa NO
   verificada en disco (NH25): nunca como criterio ni como evidencia del método.

## Propiedades E1-E4

- **E1 — fail-closed:** determinista que falla → VIOLACIÓN (bloqueo, exit 2);
  cualquier excepción interna del motor o de un validador → ERROR TÉCNICO
  (bloqueo, exit 2). Ningún fallo técnico deja pasar.
- **E2 — integridad del registro:** `verificar_hash_registro()` (SHA256) contra
  el hash conciliado (`--hash-esperado`); registro alterado → no arranca.
- **E3 — todo cable de rechazo:** `cargar_registro()` rechaza (ErrorRegistroInvalido)
  cualquier regla sin rechazo completo `{accion, mensaje, remediacion}`.
- **E4 — sin consultas al Director en vuelo:** las únicas acciones válidas del
  rechazo son `bloquear` y `duda`; una acción `preguntar_director` (o cualquier
  texto de rechazo que consulte al Director) invalida el registro.

## Semántica de veredictos

| Veredicto     | Significado                                  | Efecto                       |
|---|---|---|
| OK            | sin incidencia                               | continuar                    |
| VIOLACIÓN     | regla determinista incumplida                | bloquear (exit 2) + mensaje y remediación del registro |
| DUDA          | regla heurística coincidente                 | permitir + registrar en `audit.log` (JAMÁS bloquea) |
| ERROR TÉCNICO | excepción interna o registro inválido        | bloquear (exit 2), fail-closed |

La CLI imprime cada veredicto no-OK como
`GH-XX [VIOLACION|DUDA] mensaje. Remediación: ...` y sale `0` (todo OK o solo
dudas) o `2` (alguna VIOLACIÓN o ERROR TÉCNICO). Las DUDA quedan asentadas en
`guardrails/audit.log` con formato `ISO8601|regla_id|estado|mensaje`.

## Instalación (portabilidad dual, NH29)

```bash
bash guardrails/install.sh          # Linux (sandbox)
```
```powershell
powershell -File guardrails\install.ps1   # Windows (gemelo exacto)
```

Ambos: (1) verifican `python3`; (2) ejecutan `git config core.hooksPath
guardrails/hooks` desde la raíz del repo (detectada con `git rev-parse
--show-toplevel`); (3) `chmod +x` del hook (solo bash). **Paso post-clonado
(I.3.e): tras cada re-clonado vuelve a ejecutar el instalador** — `.git/config`
no viaja en las entregas. El motor y la biblioteca son Python 3 estándar sin
dependencias externas (parser YAML mínimo propio); el hook es un shim bash de
una línea que delega en `engine.py --staged`.

En vuelo, el pre-commit aplica a ficheros staged: `guardia_ruta` (GH-02 y
GH-04, con contenidos HEAD↔índice para los ficheros protegidos) y
`patron_advertencia` (GH-09/10/11 sobre el contenido staged). `guardia_comando`,
`comparacion_inventario` y `evidencia_requerida` requieren comando o
inventarios/evidencias del contexto de empaquetado: se invocan por API
(`engine.validar(regla, objetivo, contexto)`) en las puertas de avance del
flujo, no desde el hook.

## La puerta de la ficha de conciliación (v1.9)

Cada proyecto DCEPI lleva **una ficha de conciliación por proyecto y ciclo**
(`guardrails/registros/registro_conciliacion_<proyecto>_<ciclo>.yaml`): cada
tarea conciliada (id C-XX) con sus criterios de comprobación en el catálogo
CERRADO de cuatro tipos — presencia | ausencia | test_existente | inventario —
que la clase Python del motor interpreta (nada se ejecuta como shell libre; los
comandos de prueba solo corren si su prefijo está en
`comandos_permitidos` de la regla). El Director CONGELA la ficha al cerrar la C
y el motor verifica su SHA256 al cargar (`--hash-ficha`): ficha alterada no
arranca. La puerta ejecuta GH-12..GH-19 en orden canónico y aplica fail-closed:

```bash
# Gauntlet por elemento (pre): muestra cada criterio ejecutado
python3 guardrails/engine.py --rules guardrails/rules.yaml --hash-esperado <H>\
  --ficha guardrails/registros/registro_conciliacion_<proyecto>_<ciclo>.yaml \
  --hash-ficha <HF> --fase pre
# Puerta de empaquetado (final): contraste final mecánico incluido (GH-16);
# exige --evidencias (p. ej. critico_subagente) — sin verde no hay zip
python3 guardrails/engine.py --rules guardrails/rules.yaml --hash-esperado <H> \
  --ficha ... --hash-ficha <HF> --fase final --evidencias guardrails/registros/evidencias_<...>.yaml
```

Reglas de puerta: **GH-12** trazabilidad C→E (la spec cita toda la ficha),
**GH-13** E→P (todo criterio en alguna fase del plan, sin linealidad),
**GH-14** P→I (todo criterio con veredicto OK del Crítico), **GH-15** Gauntlet
desde la ficha congelada, **GH-16** contraste final mecánico, **GH-17** Crítico
subagente independiente (no se acepta autoveredicto), **GH-18** calidad
estática por umbrales (AST), **GH-19** perímetro del grafo quirúrgico. Los
ciclos de mantenimiento menor con orden completa del Director quedan exentos
de ficha (conciliación v1.9.0, P11).

## Conciliar una regla nueva (SOLO el Director)

1. El Director decide la regla en la conciliación (C) — vía NH28. Nadie más
   modifica `rules.yaml`.
2. Se añade la regla con estructura completa: `id, nh, descripcion, clase
   (determinista|heuristica), validador (uno de los 5), params, rechazo
   {accion: bloquear|duda, mensaje, remediacion}`. Si falta cualquier campo, el
   motor rechaza el registro entero (E3); si la acción consulta al Director, también (E4).
3. Se recalcula y publica el SHA256 del registro (`sha256sum guardrails/rules.yaml`)
   y el motor se lanza con `--hash-esperado` (E2).
4. Se añade el caso mínimo al Gauntlet (`guardrails/tests/`) y todo debe quedar verde.

## Regla de oro de consulta al Director

Motivos LEGÍTIMOS (en la conciliación, no en vuelo): (1) ambigüedad que impide
continuar; (2) bloqueo técnico no auto-remediable; (3) conflicto entre reglas
conciliadas. NUNCA preguntas de ejecución (cómo hacer lo ya conciliado): esas
se resuelven con el método, el contrato y el worklog. El motor no consulta
jamás en vuelo: duda = permitir + registrar (E4).

## Estructura

| Fichero | Papel |
|---|---|
| `engine.py` | motor único: `validar()`, `cargar_registro()` (E3/E4), `verificar_hash_registro()` (E2), CLI `--staged`, puerta `--ficha` (v1.9) |
| `validators.py` | biblioteca de 9 validadores: `guardia_ruta`, `guardia_comando`, `comparacion_inventario`, `evidencia_requerida`, `patron_advertencia` (v1.8) + `trazabilidad_registro`, `ejecucion_criterios`, `calidad_estatica`, `perimetro_grafo` (v1.9) (+ dataclass `Veredicto`) |
| `rules.yaml` | registro conciliado GH-01..GH-19 (solo el Director lo modifica, NH28) |
| `registros/` | fichas de conciliación congeladas por proyecto y ciclo + veredictos y evidencias del Gauntlet (v1.9) |
| `hooks/pre-commit` | shim bash → `engine.py --staged` |
| `install.sh` / `install.ps1` | instaladores gemelos (core.hooksPath + post-clonado I.3.e) |
| `report.py` | informe de audit.log: bloqueos vs dudas, tasa de duda, consultas en vuelo |
| `tests/` | Gauntlet de la E: 88 pruebas pytest (v1.9) |

## Métricas

```bash
python3 guardrails/report.py --audit guardrails/audit.log --consultas 0
```

El contador `--consultas` lo auto-declara el agente desde su worklog (objetivo
E4: 0 en vuelo). Ejecutar los tests: `python3 -m pytest guardrails/tests -v`.
