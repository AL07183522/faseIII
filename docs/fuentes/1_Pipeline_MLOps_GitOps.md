<div class="portada" markdown="1">
<div class="curso">Gestión de proyectos de inteligencia artificial · Fase III</div>
<h1>Pipeline automatizado de IA con MLOps y GitOps</h1>
<div class="sub">Documento explicativo — detección de fraude transaccional</div>

| | |
|---|---|
| Alumno | Manuel de Jesus Ramiro Velázquez Tapia |
| Matrícula | AL07183522 |
| Docente | Luis Ariel Vazquez Piña |
| Repositorio | <https://github.com/AL07183522/faseIII> |
| Fecha | 29 de noviembre de 2026 |
</div>

# Resumen ejecutivo

La fase II entregó un modelo Random Forest servido por una API en Docker. Funcionaba, pero su ciclo de
vida era manual: el modelo se reentrenaba dentro de la construcción de la imagen, no había criterio
automático para decidir si una versión nueva era mejor, los modelos no tenían versión ni linaje, y el
despliegue dependía de comandos ejecutados a mano.

En la fase III se construyó un **pipeline automatizado de extremo a extremo** sobre GitHub Actions que,
ante cada cambio, valida los datos contra un contrato, entrena, compara al modelo nuevo contra el que está
en producción (*quality gate*), prueba código, datos, modelo y API, construye y publica imágenes inmutables,
y **despliega mediante GitOps**: la CI solo escribe en Git el estado deseado y **Argo CD** lo aplica en
Kubernetes. El mismo pipeline sirvió para optimizar el modelo con evidencia.

<div class="kpis">
<div class="kpi"><b>−23 %</b><span>costo de errores en prueba ($16,275 → $12,500)</span></div>
<div class="kpi"><b>−37 %</b><span>falsas alarmas (411 → 260), mismos 4 fraudes no detectados</span></div>
<div class="kpi"><b>5 etapas</b><span>calidad · entrenamiento + gate · contenedores · publicación · despliegue</span></div>
<div class="kpi"><b>70 pruebas</b><span>28 de datos/pipeline/modelo, 27 de API y 15 de integración</span></div>
</div>

| Requisito de la actividad | Cómo se cumple | Dónde |
|---|---|---|
| Integración continua | Workflow `ci-cd.yml` en cada PR, push a `main` o ejecución manual | `.github/workflows/ci-cd.yml` |
| Pruebas automatizadas de código | ruff, pytest de pipeline (13), API (27) e integración (15) | `pruebas/`, `fuentes/backend/tests`, `fuentes/prueba_integracion.sh` |
| Pruebas automatizadas de datos | Contrato de datos (30 comprobaciones) + 10 pruebas que demuestran que detecta violaciones | `datos/contrato_datos.json`, `pruebas/test_datos.py` |
| Pruebas del modelo | Quality gate (6 reglas + reproducibilidad) y 5 pruebas de comportamiento | `fuentes/pipeline/evaluar.py`, `pruebas/test_modelo.py` |
| Versionado de modelos y artefactos | `params.yaml`, registro de modelos en Git, linaje con hashes, artefactos de CI, imágenes GHCR `<versión>-<sha>`, Releases, MLflow | `modelos/registro_modelos.json` |
| Despliegue continuo | Commit GitOps al overlay de staging → Argo CD sincroniza en Kubernetes (kind) → pruebas de humo y *self-heal* | `despliegue/`, `despliegue-gitops.yml` |
| Evidencias | Ejecuciones de GitHub Actions, capturas, reportes JSON, bitácora | sección 8, `docs/evidencias`, `docs/bitacora.md` |

# 1. Punto de partida y objetivos

| Limitación en la fase II | Riesgo en producción | Respuesta en la fase III |
|---|---|---|
| El modelo se entrenaba dentro de `docker build` | Cada imagen podía contener un modelo distinto; no se sabía cuál estaba desplegado | La imagen empaqueta el artefacto **ya aprobado**; el hash del artefacto viaja en cada respuesta |
| Hiperparámetros en el código | Cambios sin revisión ni trazabilidad | `params.yaml` como única fuente de verdad, revisado por PR |
| Sin criterio de aceptación | Un modelo peor podía llegar a producción | *Quality gate* campeón vs. retador |
| Sin versión de modelo | Imposible auditar qué modelo tomó una decisión | Registro de modelos con estados y linaje |
| Despliegue manual (`docker compose up`, manual de AWS) | Errores humanos, sin historial ni rollback rápido | GitOps con Argo CD: el historial de Git es el historial de despliegues |
| Sin monitoreo del modelo | Deriva silenciosa | Métricas, PSI en línea, alertas y reporte por lotes (ver documento técnico de operación) |

