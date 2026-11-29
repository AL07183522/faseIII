"""Utilidades compartidas por las etapas del pipeline."""

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml
from sklearn.metrics import confusion_matrix

RAIZ = Path(__file__).resolve().parent.parent.parent
RUTA_PARAMS = RAIZ / "params.yaml"
DIR_MODELOS = RAIZ / "modelos"
RUTA_ARTEFACTO = DIR_MODELOS / "modelo_fraude.joblib"
RUTA_REGISTRO = DIR_MODELOS / "registro_modelos.json"
DIR_REPORTES = RAIZ / "reportes"
DIR_IMAGENES = RAIZ / "imagenes"


def cargar_params(ruta=RUTA_PARAMS):
    with open(ruta, encoding="utf-8") as archivo:
        return yaml.safe_load(archivo)


def sha256_archivo(ruta):
    digest = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 16), b""):
            digest.update(bloque)
    return digest.hexdigest()


def git_sha():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "desconocido"


def ahora_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def escribir_json(ruta, contenido):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(contenido, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")


def leer_json(ruta):
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def costo_total(y_real, y_pred, costo_fn, costo_fp):
    _, fp, fn, _ = confusion_matrix(y_real, y_pred, labels=[0, 1]).ravel()
    return int(costo_fn * fn + costo_fp * fp)


def buscar_umbral_optimo(y_real, probabilidades, costo_fn, costo_fp):
    """Umbral (rejilla 0.01-0.99) que minimiza el costo total."""
    umbrales = np.linspace(0.01, 0.99, 99)
    costos = [costo_total(y_real, (probabilidades >= u).astype(int), costo_fn, costo_fp) for u in umbrales]
    indice = int(np.argmin(costos))
    return float(round(umbrales[indice], 2)), int(costos[indice])


def psi(referencia_proporciones, actual_proporciones, epsilon=1e-4):
    """Population Stability Index entre dos distribuciones por intervalos."""
    ref = np.clip(np.asarray(referencia_proporciones, dtype=float), epsilon, None)
    act = np.clip(np.asarray(actual_proporciones, dtype=float), epsilon, None)
    return float(np.sum((act - ref) * np.log(act / ref)))


def cortes_por_cuantiles(valores, intervalos):
    """Cortes internos por cuantiles; los extremos quedan abiertos (-inf, +inf)."""
    cuantiles = np.quantile(valores, np.linspace(0, 1, intervalos + 1)[1:-1])
    return np.unique(cuantiles).tolist()


def proporciones(valores, cortes):
    conteos = np.bincount(np.searchsorted(cortes, valores, side="right"), minlength=len(cortes) + 1)
    return (conteos / max(len(valores), 1)).tolist()
