# Ficha del modelo — Detección de fraude transaccional

Generada automáticamente por `python -m fuentes.pipeline.registrar ficha` a partir de `modelos/registro_modelos.json`.

## Uso previsto

- Clasificar transacciones de banca digital en tiempo real como legítimas o posible fraude.
- Usuarios: motor de autorización y mesa de fraude. No sustituye la revisión humana en el nivel «alto».
- Costos asumidos: fraude no detectado $1,500 USD, falsa alarma $25 USD.
- Fuera de alcance: decisiones de crédito, transacciones de otros canales o países no representados.

## Modelo en producción: v1.0.0

- Algoritmo: `RandomForestClassifier` con `{'n_estimators': 150, 'max_depth': 7, 'min_samples_split': 10, 'min_samples_leaf': 4, 'max_features': 'sqrt', 'class_weight': 'balanced'}`
- Variables (12): monto_transaccion, frecuencia_24h, desvio_monto_habitual, distancia_geografica_ip, score_dispositivo_nuevo, intentos_fallidos_previos, antiguedad_cuenta_meses, hora_transaccion_riesgo, tipo_comercio_riesgo, uso_vpn_proxy, transaccion_internacional, ratio_limite_credito
- Umbral de decisión: 0.14 (minimiza el costo con validación cruzada)
- Prueba (750 transacciones, 93 fraudes): ROC-AUC 0.9216, PR-AUC 0.7686, recall 0.957, precision 0.178, costo $16,275 USD
- Linaje: commit `79c3111`, datos `01df51854f17`, artefacto `706ad4d3e377`
- Imagen: `faseii-backend:1.0.0` — promovido el 2026-11-29T22:08:10+00:00

## Historial de versiones

| Versión | Estado | Algoritmo | PR-AUC | Recall | FP | FN | Costo USD | Brecha | p95 ms | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.0.0 | produccion | RandomForestClassifier | 0.7686 | 0.957 | 411 | 4 | 16,275 | 0.0734 | 4.62 | ❌ (excepción) |
| 2.0.0 | aprobado | RandomForestClassifier | 0.8075 | 0.957 | 260 | 4 | 12,500 | 0.0642 | 8.68 | ✅ |

## Limitaciones y riesgos

- Dataset sintético de 2,500 transacciones con variables estandarizadas: el desempeño real debe confirmarse con datos productivos etiquetados.
- El umbral bajo prioriza el recall; genera falsas alarmas que se mitigan con autenticación reforzada (nivel «medio») en lugar de bloqueo.
- Un Random Forest no extrapola: valores fuera del rango de entrenamiento caen en las hojas extremas. La API rechaza |x| > 100 y el monitoreo de deriva alerta cuando la distribución cambia (PSI > 0.25).
- Las etiquetas de fraude llegan con retraso (contracargos): el monitoreo en línea vigila entradas y salidas; el desempeño se recalcula cuando llegan las etiquetas.
