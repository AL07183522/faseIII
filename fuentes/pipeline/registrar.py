"""Etapa 4 del pipeline: registro de modelos y ficha del modelo (model card).

El registro (modelos/registro_modelos.json) vive en Git: cada versión queda
con sus métricas, su linaje (commit, hash de datos, de parámetros y del
artefacto), el resultado del quality gate y su estado. Así el historial de
modelos se audita igual que el código.

Estados: aprobado -> produccion -> retirado | rechazado.

Uso:
    python -m fuentes.pipeline.registrar registrar          # tras un gate aprobado
    python -m fuentes.pipeline.registrar promover 2.0.0 --imagen <tag>
    python -m fuentes.pipeline.registrar ficha              # genera reportes/ficha_modelo.md
"""

import argparse
import sys

from fuentes.pipeline.comun import DIR_REPORTES, RUTA_REGISTRO, ahora_iso, cargar_params, escribir_json, leer_json
from fuentes.pipeline.evaluar import buscar_version, cargar_registro, resumen_metricas


def registrar(registro, metricas, gate, nota=""):
    version = metricas["version"]
    entrada = buscar_version(registro, version)
    estado_previo = entrada["estado"] if entrada else None
    nueva = {
        "version": version,
        "estado": estado_previo
        if estado_previo in ("produccion", "retirado")
        else ("aprobado" if gate["aprobado"] else "rechazado"),
        "fecha_registro": entrada["fecha_registro"] if entrada else ahora_iso(),
        "algoritmo": metricas["algoritmo"],
        "hiperparametros": metricas["hiperparametros"],
        "variables": metricas["variables"],
        "metricas": resumen_metricas(metricas),
        "linaje": metricas["linaje"],
        "gate": {"aprobado": gate["aprobado"], "fecha": gate["fecha"], "comparado_con": gate["campeon"]},
        "imagen": entrada.get("imagen") if entrada else None,
        "promovido_en": entrada.get("promovido_en") if entrada else None,
        "nota": nota or (entrada.get("nota", "") if entrada else ""),
    }
    if entrada:
        registro["versiones"][registro["versiones"].index(entrada)] = nueva
    else:
        registro["versiones"].append(nueva)
    return nueva


def promover(registro, version, imagen, excepcion=""):
    """Promueve una versión aprobada. Solo con una excepción justificada (que queda
    registrada para auditoría) se admite una versión que no aprobó el gate."""
    entrada = buscar_version(registro, version)
    if entrada is None:
        raise SystemExit(f"La versión {version} no está registrada.")
    if not entrada["gate"]["aprobado"] and not excepcion:
        raise SystemExit(f"La versión {version} no aprobó el quality gate: no se puede promover.")
    if excepcion:
        entrada["excepcion_gate"] = {"motivo": excepcion, "fecha": ahora_iso()}
    for otra in registro["versiones"]:
        if otra["estado"] == "produccion" and otra["version"] != version:
            otra["estado"] = "retirado"
            otra["retirado_en"] = ahora_iso()
    entrada.update(estado="produccion", imagen=imagen, promovido_en=ahora_iso())
    registro["campeon"] = version
    return entrada


