<div class="portada" markdown="1">
<div class="curso">Gestión de proyectos de inteligencia artificial · Fase III</div>
<h1>Documento técnico de operación</h1>
<div class="sub">Arquitectura, monitoreo, auditoría, métricas y optimización del modelo de detección de fraude</div>

| | |
|---|---|
| Alumno | Manuel de Jesus Ramiro Velázquez Tapia |
| Matrícula | AL07183522 |
| Docente | Luis Ariel Vazquez Piña |
| Versión en operación | Modelo v2.0.0 · imagen `faseiii-backend:2.0.0-5fcdadb` (producción) |
| Repositorio | <https://github.com/AL07183522/faseIII> |
| Fecha | 29 de noviembre de 2026 |
</div>

# 1. Propósito y alcance

Este documento describe cómo opera la solución en un entorno productivo simulado: qué componentes la
forman, cómo se vigila, cómo se audita cada decisión, qué indicadores definen que funciona bien y qué
optimizaciones se hicieron **a partir de los resultados observados durante la operación**.

Entornos utilizados:

| Entorno | Tecnología | Uso |
|---|---|---|
| Local / simulación de operación | Docker Compose: backend, frontend, Prometheus, Grafana | Pruebas de carga, deriva, auditoría y capturas |
| CI | GitHub Actions + Docker Compose | Integración y prueba de humo de monitoreo en cada cambio |
| Staging | Kubernetes (kind) + Argo CD, overlay `staging` | Despliegue GitOps automático y pruebas de humo |
| Producción | Kubernetes + Argo CD, overlay `produccion` (HPA 2–6, PDB) | Promoción manual de la versión validada en staging |

# 2. Arquitectura de la solución

<figure><img src="../diagramas/arquitectura.svg"><figcaption>Figura 1. Componentes en operación y flujo de monitoreo, auditoría y mejora continua.</figcaption></figure>

### 2.1 Componentes

| Componente | Tecnología | Responsabilidad | Recursos (Kubernetes) |
|---|---|---|---|
| Frontend | nginx 1.27-alpine | Interfaz web; proxy `/api` al backend; bloquea `/metrics` | 20m–200m CPU, 32–128 Mi |
| Backend | Python 3.14, FastAPI 0.162, scikit-learn 1.9.1 | Predicción, validación de entrada, métricas, PSI en línea, bitácora | 100m–1 CPU, 256–512 Mi; *probes* en `/api/salud` |
| Modelo | Random Forest v2.0.0 (300 árboles, prof. 10, 10 variables) | Probabilidad de fraude; umbral 0.15 de mínimo costo | ≈ 4 MB, empaquetado en la imagen |
| Monitor de deriva | `app/monitoreo.py` | PSI por variable y de la probabilidad sobre las últimas 500 predicciones | en memoria |
| Bitácora de auditoría | `app/auditoria.py` | JSONL append-only encadenado con SHA-256 | volumen `bitacora` |
| Prometheus | v3.16.0 | Recolección cada 5 s y 8 reglas de alerta | — |
| Grafana | 13.3.2 | Dashboard provisionado de 13 paneles | — |
| Procesos por lotes | `fuentes/operacion/*` | Reporte de deriva, verificación de auditoría, simulador de tráfico | CI / programado |
| Despliegue | Kustomize + Argo CD v3.6.3 | Estado deseado por entorno desde Git | namespace `argocd` |

### 2.2 Interfaces

| Endpoint | Uso | Expuesto por nginx |
|---|---|---|
| `POST /api/predecir` | Clasificar una transacción; devuelve `id`, probabilidad, nivel, acción y `modelo_version` | Sí |
| `GET /api/modelo` | Versión, hiperparámetros, variables, umbral, métricas y **linaje** (hashes) | Sí |
| `GET /api/monitoreo` | Estado de deriva (`estable`, `advertencia`, `alerta`), PSI y distribución de decisiones | Sí |
| `GET /api/salud` | *Liveness/readiness* y versión | Sí |
| `GET /metrics` | Métricas Prometheus | **No** (solo red interna) |

Cada respuesta lleva las cabeceras `X-Request-ID` (el `id` de la bitácora) y `X-Modelo-Version`.

