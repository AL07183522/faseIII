"""Etapa 3 del pipeline: quality gate (campeón vs. retador).

Compara las métricas del modelo recién entrenado (reportes/metricas.json) con:
  1. Umbrales absolutos de params.yaml (PR-AUC, recall, sobreajuste, latencia).
  2. El modelo campeón en producción según modelos/registro_modelos.json
     (costo de negocio y PR-AUC no pueden empeorar más allá de la tolerancia).
  3. Las métricas registradas para esta misma versión, si existen
     (reproducibilidad: la CI debe obtener lo mismo que se declaró en el PR).

Sale con código 1 si alguna regla falla, lo que detiene la CI.

Uso:
    python -m fuentes.pipeline.evaluar
"""

import os
import sys

from fuentes.pipeline.comun import DIR_REPORTES, RUTA_REGISTRO, ahora_iso, cargar_params, escribir_json, leer_json


def resumen_metricas(metricas):
    """Métricas planas que se guardan en el registro y se comparan en el gate."""
    opt = metricas["umbral_optimo_costo"]
    return {
        "roc_auc": metricas["roc_auc"],
        "pr_auc": metricas["pr_auc"],
        "umbral": opt["umbral"],
        "recall": opt["recall"],
        "precision": opt["precision"],
        "tasa_falsas_alarmas": opt["tasa_falsas_alarmas"],
        "falsos_negativos": opt["matriz_confusion"]["FN"],
        "falsos_positivos": opt["matriz_confusion"]["FP"],
        "costo_total_usd": opt["costo_total_usd"],
        "brecha_sobreajuste": metricas["sobreajuste"]["brecha_roc_auc"],
        "latencia_p95_ms": metricas["latencia_inferencia_ms"]["p95"],
    }


def evaluar_gate(actual, gates, campeon=None, registrada=None):
    """Aplica las reglas y devuelve la lista de {regla, ok, valor, limite}."""
    reglas = []

    def regla(nombre, ok, valor, limite):
        reglas.append({"regla": nombre, "ok": bool(ok), "valor": valor, "limite": limite})

    regla("PR-AUC mínimo", actual["pr_auc"] >= gates["pr_auc_minimo"], actual["pr_auc"], f">= {gates['pr_auc_minimo']}")
    regla(
        "Recall mínimo (umbral de costo)",
        actual["recall"] >= gates["recall_minimo"],
        actual["recall"],
        f">= {gates['recall_minimo']}",
    )
    regla(
        "Brecha de sobreajuste",
        actual["brecha_sobreajuste"] <= gates["brecha_sobreajuste_maxima"],
        actual["brecha_sobreajuste"],
        f"<= {gates['brecha_sobreajuste_maxima']}",
    )
    regla(
        "Latencia p95 de inferencia (ms)",
        actual["latencia_p95_ms"] <= gates["latencia_p95_maxima_ms"],
        actual["latencia_p95_ms"],
        f"<= {gates['latencia_p95_maxima_ms']}",
    )

    if campeon is not None:
        limite_costo = round(campeon["costo_total_usd"] * (1 + gates["tolerancia_costo"]))
        regla(
            f"Costo vs. campeón v{campeon['version']}",
            actual["costo_total_usd"] <= limite_costo,
            actual["costo_total_usd"],
            f"<= {limite_costo}",
        )
        limite_pr = round(campeon["pr_auc"] - gates["tolerancia_pr_auc"], 4)
        regla(
            f"PR-AUC vs. campeón v{campeon['version']}",
            actual["pr_auc"] >= limite_pr,
            actual["pr_auc"],
            f">= {limite_pr}",
        )

    if registrada is not None:
        tolerancia = gates["tolerancia_reproducibilidad"]
        for clave in ("roc_auc", "pr_auc", "recall"):
            diferencia = round(abs(actual[clave] - registrada[clave]), 4)
            regla(f"Reproducibilidad {clave}", diferencia <= tolerancia, diferencia, f"<= {tolerancia}")
    return reglas


def cargar_registro():
    if RUTA_REGISTRO.exists():
        return leer_json(RUTA_REGISTRO)
    return {"modelo": "deteccion-fraude-transaccional", "campeon": None, "versiones": []}


def buscar_version(registro, version):
    return next((v for v in registro["versiones"] if v["version"] == version), None)


def tabla_markdown(reporte):
    lineas = [
        f"### Quality gate — modelo v{reporte['version']}: {'✅ APROBADO' if reporte['aprobado'] else '❌ RECHAZADO'}",
        "",
        "| Regla | Valor | Límite | Resultado |",
        "|---|---|---|---|",
    ]
    lineas += [
        f"| {r['regla']} | {r['valor']} | {r['limite']} | {'✅' if r['ok'] else '❌'} |" for r in reporte["reglas"]
    ]
    return "\n".join(lineas) + "\n"


def main():
    params = cargar_params()
    metricas = leer_json(DIR_REPORTES / "metricas.json")
    actual = resumen_metricas(metricas)
    registro = cargar_registro()
    version = metricas["version"]

    campeon = None
    if registro.get("campeon") and registro["campeon"] != version:
        entrada = buscar_version(registro, registro["campeon"])
        campeon = {"version": entrada["version"], **entrada["metricas"]}
    registrada = buscar_version(registro, version)

    reglas = evaluar_gate(actual, params["gates"], campeon, registrada["metricas"] if registrada else None)
    reporte = {
        "fecha": ahora_iso(),
        "version": version,
        "campeon": campeon["version"] if campeon else None,
        "aprobado": all(r["ok"] for r in reglas),
        "metricas": actual,
        "reglas": reglas,
    }
    escribir_json(DIR_REPORTES / "gate.json", reporte)
    markdown = tabla_markdown(reporte)
    (DIR_REPORTES / "gate.md").write_text(markdown, encoding="utf-8")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as resumen:
            resumen.write(markdown)
    print(markdown)
    return 0 if reporte["aprobado"] else 1


if __name__ == "__main__":
    sys.exit(main())