def ficha_modelo(registro, params):
    campeon = buscar_version(registro, registro["campeon"]) if registro.get("campeon") else None
    p = params["negocio"]
    lineas = [
        "# Ficha del modelo — Detección de fraude transaccional",
        "",
        "Generada automáticamente por `python -m fuentes.pipeline.registrar ficha` a partir de "
        "`modelos/registro_modelos.json`.",
        "",
        "## Uso previsto",
        "",
        "- Clasificar transacciones de banca digital en tiempo real como legítimas o posible fraude.",
        "- Usuarios: motor de autorización y mesa de fraude. No sustituye la revisión humana en el nivel «alto».",
        f"- Costos asumidos: fraude no detectado ${p['costo_falso_negativo_usd']:,} USD, falsa alarma "
        f"${p['costo_falso_positivo_usd']} USD.",
        "- Fuera de alcance: decisiones de crédito, transacciones de otros canales o países no representados.",
        "",
        f"## Modelo en producción: v{campeon['version'] if campeon else '—'}",
        "",
    ]
    if campeon:
        m = campeon["metricas"]
        lineas += [
            f"- Algoritmo: `{campeon['algoritmo']}` con `{campeon['hiperparametros']}`",
            f"- Variables ({len(campeon['variables'])}): {', '.join(campeon['variables'])}",
            f"- Umbral de decisión: {m['umbral']} (minimiza el costo con validación cruzada)",
            f"- Prueba (750 transacciones, 93 fraudes): ROC-AUC {m['roc_auc']}, PR-AUC {m['pr_auc']}, "
            f"recall {m['recall']}, precision {m['precision']}, costo ${m['costo_total_usd']:,} USD",
            f"- Linaje: commit `{campeon['linaje']['git_sha']}`, datos `{campeon['linaje']['datos_sha256'][:12]}`, "
            f"artefacto `{campeon['linaje']['artefacto_sha256'][:12]}`",
            f"- Imagen: `{campeon.get('imagen')}` — promovido el {campeon.get('promovido_en')}",
            "",
        ]
    lineas += [
        "## Historial de versiones",
        "",
        "| Versión | Estado | Algoritmo | PR-AUC | Recall | FP | FN | Costo USD | Brecha | p95 ms | Gate |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for v in registro["versiones"]:
        m = v["metricas"]
        lineas.append(
            f"| {v['version']} | {v['estado']} | {v['algoritmo']} | {m['pr_auc']} | {m['recall']} | "
            f"{m['falsos_positivos']} | {m['falsos_negativos']} | {m['costo_total_usd']:,} | "
            f"{m['brecha_sobreajuste']} | {m['latencia_p95_ms']} | "
            f"{'✅' if v['gate']['aprobado'] else '❌ (excepción)' if v.get('excepcion_gate') else '❌'} |"
        )
    lineas += [
        "",
        "## Limitaciones y riesgos",
        "",
        "- Dataset sintético de 2,500 transacciones con variables estandarizadas: el desempeño real debe "
        "confirmarse con datos productivos etiquetados.",
        "- El umbral bajo prioriza el recall; genera falsas alarmas que se mitigan con autenticación reforzada "
        "(nivel «medio») en lugar de bloqueo.",
        "- Un Random Forest no extrapola: valores fuera del rango de entrenamiento caen en las hojas extremas. "
        "La API rechaza |x| > 100 y el monitoreo de deriva alerta cuando la distribución cambia (PSI > 0.25).",
        "- Las etiquetas de fraude llegan con retraso (contracargos): el monitoreo en línea vigila entradas y "
        "salidas; el desempeño se recalcula cuando llegan las etiquetas.",
        "",
    ]
    return "\n".join(lineas)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="accion", required=True)
    p_reg = sub.add_parser("registrar", help="Registra la versión recién entrenada.")
    p_reg.add_argument("--nota", default="")
    p_pro = sub.add_parser("promover", help="Marca una versión como campeón en producción.")
    p_pro.add_argument("version")
    p_pro.add_argument("--imagen", required=True)
    p_pro.add_argument("--excepcion", default="", help="Motivo para promover sin gate aprobado (se audita).")
    sub.add_parser("ficha", help="Genera la ficha del modelo en Markdown.")
    args = parser.parse_args(argv)

    registro = cargar_registro()
    if args.accion == "registrar":
        entrada = registrar(
            registro, leer_json(DIR_REPORTES / "metricas.json"), leer_json(DIR_REPORTES / "gate.json"), args.nota
        )
        print(f"Versión {entrada['version']} registrada con estado «{entrada['estado']}».")
    elif args.accion == "promover":
        entrada = promover(registro, args.version, args.imagen, args.excepcion)
        print(f"Versión {entrada['version']} promovida a producción con la imagen {args.imagen}.")
    if args.accion in ("registrar", "promover"):
        escribir_json(RUTA_REGISTRO, registro)
    ficha = ficha_modelo(registro, cargar_params())
    escribir_json(
        DIR_REPORTES / "registro_resumen.json",
        {"campeon": registro.get("campeon"), "versiones": [v["version"] for v in registro["versiones"]]},
    )
    (DIR_REPORTES / "ficha_modelo.md").write_text(ficha, encoding="utf-8")
    if args.accion == "ficha":
        print(ficha)
    return 0


if __name__ == "__main__":
    sys.exit(main())
