"""Pruebas de la API de detección de fraude.

Ejecutar desde la raíz del repositorio:
    .venv/bin/pytest fuentes/backend/tests -v
"""

import json

import pytest
from fastapi.testclient import TestClient

from app.auditoria import verificar_cadena
from app.main import BITACORA, COLUMNAS, DATOS, LIMITE_VALOR, UMBRAL, VARIABLES_API, VERSION_MODELO, app
from app.monitoreo import MonitorDeriva

cliente = TestClient(app)


def transaccion_del_dataset(clase):
    """Primera transacción del dataset con la clase indicada."""
    return DATOS[DATOS["es_fraude"] == clase].iloc[0][VARIABLES_API].to_dict()


def test_salud():
    respuesta = cliente.get("/api/salud")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok", "modelo_cargado": True, "modelo_version": VERSION_MODELO}


def test_info_modelo_con_version_y_linaje():
    datos = cliente.get("/api/modelo").json()
    assert datos["version"] == VERSION_MODELO
    assert datos["algoritmo"] == "RandomForestClassifier"
    assert set(datos["variables"]) <= set(VARIABLES_API)
    assert datos["variables_entrada"] == VARIABLES_API
    assert 0 < datos["umbral"] < 1
    assert len(datos["linaje"]["artefacto_sha256"]) == 64
    assert len(datos["linaje"]["datos_sha256"]) == 64


@pytest.mark.parametrize("tipo", ["legitima", "fraude"])
def test_ejemplo_devuelve_las_12_variables(tipo):
    respuesta = cliente.get("/api/ejemplo", params={"tipo": tipo})
    assert respuesta.status_code == 200
    assert set(respuesta.json()) == set(VARIABLES_API)


def test_ejemplo_tipo_invalido():
    assert cliente.get("/api/ejemplo", params={"tipo": "otro"}).status_code == 422


def test_predecir_estructura_respuesta():
    respuesta = cliente.post("/api/predecir", json=transaccion_del_dataset(0))
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert 0 <= datos["probabilidad_fraude"] <= 1
    assert datos["umbral"] == round(UMBRAL, 4)
    assert datos["es_fraude"] == (datos["probabilidad_fraude"] >= datos["umbral"])
    assert datos["nivel_riesgo"] in {"bajo", "medio", "alto"}
    assert datos["modelo_version"] == VERSION_MODELO
    assert respuesta.headers["X-Request-ID"] == datos["id"]


def test_fraude_recibe_mas_probabilidad_que_legitima_en_promedio():
    def probabilidad_media(clase):
        filas = DATOS[DATOS["es_fraude"] == clase].head(30)[VARIABLES_API]
        return sum(
            cliente.post("/api/predecir", json=fila.to_dict()).json()["probabilidad_fraude"]
            for _, fila in filas.iterrows()
        ) / len(filas)

    assert probabilidad_media(1) > probabilidad_media(0)


def test_predecir_falta_variable():
    transaccion = transaccion_del_dataset(0)
    transaccion.pop("monto_transaccion")
    assert cliente.post("/api/predecir", json=transaccion).status_code == 422


def test_predecir_variable_extra():
    transaccion = transaccion_del_dataset(0) | {"campo_desconocido": 1}
    assert cliente.post("/api/predecir", json=transaccion).status_code == 422


def test_predecir_valor_no_numerico():
    transaccion = transaccion_del_dataset(0) | {"frecuencia_24h": "alto"}
    assert cliente.post("/api/predecir", json=transaccion).status_code == 422


def enviar_crudo(transaccion):
    """POST con NaN/Infinity tal cual (JSON no estándar que sí aceptan muchos clientes)."""
    return cliente.post(
        "/api/predecir",
        content=json.dumps(transaccion, allow_nan=True),
        headers={"Content-Type": "application/json"},
    )


@pytest.mark.parametrize("valor", [float("nan"), float("inf"), float("-inf"), 1e308, -1e308, 1e6, LIMITE_VALOR + 0.01])
def test_predecir_rechaza_valores_extremos(valor):
    transaccion = transaccion_del_dataset(0) | {"monto_transaccion": valor}
    respuesta = enviar_crudo(transaccion)
    assert respuesta.status_code == 422
    assert respuesta.json()["detail"][0]["loc"] == ["body", "monto_transaccion"]


