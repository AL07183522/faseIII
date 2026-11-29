"""Bitácora de auditoría de predicciones.

Una línea JSON por predicción, encadenada con SHA-256: cada registro incluye el
hash del anterior, de modo que cualquier modificación, borrado o reordenamiento
posterior es detectable. Solo usa la biblioteca estándar para poder verificarse
fuera del servicio (fuentes/operacion/verificar_auditoria.py).
"""

import hashlib
import json
import threading
from collections import deque
from pathlib import Path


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
