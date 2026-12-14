---
name: ml-newsvendor-sagemaker
description: Especialista en pipeline ML reproducible para French Bakery Daily Sales (Top 5 productos), feature engineering sin data leakage, regresión por cuantiles P10-P90 con scikit-learn en CPU, backtest walk-forward Newsvendor vs Naive y empaquetado model.tar.gz + inference.py para Amazon SageMaker Serverless Inference en us-east-2.
---

# Skill: `ml-newsvendor-sagemaker`

## Cuándo usar

Activa esta skill siempre que trabajes dentro de `ml/` o cuando debas:
- Construir o auditar el ETL del dataset *French Bakery Daily Sales* (Top 5 productos por volumen/ingreso).
- Diseñar features temporales, calendarios o de rezago (*lags* / *rolling windows*).
- Entrenar modelos ligeros por cuantiles (`P10`..`P90`) con `scikit-learn`.
- Ejecutar el backtest *walk-forward* comparando la política Newsvendor contra el baseline Naive (mismo día de la semana anterior).
- Generar y empaquetar `model.tar.gz` e `inference.py` para Amazon SageMaker Serverless Inference (`us-east-2`).

---

## Estándares obligatorios

1. **Cero *Data Leakage* Temporal (Strict Past-Only Features):**
   - Toda feature para predecir el día $t$ debe calcularse exclusivamente con información disponible hasta $t - 1$ (`shift(1)` obligatorio antes de cualquier `rolling()`).
   - Prohibido usar estadísticas globales (media, desviación, min/max) calculadas sobre todo el dataset incluyendo el conjunto de test/validación.
   - Splits estrictamente cronológicos (sin `shuffle=True`).
2. **Reproducibilidad y Alcance del Dataset:**
   - Semilla fija (`random_state=42`) en entrenamiento y validaciones.
   - Filtrado explícito y determinista del **Top 5 de productos** con agregación diaria consistente (rellenando días cerrados/sin venta según calendario operativo documentado).
   - Los archivos `.csv` crudos/procesados y `.tar.gz` nunca se commitean al repositorio (`.gitignore`).
3. **Regresión por Cuantiles Ligera en CPU:**
   - Entrenar exactamente los 9 cuantiles: `P10, P20, P30, P40, P50, P60, P70, P80, P90` (`alphas = [0.1, ..., 0.9]`) usando `GradientBoostingRegressor(loss="quantile", alpha=q)` de `scikit-learn`.
   - Garantizar en post-procesamiento la **no-negatividad** ($\ge 0$) y el **ordenamiento monotónico** (*quantile crossing fix* via `np.maximum.accumulate` o ordenamiento por fila).
4. **Limitación Explícita de Demanda Censurada (Requisito de Rigor Científico):**
   - Documentar explícitamente en el código, reporte de backtest y transparencia del modelo que el dataset registra **ventas observadas** y no demanda latente real cuando ocurre un quiebre de stock (*censored demand*). Cuando la panadería se queda sin unidades antes del cierre, la venta observada subestima la demanda real; los cuantiles superiores (`P70-P90`) deben interpretarse bajo esta limitación.
5. **Backtest Walk-Forward vs. Baseline Naive:**
   - Comparar la política **Newsvendor sobre cuantiles** frente al **Baseline Naive** (`y_hat_naive(t) = sales(t - 7)` mismo día semana anterior).
   - Reportar métricas estadísticas (Pinball Loss promedio, WAPE/MAE de `P50`, cobertura empírica por cuantil) y métricas económicas deterministas (ahorro financiero neto, reducción de merma en unidades, tasa de servicio / quiebres evitados) serializadas en `backtest_report.json` para S3.
6. **Compatibilidad SageMaker Serverless (`us-east-2`):**
   - Empaquetado estándar en `model.tar.gz` conteniendo los artefactos serializados (`joblib`) y `code/inference.py` con las funciones oficiales del contenedor Scikit-Learn de SageMaker: `model_fn`, `input_fn`, `predict_fn`, `output_fn`.
   - Contrato de entrada/salida JSON limpio, determinista y validado antes de subir a S3.

---

## Patrones de diseño

- **Pipeline Modular (`ml/src/`):**
  - `etl.py`: Carga, limpieza, selección de Top 5 productos, imputación de calendario y validación de esquema.
  - `features.py`: Constructor puro de features temporales (`lag_1`, `lag_7`, `lag_14`, `rolling_mean_7`, `rolling_std_7`, día de semana cíclico/one-hot, fin de semana, mes, feriados franceses).
  - `train.py`: Entrenamiento multi-cuantil por producto o modelo global con `product_id`, guardado de artefactos y metadatos de versión.
  - `backtest.py`: Simulación *walk-forward* reutilizando exactamente la misma fórmula económica Newsvendor definida como estándar del proyecto (sin divergir del dominio).
  - `package.py`: Empaquetado reproducible de `model.tar.gz` + smoke test local de `inference.py` antes de desplegar a AWS.
- **Contrato de Inferencia (`inference.py`):**
  - Entrada JSON: `{"product_id": "...", "features": {...}}` o batch de registros.
  - Salida JSON: `{"quantiles": {"p10": ..., ..., "p90": ...}, "model_version": "..."}` con valores redondeados de forma consistente o flotantes no negativos ordenados monotónicamente.

---

## Checklist de verificación

- [ ] Todas las features usan `shift(>=1)` y no existe fuga de información futura (*data leakage*).
- [ ] Los 9 cuantiles (`P10`..`P90`) están presentes, son finitos, $\ge 0$ y cumplen $P10 \le P20 \le \dots \le P90$.
- [ ] El backtest *walk-forward* compara Newsvendor vs. Baseline Naive (`t - 7`) y reporta ahorro financiero y reducción de merma en unidades.
- [ ] La limitación de **demanda censurada** está documentada explícitamente en el reporte y artefactos de transparencia.
- [ ] `inference.py` (`model_fn`, `input_fn`, `predict_fn`, `output_fn`) pasa prueba unitaria local simulando el payload JSON de SageMaker.
- [ ] `model.tar.gz` y archivos `.csv` permanecen fuera de Git (`.gitignore`).