### 2.3 Reglas de decisión

| Probabilidad | Nivel | Acción |
|---|---|---|
| < 0.15 | bajo | Aprobar |
| 0.15 – 0.50 | medio | Retener y pedir autenticación reforzada |
| ≥ 0.50 | alto | Bloquear y escalar a la mesa de fraude |

# 3. Mecanismos de monitoreo

El monitoreo cubre tres capas: **servicio** (¿responde y rápido?), **modelo** (¿los datos y las
predicciones se parecen a los del entrenamiento?) y **negocio** (¿cómo cambian las decisiones?).

### 3.1 Métricas instrumentadas

| Métrica Prometheus | Tipo | Capa | Para qué |
|---|---|---|---|
| `fraude_peticiones_total{ruta,metodo,codigo}` | contador | servicio | Tráfico y tasa de errores 4xx/5xx |
| `fraude_latencia_segundos{ruta}` | histograma | servicio | p50/p95/p99 contra el SLO |
| `fraude_errores_validacion_total` | contador | servicio/datos | Clientes enviando datos inválidos |
| `fraude_modelo_info{version,algoritmo,umbral,artefacto}` | gauge | auditoría | Qué modelo y qué binario atienden |
| `fraude_predicciones_total{nivel_riesgo}` | contador | negocio | Proporción de aprobaciones, retenciones y bloqueos |
| `fraude_probabilidad` | histograma | modelo | Distribución de las probabilidades |
| `fraude_psi{variable}` | gauge | modelo | Deriva de cada variable y de la probabilidad |
| `fraude_ventana_monitoreo` | gauge | modelo | Tamaño de la ventana usada para el PSI |

### 3.2 Detección de deriva (PSI)

Durante el entrenamiento se guardan en el artefacto los cortes por cuantiles (10 intervalos) de cada
variable y de las probabilidades en prueba. En operación se calcula el **Population Stability Index**:

PSI = Σ (actual<sub>i</sub> − referencia<sub>i</sub>) · ln(actual<sub>i</sub> / referencia<sub>i</sub>)

| PSI | Interpretación | Acción |
|---|---|---|
| < 0.10 | Estable | Ninguna |
| 0.10 – 0.25 | Advertencia | Vigilar la tendencia |
| ≥ 0.25 | Alerta | Reporte por lotes, incidencia de reentrenamiento |

Se calcula en dos niveles: **en línea** (la API recalcula cada 25 predicciones sobre una ventana de las
últimas 500 y lo publica en `/api/monitoreo` y Prometheus) y **por lotes** (`monitorear_deriva.py` analiza
todo un periodo de la bitácora y emite una recomendación; el workflow `monitoreo-deriva.yml` lo ejecuta
cada lunes y abre una incidencia si hay alerta).

> Las etiquetas reales de fraude llegan con días o semanas de retraso (contracargos). Por eso el monitoreo
> no espera al recall real: vigila la **entrada** y la **salida** del modelo, que cambian antes.

### 3.3 Alertas

| Alerta | Condición | Severidad | Respuesta (runbook) |
|---|---|---|---|
| `BackendCaido` | `up == 0` por 30 s | crítica | Revisar pod/contenedor; Kubernetes reinicia por *liveness*; nginx muestra «API no disponible» |
| `TasaErroresServidorAlta` | 5xx > 1 % por 2 min | crítica | Revisar logs y la última sincronización de Argo CD; rollback con `git revert` |
| `LatenciaP95Alta` | p95 de `/api/predecir` > 100 ms por 2 min | advertencia | Revisar saturación; el HPA de producción escala por CPU (sección 6.4) |
| `TasaValidacionAlta` | 422 > 5 % por 5 min | advertencia | Posible cambio en el cliente o en el contrato de datos |
| `DerivaDeDatosCritica` | PSI de una variable > 0.25 por 30 s | crítica | Reporte de deriva por lotes → incidencia de reentrenamiento |
| `DerivaDeDatosModerada` | PSI > 0.10 por 2 min | advertencia | Vigilar |
| `DerivaDePrediccion` | PSI de la probabilidad > 0.25 | crítica | Revisar impacto en decisiones con la mesa de fraude |
| `TasaBloqueosAnomala` | bloqueos > 30 % por 2 min (línea base ≈ 16 %) | advertencia | Impacto en clientes; evaluar ajuste de umbral con negocio |

