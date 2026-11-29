# Pipeline de MLOps — los mismos comandos que ejecuta la CI (.github/workflows/ci.yml).
PY ?= .venv/bin/python
URL ?= http://localhost:8080
VERSION := $(shell grep -A1 '^modelo:' params.yaml | awk '/version/ {print $$2}')

.PHONY: instalar lint pruebas-datos validar entrenar evaluar registrar pruebas pipeline experimentos \
        docker levantar integracion simular simular-deriva deriva auditoria bajar

instalar:            ## Entorno local con Python 3.14
	python3.14 -m venv .venv && .venv/bin/pip install -q -r requirements-dev.txt -r requirements-experimentos.txt

lint:                ## Estilo y errores estáticos
	$(PY) -m ruff check . && $(PY) -m ruff format --check .

pruebas-datos:       ## Pruebas del contrato de datos
	$(PY) -m pytest -q pruebas/test_datos.py

validar:             ## Etapa 1: contrato de datos
	$(PY) -m fuentes.pipeline.validar_datos

entrenar: validar    ## Etapa 2: entrenamiento y artefacto versionado
	$(PY) -m fuentes.pipeline.entrenar

evaluar:             ## Etapa 3: quality gate contra el campeón
	$(PY) -m fuentes.pipeline.evaluar

registrar:           ## Etapa 4: registro de modelos y ficha del modelo
	$(PY) -m fuentes.pipeline.registrar registrar

pruebas:             ## Pruebas de pipeline, modelo y API
	$(PY) -m pytest -q
	cd fuentes/backend && ../../$(PY) -m pytest -q -p no:cacheprovider

pipeline: lint pruebas-datos entrenar evaluar pruebas   ## Pipeline completo de CI en local

experimentos:        ## Búsqueda de configuraciones registrada en MLflow
	$(PY) -m fuentes.pipeline.experimentos

docker:              ## Construye las imágenes (requiere el artefacto entrenado)
	MODELO_VERSION=$(VERSION) GIT_SHA=$$(git rev-parse --short HEAD) docker compose build

levantar: docker     ## Aplicación + Prometheus + Grafana
	docker compose up -d --wait

integracion:         ## Pruebas extremo a extremo contra los contenedores
	bash fuentes/prueba_integracion.sh $(URL)

simular:             ## Tráfico normal
	$(PY) -m fuentes.operacion.simulador_trafico --url $(URL) -n 600 --escenario normal

simular-deriva:      ## Tráfico con cambio de población
	$(PY) -m fuentes.operacion.simulador_trafico --url $(URL) -n 600 --escenario deriva

deriva:              ## Reporte de deriva por lotes desde la bitácora del contenedor
	mkdir -p bitacora && docker compose cp backend:/app/bitacora/predicciones.jsonl bitacora/predicciones.jsonl
	$(PY) -m fuentes.operacion.monitorear_deriva --bitacora bitacora/predicciones.jsonl

auditoria:           ## Verifica la integridad de la bitácora de auditoría
	mkdir -p bitacora && docker compose cp backend:/app/bitacora/predicciones.jsonl bitacora/predicciones.jsonl
	$(PY) -m fuentes.operacion.verificar_auditoria --bitacora bitacora/predicciones.jsonl

bajar:               ## Detiene los contenedores (conserva la bitácora en el volumen)
	docker compose down