**Objetivo:** que ningún modelo llegue a un usuario sin haber pasado automáticamente por validación de
datos, entrenamiento reproducible, comparación contra producción, pruebas y un despliegue declarativo y
reversible.

# 2. Arquitectura del pipeline

<figure><img src="../diagramas/pipeline.svg"><figcaption>Figura 1. Etapas del workflow de CI/CD y artefactos versionados.</figcaption></figure>

| Etapa (job) | Qué hace | Herramientas | Falla si… | Tiempo típico |
|---|---|---|---|---|
| 1 · Calidad | Lint y formato; contrato de datos; pruebas de datos y del pipeline | ruff 0.17, pytest 9, pandas | Hay errores de estilo, el dataset viola el contrato o una prueba falla | ≈ 45 s |
| 2 · Entrenamiento y quality gate | Entrena con `params.yaml`, mide en prueba, compara con el campeón y con las métricas declaradas; pruebas de modelo y API; ficha del modelo | scikit-learn 1.9, joblib | Alguna regla del gate no se cumple | ≈ 70 s |
| 3 · Contenedores | Construye imágenes (las pruebas de la API corren *dentro* del build), levanta app + Prometheus + Grafana, integración, humo de monitoreo y auditoría | Docker, Compose | Falla el build, la integración, el monitoreo o la cadena de auditoría | ≈ 2–3 min |
| 4 · Publicar (solo `main`) | Publica las imágenes en GHCR y hace el commit GitOps al overlay de staging | GHCR, `despliegue/actualizar_imagen.py` | No hay permisos o Git rechaza el push | ≈ 20 s |
| 5 · Desplegar | Crea un clúster kind, instala Argo CD, registra la aplicación, espera *Synced + Healthy*, pruebas de humo y prueba de *self-heal* | kind, Argo CD v3.6.3, kubectl | Argo CD no sincroniza, los pods no están sanos o las pruebas fallan | ≈ 3–4 min |

Además hay tres workflows complementarios:

- **`despliegue-gitops.yml`** — reutilizable: verifica cualquier entorno (`staging` o `produccion`).
- **`promover-produccion.yml`** — manual, ligado al *environment* `produccion` (permite exigir aprobación):
  copia la etiqueta validada en staging al overlay de producción, marca la versión como campeona en el
  registro, publica un *Release* con el artefacto **extraído de la propia imagen** y verifica con Argo CD.
- **`monitoreo-deriva.yml`** — programado (lunes 07:00) y manual: reproduce tráfico contra la versión de
  staging, genera el reporte de deriva y, si hay alerta, **abre una incidencia de reentrenamiento**.

### Etapas internas del pipeline de ML

El pipeline de ML está en `fuentes/pipeline` y se ejecuta igual en local (`make pipeline`) que en la CI:

```
validar_datos.py  →  entrenar.py  →  evaluar.py (quality gate)  →  registrar.py (registro + ficha)
     contrato          artefacto         gate.json / gate.md          registro_modelos.json
                       metricas.json                                   ficha_modelo.md
```

# 3. Integración continua

- **Disparadores:** `pull_request` (todas las ramas), `push` a `main` y `workflow_dispatch`. Los cambios
  que solo tocan documentación o los overlays de despliegue no reentrenan (`paths-ignore`), para que los
  commits GitOps no generen un ciclo.
- **Concurrencia:** un PR que recibe un commit nuevo cancela su ejecución anterior; los commits GitOps se
  serializan con el grupo `gitops-main` para que dos ejecuciones no compitan por el mismo overlay.
- **Reproducibilidad del entorno:** Python 3.14 y todas las dependencias con versión fija
  (`requirements*.txt`), caché de pip, semillas fijas (`semilla: 42`).
- **Resultados visibles:** el gate y la ficha del modelo se publican en el resumen de la ejecución
  (`$GITHUB_STEP_SUMMARY`); el artefacto `modelo-v<versión>` (modelo, reportes y gráficas) se conserva 90 días.
- **Mismos comandos en local:** `Makefile` replica cada etapa (`make lint`, `make entrenar`,
  `make evaluar`, `make pruebas`, `make integracion`).

# 4. Pruebas automatizadas

### 4.1 Pruebas de datos — contrato de datos

`datos/contrato_datos.json` define lo que el modelo espera de los datos; `validar_datos.py` lo verifica
antes de entrenar y escribe `reportes/validacion_datos.json`.