### 3.4 Resultado de la operación simulada

Se simularon **≈ 8.5 minutos de tráfico** a ≈ 4 transacciones/s a través de nginx: 1,200 transacciones
con la población del entrenamiento y después 900 con un **cambio de población** (IPs más lejanas,
dispositivos nuevos y montos fuera del hábito: +2.0, +1.5 y +1.0 desviaciones), más un 2 % de peticiones
inválidas.

<figure><img src="../evidencias/grafana_dashboard_deriva.png"><figcaption>Figura 2. Dashboard de Grafana durante la simulación: a partir de las 16:28 el PSI de tres variables y de la probabilidad cruza el umbral de alerta (franja roja).</figcaption></figure>

| Indicador | Tráfico normal | Tráfico con deriva |
|---|---|---|
| Predicciones analizadas (bitácora) | 1,181 | 881 |
| Estado del reporte por lotes | **estable** | **alerta** |
| PSI máximo de variables | 0.018 | **0.675** (`score_dispositivo_nuevo`) |
| PSI `distancia_geografica_ip` / `desvio_monto_habitual` | < 0.011 | **0.596 / 0.303** |
| PSI de la probabilidad | 0.032 | **0.520** |
| Variables sin cambio (PSI máx.) | — | 0.026: el monitor no genera falsos positivos en las 7 no alteradas |
| Probabilidad media | 0.246 | 0.304 |
| Decisiones bajo / medio / alto | 53.6 % / 30.7 % / 15.8 % | 27.2 % / **54.7 %** / 18.1 % |
| Peticiones inválidas (422) | 23 | 19 |
| Errores 5xx | 0 | 0 |

<div class="dos">
<figure><img src="../../reportes/deriva/psi_por_variable_normal.png"><figcaption>Figura 3a. PSI con tráfico normal.</figcaption></figure>
<figure><img src="../../reportes/deriva/psi_por_variable_deriva.png"><figcaption>Figura 3b. PSI con cambio de población.</figcaption></figure>
</div>

<figure><img src="../evidencias/prometheus_alertas.png" style="max-width:75%"><figcaption>Figura 4. Prometheus: <code>DerivaDeDatosCritica</code> (3), <code>DerivaDePrediccion</code> y <code>DerivaDeDatosModerada</code> en estado FIRING; <code>LatenciaP95Alta</code> en PENDING.</figcaption></figure>

**Tiempo de detección.** Con ≈ 4 transacciones/s, el PSI máximo superó 0.10 a los 50 s y 0.25 a los 90 s del inicio del cambio (≈ 380 transacciones, unas tres cuartas partes de la ventana de 500); la alerta crítica se dispara 30 s después. Una ventana más pequeña detectaría antes a costa de más ruido.

**Lectura de negocio.** El monitor identificó exactamente las tres variables alteradas y ninguna otra.
El cambio de población duplicó las transacciones retenidas con autenticación reforzada (30.7 % → 54.7 %):
sin monitoreo, el primer síntoma habría sido la queja de los clientes por fricción, semanas antes de que
las etiquetas permitieran medir el recall.

# 4. Estrategias de auditoría

| Pregunta de auditoría | Mecanismo | Evidencia |
|---|---|---|
| ¿Qué modelo tomó esta decisión y con qué datos? | Bitácora JSONL por predicción: `id`, fecha, entrada completa, probabilidad, umbral, nivel, `modelo_version`, `artefacto_sha256`, latencia | `bitacora/predicciones.jsonl` |
| ¿Alguien alteró o borró decisiones? | Cadena de hashes SHA-256 (cada registro contiene el hash del anterior) y verificador | `verificar_auditoria.py`, `reportes/auditoria.json` |
| ¿De dónde salió ese binario? | Linaje: commit, hash de datos, de parámetros y del artefacto | `registro_modelos.json`, `/api/modelo` |
| ¿Quién aprobó la versión y con qué criterios? | Gate (`gate.json`) por versión; PR y ejecución de CI; *environment* de producción con aprobación | GitHub Actions, registro |
| ¿Qué estuvo desplegado y cuándo? | Commits `gitops(staging)` / `gitops(produccion)`; historial de Argo CD | `git log -- despliegue/` |
| ¿Se hicieron excepciones? | `excepcion_gate` con motivo y fecha en el registro | v1.0.0 |
| ¿Qué variables explican el modelo? | Importancia por permutación y ficha del modelo con limitaciones | `reportes/ficha_modelo.md` |

