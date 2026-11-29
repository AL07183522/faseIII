"""Optimización del modelo: búsqueda de configuraciones registrada en MLflow.

Parte de los hallazgos de la fase II:
  * Sobreajuste moderado (ROC-AUC 0.99 en entrenamiento vs 0.92 en validación).
  * uso_vpn_proxy y transaccion_internacional casi no aportan.
  * El umbral de mínimo costo genera 411 falsas alarmas en prueba.

Cada configuración se evalúa SOLO con el conjunto de entrenamiento (validación
cruzada de 5 pliegues); el conjunto de prueba se reserva para el quality gate.
Regla de selección: brecha de sobreajuste <= límite del gate y mínimo costo
fuera de pliegue; en empate, mayor PR-AUC.

Uso:
    python -m fuentes.pipeline.experimentos            # registra en mlflow.db
    mlflow ui --backend-store-uri sqlite:///mlflow.db  # explorar los resultados
"""

import itertools
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mlflow
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from fuentes.pipeline.comun import DIR_IMAGENES, DIR_REPORTES, RAIZ, buscar_umbral_optimo, cargar_params, escribir_json
from fuentes.pipeline.entrenar import cargar_datos, crear_modelo, particionar, probabilidades_oof

POCO_INFORMATIVAS = ["uso_vpn_proxy", "transaccion_internacional"]


def espacio_de_busqueda():
    configuraciones = []
    # Random Forest: regularizar para reducir la brecha de sobreajuste.
    for max_depth, min_leaf, max_features, excluir in itertools.product(
        [5, 7, 10], [4, 10, 20], ["sqrt", 0.5], [False, True]
    ):
        configuraciones.append(
            {
                "algoritmo": "RandomForestClassifier",
                "hiperparametros": {
                    "n_estimators": 300,
                    "max_depth": max_depth,
                    "min_samples_split": 10,
                    "min_samples_leaf": min_leaf,
                    "max_features": max_features,
                    "class_weight": "balanced",
                },
                "variables_excluidas": POCO_INFORMATIVAS if excluir else [],
            }
        )
    # Gradient boosting y regresión logística como retadores de otra familia.
    for learning_rate, max_depth in itertools.product([0.05, 0.1], [3, 5]):
        configuraciones.append(
            {
                "algoritmo": "HistGradientBoostingClassifier",
                "hiperparametros": {
                    "learning_rate": learning_rate,
                    "max_depth": max_depth,
                    "max_iter": 200,
                    "l2_regularization": 1.0,
                    "class_weight": "balanced",
                },
                "variables_excluidas": [],
            }
        )
    for c in [0.1, 1.0]:
        configuraciones.append(
            {
                "algoritmo": "LogisticRegression",
                "hiperparametros": {"C": c, "class_weight": "balanced"},
                "variables_excluidas": [],
            }
        )
    return configuraciones


def evaluar_configuracion(config, params):
    p = {**params, "modelo": {**params["modelo"], **config}}
    X, y = cargar_datos(p)
    X_train, _, y_train, _ = particionar(X, y, p)
    costo_fn = params["negocio"]["costo_falso_negativo_usd"]
    costo_fp = params["negocio"]["costo_falso_positivo_usd"]
    inicio = time.perf_counter()
    prob_oof = probabilidades_oof(config["algoritmo"], config["hiperparametros"], X_train, y_train, p)
    modelo = crear_modelo(config["algoritmo"], config["hiperparametros"], params["datos"]["semilla"])
    prob_train = modelo.fit(X_train, y_train).predict_proba(X_train)[:, 1]
    umbral, costo = buscar_umbral_optimo(y_train, prob_oof, costo_fn, costo_fp)
    y_pred = (prob_oof >= umbral).astype(int)
    fn = int(((y_pred == 0) & (y_train == 1)).sum())
    fp = int(((y_pred == 1) & (y_train == 0)).sum())
    roc_cv = roc_auc_score(y_train, prob_oof)
    return {
        "pr_auc_cv": round(float(average_precision_score(y_train, prob_oof)), 4),
        "roc_auc_cv": round(float(roc_cv), 4),
        "brecha_sobreajuste": round(float(roc_auc_score(y_train, prob_train) - roc_cv), 4),
        "umbral": umbral,
        "costo_cv_usd": costo,
        "falsos_negativos_cv": fn,
        "falsos_positivos_cv": fp,
        "segundos": round(time.perf_counter() - inicio, 2),
    }


def nombre(config):
    hp = config["hiperparametros"]
    if config["algoritmo"] == "RandomForestClassifier":
        base = f"RF d{hp['max_depth']} hoja{hp['min_samples_leaf']} mf{hp['max_features']}"
    elif config["algoritmo"] == "HistGradientBoostingClassifier":
        base = f"HGB lr{hp['learning_rate']} d{hp['max_depth']}"
    else:
        base = f"LR C{hp['C']}"
    return base + (" -2var" if config["variables_excluidas"] else "")


def nativo(valor):
    """Convierte escalares de numpy/pandas a tipos de Python para el JSON."""
    return valor.item() if hasattr(valor, "item") else valor