| Comprobación | Regla | Resultado actual |
|---|---|---|
| Esquema | 12 variables + objetivo, sin columnas extra | ✅ |
| Volumen | ≥ 2,000 filas | ✅ 2,500 |
| Nulos / duplicados | 0 nulos; ≤ 1 % duplicados | ✅ 0 / 0 % |
| Tipos y rangos | Numéricas, dentro de [−15, 15] (máximo observado 10.06) | ✅ 24 comprobaciones |
| Objetivo | Solo 0 y 1 | ✅ |
| Tasa de fraude | Entre 5 % y 25 % | ✅ 12.4 % |

`pruebas/test_datos.py` (10 pruebas) **demuestra que el validador detecta** columnas faltantes o
inesperadas, nulos, valores fuera de rango, tipos no numéricos, objetivo inválido, tasa de fraude anómala,
duplicados y volumen insuficiente.

### 4.2 Pruebas del pipeline (13)

Costo de negocio, umbral óptimo con costos asimétricos, PSI (0 sin cambio, > 0.25 con deriva), reglas del
gate (aprueba un buen modelo; rechaza por PR-AUC, recall, sobreajuste, latencia, costo o falta de
reproducibilidad) y ciclo del registro (registrar → promover → retirar; un modelo rechazado no se puede
promover sin una excepción que queda auditada).

### 4.3 Pruebas del modelo

**Quality gate** (`evaluar.py`): un modelo solo continúa si cumple todas las reglas.

| Regla | Límite | v2.0.0 |
|---|---|---|
| PR-AUC mínimo | ≥ 0.70 | 0.8075 ✅ |
| Recall con el umbral de mínimo costo | ≥ 0.90 | 0.957 ✅ |
| Brecha de sobreajuste (ROC-AUC entrenamiento − validación cruzada) | ≤ 0.07 | 0.0642 ✅ |
| Latencia p95 de inferencia de una transacción | ≤ 50 ms | 8.68 ms ✅ |
| Costo vs. campeón v1.0.0 | ≤ campeón + 5 % ($17,089) | $12,500 ✅ |
| PR-AUC vs. campeón | ≥ campeón − 0.02 (0.7486) | 0.8075 ✅ |
| Reproducibilidad (cuando la versión ya está registrada) | \|Δ\| ≤ 0.01 en ROC-AUC, PR-AUC y recall | se verifica en cada CI |

**Pruebas de comportamiento** (`pruebas/test_modelo.py`): artefacto completo y coherente con
`params.yaml`; probabilidades válidas y deterministas; los fraudes reciben en promedio más del doble de
probabilidad; **prueba direccional** (alejar el monto del hábito del cliente no reduce el riesgo) y
**prueba de invariancia** (ruido de 0.001 cambia menos del 2 % de las decisiones).

### 4.4 Pruebas de la API (27) y de integración (15)

- **API** (pytest, también dentro del `docker build`): salud, ficha y linaje del modelo, ejemplos,
  estructura de la predicción, validaciones 422 (NaN, ±Infinity, 1e308, campos faltantes/extra), métricas
  Prometheus, contador de errores, `X-Request-ID`, endpoint de monitoreo, monitor estable vs. con deriva,
  bitácora encadenada y **detección de manipulación**.
- **Integración extremo a extremo** (`prueba_integracion.sh`, por nginx como el navegador): estáticos,
  proxy, versión y linaje del modelo, ejemplos y predicciones, 422, 404, id de auditoría, monitoreo y que
  `/metrics` **no** se exponga públicamente. Se ejecuta en Docker Compose (etapa 3) y contra Kubernetes
  después de que Argo CD sincroniza (etapa 5).

# 5. Versionado de modelos y artefactos

| Qué se versiona | Dónde | Identificador |
|---|---|---|
| Código, parámetros y contrato de datos | Git | commit; `params.yaml` define `modelo.version` (SemVer) |
| Experimentos de optimización | MLflow (`mlflow.db`, local) + `reportes/experimentos.csv` | run de MLflow |
| Modelo entrenado | Artefacto de CI `modelo-v<versión>` (90 días) y Release `modelo-v<versión>` | SHA-256 del `.joblib` |
| Registro de modelos | `modelos/registro_modelos.json` (en Git) | versión + estado |
| Imágenes | GHCR `ghcr.io/al07183522/faseiii-{backend,frontend}` | `<versión>-<sha7>` (inmutable) |
| Estado desplegado por entorno | `despliegue/k8s/overlays/{staging,produccion}` | `newTag` + commit GitOps |