**Resultado de la verificación** de la bitácora tras la simulación:

```
registros: 2062 · integridad: ok · registros_validos: 2062
periodo: 2026-11-29T22:21:12Z – 2026-11-29T22:31:29Z
versiones_modelo: {"2.0.0": 2062} · artefactos: {"ebecc87a3efc": 2062}
decisiones: bajo 873 · medio 844 · alto 345
```

**Prueba de manipulación** (`reportes/simulacion/prueba_manipulacion.txt`):

```
Bitácora original: 2062 registros -> (2062, None)
Registro 501 alterado (probabilidad -> 0.01): (500, 'línea 501: el contenido no coincide con su hash (registro modificado)')
Registro 1000 borrado: (999, 'línea 1000: el hash anterior no coincide (registro borrado o reordenado)')
```

> En un despliegue real, la bitácora se enviaría a almacenamiento inmutable (por ejemplo S3 con Object
> Lock) y el último hash se publicaría periódicamente fuera del sistema, de modo que ni un administrador
> pueda reescribir toda la cadena.

**Privacidad.** La bitácora guarda variables estandarizadas, no datos personales directos; en producción
se aplicaría la política de retención del banco y el acceso de solo lectura para auditoría.

# 5. Métricas clave de desempeño

### 5.1 Modelo (conjunto de prueba: 750 transacciones, 93 fraudes)

| Métrica | v1.0.0 (fase II) | v2.0.0 (operación) | Cambio |
|---|---|---|---|
| ROC-AUC | 0.9216 | **0.9346** | +0.013 |
| PR-AUC (línea base aleatoria 0.124) | 0.7686 | **0.8075** | +0.039 |
| Recall (umbral de costo) | 0.957 | 0.957 | = |
| Precision | 0.178 | **0.255** | +43 % |
| Falsas alarmas (FP) | 411 | **260** | −37 % |
| Fraudes no detectados (FN) | 4 | 4 | = |
| Tasa de falsas alarmas sobre legítimas | 62.6 % | **39.6 %** | −23 pts |
| Brecha de sobreajuste (ROC-AUC) | 0.0734 | **0.0642** | dentro del gate |

<div class="dos">
<figure><img src="../../imagenes/modelo_matriz_confusion.png"><figcaption>Figura 5. Matriz de confusión de v2.0.0 (umbral 0.15).</figcaption></figure>
<figure><img src="../../imagenes/modelo_importancia_permutacion.png"><figcaption>Figura 6. Importancia por permutación (caída de PR-AUC).</figcaption></figure>
</div>

### 5.2 Negocio

| KPI | v1.0.0 | v2.0.0 |
|---|---|---|
| Costo de errores en prueba (1,500 × FN + 25 × FP) | $16,275 | **$12,500 (−23 %)** |
| Costo por cada 1,000 transacciones | $21,700 | **$16,667** |
| Clientes legítimos con fricción (por cada 1,000 legítimas) | 626 | **396** |

> **Lectura prudente.** El dataset es sintético y tiene 12.4 % de fraude, muy por encima de la tasa real
> de la banca digital (< 1 %). Por eso no se extrapola un ahorro absoluto en dólares: el resultado robusto
> es la **mejora relativa** (−23 % de costo y −37 % de falsas alarmas con el mismo recall), que debe
> confirmarse con datos productivos etiquetados antes de comprometer cifras.

### 5.3 Operación (SLO)

