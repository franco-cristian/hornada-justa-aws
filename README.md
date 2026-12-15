# Hornada Justa (BakeOps AI)

![AWS Region](https://img.shields.io/badge/AWS%20Region-us--east--2%20(Ohio)-FF9900?style=flat-square&logo=amazonaws)
![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App%20Router%20(Static%20Export)-000000?style=flat-square&logo=nextdotjs)
![Architecture](https://img.shields.io/badge/Architecture-Hexagonal%20%2B%20Newsvendor-2EA44F?style=flat-square)
![License](https://img.shields.io/badge/Hackathon-AWS%20desde%20Cero%20(Reto%201)-blue?style=flat-square)

Copiloto inteligente de planificación diaria de producción para panaderías artesanales, construido para el **Hackathon AWS desde Cero — Reto 1: Copilotos Inteligentes**.

---

## Principio Arquitectónico Central

> **El modelo predice (SageMaker), el dominio calcula (Newsvendor en Python puro), Bedrock explica y el humano decide.**

1. **Predicción probabilística (Amazon SageMaker Serverless Inference):** Estima exclusivamente la distribución futura de demanda por cuantiles (`P10` a `P90`) sin decidir cantidades de producción.
2. **Optimización económica determinista (Dominio Python puro):** Aplica el modelo clásico de **Newsvendor** ($CR = c_u / (c_u + c_o)$ con soporte para valor de recupero $s$ e interpolación lineal entre cuantiles) con cobertura estricta de pruebas unitarias.
3. **Explicabilidad accionable (Amazon Bedrock Converse API):** Traduce los resultados exactos del dominio a recomendaciones claras en español para el panadero mediante salida JSON estructurada, guardrails numéricos y *fallback* determinista.
4. **Control humano (Next.js + AWS Amplify):** El dueño de la panadería revisa la cantidad recomendada, explora escenarios *What-If* y puede inspeccionar el panel colapsable *"Ver transparencia del modelo"*.

---

## Stack Tecnológico (`us-east-2`)

- **Machine Learning:** Python 3.11, `scikit-learn` (`GradientBoostingRegressor` por cuantiles), `pandas`, `numpy`, empaquetado para **Amazon SageMaker Serverless Inference**.
- **Backend Serverless:** Python 3.11, Arquitectura Hexagonal (Ports & Adapters), Pydantic v2, **AWS Lambda**, **Amazon API Gateway (HTTP API)**, **AWS SAM**.
- **IA Generativa:** **Amazon Bedrock** (`Converse API` en `us-east-2`, configurable via `BEDROCK_MODEL_ID`).
- **Datos y Artefactos:** **Amazon DynamoDB** (`PAY_PER_REQUEST`, Single-Table Design) y **Amazon S3**.
- **Frontend:** **Next.js** (App Router, `output: 'export'`), TypeScript `strict`, Tailwind CSS, componentes accesibles estilo shadcn/ui, Recharts, Zod y **AWS Amplify Hosting**.

---

## Estructura del Monorepo

```text
hornada-justa-aws/
├── AGENTS.md                  # Constitución de ingeniería del proyecto
├── .agent/
│   ├── rules/                 # Reglas obligatorias (SOLID/Hexagonal, Seguridad AWS, GitFlow)
│   └── skills/                # 6 skills especializadas por capa del sistema
├── ml/                        # ETL, features sin data leakage, cuantiles, backtest y SageMaker
│   ├── data/
│   │   ├── raw/               # Dataset original (no versionado en Git)
│   │   └── processed/         # Datasets procesados (no versionados en Git)
│   ├── src/                   # Pipeline reproducible de entrenamiento y backtest
│   ├── tests/                 # Pruebas de no-leakage, cuantiles e inference.py
│   └── sagemaker/             # inference.py y scripts de empaquetado
├── backend/                   # Backend Serverless Python 3.11 (Hexagonal)
│   ├── src/
│   │   ├── domain/            # Entidades inmutables y NewsvendorOptimizer puro
│   │   ├── application/       # Puertos, DTOs Pydantic v2 y Casos de Uso
│   │   ├── infrastructure/    # Adaptadores AWS (SageMaker, Bedrock, DynamoDB, S3) y DI
│   │   └── interfaces/
│   │       └── http/          # Handlers finos API Gateway + errores RFC 7807
│   └── tests/                 # Pruebas unitarias e integración local
├── frontend/                  # Aplicación Next.js (App Router, Static Export) para Amplify
├── infra/                     # Plantilla AWS SAM (template.yaml) y scripts deploy/teardown
├── contracts/                 # Contrato OpenAPI compartido (backend <-> frontend)
└── docs/                      # Diagramas de arquitectura, guion demo y evidencias
```

---

## Gobierno y Convenciones

- **Idioma:** Código, identificadores, contratos técnicos y commits en **inglés técnico**; interfaz de usuario, narrativa del copiloto y documentación de producto en **español profesional**.
- **Región AWS:** Todos los recursos se despliegan exclusivamente en **`us-east-2` (Ohio)**.
- **Seguridad:** Cero credenciales en el repositorio; copiar `.env.example` a `.env` solo para uso local.

---

## Estado Actual

- **Etapa 1 (Bootstrap Enterprise — Completada):** Estructura de gobierno (`AGENTS.md`), reglas permanentes (`.agent/rules/`), 6 skills especializadas (`.agent/skills/`) y esqueleto del monorepo inicializados.
- **Etapa 2 (Pipeline ML + Backtest + SageMaker Serverless — Completada):** ETL sin imputación de días cerrados sobre Top 5 productos (`French Bakery Daily Sales`), features temporales sin *data leakage*, 9 modelos cuantílicos (`P10–P90`) exportados en bundle cero-pickle (`model_bundle.npz`), backtest *walk-forward* de 56 días abiertos (+1,533.37 € / +10.20% ganancia incremental y -36.97% merma frente a baseline Naive), empaquetado `model.tar.gz` e `inference.py` y script idempotente de despliegue SageMaker Serverless en `us-east-2` (`5/5` tests `pytest` + `ruff` limpios).
- **Etapa 3 (Contrato OpenAPI + Backend Hexagonal + Bedrock Guardrails + IaC AWS — Completada):** Contrato OpenAPI 3.1 (`contracts/openapi.yaml`), backend Python 3.11 Hexagonal (dominio Newsvendor puro con estrategias `newsvendor_optimal` y `waste_guard`, casos de uso con Pydantic v2, guardrail numérico y *Circuit Breaker* + fallback determinista para Amazon Bedrock `Converse API`, adaptadores SageMaker/DynamoDB Single-Table/S3, handler API Gateway HTTP API v2 con errores RFC 7807) e infraestructura CloudFormation (`infra/template.yaml` + `infra/deploy_backend.py`) desplegados y validados en `us-east-2`.
- **Etapa 4 (Aplicación Web Enterprise Next.js + AWS Amplify — Actual):** Frontend estático (`output: 'export'`, TypeScript `strict`, Tailwind CSS, Recharts y Zod) con arquitectura orientada a features (`decision-copilot`, `what-if-simulator`, `backtest-analytics`, `decision-history`), conversor multi-moneda resiliente (`EUR`, `USD`, `ARS`, `MXN`, `BRL`, `COP` con FX en vivo + fallback), panel colapsable de transparencia AWS y configuración `amplify.yml` para AWS Amplify Hosting.
