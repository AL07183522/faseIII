"""Pruebas unitarias de las etapas del pipeline (costos, umbral, PSI, gate y registro)."""

import copy

import numpy as np
import pytest

from fuentes.pipeline.comun import buscar_umbral_optimo, cortes_por_cuantiles, costo_total, proporciones, psi
from fuentes.pipeline.evaluar import evaluar_gate
from fuentes.pipeline.registrar import ficha_modelo, promover, registrar

GATES = {
    "pr_auc_minimo": 0.70,
    "recall_minimo": 0.90,
    "brecha_sobreajuste_maxima": 0.07,
    "tolerancia_costo": 0.05,
    "tolerancia_pr_auc": 0.02,
    "latencia_p95_maxima_ms": 50,
    "tolerancia_reproducibilidad": 0.01,
}
BUENO = {
    "pr_auc": 0.80,
    "roc_auc": 0.93,
    "recall": 0.95,
    "brecha_sobreajuste": 0.06,
    "latencia_p95_ms": 5,
    "costo_total_usd": 12500,
}


def test_costo_total():
    y_real = np.array([1, 1, 0, 0, 0])
    y_pred = np.array([1, 0, 1, 0, 0])  # 1 FN y 1 FP
    assert costo_total(y_real, y_pred, 1500, 25) == 1525


def test_umbral_optimo_prefiere_recall_con_costos_asimetricos():
    y_real = np.array([0] * 90 + [1] * 10)
    probabilidades = np.concatenate([np.linspace(0, 0.4, 90), np.linspace(0.2, 0.9, 10)])
    umbral, costo = buscar_umbral_optimo(y_real, probabilidades, 1500, 25)
    assert umbral <= 0.2  # atrapar todos los fraudes compensa las falsas alarmas
    assert costo == costo_total(y_real, (probabilidades >= umbral).astype(int), 1500, 25)


def test_psi_cero_si_no_hay_cambio_y_alto_si_hay_deriva():
    rng = np.random.default_rng(0)
    referencia = rng.normal(size=5000)
    cortes = cortes_por_cuantiles(referencia, 10)
    base = proporciones(referencia, cortes)
    assert psi(base, proporciones(rng.normal(size=5000), cortes)) < 0.05
    assert psi(base, proporciones(rng.normal(loc=1.0, size=5000), cortes)) > 0.25


def test_gate_aprueba_modelo_que_cumple():
    campeon = {"version": "1.0.0", "pr_auc": 0.77, "costo_total_usd": 16275}
    reglas = evaluar_gate(BUENO, GATES, campeon)
    assert all(r["ok"] for r in reglas)
    assert len(reglas) == 6


@pytest.mark.parametrize(
    "cambio, reglas_fallidas",
    [
        ({"pr_auc": 0.65}, ["PR-AUC mínimo", "PR-AUC vs. campeón v1.0.0"]),
        ({"pr_auc": 0.74}, ["PR-AUC vs. campeón v1.0.0"]),
        ({"recall": 0.85}, ["Recall mínimo (umbral de costo)"]),
        ({"brecha_sobreajuste": 0.09}, ["Brecha de sobreajuste"]),
        ({"latencia_p95_ms": 80}, ["Latencia p95 de inferencia (ms)"]),
        ({"costo_total_usd": 18000}, ["Costo vs. campeón v1.0.0"]),
    ],
)
def test_gate_rechaza(cambio, reglas_fallidas):
    campeon = {"version": "1.0.0", "pr_auc": 0.77, "costo_total_usd": 16275}
    reglas = evaluar_gate({**BUENO, **cambio}, GATES, campeon)
    assert [r["regla"] for r in reglas if not r["ok"]] == reglas_fallidas


def test_gate_detecta_falta_de_reproducibilidad():
    registrada = {**BUENO, "pr_auc": 0.85}
    fallidas = [r["regla"] for r in evaluar_gate(BUENO, GATES, registrada=registrada) if not r["ok"]]
    assert fallidas == ["Reproducibilidad pr_auc"]


def metricas_falsas(version, costo=12500):
    return {
        "version": version,
        "algoritmo": "RandomForestClassifier",
        "hiperparametros": {},
        "variables": ["a"],
        "roc_auc": 0.93,
        "pr_auc": 0.80,
        "sobreajuste": {"brecha_roc_auc": 0.06},
        "latencia_inferencia_ms": {"p95": 5},
        "umbral_optimo_costo": {
            "umbral": 0.15,
            "recall": 0.95,
            "precision": 0.25,
            "tasa_falsas_alarmas": 0.4,
            "matriz_confusion": {"FN": 4, "FP": 260},
            "costo_total_usd": costo,
        },
        "linaje": {"git_sha": "abc", "datos_sha256": "d" * 64, "artefacto_sha256": "e" * 64},
    }


def test_registro_y_promocion_con_retiro_del_campeon():
    registro = {"modelo": "x", "campeon": None, "versiones": []}
    gate_ok = {"aprobado": True, "fecha": "hoy", "campeon": None}
    registrar(registro, metricas_falsas("1.0.0"), gate_ok)
    promover(registro, "1.0.0", "img:1")
    registrar(registro, metricas_falsas("2.0.0"), {**gate_ok, "campeon": "1.0.0"})
    promover(registro, "2.0.0", "img:2")
    estados = {v["version"]: v["estado"] for v in registro["versiones"]}
    assert estados == {"1.0.0": "retirado", "2.0.0": "produccion"}
    assert registro["campeon"] == "2.0.0"
    assert "Historial de versiones" in ficha_modelo(
        registro, {"negocio": {"costo_falso_negativo_usd": 1500, "costo_falso_positivo_usd": 25}}
    )


def test_no_se_promueve_un_modelo_rechazado_sin_excepcion():
    registro = {"modelo": "x", "campeon": None, "versiones": []}
    registrar(registro, metricas_falsas("3.0.0"), {"aprobado": False, "fecha": "hoy", "campeon": None})
    with pytest.raises(SystemExit):
        promover(copy.deepcopy(registro), "3.0.0", "img:3")
    entrada = promover(registro, "3.0.0", "img:3", excepcion="línea base heredada")
    assert entrada["excepcion_gate"]["motivo"] == "línea base heredada"
