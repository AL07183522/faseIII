"""Verificación de la bitácora de auditoría de predicciones.

Recorre la cadena de hashes SHA-256 para comprobar que ningún registro fue
modificado, borrado o reordenado, y resume qué versiones del modelo tomaron
decisiones en el periodo. Con --id muestra la traza completa de una decisión.

Uso:
    python -m fuentes.operacion.verificar_auditoria --bitacora bitacora/predicciones.jsonl [--id ID]
"""

import argparse
import json
import sys
from collections import Counter

from fuentes.pipeline.comun import DIR_REPORTES, RAIZ, ahora_iso, escribir_json

sys.path.insert(0, str(RAIZ / "fuentes" / "backend"))
from app.monitoreo import verificar_cadena  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bitacora", default="bitacora/predicciones.jsonl")
    parser.add_argument("--id", help="Identificador de una predicción a rastrear.")
    args = parser.parse_args(argv)

    with open(args.bitacora, encoding="utf-8") as archivo:
        lineas = [linea for linea in archivo if linea.strip()]
    validos, error = verificar_cadena(lineas)
    registros = [json.loads(linea) for linea in lineas]

    if args.id:
        coincidencias = [r for r in registros if r["id"] == args.id]
        print(json.dumps(coincidencias, ensure_ascii=False, indent=2) if coincidencias else "ID no encontrado.")

    reporte = {
        "fecha": ahora_iso(),
        "bitacora": args.bitacora,
        "registros": len(registros),
        "integridad": "ok" if error is None else "comprometida",
        "registros_validos": validos,
        "error": error,
        "periodo": {"desde": registros[0]["fecha"], "hasta": registros[-1]["fecha"]} if registros else None,
        "versiones_modelo": dict(Counter(r["modelo_version"] for r in registros)),
        "artefactos": dict(Counter(r["artefacto_sha256"][:12] for r in registros)),
        "decisiones": dict(Counter(r["nivel_riesgo"] for r in registros)),
        "ultimo_hash": registros[-1]["hash"] if registros else None,
    }
    escribir_json(DIR_REPORTES / "auditoria.json", reporte)
    print(json.dumps({k: v for k, v in reporte.items() if k != "fecha"}, ensure_ascii=False, indent=2))
    return 0 if error is None else 1


if __name__ == "__main__":
    raise SystemExit(main())
