"""Actualiza la etiqueta de las imágenes en un overlay de Kustomize (commit GitOps).

Uso: python despliegue/actualizar_imagen.py staging 2.0.0-abc1234
     python despliegue/actualizar_imagen.py produccion --desde staging
"""

import re
import sys
from pathlib import Path

OVERLAYS = Path(__file__).resolve().parent / "k8s" / "overlays"


def etiqueta_actual(entorno):
    texto = (OVERLAYS / entorno / "kustomization.yaml").read_text(encoding="utf-8")
    return re.search(r"faseiii-backend\n\s+newTag:\s*(\S+)", texto).group(1)


def actualizar(entorno, etiqueta):
    ruta = OVERLAYS / entorno / "kustomization.yaml"
    texto = ruta.read_text(encoding="utf-8")
    nuevo = re.sub(
        r"(name: ghcr\.io/al07183522/faseiii-(?:backend|frontend)\n\s+newTag:\s*)\S+", rf"\g<1>{etiqueta}", texto
    )
    ruta.write_text(nuevo, encoding="utf-8")
    return texto != nuevo


if __name__ == "__main__":
    entorno, argumento = sys.argv[1], sys.argv[2]
    etiqueta = etiqueta_actual(sys.argv[3]) if argumento == "--desde" else argumento
    cambio = actualizar(entorno, etiqueta)
    print(f"{entorno}: {etiqueta} ({'actualizado' if cambio else 'sin cambios'})")
