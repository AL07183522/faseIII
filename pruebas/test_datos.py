"""Pruebas de datos: el dataset cumple su contrato y el validador detecta violaciones."""

import pandas as pd
import pytest

from fuentes.pipeline.comun import RAIZ, cargar_params, leer_json
from fuentes.pipeline.validar_datos import validar

PARAMS = cargar_params()
CONTRATO = leer_json(RAIZ / PARAMS["datos"]["contrato"])
DATOS = pd.read_csv(RAIZ / PARAMS["datos"]["ruta"])


def fallidas(datos):
    return {r["nombre"] for r in validar(datos, CONTRATO) if not r["ok"]}


def test_dataset_cumple_el_contrato():
    assert fallidas(DATOS) == set()


def test_tasa_de_fraude_esperada():
    assert DATOS["es_fraude"].mean() == pytest.approx(0.124, abs=0.01)


def test_detecta_columna_faltante():
    assert "esquema_columnas" in fallidas(DATOS.drop(columns="monto_transaccion"))


def test_detecta_columna_inesperada():
    assert "esquema_columnas" in fallidas(DATOS.assign(columna_nueva=1.0))


def test_detecta_nulos():
    datos = DATOS.copy()
    datos.loc[0, "frecuencia_24h"] = None
    assert "sin_nulos" in fallidas(datos)


def test_detecta_valores_fuera_de_rango():
    datos = DATOS.copy()
    datos.loc[0, "distancia_geografica_ip"] = 50.0
    assert "rango:distancia_geografica_ip" in fallidas(datos)


def test_detecta_tipo_no_numerico():
    datos = DATOS.copy()
    datos["monto_transaccion"] = datos["monto_transaccion"].astype(str)
    assert "tipo:monto_transaccion" in fallidas(datos)


def test_detecta_objetivo_invalido():
    datos = DATOS.copy()
    datos.loc[0, "es_fraude"] = 2
    assert "valores_objetivo" in fallidas(datos)


def test_detecta_tasa_de_fraude_anomala():
    datos = DATOS.copy()
    datos["es_fraude"] = 0
    assert "tasa_fraude" in fallidas(datos)


def test_detecta_duplicados_y_pocas_filas():
    datos = pd.concat([DATOS.head(500)] * 3)
    assert {"duplicados", "filas_minimas"} <= fallidas(datos)
