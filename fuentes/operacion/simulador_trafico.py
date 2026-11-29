"""Simulador de tráfico productivo contra la API (a través de nginx).

Escenarios:
  normal  Transacciones muestreadas del dataset con ruido leve.
  deriva  Cambio de población: clientes conectándose desde IPs más lejanas,
          dispositivos nuevos y montos fuera de su hábito (p. ej. una campaña
          de fraude nueva o la apertura de un mercado).
Además envía una fracción de peticiones inválidas para ejercitar el
monitoreo de errores.

Uso:
    python -m fuentes.operacion.simulador_trafico --url http://localhost:8080 -n 600 --escenario normal
"""

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from fuentes.pipeline.comun import RAIZ

VARIABLES = [
    "monto_transaccion", "frecuencia_24h", "desvio_monto_habitual", "distancia_geografica_ip",
    "score_dispositivo_nuevo", "intentos_fallidos_previos", "antiguedad_cuenta_meses", "hora_transaccion_riesgo",
    "tipo_comercio_riesgo", "uso_vpn_proxy", "transaccion_internacional", "ratio_limite_credito",
]  # fmt: skip
DERIVA = {"distancia_geografica_ip": 2.0, "score_dispositivo_nuevo": 1.5, "desvio_monto_habitual": 1.0}


def generar(n, escenario, semilla):
    datos = pd.read_csv(RAIZ / "datos" / "datos_fraude.csv")
    rng = np.random.default_rng(semilla)
    muestra = datos.sample(n, replace=True, random_state=semilla)[VARIABLES].reset_index(drop=True)
    muestra += rng.normal(scale=0.05, size=muestra.shape)
    if escenario == "deriva":
        for variable, desplazamiento in DERIVA.items():
            muestra[variable] += desplazamiento
    return muestra.clip(-99, 99).round(4).to_dict(orient="records")


def enviar(url, cuerpo, pausa=0.0):
    if pausa:
        time.sleep(pausa)
    peticion = urllib.request.Request(
        f"{url}/api/predecir", data=json.dumps(cuerpo).encode(), headers={"Content-Type": "application/json"}
    )
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(peticion, timeout=10) as respuesta:
            datos = json.loads(respuesta.read())
            return respuesta.status, datos.get("nivel_riesgo"), (time.perf_counter() - inicio) * 1000
    except urllib.error.HTTPError as error:
        return error.code, None, (time.perf_counter() - inicio) * 1000
    except urllib.error.URLError:
        return 0, None, (time.perf_counter() - inicio) * 1000


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("-n", type=int, default=600)
    parser.add_argument("--escenario", choices=["normal", "deriva"], default="normal")
    parser.add_argument("--invalidas", type=float, default=0.02, help="Fracción de peticiones inválidas.")
    parser.add_argument("--concurrencia", type=int, default=4)
    parser.add_argument("--semilla", type=int, default=7)
    parser.add_argument("--pausa", type=float, default=0.0, help="Segundos de espera por petición y hilo.")
    args = parser.parse_args(argv)

    cuerpos = generar(args.n, args.escenario, args.semilla)
    rng = np.random.default_rng(args.semilla)
    for i in np.flatnonzero(rng.random(len(cuerpos)) < args.invalidas):
        cuerpos[i] = {"monto_transaccion": "no-numerico"}

    inicio = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.concurrencia) as grupo:
        resultados = list(grupo.map(lambda cuerpo: enviar(args.url, cuerpo, args.pausa), cuerpos))
    duracion = time.perf_counter() - inicio

    codigos = Counter(codigo for codigo, _, _ in resultados)
    niveles = Counter(nivel for _, nivel, _ in resultados if nivel)
    latencias = sorted(latencia for codigo, _, latencia in resultados if codigo == 200)
    resumen = {
        "escenario": args.escenario,
        "peticiones": len(resultados),
        "duracion_s": round(duracion, 2),
        "rps": round(len(resultados) / duracion, 1),
        "codigos": dict(codigos),
        "niveles_riesgo": dict(niveles),
        "latencia_ms": {
            "media": round(statistics.mean(latencias), 2) if latencias else None,
            "p95": round(latencias[int(0.95 * (len(latencias) - 1))], 2) if latencias else None,
        },
    }
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    return 0 if codigos.get(200) else 1


if __name__ == "__main__":
    raise SystemExit(main())
