<div class="portada" markdown="1">
<div class="curso">Gestión de proyectos de inteligencia artificial · Fase III</div>
<h1>Simulación de entrevista y presentación profesional</h1>
<div class="sub">Guion para el video (MP4): presentación del proyecto, demostración y preguntas técnicas y de gestión</div>

| | |
|---|---|
| Alumno | Manuel de Jesus Ramiro Velázquez Tapia |
| Matrícula | AL07183522 |
| Rol simulado | ML Engineer / MLOps Engineer — banca digital |
| Duración objetivo | 15–18 minutos |
| Material de apoyo | Portfolio (PPTX), repositorio, Grafana y GitHub Actions |
</div>

# 1. Formato del video

| Bloque | Minutos | Contenido | Apoyo visual |
|---|---|---|---|
| 1. Apertura | 0:00–1:00 | Presentación personal y del rol al que se postula | Cámara |
| 2. Pitch del proyecto (método STAR) | 1:00–4:00 | Situación, tarea, acción y resultado | Portfolio, diapositivas 1–3 |
| 3. Recorrido técnico | 4:00–8:00 | Arquitectura, pipeline, gate, GitOps | Diapositivas 4–8 |
| 4. Demostración | 8:00–11:00 | CI en GitHub Actions, app, Grafana con deriva, verificación de auditoría | Pantalla compartida |
| 5. Preguntas técnicas | 11:00–14:30 | 5–6 preguntas de la sección 3 | Cámara + diapositivas |
| 6. Preguntas de gestión | 14:30–17:00 | 4–5 preguntas de la sección 4 | Cámara |
| 7. Cierre | 17:00–18:00 | Aprendizajes, próximos pasos y tendencias | Diapositiva 15 |

**Dinámica sugerida:** una segunda persona (o un texto en pantalla) lee las preguntas del entrevistador; el
candidato responde sin leer, con las ideas clave de cada respuesta.

# 2. Apertura y pitch (método STAR adaptado a IA)

**Apertura (30–45 s).**
«Buenos días, soy Manuel Velázquez. Me enfoco en llevar modelos de machine learning a producción de forma
confiable: automatización, monitoreo y gobierno de modelos. Hoy les presento un sistema de detección de
fraude que evolucionó de un modelo funcional a una solución operable con prácticas de MLOps y GitOps.»

**Situación.** «Un banco digital pierde dinero por fraude y por fricción con clientes. Un fraude no
detectado cuesta alrededor de 1,500 dólares; una falsa alarma, 25. Teníamos un Random Forest con recall de
95.7 %, pero su ciclo de vida era manual: se entrenaba dentro de la imagen de Docker, no tenía versión, no
había criterio para aceptar un modelo nuevo ni forma de saber si se degradaba.»

**Tarea.** «Mi objetivo fue que ningún modelo llegara a un cliente sin pasar automáticamente por
validación de datos, comparación contra el modelo en producción, pruebas y un despliegue declarativo y
reversible; y que pudiéramos auditar cada decisión.»

**Acción.** «Construí un pipeline de cinco etapas en GitHub Actions con un *quality gate* que compara al
retador con el campeón usando el costo de negocio; versioné modelos con linaje por hash; desplegué con
GitOps y Argo CD; instrumenté Prometheus y Grafana con detección de deriva por PSI; y agregué una bitácora
de auditoría encadenada con SHA-256. Con ese pipeline optimicé el modelo en 43 experimentos.»

**Resultado.** «La versión 2.0.0 reduce el costo de errores 23 % y las falsas alarmas 37 % con el mismo
número de fraudes no detectados. El pipeline tiene 70 pruebas automatizadas, despliega en staging sin
pasos manuales y detectó un cambio de población simulado en 90 segundos (unas 380 transacciones), señalando exactamente las
tres variables alteradas.»

# 3. Preguntas técnicas y respuestas clave

**3.1 ¿Por qué no usaste accuracy?**
Con 12.4 % de fraude, un modelo que dice «todo es legítimo» tiene 87.6 % de accuracy y no sirve. Uso
PR-AUC (la línea base aleatoria es 0.124 y logramos 0.81), recall y, sobre todo, el **costo total**
1,500 × FN + 25 × FP, porque los errores no valen lo mismo. El umbral (0.15) es el que minimiza ese costo
con validación cruzada, no 0.5: con 0.5, la v2 costaría $29,200 en lugar de $12,500.

