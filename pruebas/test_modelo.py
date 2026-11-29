"""Pruebas de comportamiento del modelo entrenado (se omiten si aún no se entrena)."""

import joblib
import numpy as np
import pandas as pd
import pytest

from fuentes.pipeline.comun import RAIZ, RUTA_ARTEFACTO, cargar_params

pytestmark = pytest.mark.skipif(not RUTA_ARTEFACTO.exists(), reason="Ejecutar antes fuentes.pipeline.entrenar")

PARAMS = cargar_params()


@pytest.fixture(scope="module")
def artefacto():
    return joblib.load(RUTA_ARTEFACTO)


@pytest.fixture(scope="module")
def datos():
    return pd.read_csv(RAIZ / PARAMS["datos"]["ruta"])


def test_artefacto_completo_y_coherente_con_params(artefacto):
    assert {"version", "modelo", "umbral", "columnas", "linaje", "referencia_deriva"} <= set(artefacto)
    assert artefacto["version"] == str(PARAMS["modelo"]["version"])
    assert not set(PARAMS["modelo"]["variables_excluidas"]) & set(artefacto["columnas"])
    assert 0 < artefacto["umbral"] < 0.5


def test_probabilidades_validas_y_deterministas(artefacto, datos):
    X = datos[artefacto["columnas"]].head(200)
    p1 = artefacto["modelo"].predict_proba(X)[:, 1]
    p2 = artefacto["modelo"].predict_proba(X)[:, 1]
    assert np.all((p1 >= 0) & (p1 <= 1))
    assert np.array_equal(p1, p2)


def test_fraudes_reciben_mas_probabilidad(artefacto, datos):
    probabilidades = artefacto["modelo"].predict_proba(datos[artefacto["columnas"]])[:, 1]
    assert probabilidades[datos["es_fraude"] == 1].mean() > 2 * probabilidades[datos["es_fraude"] == 0].mean()


def test_direccion_esperada_de_la_variable_mas_importante(artefacto, datos):
    """Prueba direccional: alejar el monto del hábito del cliente no debe bajar el riesgo medio."""
    X = datos[datos["es_fraude"] == 0][artefacto["columnas"]].head(300)
    base = artefacto["modelo"].predict_proba(X)[:, 1].mean()
    X_mod = X.assign(desvio_monto_habitual=X["desvio_monto_habitual"] + 3)
    assert artefacto["modelo"].predict_proba(X_mod)[:, 1].mean() >= base


def test_robusto_a_perturbaciones_minimas(artefacto, datos):
    """Prueba de invariancia: ruido de 0.001 no cambia la decisión en más del 2 % de los casos."""
    X = datos[artefacto["columnas"]].head(500)
    umbral = artefacto["umbral"]
    antes = artefacto["modelo"].predict_proba(X)[:, 1] >= umbral
    ruido = np.random.default_rng(0).normal(scale=0.001, size=X.shape)
    despues = artefacto["modelo"].predict_proba(X + ruido)[:, 1] >= umbral
    assert (antes != despues).mean() <= 0.02
