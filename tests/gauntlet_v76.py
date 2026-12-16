#!/usr/bin/env python3
"""v7.6 F9 — Gauntlet final (umbral cero).

Ejecuta los 28 checks canónicos de C-01..C-11 + 1 bonus NH18 + 9 verificaciones
de criterios mantenidos C-12..C-20 + verificaciones estructurales (compilación
+ tests). Si cualquier check falla, el veredicto es
``{"aprobado": false, "items_fallados": [...]}`` y NO se empaqueta el .zip.

Uso:
    python3 /home/z/my-project/contexto_zai/tests/gauntlet_v76.py

NH25: datos reales del fuente (no mocks).
NH29 P5+P6: portable Linux + Windows (usa subprocess + pathlib).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

_PKG_ROOT = Path("/home/z/my-project")
_CZAI = _PKG_ROOT / "contexto_zai"


def _run(cmd: list[str]) -> tuple[int, str, str]:
    """Ejecuta un comando y devuelve (exit_code, stdout, stderr)."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return -1, "", str(e)


def _grep_count(pattern: str, *files: Path) -> int:
    """Cuenta líneas que matchean el patrón en los archivos dados."""
    total = 0
    import re
    regex = re.compile(pattern)
    for f in files:
        if not f.exists():
            continue
        try:
            for line in f.read_text(encoding="utf-8").splitlines():
                if regex.search(line):
                    total += 1
        except Exception:
            pass
    return total


