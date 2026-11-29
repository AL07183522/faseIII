"""Monitoreo y auditoría de la API.

* Métricas Prometheus (tráfico, latencia, errores, distribución de decisiones).
* Deriva en línea: PSI de cada variable y de la probabilidad sobre una ventana
  deslizante de las últimas N predicciones, contra la referencia guardada en
  el artefacto del modelo durante el entrenamiento.
* Bitácora de auditoría: una línea JSON por predicción, encadenada con SHA-256
  (cada registro incluye el hash del anterior), de modo que cualquier
  modificación o borrado posterior es detectable.
"""

import hashlib
import json
import threading
from collections import deque
from pathlib import Path

import numpy as np
from prometheus_client import Counter, Gauge, Histogram

PETICIONES = Counter("fraude_peticiones_total", "Peticiones HTTP atendidas.", ["ruta", "metodo", "codigo"])
LATENCIA = Histogram(
    "fraude_latencia_segundos",
    "Latencia de las peticiones HTTP.",
    ["ruta"],
    buckets=(0.002, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
)
PREDICCIONES = Counter("fraude_predicciones_total", "Predicciones por nivel de riesgo.", ["nivel_riesgo"])
PROBABILIDAD = Histogram(
    "fraude_probabilidad",
    "Probabilidad de fraude estimada.",
    buckets=(0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
ERRORES_VALIDACION = Counter("fraude_errores_validacion_total", "Peticiones rechazadas por validación (422).")
MODELO_INFO = Gauge("fraude_modelo_info", "Modelo cargado (valor 1).", ["version", "algoritmo", "umbral", "artefacto"])
PSI = Gauge("fraude_psi", "PSI de la ventana deslizante frente a la referencia de entrenamiento.", ["variable"])
VENTANA = Gauge("fraude_ventana_monitoreo", "Predicciones en la ventana deslizante de monitoreo.")


def psi(referencia, actual, epsilon=1e-4):
    ref = np.clip(np.asarray(referencia, dtype=float), epsilon, None)
    act = np.clip(np.asarray(actual, dtype=float), epsilon, None)
    return float(np.sum((act - ref) * np.log(act / ref)))


def proporciones(valores, cortes):
    conteos = np.bincount(np.searchsorted(cortes, valores, side="right"), minlength=len(cortes) + 1)
    return conteos / max(len(valores), 1)


class MonitorDeriva:
    """Ventana deslizante de entradas y probabilidades con PSI por variable."""

    def __init__(self, referencia, columnas, tamano=500, minimo=100, cada=25, advertencia=0.10, alerta=0.25):
        self.referencia = referencia
        self.columnas = columnas
        self.minimo, self.cada = minimo, cada
        self.advertencia, self.alerta = advertencia, alerta
        self.entradas = deque(maxlen=tamano)
        self.probabilidades = deque(maxlen=tamano)
        self.niveles = deque(maxlen=tamano)
        self.desde_calculo = 0
        self.ultimo = {}
        self._candado = threading.Lock()

    def registrar(self, fila, probabilidad, nivel):
        with self._candado:
            self.entradas.append([fila[c] for c in self.columnas])
            self.probabilidades.append(probabilidad)
            self.niveles.append(nivel)
            self.desde_calculo += 1
            VENTANA.set(len(self.entradas))
            if len(self.entradas) >= self.minimo and self.desde_calculo >= self.cada:
                self._calcular()

    def _calcular(self):
        self.desde_calculo = 0
        matriz = np.asarray(self.entradas, dtype=float)
        resultado = {}
        for indice, columna in enumerate(self.columnas):
            ref = self.referencia[columna]
            resultado[columna] = psi(ref["proporciones"], proporciones(matriz[:, indice], ref["cortes"]))
        ref = self.referencia["__probabilidad__"]
        resultado["probabilidad"] = psi(
            ref["proporciones"], proporciones(np.asarray(self.probabilidades), ref["cortes"])
        )
        for variable, valor in resultado.items():
            PSI.labels(variable=variable).set(round(valor, 4))
        self.ultimo = resultado

    def estado(self):
        with self._candado:
            if len(self.entradas) >= self.minimo and self.desde_calculo:
                self._calcular()
            maximo = max(self.ultimo.values(), default=0.0)
            if len(self.entradas) < self.minimo:
                estado = "datos_insuficientes"
            elif maximo >= self.alerta:
                estado = "alerta"
            elif maximo >= self.advertencia:
                estado = "advertencia"
            else:
                estado = "estable"
            niveles = list(self.niveles)
            return {
                "estado": estado,
                "ventana": len(self.entradas),
                "minimo_para_calcular": self.minimo,
                "umbrales_psi": {"advertencia": self.advertencia, "alerta": self.alerta},
                "psi": {k: round(v, 4) for k, v in sorted(self.ultimo.items(), key=lambda par: -par[1])},
                "variables_en_alerta": [k for k, v in self.ultimo.items() if v >= self.alerta],
                "distribucion_riesgo": {n: niveles.count(n) for n in ("bajo", "medio", "alto")},
            }


class BitacoraAuditoria:
    """Bitácora JSONL encadenada por hash (append-only)."""

    GENESIS = "0" * 64

    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._candado = threading.Lock()
        self.ultimo_hash = self.GENESIS
        if self.ruta.exists():
            with open(self.ruta, "rb") as archivo:
                ultima = deque(archivo, maxlen=1)
            if ultima and ultima[0].strip():
                self.ultimo_hash = json.loads(ultima[0])["hash"]

    @staticmethod
    def calcular_hash(registro):
        contenido = {k: v for k, v in registro.items() if k != "hash"}
        return hashlib.sha256(json.dumps(contenido, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def escribir(self, registro):
        with self._candado:
            registro = {**registro, "hash_anterior": self.ultimo_hash}
            registro["hash"] = self.calcular_hash(registro)
            with open(self.ruta, "a", encoding="utf-8") as archivo:
                archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
            self.ultimo_hash = registro["hash"]
        return registro["hash"]


def verificar_cadena(lineas):
    """Devuelve (registros_validos, error) recorriendo la cadena de hashes."""
    anterior = BitacoraAuditoria.GENESIS
    for numero, linea in enumerate(lineas, start=1):
        if not linea.strip():
            continue
        registro = json.loads(linea)
        if registro.get("hash_anterior") != anterior:
            return numero - 1, f"línea {numero}: el hash anterior no coincide (registro borrado o reordenado)"
        if BitacoraAuditoria.calcular_hash(registro) != registro.get("hash"):
            return numero - 1, f"línea {numero}: el contenido no coincide con su hash (registro modificado)"
        anterior = registro["hash"]
    return numero if lineas else 0, None
