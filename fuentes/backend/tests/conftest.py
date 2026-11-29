"""La bitácora de auditoría de las pruebas va a un directorio temporal."""

import os
import tempfile

os.environ.setdefault("RUTA_BITACORA", os.path.join(tempfile.mkdtemp(prefix="bitacora_pruebas_"), "predicciones.jsonl"))