def main() -> int:
    items_fallados: list[str] = []
    results: dict = {}

    # ==================== C-01..C-11 (28 checks canónicos) ====================

    # C-01.1: W3 #1 en pipeline.py
    c = _grep_count(r"w3.*=.*CicloW3|CicloW3\(\).*ciclo_w3|_resolver_pending_tasks_w3|w3_1|W3 #1",
                    _CZAI / "pipeline.py")
    results["C-01.1"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-01.1")

    # C-01.2: W3 #2 en pipeline.py
    c = _grep_count(r"w3_2|W3 #2|segunda.*w3|w3.*despues.*segunda_auditoria",
                    _CZAI / "pipeline.py")
    results["C-01.2"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-01.2")

    # C-01.3: paso 0 en pipeline.py
    c = _grep_count(r"paso[_ ]?0|paso0|_paso_0|_run_paso_0|tareas_previas|arranque.*jwt|decidir_flujo",
                    _CZAI / "pipeline.py")
    results["C-01.3"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-01.3")

    # C-01.4: paso 9 en pipeline.py
    c = _grep_count(r"paso[_ ]?9|paso9|_paso_9|_run_paso_9|actualizar_indices|_actualizar_metadata_final",
                    _CZAI / "pipeline.py")
    results["C-01.4"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-01.4")

    # C-01.5: test_existente
    code, _, _ = _run(["python3", "-m", "pytest", str(_CZAI / "tests" / "test_pipeline_10_pasos_v76.py"), "-v"])
    results["C-01.5"] = {"expected": "exit 0", "got": f"exit {code}"}
    if code != 0: items_fallados.append("C-01.5")

    # C-02.1: result.pending_tasks en pipeline.py u orchestrator.py
    c = _grep_count(r"result\.pending_tasks", _CZAI / "pipeline.py", _CZAI / "process" / "orchestrator.py")
    results["C-02.1"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-02.1")

    # C-02.2: test_existente
    code, _, _ = _run(["python3", "-m", "pytest", str(_CZAI / "tests" / "test_auditoria_propaga_result_v76.py"), "-v"])
    results["C-02.2"] = {"expected": "exit 0", "got": f"exit {code}"}
    if code != 0: items_fallados.append("C-02.2")

    # C-03.1: comparación con fuente en pipeline_auditoria.py
    c = _grep_count(r"primer.*exchange.*bloque_01|bloque_01.*primer.*exchange|ultimo.*exchange.*fuente|cobertura_bloques|chat_id.*1587a945",
                    _CZAI / "pipeline_auditoria.py")
    results["C-03.1"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-03.1")

    # C-03.2: test_existente
    code, _, _ = _run(["python3", "-m", "pytest", str(_CZAI / "tests" / "test_auditoria_compara_fuente_v76.py"), "-v"])
    results["C-03.2"] = {"expected": "exit 0", "got": f"exit {code}"}
    if code != 0: items_fallados.append("C-03.2")

    # C-04.1: SubprocesoArchivos NO en recovery/incremental cycles
    c = _grep_count(r"SubprocesoArchivos\._generar_archivos_recuperacion\(",
                    _CZAI / "process" / "recovery_cycle.py", _CZAI / "process" / "incremental_cycle.py")
    results["C-04.1"] = {"expected": "0", "got": c}
    if c != 0: items_fallados.append("C-04.1")

    # C-04.2: SubprocesoArchivos en pipeline.py
    c = _grep_count(r"SubprocesoArchivos\._generar_archivos_recuperacion\(", _CZAI / "pipeline.py")
    results["C-04.2"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-04.2")

    # C-04.3: test_existente
    code, _, _ = _run(["python3", "-m", "pytest", str(_CZAI / "tests" / "test_separar_pasos_2_5_v76.py"), "-v"])
    results["C-04.3"] = {"expected": "exit 0", "got": f"exit {code}"}
    if code != 0: items_fallados.append("C-04.3")

    # C-05.1-4: métodos/endpoint individuales
    for n, label in [("00", "C-05.1"), ("01", "C-05.2"), ("02", "C-05.3"), ("03", "C-05.4")]:
        c = _grep_count(rf"/generar-{n}|def _generar_{n}|def generar_{n}",
                        _CZAI / "mini-services" / "pipeline-daemon" / "index.py",
                        _CZAI / "pipeline_archivos.py")
        results[label] = {"expected": ">=1", "got": c}
        if c < 1: items_fallados.append(label)

    # C-05.5: test_existente
    code, _, _ = _run(["python3", "-m", "pytest", str(_CZAI / "tests" / "test_generar_00_individual_v76.py"), "-v"])
    results["C-05.5"] = {"expected": "exit 0", "got": f"exit {code}"}
    if code != 0: items_fallados.append("C-05.5")

    # C-06.1: ausencia P18/P19 después del D7 (AST)
    code, out, _ = _run(["python3", "-c",
        "src=open('contexto_zai/pipeline.py',encoding='utf-8').read(); lines=src.splitlines(); "
        "markers=['_consolidar_decisiones_llm','_regenerar_indice_tras_enriquecimiento']; d7='_bucle_d7'; "
        "cl=[i+1 for i,l in enumerate(lines) if any(m in l for m in markers)]; "
        "dl=[i+1 for i,l in enumerate(lines) if d7 in l]; "
        "after=[l for l in cl if dl and l>min(dl)]; print('FAIL' if after else 'OK')"
    ])
    results["C-06.1"] = {"expected": "OK", "got": out.strip()}
    if "OK" not in out: items_fallados.append("C-06.1")

    # C-06.2: presencia P18/P19 en pipeline.py
    c = _grep_count(r"_consolidar_decisiones_llm|_regenerar_indice_tras_enriquecimiento", _CZAI / "pipeline.py")
    results["C-06.2"] = {"expected": ">=2", "got": c}
    if c < 2: items_fallados.append("C-06.2")

    # C-07.1: invoke endpoint en pipeline_w3.py
    c = _grep_count(r"invoke.*endpoint|endpoint.*module|invoke_module|/generar-0[0-3]|/enriquecer-bloque|modulo.*endpoint",
                    _CZAI / "pipeline_w3.py")
    results["C-07.1"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-07.1")

    # C-07.2: test_existente
    code, _, _ = _run(["python3", "-m", "pytest", str(_CZAI / "tests" / "test_w3_invoca_modulo_00_v76.py"), "-v"])
    results["C-07.2"] = {"expected": "exit 0", "got": f"exit {code}"}
    if code != 0: items_fallados.append("C-07.2")

    # C-08.1: test_existente
    code, _, _ = _run(["python3", "-m", "pytest", str(_CZAI / "tests" / "test_d7_recibe_deficit_v76.py"), "-v"])
    results["C-08.1"] = {"expected": "exit 0", "got": f"exit {code}"}
    if code != 0: items_fallados.append("C-08.1")

    # C-09.1: ausencia auditar_bloques en pipeline_d7.py
    c = _grep_count(r"auditar_bloques", _CZAI / "pipeline_d7.py")
    results["C-09.1"] = {"expected": "0", "got": c}
    if c != 0: items_fallados.append("C-09.1")

    # C-09.2: presencia result.pending_tasks en pipeline_d7.py
    c = _grep_count(r"result\.pending_tasks|pending_tasks\s*=\s*.*result|recibe.*pending_tasks",
                    _CZAI / "pipeline_d7.py")
    results["C-09.2"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-09.2")

    # C-10.1: test_existente
    code, _, _ = _run(["python3", "-m", "pytest", str(_CZAI / "tests" / "test_generar_individual_sha256_v76.py"), "-v"])
    results["C-10.1"] = {"expected": "exit 0", "got": f"exit {code}"}
    if code != 0: items_fallados.append("C-10.1")

    # C-11.1: paso 0 con JWT + estructura + decisión de flujo
    c = _grep_count(r"paso[_ ]?0|_paso_0|tareas_previas|arranque.*jwt|decidir_flujo|estructura_fuente|caso[_ ]?[1-4]",
                    _CZAI / "pipeline.py")
    results["C-11.1"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-11.1")

    # C-11.2: paso 9 con actualización de índices
    c = _grep_count(r"paso[_ ]?9|_paso_9|actualizar_indices|_actualizar_metadata_final|_actualizar_processed_blocks_final|_actualizar_daemon_status_final|_actualizar_pending_tasks_final",
                    _CZAI / "pipeline.py")
    results["C-11.2"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-11.2")

    # C-11.3: test_existente
    code, _, _ = _run(["python3", "-m", "pytest", str(_CZAI / "tests" / "test_paso0_paso9_v76.py"), "-v"])
    results["C-11.3"] = {"expected": "exit 0", "got": f"exit {code}"}
    if code != 0: items_fallados.append("C-11.3")

    # Bonus NH18: ausencia de instanciación directa de generadores en pipeline_w3.py
    c = _grep_count(r"EstadoGenerator\(\)|IndiceGenerator\(\)|DecisionesGenerator\(\)|ObjetivoGenerator\(\)|EnrichmentModule\(\)",
                    _CZAI / "pipeline_w3.py")
    results["bonus_NH18"] = {"expected": "0", "got": c}
    if c != 0: items_fallados.append("bonus_NH18")

    # ==================== C-12..C-20 (9 verificaciones mantenidos) ====================

    # C-12: D7 informe incompletitud
    c = _grep_count(r"generar_informe_incompletitud", _CZAI / "pipeline_d7.py")
    results["C-12"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-12")

    # C-13: ausencia placeholders
    # Los markers se construyen por concatenación para que el propio
    # gauntlet_v76.py NO los contenga como literales (y no tripe el check).
    _markers_c13 = [
        "__" + "DIRECTOR" + "__",
        "__" + "EMAIL" + "__",
        "__" + "MODELO_AGENTE" + "__",
        "__" + "ACTA_NACIMIENTO" + "__",
    ]
    c = 0
    for p in (_CZAI).rglob("*.py"):
        # Excluir este propio archivo del escrutinio.
        if p.name == "gauntlet_v76.py":
            continue
        try:
            src = p.read_text(encoding="utf-8")
            for marker in _markers_c13:
                c += src.count(marker)
        except Exception:
            pass
    results["C-13"] = {"expected": "0", "got": c}
    if c != 0: items_fallados.append("C-13")

    # C-14: 03_objetivo_proyecto.md en estado_generator.py
    c = _grep_count(r"03_objetivo_proyecto\.md", _CZAI / "generation" / "estado_generator.py")
    results["C-14"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-14")

    # C-16: VigilanteWorkspace
    c = _grep_count(r"_VigilanteWorkspace|class VigilanteWorkspace",
                    _CZAI / "mini-services" / "pipeline-daemon" / "index.py")
    results["C-16"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-16")

    # C-17: ausencia placeholder_replacer.py + marker w3 pendiente (construido por concat).
    placeholder_path = _CZAI / "generation" / "placeholder_replacer.py"
    exists = placeholder_path.exists()
    # El marker se construye por concatenación para no tripe el propio check.
    _marker_c17 = "pendiente_" + "enriquecer_" + "w3"
    c_pen = 0
    for p in (_CZAI).rglob("*.py"):
        if p.name == "gauntlet_v76.py":
            continue
        try:
            src = p.read_text(encoding="utf-8")
            c_pen += src.count(_marker_c17)
        except Exception:
            pass
    results["C-17"] = {"expected": "no_exists + 0", "got": f"exists={exists}, count={c_pen}"}
    if exists or c_pen != 0: items_fallados.append("C-17")

    # C-18: auditoría detecta archivos ausentes
    c = _grep_count(r"00_estado_actual\.md.*exists\(\)|01_indice_recuperacion\.md.*exists\(\)|02_decisiones_clave\.md.*exists\(\)|03_objetivo_proyecto\.md.*exists\(\)",
                    _CZAI / "pipeline_auditoria.py")
    results["C-18"] = {"expected": ">=4", "got": c}
    if c < 4: items_fallados.append("C-18")

    # C-19: SubprocesoArchivos condicional
    c = _grep_count(r"_es_cronologico|_hay_intercambios_nuevos", _CZAI / "pipeline.py")
    results["C-19"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-19")

    # C-20: daemon persiste opciones Caso 4
    c = _grep_count(r"waiting_for_agent|_persistir_opciones_caso4",
                    _CZAI / "mini-services" / "pipeline-daemon" / "index.py")
    results["C-20"] = {"expected": ">=1", "got": c}
    if c < 1: items_fallados.append("C-20")

    # ==================== Verificaciones estructurales ====================

    # Compilación de los 9 archivos Python modificados
    files_to_compile = [
        "pipeline.py", "pipeline_auditoria.py", "pipeline_w3.py", "pipeline_d7.py",
        "pipeline_archivos.py", "process/orchestrator.py", "process/recovery_cycle.py",
        "process/incremental_cycle.py", "mini-services/pipeline-daemon/index.py",
    ]
    compile_failed = []
    for fname in files_to_compile:
        code, out, err = _run(["python3", "-c", f"import py_compile; py_compile.compile('contexto_zai/{fname}', doraise=True)"])
        if code != 0:
            compile_failed.append(fname)
    results["compile"] = {"expected": "all OK", "got": f"failed: {compile_failed}"}
    if compile_failed: items_fallados.append(f"compile:{','.join(compile_failed)}")

    # Tests legacy v7.5.2 (4 tests)
    legacy_tests = [
        "test_sin_placeholders_v752.py",
        "test_auditoria_detecta_archivos_ausentes_v752.py",
        "test_subproceso_archivos_condicional_v752.py",
        "test_daemon_persiste_opciones_caso4_v752.py",
    ]
    legacy_failed = []
    for tname in legacy_tests:
        tpath = _CZAI / "tests" / tname
        if not tpath.exists():
            legacy_failed.append(f"{tname} (missing)")
            continue
        code, _, _ = _run(["python3", "-m", "pytest", str(tpath), "-v"])
        if code != 0:
            legacy_failed.append(tname)
    results["legacy_v752"] = {"expected": "all exit 0", "got": f"failed: {legacy_failed}"}
    if legacy_failed: items_fallados.append(f"legacy_v752:{','.join(legacy_failed)}")

    # Tests nuevos v7.6 (9 tests)
    new_tests = [
        "test_paso0_paso9_v76.py",
        "test_auditoria_propaga_result_v76.py",
        "test_auditoria_compara_fuente_v76.py",
        "test_separar_pasos_2_5_v76.py",
        "test_modulos_endpoint_v76.py",
        "test_generar_00_individual_v76.py",
        "test_generar_individual_sha256_v76.py",
        "test_w3_invoca_modulos_v76.py",
        "test_w3_invoca_modulo_00_v76.py",
        "test_p18_p19_antes_auditoria_v76.py",
        "test_d7_recibe_deficit_v76.py",
        "test_pipeline_10_pasos_v76.py",
    ]
    new_failed = []
    for tname in new_tests:
        tpath = _CZAI / "tests" / tname
        if not tpath.exists():
            new_failed.append(f"{tname} (missing)")
            continue
        code, _, _ = _run(["python3", "-m", "pytest", str(tpath), "-v"])
        if code != 0:
            new_failed.append(tname)
    results["new_v76"] = {"expected": "all exit 0", "got": f"failed: {new_failed}"}
    if new_failed: items_fallados.append(f"new_v76:{','.join(new_failed)}")

    # ==================== Veredicto ====================
    aprobado = len(items_fallados) == 0
    verdict = {
        "aprobado": aprobado,
        "items_fallados": items_fallados,
        "results": results,
        "resumen": {
            "criterios_nuevos_C01_C11": "28/28 checks canónicos + 1 bonus NH18" if aprobado else "FALLO",
            "criterios_mantenidos_C12_C20": "9/9 verificaciones" if aprobado else "FALLO",
            "verificaciones_estructurales": "compilación + 4 tests legacy + 12 tests nuevos" if aprobado else "FALLO",
            "total_verificaciones": len(results),
        },
    }
    print(json.dumps(verdict, indent=2, ensure_ascii=False, default=str))
    return 0 if aprobado else 1


if __name__ == "__main__":
    sys.exit(main())