def main():
    params = cargar_params()
    mlflow.set_tracking_uri(f"sqlite:///{RAIZ / 'mlflow.db'}")
    mlflow.set_experiment("deteccion-fraude-optimizacion")

    filas = []
    configuraciones = [
        # Línea base: la configuración de la fase II (v1.0.0).
        {
            "algoritmo": "RandomForestClassifier",
            "hiperparametros": {
                "n_estimators": 150,
                "max_depth": 7,
                "min_samples_split": 10,
                "min_samples_leaf": 4,
                "max_features": "sqrt",
                "class_weight": "balanced",
            },
            "variables_excluidas": [],
        },
        *espacio_de_busqueda(),
    ]
    for i, config in enumerate(configuraciones):
        etiqueta = "BASE v1.0.0" if i == 0 else nombre(config)
        resultado = evaluar_configuracion(config, params)
        with mlflow.start_run(run_name=etiqueta):
            mlflow.set_tags({"algoritmo": config["algoritmo"], "linea_base": str(i == 0)})
            mlflow.log_params(
                {
                    **config["hiperparametros"],
                    "variables_excluidas": ",".join(config["variables_excluidas"]) or "ninguna",
                }
            )
            mlflow.log_metrics({k: v for k, v in resultado.items() if k != "segundos"})
        filas.append({"configuracion": etiqueta, **resultado, "config": config})
        print(
            f"{etiqueta:<34} PR-AUC {resultado['pr_auc_cv']:.4f}  brecha {resultado['brecha_sobreajuste']:.4f}  "
            f"costo ${resultado['costo_cv_usd']:>7,}  FP {resultado['falsos_positivos_cv']:>3}  "
            f"FN {resultado['falsos_negativos_cv']:>2}"
        )

    tabla = pd.DataFrame(filas)
    limite = params["gates"]["brecha_sobreajuste_maxima"]
    candidatos = tabla[tabla["brecha_sobreajuste"] <= limite].sort_values(
        ["costo_cv_usd", "pr_auc_cv"], ascending=[True, False]
    )
    ganador = candidatos.iloc[0]
    base = tabla.iloc[0]

    DIR_REPORTES.mkdir(exist_ok=True)
    tabla.drop(columns="config").sort_values("costo_cv_usd").to_csv(DIR_REPORTES / "experimentos.csv", index=False)
    escribir_json(
        DIR_REPORTES / "experimentos_ganador.json",
        {
            "criterio": f"brecha <= {limite} y mínimo costo fuera de pliegue (desempate: mayor PR-AUC)",
            "configuraciones_evaluadas": len(tabla),
            "cumplen_brecha": len(candidatos),
            "linea_base": {
                k: nativo(base[k]) for k in ("configuracion", "pr_auc_cv", "brecha_sobreajuste", "costo_cv_usd")
            },
            "ganador": {
                "configuracion": ganador["configuracion"],
                **ganador["config"],
                **{
                    k: nativo(ganador[k])
                    for k in (
                        "pr_auc_cv",
                        "brecha_sobreajuste",
                        "costo_cv_usd",
                        "umbral",
                        "falsos_positivos_cv",
                        "falsos_negativos_cv",
                    )
                },
            },
        },
    )

    fig, ax = plt.subplots(figsize=(8, 5))
    colores = {
        "RandomForestClassifier": "#2b6cb0",
        "HistGradientBoostingClassifier": "#dd6b20",
        "LogisticRegression": "#38a169",
    }
    for algoritmo, grupo in tabla.groupby(tabla["config"].map(lambda c: c["algoritmo"])):
        ax.scatter(
            grupo["brecha_sobreajuste"], grupo["costo_cv_usd"], label=algoritmo, alpha=0.75, color=colores[algoritmo]
        )
    ax.scatter(
        base["brecha_sobreajuste"],
        base["costo_cv_usd"],
        s=180,
        facecolors="none",
        edgecolors="black",
        label="Línea base v1.0.0",
    )
    ax.scatter(
        ganador["brecha_sobreajuste"],
        ganador["costo_cv_usd"],
        s=260,
        marker="*",
        color="#e53e3e",
        label=f"Seleccionado: {ganador['configuracion']}",
    )
    ax.axvline(limite, linestyle="--", color="gray")
    ax.text(limite, ax.get_ylim()[1], f" límite gate {limite}", va="top", color="gray")
    ax.set_xlabel("Brecha de sobreajuste (ROC-AUC entrenamiento − validación cruzada)")
    ax.set_ylabel("Costo fuera de pliegue en entrenamiento (USD)")
    ax.set_title(f"Optimización: {len(tabla)} configuraciones registradas en MLflow")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(DIR_IMAGENES / "experimentos_costo_vs_sobreajuste.png", dpi=150)
    plt.close(fig)

    print(f"\n{len(candidatos)}/{len(tabla)} configuraciones cumplen la brecha <= {limite}.")
    print(f"Línea base:  {base['configuracion']} costo ${base['costo_cv_usd']:,} brecha {base['brecha_sobreajuste']}")
    print(
        f"Seleccionada: {ganador['configuracion']} costo ${ganador['costo_cv_usd']:,} "
        f"brecha {ganador['brecha_sobreajuste']} PR-AUC {ganador['pr_auc_cv']}"
    )
    print(f"Configuración: {ganador['config']}")


if __name__ == "__main__":
    main()
