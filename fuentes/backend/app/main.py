"""API REST de detección de fraude transaccional (fase III).

Sirve el artefacto versionado que produce el pipeline (fuentes/pipeline) y
añade monitoreo, auditoría y detección de deriva.

Endpoints:
    GET  /api/salud       Estado del servicio y versión del modelo.
    GET  /api/modelo      Versión, linaje, variables, umbral y métricas del modelo.
    GET  /api/ejemplo     Transacción real del dataset (legítima o fraude).
    POST /api/predecir    Probabilidad de fraude y decisión para una transacción.
    GET  /api/monitoreo   PSI de la ventana deslizante y distribución de decisiones.
    GET  /metrics         Métricas en formato Prometheus (no se expone por nginx).
"""

import hashlib
import math
import os
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, ConfigDict, Field

from app.auditoria import BitacoraAuditoria
from app.monitoreo import (
    ERRORES_VALIDACION,
    LATENCIA,
    MODELO_INFO,
    PETICIONES,
    PREDICCIONES,
    PROBABILIDAD,
    MonitorDeriva,
)

# En el contenedor las rutas llegan por variables de entorno; en local se usan
# las del repositorio (fuentes/backend/app/main.py -> raíz).
RAIZ = Path(__file__).resolve().parent.parent.parent.parent
RUTA_MODELO = Path(os.getenv("RUTA_MODELO") or RAIZ / "modelos" / "modelo_fraude.joblib")
RUTA_DATOS = Path(os.getenv("RUTA_DATOS") or RAIZ / "datos" / "datos_fraude.csv")
RUTA_BITACORA = Path(os.getenv("RUTA_BITACORA") or RAIZ / "bitacora" / "predicciones.jsonl")

COSTO_FN = 1500
COSTO_FP = 25

artefacto = joblib.load(RUTA_MODELO)
MODELO = artefacto["modelo"]
if hasattr(MODELO, "n_jobs"):
    MODELO.set_params(n_jobs=1)  # una transacción por petición: sin sobrecarga de hilos
COLUMNAS = artefacto["columnas"]
VERSION_MODELO = artefacto.get("version", "desconocida")
LINAJE = {
    **artefacto.get("linaje", {}),
    # Hash del archivo realmente cargado: permite auditar qué binario atendió cada predicción.
    "artefacto_sha256": hashlib.sha256(RUTA_MODELO.read_bytes()).hexdigest(),
}
UMBRAL = float(os.getenv("UMBRAL_DECISION", artefacto["umbral"]))
DATOS = pd.read_csv(RUTA_DATOS)

MONITOR = MonitorDeriva(
    artefacto["referencia_deriva"],
    COLUMNAS,
    tamano=int(os.getenv("VENTANA_MONITOREO", "500")),
    minimo=int(os.getenv("MINIMO_MONITOREO", "100")),
)
BITACORA = BitacoraAuditoria(RUTA_BITACORA)
MODELO_INFO.labels(
    version=VERSION_MODELO,
    algoritmo=type(MODELO).__name__,
    umbral=str(round(UMBRAL, 4)),
    artefacto=LINAJE.get("artefacto_sha256", "")[:12],
).set(1)

app = FastAPI(
    title="API de detección de fraude",
    description="Clasifica transacciones bancarias como legítimas o fraude. Fase III: MLOps y monitoreo.",
    version="2.0.0",
)


@app.middleware("http")
async def medir_peticiones(request: Request, call_next):
    """Latencia y conteo por ruta (plantilla, no URL, para acotar la cardinalidad)."""
    inicio = time.perf_counter()
    request.state.id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    respuesta = await call_next(request)
    ruta = request.scope.get("route").path if request.scope.get("route") else "no_encontrada"
    if ruta != "/metrics":
        LATENCIA.labels(ruta=ruta).observe(time.perf_counter() - inicio)
        PETICIONES.labels(ruta=ruta, metodo=request.method, codigo=str(respuesta.status_code)).inc()
    respuesta.headers["X-Request-ID"] = request.state.id
    respuesta.headers["X-Modelo-Version"] = VERSION_MODELO
    return respuesta


