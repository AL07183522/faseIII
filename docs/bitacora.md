# Bitácora de trabajo — Fase III

Registro cronológico de decisiones, iteraciones y evidencias. Todas las horas son del 29 de noviembre
de 2026 (UTC−6), aproximadas a partir de los commits y de las ejecuciones de la CI. El historial completo está en `git log` y en las ejecuciones de GitHub Actions.

| Hora | Actividad | Resultado / decisión | Evidencia |
|---|---|---|---|
| 15:55 | Análisis de la instrucción, la rúbrica y los temas 23 (trabajo en equipo) y 24 (portfolio y entrevistas) | Se identifican 4 criterios de 25 % cada uno; se planea pipeline, operación, portfolio y entrevista | `fase3.txt`, rúbrica |
| 16:01 | Repositorio `faseIII` creado a partir de `faseII` conservando su historial | Base: RF v1, API, frontend, Docker | commits hasta `79c3111` |
| 16:05–16:12 | Pipeline de ML: contrato de datos, entrenamiento parametrizado, gate y registro | El pipeline reproduce exactamente las métricas de la fase II (PR-AUC 0.7686, costo $16,275) | `be9de40` |
| 16:12 | Primer quality gate | **v1 rechazado** por sobreajuste (0.073 > 0.06). Se registra como línea base con excepción auditada en vez de relajar la regla | `registro_modelos.json` |
| 16:12 | Latencia de inferencia | `n_jobs=-1` → 14.3 ms; `n_jobs=1` → 4.2 ms. Se adopta `n_jobs=1` para inferencia | `entrenar.py` |
| 16:12 | 43 experimentos en MLflow | Con brecha ≤ 0.06 solo pasaba la regresión logística (PR-AUC 0.28): umbral mal calibrado → **se fija en 0.07** | `experimentos.csv` |
| 16:13 | Retador v2.0.0 | RF prof. 10, 300 árboles, sin 2 variables. Gate aprobado: costo −23 %, FP −37 %, FN igual | `ff2749e` |
| 16:14–16:26 | API: métricas Prometheus, PSI en línea, bitácora encadenada | 27 pruebas de API, incluida la detección de manipulación | `9c2e7a7` |
| 16:20 | El frontend usaba las variables del modelo (10) para el formulario | Habría roto las peticiones (la API exige 12). Se expone `variables_entrada` | `app.js` |
| 16:21 | Integración en Docker | `/metrics` respondía 200 por nginx (fallback a `index.html`): se bloquea explícitamente | `nginx.conf` |
| 16:21 | Contenedores de la fase II ocupaban los puertos 8000/8080 | Puertos parametrizables (`PUERTO_*`); no se detuvieron servicios existentes | `docker-compose.yml` |
| 16:21–16:31 | Simulación de operación: 1,200 transacciones normales + 900 con cambio de población | Normal: estable (PSI máx. 0.018). Deriva: alerta en 3/3 variables alteradas (PSI hasta 0.675) | Grafana, Prometheus, `reportes/deriva` |
| 16:26 | CI/CD y GitOps (Actions, GHCR, Kustomize, Argo CD) y publicación del repositorio | Repositorio público `AL07183522/faseIII` | `1721d66` |
| 16:27 | Primera ejecución de CI | El push inicial no disparó la CI (solo cambiaban docs, `paths-ignore`); se ejecuta manualmente y se habilita el despliegue en ejecuciones manuales | `16186af` |
| 16:31 | **CI falla en la etapa 3** | El verificador de auditoría importaba `prometheus_client`. Se separa `app/auditoria.py` sin dependencias | `c5364b5` |
| 16:36 | Auditoría | 2,062 registros íntegros; alteración y borrado detectados | `prueba_manipulacion.txt` |
| 16:37 | Latencia en servicio (p95 100–225 ms) vs. inferencia (9 ms) | Curva de capacidad: saturación ≈ 60 req/s. **Hipótesis async descartada** (p95 134 vs 92 ms). Decisión: escalar con réplicas/HPA | `capacidad_sync.jsonl` |
| 16:42 | **CI/CD #3 completo en verde** | 5/5 etapas; Argo CD sincroniza `0c2cf6c` (Synced/Healthy), 15 pruebas de humo en el clúster y self-heal | run 46318706691 |
| 16:42 | Reproducibilidad entre plataformas | Linux: PR-AUC 0.8081 / $12,475 vs. macOS 0.8075 / $12,500; Δ 0.0006 ≤ 0.01 → aceptado por el gate | log del job 2 |
| 16:45–17:04 | Evidencias, documentos PDF, portfolio y guion de entrevista | Entregables en `docs/entregables` | `docs/` |
| 17:31 | Workflow **Promover a producción** | Commit `gitops(produccion)`, v2.0.0 campeón y v1.0.0 retirado en el registro, Release `modelo-v2.0.0` | run 46323685116 |
| 17:38 | Verificación de producción falla | 1.ª: el repo-server de Argo CD agotó el tiempo al generar manifiestos; se agrega espera de todos los componentes y *hard refresh*. 2.ª: *Degraded* porque el HPA no tenía métricas (kind sin metrics-server) | runs 46323685116, 46324446803 |
| 17:51 | Se instala metrics-server en el clúster de verificación | Producción **Synced + Healthy** con 2 réplicas, 15 pruebas de humo y self-heal | run 46325343313 |

## Lecciones

1. **Un gate mal calibrado es peor que no tener gate**: hay que validarlo contra el espacio de modelos.
2. **Medir antes de optimizar**: la optimización `async` parecía obvia y empeoró la latencia.
3. **La CI encontró un defecto real** (dependencia oculta) antes de publicar ninguna imagen.
4. **El entorno de verificación debe parecerse a producción**: sin metrics-server, el HPA se veía «roto» aunque los manifiestos eran correctos.
5. **No reescribir la historia**: el modelo heredado se documentó con una excepción en lugar de cambiar las reglas.