**Linaje.** Cada versión registra `git_sha`, `datos_sha256`, `params_sha256` y `artefacto_sha256`. La API
calcula al arrancar el hash del archivo que realmente cargó, lo expone en `/api/modelo`, en la métrica
`fraude_modelo_info` y en **cada registro de la bitácora**, de modo que cualquier decisión se puede rastrear
hasta el commit, los datos y los parámetros que la produjeron.

**Estados del registro:** `aprobado → produccion → retirado`, o `rechazado`. La versión 1.0.0 (fase II) no
cumple la brecha de sobreajuste del nuevo gate; se registró como línea base en producción con una
**excepción auditada** (`excepcion_gate` con motivo y fecha) en lugar de modificar las reglas.

| Versión | Estado | Algoritmo | Variables | PR-AUC | Recall | FP | FN | Costo | Brecha | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.0.0 | producción → retirado al promover v2 | RF 150 árboles, prof. 7 | 12 | 0.7686 | 0.957 | 411 | 4 | $16,275 | 0.0734 | ❌ excepción |
| 2.0.0 | aprobado → producción | RF 300 árboles, prof. 10 | 10 | 0.8075 | 0.957 | 260 | 4 | $12,500 | 0.0642 | ✅ |

> **Decisión: Git + GHCR + Releases en lugar de DVC o un servidor de MLflow.** El dataset pesa 0.6 MB y el
> modelo 4 MB: versionar el JSON del registro en Git da trazabilidad por PR sin infraestructura adicional,
> y los binarios viven en almacenamiento inmutable (imagen, Release). Si el volumen de datos creciera, el
> siguiente paso sería DVC con almacenamiento remoto (S3) y el Model Registry de MLflow.

# 6. Despliegue continuo con GitOps

<figure><img src="../diagramas/gitops.svg"><figcaption>Figura 2. Flujo GitOps: la CI escribe el estado deseado en Git; Argo CD lo aplica.</figcaption></figure>

- **Kustomize** (`despliegue/k8s`): una base (Deployments y Services con *probes*, límites de recursos,
  usuario no root y `RollingUpdate` con `maxUnavailable: 0`) y dos overlays. **Staging:** 1 réplica del
  backend. **Producción:** HPA de 2 a 6 réplicas por CPU y `PodDisruptionBudget`.
- **Argo CD** (`despliegue/argocd`): una `Application` por entorno con sincronización automática,
  `prune` (lo que se borra de Git se borra del clúster) y `selfHeal` (un cambio manual en el clúster se revierte).
- **Flujo de staging (automático):** al aprobar el gate en `main`, la CI publica las imágenes con etiqueta
  `<versión>-<sha>` y hace un commit `gitops(staging)` que cambia `newTag`. Argo CD detecta el commit y despliega.
- **Flujo de producción (con aprobación):** el workflow *Promover a producción* copia la etiqueta de
  staging (nunca reconstruye), actualiza el registro de modelos y crea el Release.
- **Rollback:** `git revert` del commit GitOps; Argo CD vuelve a la etiqueta anterior. Al ser imágenes
  inmutables, la versión anterior sigue disponible en GHCR.
- **Verificación en un entorno simulado real:** como no se cuenta con un clúster administrado, cada
  despliegue se valida en un clúster **kind** efímero dentro de GitHub Actions: se instala Argo CD, se
  registra la `Application` apuntando a este repositorio, se espera *Synced + Healthy*, se ejecutan las
  pruebas de integración contra el clúster y se comprueba el *self-heal* escalando el frontend a 0 réplicas.

# 7. Decisiones técnicas y justificación

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| GitHub Actions como orquestador de CI/CD | Jenkins, GitLab CI | El código ya vive en GitHub; sin servidores que mantener; integración nativa con GHCR, Releases e incidencias |
| La imagen empaqueta un artefacto aprobado (no entrena) | Entrenar en el `docker build` (fase II) | Lo que se prueba es exactamente lo que se despliega; builds más rápidos; promoción sin reconstruir |
| Quality gate campeón vs. retador con costo de negocio | Solo métricas técnicas | El objetivo es reducir pérdidas: un FN cuesta 60 veces más que un FP |
| Brecha de sobreajuste ≤ 0.07 (no 0.06) | 0.06 | Con 0.06 solo pasaba la regresión logística, subajustada (PR-AUC 0.28, el mayor costo). El límite se fijó con la evidencia de 43 experimentos |
| Selección con validación cruzada del entrenamiento | Elegir con el conjunto de prueba | Evita sobreajustar la selección al conjunto que mide el gate |
| GitOps con Argo CD (pull) | `kubectl apply` desde la CI (push) | La CI no necesita credenciales del clúster; el clúster converge a Git; rollback con `git revert`; *drift* de configuración corregido por `selfHeal` |
| Kustomize | Helm | Dos entornos con diferencias pequeñas; sin plantillas que mantener |
| Etiquetas `<versión>-<sha>` | `latest` | Inmutables y trazables al commit y a la versión del modelo |
| Verificación en kind | Solo validar manifiestos | Demuestra que Argo CD realmente sincroniza y que la aplicación funciona en Kubernetes |
| Contrato de la API con 12 variables aunque el modelo use 10 | Cambiar el contrato | Un cambio de modelo no rompe a los clientes |