**3.2 ¿Cómo evitas que un modelo peor llegue a producción?**
Con el *quality gate*: reglas absolutas (PR-AUC ≥ 0.70, recall ≥ 0.90, brecha de sobreajuste ≤ 0.07,
latencia p95 ≤ 50 ms) y relativas contra el campeón (costo no más de 5 % mayor y PR-AUC no más de 0.02
menor). Además verifica que la CI reproduzca las métricas declaradas en el PR. Si algo falla, el job se
detiene y no se construye ninguna imagen. Ejemplo real: la diferencia entre macOS y Linux fue de 0.0006 en
PR-AUC; el gate la midió y la aceptó porque está dentro de la tolerancia.

**3.3 ¿Qué es GitOps y por qué Argo CD en lugar de `kubectl apply` desde la CI?**
GitOps significa que el estado deseado de cada entorno está en Git y un agente dentro del clúster lo
aplica. La CI solo hace un commit con la nueva etiqueta de imagen. Ventajas: la CI no necesita credenciales
del clúster, el historial de despliegues es el historial de Git, el rollback es un `git revert` y
`selfHeal` revierte cambios manuales; lo comprobé escalando el frontend a 0 y Argo CD lo restauró en 4 s.

**3.4 ¿Cómo detectas que el modelo se está degradando si las etiquetas tardan semanas?**
Vigilo entrada y salida del modelo con el Population Stability Index frente a la distribución del
entrenamiento guardada en el artefacto: en línea sobre las últimas 500 predicciones y por lotes cada semana.
Con tráfico normal el PSI máximo fue 0.018; con el cambio de población, 0.675 en `score_dispositivo_nuevo`,
y el PSI cruzó el umbral de alerta a los 90 segundos, con unas 380 transacciones nuevas. También vigilo la distribución de decisiones: las retenciones
pasaron de 31 % a 55 %, una señal de negocio que aparece antes que las etiquetas.

**3.5 ¿Cómo versionas modelos? ¿Por qué no DVC?**
`params.yaml` define la versión SemVer; el registro de modelos en Git guarda métricas, estado y linaje
(commit y SHA-256 de datos, parámetros y artefacto); las imágenes en GHCR usan la etiqueta
`<versión>-<sha>`; y la promoción publica un Release con el binario extraído de la imagen. Con 0.6 MB de
datos, DVC añadía infraestructura sin beneficio; si el volumen creciera, lo adoptaría con S3.

**3.6 Encontraste un problema de latencia, ¿cómo lo resolviste?**
El dashboard mostró p95 de 100–225 ms en el servicio contra 9 ms de inferencia. Medí la curva de capacidad:
un proceso se satura en ≈ 60 req/s. Mi hipótesis fue contención entre hilos; probé un endpoint `async` y
empeoró (134 ms), así que lo revertí. La decisión fue escalar horizontalmente: un proceso por pod y HPA de
2 a 6 réplicas. Antes ya había bajado la inferencia de 14.3 a 4.2 ms quitando el paralelismo por árbol.

**3.7 ¿Cómo garantizas la auditoría de una decisión?**
Cada predicción escribe un registro con id, entrada, probabilidad, umbral, decisión, versión y hash del
artefacto, encadenado con el hash del registro anterior. El verificador recorre la cadena: alteré un
registro y borré otro, y los detectó a ambos. La respuesta HTTP incluye el mismo id para rastrear un caso.

**3.8 ¿Qué harías distinto con más recursos?**
Piloto en modo sombra con datos reales etiquetados, despliegue canario con Argo Rollouts y análisis
automático de métricas, explicaciones locales con SHAP para la mesa de fraude y almacenamiento inmutable
para la bitácora.

# 4. Preguntas de gestión y respuestas clave

**4.1 ¿Cómo justificarías la inversión ante dirección?**
Con métricas de negocio, no técnicas: −23 % en costo de errores y −37 % en clientes legítimos molestados,
con el mismo nivel de protección. Soy prudente: el dataset es sintético con 12.4 % de fraude, así que
propongo un piloto en modo sombra para confirmar el ahorro absoluto antes de comprometer cifras.

