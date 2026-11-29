# faseIII — Detección de fraude con MLOps y GitOps

| | |
|---|---|
| **Actividad** | FASE III. Resultados |
| **Alumno** | Manuel de Jesus Ramiro Velázquez Tapia |
| **Matrícula** | AL07183522 |
| **Docente** | Luis Ariel Vazquez Piña |
| **Base** | [faseII](https://github.com/AL07183522/faseII) (el historial de Git de la fase II se conserva en este repositorio) |

[![CI/CD](https://github.com/AL07183522/faseIII/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/AL07183522/faseIII/actions/workflows/ci-cd.yml)

Solución de IA lista para operar: un modelo que clasifica transacciones de banca digital como legítimas o
fraude, con un **pipeline automatizado** (CI, pruebas de código/datos/modelo, quality gate, versionado de
modelos e imágenes), **despliegue continuo GitOps** con Argo CD sobre Kubernetes, **monitoreo** con
Prometheus/Grafana y detección de deriva, y **auditoría** de cada decisión con una bitácora encadenada por hash.

## Resultados clave

| | v1.0.0 (fase II) | **v2.0.0 (fase III)** | Cambio |
|---|---|---|---|
| Costo de errores en prueba (750 tx) | $16,275 | **$12,500** | **−23 %** |
| Falsas alarmas | 411 | **260** | **−37 %** |
| Fraudes no detectados | 4 | 4 | = |
| PR-AUC | 0.769 | **0.808** | +0.039 |
| Brecha de sobreajuste (ROC-AUC) | 0.073 ❌ | **0.064** ✅ | dentro del gate |
| Latencia de inferencia p95 (en proceso) | 14.7 ms (`n_jobs=-1`) | **≈5–9 ms** (`n_jobs=1`) | −50 % a −70 % |

## Entregables

| Entregable | Archivo |
|---|---|
| Pipeline automatizado (repositorio) | este repositorio · [workflows](.github/workflows) |
| Documento explicativo del pipeline (PDF) | [docs/entregables/1_Pipeline_MLOps_GitOps.pdf](docs/entregables/1_Pipeline_MLOps_GitOps.pdf) |
| Documento técnico de operación (PDF) | [docs/entregables/2_Documento_Tecnico_Operacion.pdf](docs/entregables/2_Documento_Tecnico_Operacion.pdf) |
| Portfolio técnico-estratégico (PowerPoint) | [docs/entregables/3_Portfolio_Tecnico_Estrategico.pptx](docs/entregables/3_Portfolio_Tecnico_Estrategico.pptx) |
| Guion de la simulación de entrevista (base del video MP4) | [docs/entregables/4_Guion_Entrevista.pdf](docs/entregables/4_Guion_Entrevista.pdf) |
| Bitácora de trabajo y evidencias | [docs/bitacora.md](docs/bitacora.md) · [docs/evidencias](docs/evidencias) |
| Registro de cambios | [CHANGELOG.md](CHANGELOG.md) |

## Estado actual

- **Producción:** modelo **v2.0.0** (imagen `2.0.0-5fcdadb`) promovido con el workflow
  [Promover a producción](https://github.com/AL07183522/faseIII/actions/runs/46323685116) y verificado con Argo CD
  ([Synced + Healthy, 2 réplicas, pruebas de humo y self-heal](https://github.com/AL07183522/faseIII/actions/runs/46325343313)).
  Release con el artefacto: [modelo-v2.0.0](https://github.com/AL07183522/faseIII/releases/tag/modelo-v2.0.0).
  En el registro de modelos v2.0.0 es el campeón y v1.0.0 quedó «retirado».
- **Staging:** actualizado automáticamente por la CI en cada cambio aprobado de `main` (commits `gitops(staging)`).

## Arquitectura

```
 Desarrollador ──PR──▶ GitHub ──▶ GitHub Actions (CI/CD)
                          │        1 calidad: ruff · contrato de datos · pruebas de datos/pipeline
                          │        2 entrenamiento · quality gate (campeón vs. retador) · pruebas de modelo/API
                          │        3 imágenes Docker · integración · monitoreo/auditoría (smoke)
                          │        4 push a GHCR (etiqueta <versión>-<sha>) ─▶ commit GitOps al overlay staging
                          │        5 kind + Argo CD sincroniza desde Git ─▶ pruebas de humo · self-heal
                          ▼
             despliegue/k8s/overlays/{staging,produccion}  ◀── Argo CD (pull, prune, selfHeal)
                          │
                ┌─────────┴──────────┐
                ▼                    ▼
        frontend (nginx) ──/api──▶ backend (FastAPI + modelo v2.0.0)
                                     │ /metrics ─▶ Prometheus ─▶ Grafana + reglas de alerta
                                     │ /api/monitoreo (PSI en ventana deslizante)
                                     └ bitácora JSONL encadenada (SHA-256) ─▶ reporte de deriva · verificación
```

## Estructura

```
├── params.yaml                  # Única fuente de verdad: datos, costos, hiperparámetros, gates, monitoreo
├── Makefile                     # Mismos comandos que la CI
├── datos/                       # Dataset + contrato de datos
├── fuentes/
│   ├── pipeline/                # validar_datos → entrenar → evaluar (gate) → registrar; experimentos (MLflow)
│   ├── operacion/               # simulador de tráfico, reporte de deriva, verificación de auditoría
│   ├── backend/                 # API FastAPI: predicción, métricas Prometheus, PSI en línea, bitácora
│   └── frontend/                # nginx + HTML/JS
├── pruebas/                     # Pruebas de datos, pipeline y comportamiento del modelo
├── modelos/registro_modelos.json  # Registro de modelos versionado en Git (linaje, métricas, estado)
├── reportes/                    # Métricas, gate, ficha del modelo, experimentos, deriva, auditoría
├── monitoreo/                   # Prometheus (alertas) y Grafana (dashboard provisionado)
├── despliegue/                  # Kustomize (base + staging/produccion) y aplicaciones de Argo CD
├── .github/workflows/           # ci-cd · despliegue-gitops · promover-produccion · monitoreo-deriva
└── docs/                        # Entregables, bitácora, evidencias y documentación de la fase II
```

## Uso rápido

```bash
make instalar          # entorno con Python 3.14
make pipeline          # lint + pruebas de datos + entrenamiento + quality gate + pruebas
make levantar          # app + Prometheus + Grafana con Docker Compose
make integracion       # pruebas extremo a extremo
make simular && make simular-deriva   # tráfico normal y con deriva
make deriva auditoria  # reporte de deriva por lotes y verificación de la bitácora
```

- Aplicación http://localhost:8080 · API http://localhost:8000/docs · Grafana http://localhost:3000 ·
  Prometheus http://localhost:9090 (puertos configurables con `PUERTO_*`).
- Experimentos: `make experimentos` y `mlflow ui --backend-store-uri sqlite:///mlflow.db`.
- Promoción a producción: workflow **Promover a producción** (manual) en GitHub Actions.