def _json_seguro(valor):
    """Convierte NaN/Infinity a texto: el JSON estándar no los admite."""
    if isinstance(valor, float) and not math.isfinite(valor):
        return str(valor)
    if isinstance(valor, dict):
        return {k: _json_seguro(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_json_seguro(v) for v in valor]
    return valor


@app.exception_handler(RequestValidationError)
async def error_de_validacion(request: Request, error: RequestValidationError):
    # El detalle de error repite la entrada recibida; si traía NaN o Infinity,
    # la respuesta 422 por defecto no se podría serializar y terminaría en 500.
    ERRORES_VALIDACION.inc()
    return JSONResponse(status_code=422, content={"detail": _json_seguro(jsonable_encoder(error.errors()))})


# En el dataset ninguna variable supera |10.06|. Se acepta hasta 100 para no
# rechazar atípicos plausibles, y se rechazan NaN, infinitos y valores enormes
# (que además desbordan el float32 que usa scikit-learn internamente).
LIMITE_VALOR = 100.0
Valor = Annotated[float, Field(ge=-LIMITE_VALOR, le=LIMITE_VALOR, allow_inf_nan=False)]


class Transaccion(BaseModel):
    """Variables de la transacción, en la misma escala que el dataset.

    El contrato de la API se mantiene con las 12 variables aunque el modelo use
    un subconjunto: así un cambio de modelo no rompe a los clientes.
    """

    model_config = ConfigDict(extra="forbid")

    monto_transaccion: Valor
    frecuencia_24h: Valor
    desvio_monto_habitual: Valor
    distancia_geografica_ip: Valor
    score_dispositivo_nuevo: Valor
    intentos_fallidos_previos: Valor
    antiguedad_cuenta_meses: Valor
    hora_transaccion_riesgo: Valor
    tipo_comercio_riesgo: Valor
    uso_vpn_proxy: Valor
    transaccion_internacional: Valor
    ratio_limite_credito: Valor


VARIABLES_API = list(Transaccion.model_fields)


class Prediccion(BaseModel):
    id: str = Field(description="Identificador de la predicción en la bitácora de auditoría.")
    probabilidad_fraude: float = Field(description="Probabilidad estimada de fraude (0 a 1).")
    umbral: float = Field(description="Umbral de decisión aplicado.")
    es_fraude: bool
    nivel_riesgo: Literal["bajo", "medio", "alto"]
    accion: str
    modelo_version: str


def nivel_de_riesgo(probabilidad: float) -> str:
    if probabilidad < UMBRAL:
        return "bajo"
    if probabilidad < 0.5:
        return "medio"
    return "alto"


ACCIONES = {
    "bajo": "Aprobar transacción",
    "medio": "Retener y solicitar autenticación reforzada",
    "alto": "Bloquear y escalar a mesa de fraude",
}


@app.get("/api/salud")
def salud():
    return {"estado": "ok", "modelo_cargado": MODELO is not None, "modelo_version": VERSION_MODELO}


@app.get("/api/modelo")
def info_modelo():
    parametros = MODELO.get_params()
    return {
        "version": VERSION_MODELO,
        "algoritmo": type(MODELO).__name__,
        "hiperparametros": {
            k: parametros[k]
            for k in (
                "n_estimators",
                "max_depth",
                "min_samples_split",
                "min_samples_leaf",
                "max_features",
                "class_weight",
            )
            if k in parametros
        },
        "variables": COLUMNAS,
        "variables_entrada": VARIABLES_API,
        "umbral": UMBRAL,
        "costos_usd": {"falso_negativo": COSTO_FN, "falso_positivo": COSTO_FP},
        "metricas_prueba": artefacto["metricas"],
        "linaje": LINAJE,
    }


@app.get("/api/ejemplo", response_model=Transaccion)
def ejemplo(tipo: Literal["legitima", "fraude"] = Query("legitima")):
    clase = 1 if tipo == "fraude" else 0
    fila = DATOS[DATOS["es_fraude"] == clase].sample(1).iloc[0]
    return fila[VARIABLES_API].to_dict()


@app.post("/api/predecir", response_model=Prediccion)
def predecir(transaccion: Transaccion, request: Request):
    inicio = time.perf_counter()
    valores = transaccion.model_dump()
    entrada = pd.DataFrame([valores])[COLUMNAS]
    try:
        probabilidad = float(MODELO.predict_proba(entrada)[0, 1])
    except Exception as error:  # pragma: no cover - fallo inesperado del modelo
        raise HTTPException(status_code=500, detail=f"Error al predecir: {error}") from error
    nivel = nivel_de_riesgo(probabilidad)
    es_fraude = probabilidad >= UMBRAL

    PREDICCIONES.labels(nivel_riesgo=nivel).inc()
    PROBABILIDAD.observe(probabilidad)
    MONITOR.registrar(valores, probabilidad, nivel)
    BITACORA.escribir(
        {
            "id": request.state.id,
            "fecha": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "modelo_version": VERSION_MODELO,
            "artefacto_sha256": LINAJE.get("artefacto_sha256"),
            "entrada": valores,
            "probabilidad": round(probabilidad, 4),
            "umbral": round(UMBRAL, 4),
            "es_fraude": es_fraude,
            "nivel_riesgo": nivel,
            "latencia_ms": round((time.perf_counter() - inicio) * 1000, 2),
        }
    )
    return Prediccion(
        id=request.state.id,
        probabilidad_fraude=round(probabilidad, 4),
        umbral=round(UMBRAL, 4),
        es_fraude=es_fraude,
        nivel_riesgo=nivel,
        accion=ACCIONES[nivel],
        modelo_version=VERSION_MODELO,
    )


@app.get("/api/monitoreo")
def monitoreo():
    return {"modelo_version": VERSION_MODELO, **MONITOR.estado()}


@app.get("/metrics", include_in_schema=False)
def metricas_prometheus():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
