# Spec v7.7 — 23 tickets sobre v7.6.1

**Versión:** 7.7
**Fecha:** 2026-12-13
**Previa:** v7.6.1 (commit `bda80c1`)
**Conciliación:** SHA256 `8b69e3ba843c1ef4cc26c139c04c34aa92657501331f9da04be9778f0cc4ef2d`

## 1. Propósito

Cerrar 23 desviaciones detectadas en v7.6.1 mediante baremo táctico con 5 dimensiones por ticket (severidad, presencia, ausencia, verificación funcional, regresión). 17 Alta, 5 Media, 1 Baja.

## 2. Los 23 tickets (ver baremo táctico para detalle)

P0-1 (source_sha256), P0-2 (computar hash), P1-1 (gate cobertura), P1-2 (no cobertura si coincide), P3-1 (collect_responses bajo demanda), P3-2 (eliminar P14), P4-1 (W3 invoca endpoints), P4-2 (cobertura_bloques en TIPO_A_ENDPOINT), P4-3 (4 endpoints generadores), P5-1 (P5 condicional), P8-1 (D7 una a una), P8-2 (no falso verde), LOG-1 (truncar log), LOG-2 (loguear N1/N2/N3), LOG-3 (vigilante sin falsos), CAS-1 (TIPO_A_ENDPOINT), CAS-2 (03 ausente detectado), END-1..END-5 (5 endpoints), GAU-1 (8 criterios gauntlet).

## 3. Factor 6 intacto
_ciclo_w3 cuerpo, PROMPT_FUSIONADO_W1W2W3, procesar_tarea, /elegir-opcion-contexto, platforms/, VigilanteWorkspace, RotatingFileHandler.

## 4. NH29 portabilidad dual
P1-P6 checklist.