| Indicador | Objetivo (SLO) | Medido |
|---|---|---|
| Disponibilidad | ≥ 99.5 % | 0 errores 5xx en 2,100 peticiones; `RollingUpdate` sin pérdida de capacidad |
| Latencia p95 de `/api/predecir` | ≤ 100 ms | 92–138 ms con 4 clientes concurrentes en Docker Desktop (ver 6.4) |
| Latencia de inferencia del modelo (en proceso) | ≤ 50 ms (gate) | p95 8.7 ms |
| Errores de validación | ≤ 5 % | ≈ 2 % (inyectados a propósito) |
| Deriva | PSI < 0.25 | 0.018 normal / 0.675 con cambio de población → PSI > 0.25 a los 90 s (≈ 380 transacciones) |
| Integridad de la auditoría | 100 % | 2,062 / 2,062 registros verificados |

# 6. Acciones de optimización realizadas

Cada acción parte de un resultado medido, propone un cambio y se valida con una nueva medición.

### 6.1 Sobreajuste y costo del modelo

- **Evidencia:** en la fase II el ROC-AUC era 0.99 en entrenamiento contra 0.92 en validación; dos
  variables (`uso_vpn_proxy`, `transaccion_internacional`) aportaban menos del 2 %; el umbral de mínimo
  costo producía 411 falsas alarmas (63 % de las legítimas).
- **Acción:** búsqueda de 43 configuraciones (Random Forest con distintas profundidades, tamaños de hoja,
  `max_features` y con/sin las dos variables; Gradient Boosting; regresión logística) evaluadas **solo** con
  validación cruzada del entrenamiento y registradas en MLflow.
- **Resultado:** Random Forest más profundo (10) con más árboles (300) y **sin las dos variables poco
  informativas**: brecha 0.073 → 0.064, costo fuera de pliegue −19 % ($33,800 → $27,450) y, en el conjunto
  de prueba, costo −23 % y FP −37 % con el mismo número de fraudes no detectados.

| Configuración (validación cruzada) | PR-AUC | Brecha | Costo | FP | FN |
|---|---|---|---|---|---|
| Línea base v1.0.0 | 0.7754 | 0.0734 | $33,800 | 992 | 6 |
| **RF prof. 10, hoja 4, sin 2 variables (elegida)** | **0.8122** | **0.0642** | **$27,450** | 678 | 7 |
| Gradient Boosting lr 0.1, prof. 3 | 0.7912 | 0.0702 | $27,325 | 553 | 9 |
| Gradient Boosting lr 0.1, prof. 5 | 0.8338 | 0.0613 | $27,950 | 518 | 10 |
| Regresión logística C = 0.1 | 0.2845 | 0.0144 | $37,475 | 1,379 | 2 |

Gradient Boosting prof. 3 tuvo un costo $125 menor, pero quedó fuera del gate por sobreajuste (0.0702);
la versión prof. 5 tiene mejor PR-AUC pero 3 fraudes no detectados más. Se priorizó el costo con
sobreajuste controlado, que es el criterio de negocio acordado.

### 6.2 Recalibración del quality gate

- **Evidencia:** con una brecha máxima de 0.06, solo la regresión logística pasaba, y era el peor modelo
  (PR-AUC 0.28, mayor costo). Un umbral que solo deja pasar al peor modelo está mal calibrado.
- **Acción:** se fijó en 0.07: excluye a la línea base (0.073) y a las configuraciones más sobreajustadas,
  y admite 27 de 43. El cambio quedó documentado en `params.yaml` y en la bitácora.

### 6.3 Latencia de inferencia

- **Evidencia:** con `n_jobs=-1` (heredado del entrenamiento) predecir **una** transacción tardaba
  14.3 ms de media (p95 14.7 ms): el modelo lanzaba hilos para cada petición.
- **Acción:** `n_jobs=1` para inferencia (en el artefacto y al cargarlo en la API).
- **Resultado:** 4.2 ms de media con el modelo v1 (−71 %). Con v2 (el doble de árboles) el p95 es 8.7 ms,
  dentro del límite de 50 ms del gate.

### 6.4 Capacidad del servicio

- **Evidencia (dashboard):** durante la simulación el p95 del servicio (100–225 ms) era mucho mayor que el
  de inferencia (≈ 9 ms) y se activó `LatenciaP95Alta` en estado *pending*.
- **Medición:** curva de capacidad con 400 peticiones por nivel de concurrencia
  (`reportes/simulacion/capacidad_sync.jsonl`):

