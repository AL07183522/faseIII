"""Etapa 2 del pipeline: entrenamiento, evaluación y empaquetado del modelo.

Evoluciona fuentes/modelo_random_forest.py de la fase II:
  * Los hiperparámetros, costos y semilla se leen de params.yaml (no del código).
  * El umbral se elige con predicciones fuera de pliegue del entrenamiento.
  * Se mide la brecha de sobreajuste y la importancia por permutación.
  * El artefacto incluye versión, linaje (hash de datos y commit) y la
    distribución de referencia que la API usa para vigilar la deriva.

Uso:
    python -m fuentes.pipeline.entrenar
"""

import time

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    average_precision_score,
    confusion_matrix,
    fbeta_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from fuentes.pipeline.comun import (
    DIR_IMAGENES,
    DIR_REPORTES,
    RAIZ,
    RUTA_ARTEFACTO,
    ahora_iso,
    buscar_umbral_optimo,
    cargar_params,
    cortes_por_cuantiles,
    escribir_json,
    git_sha,
    proporciones,
    sha256_archivo,
)

ALGORITMOS = {
    "RandomForestClassifier": lambda hp, semilla: RandomForestClassifier(**hp, random_state=semilla, n_jobs=-1),
    "HistGradientBoostingClassifier": lambda hp, semilla: HistGradientBoostingClassifier(**hp, random_state=semilla),
    "LogisticRegression": lambda hp, semilla: make_pipeline(StandardScaler(), LogisticRegression(**hp, max_iter=2000)),
}


def crear_modelo(algoritmo, hiperparametros, semilla):
    return ALGORITMOS[algoritmo](dict(hiperparametros), semilla)


def cargar_datos(params):
    datos = pd.read_csv(RAIZ / params["datos"]["ruta"])
    objetivo = params["datos"]["objetivo"]
    excluidas = params["modelo"].get("variables_excluidas") or []
    X = datos.drop(columns=[objetivo, *excluidas])
    return X, datos[objetivo]


def particionar(X, y, params):
    return train_test_split(
        X, y, test_size=params["datos"]["proporcion_prueba"], stratify=y, random_state=params["datos"]["semilla"]
    )


def evaluar_umbral(y_real, probabilidades, umbral, costo_fn, costo_fp):
    y_pred = (probabilidades >= umbral).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_real, y_pred, labels=[0, 1]).ravel()
    return {
        "umbral": round(float(umbral), 4),
        "recall": round(float(recall_score(y_real, y_pred)), 4),
        "precision": round(float(precision_score(y_real, y_pred, zero_division=0)), 4),
        "f2": round(float(fbeta_score(y_real, y_pred, beta=2)), 4),
        "tasa_falsas_alarmas": round(float(fp / (fp + tn)), 4),
        "matriz_confusion": {"TN": int(tn), "FP": int(fp), "FN": int(fn), "TP": int(tp)},
        "costo_total_usd": int(costo_fn * fn + costo_fp * fp),
    }


def probabilidades_oof(algoritmo, hiperparametros, X, y, params):
    semilla = params["datos"]["semilla"]
    validacion = StratifiedKFold(n_splits=params["modelo"]["pliegues_validacion"], shuffle=True, random_state=semilla)
    return cross_val_predict(
        crear_modelo(algoritmo, hiperparametros, semilla), X, y, cv=validacion, method="predict_proba"
    )[:, 1]


def latencia_inferencia_ms(modelo, X, repeticiones=200):
    """Latencia de predecir una sola transacción (como hace la API)."""
    filas = [X.iloc[[i % len(X)]] for i in range(repeticiones)]
    tiempos = []
    for fila in filas:
        inicio = time.perf_counter()
        modelo.predict_proba(fila)
        tiempos.append((time.perf_counter() - inicio) * 1000)
    return {
        "media": round(float(np.mean(tiempos)), 2),
        "p50": round(float(np.percentile(tiempos, 50)), 2),
        "p95": round(float(np.percentile(tiempos, 95)), 2),
    }


def ajustar_para_inferencia(modelo):
    """Una transacción por petición: el paralelismo por árbol solo añade sobrecarga."""
    if hasattr(modelo, "n_jobs"):
        modelo.set_params(n_jobs=1)
    return modelo


def referencia_deriva(X_train, prob_prueba, intervalos):
    """Cortes por cuantiles y proporciones de referencia para calcular PSI."""
    referencia = {}
    for columna in X_train.columns:
        cortes = cortes_por_cuantiles(X_train[columna].to_numpy(), intervalos)
        referencia[columna] = {"cortes": cortes, "proporciones": proporciones(X_train[columna].to_numpy(), cortes)}
    cortes = cortes_por_cuantiles(prob_prueba, intervalos)
    referencia["__probabilidad__"] = {"cortes": cortes, "proporciones": proporciones(prob_prueba, cortes)}
    return referencia


def graficar(y_test, prob_test, umbral, importancias, version):
    DIR_IMAGENES.mkdir(exist_ok=True)
    fig, ax = plt.subplots(figsize=(5, 4))
    ConfusionMatrixDisplay.from_predictions(
        y_test, (prob_test >= umbral).astype(int), display_labels=["Legítima", "Fraude"], cmap="Blues", ax=ax
    )
    ax.set_title(f"Modelo v{version} — umbral {umbral:.2f}")
    fig.tight_layout()
    fig.savefig(DIR_IMAGENES / "modelo_matriz_confusion.png", dpi=150)
    plt.close(fig)

    serie = pd.Series(importancias).sort_values()
    fig, ax = plt.subplots(figsize=(7, 5))
    serie.plot.barh(ax=ax, color="#2b6cb0")
    ax.set_title(f"Modelo v{version} — importancia por permutación (PR-AUC)")
    ax.set_xlabel("Caída media de PR-AUC al permutar la variable")
    fig.tight_layout()
    fig.savefig(DIR_IMAGENES / "modelo_importancia_permutacion.png", dpi=150)
    plt.close(fig)


