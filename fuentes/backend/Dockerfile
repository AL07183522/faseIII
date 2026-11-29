# Imagen del backend (fase III).
# A diferencia de la fase II, la imagen YA NO entrena: empaqueta el artefacto que
# produjo y aprobó el pipeline (quality gate), de modo que lo que se despliega es
# exactamente el binario versionado y auditado. Contexto: raíz del repositorio.
#   make entrenar && docker compose build

ARG PYTHON_IMAGE=python:3.14-slim

# ---- Etapa 1: pruebas de la API contra el artefacto que se va a publicar ----
FROM ${PYTHON_IMAGE} AS pruebas
WORKDIR /proyecto
COPY fuentes/backend/requirements.txt fuentes/backend/requirements-dev.txt fuentes/backend/
RUN pip install --no-cache-dir -r fuentes/backend/requirements-dev.txt
COPY datos/datos_fraude.csv datos/
COPY modelos/modelo_fraude.joblib modelos/
COPY fuentes/backend fuentes/backend
RUN cd fuentes/backend && pytest -q -p no:cacheprovider && touch /proyecto/pruebas_ok

# ---- Etapa 2: ejecución ----
FROM ${PYTHON_IMAGE}
ARG MODELO_VERSION=desconocida
ARG GIT_SHA=desconocido
LABEL org.opencontainers.image.title="faseiii-backend" \
      org.opencontainers.image.description="API de detección de fraude con monitoreo y auditoría" \
      org.opencontainers.image.source="https://github.com/AL07183522/faseIII" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      mx.tecmilenio.modelo.version="${MODELO_VERSION}"
WORKDIR /app
RUN useradd --create-home --uid 1000 api && mkdir -p /app/bitacora && chown api /app/bitacora
COPY fuentes/backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Solo se llega aquí si las pruebas de la etapa 1 pasaron.
COPY --from=pruebas /proyecto/pruebas_ok /tmp/pruebas_ok
COPY modelos/modelo_fraude.joblib modelos/
COPY datos/datos_fraude.csv datos/
COPY fuentes/backend/app app
ENV RUTA_MODELO=/app/modelos/modelo_fraude.joblib \
    RUTA_DATOS=/app/datos/datos_fraude.csv \
    RUTA_BITACORA=/app/bitacora/predicciones.jsonl \
    MODELO_VERSION=${MODELO_VERSION} \
    PYTHONUNBUFFERED=1
USER api
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/salud')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