| Clientes concurrentes | Throughput | Latencia media | p95 |
|---|---|---|---|
| 1 | 40.6 req/s | 24 ms | 58 ms |
| 2 | 56.3 req/s | 35 ms | 85 ms |
| 4 | 65.7 req/s | 61 ms | 102 ms |
| 8 | 61.3 req/s | 130 ms | 200 ms |

- **Diagnóstico:** un proceso se satura en ≈ 60–65 req/s; a partir de ahí la latencia crece sin ganar
  throughput (cola), porque la inferencia es intensiva en CPU y compite por el GIL de Python.
- **Hipótesis descartada:** convertir el endpoint a `async` para evitar la contención entre hilos. Medido:
  p95 de 134 ms con 4 clientes (peor). Se revirtió.
- **Decisión:** escalar **horizontalmente** con réplicas de un proceso cada una (no `--workers`, que
  rompería la cadena de la bitácora y el PSI en memoria). Producción usa HPA de 2 a 6 réplicas por CPU al
  70 %; para planear capacidad se asume ≈ 50 req/s por réplica manteniendo p95 ≤ 100 ms.
- **Nota:** las mediciones se hicieron en Docker Desktop compartido con otros contenedores, por lo que
  tienen variación entre corridas; la tendencia (saturación ≈ 60 req/s) se repitió en todas.

### 6.5 Otras optimizaciones

| Cambio | Motivo | Efecto |
|---|---|---|
| La imagen ya no entrena | El build de la fase II reentrenaba y no garantizaba el mismo binario | Build más corto; lo probado es lo desplegado |
| `/metrics` bloqueado en nginx | La prueba de integración mostró que nginx lo servía (devolvía `index.html`) | Métricas solo en la red interna |
| Contrato de API con 12 variables | El modelo v2 usa 10; el frontend construía el formulario con las del modelo y habría roto las peticiones | Cambios de modelo sin romper clientes (`variables_entrada`) |
| `app/auditoria.py` sin dependencias | El verificador fallaba en la CI por depender de `prometheus_client` | La auditoría se verifica desde cualquier entorno |

# 7. Procedimientos operativos

**Despliegue:** merge a `main` → la CI entrena, evalúa y publica → commit GitOps a staging → Argo CD
sincroniza → pruebas de humo. Para producción: *Actions → Promover a producción* (aprobación del
*environment*).

**Rollback:** `git revert <commit gitops>` y push; Argo CD aplica la etiqueta anterior en segundos.
La imagen previa sigue en GHCR y el registro conserva su linaje.

**Reentrenamiento** (por alerta de deriva o calendario trimestral):

1. La incidencia generada por `monitoreo-deriva.yml` documenta las variables afectadas.
2. La mesa de fraude etiqueta una muestra reciente; se agrega al dataset (el contrato de datos valida el esquema).
3. `make experimentos` en una rama; se actualiza `params.yaml` con una versión nueva (SemVer: *major* si
   cambian variables, *minor* si cambian hiperparámetros, *patch* si solo cambian datos).
4. PR → la CI aplica el gate contra el campeón → merge → staging → promoción.

**Respuesta a incidentes:** según la tabla de alertas (sección 3.3). Toda acción queda en Git o en GitHub
Actions, que es también el registro de auditoría de la operación.

# 8. Riesgos y mejoras futuras

| Riesgo / brecha | Mitigación actual | Siguiente paso |
|---|---|---|
| Datos sintéticos | Métricas relativas, ficha del modelo con limitaciones | Piloto con datos productivos etiquetados (*shadow mode*) |
| Etiquetas con retraso | Monitoreo de entrada/salida (PSI) | Recalcular recall/precision al llegar contracargos; alerta de desempeño |
| Bitácora local al pod | Cadena de hashes verificable | Envío a almacenamiento inmutable y anclaje externo del hash |
| Umbral fijo | Niveles bajo/medio/alto | Umbral dinámico por segmento con aprobación de negocio |
| Un solo algoritmo en producción | Gate campeón vs. retador | Despliegue canario (Argo Rollouts) con análisis automático de métricas |
| Explicabilidad por decisión | Importancia global | Explicaciones locales (SHAP) para la mesa de fraude; el manual de la fase II propone Amazon Bedrock para narrarlas |
