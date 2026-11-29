"""Etapa 1 del pipeline: validación del dataset contra su contrato de datos.

Comprueba esquema, tipos, nulos, duplicados, rangos, valores del objetivo y
tasa de fraude. Si algo falla, el pipeline se detiene antes de entrenar.

Uso:
    python -m fuentes.pipeline.validar_datos [--datos RUTA_CSV]
"""

import argparse
import sys

import pandas as pd

from fuentes.pipeline.comun import (
    DIR_REPORTES,
    RAIZ,
    ahora_iso,
    cargar_params,
    escribir_json,
    leer_json,
    sha256_archivo,
)


def validar(datos: pd.DataFrame, contrato: dict) -> list[dict]:
    """Devuelve una lista de comprobaciones {nombre, ok, detalle}."""
    resultados = []

    def comprobar(nombre, ok, detalle=""):
        resultados.append({"nombre": nombre, "ok": bool(ok), "detalle": detalle})

    variables = contrato["variables"]
    objetivo = contrato["objetivo"]
    esperadas = set(variables) | {objetivo}
    faltantes = esperadas - set(datos.columns)
    sobrantes = set(datos.columns) - esperadas
    comprobar(
        "esquema_columnas",
        not faltantes and not sobrantes,
        f"faltantes={sorted(faltantes)} sobrantes={sorted(sobrantes)}",
    )
    if faltantes:
        return resultados  # sin columnas no tiene sentido seguir

    comprobar(
        "filas_minimas",
        len(datos) >= contrato["filas_minimas"],
        f"{len(datos)} filas (mínimo {contrato['filas_minimas']})",
    )

    nulos = int(datos[list(esperadas)].isna().sum().sum())
    comprobar("sin_nulos", nulos <= contrato["nulos_permitidos"], f"{nulos} valores nulos")

    duplicados = float(datos.duplicated().mean())
    comprobar("duplicados", duplicados <= contrato["duplicados_maximos"], f"{duplicados:.2%} filas duplicadas")

    for variable, regla in variables.items():
        columna = datos[variable]
        numerica = pd.api.types.is_numeric_dtype(columna)
        comprobar(f"tipo:{variable}", numerica, str(columna.dtype))
        if numerica:
            minimo, maximo = float(columna.min()), float(columna.max())
            comprobar(
                f"rango:{variable}",
                regla["minimo"] <= minimo and maximo <= regla["maximo"],
                f"[{minimo:.2f}, {maximo:.2f}] permitido [{regla['minimo']}, {regla['maximo']}]",
            )

    valores = set(datos[objetivo].dropna().unique().tolist())
    comprobar("valores_objetivo", valores <= set(contrato["valores_objetivo"]), f"valores={sorted(valores)}")

    tasa = float(datos[objetivo].mean())
    limites = contrato["tasa_fraude"]
    comprobar(
        "tasa_fraude",
        limites["minima"] <= tasa <= limites["maxima"],
        f"{tasa:.2%} (permitido {limites['minima']:.0%}-{limites['maxima']:.0%})",
    )
    return resultados


def main(argv=None):
    params = cargar_params()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos", default=str(RAIZ / params["datos"]["ruta"]))
    args = parser.parse_args(argv)

    contrato = leer_json(RAIZ / params["datos"]["contrato"])
    datos = pd.read_csv(args.datos)
    resultados = validar(datos, contrato)
    fallidas = [r for r in resultados if not r["ok"]]

    reporte = {
        "fecha": ahora_iso(),
        "datos": args.datos,
        "datos_sha256": sha256_archivo(args.datos),
        "filas": len(datos),
        "tasa_fraude": round(float(datos[contrato["objetivo"]].mean()), 4) if contrato["objetivo"] in datos else None,
        "comprobaciones": len(resultados),
        "fallidas": len(fallidas),
        "resultados": resultados,
    }
    escribir_json(DIR_REPORTES / "validacion_datos.json", reporte)

    for r in resultados:
        print(f"{'OK   ' if r['ok'] else 'FALLO'} {r['nombre']:<38} {r['detalle']}")
    print(f"\n{len(resultados) - len(fallidas)}/{len(resultados)} comprobaciones del contrato de datos superadas.")
    if fallidas:
        print("El dataset no cumple el contrato: se detiene el pipeline.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