@pytest.mark.parametrize("valor", [LIMITE_VALOR, -LIMITE_VALOR])
def test_predecir_acepta_valores_en_el_limite(valor):
    transaccion = transaccion_del_dataset(0) | {"monto_transaccion": valor}
    assert enviar_crudo(transaccion).status_code == 200


# ---------------------------------------------------------------- monitoreo y auditoría


def test_metricas_prometheus():
    cliente.post("/api/predecir", json=transaccion_del_dataset(1))
    texto = cliente.get("/metrics").text
    assert "fraude_predicciones_total" in texto
    assert "fraude_latencia_segundos_bucket" in texto
    assert 'fraude_modelo_info{algoritmo="RandomForestClassifier"' in texto or "fraude_modelo_info{" in texto
    assert f'version="{VERSION_MODELO}"' in texto


def test_errores_de_validacion_se_cuentan():
    def contador():
        for linea in cliente.get("/metrics").text.splitlines():
            if linea.startswith("fraude_errores_validacion_total "):
                return float(linea.split()[1])
        return 0.0

    antes = contador()
    cliente.post("/api/predecir", json={"monto_transaccion": 1})
    assert contador() == antes + 1


def test_request_id_del_cliente_se_respeta():
    respuesta = cliente.post("/api/predecir", json=transaccion_del_dataset(0), headers={"X-Request-ID": "abc-123"})
    assert respuesta.json()["id"] == "abc-123"


def test_endpoint_monitoreo():
    datos = cliente.get("/api/monitoreo").json()
    assert datos["modelo_version"] == VERSION_MODELO
    assert datos["estado"] in {"datos_insuficientes", "estable", "advertencia", "alerta"}
    assert set(datos["distribucion_riesgo"]) == {"bajo", "medio", "alto"}


def _monitor():
    from app.main import artefacto

    return MonitorDeriva(artefacto["referencia_deriva"], COLUMNAS, tamano=300, minimo=100, cada=25)


def test_monitor_estable_con_datos_de_entrenamiento():
    from app.main import MODELO

    monitor = _monitor()
    muestra = DATOS.sample(300, random_state=1)
    probabilidades = MODELO.predict_proba(muestra[COLUMNAS])[:, 1]
    for (_, fila), probabilidad in zip(muestra.iterrows(), probabilidades, strict=True):
        monitor.registrar(fila[VARIABLES_API].to_dict(), float(probabilidad), "bajo")
    estado = monitor.estado()
    assert estado["estado"] in {"estable", "advertencia"}
    assert estado["variables_en_alerta"] == []


def test_monitor_detecta_deriva():
    monitor = _monitor()
    for _, fila in DATOS.sample(300, random_state=2).iterrows():
        valores = fila[VARIABLES_API].to_dict()
        valores["distancia_geografica_ip"] += 2.5
        monitor.registrar(valores, 0.6, "alto")
    estado = monitor.estado()
    assert estado["estado"] == "alerta"
    assert "distancia_geografica_ip" in estado["variables_en_alerta"]


def test_bitacora_encadenada_y_verificable():
    for clase in (0, 1, 0):
        cliente.post("/api/predecir", json=transaccion_del_dataset(clase))
    lineas = BITACORA.ruta.read_text(encoding="utf-8").splitlines()
    validos, error = verificar_cadena(lineas)
    assert error is None and validos == len(lineas) >= 3
    registro = json.loads(lineas[-1])
    assert registro["modelo_version"] == VERSION_MODELO
    assert set(registro["entrada"]) == set(VARIABLES_API)


def test_bitacora_detecta_manipulacion():
    lineas = BITACORA.ruta.read_text(encoding="utf-8").splitlines()
    alterado = json.loads(lineas[0])
    alterado["probabilidad"] = 0.0001
    _, error = verificar_cadena([json.dumps(alterado), *lineas[1:]])
    assert error and "modificado" in error
    _, error = verificar_cadena(lineas[1:])
    assert error and "borrado" in error