# 8. Evidencias del funcionamiento

### 8.1 Ejecución del pipeline en GitHub Actions

<figure><img src="../evidencias/actions_ci_cd.png"><figcaption>Figura 3. Ejecución completa del workflow CI/CD sobre <code>main</code> (5 etapas en verde).</figcaption></figure>

<figure><img src="../evidencias/actions_resumen_gate.png"><figcaption>Figura 4. Log del job de entrenamiento: métricas, quality gate con las 9 reglas aprobadas y pruebas del modelo y la API.</figcaption></figure>

> **La verificación de reproducibilidad funcionando.** En el runner de la CI (Linux x86-64) el modelo
> obtuvo PR-AUC 0.8081 y costo $12,475 (259 FP), contra 0.8075 y $12,500 (260 FP) registrados al entrenar
> en macOS ARM. La diferencia (0.0006) se debe a la plataforma de punto flotante y queda dentro de la
> tolerancia de 0.01: el gate la midió y la aceptó. Una diferencia mayor habría detenido el pipeline.

<figure><img src="../evidencias/actions_argocd.png"><figcaption>Figura 5. Log del job de despliegue: Argo CD sincroniza el commit GitOps <code>0c2cf6c</code> (Synced/Healthy) con la imagen <code>2.0.0-c5364b5</code>, 15 pruebas de humo contra el clúster y self-heal (réplicas 0 → 1 en 4 s).</figcaption></figure>

### 8.2 Promoción a producción

<figure><img src="../evidencias/actions_produccion.png"><figcaption>Figura 6. Workflow «Promover a producción»: commit GitOps al overlay de producción, registro de v2.0.0 como campeón y Release con el artefacto extraído de la imagen; Argo CD sincroniza producción (2 réplicas), pruebas de humo y self-heal.</figcaption></figure>

La primera verificación de producción **falló**, y fue útil: Argo CD reportaba la aplicación como
*Degraded* porque el HPA no podía leer métricas de CPU (el clúster kind no trae *metrics-server*, que sí
existe en un clúster gestionado). Se corrigió el entorno de verificación instalando metrics-server, de modo
que ahora también se prueba que el autoescalado funciona; en la nueva ejecución el estado pasó a
*Healthy* a los ≈ 50 s, cuando el HPA recibió las primeras métricas. La promoción en sí (commit GitOps,
registro y Release `modelo-v2.0.0`) no requirió repetirse.

### 8.3 Historial de versiones (Git)

```
{{GIT_LOG}}
```

Los commits `gitops(staging)` los genera la CI (usuario `github-actions[bot]`): son el registro de cada
despliegue. La primera ejecución completa del pipeline falló en la etapa 3 porque el verificador de
auditoría dependía de `prometheus_client`; el error se corrigió separando `app/auditoria.py` (commit
«Auditoría sin dependencias externas»). Este ciclo —fallo detectado por la CI antes de publicar nada,
corrección y nueva ejecución en verde— es justamente el comportamiento esperado del pipeline.

### 8.4 Optimización registrada en MLflow

<figure><img src="../evidencias/mlflow_experimentos.png"><figcaption>Figura 7. 43 ejecuciones registradas en MLflow (experimento <code>deteccion-fraude-optimizacion</code>).</figcaption></figure>

<figure><img src="../../imagenes/experimentos_costo_vs_sobreajuste.png" style="max-width:80%"><figcaption>Figura 8. Costo fuera de pliegue vs. brecha de sobreajuste de las 43 configuraciones.</figcaption></figure>

# 9. Cómo reproducirlo

```bash
git clone https://github.com/AL07183522/faseIII && cd faseIII
make instalar                     # Python 3.14 + dependencias fijadas
make pipeline                     # lint, contrato de datos, entrenamiento, quality gate y pruebas
make levantar && make integracion # entorno simulado: app + Prometheus + Grafana
make experimentos                 # optimización registrada en MLflow
```

En GitHub: *Actions → CI/CD → Run workflow* ejecuta el pipeline completo y despliega en staging;
*Promover a producción* promueve la versión validada.