def main():
    params = cargar_params()
    p_modelo, p_negocio = params["modelo"], params["negocio"]
    costo_fn, costo_fp = p_negocio["costo_falso_negativo_usd"], p_negocio["costo_falso_positivo_usd"]
    semilla = params["datos"]["semilla"]
    version = str(p_modelo["version"])

    X, y = cargar_datos(params)
    X_train, X_test, y_train, y_test = particionar(X, y, params)
    print(f"Modelo v{version} ({p_modelo['algoritmo']}) — {X.shape[1]} variables")
    print(
        f"Entrenamiento: {len(X_train)} registros ({int(y_train.sum())} fraudes) | "
        f"Prueba: {len(X_test)} ({int(y_test.sum())} fraudes)"
    )

    inicio = time.perf_counter()
    prob_oof = probabilidades_oof(p_modelo["algoritmo"], p_modelo["hiperparametros"], X_train, y_train, params)
    umbral, costo_oof = buscar_umbral_optimo(y_train, prob_oof, costo_fn, costo_fp)
    modelo = crear_modelo(p_modelo["algoritmo"], p_modelo["hiperparametros"], semilla).fit(X_train, y_train)
    segundos_entrenamiento = round(time.perf_counter() - inicio, 2)
    ajustar_para_inferencia(modelo)

    prob_train = modelo.predict_proba(X_train)[:, 1]
    prob_test = modelo.predict_proba(X_test)[:, 1]
    roc_train, roc_cv = roc_auc_score(y_train, prob_train), roc_auc_score(y_train, prob_oof)

    permutacion = permutation_importance(
        modelo, X_test, y_test, scoring="average_precision", n_repeats=10, random_state=semilla, n_jobs=-1
    )
    importancias = dict(
        sorted(zip(X.columns, np.round(permutacion.importances_mean, 4).tolist(), strict=True), key=lambda par: -par[1])
    )

    metricas = {
        "version": version,
        "algoritmo": p_modelo["algoritmo"],
        "hiperparametros": p_modelo["hiperparametros"],
        "variables": list(X.columns),
        "particion": {"entrenamiento": len(X_train), "prueba": len(X_test), "fraudes_prueba": int(y_test.sum())},
        "roc_auc": round(float(roc_auc_score(y_test, prob_test)), 4),
        "pr_auc": round(float(average_precision_score(y_test, prob_test)), 4),
        "sobreajuste": {
            "roc_auc_entrenamiento": round(float(roc_train), 4),
            "roc_auc_validacion_cruzada": round(float(roc_cv), 4),
            "pr_auc_validacion_cruzada": round(float(average_precision_score(y_train, prob_oof)), 4),
            "brecha_roc_auc": round(float(roc_train - roc_cv), 4),
        },
        "costo_validacion_cruzada_usd": costo_oof,
        "umbral_0_5": evaluar_umbral(y_test, prob_test, 0.5, costo_fn, costo_fp),
        "umbral_optimo_costo": evaluar_umbral(y_test, prob_test, umbral, costo_fn, costo_fp),
        "importancia_permutacion": importancias,
        "latencia_inferencia_ms": latencia_inferencia_ms(modelo, X_test),
        "segundos_entrenamiento": segundos_entrenamiento,
    }

    linaje = {
        "fecha_entrenamiento": ahora_iso(),
        "git_sha": git_sha(),
        "datos_sha256": sha256_archivo(RAIZ / params["datos"]["ruta"]),
        "params_sha256": sha256_archivo(RAIZ / "params.yaml"),
    }
    RUTA_ARTEFACTO.parent.mkdir(exist_ok=True)
    joblib.dump(
        {
            "version": version,
            "modelo": modelo,
            "umbral": umbral,
            "columnas": list(X.columns),
            "metricas": {k: metricas[k] for k in ("roc_auc", "pr_auc", "umbral_optimo_costo")},
            "linaje": linaje,
            "referencia_deriva": referencia_deriva(X_train, prob_test, params["monitoreo"]["intervalos_psi"]),
        },
        RUTA_ARTEFACTO,
    )
    linaje["artefacto_sha256"] = sha256_archivo(RUTA_ARTEFACTO)
    metricas["linaje"] = linaje
    escribir_json(DIR_REPORTES / "metricas.json", metricas)
    graficar(y_test, prob_test, umbral, importancias, version)

    opt = metricas["umbral_optimo_costo"]
    print(
        f"ROC-AUC {metricas['roc_auc']} | PR-AUC {metricas['pr_auc']} | "
        f"brecha sobreajuste {metricas['sobreajuste']['brecha_roc_auc']}"
    )
    print(
        f"Umbral {umbral} -> recall {opt['recall']} precision {opt['precision']} "
        f"FP {opt['matriz_confusion']['FP']} FN {opt['matriz_confusion']['FN']} costo ${opt['costo_total_usd']:,}"
    )
    print(
        f"Latencia p95 {metricas['latencia_inferencia_ms']['p95']} ms | artefacto "
        f"{RUTA_ARTEFACTO.relative_to(RAIZ)} sha256 {linaje['artefacto_sha256'][:12]}"
    )


if __name__ == "__main__":
    main()
