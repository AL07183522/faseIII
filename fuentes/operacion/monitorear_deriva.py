"""Reporte de deriva por lotes a partir de la bitácora de predicciones.

Complementa el monitoreo en línea de la API: analiza todas las predicciones
de un periodo, calcula PSI por variable y de la probabilidad frente a la
referencia del entrenamiento, y emite una recomendación (mantener, vigilar
o reentrenar). Con --fallar-en-alerta termina con código 2 si hay alerta,
para que la CI/CD abra una incidencia de reentrenamiento.

Uso:
    python -m fuentes.operacion.monitorear_deriva --bitacora bitacora/predicciones.jsonl
"""

import argparse
import json
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fuentes.pipeline.comun import (
    DIR_REPORTES,
    RUTA_ARTEFACTO,
    ahora_iso,
    cargar_params,
    escribir_json,
    proporciones,
    psi,
)


def leer_bitacora(ruta):
    filas = []
    with open(ruta, encoding="utf-8") as archivo:
        for linea in archivo:
            if linea.strip():
                registro = json.loads(linea)
                filas.append(
                    {
                        **registro["entrada"],
                        "probabilidad": registro["probabilidad"],
                        "nivel_riesgo": registro["nivel_riesgo"],
                        "modelo_version": registro["modelo_version"],
                        "fecha": registro["fecha"],
                    }
                )
    return pd.DataFrame(filas)


def calcular(lote, referencia, columnas):
    resultado = {}
    for columna in columnas:
        ref = referencia[columna]
        resultado[columna] = round(psi(ref["proporciones"], proporciones(lote[columna].to_numpy(), ref["cortes"])), 4)
    ref = referencia["__probabilidad__"]
    resultado["probabilidad"] = round(
        psi(ref["proporciones"], proporciones(lote["probabilidad"].to_numpy(), ref["cortes"])), 4
    )
    return dict(sorted(resultado.items(), key=lambda par: -par[1]))


def recomendacion(psis, advertencia, alerta):
    en_alerta = [k for k, v in psis.items() if v >= alerta]
    en_advertencia = [k for k, v in psis.items() if advertencia <= v < alerta]
    if en_alerta:
        return (
            "alerta",
            en_alerta,
            en_advertencia,
            (
                "Deriva significativa: abrir incidencia de reentrenamiento, etiquetar una muestra reciente con la mesa "
                "de fraude y evaluar un retador con datos actualizados antes de cambiar el umbral."
            ),
        )
    if en_advertencia:
        return (
            "advertencia",
            en_alerta,
            en_advertencia,
            "Deriva moderada: vigilar la tendencia en la siguiente ventana.",
        )
    return "estable", en_alerta, en_advertencia, "Sin deriva relevante: mantener el modelo en producción."


def graficar(psis, advertencia, alerta, destino, titulo):
    serie = pd.Series(psis).sort_values()
    colores = ["#e53e3e" if v >= alerta else "#dd6b20" if v >= advertencia else "#38a169" for v in serie]
    fig, ax = plt.subplots(figsize=(8, 5))
    serie.plot.barh(ax=ax, color=colores)
    ax.axvline(advertencia, linestyle="--", color="#dd6b20", label=f"advertencia {advertencia}")
    ax.axvline(alerta, linestyle="--", color="#e53e3e", label=f"alerta {alerta}")
    ax.set_xlabel("PSI frente a la referencia de entrenamiento")
    ax.set_title(titulo)
    ax.legend()
    fig.tight_layout()
    fig.savefig(destino, dpi=150)
    plt.close(fig)


def main(argv=None):
    params = cargar_params()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bitacora", default="bitacora/predicciones.jsonl")
    parser.add_argument("--modelo", default=str(RUTA_ARTEFACTO))
    parser.add_argument("--ultimas", type=int, default=0, help="Analizar solo las últimas N predicciones.")
    parser.add_argument("--salida", default=str(DIR_REPORTES / "deriva"))
    parser.add_argument("--etiqueta", default="", help="Sufijo para los archivos del reporte.")
    parser.add_argument("--fallar-en-alerta", action="store_true")
    args = parser.parse_args(argv)

    artefacto = joblib.load(args.modelo)
    lote = leer_bitacora(args.bitacora)
    if args.ultimas:
        lote = lote.tail(args.ultimas)
    advertencia, alerta = params["monitoreo"]["psi_advertencia"], params["monitoreo"]["psi_alerta"]
    psis = calcular(lote, artefacto["referencia_deriva"], artefacto["columnas"])
    estado, en_alerta, en_advertencia, accion = recomendacion(psis, advertencia, alerta)

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    sufijo = f"_{args.etiqueta}" if args.etiqueta else ""
    reporte = {
        "fecha": ahora_iso(),
        "bitacora": args.bitacora,
        "predicciones_analizadas": len(lote),
        "periodo": {"desde": lote["fecha"].min(), "hasta": lote["fecha"].max()},
        "versiones_modelo": lote["modelo_version"].value_counts().to_dict(),
        "modelo_referencia": artefacto["version"],
        "estado": estado,
        "recomendacion": accion,
        "variables_en_alerta": en_alerta,
        "variables_en_advertencia": en_advertencia,
        "psi": psis,
        "distribucion_riesgo": lote["nivel_riesgo"].value_counts(normalize=True).round(4).to_dict(),
        "probabilidad_media": round(float(np.mean(lote["probabilidad"])), 4),
    }
    escribir_json(salida / f"reporte_deriva{sufijo}.json", reporte)
    graficar(
        psis,
        advertencia,
        alerta,
        salida / f"psi_por_variable{sufijo}.png",
        f"Deriva ({estado}) — {len(lote)} predicciones, modelo v{artefacto['version']}",
    )

    print(f"Predicciones analizadas: {len(lote)} | estado: {estado.upper()}")
    for variable, valor in psis.items():
        marca = "ALERTA" if valor >= alerta else "aviso " if valor >= advertencia else "ok    "
        print(f"  {marca} {variable:<28} PSI {valor:.4f}")
    print(f"Recomendación: {accion}")
    return 2 if args.fallar_en_alerta and estado == "alerta" else 0


if __name__ == "__main__":
    raise SystemExit(main())