**4.2 ¿Cómo organizarías un equipo para operar esta solución?**
Con roles claros: data scientist (experimentos y métricas de costo), ML engineer (pipeline y servicio),
plataforma/SRE (GitOps, SLO y alertas), dueño de producto de negocio (costos y niveles de riesgo) y
riesgo/auditoría (linaje y excepciones). El pipeline es el contrato entre ellos: el *quality gate* traduce
el criterio de negocio en una regla automática y evita discusiones subjetivas sobre si un modelo es mejor.

**4.3 Cuéntame de un conflicto o una decisión difícil.**
La brecha de sobreajuste: con 0.06 solo pasaba la regresión logística, el peor modelo. Había dos posturas:
mantener la regla por rigor o relajarla. Lo resolví con datos: 43 experimentos mostraron que 0.06 premiaba
el subajuste; fijé 0.07, que todavía excluye al modelo de la fase II, y documenté la decisión. Y no relajé
la regla para el modelo heredado: lo registré con una excepción auditada.

**4.4 ¿Cómo priorizas cuando hay presión de tiempo?**
Primero lo que reduce riesgo de producción: pruebas que bloquean el despliegue, rollback y monitoreo.
Después la optimización. Por eso el gate y el GitOps se construyeron antes que el ajuste de hiperparámetros.

**4.5 ¿Cómo gestionas el riesgo y la ética del modelo?**
Fricción con clientes legítimos es un riesgo real: por eso el nivel «medio» pide autenticación reforzada en
vez de bloquear. La ficha del modelo documenta uso previsto, limitaciones y riesgos; las alertas incluyen
una tasa de bloqueos anómala; y toda excepción queda auditada. Ante regulaciones como el AI Act europeo o
las guías de riesgo de modelos de los reguladores bancarios, trazabilidad y supervisión humana son requisitos.

# 5. Alineación con el mercado laboral

| Tendencia | Cómo la evidencia el proyecto |
|---|---|
| Del modelo al sistema: demanda de ML/MLOps Engineers | Pipeline completo, CI/CD, contenedores, Kubernetes |
| Plataformas y GitOps como estándar de despliegue | Argo CD, Kustomize, imágenes inmutables |
| Observabilidad de modelos | Prometheus, Grafana, PSI, alertas con runbooks |
| IA responsable y gobierno de modelos | Linaje, gate, ficha del modelo, bitácora verificable, excepciones auditadas |
| Perfiles híbridos técnico-negocio (AI Architect, AI Product) | Métricas de costo, comunicación prudente del impacto |
| LLMOps / IA generativa | Las mismas prácticas (versionado, evaluación automática, monitoreo) se aplican a modelos de lenguaje; el manual de la fase II ya proponía Amazon Bedrock para explicar decisiones |

# 6. Guion de la demostración (3 minutos)

1. **GitHub Actions** → ejecución *CI/CD* con las 5 etapas en verde; abrir el job 2 y mostrar el gate;
   abrir el job 5 y mostrar `sync=Synced salud=Healthy` y el self-heal.
2. **Repositorio** → commit `gitops(staging): imágenes 2.0.0-…` hecho por la CI y `registro_modelos.json`.
3. **Aplicación** (`make levantar`, http://localhost:8080) → cargar un ejemplo de fraude, evaluar y
   señalar la versión v2.0.0 y el id de auditoría.
4. **Grafana** (http://localhost:3000) → ejecutar `make simular-deriva` y mostrar el PSI cruzando 0.25;
   Prometheus → alertas en FIRING.
5. **Terminal** → `make deriva` (recomendación «reentrenar») y `make auditoria` (integridad ok).

# 7. Lista de verificación para grabar

- Cámara encendida al inicio y al cierre; pantalla compartida en la demostración.
- Servicios levantados antes de grabar (`make levantar`) y tráfico normal previo (`make simular`).
- Pestañas abiertas: Actions, repositorio, aplicación, Grafana, Prometheus, terminal.
- Hablar de decisiones y resultados con cifras; no leer las diapositivas.
- Cerrar con próximos pasos y la pregunta «¿qué les gustaría profundizar?».
- Exportar en MP4 (1080p) o subir a una plataforma y entregar el enlace.
