# Registro de cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Las versiones de la
aplicación siguen a la versión del modelo que sirven.

## [2.0.0] — Fase III

### Añadido
- **Pipeline de MLOps** en `fuentes/pipeline`: contrato de datos, entrenamiento parametrizado por
  `params.yaml`, quality gate campeón vs. retador con verificación de reproducibilidad, registro de modelos
  versionado en Git y ficha del modelo.
- **Optimización** registrada en MLflow: 43 configuraciones (Random Forest, Gradient Boosting y regresión
  logística) evaluadas solo con validación cruzada del entrenamiento.
- **CI/CD** en GitHub Actions: lint, pruebas de datos/pipeline/modelo/API, construcción de imágenes,
  integración extremo a extremo, publicación en GHCR con etiquetas inmutables `<versión>-<sha>`.
- **GitOps** con Kustomize (staging y producción) y Argo CD (sync automático, prune y self-heal),
  verificado en un clúster kind efímero en cada despliegue.
- **Monitoreo**: métricas Prometheus, PSI por variable en ventana deslizante, reglas de alerta y dashboard
  de Grafana provisionado; reporte de deriva por lotes y workflow programado que abre una incidencia de
  reentrenamiento cuando hay alerta.
- **Auditoría**: bitácora JSONL de cada predicción encadenada con SHA-256, id de petición, versión y hash
  del artefacto en cada respuesta; verificador de integridad.
- Workflow **Promover a producción** con Release del artefacto exacto contenido en la imagen.

### Cambiado
- Modelo v2.0.0: Random Forest `max_depth=10`, 300 árboles, sin `uso_vpn_proxy` ni
  `transaccion_internacional`. Costo en prueba −23 %, falsas alarmas −37 %, mismos fraudes no detectados.
- La imagen del backend ya no entrena: empaqueta el artefacto aprobado por el gate.
- Inferencia con `n_jobs=1` (latencia de una transacción ≈3 veces menor).
- `/api/modelo` expone versión, linaje y `variables_entrada`; el contrato de entrada de la API se mantiene
  con 12 variables aunque el modelo use 10.
- nginx bloquea `/metrics`; puertos de Docker Compose configurables.

### Movido
- La documentación de la fase II pasa a `docs/faseII/`.

## [1.0.0] — Fase II
- Random Forest, API FastAPI, frontend nginx, Docker Compose y manual de despliegue en AWS.
  Ver [docs/faseII/DOCUMENTACION_FASE_II.md](docs/faseII/DOCUMENTACION_FASE_II.md).
